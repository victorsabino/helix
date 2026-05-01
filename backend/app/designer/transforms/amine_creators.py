"""Amine-creating transforms — introduce a graftable nitrogen.

Run 1 of the sotorasib feedback-loop benchmark plateaued at Tanimoto 0.21
because every REINVENT4 seed lacked a primary amine, so the
`add_acrylamide_to_amine` warhead transform could never fire. The platform
had no way to *create* an amine from a non-amine substrate.

This module adds four such routes. They are not always synthetically
trivial, but each maps to a real synthetic step that a chemist would
recognize: nitro reduction, nitrile reduction, electrophilic aromatic
amination, alpha-amination of a methyl. The point is to give the directed
iterate path a way to introduce the nitrogen the warhead transform needs.
"""
from . import register, _run_reaction


@register(
    name="nitro_to_primary_amine",
    description="Reduce an aromatic nitro group to a primary amine (Ar-NO2 → Ar-NH2).",
    category="amine_creators",
)
def nitro_to_primary_amine(smiles: str) -> list[str]:
    # Catches both [N+](=O)[O-] charged form and N(=O)=O neutral form.
    rxn = "[#6:1][N+](=O)[O-]>>[#6:1]N"
    products = _run_reaction(rxn, smiles)
    if products:
        return products
    rxn2 = "[#6:1][N](=O)=O>>[#6:1]N"
    return _run_reaction(rxn2, smiles)


@register(
    name="nitrile_to_aminomethyl",
    description="Reduce a nitrile to a primary aminomethyl (R-C≡N → R-CH2-NH2).",
    category="amine_creators",
)
def nitrile_to_aminomethyl(smiles: str) -> list[str]:
    rxn = "[#6:1][C]#N>>[#6:1]CN"
    return _run_reaction(rxn, smiles)


@register(
    name="aryl_h_to_amine",
    description="Substitute an aromatic CH with a primary amine (electrophilic amination, c-H → c-NH2).",
    category="amine_creators",
)
def aryl_h_to_amine(smiles: str) -> list[str]:
    # Adds -NH2 to any aromatic CH; produces all positional isomers.
    rxn = "[cH:1]>>[c:1]N"
    return _run_reaction(rxn, smiles)


@register(
    name="methyl_to_aminomethyl",
    description="Convert a terminal methyl to an aminomethyl (alpha-amination, R-CH3 → R-CH2-NH2).",
    category="amine_creators",
)
def methyl_to_aminomethyl(smiles: str) -> list[str]:
    # Targets a methyl bonded to any carbon (sp3 or aromatic). Keeps :1
    # mapped on the RHS so RDKit doesn't warn about unmapped atoms.
    rxn = "[CX4;H3:1][#6:2]>>[C:1](N)([H])([H])[#6:2]"
    return _run_reaction(rxn, smiles)
