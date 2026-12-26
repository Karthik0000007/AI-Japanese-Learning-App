"""routers/grammar.py — Browse and search grammar points.

  GET /api/grammar?level=N3&category=jlpt&search=ように   paged list
  GET /api/grammar/{slug}                                  one point
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.text_normalize import nfkc, search_variants
from database.db import get_session
from models.grammar import Grammar, GrammarPage, GrammarResponse
from models.vocab import JLPTLevel

router = APIRouter(prefix="/api/grammar", tags=["grammar"])


@router.get("", response_model=GrammarPage)
async def list_grammar(
    level: Optional[JLPTLevel] = Query(None),
    category: Optional[str] = Query(None, description="jlpt, keigo or business"),
    search: Optional[str] = Query(None, description="Pattern (kana, kanji or romaji) or English meaning"),
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_session, scope="function"),
) -> GrammarPage:
    stmt = select(Grammar)
    if level:
        stmt = stmt.where(Grammar.level == level)
    if category:
        stmt = stmt.where(Grammar.category == category)
    if search and search.strip():
        # Kana, katakana, kanji or romaji ("youni", "kanshite") all match the pattern
        key, kana = search_variants(search.replace("〜", "").replace("～", ""))
        stmt = stmt.where(or_(
            *[Grammar.pattern_key.contains(k, autoescape=True) for k in (key, kana) if k],
            Grammar.meaning_en.icontains(nfkc(search), autoescape=True),
        ))

    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    stmt = stmt.order_by(Grammar.level.asc().nulls_last(), Grammar.freq_rank, Grammar.id)  # N5 first
    rows = (await db.execute(stmt.offset((page - 1) * limit).limit(limit))).scalars().all()
    return GrammarPage(items=[_to_response(g) for g in rows], total=total, page=page, page_size=limit)


@router.get("/{slug}", response_model=GrammarResponse)
async def get_grammar(slug: str, db: AsyncSession = Depends(get_session, scope="function")) -> GrammarResponse:
    grammar = (await db.execute(select(Grammar).where(Grammar.slug == slug))).scalar_one_or_none()
    if grammar is None:
        raise HTTPException(status_code=404, detail=f"Grammar point '{slug}' not found.")
    return _to_response(grammar)


def _to_response(g: Grammar) -> GrammarResponse:
    return GrammarResponse(
        id=g.id, slug=g.slug, level=g.level, category=g.category, pattern=g.pattern,
        meaning_en=g.meaning_en, formation=g.formation, nuance=g.nuance,
        style=g.style, examples=g.examples,
    )
