"""
routers/tutor.py — AI Tutor SSE streaming endpoint.

POST /api/tutor/chat
  Request body: {
    "message": str,
    "mode": TutorMode,
    "level": str | null,        # default: the hardest JLPT level in the study settings
    "history": [{"role": "user"|"assistant", "content": str}, ...],   # the last few turns
    "grammar_slug": str | null, # "Explain with tutor" from the grammar page
    "scenario": str | null,     # ROLEPLAY: an id from GET /api/tutor/scenarios (required)
    "politeness": "casual"|"polite"|"business"|null # CORRECT: the target politeness
  }
  Response: text/event-stream — each event is data: {"token": "...", "language": "ja"|"en", ...}\n\n
            Terminated by data: [DONE]\n\n
  503 JSON {"detail": "..."} if Ollama is not running or the model is not pulled.

GET /api/tutor/scenarios  The business role-play scenarios.
GET /api/tutor/level      The JLPT level the tutor uses.
"""
import json
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import SQLModel

from config import settings
from core.settings_store import JLPT_DECKS, read_setting
from core.tutor import (
    EMAIL_SLUGS,
    SCENARIOS,
    TutorContext,
    TutorMode,
    check_ollama_health,
    stream_response,
)
from database.db import get_session
from models.grammar import Grammar
from models.srs import ItemType, ReviewLog, SRSCard
from models.vocab import Vocab

router = APIRouter(prefix="/api/tutor", tags=["tutor"])


class Turn(SQLModel):
    role: Literal["user", "assistant"]
    content: str


class TutorRequest(SQLModel):
    message: str
    mode: TutorMode = TutorMode.CHAT
    level: Optional[Literal["N5", "N4", "N3", "N2", "N1"]] = None
    history: list[Turn] = Field(default_factory=list, max_length=50)
    grammar_slug: Optional[str] = None
    scenario: Optional[str] = None
    # Not "register": that name shadows a SQLModel attribute
    politeness: Optional[Literal["casual", "polite", "business"]] = None


@router.post("/chat")
async def tutor_chat(
    payload: TutorRequest,
    db: AsyncSession = Depends(get_session, scope="function"),
) -> StreamingResponse:
    if payload.mode == TutorMode.ROLEPLAY and payload.scenario not in SCENARIOS:
        raise HTTPException(
            status_code=422,
            detail=f"Choose a role-play scenario: {', '.join(SCENARIOS)}.",
        )
    # Fail fast with a clear 503 before opening the stream. Once streaming has
    # started the status code is already 200 and cannot be changed.
    if not await check_ollama_health():
        raise HTTPException(
            status_code=503,
            detail=(
                f"AI tutor unavailable: Ollama is not running at {settings.ollama_base_url} "
                f"or model '{settings.ollama_model}' is not pulled. "
                f"With Docker: 'docker compose --profile ai up'. "
                f"Without Docker: 'ollama serve', then 'ollama pull {settings.ollama_model}'."
            ),
        )

    ctx = await build_context(db, payload.level, payload.grammar_slug)
    if payload.mode == TutorMode.ROLEPLAY:
        ctx.scenario = SCENARIOS[payload.scenario]
        ctx.reference = await reference_notes(db, ctx.scenario.slugs)
    elif payload.mode == TutorMode.EMAIL_REVIEW:
        ctx.reference = await reference_notes(db, EMAIL_SLUGS)
    elif payload.mode == TutorMode.CORRECT:
        ctx.politeness = payload.politeness
    history = [t.model_dump() for t in payload.history]

    async def event_stream():
        async for item in stream_response(payload.message, payload.mode, ctx, history):
            yield f"data: {json.dumps(item)}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/scenarios")
async def tutor_scenarios() -> list[dict]:
    """The role-play scenarios, for the tutor page and the Business page."""
    return [
        {"id": s.id, "title": s.title, "title_ja": s.title_ja, "learner": s.learner, "goal": s.goal,
         "opening": s.opening}
        for s in SCENARIOS.values()
    ]


async def reference_notes(db: AsyncSession, slugs: tuple[str, ...]) -> list[str]:
    """ "pattern: meaning" for each grammar point, in the order given (missing ones are skipped)."""
    rows = (await db.execute(select(Grammar).where(Grammar.slug.in_(slugs)))).scalars().all()
    by_slug = {g.slug: g for g in rows}
    return [f"{by_slug[s].pattern}: {by_slug[s].meaning_en}" for s in slugs if s in by_slug]


@router.get("/level")
async def tutor_level(db: AsyncSession = Depends(get_session, scope="function")) -> dict:
    """The level the tutor will use, so the UI can show it."""
    return {"level": await study_level(db)}


async def study_level(db: AsyncSession) -> str:
    """The hardest JLPT level among the study decks (N3 + N2 → N2); N5 if none is chosen."""
    decks = await read_setting(db, "study_decks") or []
    levels = [d for d in decks if d in JLPT_DECKS]
    return max(levels, key=JLPT_DECKS.index) if levels else "N5"


async def build_context(db: AsyncSession, level: Optional[str], grammar_slug: Optional[str] = None) -> TutorContext:
    """Level, recent and difficult words, recent grammar and (optionally) one grammar point."""
    recent_res = await db.execute(
        select(Vocab.word)
        .join(SRSCard, (SRSCard.item_id == Vocab.id) & (SRSCard.item_type == ItemType.vocab))
        .join(ReviewLog, ReviewLog.card_id == SRSCard.id)
        .order_by(ReviewLog.reviewed_at.desc())
        .limit(30)
    )
    recent_words = list(dict.fromkeys(row[0] for row in recent_res.all()))[:10]

    weak_res = await db.execute(
        select(Vocab.word)
        .join(SRSCard, (SRSCard.item_id == Vocab.id) & (SRSCard.item_type == ItemType.vocab))
        .where(SRSCard.reps > 0)
        .order_by(SRSCard.ease_factor.asc())
        .limit(5)
    )
    weak_cards = [row[0] for row in weak_res.all()]

    grammar_res = await db.execute(
        select(Grammar.pattern)
        .join(SRSCard, (SRSCard.item_id == Grammar.id) & (SRSCard.item_type == ItemType.grammar))
        .join(ReviewLog, ReviewLog.card_id == SRSCard.id)
        .order_by(ReviewLog.reviewed_at.desc())
        .limit(20)
    )
    recent_grammar = list(dict.fromkeys(row[0] for row in grammar_res.all()))[:5]

    grammar_point = None
    if grammar_slug:
        g = (await db.execute(select(Grammar).where(Grammar.slug == grammar_slug))).scalar_one_or_none()
        if g is None:
            raise HTTPException(status_code=404, detail=f"Grammar point '{grammar_slug}' not found.")
        grammar_point = {
            "pattern": g.pattern, "meaning_en": g.meaning_en, "formation": g.formation,
            "nuance": g.nuance, "example": g.examples[0]["jp"] if g.examples else "",
        }

    return TutorContext(
        jlpt_level=level or await study_level(db),
        recent_words=recent_words,
        weak_cards=weak_cards,
        recent_grammar=recent_grammar,
        grammar_point=grammar_point,
    )
