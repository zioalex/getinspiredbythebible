#!/usr/bin/env python3
"""Tests for scripts/release_notes.py (BITB-367)."""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import pytest

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import backlog  # noqa: E402
import release_notes  # noqa: E402

S = "docs/BACKLOG_STORIES/"


def _story(story_id: str, kind: str, status: str, milestone: str | None, title: str) -> str:
    lines = ["---", f"id: {story_id}", f"status: {status}", "priority: P2", f"kind: {kind}"]
    if milestone:
        lines.append(f"milestone: {milestone}")
    lines += ["size: S", "created: 2026-11-27", "---"]
    return "\n".join(lines) + f"\n\n# {story_id}: {title}\n\nBody.\n"


STORIES = {
    "BITB-101": ("feature", "done", "R1", "Read the answer aloud"),
    "BITB-102": ("nfr", "done", "R1", "Rate-limit search"),
    "BITB-103": ("fix", "done", "R1", "Crisis card shows for S11"),
    "BITB-104": ("chore", "done", "R1", "Golden set"),
    "BITB-105": ("fix", "in-review", "R1", "Language switch starts a new chat"),
    "BITB-106": ("chore", "todo", "R1", "More golden cases"),
    "BITB-107": ("nfr", "cancelled", "R1", "Dropped idea"),
    "BITB-108": ("fix", "todo", "R2", "Header at 320px"),
    "BITB-109": ("feature", "done", None, "Unplanned feature"),
}


@pytest.fixture
def stories(tmp_path: Path) -> list[backlog.Story]:
    for story_id, (kind, status, milestone, title) in STORIES.items():
        path = tmp_path / S / f"{story_id}-x.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_story(story_id, kind, status, milestone, title), encoding="utf-8")
    return backlog.load_all(tmp_path)


def test_notes_sections_internal_count_and_still_open(stories) -> None:
    notes = release_notes.render_notes(stories, "r1", "R1: Safe chat", "People get a safe answer.")
    assert notes.startswith("## R1: Safe chat\n\nPeople get a safe answer.\n")
    order = [notes.index(h) for h in ("### New features", "### Quality & reliability", "### Fixes")]
    assert order == sorted(order)
    assert "- Read the answer aloud (BITB-101)" in notes
    assert "- Rate-limit search (BITB-102)" in notes
    assert "- Crisis card shows for S11 (BITB-103)" in notes
    assert "_Plus 1 internal change (tooling, tests, docs): BITB-104._" in notes
    still_open = notes.split("### Still open (moves to the next release)")[1]
    assert "- Language switch starts a new chat (BITB-105, in-review)" in still_open
    for absent in (
        "Golden set (",
        "More golden cases",
        "Dropped idea",
        "Header at 320px",
        "Unplanned",
    ):
        assert absent not in notes.replace("BITB-104", "")


def test_notes_with_nothing_done(stories) -> None:
    notes = release_notes.render_notes(stories, "R2")
    assert notes.startswith("## R2\n")
    assert "_No product changes are done in this milestone yet._" in notes
    assert "- Header at 320px (BITB-108, todo)" in notes


def test_gate(stories) -> None:
    ok, report = release_notes.gate(stories, "R1")
    assert not ok
    assert report.startswith("R1 is not complete: 2 of 7 stories open.")
    assert "- BITB-105 in-review (fix)" in report and "- BITB-106 todo (chore)" in report
    assert release_notes.gate(stories, "R9") == (True, "OK: no stories carry milestone R9.\n")
    done_only = [s for s in stories if s.id not in {"BITB-105", "BITB-106"}]
    assert release_notes.gate(done_only, "R1") == (True, "OK: R1 is complete (5 stories).\n")


def test_gate_counts_owner_steps(tmp_path: Path) -> None:
    path = tmp_path / S / "BITB-301-x.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    text = _story("BITB-301", "nfr", "in-review", "R1", "Switch it on")
    text += "\n## Acceptance criteria\n\n- [x] code\n- [ ] Owner step: apply\n- [ ] Owner step: verify\n"
    path.write_text(text, encoding="utf-8")
    stories = backlog.load_all(tmp_path)
    _, report = release_notes.gate(stories, "R1", tmp_path)
    assert "- BITB-301 in-review (nfr): Switch it on — waiting on 2 owner steps" in report
    assert "owner step" not in release_notes.gate(stories, "R1")[1]


def test_current_milestone(stories) -> None:
    assert release_notes.current_milestone(stories) == "R1"
    later = [s for s in stories if s.id not in {"BITB-105", "BITB-106"}]
    assert release_notes.current_milestone(later) == "R2"
    assert release_notes.current_milestone([]) == ""


def test_current_milestone_orders_numerically(tmp_path: Path) -> None:
    for story_id, milestone in (("BITB-201", "R10"), ("BITB-202", "R9")):
        path = tmp_path / S / f"{story_id}-x.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_story(story_id, "fix", "todo", milestone, "x"), encoding="utf-8")
    assert release_notes.current_milestone(backlog.load_all(tmp_path)) == "R9"


def test_pick_github_milestone() -> None:
    milestones = [
        {"number": 7, "state": "open", "title": "R10: Later", "description": ""},
        {"number": 3, "state": "closed", "title": "R1: Shipped", "description": ""},
        {"number": 4, "state": "open", "title": "Backlog", "description": ""},
        {
            "number": 5,
            "state": "open",
            "title": "R2: Smoother chat",
            "description": "Outcome: switching language works.\n\nDone when: ...",
        },
    ]
    assert release_notes.pick_github_milestone(milestones) == {
        "number": 5,
        "key": "R2",
        "title": "R2: Smoother chat",
        "outcome": "Switching language works.",
    }
    assert release_notes.pick_github_milestone([]) == {}


def test_cli(stories, tmp_path: Path, capsys, monkeypatch) -> None:
    root = tmp_path
    assert release_notes.main(["--root", str(root), "gate", "--milestone", "R1"]) == 1
    assert "R1 is not complete" in capsys.readouterr().out
    assert release_notes.main(["--root", str(root), "current"]) == 0
    assert capsys.readouterr().out == "R1\n"
    assert release_notes.main(["--root", str(root), "notes", "--milestone", "R2"]) == 0
    assert capsys.readouterr().out.startswith("## R2\n")
    with pytest.raises(SystemExit) as exc:
        release_notes.main(["--root", str(root), "gate", "--milestone", "v1.63"])
    assert exc.value.code == 2
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps([{"title": "R3: x", "number": 9}])))
    assert release_notes.main(["github-milestone"]) == 0
    assert json.loads(capsys.readouterr().out)["key"] == "R3"


def test_real_backlog_r1_gate_matches_its_open_stories() -> None:
    """The gate on the real backlog agrees with R1's open stories, whichever they are today."""
    stories = backlog.load_all(_SCRIPTS_DIR.parent)
    pending = release_notes.open_stories(release_notes.in_milestone(stories, "R1"))
    ok, report = release_notes.gate(stories, "R1")
    assert ok == (not pending)
    assert all(s.id in report for s in pending)
    assert release_notes.render_notes(stories, "R1").startswith("## R1\n")


# ---------------------------------------------------------------- end-user What's New (BITB-175)

GOOD_NOTE = (
    "- Reading aloud keeps going with the screen off\n- Switching language starts a new chat\n"
)


def _write_notes(
    root: Path,
    version: str,
    locales=release_notes.LOCALES,
    text: str = GOOD_NOTE,
    app_store: bool = True,
):
    folder = root / release_notes.USER_NOTES_DIR / version
    folder.mkdir(parents=True, exist_ok=True)
    for locale in locales:
        (folder / f"{locale}.md").write_text(text, encoding="utf-8")
    if app_store:
        (folder / release_notes.APP_STORE_NOTES_FILE).write_text(GOOD_NOTE, encoding="utf-8")
    return folder


# ------------------------------------------------ App Store "What's New in This Version" (BITB-574)


def _app_store_errors(root: Path) -> list[str]:
    return [e for e in release_notes.check_user_notes(root) if "app-store.txt" in e]


@pytest.mark.parametrize(
    ("version", "required"),
    [("1.64.0", False), ("1.9.0", False), ("1.65.0", True), ("1.65.10", True), ("2.0.0", True)],
)
def test_app_store_text_is_required_from_the_first_ios_release(
    tmp_path: Path, version: str, required: bool
) -> None:
    folder = _write_notes(tmp_path, version, app_store=False)
    assert bool(_app_store_errors(tmp_path)) is required
    (folder / release_notes.APP_STORE_NOTES_FILE).write_text(GOOD_NOTE, encoding="utf-8")
    assert release_notes.check_user_notes(tmp_path, version) == []


@pytest.mark.parametrize(
    ("text", "needle"),
    [
        ("- Better read aloud on Android\n", "names another platform (Android)"),
        ("- Also on GOOGLE PLAY\n", "names another platform"),
        ("- Get it from the Play Store\n", "names another platform"),
        ("Plain line\n", "must be a '- ' bullet"),
        ("- Done in BITB-123\n", "a story id"),
        ("- " + "x" * 4000 + "\n", "App Store Connect allows 4000"),
        (" \n", "empty"),
    ],
)
def test_app_store_text_rules(tmp_path: Path, text: str, needle: str) -> None:
    folder = _write_notes(tmp_path, "1.66.0")
    (folder / release_notes.APP_STORE_NOTES_FILE).write_text(text, encoding="utf-8")
    errors = _app_store_errors(tmp_path)
    assert any(needle in e for e in errors), errors


def test_app_store_text_may_be_longer_than_the_play_store_limit(tmp_path: Path) -> None:
    folder = _write_notes(tmp_path, "1.66.0")
    (folder / release_notes.APP_STORE_NOTES_FILE).write_text("- " + "x" * 600, encoding="utf-8")
    assert _app_store_errors(tmp_path) == []


def test_the_draft_workflow_writes_and_shows_the_app_store_text() -> None:
    workflow = (_SCRIPTS_DIR.parent / ".github" / "workflows" / "user-release-notes.yml").read_text(
        encoding="utf-8"
    )
    assert "Write release-notes/${{ steps.guard.outputs.version }}/app-store.txt" in workflow
    assert 'cat "$folder/app-store.txt"' in workflow


def test_draft_user_notes_lists_done_features_then_fixes(stories) -> None:
    assert release_notes.draft_user_notes(stories, "R1") == (
        "- Read the answer aloud\n- Crisis card shows for S11\n"
    )
    assert release_notes.draft_user_notes(stories, "R2") == ""


def test_check_user_notes_valid_and_required_version(tmp_path: Path) -> None:
    assert release_notes.check_user_notes(tmp_path) == []
    assert "release-notes/1.63.0/: missing" in release_notes.check_user_notes(tmp_path, "1.63.0")[0]
    _write_notes(tmp_path, "1.63.0")
    assert release_notes.check_user_notes(tmp_path, "1.63.0") == []


@pytest.mark.parametrize(
    ("text", "needle"),
    [
        ("", "empty"),
        ("- " + "x" * 518, "520 characters, the Play Store allows 500"),
        ("Plain sentence, no bullet", "every line must be a '- ' bullet"),
        ("- Fixed chips (BITB-254)", "contains a story id"),
        ("- Uses `openai_moderation`", "contains code formatting"),
        ("- Faster replies (#1313)", "contains a PR reference"),
    ],
)
def test_check_user_notes_content_rules(tmp_path: Path, text: str, needle: str) -> None:
    _write_notes(tmp_path, "1.63.0")
    (tmp_path / "release-notes/1.63.0/it.md").write_text(text, encoding="utf-8")
    errors = release_notes.check_user_notes(tmp_path)
    assert any(e.startswith("release-notes/1.63.0/it.md: ") and needle in e for e in errors), errors


def test_check_user_notes_missing_extra_and_bad_folder(tmp_path: Path) -> None:
    _write_notes(tmp_path, "1.63.0", locales=("en", "it"))
    folder = _write_notes(tmp_path, "1.64.0")
    (folder / "jp.md").write_text(GOOD_NOTE, encoding="utf-8")
    (tmp_path / "release-notes/next").mkdir()
    errors = release_notes.check_user_notes(tmp_path)
    assert "release-notes/1.63.0/ko.md: missing (every release needs all 11 languages)" in errors
    assert any(
        e.startswith("release-notes/1.64.0/jp.md: not one of the app's locales") for e in errors
    )
    assert "release-notes/next/: folder name must be a release version like 1.63.0" in errors
    assert not any(e.startswith("release-notes/1.64.0/en.md") for e in errors)


def test_cli_user_and_check(stories, tmp_path: Path, capsys) -> None:
    assert release_notes.main(["--root", str(tmp_path), "user", "--milestone", "R1"]) == 0
    assert capsys.readouterr().out.startswith("- Read the answer aloud\n")
    assert release_notes.main(["--root", str(tmp_path), "check", "--version", "9.9.9"]) == 1
    assert "::error::release-notes/9.9.9/: missing" in capsys.readouterr().out
    _write_notes(tmp_path, "9.9.9")
    assert release_notes.main(["--root", str(tmp_path), "check", "--version", "9.9.9"]) == 0


def test_locales_match_the_frontend_messages() -> None:
    messages = _SCRIPTS_DIR.parent / "frontend" / "messages"
    assert sorted(p.stem for p in messages.glob("*.json")) == sorted(release_notes.LOCALES)


def test_real_release_notes_folder_is_valid() -> None:
    assert release_notes.check_user_notes(_SCRIPTS_DIR.parent) == []


# --- BITB-388: announce only what shipped since the last release -----------------------------


@pytest.mark.parametrize(
    ("version", "tags", "expected"),
    [
        ("1.63.1", ["v1.62.0", "v1.63.0"], ("v1.63.0", "HEAD")),  # the release is still ahead
        ("1.63.0", ["v1.62.0", "v1.63.0"], ("v1.62.0", "v1.63.0")),  # already tagged: bounded
        ("1.9.0", ["v1.10.0", "v1.8.0", "v1.9.1"], ("v1.8.0", "HEAD")),  # numeric, not text, order
        ("1.0.0", [], ("", "HEAD")),  # first release: no previous tag
        ("2.0.0", ["v1.63.0", "weird", "v1.2"], ("v1.63.0", "HEAD")),  # non-semver tags ignored
    ],
)
def test_release_range(version: str, tags: list[str], expected: tuple[str, str]) -> None:
    assert release_notes.release_range(version, tags) == expected


def test_merged_prs_reads_only_the_squash_suffix() -> None:
    subjects = [
        "fix(api): catch common suicidal phrasings (BITB-203, BITB-204) (#1336)",
        "chore(main): release 1.63.0 (#1316)",
        "merge: bring main into the language-change branch (BITB-331)",  # no PR suffix
        "docs: mentions (#999) in the middle of the line",  # not a suffix
        "feat: trailing space (#12) ",
    ]
    assert release_notes.merged_prs(subjects) == {1336, 1316, 12}


def _shipping_stories(tmp_path: Path) -> list[backlog.Story]:
    rows = [
        # id, kind, status, milestone, prs, title
        ("BITB-201", "fix", "done", "R1", "[1336]", "Shipped before: crisis fallback"),
        ("BITB-202", "feature", "done", None, "[1400]", "Shipped now: read aloud"),
        ("BITB-203", "fix", "done", "R2", "[1401]", "Shipped now: header fits"),
        ("BITB-204", "fix", "in-review", "R1", "[1402]", "Shipped now but still in review"),
        ("BITB-205", "chore", "done", "R1", "[1403]", "Shipped now: tooling"),
        ("BITB-206", "fix", "done", "R1", "[]", "Done but no PR recorded"),
    ]
    for story_id, kind, status, milestone, prs, title in rows:
        text = _story(story_id, kind, status, milestone, title).replace(
            "size: S", f"size: S\nprs: {prs}"
        )
        path = tmp_path / S / f"{story_id}-x.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return backlog.load_all(tmp_path)


def test_draft_excludes_stories_that_shipped_in_an_earlier_release(tmp_path: Path) -> None:
    stories = _shipping_stories(tmp_path)
    shipped = {1400, 1401, 1402, 1403}
    assert release_notes.draft_user_notes(stories, shipped_prs=shipped) == (
        "- Shipped now: read aloud\n- Shipped now: header fits\n"
    )
    # Without the release filter the old fix is announced again: the BITB-388 bug.
    assert "Shipped before" in release_notes.draft_user_notes(stories, "R1")


def test_draft_milestone_narrows_the_release_list(tmp_path: Path) -> None:
    stories = _shipping_stories(tmp_path)
    shipped = {1336, 1400, 1401}
    assert release_notes.draft_user_notes(stories, "R2", shipped) == "- Shipped now: header fits\n"
    assert release_notes.draft_user_notes(stories, "R1", shipped) == (
        "- Shipped before: crisis fallback\n"
    )


def test_draft_is_empty_when_nothing_shipped(tmp_path: Path) -> None:
    stories = _shipping_stories(tmp_path)
    assert release_notes.draft_user_notes(stories, shipped_prs=set()) == ""
    assert release_notes.draft_user_notes(stories, shipped_prs={1403}) == ""  # chore only


def test_shipped_but_open_and_unmatched_are_reported(tmp_path: Path) -> None:
    stories = _shipping_stories(tmp_path)
    open_ids = [s.id for s in release_notes.shipped_but_open(stories, {1400, 1402, 1403})]
    assert open_ids == ["BITB-204"]  # done, cancelled and chore stories are not reported
    assert release_notes.unmatched_done_stories(stories) == ["BITB-206"]


def _git(root: Path, *args: str) -> None:
    import subprocess

    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        cwd=root,
        check=True,
        capture_output=True,
    )


def test_cli_release_replays_a_real_git_history(tmp_path: Path, capsys) -> None:
    _shipping_stories(tmp_path)
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "fix(api): crisis fallback (BITB-201) (#1336)")
    _git(tmp_path, "tag", "v1.0.0")
    _git(
        tmp_path, "commit", "-q", "--allow-empty", "-m", "feat(web): read aloud (BITB-202) (#1400)"
    )
    _git(tmp_path, "commit", "-q", "--allow-empty", "-m", "fix(web): header (BITB-203) (#1401)")
    root = ["--root", str(tmp_path)]

    assert release_notes.main([*root, "user", "--release", "1.1.0"]) == 0
    out = capsys.readouterr()
    assert out.out == "- Shipped now: read aloud\n- Shipped now: header fits\n"
    assert "BITB-204" not in out.out
    assert "BITB-206 is done but has no prs" in out.err

    _git(tmp_path, "tag", "v1.1.0")  # tagged: re-drafting v1.1.0 stays bounded to its own range
    _git(tmp_path, "commit", "-q", "--allow-empty", "-m", "fix: later (BITB-204) (#1402)")
    assert release_notes.main([*root, "user", "--release", "1.1.0"]) == 0
    assert "later" not in capsys.readouterr().out
    # The next release contains only the new commit; BITB-204 is still in review.
    assert release_notes.main([*root, "user", "--release", "1.2.0"]) == 0
    out = capsys.readouterr()
    assert out.out.startswith("(no done feature or fix stories shipped in v1.1.0..HEAD)")
    assert "BITB-204 (in-review) has a PR in v1.1.0..HEAD but is not done" in out.err


def test_cli_user_needs_a_release_or_a_milestone_and_a_valid_version(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        release_notes.main(["--root", str(tmp_path), "user"])
    with pytest.raises(SystemExit):
        release_notes.main(["--root", str(tmp_path), "user", "--release", "v1.2"])


# --- BITB-389: what the Release PR description says is still required ------------------------


def _write_story(root: Path, story_id: str, status: str, milestone: str, body: str, **meta) -> None:
    lines = ["---", f"id: {story_id}", f"status: {status}", "priority: P1", "kind: fix"]
    lines += [f"milestone: {milestone}", "size: S", "created: 2026-12-01"]
    lines += [f"{key}: {value}" for key, value in meta.items()] + ["---"]
    path = root / S / f"{story_id}-x.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(lines) + f"\n\n# {story_id}: Title of {story_id}\n\n{body}\n", "utf-8"
    )


@pytest.fixture
def r1(tmp_path: Path) -> Path:
    _write_story(
        tmp_path, "BITB-301", "blocked", "R1", "- [ ] Owner step: add the key\n- [ ] Verify"
    )
    _write_story(
        tmp_path, "BITB-302", "in-progress", "R1", "- [x] Done part\n- [ ] Fix it\n- [ ] Test"
    )
    _write_story(
        tmp_path,
        "BITB-303",
        "in-review",
        "R1",
        "- [ ] Owner step: run the paid job\n      that spans two lines\n- [x] Code",
    )
    _write_story(tmp_path, "BITB-304", "in-review", "R1", "- [x] All ticked", prs="[1400]")
    _write_story(tmp_path, "BITB-305", "todo", "R1", "- [ ] Add a|pipe case\n- [ ] Second")
    _write_story(tmp_path, "BITB-306", "todo", "R1", "No checkboxes at all.")
    _write_story(tmp_path, "BITB-307", "done", "R1", "- [x] Shipped")
    _write_story(tmp_path, "BITB-308", "todo", "R2", "- [ ] Not in R1")
    return tmp_path


def test_story_needs_says_what_is_missing_and_who_acts(r1: Path) -> None:
    by_id = {s.id: s for s in backlog.load_all(r1)}
    assert release_notes.story_needs(r1, by_id["BITB-301"]) == (
        "Verify (+1 more)",
        "You and a build session",
    )
    assert release_notes.story_needs(r1, by_id["BITB-302"]) == ("Fix it (+1 more)", "Build session")
    # An owner step that continues on the next line is read as one sentence.
    assert release_notes.story_needs(r1, by_id["BITB-303"]) == (
        "run the paid job that spans two lines",
        "You (owner)",
    )
    assert release_notes.story_needs(r1, by_id["BITB-304"])[1] == "Anyone (bookkeeping)"
    needed, who = release_notes.story_needs(r1, by_id["BITB-305"])
    assert "a\\|pipe case" in needed  # a pipe would break the markdown table
    assert who == "Build session (not started)"
    assert release_notes.story_needs(r1, by_id["BITB-306"])[0].startswith("No acceptance criteria")


def test_release_status_groups_by_state_and_hides_done_and_other_milestones(r1: Path) -> None:
    block = release_notes.release_status(backlog.load_all(r1), "R1", r1, "R1: Safe chat", "9.9.9")
    assert block.startswith(release_notes.STATUS_BLOCK_START)
    assert block.rstrip().endswith(release_notes.STATUS_BLOCK_END)
    assert "## ⏸️ Not ready to release: R1: Safe chat" in block
    assert "**6 of 7 stories are not done**" in block
    assert "🔴 Blocked: 1 · 🟡 In progress: 1 · 🔵 In review: 2 · ⚪ Not started: 2" in block
    order = [
        block.index(h)
        for h in ("### 🔴 Blocked", "### 🟡 In progress", "### 🔵 In review", "### ⚪ Not started")
    ]
    assert order == sorted(order)
    assert "BITB-307" not in block  # done
    assert "BITB-308" not in block  # another milestone
    assert "release/hotfix" in block
    assert "`release-notes/9.9.9/` is missing" in block


def test_release_status_complete_hotfix_open_prs_and_ready_notes(tmp_path: Path) -> None:
    _write_story(tmp_path, "BITB-401", "done", "R1", "- [x] Shipped")
    stories = backlog.load_all(tmp_path)
    assert "## ✅ R1 is complete" in release_notes.release_status(stories, "R1", tmp_path)
    held = release_notes.release_status(stories, "R1", tmp_path, open_prs=["- #7 A PR"])
    assert "Not ready to release" in held and "- #7 A PR" in held
    _write_story(tmp_path, "BITB-402", "todo", "R1", "- [ ] Pending")
    stories = backlog.load_all(tmp_path)
    assert "## 🚑 Hotfix release" in release_notes.release_status(
        stories, "R1", tmp_path, hotfix=True
    )
    _write_notes(tmp_path, "2.0.0")
    assert "✅ ready in all 11 languages" in release_notes.release_status(
        stories, "R1", tmp_path, version="2.0.0"
    )


def _release_please_split(body: str) -> tuple[str, str]:
    """Port of release-please's splitBody (src/util/pull-request-body.ts): notes between the
    first and the last '---' line, header before, footer after."""
    lines = body.strip().replace("\r\n", "\n").split("\n")
    index = lines.index("---")
    last = max(i for i, line in enumerate(lines) if line == "---")
    if last == index:
        last = len(lines) - 1
    return "\n".join(lines[index + 1 : last]), "\n".join(lines[last + 1 :])


RELEASE_PLEASE_BODY = (
    ":robot: I have created a release *beep* *boop*\n---\n\n\n## [1.64.0](https://x/compare) (2026-12-08)\n\n"
    "### Features\n\n* **api:** a thing (#1)\n\n---\nThis PR was generated with [Release Please](https://x).\n"
)


def test_splice_status_keeps_release_please_notes_parseable(r1: Path) -> None:
    block = release_notes.release_status(backlog.load_all(r1), "R1", r1, "R1: Safe chat", "9.9.9")
    spliced = release_notes.splice_status(RELEASE_PLEASE_BODY, block)
    assert spliced.startswith(release_notes.STATUS_BLOCK_START)
    assert ":robot: I have created a release" in spliced
    # The tag and GitHub Release are built from this content: it must not change.
    assert _release_please_split(spliced) == _release_please_split(RELEASE_PLEASE_BODY)


def test_splice_status_is_idempotent_and_replaces_an_old_block(r1: Path) -> None:
    stories = backlog.load_all(r1)
    first = release_notes.release_status(stories, "R1", r1, "R1")
    once = release_notes.splice_status(RELEASE_PLEASE_BODY, first)
    assert release_notes.splice_status(once, first) == once
    _write_story(r1, "BITB-309", "todo", "R1", "- [ ] New")
    second = release_notes.release_status(backlog.load_all(r1), "R1", r1, "R1")
    twice = release_notes.splice_status(once, second)
    assert twice.count(release_notes.STATUS_BLOCK_START) == 1
    assert "BITB-309" in twice and _release_please_split(twice) == _release_please_split(
        RELEASE_PLEASE_BODY
    )


def test_status_block_never_contains_a_triple_dash_line(r1: Path) -> None:
    block = release_notes.release_status(backlog.load_all(r1), "R1", r1, "R1")
    assert all(line.strip() != "---" for line in block.splitlines())


def test_cli_status_and_splice_status(r1: Path, tmp_path_factory, capsys, monkeypatch) -> None:
    prs = tmp_path_factory.mktemp("prs") / "open.txt"
    prs.write_text("- #5 Some open PR\n\n", encoding="utf-8")
    root = ["--root", str(r1)]
    assert release_notes.main([*root, "status", "--milestone", "R1", "--open-prs", str(prs)]) == 0
    block = capsys.readouterr().out
    assert "- #5 Some open PR" in block and "BITB-301" in block
    block_file = prs.with_name("block.md")
    block_file.write_text(block, encoding="utf-8")
    monkeypatch.setattr(sys, "stdin", io.StringIO(RELEASE_PLEASE_BODY))
    assert release_notes.main([*root, "splice-status", str(block_file)]) == 0
    assert _release_please_split(capsys.readouterr().out) == _release_please_split(
        RELEASE_PLEASE_BODY
    )
