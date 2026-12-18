#!/usr/bin/env python3
"""Classify a pull request by the product kind of the stories it implements (BITB-366).

Every PR title names the backlog stories it implements (`BITB-NNN`). Each story's front matter
carries a `kind` (feature, nfr, fix, chore, spike) and optionally a release `milestone` (BITB-368,
docs/backlog/LEGEND.md). This script reads the title, finds those stories in the checked-out tree
and decides:

* the PR's kind (one per PR: a PR delivers one outcome) -> the workflow applies `kind/<kind>`;
* the PR's milestone (`R1`, ...) -> the workflow assigns the GitHub milestone `R1: <outcome>`;
* whether the conventional-commit type fits the kind. The type drives the version bump and the
  CHANGELOG; the kind says what the change means for the product. Agent and CI tooling filed as
  `fix(opencode)` lands in the user-facing release notes, so `chore`/`spike` work may not use
  `feat`/`fix`.

With ``--body`` (the PR description; always passed by the workflow) it also checks what the PR
declares (BITB-420), so "merged" and "done" can no longer be told apart only by reading diffs:

* ``Completes: BITB-NNN`` or ``Part of: BITB-NNN`` for every story in the title. A completed story
  must be ``done``/``cancelled`` in this PR with no unticked acceptance criteria (an item that
  moved to another story says ``moved to BITB-NNN``); a story the PR is only part of stays open.
* ``Release train: R<n>`` (the stories' milestone) or ``none``. Product work (feature, nfr, fix)
  must be on a train: its stories need ``milestone: R<n>``. Chore/spike work without a milestone
  declares ``none``.
* With ``--pr-number``: each declared story lists this PR in ``prs:``, so a merge records itself.

Bot PRs (Dependabot, GitHub Actions) and release-please Release PRs are skipped: they implement no
story. A story created before the `kind` cut-over (backlog.KIND_REQUIRED_FROM) that still has no
kind only produces a warning, so PRs opened before this check existed are not turned red.

Usage (see .github/workflows/pr-kind.yml):

    python3 scripts/pr_kind.py --title "fix(api): ... (BITB-321)" --author someone \
        [--head-ref branch] [--body "$PR_BODY" --pr-number 1415] [--json] \
        [--github-output "$GITHUB_OUTPUT"]

Exit codes: 0 = OK (warnings allowed), 1 = the PR breaks a rule. Stdlib only.
Tests: python -m pytest scripts/test_pr_kind.py -v
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import backlog  # noqa: E402

# Which conventional-commit types each kind may use (docs/backlog/LEGEND.md). `revert` and
# `merge` describe how a change landed, not what it is, so they fit every kind.
ALLOWED_TYPES: dict[str, frozenset[str]] = {
    "feature": frozenset({"feat"}),
    "nfr": frozenset({"feat", "fix", "perf"}),
    "fix": frozenset({"fix"}),
    "chore": frozenset({"chore", "ci", "build", "docs", "test", "refactor", "style"}),
    "spike": frozenset({"chore", "docs"}),
}
ANY_KIND_TYPES = frozenset({"revert", "merge"})
# `docs(backlog): ...` only records a story's status or results (e.g. closing BITB-307 after its
# fix shipped); it changes no product behaviour and stays out of the user notes, so it fits a
# story of any kind.
BOOKKEEPING_SCOPE = "backlog"

# Open, non-draft PRs labelled with a product kind before a new one is a warning (owner, 2026-11-26;
# to be revisited). Read by the workflow so the number lives in one place.
WIP_LIMIT = 8

# BITB-420: what a PR description declares. Lines look like "- **Completes:** BITB-294" (the
# template) or "Part of: BITB-321, BITB-419"; markdown emphasis and list markers are ignored.
_DECLARATION_RE = re.compile(r"^(completes|part of|release train)\s*:\s*(.*)$", re.IGNORECASE)
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_TRAIN_RE = re.compile(r"^(R[1-9]\d*|none)\b", re.IGNORECASE)
NO_TRAIN = "none"

_TITLE_RE = re.compile(r"^(?P<type>[a-z]+)(?:\((?P<scope>[^)]*)\))?!?: (?P<subject>.+)$")
_RELEASE_PLEASE_PREFIX = "release-please--"
# BITB-378: the "Draft user release notes" workflow opens its PRs from release-notes--v<version>.
_USER_NOTES_PREFIX = "release-notes--"


@dataclass
class Result:
    skip: bool = False
    kind: str = ""
    milestone: str = ""
    commit_type: str = ""
    release_train: str = ""
    stories: list[str] = field(default_factory=list)
    completes: list[str] = field(default_factory=list)
    part_of: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def is_product(self) -> bool:
        return self.kind in backlog.PRODUCT_KINDS


def is_automation(author: str, head_ref: str) -> bool:
    """Bot PRs, release-please Release PRs and user-notes PRs implement no story."""
    return author.endswith("[bot]") or head_ref.startswith(
        (_RELEASE_PLEASE_PREFIX, _USER_NOTES_PREFIX)
    )


def classify(  # noqa: C901
    title: str,
    author: str,
    head_ref: str,
    stories: list[backlog.Story],
    *,
    body: str | None = None,
    pr_number: int = 0,
    root: Path | None = None,
) -> Result:
    """``body=None`` skips the BITB-420 declaration checks (the CLI always passes a body)."""
    result = Result()
    if is_automation(author, head_ref):
        result.skip = True
        result.kind = "chore"
        return result

    match = _TITLE_RE.match(title.strip())
    if not match:
        result.errors.append(
            f"title {title!r} is not a conventional commit (`type(scope): summary (BITB-NNN)`)"
        )
        return result
    result.commit_type = match.group("type")
    bookkeeping = result.commit_type == "docs" and BOOKKEEPING_SCOPE in (
        part.strip() for part in (match.group("scope") or "").split(",")
    )

    ids = backlog.expand_ids(title)
    result.stories = ids
    if not ids:
        result.errors.append(
            "the title names no BITB-NNN story — every change has a story (AGENTS.md -> "
            "Backlog Hygiene); add its id to the title, e.g. `... (BITB-123)`"
        )
        return result

    by_id = {s.id: s for s in stories}
    kinds: dict[str, list[str]] = {}
    milestones: dict[str, list[str]] = {}
    for story_id in ids:
        story = by_id.get(story_id)
        if story is None:
            result.errors.append(
                f"{story_id} has no story file in docs/BACKLOG_STORIES/ or docs/DONE/ — "
                "fix the id in the title or add the story to this PR"
            )
            continue
        kind = story.meta.get("kind")
        if not kind:
            created = str(story.meta.get("created", ""))
            message = (
                f"{story_id} has no `kind` in its front matter — add `kind: <"
                + "|".join(backlog.KINDS)
                + ">` after `priority` (docs/backlog/LEGEND.md)"
            )
            if created >= backlog.KIND_REQUIRED_FROM:
                result.errors.append(message)
            else:
                result.warnings.append(message)
            continue
        kinds.setdefault(str(kind), []).append(story_id)
        if story.meta.get("milestone"):
            milestones.setdefault(str(story.meta["milestone"]), []).append(story_id)

    if len(kinds) > 1:
        detail = "; ".join(f"{k}: {', '.join(v)}" for k, v in sorted(kinds.items()))
        result.errors.append(
            f"the stories in this PR have different kinds ({detail}) — one PR delivers one "
            "outcome; split it, or fix a story's `kind`"
        )
    elif kinds:
        result.kind = next(iter(kinds))
        allowed = ALLOWED_TYPES.get(result.kind, frozenset()) | ANY_KIND_TYPES
        if result.commit_type not in allowed and not bookkeeping:
            result.errors.append(
                f"a `{result.kind}` change may not use the `{result.commit_type}:` type — use "
                + " / ".join(f"`{t}:`" for t in sorted(ALLOWED_TYPES[result.kind]))
                + " (docs/backlog/LEGEND.md). `feat`/`fix` put the change in the release "
                "notes users read."
            )

    if len(milestones) > 1:
        detail = "; ".join(f"{m}: {', '.join(v)}" for m, v in sorted(milestones.items()))
        result.errors.append(
            f"the stories in this PR belong to different milestones ({detail}) — split the PR "
            "or move a story"
        )
    elif milestones:
        result.milestone = next(iter(milestones))

    if body is not None and not result.errors:
        check_declarations(result, body, by_id, pr_number, root or backlog._DEFAULT_ROOT)
    return result


def parse_declarations(body: str) -> dict[str, list[str] | str]:
    """``{"completes": [...], "part of": [...], "release train": "R2" | "none" | ""}``."""
    found: dict[str, list[str] | str] = {
        "completes": [],
        "part of": [],
        "release train": "",
    }
    for raw in _HTML_COMMENT_RE.sub("", body or "").splitlines():
        line = re.sub(r"[*_`]", "", raw).strip().lstrip("-+").strip()
        match = _DECLARATION_RE.match(line)
        if not match:
            continue
        key, value = match.group(1).lower(), match.group(2).strip()
        if key == "release train":
            train = _TRAIN_RE.match(value)
            if train and not found["release train"]:
                found["release train"] = (
                    train.group(1).upper() if train.group(1)[0] in "rR" else NO_TRAIN
                )
        else:
            ids = found[key]
            assert isinstance(ids, list)
            ids.extend(i for i in backlog.expand_ids(value) if i not in ids)
    return found


def check_declarations(  # noqa: C901
    result: Result,
    body: str,
    by_id: dict[str, backlog.Story],
    pr_number: int,
    root: Path,
) -> None:
    """BITB-420: every title story is declared Completes/Part of, and the release train is set."""
    declared = parse_declarations(body)
    completes, part_of = declared["completes"], declared["part of"]
    assert isinstance(completes, list) and isinstance(part_of, list)
    result.completes, result.part_of = completes, part_of
    hint = (
        "add `Completes: BITB-NNN` (this PR finishes the story) or `Part of: BITB-NNN` (more work "
        "follows) to the PR description (.github/pull_request_template.md)"
    )
    for story_id in result.stories:
        if story_id not in completes and story_id not in part_of:
            result.errors.append(f"{story_id} is not declared — {hint}")
    for story_id in sorted(set(completes) & set(part_of)):
        result.errors.append(f"{story_id} is declared both Completes and Part of — pick one")
    for story_id in [i for i in completes + part_of if i not in result.stories]:
        result.errors.append(
            f"{story_id} is declared in the description but not named in the title — add it "
            "to the title or remove the declaration"
        )

    for story_id in completes:
        story = by_id.get(story_id)
        if story is None:
            continue
        if story.status not in backlog.CLOSED_STATUSES:
            result.errors.append(
                f"{story_id} is declared Completes but its status is `{story.status}` — set "
                "`status: done` in this PR, or declare it `Part of`"
            )
        left = backlog.unticked_criteria(root, story)
        if left:
            result.errors.append(
                f"{story_id} is declared Completes but has {len(left)} unticked acceptance "
                f"criteria (first: {left[0]!r}) — tick them, declare it `Part of`, or move them "
                "to a follow-up story and say `moved to BITB-NNN` on each"
            )
    for story_id in part_of:
        story = by_id.get(story_id)
        if story is not None and story.status in backlog.CLOSED_STATUSES:
            result.errors.append(
                f"{story_id} is `{story.status}` but declared Part of — declare it Completes"
            )

    if pr_number:
        for story_id in completes + part_of:
            story = by_id.get(story_id)
            if story is not None and pr_number not in story.prs:
                result.errors.append(
                    f"{story_id} does not list this PR in `prs:` — add {pr_number} to its front "
                    "matter so the merge is recorded on the story"
                )

    _check_release_train(result, str(declared["release train"]))


def _check_release_train(result: Result, train: str) -> None:
    result.release_train = train
    if not train:
        result.errors.append(
            "the description has no `Release train: R<n>` (or `none` for chore/spike work "
            "outside any release) — every PR says which release it ships in"
        )
        return
    if result.milestone:
        if train != result.milestone:
            result.errors.append(
                f"the description says `Release train: {train}` but the stories are in "
                f"{result.milestone} — fix one of them"
            )
    elif result.is_product:
        result.errors.append(
            f"a `{result.kind}` PR must ship in a release: give its stories `milestone: R<n>` "
            "(docs/backlog/LEGEND.md) and declare the same `Release train:`"
        )
    elif train != NO_TRAIN:
        result.errors.append(
            f"`Release train: {train}` but the stories have no milestone — add "
            f"`milestone: {train}` to them or declare `none`"
        )


def _write_github_output(path: str, result: Result) -> None:
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(f"skip={'true' if result.skip else 'false'}\n")
        handle.write(f"kind={result.kind}\n")
        handle.write(f"milestone={result.milestone}\n")
        handle.write(f"release_train={result.release_train}\n")
        handle.write(f"product={'true' if result.is_product else 'false'}\n")
        handle.write(f"wip_limit={WIP_LIMIT}\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pr_kind.py", description=__doc__.split("\n\n")[0])
    parser.add_argument("--title", required=True)
    parser.add_argument("--author", default="")
    parser.add_argument("--head-ref", default="")
    parser.add_argument("--body", help="PR description; enables the BITB-420 declaration checks")
    parser.add_argument("--pr-number", type=int, default=0, help="this PR's number")
    parser.add_argument("--root", type=Path, default=backlog._DEFAULT_ROOT, help=argparse.SUPPRESS)
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    parser.add_argument("--github-output", help="append skip/kind/milestone/product here")
    args = parser.parse_args(argv)

    stories = [] if is_automation(args.author, args.head_ref) else backlog.load_all(args.root)
    result = classify(
        args.title,
        args.author,
        args.head_ref,
        stories,
        body=args.body,
        pr_number=args.pr_number,
        root=args.root,
    )
    if args.github_output:
        _write_github_output(args.github_output, result)
    if args.json:
        print(json.dumps({**asdict(result), "product": result.is_product}, sort_keys=True))
    elif result.skip:
        print("Skipped: bot or release PR (kind/chore).")
    else:
        stories_txt = ", ".join(result.stories) or "none"
        print(
            f"kind={result.kind or '-'} milestone={result.milestone or '-'} "
            f"train={result.release_train or '-'} stories={stories_txt}"
        )
    for warning in result.warnings:
        print(f"::warning::{warning}")
    for error in result.errors:
        print(f"::error::{error}")
    return 1 if result.errors else 0


if __name__ == "__main__":
    sys.exit(main())
