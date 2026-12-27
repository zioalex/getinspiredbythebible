"""add loose_quote_mismatch_daily aggregate table (BITB-502)

Revision ID: r0013
Revises: r0012
Create Date: 2026-12-26 00:00:00.000000

Creates ``loose_quote_mismatch_daily (day, language, book, reason, count)``, the daily count of
log-only verse-quote mismatches behind the weekly report's "Scripture quote mismatches" section.
The four dimension columns form the primary key so the writer can increment atomically with
``INSERT ... ON CONFLICT DO UPDATE``. All dimensions are bounded (supported language or
``other``, canonical book name, reason enum). No answer, quote or user text is stored.

Lock / rewrite assessment (docs/MIGRATION_GUIDELINES.md):

* ``CREATE TABLE`` on a brand-new table takes no lock on any existing table and rewrites
  nothing. It is catalog work only: sub-second at any scale. There is no foreign key, so no
  existing table (``verses`` etc.) is touched.
* The table starts empty; growth is bounded (days x 12 languages x 66 books x 2 reasons).
* Backward-compatible (Rule #7, expand/contract): nothing in the currently deployed app reads
  or writes this table. The new code tolerates the table being absent (the upsert is logged and
  swallowed; the weekly report shows the section as unavailable), so the order of migration vs.
  deploy is safe.
* ``lock_timeout`` is set so the statement can never queue behind a long transaction and stall
  other sessions; ``IF NOT EXISTS`` / ``IF EXISTS`` keep it idempotent.
* ``downgrade()`` drops the table; the data is a non-critical telemetry aggregate.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "r0013"
down_revision: str | None = "r0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _set_timeouts() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '30s'")


def upgrade() -> None:
    _set_timeouts()
    op.create_table(
        "loose_quote_mismatch_daily",
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("language", sa.String(length=8), nullable=False),
        sa.Column("book", sa.String(length=32), nullable=False),
        sa.Column("reason", sa.String(length=16), nullable=False),
        sa.Column("count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.PrimaryKeyConstraint(
            "day", "language", "book", "reason", name="loose_quote_mismatch_daily_pkey"
        ),
        if_not_exists=True,
    )


def downgrade() -> None:
    _set_timeouts()
    op.drop_table("loose_quote_mismatch_daily", if_exists=True)
