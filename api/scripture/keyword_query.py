"""Build the keyword half of hybrid search from content words (BITB-403).

``plainto_tsquery('simple', <raw message>)`` ANDs every word, including "help",
"me", "in", "my", so for a natural-language question no verse can ever match and
the keyword score is always 0. This module turns the message (plus the query
expansion text) into a list of *content* terms that the repository ORs together.

Two modes, chosen by language:

``tsquery``
    Terms go to Postgres' ``simple`` parser (so they are tokenised exactly as the
    stored ``verse_tsv`` vectors are) and are OR-joined, with prefix matching for
    longer words to absorb inflection (suffering/sufferings, страдание/страдания,
    Korean particles).
``substring``
    For Chinese (no word boundaries) and Arabic (agglutinated clitics): a verse
    scores by how many terms occur in its text as a substring.

Tokenisation splits on whitespace and Unicode punctuation/symbol categories --
not on ``\\w`` -- because ``\\w`` treats Devanagari vowel signs (category Mc/Mn) as
non-word characters and would shred Hindi words.

Known limits (documented, not hidden): German compounds are not split (Leidenszeit
will not match "Leid"); Arabic diacritics are stripped from the query only;
Chinese uses character bigrams, not a segmenter.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Literal

from scripture.stopwords import (
    ALL_STOPWORDS,
    AR_ARTICLE,
    AR_CLITICS,
    KO_PARTICLES,
    STOPWORDS,
    ZH_FUNCTION_CHARS,
    ZH_FUNCTION_PHRASES,
)

MAX_TERMS = 12
MIN_TOKEN_LEN = 2
# Prefix matching (``term:*``) only for tokens at least this long; Korean stems are
# short (2 syllables) and always carry a particle, so they prefix from 2.
PREFIX_MIN_LEN = 4
KO_PREFIX_MIN_LEN = 2

_SUBSTRING_LANGUAGES = frozenset({"ar", "zh"})
_HAN_RE = re.compile(r"[㐀-䶿一-鿿豈-﫿]")
_HAN_RUN_RE = re.compile(r"[㐀-䶿一-鿿豈-﫿]+")
_ARABIC_DIACRITICS = {c: None for c in [*range(0x064B, 0x0660), 0x0670, 0x0640]}
_ZH_PHRASES_LONGEST_FIRST = sorted(ZH_FUNCTION_PHRASES, key=len, reverse=True)


@dataclass(frozen=True)
class KeywordQuery:
    """Content terms for the keyword half of hybrid search."""

    mode: Literal["tsquery", "substring"]
    terms: list[str] = field(default_factory=list)
    prefix_min_len: int = PREFIX_MIN_LEN

    @property
    def text(self) -> str:
        """Terms joined by spaces: the single bound parameter for tsquery mode."""
        return " ".join(self.terms)


def _normalize(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _split(text: str) -> list[str]:
    """Split on whitespace and Unicode punctuation/symbol/control characters."""
    out: list[str] = []
    cur: list[str] = []
    for ch in text:
        cat = unicodedata.category(ch)
        if ch.isspace() or cat[0] in "PS" or cat in ("Cc", "Co", "Cn"):
            if cur:
                out.append("".join(cur))
                cur = []
        else:
            cur.append(ch)
    if cur:
        out.append("".join(cur))
    return out


def _zh_bigrams(token: str) -> list[str]:
    """Remove function phrases/characters from an unsegmented run, then emit
    overlapping 2-character terms from each remaining run."""
    for phrase in _ZH_PHRASES_LONGEST_FIRST:
        token = token.replace(phrase, " ")
    token = "".join(" " if ch in ZH_FUNCTION_CHARS else ch for ch in token)
    terms: list[str] = []
    for run in token.split():
        if len(run) == 2:
            terms.append(run)
        else:
            terms.extend(run[i : i + 2] for i in range(len(run) - 1))
    return terms


def _ko_stem(token: str) -> str:
    for particle in KO_PARTICLES:
        if token.endswith(particle) and len(token) - len(particle) >= 2:
            return token[: -len(particle)]
    return token


def _ar_stem(token: str) -> str:
    token = token.translate(_ARABIC_DIACRITICS)
    if len(token) > 5 and token.startswith(AR_ARTICLE):
        token = token[len(AR_ARTICLE) :]
    if len(token) >= 5 and token[0] in AR_CLITICS:
        token = token[1:]
        if len(token) > 5 and token.startswith(AR_ARTICLE):
            token = token[len(AR_ARTICLE) :]
    return token


def _terms_from(text: str, language: str, stop: frozenset[str]) -> list[str]:
    terms: list[str] = []
    for token in _split(_normalize(text)):
        if token in stop:
            continue
        if _HAN_RE.search(token):
            # Chinese-script text: bigrams. Non-Han characters in the same token
            # (digits, latin) are kept as their own terms.
            han = "".join(_HAN_RUN_RE.findall(token))
            rest = _HAN_RUN_RE.sub(" ", token).split()
            terms.extend(_zh_bigrams(han) if han else [])
            terms.extend(t for t in rest if len(t) >= MIN_TOKEN_LEN and t not in stop)
            continue
        if language == "ko":
            token = _ko_stem(token)
        elif language == "ar":
            token = _ar_stem(token)
        if token in stop or len(token) < MIN_TOKEN_LEN:
            continue
        terms.append(token)
    return terms


def build_keyword_query(
    text: str,
    language: str | None,
    extra_terms: Iterable[str] | str = (),
) -> KeywordQuery | None:
    """Return the content-word keyword query, or ``None`` when nothing is left.

    ``text`` is the user's message; ``extra_terms`` (query-expansion text) are
    appended after the user's own words so a cap drops expansion words first.
    ``language`` is an ISO 639-1 code; unknown codes use the union of every
    language's stop-words.
    """
    lang = (language or "").lower().split("-")[0]
    stop = STOPWORDS.get(lang, ALL_STOPWORDS)
    if isinstance(extra_terms, str):
        extra_terms = [extra_terms]

    ordered = _terms_from(text or "", lang, stop)
    for extra in extra_terms:
        ordered.extend(_terms_from(extra or "", lang, stop))

    seen: set[str] = set()
    terms: list[str] = []
    for term in ordered:
        if term not in seen:
            seen.add(term)
            terms.append(term)
        if len(terms) >= MAX_TERMS:
            break
    if not terms:
        return None

    has_han = any(_HAN_RE.search(t) for t in terms)
    mode: Literal["tsquery", "substring"] = (
        "substring" if lang in _SUBSTRING_LANGUAGES or has_han else "tsquery"
    )
    prefix = KO_PREFIX_MIN_LEN if lang == "ko" else PREFIX_MIN_LEN
    return KeywordQuery(mode=mode, terms=terms, prefix_min_len=prefix)
