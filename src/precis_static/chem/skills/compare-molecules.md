---
title: Tell whether two SMILES are the same molecule or reaction
summary: canonical SMILES, formula, mass and InChIKey of a molecule, and the identity keys of a reaction, to compare structures written differently
answers:
  - are these two SMILES the same compound?
  - what is the molecular formula or molar mass of this SMILES?
  - what is the InChIKey of a molecule?
  - are these two reaction SMILES the same reaction?
  - how do I write a SMILES in its canonical form?
---

# Tell whether two SMILES are the same molecule or reaction

A molecule has many SMILES. Do not compare the strings and do not count atoms yourself: ask for the canonical form.

## A molecule

get {"path": "chem/mol", "smiles": "OC(=O)c1ccccc1OC(C)=O"}

answers with the canonical SMILES, the formula, the average molar mass, the monoisotopic mass and the InChIKey. Two SMILES are one compound when their canonical SMILES are equal; the InChIKey is the form to search a database with. Ask for both in one call:

get {"calls": [{"path": "chem/mol", "smiles": "OC(=O)c1ccccc1OC(C)=O"}, {"path": "chem/mol", "smiles": "CC(=O)Oc1ccccc1C(=O)O"}]}

The input is a SMILES, not a name: "aspirin" is refused. Charges and stereo marks are part of the molecule, so a salt and its acid differ.

## A reaction

get {"path": "chem/rxn", "smiles": "CCO.CC(=O)O>>CC(=O)OCC.O"}

Write `reactants>>products`, or `reactants>agents>products` with the catalyst or solvent in the middle; `.` separates molecules. The answer has two keys:

- `strict` is equal for the same reactants and products, in whatever order they are written.
- `transform` is equal for the same reactants and the same desired product, whatever the by-products.

The desired product is the first product as written, so write it first: `...>>CC(=O)OCC.O`, not `...>>O.CC(=O)OCC`. Agents are in neither key: the same transformation with another catalyst is the same transformation.

If the answer is that rdkit is not installed, the server has no chemistry; say so and do not work the structure out by hand.
