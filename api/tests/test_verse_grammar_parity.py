"""BITB-113 — contract test between the canonical verse-grammar JSON and the backend parser.

``tests/fixtures/verse_grammar.json`` (generated into the Android and web bundles by
``scripts/generate_localized_book_map.py``) and ``api/utils/verse_parser.py`` are NOT unified
by generation — unlike the frontend/Android copies, the backend's separator/range handling is
hand-written and held contradiction-free with the JSON by this test instead, for two
independent reasons (recorded in full in the BITB-113 story's "Scope Cut" section):

1. ``api/utils/verse_parser.py`` matches book names via a flat literal alternation of every
   known name (``ALL_BOOK_NAMES``, built from ``translation_registry.py``); it has no
   compositional "connector word" grammar to unify — "Song of Solomon" is one literal string
   in the registry, never assembled from a generic book-name + connector pattern the way
   ``versePatterns.ts`` / ``ChatMessageItem.kt`` build theirs. There is nothing to contract-test
   for connector words or the connector-repeat bound on the Python side.
2. Python's ``re`` module's ``\\d`` is Unicode-aware by default (unlike JS ``RegExp`` and
   Java/Kotlin ``Regex``, which need the explicit Devanagari/Eastern-Arabic ranges spelled
   out) — so ``verse_parser.py``'s ``cv_pattern`` never needed those ranges and gains nothing
   from a contract test on them either.

What Python *does* share literally with the JSON: the chapter/verse separator characters
(``:``, ``,``, fullwidth colon ``：``) and the range characters (``-``, en dash ``–``, fullwidth
tilde ``～``, wave dash ``〜``), embedded in ``verse_parser.py``'s module-level ``CV_PATTERN``.
This test imports that constant directly from ``verse_parser.py`` (rather than holding its
own hand-copied duplicate of the string) so a change to the real source is always what gets
checked against the JSON — a hand-copied literal would only ever be checked against itself,
silently passing even after the real parser's separator/range characters drifted from the
canonical JSON. This test asserts those characters match the JSON's
``chapter_verse_separators`` / ``range_separators`` values, mirroring how
``api/tests/test_localized_book_map_registry_parity.py`` holds
``translation_registry.py`` contradiction-free with the generated book map instead of
generating it.
"""

import json
import re
from pathlib import Path

from utils.verse_parser import (
    _BOUNDARY_PUNCTUATION,
    _DIGIT_GUARDED_OPENER,
    CV_PATTERN,
    _build_verse_pattern,
    extract_all_references,
)

_REPO_ROOT = Path(__file__).resolve().parents[2]
_JSON_PATH = _REPO_ROOT / "tests" / "fixtures" / "verse_grammar.json"

with open(_JSON_PATH, encoding="utf-8") as f:
    _GRAMMAR = json.load(f)

# The real cv_pattern fragment, imported directly from api/utils/verse_parser.py (the exact
# string _build_verse_pattern() embeds into _VERSE_PATTERN) — not a hand-copied duplicate, so
# a change to the real source is what gets checked below, not a copy of it.
_CV_PATTERN_SOURCE = CV_PATTERN


def test_chapter_verse_separators_match_canonical_json():
    """Every separator character asserted here must also be accepted by the compiled pattern
    — and nothing else must be accepted — so a hand-edit drifting the character class from the
    canonical JSON is caught."""
    expected = set(_GRAMMAR["chapter_verse_separators"])
    # Extract the separator character class from the cv_pattern source: `[:\,]`.
    match = re.search(r"\[([^\]]+)\]", _CV_PATTERN_SOURCE)
    assert match, f"could not find a character class in cv_pattern source: {_CV_PATTERN_SOURCE!r}"
    # Un-escape the class contents (only `\,` needs it here) to get the literal characters.
    actual = set(re.sub(r"\\(.)", r"\1", match.group(1)))
    assert actual == expected, (
        "api/utils/verse_parser.py's chapter/verse separator characters "
        f"{actual!r} do not match tests/fixtures/verse_grammar.json's "
        f"chapter_verse_separators {expected!r}"
    )


def test_range_separators_match_canonical_json():
    """Same as above, for the verse-range separator characters (hyphen, en dash)."""
    expected = set(_GRAMMAR["range_separators"])
    match = re.search(r"\[-([^\]]*)\]", _CV_PATTERN_SOURCE)
    assert (
        match
    ), f"could not find the range character class in cv_pattern source: {_CV_PATTERN_SOURCE!r}"
    actual = {"-"} | set(match.group(1))
    assert actual == expected, (
        "api/utils/verse_parser.py's range-separator characters "
        f"{actual!r} do not match tests/fixtures/verse_grammar.json's "
        f"range_separators {expected!r}"
    )


def test_compiled_pattern_accepts_every_canonical_separator_and_range_character():
    """End-to-end check: build a throwaway "Book <n><sep><n>[<range><n>]" string for every
    separator/range character in the canonical JSON and confirm the real compiled pattern
    (``_build_verse_pattern`` — the exact source ``_VERSE_PATTERN`` is compiled from) matches
    it. This is the integration-level guard: a contradiction here means the regex, not just a
    docstring's claim about it, has drifted from the canonical grammar."""
    compiled = re.compile(_build_verse_pattern(), re.IGNORECASE)

    for sep in _GRAMMAR["chapter_verse_separators"]:
        text = f"John 3{sep}16"
        assert compiled.search(text), f"compiled verse pattern rejected separator {sep!r}: {text!r}"

    for sep in _GRAMMAR["chapter_verse_separators"]:
        for rng in _GRAMMAR["range_separators"]:
            text = f"John 3{sep}16{rng}18"
            m = compiled.search(text)
            assert m, f"compiled verse pattern rejected range separator {rng!r}: {text!r}"
            assert m.group(4) == "18", (
                f"compiled verse pattern did not capture the range end for {text!r} "
                f"(sep={sep!r}, range={rng!r}): got group(4)={m.group(4)!r}"
            )


def test_non_canonical_separator_and_range_characters_are_rejected():
    """Negative case for the "nothing else must be accepted" claim in
    test_chapter_verse_separators_match_canonical_json's docstring, which — until now —
    was never actually checked. Characters absent from verse_grammar.json's
    chapter_verse_separators / range_separators must not be usable in their place."""
    compiled = re.compile(_build_verse_pattern(), re.IGNORECASE)

    non_canonical_separators = {";", "|", "~", ".", "_"} - set(_GRAMMAR["chapter_verse_separators"])
    assert non_canonical_separators, "fixture setup produced an empty negative test set"
    for sep in non_canonical_separators:
        text = f"John 3{sep}16"
        assert not compiled.search(text), (
            "compiled verse pattern accepted a non-canonical chapter/verse separator "
            f"{sep!r} (not in verse_grammar.json's chapter_verse_separators): {text!r}"
        )

    non_canonical_ranges = {"~", "..", "to", "_"} - set(_GRAMMAR["range_separators"])
    assert non_canonical_ranges, "fixture setup produced an empty negative test set"
    for rng in non_canonical_ranges:
        text = f"John 3:16{rng}18"
        m = compiled.search(text)
        # The range group is optional, so the match may still succeed on "John 3:16"
        # alone — what must never happen is the disallowed range character being
        # accepted as part of a captured range (i.e. group(4) becoming "18").
        if m:
            assert m.group(4) is None, (
                "compiled verse pattern accepted a non-canonical range separator "
                f"{rng!r} (not in verse_grammar.json's range_separators): {text!r} "
                f"captured group(4)={m.group(4)!r}"
            )


def test_every_canonical_non_ascii_digit_matches_and_converts():
    """``\\d`` is a superset of the JSON's ``non_ascii_digit_ranges`` (BITB-179): every digit in
    every canonical range must match the backend's digit class and convert with ``int()`` to the
    ASCII value its position in the range implies (so a reference stores ASCII ints)."""
    compiled = re.compile(_build_verse_pattern(), re.IGNORECASE)
    ranges = _GRAMMAR["non_ascii_digit_ranges"]
    assert ranges, "verse_grammar.json lists no non_ascii_digit_ranges"
    for entry in ranges:
        start, end = ord(entry["start"]), ord(entry["end"])
        assert end - start == 9, f"{entry['label']} is not a 10-digit range"
        for offset in range(10):
            ch = chr(start + offset)
            assert re.fullmatch(r"\d", ch), f"{entry['label']} digit {ch!r} not matched by \\d"
            assert int(ch) == offset
            m = compiled.search(f"John {ch}:{ch}")
            assert m, f"compiled verse pattern rejected {entry['label']} digit {ch!r}"
            assert (int(m.group(2)), int(m.group(3))) == (offset, offset)


def test_every_cjk_bracket_pair_is_a_valid_citation_boundary():
    """BITB-189: both the opening and the closing character of every canonical bracket pair
    must be accepted directly before a book name by the backend's whitelist lookbehind."""
    assert _GRAMMAR["cjk_bracket_pairs"]
    for pair in _GRAMMAR["cjk_bracket_pairs"]:
        for key in ("open", "close"):
            char = pair[key]
            refs = [str(r) for r in extract_all_references(f"x{char}约翰福音3:16")]
            assert refs == ["John 3:16"], f"{pair['label']} {key} {char!r} -> {refs}"


def test_chapter_and_verse_markers_match_canonical_json():
    """BITB-509: the marker characters in CV_PATTERN are exactly the canonical ones."""
    classes = [set(c) for c in re.findall(r"\[([^\]]+)\]", _CV_PATTERN_SOURCE)]
    assert set(_GRAMMAR["chapter_markers"]) in classes
    assert classes.count(set(_GRAMMAR["verse_markers"])) == 3  # two lookaheads and trailing

    compiled = re.compile(_build_verse_pattern(), re.IGNORECASE)
    for chapter_marker in _GRAMMAR["chapter_markers"]:
        for verse_marker in _GRAMMAR["verse_markers"]:
            text = f"John 3{chapter_marker} 16{verse_marker}"
            m = compiled.search(text)
            assert m and m.group(0) == text, text


_PUNCTUATION = _GRAMMAR["reference_opening_punctuation"]


def test_every_reference_opening_punctuation_mark_opens_a_reference():
    """BITB-524: a book name glued to any canonical mark is found."""
    for mark in _PUNCTUATION:
        refs = [str(r) for r in extract_all_references(f"x{mark}John 3:16")]
        assert refs == ["John 3:16"], f"{mark!r} -> {refs}"


def test_backend_punctuation_matches_canonical_json():
    """The backend's list is the canonical one minus the marks its Arabic and Devanagari
    ranges already cover; the ASCII full stop sits in the digit-guarded lookbehind."""
    covered_by_script_range = {
        m for m in _PUNCTUATION if re.match(r"[\u0600-\u06ff\u0900-\u097f]", m)
    }
    assert set(_BOUNDARY_PUNCTUATION) | {"."} == set(_PUNCTUATION) - covered_by_script_range
    assert "." in _DIGIT_GUARDED_OPENER
