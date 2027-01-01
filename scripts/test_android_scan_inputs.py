"""The Android CVE scan must not pass without the release libraries (BITB-530).

The Gradle tests run the real init script on a stub project without the Android Gradle Plugin.
They are skipped where `gradle` is not installed, but not on CI.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import zipfile
from pathlib import Path

import check_android_scan_inputs as check
import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
INIT_SCRIPT = ROOT / "scripts" / "android_release_libraries.init.gradle"
WORKFLOW = ROOT / ".github" / "workflows" / "android-dependency-check.yml"
STEPS = yaml.safe_load(WORKFLOW.read_text())["jobs"]["dependency-check"]["steps"]


def _jar(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as jar:
        jar.writestr("a.txt", "a")
    return path


def _run(tmp_path: Path, listed: list[Path], minimum: int = 2) -> int:
    (tmp_path / "list.txt").write_text("".join(f"{p}\n" for p in listed))
    return check.main(
        [
            "--list",
            str(tmp_path / "list.txt"),
            "--scan-dir",
            str(tmp_path / "cache"),
            "--minimum",
            str(minimum),
        ]
    )


def test_enough_good_files_pass(tmp_path: Path) -> None:
    libraries = [_jar(tmp_path / "cache" / "a.jar"), _jar(tmp_path / "cache" / "b.aar")]
    assert _run(tmp_path, libraries) == 0


def test_unrelated_cached_jars_do_not_count(tmp_path: Path) -> None:
    for number in range(20):
        _jar(tmp_path / "cache" / f"other{number}.jar")
    assert _run(tmp_path, [_jar(tmp_path / "cache" / "a.jar")]) == 1
    assert _run(tmp_path, []) == 1


def test_the_same_file_twice_counts_once(tmp_path: Path) -> None:
    library = _jar(tmp_path / "cache" / "a.jar")
    assert _run(tmp_path, [library, library]) == 1


@pytest.mark.parametrize("bad", ["missing", "empty", "outside", "not-a-library"])
def test_one_bad_file_fails(tmp_path: Path, bad: str) -> None:
    libraries = [_jar(tmp_path / "cache" / "a.jar"), _jar(tmp_path / "cache" / "b.jar")]
    extra = tmp_path / "cache" / "c.jar"
    if bad == "empty":
        extra.touch()
    elif bad == "outside":
        extra = _jar(tmp_path / "elsewhere" / "c.jar")
    elif bad == "not-a-library":
        extra = tmp_path / "cache" / "c.pom"
        extra.write_text("<project/>")
    assert _run(tmp_path, [*libraries, extra]) == 1


def test_a_missing_list_fails(tmp_path: Path) -> None:
    assert check.main(["--list", str(tmp_path / "none"), "--scan-dir", str(tmp_path)]) == 1


# --- the init script ---------------------------------------------------------------------------


def _publish(repo: Path, name: str, with_jar: bool = True) -> None:
    folder = repo / "org" / "example" / name / "1.0"
    folder.mkdir(parents=True)
    (folder / f"{name}-1.0.pom").write_text(
        "<project><modelVersion>4.0.0</modelVersion><groupId>org.example</groupId>"
        f"<artifactId>{name}</artifactId><version>1.0</version></project>"
    )
    if with_jar:
        _jar(folder / f"{name}-1.0.jar")


def _gradle(
    tmp_path: Path, runtime: str, desugaring: bool = True
) -> tuple[subprocess.CompletedProcess[str], Path]:
    gradle = shutil.which("gradle")
    if gradle is None:
        if os.environ.get("CI"):
            pytest.fail("gradle is not on PATH")
        pytest.skip("gradle is not installed")
    repo = tmp_path / "repo"
    _publish(repo, "runtime")
    _publish(repo, "desugar")
    _publish(repo, "nojar", with_jar=False)
    project = tmp_path / "project"
    (project / "app").mkdir(parents=True)
    (project / "settings.gradle").write_text("rootProject.name = 'stub'\ninclude ':app'\n")
    (project / "gradle.properties").write_text("org.gradle.configuration-cache=true\n")
    declared = "coreLibraryDesugaring 'org.example:desugar:1.0'" if desugaring else ""
    configurations = "releaseRuntimeClasspath\n"
    if desugaring:
        # Not resolvable, the harder of the two cases the init script handles.
        configurations += "coreLibraryDesugaring { canBeResolved = false }\n"
    (project / "app" / "build.gradle").write_text(
        f"repositories {{ maven {{ url = '{repo.as_uri()}' }} }}\n"
        f"configurations {{\n{configurations}}}\n"
        f"dependencies {{\n releaseRuntimeClasspath 'org.example:{runtime}:1.0'\n {declared}\n}}\n"
    )
    result = subprocess.run(
        [gradle, "-I", str(INIT_SCRIPT), ":app:listReleaseLibraries", "--offline", "--no-daemon"],
        cwd=project,
        env={**os.environ, "GRADLE_USER_HOME": str(tmp_path / "gradle-home")},
        capture_output=True,
        text=True,
        timeout=600,
    )
    return result, project / "app" / "build" / "reports" / "release-libraries.txt"


def test_gradle_lists_the_release_libraries(tmp_path: Path) -> None:
    result, listed = _gradle(tmp_path, "runtime")
    assert result.returncode == 0, result.stdout + result.stderr
    names = sorted(Path(line).name for line in listed.read_text().split())
    assert names == ["desugar-1.0.jar", "runtime-1.0.jar"]


@pytest.mark.parametrize(
    ("runtime", "desugaring"), [("unknown", True), ("nojar", True), ("runtime", False)]
)
def test_gradle_fails_when_something_cannot_be_resolved(
    tmp_path: Path, runtime: str, desugaring: bool
) -> None:
    result, listed = _gradle(tmp_path, runtime, desugaring)
    assert result.returncode != 0, result.stdout
    assert not listed.exists()


# --- the workflow ------------------------------------------------------------------------------


def _step(text: str) -> tuple[int, dict]:
    matches = [(i, s) for i, s in enumerate(STEPS) if text in str(s.get("run", ""))]
    assert len(matches) == 1, f"exactly one step must run {text!r}"
    return matches[0]


def test_download_and_check_run_before_the_scan() -> None:
    download, gradle = _step(":app:listReleaseLibraries")
    verify, checker = _step("check_android_scan_inputs.py")
    scan, _ = _step("dependency-check.sh")
    assert download < verify < scan
    # The build tools (KSP, Kotlin compiler) are scanned too, so they must be downloaded.
    assert "assembleDebug" in gradle["run"]
    assert INIT_SCRIPT.name in gradle["run"]
    for step in (gradle, checker):
        assert not {"if", "continue-on-error"} & set(step)
        assert "||" not in step["run"]


def test_the_checked_directory_is_the_scanned_one() -> None:
    def directory(step: str, flag: str) -> str:
        words = _step(step)[1]["run"].split()
        return words[words.index(flag) + 1].strip('"').replace("${HOME}", "$HOME").rstrip("/")

    assert directory("check_android_scan_inputs.py", "--scan-dir") == directory(
        "dependency-check.sh", "--scan"
    )


@pytest.mark.parametrize(("code", "expected"), [("", 1), ("0", 0), ("15", 15)])
def test_the_job_fails_when_the_scan_did_not_run(code: str, expected: int) -> None:
    script = STEPS[-1]["run"].replace("${{ steps.owasp.outputs.owasp_exit }}", code)
    assert subprocess.run(["bash", "-e", "-c", script]).returncode == expected
