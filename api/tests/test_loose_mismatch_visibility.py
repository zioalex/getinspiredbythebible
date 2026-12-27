"""BITB-502 — log-only quote mismatches are counted per day and shown to the owner."""

import asyncio
import json
from datetime import UTC, date, datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import ProgrammingError

from reports.weekly_report import (
    MAX_MISMATCH_BOOKS,
    MismatchStats,
    _build_mismatch_stats,
    build_weekly_report,
    render_html,
    render_text,
)
from tests.test_chat_coverage import _make_chat_service
from tests.test_quote_grounding_connectors import CASES, IDS, _quote
from tests.test_verse_grounding import FakeVerse
from tests.test_weekly_report import NOW, _db_with, _result
from utils import loose_mismatches
from utils.loose_mismatches import LOOSE_MISMATCH_LOG_MESSAGE

_WORKBOOK = (
    Path(__file__).resolve().parents[2]
    / "deployment"
    / "azure-monitor"
    / "workbook-performance-dashboard.json"
)


def _session_factory(execute: AsyncMock) -> tuple[MagicMock, MagicMock]:
    session = MagicMock()
    session.execute = execute
    session.commit = AsyncMock()
    factory = MagicMock()
    factory.return_value.__aenter__ = AsyncMock(return_value=session)
    factory.return_value.__aexit__ = AsyncMock(return_value=False)
    return factory, session


async def _drain() -> None:
    await asyncio.gather(*loose_mismatches._PENDING)


def test_upsert_adds_to_the_existing_count():
    stmt = loose_mismatches.build_loose_mismatch_upsert(
        day=date(2026, 12, 26), language="ko", book="Joshua", reason="fabricated", count=2
    )
    sql = str(stmt.compile(dialect=postgresql.dialect()))
    assert "INSERT INTO loose_quote_mismatch_daily" in sql
    assert "ON CONFLICT (day, language, book, reason) DO UPDATE" in sql
    assert "SET count = (loose_quote_mismatch_daily.count + excluded.count)" in sql


@pytest.mark.asyncio
@pytest.mark.parametrize("lang,stored", [(c[0], c[0]) for c in CASES] + [("xx-evil", "other")])
async def test_record_groups_and_bounds_the_language(lang, stored):
    factory, session = _session_factory(AsyncMock())
    with patch("scripture.database.async_session_factory", factory):
        assert await loose_mismatches.record_loose_mismatches(
            lang, [("John", "mismatched"), ("John", "mismatched")]
        )
    (call,) = session.execute.await_args_list
    params = call.args[0].compile(dialect=postgresql.dialect()).params
    assert (params["language"], params["book"], params["reason"], params["count"]) == (
        stored,
        "John",
        "mismatched",
        2,
    )
    assert params["day"] == datetime.now(UTC).date()
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_record_swallows_a_missing_table():
    factory, session = _session_factory(AsyncMock(side_effect=RuntimeError("no such table")))
    with patch("scripture.database.async_session_factory", factory):
        ok = await loose_mismatches.record_loose_mismatches("en", [("John", "mismatched")])
    assert ok is False
    session.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_blocked_writes_hold_at_most_three_sessions():
    """A slow database must not let the count writes use up the connection pool."""
    release = asyncio.Event()
    open_sessions: list[int] = [0, 0]  # now, most at once

    class _Session:
        async def __aenter__(self):
            open_sessions[0] += 1
            open_sessions[1] = max(open_sessions)
            return self

        async def __aexit__(self, *_exc):
            open_sessions[0] -= 1

        async def execute(self, _stmt):
            await release.wait()

        async def commit(self):
            pass

    with patch("scripture.database.async_session_factory", _Session):
        for _ in range(50):
            loose_mismatches.schedule_loose_mismatches("en", [("John", "mismatched")])
        assert len(loose_mismatches._PENDING) == loose_mismatches.MAX_PENDING_WRITES == 10
        for _ in range(5):
            await asyncio.sleep(0)
        assert open_sessions == [3, 3]
        release.set()
        await _drain()
    assert open_sessions == [0, 3]


@pytest.mark.asyncio
@pytest.mark.parametrize("lang,lead,quoted,ref,canonical", CASES, ids=IDS)
async def test_grounding_counts_without_waiting_for_the_write(lang, lead, quoted, ref, canonical):
    text = lead + _quote(lang, quoted)
    service, _, _ = _make_chat_service()
    release = asyncio.Event()

    async def _stuck(*_args):
        await release.wait()
        raise RuntimeError("database down")

    factory, session = _session_factory(AsyncMock(side_effect=_stuck))
    with patch("scripture.database.async_session_factory", factory):
        out, _ = await service._apply_verse_grounding(
            text, None, "t", lang, resolved_verses=[FakeVerse(*ref, canonical)]
        )
        assert out == text  # returned while the write is still blocked
        assert len(loose_mismatches._PENDING) == 1
        release.set()
        await _drain()
    params = session.execute.await_args.args[0].compile(dialect=postgresql.dialect()).params
    assert (params["language"], params["book"]) == (lang, ref[0])


@pytest.mark.asyncio
async def test_recovery_path_does_not_count_twice():
    service, _, _ = _make_chat_service()
    lang, lead, quoted, ref, canonical = CASES[0]
    with patch("chat.service.schedule_loose_mismatches") as schedule:
        await service._apply_verse_grounding(
            lead + _quote(lang, quoted),
            None,
            "t",
            lang,
            resolved_verses=[FakeVerse(*ref, canonical)],
            record_counts=False,
        )
    schedule.assert_not_called()


# (language, book, reason, this week, previous week)
ROWS = [(c[0], "John", "mismatched", i + 1, 1) for i, c in enumerate(CASES)]


@pytest.mark.asyncio
async def test_weekly_report_shows_counts_delta_and_where_to_read():
    db = _db_with(
        [_result(all_=[])] * 3
        + [_result(one_=(0, 0, 0, 0, 0)), _result(all_=[])]
        + [_result(scalar_=0)] * 2
        + [_result(all_=[]), _result(all_=ROWS)]
    )
    report = await build_weekly_report(db, now=NOW)
    params = db.execute.await_args_list[-1].args[1]
    assert (str(params["prev_first_day"]), str(params["first_day"])) == (
        "2026-05-26",
        "2026-06-02",
    )
    text_out, html_out = render_text(report), render_html(report)
    total = sum(r[3] for r in ROWS)
    for out in (text_out, html_out):
        assert "were NOT changed" in out
        assert "set Time Range to 7 days" in out
        assert LOOSE_MISMATCH_LOG_MESSAGE in out
        assert f"+{total - 11} vs. previous 11" in out
    assert "SCRIPTURE QUOTE MISMATCHES (LOG ONLY)" in text_out
    assert "Scripture quote mismatches (log only)" in html_out
    for index, case in enumerate(CASES):
        assert f"    {case[0]}: {index + 1}" in text_out
        assert f">{case[0]}</td>" in html_out
    assert "John: " in text_out and "mismatched: " in text_out


@pytest.mark.asyncio
async def test_weekly_report_tolerates_missing_mismatch_table():
    class MissingTableError(Exception):
        pgcode = "42P01"

    results = (
        [_result(all_=[])] * 3
        + [_result(one_=(0, 0, 0, 0, 0)), _result(all_=[])]
        + [_result(scalar_=0)] * 2
        + [_result(all_=[]), ProgrammingError("SELECT", {}, MissingTableError("missing"))]
    )
    db = _db_with(results)
    db.rollback = AsyncMock()
    report = await build_weekly_report(db, now=NOW)
    assert report.mismatches.available is False
    db.rollback.assert_awaited_once()
    for out in (render_text(report), render_html(report)):
        assert "loose_quote_mismatch_daily table not found" in out
        assert "were NOT changed" in out


@pytest.mark.asyncio
async def test_section_is_shown_when_there_is_nothing_to_count():
    db = _db_with(
        [_result(all_=[])] * 3
        + [_result(one_=(0, 0, 0, 0, 0)), _result(all_=[])]
        + [_result(scalar_=0)] * 2
        + [_result(all_=[])] * 2
    )
    report = await build_weekly_report(db, now=NOW)
    assert report.mismatches == MismatchStats()
    assert "Total: 0 (+0 vs. previous 0)" in render_text(report)
    assert "Total: 0 (+0 vs. previous 0)" in render_html(report)


def test_book_list_is_capped_and_previous_only_rows_are_not_listed():
    rows = [("en", f"Book{i}", "mismatched", 1, 0) for i in range(MAX_MISMATCH_BOOKS + 3)]
    stats = _build_mismatch_stats(rows + [("it", "Jude", "fabricated", None, 4)])
    assert len(stats.by_book) == MAX_MISMATCH_BOOKS
    assert stats.by_language == [("en", MAX_MISMATCH_BOOKS + 3)]
    assert stats.total_prev == 4


def test_workbook_shows_the_metric_and_the_example_log_lines():
    group = next(
        item["content"]
        for item in json.loads(_WORKBOOK.read_text(encoding="utf-8"))["items"]
        if "quote mismatches" in item.get("content", {}).get("title", "")
    )
    queries = [i["content"]["query"] for i in group["items"] if "query" in i["content"]]
    metric, logs = queries
    assert "set Time Range to 7 days" in group["items"][0]["content"]["json"]
    assert 'name == "chat.verse_grounding.loose_mismatches"' in metric
    for dimension in ("language", "book", "reason"):
        assert f'customDimensions["{dimension}"]' in metric
    assert f'message == "{LOOSE_MISMATCH_LOG_MESSAGE}"' in logs
    for field in ("language", "reference", "reason", "original_quote", "canonical_quote"):
        assert f'customDimensions["{field}"]' in logs
