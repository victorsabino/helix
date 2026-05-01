"""Classical bioisosteric replacements."""
from . import register, _run_reaction


@register(
    name="phenol_to_nitrile",
    description="Replace an aromatic hydroxyl (phenol) with a nitrile group.",
    category="bioisosteres",
)
def phenol_to_nitrile(smiles: str) -> list[str]:
    rxn = "[c:1][OX2;H1]>>[c:1]C#N"
    return _run_reaction(rxn, smiles)


@register(
    name="carboxyl_to_tetrazole",
    description="Replace a carboxylic acid with a 5-tetrazole bioisostere.",
    category="bioisosteres",
)
def carboxyl_to_tetrazole(smiles: str) -> list[str]:
    rxn = "[CX3:1](=[OX1])[OX2;H1]>>[c:1]1nnn[nH]1"
    return _run_reaction(rxn, smiles)


@register(
    name="methyl_to_trifluoromethyl",
    description="Replace a methyl group with trifluoromethyl (block metabolism).",
    category="bioisosteres",
)
def methyl_to_trifluoromethyl(smiles: str) -> list[str]:
    # Keeps atom :1 on the RHS so RDKit doesn't complain about unmapped
    # atoms. Three F's + the bond to :2 = ArCF3.
    rxn = "[CX4;H3:1][#6:2]>>[C:1](F)(F)(F)[#6:2]"
    return _run_reaction(rxn, smiles)


@register(
    name="phenyl_to_pyridine",
    description="Replace an aromatic CH on a benzene with N (phenyl → pyridine bioisostere).",
    category="bioisosteres",
)
def phenyl_to_pyridine(smiles: str) -> list[str]:
    # Older template demanded six unsubstituted CHs and only fired on bare
    # benzene. Real drug-like substrates always have substituents, so we
    # match a single aromatic CH inside any 6-aromatic ring and replace it
    # with N. The reaction picks one CH at a time; multi-site dedup falls
    # out of _run_reaction's product set.
    rxn = "[cH:1]>>[n:1]"
    return _run_reaction(rxn, smiles)


@register(
    name="hydroxyl_to_fluorine",
    description="Replace an aliphatic hydroxyl with fluorine (similar size, no H-bond donor).",
    category="bioisosteres",
)
def hydroxyl_to_fluorine(smiles: str) -> list[str]:
    rxn = "[CX4:1][OX2;H1]>>[C:1]F"
    return _run_reaction(rxn, smiles)
