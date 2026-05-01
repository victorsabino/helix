"""Transforms biased toward monoamine-transporter-inhibitor pharmacophores.

The directed-iterate suite scored transporter_inhibitor lowest (avg best
Tanimoto 0.141) because the registry had no moves that build the canonical
SSRI/SNRI/DAT-blocker motifs: aryl-CF3 (fluoxetine), aryl-Cl (sertraline,
bupropion, paroxetine 3,4-disubstitution patterns) and the diaryl-ether
linker that anchors fluoxetine, paroxetine and atomoxetine. Each transform
below installs one of those motifs from a generic substrate.
"""
from . import _run_reaction, register


@register(
    name="aryl_h_to_trifluoromethyl",
    description="Install a trifluoromethyl on an aromatic CH (c-H → c-CF3); the fluoxetine/SNRI aryl-CF3 motif.",
    category="transporter_motifs",
)
def aryl_h_to_trifluoromethyl(smiles: str) -> list[str]:
    rxn = "[cH:1]>>[c:1]C(F)(F)F"
    return _run_reaction(rxn, smiles)


@register(
    name="aryl_h_to_chloro",
    description="Chlorinate an aromatic CH (c-H → c-Cl); the sertraline/bupropion aryl-Cl motif.",
    category="transporter_motifs",
)
def aryl_h_to_chloro(smiles: str) -> list[str]:
    rxn = "[cH:1]>>[c:1]Cl"
    return _run_reaction(rxn, smiles)


@register(
    name="phenol_to_diaryl_ether",
    description="O-arylate a phenol to a diaryl ether (Ar-OH → Ar-O-Ph); the fluoxetine/paroxetine/atomoxetine linker.",
    category="transporter_motifs",
)
def phenol_to_diaryl_ether(smiles: str) -> list[str]:
    rxn = "[c:1][OH]>>[c:1]Oc1ccccc1"
    return _run_reaction(rxn, smiles)
