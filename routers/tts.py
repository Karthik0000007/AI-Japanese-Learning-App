"""routers/tts.py — Offline Japanese text-to-speech (pyopenjtalk)."""
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import Field
from sqlmodel import SQLModel

from core.tts import MAX_SPEED, MIN_SPEED, TTS_NOT_INSTALLED, TTSError, check_tts_installed, synthesize

router = APIRouter(prefix="/api/tts", tags=["tts"])


class TTSRequest(SQLModel):
    text: str
    speed: float = Field(1.0, ge=MIN_SPEED, le=MAX_SPEED, description="1.0 normal, 0.8 slow")


@router.post("")
async def synthesize_speech(payload: TTSRequest) -> Response:
    """
    Synthesize Japanese *text* to WAV audio.

    Returns audio/wav bytes directly — suitable for
    new Audio(URL.createObjectURL(blob)) in the frontend.
    """
    if not check_tts_installed():
        raise HTTPException(status_code=503, detail=TTS_NOT_INSTALLED)

    text = payload.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="text must not be empty.")

    try:
        wav_bytes = await synthesize(text, speed=payload.speed)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except TTSError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    return Response(content=wav_bytes, media_type="audio/wav")
