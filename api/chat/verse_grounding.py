"""Post-generation scripture grounding.

The LLM is given verified verse text in the "Scripture Context" block, but it
sometimes volunteers a verse that was never retrieved and reconstructs its
wording from memory — producing a citation whose quoted text does not match the
real verse (e.g. Italian Isaiah 41:10 rendered with the non-word "io ti
fortirò"). Prompt rules alone (BITB-038) don't fully prevent this.

This module adds a mechanical safety net: after generation, every inline-quoted
verse is compared against the canonical text already resolved from the database,
and a fabricated or mismatched quote is rewritten to the canonical wording (the
reference and surrounding prose are preserved). A quote that is not the verse at
all (a prayer, a saying: BITB-513) is kept and the canonical wording is added
beside the reference instead. It is a pure function — all DB
access happens upstream in the caller — so it is fast and trivially testable.
"""

from __future__ import annotations

import difflib
import re
import unicodedata
from dataclasses import dataclass
from typing import Literal

from utils.loose_quote_guards import (
    introduces_prayer,
    invites_own_prayer,
    sentence_before,
)
from utils.verse_parser import (
    _HAN_CHAR,
    InlineQuote,
    VerseReference,
    extract_inline_quotes,
    extract_reference_mentions,
)

from .prompts import get_unresolved_verse_notice

UnresolvedBehavior = Literal["keep", "strip", "notice"]

# BITB-053: what pass 2 (unquoted-paraphrase grounding) does with a detection.
#   "off"    — pass 2 does not run at all.
#   "detect" — classify and report a Correction (applied=False) but never edit
#              the text; powers the measurement rollout before "append" is
#              trusted on live traffic (see docs/HOW-TO-ROLLOUT-PARAPHRASE-GROUNDING.md).
#   "append" — append the canonical verse text in quotes right after the reference.
ParaphraseMode = Literal["off", "detect", "append"]

# Quotes scoring at or above this normalized similarity to the canonical verse
# are treated as faithful. A verbatim quote with only punctuation/casing noise
# scores ~0.95+; reconstructed-from-memory text scores well below 0.6, so 0.90
# catches fabrications while leaving margin for diacritic/whitespace artifacts.
GROUNDING_SIMILARITY_THRESHOLD = 0.90
# Below this normalized length a quote is too short to judge reliably (high
# false-positive risk), so it is left untouched.
MIN_QUOTE_LEN = 12

# --- Is the quote an altered verse, or something else? (BITB-513) ---
# Share of the quote's character n-grams found in the verse; below it the quote is
# not the verse and is kept. Two random verses rarely reach 45% on trigrams. Han
# text carries far more per character, hence bigrams and a lower bar.
RESEMBLANCE_NGRAM = 3
RESEMBLANCE_THRESHOLD: float = 0.45
RESEMBLANCE_NGRAM_HAN = 2
RESEMBLANCE_THRESHOLD_HAN: float = 0.28

# --- Paraphrase detection thresholds (BITB-053) ---
# Minimum token-overlap ratio (|cand ∩ canon| / |canon|) for a sentence to be
# treated as paraphrasing the cited verse.  Calibrated across 11 languages so
# that morphologically rich languages (Italian, Russian, Arabic) still trigger
# on partial-stem overlap while pure commentary ("John 3:16 is about love")
# doesn't.  See BITB-053 for the per-language calibration table.
PARAPHRASE_SIMILARITY_THRESHOLD: float = 0.18
# Absolute minimum number of matching long tokens — prevents a single unusual
# word coincidentally pushing the ratio above threshold.
_PARAPHRASE_OVERLAP_ABS_MIN: int = 4
# Sentence must have at least this many long tokens to be a paraphrase candidate
# (short sentences like "See John 3:16." have too little signal either way).
_PARAPHRASE_MIN_CANDIDATE_WORDS: int = 4
# Only count tokens of this length or longer — drops the shortest, most common
# function words (≤2 chars: "is", "di", "de", "el"). Note 3-char words like "the"
# / "and" are still counted; the _PARAPHRASE_OVERLAP_ABS_MIN floor (not this
# length cutoff) is what stops stopword-only coincidences from triggering.
_OVERLAP_TOKEN_MIN_LEN: int = 3

_PUNCT_RE = re.compile(r"[^\w\s]", flags=re.UNICODE)
_WS_RE = re.compile(r"\s+")
_ELLIPSIS_RE = re.compile(r"(\.{3,}|…)")

# What may sit between a reference and the verse added beside it, including markdown
# bold / italic closers and the CJK / Korean "verse" suffix.
_REFERENCE_TAIL = re.compile(
    r"(?:[a-c](?![^\W\d_]))?"  # half verse: 4:6b
    r"(?:\s?[,，、–-]\s?\d{1,3}"  # more verses: 4:6, 7
    r"(?!\d|[:：,]\d|\.?\s*(?![节節절])[^\W\d_]|-[^\W\d_]))*"  # but not "4:6, 1. Petrus"
    r"[*節节절]*"
    r"(?:\]\([^()\s]*\)\**)?"  # rest of a markdown link
)
# Skipped backwards to reach the sentence before: spaces, sentence ends, markup.
_LEAD_TRIM = " \t\n\r\u3000.!?。！？؟।(（[*—–-"
_SINGLE_QUOTES: frozenset[str] = frozenset("'‘’")

# Closing half of verse_parser._BRACKET_TO_SPACE. Used to detect when a
# paraphrase append (inserted right after a reference) lands before a closing
# bracket — i.e. the reference was parenthesised so the canonical text nests
# inside it: (Isaia 41:10 ("Non temere…")). Cosmetic; measured via metrics.
_CLOSING_BRACKETS: frozenset[str] = frozenset(")]）】」』》")


def _append_lands_before_close_bracket(text: str, insert_pos: int) -> bool:
    """True if the next non-space char at *insert_pos* is a closing bracket.

    When that happens the paraphrase append would nest inside a parenthetical
    reference, producing awkward output like ``(Isaia 41:10 ("…"))``.
    """
    i = insert_pos
    while i < len(text) and text[i].isspace():
        i += 1
    return i < len(text) and text[i] in _CLOSING_BRACKETS


def _normalize_for_compare(s: str) -> str:
    """Normalize verse text for similarity comparison.

    Unicode-normalize (NFKC), casefold, drop ellipsis truncation markers, strip
    punctuation/quote marks, and collapse all whitespace (including newlines, so
    flattened poetry doesn't read as a mismatch).
    """
    s = unicodedata.normalize("NFKC", s)
    s = _ELLIPSIS_RE.sub(" ", s)
    s = _PUNCT_RE.sub(" ", s)
    s = _WS_RE.sub(" ", s)
    return s.casefold().strip()


@dataclass
class Correction:
    """A detected scripture-fidelity issue and what was done about it."""

    reference: str
    # "fabricated" | "mismatched" | "unresolved" | "paraphrased" | "unrelated"
    # ("unrelated": the quote was kept and the verse added beside it, BITB-513).
    reason: str
    original_quote: str
    corrected_quote: str | None  # None when no canonical text was available
    # Only meaningful for reason == "paraphrased": True when the canonical-text
    # append landed before a closing bracket (nested-parens artifact). BITB-053.
    bracketed: bool = False
    # False when the issue was only detected, not corrected in the text — a
    # "paraphrased" detection under paraphrase_mode="detect" (BITB-053), or any
    # loose pairing (BITB-502).
    applied: bool = True
    # True for a mismatch on a loose pairing (BITB-502): log-only, never edits.
    loose: bool = False


def _ref_keys(ref: VerseReference) -> list[tuple[str, int, int]]:
    """Canonical (book, chapter, verse) keys a reference covers, expanding ranges."""
    if ref.verse_end and ref.verse_end > ref.verse_start:
        return [
            (ref.book.lower(), ref.chapter, v) for v in range(ref.verse_start, ref.verse_end + 1)
        ]
    return [(ref.book.lower(), ref.chapter, ref.verse_start)]


def _canonical_text(ref: VerseReference, canonical_by_key: dict[tuple[str, int, int], str]) -> str:
    """Concatenate the canonical text for a reference (joined for ranges)."""
    parts = [canonical_by_key[k] for k in _ref_keys(ref) if k in canonical_by_key]
    return " ".join(p for p in parts if p).strip()


def _classify(quoted: str, canonical: str, in_context: bool) -> str | None:
    """Return a correction reason, or None when the quote is acceptable.

    A partial quote that is a substring of the canonical text is always
    acceptable — the model may legitimately quote only part of a verse.
    """
    if not canonical:
        return "unresolved"
    nq = _normalize_for_compare(quoted)
    if len(nq) < MIN_QUOTE_LEN:
        return None
    nc = _normalize_for_compare(canonical)
    if nq in nc:
        return None
    # The two quick ratios are upper bounds, so they only skip needless work.
    matcher = difflib.SequenceMatcher(None, nq, nc)
    if all(
        ratio() >= GROUNDING_SIMILARITY_THRESHOLD
        for ratio in (matcher.real_quick_ratio, matcher.quick_ratio, matcher.ratio)
    ):
        return None
    return "mismatched" if in_context else "fabricated"


def _ngrams(s: str, n: int) -> set[str]:
    return {s[i : i + n] for i in range(len(s) - n + 1)}


def _resembles(quoted: str, canonical: str) -> bool:
    """True when the quote reads as a (possibly altered) version of the verse."""
    han = bool(_HAN_CHAR.search(quoted))
    n = RESEMBLANCE_NGRAM_HAN if han else RESEMBLANCE_NGRAM
    threshold = RESEMBLANCE_THRESHOLD_HAN if han else RESEMBLANCE_THRESHOLD
    grams = _ngrams(_normalize_for_compare(quoted), n)
    if not grams:
        return False
    return len(grams & _ngrams(_normalize_for_compare(canonical), n)) / len(grams) >= threshold


def _reference_first(quote: InlineQuote) -> bool:
    return quote.ref_span[1] < quote.span[0]


def _between(text: str, quote: InlineQuote) -> str:
    """The text between a quote's marks and its reference, on whichever side that is."""
    if _reference_first(quote):
        return text[quote.ref_span[1] : quote.span[0] - 1]
    return text[quote.span[1] + 1 : quote.ref_span[0]]


def _is_own_prayer(text: str, quote: InlineQuote) -> bool:
    """True when the words after the reference invite the reader to pray the quote.

    Used when the verse has no text, so nothing could correct a wrong keep. A quote
    followed by its reference is attributed to it (BITB-523).
    """
    return _reference_first(quote) and invites_own_prayer(
        _between(text, quote), sentence_before(text, quote.ref_span[0])
    )


def _words_around(text: str, quote: InlineQuote) -> str:
    """The words that introduce a quote, without the reference itself.

    That is its sentence up to the quote and anything between quote and reference.
    When neither has any words, the sentence before introduces it.
    """
    ref_first = _reference_first(quote)
    between = _between(text, quote)
    lead_end = quote.ref_span[0] if ref_first else quote.span[0] - 1
    lead = sentence_before(text, lead_end)
    if not any(ch.isalpha() for ch in lead + between):
        above = text[:lead_end].rstrip(_LEAD_TRIM)
        lead = sentence_before(above, len(above))
    # Words inside an earlier quotation ("... by prayer ...") introduce nothing.
    lead = lead[max(lead.rfind(mark) for mark in _QUOTE_CHARS) + 1 :]
    return f"{lead} {between}"


def _shows_whole_verse(quoted: str, canonical: str) -> bool:
    """True when a faithful quote covers (nearly) all of the verse, not a fragment."""
    whole = len(_normalize_for_compare(canonical))
    return len(_normalize_for_compare(quoted)) >= GROUNDING_SIMILARITY_THRESHOLD * whole


def _token_overlap_ratio(candidate_norm: str, canonical_norm: str) -> tuple[float, int]:
    """Asymmetric token-set overlap: what fraction of canonical long tokens appear in candidate.

    Returns (ratio, absolute_count).  Order-independent, so morphological
    divergence (verb conjugation, declension) is handled gracefully.
    """
    cand_tokens = {w for w in candidate_norm.split() if len(w) >= _OVERLAP_TOKEN_MIN_LEN}
    canon_tokens = {w for w in canonical_norm.split() if len(w) >= _OVERLAP_TOKEN_MIN_LEN}
    if not canon_tokens or not cand_tokens:
        return 0.0, 0
    overlap = cand_tokens & canon_tokens
    return len(overlap) / len(canon_tokens), len(overlap)


# Characters that indicate a sentence already contains a quotation.
# If any appear in content_text the verse is already presented quoted
# (possibly non-adjacently), so the unquoted-paraphrase path is skipped.
#
# Only *unambiguous* quotation marks belong here. The single-quote/apostrophe
# forms (U+0027 ', U+2018 \u2018, U+2019 \u2019) are deliberately excluded: they double as
# in-word apostrophes in ordinary prose \u2014 French elision ("qu'il", "l'amour"),
# Italian ("l'uomo", "un'anima"), English possessives/contractions ("God's",
# "doesn't"). Treating them as quote markers made the paraphrase pass skip whole
# sentences in exactly the apostrophe-heavy languages it targets.
_QUOTE_CHARS: frozenset[str] = frozenset(
    [
        '"',
        "\u201c",
        "\u201d",
        "\u00ab",
        "\u00bb",
        "\u300c",
        "\u300d",
        "\u300e",
        "\u300f",
        "\u2039",
        "\u203a",
    ]
)


def _has_quotation(text: str) -> bool:
    """Return True if text contains any known quotation-mark character.

    Used by the paraphrase classifier: if the sentence already contains
    a quote char the verse text was likely already quoted (even if not
    adjacently), so we do not also trigger the paraphrase append path.
    """
    return any(c in _QUOTE_CHARS for c in text)


def _classify_paraphrase(content_text: str, canonical: str) -> bool:
    """Return True when *content_text* looks like an unquoted paraphrase of *canonical*.

    Uses token-overlap similarity rather than SequenceMatcher so that inflected
    forms in Italian / Russian / Arabic still produce meaningful signal even
    when surface forms differ from the canonical wording.
    """
    if not canonical or not content_text:
        return False
    content_norm = _normalize_for_compare(content_text)
    canonical_norm = _normalize_for_compare(canonical)
    meaningful = [w for w in content_norm.split() if len(w) >= _OVERLAP_TOKEN_MIN_LEN]
    if len(meaningful) < _PARAPHRASE_MIN_CANDIDATE_WORDS:
        return False
    ratio, abs_count = _token_overlap_ratio(content_norm, canonical_norm)
    return ratio >= PARAPHRASE_SIMILARITY_THRESHOLD and abs_count >= _PARAPHRASE_OVERLAP_ABS_MIN


def _apply_paraphrase_grounding(
    text: str,
    canonical_by_key: dict[tuple[str, int, int], str],
    handled_ref_keys: set[tuple[str, int, int]],
    edits: list[tuple[int, int, str]],
    corrections: list[Correction],
    mode: ParaphraseMode,
) -> None:
    """Pass 2: detect unquoted paraphrases and append canonical verse text (BITB-053).

    In "detect" mode the classifier runs in full (including the ``bracketed``
    computation) and a Correction is recorded with ``applied=False``, but no
    edit is queued — the response text is left untouched.
    """
    if mode == "off" or not canonical_by_key:
        return
    for mention in extract_reference_mentions(text):
        ref_key = (
            mention.reference.book.lower(),
            mention.reference.chapter,
            mention.reference.verse_start,
        )
        if ref_key in handled_ref_keys:
            continue
        canonical = _canonical_text(mention.reference, canonical_by_key)
        if not canonical:
            continue
        canonical_norm = _normalize_for_compare(canonical)
        sentence_norm = _normalize_for_compare(mention.sentence)
        if canonical_norm in sentence_norm:
            continue
        if _has_quotation(mention.content_text):
            continue
        if not _classify_paraphrase(mention.content_text, canonical):
            continue
        insert_pos = mention.ref_span[1]
        if mode == "append":
            edits.append((insert_pos, insert_pos, f' ("{canonical}")'))
        handled_ref_keys.add(ref_key)
        corrections.append(
            Correction(
                reference=str(mention.reference),
                reason="paraphrased",
                original_quote=mention.content_text,
                corrected_quote=canonical,
                bracketed=_append_lands_before_close_bracket(text, insert_pos),
                applied=mode == "append",
            )
        )


def _resolved_passages(canonical_by_key: dict[tuple[str, int, int], str]) -> list[str]:
    """Every resolved verse, plus each run of consecutive verses joined."""
    passages: list[str] = []
    run: list[str] = []
    previous: tuple[str, int, int] | None = None
    for key in sorted(canonical_by_key):
        if previous and key == (previous[0], previous[1], previous[2] + 1):
            run.append(canonical_by_key[key])
            passages.append(" ".join(run))
        else:
            run = [canonical_by_key[key]]
        passages.append(canonical_by_key[key])
        previous = key
    return passages


def _checkable_quotes(
    text: str, canonical_by_key: dict[tuple[str, int, int], str], language: str | None
) -> list[InlineQuote]:
    """Inline quotes grounding acts on.

    A loose pairing (BITB-502) is not certain enough to act on when its reference
    has no canonical text, or when the quote is faithful to any other resolved
    verse: it then belongs to that one.
    """
    passages = _resolved_passages(canonical_by_key)
    return [
        q
        for q in extract_inline_quotes(text, language)
        if not q.loose
        or (
            _canonical_text(q.reference, canonical_by_key)
            and (
                _classify(q.quoted_text, _canonical_text(q.reference, canonical_by_key), True)
                is None
                or all(_classify(q.quoted_text, p, True) is not None for p in passages)
            )
        )
    ]


def _canonical_by_key(resolved_verses: list) -> dict[tuple[str, int, int], str]:
    return {(v.book.lower(), v.chapter, v.verse): v.text for v in resolved_verses}


def count_checked_quotes(text: str, resolved_verses: list, language: str | None = None) -> int:
    """Number of inline quotes in ``text`` that grounding compares or reports."""
    return len(_checkable_quotes(text, _canonical_by_key(resolved_verses), language))


def _loose_correction(quote: InlineQuote, reason: str, canonical: str) -> Correction:
    """Log-only report for a loose pairing: too uncertain to edit on (BITB-502)."""
    return Correction(
        reference=str(quote.reference),
        reason=reason,
        original_quote=quote.quoted_text,
        corrected_quote=canonical,
        applied=False,
        loose=True,
    )


def _unresolved_edit(
    text: str, quote: InlineQuote, behavior: UnresolvedBehavior, language: str
) -> tuple[int, int, str] | None:
    if behavior == "strip":
        return _strip_edit(text, quote)
    if behavior == "notice":
        return quote.span[0], quote.span[1], get_unresolved_verse_notice(language)
    return None


def _apply_quote_grounding(
    text: str,
    canonical_by_key: dict[tuple[str, int, int], str],
    context_refs: set[tuple[str, int, int]],
    unresolved_behavior: UnresolvedBehavior,
    language: str,
    edits: list[tuple[int, int, str]],
    corrections: list[Correction],
) -> set[tuple[str, int, int]]:
    """Pass 1: check each inline quote against its verse.

    Returns the (book, chapter, verse_start) keys handled here, which the
    paraphrase pass must not process again.
    """
    handled_ref_keys: set[tuple[str, int, int]] = set()
    passages = _resolved_passages(canonical_by_key)
    shown: set[str] = set()  # references whose verse the answer already quotes
    kept: list[tuple[InlineQuote, str]] = []  # quotes that are not the verse
    for q in _checkable_quotes(text, canonical_by_key, language):
        ref = q.reference
        canonical = _canonical_text(ref, canonical_by_key)
        in_context = any(k in context_refs for k in _ref_keys(ref))
        reason = _classify(q.quoted_text, canonical, in_context)
        if q.loose:
            # Not marked handled, so pass 2 treats it as if the quote had not been paired.
            if reason is not None:
                corrections.append(_loose_correction(q, reason, canonical))
            continue
        handled_ref_keys.add((ref.book.lower(), ref.chapter, ref.verse_start))
        if reason is None:
            if _shows_whole_verse(q.quoted_text, canonical):
                shown.add(str(ref))
            continue
        if any(_classify(q.quoted_text, p, True) is None for p in passages) or (
            reason == "unresolved" and _is_own_prayer(text, q)
        ):
            # A correct quote of another cited verse, or (BITB-523) a prayer that is not
            # offered as the verse: neither is a fidelity issue.
            continue
        corrected: str | None = None
        if reason == "unresolved":
            # `corrected_quote` stays None even in "strip"/"notice" mode: it means
            # "canonical text substituted", not "text edited".
            edit = _unresolved_edit(text, q, unresolved_behavior, language)
        elif introduces_prayer(_words_around(text, q)) or not _resembles(q.quoted_text, canonical):
            kept.append((q, canonical))
            continue
        else:
            corrected = canonical
            shown.add(str(ref))
            edit = (q.span[0], q.span[1], canonical)
        if edit:
            edits.append(edit)
        corrections.append(
            Correction(
                reference=str(ref),
                reason=reason,
                original_quote=q.quoted_text,
                corrected_quote=corrected,
            )
        )
    _show_verse_beside(text, kept, shown, edits, corrections)
    return handled_ref_keys


def _verse_beside(text: str, quote: InlineQuote, canonical: str, pos: int) -> str:
    """The canonical verse, formatted for insertion at ``pos``."""
    opening, closing = text[quote.span[0] - 1], text[quote.span[1]]
    if opening in _SINGLE_QUOTES or closing in canonical:
        opening = closing = '"'
    verse = f"{opening}{canonical}{closing}"
    if not _append_lands_before_close_bracket(text, pos):
        return f" ({verse})"
    # Inside parentheses already: don't nest another pair.
    bracket = text[pos:].lstrip()[0]
    return f": {verse}" if bracket in ")]" else f"：{verse}"


def _show_verse_beside(
    text: str,
    kept: list[tuple[InlineQuote, str]],
    shown: set[str],
    edits: list[tuple[int, int, str]],
    corrections: list[Correction],
) -> None:
    """Add the real verse after the reference of each kept quote, once per reference.

    Runs after every quote is classified: a reference quoted faithfully (or
    corrected) anywhere in the answer needs nothing added.
    """
    answer = _normalize_for_compare(text)
    done = set(shown)
    for quote, canonical in kept:
        reference = str(quote.reference)
        if reference in done or _normalize_for_compare(canonical) in answer:
            continue
        tail = _REFERENCE_TAIL.match(text, quote.ref_span[1])
        pos = tail.end() if tail else quote.ref_span[1]
        # A digit here means the reference was matched only partly.
        if text[pos : pos + 1].isdigit() or any(start < pos < end for start, end, _ in edits):
            continue
        edits.append((pos, pos, _verse_beside(text, quote, canonical, pos)))
        done.add(reference)
        corrections.append(
            Correction(
                reference=reference,
                reason="unrelated",
                original_quote=quote.quoted_text,
                corrected_quote=canonical,
            )
        )


def ground_response(
    text: str,
    resolved_verses: list,
    context_refs: set[tuple[str, int, int]],
    *,
    unresolved_behavior: UnresolvedBehavior = "keep",
    language: str = "en",
    paraphrase_mode: ParaphraseMode = "append",
) -> tuple[str, list[Correction]]:
    """Correct fabricated/mismatched inline verse quotes in ``text``.

    A quote that does not match its verse is handled in this order (BITB-513):
    left alone when it is faithful to another cited verse; kept, with the real
    verse added after the reference (reason ``unrelated``), when the sentence
    introduces it as a prayer or the user's own words, or it shares too little text with the verse; otherwise replaced.

    A quote paired only loosely (introduced by connecting words, BITB-502) is
    log-only: a mismatch is reported with ``applied=False`` and ``loose=True``,
    and the text is never changed. ``corrected_quote`` then holds the canonical
    text it was compared with.

    Args:
        text: The full LLM response.
        resolved_verses: VerseResult objects already resolved from the DB for the
            cited references (reused — this function makes no DB calls).
        context_refs: (book, chapter, verse) keys that were in the Scripture
            Context, used to label a low-similarity quote ``fabricated`` (not
            provided) vs ``mismatched`` (provided but re-worded).
        unresolved_behavior: How to handle a reference that resolves to no DB
            text at all (BITB-054):
              "keep"   — leave the invented quotation untouched (default).
              "strip"  — remove the invented quotation, keeping the reference
                         and surrounding prose.
              "notice" — replace the invented quotation with a short localized
                         message ("this verse isn't available ... yet").
        language: ISO 639-1 language code used to localize the "notice" message.
            Ignored for "keep"/"strip".
        paraphrase_mode: What pass 2 does with unquoted paraphrases (BITB-053):
              "off"    — pass 2 does not run.
              "detect" — report a Correction (``applied=False``) but leave the
                         text untouched; used for the measurement rollout.
              "append" — append the canonical verse text in quotes after the
                         reference so the user sees the real wording (default,
                         so library/unit-test behaviour matches the flag-on path).

    Returns:
        (corrected_text, corrections). ``corrected_text`` is ``text`` unchanged
        when nothing needed fixing.
    """
    canonical_by_key = _canonical_by_key(resolved_verses)
    corrections: list[Correction] = []
    # (start, end, replacement) edits, applied right-to-left so offsets stay valid.
    edits: list[tuple[int, int, str]] = []

    # --- Pass 1: quoted-verse grounding ---
    handled_ref_keys = _apply_quote_grounding(
        text,
        canonical_by_key,
        context_refs,
        unresolved_behavior,
        language,
        edits,
        corrections,
    )

    # --- Pass 2: unquoted / paraphrased citation grounding (BITB-053) ---
    _apply_paraphrase_grounding(
        text, canonical_by_key, handled_ref_keys, edits, corrections, paraphrase_mode
    )

    if not edits:
        return text, corrections

    corrected_text = text
    for start, end, replacement in sorted(edits, key=lambda e: e[0], reverse=True):
        corrected_text = corrected_text[:start] + replacement + corrected_text[end:]
    return corrected_text, corrections


def _strip_edit(text: str, quote: InlineQuote) -> tuple[int, int, str]:
    """Edit that removes an invented quotation along with its surrounding marks,
    leaving the reference and prose intact."""
    start = quote.span[0]
    end = quote.span[1]
    # Drop the opening/closing quotation marks that bracket the span.
    if start > 0:
        start -= 1
    if end < len(text):
        end += 1
    return start, end, ""
