#!/usr/bin/env python3
"""Product release notes and the release gate, from the stories in a milestone (BITB-367).

A product release is a GitHub milestone titled ``R<n>: <outcome>`` (docs/RELEASE_PROCESS.md,
"Product releases"). Its stories carry ``milestone: R<n>`` in their front matter (BITB-368).
This script turns those stories into notes for people who never read a commit, and tells the
Release PR whether the milestone is done:

    python3 scripts/release_notes.py notes --milestone R1 [--title "R1: ..."] [--outcome TEXT]
    python3 scripts/release_notes.py gate --milestone R1
    python3 scripts/release_notes.py current
    python3 scripts/release_notes.py status --milestone R1 [--version 1.63.1] [--open-prs FILE]
    python3 scripts/release_notes.py user --release 1.63.1 [--milestone R1]
    python3 scripts/release_notes.py user --milestone R1
    python3 scripts/release_notes.py check [--version 1.63.0]
    gh api repos/OWNER/REPO/milestones | python3 scripts/release_notes.py github-milestone

* ``notes``: the outcome, then "New features", "Quality & reliability" (nfr) and "Fixes" — one
  line per *done* story — a one-line count of internal changes (chore, spike), and "Still open"
  for product stories that move to the next release.
* ``gate``: exit 1 while any story in the milestone is not done or cancelled.
* ``current``: the lowest ``R<n>`` that still has open stories (empty when none).
* ``github-milestone``: from the GitHub milestones JSON on stdin, the lowest open ``R<n>: ...``
  as JSON ``{"number", "key", "title", "outcome"}`` (``{}`` when there is none).
* ``status``: markdown for the top of the Release PR description (BITB-389): what is still needed to
  ship the milestone, grouped by state (blocked, in progress, in review, not started), with the
  first unticked acceptance criterion and who has to act. ``splice-status BLOCK < body`` puts it on
  top of the PR body, replacing an earlier copy (release-please's own text is left untouched).
* ``user``: a first English draft of the end-user What's New (BITB-175) — one plain bullet per
  done feature/fix story — to edit, translate and save as ``release-notes/<version>/<locale>.md``.
  ``--release X.Y.Z`` (BITB-388) keeps only stories whose PR was merged after the previous
  ``v*`` tag (and, when ``vX.Y.Z`` exists, no later than it), so a fix that already shipped in an
  earlier release is never announced again; ``--milestone`` narrows the list to one milestone.
* ``check``: validate every ``release-notes/<version>/`` folder (all 11 locales, at most 500
  characters, bullets only, no story ids or code); ``--version X.Y.Z`` also requires that folder.
  From 1.65.0 on a folder also needs ``app-store.txt`` (BITB-574), the English "What's New in This
  Version" for App Store Connect, which must not name another platform.

The developer CHANGELOG.md stays as release-please writes it. Stdlib only.
Tests: python -m pytest scripts/test_release_notes.py -v
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import backlog  # noqa: E402

SECTIONS: tuple[tuple[str, str], ...] = (
    ("feature", "New features"),
    ("nfr", "Quality & reliability"),
    ("fix", "Fixes"),
)
_GITHUB_TITLE_RE = re.compile(r"^(R[1-9]\d*):\s*(.+)$")
_OUTCOME_RE = re.compile(r"^\s*Outcome:\s*(.+?)\s*$", re.IGNORECASE)

# End-user What's New (BITB-175): one file per release and locale, shown in the web modal, the
# Android sheet and the Play Store "What's new" field. The locales are the app's UI languages
# (frontend/messages/*.json). 500 characters is the Play Store limit per language.
USER_NOTES_DIR = "release-notes"
LOCALES: tuple[str, ...] = ("en", "it", "de", "es", "fr", "pt", "ar", "ru", "zh", "hi", "ko")
MAX_USER_NOTE_CHARS = 500
_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")
# App Store Connect "What's New in This Version" (BITB-574), pasted by hand with Submit for Review. The
# listing is English only. App Review rejects text that names other platforms (Guideline 2.3.10).
# Releases before the iPhone app joined the release tag have none.
APP_STORE_NOTES_FILE = "app-store.txt"
APP_STORE_NOTES_SINCE = "1.65.0"
MAX_APP_STORE_NOTE_CHARS = 4000
_OTHER_PLATFORM_RE = re.compile(r"\b(android|google play|play store)\b", re.IGNORECASE)
STATUS_BLOCK_START = "<!-- release-gate-status:start -->"
STATUS_BLOCK_END = "<!-- release-gate-status:end -->"
_STATUS_BLOCK_RE = re.compile(
    re.escape(STATUS_BLOCK_START) + r".*?" + re.escape(STATUS_BLOCK_END) + r"\n*", re.DOTALL
)
_CHECKBOX_RE = re.compile(r"^\s*- \[( |x|X)\]\s+(.*\S)\s*$")
_OWNER_STEP_RE = re.compile(r"^owner step\b[:\s-]*", re.IGNORECASE)
MAX_NEEDED_CHARS = 170
_STATE_ORDER: tuple[tuple[str, str, str], ...] = (
    ("blocked", "🔴", "Blocked"),
    ("in-progress", "🟡", "In progress"),
    ("in-review", "🔵", "In review"),
    ("todo", "⚪", "Not started"),
)
_TAG_RE = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
# A squash-merged PR ends its subject with "(#1234)" (repository rule: squash-merge only).
_SQUASH_PR_RE = re.compile(r"\(#(\d+)\)\s*$")
_TITLE_ID_RE = re.compile(r"\s*\(?BITB-\d+(?:/\d+)*\)?")
_FORBIDDEN_IN_USER_NOTES = (
    (re.compile(r"BITB-\d+", re.IGNORECASE), "a story id"),
    (re.compile(r"`"), "code formatting"),
    (re.compile(r"\(#\d+\)|https?://github\.com", re.IGNORECASE), "a PR reference"),
)


def in_milestone(stories: list[backlog.Story], milestone: str) -> list[backlog.Story]:
    wanted = milestone.upper()
    return sorted((s for s in stories if s.milestone == wanted), key=backlog.sort_key)


def open_stories(stories: list[backlog.Story]) -> list[backlog.Story]:
    return [s for s in stories if s.status not in backlog.CLOSED_STATUSES]


def _milestone_number(key: str) -> int:
    return int(key[1:])


def current_milestone(stories: list[backlog.Story]) -> str:
    keys = {s.milestone for s in open_stories(stories) if s.milestone != "-"}
    return min(keys, key=_milestone_number) if keys else ""


def render_notes(
    stories: list[backlog.Story], milestone: str, title: str = "", outcome: str = ""
) -> str:
    picked = in_milestone(stories, milestone)
    done = [s for s in picked if s.status == "done"]
    lines = [f"## {title or milestone.upper()}", ""]
    if outcome:
        lines += [outcome, ""]
    wrote_any = False
    for kind, heading in SECTIONS:
        group = [s for s in done if s.kind == kind]
        if not group:
            continue
        wrote_any = True
        lines += [f"### {heading}", ""]
        lines += [f"- {s.title} ({s.id})" for s in group]
        lines.append("")
    if not wrote_any:
        lines += ["_No product changes are done in this milestone yet._", ""]
    internal = [s for s in done if s.kind not in backlog.PRODUCT_KINDS]
    if internal:
        noun = "change" if len(internal) == 1 else "changes"
        lines += [
            f"_Plus {len(internal)} internal {noun} (tooling, tests, docs): "
            + ", ".join(s.id for s in internal)
            + "._",
            "",
        ]
    moved = [s for s in open_stories(picked) if s.kind in backlog.PRODUCT_KINDS]
    if moved:
        lines += ["### Still open (moves to the next release)", ""]
        lines += [f"- {s.title} ({s.id}, {s.status})" for s in moved]
        lines.append("")
    return "\n".join(lines).rstrip("\n") + "\n"


def gate(
    stories: list[backlog.Story], milestone: str, root: Path | None = None
) -> tuple[bool, str]:
    """With ``root``, each open story also says how many owner steps it waits on (BITB-420)."""
    picked = in_milestone(stories, milestone)
    if not picked:
        return True, f"OK: no stories carry milestone {milestone.upper()}.\n"
    pending = open_stories(picked)
    if not pending:
        return True, f"OK: {milestone.upper()} is complete ({len(picked)} stories).\n"
    lines = [f"{milestone.upper()} is not complete: {len(pending)} of {len(picked)} stories open."]
    for s in pending:
        line = f"- {s.id} {s.status} ({s.kind}): {s.title}"
        owner = backlog.owner_steps_left(root, s) if root is not None else 0
        if owner:
            line += f" — waiting on {owner} owner step{'s' if owner > 1 else ''}"
        lines.append(line)
    return False, "\n".join(lines) + "\n"


def _unticked_criteria(root: Path, story: backlog.Story) -> list[tuple[bool, str]]:
    """``(is_owner_step, text)`` for each unticked acceptance criterion in the story file."""
    try:
        text = (root / story.path).read_text(encoding="utf-8")
    except OSError:
        return []
    found: list[tuple[bool, str]] = []
    lines = text.splitlines()
    for index, line in enumerate(lines):
        match = _CHECKBOX_RE.match(line)
        if not match or match.group(1) != " ":
            continue
        parts = [match.group(2)]
        for follow in lines[index + 1 :]:  # an indented continuation of the same bullet
            if not follow.startswith("  ") or _CHECKBOX_RE.match(follow) or not follow.strip():
                break
            parts.append(follow.strip())
        body = " ".join(parts)
        is_owner = bool(_OWNER_STEP_RE.match(body))
        body = _OWNER_STEP_RE.sub("", body, count=1) if is_owner else body
        if len(body) > MAX_NEEDED_CHARS:
            body = body[: MAX_NEEDED_CHARS - 1].rstrip() + "…"
        found.append((is_owner, body))
    return found


def story_needs(root: Path, story: backlog.Story) -> tuple[str, str]:
    """``(still needed, who)`` for a story that is not done, in plain words."""
    open_ac = _unticked_criteria(root, story)
    owner = [text for is_owner, text in open_ac if is_owner]
    build = [text for is_owner, text in open_ac if not is_owner]
    first = (build or owner or [""])[0]
    extra = len(open_ac) - 1
    needed = first if first else ""
    if first and extra > 0:
        needed += f" (+{extra} more)"
    if story.status == "in-review" and not open_ac:
        return "Code is merged; close the story (`status: done`).", "Anyone (bookkeeping)"
    if not needed:
        needed = "No acceptance criteria are written yet; see the story."
    if owner and build:
        who = "You and a build session"
    elif owner:
        who = "You (owner)"
    elif story.status == "todo":
        who = "Build session (not started)"
    else:
        who = "Build session"
    return needed.replace("|", "\\|"), who


def release_status(
    stories: list[backlog.Story],
    milestone: str,
    root: Path,
    title: str = "",
    version: str = "",
    open_prs: list[str] | None = None,
    hotfix: bool = False,
) -> str:
    """Markdown for the top of the Release PR description: what is required to ship (BITB-389)."""
    picked = in_milestone(stories, milestone)
    pending = open_stories(picked)
    heading = title or milestone.upper()
    lines = [STATUS_BLOCK_START]
    if not pending and not open_prs:
        lines += [f"## ✅ {heading} is complete: this Release PR can ship it", ""]
    else:
        if hotfix:
            lines += [f"## 🚑 Hotfix release: {heading} is not done, shipping anyway", ""]
        else:
            lines += [f"## ⏸️ Not ready to release: {heading}", ""]
        counts = {
            state: sum(1 for s in pending if s.status == state) for state, _, _ in _STATE_ORDER
        }
        summary = " · ".join(
            f"{icon} {label}: {counts[state]}"
            for state, icon, label in _STATE_ORDER
            if counts[state]
        )
        lines += [
            f"**{len(pending)} of {len(picked)} stories are not done**, so the Release Gate holds this PR. "
            "Merge it only when they are done, or add the `release/hotfix` label for an urgent fix.",
            "",
            summary,
            "",
        ]
        for state, icon, label in _STATE_ORDER:
            group = [s for s in pending if s.status == state]
            if not group:
                continue
            lines += [
                f"### {icon} {label}",
                "",
                "| Story | Priority | Still needed | Who |",
                "|---|---|---|---|",
            ]
            for story in sorted(group, key=backlog.sort_key):
                needed, who = story_needs(root, story)
                lines.append(
                    f"| **{story.id}** {story.title} | {story.priority} | {needed} | {who} |"
                )
            lines.append("")
        if open_prs:
            lines += ["### Open pull requests in this milestone", ""] + open_prs + [""]
    if version:
        if check_user_notes(root, version):
            lines += [
                f"**User What's New for {version}:** ⚠️ `release-notes/{version}/` is missing. Users "
                "see no popup until it exists. It is drafted automatically once the milestone is "
                "done; merge that PR before this one.",
                "",
            ]
        else:
            lines += [f"**User What's New for {version}:** ✅ ready in all 11 languages.", ""]
    lines.append(STATUS_BLOCK_END)
    block = "\n".join(lines) + "\n"
    if any(line.strip() == "---" for line in block.splitlines()):
        raise ValueError(
            "the status block must not contain a '---' line (release-please splits on it)"
        )
    return block


def splice_status(body: str, block: str) -> str:
    """Put ``block`` at the top of a PR ``body``, replacing an earlier copy of itself.

    release-please reads its notes from between the first and the last ``---`` line of the body
    and rebuilds the body whenever it updates the PR, so the block sits above its header and never
    contains a ``---`` line; the result parses exactly like the original (tested).
    """
    rest = _STATUS_BLOCK_RE.sub("", body, count=1).lstrip("\n")
    return block + "\n" + rest


def _version_tuple(version: str) -> tuple[int, int, int]:
    major, minor, patch = version.split(".")
    return int(major), int(minor), int(patch)


def release_range(version: str, tags: list[str]) -> tuple[str, str]:
    """``(previous_tag, end_ref)`` for the notes of ``version`` (BITB-388).

    ``previous_tag`` is the highest ``vX.Y.Z`` tag below ``version`` (empty when there is none).
    ``end_ref`` is the tag ``v<version>`` once it exists (re-drafting a shipped release) and
    ``HEAD`` while the release is still ahead of ``main``.
    """
    wanted = _version_tuple(version)
    found = {_TAG_RE.match(t).groups(): t for t in tags if _TAG_RE.match(t)}  # type: ignore[union-attr]
    below = [key for key in found if tuple(map(int, key)) < wanted]
    previous = found[max(below, key=lambda k: tuple(map(int, k)))] if below else ""
    end = f"v{version}" if f"v{version}" in tags else "HEAD"
    return previous, end


def merged_prs(subjects: list[str]) -> set[int]:
    """PR numbers from squash-merge subjects, e.g. ``fix(api): x (BITB-1) (#1336)`` -> 1336."""
    found = (_SQUASH_PR_RE.search(subject.strip()) for subject in subjects)
    return {int(match.group(1)) for match in found if match}


def git_tags(root: Path) -> list[str]:
    result = subprocess.run(
        ["git", "tag", "--list", "v*"], cwd=root, capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        raise SystemExit(f"git tag failed: {result.stderr.strip()}")
    return result.stdout.split()


def git_subjects(root: Path, previous: str, end: str) -> list[str]:
    """First-parent commit subjects in ``previous..end`` (everything up to ``end`` if no tag)."""
    target = f"{previous}..{end}" if previous else end
    result = subprocess.run(
        ["git", "log", "--first-parent", "--format=%s", target],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit(f"git log {target} failed: {result.stderr.strip()}")
    return result.stdout.splitlines()


def draft_user_notes(
    stories: list[backlog.Story], milestone: str = "", shipped_prs: set[int] | None = None
) -> str:
    """English draft: one bullet per done feature, then fix, story.

    ``milestone`` (optional) narrows the list to one milestone. ``shipped_prs`` (BITB-388) keeps
    only stories with a PR in that set, i.e. work that shipped in the release being announced.
    """
    pool = in_milestone(stories, milestone) if milestone else sorted(stories, key=backlog.sort_key)
    done = [s for s in pool if s.status == "done"]
    if shipped_prs is not None:
        done = [s for s in done if shipped_prs.intersection(s.prs)]
    picked = [s for kind in ("feature", "fix") for s in done if s.kind == kind]
    if not picked:
        return ""
    return "".join(f"- {_TITLE_ID_RE.sub('', s.title).strip()}\n" for s in picked)


def shipped_but_open(
    stories: list[backlog.Story], shipped_prs: set[int], milestone: str = ""
) -> list[backlog.Story]:
    """Feature/fix stories with a PR in this release that are not marked done or cancelled.

    Their code shipped but the story file was not closed, so the draft cannot announce them
    (observed with BITB-203/204 and BITB-252, BITB-299 in 1.63.0).
    """
    pool = in_milestone(stories, milestone) if milestone else sorted(stories, key=backlog.sort_key)
    return [
        s
        for s in pool
        if s.status not in backlog.CLOSED_STATUSES
        and s.kind in ("feature", "fix")
        and shipped_prs.intersection(s.prs)
    ]


def unmatched_done_stories(stories: list[backlog.Story], milestone: str = "") -> list[str]:
    """Done feature/fix stories with no ``prs``: they can never be matched to a release."""
    pool = in_milestone(stories, milestone) if milestone else stories
    return [s.id for s in pool if s.status == "done" and s.kind in ("feature", "fix") and not s.prs]


def _check_note_file(
    path: Path,
    rel: str,
    *,
    missing: str = "every release needs all 11 languages",
    limit: int = MAX_USER_NOTE_CHARS,
    store: str = "the Play Store",
) -> list[str]:
    """Problems with one notes file of a ``release-notes/<version>/`` folder."""
    if not path.is_file():
        return [f"{rel}: missing ({missing})"]
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return [f"{rel}: empty"]
    errors = []
    if len(text) > limit:
        errors.append(f"{rel}: {len(text)} characters, {store} allows {limit}")
    bad = next((ln for ln in text.splitlines() if ln.strip() and not ln.startswith("- ")), None)
    if bad is not None:
        errors.append(f"{rel}: every line must be a '- ' bullet: {bad!r}")
    for pattern, what in _FORBIDDEN_IN_USER_NOTES:
        if pattern.search(text):
            errors.append(f"{rel}: contains {what}; users never see those")
    return errors


def _check_app_store_file(folder: Path, rel: str) -> list[str]:
    """Problems with the App Store Connect text of a release that the iPhone app is part of."""
    path = folder / APP_STORE_NOTES_FILE
    if _version_tuple(folder.name) < _version_tuple(APP_STORE_NOTES_SINCE) and not path.exists():
        return []
    errors = _check_note_file(
        path,
        rel,
        missing="the English App Store text, see release-notes/README.md",
        limit=MAX_APP_STORE_NOTE_CHARS,
        store="App Store Connect",
    )
    if path.is_file() and (found := _OTHER_PLATFORM_RE.search(path.read_text(encoding="utf-8"))):
        errors.append(
            f"{rel}: names another platform ({found.group(0)}); App Review rejects that, so say only "
            "what iPhone and iPad users notice"
        )
    return errors


def check_user_notes(root: Path, required_version: str = "") -> list[str]:
    """Problems with the ``release-notes/<version>/`` folders, as ``path: problem`` lines."""
    base = root / USER_NOTES_DIR
    errors: list[str] = []
    versions = sorted(p for p in base.iterdir() if p.is_dir()) if base.is_dir() else []
    if required_version and not (base / required_version).is_dir():
        errors.append(
            f"{USER_NOTES_DIR}/{required_version}/: missing — write the user What's New for "
            "this release (docs/RELEASE_PROCESS.md, 'Writing the user What's New')"
        )
    for folder in versions:
        rel = f"{USER_NOTES_DIR}/{folder.name}"
        if not _VERSION_RE.match(folder.name):
            errors.append(f"{rel}/: folder name must be a release version like 1.63.0")
            continue
        for locale in LOCALES:
            errors += _check_note_file(folder / f"{locale}.md", f"{rel}/{locale}.md")
        errors += _check_app_store_file(folder, f"{rel}/{APP_STORE_NOTES_FILE}")
        extra = sorted(p.name for p in folder.glob("*.md") if p.stem not in LOCALES)
        for name in extra:
            errors.append(f"{rel}/{name}: not one of the app's locales ({', '.join(LOCALES)})")
    return errors


def pick_github_milestone(milestones: list[dict]) -> dict:
    """The lowest open ``R<n>: ...`` milestone, with its outcome line, or ``{}``."""
    found = []
    for item in milestones:
        if item.get("state", "open") != "open":
            continue
        match = _GITHUB_TITLE_RE.match(str(item.get("title", "")))
        if match:
            found.append((_milestone_number(match.group(1)), match.group(1), item))
    if not found:
        return {}
    _, key, item = min(found, key=lambda entry: entry[0])
    outcome = ""
    for line in str(item.get("description") or "").splitlines():
        hit = _OUTCOME_RE.match(line)
        if hit:
            outcome = hit.group(1)[:1].upper() + hit.group(1)[1:]
            break
    return {"number": item.get("number"), "key": key, "title": item["title"], "outcome": outcome}


def _run_user(args: argparse.Namespace, stories: list[backlog.Story]) -> int:
    """``user``: the English draft, for one milestone and/or the stories shipped in a release."""
    shipped: set[int] | None = None
    scope = args.milestone.upper() or "any milestone"
    if args.release:
        previous, end = release_range(args.release, git_tags(args.root))
        shipped = merged_prs(git_subjects(args.root, previous, end))
        scope = f"{previous or 'the first commit'}..{end}"
        for story_id in unmatched_done_stories(stories, args.milestone):
            print(
                f"::notice::{story_id} is done but has no prs; it cannot be matched",
                file=sys.stderr,
            )
        for story in shipped_but_open(stories, shipped, args.milestone):
            print(
                f"::notice::{story.id} ({story.status}) has a PR in {scope} but is not done;"
                " close it to announce it",
                file=sys.stderr,
            )
    draft = draft_user_notes(stories, args.milestone, shipped)
    sys.stdout.write(draft or f"(no done feature or fix stories shipped in {scope})\n")
    return 0


def _validate_args(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    if args.command == "user":
        if not args.milestone and not args.release:
            parser.error("user: give --release X.Y.Z and/or --milestone R<n>")
        if args.release and not _VERSION_RE.fullmatch(args.release):
            parser.error(f"--release: expected X.Y.Z, got {args.release!r}")
    if getattr(args, "milestone", None) and not re.fullmatch(
        r"R[1-9]\d*", args.milestone, re.IGNORECASE
    ):
        parser.error(f"--milestone: expected R1, R2, ..., got {args.milestone!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="release_notes.py", description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=backlog._DEFAULT_ROOT, help=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="command", required=True)
    p_notes = sub.add_parser("notes", help="product release notes for a milestone")
    p_notes.add_argument("--milestone", required=True)
    p_notes.add_argument("--title", default="", help="heading, e.g. the GitHub milestone title")
    p_notes.add_argument("--outcome", default="", help="one-line outcome under the heading")
    p_gate = sub.add_parser("gate", help="exit 1 while the milestone has open stories")
    p_gate.add_argument("--milestone", required=True)
    sub.add_parser("current", help="lowest milestone that still has open stories")
    sub.add_parser("github-milestone", help="pick the current milestone from GitHub JSON on stdin")
    p_user = sub.add_parser("user", help="English draft of the end-user What's New")
    p_user.add_argument("--milestone", default="", help="only stories of this milestone")
    p_user.add_argument(
        "--release",
        default="",
        help="X.Y.Z: only stories whose PR was merged after the previous v* tag (BITB-388)",
    )
    p_status = sub.add_parser(
        "status", help="what a Release PR still needs, as markdown for its description (BITB-389)"
    )
    p_status.add_argument("--milestone", required=True)
    p_status.add_argument("--title", default="", help="heading, e.g. the GitHub milestone title")
    p_status.add_argument("--version", default="", help="X.Y.Z of the Release PR: checks its notes")
    p_status.add_argument("--open-prs", type=Path, help="file of '- #N title' lines for open PRs")
    p_status.add_argument("--hotfix", action="store_true", help="the release/hotfix label is set")
    p_splice = sub.add_parser(
        "splice-status", help="put a status block on top of a PR body (stdin)"
    )
    p_splice.add_argument("block", type=Path, help="file written by the status command")
    p_check = sub.add_parser("check", help="validate release-notes/<version>/<locale>.md")
    p_check.add_argument("--version", default="", help="also require this release's folder")
    args = parser.parse_args(argv)

    if args.command == "github-milestone":
        print(json.dumps(pick_github_milestone(json.load(sys.stdin)), sort_keys=True))
        return 0
    if args.command == "splice-status":
        sys.stdout.write(splice_status(sys.stdin.read(), args.block.read_text(encoding="utf-8")))
        return 0
    if args.command == "check":
        problems = check_user_notes(args.root, args.version)
        for problem in problems:
            print(f"::error::{problem}")
        if not problems:
            print("OK: release-notes/ is valid.")
        return 1 if problems else 0
    _validate_args(parser, args)
    stories = backlog.load_all(args.root)
    if args.command == "notes":
        sys.stdout.write(render_notes(stories, args.milestone, args.title, args.outcome))
        return 0
    if args.command == "user":
        return _run_user(args, stories)
    if args.command == "status":
        prs = args.open_prs.read_text(encoding="utf-8").splitlines() if args.open_prs else []
        sys.stdout.write(
            release_status(
                stories,
                args.milestone,
                args.root,
                args.title,
                args.version,
                [line for line in prs if line.strip()],
                args.hotfix,
            )
        )
        return 0
    if args.command == "gate":
        ok, report = gate(stories, args.milestone, args.root)
        sys.stdout.write(report)
        return 0 if ok else 1
    print(current_milestone(stories))
    return 0


if __name__ == "__main__":
    sys.exit(main())
