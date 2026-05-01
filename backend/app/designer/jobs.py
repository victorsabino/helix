"""In-process background job registry for the Designer.

Long-running operations (REINVENT4 staged_learning, large docking batches)
run as asyncio tasks. The user's chat stays responsive because they no
longer wait on the stream endpoint to finish — they poll `/jobs/{id}`
or subscribe to completion toasts.

Scope: single-process, in-memory. Jobs are lost on backend restart. This
is sufficient for the current single-user / local dev mode. A production
deployment with multiple workers would need Redis + a worker pool.
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

logger = logging.getLogger(__name__)


@dataclass
class Job:
    id: str
    kind: str
    status: str = "pending"  # pending | running | done | error | cancelled
    progress: float = 0.0    # 0.0 .. 1.0
    message: str = ""
    result: Any = None
    error: str | None = None
    created_at: float = field(default_factory=time.time)
    started_at: float | None = None
    finished_at: float | None = None
    task: asyncio.Task | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "status": self.status,
            "progress": round(self.progress, 3),
            "message": self.message,
            "result": self.result,
            "error": self.error,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
        }


class JobRegistry:
    def __init__(self, max_jobs: int = 50):
        self._jobs: dict[str, Job] = {}
        self._max = max_jobs

    def create(self, kind: str) -> Job:
        self._evict_if_full()
        job = Job(id=uuid.uuid4().hex[:12], kind=kind)
        self._jobs[job.id] = job
        return job

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def list(self) -> list[Job]:
        return sorted(self._jobs.values(), key=lambda j: j.created_at, reverse=True)

    def cancel(self, job_id: str) -> bool:
        job = self._jobs.get(job_id)
        if not job or job.status not in ("pending", "running"):
            return False
        if job.task and not job.task.done():
            job.task.cancel()
        job.status = "cancelled"
        job.finished_at = time.time()
        return True

    def delete(self, job_id: str) -> bool:
        return self._jobs.pop(job_id, None) is not None

    def _evict_if_full(self) -> None:
        # Called before create() adds a new job, so evict while we're AT the
        # cap (not strictly above) to honor the advertised limit.
        if len(self._jobs) < self._max:
            return
        finished = [
            j for j in self._jobs.values() if j.status in ("done", "error", "cancelled")
        ]
        finished.sort(key=lambda j: j.finished_at or 0)
        while finished and len(self._jobs) >= self._max:
            drop = finished.pop(0)
            self._jobs.pop(drop.id, None)


registry = JobRegistry()


def schedule_job(
    kind: str,
    coro_factory: Callable[[Job], Awaitable[Any]],
) -> Job:
    """Create a Job, spawn an asyncio task, wire status transitions.

    `coro_factory(job)` should return an awaitable that performs the work.
    It may mutate `job.progress` / `job.message` as it runs.
    """
    job = registry.create(kind)

    async def runner():
        job.status = "running"
        job.started_at = time.time()
        try:
            result = await coro_factory(job)
            if job.status != "cancelled":
                job.result = result
                job.status = "done"
                job.progress = 1.0
        except asyncio.CancelledError:
            job.status = "cancelled"
            raise
        except Exception as e:
            job.status = "error"
            job.error = str(e)[:500]
            logger.warning("Job %s (%s) failed: %s", job.id, kind, e)
        finally:
            job.finished_at = time.time()

    try:
        # get_running_loop() raises RuntimeError when not inside an async
        # context — matches the intended "no loop" fallback semantics.
        loop = asyncio.get_running_loop()
        job.task = loop.create_task(runner())
    except RuntimeError:
        # No running loop — the caller isn't in an async context.
        # Mark it failed immediately rather than silently dropping.
        job.status = "error"
        job.error = "No event loop available to schedule job"
        job.finished_at = time.time()
    return job


# ─── REINVENT4 staged learning job factory ──────────────────────────────────

async def reinvent_staged_learning(job: Job, smiles: str | None, n: int = 50) -> dict[str, Any]:
    """Wrap the existing REINVENT4 pipeline as a Job-aware coroutine.

    If REINVENT4 is unavailable, returns a synthetic mock result so the job
    lifecycle can still be exercised end-to-end in dev.
    """
    try:
        from app.pipeline.layer3_generation import generate_molecules
        job.message = "Generating candidates via REINVENT4…"
        job.progress = 0.1
        candidates = await generate_molecules({}, {}, use_mocks=False, n=n, mode="sampling")
        job.progress = 0.9
        job.message = f"Scored {len(candidates)} candidates"
        return {"candidates": candidates[:n], "count": len(candidates)}
    except Exception as e:
        logger.debug("REINVENT4 unavailable, returning mock: %s", e)
        # Mock progress for dev so the lifecycle can still be tested.
        for i in range(5):
            if job.status == "cancelled":
                break
            await asyncio.sleep(0.2)
            job.progress = 0.2 * (i + 1)
            job.message = f"Mock step {i + 1}/5"
        return {"candidates": [], "count": 0, "mock": True}
