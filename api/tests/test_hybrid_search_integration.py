"""
Integration tests that execute the real scripture-search SQL against a live
Postgres + pgvector, instead of mocking ``session.execute``.

Why this file exists
--------------------
Two production-breaking SQL bugs shipped because every other test mocks
``session.execute`` — the SQL was never run against a database:

* PR #764: a stray ``#`` made every query start with a Python comment
  (``syntax error at or near "#"``).
* The ``:embedding::vector`` cast that SQLAlchemy's ``text()`` could not bind, so
  asyncpg received a literal ``:`` (``syntax error at or near ":"``) and the
  embedding was never bound.

These tests run all four raw-SQL builders against a real pgvector database with a
couple of seeded rows, so an execution-level regression fails *before merge*.

Skips automatically when no Postgres is reachable (e.g. local runs without a DB) or when
the reachable database has no Alembic schema applied yet. CI's ``backend-tests`` job
provides a ``pgvector/pgvector`` service container, runs ``alembic upgrade head``
against it (BITB-090), and sets ``DATABASE_URL``, so these run on every PR.

The embedding dimension is taken from ``settings.embedding_dimensions`` (1024 for
the local Ollama model, 1536 for Azure ``text-embedding-3-small`` in production),
so the seeded vectors always match the schema column regardless of environment.
"""

from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from chat.service import ChatService, FinalizeRequest
from config import settings
from scripture.database import get_async_database_url
from scripture.models import Book, Chapter, Passage, Topic, Translation, Verse
from scripture.repository import ScriptureRepository

# Sentinel identifiers so the rolled-back seed never collides with real data.
_TRANSLATION = "zzint"
_BOOK_NAME = "ZZ Integration Book"
_VERSE_TEXT = "For God so loved the world that he gave his only Son."
_TOPIC_NAME = "ZZ Integration Topic"


def _seed_vector() -> list[float]:
    """Non-zero vector of the configured dimension. The query reuses this exact
    vector, so cosine similarity is 1.0 and the verse clears every threshold."""
    vec = [0.0] * settings.embedding_dimensions
    vec[0] = 1.0
    return vec


@pytest_asyncio.fixture
async def seeded_repo():
    """A ``ScriptureRepository`` backed by a real session with one seeded verse and
    passage. All writes happen inside a transaction that is rolled back, so the
    database is left untouched. Skips when Postgres/pgvector is not reachable."""
    url, connect_args = get_async_database_url()
    engine = create_async_engine(url, poolclass=NullPool, connect_args=connect_args)

    try:
        async with engine.begin() as conn:
            # BITB-090: schema creation is Alembic's job now, not this fixture's.
            # `verse_tsv` and its sync trigger come from r0004 -- require the real
            # migrated schema rather than hand-rolling a copy that can drift from it
            # (which is exactly what `test_verse_tsv_trigger_matches_the_indexed_expression`
            # below now verifies against the genuine article).
            present = await conn.scalar(text("SELECT to_regclass('public.verse_tsv')"))
            if present is None:
                await engine.dispose()
                pytest.skip(
                    "Test database has no Alembic schema. Run `cd api && alembic "
                    "upgrade head` (or `make db-upgrade`) first -- BITB-090 removed "
                    "the create_all() that used to build it here."
                )
            # verse_topics is a raw-migration junction table (migration 004), not an
            # ORM model, so Alembic's ORM-model tables don't include it here either.
            # The boosted builders LEFT JOIN it, so it must exist for them to run.
            await conn.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS verse_topics ("
                    "verse_id INTEGER REFERENCES verses(id) ON DELETE CASCADE, "
                    "topic_id INTEGER REFERENCES topics(id) ON DELETE CASCADE, "
                    "PRIMARY KEY (verse_id, topic_id))"
                )
            )
    except Exception as exc:  # connection refused, auth failure, etc.
        await engine.dispose()
        pytest.skip(f"Postgres+pgvector not reachable: {exc}")

    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    session = factory()
    await session.begin()
    try:
        vec = _seed_vector()
        book = Book(name=_BOOK_NAME, abbreviation="ZZ", testament="new", position=999)
        chapter = Chapter(number=3, book=book)
        verse = Verse(
            book=book,
            chapter=chapter,
            chapter_number=3,
            verse_number=16,
            text=_VERSE_TEXT,
            translation=_TRANSLATION,
            embedding=vec,
        )
        session.add_all(
            [
                Translation(
                    code=_TRANSLATION,
                    name="Integration",
                    language="English",
                    language_code="en",
                ),
                book,
                chapter,
                verse,
            ]
        )
        await session.flush()  # assigns book.id / verse.id for the passage + reads
        session.add(
            Passage(
                title="ZZ Integration Passage",
                start_book_id=book.id,
                start_chapter=3,
                start_verse=16,
                end_chapter=3,
                end_verse=18,
                text=_VERSE_TEXT,
                embedding=vec,
            )
        )
        await session.flush()
        session.add(Topic(name=_TOPIC_NAME, embedding=vec))
        await session.flush()
        yield ScriptureRepository(session)
    finally:
        await session.rollback()
        await session.close()
        await engine.dispose()


async def test_search_verses_hybrid_executes_against_real_db(seeded_repo):
    """The production-critical path: real hybrid SQL must run and return the verse.

    Fails with PostgresSyntaxError on the ``:embedding::vector`` regression."""
    rows = await seeded_repo.search_verses_hybrid(
        query_text="loved the world",
        query_embedding=_seed_vector(),
        translation=_TRANSLATION,
    )
    assert rows, "hybrid search returned no rows from the real DB"
    verse, score = rows[0]
    assert verse.text == _VERSE_TEXT
    assert score > 0


async def test_search_verses_semantic_boosted_executes_against_real_db(seeded_repo):
    rows = await seeded_repo.search_verses_semantic_boosted(
        query_embedding=_seed_vector(),
        boost_topics=["faith"],  # no matching topics → verse returned via base score
        translation=_TRANSLATION,
    )
    assert rows, "semantic-boosted search returned no rows from the real DB"
    assert rows[0][0].text == _VERSE_TEXT


async def test_search_verses_hybrid_boosted_executes_against_real_db(seeded_repo):
    rows = await seeded_repo.search_verses_hybrid_boosted(
        query_text="loved the world",
        query_embedding=_seed_vector(),
        boost_topics=["faith"],
        translation=_TRANSLATION,
    )
    assert rows, "hybrid-boosted search returned no rows from the real DB"
    assert rows[0][0].text == _VERSE_TEXT


async def test_search_passages_hybrid_executes_against_real_db(seeded_repo):
    rows = await seeded_repo.search_passages_hybrid(
        query_text="loved the world",
        query_embedding=_seed_vector(),
    )
    assert rows, "passage hybrid search returned no rows from the real DB"
    assert rows[0][0].text == _VERSE_TEXT


# ── BITB-055: guard the _resolve_cited_verses SQL paths ───────────────────
# _resolve_cited_verses calls get_verse (single lookup) and get_verses_in_range
# (range lookup). These tests run the real SQL against the seeded DB so a
# regression in either path fails before merge — the same class of silent bug
# that caused the 2-week verse-less outage (a stray # in the SQL string).


async def test_get_verse_executes_against_real_db(seeded_repo):
    """get_verse must return the seeded verse via real SQL.

    Guards the _resolve_cited_verses single-verse branch used by the chat
    pipeline. Fails on any SQL syntax regression (the stray-# class of bug)."""
    verse = await seeded_repo.get_verse(_BOOK_NAME, 3, 16, translation=_TRANSLATION)
    assert verse is not None, "get_verse returned None for the seeded verse"
    assert verse.text == _VERSE_TEXT
    assert verse.chapter_number == 3
    assert verse.verse_number == 16


async def test_get_verses_in_range_executes_against_real_db(seeded_repo):
    """get_verses_in_range must execute real SQL and return the seeded verse.

    Guards the _resolve_cited_verses range branch. Only verse 16 is seeded,
    so asking for 16-18 returns one row — enough to prove the SQL ran."""
    verses = await seeded_repo.get_verses_in_range(
        _BOOK_NAME, 3, start_verse=16, end_verse=18, translation=_TRANSLATION
    )
    assert verses, "get_verses_in_range returned empty for the seeded range"
    assert any(v.text == _VERSE_TEXT for v in verses)


# ── Plain (non-boosted/non-hybrid) semantic-search builders ───────────────
# These use pgvector's cosine_distance operator directly via the ORM but,
# unlike the raw-SQL builders above, were previously only ever asserted
# against a mock's canned return value -- never executed against real
# Postgres+pgvector.


async def test_search_verses_semantic_executes_against_real_db(seeded_repo):
    rows = await seeded_repo.search_verses_semantic(
        query_embedding=_seed_vector(), translation=_TRANSLATION
    )
    assert rows, "semantic search returned no rows from the real DB"
    verse, similarity = rows[0]
    assert verse.text == _VERSE_TEXT
    # Identical vector -> cosine distance 0 -> similarity 1.0.
    assert similarity == pytest.approx(1.0)


async def test_search_passages_semantic_executes_against_real_db(seeded_repo):
    rows = await seeded_repo.search_passages_semantic(query_embedding=_seed_vector())
    assert rows, "passage semantic search returned no rows from the real DB"
    passage, similarity = rows[0]
    assert passage.text == _VERSE_TEXT
    assert similarity == pytest.approx(1.0)


async def test_search_topics_semantic_executes_against_real_db(seeded_repo):
    rows = await seeded_repo.search_topics_semantic(query_embedding=_seed_vector())
    assert rows, "topic semantic search returned no rows from the real DB"
    topic, similarity = rows[0]
    assert topic.name == _TOPIC_NAME
    assert similarity == pytest.approx(1.0)


async def test_search_verses_text_executes_against_real_db(seeded_repo):
    verses = await seeded_repo.search_verses_text(query="loved the world")
    assert verses, "text search returned no rows from the real DB"
    assert any(v.text == _VERSE_TEXT for v in verses)


# BITB-482: (query, verse containing it) per UI language. Chinese has no spaces, so only a whole
# run between punctuation marks matches.
_TEXT_SEARCH_SAMPLES = {
    "en": ("loved world", "For God so loved the world, that he gave his only Son."),
    "it": ("amato mondo", "Dio ha tanto amato il mondo."),
    "de": ("geliebt Welt", "Also hat Gott die Welt geliebt."),
    "es": ("amó mundo", "De tal manera amó Dios al mundo."),
    "fr": ("aimé monde", "Dieu a tant aimé le monde."),
    "pt": ("amou mundo", "Deus amou o mundo."),
    "ar": ("أحب العالم", "لأنه هكذا أحب الله العالم."),
    "ru": ("возлюбил мир", "Ибо так возлюбил Бог мир."),
    "zh": ("神爱世人", "神爱世人，甚至将他的独生子赐给他们。"),
    "hi": ("जगत प्रेम", "परमेश्वर ने जगत से ऐसा प्रेम रखा।"),
    "ko": ("세상을 사랑하사", "하나님이 세상을 이처럼 사랑하사."),
}


@pytest.mark.parametrize("language", sorted(_TEXT_SEARCH_SAMPLES))
async def test_search_verses_text_keeps_to_the_requested_translation(seeded_repo, language):
    """The search fallback must quote the user's Bible, not whichever row matches first."""
    query, verse_text = _TEXT_SEARCH_SAMPLES[language]
    seeded = (await seeded_repo.search_verses_text("loved the world", translation=_TRANSLATION))[0]
    codes = ("zzfall1", "zzfall2")
    for code in codes:
        seeded_repo.session.add(
            Translation(code=code, name=code, language=language, language_code=language)
        )
    await seeded_repo.session.flush()
    for code in codes:
        seeded_repo.session.add(
            Verse(
                book_id=seeded.book_id,
                chapter_id=seeded.chapter_id,
                chapter_number=3,
                verse_number=16,
                text=verse_text,
                translation=code,
            )
        )
    await seeded_repo.session.flush()

    for code in codes:
        found = await seeded_repo.search_verses_text(query, translation=code)
        assert [(v.translation, v.text) for v in found] == [(code, verse_text)]


async def test_finalize_releases_its_connection_before_the_paid_call_check(seeded_repo):
    """BITB-482: the check takes a connection of its own. If finalize still held one, concurrent
    requests would use up the pool, each waiting for its second connection."""
    # A session of its own: finalize ends its transaction, and the seeded one must stay open.
    async with AsyncSession(seeded_repo.session.bind) as session:
        service = ChatService(session, AsyncMock(), AsyncMock())
        service._llm_follow_ups = AsyncMock(return_value=([], False))
        held_before_release = []
        real_rollback = session.rollback

        async def rollback():
            held_before_release.append(session.in_transaction())
            await real_rollback()

        held_during_check = []

        async def may_call_llm():
            held_during_check.append(session.in_transaction())
            return True

        request = FinalizeRequest(
            message="Tell me about love",
            assistant_text="Love is patient (John 3:16).",
            reason="eof",
            language="en",
        )
        with (
            patch.object(session, "rollback", rollback),
            patch.object(settings, "chat_follow_ups_enabled", True),
        ):
            await service.finalize(request, may_call_llm=may_call_llm)

    assert held_during_check == [False]
    assert held_before_release == [True], "finalize did not query the database: test is void"


async def test_finalize_keeps_chips_after_a_failed_verse_query(seeded_repo):
    """BITB-482: releasing the connection must also work when the transaction is broken."""
    async with AsyncSession(seeded_repo.session.bind) as session:
        service = ChatService(session, AsyncMock(), AsyncMock())
        service._llm_follow_ups = AsyncMock(return_value=(["What is love?"], False))

        async def broken_lookup(*args, **kwargs):
            connection = await session.connection()
            await connection.invalidate()  # what a dropped connection leaves behind
            raise ConnectionError("dropped")

        request = FinalizeRequest(
            message="Tell me about love",
            assistant_text="Love is patient (John 3:16).",
            reason="eof",
            language="en",
        )
        with (
            patch.object(service.search_service, "get_verse", broken_lookup),
            patch.object(settings, "chat_follow_ups_enabled", True),
        ):
            result = await service.finalize(request, may_call_llm=AsyncMock(return_value=True))

    assert result["follow_ups"] == ["What is love?"]


# ── BITB-096: the verse_tsv side table ────────────────────────────────────
# The persisted tsvector lives in `verse_tsv`, not in a `verses.text_tsv`
# generated column. The column form rewrites the whole table under ACCESS
# EXCLUSIVE, which took production down for ~45 minutes on 2026-08-17; see
# Alembic r0004. These guard the properties BITB-095's query switch depends
# on -- that the row exists, that a trigger keeps it current, and above all
# that it holds *exactly* the expression the queries and index use.


async def test_verse_tsv_row_is_populated_for_every_verse(seeded_repo):
    """The seeded verse must have a `verse_tsv` row. Nothing in the app writes
    one, so this passes only if the r0004 trigger fired on insert."""
    tsv_value = (
        await seeded_repo.session.execute(
            text(
                "SELECT t.text_tsv FROM verse_tsv t "
                "JOIN verses v ON v.id = t.verse_id "
                "WHERE v.translation = :translation"
            ).bindparams(translation=_TRANSLATION)
        )
    ).scalar_one()
    assert tsv_value is not None, "the trigger did not populate verse_tsv for the seeded verse"


async def test_verse_tsv_trigger_matches_the_indexed_expression(seeded_repo):
    """`verse_tsv.text_tsv` must equal `to_tsvector('simple', text)` exactly.

    This is the assertion the whole design rests on. BITB-095 replaces
    `to_tsvector('simple', v.text)` in three queries with a read of this
    column, and that is a plan change rather than a semantics change *only*
    while the two expressions are identical. If someone edits the trigger to
    use a different text search configuration, this fails.
    """
    agrees = (
        await seeded_repo.session.execute(
            text(
                "SELECT bool_and(t.text_tsv = to_tsvector('simple', v.text)) "
                "FROM verses v JOIN verse_tsv t ON t.verse_id = v.id"
            )
        )
    ).scalar_one()
    assert agrees is True, "verse_tsv drifted from to_tsvector('simple', text)"


async def test_verse_tsv_trigger_follows_text_updates(seeded_repo):
    """Updating `verses.text` must update the stored tsvector.

    A generated column got this for free; a side table only gets it from the
    trigger, so it has to be tested rather than assumed. `verses` takes no
    writes at runtime, but the seeding scripts do write it.
    """
    session = seeded_repo.session
    await session.execute(
        text("UPDATE verses SET text = :new_text WHERE translation = :translation").bindparams(
            new_text="Rejoice in hope, be patient in tribulation.",
            translation=_TRANSLATION,
        )
    )
    matched = (
        await session.execute(
            text(
                "SELECT t.text_tsv = to_tsvector('simple', v.text) "
                "FROM verses v JOIN verse_tsv t ON t.verse_id = v.id "
                "WHERE v.translation = :translation"
            ).bindparams(translation=_TRANSLATION)
        )
    ).scalar_one()
    assert matched is True, "verse_tsv did not follow the update to verses.text"


async def test_verse_tsv_text_tsv_stays_unindexed(seeded_repo):
    """`verse_tsv.text_tsv` must have no index on it.

    Measured over 403,856 rows, matching `@@` through a join against this
    table is *slower* than the existing expression index
    `idx_verses_fts_simple` (0.144 ms vs 0.105 ms), because that index already
    stores the same computed tsvectors. So `search_verses_text` keeps using it,
    and this table is read only by `ts_rank` -- reached by `verse_id`, which
    uses no index at all. An index here would have no reader and would cost
    write overhead on every seed. See r0004 and BITB-096.
    """
    indexes = (
        (
            await seeded_repo.session.execute(
                text(
                    "SELECT indexdef FROM pg_indexes "
                    "WHERE tablename = 'verse_tsv' AND indexdef ILIKE '%text_tsv%'"
                )
            )
        )
        .scalars()
        .all()
    )
    assert indexes == [], f"verse_tsv.text_tsv should carry no index, found: {indexes}"


async def test_verse_tsv_cascades_on_verse_delete(seeded_repo):
    """The cascade is the side table's substitute for a column's automatic
    lifecycle -- without it `verse_tsv` rows outlive the verses they describe."""
    session = seeded_repo.session
    delete_action = (
        await session.execute(
            text(
                # ::text matters -- confdeltype is Postgres's internal "char"
                # type, which asyncpg hands back as bytes (b"c"), not str. psql
                # renders it as text, so this only shows up under the driver.
                "SELECT confdeltype::text FROM pg_constraint "
                "WHERE conrelid = 'verse_tsv'::regclass AND contype = 'f'"
            )
        )
    ).scalar_one()
    assert delete_action == "c", "verse_tsv.verse_id must be ON DELETE CASCADE"


# ── BITB-104: real topic-boost arithmetic against a real verse_topics row ──
# The fixture creates the `verse_topics` table but seeds no row into it, so
# every test above exercises only the "no matching topic" branch of the
# boosted builders. These insert one real junction row so the multiplicative
# boost itself -- not just that the query runs -- is proven against Postgres.


async def _topic_id(session, name: str) -> int:
    return (
        await session.execute(text("SELECT id FROM topics WHERE name = :name"), {"name": name})
    ).scalar_one()


async def _link_verse_topic(session, verse_id: int, topic_id: int) -> None:
    await session.execute(
        text("INSERT INTO verse_topics (verse_id, topic_id) VALUES (:v, :t)"),
        {"v": verse_id, "t": topic_id},
    )


async def test_verse_topics_boost_actually_changes_the_score(seeded_repo):
    """A matching topic must multiply the score by exactly ``1 + factor``
    (factor=0.2 default, one matching topic) -- the arithmetic this story's
    hard-error guard exists to make trustworthy once verse_topics is real."""
    session = seeded_repo.session
    verse = await seeded_repo.get_verse(_BOOK_NAME, 3, 16, translation=_TRANSLATION)
    topic_id = await _topic_id(session, _TOPIC_NAME)
    await _link_verse_topic(session, verse.id, topic_id)

    unboosted_rows = await seeded_repo.search_verses_hybrid_boosted(
        query_text="loved the world",
        query_embedding=_seed_vector(),
        boost_topics=["faith"],  # no matching topic -> unboosted branch
        translation=_TRANSLATION,
    )
    boosted_rows = await seeded_repo.search_verses_hybrid_boosted(
        query_text="loved the world",
        query_embedding=_seed_vector(),
        boost_topics=[_TOPIC_NAME],
        translation=_TRANSLATION,
    )

    assert unboosted_rows and boosted_rows
    unboosted_score = unboosted_rows[0][1]
    boosted_score = boosted_rows[0][1]
    assert boosted_score > unboosted_score
    assert boosted_score == pytest.approx(unboosted_score * 1.2)


async def test_semantic_topic_boost_uses_fractional_factor(seeded_repo):
    """The semantic builder must preserve 0.2 instead of binding it as bigint 0."""
    session = seeded_repo.session
    verse = await seeded_repo.get_verse(_BOOK_NAME, 3, 16, translation=_TRANSLATION)
    topic_id = await _topic_id(session, _TOPIC_NAME)
    await _link_verse_topic(session, verse.id, topic_id)

    unboosted_rows = await seeded_repo.search_verses_semantic_boosted(
        query_embedding=_seed_vector(),
        boost_topics=["faith"],
        translation=_TRANSLATION,
    )
    boosted_rows = await seeded_repo.search_verses_semantic_boosted(
        query_embedding=_seed_vector(),
        boost_topics=[_TOPIC_NAME],
        translation=_TRANSLATION,
    )

    assert unboosted_rows and boosted_rows
    assert boosted_rows[0][1] == pytest.approx(unboosted_rows[0][1] * 1.2)


async def test_topic_boost_factor_changes_the_score(seeded_repo):
    """The sweep is real, not decorative: two different factors against the
    same matching topic must produce the ``(1 + f)`` ratio, not the same
    number twice."""
    session = seeded_repo.session
    verse = await seeded_repo.get_verse(_BOOK_NAME, 3, 16, translation=_TRANSLATION)
    topic_id = await _topic_id(session, _TOPIC_NAME)
    await _link_verse_topic(session, verse.id, topic_id)

    low_rows = await seeded_repo.search_verses_hybrid_boosted(
        query_text="loved the world",
        query_embedding=_seed_vector(),
        boost_topics=[_TOPIC_NAME],
        topic_boost_factor=0.2,
        translation=_TRANSLATION,
    )
    high_rows = await seeded_repo.search_verses_hybrid_boosted(
        query_text="loved the world",
        query_embedding=_seed_vector(),
        boost_topics=[_TOPIC_NAME],
        topic_boost_factor=0.5,
        translation=_TRANSLATION,
    )

    assert low_rows and high_rows
    low_score = low_rows[0][1]
    high_score = high_rows[0][1]
    assert high_score > low_score
    assert high_score == pytest.approx(low_score / 1.2 * 1.5)


async def test_has_verse_topics_executes_against_real_db(seeded_repo):
    assert await seeded_repo.has_verse_topics() is False

    verse = await seeded_repo.get_verse(_BOOK_NAME, 3, 16, translation=_TRANSLATION)
    topic_id = await _topic_id(seeded_repo.session, _TOPIC_NAME)
    await _link_verse_topic(seeded_repo.session, verse.id, topic_id)

    assert await seeded_repo.has_verse_topics() is True
    assert await seeded_repo.has_verse_topics(translation=_TRANSLATION) is True
    assert await seeded_repo.has_verse_topics(translation="zzother") is False
