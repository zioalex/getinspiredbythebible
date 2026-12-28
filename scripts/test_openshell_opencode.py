"""BITB-466: k8s/openshell/opencode.sh, run against stub `openshell` and `kubectl` commands."""

import json
import os
import re
import subprocess
from pathlib import Path

import pytest
import yaml

SCRIPT = Path(__file__).resolve().parents[1] / "k8s" / "openshell" / "opencode.sh"


PROFILE = SCRIPT.parent / "providers" / "github.yaml"
SHA = "0123456789abcdef0123456789abcdef01234567"
NEWEST = f"ghcr.io/zioalex/openshell-opencode:2.7.0-{SHA}"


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
    curl="ok",
    pvc=True,
    env=None,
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
    # BITB-511: the workspace volume. pvc: True when `get pvc` finds it.
    (bin_dir / "kubectl").write_text(
        "#!/bin/sh\n"
        f'echo "$*" >>"{tmp_path / "kubectl"}"\n'
        f'case "$*" in *"apply -f -"*) cat >"{tmp_path / "applied"}" ;; esac\n'
        f'case "$*" in *"get pvc"*) exit {0 if pvc else 1} ;; esac\n'
        "exit 0\n"
    )
    # BITB-506: the lookups of the newest image. curl: ok | api (GitHub fails) | version | unpublished
    (bin_dir / "curl").write_text(
        "#!/bin/sh\n"
        f'echo "$*" >>"{tmp_path / "curls"}"\n'
        f'mode="{curl}"\n'
        'case "$*" in\n'
        '  *api.github.com*) [ "$mode" = api ] && exit 22; echo \'[{"sha": "' + SHA + "\"}]' ;;\n"
        '  *raw.githubusercontent.com*) [ "$mode" = version ] && exit 22; echo "ARG OPENCODE_VERSION=2.7.0" ;;\n'
        '  *ghcr.io/token*) echo \'{"token": "t"}\' ;;\n'
        '  *ghcr.io/v2*) [ "$mode" = unpublished ] && exit 22; exit 0 ;;\n'
        "  *) exit 22 ;;\n"
        "esac\n"
    )
    for stub in bin_dir.iterdir():
        stub.chmod(0o755)
    full_env = {"HOME": str(home), "PATH": f"{bin_dir}:{os.environ['PATH']}", **(env or {})}
    done = subprocess.run(
        ["bash", str(SCRIPT), *args],
        env=full_env,
        check=True,
        timeout=60,
        capture_output=True,
        text=True,
    )
    (tmp_path / "out").write_text(done.stdout + done.stderr)
    return log.read_text().splitlines()


@pytest.mark.parametrize("exists", [True, False])
def test_creates_the_sandbox_only_when_missing_then_starts_opencode(tmp_path, exists):
    calls = run(tmp_path, exists=exists)
    created = [c for c in calls if c.startswith("sandbox create")]
    assert len(created) == (0 if exists else 1)
    if created:
        assert "--provider openrouter" in created[0]
    assert calls[-1] == (
        "sandbox exec --name dev --workdir /sandbox/persist/getinspiredbythebible -- opencode --standalone"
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


# BITB-506: which image a new sandbox gets.
def image_of(calls):
    created = [c for c in calls if c.startswith("sandbox create")]
    assert len(created) == 1
    return created[0].split("--from ")[1].split()[0]


def fallback():
    return re.search(r"^FALLBACK_IMAGE=(\S+)$", SCRIPT.read_text(), re.M).group(1)


def test_a_new_sandbox_uses_the_newest_published_image(tmp_path):
    assert image_of(run(tmp_path, exists=False)) == NEWEST
    assert f"Using the newest sandbox image: {NEWEST}" in (tmp_path / "out").read_text()
    urls = (tmp_path / "curls").read_text()
    assert f"raw.githubusercontent.com/zioalex/getinspiredbythebible/{SHA}/" in urls
    assert f"manifests/2.7.0-{SHA}" in urls
    assert "path=k8s/openshell/image" in urls


@pytest.mark.parametrize(
    "args,env",
    [
        (("--image", "reg/x:1"), {}),
        (("--image=reg/x:1",), {}),
        ((), {"OPENSHELL_IMAGE": "reg/x:1"}),
        (("--image", "reg/x:1"), {"OPENSHELL_IMAGE": "reg/other:2"}),
    ],
)
def test_an_image_given_by_the_user_is_used_without_lookups(tmp_path, args, env):
    calls = run(tmp_path, *args, exists=False, env=env)
    assert image_of(calls) == "reg/x:1"
    assert not (tmp_path / "curls").exists()
    assert calls[-1].endswith("-- opencode --standalone")


def test_the_image_option_is_not_passed_on_to_the_command(tmp_path):
    calls = run(tmp_path, "--image", "reg/x:1", "gh", "--version", exists=False)
    assert calls[-1].endswith("-- gh --version")


@pytest.mark.parametrize("curl", ["api", "version", "unpublished"])
def test_falls_back_to_the_pinned_image_and_says_why(tmp_path, curl):
    assert image_of(run(tmp_path, exists=False, curl=curl)) == fallback()
    out = (tmp_path / "out").read_text()
    assert "Could not" in out or "not in the registry" in out
    assert "last known sandbox image" in out


@pytest.mark.parametrize("args", [("--image",), ("--image", "")])
def test_the_image_option_needs_a_value(tmp_path, args):
    with pytest.raises(subprocess.CalledProcessError):
        run(tmp_path, *args, exists=False)


def test_an_existing_sandbox_ignores_the_image_and_says_so(tmp_path):
    calls = run(tmp_path, "--image", "reg/x:1", exists=True)
    assert not any(c.startswith("sandbox create") for c in calls)
    assert "already exists" in (tmp_path / "out").read_text()
    assert not (tmp_path / "curls").exists()


def test_an_existing_sandbox_makes_no_lookups_and_prints_no_notice(tmp_path):
    run(tmp_path, exists=True)
    assert not (tmp_path / "curls").exists()
    assert "already exists" not in (tmp_path / "out").read_text()


# BITB-511: /sandbox/persist is a PVC that outlives the sandbox (the clone and OpenCode's sessions live in it).
def kubectl_calls(tmp_path):
    log = tmp_path / "kubectl"
    # The port-forward to the gateway is not about the volume.
    lines = log.read_text().splitlines() if log.exists() else []
    return [c for c in lines if "port-forward" not in c]


def test_a_new_sandbox_mounts_its_own_writable_pvc_below_sandbox(tmp_path):
    calls = run(tmp_path, exists=False, pvc=True)
    created = next(c for c in calls if c.startswith("sandbox create"))
    config = json.loads(created.split("--driver-config-json ")[1].split(" --detach")[0])
    kubernetes = config["kubernetes"]
    claim = kubernetes["volumes"][0]
    assert claim["persistent_volume_claim"] == {"claim_name": "workspace-dev", "read_only": False}
    (mount,) = kubernetes["containers"]["agent"]["volume_mounts"]
    # The gateway reserves the name "workspace" for its own volume and rejects it (BITB-511).
    assert claim["name"] != "workspace"
    # ... and so is the mount path /sandbox: the volume goes below it.
    assert mount == {"name": claim["name"], "mount_path": "/sandbox/persist", "read_only": False}
    assert not any(c.startswith("apply") or " apply " in c for c in kubectl_calls(tmp_path))


def test_a_missing_pvc_is_created_with_the_label_the_gateway_admits(tmp_path):
    run(tmp_path, exists=False, pvc=False)
    assert any("-n openshell apply -f -" in c for c in kubectl_calls(tmp_path))
    pvc = yaml.safe_load((tmp_path / "applied").read_text())
    assert pvc["kind"] == "PersistentVolumeClaim"
    assert pvc["metadata"]["name"] == "workspace-dev"
    assert pvc["metadata"]["labels"] == {"openshell.ai/sandbox-attachable": "true"}
    assert pvc["spec"]["accessModes"] == ["ReadWriteOnce"]
    assert pvc["spec"]["resources"]["requests"]["storage"] == "10Gi"


def test_the_sandbox_name_namespace_and_size_choose_the_pvc(tmp_path):
    env = {"SANDBOX": "x", "OPENSHELL_NAMESPACE": "ns", "OPENSHELL_WORKSPACE_SIZE": "3Gi"}
    calls = run(tmp_path, exists=False, pvc=False, env=env)
    assert any("-n ns apply -f -" in c for c in kubectl_calls(tmp_path))
    pvc = yaml.safe_load((tmp_path / "applied").read_text())
    assert pvc["metadata"]["name"] == "workspace-x"
    assert pvc["spec"]["resources"]["requests"]["storage"] == "3Gi"
    assert '"claim_name":"workspace-x"' in next(c for c in calls if c.startswith("sandbox create"))


def test_an_existing_sandbox_neither_creates_nor_checks_the_pvc(tmp_path):
    run(tmp_path, exists=True, pvc=False)
    assert kubectl_calls(tmp_path) == []


def test_rm_keeps_the_workspace_volume(tmp_path):
    calls = run(tmp_path, "rm", exists=True)
    assert calls == ["gateway list", "sandbox list", "sandbox delete dev"]
    assert not any("delete pvc" in c for c in kubectl_calls(tmp_path))
    assert "Kept the workspace volume workspace-dev" in (tmp_path / "out").read_text()


def test_rm_purge_deletes_the_sandbox_then_its_volume(tmp_path):
    calls = run(tmp_path, "rm", "--purge", exists=True)
    assert calls[-1] == "sandbox delete dev"
    assert kubectl_calls(tmp_path) == ["-n openshell delete pvc workspace-dev --ignore-not-found"]


def test_rm_refuses_an_unknown_option_and_deletes_nothing(tmp_path):
    with pytest.raises(subprocess.CalledProcessError) as raised:
        run(tmp_path, "rm", "--all", exists=True)
    assert raised.value.returncode == 2
    assert "only --purge" in raised.value.stderr


def test_the_pre_commit_cache_link_is_restored_before_opencode_starts(tmp_path):
    calls = run(tmp_path, exists=True)
    link = [i for i, c in enumerate(calls) if "pre-commit-cache" in c]
    assert len(link) == 1
    assert link[0] < len(calls) - 1
    assert "ln -sfn /usr/local/share/pre-commit-cache" in calls[link[0]]


def test_values_enable_driver_config_and_admit_the_label_opencode_sh_sets():
    values = yaml.safe_load((SCRIPT.parent / "values.yaml").read_text())
    kubernetes = values["server"]["drivers"]["kubernetes"]
    assert kubernetes["allowDriverConfig"] is True
    assert kubernetes["resourceAdmission"] == {
        "enabled": True,
        "requiredLabels": {"openshell.ai/sandbox-attachable": "true"},
    }


def test_opencode_data_is_linked_into_the_volume_on_every_start(tmp_path):
    joined = "\n".join(run(tmp_path, exists=True, pvc=True))
    assert 'ln -sfn "$1/opencode" "$HOME/.local/share/opencode" sh /sandbox/persist' in joined


def plugin_link_snippet():
    match = re.search(r"sh -c \\\n    '(cache=.*?done)' sh (\S+)", SCRIPT.read_text(), re.S)
    assert match, "the plugin link step is missing"
    return match.groups()


def test_baked_plugins_are_linked_before_opencode_starts(tmp_path):
    run(tmp_path, exists=True)
    # The multi-line snippet spans several lines of the call log.
    log = (tmp_path / "calls").read_text()
    assert log.index("sh /usr/local/share/opencode-plugins") < log.index("opencode --standalone")


@pytest.mark.parametrize("before", ["nothing", "failed download", "old link"])
def test_the_plugin_link_replaces_whatever_is_there(tmp_path, before):
    name = "some-plugin@1.0.0"
    baked = tmp_path / "baked"
    (baked / name).mkdir(parents=True)
    cache = tmp_path / "home/.cache/opencode/npm"
    if before != "nothing":
        cache.mkdir(parents=True)
        (cache / "other").mkdir()
    if before == "failed download":
        (cache / name).mkdir()
    elif before == "old link":
        (cache / name).symlink_to(tmp_path / "gone")
    snippet, _ = plugin_link_snippet()
    for _ in range(2):  # idempotent
        subprocess.run(
            ["sh", "-c", snippet, "sh", str(baked)],
            env={"HOME": str(tmp_path / "home"), "PATH": os.environ["PATH"]},
            check=True,
        )
    assert (cache / name).readlink() == baked / name
    assert list((baked / name).iterdir()) == []
    assert before == "nothing" or (cache / "other").is_dir()


def test_an_image_without_baked_plugins_is_left_alone(tmp_path):
    snippet, _ = plugin_link_snippet()
    subprocess.run(
        ["sh", "-c", snippet, "sh", str(tmp_path / "missing")],
        env={"HOME": str(tmp_path), "PATH": os.environ["PATH"]},
        check=True,
    )
    assert list(tmp_path.iterdir()) == []


def test_the_image_bakes_exactly_the_npm_plugins_of_opencode_json():
    config = json.loads((SCRIPT.parents[2] / "opencode.json").read_text())
    wanted = [p if isinstance(p, str) else p[0] for p in config["plugin"]]
    dockerfile = (SCRIPT.parent / "image" / "Dockerfile").read_text()
    baked = re.findall(r"^ARG OPENCODE_PLUGIN=(\S+)$", dockerfile, re.M)
    assert baked == wanted, "update OPENCODE_PLUGIN in k8s/openshell/image/Dockerfile"
    _, directory = plugin_link_snippet()
    assert f"/npm {directory} " in dockerfile
