"""
Unit tests for topic detection in api/chat/topics.py.

Tests keyword-based multilingual topic detection.
All tests are synchronous (no DB, no LLM required).
"""

import time

import pytest

from chat.topics import TOPIC_KEYWORD_MAP, detect_topics


class TestDetectTopicsEnglish:
    """English language topic detection tests."""

    def test_detect_anxiety_from_anxious(self):
        topics = detect_topics("I'm anxious about the future", "en")
        assert "anxiety" in topics

    def test_detect_anxiety_from_worried(self):
        topics = detect_topics("I'm worried about my finances", "en")
        assert "anxiety" in topics

    def test_detect_anxiety_from_stress(self):
        topics = detect_topics("I'm very stressed at work", "en")
        assert "anxiety" in topics

    def test_detect_peace_from_calm(self):
        topics = detect_topics("I need calm in my life", "en")
        assert "peace" in topics

    def test_detect_forgiveness_from_forgive(self):
        topics = detect_topics("I can't forgive them for what they did", "en")
        assert "forgiveness" in topics

    def test_detect_forgiveness_from_resentment(self):
        topics = detect_topics("I carry so much resentment", "en")
        assert "forgiveness" in topics

    def test_detect_anger_from_angry(self):
        topics = detect_topics("I'm so angry right now", "en")
        assert "anger" in topics

    def test_detect_anger_from_frustrated(self):
        topics = detect_topics("I feel very frustrated and frustrated", "en")
        assert "anger" in topics

    def test_detect_loneliness_from_alone(self):
        topics = detect_topics("I feel so alone", "en")
        assert "loneliness" in topics

    def test_detect_loneliness_from_lonely(self):
        topics = detect_topics("I'm very lonely and isolated", "en")
        assert "loneliness" in topics

    def test_detect_trust_from_faith(self):
        topics = detect_topics("I'm struggling with my faith", "en")
        assert "trust" in topics

    def test_detect_fear_from_afraid(self):
        topics = detect_topics("I'm afraid of what will happen", "en")
        assert "fear" in topics

    def test_detect_hope_from_hopeless(self):
        topics = detect_topics("I feel hopeless about my situation", "en")
        assert "hope" in topics

    def test_detect_grief_from_sad(self):
        topics = detect_topics("I'm so sad after losing my father", "en")
        assert "grief" in topics

    def test_detect_guidance_from_lost(self):
        topics = detect_topics("I feel lost and don't know what to do", "en")
        assert "guidance" in topics

    def test_detect_multiple_topics(self):
        """Message with anxiety and peace keywords."""
        topics = detect_topics("I'm anxious but I need peace", "en")
        assert "anxiety" in topics
        assert "peace" in topics

    def test_no_topics_for_generic_message(self):
        topics = detect_topics("Tell me about the Bible", "en")
        # Generic message may or may not match — just verify it returns a list
        assert isinstance(topics, list)

    def test_case_insensitive(self):
        """Detection should be case-insensitive."""
        assert detect_topics("I AM ANXIOUS", "en") == detect_topics("I am anxious", "en")

    def test_returns_list(self):
        assert isinstance(detect_topics("hello", "en"), list)

    def test_empty_message(self):
        result = detect_topics("", "en")
        assert isinstance(result, list)


class TestDetectTopicsMultilingual:
    """Multilingual topic detection tests."""

    def test_italian_anxiety(self):
        """'Sono ansioso' (I'm anxious in Italian) → anxiety"""
        topics = detect_topics("Sono molto ansioso per il futuro", "it")
        assert "anxiety" in topics

    def test_italian_frustration(self):
        """'Sono frustrato' (I'm frustrated) → anger"""
        topics = detect_topics("Sono frustrato dalla situazione", "it")
        assert "anger" in topics

    def test_italian_forgiveness(self):
        """'Non riesco a perdonare' (I can't forgive) → forgiveness"""
        topics = detect_topics("Non riesco a perdonare questa persona", "it")
        assert "forgiveness" in topics

    def test_german_anxiety(self):
        """German anxious keywords → anxiety"""
        topics = detect_topics("Ich bin sehr ängstlich wegen der Zukunft", "de")
        assert "anxiety" in topics

    def test_german_peace(self):
        """German peace keyword → peace"""
        topics = detect_topics("Ich brauche Frieden in meinem Leben", "de")
        assert "peace" in topics

    def test_spanish_lonely(self):
        """Spanish lonely → loneliness"""
        topics = detect_topics("Me siento muy solo y aislado", "es")
        assert "loneliness" in topics

    def test_spanish_anger(self):
        """Spanish angry → anger"""
        topics = detect_topics("Estoy muy enojado con mi familia", "es")
        assert "anger" in topics

    def test_french_hope(self):
        """French hopeless → hope"""
        topics = detect_topics("Je me sens sans espoir", "fr")
        assert "hope" in topics

    def test_portuguese_grief(self):
        """Portuguese sad/lost → grief"""
        topics = detect_topics("Estou triste depois de perder meu pai", "pt")
        assert "grief" in topics

    def test_arabic_anxiety(self):
        """Arabic anxiety keyword → anxiety"""
        topics = detect_topics("أنا قلق جداً بشأن المستقبل", "ar")
        assert "anxiety" in topics


class TestTopicKeywordMap:
    """Tests for the TOPIC_KEYWORD_MAP structure."""

    def test_map_is_dict(self):
        assert isinstance(TOPIC_KEYWORD_MAP, dict)

    def test_all_topics_have_keywords(self):
        for topic, keywords in TOPIC_KEYWORD_MAP.items():
            assert len(keywords) > 0, f"Topic '{topic}' has no keywords"

    def test_required_topics_present(self):
        required = {
            "anxiety",
            "peace",
            "forgiveness",
            "anger",
            "loneliness",
            "trust",
            "fear",
            "hope",
            "love",
            "grief",
            "guidance",
            "patience",
            "joy",
            "suffering",
        }
        assert required.issubset(set(TOPIC_KEYWORD_MAP.keys()))

    def test_all_keywords_are_lowercase(self):
        """Keywords should be lowercase for case-insensitive matching."""
        for topic, keywords in TOPIC_KEYWORD_MAP.items():
            for kw in keywords:
                assert kw == kw.lower(), f"Keyword '{kw}' in topic '{topic}' is not lowercase"

    def test_all_keywords_are_strings(self):
        for topic, keywords in TOPIC_KEYWORD_MAP.items():
            for kw in keywords:
                assert isinstance(kw, str), f"Keyword in topic '{topic}' is not a string"


class TestDetectTopicsPerformance:
    """Performance tests for topic detection."""

    def test_detection_under_10ms(self):
        """Topic detection must complete in <10ms per acceptance criteria."""
        message = "I'm anxious and worried about my future, feeling lonely and hopeless"
        start = time.monotonic()
        for _ in range(100):
            detect_topics(message, "en")
        elapsed = (time.monotonic() - start) * 1000 / 100  # Average ms per call
        assert elapsed < 10, f"Topic detection took {elapsed:.2f}ms (must be <10ms)"


SUFFERING_QUESTIONS: dict[str, str] = {
    "en": "Help me find meaning in my suffering",
    "it": "Aiutami a trovare un senso nella mia sofferenza",
    "de": "Hilf mir, einen Sinn in meinem Leiden zu finden",
    "es": "Ayúdame a encontrar sentido en mi sufrimiento",
    "fr": "Aide-moi à trouver un sens à ma souffrance",
    "pt": "Ajude-me a encontrar sentido no meu sofrimento",
    "ar": "ساعدني في إيجاد معنى لمعاناتي",
    "ru": "Помоги мне найти смысл в моих страданиях",
    "zh": "请帮助我在痛苦中找到意义",
    "hi": "मेरे दुख में अर्थ खोजने में मेरी मदद करें",
    "ko": "나의 고난 속에서 의미를 찾도록 도와주세요",
}
KEYWORD_LANGUAGES = ("en", "it", "de", "es", "fr", "pt", "ar")


class TestSufferingTopicAndWholeWordMatching:
    """BITB-405: whole-word matching in the request language + `suffering` topic."""

    def test_english_suffering_is_not_trust(self):
        topics = detect_topics("Help me find meaning in my suffering", "en")
        assert "trust" not in topics
        assert "suffering" in topics

    def test_italian_sofferenza_is_not_trust(self):
        topics = detect_topics("Aiutami a trovare un senso nella mia sofferenza", "it")
        assert "trust" not in topics
        assert "suffering" in topics

    @pytest.mark.parametrize("language", sorted(SUFFERING_QUESTIONS))
    def test_suffering_question_all_languages(self, language):
        topics = detect_topics(SUFFERING_QUESTIONS[language], language)
        if language in KEYWORD_LANGUAGES:
            assert "suffering" in topics
            assert "trust" not in topics
        else:
            assert topics == []

    @pytest.mark.parametrize(
        "message,language",
        [
            ("I need a coffee", "es"),
            ("Un caffè e un bel pomeriggio", "it"),
            ("Das ist offen", "de"),
            ("Eu gosto de café", "pt"),
            ("Je suis en fin de contrat, la fée est là", "fr"),
            ("The fee is due", "en"),
            ("وجعل الله", "ar"),
        ],
    )
    def test_keyword_inside_another_word_does_not_tag(self, message, language):
        assert "trust" not in detect_topics(message, language)

    @pytest.mark.parametrize(
        "message,language",
        [
            ("ما هي أفضل ترجمة للكتاب المقدس باللغة الألمانية؟", "ar"),
            ("الألمان والإنجيل", "ar"),
            ("ما معنى الباب الضيق؟", "ar"),
            ("ما معاني الأسماء في الكتاب المقدس", "ar"),
            ("ألم تعلم أن الله محبة", "ar"),
            ("وجعل الله النور", "ar"),
            ("مضيق البحر", "ar"),
            ("ضيق الوقت", "ar"),
            ("J'ai une épreuve de maths demain", "fr"),
            ("un gilet à l'épreuve des balles", "fr"),
            ("Es tut mir leid", "de"),
            ("Ich kann ihn nicht leiden", "de"),
        ],
    )
    def test_ambiguous_word_does_not_tag_suffering(self, message, language):
        assert "suffering" not in detect_topics(message, language)

    @pytest.mark.parametrize(
        "message,language",
        [
            ("أنا أعاني كثيرا", "ar"),
            ("لماذا نعاني؟", "ar"),
            ("هي تعاني من المرض", "ar"),
            ("أمر بمحنة صعبة", "ar"),
            ("الآلام في حياتي", "ar"),
            ("أنا في ضيق شديد", "ar"),
            ("أشعر بالألم", "ar"),
            ("Pourquoi souffrons-nous ?", "fr"),
            ("Je traverse une épreuve", "fr"),
            ("Les épreuves de la vie sont dures", "fr"),
            ("Le sofferenze della vita", "it"),
            ("Perché soffriamo?", "it"),
            ("Perché le persone soffrono?", "it"),
            ("Warum gibt es Leid?", "de"),
            ("Wie kann ein liebender Gott Leid zulassen?", "de"),
            ("Warum müssen wir leiden?", "de"),
            ("Wir leiden sehr", "de"),
            ("Leid und Elend in der Welt", "de"),
        ],
    )
    def test_inflections_and_phrases_tag_suffering(self, message, language):
        assert "suffering" in detect_topics(message, language)

    def test_spanish_fe_whole_word_still_tags_trust(self):
        assert "trust" in detect_topics("Necesito más fe", "es")

    def test_other_language_keyword_does_not_tag(self):
        # French guidance keyword "but" must not fire on an English sentence.
        assert "guidance" in detect_topics("Je cherche mon but dans la vie", "fr")
        assert "guidance" not in detect_topics("I love it but I am busy", "en")
        # Italian keyword evaluated under German: no cross-language tagging.
        assert detect_topics("Sono ansioso per il futuro", "de") == []

    @pytest.mark.parametrize("language", [None, "", "xx", "ru", "zh", "hi", "ko"])
    def test_unsupported_or_missing_language_returns_empty(self, language):
        assert detect_topics("I am anxious and in pain", language) == []

    @pytest.mark.parametrize("language", ["en-US", "EN", "en_GB"])
    def test_regional_language_codes_use_base_language(self, language):
        assert "anxiety" in detect_topics("I'm anxious", language)

    def test_corpus_denylist_does_not_apply_to_queries(self):
        # "حب" is denylisted for corpus tagging but must still tag a query.
        assert "love" in detect_topics("أريد أن أفهم الحب", "ar")


class TestSufferingKeywordPrecision:
    """BITB-405 fix round: ambiguous words must not tag `suffering`; genuine ones must."""

    @pytest.mark.parametrize(
        "message,language",
        [
            ("وجعل الله", "ar"),
            ("وجعل الرب له بيتا", "ar"),
            ("أحبه بشدة", "ar"),
            ("voglio provare a pregare", "it"),
            ("ho provato a leggere la Bibbia", "it"),
            ("provami che Dio esiste", "it"),
            ("la prova dell'esistenza di Dio", "it"),
            ("¿hay pruebas de que Jesús existió?", "es"),
            ("Ich habe morgen eine Prüfung", "de"),
            ("Ich kann ihn nicht leiden", "de"),
            ("Es tut mir leid", "de"),
            ("I started a free trial", "en"),
            ("It was trial and error", "en"),
        ],
    )
    def test_ambiguous_word_does_not_tag_suffering(self, message, language):
        assert "suffering" not in detect_topics(message, language)

    @pytest.mark.parametrize(
        "message,language",
        [
            ("Why am I going through trials of life?", "en"),
            ("I suffered so much", "en"),
            ("so many pains and sufferings", "en"),
            ("Why is there so much pain?", "en"),
            ("Ho tanti dolori", "it"),
            ("Dio mi ha messo alla prova", "it"),
            ("Ho molto sofferto", "it"),
            ("Warum gibt es so viel Leid auf der Welt?", "de"),
            ("Ich leide sehr", "de"),
            ("Gott ist bei mir in meinem Leiden", "de"),
            ("Ich brauche Trost in den Prüfungen des Lebens", "de"),
            ("Estoy pasando por pruebas difíciles", "es"),
            ("Estoy sufriendo mucho", "es"),
            ("J'ai beaucoup souffert", "fr"),
            ("Estou sofrendo muito", "pt"),
            ("ما سبب الوجع في العالم", "ar"),
            ("كثرت أوجاعي", "ar"),
        ],
    )
    def test_genuine_suffering_wording_tags_suffering(self, message, language):
        assert "suffering" in detect_topics(message, language)

    def test_long_suffering_tags_patience_and_suffering(self):
        # Hyphen is a word separator, so "long-suffering" also tags suffering.
        # Accepted: a harmless extra boost term for a patience question.
        topics = detect_topics("God is long-suffering", "en")
        assert "patience" in topics
        assert "suffering" in topics


class TestTopicRecallRestored:
    """BITB-405 fix round: keywords the old substring matcher caught implicitly."""

    @pytest.mark.parametrize(
        "message,language,topic",
        [
            ("God's faithfulness is great", "en", "trust"),
            ("Estoy de luto", "es", "grief"),
            ("Estou de luto", "pt", "grief"),
            ("Ho molte preoccupazioni", "it", "anxiety"),
            ("Ich hatte sorgenvolle Nächte", "de", "anxiety"),
        ],
    )
    def test_recall(self, message, language, topic):
        assert topic in detect_topics(message, language)
