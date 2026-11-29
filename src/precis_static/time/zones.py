"""Look up, discover and name time zones."""

from __future__ import annotations

import os
import re
from datetime import UTC, datetime, tzinfo
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from precis_static._refuse import BadInput

from ._hints import _NEXT_CONVERT

_ZONEINFO_KEY_RE = re.compile(r"zoneinfo[^/]*/(.+)$")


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
