"""Property-tuning transforms — modulate logP / solubility / metabolism."""
from . import register, _run_reaction


@register(
    name="cap_amine_with_methyl",
    description="Methylate a primary amine to a secondary amine (block metabolism).",
    category="property_tuning",
)
def cap_amine_with_methyl(smiles: str) -> list[str]:
    rxn = "[NX3;H2:1]>>[N:1]C"
    return _run_reaction(rxn, smiles)


@register(
    name="install_morpholine_solubilizer",
    description="Replace a terminal methyl with a morpholine handle (improves aqueous solubility).",
    category="property_tuning",
)
def install_morpholine_solubilizer(smiles: str) -> list[str]:
    # Keeps atom :1 mapped on the RHS — same product, no warning.
    rxn = "[CX4;H3:1][#6:2]>>[C:1](N3CCOCC3)([H])[#6:2]"
    return _run_reaction(rxn, smiles)


@register(
    name="add_methyl_to_aromatic",
    description="Add a methyl substituent to an aromatic CH (small lipophilic boost).",
    category="property_tuning",
)
def add_methyl_to_aromatic(smiles: str) -> list[str]:
    rxn = "[cH:1]>>[c:1]C"
    return _run_reaction(rxn, smiles)


@register(
    name="aryl_h_to_fluorine",
    description="Add a fluorine to an aromatic ring (block metabolism, raise logD modestly).",
    category="property_tuning",
)
def aryl_h_to_fluorine(smiles: str) -> list[str]:
    rxn = "[cH:1]>>[c:1]F"
    return _run_reaction(rxn, smiles)


@register(
    name="extend_linker_methylene",
    description="Insert a -CH2- between an aryl and an amide to add one rotatable bond.",
    category="property_tuning",
)
def extend_linker_methylene(smiles: str) -> list[str]:
    rxn = "[c:1][NX3:2][CX3:3](=O)>>[c:1]C[N:2][C:3](=O)"
    return _run_reaction(rxn, smiles)
