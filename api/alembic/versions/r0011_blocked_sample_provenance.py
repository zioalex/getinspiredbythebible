"""add safety-block provenance columns to blocked_message_samples (BITB-399)

Revision ID: r0011
Revises: r0010
Create Date: 2026-12-16 00:00:00.000000

Adds four nullable columns to ``blocked_message_samples`` so a blocked sample records which
safety layer refused it and can be joined to user feedback: ``decided_by`` (VARCHAR(40)),
``reason`` (VARCHAR(100)), ``violated_categories`` (JSONB, Llama Guard S-codes) and
``message_id`` (UUID, joins ``feedback.message_id``), plus an index on ``message_id``.

Lock / rewrite assessment (docs/MIGRATION_GUIDELINES.md):

* ``ADD COLUMN`` with no default and nullable is a catalog-only change in PostgreSQL 11+: no
  table rewrite, brief ``ACCESS EXCLUSIVE`` lock. ``lock_timeout`` stops it queueing behind a
  long transaction.
* The table is small (deduplicated by text hash, purged after 30 days), so the plain
  ``CREATE INDEX`` on the new, all-NULL column holds its ``SHARE`` lock for milliseconds;
  ``CONCURRENTLY`` is not needed.
* Backward-compatible (Rule #7, expand/contract): old app code neither reads nor writes the
  new columns, so migration vs. deploy order is safe. ``IF NOT EXISTS`` / ``IF EXISTS`` keep
  it idempotent.
* ``downgrade()`` drops the index, then the columns; the data is non-critical diagnostics.
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "r0011"
down_revision: str | None = "r0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '30s'")
    op.execute(
        "ALTER TABLE blocked_message_samples ADD COLUMN IF NOT EXISTS decided_by VARCHAR(40)"
    )
    op.execute("ALTER TABLE blocked_message_samples ADD COLUMN IF NOT EXISTS reason VARCHAR(100)")
    op.execute(
        "ALTER TABLE blocked_message_samples ADD COLUMN IF NOT EXISTS violated_categories JSONB"
    )
    op.execute("ALTER TABLE blocked_message_samples ADD COLUMN IF NOT EXISTS message_id UUID")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_blocked_message_samples_message_id "
        "ON blocked_message_samples (message_id)"
    )


def downgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '30s'")
    op.execute("DROP INDEX IF EXISTS ix_blocked_message_samples_message_id")
    op.execute("ALTER TABLE blocked_message_samples DROP COLUMN IF EXISTS message_id")
    op.execute("ALTER TABLE blocked_message_samples DROP COLUMN IF EXISTS violated_categories")
    op.execute("ALTER TABLE blocked_message_samples DROP COLUMN IF EXISTS reason")
    op.execute("ALTER TABLE blocked_message_samples DROP COLUMN IF EXISTS decided_by")
