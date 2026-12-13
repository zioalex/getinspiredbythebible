"""Detect "the user is questioning your previous answer" messages (BITB-401).

The live interpretation golden set showed the model flipping a correct answer on a bare
"are you sure?" (and in the other 10 languages), or holding it without naming the deciding
verse. ``is_challenge_message`` is a deliberately narrow, stdlib-only phrase matcher: it only
gates a per-turn prompt note (see ``prompts.get_challenge_turn_note``) and the caller also
requires an earlier assistant message, so a false positive costs one harmless extra
instruction. It must not fire on a first-turn question such as "how can I be sure of my
salvation?" -- the patterns therefore anchor on second-person challenge phrasing, not on the
bare word "sure".

Patterns never use ``\\b`` next to Devanagari, Arabic or CJK (word boundaries are unreliable
there); those languages match literal phrases instead.
"""

from __future__ import annotations

import re
import unicodedata

_FLAGS = re.IGNORECASE | re.UNICODE


def _compile(*patterns: str) -> re.Pattern[str]:
    return re.compile("|".join(f"(?:{p})" for p in patterns), _FLAGS)


# Leading "No," / "Nein," ... : a disagreement opener. Requires the comma/punctuation.
CHALLENGE_PATTERNS: dict[str, re.Pattern[str]] = {
    "en": _compile(
        r"\bare\s+you\s+(?:really\s+|absolutely\s+|quite\s+|totally\s+)?sure\b",
        r"\bis\s+that\s+(?:really\s+)?(?:right|correct|true)\s*\?",
        r"\byou(?:'re|\s+are)\s+(?:wrong|mistaken|incorrect)\b",
        r"^\s*isn't\s+(?:she|he|it|that|this|there)\b",
        r"\b(?:right|correct)\s*\?\s*$",
        r"^\s*no\s*[,.!]",
    ),
    "it": _compile(
        r"\b(?:sei|è|e'|siete)\s+(?:davvero\s+|proprio\s+|sicuramente\s+)?sicur[oai]e?\b",
        r"\bgiusto\s*\?",
        r"\b(?:ti|si|vi)\s+sbagli",
        r"\bnon\s+\w+\s+forse\b",
        r"^\s*no\s*[,.!]",
    ),
    "de": _compile(
        r"\b(?:bist\s+du|sind\s+sie|seid\s+ihr)\s+(?:dir\s+|sich\s+|euch\s+)?"
        r"(?:wirklich\s+|ganz\s+|absolut\s+)?sicher\b",
        r"\bstimmt\s+(?:das|es)\b",
        r"\bdu\s+irrst\b",
        r"\bsie\s+irren\b",
        r"\b(?:spricht|redet|ist|schreibt)\s+(?:sie|er|es)\s+nicht\b",
        r"^\s*nein\s*[,.!]",
    ),
    "es": _compile(
        r"\b(?:est[aá]s|est[aá]|estan)\s+(?:usted\s+)?(?:realmente\s+|totalmente\s+)?"
        r"segur[oa]s?\b",
        r"\bde\s+verdad\s*\?",
        r"[¿?]\s*seguro\s*\?",
        r"\bte\s+equivocas\b",
        r"\bse\s+equivoca\b",
        r"^\s*no\s*[,.!]",
    ),
    "fr": _compile(
        r"\b(?:es-tu|êtes-vous|etes-vous|es\s+tu|êtes\s+vous)\s+(?:vraiment\s+|absolument\s+)?"
        r"s[ûu]r(?:e|s|es)?\b",
        r"\b(?:c'est|est-ce)\s+(?:bien\s+)?vrai\s*\?",
        r"\btu\s+te\s+trompes\b",
        r"\bvous\s+vous\s+trompez\b",
        r"^\s*non\s*[,.!]",
    ),
    "pt": _compile(
        r"\b(?:você|voce|tu|o\s+senhor|a\s+senhora)\s+tem\s+certeza\b",
        r"\btens\s+certeza\b",
        r"^\s*tem\s+certeza\s*\?",
        r"\b(?:você|voce)\s+(?:está|esta)\s+(?:errado|errada|enganado|enganada)\b",
        r"\btu\s+(?:te\s+)?enganas\b",
        r"\b(?:isso|é|e)\s+(?:mesmo\s+)?verdade\s*\?",
        r"^\s*n[ãa]o\s*[,.!]",
    ),
    "ar": _compile(
        r"أنت\s+متأكد",
        r"انت\s+متأكد",
        r"أنت\s+متاكد",
        r"انت\s+متاكد",
        r"أنتِ\s+متأكدة",
        r"هل\s+هذا\s+صحيح",
        r"أنت\s+(?:مخطئ|مخطيء)",
        r"انت\s+(?:مخطئ|مخطيء)",
        r"^\s*لا\s*[،,.!]",
    ),
    "ru": _compile(
        r"\b(?:ты|вы)\s+(?:точно\s+|действительно\s+|совсем\s+)?уверен(?:а|ы)?\b",
        r"\bточно\s*\?",
        r"\bэто\s+(?:так|верно|правда)\s*\?",
        r"\b(?:ты\s+ошибаешься|вы\s+ошибаетесь)\b",
        r"^\s*нет\s*[,.!]",
    ),
    "zh": _compile(
        r"[你您]\s*[确確]定",
        r"[确確]定[吗嗎]",
        r"真的[吗嗎]",
        r"[你您]\s*[错錯]了",
        r"^\s*不[对對]\s*[，,]",
        r"^\s*不\s*[，,]",
    ),
    "hi": _compile(
        r"क्या\s+आपको\s+(?:पक्का\s+)?यकीन",
        r"क्या\s+आप\s+(?:पक्का|पक्के|निश्चित|सुनिश्चित)",
        r"क्या\s+तुम्हें\s+(?:पक्का\s+)?यकीन",
        r"क्या\s+यह\s+सही\s+है",
        r"आप\s+(?:गलत|ग़लत)\s+हैं",
        r"^\s*नहीं\s*[,，]",
    ),
    "ko": _compile(
        r"확신하세요",
        r"확신해요\s*\?",
        r"확실한가요",
        r"확실하세요",
        r"정말인가요",
        r"정말이에요\s*\?",
        r"틀렸",
        r"^\s*아니(?:요|오)?\s*[,，]",
    ),
}


def _normalise(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = text.replace("’", "'").replace("‘", "'")
    return text.replace("？", "?")


def is_challenge_message(text: str) -> bool:
    """True when ``text`` reads as the user questioning the previous answer (any language)."""
    if not text:
        return False
    normalised = _normalise(text)
    return any(pattern.search(normalised) for pattern in CHALLENGE_PATTERNS.values())
