"""
Retrosynthesis API endpoint.

Uses AiZynthFinder if available, otherwise falls back to a rule-based approach
using RDKit reaction SMARTS for common disconnection rules.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, field_validator

logger = logging.getLogger(__name__)

router = APIRouter()

# ---------------------------------------------------------------------------
# Pydantic schemas
# ---------------------------------------------------------------------------

class RetrosynthesisRequest(BaseModel):
    smiles: str

    @field_validator("smiles")
    @classmethod
    def smiles_not_empty(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("SMILES string must not be empty")
        return v


class ReactionStep(BaseModel):
    reactants: list[str]
    product: str
    reaction: str
    confidence: float


class Route(BaseModel):
    steps: list[ReactionStep]
    score: float


class RetrosynthesisResponse(BaseModel):
    routes: list[Route]
    starting_materials: list[str]


# ---------------------------------------------------------------------------
# AiZynthFinder integration (optional)
# ---------------------------------------------------------------------------

def _run_aizynthfinder(smiles: str) -> RetrosynthesisResponse | None:
    """Try AiZynthFinder. Returns None if the library is not installed."""
    try:
        from aizynthfinder.aizynthfinder import AiZynthFinder  # type: ignore
    except ImportError:
        return None

    try:
        finder = AiZynthFinder()
        finder.target_smiles = smiles
        finder.tree_search()
        finder.build_routes()

        routes: list[Route] = []
        starting: list[str] = []

        for route in finder.routes:
            steps: list[ReactionStep] = []
            for node in route.get("reactions", []):
                reactant_smiles = [m.smiles for m in node.get("reactants", [])]
                product_smiles = node.get("product", {}).get("smiles", smiles)
                steps.append(
                    ReactionStep(
                        reactants=reactant_smiles,
                        product=product_smiles,
                        reaction=node.get("reaction_name", "unknown"),
                        confidence=float(node.get("prior", 0.5)),
                    )
                )
                starting.extend(reactant_smiles)
            routes.append(Route(steps=steps, score=float(route.get("score", 0.5))))

        return RetrosynthesisResponse(
            routes=routes,
            starting_materials=list(set(starting)),
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("AiZynthFinder failed: %s", exc)
        return None


# ---------------------------------------------------------------------------
# Rule-based retrosynthesis using RDKit
# ---------------------------------------------------------------------------

# Each entry: (name, reaction_smarts, confidence)
# The SMARTS follow the retrosynthetic convention:
#   product >> reactant1.reactant2
# We use RDKit RunReactants which expects forward reactions, so we write
# the "retro" transform as a forward reaction from the product fragment.
RETRO_RULES: list[tuple[str, str, float]] = [
    (
        "amide_bond_disconnection",
        # Amide C(=O)N  →  carboxylic acid + amine
        "[C:1](=[O:2])[N:3]>>[C:1](=[O:2])O.[N:3]",
        0.85,
    ),
    (
        "ester_bond_disconnection",
        # Ester C(=O)O-C  →  carboxylic acid + alcohol
        "[C:1](=[O:2])[O:3][C:4]>>[C:1](=[O:2])O.[O:3][C:4]",
        0.82,
    ),
    (
        "suzuki_coupling_disconnection",
        # Biaryl C-C  →  aryl-B(OH)2 + aryl-X (represented as aryl-Br)
        "[c:1][c:2]>>[c:1]B(O)O.[c:2]Br",
        0.78,
    ),
    (
        "reductive_amination_disconnection",
        # C-N where C is alpha to nothing special  →  aldehyde/ketone + amine
        "[C:1][N:2]>>[C:1]=O.[N:2]",
        0.72,
    ),
    (
        "williamson_ether_cleavage",
        # Ether C-O-C  →  alcohol + alkyl halide
        "[C:1][O:2][C:3]>>[C:1]O.[C:3]Br",
        0.70,
    ),
]


def _smiles_from_mol(mol: Any) -> str | None:
    """Safely convert an RDKit Mol to canonical SMILES."""
    try:
        from rdkit.Chem import MolToSmiles  # type: ignore
        return MolToSmiles(mol)
    except Exception:  # noqa: BLE001
        return None


def _apply_rule(
    mol: Any,
    name: str,
    smarts: str,
    confidence: float,
    product_smiles: str,
) -> ReactionStep | None:
    """Apply a single retrosynthetic rule to *mol*. Returns a step or None."""
    try:
        from rdkit.Chem import AllChem, MolFromSmiles  # type: ignore

        rxn = AllChem.ReactionFromSmarts(smarts)
        if rxn is None:
            return None

        products_sets = rxn.RunReactants((mol,))
        if not products_sets:
            return None

        # Take the first valid product set
        for product_set in products_sets:
            reactant_smiles: list[str] = []
            valid = True
            for p in product_set:
                try:
                    from rdkit.Chem import SanitizeMol  # type: ignore
                    SanitizeMol(p)
                    smi = _smiles_from_mol(p)
                    if smi:
                        reactant_smiles.append(smi)
                    else:
                        valid = False
                        break
                except Exception:  # noqa: BLE001
                    valid = False
                    break

            if valid and reactant_smiles:
                return ReactionStep(
                    reactants=reactant_smiles,
                    product=product_smiles,
                    reaction=name,
                    confidence=confidence,
                )
    except Exception as exc:  # noqa: BLE001
        logger.debug("Rule %s failed: %s", name, exc)

    return None


def _run_rule_based(smiles: str) -> RetrosynthesisResponse:
    """Rule-based retrosynthesis fallback using RDKit."""
    try:
        from rdkit.Chem import MolFromSmiles  # type: ignore
    except ImportError as exc:
        raise HTTPException(
            status_code=500,
            detail="RDKit is not installed. Cannot perform retrosynthesis.",
        ) from exc

    mol = MolFromSmiles(smiles)
    if mol is None:
        raise HTTPException(status_code=422, detail=f"Invalid SMILES: {smiles!r}")

    steps: list[ReactionStep] = []
    for name, smarts, confidence in RETRO_RULES:
        step = _apply_rule(mol, name, smarts, confidence, smiles)
        if step is not None:
            steps.append(step)

    routes: list[Route] = []
    starting: list[str] = []

    if steps:
        # Each applicable rule becomes its own single-step route
        for step in steps:
            routes.append(
                Route(
                    steps=[step],
                    score=step.confidence,
                )
            )
            starting.extend(step.reactants)

        # Sort routes by descending score
        routes.sort(key=lambda r: r.score, reverse=True)
    else:
        # No disconnections found — molecule is likely a building block
        logger.info("No retrosynthetic disconnections found for %s", smiles)

    return RetrosynthesisResponse(
        routes=routes,
        starting_materials=list(dict.fromkeys(starting)),  # deduplicate, preserve order
    )


# ---------------------------------------------------------------------------
# Endpoint
# ---------------------------------------------------------------------------

@router.post("/analyze", response_model=RetrosynthesisResponse)
def analyze_retrosynthesis(request: RetrosynthesisRequest) -> RetrosynthesisResponse:
    """
    Perform retrosynthetic analysis on a molecule.

    Tries AiZynthFinder first; falls back to RDKit rule-based disconnection
    if AiZynthFinder is not installed.
    """
    smiles = request.smiles

    # Attempt AiZynthFinder
    result = _run_aizynthfinder(smiles)
    if result is not None:
        return result

    # Fallback: rule-based RDKit approach
    return _run_rule_based(smiles)
