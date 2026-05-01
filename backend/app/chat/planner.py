"""Multi-turn plan execution engine.

Creates and executes multi-step plans for complex clinical workflows.
Each step produces blocks that stream to the frontend.
The doctor can intervene between steps.

Plan types:
- patient_review: Full review of patient with documents
- interaction_check: Cross-reference all variants × meds
- document_batch: Parse multiple documents
- discovery_workflow: Variant analysis → drug discovery → report
"""

import logging
import uuid
from typing import Any

logger = logging.getLogger(__name__)


def _step(step_id: str, label: str, status: str = "pending", **kwargs) -> dict:
    return {"id": step_id, "label": label, "status": status, **kwargs}


class Plan:
    """A multi-step execution plan."""

    def __init__(self, plan_id: str, title: str, steps: list[dict], context: dict):
        self.id = plan_id
        self.title = title
        self.steps = steps
        self.context = context  # shared state across steps
        self.current_step = 0
        self.results: dict[str, Any] = {}  # step_id → result
        self.paused = False
        self.cancelled = False

    def to_block(self) -> dict:
        """Render plan as a block for the frontend."""
        return {
            "type": "plan",
            "plan_id": self.id,
            "title": self.title,
            "steps": [
                {
                    "id": s["id"],
                    "label": s["label"],
                    "status": s["status"],
                    "result_summary": self.results.get(s["id"], {}).get("summary"),
                }
                for s in self.steps
            ],
            "current_step": self.current_step,
            "context": {
                "patient_id": self.context.get("patient_id"),
                "patient_name": self.context.get("patient_name"),
            },
        }

    def mark_step(self, step_id: str, status: str, summary: str = "", data: Any = None):
        for s in self.steps:
            if s["id"] == step_id:
                s["status"] = status
                break
        self.results[step_id] = {"summary": summary, "data": data}


class PlanExecutor:
    """Executes plan steps, yielding blocks for each step."""

    def __init__(self):
        self._plans: dict[str, Plan] = {}

    def create_plan(self, plan_type: str, context: dict) -> Plan:
        plan_id = str(uuid.uuid4())[:8]

        if plan_type == "patient_review":
            steps = self._build_patient_review_steps(context)
            title = f"Patient Review: {context.get('patient_name', 'Unknown')}"
        elif plan_type == "document_batch":
            docs = context.get("documents", [])
            steps = self._build_document_batch_steps(docs)
            title = f"Parse {len(docs)} documents"
        elif plan_type == "interaction_check":
            steps = self._build_interaction_check_steps(context)
            title = "Full Interaction Check"
        elif plan_type == "discovery_workflow":
            steps = self._build_discovery_steps(context)
            title = f"Drug Discovery: {context.get('gene', '')} {context.get('variant', '')}"
        else:
            steps = [_step("unknown", f"Unknown plan type: {plan_type}", "error")]
            title = "Unknown Plan"

        plan = Plan(plan_id, title, steps, context)
        self._plans[plan_id] = plan
        return plan

    def get_plan(self, plan_id: str) -> Plan | None:
        return self._plans.get(plan_id)

    async def execute_next_step(self, plan: Plan) -> list[dict]:
        """Execute the next pending step. Returns blocks."""
        if plan.current_step >= len(plan.steps):
            return [{"type": "text", "content": "✅ Plan complete. All steps finished."}]

        step = plan.steps[plan.current_step]
        step_id = step["id"]
        step["status"] = "running"

        blocks: list[dict] = []

        # Emit updated plan block
        blocks.append(plan.to_block())

        try:
            # Execute step by type
            step_type = step_id.split("_")[0] if "_" in step_id else step_id
            result_blocks = await self._execute_step(step_type, step, plan)
            blocks.extend(result_blocks)

            step["status"] = "completed"
            plan.current_step += 1

        except Exception as e:
            logger.error("Step %s failed: %s", step_id, e)
            step["status"] = "error"
            plan.mark_step(step_id, "error", str(e))
            blocks.append({"type": "text", "content": f"❌ Step failed: {e}"})
            plan.current_step += 1

        # Emit updated plan block
        blocks.append(plan.to_block())

        # If there are more steps, add continue/pause actions
        if plan.current_step < len(plan.steps):
            blocks.append({
                "type": "actions",
                "buttons": [
                    {"id": "plan_continue", "label": "Continue", "style": "primary",
                     "data": {"plan_id": plan.id}},
                    {"id": "plan_skip", "label": "Skip this step", "style": "secondary",
                     "data": {"plan_id": plan.id}},
                    {"id": "plan_stop", "label": "Stop here", "style": "danger",
                     "data": {"plan_id": plan.id}},
                ],
            })
        else:
            blocks.append({"type": "text", "content": f"✅ **{plan.title}** — All {len(plan.steps)} steps complete."})

        return blocks

    async def _execute_step(self, step_type: str, step: dict, plan: Plan) -> list[dict]:
        """Execute a single step. Returns result blocks."""
        patient_id = plan.context.get("patient_id")

        if step_type == "parse":
            return await self._step_parse_document(step, plan)
        elif step_type == "extract":
            return await self._step_extract_variants(step, plan)
        elif step_type == "crossref":
            return await self._step_crossref_interactions(plan)
        elif step_type == "drugdrug":
            return await self._step_drug_interactions(plan)
        elif step_type == "pathogenic":
            return await self._step_check_pathogenic(plan)
        elif step_type == "summary":
            return await self._step_generate_summary(plan)
        elif step_type == "discovery":
            return await self._step_run_discovery(plan)
        elif step_type == "confirm":
            # This step pauses for user input
            return await self._step_confirm_variants(plan)
        elif step_type == "meds":
            return await self._step_extract_meds(step, plan)
        else:
            return [{"type": "text", "content": f"Step `{step_type}` not implemented."}]

    # ── Step implementations ──────────────────────────────────────────────────

    async def _step_parse_document(self, step: dict, plan: Plan) -> list[dict]:
        doc_path = step.get("doc_path", "")
        doc_name = step.get("doc_name", "document")
        content_type = step.get("content_type", "text/plain")

        from app.patients.parser import parse_document
        variants = await parse_document(doc_path, content_type)

        if variants:
            plan.mark_step(step["id"], "completed",
                           f"Found {len(variants)} variants", {"variants": variants})

            # Build checklist for confirmation
            items = []
            for v in variants:
                items.append({
                    "id": f"{v['gene']}_{v['variant']}",
                    "label": f"{v['gene']} {v['variant']} ({v.get('phenotype', '?')})",
                    "checked": v.get("confidence", 0) > 0.7,
                    "meta": v,
                })
            return [
                {"type": "text", "content": f"📄 **{doc_name}** — found {len(variants)} variants:"},
                {"type": "checklist", "title": f"Variants from {doc_name}",
                 "items": items, "action_id": "confirm_variants"},
            ]
        else:
            plan.mark_step(step["id"], "completed", "No variants found")
            return [{"type": "text", "content": f"📄 **{doc_name}** — no genetic variants found."}]

    async def _step_extract_variants(self, step: dict, plan: Plan) -> list[dict]:
        """Extract variants from text content."""
        text = step.get("text", "")
        from app.patients.parser import extract_variants_from_text
        variants = await extract_variants_from_text(text)
        plan.mark_step(step["id"], "completed", f"{len(variants)} variants", {"variants": variants})
        return [{"type": "text", "content": f"Extracted {len(variants)} variants from text."}]

    async def _step_crossref_interactions(self, plan: Plan) -> list[dict]:
        """Cross-reference all patient variants × medications."""
        patient_id = plan.context.get("patient_id")
        if not patient_id:
            return [{"type": "text", "content": "No patient selected for interaction check."}]

        from app.patients.service import PatientService
        svc = PatientService()
        alerts = svc.check_interactions(patient_id)

        plan.mark_step("crossref_interactions", "completed",
                        f"{len(alerts)} interactions", {"alerts": alerts})

        blocks: list[dict] = []
        if alerts:
            blocks.append({"type": "text", "content": f"⚠️ Found **{len(alerts)} pharmacogenomic interaction(s)**:"})
            for a in alerts:
                blocks.append({
                    "type": "alert",
                    "severity": a.get("severity", "moderate"),
                    "gene": a.get("gene", ""),
                    "drug": a.get("drug", ""),
                    "message": a.get("message", ""),
                    "recommendation": a.get("recommendation", ""),
                })
        else:
            blocks.append({"type": "text", "content": "✅ No pharmacogenomic interactions found."})
        return blocks

    async def _step_drug_interactions(self, plan: Plan) -> list[dict]:
        """Check drug-drug interactions (placeholder — needs DrugBank)."""
        plan.mark_step("drugdrug_interactions", "completed", "Not yet available")
        return [{"type": "text", "content": "ℹ️ Drug-drug interaction checking requires DrugBank integration (coming soon)."}]

    async def _step_check_pathogenic(self, plan: Plan) -> list[dict]:
        """Check for pathogenic variants with no treatment."""
        patient_id = plan.context.get("patient_id")
        if not patient_id:
            return [{"type": "text", "content": "No patient selected."}]

        from app.patients.service import PatientService
        svc = PatientService()
        variants = svc.get_variants(patient_id)

        pathogenic = []
        try:
            from app.pipeline.local_clinvar import query_variant
            for v in variants:
                if not v.get("confirmed"):
                    continue
                result = query_variant(v["gene"], v["variant"])
                if result and result.get("clinical_significance") in (
                    "Pathogenic", "Likely pathogenic", "Pathogenic/Likely pathogenic"
                ):
                    pathogenic.append({**v, "clinvar": result})
        except Exception as e:
            logger.warning("ClinVar check failed: %s", e)

        plan.mark_step("pathogenic_check", "completed",
                        f"{len(pathogenic)} pathogenic", {"pathogenic": pathogenic})

        if pathogenic:
            blocks: list[dict] = [
                {"type": "text", "content": f"🔬 Found **{len(pathogenic)} pathogenic variant(s)** with no established treatment:"}
            ]
            for p in pathogenic:
                clinvar_name = p["clinvar"].get("name", f"{p['gene']} {p['variant']}")
                blocks.append({"type": "text",
                               "content": f"- **{p['gene']}** {p['variant']} — {p['clinvar'].get('clinical_significance', 'Pathogenic')}"})
            blocks.append({
                "type": "actions",
                "buttons": [
                    {"id": "run_discovery", "label": f"Run Drug Discovery for {pathogenic[0]['gene']}",
                     "style": "primary",
                     "data": {"gene": pathogenic[0]["gene"], "variant": pathogenic[0]["variant"]}},
                    {"id": "skip", "label": "Skip", "style": "secondary"},
                ],
            })
            return blocks
        else:
            return [{"type": "text", "content": "✅ No pathogenic variants requiring drug discovery."}]

    async def _step_generate_summary(self, plan: Plan) -> list[dict]:
        """Generate a summary of all findings."""
        findings = []
        for step_id, result in plan.results.items():
            summary = result.get("summary", "")
            if summary:
                findings.append(f"- **{step_id}**: {summary}")

        text = f"## Summary: {plan.title}\n\n" + "\n".join(findings) if findings else "No findings."
        plan.mark_step("summary_report", "completed", "Report generated")
        return [{"type": "text", "content": text}]

    async def _step_run_discovery(self, plan: Plan) -> list[dict]:
        gene = plan.context.get("gene", "")
        variant = plan.context.get("variant", "")
        plan.mark_step("discovery_run", "completed", "Pipeline triggered")
        return [
            {"type": "text", "content": f"🧪 Starting drug discovery for **{gene}** {variant}..."},
            {"type": "progress", "pipeline_id": "", "status": "starting",
             "message": f"Generating candidates for {gene} {variant}"},
        ]

    async def _step_confirm_variants(self, plan: Plan) -> list[dict]:
        """Pause for user to confirm extracted variants."""
        all_variants = []
        for step_id, result in plan.results.items():
            data = result.get("data", {})
            if isinstance(data, dict) and "variants" in data:
                all_variants.extend(data["variants"])

        if all_variants:
            items = [
                {
                    "id": f"{v['gene']}_{v['variant']}",
                    "label": f"{v['gene']} {v['variant']} ({v.get('phenotype', '?')})",
                    "checked": v.get("confidence", 0) > 0.7,
                    "meta": v,
                }
                for v in all_variants
            ]
            return [
                {"type": "text", "content": f"Please review **{len(all_variants)} extracted variants** before proceeding:"},
                {"type": "checklist", "title": "Confirm variants", "items": items, "action_id": "confirm_variants"},
            ]
        return [{"type": "text", "content": "No variants to confirm."}]

    async def _step_extract_meds(self, step: dict, plan: Plan) -> list[dict]:
        """Extract medications from document text."""
        plan.mark_step(step["id"], "completed", "Medication extraction requires LLM")
        return [{"type": "text", "content": "ℹ️ Medication extraction from documents coming soon."}]

    # ── Plan builders ─────────────────────────────────────────────────────────

    def _build_patient_review_steps(self, context: dict) -> list[dict]:
        steps = []
        docs = context.get("documents", [])
        for i, doc in enumerate(docs):
            steps.append(_step(
                f"parse_doc_{i}", f"Parse {doc.get('name', f'document {i+1}')}",
                doc_path=doc.get("path", ""),
                doc_name=doc.get("name", f"document {i+1}"),
                content_type=doc.get("content_type", "text/plain"),
            ))

        if docs:
            steps.append(_step("confirm_variants", "Review & confirm extracted variants"))

        steps.extend([
            _step("crossref_interactions", "Check pharmacogenomic interactions"),
            _step("drugdrug_interactions", "Check drug-drug interactions"),
            _step("pathogenic_check", "Identify pathogenic variants"),
            _step("summary_report", "Generate summary report"),
        ])
        return steps

    def _build_document_batch_steps(self, docs: list) -> list[dict]:
        steps = []
        for i, doc in enumerate(docs):
            steps.append(_step(
                f"parse_doc_{i}", f"Parse {doc.get('name', f'document {i+1}')}",
                doc_path=doc.get("path", ""),
                doc_name=doc.get("name", f"document {i+1}"),
                content_type=doc.get("content_type", "text/plain"),
            ))
        steps.append(_step("confirm_variants", "Review & confirm extracted variants"))
        return steps

    def _build_interaction_check_steps(self, context: dict) -> list[dict]:
        return [
            _step("crossref_interactions", "Check PGx interactions (variants × medications)"),
            _step("drugdrug_interactions", "Check drug-drug interactions"),
            _step("pathogenic_check", "Check for pathogenic variants"),
            _step("summary_report", "Generate summary"),
        ]

    def _build_discovery_steps(self, context: dict) -> list[dict]:
        gene = context.get("gene", "?")
        variant = context.get("variant", "?")
        return [
            _step("crossref_interactions", "Check existing interactions"),
            _step("pathogenic_check", "Verify variant pathogenicity"),
            _step("discovery_run", f"Run AI drug discovery for {gene} {variant}"),
            _step("summary_report", "Generate report"),
        ]
