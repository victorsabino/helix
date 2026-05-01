"""Lead optimization using REINVENT4's specialized generators.

After the initial RL round identifies promising scaffolds, this module:
1. Extracts Murcko scaffolds from top hits
2. Runs LibInvent to explore R-groups on the scaffold
3. OR runs Mol2Mol to generate similar molecules
4. Scores the focused library with the same Vina + ADMET pipeline
"""

from __future__ import annotations

import asyncio
import csv
import io
import logging
import os
import subprocess
import tempfile
from collections import Counter
from pathlib import Path
from typing import Optional

from rdkit import Chem
from rdkit.Chem import AllChem
from rdkit.Chem.Scaffolds import MurckoScaffold

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Paths — resolved from REINVENT4_DIR env var, else <repo-root>/reinvent4.
# Override with: export REINVENT4_DIR=/path/to/REINVENT4
# ---------------------------------------------------------------------------

_REPO_ROOT = Path(__file__).resolve().parents[3]
_REINVENT4_DIR = Path(os.environ.get("REINVENT4_DIR", _REPO_ROOT / "reinvent4"))
LIBINVENT_PRIOR = str(_REINVENT4_DIR / "priors" / "libinvent.prior")
MOL2MOL_PRIOR = str(_REINVENT4_DIR / "priors" / "mol2mol_medium_similarity.prior")
REINVENT4_VENV = str(_REINVENT4_DIR / ".venv" / "bin" / "reinvent")


# ---------------------------------------------------------------------------
# Scaffold extraction
# ---------------------------------------------------------------------------

def extract_scaffolds(molecules: list[dict], top_n: int = 3) -> list[str]:
    """Extract Murcko scaffolds from top molecules.

    Uses RDKit MurckoDecomposition to get generic scaffolds.
    Returns top_n most common scaffolds as SMILES.
    For LibInvent, the returned SMILES include [*] where R-groups attach.
    """
    scaffold_counts: Counter = Counter()

    for entry in molecules:
        smiles = entry.get("smiles", "")
        mol = Chem.MolFromSmiles(smiles)
        if mol is None:
            continue
        try:
            scaffold = MurckoScaffold.GetScaffoldForMol(mol)
            scaffold_smiles = Chem.MolToSmiles(scaffold)
            if scaffold_smiles:
                scaffold_counts[scaffold_smiles] += 1
        except Exception as e:
            logger.debug("Scaffold extraction failed for %s: %s", smiles, e)

    if not scaffold_counts:
        # Fall back to generic scaffold of each molecule
        scaffolds = []
        for entry in molecules[:top_n]:
            scaffolds.append(entry.get("smiles", ""))
        return scaffolds

    # Return top_n most common
    return [s for s, _ in scaffold_counts.most_common(top_n)]


def _add_attachment_points(scaffold_smiles: str) -> str:
    """Add [*] attachment points to a Murcko scaffold for LibInvent.

    Strategy: replace terminal -H on ring carbons with [*] to mark
    potential R-group positions.  If scaffold already has [*], return as-is.
    """
    if "[*]" in scaffold_smiles or "*" in scaffold_smiles:
        return scaffold_smiles

    mol = Chem.MolFromSmiles(scaffold_smiles)
    if mol is None:
        return scaffold_smiles

    # Find ring atoms with available valence (potential R-group positions)
    ring_info = mol.GetRingInfo()
    ring_atoms = set(a for ring in ring_info.AtomRings() for a in ring)

    attachment_added = False
    em = Chem.RWMol(mol)

    for atom_idx in list(ring_atoms)[:2]:  # up to 2 attachment points
        atom = em.GetAtomWithIdx(atom_idx)
        if atom.GetTotalNumHs() > 0:
            # Add dummy atom as attachment point
            dummy_idx = em.AddAtom(Chem.Atom(0))  # atomic num 0 = [*]
            em.AddBond(atom_idx, dummy_idx, Chem.BondType.SINGLE)
            attachment_added = True

    if not attachment_added:
        return scaffold_smiles

    try:
        Chem.SanitizeMol(em)
        result = Chem.MolToSmiles(em)
        return result
    except Exception:
        return scaffold_smiles


# ---------------------------------------------------------------------------
# LibInvent
# ---------------------------------------------------------------------------

def prepare_libinvent_input(scaffolds: list[str]) -> str:
    """Convert scaffolds to LibInvent format with [*] attachment points.

    LibInvent expects scaffold SMILES with [*] marking R-group positions,
    one per line.
    Returns a multi-line string suitable for writing to a .smi file.
    """
    lines = []
    for s in scaffolds:
        with_ap = _add_attachment_points(s)
        lines.append(with_ap)
    return "\n".join(lines)


async def run_libinvent(
    scaffolds: list[str],
    n: int = 100,
) -> list[dict]:
    """Run REINVENT4 LibInvent to explore R-groups on given scaffolds.

    Returns list of {"smiles": str, "name": str, "source": "libinvent"}
    """
    if not Path(LIBINVENT_PRIOR).exists():
        logger.error("LibInvent prior not found: %s", LIBINVENT_PRIOR)
        return []
    if not Path(REINVENT4_VENV).exists():
        logger.error("REINVENT4 venv not found: %s", REINVENT4_VENV)
        return []

    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)

        # Write scaffold SMILES file
        scaffold_input = prepare_libinvent_input(scaffolds)
        smi_path = tmpdir / "scaffolds.smi"
        smi_path.write_text(scaffold_input)

        output_csv = tmpdir / "libinvent_out.csv"
        config_path = tmpdir / "libinvent.toml"

        config = f"""run_type = "sampling"
device = "cpu"

[parameters]
model_file = "{LIBINVENT_PRIOR}"
output_file = "{output_csv}"
num_smiles = {n}
unique_molecules = true
randomize_smiles = true
smiles_file = "{smi_path}"
"""
        config_path.write_text(config)

        logger.info("Running LibInvent with %d scaffolds, n=%d", len(scaffolds), n)
        try:
            proc = await asyncio.create_subprocess_exec(
                REINVENT4_VENV, str(config_path),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=300)
        except asyncio.TimeoutError:
            logger.error("LibInvent timed out")
            return []
        except Exception as e:
            logger.error("LibInvent subprocess error: %s", e)
            return []

        if proc.returncode != 0:
            logger.error("LibInvent failed (rc=%d): %s", proc.returncode, stderr.decode()[:500])
            return []

        return _parse_reinvent_csv(output_csv, source="libinvent")


# ---------------------------------------------------------------------------
# Mol2Mol
# ---------------------------------------------------------------------------

async def run_mol2mol(
    reference_smiles: list[str],
    n: int = 100,
) -> list[dict]:
    """Run REINVENT4 Mol2Mol to generate molecules similar to references.

    Returns list of {"smiles": str, "name": str, "source": "mol2mol"}
    """
    if not Path(MOL2MOL_PRIOR).exists():
        logger.error("Mol2Mol prior not found: %s", MOL2MOL_PRIOR)
        return []
    if not Path(REINVENT4_VENV).exists():
        logger.error("REINVENT4 venv not found: %s", REINVENT4_VENV)
        return []

    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)

        smi_path = tmpdir / "references.smi"
        smi_path.write_text("\n".join(reference_smiles))

        output_csv = tmpdir / "mol2mol_out.csv"
        config_path = tmpdir / "mol2mol.toml"

        config = f"""run_type = "sampling"
device = "cpu"

[parameters]
model_file = "{MOL2MOL_PRIOR}"
output_file = "{output_csv}"
num_smiles = {n}
unique_molecules = true
randomize_smiles = true
smiles_file = "{smi_path}"
sample_strategy = "multinomial"
"""
        config_path.write_text(config)

        logger.info("Running Mol2Mol with %d references, n=%d", len(reference_smiles), n)
        try:
            proc = await asyncio.create_subprocess_exec(
                REINVENT4_VENV, str(config_path),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=300)
        except asyncio.TimeoutError:
            logger.error("Mol2Mol timed out")
            return []
        except Exception as e:
            logger.error("Mol2Mol subprocess error: %s", e)
            return []

        if proc.returncode != 0:
            logger.error("Mol2Mol failed (rc=%d): %s", proc.returncode, stderr.decode()[:500])
            return []

        return _parse_reinvent_csv(output_csv, source="mol2mol")


# ---------------------------------------------------------------------------
# CSV parsing helper
# ---------------------------------------------------------------------------

def _parse_reinvent_csv(csv_path: Path, source: str) -> list[dict]:
    """Parse REINVENT4 output CSV into molecule dicts."""
    if not csv_path.exists():
        logger.error("Expected output file not found: %s", csv_path)
        return []

    results = []
    try:
        with open(csv_path) as f:
            reader = csv.DictReader(f)
            for i, row in enumerate(reader):
                # REINVENT output columns vary; try common names
                smiles = (
                    row.get("SMILES")
                    or row.get("smiles")
                    or row.get("Smiles")
                    or ""
                ).strip()
                if not smiles:
                    continue
                # Validate
                mol = Chem.MolFromSmiles(smiles)
                if mol is None:
                    continue
                results.append({
                    "smiles": smiles,
                    "name": f"{source}_{i:04d}",
                    "source": source,
                })
    except Exception as e:
        logger.error("Failed to parse CSV %s: %s", csv_path, e)

    logger.info("Parsed %d valid molecules from %s output", len(results), source)
    return results


# ---------------------------------------------------------------------------
# Full pipeline
# ---------------------------------------------------------------------------

async def optimize_leads(
    top_molecules: list[dict],
    mode: str = "mol2mol",
    n_per_scaffold: int = 50,
) -> list[dict]:
    """Full lead optimization pipeline.

    Args:
        top_molecules: list of {"smiles": str, ...} — the best hits from Phase B
        mode: "libinvent" or "mol2mol"
        n_per_scaffold: how many molecules to generate per scaffold/reference

    Returns:
        list of new molecule dicts for scoring
    """
    if not top_molecules:
        logger.warning("No top molecules provided to optimize_leads")
        return []

    scaffolds = extract_scaffolds(top_molecules, top_n=3)
    logger.info("Extracted %d scaffolds for lead optimization (mode=%s)", len(scaffolds), mode)

    if mode == "libinvent":
        raw = await run_libinvent(scaffolds, n=n_per_scaffold * len(scaffolds))
    elif mode == "mol2mol":
        ref_smiles = [m["smiles"] for m in top_molecules[:5]]
        raw = await run_mol2mol(ref_smiles, n=n_per_scaffold * len(ref_smiles))
    else:
        raise ValueError(f"Unknown mode: {mode!r}. Choose 'libinvent' or 'mol2mol'.")

    # Filter: valid + novel (not in top_molecules)
    known = {m["smiles"] for m in top_molecules}
    filtered = [m for m in raw if m["smiles"] not in known]

    logger.info("Lead optimization yielded %d novel molecules (from %d raw)", len(filtered), len(raw))
    return filtered
