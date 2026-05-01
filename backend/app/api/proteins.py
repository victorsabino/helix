import glob
import os

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.api.pipeline import jobs

router = APIRouter()

STRUCTURES_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data", "structures")


def _find_pdb_for_job(job: dict) -> str | None:
    """Find a PDB file for a job, checking in-memory data first, then disk."""
    # 1. Check in-memory protein data
    protein = job.get("protein")
    if protein:
        pdb_path = protein.get("pdb_path")
        if pdb_path and os.path.exists(pdb_path):
            return pdb_path

    # 2. Fallback: look up by UniProt ID in structures directory
    uniprot_id = None
    if protein:
        uniprot_id = protein.get("uniprot_id")

    # Try to find from variant data (may be a dict with analysis results)
    variant_data = job.get("variant")
    if not uniprot_id and isinstance(variant_data, dict):
        uniprot_id = variant_data.get("uniprot_id")

    if uniprot_id and os.path.isdir(STRUCTURES_DIR):
        # Try exact match first, then mutant variants
        for pattern in [f"{uniprot_id}.pdb", f"{uniprot_id}_*.pdb"]:
            matches = glob.glob(os.path.join(STRUCTURES_DIR, pattern))
            if matches:
                # Prefer the base (wildtype) structure
                for m in matches:
                    if "_" not in os.path.basename(m).replace(uniprot_id, ""):
                        return m
                return matches[0]

    # 3. Fallback: look up gene→UniProt from local DB, then find PDB
    gene = job.get("gene", "")
    if gene and not uniprot_id:
        uniprot_db = os.path.join(os.path.dirname(__file__), "..", "..", "data", "uniprot", "uniprot.db")
        if os.path.exists(uniprot_db):
            import sqlite3
            conn = sqlite3.connect(uniprot_db)
            row = conn.execute(
                "SELECT accession FROM proteins WHERE primary_gene=? LIMIT 1",
                (gene.upper(),),
            ).fetchone()
            conn.close()
            if row:
                uniprot_id = row[0]
                for pattern in [f"{uniprot_id}.pdb", f"{uniprot_id}_*.pdb"]:
                    matches = glob.glob(os.path.join(STRUCTURES_DIR, pattern))
                    if matches:
                        for m in matches:
                            if "_" not in os.path.basename(m).replace(uniprot_id, ""):
                                return m
                        return matches[0]

    return None


@router.get("/{job_id}")
async def get_protein(job_id: str):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    protein = job.get("protein")
    if not protein:
        raise HTTPException(status_code=404, detail="Protein data not yet available")

    return protein


@router.get("/{job_id}/pdb")
async def get_pdb_file(job_id: str):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    pdb_path = _find_pdb_for_job(job)
    if not pdb_path:
        raise HTTPException(status_code=404, detail="PDB file not found")

    protein = job.get("protein") or {}
    return FileResponse(
        pdb_path,
        media_type="chemical/x-pdb",
        filename=f"{protein.get('uniprot_id', job_id)}.pdb",
    )
