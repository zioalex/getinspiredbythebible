---
id: BITB-454
status: in-progress
priority: P1
kind: fix
milestone: R2
size: XS
created: 2026-12-19
prs: [1459]
depends_on: [BITB-448]
---

# BITB-454: iPhone Verse Links Are Not Bold In Every Language

Owner report on TestFlight: verse references are links but not bold in all languages. Android wraps every
verse link in bold whether or not the model wrote `**` (`ChatMessageItem.kt`), and the web does the same.
The iPhone bolded only references the model had marked.

## Acceptance criteria

- [ ] Every citation link on iOS is bold, with or without `**` in the answer, in all 11 languages (unit test).
- [ ] Owner step: confirm on TestFlight that verse links are bold in several languages.
