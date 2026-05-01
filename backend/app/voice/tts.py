"""Text-to-speech via Kokoro ONNX — runs locally, no API keys.

54 voices, 5x real-time on Apple Silicon, GPT-level quality.
"""
import io
import logging
import os

import soundfile as sf

logger = logging.getLogger(__name__)

MODEL_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "data", "tts", "kokoro-v1.0.onnx")
VOICES_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "data", "tts", "voices-v1.0.bin")

# Default voice — professional female, clear enunciation
DEFAULT_VOICE = "af_heart"

_tts = None


def _get_tts():
    global _tts
    if _tts is None:
        from kokoro_onnx import Kokoro
        _tts = Kokoro(MODEL_PATH, VOICES_PATH)
        logger.info("Kokoro TTS loaded: %d voices", len(_tts.get_voices()))
    return _tts


def synthesize(text: str, voice: str = DEFAULT_VOICE) -> bytes:
    """Convert text to WAV audio bytes. Truncates to 300 chars for safety."""
    text = text[:300].strip()
    if not text:
        raise ValueError("Empty text")
    # Remove any chars that confuse the phonemizer
    text = text.replace("\n", ". ").replace("\r", " ").replace("  ", " ")
    tts = _get_tts()
    try:
        audio, sr = tts.create(text, voice=voice)
    except Exception:
        # Retry with shorter text if phoneme limit hit
        text = text[:150].strip()
        audio, sr = tts.create(text, voice=voice)
    buf = io.BytesIO()
    sf.write(buf, audio, sr, format="WAV")
    buf.seek(0)
    return buf.read()


def list_voices() -> list[str]:
    """Return available voice names."""
    return _get_tts().get_voices()
