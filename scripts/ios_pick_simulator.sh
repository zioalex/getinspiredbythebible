#!/usr/bin/env bash
# BITB-087, BITB-428: pick an iPhone or iPad simulator that really exists on this Mac / CI runner.
#
# Usage: ios_pick_simulator.sh [iphone|ipad]   (default: iphone)
#
# Prints the simulator UDID on stdout (and the choice on stderr). Used by `make ios-app-test`
# and the `App build and test (macOS)` job in .github/workflows/ios-ci.yml.
#
# Selection: only available devices of the requested family, on the newest iOS runtime that is at
# least 17.0 and not newer than the selected Xcode's iphonesimulator SDK (numeric comparison,
# so iOS 18.10 beats 18.2). Set IOS_SIMULATOR_UDID (iphone) or IOS_IPAD_SIMULATOR_UDID (ipad) to
# force a specific device.
set -euo pipefail

family="${1:-iphone}"
case "${family}" in
  iphone)
    forced="${IOS_SIMULATOR_UDID:-}"
    forced_name="IOS_SIMULATOR_UDID"
    ;;
  ipad)
    forced="${IOS_IPAD_SIMULATOR_UDID:-}"
    forced_name="IOS_IPAD_SIMULATOR_UDID"
    ;;
  *)
    echo "usage: ios_pick_simulator.sh [iphone|ipad]" >&2
    exit 2
    ;;
esac

if [ -n "${forced}" ]; then
  echo "Using ${forced_name} from the environment: ${forced}" >&2
  echo "${forced}"
  exit 0
fi

sdk_version="$(xcrun --sdk iphonesimulator --show-sdk-version)"
devices_json="$(xcrun simctl list devices available --json)"

FAMILY="${family}" SDK_VERSION="${sdk_version}" DEVICES_JSON="${devices_json}" python3 - <<'PY'
import json
import os
import sys

MIN_RUNTIME = (17, 0)
FAMILY = os.environ["FAMILY"]
PREFIX = "iPad" if FAMILY == "ipad" else "iPhone"


def version_of(text):
    parts = []
    for piece in text.replace("-", ".").split("."):
        if not piece.isdigit():
            break
        parts.append(int(piece))
    return tuple(parts)


sdk = version_of(os.environ["SDK_VERSION"])
devices = json.loads(os.environ["DEVICES_JSON"])["devices"]

candidates = []
for runtime, entries in devices.items():
    marker = "SimRuntime.iOS-"
    if marker not in runtime:
        continue
    version = version_of(runtime.split(marker, 1)[1])
    if not version or version < MIN_RUNTIME or version[:2] > sdk[:2]:
        continue
    for device in entries:
        if device.get("isAvailable") is False:
            continue
        if not device.get("name", "").startswith(PREFIX):
            continue
        candidates.append((version, device["name"], device["udid"]))

if not candidates:
    sys.stderr.write(
        "ios_pick_simulator: no available "
        + PREFIX
        + " simulator on an iOS runtime between 17.0 and "
        + os.environ["SDK_VERSION"]
        + " (the selected Xcode's SDK). Install a simulator runtime in Xcode.\n"
    )
    sys.exit(1)

candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
version, name, udid = candidates[0]
sys.stderr.write("ios_pick_simulator: %s (iOS %s) %s\n" % (name, ".".join(map(str, version)), udid))
print(udid)
PY
