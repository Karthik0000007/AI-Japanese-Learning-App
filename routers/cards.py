"""
routers/cards.py — SRS flashcard endpoints.

Endpoints:
  GET  /api/cards/due              — cards due for review today (every level by default)
  GET  /api/cards/new              — preview the next unseen items (read-only, creates nothing)
  POST /api/cards/new              — introduce unseen items: creates their SRS cards
  POST /api/cards/{id}/check       — check a typed answer (typing mode)
  POST /api/cards/review           — submit a review grade
  POST /api/cards/sessions         — open a new study session
  PATCH /api/cards/sessions/{id}   — close a study session

New cards come from the learner's study decks and types (settings "study_decks",
"study_types"), unless the request names them with ?deck=N3&deck=N2&type=vocab.
Sentences the learner saved (routers/sentences.py) come with the "mine" deck.
"""
import html
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import SQLModel

import core.srs as srs_engine
from core import clock
from core.furigana import blank_out, drop_known_ruby, mark_answer
from core.settings_store import JLPT_DECKS, TAG_DECKS, read_setting
from core.text_normalize import matches_any
from database.db import get_session
from models.grammar import Grammar
from models.kanji import Kanji
from models.sentence import Sentence
from models.srs import (
    ItemType,
    ReviewRequest,
    ReviewResponse,
    SessionStartResponse,
    StudySession,
)
from models.vocab import JLPTLevel, Vocab
from routers.furigana import known_kanji

router = APIRouter(prefix="/api/cards", tags=["cards"])


# ─── GET due cards ────────────────────────────────────────────────────────────

@router.get("/due")
async def get_due_cards(
    level: Optional[JLPTLevel] = Query(None, description="Only this level (default: all)"),
    type: Optional[ItemType] = Query(None, description="Only this item type (default: all)"),
    limit: int = Query(200, ge=1, le=500),
    db: AsyncSession = Depends(get_session, scope="function"),
) -> list[dict]:
    cards = await srs_engine.get_due_cards(db, limit, level, type)
    result = []
    for card in cards:
        item = await _load_item_for_card(db, card)
        result.append(_item_with_card(item, card, card.item_type))
    return await _furigana_for_level(db, result)


# ─── New items ────────────────────────────────────────────────────────────────

async def _decks_and_types(db: AsyncSession, deck: list[str] | None, type: list[ItemType] | None):
    decks = deck or await read_setting(db, "study_decks")
    unknown = [d for d in decks if d not in JLPT_DECKS + TAG_DECKS]
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unknown deck(s) {unknown}.")
    if type:
        return decks, type
    types = [ItemType(t) for t in await read_setting(db, "study_types")]
    if "mine" in decks:
        types.append(ItemType.sentence)   # saved sentences are part of "mine", whatever the types
    return decks, types


@router.get("/new")
async def preview_new_cards(
    deck: Optional[list[str]] = Query(None, description="Decks, e.g. N3 or business (default: settings)"),
    type: Optional[list[ItemType]] = Query(None, description="Item types (default: settings)"),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_session, scope="function"),
) -> list[dict]:
    """List the items that would be introduced next. Read-only: no cards are created,
    so opening the dashboard never uses up the daily new-card quota."""
    decks, types = await _decks_and_types(db, deck, type)
    items = await srs_engine.get_new_items(db, decks, types, limit)
    return await _furigana_for_level(db, [_item_dict(item, item_type) | {"card_id": None} for item_type, item in items])


@router.post("/new")
async def introduce_new_cards(
    deck: Optional[list[str]] = Query(None, description="Decks, e.g. N3 or business (default: settings)"),
    type: Optional[list[ItemType]] = Query(None, description="Item types (default: settings)"),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_session, scope="function"),
) -> list[dict]:
    """Create SRS cards for the next unseen items (called by "Start review")."""
    decks, types = await _decks_and_types(db, deck, type)
    items = await srs_engine.get_new_items(db, decks, types, limit)
    result = []
    for item_type, item in items:
        card = await srs_engine.create_card(db, item_type, item.id)
        result.append(_item_with_card(item, card, item_type))
    return await _furigana_for_level(db, result)


async def _furigana_for_level(db: AsyncSession, cards: list[dict]) -> list[dict]:
    """With furigana set to "unknown", drop it from kanji below the learner's level."""
    if await read_setting(db, "furigana") != "unknown":
        return cards
    known = await known_kanji(db)
    for c in cards:
        # vocab: example_ruby / example_cloze_ruby; grammar: inside c["example"]
        for holder in (c, c.get("example") or {}):
            for key in ("example_ruby", "example_cloze_ruby", "ruby", "cloze_ruby", "answer_ruby"):
                if holder.get(key):
                    holder[key] = drop_known_ruby(holder[key], known)
    return cards


# ─── Typing mode ──────────────────────────────────────────────────────────────

class AnswerCheck(SQLModel):
    answer: str


@router.post("/{card_id}/check")
async def check_answer(
    card_id: int,
    payload: AnswerCheck,
    db: AsyncSession = Depends(get_session, scope="function"),
) -> dict:
    """
    Check a typed reading. Kana, katakana, half-width and romaji all count
    (たべる = タベル = taberu); for a word, typing the word itself (食べる) counts too.
    For a kanji, any one on'yomi or kun'yomi is right. Changes nothing: the
    learner still grades the card, with the suggested grade preselected.
    """
    card = await srs_engine.get_card(db, card_id)
    if card is None:
        raise HTTPException(status_code=404, detail="Card not found.")
    item = await _load_item_for_card(db, card)
    accepted = accepted_answers(item, card.item_type, card.reps)
    correct = matches_any(payload.answer, accepted)
    return {"correct": correct, "accepted": accepted, "suggested_grade": 4 if correct else 0}


def accepted_answers(item, item_type: ItemType, reps: int = 0) -> list[str]:
    if item_type == ItemType.sentence:
        return [item.jp]   # sentence cards are flip cards; nothing is typed
    if item_type == ItemType.vocab:
        return [item.reading, item.word]
    if item_type == ItemType.grammar:
        # A kanji answer (に関して) can also be typed as its reading (にかんして / nikanshite);
        # keigo often has more than one right form (いらっしゃいます / おいでになります)
        ex = grammar_example(item, reps)
        return [a for a in (ex["answer"], ex.get("answer_reading"), *ex.get("alternatives", [])) if a]
    # Kun'yomi "た.べる": both the kanji's own part (た) and the whole word (たべる) count
    stems = [r.split(".")[0] for r in item.kun_yomi if "." in r]
    return list(dict.fromkeys(item.on_yomi + item.kun_yomi + stems))


# ─── POST review ──────────────────────────────────────────────────────────────

@router.post("/review", response_model=ReviewResponse)
async def submit_review(
    payload: ReviewRequest,
    session_id: Optional[int] = Query(None),
    db: AsyncSession = Depends(get_session, scope="function"),
) -> ReviewResponse:
    card = await srs_engine.get_card(db, payload.card_id)
    if card is None:
        raise HTTPException(status_code=404, detail="Card not found.")

    updated_card = srs_engine.sm2_review(card, payload.grade)
    db.add(updated_card)

    await srs_engine.write_review_log(db, payload.card_id, payload.grade, session_id)

    # Update study session counters if session_id provided
    ss = await db.get(StudySession, session_id) if session_id is not None else None
    if ss:
        ss.cards_reviewed += 1
        if payload.grade >= 3:   # Hard (3), Good (4) and Easy (5) are passes
            ss.correct += 1
        else:
            ss.incorrect += 1

    return ReviewResponse(
        card_id=payload.card_id,
        ease_factor=updated_card.ease_factor,
        interval_days=updated_card.interval_days,
        reps=updated_card.reps,
        next_due=updated_card.due_date.isoformat(),
        session_correct=ss.correct if ss else 0,
        session_incorrect=ss.incorrect if ss else 0,
    )


# ─── Study session management ─────────────────────────────────────────────────

@router.post("/sessions", response_model=SessionStartResponse)
async def start_session(
    db: AsyncSession = Depends(get_session, scope="function"),
) -> SessionStartResponse:
    ss = await srs_engine.open_session(db)
    return SessionStartResponse(
        session_id=ss.id,
        started_at=ss.started_at.isoformat(),
    )


@router.patch("/sessions/{session_id}")
async def end_session(
    session_id: int,
    db: AsyncSession = Depends(get_session, scope="function"),
) -> dict:
    await srs_engine.close_session(db, session_id)
    return {"ok": True, "ended_at": clock.now_utc().isoformat()}


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _card_with_item(card) -> dict:
    return {
        "card_id": card.id,
        "item_type": card.item_type,
        "item_id": card.item_id,
        "ease_factor": card.ease_factor,
        "interval_days": card.interval_days,
        "reps": card.reps,
        "due_date": card.due_date.isoformat(),
    }


async def _load_item_for_card(db: AsyncSession, card):
    model = {ItemType.vocab: Vocab, ItemType.kanji: Kanji, ItemType.grammar: Grammar,
             ItemType.sentence: Sentence}[card.item_type]
    item = await db.get(model, card.item_id)

    if item is None:
        raise HTTPException(
            status_code=404,
            detail=f"Study item not found for card {card.id}.",
        )

    return item


def grammar_example(item: Grammar, reps: int = 0) -> dict:
    """
    The example a grammar card shows. It rotates with each successful review
    (reps), so the pattern is learnt from several sentences, not one memorised line.
    The cloze fields have the answer blanked out.
    """
    ex = item.examples[reps % len(item.examples)]
    ruby = ex.get("ruby") or ex["jp"]
    return {
        **ex,
        "ruby": ruby,
        "cloze": blank_out(ex["jp"], ex["answer"]),
        "cloze_ruby": blank_out(ruby, ex["answer"]),
        # The full sentence with the answer marked (furigana kept), for the back of the card
        "answer_ruby": mark_answer(ruby, ex["answer"]),
    }


def vocab_cloze(item: Vocab) -> dict:
    """
    For the listening drill: the example sentence with the word blanked out, when the
    word appears in it as written (not conjugated). Otherwise None, and the drill
    plays the word on its own.
    """
    if not (item.example_jp and item.word in item.example_jp):
        return {"example_cloze": None, "example_cloze_ruby": None}
    ruby = item.example_ruby or item.example_jp
    return {"example_cloze": blank_out(item.example_jp, item.word),
            "example_cloze_ruby": blank_out(ruby, item.word)}


def _item_dict(item, item_type: ItemType, reps: int = 0) -> dict:
    """The study item's own fields, as the flashcard UI expects them."""
    if item_type == ItemType.sentence:
        return {"item_type": item_type, "item_id": item.id, "jlpt_level": None,
                "jp": item.jp, "ruby": item.ruby or html.escape(item.jp), "meaning": item.en, "source": item.source}
    if item_type == ItemType.grammar:
        return {
            "item_type": item_type, "item_id": item.id, "jlpt_level": item.level,
            "slug": item.slug, "category": item.category, "pattern": item.pattern,
            "meaning": item.meaning_en, "formation": item.formation, "nuance": item.nuance,
            "style": item.style, "example": grammar_example(item, reps),
        }
    base = {"item_type": item_type, "item_id": item.id, "jlpt_level": item.jlpt_level}
    if item_type == ItemType.vocab:
        base["word"] = item.word
        base["reading"] = item.reading
        base["meaning"] = item.meaning
        base["part_of_speech"] = item.part_of_speech
        base["example_jp"] = item.example_jp
        base["example_en"] = item.example_en
        base["example_ruby"] = item.example_ruby
        base["tags"] = item.tags
        base.update(vocab_cloze(item))
    else:
        base["character"] = item.character
        base["on_yomi"] = item.on_yomi
        base["kun_yomi"] = item.kun_yomi
        base["meaning"] = item.meaning
        base["stroke_count"] = item.stroke_count
        base["example_word"] = item.example_word
        base["example_sentence"] = item.example_sentence
    return base


def _item_with_card(item, card, item_type: ItemType) -> dict:
    return _item_dict(item, item_type, card.reps) | _card_with_item(card)
