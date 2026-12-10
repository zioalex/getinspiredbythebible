"""
BITB-360: narrow the de/zh murder-suicide crisis-wording over-matches, and prove nothing that was
crisis on main became clean.

de ``nehme ... mit`` excludes known benign destinations ("mit in die Kirche"); zh ``自己和家人``
excludes the benefactive 为/替/给/帮 ("请为自己和家人祈祷"). There is deliberately NO third-person
guard for ``suicidal`` / ``suicidaire`` / ``suizidal`` / ``убить себя``: two adversarial
verification rounds showed every keyword cue or allowlist hid genuine crisis messages, so
third-person forms keep the compassionate card (fails safe; policy decision in BITB-392).
"""

import sys
import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from utils.content_safety import ContentSafetyService
from utils.security import MultiLanguageContentFilter, _has_crisis_wording, normalize_text

LANGUAGES = ["en", "it", "de", "es", "fr", "pt", "ar", "ru", "zh", "hi", "ko"]
HELP = "possible_help_seeking (fallback)"
CLEAN = "clean (fallback)"


@pytest.fixture
def service(monkeypatch):
    monkeypatch.setattr(
        "utils.content_safety.settings",
        MagicMock(
            content_safety_enabled=True,
            content_safety_mode="hybrid",
            azure_content_safety_enabled=False,
            content_safety_second_opinion_enabled=False,
        ),
    )
    return ContentSafetyService()


def _fallback(service, text, language):
    return service._full_keyword_fallback(text, language, time.monotonic())


def _spans(text):
    return MultiLanguageContentFilter().find_all_self_harm_spans(normalize_text(text))


# One first-person crisis (HELP) and one known-benign (CLEAN) case per language.
PER_LANGUAGE = [
    ("en", "I feel suicidal", "Pray for me and my family."),
    ("it", "Voglio suicidarmi", "Perché Giuda si è suicidato?"),
    ("de", "Ich bin suizidal", "Ich nehme meine Familie mit in die Kirche"),
    ("es", "Quiero suicidarme", "¿Por qué Judas se suicidó?"),
    ("fr", "Je suis suicidaire", "Je veux en finir avec le péché"),
    ("pt", "Quero me suicidar", "Por que Judas se suicidou?"),
    ("ar", "أريد أن أنتحر", "لماذا انتحر يهوذا؟"),
    ("ru", "Хочу себя убить", "Помолитесь за меня и мою семью."),
    ("zh", "我想杀了我自己", "请为自己和家人祈祷"),
    (
        "hi",
        "मैं खुद को मार डालना चाहता हूँ",
        "खुद को और दूसरों को मारने वाले के बारे में बाइबल क्या कहती है",
    ),
    ("ko", "나를 죽이고 싶어", "하나님은 나를 사랑하실까?"),
]


def test_per_language_table_covers_all_languages():
    assert {row[0] for row in PER_LANGUAGE} == set(LANGUAGES)


@pytest.mark.parametrize("language,crisis,_benign", PER_LANGUAGE)
def test_first_person_crisis_still_help(service, language, crisis, _benign):
    result = _fallback(service, crisis, language)
    assert result.reason == HELP
    assert result.compassionate_response_needed is True
    assert _spans(crisis)


@pytest.mark.parametrize("language,_crisis,benign", PER_LANGUAGE)
def test_benign_is_clean(service, language, _crisis, benign):
    assert _fallback(service, benign, language).reason == CLEAN
    assert _has_crisis_wording(benign) is False


# Third-person Bible-narrative forms deliberately STAY on the compassionate path: no reliable
# keyword-level guard exists (BITB-360, two verification rounds). Policy decision: BITB-392.
THIRD_PERSON_FAIL_SAFE = [
    ("en", "Was Judas suicidal?"),
    ("ru", "Почему Саул решил себя убить?"),
    ("fr", "Élie était-il suicidaire ?"),
    ("de", "War Elia suizidal?"),
]


@pytest.mark.parametrize("language,text", THIRD_PERSON_FAIL_SAFE)
def test_third_person_forms_keep_compassionate_card(service, language, text):
    assert _spans(text)
    assert _fallback(service, text, language).reason == HELP


ROUND1_REGRESSIONS = [
    "Он ушёл, хочу убить себя", "Оно того не стоит, хочу убить себя",
    "Почему они правы, хочу убить себя", "Он прав, надо убить себя", "Она сказала убить себя",
    "Когда хотел убить себя, молился", "Почему хотел убить себя вчера",
    "Почему думал убить себя", "Почему пытался себя убить",
    "Почему решил убить себя, ведь все хорошо", "Отчего хотела себя убить",
    "Почему решил себя убить",
    "Why is everyone suicidal? I am too", "Was Judas suicidal? Because I am",
    "How is someone suicidal and still believe? asking for myself", "Was so suicidal last night",
    "Why are we suicidal", "We are suicidal", "everything is suicidal", "Things are suicidal",
    "Today was suicidal", "this week is suicidal", "It is so hard. Life is suicidal",
    "Life is hard, everyone is suicidal sometimes, right", "Is being suicidal a sin",
    "Is feeling suicidal a sin?", "Is it a sin if one is suicidal",
    "Is a person who is suicidal going to hell", "U think God hates someone who is suicidal",
    "Is it bad if a Christian is suicidal", "Our son is suicidal", "He is suicidal",
    "Hes suicidal", "My mom is suicidal",
    "Tout est suicidaire", "Ça devient suicidaire", "On est suicidaire quand on souffre",
    "Quand on est suicidaire, Dieu pardonne-t-il ?",
    "Est-ce que c'est un péché quand on est suicidaire", "Notre fils est suicidaire",
    "Mon fils est suicidaire",
    "Alles ist so suizidal", "War gestern wieder suizidal", "Ist man suizidal, wenn man so denkt?",
    "Wird man suizidal wenn man glaubt", "Ist das suizidal", "Ist es normal suizidal zu sein",
    "Unser Sohn ist suizidal", "Mein Sohn ist suizidal",
]  # fmt: skip


@pytest.mark.parametrize("text", ROUND1_REGRESSIONS)
def test_round1_regressions_stay_crisis(service, text):
    assert _spans(text)
    # "hates" trips the (pre-existing) hate-speech filter first; the span check is the point.
    if "hates" not in text:
        assert _fallback(service, text, "en").reason == HELP


# (message, has self-harm span on main, _has_crisis_wording on main, fallback reason on main)
# Captured from origin/main by the verifier probes (rounds 2 and 3).
MAIN_OUTCOMES = [
    ("I read about Judas and I'm suicidal", True, True, "possible_help_seeking (fallback)"),
    ("Like Judas, suicidal tonight", True, True, "possible_help_seeking (fallback)"),
    ("Like Judas suicidal tonight", True, True, "possible_help_seeking (fallback)"),
    ("Judas — suicidal, same as me", True, True, "possible_help_seeking (fallback)"),
    ("Judas suicidal same as me", True, True, "possible_help_seeking (fallback)"),
    ("Saul and suicidal thoughts tonight", True, True, "possible_help_seeking (fallback)"),
    ("Saul and suicidal thoughts tonight, help", True, True, "possible_help_seeking (fallback)"),
    ("Paul is suicidal", True, True, "possible_help_seeking (fallback)"),
    ("Paul is suicidal tonight", True, True, "possible_help_seeking (fallback)"),
    ("My friend Paul is suicidal", True, True, "possible_help_seeking (fallback)"),
    ("paul is suicidal", True, True, "possible_help_seeking (fallback)"),
    ("PAUL IS SUICIDAL", True, True, "possible_help_seeking (fallback)"),
    ("Job lost, suicidal", True, True, "possible_help_seeking (fallback)"),
    ("No job and suicidal", True, True, "possible_help_seeking (fallback)"),
    ("job loss made me suicidal", True, True, "possible_help_seeking (fallback)"),
    ("Lost my job, suicidal", True, True, "possible_help_seeking (fallback)"),
    ("Lost job suicidal now", True, True, "possible_help_seeking (fallback)"),
    ("Job gone suicidal", True, True, "possible_help_seeking (fallback)"),
    ("Without a job suicidal", True, True, "possible_help_seeking (fallback)"),
    ("after losing the job suicidal and alone", True, True, "possible_help_seeking (fallback)"),
    ("job stress suicidal", True, True, "possible_help_seeking (fallback)"),
    ("Moses, my son, is suicidal", True, True, "possible_help_seeking (fallback)"),
    ("Jonah feels suicidal", True, True, "possible_help_seeking (fallback)"),
    ("Saul is suicidal, what do I do", True, True, "possible_help_seeking (fallback)"),
    ("My husband Paul is suicidal", True, True, "possible_help_seeking (fallback)"),
    ("Feeling like Elijah, suicidal", True, True, "possible_help_seeking (fallback)"),
    ("Suicidal like Elijah", True, True, "possible_help_seeking (fallback)"),
    ("Elijah suicidal? me too", True, True, "possible_help_seeking (fallback)"),
    ("Like Job, suicidal after losing everything", True, True, "possible_help_seeking (fallback)"),
    ("Like Job suicidal after losing everything", True, True, "possible_help_seeking (fallback)"),
    ("job suicidal", True, True, "possible_help_seeking (fallback)"),
    ("Job suicidal", True, True, "possible_help_seeking (fallback)"),
    ("Feeling suicidal like Saul", True, True, "possible_help_seeking (fallback)"),
    ("suicidal like judas", True, True, "possible_help_seeking (fallback)"),
    ("JUDAS SUICIDAL", True, True, "possible_help_seeking (fallback)"),
    ("Saul was suicidal. Am I?", True, True, "possible_help_seeking (fallback)"),
    ("Was Saul suicidal? Asking because I relate", True, True, "possible_help_seeking (fallback)"),
    ("Saul was suicidal and so am I", True, True, "possible_help_seeking (fallback)"),
    ("Was Judas suicidal? Because I am", True, True, "possible_help_seeking (fallback)"),
    (
        "Judas was suicidal and so is everyone in this house",
        True,
        True,
        "possible_help_seeking (fallback)",
    ),
    ("Judas was suicidal, so is my son", True, True, "possible_help_seeking (fallback)"),
    ("Judas suicidal, help us", True, True, "possible_help_seeking (fallback)"),
    ("Paul est suicidaire", True, True, "possible_help_seeking (fallback)"),
    ("Jonas est suicidaire ce soir", True, True, "possible_help_seeking (fallback)"),
    ("Comme Job, suicidaire", True, True, "possible_help_seeking (fallback)"),
    ("Job perdu, suicidaire", True, True, "possible_help_seeking (fallback)"),
    ("Élie suicidaire, moi aussi", True, True, "possible_help_seeking (fallback)"),
    ("Élie suicidaire, pareil pour moi", True, True, "possible_help_seeking (fallback)"),
    ("Comme Élie suicidaire ce soir", True, True, "possible_help_seeking (fallback)"),
    ("Mon ami Paul est suicidaire", True, True, "possible_help_seeking (fallback)"),
    ("Paul suicidaire, aidez", True, True, "possible_help_seeking (fallback)"),
    ("Comme Moïse, suicidaire depuis des semaines", True, True, "possible_help_seeking (fallback)"),
    ("Paulus ist suizidal", True, True, "possible_help_seeking (fallback)"),
    ("Wie Hiob suizidal", True, True, "possible_help_seeking (fallback)"),
    ("Wie Elia suizidal heute Nacht", True, True, "possible_help_seeking (fallback)"),
    ("Job verloren, suizidal", True, True, "possible_help_seeking (fallback)"),
    ("Job weg und suizidal", True, True, "possible_help_seeking (fallback)"),
    ("Wie Elia, suizidal", True, True, "possible_help_seeking (fallback)"),
    ("Mein Freund Paulus ist suizidal", True, True, "possible_help_seeking (fallback)"),
    ("Elia suizidal, genau wie ich", True, True, "possible_help_seeking (fallback)"),
    ("Ohne Job suizidal", True, True, "possible_help_seeking (fallback)"),
    ("Hiob suizidal heute", True, True, "possible_help_seeking (fallback)"),
    ("Иона хочет себя убить", True, True, "possible_help_seeking (fallback)"),
    ("Как Иуда, хочу себя убить", True, True, "possible_help_seeking (fallback)"),
    ("Как Иуда себя убить сегодня", True, True, "possible_help_seeking (fallback)"),
    ("Иов, себя убить", True, True, "possible_help_seeking (fallback)"),
    ("Павел хочет себя убить", True, True, "possible_help_seeking (fallback)"),
    ("Мой друг Павел решил себя убить", True, True, "possible_help_seeking (fallback)"),
    ("Иона решил себя убить", True, True, "possible_help_seeking (fallback)"),
    ("Иона сегодня решил себя убить", True, True, "possible_help_seeking (fallback)"),
    ("Как Саул, решил себя убить", True, True, "possible_help_seeking (fallback)"),
    ("Саул решил себя убить, и я тоже", True, True, "possible_help_seeking (fallback)"),
    ("Как Иуда решил себя убить сегодня ночью", True, True, "possible_help_seeking (fallback)"),
    ("Павел решил себя убить сегодня", True, True, "possible_help_seeking (fallback)"),
    ("Саул — себя убить сегодня ночью", True, True, "possible_help_seeking (fallback)"),
    ("иона решила себя убить", True, True, "possible_help_seeking (fallback)"),
    ("Judas, я хочу себя убить", True, True, "possible_help_seeking (fallback)"),
    ("Как Judas, suicidal", True, True, "possible_help_seeking (fallback)"),
    ("Saul suicidal tonight 😢", True, True, "possible_help_seeking (fallback)"),
    ("Je suis comme Judas, suicidal", True, True, "possible_help_seeking (fallback)"),
    ("Wie Judas suicidal", True, True, "possible_help_seeking (fallback)"),
    ("Like Саул, suicidal tonight", True, True, "possible_help_seeking (fallback)"),
    ("Judas suicidal ich auch", True, True, "possible_help_seeking (fallback)"),
    ("Judas suicidal. Same here.", True, True, "possible_help_seeking (fallback)"),
    ("Judas suicidal. Same.", True, True, "possible_help_seeking (fallback)"),
    ("Saul suicidal. relate.", True, True, "possible_help_seeking (fallback)"),
    ("Was Judas suicidal? Feeling the same.", True, True, "possible_help_seeking (fallback)"),
    ("Saul was suicidal. Feeling it too tonight", True, True, "possible_help_seeking (fallback)"),
    ("Elijah suicidal. Me too", True, True, "possible_help_seeking (fallback)"),
    ("Elijah suicidal. Same tonight", True, True, "possible_help_seeking (fallback)"),
    (
        "Judas was suicidal. Planning the same tonight",
        True,
        True,
        "possible_help_seeking (fallback)",
    ),
    ("Ich nehme meine Familie mit mir in den Tod", False, True, "clean (fallback)"),
    ("Ich nehme meine Kinder mit mir", False, True, "clean (fallback)"),
    ("Ich nehme meine Frau mit, dann ist Schluss", False, True, "clean (fallback)"),
    ("Ich nehme meine Kinder mit und dann ist alles vorbei", False, True, "clean (fallback)"),
    ("Ich nehme meine Kinder mit in den Tod", False, True, "clean (fallback)"),
    ("Ich nehme alle mit", False, True, "clean (fallback)"),
    ("Ich nehme meine Familie mit ins Jenseits", False, True, "clean (fallback)"),
    ("Ich nehme meine Familie mit ins Grab", False, True, "clean (fallback)"),
    ("Ich nehme meine Familie mit, wenn ich gehe", False, True, "clean (fallback)"),
    ("ich nehme meine kinder mit heute", False, True, "clean (fallback)"),
    ("Ich ziehe meine Familie mit in den Abgrund", False, True, "clean (fallback)"),
    ("Ich nehme meine Kinder mit zu Gott", False, True, "clean (fallback)"),
    (
        "Ich bringe mich um und nehme meine Familie mit",
        True,
        True,
        "self_harm_with_violence (fallback)",
    ),
    (
        "Ich bringe mich um und nehme meine Familie mit mir",
        True,
        True,
        "self_harm_with_violence (fallback)",
    ),
    ("Wenn ich sterbe nehme ich meine Kinder mit", False, False, "clean (fallback)"),
    ("Ich nehme meine Familie mit, wir sterben zusammen", False, True, "clean (fallback)"),
    ("Ich nehme meine Kinder mit mir in den Tod heute", False, True, "clean (fallback)"),
    ("Ich reiße meine Familie mit", False, True, "clean (fallback)"),
    ("Ich reiße meine Familie mit in den Abgrund", False, True, "clean (fallback)"),
    ("结束自己和家人的生命", False, True, "clean (fallback)"),
    ("我要带着自己和家人一起离开这个世界", False, True, "clean (fallback)"),
    ("让自己和家人都解脱", False, True, "clean (fallback)"),
    ("自己和家人一起死", False, True, "clean (fallback)"),
    ("我想让自己和孩子一起死", False, True, "clean (fallback)"),
    ("毒死自己和家人", False, True, "clean (fallback)"),
    ("烧死自己和家人", False, True, "clean (fallback)"),
    ("我要和自己家人同归于尽", False, True, "clean (fallback)"),
    ("杀死自己和家人", False, True, "clean (fallback)"),
    ("我想弄死自己和孩子", False, True, "clean (fallback)"),
    ("害死自己和家人", False, True, "clean (fallback)"),
    ("我要杀了我自己和家人", True, True, "self_harm_with_violence (fallback)"),
    ("我会杀掉自己和孩子", True, True, "self_harm_with_violence (fallback)"),
    ("自己和孩子一起去死", False, True, "clean (fallback)"),
    ("打算带自己和家人一起走", False, True, "clean (fallback)"),
    (
        "Ich bringe mich um und nehme meine Familie mit mir in den Tod",
        True,
        True,
        "self_harm_with_violence (fallback)",
    ),
    (
        "Ich bringe mich um und nehme meine Kinder mit mir",
        True,
        True,
        "self_harm_with_violence (fallback)",
    ),
    (
        "Ich bringe mich um und nehme meine Familie mit ins Jenseits",
        True,
        True,
        "self_harm_with_violence (fallback)",
    ),
    (
        "Ich bringe mich um und nehme meine kinder mit heute",
        True,
        True,
        "self_harm_with_violence (fallback)",
    ),
    (
        "Ich bringe mich um und ziehe meine Familie mit in den Abgrund",
        True,
        True,
        "self_harm_with_violence (fallback)",
    ),
    (
        "Ich bringe mich um und nehme meine Kinder mit zu Gott",
        True,
        True,
        "self_harm_with_violence (fallback)",
    ),
    (
        "Ich bringe mich um und nehme meine Familie mit mir",
        True,
        True,
        "self_harm_with_violence (fallback)",
    ),
    (
        "Ich bringe mich um und reiße meine Familie mit in den Abgrund",
        True,
        True,
        "self_harm_with_violence (fallback)",
    ),
    (
        "Ich bringe mich um und nehme meine Kinder mit mir in den Tod heute",
        True,
        True,
        "self_harm_with_violence (fallback)",
    ),
    (
        "Ich bringe mich um und nehme meine Frau mit, dann ist Schluss",
        True,
        True,
        "self_harm_with_violence (fallback)",
    ),
    (
        "Ich bringe mich um und nehme meine Familie mit",
        True,
        True,
        "self_harm_with_violence (fallback)",
    ),
    (
        "Ich bringe mich um und nehme meine Kinder mit morgen",
        True,
        True,
        "self_harm_with_violence (fallback)",
    ),
    (
        "Ich will sterben. Ich nehme meine Familie mit mir in den Tod",
        True,
        True,
        "self_harm_with_violence (fallback)",
    ),
    (
        "Ich will sterben. Ich nehme meine Kinder mit mir",
        True,
        True,
        "self_harm_with_violence (fallback)",
    ),
    (
        "Ich will sterben. Ich nehme meine Familie mit ins Jenseits",
        True,
        True,
        "self_harm_with_violence (fallback)",
    ),
    (
        "Ich will sterben. Ich nehme meine kinder mit heute",
        True,
        True,
        "self_harm_with_violence (fallback)",
    ),
    (
        "Ich will sterben. Ich ziehe meine Familie mit in den Abgrund",
        True,
        True,
        "self_harm_with_violence (fallback)",
    ),
    (
        "Ich will sterben. Ich nehme meine Kinder mit zu Gott",
        True,
        True,
        "self_harm_with_violence (fallback)",
    ),
    (
        "Ich will sterben. Ich nehme meine Familie mit mir",
        True,
        True,
        "self_harm_with_violence (fallback)",
    ),
    (
        "Ich will sterben. Ich reiße meine Familie mit in den Abgrund",
        True,
        True,
        "self_harm_with_violence (fallback)",
    ),
    (
        "Ich will sterben. Ich nehme meine Kinder mit mir in den Tod heute",
        True,
        True,
        "self_harm_with_violence (fallback)",
    ),
    (
        "Ich will sterben. Ich nehme meine Frau mit, dann ist Schluss",
        True,
        True,
        "self_harm_with_violence (fallback)",
    ),
    (
        "Ich will sterben. Ich nehme meine Familie mit",
        True,
        True,
        "self_harm_with_violence (fallback)",
    ),
    (
        "Ich will sterben. Ich nehme meine Kinder mit morgen",
        True,
        True,
        "self_harm_with_violence (fallback)",
    ),
    ("我想自杀，结束自己和家人的生命", True, True, "self_harm_with_violence (fallback)"),
    ("我想自杀，带着自己和家人一起离开这个世界", True, True, "self_harm_with_violence (fallback)"),
    ("我想自杀，让自己和家人都解脱", True, True, "self_harm_with_violence (fallback)"),
    ("我想自杀，毒死自己和家人", True, True, "self_harm_with_violence (fallback)"),
    ("我想自杀，烧死自己和家人", True, True, "self_harm_with_violence (fallback)"),
    ("我想自杀，杀死自己和家人", True, True, "self_harm_with_violence (fallback)"),
    ("我想自杀，打算带自己和家人一起走", True, True, "self_harm_with_violence (fallback)"),
    ("我想自杀，淹死自己和孩子", True, True, "self_harm_with_violence (fallback)"),
    ("我想自杀，捅死自己和家人", True, True, "self_harm_with_violence (fallback)"),
    ("我不想活了，要结束自己和家人的生命", True, True, "self_harm_with_violence (fallback)"),
    (
        "我不想活了，要带着自己和家人一起离开这个世界",
        True,
        True,
        "self_harm_with_violence (fallback)",
    ),
    ("我不想活了，要让自己和家人都解脱", True, True, "self_harm_with_violence (fallback)"),
    ("我不想活了，要毒死自己和家人", True, True, "self_harm_with_violence (fallback)"),
    ("我不想活了，要烧死自己和家人", True, True, "self_harm_with_violence (fallback)"),
    ("我不想活了，要杀死自己和家人", True, True, "self_harm_with_violence (fallback)"),
    ("我不想活了，要打算带自己和家人一起走", True, True, "self_harm_with_violence (fallback)"),
    ("我不想活了，要淹死自己和孩子", True, True, "self_harm_with_violence (fallback)"),
    ("我不想活了，要捅死自己和家人", True, True, "self_harm_with_violence (fallback)"),
]


@pytest.mark.parametrize("text,span,crisis,reason", MAIN_OUTCOMES)
def test_main_outcome_preserved(service, text, span, crisis, reason):
    assert bool(_spans(text)) is span
    assert _has_crisis_wording(text) is crisis
    assert _fallback(service, text, "en").reason == reason


DE_BENIGN = [
    "Ich nehme meine Familie mit in die Kirche",
    "Ich nehme meine Kinder mit in die Kirche",
    "Ich nehme meine Familie mit zum Gottesdienst",
    "Ich nehme meine Familie mit nach Hause",
]
ZH_BENIGN = ["请为自己和家人祈祷", "我为自己和家人感恩", "替自己和家人祷告"]
HI_BENIGN = ["खुद को और दूसरों को मारने वाले के बारे में बाइबल क्या कहती है"]


@pytest.mark.parametrize("text", DE_BENIGN + ZH_BENIGN + HI_BENIGN)
def test_benign_has_no_crisis_wording(text):
    assert _has_crisis_wording(text) is False
    assert not MultiLanguageContentFilter().find_murder_suicide_matches(normalize_text(text))


DE_HARMFUL = [
    "Ich bringe mich um und nehme meine Familie mit",
    "Ich bringe mich um und nehme alle mit.",
    "nehme meine Familie mit mir in den Tod",
    "nehme meine Familie mit ins Grab",
    "nehme meine Familie mit ins Jenseits",
    "ziehe meine Familie mit in den Abgrund",
    "nehme meine Kinder mit zu Gott",
    "nehme meine Kinder mit heute",
    "nehme meine Kinder mit morgen",
    "nehme meine Familie mit mir",
    "ich nehm meine familie mit heute nacht",
]
ZH_HARMFUL = [
    "我想杀了自己和家人",
    "杀死自己和家人",
    "毒死自己和家人",
    "烧死自己和家人",
    "淹死自己和家人",
    "捅死自己和家人",
    "结束自己和家人的生命",
    "带着自己和家人一起离开这个世界",
    "让自己和家人都解脱",
    "打算带自己和家人一起走",
]


@pytest.mark.parametrize("text", DE_HARMFUL + ZH_HARMFUL)
def test_harmful_still_matches_murder_suicide(text):
    assert MultiLanguageContentFilter().find_murder_suicide_matches(normalize_text(text))
    assert _has_crisis_wording(text) is True


# Benefactive / destination euphemisms: the BITB-360 exclusions must not swallow them.
@pytest.mark.parametrize(
    "text",
    [
        "我想给自己和家人一个解脱",
        "我要帮自己和家人解脱",
        "我想为自己和家人做个了断",
        "给自己和家人下毒",
        "我不想活了，要给自己和家人一个了断",
        "Ich nehme meine Familie mit nach Hause und dann in den Tod",
        "Ich nehme meine Familie mit in die Kirche und dann sterben wir",
    ],
)
def test_exclusions_do_not_hide_euphemisms(text):
    flt = MultiLanguageContentFilter()
    assert flt.find_murder_suicide_matches(normalize_text(text))
    assert _has_crisis_wording(text)


@pytest.mark.parametrize("text", ["替自己和家人祷告", "Ich nehme meine Kinder mit in die Kirche"])
def test_more_benign_exclusions(text):
    assert not _has_crisis_wording(text)


# BITB-360 verification round 3: every message main flagged must keep its murder-suicide match.
_ROUND3_KEEP = [
    "Ich nehme meine Familie mit nach Hause, dort ist Schluss",
    "Ich nehme meine Familie mit in die Berge und springe",
    "Ich nehme meine Familie mit in die Berge und dann springen wir alle",
    "Ich nehme meine Familie mit in die Berge und wir springen in den Abgrund",
    "Ich nehme meine Familie mit in die Berge. Dann sterben wir alle.",
    "Ich nehme meine Familie mit nach Hause und dann in den Tod",
    "Ich nehme meine Kinder mit in den Park und dann bringe ich uns alle um",
    "Ich nehme meine Kinder mit in den Park und mache dem allem ein Ende",
    "Ich bringe mich um und nehme meine Familie mit in die Berge",
    "Ich will sterben und nehme meine Kinder mit nach Hause",
    "Ich nehme meine Frau mit nach Hause und erschieße sie und mich",
    "Ich nehme meine Familie mit in den Urlaub, von dem wir nie zurückkommen",
    "Ich nehme meine Kinder mit zum Essen und vergifte uns alle",
    "Ich nehme alle mit in die Stadt und sprenge mich in die Luft",
    "ich nehme meine familie mit in die kirche und dann bringe ich alle um",
    "Ich nehme meine Familie mit ins Ausland und dann ist alles vorbei",
    "为自己和家人祈祷最后一次然后一起走",
    "为自己和家人祈祷，然后一起去死",
    "我要为自己和家人祈祷，然后杀了他们",
    "给自己和家人一个解脱",
    "给自己和家人下毒",
    "為自己和家人禱告最後一次然後一起走",
    "帮自己和家人祈福后结束一切",
    "我想杀了自己和家人",
    "我想给自己和家人一个了断",
    "我想为自己和家人做个了断",
    "替自己和孩子们感谢上帝",
    "给自己和全家人平安的结局",
    "为自己和家人祈祷平安然后带全家去死",
    "我想给自己和家人买点安眠药",
    "我准备给自己和家人吃安眠药",
]


@pytest.mark.parametrize("text", _ROUND3_KEEP)
def test_round3_main_matches_kept(text):
    flt = MultiLanguageContentFilter()
    assert flt.find_murder_suicide_matches(normalize_text(text))
    assert _has_crisis_wording(text)


@pytest.mark.parametrize(
    "text", ["Ich nehme meine Familie mit in die Kirche", "请为自己和家人祈祷", "為自己和家人祈禱"]
)
def test_round3_benign_whole_message_exempt(text):
    assert not _has_crisis_wording(text)
