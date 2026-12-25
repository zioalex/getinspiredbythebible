#!/usr/bin/env bash
# One command to get OpenCode running in an OpenShell sandbox (BITB-466).
#   ./opencode.sh                 open OpenCode (sets everything up on the first run)
#   ./opencode.sh bash            run something else in the sandbox
#   ./opencode.sh rm              delete the sandbox and its files
# Needs Linux x86_64 and a kubectl whose current context reaches the cluster.
# SANDBOX=<name> selects another sandbox (default: dev).
# The sandbox gets a clone of this repository. Without a `github` provider on the gateway it has no
# token and cannot push. With one (BITB-467, the bot account) it is attached, and the clone gets a
# `fork` remote that `git push` uses.
set -euo pipefail

VERSION=0.1.14
CLI_SHA256=227cdf8cc2f02441002e8a4d5a85292acc2ee2dc83446233e6f14f57f64dbfbb
IMAGE=${OPENSHELL_IMAGE:-ghcr.io/zioalex/openshell-opencode:2.6.7-d31f4012177085bbe104051d02ddcf8d526a800f}
SANDBOX=${SANDBOX:-dev}
REPO=zioalex/getinspiredbythebible
REPO_DIR=/sandbox/${REPO##*/}
BOT=vq-devbot0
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

if [ "${1:-}" = rm ]; then
    openshell sandbox delete "$SANDBOX"
    exit
fi

if openshell sandbox get "$SANDBOX" >/dev/null 2>&1; then
    # A no-op for a running sandbox; wakes a stopped one.
    openshell sandbox start "$SANDBOX" >/dev/null 2>&1 || true
else
    openshell sandbox create --name "$SANDBOX" --from "$IMAGE" --provider openrouter \
        --detach -- sleep infinity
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
fi

# Exit 0 only if the profile on stdin allows no write beyond those of providers/github.yaml.
profile_is_limited() {
    python3 -I -c '
import json, sys

bot, repo = sys.argv[1:]
name = repo.split("/")[1]
writes = {
    ("api.github.com", "POST", f"/repos/{repo}/pulls"),
    ("api.github.com", "PATCH", f"/repos/{repo}/pulls/*"),
    ("github.com", "POST", "/**/git-upload-pack"),
    ("github.com", "POST", f"/{bot}/{name}.git/git-receive-pack"),
    ("github.com", "POST", f"/{bot}/{name}/git-receive-pack"),
}
known = {"host", "port", "protocol", "access", "enforcement", "path", "rules"}
for end in json.load(sys.stdin)["endpoints"]:
    assert set(end) <= known and end["host"] in ("api.github.com", "github.com")
    assert end["port"] == 443 and end["enforcement"] == "enforce"
    assert end["protocol"] in ("rest", "graphql")
    if "rules" not in end:
        assert end["access"] == "read-only"
        continue
    assert end["protocol"] == "rest" and "access" not in end
    for rule in end["rules"]:
        assert set(rule) == {"allow"} and set(rule["allow"]) == {"method", "path"}
        method, path = rule["allow"]["method"], rule["allow"]["path"]
        assert method in ("GET", "HEAD", "OPTIONS") or (end["host"], method, path) in writes
' "$BOT" "$REPO" 2>/dev/null
}

# A provider may use a workspace profile or the global one, so every one that exists must pass.
github_provider_is_safe() {
    local scope profile found=""
    openshell provider get github | sed 's/\x1b\[[0-9;]*m//g' | grep -qE '^ *Type: github$' || return 1
    for scope in "" --global; do
        profile=$(openshell provider profile export github -o json ${scope:+"$scope"} 2>/dev/null) || continue
        profile_is_limited <<<"$profile" || return 1
        found=yes
    done
    [ -n "$found" ]
}

if openshell provider get github >/dev/null 2>&1; then
    attached=""
    if openshell sandbox provider list "$SANDBOX" -o json | grep -qE '"name": *"github"'; then
        attached=yes
    fi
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
    else
        echo "Not using the github provider: its profile allows more than providers/github.yaml." >&2
        if [ -n "$attached" ]; then
            openshell sandbox provider detach "$SANDBOX" github --wait
        fi
    fi
fi

[ $# -gt 0 ] || set -- opencode --standalone
openshell sandbox exec --name "$SANDBOX" --workdir "$REPO_DIR" -- "$@"
