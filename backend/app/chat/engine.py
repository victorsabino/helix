"""
Chat Engine v1 — pattern matching + CPIC rule engine.

No LLM. Deterministic. Zero hallucination risk.
All responses are directly backed by CPIC guidelines.
"""

import re
from functools import cached_property
from typing import Any

from app.chat.rule_engine import PGxRuleEngine

# ── Known phenotype patterns (ordered: longest first to avoid partial matches) ──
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
    "extensive metabolizer",     # legacy term = normal
    "indeterminate",
]

# Abbreviation map
PHENOTYPE_ABBR = {
    r"\bpm\b": "poor metabolizer",
    r"\bim\b": "intermediate metabolizer",
    r"\bnm\b": "normal metabolizer",
    r"\bem\b": "normal metabolizer",
    r"\bum\b": "ultrarapid metabolizer",
    r"\burm\b": "ultrarapid metabolizer",
    r"\brm\b": "rapid metabolizer",
}

# Diplotype: *N/*M patterns
DIPLOTYPE_RE = re.compile(r"\*\d+[a-z]?/\*\d+[a-z]?(?:x\d+)?", re.IGNORECASE)


class ChatEngine:
    """v1: Pattern matching + CPIC rule engine. No LLM. Deterministic."""

    def __init__(self, db_path: str | None = None):
        kwargs = {"db_path": db_path} if db_path else {}
        self._rule_engine = PGxRuleEngine(**kwargs)
        self._gene_set: set[str] | None = None
        self._drug_set: set[str] | None = None
        # In-memory conversation store: conversation_id → list of message dicts
        self._conversations: dict[str, list[dict]] = {}

    @cached_property
    def _genes(self) -> list[str]:
        return self._rule_engine.list_genes()

    @cached_property
    def _drugs(self) -> list[str]:
        return self._rule_engine.list_drugs()

    async def process(self, message: str, conversation_id: str | None = None) -> dict:
        """Process a user message and return a structured response dict."""
        text = message.strip()

        # Store user message
        if conversation_id:
            self._conversations.setdefault(conversation_id, [])
            self._conversations[conversation_id].append({"role": "user", "content": text})

        # ── Entity extraction ──────────────────────────────────────────────────
        genes = self._extract_genes(text)
        drugs = self._extract_drugs(text)
        phenotypes = self._extract_phenotypes(text)
        diplotypes = self._extract_diplotypes(text)

        # ── Carry forward context from prior messages if no entities found ─────
        if conversation_id and (not genes or not phenotypes):
            history = self._conversations.get(conversation_id, [])
            for msg in reversed(history[:-1]):  # skip the current message we just appended
                if msg.get("entities"):
                    prior = msg["entities"]
                    if not genes:
                        genes = prior.get("genes", [])
                    if not phenotypes:
                        phenotypes = prior.get("phenotypes", [])
                    if not diplotypes:
                        diplotypes = prior.get("diplotypes", [])
                    break

        results: list[dict] = []

        # ── Lookup path: gene + drug ───────────────────────────────────────────
        if genes and drugs:
            for gene in genes:
                for drug in drugs:
                    rec = self._rule_engine.lookup(
                        gene, drug,
                        phenotype=phenotypes[0] if phenotypes else None,
                        diplotype=diplotypes[0] if diplotypes else None,
                    )
                    if rec.get("found"):
                        results.append(rec)

        # ── Gene + phenotype/diplotype only — list all drugs ──────────────────
        if genes and not drugs and (phenotypes or diplotypes):
            pheno = phenotypes[0] if phenotypes else None
            # If diplotype given and no phenotype, rule engine resolves internally
            for gene in genes:
                affected = self._rule_engine.get_all_affected_drugs(gene, pheno)
                if affected:
                    results.extend(affected[:10])  # cap to 10 per gene

        # ── Gene only — gene info ─────────────────────────────────────────────
        if genes and not drugs and not phenotypes and not diplotypes:
            gene_infos = []
            for gene in genes[:3]:
                info = self._rule_engine.get_gene_info(gene)
                if info.get("affected_drugs"):
                    gene_infos.append(info)
            if gene_infos:
                result = self._format_gene_info_response(message, gene_infos)
                self._store_assistant(conversation_id, result, genes, drugs, phenotypes, diplotypes)
                return result

        # ── FTS fallback ──────────────────────────────────────────────────────
        if not results:
            results = self._rule_engine.search(message, limit=5)

        result = self._format_response(
            message, results,
            entities={"genes": genes, "drugs": drugs, "phenotypes": phenotypes, "diplotypes": diplotypes}
        )

        # ── LLM enrichment (optional, never overrides rule engine) ────────────
        if results and result["tier"] == "cpic_guideline":
            try:
                from app.chat.llm import enrich_response
                enrichment = await enrich_response(
                    text, result["message"],
                    {"genes": genes, "drugs": drugs},
                )
                if enrichment:
                    result["message"] = enrichment + "\n\n---\n\n" + result["message"]
                    result["llm_enriched"] = True
            except Exception as e:
                logger.debug("LLM enrichment skipped: %s", e)

        # ── Discovery offer: if no CPIC results but we have genes, check ClinVar ─
        if result["tier"] == "no_data" and genes:
            discovery = await self._check_discovery_offer(genes, diplotypes or phenotypes)
            if discovery:
                self._store_assistant(conversation_id, discovery, genes, drugs, phenotypes, diplotypes)
                return discovery

        self._store_assistant(conversation_id, result, genes, drugs, phenotypes, diplotypes)
        return result

    async def _check_discovery_offer(self, genes: list[str], variants: list[str]) -> dict | None:
        """Check ClinVar for pathogenic variants and offer drug discovery if found."""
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
                return self._format_discovery_offer(gene, variant, clinvar)

        return None

    def _format_discovery_offer(self, gene: str, variant: str, clinvar_data: dict) -> dict:
        sig = clinvar_data.get("clinical_significance", "Pathogenic")
        name = clinvar_data.get("name", variant)
        return {
            "message": (
                f"### {gene} — {name}\n\n"
                f"This variant is classified as **{sig}** in ClinVar.\n\n"
                f"**No pharmacogenomic guidelines available** for this variant.\n\n"
                f"Would you like to run computational drug discovery? "
                f"This uses AI-guided molecular design to identify potential therapeutic candidates.\n\n"
                f"*Estimated time: ~4 minutes*"
            ),
            "results": [],
            "citations": [{"source": "ClinVar", "title": clinvar_data.get("name", ""), "url": "https://www.ncbi.nlm.nih.gov/clinvar/"}],
            "entities": {"genes": [gene], "drugs": [], "phenotypes": [], "diplotypes": [variant]},
            "confidence": 1.0,
            "tier": "discovery_offer",
            "knowledge_panel": {"variant_data": clinvar_data, "type": "discovery_offer"},
            "discovery_offer": {"gene": gene, "variant": variant},
        }

    def _store_assistant(
        self,
        conversation_id: str | None,
        result: dict,
        genes: list,
        drugs: list,
        phenotypes: list,
        diplotypes: list,
    ) -> None:
        """Store the assistant response with entity context for future carryover."""
        if not conversation_id:
            return
        self._conversations[conversation_id].append({
            "role": "assistant",
            "content": result.get("message", ""),
            "entities": {
                "genes": genes,
                "drugs": drugs,
                "phenotypes": phenotypes,
                "diplotypes": diplotypes,
            },
        })

    # ── Entity extraction ──────────────────────────────────────────────────────

    def _extract_genes(self, text: str) -> list[str]:
        """Extract gene symbols from text. Checks CPIC list first, then generic gene patterns."""
        found = []
        upper_text = text.upper()
        # Check CPIC genes first
        for gene in self._genes:
            pattern = r"(?<![A-Z0-9])" + re.escape(gene.upper()) + r"(?![A-Z0-9])"
            if re.search(pattern, upper_text):
                found.append(gene)
        # Also extract gene-like patterns not in CPIC (e.g. COL5A1, BRCA1, TP53)
        gene_pattern = re.compile(r'\b([A-Z][A-Z0-9]{2,}[0-9](?:[A-Z][0-9]?)?)\b')
        for match in gene_pattern.finditer(text):
            candidate = match.group(1)
            if candidate not in [g.upper() for g in found] and len(candidate) >= 3:
                found.append(candidate)
        return found

    def _extract_drugs(self, text: str) -> list[str]:
        """Extract drug names from text using CPIC drug list."""
        found = []
        lower_text = text.lower()
        # Sort longest first to prevent partial matches
        for drug in sorted(self._drugs, key=len, reverse=True):
            pattern = r"(?<![a-z])" + re.escape(drug.lower()) + r"(?![a-z])"
            if re.search(pattern, lower_text):
                found.append(drug)
        return found

    def _extract_phenotypes(self, text: str) -> list[str]:
        """Extract metabolizer phenotypes from text."""
        lower = text.lower()

        # Expand abbreviations first
        for abbr_pat, full in PHENOTYPE_ABBR.items():
            lower = re.sub(abbr_pat, full, lower)

        found = []
        for pattern in PHENOTYPE_PATTERNS:
            if pattern in lower:
                found.append(pattern)

        return found

    def _extract_diplotypes(self, text: str) -> list[str]:
        """Extract star allele diplotypes like *4/*4 and HGVS variants like p.Gly874Glu."""
        results = DIPLOTYPE_RE.findall(text)
        # Also extract HGVS protein variants
        hgvs = re.findall(r'p\.\w{3}\d+\w{3}', text)
        results.extend(hgvs)
        return results

    # ── Response formatting ────────────────────────────────────────────────────

    def _format_response(
        self,
        query: str,
        results: list[dict],
        entities: dict | None = None,
    ) -> dict:
        if not results:
            return {
                "message": (
                    "I couldn't find any pharmacogenomic information matching your query.\n\n"
                    "Try specifying:\n"
                    "- A **gene** (e.g., CYP2D6, CYP2C19, VKORC1)\n"
                    "- A **drug** (e.g., codeine, clopidogrel, warfarin)\n"
                    "- A **phenotype** (e.g., Poor Metabolizer, Ultrarapid Metabolizer)"
                ),
                "results": [],
                "citations": [],
                "entities": entities,
                "confidence": 0.0,
                "tier": "no_data",
                "knowledge_panel": None,
            }

        # Deduplicate by (gene, drug, phenotype)
        seen: set[tuple] = set()
        unique: list[dict] = []
        for r in results:
            key = (r.get("gene", ""), r.get("drug", ""), r.get("phenotype", ""))
            if key not in seen:
                seen.add(key)
                unique.append(r)

        # Format markdown message
        lines: list[str] = []
        citations: list[dict] = []
        citation_urls: set[str] = set()

        for r in unique[:8]:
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

            # Header
            header_parts = []
            if gene:
                header_parts.append(gene)
            if drug:
                header_parts.append(f"**{drug.title()}**")
            if phenotype:
                header_parts.append(f"({phenotype})")
            lines.append("### " + " — ".join(header_parts) if header_parts else "### Recommendation")

            # CPIC level badge
            level_badges = {"A": "🔵 Level A", "B": "🟢 Level B", "C": "🟡 Level C", "D": "⚪ Level D"}
            badge = level_badges.get(cpic_level, "")
            strength_badge = f"**{classification}**" if classification else ""
            if badge or strength_badge:
                lines.append(f"{badge}  {strength_badge}".strip())
            lines.append("")

            if recommendation:
                lines.append(f"**Recommendation:** {recommendation}")
                lines.append("")

            if implications:
                lines.append(f"**Implications:** {implications}")
                lines.append("")

            if alts:
                lines.append(f"**Possible alternatives:** {', '.join(alts)}")
                lines.append("")

            # Citation
            lines.append(f"*Source: [{guideline_name}]({guideline_url})*")
            lines.append("")
            lines.append("---")
            lines.append("")

            # Collect citations
            if guideline_url not in citation_urls:
                citation_urls.add(guideline_url)
                citations.append(r.get("citation") or {
                    "source": "CPIC",
                    "title": guideline_name,
                    "url": guideline_url,
                })

        # Trim trailing separator
        while lines and lines[-1] in ("---", ""):
            lines.pop()

        message_text = "\n".join(lines)

        # Knowledge panel: structured data for side panel
        knowledge_panel: dict[str, Any] | None = None
        if unique:
            first = unique[0]
            knowledge_panel = {
                "gene": first.get("gene"),
                "drug": first.get("drug"),
                "phenotype": first.get("phenotype"),
                "cpic_level": first.get("cpic_level"),
                "total_results": len(unique),
                "all_results": unique,
            }

        return {
            "message": message_text,
            "results": unique,
            "citations": citations,
            "entities": entities,
            "confidence": 1.0,
            "tier": "cpic_guideline",
            "knowledge_panel": knowledge_panel,
        }

    def _format_gene_info_response(self, query: str, gene_infos: list[dict]) -> dict:
        """Format a gene overview response when no drug is specified."""
        lines: list[str] = []
        citations: list[dict] = []

        for info in gene_infos[:2]:
            gene = info["gene"]
            affected = info["affected_drugs"]

            lines.append(f"## {gene} Pharmacogenomics Overview")
            lines.append("")

            level_a = [d for d in affected if d.get("cpic_level") == "A"]
            level_b = [d for d in affected if d.get("cpic_level") == "B"]

            if level_a:
                lines.append(f"**Level A drugs** (highest evidence, {len(level_a)} drugs):")
                lines.append(", ".join(f"**{d['drug']}**" for d in level_a[:10]))
                lines.append("")

            if level_b:
                lines.append(f"**Level B drugs** ({len(level_b)} drugs):")
                lines.append(", ".join(d["drug"] for d in level_b[:10]))
                lines.append("")

            alleles = info["alleles"][:10]
            if alleles:
                lines.append(f"**Known alleles:** {', '.join(a['name'] for a in alleles)}")
                lines.append("")

            lines.append(f"*[View full {gene} guidelines on CPIC](https://cpicpgx.org/gene/{gene.lower()}/)*")
            lines.append("")

            citations.append({
                "source": "CPIC",
                "title": f"CPIC {gene} Gene Page",
                "url": f"https://cpicpgx.org/gene/{gene.lower()}/",
            })

        return {
            "message": "\n".join(lines).rstrip(),
            "results": None,
            "citations": citations,
            "entities": {"genes": [info["gene"] for info in gene_infos], "drugs": [], "phenotypes": [], "diplotypes": []},
            "confidence": 1.0,
            "tier": "cpic_guideline",
            "knowledge_panel": {
                "gene_infos": gene_infos,
                "type": "gene_overview",
            },
        }


# ── Smoke test ─────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import asyncio

    engine = ChatEngine()

    tests = [
        "What is the recommendation for CYP2D6 poor metabolizer taking codeine?",
        "My patient has CYP2C19 poor metabolizer phenotype and takes clopidogrel",
        "CYP2D6 PM on amitriptyline",
        "Tell me about CYP2D6",
        "avoid codeine ultrarapid metabolizer",
    ]

    for msg in tests:
        print(f"\n{'='*60}")
        print(f"Q: {msg}")
        result = asyncio.run(engine.process(msg))
        print(f"Tier: {result['tier']} | Confidence: {result['confidence']}")
        print(f"Entities: {result['entities']}")
        print(f"Response preview:\n{result['message'][:300]}")
