#!/usr/bin/env bash
# BITB-087 / BITB-059: guard against a fourth verse-reference parser.
#
# The iOS client must never detect verse references itself: citations come from the server's
# `citations` spans (BITB-086) and are located by their verified offsets or by literal text search. This script fails if
# any iOS app/package Swift source (tests excluded: Tests/ and *Tests/ directories such as
# ios/App/VoxQuietaTests) uses a regular-expression API or a
# chapter:verse regex literal.
#
# Usage:
#   scripts/check_ios_no_verse_regex.sh              scan ios/ in the repository
#   scripts/check_ios_no_verse_regex.sh DIR          scan DIR instead
#   scripts/check_ios_no_verse_regex.sh --self-test  prove the guard catches seeded violations
set -euo pipefail

# One grep -E pattern per banned construct (case-sensitive).
PATTERNS=(
  'NSRegularExpression'
  '\.regularExpression'
  '(^|[^[:alnum:]_])Regex([(<]|Builder)'
  'NSDataDetector'
  '(^|[^[:alnum:]_])MATCHES([^[:alnum:]_]|$)'
  '#+/[^/]+/#+'
  '/[^/]*(\\d|\[0-9\])[^/]*(:|：|\[:)[^/]*(\\d|\[0-9\])[^/]*/'
)

# Prints every violation under $1 and returns 1 when there is at least one.
scan_dir() {
  local root="$1"
  local found=0
  local file pattern
  while IFS= read -r -d '' file; do
    for pattern in "${PATTERNS[@]}"; do
      if grep -nHE -e "$pattern" "$file"; then
        found=1
      fi
    done
  done < <(find "$root" -type f -name '*.swift' \
    -not -path '*Tests/*' -not -path '*/.build/*' -not -path '*/DerivedData/*' -print0)
  return "$found"
}

TMP_DIR=""
cleanup() {
  if [ -n "$TMP_DIR" ]; then
    rm -rf "$TMP_DIR"
  fi
}

self_test() {
  TMP_DIR="$(mktemp -d)"
  trap cleanup EXIT
  local failures=0
  local index=0
  local line dir

  # Each seeded line must be caught when it appears in an app/package source file.
  local seeds=(
    'let r = try NSRegularExpression(pattern: "x")'
    'let t = s.range(of: "a", options: .regularExpression)'
    'let r = try Regex("a")'
    'let r: Regex<Substring>? = nil'
    'let r = /(\d+):(\d+)/'
    'let r = /[0-9]+:[0-9]+/'
    'let r = #/a+/#'
    'import RegexBuilder'
    'let d = try NSDataDetector(types: 0)'
    'let p = NSPredicate(format: "SELF MATCHES %@", x)'
  )
  for line in "${seeds[@]}"; do
    index=$((index + 1))
    dir="$TMP_DIR/seed$index/Sources/Pkg"
    mkdir -p "$dir"
    printf '%s\n' "$line" >"$dir/Bad.swift"
    if scan_dir "$TMP_DIR/seed$index" >/dev/null; then
      echo "self-test FAIL: not caught: $line" >&2
      failures=$((failures + 1))
    fi
  done

  # Clean sources (including normal division and literal search) must pass.
  dir="$TMP_DIR/clean/Sources/Pkg"
  mkdir -p "$dir"
  {
    echo 'let half = total / 2 / 3'
    echo 'let r = message.range(of: span.text, options: .literal)'
    echo 'let ratio = "3:16"'
    echo 'let path = "/x/3:16/"'
    echo 'let note = "RegexLikeName is fine"'
  } >"$dir/Good.swift"
  if ! scan_dir "$TMP_DIR/clean" >/dev/null; then
    echo "self-test FAIL: clean sources were flagged" >&2
    failures=$((failures + 1))
  fi

  # Tests are excluded: a violation under Tests/ must not fail the scan.
  dir="$TMP_DIR/tests-only/Tests/PkgTests"
  mkdir -p "$dir"
  printf '%s\n' 'let r = try NSRegularExpression(pattern: "x")' >"$dir/Ok.swift"
  if ! scan_dir "$TMP_DIR/tests-only" >/dev/null; then
    echo "self-test FAIL: Tests/ must be excluded" >&2
    failures=$((failures + 1))
  fi

  # The app target (ios/App/VoxQuieta, BITB-087 slice 2) is scanned; its *Tests directory is not.
  dir="$TMP_DIR/app/App/VoxQuieta/Data"
  mkdir -p "$dir"
  printf '%s\n' 'let r = try NSRegularExpression(pattern: "x")' >"$dir/Bad.swift"
  if scan_dir "$TMP_DIR/app" >/dev/null; then
    echo "self-test FAIL: app target violation not caught" >&2
    failures=$((failures + 1))
  fi
  dir="$TMP_DIR/app-tests/App/VoxQuietaTests"
  mkdir -p "$dir"
  printf '%s\n' 'let r = try NSRegularExpression(pattern: "x")' >"$dir/Ok.swift"
  if ! scan_dir "$TMP_DIR/app-tests" >/dev/null; then
    echo "self-test FAIL: *Tests directories must be excluded" >&2
    failures=$((failures + 1))
  fi

  if [ "$failures" -ne 0 ]; then
    echo "check_ios_no_verse_regex self-test: $failures failure(s)" >&2
    return 1
  fi
  echo "check_ios_no_verse_regex self-test: ok (${#seeds[@]} seeded violations caught, clean sources and Tests/ pass)"
}

main() {
  if [ "${1:-}" = "--self-test" ]; then
    self_test
    return
  fi
  local root="${1:-}"
  if [ -z "$root" ]; then
    root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/ios"
  fi
  if [ ! -d "$root" ]; then
    echo "check_ios_no_verse_regex: directory not found: $root" >&2
    return 2
  fi
  if scan_dir "$root"; then
    echo "check_ios_no_verse_regex: ok (no regex use in iOS sources)"
  else
    echo "check_ios_no_verse_regex: FAILED. iOS sources must not parse verse references;" >&2
    echo "use the server citation spans and literal search (see ios/README.md)." >&2
    return 1
  fi
}

main "$@"
