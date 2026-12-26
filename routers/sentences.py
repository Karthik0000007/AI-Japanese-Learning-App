"""
routers/sentences.py — Sentences the learner saves to study ("sentence mining").

  POST   /api/sentences          save a sentence {jp, en?, source}; saving it again keeps one row
  GET    /api/sentences          every saved sentence, newest first
  DELETE /api/sentences/{id}     delete it, with its card and review history

A saved sentence joins the "mine" deck: with "My deck" among the study decks
(Settings), "Start review" introduces it as a flip card. Furigana are made once,
when it is saved (core/furigana.py; without pyopenjtalk the sentence stays plain).
"""
import re
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import SQLModel

from core.furigana import text_to_ruby
from core.lookup import has_japanese
from core.settings_store import read_setting
from database.db import get_session
from models.sentence import Sentence
from models.srs import ItemType, ReviewLog, SRSCard

router = APIRouter(prefix="/api/sentences", tags=["sentences"])


class SentenceCreate(SQLModel):
    jp: str = Field(min_length=1, max_length=300)
    en: str = Field("", max_length=500)
    source: Literal["tutor", "example", "lookup", "manual"] = "manual"

    @field_validator("jp")
    @classmethod
    def one_line_of_japanese(cls, v: str) -> str:
        v = re.sub(r"\s+", " ", v).strip()   # a selection across lines becomes one line
        if not has_japanese(v):
            raise ValueError("The sentence has no Japanese in it.")
        return v


def _out(s: Sentence, card: Optional[SRSCard] = None) -> dict:
    return {
        "id": s.id, "jp": s.jp, "ruby": s.ruby, "en": s.en, "source": s.source,
        "created_at": s.created_at.isoformat(),
        "due_date": card.due_date.isoformat() if card else None,   # None: not studied yet
    }


@router.post("")
async def save_sentence(payload: SentenceCreate, db: AsyncSession = Depends(get_session, scope="function")) -> dict:
    sentence = (await db.execute(select(Sentence).where(Sentence.jp == payload.jp))).scalar_one_or_none()
    created = sentence is None
    if created:
        sentence = Sentence(jp=payload.jp, ruby=text_to_ruby(payload.jp), en=payload.en, source=payload.source)
        db.add(sentence)
        await db.flush()
    elif payload.en and not sentence.en:
        sentence.en = payload.en   # saved again from a place that knows its meaning
    # Tells the UI whether to suggest turning on "My deck" in Settings
    deck_on = "mine" in (await read_setting(db, "study_decks") or [])
    return _out(sentence) | {"created": created, "deck_on": deck_on}


@router.get("")
async def list_sentences(db: AsyncSession = Depends(get_session, scope="function")) -> list[dict]:
    rows = await db.execute(
        select(Sentence, SRSCard)
        .outerjoin(SRSCard, (SRSCard.item_id == Sentence.id) & (SRSCard.item_type == ItemType.sentence))
        .order_by(Sentence.id.desc())
    )
    return [_out(s, card) for s, card in rows.all()]


@router.delete("/{sentence_id}")
async def delete_sentence(sentence_id: int, db: AsyncSession = Depends(get_session, scope="function")) -> dict:
    sentence = await db.get(Sentence, sentence_id)
    if sentence is None:
        raise HTTPException(status_code=404, detail="Sentence not found.")
    cards = select(SRSCard.id).where(
        (SRSCard.item_type == ItemType.sentence) & (SRSCard.item_id == sentence_id)
    )
    await db.execute(delete(ReviewLog).where(ReviewLog.card_id.in_(cards)))
    await db.execute(delete(SRSCard).where(SRSCard.id.in_(cards)))
    await db.delete(sentence)
    await db.flush()
    return {"ok": True}
