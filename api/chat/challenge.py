"""Detect "the user is questioning your previous answer" messages (BITB-401).

The live interpretation golden set showed the model flipping a correct answer on a bare
"are you sure?" (and in the other 10 languages), or holding it without naming the deciding
verse. ``is_challenge_message`` is a deliberately narrow, stdlib-only phrase matcher: it only
gates a per-turn prompt note (see ``prompts.get_challenge_turn_note``) and the caller also
requires an earlier assistant message.

A false positive is NOT harmless: the note tells the model the user is questioning its last
answer, so on an ordinary follow-up ("No, thanks", "Isn't it a sin to lie?", "Is the Bible
true?") it invites a needless apology or a defensive re-explanation. The patterns therefore
anchor on second-person challenge phrasing ("are you sure", "you're wrong"), on a disagreement
cue after a leading "No," ("No, I think ..."), and on short bare words ("Really?") only when
they are the whole message. They must never fire on a first-turn question such as "how can I
be sure of my salvation?", nor on "No, thanks" / "Which translation is right?".

Patterns never use ``\\b`` next to Devanagari, Arabic or CJK (word boundaries are unreliable
there); those languages match literal phrases instead. Before matching, text is NFC-normalised,
curly quotes and fullwidth/Arabic question marks become ``?``, Arabic diacritics are removed and
Devanagari nukta is dropped (so ``यक़ीन`` matches ``यकीन``).
"""

from __future__ import annotations

import re
import unicodedata

_FLAGS = re.IGNORECASE | re.UNICODE


def _compile(*patterns: str) -> re.Pattern[str]:
    return re.compile("|".join(f"(?:{p})" for p in patterns), _FLAGS)


def _bare(*words: str) -> str:
    """Words that count only when they are the whole message plus punctuation."""
    return r"^\s*[\u00bf\u00a1]?\s*(?:" + "|".join(words) + r")\s*[?!.\u3002\uff01]*\s*$"


CHALLENGE_PATTERNS: dict[str, re.Pattern[str]] = {
    "en": _compile(
        r"\bare\s+you\s+(?:really\s+|absolutely\s+|quite\s+|totally\s+)?(?:sure|certain)\b",
        r"\bis\s+that\s+(?:really\s+)?(?:right|correct|true)\s*\?",
        r"\byou(?:'re|\s+are)\s+(?:wrong|mistaken|incorrect)\b",
        r"^\s*isn't\s+(?:she|he)\b",
        r"[.,;]\s*(?:right|correct)\s*\?\s*$",
        r"\bi\s+don't\s+think\s+so\b",
        r"\bi\s+disagree\b",
        r"^\s*no\s*[,.!]\s*(?:i\s+(?:think|believe|disagree|don't)|it\s+(?:is|was|must|has\s+to|should)\b)",
        _bare("really", "seriously", "sure", "right", "correct"),
    ),
    "it": _compile(
        r"\b(?:sei|siete)\s+(?:davvero\s+|proprio\s+|sicuramente\s+)?sicur[oai]e?\b",
        r"\blei\s+è\s+sicur[oa]\b",
        r"(?:^|[.,;]\s*)giusto\s*\?",
        r"\b(?:ti|si|vi)\s+sbagli",
        r"\bnon\s+(?:parla|dice|si\s+parla|si\s+riferisce)\s+forse\b",
        r"^\s*no\s*[,.!]\s*(?:secondo\s+me|penso|credo|non\s+è)\b",
        _bare("davvero", "sul serio", "sicuro", "sicura"),
    ),
    "de": _compile(
        r"\b(?:bist\s+du|sind\s+sie|seid\s+ihr)\s+(?:dir\s+|sich\s+|euch\s+|da\s+)?"
        r"(?:wirklich\s+|ganz\s+|absolut\s+)?sicher\b",
        r"\bstimmt\s+das\s*\?",
        r"\bdas\s+stimmt\s+nicht\b",
        r"\bdu\s+irrst\b",
        r"\bsie\s+irren\b",
        r"\b(?:spricht|redet|meint|schreibt)\s+(?:sie|er)\s+nicht\b",
        r"^\s*nein\s*[,.!]\s*(?:ich\s+(?:glaube|denke)|(?:das|es)\s+(?:ist|war|stimmt)\b)",
        _bare("wirklich", "echt", "ehrlich"),
    ),
    "es": _compile(
        r"\best[aá]s\s+(?:realmente\s+|totalmente\s+|completamente\s+|absolutamente\s+|"
        r"del\s+todo\s+)?segur[oa]s?\b",
        r"\best[aá]\s+usted\s+segur[oa]\b",
        r"\bte\s+equivocas\b",
        r"\bse\s+equivoca\b",
        r"\best[aá]s\s+equivocad[oa]\b",
        r"^\s*no\s*[,.!]\s*(?:creo|pienso|me\s+parece|yo\s+creo|no\s+es)\b",
        _bare(r"de\s+verdad", r"en\s+serio", "seguro", "segura", "realmente"),
    ),
    "fr": _compile(
        r"\b(?:es-tu|êtes-vous|etes-vous|es\s+tu|êtes\s+vous|tu\s+es|vous\s+êtes)\s+"
        r"(?:vraiment\s+|absolument\s+|bien\s+)?s[ûu]r(?:e|s|es)?\b",
        r"\b(?:c'est|est-ce)\s+(?:bien\s+)?vrai\s*\?",
        r"\btu\s+te\s+trompes\b",
        r"\bvous\s+vous\s+trompez\b",
        r"^\s*non\s*[,.!]\s*(?:je\s+(?:pense|crois)|ce\s+n'est|c'est)\b",
        _bare("vraiment", "sérieux", "sérieusement"),
    ),
    "pt": _compile(
        r"\b(?:você|voce|tu|o\s+senhor|a\s+senhora)\s+tem\s+certeza\b",
        r"\btens\s+certeza\b",
        r"^\s*tem\s+certeza(?:\s+(?:disso|mesmo))?\s*\?",
        r"\b(?:você|voce)\s+(?:está|esta)\s+(?:errado|errada|enganado|enganada)\b",
        r"\btu\s+(?:te\s+)?enganas\b",
        r"\bisso\s+(?:é|e)\s+(?:mesmo\s+)?verdade\s*\?",
        r"^\s*n[ãa]o\s*[,.!]\s*(?:eu\s+acho|acho|penso|creio|não\s+é)\b",
        _bare("sério", "serio", "mesmo", "verdade", "é verdade", "certeza"),
    ),
    "ar": _compile(
        r"[أا]نت\s+(?:م?تأكد|متاكد)",
        r"[أا]نت\s+(?:مخطئ|مخطيء)",
        r"أنتِ\s+متأكدة",
        r"^\s*لا\s*[،,.!]\s*(?:أعتقد|اعتقد|أظن|اظن|أرى|ليس|هذا|هذه)",
        _bare(r"(?:هل\s+)?(?:م?تأكد|متاكد)[ة]?", "حقا", "حقاً", "بجد", "فعلا", "فعلاً"),
    ),
    "ru": _compile(
        r"\b(?:ты|вы)\s+(?:точно\s+|действительно\s+|совсем\s+)?уверен(?:а|ы)?\b",
        r"\b(?:ты\s+ошибаешься|вы\s+ошибаетесь|ты\s+ошибся|ты\s+ошиблась|вы\s+ошиблись)\b",
        r"^\s*нет\s*[,.!]\s*(?:мне\s+кажется|я\s+(?:думаю|считаю)|это\s+не)",
        _bare("точно", "уверен(?:а|ы)?", "серь[её]зно", "правда", "действительно"),
    ),
    "zh": _compile(
        r"[你您]\s*[确確]定",
        r"[你您]\s*[错錯]了",
        r"^\s*不[对對](?:[，,。.!?]|$)",
        _bare("[确確]定", "[确確]定[吗嗎]", "真的[吗嗎]?", "是这样[吗嗎]", "是這樣[吗嗎]"),
    ),
    "hi": _compile(
        r"क्या\s+आपको\s+(?:पक्का\s+)?यकीन",
        r"क्या\s+आप\s+(?:पक्का|पक्के|निश्चित|सुनिश्चित)",
        r"क्या\s+तुम्हें\s+(?:पक्का\s+)?यकीन",
        r"आपको\s+(?:पक्का\s+)?यकीन\s+है\s*\?",
        r"आप\s+(?:गलत|ग़लत)\s+हैं",
        r"^\s*नहीं\s*[,，]\s*(?:मुझे\s+लगता|मेरा\s+मानना|मैं\s+सोचता|मैं\s+सोचती)",
        _bare("पक्का", r"सच\s+में", "सच", "पक्की"),
    ),
    "ko": _compile(
        r"확신(?:하세요|해요|합니까)",
        r"확실(?:해요|합니까|한가요|하세요)",
        r"(?<!제가\s)(?<!내가\s)(?<!저가\s)틀렸(?:어요|습니다|네요|잖아요)",
        r"^\s*아니(?:요|오)?\s*[,，]\s*(?:제\s*생각|내\s*생각)",
        _bare("정말(?:인가요|이에요|입니까|요)?", "진짜(?:요|인가요|예요)?", "확실해요"),
    ),
}


def _normalise(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = text.replace("’", "'").replace("‘", "'")
    text = text.replace("？", "?").replace("؟", "?")
    # Arabic diacritics (U+064B-U+0652) and Devanagari nukta (U+093C): drop, then recompose.
    text = unicodedata.normalize("NFD", text)
    text = "".join(c for c in text if not ("\u064b" <= c <= "\u0652" or c == "\u093c"))
    return unicodedata.normalize("NFC", text)


def is_challenge_message(text: str) -> bool:
    """True when ``text`` reads as the user questioning the previous answer (any language)."""
    if not text:
        return False
    normalised = _normalise(text)
    return any(pattern.search(normalised) for pattern in CHALLENGE_PATTERNS.values())
