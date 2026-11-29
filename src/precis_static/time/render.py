"""Format instants and time windows for time action responses."""

from __future__ import annotations

from datetime import UTC, datetime

from .window import TimeWindow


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
