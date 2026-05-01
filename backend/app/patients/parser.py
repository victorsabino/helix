"""
LLM-powered document parser.

Uses Ollama (gemma3:12b, local) to extract genetic variants from uploaded documents.
"""

import json
import logging
import re

import httpx

logger = logging.getLogger(__name__)

OLLAMA_URL = "http://localhost:11434"
MODEL = "gemma3:12b"

EXTRACT_PROMPT = """Extract ALL genetic variants from this genetic test report.
For each variant found, provide:
- gene: the gene symbol (e.g., CYP2D6, BRCA1, COL5A1)
- variant: the genotype or variant (e.g., *4/*4, p.Gly874Glu, rs1234567)
- phenotype: the metabolizer status or clinical interpretation if mentioned
- confidence: your confidence 0.0-1.0

Return ONLY a JSON array. No explanation. Example:
[{{"gene": "CYP2D6", "variant": "*4/*4", "phenotype": "Poor Metabolizer", "confidence": 0.95}}]

If no variants found, return: []

Report text:
{text}"""


async def extract_variants_from_text(text: str) -> list[dict]:
    """Use Ollama to extract genetic variants from text.

    Returns list of proposed variants (NOT confirmed):
    [{"gene": "CYP2D6", "variant": "*4/*4", "phenotype": "Poor Metabolizer", "confidence": 0.95}]
    """
    prompt = EXTRACT_PROMPT.format(text=text[:3000])

    try:
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                f"{OLLAMA_URL}/api/generate",
                json={
                    "model": MODEL,
                    "prompt": prompt,
                    "system": (
                        "You are a genetic test report parser. "
                        "Extract variants as JSON. Be precise."
                    ),
                    "stream": False,
                    "options": {"temperature": 0.1, "num_predict": 500},
                },
            )
            resp.raise_for_status()
            data = resp.json()
    except httpx.ConnectError:
        logger.warning("Ollama not reachable at %s — falling back to regex parser", OLLAMA_URL)
        return _regex_fallback(text)
    except Exception as exc:
        logger.error("Ollama request failed: %s", exc)
        return _regex_fallback(text)

    raw_response = data.get("response", "")
    return _parse_llm_json(raw_response)


def _parse_llm_json(raw: str) -> list[dict]:
    """Extract the JSON array from the LLM response (handles markdown fences etc)."""
    # Strip markdown fences
    raw = re.sub(r"```[a-z]*\n?", "", raw).strip()

    # Find first '[' and last ']'
    start = raw.find("[")
    end = raw.rfind("]")
    if start == -1 or end == -1:
        logger.warning("No JSON array found in LLM response: %.200s", raw)
        return []

    try:
        parsed = json.loads(raw[start : end + 1])
    except json.JSONDecodeError as exc:
        logger.warning("JSON parse error: %s — raw: %.200s", exc, raw)
        return []

    results = []
    for item in parsed:
        if not isinstance(item, dict):
            continue
        gene = item.get("gene", "").strip().upper()
        variant = item.get("variant", "").strip()
        if not gene or not variant:
            continue
        results.append({
            "gene": gene,
            "variant": variant,
            "phenotype": item.get("phenotype", ""),
            "confidence": float(item.get("confidence", 0.8)),
        })
    return results


def _regex_fallback(text: str) -> list[dict]:
    """Simple regex-based variant extraction when Ollama is unavailable."""
    results: list[dict] = []
    seen: set[tuple] = set()

    # CYP diplotypes: CYP2D6 *4/*4, CYP2C19 *2/*17
    cyp_pattern = re.compile(
        r"\b(CYP\w+|DPYD|TPMT|UGT1A\d+|SLCO\w+|VKORC1|NUDT15|HLA-\w+)\b"
        r"[:\s]+(\*\d+[a-zA-Z]?/\*\d+[a-zA-Z]?(?:x\d+)?)",
        re.IGNORECASE,
    )
    for m in cyp_pattern.finditer(text):
        gene = m.group(1).upper()
        variant = m.group(2)
        key = (gene, variant)
        if key not in seen:
            seen.add(key)
            results.append({"gene": gene, "variant": variant, "phenotype": "", "confidence": 0.7})

    # rs-IDs with nearby gene
    rs_pattern = re.compile(r"\b(rs\d{4,})\b")
    for m in rs_pattern.finditer(text):
        rs = m.group(1)
        key = ("UNKNOWN", rs)
        if key not in seen:
            seen.add(key)
            results.append({"gene": "UNKNOWN", "variant": rs, "phenotype": "", "confidence": 0.5})

    return results


async def extract_text_from_pdf(pdf_path: str) -> str:
    """Extract text from PDF using Python libraries."""
    try:
        import pdfplumber
        with pdfplumber.open(pdf_path) as pdf:
            return "\n".join(page.extract_text() or "" for page in pdf.pages)
    except ImportError:
        pass
    except Exception as exc:
        logger.warning("pdfplumber failed: %s", exc)

    try:
        from PyPDF2 import PdfReader
        reader = PdfReader(pdf_path)
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    except ImportError:
        pass
    except Exception as exc:
        logger.warning("PyPDF2 failed: %s", exc)

    return ""


async def parse_document(doc_path: str, content_type: str) -> list[dict]:
    """Parse any document type → extract variants.

    Supports: PDF, plain text, CSV.
    """
    if content_type == "application/pdf" or doc_path.endswith(".pdf"):
        text = await extract_text_from_pdf(doc_path)
    elif content_type.startswith("text/") or doc_path.endswith((".txt", ".csv", ".tsv")):
        try:
            with open(doc_path, encoding="utf-8", errors="ignore") as f:
                text = f.read()
        except Exception as exc:
            logger.error("Could not read file %s: %s", doc_path, exc)
            text = ""
    else:
        # Try plain text as fallback
        try:
            with open(doc_path, encoding="utf-8", errors="ignore") as f:
                text = f.read()
        except Exception:
            text = ""

    if not text.strip():
        logger.warning("No text extracted from %s", doc_path)
        return []

    return await extract_variants_from_text(text)
