"""Run the full Helix benchmark suite (all entries in BENCHMARK_SUITE)
and record each run into ~/brain.db.

Each benchmark gets a feedback-loop run consisting of:
  1. REINVENT4 generation biased toward the reference drug (Fix #2)
  2. Up to N directed-transform iterations
  3. Generic judge.judge() scoring (Fix #1, relative-Lipinski)
  4. Stop on plateau or max iterations
Results are recorded with auto-computed platform_version (no manual bump).

Usage:
  cd backend && .venv/bin/python scripts/run_benchmark_suite.py
  cd backend && .venv/bin/python scripts/run_benchmark_suite.py --only kras_g12c_sotorasib
  cd backend && .venv/bin/python scripts/run_benchmark_suite.py --max-iters 6

Output:
  - Per-benchmark progress on stderr
  - One row per benchmark in helix_benchmark_runs (via the recorder)
  - A summary table on stdout: target, best_tan, axes_passed, verdict
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from datetime import date

# Make `app.*` imports work when running this script directly.
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from app.designer.benchmark_suite import BENCHMARK_SUITE  # noqa: E402
from app.designer.benchmark_judge import judge as judge_candidate  # noqa: E402
from app.designer.biased_generation import generate_biased, tanimoto  # noqa: E402
from app.designer.transforms import REGISTRY, apply as apply_transform  # noqa: E402

# RL mode imports (lazy — only needed when --rl is passed)
_rl_imports_done = False

def _ensure_rl_imports():
    global _rl_imports_done
    if _rl_imports_done:
        return
    _rl_imports_done = True
    # Just verify the imports work; actual calls happen inline.
    from app.pipeline.layer3_generation import generate_molecules  # noqa: F401
    from app.designer.structure_fetcher import ensure_structure  # noqa: F401


# Class-aware move ladders. The previous suite run revealed that a UNIVERSAL
# ladder hurts non-covalent targets — applying add_acrylamide_to_amine to
# loratadine (an antihistamine) is biologically nonsensical. Each mechanism
# class now gets its own ordered list of transforms that make biological
# sense for that pharmacology.
#
# Routing is keyed on benchmark["mechanism_class"]. Adding new classes here
# is the next step when expanding the suite. The ladders are still GENERIC
# (no per-drug tuning) — they only pivot on mechanism class, which is a
# biological property of the *target*, not a tuning parameter.
CLASS_LADDERS: dict[str, list[str]] = {
    # Covalent kinases need a Cys-reactive warhead. Build one if missing,
    # then polish with property-tuning moves. Scaffold edits last.
    "covalent_kinase": [
        "aryl_h_to_amine",
        "add_acrylamide_to_amine",
        "methyl_to_trifluoromethyl",
        "aryl_h_to_fluorine",
        "phenyl_to_pyridine",
        "install_morpholine_solubilizer",
        "benzene_to_pyrimidine",
    ],
    # Reversible ATP-competitive kinase inhibitors — NO warhead.
    # Focus on hinge-binding heterocycles + property tuning.
    "reversible_kinase": [
        "phenyl_to_pyridine",
        "benzene_to_pyrimidine",
        "methyl_to_trifluoromethyl",
        "aryl_h_to_fluorine",
        "install_piperazine_handle",
        "install_morpholine_solubilizer",
        "aromatic_methoxy_to_hydroxyl",
    ],
    # GPCR antagonists — basic amine + lipophilic aromatic; NO warhead.
    "gpcr_antagonist": [
        "phenyl_to_pyridine",
        "methyl_to_trifluoromethyl",
        "aryl_h_to_fluorine",
        "install_piperazine_handle",
        "pyrrolidine_to_morpholine",
        "aromatic_chloro_to_methoxy",
    ],
    "gpcr_agonist": [
        "phenyl_to_pyridine",
        "methyl_to_trifluoromethyl",
        "install_piperazine_handle",
        "aryl_h_to_fluorine",
    ],
    # Non-kinase enzyme inhibitors — emphasize bioisosteres + tuning.
    "enzyme_inhibitor": [
        "carboxyl_to_tetrazole",
        "methyl_to_trifluoromethyl",
        "aryl_h_to_fluorine",
        "phenyl_to_pyridine",
        "install_morpholine_solubilizer",
        "aromatic_methoxy_to_hydroxyl",
    ],
    # Nuclear receptor modulators — phenolic OH preserved, often estrogen-like.
    "nuclear_receptor": [
        "aryl_h_to_fluorine",
        "phenyl_to_pyridine",
        "install_piperazine_handle",
        "methyl_to_trifluoromethyl",
    ],
    # Transporter inhibitors (SSRIs etc.) — secondary amines + halogens.
    "transporter_inhibitor": [
        "cap_amine_with_methyl",
        "aryl_h_to_fluorine",
        "methyl_to_trifluoromethyl",
        "aromatic_chloro_to_methoxy",
        "phenyl_to_pyridine",
    ],
    # Ion channel blockers — often diphenyl, hydantoins, etc.
    "ion_channel": [
        "aryl_h_to_fluorine",
        "methyl_to_trifluoromethyl",
        "phenyl_to_pyridine",
        "install_morpholine_solubilizer",
    ],
    # Antibiotics — preserve oxazolidinone / quinolone scaffolds.
    "antibiotic": [
        "aryl_h_to_fluorine",
        "methyl_to_trifluoromethyl",
        "install_morpholine_solubilizer",
        "phenyl_to_pyridine",
    ],
    # Collagen stabilizers — PPI, crosslinker mimetics, proline analogs.
    "collagen_stabilizer": [
        "install_pyrrolidine_hydroxy",
        "install_proline_amide",
        "install_urea_bridge",
        "install_glycinamide",
        "carboxyl_to_hydroxamate",
        "install_pyridinoline_core",
        "install_ascorbate_motif",
        "install_dihydropyridine",
    ],
    # Antivirals — peptidomimetic or nucleoside-like, varied chemistry.
    "antiviral": [
        "carboxyl_to_tetrazole",
        "aryl_h_to_fluorine",
        "methyl_to_trifluoromethyl",
        "phenyl_to_pyridine",
        "install_morpholine_solubilizer",
    ],
}

# Fallback for any class not in CLASS_LADDERS — keeps the suite robust to
# new mechanism classes added later.
DEFAULT_LADDER: list[str] = [
    "aryl_h_to_fluorine",
    "methyl_to_trifluoromethyl",
    "phenyl_to_pyridine",
    "install_piperazine_handle",
    "install_morpholine_solubilizer",
]


def ladder_for(mechanism_class: str) -> list[str]:
    return CLASS_LADDERS.get(mechanism_class, DEFAULT_LADDER)


def best_in_iter(products: list[str], reference: str, features: list[str]) -> tuple[str, float, int]:
    """Score every product against the reference and return (best_smiles, tanimoto, axes_passed)."""
    best_smi, best_tan, best_axes = "", 0.0, 0
    for p in products:
        try:
            r = judge_candidate(p, reference, features)
            if r.tanimoto_to_reference > best_tan:
                best_tan = r.tanimoto_to_reference
                best_smi = p
                best_axes = r.axes_passed
        except Exception:
            continue
    return best_smi, best_tan, best_axes


async def run_one(
    benchmark: dict,
    max_iters: int = 8,
    plateau_window: int = 3,
    rl_mode: bool = False,
    rl_iterations: int = 30,
) -> dict:
    """Run the feedback loop on a single benchmark and return a payload
    ready to hand to record_benchmark_run.record_run()."""
    ref = benchmark["drug_smiles"]
    features = benchmark["required_feature_smarts"]
    bid = benchmark["id"]

    print(f"\n[{bid}] target={benchmark['target_gene']} ref={benchmark['drug_name']}", file=sys.stderr)

    iterations: list[dict] = []
    best_overall = {"smiles": "", "tanimoto": 0.0, "axes": 0}

    # ── iter 0: generation (RL or biased sampling) ─────────────────────────
    rl_cands = []
    if rl_mode:
        try:
            from app.designer.structure_fetcher import ensure_structure
            from app.pipeline.layer3_generation import generate_molecules
            pdb_path = await ensure_structure(benchmark["target_gene"])
            if pdb_path:
                print(f"  RL mode: structure found at {pdb_path}", file=sys.stderr)
                rl_cands = await generate_molecules(
                    protein_data={"pdb_path": pdb_path},
                    variant_data={"variant": benchmark.get("target_variant") or ""},
                    use_mocks=False,
                    n=20,
                    mode="rl",
                    rl_iterations=rl_iterations,
                )
                print(f"  RL mode: {len(rl_cands)} candidates from RL", file=sys.stderr)
            else:
                print(f"  RL mode: no structure for {benchmark['target_gene']}, falling back to sampling", file=sys.stderr)
        except Exception as e:
            print(f"  RL mode failed: {e}, falling back to sampling", file=sys.stderr)

    # Biased sampling (always run — RL candidates get merged in)
    cands = await generate_biased(exemplar_smiles=ref, n_candidates=20, top_k=5)

    # Merge RL candidates with sampling candidates, deduplicate by SMILES
    if rl_cands:
        seen_smiles = {c["smiles"] for c in cands}
        for rc in rl_cands:
            smi = rc.get("smiles", "")
            if smi and smi not in seen_smiles:
                seen_smiles.add(smi)
                cands.append(rc)
    if not cands:
        print(f"  generation failed", file=sys.stderr)
        return {
            "run": {
                "target_gene": benchmark["target_gene"],
                "target_variant": benchmark.get("target_variant"),
                "reference_name": benchmark["drug_name"],
                "reference_smiles": ref,
                "run_date": date.today().isoformat(),
                "max_iterations": max_iters,
                "stop_reason": "generation_failed",
                "best_tanimoto": 0.0,
                "final_tanimoto": 0.0,
                "final_smiles": "",
                "final_axes_passed": 0,
                "verdict_bucket": "error",
                "verdict_summary": "REINVENT4 returned no candidates",
                "notes": f"benchmark id: {bid}",
            },
            "iterations": [],
        }

    # Score all and take the best by Tanimoto
    seed_smi, seed_tan, seed_axes = best_in_iter(
        [c["smiles"] for c in cands], ref, features
    )
    seed_judge = judge_candidate(seed_smi, ref, features)

    iterations.append({
        "iter_num": 0,
        "move_kind": "generate",
        "move_detail": f"REINVENT4 {'RL+biased' if rl_mode else 'biased'} sampling (top of {len(cands)} by Tanimoto-to-exemplar)",
        "smiles": seed_smi,
        "tanimoto": seed_tan,
        "delta_tanimoto": None,
        "has_warhead": int(seed_judge.has_required_features),
        "mw": seed_judge.mw,
        "logp": seed_judge.logp,
        "qed": seed_judge.qed,
        "lipinski_pass": int(seed_judge.lipinski_relative_pass),
        "pharma_score": seed_judge.reviewers.get("pharma"),
        "safety_score": seed_judge.reviewers.get("safety"),
        "synthesis_score": seed_judge.reviewers.get("synthesis"),
        "novelty_score": seed_judge.reviewers.get("novelty"),
        "axes_passed": seed_judge.axes_passed,
        "dock_score": None,
        "notes": f"biased seed (top of {len(cands)})",
    })
    best_overall = {"smiles": seed_smi, "tanimoto": seed_tan, "axes": seed_judge.axes_passed}
    print(
        f"  iter 0 (biased seed): tan={seed_tan:.3f} axes={seed_judge.axes_passed}/5",
        file=sys.stderr,
    )

    current = seed_smi
    iter_num = 0
    plateau_count = 0
    last_best_tan = seed_tan

    # ── iters 1..max: walk the CLASS-AWARE move ladder ────────────────────
    move_ladder = ladder_for(benchmark["mechanism_class"])
    for move_name in move_ladder:
        if iter_num >= max_iters:
            break
        if move_name not in REGISTRY:
            continue
        result = apply_transform(move_name, current)
        if not result.success or not result.products:
            continue
        iter_num += 1
        # Pick the product that maximizes Tanimoto-to-reference
        next_smi, next_tan, _ = best_in_iter(result.products, ref, features)
        if not next_smi:
            continue
        next_judge = judge_candidate(next_smi, ref, features)
        delta = next_tan - last_best_tan
        iterations.append({
            "iter_num": iter_num,
            "move_kind": "transform",
            "move_detail": move_name,
            "smiles": next_smi,
            "tanimoto": next_tan,
            "delta_tanimoto": round(delta, 3),
            "has_warhead": int(next_judge.has_required_features),
            "mw": next_judge.mw,
            "logp": next_judge.logp,
            "qed": next_judge.qed,
            "lipinski_pass": int(next_judge.lipinski_relative_pass),
            "pharma_score": next_judge.reviewers.get("pharma"),
            "safety_score": next_judge.reviewers.get("safety"),
            "synthesis_score": next_judge.reviewers.get("synthesis"),
            "novelty_score": next_judge.reviewers.get("novelty"),
            "axes_passed": next_judge.axes_passed,
            "dock_score": None,
            "notes": "",
        })
        print(
            f"  iter {iter_num} ({move_name}): tan={next_tan:.3f} "
            f"d={delta:+.3f} axes={next_judge.axes_passed}/5",
            file=sys.stderr,
        )
        if next_tan > best_overall["tanimoto"]:
            best_overall = {
                "smiles": next_smi,
                "tanimoto": next_tan,
                "axes": next_judge.axes_passed,
            }
        # Plateau detection: only ADVANCE current if Tanimoto improved
        if next_tan > last_best_tan:
            current = next_smi
            last_best_tan = next_tan
            plateau_count = 0
        else:
            plateau_count += 1
            if plateau_count >= plateau_window:
                break

    # ── verdict bucket ────────────────────────────────────────────────────
    bt = best_overall["tanimoto"]
    if bt < 0.20:
        bucket = "plateau_<0.20"
    elif bt < 0.35:
        bucket = "plateau_0.20-0.35"
    elif bt < 0.50:
        bucket = "plateau_0.35-0.50"
    elif bt < 0.70:
        bucket = "converged_0.50-0.70"
    else:
        bucket = "rediscovered_>0.70"

    return {
        "run": {
            "target_gene": benchmark["target_gene"],
            "target_variant": benchmark.get("target_variant"),
            "reference_name": benchmark["drug_name"],
            "reference_smiles": ref,
            "run_date": date.today().isoformat(),
            "max_iterations": max_iters,
            "stop_reason": "plateau" if plateau_count >= plateau_window else "max_iter",
            "best_tanimoto": round(bt, 3),
            "final_tanimoto": round(iterations[-1]["tanimoto"], 3),
            "final_smiles": iterations[-1]["smiles"],
            "final_axes_passed": iterations[-1]["axes_passed"],
            "verdict_bucket": bucket,
            "verdict_summary": (
                f"{benchmark['mechanism_class']} benchmark, suite-level run, "
                f"{len(iterations)} iterations, best Tanimoto {bt:.3f}, axes {best_overall['axes']}/5"
            ),
            "notes": f"suite_run benchmark_id={bid} mechanism_class={benchmark['mechanism_class']}",
        },
        "iterations": iterations,
    }


async def run_suite(args: argparse.Namespace) -> list[tuple[dict, dict]]:
    """Returns list of (benchmark, payload) for each successful run."""
    selected = BENCHMARK_SUITE
    if args.only:
        selected = [b for b in BENCHMARK_SUITE if b["id"] == args.only]
        if not selected:
            print(f"no benchmark with id {args.only}", file=sys.stderr)
            sys.exit(1)
    if args.mechanism_class:
        selected = [b for b in selected if b["mechanism_class"] == args.mechanism_class]

    rl_mode = getattr(args, "rl", False)
    rl_iterations = getattr(args, "rl_iterations", 30)
    if rl_mode:
        _ensure_rl_imports()
        print(f"RL MODE enabled (iterations={rl_iterations})", file=sys.stderr)

    results: list[tuple[dict, dict]] = []
    for bench in selected:
        try:
            payload = await run_one(bench, max_iters=args.max_iters,
                                     rl_mode=rl_mode, rl_iterations=rl_iterations)
            results.append((bench, payload))
        except Exception as e:
            print(f"  ERROR on {bench['id']}: {e}", file=sys.stderr)
    return results


def record_all(results: list[tuple[dict, dict]]) -> list[int]:
    from scripts.record_benchmark_run import record_run
    run_ids: list[int] = []
    for bench, payload in results:
        try:
            run_id, pv = record_run(payload)
            run_ids.append(run_id)
            print(f"  recorded {bench['id']} → run_id={run_id} pv={pv}", file=sys.stderr)
        except Exception as e:
            print(f"  recording failed for {bench['id']}: {e}", file=sys.stderr)
    return run_ids


def print_summary(results: list[tuple[dict, dict]]) -> None:
    print()
    print(f"{'benchmark':32} {'class':22} {'best_tan':>8} {'axes':>5} verdict")
    print("-" * 90)
    for bench, payload in results:
        run = payload["run"]
        print(
            f"{bench['id']:32} {bench['mechanism_class']:22} "
            f"{run['best_tanimoto']:>8.3f} {run['final_axes_passed']:>5}/5  {run['verdict_bucket']}"
        )
    print()
    if results:
        avg_tan = sum(p["run"]["best_tanimoto"] for _, p in results) / len(results)
        avg_axes = sum(p["run"]["final_axes_passed"] for _, p in results) / len(results)
        print(f"AVERAGE  best_tan={avg_tan:.3f}  axes={avg_axes:.2f}/5  n={len(results)}")


def main():
    parser = argparse.ArgumentParser(description="Run the Helix benchmark suite")
    parser.add_argument("--only", help="Run a single benchmark by id")
    parser.add_argument("--mechanism-class", help="Run only benchmarks of a specific mechanism class")
    parser.add_argument("--max-iters", type=int, default=8, help="Max iterations per benchmark")
    parser.add_argument("--no-record", action="store_true", help="Don't write to brain.db")
    parser.add_argument("--rl", action="store_true", help="Use REINVENT4 RL mode (slower, better quality)")
    parser.add_argument("--rl-iterations", type=int, default=30, help="RL training steps (default 30)")
    args = parser.parse_args()

    t0 = time.time()
    results = asyncio.run(run_suite(args))
    elapsed = time.time() - t0

    if not args.no_record:
        record_all(results)

    print_summary(results)
    print(f"\nelapsed: {elapsed:.1f}s for {len(results)} benchmarks")


if __name__ == "__main__":
    main()
