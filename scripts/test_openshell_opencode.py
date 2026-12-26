"""BITB-466: k8s/openshell/opencode.sh, run against stub `openshell` and `kubectl` commands."""

import json
import os
import subprocess
from pathlib import Path

import pytest
import yaml

SCRIPT = Path(__file__).resolve().parents[1] / "k8s" / "openshell" / "opencode.sh"


PROFILE = SCRIPT.parent / "providers" / "github.yaml"


def committed():
    """The committed profile as `provider profile export -o json` serialises it."""
    added_by_gateway = {"resource_version": 1, "source": "custom", "scope": "platform"}
    return {**yaml.safe_load(PROFILE.read_text()), **added_by_gateway}


def run(
    tmp_path,
    *args,
    exists,
    cloned=True,
    profile=None,
    scoped=None,
    attached=False,
    kind="github",
    fail="",
):
    home = tmp_path / "home"
    mtls = home / ".config/openshell/gateways/k8s/mtls"
    mtls.mkdir(parents=True)
    for name in ("ca.crt", "tls.crt", "tls.key"):
        (mtls / name).write_text("x")
    bin_dir = home / ".local/bin"
    bin_dir.mkdir(parents=True)
    log = tmp_path / "calls"
    glob_file, own_file = tmp_path / "global.json", tmp_path / "own.json"
    if profile is not None:
        glob_file.write_text(json.dumps(profile))
        if scoped is not False:
            own_file.write_text(json.dumps(scoped or profile))
    listed = json.dumps([{"name": "openrouter"}] + ([{"name": "github"}] if attached else []))
    (bin_dir / "openshell").write_text(
        f'#!/bin/sh\necho "$@" >>"{log}"\n'
        'case "$1 $2" in\n'
        '  "gateway list") echo k8s ;;\n'
        f'  "sandbox get") exit {0 if exists else 1} ;;\n'
        f'  "sandbox exec") case "$*" in *"test -d"*) exit {0 if cloned else 1} ;;\n'
        f'    *merge-upstream*) exit {1 if fail == "sync" else 0} ;; esac ;;\n'
        f'  "provider get") echo "  Type: {kind}"; exit {1 if profile is None or fail == "get" else 0} ;;\n'
        f'  "provider profile") case "$*" in *--global*) f="{glob_file}" ;; *) f="{own_file}" ;; esac\n'
        '    [ -f "$f" ] && cat "$f" || exit 1 ;;\n'
        f'  "sandbox provider") if [ "$3" = "{fail}" ]; then exit 1; elif [ "$3" = list ]; then echo \'{listed}\'; fi ;;\n'
        "esac\n"
    )
    (bin_dir / "kubectl").write_text("#!/bin/sh\nexit 0\n")
    for stub in bin_dir.iterdir():
        stub.chmod(0o755)
    env = {"HOME": str(home), "PATH": f"{bin_dir}:{os.environ['PATH']}"}
    subprocess.run(["bash", str(SCRIPT), *args], env=env, check=True, timeout=60)
    return log.read_text().splitlines()


@pytest.mark.parametrize("exists", [True, False])
def test_creates_the_sandbox_only_when_missing_then_starts_opencode(tmp_path, exists):
    calls = run(tmp_path, exists=exists)
    created = [c for c in calls if c.startswith("sandbox create")]
    assert len(created) == (0 if exists else 1)
    if created:
        assert "--provider openrouter" in created[0]
    assert calls[-1] == (
        "sandbox exec --name dev --workdir /sandbox/getinspiredbythebible -- opencode --standalone"
    )


def test_runs_the_given_command(tmp_path):
    assert run(tmp_path, "gh", "--version", exists=True)[-1].endswith("-- gh --version")


def test_rm_deletes_and_creates_nothing(tmp_path):
    calls = run(tmp_path, "rm", exists=False)
    assert calls[-1] == "sandbox delete dev"
    assert not any(c.startswith(("sandbox create", "sandbox exec")) for c in calls)


@pytest.mark.parametrize("cloned", [True, False])
def test_clones_read_only_only_when_the_repo_is_missing(tmp_path, cloned):
    calls = run(tmp_path, exists=True, cloned=cloned)
    updates = [c for c in calls if c.startswith("policy update")]
    assert len(updates) == (0 if cloned else 2)
    assert any("git clone" in c for c in calls) is not cloned
    assert not any("receive-pack" in c for c in calls)
    if not cloned:
        assert "--add-endpoint github.com:443:read-only:rest:enforce" in updates[0]
        post = "github.com:443:POST:/zioalex/getinspiredbythebible.git/git-upload-pack"
        assert updates[1].endswith(f"--add-allow {post}")


def attaches(calls):
    return [c for c in calls if c.startswith("sandbox provider attach")]


def test_without_a_github_provider_nothing_is_attached(tmp_path):
    calls = run(tmp_path, exists=True)
    assert not attaches(calls)
    assert not any("setup-git" in c for c in calls)
    assert not syncs(calls)


@pytest.mark.parametrize("attached", [True, False])
def test_attaches_the_bot_provider_and_adds_the_fork_remote(tmp_path, attached):
    calls = run(tmp_path, exists=True, profile=committed(), attached=attached)
    assert attaches(calls) == ([] if attached else ["sandbox provider attach dev github --wait"])
    setup = next(c for c in calls if "setup-git" in c)
    assert "https://github.com/vq-devbot0/getinspiredbythebible.git" in setup
    assert "remote.pushDefault fork" in setup
    assert syncs(calls) == [
        "sandbox exec --name dev -- gh api --silent -X POST "
        "repos/vq-devbot0/getinspiredbythebible/merge-upstream -f branch=main"
    ]
    # After the token is attached, before OpenCode starts.
    assert calls.index(setup) < calls.index(syncs(calls)[0]) < len(calls) - 1


def test_a_failed_fork_sync_does_not_stop_the_start(tmp_path):
    calls = run(tmp_path, exists=True, profile=committed(), attached=True, fail="sync")
    assert calls[-1].endswith("-- opencode --standalone")


def widened(change):
    profile = committed()
    change(profile["endpoints"])
    return profile


def allow(method, path):
    return lambda ends: ends[2]["rules"].append({"allow": {"method": method, "path": path}})


UNSAFE = {
    "push-upstream": allow("POST", "/zioalex/getinspiredbythebible.git/git-receive-pack"),
    "post-anything": allow("POST", "/**"),
    "glob-push": allow("POST", "/zioalex/*/git-receive-*"),
    "any-method": allow("*", "**"),
    "graphql-full": lambda ends: ends[1].update(access="full"),
    "audit-only": lambda ends: ends[2].update(enforcement="audit"),
    "raw-endpoint": lambda ends: ends.append({"host": "github.com", "port": 443}),
    "other-host": lambda ends: ends[0].update(host="example.com"),
    "extra-key": lambda ends: ends[2].update(allow_encoded_slash=True),
    "graphql-everywhere": lambda ends: ends[1].update(path="/**"),
    "graphql-on-rest-path": lambda ends: ends[1].update(path="/repos/**"),
    "graphql-without-path": lambda ends: ends[1].pop("path"),
}


def syncs(calls):
    return [c for c in calls if "merge-upstream" in c]


def assert_not_used(calls):
    assert not attaches(calls)
    assert not any("setup-git" in c for c in calls)
    assert not syncs(calls)


@pytest.mark.parametrize("change", UNSAFE.values(), ids=UNSAFE.keys())
def test_refuses_a_profile_that_allows_more(tmp_path, change):
    assert_not_used(run(tmp_path, exists=True, profile=widened(change)))


def test_refuses_when_a_workspace_profile_shadows_the_global_one(tmp_path):
    scoped = widened(UNSAFE["post-anything"])
    assert_not_used(run(tmp_path, exists=True, profile=committed(), scoped=scoped))


def test_refuses_a_provider_of_another_type(tmp_path):
    assert_not_used(run(tmp_path, exists=True, profile=committed(), kind="generic"))


def test_detaches_an_unsafe_provider_that_is_already_attached(tmp_path):
    profile = widened(UNSAFE["push-upstream"])
    calls = run(tmp_path, exists=True, profile=profile, attached=True)
    assert "sandbox provider detach dev github --wait" in calls
    assert_not_used(calls)


@pytest.mark.parametrize("extra", [{"binaries": ["/**"]}, {"files": []}], ids=["binaries", "files"])
def test_refuses_changes_outside_the_endpoints(tmp_path, extra):
    assert_not_used(run(tmp_path, exists=True, profile={**committed(), **extra}))


def test_a_failed_listing_stops_before_the_sandbox_is_opened(tmp_path):
    with pytest.raises(subprocess.CalledProcessError):
        run(tmp_path, exists=True, profile=committed(), fail="list")


def test_refuses_when_a_profile_cannot_be_read(tmp_path):
    assert_not_used(run(tmp_path, exists=True, profile=committed(), scoped=False))


def test_detaches_when_the_provider_lookup_fails_for_an_attached_token(tmp_path):
    calls = run(tmp_path, exists=True, profile=committed(), attached=True, fail="get")
    assert "sandbox provider detach dev github --wait" in calls
    assert_not_used(calls)


def update_snippet():
    return SCRIPT.read_text().split("update='", 1)[1].split("'\n", 1)[0]


def git(cwd, *args):
    ident = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
    return subprocess.run(
        ["git", *ident, *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.mark.parametrize("state", ["clean", "untracked", "edited", "branch", "diverged"])
def test_updates_only_a_clean_main(tmp_path, state):
    upstream, clone = tmp_path / "upstream", tmp_path / "clone"
    git(tmp_path, "init", "-q", "-b", "main", str(upstream))
    (upstream / "a").write_text("1")
    git(upstream, "add", "a")
    git(upstream, "commit", "-qm", "one")
    git(tmp_path, "clone", "-q", str(upstream), str(clone))
    (upstream / "a").write_text("2")
    git(upstream, "commit", "-qam", "two")
    if state == "untracked":
        (clone / "notes").write_text("mine")
    elif state == "edited":
        (clone / "a").write_text("mine")
    elif state == "branch":
        git(clone, "checkout", "-qb", "work")
    elif state == "diverged":
        (clone / "b").write_text("mine")
        git(clone, "add", "b")
        git(clone, "commit", "-qm", "local")
    before = git(clone, "rev-parse", "HEAD")

    subprocess.run(["sh", "-c", update_snippet(), "sh", str(clone)], check=True, timeout=60)

    updated = state in ("clean", "untracked")
    expected = git(upstream, "rev-parse", "HEAD") if updated else before
    assert git(clone, "rev-parse", "HEAD") == expected
    if state == "edited":
        assert (clone / "a").read_text() == "mine"


@pytest.mark.parametrize("cloned", [True, False])
def test_updates_an_existing_clone_and_not_a_new_one(tmp_path, cloned):
    calls = run(tmp_path, exists=True, cloned=cloned)
    assert any("merge --quiet --ff-only" in c for c in calls) is cloned
