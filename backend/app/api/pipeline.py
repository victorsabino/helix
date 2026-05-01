import asyncio
import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, BackgroundTasks, HTTPException

from app.config import settings
from app.pipeline.job_store import JobStore
from app.schemas.pipeline import PipelineStartRequest, PipelineStartResponse, PipelineStatusResponse

router = APIRouter()

# In-memory mirror for running jobs (fast reads for active jobs)
# Also kept for backwards compatibility with orchestrator imports
jobs: dict[str, dict[str, Any]] = {}

_job_store = JobStore()


@router.post("/start", response_model=PipelineStartResponse)
async def start_pipeline(request: PipelineStartRequest, background_tasks: BackgroundTasks):
    job_id = str(uuid.uuid4())

    # Create in persistent store
    job = _job_store.create(job_id, request.gene, request.variant)

    # Mirror in-memory for orchestrator (uses jobs dict directly)
    now = datetime.utcnow()
    jobs[job_id] = {
        "job_id": uuid.UUID(job_id),
        "status": "pending",
        "current_layer": 0,
        "current_step": "",
        "gene": request.gene,
        "variant": request.variant,
        "error": None,
        "created_at": now,
        "results": None,
    }

    # Persist to Postgres DB if available (fire-and-forget)
    try:
        from app.db import db_insert_job
        await db_insert_job(job_id, request.gene, request.variant)
    except Exception:
        pass

    from app.pipeline.orchestrator import run_pipeline
    background_tasks.add_task(run_pipeline, job_id, request.gene, request.variant, settings.USE_MOCKS)

    return PipelineStartResponse(job_id=uuid.UUID(job_id))


@router.get("/{job_id}", response_model=PipelineStatusResponse)
async def get_pipeline_status(job_id: str):
    # Try in-memory first (most up-to-date for running jobs)
    job = jobs.get(job_id)

    if not job:
        # Try SQLite job store (survives server restarts)
        db_job = _job_store.get(job_id)
        if db_job:
            job = {
                "job_id": uuid.UUID(db_job["id"]),
                "status": db_job.get("status", "unknown"),
                "current_layer": db_job.get("current_layer", 0),
                "current_step": db_job.get("current_step", ""),
                "gene": db_job.get("gene", ""),
                "variant": db_job.get("variant", ""),
                "error": db_job.get("error"),
                "created_at": db_job.get("created_at", datetime.utcnow()),
                "results": db_job.get("results"),
            }
            jobs[job_id] = job

    if not job:
        # Fallback: try Postgres
        try:
            from app.db import db_get_job
            db_job = await db_get_job(job_id)
            if db_job:
                job = {
                    "job_id": uuid.UUID(db_job["id"]),
                    "status": db_job.get("status", "unknown"),
                    "current_layer": db_job.get("current_layer", 0),
                    "current_step": db_job.get("current_step", ""),
                    "gene": db_job.get("gene", ""),
                    "variant": db_job.get("variant", ""),
                    "error": db_job.get("error"),
                    "created_at": db_job.get("created_at", datetime.utcnow()),
                    "results": db_job.get("results"),
                }
                jobs[job_id] = job
        except Exception:
            pass

    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    return PipelineStatusResponse(
        job_id=job["job_id"],
        status=job["status"],
        current_layer=job["current_layer"],
        current_step=job["current_step"],
        gene=job["gene"],
        variant=job["variant"],
        error=job["error"],
        created_at=job["created_at"],
    )


@router.get("/", response_model=list[dict])
async def list_pipeline_jobs():
    """List all pipeline jobs (most recent first)."""
    return _job_store.list_all(limit=50)
