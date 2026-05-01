#!/usr/bin/env python3
"""REINVENT4 ExternalProcess scoring component for Vina docking.

Reads SMILES from stdin (one per line), docks each against a target protein
using AutoDock Vina, and outputs scores as JSON to stdout.

Expected by REINVENT4's ExternalProcess scoring component:
  {"version": 1, "payload": {"docking_score": [score1, score2, ...]}}

Scores are normalized to [0, 1] using a reverse sigmoid transform so that
better (more negative) docking energies yield higher scores. The transform
is applied here so REINVENT4 can use it directly as a reward.

Usage (called by REINVENT4):
  echo "CCO\nCC(=O)O" | python reinvent_scorer.py \
      --receptor /path/to/protein.pdbqt \
      --center_x X --center_y Y --center_z Z \
      --size 30

Environment variables (alternative to CLI args):
  VINA_RECEPTOR   - path to receptor PDBQT
  VINA_CENTER_X/Y/Z
  VINA_SIZE       - box size in angstroms (cube, default 30)
  VINA_BINARY     - path to vina binary (default: looks on PATH)
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional

logging.basicConfig(level=logging.WARNING, stream=sys.stderr)
logger = logging.getLogger("reinvent_scorer")

# ---------------------------------------------------------------------------
# Defaults / paths
# ---------------------------------------------------------------------------
_BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
VINA_BINARY_DEFAULT = str(_BACKEND_DIR / "bin" / "vina")


# ---------------------------------------------------------------------------
# Chemistry helpers
# ---------------------------------------------------------------------------

def smiles_to_pdbqt(smiles: str, out_path: str) -> bool:
    """Convert a SMILES string to a PDBQT file using RDKit + Meeko.

    Falls back to obabel if Meeko is not available.
    Returns True on success, False on failure.
    """
    try:
        from rdkit import Chem
        from rdkit.Chem import AllChem
    except ImportError:
        logger.error("RDKit not available")
        return False

    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return False

    mol = Chem.AddHs(mol)
    result = AllChem.EmbedMolecule(mol, AllChem.ETKDGv3())
    if result != 0:
        # Try random coords as fallback
        result = AllChem.EmbedMolecule(mol, randomSeed=42)
        if result != 0:
            return False

    AllChem.MMFFOptimizeMolecule(mol, maxIters=500)

    # Try Meeko first (better PDBQT output)
    try:
        from meeko import MoleculePreparation
        preparator = MoleculePreparation()
        preparator.prepare(mol)
        preparator.write_pdbqt_file(out_path)
        return True
    except Exception:
        pass

    # Fallback: write SDF then use obabel
    sdf_path = out_path.replace(".pdbqt", ".sdf")
    writer = Chem.SDWriter(sdf_path)
    writer.write(mol)
    writer.close()
    try:
        result = subprocess.run(
            ["obabel", sdf_path, "-O", out_path, "--gen3d"],
            capture_output=True, timeout=30
        )
        return result.returncode == 0 and Path(out_path).exists()
    except Exception as e:
        logger.error("obabel failed: %s", e)
        return False


def reverse_sigmoid(x: float, low: float = -12.0, high: float = -6.0, k: float = 0.3) -> float:
    """Normalize a docking score (negative kcal/mol) to [0, 1].

    Better docking (more negative) → higher score.
    low=-12 maps to ~0.95, high=-6 maps to ~0.05.
    """
    mid = (low + high) / 2.0
    try:
        return 1.0 / (1.0 + math.exp(k * (x - mid)))
    except OverflowError:
        return 0.0 if x > mid else 1.0


# ---------------------------------------------------------------------------
# Docking
# ---------------------------------------------------------------------------

def dock_smiles(
    smiles: str,
    receptor_pdbqt: str,
    center: tuple[float, float, float],
    size: float,
    vina_binary: str,
    exhaustiveness: int = 8,
) -> Optional[float]:
    """Dock a single SMILES against the receptor. Returns kcal/mol or None."""
    with tempfile.TemporaryDirectory() as tmpdir:
        ligand_pdbqt = os.path.join(tmpdir, "ligand.pdbqt")
        out_pdbqt = os.path.join(tmpdir, "out.pdbqt")

        if not smiles_to_pdbqt(smiles, ligand_pdbqt):
            return None

        cx, cy, cz = center
        cmd = [
            vina_binary,
            "--receptor", receptor_pdbqt,
            "--ligand", ligand_pdbqt,
            "--out", out_pdbqt,
            "--center_x", str(cx),
            "--center_y", str(cy),
            "--center_z", str(cz),
            "--size_x", str(size),
            "--size_y", str(size),
            "--size_z", str(size),
            "--exhaustiveness", str(exhaustiveness),
            "--num_modes", "1",
            "--cpu", "1",
        ]

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=120,
            )
        except subprocess.TimeoutExpired:
            logger.warning("Vina timed out for SMILES: %s", smiles[:40])
            return None

        if result.returncode != 0:
            logger.warning("Vina failed: %s", result.stderr[-200:])
            return None

        # Parse best score from output
        for line in result.stdout.splitlines():
            line = line.strip()
            if line.startswith("1 "):
                parts = line.split()
                if len(parts) >= 2:
                    try:
                        return float(parts[1])
                    except ValueError:
                        pass

        # Try reading output PDBQT for REMARK VINA RESULT
        if Path(out_pdbqt).exists():
            with open(out_pdbqt) as f:
                for line in f:
                    if "VINA RESULT" in line:
                        parts = line.split()
                        if len(parts) >= 4:
                            try:
                                return float(parts[3])
                            except ValueError:
                                pass
        return None


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="REINVENT4 Vina docking scorer")
    p.add_argument("--receptor", default=os.environ.get("VINA_RECEPTOR", ""))
    p.add_argument("--center_x", type=float, default=float(os.environ.get("VINA_CENTER_X", 0)))
    p.add_argument("--center_y", type=float, default=float(os.environ.get("VINA_CENTER_Y", 0)))
    p.add_argument("--center_z", type=float, default=float(os.environ.get("VINA_CENTER_Z", 0)))
    p.add_argument("--size", type=float, default=float(os.environ.get("VINA_SIZE", 30)))
    p.add_argument("--vina", default=os.environ.get("VINA_BINARY", VINA_BINARY_DEFAULT))
    p.add_argument("--exhaustiveness", type=int, default=4)
    p.add_argument("--fallback_score", type=float, default=-5.0,
                   help="Score (kcal/mol) to return when docking fails")
    return p.parse_args()


def main() -> None:
    args = parse_args()

    smilies = [line.strip() for line in sys.stdin if line.strip()]
    if not smilies:
        print(json.dumps({"version": 1, "payload": {"docking_score": []}}))
        return

    if not args.receptor or not Path(args.receptor).exists():
        logger.error("Receptor PDBQT not found: %s", args.receptor)
        # Return fallback scores so RL loop doesn't crash
        fallback = reverse_sigmoid(args.fallback_score)
        scores = [fallback] * len(smilies)
        print(json.dumps({"version": 1, "payload": {"docking_score": scores}}))
        return

    center = (args.center_x, args.center_y, args.center_z)

    # Parallel docking using multiprocessing — Vina is CPU-bound so
    # parallelism gives near-linear speedup. Default to half the cores
    # to leave headroom for the RL training process.
    n_workers = max(1, min(os.cpu_count() or 1, 8) // 2)

    def _dock_one(smiles: str) -> tuple[float, float]:
        kcal = dock_smiles(
            smiles,
            receptor_pdbqt=args.receptor,
            center=center,
            size=args.size,
            vina_binary=args.vina,
            exhaustiveness=args.exhaustiveness,
        )
        if kcal is None:
            kcal = args.fallback_score
        return kcal, reverse_sigmoid(kcal)

    if n_workers > 1 and len(smilies) > 1:
        from concurrent.futures import ThreadPoolExecutor, as_completed
        results_map: dict[int, tuple[float, float]] = {}
        with ThreadPoolExecutor(max_workers=n_workers) as pool:
            futures = {pool.submit(_dock_one, smi): i for i, smi in enumerate(smilies)}
            for fut in as_completed(futures):
                idx = futures[fut]
                try:
                    results_map[idx] = fut.result()
                except Exception:
                    results_map[idx] = (args.fallback_score, reverse_sigmoid(args.fallback_score))
        ordered = [results_map[i] for i in range(len(smilies))]
        raw_scores = [r[0] for r in ordered]
        scores = [r[1] for r in ordered]
    else:
        scores = []
        raw_scores = []
        for smiles in smilies:
            kcal, score = _dock_one(smiles)
            raw_scores.append(kcal)
            scores.append(score)

    output = {
        "version": 1,
        "payload": {
            "docking_score": scores,
            "docking_kcal": raw_scores,  # stored as metadata by REINVENT4
        }
    }
    print(json.dumps(output))


if __name__ == "__main__":
    main()
