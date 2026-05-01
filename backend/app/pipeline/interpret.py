"""Mechanism hypothesis generator — explains WHAT a candidate molecule might do.

Takes the docking results + target biology + interaction data and generates
a human-readable hypothesis for each top candidate using the LLM.

This is interpretation, not prediction. Always labeled as computational hypothesis.
"""

import logging
import httpx
import json

logger = logging.getLogger(__name__)

OLLAMA_URL = "http://localhost:11434"
MODEL = "gemma3:12b"


async def generate_mechanism_hypothesis(
    molecule: dict,
    gene: str,
    variant: str,
    mutation_impact: dict | None = None,
    variant_data: dict | None = None,
) -> str:
    """Generate a mechanism hypothesis for a candidate molecule.

    Uses: binding affinity, contact residues, mutation info, target biology.
    Returns: 2-3 sentence hypothesis text.
    """
    # Build context from available data
    parts = []

    # Target biology
    parts.append(f"Target: {gene} gene, variant {variant}")
    if variant_data:
        sig = variant_data.get("clinical_significance", "")
        if sig:
            parts.append(f"Clinical significance: {sig}")
        details = variant_data.get("details", {})
        if details.get("gene_full_name"):
            parts.append(f"Protein: {details['gene_full_name']}")

    # Mutation impact
    if mutation_impact:
        wt = mutation_impact.get("wt_residue", "")
        mut = mutation_impact.get("mutant_residue", "")
        sev = mutation_impact.get("severity", "")
        if wt and mut:
            parts.append(f"Mutation: {wt} → {mut} ({sev})")
        nearby = mutation_impact.get("nearby_residues", [])
        if nearby:
            near_str = ", ".join(f"{r.get('residue','')}{r.get('position','')}" for r in nearby[:5])
            parts.append(f"Nearby residues: {near_str}")

    # Molecule data
    parts.append(f"Candidate: {molecule.get('name', '?')}")
    parts.append(f"Binding affinity: {molecule.get('binding_affinity', '?')} kcal/mol")
    parts.append(f"QED drug-likeness: {molecule.get('qed_score', '?')}")

    # Contact residues from interaction analysis
    interactions = molecule.get("interactions", {})
    if interactions:
        contacts = interactions.get("summary", {}).get("contact_residues", [])
        if contacts:
            parts.append(f"Contacts protein at: {', '.join(contacts[:8])}")

    # ADMET
    admet = molecule.get("admet_profile", {})
    if admet:
        bioav = admet.get("bioavailability")
        if bioav is not None:
            parts.append(f"Predicted bioavailability: {bioav:.2f}")

    context = "\n".join(parts)

    prompt = f"""Given this computational drug discovery result, write a 2-3 sentence mechanism hypothesis.

{context}

Rules:
- Explain WHAT the molecule might do therapeutically based on where it binds and the target biology
- Be specific about the interaction (e.g., "may stabilize the disrupted helix by bridging...")
- End with "This is a computational prediction requiring experimental validation."
- Don't repeat the numbers — interpret them
- If the target is collagen, discuss triple helix stabilization
- If the target is an enzyme, discuss inhibition/activation
- If the target is a receptor, discuss agonism/antagonism

Hypothesis:"""

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(f"{OLLAMA_URL}/api/generate", json={
                "model": MODEL,
                "prompt": prompt,
                "system": "You are a medicinal chemist writing mechanism hypotheses for drug candidates. Be specific, scientific, and concise.",
                "stream": False,
                "options": {"temperature": 0.3, "num_predict": 150},
            })
            if resp.status_code == 200:
                return resp.json().get("response", "").strip()
    except Exception as e:
        logger.debug("Hypothesis generation failed: %s", e)

    return ""


async def enrich_molecules_with_hypotheses(
    molecules: list[dict],
    gene: str,
    variant: str,
    mutation_impact: dict | None = None,
    variant_data: dict | None = None,
    top_n: int = 5,
) -> list[dict]:
    """Add mechanism hypotheses to the top N molecules."""
    for mol in molecules[:top_n]:
        hypothesis = await generate_mechanism_hypothesis(
            mol, gene, variant, mutation_impact, variant_data
        )
        if hypothesis:
            mol["mechanism_hypothesis"] = hypothesis
    return molecules
