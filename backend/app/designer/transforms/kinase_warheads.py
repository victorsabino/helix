"""Covalent-kinase warhead variants beyond plain acrylamide.

The directed-iterate suite scored covalent_kinase low (avg best Tanimoto
0.240) because the registry only offered the plain N-acrylamide warhead
(via warheads.add_acrylamide_to_amine). Real covalent kinase inhibitors
fine-tune Cys reactivity with substituted Michael acceptors:
cyanoacrylamides give *reversible* covalent binding (THZ1/CDK7, rilzabrutinib
BTK), methacrylamides dial down intrinsic reactivity for selectivity
(ARS-1620 KRAS-G12C lineage, several BTK leads), and α-fluoroacrylamides
sit between the two on the Hammett scale (used in JAK3, BTK programmes).
Each transform installs one of those substituted acrylamides on a free
amine — typically the aniline NH of a hinge-binding aminoquinazoline or
aminopyrimidine.
"""
from . import _run_reaction, register


@register(
    name="add_cyanoacrylamide_to_amine",
    description="Convert an amine into an N-(2-cyanoacrylamide) — reversible covalent Cys warhead (THZ1/CDK7, rilzabrutinib BTK).",
    category="kinase_warheads",
)
def add_cyanoacrylamide_to_amine(smiles: str) -> list[str]:
    rxn = "[#7;H1,H2;!$(N=*);!$(NC=O):1]>>[N:1]C(=O)C(=C)C#N"
    return _run_reaction(rxn, smiles)


@register(
    name="add_methacrylamide_to_amine",
    description="Convert an amine into an N-methacrylamide — α-methyl Michael acceptor that tempers reactivity for Cys selectivity (ARS-1620 lineage, BTK leads).",
    category="kinase_warheads",
)
def add_methacrylamide_to_amine(smiles: str) -> list[str]:
    rxn = "[#7;H1,H2;!$(N=*);!$(NC=O):1]>>[N:1]C(=O)C(=C)C"
    return _run_reaction(rxn, smiles)


@register(
    name="add_fluoroacrylamide_to_amine",
    description="Convert an amine into an N-(2-fluoroacrylamide) — α-fluoro Michael acceptor used to tune Cys reactivity in JAK3/BTK covalent inhibitors.",
    category="kinase_warheads",
)
def add_fluoroacrylamide_to_amine(smiles: str) -> list[str]:
    rxn = "[#7;H1,H2;!$(N=*);!$(NC=O):1]>>[N:1]C(=O)C(=C)F"
    return _run_reaction(rxn, smiles)
