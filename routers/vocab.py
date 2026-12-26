"""routers/vocab.py — Vocabulary browse and search endpoints.

Search is Japanese-aware (core/text_normalize.py): タベル, ﾀﾍﾞﾙ, たべる, taberu and
食べる all find 食べる, and full-width ｅａｔ works like eat. Exact matches come first.

GET    /api/vocab/lookup?q=…     words for selected text (the lookup popup, core/lookup.py)
POST   /api/vocab/{id}/mine       add a word to "My deck" (the "mine" tag)
DELETE /api/vocab/{id}/mine       take it out again
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.lookup import lookup_terms
from core.text_normalize import nfkc, search_variants
from database.db import get_session
from models.vocab import JLPTLevel, Vocab, VocabPage, VocabResponse

router = APIRouter(prefix="/api/vocab", tags=["vocab"])

PAGE_SIZE = 50

# Maps JLPT level to sort order (N5=5, N4=4, ..., N1=1)
JLPT_LEVEL_ORDER = case(
    (Vocab.jlpt_level == "N5", 5),
    (Vocab.jlpt_level == "N4", 4),
    (Vocab.jlpt_level == "N3", 3),
    (Vocab.jlpt_level == "N2", 2),
    (Vocab.jlpt_level == "N1", 1),
    else_=0,
)


@router.get("", response_model=VocabPage)
async def list_vocab(
    level: Optional[JLPTLevel] = Query(None),
    tag: Optional[str] = Query(None, pattern="^[a-z]+$", description='A tag deck, e.g. "business"'),
    search: Optional[str] = Query(None, description="Word, reading (kana or romaji) or English meaning"),
    page: int = Query(1, ge=1),
    limit: int = Query(PAGE_SIZE, ge=1, le=200),
    db: AsyncSession = Depends(get_session, scope="function"),
) -> VocabPage:
    stmt = select(Vocab)
    relevance = None
    if level:
        stmt = stmt.where(Vocab.jlpt_level == level)
    if tag:
        stmt = stmt.where(Vocab.tags.contains([tag]))
    if not level and not tag:
        # Dictionary-only rows (no level, no deck) are not browsed
        stmt = stmt.where(or_(Vocab.jlpt_level.is_not(None), func.cardinality(Vocab.tags) > 0))
    if search and search.strip():
        key, kana = search_variants(search)
        keys = [key] + ([kana] if kana else [])
        conditions = [Vocab.meaning.icontains(nfkc(search), autoescape=True)]
        for k in keys:
            conditions += [Vocab.word_key.contains(k, autoescape=True), Vocab.reading_key.contains(k, autoescape=True)]
        stmt = stmt.where(or_(*conditions))
        # Exact word/reading first, then words starting with the query, then the rest
        exact = or_(*[Vocab.word_key == k for k in keys], *[Vocab.reading_key == k for k in keys])
        prefix = or_(*[Vocab.word_key.startswith(k, autoescape=True) for k in keys],
                     *[Vocab.reading_key.startswith(k, autoescape=True) for k in keys])
        relevance = case((exact, 0), (prefix, 1), else_=2)

    # Count total before pagination
    count_stmt = select(func.count()).select_from(stmt.subquery())
    total: int = (await db.execute(count_stmt)).scalar_one()

    order = [JLPT_LEVEL_ORDER.desc(), Vocab.freq_rank.asc().nulls_last(), Vocab.id]
    stmt = stmt.order_by(*([relevance] if relevance is not None else []), *order)
    stmt = stmt.offset((page - 1) * limit).limit(limit)
    rows = (await db.execute(stmt)).scalars().all()

    return VocabPage(items=[_response(v) for v in rows], total=total, page=page, page_size=limit)


@router.get("/lookup", response_model=list[VocabResponse])
async def lookup(
    q: str = Query(..., min_length=1, max_length=200, description="Selected Japanese text"),
    limit: int = Query(6, ge=1, le=20),
    db: AsyncSession = Depends(get_session, scope="function"),
) -> list[VocabResponse]:
    """
    Dictionary words for a piece of selected text: the whole selection, the dictionary
    form of its first word, then shorter and shorter starts of it (core/lookup.py).
    Unlike the browser, this includes dictionary-only words (no level, no deck).
    """
    terms = lookup_terms(q)
    if not terms:
        return []
    rows = (await db.execute(
        select(Vocab).where(or_(Vocab.word_key.in_(terms), Vocab.reading_key.in_(terms))).limit(200)
    )).scalars().all()

    def rank(v: Vocab):
        # The best term the word matches, then JLPT words before dictionary-only ones, then common first
        best = min(terms.index(k) for k in (v.word_key, v.reading_key) if k in terms)
        return (best, v.jlpt_level is None, v.freq_rank or 10**9, v.id)

    return [_response(v) for v in sorted(rows, key=rank)[:limit]]


@router.get("/{vocab_id}", response_model=VocabResponse)
async def get_vocab_by_id(
    vocab_id: int,
    db: AsyncSession = Depends(get_session, scope="function"),
) -> VocabResponse:
    return _response(await _get(db, vocab_id))


@router.post("/{vocab_id}/mine", response_model=VocabResponse)
async def add_to_my_deck(vocab_id: int, db: AsyncSession = Depends(get_session, scope="function")) -> VocabResponse:
    """Tag the word "mine", so the "My deck" study deck offers it (core/srs.py)."""
    vocab = await _get(db, vocab_id)
    if "mine" not in (vocab.tags or []):
        vocab.tags = [*(vocab.tags or []), "mine"]   # a new list, so the change is saved
    return _response(vocab)


@router.delete("/{vocab_id}/mine", response_model=VocabResponse)
async def remove_from_my_deck(vocab_id: int, db: AsyncSession = Depends(get_session, scope="function")) -> VocabResponse:
    """Untag the word. A card already made for it stays, with its review history."""
    vocab = await _get(db, vocab_id)
    vocab.tags = [t for t in (vocab.tags or []) if t != "mine"]
    return _response(vocab)


async def _get(db: AsyncSession, vocab_id: int) -> Vocab:
    vocab = await db.get(Vocab, vocab_id)
    if vocab is None:
        raise HTTPException(status_code=404, detail="Vocabulary item not found.")
    return vocab


def _response(v: Vocab) -> VocabResponse:
    return VocabResponse(
        id=v.id,
        word=v.word,
        reading=v.reading,
        meaning=v.meaning,
        part_of_speech=v.part_of_speech,
        jlpt_level=v.jlpt_level,
        example_jp=v.example_jp,
        example_en=v.example_en,
        example_ruby=v.example_ruby,
        tags=v.tags or [],
    )
