"""models/vocab.py — Vocabulary table and JLPT level enum."""
from enum import Enum
from typing import Optional

from sqlalchemy import Column, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY
from sqlmodel import Field, SQLModel


class JLPTLevel(str, Enum):
    N5 = "N5"
    N4 = "N4"
    N3 = "N3"
    N2 = "N2"
    N1 = "N1"


class Vocab(SQLModel, table=True):
    """One Japanese vocabulary item seeded from JMdict."""

    __tablename__ = "vocab"
    # One row per (word, reading): makes re-seeding idempotent (migration 0005)
    __table_args__ = (UniqueConstraint("word", "reading", name="uq_vocab_word_reading"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    word: str = Field(index=True)           # Surface form, e.g. 食べる
    reading: str                             # Hiragana/katakana, e.g. たべる
    meaning: str                             # Primary English gloss
    part_of_speech: str = Field(default="") # verb / noun / adjective / adverb / etc.
    # None for dictionary-only words (no JLPT level): never offered as new cards
    jlpt_level: Optional[JLPTLevel] = Field(default=None, index=True)
    freq_rank: Optional[int] = None         # JMdict frequency band, lower = more common
    example_jp: Optional[str] = None        # Example sentence (Japanese)
    example_en: Optional[str] = None        # Example sentence (English)
    example_ruby: Optional[str] = None      # example_jp with furigana (<ruby> HTML)
    # Extra decks besides the JLPT level, e.g. "business", "mine"
    tags: list[str] = Field(
        default_factory=list,
        sa_column=Column(ARRAY(Text), nullable=False, server_default="{}"),
    )
    # Search keys (core/text_normalize.search_key), filled by tools/seed.py
    word_key: Optional[str] = Field(default=None, index=True)      # indexes: migration 0008
    reading_key: Optional[str] = Field(default=None, index=True)


# ─── Response / request Pydantic models ────────────────────────────────────────

class SRSCardSummary(SQLModel):
    ease_factor: float
    interval_days: int
    reps: int
    due_date: str  # ISO date string


class VocabResponse(SQLModel):
    id: int
    word: str
    reading: str
    meaning: str
    part_of_speech: str
    jlpt_level: Optional[str]
    example_jp: Optional[str]
    example_en: Optional[str]
    example_ruby: Optional[str] = None
    tags: list[str] = []
    srs_state: Optional[SRSCardSummary] = None


class VocabPage(SQLModel):
    items: list[VocabResponse]
    total: int
    page: int
    page_size: int
