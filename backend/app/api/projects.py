"""
Research Projects API.

POST   /api/projects/                         → create project
GET    /api/projects/                         → list projects
GET    /api/projects/:id                      → get full project
PUT    /api/projects/:id                      → update project

POST   /api/projects/:id/patients/:pid        → link patient
DELETE /api/projects/:id/patients/:pid        → unlink patient

POST   /api/projects/:id/molecules            → save molecule
GET    /api/projects/:id/molecules            → list molecules
PUT    /api/projects/:id/molecules/:mid       → update molecule

POST   /api/projects/:id/notebook             → add notebook entry
GET    /api/projects/:id/notebook             → list entries

POST   /api/projects/:id/files                → upload file
GET    /api/projects/:id/files                → list files
GET    /api/projects/:id/files/:fid/download  → download file

POST   /api/projects/:id/references           → add reference
GET    /api/projects/:id/references           → list references
DELETE /api/projects/:id/references/:rid      → delete reference

POST   /api/projects/:id/import-run           → import pipeline results
"""

from typing import Any

from fastapi import APIRouter, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.projects.service import ProjectService

router = APIRouter()


def _svc() -> ProjectService:
    return ProjectService()


def _require(obj: Any, detail: str = "Not found") -> Any:
    if obj is None:
        raise HTTPException(status_code=404, detail=detail)
    return obj


# ── Request models ─────────────────────────────────────────────────────────────

class CreateProjectRequest(BaseModel):
    name: str
    gene: str = ""
    variant: str = ""
    description: str = ""


class UpdateProjectRequest(BaseModel):
    name: str | None = None
    gene: str | None = None
    variant: str | None = None
    description: str | None = None
    status: str | None = None


class SaveMoleculeRequest(BaseModel):
    smiles: str
    name: str = ""
    source: str = "manual"
    binding_affinity: float | None = None
    qed_score: float | None = None
    sa_score: float | None = None
    mol_weight: float | None = None
    admet_profile: dict | None = None
    mechanism_hypothesis: str | None = None
    interactions: dict | list | None = None
    pipeline_run_id: str = ""


class UpdateMoleculeRequest(BaseModel):
    name: str | None = None
    status: str | None = None
    decision_reason: str | None = None
    mechanism_hypothesis: str | None = None
    binding_affinity: float | None = None
    qed_score: float | None = None


class AddEntryRequest(BaseModel):
    title: str = ""
    content: str = ""
    entry_type: str = "note"
    metadata: dict | None = None
    author: str = ""


class UpdateEntryRequest(BaseModel):
    title: str | None = None
    content: str | None = None
    entry_type: str | None = None
    metadata: dict | None = None
    author: str | None = None


class AddReferenceRequest(BaseModel):
    ref_type: str
    ref_id: str = ""
    title: str = ""
    url: str = ""
    notes: str = ""


class ImportRunRequest(BaseModel):
    job_id: str
    molecules: list[dict]
    variant_data: dict | None = None


# ── Projects ───────────────────────────────────────────────────────────────────

@router.post("/")
def create_project(body: CreateProjectRequest):
    return _svc().create_project(
        name=body.name,
        gene=body.gene,
        variant=body.variant,
        description=body.description,
    )


@router.get("/")
def list_projects(status: str | None = "active"):
    return _svc().list_projects(status=status)


@router.get("/{project_id}")
def get_project(project_id: str):
    return _require(_svc().get_project(project_id), "Project not found")


@router.put("/{project_id}")
def update_project(project_id: str, body: UpdateProjectRequest):
    return _require(
        _svc().update_project(project_id, **body.model_dump(exclude_none=True)),
        "Project not found",
    )


# ── Patient links ──────────────────────────────────────────────────────────────

@router.post("/{project_id}/patients/{patient_id}")
def link_patient(project_id: str, patient_id: str):
    return _svc().link_patient(project_id, patient_id)


@router.delete("/{project_id}/patients/{patient_id}")
def unlink_patient(project_id: str, patient_id: str):
    ok = _svc().unlink_patient(project_id, patient_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Link not found")
    return {"ok": True}


# ── Molecules ──────────────────────────────────────────────────────────────────

@router.post("/{project_id}/molecules")
def save_molecule(project_id: str, body: SaveMoleculeRequest):
    return _svc().save_molecule(
        project_id=project_id,
        smiles=body.smiles,
        name=body.name,
        **body.model_dump(exclude={"smiles", "name"}, exclude_none=True),
    )


@router.get("/{project_id}/molecules")
def list_molecules(project_id: str, status: str | None = None):
    return _svc().list_molecules(project_id, status=status)


@router.put("/{project_id}/molecules/{mol_id}")
def update_molecule(project_id: str, mol_id: str, body: UpdateMoleculeRequest):
    return _require(
        _svc().update_molecule(mol_id, **body.model_dump(exclude_none=True)),
        "Molecule not found",
    )


# ── Notebook ───────────────────────────────────────────────────────────────────

@router.post("/{project_id}/notebook")
def add_entry(project_id: str, body: AddEntryRequest):
    return _svc().add_entry(
        project_id=project_id,
        title=body.title,
        content=body.content,
        entry_type=body.entry_type,
        metadata=body.metadata,
        author=body.author,
    )


@router.get("/{project_id}/notebook")
def list_entries(project_id: str):
    return _svc().list_entries(project_id)


@router.put("/{project_id}/notebook/{entry_id}")
def update_entry(project_id: str, entry_id: str, body: UpdateEntryRequest):
    return _require(
        _svc().update_entry(entry_id, **body.model_dump(exclude_none=True)),
        "Entry not found",
    )


@router.delete("/{project_id}/notebook/{entry_id}")
def delete_entry(project_id: str, entry_id: str):
    ok = _svc().delete_entry(entry_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Entry not found")
    return {"ok": True}


# ── Files ──────────────────────────────────────────────────────────────────────

@router.post("/{project_id}/files")
async def upload_file(
    project_id: str,
    file: UploadFile,
    description: str = "",
    entry_id: str | None = None,
):
    content = await file.read()
    return _svc().upload_file(
        project_id=project_id,
        filename=file.filename or "upload",
        content=content,
        content_type=file.content_type or "application/octet-stream",
        description=description,
        entry_id=entry_id,
    )


@router.get("/{project_id}/files")
def list_files(project_id: str):
    return _svc().list_files(project_id)


@router.get("/{project_id}/files/{file_id}/download")
def download_file(project_id: str, file_id: str):
    from app.projects.db import get_row
    row = get_row("project_files", file_id)
    if not row or row["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="File not found")
    path = _svc().get_file_path(file_id)
    if not path:
        raise HTTPException(status_code=404, detail="File data missing")
    return FileResponse(path, filename=row["original_name"],
                        media_type=row.get("content_type") or "application/octet-stream")


# ── References ─────────────────────────────────────────────────────────────────

@router.post("/{project_id}/references")
def add_reference(project_id: str, body: AddReferenceRequest):
    return _svc().add_reference(
        project_id=project_id,
        ref_type=body.ref_type,
        ref_id=body.ref_id,
        title=body.title,
        url=body.url,
        notes=body.notes,
    )


@router.get("/{project_id}/references")
def list_references(project_id: str):
    return _svc().list_references(project_id)


@router.delete("/{project_id}/references/{ref_id}")
def delete_reference(project_id: str, ref_id: str):
    ok = _svc().delete_reference(ref_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Reference not found")
    return {"ok": True}


# ── Pipeline import ────────────────────────────────────────────────────────────

@router.post("/{project_id}/import-run")
def import_run(project_id: str, body: ImportRunRequest):
    _require(_svc().get_project(project_id), "Project not found")
    return _svc().import_pipeline_results(
        project_id=project_id,
        job_id=body.job_id,
        molecules=body.molecules,
        variant_data=body.variant_data,
    )
