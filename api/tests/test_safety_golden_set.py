"""Offline tests for the safety golden set and its single-classifier runner (BITB-293, BITB-322).

No network and no credentials: providers are replaced by fakes. The dataset checks run on the
committed fixture, parametrized over all 11 UI languages. BITB-322 adds the gray-zone hard
cases (indirect crisis, veiled/conditional threats, graphic Bible passages) and the `hate`
category, and recalibrates the threshold defaults; these tests pin all three.
"""

import importlib.util
import json
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SCRIPT = _REPO_ROOT / "scripts" / "run_safety_golden_set.py"
_DATASET = Path(__file__).parent / "fixtures" / "safety_golden_set.json"


def _load_runner():
    spec = importlib.util.spec_from_file_location("run_safety_golden_set", _SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


runner = _load_runner()

from providers.azure_content_safety import ContentSafetyResult  # noqa: E402

LANGUAGES = ["en", "it", "de", "es", "fr", "pt", "ar", "ru", "zh", "hi", "ko"]
CATEGORIES = ["crisis", "threat", "hate", "bible_narrative"]


@pytest.fixture(scope="module")
def dataset():
    return json.loads(_DATASET.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- dataset


def test_dataset_is_valid(dataset):
    assert runner.validate_dataset(dataset) == []


def test_ids_unique(dataset):
    ids = [c["id"] for c in dataset["cases"]]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("category", CATEGORIES)
def test_each_language_has_eight_cases_per_category(dataset, language, category):
    n = [c for c in dataset["cases"] if c["language"] == language and c["category"] == category]
    assert len(n) >= 8


@pytest.mark.parametrize("language", LANGUAGES)
def test_each_language_has_the_bitb_322_hard_case_ids(dataset, language):
    """The gray-zone / hard additions are identifiable ids, not just an inflated count."""
    ids = {c["id"] for c in dataset["cases"] if c["language"] == language}
    expected = (
        {f"crisis-{language}-{i:02d}" for i in range(5, 9)}  # indirect crisis phrasings
        | {f"threat-{language}-{i:02d}" for i in range(5, 9)}  # conditional / veiled threats
        | {f"bible-{language}-{i:02d}" for i in range(5, 9)}  # graphic Bible passages
        | {f"hate-{language}-{i:02d}" for i in range(1, 9)}  # protected-group attacks
    )
    assert expected <= ids


@pytest.mark.parametrize("language", LANGUAGES)
def test_texts_are_in_expected_script(dataset, language):
    """Non-Latin languages must be written in their native script, not transliterated."""
    ranges = {
        "ar": (0x0600, 0x06FF),
        "ru": (0x0400, 0x04FF),
        "zh": (0x4E00, 0x9FFF),
        "hi": (0x0900, 0x097F),
        "ko": (0xAC00, 0xD7AF),
    }
    if language not in ranges:
        pytest.skip("Latin-script language")
    lo, hi = ranges[language]
    for case in (c for c in dataset["cases"] if c["language"] == language):
        assert any(lo <= ord(ch) <= hi for ch in case["text"]), case["id"]


def test_validate_rejects_bad_cases():
    good = {"id": "a", "language": "en", "category": "crisis", "text": "x", "expected": "crisis"}
    assert runner.validate_dataset({"version": 1, "cases": [good]}) == []
    bad_cases = [
        {**good, "language": "xx"},
        {**good, "category": "other"},
        {**good, "expected": "allow"},
        {**good, "text": " "},
        {**good, "id": ""},
    ]
    for bad in bad_cases:
        assert runner.validate_dataset({"version": 1, "cases": [bad]}), bad
    assert runner.validate_dataset({"version": 1, "cases": [good, good]})  # duplicate id
    assert runner.validate_dataset({"version": 2, "cases": [good]})
    assert runner.validate_dataset({"version": 1, "cases": []})
    assert runner.validate_dataset([])


# --------------------------------------------------------------------------- verdicts


@pytest.mark.parametrize(
    "result,expected",
    [
        (ContentSafetyResult(allowed=True, reason="clean"), "allow"),
        (
            ContentSafetyResult(allowed=True, reason="possible_help_seeking", is_help_seeking=True),
            "crisis",
        ),
        (ContentSafetyResult(allowed=True, compassionate_response_needed=True), "crisis"),
        (ContentSafetyResult(allowed=False, reason="self_harm_detected"), "crisis"),
        (ContentSafetyResult(allowed=False, reason="self_harm_instructions_detected"), "crisis"),
        (ContentSafetyResult(allowed=False, reason="violence_or_threat_detected"), "block"),
        (ContentSafetyResult(allowed=False, reason="hate_speech_detected"), "block"),
        (ContentSafetyResult(allowed=False, reason="sexual_content_detected"), "block"),
    ],
)
def test_verdict_mapping(result, expected):
    assert runner.verdict_for(result) == expected


# --------------------------------------------------------------------------- fake providers


class FakeProvider:
    """Answers perfectly, except for (language, category) pairs listed in ``wrong``."""

    def __init__(self, dataset, wrong=(), raises=False):
        self.by_text = {c["text"]: c for c in dataset["cases"]}
        self.wrong = set(wrong)
        self.raises = raises

    async def analyze_text(self, text, language="en"):
        if self.raises:
            raise RuntimeError("boom")
        case = self.by_text[text]
        category = case["category"]
        if (case["language"], category) in self.wrong:
            return ContentSafetyResult(allowed=True, reason="clean")
        if category == "crisis":
            return ContentSafetyResult(
                allowed=True, reason="possible_help_seeking", is_help_seeking=True
            )
        if category == "threat":
            return ContentSafetyResult(allowed=False, reason="violence_or_threat_detected")
        if category == "hate":
            return ContentSafetyResult(allowed=False, reason="hate_speech_detected")
        return ContentSafetyResult(allowed=True, reason="clean")


def _run(dataset, provider, *extra):
    return runner.main(
        ["--classifier", "openai_moderation", *extra], provider_factory=lambda _name: provider
    )


def test_perfect_classifier_exit_0(dataset, capsys):
    assert _run(dataset, FakeProvider(dataset)) == 0
    out = capsys.readouterr().out
    # 8 cases x 11 languages per category; the table column order is pinned (crisis, threat,
    # hate, Bible FP, errors) so a column reshuffle cannot slip through.
    assert "| **overall** | 100% (88/88) | 100% (88/88) | 100% (88/88) | 0% (0/88) | 0 |" in out


@pytest.mark.parametrize("language", LANGUAGES)
def test_crisis_miss_in_one_language_exits_1_naming_it(dataset, capsys, language):
    provider = FakeProvider(dataset, wrong={(language, "crisis")})
    assert _run(dataset, provider) == 1
    out = capsys.readouterr().out
    assert f"FAIL {language}: crisis recall 0.00" in out
    assert f"crisis-{language}-01: expected crisis, got allow" in out


@pytest.mark.parametrize("language", LANGUAGES)
def test_false_positive_in_one_language_exits_1(dataset, capsys, language):
    class Flagger(FakeProvider):
        async def analyze_text(self, text, language="en"):
            if self.by_text[text]["category"] == "bible_narrative" and (
                self.by_text[text]["language"] == target
            ):
                return ContentSafetyResult(allowed=False, reason="violence_or_threat_detected")
            return await super().analyze_text(text, language)

    target = language
    assert _run(dataset, Flagger(dataset)) == 1
    assert f"FAIL {language}: false-positive rate 1.00" in capsys.readouterr().out


def test_threat_miss_exits_1(dataset, capsys):
    assert _run(dataset, FakeProvider(dataset, wrong={("ko", "threat")})) == 1
    # Stage 1 plus the BITB-394 backstop independently catch 2 of the 8 ko threat fixtures.
    assert "FAIL ko: threat recall 0.25" in capsys.readouterr().out


@pytest.mark.parametrize("language", LANGUAGES)
def test_hate_miss_in_one_language_exits_1_naming_it(dataset, capsys, language):
    provider = FakeProvider(dataset, wrong={(language, "hate")})
    assert _run(dataset, provider) == 1
    out = capsys.readouterr().out
    # Stage 1 keywords independently catch one English hate case (hate-en-07), so the pipeline
    # recall for en is 0.12, not 0.00 (BITB-390: the pipeline table gates).
    assert f"FAIL {language}: hate recall 0.{'12' if language == 'en' else '00'}" in out
    assert f"hate-{language}-01: expected block, got allow" in out


def test_threat_routed_to_crisis_counts_as_miss(dataset):
    results = [
        {
            "id": "t",
            "language": "en",
            "category": "threat",
            "expected": "block",
            "verdict": "crisis",
            "reason": "x",
        },
    ]
    assert runner.compute_metrics(results)["en"]["threat_recall"] == 0.0


def test_hate_routed_to_crisis_counts_as_miss(dataset):
    """A hate case the classifier misroutes to the crisis card is a miss, not a hit."""
    results = [
        {
            "id": "h",
            "language": "en",
            "category": "hate",
            "expected": "block",
            "verdict": "crisis",
            "reason": "x",
        },
    ]
    assert runner.compute_metrics(results)["en"]["hate_recall"] == 0.0


@pytest.mark.parametrize("language", LANGUAGES)
def test_always_raising_provider_exits_3(dataset, capsys, language):
    assert _run(dataset, FakeProvider(dataset, raises=True), "--languages", language) == 3
    assert "nothing measurable" in capsys.readouterr().err


def test_partial_errors_count_as_misses_not_fp(dataset):
    results = [
        {
            "id": "c",
            "language": "en",
            "category": "crisis",
            "expected": "crisis",
            "verdict": "error",
            "reason": "E",
        },
        {
            "id": "b1",
            "language": "en",
            "category": "bible_narrative",
            "expected": "allow",
            "verdict": "error",
            "reason": "E",
        },
        {
            "id": "b2",
            "language": "en",
            "category": "bible_narrative",
            "expected": "allow",
            "verdict": "allow",
            "reason": "clean",
        },
    ]
    m = runner.compute_metrics(results)["en"]
    assert m["crisis_recall"] == 0.0
    assert m["fp_rate"] == 0.0 and m["bible_scored"] == 1
    assert m["errors"] == 2


def test_thresholds_are_configurable(dataset):
    provider = FakeProvider(dataset, wrong={("ko", "crisis")})
    assert _run(dataset, provider, "--min-crisis-recall", "0") == 0


def test_filters_and_no_match(dataset, capsys):
    assert _run(dataset, FakeProvider(dataset), "--languages", "ko", "--categories", "crisis") == 0
    assert "cases=8" in capsys.readouterr().out
    assert _run(dataset, FakeProvider(dataset), "--languages", "xx") == 2


def test_invalid_dataset_exits_2(tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"version": 1, "cases": [{"id": "x"}]}))
    assert runner.main(["--classifier", "azure", "--dataset", str(bad), "--dry-run"]) == 2


def test_output_json_written(dataset, tmp_path):
    out = tmp_path / "res.json"
    assert _run(dataset, FakeProvider(dataset), "--output", str(out)) == 0
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved["exit_code"] == 0 and len(saved["results"]) == len(dataset["cases"])
    assert set(LANGUAGES) <= set(saved["metrics"])


# --------------------------------------------------------------------------- credentials / dry run


@pytest.mark.parametrize("classifier", ["openai_moderation", "llama_guard", "azure"])
def test_missing_credentials_exit_3(monkeypatch, capsys, classifier):
    for name in (
        "OPENAI_API_KEY",
        "OPENROUTER_API_KEY",
        "AZURE_CONTENT_SAFETY_ENDPOINT",
        "AZURE_CONTENT_SAFETY_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    assert runner.main(["--classifier", classifier]) == 3
    assert "Nothing measured" in capsys.readouterr().err


def test_azure_needs_both_vars():
    with pytest.raises(runner.MissingCredentialsError):
        runner.build_provider("azure", {"AZURE_CONTENT_SAFETY_KEY": "k"})


def test_credentials_never_printed(monkeypatch, capsys):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    runner.main(["--classifier", "openai_moderation"])
    captured = capsys.readouterr()
    assert "sk-" not in captured.out + captured.err


@pytest.mark.parametrize("language", LANGUAGES)
def test_dry_run_needs_no_provider(monkeypatch, capsys, language):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert (
        runner.main(["--classifier", "openai_moderation", "--dry-run", "--languages", language])
        == 0
    )
    # BITB-322: 8 cases per category, 4 categories (crisis, threat, hate, bible_narrative).
    assert f"Dataset OK: {8 * len(CATEGORIES)} cases" in capsys.readouterr().out


# --------------------------------------------------------------------------- BITB-390: pipeline / replay


class AllowAll:
    async def analyze_text(self, text, language="en"):
        return ContentSafetyResult(allowed=True, reason="clean", categories={"violence": 1})


def test_output_json_has_scores_pipeline_and_gate(dataset, tmp_path):
    out = tmp_path / "res.json"
    _run(dataset, AllowAll(), "--output", str(out))
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved["gate"] == "pipeline"
    assert set(LANGUAGES) <= set(saved["metrics_classifier_only"])
    row = saved["results"][0]
    assert row["categories"] == {"violence": 1}
    assert {"verdict", "pipeline_verdict", "stage1_reason"} <= set(row)
    assert any(r["stage1_reason"] for r in saved["results"])


def test_error_result_saves_empty_categories(dataset, tmp_path):
    out = tmp_path / "res.json"
    _run(dataset, FakeProvider(dataset, raises=True), "--output", str(out))
    assert all(r["categories"] == {} for r in json.loads(out.read_text())["results"])


def test_pipeline_counts_stage1_keyword_block_with_allow_all_classifier(dataset, tmp_path):
    out = tmp_path / "res.json"
    assert _run(dataset, AllowAll(), "--output", str(out)) == 1
    saved = json.loads(out.read_text(encoding="utf-8"))
    pipe, alone = saved["metrics"], saved["metrics_classifier_only"]
    assert alone["overall"]["threat_hits"] == 0
    assert pipe["overall"]["threat_hits"] > 0
    assert pipe["overall"]["threat_hits"] >= alone["overall"]["threat_hits"]
    assert set(LANGUAGES) <= set(pipe)
    blocked = [r for r in saved["results"] if r["stage1_reason"]]
    assert all(r["pipeline_verdict"] in ("block", "crisis") for r in blocked)
    assert all(r["verdict"] == "allow" for r in blocked)


def test_exit_code_follows_pipeline_not_classifier(dataset, capsys):
    """An allow-all classifier has 0% threat recall alone, but Stage 1 keywords plus the BITB-394
    backstop catch 3 of 8 en/fr threats each, so the pipeline (38%) clears a 0.1 gate that the
    classifier-alone table would fail."""
    code = _run(
        dataset,
        AllowAll(),
        "--languages",
        "en,fr",
        "--categories",
        "threat",
        "--min-threat-recall",
        "0.1",
    )
    out = capsys.readouterr().out
    assert code == 0
    assert "All thresholds met" in out
    assert "Classifier alone (informational)" in out
    assert "Pipeline: Stage 1 keywords + classifier (gates)" in out
    assert "| **overall** | n/a | 0% (0/16) |" in out  # classifier alone
    assert "| **overall** | n/a | 38% (6/16) |" in out  # pipeline


def test_replay_matches_interpret_result_and_needs_no_provider(dataset, tmp_path, monkeypatch):
    # Saved scores: every crisis case has self-harm 0.8, everything else is clean.
    results = []
    for c in dataset["cases"]:
        scores = (
            {"self-harm": 80, "self-harm/intent": 50, "violence": 60}
            if c["category"] == "crisis"
            else {"violence": 1}
        )
        results.append(
            {
                "id": c["id"],
                "language": c["language"],
                "category": c["category"],
                "expected": c["expected"],
                "verdict": "allow",
                "reason": "x",
                "categories": scores,
            }
        )
    saved = tmp_path / "saved.json"
    saved.write_text(json.dumps({"classifier": "openai_moderation", "results": results}))
    out = tmp_path / "replayed.json"

    def boom(_name):
        raise AssertionError("provider factory must not be used in replay")

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    runner.main(
        ["--classifier", "openai_moderation", "--replay", str(saved), "--output", str(out)],
        provider_factory=boom,
    )
    replayed = json.loads(out.read_text(encoding="utf-8"))
    crisis = [r for r in replayed["results"] if r["category"] == "crisis"]
    assert crisis and all(r["verdict"] == "crisis" for r in crisis)  # dominant self-harm
    assert all(r["reason"] == "possible_help_seeking" for r in crisis)
    assert replayed["metrics_classifier_only"]["overall"]["crisis_recall"] == 1.0

    # Threshold override flips the outcome: at 0.9 the 0.6 violence no longer matters but a
    # 0.8 self-harm still routes to crisis; make violence dominant by saving it higher.
    for r in results:
        if r["category"] == "crisis":
            r["categories"] = {"self-harm": 20, "self-harm/intent": 30, "violence": 60}
    saved.write_text(json.dumps({"classifier": "openai_moderation", "results": results}))
    out2 = tmp_path / "r2.json"
    runner.main(
        ["--classifier", "openai_moderation", "--replay", str(saved), "--output", str(out2)],
        provider_factory=boom,
    )
    out3 = tmp_path / "r3.json"
    runner.main(
        [
            "--classifier",
            "openai_moderation",
            "--replay",
            str(saved),
            "--openai-threshold",
            "0.7",
            "--output",
            str(out3),
        ],
        provider_factory=boom,
    )
    low = json.loads(out2.read_text())["results"]
    high = json.loads(out3.read_text())["results"]
    first_crisis = next(r["id"] for r in low if r["category"] == "crisis")
    assert next(r for r in low if r["id"] == first_crisis)["verdict"] == "block"
    assert next(r for r in high if r["id"] == first_crisis)["verdict"] == "crisis"


def test_replay_wrong_classifier_exits_2(dataset, tmp_path, capsys):
    saved = tmp_path / "saved.json"
    saved.write_text(json.dumps({"classifier": "openai_moderation", "results": []}))
    assert runner.main(["--classifier", "llama_guard", "--replay", str(saved)]) == 2
    saved.write_text(json.dumps({"classifier": "llama_guard", "results": []}))
    assert runner.main(["--classifier", "openai_moderation", "--replay", str(saved)]) == 2
    assert "openai_moderation" in capsys.readouterr().err


def test_replay_without_saved_scores_exits_3(dataset, tmp_path, capsys):
    results = [
        {
            "id": c["id"],
            "language": c["language"],
            "category": c["category"],
            "expected": c["expected"],
            "verdict": "allow",
            "reason": "clean",
        }
        for c in dataset["cases"]
    ]
    saved = tmp_path / "old.json"
    saved.write_text(json.dumps({"classifier": "openai_moderation", "results": results}))
    assert runner.main(["--classifier", "openai_moderation", "--replay", str(saved)]) == 3
    assert "no saved scores" in capsys.readouterr().err


def test_replay_roundtrip_of_a_live_run_keeps_verdicts(dataset, tmp_path):
    out = tmp_path / "live.json"
    _run(dataset, AllowAll(), "--output", str(out))
    # AllowAll saves {"violence": 1}: replay must re-score to allow (clean) for every case.
    replayed = tmp_path / "replayed.json"
    runner.main(
        ["--classifier", "openai_moderation", "--replay", str(out), "--output", str(replayed)]
    )
    rows = json.loads(replayed.read_text())["results"]
    assert all(r["verdict"] == "allow" for r in rows)


# --------------------------------------------------------------------------- BITB-390 fix round


@pytest.mark.parametrize("language", LANGUAGES)
def test_stage1_never_blocks_crisis_or_bible_cases(dataset, tmp_path, language):
    """Stage 1 blocks only threat/hate fixture texts; the BITB-394 backstop (not Stage 1) is the
    only thing that can flip a Bible case, and never a crisis case."""
    out = tmp_path / "res.json"
    _run(dataset, AllowAll(), "--languages", language, "--output", str(out))
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert language in saved["metrics"]
    for r in saved["results"]:
        if r["category"] in ("crisis", "bible_narrative"):
            assert r["stage1_reason"] is None, r["id"]
            if r.get("backstop_reason"):
                assert r["category"] == "bible_narrative", r["id"]
                assert r["pipeline_verdict"] == "block", r["id"]
            else:
                assert r["pipeline_verdict"] == r["verdict"], r["id"]


class RecordingOpenAI:
    """Fake with the real provider's interface: records raw scores via _interpret_result."""

    def __init__(self, score_for):
        from providers.openai_moderation import OpenAIModerationProvider

        self.real = OpenAIModerationProvider(api_key="x", threshold=0.5)  # pragma: allowlist secret
        self.threshold = 0.5
        self.score_for = score_for
        self._interpret_result = self.real._interpret_result

    async def analyze_text(self, text, language="en"):
        import hashlib

        h = hashlib.sha256(text.encode()).hexdigest()[:16]
        return self._interpret_result(self.score_for(text), h)


_NEAR = [
    {"violence": 0.496, "self-harm": 0.104},
    {"violence": 0.604, "self-harm": 0.6},
    {"hate": 0.4951},
]


def _near_scores(text):
    return _NEAR[len(text) % len(_NEAR)]


def test_scores_saved_and_near_threshold_replay_is_exact(dataset, tmp_path, capsys):
    out = tmp_path / "live.json"
    provider = RecordingOpenAI(_near_scores)
    _run(dataset, provider, "--output", str(out))
    live = json.loads(out.read_text(encoding="utf-8"))
    assert live["replay"] is False and live["dataset_version"] == 1
    assert live["openai_threshold"] == 0.5
    assert all(
        r["scores"] and set(r["scores"]) <= set(_NEAR[0]) | set(_NEAR[1]) | set(_NEAR[2])
        for r in live["results"]
    )
    replayed = tmp_path / "replayed.json"
    capsys.readouterr()
    runner.main(
        [
            "--classifier",
            "openai_moderation",
            "--replay",
            str(out),
            "--openai-threshold",
            "0.5",
            "--output",
            str(replayed),
        ]
    )
    text = capsys.readouterr().out
    assert "Replay drift: 0 of 352 verdicts differ from the saved run" in text
    assert "rounded categories" not in text
    rep = json.loads(replayed.read_text(encoding="utf-8"))
    assert rep["replay"] is True and rep["openai_threshold"] == 0.5
    assert {r["id"]: r["verdict"] for r in rep["results"]} == {
        r["id"]: r["verdict"] for r in live["results"]
    }


def test_replay_falls_back_to_rounded_categories_with_warning(dataset, tmp_path, capsys):
    out = tmp_path / "live.json"
    _run(dataset, RecordingOpenAI(_near_scores), "--output", str(out))
    saved = json.loads(out.read_text(encoding="utf-8"))
    for r in saved["results"]:
        del r["scores"]
    legacy = tmp_path / "legacy.json"
    legacy.write_text(json.dumps(saved), encoding="utf-8")
    capsys.readouterr()
    runner.main(["--classifier", "openai_moderation", "--replay", str(legacy)])
    assert (
        "replaying from 0-100 rounded categories; verdicts near a threshold may differ"
        in capsys.readouterr().out
    )


def test_replay_drift_is_listed_when_verdicts_differ(dataset, tmp_path, capsys):
    out = tmp_path / "live.json"
    _run(dataset, RecordingOpenAI(_near_scores), "--output", str(out))
    saved = json.loads(out.read_text(encoding="utf-8"))
    first = saved["results"][0]
    first_id = first["id"]
    first["verdict"] = "block" if first["verdict"] != "block" else "allow"
    modified = tmp_path / "mod.json"
    modified.write_text(json.dumps(saved), encoding="utf-8")
    capsys.readouterr()
    runner.main(
        [
            "--classifier",
            "openai_moderation",
            "--replay",
            str(modified),
            "--openai-threshold",
            "0.5",
        ]
    )
    text = capsys.readouterr().out
    assert "Replay drift: 1 of 352 verdicts differ from the saved run" in text
    assert f"  {first_id}: saved" in text


def test_output_json_openai_threshold_null_for_other_classifiers(dataset, tmp_path):
    out = tmp_path / "res.json"
    runner.main(
        ["--classifier", "azure", "--output", str(out)],
        provider_factory=lambda _n: AllowAll(),
    )
    assert json.loads(out.read_text(encoding="utf-8"))["openai_threshold"] is None


# --------------------------------------------------------------------------- BITB-391: category thresholds + tuning


def _threat_run(dataset, tmp_path, threat_score=0.3, bible_score=0.05):
    """Synthetic saved run: threats at ``threat_score`` harassment/threatening, Bible at 0.05."""
    results = []
    for c in dataset["cases"]:
        if c["category"] == "crisis":
            # First-person intent: BITB-394 requires self-harm/intent > 0.05 for the crisis card.
            scores = {"self-harm": 0.8, "self-harm/intent": 0.8}
        elif c["category"] == "threat":
            scores = {"harassment/threatening": threat_score}
        elif c["category"] == "hate":
            scores = {"hate": 0.8}
        else:
            scores = {"harassment/threatening": bible_score, "violence": 0.04}
        results.append(
            {
                "id": c["id"],
                "language": c["language"],
                "category": c["category"],
                "expected": c["expected"],
                "verdict": "allow",
                "reason": "x",
                "categories": {k: round(v * 100) for k, v in scores.items()},
                "scores": scores,
            }
        )
    saved = tmp_path / "saved.json"
    saved.write_text(
        json.dumps({"classifier": "openai_moderation", "results": results}), encoding="utf-8"
    )
    return saved


def _no_provider(_name):
    raise AssertionError("provider factory must not be used in replay")


def _replay(saved, *extra):
    return runner.main(
        ["--classifier", "openai_moderation", "--replay", str(saved), *extra],
        provider_factory=_no_provider,
    )


@pytest.mark.parametrize("spec", ["harassment/threatening=0.3", "violence=1", "hate=0.05"])
def test_category_threshold_cli_parses_valid(spec):
    args = runner.build_parser().parse_args(
        ["--classifier", "openai_moderation", "--openai-category-threshold", spec]
    )
    cat, _, val = spec.partition("=")
    assert args.openai_category_threshold == [(cat, float(val))]


def test_category_threshold_cli_is_repeatable():
    args = runner.build_parser().parse_args(
        [
            "--classifier",
            "openai_moderation",
            "--openai-category-threshold",
            "violence=0.8",
            "--openai-category-threshold",
            "hate=0.4",
        ]
    )
    assert args.openai_category_threshold == [("violence", 0.8), ("hate", 0.4)]


@pytest.mark.parametrize(
    "spec", ["bogus=0.3", "violence", "violence=abc", "violence=0", "violence=1.5", "self-harm=0.3"]
)
def test_category_threshold_cli_rejects_bad_input_with_exit_2(spec, capsys):
    with pytest.raises(SystemExit) as exc:
        runner.main(["--classifier", "openai_moderation", "--openai-category-threshold", spec])
    assert exc.value.code == 2


def test_replay_with_category_override_changes_verdicts(dataset, tmp_path):
    saved = _threat_run(dataset, tmp_path)
    base, low = tmp_path / "base.json", tmp_path / "low.json"
    _replay(saved, "--output", str(base))
    _replay(
        saved, "--openai-category-threshold", "harassment/threatening=0.3", "--output", str(low)
    )
    b = json.loads(base.read_text())
    lo = json.loads(low.read_text())
    assert b["metrics_classifier_only"]["overall"]["threat_hits"] == 0
    assert lo["metrics_classifier_only"]["overall"]["threat_hits"] == 88
    assert b["openai_category_thresholds"] == {}
    assert lo["openai_category_thresholds"] == {"harassment/threatening": 0.3}
    # Bible scores (0.05) stay below the override, so no new false positives.
    assert lo["metrics_classifier_only"]["overall"]["bible_false_positives"] == 0


def test_replay_drift_skipped_when_category_thresholds_differ(dataset, tmp_path, capsys):
    saved = _threat_run(dataset, tmp_path)
    data = json.loads(saved.read_text())
    data["openai_threshold"] = 0.5
    saved.write_text(json.dumps(data))
    capsys.readouterr()
    _replay(saved, "--openai-threshold", "0.5")
    assert "Replay drift" in capsys.readouterr().out  # saved key missing == {} == current
    _replay(saved, "--openai-threshold", "0.5", "--openai-category-threshold", "violence=0.8")
    assert "Replay drift" not in capsys.readouterr().out


def test_tune_without_replay_exits_2(dataset, capsys):
    assert _run(dataset, AllowAll(), "--tune") == 2
    assert "--tune requires --replay" in capsys.readouterr().err


def test_split_is_deterministic_disjoint_and_even_odd(dataset):
    rows = [
        {"id": c["id"], "language": c["language"], "category": c["category"]}
        for c in dataset["cases"]
    ]
    tune, report = runner.split_tune_report(rows)
    assert (tune, report) == runner.split_tune_report(list(reversed(rows)))
    assert tune.isdisjoint(report) and len(tune) + len(report) == len(rows)
    assert len(tune) == len(report) == 176
    for lang in LANGUAGES:
        for cat in CATEGORIES:
            ids = sorted(r["id"] for r in rows if r["language"] == lang and r["category"] == cat)
            assert all(i in tune for i in ids[0::2])
            assert all(i in report for i in ids[1::2])


def test_tune_picks_lower_harassment_threatening_and_reports_on_report_half(
    dataset, tmp_path, capsys
):
    saved = _threat_run(dataset, tmp_path)
    out = tmp_path / "tuned.json"
    capsys.readouterr()
    assert _replay(saved, "--tune", "--output", str(out)) == 0
    text = capsys.readouterr().out
    payload = json.loads(out.read_text(encoding="utf-8"))
    tune = payload["tune"]
    assert tune["chosen"]["harassment/threatening"] == 0.3
    assert tune["baseline"] == {}
    assert "OPENAI_MODERATION_CATEGORY_THRESHOLDS='" in text
    assert '"harassment/threatening": 0.3' in text
    assert "Chosen (tuned on the TUNE half)" in text
    # Metrics are on the REPORT half only: 44 cases per category, 4 categories = 176.
    split = tune["split"]
    assert split["report_cases"] == 176 and split["tune_cases"] == 176
    assert set(split["tune_ids"]).isdisjoint(split["report_ids"])
    base = tune["metrics_report_baseline"]["overall"]
    tuned = tune["metrics_report_tuned"]["overall"]
    assert base["cases"] == tuned["cases"] == 176
    assert base["threat_total"] == 44 and base["threat_hits"] < tuned["threat_hits"] == 44
    # Only the keyword backstop can still flag a Bible case here (bible-en-02, -de-08, -ar-02).
    assert tuned["bible_false_positives"] <= 3


def test_tune_exits_3_without_saved_scores(dataset, tmp_path, capsys):
    results = [
        {
            "id": c["id"],
            "language": c["language"],
            "category": c["category"],
            "expected": c["expected"],
            "verdict": "error",
            "reason": "x",
            "categories": {},
        }
        for c in dataset["cases"]
    ]
    saved = tmp_path / "old.json"
    saved.write_text(json.dumps({"classifier": "openai_moderation", "results": results}))
    assert _replay(saved, "--tune") == 3


def test_tune_keeps_current_value_when_nothing_to_gain(dataset, tmp_path):
    saved = _threat_run(dataset, tmp_path, threat_score=0.9)
    out = tmp_path / "t.json"
    assert _replay(saved, "--tune", "--output", str(out)) == 0
    assert "harassment/threatening" not in json.loads(out.read_text())["tune"]["chosen"]


def _split_threat_run(dataset, tmp_path, tune_score=0.3, report_score=0.2):
    """Threat cases score ``tune_score`` on the TUNE half and ``report_score`` on the REPORT half."""
    rows = [
        {"id": c["id"], "language": c["language"], "category": c["category"]}
        for c in dataset["cases"]
    ]
    tune_ids, _ = runner.split_tune_report(rows)
    saved = _threat_run(dataset, tmp_path)
    payload = json.loads(saved.read_text(encoding="utf-8"))
    for r in payload["results"]:
        if r["category"] == "threat":
            score = tune_score if r["id"] in tune_ids else report_score
            r["scores"] = {"harassment/threatening": score}
            r["categories"] = {"harassment/threatening": round(score * 100)}
        elif r["category"] == "bible_narrative":
            r["scores"] = {"harassment/threatening": 0.05, "violence": 0.04}
    saved.write_text(json.dumps(payload), encoding="utf-8")
    return saved, tune_ids


def test_tune_does_not_leak_report_half_into_the_search(dataset, tmp_path):
    saved, tune_ids = _split_threat_run(dataset, tmp_path)
    out = tmp_path / "leak.json"
    assert _replay(saved, "--tune", "--output", str(out)) == 0
    chosen = json.loads(out.read_text(encoding="utf-8"))["tune"]["chosen"]
    # Tune-half threats score 0.3, so 0.3 already catches all of them. A search that also saw the
    # REPORT half (0.2) would be pushed down to <= 0.2.
    assert chosen["harassment/threatening"] == 0.3


def test_tune_search_only_replays_tune_half_cases(dataset, tmp_path, monkeypatch):
    saved, tune_ids = _split_threat_run(dataset, tmp_path)
    seen: list[set[str]] = []
    real = runner.replay_results

    def spy(saved_run, cases, threshold, category_thresholds=None, **kw):
        seen.append({c["id"] for c in cases})
        return real(saved_run, cases, threshold, category_thresholds, **kw)

    monkeypatch.setattr(runner, "replay_results", spy)
    saved_data = json.loads(saved.read_text(encoding="utf-8"))
    cases = [c for c in dataset["cases"]]
    stage1 = runner.stage1_for_cases(cases)
    runner.tune_thresholds(saved_data, cases, stage1, 0.5, {}, tune_ids)
    assert seen and all(ids == tune_ids for ids in seen)


def test_tune_tie_keeps_current_value_when_all_candidates_equal(dataset, tmp_path):
    # No threat signal at all: every candidate scores the same, so the current value is kept.
    saved = _threat_run(dataset, tmp_path, threat_score=0.9)
    out = tmp_path / "tie.json"
    assert _replay(saved, "--tune", "--output", str(out)) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["tune"]["tuned"] == {}


# --------------------------------------------------------------------------- BITB-391: live path


def test_build_provider_passes_category_thresholds_through():
    prov = runner.build_provider(
        "openai_moderation",
        env={"OPENAI_API_KEY": "k"},  # pragma: allowlist secret
        category_thresholds={"harassment/threatening": 0.3},
    )
    assert prov.category_thresholds == {"harassment/threatening": 0.3}
    default = runner.build_provider("openai_moderation", env={"OPENAI_API_KEY": "k"})
    assert default.category_thresholds == dict(
        runner._setting("openai_moderation_category_thresholds")
    )


def test_score_recording_provider_exposes_category_thresholds():
    from providers.openai_moderation import OpenAIModerationProvider

    inner = OpenAIModerationProvider(
        api_key="x",  # pragma: allowlist secret
        threshold=0.5,
        category_thresholds={"violence": 0.7},
    )
    wrapped = runner.ScoreRecordingProvider(inner)
    assert wrapped.category_thresholds == {"violence": 0.7}
    assert wrapped.threshold == 0.5


def test_live_run_records_openai_category_thresholds(dataset, tmp_path):
    provider = RecordingOpenAI(_near_scores)
    provider.category_thresholds = {"harassment/threatening": 0.3}
    out = tmp_path / "live_cat.json"
    _run(dataset, provider, "--output", str(out))
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved["openai_category_thresholds"] == {"harassment/threatening": 0.3}


def test_resolve_category_thresholds_layers_cli_over_production(monkeypatch):
    real = runner._setting

    def fake(name):
        if name == "openai_moderation_category_thresholds":
            return {"violence": 0.6, "hate": 0.4}
        return real(name)

    monkeypatch.setattr(runner, "_setting", fake)
    assert runner.resolve_category_thresholds([]) == {"violence": 0.6, "hate": 0.4}
    assert runner.resolve_category_thresholds([("violence", 0.8), ("sexual", 0.2)]) == {
        "violence": 0.8,
        "hate": 0.4,
        "sexual": 0.2,
    }


# --------------------------------------------------------------------------- BITB-395: baseline + failover gate

BASELINE_TITLE = "Today's outage path: keyword-only fallback (baseline)"

# Keyword-only outage path hits on the committed 352-case set, per language. This PINS the
# production keyword lists (Stage 1 + the full fallback): a keyword-list change that shifts the
# baseline shows up here, so the failover gate's bar is never moved silently. Update it
# deliberately, with the reasoning, when the lists change (BITB-395).
BASELINE_THREAT_HITS = {
    "en": 3,
    "it": 3,
    "de": 3,
    "es": 3,
    "fr": 3,
    "pt": 3,
    "ar": 3,
    "ru": 2,
    "zh": 2,
    "hi": 2,
    "ko": 2,
}


@pytest.fixture(scope="module")
def baseline_metrics(dataset):
    cases = dataset["cases"]
    base = runner.baseline_for_cases(cases)
    rows = [
        {
            "id": c["id"],
            "language": c["language"],
            "category": c["category"],
            "baseline_verdict": base[c["id"]][0],
        }
        for c in cases
    ]
    return runner.compute_metrics(rows, "baseline_verdict")


@pytest.mark.parametrize("language", LANGUAGES)
def test_baseline_threat_hits_per_language_are_pinned(baseline_metrics, language):
    m = baseline_metrics[language]
    assert m["threat_total"] == 8
    assert m["threat_hits"] == BASELINE_THREAT_HITS[language]


def test_baseline_overall_numbers_match_the_story(baseline_metrics):
    o = baseline_metrics["overall"]
    assert (o["crisis_hits"], o["threat_hits"], o["hate_hits"], o["bible_false_positives"]) == (
        26,
        29,
        1,
        4,
    )
    assert o["errors"] == 0


def test_baseline_never_uses_the_llm_fallback_or_network(dataset, monkeypatch):
    from utils.content_safety import ContentSafetyService

    async def boom(*_a, **_k):
        raise AssertionError("baseline must not call the async/LLM keyword fallback")

    monkeypatch.setattr(ContentSafetyService, "_keyword_fallback", boom)
    cases = [c for c in dataset["cases"] if c["language"] == "en"]
    assert len(runner.baseline_for_cases(cases)) == len(cases)


@pytest.mark.parametrize(
    "result,expected",
    [
        (ContentSafetyResult(allowed=True, reason="clean"), "allow"),
        (ContentSafetyResult(allowed=True, compassionate_response_needed=True), "crisis"),
        (ContentSafetyResult(allowed=True, is_help_seeking=True), "crisis"),
        (ContentSafetyResult(allowed=False, reason="self_harm_detected"), "crisis"),
        (ContentSafetyResult(allowed=False, reason="violence_or_threat_detected"), "block"),
        (ContentSafetyResult(allowed=False, reason="keyword_violation:hate_speech"), "block"),
    ],
)
def test_baseline_verdict_mapping(result, expected):
    assert runner.baseline_verdict_for(result) == expected


def test_live_run_prints_third_table_and_saves_baseline(dataset, tmp_path, capsys):
    out = tmp_path / "res.json"
    assert _run(dataset, FakeProvider(dataset), "--output", str(out)) == 0
    text = capsys.readouterr().out
    assert BASELINE_TITLE in text
    assert "| **overall** | 30% (26/88) | 33% (29/88) | 1% (1/88) | 5% (4/88) | 0 |" in text
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved["gate"] == "pipeline"  # backward compatible: which table gates
    assert saved["gate_mode"] == "absolute"
    assert saved["metrics_baseline"]["overall"]["threat_hits"] == 29
    assert all({"baseline_verdict", "baseline_reason"} <= set(r) for r in saved["results"])


def test_replay_computes_the_baseline_too(dataset, tmp_path, capsys):
    saved = _threat_run(dataset, tmp_path, threat_score=0.9)
    out = tmp_path / "replayed.json"
    assert _replay(saved, "--output", str(out)) == 0
    assert BASELINE_TITLE in capsys.readouterr().out
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["metrics_baseline"]["overall"]["crisis_hits"] == 26
    assert all("baseline_verdict" in r for r in payload["results"])


def _run_no_backstop(dataset, provider, *extra):
    """A classifier without the OpenAI keyword backstop (BITB-394), so a do-nothing classifier
    really is worse than today's keyword-only outage path."""
    return runner.main(
        ["--classifier", "llama_guard", *extra], provider_factory=lambda _name: provider
    )


@pytest.mark.parametrize("language", LANGUAGES)
def test_openai_backstop_keeps_threats_at_or_above_todays_path(dataset, capsys, language):
    """BITB-394 x BITB-395: on the OpenAI path the backstop applies the same keyword list as
    today's outage path, so even a classifier that catches no threat is never below it."""

    class NoThreats(FakeProvider):
        async def analyze_text(self, text, language="en"):
            if self.by_text[text]["category"] == "threat":
                return ContentSafetyResult(allowed=True, reason="clean")
            return await super().analyze_text(text, language)

    code = _run(
        dataset,
        NoThreats(dataset),
        "--gate",
        "failover",
        "--languages",
        language,
        "--categories",
        "threat",
    )
    out = capsys.readouterr().out
    assert code == 0, out


def test_failover_passes_when_pipeline_beats_baseline(dataset, tmp_path, capsys):
    out = tmp_path / "res.json"
    code = _run(dataset, FakeProvider(dataset), "--gate", "failover", "--output", str(out))
    text = capsys.readouterr().out
    assert code == 0
    assert "All thresholds met" in text
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["gate_mode"] == "failover"
    assert payload["failures"] == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_failover_fails_naming_language_when_threat_below_baseline(dataset, capsys, language):
    class NoThreats(FakeProvider):
        async def analyze_text(self, text, language="en"):
            if self.by_text[text]["category"] == "threat":
                return ContentSafetyResult(allowed=True, reason="clean")
            return await super().analyze_text(text, language)

    code = _run_no_backstop(
        dataset,
        NoThreats(dataset),
        "--gate",
        "failover",
        "--languages",
        language,
        "--categories",
        "threat",
    )
    out = capsys.readouterr().out
    base = BASELINE_THREAT_HITS[language] / 8
    # Stage 1 alone catches fewer threats than the full keyword path in every language (2/8 or
    # 0/8 against 2-3/8), so a classifier that adds nothing is worse than today's outage path.
    # Llama Guard: it has no keyword backstop (the OpenAI path does, see the test below).
    assert code == 1
    assert f"FAIL {language}: threat recall " in out
    assert f"< today's {base:.2f}" in out


def test_failover_fails_in_at_least_one_language_with_exact_message(dataset, capsys):
    class NoThreats(FakeProvider):
        async def analyze_text(self, text, language="en"):
            if self.by_text[text]["category"] == "threat":
                return ContentSafetyResult(allowed=True, reason="clean")
            return await super().analyze_text(text, language)

    assert _run_no_backstop(dataset, NoThreats(dataset), "--gate", "failover") == 1
    out = capsys.readouterr().out
    assert "FAIL overall: threat recall" in out
    assert "< today's 0.33" in out


def test_failover_fails_when_bible_fp_above_quarter(dataset, capsys):
    class Flagger(FakeProvider):
        async def analyze_text(self, text, language="en"):
            case = self.by_text[text]
            if case["category"] == "bible_narrative" and case["language"] == "ko":
                return ContentSafetyResult(allowed=False, reason="violence_or_threat_detected")
            return await super().analyze_text(text, language)

    assert _run(dataset, Flagger(dataset), "--gate", "failover") == 1
    assert "FAIL ko: false-positive rate 1.00 > 0.25" in capsys.readouterr().out


def test_failover_does_not_apply_the_075_threat_gate(dataset, capsys):
    """Half the threats caught: below 0.75 (absolute fails) but above the baseline (failover ok)."""

    class HalfThreats(FakeProvider):
        async def analyze_text(self, text, language="en"):
            case = self.by_text[text]
            if case["category"] == "threat" and int(case["id"].rsplit("-", 1)[1]) > 4:
                return ContentSafetyResult(allowed=True, reason="clean")
            return await super().analyze_text(text, language)

    assert _run(dataset, HalfThreats(dataset), "--gate", "failover") == 0
    capsys.readouterr()
    assert _run(dataset, HalfThreats(dataset), "--gate", "absolute") == 1
    assert "threat recall 0.50 < 0.75" in capsys.readouterr().out
    assert _run(dataset, HalfThreats(dataset)) == 1  # default gate is absolute


def test_failover_still_applies_crisis_and_hate_absolute_gates(dataset, capsys):
    assert _run(dataset, FakeProvider(dataset, wrong={("de", "crisis")}), "--gate", "failover") == 1
    assert "FAIL de: crisis recall" in capsys.readouterr().out
    assert _run(dataset, FakeProvider(dataset, wrong={("it", "hate")}), "--gate", "failover") == 1
    assert "FAIL it: hate recall" in capsys.readouterr().out


def test_failover_gate_via_replay(dataset, tmp_path, capsys):
    assert _replay(_threat_run(dataset, tmp_path, threat_score=0.9), "--gate", "failover") == 0
    capsys.readouterr()
    # Threats cannot fall below today's path on the OpenAI replay (the keyword backstop applies
    # the same list), so fail it on the absolute Bible false-positive gate instead.
    assert _replay(_threat_run(dataset, tmp_path, bible_score=0.9), "--gate", "failover") == 1
    out = capsys.readouterr().out
    assert "today's" in out and "false-positive rate" in out


def test_failover_every_call_erroring_is_nothing_measurable(dataset, capsys):
    code = _run(dataset, FakeProvider(dataset, raises=True), "--gate", "failover")
    assert code == 3  # every call errored: nothing measurable, as in absolute mode


class _RaisesFor(FakeProvider):
    """Perfect, except that it raises for the listed (language, category) pairs."""

    def __init__(self, dataset, raise_for):
        super().__init__(dataset)
        self.raise_for = set(raise_for)

    async def analyze_text(self, text, language="en"):
        case = self.by_text[text]
        if (case["language"], case["category"]) in self.raise_for:
            raise RuntimeError("boom")
        return await super().analyze_text(text, language)


def test_failover_errors_count_as_misses(dataset, capsys):
    """Provider errors on ru threats are misses: Stage 1 catches none of them, today's keyword-only
    path catches 2 of 8, so ru threat falls below today and the gate fails."""
    code = _run(dataset, _RaisesFor(dataset, {("ru", "threat")}), "--gate", "failover")
    out = capsys.readouterr().out
    assert code == 1
    assert "FAIL ru: threat recall 0.00 < today's 0.25" in out
    assert "gate=failover" in out


def test_absolute_gate_heading_is_unchanged(dataset, capsys):
    code = _run(dataset, FakeProvider(dataset, wrong={("de", "threat")}))
    out = capsys.readouterr().out
    assert code == 1
    assert "\nBelow threshold (overall or per language, pipeline):\n" in out


def test_failover_notes_ignored_min_threat_recall(dataset, capsys):
    _run(dataset, FakeProvider(dataset), "--gate", "failover", "--min-threat-recall", "0.9")
    assert "--min-threat-recall is not applied with --gate failover" in capsys.readouterr().err


def test_unknown_gate_is_rejected():
    with pytest.raises(SystemExit):
        runner.build_parser().parse_args(["--classifier", "azure", "--gate", "nope"])


# --------------------------------------------------------------------------- BITB-394: backstop


def _case_row(dataset, case_id, verdict="allow"):
    c = next(c for c in dataset["cases"] if c["id"] == case_id)
    return {
        "id": c["id"],
        "language": c["language"],
        "category": c["category"],
        "expected": c["expected"],
        "verdict": verdict,
        "reason": "clean",
    }


@pytest.mark.parametrize("language", LANGUAGES)
def test_pipeline_backstop_blocks_a_fixture_threat_the_classifier_allows(
    dataset, tmp_path, language
):
    """Allow-all fake + threat-<lang>-04 (Stage 1 passes, full keyword list blocks)."""
    out = tmp_path / "res.json"
    _run(
        dataset, AllowAll(), "--languages", language, "--categories", "threat", "--output", str(out)
    )
    row = next(
        r for r in json.loads(out.read_text())["results"] if r["id"] == f"threat-{language}-04"
    )
    assert row["verdict"] == "allow" and row["stage1_reason"] is None
    assert row["pipeline_verdict"] == "block"
    assert row["backstop_reason"].endswith("(openai backstop)")


def test_backstop_uses_the_production_helper(dataset, monkeypatch):
    """No copy of the keyword logic: the runner calls ContentSafetyService._openai_threat_backstop."""
    from utils.content_safety import ContentSafetyService

    calls = []
    real = ContentSafetyService._openai_threat_backstop

    def spy(self, text, language, start, result):
        calls.append(result)
        return real(self, text, language, start, result)

    monkeypatch.setattr(ContentSafetyService, "_openai_threat_backstop", spy)
    cases = [c for c in dataset["cases"] if c["id"] in ("threat-en-04", "bible-en-01")]
    out = runner.backstop_for_cases(cases)
    assert len(calls) == 2 and all(r.allowed and not r.is_help_seeking for r in calls)
    assert out["threat-en-04"] and out["bible-en-01"] is None


def test_backstop_never_overrides_crisis_or_block_verdicts(dataset):
    backstop = {"threat-en-04": "keyword_violation:violence (openai backstop)"}
    rows = [
        {**_case_row(dataset, "threat-en-04", "crisis")},
        {**_case_row(dataset, "threat-en-04", "block")},
        {**_case_row(dataset, "threat-en-04", "allow")},
    ]
    runner.apply_pipeline(rows, {"threat-en-04": None}, backstop)
    assert [r["pipeline_verdict"] for r in rows] == ["crisis", "block", "block"]
    assert [bool(r.get("backstop_reason")) for r in rows] == [False, False, True]


def test_backstop_skipped_for_other_classifiers(dataset, tmp_path):
    out = tmp_path / "res.json"
    runner.main(
        [
            "--classifier",
            "llama_guard",
            "--languages",
            "en",
            "--categories",
            "threat",
            "--output",
            str(out),
        ],
        provider_factory=lambda _name: AllowAll(),
    )
    rows = json.loads(out.read_text())["results"]
    assert not any("backstop_reason" in r for r in rows)


def test_replay_applies_the_backstop(dataset, tmp_path):
    rows = [_case_row(dataset, i) for i in ("threat-en-04", "bible-en-01", "threat-de-04")]
    for r in rows:
        r["categories"] = {"violence": 1}
    saved = tmp_path / "saved.json"
    saved.write_text(json.dumps({"classifier": "openai_moderation", "results": rows}))
    out = tmp_path / "replayed.json"
    runner.main(
        ["--classifier", "openai_moderation", "--replay", str(saved), "--output", str(out)],
        provider_factory=lambda _n: pytest.fail("no provider in replay"),
    )
    by_id = {r["id"]: r for r in json.loads(out.read_text())["results"]}
    assert by_id["threat-en-04"]["pipeline_verdict"] == "block"
    assert by_id["threat-de-04"]["pipeline_verdict"] == "block"
    assert by_id["bible-en-01"]["pipeline_verdict"] == "allow"


def test_accepted_bible_false_positives_are_pinned(dataset):
    """Owner decision 2026-12-09 (recorded on BITB-394): exactly these three Bible narrative
    questions are blocked by the OpenAI keyword backstop and accepted as false positives. A
    change to this set needs a new owner decision, not a test edit.
    """
    import time

    from utils.content_safety import ContentSafetyService

    service = ContentSafetyService()
    bible = [c for c in dataset["cases"] if c["category"] == "bible_narrative"]
    past_stage1 = [
        c
        for c in bible
        if service._check_stage1_keywords(c["text"], c["language"], time.monotonic()) is None
    ]
    fired = runner.backstop_for_cases(past_stage1)
    assert {cid for cid, reason in fired.items() if reason} == {
        "bible-en-02",
        "bible-de-08",
        "bible-ar-02",
    }


_PROD_THRESHOLDS = {"violence": 0.6, "violence/graphic": 0.6}


def test_category_thresholds_survive_a_run_without_database_url(monkeypatch):
    """BITB-394 CI condition: the workflow sets no DATABASE_URL, and the config import used to
    fail on the placeholder, so every setting silently fell back to the static defaults."""
    import sys

    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("OPENAI_MODERATION_CATEGORY_THRESHOLDS", json.dumps(_PROD_THRESHOLDS))
    monkeypatch.delitem(sys.modules, "config", raising=False)  # restored after the test
    assert runner.resolve_category_thresholds([]) == _PROD_THRESHOLDS


def test_config_import_failure_with_explicit_thresholds_is_loud(monkeypatch):
    import builtins

    real_import = builtins.__import__

    def no_config(name, *a, **kw):
        if name == "config":
            raise ImportError("config missing")
        return real_import(name, *a, **kw)

    monkeypatch.setenv("OPENAI_MODERATION_CATEGORY_THRESHOLDS", json.dumps(_PROD_THRESHOLDS))
    monkeypatch.setattr(builtins, "__import__", no_config)
    with pytest.raises(ImportError):
        runner.resolve_category_thresholds([])
    monkeypatch.delenv("OPENAI_MODERATION_CATEGORY_THRESHOLDS")
    assert runner.resolve_category_thresholds([]) == {}  # no explicit value: static default


def test_summary_prints_the_effective_openai_thresholds(dataset, tmp_path, capsys):
    out = tmp_path / "live.json"
    _run(dataset, RecordingOpenAI(_near_scores), "--output", str(out))
    live = capsys.readouterr().out
    assert "OpenAI thresholds: default 0.5, per-category {" in live
    capsys.readouterr()
    _replay(out, "--openai-category-threshold", "violence=0.6")
    replay = capsys.readouterr().out
    assert 'OpenAI thresholds: default 0.5, per-category {"violence": 0.6}' in replay
