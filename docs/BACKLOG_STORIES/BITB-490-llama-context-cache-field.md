---
id: BITB-490
status: todo
priority: P3
kind: chore
size: XS
created: 2026-12-26
prs: []
---

# BITB-490: A fresh llama.cpp query puts `_cached_at` into opencode.json

## Problem

`scripts/get_llama_context.py`: `save_cache` adds `_cached_at` to the same dict that `main` then
prints. Only the cached path removes it. After a fresh query, `make gen-opencode-config` writes a
`"llama-cpp/_cached_at"` compaction threshold into `opencode.json`, and
`test_committed_opencode_json_matches_generator` fails. Seen on 2026-12-26 with the server
unreachable.

## Acceptance criteria

- [ ] A fresh query and a cached one print the same keys, with a regression test for each.
- [ ] A failed query is not cached for the whole TTL.
