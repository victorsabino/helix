"""
Chat API endpoint for pharmacogenomics queries.

v1: Pattern matching + CPIC rule engine (no LLM, deterministic)
v2: Block-based chat engine — rich interactive message blocks
"""

import asyncio
import json
import uuid
from functools import lru_cache

from fastapi import APIRouter, Form, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.chat.engine import ChatEngine
from app.chat.engine_v2 import ChatEngineV2
from app.chat.engine_v3 import ChatEngineV3
from app.chat.engine_v4 import ChatEngineV4

router = APIRouter()


# ── Schemas ────────────────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000, description="User's pharmacogenomics question")
    conversation_id: str | None = Field(None, description="Optional conversation ID for continuity")
    patient_id: str | None = Field(None, description="Optional patient ID — injects patient PGx context")


class CitationModel(BaseModel):
    source: str = "CPIC"
    title: str
    url: str
    pmid: str | None = None


class ChatResponse(BaseModel):
    conversation_id: str
    message: str = Field(..., description="Formatted markdown response")
    results: list[dict] | None = Field(None, description="Structured recommendation data")
    citations: list[CitationModel] = Field(default_factory=list)
    entities: dict | None = Field(None, description="Extracted entities: genes, drugs, phenotypes")
    confidence: float = Field(1.0, ge=0.0, le=1.0, description="1.0 for CPIC-backed answers")
    tier: str = Field("cpic_guideline", description="'cpic_guideline' | 'no_data' | 'discovery_offer'")
    knowledge_panel: dict | None = Field(None, description="Structured data for side panel")
    discovery_offer: dict | None = Field(None, description="Gene/variant for drug discovery offer")


# ── Engine singleton (loaded once per process) ─────────────────────────────────

@lru_cache(maxsize=1)
def _get_engine() -> ChatEngine:
    return ChatEngine()


@lru_cache(maxsize=1)
def _get_engine_v2() -> ChatEngineV2:
    return ChatEngineV2()


@lru_cache(maxsize=1)
def _get_engine_v3() -> ChatEngineV3:
    return ChatEngineV3()

@lru_cache(maxsize=1)
def _get_engine_v4() -> ChatEngineV4:
    return ChatEngineV4()


# ── v2 schemas ────────────────────────────────────────────────────────────────


class ChatRequestV2(BaseModel):
    message: str = Field("", max_length=4000, description="User message (empty if action or attachment)")
    conversation_id: str | None = Field(None, description="Optional conversation ID")
    patient_id: str | None = Field(None, description="Optional patient ID")
    project_id: str | None = Field(None, description="Optional project ID — loads project context and persists chat")
    action: dict | None = Field(None, description="Button click action from previous message")


# ── Endpoints ──────────────────────────────────────────────────────────────────

@router.post("/", response_model=ChatResponse, summary="Query pharmacogenomics knowledge base")
async def chat(request: ChatRequest) -> ChatResponse:
    """Process a pharmacogenomics question.

    **v1 behavior:** Pure rule-based. Extracts gene/drug/phenotype from the message,
    queries the CPIC SQLite database, and returns the exact guideline recommendation
    with a citation. No LLM involved — zero hallucination risk.

    **Example queries:**
    - "CYP2D6 poor metabolizer codeine"
    - "What is the recommendation for CYP2C19 PM taking clopidogrel?"
    - "My patient has *4/*4 CYP2D6 and needs an antidepressant"
    - "Tell me about CYP2D6"
    """
    engine = _get_engine()
    conversation_id = request.conversation_id or str(uuid.uuid4())

    # Build enriched message with patient context if patient_id provided
    message = request.message
    if request.patient_id:
        patient_context = _build_patient_context(request.patient_id)
        if patient_context:
            message = f"{patient_context}\n\nQuestion: {request.message}"

    result = await engine.process(message, conversation_id)

    # Coerce citations to CitationModel list
    citations = []
    for c in result.get("citations", []):
        try:
            citations.append(CitationModel(**c))
        except Exception:
            if isinstance(c, dict) and c.get("url"):
                citations.append(CitationModel(
                    source=c.get("source", "CPIC"),
                    title=c.get("title", "CPIC Guideline"),
                    url=c["url"],
                ))

    return ChatResponse(
        conversation_id=conversation_id,
        message=result["message"],
        results=result.get("results"),
        citations=citations,
        entities=result.get("entities"),
        confidence=result.get("confidence", 1.0),
        tier=result.get("tier", "cpic_guideline"),
        knowledge_panel=result.get("knowledge_panel"),
        discovery_offer=result.get("discovery_offer"),
    )


def _build_patient_context(patient_id: str) -> str:
    """Build a short PGx context string from patient variants and medications."""
    try:
        from app.patients.service import PatientService
        svc = PatientService()
        variants = [v for v in svc.get_variants(patient_id) if v.get("confirmed")]
        meds = [m for m in svc.list_medications(patient_id) if m.get("status") == "active"]
        if not variants and not meds:
            return ""
        lines = ["Patient pharmacogenomics context:"]
        for v in variants:
            phenotype = f" ({v['phenotype']})" if v.get("phenotype") else ""
            lines.append(f"  - {v['gene']} {v['variant']}{phenotype}")
        if meds:
            med_names = ", ".join(m["drug_name"] for m in meds)
            lines.append(f"Current medications: {med_names}")
        return "\n".join(lines)
    except Exception:
        return ""


class ChatResponseV2(BaseModel):
    conversation_id: str
    blocks: list[dict] = Field(..., description="Rich message blocks")


# ── v2 endpoints ───────────────────────────────────────────────────────────────


@router.post("/v2", response_model=ChatResponseV2, summary="Chat v2 — block-based rich messages")
async def chat_v2(request: ChatRequestV2) -> ChatResponseV2:
    """Process a message and return rich interactive blocks.

    Supports:
    - Regular PGx queries → alert blocks + text blocks
    - Skill commands (`/check`, `/discover`, `/report`, `/alternatives`, `/explain`)
    - Action handling (button clicks from previous messages)
    """
    engine = _get_engine_v2()
    conversation_id = request.conversation_id or str(uuid.uuid4())

    blocks = await engine.process(
        message=request.message,
        conversation_id=conversation_id,
        patient_id=request.patient_id,
        action=request.action,
    )

    return ChatResponseV2(conversation_id=conversation_id, blocks=blocks)


_SKILLS = [
    {"command": "/check", "description": "Check drug interactions for current patient", "requires_patient": True, "args": None},
    {"command": "/meds", "description": "List current medications", "requires_patient": True, "args": None},
    {"command": "/add", "description": "Add a medication", "requires_patient": True, "args": "[drug] [dose] [frequency]", "examples": ["/add morphine 10mg q4h", "/add metformin 500mg BID"]},
    {"command": "/stop", "description": "Discontinue a medication", "requires_patient": True, "args": "[drug]", "examples": ["/stop codeine", "/stop codeine — CYP2D6 PM"]},
    {"command": "/discover", "description": "Run AI drug discovery", "requires_patient": False, "args": "[gene] [variant]", "examples": ["/discover COL5A1 p.Gly874Glu", "/discover TP53 p.Arg175His"]},
    {"command": "/alternatives", "description": "Find safe drug alternatives", "requires_patient": True, "args": "[drug]", "examples": ["/alternatives codeine", "/alternatives clopidogrel"]},
    {"command": "/explain", "description": "Explain a gene's pharmacogenomics", "requires_patient": False, "args": "[gene]", "examples": ["/explain CYP2D6", "/explain CYP2C19"]},
    {"command": "/report", "description": "Generate clinical report", "requires_patient": True, "args": None},
    {"command": "/drug", "description": "Look up FDA drug information", "requires_patient": False, "args": "[drug name]", "examples": ["/drug warfarin", "/drug codeine"]},
    {"command": "/interactions", "description": "Drug-drug interactions from RxNorm", "requires_patient": False, "args": "[drug name]", "examples": ["/interactions warfarin", "/interactions metformin"]},
]


@router.post("/v2/stream", summary="Stream chat response blocks via SSE")
async def chat_v2_stream(request: ChatRequestV2):
    """Stream chat response blocks via SSE. Emits meta → blocks → done."""
    engine = _get_engine_v2()
    conversation_id = request.conversation_id or str(uuid.uuid4())

    async def generate():
        yield f"data: {json.dumps({'type': 'meta', 'conversation_id': conversation_id})}\n\n"

        blocks = await engine.process(
            message=request.message,
            conversation_id=conversation_id,
            patient_id=request.patient_id,
            action=request.action,
        )

        for block in blocks:
            if block.get("type") == "text" and len(block.get("content", "")) > 200:
                content = block["content"]
                chunk_size = 20
                for i in range(0, len(content), chunk_size):
                    chunk = content[i : i + chunk_size]
                    yield f"data: {json.dumps({'type': 'text_delta', 'content': chunk})}\n\n"
                    await asyncio.sleep(0.02)
                yield f"data: {json.dumps({'type': 'text_end'})}\n\n"
            else:
                yield f"data: {json.dumps(block)}\n\n"
                await asyncio.sleep(0.05)

        yield f"data: {json.dumps({'type': 'done'})}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/v2/skills", summary="List available slash commands")
async def list_skills():
    """Return all available slash commands for autocomplete."""
    return {"skills": _SKILLS}


@router.get("/v2/autocomplete", summary="Autocomplete genes, drugs, and slash commands")
async def autocomplete(q: str = ""):
    """Autocomplete for chat input. Returns matching genes, drugs, and skills."""
    results: dict = {"genes": [], "drugs": [], "skills": []}
    q_lower = q.lower().strip()

    if q_lower.startswith("/"):
        cmd = q_lower[1:]
        results["skills"] = [
            {"command": s["command"], "description": s["description"]}
            for s in _SKILLS
            if s["command"].startswith(f"/{cmd}")
        ]
    elif len(q_lower) >= 2:
        engine = _get_engine()
        genes = getattr(engine, "_genes", [])
        drugs = getattr(engine, "_drugs", [])
        results["genes"] = [g for g in genes if q_lower in g.lower()][:5]
        results["drugs"] = [d for d in drugs if q_lower in d.lower()][:5]

    return results


@router.post("/v2/upload", response_model=ChatResponseV2, summary="Upload file — parse genetic variants")
async def chat_upload(
    file: UploadFile,
    conversation_id: str = Form(""),
    patient_id: str = Form(""),
) -> ChatResponseV2:
    """Upload a genetic test report and extract variants.

    Returns a checklist block with extracted variants for confirmation.
    """
    import tempfile
    import os

    content = await file.read()

    # Save to temp file
    suffix = os.path.splitext(file.filename or "upload")[1] or ".bin"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(content)
        tmp_path = tmp.name

    conv_id = conversation_id or str(uuid.uuid4())
    engine = _get_engine_v2()

    blocks = await engine.process(
        message="",
        conversation_id=conv_id,
        patient_id=patient_id or None,
        attachments=[{
            "filename": file.filename or "upload",
            "content_type": file.content_type or "application/octet-stream",
            "path": tmp_path,
        }],
    )

    return ChatResponseV2(conversation_id=conv_id, blocks=blocks)


# ── Conversation history endpoints ────────────────────────────────────────────

@router.get("/v2/conversations", summary="List conversations")
async def list_conversations(patient_id: str | None = None, user_id: str | None = None):
    """List conversations, optionally filtered by patient_id or user_id."""
    from app.chat.history import ChatHistory
    return {"conversations": ChatHistory().list_conversations(patient_id=patient_id, user_id=user_id)}


@router.get("/v2/conversations/{conversation_id}", summary="Get conversation with messages")
async def get_conversation(conversation_id: str):
    """Get a conversation and all its messages."""
    from app.chat.history import ChatHistory
    conv = ChatHistory().get_conversation(conversation_id)
    if not conv:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conv


@router.delete("/v2/conversations/{conversation_id}", summary="Delete conversation")
async def delete_conversation(conversation_id: str):
    """Delete a conversation and all its messages."""
    from app.chat.history import ChatHistory
    deleted = ChatHistory().delete_conversation(conversation_id)
    if not deleted:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"deleted": True, "conversation_id": conversation_id}


@router.patch("/v2/conversations/{conversation_id}/title", summary="Update conversation title")
async def update_conversation_title(conversation_id: str, title: str):
    """Update the title of a conversation."""
    from app.chat.history import ChatHistory
    updated = ChatHistory().update_title(conversation_id, title)
    if not updated:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"updated": True}


# ── v3: LLM-first streaming chat ──────────────────────────────────────────────

@router.post("/v3/stream", summary="v4 chat — Claude Code-style visible reasoning")
async def chat_v3_stream(request: ChatRequestV2):
    """Stream with visible tool calls, results, reasoning, and synthesis."""
    engine = _get_engine_v4()
    conversation_id = request.conversation_id or str(uuid.uuid4())

    async def generate():
        yield f"data: {json.dumps({'type': 'meta', 'conversation_id': conversation_id})}\n\n"
        async for block in engine.stream(
            message=request.message,
            conversation_id=conversation_id,
            patient_id=request.patient_id,
            project_id=request.project_id,
        ):
            yield f"data: {json.dumps(block)}\n\n"
        yield f"data: {json.dumps({'type': 'done'})}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/v3", response_model=ChatResponseV2, summary="v4 chat — non-streaming")
async def chat_v3(request: ChatRequestV2) -> ChatResponseV2:
    engine = _get_engine_v4()
    conversation_id = request.conversation_id or str(uuid.uuid4())
    blocks = await engine.process(request.message, conversation_id, request.patient_id, request.project_id)
    return ChatResponseV2(conversation_id=conversation_id, blocks=blocks)


@router.get("/genes", summary="List all genes in the CPIC knowledge base")
async def list_genes() -> dict:
    """Return all gene symbols available for querying."""
    engine = _get_engine()
    return {"genes": engine._genes, "count": len(engine._genes)}


@router.get("/drugs", summary="List all drugs in the CPIC knowledge base")
async def list_drugs() -> dict:
    """Return all drug names available for querying."""
    engine = _get_engine()
    return {"drugs": engine._drugs, "count": len(engine._drugs)}
