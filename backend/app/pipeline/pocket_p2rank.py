"""
Pocket detection using P2Rank (ML-based, more accurate than fpocket).

P2Rank paper: https://jcheminf.biomedcentral.com/articles/10.1186/s13321-018-0285-8
"""

import asyncio
import csv
import math
import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Optional


_REPO_ROOT = Path(__file__).resolve().parents[3]
# Override with: export P2RANK_BIN=/path/to/prank
P2RANK_BIN = os.environ.get(
    "P2RANK_BIN",
    str(_REPO_ROOT / "tools" / "p2rank_2.5.1" / "prank"),
)


# ---------------------------------------------------------------------------
# Variant parsing (mirrors pocket_detection.py)
# ---------------------------------------------------------------------------

def parse_variant_residue(variant: str) -> Optional[int]:
    """Extract residue number from HGVS protein variant notation."""
    match = re.search(r'[A-Za-z]+(\d+)[A-Za-z]+', variant)
    if match:
        return int(match.group(1))
    match = re.search(r'(\d+)', variant)
    if match:
        return int(match.group(1))
    return None


def _get_ca_coords(pdb_path: str, residue_number: int) -> Optional[tuple[float, float, float]]:
    """Return (x, y, z) of CA atom for a given residue number."""
    with open(pdb_path) as f:
        for line in f:
            if line.startswith(("ATOM", "HETATM")):
                atom_name = line[12:16].strip()
                res_seq = line[22:26].strip()
                if atom_name == "CA" and res_seq == str(residue_number):
                    x = float(line[30:38])
                    y = float(line[38:46])
                    z = float(line[46:54])
                    return (x, y, z)
    return None


def _distance(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return math.sqrt(sum((ai - bi) ** 2 for ai, bi in zip(a, b)))


# ---------------------------------------------------------------------------
# P2Rank runner
# ---------------------------------------------------------------------------

async def detect_pockets_p2rank(
    pdb_path: str,
    variant: str | None = None,
) -> list[dict]:
    """Detect pockets using P2Rank. Returns sorted list of pockets.

    Each pocket dict:
        rank, score, probability, center: (x,y,z),
        residue_ids: list[str], distance_to_mutation: float|None
    """
    pdb_path = os.path.abspath(pdb_path)

    with tempfile.TemporaryDirectory() as outdir:
        cmd = [P2RANK_BIN, "predict", "-f", pdb_path, "-o", outdir]
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()

        if proc.returncode != 0:
            raise RuntimeError(
                f"P2Rank failed (exit {proc.returncode}):\n"
                f"STDOUT: {stdout.decode()}\nSTDERR: {stderr.decode()}"
            )

        # P2Rank writes: <outdir>/<stem>.pdb_predictions.csv
        stem = os.path.basename(pdb_path)
        predictions_csv = os.path.join(outdir, f"{stem}_predictions.csv")

        if not os.path.exists(predictions_csv):
            # Search for any predictions CSV
            for root, dirs, files in os.walk(outdir):
                for fname in files:
                    if fname.endswith("_predictions.csv"):
                        predictions_csv = os.path.join(root, fname)
                        break

        pockets = _parse_predictions_csv(predictions_csv)

    # Compute distances to mutation residue
    mutation_residue = parse_variant_residue(variant) if variant else None
    mutation_ca = None
    if mutation_residue is not None:
        mutation_ca = _get_ca_coords(pdb_path, mutation_residue)

    for pocket in pockets:
        if mutation_ca is not None:
            pocket["distance_to_mutation"] = _distance(pocket["center"], mutation_ca)
        else:
            pocket["distance_to_mutation"] = None

    # Sort: pockets containing mutation residue first, then by score descending
    def sort_key(p: dict):
        contains_mutation = 0
        if mutation_residue is not None:
            for rid in p["residue_ids"]:
                # residue_ids look like "A_220_CYS" or "220" etc.
                nums = re.findall(r'\d+', rid)
                if nums and int(nums[0]) == mutation_residue:
                    contains_mutation = 1
                    break
        return (-contains_mutation, -p["score"])

    pockets.sort(key=sort_key)
    return pockets


def _parse_predictions_csv(csv_path: str) -> list[dict]:
    """Parse P2Rank predictions CSV into pocket dicts."""
    pockets = []
    with open(csv_path, newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            # Strip whitespace from keys/values
            row = {k.strip(): v.strip() for k, v in row.items()}

            residue_ids_raw = row.get("residue_ids", "")
            residue_ids = [r.strip() for r in residue_ids_raw.split() if r.strip()]

            pocket = {
                "rank": int(row.get("rank", 0)),
                "score": float(row.get("score", 0)),
                "probability": float(row.get("probability", 0)),
                "center": (
                    float(row.get("center_x", 0)),
                    float(row.get("center_y", 0)),
                    float(row.get("center_z", 0)),
                ),
                "residue_ids": residue_ids,
                "sas_points": int(row.get("sas_points", 0)),
                "surf_atoms": int(row.get("surf_atoms", 0)),
            }
            pockets.append(pocket)
    return pockets


# ---------------------------------------------------------------------------
# Pocket selection
# ---------------------------------------------------------------------------

def select_best_pocket(
    pockets: list[dict],
    variant: str | None = None,
) -> dict | None:
    """Select the best pocket for docking.

    Strategy:
    1. If any pocket contains the mutation residue → use that
    2. Otherwise, pocket closest to mutation with probability > 0.01
    3. Otherwise, highest-scoring pocket
    """
    if not pockets:
        return None

    mutation_residue = parse_variant_residue(variant) if variant else None

    if mutation_residue is not None:
        # Strategy 1: pocket containing the mutation residue
        for pocket in pockets:
            for rid in pocket["residue_ids"]:
                nums = re.findall(r'\d+', rid)
                if nums and int(nums[0]) == mutation_residue:
                    return pocket

        # Strategy 2: closest to mutation with probability threshold
        candidates = [p for p in pockets if p["probability"] > 0.01 and p["distance_to_mutation"] is not None]
        if candidates:
            return min(candidates, key=lambda p: p["distance_to_mutation"])

    # Strategy 3: highest score
    return max(pockets, key=lambda p: p["score"])
