---
id: BITB-457
status: todo
priority: P3
kind: fix
milestone: R3
size: XS
created: 2026-12-20
prs: []
depends_on: [BITB-428]
---

# BITB-457: iPad Sidebar Keeps A Deleted Conversation Open In The Chat

Follow-up of BITB-428. In the iPad sidebar, deleting the conversation that is open in the chat removes it from the
list but leaves its messages on screen, as the iPhone history sheet does today. A deleted open conversation should
start a new chat (iPhone sheet and iPad sidebar alike).

## Acceptance criteria

- [ ] Deleting the open conversation starts a new chat on the iPhone sheet and on the iPad sidebar (unit test).
- [ ] Deleting another conversation leaves the open chat alone (unit test).
