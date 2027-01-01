---
id: BITB-550
status: done
priority: P1
kind: fix
milestone: R2
size: S
created: 2026-12-29
prs: [1563]
depends_on: []
---

# BITB-550: The iPhone App Does Not Show The Cited Verses Under An Answer

## Problem

Owner report (2026-12-29): at the end of an answer the iPhone app shows only the suggestion chips. Android and the
web show a card with the text of each cited verse under the answer.

## Fix

A card per cited verse (the server's `resolved_verses`) with reference, translation and text; tapping it opens the
chapter at that verse.

## Acceptance criteria

- [x] A finished answer shows each cited verse once, none while streaming or on an error (unit test of the rule).
