"""Guards for the Android Gradle cache (BITB-492). Offline, PyYAML and bash only.

With setup-java `cache: gradle` every job shared one key, the first job to finish saved it, and the
other jobs' libraries were downloaded on every run until Maven Central answered 429. The composite
action android-gradle-cache gives each kind of job its own scope with exactly one saver.
"""

from __future__ import annotations

import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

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
VERIFICATION_LIST = ROOT / "android" / "gradle" / "verification-metadata.xml"
VERIFICATION_NS = "{https://schema.gradle.org/dependency-verification}"
REFRESH_WORKFLOW = "android-verification.yml"
# Every way of switching Gradle's dependency verification off or making it only warn.
VERIFICATION_OFF = re.compile(
    r"dependency\.verification|dependencyverification|--dependency-verification", re.IGNORECASE
)
# -F (verification mode) and -M (rewrite the list), with whatever value, where Gradle is run.
GRADLE_RUN = re.compile(r"\bgradlew?\b")
GRADLE_FLAG = re.compile(r"(?<![\w-])-[FM]")
WRITE_FLAG = re.compile(r"--write-verification-metadata", re.IGNORECASE)


def test_every_job_uses_the_mirror(tmp_path: Path) -> None:
    """The release too (BITB-493): every library is checked, wherever it came from."""
    assert "mirror" not in ACTION["inputs"]
    assert "if" not in MIRROR_STEP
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


def test_the_mirror_requires_an_enforced_checksum_list() -> None:
    """Gradle enforces the list whenever the file exists, unless its settings are hollow."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import android_verification as av

    # Pinned here as well, so that changing HEADER alone does not weaken the release.
    assert "<verify-metadata>true</verify-metadata>" in av.HEADER
    assert av.HEADER.count("<trust ") == 1
    assert '<trust file=".*-(sources|javadoc)[.]jar" regex="true"/>' in av.HEADER
    # Refuses any other settings, and any entry without exactly one sha256: Gradle treats a second
    # checksum like `also-trust`, and is content with an md5 alone.
    for artifact, element in av.read_metadata(VERIFICATION_LIST).artifacts.items():
        av.listed_sha256(artifact, element)


def test_the_committed_list_is_filled() -> None:
    root = ElementTree.fromstring(VERIFICATION_LIST.read_text())
    artifacts = {
        (component.get("name"), artifact.get("name"))
        for component in root.iter(f"{VERIFICATION_NS}component")
        for artifact in component
    }
    hint = (
        "android/gradle/verification-metadata.xml is not filled yet: every Android build fails "
        "until the workflow android-verification.yml has committed it (BITB-493)"
    )
    assert artifacts, hint
    aapt2 = [file for name, file in artifacts if name == "aapt2"]
    for system in ("linux", "osx", "windows"):
        assert any(f.endswith(f"-{system}.jar") for f in aapt2), f"no aapt2 for {system}: {hint}"


def _logical_lines(text: str) -> list[str]:
    """Lines with their continuations (shell backslash, open call or argument list) joined."""
    return re.sub(r"\\\n|(?<=[(,])[ \t]*\n", " ", text).splitlines()


def _yaml_strings(node: object) -> list[str]:
    """Folded scalars (`run: >-`) are one command although written on several lines."""
    if isinstance(node, str):
        return [node]
    children = node.values() if isinstance(node, dict) else node if isinstance(node, list) else []
    return [text for child in children for text in _yaml_strings(child)]


def _switches_off(text: str, is_yaml: bool = False) -> bool:
    texts = [text, *(_yaml_strings(yaml.safe_load(text)) if is_yaml else [])]
    return any(VERIFICATION_OFF.search(t) for t in texts) or any(
        GRADLE_RUN.search(line) and GRADLE_FLAG.search(line)
        for t in texts
        for line in _logical_lines(t)
    )


SCANNED = {".yml", ".yaml", ".gradle", ".sh"}
BINARY = {".png", ".jpg", ".webp", ".jar", ".keystore", ".jks", ".ttf", ".otf", ".md"}


def _build_files() -> list[Path]:
    android = [
        path
        for path in (ROOT / "android").rglob("*")
        if path.is_file()
        and path.suffix not in BINARY
        and path.name not in {"gradlew", "gradlew.bat", VERIFICATION_LIST.name}
        and not {"build", ".gradle"} & set(path.relative_to(ROOT).parts)
    ]
    github = [p for p in (ROOT / ".github").rglob("*") if p.suffix in SCANNED]
    init_scripts = list((ROOT / "scripts").glob("*.gradle"))
    return [*android, *github, *init_scripts, ROOT / "Makefile"]


def test_nothing_switches_verification_off() -> None:
    files = _build_files()
    assert ROOT / "android" / "gradle.properties" in files
    assert ROOT / "android" / "fastlane" / "Fastfile" in files
    offenders = [
        str(path.relative_to(ROOT))
        for path in files
        if _switches_off(path.read_text(errors="replace"), path.suffix in {".yml", ".yaml"})
    ]
    assert not offenders, offenders
    # Gradle's own start script has shell flags like -M, so only the property is searched there.
    assert not VERIFICATION_OFF.search((ROOT / "android" / "gradlew").read_text())


def test_only_the_refresh_touches_the_checksum_list() -> None:
    """Without the file Gradle checks nothing, so no other build file may even name it."""
    scripts = [*(ROOT / "scripts").glob("*.sh"), *(ROOT / "android").glob("gradlew*")]
    named = {
        path.name
        for path in [*_build_files(), *scripts]
        if "verification-metadata" in path.read_text(errors="replace")
    }
    allowed = {REFRESH_WORKFLOW, "android-ci.yml", "action.yml", INIT_SCRIPT}
    assert named <= allowed, named - allowed
    for path in scripts:
        text = path.read_text(errors="replace")
        # The start scripts have shell flags of their own, so -F and -M are not searched there.
        off = VERIFICATION_OFF.search(text) if path.suffix != ".sh" else _switches_off(text)
        assert not off, path.name


@pytest.mark.parametrize(
    "text",
    [
        "./gradlew build -M sha256",
        "./gradlew build -Msha256",
        "./gradlew build -F OFF",
        "./gradlew build -F  off",
        "./gradlew build -F 'off'",
        './gradlew build -F "$MODE"',
        "./gradlew build -Foff",
        "gradle build -F=lenient",
        "./gradlew build \\\n  --no-daemon \\\n  -F off",
        'gradle(task: "bundle",\n  flags: "-F lenient")',
        "startParameter.dependencyVerificationMode = DependencyVerificationMode.OFF",
        "resolutionStrategy.disableDependencyVerification()",
        "resolutionStrategy { enableDependencyVerification(); deactivateDependencyVerification() }",
        "./gradlew build -Dorg.gradle.dependency.verification=off",
        "org.gradle.dependency.verification=off",
        "ORG.GRADLE.DEPENDENCY.VERIFICATION=lenient",
        "./gradlew build --dependency-verification off",
    ],
)
def test_switching_verification_off_is_recognised(text: str) -> None:
    assert _switches_off(text)


def test_folded_yaml_command_is_one_line() -> None:
    assert _switches_off("run: >-\n  ./gradlew build\n  -F off\n", is_yaml=True)


@pytest.mark.parametrize(
    "text",
    [
        "./gradlew assembleDebug -PfrontendUrl=https://example.org",
        'curl -F file=@report.xml "$URL"',
        '<verification-metadata xmlns="https://schema.gradle.org/dependency-verification">',
    ],
)
def test_ordinary_commands_are_not_flagged(text: str) -> None:
    assert not _switches_off(text)


def test_only_the_generate_job_writes_the_list() -> None:
    writers = {
        str(path.relative_to(ROOT)): len(WRITE_FLAG.findall(path.read_text(errors="replace")))
        for path in _build_files()
        if WRITE_FLAG.search(path.read_text(errors="replace"))
    }
    assert writers == {f".github/workflows/{REFRESH_WORKFLOW}": 1}
    runs = "\n".join(s.get("run", "") for s in JOBS[f"{REFRESH_WORKFLOW}:generate"]["steps"])
    assert "--write-verification-metadata sha256 " in runs


def test_cache_holds_only_downloads() -> None:
    """Caching ~/.gradle/init.d would carry build logic from one job into the next."""
    for step in CACHE_STEPS:
        assert step["with"]["path"].split() == [
            "~/.gradle/caches/modules-2",
            "~/.gradle/wrapper",
            "~/.m2/repository/org/robolectric",
        ]
