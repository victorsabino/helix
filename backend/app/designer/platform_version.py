"""Auto-computed platform-capability fingerprint for benchmark tracking.

The benchmark database stores `platform_version` as a string so historical
runs stay comparable even after the platform's transforms / models / data
sources change. This module computes that string by *introspecting* the
running code at call time, so no human has to remember to bump it.

The result has two parts:
  1. A short readable label (`t18-r4-af+rcsb-cf80-fg41`)
     - t<N>: number of registered chemistry transforms
     - r<N>: number of reviewer subagents
     - af / rcsb: which structure-fetch sources are wired in
     - cf<N>: number of ring-system SMARTS in chemistry_facts
     - fg<N>: number of functional-group SMARTS in chemistry_facts
  2. An 8-char SHA256 of the full contents — bumps even when counts are
     unchanged (e.g., a transform was renamed but the count stayed the same).

So the full version looks like: `t18-r4-af+rcsb-cf80-fg41-a1b2c3d4`
"""
from __future__ import annotations

import hashlib
import json
from typing import Any


def _safe_attr(modpath: str, attr: str, default: Any = None) -> Any:
    """Import a module and return an attribute, or `default` on any error."""
    try:
        mod = __import__(modpath, fromlist=[attr])
        return getattr(mod, attr, default)
    except Exception:
        return default


def snapshot() -> dict[str, Any]:
    """Capture the current platform capability set as a structured dict.
    Used both for the readable label and for the content hash."""
    snap: dict[str, Any] = {}

    # Transforms — names + categories
    tx_registry = _safe_attr("app.designer.transforms", "REGISTRY", {}) or {}
    snap["transforms"] = sorted(
        [
            {"name": name, "category": getattr(td, "category", "")}
            for name, td in tx_registry.items()
        ],
        key=lambda d: d["name"],
    )

    # Reviewers
    reviewers = _safe_attr("app.designer.reviewers", "REVIEWERS", {}) or {}
    snap["reviewers"] = sorted(reviewers.keys()) if isinstance(reviewers, dict) else []

    # Structure-fetch sources — derive from URL constants we can import
    sources: list[str] = []
    if _safe_attr("app.designer.structure_fetcher", "ALPHAFOLD_META_URL"):
        sources.append("af")
    if _safe_attr("app.designer.structure_fetcher", "UNIPROT_XREF_URL"):
        sources.append("rcsb")
    snap["structure_sources"] = sources

    # Binding-site catalog size
    binding_sites = _safe_attr("app.designer.structure_fetcher", "BINDING_SITES", {}) or {}
    snap["binding_sites_count"] = len(binding_sites)

    # Chemistry facts dictionary sizes
    rings = _safe_attr("app.designer.chemistry_facts", "RING_SYSTEMS", []) or []
    groups = _safe_attr("app.designer.chemistry_facts", "FUNCTIONAL_GROUPS", []) or []
    snap["chem_facts"] = {"rings": len(rings), "functional_groups": len(groups)}

    # Drug starter catalog size — read from the SQLite DB cheaply
    try:
        import os
        import sqlite3
        db_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
            "data", "drugs", "fda_starters.db",
        )
        if os.path.exists(db_path):
            con = sqlite3.connect(db_path)
            n = con.execute("SELECT COUNT(*) FROM starters").fetchone()[0]
            con.close()
            snap["drug_starters_count"] = n
        else:
            snap["drug_starters_count"] = 0
    except Exception:
        snap["drug_starters_count"] = 0

    return snap


def current_version() -> str:
    """Return the auto-computed platform version string for the current code."""
    snap = snapshot()
    n_tx = len(snap["transforms"])
    n_r = len(snap["reviewers"])
    sources = "+".join(snap["structure_sources"]) or "none"
    n_rings = snap["chem_facts"]["rings"]
    n_groups = snap["chem_facts"]["functional_groups"]
    label = f"t{n_tx}-r{n_r}-{sources}-cf{n_rings}-fg{n_groups}"
    blob = json.dumps(snap, sort_keys=True, default=str)
    h = hashlib.sha256(blob.encode()).hexdigest()[:8]
    return f"{label}-{h}"


def explain_version() -> dict[str, Any]:
    """Return both the version string and the snapshot it hashes from.
    Useful for debugging "why did the version bump?" questions."""
    snap = snapshot()
    return {"version": current_version(), "snapshot": snap}


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "--explain":
        print(json.dumps(explain_version(), indent=2, default=str))
    else:
        print(current_version())
