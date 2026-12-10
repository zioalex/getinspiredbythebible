"""add the ``suffering`` topic row (BITB-405)

Revision ID: r0011
Revises: r0010
Create Date: 2026-12-10 00:00:00.000000

Data-only migration, no DDL. ``chat.topics.TOPIC_KEYWORDS_BY_LANGUAGE`` gained a
``suffering`` topic; ``scripts/populate_verse_topics.py`` refuses to run while any topic in
the keyword map has no ``topics`` row, so the row has to exist before the deploy's
"Populate Verse Topics" step.

Lock / rewrite assessment (docs/MIGRATION_GUIDELINES.md):

* No DDL, so no ``ACCESS EXCLUSIVE`` lock and no table rewrite. One single-row ``INSERT``
  into ``topics`` (14 rows) takes ``ROW EXCLUSIVE``, which does not block reads or other
  writers; it is expected to take well under a millisecond (expected, not measured).
* ``lock_timeout`` (5s) and ``statement_timeout`` (60s) are ``SET LOCAL`` so they cannot
  leak into another session.
* Idempotent: ``ON CONFLICT (name) DO NOTHING`` (``topics.name`` is UNIQUE), so a re-run, or
  a database where ``scripts/migrations/004_add_topic_boosting_schema.sql`` already seeded
  the row, is left alone.
* Backward-compatible (Rule #7): the old app image ignores topic rows it does not know, and
  topic boosting is off by default, so deploy order does not matter.
* ``downgrade()`` deletes the row. ``verse_topics.topic_id`` is ``ON DELETE CASCADE``, so any
  verse tags for the topic go with it; they are derived data that
  ``scripts/populate_verse_topics.py`` regenerates, so nothing irreplaceable is lost.
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "r0011"
down_revision: str | None = "r0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _set_timeouts() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")


def upgrade() -> None:
    _set_timeouts()
    op.execute(
        "INSERT INTO topics (name, description) VALUES "
        "('suffering', 'Hardship, pain, trials, affliction, why God allows suffering') "
        "ON CONFLICT (name) DO NOTHING"
    )


def downgrade() -> None:
    _set_timeouts()
    op.execute("DELETE FROM topics WHERE name = 'suffering'")
