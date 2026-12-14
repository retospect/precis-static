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

import json
from collections.abc import Callable
from datetime import UTC, datetime, tzinfo
from typing import Any

from mcp_dispatch import GET, Plugin, action

from precis_static import BadInput

from ._hints import _NEXT_FORMAT, _NEXT_WINDOW
from .instant import parse_instant
from .render import _epoch, _iso_utc, _relative, _render_window
from .window import TimeWindow, is_window, resolve_window
from .zones import _detect_local_zone, _zone_arg, _zone_label

__all__ = ["Time", "TimeWindow", "is_window", "parse_instant", "resolve_window"]

Clock = Callable[[], datetime]


def _format_instant(shown: datetime, fmt: str) -> str:
    if not isinstance(fmt, str) or not fmt:
        raise BadInput(
            "`format` is a strftime string, e.g. %Y-%m-%d",
            next=_NEXT_FORMAT,
        )
    try:
        return shown.strftime(fmt)
    except ValueError as e:
        raise BadInput(f"bad strftime format {fmt!r}: {e}", next=_NEXT_FORMAT) from e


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
        shown = instant
        if target is not None:
            shown = instant.astimezone(target)
            lines.append(f"{_zone_label(target, shown)}: {shown.isoformat()}")
        if format is not None:
            lines.append(f"format: {_format_instant(shown, format)}")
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


def json_call(arguments: dict[str, Any]) -> str:
    return json.dumps(arguments, ensure_ascii=False)
