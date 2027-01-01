---
id: BITB-427
status: done
priority: P2
kind: chore
size: S
created: 2026-12-17
prs: [1437, 1550, 1589]
follow_ups: [BITB-382, BITB-567]
depends_on: [BITB-280]
---

# BITB-427: opencode Live Config Gate Intermittently Dies in the Scratch Boot (Exit 143)

**Bug.** The `opencode Live Config Gate` job (`opencode-ci.yml`, BITB-280) fails intermittently on PRs
that change no opencode config or plugin file. A PR blocked by it cannot merge until someone
re-runs the job, and the failure message does not say why.

**Why it runs on an iOS PR at all.** The workflow's `paths:` filter includes `Makefile` (and
`k8s/kubeopencode/**` and others), not only `.opencode/**` and `opencode.json`. PR #1430 edits
`Makefile` (a new `ios-test` target), so the whole workflow, live gate included, runs. That is the
filter working as written; whether `Makefile` belongs in it is a design question for this story
(see acceptance criteria).

**Evidence (2026-12-17, PR #1430, run 50047618461, head `daee4cd6`).**

- #1430 changes zero files under `.opencode/`, `opencode.json` or
  `scripts/generate-opencode-config.py`; it changes `Makefile` (an added `ios-test` target), which
  is why the workflow ran. The same gate passed on the same opencode files earlier the same day
  and on every other recent run except two (below).
- Run 1, step `[7/8]` scratch live boot: the first boot stalled before instance init
  ("known transient: npm plugin resolution", the gate's own warning); the gate's one retry then
  succeeded and step 7 passed. The selftest step then ended with `make: *** Terminated` and exit
  code 143 after about 172 s.
- Re-run of the failed job (the one allowed re-run): `[7/8]` of the *normal* live gate ended the
  same way, `make: *** Terminated`, exit 143, after about 142 s.
- Of the last 12 runs of the workflow, 10 succeeded in 4 to 10 minutes. The two failures were on
  2026-12-16 around 12:37 UTC (PR #1432) with the same pre-init stall, and later runs on the same
  files passed.

- Third kill (2026-12-17, PR #1432, run 50165012736, head `acb90d3d`): step `[7/8]` ended with
  `make: *** [Makefile:482: test-opencode-config-live] Terminated`, exit code 143, after about
  67 s. The three kill delays (about 172 s, 142 s and 67 s into the step) differ, so this is not a
  fixed timer. All three jobs had no `timeout-minutes` and no `concurrency` block; none reached the
  script's own 240 s boot limit.
- Reading the gate script (`scripts/test-opencode-config-live.py`): the scratch `opencode run` is
  launched with `start_new_session=True` and later killed with `os.killpg(os.getpgid(pid), SIGTERM)`
  (`_kill_process_group`), so a group kill aimed at the child should not reach `make`. This is a
  reading of the code, not a confirmed explanation; whether a pid-reuse race or something else
  sends the signal to `make` is part of what the first acceptance criterion must settle.

**What this does and does not show.**

- Both kills came **before** the script's own limit: `BOOT_TIMEOUT_S` is 240 s per boot attempt in
  `scripts/test-opencode-config-live.py`, and a boot that times out there reports its own message,
  not `Terminated`. The job has no `timeout-minutes` and no `concurrency` block in
  `opencode-ci.yml`. So the SIGTERM did not come from the gate's own timeout logic; who sent it is
  **not yet known** (a runner or Actions-side termination, the scratch opencode process signalling
  its process group, or something else). This must be established from the logs before any fix is
  chosen. Raising a timeout would not help if the kill arrives earlier.
- The pre-init stall (npm plugin resolution in a fresh scratch) is real and documented in the
  script, but a stall alone is handled by the retry; it is not proven to be the cause of the kills.

**Cause of the slow boot (found 2026-12-28).** OpenCode 1.18.31 installs `@opencode-ai/plugin` with npm
before instance init. The packages arrive within seconds; then npm's audit step finds advisories in
the dependency tree (`cross-spawn` 7.0.6 among others) and checks them against every published version
of `@opencode-ai/plugin` and `@opencode-ai/sdk` (about 28 MB of metadata each), on one CPU core at 100%.
Reproduced outside CI: a cold boot had not reached `message=init` after 285 s, past the gate's 240 s limit, and
took 22 s with `npm_config_audit=false`. Plain `npm i @opencode-ai/plugin@1.18.31` was stopped unfinished after
more than a minute and takes 7 s with `--no-audit`. This is the "known transient" stall.

**The kills.** Every recorded exit 143 fell inside a boot, and the runner reported "The runner has
received a shutdown signal" (also on `main`, 2026-12-03, 12-19 and 12-23). Memory is an unlikely cause: the boot stayed
near 1.1 GB for the whole 285 s (measured outside CI, not on a runner). Who sends the signal is still not known. The
fix removes the minutes of full load in which the kills happened; it does not prove they were caused by it.

**Decision on `Makefile` in the `paths:` filter.** It stays: the gate runs through Makefile targets
(`test-opencode-config-live`, `-selftest`, `verify-opencode-config`), so an edit there can break it, and a run is now
short.

**Acceptance criteria.**

- [x] moved to BITB-382, which counts green runs. The slow boot is explained above and BITB-567 removes it by
      moving the gate to OpenCode 2; who sent the signal was not found.
      Root cause of the exit-143 kill is identified from the job logs and, if needed, a reproduction
      (record who sent the signal and when relative to the boot), written up in this story.
- [x] Fix matched to the cause (audit off in the scratch environment, `timeout-minutes`, clear failure output). Candidates, only after the cause is known: pre-warm or cache the
      npm plugin resolution so the scratch boot does not depend on a cold fetch; give the job an
      explicit `timeout-minutes` and make the gate print a clear, labelled failure (which step,
      which phase, last log lines) instead of a bare `Terminated`; stop the scratch process from
      signalling the gate's own process group if that is the cause.
- [x] Decide whether `Makefile` (a file almost every PR touches) should stay in the workflow's
      `paths:` filter, or the gate should run only when a path that affects opencode loading
      changes. Record the decision and its reason; do not narrow the filter without checking what
      `make verify-opencode-config` and the gate read from the Makefile.
- [x] A failing boot or kill leaves an actionable message in the job log (step name, phase, elapsed
      time, last 20 log lines), not just exit code 143.
- [x] The gate still catches the 18:51 bug class: `make test-opencode-config-live` and
      `make test-opencode-config-live-selftest` pass, and the selftest still fails when the canary
      plugin is injected (BITB-280).
- [x] Unit tests cover any new logic in `scripts/test-opencode-config-live.py`, per the repo's
      testing rule, and `make test-opencode-plugin` stays green.
- [x] `k8s/kubeopencode/README.md` (pre-merge checklist for opencode config changes) is updated if
      the gate's behaviour or failure messages change.

**Out of scope.** Raising `BOOT_TIMEOUT_S` or adding blind retries before the cause is known, and
any change to the plugin or the pinned opencode version (they are not implicated).

**Note.** This is CI tooling, so the PR is a `chore:`, never `fix:` (see AGENTS.md, *Choosing the
right type*). Any change to `.opencode/**`, `opencode.json` or the generator needs the live-config
gate before pushing.
