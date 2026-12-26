---
id: BITB-496
status: todo
priority: P2
kind: chore
size: L
created: 2026-12-26
prs: [1511]
---

# BITB-496: Minimum Context Exchange Between Agents — Working Compaction, Bounded Reports, Per-Dispatch Cost

**Follow-up to:** BITB-286 (session cost retrospective), BITB-287 (process and cost tooling)
**Investigated:** 2026-12-26 (orchestrator session, verifier dispatch `[T-CMP01A]`)

## Problem

Agents exchange much more context than a task needs, and the setting meant to bound it is
ignored by the runtime. Four gaps, in the order they are built:

1. **The compaction policy is not applied.** `scripts/generate-opencode-config.py` emits a
   top-level `session` object (`enabled`, `percentage`, `min_threshold`, `recent_turns_to_keep`,
   `context_overrides`) and `agent.compaction.compaction_threshold`. OpenCode 2.6.7 references
   none of these keys: none occurs in the runtime binary, and neither the task-reliability
   plugin nor `opencode-runtime-fallback` reads them. The runtime reads a top-level
   `compaction` object instead, with `tail_turns`, `prune`, `auto`, `background`,
   `preserve_recent_tokens` and `keep`. Long sessions are therefore protected only by the
   runtime's default auto-compaction, and the compaction prompt that condensed subagent results
   to "objective → outcome → findings" is never used.
2. **Nothing fails when the runtime ignores a config key.**
   `test_compaction_thresholds_derived_from_context` compares the generator's output with the
   generator's own constants, so it stays green while the runtime ignores the settings.
3. **A subagent's report is unbounded.** Whatever a child writes in its final message reaches
   the orchestrator in full, with no size cap and no fixed structure.
4. **Dispatch cost is not measured.** The registry cost telemetry of BITB-287 was not delivered,
   although the runtime database already records each child session's parent, tokens and cost.

The remaining gap — every agent session starts with the full `AGENTS.md` — is the spike
BITB-497, filed alongside this story. Its outcome decides how that gap is closed.

## Baseline (measured 2026-12-26 on OpenCode 2.6.7)

| What a subagent is handed at dispatch | Approx. tokens | Share |
| ----- | ----- | ----- |
| `AGENTS.md` (the runtime's `core/instructions` source, 52,451 bytes) | 13,100 | 62% |
| Runtime system prompt and tool schemas (by subtraction) | 5,400 | 25% |
| The agent's own prompt | 1,300 | 6% |
| The task brief, the only task-specific part | 1,400 | 7% |
| **First-call input, verifier session** | **21,185** | |

That dispatch ran 49 model calls: 40,620 uncached input tokens, 1,286,464 cache-read tokens,
$0.36. The investigating orchestrator session grew from 19,612 to 79,492 tokens during one
investigation.

## Requirements

### 1. Compaction settings the runtime reads

- The generator emits the `compaction` object OpenCode 2 reads and stops emitting the keys it
  ignores (the `session` object, `agent.compaction.compaction_threshold`).
- The intended policy is carried over as far as that object allows: when to compact, how many
  recent turns to keep, what is preserved. Pointers (file paths, PR numbers, SHAs) and decisions
  must survive a compaction, because they are how agents exchange context without copying it.
- The custom compaction prompt is kept only if the runtime allows a configurable compaction
  prompt. If it does not, that is recorded here and the runtime's own summary is used.

### 2. A guard against silently ignored config

- The config gate fails when `opencode.json` contains a key the pinned runtime does not read.
- Preferred mechanism: the runtime's own config diagnostics, if they can be obtained on the
  pinned version. Fallback: compare the emitted keys with the keys referenced by the runtime, the
  method used in this investigation.
- The compaction test asserts the emitted settings against that contract, not only against the
  generator's constants.

### 3. Bounded, structured reports

- A subagent's final report is at most about 60 lines (about 1,500 tokens) and has fixed
  sections: Outcome, Evidence, Files changed, PR, Open risks and blockers.
- Anything longer is written to a file; the report then carries the file path and a short
  summary.
- The cap is enforced mechanically if the OpenCode 2 plugin API can rewrite the result of the
  `subagent` tool. If it cannot, a prompt rule ships instead and this story says plainly that
  the cap is not enforced.
- The rule applies to every agent that reports back to the orchestrator.

### 4. Per-dispatch cost and context report

- A make target prints, per child session: agent, first-call context tokens, uncached input,
  cache read, output, model calls and cost. It reads the runtime database read-only
  (`session_v2.parent_id` links a child to its parent).
- It works on a parent session or on a time window, and is documented in the Makefile help and
  in `docs/CONTRIBUTING.md`, with a test on a fixture database.

## Non-Functional Requirements

- **Claude Code is unaffected:** `AGENTS.md` stays the context file Claude Code loads.
- **Platforms:** OpenCode 2 on the cluster; the plugin keeps its single `default` export in
  `.opencode/plugin/`, with helpers and tests in `.opencode/lib/`.
- **No raw host addresses** in any new file (manifest rule).
- **Cost:** the cap adds no model call; the cost report runs on demand only.
- **Languages:** no user-facing strings, so the 11-language rule does not apply.

## Acceptance Criteria

- [ ] The generated `opencode.json` emits the `compaction` settings OpenCode 2.6.7 reads and no
      compaction key that it ignores
- [ ] The config gate fails on an emitted key the runtime does not read, proven by a self-test
- [ ] A child report longer than the cap is reduced to its summary plus a file path, proven by a
      test — or the runtime cannot enforce it and that is recorded here
- [ ] The per-dispatch cost target prints tokens and cost per child session, proven by a test on a
      fixture database
- [ ] The baseline is measured again after the change and recorded here (first-call context,
      share of instructions, cost per dispatch)
- [ ] All suites pass: generator suite, plugin suite, live-config gate, `make pre-commit`
- [ ] Follow-ups found while building are filed as stories before each PR is opened
- [ ] Owner step: the automation account `vq-devbot0` has write access to the repository, so the
      branches of this story can be pushed and its PRs opened from branches (push was refused
      with 403 on 2026-12-26)

## Out of Scope

- Per-agent instruction selection (BITB-497)
- The model matrix and the fallback chain (BITB-279, BITB-491)
- The size of the orchestrator's own prompt
- Claude Code's configuration

## Open Questions

- Which trigger threshold and number of kept turns replace the intended 50% and 15 turns, given
  the runtime's `auto`, `background`, `tail_turns` and `preserve_recent_tokens` settings?
- Can the OpenCode 2 plugin API rewrite the result of the `subagent` tool?
- Can the compaction prompt be configured on OpenCode 2? If not, is the runtime's default
  summary good enough for the orchestrator's needs? The owner decides after the first report.

## References

- Runtime compaction schema: extracted from OpenCode 2.6.7 on 2026-12-26. Single source: the
  verifier could not re-extract it, because its shell allowlist blocked the command.
- The zero-reference key counts and the plugin check were re-run independently by the
  `verifier` agent on 2026-12-26.
- BITB-212: the orchestrator session that outgrew its context
- BITB-286, BITB-287: cost retrospective and the cost telemetry that was not delivered
- BITB-472: the move to OpenCode 2
