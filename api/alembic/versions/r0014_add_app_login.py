"""add voxquieta_app, the least-privilege login for the running app (BITB-481)

Revision ID: r0014
Revises: r0012
Create Date: 2026-12-27 00:00:00.000000

The running app connected as the Postgres administrator. This revision creates
``voxquieta_app``: read-only on the scripture tables, and only the writes the app
really makes on the others. Migrations, seeding and backups keep the
administrator login.

Numbering: ``r0013`` is claimed by open PR #1522. Whichever of the two merges
second must re-point its ``down_revision`` so the chain has a single head, and
``loose_quote_mismatch_daily`` (its new table, upserted by the app) then needs
``SELECT, INSERT, UPDATE`` plus its entry in the test and in ``docs/SECURITY.md``.

The role is created with **no password**, so it cannot log in until an operator
sets one (``docs/SECURITY.md``, "Database logins"). Until the
``TF_VAR_DB_APP_PASSWORD`` secret is set, the app keeps using the administrator.

There is deliberately no ``ALTER DEFAULT PRIVILEGES`` and no ``ON ALL TABLES``:
a new table gets its grant in the migration that creates it
(``api/tests/test_app_db_login.py`` fails otherwise).

Tables created by the legacy chain (``scripts/migrations/``: ``verse_topics``,
``sessions``, ``rate_limit_*``) do not exist in an Alembic-only database, so every
grant is guarded with ``to_regclass``. The deploy pipeline runs the legacy chain
before ``alembic upgrade head``, so they exist in production.

Every statement is idempotent. If grants are lost (a restore with ``--no-acl``),
replay them with ``alembic upgrade r0012:r0014 --sql | psql``.

Lock level: ``GRANT``/``REVOKE`` update catalog rows only and do not lock table
data; constant time at any scale.
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "r0014"
down_revision: str | None = "r0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROLE_NAME = "voxquieta_app"

_READ = "SELECT"
_ALL_DML = "SELECT, INSERT, UPDATE, DELETE"
_UPSERT = "SELECT, INSERT, UPDATE"

GRANTS: dict[str, str] = {
    "verses": _READ,
    "books": _READ,
    "passages": _READ,
    "topics": _READ,
    "verse_tsv": _READ,
    "verse_topics": _READ,
    "translations": _READ,
    "chapters": _READ,
    "feedback": _ALL_DML,
    "contact_submissions": "SELECT, INSERT, DELETE",
    "blocked_message_samples": _ALL_DML,
    "retrieval_miss_samples": _ALL_DML,
    "tts_event_daily": _UPSERT,
    "sessions": _UPSERT,
    "rate_limit_hits": "SELECT, INSERT",
    "rate_limit_sessions": _UPSERT,
}

# Tables whose ``id`` comes from a sequence the app must be able to advance.
SEQUENCE_TABLES: tuple[str, ...] = (
    "feedback",
    "contact_submissions",
    "blocked_message_samples",
    "retrieval_miss_samples",
    "sessions",
    "rate_limit_hits",
)


def _set_timeouts() -> None:
    """Bound this migration from inside the database (BITB-100 rule)."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '10min'")


def _change_privileges(action: str) -> None:
    """GRANT or REVOKE everything in ``GRANTS`` / ``SEQUENCE_TABLES``."""
    direction = "TO" if action == "GRANT" else "FROM"
    for table, privileges in GRANTS.items():
        sequence_sql = ""
        if table in SEQUENCE_TABLES:
            sequence_sql = f"""
                    seq := pg_get_serial_sequence('public.{table}', 'id');
                    IF seq IS NOT NULL THEN
                        EXECUTE '{action} USAGE ON SEQUENCE ' || seq || ' {direction} {ROLE_NAME}';
                    END IF;"""
        op.execute(f"""
            DO $$
            DECLARE
                seq text;
            BEGIN
                IF to_regclass('public.{table}') IS NOT NULL
                   AND EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = '{ROLE_NAME}') THEN
                    {action} {privileges} ON TABLE public.{table} {direction} {ROLE_NAME};{sequence_sql}
                END IF;
            END
            $$
            """)


def upgrade() -> None:
    _set_timeouts()

    op.execute(f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = '{ROLE_NAME}') THEN
                CREATE ROLE {ROLE_NAME} LOGIN;
            END IF;
        END
        $$
        """)
    op.execute(f"""
        DO $$
        BEGIN
            EXECUTE 'GRANT CONNECT ON DATABASE ' || quote_ident(current_database())
                || ' TO {ROLE_NAME}';
        END
        $$
        """)
    op.execute(f"GRANT USAGE ON SCHEMA public TO {ROLE_NAME}")
    _change_privileges("GRANT")


def downgrade() -> None:
    """Drop the login. Never run this while the app connects with it."""
    _set_timeouts()

    # Every REVOKE is guarded on the role existing: a sibling database's
    # downgrade may already have dropped it (roles are cluster-wide).
    op.execute(f"""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = '{ROLE_NAME}') THEN
                EXECUTE 'REVOKE CONNECT ON DATABASE ' || quote_ident(current_database())
                    || ' FROM {ROLE_NAME}';
                EXECUTE 'REVOKE USAGE ON SCHEMA public FROM {ROLE_NAME}';
            END IF;
        END
        $$
        """)
    _change_privileges("REVOKE")
    # Roles are cluster-wide: DROP ROLE refuses while another database still
    # grants it something. Leaving the role in place is then correct.
    op.execute(f"""
        DO $$
        BEGIN
            DROP ROLE IF EXISTS {ROLE_NAME};
        EXCEPTION
            WHEN dependent_objects_still_exist THEN
                RAISE NOTICE '{ROLE_NAME} still has privileges on another database; leaving the role in place';
        END
        $$
        """)
