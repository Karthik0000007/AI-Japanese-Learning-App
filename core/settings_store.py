"""
core/settings_store.py — The learner's settings (meta table): read with defaults, validate.

Values are stored JSON-encoded. A key with no row reads as its default from
models/meta.py, so adding a setting needs no migration.
"""
from __future__ import annotations

import json
from typing import Any, Callable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.meta import META_DEFAULTS, Meta

JLPT_DECKS = ["N5", "N4", "N3", "N2", "N1"]
TAG_DECKS = ["business", "mine"]
ITEM_TYPES = ["vocab", "kanji", "grammar"]


def _one_of(*options: str) -> Callable[[Any], bool]:
    return lambda v: v in options


def _list_of(options: list[str]) -> Callable[[Any], bool]:
    return lambda v: isinstance(v, list) and len(v) > 0 and all(x in options for x in v)


# Every editable setting and the values it accepts
VALIDATORS: dict[str, Callable[[Any], bool]] = {
    "jlpt_focus": _one_of(*JLPT_DECKS),
    "new_cards_per_day": lambda v: isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 200,
    "language": _one_of("auto", "en", "ja"),
    "study_decks": _list_of(JLPT_DECKS + TAG_DECKS),
    "study_types": _list_of(ITEM_TYPES),
    "card_front": _one_of("kanji", "kanji+reading"),
    "answer_mode": _one_of("flip", "type", "listen"),
    "furigana": _one_of("always", "unknown", "off"),
    "ui_language": _one_of("en", "ja", "ja+en"),
}


def decode(raw: str | None) -> Any:
    try:
        return json.loads(raw) if raw is not None else None
    except (json.JSONDecodeError, TypeError):
        return raw


async def read_setting(db: AsyncSession, key: str) -> Any:
    """The stored value of a setting, or its default."""
    row = (await db.execute(select(Meta).where(Meta.key == key))).scalar_one_or_none()
    if row is not None:
        return decode(row.value)
    return decode(META_DEFAULTS.get(key))


async def read_all(db: AsyncSession) -> dict[str, Any]:
    """Every setting: defaults, overridden by what is stored."""
    values = {k: decode(v) for k, v in META_DEFAULTS.items()}
    for row in (await db.execute(select(Meta))).scalars():
        values[row.key] = decode(row.value)
    return values
