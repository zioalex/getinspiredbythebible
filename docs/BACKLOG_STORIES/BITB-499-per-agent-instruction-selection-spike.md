---
id: BITB-499
status: todo
priority: P2
kind: spike
size: S
created: 2026-12-26
prs: [1512]
---

# BITB-499: Per-Agent Instruction Selection in OpenCode 2 — Spike

**Follow-up to:** BITB-498 (minimum context exchange between agents)
**Renumbered:** from BITB-497 to BITB-499 on 2026-12-26, because PR #1510 claimed that ID first.

## Problem

Every agent session, orchestrator and subagents alike, starts with the same `AGENTS.md`:
52 KB, about 13,100 tokens, 62% of a subagent's first model call. A specialist such as
`i18n-qa` or `verse-parity-keeper` needs a small part of it, yet receives all of it on every
session.

## Constraint (owner, 2026-12-26)

`AGENTS.md` stays as it is. Claude Code sessions in this repo load it as their context file.
Subagents must receive less through instruction selection in the runtime, not through a smaller
`AGENTS.md`.

## Questions to Answer

Time-boxed. Answer each with evidence from the runtime or from a scratch run.

1. **Native selection.** Can OpenCode 2.6.7 select instruction files per agent through its
   config? A first look on 2026-12-26 found per-agent prompt handling and MCP server
   instructions, and nothing that selects project instruction files per agent. That is a
   negative search, not proof.
2. **Plugin substitution.** If not, can a plugin replace the project instructions for subagent
   sessions (for example with `.opencode/instructions/<agent>.md`) through a hook that rewrites
   the messages sent to the model? Which hook exists on 2.6.7, and does it work there?
3. **Fallback.** If neither works, how could `AGENTS.md` be restructured so that Claude Code
   still loads all of it while OpenCode hands subagents a smaller file?

## Acceptance Criteria

- [ ] A short decision record in this story answers the three questions with evidence and names
      the chosen mechanism and its limits
- [ ] The saving is estimated in tokens per subagent session, measured on one scratch dispatch
- [ ] The owner chooses the mechanism; an implementation story is filed, or this story
      continues to implementation if the change is small
- [ ] The scratch runs use an isolated home directory and never touch the live server

## Out of Scope

- Implementing instruction selection before the owner's decision
