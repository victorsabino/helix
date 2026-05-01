"""Transforms biased toward nuclear-receptor ligand pharmacophores.

The directed-iterate suite scored nuclear_receptor lowest (avg best Tanimoto
0.188) because the registry had no moves that build the canonical NR-ligand
motifs: the aromatic phenolic OH that anchors estrogens and thyroid-hormone
mimetics in the LBD, the aryl carboxylic acid head shared by retinoids
(ATRA, bexarotene) and PPAR/fibrate agonists, and the bulky lipophilic
tert-butyl/iPr substituent that fills the hydrophobic NR ligand-binding
pocket (bexarotene, GW-series PPAR ligands). Each transform below installs
one of those motifs from a generic substrate.
"""
from . import _run_reaction, register


@register(
    name="aryl_h_to_hydroxyl",
    description="Hydroxylate an aromatic CH to a phenol (c-H → c-OH); the estrogen/thyroid-receptor A-ring phenol motif.",
    category="nuclear_receptor_motifs",
)
def aryl_h_to_hydroxyl(smiles: str) -> list[str]:
    rxn = "[cH:1]>>[c:1]O"
    return _run_reaction(rxn, smiles)


@register(
    name="aryl_methyl_to_carboxylic_acid",
    description="Oxidize an aryl methyl to a carboxylic acid (Ar-CH3 → Ar-COOH); the retinoid/RXR/PPAR acid head (bexarotene, ATRA).",
    category="nuclear_receptor_motifs",
)
def aryl_methyl_to_carboxylic_acid(smiles: str) -> list[str]:
    rxn = "[c:1][CH3]>>[c:1]C(=O)O"
    return _run_reaction(rxn, smiles)


@register(
    name="aryl_h_to_tert_butyl",
    description="Install a tert-butyl on an aromatic CH (c-H → c-C(CH3)3); the bulky lipophilic LBD filler (bexarotene, GW-series PPAR ligands).",
    category="nuclear_receptor_motifs",
)
def aryl_h_to_tert_butyl(smiles: str) -> list[str]:
    rxn = "[cH:1]>>[c:1]C(C)(C)C"
    return _run_reaction(rxn, smiles)
