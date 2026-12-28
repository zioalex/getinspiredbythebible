---
id: BITB-454
status: done
priority: P1
kind: fix
milestone: R2
size: XS
created: 2026-12-19
prs: [1459, 1535]
depends_on: [BITB-448]
---

# BITB-454: iPhone Verse Links Are Not Bold In Every Language

Owner report on TestFlight: verse references are links but not bold in all languages. Android wraps every
verse link in bold whether or not the model wrote `**` (`ChatMessageItem.kt`), and the web does the same.
The iPhone bolded only references the model had marked.

## Acceptance criteria

- [x] Every citation link on iOS is bold, with or without `**` in the answer, in all 11 languages (unit test).
- [x] Owner step: confirm on TestFlight that verse links are bold in several languages. (owner confirmed 2026-12-28)

Checked 2026-12-23: iOS CI and these tests are green on `main` at 5b4d696 ([run 51134235778](https://github.com/zioalex/getinspiredbythebible/actions/runs/51134235778)).
