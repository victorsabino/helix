"""Record a Helix benchmark run into ~/brain.db.

Reads a JSON file describing a feedback-loop run and inserts it into
helix_benchmark_runs + helix_benchmark_iterations. The platform_version
field is auto-computed by introspecting the current code via
`app.designer.platform_version.current_version()` — no manual bumping.

Usage:
  python -m scripts.record_benchmark_run /tmp/run.json
or
  python scripts/record_benchmark_run.py /tmp/run.json

Input JSON shape:
{
  "run": {
    "target_gene": "KRAS",
    "target_variant": "G12C",
    "reference_name": "sotorasib",
    "reference_smiles": "...",
    "run_date": "2026-04-11",
    "max_iterations": 10,
    "stop_reason": "plateau_3rounds",
    "best_tanimoto": 0.212,
    "final_tanimoto": 0.212,
    "final_smiles": "...",
    "final_axes_passed": 2,
    "verdict_bucket": "plateau_0.20-0.35",
    "verdict_summary": "...",
    "notes": "..."
  },
  "iterations": [
    {
      "iter_num": 0, "move_kind": "generate",
      "move_detail": "REINVENT4 sampling (random seed)",
      "smiles": "...", "tanimoto": 0.101, "delta_tanimoto": null,
      "has_warhead": false, "mw": 259.1, "logp": 2.66, "qed": 0.888,
      "lipinski_pass": true, "pharma_score": 100, "safety_score": 100,
      "synthesis_score": 100, "novelty_score": 100, "axes_passed": 2,
      "dock_score": null, "notes": "..."
    },
    ...
  ]
}

Output: prints the inserted run_id and the auto-computed platform_version.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys


BRAIN_DB = os.path.expanduser("~/brain.db")


RUN_COLUMNS = (
    "target_gene", "target_variant", "reference_name", "reference_smiles",
    "run_date", "platform_version", "max_iterations", "stop_reason",
    "iterations_count", "best_tanimoto", "final_tanimoto", "final_smiles",
    "final_axes_passed", "verdict_bucket", "verdict_summary", "notes",
)

ITER_COLUMNS = (
    "run_id", "iter_num", "move_kind", "move_detail", "smiles",
    "tanimoto", "delta_tanimoto", "has_warhead",
    "mw", "logp", "qed", "lipinski_pass",
    "pharma_score", "safety_score", "synthesis_score", "novelty_score",
    "axes_passed", "dock_score", "notes",
)


def _bool_to_int(val) -> int | None:
    if val is None:
        return None
    return 1 if bool(val) else 0


def record_run(payload: dict) -> tuple[int, str]:
    # Auto-compute the platform version. Imported lazily so this script
    # works even when run from outside the backend venv (it just fails fast
    # with a clear error rather than at file-read time).
    from app.designer.platform_version import current_version
    pv = current_version()

    run = payload["run"]
    iterations = payload.get("iterations", [])

    con = sqlite3.connect(BRAIN_DB)
    con.execute("PRAGMA trusted_schema=ON")
    cur = con.cursor()

    placeholders = ",".join("?" * len(RUN_COLUMNS))
    cur.execute(
        f"INSERT INTO helix_benchmark_runs ({','.join(RUN_COLUMNS)}) "
        f"VALUES ({placeholders})",
        (
            run["target_gene"],
            run.get("target_variant"),
            run["reference_name"],
            run["reference_smiles"],
            run["run_date"],
            pv,
            run.get("max_iterations"),
            run.get("stop_reason"),
            len(iterations),
            run.get("best_tanimoto"),
            run.get("final_tanimoto"),
            run.get("final_smiles"),
            run.get("final_axes_passed"),
            run.get("verdict_bucket"),
            run.get("verdict_summary"),
            run.get("notes"),
        ),
    )
    run_id = cur.lastrowid

    iter_placeholders = ",".join("?" * len(ITER_COLUMNS))
    for it in iterations:
        cur.execute(
            f"INSERT INTO helix_benchmark_iterations ({','.join(ITER_COLUMNS)}) "
            f"VALUES ({iter_placeholders})",
            (
                run_id,
                it["iter_num"],
                it["move_kind"],
                it.get("move_detail"),
                it["smiles"],
                it.get("tanimoto"),
                it.get("delta_tanimoto"),
                _bool_to_int(it.get("has_warhead")),
                it.get("mw"),
                it.get("logp"),
                it.get("qed"),
                _bool_to_int(it.get("lipinski_pass")),
                it.get("pharma_score"),
                it.get("safety_score"),
                it.get("synthesis_score"),
                it.get("novelty_score"),
                it.get("axes_passed"),
                it.get("dock_score"),
                it.get("notes"),
            ),
        )

    con.commit()
    con.close()
    return run_id, pv


def main():
    parser = argparse.ArgumentParser(
        description="Record a Helix benchmark run into ~/brain.db"
    )
    parser.add_argument("json_path", help="Path to the run JSON file")
    parser.add_argument(
        "--print-version-only", action="store_true",
        help="Print the current auto-computed platform_version and exit",
    )
    args = parser.parse_args()

    if args.print_version_only:
        from app.designer.platform_version import current_version
        print(current_version())
        return

    if not os.path.exists(args.json_path):
        print(f"ERROR: file not found: {args.json_path}", file=sys.stderr)
        sys.exit(1)

    with open(args.json_path) as f:
        payload = json.load(f)

    run_id, pv = record_run(payload)
    print(f"recorded run_id={run_id} platform_version={pv}")


if __name__ == "__main__":
    main()
