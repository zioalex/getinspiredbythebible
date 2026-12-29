---
id: BITB-537
status: todo
priority: P2
kind: chore
size: S
created: 2026-12-29
depends_on: [BITB-504]
---

# BITB-537: Dependabot Python Updates Always Fail, Because the Sandbox Image Copy Is Not Updated

**Prompted by:** the pipeline check of 2026-12-29 (PRs #1536 and #1541 are red).

## Problem

BITB-504 keeps byte-identical copies of `api/requirements.txt` and `api/requirements-dev.txt` in
`k8s/openshell/image/`, and `test_copy_is_byte_identical` (`api/tests/test_openshell_image_inputs.py`)
fails when they differ. Dependabot changes only the file in `api/`, so `Backend API Tests` fails on
every Python update it opens until someone copies the file onto its branch. Security updates are held
up in the same way.

On #1536 (fastapi 0.168.4) and #1541 (python-multipart 0.0.37) it is the only failing test.

## Options

1. A workflow that updates the copies on Dependabot's pull requests. Its push must start CI, so it
   needs a token other than `GITHUB_TOKEN`, as `auto-update-prs.yml` does.
2. Build the image from the originals (a wider build context), so there are no copies to keep in step.
3. Let Dependabot update both folders in one pull request (`directories` with a group). Whether it
   then always keeps the two files byte-identical has not been checked.

## Acceptance criteria

- [ ] A Dependabot Python update goes green without a manual commit.
- [ ] A difference between the image inputs and `api/` still fails CI on other pull requests.
- [ ] `k8s/openshell/README.md` and `AGENTS.md` describe the new way.

## Workaround until then

On the Dependabot branch: `cp api/requirements.txt k8s/openshell/image/requirements.txt`, commit, push.
