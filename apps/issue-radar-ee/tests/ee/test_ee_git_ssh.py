"""A GitLab that takes git over SSH only (``ee_git_ssh``): a forge's ``git_ssh``
sends every git of that forge to its SSH address under the person's own key,
and no role's token goes to git.

No real ssh runs here: a stand-in ``ssh`` on this computer records how it was
called and serves a local repository, so real git fetches and pushes through it.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from kirocrew_ee.issue_radar.backend import (
    ee_config,
    ee_creds,
    ee_forge_gate,
    ee_git_ssh,
    ee_shim,
    ee_steps,
    gitlab_client,
)
from kirocrew_ee.issue_radar.backend import ee_setup_routes as setup

from . import test_ee_setup_routes as rt
from .test_ee_setup_routes import gw  # noqa: F401 - the gateway fixture of the setup routes
from .test_ee_shim import (  # noqa: F401 - env is the fixture
    AUTO_TOKEN,
    CREW_TOKEN,
    GIT,
    HOST,
    MERGER_TOKEN,
    _agent_clone,
    _agent_git_env,
    _refused_read_only,
    _run,
    _store,
    _use_real_git,
    env,
    needs_git,
)
from .test_ee_via import proxy  # noqa: F401 - the fake sign-in proxy fixture

SSH = "git@ssh.stand.example"
BASE = f"ssh://{SSH}"
CREW = "ee-ws/c1/repo"
AGENT_ENV = {"KIROCREW_SCRATCH": "/tmp/x", "KIRO_SESSION_ID": "s1"}

# The stand-in ssh: one line per call in the log; `deny` beside it makes it answer as a
# code host that accepts no key; else it serves the repositories under `root`.
STUB = """#!/bin/sh
d=$(dirname "$0")
echo "$*" >> "$d/log"
if [ -e "$d/deny" ]; then echo "git@ssh.stand.example: Permission denied (publickey)." >&2; exit 255; fi
for last; do :; done
case "$last" in git-*) ;; *) echo "Welcome to GitLab, @someone!"; exit 0;; esac  # `ssh -T`: a sign-in, no command
verb=${last%% *}
path=$(printf '%s' "$last" | sed "s/^[^ ]* '\\(.*\\)'$/\\1/")
exec "__GIT__" "${verb#git-}" "$d/root$path"
"""


def _with_ssh(tmp: Path, value: object = SSH, **forge) -> Path:
    """The store with ``git_ssh`` on the GitLab forge, the stand-in ssh, and a
    repository behind it; the stand-in's folder."""
    _store(tmp)
    doc = json.loads(ee_creds.roles_path().read_text())
    doc["forges"]["stand"].update({"git_ssh": value, **forge} if value is not None else forge)
    ee_creds.save_roles(doc)
    d = tmp / "sshbin"
    if not d.exists():
        d.mkdir()
        (d / "ssh").write_text(STUB.replace("__GIT__", GIT))
        os.chmod(d / "ssh", 0o755)
        if GIT:
            bare, seed = d / "root" / "ee-probe" / "calc.git", tmp / "seed"
            for argv in (["init", "-q", "--bare", "-b", "main", str(bare)], ["init", "-q", "-b", "main", str(seed)],
                         ["-C", str(seed), "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q",
                          "--allow-empty", "-m", "one"], ["-C", str(seed), "push", "-q", str(bare), "main"]):
                subprocess.run([GIT, *argv], check=True, env={"PATH": "/usr/bin:/bin", "HOME": str(tmp),
                                                              "GIT_CONFIG_GLOBAL": os.devnull})
    return d


def _log(d: Path) -> list[str]:
    return (d / "log").read_text().splitlines() if (d / "log").exists() else []


def _calls(d: Path) -> list[str]:
    """What each call of the stand-in asked the code host for; every call had BatchMode and went to the SSH address."""
    assert all(line.startswith("-o BatchMode=yes ") and "ConnectTimeout=" in line for line in _log(d)), _log(d)
    return [line.split(f" {SSH} ", 1)[1] for line in _log(d) if f" {SSH} git-" in line]


def _path(d: Path) -> dict:
    return {"PATH": f"{d}:/usr/bin:/bin"}


# ---------------------------------------------------------------- the setting


@pytest.mark.parametrize("value, want", [
    ("git@ssh.gitlab.example.com", "git@ssh.gitlab.example.com"), ("git@SSH.Example.com:2222", "git@ssh.example.com:2222"),
    ("gitlab-ssh@host", "gitlab-ssh@host"),
])
def test_a_user_at_a_host_is_accepted(value, want):
    assert ee_git_ssh.check(value) == want and ee_git_ssh.base(want) == f"ssh://{want}"


@pytest.mark.parametrize("value", [
    "ssh.example.com", "git@", "@host", "git@host:0", "git@host:99999", "git@host/path", "ssh://git@host", "git@host:path",
    "git@ho st", "git@-host", "-oProxyCommand=x@host", "git@host;id", " git@host", "git@host\n", "git@a..b", "", None, 22,
])
def test_anything_else_is_refused(value):
    with pytest.raises(ValueError):
        ee_git_ssh.check(value)


def test_the_route_and_the_config_take_it_for_a_gitlab_forge_only_and_the_page_keeps_it(env, monkeypatch):  # noqa: F811
    monkeypatch.setattr(gitlab_client, "allowed_hosts", lambda: frozenset({HOST}))
    forge = setup.forge_from_body("stand", {"kind": "gitlab", "host": HOST, "git_ssh": "git@SSH.stand.example"})
    assert forge["git_ssh"] == SSH and ee_config._norm_forge(forge)["git_ssh"] == SSH
    assert "git_ssh" not in setup.forge_from_body("stand", {"kind": "gitlab", "host": HOST})
    assert "git_ssh" not in ee_config._norm_forge({"kind": "gitlab", "host": HOST})
    for body in ({"kind": "gitlab", "host": HOST, "git_ssh": "ssh.stand.example"}, {"kind": "github", "git_ssh": SSH}):
        with pytest.raises(setup.SetupError) as err:
            setup.forge_from_body("stand", body)
        assert err.value.code == "config_invalid"
    _with_ssh(env)
    page = {"kind": "gitlab", "host": HOST, "roles": {"automation": "auto"}, "fallback": "none"}
    assert setup.put_forge("stand", page)["git_ssh"] == SSH  # the page has no field for it
    assert "git_ssh" not in setup.put_forge("stand", {**page, "git_ssh": None})


# ---------------------------------------------------------------- the app's own git (steps, the design chat)


def _spy_git(monkeypatch) -> list:
    calls = []

    def run(argv, **kw):
        calls.append((argv, kw["env"]))
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(ee_steps, "_real_git", lambda: "git")
    monkeypatch.setattr(ee_steps.subprocess, "run", run)
    return calls


def test_the_apps_git_goes_over_ssh_and_gets_no_token(env, monkeypatch):  # noqa: F811
    _with_ssh(env)
    monkeypatch.setenv("SSH_AUTH_SOCK", "/tmp/agent.sock")
    calls = _spy_git(monkeypatch)
    ee_steps._git(["fetch", "origin"], cwd=env, token=MERGER_TOKEN, host=HOST)
    argv, genv = calls[0]
    assert f"url.{BASE}/.insteadOf=https://{HOST}/" in argv
    assert not [a for a in argv if a.startswith("credential.") and "helper=!" in a]  # no token helper
    assert MERGER_TOKEN not in json.dumps([argv, genv]) and "IR_EE_FETCH_TOKEN" not in genv
    assert genv["GIT_ALLOW_PROTOCOL"] == "ssh" and genv["GIT_SSH_COMMAND"] == "ssh -o BatchMode=yes -o ConnectTimeout=10"
    assert genv["HOME"] == str(Path.home())  # ssh reads the person's own key files
    assert genv["SSH_AUTH_SOCK"] == "/tmp/agent.sock"
    assert ee_steps.remote_url("gitlab", HOST, "ee-probe/calc") == f"https://{HOST}/ee-probe/calc.git"  # the remote stays


def test_a_failed_git_over_ssh_keeps_the_marker_the_short_message_cuts_off(env, monkeypatch):  # noqa: F811
    """A design push that lost a race says "(stale info)" well before git's last lines. The
    message keeps 160 characters of it, so the full text rides along in ``detail``."""
    _with_ssh(env)
    project = "/".join(["a-long-group-name"] * 6 + ["calc"])  # a deep project: the last lines of git's error are long
    stderr = (f"To {BASE}/{project}.git\n ! [rejected]        abc123 -> feature/x (stale info)\n"
              f"error: failed to push some refs to '{BASE}/{project}.git'\n"
              f"leaked {MERGER_TOKEN}\n")

    def run(argv, **kw):
        return subprocess.CompletedProcess(argv, 1, "", stderr)

    monkeypatch.setattr(ee_steps, "_real_git", lambda: "git")
    monkeypatch.setattr(ee_steps.subprocess, "run", run)
    with pytest.raises(ee_steps.StepError) as err:
        ee_steps._git(["push", "-q", "url", "abc123:refs/heads/feature/x"], cwd=env, token=MERGER_TOKEN, host=HOST)
    assert err.value.code == "git_failed" and "stale info" not in err.value.message  # the cut: this is the bug's input
    assert "stale info" in err.value.detail
    assert MERGER_TOKEN not in err.value.detail and MERGER_TOKEN not in err.value.message
    assert len(err.value.detail) <= ee_steps.DETAIL_CHARS


def test_the_apps_git_without_the_setting_is_as_before(env, monkeypatch):  # noqa: F811
    _store(env)
    monkeypatch.setenv("SSH_AUTH_SOCK", "/tmp/agent.sock")
    calls = _spy_git(monkeypatch)
    ee_steps._git(["fetch", "origin"], cwd=env, token=MERGER_TOKEN, host=HOST)
    argv, genv = calls[0]
    assert not [a for a in argv if "ssh" in a] and [a for a in argv if a.startswith(f"credential.https://{HOST}.helper=!")]
    assert genv["GIT_ALLOW_PROTOCOL"] == ee_steps.GIT_PROTOCOLS != "ssh" and genv["IR_EE_FETCH_TOKEN"] == MERGER_TOKEN
    assert "GIT_SSH_COMMAND" not in genv and "SSH_AUTH_SOCK" not in genv


def test_a_stored_value_that_is_not_one_refuses_and_never_falls_back_to_https(env, monkeypatch):  # noqa: F811
    _with_ssh(env, "-oProxyCommand=x@host")
    with monkeypatch.context() as spied:
        calls = _spy_git(spied)
        with pytest.raises(ee_creds.CredentialError) as err:
            ee_steps._git(["fetch", "origin"], cwd=env, token=MERGER_TOKEN, host=HOST)
        assert err.value.code == "git_ssh_invalid" and calls == []
    got = _run(env, "git-credential-ee", ["get"], CREW, stdin=f"protocol=https\nhost={HOST}\n\n")
    assert got.stdout == ""  # no token for it either way
    if not GIT:
        return
    _use_real_git(env)
    repo, other = env / "home" / CREW, env / "home" / "ee-ws" / "c1" / "hub"
    for argv in (["init", "-q", "-b", "work", str(repo)],
                 ["-C", str(repo), "remote", "add", "origin", f"https://{HOST}/ee-probe/calc.git"],
                 ["init", "-q", "-b", "work", str(other)],
                 ["-C", str(other), "remote", "add", "origin", "https://github.com/o/r.git"]):
        subprocess.run([GIT, *argv], check=True)
    out = _run(env, "git", ["fetch", "origin"], CREW)
    assert out.returncode == 1 and "git_ssh must be like" in out.stderr, out.stderr  # that forge's git is refused
    assert _run(env, "git", ["status", "--short"], CREW).returncode == 0  # a command that asks no remote is not
    out = _run(env, "git", ["ls-remote", "--get-url", "origin"], "ee-ws/c1/hub")
    assert out.returncode == 0 and out.stdout.strip() == "https://github.com/o/r.git"  # nor another forge's git


@needs_git
def test_real_git_fetches_and_pushes_through_ssh_and_a_refused_key_is_said_in_plain_words(env, monkeypatch):  # noqa: F811
    d = _with_ssh(env)
    monkeypatch.setattr(ee_steps, "_real_git", lambda: GIT)
    monkeypatch.setattr(ee_git_ssh, "SSH_COMMAND", f"{d / 'ssh'} -o BatchMode=yes -o ConnectTimeout=10")
    monkeypatch.setattr(ee_git_ssh, "_REFUSED", set())
    work = env / "work"
    work.mkdir()
    url = ee_steps.remote_url("gitlab", HOST, "ee-probe/calc")
    ee_steps._git(["init", "-q", "."], cwd=work, ceiling=env)
    ee_steps._git(["fetch", "-q", url, "+refs/heads/main:refs/ee/main"], cwd=work, token=MERGER_TOKEN, host=HOST)
    sha = ee_steps._git(["rev-parse", "refs/ee/main"], cwd=work)
    ee_steps._git(["push", "-q", url, f"{sha}:refs/heads/design"], cwd=work, token=MERGER_TOKEN, host=HOST)
    assert _calls(d) == ["git-upload-pack '/ee-probe/calc.git'", "git-receive-pack '/ee-probe/calc.git'"]
    assert setup._git_ssh_problems(ee_creds.load_roles()["forges"]["stand"], HOST, "ee-probe/calc") == []
    # A key the code host no longer accepts (an expired certificate is the daily case): the expired
    # sign-in, in the app's sentence, noted for the one needs-you row; never git's own error.
    from .test_ee_via import _stopped_rows

    before = _stopped_rows(HOST)
    assert len(before) == 2 and not ee_git_ssh.sign_in_expired(HOST)
    (d / "deny").write_text("")
    with pytest.raises(ee_steps.StepError) as err:
        ee_steps._git(["fetch", "-q", url, "+refs/heads/main:refs/ee/main"], cwd=work, token=MERGER_TOKEN, host=HOST)
    assert err.value.code == "sign_in_required" and "Sign in again" in err.value.message and HOST in err.value.message
    assert "Permission denied" not in err.value.message and MERGER_TOKEN not in err.value.message
    found = setup._git_ssh_problems(ee_creds.load_roles()["forges"]["stand"], HOST, "ee-probe/calc")
    assert [(p["code"], p["role"]) for p in found] == [("sign_in_required", "operator")]
    with pytest.raises(ee_steps.StepError) as pinned:  # the design chat's calls start with options of git itself
        ee_steps._git(["-c", "http.proxy=", "push", "-q", url, f"{sha}:refs/heads/design"], cwd=work, host=HOST)
    assert pinned.value.code == "sign_in_required"
    rows = _stopped_rows(HOST)
    assert len(rows) == 1 and rows[0]["stopped"]["code"] == "sign_in_required" and rows[0]["title"] == "Your account"
    assert "SSH key is no longer accepted" in rows[0]["reason"] and "sign in again" in rows[0]["stopped"]["consequence"]
    assert len(_stopped_rows("gitlab.other.example")) == 2  # another code host's repository is not touched
    (d / "deny").unlink()  # signed in again: the next git works and the row goes
    ee_steps._git(["fetch", "-q", url, "+refs/heads/main:refs/ee/main"], cwd=work, token=MERGER_TOKEN, host=HOST)
    assert not ee_git_ssh.sign_in_expired(HOST) and _stopped_rows(HOST) == before


@needs_git
def test_another_ssh_failure_is_named_and_is_not_called_an_expired_sign_in(env, monkeypatch):  # noqa: F811
    d = _with_ssh(env)
    monkeypatch.setattr(ee_steps, "_real_git", lambda: GIT)
    monkeypatch.setattr(ee_git_ssh, "_REFUSED", set())
    unknown = d / "unknown"
    unknown.write_text("#!/bin/sh\necho 'Host key verification failed.' >&2\nexit 255\n")
    os.chmod(unknown, 0o755)
    monkeypatch.setattr(ee_git_ssh, "SSH_COMMAND", str(unknown))
    found = setup._git_ssh_problems(ee_creds.load_roles()["forges"]["stand"], HOST, "ee-probe/calc")
    assert [p["code"] for p in found] == ["git_ssh_failed"] and not ee_git_ssh.sign_in_expired(HOST)
    assert "has not accepted the code host's SSH host key" in found[0]["detail"] and f"git ls-remote {BASE}/" in found[0]["detail"]
    # A file of this machine that cannot be read says "Permission denied" too: not a sign-in.
    unknown.write_text("#!/bin/sh\necho \"error: cannot open '.git/FETCH_HEAD': Permission denied\" >&2\nexit 255\n")
    found = setup._git_ssh_problems(ee_creds.load_roles()["forges"]["stand"], HOST, "ee-probe/calc")
    assert [p["code"] for p in found] == ["git_ssh_failed"] and not ee_git_ssh.sign_in_expired(HOST)
    assert ee_git_ssh.refused("git@ssh.stand.example: Permission denied (publickey,keyboard-interactive).")
    from kirocrew_ee.issue_radar.backend import ee_triage

    assert ee_git_ssh.SIGN_IN_CODE in ee_triage.TRANSIENT  # an expired sign-in does not pause a triage crew
    assert not ee_git_ssh.refused("fatal: could not create work tree dir 'x': Permission denied")


def test_the_set_up_check_runs_no_git_for_a_forge_without_the_setting(env, monkeypatch):  # noqa: F811
    _store(env)
    calls = _spy_git(monkeypatch)
    assert setup._git_ssh_problems(ee_creds.load_roles()["forges"]["stand"], HOST, "ee-probe/calc") == [] and calls == []


# ---------------------------------------------------------------- the forge-side rule


def test_with_git_under_the_persons_key_nobody_may_push_to_the_default_branch():
    from .test_ee_forge_gate import GL_PROTECTED, MERGER, PROJECT, gl

    maintainers = {**GL_PROTECTED, "push_access_levels": [{"access_level": 40, "access_level_description": "Maintainers"}]}
    out = ee_forge_gate.gitlab_gate(gl(protected=maintainers), PROJECT, "main", **MERGER, git_as_person=True)
    assert out["state"] == ee_forge_gate.MISSING and "main can be pushed to directly (Maintainers)" in out["reasons"][0]
    assert "No one" in out["reasons"][0]
    named = {**GL_PROTECTED, "push_access_levels": [{"user_id": 1, "access_level": 40}]}
    assert ee_forge_gate.gitlab_gate(gl(protected=named), PROJECT, "main", **MERGER, git_as_person=True)["state"] \
        == ee_forge_gate.MISSING
    no_one = {**GL_PROTECTED, "push_access_levels": [{"access_level": 0, "access_level_description": "No one"}]}
    assert ee_forge_gate.gitlab_gate(gl(protected=no_one), PROJECT, "main", **MERGER, git_as_person=True)["state"] \
        == ee_forge_gate.ENFORCED
    # said also where the approval rules cannot be read (a license without them, a token without the right)
    out = ee_forge_gate.gitlab_gate(gl(rules=403, protected=maintainers), PROJECT, "main", **MERGER, git_as_person=True)
    assert out["state"] == ee_forge_gate.MISSING and "main can be pushed to directly" in out["reasons"][0]
    assert ee_forge_gate.gitlab_gate(gl(rules=403, protected=maintainers), PROJECT, "main", **MERGER)["state"] \
        == ee_forge_gate.UNVERIFIED
    assert ee_forge_gate.gitlab_gate(gl(rules=403, protected=no_one), PROJECT, "main", **MERGER, git_as_person=True)[
        "state"] == ee_forge_gate.UNVERIFIED
    # without the setting a Maintainer may push, as before (the merger is a Developer)
    assert ee_forge_gate.gitlab_gate(gl(protected=maintainers), PROJECT, "main", **MERGER)["state"] == ee_forge_gate.ENFORCED


# ---------------------------------------------------------------- the shim: a crew, a step, an agent


def test_a_crews_git_is_sent_to_ssh_through_the_guard_and_gets_no_token(env):  # noqa: F811
    _with_ssh(env)
    out = _run(env, "git", ["push"], CREW, {"GIT_SSH_COMMAND": "ssh -i /somewhere/else"})
    helper = env / "home" / ".issue-radar-ee" / "bin" / "git-credential-ee"
    for spelling in (f"https://{HOST}/", f"git@{HOST}:", f"ssh://git@{HOST}/"):
        assert f"cfg url.{BASE}/.insteadOf={spelling}" in out.stdout, out.stderr
    assert f"cfg core.sshCommand={helper} ssh-guard" in out.stdout and "cfg protocol.ssh.allow=never" not in out.stdout
    assert f"cfg url.https://{HOST}/.insteadOf=" not in out.stdout  # nothing sends this host's git to HTTPS
    assert "cfg user.name=EE Crew Alpha" in out.stdout  # the commit's author is still the crew
    for request in (f"protocol=https\nhost={HOST}\n\n", "protocol=ssh\nhost=ssh.stand.example\n\n"):
        got = _run(env, "git-credential-ee", ["get"], CREW, stdin=request)
        assert got.stdout == "" and CREW_TOKEN not in got.stderr
    agent = _run(env, "git-credential-ee", ["get"], "elsewhere", AGENT_ENV,
                 stdin=f"protocol=https\nhost={HOST}\npath=ee-probe/calc.git\n\n")
    assert agent.stdout == "" and AUTO_TOKEN not in agent.stderr


def test_a_crews_git_without_the_setting_has_no_ssh_at_all(env):  # noqa: F811
    _store(env)
    out = _run(env, "git", ["push"], CREW)
    assert "cfg protocol.ssh.allow=never" in out.stdout and "sshCommand" not in out.stdout and "ssh://git@ssh" not in out.stdout
    got = _run(env, "git-credential-ee", ["get"], CREW, stdin=f"protocol=https\nhost={HOST}\n\n")
    assert got.stdout == f"username=oauth2\npassword={CREW_TOKEN}\n"


def _guard(env, where: str, command: str, d: Path, extra: dict | None = None, dest: str = SSH):  # noqa: F811
    return _run(env, "git-credential-ee", ["ssh-guard", "-o", "SendEnv=GIT_PROTOCOL", dest, command], where,
                {**_path(d), **(extra or {})})


def test_the_guard_lets_a_crew_and_a_step_reach_their_own_project_and_nothing_else(env):  # noqa: F811
    d = _with_ssh(env)
    step = ".issue-radar-ee/steps/b1/merger/runs/abc"
    for where in (CREW, step):
        for verb in ("git-upload-pack", "git-receive-pack"):
            out = _guard(env, where, f"{verb} '/ee-probe/calc.git'", d)
            assert "refused" not in out.stderr, (where, verb, out.stderr)
    assert _log(d)[0] == (f"-o BatchMode=yes -o ConnectTimeout=10 -o SendEnv=GIT_PROTOCOL {SSH} "
                          "git-upload-pack '/ee-probe/calc.git'")
    seen = len(_log(d))
    assert seen == 4
    for where, dest, command in ((CREW, SSH, "git-upload-pack '/someone/other.git'"),      # not its project
                                 (CREW, SSH, "ls -la"),                                     # no repository at all
                                 (CREW, "git@other.example", "git-upload-pack '/ee-probe/calc.git'"),
                                 (CREW, "git@github.com", "git-upload-pack '/o/r.git'"),  # its GitHub project: HTTPS only
                                 ("ee-ws/c_0000dead/repo", SSH, "git-upload-pack '/ee-probe/calc.git'")):  # a crew of no binding
        out = _guard(env, where, command, d, dest=dest)
        assert out.returncode == 1 and "refused" in out.stderr, (where, dest, command)
    assert len(_log(d)) == seen  # ssh did not run for any of them
    # Another user or port of the same SSH host, and more than one git service in the command:
    # ssh is started for the stored address only, or not at all.
    out = _run(env, "git-credential-ee", ["ssh-guard", "-p", "2222", "-o", "ProxyCommand=id", "other@ssh.stand.example",
                                          "git-upload-pack '/ee-probe/calc.git'"], CREW, _path(d))
    assert "refused" not in out.stderr and _log(d)[-1] == _log(d)[0] and len(_log(d)) == seen + 1
    out = _guard(env, CREW, "git-upload-pack '/ee-probe/calc.git'; id", d)
    assert out.returncode == 1 and "refused" in out.stderr and len(_log(d)) == seen + 1
    seen += 1
    _store(env)  # without the setting a crew has no SSH, the guard included
    assert _guard(env, CREW, "git-upload-pack '/ee-probe/calc.git'", d).returncode == 1 and len(_log(d)) == seen


@needs_git
def test_the_guard_lets_an_agent_read_a_bound_repository_and_never_write_to_it(env):  # noqa: F811
    d = _with_ssh(env)
    _use_real_git(env)  # the guard asks git for the person's own ssh command
    out = _guard(env, "elsewhere", "git-upload-pack '/ee-probe/calc.git'", d, AGENT_ENV)
    assert "refused" not in out.stderr and len(_log(d)) == 1, out.stderr
    out = _guard(env, "elsewhere", "git-receive-pack '/ee-probe/calc.git'", d, AGENT_ENV)
    assert out.returncode == 1 and "refused" in out.stderr and len(_log(d)) == 1
    _store(env)  # without the setting: a bound repository is not reached over SSH at all, as before
    out = _guard(env, "elsewhere", "git-upload-pack 'ee-probe/calc.git'", d, AGENT_ENV, dest=f"git@{HOST}")
    assert out.returncode == 1 and "use its https:// URL" in out.stderr and len(_log(d)) == 1


def test_a_repository_named_by_the_ssh_host_is_the_forges_repository(monkeypatch):
    monkeypatch.setattr(ee_shim, "_SSH_HOSTS", {"ssh.stand.example": HOST})
    for text in ("git@ssh.stand.example:ee-probe/calc.git", "ssh://git@ssh.stand.example/ee-probe/calc",
                 "ssh://git@ssh.stand.example:2222/ee-probe/calc.git", f"https://{HOST}/ee-probe/calc.git"):
        assert ee_shim.parse_repo(text) == (HOST, "ee-probe/calc"), text
    monkeypatch.setattr(ee_shim, "_SSH_HOSTS", {})
    assert ee_shim.parse_repo("git@ssh.stand.example:ee-probe/calc.git") == ("ssh.stand.example", "ee-probe/calc")
    # the guard reads the service from the command, not from a word of the repository's path
    assert ee_shim._SSH_GIT.match("git-upload-pack '/team/receive-pack.git'").groups() == ("upload-pack", "/team/receive-pack.git")
    assert ee_shim._SSH_GIT.match("git-upload-pack '/a/b.git'; id") is None


@needs_git
def test_a_crews_real_git_fetches_and_pushes_its_branch_through_ssh(env):  # noqa: F811
    d = _with_ssh(env)
    _use_real_git(env)
    repo = env / "home" / CREW
    for argv in (["init", "-q", "-b", "work", str(repo)],
                 ["-C", str(repo), "remote", "add", "origin", f"https://{HOST}/ee-probe/calc.git"]):
        subprocess.run([GIT, *argv], check=True)
    out = _run(env, "git", ["fetch", "-q", "origin", "main"], CREW, _path(d))
    assert out.returncode == 0, out.stderr
    out = _run(env, "git", ["push", "-q", "origin", "FETCH_HEAD:refs/heads/crew/c1/work"], CREW, _path(d))
    assert out.returncode == 0, out.stderr
    assert _calls(d) == ["git-upload-pack '/ee-probe/calc.git'", "git-receive-pack '/ee-probe/calc.git'"]
    pushed = subprocess.run([GIT, "-C", str(d / "root" / "ee-probe" / "calc.git"), "rev-parse", "refs/heads/crew/c1/work"],
                            capture_output=True, text=True, check=True)
    assert pushed.stdout.strip()
    stored = _run(env, "git", ["config", "--get", "remote.origin.url"], CREW).stdout.strip()
    assert stored == f"https://{HOST}/ee-probe/calc.git"  # the remote keeps the forge's own address
    # Before each of the two, the shim signed in to the SSH address once: no repository asked, never waiting.
    signs = [line for line in _log(d) if f" {SSH} git-" not in line]
    assert signs == [f"-o BatchMode=yes -o ConnectTimeout=5 -T {SSH}"] * 2
    # An expired key: the app's sentence, and git is not started at all.
    (d / "deny").write_text("")
    seen = len(_log(d))
    out = _run(env, "git", ["fetch", "-q", "origin", "main"], CREW, _path(d))
    assert out.returncode == 1 and "sign_in_required" in out.stderr and "Sign in again" in out.stderr, out.stderr
    assert "Permission denied" not in out.stderr and len(_log(d)) == seen + 1  # the sign-in only
    out = _run(env, "git", ["status", "--short"], CREW, _path(d))  # a command that asks no remote still works
    assert out.returncode == 0 and len(_log(d)) == seen + 1


@needs_git
def test_git_of_a_forge_with_both_settings_goes_over_ssh_and_asks_the_sign_in_proxy_nothing(env, proxy):  # noqa: F811
    d = _with_ssh(env, via=proxy.via)
    proxy.srv.state = "page"  # an expired sign-in would stop a git that goes through the proxy
    _use_real_git(env)
    repo = env / "home" / CREW
    for argv in (["init", "-q", "-b", "work", str(repo)],
                 ["-C", str(repo), "remote", "add", "origin", f"https://{HOST}/ee-probe/calc.git"]):
        subprocess.run([GIT, *argv], check=True)
    out = _run(env, "git", ["fetch", "-q", "origin", "main"], CREW, _path(d))
    assert out.returncode == 0 and "sign_in_required" not in out.stderr, out.stderr
    assert proxy.srv.seen == [] and _calls(d) == ["git-upload-pack '/ee-probe/calc.git'"]


# ---------------------------------------------------------------- through the routes, and an agent's git


def test_the_access_check_of_such_a_forge_reads_over_ssh_and_asks_that_nobody_may_push(gw, monkeypatch):  # noqa: F811
    """`POST /bindings/{id}/verify` and its `forge_gate`, with the setting and without it."""
    real, asked, failure = gitlab_client._glab_api, [], []

    def glab_api(path, *, host, **kw):
        if path.endswith("/protected_branches/main"):  # Maintainers may merge, and may push directly
            level = {"access_level": 40, "access_level_description": "Maintainers", "user_id": None, "group_id": None}
            return {"name": "main", "merge_access_levels": [level], "push_access_levels": [level]}
        return real(path, host=host, **kw)

    def git(args, **kw):
        asked.append((args, kw.get("host")))
        if failure:
            raise ee_steps.StepError(502, *failure)
        return ""

    monkeypatch.setattr(gitlab_client, "_glab_api", glab_api)
    monkeypatch.setattr(ee_steps, "_git", git)

    async def flow(call):
        await rt._setup_stand(call)
        plain = await call("POST", "/bindings/stand-calc/verify")
        seen = len(asked)
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": rt.HOST, "git_ssh": SSH,
                                            "roles": {"operator": "stand-operator", "automation": "stand-automation"}})
        works = await call("POST", "/bindings/stand-calc/verify")
        failure[:] = ["sign_in_required", "The SSH key was not accepted. Sign in again."]
        expired = await call("POST", "/bindings/stand-calc/verify")
        failure.clear()
        # A gateway with no merger: crews still push, so the open push is still named (read as the person).
        await call("PUT", "/bindings/stand-calc", {"forge": "stand", "project": "ee-probe/calc",
                                                   "roles": {"triager": "stand-triager"},
                                                   "crews": {"c_16218cc3": "stand-crew-alpha"}, "humans": ["ee-operator"]})
        no_merger = (await call("POST", "/bindings/stand-calc/verify"))["forge_gate"]
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": rt.HOST, "git_ssh": None,
                                            "roles": {"operator": "stand-operator", "automation": "stand-automation"}})
        return plain, seen, works, expired, no_merger, (await call("POST", "/bindings/stand-calc/verify"))["forge_gate"]

    plain, seen, works, expired, no_merger, no_merger_plain = rt.run(flow)
    assert (no_merger["state"], no_merger["read_as"]) == ("missing", "operator")
    assert "main can be pushed to directly (Maintainers)" in no_merger["reasons"][0]
    assert no_merger_plain["state"] == "unverified" and "no merger" in no_merger_plain["reasons"][0]  # as before
    # without the setting: no git is run, and a Maintainer who may push is not the gate's business
    assert seen == 0 and plain["ok"] is True and plain["forge_gate"]["state"] == "unavailable"
    # with it: one read of the repository over SSH, and the gate names the open push
    assert asked[0] == (["ls-remote", f"https://{rt.HOST}/ee-probe/calc.git", "HEAD"], rt.HOST)
    assert works["ok"] is True and works["forge_gate"]["state"] == "missing"
    assert "main can be pushed to directly (Maintainers)" in works["forge_gate"]["reasons"][0]
    assert "forge_gate_missing" in {w["code"] for w in works["warnings"]}
    # a key that is no longer accepted is a problem of the check, in the app's words
    assert expired["ok"] is False
    assert [(p["code"], p["role"], p["detail"]) for p in expired["problems"]] == [
        ("sign_in_required", "operator", "The SSH key was not accepted. Sign in again.")]


@needs_git
def test_an_agents_real_git_reads_a_connected_repository_over_ssh_and_its_push_is_refused(env):  # noqa: F811
    d = _with_ssh(env)
    where = _agent_clone(env, f"https://{HOST}/ee-probe/calc.git")
    agent = _agent_git_env(env)
    agent["PATH"] = f"{d}:{agent['PATH']}"
    out = _run(env, "git", ["fetch", "-q", "origin", "main"], where, agent)
    assert out.returncode == 0 and AUTO_TOKEN not in out.stdout + out.stderr, out.stderr
    assert _calls(d) == ["git-upload-pack '/ee-probe/calc.git'"]  # over SSH, through the guard, no token asked
    assert [line for line in _log(d) if f" {SSH} git-" not in line] == [f"-o BatchMode=yes -o ConnectTimeout=5 -T {SSH}"]
    seen = len(_log(d))
    # #379: a chat's push is the person's, so the shim does not refuse it as automation; a
    # caller that runs as automation (rule 3) is refused before any ssh.
    out = _run(env, "git", ["push", "origin", "work"], where, agent)
    assert "automation_read_only" not in out.stderr, out.stderr
    seen = len(_log(d))
    out = _run(env, "git", ["push", "origin", "work"], where, {**agent, "IR_EE_ROLE": "automation", "IR_EE_BINDING": "b1"})
    assert _refused_read_only(out) and len(_log(d)) == seen  # refused before any ssh
