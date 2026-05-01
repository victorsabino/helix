from fastapi import APIRouter, HTTPException

from app.api.pipeline import jobs

router = APIRouter()


@router.get("/{job_id}")
async def get_variant(job_id: str):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    variant = job.get("variant_data")
    if not variant:
        raise HTTPException(status_code=404, detail="Variant analysis not yet available")

    # Enrich with mutation impact and pocket data if available
    result = dict(variant)
    if job.get("mutation_impact"):
        result["mutation_impact"] = job["mutation_impact"]
    if job.get("pocket"):
        result["pocket"] = job["pocket"]

    return result
