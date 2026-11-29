"""``time/window``: a phrase as a UTC interval; ``time/at`` stays one instant.

Ported from ``tests/test_time_window.py`` of precis-mcp. There one ``get``
answered both and switched on the wording; here a span sent to ``time/at`` is
refused and the hint is the ``time/window`` call with the same ``q``.
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest
from mcp_dispatch import Bound, DispatchError, Registry

from precis_static._refuse import BadInput
from precis_static.time import TimeWindow, is_window, resolve_window
from tests.helpers import clock

NOW = datetime(2026, 11, 3, 12, tzinfo=UTC)
JANUARY = datetime(2026, 1, 15, 12, tzinfo=UTC)
HINT_WINDOW = 'get {"path": "time/window", "q": "2026-10-01..2026-10-15"}'


@pytest.mark.parametrize(
    ("expr", "now", "since", "until", "widened"),
    [
        ("recently", NOW, "2026-10-20T12:00:00Z", "2026-11-03T12:00:00Z", True),
        ("last week", JANUARY, "2026-01-05T00:00:00Z", "2026-01-12T00:00:00Z", False),
        ("last month", JANUARY, "2025-12-01T00:00:00Z", "2026-01-01T00:00:00Z", False),
        (
            "about a month ago",
            NOW,
            "2026-08-05T12:00:00Z",
            "2026-10-04T12:00:00Z",
            True,
        ),
        (
            "around a month ago",
            NOW,
            "2026-08-05T12:00:00Z",
            "2026-10-04T12:00:00Z",
            True,
        ),
        (
            "a few months ago",
            NOW,
            "2026-05-07T12:00:00Z",
            "2026-09-04T12:00:00Z",
            True,
        ),
        ("last year", JANUARY, "2025-01-01T00:00:00Z", "2026-01-01T00:00:00Z", False),
        ("2026-10-01", NOW, "2026-10-01T00:00:00Z", "2026-10-02T00:00:00Z", False),
        (
            "2026-10-01..2026-10-15",
            NOW,
            "2026-10-01T00:00:00Z",
            "2026-10-15T00:00:00Z",
            False,
        ),
        ("2 days ago", NOW, "2026-11-01T00:00:00Z", "2026-11-02T00:00:00Z", True),
        (
            "2026-10-01T00:30:00+02:00",
            NOW,
            "2026-09-30T00:00:00Z",
            "2026-10-01T00:00:00Z",
            True,
        ),
    ],
)
def test_resolve_window_shapes(
    expr: str, now: datetime, since: str, until: str, widened: bool
) -> None:
    window = resolve_window(expr, now=now, zone=UTC)
    assert isinstance(window, TimeWindow)
    assert window.since == datetime.fromisoformat(since)
    assert window.until == datetime.fromisoformat(until)
    assert window.since.tzinfo is UTC
    assert window.until.tzinfo is UTC
    assert window.source == expr
    assert window.widened is widened


@pytest.mark.parametrize(
    ("expr", "now", "since", "until"),
    [
        (
            "last week",
            datetime(2026, 1, 5, tzinfo=UTC),
            "2025-12-29T00:00:00Z",
            "2026-01-05T00:00:00Z",
        ),
        (
            "last month",
            datetime(2024, 3, 1, tzinfo=UTC),
            "2024-02-01T00:00:00Z",
            "2024-03-01T00:00:00Z",
        ),
        (
            "last year",
            datetime(2025, 1, 1, tzinfo=UTC),
            "2024-01-01T00:00:00Z",
            "2025-01-01T00:00:00Z",
        ),
    ],
)
def test_calendar_boundaries(expr: str, now: datetime, since: str, until: str) -> None:
    window = resolve_window(expr, now=now, zone=UTC)
    assert window.since == datetime.fromisoformat(since)
    assert window.until == datetime.fromisoformat(until)
    assert window.widened is False


@pytest.mark.parametrize(
    ("expr", "since", "until"),
    [
        ("2026-03-29", "2026-03-28T23:00:00Z", "2026-03-29T22:00:00Z"),
        (
            "2026-03-29..2026-03-30",
            "2026-03-28T23:00:00Z",
            "2026-03-29T22:00:00Z",
        ),
        ("last week", "2026-03-22T23:00:00Z", "2026-03-29T22:00:00Z"),
        ("last month", "2026-02-28T23:00:00Z", "2026-03-31T22:00:00Z"),
    ],
)
def test_source_zone_calendar_bounds_survive_dst(
    expr: str, since: str, until: str
) -> None:
    window = resolve_window(
        expr,
        now=datetime(2026, 4, 1, 12, tzinfo=UTC),
        zone=ZoneInfo("Europe/Zurich"),
    )
    assert window.since == datetime.fromisoformat(since)
    assert window.until == datetime.fromisoformat(until)
    assert window.since.tzinfo is UTC
    assert window.until.tzinfo is UTC


def test_fuzzy_duration_uses_elapsed_utc_days() -> None:
    window = resolve_window(
        "recently",
        now=datetime(2026, 4, 1, 14, tzinfo=ZoneInfo("Europe/Zurich")),
        zone=ZoneInfo("Europe/Zurich"),
    )
    assert window.since == datetime(2026, 3, 18, 12, tzinfo=UTC)
    assert window.until == datetime(2026, 4, 1, 12, tzinfo=UTC)


def test_naive_clock_is_interpreted_as_utc() -> None:
    window = resolve_window(
        "recently",
        now=datetime(2026, 4, 1, 12),
        zone=ZoneInfo("Europe/Zurich"),
    )
    assert window.since == datetime(2026, 3, 18, 12, tzinfo=UTC)
    assert window.until == datetime(2026, 4, 1, 12, tzinfo=UTC)


def test_window_preserves_source_and_is_frozen() -> None:
    expr = "  Around A Month Ago  "
    window = resolve_window(expr, now=NOW, zone=UTC)
    assert window.source == expr
    assert window.since == datetime(2026, 8, 5, 12, tzinfo=UTC)
    with pytest.raises(FrozenInstanceError):
        window.__setattr__("since", NOW)


@pytest.mark.parametrize(
    "expr",
    [
        "",
        "sometime before lunch",
        "in 3 parsecs",
        "2026-02-30",
        "2026-10-15..2026-10-01",
        "2026-10-01..2026-10-01",
        "2026-10-01..2026-02-30",
        "2026-10-01..",
        "..2026-10-15",
        "2026-10-01..2026-10-15..2026-10-20",
        "9999-12-31",
        "in 999999 years",
    ],
)
def test_window_refusal_names_forms_and_explicit_bounds(expr: str) -> None:
    with pytest.raises(BadInput) as caught:
        resolve_window(expr, now=NOW, zone=UTC)
    message = caught.value.message
    for form in (
        "ISO",
        "recently",
        "last week",
        "last month",
        "about a month ago",
        "around a month ago",
        "a few months ago",
        "last year",
        "2 days ago",
    ):
        assert form in message
    # precis named a search of its memory here; there is none in this package
    assert caught.value.hint == HINT_WINDOW


def test_window_echoes_fuzzy_window_and_explicit_bounds() -> None:
    plugin = clock(NOW, UTC)
    assert plugin.window(None, q="about a month ago") == (
        "window: 2026-08-05T12:00:00Z … 2026-10-04T12:00:00Z "
        "(from 'about a month ago', widened)\n"
        "since='2026-08-05T12:00:00Z', until='2026-10-04T12:00:00Z' "
        "(until exclusive)"
    )


def test_window_echoes_explicit_window_without_widening() -> None:
    plugin = clock(NOW, UTC)
    assert plugin.window(None, q="2026-10-01..2026-10-15") == (
        "window: 2026-10-01T00:00:00Z … 2026-10-15T00:00:00Z "
        "(from '2026-10-01..2026-10-15')\n"
        "since='2026-10-01T00:00:00Z', until='2026-10-15T00:00:00Z' "
        "(until exclusive)"
    )


def test_calendar_window_honours_the_zone() -> None:
    plugin = clock(datetime(2026, 4, 1, 12, tzinfo=UTC), UTC)
    assert plugin.window(None, q="last month", zone="Europe/Zurich") == (
        "window: 2026-02-28T23:00:00Z … 2026-03-31T22:00:00Z "
        "(from 'last month')\n"
        "since='2026-02-28T23:00:00Z', until='2026-03-31T22:00:00Z' "
        "(until exclusive)"
    )


def test_window_through_the_registry_uses_the_pinned_clock(
    registry: Registry,
) -> None:
    found = registry.resolve("get", {"path": "time/window", "q": "last week"})
    assert isinstance(found, Bound)
    # the pinned clock is Friday 2026-10-09: the week before runs Mon to Mon
    assert found.run(None) == (
        "window: 2026-09-28T00:00:00Z … 2026-10-05T00:00:00Z (from 'last week')\n"
        "since='2026-09-28T00:00:00Z', until='2026-10-05T00:00:00Z' "
        "(until exclusive)"
    )


def test_unknown_phrase_refusal_includes_windows_and_bounds() -> None:
    plugin = clock(NOW, UTC)
    with pytest.raises(BadInput) as caught:
        plugin.window(None, q="sometime before lunch")
    # a call of time/window is answered with the forms of a window and with a
    # time/window call, not with those of the point parser it tried last
    message = caught.value.message
    assert message.startswith(
        "could not resolve time window 'sometime before lunch': "
        "could not parse time expression 'sometime before lunch'."
    )
    assert message.endswith(
        "Accepted: ISO 8601 date (2026-10-01), date range "
        "(2026-10-01..2026-10-15, until exclusive), recently / last week / "
        "last month / about a month ago / around a month ago / a few months ago "
        "/ last year; or exact points: ISO 8601 timestamps, RFC 2822, epoch "
        "seconds or millis, now / today / tomorrow / yesterday / in 3 hours / "
        "2 days ago / next monday / friday 17:00 / tomorrow 9am / "
        "9 Oct 2026 14:30."
    )
    assert caught.value.hint == HINT_WINDOW


def test_window_needs_a_phrase(registry: Registry) -> None:
    with pytest.raises(DispatchError) as missing:
        registry.resolve("get", {"path": "time/window"})
    assert missing.value.message == "time/window: `q` is missing"
    with pytest.raises(BadInput) as blank:
        clock(NOW, UTC).window(None, q="  ")
    assert blank.value.render() == (
        f"[error:BadInput] time/window needs a date or phrase\nhint: {HINT_WINDOW}"
    )


# ── a span is not an instant ────────────────────────────────────────


@pytest.mark.parametrize(
    "q",
    [
        "recently",
        "last week",
        "Last Month",
        "last year",
        "about a month ago",
        "around a month ago",
        "a few months ago",
        "2026-10-01..2026-10-15",
    ],
)
def test_a_span_sent_to_at_names_the_window_call(registry: Registry, q: str) -> None:
    plugin = clock(NOW, UTC)
    assert is_window(q)
    with pytest.raises(BadInput) as caught:
        plugin.at(None, q=q)
    assert caught.value.message == f"{q!r} is a span of time, not one instant"
    assert caught.value.hint == f'get {{"path": "time/window", "q": "{q}"}}'
    # the hint is the call that answers
    ((tool, arguments),) = list(registry.example_calls(caught.value.hint))
    found = registry.resolve(tool, arguments)
    assert isinstance(found, Bound)
    assert found.run(None).startswith("window: ")


@pytest.mark.parametrize("extra", [{"to": "Asia/Tokyo"}, {"format": "%Y-%m-%d"}, {}])
def test_a_span_with_point_only_options_is_refused(extra: dict[str, str]) -> None:
    # precis refused ``to`` and ``format`` beside a window; here they are
    # arguments of ``time/at`` alone, and a span is refused there
    plugin = clock(NOW, UTC)
    with pytest.raises(BadInput) as caught:
        plugin.at(None, q="recently", **extra)
    assert caught.value.hint == 'get {"path": "time/window", "q": "recently"}'


@pytest.mark.parametrize("extra", [{"to": "Asia/Tokyo"}, {"format": "%Y-%m-%d"}, {}])
def test_the_window_hint_keeps_the_zone(extra: dict[str, str]) -> None:
    plugin = clock(NOW, UTC)
    with pytest.raises(BadInput) as caught:
        plugin.at(None, q="recently", zone="Europe/Zurich", **extra)
    assert caught.value.render() == (
        "[error:BadInput] 'recently' is a span of time, not one instant\n"
        'hint: get {"path": "time/window", "q": "recently", "zone": "Europe/Zurich"}'
    )


@pytest.mark.parametrize("option", ["to", "format"])
def test_window_takes_no_point_only_option(registry: Registry, option: str) -> None:
    with pytest.raises(DispatchError) as refused:
        registry.resolve(
            "get", {"path": "time/window", "q": "recently", option: "Asia/Tokyo"}
        )
    assert refused.value.message == f"time/window: unknown argument `{option}`"


@pytest.mark.parametrize("q", ["2026-10-09", "today", "2 days ago", "now"])
def test_an_instant_is_no_window_for_at(q: str) -> None:
    assert not is_window(q)
    assert clock(NOW, UTC).at(None, q=q).startswith("parsed: ")


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        (
            "2 days ago",
            "parsed: '2 days ago' → 2d ago\n"
            "utc:   2026-10-07T14:30:00Z (Wednesday)\n"
            "local: 2026-10-07T16:30:00+02:00 (Europe/Zurich)\n"
            "epoch: 1791383400",
        ),
        (
            "2026-10-09",
            "parsed: '2026-10-09' → 14h 30m ago\n"
            "utc:   2026-10-09T00:00:00Z (Friday)\n"
            "local: 2026-10-09T02:00:00+02:00 (Europe/Zurich)\n"
            "epoch: 1791504000",
        ),
    ],
)
def test_existing_point_output_is_unchanged(expr: str, expected: str) -> None:
    plugin = clock(datetime(2026, 10, 9, 14, 30, tzinfo=UTC), ZoneInfo("Europe/Zurich"))
    assert plugin.at(None, q=expr) == expected


def test_rfc_comment_with_dots_stays_a_point_query() -> None:
    plugin = clock(NOW, UTC)
    answer = plugin.at(None, q="Fri, 09 Oct 2026 14:30:00 +0200 (sent..received)")
    assert "utc:   2026-10-09T12:30:00Z" in answer


@pytest.mark.parametrize(
    "expr", ["2026-10-01..", "..2026-10-15", "2026-10-01..2026-10-15..2026-10-20"]
)
def test_malformed_ranges_are_refused_as_windows(expr: str) -> None:
    plugin = clock(NOW, UTC)
    with pytest.raises(BadInput, match="could not resolve time window") as caught:
        plugin.window(None, q=expr)
    assert caught.value.hint == HINT_WINDOW
    # and ``time/at`` does not read one as an instant
    with pytest.raises(BadInput):
        plugin.at(None, q=expr)
