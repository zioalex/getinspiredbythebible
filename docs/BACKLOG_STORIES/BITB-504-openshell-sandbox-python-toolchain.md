---
id: BITB-504
status: in-progress
priority: P2
kind: chore
size: M
created: 2026-12-26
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

## Acceptance criteria

- [ ] In the image, `python3 --version` reports 3.14.x for UID 1000 and `python3 -m venv` works.
- [ ] Without network, `make venv` followed by the dependency installs of `make setup-dev`
      succeeds from the image alone.
- [ ] Without network, `pytest --version`, `ruff --version`, `black --version`, `mypy --version`,
      `bandit --version` and `pre-commit --version` run from that virtualenv.
- [ ] Without network, a database-free selection of the real backend tests passes in the image;
      the image workflow's smoke test mounts the checkout and runs it.
- [ ] Without network, the Python-based pre-commit hooks run, and the README lists any hook that
      still needs the network.
- [ ] `openshell-image.yml` also triggers on `api/requirements.txt`, `api/requirements-dev.txt`
      and `.pre-commit-config.yaml`, and its `--network none` smoke test proves the criteria above.
- [ ] The image workflow's build and smoke test is green on the PR, and hadolint passes on the
      Dockerfile.
- [ ] The "Sandbox image" section of `k8s/openshell/README.md` and the "When a suite can't run in
      the sandbox" paragraph of `AGENTS.md` describe the sandbox workflow: backend unit tests and
      the Python checks run locally; database, frontend, Android and iOS suites stay in CI.
- Owner step: start the sandbox on the image tag the workflow publishes after the merge (set
      `OPENSHELL_IMAGE` for `opencode.sh`, or update the default tag in a follow-up PR), then
      confirm in a new session that `python3 --version` reports 3.14.

## Out of scope

- A local PostgreSQL with pgvector; database-backed tests stay in CI.
- The frontend, Android and iOS test suites: they need the npm registry, Gradle downloads or
  macOS.
- Opening package-registry egress from the sandbox.
- Changing the Makefile or the requirements files.

## Notes

- Baked dependencies go stale when a pull request changes the dependency inputs, until the image
  is rebuilt. The path triggers above rebuild it, and CI remains the final gate.
- This sandbox has no Docker, so the image is built only by its workflow: the smoke test is the
  proof.
