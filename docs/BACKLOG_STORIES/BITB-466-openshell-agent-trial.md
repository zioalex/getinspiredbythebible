---
id: BITB-466
status: todo
priority: P1
kind: spike
size: L
created: 2026-12-23
prs: [1478, 1479, 1486, 1488, 1489]
follow_ups: [BITB-467]
---

# BITB-466: Trial OpenShell + OpenCode 2 as the replacement for KubeOpenCode

## User story

As the owner, I want an always-on coding agent in my k3s cluster that does not depend on
KubeOpenCode (archived upstream on 2026-12-01), so that I can keep working from a browser or a
terminal with the agent unable to read my real API keys.

## Decisions (owner, 2026-12-23)

- **Bar:** full replacement, not only an isolation demo.
- **Access:** browser over Tailscale, and terminal.
- **Models:** OpenRouter only to start. GitHub Copilot and OpenCode Zen are added later, once the
  trial works end to end.
- **Old agents:** `default-wf2` and `default-wf3` are both suspended during the trial.

## What is known, and what is not

Checked 2026-12-23: the server is k3s v1.36.4 (OpenShell needs 1.33+), and Landlock is active.
OpenShell is at v0.1.14. Its docs say a PVC keeps `/sandbox` across pod restarts, that a long-running
service can be exposed through the gateway, and that it ships example profiles for OpenRouter,
Copilot and GitHub. Nothing has been installed. Each of these is **unverified** and is a phase
gate below: `NetworkPolicy` enforcement, the footprint on 2 CPUs, whether the sandbox comes back
by itself after a node reboot, and browser access over Tailscale. Left for later: Copilot with
OpenCode (the shipped profile targets the Copilot CLI) and a Zen profile (none ships).

## Plan

Each phase ends with a gate. A failed gate stops the trial; record why and go to *Rollback*.

### Phase 0: make room, lose nothing (owner)

1. Push or copy off `wf2`'s volume everything that exists only there: the worktrees with
   uncommitted or unpushed work (including `bitb-370-opencode-2x`).
2. Back up `wf2`'s session database (`/data/sessions/opencode.db` and its `-wal` file).
3. Suspend both agents (`spec.suspend: true`). Do not delete them or their volumes.
4. Record free CPU and memory (`kubectl describe node`, `free -h`).

**Done 2026-12-22.** Both agents suspended. `wf2`'s workspace (without dependencies and caches,
entry count matching the volume) and session database are archived in
`~/openshell-trial-backup/` on the node. The archive is on the same disk host as the volumes, so
it does not protect against losing the node. With the agents suspended: 400m CPU (20%) and
396Mi memory (3%) requested, 10Gi available; `/home` 5.9G free.

### Phase 1: install

1. Install agent-sandbox at a pinned version (not `latest`).
2. Install the OpenShell chart at v0.1.14 in its own namespace, with CPU and memory requests and
   limits (the chart sets none) and `enable_gateway_service_auth = true`.
3. Install the CLI on the machine you work from, over Tailscale.

**Gate:** pods Ready, idle footprint recorded, and a test pod proves `NetworkPolicy` blocks both
ingress and egress.

**Done 2026-12-22, gate passed.** agent-sandbox v1.0.15 and OpenShell 0.1.14 installed, CLI on
the node authenticated over mTLS. A temporary namespace showed both ingress and egress blocked by
`NetworkPolicy` (Cilium 1.19.5) and restored on removal. Idle: gateway 21Mi, sandbox controller
13Mi, node 2% CPU and 17% memory. No sandbox or supervisor pod exists yet, so their footprint is
still unmeasured. See `k8s/openshell/`.

### Phase 2: image

A pinned image (never `latest`) with OpenCode 2 (2.6.7 or later), git, gh, Node 22 and Python,
running as a non-root user with `/sandbox` as workspace. Start from
`k8s/kubeopencode/dev-image/`. Files go in a new `k8s/openshell/`.

**Gate:** a throwaway sandbox starts and `opencode run` answers from one free OpenRouter model.

**Done 2026-12-23.** A sandbox from the published image started (UID 1000, OpenCode 2.6.7,
writable `/sandbox`) after setting `server.sandboxUid: 1000`. `opencode run` with
`openrouter/z-ai/glm-5.3:free` answered after 7 retries on "Provider returned error", about 65s in
total. Idle the sandbox used 5Mi; after the run 210Mi, its supervisor 19Mi.

Seen for Phase 3: the sandbox holds only a key placeholder; `curl` to openrouter.ai is refused
(not in the profile's `binaries`; a `curl` started by OpenCode itself is allowed, because the
policy also matches parent processes); `models.opencode.ai` (model catalog) is denied and the run works
without it.

### Phase 3: credentials and policy

Note: in our image `opencode` resolves to `/usr/local/lib/node_modules/@opencode/cli/bin/opencode.exe`,
so the profile's `binaries` must name that path, not only `/usr/local/bin/opencode`.

1. One provider per credential, starting with OpenRouter. Copy and edit the shipped profile so
   `binaries` names the paths in our image.
2. GitHub: a fine-grained token limited to this repository. The shipped profile is read-only;
   add only what is needed to push a branch and open a PR.
3. Start from deny-all egress and approve what the work needs, including package registries.
   Commit the resulting policy to `k8s/openshell/`.
4. Protect `main` on GitHub. A network rule cannot tell which branch a push targets.

**Gate:** OpenRouter answers; inside the sandbox no real key is readable in the
environment or on disk; a request to a host outside the policy fails.

**Gate before the GitHub provider is attached (2026-12-23 review):** a network policy cannot limit
which refs a push writes or what CI then runs. Either the agent works from a separate account that
can only push to its own fork, or the repository first restricts tags, CI secrets on pull requests
and stale approvals.

Chosen 2026-12-23: restrict the repository now; the separate account follows in BITB-467.
Accepted limits: CI's OpenRouter key and `GOOGLE_SERVICES_JSON` stay readable by PR code, and a
branch pushed at an old commit runs that commit's workflows.
**Unproven risk, decide before the token is attached:** the Azure secrets are still repository
secrets, so a PR that puts back an older, ungated copy of the deploy workflow might receive them.
Moving them into protected environments would close this.

- [x] Owner step: environment `pr-secrets` with the owner as required reviewer.
- [x] Owner step: environment `play-store` with the owner as required reviewer. `KEY_ALIAS`,
      `KEY_PASSWORD`, `KEYSTORE_PASSWORD` and `GOOGLE_PLAY_JSON_KEY` live there and were removed from
      repository secrets (2026-12-23, after a passing `validate` run), so a tag on an old commit
      cannot sign or publish. `KEYSTORE_FILE` stays a repository secret: the owner has no local copy.
- [ ] Owner step: recover or reset the Android upload key and keep a backup outside GitHub.
- [x] Owner step: in the `PR` ruleset, dismiss stale approvals and require approval of the last push.
- [ ] Owner step: a spending limit on the OpenRouter key that CI uses.

### Phase 4: always on, and reachable

Note: browser login to a service URL also needs `service_auth_login_origins`, which is empty by
default.

1. Run `opencode serve` as the sandbox's main process and expose it.
2. Reach the web UI over Tailscale only (no public route), with authentication on the gateway
   and on OpenCode. Connect from a terminal as well.
3. Reuse the agent definitions from `.opencode/`. OpenCode 2 reads the V1 config; plugins do
   not run unchanged, so `task-reliability` is left out of the trial and noted as a gap.
   (BITB-472 has since ported it to OpenCode 2.)

**Gate:** browser and terminal both work from a second device.

### Phase 5: prove it

- A real small task: change, tests, branch pushed, PR opened.
- Reboot the node. The agent comes back without manual steps, with workspace and sessions.
- Three working days of normal use. Record peak memory, CPU, restarts and every policy denial.

## Acceptance criteria

- [ ] Every phase gate passed, or the failing one is recorded with evidence
- [ ] The real task reached an open PR from inside the sandbox
- [ ] The agent survived a node reboot with workspace and sessions
- [ ] No real API key readable inside the sandbox
- [ ] Footprint recorded and acceptable on the node
- [ ] Decision recorded: switch, keep trialling, or fall back to a plain StatefulSet
- [x] Owner step: Phase 0 (save work, back up, suspend both agents)
- [ ] Owner step: create the fine-grained GitHub token and provide an OpenRouter key
- [ ] Owner step: run the cluster commands, or approve them from an attached machine

## Rollback

`helm uninstall` OpenShell, delete its namespaces and agent-sandbox, then set
`spec.suspend: false` on the two agents. Their volumes are never touched by the trial.

## Out of scope

Porting `task-reliability`, deleting KubeOpenCode, and moving `desktop`. If the trial passes,
those become new stories, BITB-370 is superseded, and BITB-282, BITB-462 and BITB-463 no
longer apply.
