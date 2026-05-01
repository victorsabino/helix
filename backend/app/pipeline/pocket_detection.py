"""
Pocket detection using fpocket.

Detects druggable binding pockets in a protein structure, ranked by proximity
to a mutation site. Falls back to geometric center if fpocket is not installed.

Supports fpocket 4.x output layout:
  <stem>_out/
    <stem>_info.txt          — pocket scores
    pockets/pocket<N>_atm.pdb — per-pocket atoms (used to compute center)
"""

import asyncio
import math
import os
import re
import shutil
import subprocess
import tempfile
from typing import Optional


# ---------------------------------------------------------------------------
# Variant parsing
# ---------------------------------------------------------------------------

def parse_variant_residue(variant: str) -> Optional[int]:
    """
    Extract residue number from HGVS protein variant notation.

    Examples:
        "p.Gly874Glu" -> 874
        "p.Arg175His" -> 175
        "p.R175H"     -> 175
        "G874E"       -> 874
    """
    match = re.search(r'[A-Za-z]+(\d+)[A-Za-z]+', variant)
    if match:
        return int(match.group(1))
    match = re.search(r'(\d+)', variant)
    if match:
        return int(match.group(1))
    return None


# ---------------------------------------------------------------------------
# PDB parsing helpers
# ---------------------------------------------------------------------------

def get_ca_coords(pdb_path: str, residue_number: int) -> Optional[tuple[float, float, float]]:
    """Return the CA atom coordinates for a given residue number."""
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


def get_all_ca_coords(pdb_path: str) -> list[tuple[float, float, float]]:
    """Return all CA atom coordinates in the structure."""
    coords = []
    with open(pdb_path) as f:
        for line in f:
            if line.startswith("ATOM"):
                atom_name = line[12:16].strip()
                if atom_name == "CA":
                    x = float(line[30:38])
                    y = float(line[38:46])
                    z = float(line[46:54])
                    coords.append((x, y, z))
    return coords


def geometric_center(coords: list[tuple[float, float, float]]) -> tuple[float, float, float]:
    n = len(coords)
    if n == 0:
        return (0.0, 0.0, 0.0)
    cx = sum(c[0] for c in coords) / n
    cy = sum(c[1] for c in coords) / n
    cz = sum(c[2] for c in coords) / n
    return (cx, cy, cz)


def distance(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return math.sqrt(sum((ai - bi) ** 2 for ai, bi in zip(a, b)))


# ---------------------------------------------------------------------------
# fpocket output parsing (fpocket 4.x)
# ---------------------------------------------------------------------------

def _center_from_pocket_atm_pdb(pdb_path: str) -> Optional[tuple[float, float, float]]:
    """Compute geometric center of all atoms in a pocket*_atm.pdb file."""
    coords = []
    try:
        with open(pdb_path) as f:
            for line in f:
                if line.startswith(("ATOM", "HETATM")):
                    try:
                        x = float(line[30:38])
                        y = float(line[38:46])
                        z = float(line[46:54])
                        coords.append((x, y, z))
                    except ValueError:
                        pass
    except OSError:
        return None
    if not coords:
        return None
    return geometric_center(coords)


def parse_fpocket_info(info_path: str) -> list[dict]:
    """
    Parse fpocket 4.x *_info.txt file.

    Returns a list of pocket dicts with keys:
        pocket_id, score, druggability, n_alpha_spheres, volume
    (center is populated separately from pocket*_atm.pdb files)
    """
    pockets = []
    current: dict = {}

    with open(info_path) as f:
        for line in f:
            line = line.strip()

            m = re.match(r'^Pocket\s+(\d+)\s*:', line)
            if m:
                if current:
                    pockets.append(current)
                current = {"pocket_id": int(m.group(1))}
                continue

            if not current:
                continue

            # "Score :    0.131"
            m = re.match(r'Score\s*:\s*([0-9.eE+\-]+)', line)
            if m:
                current["score"] = float(m.group(1))
                continue

            # "Druggability Score :   0.018"
            m = re.match(r'Druggability Score\s*:\s*([0-9.eE+\-]+)', line)
            if m:
                current["druggability"] = float(m.group(1))
                continue

            # "Number of Alpha Spheres :    44"
            m = re.match(r'Number of Alpha Spheres\s*:\s*(\d+)', line)
            if m:
                current["n_alpha_spheres"] = int(m.group(1))
                continue

            # "Volume :   454.601"
            m = re.match(r'Volume\s*:\s*([0-9.eE+\-]+)', line)
            if m:
                current["volume"] = float(m.group(1))
                continue

            # Legacy fpocket 3.x: "Pocket center:  x  y  z"
            m = re.match(
                r'Pocket center\s*:\s*([0-9.eE+\-]+)\s+([0-9.eE+\-]+)\s+([0-9.eE+\-]+)',
                line,
            )
            if m:
                current["center"] = (float(m.group(1)), float(m.group(2)), float(m.group(3)))
                continue

    if current:
        pockets.append(current)

    return pockets


def enrich_pockets_with_centers(pockets: list[dict], pockets_dir: str) -> None:
    """
    For each pocket, compute center from pocket<N>_atm.pdb if not already set.
    Modifies pockets in-place.
    """
    if not os.path.isdir(pockets_dir):
        return

    atm_files: dict[int, str] = {}
    for fname in os.listdir(pockets_dir):
        m = re.match(r'pocket(\d+)_atm\.pdb', fname)
        if m:
            atm_files[int(m.group(1))] = os.path.join(pockets_dir, fname)

    for p in pockets:
        if "center" not in p:
            pid = p.get("pocket_id")
            if pid in atm_files:
                center = _center_from_pocket_atm_pdb(atm_files[pid])
                if center:
                    p["center"] = center


def estimate_radius(pocket: dict) -> float:
    """Estimate pocket radius from volume (assume spherical)."""
    volume = pocket.get("volume", 500.0)
    r = (3.0 * volume / (4.0 * math.pi)) ** (1.0 / 3.0)
    return round(r, 2)


# ---------------------------------------------------------------------------
# fpocket runner
# ---------------------------------------------------------------------------

def run_fpocket(pdb_path: str, work_dir: str) -> Optional[str]:
    """
    Run fpocket on pdb_path inside work_dir.

    Returns the path to the *_info.txt file, or None on failure.
    """
    fpocket_bin = (
        shutil.which("fpocket")
        or os.path.expanduser("~/.local/bin/fpocket")
        or "/tmp/fpocket/bin/fpocket"
    )
    if not os.path.isfile(fpocket_bin):
        return None

    pdb_name = os.path.basename(pdb_path)
    local_pdb = os.path.join(work_dir, pdb_name)
    shutil.copy2(pdb_path, local_pdb)

    stem = os.path.splitext(pdb_name)[0]
    out_dir = os.path.join(work_dir, f"{stem}_out")

    try:
        result = subprocess.run(
            [fpocket_bin, "-f", local_pdb],
            cwd=work_dir,
            capture_output=True,
            text=True,
            timeout=120,
        )
    except (subprocess.TimeoutExpired, FileNotFoundError, PermissionError):
        return None

    if result.returncode != 0:
        return None

    info_path = os.path.join(out_dir, f"{stem}_info.txt")
    if not os.path.exists(info_path):
        return None

    return info_path


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def detect_binding_pocket(
    pdb_path: str,
    variant: str,
) -> dict:
    """
    Detect the best binding pocket near a mutation site.

    Args:
        pdb_path: Absolute path to a PDB file.
        variant:  HGVS protein variant string, e.g. "p.Gly874Glu".

    Returns:
        {
            center: (x, y, z),
            radius: float,
            pocket_id: int,
            druggability: float,
            distance_to_mutation: float,
            method: "fpocket" | "geometric_fallback",
        }
    """
    residue_number = parse_variant_residue(variant)
    mutation_coords: Optional[tuple[float, float, float]] = None
    if residue_number is not None:
        mutation_coords = get_ca_coords(pdb_path, residue_number)

    loop = asyncio.get_event_loop()
    with tempfile.TemporaryDirectory(prefix="fpocket_") as work_dir:
        info_path = await loop.run_in_executor(None, run_fpocket, pdb_path, work_dir)

        if info_path is not None:
            pockets = parse_fpocket_info(info_path)
            pockets_dir = os.path.join(os.path.dirname(info_path), "pockets")
            enrich_pockets_with_centers(pockets, pockets_dir)
        else:
            pockets = []

    if pockets:
        # Keep only pockets that have a center
        pockets = [p for p in pockets if "center" in p]

    if pockets:
        return _select_best_pocket(pockets, mutation_coords)

    # Fallback: geometric center of full protein
    ca_coords = get_all_ca_coords(pdb_path)
    center = geometric_center(ca_coords)
    dist = distance(center, mutation_coords) if mutation_coords else -1.0

    return {
        "center": center,
        "radius": 15.0,
        "pocket_id": -1,
        "druggability": 0.0,
        "distance_to_mutation": round(dist, 2),
        "method": "geometric_fallback",
    }


def _select_best_pocket(
    pockets: list[dict],
    mutation_coords: Optional[tuple[float, float, float]],
) -> dict:
    """
    Choose the best pocket by proximity to mutation (prefer druggability >= 0.1).
    """
    for p in pockets:
        p["_dist"] = distance(p["center"], mutation_coords) if mutation_coords else 0.0

    druggable = [p for p in pockets if p.get("druggability", 0.0) >= 0.1]
    candidates = druggable if druggable else pockets

    best = min(candidates, key=lambda p: p["_dist"])

    return {
        "center": best["center"],
        "radius": estimate_radius(best),
        "pocket_id": best.get("pocket_id", -1),
        "druggability": best.get("druggability", 0.0),
        "distance_to_mutation": round(best["_dist"], 2),
        "method": "fpocket",
    }
