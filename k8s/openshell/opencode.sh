#!/usr/bin/env bash
# One command to get OpenCode running in an OpenShell sandbox (BITB-466).
#   ./opencode.sh                 open OpenCode (sets everything up on the first run)
#   ./opencode.sh bash            run something else in the sandbox
#   ./opencode.sh rm              delete the sandbox and its files
# Needs Linux x86_64 and a kubectl whose current context reaches the cluster.
# SANDBOX=<name> selects another sandbox (default: dev).
set -euo pipefail

VERSION=0.1.14
CLI_SHA256=227cdf8cc2f02441002e8a4d5a85292acc2ee2dc83446233e6f14f57f64dbfbb
IMAGE=${OPENSHELL_IMAGE:-ghcr.io/zioalex/openshell-opencode:2.6.7-d31f4012177085bbe104051d02ddcf8d526a800f}
SANDBOX=${SANDBOX:-dev}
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

[ $# -gt 0 ] || set -- opencode --standalone
openshell sandbox exec --name "$SANDBOX" -- "$@"
