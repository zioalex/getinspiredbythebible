"""Guards for the Android Gradle cache (BITB-492). Offline, PyYAML and bash only.

With setup-java `cache: gradle` every job shared one key, the first job to finish saved it, and the
other jobs' libraries were downloaded on every run until Maven Central answered 429. The composite
action android-gradle-cache gives each kind of job its own scope with exactly one saver.
"""

from __future__ import annotations

import re
import subprocess
from collections import Counter
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.y*ml"))
ACTION_REF = "./.github/actions/android-gradle-cache"
ACTION_DIR = ROOT / ".github" / "actions" / "android-gradle-cache"
INIT_SCRIPT = "maven-central-mirror.init.gradle"
ACTION = yaml.safe_load((ACTION_DIR / "action.yml").read_text())
STEPS = ACTION["runs"]["steps"]
SDK_STEP = next(s for s in STEPS if s.get("id") == "sdk")
CACHE_STEPS = [s for s in STEPS if str(s.get("uses", "")).startswith("actions/cache")]


def _jobs():
    for path in WORKFLOWS:
        for name, job in (yaml.safe_load(path.read_text()).get("jobs") or {}).items():
            yield f"{path.name}:{name}", job


JOBS = dict(_jobs())


def _runs_gradle(step: dict) -> bool:
    text = f"{step.get('run', '')}\n{(step.get('with') or {}).get('script', '')}"
    return any("gradlew" in line and "chmod" not in line for line in text.splitlines())


GRADLE_JOBS = [n for n, j in JOBS.items() if any(map(_runs_gradle, j.get("steps") or []))]


def _cache_uses():
    """(job name, job, scope, saves) for every use of the composite action."""
    for name, job in JOBS.items():
        for step in job.get("steps") or []:
            if step.get("uses") == ACTION_REF:
                inputs = step.get("with") or {}
                save = inputs.get("save", ACTION["inputs"]["save"]["default"])
                assert save in ("true", "false"), f"{name}: save must be a quoted true/false"
                yield name, job, inputs["scope"], save == "true"


def test_no_workflow_uses_setup_java_gradle_cache() -> None:
    offenders = [
        name
        for name, job in JOBS.items()
        for step in job.get("steps") or []
        if str(step.get("uses", "")).startswith("actions/setup-java")
        and (step.get("with") or {}).get("cache") == "gradle"
    ]
    assert not offenders, f"use {ACTION_REF} instead of `cache: gradle`: {offenders}"


def test_gradle_jobs_are_detected() -> None:
    assert "android-ci.yml:api-compatibility" in GRADLE_JOBS  # gradlew only in `with.script`
    assert "android-publish.yml:publish" in GRADLE_JOBS


@pytest.mark.parametrize("name", GRADLE_JOBS)
def test_gradle_job_restores_cache_between_checkout_and_gradle(name: str) -> None:
    steps = JOBS[name]["steps"]
    uses = [str(s.get("uses", "")) for s in steps]
    assert ACTION_REF in uses, f"{name} runs Gradle without {ACTION_REF}"
    checkout = next(i for i, u in enumerate(uses) if u.startswith("actions/checkout@"))
    first_gradle = next(i for i, s in enumerate(steps) if _runs_gradle(s))
    assert checkout < uses.index(ACTION_REF) < first_gradle, name


def test_exactly_one_non_matrix_job_saves_each_scope() -> None:
    uses = list(_cache_uses())
    savers = [(name, job, scope) for name, job, scope, saves in uses if saves]
    for name, job, _ in savers:
        assert "matrix" not in (job.get("strategy") or {}), f"{name}: matrix jobs must not save"
    counts = Counter(scope for _, _, scope in savers)
    assert {s: c for s, c in counts.items() if c != 1} == {}, savers
    assert {scope for _, _, scope, _ in uses} == set(counts), "a restored scope has no saver"


def test_scope_read_by_the_cve_scan_is_saved_fresh() -> None:
    scan = JOBS["android-dependency-check.yml:dependency-check"]["steps"]
    scanned = next(s["with"]["scope"] for s in scan if s.get("uses") == ACTION_REF)
    saver = next(n for n, _, scope, saves in _cache_uses() if saves and scope == scanned)
    step = next(s for s in JOBS[saver]["steps"] if s.get("uses") == ACTION_REF)
    assert step["with"].get("fresh") == "true", f"{saver} would keep upgraded-away jars"


def test_cache_steps_share_paths_and_keys() -> None:
    assert [s["uses"].split("@")[0] for s in CACHE_STEPS] == [
        "actions/cache/restore",
        "actions/cache",
        "actions/cache/restore",
    ]
    for field in ("path", "key"):
        assert len({s["with"][field] for s in CACHE_STEPS}) == 1, f"{field} differs between steps"
    lookup, save, restore = (s["with"]["restore-keys"].splitlines() for s in CACHE_STEPS)
    assert lookup == restore and lookup[0] == save[0]
    # Only the saving step can drop the scope-wide fallback (input `fresh`).
    assert lookup[1:] == ["android-gradle-v2-${{ runner.os }}-${{ inputs.scope }}-"]
    assert save[1:] == [
        "${{ inputs.fresh != 'true' && "
        "format('android-gradle-v2-{0}-{1}-', runner.os, inputs.scope) || '' }}"
    ]
    paths = CACHE_STEPS[0]["with"]["path"].split()
    assert "~/.m2/repository/org/robolectric" in paths
    key = CACHE_STEPS[0]["with"]["key"]
    assert "inputs.scope" in key and "steps.sdk.outputs.levels" in key
    assert [s["with"].get("lookup-only", False) for s in CACHE_STEPS] == [True, False, False]


def test_save_and_restore_conditions_are_complements() -> None:
    lookup, save, restore = CACHE_STEPS
    assert "if" not in lookup
    condition = " ".join(save["if"].split())
    assert " ".join(restore["if"].split()) == f"!({condition})"
    assert condition == (
        "inputs.save == 'true' && (github.ref == 'refs/heads/main' "
        f"|| steps.{lookup['id']}.outputs.cache-matched-key == '')"
    )


def _sdk_levels(cwd: Path, tmp_path: Path) -> str:
    """Run the action's shell the way `shell: bash` does and return its `levels` output."""
    output = tmp_path / "github_output"
    output.write_text("")
    subprocess.run(
        ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", SDK_STEP["run"]],
        cwd=cwd,
        env={"PATH": "/usr/bin:/bin", "GITHUB_OUTPUT": str(output)},
        check=True,
    )
    return output.read_text().strip().removeprefix("levels=")


def test_sdk_levels_match_the_real_tests(tmp_path: Path) -> None:
    entries: list[str] = []
    for source in (ROOT / "android" / "app" / "src" / "test").rglob("*.kt"):
        for found in re.findall(r"\bsdk\s*=\s*\[([^\]]*)\]", source.read_text()):
            entries += [e.strip() for e in found.split(",") if e.strip()]
    assert entries, "no Robolectric SDK levels found"
    assert all(e.isdigit() for e in entries), f"the action only reads numeric levels: {entries}"
    expected = "-".join(map(str, sorted({int(e) for e in entries})))
    assert _sdk_levels(ROOT, tmp_path) == expected


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (None, "none"),
        ("class NoRobolectricTest", "none"),
        ("@Config(sdk = [34, 25, 9])\n@Config(sdk=[25])", "9-25-34"),
        ("@Config(\n    sdk = [\n        34,\n        24,\n    ],\n)", "24-34"),
    ],
)
def test_sdk_levels_on_synthetic_trees(tmp_path: Path, source: str | None, expected: str) -> None:
    if source is not None:
        tests = tmp_path / "android" / "app" / "src" / "test"
        tests.mkdir(parents=True)
        (tests / "ATest.kt").write_text(source)
    assert _sdk_levels(tmp_path, tmp_path) == expected


MIRROR_STEP = next(s for s in STEPS if s.get("name") == "Use the Maven Central mirror")
MIRROR_WORKFLOWS = ("android-ci.yml:", "android-compose-tests.yml:")


def test_only_ci_test_and_build_jobs_use_the_mirror() -> None:
    """The Google Play release keeps downloading from Maven Central (owner decision)."""
    assert ACTION["inputs"]["mirror"]["default"] == "false"
    assert MIRROR_STEP["if"] == "inputs.mirror == 'true'"
    for name, job in JOBS.items():
        for step in job.get("steps") or []:
            if step.get("uses") == ACTION_REF:
                expected = "true" if name.startswith(MIRROR_WORKFLOWS) else "false"
                assert step["with"].get("mirror", "false") == expected, name


def test_mirror_step_installs_the_init_script(tmp_path: Path) -> None:
    subprocess.run(
        ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", MIRROR_STEP["run"]],
        env={
            "PATH": "/usr/bin:/bin",
            "HOME": str(tmp_path),
            "GITHUB_ACTION_PATH": str(ACTION_DIR),
        },
        check=True,
    )
    installed = list((tmp_path / ".gradle" / "init.d").iterdir())
    assert [f.name for f in installed] == [INIT_SCRIPT]
    script = installed[0].read_text()
    # The mirror goes in front of Maven Central, which stays as the fallback.
    mirror = script.index("name = 'MavenCentralMirror'")
    assert mirror < script.index("repositories.add(repository)")
    assert "robolectric.dependency.repo.url" in script


def test_init_script_covers_plugins_and_dependencies() -> None:
    script = (ACTION_DIR / INIT_SCRIPT).read_text()
    assert "addMirror(settings.pluginManagement.repositories)" in script
    assert "addMirror(settings.dependencyResolutionManagement.repositories)" in script
    # Gradle's name for mavenCentral(). Any other name would switch the mirror off silently.
    assert script.count("it.name == 'MavenRepo'") == 1
    assert script.count("repository.name == 'MavenRepo'") == 1


def test_mirror_cannot_reach_the_release_build() -> None:
    """Caching ~/.gradle/init.d, or installing the script elsewhere, would do that."""
    for step in CACHE_STEPS:
        assert step["with"]["path"].split() == [
            "~/.gradle/caches/modules-2",
            "~/.gradle/wrapper",
            "~/.m2/repository/org/robolectric",
        ]
    for path in WORKFLOWS:
        text = path.read_text()
        assert INIT_SCRIPT not in text and "init.d" not in text, path.name
