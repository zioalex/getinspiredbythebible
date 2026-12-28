# OpenShell trial (BITB-466)

A trial replacement for KubeOpenCode. Plan and phase gates:
[BITB-466](../../docs/BACKLOG_STORIES/BITB-466-openshell-agent-trial.md).

Needs Kubernetes 1.33+, a CNI that enforces `NetworkPolicy` (Cilium here), Landlock and Helm
(Helm 4 worked, although upstream documents Helm 3). Run on a machine with cluster access, from
this directory.

## Install

agent-sandbox first, pinned and checksummed:

```bash
curl -sfL https://github.com/kubernetes-sigs/agent-sandbox/releases/download/v1.0.15/sandbox.yaml -o agent-sandbox-v1.0.15.yaml
```

```bash
echo '6a53e333b2215da7e80ae64e540b19186ce4fe077faa49588964b36742aa48ac  agent-sandbox-v1.0.15.yaml' | sha256sum -c && kubectl apply -f agent-sandbox-v1.0.15.yaml
```

Then OpenShell:

```bash
helm upgrade --install openshell oci://quay.io/ai-openshell/charts/openshell --version 0.1.14 -n openshell --create-namespace -f values.yaml --wait
```

## CLI

Take `openshell-x86_64-unknown-linux-musl.tar.gz` from release v0.1.14 (SHA-256
`227cdf8cc2f02441002e8a4d5a85292acc2ee2dc83446233e6f14f57f64dbfbb`). Copy `ca.crt`, `tls.crt`
and `tls.key` from the `openshell-client-tls` secret into
`~/.config/openshell/gateways/k8s/mtls/` (mode 600; this is an admin credential). Then:

```bash
kubectl -n openshell port-forward svc/openshell 8080:8080
```

In a second terminal:

```bash
openshell gateway add https://127.0.0.1:8080 --local --name k8s
```

```bash
openshell status
```

## Test from a laptop

The short way, from a checkout of this repository (same requirements as below):

```bash
k8s/openshell/opencode.sh
```

It installs the CLI and certificate the first time, runs the port-forward, creates the sandbox `dev`
if needed, clones this repository into it and opens OpenCode there. On later runs it fast-forwards
the clone to the latest `main`, unless the clone is on another branch or has local edits.

A new sandbox uses the newest image published from `main` (BITB-506): the script looks up the newest
`main` commit that touched `k8s/openshell/image`, reads the OpenCode version from the Dockerfile
there and checks that `ghcr.io/zioalex/openshell-opencode:<version>-<sha>` exists. Right after a
merge that tag can be missing for a few minutes (the publish job is still running); the script then
says so and uses the last known image pinned in it. To choose the image yourself:

```bash
k8s/openshell/opencode.sh --image ghcr.io/zioalex/openshell-opencode:<tag>
```

`OPENSHELL_IMAGE=<ref> k8s/openshell/opencode.sh` does the same, and `--image` wins. The image only
applies when the sandbox is created: to move an existing sandbox to a new image, run
`k8s/openshell/opencode.sh rm` first. The workspace volume stays (see *Workspace volume*), so
the clone and the OpenCode sessions carry over to the new image.

Once the `github` provider holds the bot's token (see *GitHub provider*), the script attaches it,
adds a `fork` remote, makes `git push` go there and syncs the fork's `main` with this repository. It refuses, and detaches, a provider whose
profile differs in what it grants from `providers/github.yaml`. It cannot tell whose token is
stored. Open a pull request from inside the sandbox with
`gh api -X POST repos/zioalex/getinspiredbythebible/pulls -f head=vq-devbot0:<branch> -f base=main -f title='…'`.
Without that provider the sandbox has no token and cannot push.

**Cost:** inside the repository OpenCode reads its `opencode.json`, whose default model is paid.
Pick a `:free` model with `/models` if you do not want to be charged. The sandbox stays until `k8s/openshell/opencode.sh rm`; its files stay until `rm --purge`.
The manual steps below only start an empty sandbox.

## Workspace volume (BITB-511)

OpenShell gives each sandbox a volume for `/sandbox` and deletes it with the sandbox, which took
the clone, uncommitted work and OpenCode's sessions (`~/.local/share/opencode`) with it.
`opencode.sh` therefore creates a PVC of its own, `workspace-<sandbox>` (10Gi, `ReadWriteOnce`,
label `openshell.ai/sandbox-attachable: "true"`) in the `openshell` namespace, and mounts it over
`/sandbox/persist` when it creates the sandbox (the gateway reserves `/sandbox` itself, and the
volume name `workspace`). The clone lives in `/sandbox/persist/<repo>` and `~/.local/share/opencode`
is a link into the volume. It is not owned by the sandbox, so:

- `opencode.sh rm` deletes the sandbox and keeps the volume; the next `opencode.sh` makes a new
  sandbox with the same name on it and finds the clone and the sessions.
- `opencode.sh rm --purge` deletes the volume too (the only way to start from nothing).
- Back up the data with the node's volume backups; a PVC is not a backup.
- `OPENSHELL_NAMESPACE` and `OPENSHELL_WORKSPACE_SIZE` change the namespace and the size of a volume
  that does not exist yet. A volume's size is not changed afterwards by the script.

**One-time gateway change.** The gateway refuses caller-chosen mounts by default. `values.yaml` turns
them on (`server.drivers.kubernetes.allowDriverConfig`) and admits only a PVC that has the label
above. Apply it once, from this directory:

```bash
helm upgrade --install openshell oci://quay.io/ai-openshell/charts/openshell --version 0.1.14 -n openshell -f values.yaml --wait
```

A sandbox that already exists keeps its own volume: run `opencode.sh rm` once, then `opencode.sh`
(that last `rm` still deletes the old sandbox's files, so push what you need first).

The script makes the OpenCode data link on every start, because a new sandbox has a fresh home.
Anything outside `/sandbox/persist` and that link is lost with the sandbox.

For a Linux x86_64 laptop whose `kubectl` reaches the cluster. Run once, in an empty directory:

```bash
curl -sfLO https://github.com/ai-openshell/openshell/releases/download/v0.1.14/openshell-x86_64-unknown-linux-musl.tar.gz
```

```bash
echo '227cdf8cc2f02441002e8a4d5a85292acc2ee2dc83446233e6f14f57f64dbfbb  openshell-x86_64-unknown-linux-musl.tar.gz' | sha256sum -c && mkdir -p ~/.local/bin && tar -xzf openshell-x86_64-unknown-linux-musl.tar.gz -C ~/.local/bin openshell
```

Copy the client certificate. It is an admin credential for the gateway, so keep it private:

```bash
mkdir -p -m 700 ~/.config/openshell/gateways/k8s/mtls && for f in ca.crt tls.crt tls.key; do (umask 077; kubectl -n openshell get secret openshell-client-tls -o jsonpath="{.data.${f/./\\.}}" | base64 -d > ~/.config/openshell/gateways/k8s/mtls/$f); done
```

Then, each time, keep this running in one terminal:

```bash
kubectl -n openshell port-forward svc/openshell 8080:8080
```

In a second terminal (`gateway add` is needed only the first time):

```bash
openshell gateway add https://127.0.0.1:8080 --local --name k8s
```

```bash
openshell sandbox create --name test --from ghcr.io/zioalex/openshell-opencode:2.6.7-d31f4012177085bbe104051d02ddcf8d526a800f --provider openrouter
```

That opens a shell in the sandbox. There, ask a free model:

```bash
opencode run --standalone --model openrouter/z-ai/glm-5.3:free "Reply with exactly: PONG"
```

This manual sandbox can reach OpenRouter only: it has no GitHub access. Delete it when done:

```bash
openshell sandbox delete test
```

## Remove

```bash
helm uninstall openshell -n openshell
```

```bash
kubectl delete ns openshell && kubectl delete -f agent-sandbox-v1.0.15.yaml
```

## Sandbox image

`image/Dockerfile`: OpenCode 2.6.7, `gh` 2.96.0, git, Node 22 and Python 3.14, running as UID 1000
with `/sandbox` as home. `openshell-image.yml` builds and smoke-tests it on PRs that touch the image or the workflow and, on
`main` only, publishes `ghcr.io/zioalex/openshell-opencode:2.6.7-<commit sha>`. The package is public, so the cluster needs no
pull secret. `values.yaml` sets the sandbox UID to 1000 to match the image; with the chart default
(10001) the sandbox fails with `WorkspaceInitFailed`.

### Python toolchain (BITB-504)

The sandbox network policy denies PyPI, so the image carries everything the backend checks need
(sizes: about 250 MB of wheels, 650 MB of hook environments):

- `python3` is Python 3.14 (a standalone build in `/usr/local/python`, first on `PATH`), so `make venv`
  and `make setup-dev` build a working virtualenv.
- `/etc/pip.conf` points `pip` at `/usr/local/share/wheelhouse` with no index: the wheels for
  `api/requirements-dev.txt` and the tools `make setup-dev` installs unpinned (`dev-tools.txt`).
  `pip install` of anything else fails with "No matching distribution".
- `/usr/local/share/pre-commit-cache` holds the hook environments for `.pre-commit-config.yaml`
  (Python and Node hooks), prepared at build time; `~/.cache/pre-commit` links to it.

Everything sits under `/usr/local` and is read-only: OpenShell's default filesystem policy makes
only `/usr` (and `/lib`, `/bin`, `/etc`) readable, and `openshell sandbox exec` sessions do not
inherit the image's `ENV`, so the settings are files, not variables.

The build proves this as UID 1000, with a clean environment, no index and a closed proxy: a fresh virtualenv installs
both requirement sets, the tool versions print, and `pre-commit run` passes on a sample file.

The build context cannot see the repository, so `requirements.txt`, `requirements-dev.txt` and
`pre-commit-config.yaml` in `image/` are byte-identical copies of `api/requirements.txt`,
`api/requirements-dev.txt` and `.pre-commit-config.yaml`, and `dev-tools.txt` lists the tools
the Makefile installs. `api/tests/test_openshell_image_inputs.py` (backend CI) fails when a copy
differs. Update a copy with `cp`, e.g. `cp api/requirements.txt k8s/openshell/image/requirements.txt`;
the image workflow then rebuilds. The guard test runs in the backend job, which a pull request that only edits `k8s/openshell/image/` or only a root original does not trigger; CI for those changes is the image workflow. A baked wheelhouse is a snapshot: a dependency bump is not
available in a sandbox until the image is rebuilt and the sandbox restarted, and CI stays the final
gate.

What runs in a sandbox: backend unit tests that need no database (`make venv`, the installs of
`make setup-dev`, `pytest`), `ruff`, `black`, `mypy`, `bandit` and `pre-commit`. What still needs
the network or another host: the database-backed tests (no PostgreSQL with pgvector), the
frontend suite (npm registry), Android (Gradle downloads), iOS (macOS) and the `eslint` hook
(needs `frontend/node_modules`). `hadolint-docker` is excluded in the config and `az-lint` skips
itself without the `az` CLI. `make setup-dev` itself ends with
`npm install`, which fails offline: run its steps individually (`make venv`, then the two
`pip install` lines).

### OpenCode plugins (BITB-521)

OpenCode downloads npm plugins on first use, and the sandbox refuses the npm registry. Without the
plugin the sandbox shows "Plugin failed to load" (`NpmInstallFailedError` in
`~/.local/share/opencode/log/opencode.log`) and `fallback_models` does nothing. The image therefore
carries the npm plugin of `opencode.json` in `/usr/local/share/opencode-plugins`, and `opencode.sh`
links it into `~/.cache/opencode/npm` on every start. The image build proves that it starts offline.

To change the version, edit it in `scripts/generate-opencode-config.py` (then regenerate
`opencode.json`) and in `OPENCODE_PLUGIN` in `image/Dockerfile`; `scripts/test_openshell_opencode.py`
fails when they differ. An existing sandbox keeps its old image: once the new one is published, run
`opencode.sh rm`, then `opencode.sh`.

## OpenRouter provider

With the port-forward running, import the profile once, then create the provider from a key held
in an environment variable (never type the key on the command line):

```bash
openshell provider profile import -f providers/openrouter.yaml --global
```

```bash
OPENROUTER_API_KEY="$(kubectl -n kubeopencode-system get secret openrouter-api-key -o jsonpath='{.data.openrouter-api-key}' | base64 -d)" openshell provider create --name openrouter --type openrouter --from-existing
```

Attach it with `openshell sandbox create ... --provider openrouter`. The sandbox sees a
placeholder, not the key.

## OpenCode and GitHub Copilot providers (BITB-508)

The sandbox refuses every host no attached provider opens. Selecting an OpenCode Zen model such as
"Iceman Free" without the `opencode` provider fails with `ECONNREFUSED` and
`NET:REFUSE ... DENIED models.opencode.ai [reason:policy_dns_ineligible]` in the sandbox log.
Import each profile once, as for OpenRouter, then create the provider from a key held in an
environment variable (`read -rs OPENCODE_API_KEY; export OPENCODE_API_KEY`):

```bash
openshell provider profile import -f providers/opencode.yaml --global
openshell provider create --name opencode --type opencode --from-existing
```

GitHub Copilot is separate from the `github` provider (which pushes to the bot fork): it opens only
the Copilot inference hosts and `GET /copilot_internal/**` on `api.github.com`.

OpenCode reads the token from `COPILOT_GITHUB_TOKEN` (checked in the 2.6.7 binary the image
installs). Use the OAuth token that OpenCode's own GitHub Copilot login stores (`gho_...`), of an
account with Copilot access; a classic personal access token did not work. Log in on your own
computer, not in the sandbox: the device login needs `POST`s to `github.com`, which the sandbox
refuses with `ECONNREFUSED`.

```bash
opencode auth login
```

OpenCode 2 stores the login in `~/.local/share/opencode/opencode.db`. Load the token into the
variable without printing it:

```bash
export COPILOT_GITHUB_TOKEN="$(sqlite3 -readonly ~/.local/share/opencode/opencode.db "SELECT json_extract(value,'\$.refresh') FROM credential WHERE integration_id='github-copilot' AND active=1;")"
```

Check it with the request OpenCode itself makes; `200` means GitHub accepts it. (Do not test with
`/copilot_internal/v2/token`: OpenCode does not call it, and it refuses this token with 403.)

```bash
curl -s -o /dev/null -w "%{http_code}\n" -H "Authorization: Bearer $COPILOT_GITHUB_TOKEN" https://api.github.com/copilot_internal/user
```

Then, with the port-forward running (`kubectl -n openshell port-forward svc/openshell 8080:8080`;
`connection refused` from `openshell` means it is not):

```bash
openshell provider profile import -f providers/github-copilot.yaml --global
openshell provider create --name github-copilot --type github-copilot --from-existing
unset COPILOT_GITHUB_TOKEN
```

A profile imported before 2026-12-28 names the wrong variable (`GITHUB_COPILOT_TOKEN`), which
OpenCode ignores: delete the provider and the profile, then import again.

`opencode.sh` attaches either provider to a NEW sandbox when the gateway has it. Attach to an
existing sandbox with `openshell sandbox provider attach dev opencode --wait` (likewise
`github-copilot`). The Copilot profile is not yet proven against a live sandbox: check the log for
`NET:REFUSE` after the first run and add any host it names. As with the other profiles, importing
does not overwrite an existing one: delete the provider and profile first to change it.

## GitHub provider

Use the token of the bot account (below), never a personal one. Import `providers/github.yaml` as
above, then run `openshell provider create --name github --type github --from-existing` with
`GITHUB_TOKEN` set from a hidden prompt (`read -rs GITHUB_TOKEN; export GITHUB_TOKEN`). The profile
allows push to `vq-devbot0/getinspiredbythebible` only, pull-request edits on this repository,
syncing the fork with this repository (`merge-upstream`, BITB-500), and no API merge into this
repository.

Importing does not overwrite a profile that already exists, so an older `github` profile keeps its
old push rule. Delete the provider and the profile first
(`openshell provider delete github`, `openshell provider profile delete github --global`), then
import, and check the push path with `openshell provider profile export github --global`.

Attach it only when it holds the bot's token: a separate account that can push only to its own
fork is what the BITB-466 gate asks for. Inside a sandbox, run `gh auth setup-git` so that
`git push` can authenticate.

## Bot account and fork

With its own account and fork, the agent pushes only to the fork and opens pull requests from
there (BITB-467). GitHub allows one free machine account next to a personal one.

1. In a private browser window, create the account at <https://github.com/signup>. Use another
   email address (a `+bot` alias usually works) and a username that shows it is a bot. Turn on
   two-factor authentication under **Settings → Password and authentication** and keep the
   recovery codes.
2. Signed in as the bot, open <https://github.com/zioalex/getinspiredbythebible/fork> and create the
   fork under the same name. Do **not** add the bot as a collaborator on this repository.
3. Still as the bot, open <https://github.com/settings/tokens/new>: name `openshell-agent`, expiry
   90 days, scope `public_repo` only (no `workflow`). Keep it in a password manager; never put it
   in a file, an issue or a chat.
4. The bot is `vq-devbot0`; `providers/github.yaml` allows push to its fork only. For another
   account, change the two `git-receive-pack` paths there.
5. Store the token as the `github` provider (see *GitHub provider* above; if a provider with that
   name already exists, delete it first) and attach it to a throwaway sandbox.
6. Once the bot works, revoke the personal fine-grained token at
   <https://github.com/settings/personal-access-tokens> and make sure no copy stays in OpenShell.

## Fork sync and CI on the bot's pull requests

**Fork sync (BITB-500, BITB-503).** The bot's token has no `workflow` scope, so GitHub refuses
both a `git push` and GitHub's own fork sync (`merge-upstream`, HTTP 422) whenever they would bring
a change under `.github/workflows/` into the fork (tested 2026-12-26). A branch based on a newer
`main` than the fork's can be refused for the same reason. Two things keep the fork current:

- `.github/workflows/sync-bot-fork.yml` syncs the fork's `main` after every merge to `main`, and
  on demand (Actions → **Sync bot fork** → **Run workflow**). It uses the repository secret
  `BOT_FORK_SYNC_TOKEN`: a fine-grained token created by `vq-devbot0` at
  <https://github.com/settings/personal-access-tokens/new>, repository access limited to
  `vq-devbot0/getinspiredbythebible`, permissions **Contents** and **Workflows** read and write,
  nothing else. It never goes into the sandbox, so the agent still cannot change workflow files.
  When it expires, create a new one the same way and replace the secret; record the new expiry
  in `docs/secrets-inventory.yaml`.
- `opencode.sh` also runs the sync with the bot's own token on every start; that covers every
  change except workflow files. Inside the sandbox, the same command is:

```bash
gh api -X POST repos/vq-devbot0/getinspiredbythebible/merge-upstream -f branch=main
```

It fails with 409 on a merge conflict; if the fork's `main` has commits of its own, it adds a merge
commit there. Keep work on branches, never on the fork's `main`. After changing
`providers/github.yaml`, re-import the profile (see *GitHub provider*): the gateway keeps the old
one, and `opencode.sh` then refuses to use the provider. Detach it from every sandbox first
(`openshell sandbox provider detach dev github --wait`): a provider still attached cannot be
deleted.

**CI without manual approval.** GitHub holds the workflows of a fork pull request at
**Approve and run** while its author is a first-time contributor. The loosest setting skips this
only for accounts that are not new to GitHub, and the bot's account is new. It ends once one of the
author's pull requests is merged.

1. Open <https://github.com/zioalex/getinspiredbythebible/settings/actions>. Under
   **Approval for running fork pull request workflows from contributors**, choose
   **Require approval for first-time contributors** (not *all external contributors*) and save.
2. Approve the runs on one bot pull request, review it and merge it.
3. The next pull request from `vq-devbot0` runs its workflows without approval. Jobs in the
   `pr-secrets` environment still wait for your review, and fork pull requests still get no secrets.

Fork pull requests are not labelled with their kind (`pr-kind.yml` labels same-repository pull
requests only, BITB-501).
