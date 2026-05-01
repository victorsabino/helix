"""
Patient service — business logic layer.
All persistence goes through app.patients.db.
"""

import os
import uuid
from pathlib import Path

from app.patients.db import (
    delete_row, get_row, insert_row, list_rows, update_row,
)

UPLOADS_DIR = Path(__file__).parent.parent.parent / "data" / "uploads"


class PatientService:

    # ── Patients ───────────────────────────────────────────────────────────────

    def create_patient(self, name: str, dob: str | None = None,
                       mrn: str | None = None, notes: str = "") -> dict:
        if not name or not name.strip():
            raise ValueError("Patient name is required")
        return insert_row("patients", {
            "name": name.strip(), "dob": dob, "mrn": mrn, "notes": notes,
        })

    def get_patient(self, patient_id: str) -> dict | None:
        patient = get_row("patients", patient_id)
        if not patient:
            return None
        patient["variants"] = self.get_variants(patient_id)
        patient["medications"] = self.list_medications(patient_id)
        patient["alerts"] = self.get_alerts(patient_id, unresolved_only=False)
        patient["documents"] = self.get_documents(patient_id)
        patient["conditions"] = self.get_conditions(patient_id)
        return patient

    # ── Conditions (diseases / syndromes) ──────────────────────────────────────

    def add_condition(
        self,
        patient_id: str,
        name: str,
        normalized_name: str | None = None,
        disease_db_id: int | None = None,
        source: str = "manual",
        confirmed: bool = False,
        notes: str = "",
    ) -> dict:
        # Avoid duplicates: same patient + same normalized name
        norm = (normalized_name or name).lower().strip()
        existing = list_rows(
            "patient_conditions",
            "patient_id = ? AND normalized_name = ?",
            [patient_id, norm],
        )
        if existing:
            return existing[0]
        return insert_row("patient_conditions", {
            "patient_id": patient_id,
            "name": name,
            "normalized_name": norm,
            "disease_db_id": disease_db_id,
            "source": source,
            "confirmed": 1 if confirmed else 0,
            "notes": notes,
        })

    def get_conditions(self, patient_id: str) -> list[dict]:
        return list_rows("patient_conditions", "patient_id = ?", [patient_id])

    def confirm_condition(self, condition_id: str) -> dict | None:
        return update_row("patient_conditions", condition_id, {"confirmed": 1})

    def delete_condition(self, condition_id: str) -> bool:
        return delete_row("patient_conditions", condition_id)

    def list_patients(self, search: str | None = None) -> list[dict]:
        if search:
            term = f"%{search}%"
            patients = list_rows("patients", "name LIKE ? OR mrn LIKE ?", [term, term])
        else:
            patients = list_rows("patients")

        # Enrich with summary counts
        for p in patients:
            pid = p["id"]
            p["variant_count"] = len(list_rows("patient_variants", "patient_id = ?", [pid]))
            p["medication_count"] = len(list_rows("patient_medications", "patient_id = ? AND status = 'active'", [pid]))
            p["alert_count"] = len(list_rows("patient_alerts", "patient_id = ? AND resolved = 0", [pid]))
        return patients

    def update_patient(self, patient_id: str, **kwargs) -> dict | None:
        allowed = {"name", "dob", "mrn", "notes"}
        data = {k: v for k, v in kwargs.items() if k in allowed and v is not None}
        return update_row("patients", patient_id, data)

    def delete_patient(self, patient_id: str) -> bool:
        return delete_row("patients", patient_id)

    # ── Variants ───────────────────────────────────────────────────────────────

    def add_variant(
        self,
        patient_id: str,
        gene: str,
        variant: str,
        phenotype: str | None = None,
        source: str = "manual",
        document_id: str | None = None,
        confirmed: bool = True,
        clinical_significance: str | None = None,
        notes: str = "",
    ) -> dict:
        return insert_row("patient_variants", {
            "patient_id": patient_id,
            "gene": gene.upper(),
            "variant": variant,
            "phenotype": phenotype,
            "source": source,
            "document_id": document_id,
            "confirmed": 1 if confirmed else 0,
            "clinical_significance": clinical_significance,
            "notes": notes,
        })

    def confirm_variant(self, variant_id: str) -> dict | None:
        return update_row("patient_variants", variant_id, {"confirmed": 1})

    def get_variants(self, patient_id: str) -> list[dict]:
        return list_rows("patient_variants", "patient_id = ?", [patient_id])

    # ── Medications ────────────────────────────────────────────────────────────

    def add_medication(
        self,
        patient_id: str,
        drug_name: str,
        dose: str | None = None,
        frequency: str | None = None,
        status: str = "active",
        notes: str = "",
    ) -> dict:
        return insert_row("patient_medications", {
            "patient_id": patient_id,
            "drug_name": drug_name.lower(),
            "dose": dose,
            "frequency": frequency,
            "status": status,
            "notes": notes,
        })

    def list_medications(self, patient_id: str) -> list[dict]:
        return list_rows("patient_medications", "patient_id = ?", [patient_id])

    def update_medication(self, med_id: str, **kwargs) -> dict | None:
        allowed = {"drug_name", "dose", "frequency", "status", "notes"}
        data = {k: v for k, v in kwargs.items() if k in allowed and v is not None}
        return update_row("patient_medications", med_id, data)

    # ── Documents ──────────────────────────────────────────────────────────────

    def upload_document(
        self,
        patient_id: str,
        filename: str,
        content: bytes,
        content_type: str,
        doc_type: str = "genetic_test",
    ) -> dict:
        dest_dir = UPLOADS_DIR / patient_id
        dest_dir.mkdir(parents=True, exist_ok=True)

        safe_name = f"{uuid.uuid4().hex}_{filename}"
        dest = dest_dir / safe_name
        dest.write_bytes(content)

        return insert_row("patient_documents", {
            "patient_id": patient_id,
            "filename": safe_name,
            "original_name": filename,
            "content_type": content_type,
            "file_size": len(content),
            "doc_type": doc_type,
            "extraction_status": "pending",
        })

    def get_documents(self, patient_id: str) -> list[dict]:
        return list_rows("patient_documents", "patient_id = ?", [patient_id])

    def get_document_path(self, doc_id: str) -> str | None:
        doc = get_row("patient_documents", doc_id)
        if not doc:
            return None
        path = UPLOADS_DIR / doc["patient_id"] / doc["filename"]
        return str(path) if path.exists() else None

    def get_document_meta(self, doc_id: str) -> dict | None:
        return get_row("patient_documents", doc_id)

    def update_document(self, doc_id: str, **kwargs) -> dict | None:
        allowed = {"extracted_text", "extraction_status", "notes"}
        data = {k: v for k, v in kwargs.items() if k in allowed and v is not None}
        return update_row("patient_documents", doc_id, data)

    # ── Interactions ───────────────────────────────────────────────────────────

    def check_interactions(self, patient_id: str) -> list[dict]:
        """Check all confirmed variants × active medications via CPIC rule engine.

        Creates (or updates) alerts in patient_alerts. Returns the new alerts.
        """
        from app.chat.rule_engine import PGxRuleEngine

        variants = [v for v in self.get_variants(patient_id) if v.get("confirmed")]
        meds = [m for m in self.list_medications(patient_id) if m.get("status") == "active"]

        if not variants or not meds:
            return []

        engine = PGxRuleEngine()
        new_alerts: list[dict] = []

        for var in variants:
            gene = var["gene"]
            phenotype = var.get("phenotype", "")

            for med in meds:
                drug = med["drug_name"]

                # Try gene+drug lookup
                rec = engine.lookup(gene, drug, phenotype or None)
                if not rec:
                    continue

                recommendation = rec.get("recommendation", "")
                classification = (rec.get("drug_class") or rec.get("classification") or "").lower()

                # Determine severity
                cpic_level = rec.get("cpic_level") or rec.get("level") or ""
                severity = _cpic_level_to_severity(cpic_level, recommendation)

                # Skip if normal / no action needed
                if severity == "none":
                    continue

                message = (
                    f"{gene} {phenotype or var.get('variant','')} + {drug}: "
                    f"{recommendation or 'Pharmacogenomic interaction detected.'}"
                )

                alert = insert_row("patient_alerts", {
                    "patient_id": patient_id,
                    "alert_type": "pgx_interaction",
                    "severity": severity,
                    "gene": gene,
                    "drug": drug,
                    "message": message,
                    "recommendation": recommendation,
                    "cpic_level": cpic_level,
                    "resolved": 0,
                })
                new_alerts.append(alert)

        engine.close()
        return new_alerts

    def get_alerts(self, patient_id: str, unresolved_only: bool = True) -> list[dict]:
        if unresolved_only:
            return list_rows("patient_alerts", "patient_id = ? AND resolved = 0", [patient_id])
        return list_rows("patient_alerts", "patient_id = ?", [patient_id])

    def resolve_alert(self, alert_id: str) -> dict | None:
        return update_row("patient_alerts", alert_id, {"resolved": 1})


# ── Helpers ────────────────────────────────────────────────────────────────────

def _cpic_level_to_severity(cpic_level: str, recommendation: str) -> str:
    """Map CPIC guideline level and recommendation text to a UI severity."""
    lvl = (cpic_level or "").upper()
    rec_lower = (recommendation or "").lower()

    # Strong avoid / contraindicated
    avoid_keywords = ["avoid", "contraindicated", "do not use", "do not administer"]
    if any(k in rec_lower for k in avoid_keywords):
        return "high"

    # CPIC level A = strong evidence
    if lvl in ("A", "A/B"):
        if any(k in rec_lower for k in ["use alternative", "increase dose", "decrease dose"]):
            return "moderate"
        return "low"

    if lvl in ("B", "B/C"):
        return "moderate"

    if lvl in ("C", "D"):
        return "low"

    # Fallback: any recommendation with action words
    action_keywords = ["alternative", "adjust", "monitor", "caution", "reduce", "increase"]
    if any(k in rec_lower for k in action_keywords):
        return "moderate"

    return "none"
