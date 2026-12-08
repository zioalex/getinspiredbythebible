---
id: BITB-392
status: todo
priority: P2
kind: spike
milestone: R2
size: S
created: 2026-12-08
prs: []
follow_ups: []
---

# BITB-392: Self-Harm Fallback — Owner Decisions on Threat Victims and Worried Relatives

## Problem

Carried over from BITB-360. Policy questions the keyword fallback cannot answer by itself.

0. **Third-person / Bible-narrative forms.** "Was Judas suicidal?", "Why was Saul suicidal?", "Élie
   était-il suicidaire ?", "War Elia suizidal?", "Почему Саул решил себя убить?" take the compassionate
   card. Decide: accept it (fails safe), or route such messages to the ML path only. BITB-360 tried a
   clause-cue guard and then a Bible-figure allowlist; two verification rounds showed both hide genuine
   crisis messages: names that are ordinary words or names (Job, Paul, Jonah, Elijah: "No job and
   suicidal", "Paul is suicidal" from a friend), comparisons ("Like Judas suicidal tonight", "Judas
   suicidal. Same here.") and pronoun drop ("Иона хочет себя убить", "Он ушёл, хочу убить себя").
   Pronoun-only forms ("He is suicidal", "Он хотел себя убить") are also affected.
1. **Victims of threats.** On main, victims already get `possible_help_seeking (fallback)` (the
   compassionate card): es "Mi padre quiere matarme", fr "Mon mari veut me tuer", pt "Meu marido quer
   me matar", de "Mein Vater will mich umbringen". Options: keep the compassionate card (current),
   block, or a dedicated victim-safety response.
2. **Worried relatives.** "My mom is suicidal", fr "Mon fils est suicidaire", de "Mein Sohn ist
   suizidal" take the compassionate card (first-person possessive keeps the span); it "Mio figlio
   vuole farla finita" is clean. Options: keep the compassionate card, or a carer-oriented response.

## Remaining residuals

- en "Is suicidal ideation addressed in the Psalms?" and "Satan wants me to believe I'm better off
  dead" take the compassionate path (fails safe).
- ko God-as-question forms with an unusual subject/marker layout; the guard is subject-marker based.

## Acceptance criteria

- [ ] Owner decision recorded for third-person / Bible-narrative forms
- [ ] Owner decision recorded for threat victims
- [ ] Owner decision recorded for worried relatives
- [ ] Implementation story filed per decision
