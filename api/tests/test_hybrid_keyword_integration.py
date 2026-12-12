"""BITB-403: the keyword half of hybrid search scores questions, on a real database.

Runs the three hybrid builders (verses, topic-boosted verses, passages) against a live
Postgres + pgvector. Two rows share one embedding, so semantic similarity is identical;
only one contains the question's content word. The keyword half must therefore break the
tie in that row's favour -- which the old ``plainto_tsquery('simple', <raw question>)``
(an AND over "help & me & find & ...") could never do. Skips without Postgres/pgvector,
like ``test_hybrid_search_integration.py``; CI's ``backend-tests`` job provides one.
"""

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from config import settings
from scripture.database import get_async_database_url
from scripture.keyword_query import build_keyword_query
from scripture.models import Book, Chapter, Passage, Translation, Verse
from scripture.repository import ScriptureRepository

_TRANSLATION = "zzkw"
_BOOK_NAME = "ZZ Keyword Book"

# language -> (question, text containing a content word, unrelated text)
CASES = {
    "en": (
        "Help me find meaning in my suffering",
        "We rejoice in our suffering, knowing that suffering produces endurance.",
        "In the beginning the earth brought forth grass and herbs yielding seed.",
    ),
    "it": (
        "Aiutami a trovare un senso nella mia sofferenza",
        "Ci vantiamo anche nelle sofferenze, perché la sofferenza produce pazienza.",
        "Nel principio la terra produsse erba e piante che fanno seme.",
    ),
    "de": (
        "Hilf mir, einen Sinn in meinem Leid zu finden",
        "Denn ich halte dafür, dass das Leid dieser Zeit nicht ins Gewicht fällt.",
        "Am Anfang schuf Gott Himmel und Erde und alles Gras auf dem Feld.",
    ),
    "es": (
        "Ayúdame a encontrar sentido en mi sufrimiento",
        "Nos gloriamos en el sufrimiento, porque el sufrimiento produce paciencia.",
        "En el principio la tierra produjo hierba verde que da semilla.",
    ),
    "fr": (
        "Aide-moi à trouver du sens dans ma souffrance",
        "Nous nous glorifions dans la souffrance, car la souffrance produit la persévérance.",
        "Au commencement la terre produisit de la verdure et des herbes.",
    ),
    "pt": (
        "Ajude-me a encontrar sentido no meu sofrimento",
        "Gloriamo-nos no sofrimento, pois o sofrimento produz perseverança.",
        "No princípio a terra produziu erva verde que dá semente.",
    ),
    "ru": (
        "Помоги мне найти смысл в моём страдании",
        "Мы хвалимся в страдании, зная, что страдании терпение производит.",
        "В начале земля произрастила траву зелёную, сеющую семя.",
    ),
    "ar": (
        "ساعدني في إيجاد معنى لمعاناتي",
        "نفتخر أيضا في معاناتي لأن معاناتي تنتج صبرا.",
        "في البدء خلق الله السماوات والأرض وأنبتت الأرض عشبا.",
    ),
    "zh": (
        "帮我找到苦难的意义",
        "我们在苦难中也是欢欢喜喜的，因为知道苦难生忍耐。",
        "起初，地发生了青草和结种子的菜蔬。",
    ),
    "hi": (
        "मेरे दुख में अर्थ खोजने में मेरी मदद करें",
        "हम दुख में भी आनन्दित होते हैं क्योंकि दुख से धीरज उत्पन्न होता है।",
        "आदि में पृथ्वी ने हरी घास और बीज वाले पौधे उगाए।",
    ),
    "ko": (
        "고통 속에서 의미를 찾도록 도와주세요",
        "우리가 고통 중에도 즐거워하는 것은 고통이 인내를 이루는 줄 앎이라.",
        "태초에 땅이 풀과 씨 맺는 채소를 내었다.",
    ),
}


def _vec() -> list[float]:
    vec = [0.0] * settings.embedding_dimensions
    vec[0] = 1.0
    return vec


@pytest_asyncio.fixture
async def session():
    url, connect_args = get_async_database_url()
    engine = create_async_engine(url, poolclass=NullPool, connect_args=connect_args)
    try:
        async with engine.begin() as conn:
            present = await conn.scalar(text("SELECT to_regclass('public.verse_tsv')"))
            if present is None:
                await engine.dispose()
                pytest.skip("Test database has no Alembic schema (run `alembic upgrade head`).")
            await conn.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS verse_topics ("
                    "verse_id INTEGER REFERENCES verses(id) ON DELETE CASCADE, "
                    "topic_id INTEGER REFERENCES topics(id) ON DELETE CASCADE, "
                    "PRIMARY KEY (verse_id, topic_id))"
                )
            )
    except Exception as exc:
        await engine.dispose()
        pytest.skip(f"Postgres+pgvector not reachable: {exc}")

    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    sess = factory()
    await sess.begin()
    try:
        yield sess
    finally:
        await sess.rollback()
        await sess.close()
        await engine.dispose()


async def _seed(sess: AsyncSession, with_text: str, without_text: str) -> None:
    """Two verses and two passages with the same embedding; only one of each pair
    contains the content word."""
    book = Book(name=_BOOK_NAME, abbreviation="ZK", testament="new", position=998)
    chapter = Chapter(number=5, book=book)
    sess.add_all(
        [
            Translation(code=_TRANSLATION, name="KW", language="English", language_code="en"),
            book,
            chapter,
        ]
    )
    for number, body in ((1, with_text), (2, without_text)):
        sess.add(
            Verse(
                book=book,
                chapter=chapter,
                chapter_number=5,
                verse_number=number,
                text=body,
                translation=_TRANSLATION,
                embedding=_vec(),
            )
        )
    await sess.flush()
    for number, body in ((1, with_text), (2, without_text)):
        sess.add(
            Passage(
                title=f"ZZ KW passage {number}",
                start_book_id=book.id,
                start_chapter=5,
                start_verse=number,
                end_chapter=5,
                end_verse=number,
                text=body,
                embedding=_vec(),
            )
        )
    await sess.flush()


async def _run_all(repo, question, kq):
    """Run the three builders; returns {name: [(text, score), ...]} in rank order."""
    verses = await repo.search_verses_hybrid(
        query_text=question,
        query_embedding=_vec(),
        translation=_TRANSLATION,
        keyword_query=kq,
    )
    boosted = await repo.search_verses_hybrid_boosted(
        query_text=question,
        query_embedding=_vec(),
        boost_topics=["no-such-topic"],
        translation=_TRANSLATION,
        keyword_query=kq,
    )
    passages = await repo.search_passages_hybrid(
        query_text=question,
        query_embedding=_vec(),
        keyword_query=kq,
        limit=50,
    )
    return {
        "verses": [(v.text, s) for v, s in verses],
        "boosted": [(v.text, s) for v, s in boosted],
        # Passages are not translation-scoped; keep only this test's rows.
        "passages": [(p.text, s) for p, s in passages if p.title.startswith("ZZ KW passage")],
    }


@pytest.mark.parametrize("lang", list(CASES))
async def test_content_word_row_ranks_first_in_every_builder(session, lang):
    question, with_text, without_text = CASES[lang]
    await _seed(session, with_text, without_text)
    kq = build_keyword_query(question, lang)
    assert kq is not None

    results = await _run_all(ScriptureRepository(session), question, kq)

    for name, rows in results.items():
        scores = dict(rows)
        assert set(scores) == {with_text, without_text}, f"{lang}/{name}: both rows expected"
        assert rows[0][0] == with_text, f"{lang}/{name}: content-word row must rank first"
        assert scores[with_text] > scores[without_text], f"{lang}/{name}: score must be higher"


@pytest.mark.parametrize("lang", ["de", "zh"])
async def test_legacy_and_query_reproduces_the_tie(session, lang):
    """``keyword_query=None`` is the flag-off path: ``plainto_tsquery`` over the raw
    question ANDs every word, so the content word alone does not separate the rows and
    they stay tied. (``ts_rank`` is not strictly zero for an AND query -- a question that
    shares two or more words with a verse, as the English one does, still scores -- but
    function words count as much as content words, which is what BITB-403 removes.)"""
    question, with_text, without_text = CASES[lang]
    await _seed(session, with_text, without_text)

    results = await _run_all(ScriptureRepository(session), question, None)

    for name, rows in results.items():
        scores = [s for _, s in rows]
        assert len(scores) == 2, f"{lang}/{name}"
        assert scores[0] == pytest.approx(scores[1]), f"{lang}/{name}: expected a tie"


@pytest.mark.parametrize(
    "hostile",
    [
        "suffering' & | ! : * ( ) \\ <-> ; DROP TABLE verses; --",
        "suffering'); DELETE FROM verses; --",
        "suffering \\' | '' :* & !suffering",
    ],
)
async def test_hostile_text_is_inert(session, hostile):
    question, with_text, without_text = CASES["en"]
    await _seed(session, with_text, without_text)
    kq = build_keyword_query(hostile, "en")
    assert kq is not None

    results = await _run_all(ScriptureRepository(session), hostile, kq)

    for name, rows in results.items():
        assert rows[0][0] == with_text, name
    still_there = await session.scalar(
        text("SELECT count(*) FROM verses WHERE translation = :t").bindparams(t=_TRANSLATION)
    )
    assert still_there == 2


async def test_unmatched_terms_degrade_to_zero_keyword_score(session):
    """A query whose terms match nothing (NULL-free path) must not drop rows."""
    _, with_text, without_text = CASES["en"]
    await _seed(session, with_text, without_text)
    kq = build_keyword_query("zzzunmatchedterm", "en")

    results = await _run_all(ScriptureRepository(session), "zzzunmatchedterm", kq)

    for name, rows in results.items():
        assert len(rows) == 2, name


async def test_substring_mode_keeps_partial_matches_fractional(session):
    """Regression: the substring count must normalise as a fraction, not integer-divide.

    Verses matching 2 of 2, 1 of 2 and 0 of 2 terms must score 1.0, 0.5-ish (> 0) and 0;
    with a bigint count the 1-of-2 verse collapsed to 0 whenever another verse matched 2.
    """
    from scripture.keyword_query import KeywordQuery

    book = Book(name=_BOOK_NAME, abbreviation="ZK", testament="new", position=998)
    chapter = Chapter(number=5, book=book)
    session.add_all(
        [
            Translation(code=_TRANSLATION, name="KW", language="English", language_code="en"),
            book,
            chapter,
        ]
    )
    bodies = ["苦难 盼望 忍耐", "苦难 平安", "起初 神 创造"]
    for number, body in enumerate(bodies, start=1):
        session.add(
            Verse(
                book=book,
                chapter=chapter,
                chapter_number=5,
                verse_number=number,
                text=body,
                translation=_TRANSLATION,
                embedding=_vec(),
            )
        )
    await session.flush()
    kq = KeywordQuery(mode="substring", terms=["苦难", "盼望"])

    rows = await ScriptureRepository(session).search_verses_hybrid(
        query_text="x", query_embedding=_vec(), translation=_TRANSLATION, keyword_query=kq
    )
    scores = {v.text: s for v, s in rows}
    assert scores[bodies[0]] > scores[bodies[1]] > scores[bodies[2]]
