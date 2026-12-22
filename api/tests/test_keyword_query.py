"""BITB-403: the hybrid keyword query is built from content words, per language."""

import pytest

from scripture.keyword_query import MAX_TERMS, KeywordQuery, build_keyword_query
from scripture.stopwords import STOPWORDS

# "Help me find meaning in my suffering" in every supported language.
SUFFERING = [
    ("en", "Help me find meaning in my suffering", "tsquery", ["meaning", "suffering"]),
    ("it", "Aiutami a trovare un senso nella mia sofferenza", "tsquery", ["senso", "sofferenza"]),
    ("de", "Hilf mir, einen Sinn in meinem Leid zu finden", "tsquery", ["sinn", "leid"]),
    ("es", "Ayúdame a encontrar sentido en mi sufrimiento", "tsquery", ["sentido", "sufrimiento"]),
    ("fr", "Aide-moi à trouver du sens dans ma souffrance", "tsquery", ["sens", "souffrance"]),
    ("pt", "Ajude-me a encontrar sentido no meu sofrimento", "tsquery", ["sentido", "sofrimento"]),
    ("ru", "Помоги мне найти смысл в моём страдании", "tsquery", ["смысл", "страдании"]),
    ("ar", "ساعدني في إيجاد معنى لمعاناتي", "substring", ["معنى", "معاناتي"]),
    ("zh", "帮我找到苦难的意义", "substring", ["苦难", "意义"]),
    ("hi", "मेरे दुख में अर्थ खोजने में मेरी मदद करें", "tsquery", ["दुख", "अर्थ"]),
    ("ko", "고통 속에서 의미를 찾도록 도와주세요", "tsquery", ["고통", "의미"]),
]


@pytest.mark.parametrize("lang,question,mode,expected", SUFFERING)
def test_question_reduces_to_content_words(lang, question, mode, expected):
    kq = build_keyword_query(question, lang)
    assert kq is not None
    assert kq.mode == mode
    assert kq.terms == expected


@pytest.mark.parametrize("lang", sorted(STOPWORDS))
def test_stopwords_only_returns_none(lang):
    only_stops = {
        "en": "help me find the god of my bible",
        "it": "aiutami a trovare il signore",
        "de": "hilf mir bitte gott",
        "es": "ayúdame a encontrar a dios",
        "fr": "aide moi à trouver dieu",
        "pt": "ajude me a encontrar deus",
        "ru": "помоги мне найти бог",
        "ar": "ساعدني في إيجاد الله",
        "zh": "请问我的圣经",
        "hi": "मेरी मदद करें ईश्वर",
        "ko": "도와주세요 하나님 성경",
    }[lang]
    assert build_keyword_query(only_stops, lang) is None


def test_empty_and_punctuation_only():
    assert build_keyword_query("", "en") is None
    assert build_keyword_query("?! ... —", "en") is None


def test_dedupe_and_cap_keep_user_words_first():
    text = " ".join(["grace"] * 3 + [f"word{i:02d}" for i in range(20)])
    kq = build_keyword_query(text, "en")
    assert kq is not None
    assert len(kq.terms) == MAX_TERMS
    assert kq.terms[0] == "grace"
    assert kq.terms.count("grace") == 1


def test_expansion_terms_come_after_user_words_and_dedupe():
    kq = build_keyword_query(
        "Help me find meaning in my suffering",
        "en",
        extra_terms="Romans endurance, hope; suffering and character",
    )
    assert kq is not None
    assert kq.terms[:2] == ["meaning", "suffering"]
    assert kq.terms[2:] == ["romans", "endurance", "hope", "character"]


def test_extra_terms_accepts_iterable_and_cap_drops_expansion_first():
    user = " ".join(f"alpha{i:02d}" for i in range(MAX_TERMS))
    kq = build_keyword_query(user, "en", extra_terms=["expansionword"])
    assert kq is not None
    assert "expansionword" not in kq.terms


@pytest.mark.parametrize("lang", sorted(STOPWORDS))
@pytest.mark.parametrize(
    "nasty", ["'", " & ", " | ", "!", ":", "*", "(", ")", "\\", "<->", " a':* "]
)
def test_tsquery_special_characters_are_harmless(lang, nasty):
    kq = build_keyword_query(f"faith{nasty}hope", lang)
    assert kq is not None
    for term in kq.terms:
        assert not any(c in term for c in "'&|!:*()\\<>")
    assert "faith" in kq.terms and "hope" in kq.terms


def test_only_special_characters_returns_none():
    assert build_keyword_query("' & | ! : * ( ) \\", "en") is None


def test_hindi_vowel_signs_are_not_split():
    # \w-based splitting would shred these at the Mc/Mn vowel signs.
    kq = build_keyword_query("शांति और आशा के बारे में", "hi")
    assert kq is not None
    assert "शांति" in kq.terms and "आशा" in kq.terms


@pytest.mark.parametrize(
    "word,stem",
    [
        ("의미를", "의미"),
        ("고통은", "고통"),
        ("사랑이", "사랑"),
        ("믿음에서", "믿음"),
        ("용서도", "용서"),
    ],
)
def test_korean_particles_are_stripped(word, stem):
    kq = build_keyword_query(word, "ko")
    assert kq is not None
    assert kq.terms == [stem]
    assert kq.prefix_min_len == 2


def test_korean_short_word_not_over_stripped():
    # "나" + particle would leave <2 syllables, so the word is untouched.
    kq = build_keyword_query("하늘이", "ko")
    assert kq is not None and kq.terms == ["하늘"]


def test_chinese_bigrams_overlap_in_substring_mode():
    kq = build_keyword_query("我想知道平安喜乐的秘诀", "zh")
    assert kq is not None
    assert kq.mode == "substring"
    assert kq.terms == ["平安", "安喜", "喜乐", "秘诀"]


def test_arabic_clitics_stripped_only_from_longer_words():
    kq = build_keyword_query("والحياة وبركة", "ar")
    assert kq is not None
    assert kq.mode == "substring"
    assert "حياة" in kq.terms
    # 4-letter word starting with a clitic letter is left alone.
    assert "بركة" in kq.terms


def test_unknown_language_uses_union_of_stopwords():
    kq = build_keyword_query("aiutami help hilfe peace", "xx")
    assert kq is not None and kq.terms == ["peace"]
    kq = build_keyword_query("peace", None)
    assert kq is not None and kq.terms == ["peace"]


def test_language_region_suffix_and_case():
    kq = build_keyword_query("Help me find meaning", "EN-us")
    assert kq is not None and kq.terms == ["meaning"]


def test_german_comma_reference_digits_survive_as_terms():
    kq = build_keyword_query("Johannes 3,16 Liebe", "de")
    assert kq is not None
    assert "liebe" in kq.terms


def test_text_property_joins_terms():
    assert KeywordQuery(mode="tsquery", terms=["a1", "b2"]).text == "a1 b2"
