# OpenCode 1.18.31 → 2.4.2 Migration Plan — Namespace-Isolated Rollout

> **Status:** plan, 2026-11-28. Composes with story
> [BITB-370](BACKLOG_STORIES/BITB-370-opencode-2x-migration.md) (open PR #1347,
> `in-progress`, owner decisions 2026-11-26) and its follow-up
> [BITB-371](BACKLOG_STORIES/BITB-371-kubeopencode-controller-2x.md) (controller
> 2.x compatibility, `blocked` on the Phase-2 gate result).
>
> **Goal:** move the KubeOpenCode agent fleet from opencode **1.18.31** to
> **2.4.2** in a **new Kubernetes namespace**, with **zero impact on the
> current working setup** (`kubeopencode-system`), migrating **all state**.
> The v1 namespace keeps serving until the v2 namespace has absorbed its
> workloads and data; every phase is independently reversible by deleting
> v2-side objects only.
>
> **Ground rules for this plan** (from the owner-confirmed BITB-370 sequencing):
>
> 1. Target version **v2.4.2** (canary absorbs soak risk).
> 2. **Dual-compatible config first**: the committed `opencode.json` must load
>    on BOTH 1.18.31 and 2.4.2 *before* any image or cluster change.
> 3. **No cluster access from the agent pod** — `kubectl apply`, image
>    build/push, pod restarts, and cross-namespace data copies are owner steps.
> 4. Canonical manifests: `k8s/kubeopencode/` (BITB-285).
>    `deployment/kubeopencode/` is an obsolete stub — never add content there.

> **Update (BITB-471):** the task-reliability dual export is done, without the
> directory package this plan describes: the entry stayed at
> `.opencode/plugin/task-reliability.ts` and the helpers, V2 adapter and tests
> moved to `.opencode/lib/`. Plugin paths below are the plan as written.

## 1. Verified current state (v1) — what exists today

| Thing | State (verified 2026-11-26/28) |
| --- | --- |
| Namespace | `kubeopencode-system` (home k3s cluster) |
| Agent CRs | `default-wf2`, `default-wf3` (active), `desktop` (suspended) |
| opencode binary | 1.18.31 via custom image `ghcr.io/zioalex/kubeopencode-agent-opencode:v0.1.9-oc1.18.31`, pinned as `agentImage` on all Agent CRs + `ghcr-pull` image pull secret |
| Config | `.opencode/agents/*.md` → `scripts/generate-opencode-config.py` → committed `opencode.json` → ConfigMap `opencode-config` (key `opencode.json`) → `configRef` on wf2/wf3 |
| Plugin (task-reliability) | `.opencode/plugin/task-reliability.ts` (+helpers +tests) loaded via absolute `file:///workspace/repo/.opencode/plugin/task-reliability.ts`; single-export contract, empirically pinned to 1.18.31 (BITB-269) |
| npm fallback plugin | `opencode-runtime-fallback@0.2.4` (v1-API; consumed `fallback_models`) |
| Registry | `/workspace/.opencode/task-registry.jsonl` on the **workspace PVC** (survives pod restarts, BITB-169) |
| Session history | on the **sessions PVC** (2Gi, controller-rendered, `persistence.sessions`) — destroyed by pod replacement *without* that PVC (BITB-128) |
| Worktrees | `${WORKSPACE_DIR}/worktrees` on the workspace PVC (gitignored) |
| Secrets | `ai-credentials`, `github-copilot-auth`, `openrouter-api-key`, `ghcr-pull` (+ opt-in `opencode-server-auth`, `cloudflared-token`) |
| RBAC | `role-agent`/`rolebinding-agent` (agent SA), `role-controller`/`rolebinding-controller` (controller SA, **namespace-scoped**) |
| NetworkPolicy | `default-deny-all` (applied LAST), `agent-egress-strict`, `agent-egress-llama` (BITB-362), `server-egress-strict`, `allow-server-ingress` |
| Ingress | traefik `chat.home.local` → platform gateway Service `:2746` |
| Controller | kubeopencode v0.1.9 (helm-installed in `kubeopencode-system`); hardcodes 1.x `/session/status` probes + 1.x task routes (see §11, BITB-371) |
| Guards | `make verify-opencode-config`, `make test-opencode-config-live(+selftest)`, `make test-opencode-plugin`, `test_kubeopencode_manifests.py` (T7/T8), `test_kubeopencode_netpol.py` (T9), weekly `model-existence-probe` |

## 2. Target state (v2) — namespace-isolated design

| Decision | Choice | Why |
| --- | --- | --- |
| New namespace | **`kubeopencode-v2-system`** (name bikesheddable) | Parallel to `kubeopencode-system`; never mounted into or edited by v1-side operations |
| opencode binary | 1.18.31 → **2.4.2** via new image `ghcr.io/zioalex/kubeopencode-agent-opencode:v0.2.0-oc2.4.2` | Owner-confirmed target; build recipe verified upstream (no Dockerfile patch needed) |
| Config | ONE committed **dual-compatible** `opencode.json`, synced to BOTH namespaces' ConfigMaps | Old pods must keep loading it unchanged (zero impact); 2.4.2 accepts the same shapes |
| Plugin | **Dual-export directory plugin** (`.opencode/plugin/task-reliability/`), config carries the v1 `plugin` file entry **and** the v2 `plugins` directory entry | 2.x skips single-file `file://` entries; 1.18.31 drops `plugins` with a warning (both non-fatal) |
| npm fallback plugin | `opencode-runtime-fallback` **0.2.4 → 0.3.1** | 0.2.4 is v1-API ("V1 plugin implementations do not run in V2"); 0.3.1 supports both hosts |
| Controller | v1 namespace keeps controller **v0.1.9 untouched**; the v2 namespace runs a **second, version-pinned Helm release** of the platform chart (controller+gateway) with **`--skip-crds`** — stock v0.1.9 if the gate approves the legacy routes, else the BITB-371 2.x-capable build with its image-override values (owner decision 2026-11-28) | Helm releases are versioned and roll back/forward independently (`helm rollback` / `helm uninstall`); the chart wires the v2 controller SA + namespaced RBAC; the only shared surface is the cluster-scoped CRDs (gated, §11) |
| workspaceDir | `/workspace` (unchanged) | Path stability: the absolute `file://` plugin path must keep resolving in both namespaces |
| State | all state copied out of v1 (§4); v1 objects are only ever **read** | Zero-impact contract |

**Isolation invariants (the zero-impact contract):**

1. No v1 manifest, ConfigMap, secret, Agent CR, or PVC is modified by any
   phase. Rollback of any phase = delete the v2-side objects.
2. No PVC is ever mounted in both namespaces (PVCs are namespace-bound anyway;
   cross-namespace movement is copy-through-stream, §4).
3. The same dual-compatible `opencode.json` is synced to both namespaces —
   sync tooling becomes namespace-parameterized (`KUBEOPENCODE_NAMESPACE`),
   never duplicated as a second hardcoded target.
4. The v1 sync runbook (`make sync-opencode-configmap`) keeps working exactly
   as today for the v1 namespace throughout.

## 3. Schema & software deltas (dual-compat rules — corrected)

What BITB-370 Phase-1 research actually established (this corrects the earlier
draft of this file, which stated the v2 object/plural forms as *required*):

- **The v1 shapes we already emit are accepted by BOTH 1.18.31 and the 2.4.2
  schema** — per-agent `model` strings, `fallback_models`, `tools` maps
  (deprecated in 2.x, still honored), `permission`, `plugin` array,
  `provider` maps. **No forced key migration.**
- **Do NOT adopt v2 plurals pre-cutover**: `providers` (plural) and
  `permissions` are dropped/fatal on 1.18.31. The ONE sanctioned plural
  pre-cutover is the deliberate `plugins` directory entry (dual-entry design,
  below).
- **Model objects (`{"id", "providerID"}`), hex-only colors, `plugins` /
  `providers` / `permissions` plurals, new top-level fields (`automations`,
  `warming`, `tool_output`, `enterprise`, `policies`, …) are POST-cUTOVER,
  OPTIONAL cleanups** (Phase 7), not migration prerequisites.
- **Plugin loader**: 2.x is hook-based (`@opencode/plugin`, `ctx.*.hook`);
  local plugins must be **directories**, not single files; the sanctioned dual
  surface is `export default { ...Plugin.define({id, setup}), async server()
  {...} }` — 1.18.31 (≥1.18.29) calls `server()`, 2.x calls `setup()`;
  structural typing only (no package imports pre-cutover).
  `client.session.abort` → `ctx.session.interrupt` on the 2.x path.
- **API**: `/session/status` and the 1.x routes are the controller's problem
  (BITB-371); 2.x serves `/api/*` with `{data}` envelopes
  (`session.active`, `session.get`). Whether 2.4.2 still serves the legacy
  routes is **unverified** — the Phase-2 gate probes it empirically.
- **Plugin-load timing**: v2.4.0 removed the 5s plugin-load wait — the gate
  must poll plugin evidence (`plugin.list` / `*.updated`), not assume it.

## 4. "All information" — state migration matrix

| State | Lives in (v1) | Migration path (v1 → v2 namespace) | Notes |
| --- | --- | --- | --- |
| Git checkout | `/workspace/repo` on the wf workspace PVC | **Fresh clone** from origin (same remote/branch), *not* a PVC copy | The checkout is ff-only/clean by discipline; a copy risks smuggling dirt. Audit uncommitted state first (§7 Phase 4) |
| Dispatch registry | `/workspace/.opencode/task-registry.jsonl` (workspace PVC) | `kubectl cp` (tar stream) old-pod → new-pod | BITB-169 durable memory; historical `ses_*` IDs stay readable |
| Session history | sessions PVC (controller-rendered, 2Gi) | tar-stream copy into the v2 sessions PVC, then **empirical readability check**: boot scratch 2.4.2 against a *copy* of 1.x session data (upstream ships `v1-migration.bun.ts` for its DB path — unverified for our storage shape; §11) | Mount path is controller-rendered — verify live (`kubectl describe pod`) before scripting the copy |
| Worktrees | `${WORKSPACE_DIR}/worktrees` (workspace PVC) | **Audit only**: every branch pushed / PR'd or explicitly abandoned; recreate empty in v2 | Agent-created branches; unmerged work must not be lost (PVC delete is the one irreversible step) |
| Config | ConfigMap `opencode-config` (per NS) | Regenerate dual-compatible `opencode.json` (committed) → sync into BOTH namespaces | Same content both sides; name is namespace-scoped |
| Plugin source | `.opencode/plugin/task-reliability*` (via git checkout) | Comes with the fresh clone (Phase-2 directory shape) | No separate copy |
| Secrets | `ai-credentials`, `github-copilot-auth`, `openrouter-api-key`, `ghcr-pull` (+opt-in `opencode-server-auth`, `cloudflared-token`) | Owner re-creates the literals in the v2 namespace (`kubectl create secret …`) | Secrets cannot be applied cross-namespace; never committed |
| RBAC | `role-agent`/`rolebinding-agent`; controller Role/RoleBinding | Copy-adapt into the v2 namespace (SA names as-is); **plus**: RBAC for the v2 controller release (chart-scoped or explicit RoleBinding binding the v2 controller SA) | Controller watch scope is a Phase-3 gate (§11) |
| NetworkPolicies | default-deny (LAST), agent-egress-strict, agent-egress-llama, server egress/ingress | Copy-adapt into the v2 namespace; `default-deny-all` applied **last** (README *Sandbox hardening*) | llama.cpp egress (BITB-362) needed by the mechanical lanes' primary |
| Ingress | `chat.home.local` → gateway `:2746` | New host (e.g. `chat-v2.home.local`) → v2 namespace's gateway Service | v1 host untouched; LAN/hosts-file or client repoint is cutover (§7 Phase 6) |
| CRDs | cluster-scoped `kubeopencode.io/v1alpha1` | No migration; **verify** the 2.x-capable controller release is compatible with the existing CRD versions before install | A fork may ship new CRD versions — that is a cluster-level change, gate it explicitly |
| Runtime logs | `/tmp/.local/share/opencode/log` (v1 pod) | Not migrated (optional forensic tar before decommission) | `/tmp` is pod-local by design |
| `share-token` Secret / context ConfigMap | controller-rendered per Agent | Recreated by the v2 controller | No manual migration |

## 5. Filesystem structure (target v2 pod)

```text
/workspace/                          ← workspace PVC (spec.workspaceDir, 20Gi)
├── repo/                            ← shared git checkout (ff-only, on main)
│   ├── .opencode/
│   │   ├── agents/*.md              ← agent definitions (source of truth)
│   │   └── plugin/task-reliability/ ← Phase-2 dual-export plugin
│   │       (index.ts + helpers + tests; NO package imports pre-cutover)
│   ├── opencode.json                ← committed dual-compatible config
│   └── scripts/, api/, frontend/, …
├── worktrees/                       ← agent worktrees (gitignored)
└── .opencode/
    └── task-registry.jsonl           ← BITB-169 durable registry (copied from v1)

<opencode data dir>                  ← sessions PVC (controller-rendered mount, 2Gi)
                                       mount path + 1.x→2.x readability: live-verify
/tmp/                                ← NOT persisted (pod-local scratch only)
```

Invariants:

- **`workspaceDir: /workspace` stays** — the absolute
  `file://…/plugin/task-reliability/…` entry in the config must resolve in
  both namespaces without a config fork.
- **Worktrees never go under `/tmp`** (AGENTS.md Git Worktree Pattern);
  `${WORKSPACE_DIR}/worktrees` on the PVC survives pod restarts.
- **The sessions PVC is what makes session history survive pod churn**
  (BITB-128) — it is real migration state (§4), not scratch.
- The sessions-PVC **mount path is controller-rendered and not pinned in this
  repo** — `kubectl -n <ns> describe pod` during bring-up; do not script the
  copy until it is known.

## 6. New namespace object set (v2)

Adapted from `k8s/kubeopencode/` (do **not** edit the v1 files):

- `Agent` CRs — same shape as `agent-default-wf2/wf3.yaml`, with
  `agentImage: ghcr.io/zioalex/kubeopencode-agent-opencode:v0.2.0-oc2.4.2`,
  own `persistence` (workspace 20Gi + sessions 2Gi), `configRef → opencode-config`
  (the v2 namespace's ConfigMap), same credentials wiring.
- `role-agent` + `rolebinding-agent` (copy).
- Controller RBAC for the v2 release (chart values or explicit RoleBinding
  binding the v2 controller SA) — plus the **watch-scope gate** (§11).
- NetworkPolicy set (default-deny **last**).
- ConfigMap `opencode-config` (synced dual-compatible config).
- Secrets (re-created literals; owner).
- Ingress `chat-v2.home.local` → v2 gateway `:2746`.
- Optional/deferred: cloudflared, mobile access, `opencode-server-auth`
  (owner decision; NOT pre-wired — BITB-172 lesson).

Manifest home: `k8s/kubeopencode/` stays canonical — v2 manifests live
alongside (e.g. `k8s/kubeopencode/v2/`) with the namespace overlay, and the
parity/netpol test suites (`test_kubeopencode_manifests.py` T7/T8,
`test_kubeopencode_netpol.py` T9) are extended to cover them.

## 7. Phased plan (each phase independently reversible)

### Phase 0 — Safety net (no changes)

- Rollback anchor = the v1 image tag stays pullable and referenced by the
  untouched v1 Agent CRs throughout.
- Lockstep pins to bump together in the v2 manifests:
  `scripts/test-opencode-config-live.py` (`PINNED_OPENCODE_VERSION`),
  `scripts/test_kubeopencode_manifests.py` (`CUSTOM_AGENT_IMAGE`),
  the `agentImage` tags (and later `custom-opencode-image.md`).
- **New (this plan):** from Phase 3 on, `kubeopencode-system` is change-frozen
  except reads — any v1-side "improvement" voids the zero-impact contract.

### Phase 1 — Research spike ✅ DONE (BITB-370, 2026-11-26)

Findings folded into §2–§5 above; full text in the BITB-370 story (PR #1347).

### Phase 2 — Dual-compatible config + plugins (PR train A, no cluster change)

Exactly BITB-370 Phase 2 — unchanged by the namespace variant:

- task-reliability **dual-export rewrite** (directory move, `{id, setup(ctx),
  server(input, options)}` surface, structural typing, single-export invariant
  test rewritten; watchdog behavior byte-identical on the `server()` path;
  2.x `setup()` path with `ctx.session.interrupt`).
- Generator emits **both** plugin entries (v1 `plugin` file path + v2
  `plugins` directory entry) and bumps `opencode-runtime-fallback` → 0.3.1.
- Live gate gains a **2.4.2 leg**: scratch-boot the committed config on both
  versions; poll plugin evidence (background loading); verify permission
  remaps (`bash`→`shell`, `task`→`subagent`), `tools`-map remap,
  interrupt-mid-generation; **probe the legacy 1.x routes vs `/api/*`**
  (the BITB-371 verdict, zero cluster changes).
- Gate classifier whitelists the expected compat warnings.
- All guards stay green; the pod keeps running 1.18.31 throughout.

### Phase 2.5 — Namespace-parameterized sync tooling (PR train A2)

- `make sync-opencode-configmap` / `scripts/sync-opencode-workspace.sh`:
  the script already honors `KUBEOPENCODE_NAMESPACE`; the Makefile target
  hardcodes `-n kubeopencode-system` → parameterize (default unchanged so
  v1 muscle memory is safe).
- Pod discovery for the sync exec (`OPENCODE_AGENT_POD`) must pin the right
  pod when a namespace hosts several agents.
- `verify-opencode-config` chain unchanged (it validates the single committed
  artifact, version-agnostic).

### Phase 3 — v2 image + new namespace bring-up (owner-heavy)

1. **Owner:** build + publish
   `ghcr.io/zioalex/kubeopencode-agent-opencode:v0.2.0-oc2.4.2`
   (recipe in the BITB-370 story; no Dockerfile patch needed; requires a
   machine with Docker + GHCR login).
2. **Second platform release — version-pinned `helm install` into the new namespace** (owner decision 2026-11-28; mechanics independent of the controller verdict):
   - `helm install kubeopencode-v2 <chart> --version <pin> -n kubeopencode-v2-system --skip-crds` — `--skip-crds` because the cluster-scoped CRDs already exist from the v1 install and the two releases must never fight over them (additive-compat verified, §11);
   - **stock chart v0.1.9** if the Phase-2 gate says 2.4.2 still serves the legacy routes; otherwise the **2.x-capable controller** (BITB-371 material: upstream-merged successor or xNok's fork build) via the chart's controller-image values override;
   - the chart wires the v2 controller SA + namespaced RBAC; we copy-adapt `role-controller.yaml`/`rolebinding-controller.yaml` (namespace → v2) on top, same as the v1 pattern;
   - rollback of this step: `helm uninstall kubeopencode-v2` — independent of the v1 release, which is never touched.
3. **Owner:** create the namespace + RBAC + secrets + ConfigMap (sync) +
   NetworkPolicies (default-deny **last**) + Agent CRs + Ingress — from the
   adapted `k8s/kubeopencode/v2/` manifests.
4. Acceptance: v2 pods Ready (probes pass on the v2 controller), no
   `failed to load plugin` in the v2 runtime log, strict-tier netpol live
   verification (`make verify-kubeopencode-netpol`, NS-parameterized).

### Phase 4 — State migration (reads v1 only)

- Registry copy (`kubectl cp`), sessions-PVC tar-stream copy + readability
  gate on a scratch 2.4.2 against the copied data, fresh clone into the new
  workspace PVC, worktree audit (push/PR or abandon each branch).
- Acceptance: v2 registry tail == v1 registry tail; `session.list`-equivalent
  surfaces 1.x history in the 2.x pod (or the readability gate documents the
  loss and the owner signs it off); v2 checkout clean on `main` at
  `origin/main`; worktree audit empty.
- Rollback: delete the v2 copies; v1 untouched.

### Phase 5 — Parallel verification

- Orchestrator smoke-dispatches into the **v2 namespace** agents (FREE lanes
  first, then one paid verifier run): plugin loads (registry lines appear),
  fallback routing works, `question` deny holds, permission remaps hold
  (read-only agents stay read-only), loaders clean.
- Both namespaces green **simultaneously**; v1 keeps serving all real work.
- Gates: `make test-opencode-plugin`, live-gate both legs, manifest/netpol
  suites, weekly model probe (parses the dual config).

### Phase 6 — Cutover

- Owner repoints the default entry points at the v2 namespace: LAN host /
  clients / mobile (each its own small step; mobile stays opt-in per
  BITB-172/283), and the *default* sync target for future config changes
  becomes the v2 namespace (runbooks + `AGENTS.md` updated to say both).
- v1 namespace remains as the **hot fallback** — no deletion yet.
- Rollback at this stage: repoint back; both sides still exist.

### Phase 7 — Cleanup (post-v1-decommission; PR train B)

BITB-370 Phase 5, plus the v2-native config adoption:

- Drop dual-compat-only shapes (deprecated `tools` maps after remap
  re-verification); **now** optionally adopt v2-native forms (model objects,
  `plugins`/`providers` plurals, new top-level fields) — the
  `generate-opencode-config-v2.py` work is the starting point for this
  cleanup, NOT for the pre-cutover config.
- Plugin may adopt real `@opencode/plugin` imports (structural typing was a
  transition constraint).
- Re-pin docs that carry 1.18.31-only knowledge: `custom-opencode-image.md`,
  `k8s/kubeopencode/README.md`, `agents.md`, `AGENTS.md` (loader contract →
  2.4.2, `session.abort` → `session.interrupt`), `sync-opencode-workspace.sh`.
- `dev-image` needs no change (carries no opencode binary).

### Decommission v1 (owner decision, after burn-in)

1. Final state audit (registry/session copies current, worktrees empty,
   nothing depends on `chat.home.local`).
2. Forensic tar of v1 logs (optional).
3. Delete v1 Agent CRs → controller release → **PVCs last** (after any final
   backup) → v1 namespace. This is the only irreversible step in the plan.

## 8. Rollback (global)

| After phase… | Rollback is… |
| --- | --- |
| 2 / 2.5 | git revert (no cluster state) |
| 3 | `helm uninstall <v2 release>` + delete the v2 namespace objects (no v1 mutation exists to undo) |
| 4 | delete copied v2 state; v1 originals untouched |
| 5 | stop dispatching to v2; v1 serving throughout |
| 6 | repoint entry points back to v1 |
| 7 | git revert of the cleanup PRs |
| Decommission | NOT reversible without backups — that is why it is last, gated, and owner-only |

## 9. Verification checklist (replaces the previous checklist in this file)

- [ ] Committed `opencode.json` boots green on BOTH 1.18.31 and 2.4.2
      scratch instances (live gate legs; expected compat warnings whitelisted)
- [ ] task-reliability plugin loads on both versions (dual-export surface;
      single-export test rewritten; poll `plugin.list` — no init-time guarantee)
- [ ] Live gate empirically records: legacy-route probe (controller verdict),
      permission remap, `tools` remap, interrupt-mid-generation
- [ ] v2 pods Ready under the 2.x-capable controller; no `failed to load
      plugin` in the v2 runtime log after restart
- [ ] Registry copy verified (tail parity); sessions readable on 2.4.2 (or
      signed-off loss); fresh clone clean at `origin/main`; worktree audit empty
- [ ] Strict-tier NetworkPolicies live-verified in the v2 namespace
      (default-deny applied last)
- [ ] All guards green: `verify-opencode-config` (12 agents, fallback_models,
      runtime-fallback plugin), live self-test, `test-opencode-plugin`,
      manifest/netpol parity suites, weekly model probe
- [ ] Zero diffs on any `kubeopencode-system` object across every phase
- [ ] Runbooks updated; no stale 1.18.31-only claims left as live truth

## 10. Work items & delegation

| Item | Phase | Owner (agent) | Notes |
| --- | --- | --- | --- |
| Dual-export plugin rewrite + tests | 2 | fullstack-engineer | T-370B port map; byte-identical `server()` path |
| Generator dual plugin entries + fallback 0.3.1 | 2 | fullstack-engineer | keep v1 shapes everywhere else |
| Live-gate 2.4.2 leg + classifier whitelists | 2 | fullstack-engineer | BITB-280 pattern |
| NS-parameterized sync targets (Makefile) | 2.5 | infra-engineer | default stays `kubeopencode-system` |
| `k8s/kubeopencode/v2/` manifests + RBAC/netpol copies | 3 | infra-engineer | parity/netpol test extension (T7/T8/T9) |
| Second helm release (v2 platform) for the v2 NS | 3 | infra-engineer + owner | version-pinned, `--skip-crds`; gated on BITB-371 verdict; CRD additive-compat + chart cluster-surface inspection |
| Image build/push `v0.2.0-oc2.4.2` | 3 | **owner** | needs Docker + GHCR login |
| Secrets re-creation in v2 NS | 3 | **owner** | literals never committed |
| State copies (registry, sessions) + worktree audit | 4 | **owner** (+ verifier for audit review) | reads v1 only |
| Smoke dispatches in the v2 NS | 5 | orchestrator → i18n-qa / verse-parity-keeper (FREE), then verifier (paid) | FREE lanes first |
| Cutover + runbook/AGENTS updates | 6 | infra-engineer (docs) + **owner** (repoints) | mobile stays opt-in |
| v2-native config adoption (from `generate-opencode-config-v2.py`) | 7 | fullstack-engineer | post-decommission only |
| Full-suite verification after each PR train | all | verifier | fresh session, no build context |

## 11. Risks & open questions

Inherited from BITB-370 (all resolvable by the Phase-2 gate — do not code
blind): legacy-route fate on 2.4.2 (BITB-371 go/no-go), permission-action
renames, `tools`-map remap, 2.x bus event shapes for the watchdog,
interrupt-mid-generation, background plugin-load timing.

New with the namespace variant:

1. **Second Helm release vs the shared cluster-scoped surface** (owner decision 2026-11-28: version-pinned second release, `--skip-crds` — not rendered YAML). Release mechanics are per-namespace and independently reversible; the two releases share exactly one surface: the cluster-scoped CRDs, already installed by v1. Pre-install inspection gates: `helm template <chart> --version <pin>` shows nothing else cluster-scoped (`kind: Cluster*`) that two releases would fight over; any newer CRD version a BITB-371 chart needs is **additive-compatible** with the live v1 CRDs (a CRD roll-forward affects the v1 controller too, until decommission); the v2 release's controller RBAC lands namespaced in `kubeopencode-v2-system` (matching the v1 controller's namespaced-Role pattern, `role-controller.yaml`). Do not assume — inspect before install.
2. **Sessions readability on 2.4.2** — upstream's `v1-migration.bun.ts`
   covers its own DB path; our sessions-PVC storage shape is not verified
   against it. Gate: scratch 2.4.2 boot against a copied sessions tree.
3. **Sessions-PVC mount path** — controller-rendered, not pinned in this
   repo; verify with `kubectl describe pod` before scripting the copy.
4. **Cutover surface** — hosts/clients/mobile each need explicit repointing;
   nothing in-cluster redirects automatically.
5. **Two controllers, one CRD family** — if the 2.x-capable release ships new
   CRD versions, that is a cluster-level change; verify additive compatibility
   or gate the v1 decommission on it.

## 12. Corrections log (vs. the earlier draft of this file)

The previous "Deployment & Infrastructure Strategy" described: a
`production` vs `v2-migration` namespace pair (neither exists), percentage
canary via "Nginx or Istio" (the cluster runs a single traefik Ingress, no
mesh, no weights), a "PostgreSQL schema" migration via
`packages/core/src/database/v1-migration.bun.ts` (that path is in the upstream
opencode monorepo, not here, and opencode session state is not our app's
Postgres), and a rollback that "points Ingress traffic back" (wrong unit).
It also presented v2 object/plural config forms as *required* — per BITB-370
Phase-1 finding 3 they are post-cutover options only. This version replaces
all of it with the verified, owner-approved sequencing.
