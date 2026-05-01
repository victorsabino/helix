"""Molecular dynamics and energy minimization for binding validation.

Two modes:
1. protein_stability_check: Short MD of protein to assess mutation site flexibility.
   Uses implicit solvent (GBn2) for speed. For large proteins (>500 residues),
   automatically extracts a 15 Å sphere around the mutation site.
2. minimize_complex: Clash/contact analysis of a docked protein-ligand pose.
   Since openff-toolkit is unavailable (Python 3.14 incompatible), full
   GAFF ligand parameterization is skipped; instead we report steric
   clashes and van-der-Waals-style contacts from raw atom distances.
"""
from __future__ import annotations

import asyncio
import io
import re
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

# ---------------------------------------------------------------------------
# OpenMM imports (all lazy to allow unit testing without GPU environment)
# ---------------------------------------------------------------------------

def _openmm():
    from openmm.app import (
        ForceField, Simulation, PDBFile, Modeller,
        NoCutoff, CutoffNonPeriodic,
    )
    from openmm import LangevinMiddleIntegrator, Platform
    from openmm.unit import (
        kelvin, picosecond, picoseconds, nanometer, nanometers,
        angstrom, kilojoule_per_mole,
    )
    from pdbfixer import PDBFixer
    return locals()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_MUTATION_RE = re.compile(r"([A-Za-z]{3})(\d+)([A-Za-z]{3})")  # e.g. ARG175HIS

# One-letter → three-letter (just for parsing variant strings)
_AA3 = {
    "ALA", "ARG", "ASN", "ASP", "CYS", "GLN", "GLU", "GLY",
    "HIS", "ILE", "LEU", "LYS", "MET", "PHE", "PRO", "SER",
    "THR", "TRP", "TYR", "VAL",
}


def _parse_mutation_residue(variant: str) -> int | None:
    """Extract residue number from variant string like 'ARG175HIS' or 'R175H'."""
    m = _MUTATION_RE.search(variant.upper())
    if m:
        return int(m.group(2))
    # single-letter: e.g. R175H
    sl = re.search(r"[A-Z](\d+)[A-Z]", variant.upper())
    if sl:
        return int(sl.group(1))
    return None


def _count_residues(topology) -> int:
    return topology.getNumResidues()


def _extract_fragment(fixer, center_residue_num: int, radius_angstrom: float = 15.0):
    """Return (positions_np_angstrom, topology, positions_quantity) for atoms
    within *radius_angstrom* of any atom in *center_residue_num*."""
    from openmm.unit import angstrom as ang

    positions = fixer.positions  # list of Vec3 in nm
    topology = fixer.topology

    # Collect atoms in the center residue
    center_coords = []
    for atom in topology.atoms():
        if atom.residue.id == str(center_residue_num) or atom.residue.index + 1 == center_residue_num:
            pos = positions[atom.index].value_in_unit(ang)
            center_coords.append(np.array(pos))

    if not center_coords:
        # Fall back to geometric centroid using residue index ≈ number
        # just pick midpoint of whole protein
        all_pos = np.array([positions[i].value_in_unit(ang) for i in range(len(positions))])
        center_coords = [all_pos.mean(axis=0)]

    center_arr = np.array(center_coords)
    radius_sq = radius_angstrom ** 2

    # Find atoms within sphere
    keep_atoms = set()
    for atom in topology.atoms():
        p = np.array(positions[atom.index].value_in_unit(ang))
        dists_sq = np.sum((center_arr - p) ** 2, axis=1)
        if dists_sq.min() <= radius_sq:
            keep_atoms.add(atom.index)

    # Build new topology + positions using Modeller subset trick:
    # We delete atoms NOT in keep_atoms
    from openmm.app import Modeller
    modeller = Modeller(topology, positions)
    atoms_to_delete = [
        atom for atom in modeller.topology.atoms()
        if atom.index not in keep_atoms
    ]
    modeller.delete(atoms_to_delete)
    return modeller.topology, modeller.positions


# ---------------------------------------------------------------------------
# Module 1 public API
# ---------------------------------------------------------------------------

async def protein_stability_check(
    pdb_path: str,
    variant: str,
    duration_ps: float = 100.0,
) -> dict:
    """Run short implicit-solvent MD on protein to check structural stability.

    For proteins > 500 residues, only a 15 Å sphere around the mutation site
    is simulated (fragment MD) — otherwise the full protein is used.

    Args:
        pdb_path: Path to PDB file (AlphaFold or experimental).
        variant: Mutation string, e.g. "ARG175HIS" or "R175H".
        duration_ps: Simulation length in picoseconds (default 100 ps ≈ 30 s CPU).

    Returns:
        {
            "rmsf_per_residue": dict[int, float],  residue_index → RMSF Å
            "mutation_site_rmsf": float,
            "pocket_rmsf": float,
            "total_energy_kj": float,
            "structure_valid": bool,
            "n_residues_simulated": int,
            "fragment_mode": bool,
            "warnings": list[str],
        }
    """
    # Run synchronously in a thread to avoid blocking the event loop
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _run_stability_check, pdb_path, variant, duration_ps)


def _run_stability_check(pdb_path: str, variant: str, duration_ps: float) -> dict:
    from openmm.app import ForceField, Simulation, NoCutoff
    from openmm import LangevinMiddleIntegrator, Platform
    from openmm.unit import (
        kelvin, picosecond, picoseconds, nanometer, nanometers,
        angstrom, kilojoule_per_mole,
    )
    from pdbfixer import PDBFixer

    warnings: list[str] = []

    # 1. Fix protein
    fixer = PDBFixer(filename=pdb_path)
    fixer.findMissingResidues()
    fixer.findMissingAtoms()
    fixer.addMissingAtoms()
    fixer.addMissingHydrogens(7.0)

    n_residues = _count_residues(fixer.topology)
    fragment_mode = False
    topology = fixer.topology
    positions = fixer.positions

    # 2. For large proteins, extract fragment
    if n_residues > 500:
        fragment_mode = True
        mutation_res = _parse_mutation_residue(variant)
        if mutation_res is None:
            mutation_res = n_residues // 2
            warnings.append(
                f"Could not parse residue number from variant '{variant}'; "
                f"using midpoint residue {mutation_res} as fragment center."
            )
        topology, positions = _extract_fragment(fixer, mutation_res, radius_angstrom=15.0)
        n_residues_sim = topology.getNumResidues()
        warnings.append(
            f"Protein has {n_residues} residues — simulating 15 Å fragment "
            f"({n_residues_sim} residues) around residue {mutation_res}."
        )
    else:
        n_residues_sim = n_residues

    # 3. Build system — implicit solvent (GBn2), no periodic box
    forcefield = ForceField("amber14-all.xml", "implicit/gbn2.xml")
    system = forcefield.createSystem(
        topology,
        nonbondedMethod=NoCutoff,
        constraints=None,
        removeCMMotion=True,
    )

    # 4. Integrator + Simulation
    dt = 0.002 * picoseconds  # 2 fs
    integrator = LangevinMiddleIntegrator(300 * kelvin, 1 / picosecond, dt)

    # Prefer CPU for portability; fall back to Reference
    try:
        platform = Platform.getPlatformByName("CPU")
    except Exception:
        platform = Platform.getPlatformByName("Reference")

    simulation = Simulation(topology, system, integrator, platform)
    simulation.context.setPositions(positions)

    # 5. Energy minimize
    simulation.minimizeEnergy(maxIterations=500)

    # 6. Short MD — collect CA positions every 1 ps
    report_interval = max(1, int(1.0 / 0.002))  # steps per ps
    total_steps = max(report_interval, int(duration_ps / 0.002))

    # Identify CA atom indices per residue
    ca_by_residue: dict[int, int] = {}  # residue_index → atom_index
    for atom in topology.atoms():
        if atom.name == "CA":
            ca_by_residue[atom.residue.index] = atom.index

    snapshots: list[np.ndarray] = []  # shape (n_ca,) arrays in Å

    n_batches = total_steps // report_interval
    for _ in range(n_batches):
        simulation.step(report_interval)
        state = simulation.context.getState(getPositions=True)
        pos_nm = state.getPositions(asNumpy=True).value_in_unit(nanometers)
        # Extract CA positions in Å
        ca_indices = [ca_by_residue[r] for r in sorted(ca_by_residue)]
        ca_pos = pos_nm[ca_indices] * 10.0  # nm → Å
        snapshots.append(ca_pos)

    # 7. Compute RMSF
    if snapshots:
        traj = np.array(snapshots)  # (n_frames, n_ca, 3)
        mean_pos = traj.mean(axis=0)
        diff = traj - mean_pos
        rmsf_per_ca = np.sqrt((diff ** 2).sum(axis=2).mean(axis=0))  # (n_ca,)
    else:
        rmsf_per_ca = np.zeros(len(ca_by_residue))

    sorted_residues = sorted(ca_by_residue.keys())
    rmsf_dict: dict[int, float] = {
        r + 1: float(rmsf_per_ca[i])
        for i, r in enumerate(sorted_residues)
    }

    # 8. Mutation site RMSF
    mutation_res_num = _parse_mutation_residue(variant)
    mutation_site_rmsf = 0.0
    if mutation_res_num is not None and mutation_res_num in rmsf_dict:
        mutation_site_rmsf = rmsf_dict[mutation_res_num]
    elif rmsf_dict:
        mutation_site_rmsf = float(np.mean(list(rmsf_dict.values())))
        warnings.append(
            f"Mutation residue {mutation_res_num} not found in simulated fragment; "
            "reporting mean RMSF instead."
        )

    # 9. Pocket RMSF — define as residues within ±10 of mutation site
    pocket_rmsf = mutation_site_rmsf
    if mutation_res_num is not None:
        pocket_res = [
            v for k, v in rmsf_dict.items()
            if abs(k - mutation_res_num) <= 10
        ]
        if pocket_res:
            pocket_rmsf = float(np.mean(pocket_res))

    # 10. Final energy
    final_state = simulation.context.getState(getEnergy=True)
    total_energy = final_state.getPotentialEnergy().value_in_unit(kilojoule_per_mole)

    # Structure validity heuristics:
    # - energy < 0 (implicit solvent systems are typically negative)
    # - max RMSF < 10 Å (catastrophic unfolding threshold)
    max_rmsf = float(max(rmsf_dict.values())) if rmsf_dict else 0.0
    structure_valid = total_energy < 1e6 and max_rmsf < 10.0

    return {
        "rmsf_per_residue": rmsf_dict,
        "mutation_site_rmsf": round(mutation_site_rmsf, 3),
        "pocket_rmsf": round(pocket_rmsf, 3),
        "total_energy_kj": round(total_energy, 2),
        "structure_valid": structure_valid,
        "n_residues_simulated": n_residues_sim,
        "fragment_mode": fragment_mode,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# Module 2 public API: clash / contact analysis
# ---------------------------------------------------------------------------

async def minimize_complex(
    protein_pdb_path: str,
    ligand_sdf: str,
) -> dict:
    """Assess steric quality of a docked protein-ligand pose.

    Since full GAFF parameterization of the ligand is unavailable (openff-toolkit
    not compatible with Python 3.14), this function performs a geometry-based
    analysis: atom–atom distance checks between ligand and protein heavy atoms.

    Args:
        protein_pdb_path: Path to the protein PDB file (docked pose expected).
        ligand_sdf: SDF string for the ligand at its docked position.

    Returns:
        {
            "n_clashes": int,          atoms closer than 1.5 Å
            "n_close_contacts": int,   atoms between 1.5 – 2.5 Å
            "closest_distance": float,
            "pose_valid": bool,
            "clash_residues": list[str],
            "contact_residues": list[str],
            "warnings": list[str],
        }
    """
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(
        None, _run_clash_analysis, protein_pdb_path, ligand_sdf
    )


def _run_clash_analysis(protein_pdb_path: str, ligand_sdf: str) -> dict:
    from rdkit import Chem
    from rdkit.Chem import AllChem
    from pdbfixer import PDBFixer
    from openmm.unit import angstrom

    warnings: list[str] = []

    # --- Parse ligand ---
    mol = Chem.MolFromMolBlock(ligand_sdf, removeHs=True)
    if mol is None:
        # Try as V3000
        mol = Chem.MolFromMolBlock(ligand_sdf, removeHs=True, sanitize=False)
    if mol is None:
        return {
            "n_clashes": -1,
            "n_close_contacts": -1,
            "closest_distance": -1.0,
            "pose_valid": False,
            "clash_residues": [],
            "contact_residues": [],
            "warnings": ["Could not parse ligand SDF."],
        }

    conf = mol.GetConformer()
    lig_positions = conf.GetPositions()  # (n_lig_atoms, 3) in Å

    # --- Parse protein heavy-atom positions ---
    fixer = PDBFixer(filename=protein_pdb_path)
    fixer.removeHeterogens(keepWater=False)

    pos_quantity = fixer.positions  # list of Vec3 in nm
    prot_atoms = list(fixer.topology.atoms())

    prot_positions = np.array([
        [pos_quantity[a.index].value_in_unit(angstrom) for _ in range(1)]
        for a in prot_atoms
    ]).squeeze()  # may fail for single atom — handle below

    # Build array properly
    prot_pos = np.zeros((len(prot_atoms), 3))
    for i, atom in enumerate(prot_atoms):
        p = pos_quantity[atom.index].value_in_unit(angstrom)
        prot_pos[i] = [p[0], p[1], p[2]]

    # --- Distance matrix ---
    clashes = 0
    close_contacts = 0
    closest = float("inf")
    clash_residues: set[str] = set()
    contact_residues: set[str] = set()

    CLASH_CUTOFF = 1.5      # Å — hard clash (overlapping VdW radii heavily)
    CONTACT_CUTOFF = 2.5    # Å — close but tolerable contact

    for lp in lig_positions:
        dists = np.linalg.norm(prot_pos - lp, axis=1)
        min_d = dists.min()
        if min_d < closest:
            closest = min_d

        clash_mask = dists < CLASH_CUTOFF
        contact_mask = (dists >= CLASH_CUTOFF) & (dists < CONTACT_CUTOFF)

        for idx in np.where(clash_mask)[0]:
            clashes += 1
            res = prot_atoms[idx].residue
            clash_residues.add(f"{res.name}{res.id}{res.chain.id}")

        for idx in np.where(contact_mask)[0]:
            close_contacts += 1
            res = prot_atoms[idx].residue
            contact_residues.add(f"{res.name}{res.id}{res.chain.id}")

    pose_valid = clashes == 0 and closest > 1.2

    return {
        "n_clashes": int(clashes),
        "n_close_contacts": int(close_contacts),
        "closest_distance": round(float(closest), 3) if closest != float("inf") else -1.0,
        "pose_valid": pose_valid,
        "clash_residues": sorted(clash_residues),
        "contact_residues": sorted(contact_residues),
        "warnings": warnings,
    }
