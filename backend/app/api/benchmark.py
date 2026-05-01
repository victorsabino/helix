"""Benchmark Lab API — exposes the helix_bench feedback-loop data over HTTP.

The CLI (scripts/helix_bench.py) and this router both speak the SAME canonical
schema. The web UI consumes these endpoints; the CLI is the human/agent
fallback. Both should produce identical results for the same query.

All read endpoints are pure brain.db queries. Mutating endpoints
(plan, run, expand, driver) shell out to the CLI/driver scripts so there's a
single code path no matter who triggers it. The driver streaming endpoint
tails the JSONL journal that helix_driver.py writes — same source-of-truth
file for any consumer.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

router = APIRouter()

JOURNAL_DIR = Path(__file__).resolve().parent.parent.parent / ".helix" / "journal"

BRAIN_DB = os.path.expanduser("~/brain.db")
SCRIPTS_DIR = Path(__file__).resolve().parent.parent.parent / "scripts"
PYTHON = sys.executable


def _db() -> sqlite3.Connection:
    if not os.path.exists(BRAIN_DB):
        raise HTTPException(503, f"brain.db not found at {BRAIN_DB}")
    con = sqlite3.connect(BRAIN_DB)
    con.row_factory = sqlite3.Row
    return con


# ─── GET /version ────────────────────────────────────────────────────────────

@router.get("/version", summary="Current auto-computed platform version")
async def get_version() -> dict[str, Any]:
    try:
        from app.designer.platform_version import current_version, snapshot
        return {"version": current_version(), "snapshot": snapshot()}
    except Exception as e:
        raise HTTPException(500, f"version probe failed: {e}")


# ─── GET /summary — canonical glance shape ──────────────────────────────────
#
# One endpoint, four "kinds" (runs / plans / sessions / versions), same
# response shape. Designed to be rendered identically by the CLI, the web
# UI, and a Claude Code subprocess. Short IDs (R####, P####, etc.) are the
# handles callers use to drill into detail via /detail/{short_id}.
#
# Response shape (stable contract — DO NOT break):
#   {
#     "kind": "runs",
#     "columns": [{"key": "rid", "label": "ID", "align": "left"}, ...],
#     "rows": [ {rid: "R0730", drug: "rosuvastatin", ...}, ... ],
#     "count": 730,
#     "returned": 50
#   }

_SUMMARY_VIEWS = {
    "runs": {
        "view": "helix_v_runs",
        "order_by": "full_id DESC",
        "columns": [
            {"key": "rid",       "label": "ID",       "align": "left",  "width": 6},
            {"key": "date",      "label": "Date",     "align": "left",  "width": 10},
            {"key": "drug",      "label": "Drug",     "align": "left",  "width": 18},
            {"key": "target",    "label": "Target",   "align": "left",  "width": 8},
            {"key": "tan",       "label": "Tanimoto", "align": "right", "width": 8},
            {"key": "axes",      "label": "Axes",     "align": "right", "width": 5},
            {"key": "verdict",   "label": "Verdict",  "align": "left",  "width": 18},
            {"key": "pv",        "label": "Platform", "align": "left",  "width": 16},
            {"key": "iters",     "label": "Iters",    "align": "right", "width": 5},
        ],
    },
    "plans": {
        "view": "helix_v_plans",
        "order_by": "full_id DESC",
        "columns": [
            {"key": "pid",        "label": "ID",         "align": "left",  "width": 6},
            {"key": "date",       "label": "Date",       "align": "left",  "width": 10},
            {"key": "class",      "label": "Class",      "align": "left",  "width": 20},
            {"key": "status",     "label": "Status",     "align": "left",  "width": 10},
            {"key": "kept",       "label": "Kept",       "align": "center", "width": 4},
            {"key": "delta",      "label": "Δ",          "align": "right", "width": 7},
            {"key": "hypothesis", "label": "Hypothesis", "align": "left",  "width": 56},
        ],
    },
    "sessions": {
        "view": "helix_v_sessions",
        "order_by": "full_id DESC",
        "columns": [
            {"key": "sid",      "label": "ID",       "align": "left",  "width": 6},
            {"key": "started",  "label": "Started",  "align": "left",  "width": 16},
            {"key": "status",   "label": "Status",   "align": "left",  "width": 10},
            {"key": "baseline", "label": "Baseline", "align": "right", "width": 8},
            {"key": "best",     "label": "Best",     "align": "right", "width": 8},
            {"key": "delta",    "label": "Δ",        "align": "right", "width": 7},
            {"key": "iters",    "label": "Iters",    "align": "right", "width": 5},
            {"key": "kept",     "label": "Kept",     "align": "right", "width": 4},
            {"key": "reverts",  "label": "Reverts",  "align": "right", "width": 7},
            {"key": "tokens",   "label": "Tokens",   "align": "right", "width": 9},
        ],
    },
    "versions": {
        "view": "helix_v_versions",
        "order_by": "first_seen",
        "columns": [
            {"key": "vid",       "label": "ID",         "align": "left",  "width": 6},
            {"key": "pv",        "label": "Platform",   "align": "left",  "width": 42},
            {"key": "runs",      "label": "Runs",       "align": "right", "width": 6},
            {"key": "avg_tan",   "label": "Avg Tan",    "align": "right", "width": 8},
            {"key": "avg_axes",  "label": "Avg Axes",   "align": "right", "width": 9},
            {"key": "first_seen","label": "First",      "align": "left",  "width": 10},
            {"key": "last_seen", "label": "Last",       "align": "left",  "width": 10},
        ],
    },
}


@router.get("/summary", summary="Canonical glance-view for any kind (runs/plans/sessions/versions)")
async def summary(kind: str = "runs", limit: int = 50) -> dict[str, Any]:
    """One endpoint → four kinds → identical shape for CLI/UI/agent.
    Short IDs (R####, P####, S####, V####) are the drill-down handles."""
    spec = _SUMMARY_VIEWS.get(kind)
    if not spec:
        raise HTTPException(400, f"unknown kind: {kind}; try runs/plans/sessions/versions")
    con = _db()
    try:
        col_keys = [c["key"] for c in spec["columns"]]
        cols_sql = ", ".join(col_keys)
        total = con.execute(f"SELECT COUNT(*) FROM {spec['view']}").fetchone()[0]
        rows = con.execute(
            f"SELECT {cols_sql} FROM {spec['view']} ORDER BY {spec['order_by']} LIMIT ?",
            (limit,),
        ).fetchall()
    finally:
        con.close()
    return {
        "kind": kind,
        "columns": spec["columns"],
        "rows": [dict(r) for r in rows],
        "count": total,
        "returned": len(rows),
    }


# ─── GET /detail/{short_id} — drill into a row ──────────────────────────────

@router.get("/detail/{short_id}", summary="Drill into a row by its short ID (R####, P####, S####, V####)")
async def detail(short_id: str) -> dict[str, Any]:
    """Decode a short ID prefix and return full detail for that row plus
    sub-IDs for drilling further (e.g. iterations of a run)."""
    if len(short_id) < 2:
        raise HTTPException(400, "invalid short id")
    prefix = short_id[0].upper()
    try:
        numeric_id = int(short_id[1:])
    except ValueError:
        raise HTTPException(400, f"invalid short id: {short_id}")

    con = _db()
    try:
        if prefix == "R":
            run = con.execute(
                "SELECT * FROM helix_benchmark_runs WHERE id = ?", (numeric_id,),
            ).fetchone()
            if not run:
                raise HTTPException(404, f"run {short_id} not found")
            iters = con.execute(
                "SELECT id, iter_num, move_kind, move_detail, smiles, tanimoto, "
                "delta_tanimoto, axes_passed, has_warhead, mw, qed "
                "FROM helix_benchmark_iterations WHERE run_id = ? ORDER BY iter_num",
                (numeric_id,),
            ).fetchall()
            iter_rows = []
            for it in iters:
                it_d = dict(it)
                it_d["iid"] = f"I{numeric_id:04d}.{it_d['iter_num']}"
                iter_rows.append(it_d)
            return {
                "short_id": short_id,
                "kind": "run",
                "row": dict(run),
                "children": {
                    "iterations": iter_rows,
                },
            }
        elif prefix == "P":
            plan = con.execute(
                "SELECT * FROM helix_benchmark_plans WHERE id = ?", (numeric_id,),
            ).fetchone()
            if not plan:
                raise HTTPException(404, f"plan {short_id} not found")
            return {"short_id": short_id, "kind": "plan", "row": dict(plan)}
        elif prefix == "S":
            sess = con.execute(
                "SELECT * FROM helix_driver_sessions WHERE id = ?", (numeric_id,),
            ).fetchone()
            if not sess:
                raise HTTPException(404, f"session {short_id} not found")
            return {"short_id": short_id, "kind": "session", "row": dict(sess)}
        elif prefix == "V":
            # V## is an ordinal over platform_version values ordered by MIN(id)
            row = con.execute(
                "SELECT * FROM helix_v_versions WHERE vid = ?",
                (f"V{numeric_id:04d}",),
            ).fetchone()
            if not row:
                raise HTTPException(404, f"version {short_id} not found")
            vd = dict(row)
            # Join the actual runs under this platform version
            runs = con.execute(
                "SELECT rid, drug, target, tan, axes, verdict, iters "
                "FROM helix_v_runs WHERE pv LIKE ? ORDER BY full_id DESC LIMIT 100",
                (vd["pv"][:16] + "%",),
            ).fetchall()
            return {
                "short_id": short_id,
                "kind": "version",
                "row": vd,
                "children": {"runs": [dict(r) for r in runs]},
            }
        else:
            raise HTTPException(400, f"unknown short id prefix: {prefix}")
    finally:
        con.close()


# ─── GET /runs ───────────────────────────────────────────────────────────────

@router.get("/runs", summary="List benchmark runs (newest first)")
async def list_runs(limit: int = 50) -> dict[str, Any]:
    con = _db()
    try:
        rows = con.execute("""
            SELECT id, run_date, target_gene, target_variant, reference_name,
                   platform_version, max_iterations, stop_reason,
                   iterations_count, best_tanimoto, final_tanimoto,
                   final_axes_passed, verdict_bucket, notes, created_at
            FROM helix_benchmark_runs
            ORDER BY id DESC LIMIT ?
        """, (limit,)).fetchall()
    finally:
        con.close()
    return {"runs": [dict(r) for r in rows], "count": len(rows)}


# ─── GET /runs/{run_id} ──────────────────────────────────────────────────────

@router.get("/runs/{run_id}", summary="Run detail with full iteration trace")
async def get_run(run_id: int) -> dict[str, Any]:
    con = _db()
    try:
        run = con.execute(
            "SELECT * FROM helix_benchmark_runs WHERE id = ?", (run_id,),
        ).fetchone()
        if not run:
            raise HTTPException(404, f"run {run_id} not found")
        iters = con.execute(
            "SELECT * FROM helix_benchmark_iterations WHERE run_id = ? "
            "ORDER BY iter_num", (run_id,),
        ).fetchall()
        return {"run": dict(run), "iterations": [dict(i) for i in iters]}
    finally:
        con.close()


# ─── GET /gaps ───────────────────────────────────────────────────────────────

@router.get("/gaps", summary="Per-mechanism-class gaps from latest version")
async def get_gaps() -> dict[str, Any]:
    con = _db()
    try:
        latest = con.execute(
            "SELECT platform_version FROM helix_benchmark_runs "
            "ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if not latest:
            return {"version": None, "gaps": []}
        pv = latest["platform_version"]
        rows = con.execute("""
            WITH latest_per_drug AS (
              SELECT *,
                     ROW_NUMBER() OVER (PARTITION BY reference_name
                                        ORDER BY id DESC) AS rn
              FROM helix_benchmark_runs WHERE platform_version = ?
            )
            SELECT
              substr(notes, instr(notes, 'mechanism_class=') + 16) AS mech_class,
              COUNT(*) AS n,
              ROUND(AVG(best_tanimoto), 3) AS avg_tan,
              ROUND(MIN(best_tanimoto), 3) AS min_tan,
              ROUND(MAX(best_tanimoto), 3) AS max_tan,
              ROUND(AVG(final_axes_passed), 2) AS avg_axes
            FROM latest_per_drug WHERE rn = 1 AND notes LIKE '%mechanism_class=%'
            GROUP BY mech_class ORDER BY avg_tan ASC
        """, (pv,)).fetchall()
        return {"version": pv, "gaps": [dict(r) for r in rows]}
    finally:
        con.close()


# ─── GET /versions ───────────────────────────────────────────────────────────

@router.get("/versions", summary="Platform version history with avg metrics")
async def list_versions() -> dict[str, Any]:
    con = _db()
    try:
        rows = con.execute("""
            SELECT platform_version,
                   COUNT(*) AS runs,
                   ROUND(AVG(best_tanimoto), 3) AS avg_tan,
                   ROUND(AVG(final_axes_passed), 2) AS avg_axes,
                   MIN(run_date) AS first_seen,
                   MAX(run_date) AS last_seen
            FROM helix_benchmark_runs
            GROUP BY platform_version
            ORDER BY MIN(id)
        """).fetchall()
        return {"versions": [dict(r) for r in rows]}
    finally:
        con.close()


# ─── GET /diff ───────────────────────────────────────────────────────────────

@router.get("/diff", summary="Per-target Tanimoto delta between two versions")
async def diff_versions(from_v: str, to_v: str) -> dict[str, Any]:
    con = _db()
    try:
        rows = con.execute("""
            WITH a AS (
              SELECT reference_name, MAX(best_tanimoto) AS tan
              FROM helix_benchmark_runs WHERE platform_version = ?
              GROUP BY reference_name
            ),
            b AS (
              SELECT reference_name, MAX(best_tanimoto) AS tan
              FROM helix_benchmark_runs WHERE platform_version = ?
              GROUP BY reference_name
            )
            SELECT a.reference_name AS drug,
                   ROUND(a.tan, 3) AS from_tan,
                   ROUND(b.tan, 3) AS to_tan,
                   ROUND(b.tan - a.tan, 3) AS delta
            FROM a JOIN b USING(reference_name)
            ORDER BY (b.tan - a.tan) DESC
        """, (from_v, to_v)).fetchall()
        return {"from_version": from_v, "to_version": to_v,
                "rows": [dict(r) for r in rows]}
    finally:
        con.close()


# ─── GET /plans ──────────────────────────────────────────────────────────────

@router.get("/plans", summary="List improvement plans")
async def list_plans(limit: int = 20) -> dict[str, Any]:
    con = _db()
    try:
        rows = con.execute(
            "SELECT * FROM helix_benchmark_plans "
            "ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return {"plans": [dict(r) for r in rows]}
    finally:
        con.close()


# ─── GET /sessions ───────────────────────────────────────────────────────────

@router.get("/sessions", summary="List driver sessions")
async def list_sessions(limit: int = 20) -> dict[str, Any]:
    con = _db()
    try:
        rows = con.execute(
            "SELECT * FROM helix_driver_sessions "
            "ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return {"sessions": [dict(r) for r in rows]}
    finally:
        con.close()


# ─── POST /plan ──────────────────────────────────────────────────────────────

class _Empty(BaseModel):
    pass


@router.post("/plan", summary="Generate an improvement plan from current gaps")
async def create_plan(_: _Empty | None = None) -> dict[str, Any]:
    """Shells out to helix_bench.py plan in --json mode so there's a single
    code path for plan generation no matter whether a CLI user, the web UI,
    or a Claude Code subprocess triggers it.
    """
    cli = SCRIPTS_DIR / "helix_bench.py"
    if not cli.exists():
        raise HTTPException(500, f"CLI script missing at {cli}")
    proc = subprocess.run(
        [PYTHON, str(cli), "--json", "plan"],
        capture_output=True, text=True, timeout=30,
        cwd=str(SCRIPTS_DIR.parent),
    )
    if proc.returncode != 0:
        raise HTTPException(500, f"plan failed: {proc.stderr[:300]}")
    import json
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as e:
        raise HTTPException(500, f"plan returned non-JSON: {e}")


# ─── POST /run ───────────────────────────────────────────────────────────────

class RunRequest(BaseModel):
    max_iters: int = Field(default=6, ge=1, le=20)
    mech_class: str | None = None


@router.post("/run", summary="Run the benchmark suite (foreground)")
async def run_suite(request: RunRequest | None = None) -> dict[str, Any]:
    """Run the benchmark suite in the foreground and return a summary of
    the new rows that were inserted. The frontend should typically poll
    /runs after this returns to get the per-target detail.
    """
    request = request or RunRequest()
    cli = SCRIPTS_DIR / "run_benchmark_suite.py"
    cmd = [PYTHON, str(cli), f"--max-iters={request.max_iters}"]
    if request.mech_class:
        cmd.append(f"--mechanism-class={request.mech_class}")

    # Snapshot the latest run id BEFORE so we can detect what was added.
    con = _db()
    try:
        before = con.execute(
            "SELECT COALESCE(MAX(id), 0) FROM helix_benchmark_runs"
        ).fetchone()[0]
    finally:
        con.close()

    proc = subprocess.run(
        cmd, capture_output=True, text=True, timeout=600,
        cwd=str(SCRIPTS_DIR.parent),
    )
    if proc.returncode != 0:
        raise HTTPException(500, f"suite failed: {proc.stderr[:500]}")

    con = _db()
    try:
        new_rows = con.execute(
            "SELECT id, reference_name, best_tanimoto, final_axes_passed "
            "FROM helix_benchmark_runs WHERE id > ? ORDER BY id",
            (before,),
        ).fetchall()
    finally:
        con.close()
    return {
        "new_run_count": len(new_rows),
        "new_runs": [dict(r) for r in new_rows],
        "stdout_tail": proc.stdout[-2000:],
    }


# ─── Driver: spawn + stream ──────────────────────────────────────────────────

class DriverRunRequest(BaseModel):
    plan_id: str
    dry_run: bool = False
    max_iterations: int = Field(default=1, ge=1, le=10)


@router.post("/driver/run", summary="Spawn the headless Claude driver in the background")
async def driver_run(request: DriverRunRequest) -> dict[str, Any]:
    """Spawn helix_driver.py as a background subprocess. Returns immediately
    with the session_id so the frontend can open the SSE stream and watch
    the journal events as they're written. The actual driver may take
    minutes to finish."""
    driver = SCRIPTS_DIR / "helix_driver.py"
    if not driver.exists():
        raise HTTPException(500, f"driver script missing at {driver}")

    # Pre-allocate a session id so we can return it before the subprocess
    # writes the journal file. The driver itself will reuse the same
    # convention (sess_<UTC timestamp>) but we need ours predictable.
    from datetime import datetime, timezone
    session_id = "sess_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    cmd = [
        PYTHON, str(driver),
        "--plan-id", request.plan_id,
        "--session-id", session_id,
    ]
    if request.dry_run:
        cmd.append("--dry-run")
    if request.max_iterations > 1:
        cmd.extend(["--max-iterations", str(request.max_iterations)])

    # Spawn detached so the request returns immediately. stdout/stderr go
    # to a small per-session file under the journal dir for debugging
    # alongside the structured JSONL.
    log_path = JOURNAL_DIR / f"{session_id}.driver.log"
    JOURNAL_DIR.mkdir(parents=True, exist_ok=True)
    with log_path.open("w") as fh:
        proc = subprocess.Popen(
            cmd,
            cwd=str(SCRIPTS_DIR.parent),
            stdout=fh, stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    return {
        "session_id": session_id,
        "pid": proc.pid,
        "plan_id": request.plan_id,
        "dry_run": request.dry_run,
        "max_iterations": request.max_iterations,
        "journal": f"{JOURNAL_DIR}/{session_id}.jsonl",
        "stream_url": f"/api/benchmark/driver/stream/{session_id}",
    }


@router.get("/driver/stream/{session_id}", summary="SSE stream of a driver session's journal events")
async def driver_stream(session_id: str):
    """Tail the JSONL journal for a driver session and emit each line as
    an SSE event. Closes when the session writes a `session.end` event,
    or after a 5-minute idle timeout."""
    journal = JOURNAL_DIR / f"{session_id}.jsonl"

    async def gen():
        # Wait for the journal file to appear (driver subprocess may not
        # have started writing yet). Hard cap at 30s.
        deadline = time.time() + 30
        while not journal.exists():
            if time.time() > deadline:
                yield f"event: error\ndata: {json.dumps({'error': 'journal not created'})}\n\n"
                return
            await asyncio.sleep(0.3)

        last_event_at = time.time()
        with journal.open() as fh:
            while True:
                line = fh.readline()
                if not line:
                    if time.time() - last_event_at > 300:
                        yield "event: timeout\ndata: {}\n\n"
                        return
                    # Keepalive comment to defeat proxy buffering
                    yield ": keepalive\n\n"
                    await asyncio.sleep(0.5)
                    continue
                last_event_at = time.time()
                line = line.strip()
                if not line:
                    continue
                try:
                    evt = json.loads(line)
                except json.JSONDecodeError:
                    continue
                event_type = evt.get("event") or "log"
                yield f"event: {event_type}\ndata: {json.dumps(evt)}\n\n"
                # Terminal event types — close the stream so the client
                # knows the run is done.
                if event_type in ("session.end", "snapshot.restored"):
                    # Read remaining lines (driver may write a final
                    # checkpoint event after this) before closing.
                    for tail_line in fh:
                        tail_line = tail_line.strip()
                        if not tail_line:
                            continue
                        try:
                            tail_evt = json.loads(tail_line)
                            yield f"event: {tail_evt.get('event','log')}\ndata: {json.dumps(tail_evt)}\n\n"
                        except json.JSONDecodeError:
                            pass
                    yield "event: stream.end\ndata: {}\n\n"
                    return

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


class DossierRequest(BaseModel):
    smiles: str
    target_gene: str | None = None


@router.post("/dossier", summary="Generate a 7-axis acceptance dossier for a candidate")
async def dossier(request: DossierRequest) -> dict[str, Any]:
    """Run all 7 acceptance gate axes on a SMILES and return a structured
    dossier the UI can render. Phase 7: the off-target panel is now docked
    in parallel before the gate runs so the pIC50 + selectivity axes
    compute real Vina-derived values instead of being skipped.
    """
    try:
        from app.designer.acceptance_gate import evaluate
        from app.designer.chemistry_facts import analyze
        from app.designer.off_target_panel import dock_panel
        from app.designer.platform_version import current_version

        # Early-return for bad SMILES so we don't waste 4 parallel dock
        # attempts on a molecule that RDKit can't even parse.
        try:
            from rdkit import Chem
            if Chem.MolFromSmiles(request.smiles) is None:
                return {
                    "report": {"smiles": request.smiles, "valid": False,
                               "error": "could not parse SMILES", "axes": [],
                               "axes_passed": 0, "axes_total": 0,
                               "overall_pass": False, "properties": {}},
                    "chemistry_facts": analyze(request.smiles).to_dict(),
                    "platform_version": current_version(),
                    "dock_panel": None,
                }
        except Exception:
            pass  # If RDKit not importable, fall through to the full path.

        # Dock the on-target + safety panel in parallel. Falls through to
        # skipped axes if any target lacks a structure.
        dock_results = await dock_panel(request.smiles, request.target_gene)

        report = evaluate(
            request.smiles,
            target_gene=request.target_gene,
            dock_results=dock_results,
        )
        facts = analyze(request.smiles)
        return {
            "report": report.to_dict(),
            "chemistry_facts": facts.to_dict(),
            "platform_version": current_version(),
            "dock_panel": dock_results,
        }
    except Exception as e:
        logger.warning("dossier failed: %s", e)
        raise HTTPException(500, f"dossier failed: {e}")


@router.get("/driver/journal/{session_id}", summary="Replay a driver session's journal as JSON")
async def driver_journal(session_id: str) -> dict[str, Any]:
    """Read the entire journal file as a JSON array (for replay / audit).
    Bounded to the most recent 5000 lines to keep responses sane."""
    journal = JOURNAL_DIR / f"{session_id}.jsonl"
    if not journal.exists():
        raise HTTPException(404, f"no journal at {journal}")
    events: list[dict] = []
    with journal.open() as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return {"session_id": session_id, "event_count": len(events),
            "events": events[-5000:]}
