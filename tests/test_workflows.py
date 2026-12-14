"""Use the advertised guides and perform their tasks through the installed plugins."""

from __future__ import annotations

import json
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any
from unittest.mock import patch

from mcp_dispatch import Bound, Dispatch, DispatchError, Host, Outcome
from mcp_dispatch.check import check_scenarios

dispatch = Dispatch()
dispatch.find_plugins()

type Send = Callable[[str, dict[str, Any]], list[Outcome]]


@contextmanager
def make() -> Iterator[tuple[Host, dict[str, object]]]:
    """The host owns the context. Every plugin must leave it untouched."""
    state: dict[str, object] = {}

    def run(bound: Bound) -> Outcome:
        assert not bound.tool.writes
        try:
            return Outcome("read", bound.invoke(state))
        except DispatchError as exc:
            return Outcome("refused", exc.render(), error=exc.code, retry="fix")

    yield Host(lambda *_: True, lambda _: None, run), state
    assert state == {}


def read(send: Send, tool: str, **args: Any) -> str:
    (result,) = send(tool, args)
    assert result.status == "read" and result.receipt is None
    assert isinstance(result.payload, str)
    return result.payload


def guide(send: Send, question: str, name: str) -> str:
    hits = read(send, "search", t="skill", q=question)
    assert hits.startswith(f"- {name} (")
    return read(send, "get", path="skill/get", name=name)


def calculate(send: Send, state: dict[str, object]) -> None:
    text = guide(send, "convert feet to metres", "calculate-and-convert")
    assert "3 ft + 2 in to cm" in text
    assert (
        read(send, "get", path="calc/eval", q="3 ft + 2 in to cm")
        == "3 ft + 2 in = 96.52 cm"
    )


def angle(send: Send, state: dict[str, object]) -> None:
    (refused,) = send("get", {"path": "calc/eval", "q": "sin(30)"})
    assert (refused.status, refused.error, refused.retry) == (
        "refused",
        "BadInput",
        "fix",
    )
    assert "sin(30 deg)" in str(refused.payload) and "sin(30 rad)" in str(
        refused.payload
    )
    assert state == {}
    assert read(send, "get", path="calc/eval", q="sin(30 deg)") == "sin(30 deg) = 1/2"


def time_zone(send: Send, state: dict[str, object]) -> None:
    text = guide(send, "time zone conversion", "read-a-time")
    assert "time/at" in text and "time/window" in text
    answer = read(
        send,
        "get",
        path="time/at",
        q="2026-10-09 09:00",
        zone="Europe/Zurich",
        to="Asia/Tokyo",
    )
    assert "Asia/Tokyo: 2026-10-09T16:00:00+09:00" in answer
    day = read(send, "get", path="time/window", q="2026-03-08", zone="America/New_York")
    assert (
        "since='2026-03-08T05:00:00Z', until='2026-03-09T04:00:00Z' (until exclusive)"
        in day
    )


def slug(send: Send, state: dict[str, object]) -> None:
    name = read(send, "get", path="random/slug", len=8, alphabet="ab")
    assert len(name) == 8 and set(name) <= {"a", "b"}


def spoken_key(send: Send, state: dict[str, object]) -> None:
    name = read(send, "get", path="words/of", hex="adfa0923", bits=14)
    assert name == "giant eagle"
    assert (
        read(send, "get", path="words/read", q=name)
        == "2339 (hex 923): the last 14 bits of a key"
    )


def chemistry(send: Send, state: dict[str, object]) -> None:
    text = guide(send, "molar mass of a SMILES", "compare-molecules")
    (batch,) = [line for line in text.splitlines() if line.startswith('get {"calls"')]
    first, second = send("get", json.loads(batch.removeprefix("get ")))
    assert first.status == second.status == "read"
    assert first.payload == second.payload
    assert "inchikey: BSYNRYMUTXBXSQ-UHFFFAOYSA-N" in str(first.payload)
    reaction = read(send, "get", path="chem/rxn", smiles="CCO.CC(=O)O>>CC(=O)OCC.O")
    assert "transform: 7b471a5207d392fb" in reaction


def without_chemistry(send: Send, state: dict[str, object]) -> None:
    with patch.dict(sys.modules, rdkit=None):
        (missing,) = send("get", {"path": "chem/mol", "smiles": "O"})
        assert (missing.status, missing.error) == ("refused", "Unavailable")
        assert "precis-static[chem]" in str(missing.payload)
        assert not state
        assert read(send, "get", path="calc/eval", q="2+2") == "2+2 = 4"


provider = (
    {
        ("calc", "convert"): calculate,
        ("calc", "clarify-angle"): angle,
        ("time", "zones-and-bounds"): time_zone,
        ("random", "custom-alphabet"): slug,
        ("words", "key-suffix"): spoken_key,
        ("chem", "compare"): chemistry,
        ("chem", "unavailable"): without_chemistry,
    },
    make,
)


def test_installed_scenarios() -> None:
    """Each plugin fulfils its advertised task in a fresh host context."""
    rows = check_scenarios(dispatch, *provider)
    assert rows
    assert {(row["capability"], row["case"]) for row in rows} == set(provider[0])
    assert all(row["outcome"] == "passed" for row in rows), rows
