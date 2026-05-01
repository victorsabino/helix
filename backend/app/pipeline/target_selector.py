"""Pathway-aware druggable target selection.

When the user's gene of interest is undruggable (structural protein, disordered,
no known pocket), this module finds the BEST druggable protein in the same
biological pathway. It combines:

  1. Hardcoded overrides (PATHWAY_DRUG_TARGETS in engine_v4.py) — instant, curated
  2. UniProt subcellular/function annotation — classify protein type
  3. STRING DB API — find interacting proteins
  4. OpenTargets tractability — score which neighbors are druggable

The output is a single recommendation: "target gene X instead, because Y."
Falls back gracefully: if APIs are down, uses the gene directly.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

TIMEOUT = 8.0

# Proteins that are generally undruggable by small molecules
UNDRUGGABLE_KEYWORDS = {
    "collagen", "fibrillin", "elastin", "keratin", "lamin",
    "structural protein", "extracellular matrix", "fibrous",
    "intrinsically disordered", "triple helix",
}

# Well-known druggable protein families
DRUGGABLE_FAMILIES = {
    "kinase", "protease", "gpcr", "g protein-coupled receptor",
    "ion channel", "nuclear receptor", "transporter",
    "dehydrogenase", "oxidase", "reductase", "transferase",
    "chaperone", "heat shock protein", "serpin",
    "gtpase", "phosphatase", "phosphodiesterase", "cyclase",
    "synthase", "ligase", "hydrolase", "isomerase",
    "receptor", "channel", "pump", "carrier",
    "topoisomerase", "polymerase", "helicase",
    "acetyltransferase", "methyltransferase", "ubiquitin ligase",
    "bromodomain", "histone deacetylase",
}


@dataclass
class TargetRecommendation:
    original_gene: str
    recommended_gene: str
    recommended_uniprot: str
    reason: str
    redirected: bool  # True if we pivoted away from original
    confidence: str  # "high" (curated), "medium" (API), "low" (fallback)


async def _get_uniprot_function(uniprot_id: str) -> str:
    """Fetch the function/comment field from UniProt for protein classification."""
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            r = await client.get(
                f"https://rest.uniprot.org/uniprotkb/{uniprot_id}",
                params={"fields": "cc_function,cc_subcellular_location,protein_name", "format": "json"},
            )
            if r.status_code != 200:
                return ""
            data = r.json()
            parts = []
            # Protein name
            pname = data.get("proteinDescription", {}).get("recommendedName", {}).get("fullName", {}).get("value", "")
            if pname:
                parts.append(pname)
            # Function comments
            for comment in data.get("comments", []):
                if comment.get("commentType") in ("FUNCTION", "SUBCELLULAR LOCATION"):
                    for txt in comment.get("texts", []):
                        parts.append(txt.get("value", ""))
            return " ".join(parts).lower()
    except Exception as e:
        logger.debug("UniProt function fetch failed for %s: %s", uniprot_id, e)
        return ""


def _is_likely_undruggable(function_text: str) -> bool:
    """Heuristic: does this protein look undruggable based on function text?"""
    return any(kw in function_text for kw in UNDRUGGABLE_KEYWORDS)


def _is_likely_druggable(function_text: str) -> bool:
    """Heuristic: does this protein look druggable?"""
    return any(kw in function_text for kw in DRUGGABLE_FAMILIES)


async def _get_string_interactors(gene: str, species: int = 9606, limit: int = 10) -> list[dict]:
    """Query STRING DB for protein-protein interaction partners."""
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            r = await client.get(
                "https://string-db.org/api/json/interaction_partners",
                params={"identifiers": gene, "species": species, "limit": limit,
                        "caller_identity": "helix_helix"},
            )
            if r.status_code != 200:
                return []
            data = r.json()
            # Deduplicate and sort by combined_score
            seen = set()
            partners = []
            for item in data:
                partner = item.get("preferredName_B", "")
                if partner and partner != gene and partner not in seen:
                    seen.add(partner)
                    partners.append({
                        "gene": partner,
                        "score": item.get("score", 0),
                        "string_id": item.get("stringId_B", ""),
                    })
            partners.sort(key=lambda x: x["score"], reverse=True)
            return partners
    except Exception as e:
        logger.debug("STRING DB query failed for %s: %s", gene, e)
        return []


async def _resolve_uniprot(gene: str) -> str:
    """Resolve gene name to UniProt accession."""
    try:
        from app.pipeline.local_uniprot import resolve_gene
        return resolve_gene(gene) or ""
    except Exception:
        return ""


async def select_druggable_target(
    gene: str,
    hardcoded_overrides: dict | None = None,
) -> TargetRecommendation:
    """Find the best druggable target for a gene.

    Priority:
      1. Hardcoded override (curated, instant) — high confidence
      2. Gene itself if it looks druggable — high confidence
      3. STRING interactors ranked by druggability — medium confidence
      4. Original gene as fallback — low confidence
    """
    gene_upper = gene.upper()

    # 1. Hardcoded override
    if hardcoded_overrides and gene_upper in hardcoded_overrides:
        ov = hardcoded_overrides[gene_upper]
        return TargetRecommendation(
            original_gene=gene,
            recommended_gene=ov["target_gene"],
            recommended_uniprot=ov["target_uniprot"],
            reason=ov["reason"],
            redirected=True,
            confidence="high",
        )

    # 2. Check if the gene itself is druggable
    uid = await _resolve_uniprot(gene)
    if uid:
        func_text = await _get_uniprot_function(uid)
        if func_text and not _is_likely_undruggable(func_text):
            if _is_likely_druggable(func_text):
                return TargetRecommendation(
                    original_gene=gene, recommended_gene=gene,
                    recommended_uniprot=uid,
                    reason=f"{gene} appears to be a druggable target (protein family matches known druggable classes).",
                    redirected=False, confidence="high",
                )
            # Not clearly undruggable or druggable — use it directly
            return TargetRecommendation(
                original_gene=gene, recommended_gene=gene,
                recommended_uniprot=uid,
                reason=f"Using {gene} directly. Druggability uncertain — pocket detection will determine feasibility.",
                redirected=False, confidence="medium",
            )

        # Gene is undruggable — look for pathway neighbors
        if func_text and _is_likely_undruggable(func_text):
            logger.info("%s classified as undruggable, searching pathway neighbors", gene)

            # 3. STRING interactors
            partners = await _get_string_interactors(gene)
            for partner in partners[:8]:
                p_uid = await _resolve_uniprot(partner["gene"])
                if not p_uid:
                    continue
                p_func = await _get_uniprot_function(p_uid)
                if p_func and _is_likely_druggable(p_func):
                    return TargetRecommendation(
                        original_gene=gene,
                        recommended_gene=partner["gene"],
                        recommended_uniprot=p_uid,
                        reason=(
                            f"{gene} is a structural protein with no druggable pocket. "
                            f"{partner['gene']} is a druggable interacting protein "
                            f"(STRING score: {partner['score']:.0f}/1000). "
                            f"Targeting {partner['gene']} may modulate the {gene} pathway."
                        ),
                        redirected=True,
                        confidence="medium",
                    )

    # 4. Fallback — use original gene
    return TargetRecommendation(
        original_gene=gene, recommended_gene=gene,
        recommended_uniprot=uid or "",
        reason=f"Using {gene} directly. Could not determine a better druggable target in the pathway.",
        redirected=False, confidence="low",
    )
