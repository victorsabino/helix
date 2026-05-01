"""Lead optimization endpoint — runs after initial pipeline to refine top hits."""
from fastapi import APIRouter, HTTPException, BackgroundTasks

from app.api.pipeline import jobs

router = APIRouter()


@router.post("/{job_id}/optimize")
async def optimize_leads(job_id: str, background_tasks: BackgroundTasks):
    """Run lead optimization on top candidates from a completed pipeline."""
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job["status"] != "completed":
        raise HTTPException(status_code=400, detail="Pipeline must be completed first")

    results = job.get("results")
    if not results or len(results) < 3:
        raise HTTPException(status_code=400, detail="Not enough candidates for optimization")

    job["optimization_status"] = "running"
    background_tasks.add_task(_run_optimization, job_id)
    return {"status": "optimization_started", "job_id": job_id}


@router.get("/{job_id}/optimize")
async def get_optimization_status(job_id: str):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    return {
        "status": job.get("optimization_status", "not_started"),
        "optimized_molecules": job.get("optimized_results"),
        "pharmacophore": job.get("pharmacophore"),
    }


async def _run_optimization(job_id: str):
    from app.pipeline.lead_optimization import optimize_leads
    from app.pipeline.layer4_scoring import score_molecules
    from app.pipeline.pharmacophore import score_pharmacophore_match

    job = jobs[job_id]
    top_mols = job["results"][:5]

    try:
        # Generate optimized molecules
        optimized = await optimize_leads(top_mols, mode="mol2mol", n_per_scaffold=30)

        # Score them
        protein_data = job.get("protein", {})
        pocket = job.get("pocket", {})
        pocket_center = tuple(pocket["center"]) if pocket.get("center") else None

        scored = await score_molecules(
            optimized, protein_data, use_mocks=False,
            pocket_center=pocket_center,
            pocket_radius=pocket.get("radius", 20.0),
        )

        # Score against pharmacophore if available
        pharmacophore = job.get("pharmacophore")
        if pharmacophore:
            for mol in scored:
                try:
                    mol["pharmacophore_match"] = score_pharmacophore_match(
                        mol["smiles"], pharmacophore
                    )
                except Exception:
                    pass

        job["optimized_results"] = scored
        job["optimization_status"] = "completed"

    except Exception as e:
        job["optimization_status"] = "failed"
        job["optimization_error"] = str(e)
