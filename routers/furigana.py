"""
routers/furigana.py — Furigana for any Japanese text, following the learner's setting.

POST /api/furigana {"text": "..."} → {"html": "...", "furigana": "always"|"unknown"|"off"}

The tutor's replies are plain text; the browser sends each finished reply here.
Setting "unknown" keeps furigana only on kanji above the learner's level: kanji
from JLPT levels easier than every level they study are taken as known.
"""
import html
from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import SQLModel

from core.furigana import drop_known_ruby, text_to_ruby
from core.settings_store import JLPT_DECKS, read_setting
from database.db import get_session
from models.kanji import Kanji

router = APIRouter(prefix="/api/furigana", tags=["furigana"])


class FuriganaRequest(SQLModel):
    text: str = Field(max_length=8000)


@router.post("")
async def furigana(payload: FuriganaRequest, db: AsyncSession = Depends(get_session, scope="function")) -> dict:
    mode = await read_setting(db, "furigana")
    if mode == "off":
        return {"html": html.escape(payload.text), "furigana": mode}
    markup = text_to_ruby(payload.text)
    if mode == "unknown":
        markup = drop_known_ruby(markup, await known_kanji(db))
    return {"html": markup, "furigana": mode}


def known_levels(decks: list[str]) -> list[str]:
    """JLPT levels easier than every level studied: N3 → [N5, N4]; N3 + N2 → [N5, N4]."""
    studied = [JLPT_DECKS.index(d) for d in decks if d in JLPT_DECKS]
    return JLPT_DECKS[: min(studied)] if studied else []


async def known_kanji(db: AsyncSession, decks: Optional[list[str]] = None) -> set[str]:
    levels = known_levels(decks if decks is not None else await read_setting(db, "study_decks") or [])
    if not levels:
        return set()
    rows = await db.execute(select(Kanji.character).where(Kanji.jlpt_level.in_(levels)))
    return {r[0] for r in rows.all()}
