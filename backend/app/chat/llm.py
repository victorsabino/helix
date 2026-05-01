"""LLM layer for natural language enrichment.

Uses Ollama (local) by default, can be swapped to Gemini/Claude/OpenAI.
The LLM NEVER generates medical recommendations — it only reformats
and contextualizes the deterministic rule engine output.
"""
import httpx
import logging
import json
from typing import Optional

logger = logging.getLogger(__name__)

OLLAMA_URL = "http://localhost:11434"
DEFAULT_MODEL = "gemma3:12b"

SYSTEM_PROMPT = """You are a pharmacogenomics assistant helping doctors understand gene-drug interactions.

CRITICAL RULES:
1. You ONLY rephrase and contextualize information provided in the CONTEXT section below.
2. You NEVER generate drug recommendations from your own knowledge.
3. You NEVER contradict the CPIC guideline data provided.
4. If the context says "avoid codeine", you MUST say "avoid codeine". No exceptions.
5. Keep your response concise — 2-3 sentences of context, then the factual data.
6. Always mention the CPIC source.

Your role: Make the factual data more understandable for a busy doctor. Add brief clinical context about WHY, not new information about WHAT."""


async def enrich_response(
    user_query: str,
    rule_engine_output: str,
    entities: dict,
    model: str = DEFAULT_MODEL,
) -> Optional[str]:
    """Use LLM to add natural language context to rule engine output.

    Returns enriched text, or None if LLM is unavailable.
    The rule engine output is ALWAYS the authoritative source.
    """
    if not rule_engine_output or rule_engine_output.startswith("I couldn't find"):
        return None

    prompt = f"""A doctor asked: "{user_query}"

CONTEXT (from CPIC guidelines — this is authoritative, do not contradict):
{rule_engine_output[:1500]}

Write a brief (2-3 sentence) clinical context paragraph to introduce this information.
Mention the gene ({', '.join(entities.get('genes', []))}) and drug ({', '.join(entities.get('drugs', []))}) by name.
Then say "Here is the CPIC guideline recommendation:" and stop. Do NOT repeat the recommendation itself.
Keep it under 80 words."""

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                f"{OLLAMA_URL}/api/generate",
                json={
                    "model": model,
                    "prompt": prompt,
                    "system": SYSTEM_PROMPT,
                    "stream": False,
                    "options": {"temperature": 0.3, "num_predict": 150},
                },
            )
            if resp.status_code == 200:
                data = resp.json()
                return data.get("response", "").strip()
    except Exception as e:
        logger.debug("Ollama unavailable: %s", e)

    return None


async def is_available() -> bool:
    """Check if Ollama is running."""
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            resp = await client.get(f"{OLLAMA_URL}/api/tags")
            return resp.status_code == 200
    except Exception:
        return False
