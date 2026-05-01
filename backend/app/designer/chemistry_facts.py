"""Deterministic chemistry analysis for grounding LLM rationales.

The local LLM (gemma3:12b) will confidently hallucinate scaffold names —
we caught it calling a 2-aryl thiazole a "tetrahydroquinoline benzamide".
This module replaces LLM guesses with RDKit-computed facts that downstream
prompts can inject as ground truth.

Public API:
  analyze(smiles) -> ChemistryFacts
  format_for_llm(facts) -> str   # ready to inject into a prompt
"""
from __future__ import annotations

from dataclasses import dataclass, asdict, field
from typing import Any

try:
    from rdkit import Chem
    from rdkit.Chem import AllChem, Descriptors, QED, Crippen, Lipinski
    from rdkit.Chem.Scaffolds import MurckoScaffold
    _HAS_RDKIT = True
except Exception:  # pragma: no cover
    _HAS_RDKIT = False


@dataclass
class ChemistryFacts:
    smiles: str
    canonical_smiles: str = ""
    formula: str = ""
    mw: float = 0.0
    logp: float = 0.0
    hbd: int = 0
    hba: int = 0
    tpsa: float = 0.0
    qed: float = 0.0
    rotatable: int = 0
    ring_count: int = 0
    aromatic_rings: int = 0
    lipinski_pass: bool = False
    ring_systems: list[str] = field(default_factory=list)
    functional_groups: list[str] = field(default_factory=list)
    scaffold_class: str = ""
    murcko_smiles: str = ""
    valid: bool = False
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ─── Ring system SMARTS dictionary ──────────────────────────────────────────
# Ordered most-specific → least-specific so the first match wins per ring.
# Each entry: (display_name, SMARTS).

RING_SYSTEMS: list[tuple[str, str]] = [
    # Fused / bicyclic — match these BEFORE their isolated parent rings
    ("indole", "c1ccc2[nH]ccc2c1"),
    ("benzimidazole", "c1ccc2[nH]cnc2c1"),
    ("benzofuran", "c1ccc2occc2c1"),
    ("benzothiazole", "c1ccc2scnc2c1"),
    ("benzothiophene", "c1ccc2sccc2c1"),
    ("indazole", "c1ccc2[nH]ncc2c1"),
    ("quinoline", "c1ccc2ncccc2c1"),
    ("isoquinoline", "c1ccc2cnccc2c1"),
    ("quinazoline", "c1ccc2ncncc2c1"),
    ("quinoxaline", "c1ccc2nccnc2c1"),
    ("naphthalene", "c1ccc2ccccc2c1"),
    ("purine", "c1nc2[nH]cnc2cn1"),
    ("pteridine", "c1cnc2nccnc2n1"),
    ("carbazole", "c1ccc2c(c1)[nH]c1ccccc12"),
    # 6-membered aromatics
    ("pyrimidine", "c1cncnc1"),
    ("pyrazine", "c1cnccn1"),
    ("pyridazine", "c1ccnnc1"),
    ("pyridine", "c1ccncc1"),
    ("triazine", "c1ncncn1"),
    ("benzene", "c1ccccc1"),
    # 5-membered aromatics
    ("imidazole", "c1[nH]cnc1"),
    ("pyrazole", "c1cc[nH]n1"),
    ("triazole", "c1[nH]ncn1"),
    ("tetrazole", "c1nnn[nH]1"),
    ("oxazole", "c1ocnc1"),
    ("isoxazole", "c1ccno1"),
    ("thiazole", "c1cscn1"),
    ("isothiazole", "c1cnsc1"),
    ("furan", "c1ccoc1"),
    ("thiophene", "c1ccsc1"),
    ("pyrrole", "c1cc[nH]c1"),
    # 6-membered saturated / heterocyclic
    ("morpholine", "C1COCCN1"),
    ("piperazine", "C1CNCCN1"),
    ("piperidine", "C1CCNCC1"),
    ("tetrahydropyran", "C1CCOCC1"),
    ("cyclohexane", "C1CCCCC1"),
    # 5-membered saturated
    ("pyrrolidine", "C1CCNC1"),
    ("tetrahydrofuran", "C1CCOC1"),
    ("imidazolidine", "C1CNCN1"),
    ("cyclopentane", "C1CCCC1"),
    # Strained
    ("aziridine", "C1CN1"),
    ("oxirane", "C1CO1"),
    ("cyclopropane", "C1CC1"),
    ("cyclobutane", "C1CCC1"),
    # β-lactam / sulfa
    ("β-lactam", "O=C1NCC1"),
    ("β-lactone", "O=C1OCC1"),
]

# ─── Functional group SMARTS dictionary ─────────────────────────────────────

FUNCTIONAL_GROUPS: list[tuple[str, str]] = [
    # Covalent warheads (relevant for cysteine targeting!) — check these first
    ("acrylamide warhead", "[NX3][C](=O)[CH]=[CH2]"),
    ("chloroacetamide warhead", "[NX3][C](=O)[CH2]Cl"),
    ("vinyl sulfone warhead", "[CH]=[CH][S](=O)(=O)"),
    ("acrylate warhead", "[OX2][C](=O)[CH]=[CH2]"),
    ("propargyl warhead", "[NX3][C](=O)[C]#[C]"),
    ("epoxide warhead", "[C]1[O][C]1"),
    # Common medicinal-chemistry groups
    ("primary amide", "[NX3H2][CX3]=[OX1]"),
    ("secondary amide", "[NX3H1][CX3]=[OX1]"),
    ("tertiary amide", "[NX3H0][CX3]=[OX1]"),
    ("urea", "[NX3][CX3](=[OX1])[NX3]"),
    ("carbamate", "[NX3][CX3](=[OX1])[OX2]"),
    ("sulfonamide", "[SX4](=[OX1])(=[OX1])[NX3]"),
    ("sulfone", "[SX4](=[OX1])(=[OX1])[#6]"),
    ("sulfoxide", "[SX3](=[OX1])[#6]"),
    ("ester", "[CX3](=[OX1])[OX2][#6;!$(C=O)]"),
    ("carboxylic acid", "[CX3](=[OX1])[OX2H1]"),
    ("aldehyde", "[CX3H1](=O)"),
    ("ketone", "[CX3](=[OX1])[#6][#6]"),
    ("nitrile", "[NX1]#[CX2]"),
    ("nitro", "[NX3+](=[OX1])[OX1-]"),
    ("primary amine", "[NX3;H2;!$(NC=O);!$(N=*)]"),
    ("secondary amine", "[NX3;H1;!$(NC=O);!$(N=*)][#6]"),
    ("tertiary amine", "[NX3;H0;!$(NC=O);!$(N=*)]([#6])([#6])[#6]"),
    ("guanidine", "[NX3]C(=[NX2])[NX3]"),
    ("amidine", "[NX3][CX3]=[NX2]"),
    ("phenol", "[OH][c]"),
    ("aniline", "[NH2][c]"),
    ("alcohol", "[OX2H1][CX4]"),
    ("ether", "[OD2]([#6;!$(C=O)])[#6;!$(C=O)]"),
    ("thioether", "[SD2]([#6])[#6]"),
    ("thiol", "[SX2H1]"),
    ("trifluoromethyl", "[CX4](F)(F)F"),
    ("difluoromethyl", "[CX4;H1](F)F"),
    ("aryl fluoride", "[F][c]"),
    ("aryl chloride", "[Cl][c]"),
    ("aryl bromide", "[Br][c]"),
    ("alkyl halide", "[F,Cl,Br,I][CX4]"),
    ("hydrazine", "[NX3][NX3]"),
    ("imine", "[CX3]=[NX2]"),
    ("phosphate", "[PX4](=O)([O])([O])[O]"),
    ("boronic acid", "[BX3]([OH])[OH]"),
]


def _safe_mol(smiles: str):
    if not _HAS_RDKIT or not smiles:
        return None
    try:
        return Chem.MolFromSmiles(smiles)
    except Exception:
        return None


def _detect_ring_systems(mol) -> list[str]:
    """Return ordered list of named ring systems present in the molecule.

    Each ring atom is assigned to AT MOST one named system, with fused
    bicyclics matched first so we don't double-count their constituent
    rings (e.g., indole won't also report benzene + pyrrole).
    """
    if mol is None:
        return []
    found: list[str] = []
    consumed_atoms: set[int] = set()
    for name, smarts in RING_SYSTEMS:
        patt = Chem.MolFromSmarts(smarts)
        if patt is None:
            continue
        for match in mol.GetSubstructMatches(patt):
            match_set = set(match)
            if match_set & consumed_atoms:
                continue
            found.append(name)
            consumed_atoms |= match_set
    return found


def _detect_functional_groups(mol) -> list[str]:
    """Return unique list of functional groups present.

    Unlike ring detection we DO allow overlap (a molecule can have many
    amides). We dedupe by name only — if two amides are present we list
    'amide' once.
    """
    if mol is None:
        return []
    seen: set[str] = set()
    out: list[str] = []
    for name, smarts in FUNCTIONAL_GROUPS:
        patt = Chem.MolFromSmarts(smarts)
        if patt is None:
            continue
        if mol.HasSubstructMatch(patt) and name not in seen:
            seen.add(name)
            out.append(name)
    return out


def _scaffold_class(rings: list[str]) -> str:
    """Build a scaffold class label from the detected ring systems."""
    if not rings:
        return "acyclic"
    if len(rings) == 1:
        return rings[0]
    # Distinct rings only, in detection order
    seen = set()
    distinct = []
    for r in rings:
        if r not in seen:
            seen.add(r)
            distinct.append(r)
    return " + ".join(distinct)


def analyze(smiles: str) -> ChemistryFacts:
    facts = ChemistryFacts(smiles=smiles)
    if not _HAS_RDKIT:
        facts.error = "RDKit unavailable"
        return facts
    mol = _safe_mol(smiles)
    if mol is None:
        facts.error = "Could not parse SMILES"
        return facts

    facts.valid = True
    try:
        facts.canonical_smiles = Chem.MolToSmiles(mol)
        facts.formula = Chem.rdMolDescriptors.CalcMolFormula(mol)
        facts.mw = round(Descriptors.MolWt(mol), 2)
        facts.logp = round(Crippen.MolLogP(mol), 2)
        facts.hbd = int(Lipinski.NumHDonors(mol))
        facts.hba = int(Lipinski.NumHAcceptors(mol))
        facts.tpsa = round(Descriptors.TPSA(mol), 1)
        facts.qed = round(QED.qed(mol), 3)
        facts.rotatable = int(Lipinski.NumRotatableBonds(mol))
        facts.ring_count = mol.GetRingInfo().NumRings()
        facts.aromatic_rings = sum(
            1 for r in mol.GetRingInfo().AtomRings()
            if all(mol.GetAtomWithIdx(a).GetIsAromatic() for a in r)
        )
        facts.lipinski_pass = (
            facts.mw <= 500
            and facts.logp <= 5
            and facts.hbd <= 5
            and facts.hba <= 10
        )
        try:
            scaffold = MurckoScaffold.GetScaffoldForMol(mol)
            facts.murcko_smiles = Chem.MolToSmiles(scaffold) if scaffold else ""
        except Exception:
            facts.murcko_smiles = ""

        facts.ring_systems = _detect_ring_systems(mol)
        facts.functional_groups = _detect_functional_groups(mol)
        facts.scaffold_class = _scaffold_class(facts.ring_systems)
    except Exception as e:
        facts.error = f"Analysis failed: {e}"
    return facts


def format_for_llm(facts: ChemistryFacts) -> str:
    """Render a ground-truth block for injection into LLM prompts.

    The LLM is then instructed to use ONLY these facts when describing the
    molecule's chemistry, eliminating the scaffold-naming hallucination.
    """
    if not facts.valid:
        return f"GROUND TRUTH (RDKit): could not parse SMILES — do not describe chemistry."
    rings = ", ".join(facts.ring_systems) if facts.ring_systems else "(no rings)"
    groups = ", ".join(facts.functional_groups) if facts.functional_groups else "(none flagged)"
    return (
        "GROUND TRUTH from RDKit — use ONLY these facts when describing chemistry; "
        "do NOT invent scaffold names:\n"
        f"- Canonical SMILES: {facts.canonical_smiles}\n"
        f"- Formula: {facts.formula} (MW {facts.mw})\n"
        f"- Scaffold class: {facts.scaffold_class}\n"
        f"- Ring systems present: {rings}\n"
        f"- Functional groups present: {groups}\n"
        f"- Properties: logP {facts.logp}, HBD {facts.hbd}, HBA {facts.hba}, "
        f"TPSA {facts.tpsa}, QED {facts.qed}, rotatable {facts.rotatable}\n"
        f"- Lipinski compliant: {facts.lipinski_pass}"
    )
