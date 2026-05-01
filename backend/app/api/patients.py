"""
Patient management API.

Endpoints:
  /patients                             — CRUD
  /patients/{id}/variants               — genetic variants
  /patients/{id}/medications            — current medications
  /patients/{id}/documents              — uploaded files
  /patients/{id}/check                  — PGx interaction check
  /patients/{id}/alerts                 — clinical alerts
"""

from fastapi import APIRouter, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.patients.service import PatientService

router = APIRouter()


def _svc() -> PatientService:
    return PatientService()


# ── Request schemas ────────────────────────────────────────────────────────────


class CreatePatientRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    dob: str | None = None
    mrn: str | None = None
    notes: str = ""


class UpdatePatientRequest(BaseModel):
    name: str | None = None
    dob: str | None = None
    mrn: str | None = None
    notes: str | None = None


class AddVariantRequest(BaseModel):
    gene: str
    variant: str
    phenotype: str | None = None
    clinical_significance: str | None = None
    notes: str = ""


class AddMedicationRequest(BaseModel):
    drug_name: str
    dose: str | None = None
    frequency: str | None = None
    status: str = "active"
    notes: str = ""


class AddConditionRequest(BaseModel):
    name: str
    notes: str = ""


class UpdateMedicationRequest(BaseModel):
    drug_name: str | None = None
    dose: str | None = None
    frequency: str | None = None
    status: str | None = None
    notes: str | None = None


# ── Patients ───────────────────────────────────────────────────────────────────


@router.post("/", summary="Create patient")
async def create_patient(body: CreatePatientRequest) -> dict:
    try:
        return _svc().create_patient(body.name, dob=body.dob, mrn=body.mrn, notes=body.notes)
    except ValueError as e:
        from fastapi import HTTPException
        raise HTTPException(status_code=422, detail=str(e))


@router.get("/", summary="List patients")
async def list_patients(search: str | None = None) -> list[dict]:
    return _svc().list_patients(search=search)


@router.get("/{patient_id}", summary="Get full patient profile")
async def get_patient(patient_id: str) -> dict:
    patient = _svc().get_patient(patient_id)
    if not patient:
        raise HTTPException(404, "Patient not found")
    return patient


@router.put("/{patient_id}", summary="Update patient")
async def update_patient(patient_id: str, body: UpdatePatientRequest) -> dict:
    updated = _svc().update_patient(patient_id, **body.model_dump(exclude_none=True))
    if not updated:
        raise HTTPException(404, "Patient not found")
    return updated


@router.delete("/{patient_id}", summary="Delete patient")
async def delete_patient(patient_id: str) -> dict:
    if not _svc().delete_patient(patient_id):
        raise HTTPException(404, "Patient not found")
    return {"deleted": True}


# ── Variants ───────────────────────────────────────────────────────────────────


@router.post("/{patient_id}/variants", summary="Add variant")
async def add_variant(patient_id: str, body: AddVariantRequest) -> dict:
    _require_patient(patient_id)
    return _svc().add_variant(
        patient_id, body.gene, body.variant,
        phenotype=body.phenotype,
        clinical_significance=body.clinical_significance,
        notes=body.notes,
    )


@router.get("/{patient_id}/variants", summary="List variants")
async def list_variants(patient_id: str) -> list[dict]:
    _require_patient(patient_id)
    return _svc().get_variants(patient_id)


@router.put("/{patient_id}/variants/{variant_id}/confirm", summary="Confirm proposed variant")
async def confirm_variant(patient_id: str, variant_id: str) -> dict:
    result = _svc().confirm_variant(variant_id)
    if not result:
        raise HTTPException(404, "Variant not found")
    return result


# ── Medications ────────────────────────────────────────────────────────────────


@router.post("/{patient_id}/medications", summary="Add medication")
async def add_medication(patient_id: str, body: AddMedicationRequest) -> dict:
    _require_patient(patient_id)
    return _svc().add_medication(
        patient_id, body.drug_name, dose=body.dose,
        frequency=body.frequency, status=body.status, notes=body.notes,
    )


@router.get("/{patient_id}/medications", summary="List medications")
async def list_medications(patient_id: str) -> list[dict]:
    _require_patient(patient_id)
    return _svc().list_medications(patient_id)


@router.put("/{patient_id}/medications/{med_id}", summary="Update medication")
async def update_medication(patient_id: str, med_id: str, body: UpdateMedicationRequest) -> dict:
    result = _svc().update_medication(med_id, **body.model_dump(exclude_none=True))
    if not result:
        raise HTTPException(404, "Medication not found")
    return result


# ── Conditions (diseases / syndromes) ─────────────────────────────────────────


@router.post("/{patient_id}/conditions", summary="Add condition (disease/syndrome)")
async def add_condition(patient_id: str, body: AddConditionRequest) -> dict:
    _require_patient(patient_id)
    return _svc().add_condition(
        patient_id=patient_id,
        name=body.name,
        notes=body.notes,
        confirmed=True,  # manually added = already confirmed
        source="manual",
    )


@router.get("/{patient_id}/conditions", summary="List patient conditions")
async def list_conditions(patient_id: str) -> list[dict]:
    _require_patient(patient_id)
    return _svc().get_conditions(patient_id)


@router.put("/{patient_id}/conditions/{condition_id}/confirm", summary="Confirm a chat-detected condition")
async def confirm_condition(patient_id: str, condition_id: str) -> dict:
    result = _svc().confirm_condition(condition_id)
    if not result:
        raise HTTPException(404, "Condition not found")
    return result


@router.delete("/{patient_id}/conditions/{condition_id}", summary="Delete a condition")
async def delete_condition(patient_id: str, condition_id: str) -> dict:
    if not _svc().delete_condition(condition_id):
        raise HTTPException(404, "Condition not found")
    return {"deleted": True}


# ── Documents ──────────────────────────────────────────────────────────────────


@router.post("/{patient_id}/documents", summary="Upload document")
async def upload_document(
    patient_id: str,
    file: UploadFile,
    doc_type: str = Form("genetic_test"),
) -> dict:
    _require_patient(patient_id)
    content = await file.read()
    return _svc().upload_document(
        patient_id, file.filename, content,
        file.content_type or "application/octet-stream",
        doc_type,
    )


@router.get("/{patient_id}/documents", summary="List documents")
async def list_documents(patient_id: str) -> list[dict]:
    _require_patient(patient_id)
    return _svc().get_documents(patient_id)


@router.get("/{patient_id}/documents/{doc_id}/download", summary="Download document")
async def download_document(patient_id: str, doc_id: str) -> FileResponse:
    svc = _svc()
    doc = svc.get_document_meta(doc_id)
    if not doc:
        raise HTTPException(404, "Document not found")
    path = svc.get_document_path(doc_id)
    if not path:
        raise HTTPException(404, "File not found on disk")
    return FileResponse(path, filename=doc["original_name"], media_type=doc.get("content_type"))


@router.post("/{patient_id}/documents/{doc_id}/parse", summary="LLM parse document → proposed variants")
async def parse_document_endpoint(patient_id: str, doc_id: str) -> dict:
    """Trigger LLM extraction on an uploaded document.

    Returns proposed variants for doctor review. Each proposed variant
    is saved as unconfirmed (confirmed=False) and must be explicitly
    confirmed via PUT /variants/{vid}/confirm.
    """
    svc = _svc()
    doc_path = svc.get_document_path(doc_id)
    if not doc_path:
        raise HTTPException(404, "Document not found")

    doc = svc.get_document_meta(doc_id)
    content_type = doc.get("content_type", "") if doc else ""

    # Mark extraction in progress
    svc.update_document(doc_id, extraction_status="processing")

    try:
        from app.patients.parser import parse_document
        proposed = await parse_document(doc_path, content_type)
    except Exception as exc:
        svc.update_document(doc_id, extraction_status="failed")
        raise HTTPException(500, f"Parsing failed: {exc}") from exc

    # Save as unconfirmed variants
    saved = []
    for v in proposed:
        variant = svc.add_variant(
            patient_id,
            v["gene"],
            v["variant"],
            phenotype=v.get("phenotype") or None,
            source="llm_extraction",
            document_id=doc_id,
            confirmed=False,
        )
        saved.append(variant)

    svc.update_document(doc_id, extraction_status="done")

    return {
        "proposed_variants": proposed,
        "saved_variants": saved,
        "count": len(proposed),
    }


# ── Interactions & Alerts ──────────────────────────────────────────────────────


@router.post("/{patient_id}/check", summary="Run PGx interaction check")
async def check_interactions(patient_id: str) -> dict:
    _require_patient(patient_id)
    alerts = _svc().check_interactions(patient_id)
    return {"alerts": alerts, "count": len(alerts)}


@router.get("/{patient_id}/alerts", summary="Get alerts")
async def get_alerts(patient_id: str, unresolved_only: bool = True) -> list[dict]:
    _require_patient(patient_id)
    return _svc().get_alerts(patient_id, unresolved_only=unresolved_only)


@router.put("/{patient_id}/alerts/{alert_id}/resolve", summary="Resolve alert")
async def resolve_alert(patient_id: str, alert_id: str) -> dict:
    result = _svc().resolve_alert(alert_id)
    if not result:
        raise HTTPException(404, "Alert not found")
    return result


# ── Internal helpers ───────────────────────────────────────────────────────────


def _require_patient(patient_id: str) -> None:
    from app.patients.db import get_row
    if not get_row("patients", patient_id):
        raise HTTPException(404, "Patient not found")
