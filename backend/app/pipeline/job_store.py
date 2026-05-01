"""Persistent job store — SQLite at data/pipeline/jobs.db.

Replaces the in-memory jobs dict in app/api/pipeline.py.
"""

import json
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).parent.parent.parent / "data" / "pipeline" / "jobs.db"


def _get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def _init_db() -> None:
    with _get_conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS pipeline_jobs (
                id TEXT PRIMARY KEY,
                gene TEXT NOT NULL,
                variant TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                current_layer INTEGER NOT NULL DEFAULT 0,
                current_step TEXT NOT NULL DEFAULT '',
                error TEXT,
                results_json TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        conn.commit()


class JobStore:
    """SQLite-backed job store for pipeline jobs."""

    def create(self, job_id: str, gene: str, variant: str) -> dict:
        """Create a new job record. Returns the job dict."""
        now = datetime.utcnow().isoformat()
        job = {
            "id": job_id,
            "gene": gene,
            "variant": variant,
            "status": "pending",
            "current_layer": 0,
            "current_step": "",
            "error": None,
            "results": None,
            "created_at": now,
            "updated_at": now,
        }
        with _get_conn() as conn:
            conn.execute(
                """INSERT INTO pipeline_jobs
                   (id, gene, variant, status, current_layer, current_step, error, results_json, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    job_id, gene, variant,
                    job["status"], job["current_layer"], job["current_step"],
                    None, None, now, now,
                ),
            )
            conn.commit()
        return job

    def get(self, job_id: str) -> dict | None:
        """Get job by ID. Returns None if not found."""
        with _get_conn() as conn:
            row = conn.execute(
                "SELECT * FROM pipeline_jobs WHERE id = ?", (job_id,)
            ).fetchone()
        if not row:
            return None
        return self._row_to_dict(row)

    def update(self, job_id: str, **kwargs: Any) -> bool:
        """Update job fields. Accepts any combination of:
        status, current_layer, current_step, error, results."""
        if not kwargs:
            return False

        now = datetime.utcnow().isoformat()
        sets = ["updated_at = ?"]
        params: list = [now]

        for key, value in kwargs.items():
            if key == "results":
                sets.append("results_json = ?")
                params.append(json.dumps(value) if value is not None else None)
            elif key in ("status", "current_layer", "current_step", "error"):
                sets.append(f"{key} = ?")
                params.append(value)
        params.append(job_id)

        with _get_conn() as conn:
            result = conn.execute(
                f"UPDATE pipeline_jobs SET {', '.join(sets)} WHERE id = ?", params
            )
            conn.commit()
            return result.rowcount > 0

    def list_all(self, limit: int = 50) -> list[dict]:
        """List all jobs, most recent first."""
        with _get_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM pipeline_jobs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def _row_to_dict(self, row: sqlite3.Row) -> dict:
        d = dict(row)
        results_json = d.pop("results_json", None)
        d["results"] = json.loads(results_json) if results_json else None
        return d


# Auto-init
_init_db()
