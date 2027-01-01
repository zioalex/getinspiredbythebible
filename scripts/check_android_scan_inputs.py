#!/usr/bin/env python3
"""Check that the Android CVE scan will see the libraries of the release build (BITB-530).

Reads the list written by scripts/android_release_libraries.init.gradle. Every listed file must be
a non-empty .jar or .aar inside the scanned directory, and there must be enough of them. Only listed
files are counted, so unrelated jars left in the Gradle cache cannot make the check pass.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# The release build had about 220 libraries on 2026-12-31. Lower this only after a deliberate
# removal of libraries.
MIN_LIBRARIES = 150


def problems(listed: list[str], scan_dir: Path, minimum: int) -> list[str]:
    root = scan_dir.resolve()
    found: list[str] = []
    good: set[Path] = set()
    for line in listed:
        path = Path(line).resolve()
        if path.suffix not in {".jar", ".aar"}:
            found.append(f"not a .jar or .aar: {line}")
        elif not path.is_relative_to(root):
            found.append(f"outside the scanned directory {scan_dir}: {line}")
        elif not path.is_file() or path.stat().st_size == 0:
            found.append(f"missing or empty: {line}")
        else:
            good.add(path)
    if len(good) < minimum:
        found.append(f"only {len(good)} release libraries, expected at least {minimum}")
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--list", required=True, type=Path, help="file with one path per line")
    parser.add_argument("--scan-dir", required=True, type=Path)
    parser.add_argument("--minimum", type=int, default=MIN_LIBRARIES)
    args = parser.parse_args(argv)

    if not args.list.is_file():
        print(f"::error::the list of release libraries was not written: {args.list}")
        return 1
    listed = [line.strip() for line in args.list.read_text().splitlines() if line.strip()]
    found = problems(listed, args.scan_dir, args.minimum)
    for problem in found:
        print(f"::error::{problem}")
    if found:
        return 1
    print(f"The scan covers all {len(listed)} release libraries.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
