"""Transforms biased toward enzyme-inhibitor pharmacophores.

The directed-iterate suite scored enzyme_inhibitor lowest (avg best Tanimoto
0.191) because the registry lacked moves that build the canonical
enzyme-inhibitor warheads/zinc-binding groups: the hydroxamic acid that
chelates the catalytic Zn(II) in HDAC/MMP inhibitors (vorinostat,
batimastat), the primary aryl sulfonamide that anchors carbonic anhydrase
and COX-2 inhibitors (acetazolamide, celecoxib), and the alkyl/aryl
guanidine that fills the S1 aspartate pocket of trypsin-like serine
proteases (argatroban, nafamostat). Each transform installs one of those
motifs from a generic substrate.
"""
from . import _run_reaction, register


@register(
    name="carboxylic_acid_to_hydroxamic_acid",
    description="Convert a carboxylic acid to a hydroxamic acid (R-COOH → R-C(=O)NHOH); the HDAC/MMP zinc-binding warhead (vorinostat, batimastat).",
    category="enzyme_inhibitor_motifs",
)
def carboxylic_acid_to_hydroxamic_acid(smiles: str) -> list[str]:
    rxn = "[C:1](=O)[OH]>>[C:1](=O)NO"
    return _run_reaction(rxn, smiles)


@register(
    name="aryl_h_to_primary_sulfonamide",
    description="Install a primary sulfonamide on an aromatic CH (c-H → c-S(=O)(=O)NH2); the carbonic-anhydrase / COX-2 anchor (acetazolamide, celecoxib).",
    category="enzyme_inhibitor_motifs",
)
def aryl_h_to_primary_sulfonamide(smiles: str) -> list[str]:
    rxn = "[cH:1]>>[c:1]S(=O)(=O)N"
    return _run_reaction(rxn, smiles)


@register(
    name="primary_amine_to_guanidine",
    description="Convert a primary amine to a guanidine (R-NH2 → R-NH-C(=NH)NH2); the S1 aspartate-pocket anchor for trypsin-like serine proteases (argatroban, nafamostat).",
    category="enzyme_inhibitor_motifs",
)
def primary_amine_to_guanidine(smiles: str) -> list[str]:
    rxn = "[#6:1][NX3;H2;!$(NC=O);!$(N=*)]>>[#6:1]NC(=N)N"
    return _run_reaction(rxn, smiles)
