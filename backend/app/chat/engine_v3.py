"""Chat Engine v3 — LLM-first, database-powered.

The LLM is the brain. CPIC/DrugBank/ClinVar are tools it uses.
Every response is natural language first, structured data second.
Streams thinking steps + text + optional compact cards.

Architecture:
  1. Extract entities (deterministic, fast)
  2. Gather ALL relevant data from databases (deterministic, fast)
  3. Stream "thinking" indicators to frontend
  4. Ask LLM to write natural response incorporating the data
  5. Stream response token by token
  6. Optionally append a compact data card (first mention only)
"""

import json
import logging
import re
import uuid
from functools import cached_property
from typing import Any, AsyncGenerator

import httpx

from app.chat.rule_engine import PGxRuleEngine

logger = logging.getLogger(__name__)

OLLAMA_URL = "http://localhost:11434"
MODEL = "gemma3:12b"

# ── Block constructors ────────────────────────────────────────────────────────


def _thinking(text: str) -> dict:
    return {"type": "thinking", "content": text}


def _text(content: str, citations: list | None = None) -> dict:
    return {"type": "text", "content": content, "citations": citations or []}


def _text_delta(content: str) -> dict:
    return {"type": "text_delta", "content": content}


def _text_end() -> dict:
    return {"type": "text_end"}


def _card(gene: str, drug: str, level: str, recommendation: str, url: str = "") -> dict:
    """Compact inline card — NOT the full alert block."""
    return {
        "type": "card",
        "gene": gene,
        "drug": drug,
        "level": level,
        "recommendation": recommendation[:200],
        "url": url,
    }


def _suggestion(suggestions: list[str]) -> dict:
    """Clickable follow-up suggestions."""
    return {"type": "suggestions", "items": suggestions}


# ── Phenotype / diplotype patterns ────────────────────────────────────────────

PHENOTYPE_PATTERNS = [
    "ultrarapid metabolizer", "ultra-rapid metabolizer",
    "rapid metabolizer", "likely poor metabolizer",
    "poor metabolizer", "intermediate metabolizer",
    "normal metabolizer", "extensive metabolizer",
]

PHENOTYPE_ABBR = {
    r"\bpm\b": "poor metabolizer", r"\bim\b": "intermediate metabolizer",
    r"\bnm\b": "normal metabolizer", r"\bum\b": "ultrarapid metabolizer",
}

DIPLOTYPE_RE = re.compile(r"\*\d+[a-z]?/\*\d+[a-z]?(?:x\d+)?", re.IGNORECASE)


class ChatEngineV3:
    """LLM-first chat engine. Streams thinking + natural text + compact cards."""

    def __init__(self):
        self.rule_engine = PGxRuleEngine()
        self._conversations: dict[str, list[dict]] = {}
        self._shown_cards: dict[str, set[str]] = {}  # conv_id → set of "gene:drug" shown

    @cached_property
    def _genes(self) -> list[str]:
        return self.rule_engine.list_genes()

    @cached_property
    def _drugs(self) -> list[str]:
        return self.rule_engine.list_drugs()

    # ── Public entry point (streaming) ────────────────────────────────────────

    async def stream(
        self,
        message: str,
        conversation_id: str,
        patient_id: str | None = None,
    ) -> AsyncGenerator[dict, None]:
        """Stream response blocks. Yields thinking → text_delta → card → suggestions."""
        self._conversations.setdefault(conversation_id, [])
        self._shown_cards.setdefault(conversation_id, set())

        text = message.strip()

        # ── 1. Extract entities ───────────────────────────────────
        genes = self._extract_genes(text)
        drugs = self._extract_drugs(text)
        phenotypes = self._extract_phenotypes(text)
        diplotypes = self._extract_diplotypes(text)

        # Carry forward from history
        if not genes or not drugs:
            for msg in reversed(self._conversations[conversation_id]):
                ent = msg.get("entities", {})
                if not genes and ent.get("genes"):
                    genes = ent["genes"]
                if not drugs and ent.get("drugs"):
                    drugs = ent["drugs"]
                if not phenotypes and ent.get("phenotypes"):
                    phenotypes = ent["phenotypes"]
                if genes or drugs:
                    break

        entities = {"genes": genes, "drugs": drugs, "phenotypes": phenotypes, "diplotypes": diplotypes}

        # Store user message
        self._conversations[conversation_id].append({
            "role": "user", "content": text, "entities": entities,
        })

        # ── 2. Gather data (deterministic) ────────────────────────
        yield _thinking("Searching knowledge base...")

        cpic_data = self._gather_cpic(genes, drugs, phenotypes, diplotypes)
        drug_info = None
        patient = None

        if drugs and not cpic_data:
            yield _thinking(f"Looking up {drugs[0]} in FDA database...")
            drug_info = await self._fetch_drug_info(drugs[0])

        if patient_id:
            try:
                from app.patients.service import PatientService
                patient = PatientService().get_patient(patient_id)
            except Exception:
                pass

        # Web search when local data is insufficient
        web_results = None
        needs_web = (not cpic_data and not drug_info) or self._is_web_question(text)
        if needs_web:
            yield _thinking("Searching the web...")
            web_results = await self._web_search(text, drugs, genes)

        # ── 3. Build context for LLM ──────────────────────────────
        context = self._build_context(cpic_data, drug_info, patient, genes, drugs, phenotypes, web_results)
        history = self._build_history(conversation_id)

        # ── 4. Stream LLM response ───────────────────────────────
        yield _thinking("Thinking...")

        full_response = ""
        async for token in self._stream_llm(text, context, history):
            yield _text_delta(token)
            full_response += token

        yield _text_end()

        # ── 5. Show compact card (first mention only) ─────────────
        if cpic_data:
            for rec in cpic_data[:1]:  # Max 1 card per response
                key = f"{rec.get('gene', '')}:{rec.get('drug', '')}"
                if key not in self._shown_cards[conversation_id]:
                    self._shown_cards[conversation_id].add(key)
                    level = rec.get("cpic_level", "")
                    yield _card(
                        gene=rec.get("gene", ""),
                        drug=rec.get("drug", ""),
                        level=f"CPIC Level {level}" if level else "CPIC",
                        recommendation=rec.get("recommendation", ""),
                        url=rec.get("guideline_url", "https://cpicpgx.org/guidelines/"),
                    )

        # ── 5b. Show web sources if used ─────────────────────────
        if web_results:
            sources = []
            for wr in web_results[:3]:
                title = wr.get("title", "")
                href = wr.get("href", "")
                if title and href:
                    sources.append({"title": title, "url": href})
            if sources:
                yield {"type": "sources", "items": sources}

        # ── 6. Suggest follow-ups ─────────────────────────────────
        suggestions = self._generate_suggestions(genes, drugs, phenotypes, cpic_data, patient)
        if suggestions:
            yield _suggestion(suggestions)

        # Store assistant response
        self._conversations[conversation_id].append({
            "role": "assistant", "content": full_response, "entities": entities,
        })

    # ── Non-streaming entry point ─────────────────────────────────────────────

    async def process(
        self,
        message: str,
        conversation_id: str,
        patient_id: str | None = None,
    ) -> list[dict]:
        """Non-streaming version. Collects all blocks and returns."""
        blocks = []
        text_buffer = ""
        async for block in self.stream(message, conversation_id, patient_id):
            if block["type"] == "text_delta":
                text_buffer += block["content"]
            elif block["type"] == "text_end":
                if text_buffer:
                    blocks.append(_text(text_buffer))
                    text_buffer = ""
            elif block["type"] == "thinking":
                pass  # Skip thinking in non-streaming mode
            else:
                blocks.append(block)
        if text_buffer:
            blocks.append(_text(text_buffer))
        return blocks

    # ── Data gathering ────────────────────────────────────────────────────────

    def _gather_cpic(self, genes, drugs, phenotypes, diplotypes) -> list[dict]:
        results = []

        if genes and drugs:
            for gene in genes:
                for drug in drugs:
                    rec = self.rule_engine.lookup(
                        gene, drug,
                        phenotype=phenotypes[0] if phenotypes else None,
                        diplotype=diplotypes[0] if diplotypes else None,
                    )
                    if rec.get("found"):
                        r = rec.get("recommendation", "").strip().lower()
                        if r and r not in ("no recommendation", "n/a"):
                            results.append(rec)

        if not results and drugs:
            for drug in drugs[:2]:
                search = self.rule_engine.search(drug, limit=3)
                for r in search:
                    rec = r.get("recommendation", "").strip().lower()
                    if rec and rec not in ("no recommendation", "n/a"):
                        results.append(r)

        if not results and genes and (phenotypes or diplotypes):
            pheno = phenotypes[0] if phenotypes else None
            for gene in genes:
                affected = self.rule_engine.get_all_affected_drugs(gene, pheno)
                if affected:
                    results.extend(affected[:5])

        # Deduplicate
        seen = set()
        unique = []
        for r in results:
            key = (r.get("gene", ""), r.get("drug", ""), r.get("recommendation", "")[:50])
            if key not in seen:
                seen.add(key)
                unique.append(r)
        return unique

    async def _fetch_drug_info(self, drug_name: str) -> dict | None:
        try:
            from app.knowledge.drug_lookup import DrugLookup
            return await DrugLookup().get_drug_info(drug_name)
        except Exception:
            return None

    # ── Context building ──────────────────────────────────────────────────────

    def _build_context(self, cpic_data, drug_info, patient, genes, drugs, phenotypes, web_results=None) -> str:
        parts = []

        if cpic_data:
            parts.append("CPIC PHARMACOGENOMIC DATA:")
            for rec in cpic_data[:3]:
                gene = rec.get("gene", "")
                drug = rec.get("drug", "")
                level = rec.get("cpic_level", "")
                implication = rec.get("implications", "")
                recommendation = rec.get("recommendation", "")
                parts.append(f"  {gene} + {drug} [Level {level}]: {implication} → {recommendation}")

        if drug_info:
            parts.append(f"\nDRUG INFO ({drug_info.get('name', '')}):")
            if drug_info.get("mechanism"):
                parts.append(f"  Mechanism: {drug_info['mechanism'][:200]}")
            if drug_info.get("indications"):
                parts.append(f"  Indications: {drug_info['indications'][:200]}")

        if patient:
            variants = [f"{v['gene']} {v['variant']}" for v in patient.get("variants", []) if v.get("confirmed")]
            meds = [m["drug_name"] for m in patient.get("medications", []) if m.get("status") == "active"]
            if variants:
                parts.append(f"\nPATIENT GENOTYPE: {', '.join(variants)}")
            if meds:
                parts.append(f"PATIENT MEDICATIONS: {', '.join(meds)}")

        if web_results:
            parts.append("\nWEB SEARCH RESULTS:")
            for wr in web_results[:3]:
                parts.append(f"  [{wr.get('title', '')}] {wr.get('body', '')[:200]}")
                parts.append(f"  Source: {wr.get('href', '')}")

        return "\n".join(parts) if parts else "No specific pharmacogenomic data found."

    def _is_web_question(self, text: str) -> bool:
        """Detect if the question likely needs web search."""
        web_triggers = [
            "interact with", "side effect", "latest", "new study", "research",
            "clinical trial", "pregnancy", "children", "overdose", "withdrawal",
            "long term", "long-term", "how does", "what happens", "is it safe",
            "can i take", "alcohol", "food", "combination", "together with",
        ]
        lower = text.lower()
        return any(t in lower for t in web_triggers)

    async def _web_search(self, query: str, drugs: list, genes: list) -> list[dict] | None:
        """Search the web using DuckDuckGo. No API key needed."""
        try:
            from ddgs import DDGS
            # Build a good search query
            search_query = query
            if drugs and query.lower() == drugs[0].lower():
                search_query = f"{drugs[0]} pharmacogenomics"
            elif drugs:
                search_query = f"{drugs[0]} {query}"

            results = DDGS().text(search_query, max_results=3)
            return results if results else None
        except Exception as e:
            logger.debug("Web search failed: %s", e)
            return None

    def _build_history(self, conversation_id: str) -> str:
        history = self._conversations.get(conversation_id, [])
        if len(history) <= 1:
            return ""
        # Last 6 messages for context
        recent = history[-7:-1]
        parts = []
        for msg in recent:
            role = msg["role"]
            content = msg["content"] if isinstance(msg["content"], str) else "(data response)"
            parts.append(f"{role}: {content[:200]}")
        return "\n".join(parts)

    # ── LLM streaming ────────────────────────────────────────────────────────

    async def _stream_llm(self, question: str, context: str, history: str) -> AsyncGenerator[str, None]:
        """Stream LLM response token by token via Ollama."""
        system = """You are a clinical pharmacology assistant helping doctors with pharmacogenomics and drug questions.

RULES:
1. Be conversational and natural — like a knowledgeable colleague, not a database
2. Lead with the ANSWER, then explain why
3. Reference CPIC guidelines by name when applicable
4. If the data doesn't cover the question, say so honestly and share what you know
5. Keep responses concise: 3-5 sentences for simple questions, more for complex ones
6. End with a relevant follow-up question or suggestion when appropriate
7. Use **bold** for drug names and gene names
8. Never invent CPIC recommendations — only reference what's in the provided data
9. For dosing: always note that individual factors (weight, age, renal function) matter"""

        prompt = f"""Previous conversation:
{history}

Available data:
{context}

Doctor's question: {question}

Respond naturally and helpfully:"""

        try:
            async with httpx.AsyncClient(timeout=30) as client:
                async with client.stream(
                    "POST",
                    f"{OLLAMA_URL}/api/generate",
                    json={
                        "model": MODEL,
                        "prompt": prompt,
                        "system": system,
                        "stream": True,
                        "options": {"temperature": 0.4, "num_predict": 400},
                    },
                ) as resp:
                    async for line in resp.aiter_lines():
                        if line:
                            try:
                                data = json.loads(line)
                                token = data.get("response", "")
                                if token:
                                    yield token
                                if data.get("done"):
                                    break
                            except json.JSONDecodeError:
                                continue
        except Exception as e:
            logger.warning("Ollama streaming failed: %s", e)
            # Fallback: generate a template response without LLM
            yield self._template_response(question, context)

    def _template_response(self, question: str, context: str) -> str:
        """Fallback when LLM is unavailable."""
        if "No specific pharmacogenomic data" in context:
            return "I don't have specific pharmacogenomic data for this query. Try asking about a specific gene-drug combination."
        return f"Here's what I found in the CPIC guidelines:\n\n{context[:500]}"

    # ── Suggestion generation ─────────────────────────────────────────────────

    def _generate_suggestions(self, genes, drugs, phenotypes, cpic_data, patient) -> list[str]:
        suggestions = []

        if drugs and not phenotypes:
            suggestions.append(f"What's the patient's genotype?")

        if cpic_data and not any("alternative" in str(r).lower() for r in cpic_data):
            if drugs:
                suggestions.append(f"What are safer alternatives to {drugs[0]}?")

        if patient:
            meds = [m["drug_name"] for m in patient.get("medications", []) if m.get("status") == "active"]
            if meds and drugs:
                unchecked = [m for m in meds if m.lower() not in [d.lower() for d in drugs]]
                if unchecked:
                    suggestions.append(f"Check {unchecked[0]} too")

        if genes and not drugs:
            suggestions.append(f"Which drugs are affected by {genes[0]}?")

        return suggestions[:3]

    # ── Entity extraction (reuse from v2) ─────────────────────────────────────

    def _extract_genes(self, text: str) -> list[str]:
        found = []
        upper = text.upper()
        for gene in self._genes:
            pat = r"(?<![A-Z0-9])" + re.escape(gene.upper()) + r"(?![A-Z0-9])"
            if re.search(pat, upper):
                found.append(gene)
        # Generic gene pattern
        if not found:
            for m in re.finditer(r'\b([A-Z][A-Z0-9]{2,}[0-9](?:[A-Z][0-9]?)?)\b', text):
                c = m.group(1)
                if c not in [g.upper() for g in found] and len(c) >= 3:
                    found.append(c)
        return found

    def _extract_drugs(self, text: str) -> list[str]:
        found = []
        lower = text.lower()
        for drug in sorted(self._drugs, key=len, reverse=True):
            pat = r"(?<![a-z])" + re.escape(drug.lower()) + r"(?![a-z])"
            if re.search(pat, lower):
                found.append(drug)
        if not found:
            # Fuzzy match
            words = re.findall(r'[a-z]{4,}', lower)
            for word in words:
                best, best_d = None, 3
                for drug in self._drugs:
                    d = self._edit_dist(word, drug.lower())
                    if d < best_d:
                        best_d = d
                        best = drug
                if best and best_d <= 2:
                    found.append(best)
        return found

    def _extract_phenotypes(self, text: str) -> list[str]:
        lower = text.lower()
        for pat, full in PHENOTYPE_ABBR.items():
            lower = re.sub(pat, full, lower)
        return [p for p in PHENOTYPE_PATTERNS if p in lower]

    def _extract_diplotypes(self, text: str) -> list[str]:
        results = DIPLOTYPE_RE.findall(text)
        results.extend(re.findall(r'p\.\w{3}\d+\w{3}', text))
        return results

    @staticmethod
    def _edit_dist(s1: str, s2: str) -> int:
        if len(s1) < len(s2):
            return ChatEngineV3._edit_dist(s2, s1)
        if not s2:
            return len(s1)
        prev = range(len(s2) + 1)
        for c1 in s1:
            curr = [prev[0] + 1]
            for j, c2 in enumerate(s2):
                curr.append(min(prev[j + 1] + 1, curr[j] + 1, prev[j] + (c1 != c2)))
            prev = curr
        return prev[len(s2)]
