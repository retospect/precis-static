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

import calendar as calendar
import json as json
import os as os
import re as re
from collections.abc import Callable as Callable
from dataclasses import dataclass as dataclass
from datetime import UTC as UTC
from datetime import date as date
from datetime import datetime as datetime
from datetime import time as time
from datetime import timedelta as timedelta
from datetime import tzinfo as tzinfo
from email.utils import parsedate_to_datetime as parsedate_to_datetime
from pathlib import Path as Path
from typing import Any as Any
from zoneinfo import ZoneInfo as ZoneInfo
from zoneinfo import ZoneInfoNotFoundError as ZoneInfoNotFoundError

from mcp_dispatch import GET as GET
from mcp_dispatch import Plugin as Plugin
from mcp_dispatch import action as action

from precis_static._refuse import BadInput as BadInput

# Re-export the names previously defined or imported in this module.
from ._hints import _NEXT_CONVERT as _NEXT_CONVERT
from ._hints import _NEXT_FORMAT as _NEXT_FORMAT
from ._hints import _NEXT_NOW as _NEXT_NOW
from ._hints import _NEXT_PARSE as _NEXT_PARSE
from ._hints import _NEXT_WINDOW as _NEXT_WINDOW
from .instant import _AGO_RE as _AGO_RE
from .instant import _CALENDAR_MONTHS as _CALENDAR_MONTHS
from .instant import _DATE_FORMATS as _DATE_FORMATS
from .instant import _DAY_TIME_RE as _DAY_TIME_RE
from .instant import _EPOCH_RE as _EPOCH_RE
from .instant import _FROM_NOW_RE as _FROM_NOW_RE
from .instant import _IN_RE as _IN_RE
from .instant import _SPAN_PART_RE as _SPAN_PART_RE
from .instant import _SPAN_RE as _SPAN_RE
from .instant import _STRPTIME_FORMATS as _STRPTIME_FORMATS
from .instant import _TIME_FORMATS as _TIME_FORMATS
from .instant import _TRAILING_ZONE_RE as _TRAILING_ZONE_RE
from .instant import _UNIT_ALIASES as _UNIT_ALIASES
from .instant import _UNIT_RE as _UNIT_RE
from .instant import _UNIT_SECONDS as _UNIT_SECONDS
from .instant import _WEEKDAY_RE as _WEEKDAY_RE
from .instant import _WEEKDAYS as _WEEKDAYS
from .instant import _add_months as _add_months
from .instant import _day_phrase as _day_phrase
from .instant import _parse_absolute as _parse_absolute
from .instant import _relative_span as _relative_span
from .instant import _shift as _shift
from .instant import _strptime_formats as _strptime_formats
from .instant import _time_of_day as _time_of_day
from .instant import _weekday as _weekday
from .instant import parse_instant as parse_instant
from .render import _epoch as _epoch
from .render import _iso_utc as _iso_utc
from .render import _relative as _relative
from .render import _render_window as _render_window
from .window import _ISO_WINDOW_DATE_RE as _ISO_WINDOW_DATE_RE
from .window import _WINDOW_CALENDAR as _WINDOW_CALENDAR
from .window import _WINDOW_DAYS as _WINDOW_DAYS
from .window import _WINDOW_RANGE_RE as _WINDOW_RANGE_RE
from .window import TimeWindow as TimeWindow
from .window import _window_error as _window_error
from .window import is_window as is_window
from .window import resolve_window as resolve_window
from .zones import _ZONEINFO_KEY_RE as _ZONEINFO_KEY_RE
from .zones import _detect_local_zone as _detect_local_zone
from .zones import _try_zone as _try_zone
from .zones import _zone_arg as _zone_arg
from .zones import _zone_label as _zone_label

Clock = Callable[[], datetime]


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


def json_call(arguments: dict[str, Any]) -> str:
    return json.dumps(arguments, ensure_ascii=False)
