#!/usr/bin/env python3
"""Tests for scripts/pr_kind.py (BITB-366)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import backlog  # noqa: E402
import pr_kind  # noqa: E402

S = "docs/BACKLOG_STORIES/"


def _story(
    story_id: str,
    kind: str | None = None,
    milestone: str | None = None,
    created: str = "2026-11-27",
) -> str:
    lines = ["---", f"id: {story_id}", "status: todo", "priority: P2"]
    if kind:
        lines.append(f"kind: {kind}")
    if milestone:
        lines.append(f"milestone: {milestone}")
    lines += ["size: S", f"created: {created}", "---"]
    return "\n".join(lines) + f"\n\n# {story_id}: A story\n\nBody.\n"


@pytest.fixture
def root(tmp_path: Path) -> Path:
    files = {
        "BITB-101-feature.md": _story("BITB-101", "feature", "R1"),
        "BITB-102-nfr.md": _story("BITB-102", "nfr", "R1"),
        "BITB-103-fix.md": _story("BITB-103", "fix", "R1"),
        "BITB-104-chore.md": _story("BITB-104", "chore"),
        "BITB-105-spike.md": _story("BITB-105", "spike"),
        "BITB-106-fix-r2.md": _story("BITB-106", "fix", "R2"),
        "BITB-107-old.md": _story("BITB-107", created="2026-11-20"),
        "BITB-108-new.md": _story("BITB-108"),
        "BITB-109-fix.md": _story("BITB-109", "fix", "R1"),
    }
    for name, text in files.items():
        path = tmp_path / S / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return tmp_path


def _classify(root: Path, title: str, author: str = "someone", head_ref: str = "x"):
    return pr_kind.classify(title, author, head_ref, backlog.load_all(root))


@pytest.mark.parametrize(
    ("title", "kind", "milestone"),
    [
        ("feat(web): new thing (BITB-101)", "feature", "R1"),
        ("fix(api): rate-limit search (BITB-102)", "nfr", "R1"),
        ("feat(infra): failover hop (BITB-102)", "nfr", "R1"),
        ("perf(api): faster (BITB-102)", "nfr", "R1"),
        ("fix(android): crash (BITB-103)", "fix", "R1"),
        ("ci: retry install (BITB-104)", "chore", ""),
        ("docs(backlog): file stories (BITB-104)", "chore", ""),
        ("chore: decision record (BITB-105)", "spike", ""),
        ("revert: undo the feature (BITB-101)", "feature", "R1"),
        ("docs(backlog): close the story (BITB-102)", "nfr", "R1"),
        ("docs(backlog): record results (BITB-101)", "feature", "R1"),
        ("fix(api)!: breaking fix (BITB-103)", "fix", "R1"),
    ],
)
def test_valid_titles(root: Path, title: str, kind: str, milestone: str) -> None:
    result = _classify(root, title)
    assert result.errors == []
    assert (result.kind, result.milestone) == (kind, milestone)


def test_multiple_ids_same_kind_and_slash_form(root: Path) -> None:
    result = _classify(root, "fix(api): two fixes (BITB-103, BITB-109)")
    assert (
        result.errors == [] and result.kind == "fix" and result.stories == ["BITB-103", "BITB-109"]
    )
    assert _classify(root, "fix(api): slash (BITB-103/109)").stories == ["BITB-103", "BITB-109"]


@pytest.mark.parametrize(
    ("title", "needle"),
    [
        (
            "fix(opencode): watchdog (BITB-104)",
            "type `fix:` does not fit the stories' kind `chore`",
        ),
        (
            "feat(parity): registry (BITB-104)",
            "type `feat:` does not fit the stories' kind `chore`",
        ),
        ("feat: experiment (BITB-105)", "type `feat:` does not fit the stories' kind `spike`"),
        ("chore: new screen (BITB-101)", "type `chore:` does not fit the stories' kind `feature`"),
        ("feat(web): bug (BITB-103)", "type `feat:` does not fit the stories' kind `fix`"),
        ("ci: hardening (BITB-102)", "type `ci:` does not fit the stories' kind `nfr`"),
        ("docs(api): describe it (BITB-102)", "type `docs:` does not fit the stories' kind `nfr`"),
        ("fix: mixed (BITB-101, BITB-103)", "different kinds (feature: BITB-101; fix: BITB-103)"),
        (
            "fix: two releases (BITB-103, BITB-106)",
            "different milestones (R1: BITB-103; R2: BITB-106)",
        ),
        ("fix: no story", "names no BITB-NNN story"),
        ("fix: ghost (BITB-999)", "BITB-999 has no story file"),
        ("Fix the thing (BITB-103)", "is not a conventional commit"),
        ("fix: new story without kind (BITB-108)", "BITB-108 has no `kind`"),
    ],
)
def test_rule_violations(root: Path, title: str, needle: str) -> None:
    result = _classify(root, title)
    assert any(needle in e for e in result.errors), result.errors


def test_story_older_than_cutover_without_kind_only_warns(root: Path) -> None:
    result = _classify(root, "fix(api): old story (BITB-107)")
    assert result.errors == [] and result.kind == ""
    assert any("BITB-107 has no `kind`" in w for w in result.warnings)


@pytest.mark.parametrize(
    ("author", "head_ref"),
    [
        ("dependabot[bot]", "dependabot/pip/x"),
        ("github-actions[bot]", "anything"),
        ("zioalex", "release-please--branches--main"),
        ("zioalex", "release-notes--v1.63.0"),
    ],
)
def test_automation_is_skipped_as_chore(root: Path, author: str, head_ref: str) -> None:
    result = _classify(root, "build(deps): bump something", author, head_ref)
    assert result.skip and result.kind == "chore" and result.errors == []


def test_cli_json_and_github_output(root: Path, tmp_path: Path, capsys) -> None:
    out = tmp_path / "gh_output"
    code = pr_kind.main(
        [
            "--root",
            str(root),
            "--title",
            "fix(api): rate limit (BITB-102)",
            "--author",
            "someone",
            "--json",
            "--github-output",
            str(out),
        ]
    )
    assert code == 0
    data = json.loads(capsys.readouterr().out.splitlines()[0])
    assert data["kind"] == "nfr" and data["milestone"] == "R1" and data["product"] is True
    written = dict(line.split("=", 1) for line in out.read_text().splitlines())
    assert written == {
        "skip": "false",
        "kind": "nfr",
        "milestone": "R1",
        "product": "true",
        "release_train": "",
        "wip_limit": str(pr_kind.WIP_LIMIT),
    }


def test_cli_fails_with_annotation(root: Path, capsys) -> None:
    code = pr_kind.main(["--root", str(root), "--title", "fix(opencode): x (BITB-104)"])
    assert code == 1
    out = capsys.readouterr().out
    assert out.startswith("PR kind check: FAILED — 1 problem to fix")
    assert "  1. [PR title] the title type `fix:` does not fit the stories' kind `chore`" in out
    assert "Fix: change the title type to" in out
    assert "::error title=PR kind: PR title::the title type `fix:`" in out


def test_allowed_types_cover_every_kind_and_match_commitlint() -> None:
    assert set(pr_kind.ALLOWED_TYPES) == set(backlog.KINDS)
    commitlint = (_SCRIPTS_DIR.parent / "commitlint.config.cjs").read_text(encoding="utf-8")
    for types in pr_kind.ALLOWED_TYPES.values():
        for commit_type in types:
            assert f'"{commit_type}"' in commitlint, commit_type


def test_real_tree_r1_titles() -> None:
    """The open R1 PRs, as titled on 2026-11-26, classify against the real backlog."""
    stories = backlog.load_all(_SCRIPTS_DIR.parent)
    ok = pr_kind.classify(
        "fix(api): stop echoing raw exception text from public routes (BITB-317)", "a", "b", stories
    )
    assert (ok.kind, ok.milestone, ok.errors) == ("nfr", "R1", [])
    tooling = pr_kind.classify(
        "fix(opencode): add stream-stall watchdog (BITB-270)", "a", "b", stories
    )
    assert tooling.kind == "chore" and tooling.errors


# ------------------------------------------------- BITB-420: Completes / Part of / Release train


def _write(root: Path, name: str, front: dict[str, str], criteria: list[str]) -> None:
    lines = ["---"] + [f"{k}: {v}" for k, v in front.items()] + ["---", "", "# A story", ""]
    lines += ["## Acceptance criteria", "", *criteria, "", "## Notes", "", "- [ ] not a criterion"]
    path = root / S / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


@pytest.fixture
def decl_root(tmp_path: Path) -> Path:
    base = {"priority": "P2", "size": "S", "created": "2026-12-13"}
    _write(
        tmp_path,
        "BITB-201-done.md",
        {
            "id": "BITB-201",
            "status": "done",
            "kind": "nfr",
            "milestone": "R1",
            **base,
            "prs": "[77]",
        },
        ["- [x] built", "- [ ] Owner step: switch it on (moved to BITB-205)"],
    )
    _write(
        tmp_path,
        "BITB-202-open.md",
        {
            "id": "BITB-202",
            "status": "in-review",
            "kind": "nfr",
            "milestone": "R1",
            **base,
            "prs": "[77]",
        },
        ["- [x] built", "- [ ] Owner step: terraform apply"],
    )
    _write(
        tmp_path,
        "BITB-203-done-left.md",
        {
            "id": "BITB-203",
            "status": "done",
            "kind": "nfr",
            "milestone": "R1",
            **base,
            "prs": "[77]",
        },
        ["- [x] built", "- [ ] Owner step: terraform apply"],
    )
    _write(
        tmp_path,
        "BITB-204-chore.md",
        {"id": "BITB-204", "status": "done", "kind": "chore", **base, "prs": "[77]"},
        ["- [x] done"],
    )
    _write(
        tmp_path,
        "BITB-206-fix-no-ms.md",
        {"id": "BITB-206", "status": "done", "kind": "fix", **base, "prs": "[77]"},
        ["- [x] done"],
    )
    return tmp_path


def _decl(root: Path, title: str, body: str, pr: int = 77):
    return pr_kind.classify(
        title, "someone", "x", backlog.load_all(root), body=body, pr_number=pr, root=root
    )


TEMPLATE_BODY = """## Outcome

<!-- Completes: BITB-999 is only an example inside a comment -->
- **Kind:** nfr
- **Completes:** BITB-201
- **Release train:** R1
"""


def test_template_style_declaration_passes(decl_root: Path) -> None:
    result = _decl(decl_root, "fix(api): x (BITB-201)", TEMPLATE_BODY)
    assert result.errors == [], result.errors
    assert result.completes == ["BITB-201"] and result.release_train == "R1"


def test_part_of_an_open_story_passes(decl_root: Path) -> None:
    body = "Part of: BITB-202\nRelease train: r1"
    assert _decl(decl_root, "feat(infra): y (BITB-202)", body).errors == []


def test_chore_without_milestone_declares_none(decl_root: Path) -> None:
    body = "- Completes: BITB-204\n- Release train: none (internal tooling)"
    assert _decl(decl_root, "ci: z (BITB-204)", body).errors == []


@pytest.mark.parametrize(
    ("title", "body", "needle"),
    [
        (
            "fix(api): x (BITB-201)",
            "Release train: R1",
            "BITB-201 is in the title but the description does not say",
        ),
        (
            "feat(a): y (BITB-202)",
            "Completes: BITB-202\nRelease train: R1",
            "its status is `in-review`",
        ),
        (
            "fix(a): y (BITB-203)",
            "Completes: BITB-203\nRelease train: R1",
            "1 unticked acceptance criteria",
        ),
        ("fix(a): y (BITB-201)", "Part of: BITB-201\nRelease train: R1", "but declared `Part of`"),
        (
            "fix(a): y (BITB-201)",
            "Completes: BITB-201\nPart of: BITB-201\nRelease train: R1",
            "both `Completes` and `Part of`",
        ),
        (
            "fix(a): y (BITB-201)",
            "Completes: BITB-201, BITB-202\nRelease train: R1",
            "BITB-202 is declared in the description but not named in the title",
        ),
        ("fix(a): y (BITB-201)", "Completes: BITB-201", "has no `Release train:"),
        (
            "fix(a): y (BITB-201)",
            "Completes: BITB-201\nRelease train: R2",
            "the stories' milestone is R1",
        ),
        (
            "fix(a): y (BITB-206)",
            "Completes: BITB-206\nRelease train: none",
            "must ship in a release",
        ),
        ("ci: y (BITB-204)", "Completes: BITB-204\nRelease train: R3", "add `milestone: R3`"),
    ],
)
def test_declaration_violations(decl_root: Path, title: str, body: str, needle: str) -> None:
    errors = _decl(decl_root, title, body).errors
    assert any(needle in e for e in errors), errors


def test_pr_number_must_be_in_prs(decl_root: Path) -> None:
    errors = _decl(decl_root, "fix(api): x (BITB-201)", TEMPLATE_BODY, pr=1415).errors
    assert any("add 1415 to `prs:` in its front matter" in e for e in errors), errors
    assert _decl(decl_root, "fix(api): x (BITB-201)", TEMPLATE_BODY, pr=0).errors == []


def test_unticked_criteria_ignore_other_sections_and_moved_items(decl_root: Path) -> None:
    stories = {s.id: s for s in backlog.load_all(decl_root)}
    assert backlog.unticked_criteria(decl_root, stories["BITB-201"]) == []
    assert backlog.unticked_criteria(decl_root, stories["BITB-202"]) == [
        "Owner step: terraform apply"
    ]


def test_no_body_skips_the_declaration_checks(decl_root: Path) -> None:
    result = pr_kind.classify("fix(api): x (BITB-203)", "a", "b", backlog.load_all(decl_root))
    assert result.errors == []


def test_automation_skips_the_declaration_checks(decl_root: Path) -> None:
    result = pr_kind.classify(
        "build(deps): bump", "dependabot[bot]", "dependabot/x", [], body="", pr_number=5
    )
    assert result.skip and result.errors == []


def test_cli_reads_body_and_pr_number(decl_root: Path, capsys) -> None:
    args = ["--root", str(decl_root), "--title", "fix(api): x (BITB-201)", "--body", TEMPLATE_BODY]
    assert pr_kind.main([*args, "--pr-number", "77"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("PR kind check: PASSED")
    assert "release train: R1" in out
    assert pr_kind.main([*args, "--pr-number", "78"]) == 1


def test_report_points_at_story_file_and_suggests_train(decl_root: Path, capsys) -> None:
    code = pr_kind.main(
        [
            "--root",
            str(decl_root),
            "--title",
            "fix(a): y (BITB-201)",
            "--body",
            "Completes: BITB-201",
        ]
    )
    out = capsys.readouterr().out
    assert code == 1
    assert "release train: (not declared)" in out
    assert "[PR description] the description has no `Release train:` line" in out
    assert "Fix: add the line `Release train: R1`" in out


def test_report_lists_checks_skipped_after_title_errors(
    decl_root: Path, tmp_path: Path, capsys
) -> None:
    summary = tmp_path / "summary.md"
    code = pr_kind.main(
        [
            "--root",
            str(decl_root),
            "--title",
            "Fix the thing",
            "--body",
            "",
            "--step-summary",
            str(summary),
        ]
    )
    out = capsys.readouterr().out
    assert code == 1
    assert "release train: (not checked)" in out
    assert "Not checked yet (fix the problems above first)" in out
    assert "### PR kind check" in summary.read_text(encoding="utf-8")


def test_annotation_escapes_newlines() -> None:
    assert pr_kind._annotation("a\nb 100%") == "a%0Ab 100%25"
