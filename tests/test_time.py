"""``time/at``: the clock, a timestamp read, converted and formatted.

Ported from ``tests/test_time.py`` of precis-mcp. Every test pins the clock
(``2026-10-09T14:30:00Z``, a Friday) and the server's zone (``Europe/Zurich``,
UTC+2 on that date), so nothing here reads the wall clock or the host's zone.
What was ``args={'from': ...}`` is ``zone``; ``to`` and ``format`` are plain
arguments.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from mcp_dispatch import DispatchError, Registry

from precis_static._refuse import BadInput
from precis_static.time import Time, parse_instant
from tests.conftest import Get
from tests.helpers import NOW, ZURICH, clock, lines

HINT_PARSE = 'get {"path": "time/at", "q": "2026-10-09T14:30:00Z"}'
HINT_CONVERT = 'get {"path": "time/at", "q": "now", "to": "Asia/Tokyo"}'
HINT_FORMAT = 'get {"path": "time/at", "format": "%Y-%m-%d %H:%M"}'

# ── now ─────────────────────────────────────────────────────────────


def test_no_args_returns_now_utc_local_epoch(get: Get) -> None:
    answer = get("time/at")
    assert answer == (
        "utc:   2026-10-09T14:30:00Z (Friday)\n"
        "local: 2026-10-09T16:30:00+02:00 (Europe/Zurich)\n"
        f"epoch: {int(NOW.timestamp())}"
    )
    assert "parsed" not in lines(answer)


def test_clock_is_read_per_call() -> None:
    ticks = iter([NOW, NOW.replace(hour=15)])
    plugin = Time(clock=lambda: next(ticks), local_zone=ZURICH)
    assert "14:30:00Z" in plugin.at(None)
    assert "15:30:00Z" in plugin.at(None)


def test_default_clock_is_aware_utc() -> None:
    utc_line = lines(Time().at(None))["utc"]
    assert utc_line.endswith(")") and "Z (" in utc_line
    stamp = utc_line.split(" ")[0]
    assert datetime.fromisoformat(stamp).tzinfo is not None


def test_now_has_no_fraction_of_a_second() -> None:
    plugin = Time(clock=lambda: NOW.replace(microsecond=123456), local_zone=ZURICH)
    assert lines(plugin.at(None))["utc"] == "2026-10-09T14:30:00Z (Friday)"


# ── parse ───────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("q", "expected"),
    [
        ("now", "2026-10-09T14:30:00Z"),
        ("2026-10-09T12:30:00Z", "2026-10-09T12:30:00Z"),
        ("2026-10-09T14:30:00+02:00", "2026-10-09T12:30:00Z"),
        ("2026-10-09 14:30", "2026-10-09T14:30:00Z"),  # no zone: UTC
        ("2026-10-09", "2026-10-09T00:00:00Z"),
        ("20261009", "2026-10-09T00:00:00Z"),
        ("Fri, 09 Oct 2026 14:30:00 +0200", "2026-10-09T12:30:00Z"),
        ("Fri, 09 Oct 2026 14:30:00 GMT", "2026-10-09T14:30:00Z"),
        ("9 Oct 2026 14:30", "2026-10-09T14:30:00Z"),
        ("Oct 9, 2026", "2026-10-09T00:00:00Z"),
        ("2026/10/09 2:30 pm", "2026-10-09T14:30:00Z"),
        ("09.10.2026", "2026-10-09T00:00:00Z"),
        ("1791549000", "2026-10-09T12:30:00Z"),
        ("@1791549000", "2026-10-09T12:30:00Z"),
        ("1791549000500", "2026-10-09T12:30:00.500000Z"),  # milliseconds
        ("today", "2026-10-09T00:00:00Z"),
        ("tomorrow", "2026-10-10T00:00:00Z"),
        ("yesterday", "2026-10-08T00:00:00Z"),
        ("in 3 hours", "2026-10-09T17:30:00Z"),
        ("in 45 min", "2026-10-09T15:15:00Z"),
        ("2 days ago", "2026-10-07T14:30:00Z"),
        ("1 day 3 hours from now", "2026-10-10T17:30:00Z"),
        ("2h30m ago", "2026-10-09T12:00:00Z"),
        ("in 1 week", "2026-10-16T14:30:00Z"),
        ("in 1 month", "2026-11-09T14:30:00Z"),
        ("in 2 years", "2028-10-09T14:30:00Z"),
        ("next monday", "2026-10-12T00:00:00Z"),
        ("monday", "2026-10-12T00:00:00Z"),
        ("friday", "2026-10-16T00:00:00Z"),  # today is Friday: the next one
        ("last friday", "2026-10-02T00:00:00Z"),
        ("this wed", "2026-10-07T00:00:00Z"),
        ("next friday 17:00", "2026-10-16T17:00:00Z"),
        ("friday 17:00", "2026-10-16T17:00:00Z"),
        ("tomorrow 17:00", "2026-10-10T17:00:00Z"),
        ("tomorrow at 9am", "2026-10-10T09:00:00Z"),
        ("today 08:15:30", "2026-10-09T08:15:30Z"),
        ("last friday 5 pm", "2026-10-02T17:00:00Z"),
    ],
)
def test_parse_shapes(get: Get, q: str, expected: str) -> None:
    out = lines(get("time/at", q=q))
    assert out["utc"].startswith(expected), out["utc"]
    assert out["parsed"].startswith(repr(q))


def test_parsed_line_shows_offset_from_now(get: Get) -> None:
    assert lines(get("time/at", q="in 3 hours"))["parsed"].endswith("→ in 3h")
    assert lines(get("time/at", q="2h30m ago"))["parsed"].endswith("→ 2h 30m ago")
    assert lines(get("time/at", q="now"))["parsed"].endswith("→ now")


def test_month_arithmetic_clamps_to_month_end() -> None:
    jan31 = datetime(2026, 1, 31, 12, tzinfo=UTC)
    assert parse_instant("in 1 month", now=jan31, zone=UTC) == datetime(
        2026, 2, 28, 12, tzinfo=UTC
    )


def test_trailing_zone_token_sets_the_input_zone(get: Get) -> None:
    answer = get("time/at", q="2026-10-09 16:30 Europe/Zurich")
    assert "utc:   2026-10-09T14:30:00Z" in answer
    assert "utc:   2026-10-09T14:30:00Z" in get("time/at", q="2026-10-09 14:30 UTC")


def test_zone_sets_the_input_zone(get: Get) -> None:
    answer = get("time/at", q="2026-10-09 14:30", zone="America/New_York")
    assert "utc:   2026-10-09T18:30:00Z" in answer


def test_today_is_midnight_in_the_zone(get: Get) -> None:
    # 14:30Z on Oct 9 is already Oct 9 23:30 in Tokyo; "today" there is
    # Oct 9 00:00 JST = Oct 8 15:00Z.
    answer = get("time/at", q="today", zone="Asia/Tokyo")
    assert "utc:   2026-10-08T15:00:00Z" in answer


@pytest.mark.parametrize(
    "bad", ["garbage", "in 3 parsecs", "2026-13-45", "someday", "in", "ago"]
)
def test_unparseable_raises_bad_input_with_next(get: Get, bad: str) -> None:
    with pytest.raises(BadInput) as refused:
        get("time/at", q=bad)
    assert refused.value.render() == (
        f"[error:BadInput] could not parse time expression {bad!r}. Accepted: "
        "ISO 8601 (2026-10-09T14:30:00Z, 2026-10-09 14:30, 2026-10-09), RFC 2822, "
        "epoch seconds or millis, or now / today / tomorrow / yesterday / "
        "in 3 hours / 2 days ago / next monday / friday 17:00 / tomorrow 9am / "
        "9 Oct 2026 14:30.\n"
        f"hint: {HINT_PARSE}"
    )


def test_blank_q_is_now(get: Get) -> None:
    assert get("time/at", q="   ") == get("time/at")


# ── convert / format ────────────────────────────────────────────────


def test_to_adds_a_zone_line(get: Get) -> None:
    out = lines(get("time/at", to="Asia/Tokyo"))
    assert out["Asia/Tokyo"] == "2026-10-09T23:30:00+09:00"
    # the three standard lines are still there
    assert out["utc"].startswith("2026-10-09T14:30:00Z")
    assert set(out) == {"utc", "local", "epoch", "Asia/Tokyo"}


def test_to_utc_is_labelled_utc(get: Get) -> None:
    assert lines(get("time/at", to="UTC"))["UTC"] == "2026-10-09T14:30:00+00:00"


def test_format_renders_utc_by_default(get: Get) -> None:
    out = lines(get("time/at", format="%Y-%m-%d %H:%M %Z"))
    assert out["format"] == "2026-10-09 14:30 UTC"


def test_format_follows_the_to_zone(get: Get) -> None:
    out = lines(
        get(
            "time/at",
            q="tomorrow",
            to="America/Los_Angeles",
            format="%a %d %b %H:%M %Z",
        )
    )
    assert out["format"] == "Fri 09 Oct 17:00 PDT"


def test_the_example_of_the_help(get: Get) -> None:
    answer = get("time/at", q="tomorrow 9am", zone="Europe/Zurich", to="Asia/Tokyo")
    assert answer == (
        "parsed: 'tomorrow 9am' → in 16h 30m\n"
        "utc:   2026-10-10T07:00:00Z (Saturday)\n"
        "local: 2026-10-10T09:00:00+02:00 (Europe/Zurich)\n"
        "epoch: 1791615600\n"
        "Asia/Tokyo: 2026-10-10T16:00:00+09:00"
    )


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (
            {"to": "Mars/Olympus"},
            "unknown zone 'Mars/Olympus': use an IANA name such as 'Europe/Zurich',"
            " 'America/New_York', 'Asia/Tokyo', or 'UTC'",
        ),
        (
            {"to": "PDT"},
            "unknown zone 'PDT': use an IANA name such as 'Europe/Zurich',"
            " 'America/New_York', 'Asia/Tokyo', or 'UTC'",
        ),
        ({"zone": ""}, "`zone` is an IANA zone name"),
        ({"to": "  "}, "`to` is an IANA zone name"),
    ],
)
def test_bad_zone_raises_bad_input(
    get: Get, arguments: dict[str, str], message: str
) -> None:
    with pytest.raises(BadInput) as refused:
        get("time/at", **arguments)
    assert refused.value.message == message
    assert refused.value.hint == HINT_CONVERT


def test_a_zone_that_is_no_text_is_refused(registry: Registry) -> None:
    # by the type hint, before the action runs
    with pytest.raises(DispatchError) as refused:
        registry.resolve("get", {"path": "time/at", "to": 3})
    assert refused.value.code == "BadInput"
    assert "`to`" in refused.value.message
    # and by the action itself, called by hand
    not_text: Any = 3
    with pytest.raises(BadInput) as by_hand:
        clock().at(None, to=not_text)
    assert by_hand.value.hint == HINT_CONVERT


def test_bad_format_raises_bad_input(get: Get, registry: Registry) -> None:
    with pytest.raises(BadInput) as refused:
        get("time/at", format="")
    assert refused.value.render() == (
        "[error:BadInput] `format` is a strftime string, e.g. %Y-%m-%d\n"
        f"hint: {HINT_FORMAT}"
    )
    with pytest.raises(DispatchError, match="`format`"):
        registry.resolve("get", {"path": "time/at", "format": 42})
    not_text: Any = 42
    with pytest.raises(BadInput):
        clock().at(None, format=not_text)


# ── what precis's tests pinned that is still here ───────────────────


def test_relative_span_with_zone_suffix_is_refused(get: Get) -> None:
    """'in 3 hours Europe/Zurich' once dropped the zone without a word."""
    with pytest.raises(BadInput, match="zone suffix") as refused:
        get("time/at", q="in 3 hours Europe/Zurich")
    assert refused.value.hint == HINT_CONVERT


def test_weekday_time_honours_trailing_zone(get: Get) -> None:
    out = lines(get("time/at", q="friday 17:00 Europe/Zurich"))
    assert out["utc"].startswith("2026-10-16T15:00:00Z"), out["utc"]


def test_epoch_out_of_range_is_refused(get: Get) -> None:
    with pytest.raises(BadInput) as refused:
        get("time/at", q="99999999999999999999999")
    assert refused.value.hint == HINT_PARSE
