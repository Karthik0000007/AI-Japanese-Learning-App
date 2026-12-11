"""
core/srs.py — SM-2 Spaced-Repetition algorithm.

This module is intentionally free of HTTP or router dependencies so it can
be tested in complete isolation (see tests/test_srs.py).

SM-2 reference:
  Wozniak P.A. (1990) "Optimization of learning" — SuperMemo 2 algorithm.
  https://www.supermemo.com/en/blog/application-of-a-computer-to-improve-the-results-obtained-in-working-with-the-supermemo-method

Grade scale used by this app (UI shows Again / Hard / Good / Easy):
  0 = again / blackout     — complete failure: the card restarts
  3 = hard                 — recalled with great effort: progress kept, ease drops
  4 = good  (default)      — recalled normally: ease unchanged
  5 = easy                 — recalled instantly: ease rises
SM-2 treats any grade below 3 as a failure, so "hard" must be 3, not 2,
or a hard-but-correct answer would throw away the card's progress.
"""
from __future__ import annotations

import math
from datetime import timedelta
from itertools import zip_longest
from typing import Optional

from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from core import clock
from models.srs import ItemType, ReviewLog, SRSCard, StudySession
from models.vocab import JLPTLevel

EASE_FLOOR: float = 1.3
MATURE_THRESHOLD: int = 21  # interval_days >= this → "mature"


# ─── Public API ───────────────────────────────────────────────────────────────

def sm2_review(card: SRSCard, grade: int) -> SRSCard:
    """
    Apply one SM-2 review cycle to *card* in-place and return it.

    The caller is responsible for persisting the mutated card to the DB.

    Args:
        card:  The SRSCard object (already loaded from the DB).
        grade: Integer 0–5 per the SM-2 scale.

    Returns:
        The same SRSCard object with updated ease_factor, interval_days,
        reps, due_date, and last_reviewed.
    """
    assert 0 <= grade <= 5, f"grade must be 0–5, got {grade}"

    # 1. Update ease factor
    delta = 0.1 - (5 - grade) * (0.08 + (5 - grade) * 0.02)
    new_ease = max(EASE_FLOOR, card.ease_factor + delta)

    # 2. Determine new interval
    if grade < 3:
        # Failure — reset to learning
        new_interval = 1
        new_reps = 0
    elif card.reps == 0:
        new_interval = 1
        new_reps = 1
    elif card.reps == 1:
        new_interval = 6
        new_reps = 2
    else:
        new_interval = max(1, math.ceil(card.interval_days * new_ease))
        new_reps = card.reps + 1

    # 3. Mutate card
    card.ease_factor = round(new_ease, 4)
    card.interval_days = new_interval
    card.reps = new_reps
    card.due_date = clock.today_local() + timedelta(days=new_interval)
    card.last_reviewed = clock.now_utc()

    return card


async def get_due_cards(
    session: AsyncSession,
    limit: int = 200,
    level: Optional[JLPTLevel] = None,
    item_type: Optional[ItemType] = None,
) -> list[SRSCard]:
    """
    Cards due today or overdue, oldest first. By default every level and type:
    reviews of earlier levels still matter while studying a new one.
    """
    from models.grammar import Grammar
    from models.kanji import Kanji
    from models.vocab import Vocab

    stmt = select(SRSCard).where(SRSCard.due_date <= clock.today_local())
    if item_type is not None:
        stmt = stmt.where(SRSCard.item_type == item_type)
    if level is not None:
        stmt = (
            stmt.join(Vocab, and_(SRSCard.item_id == Vocab.id, SRSCard.item_type == ItemType.vocab), isouter=True)
            .join(Kanji, and_(SRSCard.item_id == Kanji.id, SRSCard.item_type == ItemType.kanji), isouter=True)
            .join(Grammar, and_(SRSCard.item_id == Grammar.id, SRSCard.item_type == ItemType.grammar), isouter=True)
            .where(or_(Vocab.jlpt_level == level, Kanji.jlpt_level == level, Grammar.level == level))
        )
    stmt = stmt.order_by(SRSCard.due_date.asc(), SRSCard.id.asc()).limit(limit)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def new_cards_left_today(session: AsyncSession) -> int:
    """How many new cards may still be introduced today (the daily cap minus today's new cards)."""
    from core.settings_store import read_setting

    cap = int(await read_setting(session, "new_cards_per_day"))
    # Count cards already introduced today (since midnight in the learner's time zone)
    created_today = (await session.execute(
        select(func.count()).select_from(SRSCard).where(SRSCard.created_at >= clock.local_midnight_utc())
    )).scalar_one()
    return max(0, cap - created_today)


def _new_items_stmt(deck: str, item_type: ItemType, limit: int):
    """Unseen items of one deck and type, most common first. None if the deck has no such items."""
    from models.grammar import Grammar
    from models.kanji import Kanji
    from models.sentence import Sentence
    from models.vocab import Vocab

    is_level = deck in JLPTLevel.__members__
    if item_type == ItemType.sentence:
        if deck != "mine":
            return None   # saved sentences make up part of "mine" and no other deck
        has_card = exists().where((SRSCard.item_id == Sentence.id) & (SRSCard.item_type == item_type))
        # Studied in the order they were saved
        return select(Sentence).where(~has_card).order_by(Sentence.id.asc()).limit(limit)
    if item_type == ItemType.vocab:
        in_deck = Vocab.jlpt_level == deck if is_level else Vocab.tags.contains([deck])
        model = Vocab
    elif item_type == ItemType.kanji and is_level:
        in_deck = Kanji.jlpt_level == deck
        model = Kanji
    elif item_type == ItemType.grammar and (is_level or deck == "business"):
        # JLPT grammar by level; keigo and business phrases make up the "business" deck
        in_deck = (
            (Grammar.level == deck) & (Grammar.category == "jlpt") if is_level
            else Grammar.category.in_(["keigo", "business"])
        )
        model = Grammar
    else:
        return None   # e.g. "mine" holds no kanji or grammar

    has_card = exists().where((SRSCard.item_id == model.id) & (SRSCard.item_type == item_type))
    return (
        select(model)
        .where(in_deck)
        .where(~has_card)
        .order_by(model.freq_rank.asc().nulls_last(), model.id.asc())
        .limit(limit)
    )


async def get_new_items(
    session: AsyncSession,
    decks: list[str],
    item_types: list[ItemType],
    limit: int = 20,
) -> list[tuple[ItemType, object]]:
    """
    Items with no SRSCard yet, as (item_type, item), from the given decks and types.

    The sources take turns (N3 word, N3 kanji, N2 word, ...), so studying two decks
    or words + kanji mixes them evenly. Within a source, the most common items
    come first. Respects the daily new-card cap.
    """
    effective_limit = min(limit, await new_cards_left_today(session))
    if effective_limit == 0:
        return []

    pools = []
    for deck in decks:
        for item_type in item_types:
            stmt = _new_items_stmt(deck, item_type, effective_limit)
            if stmt is not None:
                items = (await session.execute(stmt)).scalars().all()
                pools.append([(item_type, item) for item in items])

    # Round-robin over the pools; an item in two decks (N3 and "business") is taken once
    picked, seen = [], set()
    for row in zip_longest(*pools):
        for entry in row:
            if entry is not None and (entry[0], entry[1].id) not in seen:
                seen.add((entry[0], entry[1].id))
                picked.append(entry)
    return picked[:effective_limit]


async def create_card(
    session: AsyncSession,
    item_type: ItemType,
    item_id: int,
) -> SRSCard:
    """Create (but do not flush) an SRSCard for an unseen item."""
    card = SRSCard(
        item_type=item_type,
        item_id=item_id,
        ease_factor=2.5,
        interval_days=1,
        reps=0,
        due_date=clock.today_local(),
    )
    session.add(card)
    await session.flush()  # Populate card.id without committing
    return card


async def get_card(
    session: AsyncSession,
    card_id: int,
) -> Optional[SRSCard]:
    result = await session.execute(
        select(SRSCard).where(SRSCard.id == card_id)
    )
    return result.scalar_one_or_none()


async def write_review_log(
    session: AsyncSession,
    card_id: int,
    grade: int,
    session_id: Optional[int] = None,
) -> ReviewLog:
    log = ReviewLog(card_id=card_id, grade=grade, session_id=session_id)
    session.add(log)
    await session.flush()
    return log


async def open_session(db: AsyncSession) -> StudySession:
    ss = StudySession()
    db.add(ss)
    await db.flush()
    return ss


async def close_session(db: AsyncSession, session_id: int) -> None:
    result = await db.execute(
        select(StudySession).where(StudySession.id == session_id)
    )
    ss = result.scalar_one_or_none()
    if ss and ss.ended_at is None:
        ss.ended_at = clock.now_utc()


def _cards_at_level(level: JLPTLevel):
    """SELECT count(*) of the SRS cards whose word, kanji or grammar point is at `level`."""
    from models.grammar import Grammar
    from models.kanji import Kanji
    from models.vocab import Vocab

    return (
        select(func.count()).select_from(SRSCard)
        .join(Vocab, and_(SRSCard.item_id == Vocab.id, SRSCard.item_type == ItemType.vocab), isouter=True)
        .join(Kanji, and_(SRSCard.item_id == Kanji.id, SRSCard.item_type == ItemType.kanji), isouter=True)
        .join(Grammar, and_(SRSCard.item_id == Grammar.id, SRSCard.item_type == ItemType.grammar), isouter=True)
        .where(or_(Vocab.jlpt_level == level, Kanji.jlpt_level == level, Grammar.level == level))
    )


async def get_level_stats(
    db: AsyncSession,
    level: JLPTLevel,
) -> dict:
    """
    Return a dict with new / young / mature / due_today / total counts
    for a given JLPT level across vocab, kanji and grammar.
    """
    from models.grammar import Grammar
    from models.kanji import Kanji
    from models.vocab import Vocab

    total = 0
    for column in (Vocab.jlpt_level, Kanji.jlpt_level, Grammar.level):
        total += (await db.execute(select(func.count()).where(column == level))).scalar_one()

    seen = (await db.execute(_cards_at_level(level))).scalar_one()
    young = (await db.execute(
        _cards_at_level(level).where(SRSCard.interval_days < MATURE_THRESHOLD)
    )).scalar_one()
    due = (await db.execute(
        _cards_at_level(level).where(SRSCard.due_date <= clock.today_local())
    )).scalar_one()

    return {
        "level": level.value if isinstance(level, JLPTLevel) else str(level),
        "new": total - seen,
        "young": young,
        "mature": seen - young,
        "due_today": due,
        "total": total,
    }
