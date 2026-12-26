"""BITB-504: the OpenShell sandbox image's baked-in toolchain stays in step with the repository.

The image build context (k8s/openshell/image) cannot see the repository, so the dependency inputs
it bakes in are copies. The sandbox runs checks against the repository's real files, so a copy
that drifts means an offline toolchain that no longer matches. These tests fail the pull request
that changes an original without updating its copy (they run in the backend job on every change
under api/; a change to only the root files below is caught by the next such pull request).
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
IMAGE = ROOT / "k8s" / "openshell" / "image"

# copy in the image build context -> original in the repository
COPIES = {
    "requirements.txt": "api/requirements.txt",
    "requirements-dev.txt": "api/requirements-dev.txt",
    "pre-commit-config.yaml": ".pre-commit-config.yaml",
}


@pytest.mark.parametrize("copy,original", sorted(COPIES.items()))
def test_copy_is_byte_identical(copy, original):
    assert (IMAGE / copy).read_bytes() == (ROOT / original).read_bytes(), (
        f"k8s/openshell/image/{copy} differs from {original}: "
        f"run `cp {original} k8s/openshell/image/{copy}` (the image is rebuilt from the copy)"
    )


def _makefile_tools() -> set[str]:
    """The tools `make setup-dev` installs unpinned, plus pre-commit from `make install-hooks`."""
    makefile = (ROOT / "Makefile").read_text()
    tools = set()
    for line in makefile.splitlines():
        match = re.match(r"\s*@\$\(PIP\) install -q ([a-z][^\n]*)$", line)
        if match:
            tools |= set(match.group(1).split())
    return tools


def test_dev_tools_match_the_makefile():
    baked = {
        line.strip()
        for line in (IMAGE / "dev-tools.txt").read_text().splitlines()
        if line.strip() and not line.startswith("#")
    }
    assert "pre-commit" in baked
    assert _makefile_tools() == baked, (
        "k8s/openshell/image/dev-tools.txt must list what `make setup-dev` and "
        "`make install-hooks` pip install unpinned"
    )


def test_every_input_is_copied_by_the_dockerfile():
    dockerfile = (IMAGE / "Dockerfile").read_text()
    inputs = {p.name for p in IMAGE.iterdir() if p.is_file() and p.name != "Dockerfile"}
    assert inputs == set(COPIES) | {"dev-tools.txt"}, "an unexpected file in the image context"
    for name in inputs:
        assert re.search(rf"^COPY\b.*\b{re.escape(name)}\b", dockerfile, re.M), name


def test_dockerfile_python_matches_the_project():
    dockerfile = (IMAGE / "Dockerfile").read_text()
    wanted = (ROOT / ".python-version").read_text().strip()
    match = re.search(r"^ARG PYTHON_VERSION=(\S+)$", dockerfile, re.M)
    assert match, "the Dockerfile must pin PYTHON_VERSION"
    assert match.group(1).startswith(wanted + "."), (match.group(1), wanted)
    # Debian bookworm's python3 (3.11) must not come back through apt and shadow 3.14.
    assert "python3" not in _apt_block(dockerfile)


def _apt_block(dockerfile: str) -> str:
    match = re.search(r"apt-get install.*?(?=\n\n|\nRUN|\nENV)", dockerfile, re.S)
    assert match
    return match.group(0)
