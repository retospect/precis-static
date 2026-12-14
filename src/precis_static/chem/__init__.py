"""``chem``: the identity of a molecule and of a reaction. rdkit, no network.

Two spellings of one molecule are two strings; rdkit's canonical SMILES is
one. ``chem/mol`` answers with that form, the formula, the mass and the
InChIKey; ``chem/rxn`` with the canonical form of a reaction and two keys:
one for the exact reaction, one for the transformation to its desired
product, which is the first product as written.

rdkit is an optional extra (``precis-static[chem]``). Without it the plugin
still loads, so that a host starts, and each call answers that the library
is not installed here.

Distilled from ``precis/handlers/_rxn_ids.py`` of precis-mcp, the part that
needs no database. What stayed there: the lookup of a name or CAS number
(``kind='chem'``), which asks OPSIN and PubChem over the network and caches
the answer, and everything a stored reaction carries.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any

from mcp_dispatch import GET, Plugin, action

from precis_static import BadInput, Unavailable

__all__ = ["Chem", "RxnIdentity", "canonical", "parse_reaction"]

#: 16 hex characters of a SHA-256: enough that two reactions do not share a key
_DIGEST_LEN = 16
_NEXT_MOL = 'get {"path": "chem/mol", "smiles": "CC(=O)Oc1ccccc1C(=O)O"}'
_NEXT_RXN = 'get {"path": "chem/rxn", "smiles": "CCO.CC(=O)O>>CC(=O)OCC.O"}'


@dataclass(frozen=True, slots=True)
class RxnIdentity:
    """The canonical parse of a reaction SMILES."""

    #: ``reactants>agents>products`` rebuilt from canonical parts
    canonical_smiles: str
    reactants: tuple[str, ...]
    agents: tuple[str, ...]
    products: tuple[str, ...]
    #: the first product as written: the desired one, by the convention
    desired_product: str
    uid_strict: str
    uid_transform: str


def _rdkit() -> Any:
    try:
        from rdkit import Chem, RDLogger
    except ImportError as e:
        raise Unavailable(
            "chem needs rdkit, which is not installed on this server",
            next="the operator installs precis-static[chem]",
        ) from e
    # rdkit writes each SMILES it cannot read to stderr; the refusal says it
    RDLogger.DisableLog("rdApp.*")  # type: ignore[attr-defined]
    return Chem


def _mol(smiles: str, next: str = _NEXT_MOL) -> Any:
    chem = _rdkit()
    mol = chem.MolFromSmiles(smiles) if isinstance(smiles, str) else None
    if mol is None or mol.GetNumAtoms() == 0:
        raise BadInput(f"cannot read {smiles!r} as a SMILES", next=next)
    return mol


def canonical(smiles: str, next: str = _NEXT_MOL) -> str:
    """rdkit's canonical SMILES of one molecule."""
    return str(_rdkit().MolToSmiles(_mol(smiles, next)))


def _digest(payload: str) -> str:
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:_DIGEST_LEN]


def _components(block: str) -> list[str]:
    return [part for part in (x.strip() for x in block.split(".")) if part]


def parse_reaction(rxn_smiles: str) -> RxnIdentity:
    """Parse and canonicalise ``reactants>>products`` or
    ``reactants>agents>products``.

    Agents (catalysts, solvents) are canonicalised and kept but are part of
    neither key: the same transformation with another catalyst is the same
    transformation. Reactants are sorted. Products keep the order written,
    because the first is the desired one; the strict key sorts a copy, so
    their order does not change it.
    """
    raw = (rxn_smiles or "").strip() if isinstance(rxn_smiles, str) else ""
    parts = raw.split(">")
    if not raw or len(parts) not in (2, 3):
        raise BadInput(
            "a reaction is written reactants>>products or"
            f" reactants>agents>products, got {rxn_smiles!r}",
            next=_NEXT_RXN,
        )
    left, mid, right = (parts[0], "", parts[1]) if len(parts) == 2 else parts
    if not _components(left) or not _components(right):
        raise BadInput(
            f"a reaction needs a reactant and a product, got {rxn_smiles!r}",
            next=_NEXT_RXN,
        )
    reactants = tuple(sorted(canonical(s, _NEXT_RXN) for s in _components(left)))
    agents = tuple(sorted(canonical(s, _NEXT_RXN) for s in _components(mid)))
    products = tuple(canonical(s, _NEXT_RXN) for s in _components(right))
    middle = ">" + ".".join(agents) + ">" if agents else ">>"
    return RxnIdentity(
        canonical_smiles=".".join(reactants) + middle + ".".join(products),
        reactants=reactants,
        agents=agents,
        products=products,
        desired_product=products[0],
        uid_strict=_digest(".".join(reactants) + ">>" + ".".join(sorted(products))),
        uid_transform=_digest(".".join(reactants) + ">>" + products[0]),
    )


class Chem(Plugin):
    """Molecules and reactions written as SMILES: one canonical form and keys."""

    @action(GET)
    def mol(self, call: Any, *, smiles: str) -> str:
        """Give a molecule's canonical SMILES, formula, mass and InChIKey.

        Two spellings of one molecule answer the same, so the canonical
        form or the InChIKey says whether two SMILES are one compound.

        Args:
            smiles: The molecule as SMILES, e.g. "OC(=O)c1ccccc1OC(C)=O".

        Returns:
            One line each: canonical SMILES, molecular formula, average
            molar mass in g/mol, monoisotopic mass, InChIKey, and the count
            of heavy atoms and of rings.

        Example:
            get {"path": "chem/mol", "smiles": "OC(=O)c1ccccc1OC(C)=O"}
        """
        chem = _rdkit()
        from rdkit.Chem import Descriptors, rdMolDescriptors

        mol = _mol(smiles)
        key = chem.MolToInchiKey(mol) or "none (no InChI for this structure)"
        return "\n".join(
            [
                f"smiles: {chem.MolToSmiles(mol)}",
                f"formula: {rdMolDescriptors.CalcMolFormula(mol)}",
                # rdkit fills Descriptors at import, where no type checker looks
                f"mass: {Descriptors.MolWt(mol):.3f} g/mol",  # type: ignore[attr-defined]
                f"monoisotopic: {rdMolDescriptors.CalcExactMolWt(mol):.4f}",
                f"inchikey: {key}",
                f"heavy atoms: {mol.GetNumHeavyAtoms()}, rings:"
                f" {rdMolDescriptors.CalcNumRings(mol)}",
            ]
        )

    @action(GET)
    def rxn(self, call: Any, *, smiles: str) -> str:
        """Give a reaction's canonical form and its two identity keys.

        Args:
            smiles: The reaction as reaction SMILES, reactants>>products
                or reactants>agents>products, e.g. "CCO.CC(=O)O>>CC(=O)OCC.O".

        Returns:
            The canonical reaction; reactants, agents and products one
            line each; the desired product, which is the first product as
            written; `strict`, a key equal for the same reactants and
            products in any order; and `transform`, a key equal for the
            same reactants and desired product whatever the by-products.
            Agents are in neither key.

        Example:
            get {"path": "chem/rxn", "smiles": "CCO.CC(=O)O>>CC(=O)OCC.O"}
        """
        found = parse_reaction(smiles)
        return "\n".join(
            [
                f"reaction: {found.canonical_smiles}",
                f"reactants: {', '.join(found.reactants)}",
                f"agents: {', '.join(found.agents) or 'none'}",
                f"products: {', '.join(found.products)}",
                f"desired product: {found.desired_product}",
                f"strict: {found.uid_strict}",
                f"transform: {found.uid_transform}",
            ]
        )
