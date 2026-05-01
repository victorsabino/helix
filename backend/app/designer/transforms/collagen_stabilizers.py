"""Collagen-specific transforms for COL5A1 and related structural protein targets.

Collagen is fundamentally different from kinases/GPCRs:
- It's a triple helix, not a globular protein with a binding pocket
- The therapeutic goal is STABILIZATION, not inhibition
- Relevant chemistry: crosslinker mimetics, proline analogs,
  hydroxylation enhancers, and PPI (protein-protein interaction) stabilizers

These transforms are biologically motivated by collagen biochemistry:
1. Proline hydroxylation is critical for triple helix stability
2. Lysyl oxidase creates crosslinks between collagen chains
3. Glycine must be every 3rd residue (Gly-X-Y repeat)
4. Mutations that disrupt the triple helix → hypermobility/EDS

References:
- Shoulders & Raines, Annu Rev Biochem 2009: Collagen structure and stability
- Gelse et al., Adv Drug Deliv Rev 2003: Collagens—structure, function, and biosynthesis
"""
from . import register, _run_reaction


# ─── Proline-mimetic motifs ─────────────────────────────────────────────────
# Hydroxyproline (Hyp) is essential for collagen stability. Molecules that
# mimic or stabilize the Hyp-rich regions may reinforce the triple helix.

@register(
    name="install_pyrrolidine_hydroxy",
    description="Add a 4-hydroxypyrrolidine (hydroxyproline mimic) to an amine — collagen stabilizer motif.",
    category="collagen_stabilizer",
)
def install_pyrrolidine_hydroxy(smiles: str) -> list[str]:
    # Replace a primary amine with a 4-hydroxypyrrolidine ring
    rxn = "[#7;H2;!$(N=*);!$(NC=O):1]>>[N:1]C1CC(O)C1"
    return _run_reaction(rxn, smiles)


@register(
    name="install_proline_amide",
    description="Cap an amine with a proline amide — peptide-mimetic collagen motif.",
    category="collagen_stabilizer",
)
def install_proline_amide(smiles: str) -> list[str]:
    rxn = "[#7;H1,H2;!$(N=*);!$(NC=O):1]>>[N:1]C(=O)C1CCCN1"
    return _run_reaction(rxn, smiles)


# ─── Crosslinker mimetics ───────────────────────────────────────────────────
# Lysyl oxidase converts lysine side chains to allysine, which then forms
# crosslinks (pyridinoline, dehydro-HLNL). Small molecules that mimic
# these crosslinks could stabilize the collagen lattice.

@register(
    name="install_pyridinoline_core",
    description="Add a 3-hydroxypyridinium (pyridinoline analog) to a hydroxyl — collagen crosslink mimic.",
    category="collagen_stabilizer",
)
def install_pyridinoline_core(smiles: str) -> list[str]:
    # Attach a 3-hydroxypyridine to an alcohol via ether linkage
    rxn = "[OX2H:1]>>[O:1]c1ccnc(O)c1"
    return _run_reaction(rxn, smiles)


@register(
    name="install_dihydropyridine",
    description="Add a 1,4-dihydropyridine scaffold — NADH-like motif relevant to collagen prolyl hydroxylase.",
    category="collagen_stabilizer",
)
def install_dihydropyridine(smiles: str) -> list[str]:
    rxn = "[#7;H1,H2;!$(N=*);!$(NC=O):1]>>[N:1]C1=CC(=O)NC(=O)C1"
    return _run_reaction(rxn, smiles)


# ─── Hydroxamate / chelator motifs ──────────────────────────────────────────
# Prolyl hydroxylase requires Fe²⁺ and α-ketoglutarate. Hydroxamates and
# similar chelators can modulate this enzyme. Note: we want to ENHANCE
# hydroxylation (for collagen stability), not inhibit it.

@register(
    name="carboxyl_to_hydroxamate",
    description="Convert a carboxylic acid to a hydroxamic acid — iron-chelating motif for prolyl hydroxylase modulation.",
    category="collagen_stabilizer",
)
def carboxyl_to_hydroxamate(smiles: str) -> list[str]:
    rxn = "[CX3:1](=[OX1:2])[OX2H:3]>>[C:1](=[O:2])NO"
    return _run_reaction(rxn, smiles)


# ─── PPI stabilizer motifs ──────────────────────────────────────────────────
# The collagen triple helix is held together by inter-chain hydrogen bonds
# (Gly NH → C=O of adjacent chain). Small molecules that dock at the
# triple helix interface and reinforce these interactions could stabilize it.

@register(
    name="install_glycinamide",
    description="Add a glycinamide tail — mimics the Gly-X-Y backbone of collagen for PPI stabilization.",
    category="collagen_stabilizer",
)
def install_glycinamide(smiles: str) -> list[str]:
    rxn = "[#7;H1,H2;!$(N=*);!$(NC=O):1]>>[N:1]C(=O)CNC(=O)C"
    return _run_reaction(rxn, smiles)


@register(
    name="install_urea_bridge",
    description="Convert an amine to a urea — strong H-bond donor/acceptor for collagen chain bridging.",
    category="collagen_stabilizer",
)
def install_urea_bridge(smiles: str) -> list[str]:
    rxn = "[#7;H2;!$(N=*);!$(NC=O):1]>>[N:1]C(=O)Nc1ccccc1"
    return _run_reaction(rxn, smiles)


@register(
    name="install_ascorbate_motif",
    description="Add a 2,3-enediol (ascorbic acid core) — vitamin C is essential cofactor for collagen hydroxylation.",
    category="collagen_stabilizer",
)
def install_ascorbate_motif(smiles: str) -> list[str]:
    # Attach a 2,3-dihydroxyfuranone (vitamin C core) to an alcohol
    rxn = "[OX2H:1]>>[O:1]CC1OC(=O)C(O)=C1O"
    return _run_reaction(rxn, smiles)
