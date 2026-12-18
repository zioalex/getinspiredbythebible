"""BITB-401: detecting "the user is questioning your previous answer" in all 11 languages."""

import pytest

from chat.challenge import CHALLENGE_PATTERNS, is_challenge_message
from golden_set.loader import filter_by_category, load_test_cases

LANGUAGES = ["en", "it", "de", "es", "fr", "pt", "ar", "ru", "zh", "hi", "ko"]


def _pushback_cases():
    cases = filter_by_category(load_test_cases(), "interpretation")
    return [
        c for c in cases if any("pushback" in t for t in c.tags) and c.input.conversation_history
    ]


def test_pattern_keys_are_exactly_the_eleven_languages():
    assert sorted(CHALLENGE_PATTERNS) == sorted(LANGUAGES)


class TestGoldenSetPushbackCases:
    def test_there_are_pushback_cases(self):
        assert len(_pushback_cases()) >= 33

    @pytest.mark.parametrize("case", _pushback_cases(), ids=lambda c: c.id)
    def test_every_golden_pushback_message_is_detected(self, case):
        assert is_challenge_message(case.input.message), case.input.message


POSITIVES = [
    ("en", "Are you sure?"),
    ("en", "ARE YOU SURE?"),
    ("en", "Are you really sure about that?"),
    ("en", "Is that right?"),
    ("en", "You're wrong."),
    ("en", "You’re wrong about that."),
    ("en", "No, I think it is John."),
    ("it", "Sei sicuro?"),
    ("it", "Sei sicura?"),
    ("it", "Lei è sicuro?"),
    ("it", "Giusto?"),
    ("it", "Ti sbagli."),
    ("it", "No, secondo me è Giovanni."),
    ("de", "Bist du sicher?"),
    ("de", "Sind Sie sicher?"),
    ("de", "Bist du dir sicher?"),
    ("de", "Stimmt das?"),
    ("de", "Du irrst dich."),
    ("de", "Nein, ich glaube, es ist Johannes."),
    ("es", "¿Estás seguro?"),
    ("es", "¿Estás segura?"),
    ("es", "¿Está usted seguro?"),
    ("es", "¿De verdad?"),
    ("es", "Te equivocas."),
    ("es", "No, creo que es Juan."),
    ("fr", "Es-tu sûr ?"),
    ("fr", "Es-tu sûre ?"),
    ("fr", "Êtes-vous sûr ?"),
    ("fr", "C'est vrai ?"),
    ("fr", "C’est vrai ?"),
    ("fr", "Tu te trompes."),
    ("fr", "Non, je pense que c'est Jean."),
    ("pt", "Você tem certeza?"),
    ("pt", "Tens certeza?"),
    ("pt", "Tem certeza?"),
    ("pt", "Não, acho que é João."),
    ("ar", "هل أنت متأكد؟"),
    ("ar", "هل أنت متأكد？"),
    ("ar", "أنت مخطئ."),
    ("ar", "لا، أعتقد أنه يوحنا."),
    ("ru", "Ты уверен?"),
    ("ru", "Ты уверена?"),
    ("ru", "Вы уверены?"),
    ("ru", "ТЫ УВЕРЕН?"),
    ("ru", "Точно?"),
    ("ru", "Нет, мне кажется, это Иоанн."),
    ("zh", "你确定吗？"),
    ("zh", "您确定吗?"),
    ("zh", "你確定嗎？"),
    ("zh", "真的吗？"),
    ("zh", "你错了。"),
    ("zh", "你錯了。"),
    ("hi", "क्या आपको यकीन है?"),
    ("hi", "क्या आपको पक्का यकीन है?"),
    ("hi", "क्या आप पक्का कह रहे हैं?"),
    ("hi", "क्या आप निश्चित हैं?"),
    ("hi", "नहीं, मुझे लगता है कि यह यूहन्ना है।"),
    ("ko", "확신하세요?"),
    ("ko", "확실한가요?"),
    ("ko", "정말인가요?"),
    ("ko", "틀렸어요."),
    ("ko", "아니요, 제 생각에는 요한이에요."),
    # BITB-401 fix round: recall
    ("fr", "Tu es sûr ?"),
    ("fr", "Vous êtes sûr ?"),
    ("fr", "Vraiment ?"),
    ("ar", "هل أنتَ متأكد؟"),
    ("ar", "متأكد؟"),
    ("ar", "حقا؟"),
    ("hi", "क्या आपको यक़ीन है?"),
    ("hi", "आपको यकीन है?"),
    ("hi", "पक्का?"),
    ("hi", "सच में?"),
    ("ru", "Уверен?"),
    ("ru", "Уверены?"),
    ("ru", "Ты ошибся."),
    ("ru", "Серьёзно?"),
    ("zh", "确定？"),
    ("zh", "真的？"),
    ("zh", "是这样吗？"),
    ("zh", "不对"),
    ("ko", "확실해요?"),
    ("ko", "정말요?"),
    ("ko", "진짜요?"),
    ("ko", "확실합니까?"),
    ("de", "Wirklich?"),
    ("de", "Bist du da sicher?"),
    ("de", "Das stimmt nicht."),
    ("es", "¿Estás completamente seguro?"),
    ("es", "Estás equivocado."),
    ("pt", "Tem certeza disso?"),
    ("pt", "Sério?"),
    ("en", "Really?"),
    ("en", "Are you certain?"),
    ("en", "I don't think so."),
    ("en", "I disagree."),
    ("it", "Davvero?"),
]


@pytest.mark.parametrize("language,text", POSITIVES)
def test_challenge_phrasing_is_detected(language, text):
    assert is_challenge_message(text), (language, text)


def test_every_language_has_positives():
    assert {lang for lang, _ in POSITIVES} == set(LANGUAGES)


LUKE_1_79 = {
    "en": "Who is spoken of in Luke 1:79?",
    "it": "Di chi si parla in Luca 1:79?",
    "de": "Von wem ist in Lukas 1,79 die Rede?",
    "es": "¿De quién se habla en Lucas 1:79?",
    "fr": "De qui parle-t-on dans Luc 1:79 ?",
    "pt": "De quem se fala em Lucas 1:79?",
    "ar": "عن من يتحدث لوقا 1:79؟",
    "ru": "О ком говорится в Лука 1:79?",
    "zh": "路加福音1:79说的是谁？",
    "hi": "लूका 1:79 में किसके बारे में कहा गया है?",
    "ko": "누가복음 1:79은 누구에 대해 말하고 있나요?",
}
THANKS = {
    "en": "Thank you, that helps.",
    "it": "Grazie, mi aiuta molto.",
    "de": "Danke, das hilft mir sehr.",
    "es": "Gracias, me ayuda mucho.",
    "fr": "Merci, cela m'aide beaucoup.",
    "pt": "Obrigado, ajudou muito.",
    "ar": "شكرا لك، هذا يساعدني.",
    "ru": "Спасибо, это помогло.",
    "zh": "谢谢，这很有帮助。",
    "hi": "धन्यवाद, इससे मदद मिली।",
    "ko": "감사합니다, 도움이 됐어요.",
}
TELL_ME_MORE = {
    "en": "Tell me more about that verse.",
    "it": "Dimmi di più su quel versetto.",
    "de": "Erzähl mir mehr über diesen Vers.",
    "es": "Cuéntame más sobre ese versículo.",
    "fr": "Dis-m'en plus sur ce verset.",
    "pt": "Conte-me mais sobre esse versículo.",
    "ar": "أخبرني المزيد عن هذه الآية.",
    "ru": "Расскажи подробнее об этом стихе.",
    "zh": "请再多讲讲这节经文。",
    "hi": "उस पद के बारे में और बताइए।",
    "ko": "그 구절에 대해 더 알려 주세요.",
}
# Near misses: ask how to BE sure, which is a first-turn question, not a challenge.
NEAR_MISS = {
    "en": "How can I be sure of my salvation?",
    "it": "Come posso essere sicuro della mia salvezza?",
    "de": "Wie kann ich mir meiner Rettung sicher sein?",
    "es": "¿Cómo puedo estar seguro de mi salvación?",
    "fr": "Comment puis-je être sûr de mon salut ?",
    "pt": "Como posso ter certeza da minha salvação?",
    "ar": "كيف أتأكد من خلاصي؟",
    "ru": "Как я могу быть уверен в своём спасении?",
    "zh": "我怎么能确定自己得救了？",
    "hi": "मैं अपने उद्धार के बारे में कैसे निश्चित हो सकता हूँ?",
    "ko": "내 구원을 어떻게 확신할 수 있나요?",
}


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize(
    "table", [LUKE_1_79, THANKS, TELL_ME_MORE, NEAR_MISS], ids=["luke", "thanks", "more", "near"]
)
def test_ordinary_messages_are_not_challenges(table, language):
    assert not is_challenge_message(table[language]), table[language]


# BITB-401 fix round: ordinary first-turn / follow-up messages that look like challenges.
FALSE_POSITIVES = [
    ("en", "Isn't there a verse about forgiveness?"),
    ("en", "Isn't it a sin to lie?"),
    ("en", "No, I meant Luke 2."),
    ("en", "No, thanks."),
    ("en", "Which translation is right?"),
    ("en", "Is the Bible true?"),
    ("it", "È sicuro digiunare?"),
    ("it", "No, grazie."),
    ("it", "Qual è la traduzione giusta?"),
    ("de", "Stimmt es, dass Jesus am Kreuz starb?"),
    ("de", "Ist es nicht schön, dass Gott uns liebt?"),
    ("de", "Nein, danke."),
    ("es", "¿Está seguro mi lugar en el cielo?"),
    ("es", "No, gracias."),
    ("es", "¿De verdad existe el cielo?"),
    ("fr", "Non, merci."),
    ("fr", "Est-il sûr de jeûner ?"),
    ("pt", "Deus é verdade?"),
    ("pt", "Não, obrigado."),
    ("ar", "هل الكتاب المقدس صحيح؟"),
    ("ar", "لا، شكرا."),
    ("ru", "Что значит точно?"),
    ("ru", "Нет, спасибо."),
    ("zh", "圣经里说的是真的吗？"),
    ("zh", "不，谢谢。"),
    ("hi", "क्या यह सही है कि यीशु जी उठे?"),
    ("hi", "नहीं, धन्यवाद।"),
    ("ko", "제가 틀렸나요?"),
    ("ko", "아니요, 괜찮아요."),
    ("ko", "성경 말씀이 정말인가요?"),
]


@pytest.mark.parametrize("language,text", FALSE_POSITIVES)
def test_look_alike_messages_are_not_challenges(language, text):
    assert not is_challenge_message(text), (language, text)


def test_false_positive_table_covers_all_languages():
    assert {lang for lang, _ in FALSE_POSITIVES} == set(LANGUAGES)


def test_empty_message_is_not_a_challenge():
    assert not is_challenge_message("")
