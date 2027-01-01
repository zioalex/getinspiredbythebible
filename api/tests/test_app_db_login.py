"""The running app's least-privilege login, ``voxquieta_app`` (BITB-481, Alembic r0014).

Each test builds a throwaway database the way production is built (Alembic up to r0012, the
legacy non-ORM tables from ``scripts/migrations/``, then ``alembic upgrade head``) and checks:

* the exact privileges on **every** table and sequence in ``public``. A new table fails here
  until its migration grants what the app needs and ``EXPECTED`` says so;
* the app's real database code runs as that login. Many of those paths swallow database
  errors by design, so every ``permission denied`` (SQLSTATE 42501) is also collected from
  SQLAlchemy and the resulting rows are read back;
* writing scripture, changing the schema and reading migration bookkeeping are refused;
* the offline SQL restores lost grants, and downgrade removes them.

Roles are cluster-wide: the tests give ``voxquieta_app`` a random password and reset it to
NULL afterwards. Without Postgres they skip locally and fail in GitHub Actions.
"""

import os
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse, urlunparse

import httpx
import psycopg2
import psycopg2.errors
import pytest
from sqlalchemy import event, pool, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from config import settings
from tests.test_alembic_migrations import (  # noqa: F401 - fixture requested by name
    _API_DIR,
    _VERSIONS_DIR,
    _run_alembic,
    throwaway_database_url,
)

APP_ROLE = "voxquieta_app"
_REVISION_FILE = _VERSIONS_DIR / "r0014_add_app_login.py"
_LEGACY_DIR = _API_DIR.parent / "scripts" / "migrations"
_LEGACY_SQL = (
    "004_add_topic_boosting_schema.sql",
    "008_add_sessions_table.sql",
    "009_add_rate_limit_tables.sql",
)

_PRIVILEGES = ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER")
_SEQUENCE_PRIVILEGES = ("USAGE", "SELECT", "UPDATE")

_NONE = ""
_S = "SELECT"
_SIUD = "SELECT INSERT UPDATE DELETE"
_SIU = "SELECT INSERT UPDATE"

# Written by hand on purpose: do not derive it from the migration.
EXPECTED: dict[str, str] = {
    "verses": _S,
    "books": _S,
    "chapters": _S,
    "passages": _S,
    "topics": _S,
    "translations": _S,
    "verse_tsv": _S,
    "verse_topics": _S,
    "feedback": _SIUD,
    "contact_submissions": "SELECT INSERT DELETE",
    "blocked_message_samples": _SIUD,
    "retrieval_miss_samples": _SIUD,
    "tts_event_daily": _SIU,
    "loose_quote_mismatch_daily": _SIU,
    "sessions": _SIU,
    "rate_limit_hits": "SELECT INSERT",
    "rate_limit_sessions": _SIU,
    "alembic_version": _NONE,
}

# Sequences the app may advance. Every other sequence in public gets nothing.
EXPECTED_SEQUENCES = frozenset(
    {
        "feedback_id_seq",
        "contact_submissions_id_seq",
        "blocked_message_samples_id_seq",
        "retrieval_miss_samples_id_seq",
        "sessions_id_seq",
        "rate_limit_hits_id_seq",
    }
)

_EMBEDDING = [1.0] + [0.0] * 1023
_EMBEDDING_SQL = "[" + ",".join(str(v) for v in _EMBEDDING) + "]"


def _down_revision() -> str:
    for line in _REVISION_FILE.read_text().splitlines():
        if line.startswith("down_revision"):
            return line.split('"')[1]
    raise AssertionError("r0014 has no down_revision")


def _admin_connect(url: str):
    parsed = urlparse(url)
    conn = psycopg2.connect(
        host=parsed.hostname,
        port=parsed.port or 5432,
        user=parsed.username,
        password=parsed.password,
        dbname=parsed.path.lstrip("/"),
    )
    conn.autocommit = True
    return conn


def _admin_sql(url: str, sql: str, params: tuple | None = None) -> list[tuple]:
    conn = _admin_connect(url)
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall() if cur.description else []
    finally:
        conn.close()


def _app_url(admin_url: str, password: str) -> str:
    parsed = urlparse(admin_url)
    netloc = f"{APP_ROLE}:{password}@{parsed.hostname}:{parsed.port or 5432}"
    return urlunparse(parsed._replace(netloc=netloc, query=""))


@pytest.fixture
def app_db(request):
    """``(admin_url, app_url)`` for a freshly migrated throwaway database."""
    try:
        admin_url = request.getfixturevalue("throwaway_database_url")
    except pytest.skip.Exception as exc:
        if os.environ.get("GITHUB_ACTIONS") == "true":
            pytest.fail(f"CI must run the app-login tests, but: {exc}")
        raise

    _run_alembic("upgrade", "r0012", database_url=admin_url)
    for name in _LEGACY_SQL:
        _admin_sql(admin_url, (_LEGACY_DIR / name).read_text())
    _run_alembic("upgrade", "head", database_url=admin_url)

    password = secrets.token_hex(16)
    _admin_sql(admin_url, f"ALTER ROLE {APP_ROLE} PASSWORD %s", (password,))
    try:
        yield admin_url, _app_url(admin_url, password)
    finally:
        if _admin_sql(admin_url, "SELECT 1 FROM pg_roles WHERE rolname = %s", (APP_ROLE,)):
            _admin_sql(admin_url, f"ALTER ROLE {APP_ROLE} PASSWORD NULL")


# --------------------------------------------------------------------------- grant matrix


def _public_tables(url: str) -> set[str]:
    rows = _admin_sql(
        url,
        "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
        "WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p', 'v', 'm', 'f')",
    )
    return {r[0] for r in rows}


def _public_sequences(url: str) -> set[str]:
    rows = _admin_sql(
        url,
        "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
        "WHERE n.nspname = 'public' AND c.relkind = 'S'",
    )
    return {r[0] for r in rows}


def _assert_grant_matrix(url: str) -> None:
    tables = _public_tables(url)
    unknown = sorted(tables - set(EXPECTED))
    assert not unknown, (
        f"new table(s) {unknown}: decide what the running app needs, grant it in the migration "
        "that creates the table, e.g.\n"
        f"    GRANT SELECT, INSERT ON TABLE public.{unknown[0] if unknown else 't'} TO {APP_ROLE};\n"
        "(plus GRANT USAGE ON SEQUENCE for an id column) and add it to EXPECTED in "
        "tests/test_app_db_login.py"
    )
    assert set(EXPECTED) <= tables, f"missing tables: {sorted(set(EXPECTED) - tables)}"

    actual = {}
    for table in sorted(tables):
        actual[table] = " ".join(
            p
            for p in _PRIVILEGES
            if _admin_sql(
                url,
                "SELECT has_table_privilege(%s, %s, %s)",
                (APP_ROLE, f"public.{table}", p),
            )[0][0]
        )
    assert actual == {t: EXPECTED[t] for t in actual}

    for sequence in sorted(_public_sequences(url)):
        granted = {
            p
            for p in _SEQUENCE_PRIVILEGES
            if _admin_sql(
                url,
                "SELECT has_sequence_privilege(%s, %s, %s)",
                (APP_ROLE, f"public.{sequence}", p),
            )[0][0]
        }
        expected = {"USAGE"} if sequence in EXPECTED_SEQUENCES else set()
        assert granted == expected, sequence
    assert EXPECTED_SEQUENCES <= _public_sequences(url)

    assert _admin_sql(
        url,
        "SELECT has_schema_privilege(%s, 'public', 'USAGE'), "
        "has_schema_privilege(%s, 'public', 'CREATE'), "
        "has_database_privilege(%s, current_database(), 'CREATE')",
        (APP_ROLE, APP_ROLE, APP_ROLE),
    ) == [(True, False, False)]
    assert _admin_sql(
        url,
        "SELECT rolsuper, rolcreatedb, rolcreaterole, rolcanlogin FROM pg_roles "
        "WHERE rolname = %s",
        (APP_ROLE,),
    ) == [(False, False, False, True)]


def test_app_login_has_exactly_the_expected_privileges(app_db):
    admin_url, _ = app_db
    _assert_grant_matrix(admin_url)


def test_grant_matrix_rejects_an_unlisted_table(app_db):
    admin_url, _ = app_db
    _admin_sql(admin_url, "CREATE TABLE brand_new_table (id serial PRIMARY KEY)")
    with pytest.raises(AssertionError, match="GRANT SELECT, INSERT ON TABLE"):
        _assert_grant_matrix(admin_url)


# --------------------------------------------------------------------------- app flows


class _FakeEmbeddingResponse:
    def __init__(self):
        self.embedding = list(_EMBEDDING)


class _FakeEmbeddingProvider:
    provider_name = "fake"

    async def embed(self, _text):
        return _FakeEmbeddingResponse()

    async def health_check(self):
        return True


def _seed_scripture(admin_url: str) -> None:
    _admin_sql(
        admin_url,
        "INSERT INTO translations (code, name, language, language_code) "
        "VALUES ('kjv', 'King James Version', 'English', 'en') ON CONFLICT DO NOTHING",
    )
    _admin_sql(
        admin_url,
        "INSERT INTO books (id, name, abbreviation, testament, position) "
        "VALUES (43, 'John', 'Jn', 'new', 43)",
    )
    _admin_sql(admin_url, "INSERT INTO chapters (id, book_id, number) VALUES (1, 43, 3)")
    _admin_sql(
        admin_url,
        "INSERT INTO verses (id, book_id, chapter_id, chapter_number, verse_number, text, "
        "translation, embedding) VALUES "
        "(1, 43, 1, 3, 16, 'For God so loved the world', 'kjv', %s)",
        (_EMBEDDING_SQL,),
    )
    _admin_sql(
        admin_url,
        "INSERT INTO passages (title, start_book_id, start_chapter, start_verse, end_chapter, "
        "end_verse, text, embedding) VALUES ('Love', 43, 3, 16, 3, 17, 'loved the world', %s)",
        (_EMBEDDING_SQL,),
    )
    _admin_sql(admin_url, "UPDATE topics SET embedding = %s WHERE name = 'love'", (_EMBEDDING_SQL,))
    _admin_sql(
        admin_url,
        "INSERT INTO verse_topics (verse_id, topic_id) "
        "SELECT 1, id FROM topics WHERE name = 'love'",
    )


def _seed_expired_rows(admin_url: str) -> None:
    now = datetime.now(UTC)
    old = now - timedelta(days=400)
    text_only_old = now - timedelta(days=settings.feedback_text_retention_days + 1)
    for created_at, marker in ((old, "row-expired"), (text_only_old, "text-expired")):
        _admin_sql(
            admin_url,
            "INSERT INTO feedback (created_at, message_id, rating, user_message, model_used) "
            "VALUES (%s, %s, 'negative', 'secret', %s)",
            (created_at, str(uuid.uuid4()), marker),
        )
    _admin_sql(
        admin_url,
        "INSERT INTO contact_submissions (created_at, subject, message) "
        "VALUES (%s, 'bug', 'contact-expired')",
        (old,),
    )
    _admin_sql(
        admin_url,
        "INSERT INTO blocked_message_samples (created_at, expires_at, stage, message_text, "
        "message_sha256, hit_count, reviewed) VALUES (%s, %s, 'x', 'blocked-expired', 'a', 1, false)",
        (old, old),
    )
    _admin_sql(
        admin_url,
        "INSERT INTO retrieval_miss_samples (last_seen_at, expires_at, reasons, intent, language, "
        "translation, topics, expansion_terms, top_refs, cited_outside_pool, retrieval_mode, "
        "embedding_provider, embedding_model, signature_sha256) VALUES "
        "(%s, %s, '{low_score}', 'expired', 'en', 'kjv', '[]', '[]', '[]', '[]', 'semantic', "
        "'fake', 'fake', 'b')",
        (old, old),
    )


def _permission_recorder(engine) -> list[str]:
    """Every ``permission denied`` the engine sees, even if the caller swallows it."""
    denied: list[str] = []

    @event.listens_for(engine.sync_engine, "handle_error")
    def _record(context):
        original = context.original_exception
        for candidate in (original, getattr(original, "__cause__", None)):
            if getattr(candidate, "sqlstate", None) == "42501":
                denied.append(f"{context.statement}: {original}")
                return

    return denied


@pytest.fixture
def as_app(app_db, monkeypatch):
    """Point the app's session factory at the app login; yield ``(admin_url, factory, denied)``."""
    import routes.health
    import scripture.database

    admin_url, app_url = app_db
    engine = create_async_engine(
        app_url.replace("postgresql://", "postgresql+asyncpg://", 1), poolclass=pool.NullPool
    )
    event.listen(engine.sync_engine, "connect", scripture.database._apply_session_hnsw_ef_search)
    denied = _permission_recorder(engine)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(scripture.database, "async_session_factory", factory)
    monkeypatch.setattr(routes.health, "async_session_factory", factory)
    monkeypatch.setattr(settings, "blocked_sample_capture_enabled", True)
    monkeypatch.setattr(settings, "retrieval_miss_capture_enabled", True)
    monkeypatch.setattr(settings, "turnstile_enabled", False)
    yield admin_url, factory, denied


async def test_the_permission_recorder_sees_swallowed_errors(as_app):
    _, factory, denied = as_app
    async with factory() as session:
        with pytest.raises(Exception, match="permission denied"):
            await session.execute(text("SELECT * FROM alembic_version"))
    assert len(denied) == 1


async def test_app_flows_work_as_the_app_login(as_app):
    import main
    from feedback.blocked_samples import record_blocked_sample
    from feedback.retrieval_misses import record_retrieval_miss
    from providers import get_embedding_provider
    from reports.weekly_report import build_weekly_report
    from scripture.coverage import check_translation_coverage
    from scripture.repository import ScriptureRepository
    from scripture.search import ScriptureSearchService
    from utils.loose_mismatches import record_loose_mismatches
    from utils.rate_limiter import PostgresStore
    from utils.session_tracker import track_session
    from utils.tts_events import record_tts_event

    admin_url, factory, denied = as_app
    _seed_scripture(admin_url)
    _seed_expired_rows(admin_url)

    main.app.dependency_overrides[get_embedding_provider] = _FakeEmbeddingProvider
    try:
        transport = httpx.ASGITransport(app=main.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.post(
                "/api/v1/feedback",
                json={
                    "message_id": str(uuid.uuid4()),
                    "rating": "positive",
                    "user_message": "q",
                    "assistant_response": "a",
                    "session_id": "s1",
                },
            )
            assert response.status_code == 200, response.text
            response = await client.post(
                "/api/v1/feedback/contact",
                json={"email": "a@example.com", "subject": "bug", "message": "hello"},
            )
            assert response.status_code == 200, response.text

            for path in (
                "/api/v1/scripture/books",
                "/api/v1/scripture/verse/John/3/16?translation=kjv",
                "/api/v1/scripture/chapter/John/3?translation=kjv",
                "/api/v1/scripture/search/text?q=loved",
                "/api/v1/scripture/stats",
                "/health/ready",
            ):
                response = await client.get(path)
                assert response.status_code == 200, f"{path}: {response.text}"
    finally:
        main.app.dependency_overrides.pop(get_embedding_provider, None)

    async with factory() as session:
        repo = ScriptureRepository(session)
        service = ScriptureSearchService(session, _FakeEmbeddingProvider())
        for results in (
            await service.search("loved", translation="kjv"),
            await service.search_hybrid("loved", translation="kjv", language="en"),
            await service.search_boosted("loved", ["love"], translation="kjv"),
            await service.search_hybrid_boosted("loved", ["love"], translation="kjv"),
        ):
            assert [v.reference for v in results.verses] == ["John 3:16"]
            assert [p.title for p in results.passages] == ["Love"]
        assert await repo.has_verse_topics("kjv")
        assert await repo.search_topics_semantic(list(_EMBEDDING))
        assert await repo.get_all_topics()
        await check_translation_coverage(session)

    limiter = PostgresStore(
        requests_per_minute=10,
        session_requests_per_minute=10,
        session_max_requests=10,
        window_seconds=60,
    )
    for _ in range(2):
        assert await limiter.check_and_record("203.0.113.1", "s1") == (True, None)

    for _ in range(2):
        async with factory() as session:
            await track_session(session, "token-1", "VoxQuieta/1 (Android 15)", "en")
            await session.commit()

    for _ in range(2):
        await record_blocked_sample(message="blocked text", stage="keyword", language="en")
        await record_retrieval_miss(
            reasons=["low_score"],
            intent="general",
            language="en",
            translation="kjv",
            topics=[],
            expansion_terms=[],
            top_refs=[],
            top_score=0.1,
            threshold=0.35,
            cited_outside_pool=[],
            retrieval_mode="semantic",
            embedding_provider="fake",
            embedding_model="fake",
            session_id_hash=None,
        )
        assert await record_tts_event(
            event="play", locale="en", platform="web", browser="firefox", os="linux"
        )
        assert await record_loose_mismatches("en", [("John", "mismatch")])

    async with factory() as session:
        report = await build_weekly_report(session)
    assert report.engagement.active_sessions == 1
    assert report.tts.available

    await main._purge_ttl_samples()

    assert denied == []

    def rows(sql):
        return _admin_sql(admin_url, sql)

    assert rows("SELECT count(*) FROM feedback WHERE session_id IS NOT NULL") == [(1,)]
    assert rows("SELECT model_used, user_message FROM feedback WHERE model_used IS NOT NULL") == [
        ("text-expired", None)
    ]
    assert rows("SELECT message FROM contact_submissions") == [("hello",)]
    assert rows("SELECT message_text, hit_count FROM blocked_message_samples") == [
        ("blocked text", 2)
    ]
    assert rows("SELECT intent, hit_count FROM retrieval_miss_samples") == [("general", 2)]
    assert rows("SELECT count FROM tts_event_daily") == [(2,)]
    assert rows("SELECT count FROM loose_quote_mismatch_daily") == [(2,)]
    assert rows("SELECT message_count FROM sessions") == [(2,)]
    assert rows("SELECT total_requests FROM rate_limit_sessions") == [(2,)]
    assert rows("SELECT count(*) FROM rate_limit_hits") == [(4,)]


# --------------------------------------------------------------------------- refusals

_REFUSED = (
    "INSERT INTO verses (book_id, chapter_id, chapter_number, verse_number, text) "
    "VALUES (1, 1, 1, 1, 'x')",
    "UPDATE verses SET text = 'x'",
    "DELETE FROM verses",
    "UPDATE books SET name = 'x'",
    "UPDATE translations SET name = 'x'",
    "UPDATE topics SET name = 'x'",
    "UPDATE verse_tsv SET text_tsv = NULL",
    "UPDATE verse_topics SET topic_id = 1",
    "CREATE TABLE intruder (id int)",
    "ALTER TABLE verses ADD COLUMN intruder int",
    "DROP TABLE feedback",
    "TRUNCATE feedback",
    "CREATE ROLE intruder",
    "SELECT * FROM alembic_version",
)


def test_scripture_and_schema_changes_are_refused(app_db):
    _, app_url = app_db
    conn = _admin_connect(app_url)  # connects with whatever login the URL names
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT current_user")
            assert cur.fetchone() == (APP_ROLE,)
            for statement in _REFUSED:
                with pytest.raises(psycopg2.errors.InsufficientPrivilege):
                    cur.execute(statement)
    finally:
        conn.close()


# --------------------------------------------------------------------------- restore / rollback


def _role_grants(url: str) -> list[tuple]:
    """Every ACL entry in this database that names the app role."""
    return _admin_sql(
        url,
        """
        WITH acls AS (
            SELECT 'relation ' || c.relname AS what, a.privilege_type, a.grantee
              FROM pg_class c, aclexplode(c.relacl) a
            UNION ALL
            SELECT 'schema ' || n.nspname, a.privilege_type, a.grantee
              FROM pg_namespace n, aclexplode(n.nspacl) a
            UNION ALL
            SELECT 'database', a.privilege_type, a.grantee
              FROM pg_database d, aclexplode(d.datacl) a
             WHERE d.datname = current_database()
        )
        SELECT what, privilege_type FROM acls
          JOIN pg_roles r ON r.oid = acls.grantee
         WHERE r.rolname = %s
        """,
        (APP_ROLE,),
    )


def test_offline_sql_replays_lost_grants_and_downgrade_removes_them(app_db):
    admin_url, _ = app_db
    down = _down_revision()

    for statement in (
        f"REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {APP_ROLE}",
        f"REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM {APP_ROLE}",
        f"REVOKE USAGE ON SCHEMA public FROM {APP_ROLE}",
    ):
        _admin_sql(admin_url, statement)
    with pytest.raises(AssertionError):
        _assert_grant_matrix(admin_url)

    offline = _run_alembic("upgrade", f"{down}:r0014", "--sql", database_url=admin_url)
    _admin_sql(admin_url, offline.stdout)
    _assert_grant_matrix(admin_url)

    _run_alembic("downgrade", down, database_url=admin_url)
    assert _role_grants(admin_url) == []
