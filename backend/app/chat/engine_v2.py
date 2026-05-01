"""
Chat Engine v2 — The app IS the chat.

Returns list of rich message blocks instead of a single markdown string.
Supports: text, checklist, alert, actions, progress, molecule_cards, file, patient_context
"""

import logging
import re
import uuid
from functools import cached_property
from typing import Any

from app.chat.rule_engine import PGxRuleEngine

logger = logging.getLogger(__name__)

# ── Block constructors ─────────────────────────────────────────────────────────


def _text_block(content: str, citations: list | None = None) -> dict:
    return {"type": "text", "content": content, "citations": citations or []}


def _checklist_block(title: str, items: list[dict], action_id: str) -> dict:
    """items: [{id, label, checked: bool, meta: dict}]"""
    return {"type": "checklist", "title": title, "items": items, "action_id": action_id}


def _alert_block(
    severity: str,
    gene: str,
    drug: str,
    message: str,
    recommendation: str = "",
    citation: dict | None = None,
) -> dict:
    return {
        "type": "alert",
        "severity": severity,
        "gene": gene,
        "drug": drug,
        "message": message,
        "recommendation": recommendation,
        "citation": citation,
    }


def _actions_block(buttons: list[dict]) -> dict:
    """buttons: [{id, label, style: 'primary'|'secondary'|'danger', data: dict}]"""
    return {"type": "actions", "buttons": buttons}


def _progress_block(pipeline_id: str, status: str, message: str) -> dict:
    return {"type": "progress", "pipeline_id": pipeline_id, "status": status, "message": message}


def _patient_context_block(patient: dict) -> dict:
    return {"type": "patient_context", "patient": patient}


# ── Phenotype / entity extraction (same as v1) ─────────────────────────────────

PHENOTYPE_PATTERNS = [
    "ultrarapid metabolizer",
    "ultra-rapid metabolizer",
    "ultra rapid metabolizer",
    "rapid metabolizer",
    "likely poor metabolizer",
    "likely intermediate metabolizer",
    "likely normal metabolizer",
    "poor metabolizer",
    "intermediate metabolizer",
    "normal metabolizer",
    "extensive metabolizer",
    "indeterminate",
]

PHENOTYPE_ABBR = {
    r"\bpm\b": "poor metabolizer",
    r"\bim\b": "intermediate metabolizer",
    r"\bnm\b": "normal metabolizer",
    r"\bem\b": "normal metabolizer",
    r"\bum\b": "ultrarapid metabolizer",
    r"\burm\b": "ultrarapid metabolizer",
    r"\brm\b": "rapid metabolizer",
}

DIPLOTYPE_RE = re.compile(r"\*\d+[a-z]?/\*\d+[a-z]?(?:x\d+)?", re.IGNORECASE)

# ── Severity helpers ───────────────────────────────────────────────────────────

_SAFE_PHRASES = [
    "no reason to avoid", "no action needed", "no change", "use as directed",
    "standard dose", "no dose adjustment", "normal", "no risk", "no interaction",
    "not expected", "no clinical significance", "no evidence of",
]

_SEVERITY_KEYWORDS = {
    "critical": ["contraindicated", "do not use", "never", "fatal", "life-threatening"],
    "high": ["avoid", "major", "significant", "substantially", "greatly", "considerably"],
    "moderate": ["moderate", "caution", "monitor", "reduce dose", "adjust dose", "use with", "consider"],
    "low": ["minor", "possible", "may", "slight"],
}


def _infer_severity(cpic_level: str, recommendation: str) -> str:
    rec_lower = recommendation.lower()
    # Check for safe/benign phrases FIRST — these override keyword matching
    if any(phrase in rec_lower for phrase in _SAFE_PHRASES):
        return "info"
    for sev, keywords in _SEVERITY_KEYWORDS.items():
        if any(kw in rec_lower for kw in keywords):
            return sev
    level_map = {"A": "high", "B": "moderate", "C": "low", "D": "low"}
    return level_map.get(str(cpic_level).upper(), "moderate")


# ── Engine ─────────────────────────────────────────────────────────────────────


class ChatEngineV2:
    """v2: Block-based chat engine. Returns list of rich message blocks."""

    def __init__(self, db_path: str | None = None):
        kwargs = {"db_path": db_path} if db_path else {}
        self.rule_engine = PGxRuleEngine(**kwargs)
        self._conversations: dict[str, list] = {}

        from app.chat.planner import PlanExecutor
        self.planner = PlanExecutor()

        try:
            from app.chat.history import ChatHistory
            self.history = ChatHistory()
        except Exception:
            self.history = None

        from app.chat.history import ChatHistory
        self.history = ChatHistory()

    @cached_property
    def _genes(self) -> list[str]:
        return self.rule_engine.list_genes()

    @cached_property
    def _drugs(self) -> list[str]:
        return self.rule_engine.list_drugs()

    # ── Public entry point ─────────────────────────────────────────────────────

    async def process(
        self,
        message: str,
        conversation_id: str,
        patient_id: str | None = None,
        attachments: list[dict] | None = None,
        action: dict | None = None,
    ) -> list[dict]:
        """Returns list of message blocks."""
        # Load conversation history from SQLite if not already in memory
        self._ensure_history_loaded(conversation_id)

        if action:
            return await self._handle_action(action, conversation_id, patient_id)

        if attachments:
            return await self._handle_attachments(attachments, conversation_id, patient_id)

        if message.strip().startswith("/"):
            return await self._handle_skill(message, conversation_id, patient_id)

        # Detect medication management intent from natural language
        med_blocks = await self._detect_med_intent(message.strip(), patient_id)
        if med_blocks:
            self._store(conversation_id, "user", message)
            self._store(conversation_id, "assistant", med_blocks)
            return med_blocks

        # Load patient context
        patient = None
        if patient_id:
            try:
                from app.patients.service import PatientService
                patient = PatientService().get_patient(patient_id)
            except Exception:
                pass

        blocks, entities = await self._process_query(message, conversation_id, patient)

        self._store(conversation_id, "user", message, entities=entities)
        self._store(conversation_id, "assistant", blocks, entities=entities)

        return blocks

    # ── Conversation history ───────────────────────────────────────────────────

    def _ensure_history_loaded(self, conversation_id: str) -> None:
        """Load conversation history from SQLite if not already in memory."""
        if conversation_id in self._conversations:
            return
        if not self.history:
            self._conversations.setdefault(conversation_id, [])
            return
        try:
            conv = self.history.get_conversation(conversation_id)
            messages = conv.get("messages", []) if conv else []
            self._conversations[conversation_id] = [
                {"role": m["role"], "content": m.get("content", ""), "entities": m.get("entities")}
                for m in messages
            ]
        except Exception:
            self._conversations.setdefault(conversation_id, [])

    def _store(self, conversation_id: str, role: str, content: Any, entities: dict | None = None) -> None:
        self._conversations.setdefault(conversation_id, [])
        entry = {"role": role, "content": content}
        if entities:
            entry["entities"] = entities
        self._conversations[conversation_id].append(entry)
        # Persist to SQLite
        if self.history:
            try:
                import json as _json
                if role == "user":
                    self.history.save_message(conversation_id, role, content=str(content))
                else:
                    blocks_json = _json.dumps(content) if isinstance(content, list) else None
                    self.history.save_message(conversation_id, role, content=str(content) if not blocks_json else None, blocks=content if isinstance(content, list) else None)
            except Exception as e:
                logger.debug("History save failed: %s", e)

    # ── Core query processing ──────────────────────────────────────────────────

    async def _process_query(
        self,
        message: str,
        conversation_id: str,
        patient: dict | None,
    ) -> tuple[list[dict], dict]:
        """Process query with LLM-first approach. Returns (blocks, entities).

        Flow:
        1. Extract entities (genes, drugs) from message + conversation context
        2. Look up CPIC/drug data as CONTEXT
        3. Check if this is a NEW topic or a FOLLOW-UP
        4. NEW topic: show CPIC card + LLM summary
        5. FOLLOW-UP: LLM answers using context, NO repeated card
        """
        text = message.strip()

        genes = self._extract_genes(text)
        drugs = self._extract_drugs(text)
        phenotypes = self._extract_phenotypes(text)
        diplotypes = self._extract_diplotypes(text)

        # Carry forward context from conversation history
        carried_genes = []
        carried_drugs = []
        if conversation_id:
            history = self._conversations.get(conversation_id, [])
            for msg in reversed(history):
                prior = msg.get("entities")
                if not prior:
                    continue
                if not genes:
                    carried_genes = prior.get("genes", [])
                    genes = carried_genes[:]
                if not drugs:
                    carried_drugs = prior.get("drugs", [])
                    drugs = carried_drugs[:]
                if not phenotypes:
                    phenotypes = prior.get("phenotypes", [])
                if not diplotypes:
                    diplotypes = prior.get("diplotypes", [])
                if genes or drugs:
                    break

        # Inject patient context
        if patient and not genes:
            for v in patient.get("variants", []):
                if v.get("confirmed") and v.get("gene") not in genes:
                    genes.append(v["gene"])

        entities = {"genes": genes, "drugs": drugs, "phenotypes": phenotypes, "diplotypes": diplotypes}

        # Determine if this is a NEW topic or a FOLLOW-UP
        is_new_topic = bool(self._extract_genes(text) or self._extract_drugs(text))
        is_followup = not is_new_topic and (carried_genes or carried_drugs)

        # Gather CPIC data as CONTEXT (not as the response)
        cpic_context = []
        if genes and drugs:
            for gene in genes:
                for drug in drugs:
                    rec = self.rule_engine.lookup(
                        gene, drug,
                        phenotype=phenotypes[0] if phenotypes else None,
                        diplotype=diplotypes[0] if diplotypes else None,
                    )
                    if rec.get("found") and rec.get("recommendation", "").strip().lower() not in ("no recommendation", "n/a", ""):
                        cpic_context.append(rec)

        if not cpic_context and drugs:
            for drug in drugs[:2]:
                drug_results = self.rule_engine.search(drug, limit=3)
                cpic_context.extend([r for r in drug_results if r.get("recommendation") and r["recommendation"].strip().lower() not in ("no recommendation", "n/a", "")])

        if not cpic_context and genes and (phenotypes or diplotypes):
            pheno = phenotypes[0] if phenotypes else None
            for gene in genes:
                affected = self.rule_engine.get_all_affected_drugs(gene, pheno)
                if affected:
                    cpic_context.extend(affected[:5])

        # Gene only — gene info
        if genes and not drugs and not phenotypes and not diplotypes and not is_followup:
            gene_infos = []
            for gene in genes[:3]:
                info = self.rule_engine.get_gene_info(gene)
                if info.get("affected_drugs"):
                    gene_infos.append(info)
            if gene_infos:
                return self._format_gene_info_blocks(gene_infos), entities

        # ── NEW TOPIC with full context (gene + drug + phenotype): show card ─
        if is_new_topic and cpic_context and genes and drugs and phenotypes:
            return self._format_results_blocks(cpic_context, genes, drugs, phenotypes, diplotypes), entities

        # ── NEW TOPIC but vague (just drug name, no genotype): overview ─
        if is_new_topic and cpic_context and drugs and not phenotypes:
            drug = drugs[0]
            gene_names = list({r.get("gene", "") for r in cpic_context if r.get("gene")})
            overview = f"**{drug.title()}** has pharmacogenomic guidelines for {len(gene_names)} gene(s): **{', '.join(gene_names[:5])}**.\n\n"
            if len(cpic_context) == 1:
                rec = cpic_context[0]
                overview += f"For **{rec.get('gene', '')}** — {rec.get('implications', rec.get('recommendation', ''))[:200]}\n\n"
            overview += "Tell me the patient's genotype (e.g., \"CYP2D6 *4/*4\" or \"poor metabolizer\") for specific dosing recommendations."
            return [_text_block(overview)], entities

        # ── NEW TOPIC with gene + drug but no phenotype: show card (best we can do) ─
        if is_new_topic and cpic_context:
            return self._format_results_blocks(cpic_context, genes, drugs, phenotypes, diplotypes), entities

        # ── FOLLOW-UP: LLM answers using context ──────────────
        if is_followup and (cpic_context or drugs or genes):
            llm_answer = await self._llm_answer_followup(text, cpic_context, genes, drugs, patient)
            if llm_answer:
                return [_text_block(llm_answer)], entities

        # ── Drug only (no CPIC) → try OpenFDA ─────────────────
        if drugs and not cpic_context:
            drug_blocks = await self._drug_info_blocks(drugs[0])
            if drug_blocks:
                return drug_blocks, entities

        # ── FTS fallback ───────────────────────────────────────
        if not cpic_context:
            fts = self.rule_engine.search(message, limit=5)
            fts = [r for r in fts if r.get("recommendation") and r["recommendation"].strip().lower() not in ("no recommendation", "n/a", "")]
            if fts:
                return self._format_results_blocks(fts, genes, drugs, phenotypes, diplotypes), entities

        # ── Discovery offer ────────────────────────────────────
        if not cpic_context and genes:
            discovery = await self._check_discovery_offer(genes, diplotypes or phenotypes)
            if discovery:
                return discovery, entities

        # ── LLM general fallback ───────────────────────────────
        llm_blocks = await self._llm_interpret(text, patient)
        if llm_blocks:
            return llm_blocks, entities

        # ── Nothing found ──────────────────────────────────────
        if cpic_context:
            return self._format_results_blocks(cpic_context, genes, drugs, phenotypes, diplotypes), entities

        return [_text_block(
            "I couldn't find specific information for that question.\n\n"
            "Try asking about:\n"
            "- A **gene + drug** (e.g., \"CYP2D6 codeine\")\n"
            "- A **drug** (e.g., \"atomoxetine\")\n"
            "- Use `/drug [name]` for FDA drug label info\n"
            "- Use `/interactions [name]` for drug-drug interactions"
        )], entities

    async def _llm_answer_followup(
        self, question: str, cpic_context: list[dict],
        genes: list[str], drugs: list[str], patient: dict | None
    ) -> str | None:
        """Use LLM to answer a follow-up question using CPIC data as context."""
        try:
            import httpx

            # Build context from CPIC data
            ctx_parts = []
            for rec in cpic_context[:3]:
                gene = rec.get("gene", "")
                drug = rec.get("drug", "")
                recommendation = rec.get("recommendation", "")
                implications = rec.get("implications", "")
                ctx_parts.append(f"CPIC: {gene} + {drug}: {implications} {recommendation}")

            patient_ctx = ""
            if patient:
                meds = [m["drug_name"] for m in patient.get("medications", []) if m.get("status") == "active"]
                if meds:
                    patient_ctx = f"\nPatient's current medications: {', '.join(meds)}"

            context = "\n".join(ctx_parts)
            drug_names = ", ".join(drugs) if drugs else "the discussed drug"
            gene_names = ", ".join(genes) if genes else ""

            prompt = f"""The doctor previously asked about {drug_names} {"(" + gene_names + ")" if gene_names else ""}.

CPIC guideline data for context:
{context}
{patient_ctx}

The doctor now asks: "{question}"

Answer this specific question directly and concisely (2-4 sentences). Use the CPIC data above as reference where relevant. If the question is about something the CPIC data doesn't cover (like alcohol interactions), say what you know and note it's not in the pharmacogenomic guidelines. Always be medically accurate."""

            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.post("http://localhost:11434/api/generate", json={
                    "model": "gemma3:12b",
                    "prompt": prompt,
                    "system": "You are a clinical pharmacology assistant. Answer questions accurately and concisely. Reference CPIC guidelines when applicable. If you don't know something, say so.",
                    "stream": False,
                    "options": {"temperature": 0.3, "num_predict": 300},
                })
                if resp.status_code == 200:
                    answer = resp.json().get("response", "").strip()
                    if answer:
                        return answer
        except Exception as e:
            logger.debug("LLM followup failed: %s", e)
        return None

    async def _drug_info_blocks(self, drug_name: str) -> list[dict] | None:
        """Get drug info from OpenFDA when no CPIC data exists."""
        try:
            from app.knowledge.drug_lookup import DrugLookup
            info = await DrugLookup().get_drug_info(drug_name)
            if info:
                lines = [f"## {drug_name.title()}\n"]
                if info.get("indications"):
                    lines.append(f"**Indications:** {info['indications'][:300]}\n")
                if info.get("mechanism"):
                    lines.append(f"**Mechanism:** {info['mechanism'][:300]}\n")
                if info.get("warnings"):
                    lines.append(f"**Warnings:** {info['warnings'][:200]}\n")
                if info.get("drug_interactions"):
                    lines.append(f"**Drug Interactions:** {info['drug_interactions'][:200]}\n")
                lines.append(f"\n*No CPIC pharmacogenomic guidelines found for {drug_name}.*")
                return [_text_block("\n".join(lines), [{"source": "OpenFDA", "title": drug_name.title(), "url": "https://api.fda.gov"}])]
        except Exception as e:
            logger.debug("Drug info lookup failed: %s", e)
        return None

    async def _llm_interpret(self, text: str, patient: dict | None) -> list[dict] | None:
        """Use LLM to understand ambiguous queries."""
        try:
            import httpx
            drug_list = ", ".join(self._drugs[:50])
            gene_list = ", ".join(self._genes[:30])

            patient_ctx = ""
            if patient:
                variants = [f"{v['gene']} {v['variant']}" for v in patient.get("variants", []) if v.get("confirmed")]
                meds = [m["drug_name"] for m in patient.get("medications", []) if m.get("status") == "active"]
                if variants or meds:
                    patient_ctx = f"\nPatient has variants: {', '.join(variants)}. Medications: {', '.join(meds)}."

            prompt = f"""The user asked: "{text}"
{patient_ctx}
This is a pharmacogenomics assistant. The user might be asking about a drug, gene, or interaction.

Known drugs include: {drug_list}...
Known genes include: {gene_list}...

If the user is asking about a specific drug (possibly misspelled, a brand name, or in another language like Portuguese/Spanish), identify the generic drug name from our list.
If the user is asking a general question, provide a helpful response.

Respond in this exact JSON format:
{{"drug": "atomoxetine", "gene": "", "intent": "drug_lookup"}}
OR
{{"drug": "", "gene": "CYP2D6", "intent": "gene_lookup"}}
OR
{{"drug": "", "gene": "", "intent": "general", "response": "brief helpful answer"}}

JSON only, no explanation:"""

            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.post("http://localhost:11434/api/generate", json={
                    "model": "gemma3:12b",
                    "prompt": prompt,
                    "system": "You are a drug name resolver. Output JSON only.",
                    "stream": False,
                    "options": {"temperature": 0.1, "num_predict": 100},
                })
                if resp.status_code != 200:
                    return None

                raw = resp.json().get("response", "").strip()
                # Extract JSON from response
                import json as _json
                # Find JSON in the response
                start = raw.find("{")
                end = raw.rfind("}") + 1
                if start >= 0 and end > start:
                    data = _json.loads(raw[start:end])
                else:
                    return None

                drug = data.get("drug", "")
                gene = data.get("gene", "")
                intent = data.get("intent", "")

                if intent == "drug_lookup" and drug:
                    # Re-run query with resolved drug name
                    logger.info("LLM resolved query '%s' → drug '%s'", text, drug)
                    # Check if drug is in our list (fuzzy)
                    matched = None
                    for d in self._drugs:
                        if d.lower() == drug.lower():
                            matched = d
                            break
                    if not matched:
                        # Try fuzzy
                        best_dist = 3
                        for d in self._drugs:
                            dist = self._edit_distance(drug.lower(), d.lower())
                            if dist < best_dist:
                                best_dist = dist
                                matched = d

                    if matched:
                        blocks = [_text_block(f"*I interpreted \"{text}\" as **{matched}**.*\n")]
                        # Look up drug info
                        try:
                            from app.knowledge.drug_lookup import DrugLookup
                            info = await DrugLookup().get_drug_info(matched)
                            if info:
                                lines = [f"## {matched.title()}"]
                                if info.get("mechanism"):
                                    lines.append(f"\n**Mechanism:** {info['mechanism'][:300]}")
                                if info.get("indications"):
                                    lines.append(f"\n**Indications:** {info['indications'][:300]}")
                                if info.get("warnings"):
                                    lines.append(f"\n**Warnings:** {info['warnings'][:200]}")
                                blocks.append(_text_block("\n".join(lines), [{"source": "OpenFDA", "title": matched, "url": "https://api.fda.gov"}]))
                        except Exception:
                            pass

                        # Also check CPIC
                        rec_results = self.rule_engine.search(matched, limit=3)
                        if rec_results:
                            blocks.append(_text_block(f"**CPIC pharmacogenomic data available for {matched}:**"))
                            for r in rec_results[:3]:
                                blocks.append(_alert_block(
                                    severity=_infer_severity(r.get("cpic_level", ""), r.get("recommendation", "")),
                                    gene=r.get("gene", ""), drug=r.get("drug", ""),
                                    message=r.get("recommendation", ""),
                                ))
                        return blocks

                elif intent == "gene_lookup" and gene:
                    logger.info("LLM resolved query '%s' → gene '%s'", text, gene)
                    info = self.rule_engine.get_gene_info(gene)
                    if info and info.get("affected_drugs"):
                        blocks = [_text_block(f"*I interpreted \"{text}\" as **{gene}**.*\n")]
                        blocks.extend(self._format_gene_info_blocks([info]))
                        return blocks

                elif intent == "general" and data.get("response"):
                    return [_text_block(data["response"])]

        except Exception as e:
            logger.debug("LLM interpret failed: %s", e)

        return None

    # ── Block formatters ───────────────────────────────────────────────────────

    def _format_results_blocks(
        self,
        results: list[dict],
        genes: list,
        drugs: list,
        phenotypes: list,
        diplotypes: list,
    ) -> list[dict]:
        if not results:
            return [_text_block(
                "I couldn't find any pharmacogenomic information matching your query.\n\n"
                "Try specifying:\n"
                "- A **gene** (e.g., CYP2D6, CYP2C19, VKORC1)\n"
                "- A **drug** (e.g., codeine, clopidogrel, warfarin)\n"
                "- A **phenotype** (e.g., Poor Metabolizer, Ultrarapid Metabolizer)"
            )]

        # Deduplicate by (gene, drug, phenotype) AND by recommendation text
        seen_keys: set[tuple] = set()
        seen_recs: set[str] = set()
        unique: list[dict] = []
        for r in results:
            key = (r.get("gene", ""), r.get("drug", ""), r.get("phenotype", ""))
            rec_text = r.get("recommendation", "").strip()[:100]
            if key in seen_keys or rec_text in seen_recs:
                continue
            seen_keys.add(key)
            if rec_text:
                seen_recs.add(rec_text)
            unique.append(r)

        # If no phenotype specified and many results, show a summary instead of card dump
        if not phenotypes and not diplotypes and len(unique) > 2:
            drug_name = drugs[0] if drugs else unique[0].get("drug", "")
            gene_names = list({r.get("gene", "") for r in unique if r.get("gene")})
            summary = f"**{drug_name.title()}** has CPIC pharmacogenomic guidelines for {len(gene_names)} gene(s): {', '.join(gene_names[:5])}.\n\n"
            summary += "To see specific recommendations, tell me the patient's genotype (e.g., \"CYP2D6 poor metabolizer\" or \"CYP2D6 *4/*4\")."
            return [_text_block(summary)]

        blocks: list[dict] = []

        for r in unique[:3]:  # Max 3 cards per response
            gene = r.get("gene", "")
            drug = r.get("drug", "")
            phenotype = r.get("phenotype", "")
            recommendation = r.get("recommendation", "")
            implications = r.get("implications", "")
            classification = r.get("classification", "")
            cpic_level = r.get("cpic_level", "")
            guideline_name = r.get("guideline_name") or r.get("citation", {}).get("title", "CPIC Guideline")
            guideline_url = r.get("guideline_url") or r.get("citation", {}).get("url", "https://cpicpgx.org/guidelines/")
            alts = r.get("alternatives", [])

            severity = _infer_severity(cpic_level, recommendation)

            # Build alert block for each result
            msg_parts = []
            if implications:
                msg_parts.append(implications)
            if recommendation:
                msg_parts.append(recommendation)
            if alts:
                msg_parts.append(f"Alternatives: {', '.join(alts)}")

            alert_msg = " | ".join(msg_parts) if msg_parts else "Pharmacogenomic interaction detected."

            level_badges = {"A": "Level A", "B": "Level B", "C": "Level C", "D": "Level D"}
            badge = level_badges.get(str(cpic_level).upper(), "")
            rec_with_badge = f"[CPIC {badge}] {recommendation}" if badge and recommendation else recommendation

            citation = r.get("citation") or {
                "source": "CPIC",
                "title": guideline_name,
                "url": guideline_url,
            }

            blocks.append(_alert_block(
                severity=severity,
                gene=gene,
                drug=drug,
                message=alert_msg,
                recommendation=rec_with_badge,
                citation=citation,
            ))

            # Dosing adjustment block
            if gene and drug and phenotype:
                try:
                    from app.knowledge.dosing import get_dosing_adjustment, format_dosing_block
                    dosing = get_dosing_adjustment(gene, drug, phenotype)
                    if dosing:
                        blocks.append(_text_block(format_dosing_block(dosing)))
                except Exception:
                    pass

        return blocks

    def _format_gene_info_blocks(self, gene_infos: list[dict]) -> list[dict]:
        blocks: list[dict] = []
        for info in gene_infos[:2]:
            gene = info["gene"]
            affected = info["affected_drugs"]

            level_a = [d for d in affected if d.get("cpic_level") == "A"]
            level_b = [d for d in affected if d.get("cpic_level") == "B"]

            lines = [f"## {gene} Pharmacogenomics Overview\n"]
            if level_a:
                level_a_names = ", ".join("**" + d["drug"] + "**" for d in level_a[:10])
                lines.append(f"**Level A drugs** ({len(level_a)}): {level_a_names}\n")
            if level_b:
                level_b_names = ", ".join(d["drug"] for d in level_b[:10])
                lines.append(f"**Level B drugs** ({len(level_b)}): {level_b_names}\n")

            alleles = info.get("alleles", [])[:10]
            if alleles:
                lines.append(f"**Known alleles:** {', '.join(a['name'] for a in alleles)}\n")

            lines.append(f"*[View full {gene} guidelines on CPIC](https://cpicpgx.org/gene/{gene.lower()}/)*")

            blocks.append(_text_block(
                "\n".join(lines),
                citations=[{"source": "CPIC", "title": f"CPIC {gene} Gene Page",
                            "url": f"https://cpicpgx.org/gene/{gene.lower()}/"}]
            ))
        return blocks

    # ── Discovery offer ────────────────────────────────────────────────────────

    async def _check_discovery_offer(self, genes: list[str], variants: list[str]) -> list[dict] | None:
        try:
            from app.pipeline.local_clinvar import query_variant
        except ImportError:
            return None

        for gene in genes[:2]:
            variant = variants[0] if variants else gene
            try:
                clinvar = query_variant(gene, variant)
            except Exception:
                continue

            if not clinvar:
                continue

            sig = clinvar.get("clinical_significance", "")
            if sig in ("Pathogenic", "Likely pathogenic", "Pathogenic/Likely pathogenic"):
                name = clinvar.get("name", variant)
                return [
                    _text_block(
                        f"### {gene} — {name}\n\n"
                        f"This variant is classified as **{sig}** in ClinVar.\n\n"
                        f"**No pharmacogenomic guidelines available** for this variant.\n\n"
                        f"Would you like to run computational drug discovery? "
                        f"This uses AI-guided molecular design to identify potential therapeutic candidates.\n\n"
                        f"*Estimated time: ~4 minutes*",
                        citations=[{"source": "ClinVar", "title": clinvar.get("name", ""), "url": "https://www.ncbi.nlm.nih.gov/clinvar/"}],
                    ),
                    _actions_block([
                        {"id": "run_discovery", "label": "Run Drug Discovery (~4 min)", "style": "primary",
                         "data": {"gene": gene, "variant": variant}},
                        {"id": "skip", "label": "Skip", "style": "secondary", "data": {}},
                    ]),
                ]

        return None

    # ── Skills ─────────────────────────────────────────────────────────────────

    # ── Medication management ────────────────────────────────────────────────

    _ADD_PATTERNS = re.compile(
        r"(?:add|start|prescribe|begin|initiate|put (?:her|him|them|patient) on)\s+(.+)",
        re.IGNORECASE,
    )
    _STOP_PATTERNS = re.compile(
        r"(?:stop|discontinue|d/c|dc|remove|cancel|take (?:her|him|them|patient) off)\s+(.+)",
        re.IGNORECASE,
    )
    _SWITCH_PATTERNS = re.compile(
        r"(?:switch|change|replace|swap)\s+(.+?)\s+(?:to|with|for)\s+(.+)",
        re.IGNORECASE,
    )

    async def _detect_med_intent(self, text: str, patient_id: str | None) -> list[dict] | None:
        """Detect medication add/stop/switch from natural language. Returns blocks or None."""
        if not patient_id:
            return None

        try:
            from app.patients.service import PatientService
            svc = PatientService()
        except Exception:
            return None

        # Switch: "switch codeine to morphine"
        m = self._SWITCH_PATTERNS.search(text)
        if m:
            old_drug = m.group(1).strip().rstrip(".,;")
            new_drug = m.group(2).strip().rstrip(".,;")
            reason = self._extract_reason(text) or f"Switched from {old_drug}"
            return await self._do_switch_med(svc, patient_id, old_drug, new_drug, reason)

        # Stop: "stop codeine"
        m = self._STOP_PATTERNS.search(text)
        if m:
            drug_text = m.group(1).strip().rstrip(".,;")
            reason = self._extract_reason(text) or "Discontinued per physician"
            return await self._do_stop_med(svc, patient_id, drug_text, reason)

        # Add: "add morphine 10mg q4h"
        m = self._ADD_PATTERNS.search(text)
        if m:
            med_text = m.group(1).strip().rstrip(".,;")
            return await self._do_add_med(svc, patient_id, med_text)

        return None

    def _extract_reason(self, text: str) -> str | None:
        """Extract reason from text like 'stop codeine — CYP2D6 PM' or 'because of...'"""
        for sep in ["—", "-", "because", "due to", "reason:", "since"]:
            if sep in text.lower():
                idx = text.lower().index(sep)
                reason = text[idx + len(sep):].strip().rstrip(".,;")
                if reason:
                    return reason
        return None

    def _parse_med_text(self, text: str) -> tuple[str, str, str]:
        """Parse 'morphine 10mg q4h' → (drug, dose, frequency)"""
        parts = text.split()
        drug = parts[0] if parts else text
        dose = ""
        freq = ""
        for p in parts[1:]:
            if any(u in p.lower() for u in ["mg", "mcg", "ml", "g", "iu", "unit"]):
                dose = p
            elif any(u in p.lower() for u in ["daily", "bid", "tid", "qid", "q4h", "q6h", "q8h", "prn", "qhs", "weekly"]):
                freq = p
            elif not dose:
                dose = p
            elif not freq:
                freq = p
        return drug, dose, freq

    async def _do_add_med(self, svc, patient_id: str, med_text: str) -> list[dict]:
        drug, dose, freq = self._parse_med_text(med_text)
        blocks: list[dict] = []

        # Add medication
        try:
            svc.add_medication(patient_id, drug, dose=dose or None, frequency=freq or None)
            dose_str = f" {dose}" if dose else ""
            freq_str = f" {freq}" if freq else ""
            blocks.append(_text_block(f"✅ Added **{drug}**{dose_str}{freq_str} to medication list."))
        except Exception as e:
            return [_text_block(f"❌ Failed to add medication: {e}")]

        # Auto-check interactions
        alerts = svc.check_interactions(patient_id)
        new_alerts = [a for a in alerts if drug.lower() in a.get("drug", "").lower()]
        if new_alerts:
            blocks.append(_text_block(f"⚠️ **{len(new_alerts)} interaction(s)** found with {drug}:"))
            for a in new_alerts:
                blocks.append(_alert_block(
                    severity=a.get("severity", "moderate"),
                    gene=a.get("gene", ""),
                    drug=a.get("drug", ""),
                    message=a.get("message", ""),
                    recommendation=a.get("recommendation", ""),
                ))
        else:
            blocks.append(_text_block(f"✅ No pharmacogenomic interactions found with **{drug}**."))

        return blocks

    async def _do_stop_med(self, svc, patient_id: str, drug_text: str, reason: str) -> list[dict]:
        drug = drug_text.split()[0]  # first word is the drug name
        meds = svc.list_medications(patient_id)
        matched = [m for m in meds if m["drug_name"].lower() == drug.lower() and m["status"] == "active"]

        if not matched:
            return [_text_block(f"No active medication matching **{drug}** found for this patient.")]

        for m in matched:
            svc.update_medication(m["id"], status="discontinued", notes=reason)

        blocks = [_text_block(
            f"🛑 Discontinued **{drug}**.\n"
            f"*Reason: {reason}*"
        )]

        # Show remaining active meds
        remaining = [m for m in svc.list_medications(patient_id) if m["status"] == "active"]
        if remaining:
            med_list = ", ".join(f"**{m['drug_name']}** {m.get('dose','')}" for m in remaining)
            blocks.append(_text_block(f"Active medications: {med_list}"))

        return blocks

    async def _do_switch_med(self, svc, patient_id: str, old_drug: str, new_drug: str, reason: str) -> list[dict]:
        blocks: list[dict] = []

        # Stop old
        stop_blocks = await self._do_stop_med(svc, patient_id, old_drug, f"Switched to {new_drug}: {reason}")
        blocks.extend(stop_blocks)

        # Add new
        add_blocks = await self._do_add_med(svc, patient_id, new_drug)
        blocks.extend(add_blocks)

        return blocks

    # ── Skills ─────────────────────────────────────────────────────────────────

    async def _handle_skill(self, message: str, conversation_id: str, patient_id: str | None) -> list[dict]:
        parts = message.strip().split(maxsplit=1)
        cmd = parts[0][1:].lower()
        args = parts[1] if len(parts) > 1 else ""

        if cmd == "check":
            return await self._skill_check(patient_id)
        elif cmd == "discover":
            return await self._skill_discover(args, patient_id)
        elif cmd == "report":
            return await self._skill_report(conversation_id, patient_id)
        elif cmd == "alternatives":
            return await self._skill_alternatives(args, patient_id)
        elif cmd == "explain":
            return await self._skill_explain(args)
        elif cmd == "review":
            return await self._skill_review(patient_id)
        elif cmd == "meds":
            return await self._skill_list_meds(patient_id)
        elif cmd == "add":
            if not patient_id:
                return [_text_block("No patient selected.")]
            from app.patients.service import PatientService
            return await self._do_add_med(PatientService(), patient_id, args)
        elif cmd == "stop":
            if not patient_id:
                return [_text_block("No patient selected.")]
            from app.patients.service import PatientService
            return await self._do_stop_med(PatientService(), patient_id, args, "Discontinued via chat")
        elif cmd == "drug":
            return await self._skill_drug_info(args)
        elif cmd == "interactions":
            return await self._skill_drug_interactions(args)
        else:
            return [_text_block(
                f"Unknown command: `/{cmd}`\n\n"
                "Available commands:\n"
                "- `/check` — Check drug interactions\n"
                "- `/meds` — List current medications\n"
                "- `/add [drug] [dose] [freq]` — Add medication\n"
                "- `/stop [drug]` — Discontinue medication\n"
                "- `/discover [gene] [variant]` — Run drug discovery\n"
                "- `/alternatives [drug]` — Find safe alternatives\n"
                "- `/explain [gene]` — Gene info\n"
                "- `/report` — Generate report"
            )]

    async def _skill_drug_info(self, drug_name: str) -> list[dict]:
        """Fetch drug information from OpenFDA."""
        if not drug_name.strip():
            return [_text_block("Usage: `/drug [name]` — e.g. `/drug warfarin`")]
        from app.knowledge.drug_lookup import DrugLookup
        info = await DrugLookup().get_drug_info(drug_name.strip())
        if not info:
            return [_text_block(f"No FDA label data found for **{drug_name}**. Try a generic name.")]

        lines = [f"## {drug_name.title()} — FDA Drug Information\n"]
        if info.get("brand_names"):
            lines.append(f"**Brand names:** {', '.join(info['brand_names'][:5])}\n")
        if info.get("mechanism"):
            lines.append(f"**Mechanism:** {info['mechanism']}\n")
        if info.get("indications"):
            lines.append(f"**Indications:** {info['indications']}\n")
        if info.get("warnings"):
            lines.append(f"**Warnings:** {info['warnings']}\n")
        if info.get("contraindications"):
            lines.append(f"**Contraindications:** {info['contraindications']}\n")
        if info.get("dosage"):
            lines.append(f"**Dosage:** {info['dosage']}\n")
        lines.append(f"\n*Source: OpenFDA*")
        return [_text_block("\n".join(lines))]

    async def _skill_drug_interactions(self, drug_name: str) -> list[dict]:
        """Fetch drug-drug interactions from RxNorm."""
        if not drug_name.strip():
            return [_text_block("Usage: `/interactions [drug]` — e.g. `/interactions warfarin`")]
        from app.knowledge.drug_lookup import DrugLookup
        pairs = await DrugLookup().get_interactions(drug_name.strip())
        if not pairs:
            return [_text_block(f"No interactions found for **{drug_name}** in RxNorm.")]

        lines = [f"## Drug Interactions for {drug_name.title()}\n"]
        for p in pairs[:15]:
            sev = p.get("severity", "")
            sev_icon = {"high": "🔴", "moderate": "🟡", "low": "🟢"}.get(sev.lower(), "⚪")
            lines.append(f"- {sev_icon} **{p['drug']}** ({sev}): {p['description']}")
        lines.append(f"\n*Source: RxNorm / NLM*")
        return [_text_block("\n".join(lines))]

    async def _skill_list_meds(self, patient_id: str | None) -> list[dict]:
        if not patient_id:
            return [_text_block("No patient selected.")]
        try:
            from app.patients.service import PatientService
            svc = PatientService()
            meds = svc.list_medications(patient_id)
        except Exception as e:
            return [_text_block(f"Error: {e}")]

        if not meds:
            return [_text_block("No medications recorded for this patient.")]

        active = [m for m in meds if m["status"] == "active"]
        discontinued = [m for m in meds if m["status"] == "discontinued"]

        lines = ["### Current Medications\n"]
        if active:
            for m in active:
                dose = f" {m['dose']}" if m.get("dose") else ""
                freq = f" {m['frequency']}" if m.get("frequency") else ""
                lines.append(f"- **{m['drug_name']}**{dose}{freq}")
        else:
            lines.append("*No active medications*")

        if discontinued:
            lines.append(f"\n### Discontinued ({len(discontinued)})")
            for m in discontinued:
                reason = f" — {m['notes']}" if m.get("notes") else ""
                lines.append(f"- ~~{m['drug_name']}~~{reason}")

        return [_text_block("\n".join(lines))]

    async def _skill_review(self, patient_id: str | None) -> list[dict]:
        """Full patient review — creates a multi-step plan."""
        if not patient_id:
            return [_text_block("No patient selected. Use `/review` while viewing a patient.")]

        try:
            from app.patients.service import PatientService
            svc = PatientService()
            patient = svc.get_patient(patient_id)
        except Exception as e:
            return [_text_block(f"Error loading patient: {e}")]

        # Build document list for the plan
        docs = []
        for doc in patient.get("documents", []):
            path = svc.get_document_path(doc["id"])
            if path:
                docs.append({
                    "name": doc.get("original_name", doc.get("filename", "document")),
                    "path": path,
                    "content_type": doc.get("content_type", "text/plain"),
                })

        # Create the plan
        plan = self.planner.create_plan("patient_review", {
            "patient_id": patient_id,
            "patient_name": patient.get("name", "Unknown"),
            "documents": docs,
        })

        blocks: list[dict] = [
            _text_block(f"📋 Created a review plan for **{patient.get('name', 'Unknown')}** with {len(plan.steps)} steps."),
            plan.to_block(),
            {"type": "actions", "buttons": [
                {"id": "plan_continue", "label": "Start Review", "style": "primary",
                 "data": {"plan_id": plan.id}},
                {"id": "plan_stop", "label": "Cancel", "style": "secondary",
                 "data": {"plan_id": plan.id}},
            ]},
        ]
        return blocks

    async def _skill_check(self, patient_id: str | None) -> list[dict]:
        if not patient_id:
            return [_text_block("No patient selected. Please provide a patient ID to check interactions.")]

        try:
            from app.patients.service import PatientService
            svc = PatientService()
            alerts = svc.check_interactions(patient_id)
        except Exception as e:
            logger.error("check_interactions error: %s", e)
            return [_text_block(f"Error checking interactions: {e}")]

        if not alerts:
            return [_text_block("✅ No drug interactions found with current medications.")]

        blocks: list[dict] = [
            _text_block(f"⚠️ Found **{len(alerts)} drug interaction(s)**:")
        ]
        for a in alerts:
            blocks.append(_alert_block(
                severity=a.get("severity", "moderate"),
                gene=a.get("gene", ""),
                drug=a.get("drug", ""),
                message=a.get("message", ""),
                recommendation=a.get("recommendation", ""),
            ))
        return blocks

    async def _skill_discover(self, args: str, patient_id: str | None) -> list[dict]:
        """Parse gene + variant from args and start pipeline."""
        tokens = args.strip().split()
        gene = tokens[0].upper() if tokens else ""
        variant = " ".join(tokens[1:]) if len(tokens) > 1 else ""

        if not gene:
            return [_text_block(
                "Usage: `/discover [gene] [variant]`\n\nExample: `/discover CYP2D6 *4/*4`"
            )]

        job_id = str(uuid.uuid4())

        try:
            from app.api.pipeline import jobs as pipeline_jobs, PipelineJob
            pipeline_jobs[job_id] = PipelineJob(id=job_id, status="queued",
                                                 gene=gene, variant=variant)
            import asyncio
            asyncio.create_task(
                _run_pipeline_background(job_id, gene, variant, pipeline_jobs)
            )
        except Exception as e:
            logger.warning("Could not start pipeline: %s", e)

        return [
            _text_block(f"Starting drug discovery for **{gene}** {variant}..."),
            _progress_block(job_id, "started", f"Running drug discovery for {gene} {variant}..."),
        ]

    async def _skill_report(self, conversation_id: str, patient_id: str | None) -> list[dict]:
        """Generate a summary report for the conversation."""
        lines = ["## Clinical Report\n"]

        if patient_id:
            try:
                from app.patients.service import PatientService
                svc = PatientService()
                patient = svc.get_patient(patient_id)
                if patient:
                    name = patient.get("name", "Unknown")
                    mrn = patient.get("mrn", "")
                    variants = [v for v in patient.get("variants", []) if v.get("confirmed")]
                    meds = [m for m in patient.get("medications", []) if m.get("status") == "active"]
                    alerts = [a for a in patient.get("alerts", []) if not a.get("resolved")]

                    lines.append(f"**Patient:** {name}")
                    if mrn:
                        lines.append(f"**MRN:** {mrn}")
                    lines.append(f"**Variants:** {len(variants)} confirmed")
                    lines.append(f"**Medications:** {len(meds)} active")
                    lines.append(f"**Unresolved alerts:** {len(alerts)}\n")

                    if variants:
                        lines.append("### Variants")
                        for v in variants:
                            pheno = f" — {v['phenotype']}" if v.get("phenotype") else ""
                            lines.append(f"- {v['gene']} {v['variant']}{pheno}")
                        lines.append("")

                    if alerts:
                        lines.append("### Drug Interactions")
                        for a in alerts:
                            lines.append(f"- **{a.get('severity', '').upper()}** {a.get('gene')} + {a.get('drug')}: {a.get('recommendation', '')}")
            except Exception as e:
                logger.error("report error: %s", e)

        history = self._conversations.get(conversation_id, [])
        if history:
            lines.append(f"\n*Report generated from {len(history)} conversation messages.*")

        return [_text_block("\n".join(lines))]

    async def _skill_alternatives(self, args: str, patient_id: str | None) -> list[dict]:
        """Find safe drug alternatives for patient's genotype."""
        drug = args.strip().lower()
        if not drug:
            return [_text_block("Usage: `/alternatives [drug]`\n\nExample: `/alternatives codeine`")]

        blocks: list[dict] = []

        # Get patient phenotypes
        patient_phenotypes: dict[str, str] = {}
        if patient_id:
            try:
                from app.patients.service import PatientService
                variants = PatientService().get_variants(patient_id)
                for v in variants:
                    if v.get("confirmed") and v.get("phenotype"):
                        patient_phenotypes[v["gene"]] = v["phenotype"]
            except Exception:
                pass

        # Look up the drug with all known genes
        alts_found = []
        for gene in self._genes[:20]:
            pheno = patient_phenotypes.get(gene)
            rec = self.rule_engine.lookup(gene, drug, phenotype=pheno)
            if rec.get("found") and rec.get("alternatives"):
                alts_found.extend(rec["alternatives"])

        if alts_found:
            # Deduplicate
            unique_alts = list(dict.fromkeys(alts_found))
            lines = [f"**Alternatives to {drug.title()}** (based on patient genotype):\n"]
            for alt in unique_alts[:8]:
                lines.append(f"- {alt}")
            blocks.append(_text_block("\n".join(lines)))
        else:
            blocks.append(_text_block(
                f"No specific CPIC alternatives found for **{drug}**.\n\n"
                "This may mean the drug has no pharmacogenomic interactions, "
                "or the patient's genotype is not contraindicated."
            ))

        return blocks

    async def _skill_explain(self, args: str) -> list[dict]:
        """Explain a gene's pharmacogenomic significance."""
        gene = args.strip().upper()
        if not gene:
            return [_text_block("Usage: `/explain [gene]`\n\nExample: `/explain CYP2D6`")]

        info = self.rule_engine.get_gene_info(gene)
        if not info.get("affected_drugs"):
            return [_text_block(f"No pharmacogenomic data found for **{gene}**.")]

        return self._format_gene_info_blocks([info])

    # ── File upload handling ───────────────────────────────────────────────────

    async def _handle_attachments(
        self,
        attachments: list[dict],
        conversation_id: str,
        patient_id: str | None,
    ) -> list[dict]:
        blocks: list[dict] = []

        for att in attachments:
            filename = att.get("filename", "document")

            # Acknowledge file receipt
            blocks.append({"type": "file", "filename": filename,
                            "status": "parsing", "message": "Extracting variants with AI..."})

            # Parse with LLM
            try:
                from app.patients.parser import parse_document
                variants = await parse_document(att.get("path", ""), att.get("content_type", ""))
            except Exception as e:
                logger.error("parse_document error: %s", e)
                variants = []

            if variants:
                items = []
                for v in variants:
                    items.append({
                        "id": f"{v.get('gene', 'UNK')}_{v.get('variant', 'UNK')}",
                        "label": f"{v.get('gene', '')} {v.get('variant', '')} ({v.get('phenotype', 'Unknown')})",
                        "checked": v.get("confidence", 0) > 0.8,
                        "meta": v,
                    })

                blocks.append(_checklist_block(
                    f"Extracted {len(variants)} variant(s) from {filename}",
                    items,
                    action_id="confirm_variants",
                ))

                if not patient_id:
                    blocks.append(_actions_block([
                        {"id": "create_patient", "label": "Create new patient", "style": "primary", "data": {}},
                        {"id": "select_patient", "label": "Add to existing patient", "style": "secondary", "data": {}},
                    ]))
            else:
                blocks.append(_text_block(f"No genetic variants found in **{filename}**."))

        return blocks

    # ── Action handling ────────────────────────────────────────────────────────

    async def _handle_action(
        self,
        action: dict,
        conversation_id: str,
        patient_id: str | None,
    ) -> list[dict]:
        action_id = action.get("action_id", "")
        data = action.get("data", {})

        if action_id == "confirm_variants":
            return await self._action_confirm_variants(data, patient_id)

        elif action_id == "run_discovery":
            gene = data.get("gene", "")
            variant = data.get("variant", "")
            return await self._skill_discover(f"{gene} {variant}".strip(), patient_id)

        elif action_id == "add_medication":
            drug = data.get("drug", "")
            if not drug:
                return [_text_block("No drug specified.")]
            if not patient_id:
                return [_text_block("No patient selected.")]
            try:
                from app.patients.service import PatientService
                PatientService().add_medication(patient_id, drug)
                return [_text_block(f"Added **{drug}** to medication list.")]
            except Exception as e:
                return [_text_block(f"Error adding medication: {e}")]

        elif action_id == "skip":
            return [_text_block("Skipped.")]

        elif action_id == "plan_continue":
            plan = self.planner.get_plan(data.get("plan_id", ""))
            if plan:
                return await self.planner.execute_next_step(plan)
            return [_text_block("Plan not found.")]

        elif action_id == "plan_skip":
            plan = self.planner.get_plan(data.get("plan_id", ""))
            if plan:
                step = plan.steps[plan.current_step] if plan.current_step < len(plan.steps) else None
                if step:
                    step["status"] = "skipped"
                    plan.mark_step(step["id"], "skipped", "Skipped by user")
                    plan.current_step += 1
                return await self.planner.execute_next_step(plan)
            return [_text_block("Plan not found.")]

        elif action_id == "plan_stop":
            plan = self.planner.get_plan(data.get("plan_id", ""))
            if plan:
                for s in plan.steps[plan.current_step:]:
                    s["status"] = "cancelled"
                return [_text_block(f"🛑 Plan stopped. {plan.current_step}/{len(plan.steps)} steps completed."),
                        plan.to_block()]
            return [_text_block("Plan not found.")]

        else:
            return [_text_block(f"Unknown action: `{action_id}`")]

    async def _action_confirm_variants(self, data: dict, patient_id: str | None) -> list[dict]:
        if not patient_id:
            return [_text_block("No patient selected. Please select or create a patient first.")]

        confirmed = [item for item in data.get("items", []) if item.get("checked")]
        if not confirmed:
            return [_text_block("No variants selected.")]

        try:
            from app.patients.service import PatientService
            svc = PatientService()
            for item in confirmed:
                meta = item.get("meta", {})
                svc.add_variant(
                    patient_id,
                    gene=meta.get("gene", ""),
                    variant=meta.get("variant", ""),
                    phenotype=meta.get("phenotype"),
                    source="llm_extraction",
                    confirmed=True,
                )
        except Exception as e:
            return [_text_block(f"Error saving variants: {e}")]

        blocks: list[dict] = [
            _text_block(f"Saved **{len(confirmed)} variant(s)** to patient profile.")
        ]

        # Auto-check interactions
        try:
            from app.patients.service import PatientService
            alerts = PatientService().check_interactions(patient_id)
            if alerts:
                blocks.append(_text_block(f"⚠️ Found **{len(alerts)} drug interaction(s)**:"))
                for a in alerts:
                    blocks.append(_alert_block(
                        severity=a.get("severity", "moderate"),
                        gene=a.get("gene", ""),
                        drug=a.get("drug", ""),
                        message=a.get("message", ""),
                        recommendation=a.get("recommendation", ""),
                    ))
            else:
                blocks.append(_text_block("✅ No drug interactions found with current medications."))
        except Exception as e:
            logger.warning("check_interactions error: %s", e)

        return blocks

    # ── Entity extraction (identical to v1) ────────────────────────────────────

    def _extract_genes(self, text: str) -> list[str]:
        found = []
        upper_text = text.upper()
        for gene in self._genes:
            pattern = r"(?<![A-Z0-9])" + re.escape(gene.upper()) + r"(?![A-Z0-9])"
            if re.search(pattern, upper_text):
                found.append(gene)
        gene_pattern = re.compile(r'\b([A-Z][A-Z0-9]{2,}[0-9](?:[A-Z][0-9]?)?)\b')
        for match in gene_pattern.finditer(text):
            candidate = match.group(1)
            if candidate not in [g.upper() for g in found] and len(candidate) >= 3:
                found.append(candidate)
        return found

    def _extract_drugs(self, text: str) -> list[str]:
        found = []
        lower_text = text.lower()
        # Exact match first
        for drug in sorted(self._drugs, key=len, reverse=True):
            pattern = r"(?<![a-z])" + re.escape(drug.lower()) + r"(?![a-z])"
            if re.search(pattern, lower_text):
                found.append(drug)
        if found:
            return found

        # Fuzzy match — find drugs within edit distance 2
        words = re.findall(r'[a-z]{4,}', lower_text)
        for word in words:
            best_match = None
            best_dist = 3  # max edit distance
            for drug in self._drugs:
                d = self._edit_distance(word, drug.lower())
                if d < best_dist:
                    best_dist = d
                    best_match = drug
            if best_match and best_dist <= 2:
                found.append(best_match)
                logger.info("Fuzzy matched '%s' → '%s' (distance=%d)", word, best_match, best_dist)
        return found

    @staticmethod
    def _edit_distance(s1: str, s2: str) -> int:
        """Levenshtein distance between two strings."""
        if len(s1) < len(s2):
            return ChatEngineV2._edit_distance(s2, s1)
        if len(s2) == 0:
            return len(s1)
        prev = range(len(s2) + 1)
        for i, c1 in enumerate(s1):
            curr = [i + 1]
            for j, c2 in enumerate(s2):
                curr.append(min(prev[j + 1] + 1, curr[j] + 1, prev[j] + (c1 != c2)))
            prev = curr
        return prev[len(s2)]

    def _extract_phenotypes(self, text: str) -> list[str]:
        lower = text.lower()
        for abbr_pat, full in PHENOTYPE_ABBR.items():
            lower = re.sub(abbr_pat, full, lower)
        found = []
        for pattern in PHENOTYPE_PATTERNS:
            if pattern in lower:
                found.append(pattern)
        return found

    def _extract_diplotypes(self, text: str) -> list[str]:
        results = DIPLOTYPE_RE.findall(text)
        hgvs = re.findall(r'p\.\w{3}\d+\w{3}', text)
        results.extend(hgvs)
        return results


# ── Background pipeline helper ─────────────────────────────────────────────────

async def _run_pipeline_background(job_id: str, gene: str, variant: str, jobs: dict) -> None:
    """Fire-and-forget pipeline runner."""
    try:
        from app.pipeline.runner import run_pipeline
        await run_pipeline(job_id, gene, variant, jobs)
    except Exception as e:
        logger.error("Pipeline error for job %s: %s", job_id, e)
        if job_id in jobs:
            jobs[job_id].status = "error"
            jobs[job_id].error = str(e)
