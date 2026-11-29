"""Follow-up calls supplied with time parsing and formatting refusals."""

from __future__ import annotations

_NEXT_NOW = 'get {"path": "time/at"}'
_NEXT_PARSE = 'get {"path": "time/at", "q": "2026-10-09T14:30:00Z"}'
_NEXT_CONVERT = 'get {"path": "time/at", "q": "now", "to": "Asia/Tokyo"}'
_NEXT_FORMAT = 'get {"path": "time/at", "format": "%Y-%m-%d %H:%M"}'
_NEXT_WINDOW = 'get {"path": "time/window", "q": "2026-10-01..2026-10-15"}'
