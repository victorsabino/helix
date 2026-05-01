"""Ring system manipulations — add or remove ring substituents."""
from . import register, _run_reaction


@register(
    name="aromatic_chloro_to_methoxy",
    description="Swap an aryl chloride for a methoxy (lower logP, weak HBA).",
    category="ring_edits",
)
def aromatic_chloro_to_methoxy(smiles: str) -> list[str]:
    rxn = "[c:1]Cl>>[c:1]OC"
    return _run_reaction(rxn, smiles)


@register(
    name="aromatic_methoxy_to_hydroxyl",
    description="Demethylate an aryl methoxy to expose a phenol H-bond donor.",
    category="ring_edits",
)
def aromatic_methoxy_to_hydroxyl(smiles: str) -> list[str]:
    rxn = "[c:1]OC>>[c:1]O"
    return _run_reaction(rxn, smiles)


@register(
    name="install_piperazine_handle",
    description="Replace a terminal methyl with a piperazine (HBA + basic nitrogen for salt formation).",
    category="ring_edits",
)
def install_piperazine_handle(smiles: str) -> list[str]:
    # Keeps atom :1 mapped on the RHS — same product, no warning.
    rxn = "[CX4;H3:1][#6:2]>>[C:1](N3CCNCC3)([H])[#6:2]"
    return _run_reaction(rxn, smiles)
