"""
Verse reference and prayer pattern parser.

Detects Bible verse references and famous prayer names in user messages
to enable direct lookup instead of relying solely on semantic search.
"""

import re
from collections.abc import Collection
from dataclasses import dataclass

from utils.book_names import normalize_book_name
from utils.chinese_script import normalize_traditional_to_simplified
from utils.loose_quote_guards import (
    has_guard_word,
    is_closing_mark,
    sentence_after,
    sentence_before,
)
from utils.translation_registry import EXTRA_REVERSE_MAPPINGS, TRANSLATION_REGISTRY

# All book names in all languages (for pattern matching).
# Built dynamically from TRANSLATION_REGISTRY — adding a new translation to
# translation_registry.py automatically includes it here.
ALL_BOOK_NAMES: set[str] = set()
for _book_map in TRANSLATION_REGISTRY.values():
    if _book_map is not None:
        ALL_BOOK_NAMES.update(_book_map.keys())  # English (same keys in every map)
        ALL_BOOK_NAMES.update(_book_map.values())  # localized names
# Also include alias/variant forms (e.g. Russian genitive citation forms)
ALL_BOOK_NAMES.update(EXTRA_REVERSE_MAPPINGS.keys())

# Common abbreviations for book names
BOOK_ABBREVIATIONS = {
    # English abbreviations
    "gen": "Genesis",
    "ex": "Exodus",
    "exod": "Exodus",
    "lev": "Leviticus",
    "num": "Numbers",
    "deut": "Deuteronomy",
    "josh": "Joshua",
    "judg": "Judges",
    "ps": "Psalms",
    "psa": "Psalms",
    "psalm": "Psalms",
    "prov": "Proverbs",
    "eccl": "Ecclesiastes",
    "isa": "Isaiah",
    "jer": "Jeremiah",
    "lam": "Lamentations",
    "ezek": "Ezekiel",
    "dan": "Daniel",
    "hos": "Hosea",
    "mic": "Micah",
    "nah": "Nahum",
    "hab": "Habakkuk",
    "zeph": "Zephaniah",
    "hag": "Haggai",
    "zech": "Zechariah",
    "mal": "Malachi",
    "matt": "Matthew",
    "mt": "Matthew",
    "mk": "Mark",
    "lk": "Luke",
    "jn": "John",
    "joh": "John",
    "acts": "Acts",
    "rom": "Romans",
    "cor": "Corinthians",  # Needs number prefix handling
    "gal": "Galatians",
    "eph": "Ephesians",
    "phil": "Philippians",
    "col": "Colossians",
    "thess": "Thessalonians",  # Needs number prefix handling
    "tim": "Timothy",  # Needs number prefix handling
    "pet": "Peter",  # Needs number prefix handling
    "heb": "Hebrews",
    "jas": "James",
    "jude": "Jude",
    "rev": "Revelation",
    # Italian abbreviations (only those not already defined)
    "gv": "John",  # Giovanni
    "sal": "Psalms",  # Salmi
    "lc": "Luke",  # Luca
    "mc": "Mark",  # Marco
    "ap": "Revelation",  # Apocalisse
    "at": "Acts",  # Atti
}


@dataclass
class VerseReference:
    """Parsed verse reference."""

    book: str  # Normalized English book name
    chapter: int
    verse_start: int
    verse_end: int | None = None  # For ranges like "3:16-21"

    def __str__(self) -> str:
        if self.verse_end:
            return f"{self.book} {self.chapter}:{self.verse_start}-{self.verse_end}"
        return f"{self.book} {self.chapter}:{self.verse_start}"


@dataclass
class InlineQuote:
    """A span of quoted text in an LLM response paired with the verse reference
    it is presented as quoting (e.g. `"For God so loved…" (John 3:16)`)."""

    reference: VerseReference
    quoted_text: str  # raw text between the quotation marks
    span: tuple[int, int]  # (start, end) offsets of quoted_text in the source
    ref_span: tuple[int, int]  # (start, end) offsets of the reference token
    # BITB-502: True when connecting words (not just punctuation / a short intro) sit
    # between reference and quote. A less certain pairing than a strict one.
    loose: bool = False


@dataclass
class PrayerReference:
    """Parsed prayer/passage reference."""

    name: str  # Canonical name (e.g., "Lord's Prayer")
    reference: str  # Bible reference (e.g., "Matthew 6:9-13") - empty if not biblical
    keywords: list[str]  # Keywords for semantic search fallback
    is_biblical: bool = True  # Whether this prayer/passage is directly from the Bible
    note: str = ""  # Additional note about the prayer's origin


# Famous prayers and their Bible references
# Note: is_biblical=False indicates the prayer is NOT directly from the Bible
FAMOUS_PRAYERS = {
    # === BIBLICAL PRAYERS AND PASSAGES ===
    "lord's prayer": PrayerReference(
        name="Lord's Prayer",
        reference="Matthew 6:9-13",
        keywords=["Our Father", "hallowed be thy name", "thy kingdom come"],
        is_biblical=True,
    ),
    "our father": PrayerReference(
        name="Lord's Prayer",
        reference="Matthew 6:9-13",
        keywords=["Our Father", "hallowed be thy name", "thy kingdom come"],
        is_biblical=True,
    ),
    "padre nostro": PrayerReference(  # Italian
        name="Lord's Prayer",
        reference="Matthew 6:9-13",
        keywords=["Padre nostro", "sia santificato il tuo nome"],
        is_biblical=True,
    ),
    "vater unser": PrayerReference(  # German
        name="Lord's Prayer",
        reference="Matthew 6:9-13",
        keywords=["Vater unser", "geheiligt werde dein Name"],
        is_biblical=True,
    ),
    "prayer of jabez": PrayerReference(
        name="Prayer of Jabez",
        reference="1 Chronicles 4:10",
        keywords=["bless me indeed", "enlarge my territory"],
        is_biblical=True,
    ),
    # === NON-BIBLICAL PRAYERS ===
    "serenity prayer": PrayerReference(
        name="Serenity Prayer",
        reference="",
        keywords=["accept", "courage", "wisdom", "serenity"],
        is_biblical=False,
        note="Written by Reinhold Niebuhr in the 20th century, not from the Bible.",
    ),
    "hail mary": PrayerReference(
        name="Hail Mary",
        reference="",
        keywords=["Hail Mary", "full of grace", "blessed art thou"],
        is_biblical=False,
        note="Catholic prayer. Contains phrases from Luke 1:28,42 but the full prayer is not in the Bible.",
    ),
    "ave maria": PrayerReference(
        name="Hail Mary",
        reference="",
        keywords=["Ave Maria", "gratia plena", "benedicta tu"],
        is_biblical=False,
        note="Catholic prayer (Latin). Contains phrases from Luke 1:28,42 but the full prayer is not in the Bible.",
    ),
    "prayer of st. francis": PrayerReference(
        name="Prayer of St. Francis",
        reference="",
        keywords=["instrument of peace", "where there is hatred", "sow love"],
        is_biblical=False,
        note="20th-century prayer, not actually written by St. Francis, not from the Bible.",
    ),
    "prayer of saint francis": PrayerReference(
        name="Prayer of St. Francis",
        reference="",
        keywords=["instrument of peace", "where there is hatred", "sow love"],
        is_biblical=False,
        note="20th-century prayer, not actually written by St. Francis, not from the Bible.",
    ),
    "glory be": PrayerReference(
        name="Glory Be (Gloria Patri)",
        reference="",
        keywords=["Glory be to the Father", "as it was in the beginning"],
        is_biblical=False,
        note="Early Christian doxology (4th century), not from the Bible.",
    ),
    "gloria patri": PrayerReference(
        name="Glory Be (Gloria Patri)",
        reference="",
        keywords=["Gloria Patri", "Filio", "Spiritui Sancto"],
        is_biblical=False,
        note="Early Christian doxology (4th century), not from the Bible.",
    ),
    "act of contrition": PrayerReference(
        name="Act of Contrition",
        reference="",
        keywords=["O my God", "I am heartily sorry", "offended Thee"],
        is_biblical=False,
        note="Traditional Catholic prayer, not from the Bible.",
    ),
    "apostles' creed": PrayerReference(
        name="Apostles' Creed",
        reference="",
        keywords=["I believe in God", "almighty", "creator of heaven"],
        is_biblical=False,
        note="Early Christian creed (2nd-4th century), summarizes beliefs but is not from the Bible.",
    ),
    "nicene creed": PrayerReference(
        name="Nicene Creed",
        reference="",
        keywords=["We believe in one God", "begotten not made", "consubstantial"],
        is_biblical=False,
        note="Formulated at the Council of Nicaea (325 AD), not from the Bible.",
    ),
    # === MORE BIBLICAL PASSAGES ===
    "23rd psalm": PrayerReference(
        name="Psalm 23",
        reference="Psalms 23:1-6",
        keywords=["The Lord is my shepherd", "green pastures", "still waters"],
        is_biblical=True,
    ),
    "psalm 23": PrayerReference(
        name="Psalm 23",
        reference="Psalms 23:1-6",
        keywords=["The Lord is my shepherd", "green pastures", "still waters"],
        is_biblical=True,
    ),
    "salmo 23": PrayerReference(  # Italian
        name="Psalm 23",
        reference="Psalms 23:1-6",
        keywords=["L'Eterno è il mio pastore", "verdi paschi"],
        is_biblical=True,
    ),
    "ten commandments": PrayerReference(
        name="Ten Commandments",
        reference="Exodus 20:1-17",
        keywords=["thou shalt not", "commandments", "no other gods"],
        is_biblical=True,
    ),
    "beatitudes": PrayerReference(
        name="Beatitudes",
        reference="Matthew 5:3-12",
        keywords=["blessed are", "meek", "peacemakers"],
        is_biblical=True,
    ),
    "love chapter": PrayerReference(
        name="Love Chapter",
        reference="1 Corinthians 13:1-13",
        keywords=["love is patient", "love is kind", "greatest of these is love"],
        is_biblical=True,
    ),
    "armor of god": PrayerReference(
        name="Armor of God",
        reference="Ephesians 6:10-18",
        keywords=["armor", "belt of truth", "shield of faith", "sword of the Spirit"],
        is_biblical=True,
    ),
    "fruit of the spirit": PrayerReference(
        name="Fruit of the Spirit",
        reference="Galatians 5:22-23",
        keywords=["love", "joy", "peace", "patience", "kindness"],
        is_biblical=True,
    ),
    "great commission": PrayerReference(
        name="Great Commission",
        reference="Matthew 28:18-20",
        keywords=["go and make disciples", "baptizing", "teaching"],
        is_biblical=True,
    ),
    "magnificat": PrayerReference(
        name="Magnificat (Mary's Song)",
        reference="Luke 1:46-55",
        keywords=["My soul magnifies the Lord", "mighty has done great things"],
        is_biblical=True,
    ),
    "benedictus": PrayerReference(
        name="Benedictus (Zechariah's Song)",
        reference="Luke 1:68-79",
        keywords=["Blessed be the Lord God of Israel", "horn of salvation"],
        is_biblical=True,
    ),
    "nunc dimittis": PrayerReference(
        name="Nunc Dimittis (Simeon's Song)",
        reference="Luke 2:29-32",
        keywords=["Lord, now lettest thou", "thy servant depart in peace"],
        is_biblical=True,
    ),
}


# Chapter/verse separator (":", "," or fullwidth colon "：") and optional verse-range
# ("-", en dash "–", fullwidth tilde "～" or wave dash "〜") fragment (BITB-179). Python's
# Unicode-aware \d already matches fullwidth digits and int() normalises them to ASCII.
# Shared literally (see api/tests/test_verse_grammar_parity.py) with the
# canonical separator/range characters in tests/fixtures/verse_grammar.json. Exposed at
# module level (rather than as a local inside _build_verse_pattern()) so that contract
# test can import and inspect the exact string the parser is built from, instead of
# holding its own hand-copied duplicate that could silently drift from the real pattern.
# BITB-509: `5장 3절` / `5章3节`. A chapter marker (장 章) separates only when a verse
# marker (절 节 節) follows the verse number or range, so `5장 3가지` is not a citation.
# A verse marker right after the numbers is part of the match.
# Whitespace inside a citation never crosses a line: a heading and the next paragraph or
# bullet are not one reference.
_H = r"[^\S\n\r\v\f\x85\u2028\u2029]"
# A spaced "~" is a range only when a verse marker closes it (`3:16 ~ 5 minutes` is not).
CV_PATTERN = (
    rf"(\d+)(?:[:\,：]|{_H}*[장章](?={_H}*\d+(?:{_H}*[-–～〜~]{_H}*\d+)?[절节節]){_H}*)"
    rf"(\d+)(?:(?:{_H}*[-–～〜]{_H}*|~|(?:{_H}+~{_H}*|~{_H}+)(?=\d+[절节節]))(\d+))?[절节節]?"
)


# BITB-189: closing brackets/quotes after which a book name may start immediately.
# Used inside a regex character class (so `]` is escaped).
_BOUNDARY_CLOSERS = (
    r")\]\"'\u300b\u300d\u300f\uff09\u3011\uff3d\uff02\uff07"
    r"\u201c\u201d\u2018\u2019\u00ab\u00bb\u2039\u203a\u201e"
)
# BITB-267: non-letter openers after which a book name may start immediately —
# markdown emphasis `*` (so bold `**John 3:16**` parses), hyphen / en dash / em dash
# (`—John 3:16`) and the Spanish inverted marks `¿` `¡`. Letters, digits and `_` stay out.
_BOUNDARY_OPENERS = r"*\u2013\u2014\u00bf\u00a1"
# BITB-524: punctuation after which a book name may start with no space (`，约翰福音3:16`,
# `。John 3:16`): Chinese / fullwidth marks and ASCII , ; : ! ?. Listed with the ASCII full
# stop in verse_grammar.json (reference_opening_punctuation). Arabic and Devanagari marks
# are already covered by their script ranges. Used inside a regex character class.
_BOUNDARY_PUNCTUATION = "，。；：、！？．｡､…‥・·,;:!?"
# A hyphen or full stop opens a reference too, but not straight after a digit 1-3:
# `1-John 1:9` / `1.Johannes 4,8` is a numbered-book prefix glued to the name, not "John"
# after a dash or a sentence (`5-1 John` still works).
_DIGIT_GUARDED_OPENER = r"(?<=(?<![1-3])[-.])"
_HYPHEN_OPENER = r"(?<=(?<![1-3])-)"


# 아가, 애가, 미가 and 요나 are also word endings (나아가, 의미가, 필요나), so no Hangul may
# precede them. Listed in verse_grammar.json for the web and Android parsers.
_WORD_START_ONLY = r"(?!(?<=[\uac00-\ud7af])(?:아가|애가|미가|요나))"


def _build_verse_pattern(*, after_punctuation: bool = True) -> str:
    """Build the regex pattern for matching verse references.

    Returns the full pattern string with a capture group for the book name
    and groups for chapter, verse_start, and optional verse_end.
    """
    all_names: set[str] = set()
    all_names.update(ALL_BOOK_NAMES)
    for abbr in BOOK_ABBREVIATIONS.keys():
        all_names.add(abbr)
        all_names.add(abbr.capitalize())
        all_names.add(abbr.upper())

    sorted_names = sorted(all_names, key=len, reverse=True)
    book_alternatives = "|".join(re.escape(name) for name in sorted_names)

    cv_pattern = CV_PATTERN

    # Lookbehind allows: start of string, whitespace, CJK, Devanagari, Arabic chars,
    # or an opening bracket/paren before the book name — ASCII "(" / "[", fullwidth
    # "（" (U+FF08) / "【" (U+3010) — so wrapped citations like "(John 3:16)" parse
    # (otherwise they are silently dropped and never resolve from the DB), plus the
    # Chinese guillemet 《 (U+300A) and Korean corner brackets
    # 「 (U+300C) and 『 (U+300E).
    # BITB-189: also a closing bracket/quote (_BOUNDARY_CLOSERS) so a citation glued
    # to a quote, e.g. 「神爱世人」约翰福音3:16, parses. Still a whitelist (not \w):
    # letter-glued starts like "abcJohn" or "3John" stay rejected.
    # BITB-267: also _BOUNDARY_OPENERS (`*`, dashes, `¿` `¡`).
    # BITB-524: also _BOUNDARY_PUNCTUATION, and `-` / `.` via _DIGIT_GUARDED_OPENER
    # (`after_punctuation=False` leaves both additions out, for quote pairing).
    # The optional closing bracket class [\u300b\u300d\u300f] after the book name
    # handles 《约翰福音》3:16 and 「요한복음」3:16 / 『시편』23:1.
    punctuation = _BOUNDARY_PUNCTUATION if after_punctuation else ""
    opener = _DIGIT_GUARDED_OPENER if after_punctuation else _HYPHEN_OPENER
    return rf"(?:^|(?<=\s)|{opener}|(?<=[\u4e00-\u9fff\u3400-\u4dbf\uac00-\ud7af\u0900-\u097f\u0600-\u06ff\u300a\u300c\u300e([\uff08\u3010{_BOUNDARY_OPENERS}{punctuation}{_BOUNDARY_CLOSERS}])){_WORD_START_ONLY}({book_alternatives})[\u300b\u300d\u300f]?\s*{cv_pattern}"


# Compiled regex cached at module load time — avoids rebuilding the ~710-term
# alternation pattern on every call to parse_verse_reference / extract_all_references.
_VERSE_PATTERN = re.compile(_build_verse_pattern(), re.IGNORECASE)
# Which quote belongs to which reference is still decided without the references BITB-524 added:
# seeing them moved quotes to the wrong verse, which grounding then rewrote (BITB-561).
_PAIRING_PATTERN = re.compile(_build_verse_pattern(after_punctuation=False), re.IGNORECASE)


def _match_to_verse_reference(match: re.Match) -> VerseReference | None:
    """Convert a regex match to a VerseReference, or None if book can't be normalized."""
    book_raw = match.group(1).strip()
    chapter = int(match.group(2))
    verse_start = int(match.group(3))
    verse_end = int(match.group(4)) if match.group(4) else None

    book = _normalize_book(book_raw)
    if not book:
        return None

    return VerseReference(
        book=book,
        chapter=chapter,
        verse_start=verse_start,
        verse_end=verse_end,
    )


_ARABIC_MARKS = re.compile(r"[\u064b-\u065f\u0670\u0640]")


def _normalize_arabic_text(text: str) -> str:
    """Strip Arabic tashkeel (diacritics) and tatweel (kashida) from text.

    Tashkeel marks (U+064B–U+065F, U+0670) are vowelisation marks that are
    often present in fully-vocalised Arabic text but absent in the book-name
    lookup tables.  Stripping them before regex matching ensures that
    ``يُوحَنَّا`` matches the canonical ``يوحنا``.

    Tatweel (U+0640, kashida) is a decorative letter-stretching character
    that can appear between any letters: ``يـوحـنـا``.

    Also normalizes French-style guillemets «» (U+00AB / U+00BB) to the
    CJK-style guillemets 《》 (U+300A / U+300B) so the existing bracket
    handling in the regex covers both Arabic «…» and Chinese 《…》.
    """
    # Strip tashkeel marks and tatweel
    text = _ARABIC_MARKS.sub("", text)
    # Normalize guillemets
    text = text.replace("\u00ab", "\u300a").replace("\u00bb", "\u300b")
    return text


def _strip_arabic_with_offsets(text: str) -> tuple[str, list[int]]:
    """Drop tashkeel/tatweel, keeping each remaining character's offset in ``text``.

    ``offsets`` has one extra entry, ``len(text)``, so an end offset can be mapped too.
    """
    offsets = [i for i, ch in enumerate(text) if not _ARABIC_MARKS.match(ch)]
    offsets.append(len(text))
    return "".join(text[i] for i in offsets[:-1]), offsets


def parse_verse_reference(text: str) -> VerseReference | None:
    """
    Parse the first verse reference from text.

    Supports formats:
    - "John 3:16"
    - "John 3:16-21" (range)
    - "1 Corinthians 13:4"
    - "1Cor 13:4" (abbreviated)
    - "Giovanni 3:16" (Italian)
    - "Johannes 3,16" (German with comma)
    - "约翰福音 3:16" (Chinese)
    - "요한복음 3:16" (Korean)
    - "यूहन्ना 3:16" (Hindi)
    - "يوحنا 3:16" (Arabic, with optional tashkeel)

    Args:
        text: Text that may contain a verse reference

    Returns:
        VerseReference if found, None otherwise
    """
    text = normalize_traditional_to_simplified(_normalize_arabic_text(text))
    match = _VERSE_PATTERN.search(text)
    if not match:
        return None
    return _match_to_verse_reference(match)


def extract_all_references(text: str) -> list[VerseReference]:
    """
    Extract ALL verse references from text.

    Unlike parse_verse_reference() which returns only the first match,
    this function finds every verse reference in the text. Designed for
    parsing AI responses that may cite multiple verses.

    Args:
        text: Text that may contain multiple verse references

    Returns:
        List of all VerseReference objects found (deduplicated)
    """
    text = normalize_traditional_to_simplified(_normalize_arabic_text(text))
    results: list[VerseReference] = []
    seen: set[str] = set()

    for match in _VERSE_PATTERN.finditer(text):
        ref = _match_to_verse_reference(match)
        if ref:
            key = str(ref)
            if key not in seen:
                seen.add(key)
                results.append(ref)

    return results


def parse_structured_citations(text: str) -> list[VerseReference]:
    """
    Parse the LLM's structured verse citation HTML comment.

    Looks for a comment like: <!-- VERSES: John 3:16; Romans 8:28 -->
    The prompt asks for semicolon-separated references, but the LLM doesn't
    always follow that (e.g. commas), so this scans the comment body for every
    reference it contains rather than splitting on a single separator.

    Args:
        text: Full LLM response text

    Returns:
        List of VerseReference objects from the structured citation
    """
    match = re.search(r"<!--\s*VERSES:\s*(.+?)\s*-->", text)
    if not match:
        return []

    return extract_all_references(match.group(1))


# Quote-mark pairs used across the 11 supported UI languages, as (open, close).
# Chinese book-title guillemets 《》 are intentionally excluded: they wrap book
# names inside references (《约翰福音》3:16), not verse quotations, and would
# otherwise be misread as quoted verse text.
_QUOTE_PAIRS: list[tuple[str, str]] = [
    ('"', '"'),
    ("“", "”"),  # “ ”
    ("„", "“"),  # „ … “  (German)
    ("«", "»"),  # « »   (French / Italian)
    ("「", "」"),  # 「 」  (CJK corner)
    ("『", "』"),  # 『 』  (CJK white corner)
    ("‘", "’"),  # ‘ ’
]

# Each pair captures its inner span on a single line (no newline), length-bounded
# so a stray opening mark can't swallow the rest of the message.
_QUOTE_PATTERNS: list[re.Pattern] = [
    re.compile(re.escape(o) + r"([^\n]{1,600}?)" + re.escape(c)) for o, c in _QUOTE_PAIRS
]

# Characters allowed to sit between a quotation and its adjacent reference
# (e.g. `… ." (John 3:16)` or `John 3:16: "…`). Any other character (a letter)
# means the quote and reference belong to different clauses.
# BITB-267: `*` too, so markdown bold around the reference (`**John 3:16**: "…"`,
# `"…" (**John 3:16**)`) does not break the quote/reference adjacency.
_ADJACENCY_SEPARATORS = set(" \t\n ()[]—–-,.:;*")
# CJK / fullwidth bracket, comma and colon punctuation that can sit between a
# quotation and its reference (e.g. `「…」（约翰福音 3:16）`). Sentence terminators
# (`。…`) are deliberately excluded so a cross-sentence quote is never bound.
_ADJACENCY_SEPARATORS |= set("（）【】「」『』《》，、：；　")
_ADJACENCY_WINDOW = 50
# Map brackets to spaces before running _VERSE_PATTERN so its whitespace
# lookbehind matches a reference written as "(John 3:16)"; same length keeps
# offsets aligned with the original text.
_BRACKET_TO_SPACE = {ord(c): ord(" ") for c in "()[]（）【】「」『』《》"}
# A reference may introduce a quotation with a short connector — `John 3:16 says:`,
# `Giovanni 3:16, dove Dio dice:`, Chinese `约翰福音 3:16 说：` — so a short run of
# words (optionally with commas) ending in a colon/comma also counts as adjacent.
# Fullwidth/CJK colon and comma are accepted. A sentence terminator (`. ! ? 。`) is
# NOT allowed in the run, so a quotation in a different clause is never misattributed.
_QUOTE_INTRO_GAP = re.compile(r"^[\w\s,;，、；]{0,30}[:,：，、]\s*$")
# Quote-first ordering — `«…», come dice Giovanni 3:16` — a short trailing connector
# (no colon needed; the reference itself ends it) between the quote and the reference.
_QUOTE_TRAIL_GAP = re.compile(r"^[\s,，、]{0,3}[\w\s]{0,20} $")


# BITB-267: a line break followed by a list bullet (`-` / `*` + space) starts a new item, so a
# quote and a reference on different bullets are never adjacent (`* John 3:16\n* "…"`).
_BULLET_BREAK = re.compile(r"\n[ \t]*[-*][ \t]")


# BITB-502: fallback for a quote introduced by words, e.g. `여호수아 1:9에서는 "…"`. The gap is
# defined by what it must NOT contain, because \w does not match Devanagari matras or Arabic
# diacritics: no sentence terminator, newline, semicolon, quote mark, digit, or markup character
# (`<` `>` `|`: HTML comments, table cells). The apostrophes ' and ’ are allowed (French /
# Italian elision).
_LOOSE_GAP_MAX = 40
_LOOSE_GAP_BREAK = re.compile(r'[.!?。．！？؟۔।॥…\n\r;；؛"“”„«»‹›「」『』‘<>|\d]')
# A second reference this close before the chosen one, with no break between them, makes the
# pairing ambiguous (`John 3:16, like Romans 5:8, says "…"`).
_LOOSE_WINDOW = 120
# Only long quotes are paired loosely; Chinese says the same in far fewer characters.
_LOOSE_MIN_QUOTE_LEN = 30
_LOOSE_MIN_QUOTE_LEN_HAN = 12
_HAN_CHAR = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")


# A book name in the gap points to another passage (`Like John 3:16, Paul says in Romans …`).
# Non-Latin names take particles and prefixes, so only Latin / Cyrillic ones need a letter
# boundary on both sides; Hangul and Devanagari need one before (아가 is not found in 나아가).
def _book_name_pattern(name: str) -> str:
    escaped = re.escape(name)
    if re.match(r"[\u0600-\u06ff\u3400-\u9fff]", name):
        return escaped
    if re.match(r"[\uac00-\ud7af]", name):
        return rf"(?<![\uac00-\ud7af]){escaped}"
    if re.match(r"[\u0900-\u097f]", name):
        return rf"(?<![\u0900-\u097f]){escaped}"
    return rf"(?<![^\W\d_]){escaped}(?![^\W\d_])"


_BOOK_NAME_IN_GAP = re.compile(
    "|".join(
        _book_name_pattern(name)
        for name in sorted(
            # Numbered books also count without their number ("Corinthians").
            {re.sub(r"^[1-3]\.?\s*", "", n) for n in ALL_BOOK_NAMES},
            key=len,
            reverse=True,
        )
        if len(name) > 1
    ),
    re.IGNORECASE,
)


def _names_another_book(gap: str, book: str) -> bool:
    """True when ``gap`` names a book other than ``book`` (`Job 16:5, Job says` is fine)."""
    return any(
        _normalize_book(m.group(0)) != book
        for m in _BOOK_NAME_IN_GAP.finditer(normalize_traditional_to_simplified(gap))
    )


def _separators_only(gap: str) -> bool:
    return all(ch in _ADJACENCY_SEPARATORS for ch in gap) and not _BULLET_BREAK.search(gap)


def _gap_is_adjacent(gap: str) -> bool:
    """True when only separators / a short quote-introducing connector separate a
    reference from a quotation."""
    return _separators_only(gap) or bool(_QUOTE_INTRO_GAP.match(gap))


def _is_attribution(before_ref: str) -> bool:
    """True when the text before a reference ends in a dash or opening bracket (`— John 3:16`)."""
    return before_ref.rstrip(" \t*").endswith(("—", "–", "-", "(", "（", "[", "【"))


def _find_adjacent_reference(
    text: str, open_pos: int, close_end: int, claimed: Collection[int] = ()
) -> tuple[VerseReference, tuple[int, int]] | None:
    """Find a verse reference immediately before or after a quotation.

    Returns (reference, (ref_start, ref_end)) using absolute offsets into ``text``,
    or None when no reference sits directly beside the quote. With one on each side,
    the one fewer line breaks away wins (BITB-513). On a tie that is the later one on
    the same line, else the earlier one, unless only the later one is set off by a
    dash or bracket, or the earlier one's start is in ``claimed``: it then
    already belongs to the quote above it (`"…"\\n— John 3:16\\n"…"\\n— Romans 8:28`).
    """
    # Both sides are matched without Arabic diacritics, so a vocalised reference pairs
    # with its quote; offsets are mapped back to ``text``.
    # Before the quote: `John 3:16: "…"` — take the reference closest to the quote.
    start = max(0, open_pos - 2 * _ADJACENCY_WINDOW)
    before, before_at = _strip_arabic_with_offsets(text[start:open_pos])
    skip = max(0, len(before) - _ADJACENCY_WINDOW)
    before, before_at = before[skip:], before_at[skip:]
    last = None
    for mm in _PAIRING_PATTERN.finditer(
        normalize_traditional_to_simplified(before).translate(_BRACKET_TO_SPACE)
    ):
        last = mm
    preceding = None
    breaks_before = 0
    text_before_preceding = ""
    if last and _gap_is_adjacent(before[last.end() :]):
        ref = _match_to_verse_reference(last)
        if ref:
            ref_start = start + before_at[last.start()]
            preceding = ref, (ref_start, start + before_at[last.end() - 1] + 1)
            breaks_before = before[last.end() :].count("\n")
            text_before_preceding = text[:ref_start]

    # After the quote: `"…" (John 3:16)` or quote-first `"…", come dice John 3:16`
    after, after_at = _strip_arabic_with_offsets(
        text[close_end : close_end + 2 * _ADJACENCY_WINDOW]
    )
    after = after[:_ADJACENCY_WINDOW]
    m = _PAIRING_PATTERN.search(
        normalize_traditional_to_simplified(after).translate(_BRACKET_TO_SPACE)
    )
    if m:
        gap = after[: m.start()]
        breaks_after = gap.count("\n")
        belongs = (
            preceding is None
            or breaks_after == 0
            or breaks_after < breaks_before
            or (
                breaks_after == breaks_before
                and (
                    preceding[1][0] in claimed
                    or (_is_attribution(gap) and not _is_attribution(text_before_preceding))
                )
            )
        )
        if belongs and (_separators_only(gap) or bool(_QUOTE_TRAIL_GAP.match(gap))):
            ref = _match_to_verse_reference(m)
            if ref:
                end = close_end + after_at[m.end() - 1] + 1
                return ref, (close_end + after_at[m.start()], end)
    return preceding


def _find_loose_reference(
    text: str, open_pos: int, close_end: int, quoted_text: str, language: str | None
) -> tuple[VerseReference, tuple[int, int]] | None:
    """Find the reference that introduces a long quotation through connecting words.

    Only looks before the quote (BITB-502). Returns None for short quotes and for
    any uncertain pairing.
    """
    if is_closing_mark(text, open_pos):
        return None
    min_len = _LOOSE_MIN_QUOTE_LEN_HAN if _HAN_CHAR.search(quoted_text) else _LOOSE_MIN_QUOTE_LEN
    if len(quoted_text.strip()) < min_len:
        return None
    start = max(0, open_pos - 2 * _LOOSE_WINDOW)
    before, before_at = _strip_arabic_with_offsets(text[start:open_pos])
    skip = max(0, len(before) - _LOOSE_WINDOW)
    before, before_at = before[skip:], before_at[skip:]
    matches = list(
        _PAIRING_PATTERN.finditer(
            normalize_traditional_to_simplified(before).translate(_BRACKET_TO_SPACE)
        )
    )
    if not matches:
        return None
    last = matches[-1]
    gap = before[last.end() :]
    if len(gap) > _LOOSE_GAP_MAX or _LOOSE_GAP_BREAK.search(gap):
        return None
    if len(matches) > 1 and not _LOOSE_GAP_BREAK.search(before[matches[-2].end() : last.start()]):
        return None
    ref = _match_to_verse_reference(last)
    if not ref or _names_another_book(gap, ref.book):
        return None
    # `"…" as Paul writes in Romans 8:28` — the quote may belong to the later reference.
    following = normalize_traditional_to_simplified(
        _ARABIC_MARKS.sub("", sentence_after(text, close_end))
    )
    if _PAIRING_PATTERN.search(following.translate(_BRACKET_TO_SPACE)):
        return None
    # From the start of the sentence up to the quote, without the reference itself.
    ref_start = start + before_at[last.start()]
    lead = sentence_before(text, ref_start) + " " + gap
    if has_guard_word(lead, language):
        return None
    return ref, (ref_start, start + before_at[last.end() - 1] + 1)


def extract_inline_quotes(text: str, language: str | None = None) -> list[InlineQuote]:
    """Find verse text quoted inline next to a parsed reference.

    Detects both orderings — `"…quoted…" (John 3:16)` and `John 3:16: "…quoted…"`
    — across the quotation styles used by the supported languages. A quote sitting
    immediately beside a resolvable reference is paired strictly. Failing that, a
    long quote that follows a reference after connecting words in the same
    sentence is paired with ``loose=True`` (BITB-502). Other quoted phrases are
    ignored. Offsets are reported against ``text`` unchanged so callers can
    substitute corrected text safely. ``language`` (ISO 639-1) only refines the
    loose-pairing word guards.

    Limitations: paraphrases without quotation marks are not detected (the prompt
    rules cover those); a quote is associated with the single nearest reference;
    unbalanced quotation marks are skipped.
    """
    quotes: list[InlineQuote] = []
    seen_spans: set[tuple[int, int]] = set()
    unpaired: list[re.Match] = []
    trailing: set[int] = set()  # starts of references that follow their quote
    # In text order, not per mark style: ``trailing`` depends on the quotes above.
    matches = [m for pattern in _QUOTE_PATTERNS for m in pattern.finditer(text)]
    for m in sorted(matches, key=lambda m: m.start(1)):
        span = (m.start(1), m.end(1))
        if span in seen_spans:
            continue
        found = _find_adjacent_reference(text, m.start(), m.end(), trailing)
        if not found:
            unpaired.append(m)
            continue
        ref, ref_span = found
        seen_spans.add(span)
        if ref_span[0] >= m.end():
            trailing.add(ref_span[0])
        quotes.append(
            InlineQuote(
                reference=ref,
                quoted_text=m.group(1),
                span=span,
                ref_span=ref_span,
            )
        )
    # Loose pairing is a second pass so it can never displace or overlap a strict one.
    for m in unpaired:
        span = (m.start(1), m.end(1))
        if any(span[0] < q.span[1] and q.span[0] < span[1] for q in quotes):
            continue
        found = _find_loose_reference(text, m.start(), m.end(), m.group(1), language)
        if found:
            ref, ref_span = found
            quotes.append(InlineQuote(ref, m.group(1), span, ref_span, loose=True))
    quotes.sort(key=lambda q: q.span[0])
    return quotes


def _check_direct_match(book_raw_lower: str) -> str | None:
    """Check if book name matches a known book directly."""
    for known_book in ALL_BOOK_NAMES:
        if known_book.lower() == book_raw_lower:
            return normalize_book_name(known_book)
    return None


def _extract_number_prefix(book_raw: str) -> tuple[str, str]:
    """Extract number prefix from book name like '1 John' or 'I John'."""
    num_match = re.match(r"^([1-3I])\s*", book_raw)
    if num_match:
        prefix = num_match.group(1)
        number = "1" if prefix in ("1", "I") else "2" if prefix == "2" else "3"
        return number, book_raw[num_match.end() :].strip()
    return "", book_raw


def _expand_abbreviation(book_lower: str, number_prefix: str) -> str | None:
    """Expand a book abbreviation to full name."""
    if book_lower not in BOOK_ABBREVIATIONS:
        return None

    expanded = BOOK_ABBREVIATIONS[book_lower]
    # Books that ONLY exist with number prefix
    books_requiring_prefix = ("Corinthians", "Thessalonians", "Timothy", "Peter")

    if expanded in books_requiring_prefix and not number_prefix:
        return None  # Need number prefix for these books

    return f"{number_prefix} {expanded}" if number_prefix else expanded


def _find_book_match(book_lower: str, number_prefix: str) -> str | None:
    """Find a book by direct or partial match."""
    # Try direct match
    for known_book in ALL_BOOK_NAMES:
        if known_book.lower() == book_lower:
            english_name = normalize_book_name(known_book)
            return f"{number_prefix} {english_name}" if number_prefix else english_name

    # Try partial match for abbreviated forms
    if len(book_lower) >= 3:
        for known_book in ALL_BOOK_NAMES:
            if known_book.lower().startswith(book_lower):
                english_name = normalize_book_name(known_book)
                return f"{number_prefix} {english_name}" if number_prefix else english_name

    return None


def _normalize_book(book_raw: str) -> str | None:
    """
    Normalize a book name to standard English.

    Handles abbreviations, numbered books, and localized names.
    """
    book_raw = book_raw.strip()

    # First, check if the FULL book name (including number) matches directly
    result = _check_direct_match(book_raw.lower())
    if result:
        return result

    # Extract number prefix (e.g., "1" from "1 John")
    number_prefix, book_name = _extract_number_prefix(book_raw)
    book_lower = book_name.lower()

    # Check abbreviations
    result = _expand_abbreviation(book_lower, number_prefix)
    if result:
        return result

    # Try direct/partial match
    return _find_book_match(book_lower, number_prefix)


def find_prayer_reference(text: str) -> PrayerReference | None:
    """
    Find a reference to a famous prayer or passage in text.

    Args:
        text: User message to search

    Returns:
        PrayerReference if found, None otherwise
    """
    text_lower = text.lower()

    for pattern, prayer in FAMOUS_PRAYERS.items():
        if pattern in text_lower:
            return prayer

    return None


def extract_references(text: str) -> tuple[list[VerseReference], PrayerReference | None]:
    """
    Extract all verse references and prayer references from text.

    Args:
        text: User message to parse

    Returns:
        Tuple of (list of verse references, optional prayer reference)
    """
    verses: list[VerseReference] = []

    # Find all verse references
    verse_ref = parse_verse_reference(text)
    if verse_ref:
        verses.append(verse_ref)

    # Find prayer reference
    prayer = find_prayer_reference(text)

    # If prayer has a reference, parse it as a verse reference too
    if prayer and prayer.reference:
        prayer_verse = parse_verse_reference(prayer.reference)
        if prayer_verse and prayer_verse not in verses:
            verses.append(prayer_verse)

    return verses, prayer


def is_verse_lookup_request(text: str) -> bool:
    """
    Determine if the user is asking about a specific verse or prayer.

    Looks for patterns like:
    - "What does John 3:16 say?"
    - "Explain Romans 8:28"
    - "Tell me about the Lord's Prayer"
    - "What is the meaning of Psalm 23?"

    Args:
        text: User message

    Returns:
        True if this appears to be a verse/prayer lookup request
    """
    verses, prayer = extract_references(text)

    if verses or prayer:
        # Check for lookup-indicating words
        lookup_patterns = [
            r"\bwhat\s+(?:does|is|did|do)\b",
            r"\bexplain\b",
            r"\btell\s+me\s+about\b",
            r"\bmeaning\s+of\b",
            r"\bunderstand\b",
            r"\binterpret\b",
            r"\bwhat\s+.*\s+mean\b",
            r"\bhelp\s+.*\s+understand\b",
            r"\bread\s+me\b",
            r"\brecite\b",
            r"\bshow\s+me\b",
            r"\bfind\b",
            r"\blook\s+up\b",
            r"\bcosa\s+dice\b",  # Italian: "what does ... say"
            r"\bspiegami\b",  # Italian: "explain to me"
            r"\bwas\s+sagt\b",  # German: "what does ... say"
            r"\berkläre\b",  # German: "explain"
        ]

        text_lower = text.lower()
        for pattern in lookup_patterns:
            if re.search(pattern, text_lower):
                return True

        # Even without lookup words, if they just mention a specific verse, likely a lookup
        return len(verses) > 0

    return False


# ---------------------------------------------------------------------------
# Unquoted / paraphrased citation detection (BITB-053)
# ---------------------------------------------------------------------------


@dataclass
class ReferenceMention:
    """A verse reference with its enclosing sentence window and offsets.

    Used by the unquoted-paraphrase grounding path to supply the prose
    surrounding a reference without requiring DB access.
    """

    reference: VerseReference
    ref_span: tuple[int, int]  # (start, end) of the reference token in *text*
    sentence: str  # sentence window that contains the reference
    sentence_span: tuple[int, int]  # (start, end) of that sentence in *text*
    content_text: str  # sentence text with the reference itself removed


_SENTENCE_TERMINATORS: frozenset[str] = frozenset("。！？؟।.!?\n")
_MAX_SENTENCE_WINDOW: int = 240  # chars to scan before/after reference for a boundary


def _sentence_bounds(text: str, ref_start: int, ref_end: int) -> tuple[int, int]:
    """Return (start, end) of the sentence window enclosing [ref_start, ref_end].

    Scans backwards for a sentence terminator or _MAX_SENTENCE_WINDOW chars,
    then forwards for the next terminator.  Handles CJK, Arabic, and Latin
    terminator characters.
    """
    floor = max(0, ref_start - _MAX_SENTENCE_WINDOW)
    start = ref_start
    while start > floor:
        if text[start - 1] in _SENTENCE_TERMINATORS:
            break
        start -= 1
    # Skip leading whitespace after the previous terminator
    while start < ref_start and text[start].isspace():
        start += 1

    ceil = min(len(text), ref_end + _MAX_SENTENCE_WINDOW)
    end = ref_end
    while end < ceil:
        ch = text[end]
        if ch in _SENTENCE_TERMINATORS:
            end += 1  # include the terminator
            break
        end += 1
    return start, end


def extract_reference_mentions(text: str) -> list[ReferenceMention]:
    """Return every verse reference in *text* with its enclosing sentence window.

    Spans, ``sentence`` and ``content_text`` are all offsets/slices against the
    *original* text (no Arabic diacritic normalization, Traditional Chinese
    left as written), so they remain valid and stay in the user's script —
    only the internal matching copy is normalized, and
    normalize_traditional_to_simplified() is length-preserving so that
    normalization can't shift offsets out from under the original. Pure — no
    DB calls. Used by the unquoted-paraphrase grounding path in
    ``verse_grounding.py``.
    """
    mentions: list[ReferenceMention] = []
    seen: set[str] = set()
    # Translate brackets to spaces (and Traditional Chinese to Simplified) so
    # the pattern fires on "(John 3:16)" / "約翰福音 3:16" etc., but use offsets
    # against the *original* text so spans — and the returned sentence/content
    # text, which stays in whatever script the user wrote — remain correct.
    # normalize_traditional_to_simplified() is length-preserving, so the
    # translate() offsets line up with the untouched original.
    search_text = normalize_traditional_to_simplified(text).translate(_BRACKET_TO_SPACE)
    for m in _VERSE_PATTERN.finditer(search_text):
        ref = _match_to_verse_reference(m)
        if ref is None:
            continue
        # Deduplicate same reference at same offset (pattern can match twice for
        # single-verse vs range capture groups).
        key = f"{ref}@{m.start()}"
        if key in seen:
            continue
        seen.add(key)
        ref_span = (m.start(), m.end())
        s_start, s_end = _sentence_bounds(text, m.start(), m.end())
        sentence = text[s_start:s_end]
        content_text = (text[s_start : m.start()] + text[m.end() : s_end]).strip()
        mentions.append(
            ReferenceMention(
                reference=ref,
                ref_span=ref_span,
                sentence=sentence,
                sentence_span=(s_start, s_end),
                content_text=content_text,
            )
        )
    return mentions


# ---------------------------------------------------------------------------
# Client-facing citation spans (BITB-086)
# ---------------------------------------------------------------------------


@dataclass
class CitationSpan:
    """A verse citation located in the final answer text, for client linkification.

    ``start``/``end`` are UTF-16 code unit offsets — native to JS and Kotlin,
    and well-defined (if not native) for Python and Swift — computed against
    the exact text the client renders. ``text`` and ``occurrence`` let a
    client self-verify (``message[start:end] == text``) and recover by
    locating the ``occurrence``-th literal match if the offsets are ever
    wrong, rather than trusting unverified offsets.
    """

    text: str  # exact substring at [start, end), for client-side verification
    start: int  # UTF-16 code unit offset, inclusive
    end: int  # UTF-16 code unit offset, exclusive
    occurrence: int  # 0-based index among identical `text` substrings in the source
    book: str  # normalized English book name
    chapter: int
    verse: int
    verse_end: int | None = None  # None for single-verse citations


def _utf16_offset(text: str, code_point_offset: int) -> int:
    """Convert a Python (code point) string offset into a UTF-16 code unit offset."""
    return len(text[:code_point_offset].encode("utf-16-le")) // 2


# Regions a span must never point into: fenced/inline code, the `<!-- VERSES:
# ... -->` structured-citation trailer (and any other HTML comment), and the
# target text of an existing markdown link. Mirrors the web linkifier's
# PROTECTED_REGION_SOURCE (frontend/src/lib/linkifyVerses.ts) so a reference
# sitting in one of these regions — most commonly the structured-citation
# comment the system prompt asks the LLM to append — is not double-reported
# as a second, spurious span for text the client already treats as opaque.
_PROTECTED_REGION_PATTERN = re.compile(
    r"```.*?```|`[^`]*`|<!--.*?-->|\[[^\]]*\]\([^)]*\)", re.DOTALL
)


def extract_citation_spans(text: str) -> list[CitationSpan]:
    """Locate every verse citation in *text*, positioned for client linkification.

    Built on ``extract_reference_mentions``, so it shares its scope: matching
    runs against the original text with no Arabic tashkeel/tatweel
    normalization (see ``_normalize_arabic_text``), because stripping those
    marks would shift offsets out from under the spans they're meant to
    describe. A fully-vocalized Arabic citation the LLM produced may
    therefore be present in ``verses_cited`` but absent here — that is a
    known, accepted gap (see docs/DONE/BITB-086-server-emitted-citation-spans.md),
    not a bug.

    ``occurrence`` counts only among the spans this function actually
    returns (protected-region matches are dropped before counting), so it
    stays in sync with what a client doing its own literal-text search over
    the *linkifiable* portions of the message would find.
    """
    protected_ranges = [m.span() for m in _PROTECTED_REGION_PATTERN.finditer(text)]

    def _in_protected_region(start: int, end: int) -> bool:
        return any(p_start <= start and end <= p_end for p_start, p_end in protected_ranges)

    mentions = extract_reference_mentions(text)
    occurrence_counts: dict[str, int] = {}
    spans: list[CitationSpan] = []
    for mention in mentions:
        start, end = mention.ref_span
        if _in_protected_region(start, end):
            continue
        substring = text[start:end]
        occurrence = occurrence_counts.get(substring, 0)
        occurrence_counts[substring] = occurrence + 1
        spans.append(
            CitationSpan(
                text=substring,
                start=_utf16_offset(text, start),
                end=_utf16_offset(text, end),
                occurrence=occurrence,
                book=mention.reference.book,
                chapter=mention.reference.chapter,
                verse=mention.reference.verse_start,
                verse_end=mention.reference.verse_end,
            )
        )
    return spans
