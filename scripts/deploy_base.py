#!/usr/bin/env python3
"""Print the commit of the last successful main deploy (BITB-465).

The deploy workflow diffs against this commit, not ``HEAD~1``: when merges land
close together GitHub cancels the waiting deploy runs, and a one-commit diff
forgets everything they contained (migrations, image builds, seeding).

stdin: the GitHub "list workflow runs" response for ``azure-deploy.yml``, newest
first. A run's ``head_sha`` is the tip of main when it was triggered, which may
be newer than what it deployed, so the deployed commit is read from the run name
(``Deploy main @<sha>``). Prints nothing when no run qualifies; the workflow then
treats everything as changed.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from collections.abc import Callable

_RUN_NAME = re.compile(r"^Deploy main @([0-9a-f]{40})$")


def is_ancestor(sha: str) -> bool:
    """True when ``sha`` is in the history of the checked-out commit."""
    result = subprocess.run(
        ["git", "merge-base", "--is-ancestor", sha, "HEAD"], capture_output=True, check=False
    )
    return result.returncode == 0


def last_deployed_sha(runs: list[dict], in_history: Callable[[str], bool]) -> str | None:
    """The deployed commit of the latest successful run that HEAD descends from.

    "Latest" is by ``run_started_at``: the API lists runs by creation, but a re-run of an
    older deploy changes production after the newer-numbered runs did.
    """
    for run in sorted(runs, key=lambda r: r.get("run_started_at") or "", reverse=True):
        match = _RUN_NAME.match(run.get("display_title") or "")
        if run.get("conclusion") == "success" and match and in_history(match.group(1)):
            return match.group(1)
    return None


def main() -> int:
    sha = last_deployed_sha(json.load(sys.stdin)["workflow_runs"], is_ancestor)
    if sha:
        print(sha)
    return 0


if __name__ == "__main__":
    sys.exit(main())
