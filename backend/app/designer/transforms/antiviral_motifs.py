"""Antiviral-flavored transforms.

Moves common in nucleoside analog and antiviral medchem: 5'-phosphorylation
of a primary alcohol (nucleotide prodrug logic), 2'-deoxyfluorination of a
secondary alcohol (sofosbuvir-style ribose F substitution), and aromatic
5-halogenation of a pyrimidinone CH adjacent to a lactam carbonyl
(BVdU/IdU-style uracil C5 halogenation).
"""
from . import register, _run_reaction


@register(
    name="phosphorylate_primary_alcohol",
    description="Convert a primary alcohol into its monophosphate ester (nucleoside 5'-phosphate, antiviral prodrug logic).",
    category="antiviral",
)
def phosphorylate_primary_alcohol(smiles: str) -> list[str]:
    rxn = "[CH2:1][OX2;H1:2]>>[CH2:1][O:2]P(=O)(O)O"
    return _run_reaction(rxn, smiles)


@register(
    name="deoxyfluorinate_secondary_alcohol",
    description="Replace a secondary alcohol with fluorine (2'-deoxy-2'-fluoro ribose, sofosbuvir-style).",
    category="antiviral",
)
def deoxyfluorinate_secondary_alcohol(smiles: str) -> list[str]:
    rxn = "[CX4;H1:1][OX2;H1]>>[C:1]F"
    return _run_reaction(rxn, smiles)


@register(
    name="halogenate_pyrimidinone_c5",
    description="Brominate an aromatic CH adjacent to a ring lactam carbonyl (BVdU/IdU-style 5-halogenation of uracil/cytosine).",
    category="antiviral",
)
def halogenate_pyrimidinone_c5(smiles: str) -> list[str]:
    rxn = "[cH:1][c:2]=[O:3]>>[c:1](Br)[c:2]=[O:3]"
    return _run_reaction(rxn, smiles)
