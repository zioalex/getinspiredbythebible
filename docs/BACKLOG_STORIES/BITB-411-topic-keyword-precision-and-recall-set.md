---
id: BITB-411
status: todo
priority: P2
kind: fix
size: M
created: 2026-12-10
depends_on: [BITB-405]
---

# BITB-411: Topic Keywords — a Labelled Precision/Recall Set, Idioms and Missed Phrasings

**Follow-up of BITB-405.** Its verifier probed the final `suffering` keywords with 63 questions
that should not be tagged and 70 that should. After three rounds, 15 false positives and 8 misses
remain. None is a word collision that would tag a large share of Bible verses, but they are real.

## Remaining false positives (query side)

- Idioms: "pain in the neck", "took great pains", "growing pains", "che dolore!" / "mal di testa",
  "dolor de cabeza", "dor de cabeça", "Que dor!" (the last four also tag `grief`, which predates
  BITB-405), "Trübsal blasen", "Ich bin das leid" (fed up).
- German `leidet` matches "Er leidet an Leidenschaft für Fußball"; Spanish "sufre de alergias".
- KJV "suffer" means "permit" in about half of its 159 KJV verses ("suffer the little
  children"), so the corpus side over-tags English verses with `suffering`.

## Remaining misses

"Why do bad things happen to good people?", "Why did God let my mother die?", "I'm going through
a hard time", "verses about trials", "Sono in un periodo di prova", "Estoy pasando por un momento
difícil", "Padezco una enfermedad", Arabic "ألمي كبير" (bare `ألمي` sits inside `عالمي`).

## Approach

1. Commit the probe as a labelled fixture (per topic, per language: should-tag / must-not-tag
   questions) with a test that reports precision and recall per topic and fails below a floor.
   This makes the numbers reproducible (AGENTS.md, Reproducible Repo Analyses), instead of an
   ad-hoc scratch script.
2. Fix the cases above with phrases, or with a per-topic exclusion list for idioms.
3. Decide how to handle KJV "suffer" = "permit" on the corpus side (e.g. a corpus denylist entry for
   archaic `suffer` in KJV only).
4. Extend the fixture to the other 13 topics, sampled per language.

## Acceptance criteria

- [ ] Labelled fixture and precision/recall test committed, covering the 7 keyword languages
- [ ] The listed false positives and misses fixed, or documented as accepted in the fixture
- [ ] KJV "suffer" handling decided and implemented
