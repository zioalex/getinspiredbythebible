"""Allowlists for identifiers that clients supply (BITB-480).

Both values travel further than the request that carried them: the request ID into logs, traces
and SQL comments, the session ID into the shared rate limiter. Anything outside the allowlist is
dropped here, before other code sees it.

Standard library only: imported by ``middleware`` and ``scripture.database`` at start-up.
"""

import re

SESSION_ID_PATTERN = r"^[a-zA-Z0-9\-_]+$"
SESSION_ID_MAX_LENGTH = 64

REQUEST_ID_MAX_LENGTH = 64

_SESSION_ID_RE = re.compile(r"[a-zA-Z0-9\-_]+")
_REQUEST_ID_RE = re.compile(r"[a-zA-Z0-9._\-]+")


def _allowed(value: object, pattern: re.Pattern[str], max_length: int) -> str | None:
    if not isinstance(value, str) or len(value) > max_length:
        return None
    return value if pattern.fullmatch(value) else None


def clean_session_id(value: object) -> str | None:
    """Return ``value`` if it is a well-formed session ID, else None."""
    return _allowed(value, _SESSION_ID_RE, SESSION_ID_MAX_LENGTH)


def clean_request_id(value: object) -> str | None:
    """Return ``value`` if it is a well-formed request ID, else None."""
    return _allowed(value, _REQUEST_ID_RE, REQUEST_ID_MAX_LENGTH)
