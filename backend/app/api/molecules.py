import os
import uuid

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.api.pipeline import jobs

router = APIRouter()

# In-memory molecule store keyed by mol_id
_molecules_by_id: dict[str, dict] = {}


@router.get("/{job_id}")
async def get_molecules(job_id: str):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    results = job.get("results")
    if results is None:
        raise HTTPException(status_code=404, detail="Molecules not yet available")

    # Assign stable IDs if not already present
    for mol in results:
        if "id" not in mol:
            mol_id = str(uuid.uuid4())
            mol["id"] = mol_id
            _molecules_by_id[mol_id] = mol

    return {"molecules": results, "total": len(results)}


@router.get("/{mol_id}/sdf")
async def get_sdf_file(mol_id: str):
    mol = _molecules_by_id.get(mol_id)
    if not mol:
        raise HTTPException(status_code=404, detail="Molecule not found")

    sdf_path = mol.get("sdf_path")
    if not sdf_path or not os.path.exists(sdf_path):
        raise HTTPException(status_code=404, detail="SDF file not found")

    return FileResponse(
        sdf_path,
        media_type="chemical/x-mdl-sdfile",
        filename=f"{mol_id}.sdf",
    )
