#!/usr/bin/env bash
# Android 7 compatibility check on a running emulator (BITB-522): install the app, start it, run one test class.
#
# Usage: android_api_compat.sh APP_APK TEST_APK TEST_CLASS LOG_DIR
#
# `connectedDebugAndroidTest` installed the app a second time over the running one, and that install sometimes hung
# until the job failed. Here each APK is installed once. An install that hits the time limit is tried once more; an
# install the device refuses, a failed start and a failed test are never repeated.
#
# LOG_DIR/logcat.txt holds the device log, LOG_DIR/install-hang-*.txt the device state at each hang.
# INSTALL_TIMEOUT and TEST_TIMEOUT are in seconds.
set -euo pipefail

if [ $# -ne 4 ]; then
  echo "usage: $0 APP_APK TEST_APK TEST_CLASS LOG_DIR" >&2
  exit 2
fi
app_apk=$1 test_apk=$2 test_class=$3 log_dir=$4
install_timeout=${INSTALL_TIMEOUT:-120}
test_timeout=${TEST_TIMEOUT:-180}
app_id=org.voxquieta.debug
hangs=0

mkdir -p "$log_dir"
adb logcat -v threadtime >"$log_dir/logcat.txt" 2>&1 &
logcat_pid=$!

# The artifact needs a download, so the job log gets the part that explains a failure.
finish() {
  local rc=$?
  kill "$logcat_pid" 2>/dev/null || true
  echo "::group::Native crashes in the device log"
  grep -aE 'Fatal signal|F DEBUG +:' "$log_dir/logcat.txt" | head -n 60 || echo "none"
  echo "::endgroup::"
  if [ "$rc" -ne 0 ] || [ "$hangs" -gt 0 ]; then
    echo "::group::End of the device log"
    tail -n 200 "$log_dir/logcat.txt"
    echo "::endgroup::"
  fi
  exit "$rc"
}
trap finish EXIT

record_hang() {
  hangs=$((hangs + 1))
  local out="$log_dir/install-hang-$hangs.txt" cmd
  for cmd in "ps" "df" "cat /proc/meminfo" "dumpsys package installs" "dumpsys activity processes"; do
    {
      echo "== $cmd"
      timeout -k 5 15 adb shell "$cmd" </dev/null || echo "(no answer)"
    } >>"$out" 2>&1
  done
}

install_apk() {
  local apk=$1 attempt rc
  for attempt in 1 2; do
    rc=0
    timeout -k 5 "$install_timeout" adb install -r -t "$apk" </dev/null || rc=$?
    if [ "$rc" -eq 0 ]; then
      return 0
    fi
    # 124: time limit reached. 137: it also ignored the first signal.
    if [ "$rc" -ne 124 ] && [ "$rc" -ne 137 ]; then
      echo "::error::The device refused to install $(basename "$apk") (exit code $rc); not retried"
      return 1
    fi
    echo "::warning::Installing $(basename "$apk") hung for ${install_timeout}s (attempt $attempt of 2, BITB-522)"
    record_hang
  done
  echo "::error::Installing $(basename "$apk") hung twice; see the device log artifact"
  return 1
}

install_apk "$app_apk"

start=$(timeout -k 5 60 adb shell am start -W -n "$app_id/org.voxquieta.app.MainActivity" </dev/null | tr -d '\r')
echo "$start"
if ! grep -q '^Status: ok$' <<<"$start"; then
  echo "::error::The app did not start"
  exit 1
fi

install_apk "$test_apk"

# `am instrument` exits 0 even when a test fails, so the result line decides.
result=$(timeout -k 5 "$test_timeout" adb shell am instrument -w -e class "$test_class" \
  "$app_id.test/org.voxquieta.app.HiltTestRunner" </dev/null | tr -d '\r') || result+=$'\n(am instrument failed or timed out)'
echo "$result"
if ! grep -qE '^OK \([1-9][0-9]* tests?\)$' <<<"$result"; then
  echo "::error::$test_class did not pass; not retried"
  exit 1
fi
