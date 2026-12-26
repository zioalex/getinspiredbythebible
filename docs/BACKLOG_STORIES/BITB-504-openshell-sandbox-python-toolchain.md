---
id: BITB-504
status: in-review
priority: P2
kind: chore
size: M
created: 2026-12-26
prs: [1516, 1518]
follow_ups: [BITB-505]
---

# BITB-504: Bake Python 3.14 and the backend toolchain into the OpenShell sandbox image

## Problem

The OpenShell sandbox image (`k8s/openshell/image/Dockerfile`) takes its Python from the
`node:22-bookworm-slim` base image plus Debian bookworm's `python3` package, which is 3.11. The
repository needs 3.14 (`.python-version`, `api/pyproject.toml`). A running sandbox cannot fix this
itself: it runs as UID 1000 without sudo, and its network policy denies PyPI and the npm registry
(verified 2026-12-26: `pip` fails with `[Errno 13] Permission denied`, and no other Python is on
disk). Every agent session can therefore edit and push, but backend unit tests, lint, type checks
and pre-commit only run in CI.

## Requirements

- Python 3.14 is in the image, and `python3` on the sandbox user's `PATH` resolves to it, so that
  `make venv` and `make setup-dev` build a virtualenv the project can use (the failure described in
  BITB-350).
- The backend development dependencies are available without network access: everything
  `api/requirements-dev.txt` pulls in, the tools `make setup-dev` installs unpinned (ruff, black,
  mypy, bandit, isort, safety, detect-secrets) and `pre-commit`.
- Creating the environment and running the Python checks in a sandbox needs no network.
- The image is rebuilt when its dependency inputs change.
- `k8s/openshell/README.md` and `AGENTS.md` say what runs in a sandbox and what stays in CI.

## Constraints

- The bot account's token has no `workflow` scope, so a sandbox cannot push changes under
  `.github/workflows/` (see the fork sync notes in `k8s/openshell/README.md`). The image build
  context (`k8s/openshell/image`) and the image workflow stay as they are; a stronger smoke test in
  the workflow is BITB-505, an owner change.
- The image is built only by its workflow: the sandbox has no Docker, so the workflow's build is
  the proof available before the sandbox runs the new image.

## Acceptance criteria

- [ ] In the image, `python3 --version` reports 3.14.x for UID 1000 and `python3 -m venv` works.
- [ ] The image build proves the offline toolchain as UID 1000: a fresh virtualenv installs
      `api/requirements-dev.txt` and the tools `make setup-dev` installs, using only the image's
      package store, and `pytest`, `ruff`, `black`, `mypy`, `bandit` and `pre-commit` report their
      versions.
- [ ] Without network, the Python-based pre-commit hooks run from the image (their environments
      are prepared at build time), and the README lists any hook that still needs the network.
- [ ] The dependency inputs the build needs are byte-identical copies under
      `k8s/openshell/image/`, and a test that CI already runs fails when a copy differs from the
      original in `api/` or at the repository root. Updating a copy rebuilds the image through
      the workflow's existing path filter.
- [ ] The image workflow's build and smoke test is green on the PR, and hadolint passes on the
      Dockerfile.
- [ ] The "Sandbox image" section of `k8s/openshell/README.md` and the "When a suite can't run in
      the sandbox" paragraph of `AGENTS.md` describe the sandbox workflow: backend unit tests and
      the Python checks run locally; database, frontend, Android and iOS suites stay in CI.
- Owner step: start the sandbox on the image tag the workflow publishes after the merge (set
      `OPENSHELL_IMAGE` for `opencode.sh`, or update the default tag in a follow-up PR).
- [ ] In a sandbox on the new image, `make venv` and the dependency installs of `make setup-dev`
      succeed without network, and a database-free selection of the backend tests passes. This is
      checked in a new session after the owner step; it cannot run at build time because the
      repository is not in the build context.

## Out of scope

- A local PostgreSQL with pgvector; database-backed tests stay in CI.
- The frontend, Android and iOS test suites: they need the npm registry, Gradle downloads or
  macOS.
- Opening package-registry egress from the sandbox.
- Changing the Makefile or the requirements files.

## Notes

- Design (2026-12-26): Python 3.14.6 is a python-build-standalone build installed with `uv`
  (checksummed, removed again after the install) because Debian bookworm has no 3.14. The wheelhouse
  is `pip download --only-binary` for the requirement files plus `dev-tools.txt`; all 139 downloaded files
  were cp314-compatible wheels on 2026-12-26. Hook environments come from `pre-commit install-hooks`
  against the copied config. The guard test is in `api/tests/` because only the backend job runs for
  a change to `api/requirements*.txt`; a change to only the root `.pre-commit-config.yaml` or the
  Makefile's tool list does not trigger it until the next backend run.
- Sandbox constraints (found in the verify pass, read from OpenShell v0.1.14 source, not run live):
  the default filesystem policy leaves only `/usr`, `/lib`, `/bin`, `/etc`, `/tmp` and `/sandbox`
  accessible, and `sandbox exec` clears the image environment. So all artifacts live under
  `/usr/local`, pip is configured in `/etc/pip.conf`, and `~/.cache/pre-commit` links to the root-owned
  hook cache. Open: whether `/sandbox` content from the image survives at runtime (the link lives
  there); if not, set `PRE_COMMIT_HOME` for the session. The bandit pre-commit hook moved from 1.7.6
  to 1.9.4 because 1.7.6 fails on Python 3.14.
- Checked without Docker (none in the sandbox): the same steps with `uv`, `pip download`, offline
  venv installs and an offline `pre-commit run` in a scratch directory, and hadolint 2.12.0 on the
  Dockerfile. The image build itself is first run by CI.

- Baked dependencies go stale when a pull request changes the dependency inputs without updating
  the copies under `k8s/openshell/image/`; the guard test fails CI until the copy is updated, and
  CI remains the final gate.
