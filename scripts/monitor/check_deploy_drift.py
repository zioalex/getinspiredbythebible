"""
Guard: production must contain the newest commit that touched api/ and frontend/.

BITB-067: a merged change can sit behind the `production` approval gate for hours
while production keeps serving the old image. This script reads the image tag each
Container App runs (azure-deploy.yml tags images with the deployed commit SHA) and
compares it with the newest commit in this checkout that touched the component.

BITB-576: azure-deploy.yml tags both images with the commit it deploys, whatever that
commit touched. So a component is up to date when the expected commit IS the deployed
commit or an ancestor of it, not only when the two are equal. The deployed commit must
also be on `main` (the checked-out commit or an ancestor of it): a branch deployed by hand
can contain the expected commit and still revert it. The checkout must be an up-to-date
`main` with the full history (`fetch-depth: 0`). A tag that is not a commit SHA, or a commit this
checkout does not know, is drift.

A mismatch is only reported once the expected commit is older than the threshold, so a
deploy that is still running does not alert.

Exit codes:
    0 — no drift. A component whose image or commit history cannot be read is skipped
        with a `::warning::` line and does not fail the run
    1 — drift, OR the guard cannot run (bad configuration, git failure)

The failure detail is also written to the path passed via --detail-out so the caller
(CI workflow) can include it in the alert message.

Environment (or flags):
    RESOURCE_GROUP           — resource group holding the apps (--resource-group)
    BACKEND_APP_NAME         — backend Container App (--backend-app)
    FRONTEND_APP_NAME        — frontend Container App (--frontend-app)
    DRIFT_THRESHOLD_MINUTES  — grace period for a deploy in flight (--threshold-minutes)
Flag only:
    --repo                   — git checkout to read (default: current directory)
"""

import argparse
import os
import re
import subprocess
import sys
import time

# Only a (short or full) commit SHA is handed to git: a tag or branch name such as
# v1.65.0 would otherwise resolve and hide what is really running.
_SHA = re.compile(r"[0-9a-fA-F]{7,40}")

FIX_HINT = (
    "A merged prod-affecting change has not reached production.\n"
    "Check for an azure-deploy run parked in the 'production' approval gate,\n"
    "or a deploy of a branch that is not main."
)


def image_tag(image: str) -> str:
    """The part after the last ':' (the whole string if there is none). Pure function."""
    return image.rpartition(":")[2]


def evaluate(
    label: str,
    expected: str,
    deployed: str,
    contained: bool,
    age_min: int,
    threshold_min: int,
) -> tuple[str, str]:
    """Return (state, message) with state "ok", "in-flight" or "drift". Pure function."""
    if contained:
        return "ok", f"OK: {label} runs {deployed[:12]}, which contains {expected[:12]}"
    if age_min < threshold_min:
        return "in-flight", (
            f"{label}: expected {expected[:12]} is only {age_min}m old — "
            "deploy likely in flight, not drift"
        )
    return "drift", (
        f"{label} drift: main expects {expected[:12]} ({age_min}m old), "
        f"production is running {deployed[:12]}"
    )


def fetch_image(app: str, resource_group: str) -> str:
    """The image a Container App runs, or "" if it cannot be read."""
    # One list literal, so scripts/check_az_commands.py can lint the whole command.
    cmd = [
        "az",
        "containerapp",
        "show",
        "--name",
        app,
        "--resource-group",
        resource_group,
        "--query",
        "properties.template.containers[0].image",
        "-o",
        "tsv",
    ]
    try:
        result = subprocess.run(cmd, check=False, capture_output=True, text=True)
    except OSError:
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def _git(repo: str, args: list[str]) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            ["git", "-C", repo, *args], check=False, capture_output=True, text=True
        )
    except OSError as exc:
        raise RuntimeError(f"git could not be executed: {exc}") from exc


def _git_output(repo: str, args: list[str]) -> str:
    result = _git(repo, args)
    if result.returncode != 0:
        raise RuntimeError(f"git {args[0]} failed: {result.stderr.strip()[:300]}")
    return result.stdout.strip()


def expected_commit(repo: str, path: str) -> str:
    """Newest commit that touched `path`, or "" if none did."""
    return _git_output(repo, ["log", "-1", "--format=%H", "--", path])


def contains(repo: str, deployed: str, expected: str) -> bool:
    """True if `deployed` is on the checked-out main and has `expected` in its history."""
    if not _SHA.fullmatch(deployed):
        return False
    # Exit 1 = not an ancestor, 128 = unknown commit. Neither proves containment.
    return all(
        _git(repo, ["merge-base", "--is-ancestor", older, newer]).returncode == 0
        for older, newer in ((expected, deployed), (deployed, "HEAD"))
    )


def check_component(
    label: str, app: str, path: str, resource_group: str, repo: str, threshold_min: int
) -> str:
    """Check one component, print its line and return the drift message ("" if none)."""
    image = fetch_image(app, resource_group)
    if not image:
        print(f"::warning::could not resolve deployed image for {app}; skipping {label}")
        return ""
    expected = expected_commit(repo, path)
    if not expected:
        print(f"::warning::no commit history for {path}; skipping {label}")
        return ""
    deployed = image_tag(image)
    committed = int(_git_output(repo, ["show", "-s", "--format=%ct", expected]))
    state, message = evaluate(
        label,
        expected,
        deployed,
        contains(repo, deployed, expected),
        (int(time.time()) - committed) // 60,
        threshold_min,
    )
    if state == "drift":
        return message
    print(message)
    return ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--resource-group", default=os.environ.get("RESOURCE_GROUP", ""))
    parser.add_argument("--backend-app", default=os.environ.get("BACKEND_APP_NAME", ""))
    parser.add_argument("--frontend-app", default=os.environ.get("FRONTEND_APP_NAME", ""))
    parser.add_argument(
        "--threshold-minutes", default=os.environ.get("DRIFT_THRESHOLD_MINUTES", "")
    )
    parser.add_argument("--repo", default=".")
    parser.add_argument("--detail-out", default=None)
    args = parser.parse_args(argv)

    try:
        if not args.resource_group:
            raise RuntimeError("no resource group given (--resource-group / RESOURCE_GROUP)")
        if not args.backend_app:
            raise RuntimeError("no backend app given (--backend-app / BACKEND_APP_NAME)")
        if not args.frontend_app:
            raise RuntimeError("no frontend app given (--frontend-app / FRONTEND_APP_NAME)")
        threshold = str(args.threshold_minutes).strip()
        if not re.fullmatch(r"[0-9]+", threshold):
            raise RuntimeError(
                "threshold missing or not a whole number of minutes "
                "(--threshold-minutes / DRIFT_THRESHOLD_MINUTES)"
            )
        components = [
            ("backend", args.backend_app, "api/"),
            ("frontend", args.frontend_app, "frontend/"),
        ]
        drift = [
            check_component(label, app, path, args.resource_group, args.repo, int(threshold))
            for label, app, path in components
        ]
        problems = [message for message in drift if message]
        hint = FIX_HINT
    except RuntimeError as exc:
        problems = [f"could not check deploy drift: {exc}"]
        hint = ""

    if not problems:
        return 0

    detail = "\n".join([*problems, "", hint]).rstrip()
    if args.detail_out:
        with open(args.detail_out, "w", encoding="utf-8") as fh:
            fh.write(detail + "\n")
    print(detail)
    return 1


if __name__ == "__main__":
    sys.exit(main())
