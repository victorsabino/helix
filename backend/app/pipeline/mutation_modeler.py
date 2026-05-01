"""Mutation Modeling Module — wild-type vs. mutant protein comparison.

Workflow:
1. Parse a HGVS-style variant string (e.g. "p.Gly874Glu")
2. Model the mutant structure via pdbfixer (preferred) or BioPython fallback
3. Dock a molecule against both structures and compute selectivity
4. Analyze structural impact of the mutation

Dependencies: biopython, pdbfixer (openmm), rdkit
"""
from __future__ import annotations

import logging
import math
import os
import re
import subprocess
import sys
import tempfile

from Bio.PDB import DSSP, PDBIO, PDBParser, Select

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Amino-acid code tables
# ---------------------------------------------------------------------------

THREE_TO_ONE: dict[str, str] = {
    "ALA": "A", "ARG": "R", "ASN": "N", "ASP": "D", "CYS": "C",
    "GLN": "Q", "GLU": "E", "GLY": "G", "HIS": "H", "ILE": "I",
    "LEU": "L", "LYS": "K", "MET": "M", "PHE": "F", "PRO": "P",
    "SER": "S", "THR": "T", "TRP": "W", "TYR": "Y", "VAL": "V",
}

ONE_TO_THREE: dict[str, str] = {v: k for k, v in THREE_TO_ONE.items()}

# Physicochemical property groups used for severity classification
_CHARGE_POS  = {"ARG", "LYS", "HIS"}
_CHARGE_NEG  = {"ASP", "GLU"}
_POLAR       = {"SER", "THR", "ASN", "GLN", "TYR", "CYS"}
_HYDROPHOBIC = {"ALA", "VAL", "ILE", "LEU", "MET", "PHE", "TRP", "PRO"}
_SPECIAL     = {"GLY"}  # no side-chain — always radical to/from


def _property_group(aa3: str) -> str:
    """Return broad physicochemical group for a 3-letter residue code."""
    if aa3 in _CHARGE_POS:
        return "positive"
    if aa3 in _CHARGE_NEG:
        return "negative"
    if aa3 in _POLAR:
        return "polar"
    if aa3 in _HYDROPHOBIC:
        return "hydrophobic"
    if aa3 in _SPECIAL:
        return "special"
    return "unknown"


def _mutation_severity(wt: str, mut: str) -> str:
    """
    Classify substitution severity.
      conservative     — same physicochemical group
      non-conservative — different group (charge / polarity / size)
      radical          — involves glycine, or opposite charges, or Pro
    """
    if wt == "GLY" or mut == "GLY" or wt == "PRO" or mut == "PRO":
        return "radical"
    g1, g2 = _property_group(wt), _property_group(mut)
    if g1 == g2:
        return "conservative"
    if {g1, g2} & {"positive", "negative"} and g1 != g2:
        return "radical"
    return "non-conservative"


# ---------------------------------------------------------------------------
# Part 2 — mutation string parsing
# ---------------------------------------------------------------------------

def parse_mutation(variant: str) -> tuple[str, int, str]:
    """Parse HGVS protein variant string to (wt_3letter, position, mut_3letter).

    Accepts:
      "p.Gly874Glu"   → ("GLY", 874, "GLU")
      "Gly874Glu"     → ("GLY", 874, "GLU")
      "G874E"         → ("GLY", 874, "GLU")   (1-letter codes)
    """
    variant = variant.strip()
    # Strip "p." prefix
    if variant.startswith("p."):
        variant = variant[2:]

    # Try 3-letter format: Gly874Glu
    m = re.fullmatch(r"([A-Za-z]{3})(\d+)([A-Za-z]{3})", variant)
    if m:
        wt_raw, pos_raw, mut_raw = m.groups()
        wt = wt_raw.upper()
        mut = mut_raw.upper()
        if wt not in THREE_TO_ONE:
            raise ValueError(f"Unknown wild-type residue code: {wt_raw!r}")
        if mut not in THREE_TO_ONE:
            raise ValueError(f"Unknown mutant residue code: {mut_raw!r}")
        return wt, int(pos_raw), mut

    # Try 1-letter format: G874E
    m = re.fullmatch(r"([A-Z])(\d+)([A-Z])", variant)
    if m:
        wt1, pos_raw, mut1 = m.groups()
        if wt1 not in ONE_TO_THREE:
            raise ValueError(f"Unknown wild-type 1-letter code: {wt1!r}")
        if mut1 not in ONE_TO_THREE:
            raise ValueError(f"Unknown mutant 1-letter code: {mut1!r}")
        return ONE_TO_THREE[wt1], int(pos_raw), ONE_TO_THREE[mut1]

    raise ValueError(
        f"Cannot parse variant string {variant!r}. "
        "Expected formats: 'p.Gly874Glu', 'Gly874Glu', or 'G874E'."
    )


# ---------------------------------------------------------------------------
# Part 1 — mutant structure modeling
# ---------------------------------------------------------------------------

def _model_mutant_pdbfixer(
    pdb_path: str,
    chain_id: str,
    position: int,
    wt_res: str,
    mut_res: str,
    out_path: str,
) -> None:
    """Apply point mutation using pdbfixer and write result to out_path."""
    from pdbfixer import PDBFixer
    from openmm.app import PDBFile

    fixer = PDBFixer(filename=pdb_path)
    mutation_spec = f"{wt_res}-{position}-{mut_res}"
    fixer.applyMutations([mutation_spec], chain_id)
    fixer.findMissingResidues()
    fixer.findMissingAtoms()
    fixer.addMissingAtoms()

    with open(out_path, "w") as fh:
        PDBFile.writeFile(fixer.topology, fixer.positions, fh)


def _model_mutant_biopython(
    pdb_path: str,
    chain_id: str,
    position: int,
    wt_res: str,
    mut_res: str,
    out_path: str,
) -> None:
    """BioPython fallback: rename the target residue and strip side-chain atoms
    beyond CB so the mutant PDB has the correct residue identity.  Note: this
    does NOT add new atoms — it is only suitable for generating a tagged PDB
    for downstream rotamer modeling or qualitative docking comparisons."""

    parser = PDBParser(QUIET=True)
    structure = parser.get_structure("wt", pdb_path)

    mutated = False
    for model in structure:
        for chain in model:
            if chain.id != chain_id:
                continue
            for residue in chain:
                if residue.get_id()[1] == position:
                    actual = residue.get_resname().strip()
                    if actual != wt_res:
                        logger.warning(
                            "Expected %s at position %d but found %s — proceeding anyway.",
                            wt_res, position, actual,
                        )
                    residue.resname = mut_res
                    # Remove side-chain atoms beyond CB (leaves backbone intact)
                    keep = {"N", "CA", "C", "O", "CB"}
                    atoms_to_remove = [a.id for a in residue if a.id not in keep]
                    for atom_id in atoms_to_remove:
                        residue.detach_child(atom_id)
                    mutated = True
                    break
            if mutated:
                break
        if mutated:
            break

    if not mutated:
        raise ValueError(
            f"Residue {wt_res}{position} not found in chain {chain_id} of {pdb_path}"
        )

    io = PDBIO()
    io.set_structure(structure)
    io.save(out_path)


def build_mutant_structure(
    pdb_path: str,
    variant: str,
    chain_id: str = "A",
    output_dir: str | None = None,
) -> dict:
    """Create a mutant PDB from a wild-type structure.

    Parameters
    ----------
    pdb_path  : Path to wild-type PDB file.
    variant   : HGVS variant string, e.g. "p.Gly874Glu".
    chain_id  : Chain containing the target residue (default "A").
    output_dir: Where to write mutant PDB; defaults to same directory as pdb_path.

    Returns
    -------
    {
        "wt_pdb_path":     str,
        "mutant_pdb_path": str,
        "variant":         str,
        "wt_residue":      str,
        "mutant_residue":  str,
        "position":        int,
        "method":          "pdbfixer" | "biopython",
    }
    """
    wt_res, position, mut_res = parse_mutation(variant)

    if output_dir is None:
        output_dir = os.path.dirname(os.path.abspath(pdb_path))
    os.makedirs(output_dir, exist_ok=True)

    base = os.path.splitext(os.path.basename(pdb_path))[0]
    mut_filename = f"{base}_{wt_res}{position}{mut_res}.pdb"
    mutant_pdb_path = os.path.join(output_dir, mut_filename)

    method = "pdbfixer"
    try:
        _model_mutant_pdbfixer(pdb_path, chain_id, position, wt_res, mut_res, mutant_pdb_path)
        logger.info("Mutant structure written via pdbfixer → %s", mutant_pdb_path)
    except Exception as e:
        logger.warning("pdbfixer failed (%s), falling back to BioPython.", e)
        method = "biopython"
        _model_mutant_biopython(pdb_path, chain_id, position, wt_res, mut_res, mutant_pdb_path)
        logger.info("Mutant structure written via BioPython fallback → %s", mutant_pdb_path)

    return {
        "wt_pdb_path": os.path.abspath(pdb_path),
        "mutant_pdb_path": os.path.abspath(mutant_pdb_path),
        "variant": variant,
        "wt_residue": wt_res,
        "mutant_residue": mut_res,
        "position": position,
        "chain_id": chain_id,
        "method": method,
    }


# ---------------------------------------------------------------------------
# Part 3 — differential docking / selectivity
# ---------------------------------------------------------------------------

VINA_BIN = os.path.join(os.path.dirname(__file__), "..", "..", "bin", "vina")


def _prepare_pdbqt(pdb_path: str) -> str:
    """Convert PDB → PDBQT; reuse existing file if present."""
    pdbqt_path = pdb_path.replace(".pdb", ".pdbqt")
    if os.path.exists(pdbqt_path) and os.path.getsize(pdbqt_path) > 100:
        return pdbqt_path
    try:
        subprocess.run(
            ["obabel", pdb_path, "-O", pdbqt_path, "-xr"],
            capture_output=True,
            timeout=120,
            check=False,
        )
        if os.path.exists(pdbqt_path) and os.path.getsize(pdbqt_path) > 100:
            return pdbqt_path
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass
    # Minimal fallback: copy PDB and rename extension
    import shutil
    shutil.copy(pdb_path, pdbqt_path)
    return pdbqt_path


def _find_pocket_center(pdb_path: str) -> tuple[float, float, float]:
    """Compute centroid of all CA atoms as a rough binding-site estimate."""
    parser = PDBParser(QUIET=True)
    structure = parser.get_structure("p", pdb_path)
    coords = [
        atom.get_vector().get_array()
        for atom in structure.get_atoms()
        if atom.name == "CA"
    ]
    if not coords:
        return (0.0, 0.0, 0.0)
    n = len(coords)
    cx = sum(c[0] for c in coords) / n
    cy = sum(c[1] for c in coords) / n
    cz = sum(c[2] for c in coords) / n
    return (cx, cy, cz)


def _run_vina(
    smiles: str,
    receptor_pdbqt: str,
    center: tuple[float, float, float],
    box_size: float = 25.0,
) -> float | None:
    """Run AutoDock Vina and return best affinity (kcal/mol) or None."""
    if not os.path.isfile(VINA_BIN):
        return None

    try:
        from rdkit import Chem
        from rdkit.Chem import AllChem
        from app.pipeline.layer4_scoring import _mol_to_pdbqt  # reuse existing helper
    except ImportError:
        return None

    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return None
    mol3d = Chem.AddHs(mol)
    if AllChem.EmbedMolecule(mol3d, randomSeed=42) != 0:
        return None
    AllChem.MMFFOptimizeMolecule(mol3d)

    ligand_pdbqt = _mol_to_pdbqt(mol3d)
    if not ligand_pdbqt:
        return None

    cx, cy, cz = center
    with tempfile.TemporaryDirectory() as tmpdir:
        lig_path = os.path.join(tmpdir, "ligand.pdbqt")
        out_path = os.path.join(tmpdir, "out.pdbqt")
        with open(lig_path, "w") as fh:
            fh.write(ligand_pdbqt)

        result = subprocess.run(
            [
                VINA_BIN,
                "--receptor", receptor_pdbqt,
                "--ligand", lig_path,
                "--center_x", str(round(cx, 3)),
                "--center_y", str(round(cy, 3)),
                "--center_z", str(round(cz, 3)),
                "--size_x", str(box_size),
                "--size_y", str(box_size),
                "--size_z", str(box_size),
                "--exhaustiveness", "8",
                "--num_modes", "1",
                "--out", out_path,
            ],
            capture_output=True,
            text=True,
            timeout=120,
        )
        for line in result.stdout.splitlines():
            stripped = line.strip()
            if re.match(r"^1\s", stripped):
                parts = stripped.split()
                if len(parts) >= 2:
                    try:
                        return float(parts[1])
                    except ValueError:
                        pass
    return None


async def compute_selectivity(
    smiles: str,
    wt_pdb_path: str,
    mutant_pdb_path: str,
    pocket_center: tuple[float, float, float] | None = None,
    pocket_radius: float = 15.0,
) -> dict:
    """Dock molecule against WT and mutant structures; return selectivity metrics.

    Returns
    -------
    {
        "wt_affinity":      float | None,   # kcal/mol
        "mutant_affinity":  float | None,   # kcal/mol
        "selectivity":      float | None,   # mutant − wt  (negative ⟹ prefers mutant)
        "delta_g":          float | None,   # ΔΔG estimate (same sign convention)
        "method":           str,
    }
    """
    if pocket_center is None:
        pocket_center = _find_pocket_center(wt_pdb_path)

    wt_pdbqt  = _prepare_pdbqt(wt_pdb_path)
    mut_pdbqt = _prepare_pdbqt(mutant_pdb_path)

    wt_aff  = _run_vina(smiles, wt_pdbqt,  pocket_center, box_size=pocket_radius * 1.67)
    mut_aff = _run_vina(smiles, mut_pdbqt, pocket_center, box_size=pocket_radius * 1.67)

    selectivity = None
    delta_g     = None
    if wt_aff is not None and mut_aff is not None:
        selectivity = mut_aff - wt_aff           # negative → mutant preferred
        delta_g     = selectivity                 # ΔΔG ≈ Δaffinity for rigid docking

    method = "vina" if (wt_aff is not None or mut_aff is not None) else "unavailable"

    return {
        "wt_affinity":     wt_aff,
        "mutant_affinity": mut_aff,
        "selectivity":     selectivity,
        "delta_g":         delta_g,
        "method":          method,
    }


# ---------------------------------------------------------------------------
# Part 4 — structural impact analysis
# ---------------------------------------------------------------------------

_SS_MAP = {"H": "helix", "G": "helix", "I": "helix",
           "E": "sheet", "B": "sheet",
           "T": "turn",  "S": "bend",  " ": "coil", "-": "coil"}


def _compute_sasa_flag(residue) -> bool:
    """Very rough SASA proxy: count atoms beyond CB — if >3 unique backbone
    neighbours, treat as surface-exposed.  Real SASA needs FreeSASA/DSSP."""
    # Count non-backbone atoms
    side_chain_atoms = [a for a in residue if a.name not in ("N", "CA", "C", "O")]
    return len(side_chain_atoms) > 1  # crude heuristic


def analyze_mutation_impact(pdb_path: str, variant: str, chain_id: str = "A") -> dict:
    """Analyze the structural context of a missense mutation.

    Returns
    -------
    {
        "position":          int,
        "wt_residue":        str,       # 3-letter
        "mutant_residue":    str,       # 3-letter
        "secondary_structure": str,     # helix / sheet / coil / turn / bend / unknown
        "solvent_accessible": bool,
        "nearby_residues":   list[dict],  # residues within 5 Å
        "structural_domain": str,
        "severity":          str,       # conservative / non-conservative / radical
    }
    """
    wt_res, position, mut_res = parse_mutation(variant)
    severity = _mutation_severity(wt_res, mut_res)

    parser = PDBParser(QUIET=True)
    structure = parser.get_structure("wt", pdb_path)

    # Locate target residue
    target_residue = None
    for model in structure:
        for chain in model:
            if chain.id != chain_id:
                continue
            for res in chain:
                if res.get_id()[1] == position:
                    target_residue = res
                    break
            break
        break

    if target_residue is None:
        return {
            "position": position,
            "wt_residue": wt_res,
            "mutant_residue": mut_res,
            "secondary_structure": "unknown",
            "solvent_accessible": None,
            "nearby_residues": [],
            "structural_domain": "unknown",
            "severity": severity,
            "error": f"Residue {position} not found in chain {chain_id}",
        }

    # --- Secondary structure via DSSP (best-effort) ---
    ss = "unknown"
    try:
        dssp = DSSP(structure[0], pdb_path, dssp="mkdssp")
        key = (chain_id, (" ", position, " "))
        if key in dssp:
            ss_code = dssp[key][2]
            ss = _SS_MAP.get(ss_code, "coil")
    except Exception:
        # DSSP binary not available — fall back to approximate from B-factor
        if target_residue:
            ss = "coil"

    # --- Solvent accessibility (crude) ---
    solvent_accessible = _compute_sasa_flag(target_residue)

    # --- Nearby residues (within 5 Å of any atom in target residue) ---
    target_atoms = list(target_residue.get_atoms())
    nearby: list[dict] = []
    for model in structure:
        for chain in model:
            for res in chain:
                if res == target_residue:
                    continue
                for ta in target_atoms:
                    for ra in res.get_atoms():
                        dist = ta - ra
                        if dist <= 5.0:
                            nearby.append({
                                "chain": chain.id,
                                "position": res.get_id()[1],
                                "residue": res.get_resname(),
                                "distance_angstrom": round(float(dist), 2),
                            })
                            break
                    else:
                        continue
                    break

    # Deduplicate, keep minimum distance per residue
    seen: dict[tuple, dict] = {}
    for nb in nearby:
        key = (nb["chain"], nb["position"])
        if key not in seen or nb["distance_angstrom"] < seen[key]["distance_angstrom"]:
            seen[key] = nb
    nearby_unique = sorted(seen.values(), key=lambda x: x["distance_angstrom"])

    # --- Structural domain heuristic (positional) ---
    # Uses rough collagen triple-helix / fibronectin / other patterns
    # For a production system, query PFAM/UniProt annotations
    total_residues = sum(1 for _ in structure.get_residues())
    frac = position / max(total_residues, 1)
    if frac < 0.2:
        domain = "N-terminal region"
    elif frac > 0.85:
        domain = "C-terminal region"
    else:
        domain = "central domain"

    return {
        "position": position,
        "wt_residue": wt_res,
        "mutant_residue": mut_res,
        "secondary_structure": ss,
        "solvent_accessible": solvent_accessible,
        "nearby_residues": nearby_unique[:10],  # top-10 closest
        "structural_domain": domain,
        "severity": severity,
    }


# ---------------------------------------------------------------------------
# Convenience: full pipeline in one call
# ---------------------------------------------------------------------------

async def run_mutation_pipeline(
    pdb_path: str,
    variant: str,
    smiles: str | None = None,
    chain_id: str = "A",
    output_dir: str | None = None,
    pocket_center: tuple[float, float, float] | None = None,
) -> dict:
    """End-to-end mutation analysis.

    1. Parse variant
    2. Build mutant structure
    3. Analyze structural impact
    4. (Optional) Compute selectivity if smiles provided

    Returns a merged result dict with all sub-results.
    """
    build_result   = build_mutant_structure(pdb_path, variant, chain_id, output_dir)
    impact_result  = analyze_mutation_impact(pdb_path, variant, chain_id)

    result = {**build_result, **impact_result}

    if smiles:
        selectivity = await compute_selectivity(
            smiles=smiles,
            wt_pdb_path=build_result["wt_pdb_path"],
            mutant_pdb_path=build_result["mutant_pdb_path"],
            pocket_center=pocket_center,
        )
        result["docking"] = selectivity

    return result
