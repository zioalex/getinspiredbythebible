#!/usr/bin/env bash
# Open / close the production Postgres firewall for one GitHub runner (BITB-468).
#
# The server only admits "Azure services" (AllowAzureServices), and some GitHub runners are not
# counted as such, so their connections time out. `open` adds a temporary rule for this runner's
# egress address only when the server is not reachable; `close` removes it again. Rules that a
# killed job leaves behind are swept by .github/workflows/db-firewall-cleanup.yml.
#
# Usage: bash ci_db_firewall.sh open|close
# Env: DB_HOST, RESOURCE_GROUP, RUNNER_TEMP, GITHUB_RUN_ID, GITHUB_RUN_ATTEMPT, GITHUB_JOB,
#      RULE_SUFFIX (optional, tells matrix legs apart). Needs a logged-in `az`.
#
# Retries also stop at a time budget, so a slow az ends with the script's own message before the
# workflow step timeout (open: 15 min, close: 5 min) kills it.
#
# az is called directly (no retry wrapper) so that `make az-lint` sees each command.
set -uo pipefail

DB_HOST="${DB_HOST:-}"
RULE_FILE="${RUNNER_TEMP:?}/db-firewall-rule"
server="${DB_HOST%%.*}"

# True when the database port accepts a TCP connection from this runner.
probe() {
  # shellcheck disable=SC2016  # $1 is expanded by the inner bash
  timeout 5 bash -c 'exec 3<>"/dev/tcp/$1/5432"' _ "$DB_HOST" 2>/dev/null
}

# Short random pause between az attempts: matrix legs update the same server at the same time.
jitter() {
  sleep $((10 + RANDOM % 20))
}

is_ipv4() {
  local octet
  [[ $1 =~ ^([0-9]{1,3})\.([0-9]{1,3})\.([0-9]{1,3})\.([0-9]{1,3})$ ]] || return 1
  for octet in "${BASH_REMATCH[@]:1}"; do
    ((10#$octet <= 255)) || return 1
  done
}

# Print this runner's egress IPv4 address, or nothing.
egress_ip() {
  local url ip
  for url in https://api.ipify.org https://ifconfig.me; do
    ip=$(curl -4 -fsS --max-time 10 "$url") || continue
    if is_ipv4 "$ip"; then
      printf '%s\n' "$ip"
      return 0
    fi
  done
  return 1
}

open_firewall() {
  local ip name attempt created started

  if [ -z "$DB_HOST" ]; then
    echo "::error::DB firewall: DB_HOST is empty"
    exit 1
  fi

  ip=$(egress_ip) || ip=""
  echo "DB firewall: runner egress address is ${ip:-unknown}"

  for attempt in 1 2; do
    if probe; then
      echo "DB firewall: reachable without a rule (egress ${ip:-unknown})"
      exit 0
    fi
    [ "$attempt" -lt 2 ] && sleep 5
  done

  if [ -z "$ip" ]; then
    echo "::error::DB firewall: the database is not reachable and the egress address is unknown"
    exit 1
  fi

  name="gha-$(date +%s)-${GITHUB_RUN_ID:?}-${GITHUB_RUN_ATTEMPT:?}-${GITHUB_JOB:?}"
  [ -n "${RULE_SUFFIX:-}" ] && name="${name}-${RULE_SUFFIX}"
  name="${name//[^A-Za-z0-9-]/-}"
  name="${name:0:128}"

  # Recorded before az runs, so `close` also removes a rule whose create call failed half-way.
  printf '%s\n' "$name" >"$RULE_FILE" || exit 1
  started=$SECONDS
  created=""
  for attempt in {1..10}; do
    if az postgres flexible-server firewall-rule create \
      --resource-group "${RESOURCE_GROUP:?}" \
      --server-name "$server" \
      --name "$name" \
      --start-ip-address "$ip" \
      --end-ip-address "$ip" \
      --output none; then
      created=yes
      break
    fi
    echo "DB firewall: creating rule $name failed (attempt $attempt of 10)"
    ((SECONDS - started < 360)) || break
    [ "$attempt" -lt 10 ] && jitter
  done
  if [ -z "$created" ]; then
    echo "::error::DB firewall: could not create rule $name for egress $ip"
    exit 1
  fi

  for attempt in {1..30}; do
    if probe; then
      echo "::notice::DB firewall: egress $ip was blocked, reachable after rule $name ($((SECONDS - started))s)"
      exit 0
    fi
    [ "$attempt" -lt 30 ] && sleep 5
  done
  echo "::error::DB firewall: still not reachable from egress $ip after creating rule $name"
  exit 1
}

close_firewall() {
  local rule attempt

  [ -f "$RULE_FILE" ] || exit 0
  rule=$(<"$RULE_FILE")

  for attempt in {1..5}; do
    if az postgres flexible-server firewall-rule delete \
      --resource-group "${RESOURCE_GROUP:?}" \
      --server-name "$server" \
      --name "$rule" \
      --yes; then
      echo "DB firewall: removed rule $rule"
      exit 0
    fi
    echo "DB firewall: deleting rule $rule failed (attempt $attempt of 5)"
    ((SECONDS < 180)) || break
    [ "$attempt" -lt 5 ] && jitter
  done
  echo "::warning::DB firewall: could not delete rule $rule; db-firewall-cleanup.yml will sweep it"
  exit 0
}

case "${1:-}" in
  open) open_firewall ;;
  close) close_firewall ;;
  *)
    echo "usage: $0 open|close" >&2
    exit 2
    ;;
esac
