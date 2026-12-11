"""Content columns for the real JLPT N5–N1 data and Japanese-aware search.

vocab
  freq_rank      JMdict frequency band (lower = more common): orders new cards
  example_ruby   the example sentence with furigana, as <ruby> HTML
  tags           free labels for decks other than JLPT levels ("business", "mine")
  word_key,      search keys: NFKC + katakana→hiragana + lower case
  reading_key    (core/text_normalize.search_key), so タベル / ﾀﾍﾞﾙ find 食べる
  jlpt_level     now nullable: dictionary-only and business words have no level

kanji
  reading_keys   on'yomi and kun'yomi as one hiragana string ("にち じつ ひ び か")
  meaning_text   the English meanings as one string, for ILIKE search

The keys are filled by tools/seed.py.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-10
"""
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("vocab", sa.Column("freq_rank", sa.Integer(), nullable=True))
    op.add_column("vocab", sa.Column("example_ruby", sa.Text(), nullable=True))
    op.add_column(
        "vocab",
        sa.Column("tags", postgresql.ARRAY(sa.Text()), nullable=False, server_default="{}"),
    )
    op.add_column("vocab", sa.Column("word_key", sa.Text(), nullable=True))
    op.add_column("vocab", sa.Column("reading_key", sa.Text(), nullable=True))
    op.alter_column("vocab", "jlpt_level", nullable=True)

    op.add_column("kanji", sa.Column("reading_keys", sa.Text(), nullable=True))
    op.add_column("kanji", sa.Column("meaning_text", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("kanji", "meaning_text")
    op.drop_column("kanji", "reading_keys")

    # Rows without a level cannot exist under the old schema; remove them with their cards
    # (srs_cards.item_id has no foreign key, so delete the dependants explicitly).
    op.execute(
        """
        DELETE FROM review_log WHERE card_id IN (
            SELECT c.id FROM srs_cards c JOIN vocab v ON c.item_type = 'vocab' AND c.item_id = v.id
            WHERE v.jlpt_level IS NULL)
        """
    )
    op.execute(
        "DELETE FROM srs_cards c USING vocab v "
        "WHERE c.item_type = 'vocab' AND c.item_id = v.id AND v.jlpt_level IS NULL"
    )
    op.execute("DELETE FROM vocab WHERE jlpt_level IS NULL")
    op.alter_column("vocab", "jlpt_level", nullable=False)
    op.drop_column("vocab", "reading_key")
    op.drop_column("vocab", "word_key")
    op.drop_column("vocab", "tags")
    op.drop_column("vocab", "example_ruby")
    op.drop_column("vocab", "freq_rank")
