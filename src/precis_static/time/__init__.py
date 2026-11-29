"""``time``: a clock. The standard library, nothing stored, nothing fetched.

``time/at`` answers "what time is it", or what instant a text names: now in
UTC (ISO 8601 with ``Z``), the server's local time and zone, and epoch
seconds. The text is an ISO 8601 or RFC 2822 timestamp, epoch seconds or
milliseconds, or a small relative grammar (``now``, ``today``, ``tomorrow``,
``in 3 hours``, ``2 days ago``, ``next monday``, ``friday 17:00``). ``to``
adds the instant in an IANA zone, ``format`` a strftime rendering, and
``zone`` says which zone a time without one is in (UTC unless said).

``time/window`` answers with a UTC interval, since-inclusive and
until-exclusive: an ISO date, a range of two, a fixed table of phrases
(``last week``, ``recently``, ``about a month ago``), or any instant
widened to its UTC day. What was read and whether it was widened is shown.

Deliberately the standard library only (``datetime``, ``zoneinfo``,
``email.utils``): a natural-language date library would widen what is
accepted past what can be listed, and a miss here answers with the list.

Distilled from ``precis/handlers/time.py`` of precis-mcp. There one ``get``
did both, switching on the wording; here a point and a window are two
actions. The source zone was ``args={'from': ...}``; ``from`` is no
argument name in Python, so it is ``zone``.
"""

from __future__ import annotations

import calendar
import json
import os
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from mcp_dispatch import GET, Plugin, action

from precis_static._refuse import BadInput

Clock = Callable[[], datetime]

_NEXT_NOW = 'get {"path": "time/at"}'
_NEXT_PARSE = 'get {"path": "time/at", "q": "2026-10-09T14:30:00Z"}'
_NEXT_CONVERT = 'get {"path": "time/at", "q": "now", "to": "Asia/Tokyo"}'
_NEXT_FORMAT = 'get {"path": "time/at", "format": "%Y-%m-%d %H:%M"}'
_NEXT_WINDOW = 'get {"path": "time/window", "q": "2026-10-01..2026-10-15"}'
_WINDOW_DAYS = {
    "recently": (14, 0),
    "about a month ago": (90, 30),
    "around a month ago": (90, 30),
    "a few months ago": (180, 60),
}
_WINDOW_CALENDAR = {"last week", "last month", "last year"}
_ISO_WINDOW_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_WINDOW_RANGE_RE = re.compile(r"[\d\s-]*\.\.[\d\s.-]*")


@dataclass(frozen=True)
class TimeWindow:
    """A UTC interval ``[since, until)`` with its source interpretation."""

    since: datetime
    until: datetime
    source: str
    widened: bool


class Time(Plugin):
    """A clock: now, a timestamp read and converted, a phrase as a UTC interval."""

    def __init__(
        self, clock: Clock | None = None, local_zone: tzinfo | None = None
    ) -> None:
        # ``clock`` and ``local_zone`` are for tests, which pin the instant
        # and the server's zone; a host makes the plugin with neither
        self.clock: Clock = clock or (lambda: datetime.now(UTC))
        self.local_zone: tzinfo = local_zone or _detect_local_zone()

    def _now(self) -> datetime:
        # whole seconds: a fraction on "now" costs tokens and says nothing;
        # a fraction that was sent (epoch milliseconds) is kept
        return self.clock().astimezone(UTC).replace(microsecond=0)

    @action(GET)
    def at(
        self,
        call: Any,
        *,
        q: str | None = None,
        zone: str | None = None,
        to: str | None = None,
        format: str | None = None,
    ) -> str:
        """Say what time it is, or read a timestamp and convert it.

        Reads ISO 8601, RFC 2822, epoch seconds or milliseconds, and
        "now", "today", "tomorrow", "yesterday", "in 3 hours", "2 days
        ago", "next monday", "friday 17:00", "tomorrow 9am".

        Args:
            q: The timestamp or expression, e.g. "2026-10-09 14:30" or
                "in 3 hours". Left out: now.
            zone: The IANA zone of a time that names none, e.g.
                "Europe/Zurich". Left out: UTC.
            to: An IANA zone to show the instant in as well, e.g. "Asia/Tokyo".
            format: A strftime format to render it with, e.g. "%Y-%m-%d %H:%M".

        Returns:
            One line each: the instant in UTC with its weekday, in the
            server's zone, and as epoch seconds; for a `q`, how far it is
            from now; then the `to` zone and the `format` line if asked for.

        Example:
            get {"path": "time/at", "q": "tomorrow 9am", "zone": "Europe/Zurich", "to": "Asia/Tokyo"}
        """
        now = self._now()
        source_zone = _zone_arg(zone, "zone") or UTC
        expr = q.strip() if isinstance(q, str) and q.strip() else None
        if expr is not None and is_window(expr):
            given = {"path": "time/window", "q": expr}
            if zone is not None:
                given["zone"] = zone
            raise BadInput(
                f"{expr!r} is a span of time, not one instant",
                next="get " + json_call(given),
            )
        # a text that is no instant is refused by the parser, with the
        # forms it reads
        instant = (
            now if expr is None else parse_instant(expr, now=now, zone=source_zone)
        )
        instant = instant.astimezone(UTC)

        lines = [
            f"utc:   {_iso_utc(instant)} ({instant.strftime('%A')})",
            f"local: {instant.astimezone(self.local_zone).isoformat()} "
            f"({_zone_label(self.local_zone, instant)})",
            f"epoch: {_epoch(instant)}",
        ]
        if expr is not None:
            lines.insert(0, f"parsed: {expr!r} → {_relative(instant, now)}")
        target = _zone_arg(to, "to")
        if target is not None:
            converted = instant.astimezone(target)
            lines.append(f"{_zone_label(target, converted)}: {converted.isoformat()}")
        if format is not None:
            if not isinstance(format, str) or not format:
                raise BadInput(
                    "`format` is a strftime string, e.g. %Y-%m-%d",
                    next=_NEXT_FORMAT,
                )
            shown = instant.astimezone(target) if target is not None else instant
            try:
                rendered = shown.strftime(format)
            except ValueError as e:
                raise BadInput(
                    f"bad strftime format {format!r}: {e}", next=_NEXT_FORMAT
                ) from e
            lines.append(f"format: {rendered}")
        return "\n".join(lines)

    @action(GET)
    def window(self, call: Any, *, q: str, zone: str | None = None) -> str:
        """Turn a date, a range or a phrase into a UTC interval.

        Reads an ISO date ("2026-10-01"), a range of two with the second
        exclusive ("2026-10-01..2026-10-15"), "recently", "last week",
        "last month", "last year", "about a month ago", "a few months
        ago", and any instant `time/at` reads, widened to its UTC day.

        Args:
            q: The date, range or phrase, e.g. "last week".
            zone: The IANA zone the dates and calendar periods are in, e.g.
                "Europe/Zurich". Left out: UTC.

        Returns:
            The interval as `since … until` in UTC with what was read and
            whether it was widened, and the two bounds again as
            `since=..., until=...` to copy; `until` is exclusive.

        Example:
            get {"path": "time/window", "q": "last week", "zone": "Europe/Zurich"}
        """
        if not isinstance(q, str) or not q.strip():
            raise BadInput("time/window needs a date or phrase", next=_NEXT_WINDOW)
        source_zone = _zone_arg(zone, "zone") or UTC
        return _render_window(
            resolve_window(q.strip(), now=self._now(), zone=source_zone)
        )


def is_window(expr: str) -> bool:
    """Whether a text names a span and not one instant: a range of dates
    or one of the fixed phrases. A bare date is an instant, its midnight."""
    low = expr.strip().lower()
    return (
        low in _WINDOW_DAYS
        or low in _WINDOW_CALENDAR
        or bool(_WINDOW_RANGE_RE.fullmatch(expr.strip()))
    )


def json_call(arguments: dict[str, Any]) -> str:
    return json.dumps(arguments, ensure_ascii=False)


# ── parsing ─────────────────────────────────────────────────────────

# ``hours`` / ``hrs`` / ``hr`` / ``h`` all map to one canonical unit; the
# canonical units then resolve to a fixed number of seconds, or (months,
# years) to a count of calendar months applied by :func:`_add_months`.
_UNIT_ALIASES: dict[str, str] = {
    alias: canon
    for canon, aliases in {
        "s": ("s", "sec", "secs", "second", "seconds"),
        "m": ("m", "min", "mins", "minute", "minutes"),
        "h": ("h", "hr", "hrs", "hour", "hours"),
        "d": ("d", "day", "days"),
        "w": ("w", "week", "weeks"),
        "mo": ("mo", "month", "months"),
        "y": ("y", "yr", "yrs", "year", "years"),
    }.items()
    for alias in aliases
}
_UNIT_SECONDS: dict[str, int] = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}
_CALENDAR_MONTHS: dict[str, int] = {"mo": 1, "y": 12}
_UNIT_RE = r"(?:s|secs?|seconds?|m|mins?|minutes?|h|hrs?|hours?|d|days?|w|weeks?|mo|months?|y|yrs?|years?)"
# ``3 hours``, ``2h``, ``1 day 3 hours``, ``2h30m``: one or more (number,
# unit) pairs, whitespace / commas / ``and`` between them optional.
_SPAN_RE = re.compile(
    rf"^(?:\s*(?:,|and)?\s*(\d+(?:\.\d+)?)\s*({_UNIT_RE})(?![a-z]))+\s*$", re.IGNORECASE
)
_SPAN_PART_RE = re.compile(rf"(\d+(?:\.\d+)?)\s*({_UNIT_RE})(?![a-z])", re.IGNORECASE)
_IN_RE = re.compile(r"^in\s+(.+)$", re.IGNORECASE)
_AGO_RE = re.compile(r"^(.+?)\s+ago$", re.IGNORECASE)
_FROM_NOW_RE = re.compile(r"^(.+?)\s+from\s+now$", re.IGNORECASE)
_WEEKDAY_RE = re.compile(
    r"^(?:(next|last|this)\s+)?"
    r"(mon(?:day)?|tue(?:s(?:day)?)?|wed(?:nesday)?|thu(?:rs(?:day)?)?|"
    r"fri(?:day)?|sat(?:urday)?|sun(?:day)?)$",
    re.IGNORECASE,
)
_WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
# ``friday 17:00`` / ``tomorrow at 9am``: a day phrase plus a time of day.
_DAY_TIME_RE = re.compile(
    r"^(?P<day>.+?)\s+(?:at\s+)?(?P<tod>\d{1,2}(?::\d{2}(?::\d{2})?)?(?:\s*[ap]m)?)$",
    re.IGNORECASE,
)
_EPOCH_RE = re.compile(r"^@?(\d{9,})(?:\.(\d+))?$")
_ZONEINFO_KEY_RE = re.compile(r"zoneinfo[^/]*/(.+)$")
_TRAILING_ZONE_RE = re.compile(
    r"^(.*\S)\s+([A-Za-z_]+(?:/[A-Za-z0-9_+\-]+)+|UTC|GMT|Z)$"
)
# Common non-ISO spellings. Date-only and date+time variants are
# generated from these in :func:`_strptime_formats`.
_DATE_FORMATS = (
    "%Y/%m/%d",
    "%d.%m.%Y",
    "%d %b %Y",
    "%d %B %Y",
    "%b %d %Y",
    "%B %d %Y",
    "%b %d, %Y",
    "%B %d, %Y",
    "%Y %b %d",
    "%Y %B %d",
)
_TIME_FORMATS = ("%H:%M", "%H:%M:%S", "%I:%M %p", "%I %p")


def _strptime_formats() -> tuple[str, ...]:
    out: list[str] = []
    for d in _DATE_FORMATS:
        out.append(d)
        out.extend(f"{d} {t}" for t in _TIME_FORMATS)
    return tuple(out)


_STRPTIME_FORMATS = _strptime_formats()


def _window_error(expr: str, detail: str) -> BadInput:
    return BadInput(
        f"could not resolve time window {expr!r}: {detail}. Accepted: ISO 8601 "
        "date (2026-10-01), date range (2026-10-01..2026-10-15, until exclusive), "
        "recently / last week / last month / about a month ago / around a month ago / "
        "a few months ago / last year; or exact points: ISO 8601 timestamps, "
        "RFC 2822, epoch seconds or millis, now / today / tomorrow / yesterday / "
        "in 3 hours / 2 days ago / next monday / friday 17:00 / tomorrow 9am / "
        "9 Oct 2026 14:30.",
        next=_NEXT_WINDOW,
    )


def resolve_window(expr: str, *, now: datetime, zone: tzinfo) -> TimeWindow:
    """Resolve a phrase to UTC bounds without consulting a clock or model.

    Date ranges use an exclusive right endpoint; a single date spans its
    whole source-zone day. Calendar windows are exact (not widened), while
    fuzzy elapsed-day phrases and exact points expanded to UTC days carry
    ``widened=True``. ``source`` preserves the supplied phrase verbatim.
    A naive injected clock is UTC, never the host's local time.
    """
    text = expr.strip()
    low = text.lower()
    now = now.replace(tzinfo=UTC) if now.tzinfo is None else now.astimezone(UTC)
    widened = False
    try:
        if ".." in text:
            parts = text.split("..")
            if len(parts) != 2 or any(
                _ISO_WINDOW_DATE_RE.fullmatch(part.strip()) is None for part in parts
            ):
                raise ValueError("a range needs two ISO dates")
            since, until = (
                datetime.combine(date.fromisoformat(part.strip()), time(), zone)
                for part in parts
            )
        elif _ISO_WINDOW_DATE_RE.fullmatch(text):
            since = datetime.combine(date.fromisoformat(text), time(), zone)
            until = since + timedelta(days=1)
        elif low in _WINDOW_DAYS:
            older, newer = _WINDOW_DAYS[low]
            since, until = now - timedelta(days=older), now - timedelta(days=newer)
            widened = True
        elif low in _WINDOW_CALENDAR:
            local_now = now.astimezone(zone)
            midnight = datetime.combine(local_now.date(), time(), zone)
            if low == "last week":
                until = midnight - timedelta(days=midnight.weekday())
                since = until - timedelta(days=7)
            elif low == "last month":
                until = midnight.replace(day=1)
                since = _add_months(until, -1)
            else:
                until = midnight.replace(month=1, day=1)
                since = until.replace(year=until.year - 1)
        else:
            instant = parse_instant(text, now=now, zone=zone).astimezone(UTC)
            since = instant.replace(hour=0, minute=0, second=0, microsecond=0)
            until = since + timedelta(days=1)
            widened = True
        since, until = since.astimezone(UTC), until.astimezone(UTC)
        if since >= until:
            raise ValueError("since must precede the exclusive until bound")
    except (BadInput, ValueError, OverflowError, OSError) as e:
        # BadInput is the point parser's refusal; in precis it was a
        # ValueError too, here it is not, so it is named
        # the point parser's own list of forms is part of the list below
        detail = (
            e.message.split(". Accepted:")[0] if isinstance(e, BadInput) else str(e)
        )
        raise _window_error(expr, detail) from e
    return TimeWindow(since=since, until=until, source=expr, widened=widened)


def parse_instant(expr: str, *, now: datetime, zone: tzinfo) -> datetime:
    """Parse ``expr`` to an aware datetime.

    ``now`` anchors relative expressions; ``zone`` is applied to a naive
    result (``2026-10-09 14:30``, ``today``): the caller passes UTC
    unless a ``zone`` was given. Raises :class:`BadInput`
    listing the accepted shapes on a miss.
    """
    text = expr.strip()
    if not text:
        raise BadInput("time: empty expression", next=_NEXT_NOW)
    zone_given = False
    # ``2026-10-09 14:30 Europe/Zurich``: a trailing zone token overrides
    # ``zone`` for this input only.
    m = _TRAILING_ZONE_RE.match(text)
    if m is not None:
        tz = _try_zone(m.group(2))
        if tz is not None:
            text, zone = m.group(1), tz
            zone_given = True
    low = text.lower()
    local_now = now.astimezone(zone)

    if low == "now":
        return now
    day = _day_phrase(low, local_now, zone)
    if day is not None:
        return day
    m = _DAY_TIME_RE.match(low)
    if m is not None:
        tod = _time_of_day(m.group("tod"))
        base = _day_phrase(m.group("day"), local_now, zone)
        if tod is not None and base is not None:
            return datetime.combine(base.date(), tod, zone)
    rel = _relative_span(low)
    if rel is not None:
        if zone_given:
            raise BadInput(
                f"time: {text!r} is relative to the clock, so a zone suffix "
                "has no effect; drop it and give `to` an IANA zone to show "
                "the result in that zone.",
                next=_NEXT_CONVERT,
            )
        sign, span = rel
        return _shift(now, span, sign)
    m = _EPOCH_RE.match(text)
    if m is not None:
        digits, frac = m.group(1), m.group(2)
        secs = float(f"{digits}.{frac or 0}")
        if len(digits) >= 13:  # milliseconds
            secs /= 1000.0
        try:
            return datetime.fromtimestamp(secs, UTC)
        except (OverflowError, OSError, ValueError) as e:
            raise BadInput(f"epoch out of range: {text!r}", next=_NEXT_PARSE) from e
    parsed = _parse_absolute(text)
    if parsed is None:
        raise BadInput(
            f"could not parse time expression {text!r}. Accepted: ISO 8601 "
            "(2026-10-09T14:30:00Z, 2026-10-09 14:30, 2026-10-09), RFC 2822, "
            "epoch seconds or millis, or now / today / tomorrow / yesterday / "
            "in 3 hours / 2 days ago / next monday / friday 17:00 / tomorrow 9am / 9 Oct 2026 14:30.",
            next=_NEXT_PARSE,
        )
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=zone)
    return parsed


def _day_phrase(low: str, local_now: datetime, zone: tzinfo) -> datetime | None:
    """``today`` / ``tomorrow`` / ``yesterday`` / ``[next|last|this] <weekday>``
    → midnight of that day in ``zone``; ``None`` if ``low`` is neither."""
    if low in ("today", "tomorrow", "yesterday"):
        shift = {"today": 0, "tomorrow": 1, "yesterday": -1}[low]
        return datetime.combine(local_now.date() + timedelta(days=shift), time(), zone)
    m = _WEEKDAY_RE.match(low)
    if m is not None:
        return _weekday(local_now, m.group(1), m.group(2)[:3], zone)
    return None


def _time_of_day(text: str) -> time | None:
    norm = re.sub(r"\s*([AP]M)$", r" \1", text.strip().upper())
    for fmt in _TIME_FORMATS:
        try:
            return datetime.strptime(norm, fmt).time()
        except ValueError:
            continue
    return None


def _parse_absolute(text: str) -> datetime | None:
    # ``Z`` is accepted by fromisoformat on 3.11+, but a lowercase ``z``
    # or a trailing `` UTC`` is not: normalise those two spellings.
    iso = re.sub(r"(?i)z$", "+00:00", text)
    try:
        return datetime.fromisoformat(iso)
    except ValueError:
        pass
    try:
        return datetime.combine(date.fromisoformat(text), time())
    except ValueError:
        pass
    for fmt in _STRPTIME_FORMATS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    try:
        return parsedate_to_datetime(text)
    except (TypeError, ValueError, IndexError):
        return None


def _relative_span(low: str) -> tuple[int, dict[str, float]] | None:
    """``in 3 hours`` → ``(+1, span)``; ``2 days ago`` → ``(-1, span)``;
    ``3h from now`` → ``(+1, span)``. ``span`` maps ``seconds`` and
    ``months`` to float totals."""
    for pattern, sign in ((_IN_RE, 1), (_FROM_NOW_RE, 1), (_AGO_RE, -1)):
        m = pattern.match(low)
        if m is None or not _SPAN_RE.match(m.group(1)):
            continue
        span = {"seconds": 0.0, "months": 0.0}
        for num, unit in _SPAN_PART_RE.findall(m.group(1)):
            key = _UNIT_ALIASES[unit.lower()]
            if key in _UNIT_SECONDS:
                span["seconds"] += float(num) * _UNIT_SECONDS[key]
            else:
                span["months"] += float(num) * _CALENDAR_MONTHS[key]
        return sign, span
    return None


def _shift(now: datetime, span: dict[str, float], sign: int) -> datetime:
    out = now + timedelta(seconds=sign * span["seconds"])
    months = round(span["months"])
    if months:
        out = _add_months(out, sign * months)
    return out


def _add_months(dt: datetime, months: int) -> datetime:
    """Calendar month arithmetic with end-of-month clamping (Jan 31 + 1
    month → Feb 28/29), the convention agents expect from "in 1 month"."""
    total = dt.year * 12 + (dt.month - 1) + months
    year, month = divmod(total, 12)
    month += 1
    day = min(dt.day, calendar.monthrange(year, month)[1])
    return dt.replace(year=year, month=month, day=day)


def _weekday(
    local_now: datetime, qualifier: str | None, day: str, zone: tzinfo
) -> datetime:
    """``next monday`` / ``monday`` → the next such day strictly after today;
    ``last monday`` → the most recent one strictly before today; ``this
    monday`` → this calendar week's (Mon-Sun) occurrence. Midnight in
    ``zone``."""
    target = _WEEKDAYS.index(day)
    today = local_now.date()
    delta = (target - today.weekday()) % 7
    if qualifier == "last":
        delta = delta - 7 if delta else -7
    elif qualifier == "this":
        delta = target - today.weekday()
    elif delta == 0:
        delta = 7
    return datetime.combine(today + timedelta(days=delta), time(), zone)


# ── zones ───────────────────────────────────────────────────────────


def _try_zone(name: str) -> tzinfo | None:
    if name.upper() in ("UTC", "Z", "GMT"):
        return UTC
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return None


def _zone_arg(value: Any, key: str) -> tzinfo | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise BadInput(f"`{key}` is an IANA zone name", next=_NEXT_CONVERT)
    tz = _try_zone(value.strip())
    if tz is None:
        raise BadInput(
            f"unknown zone {value!r}: use an IANA name such as "
            "'Europe/Zurich', 'America/New_York', 'Asia/Tokyo', or 'UTC'",
            next=_NEXT_CONVERT,
        )
    return tz


def _detect_local_zone() -> tzinfo:
    """The server's zone as an IANA :class:`ZoneInfo` when discoverable
    (``TZ`` env, then the ``/etc/localtime`` symlink), else the fixed
    offset the C library reports: still correct, named by abbreviation."""
    tz_env = os.environ.get("TZ", "").strip().lstrip(":")
    if tz_env:
        tz = _try_zone(tz_env)
        if tz is not None:
            return tz
    # ``/etc/localtime`` is a symlink into a zoneinfo tree on Linux and
    # macOS; the key is whatever follows the ``zoneinfo…/`` directory.
    # Read the raw link first (macOS's fully-resolved path lands in
    # ``zoneinfo.default/``), then the resolved one.
    localtime = Path("/etc/localtime")
    candidates: list[str] = []
    try:
        if localtime.is_symlink():
            candidates.append(os.readlink(localtime))
        candidates.append(localtime.resolve().as_posix())
    except OSError:
        pass
    for path in candidates:
        m = _ZONEINFO_KEY_RE.search(path)
        if m is not None:
            tz = _try_zone(m.group(1))
            if tz is not None:
                return tz
    return datetime.now(UTC).astimezone().tzinfo or UTC


def _zone_label(tz: tzinfo, at: datetime) -> str:
    key = getattr(tz, "key", None)
    if isinstance(key, str):
        return key
    if tz is UTC:
        return "UTC"
    return at.astimezone(tz).tzname() or "local"


# ── rendering ───────────────────────────────────────────────────────


def _render_window(window: TimeWindow) -> str:
    since, until = _iso_utc(window.since), _iso_utc(window.until)
    widening = ", widened" if window.widened else ""
    return (
        f"window: {since} … {until} (from {window.source!r}{widening})\n"
        f"since={since!r}, until={until!r} (until exclusive)"
    )


def _iso_utc(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _epoch(dt: datetime) -> str:
    ts = dt.timestamp()
    return str(int(ts)) if ts == int(ts) else f"{ts:.3f}"


def _relative(instant: datetime, now: datetime) -> str:
    """``in 3h`` / ``2d 4h ago`` / ``now``: the parsed instant relative to
    the clock, so an agent sees at a glance which way it resolved."""
    delta = round((instant - now).total_seconds())
    if delta == 0:
        return "now"
    mag = abs(delta)
    parts: list[str] = []
    for label, size in (("d", 86400), ("h", 3600), ("m", 60), ("s", 1)):
        n, mag = divmod(mag, size)
        if n:
            parts.append(f"{n}{label}")
        if len(parts) == 2:
            break
    span = " ".join(parts)
    return f"in {span}" if delta > 0 else f"{span} ago"
