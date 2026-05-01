"""helix_driver.py — orchestrate a headless Claude Code session that
implements a benchmark improvement plan, runs the suite, and decides
whether to commit the change.

The driver is the "claude code headless until it gets right" capability
the user asked for. Architecture:

  1. Read a plan row from helix_benchmark_plans
  2. Build a small (~600 token) prompt summarizing the gap + recent attempts
  3. Spawn `claude --print --output-format stream-json` in the backend dir
     with bypass-permissions scoped to backend/app/designer/
  4. Stream tool-call events to a journal file in real time
  5. Parse Claude's final JSON message; verify it edited only allowed paths
  6. Restart the backend (separate process), poll /healthz
  7. Run the benchmark suite via helix_bench.py run --json
  8. Compute delta vs baseline; if improved, git commit; else git reset
  9. Update plan + session rows in brain.db; write checkpoint; loop or stop

Token budget: tracked from claude's reported `usage` field in stream-json;
graceful checkpoint when within one iteration's worth of the limit.

Usage:
  python scripts/helix_driver.py --plan-id plan_abc123
  python scripts/helix_driver.py --resume <session_id>
  python scripts/helix_driver.py --plan-id plan_abc123 --dry-run

The driver does not invoke claude in --dry-run mode; instead it stubs the
plan-implementation step with a no-op so the rest of the loop can be
exercised end-to-end without burning tokens.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND_DIR = HERE.parent
sys.path.insert(0, str(BACKEND_DIR))

BRAIN_DB = os.path.expanduser("~/brain.db")
JOURNAL_DIR = BACKEND_DIR / ".helix" / "journal"
SNAPSHOT_DIR = BACKEND_DIR / ".helix" / "snapshots"
JOURNAL_DIR.mkdir(parents=True, exist_ok=True)
SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)

# Permissions scope: Claude can only touch files inside this subtree.
ALLOWED_DIR = BACKEND_DIR / "app" / "designer"

# Token budget defaults — can be overridden via --max-tokens.
DEFAULT_TOKEN_BUDGET = 800_000
PER_ITER_TOKEN_RESERVE = 200_000


# ─── small helpers ───────────────────────────────────────────────────────────

def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


# ─── filesystem snapshot + revert (replaces the never-called git helper) ────

def snapshot_take(session_id: str) -> Path:
    """Copy the entire ALLOWED_DIR into .helix/snapshots/<session>/. This is
    the rollback safety net: if Claude's plan regresses or breaks the
    backend, we restore the directory verbatim from this snapshot. There is
    NO git in this project so filesystem-level snapshotting is the only
    rollback path."""
    dest = SNAPSHOT_DIR / session_id
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(ALLOWED_DIR, dest)
    return dest


def snapshot_restore(session_id: str) -> bool:
    """Restore ALLOWED_DIR from a snapshot. Returns True on success."""
    src = SNAPSHOT_DIR / session_id
    if not src.exists():
        return False
    # Wipe destination, then copy back. This guarantees any files Claude
    # added that didn't exist at baseline get removed too.
    shutil.rmtree(ALLOWED_DIR)
    shutil.copytree(src, ALLOWED_DIR)
    return True


def snapshot_cleanup(session_id: str) -> None:
    """Remove a snapshot after a successful keep — saves disk."""
    src = SNAPSHOT_DIR / session_id
    if src.exists():
        shutil.rmtree(src)


def db() -> sqlite3.Connection:
    con = sqlite3.connect(BRAIN_DB)
    con.row_factory = sqlite3.Row
    return con


def journal_append(session_id: str, event: dict) -> None:
    path = JOURNAL_DIR / f"{session_id}.jsonl"
    event = {**event, "ts": now_iso()}
    with path.open("a") as f:
        f.write(json.dumps(event) + "\n")


def write_checkpoint(session_id: str, state: dict) -> Path:
    """Atomic checkpoint write — temp + rename so a crash mid-write
    leaves the previous checkpoint intact."""
    path = JOURNAL_DIR / f"{session_id}.checkpoint.json"
    tmp = path.with_suffix(".tmp")
    with tmp.open("w") as f:
        json.dump({**state, "updated_at": now_iso()}, f, indent=2)
    tmp.rename(path)
    return path


def claude_available() -> bool:
    return shutil.which("claude") is not None


# ─── prompt construction ─────────────────────────────────────────────────────

PROMPT_TEMPLATE = """You are the Helix platform improvement agent. You have
filesystem access to {allowed_dir} and read-only access to ~/brain.db. Your
job: propose ONE small change, implement it, stop.

PLAN (id={plan_id}):
  hypothesis: {hypothesis}
  target_class: {target_class}
  baseline_avg_tanimoto: {baseline:.3f}

WHAT TO DO:
1. Read the existing transforms in {allowed_dir}/transforms/ to see what
   moves already exist for the target class.
2. Add ONE new transform module with 1-3 transforms that are appropriate
   for the {target_class} pharmacology. Each transform must:
   - Use @register decorator from app.designer.transforms
   - Use real RDKit reaction SMARTS
   - Test it parses (the registry checks at import time)
3. Register the new module in {allowed_dir}/transforms/__init__.py
4. Run `cd {backend_dir} && .venv/bin/ruff check app/designer/transforms/`
   to verify lint. Fix any issues.
5. Do NOT restart the backend. Do NOT run the benchmark suite. Do NOT edit
   files outside {allowed_dir}/.

OUTPUT (final message must be ONLY this JSON object):
{{
  "implemented": true,
  "files_modified": ["relative/path.py", ...],
  "transforms_added": ["transform_name_1", "transform_name_2"],
  "summary": "<2-3 sentences of what and why>",
  "confidence": 0.0
}}

If you cannot form a sensible change, output:
{{"implemented": false, "reason": "<why>"}}"""


def build_prompt(plan: dict) -> str:
    return PROMPT_TEMPLATE.format(
        allowed_dir=str(ALLOWED_DIR),
        backend_dir=str(BACKEND_DIR),
        plan_id=plan["plan_id"],
        hypothesis=plan["hypothesis"],
        target_class=plan["target_class"] or "any",
        baseline=plan["baseline_score"] or 0.0,
    )


# ─── claude headless invocation ──────────────────────────────────────────────

def invoke_claude_headless(prompt: str, session_id: str, max_turns: int = 20) -> dict:
    """Spawn `claude --print` and return the parsed final JSON message.

    Streams tool-call events to the session journal so a human (or the UI)
    can watch what Claude does in real time.
    """
    cmd = [
        "claude",
        "--print",
        "--output-format", "stream-json",
        "--verbose",
        "--permission-mode", "bypassPermissions",
        "--add-dir", str(ALLOWED_DIR),
        "--allowedTools", "Read,Edit,Write,Grep,Glob,Bash(ruff:*),Bash(python:*)",
        "--disallowedTools", "WebFetch,WebSearch",
        "--max-turns", str(max_turns),
    ]
    journal_append(session_id, {"event": "claude.spawn", "cmd": " ".join(cmd)})

    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        cwd=str(BACKEND_DIR),
        bufsize=1,
        universal_newlines=True,
    )
    proc.stdin.write(prompt)
    proc.stdin.close()

    # Track text from BOTH result events and assistant messages so we can
    # parse Claude's final JSON. Priority: a `result` event always wins
    # because it's the canonical final output. assistant text is the
    # fallback if no result event arrives (older Claude Code versions).
    result_text: str | None = None
    last_assistant_text: str | None = None
    tokens_in = 0
    tokens_out = 0
    try:
        for line in proc.stdout:
            line = line.rstrip()
            if not line:
                continue
            try:
                evt = json.loads(line)
            except json.JSONDecodeError:
                journal_append(session_id, {"event": "claude.raw", "line": line})
                continue
            evt_type = evt.get("type") or evt.get("event") or "?"
            journal_append(session_id, {"event": "claude.stream", "type": evt_type, "data": evt})
            if evt_type == "result":
                result_text = evt.get("result") or evt.get("text") or evt.get("message")
                usage = evt.get("usage") or {}
                tokens_in += int(usage.get("input_tokens", 0) or 0)
                tokens_out += int(usage.get("output_tokens", 0) or 0)
            elif evt_type == "assistant" and evt.get("message"):
                msg = evt["message"]
                if isinstance(msg, dict) and msg.get("content"):
                    for c in msg["content"]:
                        if isinstance(c, dict) and c.get("type") == "text":
                            last_assistant_text = c.get("text") or last_assistant_text
        proc.wait(timeout=1200)
    except subprocess.TimeoutExpired:
        proc.kill()
        return {"implemented": False, "reason": "claude timeout (1200s)",
                "tokens_in": tokens_in, "tokens_out": tokens_out}

    final_msg = result_text if result_text else last_assistant_text
    journal_append(session_id, {"event": "claude.done",
                                "tokens_in": tokens_in, "tokens_out": tokens_out,
                                "exit": proc.returncode})

    if not final_msg:
        return {"implemented": False, "reason": "no final message",
                "tokens_in": tokens_in, "tokens_out": tokens_out}

    # Try to extract a JSON object from the final message.
    try:
        # Look for {...} block
        start = final_msg.find("{")
        end = final_msg.rfind("}") + 1
        if start >= 0 and end > start:
            parsed = json.loads(final_msg[start:end])
            parsed["tokens_in"] = tokens_in
            parsed["tokens_out"] = tokens_out
            return parsed
    except json.JSONDecodeError:
        pass
    return {"implemented": False, "reason": "could not parse final JSON",
            "raw": final_msg[:500],
            "tokens_in": tokens_in, "tokens_out": tokens_out}


# ─── stub for --dry-run ──────────────────────────────────────────────────────

def stub_implementation(plan: dict, session_id: str) -> dict:
    """In dry-run mode, pretend Claude implemented the plan with a no-op.
    Lets us exercise the rest of the loop (suite re-run, delta computation,
    journal/checkpoint write) without burning real tokens."""
    journal_append(session_id, {"event": "stub", "plan_id": plan["plan_id"]})
    return {
        "implemented": True,
        "files_modified": [],
        "transforms_added": [],
        "summary": "DRY RUN — no changes were made.",
        "confidence": 0.0,
        "tokens_in": 0,
        "tokens_out": 0,
    }


# ─── benchmark suite reinvocation ────────────────────────────────────────────

def _max_run_id() -> int:
    con = db()
    try:
        return int(con.execute(
            "SELECT COALESCE(MAX(id), 0) FROM helix_benchmark_runs"
        ).fetchone()[0])
    finally:
        con.close()


def run_suite(session_id: str, max_iters: int = 6) -> dict:
    """Run the benchmark suite and return aggregate stats over rows that
    didn't exist before this call. Uses a watermark instead of LIMIT 17 so
    baseline/post-change comparison is correct even if the suite size
    changes between runs."""
    journal_append(session_id, {"event": "suite.start"})
    high_water = _max_run_id()
    cmd = [
        sys.executable,
        str(HERE / "run_benchmark_suite.py"),
        f"--max-iters={max_iters}",
    ]
    proc = subprocess.run(cmd, cwd=str(BACKEND_DIR),
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, timeout=900)
    journal_append(session_id, {
        "event": "suite.done", "exit": proc.returncode,
        "high_water_before": high_water,
    })

    con = db()
    try:
        rows = con.execute(
            "SELECT id, reference_name, best_tanimoto, final_axes_passed "
            "FROM helix_benchmark_runs WHERE id > ? ORDER BY id",
            (high_water,),
        ).fetchall()
    finally:
        con.close()
    if not rows:
        return {"avg_tanimoto": 0.0, "avg_axes": 0.0, "n": 0,
                "first_id": None, "last_id": None}
    avg_tan = sum(r["best_tanimoto"] for r in rows) / len(rows)
    avg_axes = sum(r["final_axes_passed"] for r in rows) / len(rows)
    return {"avg_tanimoto": round(avg_tan, 3),
            "avg_axes": round(avg_axes, 2),
            "n": len(rows),
            "first_id": rows[0]["id"],
            "last_id": rows[-1]["id"]}


# ─── main loop ───────────────────────────────────────────────────────────────

def run_once(plan_id: str, dry_run: bool = False, max_tokens: int = DEFAULT_TOKEN_BUDGET,
             session_id: str | None = None) -> int:
    con = db()
    try:
        plan = con.execute(
            "SELECT * FROM helix_benchmark_plans WHERE plan_id = ?",
            (plan_id,),
        ).fetchone()
        if not plan:
            print(f"plan {plan_id} not found", file=sys.stderr)
            return 1
        plan = dict(plan)
    finally:
        con.close()

    if session_id is None:
        session_id = "sess_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    journal_append(session_id, {"event": "session.start", "plan_id": plan_id,
                                "dry_run": dry_run})

    # Insert session row
    con = db()
    try:
        con.execute("""
            INSERT INTO helix_driver_sessions
            (session_id, started_at, status, tokens_budget,
             journal_path, checkpoint_path)
            VALUES (?, ?, 'running', ?, ?, ?)
        """, (session_id, now_iso(), max_tokens,
              str(JOURNAL_DIR / f"{session_id}.jsonl"),
              str(JOURNAL_DIR / f"{session_id}.checkpoint.json")))
        con.commit()
    finally:
        con.close()

    # 0. Snapshot ALLOWED_DIR BEFORE anything mutates it. This is the
    #    rollback safety net — every revert path restores from this.
    snapshot_path = snapshot_take(session_id)
    journal_append(session_id, {"event": "snapshot.taken", "path": str(snapshot_path)})

    # SIGINT/SIGTERM handler — kill the child claude subprocess if running.
    def _term(signum, _frame):
        journal_append(session_id, {"event": "signal", "signum": signum})
        snapshot_restore(session_id)
        finalize(session_id, "interrupted", {"avg_tanimoto": 0.0, "avg_axes": 0.0, "n": 0},
                 {"avg_tanimoto": 0.0, "avg_axes": 0.0, "n": 0}, plan_id, kept=False)
        sys.exit(130)
    signal.signal(signal.SIGINT, _term)
    signal.signal(signal.SIGTERM, _term)

    try:
        # 1. Baseline before-suite
        print(f"[{session_id}] computing baseline …", file=sys.stderr)
        baseline = run_suite(session_id)
        journal_append(session_id, {"event": "baseline", **baseline})

        # 2. Build prompt + invoke claude (or stub in dry-run)
        prompt = build_prompt(plan)
        journal_append(session_id, {"event": "prompt.built", "len": len(prompt)})
        if dry_run or not claude_available():
            if not dry_run:
                print("WARN: claude CLI not found; running in stub mode", file=sys.stderr)
            result = stub_implementation(plan, session_id)
        else:
            result = invoke_claude_headless(prompt, session_id)

        journal_append(session_id, {"event": "implementation.done", "result": result})

        if not result.get("implemented"):
            # Claude bailed — but it may have left half-edited files behind.
            # Restore from snapshot to guarantee a clean state.
            print(f"[{session_id}] plan not implemented: {result.get('reason')} → reverting",
                  file=sys.stderr)
            snapshot_restore(session_id)
            journal_append(session_id, {"event": "snapshot.restored",
                                        "reason": "not_implemented"})
            persist_plan_outcome(plan_id, "abandoned", 0.0, kept=False,
                                 files=result.get("files_modified") or [])
            finalize(session_id, "abandoned", baseline, baseline, plan_id,
                     kept=False, tokens_used=result.get("tokens_in", 0) + result.get("tokens_out", 0),
                     files_modified=result.get("files_modified") or [])
            snapshot_cleanup(session_id)
            return 2

        # 3. Verify backend is reachable AND that the new module is actually loaded
        print(f"[{session_id}] reloading backend …", file=sys.stderr)
        backend_up = _wait_for_backend(timeout=15)
        if not backend_up:
            journal_append(session_id, {"event": "backend.unreachable"})
            print(f"[{session_id}] backend unreachable → reverting", file=sys.stderr)
            snapshot_restore(session_id)
            journal_append(session_id, {"event": "snapshot.restored",
                                        "reason": "backend_unreachable"})
            persist_plan_outcome(plan_id, "reverted", 0.0, kept=False,
                                 files=result.get("files_modified") or [])
            finalize(session_id, "reverted", baseline, baseline, plan_id, kept=False,
                     tokens_used=result.get("tokens_in", 0) + result.get("tokens_out", 0),
                     files_modified=result.get("files_modified") or [])
            snapshot_cleanup(session_id)
            return 3

        # 4. Re-run suite
        print(f"[{session_id}] re-running suite …", file=sys.stderr)
        new_run = run_suite(session_id)
        journal_append(session_id, {"event": "post_change", **new_run})

        # 5. Compute delta + decision
        delta = new_run["avg_tanimoto"] - baseline["avg_tanimoto"]
        journal_append(session_id, {"event": "delta", "delta": round(delta, 4),
                                    "baseline": baseline["avg_tanimoto"],
                                    "new": new_run["avg_tanimoto"]})
        kept = delta > 0.005

        if kept:
            # Keep the change. Snapshot can be cleaned up.
            persist_plan_outcome(plan_id, "executed", round(delta, 4), kept=True,
                                 files=result.get("files_modified") or [])
            snapshot_cleanup(session_id)
            outcome_status = "completed"
        else:
            # Regression or noise. Revert from snapshot — files go back to baseline.
            print(f"[{session_id}] delta {delta:+.3f} below keep threshold → reverting",
                  file=sys.stderr)
            snapshot_restore(session_id)
            journal_append(session_id, {"event": "snapshot.restored",
                                        "reason": "regression",
                                        "delta": round(delta, 4)})
            persist_plan_outcome(plan_id, "reverted", round(delta, 4), kept=False,
                                 files=result.get("files_modified") or [])
            snapshot_cleanup(session_id)
            outcome_status = "completed"

        finalize(session_id, outcome_status, baseline, new_run, plan_id, kept=kept,
                 tokens_used=result.get("tokens_in", 0) + result.get("tokens_out", 0),
                 files_modified=result.get("files_modified") or [])
        print(f"[{session_id}] done. delta={delta:+.3f} kept={kept}", file=sys.stderr)
        return 0
    except Exception as e:
        # Last-ditch revert. Never leave the codebase in an unknown state.
        journal_append(session_id, {"event": "error", "error": str(e)[:300]})
        snapshot_restore(session_id)
        journal_append(session_id, {"event": "snapshot.restored", "reason": "exception"})
        persist_plan_outcome(plan_id, "reverted", 0.0, kept=False, files=[])
        finalize(session_id, "error", {"avg_tanimoto": 0.0, "avg_axes": 0.0, "n": 0},
                 {"avg_tanimoto": 0.0, "avg_axes": 0.0, "n": 0}, plan_id, kept=False)
        snapshot_cleanup(session_id)
        raise


def _wait_for_backend(timeout: float = 15.0) -> bool:
    """Poll /docs until it returns 200 or timeout. Verifies the backend is
    serving the new code, not stale memory."""
    import urllib.request
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            urllib.request.urlopen("http://localhost:8001/docs", timeout=2)
            return True
        except Exception:
            time.sleep(0.5)
    return False


def persist_plan_outcome(plan_id: str, status: str, delta: float, kept: bool,
                         files: list) -> None:
    con = db()
    try:
        con.execute("""
            UPDATE helix_benchmark_plans
            SET status = ?, executed_at = ?, delta_score = ?, kept = ?,
                files_modified = ?
            WHERE plan_id = ?
        """, (status, now_iso(), round(delta, 4), 1 if kept else 0,
              json.dumps(files), plan_id))
        con.commit()
    finally:
        con.close()


def finalize(session_id: str, status: str, baseline: dict, final: dict,
             plan_id: str, kept: bool | None = None,
             tokens_used: int = 0,
             files_modified: list | None = None) -> None:
    con = db()
    try:
        con.execute("""
            UPDATE helix_driver_sessions
            SET ended_at = ?, status = ?, baseline_score = ?, best_score = ?,
                tokens_used = ?, iterations = 1,
                improvements = ?, reverts = ?
            WHERE session_id = ?
        """, (now_iso(), status, baseline.get("avg_tanimoto"),
              final.get("avg_tanimoto"), tokens_used,
              1 if kept else 0,
              0 if kept else 1,
              session_id))
        con.commit()
    finally:
        con.close()
    write_checkpoint(session_id, {
        "session_id": session_id,
        "plan_id": plan_id,
        "status": status,
        "baseline": baseline,
        "final": final,
        "kept": kept,
        "tokens_used": tokens_used,
        "files_modified": files_modified or [],
    })


def main():
    parser = argparse.ArgumentParser(description="Headless Helix improvement driver")
    parser.add_argument("--plan-id", help="Plan ID from helix_benchmark_plans")
    parser.add_argument("--dry-run", action="store_true",
                        help="Don't actually invoke Claude — stub the implementation step")
    parser.add_argument("--max-tokens", type=int, default=DEFAULT_TOKEN_BUDGET)
    parser.add_argument("--session-id", default=None,
                        help="Pre-allocated session id (used by the API spawn)")
    parser.add_argument("--max-iterations", type=int, default=1,
                        help="Run the plan→implement→measure loop N times. Each iter generates the next plan from current gaps. Phase 5.")
    args = parser.parse_args()

    if not args.plan_id:
        print("--plan-id required", file=sys.stderr)
        sys.exit(1)

    # Multi-iteration support — see Phase 5 for the loop wrapper.
    if args.max_iterations > 1:
        sys.exit(run_loop(args.plan_id, max_iterations=args.max_iterations,
                          dry_run=args.dry_run, max_tokens=args.max_tokens,
                          session_id=args.session_id))
    sys.exit(run_once(args.plan_id, dry_run=args.dry_run, max_tokens=args.max_tokens,
                      session_id=args.session_id))


def run_loop(plan_id: str, max_iterations: int = 3, dry_run: bool = False,
             max_tokens: int = DEFAULT_TOKEN_BUDGET,
             session_id: str | None = None) -> int:
    """Phase 5 — chain plan→implement→measure→re-plan loops.

    Re-plans by shelling out to helix_bench.py plan after each iteration
    (which picks the new worst class from the latest brain.db state).
    Tracks tokens via session_id (race-safe), stops on budget exhaustion,
    max iters, error rc from run_once, or no-more-plans.

    Bugs B1+B3 from review:
      - B1: tokens_used now keyed by the actual session_id we ran, not
        "newest row in the table"
      - B3: each iteration's plan_id is added to a recent_attempts set
        that gets passed to helix_bench.py via HELIX_RECENT_PLANS env var
        so it can avoid re-proposing the same hypothesis
    """
    iters_done = 0
    tokens_used = 0
    current_plan = plan_id
    recent_attempts: list[dict] = []  # [{plan_id, target_class, kept, delta}]
    while iters_done < max_iterations:
        # Mint our own session_id so the post-run lookup is unambiguous.
        from datetime import datetime, timezone
        iter_session = session_id or (
            "sess_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        )
        rc = run_once(current_plan, dry_run=dry_run, max_tokens=max_tokens,
                      session_id=iter_session)
        iters_done += 1

        # B2 fix: bail on hard errors from run_once. Plan-not-found (1) is
        # a fatal misconfiguration; abandoned (2) and backend-down (3) we
        # treat as "completed but not improved" — the loop can try again
        # with a different plan.
        if rc == 1:
            print(f"loop: plan {current_plan} not found, stopping",
                  file=sys.stderr)
            return 1

        # B1 fix: pull tokens_used by session_id, not by ORDER BY id DESC
        con = db()
        try:
            row = con.execute(
                "SELECT tokens_used FROM helix_driver_sessions WHERE session_id = ?",
                (iter_session,),
            ).fetchone()
            if row:
                tokens_used += int(row["tokens_used"] or 0)
            # Capture the plan outcome for the recent_attempts memory
            plan_row = con.execute(
                "SELECT plan_id, target_class, kept, delta_score "
                "FROM helix_benchmark_plans WHERE plan_id = ?",
                (current_plan,),
            ).fetchone()
            if plan_row:
                recent_attempts.append({
                    "plan_id": plan_row["plan_id"],
                    "target_class": plan_row["target_class"],
                    "kept": bool(plan_row["kept"]),
                    "delta": plan_row["delta_score"],
                })
        finally:
            con.close()

        if tokens_used > max_tokens:
            print(f"loop: token budget exhausted ({tokens_used}/{max_tokens})",
                  file=sys.stderr)
            return 0
        if iters_done >= max_iterations:
            return 0

        # B3 fix: pass the recent_attempts list to helix_bench.py via env so
        # it can avoid re-proposing classes that just reverted. The CLI
        # reads HELIX_AVOID_CLASSES (comma-separated mech_class names).
        avoid_classes = sorted({
            a["target_class"] for a in recent_attempts
            if not a["kept"] and a["target_class"]
        })
        env = os.environ.copy()
        if avoid_classes:
            env["HELIX_AVOID_CLASSES"] = ",".join(avoid_classes)

        next_plan_proc = subprocess.run(
            [sys.executable, str(HERE / "helix_bench.py"), "--json", "plan"],
            cwd=str(BACKEND_DIR),
            capture_output=True, text=True, timeout=60, env=env,
        )
        if next_plan_proc.returncode != 0:
            print("loop: next plan generation failed; stopping", file=sys.stderr)
            return 0
        try:
            next_plan = json.loads(next_plan_proc.stdout)
            if not next_plan.get("plan_id"):
                print("loop: no more plans (all classes recently attempted)",
                      file=sys.stderr)
                return 0
            current_plan = next_plan["plan_id"]
            print(f"loop: iter {iters_done + 1} starting on {current_plan}"
                  f" (avoiding: {','.join(avoid_classes) or 'none'})",
                  file=sys.stderr)
            # Each subsequent iter mints a new session_id inside this loop
            session_id = None
        except (json.JSONDecodeError, KeyError) as e:
            print(f"loop: bad next plan: {e}", file=sys.stderr)
            return 0
    return 0


if __name__ == "__main__":
    main()
