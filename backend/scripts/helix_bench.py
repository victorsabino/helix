"""helix_bench — unified CLI for the Helix Benchmark Lab.

Single command, 9 subcommands, ONE shared schema. Both a human in a
terminal and Claude Code running headless invoke this script. Output is
either a rich human-friendly view OR newline-delimited JSON for
machine consumption — auto-detected from TTY, overridable with --json.

Subcommands:
  run         Run benchmark suite (full or filtered)
  plan        Generate improvement plan via local LLM
  run-plan    Execute a plan via the headless Claude driver
  list        List past runs / plans / versions
  show        Show details of one run/plan/version
  diff        Diff two platform versions or two runs
  watch       Tail a live run's NDJSON event stream
  status      Current active run + latest version (one-shot)
  gaps        Show coverage gaps from brain.db (plan input)

The streaming protocol is NDJSON: every long-running command writes
events to /tmp/helix/runs/{run_id}.ndjson AND emits them on stdout.
The same file is the source of truth for the (future) web UI's SSE
endpoint and for `helix bench watch`.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

# Make app.* importable from the backend root
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

BRAIN_DB = os.path.expanduser("~/brain.db")
RUNS_DIR = Path("/tmp/helix/runs")
RUNS_DIR.mkdir(parents=True, exist_ok=True)


# ─── output mode ─────────────────────────────────────────────────────────────

def is_json_mode(args) -> bool:
    if getattr(args, "json", False):
        return True
    if os.environ.get("HELIX_JSON") == "1":
        return True
    if not sys.stdout.isatty():
        return True
    return False


def emit(payload: dict, args) -> None:
    """Print one event line — JSON when piped, pretty when in a terminal."""
    if is_json_mode(args):
        print(json.dumps(payload), flush=True)
    else:
        kind = payload.get("event") or payload.get("kind") or "?"
        line = f"[{kind}] " + " ".join(
            f"{k}={v}" for k, v in payload.items() if k not in ("event", "kind")
        )
        print(line, flush=True)


# ─── box-drawing table renderer ──────────────────────────────────────────────
# Pure stdlib. Renders a {columns, rows} payload from /api/benchmark/summary
# as an aligned box-drawing table suitable for a terminal OR for Claude Code
# to parse (box-drawing chars are a reliable visual delimiter the model can
# still read). Long cells truncate with '…' to keep the width fixed.

def _truncate(s: str, width: int) -> str:
    s = str(s) if s is not None else ""
    if len(s) <= width:
        return s
    if width <= 1:
        return "…"
    return s[: width - 1] + "…"


def _pad(s: str, width: int, align: str) -> str:
    s = _truncate(s, width)
    if align == "right":
        return s.rjust(width)
    if align == "center":
        return s.center(width)
    return s.ljust(width)


def render_glance_table(columns: list[dict], rows: list[dict]) -> str:
    """Pure-stdlib box-drawing table renderer. Returns a string.
    Same contract as the frontend <SummaryTable> — both consume the same
    columns+rows shape from /api/benchmark/summary."""
    if not columns:
        return "(no columns)"
    if not rows:
        return "(no rows)"

    # Effective widths: max(declared width, actual max content width, header width)
    widths: list[int] = []
    for col in columns:
        declared = int(col.get("width") or 10)
        header_w = len(str(col["label"]))
        content_w = max((len(str(r.get(col["key"], ""))) for r in rows), default=0)
        widths.append(max(declared, header_w, min(content_w, 80)))

    # Top border
    top = "┌" + "┬".join("─" * (w + 2) for w in widths) + "┐"
    sep = "├" + "┼".join("─" * (w + 2) for w in widths) + "┤"
    bot = "└" + "┴".join("─" * (w + 2) for w in widths) + "┘"

    # Header
    header_cells = [
        " " + _pad(col["label"], w, col.get("align", "left")) + " "
        for col, w in zip(columns, widths)
    ]
    header = "│" + "│".join(header_cells) + "│"

    # Body
    body_lines: list[str] = []
    for r in rows:
        cells = [
            " " + _pad(str(r.get(col["key"], "")), w, col.get("align", "left")) + " "
            for col, w in zip(columns, widths)
        ]
        body_lines.append("│" + "│".join(cells) + "│")

    return "\n".join([top, header, sep, *body_lines, bot])


def _fetch_summary(kind: str, limit: int = 50) -> dict:
    """Same contract as the web UI: hits /api/benchmark/summary. Falls back
    to a direct SQL query if the backend is unreachable so the CLI still
    works offline."""
    import urllib.error
    import urllib.request
    try:
        req = urllib.request.Request(
            f"http://localhost:8001/api/benchmark/summary?kind={kind}&limit={limit}",
            headers={"Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read())
    except (urllib.error.URLError, TimeoutError):
        return _summary_from_sql(kind, limit)


def _summary_from_sql(kind: str, limit: int) -> dict:
    """Offline fallback — reads the views directly from brain.db."""
    view_map = {
        "runs": "helix_v_runs",
        "plans": "helix_v_plans",
        "sessions": "helix_v_sessions",
        "versions": "helix_v_versions",
    }
    order_map = {
        "runs": "full_id DESC",
        "plans": "full_id DESC",
        "sessions": "full_id DESC",
        "versions": "first_seen",
    }
    if kind not in view_map:
        return {"kind": kind, "columns": [], "rows": [], "count": 0, "returned": 0}
    con = db()
    try:
        rows = con.execute(
            f"SELECT * FROM {view_map[kind]} ORDER BY {order_map[kind]} LIMIT ?",
            (limit,),
        ).fetchall()
        total = con.execute(f"SELECT COUNT(*) FROM {view_map[kind]}").fetchone()[0]
    finally:
        con.close()
    # Rebuild columns list from the first row's keys (minimal fallback)
    if rows:
        cols = [{"key": k, "label": k, "align": "left", "width": 12}
                for k in rows[0].keys() if k != "full_id"]
    else:
        cols = []
    return {
        "kind": kind, "columns": cols,
        "rows": [{k: r[k] for k in r.keys() if k != "full_id"} for r in rows],
        "count": total, "returned": len(rows),
    }


# ─── shared schema helpers ───────────────────────────────────────────────────

def short_id() -> str:
    return uuid.uuid4().hex[:10]


def now_iso() -> str:
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"


def db() -> sqlite3.Connection:
    con = sqlite3.connect(BRAIN_DB)
    con.row_factory = sqlite3.Row
    return con


def current_version() -> str:
    from app.designer.platform_version import current_version as cv
    return cv()


# ─── subcommand: run ─────────────────────────────────────────────────────────

def cmd_run(args) -> int:
    """Run the benchmark suite. Optionally filtered by --class or --only."""
    run_id = short_id()
    log_path = RUNS_DIR / f"{run_id}.ndjson"

    cmd = [
        sys.executable,
        str(HERE / "run_benchmark_suite.py"),
        f"--max-iters={args.max_iters}",
    ]
    if args.mech_class:
        cmd.append(f"--mechanism-class={args.mech_class}")
    if args.only:
        cmd.append(f"--only={args.only}")

    emit({"event": "run.start", "run_id": run_id, "version": current_version(),
          "ts": now_iso(), "cmd": " ".join(cmd)}, args)

    # Capture suite runner output to NDJSON for replay/streaming.
    with log_path.open("w") as fh:
        # Write the start event first so file consumers see it
        fh.write(json.dumps({"event": "run.start", "run_id": run_id,
                             "ts": now_iso()}) + "\n")
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                cwd=str(HERE.parent),
                bufsize=1,
                universal_newlines=True,
            )
            for line in proc.stdout:
                line = line.rstrip()
                if not line:
                    continue
                # Parse stderr-style lines from the suite runner into events.
                ev = parse_suite_line(line, run_id)
                if ev:
                    fh.write(json.dumps(ev) + "\n")
                    fh.flush()
                    emit(ev, args)
            proc.wait()
            status = "pass" if proc.returncode == 0 else "error"
        except Exception as e:
            status = "error"
            emit({"event": "error", "run_id": run_id, "error": str(e)}, args)

        end_event = {"event": "run.end", "run_id": run_id, "status": status,
                     "ts": now_iso(), "log_path": str(log_path)}
        fh.write(json.dumps(end_event) + "\n")
        emit(end_event, args)
    return 0 if status == "pass" else 2


def parse_suite_line(line: str, run_id: str) -> dict | None:
    """Convert a stderr-style suite-runner line into a structured event."""
    line = line.strip()
    if not line:
        return None
    if line.startswith("[") and "]" in line:
        # e.g. "[kras_g12c_sotorasib] target=KRAS ref=sotorasib"
        bid = line.split("]", 1)[0][1:]
        return {"event": "benchmark.start", "run_id": run_id,
                "benchmark_id": bid, "raw": line}
    if line.startswith("  iter "):
        # e.g. "  iter 3 (methyl_to_trifluoromethyl): tan=0.184 d=+0.008 axes=3/5"
        parts = line.strip().split()
        try:
            iter_num = int(parts[1])
            move = parts[2].strip("()")
            tan = float(parts[3].split("=")[1])
            return {"event": "iter.end", "run_id": run_id,
                    "iter_num": iter_num, "move": move, "tanimoto": tan,
                    "raw": line}
        except (ValueError, IndexError):
            return {"event": "iter.log", "run_id": run_id, "raw": line}
    if line.startswith("  recorded "):
        return {"event": "benchmark.recorded", "run_id": run_id, "raw": line}
    if "AVERAGE" in line:
        return {"event": "summary", "run_id": run_id, "raw": line}
    return {"event": "log", "run_id": run_id, "raw": line}


# ─── subcommand: list ────────────────────────────────────────────────────────

def cmd_list(args) -> int:
    what = args.what
    con = db()
    try:
        if what == "runs":
            rows = con.execute(
                "SELECT id, run_date, target_gene, target_variant, "
                "reference_name, platform_version, best_tanimoto, "
                "final_axes_passed, verdict_bucket "
                "FROM helix_benchmark_runs ORDER BY id DESC LIMIT ?",
                (args.limit,),
            ).fetchall()
            data = [dict(r) for r in rows]
        elif what == "plans":
            rows = con.execute(
                "SELECT id, plan_id, created_at, source, target_class, "
                "status, hypothesis, kept FROM helix_benchmark_plans "
                "ORDER BY id DESC LIMIT ?",
                (args.limit,),
            ).fetchall()
            data = [dict(r) for r in rows]
        elif what == "versions":
            rows = con.execute(
                "SELECT platform_version, COUNT(*) AS runs, "
                "ROUND(AVG(best_tanimoto), 3) AS avg_tan, "
                "ROUND(AVG(final_axes_passed), 2) AS avg_axes "
                "FROM helix_benchmark_runs GROUP BY platform_version "
                "ORDER BY MIN(id)"
            ).fetchall()
            data = [dict(r) for r in rows]
        elif what == "sessions":
            rows = con.execute(
                "SELECT * FROM helix_driver_sessions ORDER BY id DESC LIMIT ?",
                (args.limit,),
            ).fetchall()
            data = [dict(r) for r in rows]
        else:
            print(f"unknown list target: {what}", file=sys.stderr)
            return 1
    finally:
        con.close()

    if is_json_mode(args):
        print(json.dumps({what: data}, default=str))
    else:
        if not data:
            print(f"(no {what})")
        else:
            cols = list(data[0].keys())
            widths = [max(len(c), max(len(str(r[c])) for r in data)) for c in cols]
            print("  ".join(c.ljust(w) for c, w in zip(cols, widths)))
            print("  ".join("-" * w for w in widths))
            for r in data:
                print("  ".join(str(r[c]).ljust(w) for c, w in zip(cols, widths)))
    return 0


# ─── subcommand: show ────────────────────────────────────────────────────────

def cmd_summary(args) -> int:
    """Render a canonical glance table for any kind (runs/plans/sessions/versions).

    Uses the SAME /api/benchmark/summary response shape the web UI
    consumes, so output is isomorphic across CLI + HTML + Claude Code.
    Falls back to reading brain.db directly when the backend is down.

    Default output is the box-drawing TABLE (not JSON) even when piped —
    the whole point of this command is that a Claude Code subprocess
    reads the rendered table as markdown-like text and shows it to the
    user directly. Use --json to override when you want the structured
    shape (for a downstream program that wants to re-render).
    """
    data = _fetch_summary(args.kind, limit=args.limit)
    if getattr(args, "json", False) or os.environ.get("HELIX_JSON") == "1":
        print(json.dumps(data, default=str))
        return 0
    print(f"# {args.kind} — {data['returned']}/{data['count']} rows")
    print(render_glance_table(data["columns"], data["rows"]))
    return 0


def _resolve_short_id(short_id: str) -> tuple[str, int] | None:
    """Parse a short id like R0042 → ('run', 42)."""
    prefix_map = {"R": "run", "P": "plan", "S": "session", "V": "version"}
    if not short_id or len(short_id) < 2:
        return None
    prefix = short_id[0].upper()
    kind = prefix_map.get(prefix)
    if not kind:
        return None
    try:
        return kind, int(short_id[1:])
    except ValueError:
        return None


def cmd_show(args) -> int:
    # Short-id form: helix_bench show R0042 (no `what` subarg)
    if args.what and args.what[0].upper() in ("R", "P", "S", "V") and (
        args.id is None or args.id == args.what
    ):
        resolved = _resolve_short_id(args.what)
        if resolved:
            args_what, args_id = resolved
            args.what = args_what
            args.id = str(args_id)

    if args.what == "run":
        con = db()
        try:
            run = con.execute(
                "SELECT * FROM helix_benchmark_runs WHERE id = ?",
                (args.id,),
            ).fetchone()
            if not run:
                print(f"run {args.id} not found", file=sys.stderr)
                return 1
            iters = con.execute(
                "SELECT iter_num, move_kind, move_detail, tanimoto, "
                "delta_tanimoto, axes_passed, has_warhead "
                "FROM helix_benchmark_iterations WHERE run_id = ? "
                "ORDER BY iter_num",
                (args.id,),
            ).fetchall()
            data = {"run": dict(run), "iterations": [dict(i) for i in iters]}
        finally:
            con.close()
    elif args.what == "version":
        con = db()
        try:
            rows = con.execute(
                "SELECT id, run_date, reference_name, best_tanimoto, "
                "final_axes_passed FROM helix_benchmark_runs "
                "WHERE platform_version = ? ORDER BY id",
                (args.id,),
            ).fetchall()
            data = {"version": args.id, "runs": [dict(r) for r in rows]}
        finally:
            con.close()
    else:
        print(f"unknown show target: {args.what}", file=sys.stderr)
        return 1

    print(json.dumps(data, indent=2 if not is_json_mode(args) else None, default=str))
    return 0


# ─── subcommand: status ──────────────────────────────────────────────────────

def cmd_status(args) -> int:
    con = db()
    try:
        active = con.execute(
            "SELECT id, started_at, status FROM helix_driver_sessions "
            "WHERE status = 'running' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        latest_run = con.execute(
            "SELECT id, run_date, best_tanimoto, platform_version "
            "FROM helix_benchmark_runs ORDER BY id DESC LIMIT 1"
        ).fetchone()
    finally:
        con.close()

    payload = {
        "version": current_version(),
        "active_session": dict(active) if active else None,
        "latest_run": dict(latest_run) if latest_run else None,
        "idle": active is None,
        "ts": now_iso(),
    }
    if is_json_mode(args):
        print(json.dumps(payload, default=str))
    else:
        print(f"version: {payload['version']}")
        print(f"idle:    {payload['idle']}")
        if payload["latest_run"]:
            r = payload["latest_run"]
            print(f"latest:  run #{r['id']}  best_tan={r['best_tanimoto']:.3f}")
        if payload["active_session"]:
            print(f"active:  session {payload['active_session']['id']}")
    return 0 if payload["idle"] else 1


# ─── subcommand: gaps ────────────────────────────────────────────────────────

def cmd_gaps(args) -> int:
    """Identify which mechanism classes are underperforming on the latest version."""
    con = db()
    try:
        latest_pv = con.execute(
            "SELECT platform_version FROM helix_benchmark_runs "
            "ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if not latest_pv:
            print(json.dumps({"gaps": []}))
            return 0
        pv = latest_pv["platform_version"]
        # Per-class avg + min, only the most recent run per benchmark
        rows = con.execute("""
            WITH latest AS (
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
              ROUND(AVG(final_axes_passed), 2) AS avg_axes
            FROM latest WHERE rn = 1 AND notes LIKE '%mechanism_class=%'
            GROUP BY mech_class ORDER BY avg_tan ASC
        """, (pv,)).fetchall()
    finally:
        con.close()

    gaps = [dict(r) for r in rows]
    payload = {"version": pv, "gaps": gaps}
    if is_json_mode(args):
        print(json.dumps(payload, default=str))
    else:
        print(f"# gaps for {pv}")
        print(f"{'class':25} {'n':>4} {'avg_tan':>9} {'min_tan':>9} {'avg_axes':>9}")
        for g in gaps:
            print(f"{g['mech_class']:25} {g['n']:>4} {g['avg_tan']:>9} "
                  f"{g['min_tan']:>9} {g['avg_axes']:>9}")
    return 0


# ─── subcommand: plan ────────────────────────────────────────────────────────

def cmd_plan(args) -> int:
    """Generate an improvement plan. Lightweight: pick the worst class from
    `gaps`, render a one-paragraph hypothesis, store as a row.

    The plan is intentionally a hypothesis, not yet code. Execution happens
    via `run-plan` which hands the plan to the headless Claude driver.

    Honors the HELIX_AVOID_CLASSES env var (comma-separated mech_class
    names) so the multi-iteration loop driver can suppress classes that
    have been recently attempted and reverted. This is the recent_attempts
    memory the loop uses to avoid retrying the same broken hypothesis.
    """
    avoid = {
        c.strip() for c in (os.environ.get("HELIX_AVOID_CLASSES") or "").split(",")
        if c.strip()
    }
    con = db()
    try:
        rows = con.execute("""
            WITH latest AS (
              SELECT *,
                     ROW_NUMBER() OVER (PARTITION BY reference_name
                                        ORDER BY id DESC) AS rn
              FROM helix_benchmark_runs
            )
            SELECT
              substr(notes, instr(notes, 'mechanism_class=') + 16) AS mech_class,
              COUNT(*) AS n,
              AVG(best_tanimoto) AS avg_tan,
              MIN(best_tanimoto) AS min_tan
            FROM latest WHERE rn = 1 AND notes LIKE '%mechanism_class=%'
            GROUP BY mech_class ORDER BY avg_tan ASC
        """).fetchall()
    finally:
        con.close()

    if not rows:
        print("no benchmark data — run `helix bench run` first", file=sys.stderr)
        return 1

    # Pick the worst class that's NOT in the avoid set.
    pick = None
    for r in rows:
        if r["mech_class"] not in avoid:
            pick = r
            break
    if pick is None:
        # Every class was filtered out — emit empty plan_id so the loop
        # driver knows to stop gracefully.
        payload = {"plan_id": None, "reason": "all_classes_avoided",
                   "avoided": sorted(avoid)}
        if is_json_mode(args):
            print(json.dumps(payload))
        else:
            print(f"all classes are in the avoid set: {sorted(avoid)}")
        return 0
    target_class = pick["mech_class"]
    avg_tan = pick["avg_tan"]
    plan_id = "plan_" + short_id()
    hypothesis = (
        f"The {target_class} mechanism class has the lowest average best-Tanimoto "
        f"({avg_tan:.3f}) on the current platform. The platform's transform library "
        f"likely lacks moves specific to that pharmacology class. Add 2-3 generic "
        f"transforms appropriate to {target_class} and re-run the suite."
    )

    con = db()
    try:
        con.execute("""
            INSERT INTO helix_benchmark_plans
            (plan_id, created_at, source, target_class, baseline_score,
             hypothesis, status)
            VALUES (?, ?, ?, ?, ?, ?, 'pending')
        """, (plan_id, now_iso(),
              "claude" if os.environ.get("HELIX_VIA_CLAUDE") else "human",
              target_class, avg_tan, hypothesis))
        con.commit()
    finally:
        con.close()

    payload = {
        "plan_id": plan_id,
        "target_class": target_class,
        "baseline_score": round(avg_tan, 3),
        "hypothesis": hypothesis,
        "status": "pending",
    }
    if is_json_mode(args):
        print(json.dumps(payload))
    else:
        print(f"plan_id:       {plan_id}")
        print(f"target_class:  {target_class}")
        print(f"baseline:      {avg_tan:.3f}")
        print(f"hypothesis:    {hypothesis}")
        print(f"status:        pending")
        print(f"\nnext: helix_bench.py run-plan --plan-id {plan_id}")
    return 0


# ─── subcommand: run-plan ────────────────────────────────────────────────────

def cmd_run_plan(args) -> int:
    """Execute a plan via the headless Claude driver.

    Shells out to helix_driver.py. Forwards --max-iterations so the
    multi-iter plan→implement→measure→re-plan loop can be driven from
    the CLI as well as from the web UI.
    """
    con = db()
    try:
        plan = con.execute(
            "SELECT * FROM helix_benchmark_plans WHERE plan_id = ?",
            (args.plan_id,),
        ).fetchone()
        if not plan:
            print(f"plan {args.plan_id} not found", file=sys.stderr)
            return 1
    finally:
        con.close()

    driver = HERE / "helix_driver.py"
    if not driver.exists():
        print(f"driver script missing at {driver}", file=sys.stderr)
        return 1

    cmd = [sys.executable, str(driver), "--plan-id", args.plan_id]
    if args.dry_run:
        cmd.append("--dry-run")
    if args.max_iterations and args.max_iterations > 1:
        cmd.extend(["--max-iterations", str(args.max_iterations)])
    emit({"event": "driver.spawn", "plan_id": args.plan_id,
          "max_iterations": args.max_iterations, "cmd": " ".join(cmd)}, args)
    proc = subprocess.run(cmd, cwd=str(HERE.parent))
    return proc.returncode


# ─── subcommand: watch ───────────────────────────────────────────────────────

def cmd_watch(args) -> int:
    """Tail an in-progress run's NDJSON event log."""
    log_path = RUNS_DIR / f"{args.run_id}.ndjson"
    if not log_path.exists():
        print(f"no log at {log_path}", file=sys.stderr)
        return 1
    # Simple tail-follow loop. Stops on `run.end`.
    with log_path.open() as fh:
        while True:
            line = fh.readline()
            if not line:
                time.sleep(0.2)
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            emit(ev, args)
            if ev.get("event") == "run.end":
                return 0


# ─── subcommand: diff ────────────────────────────────────────────────────────

def cmd_diff(args) -> int:
    """Show per-target Tanimoto delta between two platform versions."""
    con = db()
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
        """, (args.from_version, args.to_version)).fetchall()
    finally:
        con.close()

    rows_d = [dict(r) for r in rows]
    payload = {"from_version": args.from_version,
               "to_version": args.to_version,
               "rows": rows_d}
    if is_json_mode(args):
        print(json.dumps(payload, default=str))
    else:
        print(f"# {args.from_version}  →  {args.to_version}")
        print(f"{'drug':16} {'from':>8} {'to':>8} {'delta':>8}")
        for r in rows_d:
            print(f"{r['drug']:16} {r['from_tan']:>8} {r['to_tan']:>8} {r['delta']:>+8}")
    return 0


# ─── argument parser ─────────────────────────────────────────────────────────

def main():
    p = argparse.ArgumentParser(prog="helix-bench")
    p.add_argument("--json", action="store_true", help="Force JSON output")
    sub = p.add_subparsers(dest="cmd")

    p_run = sub.add_parser("run", help="Run benchmark suite")
    p_run.add_argument("--max-iters", type=int, default=6)
    p_run.add_argument("--mech-class", help="Filter by mechanism class")
    p_run.add_argument("--only", help="Run only one benchmark by id")
    p_run.set_defaults(func=cmd_run)

    p_list = sub.add_parser("list", help="List runs / plans / versions / sessions")
    p_list.add_argument("what", choices=["runs", "plans", "versions", "sessions"])
    p_list.add_argument("--limit", type=int, default=20)
    p_list.set_defaults(func=cmd_list)

    p_show = sub.add_parser("show", help="Show details of a row (R/P/S/V#### short id or legacy 'run <id>')")
    p_show.add_argument("what", help="Short id (R0042, V0003...) OR one of 'run'/'version'")
    p_show.add_argument("id", nargs="?", default=None)
    p_show.set_defaults(func=cmd_show)

    p_summary = sub.add_parser("summary", help="Render a canonical glance table (runs/plans/sessions/versions)")
    p_summary.add_argument("kind", choices=["runs", "plans", "sessions", "versions"])
    p_summary.add_argument("--limit", type=int, default=20)
    p_summary.set_defaults(func=cmd_summary)

    p_status = sub.add_parser("status", help="Current state")
    p_status.set_defaults(func=cmd_status)

    p_gaps = sub.add_parser("gaps", help="Show per-class gaps from latest version")
    p_gaps.set_defaults(func=cmd_gaps)

    p_plan = sub.add_parser("plan", help="Generate an improvement plan")
    p_plan.set_defaults(func=cmd_plan)

    p_runp = sub.add_parser("run-plan", help="Execute a plan via headless Claude")
    p_runp.add_argument("--plan-id", required=True)
    p_runp.add_argument("--dry-run", action="store_true")
    p_runp.add_argument("--max-iterations", type=int, default=1,
                        help="Chain plan→implement→measure→re-plan N times")
    p_runp.set_defaults(func=cmd_run_plan)

    p_watch = sub.add_parser("watch", help="Tail a live run")
    p_watch.add_argument("run_id")
    p_watch.set_defaults(func=cmd_watch)

    p_diff = sub.add_parser("diff", help="Diff two platform versions")
    p_diff.add_argument("from_version")
    p_diff.add_argument("to_version")
    p_diff.set_defaults(func=cmd_diff)

    args = p.parse_args()
    if not args.cmd:
        p.print_help()
        sys.exit(0)
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
