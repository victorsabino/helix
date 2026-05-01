"""
Protein-ligand interaction fingerprints using ProLIF.

Falls back to BioPython distance-based contacts if ProLIF is unavailable
(e.g., ProLIF/MDAnalysis not yet compatible with Python 3.14).
"""

import math
import os
import re
import subprocess
import tempfile
from typing import Any


# ---------------------------------------------------------------------------
# PDBQT → PDB conversion
# ---------------------------------------------------------------------------

def _pdbqt_to_pdb(pdbqt_path: str, out_pdb_path: str) -> str:
    """Convert a PDBQT file to PDB by stripping the extra Vina columns.

    PDBQT has two extra columns after the occupancy/tempfactor:
      partial_charge  atom_type
    We strip those and write a clean PDB.
    """
    atom_lines = []
    with open(pdbqt_path) as f:
        for line in f:
            rec = line[:6].strip()
            if rec in ("ATOM", "HETATM", "TER", "END", "REMARK", "MODEL", "ENDMDL"):
                # Keep only the standard PDB columns (first 66 chars)
                atom_lines.append(line[:66].rstrip() + "\n")

    with open(out_pdb_path, "w") as f:
        f.writelines(atom_lines)

    return out_pdb_path


# ---------------------------------------------------------------------------
# ProLIF-based analysis
# ---------------------------------------------------------------------------

def _analyze_plif_prolif(protein_pdb_path: str, ligand_pdb_path: str) -> dict:
    """Run ProLIF fingerprint analysis."""
    import MDAnalysis as mda
    import prolif as plf
    import numpy as np

    u = mda.Universe(protein_pdb_path)
    protein_mol = plf.Molecule.from_mda(u.select_atoms("protein"))

    u_lig = mda.Universe(ligand_pdb_path)
    ligand_mol = plf.Molecule.from_mda(u_lig.atoms)

    fp = plf.Fingerprint()
    fp.run_from_iterable([ligand_mol], protein_mol)

    df = fp.to_dataframe()

    interactions: dict[str, list[str]] = {}
    for col in df.columns:
        if df[col].any():
            # col is a tuple (ligand_res, protein_res, interaction_type)
            if isinstance(col, tuple) and len(col) == 3:
                _, prot_res, itype = col
                res_name = str(prot_res)
                interactions.setdefault(res_name, [])
                if itype not in interactions[res_name]:
                    interactions[res_name].append(itype)

    # Summary counts
    all_itypes: list[str] = []
    for types in interactions.values():
        all_itypes.extend(types)

    hbond_types = {"HBDonor", "HBAcceptor", "HBond"}
    hydro_types = {"Hydrophobic"}
    pi_types = {"PiStacking", "PiCation", "EdgeToFace", "FaceToFace"}
    ionic_types = {"Cationic", "Anionic", "Ionic", "Electrostatic"}

    summary = {
        "n_hbonds": sum(1 for t in all_itypes if t in hbond_types),
        "n_hydrophobic": sum(1 for t in all_itypes if t in hydro_types),
        "n_pistacking": sum(1 for t in all_itypes if t in pi_types),
        "n_ionic": sum(1 for t in all_itypes if t in ionic_types),
        "contact_residues": list(interactions.keys()),
    }

    # Binary fingerprint from dataframe
    try:
        bits = fp.to_bitvectors()
        fingerprint_bits = [int(b) for b in bits[0]]
    except Exception:
        fingerprint_bits = []

    return {
        "interactions": interactions,
        "summary": summary,
        "fingerprint_bits": fingerprint_bits,
    }


# ---------------------------------------------------------------------------
# BioPython fallback
# ---------------------------------------------------------------------------

def _fallback_contact_analysis(
    protein_pdb: str,
    ligand_pdb: str,
    cutoff: float = 4.5,
) -> dict:
    """Simple distance-based contact analysis when ProLIF is unavailable."""
    from Bio.PDB import PDBParser  # type: ignore

    parser = PDBParser(QUIET=True)

    prot_structure = parser.get_structure("protein", protein_pdb)
    lig_structure = parser.get_structure("ligand", ligand_pdb)

    # Collect ligand atoms
    lig_atoms = list(lig_structure.get_atoms())

    interactions: dict[str, list[str]] = {}
    cutoff_sq = cutoff ** 2

    for chain in prot_structure.get_chains():
        for residue in chain.get_residues():
            hetflag, resseq, _ = residue.get_id()
            if hetflag.strip():  # skip HETATM in protein
                continue
            for prot_atom in residue.get_atoms():
                pa = prot_atom.get_vector()
                for la in lig_atoms:
                    lav = la.get_vector()
                    diff = pa - lav
                    if diff.norm() ** 2 <= cutoff_sq:
                        res_label = f"{residue.get_resname()}{resseq}"
                        interactions.setdefault(res_label, [])
                        contact_type = _classify_contact(prot_atom, la, diff.norm())
                        if contact_type not in interactions[res_label]:
                            interactions[res_label].append(contact_type)
                        break  # one contact per residue is enough

    all_types = [t for types in interactions.values() for t in types]

    summary = {
        "n_hbonds": sum(1 for t in all_types if t == "HBond"),
        "n_hydrophobic": sum(1 for t in all_types if t == "Hydrophobic"),
        "n_pistacking": 0,  # not detectable with simple distance
        "n_ionic": sum(1 for t in all_types if t == "Ionic"),
        "contact_residues": list(interactions.keys()),
    }

    return {
        "interactions": interactions,
        "summary": summary,
        "fingerprint_bits": [],
        "method": "fallback_distance",
    }


_HYDROPHOBIC_RESIDUES = {"ALA", "VAL", "LEU", "ILE", "MET", "PHE", "TRP", "PRO", "TYR"}
_CHARGED_POSITIVE = {"ARG", "LYS", "HIS"}
_CHARGED_NEGATIVE = {"ASP", "GLU"}
_HBOND_DONORS = {"SER", "THR", "TYR", "ASN", "GLN", "HIS", "TRP", "ARG", "LYS"}
_HBOND_ACCEPTORS = {"ASP", "GLU", "SER", "THR", "TYR", "ASN", "GLN", "HIS"}


def _classify_contact(prot_atom: Any, lig_atom: Any, distance: float) -> str:
    """Heuristic contact type classification."""
    res_name = prot_atom.get_parent().get_resname()
    prot_elem = prot_atom.element or ""
    lig_elem = lig_atom.element or ""

    if distance <= 3.5 and prot_elem in ("N", "O") and lig_elem in ("N", "O"):
        return "HBond"
    if res_name in _CHARGED_POSITIVE or res_name in _CHARGED_NEGATIVE:
        return "Ionic"
    if res_name in _HYDROPHOBIC_RESIDUES:
        return "Hydrophobic"
    return "Contact"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def analyze_plif(
    protein_pdb_path: str,
    docked_pose_pdbqt: str,
) -> dict:
    """Generate protein-ligand interaction fingerprint from a docked pose.

    Returns:
        {
            "interactions": {"ARG175": ["HBDonor", ...], ...},
            "summary": {
                "n_hbonds": int,
                "n_hydrophobic": int,
                "n_pistacking": int,
                "n_ionic": int,
                "contact_residues": list[str],
            },
            "fingerprint_bits": list[int],
        }
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        ligand_pdb = os.path.join(tmpdir, "ligand.pdb")
        _pdbqt_to_pdb(docked_pose_pdbqt, ligand_pdb)

        try:
            result = _analyze_plif_prolif(protein_pdb_path, ligand_pdb)
            result["method"] = "prolif"
        except ImportError:
            result = _fallback_contact_analysis(protein_pdb_path, ligand_pdb)
        except Exception as e:
            # ProLIF loaded but failed — try fallback
            result = _fallback_contact_analysis(protein_pdb_path, ligand_pdb)
            result["prolif_error"] = str(e)

    return result
