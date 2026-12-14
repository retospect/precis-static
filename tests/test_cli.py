"""The command line of mcp-dispatch, run in this project: a call as an
assistant makes it, without a client."""

from __future__ import annotations

import pytest
from mcp_dispatch import cli

from tests.helpers import ROOT


@pytest.fixture(autouse=True)
def in_the_project(monkeypatch: pytest.MonkeyPatch) -> None:
    # the command line reads the project's settings from the working directory
    monkeypatch.chdir(ROOT)


SERIES = "N(Sum(1/n**2, (n, 1, oo)))"


@pytest.mark.parametrize(
    ("words", "answer"),
    [
        (["calc/eval", "q=3 ft to m"], "3 ft = 0.9144 m"),
        (["calc/eval", f"q={SERIES}"], f"{SERIES} = 1.64493406684823"),
        (['{"path": "calc/eval", "q": "2+3*4"}'], "2+3*4 = 14"),
        (["words/of", "number=648264", "bits=14"], "sticky otter"),
    ],
)
def test_a_call_prints_the_answer(
    capsys: pytest.CaptureFixture[str], words: list[str], answer: str
) -> None:
    """Text and JSON calls print exactly the result, preserving numeric precision."""
    assert cli.main(["call", "get", *words]) == 0
    printed = capsys.readouterr()
    assert printed.out == answer + "\n"
    assert printed.err == ""


def test_a_refusal_returns_one(capsys: pytest.CaptureFixture[str]) -> None:
    """The CLI prints a refusal, recovery choices and the item decision."""
    assert cli.main(["call", "get", "calc/eval", "q=sin(30)"]) == 1
    printed = capsys.readouterr()
    assert printed.out == (
        "[error:BadInput] sin(30): an angle argument needs an explicit unit\n"
        "hint: sin(30 deg)? sin(30 rad)? (or build from pi: sin(pi/6))\n"
        '[1] refused error="BadInput" retry=fix\n'
    )


@pytest.mark.parametrize(
    ("words", "first"),
    [
        (
            ["calc/eval", "q=__import__('os').getcwd()"],
            "[error:BadInput] `.getcwd` is not a method calc knows.",
        ),
        (["calc/eval"], "[error:BadInput] calc/eval: `q` is missing"),
        (["calc/eval", "q=3 feet"], "[error:BadInput] could not parse expression"),
        (["time/at", "q=last week"], "[error:BadInput] 'last week' is a span of time"),
        (
            ["time/window", "q=someday"],
            "[error:BadInput] could not resolve time window",
        ),
        (["random/slug", "len=0"], "[error:BadInput] `len` is a whole number"),
        (["random/slug", "len=four"], "[error:BadInput] random/slug: `len`"),
        (["words/of", "hex=llama"], "[error:BadInput] `hex` is 1 to 64 of the digits"),
        (["words/read", "q=green llama shoe"], "[error:BadInput] 'llama' is not one"),
        (["chem/mol", "smiles=aspirin"], "[error:BadInput] cannot read 'aspirin'"),
        (["chem/rxn", "smiles=CCO"], "[error:BadInput] a reaction is written"),
        (["calc/nothing", "q=1"], "[error:NotFound]"),
    ],
)
def test_each_refusal_returns_one(
    capsys: pytest.CaptureFixture[str], words: list[str], first: str
) -> None:
    assert cli.main(["call", "get", *words]) == 1
    assert capsys.readouterr().out.startswith(first)


def test_a_call_through_the_wrong_tool_returns_one(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A wrong tool suggests the read operation and exits unsuccessfully."""
    assert cli.main(["call", "create", "calc/eval", "q=1+1"]) == 1
    assert capsys.readouterr().out == (
        "[error:BadInput] calc/eval goes through the `get` tool, not `create`\n"
        "hint: nothing was done; send the same call with `get`\n"
        '[1] refused error="BadInput" retry=fix\n'
    )


def test_slug_length_is_read_as_a_number(capsys: pytest.CaptureFixture[str]) -> None:
    """An integer supplied as text controls the length of the printed slug."""
    assert cli.main(["call", "get", "random/slug", "len=8", "alphabet=lower"]) == 0
    slug = capsys.readouterr().out
    assert len(slug) == 9 and slug.endswith("\n") and slug.strip().isalpha()


def test_time_answers_from_the_command_line(capsys: pytest.CaptureFixture[str]) -> None:
    """Instant conversion and date ranges keep their zone and boundary labels."""
    assert (
        cli.main(["call", "get", "time/at", "q=2026-10-09T14:30:00Z", "to=Asia/Tokyo"])
        == 0
    )
    printed = capsys.readouterr().out
    assert "utc:   2026-10-09T14:30:00Z (Friday)" in printed
    assert "Asia/Tokyo: 2026-10-09T23:30:00+09:00" in printed

    assert cli.main(["call", "get", "time/window", "q=2026-10-01..2026-10-15"]) == 0
    assert capsys.readouterr().out.startswith(
        "window: 2026-10-01T00:00:00Z … 2026-10-15T00:00:00Z"
    )


def test_chem_answers_from_the_command_line(capsys: pytest.CaptureFixture[str]) -> None:
    """The CLI accepts the punctuation in molecule and reaction strings."""
    pytest.importorskip("rdkit")
    assert cli.main(["call", "get", "chem/mol", "smiles=OC(=O)c1ccccc1OC(C)=O"]) == 0
    assert "inchikey: BSYNRYMUTXBXSQ-UHFFFAOYSA-N" in capsys.readouterr().out
    assert cli.main(["call", "get", "chem/rxn", "smiles=CCO.CC(=O)O>>CC(=O)OCC.O"]) == 0
    assert "transform: 7b471a5207d392fb" in capsys.readouterr().out


def test_a_guide_is_found_and_read(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["call", "search", "q=convert feet to metres", "t=skill"]) == 0
    assert capsys.readouterr().out.startswith("- calculate-and-convert (calc): ")
    assert cli.main(["call", "get", "skill/get", "name=read-a-time"]) == 0
    assert "# Read a time, convert it, or name a span" in capsys.readouterr().out


def test_help_from_the_command_line(capsys: pytest.CaptureFixture[str]) -> None:
    # --exact: what an assistant gets for the path with a question mark;
    # without it the same is laid out as tables for a person
    assert cli.main(["help", "--exact", "calc/eval"]) == 0
    printed = capsys.readouterr().out
    assert printed.startswith(
        "calc/eval (tool: get): Evaluate one expression, or convert a quantity"
        " to another unit.\n"
    )
    assert 'Example: get {"path": "calc/eval", "q": "3 ft to m"}' in printed
    assert cli.main(["help", "--exact", "time/"]) == 0
    printed = capsys.readouterr().out
    assert "- time/at: " in printed and "- time/window: " in printed
    assert cli.main(["help", "time/"]) == 0
    printed = capsys.readouterr().out
    assert "time/at" in printed and "- time/at: " not in printed
    assert cli.main(["help", "--exact"]) == 0
    printed = capsys.readouterr().out
    for name in ("calc", "chem", "random", "time", "words", "skill"):
        assert f"\n- {name}: " in printed


@pytest.mark.parametrize("options", [[], ["--group", "reticula.plugins"]])
def test_the_check_is_ok(
    capsys: pytest.CaptureFixture[str], options: list[str]
) -> None:
    """Both entry point groups report the full plugin inventory on one line."""
    assert cli.main(["check", *options]) == 0
    printed = capsys.readouterr().out
    assert printed.startswith("ok: 5 packages, 8 published methods, 3 skills.")
    assert printed.count("\n") == 1
