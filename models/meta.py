"""models/meta.py — Flat key-value store for user configuration / app state."""
from sqlmodel import Field, SQLModel


class Meta(SQLModel, table=True):
    """
    Generic key-value table.  Values are stored as JSON-serialized strings.
    The seed script inserts sensible defaults; the /api/settings endpoints
    read and write this table at runtime.
    """

    __tablename__ = "meta"

    key: str = Field(primary_key=True)
    value: str  # JSON-encoded; parse in application layer


# Default meta rows written by tools/seed.py (and migration 0003). A missing row
# reads as its default (core/settings_store.py), so new keys need no migration.
META_DEFAULTS: dict[str, str] = {
    "jlpt_focus": '"N5"',
    "new_cards_per_day": "20",
    "db_version": '"jlpt-db-v1.0.0"',
    "language": '"auto"',  # auto-detect based on content
    # Study: where new cards come from. Decks are JLPT levels ("N3") or tags ("business").
    "study_decks": '["N5"]',
    "study_types": '["vocab", "kanji", "grammar"]',
    # Flashcards: front shows the word alone ("kanji") or with its reading ("kanji+reading");
    # answer by flipping the card ("flip") or by typing the reading ("type").
    "card_front": '"kanji"',
    "answer_mode": '"flip"',
    # Furigana over example sentences: "always", "unknown" (kanji above your level only) or "off"
    "furigana": '"always"',
    # Interface language: "en", "ja", or "ja+en" (Japanese with English hints)
    "ui_language": '"en"',
}
