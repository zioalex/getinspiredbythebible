# Migration Best Practices & Guidelines

**Version:** 1.3
**Last Updated:** 2026-08-25
**Owner:** Product & Engineering Team

---

> ## 🔔 BITB-004: Alembic is now the current system for new schema changes
>
> **`api/alembic/`** (Alembic, run from `api/`) is the current system for **all
> new** schema changes. `scripts/migrations/` (this document's original
> subject) is **frozen as historical record** — its files are not deleted,
> renamed, or edited, and it is not backfilled into Alembic. New tables or
> columns go through an Alembic revision from now on. See
> `api/alembic/README.md` for the day-to-day workflow and
> "Long-Term Solution: Alembic" below for the full story, including the
> **prod adoption runbook note** (this PR does not touch production).
>
> The manual-migration guidance below this banner still applies to everything
> already in `scripts/migrations/` and is kept for historical reference; it is
> not the guidance for new work.

---

## Overview

This document provides guidelines for creating database migrations in the "Get Inspired by the Bible" project. Following these practices ensures migrations run reliably in all environments (local dev, CI/CD, Azure production).

---

## Quick Start: Migration Template

Use this template for all new migrations:

```python
#!/usr/bin/env python3
"""
Database migration: [Brief description]

Purpose:
- [What this migration does]
- [Why it's needed]

Run with: python scripts/migrations/XXX_migration_name.py
"""

import asyncio
import os
import sys

import asyncpg

# Add project paths
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "api"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))

from config import settings  # noqa: E402
from utils import get_migration_connection_params  # noqa: E402


async def run_migration():
    """Execute the migration."""
    print("=" * 60)
    print("Migration: XXX_migration_name")
    print("=" * 60)

    # IMPORTANT: Use helper function for SSL-aware connection
    clean_url, conn_kwargs = get_migration_connection_params(settings.database_url)

    print("Connecting to database...")
    conn = await asyncpg.connect(clean_url, **conn_kwargs)

    try:
        # Check if migration already applied (idempotency)
        print("Checking if migration already applied...")
        already_applied = await conn.fetchval("""
            -- Example: Check if table/column exists
            SELECT EXISTS (
                SELECT 1 FROM information_schema.tables
                WHERE table_name = 'your_table'
            );
        """)

        if already_applied:
            print("✅ Migration already applied — skipping")
            return

        # Begin transaction
        print("Starting transaction...")
        async with conn.transaction():
            # Your migration SQL here
            print("Creating table...")
            await conn.execute("""
                CREATE TABLE your_table (
                    id SERIAL PRIMARY KEY,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
                    -- Add your columns
                );
            """)

            print("Creating indexes...")
            await conn.execute("""
                CREATE INDEX idx_your_index ON your_table(column_name);
            """)

            # Add more operations as needed

        print("✅ Migration completed successfully")

    except Exception as e:
        print(f"❌ Migration failed: {e}")
        raise

    finally:
        await conn.close()
        print("Database connection closed")


if __name__ == "__main__":
    print(f"Python version: {sys.version}")
    print(f"Database URL: {settings.database_url[:30]}...")  # Don't print full URL with password

    asyncio.run(run_migration())
```

---

## Critical Rules

### 🔴 Rule #1: NEVER Pass SSL Parameters in Connection URL

**❌ WRONG:**

```python
database_url = "postgresql://user:pass@host/db?ssl=verify-full" # pragma: allowlist secret
conn = await asyncpg.connect(database_url)  # ❌ WILL FAIL
```

**✅ CORRECT:**

```python
from utils import get_migration_connection_params

clean_url, conn_kwargs = get_migration_connection_params(settings.database_url)
conn = await asyncpg.connect(clean_url, **conn_kwargs)  # ✅ Works in all envs
```

**Why?** asyncpg doesn't accept SSL configuration as URL query parameters. SSL must be passed via the `ssl` connection argument.

**Background:** See `api/scripture/database.py` for the backend implementation that inspired this pattern.

---

### 🟡 Rule #2: Always Make Migrations Idempotent

Migrations should be safe to run multiple times without causing errors.

**✅ Use these patterns:**

```python
# For table creation
CREATE TABLE IF NOT EXISTS ...

# For column addition
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name='your_table' AND column_name='new_column'
    ) THEN
        ALTER TABLE your_table ADD COLUMN new_column TEXT;
    END IF;
END
$$;

# For constraint changes
DO $$
BEGIN
    -- Drop old constraint if exists
    ALTER TABLE your_table DROP CONSTRAINT IF EXISTS old_constraint_name;

    -- Add new constraint
    ALTER TABLE your_table ADD CONSTRAINT new_constraint_name
        CHECK (column IN ('value1', 'value2', 'value3'));
END
$$;
```

**Why?** If a migration fails partway through, you can re-run it safely after fixing the issue.

---

### 🟡 Rule #3: Use Transactions for Multi-Step Migrations

**✅ CORRECT:**

```python
async with conn.transaction():
    await conn.execute("CREATE TABLE ...")
    await conn.execute("CREATE INDEX ...")
    await conn.execute("INSERT INTO ...")
```

**Why?** If any step fails, all changes are rolled back. The database stays in a consistent state.

---

### 🟢 Rule #4: Check Migration State Before Running

Always check if the migration has already been applied:

```python
# Check if table exists
table_exists = await conn.fetchval("""
    SELECT EXISTS (
        SELECT 1 FROM information_schema.tables
        WHERE table_name = 'your_table'
    );
""")

if table_exists:
    print("✅ Migration already applied — skipping")
    return

# Check if column exists
column_exists = await conn.fetchval("""
    SELECT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name='your_table' AND column_name='new_column'
    );
""")

# Check if constraint exists
constraint_exists = await conn.fetchval("""
    SELECT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'your_constraint_name'
    );
""")
```

---

### 🟢 Rule #5: Use Clear, Verbose Logging

```python
print("=" * 60)
print("Migration: 003_add_user_preferences")
print("=" * 60)
print("Connecting to database...")
print("Checking if migration already applied...")
print("Creating user_preferences table...")
print("Adding indexes...")
print("✅ Migration completed successfully")
```

**Why?** Makes it easy to debug failures in CI/CD logs.

---

### 🟢 Rule #6: Name Migrations with Sequential Numbers

**Format:** `XXX_descriptive_name.py`

**Examples:**

- `001_add_feedback_tables.py`
- `002_add_spiritual_contact_subject.py`
- `003_tune_postgresql_config.sql`
- `004_add_user_preferences.py`

**Why?** Makes it obvious which order migrations should run in.

---

### 🔴 Rule #7: Migrations Must Be Backward-Compatible With the Running App (Expand/Contract)

**Why this rule exists:** as of BITB-097, [`run-migrations` runs *before*
`deploy`](../.github/workflows/azure-deploy.yml) — not after it. For the
duration of the deploy, the **old** application code (still serving traffic)
runs against the **new** schema (already migrated). That ordering is what
lets a bad migration be caught and rolled back before any new code ever
depends on it, but it is only safe if every migration is compatible with
the app version that is *currently deployed*, not just the one about to be.

**Rule:** classify every migration before you write it.

- **Additive changes are safe to ship in a single migration + deploy.** New
  tables, new nullable columns (or columns with a server-side `DEFAULT`), and
  new indexes don't change how existing columns/tables behave, so the old
  app code simply ignores them.
- **Renames, drops, and type changes are NOT safe in one step.** The old app
  code still reads/writes the old shape; migrating it out from under a
  running process breaks every request until the new app code deploys —
  exactly the failure mode this rule exists to prevent. These must be split
  across **two separate deploys** using the expand/contract pattern:
  1. **Expand** (deploy 1): add the new shape *alongside* the old one. The
     migration only adds; it never removes. If code needs to move data or
     serve both shapes, it dual-writes (and dual-reads, if necessary) so
     either app version works against the post-migration schema.
  2. **Contract** (deploy 2, later — once you're sure no running instance of
     the old code is still in flight): a second migration removes the old
     shape now that nothing references it.

**❌ WRONG — a column rename in one migration:**

```python
# Single migration, single deploy:
op.alter_column("verses", "txt", new_column_name="text")
```

The old app code (still running while this migration applies, and for the
rest of the deploy) selects/inserts `txt`. The moment this migration
commits, every one of those queries starts failing — the same shape of
outage BITB-096 traced back to, just from a rename instead of a broken
`ALTER TABLE`.

**✅ CORRECT — split into expand, then contract:**

```python
# Migration N (deploy 1 — "expand"): add the new column, backfill, dual-write.
# Old app code (reads/writes `txt`) and new app code (reads/writes `text`)
# both work against this schema.
op.add_column("verses", sa.Column("text", sa.Text(), nullable=True))
op.execute("UPDATE verses SET text = txt")
# App code deployed alongside this migration writes both `txt` and `text`
# until the contract migration ships.

# Migration N+1 (deploy 2, later — "contract"): only once no deployed app
# version still references `txt`.
op.drop_column("verses", "txt")
```

**Why?** The ordering fix in BITB-097 (migrate first, deploy second) removes
one outage mode — new code running before its migration exists — but
introduces this one in its place if ignored. Expand/contract is what makes
migrating first actually safe rather than just moving the risk around.
Shape is only half of it: see "Locking & scale" below for what a migration
is allowed to cost and what it must never do from CI.

---

## Locking & scale (Alembic revisions)

This section comes out of the [2026-08-17 tsvector migration outage
retrospective](RETROSPECTIVES/2026-08-17-tsvector-migration-outage.md): a
revision whose docstring claimed "low single-digit seconds — measured" took
production down for 45 minutes. That number was real — it was just measured
on a dev-stack `verses` table roughly 40x narrower than production (no
1536-dimension embedding column) on unthrottled hardware. Rule #7 above
governs a revision's *shape* (is it compatible with the app version already
running); this section governs its *cost* (what it is allowed to do to a
production-sized table). Both apply to every revision under
`api/alembic/versions/`.

### State the lock level and the duration at production scale — or say "unknown"

Every revision's module docstring must name the lock level and the expected
duration for each statement that touches an existing table, measured **at
production scale** (≥400,000 rows on `verses`, a real 1536-dimension
embedding column present, comparable hardware) — not a dev-stack table, not
CI fixtures, not reasoning about what Postgres "should" do. "Unknown" is an
acceptable, reviewable answer; a confident wrong number is what caused the
outage. `r0004_add_verse_tsv_side_table.py` is the example to match for the
right level of detail — it states the lock level and duration for every
statement in `upgrade()`, including why the empty-table case is safe.

### Table-rewriting DDL is banned from the CI pipeline

None of the following may run through the normal `alembic upgrade head` path
against `verses`, `passages`, or `verse_tsv`:

- `ADD COLUMN ... GENERATED ALWAYS AS (...) STORED` — always rewrites the
  table; there is no concurrent form.
- Any `ALTER COLUMN ... TYPE ...`.
- `CLUSTER`, `VACUUM FULL`, or `REINDEX` without `CONCURRENTLY`.
- Plain `DROP INDEX` / `CREATE INDEX` on a hot table (`verses`, `passages`,
  `verse_tsv`) — use `CONCURRENTLY` inside `op.get_context().autocommit_block()`
  instead (see `api/alembic/README.md`).

The ban is on the **lock type**, not the expected duration: a *queued*
`ACCESS EXCLUSIVE` request blocks every reader behind it even before it is
granted, so a DDL statement someone expects to be "fast" can still take the
site down while it waits for the lock.

If a rewrite is genuinely unavoidable, it does not go in an Alembic revision
— it goes through this manual, off-peak procedure instead:

1. Scale the database compute up first. The outage rewrite was still running
   after 33 minutes on 2 vCPUs.
2. Take a backup per
   [`docs/HOW-TO-BACKUP-RESTORE-DATABASE.md`](HOW-TO-BACKUP-RESTORE-DATABASE.md).
3. Run it off-peak, by hand, from `tmux` or another session that survives a
   disconnect — never from a CI runner. `timeout-minutes` kills the client,
   not the server-side DDL, which keeps holding its lock working toward a
   `COMMIT` that can never arrive.
4. Set `SET lock_timeout = '5s'; SET statement_timeout = '<budget>';` in the
   session before running the DDL.
5. Watch it via `pg_stat_activity` from a second session. If it needs to be
   stopped, `pg_cancel_backend()` first, then `pg_terminate_backend()` if
   that doesn't work.
6. Expect storage auto-grow that Azure will not let you shrink back.
   Confirm `storage_mb` is in Terraform's `ignore_changes` before you start.

### Every revision sets its own server-side timeouts

Every revision's `upgrade()` sets its own lock and statement timeouts, the
way `r0004` does:

```python
def _set_timeouts() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '10min'")


def upgrade() -> None:
    _set_timeouts()
    ...
```

`SET LOCAL` scopes to Alembic's own transaction only — it cannot leak into
any other session.

BITB-097 separately sets connection-level timeouts
(`get_migration_server_settings()` in `api/scripture/database.py`, wired
into `env.py` and `scripts/migrations/utils.py`). That is a **floor, not a
substitute** for the per-revision `SET LOCAL`:

- The online-only `env.py` path is what carries those connection settings.
  `alembic upgrade --sql` or a hand-run `psql` migration gets none of them.
- A session GUC is a default a statement can outlive; `SET LOCAL` is what
  actually applies at DDL time, inside the migration's own transaction.
- Writing the line forces the revision's author to actually pick a budget
  instead of inheriting whatever the role happens to default to.

`api/tests/test_alembic_migrations.py` enforces this mechanically: every new
revision's `upgrade()` must reach a `lock_timeout` call.

### A new table needs its grants in the same revision (BITB-481)

The running app connects as `voxquieta_app`, which gets nothing on a new table by default (there
is deliberately no `ALTER DEFAULT PRIVILEGES`). The revision that creates a table must:

- `GRANT` exactly the privileges the app uses on it (none if the app never touches it);
- `GRANT USAGE ON SEQUENCE` for its `id` sequence if the app inserts into it;
- add the table (and sequence) to `EXPECTED` / `EXPECTED_SEQUENCES` in
  `api/tests/test_app_db_login.py`, which fails on any unlisted table.

```python
op.execute("GRANT SELECT, INSERT ON TABLE public.new_table TO voxquieta_app")
op.execute("GRANT USAGE ON SEQUENCE public.new_table_id_seq TO voxquieta_app")
```

### New code and old schema must both work — keep schema off the hot ORM models

This is a corollary of Rule #7. `text_tsv` being added directly to the
`Verse` model meant `select(Verse)` emitted the column on every verse read —
so the new app image couldn't serve a single verse until the migration
finished. A 33-minute migration became a total outage because of one ORM
attribute.

The default pattern instead: put migration-dependent schema in a separate
model/table (the `VerseTsv` pattern), with no `relationship()` back onto the
hot model, and read it explicitly only where it's actually wanted. That way
deploy order stops mattering — either app version works against either side
of the migration.

### `CAST(x AS t)` in raw SQL, never `::`

**❌ WRONG:**

```python
op.execute("SELECT '' ::tsvector")
```

**✅ CORRECT:**

```python
op.execute("SELECT CAST('' AS tsvector)")
```

**Why?** `::` reads as a bind-parameter name to SQLAlchemy's `text()` and to
asyncpg, and trips the asyncpg bind guard that was added after an earlier
production breakage. `api/scripture/repository.py` already uses `CAST(...)`
throughout raw SQL — match it.

---

## Common Patterns

### Pattern: Add a New Table

```python
print("Creating new table...")
await conn.execute("""
    CREATE TABLE IF NOT EXISTS new_table (
        id SERIAL PRIMARY KEY,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
        updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
        name VARCHAR(255) NOT NULL,
        description TEXT,
        metadata JSONB DEFAULT '{}'::jsonb
    );
""")

print("Adding indexes...")
await conn.execute("""
    CREATE INDEX IF NOT EXISTS idx_new_table_name
    ON new_table(name);
""")

await conn.execute("""
    CREATE INDEX IF NOT EXISTS idx_new_table_created
    ON new_table(created_at DESC);
""")
```

---

### Pattern: Add a Column to Existing Table

```python
print("Adding new column...")
await conn.execute("""
    DO $$
    BEGIN
        IF NOT EXISTS (
            SELECT 1 FROM information_schema.columns
            WHERE table_name='existing_table' AND column_name='new_column'
        ) THEN
            ALTER TABLE existing_table
            ADD COLUMN new_column TEXT DEFAULT 'default_value';
        END IF;
    END
    $$;
""")
```

---

### Pattern: Modify a CHECK Constraint

```python
print("Updating CHECK constraint...")

# Check current constraint
current_constraint = await conn.fetchval("""
    SELECT pg_get_constraintdef(oid)
    FROM pg_constraint
    WHERE conrelid = 'your_table'::regclass
      AND contype = 'c'
      AND conname LIKE '%column_name%';
""")

print(f"Current constraint: {current_constraint}")

# Drop old constraint
await conn.execute("""
    ALTER TABLE your_table
    DROP CONSTRAINT IF EXISTS your_table_column_name_check;
""")

# Add new constraint
await conn.execute("""
    ALTER TABLE your_table
    ADD CONSTRAINT your_table_column_name_check
    CHECK (column_name IN ('value1', 'value2', 'value3', 'new_value'));
""")

# Verify new constraint
new_constraint = await conn.fetchval("""
    SELECT pg_get_constraintdef(oid)
    FROM pg_constraint
    WHERE conrelid = 'your_table'::regclass
      AND contype = 'c'
      AND conname = 'your_table_column_name_check';
""")

print(f"New constraint: {new_constraint}")
```

---

### Pattern: Create a pgvector Index

```python
print("Creating HNSW index for vector search...")
await conn.execute("""
    CREATE INDEX IF NOT EXISTS idx_passages_embedding_hnsw
    ON passages
    USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);
""")

print("Analyzing table for query planner...")
await conn.execute("ANALYZE passages;")
```

---

## Testing Your Migration

### Current Alembic migrations

New schema changes are managed by Alembic. Run the committed migration test
from the repository root against a local PostgreSQL instance:

```bash
export DATABASE_URL="postgresql://user:pass@localhost:5432/bible_db" # pragma: allowlist secret
python -m pytest api/tests/test_alembic_migrations.py -q
```

The test creates a throwaway database, runs `upgrade head`, `downgrade base`,
and `upgrade head` again, and also verifies `alembic check`. It skips when
PostgreSQL is unreachable or the role cannot create databases. The same flow
is available through `make alembic-roundtrip`, but it mutates the database in
`DATABASE_URL` and must only use a local/CI database. See
[`api/tests/test_alembic_migrations.py`](../api/tests/test_alembic_migrations.py)
and [`api/alembic/README.md`](../api/alembic/README.md).

### Legacy scripts (historical only)

The following steps apply only to existing scripts under `scripts/migrations/`.
Do not use them for new schema changes; those must use the Alembic workflow
above.

#### Step 1: Test Locally (No SSL)

```bash
# Set local database URL (no SSL)
export DATABASE_URL="postgresql://user:pass@localhost:5432/bible_db" # pragma: allowlist secret

# Run migration
python scripts/migrations/XXX_your_migration.py

# Verify results
psql $DATABASE_URL -c "\d+ your_table"
```

---

#### Step 2: Test Idempotency

```bash
# Run migration again — should skip gracefully
python scripts/migrations/XXX_your_migration.py

# Should print: "✅ Migration already applied — skipping"
```

---

#### Step 3: Test in CI/CD

```bash
# Push to a feature branch
git checkout -b feat/your-migration
git add scripts/migrations/XXX_your_migration.py
git commit -m "feat(db): add migration for [description]"
git push origin feat/your-migration

# Create PR
gh pr create --title "Add migration: [description]"

# Workflow will run migrations automatically if:
# - Migration scripts changed
# - Pushing to main (after PR merge)
```

---

#### Step 4: Test in Production (Manual Trigger)

```bash
# After PR merges, manually trigger if needed
gh workflow run azure-deploy.yml --ref main \
  -f action=deploy \
  -f skip_build=true \
  -f skip_database_seed=true

# Check workflow logs
gh run list --workflow=azure-deploy.yml --limit=1
gh run view <RUN_ID> --log

# Verify in production DB
az postgres flexible-server connect \
  --name <db-name> \
  --admin-user <user> \
  --database bible_db

# Or via psql
psql $AZURE_DATABASE_URL -c "SELECT * FROM your_table LIMIT 5;"
```

---

## Troubleshooting

### Issue: "parameter 'ssl' cannot be changed now"

**Cause:** You're passing SSL parameters in the connection URL.

**Fix:** Use the `get_migration_connection_params()` helper:

```python
from utils import get_migration_connection_params

clean_url, conn_kwargs = get_migration_connection_params(settings.database_url)
conn = await asyncpg.connect(clean_url, **conn_kwargs)
```

---

### Issue: "relation 'table_name' does not exist"

**Cause:** Migration depends on another migration that hasn't run yet.

**Fix:**

1. Check migration order (run by numeric prefix: 001, 002, 003...)
2. Add dependency check at start of migration:

```python
table_exists = await conn.fetchval("""
    SELECT EXISTS (
        SELECT 1 FROM information_schema.tables
        WHERE table_name = 'dependent_table'
    );
""")

if not table_exists:
    print("❌ Dependency not met: run migration XXX first")
    return
```

---

### Issue: "duplicate key value violates unique constraint"

**Cause:** Migration is not idempotent and is trying to insert data that already exists.

**Fix:** Use `INSERT ... ON CONFLICT DO NOTHING`:

```python
await conn.execute("""
    INSERT INTO your_table (id, name, value)
    VALUES (1, 'config_key', 'config_value')
    ON CONFLICT (id) DO NOTHING;
""")
```

---

### Issue: Migration takes too long / times out

**Cause:** Large table operations (e.g., adding index on millions of rows).

**Fix:** Use `CONCURRENTLY` for index creation:

```python
# Note: Can't run inside a transaction block
print("Creating index (this may take a while)...")
await conn.execute("""
    CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_large_table
    ON large_table(column_name);
""")
```

For `CONCURRENTLY`, don't wrap in `async with conn.transaction()`.

---

## File Structure

```
scripts/
└── migrations/
    ├── utils.py                           # Helper functions (SSL handling)
    ├── 001_add_feedback_tables.py         # Migration 1
    ├── 002_add_spiritual_contact_subject.py # Migration 2
    ├── 003_tune_postgresql_config.sql     # SQL-only migration
    └── XXX_your_new_migration.py          # Your migration
```

---

## Helper Functions Reference

### `get_migration_connection_params(database_url: str)`

Located in `scripts/migrations/utils.py`

**Purpose:** Parse database URL and extract SSL parameters for asyncpg-compatible connection.

**Usage:**

```python
from utils import get_migration_connection_params

clean_url, conn_kwargs = get_migration_connection_params(settings.database_url)
conn = await asyncpg.connect(clean_url, **conn_kwargs)
```

**What it does:**

1. Strips `?ssl=<mode>` or `?sslmode=<mode>` from URL (`require`, `verify-ca`, `verify-full`)
2. Creates SSL context when required
3. Returns clean URL + connection kwargs dict

**Handles:**

- Local dev (no SSL)
- Azure production (SSL required)
- Both `postgresql://` and `postgresql+asyncpg://` schemes

---

## CI/CD Integration

### When Migrations Run Automatically

The `run-migrations` job runs before `deploy` on every deploy from `main` (after the tests passed)
and on every manual `action=deploy` (BITB-465):

- `alembic upgrade head` always runs; it is a no-op on a current database. The job fails if the
  database does not end at the head revision, and `deploy` does not start unless the job succeeded.
- The frozen legacy runner (`scripts/migrations/`) runs only when those paths changed, or on a
  manual deploy.

"Changed" means changed since the last successful deploy from `main` (`scripts/deploy_base.py`),
not since the previous commit, so cancelled runs lose nothing. The same applies to image builds
and verse seeding.

### Manual Trigger

```bash
gh workflow run azure-deploy.yml --ref main \
  -f action=deploy \
  -f skip_build=true \
  -f skip_database_seed=true
```

### Workflow File

See `.github/workflows/azure-deploy.yml` → `run-migrations` job

---

## Migration Checklist

Before creating a PR with your migration:

- [ ] Used the migration template
- [ ] Imported and used `get_migration_connection_params()` for connection
- [ ] Made migration idempotent (safe to run multiple times)
- [ ] Used transactions for multi-step operations
- [ ] Added clear logging messages
- [ ] Tested locally (with and without SSL)
- [ ] Tested idempotency (ran migration twice)
- [ ] Documented what the migration does (docstring)
- [ ] Named file with sequential number: `XXX_description.py`
- [ ] Committed to feature branch, not main

---

## Long-Term Solution: Alembic

**Status (BITB-004): done.** Alembic is installed and configured under
`api/alembic/`, with a baseline migration (`r0001_baseline_schema.py`)
generated from the current SQLAlchemy models. It runs from `api/` — see
`api/alembic/README.md` for the exact commands.

### Workflow: revision → review → upgrade → downgrade

```bash
cd api

# 1. Change a model in scripture/models.py or feedback/models.py, then
#    generate a revision from the diff against a local database.
export DATABASE_URL="postgresql://bible:bible123@localhost:5432/bibledb" # pragma: allowlist secret
alembic revision --autogenerate -m "add some_column to verses"

# 2. Review the generated file under api/alembic/versions/ by hand.
#    Autogenerate is a starting point, not a final answer -- check that
#    downgrade() is the true inverse of upgrade(), that any new pgvector
#    index/extension usage is correct, and that nothing unexpected (see the
#    include_name caveat below) got swept in.

# 3. Apply it locally.
alembic upgrade head

# 4. Prove the rollback actually works before opening a PR.
alembic downgrade -1
alembic upgrade head
```

CI (`.github/workflows/test_update.yml`, `alembic-migrations` job) runs this
same upgrade → check → downgrade base → upgrade head → history sequence
against its own ephemeral Postgres service on every PR touching `api/**`. It
never runs `--autogenerate` — only read-only `check` plus the
upgrade/downgrade cycle, so CI can never generate a migration, only validate
one that's already committed.

The unattended entry points for that sequence — `make alembic-roundtrip` and
`api/tests/test_alembic_migrations.py` — both fail closed on a non-local
`DATABASE_URL` host (allowlist: `localhost`, `127.0.0.1`, `postgres`, `db`;
override with `ALEMBIC_TEST_ALLOW_HOST=1`, checked against that exact value).
Since they run `downgrade base`, "point it at a local database" is enforced
rather than left to the operator. See `api/alembic/README.md`.

### The SSL rule carries forward unchanged

`api/alembic/env.py` reuses `scripture.database.get_async_database_url()` for
its connection URL — the exact same helper the app itself uses, which returns
`(url, connect_args)` with SSL configured via the asyncpg `ssl` connect
argument. The same caveat from Rule #1 above still applies: never put
`?ssl=verify-full`/`?sslmode=verify-full` in `DATABASE_URL` for an asyncpg-driven
tool. `env.py` does not re-derive SSL handling — do not add a second
implementation.

### The `include_name` allowlist caveat

Five tables — `sessions`, `verse_topics`, `rate_limit_hits`,
`rate_limit_sessions`, `schema_migrations` — were created by
`scripts/init.sql` / `scripts/migrations/` and have no SQLAlchemy ORM model.
`env.py` allowlists only the tables backed by `ScriptureBase.metadata` /
`FeedbackBase.metadata`, so these five are **invisible to Alembic by design**.
This is intentional scope-limiting, not a bug: without it, the first
`--autogenerate` would try to drop all five. A raw-SQL-created index (FTS GIN
indexes, per-translation partial HNSW indexes) is filtered the same way via
`include_object`. Adopting these tables into Alembic's metadata is explicitly
out of scope for BITB-004 and is not done anywhere in this change.

### `CREATE INDEX CONCURRENTLY` needs an autocommit block

Alembic wraps each migration in a transaction by default, but `CONCURRENTLY`
cannot run inside one. A future migration that needs it must open an
autocommit block explicitly:

```python
def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("CREATE INDEX CONCURRENTLY ...")
```

### Operator runbook: adopting Alembic against the existing prod database

The production database already has the full schema (built up over time by
`scripts/migrations/`). Alembic has never run against it, so there is no
`alembic_version` row — and `alembic upgrade head` against an unstamped prod
would replay the `r0001` baseline and fail on "relation already exists".

The deploy pipeline now runs `alembic upgrade head` (BITB-089, see the
`run-migrations` job below), so **the stamp must happen before the next deploy
that touches migrations**. The job fails closed with an explicit message if the
database has no `alembic_version` row, rather than producing a confusing DDL
error.

**Stage 1 — rehearse against a restored copy (the gate).** `r0001` was
autogenerated against a *local* database. Prove it matches production before
stamping anything.

Pick a copy to rehearse against — all three are throwaways, and the rehearsal
is identical on each:

| Copy                | Command                                          | Cost                     |
| ------------------- | ------------------------------------------------ | ------------------------ |
| Schema-only, local  | `make db-backup-schema` → `make db-restore-local` | Tiny dump, no data       |
| Full data, local    | `make db-backup` → `make db-restore-local`        | Large dump, local disk   |
| Azure PITR copy     | `make db-restore-new-server` ([Scenario E](HOW-TO-BACKUP-RESTORE-DATABASE.md#scenario-e--rehearse-in-azure-no-local-disk)) | A billable server, until you delete it |

**Schema-only is the default choice.** `alembic check` compares schema against
the ORM models and never reads a row, so the embeddings — which are what make
the dump enormous — contribute nothing to the answer. Reach for the Azure copy
when a full dump will not fit locally *and* you want real data volumes (timing
a migration, for instance).

Then run the rehearsal. It is wrapped as a target, because the ordering matters:

```bash
export DATABASE_URL="<the copy>"   # never production; the target refuses it
make db-rehearse-alembic
```

That is `alembic stamp r0001` (only when the copy has no `alembic_version` row),
then `alembic check`, then `alembic upgrade head`. **Stamp before check, not
check alone**: `check` runs autogenerate, and autogenerate refuses to compare
anything while the database is not at `head` — on an unstamped copy it fails
with `Target database is not up to date.` rather than telling you about drift.
Stamping the copy first also rehearses the exact command Stage 2 runs against
production.

By hand, the same sequence is:

```bash
cd api
export DATABASE_URL="postgresql://postgres:local@localhost:5433/bibledb" # pragma: allowlist secret — Scenario C defaults

alembic current          # empty: the restored copy carries prod's history, not Alembic's
alembic stamp r0001      # same one-time step as prod, rehearsed on a throwaway copy
alembic check            # the actual gate
alembic upgrade head     # must be a no-op
```

`check` is read-only — it emits no DDL. "No new upgrade operations detected."
means the baseline is truthful. Drift means prod genuinely differs from
`r0001`; reconcile it with a reviewed revision. **Do not stamp over a
mismatch** — stamping tells Alembic the difference does not exist, and the next
autogenerate will try to "fix" it.

Two false positives to expect on a local copy, neither of which is prod drift
(an Azure PITR copy has neither, since it inherits production's server
parameters and is reached with an explicit `DATABASE_URL`):

- **Embedding dimensions.** Prod runs `azure_openai` (1536); a local copy with
  default settings expects 1024. `compare_type=False` exists precisely so this
  does not surface — do not "fix" it by editing a model.
- **A dirty local `.env`.** `DATABASE_URL` exported on the command line wins,
  but other `api/.env` values still load. Check `EMBEDDING_*` before believing
  a surprising diff.

**Stage 2 — stamp production (one-time, manual, operator-run).** Take a backup
first (Scenario D), then:

```bash
cd api
DATABASE_URL="<prod-url>" alembic stamp r0001
```

`stamp` only writes a row to `alembic_version` marking `r0001` as already
applied — it executes **zero DDL** (it does not create or touch a single
table), because prod already has the equivalent schema from the manual
migrations. Verify with `alembic current` (reports `r0001`) and confirm
`alembic upgrade head` is a no-op.

**Run Alembic against production only from a checkout of `main`.** `alembic
current` resolves the revision id stored in the database against your *local*
`api/alembic/versions/` directory, so a stale branch fails with
`Can't locate revision identified by '<rev>'` even though production is
perfectly healthy — and `upgrade head` from a branch could target the wrong
head entirely. If you see that error, update your checkout before suspecting
the database.

**Then run `alembic check` against production.** It is read-only, emits no DDL,
and is the only thing that actually proves the stamp is honest — `current` merely
echoes the row you just wrote. A stamp applied to an unreconciled database looks
perfectly healthy to `current` and is caught instantly by `check`. Rollback, if ever needed, is
`DROP TABLE alembic_version`.

**Stage 3 — the pipeline (already wired).** `run-migrations` installs
`api/requirements.txt`, runs the legacy `scripts/migrations/` set, then
`cd api && alembic upgrade head`. Its path filter watches both
`scripts/migrations/**` and `api/alembic/versions/**`.

#### If `upgrade head` fails mid-deploy

Alembic runs each revision in a transaction, so a failed revision rolls itself
back and `alembic_version` still points at the last revision that succeeded —
the database is not left half-migrated (the exception is a revision using
`autocommit_block()` for `CREATE INDEX CONCURRENTLY`, which by definition
cannot roll back; check for a partially built `INVALID` index with
`\d+` and drop it before retrying).

1. The deploy job fails loudly; the app container has already been deployed.
   Decide first whether the new code can run against the *old* schema. If not,
   roll the container back to the previous image.
2. Read the job log for the failing revision id, then confirm the real state:
   `DATABASE_URL="<prod-url>" alembic current`.
3. Fix forward with a corrected revision where possible. `alembic downgrade -1`
   is available but only as good as the revision's `downgrade()` — review it
   before trusting it on production data.
4. If the schema needs to be restored wholesale, use
   [`HOW-TO-BACKUP-RESTORE-DATABASE.md`](HOW-TO-BACKUP-RESTORE-DATABASE.md).

#### SSL: why the URL says `sslmode`, not `ssl`

The deploy job builds `...?sslmode=verify-full` (BITB-099). asyncpg rejects **both** `ssl` and
`sslmode` as DSN parameters (`parameter 'ssl' cannot be changed now`), so they
must be stripped and converted to an SSL context before connecting.
`get_async_database_url()` (`api/scripture/database.py`) — which Alembic's
`env.py` uses — now strips both spellings, matching
`scripts/migrations/utils.py::get_migration_connection_params()`, which always
did. Covered by `api/tests/test_database_church_coverage.py::TestGetAsyncDatabaseUrl`.

---

## Questions?

**Need help with a migration?**

- Check this guide first
- Look at existing migrations in `scripts/migrations/` for examples
- Reference backend's `api/scripture/database.py` for SSL handling
- Ask in team chat or open an issue

**Found a better pattern?**

- Update this document
- Open a PR with improvements
- Share with the team

---

## References

- Backend SSL handling: `api/scripture/database.py` → `get_async_database_url()`
- Deploy CI workflow (legacy `scripts/migrations/` **and** `alembic upgrade head`):
  `.github/workflows/azure-deploy.yml` → `run-migrations` job
- Alembic CI check (new schema changes): `.github/workflows/test_update.yml` → `alembic-migrations` job
- Alembic usage: `api/alembic/README.md`
- Retrospective behind the "Locking & scale" section:
  `docs/RETROSPECTIVES/2026-08-17-tsvector-migration-outage.md`
- Existing legacy migrations: `scripts/migrations/001_*.py`, `002_*.py`
- asyncpg docs: <https://magicstack.github.io/asyncpg/current/>
- PostgreSQL docs: <https://www.postgresql.org/docs/current/>
- Alembic docs: <https://alembic.sqlalchemy.org/en/latest/>

---

**Version History:**

- 1.3 (2026-08-25): BITB-100 — added the "Locking & scale (Alembic revisions)"
  section adopting the five process rules from the 2026-08-17 outage
  retrospective, plus the manual off-peak rewrite procedure.
- 1.2 (2026-08-09): BITB-089 — the deploy pipeline now runs `alembic upgrade head`
  (`run-migrations` job watches `api/alembic/versions/**` and installs
  `api/requirements.txt`). Expanded the prod-adoption runbook into the three
  staged steps, added the mid-deploy failure procedure, and documented the
  `ssl`/`sslmode` handling.
- 1.1 (2026-07-30): BITB-004 — Alembic (`api/alembic/`) is now the current system for new
  schema changes; `scripts/migrations/` frozen as historical record. Added the "Long-Term
  Solution: Alembic" real usage section and the prod-adoption runbook note.
- 1.0 (2026-03-04): Initial version after SSL connection bug discovery
