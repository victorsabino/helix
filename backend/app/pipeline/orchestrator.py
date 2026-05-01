"""Pipeline Orchestrator — chains all 4 layers + pocket detection + mutation modeling.

Full pipeline:
  Layer 1: Variant analysis (ClinVar + UniProt)
  Layer 1b: Mutation impact analysis
  Layer 2: Protein structure (AlphaFold)
  Layer 2b: Pocket detection (fpocket)
  Layer 2c: Mutant structure modeling (pdbfixer)
  Layer 3: Molecule generation (REINVENT4 sampling or RL)
  Layer 4: Scoring (RDKit + Vina + ADMET-AI)
  Layer 4b: Selectivity scoring (WT vs mutant docking)
"""
import json
import logging
import os

import redis.asyncio as aioredis

from app.config import settings
from app.pipeline.layer1_variant import analyze_variant
from app.pipeline.layer2_protein import fetch_protein
from app.pipeline.layer3_generation import generate_molecules
from app.pipeline.layer4_scoring import score_molecules

logger = logging.getLogger(__name__)


async def _db_sync(job_id: str, **kwargs):
    """Best-effort DB sync — never raises. Syncs to both SQLite job store and Postgres."""
    # SQLite job store (primary, always available)
    try:
        from app.pipeline.job_store import JobStore
        JobStore().update(job_id, **kwargs)
    except Exception as e:
        logger.debug("JobStore sync skipped: %s", e)
    # Postgres (optional)
    try:
        from app.db import db_update_job
        await db_update_job(job_id, **kwargs)
    except Exception as e:
        logger.debug("DB sync skipped: %s", e)


async def run_pipeline(job_id: str, gene: str, variant: str, use_mocks: bool = True):
    from app.api.pipeline import jobs

    r = aioredis.from_url(settings.REDIS_URL, decode_responses=True)

    async def emit(layer: int, step: str, message: str, data: dict = None):
        event = {"layer": layer, "step": step, "message": message, "data": data}
        await r.publish(f"pipeline:{job_id}", json.dumps(event))

    try:
        jobs[job_id]["status"] = "running"
        await _db_sync(job_id, status="running")

        # ── Layer 1: Variant Analysis ─────────────────────────────
        jobs[job_id]["current_step"] = "variant_analysis"
        await emit(1, "started", "Analyzing variant...")
        variant_data = await analyze_variant(gene, variant, use_mocks)
        jobs[job_id]["current_layer"] = 1
        jobs[job_id]["variant_data"] = variant_data
        await emit(1, "completed", "Variant analysis complete", variant_data)

        # Mutation impact is computed after Layer 2 (needs PDB)
        mutation_impact = None

        # ── Layer 2: Protein Structure ────────────────────────────
        jobs[job_id]["current_step"] = "protein_fetch"
        await emit(2, "started", "Fetching protein structure...")
        protein_data = await fetch_protein(variant_data.get("uniprot_id", ""), use_mocks)
        jobs[job_id]["current_layer"] = 2
        jobs[job_id]["protein"] = protein_data
        await emit(2, "completed", "Protein structure loaded", {"source": protein_data["source"]})

        # ── Layer 2b: Pocket Detection (co-crystal → P2Rank → fpocket) ──
        pocket_data = None
        use_experimental_receptor = False
        if not use_mocks:
            # Strategy 1: Check for experimental co-crystal structure
            try:
                from app.pipeline.cocrystal_lookup import get_pocket_for_target
                await emit(2, "progress", "Checking for experimental structures...")
                cocrystal = await get_pocket_for_target(variant_data.get("uniprot_id", ""))
                if cocrystal:
                    pocket_data = {
                        "center": list(cocrystal["pocket_center"]),
                        "radius": 20.0,
                        "pocket_id": 0,
                        "source": "co-crystal",
                        "pdb_id": cocrystal.get("pdb_id"),
                        "pocket_residues": cocrystal.get("pocket_residues", []),
                    }
                    # Use experimental structure for docking if available
                    exp_pdb = cocrystal.get("protein_pdb")
                    if exp_pdb and os.path.exists(exp_pdb):
                        protein_data["experimental_pdb"] = exp_pdb
                        use_experimental_receptor = True
                    await emit(2, "progress", f"Experimental pocket from PDB {cocrystal.get('pdb_id')}")
            except Exception as e:
                logger.warning("Co-crystal lookup failed: %s", e)

            # Strategy 2: P2Rank ML pocket detection
            if pocket_data is None and protein_data.get("pdb_path"):
                try:
                    from app.pipeline.pocket_p2rank import detect_pockets_p2rank, select_best_pocket
                    await emit(2, "progress", "Detecting pockets with P2Rank...")
                    pockets = await detect_pockets_p2rank(protein_data["pdb_path"], variant)
                    best = select_best_pocket(pockets, variant)
                    if best:
                        pocket_data = {
                            "center": list(best["center"]),
                            "radius": max(15.0, best.get("radius", 15.0)),
                            "pocket_id": best["rank"],
                            "score": best["score"],
                            "probability": best["probability"],
                            "source": "p2rank",
                            "residue_ids": best.get("residue_ids", []),
                            "distance_to_mutation": best.get("distance_to_mutation"),
                        }
                        await emit(2, "progress", f"P2Rank pocket #{best['rank']}: score={best['score']:.2f}")
                except Exception as e:
                    logger.warning("P2Rank failed: %s", e)

            # Strategy 3: fpocket fallback
            if pocket_data is None and protein_data.get("pdb_path"):
                try:
                    from app.pipeline.pocket_detection import detect_binding_pocket
                    pocket_data_raw = await detect_binding_pocket(protein_data["pdb_path"], variant)
                    if pocket_data_raw:
                        pocket_data = pocket_data_raw
                        pocket_data["source"] = "fpocket"
                except Exception as e:
                    logger.warning("fpocket fallback failed: %s", e)

            if pocket_data:
                jobs[job_id]["pocket"] = pocket_data

        # ── Layer 2c: Mutation impact with structure ──────────────
        if not use_mocks and protein_data.get("pdb_path") and mutation_impact is None:
            try:
                from app.pipeline.mutation_modeler import analyze_mutation_impact
                mutation_impact = analyze_mutation_impact(
                    pdb_path=protein_data["pdb_path"], variant=variant
                )
                jobs[job_id]["mutation_impact"] = mutation_impact
            except Exception as e:
                logger.warning("Structural mutation impact failed: %s", e)

        # ── Layer 2d: Mutant Structure ────────────────────────────
        mutant_pdb_path = None
        if not use_mocks and protein_data.get("pdb_path"):
            try:
                from app.pipeline.mutation_modeler import build_mutant_structure
                await emit(2, "progress", "Building mutant structure...")
                data_dir = os.path.dirname(protein_data["pdb_path"])
                mutant_result = build_mutant_structure(
                    pdb_path=protein_data["pdb_path"],
                    variant=variant,
                    output_dir=data_dir,
                )
                # build_mutant_structure returns a dict with wt_pdb_path and mutant_pdb_path
                if isinstance(mutant_result, dict):
                    mutant_pdb_path = mutant_result.get("mutant_pdb_path", "")
                else:
                    mutant_pdb_path = str(mutant_result)
                jobs[job_id]["mutant_pdb_path"] = mutant_pdb_path
                await emit(2, "progress", "Mutant structure modeled")
            except Exception as e:
                logger.warning("Mutant structure modeling failed: %s", e)

        # ── Layer 3: Molecule Generation ──────────────────────────
        jobs[job_id]["current_step"] = "molecule_generation"
        await emit(3, "started", "Generating molecule candidates...")

        # Determine pocket center for docking-guided generation
        pocket_center = None
        pocket_radius = 15.0
        if pocket_data and pocket_data.get("center"):
            pocket_center = tuple(pocket_data["center"])
            pocket_radius = max(pocket_data.get("radius", 15.0), 12.0)

        molecules = await generate_molecules(
            protein_data, variant_data, use_mocks,
            n=50,
            mode="sampling",  # Use "rl" for full RL loop (5-30 min)
            pocket_center=pocket_center,
            pocket_radius=pocket_radius,
        )
        jobs[job_id]["current_layer"] = 3
        await emit(3, "completed", f"Generated {len(molecules)} candidates")

        # ── Layer 4: Scoring & Ranking ────────────────────────────
        jobs[job_id]["current_step"] = "scoring"
        # Use experimental receptor if available (much better docking accuracy)
        docking_receptor = protein_data.get("experimental_pdb") if use_experimental_receptor else protein_data.get("pdb_path")
        await emit(4, "started", f"Scoring {len(molecules)} candidates (Vina + ADMET-AI)...")

        # Create pose directory for interaction analysis
        pose_dir = None
        if not use_mocks and docking_receptor:
            pose_dir = os.path.join(os.path.dirname(docking_receptor), "poses", job_id[:8])

        scored = await score_molecules(
            molecules, protein_data, use_mocks,
            pocket_center=pocket_center,
            pocket_radius=pocket_radius,
            save_pose_dir=pose_dir,
            docking_receptor=docking_receptor,
        )
        jobs[job_id]["current_layer"] = 4

        # ── Layer 4b: Interaction Analysis (PLIF) ─────────────────
        if not use_mocks and pose_dir and docking_receptor:
            try:
                from app.pipeline.interaction_analysis import analyze_plif
                await emit(4, "progress", "Analyzing protein-ligand interactions...")
                for mol in scored[:10]:  # Top 10 only
                    smiles_hash = hex(abs(hash(mol["smiles"])))[2:10]
                    pose_path = os.path.join(pose_dir, f"pose_{smiles_hash}.pdbqt")
                    if os.path.exists(pose_path):
                        try:
                            plif = analyze_plif(docking_receptor, pose_path)
                            if plif and plif.get("interactions"):
                                mol["interactions"] = plif
                        except Exception:
                            pass
                await emit(4, "progress", "Interaction analysis complete")
            except Exception as e:
                logger.warning("PLIF analysis failed: %s", e)

        # ── Layer 4c: Selectivity Scoring ─────────────────────────
        if not use_mocks and mutant_pdb_path and pocket_center:
            try:
                from app.pipeline.mutation_modeler import compute_selectivity
                await emit(4, "progress", "Computing WT vs mutant selectivity...")
                for mol in scored[:10]:  # Top 10 only (expensive)
                    sel = await compute_selectivity(
                        smiles=mol["smiles"],
                        wt_pdb_path=protein_data["pdb_path"],
                        mutant_pdb_path=mutant_pdb_path,
                        pocket_center=pocket_center,
                        pocket_radius=pocket_radius,
                    )
                    if sel:
                        mol["selectivity"] = sel
                await emit(4, "progress", "Selectivity scoring complete")
            except Exception as e:
                logger.warning("Selectivity scoring failed: %s", e)

        # ── Layer 4d: Pharmacophore Extraction ─────────────────────
        if not use_mocks and len(scored) >= 3:
            try:
                from app.pipeline.pharmacophore import build_consensus_pharmacophore
                await emit(4, "progress", "Extracting consensus pharmacophore...")
                top_for_pharma = scored[:10]
                pharmacophore = build_consensus_pharmacophore(top_for_pharma, threshold=0.4)
                if pharmacophore and pharmacophore.get("features"):
                    jobs[job_id]["pharmacophore"] = pharmacophore
                    n_feats = len(pharmacophore["features"])
                    await emit(4, "progress", f"Pharmacophore: {n_feats} consensus features")
            except Exception as e:
                logger.warning("Pharmacophore extraction failed: %s", e)

        # ── Layer 4e: Off-Target / Safety Assessment ─────────────
        if not use_mocks:
            try:
                from app.pipeline.off_target import full_off_target_report
                await emit(4, "progress", "Assessing safety profiles...")
                for mol in scored:
                    admet = mol.get("admet_profile")
                    if admet:
                        report = full_off_target_report(
                            mol["smiles"], admet, mol.get("binding_affinity", 0)
                        )
                        mol["safety"] = report
                await emit(4, "progress", "Safety assessment complete")
            except Exception as e:
                logger.warning("Off-target assessment failed: %s", e)

        # ── Layer 4f: Mechanism Hypotheses (LLM interprets top candidates) ──
        if not use_mocks and scored:
            try:
                from app.pipeline.interpret import enrich_molecules_with_hypotheses
                await emit(4, "progress", "Generating mechanism hypotheses for top candidates...")
                scored = await enrich_molecules_with_hypotheses(
                    scored, gene, variant,
                    mutation_impact=jobs[job_id].get("mutation_impact"),
                    variant_data=jobs[job_id].get("variant_data"),
                    top_n=5,
                )
                await emit(4, "progress", "Mechanism hypotheses generated")
            except Exception as e:
                logger.warning("Mechanism hypothesis generation failed: %s", e)

        jobs[job_id]["results"] = scored
        top_score = scored[0]["binding_affinity"] if scored else None
        n_safe = sum(1 for m in scored if m.get("safety", {}).get("overall_safety") in ("safe", "caution"))
        await emit(4, "completed", f"Ranked {len(scored)} candidates ({n_safe} pass safety)", {"top_score": top_score})

        # ── Layer 5: MD Stability Check (deferred — runs after pipeline completes) ──
        # MD is slow on CPU (~2-5 min for 50ps). Don't block the pipeline.
        # Users can trigger it separately via /api/optimize/{job_id}/md

        jobs[job_id]["status"] = "completed"
        jobs[job_id]["current_step"] = "done"
        await _db_sync(job_id, status="completed", current_step="done", results=jobs[job_id].get("results"))
        await emit(0, "done", "Pipeline complete")

        # ── Auto-save to Research Project ─────────────────────────────────────
        try:
            from app.projects.service import ProjectService
            ps = ProjectService()
            projects_list = ps.list_projects(status=None)
            project = next(
                (p for p in projects_list if p.get("gene") == gene and p.get("variant") == variant),
                None,
            )
            if not project:
                project = ps.create_project(f"{gene} {variant} Discovery", gene=gene, variant=variant)
            ps.import_pipeline_results(
                project["id"], job_id, scored,
                variant_data=jobs[job_id].get("variant_data"),
            )
        except Exception:
            pass

    except Exception as exc:
        logger.exception("Pipeline failed")
        jobs[job_id]["status"] = "failed"
        jobs[job_id]["error"] = str(exc)
        await _db_sync(job_id, status="failed", error=str(exc))
        await emit(0, "failed", f"Pipeline failed: {exc}", {"error": str(exc)})

    finally:
        await r.aclose()
