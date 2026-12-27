"""Daily count of log-only verse-quote mismatches (BITB-502).

``schedule_loose_mismatches`` increments ``loose_quote_mismatch_daily`` in a
background task with its own database session, so a failure (including a missing
table) can neither delay nor break the answer, nor poison the request's
transaction. Only counts are stored, never answer or quote text.
"""

import asyncio
from collections import Counter
from datetime import UTC, date, datetime

from sqlalchemy.dialects.postgresql import insert

from feedback.models import LooseQuoteMismatchDaily
from utils.logging_config import get_logger

logger = get_logger(__name__)

# The log line carrying the example (reference, quote, verse). The weekly report tells the
# reader to search for it and the Azure workbook queries it.
LOOSE_MISMATCH_LOG_MESSAGE = "Scripture mismatch after connecting words detected (not corrected)"

# The language comes from the client, so anything unsupported is stored as "other".
_LANGUAGES = frozenset({"en", "it", "de", "es", "fr", "pt", "ar", "ru", "zh", "hi", "ko"})
# Same limits as retrieval-miss capture (feedback/retrieval_misses.py): unfinished writes are
# bounded so an outage cannot pile up tasks, and only a few hold a pooled connection at once.
MAX_PENDING_WRITES = 10  # <= DB pool size
MAX_CONCURRENT_WRITES = 3
_PENDING: set[asyncio.Task] = set()
_SEMAPHORE: tuple[asyncio.AbstractEventLoop, asyncio.Semaphore] | None = None


def _write_semaphore() -> asyncio.Semaphore:
    """Per-event-loop semaphore limiting concurrent background DB writes."""
    global _SEMAPHORE
    loop = asyncio.get_running_loop()
    if _SEMAPHORE is None or _SEMAPHORE[0] is not loop:
        _SEMAPHORE = (loop, asyncio.Semaphore(MAX_CONCURRENT_WRITES))
    return _SEMAPHORE[1]


def build_loose_mismatch_upsert(*, day: date, language: str, book: str, reason: str, count: int):
    """The atomic upsert statement (separate so tests can compile it)."""
    stmt = insert(LooseQuoteMismatchDaily).values(
        day=day, language=language, book=book, reason=reason, count=count
    )
    return stmt.on_conflict_do_update(
        index_elements=[
            LooseQuoteMismatchDaily.day,
            LooseQuoteMismatchDaily.language,
            LooseQuoteMismatchDaily.book,
            LooseQuoteMismatchDaily.reason,
        ],
        set_={"count": LooseQuoteMismatchDaily.count + stmt.excluded["count"]},
    )


async def record_loose_mismatches(language: str, mismatches: list[tuple[str, str]]) -> bool:
    """Add ``(book, reason)`` mismatches to today's (UTC) rows. Never raises."""
    try:
        from scripture.database import async_session_factory

        day = datetime.now(UTC).date()
        language = language if language in _LANGUAGES else "other"
        async with _write_semaphore(), async_session_factory() as session:
            # Sorted so concurrent writers lock rows in the same order.
            for (book, reason), count in sorted(Counter(mismatches).items()):
                await session.execute(
                    build_loose_mismatch_upsert(
                        day=day,
                        language=language,
                        book=book[:32],
                        reason=reason[:16],
                        count=count,
                    )
                )
            await session.commit()
        return True
    except Exception as exc:  # noqa: BLE001 - telemetry must never fail the request
        logger.warning(
            "loose_quote_mismatch_daily upsert failed", extra={"error": type(exc).__name__}
        )
        return False


def schedule_loose_mismatches(language: str, mismatches: list[tuple[str, str]]) -> None:
    """Persist in a background task. Never raises, never awaits."""
    if not mismatches or len(_PENDING) >= MAX_PENDING_WRITES:
        return
    try:
        task = asyncio.create_task(record_loose_mismatches(language, mismatches))
        _PENDING.add(task)
        task.add_done_callback(_PENDING.discard)
    except Exception as exc:  # noqa: BLE001
        logger.debug("loose mismatch scheduling failed: %s", type(exc).__name__)
