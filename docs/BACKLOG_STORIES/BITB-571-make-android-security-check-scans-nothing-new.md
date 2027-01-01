---
id: BITB-571
status: todo
priority: P3
kind: chore
size: XS
created: 2027-01-01
depends_on: [BITB-530]
---

# BITB-571: `make android-security-check` Can Pass Without the App's Libraries

**Prompted by:** BITB-530.

## Problem

`make android-security-check` runs `./gradlew :app:dependencies`, which downloads no jars, and then scans
`~/.gradle/caches/modules-2/files-2.1/`. On a machine with no earlier Android build it finds almost nothing and
reports success. BITB-530 fixed this for the nightly workflow only.

## Acceptance criteria

- [ ] The target downloads and checks the release libraries the way `android-dependency-check.yml` does
- [ ] `scripts/test_make_targets.py` covers the new commands
