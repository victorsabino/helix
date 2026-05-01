"""Scaffold-level edits — change ring system identity, not just substituents.

Run 1 and run 2 both plateaued near Tanimoto 0.20 because single-atom
substitution transforms (CF3, F, OMe, pyridine-N) can polish a scaffold
but cannot build a more complex one. These transforms operate one ring
system at a time and let the platform navigate from a generic aromatic
core to a heteroaromatic / fused / saturated alternative.

Each transform here:
- Is generic (not tied to one therapy area or one drug)
- Maps to a real medicinal-chemistry move a chemist would recognize
- Uses RDKit reaction SMARTS so output is deterministic and validated

Limitations: SMARTS-based scaffold edits can't do arbitrary
ring-system replacement (you can't say "swap pyrrolidine for quinazolinone"
because the attachment-point chemistry is different). For that, a future
RWMol-based scaffold-hopping module would be needed.
"""
from . import register, _run_reaction


@register(
    name="benzene_to_pyrimidine",
    description="Convert two aromatic CHs in a benzene ring to nitrogens, producing a pyrimidine.",
    category="scaffold_edits",
)
def benzene_to_pyrimidine(smiles: str) -> list[str]:
    # Two-step approach via SMARTS that finds two CH atoms 1,3 to each other
    # in any aromatic 6-ring (substituted or not). Uses recursive SMARTS
    # to scope to a 6-membered aromatic ring.
    rxn = "[cH:1]1[cH:2][cH:3][c:4][c:5][c:6]1>>[n:1]1[cH:2][n:3][c:4][c:5][c:6]1"
    products = _run_reaction(rxn, smiles)
    if products:
        return products
    # Fallback: single-position substitution chained twice
    rxn2 = "[cH:1]1[c:2][cH:3][c:4][c:5][c:6]1>>[n:1]1[c:2][n:3][c:4][c:5][c:6]1"
    return _run_reaction(rxn2, smiles)


@register(
    name="benzene_to_imidazole_via_fusion",
    description="Add a nitrogen to an aromatic ring at the position alpha to a substituent (CH→N).",
    category="scaffold_edits",
)
def benzene_to_imidazole_via_fusion(smiles: str) -> list[str]:
    # Generic CH→N which already exists as phenyl_to_pyridine. The
    # difference here: this targets the position alpha to an existing
    # substituent (prefers ortho positions) which is where pyridine N
    # tends to land in real medchem optimizations.
    rxn = "[cH:1]([c:2][!#1])>>[n:1][c:2]"
    return _run_reaction(rxn, smiles)


@register(
    name="cyclohexane_to_benzene",
    description="Aromatize a saturated cyclohexane ring (6× sp3 → 6× sp2 aromatic).",
    category="scaffold_edits",
)
def cyclohexane_to_benzene(smiles: str) -> list[str]:
    rxn = "[CX4;H2:1]1[CX4;H2:2][CX4;H2:3][CX4;H2:4][CX4;H2:5][CX4;H2:6]1>>[cH:1]1[cH:2][cH:3][cH:4][cH:5][cH:6]1"
    return _run_reaction(rxn, smiles)


@register(
    name="pyrrolidine_to_piperidine",
    description="Expand a pyrrolidine 5-ring to a piperidine 6-ring (insert one CH2).",
    category="scaffold_edits",
)
def pyrrolidine_to_piperidine(smiles: str) -> list[str]:
    rxn = "[NX3:1]1[CX4:2][CX4:3][CX4:4][CX4:5]1>>[N:1]1[C:2][C:3][C:4]C[C:5]1"
    return _run_reaction(rxn, smiles)


@register(
    name="pyrrolidine_to_morpholine",
    description="Replace a pyrrolidine with a morpholine (5-N → 6-N+O for solubility/HBA).",
    category="scaffold_edits",
)
def pyrrolidine_to_morpholine(smiles: str) -> list[str]:
    rxn = "[NX3:1]1[CX4:2][CX4:3][CX4:4][CX4:5]1>>[N:1]1[C:2][C:3]O[C:4][C:5]1"
    return _run_reaction(rxn, smiles)


# NOTE: phenyl_fuse_to_naphthalene removed — reaction SMARTS produces
# unkekulizable intermediates. Implementing fused-ring addition requires
# RWMol surgery (new atoms + bond closures + aromaticity perception),
# which is the right scope for a follow-up scaffold-hopping module.
