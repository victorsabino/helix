"""
Export endpoints for generating publication-ready packages.
- POST /api/export/sdf  → multi-molecule SDF file with property tags
- POST /api/export/pdf  → formatted PDF report (weasyprint or HTML fallback)
"""

from __future__ import annotations

import io
import datetime
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

from app.api.pipeline import jobs

router = APIRouter()


# ---------------------------------------------------------------------------
# Request schema
# ---------------------------------------------------------------------------

class ExportRequest(BaseModel):
    job_id: str


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_job(job_id: str) -> dict:
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    return job


def _get_molecules(job: dict) -> list[dict]:
    results = job.get("results") or []
    return results


_PROPERTY_FIELDS = [
    "binding_affinity",
    "qed_score",
    "sa_score",
    "lipinski_pass",
    # ADMET
    "hia",
    "bbb_penetration",
    "cyp3a4_inhibition",
    "cyp2d6_inhibition",
    "herg_inhibition",
    "ames_toxicity",
    "ld50",
    "solubility",
    "logp",
    "tpsa",
    "molecular_weight",
    "num_hbd",
    "num_hba",
    "num_rotatable_bonds",
]


def _build_sdf(molecules: list[dict]) -> str:
    """Build a multi-molecule SDF string with property tags."""
    blocks: list[str] = []

    for mol in molecules:
        sdf_data: str | None = mol.get("sdf_data")
        if not sdf_data:
            continue

        # Normalise: strip trailing $$$$ if present so we can re-add cleanly
        base = sdf_data.strip()
        if base.endswith("$$$$"):
            base = base[: -len("$$$$")].rstrip()

        prop_lines: list[str] = []
        for field in _PROPERTY_FIELDS:
            value = mol.get(field)
            if value is None:
                # also check nested admet dict
                admet = mol.get("admet") or {}
                value = admet.get(field)
            if value is not None:
                prop_lines.append(f"> <{field.upper()}>\n{value}\n")

        # Also dump any admet sub-dict keys not already covered
        admet = mol.get("admet") or {}
        covered = {f.upper() for f in _PROPERTY_FIELDS}
        for k, v in admet.items():
            if k.upper() not in covered and v is not None:
                prop_lines.append(f"> <ADMET_{k.upper()}>\n{v}\n")

        smiles = mol.get("smiles") or mol.get("canonical_smiles") or ""
        if smiles:
            prop_lines.append(f"> <SMILES>\n{smiles}\n")

        block = base + "\n" + "\n".join(prop_lines) + "\n$$$$\n"
        blocks.append(block)

    return "".join(blocks)


# ---------------------------------------------------------------------------
# PDF / HTML helpers
# ---------------------------------------------------------------------------

_PRINT_CSS = """
@page { margin: 2cm; }
body { font-family: Arial, sans-serif; font-size: 11pt; color: #111; }
h1 { font-size: 18pt; margin-bottom: 4pt; }
h2 { font-size: 13pt; margin-top: 18pt; border-bottom: 1px solid #ccc; padding-bottom: 3pt; }
table { border-collapse: collapse; width: 100%; margin-top: 10pt; font-size: 9pt; }
th { background: #2c5282; color: #fff; padding: 5pt 6pt; text-align: left; }
td { padding: 4pt 6pt; border-bottom: 1px solid #e2e8f0; }
tr:nth-child(even) td { background: #f7fafc; }
.meta { color: #555; font-size: 10pt; margin-bottom: 12pt; }
.pass { color: #276749; font-weight: bold; }
.fail { color: #c53030; font-weight: bold; }
"""

def _fmt(val: Any, decimals: int = 3) -> str:
    if val is None:
        return "—"
    if isinstance(val, float):
        return f"{val:.{decimals}f}"
    if isinstance(val, bool):
        return "Yes" if val else "No"
    return str(val)


def _lipinski_class(val: Any) -> str:
    if val is None:
        return "—"
    passed = bool(val) if not isinstance(val, str) else val.lower() in ("true", "yes", "1", "pass")
    cls = "pass" if passed else "fail"
    label = "Pass" if passed else "Fail"
    return f'<span class="{cls}">{label}</span>'


def _build_html(job: dict, molecules: list[dict]) -> str:
    gene = job.get("gene") or "N/A"
    variant = job.get("variant") or "N/A"
    date_str = datetime.datetime.utcnow().strftime("%B %d, %Y")

    top10 = molecules[:10]

    rows = ""
    for i, mol in enumerate(top10, 1):
        admet = mol.get("admet") or {}

        def get(field: str):
            v = mol.get(field)
            if v is None:
                v = admet.get(field)
            return v

        smiles = mol.get("smiles") or mol.get("canonical_smiles") or "—"
        ba = _fmt(get("binding_affinity"))
        qed = _fmt(get("qed_score"))
        sa = _fmt(get("sa_score"))
        lip = _lipinski_class(get("lipinski_pass"))
        mw = _fmt(get("molecular_weight"), 1)
        logp = _fmt(get("logp"))
        tpsa = _fmt(get("tpsa"), 1)

        rows += f"""
        <tr>
          <td>{i}</td>
          <td style="font-family:monospace;font-size:8pt;max-width:200px;word-break:break-all">{smiles}</td>
          <td>{ba}</td>
          <td>{qed}</td>
          <td>{sa}</td>
          <td>{lip}</td>
          <td>{mw}</td>
          <td>{logp}</td>
          <td>{tpsa}</td>
        </tr>"""

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Drug Discovery Report — {gene} {variant}</title>
<style>{_PRINT_CSS}</style>
</head>
<body>
<h1>Drug Discovery Report</h1>
<p class="meta">
  <strong>Gene / Variant:</strong> {gene} / {variant} &nbsp;|&nbsp;
  <strong>Generated:</strong> {date_str} &nbsp;|&nbsp;
  <strong>Job ID:</strong> {job.get("job_id", "—")}
</p>

<h2>Top 10 Therapeutic Candidates</h2>
<table>
  <thead>
    <tr>
      <th>#</th><th>SMILES</th><th>Binding Affinity (kcal/mol)</th>
      <th>QED</th><th>SA Score</th><th>Lipinski</th>
      <th>MW (Da)</th><th>LogP</th><th>TPSA (Å²)</th>
    </tr>
  </thead>
  <tbody>{rows}</tbody>
</table>

<h2>Methodology</h2>
<p>
  Candidate molecules were generated using a generative molecular design pipeline seeded
  from the target gene (<em>{gene}</em>) and variant (<em>{variant}</em>).
  Binding affinity estimates were computed via docking simulations.
  Drug-likeness was assessed using QED (Quantitative Estimate of Drug-likeness),
  synthetic accessibility (SA score, lower = easier), and Lipinski's Rule of Five.
  ADMET properties (absorption, distribution, metabolism, excretion, toxicity) were
  predicted using in-silico models.
</p>
<p>
  Candidates are ranked by binding affinity. Only molecules with available structural
  data (SDF) were included in the SDF export. This report is generated automatically
  and is intended for preliminary research review only.
</p>
</body>
</html>"""
    return html


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post("/sdf")
def export_sdf(req: ExportRequest):
    """Return a multi-molecule SDF file with all property tags."""
    job = _get_job(req.job_id)
    molecules = _get_molecules(job)

    if not molecules:
        raise HTTPException(status_code=404, detail="No molecules found for this job.")

    sdf_content = _build_sdf(molecules)

    if not sdf_content.strip():
        raise HTTPException(
            status_code=404,
            detail="No molecules with SDF data found for this job.",
        )

    gene = (job.get("gene") or "unknown").replace(" ", "_")
    variant = (job.get("variant") or "unknown").replace(" ", "_")
    filename = f"{gene}_{variant}_{req.job_id[:8]}.sdf"

    return Response(
        content=sdf_content.encode("utf-8"),
        media_type="chemical/x-mdl-sdfile",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/pdf")
def export_pdf(req: ExportRequest):
    """Return a PDF report (weasyprint) or HTML fallback with print CSS."""
    job = _get_job(req.job_id)
    molecules = _get_molecules(job)

    html = _build_html(job, molecules)

    gene = (job.get("gene") or "unknown").replace(" ", "_")
    variant = (job.get("variant") or "unknown").replace(" ", "_")
    base_filename = f"{gene}_{variant}_{req.job_id[:8]}"

    # Try weasyprint
    try:
        from weasyprint import HTML as WeasyprintHTML  # type: ignore

        pdf_bytes = WeasyprintHTML(string=html).write_pdf()
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{base_filename}.pdf"'
            },
        )
    except ImportError:
        pass
    except Exception:
        pass

    # Fallback: return HTML with print CSS
    return Response(
        content=html.encode("utf-8"),
        media_type="text/html",
        headers={
            "Content-Disposition": f'inline; filename="{base_filename}.html"'
        },
    )
