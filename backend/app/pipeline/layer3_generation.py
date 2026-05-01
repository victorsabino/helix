"""Layer 3: Molecule Generation using REINVENT4.

Two modes:
  - "sampling"  : Fast (~5s). Sample directly from prior, no RL.
  - "rl"        : Full RL loop (~5–30 min). Runs REINVENT4 staged_learning with
                  QED + MW + Vina docking scoring, then samples from trained agent.
"""

from __future__ import annotations

import csv
import json
import logging
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

_BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
_REINVENT4_DIR = _BACKEND_DIR.parent / "reinvent4"
REINVENT4_VENV = str(_REINVENT4_DIR / ".venv" / "bin" / "reinvent")
REINVENT4_PRIOR = str(_REINVENT4_DIR / "priors" / "reinvent.prior")
REINVENT4_PYTHON = str(_REINVENT4_DIR / ".venv" / "bin" / "python")
VINA_BINARY = str(_BACKEND_DIR / "bin" / "vina")
SCORER_SCRIPT = str(Path(__file__).resolve().parent / "reinvent_scorer.py")

# ---------------------------------------------------------------------------
# Fallback molecules (used in mock mode or on hard failure)
# ---------------------------------------------------------------------------

FALLBACK_MOLECULES = [
    {"smiles": "CC(=O)Oc1ccccc1C(=O)O", "name": "Aspirin"},
    {"smiles": "CC(C)Cc1ccc(cc1)C(C)C(=O)O", "name": "Ibuprofen"},
    {"smiles": "OC(=O)c1ccccc1O", "name": "Salicylic acid"},
    {"smiles": "CC(=O)Nc1ccc(O)cc1", "name": "Acetaminophen"},
    {"smiles": "O=C(O)CC(O)(CC(=O)O)C(=O)O", "name": "Citric acid"},
    {"smiles": "CN1C=NC2=C1C(=O)N(C(=O)N2C)C", "name": "Caffeine"},
    {"smiles": "CC(C)(C)NCC(O)c1ccc(O)c(CO)c1", "name": "Salbutamol"},
    {"smiles": "O=C(O)c1cc(O)c(O)c(O)c1", "name": "Gallic acid"},
    {"smiles": "CC(C)NCC(O)c1ccc(O)c(O)c1", "name": "Isoprenaline"},
    {"smiles": "c1ccc(cc1)C(=O)NC2CCCCC2", "name": "Cyclohexyl benzamide"},
    {"smiles": "COc1ccc(NC(=O)N2CCN(C3CCCC3)CC2)cc1", "name": "Urea derivative"},
    {"smiles": "CCOc1cc(C(=O)NCc2ccfo2)cc(OCC)c1OCC", "name": "Triethoxy benzamide"},
    {"smiles": "O=C(COc1ccc(Cl)cc1Cl)NS(=O)(=O)c1ccc(F)cc1", "name": "Sulfonamide"},
    {"smiles": "CCC(CN)C(=O)O", "name": "Amino acid derivative"},
    {"smiles": "O=C(NC1CC1)C(=O)c1nccn1Cc1ccccc1", "name": "Pyrazine amide"},
]


# ---------------------------------------------------------------------------
# Availability check
# ---------------------------------------------------------------------------

def _reinvent4_available() -> bool:
    return os.path.isfile(REINVENT4_VENV) and os.path.isfile(REINVENT4_PRIOR)


# ---------------------------------------------------------------------------
# PDB → PDBQT conversion
# ---------------------------------------------------------------------------

def _pdb_to_pdbqt(pdb_path: str, out_path: str) -> bool:
    """Convert a protein PDB to PDBQT using obabel."""
    try:
        result = subprocess.run(
            ["obabel", pdb_path, "-O", out_path, "-xr"],
            capture_output=True, text=True, timeout=120,
        )
        return result.returncode == 0 and Path(out_path).exists()
    except Exception as e:
        logger.error("obabel PDB→PDBQT failed: %s", e)
        return False


# ---------------------------------------------------------------------------
# Pocket center estimation from PDB
# ---------------------------------------------------------------------------

def _estimate_pocket_center(pdb_path: str) -> tuple[float, float, float]:
    """Estimate pocket center as centroid of all CA atoms in the PDB."""
    xs, ys, zs = [], [], []
    try:
        with open(pdb_path) as f:
            for line in f:
                if (line.startswith("ATOM") or line.startswith("HETATM")) and " CA " in line:
                    try:
                        xs.append(float(line[30:38]))
                        ys.append(float(line[38:46]))
                        zs.append(float(line[46:54]))
                    except ValueError:
                        pass
    except Exception:
        pass

    if xs:
        return (sum(xs) / len(xs), sum(ys) / len(ys), sum(zs) / len(zs))
    return (0.0, 0.0, 0.0)


# ---------------------------------------------------------------------------
# Mode 1: Quick sampling
# ---------------------------------------------------------------------------

def _run_reinvent4_sampling(n: int = 50) -> list[dict]:
    """Sample directly from the REINVENT prior (fast, no RL)."""
    with tempfile.TemporaryDirectory() as tmpdir:
        output_csv = os.path.join(tmpdir, "generated.csv")
        config_path = os.path.join(tmpdir, "sampling.toml")

        config = f"""run_type = "sampling"
device = "cpu"

[parameters]
model_file = "{REINVENT4_PRIOR}"
output_file = "{output_csv}"
num_smiles = {n}
unique_molecules = true
randomize_smiles = true
"""
        Path(config_path).write_text(config)

        result = subprocess.run(
            [REINVENT4_VENV, config_path],
            capture_output=True,
            text=True,
            cwd=str(_REINVENT4_DIR),
            timeout=120,
        )

        if result.returncode != 0:
            raise RuntimeError(f"REINVENT4 sampling failed: {result.stderr[-500:]}")

        molecules = []
        with open(output_csv) as f:
            reader = csv.DictReader(f)
            for i, row in enumerate(reader):
                smiles = row.get("SMILES", "")
                if smiles and row.get("SMILES_state") == "1":
                    molecules.append({
                        "smiles": smiles,
                        "name": f"REINVENT4-{i+1:03d}",
                        "nll": float(row.get("NLL", 0)),
                        "source": "sampling",
                    })

        if not molecules:
            raise RuntimeError("REINVENT4 sampling produced no valid molecules")

        return molecules


# ---------------------------------------------------------------------------
# Mode 2: RL loop
# ---------------------------------------------------------------------------

def _build_rl_toml(
    workdir: str,
    receptor_pdbqt: str,
    center: tuple[float, float, float],
    pocket_radius: float,
    iterations: int,
    batch_size: int,
) -> str:
    """Build a REINVENT4 staged_learning TOML config and write it to workdir."""
    cx, cy, cz = center

    # Build ExternalProcess args — pass receptor/center/size via CLI so the
    # scorer script is entirely self-contained.
    scorer_args = (
        f"--receptor {receptor_pdbqt} "
        f"--center_x {cx:.3f} --center_y {cy:.3f} --center_z {cz:.3f} "
        f"--size {pocket_radius:.1f} "
        f"--vina {VINA_BINARY} "
        f"--exhaustiveness 4"
    )

    chkpt_path = os.path.join(workdir, "rl_agent.chkpt")
    summary_prefix = os.path.join(workdir, "rl_summary")

    toml = f"""run_type = "staged_learning"
device = "cpu"
json_out_config = "{os.path.join(workdir, 'rl_config.json')}"

[parameters]
prior_file = "{REINVENT4_PRIOR}"
agent_file = "{REINVENT4_PRIOR}"
summary_csv_prefix = "{summary_prefix}"
use_checkpoint = false
purge_memories = false
batch_size = {batch_size}
unique_sequences = true
randomize_smiles = true

[learning_strategy]
type = "dap"
sigma = 128
rate = 0.0001

[diversity_filter]
type = "IdenticalMurckoScaffold"
bucket_size = 25
minscore = 0.1
minsimilarity = 0.4
penalty_multiplier = 0.5

[[stage]]
chkpt_file = "{chkpt_path}"

termination = "simple"
max_score = 0.8
min_steps = 10
max_steps = {iterations}

[stage.scoring]
type = "arithmetic_mean"

[[stage.scoring.component]]
[stage.scoring.component.Qed]
[[stage.scoring.component.Qed.endpoint]]
name = "QED drug-likeness"
weight = 0.5

[[stage.scoring.component]]
[stage.scoring.component.MolecularWeight]
[[stage.scoring.component.MolecularWeight.endpoint]]
name = "Molecular weight 200-500"
weight = 0.2
transform.type = "double_sigmoid"
transform.high = 500.0
transform.low = 200.0
transform.coef_div = 500.0
transform.coef_si = 20.0
transform.coef_se = 20.0

[[stage.scoring.component]]
[stage.scoring.component.custom_alerts]
[[stage.scoring.component.custom_alerts.endpoint]]
name = "PAINS filter"
weight = 0.1
params.smarts = [
    "[*;r{{8-17}}]",
    "[#8][#8]",
    "[#6;+]",
    "[#16][#16]",
    "[#7;!n][S;!$(S(=O)=O)]",
    "C#C",
    "C(=[O,S])[O,S]"
]

[[stage.scoring.component]]
[stage.scoring.component.ExternalProcess]
[[stage.scoring.component.ExternalProcess.endpoint]]
name = "Vina docking score"
weight = 0.2
params.executable = "{REINVENT4_PYTHON}"
params.args = "{SCORER_SCRIPT} {scorer_args}"
params.property = "docking_score"
"""
    config_path = os.path.join(workdir, "rl_staged_learning.toml")
    Path(config_path).write_text(toml)
    return config_path


def _sample_from_checkpoint(chkpt_path: str, n: int, workdir: str) -> list[dict]:
    """Sample molecules from a trained RL checkpoint."""
    output_csv = os.path.join(workdir, "rl_sampled.csv")
    config_path = os.path.join(workdir, "rl_sampling.toml")

    config = f"""run_type = "sampling"
device = "cpu"

[parameters]
model_file = "{chkpt_path}"
output_file = "{output_csv}"
num_smiles = {n}
unique_molecules = true
randomize_smiles = true
"""
    Path(config_path).write_text(config)

    result = subprocess.run(
        [REINVENT4_VENV, config_path],
        capture_output=True,
        text=True,
        cwd=str(_REINVENT4_DIR),
        timeout=120,
    )

    if result.returncode != 0:
        logger.warning("Sampling from checkpoint failed: %s", result.stderr[-300:])
        return []

    molecules = []
    with open(output_csv) as f:
        reader = csv.DictReader(f)
        for i, row in enumerate(reader):
            smiles = row.get("SMILES", "")
            if smiles and row.get("SMILES_state") == "1":
                molecules.append({
                    "smiles": smiles,
                    "name": f"RL-{i+1:03d}",
                    "nll": float(row.get("NLL", 0)),
                    "source": "rl",
                })
    return molecules


def _parse_rl_summary(workdir: str) -> list[dict]:
    """Parse the RL summary CSV to extract best-scoring molecules."""
    molecules = []
    summary_pattern = os.path.join(workdir, "rl_summary*.csv")
    import glob
    files = sorted(glob.glob(summary_pattern))
    if not files:
        return molecules

    seen = set()
    for fpath in files:
        try:
            with open(fpath) as f:
                reader = csv.DictReader(f)
                for row in reader:
                    smiles = row.get("SMILES", "")
                    if smiles and smiles not in seen:
                        seen.add(smiles)
                        score = float(row.get("total_score", 0))
                        if score > 0.3:  # only keep reasonably good molecules
                            molecules.append({
                                "smiles": smiles,
                                "name": f"RL-{len(molecules)+1:03d}",
                                "score": score,
                                "source": "rl",
                            })
        except Exception as e:
            logger.warning("Failed to parse RL summary %s: %s", fpath, e)

    # Sort by score descending
    molecules.sort(key=lambda m: m.get("score", 0), reverse=True)
    return molecules


def _run_reinvent4_rl(
    receptor_pdbqt: str,
    center: tuple[float, float, float],
    pocket_radius: float,
    n: int,
    iterations: int,
    batch_size: int,
) -> list[dict]:
    """Run REINVENT4 staged_learning RL loop and return top candidates."""
    with tempfile.TemporaryDirectory() as workdir:
        config_path = _build_rl_toml(
            workdir=workdir,
            receptor_pdbqt=receptor_pdbqt,
            center=center,
            pocket_radius=pocket_radius,
            iterations=iterations,
            batch_size=batch_size,
        )

        logger.info("Starting REINVENT4 RL loop (%d iterations, batch %d)...", iterations, batch_size)

        result = subprocess.run(
            [REINVENT4_VENV, config_path],
            capture_output=True,
            text=True,
            cwd=str(_REINVENT4_DIR),
            timeout=3600,  # 1 hour max
        )

        if result.returncode != 0:
            raise RuntimeError(
                f"REINVENT4 RL loop failed (exit {result.returncode}):\n"
                f"STDOUT: {result.stdout[-500:]}\n"
                f"STDERR: {result.stderr[-500:]}"
            )

        logger.info("RL loop finished. Parsing results...")

        # Strategy 1: Sample from trained checkpoint
        chkpt_path = os.path.join(workdir, "rl_agent.chkpt")
        molecules = []

        if Path(chkpt_path).exists():
            molecules = _sample_from_checkpoint(chkpt_path, n=n * 2, workdir=workdir)

        # Strategy 2: Parse summary CSV for best molecules seen during training
        if len(molecules) < n:
            summary_mols = _parse_rl_summary(workdir)
            seen_smiles = {m["smiles"] for m in molecules}
            for mol in summary_mols:
                if mol["smiles"] not in seen_smiles:
                    molecules.append(mol)
                    seen_smiles.add(mol["smiles"])

        if not molecules:
            raise RuntimeError("RL loop produced no valid molecules")

        return molecules[:n]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def generate_molecules(
    protein_data: dict,
    variant_data: dict,
    use_mocks: bool = True,
    n: int = 50,
    mode: str = "sampling",   # "sampling" or "rl"
    rl_iterations: int = 50,
    pocket_center: Optional[tuple[float, float, float]] = None,
    pocket_radius: float = 15.0,
) -> list[dict]:
    """Generate drug-like molecules using REINVENT4.

    Args:
        protein_data:   Dict with at least {"pdb_path": "/path/to/P04637.pdb"}.
        variant_data:   Dict with at least {"variant": "p.Arg175His"}.
        use_mocks:      If True, return FALLBACK_MOLECULES immediately.
        n:              Number of molecules to return.
        mode:           "sampling" (fast) or "rl" (full RL loop with docking).
        rl_iterations:  Number of RL training steps (mode="rl" only).
        pocket_center:  (x, y, z) Å centre of the docking box. Auto-estimated
                        from PDB centroid if None.
        pocket_radius:  Half-edge of the cubic docking box in Å (default 15 Å).

    Returns:
        List of dicts with at minimum {"smiles": ..., "name": ...}.
    """
    if use_mocks:
        return FALLBACK_MOLECULES[:min(n, len(FALLBACK_MOLECULES))]

    if not _reinvent4_available():
        logger.warning("REINVENT4 not available — returning fallback molecules")
        return FALLBACK_MOLECULES[:min(n, len(FALLBACK_MOLECULES))]

    # -----------------------------------------------------------------------
    # Mode 1: Quick sampling (no RL)
    # -----------------------------------------------------------------------
    if mode == "sampling":
        try:
            return _run_reinvent4_sampling(n)
        except Exception as e:
            logger.error("REINVENT4 sampling failed: %s", e)
            return FALLBACK_MOLECULES[:min(n, len(FALLBACK_MOLECULES))]

    # -----------------------------------------------------------------------
    # Mode 2: RL loop with Vina docking
    # -----------------------------------------------------------------------
    if mode == "rl":
        pdb_path: str = protein_data.get("pdb_path", "")

        # Ensure we have a PDBQT for the receptor
        receptor_pdbqt: Optional[str] = None
        _tmpdir_holder = None  # keep alive for the duration of the call

        try:
            import tempfile as _tempfile
            _tmpdir_holder = _tempfile.mkdtemp(prefix="reinvent_receptor_")
            receptor_pdbqt = os.path.join(_tmpdir_holder, "receptor.pdbqt")

            # Try converting from PDB
            if pdb_path and Path(pdb_path).exists():
                if not _pdb_to_pdbqt(pdb_path, receptor_pdbqt):
                    logger.warning("PDB→PDBQT conversion failed; RL will run without docking")
                    receptor_pdbqt = None
            else:
                logger.warning("No valid pdb_path in protein_data; RL will run without docking")
                receptor_pdbqt = None

            # Estimate pocket center if not provided
            center = pocket_center
            if center is None and pdb_path and Path(pdb_path).exists():
                center = _estimate_pocket_center(pdb_path)
                logger.info("Auto-estimated pocket center: %.2f %.2f %.2f", *center)
            if center is None:
                center = (0.0, 0.0, 0.0)

            # If no receptor PDBQT available, fall back to sampling mode
            if receptor_pdbqt is None:
                logger.warning("No receptor PDBQT — falling back to pure sampling for RL run")
                return _run_reinvent4_sampling(n)

            return _run_reinvent4_rl(
                receptor_pdbqt=receptor_pdbqt,
                center=center,
                pocket_radius=pocket_radius,
                n=n,
                iterations=rl_iterations,
                batch_size=32,
            )

        except Exception as e:
            logger.error("REINVENT4 RL failed: %s", e, exc_info=True)
            # Graceful degradation: try plain sampling first
            try:
                logger.info("Falling back to plain sampling after RL failure")
                return _run_reinvent4_sampling(n)
            except Exception:
                return FALLBACK_MOLECULES[:min(n, len(FALLBACK_MOLECULES))]
        finally:
            # Clean up temp receptor dir
            if _tmpdir_holder and Path(_tmpdir_holder).exists():
                import shutil
                shutil.rmtree(_tmpdir_holder, ignore_errors=True)

    raise ValueError(f"Unknown mode: {mode!r} — use 'sampling' or 'rl'")
