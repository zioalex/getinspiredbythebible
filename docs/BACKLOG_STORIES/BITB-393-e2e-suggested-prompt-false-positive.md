---
id: BITB-393
status: in-review
priority: P1
kind: chore
size: XS
created: 2026-12-08
prs: []
---

# BITB-393: Post-Deploy E2E Test Checked a Class the Prompt Buttons Never Server-Render

## Bug report

The `Deploy main` run for 229718d (run 47926128327) failed its post-deploy E2E step on one test:
`TestTurnstileReadyState::test_suggested_prompt_button_styles_present` —
`Expected suggested prompt button CSS class 'text-left' not found in HTML`.

## Root cause

- The test asserted that `text-left` appears in the `/en` HTML, believing it came from the
  suggested-prompt buttons. Those buttons are **never** server-rendered: the four prompts are a random
  pick from 100, chosen in a client-side effect in `ChatIsland.tsx` (since #372), so the server renders
  the prompt grid empty. The assertion was only ever satisfied by the Google Play card below the grid.
- BITB-300 (#1301) intentionally replaced every physical `text-left` with the logical `text-start` so
  the layout mirrors in RTL locales, which removed the last `text-left` from the page.
- Deploys between #1301 and 229718d skipped `build-frontend`, so production kept the old HTML; the
  229718d deploy was the first to ship the new frontend and the test went red. The production frontend
  itself is correct.

## Fix

- Replace the false-positive test with `test_suggested_prompt_grid_present` (the empty grid container
  is what the server really renders) and `test_welcome_uses_logical_text_alignment[en, ar]` (no
  `text-left`/`text-right` class token, `text-start` present) — a guard for the BITB-300 RTL change.
- Correct the `TestTurnstileReadyState` docstrings: the prompt texts ship in the next-intl messages
  payload, not as rendered buttons.

## Acceptance criteria

- [x] `pytest tests/e2e/ -m e2e` passes against production (39 passed, 2026-12-08).
- [x] The RTL guard fails when a `text-left` class is put back on the page (checked on the saved `/ar`
      HTML).
- [ ] The next `Deploy main` run's E2E step is green.
