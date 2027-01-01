"""BITB-513 — a quote that is not the verse is kept, with the real verse beside it.

The quote check replaced any strictly paired quote that did not match its
reference, so `With Philippians 4:6 in mind, you could pray: "Lord, …"` lost the
prayer. Prayers, sayings and other verses must survive; an altered version of the
cited verse is still replaced.
"""

from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from chat.service import ChatRequest
from chat.verse_grounding import _resembles, ground_response
from providers import LLMResponse
from scripture.search import SearchResults, VerseResult
from tests.test_chat_coverage import _make_chat_service
from tests.test_verse_grounding import FakeVerse
from utils.loose_quote_guards import has_guard_word, introduces_prayer
from utils.verse_parser import extract_inline_quotes

# verse: Philippians 4:6. other: 1 Peter 5:7. lead: introduces a prayer before the
# reference's quote. echo: a prayer reusing the verse's own words.
LANGS: dict[str, dict[str, Any]] = {
    "en": {
        "marks": "“”",
        "ref": "Philippians 4:6",
        "peter": "1 Peter 5:7",
        "lead": ("With ", " in mind, you could pray: "),
        "verse": "Be careful for nothing; but in every thing by prayer and supplication "
        "with thanksgiving let your requests be made known unto God.",
        "other": "Casting all your care upon him; for he careth for you.",
        "prayer": "Lord, I give you my worries about tomorrow and ask for your peace",
        "echo": "Lord, let me be careful for nothing, but let my requests be made known unto you",
        "saying": "Let go and let God, one day at a time",
        "altered": "Do not be anxious about anything; but in every situation by prayer and petition with thanksgiving present your requests to God",
    },
    "it": {
        "marks": "«»",
        "ref": "Filippesi 4:6",
        "peter": "1 Pietro 5:7",
        "lead": ("Puoi pregare con ", ": "),
        "verse": "Non siate in ansia per cosa alcuna; ma in ogni cosa siano le vostre richieste "
        "rese note a Dio in preghiera e supplicazione con azioni di grazie.",
        "other": "Gettando su lui ogni vostra sollecitudine, perch'egli ha cura di voi.",
        "prayer": "Signore, ti affido le mie paure per domani e ti chiedo pace",
        "echo": "Signore, fa' che io non sia in ansia per cosa alcuna, ma che le mie richieste "
        "siano rese note a te",
        "saying": "Chi va piano va sano e va lontano",
        "altered": "Non siate in ansia per nessuna cosa; ma in ogni cosa le vostre richieste "
        "siano rese note a Dio con preghiera e suppliche e ringraziamento",
    },
    "de": {
        "marks": "„“",
        "ref": "Philipper 4,6",
        "peter": "1. Petrus 5,7",
        "lead": ("Du kannst mit ", " so beten: "),
        "verse": "Sorget nichts! sondern in allen Dingen lasset eure Bitten im Gebet und Flehen "
        "mit Danksagung vor Gott kund werden.",
        "other": "Alle eure Sorge werfet auf ihn; denn er sorgt für euch.",
        "prayer": "Herr, ich lege dir meine Angst vor morgen hin und bitte um Frieden",
        "echo": "Herr, lass mich nichts sorgen, sondern in allen Dingen meine Bitten vor dir "
        "kund werden",
        "saying": "Morgenstund hat Gold im Mund, sagt man",
        "altered": "Macht euch keine Sorgen, sondern bringt in allen Dingen eure Bitten im Gebet und Flehen mit Dank vor Gott",
    },
    "es": {
        "marks": "«»",
        "ref": "Filipenses 4:6",
        "peter": "1 Pedro 5:7",
        "lead": ("Puedes orar con ", ": "),
        "verse": "Por nada estéis afanosos; sino sean notorias vuestras peticiones delante de "
        "Dios en toda oración y ruego, con hacimiento de gracias.",
        "other": "Echando toda vuestra solicitud en él, porque él tiene cuidado de vosotros.",
        "prayer": "Señor, te entrego mis temores por el mañana y te pido paz",
        "echo": "Señor, que por nada esté afanoso, sino que sean notorias mis peticiones delante "
        "de ti",
        "saying": "Al mal tiempo, buena cara, siempre",
        "altered": "Por nada estén angustiados, sino sean notorias sus peticiones delante de Dios "
        "en toda oración y ruego, con acción de gracias",
    },
    "fr": {
        "marks": "«»",
        "ref": "Philippiens 4:6",
        "peter": "1 Pierre 5:7",
        "lead": ("Tu peux prier avec ", " : "),
        "verse": "Ne vous inquiétez de rien; mais en toute chose faites connaître vos besoins à "
        "Dieu par des prières et des supplications, avec des actions de grâces.",
        "other": "Et déchargez-vous sur lui de tous vos soucis, car lui-même prend soin de vous.",
        "prayer": "Seigneur, je te confie mes peurs pour demain et je demande ta paix",
        "echo": "Seigneur, que je ne m'inquiète de rien, mais que je te fasse connaître mes "
        "besoins par des prières",
        "saying": "Petit à petit, l'oiseau fait son nid",
        "altered": "Ne soyez inquiets pour rien, mais en toute chose présentez vos demandes à Dieu par des prières avec reconnaissance",
    },
    "pt": {
        "marks": "“”",
        "ref": "Filipenses 4:6",
        "peter": "1 Pedro 5:7",
        "lead": ("Você pode orar com ", ": "),
        "verse": "Não estejais inquietos por coisa alguma; antes as vossas petições sejam em tudo "
        "conhecidas diante de Deus pela oração e súplicas, com ação de graças.",
        "other": "Lançando sobre ele toda a vossa ansiedade, porque ele tem cuidado de vós.",
        "prayer": "Senhor, entrego a ti meus medos sobre o amanhã e peço a tua paz",
        "echo": "Senhor, que eu não esteja inquieto por coisa alguma, e que as minhas petições "
        "sejam conhecidas diante de ti",
        "saying": "Água mole em pedra dura tanto bate até que fura",
        "altered": "Não andem ansiosos por coisa alguma; mas em tudo apresentem seus pedidos a Deus pela oração e súplicas, com gratidão",
    },
    "ar": {
        "marks": "«»",
        "ref": "فيليبي 4:6",
        "peter": "1 بطرس 5:7",
        "lead": ("يمكنك أن تصلي مع ", ": "),
        "verse": "لا تهتموا بشيء بل في كل شيء بالصلاة والدعاء مع الشكر لتعلم طلباتكم لدى الله",
        "other": "ملقين كل همكم عليه لأنه هو يعتني بكم",
        "prayer": "يا رب أسلمك مخاوفي من الغد وأطلب منك السلام",
        "echo": "يا رب اجعلني لا أهتم بشيء بل في كل شيء لتعلم طلباتي لديك",
        "saying": "من جد وجد ومن زرع حصد",
        "altered": "لا تقلقوا أبدا بل في كل أمر بالصلاة والدعاء مع الحمد قدموا طلباتكم إلى الله",
    },
    "ru": {
        "marks": "«»",
        "ref": "Филиппийцам 4:6",
        "peter": "1 Петра 5:7",
        "lead": ("Можно молиться с ", ": "),
        "verse": "Не заботьтесь ни о чем, но всегда в молитве и прошении с благодарением "
        "открывайте свои желания пред Богом.",
        "other": "Все заботы ваши возложите на Него, ибо Он печется о вас.",
        "prayer": "Господи, отдаю Тебе мои страхи о завтрашнем дне и прошу мира",
        "echo": "Господи, помоги мне не заботиться ни о чем, но в молитве и прошении открывать "
        "Тебе свои желания",
        "saying": "Тише едешь — дальше будешь, как говорится",
        "altered": "Не заботьтесь ни о чём, но во всём в молитве и прошении с благодарностью "
        "открывайте ваши просьбы перед Богом",
    },
    "zh": {
        "marks": "“”",
        "ref": "腓立比书 4:6",
        "peter": "彼得前书 5:7",
        "lead": ("带着", "的心，你可以这样祷告："),
        "verse": "应当一无挂虑，只要凡事借着祷告、祈求，和感谢，将你们所要的告诉神。",
        "other": "你们要将一切的忧虑卸给神，因为他顾念你们。",
        "prayer": "主啊，我把对明天的担心交给你，求你赐我平安",
        "echo": "主啊，让我一无挂虑，凡事借着祷告和感谢告诉你",
        "saying": "天下无难事，只怕有心人啊朋友",
        "altered": "应当毫无忧虑，只要凡事借着祷告、祈求和感恩，把你们所求的告诉神",
    },
    "hi": {
        "marks": "“”",
        "ref": "फिलिप्पियों 4:6",
        "peter": "1 पतरस 5:7",
        "lead": ("आप यह प्रार्थना कर सकते हैं, ", ": "),
        "verse": "किसी भी बात की चिन्ता मत करो: परन्तु हर एक बात में तुम्हारे निवेदन, प्रार्थना और "
        "विनती के द्वारा धन्यवाद के साथ परमेश्‍वर के सम्मुख उपस्थित किए जाएँ।",
        "other": "अपनी सारी चिन्ता उसी पर डाल दो, क्योंकि उसको तुम्हारा ध्यान है।",
        "prayer": "हे प्रभु, मैं कल का डर तुझे सौंपता हूँ और शान्ति माँगता हूँ",
        "echo": "हे प्रभु, मैं किसी भी बात की चिन्ता न करूँ, परन्तु हर एक बात में मेरे निवेदन "
        "तेरे सम्मुख उपस्थित किए जाएँ",
        "saying": "जहाँ चाह होती है वहाँ राह भी होती है",
        "altered": "किसी भी बात की फ़िक्र न करें, बल्कि हर बात में प्रार्थना और विनती के द्वारा धन्यवाद सहित अपनी माँगें परमेश्वर को बताएँ",
    },
    "ko": {
        "marks": "“”",
        "ref": "빌립보서 4:6",
        "peter": "베드로전서 5:7",
        "lead": ("이렇게 기도해 보세요, ", ": "),
        "verse": "아무 것도 염려하지 말고 다만 모든 일에 기도와 간구로, 너희 구할 것을 감사함으로 "
        "하나님께 아뢰라",
        "other": "너희 염려를 다 주께 맡기라 이는 그가 너희를 돌보심이라",
        "prayer": "주님, 내일에 대한 두려움을 맡기오니 평안을 허락해 주소서",
        "echo": "주님, 아무 것도 염려하지 않고 모든 일에 기도와 간구로 구할 것을 주께 아뢰게 하소서",
        "saying": "천 리 길도 한 걸음부터라는 옛말이 있지요",
        "altered": "아무 일에도 걱정하지 말고 모든 일에 기도와 간구로 여러분이 바라는 것을 감사하며 하나님께 말씀드리라",
    },
}
IDS = list(LANGS)
CJK_BRACKETS = {"zh"}


def _q(lang: str, text: str) -> str:
    opening, closing = LANGS[lang]["marks"]
    return f"{opening}{text}{closing}"


def _paren(lang: str, ref: str) -> str:
    return f"（{ref}）" if lang in CJK_BRACKETS else f"({ref})"


def _prayer_text(lang: str, key: str = "prayer") -> str:
    before, gap = LANGS[lang]["lead"]
    return before + LANGS[lang]["ref"] + gap + _q(lang, LANGS[lang][key])


def _verses(lang: str) -> list[FakeVerse]:
    return [
        FakeVerse("Philippians", 4, 6, LANGS[lang]["verse"]),
        FakeVerse("1 Peter", 5, 7, LANGS[lang]["other"]),
    ]


def _ground(text: str, lang: str):
    return ground_response(text, _verses(lang), set(), language=lang, paraphrase_mode="append")


def _with_verse_after_ref(text: str, lang: str) -> str:
    ref = LANGS[lang]["ref"]
    return text.replace(ref, f"{ref} ({_q(lang, LANGS[lang]['verse'])})", 1)


@pytest.mark.parametrize("lang", IDS)
class TestKeptQuotes:
    def test_unrelated_prayer_kept_and_verse_shown(self, lang):
        text = _prayer_text(lang)
        (quote,) = extract_inline_quotes(text, lang)
        assert not quote.loose
        out, corrections = _ground(text, lang)
        assert out == _with_verse_after_ref(text, lang)
        (c,) = corrections
        assert (c.reason, c.applied, c.loose) == ("unrelated", True, False)
        assert c.original_quote == LANGS[lang]["prayer"]
        assert c.corrected_quote == LANGS[lang]["verse"]

    def test_prayer_echoing_the_verse_kept_thanks_to_guard_word(self, lang):
        text = _prayer_text(lang, "echo")
        assert _resembles(LANGS[lang]["echo"], LANGS[lang]["verse"])
        assert [q.loose for q in extract_inline_quotes(text, lang)] == [False]
        out, corrections = _ground(text, lang)
        assert out == _with_verse_after_ref(text, lang)
        assert [c.reason for c in corrections] == ["unrelated"]

    def test_saying_quote_first_in_brackets(self, lang):
        saying, ref = LANGS[lang]["saying"], LANGS[lang]["ref"]
        text = f"{_q(lang, saying)} {_paren(lang, ref)}"
        out, corrections = _ground(text, lang)
        # No nested parentheses: a colon introduces the verse.
        colon = "：" if lang in CJK_BRACKETS else ": "
        expected = f"{ref}{colon}{_q(lang, LANGS[lang]['verse'])}"
        assert out == f"{_q(lang, saying)} {_paren(lang, expected)}"
        assert [c.reason for c in corrections] == ["unrelated"]

    def test_correct_quote_of_another_cited_verse_untouched(self, lang):
        data = LANGS[lang]
        text = f"{data['ref']}: {_q(lang, data['other'])} {_paren(lang, data['peter'])}."
        # Also with the reference of the other verse only elsewhere in the answer.
        apart = f"{data['ref']}: {_q(lang, data['other'])}\n{data['peter']}"
        for answer in (text, apart):
            out, corrections = _ground(answer, lang)
            assert out == answer
            assert corrections == []

    def test_altered_verse_still_replaced(self, lang):
        data = LANGS[lang]
        text = f"{data['ref']}: {_q(lang, data['altered'])}"
        out, corrections = _ground(text, lang)
        assert out == f"{data['ref']}: {_q(lang, data['verse'])}"
        assert [c.reason for c in corrections] == ["fabricated"]

    def test_grounding_twice_changes_nothing(self, lang):
        for text in (_prayer_text(lang), _prayer_text(lang, "echo")):
            once, _ = _ground(text, lang)
            assert _ground(once, lang) == (once, [])

    def test_bold_reference(self, lang):
        ref = LANGS[lang]["ref"]
        text = f"**{ref}**: {_q(lang, LANGS[lang]['saying'])}"
        out, _ = _ground(text, lang)
        assert out.startswith(f"**{ref}** ({_q(lang, LANGS[lang]['verse'])}): ")

    def test_shown_once_per_reference(self, lang):
        data = LANGS[lang]
        one = f"{data['ref']}: {_q(lang, data['saying'])}"
        text = f"{one}\n\n{data['ref']}: {_q(lang, data['prayer'])}"
        out, corrections = _ground(text, lang)
        assert out.count(data["verse"]) == 1
        assert [c.reason for c in corrections] == ["unrelated"]

    @pytest.mark.parametrize("key", ["verse", "altered"], ids=["faithful", "replaced"])
    def test_not_added_when_verse_already_quoted(self, lang, key):
        data = LANGS[lang]
        said = f"{data['ref']}: {_q(lang, data['saying'])}"
        # The verse quoted after the unrelated quote: order must not matter.
        text = f"{said}\n\n{data['ref']}: {_q(lang, data[key])}"
        out, corrections = _ground(text, lang)
        assert out.count(data["verse"]) == 1
        assert out.startswith(said)
        assert "unrelated" not in [c.reason for c in corrections]

    def test_not_added_when_verse_text_already_in_answer(self, lang):
        data = LANGS[lang]
        text = f"{data['verse']}\n\n{data['ref']}: {_q(lang, data['saying'])}"
        assert _ground(text, lang) == (text, [])


@pytest.mark.parametrize(
    "suffix", ["节", "節", "절"], ids=["zh-simplified", "zh-traditional", "ko"]
)
def test_verse_suffix_stays_with_the_reference(suffix):
    lang = "ko" if suffix == "절" else "zh"
    data = LANGS[lang]
    text = f"{data['ref']}{suffix}: {_q(lang, data['saying'])}"
    out, _ = _ground(text, lang)
    assert out.startswith(f"{data['ref']}{suffix} ({_q(lang, data['verse'])}): ")


def test_partly_matched_reference_gets_no_insertion():
    # A quote-first reference cut off by the search window: "4:16" is read as "4:1".
    prefix = f'"{LANGS["en"]["saying"]}"'
    text = prefix + " " * (50 - len("Philippians 4:1")) + "Philippians 4:16"
    (quote,) = extract_inline_quotes(text)
    assert text[quote.ref_span[1]] == "6"
    verse = FakeVerse("Philippians", 4, 1, LANGS["en"]["verse"])
    assert ground_response(text, [verse], set(), paraphrase_mode="off") == (text, [])


def test_no_insertion_inside_a_replaced_quote():
    romans = (
        "And we know that all things work together for good to them that love God, "
        "to them who are the called according to his purpose."
    )
    inner = 'John 3:16: "purple elephants"'
    altered = f"And we know all things work together for good to them that love God, {inner}"
    text = f"Romans 8:28: “{altered}”"
    assert {str(q.reference) for q in extract_inline_quotes(text)} == {"Romans 8:28", "John 3:16"}
    verses = [
        FakeVerse("Romans", 8, 28, romans),
        FakeVerse("John", 3, 16, "For God so loved the world."),
    ]
    out, corrections = ground_response(text, verses, set())
    assert out == f"Romans 8:28: “{romans}”"
    assert [c.reference for c in corrections] == ["Romans 8:28"]


@pytest.mark.parametrize(
    "marks,verse",
    [("‘’", "Be careful for nothing."), ("“”", "He said “Be careful for nothing” to them.")],
    ids=["single-quotes", "closing-mark-in-verse"],
)
def test_inserted_verse_falls_back_to_straight_quotes(marks, verse):
    text = f"Philippians 4:6: {marks[0]}{LANGS['en']['saying']}{marks[1]}"
    out, _ = ground_response(text, [FakeVerse("Philippians", 4, 6, verse)], set())
    assert out.startswith(f'Philippians 4:6 ("{verse}"): ')


KJV = LANGS["en"]["verse"]
WEB = (
    "In nothing be anxious, but in everything, by prayer and petition with thanksgiving, "
    "let your requests be made known to God."
)


@pytest.mark.parametrize("selected,other", [(KJV, WEB), (WEB, KJV)], ids=["kjv", "web"])
def test_shows_the_selected_version(selected, other):
    text = _prayer_text("en")
    out, _ = ground_response(text, [FakeVerse("Philippians", 4, 6, selected)], set())
    assert selected in out
    assert other not in out


def test_unresolved_quote_of_another_cited_verse_is_not_stripped():
    data = LANGS["en"]
    text = f"Obadiah 1:5: “{data['other']}” (see 1 Peter 5:7)."
    out = ground_response(
        text,
        [FakeVerse("1 Peter", 5, 7, data["other"])],
        set(),
        unresolved_behavior="strip",
    )
    assert out == (text, [])


@pytest.mark.asyncio
@pytest.mark.parametrize("stream", [False, True], ids=["chat", "chat_stream"])
@pytest.mark.parametrize("lang", IDS)
@patch("chat.service.get_translation_info", return_value=None)
@patch("chat.service.is_verse_lookup_request", return_value=False)
@patch("chat.service.extract_references", return_value=([], None))
async def test_prayer_survives_end_to_end(mock_extract, mock_is_verse, mock_info, lang, stream):
    data = LANGS[lang]
    content = _prayer_text(lang)
    service, llm, _ = _make_chat_service()
    service.search_service = AsyncMock()
    empty = SearchResults(query="t", verses=[], passages=[])
    service.search_service.search = AsyncMock(return_value=empty)
    service.search_service.search_hybrid = AsyncMock(return_value=empty)
    service.search_service.get_verse = AsyncMock(
        return_value=VerseResult(
            reference="Philippians 4:6",
            text=data["verse"],
            book="Philippians",
            chapter=4,
            verse=6,
            translation="t",
        )
    )
    llm.chat = AsyncMock(return_value=LLMResponse(content=content, provider="test", model="m"))

    async def _stream(*args, **kwargs):
        for i in range(0, len(content), 7):
            yield content[i : i + 7]

    llm.chat_stream = _stream
    request = ChatRequest(message="help", language=lang)
    expected = _with_verse_after_ref(content, lang)
    with (
        patch("chat.service.detect_language", return_value=lang),
        patch("chat.service.resolve_translation", return_value="t"),
        patch("chat.service.logger") as log,
    ):
        if stream:
            chunks = [c async for c in service.chat_stream(request)]
            done = next(c for c in chunks if isinstance(c, dict) and c.get("type") == "completion")
            message = done["corrected_message"]
            assert done["corrections"] == [{"reference": "Philippians 4:6", "reason": "unrelated"}]
            (span,) = done["citations"]
            utf16 = message.encode("utf-16-le")
            assert utf16[span["start"] * 2 : span["end"] * 2].decode("utf-16-le") == data["ref"]
            assert span["text"] == data["ref"]
        else:
            message = (await service.chat(request)).message
    assert message.startswith(expected)
    assert data["prayer"] in message
    assert "Quote kept, real verse shown beside it" in [c.args[0] for c in log.info.call_args_list]
    assert "Scripture fidelity issue corrected" not in [
        c.args[0] for c in log.warning.call_args_list
    ]


@pytest.mark.parametrize(
    "lang,lead",
    [
        ("en", "You might ask God"),
        ("it", "Prega così"),
        ("it", "Potresti chiedere a Dio"),
        ("de", "Bitte Gott"),
        ("es", "Ora conmigo"),
        ("es", "Puedes pedirle a Dios"),
        ("fr", "Prie avec moi"),
        ("fr", "Demande à Dieu"),
        ("pt", "Ore comigo"),
        ("pt", "Peça a Deus"),
        ("ru", "Попроси Бога"),
        ("ar", "اطلب من الله"),
        ("ar", "لنصلِّ"),
        ("zh", "你可以向神说"),
        ("hi", "परमेश्वर से माँगें"),
        ("ko", "하나님께 구해 보세요"),
        ("ko", "이렇게 아뢰어 보세요"),
    ],
)
def test_invitation_to_pray_is_a_guard(lang, lead):
    assert has_guard_word(lead, lang)
    assert introduces_prayer(lead)


@pytest.mark.parametrize(
    "lang,lead",
    [
        ("it", "Ora Isaia 41:10 dice"),
        ("it", "Nelle ore difficili Isaia 41:10 dice"),
        ("de", "Bitte lies Johannes 3,16"),
        ("ko", "마태복음 6:33 말씀은"),
    ],
)
def test_similar_words_are_not_guards(lang, lead):
    assert not has_guard_word(lead, lang)


PHIL = (
    "Be careful for nothing; but in every thing by prayer and supplication with "
    "thanksgiving let your requests be made known unto God."
)
JOHN = "For God so loved the world, that he gave his only begotten Son."
ROMANS = "And we know that all things work together for good to them that love God."
ECHO = "Lord, let me be careful for nothing, but let my requests be made known unto God"
ALTERED = "Be careful for nothing, but in all things by prayer let your requests be known to God"
VERSES = [
    FakeVerse("Philippians", 4, 6, PHIL),
    FakeVerse("John", 3, 16, JOHN),
    FakeVerse("Romans", 8, 28, ROMANS),
]


def _check(text, language="en"):
    return ground_response(text, VERSES, set(), language=language)


def test_partial_faithful_quote_does_not_hide_a_later_invented_one():
    invented = "Nobody who trusts will be punished, whatever happened before"
    text = (
        f'It opens with "For God so loved the world" (John 3:16).\n\nJohn 3:16 says: "{invented}."'
    )
    out, corrections = _check(text)
    assert invented in out and out.count(JOHN) == 1
    assert [c.reason for c in corrections] == ["unrelated"]


# (language, line introducing a prayer, localized Philippians 4:6)
OWN_LINE_LEADS = [
    ("en", "Here is a short prayer you can use:", "Philippians 4:6"),
    ("it", "Puoi pregare così:", "Filippesi 4:6"),
    ("de", "Ein kurzes Gebet für dich:", "Philipper 4,6"),
    ("es", "Una oración para ti:", "Filipenses 4:6"),
    ("fr", "Voici une prière pour toi :", "Philippiens 4:6"),
    ("pt", "Uma oração para você:", "Filipenses 4:6"),
    ("ar", "هذه صلاة قصيرة لك:", "فيليبي 4:6"),
    ("ru", "Вот короткая молитва:", "Филиппийцам 4:6"),
    ("zh", "你可以这样祷告：", "腓立比书 4:6"),
    ("hi", "आप यह प्रार्थना कर सकते हैं:", "फिलिप्पियों 4:6"),
    ("ko", "이렇게 기도해 보세요:", "빌립보서 4:6"),
]


@pytest.mark.parametrize("lang,lead,ref", OWN_LINE_LEADS, ids=[c[0] for c in OWN_LINE_LEADS])
@pytest.mark.parametrize("ref_first", [True, False])
def test_prayer_introduced_on_the_line_above_is_kept(lang, lead, ref, ref_first):
    body = f'{ref}: "{ECHO}"' if ref_first else f'"{ECHO}" ({ref})'
    out, corrections = _check(f"{lead}\n\n{body}", lang)
    assert ECHO in out and PHIL in out
    assert [c.reason for c in corrections] == ["unrelated"]


def test_prayer_named_after_the_quote_is_kept():
    out, _ = _check(f'"{ECHO}", a prayer from Philippians 4:6')
    assert ECHO in out and PHIL in out


# A feeling or a denial before the reference says nothing about the quote.
ORDINARY_LEADS = [
    ("en", "When you feel anxious, Philippians 4:6 reminds us: "),
    ("en", "You are not alone, Philippians 4:6: "),
    ("it", "Non sei solo, Filippesi 4:6: "),
    ("de", "Du bist nicht allein, Philipper 4,6: "),
    ("es", "Si te sientes solo, Filipenses 4:6: "),
    ("fr", "Tu n'es pas seul, Philippiens 4:6 : "),
    ("pt", "Você não está só, Filipenses 4:6: "),
    ("ar", "عندما تشعر بالقلق، فيليبي 4:6: "),
    ("ru", "Ты не один, Филиппийцам 4:6: "),
    ("zh", "你不是一个人 腓立比书 4:6："),
    ("hi", "आप अकेले नहीं हैं, फिलिप्पियों 4:6: "),
    ("ko", "당신은 혼자가 아닙니다, 빌립보서 4:6: "),
]


@pytest.mark.parametrize("lang,lead", ORDINARY_LEADS)
def test_altered_verse_after_a_feeling_or_denial_is_replaced(lang, lead):
    out, corrections = _check(f'{lead}"{ALTERED}"', lang)
    assert out == f'{lead}"{PHIL}"'
    assert [c.reason for c in corrections] == ["fabricated"]


@pytest.mark.parametrize(
    "ref,after",
    [
        ("[Philippians 4:6](https://x.org/p)", ""),
        ("**[Philippians 4:6](https://x.org/p)**", ""),
        ("Philippians 4:6b", ""),
        ("Philippians 4:6, 7", ""),
        ("Philippians 4:6", "; Romans 8:28"),
    ],
)
def test_verse_is_added_after_the_whole_reference(ref, after):
    out, _ = _check(f'"The best is yet to come, my friend" — {ref}{after}')
    assert f'{ref} ("{PHIL}"){after}' in out


def test_each_paragraph_keeps_its_own_reference():
    altered_john = "For God so loved the whole world that he gave his only Son"
    text = f'Philippians 4:6: "{ALTERED}"\n\nJohn 3:16: "{altered_john}"\n\nRomans 8:28: "{ROMANS}"'
    out, _ = _check(text)
    assert out == f'Philippians 4:6: "{PHIL}"\n\nJohn 3:16: "{JOHN}"\n\nRomans 8:28: "{ROMANS}"'


ALTERED_JOHN = "For God so loved the whole world that he gave his only Son"
ALTERED_ROMANS = "And we know all things are working for good to those that love God"
# Localized (John 3:16, Romans 8:28)
LISTED_REFS = {
    "en": ("John 3:16", "Romans 8:28"),
    "it": ("Giovanni 3:16", "Romani 8:28"),
    "de": ("Johannes 3,16", "Römer 8,28"),
    "es": ("Juan 3:16", "Romanos 8:28"),
    "fr": ("Jean 3:16", "Romains 8:28"),
    "pt": ("João 3:16", "Romanos 8:28"),
    "ar": ("يوحنا 3:16", "رومية 8:28"),
    "ru": ("Иоанна 3:16", "Римлянам 8:28"),
    "zh": ("约翰福音 3:16", "罗马书 8:28"),
    "hi": ("यूहन्ना 3:16", "रोमियों 8:28"),
    "ko": ("요한복음 3:16", "로마서 8:28"),
}


@pytest.mark.parametrize("lang", LISTED_REFS)
@pytest.mark.parametrize(
    "layout",
    [
        '"{a}"\n— {ra}\n\n"{b}"\n— {rb}',
        '"{a}"\n({ra})\n\n"{b}"\n({rb})',
        '"{a}"\n{ra}\n"{b}"\n{rb}',
        '{ra}: "{a}"\n\n{rb}: "{b}"',
        '{ra}\n"{a}"\n{rb}\n"{b}"',
        '**{ra}**\n"{a}"\n\n**{rb}**\n"{b}"',
        '"{a}" ({ra}) "{b}" ({rb})',
    ],
)
def test_listed_quotes_keep_their_own_reference(lang, layout):
    ra, rb = LISTED_REFS[lang]
    out, _ = _check(layout.format(a=ALTERED_JOHN, b=ALTERED_ROMANS, ra=ra, rb=rb), lang)
    assert out == layout.format(a=JOHN, b=ROMANS, ra=ra, rb=rb)


def test_an_unknown_reference_above_does_not_strip_the_next_quote():
    text = f'"Some words nobody can place"\n— Obadiah 1:19\n\n"{ALTERED_ROMANS}"\n— Romans 8:28'
    out, _ = ground_response(text, VERSES, set(), unresolved_behavior="strip")
    assert f'"{ROMANS}"\n— Romans 8:28' in out


def test_introductory_reference_does_not_take_the_quote():
    text = f'Read John 3:16.\n\n"{ALTERED_ROMANS}"\n(Romans 8:28)'
    out, _ = _check(text)
    assert out == text.replace(ALTERED_ROMANS, ROMANS)
    assert _check(out)[0] == out


@pytest.mark.parametrize(
    "following",
    ["1. Petrus 5,7", "1Jn 4:8", "1st John 4:8", "1ª Pedro 5:7", "1.ª Pedro 5:7", "1re Pierre 5:7"]
    + ["1Петра 5:7", "1-е Петра 5:7", "1यूहन्ना 4:8", "3rd", "7天", "7일", "1 Peter 5:7"],
)
def test_a_following_numbered_book_is_not_split(following):
    out, _ = _check(f'"The best is yet to come, my friend" (Philippians 4:6, {following})')
    assert f'Philippians 4:6 ("{PHIL}"), {following})' in out


@pytest.mark.parametrize("tail", [", 7", "–8", "b", "节", ", 7节"])
def test_the_rest_of_a_reference_stays_together(tail):
    out, _ = _check(f'"The best is yet to come, my friend" (Philippians 4:6{tail})')
    assert "Philippians 4:6" in out and "The best is yet" in out
    assert f"4:6{tail}: " in out or tail == "–8"


def test_prayer_introduced_by_the_sentence_before_is_kept():
    out, _ = _check(f'Let us pray together. "{ECHO}" (Philippians 4:6)')
    assert ECHO in out and PHIL in out


def test_prayer_in_the_sentence_before_does_not_cover_a_verse_that_is_introduced():
    lead = "Paul encourages us to pray. Philippians 4:6 says: "
    assert _check(f'{lead}"{ALTERED}"')[0] == f'{lead}"{PHIL}"'


@pytest.mark.parametrize(
    "lead",
    [
        "Ore assim:",
        "Reze:",
        "Ora así:",
        "Ein Dankgebet:",
        "دعاء قصير:",
        "주님께 아뢰세요:",
        "ईश्वर से कहें:",
        "감사기도:",
    ],
)
def test_more_prayer_openings(lead):
    assert introduces_prayer(lead)


@pytest.mark.parametrize(
    "lead",
    [
        "힘들기도 하지만,",
        "경기도에서",
        "위로가 되기도 하는 말씀,",
        "As they say in",
        "Man sagt",
        "Sin rezago,",
    ],
)
def test_ordinary_words_are_not_prayer_openings(lead):
    assert not introduces_prayer(lead)


@pytest.mark.parametrize("behavior", ["keep", "strip"])
@pytest.mark.parametrize("lang", LISTED_REFS)
@pytest.mark.parametrize(
    "layout",
    [
        '“Some words nobody can place anywhere”\n— Obadiah 1:19\n"{b}"\n— {rb}',
        'Obadiah 1:19.\n\n"{b}"\n\n— {rb}',
        'Obadiah 1:19.\n\n"{b}"\n\n({rb})',
    ],
    ids=["mixed-marks", "intro-dash", "intro-bracket"],
)
def test_equally_near_references_pair_with_the_attribution(layout, lang, behavior):
    rb = LISTED_REFS[lang][1]
    text = layout.format(b=ALTERED_ROMANS, rb=rb)
    out, _ = ground_response(text, VERSES, set(), language=lang, unresolved_behavior=behavior)
    assert f'"{ROMANS}"' in out and ALTERED_ROMANS not in out


# A lead and a mark after which the reference follows with no space.
GLUED_LEADS = {
    "en": "Remember,",
    "it": "Coraggio!",
    "de": "Sei getrost;",
    "es": "Recuerda:",
    "fr": "Courage.",
    "pt": "Lembre-se?",
    "ar": "تذكر.",
    "ru": "Помни…",
    "zh": "记住，",
    "hi": "याद रखें,",
    "ko": "기억하세요,",
}


async def _answer(content: str, lang: str, stream: bool, verses: dict[str, str]):
    """Run ``content`` through chat() or chat_stream() with ``verses`` as the database."""
    service, llm, _ = _make_chat_service()
    service.search_service = AsyncMock()
    empty = SearchResults(query="t", verses=[], passages=[])
    service.search_service.search = AsyncMock(return_value=empty)
    service.search_service.search_hybrid = AsyncMock(return_value=empty)

    async def _get_verse(book, chapter, verse, translation=None):
        assert translation == "t"
        if book not in verses:
            return None
        return VerseResult(
            reference=f"{book} {chapter}:{verse}",
            text=verses[book],
            book=book,
            chapter=chapter,
            verse=verse,
            translation="t",
        )

    service.search_service.get_verse = AsyncMock(side_effect=_get_verse)
    llm.chat = AsyncMock(return_value=LLMResponse(content=content, provider="test", model="m"))

    async def _stream(*args, **kwargs):
        for i in range(0, len(content), 7):
            yield content[i : i + 7]

    llm.chat_stream = _stream
    request = ChatRequest(message="help", language=lang)
    with (
        patch("chat.service.detect_language", return_value=lang),
        patch("chat.service.resolve_translation", return_value="t"),
        patch("chat.service.get_translation_info", return_value=None),
        patch("chat.service.is_verse_lookup_request", return_value=False),
        patch("chat.service.extract_references", return_value=([], None)),
    ):
        if not stream:
            return (await service.chat(request)).message, None, service
        chunks = [c async for c in service.chat_stream(request)]
    done = next(c for c in chunks if isinstance(c, dict) and c.get("type") == "completion")
    return done.get("corrected_message", content), done["citations"], service


def _span_texts(message: str, citations: list[dict]) -> list[str]:
    utf16 = message.encode("utf-16-le")
    texts = [utf16[c["start"] * 2 : c["end"] * 2].decode("utf-16-le") for c in citations]
    assert texts == [c["text"] for c in citations]
    return texts


@pytest.mark.asyncio
@pytest.mark.parametrize("stream", [False, True], ids=["chat", "chat_stream"])
@pytest.mark.parametrize("lang", IDS)
async def test_reference_after_punctuation_is_looked_up_and_linked(lang, stream):
    """BITB-524: found for lookup and linking; the quote beside it is left alone (BITB-561)."""
    data = LANGS[lang]
    content = f"{GLUED_LEADS[lang]}{data['ref']}: {_q(lang, data['altered'])}"
    message, citations, service = await _answer(
        content, lang, stream, {"Philippians": data["verse"]}
    )
    assert message.startswith(content)
    looked_up = [c.args[:3] for c in service.search_service.get_verse.await_args_list]
    assert ("Philippians", 4, 6) in looked_up
    if citations is not None:
        assert _span_texts(message, citations) == [data["ref"]]


# Parallel verses: close enough that the wrong pairing replaces one with the other.
MATTHEW_ZH = "你们要先求他的国和他的义，这些东西都要加给你们了。"
LUKE_ZH = "你们只要求他的国，这些东西就必加给你们了。"


@pytest.mark.parametrize("behavior", ["keep", "strip"])
@pytest.mark.parametrize(
    "layout",
    [
        "马太福音6:33说“{a}”，路加福音12:31也说“{b}”",
        "马太福音6:33：“{a}”，路加福音12:31写道“{b}”",
        "马太福音6:33：“{a}”，路加福音12:31也有类似的话。",
        "马太福音6:33：\n\n“{b}”\n路加福音12:31 (NIV)",
    ],
)
def test_parallel_verses_are_not_swapped(layout, behavior):
    text = layout.format(a=MATTHEW_ZH, b=LUKE_ZH)
    verses = [
        FakeVerse("Matthew", 6, 33, MATTHEW_ZH),
        FakeVerse("Luke", 12, 31, LUKE_ZH),
    ]
    out = ground_response(text, verses, set(), language="zh", unresolved_behavior=behavior)
    assert out == (text, [])


@pytest.mark.parametrize("mark", ["，", "。", "；", ",", ".", ";"])
def test_a_reference_after_punctuation_does_not_change_quote_pairing(mark):
    text = f"John 3:16: “{ALTERED_JOHN}”{mark}Romans 8:28 says “{ALTERED_ROMANS}”"
    pairs = {q.quoted_text: str(q.reference) for q in extract_inline_quotes(text)}
    assert pairs[ALTERED_JOHN] == "John 3:16"
