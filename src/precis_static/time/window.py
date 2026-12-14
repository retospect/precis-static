"""Recognize date ranges and resolve phrases as exclusive-ended UTC intervals."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo

from precis_static import BadInput

from ._hints import _NEXT_WINDOW
from .instant import _add_months, parse_instant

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


def is_window(expr: str) -> bool:
    """Whether a text names a span and not one instant: a range of dates
    or one of the fixed phrases. A bare date is an instant, its midnight."""
    low = expr.strip().lower()
    return (
        low in _WINDOW_DAYS
        or low in _WINDOW_CALENDAR
        or bool(_WINDOW_RANGE_RE.fullmatch(expr.strip()))
    )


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


def _calendar_bounds(
    phrase: str, now: datetime, zone: tzinfo
) -> tuple[datetime, datetime]:
    """Return local midnight bounds for the preceding week, month or year."""
    midnight = datetime.combine(now.astimezone(zone).date(), time(), zone)
    if phrase == "last week":
        until = midnight - timedelta(days=midnight.weekday())
        return until - timedelta(days=7), until
    if phrase == "last month":
        until = midnight.replace(day=1)
        return _add_months(until, -1), until
    until = midnight.replace(month=1, day=1)
    return until.replace(year=until.year - 1), until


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
            since, until = _calendar_bounds(low, now, zone)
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
