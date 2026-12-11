"""Sentences the learner saves ("sentence mining"), studied as SRS cards.

  sentences         one row per saved sentence: from a tutor reply, an example or the lookup popup
  itemtype enum     gains 'sentence', so srs_cards can point at a sentence row
  vocab indexes     on word_key and reading_key: the lookup popup matches them exactly,
                    and with the full dictionary (seed --dictionary) vocab has ~200,000 rows

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-11
"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0008"
down_revision: Union[str, None] = "0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "sentences",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("jp", sa.String(), nullable=False),
        sa.Column("ruby", sa.String(), nullable=True),
        sa.Column("en", sa.String(), nullable=False, server_default=""),
        sa.Column("source", sa.String(), nullable=False, server_default="manual"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    # Saving the same sentence twice keeps one row
    op.create_index("ix_sentences_jp", "sentences", ["jp"], unique=True)
    op.create_index("ix_vocab_word_key", "vocab", ["word_key"])
    op.create_index("ix_vocab_reading_key", "vocab", ["reading_key"])

    # A new enum value cannot be used in the transaction that adds it, so add it on its own.
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE itemtype ADD VALUE IF NOT EXISTS 'sentence'")


def downgrade() -> None:
    # Postgres cannot drop one value from an enum: remove sentence cards and the table;
    # the unused 'sentence' enum value stays.
    op.execute(
        "DELETE FROM review_log WHERE card_id IN (SELECT id FROM srs_cards WHERE item_type = 'sentence')"
    )
    op.execute("DELETE FROM srs_cards WHERE item_type = 'sentence'")
    op.drop_index("ix_vocab_reading_key", table_name="vocab")
    op.drop_index("ix_vocab_word_key", table_name="vocab")
    op.drop_index("ix_sentences_jp", table_name="sentences")
    op.drop_table("sentences")
