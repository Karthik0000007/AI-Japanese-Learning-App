"""models/grammar.py — Grammar points (JLPT N3/N2, keigo, business phrases).

The content is written by hand in data/grammar/*.json (see tools/seed.py) and
studied as SRS cards: the card shows one example sentence with the grammar
blanked out ("cloze"); the answer is the missing part.
"""
from typing import Any, Optional

from sqlalchemy import Column
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from .vocab import JLPTLevel


class Grammar(SQLModel, table=True):
    __tablename__ = "grammar"

    id: Optional[int] = Field(default=None, primary_key=True)
    slug: str = Field(unique=True, index=True)          # stable id, e.g. "n3-you-ni-suru"
    level: Optional[JLPTLevel] = Field(default=None, index=True)
    category: str = Field(default="jlpt", index=True)   # jlpt | keigo | business
    pattern: str                                         # 〜ようにする
    meaning_en: str                                      # to make a point of doing
    formation: str = ""                                  # Vる／Vない ＋ ようにする
    nuance: str = ""                                     # usage notes, confusable patterns
    style: str = "neutral"                               # casual | neutral | polite | formal | written
    # [{"jp": full sentence, "ruby": jp with furigana, "en": translation,
    #   "answer": the part of jp that the card blanks out}]
    examples: list[Any] = Field(
        default_factory=list,
        sa_column=Column(JSONB, nullable=False, server_default="[]"),
    )
    freq_rank: Optional[int] = None                      # order within a level (file order)
    pattern_key: Optional[str] = None                    # search key, filled by tools/seed.py


class GrammarResponse(SQLModel):
    id: int
    slug: str
    level: Optional[str]
    category: str
    pattern: str
    meaning_en: str
    formation: str
    nuance: str
    style: str
    examples: list[dict[str, Any]]


class GrammarPage(SQLModel):
    items: list[GrammarResponse]
    total: int
    page: int
    page_size: int
