"""Molecule designer API — conversational molecule design with real scoring loops.

Unlike the main chat, this maintains a "working molecule" that evolves.
Each turn can: generate, modify, score (RDKit), dock (Vina), check safety (ADMET).
"""
import json
import logging

import httpx
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)
router = APIRouter()

OLLAMA_URL = "http://localhost:11434"
MODEL = "gemma3:12b"


class _SkipMol2Mol(Exception):
    """Sentinel raised when the directed-transform path already produced
    variants and the mol2mol fallback should be skipped."""
    pass


class DesignRequest(BaseModel):
    message: str
    smiles: str = ""
    gene: str = ""
    variant: str = ""
    history: list[dict] = Field(default_factory=list)
    goal: dict | None = None
    action: str | None = None  # explicit action override (skips intent detection)
    plan_mode: bool = False  # when true, LLM proposes a plan and waits for frontend approval
    exemplar_smiles: str | None = None  # when set, bias REINVENT4 sampling toward this reference


PLAN_ACTIONS = {
    "generate": "Generate new candidate molecules from scratch",
    "modify": "Modify the current molecule to improve it",
    "score": "Compute drug-likeness properties (QED, MW, Lipinski)",
    "dock": "Dock against the target protein",
    "admet": "Run ADMET safety prediction",
    "iterate": "Generate several variants and pick the best",
    "explain": "Explain the current molecule",
}


async def _propose_plan(message: str, smiles: str, goal: dict | None) -> list[dict]:
    """Ask the LLM to propose a numbered plan for a complex request.

    Returns a list of {id, action, description} steps. Each `action` must be
    one of PLAN_ACTIONS keys. Falls back to a single-step plan on failure.
    """
    goal_context = _format_goal_for_llm(goal)
    facts_block = _format_chemistry_facts(smiles)
    tools_list = "\n".join(f"- {k}: {v}" for k, v in PLAN_ACTIONS.items())
    prompt = f"""You are a molecule design planner. Break the user's request into 2-5
actionable steps using ONLY the tools below.

TOOLS:
{tools_list}

Current molecule SMILES: {smiles or '(none)'}
{facts_block}
{goal_context}

User request: {message}

Return JSON in this exact shape:
{{"steps": [
  {{"action": "generate", "description": "one-line human description"}},
  ...
]}}

Keep it minimal — only include steps directly needed for this request."""

    plan = await _ask_llm_json(prompt)
    if not plan or not isinstance(plan.get("steps"), list):
        # Fallback: one-step plan from heuristic action detection.
        return [{
            "id": "step-1",
            "action": "modify" if smiles else "generate",
            "description": "Direct execution (plan generation failed)",
        }]
    steps = []
    for i, raw in enumerate(plan["steps"][:6]):
        action = str(raw.get("action", "")).strip().lower()
        if action not in PLAN_ACTIONS:
            continue
        steps.append({
            "id": f"step-{i+1}",
            "action": action,
            "description": str(raw.get("description", PLAN_ACTIONS[action]))[:160],
        })
    if not steps:
        steps = [{
            "id": "step-1",
            "action": "modify" if smiles else "generate",
            "description": "Direct execution",
        }]
    return steps


class PlanRequest(BaseModel):
    message: str
    smiles: str = ""
    goal: dict | None = None


class ReviewRequest(BaseModel):
    smiles: str
    reviewers: list[str] | None = None  # subset of [pharma, safety, synthesis, novelty]
    goal: dict | None = None


class DiffRequest(BaseModel):
    smiles_a: str
    smiles_b: str
    width: int = 400
    height: int = 280


class TransformRequest(BaseModel):
    smiles: str
    instruction: str | None = None  # natural-language instruction
    transform: str | None = None    # explicit transform name (skips classifier)


# Verbs that signal a directed-chemistry intent rather than property
# optimization. When iterate is called with one of these in the instruction
# AND the message mentions a chemistry term, we route to transforms instead
# of REINVENT4 mol2mol.
DIRECTED_VERBS = (
    "add", "install", "graft", "replace", "swap", "convert",
    "demethylate", "methylate", "fluorinate", "cap", "extend",
)
CHEMISTRY_TERMS = (
    "amine", "amide", "warhead", "acrylamide", "chloroacetamide",
    "vinyl sulfone", "michael", "covalent", "phenol", "nitrile",
    "tetrazole", "trifluoromethyl", "cf3", "morpholine", "piperazine",
    "pyridine", "fluorine", "chloride", "methoxy", "hydroxyl",
    "linker", "methylene", "ester", "warhead",
)


def _is_directed_chemistry_instruction(instruction: str) -> bool:
    if not instruction:
        return False
    lower = instruction.lower()
    return any(v in lower for v in DIRECTED_VERBS) and any(
        t in lower for t in CHEMISTRY_TERMS
    )


async def _classify_transform_intent(instruction: str, smiles: str) -> list[str]:
    """Ask the LLM to map a free-text instruction to one or more transform
    names from the registry. Returns a list of transform names that exist
    in REGISTRY; never invents new ones.
    """
    try:
        from app.designer.transforms import REGISTRY, catalog_for_llm
    except Exception:
        return []
    catalog = catalog_for_llm()
    facts = _format_chemistry_facts(smiles)
    prompt = f"""You are a medicinal chemistry intent classifier. Map the user's
instruction to ONE OR MORE transforms from the registry below. Use ONLY
transform names that appear in the registry — never invent new names.

REGISTRY:
{catalog}

{facts}

User instruction: {instruction}

Return JSON in this exact shape:
{{"transforms": ["transform_name_1", "transform_name_2"]}}

If no registry entry matches the instruction, return {{"transforms": []}}."""
    raw = await _ask_llm_json(prompt)
    if not raw or not isinstance(raw.get("transforms"), list):
        return []
    valid = [
        str(t).strip()
        for t in raw["transforms"]
        if isinstance(t, str) and str(t).strip() in REGISTRY
    ]
    return valid


@router.post("/transform", summary="Apply a directed medicinal-chemistry transform")
async def designer_transform(request: TransformRequest):
    """Apply a chemistry transform to a SMILES.

    Two modes:
    1. Explicit: pass `transform` to apply that transform directly.
    2. Inferred: pass `instruction` to have the LLM classify the intent
       against the registry and apply the matched transform(s).
    """
    try:
        from app.designer.transforms import REGISTRY, apply, list_transforms
        if request.transform:
            result = apply(request.transform, request.smiles)
            return {"results": [result.to_dict()]}
        if request.instruction:
            names = await _classify_transform_intent(request.instruction, request.smiles)
            if not names:
                return {
                    "results": [],
                    "error": "No matching transform — try a more specific instruction",
                }
            results = [apply(n, request.smiles).to_dict() for n in names]
            return {"results": results}
        # No instruction or transform → list the catalog
        return {
            "catalog": [
                {"name": t.name, "description": t.description, "category": t.category}
                for t in list_transforms()
            ],
        }
    except Exception as e:
        logger.warning("Transform failed: %s", e)
        return {"results": [], "error": str(e)[:160]}


class StructureRequest(BaseModel):
    gene: str


@router.post("/structure", summary="Ensure a PDB exists for a target — fetch from AlphaFold/PDB if needed")
async def designer_structure(request: StructureRequest):
    """Try local cache → AlphaFold → RCSB. Return availability + binding site info."""
    try:
        from app.designer.structure_fetcher import (
            ensure_structure_with_source, last_error, binding_site,
        )
        path, source = await ensure_structure_with_source(request.gene)
        if not path:
            return {
                "available": False,
                "error": last_error(request.gene) or "Structure not found",
            }
        # Resolve uid for binding-site lookup
        uid = ""
        try:
            from app.pipeline.local_uniprot import resolve_gene
            uid = (resolve_gene(request.gene) or request.gene).upper()
        except Exception:
            uid = request.gene.upper()
        site = binding_site(uid)
        return {
            "available": True,
            "uid": uid,
            "source": source,
            "binding_site": site,
            "path": path,
        }
    except Exception as e:
        logger.warning("Structure fetch failed: %s", e)
        return {"available": False, "error": str(e)[:160]}


class FactsRequest(BaseModel):
    smiles: str


@router.post("/facts", summary="Compute deterministic RDKit chemistry facts")
async def designer_facts(request: FactsRequest):
    """Return scaffold class, ring systems, functional groups, and properties
    for a SMILES — deterministic, RDKit-grounded, no LLM."""
    try:
        from app.designer.chemistry_facts import analyze
        return {"facts": analyze(request.smiles).to_dict()}
    except Exception as e:
        logger.warning("Facts analysis failed: %s", e)
        return {"facts": None, "error": str(e)[:120]}


class JobCreateRequest(BaseModel):
    kind: str  # currently only "reinvent"
    smiles: str | None = None
    n: int = 50


@router.post("/jobs", summary="Start a background job")
async def jobs_create(request: JobCreateRequest):
    """Spawn a long-running background task and return its job id."""
    from app.designer.jobs import schedule_job, reinvent_staged_learning
    if request.kind == "reinvent":
        job = schedule_job(
            "reinvent",
            lambda j: reinvent_staged_learning(j, request.smiles, request.n),
        )
        return {"job": job.to_dict()}
    return {"error": f"Unknown job kind: {request.kind}"}


@router.get("/jobs", summary="List background jobs")
async def jobs_list():
    from app.designer.jobs import registry
    return {"jobs": [j.to_dict() for j in registry.list()]}


@router.get("/jobs/{job_id}", summary="Get status of a background job")
async def jobs_get(job_id: str):
    from app.designer.jobs import registry
    job = registry.get(job_id)
    if not job:
        return {"error": "Not found"}
    return {"job": job.to_dict()}


@router.post("/jobs/{job_id}/cancel", summary="Cancel a running job")
async def jobs_cancel(job_id: str):
    from app.designer.jobs import registry
    return {"cancelled": registry.cancel(job_id)}


@router.delete("/jobs/{job_id}", summary="Delete a finished job from the registry")
async def jobs_delete(job_id: str):
    from app.designer.jobs import registry
    return {"deleted": registry.delete(job_id)}


@router.post("/diff", summary="Render a two-molecule atom-level diff as SVG")
async def designer_diff(request: DiffRequest):
    """Compute MCS between two molecules and return two colored SVGs.

    Colors follow the Helix colorblind-safe palette:
      blue   = atoms shared with the MCS (common scaffold)
      orange = atoms removed (present in A but not in B)
      amber  = atoms added (present in B but not in A)
    """
    try:
        from rdkit import Chem
        from rdkit.Chem import AllChem, Draw
        from rdkit.Chem.Draw import rdMolDraw2D
        from rdkit.Chem import rdFMCS

        mol_a = Chem.MolFromSmiles(request.smiles_a)
        mol_b = Chem.MolFromSmiles(request.smiles_b)
        if mol_a is None or mol_b is None:
            return {"error": "Could not parse SMILES"}

        mcs = rdFMCS.FindMCS([mol_a, mol_b], timeout=5)
        mcs_mol = Chem.MolFromSmarts(mcs.smartsString) if mcs.smartsString else None

        # Hex colors (R, G, B, A) tuples in RDKit draw colors
        BLUE = (0.231, 0.510, 0.965, 0.45)   # #3b82f6 @ 45%
        ORANGE = (0.976, 0.451, 0.086, 0.55)  # #f97316 @ 55%
        AMBER = (0.961, 0.620, 0.043, 0.55)   # #f59e0b @ 55%

        def _render(mol, common_atoms: set[int], highlight_color: tuple) -> tuple[str, list[int], list[int]]:
            """Return (svg, kept_atoms, changed_atoms)."""
            all_atoms = set(range(mol.GetNumAtoms()))
            kept = sorted(common_atoms)
            changed = sorted(all_atoms - common_atoms)
            atom_colors: dict[int, tuple] = {}
            for a in kept:
                atom_colors[a] = BLUE
            for a in changed:
                atom_colors[a] = highlight_color
            highlight = list(kept) + list(changed)
            try:
                AllChem.Compute2DCoords(mol)
            except Exception:
                pass
            drawer = rdMolDraw2D.MolDraw2DSVG(request.width, request.height)
            drawer.drawOptions().addAtomIndices = False
            rdMolDraw2D.PrepareAndDrawMolecule(
                drawer, mol,
                highlightAtoms=highlight,
                highlightAtomColors=atom_colors,
            )
            drawer.FinishDrawing()
            return drawer.GetDrawingText(), kept, changed

        common_a: set[int] = set()
        common_b: set[int] = set()
        if mcs_mol is not None:
            match_a = mol_a.GetSubstructMatch(mcs_mol)
            match_b = mol_b.GetSubstructMatch(mcs_mol)
            common_a = set(match_a)
            common_b = set(match_b)

        svg_a, kept_a, changed_a = _render(mol_a, common_a, ORANGE)
        svg_b, kept_b, changed_b = _render(mol_b, common_b, AMBER)

        return {
            "svg_a": svg_a,
            "svg_b": svg_b,
            "shared_atoms": len(common_a),
            "removed_atoms": len(changed_a),
            "added_atoms": len(changed_b),
            "mcs_smarts": mcs.smartsString or "",
        }
    except Exception as e:
        logger.warning("Diff failed: %s", e)
        return {"error": str(e)[:160]}


@router.post("/review", summary="Run specialized reviewer subagents on a molecule")
async def designer_review(request: ReviewRequest):
    """Run pharma / safety / synthesis / novelty reviewers in parallel."""
    if not request.smiles:
        return {"reports": [], "error": "No SMILES provided"}
    try:
        from app.designer.reviewers import run_reviews, REVIEWERS
        reports = await run_reviews(
            request.smiles,
            reviewers=request.reviewers,
            goal=request.goal,
        )
        return {
            "reports": reports,
            "available": list(REVIEWERS.keys()),
        }
    except Exception as e:
        logger.warning("Review failed: %s", e)
        return {"reports": [], "error": str(e)[:120]}


@router.post("/plan", summary="Propose a multi-step plan for a complex design request")
async def designer_plan(request: PlanRequest):
    """Return a JSON plan the frontend can render for user approval."""
    try:
        steps = await _propose_plan(request.message, request.smiles, request.goal)
        return {"steps": steps, "actions": PLAN_ACTIONS}
    except Exception as e:
        logger.warning("Plan generation failed: %s", e)
        return {"steps": [], "error": str(e)[:120]}


class ConditionDefaultsRequest(BaseModel):
    condition: str


class StarterRequest(BaseModel):
    condition: str | None = None
    targets: list[str] = Field(default_factory=list)
    effects: list[str] = Field(default_factory=list)
    avoid: list[str] = Field(default_factory=list)
    prefer: list[str] = Field(default_factory=list)
    limit: int = 5


@router.post("/starters", summary="Suggest FDA drug starting points for a design goal")
async def designer_starters(request: StarterRequest):
    """Return 3-5 FDA-approved drugs that are good starting points for the
    user's current design goal. Ranked by target fit, condition fit,
    prefer/avoid tags, and QED as a tiebreak."""
    try:
        from app.designer.drug_starters import rank_starters
        results = rank_starters(
            condition=request.condition,
            targets=request.targets,
            effects=request.effects,
            avoid=request.avoid,
            prefer=request.prefer,
            limit=request.limit,
        )
        return {"starters": results, "total": len(results)}
    except Exception as e:
        logger.warning("Starter lookup failed: %s", e)
        return {"starters": [], "total": 0, "error": str(e)[:120]}


@router.post("/condition-defaults", summary="Get suggested avoid/prefer for a condition")
async def condition_defaults(request: ConditionDefaultsRequest):
    """Look up clinical guidance for a disease/condition.

    Returns suggested drugs to avoid and preferred alternatives.
    Frontend uses this to auto-populate the Goal Builder.
    """
    try:
        from app.chat.disease_engine import get_disease_engine
        engine = get_disease_engine()
        disease = engine.lookup(request.condition)
        if not disease or not disease.get("brief"):
            return {"avoid": [], "prefer": [], "brief": None}

        # Extract drug class names from the rich text
        avoid_list = disease.get("avoid_drugs", [])
        safer_list = disease.get("safer_drugs", [])

        # Map common avoid mentions to known goal chip presets
        AVOID_MAP = {
            "nsaid": "NSAIDs",
            "fluoroquinolone": "Fluoroquinolones",
            "sulfonamide": "Sulfonamides",
            "barbiturate": "Barbiturates",
            "herg": "hERG inhibition",
            "bbb": "BBB penetration",
            "ames": "AMES mutagenicity",
            "dili": "DILI risk",
            "carcinog": "Carcinogenicity",
            "cyp3a4": "CYP3A4 inhibition",
            "cyp2d6": "CYP2D6 inhibition",
        }

        avoid_chips = set()
        for item in avoid_list:
            item_lower = item.lower()
            for key, chip in AVOID_MAP.items():
                if key in item_lower:
                    avoid_chips.add(chip)

        return {
            "brief": disease["brief"],
            "avoid": sorted(avoid_chips),
            "prefer": ["Lipinski compliance", "Oral bioavailability"],  # safe default
            "raw_avoid": avoid_list[:5],  # full strings for reference
            "raw_safer": safer_list[:5],
        }
    except Exception as e:
        logger.warning("Condition defaults lookup failed: %s", e)
        return {"avoid": [], "prefer": [], "error": str(e)[:100]}


def _format_chemistry_facts(smiles: str) -> str:
    """Compute deterministic RDKit facts for a SMILES and format them as
    a ground-truth block to inject into LLM prompts. Empty string if no
    SMILES is provided so we don't inflate every prompt unnecessarily.
    """
    if not smiles:
        return ""
    try:
        from app.designer.chemistry_facts import analyze, format_for_llm
        return format_for_llm(analyze(smiles))
    except Exception as e:
        logger.debug("chem facts unavailable: %s", e)
        return ""


def _format_goal_for_llm(goal: dict | None) -> str:
    """Format the design goal as a clear instruction block for the LLM."""
    if not goal:
        return ""
    parts = []
    if goal.get("conditions"):
        parts.append(f"Patient condition(s): {', '.join(goal['conditions'])}")
    if goal.get("targets"):
        parts.append(f"Target gene(s): {', '.join(goal['targets'])}")
    if goal.get("effects"):
        parts.append(f"Desired effect(s): {', '.join(goal['effects'])}")
    if goal.get("avoid"):
        parts.append(f"AVOID: {', '.join(goal['avoid'])}")
    if goal.get("prefer"):
        parts.append(f"PREFER: {', '.join(goal['prefer'])}")
    if not parts:
        return ""
    return "DESIGN GOAL — every design decision must respect these constraints:\n" + "\n".join(f"- {p}" for p in parts)


def _tool_call(name: str, args: str = "") -> dict:
    return {"type": "tool_call", "name": name, "args": args}

def _tool_result(name: str, summary: str) -> dict:
    return {"type": "tool_result", "name": name, "summary": summary}

def _text_delta(content: str) -> dict:
    return {"type": "text_delta", "content": content}

def _text_end() -> dict:
    return {"type": "text_end"}

def _molecule(smiles: str, properties: dict | None = None, label: str = "") -> dict:
    return {"type": "molecule", "smiles": smiles, "properties": properties, "label": label}


async def _ask_llm(prompt: str, system: str = "") -> str:
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(f"{OLLAMA_URL}/api/generate", json={
                "model": MODEL, "prompt": prompt, "system": system,
                "stream": False, "options": {"temperature": 0.2, "num_predict": 200},
            })
            return resp.json().get("response", "").strip()
    except:
        return ""


async def _ask_llm_json(prompt: str) -> dict | None:
    raw = await _ask_llm(prompt, "Return valid JSON only. No explanation.")
    try:
        start, end = raw.find("{"), raw.rfind("}") + 1
        if start >= 0 and end > start:
            return json.loads(raw[start:end])
    except:
        pass
    return None


def _score_molecule(smiles: str) -> dict | None:
    """Score a molecule with RDKit. Returns properties or None."""
    try:
        from rdkit import Chem
        from rdkit.Chem import Descriptors, QED, AllChem
        import sys, os
        sys.path.append(os.path.join(os.path.dirname(__file__), "..", ".."))

        mol = Chem.MolFromSmiles(smiles)
        if not mol:
            return None

        from rdkit import RDConfig
        sys.path.append(os.path.join(RDConfig.RDContribDir, "SA_Score"))
        import sascorer

        return {
            "mol_weight": round(Descriptors.MolWt(mol), 1),
            "logp": round(Descriptors.MolLogP(mol), 2),
            "qed": round(QED.qed(mol), 3),
            "sa_score": round(sascorer.calculateScore(mol), 2),
            "hbd": Descriptors.NumHDonors(mol),
            "hba": Descriptors.NumHAcceptors(mol),
            "tpsa": round(Descriptors.TPSA(mol), 1),
            "lipinski": Descriptors.MolWt(mol) <= 500 and Descriptors.MolLogP(mol) <= 5 and Descriptors.NumHDonors(mol) <= 5 and Descriptors.NumHAcceptors(mol) <= 10,
        }
    except Exception as e:
        logger.warning("Scoring failed: %s", e)
        return None


async def _dock_molecule(smiles: str, gene: str) -> float | None:
    """Quick dock against the protein, auto-fetching the structure if needed.

    Falls through local cache → AlphaFold → RCSB PDB. The actual dock call
    still uses the existing layer4_scoring.dock_molecule pipeline.
    """
    try:
        from app.designer.structure_fetcher import ensure_structure
        pdb_path = await ensure_structure(gene)
        if not pdb_path:
            return None

        from rdkit import Chem
        from app.pipeline.layer4_scoring import dock_molecule
        mol = Chem.MolFromSmiles(smiles)
        if not mol:
            return None
        return dock_molecule(mol, pdb_path)
    except Exception as e:
        logger.debug("Docking failed: %s", e)
        return None


async def _predict_admet(smiles: str) -> dict | None:
    try:
        from app.pipeline.layer4_scoring import predict_admet
        return predict_admet(smiles)
    except:
        return None


@router.post("/stream")
async def design_stream(request: DesignRequest):
    """Stream molecule design with visible tool calls."""

    async def generate():
        smiles = request.smiles
        message = request.message.strip()
        gene = request.gene
        variant = request.variant
        goal = request.goal
        history_text = "\n".join(f"{m.get('role','user')}: {m.get('content','')[:150]}" for m in request.history[-6:])

        # Goal context for LLM synthesis
        goal_context = _format_goal_for_llm(goal)

        # If goal specifies a target gene and request didn't, use it
        if goal and goal.get("targets") and not gene:
            gene = goal["targets"][0]

        # Step 1: Explicit action override (from slash commands) skips intent detection
        if request.action and request.action in ("score", "iterate", "admet", "dock", "generate", "modify", "explain"):
            action = request.action
        else:
            msg_lower = message.lower()
            if any(w in msg_lower for w in ["score", "properties", "drug-like", "lipinski"]):
                action = "score"
            elif any(w in msg_lower for w in ["dock", "binding", "bind", "vina"]):
                action = "dock"
            elif any(w in msg_lower for w in ["safety", "admet", "toxic", "herg", "ames"]):
                action = "admet"
            elif any(w in msg_lower for w in ["variant", "iterate", "alternatives", "generate 3", "generate 5", "try different", "pick the best"]):
                action = "iterate"
            elif not smiles or any(w in msg_lower for w in ["design", "create", "make me", "start with", "generate a", "build"]):
                action = "generate"
            elif any(w in msg_lower for w in ["modify", "add", "remove", "replace", "change", "improve", "make it", "better", "more"]):
                action = "modify"
            else:
                # LLM fallback for ambiguous
                intent_prompt = f"""Current molecule: {smiles or 'none'}
User says: {message}
Return JSON: {{"action": "generate|modify|score|dock|admet|iterate|explain"}}"""
                intent = await _ask_llm_json(intent_prompt)
                action = intent.get("action", "modify" if smiles else "generate") if intent else ("modify" if smiles else "generate")

        yield f"data: {json.dumps(_tool_call('Planning', f'{action}: {message[:40]}'))}\n\n"
        yield f"data: {json.dumps(_tool_result('Planning', f'Action: {action}'))}\n\n"

        # Step 2: Execute action
        if action in ("generate", "modify"):
            # If no SMILES yet, use REINVENT4 sampling for generation (produces valid SMILES).
            # When `exemplar_smiles` is supplied, route through the biased
            # generation wrapper which post-hoc ranks candidates by Tanimoto
            # similarity to the exemplar instead of by QED alone.
            if not smiles and action == "generate":
                exemplar = request.exemplar_smiles
                if exemplar:
                    yield f"data: {json.dumps(_tool_call('REINVENT4 Biased Sampling', f'exemplar={exemplar[:40]}'))}\n\n"
                else:
                    yield f"data: {json.dumps(_tool_call('REINVENT4 Sampling', 'generating candidates'))}\n\n"
                try:
                    import asyncio as _aio
                    if exemplar:
                        from app.designer.biased_generation import generate_biased
                        candidates = await _aio.wait_for(
                            generate_biased(
                                exemplar_smiles=exemplar,
                                n_candidates=20,
                                top_k=5,
                            ),
                            timeout=30.0,
                        )
                    else:
                        from app.pipeline.layer3_generation import generate_molecules
                        candidates = await _aio.wait_for(
                            generate_molecules({}, {}, use_mocks=False, n=5, mode="sampling"),
                            timeout=15.0,
                        )
                    if candidates:
                        # Pick the most drug-like one (or, when biased, the closest to exemplar — already top-ranked)
                        best = None
                        best_qed = 0
                        if exemplar and "tanimoto_to_exemplar" in candidates[0]:
                            # Already ranked by similarity; take #1 directly
                            best = candidates[0]["smiles"]
                            best_qed = (_score_molecule(best) or {}).get("qed", 0)
                        else:
                            for cand in candidates:
                                props = _score_molecule(cand["smiles"])
                                if props and props["qed"] > best_qed:
                                    best = cand["smiles"]
                                    best_qed = props["qed"]
                        if best:
                            smiles = best
                            props = _score_molecule(smiles)
                            label = (
                                f'Biased: top of {len(candidates)}, QED={best_qed:.3f}'
                                if exemplar
                                else f'Generated {len(candidates)} candidates, picked best (QED={best_qed:.3f})'
                            )
                            tag = "REINVENT4 Biased Sampling" if exemplar else "REINVENT4 Sampling"
                            yield f"data: {json.dumps(_tool_result(tag, label))}\n\n"
                            yield f"data: {json.dumps(_tool_call('RDKit Scoring', smiles[:40]))}\n\n"
                            if props:
                                qed = props['qed']
                                mw = props['mol_weight']
                                sa = props['sa_score']
                                yield f"data: {json.dumps(_tool_result('RDKit Scoring', f'QED={qed:.3f} MW={mw:.0f} SA={sa:.1f}'))}\n\n"
                            yield f"data: {json.dumps(_molecule(smiles, props, 'REINVENT4 Generated'))}\n\n"
                except Exception as e:
                    yield f"data: {json.dumps(_tool_result('REINVENT4 Sampling', f'Failed: {e}'))}\n\n"

            # If REINVENT4 didn't produce anything and we still have no molecule, try a second batch
            if not smiles:
                yield f"data: {json.dumps(_tool_call('REINVENT4 Retry', 'generating more candidates'))}\n\n"
                try:
                    from app.pipeline.layer3_generation import generate_molecules as gen_mols2
                    cands2 = await gen_mols2({}, {}, use_mocks=False, n=20, mode="sampling")
                    if cands2:
                        best2 = max(cands2, key=lambda c: (_score_molecule(c["smiles"]) or {}).get("qed", 0))
                        smiles = best2["smiles"]
                        props2 = _score_molecule(smiles)
                        yield f"data: {json.dumps(_tool_result('REINVENT4 Retry', f'Best of {len(cands2)}'))}\n\n"
                        yield f"data: {json.dumps(_molecule(smiles, props2, 'Generated'))}\n\n"
                except Exception as e2:
                    yield f"data: {json.dumps(_tool_result('REINVENT4 Retry', f'Failed: {e2}'))}\n\n"

            # For modifications: use REINVENT4 Mol2Mol to generate similar molecules
            if action == "modify" and smiles:
                yield f"data: {json.dumps(_tool_call('REINVENT4 Mol2Mol', 'generating variants'))}\n\n"
                try:
                    from app.pipeline.lead_optimization import run_mol2mol
                    variants = await run_mol2mol([smiles], n=5)
                    if variants:
                        scored_v = []
                        for v in variants:
                            vp = _score_molecule(v["smiles"])
                            if vp and v["smiles"] != smiles:
                                scored_v.append((v["smiles"], vp))
                        if scored_v:
                            best_s, best_p = max(scored_v, key=lambda x: x[1]["qed"])
                            smiles = best_s
                            bq = best_p['qed']
                            yield f"data: {json.dumps(_tool_result('REINVENT4 Mol2Mol', f'Best variant QED={bq:.3f}'))}\n\n"
                            yield f"data: {json.dumps(_molecule(smiles, best_p, 'Modified'))}\n\n"
                        else:
                            yield f"data: {json.dumps(_tool_result('REINVENT4 Mol2Mol', 'No better variants'))}\n\n"
                except Exception as e:
                    yield f"data: {json.dumps(_tool_result('REINVENT4 Mol2Mol', f'{e}'))}\n\n"

        elif action == "score" and smiles:
            yield f"data: {json.dumps(_tool_call('RDKit Scoring', smiles[:40]))}\n\n"
            props = _score_molecule(smiles)
            if props:
                yield f"data: {json.dumps(_tool_result('RDKit Scoring', f"QED={props['qed']:.3f} MW={props['mol_weight']:.0f} Lipinski={props['lipinski']}"))}\n\n"
                yield f"data: {json.dumps(_molecule(smiles, props, 'Current'))}\n\n"
            else:
                yield f"data: {json.dumps(_tool_result('RDKit Scoring', 'Failed'))}\n\n"

        elif action == "dock" and smiles and gene:
            yield f"data: {json.dumps(_tool_call('AutoDock Vina', f'{gene}'))}\n\n"
            affinity = await _dock_molecule(smiles, gene)
            if affinity is not None:
                yield f"data: {json.dumps(_tool_result('AutoDock Vina', f'{affinity:.2f} kcal/mol'))}\n\n"
            else:
                yield f"data: {json.dumps(_tool_result('AutoDock Vina', 'No structure available for docking'))}\n\n"

        elif action == "admet" and smiles:
            yield f"data: {json.dumps(_tool_call('ADMET-AI', smiles[:40]))}\n\n"
            admet = await _predict_admet(smiles)
            if admet:
                herg = admet.get("herg_inhibitor", 0)
                bioav = admet.get("bioavailability", 0)
                yield f"data: {json.dumps(_tool_result('ADMET-AI', f'hERG={herg:.2f} BioAv={bioav:.2f}'))}\n\n"
            else:
                yield f"data: {json.dumps(_tool_result('ADMET-AI', 'Failed'))}\n\n"

        elif action == "iterate" and smiles:
            # Branch on instruction shape:
            #   - "add an acrylamide warhead" → directed transform pipeline
            #   - "improve QED" / "make it more drug-like" → REINVENT4 mol2mol
            # The directed branch uses RDKit reactions and is deterministic;
            # mol2mol is for property-driven free iteration.
            directed_handled = False
            variants = []
            if _is_directed_chemistry_instruction(message):
                yield f"data: {json.dumps(_tool_call('Directed Iterate', 'Classifying instruction → transforms'))}\n\n"
                names = await _classify_transform_intent(message, smiles)
                if names:
                    from app.designer.transforms import apply as apply_transform
                    for n in names:
                        yield f"data: {json.dumps(_tool_call(f'Transform: {n}', smiles[:40]))}\n\n"
                        result = apply_transform(n, smiles)
                        if result.success:
                            for prod in result.products[:3]:
                                props = _score_molecule(prod)
                                if props:
                                    variants.append({
                                        "smiles": prod,
                                        "properties": props,
                                        "transform": n,
                                    })
                            yield f"data: {json.dumps(_tool_result(f'Transform: {n}', f'{len(result.products)} product(s)'))}\n\n"
                        else:
                            yield f"data: {json.dumps(_tool_result(f'Transform: {n}', f'Failed: {result.error}'))}\n\n"
                    if variants:
                        best = max(variants, key=lambda v: v["properties"]["qed"])
                        smiles = best["smiles"]
                        label = f"Transform: {best.get('transform','directed')}"
                        yield f"data: {json.dumps(_molecule(smiles, best['properties'], label))}\n\n"
                        directed_handled = True
                else:
                    yield f"data: {json.dumps(_tool_result('Directed Iterate', 'No matching transform — falling back to mol2mol'))}\n\n"

            if directed_handled:
                pass  # Skip the mol2mol path
            else:
                yield f"data: {json.dumps(_tool_call('RL Iterate', 'Generating variants with REINVENT4 + scoring'))}\n\n"

            # Step 1: Generate structural variants via Mol2Mol
            try:
                if directed_handled:
                    raise _SkipMol2Mol()
                from app.pipeline.lead_optimization import run_mol2mol
                mol2mol_results = await run_mol2mol([smiles], n=8)
                if mol2mol_results:
                    yield f"data: {json.dumps(_tool_result('RL Iterate', f'REINVENT4 generated {len(mol2mol_results)} variants'))}\n\n"
                    for v in mol2mol_results:
                        if v["smiles"] != smiles:
                            props = _score_molecule(v["smiles"])
                            if props:
                                variants.append({"smiles": v["smiles"], "properties": props})
            except _SkipMol2Mol:
                # Directed transforms already produced variants — skip the
                # mol2mol fallback entirely.
                pass
            except Exception as e:
                yield f"data: {json.dumps(_tool_result('RL Iterate', f'Mol2Mol failed ({e}), falling back to LLM'))}\n\n"

            # Fallback: LLM-generated variants if Mol2Mol failed
            if not variants:
                for i in range(3):
                    vp = f"""Modify this molecule to be a better drug candidate. Variant {i+1}/3.
SMILES: {smiles}
Target: {gene}
Return JSON: {{"smiles": "VALID_SMILES", "change": "what changed"}}"""
                    vr = await _ask_llm_json(vp)
                    if vr and vr.get("smiles"):
                        from rdkit import Chem
                        mol = Chem.MolFromSmiles(vr["smiles"])
                        if mol:
                            vs = Chem.MolToSmiles(mol)
                            props = _score_molecule(vs)
                            if props:
                                variants.append({"smiles": vs, "properties": props})

            if variants:
                # Step 2: Score all variants with Vina docking (if gene available)
                if gene:
                    yield f"data: {json.dumps(_tool_call('Vina Docking', f'Scoring {len(variants)} variants'))}\n\n"
                    for v in variants:
                        affinity = await _dock_molecule(v["smiles"], gene)
                        if affinity is not None:
                            v["properties"]["binding_affinity"] = affinity

                # Step 3: Score with ADMET
                yield f"data: {json.dumps(_tool_call('ADMET-AI', f'Safety check on {len(variants)} variants'))}\n\n"
                for v in variants:
                    admet = await _predict_admet(v["smiles"])
                    if admet:
                        v["properties"]["admet"] = admet

                # Step 4: Rank by composite score (binding 40% + QED 30% + safety 30%)
                for v in variants:
                    p = v["properties"]
                    ba = p.get("binding_affinity", -6.0)
                    binding_norm = max(0, min(1, (ba - (-4)) / (-12 - (-4))))
                    qed_norm = p.get("qed", 0)
                    admet = p.get("admet", {})
                    tox = [
                        1.0 if admet.get("herg_inhibitor", 1) < 0.5 else 0.0,
                        1.0 if admet.get("ames_mutagenicity", 1) < 0.5 else 0.0,
                        1.0 if admet.get("dili_risk", 1) < 0.5 else 0.0,
                    ]
                    safety_norm = sum(tox) / len(tox) if tox else 0.5
                    v["composite"] = round(0.4 * binding_norm + 0.3 * qed_norm + 0.3 * safety_norm, 4)

                variants.sort(key=lambda x: x.get("composite", 0), reverse=True)
                yield f"data: {json.dumps(_tool_result('RL Iterate', f'{len(variants)} variants ranked by composite score'))}\n\n"

                # Show top variants
                for v in variants[:5]:
                    label = f"Score={v.get('composite', 0):.3f}"
                    if v["properties"].get("binding_affinity"):
                        label += f" Vina={v['properties']['binding_affinity']:.1f}"
                    yield f"data: {json.dumps(_molecule(v['smiles'], v['properties'], label))}\n\n"

                # Pick best
                smiles = variants[0]["smiles"]
            else:
                yield f"data: {json.dumps(_tool_result('RL Iterate', 'No valid variants generated'))}\n\n"

        # Step 3: LLM synthesis
        context = f"Current molecule: {smiles}\n"
        props = _score_molecule(smiles) if smiles else None
        if props:
            context += f"Properties: MW={props['mol_weight']}, QED={props['qed']}, SA={props['sa_score']}\n"

        # Inject design goal context AND deterministic chemistry facts so the
        # LLM cannot hallucinate scaffold names. The synth_prompt instructs
        # the model to use ONLY the listed ring systems / functional groups.
        goal_block = f"\n{goal_context}\n" if goal_context else ""
        facts_block = _format_chemistry_facts(smiles)

        synth_prompt = f"""{history_text}
{context}{goal_block}
{facts_block}
Action taken: {action}
User asked: {message}

Write a brief response (2-3 sentences) about what was done and suggest a next step. If a design goal is set, reference how this molecule satisfies (or fails) the constraints. When naming chemistry, use ONLY the ring systems and functional groups listed in the GROUND TRUTH block above — do not invent scaffold names."""

        async with httpx.AsyncClient(timeout=20) as client:
            try:
                async with client.stream("POST", f"{OLLAMA_URL}/api/generate", json={
                    "model": MODEL, "prompt": synth_prompt,
                    "system": "You are a medicinal chemist. Be concise and specific. Reference the molecule properties. Never invent scaffold class names — use only what RDKit ground truth provides.",
                    "stream": True, "options": {"temperature": 0.3, "num_predict": 150},
                }) as resp:
                    async for line in resp.aiter_lines():
                        if line:
                            try:
                                data = json.loads(line)
                                if data.get("response"):
                                    yield f"data: {json.dumps(_text_delta(data['response']))}\n\n"
                                if data.get("done"):
                                    break
                            except:
                                continue
            except:
                yield f"data: {json.dumps(_text_delta('Could not generate summary.'))}\n\n"

        yield f"data: {json.dumps(_text_end())}\n\n"
        yield f"data: {json.dumps({'type': 'state', 'smiles': smiles})}\n\n"
        yield f"data: {json.dumps({'type': 'done'})}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
