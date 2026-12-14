"""What an assistant reads: help, skills, examples, hints.

The library's check (``mcp-dispatch check``) reads every docstring and skill
and verifies that each example call is *accepted*. These tests go one step
further and make the calls: every example and every hint must answer.
"""

from __future__ import annotations

import inspect
import json
import re
import tomllib
from collections.abc import Iterator
from importlib.metadata import entry_points, version
from pathlib import Path
from typing import Any

import pytest
from mcp_dispatch import GROUP, Bound, Dispatch, DispatchError, Help, Registry, command
from mcp_dispatch.check import problems, summary
from mcp_dispatch.registry import failed

import precis_static
from tests.helpers import ROOT, build_registry

NAMES = ["calc", "chem", "random", "time", "words"]
PATHS = [
    "calc/eval",
    "chem/mol",
    "chem/rxn",
    "random/slug",
    "time/at",
    "time/window",
    "words/of",
    "words/read",
]
SKILLS = ["calculate-and-convert", "compare-molecules", "read-a-time"]
RETICULA = "reticula.plugins"


@pytest.fixture(scope="module")
def dispatch() -> Dispatch:
    """A host as the check builds it: the plugins found by their entry point,
    the skills read from their files."""
    found = Dispatch()
    assert found.find_plugins() == NAMES
    return found


# ── the plugins are found and in order ──────────────────────────────


def test_everything_an_assistant_reads_is_in_order(dispatch: Dispatch) -> None:
    assert problems(dispatch) == []
    assert dispatch.registry.skill_problems == []
    assert summary(dispatch).startswith(
        "ok: 5 packages, 8 published methods, 3 skills."
    )


def test_the_same_under_reticulas_group() -> None:
    dispatch = Dispatch(group=RETICULA)
    assert dispatch.find_plugins() == NAMES
    assert problems(dispatch) == []
    assert sorted(dispatch.registry.skills) == SKILLS


def test_both_groups_name_the_same_five_classes() -> None:
    assert GROUP == "mcp_dispatch.plugins"
    ours = {
        ep.name: ep
        for ep in entry_points(group=GROUP)
        if ep.value.startswith("precis_static.")
    }
    theirs = {
        ep.name: ep
        for ep in entry_points(group=RETICULA)
        if ep.value.startswith("precis_static.")
    }
    assert sorted(ours) == sorted(theirs) == NAMES
    assert {name: ep.value for name, ep in ours.items()} == {
        "calc": "precis_static.calc:Calc",
        "chem": "precis_static.chem:Chem",
        "random": "precis_static.random:Random",
        "time": "precis_static.time:Time",
        "words": "precis_static.words:Words",
    }
    for name in NAMES:
        assert ours[name].value == theirs[name].value
        assert ours[name].load() is theirs[name].load()


def test_a_running_host_reads_the_skills_from_their_files() -> None:
    # nothing is generated: a host that finds the plugins by their entry
    # points reads each skill from its file, as a registry built by hand does
    dispatch = Dispatch()
    assert dispatch.find_plugins() == NAMES
    assert sorted(dispatch.registry.skills) == SKILLS
    by_hand = build_registry()
    for name in SKILLS:
        skill = dispatch.registry.skills[name]
        assert skill == by_hand.skills[name]
        assert skill.file.is_file()
    assert not list((ROOT / "src").glob("**/skills/index.json"))


def test_eight_actions_all_through_get_and_no_search(dispatch: Dispatch) -> None:
    registry = dispatch.registry
    published = sorted(
        action.path for action in registry.actions() if action.package != "skill"
    )
    assert published == PATHS
    for path in PATHS:
        package, name = path.split("/")
        assert registry.action(package, name).tool == "get"
    for name in NAMES:
        assert registry.packages[name].search is None


@pytest.mark.parametrize("tool", ["create", "destroy", "share"])
def test_no_action_goes_through_a_tool_that_writes(
    registry: Registry, tool: str
) -> None:
    for path in PATHS:
        with pytest.raises(DispatchError) as refused:
            registry.resolve(tool, {"path": path})
        assert refused.value.message == (
            f"{path} goes through the `get` tool, not `{tool}`"
        )


def test_the_plugins_hold_nothing_about_a_call(dispatch: Dispatch) -> None:
    # one object serves every caller; ``time`` keeps its clock and its zone
    for name in NAMES:
        plugin = dispatch.registry.packages[name].plugin
        assert set(vars(plugin)) <= {"registry", "clock", "local_zone"}, name


# ── help ────────────────────────────────────────────────────────────

#: what the help of an action does not name: files, modules, and the
#: insides of the libraries (their names are sympy, pint and rdkit)
INTERNALS = [
    ".py",
    "precis_static",
    "precis-mcp",
    "mcp_dispatch",
    "__",
    "DispatchError",
    "BadInput",
    "sympy_parser",
    "parse_expr",
    "sympify",
    "UnitRegistry",
    "MolFromSmiles",
    "zoneinfo",
    "datetime",
    "secrets.",
    "handler",
    "src/",
]


@pytest.mark.parametrize("path", PATHS)
def test_help_of_each_action(dispatch: Dispatch, path: str) -> None:
    text = dispatch.registry.help(path)
    first, *rest = text.splitlines()
    assert first.startswith(f"{path} (tool: get): ")
    assert len(first) < 140
    assert "Arguments:" in rest
    assert any(line.startswith("Returns: ") for line in rest)
    (example,) = [line for line in rest if line.startswith("Example: ")]
    assert example.startswith(f'Example: get {{"path": "{path}"')
    for internal in INTERNALS:
        assert internal not in text, f"the help of {path} names {internal!r}"
    # the same text answers the path with a question mark, and nothing runs
    found = dispatch.registry.resolve("get", {"path": path + "?"})
    assert isinstance(found, Help) and found.text == text


def test_help_names_every_argument(dispatch: Dispatch) -> None:
    arguments = {
        "calc/eval": ["q"],
        "chem/mol": ["smiles"],
        "chem/rxn": ["smiles"],
        "random/slug": ["len", "alphabet"],
        "time/at": ["q", "zone", "to", "format"],
        "time/window": ["q", "zone"],
        "words/of": ["hex", "number", "bits"],
        "words/read": ["q"],
    }
    for path, names in arguments.items():
        package, name = path.split("/")
        action = dispatch.registry.action(package, name)
        assert [p.name for p in action.params] == names
        text = dispatch.registry.help(path)
        for argument in names:
            assert f"\n- {argument} (" in text
            # an argument's own help: "time/at/zone?"
            assert dispatch.registry.help(f"{path}/{argument}").startswith(
                f"{path}/{argument} ("
            )
    required = {"calc/eval": ["q"], "time/window": ["q"], "words/read": ["q"]}
    for path, names in required.items():
        for argument in names:
            assert f"- {argument} (string; required)" in dispatch.registry.help(path)


def test_help_of_each_package_and_of_the_host(dispatch: Dispatch) -> None:
    root = dispatch.registry.help("")
    said = {
        "calc": "A calculator: exact arithmetic, calculus, algebra and unit conversion.",
        "chem": "Molecules and reactions written as SMILES: one canonical form and keys.",
        "random": "Random short names that say nothing, for tags and correlation ids.",
        "time": "A clock: now, a timestamp read and converted, a phrase as a UTC interval.",
        "words": "Names to say aloud for ids: a key's last bits as a few common words.",
    }
    for name, summary_line in said.items():
        assert f"- {name}: {summary_line}" in root
        text = dispatch.registry.help(name)
        assert text.startswith(f"{name}: {summary_line}")
        for path in PATHS:
            assert (f"- {path}: " in text) == path.startswith(name + "/")
    assert "skills: calculate-and-convert" in dispatch.registry.help("calc")
    assert "skills: compare-molecules" in dispatch.registry.help("chem")
    assert "skills: read-a-time" in dispatch.registry.help("time")
    assert "skills:" not in dispatch.registry.help("random")
    assert "skills:" not in dispatch.registry.help("words")


def test_help_names_the_skill_that_uses_an_action(dispatch: Dispatch) -> None:
    uses = {
        "calc/eval": "calculate-and-convert",
        "chem/mol": "compare-molecules",
        "chem/rxn": "compare-molecules",
        "time/at": "read-a-time",
        "time/window": "read-a-time",
    }
    for path, skill in uses.items():
        assert f"Skills that use it: {skill}" in dispatch.registry.help(path)
        assert path in dispatch.registry.skills[skill].uses


# ── every example answers ───────────────────────────────────────────

Call = tuple[str, str, dict[str, Any]]


def _examples() -> Iterator[Call]:
    """Every ``<tool> {json}`` in a skill and in an action's docstring, as
    (where it stands, tool, arguments). ``{"calls": [...]}`` gives one each."""
    registry = build_registry()
    for skill in registry.skills.values():
        for tool, arguments in registry.example_calls(skill.text):
            yield f"skill {skill.name}", tool, arguments
    for action in registry.actions():
        if action.package == "skill":
            continue
        doc = inspect.getdoc(action.fn) or ""
        for tool, arguments in registry.example_calls(doc):
            yield f"docstring {action.path}", tool, arguments


EXAMPLES = list(_examples())


def test_the_examples_are_all_there() -> None:
    where = [where for where, _, _ in EXAMPLES]
    assert where.count("skill calculate-and-convert") == 12
    assert where.count("skill read-a-time") == 9
    assert where.count("skill compare-molecules") == 4  # two of them in "calls"
    for path in PATHS:
        assert where.count(f"docstring {path}") == 1, path
    assert {arguments["path"] for _, _, arguments in EXAMPLES} == set(PATHS)


@pytest.mark.parametrize(
    "example",
    EXAMPLES,
    ids=[f"{where}: {arguments}" for where, _, arguments in EXAMPLES],
)
def test_every_example_answers_without_a_refusal(
    registry: Registry, example: Call
) -> None:
    where, tool, arguments = example
    found = registry.resolve(tool, arguments)
    assert isinstance(found, Bound), where
    answer = found.run(None)  # a refusal is raised, and fails the test
    assert answer and not failed(answer), f"{where}: {answer}"
    said, well = command.outcome(registry, tool, arguments)
    assert well and not failed(said)


def test_readme_lists_the_installed_plugins_and_skills(dispatch: Dispatch) -> None:
    """Keep the README action table and skill list in sync with discovery."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| `(\w+)` \| (`[^|]+) \|", readme, re.MULTILINE)
    listed = {name: sorted(re.findall(r"`([^`]+)`", cell)) for name, cell in rows}
    registry = dispatch.registry
    assert listed == {
        name: sorted(a.path for a in registry.actions() if a.package == name)
        for name in NAMES
    }
    guides = next(line for line in readme.splitlines() if "how-to guides" in line)
    assert sorted(re.findall(r"`([^`]+)`", guides)) == sorted(registry.skills)


def test_agent_layout_covers_the_installed_package() -> None:
    """List each module, skill and typing marker in the agent's source map."""
    text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    layout = text.split("src/precis_static/\n", 1)[1].split("\ntests/", 1)[0]
    root = Path(precis_static.__file__).parent
    assert sorted(
        line.split()[0] for line in layout.splitlines() if line.strip()
    ) == sorted(
        p.relative_to(root).as_posix()
        for p in root.rglob("*")
        if p.is_file() and (p.suffix in {".py", ".md"} or p.name == "py.typed")
    )


def test_documented_dependency_and_versions_agree() -> None:
    """Check the development requirement and both versions against the lock."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    locked = {p["name"]: p["version"] for p in lock["package"]}
    (requirement,) = [
        d for d in project["dependencies"] if d.startswith("mcp-dispatch")
    ]
    assert f"`{requirement}`" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert locked["mcp-dispatch"] == version("mcp-dispatch")
    assert (
        locked["precis-static"]
        == version("precis-static")
        == project["version"]
        == precis_static.__version__
    )


def test_every_example_of_the_readme_answers(registry: Registry) -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    calls = list(registry.example_calls(readme))
    for tool, arguments in calls:
        found = registry.resolve(tool, arguments)
        assert isinstance(found, Bound), arguments
        assert not failed(found.run(None)), arguments
    # and where it shows an answer, that is the answer ("..." for its start)
    for line in readme.splitlines():
        call, arrow, shown = line.partition("->")
        if not arrow or not call.startswith("get {"):
            continue
        ((tool, arguments),) = list(registry.example_calls(call))
        answer = command.answer(registry, tool, arguments)
        end = shown.strip().removeprefix("...").strip()
        assert answer.endswith(end) if end != shown.strip() else answer == end, line


def test_what_the_examples_of_the_calc_skill_answer(registry: Registry) -> None:
    answers = {
        "2**64 + 5!": "18446744073709551736",
        "N(pi, 30)": "3.14159265358979323846264338328",
        "integrate(exp(-x**2), (x, -oo, oo))": "sqrt(pi)",
        "diff(sin(x)*x**2, x)": "x**2*cos(x) + 2*x*sin(x)",
        "solve(Eq(x**2 - 2, 0), x)": "[-sqrt(2), sqrt(2)]",
        "Matrix([[1, 2], [3, 4]]).inv()": "Matrix([[-2, 1], [3/2, -1/2]])",
        "factorint(360)": "{2: 3, 3: 2, 5: 1}",
        "sin(30 deg)": "1/2",
        "cos(pi/3) + tan(0.2 rad)": "0.702710035508673",
    }
    asked = [
        arguments["q"]
        for where, _, arguments in EXAMPLES
        if where == "skill calculate-and-convert"
    ]
    for q, value in answers.items():
        assert q in asked
        assert command.answer(registry, "get", {"path": "calc/eval", "q": q}) == (
            f"{q} = {value}"
        )
    conversions = {
        "3 ft + 2 in to cm": "3 ft + 2 in = 96.52 cm",
        "100 degC to degF": "100 degC = 212 °F",
        "mile to km": "mile = 1.60934 km",
    }
    for q, answer in conversions.items():
        assert q in asked
        assert command.answer(registry, "get", {"path": "calc/eval", "q": q}) == answer


@pytest.mark.parametrize(
    ("q", "answer"),
    [
        # what the calc skill says in its prose and its table
        ("1/3 + 1/6", "1/3 + 1/6 = 1/2"),
        ("sqrt(2)", "sqrt(2) = sqrt(2)"),
        ("asin(1/2)", "asin(1/2) = pi/6\n(angle: 30° (0.5236 rad))"),
        ("dsolve(Eq(f(x).diff(x), f(x)), f(x))", None),
        ("1 ton to kg", "1 ton = 907.185 kg"),
        ("1 metric_ton to kg", "1 metric_ton = 1000 kg"),
        ("1 long_ton to kg", "1 long_ton = 1016.05 kg"),
        ("1 gallon to l", "1 gallon = 3.78541 l"),
        ("1 imperial_gallon to l", "1 imperial_gallon = 4.54609 l"),
        ("1 oz to g", "1 oz = 28.3495 g"),
        ("1 fluid_ounce to ml", "1 fluid_ounce = 29.5735 ml"),
    ],
)
def test_what_the_calc_skill_says_is_so(
    registry: Registry, q: str, answer: str | None
) -> None:
    said = command.answer(registry, "get", {"path": "calc/eval", "q": q})
    assert not failed(said)
    if answer is not None:
        assert said == answer


@pytest.mark.parametrize(
    ("q", "words"),
    [
        # "When it refuses", in the words the skill quotes
        ("sin(30)", "an angle argument needs an explicit unit"),
        ("3 feet", "'to' clause"),
        ("3 blorp to m", "unknown unit"),
        ("getattr(x, 'y')", "unknown function"),
        ("randint(1, 6)", "unknown function"),
        ("round(2/3, 2)", "In calc that is N(x, digits)"),
        ("mod(17, 5)", "In calc that is Mod(a, b)"),
        ("ceil(7/2)", "In calc that is ceiling(x)"),
        ("x.name", "is not a method calc knows"),
        ("open", "is not a name calc can use for a symbol"),
        ("'abc'", "is not part of an expression"),
        ("x", "simplifies to itself"),
        ("lambdify(x, x)", "unknown function"),
        ("x.__class__", "calc evaluates mathematics, not Python"),
    ],
)
def test_what_the_calc_skill_says_is_refused_is_refused(
    registry: Registry, q: str, words: str
) -> None:
    said = command.answer(registry, "get", {"path": "calc/eval", "q": q})
    assert said.startswith("[error:BadInput]")
    assert words in said


def test_the_batch_of_the_chem_skill(registry: Registry) -> None:
    """The two advertised spellings both read successfully in a single batch."""
    text = registry.skills["compare-molecules"].text
    (line,) = [ln for ln in text.splitlines() if ln.startswith('get {"calls"')]
    ((tool, _), *_rest) = list(registry.example_calls(line))
    said = command.answer(registry, tool, json.loads(line.removeprefix("get ")))
    assert [line for line in said.splitlines() if line.startswith("[")] == [
        "[1] read retry=none",
        "[2] read retry=none",
    ]
    assert said.count("smiles: CC(=O)Oc1ccccc1C(=O)O") == 2
    assert said.count("inchikey: BSYNRYMUTXBXSQ-UHFFFAOYSA-N") == 2


def test_what_the_time_skill_says_is_so(registry: Registry) -> None:
    """The documented forms work and a span points at the matching window call."""

    def get(path: str, **arguments: str) -> str:
        said = command.answer(registry, "get", {"path": path, **arguments})
        assert not failed(said), said
        return said

    # every form the skill lists for ``q``
    for q in (
        "now",
        "today",
        "tomorrow",
        "yesterday",
        "in 3 hours",
        "2 days ago",
        "next monday",
        "friday 17:00",
        "tomorrow 9am",
        "9 Oct 2026 14:30",
    ):
        assert get("time/at", q=q).startswith(f"parsed: {q!r}")
    for q in (
        "recently",
        "last week",
        "last month",
        "last year",
        "about a month ago",
        "a few months ago",
        "2026-10-09",
        "2026-10-01..2026-10-15",
        "in 3 hours",
    ):
        assert get("time/window", q=q).startswith("window: ")
    # "recently (14 days)"
    assert "2026-09-25T14:30:00Z … 2026-10-09T14:30:00Z" in get(
        "time/window", q="recently"
    )
    # the bounds again, to copy
    assert "since='2026-10-01T00:00:00Z', until='2026-10-15T00:00:00Z'" in get(
        "time/window", q="2026-10-01..2026-10-15"
    )
    # zones are IANA names, not abbreviations
    for zone in ("Europe/Zurich", "America/New_York", "UTC"):
        get("time/at", to=zone)
    for zone in ("CET", "EST"):
        # these two are in the zone database, as fixed or legacy zones: the
        # skill warns against them, the action reads them
        get("time/at", to=zone)
    said = command.answer(registry, "get", {"path": "time/at", "to": "PDT"})
    assert said.startswith("[error:BadInput] unknown zone 'PDT'")
    # "A span sent to time/at is refused and names the time/window call."
    said = command.answer(registry, "get", {"path": "time/at", "q": "last week"})
    assert said == (
        "[error:BadInput] 'last week' is a span of time, not one instant\n"
        'hint: get {"path": "time/window", "q": "last week"}'
        '\n[1] refused error="BadInput" retry=fix'
    )


def test_each_skill_is_read_through_skill_get(registry: Registry) -> None:
    listed = command.answer(registry, "get", {"path": "skill/list"})
    for name in SKILLS:
        assert f"- {name} (" in listed
        text = command.answer(registry, "get", {"path": "skill/get", "name": name})
        assert text.lstrip().startswith("# ")
        assert "answers:" not in text  # the header is not part of the guide
        assert text == registry.skills[name].text


# ── every hint is a call ────────────────────────────────────────────

#: calls that are refused, and whether the hint itself answers. A hint that
#: repeats the caller's own ``q`` for the other action answers when that
#: ``q`` is good there.
REFUSED: list[tuple[str, dict[str, Any], bool]] = [
    ("calc/eval", {"q": ""}, True),
    ("calc/eval", {"q": "2 +"}, True),
    ("calc/eval", {"q": "x"}, True),
    ("calc/eval", {"q": "one plus two"}, True),
    ("calc/eval", {"q": "randint(1, 6)"}, True),
    ("calc/eval", {"q": "Function('foo')(x)"}, True),
    ("calc/eval", {"q": "x.name"}, True),
    ("calc/eval", {"q": "__import__('os')"}, True),
    ("calc/eval", {"q": "x.__class__"}, True),
    ("calc/eval", {"q": "'abc'"}, True),
    ("calc/eval", {"q": "b'abc'"}, True),
    ("calc/eval", {"q": "sin"}, True),
    ("calc/eval", {"q": "S('1')"}, True),
    ("calc/eval", {"q": "(lambda: 1)()"}, True),
    ("calc/eval", {"q": "Derivative(log).doit()"}, True),
    ("calc/eval", {"q": "3 feet"}, True),
    ("calc/eval", {"q": "hogshead"}, True),
    ("calc/eval", {"q": "3 blorp to m"}, True),
    ("calc/eval", {"q": "3 ft to kg"}, True),
    ("calc/eval", {"q": "100 degC + 5 degC to degF"}, True),
    ("calc/eval", {"q": "print(1) to m"}, True),
    ("time/at", {"q": "garbage"}, True),
    ("time/at", {"q": "99999999999999999999999"}, True),
    ("time/at", {"q": "in 3 hours Europe/Zurich"}, True),
    ("time/at", {"zone": ""}, True),
    ("time/at", {"to": "Mars/Olympus"}, True),
    ("time/at", {"format": ""}, True),
    ("time/at", {"q": "recently"}, True),
    ("time/at", {"q": "last week", "zone": "Europe/Zurich"}, True),
    ("time/at", {"q": "2026-10-01..2026-10-15", "to": "Asia/Tokyo"}, True),
    ("time/at", {"q": "2026-10-01.."}, False),  # the range itself is malformed
    ("time/at", {"q": "..", "zone": "Asia/Tokyo"}, False),
    ("time/window", {"q": "sometime before lunch"}, True),
    ("time/window", {"q": "in 3 parsecs"}, True),
    ("time/window", {"q": " "}, True),
    ("time/window", {"q": "2026-10-15..2026-10-01"}, True),
    ("time/window", {"q": "2026-02-30"}, True),
    ("time/window", {"q": "last week", "zone": "Mars/Olympus"}, True),
    ("random/slug", {"len": 0}, True),
    ("random/slug", {"len": 65}, True),
    ("random/slug", {"alphabet": "x"}, True),
    ("random/slug", {"alphabet": "aa"}, True),
    ("words/of", {}, True),
    ("words/of", {"hex": "0xadfa0923"}, True),
    ("words/of", {"number": -3}, True),
    ("words/of", {"hex": "adfa0923", "bits": 0}, True),
    ("words/read", {"q": "green llama shoe"}, True),
    ("words/read", {"q": ""}, True),
    ("chem/mol", {"smiles": "aspirin"}, True),
    ("chem/mol", {"smiles": ""}, True),
    ("chem/rxn", {"smiles": "CCO"}, True),
    ("chem/rxn", {"smiles": "CCO>>"}, True),
    ("chem/rxn", {"smiles": "CCO>>xyz"}, True),
]


@pytest.mark.parametrize(
    ("path", "arguments", "answers"),
    REFUSED,
    ids=[f"{path} {arguments}" for path, arguments, _ in REFUSED],
)
def test_the_hint_of_a_refusal_is_a_call_that_works(
    registry: Registry, path: str, arguments: dict[str, Any], answers: bool
) -> None:
    found = registry.resolve("get", {"path": path, **arguments})
    assert isinstance(found, Bound)
    with pytest.raises(DispatchError) as refused:
        found.run(None)
    error = refused.value
    assert error.code == "BadInput"
    assert error.message.strip() and "\n" not in error.message
    assert error.hint, "a refusal names what to send instead"
    assert error.hint.startswith("get {"), error.hint
    assert error.render() == f"[error:BadInput] {error.message}\nhint: {error.hint}"
    # the hint is one call, as it is sent, and nothing but the call
    ((tool, call),) = list(registry.example_calls(error.hint))
    assert error.hint == f"{tool} {json.dumps(call, ensure_ascii=False)}"
    hinted = registry.resolve(tool, call)
    assert isinstance(hinted, Bound)
    if answers:
        assert not failed(hinted.run(None))
    else:
        with pytest.raises(DispatchError):
            hinted.run(None)


def test_the_hint_for_a_bare_angle_gives_both_readings(registry: Registry) -> None:
    """Ambiguous angles preserve the choice of units in the refusal."""
    # the one hint that is no call: it is two, and the caller picks
    said = command.answer(registry, "get", {"path": "calc/eval", "q": "cos(60)"})
    assert said == (
        "[error:BadInput] cos(60): an angle argument needs an explicit unit\n"
        "hint: cos(60 deg)? cos(60 rad)? (or build from pi: cos(pi/6))"
        '\n[1] refused error="BadInput" retry=fix'
    )
    for q in ("cos(60 deg)", "cos(60 rad)", "cos(pi/6)"):
        assert not failed(
            command.answer(registry, "get", {"path": "calc/eval", "q": q})
        )


def test_a_call_with_a_wrong_argument_names_the_signature(registry: Registry) -> None:
    """Help and the decision distinguish invalid arguments from unknown paths."""
    said = command.answer(registry, "get", {"path": "time/at", "from": "UTC"})
    assert said == (
        "[error:BadInput] time/at: unknown argument `from`\n"
        "hint: time/at(q=null, zone=null, to=null, format=null);"
        ' the path "time/at?" explains them'
        '\n[1] refused error="BadInput" retry=fix'
    )
    said = command.answer(registry, "get", {"path": "calc/eval", "expr": "1+1"})
    assert said.startswith(
        "[error:BadInput] calc/eval: unknown argument `expr`; `q` is missing"
    )
    said = command.answer(registry, "get", {"path": "chem/smiles", "smiles": "O"})
    assert said == (
        "[error:NotFound] chem has no action 'smiles'\n"
        'hint: the path "chem/?" lists its actions'
        '\n[1] refused error="NotFound" retry=fix'
    )


# ── a skill is found by the questions it answers ────────────────────


def _answers() -> list[tuple[str, str]]:
    registry = build_registry()
    return [
        (skill.name, answer)
        for skill in registry.skills.values()
        for answer in skill.answers
    ]


def _rank(registry: Registry, q: str, name: str) -> int | None:
    found = registry.resolve("search", {"q": q, "t": "skill"})
    assert isinstance(found, Bound)
    listed = [
        line.split(" ")[1]
        for line in found.run(None).splitlines()
        if line.startswith("- ")
    ]
    return listed.index(name) + 1 if name in listed else None


@pytest.mark.parametrize(("name", "answer"), _answers())
def test_a_skill_is_found_by_each_of_its_answers(
    registry: Registry, name: str, answer: str
) -> None:
    rank = _rank(registry, answer, name)
    assert rank is not None, f"{name} is not found by {answer!r}"
    assert 1 <= rank <= 3


def test_each_skill_has_three_to_six_answers(registry: Registry) -> None:
    assert sorted(registry.skills) == SKILLS
    for skill in registry.skills.values():
        assert 3 <= len(skill.answers) <= 6, skill.name
        assert all(answer.endswith("?") for answer in skill.answers), skill.name
        assert skill.title and skill.summary


@pytest.mark.parametrize(
    ("q", "name"),
    [
        # in the words of someone who has not read the skill
        ("convert feet to metres", "calculate-and-convert"),
        ("integrate a function", "calculate-and-convert"),
        ("degrees or radians", "calculate-and-convert"),
        ("what day of the week is it", "read-a-time"),
        ("time zone conversion", "read-a-time"),
        ("dates of last month", "read-a-time"),
        ("molar mass of a SMILES", "compare-molecules"),
        ("same reaction", "compare-molecules"),
        ("InChIKey", "compare-molecules"),
    ],
)
def test_a_skill_is_first_for_its_task_in_other_words(
    registry: Registry, q: str, name: str
) -> None:
    assert _rank(registry, q, name) == 1


def test_a_search_without_a_kind_names_a_guide_that_fits(registry: Registry) -> None:
    said = command.answer(
        registry, "search", {"q": "how do I convert a time to another time zone?"}
    )
    assert "read-a-time" in said
    assert 'get {"path": "skill/get", "name": "<name>"}' in said
