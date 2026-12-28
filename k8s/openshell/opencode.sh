#!/usr/bin/env bash
# One command to get OpenCode running in an OpenShell sandbox (BITB-466).
#   ./opencode.sh                 open OpenCode (sets everything up on the first run)
#                                 and updates an existing clone when that is safe
#   ./opencode.sh bash            run something else in the sandbox
#   ./opencode.sh rm              delete the sandbox; its workspace volume (the clone, OpenCode's
#                                 sessions) is kept and reused by the next sandbox of that name
#   ./opencode.sh rm --purge      delete the sandbox and its workspace volume (BITB-511)
#   ./opencode.sh --image <ref> ...   image for a NEW sandbox (OPENSHELL_IMAGE=<ref> does the same;
#                                 default: the newest image published from main, BITB-506)
# Needs Linux x86_64 and a kubectl whose current context reaches the cluster.
# SANDBOX=<name> selects another sandbox (default: dev).
# /sandbox/persist is a PVC of its own, workspace-<name> in OPENSHELL_NAMESPACE (default: openshell), created
# on first use (size: OPENSHELL_WORKSPACE_SIZE, default 10Gi). Needs the gateway setting in values.yaml.
# The sandbox gets a clone of this repository. Without a `github` provider on the gateway it has no
# token and cannot push. With one (BITB-467, the bot account) it is attached, the clone gets a
# `fork` remote that `git push` uses, and the fork's main is synced with this repository (BITB-500).
set -euo pipefail

VERSION=0.1.14
CLI_SHA256=227cdf8cc2f02441002e8a4d5a85292acc2ee2dc83446233e6f14f57f64dbfbb
# Last known image: used when the newest one cannot be found.
FALLBACK_IMAGE=ghcr.io/zioalex/openshell-opencode:2.6.7-d31f4012177085bbe104051d02ddcf8d526a800f
if [ "${1:-}" = --image ]; then
    [ -n "${2:-}" ] || { echo "--image needs an image reference." >&2; exit 2; }
    IMAGE=$2
    shift 2
elif [[ "${1:-}" == --image=?* ]]; then
    IMAGE=${1#--image=}
    shift
else
    IMAGE=${OPENSHELL_IMAGE:-}
fi
SANDBOX=${SANDBOX:-dev}
REPO=zioalex/getinspiredbythebible
# The gateway reserves /sandbox itself, so the volume is mounted below it (BITB-511).
PERSIST_DIR=/sandbox/persist
REPO_DIR=$PERSIST_DIR/${REPO##*/}
BOT=vq-devbot0
NAMESPACE=${OPENSHELL_NAMESPACE:-openshell}
WORKSPACE_PVC=workspace-$SANDBOX
WORKSPACE_SIZE=${OPENSHELL_WORKSPACE_SIZE:-10Gi}
# Fingerprint of the endpoints and binaries in providers/github.yaml.
PROFILE_SHA256=edf284a1398c16bd398987ef2b42b7bdeba998a092bef3077a44931bdca2e65c
FORK_URL=https://github.com/$BOT/${REPO##*/}.git
export PATH="$HOME/.local/bin:$PATH"
export OPENSHELL_GATEWAY=k8s
mtls="$HOME/.config/openshell/gateways/k8s/mtls"
work=$(mktemp -d)
pf=""
trap 'if [ -n "$pf" ]; then kill "$pf" 2>/dev/null || true; fi; rm -rf "$work"' EXIT

if ! command -v openshell >/dev/null; then
    echo "Installing the openshell CLI $VERSION..."
    tarball=openshell-x86_64-unknown-linux-musl.tar.gz
    curl -sfL -o "$work/$tarball" \
        "https://github.com/ai-openshell/openshell/releases/download/v$VERSION/$tarball"
    echo "$CLI_SHA256  $work/$tarball" | sha256sum -c - >/dev/null
    mkdir -p "$HOME/.local/bin"
    tar -xzf "$work/$tarball" -C "$HOME/.local/bin" openshell
fi

if [ ! -s "$mtls/ca.crt" ] || [ ! -s "$mtls/tls.crt" ] || [ ! -s "$mtls/tls.key" ]; then
    echo "Copying the gateway client certificate (an admin credential)..."
    (
        umask 077
        mkdir -p "$mtls"
        for f in ca.crt tls.crt tls.key; do
            kubectl -n openshell get secret openshell-client-tls \
                -o jsonpath="{.data.${f/./\\.}}" | base64 -d >"$mtls/$f"
        done
    )
fi

# Reuse a port-forward that is already running.
if ! (exec 3<>/dev/tcp/127.0.0.1/8080) 2>/dev/null; then
    kubectl -n openshell port-forward svc/openshell 8080:8080 >/dev/null 2>&1 &
    pf=$!
fi

if ! openshell gateway list 2>/dev/null | grep -qw k8s; then
    openshell gateway add https://127.0.0.1:8080 --local --name k8s
fi

for attempt in $(seq 1 30); do
    openshell sandbox list >/dev/null 2>&1 && break
    if [ "$attempt" = 30 ]; then
        echo "Cannot reach the OpenShell gateway. Check: kubectl -n openshell get pods" >&2
        echo "Also check that nothing else uses port 8080. If the certificate was renewed," >&2
        echo "delete $mtls and run again." >&2
        exit 1
    fi
    sleep 1
done

# The tag of the newest image that openshell-image.yml published from main: the workflow tags it
# <OpenCode version>-<commit sha>, and runs for pushes to main that change k8s/openshell/image.
# Prints the image; on failure says why on stderr and returns 1.
latest_image() {
    local image_path="${REPO%%/*}/openshell-opencode" sha version token accept
    sha=$(curl -sf --max-time 20 \
        "https://api.github.com/repos/$REPO/commits?sha=main&path=k8s/openshell/image&per_page=1" |
        python3 -I -c 'import json, sys; print(json.load(sys.stdin)[0]["sha"])' 2>/dev/null) || sha=""
    if [[ ! "$sha" =~ ^[0-9a-f]{40}$ ]]; then
        echo "Could not look up the newest image commit on GitHub." >&2
        return 1
    fi
    version=$(curl -sf --max-time 20 \
        "https://raw.githubusercontent.com/$REPO/$sha/k8s/openshell/image/Dockerfile" |
        sed -n 's/^ARG OPENCODE_VERSION=//p') || version=""
    if [[ ! "$version" =~ ^[0-9][0-9.]*$ ]]; then
        echo "Could not read the OpenCode version of image commit ${sha:0:12}." >&2
        return 1
    fi
    token=$(curl -sf --max-time 20 "https://ghcr.io/token?scope=repository:$image_path:pull" |
        python3 -I -c 'import json, sys; print(json.load(sys.stdin)["token"])' 2>/dev/null) || token=""
    accept="application/vnd.oci.image.index.v1+json,application/vnd.oci.image.manifest.v1+json"
    accept+=",application/vnd.docker.distribution.manifest.list.v2+json"
    accept+=",application/vnd.docker.distribution.manifest.v2+json"
    if [ -z "$token" ] || ! curl -sfI --max-time 20 -H "Authorization: Bearer $token" \
        -H "Accept: $accept" \
        "https://ghcr.io/v2/$image_path/manifests/$version-$sha" >/dev/null; then
        echo "The image for ${sha:0:12} is not in the registry (yet): its publish job may still be running." >&2
        return 1
    fi
    echo "ghcr.io/$image_path:$version-$sha"
}

# BITB-511: the sandbox's own workspace volume is deleted with it, so /sandbox is a PVC that is
# created here and never owned by the sandbox. The gateway admits it through its label.
ensure_workspace_pvc() {
    if kubectl -n "$NAMESPACE" get pvc "$WORKSPACE_PVC" >/dev/null 2>&1; then
        return
    fi
    echo "Creating the workspace volume $WORKSPACE_PVC ($WORKSPACE_SIZE)..."
    kubectl -n "$NAMESPACE" apply -f - <<EOF
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: $WORKSPACE_PVC
  labels:
    openshell.ai/sandbox-attachable: "true"
spec:
  accessModes: [ReadWriteOnce]
  resources:
    requests:
      storage: $WORKSPACE_SIZE
EOF
}

if [ "${1:-}" = rm ]; then
    if [ -n "${2:-}" ] && [ "$2" != --purge ]; then
        echo "Unknown option for rm: $2 (only --purge is accepted)." >&2
        exit 2
    fi
    openshell sandbox delete "$SANDBOX"
    if [ "${2:-}" = --purge ]; then
        kubectl -n "$NAMESPACE" delete pvc "$WORKSPACE_PVC" --ignore-not-found
    else
        echo "Kept the workspace volume $WORKSPACE_PVC; 'rm --purge' deletes it too."
    fi
    exit
fi

if openshell sandbox get "$SANDBOX" >/dev/null 2>&1; then
    # A no-op for a running sandbox; wakes a stopped one.
    openshell sandbox start "$SANDBOX" >/dev/null 2>&1 || true
    if [ -n "$IMAGE" ]; then
        echo "Sandbox $SANDBOX already exists, so --image/OPENSHELL_IMAGE is ignored; run '$0 rm' first." >&2
    fi
else
    if [ -z "$IMAGE" ]; then
        if IMAGE=$(latest_image); then
            echo "Using the newest sandbox image: $IMAGE"
        else
            IMAGE=$FALLBACK_IMAGE
            echo "Using the last known sandbox image instead: $IMAGE (choose one with --image)." >&2
        fi
    else
        echo "Using the sandbox image: $IMAGE"
    fi
    ensure_workspace_pvc
    # Inference providers: openrouter always; opencode and github-copilot (BITB-508) only when the
    # gateway has them, so a gateway without those providers still creates the sandbox.
    providers=(--provider openrouter)
    for extra in opencode github-copilot; do
        if openshell provider get "$extra" >/dev/null 2>&1; then
            providers+=(--provider "$extra")
        fi
    done
    # The mount must be writable (read-only is the default). The gateway rejects the name
    # "workspace" and the mount path /sandbox: both are reserved for its own volume.
    driver_config=$(printf '{"kubernetes":{"volumes":[{"name":"persistent-sandbox","persistent_volume_claim":{"claim_name":"%s","read_only":false}}],"containers":{"agent":{"volume_mounts":[{"name":"persistent-sandbox","mount_path":"%s","read_only":false}]}}}}' "$WORKSPACE_PVC" "$PERSIST_DIR")
    openshell sandbox create --name "$SANDBOX" --from "$IMAGE" "${providers[@]}" \
        --driver-config-json "$driver_config" --detach -- sleep infinity
fi

if ! openshell sandbox exec --name "$SANDBOX" -- test -d "$REPO_DIR/.git" >/dev/null 2>&1; then
    echo "Cloning $REPO (read-only)..."
    rule=(--rule-name repo_read --binary /usr/bin/git --wait)
    # Two calls: OpenShell does not accept a new endpoint and a new rule in one update.
    openshell policy update "$SANDBOX" "${rule[@]}" \
        --add-endpoint github.com:443:read-only:rest:enforce
    openshell policy update "$SANDBOX" "${rule[@]}" \
        --add-allow "github.com:443:POST:/$REPO.git/git-upload-pack"
    # Clone aside and move into place, so that an interrupted clone is not mistaken for a good one.
    # shellcheck disable=SC2016 # expanded inside the sandbox
    openshell sandbox exec --name "$SANDBOX" -- sh -c \
        'rm -rf "$2.partial" && git clone --quiet --depth 50 "$1" "$2.partial" && mv -T "$2.partial" "$2"' \
        sh "https://github.com/$REPO.git" "$REPO_DIR"
else
    # Fast-forward only, and only a main without local edits: work in progress is never touched.
    # shellcheck disable=SC2016 # expanded inside the sandbox
    update='cd "$1" || exit 1
if [ "$(git symbolic-ref --quiet --short HEAD)" != main ] || [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    echo "Not updating the clone: it is not on a main without local edits."
elif ! { git fetch --quiet origin main && git merge --quiet --ff-only FETCH_HEAD; }; then
    echo "Could not update the clone; it is left as it was."
fi'
    openshell sandbox exec --name "$SANDBOX" -- sh -c "$update" sh "$REPO_DIR" ||
        echo "Could not update the clone; continuing with it as it is."
fi

# Exit 0 only if the profile on stdin grants exactly what providers/github.yaml grants. Comparing
# rule by rule was fooled twice, so any difference refuses. A test keeps the fingerprint current.
profile_is_committed() {
    python3 -I -c '
import hashlib, json, sys

profile = json.load(sys.stdin)
known = {"id", "display_name", "description", "category", "credentials", "endpoints", "binaries",
         "inference_capable", "discovery",
         # Added by the gateway to every export.
         "resource_version", "source", "scope"}
assert set(profile) <= known
granted = json.dumps([profile["endpoints"], profile["binaries"]], sort_keys=True)
assert hashlib.sha256(granted.encode()).hexdigest() == sys.argv[1]
' "$PROFILE_SHA256" 2>/dev/null
}

# A provider may use a workspace profile or the global one, so both lookups must succeed and match.
github_provider_is_safe() {
    local scope profile
    openshell provider get github | sed 's/\x1b\[[0-9;]*m//g' | grep -qE '^ *Type: github$' || return 1
    for scope in "" --global; do
        profile=$(openshell provider profile export github -o json ${scope:+"$scope"}) || return 1
        profile_is_committed <<<"$profile" || return 1
    done
}

# Look at the sandbox first: an attached token must be checked even if the provider lookup fails.
# Assigned on its own line, so that a failed listing stops the script.
listed=$(openshell sandbox provider list "$SANDBOX" -o json)
attached=""
if grep -qE '"name": *"github"' <<<"$listed"; then
    attached=yes
fi

if [ -n "$attached" ] || openshell provider get github >/dev/null 2>&1; then
    if github_provider_is_safe; then
        if [ -z "$attached" ]; then
            echo "Attaching the bot's GitHub token..."
            openshell sandbox provider attach "$SANDBOX" github --wait
        fi
        # shellcheck disable=SC2016 # expanded inside the sandbox
        openshell sandbox exec --name "$SANDBOX" -- sh -c \
            'gh auth setup-git && { git -C "$1" remote get-url fork >/dev/null 2>&1 || git -C "$1" remote add fork "$2"; } && git -C "$1" config remote.pushDefault fork' \
            sh "$REPO_DIR" "$FORK_URL" ||
            echo "Could not set up the fork remote; run again to retry." >&2
        # GitHub's own fork sync. With the bot's token it is refused (422) when the fork lacks a
        # change under .github/workflows (BITB-500); sync-bot-fork.yml covers those after each
        # merge (BITB-503). It fails (409) on a merge conflict.
        openshell sandbox exec --name "$SANDBOX" -- gh api --silent -X POST \
            "repos/$BOT/${REPO##*/}/merge-upstream" -f branch=main ||
            echo "Could not sync the fork's main with $REPO; see k8s/openshell/README.md." >&2
    else
        echo "Not using the github provider: its profile is not the one in providers/github.yaml." >&2
        if [ -n "$attached" ]; then
            openshell sandbox provider detach "$SANDBOX" github --wait
        fi
    fi
fi

# OpenCode's sessions (~/.local/share/opencode) live on the persistent volume through a link, made
# on every start because a new sandbox has a fresh home (BITB-511). Idempotent; a failure is only a
# warning (sessions then stay in the sandbox and are lost with it).
# shellcheck disable=SC2016 # expanded inside the sandbox
openshell sandbox exec --name "$SANDBOX" -- sh -c \
    'mkdir -p "$1/opencode" "$HOME/.local/share" && rm -rf "$HOME/.local/share/opencode" &&
     ln -sfn "$1/opencode" "$HOME/.local/share/opencode"' sh "$PERSIST_DIR" ||
    echo "Could not link OpenCode's data to the volume; its sessions will not survive 'rm'." >&2

# The image links ~/.cache/pre-commit to its baked hook environments (idempotent; a failure is
# only a warning).
# shellcheck disable=SC2016 # expanded inside the sandbox
openshell sandbox exec --name "$SANDBOX" -- sh -c \
    'mkdir -p "$HOME/.cache" && ln -sfn /usr/local/share/pre-commit-cache "$HOME/.cache/pre-commit"' ||
    echo "Could not restore the pre-commit cache link; pre-commit hooks may not work offline." >&2

# Same for the OpenCode plugins baked into the image: the sandbox cannot download them (BITB-521).
# A failed download leaves an empty directory where the link belongs, so that is replaced. Images
# from before BITB-521 have none, and nothing happens.
# shellcheck disable=SC2016 # expanded inside the sandbox
openshell sandbox exec --name "$SANDBOX" -- sh -c \
    'cache="$HOME/.cache/opencode/npm"
for plugin in "$1"/*; do
    [ -d "$plugin" ] || continue
    link="$cache/${plugin##*/}"
    mkdir -p "$cache" && rm -rf "$link" && ln -s "$plugin" "$link" || exit 1
done' sh /usr/local/share/opencode-plugins ||
    echo "Could not link the baked OpenCode plugins; fallback models may not work." >&2

[ $# -gt 0 ] || set -- opencode --standalone
openshell sandbox exec --name "$SANDBOX" --workdir "$REPO_DIR" -- "$@"
