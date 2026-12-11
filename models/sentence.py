"""models/sentence.py — Sentences the learner saves to study ("sentence mining").

A sentence comes from a tutor reply, an example sentence or the lookup popup
("＋ My deck"). It belongs to the "mine" deck and is studied as a flip card:
the sentence on the front; furigana, meaning and audio on the back.
"""
from datetime import datetime
from typing import Optional

from sqlmodel import Field, SQLModel

from core import clock


class Sentence(SQLModel, table=True):
    __tablename__ = "sentences"

    id: Optional[int] = Field(default=None, primary_key=True)
    jp: str = Field(unique=True, index=True)        # 会議の資料を読みました。
    ruby: Optional[str] = None                       # jp with furigana (<ruby> HTML), made on save
    en: str = ""                                     # meaning, when the source had one
    source: str = "manual"                           # tutor | example | lookup | manual
    created_at: datetime = Field(default_factory=lambda: clock.now_utc())
