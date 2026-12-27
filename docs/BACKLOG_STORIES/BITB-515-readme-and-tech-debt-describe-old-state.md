---
id: BITB-515
status: todo
priority: P3
kind: chore
size: S
created: 2026-12-27
prs: [1528]
---

# BITB-515: README and Technical Debt Notes Describe an Older State of the Project

**Prompted by:** an external (DeepWiki) improvement analysis, checked against the code on
2026-12-27, repeated several claims from these two files that are no longer true.

## Problem

| Document says | The code says |
|---|---|
| Only Ollama can generate embeddings (README, Deployment) | `providers/factory.py` also has `azure_openai`, which `deployment/main.tf` configures |
| ESLint 9 migration is planned (`TECHNICAL_DEBT.md`) | `eslint ^9`, `eslint.config.mjs` |
| E2E tests are missing (both files) | `frontend/e2e/`, `frontend-e2e.yml`, `api/tests/e2e/` |
| Native mobile app not built (README, "React Native") | native apps in `android/` and `ios/` |
| One Bible translation; UI in three languages | 13 codes in `translation_registry.py`; 11 UI languages |
| No saved conversations | web keeps history in the browser (`conversationStore.ts`), Android locally |
| Tests use real Ollama settings, mocking needed | to verify: backend CI sets Ollama variables but starts no Ollama service |

## Acceptance criteria

- [ ] README Deployment and Roadmap sections match the code
- [ ] `docs/TECHNICAL_DEBT.md` entries are marked done, corrected or removed
- [ ] The "Mock Ollama in tests" item is checked and closed, or restated with the test that needs it
- [ ] Owner step: for the README ideas that have no story (user accounts, reading plans, audio
      Bible, community features), decide which to drop and which to file as `icebox` stories

## Out of scope

Building any of those features.
