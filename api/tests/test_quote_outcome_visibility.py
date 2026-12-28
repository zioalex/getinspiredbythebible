"""BITB-528 — kept and replaced quotes are counted per day and shown to the owner."""

import asyncio
import json
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import ProgrammingError

from chat.service import FinalizeRequest
from chat.verse_grounding import Correction
from reports.weekly_report import MismatchStats, build_weekly_report, render_html, render_text
from scripture.search import VerseResult
from tests.test_chat_coverage import _make_chat_service
from tests.test_loose_mismatch_visibility import _WORKBOOK, _drain, _session_factory
from tests.test_quote_grounding_connectors import CASES, IDS
from tests.test_quote_kept_when_unrelated import LANGS, _prayer_text, _verses
from tests.test_verse_grounding import FakeVerse
from tests.test_weekly_report import NOW, _db_with, _result
from utils import loose_mismatches
from utils.loose_mismatches import (
    KEPT_QUOTE_LOG_MESSAGE,
    LOOSE_MISMATCH_LOG_MESSAGE,
    REPLACED_QUOTE_LOG_MESSAGE,
    quote_outcomes,
)


def _correction(reason: str, **kwargs) -> Correction:
    fields = {
        "reference": "1 John 4:8",
        "original_quote": "a quote",
        "corrected_quote": "the verse",
        **kwargs,
    }
    return Correction(reason=reason, **fields)


def _replaced_answer(case) -> str:
    """An answer with an altered verse (its start, then other words) after the reference."""
    _lang, _lead, quoted, (book, chapter, verse), canonical = case
    cut = len(canonical) * 7 // 10
    altered = canonical[:cut] + quoted[: len(canonical) - cut]
    return f'{book} {chapter}:{verse}: "{altered}"'


def _written(session) -> list[tuple[str, str, str, int]]:
    rows = []
    for call in session.execute.await_args_list:
        p = call.args[0].compile(dialect=postgresql.dialect()).params
        rows.append((p["language"], p["book"], p["reason"], p["count"]))
    return rows


@pytest.mark.parametrize(
    "reason,outcome",
    [("unrelated", "kept"), ("fabricated", "replaced"), ("mismatched", "replaced")],
)
def test_mapping_counts_changed_quotes(reason, outcome):
    assert quote_outcomes([_correction(reason)]) == [("1 John", outcome)]


@pytest.mark.parametrize(
    "correction",
    [
        _correction("paraphrased"),
        _correction("unresolved"),
        _correction("unresolved", corrected_quote=None),
        _correction("fabricated", corrected_quote=None),
        _correction("mismatched", applied=False),
        _correction("mismatched", loose=True, applied=False),
        _correction("fabricated", loose=True),
    ],
)
def test_mapping_ignores_everything_else(correction):
    assert quote_outcomes([correction]) == []


@pytest.mark.asyncio
@pytest.mark.parametrize("case", CASES, ids=IDS)
async def test_replaced_quote_is_counted(case):
    lang, _, _, ref, canonical = case
    service, _, _ = _make_chat_service()
    factory, session = _session_factory(AsyncMock())
    text = _replaced_answer(case)
    with patch("scripture.database.async_session_factory", factory):
        out, corrections = await service._apply_verse_grounding(
            text, None, "t", lang, resolved_verses=[FakeVerse(*ref, canonical)]
        )
        await _drain()
    assert out != text
    assert [c.reason for c in corrections] == ["fabricated"]
    assert _written(session) == [(lang, ref[0], "replaced", 1)]


@pytest.mark.asyncio
@pytest.mark.parametrize("lang", LANGS)
async def test_kept_quote_is_counted_and_logged(lang):
    service, _, _ = _make_chat_service()
    factory, session = _session_factory(AsyncMock())
    with (
        patch("scripture.database.async_session_factory", factory),
        patch("chat.service.logger") as log,
    ):
        await service._apply_verse_grounding(
            _prayer_text(lang), None, "t", lang, resolved_verses=_verses(lang)
        )
        await _drain()
    assert _written(session) == [(lang, "Philippians", "kept", 1)]
    assert KEPT_QUOTE_LOG_MESSAGE in [c.args[0] for c in log.info.call_args_list]


@pytest.mark.asyncio
async def test_loose_and_corrected_quotes_share_one_scheduled_call():
    service, _, _ = _make_chat_service()
    corrections = [
        _correction("mismatched", loose=True, applied=False),
        _correction("unrelated"),
        _correction("fabricated"),
    ]
    with (
        patch("chat.service.ground_response", return_value=("x", corrections)),
        patch("chat.service.schedule_loose_mismatches") as schedule,
    ):
        await service._apply_verse_grounding("x", None, "t", "en", resolved_verses=[])
    schedule.assert_called_once_with(
        "en", [("1 John", "mismatched"), ("1 John", "kept"), ("1 John", "replaced")]
    )


@pytest.mark.asyncio
async def test_no_counting_on_the_recovery_path():
    service, _, _ = _make_chat_service()
    with (
        patch("chat.service.ground_response", return_value=("x", [_correction("unrelated")])),
        patch("chat.service.schedule_loose_mismatches") as schedule,
    ):
        await service._apply_verse_grounding(
            "x", None, "t", "en", resolved_verses=[], record_counts=False
        )
    schedule.assert_not_called()


@pytest.mark.asyncio
async def test_slow_failing_write_does_not_affect_the_answer():
    case = CASES[0]
    lang, _, _, ref, canonical = case
    service, _, _ = _make_chat_service()
    release = asyncio.Event()

    async def _stuck(*_args):
        await release.wait()
        raise RuntimeError("database down")

    factory, session = _session_factory(AsyncMock(side_effect=_stuck))
    with patch("scripture.database.async_session_factory", factory):
        out, _ = await service._apply_verse_grounding(
            _replaced_answer(case), None, "t", lang, resolved_verses=[FakeVerse(*ref, canonical)]
        )
        assert canonical in out  # returned while the write is still blocked
        assert len(loose_mismatches._PENDING) == 1
        release.set()
        await _drain()
    session.commit.assert_not_awaited()


# (language, book, reason, this week, previous week)
ROWS = [
    ("en", "John", "mismatched", 2, 1),
    ("it", "Jude", "kept", 3, 1),
    ("zh", "Romans", "replaced", 4, 5),
]


def _report_db(last):
    return _db_with(
        [_result(all_=[])] * 3
        + [_result(one_=(0, 0, 0, 0, 0)), _result(all_=[])]
        + [_result(scalar_=0)] * 2
        + [_result(all_=[]), last]
    )


@pytest.mark.asyncio
async def test_report_shows_both_sections_with_separate_totals():
    report = await build_weekly_report(_report_db(_result(all_=ROWS)), now=NOW)
    assert (report.mismatches.total, report.mismatches.total_prev) == (2, 1)
    assert report.mismatches.by_reason == [("mismatched", 2)]
    assert report.mismatches.by_language == [("en", 2)]
    assert (report.quote_outcomes.total, report.quote_outcomes.total_prev) == (7, 6)
    assert report.quote_outcomes.by_reason == [("replaced", 4), ("kept", 3)]
    assert report.quote_outcomes.by_book == [("Romans", 4), ("Jude", 3)]

    text_out, html_out = render_text(report), render_html(report)
    assert "SCRIPTURE QUOTE MISMATCHES (LOG ONLY)" in text_out
    assert "SCRIPTURE QUOTES CORRECTED" in text_out
    assert "<h3>Scripture quotes corrected</h3>" in html_out
    assert "By outcome:\n    replaced: 4\n    kept: 3" in text_out
    for out in (text_out, html_out):
        assert "were NOT changed" in out
        assert "WERE changed" in out
        assert "Total: 7 (+1 vs. previous 6)" in out
        assert "Total: 2 (+1 vs. previous 1)" in out
        for message in (REPLACED_QUOTE_LOG_MESSAGE, KEPT_QUOTE_LOG_MESSAGE):
            assert message in out
        assert LOOSE_MISMATCH_LOG_MESSAGE in out


@pytest.mark.asyncio
async def test_report_zero_state():
    report = await build_weekly_report(_report_db(_result(all_=[])), now=NOW)
    assert report.quote_outcomes == MismatchStats()
    for out in (render_text(report), render_html(report)):
        assert out.count("Total: 0 (+0 vs. previous 0)") >= 2
        assert "WERE changed" in out


@pytest.mark.asyncio
async def test_report_tolerates_a_missing_table():
    class MissingTableError(Exception):
        pgcode = "42P01"

    db = _report_db(ProgrammingError("SELECT", {}, MissingTableError("missing")))
    db.rollback = AsyncMock()
    report = await build_weekly_report(db, now=NOW)
    assert report.quote_outcomes.available is False
    assert report.window_end == datetime(2026, 6, 8, 18, 0, tzinfo=UTC)
    for out in (render_text(report), render_html(report)):
        assert out.count("loose_quote_mismatch_daily table not found") == 2
        assert "WERE changed" in out


def test_workbook_shows_the_metric_and_the_example_log_lines():
    group = next(
        item["content"]
        for item in json.loads(_WORKBOOK.read_text(encoding="utf-8"))["items"]
        if "quotes corrected" in item.get("content", {}).get("title", "")
    )
    metric, logs = [i["content"]["query"] for i in group["items"] if "query" in i["content"]]
    explanation = group["items"][0]["content"]["json"]
    assert "set Time Range to 7 days" in explanation
    assert 'name == "chat.verse_grounding.corrections"' in metric
    for dimension in ("language", "book", "reason"):
        assert f'customDimensions["{dimension}"]' in metric
    for query in (metric, logs):
        assert 'Reason in ("unrelated", "fabricated", "mismatched")' in query
    assert f'message in ("{REPLACED_QUOTE_LOG_MESSAGE}", "{KEPT_QUOTE_LOG_MESSAGE}")' in logs
    for field in ("language", "reference", "reason", "original_quote", "corrected_quote"):
        assert f'customDimensions["{field}"]' in logs
    for message in (REPLACED_QUOTE_LOG_MESSAGE, KEPT_QUOTE_LOG_MESSAGE):
        assert message in explanation


@pytest.mark.asyncio
async def test_replaced_quote_is_logged_with_the_message_the_readers_search_for():
    case = CASES[0]
    service, _, _ = _make_chat_service()
    with patch("chat.service.logger") as log, patch("chat.service.schedule_loose_mismatches"):
        await service._apply_verse_grounding(
            _replaced_answer(case),
            None,
            "t",
            case[0],
            resolved_verses=[FakeVerse(*case[3], case[4])],
        )
    assert [c.args[0] for c in log.warning.call_args_list] == [REPLACED_QUOTE_LOG_MESSAGE]


@pytest.mark.asyncio
async def test_finalize_corrects_the_answer_without_counting_it_again():
    case = CASES[0]
    book, chapter, verse = case[3]
    service, _, _ = _make_chat_service()
    service.search_service = AsyncMock()
    service.search_service.get_verse.return_value = VerseResult(
        reference=f"{book} {chapter}:{verse}",
        text=case[4],
        book=book,
        chapter=chapter,
        verse=verse,
        translation="kjv",
    )
    request = FinalizeRequest(message="Hi", assistant_text=_replaced_answer(case), reason="eof")
    with patch("chat.service.schedule_loose_mismatches") as schedule:
        result = await service.finalize(request)
    assert case[4] in result["corrected_message"]
    schedule.assert_not_called()
