"""
Co-crystal structure lookup for improved docking pocket coordinates.

Experimental co-crystal structures give us exact binding pocket geometry
from solved structures, which is more reliable than computational prediction.
"""

import json
import math
import os
from typing import Optional

import httpx


# ---------------------------------------------------------------------------
# Local cache of validated co-crystal structures
# ---------------------------------------------------------------------------

_BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

COCRYSTAL_DB: dict[str, dict] = {
    "P04637": {  # TP53 / p53
        "pdb_id": "2VUK",
        "ligand_resname": "P83",
        "pocket_center": (96.45, 91.81, -41.03),
        "pocket_residues": ["CYS220", "LEU145", "PHE109", "VAL147", "LEU257"],
        "protein_pdb": os.path.join(_BASE, "data/structures/pdb_experimental/2VUK_protein.pdb"),
        "note": "Y220C mutation-induced cavity with PhiKan083",
    },
    # Add more as validated
}


# ---------------------------------------------------------------------------
# RCSB PDB API helpers
# ---------------------------------------------------------------------------

_RCSB_SEARCH_URL = "https://search.rcsb.org/rcsbsearch/v2/query"
_RCSB_DATA_URL = "https://data.rcsb.org/rest/v1/core/entry/{pdb_id}"
_RCSB_PDB_DOWNLOAD = "https://files.rcsb.org/download/{pdb_id}.pdb"


def _build_uniprot_ligand_query(uniprot_id: str) -> dict:
    """RCSB search query for structures with this UniProt accession and bound ligands."""
    return {
        "query": {
            "type": "group",
            "logical_operator": "and",
            "nodes": [
                {
                    "type": "terminal",
                    "service": "text",
                    "parameters": {
                        "attribute": (
                            "rcsb_polymer_entity_container_identifiers"
                            ".reference_sequence_identifiers.database_accession"
                        ),
                        "operator": "exact_match",
                        "value": uniprot_id,
                    },
                },
                {
                    "type": "terminal",
                    "service": "text",
                    "parameters": {
                        "attribute": "rcsb_entry_info.deposited_nonpolymer_entity_instance_count",
                        "operator": "greater",
                        "value": 0,
                    },
                },
            ],
        },
        "return_type": "entry",
        "request_options": {
            "results_content_type": ["experimental"],
            "sort": [
                {
                    "sort_by": "rcsb_accession_info.deposit_date",
                    "direction": "desc",
                }
            ],
            "paginate": {"start": 0, "rows": 5},
        },
    }


def _extract_ligand_center_from_pdb(pdb_text: str, ligand_resname: str) -> Optional[tuple[float, float, float]]:
    """Find the centroid of a named ligand in PDB text."""
    coords = []
    for line in pdb_text.splitlines():
        if line.startswith("HETATM"):
            resname = line[17:20].strip()
            if resname == ligand_resname:
                try:
                    x = float(line[30:38])
                    y = float(line[38:46])
                    z = float(line[46:54])
                    coords.append((x, y, z))
                except ValueError:
                    continue
    if not coords:
        return None
    cx = sum(c[0] for c in coords) / len(coords)
    cy = sum(c[1] for c in coords) / len(coords)
    cz = sum(c[2] for c in coords) / len(coords)
    return (cx, cy, cz)


def _extract_ligand_residues_from_pdb(
    pdb_text: str,
    ligand_resname: str,
    protein_lines: list[str],
    cutoff: float = 5.0,
) -> list[str]:
    """Find protein residues within `cutoff` Å of any ligand atom."""
    # Collect ligand atoms
    lig_coords: list[tuple[float, float, float]] = []
    for line in pdb_text.splitlines():
        if line.startswith("HETATM") and line[17:20].strip() == ligand_resname:
            try:
                lig_coords.append((float(line[30:38]), float(line[38:46]), float(line[46:54])))
            except ValueError:
                pass

    if not lig_coords:
        return []

    cutoff_sq = cutoff ** 2
    contact_residues: set[str] = set()

    for line in protein_lines:
        if not line.startswith("ATOM"):
            continue
        resname = line[17:20].strip()
        resseq = line[22:26].strip()
        try:
            px, py, pz = float(line[30:38]), float(line[38:46]), float(line[46:54])
        except ValueError:
            continue
        for lx, ly, lz in lig_coords:
            if (px - lx) ** 2 + (py - ly) ** 2 + (pz - lz) ** 2 <= cutoff_sq:
                contact_residues.add(f"{resname}{resseq}")
                break

    return sorted(contact_residues)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def lookup_cocrystal(uniprot_id: str) -> dict | None:
    """Check if we have an experimental co-crystal structure for this target.

    Returns pocket info derived from experimental ligand coordinates, or None.
    """
    entry = COCRYSTAL_DB.get(uniprot_id)
    if entry is None:
        return None

    # Verify the protein PDB file exists
    protein_pdb = entry.get("protein_pdb", "")
    if protein_pdb and not os.path.exists(protein_pdb):
        # Try relative to project root
        protein_pdb = None

    return {
        "source": "local_cache",
        "pdb_id": entry["pdb_id"],
        "ligand_resname": entry.get("ligand_resname"),
        "pocket_center": entry["pocket_center"],
        "pocket_residues": entry.get("pocket_residues", []),
        "protein_pdb": protein_pdb or entry.get("protein_pdb"),
        "note": entry.get("note", ""),
    }


async def fetch_cocrystal_from_pdb(uniprot_id: str) -> dict | None:
    """Query RCSB PDB API to find structures with bound ligands.

    Downloads the top hit PDB, extracts ligand center as pocket coordinates.
    Only called if not in local cache.
    """
    query = _build_uniprot_ligand_query(uniprot_id)

    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(_RCSB_SEARCH_URL, json=query)
        if resp.status_code != 200:
            return None

        data = resp.json()
        results = data.get("result_set", [])
        if not results:
            return None

        pdb_id = results[0]["identifier"].upper()

        # Fetch the PDB file
        pdb_url = _RCSB_PDB_DOWNLOAD.format(pdb_id=pdb_id)
        pdb_resp = await client.get(pdb_url)
        if pdb_resp.status_code != 200:
            return None

        pdb_text = pdb_resp.text

        # Find all non-standard ligand residue names (HETATM, not water)
        ligand_resnames: set[str] = set()
        for line in pdb_text.splitlines():
            if line.startswith("HETATM"):
                resname = line[17:20].strip()
                if resname not in ("HOH", "WAT", "SO4", "GOL", "PEG", "EDO", "MPD"):
                    ligand_resnames.add(resname)

        if not ligand_resnames:
            return None

        # Use the first ligand found
        ligand_resname = sorted(ligand_resnames)[0]
        protein_lines = [l for l in pdb_text.splitlines() if l.startswith("ATOM")]

        center = _extract_ligand_center_from_pdb(pdb_text, ligand_resname)
        if center is None:
            return None

        pocket_residues = _extract_ligand_residues_from_pdb(
            pdb_text, ligand_resname, protein_lines
        )

        return {
            "source": "rcsb_api",
            "pdb_id": pdb_id,
            "ligand_resname": ligand_resname,
            "pocket_center": center,
            "pocket_residues": pocket_residues,
            "protein_pdb": None,  # not saved locally
            "note": f"Fetched from RCSB for UniProt {uniprot_id}",
        }


async def get_pocket_for_target(uniprot_id: str) -> dict | None:
    """Get best available pocket info: local cache first, then RCSB API."""
    result = await lookup_cocrystal(uniprot_id)
    if result is not None:
        return result
    return await fetch_cocrystal_from_pdb(uniprot_id)
