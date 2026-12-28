#!/usr/bin/env python3
"""Tests for scripts/generate_ios_strings.py (BITB-429 slice P1)."""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

_SCRIPTS_DIR = Path(__file__).resolve().parent
ROOT = _SCRIPTS_DIR.parent
_spec = importlib.util.spec_from_file_location(
    "generate_ios_strings", _SCRIPTS_DIR / "generate_ios_strings.py"
)
assert _spec is not None and _spec.loader is not None
gen = importlib.util.module_from_spec(_spec)
sys.modules["generate_ios_strings"] = gen
_spec.loader.exec_module(gen)

LANGUAGES = ["en", "it", "de", "es", "fr", "pt", "ar", "ru", "zh", "hi", "ko"]
NON_ENGLISH = LANGUAGES[1:]
# chat placeholder, send, stop, new chat, settings, session limit (BITB-429 acceptance criteria).
CORE_KEYS = [
    "chat.placeholder",
    "chat.send",
    "chat.stop",
    "chat.newChat",
    "chat.settings",
    "chat.sessionLimit",
]


@pytest.fixture(scope="module")
def catalog() -> dict:
    path = ROOT / gen.CATALOG
    return json.loads(path.read_text(encoding="utf-8"))["strings"]


@pytest.fixture(scope="module")
def code_keys() -> dict[str, str]:
    return gen.parse_swift_strings(ROOT / gen.STRINGS_SWIFT)


def value(catalog: dict, key: str, lang: str) -> str:
    return catalog[key]["localizations"][lang]["stringUnit"]["value"]


@pytest.fixture
def sandbox(tmp_path: Path) -> Path:
    """A minimal copy of the repository inputs the generator reads."""
    for rel in (gen.STRINGS_SWIFT, gen.CATALOG, gen.TRANSLATIONS):
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, target)
    for lang in LANGUAGES:
        folder = "values" if lang == "en" else f"values-{lang}"
        target = tmp_path / gen.ANDROID_RES / folder / "strings.xml"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / gen.ANDROID_RES / folder / "strings.xml", target)
    return tmp_path


# ------------------------------------------------------------ committed catalog


def test_catalog_has_exactly_the_keys_used_in_strings_swift(catalog, code_keys):
    assert len(code_keys) >= 69
    assert set(catalog) == set(code_keys)


@pytest.mark.parametrize("lang", LANGUAGES)
def test_every_key_is_present_and_non_empty_in_every_language(catalog, code_keys, lang):
    for key in code_keys:
        assert value(catalog, key, lang).strip(), f"{key} [{lang}]"


@pytest.mark.parametrize("lang", LANGUAGES)
def test_core_strings_are_non_empty_and_translated(catalog, lang):
    for key in CORE_KEYS:
        text = value(catalog, key, lang)
        assert text.strip(), f"{key} [{lang}]"
        if lang != "en":
            assert text != value(catalog, key, "en"), f"{key} [{lang}] equals English"


@pytest.mark.parametrize("lang", LANGUAGES)
def test_session_limit_keeps_exactly_one_number_placeholder(catalog, lang):
    assert value(catalog, "chat.sessionLimit", lang).count("%lld") == 1
    assert gen.placeholders(value(catalog, "chat.sessionLimit", lang)) == ["%lld"]


@pytest.mark.parametrize("lang", LANGUAGES)
def test_placeholders_match_english_for_every_key(catalog, code_keys, lang):
    for key in code_keys:
        assert gen.placeholders(value(catalog, key, lang)) == gen.placeholders(
            value(catalog, key, "en")
        ), f"{key} [{lang}]"


def test_committed_catalog_is_up_to_date():
    assert gen.main(["--check"]) == 0


def test_generation_is_idempotent(sandbox):
    first = (sandbox / gen.CATALOG).read_text(encoding="utf-8")
    assert gen.main(["--root", str(sandbox)]) == 0
    second = (sandbox / gen.CATALOG).read_text(encoding="utf-8")
    assert gen.main(["--root", str(sandbox)]) == 0
    assert first == second == (sandbox / gen.CATALOG).read_text(encoding="utf-8")
    assert second == (ROOT / gen.CATALOG).read_text(encoding="utf-8")


# ------------------------------------------------------------ sources


@pytest.mark.parametrize("lang", NON_ENGLISH)
def test_android_sourced_keys_come_from_android(catalog, lang):
    _translations, sources, problems = gen.build(ROOT)
    assert problems == []
    android_en = gen.load_android(ROOT, "en")
    android = gen.load_android(ROOT, lang)
    # chat.send is "Send" in Android too: the iOS string must be Android's text, not authored.
    assert sources["chat.send"][lang] == "android"
    assert value(catalog, "chat.send", lang) == android["chat_send_button"]
    assert android_en["chat_send_button"] == "Send"
    assert sources["chat.sessionLimit"][lang] == "android"
    assert value(catalog, "chat.sessionLimit", lang) == android["error_session_limit"]
    # The one iOS-only string (VoiceOver label) is authored.
    assert sources["chat.a11y.you"][lang] == "authored"


# iOS key -> Android string name: one wording for both apps (BITB-429 P1 addendum).
MAPPED_TO_ANDROID = {
    "chat.placeholder": "chat_input_hint",
    "chat.welcome.title": "welcome_title",
    "chat.welcome.body": "welcome_subtitle",
    "chat.break.newSession": "action_start_new_session",
    "chat.break.continue": "action_continue_conversation",
    "chat.responseStopped": "chat_interrupted_note",
    "common.delete": "action_delete_conversation",
    "conversations.empty": "conversations_empty_headline",
    "error.offline": "error_network",
    "error.server": "error_server",
    "error.verification": "error_verification",
    "offline.banner": "offline_notice",
    "settings.theme": "settings_theme_title",
    "settings.theme.system": "settings_theme_system",
    "settings.translation": "translation_picker_title",
    "settings.translation.default": "translation_auto",
    "settings.language.device": "settings_theme_system",
    "verse.retry": "action_retry",
    "error.generic": "error_generic",
    "settings.translation.loadFailed": "error_generic",
    "verse.failed": "error_generic",
    # BITB-429 P2: feedback controls and the crisis card.
    "feedback.helpful": "action_feedback_helpful",
    "feedback.notHelpful": "action_feedback_not_helpful",
    "feedback.thanks": "feedback_thanks",
    "feedback.undo": "feedback_undo",
    "feedback.commentHint": "feedback_comment_hint",
    "feedback.send": "feedback_send",
    "feedback.sending": "feedback_sending",
    "feedback.maintainerNotice": "feedback_maintainer_notice",
    "feedback.reasonPrompt": "feedback_reason_prompt",
    "feedback.reason.inaccurate": "feedback_reason_inaccurate",
    "feedback.reason.unhelpful": "feedback_reason_unhelpful",
    "feedback.reason.wrongVerse": "feedback_reason_wrong_verse",
    "feedback.reason.tone": "feedback_reason_tone",
    "feedback.reason.other": "feedback_reason_other",
    "feedback.failed": "error_generic",
    "feedback.retry": "action_retry",
    "crisis.heading": "crisis_heading",
    "crisis.emergencyLabel": "crisis_emergency_label",
    "crisis.emergencyAria": "crisis_emergency_aria",
    "crisis.call": "crisis_call",
    "crisis.text": "crisis_text",
    "crisis.international": "crisis_international",
    "crisis.notInCountry": "crisis_not_in_country",
    "crisis.chooseCountry": "crisis_choose_country",
    "crisis.callLineAria": "crisis_call_line_aria",
    "crisis.textLineAria": "crisis_text_line_aria",
    "crisis.regionSaved": "crisis_region_saved",
    "crisis.localEmergencyHint": "crisis_local_emergency_hint",
    "crisis.cancel": "action_cancel",
    # BITB-429 P3: chapter reader and verses panel.
    "verse.readChapter": "read_full_chapter",
    "verses.open": "action_open_verses_panel",
    "verses.title": "verses_panel_title",
    "verses.filter.cited": "verses_filter_referenced",
    "verses.filter.allRelated": "verses_filter_all_related",
    "verses.empty": "verses_panel_empty",
    # BITB-438: follow-up chips and the language-switch banner.
    "chat.followUps.label": "chat_follow_ups_label",
    "chat.languageSwitch.text": "language_switch_banner_text",
    "chat.languageSwitch.switch": "language_switch_banner_switch",
    "chat.languageSwitch.dismiss": "language_switch_banner_dismiss",
}
# BITB-437: the 100 welcome-screen starter prompts are Android prompt_suggestion_1..100.
MAPPED_TO_ANDROID.update(
    {
        "about.intro.title": "about_intro_title",
        "about.intro.body": "about_intro_body",
        "about.intro.readMore": "about_intro_primary_cta",
        "about.intro.continue": "about_intro_secondary_cta",
        "whatsNew.title": "whats_new_title",
        "whatsNew.dismiss": "whats_new_dismiss",
        "whatsNew.seeAll": "whats_new_see_all",
        "tour.next": "tour_next",
        "tour.skip": "tour_skip",
        "tour.stepIndicator": "tour_step_indicator",
        "tour.step1.title": "tour_step_1_title",
        "tour.step1.body": "tour_step_1_drawer",
        "tour.step2.title": "tour_step_2_title",
        "tour.step2.body": "tour_step_2_translation",
        "tour.step3.title": "tour_step_3_title",
        "tour.step3.body": "tour_step_3_language",
        "tour.step4.title": "tour_step_4_title",
        "tour.step4.body": "tour_step_4_input",
        "settings.showTour": "settings_show_app_tour",
    }
)
# BITB-455: the per-message Listen / Copy / Share rail.
MAPPED_TO_ANDROID.update(
    {
        "message.listen": "action_listen",
        "message.pauseListening": "action_pause_listening",
        "message.resumeListening": "action_resume_listening",
        "message.state.listening": "state_listening",
        "message.state.paused": "state_paused_listening",
        "message.state.idle": "state_not_listening",
        "message.copy": "action_copy_message",
        "message.share": "action_share_message",
        "message.copied": "action_copied",
        "message.sharePrefix": "share_prefix",
    }
)
# BITB-439 (P4c): church finder, contact form, Support / Contact settings sections and the
# diagnostic note are Android wording.
MAPPED_TO_ANDROID.update(
    {
        "church.banner.text": "church_finder_banner_text",
        "church.find": "church_finder_find_church",
        "church.dismiss": "church_finder_dismiss",
        "church.close": "action_close_church_finder",
        "church.search.placeholder": "church_finder_search_placeholder",
        "church.search.button": "church_finder_search_button",
        "church.search.hint": "church_finder_location_hint",
        "church.search.required": "church_finder_location_required",
        "church.search.enter": "church_finder_enter_location",
        "church.none": "church_finder_no_churches_found",
        "church.noneHint": "church_finder_no_churches_hint",
        "church.website": "church_finder_website",
        "church.email": "church_finder_email",
        "church.entry": "drawer_search_community",
        "settings.support": "settings_support_title",
        "contact.section": "contact_section_title",
        "contact.open": "contact_open_button",
        "contact.subtitle": "contact_subtitle",
        "contact.subject.label": "contact_subject_label",
        "contact.subject.spiritual": "contact_subject_spiritual",
        "contact.subject.feedback": "contact_subject_feedback",
        "contact.subject.bug": "contact_subject_bug",
        "contact.subject.feature": "contact_subject_feature",
        "contact.subject.other": "contact_subject_other",
        "contact.email.label": "contact_email_label",
        "contact.email.placeholder": "contact_email_placeholder",
        "contact.email.required": "contact_email_required",
        "contact.email.invalid": "contact_email_invalid",
        "contact.message.label": "contact_message_label",
        "contact.message.placeholder": "contact_message_placeholder",
        "contact.message.required": "contact_message_required",
        "contact.bug.steps.label": "contact_bug_steps_label",
        "contact.bug.steps.placeholder": "contact_bug_steps_placeholder",
        "contact.bug.expected.label": "contact_bug_expected_label",
        "contact.bug.expected.placeholder": "contact_bug_expected_placeholder",
        "contact.privacyNote": "contact_privacy_note",
        "contact.send": "contact_send_button",
        "contact.success.title": "contact_success_title",
        "contact.success.description": "contact_success_description",
        "error.contact.emailInvalid": "error_contact_email_invalid",
        "diagnostic.note": "diagnostic_attachment_note",
        "diagnostic.open": "action_send_diagnostic_report",
        "diagnostic.doing.label": "diagnostic_doing_label",
        "diagnostic.doing.placeholder": "diagnostic_doing_placeholder",
        "diagnostic.expected.label": "diagnostic_expected_label",
        "diagnostic.expected.placeholder": "diagnostic_expected_placeholder",
        "diagnostic.send": "diagnostic_send_email_button",
        "diagnostic.success.title": "diagnostic_success_title",
        "diagnostic.success.description": "diagnostic_success_description",
        "diagnostic.title": "diagnostic_title",
        "diagnostic.subtitle": "diagnostic_subtitle",
        "diagnostic.share": "diagnostic_save_locally_link",
    }
)
MAPPED_TO_ANDROID.update({f"chat.prompt.{n}": f"prompt_suggestion_{n}" for n in range(1, 101)})


@pytest.mark.parametrize("lang", LANGUAGES)
def test_mapped_ios_keys_use_the_android_text_in_every_language(catalog, lang):
    _translations, sources, problems = gen.build(ROOT)
    assert problems == []
    android = gen.load_android(ROOT, lang)
    for key, name in MAPPED_TO_ANDROID.items():
        assert value(catalog, key, lang) == android[name], f"{key} [{lang}]"
        if lang != "en":
            assert sources[key][lang] == "android", f"{key} [{lang}]"


@pytest.mark.parametrize("lang", LANGUAGES)
def test_p2_strings_have_every_placeholder_and_a_translation(catalog, lang):
    """Feedback and crisis text (BITB-429 P2): complete in every language, placeholders intact."""
    p2_keys = [k for k in MAPPED_TO_ANDROID if k.startswith(("feedback.", "crisis."))]
    assert len(p2_keys) == 29
    for key in p2_keys:
        text = value(catalog, key, lang)
        assert text.strip(), f"{key} [{lang}]"
        expected = 1 if key in ONE_PLACEHOLDER else 0
        assert gen.placeholders(text) == ["%@"] * expected, f"{key} [{lang}]"


@pytest.mark.parametrize("lang", LANGUAGES)
def test_p3_strings_have_a_translation_and_the_count_placeholder(catalog, lang):
    """Chapter reader and verses panel text (BITB-429 P3): Android wording, complete in every language."""
    p3_keys = [k for k in MAPPED_TO_ANDROID if k.startswith(("verses.", "verse.readChapter"))]
    assert len(p3_keys) == 6
    for key in p3_keys:
        text = value(catalog, key, lang)
        assert text.strip(), f"{key} [{lang}]"
        expected = ["%lld"] if key == "verses.filter.allRelated" else []
        assert gen.placeholders(text) == expected, f"{key} [{lang}]"


@pytest.mark.parametrize("lang", LANGUAGES)
def test_first_launch_overlay_strings_are_complete(catalog, lang):
    """About intro, What's New and tour text (BITB-444): Android wording, every language."""
    keys = [k for k in MAPPED_TO_ANDROID if k.startswith(("about.intro.", "whatsNew.", "tour."))]
    assert len(keys) == 18
    for key in keys:
        text = value(catalog, key, lang)
        assert text.strip(), f"{key} [{lang}]"
        expected = ["%lld", "%lld"] if key == "tour.stepIndicator" else []
        assert gen.placeholders(text) == expected, f"{key} [{lang}]"


@pytest.mark.parametrize("lang", LANGUAGES)
def test_starter_prompts_are_complete_without_placeholders(catalog, lang):
    """BITB-437: 100 starter prompts, Android wording, every language, no format placeholders."""
    keys = [f"chat.prompt.{n}" for n in range(1, 101)]
    assert all(key in MAPPED_TO_ANDROID for key in keys)
    for key in keys:
        text = value(catalog, key, lang)
        assert text.strip(), f"{key} [{lang}]"
        assert gen.placeholders(text) == [], f"{key} [{lang}]"


# Known exception, listed explicitly: Android's Korean prompt_suggestion_27 and _90 are identical.
# Android is the source and stays as is (BITB-437); the app de-duplicates by text when choosing chips.
KNOWN_DUPLICATE_PROMPTS = {"ko": [[27, 90]]}


@pytest.mark.parametrize("lang", LANGUAGES)
def test_starter_prompts_are_distinct_except_the_known_exceptions(catalog, lang):
    by_text: dict[str, list[int]] = {}
    for n in range(1, 101):
        by_text.setdefault(value(catalog, f"chat.prompt.{n}", lang), []).append(n)
    duplicates = sorted(numbers for numbers in by_text.values() if len(numbers) > 1)
    assert duplicates == KNOWN_DUPLICATE_PROMPTS.get(lang, []), lang


ONE_PLACEHOLDER = {
    "crisis.emergencyAria",
    "crisis.notInCountry",
    "crisis.callLineAria",
    "crisis.textLineAria",
    "crisis.regionSaved",
    "crisis.localEmergencyHint",
    "chat.languageSwitch.text",
}


AUTHORED_KEYS = {
    "chat.a11y.you",
    "diagnostic.deviceSection",
    "diagnostic.logSection",
    "diagnostic.logEmpty",
    "diagnostic.copy",
    "diagnostic.copied",
    # iPad layout (BITB-428)
    "chat.pane",
    "reader.pane",
    "reader.empty.title",
    "reader.empty.body",
    "reader.previousChapter",
    "reader.nextChapter",
    "sidebar.show",
    "sidebar.hide",
}

# BITB-530: the AI permission sheet and its Settings switch (iOS only, an Apple rule).
AI_CONSENT_KEYS = [
    "aiConsent.title",
    "aiConsent.body",
    "aiConsent.openRouter",
    "aiConsent.azure",
    "aiConsent.openAI",
    "aiConsent.choice",
    "aiConsent.allow",
    "aiConsent.notNow",
    "settings.ai.section",
    "settings.ai.toggle",
    "settings.ai.footer",
]
AUTHORED_KEYS.update(AI_CONSENT_KEYS)

IPAD_KEYS = sorted(k for k in AUTHORED_KEYS if k.startswith(("chat.pane", "reader.", "sidebar.")))
# "Chat" is the same word in four languages.
IPAD_SAME_AS_ENGLISH_OK = {("chat.pane", lang) for lang in ("it", "de", "es", "pt")}


def test_only_the_ios_only_strings_are_authored():
    """The VoiceOver label and the diagnostic sheet have no Android twin; everything else is Android's."""
    authored = gen.load_authored(ROOT)
    assert set(authored) == AUTHORED_KEYS
    for key in AUTHORED_KEYS:
        assert set(authored[key]) == set(NON_ENGLISH), key
    _translations, sources, _problems = gen.build(ROOT)
    from_android = [k for k, per in sources.items() if per["it"] == "android"]
    assert len(from_android) == len(sources) - len(AUTHORED_KEYS)


@pytest.mark.parametrize("lang", LANGUAGES)
def test_ipad_layout_strings_are_complete_and_translated(catalog, lang):
    """Pane labels, reader empty state and chapter buttons (BITB-428): every language."""
    assert len(IPAD_KEYS) == 8
    for key in IPAD_KEYS:
        text = value(catalog, key, lang)
        assert text.strip(), f"{key} [{lang}]"
        assert gen.placeholders(text) == [], f"{key} [{lang}]"
        if lang != "en" and (key, lang) not in IPAD_SAME_AS_ENGLISH_OK:
            assert text != value(catalog, key, "en"), f"{key} [{lang}] equals English"


@pytest.mark.parametrize("lang", LANGUAGES)
def test_p4c_strings_are_complete_and_translated(catalog, lang):
    """Church finder, contact form and diagnostic text (BITB-439): every language, no placeholders."""
    keys = [
        k
        for k in list(MAPPED_TO_ANDROID) + sorted(AUTHORED_KEYS - {"chat.a11y.you"})
        if k.startswith(
            ("church.", "contact.", "diagnostic.", "error.contact.", "settings.support")
        )
    ]
    assert len(keys) == 52 + 5  # 52 Android-mapped, 5 authored (diagnostic preview, Copy)
    for key in keys:
        text = value(catalog, key, lang)
        assert text.strip(), f"{key} [{lang}]"
        assert gen.placeholders(text) == [], f"{key} [{lang}]"
        # Loan words and an e-mail address read the same as English in a few languages (listed).
        if lang != "en" and (key, lang) not in SAME_AS_ENGLISH_OK:
            assert text != value(catalog, key, "en"), f"{key} [{lang}] equals English"


# (key, language) pairs that legitimately read the same as English (Android's own translations).
SAME_AS_ENGLISH_OK = {
    ("church.website", "de"),
    ("church.website", "pt"),
    ("contact.email.placeholder", "ar"),
    ("contact.email.placeholder", "ko"),
    ("contact.email.placeholder", "zh"),
    ("contact.message.label", "fr"),
    ("contact.section", "fr"),
    ("settings.support", "de"),
    ("settings.support", "fr"),
}


def test_no_developer_facing_configuration_strings_in_the_catalog(code_keys):
    assert not [k for k in code_keys if k.startswith("config.") or k == "error.notConfigured"]


def test_android_placeholders_are_converted():
    assert gen._to_ios_placeholders("You've had %1$d messages, %2$s") == (
        "You've had %lld messages, %@"
    )
    assert gen._unescape_android('You\\\'ve \\"x\\" \\u00e9') == 'You\'ve "x" é'


def test_swift_parser_reads_keys_unicode_and_placeholders(tmp_path):
    swift = tmp_path / "Strings.swift"
    swift.write_text(
        'tr(localized: "a.b", defaultValue: "Hi \\u{1F333} %lld")\n'
        'tr(localized: "c.d", defaultValue: "Say \\"x\\"")\n',
        encoding="utf-8",
    )
    assert gen.parse_swift_strings(swift) == {"a.b": "Hi 🌳 %lld", "c.d": 'Say "x"'}


# ------------------------------------------------------------ --check failures


def test_check_fails_on_a_deleted_translation(sandbox, capsys):
    path = sandbox / gen.TRANSLATIONS
    data = json.loads(path.read_text(encoding="utf-8"))
    del data["chat.a11y.you"]["ko"]
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert gen.main(["--check", "--root", str(sandbox)]) == 1
    assert "chat.a11y.you" in capsys.readouterr().err


def test_check_fails_on_a_changed_placeholder(sandbox, capsys):
    path = sandbox / gen.TRANSLATIONS
    data = json.loads(path.read_text(encoding="utf-8"))
    data["chat.a11y.you"]["de"] = "Du %lld"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert gen.main(["--check", "--root", str(sandbox)]) == 1
    assert "placeholder mismatch" in capsys.readouterr().err


def test_check_fails_on_a_stale_catalog(sandbox, capsys):
    path = sandbox / gen.CATALOG
    path.write_text(path.read_text(encoding="utf-8").replace('"Send"', '"Sent"'), encoding="utf-8")
    assert gen.main(["--check", "--root", str(sandbox)]) == 1
    assert "stale" in capsys.readouterr().err


def test_check_fails_on_a_new_key_with_no_translations(sandbox, capsys):
    path = sandbox / gen.STRINGS_SWIFT
    path.write_text(
        path.read_text(encoding="utf-8")
        + '\n    static var x: String { tr(localized: "new.key", defaultValue: "Brand new") }\n',
        encoding="utf-8",
    )
    assert gen.main(["--check", "--root", str(sandbox)]) == 1
    assert "'new.key'" in capsys.readouterr().err


def test_check_fails_on_an_authored_entry_for_an_unused_key(sandbox, capsys):
    path = sandbox / gen.TRANSLATIONS
    data = json.loads(path.read_text(encoding="utf-8"))
    data["gone.key"] = {lang: "x" for lang in NON_ENGLISH}
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert gen.main(["--check", "--root", str(sandbox)]) == 1
    assert "gone.key" in capsys.readouterr().err


@pytest.mark.parametrize("lang", LANGUAGES)
def test_message_rail_strings_are_complete(catalog, lang):
    """Listen / Copy / Share rail text (BITB-455): Android wording, every language, no placeholders."""
    keys = [k for k in MAPPED_TO_ANDROID if k.startswith("message.")]
    assert len(keys) == 10
    for key in keys:
        text = value(catalog, key, lang)
        assert text.strip(), f"{key} [{lang}]"
        assert gen.placeholders(text) == [], f"{key} [{lang}]"


@pytest.mark.parametrize("lang", LANGUAGES)
def test_ai_permission_strings_name_the_providers(catalog, lang):
    """BITB-530: the sheet and the Settings footer say who receives the messages."""
    assert "OpenRouter" in value(catalog, "aiConsent.openRouter", lang)
    assert "Microsoft Azure" in value(catalog, "aiConsent.azure", lang)
    assert "OpenAI" in value(catalog, "aiConsent.openAI", lang)
    for provider in ("OpenRouter", "Microsoft Azure", "OpenAI"):
        assert provider in value(catalog, "settings.ai.footer", lang), provider


@pytest.mark.parametrize("lang", NON_ENGLISH)
def test_ai_permission_strings_are_translated(catalog, lang):
    for key in AI_CONSENT_KEYS:
        text = value(catalog, key, lang)
        assert text.strip(), f"{key} [{lang}]"
        assert text != value(catalog, key, "en"), f"{key} [{lang}] equals English"
