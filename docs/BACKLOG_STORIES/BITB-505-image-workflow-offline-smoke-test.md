---
id: BITB-505
status: todo
priority: P3
kind: chore
size: XS
created: 2026-12-26
---

# BITB-505: Prove the sandbox image's offline toolchain from the image workflow

## Problem

The smoke test in `.github/workflows/openshell-image.yml` runs the image without network but only
prints tool versions, and the image build cannot see the repository. BITB-504 therefore proves
the Python toolchain at image build time with copies of the dependency inputs, and the proof
against the real repository files happens in the first sandbox that runs the new image.

A sandbox cannot make this change: the bot account's token has no `workflow` scope, so GitHub
refuses a push that changes `.github/workflows/` (see the fork sync notes in
`k8s/openshell/README.md`). This is an owner change.

## Acceptance criteria

- [ ] The workflow's smoke test mounts the checked-out repository read-only into the container,
      runs as UID 1000 with `--network none`, and copies what it needs to a writable directory.
- [ ] It creates a virtualenv with `make venv`, installs what `make setup-dev` installs from the
      image alone, and runs a database-free selection of the backend tests from `api/`.
- [ ] It runs one Python-based pre-commit hook without network.
- [ ] The job fails when the image loses an offline capability it had before.

## Out of scope

- Changing the image itself (BITB-504).
