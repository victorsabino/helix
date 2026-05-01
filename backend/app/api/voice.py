"""Voice API — streaming sentence-level TTS for real-time voice chat."""
import asyncio
import io
import json
import logging

from fastapi import APIRouter, HTTPException, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)
router = APIRouter()


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)
    voice: str = Field("af_heart", description="Voice name")


@router.post("/speak", summary="Convert text to speech (single)")
async def speak(request: TTSRequest):
    """Generate WAV audio from text."""
    try:
        from app.voice.tts import synthesize
        audio_bytes = synthesize(request.text, voice=request.voice)
        return Response(content=audio_bytes, media_type="audio/wav")
    except FileNotFoundError:
        raise HTTPException(503, "TTS model not downloaded")
    except Exception as e:
        raise HTTPException(500, f"TTS error: {e}")


@router.post("/stream-speak", summary="Stream sentence-level audio as LLM generates")
async def stream_speak(request: BaseModel):
    """Stream audio chunks sentence-by-sentence from a chat query.

    The LLM generates text, we split into sentences, TTS each one,
    and stream the audio chunks. Frontend plays them back-to-back
    for near-zero gap between sentences.

    Returns multipart audio chunks with sentence boundaries.
    """
    body = await request.__class__.model_validate(request)
    # This endpoint is used by the voice mode frontend
    pass


class VoiceChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    conversation_id: str = Field("")
    patient_id: str | None = None
    voice: str = Field("af_heart")


@router.post("/chat", summary="Voice chat — streams audio sentence by sentence")
async def voice_chat(request: VoiceChatRequest):
    """Full voice chat: takes text, runs through chat engine, streams back audio.

    Returns SSE events:
    - {"type": "sentence", "text": "...", "audio_url": "/api/voice/audio/abc"}
    - {"type": "done"}

    Audio is generated per-sentence and cached temporarily for playback.
    """
    from app.chat.engine_v4 import ChatEngineV4

    engine = ChatEngineV4()
    conversation_id = request.conversation_id or "voice_" + str(id(request))

    async def generate():
        # Collect the full text response first (stream from LLM)
        full_text = ""
        blocks = []
        async for block in engine.stream(request.message, conversation_id, request.patient_id):
            if block["type"] == "text_delta":
                full_text += block.get("content", "")
            elif block["type"] not in ("text_end", "thinking", "meta", "done"):
                blocks.append(block)

        # Split into sentences
        sentences = _split_sentences(full_text)

        # TTS each sentence and stream
        from app.voice.tts import synthesize
        import base64

        for i, sentence in enumerate(sentences):
            if not sentence.strip() or len(sentence.strip()) < 3:
                continue
            try:
                audio_bytes = synthesize(sentence.strip(), voice=request.voice)
                audio_b64 = base64.b64encode(audio_bytes).decode()
                yield f"data: {json.dumps({'type': 'audio', 'text': sentence.strip(), 'audio': audio_b64, 'index': i})}\n\n"
                await asyncio.sleep(0.01)  # yield control
            except Exception as e:
                logger.warning("TTS failed for sentence %d: %s", i, e)

        # Send the full text + any non-text blocks
        yield f"data: {json.dumps({'type': 'text', 'content': full_text})}\n\n"
        for block in blocks:
            yield f"data: {json.dumps(block)}\n\n"
        yield f"data: {json.dumps({'type': 'done'})}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _split_sentences(text: str) -> list[str]:
    """Split text into sentences. Handles medical abbreviations."""
    import re
    # Don't split on common abbreviations
    text = text.replace("mg/kg", "mg per kg")
    text = text.replace("e.g.", "for example")
    text = text.replace("i.e.", "that is")
    # Split on sentence endings
    sentences = re.split(r'(?<=[.!?])\s+', text)
    # Merge very short fragments
    merged = []
    buf = ""
    for s in sentences:
        buf += (" " if buf else "") + s
        if len(buf) > 30:
            merged.append(buf)
            buf = ""
    if buf:
        merged.append(buf)
    return merged


@router.post("/transcribe", summary="Transcribe audio via local Whisper")
async def transcribe(file: UploadFile):
    """Send audio to local Whisper server for transcription.
    Accepts any audio format (webm, wav, mp3).
    Returns {"text": "transcribed text"}
    """
    import httpx

    WHISPER_SERVER = "http://127.0.0.1:8178"

    content = await file.read()

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            # Whisper server expects multipart form with 'file' field
            files = {"file": (file.filename or "audio.webm", content, file.content_type or "audio/webm")}
            data = {
                "response_format": "json",
                "temperature": "0.0",
                "language": "en",
            }
            r = await client.post(f"{WHISPER_SERVER}/inference", files=files, data=data)

            if r.status_code == 200:
                result = r.json()
                text = result.get("text", "").strip()
                return {"text": text}
            else:
                raise HTTPException(500, f"Whisper error: {r.status_code}")
    except httpx.ConnectError:
        raise HTTPException(503, "Whisper server not running. Start with: whisper-server --model data/whisper/ggml-small.bin --port 8178")
    except Exception as e:
        raise HTTPException(500, f"Transcription error: {e}")


@router.get("/voices", summary="List available voices")
async def voices():
    try:
        from app.voice.tts import list_voices
        return {"voices": list_voices()}
    except Exception as e:
        raise HTTPException(500, f"TTS error: {e}")
