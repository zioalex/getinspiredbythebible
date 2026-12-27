"""Validation for text taken from request bodies."""

from typing import Annotated

from pydantic import AfterValidator


def _require_utf8(value: str) -> str:
    """Reject text with unpaired surrogates, which a JSON escape can produce (BITB-483).

    The message deliberately does not repeat the value.
    """
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("Text must be valid Unicode") from None
    return value


# Use for ``str`` request fields that have no pydantic string constraint: constrained
# ones (max_length, pattern, ...) already reject such text.
Utf8Str = Annotated[str, AfterValidator(_require_utf8)]


def reject_nul(value: object) -> object:
    """Reject NUL characters, which PostgreSQL text columns cannot store (BITB-483).

    For use as a field validator; looks at strings and lists of strings.
    """
    items = value if isinstance(value, list) else [value]
    if any(isinstance(item, str) and "\x00" in item for item in items):
        raise ValueError("Text must not contain NUL characters")
    return value
