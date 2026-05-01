"""
Project service — business logic for Research Projects.
"""

import json
from pathlib import Path

from app.projects.db import (
    FILES_DIR, delete_row, execute_raw, execute_write,
    get_row, insert_row, list_rows, update_row,
)

_ALLOWED_PROJECT = {"name", "gene", "variant", "description", "status"}
_ALLOWED_MOLECULE = {
    "name", "smiles", "source", "binding_affinity", "qed_score", "sa_score",
    "mol_weight", "admet_profile", "mechanism_hypothesis", "interactions",
    "status", "decision_reason", "pipeline_run_id",
}
_ALLOWED_ENTRY = {"title", "content", "entry_type", "metadata", "author"}


class ProjectService:

    # ── Projects ───────────────────────────────────────────────────────────────

    def create_project(self, name: str, gene: str = "", variant: str = "",
                       description: str = "") -> dict:
        return insert_row("projects", {
            "name": name,
            "gene": gene,
            "variant": variant,
            "description": description,
        })

    def get_project(self, project_id: str) -> dict | None:
        project = get_row("projects", project_id)
        if not project:
            return None
        project["molecules"] = self.list_molecules(project_id)
        project["notebook"] = self.list_entries(project_id)
        project["patients"] = self.get_project_patients(project_id)
        project["files"] = self.list_files(project_id)
        project["references"] = self.list_references(project_id)
        return project

    def list_projects(self, status: str | None = "active") -> list[dict]:
        if status:
            projects = list_rows("projects", "status = ?", [status], order="created_at DESC")
        else:
            projects = list_rows("projects", order="created_at DESC")
        for p in projects:
            pid = p["id"]
            p["molecule_count"] = len(list_rows("project_molecules", "project_id = ?", [pid]))
            p["patient_count"] = len(list_rows("project_patients", "project_id = ?", [pid]))
            p["entry_count"] = len(list_rows("notebook_entries", "project_id = ?", [pid]))
        return projects

    def update_project(self, project_id: str, **kwargs) -> dict | None:
        data = {k: v for k, v in kwargs.items() if k in _ALLOWED_PROJECT and v is not None}
        data["updated_at"] = "datetime('now')"
        # Use raw update to handle datetime
        if not data:
            return get_row("projects", project_id)
        set_parts = []
        values = []
        for k, v in data.items():
            if k == "updated_at":
                set_parts.append(f"{k} = datetime('now')")
            else:
                set_parts.append(f"{k} = ?")
                values.append(v)
        values.append(project_id)
        execute_write(
            f"UPDATE projects SET {', '.join(set_parts)} WHERE id = ?",
            values,
        )
        return get_row("projects", project_id)

    # ── Patient links ──────────────────────────────────────────────────────────

    def link_patient(self, project_id: str, patient_id: str) -> dict:
        # Upsert — ignore if already exists
        execute_write(
            "INSERT OR IGNORE INTO project_patients (project_id, patient_id) VALUES (?, ?)",
            [project_id, patient_id],
        )
        rows = list_rows("project_patients", "project_id = ? AND patient_id = ?",
                         [project_id, patient_id])
        return rows[0] if rows else {"project_id": project_id, "patient_id": patient_id}

    def unlink_patient(self, project_id: str, patient_id: str) -> bool:
        n = execute_write(
            "DELETE FROM project_patients WHERE project_id = ? AND patient_id = ?",
            [project_id, patient_id],
        )
        return n > 0

    def get_project_patients(self, project_id: str) -> list[dict]:
        rows = list_rows("project_patients", "project_id = ?", [project_id],
                         order="added_at ASC")
        # Enrich with patient names if available
        enriched = []
        for row in rows:
            try:
                from app.patients.db import get_row as patient_get
                patient = patient_get("patients", row["patient_id"])
                if patient:
                    row = {**row, "name": patient["name"], "mrn": patient.get("mrn")}
            except Exception:
                pass
            enriched.append(row)
        return enriched

    def get_patient_projects(self, patient_id: str) -> list[dict]:
        rows = execute_raw(
            """SELECT p.* FROM projects p
               JOIN project_patients pp ON pp.project_id = p.id
               WHERE pp.patient_id = ?
               ORDER BY pp.added_at DESC""",
            [patient_id],
        )
        return rows

    # ── Molecules ──────────────────────────────────────────────────────────────

    def save_molecule(self, project_id: str, smiles: str, name: str = "", **kwargs) -> dict:
        data = {k: v for k, v in kwargs.items() if k in _ALLOWED_MOLECULE}
        if isinstance(data.get("admet_profile"), dict):
            data["admet_profile"] = json.dumps(data["admet_profile"])
        if isinstance(data.get("interactions"), (dict, list)):
            data["interactions"] = json.dumps(data["interactions"])
        return insert_row("project_molecules", {
            "project_id": project_id,
            "smiles": smiles,
            "name": name,
            **data,
        })

    def list_molecules(self, project_id: str, status: str | None = None) -> list[dict]:
        if status:
            rows = list_rows("project_molecules",
                             "project_id = ? AND status = ?", [project_id, status],
                             order="created_at DESC")
        else:
            rows = list_rows("project_molecules", "project_id = ?", [project_id],
                             order="binding_affinity ASC")
        return [self._parse_molecule(r) for r in rows]

    def get_molecule(self, mol_id: str) -> dict | None:
        row = get_row("project_molecules", mol_id)
        return self._parse_molecule(row) if row else None

    def update_molecule(self, mol_id: str, **kwargs) -> dict | None:
        data = {k: v for k, v in kwargs.items() if k in _ALLOWED_MOLECULE and v is not None}
        if isinstance(data.get("admet_profile"), dict):
            data["admet_profile"] = json.dumps(data["admet_profile"])
        if isinstance(data.get("interactions"), (dict, list)):
            data["interactions"] = json.dumps(data["interactions"])
        data["updated_at"] = None  # sentinel — handled below
        set_parts = []
        values = []
        for k, v in data.items():
            if k == "updated_at":
                set_parts.append("updated_at = datetime('now')")
            else:
                set_parts.append(f"{k} = ?")
                values.append(v)
        values.append(mol_id)
        execute_write(
            f"UPDATE project_molecules SET {', '.join(set_parts)} WHERE id = ?",
            values,
        )
        return self.get_molecule(mol_id)

    def _parse_molecule(self, row: dict) -> dict:
        for field in ("admet_profile", "interactions"):
            val = row.get(field)
            if isinstance(val, str):
                try:
                    row[field] = json.loads(val)
                except Exception:
                    pass
        return row

    # ── Notebook ───────────────────────────────────────────────────────────────

    def add_entry(self, project_id: str, title: str, content: str,
                  entry_type: str = "note", metadata: dict | None = None,
                  author: str = "") -> dict:
        return insert_row("notebook_entries", {
            "project_id": project_id,
            "title": title,
            "content": content,
            "entry_type": entry_type,
            "metadata": json.dumps(metadata) if metadata else None,
            "author": author,
        })

    def list_entries(self, project_id: str) -> list[dict]:
        rows = list_rows("notebook_entries", "project_id = ?", [project_id],
                         order="created_at DESC")
        return [self._parse_entry(r) for r in rows]

    def update_entry(self, entry_id: str, **kwargs) -> dict | None:
        data = {k: v for k, v in kwargs.items() if k in _ALLOWED_ENTRY and v is not None}
        if isinstance(data.get("metadata"), dict):
            data["metadata"] = json.dumps(data["metadata"])
        return self._parse_entry(update_row("notebook_entries", entry_id, data))

    def delete_entry(self, entry_id: str) -> bool:
        return delete_row("notebook_entries", entry_id)

    def _parse_entry(self, row: dict | None) -> dict | None:
        if not row:
            return None
        val = row.get("metadata")
        if isinstance(val, str):
            try:
                row["metadata"] = json.loads(val)
            except Exception:
                pass
        return row

    # ── Files ──────────────────────────────────────────────────────────────────

    def upload_file(self, project_id: str, filename: str, content: bytes,
                    content_type: str, description: str = "",
                    entry_id: str | None = None) -> dict:
        import uuid
        file_id = str(uuid.uuid4())
        stored_name = f"{file_id}_{filename}"
        dest = FILES_DIR / stored_name
        dest.write_bytes(content)
        return insert_row("project_files", {
            "id": file_id,
            "project_id": project_id,
            "notebook_entry_id": entry_id,
            "filename": stored_name,
            "original_name": filename,
            "content_type": content_type,
            "file_size": len(content),
            "description": description,
        })

    def list_files(self, project_id: str) -> list[dict]:
        return list_rows("project_files", "project_id = ?", [project_id],
                         order="uploaded_at DESC")

    def get_file_path(self, file_id: str) -> str | None:
        row = get_row("project_files", file_id)
        if not row:
            return None
        path = FILES_DIR / row["filename"]
        return str(path) if path.exists() else None

    # ── References ─────────────────────────────────────────────────────────────

    def add_reference(self, project_id: str, ref_type: str, ref_id: str = "",
                      title: str = "", url: str = "", notes: str = "") -> dict:
        return insert_row("project_references", {
            "project_id": project_id,
            "ref_type": ref_type,
            "ref_id": ref_id,
            "title": title,
            "url": url,
            "notes": notes,
        })

    def list_references(self, project_id: str) -> list[dict]:
        return list_rows("project_references", "project_id = ?", [project_id],
                         order="added_at DESC")

    def delete_reference(self, ref_id: str) -> bool:
        return delete_row("project_references", ref_id)

    # ── Pipeline import ────────────────────────────────────────────────────────

    def import_pipeline_results(self, project_id: str, job_id: str,
                                molecules: list[dict],
                                variant_data: dict | None = None) -> dict:
        """Import molecules from a completed pipeline run.
        Saves top molecules and creates a notebook entry documenting the run."""
        saved = []
        for mol in molecules:
            admet = mol.get("admet_profile")
            interactions = mol.get("interactions")
            saved_mol = self.save_molecule(
                project_id=project_id,
                smiles=mol.get("smiles", ""),
                name=mol.get("name", mol.get("smiles", "")[:20]),
                source="discovery",
                binding_affinity=mol.get("binding_affinity"),
                qed_score=mol.get("qed_score"),
                sa_score=mol.get("sa_score"),
                mol_weight=mol.get("mol_weight"),
                admet_profile=admet if isinstance(admet, dict) else None,
                mechanism_hypothesis=mol.get("mechanism_hypothesis"),
                interactions=interactions if isinstance(interactions, (dict, list)) else None,
                pipeline_run_id=job_id,
            )
            saved.append(saved_mol)

        # Create notebook entry
        top = molecules[0] if molecules else {}
        summary_lines = [
            f"Pipeline run `{job_id}` completed.",
            f"- **{len(molecules)}** candidates ranked",
        ]
        if top:
            summary_lines.append(
                f"- Top candidate: `{top.get('smiles', '')[:40]}` "
                f"(affinity={top.get('binding_affinity')}, QED={top.get('qed_score')})"
            )
        if variant_data:
            summary_lines.append(f"- Variant data: {json.dumps(variant_data)[:200]}")

        entry = self.add_entry(
            project_id=project_id,
            title=f"Pipeline Run: {job_id[:8]}",
            content="\n".join(summary_lines),
            entry_type="result",
            metadata={"job_id": job_id, "molecule_count": len(molecules)},
        )

        # Touch project updated_at
        self.update_project(project_id)

        return {"saved_molecules": len(saved), "notebook_entry": entry["id"]}
