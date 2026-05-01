"""Run the COL5A1 collagen stabilization discovery pipeline.

This is the REAL use case — no reference drug exists. We generate
candidate molecules from scratch using REINVENT4, score them on
drug-likeness axes, and rank them. No Tanimoto benchmark (nothing
to compare against).

Target: COL5A1 (UniProt P05997)
Goal: Find molecules that could stabilize collagen triple helix
Indication: hEDS (hypermobility / Ehlers-Danlos spectrum)
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from app.designer.structure_fetcher import ensure_structure_with_source
from app.pipeline.layer3_generation import generate_molecules, _estimate_pocket_center
from app.pipeline.pocket_p2rank import detect_pockets_p2rank, select_best_pocket
from app.designer.acceptance_gate import evaluate
from app.designer.transforms import apply as apply_transform
from app.pipeline.reinvent_scorer import dock_smiles


UNIPROT_ID = "P05997"
GENE = "COL5A1"

COLLAGEN_LADDER = [
    "install_pyrrolidine_hydroxy",
    "install_proline_amide",
    "install_urea_bridge",
    "install_glycinamide",
    "carboxyl_to_hydroxamate",
    "install_pyridinoline_core",
    "install_ascorbate_motif",
]


async def main():
    print(f"=== COL5A1 Discovery Pipeline ===", file=sys.stderr)
    print(f"Target: {GENE} (UniProt {UNIPROT_ID})", file=sys.stderr)
    print(f"Goal: Collagen stabilization candidates for hEDS", file=sys.stderr)
    print(file=sys.stderr)

    # 1. Fetch structure
    t0 = time.time()
    print(f"[1/4] Fetching protein structure...", file=sys.stderr)
    pdb_path, source = await ensure_structure_with_source(UNIPROT_ID)
    if not pdb_path:
        print(f"FATAL: No structure available for {GENE}/{UNIPROT_ID}", file=sys.stderr)
        sys.exit(1)
    print(f"  Structure: {pdb_path} (source: {source})", file=sys.stderr)

    # 2. Detect pockets with P2Rank
    print(f"[2/6] Detecting binding pockets (P2Rank)...", file=sys.stderr)
    pockets = await detect_pockets_p2rank(pdb_path)
    if pockets:
        best_pocket = select_best_pocket(pockets)
        center = best_pocket["center"]
        print(f"  Found {len(pockets)} pocket(s). Best: score={best_pocket['score']:.2f} "
              f"prob={best_pocket['probability']:.3f} residues={len(best_pocket['residue_ids'])}", file=sys.stderr)
    else:
        center = _estimate_pocket_center(pdb_path)
        print(f"  No pockets found by P2Rank — using centroid fallback", file=sys.stderr)
    print(f"  Pocket center: ({center[0]:.1f}, {center[1]:.1f}, {center[2]:.1f})", file=sys.stderr)

    # 3. Generate molecules
    print(f"[3/6] Generating molecules...", file=sys.stderr)
    mode = "rl" if "--rl" in sys.argv else "sampling"
    rl_iters = 30
    for arg in sys.argv:
        if arg.startswith("--rl-iterations="):
            rl_iters = int(arg.split("=")[1])
    n_mols = 50

    print(f"[3/4] Generating molecules (mode={mode}, n={n_mols})...", file=sys.stderr)
    molecules = await generate_molecules(
        protein_data={"pdb_path": pdb_path},
        variant_data={"variant": ""},
        use_mocks=False,
        n=n_mols,
        mode=mode,
        rl_iterations=rl_iters,
        pocket_center=center,
    )
    print(f"  Generated {len(molecules)} candidates", file=sys.stderr)

    if not molecules:
        print("FATAL: No molecules generated", file=sys.stderr)
        sys.exit(1)

    # 4. Apply collagen-specific transforms to expand candidate pool
    print(f"[4/6] Applying collagen-specific transforms...", file=sys.stderr)
    expanded = list(molecules)
    seen_smiles = {m.get("smiles", "") for m in molecules}
    for mol in molecules[:20]:  # transform top 20 seeds
        smi = mol.get("smiles", "")
        if not smi:
            continue
        for tf_name in COLLAGEN_LADDER:
            result = apply_transform(tf_name, smi)
            if result.success:
                for product in result.products[:2]:  # max 2 products per transform
                    if product not in seen_smiles:
                        seen_smiles.add(product)
                        expanded.append({
                            "smiles": product,
                            "name": f"{mol.get('name', 'seed')}-{tf_name}",
                            "source": f"transform:{tf_name}",
                        })
    print(f"  Expanded from {len(molecules)} to {len(expanded)} candidates", file=sys.stderr)

    # 5. Score each candidate on acceptance axes
    print(f"[5/6] Scoring candidates (7-axis acceptance gate)...", file=sys.stderr)
    scored = []
    for i, mol in enumerate(expanded):
        smi = mol.get("smiles", "")
        if not smi:
            continue
        try:
            report = evaluate(smi, target_gene=GENE)
            props = report.properties or {}
            scored.append({
                "rank": 0,  # filled later
                "smiles": smi,
                "name": mol.get("name", f"candidate-{i+1}"),
                "source": mol.get("source", mode),
                "axes_passed": report.axes_passed,
                "axes_total": report.axes_total,
                "overall_pass": report.overall_pass,
                "mw": props.get("mw"),
                "logp": props.get("logp"),
                "qed": props.get("qed"),
                "sa_score": next((a["value"] for a in (report.to_dict().get("axes") or [])
                                  if a["name"] == "sa_score"), None),
                "axes": report.to_dict().get("axes", []),
            })
        except Exception as e:
            print(f"  skip {smi[:40]}...: {e}", file=sys.stderr)

    # 6. Dock top candidates against real pocket
    print(f"[6/6] Docking top candidates against COL5A1 pocket...", file=sys.stderr)

    # Prepare receptor PDBQT
    import subprocess, tempfile
    receptor_pdbqt = os.path.join(tempfile.gettempdir(), "P05997.pdbqt")
    if not os.path.exists(receptor_pdbqt):
        subprocess.run(["obabel", pdb_path, "-O", receptor_pdbqt, "-xr"],
                       capture_output=True, timeout=120)

    vina_bin = str(Path(HERE).parent / "bin" / "vina")
    if os.path.exists(receptor_pdbqt) and os.path.exists(vina_bin):
        # Sort by axes first, dock top 30
        scored.sort(key=lambda x: (x["axes_passed"], x.get("qed") or 0), reverse=True)
        for s in scored[:30]:
            kcal = dock_smiles(s["smiles"], receptor_pdbqt, center, 20.0, vina_bin, exhaustiveness=4)
            s["dock_kcal"] = kcal
            if kcal:
                print(f"  {kcal:>7.2f} kcal/mol  {s['name'][:30]}", file=sys.stderr)
    else:
        print(f"  Skipping docking (receptor or vina not available)", file=sys.stderr)

    # Rank by docking score (best = most negative), then axes, then QED
    scored.sort(key=lambda x: (x.get("dock_kcal") or 0, -x["axes_passed"], -(x.get("qed") or 0)))
    for i, s in enumerate(scored):
        s["rank"] = i + 1

    elapsed = time.time() - t0
    print(file=sys.stderr)
    print(f"=== Results: {len(scored)} scored candidates in {elapsed:.1f}s ===", file=sys.stderr)
    print(file=sys.stderr)

    # Print summary table
    print(f"{'Rank':>4} {'Dock':>8} {'Axes':>6} {'QED':>5} {'MW':>6} {'Source':24} SMILES")
    print("-" * 110)
    for s in scored[:20]:  # top 20
        dock_str = f"{s.get('dock_kcal', 0) or 0:.2f}" if s.get("dock_kcal") else "   n/a"
        print(
            f"{s['rank']:>4} {dock_str:>8} {s['axes_passed']}/{s['axes_total']:>1}   "
            f"{s.get('qed', 0) or 0:.2f} {s.get('mw', 0) or 0:>6.1f} "
            f"{s.get('source', '?'):24} {s['smiles'][:50]}"
        )

    # Save full results as JSON
    output_path = Path(HERE).parent / ".helix" / "col5a1_candidates.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w") as f:
        json.dump({
            "target": GENE,
            "uniprot": UNIPROT_ID,
            "pdb_path": pdb_path,
            "structure_source": source,
            "pocket_center": list(center),
            "generation_mode": mode,
            "n_generated": len(molecules),
            "n_scored": len(scored),
            "elapsed_seconds": round(elapsed, 1),
            "candidates": scored,
        }, f, indent=2)
    print(f"\nFull results saved to {output_path}", file=sys.stderr)


if __name__ == "__main__":
    asyncio.run(main())
