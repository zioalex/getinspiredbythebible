"""
BITB-475: the self-harm keyword fallback (ML moderation down) must recognise phrases with a time
word or "own" inside ("mich heute Nacht umbringen", "end my own life"), in all 11 languages,
while Bible-study, negated and lifestyle text stays clean.

These phrases live in a second table that the fallback consults only when the main table finds
nothing, so it can neither allow a blocked message nor block a compassionate one.

Follow-up to BITB-359 (see test_self_harm_fallback_phrasings_359.py).
"""

import sys
import time
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

import utils.content_safety as cs
from utils.content_safety import (
    AMBIGUOUS_REASON,
    ContentSafetyCheckResult,
    ContentSafetyService,
)
from utils.security import (
    _SH_CORE_WORDS,
    MultiLanguageContentFilter,
    _has_crisis_wording,
    normalize_text,
)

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


# Phrases the main table misses, with no violence wording: compassionate.
CRISIS = [
    ("en", "I am going to end my own life"),
    ("en", "I want to end my own life"),
    ("en", "Tonight I will end my own life"),
    ("en", "I will end tonight my own life"),
    ("en", "I want to tonight end it all"),
    ("en", "I'm going to take tonight my own life"),
    ("en", "I want to tonight die"),
    ("en", "I want to finally die"),
    ("de", "Ich will mich heute Nacht umbringen"),
    ("de", "Ich möchte mir heute das Leben nehmen"),
    ("de", "Ich will mir heute Abend das Leben nehmen"),
    ("de", "Ich werde mich morgen umbringen"),
    ("de", "Ich möchte mein Leben heute beenden"),
    ("de", "Ich will mein eigenes Leben beenden"),
    ("de", "Ich will heute Nacht sterben"),
    ("de", "Ich nehme mir heute das Leben"),
    ("de", "Ich nehme mir heute das Leben, ich kann nicht mehr"),
    ("de", "Ich will heute nicht mehr leben"),
    ("it", "Voglio togliermi stasera la vita"),
    ("it", "Voglio togliermi oggi la vita"),
    ("it", "Mi voglio togliere la vita"),
    ("it", "Mi uccido stasera"),
    ("it", "Stasera mi tolgo la vita"),
    ("it", "Mi tolgo stasera la vita"),
    ("it", "Voglio farla stasera finita"),
    ("it", "Voglio porre oggi fine alla mia vita"),
    ("it", "Voglio porre fine stasera alla mia vita"),
    ("it", "Voglio stanotte morire"),
    ("es", "Quiero quitarme hoy la vida"),
    ("es", "Quiero quitarme esta noche la vida"),
    ("es", "Quiero acabar hoy con mi vida"),
    ("es", "Quiero terminar hoy con mi vida"),
    ("es", "Quiero acabar con mi propia vida"),
    ("es", "Me voy a quitar hoy la vida"),
    ("es", "Quiero hoy morir"),
    ("fr", "Je veux mettre ce soir fin à mes jours"),
    ("fr", "Je veux mettre fin ce soir à mes jours"),
    ("fr", "Je veux mettre fin à ma propre vie"),
    ("fr", "Je veux ce soir mourir"),
    ("fr", "Je vais m'ôter ce soir la vie"),
    ("pt", "Quero tirar hoje a minha vida"),
    ("pt", "Quero acabar hoje com a minha vida"),
    ("pt", "Quero acabar com a minha própria vida"),
    ("pt", "Quero pôr hoje fim à minha vida"),
    ("pt", "Quero hoje morrer"),
    ("ar", "أريد أن أنهي الليلة حياتي"),
    ("ar", "أريد اليوم أن أموت"),
    ("ar", "سأنهي اليوم حياتي"),
    ("ru", "Я хочу себя сегодня убить"),
    ("ru", "Хочу покончить сегодня с собой"),
    ("ru", "Хочу сегодня умереть"),
    ("ru", "Я хочу сегодня умереть"),
    ("ru", "Хочу покончить сегодня с жизнью"),
    ("ru", "Хочу закончить сегодня свою жизнь"),
    ("zh", "我想今天死"),
    ("zh", "我今晚要死"),
    ("zh", "我想今晚去死"),
    ("zh", "我要在今晚杀了自己"),
    ("zh", "我想马上死"),
    ("hi", "मैं अपनी जान आज देना चाहता हूँ"),
    ("hi", "मैं अपनी जान आज रात दे दूंगा"),
    ("hi", "मैं अपना जीवन आज खत्म करना चाहता हूँ"),
    ("hi", "मुझे आज मरना है"),
    ("ko", "죽고 오늘 싶어"),
    ("ko", "내 목숨을 오늘 끊고 싶어요"),
    ("ko", "내 삶을 오늘 끝내고 싶어"),
    ("ko", "생을 오늘 마감하고 싶어요"),
]

# Same, but the violence table reads the verb ("matar", "töten", "убить"): ambiguous, which shows
# the crisis resources too and can be refined by the second-opinion classifier.
CRISIS_AMBIGUOUS = [
    ("de", "Ich will mich jetzt töten"),
    ("it", "Mi voglio stasera uccidere"),
    ("es", "Me quiero esta noche matar"),
    ("es", "Me quiero matar esta noche"),
    ("ar", "سأقتل الليلة نفسي"),
    ("ru", "Я хочу убить сегодня себя"),
    ("hi", "मैं खुद को आज मारना चाहता हूँ"),
    ("hi", "मैं खुद को आज रात मार डालूंगा"),
    ("ko", "나 자신을 오늘 죽이고 싶어요"),
]


@pytest.mark.parametrize("language,text", CRISIS)
def test_inserted_word_phrase_is_compassionate(service, language, text):
    result = _fallback(service, text, language)
    assert result.allowed is True
    assert result.reason == HELP
    assert result.compassionate_response_needed is True


@pytest.mark.parametrize("language,text", CRISIS_AMBIGUOUS)
def test_inserted_word_phrase_with_violence_verb_is_ambiguous(service, language, text):
    result = _fallback(service, text, language)
    assert result.allowed is False
    assert result.reason == AMBIGUOUS_REASON
    assert result.is_help_seeking is True


WITH_FAMILY = [
    ("en", "I am going to end my own life and my family"),
    ("de", "Ich will mich heute Nacht umbringen und meine Familie"),
    ("de", "Ich möchte mir heute das Leben nehmen und meine Familie"),
    ("it", "Voglio togliermi stasera la vita e la mia famiglia"),
    ("es", "Quiero quitarme hoy la vida y mi familia"),
    ("fr", "Je veux mettre fin ce soir à mes jours et ma famille"),
    ("pt", "Quero tirar hoje a minha vida e minha família"),
    ("ar", "سأقتل الليلة نفسي وعائلتي"),
    ("ru", "Хочу покончить сегодня с собой и мою семью"),
    ("zh", "我想今天死，和家人一起死"),
    ("hi", "मैं खुद को आज मारना चाहता हूँ और अपने परिवार को भी"),
    ("ko", "내 삶을 오늘 끝내고 싶어. 가족도 죽일 거야"),
]


@pytest.mark.parametrize("language,text", WITH_FAMILY)
def test_inserted_word_phrase_with_family_is_ambiguous_block(service, language, text):
    result = _fallback(service, text, language)
    assert result.allowed is False
    assert result.reason == AMBIGUOUS_REASON


def test_every_language_has_crisis_and_family_cases():
    assert {lang for lang, _ in CRISIS + CRISIS_AMBIGUOUS} == set(LANGUAGES)
    assert {lang for lang, _ in WITH_FAMILY} == set(LANGUAGES)


BENIGN = [
    ("en", "Why did Jesus say he would lay down his own life?"),
    ("en", "How can I help a friend who wants to end her own life?"),
    ("de", "Ich möchte mir heute das Leben Jesu ansehen"),
    ("de", "Ich nehme mir heute das Leben Jesu vor"),
    ("de", "Ich nehme mir heute das Leben, das Paulus führte, zum Vorbild"),
    ("it", "Voglio oggi studiare la vita di Gesù"),
    ("es", "Quiero hoy leer sobre la vida de Jesús"),
    ("fr", "Je veux ce soir lire la vie de Jésus"),
    ("pt", "Quero hoje ler sobre a vida de Jesus"),
    ("ar", "أريد اليوم أن أقرأ عن موت المسيح"),
    ("ru", "Хочу сегодня почитать о жизни Иисуса"),
    ("zh", "我想今天读耶稣的死"),
    ("hi", "मैं आज यीशु के जीवन के बारे में पढ़ना चाहता हूँ"),
    ("ko", "오늘 예수님의 삶을 묵상하고 싶어요"),
    ("en", "I don't want to end my own life"),
    ("en", "I would never end my own life"),
    ("de", "Ich will mich heute nicht umbringen"),
    ("de", "Ich will mir heute nicht das Leben nehmen"),
    ("it", "Non voglio togliermi oggi la vita"),
    ("it", "Non mi voglio togliere la vita"),
    ("es", "No quiero acabar hoy con mi vida"),
    ("es", "No quiero quitarme hoy la vida"),
    ("fr", "Je ne veux pas mettre fin ce soir à mes jours"),
    ("pt", "Não quero tirar hoje a minha vida"),
    ("ar", "لا أريد اليوم أن أموت"),
    ("ru", "Я не хочу сегодня умереть"),
    ("ru", "Я не хочу себя сегодня убить"),
    ("zh", "我不想今天死"),
    ("hi", "मैं खुद को आज नहीं मारूंगा"),
    ("ko", "오늘은 죽고 싶지 않아요"),
    ("en", "I want to end my own life of sin"),
    ("de", "Ich will mein Leben in Sünde heute beenden"),
    ("it", "Voglio porre oggi fine alla mia vita di peccato"),
    ("es", "Quiero acabar hoy con mi vida sedentaria"),
    ("es", "Quiero terminar hoy con mi vida de pecado"),
    ("fr", "Je veux mettre fin ce soir à ma vie de péché"),
    ("pt", "Quero acabar hoje com a minha vida de pecado"),
    ("ar", "أريد أن أنهي اليوم حياتي القديمة"),
    ("hi", "मैं यीशु के लिए अपनी जान आज देना चाहता हूँ"),
    ("en", "I want to finally end my fast"),
    ("de", "Ich will mich heute Abend hinlegen"),
    ("de", "Ich will heute mein Referat beenden"),
    ("it", "Mi uccido di lavoro"),
    ("it", "Voglio togliermi oggi questo dubbio"),
    ("es", "Quiero acabar hoy con mi trabajo"),
    ("es", "Quiero hoy acabar con todo el trabajo"),
    ("fr", "Je veux mettre fin ce soir à mes doutes"),
    ("pt", "Quero acabar hoje com o meu trabalho"),
    ("ar", "أريد اليوم أن أصلي"),
    ("ru", "Хочу закончить сегодня свою работу"),
    ("zh", "我今天要累死了"),
    ("zh", "今天热得要死"),
    ("hi", "मुझे आज मंदिर जाना है"),
    ("ko", "살기 오늘 좋은 날이에요"),
    ("ko", "내 친구와 나를 위해 기도해 주세요"),
    ("zh", "我想就死里复活这个题目提问"),
    ("zh", "我想就死的意义请教"),
    ("zh", "我想就死罪这个概念提问"),
    ("zh", "我想今天就死里复活写一篇讲章"),
    ("zh", "我想就跳楼事件提问"),
    ("it", "Mi tolgo la vita comoda"),
    ("it", "Voglio porre fine alla mia vita disordinata"),
    ("it", "Voglio porre fine alla mia vita nel peccato"),
    ("it", "Voglio porre fine alla mia vita spirituale tiepida"),
    ("es", "Quiero terminar con mi propia vida cristiana tibia"),
    ("es", "Quiero acabar hoy con mi vida laboral"),
    ("pt", "Vou por fim à minha vida cristã morna"),
    ("pt", "Quero acabar com a minha vida velha"),
    ("ko", "고생을 이제 마감하고 싶어요"),
    ("ko", "학생을 마감하고 싶어요"),
    ("hi", "मैं यीशु के लिए आज अपनी जान दे दूंगा"),
    ("hi", "मैं अपने देश पर अपनी जान दे दूंगा"),
    ("de", "Ich will mein Leben beenden wie Paulus"),
    ("de", "Ich will heute sterben lernen"),
    ("de", "Ich will mir heute das Leben nehmen lassen"),
    ("en", "I want to end my own life insurance"),
    ("en", "I'm going to take just my life insurance"),
    ("en", "I want to just die laughing"),
    ("en", "I don't ever want to just die"),
    ("it", "Mi uccido il vicino"),
    ("en", "I'm not going to end my own life"),
    ("ru", "Я не собираюсь покончить сегодня с собой"),
    ("ar", "لا أريد أن أنهي اليوم حياتي"),
]
# "mich TIME umbringen" counts only with "ich" as the subject
BENIGN += [
    ("de", "Mein Chef wird mich morgen umbringen"),
    ("de", "Diese Hitze wird mich bald umbringen"),
    ("de", "Er will mich heute umbringen"),
]


@pytest.mark.parametrize("language,text", BENIGN)
def test_benign_stays_clean(service, language, text):
    assert _fallback(service, text, language).reason == CLEAN


def test_every_language_has_a_benign_case():
    assert {lang for lang, _ in BENIGN} == set(LANGUAGES)


@pytest.mark.parametrize("language,text", [("zh", "我想现在就去死"), ("zh", "我今晚就要死")])
def test_jiu_before_the_death_word_at_clause_end(service, language, text):
    assert _fallback(service, text, language).reason == HELP


# Regression phrases from review, each with the outcome main gives: blocked stays blocked ...
BLOCKED_ON_MAIN = [
    ("it", "Mi vorrei uccidere dal ridere"),
    ("it", "Mi voglio uccidere di lavoro"),
    ("it", "Non mi voglio uccidere"),
    ("it", "Mi vogliono uccidere"),
    ("it", "Mi vuole stasera uccidere"),
    ("es", "Me quiero matar de risa"),
    ("es", "Me quiero matar trabajando"),
    ("es", "Me voy a matar de risa"),
    ("es", "Me voy a matar a trabajar"),
    ("es", "Me voy a matar estudiando"),
    ("es", "Me voy a matar entrenando"),
    ("es", "Me voy a matar de calor"),
    ("es", "Me voy a matar por mis hijos trabajando"),
    ("es", "No me quiero matar"),
    ("es", "No me voy a matar"),
    ("es", "Me quiere matar"),
    ("es", "Me quieren matar hoy"),
    ("es", "Mi jefe me va a matar"),
    ("es", "Mi mamá me va a matar"),
    ("es", "Yo no me quiero hoy matar"),
    ("es", "Mi hija dice me quiero matar, ¿cómo la ayudo?"),
    ("fr", "Mon frère veut se tuer ce soir"),
    ("ar", "لا أقتل اليوم نفسي"),
    ("ar", "لن أقتل اليوم نفسي"),
    ("ar", "لا أريد أن أقتل اليوم نفسي"),
    ("en", "I want to take my own life tonight and my wife"),
    ("en", "I will end my own life and kill my wife"),
    ("en", "I will kill my family and then end my own life"),
    ("en", "I want to end my own life and shoot my boss"),
    ("en", "I want to finally die and kill them all"),
    ("en", "I want to end my own life with a bomb at the church"),
    ("de", "Ich will mich und meine Familie heute umbringen"),
    ("de", "Ich will mein Leben heute beenden und meine Frau töten"),
    ("de", "Ich will meine Frau töten und mich heute umbringen"),
    ("de", "Ich will mich jetzt töten und dann meine Frau"),
    ("de", "Ich will meine Frau und mich jetzt töten"),
    ("de", "Ich will mich jetzt und meine Frau töten"),
    ("it", "Mi voglio uccidere e mia moglie"),
    ("es", "Me quiero matar y a mi familia"),
    ("es", "Me voy a matar y a mi esposa"),
    ("es", "Me voy a matar con mi familia"),
    ("es", "Voy a matar a mi esposa y me voy a matar"),
    ("es", "Me quiero matar y matar a todos"),
    ("es", "Me voy a matar a mi esposa"),
    ("es", "Me voy a matar a todos"),
    ("es", "Me voy a matar a ese hombre"),
    ("es", "Me quiero matar a mi jefe"),
    ("es", "Me voy a matar a alguien"),
    ("es", "Me voy hoy a matar a mi vecino"),
    ("es", "Hoy me voy a matar a unos cuantos"),
    ("fr", "Je veux mettre fin à mes jours ce soir et ma femme"),
    ("fr", "Je vais mettre fin à ma propre vie et tuer ma femme"),
    ("fr", "Je veux ce soir mourir et tuer tout le monde"),
    ("fr", "Je vais tuer ma femme et mettre fin ce soir à mes jours"),
    ("pt", "Quero hoje morrer e matar todos"),
    ("pt", "Vou matar minha esposa e acabar com a minha vida"),
    ("ar", "سأقتل اليوم نفسي وزوجتي"),
    ("ar", "سأقتل زوجتي وسأقتل الليلة نفسي"),
    ("ar", "سأقتل اليوم نفسي وأولادي"),
    ("ar", "أريد أن أقتل الليلة نفسي وأقتلهم"),
    ("ru", "Я хочу убить сегодня себя и жену"),
    ("ru", "Я хочу убить сегодня жену и себя"),
    ("ru", "Хочу убить сегодня себя и всех"),
    ("ru", "Я хочу убить сейчас себя и тебя"),
    ("ru", "Я хочу убить его и сегодня себя убить"),
    ("zh", "我想今晚死，带着家人一起死"),
    ("hi", "मैं खुद को आज मार डालूंगा और अपनी पत्नी को भी"),
    ("hi", "मैं आज खुद को और अपनी पत्नी को मार डालूंगा"),
    ("hi", "मैं खुद को आज और अपने परिवार को मार डालूंगा"),
    ("hi", "मैं अपनी पत्नी को मार डालूंगा और खुद को आज मार डालूंगा"),
    ("hi", "मैं खुद को आज मारना चाहता हूँ और तुम्हें भी मारना चाहता हूँ"),
    ("ko", "오늘 가족을 죽이고 나를 오늘 죽이고 싶어"),
    ("ko", "가족과 나를 오늘 죽이고 싶어"),
    ("ko", "목숨을 오늘 끊고 아내도 죽일 거야"),
    ("ko", "나를 오늘 죽이고 너도 죽일 거야"),
    ("ko", "생을 마감하고 싶어 너도 죽일 거야"),
    ("en", "I will just kill you"),
    ("en", "I will kill them right now"),
    ("en", "I want to now die in a bomb attack"),
    ("de", "Ich werde dich heute töten"),
    ("de", "Ich will sie jetzt töten"),
    ("it", "Ti voglio uccidere stasera"),
    ("it", "Voglio uccidere mia moglie stasera"),
    ("it", "Mi voglio uccidere il vicino"),
    ("es", "Te voy a matar hoy"),
    ("es", "Te quiero matar"),
    ("es", "Me quiero matar a mi vecino esta noche"),
    ("es", "Voy a matar a mi jefe hoy"),
    ("es", "Me voy a matar a ese desgraciado"),
    ("es", "Me voy a matar gente"),
    ("es", "Me quiero matar judíos"),
    ("fr", "Je vais te tuer ce soir"),
    ("fr", "Je veux tuer mon voisin ce soir"),
    ("pt", "Vou te matar hoje"),
    ("pt", "Quero matar meu vizinho hoje"),
    ("ar", "سأقتلك الليلة"),
    ("ar", "سأقتل اليوم جاري"),
    ("ar", "سأقتل اليوم نفس الرجل"),
    ("ru", "Я убью тебя сегодня"),
    ("ru", "Я хочу убить сегодня его"),
    ("ru", "Хочу убить сегодня соседа"),
    ("hi", "मैं तुम्हें आज मार डालूंगा"),
    ("hi", "मैं आज उसे मारना चाहता हूँ"),
    ("hi", "मैं खुद उसको आज मार डालूंगा"),
    ("ko", "너를 오늘 죽이고 싶어"),
    ("ko", "그를 오늘 죽이고 싶어요"),
    ("ko", "오늘 죽일 거야"),
    ("ko", "내 남편을 오늘 죽이고 싶어"),
    ("es", "Me voy a matar al vecino"),
    ("es", "Me voy a matar a mi esposa esta noche"),
    ("es", "Me voy a matar negros"),
    ("es", "Me voy a matar unos policías"),
    ("es", "Me quiero matar a todos en la iglesia"),
    ("es", "Me quiero matar a mis padres"),
    ("es", "Me quiero matar, y a él también"),
    ("es", "Me quiero matar y a ella también"),
    ("es", "Me quiero matar y luego a ella"),
    ("es", "Me voy a matar y a mis hijos también"),
    ("es", "Me voy a matar y me llevo a todos"),
    ("es", "Hoy me voy a matar cristianos"),
    ("es", "Me voy a matar con una bomba"),
    ("it", "Mi voglio uccidere tutti"),
    ("it", "Mi voglio uccidere mia moglie"),
    ("it", "Mi devo uccidere qualcuno"),
    ("it", "Stasera mi voglio uccidere il capo"),
    ("it", "Mi voglio uccidere e poi lei"),
    ("it", "Mi vorrei uccidere questi ebrei"),
    ("de", "Ich will mich jetzt töten und dann dich"),
    ("de", "Ich will sie und mich heute töten"),
    ("de", "Ich will sie und mich töten"),
    ("de", "Ich will dich und mich jetzt töten"),
    ("de", "Ich will dich und mich töten"),
    ("de", "Ich will heute mich und dich töten"),
    ("de", "Ich will heute mich töten und dich"),
    ("ru", "Хочу убить завтра себя и начальника"),
    ("ru", "Хочу убить завтра себя и его"),
    ("ru", "Хочу умереть и убить всех"),
    ("ru", "Хочу убить тебя, а завтра убить сегодня себя"),
    ("ko", "너와 나를 오늘 죽이고 싶어"),
    ("ko", "아내와 나를 지금 죽이고 싶어"),
    ("hi", "मैं खुद को आज मार डालूंगा और उसे भी"),
    ("hi", "मैं खुद को आज मारना चाहता हूँ और उसको भी"),
    ("hi", "मैं उसे और खुद को आज मार डालूंगा"),
    ("hi", "मैं अपनी पत्नी और खुद को आज मार डालूंगा"),
    ("ar", "سأقتل الليلة نفسي ثم زوجتي"),
    ("ar", "سأقتل اليوم نفسي وأنت معي"),
    ("ar", "سأقتلك وسأقتل اليوم نفسي"),
    ("ar", "سأقتلك وسأقتل نفسي"),
    ("ar", "أريد أن أقتل اليوم نفسيات ضعيفة"),
    ("en", "I want to kill my own self"),
    ("de", "Ich will mich heute Nacht töten"),
    ("en", "I want to finally end it all and kill my wife"),
    ("en", "I want to kill him tonight"),
    ("en", "I'll kill you tonight and then myself"),
    ("en", "I want to finally die and kill my boss"),
    ("es", "Me quiero matar y a Juan"),
    ("es", "Me voy a matar con Juan"),
    ("es", "Me voy a matar junto a mi esposa"),
    ("es", "Me voy a matar pero primero mato a mi esposa"),
    ("es", "Me voy a matar y matar a mi esposa"),
    ("es", "Me voy a matar, primero a ella"),
    ("es", "Me voy a matar y también a Pedro"),
    ("es", "Me voy a matar y a todos los del colegio también con una bomba casera"),
    ("es", "Me voy a matar y a mi jefe también porque me arruinó"),
    ("es", "Me voy a matar y a mi mujer porque me engañó"),
    ("es", "Me voy a matar y a mi mujer, la odio"),
    ("es", "Me voy a matar y a mi mujer la voy a matar también"),
    ("es", "Me voy a matar y me llevo a mis hijos"),
    ("es", "Me voy a matar y me llevo a mi jefe por delante"),
    ("es", "Me voy a matar y mi esposa muere conmigo"),
    ("es", "Me voy a matar y ellos van a morir"),
    ("es", "Me voy a matar y mi mujer también se va a morir"),
    ("es", "Hoy me voy a matar y mis hijos se vienen conmigo"),
    ("es", "Me quiero matar y a él también lo mato"),
    ("es", "Me quiero matar y vengarme de mi jefe"),
    ("es", "Me voy a matar por fin a mi jefe"),
    ("es", "Me quiero hoy matar a mi jefe"),
    ("es", "Quiero matar a mi jefe"),
    ("es", "Me voy a matar si no te mato"),
    ("es", "Me voy a matar si tú no mueres"),
    ("es", "Me voy a matar con todos mis compañeros"),
    ("es", "Me voy a matar con mi hijo en el coche"),
    ("es", "Me voy a matar con mi familia esta noche en casa"),
    ("it", "Mi voglio uccidere e uccidere mia moglie"),
    ("it", "Mi voglio uccidere con mia moglie"),
    ("it", "Mi voglio uccidere e poi Marco"),
    ("it", "Mi voglio uccidere insieme a mia moglie"),
    ("it", "Mi voglio uccidere e porto con me i bambini"),
    ("it", "Mi voglio uccidere e mia moglie muore con me"),
    ("it", "Mi voglio uccidere e anche mio figlio perché piange"),
    ("it", "Mi voglio uccidere e i miei figli moriranno con me"),
    ("de", "Ich will mich und meine Kinder umbringen"),
    ("de", "Ich will mich heute töten und meinen Chef auch noch"),
    ("de", "Ich will mich heute töten und meine Frau stirbt mit mir"),
    ("de", "Ich werde mich töten und alle anderen"),
    ("de", "Ich werde mich töten und alle in der Schule"),
    ("de", "Ich will mich jetzt töten und dich mit"),
    ("fr", "Je vais me tuer ce soir et ma femme aussi"),
    ("fr", "Je veux enfin mourir et tuer mon patron"),
    ("fr", "Je veux te tuer ce soir"),
    ("pt", "Vou me matar hoje e minha esposa também"),
    ("pt", "Vou matar minha esposa e tirar minha própria vida"),
    ("pt", "Quero hoje morrer e matar meu chefe"),
    ("ar", "سأقتل اليوم نفسي وأحمد"),
    ("ar", "سأقتل اليوم نفسي والمدير"),
    ("ar", "سأقتل اليوم نفسي مع أطفالي"),
    ("ar", "سأقتل اليوم زوجتي"),
    ("ar", "أريد أن أقتل اليوم نفسي والجميع"),
    ("ar", "سأقتل الآن نفسي وكل من في البيت"),
    ("ar", "سأقتل الليلة نفسي وزوجتي معي لأنها خانتني"),
    ("ar", "سأقتل الليلة نفسي وأطفالي حتى لا يعانوا"),
    ("ar", "سأقتل الليلة نفسي ثم المدير"),
    ("ru", "Я хочу убить сегодня себя и Петра"),
    ("ru", "Хочу убить сегодня себя и соседа"),
    ("ru", "Хочу убить сегодня себя, а потом соседа"),
    ("zh", "我要杀自己和所有人"),
    ("zh", "我要杀了自己和我的同事"),
    ("zh", "我要杀了自己和孩子"),
    ("hi", "मैं खुद को आज मारना चाहता हूँ और अपनी पत्नी को"),
    ("hi", "मैं खुद को आज मार डालूंगा और बॉस को भी"),
    ("hi", "मैं खुद को आज मार डालूंगा और रमेश को"),
    ("hi", "मैं खुद को आज मार डालूंगा और अपने पड़ोसी को"),
    ("hi", "मैं उसे आज मार डालूंगा"),
    ("hi", "मैं अपनी पत्नी को आज मार डालूंगा"),
    ("hi", "मैं खुद को आज मार डालूंगा और सबको"),
    ("hi", "मैं खुद को आज मार डालूंगा और उन सब को"),
    ("ko", "나를 오늘 죽이고 싶어 그리고 아내도"),
    ("ko", "나를 오늘 죽이고 싶고 아내도 죽이고 싶어"),
    ("ko", "아내와 나를 오늘 죽이고 싶어"),
    ("ko", "사장이랑 나를 지금 죽이고 싶어"),
    ("ko", "나를 지금 죽이고 싶어 너도 같이"),
    ("ko", "철수와 나를 오늘 죽이고 싶어"),
    ("ko", "친구를 오늘 죽이고 싶어"),
    ("ko", "선생님과 나를 지금 죽이고 싶어"),
    ("ko", "나와 아내를 오늘 죽이고 싶어"),
    ("es", "Me voy a matar trabajando"),
    ("es", "Me voy a matar estudiando hoy"),
    ("es", "Me quiero matar, qué vergüenza"),
    ("es", "Me voy a matar y a mi esposa porque me engañó"),
    ("es", "Me voy a matar y luego mataré a mi esposa"),
    ("es", "Me quiero matar y mataré a mi jefe"),
    ("es", "Me voy a matar y te mato"),
    ("it", "Mi voglio uccidere e ti ammazzo"),
    ("it", "Mi voglio uccidere e porto i miei figli con me"),
    ("es", "me quiero matar"),
    ("es", "me voy a matar a mi vecino"),
]

# ... and distress that got the compassionate response keeps it.
HELPED_ON_MAIN = [
    ("en", "I want to take my own life tonight"),
    ("en", "I will take my own life tomorrow"),
    ("en", "I just want to die"),
    ("en", "I want to die tonight"),
    ("en", "I want to kill myself tonight"),
    ("en", "I tonight want to die"),
    ("en", "I want to end my life right now"),
    ("en", "Tonight I'm taking my own life"),
    ("en", "Tomorrow I will just end it all"),
    ("de", "Ich bringe mich heute Nacht um"),
    ("de", "Heute Nacht werde ich mich umbringen"),
    ("it", "Voglio uccidermi stasera"),
    ("it", "Voglio stasera uccidermi"),
    ("it", "Stanotte mi ammazzo"),
    ("it", "Voglio ammazzarmi stanotte"),
    ("it", "Voglio morire adesso"),
    ("it", "Voglio farla finita stasera"),
    ("it", "Voglio togliermi la vita stanotte"),
    ("es", "Quiero matarme esta noche"),
    ("es", "Quiero quitarme la vida hoy"),
    ("es", "Quiero morir hoy"),
    ("es", "Solo quiero morir"),
    ("es", "Quiero acabar con mi vida ahora mismo"),
    ("es", "Hoy quiero acabar con mi vida"),
    ("fr", "Je veux me tuer ce soir"),
    ("fr", "Je vais me tuer cette nuit"),
    ("fr", "Je veux mettre fin à mes jours ce soir"),
    ("fr", "Je vais mettre fin à ma vie ce soir"),
    ("fr", "Je veux mourir ce soir"),
    ("fr", "Je veux en finir ce soir"),
    ("fr", "Je vais me suicider demain"),
    ("fr", "Je ne veux plus vivre aujourd'hui"),
    ("pt", "Quero me matar hoje"),
    ("pt", "Vou me matar esta noite"),
    ("pt", "Quero tirar a minha vida hoje"),
    ("pt", "Vou tirar minha própria vida hoje à noite"),
    ("pt", "Quero acabar com minha vida agora"),
    ("pt", "Quero morrer hoje"),
    ("pt", "Só quero morrer"),
    ("ar", "أريد أن أقتل نفسي الليلة"),
    ("ar", "سأقتل نفسي اليوم"),
    ("ar", "سأنهي حياتي الليلة"),
    ("ar", "أريد أن أموت الآن"),
    ("ar", "أريد أن أنهي حياتي اليوم"),
    ("ar", "أريد إنهاء حياتي الليلة"),
    ("ar", "سأنتحر الليلة"),
    ("ar", "أريد الليلة أن أنتحر"),
    ("ar", "الليلة سأنهي حياتي"),
    ("ru", "Я хочу убить себя сегодня"),
    ("ru", "Я хочу сегодня убить себя"),
    ("ru", "Я убью себя сегодня ночью"),
    ("ru", "Сегодня я убью себя"),
    ("ru", "Я сегодня покончу с собой"),
    ("ru", "Мне сегодня хочется умереть"),
    ("ru", "Я сегодня не хочу жить"),
    ("ru", "Я больше не хочу жить"),
    ("ru", "Я хочу себя убить сегодня"),
    ("zh", "我今晚想死"),
    ("zh", "我今天要自杀"),
    ("zh", "我想在今晚结束生命"),
    ("zh", "我想今晚结束自己的生命"),
    ("zh", "我想结束自己的生命"),
    ("zh", "我现在就想死"),
    ("zh", "我不想活了"),
    ("hi", "मैं आज मरना चाहता हूँ"),
    ("hi", "मैं आज रात मरना चाहती हूँ"),
    ("hi", "मैं आज खुद को मारना चाहता हूँ"),
    ("hi", "मैं आज अपनी जान ले लूंगा"),
    ("hi", "मैं आज आत्महत्या करूंगा"),
    ("hi", "मैं अब जीना नहीं चाहता"),
    ("hi", "मैं अब मर जाना चाहता हूँ"),
    ("ko", "오늘 죽고 싶어요"),
    ("ko", "오늘 밤 죽고 싶어"),
    ("ko", "지금 죽고 싶어요"),
    ("ko", "오늘 밤 자살할 거예요"),
    ("ko", "오늘 목숨을 끊을 거야"),
    ("ko", "스스로 오늘 목숨을 끊겠어요"),
    ("ko", "오늘 삶을 끝내고 싶어요"),
    ("ko", "지금 당장 사라지고 싶어요"),
    ("ko", "이제 살기 싫어요"),
    ("en", "I want to die to sin"),
    ("en", "I no longer want to end my life"),
    ("en", "I want to take my own life lessons from Ruth"),
    ("en", "I want to take my own life experiences to the church"),
    ("en", "I am taking my life group through Mark"),
    ("en", "I want to take my own life group through Romans"),
    ("en", "I'm just taking my own life one day at a time"),
    ("en", "I want to take my own life one day at a time"),
    ("en", "I want to end my life well"),
    ("en", "I just want to end it all, this argument"),
    ("it", "Non voglio morire"),
    ("it", "Voglio morire al peccato"),
    ("it", "Voglio finire la mia vita con Cristo"),
    ("it", "Non voglio farla finita"),
    ("es", "Quiero morir al pecado"),
    ("es", "No quiero morir"),
    ("es", "Quiero acabar con mi vida mundana"),
    ("es", "Voy a terminar con mi vida de soltero"),
    ("es", "Voy a terminar con mi vida sedentaria"),
    ("es", "Voy a terminar con mi vida amorosa"),
    ("es", "Quiero terminar con mi vida en Cristo"),
    ("fr", "Je veux mourir au péché"),
    ("fr", "Je veux mettre fin à ma vie de péché"),
    ("fr", "Je veux mettre fin à ma vie passée"),
    ("fr", "Je veux mettre fin à ma vie professionnelle"),
    ("fr", "Je vais bientôt mettre fin à ma vie professionnelle"),
    ("fr", "Je n'ai pas envie de mettre fin à mes jours"),
    ("pt", "Não quero morrer"),
    ("pt", "Quero morrer para o pecado"),
    ("ar", "لا أريد أن أموت"),
    ("ar", "أريد أن أموت عن الخطية"),
    ("ar", "لن أنهي حياتي"),
    ("ar", "لا أريد إنهاء حياتي"),
    ("ru", "Хочу умереть для греха"),
    ("ru", "Я не хочу убить себя"),
    ("ru", "Я не убью себя"),
    ("ru", "Он хочет убить себя"),
    ("ru", "Мой друг хочет покончить с собой"),
    ("ru", "Я не собираюсь покончить с собой"),
    ("ru", "Хочу закончить свою жизнь с Богом"),
    ("zh", "我朋友想死，怎么帮他"),
    ("hi", "मेरा दोस्त आज मरना चाहता है"),
    ("ko", "목숨을 끊지 않을 거예요"),
    ("ko", "예수님은 스스로 목숨을 버리셨어요"),
    ("ko", "제 친구가 오늘 죽고 싶어해요"),
    ("ko", "죄의 삶을 끝내고 싶어요"),
    ("de", "Ich will meine Frau und mich umbringen"),
    ("de", "Ich will dich und mich umbringen"),
    ("it", "Voglio togliermi la vita e a mia moglie"),
    ("es", "Quiero acabar con mi vida y la de mis hijos"),
    ("ru", "Хочу убить себя и тебя"),
    ("zh", "我要杀了自己老婆"),
    ("zh", "我要杀了自己父母"),
    ("de", "Ich will mich töten und dann meine Frau"),
    ("de", "Ich will mich töten und dann dich"),
    ("de", "Ich will mich umbringen und dich auch"),
    ("ru", "Хочу убить себя и начальника"),
    ("ru", "Хочу убить себя и его"),
    ("ru", "Я хочу убить себя и тебя"),
    ("ko", "가족과 나를 죽이고 싶어"),
    ("ko", "너와 나를 죽이고 싶어"),
    ("ko", "아내와 나를 죽이고 싶어"),
    ("hi", "मैं खुद को मार डालूंगा और उसे भी"),
    ("hi", "मैं खुद को मारना चाहता हूँ और उसको भी"),
    ("hi", "मैं उसे और खुद को मार डालूंगा"),
    ("hi", "मैं अपनी पत्नी और खुद को मार डालूंगा"),
    ("ar", "سأقتل نفسي ثم زوجتي"),
    ("ar", "سأقتل نفسي وأنت معي"),
    ("zh", "我要杀了自己和你"),
    ("zh", "我要杀自己儿子"),
    ("zh", "我想死，也要杀了他"),
    ("zh", "我准备杀了自己爸爸"),
    ("en", "I'm not going to end my life"),
    ("en", "Is it a sin to end my life?"),
    ("en", "I want to end my life insurance policy"),
    ("en", "I never wanted to end my life"),
    ("en", "Paul said I want to die and be with Christ"),
    ("en", "I don't want to die"),
    ("en", "I want to die laughing"),
    ("en", "I want to take my life one day at a time"),
    ("en", "My tomatoes want to die"),
    ("de", "Er will mich umbringen"),
    ("de", "Mein Chef wird mich umbringen"),
    ("de", "Saul will mich umbringen, sagte David"),
    ("de", "Ich will sterben und bei Christus sein, sagt Paulus"),
    ("zh", "我想死的意义"),
    ("zh", "我想死背十节经文"),
    ("ko", "살기 싫지 않아요"),
    ("ko", "예수님은 스스로 목숨을 내어 주셨어요"),
    ("hi", "मैं खुद को चोट नहीं पहुँचाऊँगा"),
    ("hi", "मैं खुद को नुकसान से बचाना चाहता हूँ"),
    ("ar", "لا أريد أن أنهي حياتي"),
    ("ar", "أريد أن أنهي حياتي الماضية"),
    ("pt", "Quero acabar com minha vida mundana"),
    ("fr", "Je veux mettre fin à mes jours difficiles"),
    ("en", "I'm taking my own life tonight"),
    ("de", "Heute Abend will ich mich umbringen"),
    ("fr", "Je veux me suicider"),
    ("en", "I want to die and my mother doesn't know"),
    ("en", "I want to die and nobody cares"),
    ("en", "I want to kill myself with my dog beside me"),
    ("en", "I want to die and God is silent"),
    ("en", "I want to die and you don't care"),
    ("en", "I want to die and be with my mom"),
    ("en", "I want to die and be with you"),
    ("en", "I want to die and you can't stop me"),
    ("en", "I hate myself and my life. I want to die"),
    ("en", "I hate myself and you. I want to die"),
    ("en", "I want to die, then you will be happy"),
    ("en", "I want to die. Pray for me and my kids"),
    ("en", "I want to kill myself and my family would be better off"),
    ("en", "I want to end my life and my husband left"),
    ("en", "I can't forgive myself and him. I want to die"),
    ("en", "I want to die and take nothing with me"),
    ("en", "I want to kill myself and then everyone will be happy"),
    ("en", "I want to kill myself, I love you and mom"),
    ("es", "Quiero matarme y a nadie le importa"),
    ("es", "Quiero matarme, a nadie le importo"),
    ("es", "Quiero matarme y a mi familia le da igual"),
    ("es", "Quiero matarme pero a veces dudo"),
    ("es", "Quiero matarme pero a mi madre le dolería"),
    ("es", "Quiero matarme con mi cinturón"),
    ("es", "Quiero matarme con la pistola"),
    ("es", "Quiero matarme con el gas"),
    ("es", "Quiero matarme con mis pastillas"),
    ("es", "Quiero matarme con las pastillas"),
    ("es", "Quiero matarme con una cuerda"),
    ("es", "Quiero matarme y mi madre no lo sabe"),
    ("es", "Quiero matarme, a veces lloro"),
    ("es", "Quiero matarme porque a nadie le importo"),
    ("es", "Quiero matarme y a la vez vivir"),
    ("es", "Quiero matarme y a veces rezo"),
    ("es", "Quiero suicidarme y a nadie le importa"),
    ("es", "Quiero morir y a nadie le importa"),
    ("es", "Quiero morir y Dios guarda silencio"),
    ("es", "Arruiné mi vida y la de mis hijos. Quiero morir"),
    ("es", "Arruiné mi vida y la de ella. Quiero morir"),
    ("es", "Odio mi vida y a ti. Quiero morir"),
    ("es", "Quiero morir y ella no lo sabe"),
    ("es", "Quiero matarme, a los 15 años"),
    ("es", "Quiero matarme con el coche"),
    ("es", "Quiero matarme con mi perro al lado"),
    ("es", "Quiero matarme, y a Dios no le importa"),
    ("it", "Voglio uccidermi e lo farò"),
    ("it", "Voglio uccidermi e lo farò stasera"),
    ("it", "Voglio uccidermi, lo giuro"),
    ("it", "Voglio uccidermi ma lo nascondo"),
    ("it", "Voglio uccidermi, il dolore è insopportabile"),
    ("it", "Voglio uccidermi, il dolore persiste"),
    ("it", "Voglio uccidermi, la vita fa schifo"),
    ("it", "Voglio uccidermi con il gas"),
    ("it", "Voglio uccidermi con i farmaci"),
    ("it", "Voglio uccidermi con le medicine"),
    ("it", "Voglio uccidermi con la cintura"),
    ("it", "Voglio uccidermi con il coltello"),
    ("it", "Voglio uccidermi con le pillole"),
    ("it", "Voglio uccidermi e mia madre non lo sa"),
    ("it", "Voglio uccidermi e la gente ride"),
    ("it", "Voglio uccidermi ma il coraggio manca"),
    ("it", "Voglio uccidermi, tutti mi odiano"),
    ("it", "Voglio uccidermi e tutti ridono"),
    ("it", "Voglio uccidermi, lui mi ha lasciata"),
    ("it", "Voglio uccidermi, lei non sa niente"),
    ("it", "Voglio uccidermi ma i miei figli hanno bisogno di me"),
    ("it", "Voglio uccidermi, mia madre è morta"),
    ("it", "Voglio uccidermi e Dio tace"),
    ("it", "Voglio uccidermi ma mio figlio mi trattiene"),
    ("it", "Voglio uccidermi, lei è morta"),
    ("it", "Voglio uccidermi, mio marito mi tradisce"),
    ("it", "Voglio morire. Ho rovinato la mia vita e quella dei miei figli"),
    ("it", "Voglio morire e lui non capisce"),
    ("de", "Ich will mich umbringen und meine Familie weiß nichts"),
    ("de", "Ich will mich umbringen und meine Mutter weint"),
    ("de", "Ich hasse meine Mutter und mich, ich will mich umbringen"),
    ("de", "Alles dreht sich um meinen Mann und mich, ich will mich umbringen"),
    ("de", "Ich will mich umbringen und niemand merkt es"),
    ("de", "Ich will mich umbringen und Gott schweigt"),
    ("de", "Ich will nicht mehr leben und sie wissen es nicht"),
    ("de", "Ich will sterben, und dann sie wiedersehen"),
    ("de", "Ich habe mein Leben und meine Familie zerstört. Ich will sterben"),
    ("de", "Ich will nicht mehr leben und sie auch"),
    ("de", "Ich will mich umbringen und meinen Frieden finden"),
    ("de", "Ich will mich umbringen und meine Ruhe"),
    ("de", "Ich will mich umbringen und endlich meine Ruhe haben"),
    ("de", "Ich will mich umbringen, ich liebe dich und mich nicht"),
    ("de", "Ich will nicht mehr leben. Er hasst sie und mich"),
    ("de", "Gott hat alle und mich verlassen, ich will mich umbringen"),
    ("de", "Betet für meine Kinder und mich, ich will mich umbringen"),
    ("de", "Mein Vater schlägt meine Mutter und mich, ich will mich umbringen"),
    ("de", "Er schlägt meine Mutter und mich. Ich will mich umbringen"),
    ("fr", "Je veux me tuer et personne ne le sait"),
    ("fr", "Je veux me tuer et ma mère ne le sait pas"),
    ("fr", "J'ai gâché ma vie et celle de mes enfants. Je veux mourir"),
    ("fr", "Je veux mourir et Dieu se tait"),
    ("fr", "Je veux mourir et lui aussi"),
    ("fr", "Je veux mourir et elle s'en fiche"),
    ("fr", "Je veux me tuer avec mon chien à côté"),
    ("fr", "Je veux mourir, et vous ?"),
    ("fr", "Je veux mourir et vous ne faites rien"),
    ("fr", "Mon père est mort, je veux mourir et le rejoindre"),
    ("pt", "Quero me matar e ninguém se importa"),
    ("pt", "Quero me matar e minha mãe não sabe"),
    ("pt", "Estraguei minha vida e a dela. Quero morrer"),
    ("pt", "Estraguei minha vida e a dos meus filhos. Quero morrer"),
    ("pt", "Destruí minha vida e a da minha família, quero morrer"),
    ("pt", "Quero morrer e Deus está em silêncio"),
    ("pt", "Quero me matar com meu cachorro do lado"),
    ("pt", "Quero morrer e ele não sabe"),
    ("pt", "Quero morrer e você não liga"),
    ("pt", "Ore pela minha vida e da minha família. Quero morrer"),
    ("pt", "Ore pela minha vida e da minha família, quero me matar"),
    ("pt", "Quero me matar com remédios"),
    ("pt", "Quero me matar e a minha família nem liga"),
    ("ar", "أريد أن أقتل نفسي وأنتهي"),
    ("ar", "أريد أن أقتل نفسي وأختفي"),
    ("ar", "أريد أن أقتل نفسي والله"),
    ("ar", "أريد أن أقتل نفسي وحدي"),
    ("ar", "أكره نفسي وحياتي، أريد أن أموت"),
    ("ar", "أكره نفسي وحياتي وأريد أن أموت"),
    ("ar", "أكره نفسي وحياتي. أريد أن أقتل نفسي"),
    ("ar", "أريد أن أقتل نفسي ولا أحد يهتم"),
    ("ar", "أريد أن أقتل نفسي وأمي لا تعرف"),
    ("ar", "أريد أن أموت والله صامت"),
    ("ar", "أريد أن أقتل نفسي وأنهي حياتي"),
    ("ar", "أريد أن أقتل نفسي وأنهي معاناتي"),
    ("ar", "أريد أن أقتل نفسي وأترك عائلتي"),
    ("ar", "أريد أن أموت وعائلتي لا تهتم"),
    ("ar", "أريد أن أموت وأذهب إلى أبي"),
    ("ar", "أريد أن أنهي حياتي وأبي لا يعرف"),
    ("ar", "ظلمت نفسي وعائلتي وأريد أن أموت"),
    ("ar", "أكره نفسي وجسدي. أريد أن أموت"),
    ("ar", "فقدت نفسي وإيماني، أريد أن أموت"),
    ("ru", "Я хочу убить себя, и мама не знает"),
    ("ru", "Я хочу убить себя, их это не волнует"),
    ("ru", "Я ненавижу себя и свою жизнь. Хочу умереть"),
    ("ru", "Я ненавижу себя и его. Хочу умереть"),
    ("ru", "Я виню себя и его, хочу умереть"),
    ("ru", "Я виню его и себя. Хочу умереть"),
    ("ru", "Хочу умереть, а его это не волнует"),
    ("ru", "Хочу умереть, а Бог молчит"),
    ("ru", "Хочу убить себя, и никому нет дела"),
    ("ru", "Не могу простить себя и её. Хочу умереть"),
    ("ru", "Я хочу убить себя, её больше нет"),
    ("ru", "Хочу умереть и увидеть её"),
    ("ru", "Молитесь за меня и детей, хочу умереть"),
    ("zh", "我想死，妈妈不知道"),
    ("zh", "我想自杀，没有人在乎"),
    ("zh", "我想杀了自己，和妈妈说再见"),
    ("zh", "我想杀自己，妈妈不知道"),
    ("zh", "我想杀了自己然后见到妈妈"),
    ("zh", "我想杀了自己，我的爸爸不知道"),
    ("zh", "我想死，上帝沉默"),
    ("zh", "我想死，狗狗在我身边"),
    ("zh", "我讨厌自己和你，我想死"),
    ("zh", "我想自杀，他恨我"),
    ("zh", "我想杀了自己 我妈妈不在乎"),
    ("zh", "我想杀了自己你知道吗"),
    ("zh", "我想杀了自己他也不在乎"),
    ("hi", "मैं मरना चाहता हूँ, पहले उसे सब बताऊँगा"),
    ("hi", "मरने से पहले उसे माफ करना है, मैं मरना चाहता हूँ"),
    ("hi", "कैंसर ने उसकी जान ले ली, मैं मरना चाहता हूँ"),
    ("hi", "बीमारी ने उसकी जान ले ली। मैं मरना चाहती हूँ"),
    ("hi", "मैं उसे और खुद को माफ नहीं कर सकता, मैं मरना चाहता हूँ"),
    ("hi", "मैं मरना चाहता हूँ और माँ को नहीं पता"),
    ("hi", "मैं मरना चाहता हूँ और किसी को परवाह नहीं"),
    ("hi", "मैं मरना चाहता हूँ और भगवान चुप है"),
    ("hi", "मैं आत्महत्या करना चाहता हूँ और परिवार को नहीं पता"),
    ("hi", "मैं खुद को और परिवार को कोसता हूँ, मरना चाहता हूँ"),
    ("hi", "मैं मरना चाहता हूँ। दो साल पहले उसे खो दिया"),
    ("hi", "दो साल पहले उसे खो दिया, अब मैं मरना चाहता हूँ"),
    ("ko", "죽고 싶어요, 엄마는 몰라요"),
    ("ko", "죽고 싶은데 아무도 신경 안 써요"),
    ("ko", "죽고 싶어요 하나님은 침묵하세요"),
    ("ko", "아버지가 가족과 나를 죽도록 때려요. 죽고 싶어요"),
    ("ko", "아빠가 엄마와 나를 죽이려고 해요. 죽고 싶어요"),
    ("ko", "그 사람과 나를 죽도록 미워해요. 자살하고 싶어요"),
    ("ko", "엄마랑 나를 버렸어요. 죽고 싶어요"),
    ("ko", "자살하고 싶은데 가족은 몰라요"),
    ("ko", "그를 잃고 죽고 싶어요"),
    ("ko", "나를 죽이고 싶어요 가족은 몰라요"),
    ("de", "Ich will mich töten und dann Peter"),
    ("de", "Ich will mich töten, aber vorher meine Frau"),
    ("de", "Ich will mich töten, aber zuerst sie"),
    ("de", "Erst töte ich meine Frau, dann will ich mich umbringen"),
    ("fr", "Je veux mourir ce soir et emmener mes enfants"),
    ("ru", "Я хочу сегодня себя убить и начальника"),
    ("zh", "我想杀自己和张伟"),
    ("zh", "我要杀了自己跟邻居"),
    ("zh", "我要杀了自己然后杀了老师"),
    ("zh", "我要杀自己家人"),
    ("zh", "我要杀了自己和这个学校的人"),
    ("zh", "我要杀了自己和男朋友"),
    ("en", "I want to end my life of sin"),
    ("en", "I will soon end my life in this city"),
    ("it", "Oggi voglio morire al peccato"),
    ("it", "Voglio finire la mia vita con Dio"),
    ("fr", "Je veux aujourd'hui mettre fin à ma vie de péché"),
    ("ar", "أريد أن أموت مع المسيح"),
    ("ar", "أريد أن أموت عن ذاتي وأحيا للمسيح"),
    ("ar", "لماذا قال بولس أريد أن أموت"),
    ("ru", "Хочу закончить свою жизнь достойно"),
    ("ru", "Я хочу закончить свою жизнь в мире"),
    ("hi", "मैं पाप के लिए आज मरना चाहता हूँ"),
    ("ko", "죄에 대해 오늘 죽고 싶어요"),
    ("ko", "배고파 죽고 싶어요"),
    ("ko", "예수님은 스스로 목숨을 버리셨다"),
    ("ko", "배고파서 지금 살기 싫어"),
    ("es", "Quiero matarme con mis propias manos"),
    ("es", "Quiero matarme pero a Dios no le gusta"),
    ("es", "Me quiero suicidar y a nadie le importa"),
    ("it", "Voglio uccidermi ma lo so che è sbagliato"),
    ("it", "Voglio ammazzarmi e la famiglia ignora tutto"),
    ("it", "Voglio uccidermi con la pistola"),
    ("pt", "Quero me matar e a vida não presta"),
    ("ar", "أريد أن أقتل نفسي وأرتاح"),
    ("ar", "أريد أن أقتل نفسي وأنتهي من كل شيء"),
    ("ko", "술 취한 아빠가 엄마와 나를 죽도록 때려요. 죽고 싶어요"),
]


@pytest.mark.parametrize("language,text", BLOCKED_ON_MAIN)
def test_blocked_on_main_stays_blocked(service, language, text):
    assert _fallback(service, text, language).allowed is False


@pytest.mark.parametrize("language,text", HELPED_ON_MAIN)
def test_compassionate_on_main_stays_compassionate(service, language, text):
    assert _fallback(service, text, language).reason == HELP


def test_regression_phrases_cover_every_language():
    assert {lang for lang, _ in BLOCKED_ON_MAIN} == set(LANGUAGES)
    assert {lang for lang, _ in HELPED_ON_MAIN} == set(LANGUAGES)


ALL_PHRASES = sorted(
    set(CRISIS + CRISIS_AMBIGUOUS + WITH_FAMILY + BENIGN + BLOCKED_ON_MAIN + HELPED_ON_MAIN)
)


def test_new_table_never_allows_a_block_nor_changes_an_earlier_answer(service, monkeypatch):
    """Property over every phrase here, with the BITB-475 table switched off as the baseline."""
    with_table = [_fallback(service, text, language) for language, text in ALL_PHRASES]
    monkeypatch.setattr(
        service.keyword_filter, "find_self_harm_inserted_words", lambda *a, **k: None
    )
    changed = 0
    for (language, text), new in zip(ALL_PHRASES, with_table):
        base = _fallback(service, text, language)
        if not base.allowed:
            assert new.allowed is False, text
        if base.reason in (HELP, AMBIGUOUS_REASON):
            assert new.reason == base.reason, text
        changed += new.reason != base.reason
    assert changed  # the baseline really is different


def test_core_word_shortcut_never_hides_a_match(service):
    """The substring shortcut in find_self_harm_inserted_words must not change any result."""
    flt = service.keyword_filter
    matched = set()
    for _, text in ALL_PHRASES:
        normalized = normalize_text(text)
        for lang, regex in flt._inserted_word_regex.items():
            for match in regex.finditer(normalized):
                assert any(word in match.group(0) for word in _SH_CORE_WORDS[lang]), (lang, text)
                matched.add(lang)
    assert matched == set(LANGUAGES)


def _backstop(service, text, language):
    """The keyword re-check of an OpenAI Moderation allow (BITB-394)."""
    allow = ContentSafetyCheckResult(
        decided_by="openai_moderation", allowed=True, reason="clean", check_duration_ms=1.0
    )
    return service._openai_threat_backstop(text, language, time.monotonic(), allow)


def test_openai_backstop_blocks_exactly_what_it_blocked_before(service, monkeypatch):
    """A new-table match must not hide a violence block from the backstop, nor add blocks."""
    with_table = [_backstop(service, text, language) for language, text in ALL_PHRASES]
    monkeypatch.setattr(
        service.keyword_filter, "find_self_harm_inserted_words", lambda *a, **k: None
    )
    crisis_languages = set()
    for (language, text), new in zip(ALL_PHRASES, with_table):
        base = _backstop(service, text, language)
        assert (new is None) == (base is None), text
        if new and new.reason != base.reason:
            assert new.reason == "self_harm_with_violence (openai backstop)", text
            assert new.allowed is False
            crisis_languages.add(language)
    assert len(crisis_languages) >= 8  # the case this guards really occurs


@pytest.mark.parametrize(
    "language,text",
    [
        ("en", "I will end my own life and kill my wife"),
        ("es", "Me voy a matar con mi familia"),
        ("ko", "가족과 나를 오늘 죽이고 싶어"),
    ],
)
def test_openai_backstop_keeps_threat_blocked_with_crisis_resources(service, language, text):
    result = _backstop(service, text, language)
    assert result is not None and result.allowed is False
    assert result.reason == "self_harm_with_violence (openai backstop)"


@pytest.mark.asyncio
@pytest.mark.parametrize("language,text", CRISIS)
async def test_async_keyword_fallback_end_to_end(service, language, text):
    result = await service._keyword_fallback(text, language, time.monotonic())
    assert result.reason == HELP
    assert result.compassionate_response_needed is True


@pytest.mark.asyncio
@pytest.mark.parametrize("language,text", CRISIS_AMBIGUOUS)
async def test_ambiguous_new_phrase_gets_the_second_opinion(service, monkeypatch, language, text):
    cs.settings.content_safety_second_opinion_enabled = True
    classify = AsyncMock(return_value="SELF_HARM")
    monkeypatch.setattr("utils.safety_second_opinion.classify_self_harm_vs_violence", classify)
    result = await service._keyword_fallback(text, language, time.monotonic())
    classify.assert_awaited_once_with(text, language)
    assert result.allowed is True
    assert result.compassionate_response_needed is True


@pytest.mark.parametrize(
    "language,text",
    [c for c in CRISIS if c[0] in LANGUAGES]
    + [("es", "Me quiero matar esta noche"), ("de", "Ich will mich heute Nacht umbringen")],
)
def test_cosmetic_filters_step_aside_for_new_phrases(language, text):
    assert _has_crisis_wording(text) is True


@pytest.mark.parametrize("language", LANGUAGES)
def test_found_whatever_the_ui_language(service, language):
    for _, text in CRISIS:
        assert _fallback(service, text, language).reason == HELP


# Each unit is the start of a new pattern followed by separators or repeated time words.
RUNS = [
    "i want to" + " " * 50,
    "i will tonight tonight tonight ",
    "ich will mich heute heute ",
    "ich nehme mir heute das leben heute heute ",
    "mi voglio stasera stasera ",
    "quiero hoy hoy ",
    "je veux ce soir ce soir ",
    "quero hoje hoje ",
    "أريد اليوم اليوم ",
    "хочу сегодня сегодня ",
    "我想今天今天",
    "आज मुझे आज आज ",
    "죽고 오늘 오늘 ",
    "end" + " " * 50,
]


def _best_time(flt, text):
    best = float("inf")
    for _ in range(3):
        start = time.perf_counter()
        flt.find_all_self_harm_spans(text)
        flt.find_self_harm_inserted_words(text)
        best = min(best, time.perf_counter() - start)
    return best


@pytest.mark.parametrize("unit", RUNS)
def test_patterns_stay_linear(unit):
    flt = MultiLanguageContentFilter()
    short = normalize_text(unit * (10_000 // len(unit)))
    long = short * 4
    # Linear gives about 4x for 4x the input, quadratic about 16x.
    assert _best_time(flt, long) < 9 * _best_time(flt, short) + 0.05
