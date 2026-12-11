"""Grammar points, studied as SRS cards.

  grammar           one row per grammar point (data/grammar/*.json, seeded by tools/seed.py)
  itemtype enum     gains 'grammar', so srs_cards can point at a grammar row

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-10
"""
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0007"
down_revision: Union[str, None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "grammar",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("slug", sa.String(), nullable=False),
        sa.Column(
            "level",
            postgresql.ENUM("N5", "N4", "N3", "N2", "N1", name="jlptlevel", create_type=False),
            nullable=True,
        ),
        sa.Column("category", sa.String(), nullable=False, server_default="jlpt"),
        sa.Column("pattern", sa.String(), nullable=False),
        sa.Column("meaning_en", sa.String(), nullable=False),
        sa.Column("formation", sa.String(), nullable=False, server_default=""),
        sa.Column("nuance", sa.String(), nullable=False, server_default=""),
        sa.Column("style", sa.String(), nullable=False, server_default="neutral"),
        sa.Column("examples", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("freq_rank", sa.Integer(), nullable=True),
        sa.Column("pattern_key", sa.Text(), nullable=True),
    )
    op.create_index("ix_grammar_slug", "grammar", ["slug"], unique=True)
    op.create_index("ix_grammar_level", "grammar", ["level"])
    op.create_index("ix_grammar_category", "grammar", ["category"])

    # A new enum value cannot be used in the transaction that adds it, so add it on its own.
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE itemtype ADD VALUE IF NOT EXISTS 'grammar'")


def downgrade() -> None:
    # Postgres cannot drop one value from an enum: remove grammar cards and the table;
    # the unused 'grammar' enum value stays.
    op.execute(
        "DELETE FROM review_log WHERE card_id IN (SELECT id FROM srs_cards WHERE item_type = 'grammar')"
    )
    op.execute("DELETE FROM srs_cards WHERE item_type = 'grammar'")
    op.drop_index("ix_grammar_category", table_name="grammar")
    op.drop_index("ix_grammar_level", table_name="grammar")
    op.drop_index("ix_grammar_slug", table_name="grammar")
    op.drop_table("grammar")
