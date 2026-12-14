"""``chem/mol`` and ``chem/rxn``: one canonical form, and keys to compare by.

rdkit is installed in the development environment; the last tests make it
unimportable and expect the plugin to load and to say so.
"""

from __future__ import annotations

import subprocess
import sys
from dataclasses import FrozenInstanceError

import pytest
from mcp_dispatch import Bound, DispatchError, Registry, command

from precis_static import BadInput, Unavailable
from precis_static.chem import Chem, RxnIdentity, canonical, parse_reaction
from tests.conftest import Get
from tests.helpers import lines

# Import the chemistry backend required by this suite at collection time.
# The separate interpreter below exercises the actual lazy import boundary.
pytest.importorskip("rdkit.Chem.Descriptors")

HINT_MOL = 'get {"path": "chem/mol", "smiles": "CC(=O)Oc1ccccc1C(=O)O"}'
HINT_RXN = 'get {"path": "chem/rxn", "smiles": "CCO.CC(=O)O>>CC(=O)OCC.O"}'
ASPIRIN = "CC(=O)Oc1ccccc1C(=O)O"
ESTER = "CCO.CC(=O)O>>CC(=O)OCC.O"

# ── a molecule ──────────────────────────────────────────────────────


@pytest.mark.contract
def test_cold_registration_defers_rdkit_until_the_first_call() -> None:
    """A fresh interpreter can register Chem without loading its native backend."""
    code = """
import sys
from mcp_dispatch import Registry
from precis_static.chem import Chem

registry = Registry()
registry.register("chem", Chem)
assert "rdkit" not in sys.modules
print(registry.resolve("get", {"path": "chem/mol", "smiles": "O"}).run(None))
assert "rdkit.Chem.Descriptors" in sys.modules
"""
    answer = subprocess.check_output([sys.executable, "-I", "-c", code], text=True)
    assert "formula: H2O" in answer.splitlines()


def test_aspirin_as_the_help_writes_it(get: Get) -> None:
    assert get("chem/mol", smiles="OC(=O)c1ccccc1OC(C)=O") == (
        "smiles: CC(=O)Oc1ccccc1C(=O)O\n"
        "formula: C9H8O4\n"
        "mass: 180.159 g/mol\n"
        "monoisotopic: 180.0423\n"
        "inchikey: BSYNRYMUTXBXSQ-UHFFFAOYSA-N\n"
        "heavy atoms: 13, rings: 1"
    )


@pytest.mark.parametrize(
    "spelling",
    [
        "OC(=O)c1ccccc1OC(C)=O",
        "CC(=O)Oc1ccccc1C(=O)O",
        "O=C(C)Oc1ccccc1C(O)=O",
        "c1ccc(OC(C)=O)c(c1)C(=O)O",
        "C1=CC=C(C(=C1)C(=O)O)OC(=O)C",  # Kekulé form
        "  CC(=O)Oc1ccccc1C(=O)O  ",
    ],
)
def test_spellings_of_aspirin_are_one_compound(get: Get, spelling: str) -> None:
    out = lines(get("chem/mol", smiles=spelling))
    assert out["smiles"] == ASPIRIN
    assert out["inchikey"] == "BSYNRYMUTXBXSQ-UHFFFAOYSA-N"
    assert canonical(spelling) == ASPIRIN


@pytest.mark.parametrize(
    ("smiles", "canon", "formula", "mass", "key", "heavy", "rings"),
    [
        ("O", "O", "H2O", "18.015", "XLYOFNOQVPJJNP-UHFFFAOYSA-N", 1, 0),
        ("OCC", "CCO", "C2H6O", "46.069", "LFQSCWFLJHTTHZ-UHFFFAOYSA-N", 3, 0),
        (
            "C1=CC=CC=C1",
            "c1ccccc1",
            "C6H6",
            "78.114",
            "UHOVQNZJYSORNB-UHFFFAOYSA-N",
            6,
            1,
        ),
        (
            "Cn1cnc2c1c(=O)n(C)c(=O)n2C",
            "Cn1c(=O)c2c(ncn2C)n(C)c1=O",
            "C8H10N4O2",
            "194.194",
            "RYYVLZVUVIJVGH-UHFFFAOYSA-N",
            14,
            2,
        ),
        ("C(=O)=O", "O=C=O", "CO2", "44.009", "CURLTUGMZLYLDI-UHFFFAOYSA-N", 3, 0),
    ],
)
def test_known_molecules(
    get: Get,
    smiles: str,
    canon: str,
    formula: str,
    mass: str,
    key: str,
    heavy: int,
    rings: int,
) -> None:
    out = lines(get("chem/mol", smiles=smiles))
    assert out["smiles"] == canon
    assert out["formula"] == formula
    assert out["mass"] == f"{mass} g/mol"
    assert out["inchikey"] == key
    assert out["heavy atoms"] == f"{heavy}, rings: {rings}"


def test_monoisotopic_mass_is_not_the_average(get: Get) -> None:
    out = lines(get("chem/mol", smiles="ClCCl"))
    assert out["formula"] == "CH2Cl2"
    assert out["mass"] == "84.933 g/mol"
    assert out["monoisotopic"] == "83.9534"


def test_a_charge_is_part_of_the_molecule(get: Get) -> None:
    acid = lines(get("chem/mol", smiles="CC(=O)O"))
    acetate = lines(get("chem/mol", smiles="CC(=O)[O-]"))
    assert acid["formula"] == "C2H4O2" and acetate["formula"] == "C2H3O2-"
    assert acid["smiles"] != acetate["smiles"]
    assert acid["inchikey"] == "QTBSBXVTEAMEQO-UHFFFAOYSA-N"
    assert acetate["inchikey"] == "QTBSBXVTEAMEQO-UHFFFAOYSA-M"
    ammonium = lines(get("chem/mol", smiles="[NH4+]"))
    assert ammonium["smiles"] == "[NH4+]"
    assert ammonium["formula"] == "H4N+"
    assert ammonium["mass"] == "18.039 g/mol"


def test_a_salt_is_written_in_one_order(get: Get) -> None:
    one = lines(get("chem/mol", smiles="[Na+].[Cl-]"))
    other = lines(get("chem/mol", smiles="[Cl-].[Na+]"))
    assert one == other
    assert one["smiles"] == "[Cl-].[Na+]"
    assert one["mass"] == "58.443 g/mol"


def test_stereo_marks_are_part_of_the_molecule(get: Get) -> None:
    l_alanine = lines(get("chem/mol", smiles="C[C@H](N)C(=O)O"))
    d_alanine = lines(get("chem/mol", smiles="C[C@@H](N)C(=O)O"))
    unmarked = lines(get("chem/mol", smiles="CC(N)C(=O)O"))
    assert l_alanine["smiles"] == "C[C@H](N)C(=O)O"
    assert d_alanine["smiles"] == "C[C@@H](N)C(=O)O"
    assert l_alanine["inchikey"] == "QNAYBMKLOCPYGJ-REOHCLBHSA-N"
    assert d_alanine["inchikey"] == "QNAYBMKLOCPYGJ-UWTATZPHSA-N"
    assert unmarked["inchikey"] == "QNAYBMKLOCPYGJ-UHFFFAOYSA-N"
    # the same centre written from the other side is the same molecule
    assert lines(get("chem/mol", smiles="N[C@@H](C)C(=O)O")) == l_alanine
    assert l_alanine["formula"] == d_alanine["formula"] == unmarked["formula"]


def test_double_bond_geometry_is_part_of_the_molecule(get: Get) -> None:
    trans = lines(get("chem/mol", smiles="F/C=C/F"))
    cis = lines(get("chem/mol", smiles="F/C=C\\F"))
    assert trans["smiles"] == "F/C=C/F" and cis["smiles"] == "F/C=C\\F"
    assert trans["inchikey"] != cis["inchikey"]
    assert lines(get("chem/mol", smiles="F\\C=C\\F")) == trans


def test_an_isotope_is_part_of_the_molecule(get: Get) -> None:
    labelled = lines(get("chem/mol", smiles="[13CH4]"))
    assert labelled["smiles"] == "[13CH4]"
    assert labelled["inchikey"] != lines(get("chem/mol", smiles="C"))["inchikey"]


@pytest.mark.parametrize(
    "unreadable",
    [
        "aspirin",  # a name, not a SMILES
        "acetylsalicylic acid",
        "50-78-2",  # a CAS number
        "C1CC",  # a ring that is not closed
        "C(C)(C)(C)(C)C",  # five bonds on a carbon
        "c1ccccc",
        "CC(=O",
        "",
        "   ",
        "CCO>>CC=O",  # a reaction
    ],
)
def test_unreadable_smiles_is_refused_with_the_hint(get: Get, unreadable: str) -> None:
    with pytest.raises(BadInput) as refused:
        get("chem/mol", smiles=unreadable)
    assert refused.value.render() == (
        f"[error:BadInput] cannot read {unreadable!r} as a SMILES\nhint: {HINT_MOL}"
    )


def test_an_unreadable_smiles_writes_nothing_to_stderr(
    get: Get, capfd: pytest.CaptureFixture[str]
) -> None:
    # rdkit logs each SMILES it cannot read; the refusal says it already
    with pytest.raises(BadInput):
        get("chem/mol", smiles="C1CC")
    captured = capfd.readouterr()
    assert captured.out == "" and captured.err == ""


def test_smiles_is_required_and_is_text(registry: Registry) -> None:
    with pytest.raises(DispatchError) as missing:
        registry.resolve("get", {"path": "chem/mol"})
    assert missing.value.message == "chem/mol: `smiles` is missing"
    with pytest.raises(DispatchError, match="`smiles`"):
        registry.resolve("get", {"path": "chem/mol", "smiles": 5})


# ── a reaction ──────────────────────────────────────────────────────


def test_the_esterification_of_the_help(get: Get) -> None:
    assert get("chem/rxn", smiles=ESTER) == (
        "reaction: CC(=O)O.CCO>>CCOC(C)=O.O\n"
        "reactants: CC(=O)O, CCO\n"
        "agents: none\n"
        "products: CCOC(C)=O, O\n"
        "desired product: CCOC(C)=O\n"
        "strict: 1416399224611891\n"
        "transform: 7b471a5207d392fb"
    )


def test_parse_reaction_gives_the_parts() -> None:
    found = parse_reaction(ESTER)
    assert isinstance(found, RxnIdentity)
    assert found.canonical_smiles == "CC(=O)O.CCO>>CCOC(C)=O.O"
    assert found.reactants == ("CC(=O)O", "CCO")  # sorted
    assert found.agents == ()
    assert found.products == ("CCOC(C)=O", "O")  # as written
    assert found.desired_product == "CCOC(C)=O"
    assert len(found.uid_strict) == len(found.uid_transform) == 16
    assert set(found.uid_strict + found.uid_transform) <= set("0123456789abcdef")
    with pytest.raises(FrozenInstanceError):
        found.__setattr__("desired_product", "O")


def test_strict_is_equal_under_reordering_of_reactants() -> None:
    one = parse_reaction("CCO.CC(=O)O>>CC(=O)OCC.O")
    other = parse_reaction("CC(=O)O.CCO>>CC(=O)OCC.O")
    assert one == other


def test_strict_is_equal_under_another_spelling_of_the_parts() -> None:
    one = parse_reaction("CCO.CC(=O)O>>CC(=O)OCC.O")
    other = parse_reaction("OCC.OC(C)=O>>CCOC(C)=O.O")
    assert one.uid_strict == other.uid_strict
    assert one.uid_transform == other.uid_transform
    assert one.canonical_smiles == other.canonical_smiles


def test_strict_is_equal_under_reordering_of_products() -> None:
    one = parse_reaction("CCO.CC(=O)O>>CC(=O)OCC.O")
    other = parse_reaction("CCO.CC(=O)O>>O.CC(=O)OCC")
    assert one.uid_strict == other.uid_strict
    # but the first product is the desired one, so the transformation differs
    assert other.desired_product == "O"
    assert one.uid_transform != other.uid_transform
    assert other.products == ("O", "CCOC(C)=O")


def test_transform_is_equal_with_other_by_products() -> None:
    with_water = parse_reaction("CCO.CC(=O)O>>CC(=O)OCC.O")
    without = parse_reaction("CCO.CC(=O)O>>CC(=O)OCC")
    other = parse_reaction("CCO.CC(=O)O>>CC(=O)OCC.[OH-].[H+]")
    assert with_water.uid_transform == without.uid_transform == other.uid_transform
    assert len({with_water.uid_strict, without.uid_strict, other.uid_strict}) == 3


def test_transform_differs_under_another_first_product() -> None:
    ester = parse_reaction("CCO.CC(=O)O>>CC(=O)OCC.O")
    ether = parse_reaction("CCO.CC(=O)O>>CCOCC.O")
    assert ester.uid_transform != ether.uid_transform
    assert ester.uid_strict != ether.uid_strict


def test_other_reactants_are_another_reaction() -> None:
    ethanol = parse_reaction("CCO.CC(=O)O>>CC(=O)OCC.O")
    methanol = parse_reaction("CO.CC(=O)O>>CC(=O)OCC.O")
    assert ethanol.uid_strict != methanol.uid_strict
    assert ethanol.uid_transform != methanol.uid_transform


def test_agents_are_in_neither_key() -> None:
    plain = parse_reaction("CCO.CC(=O)O>>CC(=O)OCC.O")
    acid = parse_reaction("CCO.CC(=O)O>OS(=O)(=O)O>CC(=O)OCC.O")
    proton = parse_reaction("CCO.CC(=O)O>[H+]>CC(=O)OCC.O")
    assert plain.uid_strict == acid.uid_strict == proton.uid_strict
    assert plain.uid_transform == acid.uid_transform == proton.uid_transform
    # they are kept, in canonical form, and shown
    assert acid.agents == ("O=S(=O)(O)O",)
    assert acid.canonical_smiles == "CC(=O)O.CCO>O=S(=O)(O)O>CCOC(C)=O.O"
    assert proton.canonical_smiles == "CC(=O)O.CCO>[H+]>CCOC(C)=O.O"


def test_three_part_form_through_the_registry(get: Get) -> None:
    out = lines(get("chem/rxn", smiles="CCO.CC(=O)O>OS(=O)(=O)O.O>CC(=O)OCC.O"))
    assert out["agents"] == "O, O=S(=O)(O)O"  # sorted
    assert out["reaction"] == "CC(=O)O.CCO>O.O=S(=O)(O)O>CCOC(C)=O.O"
    assert out["strict"] == "1416399224611891"
    assert out["transform"] == "7b471a5207d392fb"


def test_two_part_form_with_spaces_around_the_parts(get: Get) -> None:
    assert lines(get("chem/rxn", smiles="  CCO >> CC=O  ")) == {
        "reaction": "CCO>>CC=O",
        "reactants": "CCO",
        "agents": "none",
        "products": "CC=O",
        "desired product": "CC=O",
        "strict": "2f0cb75d47c74c8a",
        "transform": "2f0cb75d47c74c8a",
    }


@pytest.mark.parametrize(
    "malformed", ["CCO", "", "   ", "CCO>CC>CC>CC", "CCO → CC=O", "CCO=CC=O"]
)
def test_a_form_that_is_no_reaction_is_refused(get: Get, malformed: str) -> None:
    with pytest.raises(BadInput) as refused:
        get("chem/rxn", smiles=malformed)
    assert refused.value.render() == (
        "[error:BadInput] a reaction is written reactants>>products or"
        f" reactants>agents>products, got {malformed!r}\n"
        f"hint: {HINT_RXN}"
    )


@pytest.mark.parametrize(
    "malformed", ["CCO>>", ">>CCO", ">", ">>", "CCO>O>", ">O>CCO", ".>>."]
)
def test_a_reaction_needs_both_sides(get: Get, malformed: str) -> None:
    with pytest.raises(BadInput) as refused:
        get("chem/rxn", smiles=malformed)
    assert refused.value.render() == (
        "[error:BadInput] a reaction needs a reactant and a product,"
        f" got {malformed!r}\n"
        f"hint: {HINT_RXN}"
    )


@pytest.mark.parametrize(
    ("reaction", "part"),
    [("CCO>>xyz", "xyz"), ("aspirin>>CCO", "aspirin"), ("CCO>C1CC>CC=O", "C1CC")],
)
def test_an_unreadable_part_of_a_reaction_is_named(
    get: Get, reaction: str, part: str
) -> None:
    with pytest.raises(BadInput) as refused:
        get("chem/rxn", smiles=reaction)
    assert refused.value.message == f"cannot read {part!r} as a SMILES"
    assert refused.value.hint is not None and refused.value.hint.startswith("get {")


# ── without rdkit ───────────────────────────────────────────────────

UNAVAILABLE = (
    "[error:Unavailable] chem needs rdkit, which is not installed on this server\n"
    "hint: the operator installs precis-static[chem]"
)


@pytest.fixture
def no_rdkit(monkeypatch: pytest.MonkeyPatch) -> None:
    """rdkit cannot be imported: ``import rdkit`` raises ImportError."""
    # ``None`` in ``sys.modules`` is Python's own mark for "cannot be imported"
    monkeypatch.setitem(sys.modules, "rdkit", None)
    with pytest.raises(ImportError):
        import rdkit  # noqa: F401


def test_without_rdkit_the_plugin_still_registers(no_rdkit: None) -> None:
    registry = Registry()
    package = registry.register("chem", Chem)
    assert sorted(package.actions) == ["mol", "rxn"]
    assert "compare-molecules" in registry.skills
    assert isinstance(
        registry.resolve("get", {"path": "chem/mol", "smiles": ASPIRIN}), Bound
    )
    assert "chem/mol" in registry.help("chem")


@pytest.mark.parametrize(
    ("path", "smiles"),
    [
        ("chem/mol", ASPIRIN),
        ("chem/mol", "aspirin"),
        ("chem/mol", ""),
        ("chem/rxn", ESTER),
        ("chem/rxn", "CCO>OS(=O)(=O)O>CC=O"),
    ],
)
def test_without_rdkit_each_call_says_so(
    no_rdkit: None, path: str, smiles: str
) -> None:
    """The missing optional backend is reported for every valid action path."""
    registry = Registry()
    registry.register("chem", Chem)
    answer = command.answer(registry, "get", {"path": path, "smiles": smiles})
    assert answer == UNAVAILABLE + '\n[1] refused error="Unavailable" retry=fix'


def test_without_rdkit_the_functions_raise_unavailable(no_rdkit: None) -> None:
    with pytest.raises(Unavailable) as refused:
        canonical(ASPIRIN)
    assert refused.value.code == "Unavailable"
    assert isinstance(refused.value, DispatchError)
    with pytest.raises(Unavailable):
        parse_reaction(ESTER)
    with pytest.raises(Unavailable):
        Chem().mol(None, smiles=ASPIRIN)


def test_a_form_that_is_no_reaction_is_refused_before_rdkit_is_asked(
    no_rdkit: None,
) -> None:
    # what is wrong with the call is said, whether or not rdkit is there
    with pytest.raises(BadInput):
        parse_reaction("CCO")


def test_rdkit_is_back_after_the_fixture(get: Get) -> None:
    assert lines(get("chem/mol", smiles="O"))["formula"] == "H2O"
