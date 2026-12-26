"""routers/kanji.py — Kanji browse and detail endpoints.

Search covers the character itself (日本 finds 日 and 本), every reading in any kana
or romaji (ニチ, にち, nichi, ひ) and the English meanings (sun). Exact matches first.
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import case, func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.furigana import has_kanji
from core.text_normalize import search_key, search_variants
from database.db import get_session
from models.kanji import Kanji, KanjiPage, KanjiResponse
from models.vocab import JLPTLevel

router = APIRouter(prefix="/api/kanji", tags=["kanji"])

PAGE_SIZE = 50

# Maps JLPT level to sort order (N5=5, N4=4, ..., N1=1)
JLPT_LEVEL_ORDER = case(
    (Kanji.jlpt_level == "N5", 5),
    (Kanji.jlpt_level == "N4", 4),
    (Kanji.jlpt_level == "N3", 3),
    (Kanji.jlpt_level == "N2", 2),
    (Kanji.jlpt_level == "N1", 1),
    else_=0,
)


@router.get("", response_model=KanjiPage)
async def list_kanji(
    level: Optional[JLPTLevel] = Query(None),
    search: Optional[str] = Query(None, description="Kanji, reading (any kana or romaji) or English meaning"),
    page: int = Query(1, ge=1),
    limit: int = Query(PAGE_SIZE, ge=1, le=200),
    db: AsyncSession = Depends(get_session, scope="function"),
) -> KanjiPage:
    stmt = select(Kanji)
    relevance = None
    if level:
        stmt = stmt.where(Kanji.jlpt_level == level)
    else:
        stmt = stmt.where(Kanji.jlpt_level.is_not(None))   # dictionary-only rows are not browsed
    if search and search.strip():
        key, kana = search_variants(search)
        chars = [c for c in search if has_kanji(c)]
        keys = [key] + ([kana] if kana else [])
        # reading_keys / meaning_text are space-separated lists: pad with spaces to match whole items
        readings = literal(" ") + func.coalesce(Kanji.reading_keys, "") + literal(" ")
        meanings = literal(" ") + func.coalesce(Kanji.meaning_text, "") + literal(" ")
        conditions = [Kanji.example_word.contains(search.strip(), autoescape=True),
                      Kanji.meaning_text.contains(key, autoescape=True)]
        conditions += [Kanji.reading_keys.contains(k, autoescape=True) for k in keys]
        if chars:
            conditions.append(Kanji.character.in_(chars))
        stmt = stmt.where(or_(*conditions))
        # A whole reading and a whole English word rank the same, so "sun" puts 日 (N5)
        # before 寸 (N1, read すん) and the level order decides between them.
        whole_reading = or_(*[readings.contains(f" {k} ", autoescape=True) for k in keys])
        whole_meaning = meanings.contains(f" {search_key(search)} ", autoescape=True)
        relevance = case(
            (Kanji.character.in_(chars or [""]), 0),
            (or_(whole_reading, whole_meaning), 1),
            else_=2,
        )

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total: int = (await db.execute(count_stmt)).scalar_one()

    order = [JLPT_LEVEL_ORDER.desc(), Kanji.freq_rank.asc().nullslast(), Kanji.id]
    stmt = stmt.order_by(*([relevance] if relevance is not None else []), *order)
    stmt = stmt.offset((page - 1) * limit).limit(limit)
    rows = (await db.execute(stmt)).scalars().all()

    items = [_to_response(k) for k in rows]
    return KanjiPage(items=items, total=total, page=page, page_size=limit)


@router.get("/{character}", response_model=KanjiResponse)
async def get_kanji_by_character(
    character: str,
    db: AsyncSession = Depends(get_session, scope="function"),
) -> KanjiResponse:
    if len(character) != 1:
        raise HTTPException(
            status_code=400,
            detail="'character' must be a single kanji character (e.g. 日).",
        )
    result = await db.execute(select(Kanji).where(Kanji.character == character))
    kanji = result.scalar_one_or_none()
    if kanji is None:
        raise HTTPException(status_code=404, detail=f"Kanji '{character}' not found.")
    return _to_response(kanji)


def _to_response(k: Kanji) -> KanjiResponse:
    return KanjiResponse(
        id=k.id,
        character=k.character,
        on_yomi=k.on_yomi or [],
        kun_yomi=k.kun_yomi or [],
        meaning=k.meaning or [],
        stroke_count=k.stroke_count,
        jlpt_level=k.jlpt_level,
        freq_rank=k.freq_rank,
        example_word=k.example_word,
        example_sentence=k.example_sentence,
    )
