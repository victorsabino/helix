"""Curate an "impressive but solved" benchmark suite.

This is the ranking layer on top of expand_benchmark_chembl.py. It takes
a list of "notable target seeds" (UniProt accessions tagged with mechanism
class and difficulty notes), pulls recent clinical-stage compounds from
ChEMBL, and scores each proposal by an "impressiveness" function.

The output is the same shape as expand_benchmark_suite.py produces —
ready to pipe into the existing validator and then append to
benchmark_suite.py.

Impressiveness = 10 × max_phase                # clinical validation
               + recency_bonus                  # newer = harder (training cutoff)
               + first_in_class_bonus           # first drug for the target
               + target_difficulty_bonus        # undruggable / cryptic / allosteric
               + scaffold_novelty_bonus         # Tanimoto distance vs suite

Usage:
    # Default: curate from the built-in notable-targets list
    python scripts/curate_benchmark_suite.py pull

    # Specific target
    python scripts/curate_benchmark_suite.py pull --target P01116 --gene KRAS --mech-class covalent_kinase

    # Rank existing ChEMBL proposals by impressiveness (no fetch)
    python scripts/curate_benchmark_suite.py rank /tmp/chembl_raw.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

# Re-use the ChEMBL pull + the existing validator
from scripts.expand_benchmark_chembl import (
    resolve_chembl_target,
    fetch_activities,
    fetch_molecule,
    build_entry,
    auto_smarts_for,
)


# ─── Notable target seeds ──────────────────────────────────────────────────
# Curated list of "impressive" targets across mechanism classes. The
# difficulty field is a 0-10 subjective score based on historical record:
# how many years did it take from target identification to first approved
# drug, how many companies competed, was the binding pocket cryptic?
#
# Expand this list as you find new interesting targets — the curator will
# pull proposals for each.

NOTABLE_TARGETS: list[dict] = [
    {
        "uniprot": "P01116",
        "gene": "KRAS",
        "mech_class": "covalent_kinase",
        "difficulty": 10,  # "undruggable" for 40 years until sotorasib (2021)
        "notes": "First-in-class KRAS G12C inhibitor race 2018-2021. Cryptic SII pocket.",
    },
    {
        "uniprot": "P10275",
        "gene": "AR",
        "mech_class": "nuclear_receptor",
        "difficulty": 7,
        "notes": "Enzalutamide, apalutamide, darolutamide — second-gen AR antagonists.",
    },
    {
        "uniprot": "P55211",
        "gene": "CASP9",
        "mech_class": "enzyme_inhibitor",
        "difficulty": 9,
        "notes": "Apoptosis execution enzyme — extremely hard to drug.",
    },
    {
        "uniprot": "P10636",
        "gene": "MAPT",
        "mech_class": "enzyme_inhibitor",
        "difficulty": 10,
        "notes": "Tau aggregation inhibitors — no approved drug yet.",
    },
    {
        "uniprot": "Q07817",
        "gene": "BCL2L1",
        "mech_class": "enzyme_inhibitor",
        "difficulty": 9,
        "notes": "Venetoclax-class BCL-2 inhibitors — first-in-class 2016.",
    },
    {
        "uniprot": "P04637",
        "gene": "TP53",
        "mech_class": "reversible_kinase",
        "difficulty": 10,
        "notes": "Eprenetapopt (APR-246) and others — still Phase 2/3, no approval.",
    },
    {
        "uniprot": "Q13546",
        "gene": "RIPK1",
        "mech_class": "covalent_kinase",
        "difficulty": 8,
        "notes": "Necroptosis target. GSK2982772 in clinical trials for PsA/RA.",
    },
    {
        "uniprot": "O14965",
        "gene": "AURKA",
        "mech_class": "reversible_kinase",
        "difficulty": 7,
        "notes": "Alisertib + others; pre-clinical/Phase 2 oncology.",
    },
    {
        "uniprot": "P31749",
        "gene": "AKT1",
        "mech_class": "reversible_kinase",
        "difficulty": 6,
        "notes": "Capivasertib approved 2023 for HR+ breast cancer.",
    },
    {
        "uniprot": "Q9UJ70",
        "gene": "NAGK",  # placeholder — example of a metabolic target
        "mech_class": "enzyme_inhibitor",
        "difficulty": 5,
        "notes": "Sugar kinase — drug discovery less mature here, good contrast case.",
    },
]


# ─── Impressiveness scoring ────────────────────────────────────────────────

def recency_bonus(year_str: str | None) -> float:
    """Peaks at 2023-2025, drops off for anything older than 2018."""
    if not year_str:
        return 0.0
    try:
        y = int(str(year_str)[:4])
    except (ValueError, TypeError):
        return 0.0
    current = datetime.now().year
    # Peak at 2023-current, linear decay before that
    if y >= current - 2:
        return 20.0
    if y >= current - 5:
        return 10.0 + (y - (current - 5)) * 3.0
    if y >= 2000:
        return max(0.0, 10.0 - (current - 5 - y) * 0.5)
    return 0.0


def first_in_class_bonus(mol: dict) -> float:
    """ChEMBL tags some compounds with `first_in_class=True` in the
    molecule record. When present, big bonus."""
    v = mol.get("first_in_class")
    if v is True or str(v).lower() in ("true", "1", "yes"):
        return 20.0
    return 0.0


def target_difficulty_bonus(difficulty: int) -> float:
    """Scale the subjective difficulty 0-10 into a score contribution."""
    return float(difficulty) * 1.5  # 0-15


def scaffold_novelty_bonus(candidate_smiles: str, existing_suite: list[dict]) -> float:
    """Compute Tanimoto distance vs the nearest existing suite entry.
    Higher distance = more novel scaffold = more impressive to solve."""
    try:
        from rdkit import Chem
        from rdkit.Chem import AllChem, DataStructs
    except ImportError:
        return 0.0
    m = Chem.MolFromSmiles(candidate_smiles)
    if m is None:
        return 0.0
    cand_fp = AllChem.GetMorganFingerprintAsBitVect(m, 2, 1024)
    max_sim = 0.0
    for entry in existing_suite:
        other_smi = entry.get("drug_smiles", "")
        om = Chem.MolFromSmiles(other_smi)
        if om is None:
            continue
        other_fp = AllChem.GetMorganFingerprintAsBitVect(om, 2, 1024)
        sim = DataStructs.TanimotoSimilarity(cand_fp, other_fp)
        if sim > max_sim:
            max_sim = sim
    # Distance = 1 - similarity; bonus is 0 if identical to existing, 10 if unique
    return round((1.0 - max_sim) * 10.0, 2)


def compute_impressiveness(
    entry: dict,
    mol: dict,
    difficulty: int,
    existing_suite: list[dict],
) -> tuple[float, dict]:
    """Return (score, breakdown_dict). The breakdown is attached to the
    entry so users can see WHY something ranked high."""
    max_phase = float(mol.get("max_phase") or 0)
    phase_score = max_phase * 10.0

    year = (
        mol.get("first_approval")
        or mol.get("usan_year")
        or mol.get("research_codes", {}).get("research_codes") if isinstance(mol.get("research_codes"), dict) else None
    )
    recency = recency_bonus(year if isinstance(year, (str, int)) else None)
    fic = first_in_class_bonus(mol)
    tdiff = target_difficulty_bonus(difficulty)
    novelty = scaffold_novelty_bonus(entry.get("drug_smiles", ""), existing_suite)

    total = phase_score + recency + fic + tdiff + novelty
    breakdown = {
        "phase_score": round(phase_score, 1),
        "recency": round(recency, 1),
        "first_in_class": round(fic, 1),
        "target_difficulty": round(tdiff, 1),
        "scaffold_novelty": round(novelty, 1),
        "year_source": year,
    }
    return round(total, 2), breakdown


# ─── Existing suite loader (for novelty scoring baseline) ───────────────────

def load_existing_suite() -> list[dict]:
    try:
        from app.designer.benchmark_suite import BENCHMARK_SUITE
        return BENCHMARK_SUITE
    except Exception as e:
        print(f"WARN: couldn't load existing suite: {e}", file=sys.stderr)
        return []


# ─── pull subcommand ─────────────────────────────────────────────────────────

def cmd_pull(args) -> int:
    """Pull curated proposals for one or all NOTABLE_TARGETS."""
    existing = load_existing_suite()
    print(f"Existing suite: {len(existing)} entries", file=sys.stderr)

    targets = NOTABLE_TARGETS
    if args.target:
        targets = [t for t in NOTABLE_TARGETS if t["uniprot"] == args.target]
        if not targets and args.gene and args.mech_class:
            # Ad-hoc target not in NOTABLE_TARGETS — use CLI args
            targets = [{
                "uniprot": args.target,
                "gene": args.gene,
                "mech_class": args.mech_class,
                "difficulty": 5,
                "notes": "(ad-hoc from CLI)",
            }]
        if not targets:
            print(f"ERROR: target {args.target} not found in NOTABLE_TARGETS. "
                  "Pass --gene and --mech-class to use ad-hoc mode.", file=sys.stderr)
            return 1

    all_proposals: list[dict] = []
    for t in targets:
        print(f"\n=== {t['gene']} ({t['uniprot']}) difficulty={t['difficulty']} ===",
              file=sys.stderr)
        tid = resolve_chembl_target(t["uniprot"])
        if not tid:
            print(f"  skip: no ChEMBL target", file=sys.stderr)
            continue
        activities = fetch_activities(tid, min_pchembl=args.min_pchembl, limit=args.fetch)
        if not activities:
            print("  skip: no activities", file=sys.stderr)
            continue
        unique_ids: list[str] = []
        seen: set[str] = set()
        for a in activities:
            mid = a.get("molecule_chembl_id")
            if mid and mid not in seen:
                seen.add(mid)
                unique_ids.append(mid)

        target_proposals: list[tuple[float, dict, dict]] = []
        for mid in unique_ids[: args.scan]:
            mol = fetch_molecule(mid)
            if not mol:
                continue
            try:
                max_phase = float(mol.get("max_phase") or 0)
            except (TypeError, ValueError):
                max_phase = 0
            if max_phase < args.min_phase:
                continue
            entry = build_entry(mol, t["uniprot"], t["gene"], t["mech_class"])
            if not entry:
                continue
            smarts, labels = auto_smarts_for(entry["drug_smiles"])
            if len(smarts) < 2:
                continue
            entry["required_feature_smarts"] = smarts
            entry["required_feature_labels"] = labels
            # Score it
            score, breakdown = compute_impressiveness(entry, mol, t["difficulty"],
                                                       existing + [e for _, e, _ in target_proposals])
            entry["impressiveness_score"] = score
            entry["impressiveness_breakdown"] = breakdown
            entry["notes"] = (
                f"{entry['notes']} | impressiveness={score:.1f} "
                f"(phase={breakdown['phase_score']}, recency={breakdown['recency']}, "
                f"fic={breakdown['first_in_class']}, difficulty={breakdown['target_difficulty']}, "
                f"novelty={breakdown['scaffold_novelty']})"
            )
            target_proposals.append((score, entry, breakdown))

        target_proposals.sort(key=lambda x: x[0], reverse=True)
        for score, entry, _ in target_proposals[: args.top]:
            print(f"  ✓ {entry['drug_name']} (score={score:.1f})", file=sys.stderr)
            all_proposals.append(entry)

    all_proposals.sort(key=lambda e: e.get("impressiveness_score", 0), reverse=True)
    print(f"\n{len(all_proposals)} proposals across {len(targets)} targets",
          file=sys.stderr)
    print(json.dumps(all_proposals, indent=2))
    return 0


def cmd_rank(args) -> int:
    """Take a JSON file of proposals (already fetched) and re-rank them by
    impressiveness without re-fetching."""
    if not os.path.exists(args.path):
        print(f"ERROR: {args.path} not found", file=sys.stderr)
        return 1
    with open(args.path) as f:
        proposals = json.load(f)
    existing = load_existing_suite()
    ranked: list[tuple[float, dict]] = []
    difficulty_map = {t["uniprot"]: t["difficulty"] for t in NOTABLE_TARGETS}
    for entry in proposals:
        uid = entry.get("target_gene", "")
        # best-effort difficulty lookup
        difficulty = difficulty_map.get(uid, 5)
        # Build a synthetic `mol` dict from whatever fields are present
        mol_stub = {
            "max_phase": 2,  # unknown without re-fetch; assume clinical
            "first_approval": None,
        }
        score, breakdown = compute_impressiveness(entry, mol_stub, difficulty,
                                                   existing)
        entry["impressiveness_score"] = score
        entry["impressiveness_breakdown"] = breakdown
        ranked.append((score, entry))
    ranked.sort(key=lambda x: x[0], reverse=True)
    print(json.dumps([e for _, e in ranked], indent=2))
    return 0


def main():
    parser = argparse.ArgumentParser(
        description="Curate an impressive-but-solved benchmark suite"
    )
    sub = parser.add_subparsers(dest="cmd")

    p_pull = sub.add_parser("pull", help="Pull + rank proposals from ChEMBL")
    p_pull.add_argument("--target", help="UniProt accession (default: all NOTABLE_TARGETS)")
    p_pull.add_argument("--gene", help="Gene symbol (for ad-hoc target)")
    p_pull.add_argument("--mech-class", help="Mechanism class (for ad-hoc target)")
    p_pull.add_argument("--min-phase", type=float, default=2.0,
                        help="Minimum clinical phase (default 2 = Phase II+)")
    p_pull.add_argument("--min-pchembl", type=float, default=6.0)
    p_pull.add_argument("--fetch", type=int, default=80)
    p_pull.add_argument("--scan", type=int, default=40,
                        help="Max molecules to probe per target")
    p_pull.add_argument("--top", type=int, default=3,
                        help="How many proposals to keep per target")
    p_pull.set_defaults(func=cmd_pull)

    p_rank = sub.add_parser("rank", help="Re-rank an existing JSON file")
    p_rank.add_argument("path")
    p_rank.set_defaults(func=cmd_rank)

    args = parser.parse_args()
    if not args.cmd:
        parser.print_help()
        return
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
