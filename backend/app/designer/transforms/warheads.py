"""Covalent warheads — install Michael acceptors / cysteine reactives.

These are the transforms that close the original Designer gap: when the
user says "add an acrylamide for Cys12", we need a deterministic chemistry
operation, not a similarity-preserving structural analog.

Each transform uses an RDKit reaction SMARTS that converts a free amine
(or alcohol, or other anchor) into the warhead form. The reaction captures
exactly one transformation per call so users see what changed.
"""
from . import register, _run_reaction


@register(
    name="add_acrylamide_to_amine",
    description="Convert a primary or secondary amine into an N-acrylamide (Michael acceptor for Cys).",
    category="warheads",
)
def add_acrylamide_to_amine(smiles: str) -> list[str]:
    # [N;H1,H2] keeps tertiary amines untouched; one acrylamide per call.
    rxn = "[#7;H1,H2;!$(N=*);!$(NC=O):1]>>[N:1]C(=O)C=C"
    return _run_reaction(rxn, smiles)


@register(
    name="add_chloroacetamide_to_amine",
    description="Convert an amine into an N-chloroacetamide warhead (mild Cys reactive).",
    category="warheads",
)
def add_chloroacetamide_to_amine(smiles: str) -> list[str]:
    rxn = "[#7;H1,H2;!$(N=*);!$(NC=O):1]>>[N:1]C(=O)CCl"
    return _run_reaction(rxn, smiles)


@register(
    name="add_acrylate_to_alcohol",
    description="Convert an alcohol into an O-acrylate (ester-form Michael acceptor).",
    category="warheads",
)
def add_acrylate_to_alcohol(smiles: str) -> list[str]:
    rxn = "[OX2;H1:1][C:2]>>[O:1]([C:2])C(=O)C=C"
    return _run_reaction(rxn, smiles)


@register(
    name="add_propargyl_to_amine",
    description="Convert an amine into an N-propargylamide warhead (Cu-click handle, mild reactivity).",
    category="warheads",
)
def add_propargyl_to_amine(smiles: str) -> list[str]:
    rxn = "[#7;H1,H2;!$(N=*);!$(NC=O):1]>>[N:1]C(=O)C#C"
    return _run_reaction(rxn, smiles)


@register(
    name="add_vinyl_sulfone_to_amine",
    description="Install an N-vinyl sulfonamide warhead (potent Michael acceptor).",
    category="warheads",
)
def add_vinyl_sulfone_to_amine(smiles: str) -> list[str]:
    rxn = "[#7;H1,H2;!$(N=*);!$(NC=O):1]>>[N:1]S(=O)(=O)C=C"
    return _run_reaction(rxn, smiles)
