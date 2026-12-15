"""EE #6, #40 (T4): the glab / gh / git shims and the git credential helper.

The shims are installed into a temporary home and run as real processes, with
stand-in "real" programs that print what they were given.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from kirocrew_ee.issue_radar.backend import ee_creds, ee_shim

HOST = "gitlab.stand.example"
GIT = shutil.which("git") or ""


def _git_works() -> bool:
    try:
        return bool(GIT) and subprocess.run([GIT, "--version"], capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


needs_git = pytest.mark.skipif(not _git_works(), reason="no working git (macOS without the Command Line Tools)")
CREW_TOKEN = "glpat-crewSECRET0001"
MERGER_TOKEN = "glpat-mergerSECRET0002"
AUTO_TOKEN = "glpat-autoSECRET0003"
GH_TOKEN = "ghp_crewSECRET0004"

FAKE = """#!/bin/sh
echo "tool=$(basename "$0") args=$*"
echo "GITLAB_TOKEN=$GITLAB_TOKEN GITLAB_HOST=$GITLAB_HOST GLAB_CONFIG_DIR=$GLAB_CONFIG_DIR"
echo "GH_TOKEN=$GH_TOKEN GITHUB_TOKEN=$GITHUB_TOKEN GH_HOST=$GH_HOST"
echo "IR_EE_IDENTITIES=$IR_EE_IDENTITIES"
i=0
while [ $i -lt "${GIT_CONFIG_COUNT:-0}" ]; do
  eval "echo cfg \\"\\$GIT_CONFIG_KEY_$i=\\$GIT_CONFIG_VALUE_$i\\""
  i=$((i+1))
done
"""


@pytest.fixture
def env(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    roles_file = tmp_path / "data" / "roles.json"
    monkeypatch.setattr(ee_creds, "roles_path", lambda: roles_file)
    real = tmp_path / "real"
    real.mkdir()
    for name in ("glab", "gh"):
        (real / name).write_text(FAKE)
        os.chmod(real / name, 0o755)
    reals = {"glab": str(real / "glab"), "gh": str(real / "gh"), "git": str(real / "glab")}
    monkeypatch.setattr(ee_shim, "real_program", lambda name, skip: reals[name])
    # #379: the gateway's Kiro Crew home is the test's own, never the running gateway's (whose
    # session map install() would name and the tests below write); _run hands it to the shims.
    monkeypatch.setenv("KIROCREW_HOME", str(tmp_path / "kc-home"))
    ee_shim.install(crew_ws=home / "ee-ws")
    secrets = tmp_path / "s"
    secrets.mkdir()
    for name, value in (("crew", CREW_TOKEN), ("merger", MERGER_TOKEN), ("auto", AUTO_TOKEN), ("ghcrew", GH_TOKEN)):
        (secrets / name).write_text(value + "\n")
        os.chmod(secrets / name, 0o600)
    for d in ("ee-ws/c1/repo", "ee-ws/c9/repo", "ee-ws/c_0000dead/repo", "ee-ws/my-own-project",
              "kirocrew-workspace/dashboard_crew-c1",
              ".issue-radar-ee/steps/b1/merger/runs/abc", "elsewhere"):
        (home / d).mkdir(parents=True)
    ee_shim.write_step_marker("b1", "merger")
    # #379: the core's session map names the tests' chats (AGENT_ENV's and "s1") as a
    # person's; an id it does not name is refused where the person's credential would be used.
    smap = ee_shim.session_map_path()
    smap.parent.mkdir(parents=True, exist_ok=True)
    smap.write_text(json.dumps({"dashboard:chat-1-1": {"sid": "sess_x"}, "dashboard:chat-2-1": {"sid": "s1"}}))
    return tmp_path


def _store(tmp: Path, **over) -> None:
    s = tmp / "s"
    doc = {
        "credentials": {
            "crew": {"kind": "file", "path": str(s / "crew")},
            "merger": {"kind": "file", "path": str(s / "merger")},
            "auto": {"kind": "file", "path": str(s / "auto")},
            "ghcrew": {"kind": "file", "path": str(s / "ghcrew")},
        },
        "forges": {
            "stand": {"kind": "gitlab", "host": HOST, "roles": {"automation": "auto"}, "fallback": "none"},
            "gh": {"kind": "github", "host": "github.com", "roles": {}, "fallback": "none"},
        },
        "bindings": {
            "b1": {"forge": "stand", "project": "ee-probe/calc", "roles": {"merger": "merger"},
                   "crews": {"c1": "crew"},
                   "authors": {"c1": {"name": "EE Crew Alpha", "email": "alpha@example.invalid"}}},
            "g1": {"forge": "gh", "project": "o/r", "roles": {}, "crews": {"c1": "ghcrew"}},
        },
        "secret_dirs": [str(s)],
    }
    doc.update(over)
    ee_creds.save_roles(doc)


def _run(tmp: Path, tool: str, args: list[str], cwd: str, extra: dict | None = None, stdin: str = ""):
    home = tmp / "home"
    e = {"HOME": str(home), "PATH": "/usr/bin:/bin", "GITLAB_HOST": HOST, **(extra or {})}
    if os.environ.get("KIROCREW_HOME"):
        # The gateway's home, which Kiro Crew gives every agent it runs (#379: the shim reads
        # the core's session map there and tells a chat of this gateway by it).
        e.setdefault("KIROCREW_HOME", os.environ["KIROCREW_HOME"])
    return subprocess.run(
        [str(home / ".issue-radar-ee" / "bin" / tool), *args], cwd=home / cwd, env=e,
        capture_output=True, text=True, input=stdin, timeout=60,
    )


def test_install_writes_launcher_links_and_config(env):
    d = env / "home" / ".issue-radar-ee" / "bin"
    launcher = (d / "ee-shim").read_text()
    assert launcher.startswith(f"#!{sys.executable} -I\n")
    assert "SRC = None" not in launcher
    for name in ("glab", "gh", "git", "git-credential-ee", "ee-crew", "ee-tracker"):
        assert os.readlink(d / name) == "ee-shim"
    cfg = json.loads((d / "shims.json").read_text())
    assert cfg["roles_file"] == str(ee_creds.roles_path())
    assert (d / "shims.json").stat().st_mode & 0o777 == 0o600
    assert (env / "home" / ".issue-radar-ee" / "glab" / "config.yml").read_text() == "check_update: false\ngit_protocol: https\n"
    st = ee_shim.install(crew_ws=env / "home" / "ee-ws")  # idempotent
    assert st["installed"] is True


def test_crew_worktree_gets_crew_token(env):
    _store(env)
    out = _run(env, "glab", ["api", "user"], "ee-ws/c1/repo")
    assert out.returncode == 0, out.stderr
    assert f"GITLAB_TOKEN={CREW_TOKEN} GITLAB_HOST={HOST}" in out.stdout
    assert "args=api user" in out.stdout
    assert f"[ee] glab on {HOST} as crew:c1" in out.stderr
    assert CREW_TOKEN not in out.stderr


def test_crew_session_dir_and_env_cannot_override(env):
    _store(env)
    out = _run(env, "glab", ["api", "user"], "kirocrew-workspace/dashboard_crew-c1",
               {"IR_EE_ROLE": "merger", "IR_EE_BINDING": "b1"})
    assert f"GITLAB_TOKEN={CREW_TOKEN}" in out.stdout


def test_step_checkout_gets_merger_token(env):
    _store(env)
    out = _run(env, "glab", ["api", "user"], ".issue-radar-ee/steps/b1/merger/runs/abc")
    assert f"GITLAB_TOKEN={MERGER_TOKEN}" in out.stdout
    assert "as merger" in out.stderr


def test_home_runs_unchanged_under_owner(env):
    _store(env)
    out = _run(env, "glab", ["api", "user"], "elsewhere", {"GLAB_CONFIG_DIR": "/owner/glab", "GITLAB_TOKEN": ""})
    assert out.returncode == 0
    assert "GITLAB_TOKEN= " in out.stdout and "GLAB_CONFIG_DIR=/owner/glab" in out.stdout
    assert out.stderr == ""


def test_crew_without_credential_is_refused_not_owner(env):
    # An unmapped name with the shape of a crew id the app mints: a crew whose
    # mapping is gone is refused. (A name of no crew falls through: next test.)
    _store(env)
    out = _run(env, "glab", ["api", "user"], "ee-ws/c_0000dead/repo")
    assert out.returncode == 1
    assert "tool=" not in out.stdout  # the real program never ran
    assert "credential_not_found" in out.stderr


def test_crew_with_bad_mode_is_refused(env):
    _store(env)
    os.chmod(env / "s" / "crew", 0o644)
    out = _run(env, "glab", ["api", "user"], "ee-ws/c1/repo")
    assert out.returncode == 1 and "credential_mode" in out.stderr and "tool=" not in out.stdout


def test_broken_store_refuses_crew_and_passes_owner(env):
    ee_creds.roles_path().parent.mkdir(parents=True, exist_ok=True)
    ee_creds.roles_path().write_text('{"version": 1, "froges": {}}')
    assert _run(env, "glab", ["api", "user"], "ee-ws/c1/repo").returncode == 1
    assert _run(env, "glab", ["api", "user"], "elsewhere").returncode == 0


def test_no_store_passes_everything(env):
    out = _run(env, "glab", ["api", "user"], "ee-ws/c1/repo")
    assert out.returncode == 0 and "GITLAB_TOKEN= " in out.stdout


def test_identities_override_is_removed(env):
    _store(env)
    out = _run(env, "glab", ["version"], "elsewhere", {"IR_EE_IDENTITIES": "/tmp/x.json"})
    assert "IR_EE_IDENTITIES=\n" in out.stdout


def test_gh_in_crew_gets_github_token_only(env):
    _store(env)
    out = _run(env, "gh", ["api", "user"], "ee-ws/c1/repo", {"GITHUB_TOKEN": "ambient"})
    assert f"GH_TOKEN={GH_TOKEN} GITHUB_TOKEN= GH_HOST=github.com" in out.stdout


@needs_git
def test_glab_host_from_origin(env):
    _store(env)
    repo = env / "home" / "ee-ws" / "c1" / "repo"
    subprocess.run([GIT, "init", "-q", str(repo)], check=True)
    subprocess.run([GIT, "-C", str(repo), "remote", "add", "origin", f"https://{HOST}/ee-probe/calc.git"], check=True)
    cfg_file = env / "home" / ".issue-radar-ee" / "bin" / "shims.json"
    cfg = json.loads(cfg_file.read_text())
    cfg["real"]["git"] = GIT
    cfg_file.write_text(json.dumps(cfg))
    e = {"HOME": str(env / "home"), "PATH": "/usr/bin:/bin"}
    out = subprocess.run([str(env / "home" / ".issue-radar-ee" / "bin" / "glab"), "api", "user"],
                         cwd=repo, env=e, capture_output=True, text=True, timeout=60)
    assert f"GITLAB_HOST={HOST}" in out.stdout and f"GITLAB_TOKEN={CREW_TOKEN}" in out.stdout


def test_git_in_crew_sets_helper_and_author(env):
    _store(env)
    out = _run(env, "git", ["push"], "ee-ws/c1/repo")
    helper = env / "home" / ".issue-radar-ee" / "bin" / "git-credential-ee"
    assert "cfg credential.helper=\n" in out.stdout
    assert f"cfg credential.https://{HOST}.helper=!{helper}" in out.stdout
    assert "cfg credential.https://github.com.helper=" in out.stdout
    assert "cfg user.name=EE Crew Alpha" in out.stdout
    assert CREW_TOKEN not in out.stdout + out.stderr  # git itself never gets the token


def test_git_dash_c_into_crew_worktree(env):
    _store(env)
    out = _run(env, "git", ["-C", str(env / "home" / "ee-ws" / "c1" / "repo"), "push"], "elsewhere")
    assert "cfg credential.helper=" in out.stdout


def test_git_in_home_is_unchanged(env):
    _store(env)
    out = _run(env, "git", ["status"], "elsewhere")
    assert "cfg " not in out.stdout and out.stderr == ""


def test_helper_gives_crew_token(env):
    _store(env)
    out = _run(env, "git-credential-ee", ["get"], "ee-ws/c1/repo", stdin=f"protocol=https\nhost={HOST}\n\n")
    assert out.stdout == f"username=oauth2\npassword={CREW_TOKEN}\n"
    assert CREW_TOKEN not in out.stderr


def test_helper_unknown_host_and_refusal_give_nothing(env):
    _store(env)
    out = _run(env, "git-credential-ee", ["get"], "ee-ws/c1/repo", stdin="protocol=https\nhost=evil.example\n")
    assert out.stdout == ""
    out = _run(env, "git-credential-ee", ["get"], "ee-ws/c_0000dead/repo", stdin=f"protocol=https\nhost={HOST}\n")
    assert out.stdout == "" and out.returncode == 1
    out = _run(env, "git-credential-ee", ["get"], "ee-ws/c1/repo", stdin=f"protocol=http\nhost={HOST}\n")
    assert out.stdout == ""


@pytest.mark.parametrize("stdin", [
    f"protocol=https\nhost=a\rhost={HOST}\n\n",        # #621: git reads one host, splitlines two
    f"protocol=https\nhost={HOST}\npath=a\x00b\n\n",
    f"protocol=https\nhost={HOST}\x85\n\n",
    f"protocol=https\nhost={HOST}\u2028x\n\n",
])
def test_helper_refuses_a_request_with_a_control_character(env, stdin):
    _store(env)
    out = _run(env, "git-credential-ee", ["get"], "ee-ws/c1/repo", stdin=stdin)
    assert out.stdout == "" and out.returncode == 1
    assert "a control character in the credential request" in out.stderr


def test_the_credential_request_is_split_at_newline_only():
    from kirocrew_ee.issue_radar.backend import ee_shim

    assert ee_shim.credential_request(f"protocol=https\nhost={HOST}\n\n") == {"protocol": "https", "host": HOST}
    with pytest.raises(ee_shim.Refused):
        ee_shim.credential_request("host=a\rhost=b\n")


def test_forge_fallback_reference(env):
    _store(env)
    doc = json.loads(ee_creds.roles_path().read_text())
    doc["forges"]["stand"]["fallback"] = "auto"
    ee_creds.save_roles(doc)
    out = _run(env, "glab", ["api", "user"], "elsewhere")
    assert f"GITLAB_TOKEN={AUTO_TOKEN}" in out.stdout and "as fallback auto" in out.stderr


def test_unknown_step_is_refused(env):
    _store(env)
    (env / "home" / ".issue-radar-ee" / "steps" / "b1" / "deploy").mkdir(parents=True)
    out = _run(env, "glab", ["api", "user"], ".issue-radar-ee/steps/b1/deploy")
    assert out.returncode == 1 and "tool=" not in out.stdout


def test_real_program_skips_shim_dir(tmp_path, monkeypatch):
    from kiro_crew import github_runner

    shim = tmp_path / "shim"
    brew = tmp_path / "opt" / "homebrew" / "bin"
    for d in (shim, brew):
        d.mkdir(parents=True)
        (d / "glab").write_text("#!/bin/sh\n")
        os.chmod(d / "glab", 0o755)
    monkeypatch.setitem(github_runner.PROVIDER_EXECUTABLE_CANDIDATES, "glab", (str(shim / "glab"), str(brew / "glab")))
    monkeypatch.setenv("PATH", f"{shim}:/usr/bin:/bin")
    assert os.path.realpath(ee_shim.real_program("glab", shim)) == os.path.realpath(brew / "glab")


def test_put_first_on_path_once(env, monkeypatch):
    d = str(ee_shim.shim_dir())
    monkeypatch.setenv("PATH", f"/usr/bin:{d}:/bin")
    ee_shim.put_first_on_path()
    ee_shim.put_first_on_path()
    parts = os.environ["PATH"].split(os.pathsep)
    assert parts[0] == d and parts.count(d) == 1
    assert ee_shim.status()["first_on_path"] is True
    # The core's kiro-cli launch augments PATH; the shim must stay first after it.
    from kiro_crew.env import augmented_path

    assert augmented_path(os.environ["PATH"]).split(os.pathsep)[0] == d


def test_startup_pins_app_cli_to_real_programs(env, monkeypatch):
    import logging

    monkeypatch.setenv("KIROCREW_ISSUE_RADAR_GLAB", "x")  # so delenv records an undo
    monkeypatch.delenv("KIROCREW_ISSUE_RADAR_GLAB")
    monkeypatch.setenv("KIROCREW_ISSUE_RADAR_GH", "/operator/gh")
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    ee_shim.startup(None, logging.getLogger("t"))
    # glab by the path it was found by (#25), not the resolved one: see startup().
    assert os.environ["KIROCREW_ISSUE_RADAR_GLAB"] == ee_shim.status()["real"]["glab"]
    assert os.path.realpath(os.environ["KIROCREW_ISSUE_RADAR_GLAB"]) == os.path.realpath(env / "real" / "glab")
    assert os.environ["KIROCREW_ISSUE_RADAR_GH"] == "/operator/gh"  # the operator's pin wins
    assert os.environ["PATH"].split(os.pathsep)[0] == str(ee_shim.shim_dir())


def test_render_launcher_requires_markers():
    with pytest.raises(ValueError):
        ee_shim.render_launcher("print(1)\n", python="/p", src="/s")
    text = ee_shim.render_launcher("#!/usr/bin/env python3\nSRC = None  # x\n", python="/p", src="/s")
    assert text == "#!/p -I\nSRC = '/s'\n"


# ---------------------------------------------------- review fixes (MR !T4)


def _use_real_git(tmp: Path) -> None:
    cfg_file = tmp / "home" / ".issue-radar-ee" / "bin" / "shims.json"
    cfg = json.loads(cfg_file.read_text())
    cfg["real"]["git"] = GIT
    cfg_file.write_text(json.dumps(cfg))


@pytest.mark.parametrize("role", ["operator", "merger", "triager", "crew:c1"])
def test_env_cannot_pick_person_merger_or_crew(env, role):
    _store(env)
    out = _run(env, "glab", ["api", "user"], "elsewhere", {"IR_EE_ROLE": role, "IR_EE_BINDING": "b1"})
    assert MERGER_TOKEN not in out.stdout and CREW_TOKEN not in out.stdout
    assert "GITLAB_TOKEN= " in out.stdout  # the owner's own login, as without a role


def test_env_automation_is_accepted(env):
    _store(env)
    out = _run(env, "glab", ["api", "user"], "elsewhere", {"IR_EE_ROLE": "automation", "IR_EE_BINDING": "b1"})
    assert f"GITLAB_TOKEN={AUTO_TOKEN}" in out.stdout


def test_session_dir_name_outside_kirocrew_workspace_is_not_a_crew(env):
    _store(env)
    (env / "home" / "elsewhere" / "dashboard_crew-c1").mkdir()
    out = _run(env, "glab", ["api", "user"], "elsewhere/dashboard_crew-c1")
    assert CREW_TOKEN not in out.stdout


def test_git_crew_rewrites_ssh_and_refuses_other_ssh(env):
    _store(env)
    out = _run(env, "git", ["push"], "ee-ws/c1/repo")
    assert f"cfg url.https://{HOST}/.insteadOf=git@{HOST}:" in out.stdout
    assert f"cfg url.https://{HOST}/.insteadOf=ssh://git@{HOST}/" in out.stdout
    assert "cfg protocol.ssh.allow=never" in out.stdout


@needs_git
def test_real_git_ssh_remote_becomes_https(env):
    _store(env)
    _use_real_git(env)
    repo = env / "home" / "ee-ws" / "c1" / "repo"
    subprocess.run([GIT, "init", "-q", str(repo)], check=True)
    subprocess.run([GIT, "-C", str(repo), "remote", "add", "origin", f"git@{HOST}:ee-probe/calc.git"], check=True)
    out = _run(env, "git", ["ls-remote", "--get-url", "origin"], "ee-ws/c1/repo")
    assert out.stdout.strip() == f"https://{HOST}/ee-probe/calc.git"


@needs_git
def test_real_git_owner_helpers_are_cleared_for_crew(env):
    """git's own credential machinery: the owner's global and URL-scoped helpers
    (from GIT_CONFIG_GLOBAL) never answer for a crew; the shim helper does."""
    _store(env)
    _use_real_git(env)
    gc = env / "owner.gitconfig"
    gc.write_text(
        "[credential]\n\thelper = \"!f() { echo username=owner; echo password=OWNER-SECRET; }; f\"\n"
        f"[credential \"https://{HOST}\"]\n\thelper = \"!f() {{ echo username=owner; echo password=OWNER-SECRET; }}; f\"\n"
    )
    e = {"GIT_CONFIG_GLOBAL": str(gc), "PATH": f"{env / 'home' / '.issue-radar-ee' / 'bin'}:/usr/bin:/bin"}
    stdin = f"protocol=https\nhost={HOST}\n\n"
    out = _run(env, "git", ["credential", "fill"], "ee-ws/c1/repo", e, stdin=stdin)
    assert f"password={CREW_TOKEN}" in out.stdout and "OWNER-SECRET" not in out.stdout
    out = _run(env, "git", ["credential", "fill"], "ee-ws/c1/repo", e, stdin="protocol=https\nhost=other.example\n\n")
    assert "OWNER-SECRET" not in out.stdout and out.returncode != 0
    out = _run(env, "git", ["credential", "fill"], "elsewhere", e, stdin=stdin)
    assert "password=OWNER-SECRET" in out.stdout  # outside a crew: the owner's login


def test_glab_call_aimed_at_other_host_is_refused(env):
    _store(env)
    for args in (["mr", "list", "-R", "gitlab.com/foo/bar"], ["api", "user", "--hostname", "gitlab.com"],
                 ["mr", "list", "--repo=https://gitlab.com/foo/bar"]):
        out = _run(env, "glab", args, "ee-ws/c1/repo")
        assert out.returncode == 1 and "tool=" not in out.stdout, args
    out = _run(env, "glab", ["mr", "list", "-R", "ee-probe/calc"], "ee-ws/c1/repo")
    assert f"GITLAB_TOKEN={CREW_TOKEN}" in out.stdout


def test_tool_without_real_program_gets_a_refusing_link(env, monkeypatch):
    """T19 (T10b security review): no real git found still links git; the link
    refuses, so a crew never reaches an unshimmed git further down PATH. Replaces
    the T4 test that expected no link (that fell through to the owner's login).
    #498: a call looks again, on the well-known folders and the gateway's PATH of the
    start, never on the agent's own PATH, so the decoy there is still never reached."""
    monkeypatch.setattr(ee_shim, "real_program", lambda name, skip: None if name == "git" else "/bin/echo")
    # A first install: the fixture's install recorded a git, which a later start keeps (#383).
    (ee_shim.shim_dir() / "shims.json").unlink()
    path = os.environ.get("PATH", "")
    monkeypatch.setenv("PATH", str(env / "no-such-dir"))   # the gateway's PATH at this start
    st = ee_shim.install(crew_ws=env / "home" / "ee-ws")
    monkeypatch.setenv("PATH", path)
    d = ee_shim.shim_dir()
    assert os.path.islink(d / "git") and os.path.islink(d / "git-credential-ee")
    assert os.path.islink(d / "glab") and st["installed"] is True
    cfg = json.loads((d / "shims.json").read_text())
    assert cfg["real"]["git"] is None and cfg["path"] == str(env / "no-such-dir")
    # A decoy git later on the agent's PATH is never reached.
    decoy = env / "decoy"
    decoy.mkdir()
    (decoy / "git").write_text("#!/bin/sh\necho DECOY-RAN\n")
    os.chmod(decoy / "git", 0o755)
    _store(env)
    agent = {"PATH": f"{d}:{decoy}:/usr/bin:/bin", "KIRO_SESSION_ID": "s1"}
    for cwd in ("ee-ws/c1/repo", "elsewhere"):
        out = _run(env, "git", ["status"], cwd, agent)
        assert "DECOY-RAN" not in out.stdout, (cwd, out.stdout)
    assert json.loads((d / "shims.json").read_text())["real"]["git"] != str(decoy / "git")
    out = _run(env, "git-credential-ee", ["get"], "ee-ws/c1/repo", agent, stdin="protocol=https\nhost=x\n\n")
    assert "Traceback" not in out.stderr


# ------------------------------------------- #498: a tool installed after the start

def _none_recorded(env, monkeypatch, tool: str, known: list[Path], start_path: str = "") -> Path:
    """A gateway that started with no *tool*: shims.json records none, the gateway's PATH
    of that start is *start_path*, and the well-known folders of *tool* are *known*."""
    from kiro_crew import github_runner

    names = [str(k / tool) for k in known]
    if tool == "git":
        monkeypatch.setattr(ee_shim, "GIT_KNOWN", tuple(names))
    else:
        monkeypatch.setitem(github_runner.PROVIDER_EXECUTABLE_CANDIDATES, tool, tuple(names))
    monkeypatch.setattr(ee_shim, "real_program", lambda name, skip: None if name == tool else "/bin/echo")
    (ee_shim.shim_dir() / "shims.json").unlink()
    monkeypatch.setenv("PATH", start_path)
    ee_shim.install(crew_ws=env / "home" / "ee-ws")
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    assert json.loads((ee_shim.shim_dir() / "shims.json").read_text())["real"][tool] is None
    return ee_shim.shim_dir() / "shims.json"


def _prog(folder: Path, name: str, mode: int = 0o755) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text("#!/bin/sh\necho RAN\n")
    os.chmod(folder / name, mode)
    return folder / name


def _exec_seen(monkeypatch) -> list:
    seen: list = []
    monkeypatch.setattr(ee_shim.os, "execve", lambda prog, argv, env: seen.append((prog, argv)))
    return seen


LATE_AGENT = {"PATH": "/usr/bin:/bin", "KIRO_SESSION_ID": "s1"}


def _root_owned(monkeypatch, *folders: Path) -> None:
    """The core's strict check (``require_protected``) as it answers for a file root owns: a
    test cannot make one, so files in *folders* pass it; every other file gets the real check."""
    from kiro_crew import github_runner

    real = github_runner.validate_provider_executable
    roots = [os.path.realpath(f) for f in folders]

    def check(candidate, *, require_protected=False):
        if require_protected and os.path.dirname(os.path.realpath(candidate)) in roots:
            return os.path.realpath(candidate)
        return real(candidate, require_protected=require_protected)

    monkeypatch.setattr(github_runner, "validate_provider_executable", check)


def test_a_tool_installed_after_the_start_is_found_by_the_next_agent_call(env, monkeypatch):
    """#498: the gateway started with no gh; gh then appears in a well-known folder; the next
    agent call through the shim runs it, and shims.json records its path."""
    known = env / "known"
    cfg = _none_recorded(env, monkeypatch, "gh", [known])
    _root_owned(monkeypatch, known)
    seen = _exec_seen(monkeypatch)
    with pytest.raises(ee_shim.Refused) as no:
        ee_shim._exec(None, "gh", ["api", "user"], dict(LATE_AGENT))
    assert str(no.value) == f"gh is not installed in {known} or on the gateway's PATH; install it there and ask again"
    assert "restart" not in str(no.value)
    gh = _prog(known, "gh")
    ee_shim._exec(None, "gh", ["api", "user"], dict(LATE_AGENT))
    assert seen == [(os.path.realpath(gh), [str(gh), "api", "user"])]
    assert json.loads(cfg.read_text())["real"]["gh"] == str(gh)


def test_the_second_look_is_on_the_gateways_path_never_the_callers(env, monkeypatch):
    """#498: the start's PATH, recorded in shims.json; a program on the agent's own PATH only
    (T19) is never found, for a person's terminal it still is (as before)."""
    on_start, on_caller = env / "start-bin", env / "caller-bin"
    cfg = _none_recorded(env, monkeypatch, "glab", [], start_path=str(on_start))
    _root_owned(monkeypatch, on_start, on_caller)
    theirs = _prog(on_caller, "glab")
    seen = _exec_seen(monkeypatch)
    with pytest.raises(ee_shim.Refused):
        ee_shim._exec(None, "glab", ["api", "user"], {**LATE_AGENT, "PATH": str(on_caller)})
    assert seen == [] and json.loads(cfg.read_text())["real"]["glab"] is None
    # ...but not one that fails install's provenance check (a folder others can change).
    loose = env / "loose-caller"
    loose.mkdir()
    shutil.copy(theirs, loose / "glab")
    os.chmod(loose, 0o777)
    with pytest.raises(ee_shim.Refused):
        ee_shim._exec(None, "glab", ["api", "user"], {"PATH": str(loose)})   # a person's terminal
    assert seen == []
    ee_shim._exec(None, "glab", ["api", "user"], {"PATH": str(on_caller)})   # a person's terminal
    assert seen == [(os.path.realpath(theirs), [str(theirs), "api", "user"])]
    assert json.loads(cfg.read_text())["real"]["glab"] is None               # not recorded for crews
    ours = _prog(on_start, "glab")
    ee_shim._exec(None, "glab", ["api", "user"], {**LATE_AGENT, "PATH": str(on_caller)})
    assert seen[-1] == (os.path.realpath(ours), [str(ours), "api", "user"])
    assert json.loads(cfg.read_text())["real"]["glab"] == str(ours)


def test_a_tool_a_crew_can_write_is_never_taken_by_the_second_look(env, monkeypatch):
    """#498 review: the second look runs while crews work, and a crew can write wherever the
    gateway user can. A gh put after the start into such a folder on the gateway's PATH (a
    user-owned one, the core's real strict check) is never run or recorded; the refusal names
    it and says the next start takes it."""
    writable = env / "user-bin"
    cfg = _none_recorded(env, monkeypatch, "gh", [], start_path=str(writable))
    planted = _prog(writable, "gh")
    seen = _exec_seen(monkeypatch)
    for e in (dict(LATE_AGENT), {"PATH": str(env / "empty")}):   # a crew, then a person's terminal
        with pytest.raises(ee_shim.Refused) as no:
            ee_shim._exec(None, "gh", ["api", "user"], e)
        assert f"({planted} did not pass the check: " in str(no.value)
        assert str(no.value).endswith("so one installed elsewhere is taken at the gateway's next start")
    assert seen == [] and json.loads(cfg.read_text())["real"]["gh"] is None


def test_a_call_that_read_none_runs_the_tool_another_call_recorded_meanwhile(env, monkeypatch):
    """#498 review: the call read "none" from shims.json, another call recorded the tool since;
    this one runs the recorded program, it is not refused as not installed."""
    cfg = _none_recorded(env, monkeypatch, "gh", [])
    other = _prog(env / "recorded-by-another-call", "gh")
    doc = json.loads(cfg.read_text())
    doc["real"]["gh"] = str(other)
    cfg.write_text(json.dumps(doc))
    seen = _exec_seen(monkeypatch)
    ee_shim._exec(None, "gh", ["api", "user"], dict(LATE_AGENT))
    assert seen == [(os.path.realpath(other), [str(other), "api", "user"])]


def test_a_recorded_glab_is_never_replaced_by_one_earlier_on_path(env, monkeypatch):
    """#383 stays: with glab recorded, a second glab earlier on any PATH is not picked up by a call."""
    cfg = ee_shim.shim_dir() / "shims.json"
    recorded = json.loads(cfg.read_text())["real"]["glab"]
    other = _prog(env / "earlier", "glab")
    seen = _exec_seen(monkeypatch)
    for e in (dict(LATE_AGENT), {"PATH": str(other.parent)}):
        e["PATH"] = f"{other.parent}:{e['PATH']}"
        ee_shim._exec(recorded, "glab", ["api", "user"], e)
    assert [s[0] for s in seen] == [os.path.realpath(recorded)] * 2
    assert json.loads(cfg.read_text())["real"]["glab"] == recorded


def test_a_program_that_fails_the_check_is_not_picked_and_the_refusal_names_it(env, monkeypatch):
    """#498: the second look runs the start's provenance check; a gh in a folder others can
    change is refused, and the refusal says which file and why."""
    loose = env / "loose"
    loose.mkdir()
    os.chmod(loose, 0o777)
    _none_recorded(env, monkeypatch, "gh", [loose])
    bad = _prog(loose, "gh")
    seen = _exec_seen(monkeypatch)
    with pytest.raises(ee_shim.Refused) as no:
        ee_shim._exec(None, "gh", ["api", "user"], dict(LATE_AGENT))
    assert seen == []
    assert str(no.value).startswith(f"gh is not installed in {loose} or on the gateway's PATH; install it there and ask again")
    assert f"({bad} did not pass the check: " in str(no.value)
    assert json.loads((ee_shim.shim_dir() / "shims.json").read_text())["real"]["gh"] is None


def test_a_recorded_program_that_is_gone_is_named_with_what_is_wrong(env, monkeypatch):
    """#498 item 3: the refusal names the recorded path and what is wrong with it."""
    gone = env / "gone" / "glab"
    _exec_seen(monkeypatch)
    with pytest.raises(ee_shim.Refused) as no:
        ee_shim._exec(str(gone), "glab", ["api", "user"], dict(LATE_AGENT))
    assert str(no.value).startswith(f"the real glab recorded at the gateway's start, {gone}, is gone; ")
    loose = _prog(env / "w", "glab", 0o777)
    with pytest.raises(ee_shim.Refused) as no:
        ee_shim._exec(str(loose), "glab", ["api", "user"], dict(LATE_AGENT))
    assert f"{loose}, can be changed by other users" in str(no.value)


def _gateway(tmp: Path, monkeypatch, name: str, *, home: Path | None = None) -> Path:
    """Point this process at gateway *name*: its own app data (roles.json) and,
    unless *home* is given, its own EE home, as ee_creds.pin_home sets them."""
    data = tmp / f"data-{name}"
    data.mkdir(exist_ok=True)
    monkeypatch.setattr(ee_creds, "roles_path", lambda: data / "roles.json")
    ee_home = home or ee_creds.home_for(data)
    monkeypatch.setenv(ee_creds.HOME_ENV, str(ee_home))
    return ee_home


def test_two_gateways_each_install_into_their_own_ee_home(env, monkeypatch):
    """Gateway B starting after A never rewrites A's launcher (interpreter, SRC),
    links or shims.json (roles_file)."""
    home_a = _gateway(env, monkeypatch, "a")
    ee_shim.install(crew_ws=env / "home" / "ee-ws")
    files = ("ee-shim", "shims.json")
    before = {f: (home_a / "bin" / f).read_bytes() for f in files}
    links = {n: os.readlink(home_a / "bin" / n) for n in ("glab", "gh", "git", "git-credential-ee")}
    home_b = _gateway(env, monkeypatch, "b")
    assert home_b != home_a
    monkeypatch.setattr(ee_shim.sys, "executable", "/opt/gateway-b/python")
    monkeypatch.setattr(ee_shim, "_src_root", lambda: "/opt/gateway-b/src")
    ee_shim.install(crew_ws=env / "home" / "ee-ws")
    assert {f: (home_a / "bin" / f).read_bytes() for f in files} == before
    assert {n: os.readlink(home_a / "bin" / n) for n in links} == links
    cfg_a = json.loads(before["shims.json"])
    cfg_b = json.loads((home_b / "bin" / "shims.json").read_text())
    assert cfg_a["roles_file"] == str(env / "data-a" / "roles.json")
    assert cfg_b["roles_file"] == str(env / "data-b" / "roles.json")
    assert cfg_a["owner"] != cfg_b["owner"]
    launcher_b = (home_b / "bin" / "ee-shim").read_text()
    assert launcher_b.startswith("#!/opt/gateway-b/python -I") and "SRC = '/opt/gateway-b/src'" in launcher_b
    assert "/opt/gateway-b" not in before["ee-shim"].decode()


def test_install_never_overwrites_another_gateways_shims(env, monkeypatch):
    """Two gateways pinned to ONE EE home (an operator's IR_EE_HOME): the second
    refuses before writing anything, and says so in GET /shims and the check."""
    home_a = _gateway(env, monkeypatch, "a")
    ee_shim.install(crew_ws=env / "home" / "ee-ws")
    before = {f.name: f.read_bytes() for f in (home_a / "bin").iterdir() if f.is_file() and not f.is_symlink()}
    _gateway(env, monkeypatch, "b", home=home_a)
    monkeypatch.setattr(ee_shim.sys, "executable", "/opt/gateway-b/python")
    with pytest.raises(ee_shim.OwnedElsewhere) as exc:
        ee_shim.install(crew_ws=env / "home" / "ee-ws")
    assert str(env / "data-a") in str(exc.value)
    after = {f.name: f.read_bytes() for f in (home_a / "bin").iterdir() if f.is_file() and not f.is_symlink()}
    assert after == before
    st = ee_shim.status()
    assert st["installed"] is False and st["other_gateway"] == os.path.realpath(env / "data-a")
    from kirocrew_ee.issue_radar.backend import ee_setup_routes

    with pytest.raises(ee_setup_routes.SetupError) as refused:
        ee_setup_routes.install_shims(env / "home" / "ee-ws")
    assert (refused.value.status, refused.value.code) == (409, "shims_other_gateway")
    # startup logs, leaves PATH alone and works no bound repository until an install succeeds
    from kirocrew_ee.issue_radar.backend import ee_gateway

    path = os.environ.get("PATH", "")
    logs = []
    try:
        ee_shim.startup(None, SimpleNamespace(error=lambda *a: logs.append(a), info=lambda *a: None))
        assert logs and os.environ.get("PATH", "") == path
        assert ee_shim.start_problem() and ee_gateway.step_runs("b1", "merger") is False
    finally:
        monkeypatch.setattr(ee_shim, "_start_problem", None)
    assert ee_gateway._shims_down() is False  # #568: whether b1 merges is its own row's answer
    # POST /shims/install fails closed too, and a later good install opens again
    ee_shim._start_problem = None
    with pytest.raises(ee_setup_routes.SetupError):
        ee_setup_routes.install_shims(env / "home" / "ee-ws")
    assert ee_shim.start_problem() and ee_shim.status()["start_problem"]
    assert ee_gateway.crew_off_reason(None, "ee-probe", "calc", {"id": "c1"}) == ee_gateway.SHIMS_DOWN
    # the other gateway is gone (its data folder removed): its marker is stale
    shutil.rmtree(env / "data-a")
    ee_setup_routes.install_shims(env / "home" / "ee-ws")
    assert ee_shim.start_problem() is None
    assert json.loads((home_a / "bin" / "shims.json").read_text())["owner"] == os.path.realpath(env / "data-b")
    # a shims.json from before T19 (no owner marker) is taken over
    cfg = json.loads((home_a / "bin" / "shims.json").read_text())
    del cfg["owner"]
    (home_a / "bin" / "shims.json").write_text(json.dumps(cfg))
    ee_shim.install(crew_ws=env / "home" / "ee-ws")
    assert json.loads((home_a / "bin" / "shims.json").read_text())["owner"] == os.path.realpath(env / "data-b")


def test_crew_ws_must_not_cover_ee_home(env):
    with pytest.raises(ValueError):
        ee_shim.install(crew_ws=env / "home")


def test_bad_git_config_count_is_refused(env):
    _store(env)
    out = _run(env, "git", ["push"], "ee-ws/c1/repo", {"GIT_CONFIG_COUNT": "x"})
    assert out.returncode == 1 and "Traceback" not in out.stderr


def test_broken_store_git_and_helper_refuse_crew(env):
    ee_creds.roles_path().parent.mkdir(parents=True, exist_ok=True)
    ee_creds.roles_path().write_text('{"version": 1, "froges": {}}')
    out = _run(env, "git", ["push"], "ee-ws/c1/repo")
    assert "cfg credential.helper=\n" in out.stdout and "cfg protocol.ssh.allow=never" in out.stdout
    out = _run(env, "glab", ["api", "user"], "elsewhere")
    assert out.stderr == ""  # the broker's error log does not reach the owner's call


# ------------------------------------------------- conductor review fixes (!9)

#: #435: an agent call from a chat the gateway's session map does not name (a subagent, a chat of
#: another gateway): it never runs under the person's sign-in, and on a managed host never under
#: the owner's login. A chat the map names that is not a crew's is :data:`PERSON_ENV`.
AGENT_ENV = {"KIROCREW_SCRATCH": "/tmp/scratch", "KIRO_SESSION_ID": "sess_unlisted"}
#: #435: a chat the session map names that is not a crew's: the person's own sign-in.
PERSON_ENV = {"KIROCREW_SCRATCH": "/tmp/scratch", "KIRO_SESSION_ID": "sess_x"}
#: #379: an agent call that resolves to ``automation``. A chat that is not a crew's acts as the
#: person, so since #379 an agent reaches automation only by naming it (rule 3); the T21 limits
#: below hold for it as they held for every chat before.
AUTO_AGENT_ENV = {**AGENT_ENV, "IR_EE_ROLE": "automation", "IR_EE_BINDING": "b1"}


def _auto(tool: str) -> dict:
    """:data:`AUTO_AGENT_ENV` for *tool*: gh calls name the GitHub binding ``g1``."""
    return {**AUTO_AGENT_ENV, "IR_EE_BINDING": "g1"} if tool == "gh" else AUTO_AGENT_ENV


OP_TOKEN = "glpat-operSECRET0005"


def _connected(env) -> None:
    """:func:`_store` after "Connect a repository": the person's token is the forge's ``operator``."""
    _store(env)
    (env / "s" / "oper").write_text(OP_TOKEN + "\n")
    os.chmod(env / "s" / "oper", 0o600)
    doc = json.loads(ee_creds.roles_path().read_text())
    doc["credentials"]["oper"] = {"kind": "file", "path": str(env / "s" / "oper")}
    doc["forges"]["stand"]["roles"]["operator"] = "oper"
    ee_creds.save_roles(doc)


def _automation_store(env):
    _store(env)
    doc = json.loads(ee_creds.roles_path().read_text())
    doc["forges"]["stand"]["roles"] = {}  # no automation credential
    ee_creds.save_roles(doc)


BOUND = ["-R", "ee-probe/calc"]
GH_FORGES = {
    "stand": {"kind": "gitlab", "host": HOST, "roles": {"automation": "auto"}, "fallback": "none"},
    "gh": {"kind": "github", "host": "github.com", "roles": {"automation": "auto"}, "fallback": "none"},
}


def _store_both(env):
    """GitLab binding b1 = ee-probe/calc, GitHub binding g1 = o/r, automation on both."""
    _store(env, forges=GH_FORGES)


def _not_owner(out) -> bool:
    """Automation's token reached the program, or the call was refused before it ran."""
    return AUTO_TOKEN in out.stdout or (out.returncode == 1 and "tool=" not in out.stdout)


@pytest.mark.parametrize("marker", ["KIROCREW_SCRATCH", "KIRO_SESSION_ID"])
def test_a_persons_chat_on_a_bound_repo_is_the_persons_sign_in_never_automation(env, marker):
    """#379, #435: a chat that is not a crew's acts as the person, under their own sign-in."""
    _connected(env)
    out = _run(env, "glab", ["api", "user", *BOUND], "elsewhere", {marker: "sess_x" if marker == "KIRO_SESSION_ID" else "x"})
    assert "GITLAB_TOKEN= " in out.stdout and OP_TOKEN not in out.stdout and AUTO_TOKEN not in out.stdout, out.stderr
    assert f"as {ee_shim.PERSON_SIGN_IN}" in out.stderr


# Every spelling the reviews found (re-check 2), plus unparsed and API calls: an
# agent on a managed host is automation or refused, never the owner.
AGENT_CALLS = {
    "gh_pr_url": ("gh", ["pr", "review", "--approve", "https://github.com/o/r/pull/1"], {}),
    "gh_api_repos": ("gh", ["api", "-X", "POST", "repos/o/r/pulls/1/reviews", "-f", "event=APPROVE"], {}),
    "gh_api_graphql": ("gh", ["api", "graphql", "-f", "query=mutation{x}"], {}),
    "gh_no_repo": ("gh", ["pr", "merge", "1"], {}),
    "glab_api_numeric": ("glab", ["api", "-X", "POST", "projects/123/merge_requests/1/approve"], {}),
    "glab_api_encoded": ("glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/merge_requests/1/approve"], {}),
    "glab_api_user_no_repo": ("glab", ["api", "user"], {}),
    "glab_mr_url": ("glab", ["mr", "approve", f"https://{HOST}/ee-probe/calc/-/merge_requests/1"], {}),
    "glab_no_repo": ("glab", ["mr", "approve", "1"], {}),
    "glab_host_port_env": ("glab", ["mr", "approve", "1", *BOUND], {"GITLAB_HOST": f"{HOST}:443"}),
    "glab_host_upper_env": ("glab", ["mr", "approve", "1", *BOUND], {"GITLAB_HOST": HOST.upper()}),
    "glab_R_host_port": ("glab", ["mr", "approve", "1", "-R", f"{HOST}:443/ee-probe/calc"], {}),
    "glab_R_case": ("glab", ["mr", "approve", "1", "-R", "EE-Probe/Calc"], {}),
    "glab_R_url_git_slash": ("glab", ["mr", "approve", "1", "-R", f"https://{HOST.upper()}/ee-probe/calc.git/"], {}),
    "glab_R_double_slash": ("glab", ["mr", "approve", "1", "-R", f"https://{HOST}//ee-probe//calc.git"], {}),
    "glab_R_scp": ("glab", ["mr", "approve", "1", "-R", f"git@{HOST}:ee-probe/calc.git"], {}),
    "glab_repo_eq_url": ("glab", ["mr", "merge", "1", f"--repo=https://{HOST}:443/ee-probe/calc"], {}),
}


@pytest.mark.parametrize("name", list(AGENT_CALLS))
def test_agent_on_a_managed_host_is_never_the_owner(env, name):
    _store_both(env)
    tool, args, extra = AGENT_CALLS[name]
    out = _run(env, tool, args, "elsewhere", {**AGENT_ENV, **extra})
    assert _not_owner(out), (name, out.stdout, out.stderr)


@needs_git
def test_agent_api_call_in_an_unrelated_clone_is_automation(env):
    """An API path can name any project, so the cwd's unrelated origin does not
    make it the owner's."""
    _store_both(env)
    _use_real_git(env)
    repo = env / "home" / "elsewhere" / "other"
    subprocess.run([GIT, "init", "-q", str(repo)], check=True)
    subprocess.run([GIT, "-C", str(repo), "remote", "add", "origin", f"https://{HOST}/someone/other.git"], check=True)
    out = _run(env, "glab", ["api", "-X", "POST", "projects/123/merge_requests/1/approve"], "elsewhere/other", AGENT_ENV)
    assert _not_owner(out)
    out = _run(env, "glab", ["mr", "list"], "elsewhere/other", AGENT_ENV)
    assert "GITLAB_TOKEN= " in out.stdout  # positively an unbound repository: the owner


def test_agent_on_an_unbound_repo_is_the_owner(env):
    """Owner only when the call names a repository that is identified and not bound."""
    _store_both(env)
    for tool, args in (("glab", ["mr", "list", "-R", "someone/other"]),
                       ("glab", ["repo", "view", f"https://{HOST}/someone/other"]),
                       ("glab", ["mr", "list", "-R", "ee-probe/calc-other"]),
                       ("gh", ["pr", "list", "-R", "someone/unrelated"]),
                       ("gh", ["pr", "view", "https://github.com/someone/unrelated/pull/2"])):
        out = _run(env, tool, args, "elsewhere", {**AGENT_ENV, "GH_TOKEN": "owner-gh"})
        assert AUTO_TOKEN not in out.stdout and out.returncode == 0, (tool, args)
        assert out.stderr == "", (tool, args)


def test_agent_on_a_bound_github_repo_without_automation_is_refused(env):
    _store(env)  # binding g1 is o/r on github.com; that forge has no automation
    out = _run(env, "gh", ["pr", "list", "-R", "o/r"], "elsewhere", AGENT_ENV)
    assert out.returncode == 1 and "tool=" not in out.stdout


def test_a_persons_chat_runs_glab_under_the_machines_sign_in_before_and_after_connect(env):
    """#435: a chat the session map names that is not a crew's runs the real program unchanged,
    under the person's own sign-in on this machine; no token from the role store, before and after
    "Connect a repository", with an `operator` of kind `file` and with none."""
    for setup in (_store, _connected):
        setup(env)
        out = _run(env, "glab", ["api", "user", *BOUND], "elsewhere", PERSON_ENV)
        assert "GITLAB_TOKEN= " in out.stdout and OP_TOKEN not in out.stdout and AUTO_TOKEN not in out.stdout, out.stderr
        assert f"as {ee_shim.PERSON_SIGN_IN}" in out.stderr
        assert "connect the repository on the page first" not in out.stderr


def test_a_persons_chat_runs_gh_under_the_machines_sign_in_before_and_after_connect(env):
    """#435, review of !450: the same for `gh` on a bound GitHub repository: no role token is put
    in GH_TOKEN or GITHUB_TOKEN, and the log says the person's own sign-in."""
    for setup in (_store, _connected):
        setup(env)
        out = _run(env, "gh", ["pr", "list", "-R", "o/r"], "elsewhere", PERSON_ENV)
        assert out.returncode == 0, out.stderr
        assert "GH_TOKEN= GITHUB_TOKEN= " in out.stdout and GH_TOKEN not in out.stdout, out.stdout
        assert OP_TOKEN not in out.stdout and AUTO_TOKEN not in out.stdout
        assert f"as {ee_shim.PERSON_SIGN_IN}" in out.stderr, out.stderr


def test_a_persons_chat_never_reads_a_crew_vault_operator(env):
    """#435: "Connect a repository" stores the person's token as `crew-vault`, which only the
    gateway reads; the chat's call never asks for it."""
    _store(env)
    doc = json.loads(ee_creds.roles_path().read_text())
    doc["credentials"]["oper"] = {"kind": "crew-vault", "name": "operator-token"}
    doc["forges"]["stand"]["roles"]["operator"] = "oper"
    ee_creds.save_roles(doc)
    out = _run(env, "glab", ["api", "user", *BOUND], "elsewhere", PERSON_ENV)
    assert "tool=glab" in out.stdout and "GITLAB_TOKEN= " in out.stdout, out.stderr
    assert "credential_unreadable" not in out.stderr


def test_an_unnamed_chat_is_still_refused_where_it_would_act_as_the_person(env):
    """#435, rule 4: a chat id the session map does not name stays refused."""
    _connected(env)
    out = _run(env, "glab", ["api", "user", *BOUND], "elsewhere", AGENT_ENV)
    assert out.returncode == 1 and "tool=" not in out.stdout and OP_TOKEN not in out.stdout
    assert "does not name it" in out.stderr


def test_agent_with_a_broken_store_is_refused(env):
    ee_creds.roles_path().parent.mkdir(parents=True, exist_ok=True)
    ee_creds.roles_path().write_text('{"version": 1, "froges": {}}')
    out = _run(env, "glab", ["api", "user", *BOUND], "elsewhere", AGENT_ENV)
    assert out.returncode == 1 and "tool=" not in out.stdout


def test_a_persons_chat_with_a_broken_store_is_the_persons_terminal(env):
    """#435, the owner's word on !450: a broken store does not refuse a person's own terminal,
    so it does not refuse a person's chat either; a chat id the map does not name stays refused."""
    ee_creds.roles_path().parent.mkdir(parents=True, exist_ok=True)
    ee_creds.roles_path().write_text('{"version": 1, "froges": {}}')
    for who in ({}, PERSON_ENV):
        out = _run(env, "glab", ["api", "user", *BOUND], "elsewhere", who)
        assert out.returncode == 0 and "GITLAB_TOKEN= " in out.stdout, (who, out.stderr)
    out = _run(env, "glab", ["api", "user", *BOUND], "elsewhere", AGENT_ENV)
    assert out.returncode == 1 and "tool=" not in out.stdout


def test_no_markers_is_the_owner(env):
    _store(env)
    out = _run(env, "glab", ["api", "user", *BOUND], "elsewhere")
    assert "GITLAB_TOKEN= " in out.stdout and out.stderr == ""


def test_agent_on_unconfigured_host_and_without_ee_is_the_owner(env):
    out = _run(env, "glab", ["api", "user", *BOUND], "elsewhere", AGENT_ENV)  # no roles.json
    assert "GITLAB_TOKEN= " in out.stdout
    _store(env)
    out = _run(env, "glab", ["api", "user", *BOUND], "elsewhere", {**AGENT_ENV, "GITLAB_HOST": "other.example"})
    assert "GITLAB_TOKEN= " in out.stdout
    out = _run(env, "glab", ["mr", "list", "-R", "gitlab.com/foo/bar"], "elsewhere", AGENT_ENV)
    assert "GITLAB_TOKEN= " in out.stdout  # names its own unmanaged host


def test_agent_git_hands_every_request_to_the_helper(env):
    """N1 / re-check 2: no global SSH refusal and no rewrites for an agent; our
    helper is the only one and decides from the URL git uses; SSH goes through the
    guard."""
    _store(env)
    # fetch, not push: since T21 an agent's push is judged by the shim first
    # (test_agent_push_* below).
    out = _run(env, "git", ["fetch"], "elsewhere", {**AGENT_ENV, "GIT_SSH_COMMAND": "ssh -i k"})
    helper = env / "home" / ".issue-radar-ee" / "bin" / "git-credential-ee"
    assert "cfg credential.helper=\n" in out.stdout and f"cfg credential.helper=!{helper}" in out.stdout
    assert f"cfg credential.https://{HOST}.useHttpPath=true" in out.stdout
    assert "cfg credential.https://github.com.useHttpPath=true" in out.stdout
    assert f"cfg core.sshCommand={helper} ssh-guard" in out.stdout
    assert "protocol.ssh.allow" not in out.stdout and "insteadOf" not in out.stdout
    assert CREW_TOKEN not in out.stdout and AUTO_TOKEN not in out.stdout


def test_a_persons_chat_git_gets_nothing_of_the_shims(env):
    """#435, the owner's word on !450: git in a person's chat takes the path of the person's own
    terminal: no credential helper, rewrite or SSH guard of the shim; the log says so."""
    _connected(env)
    out = _run(env, "git", ["fetch", "origin"], "elsewhere", PERSON_ENV)
    assert out.returncode == 0 and "cfg " not in out.stdout, out.stdout
    assert f"git fetch as {ee_shim.PERSON_SIGN_IN}" in out.stderr, out.stderr


@needs_git
@pytest.mark.parametrize("protocol", ["https", "http"])
def test_a_persons_chat_git_asks_the_persons_own_helpers(env, protocol):
    """#435, the owner's word on !450: the person's own helpers answer, as in their terminal,
    never the role store's `operator`; the shim adds no check of its own (plain HTTP included)."""
    _connected(env)
    _use_real_git(env)
    out = _run(env, "git", ["credential", "fill"], "elsewhere",
               {**PERSON_ENV, "GIT_CONFIG_GLOBAL": str(_owner_gitconfig(env))},
               stdin=f"protocol={protocol}\nhost={HOST}\npath=ee-probe/calc.git\n\n")
    assert "password=OWNER-SECRET" in out.stdout and OP_TOKEN not in out.stdout, out.stderr


def test_agent_helper_refuses_bound_without_automation_and_over_http(env):
    _automation_store(env)
    req = f"host={HOST}\npath=ee-probe/calc\n"
    out = _run(env, "git-credential-ee", ["get"], "elsewhere", AGENT_ENV, stdin="protocol=https\n" + req)
    assert out.stdout == "" and out.returncode == 1
    _store(env)
    out = _run(env, "git-credential-ee", ["get"], "elsewhere", AGENT_ENV, stdin="protocol=http\n" + req)
    assert out.stdout == "" and out.returncode == 1


def _owner_gitconfig(env) -> Path:
    gc = env / "owner.gitconfig"
    gc.write_text("[credential]\n\thelper = \"!f() { echo username=owner; echo password=OWNER-SECRET; }; f\"\n")
    return gc


#: #379: a chat that is not a crew's acts as the person, so T21's push refusals are for a
#: caller that runs as automation (rule 3).
AUTO_ROLE = {"IR_EE_ROLE": "automation", "IR_EE_BINDING": "b1"}


def _agent_git_env(env, **extra) -> dict:
    return {**AGENT_ENV, "GIT_CONFIG_GLOBAL": str(_owner_gitconfig(env)),
            "PATH": f"{env / 'home' / '.issue-radar-ee' / 'bin'}:/usr/bin:/bin", **extra}


@needs_git
@pytest.mark.parametrize("host,path,owner", [
    (HOST, "ee-probe/calc.git", False), (HOST, "ee-probe//calc.git/", False), (HOST, "EE-Probe/Calc.git", False),
    (HOST, "someone/other.git", True), (HOST, "ee-probe/calc-other.git", True),
    ("other.example", "ee-probe/calc.git", True), ("github.com", "someone/x.git", True),
])
def test_real_git_agent_credential_by_url(env, host, path, owner):
    _store(env)
    _use_real_git(env)
    out = _run(env, "git", ["credential", "fill"], "elsewhere", _agent_git_env(env),
               stdin=f"protocol=https\nhost={host}\npath={path}\n\n")
    if owner:
        assert "password=OWNER-SECRET" in out.stdout and AUTO_TOKEN not in out.stdout
    else:
        # #379: a chat on a bound repository is the person; before Connect it gets nothing,
        # never automation's token or the owner's own.
        assert "password=" not in out.stdout, out.stdout


@needs_git
@pytest.mark.parametrize("url", [
    f"git@{HOST}:ee-probe/calc.git", f"{HOST}:ee-probe/calc.git", f"ssh://git@{HOST}:2222/ee-probe/calc.git",
    f"ssh://deploy@{HOST}/ee-probe/calc.git", f"ssh://{HOST}/EE-Probe/Calc", "stand-alias:ee-probe/calc.git",
])
def test_real_git_agent_ssh_to_a_bound_repo_is_refused(env, url):
    _store(env)
    _use_real_git(env)
    ssh_dir = env / "home" / ".ssh"
    ssh_dir.mkdir(exist_ok=True)
    (ssh_dir / "config").write_text(f"Host stand-alias\n  HostName {HOST}\n")
    out = _run(env, "git", ["ls-remote", url], "elsewhere", _agent_git_env(env, GIT_SSH_COMMAND="echo OWNER-SSH-RAN"))
    assert "OWNE" not in out.stderr, url  # the owner's ssh never ran (its echo would be read as protocol)
    assert "refused for an agent" in out.stderr, (url, out.stderr)


@needs_git
@pytest.mark.parametrize("url", [f"git@{HOST}:someone/other.git", "git@other.example:ee-probe/calc.git"])
def test_real_git_agent_ssh_elsewhere_uses_the_owners_ssh(env, url):
    _store(env)
    _use_real_git(env)
    out = _run(env, "git", ["ls-remote", url], "elsewhere", _agent_git_env(env, GIT_SSH_COMMAND="echo OWNER-SSH-RAN"))
    assert "bad line length character: OWNE" in out.stderr, out.stderr  # the owner's ssh ran
    assert "refused for an agent" not in out.stderr


@needs_git
def test_real_git_agent_keeps_owner_helper_on_other_hosts(env):
    _store(env)
    _use_real_git(env)
    out = _run(env, "git", ["credential", "fill"], "elsewhere", _agent_git_env(env),
               stdin="protocol=https\nhost=other.example\n\n")
    assert "password=OWNER-SECRET" in out.stdout


@pytest.mark.parametrize("text,expect", [
    (f"https://{HOST.upper()}:443/ee-probe/calc.git/", (HOST, "ee-probe/calc")),
    (f"ssh://git@{HOST}:22/ee-probe/calc", (HOST, "ee-probe/calc")),
    (f"git@{HOST}:ee-probe/calc.git", (HOST, "ee-probe/calc")),
    (f"{HOST}:ee-probe/calc.git", (HOST, "ee-probe/calc")),
    (f"{HOST}:443/ee-probe/calc", (HOST, "ee-probe/calc")),
    (f"https://{HOST}//ee-probe//calc", (HOST, "ee-probe/calc")),
    ("projects%2F1", None), ("stand-alias:g/p", None), ("", None),
])
def test_parse_repo_one_normalizer(text, expect):
    assert ee_shim.parse_repo(text) == expect


def test_agent_in_crew_dir_is_still_the_crew(env):
    _store(env)
    out = _run(env, "glab", ["api", "user", *BOUND], "ee-ws/c1/repo", AGENT_ENV)
    assert f"GITLAB_TOKEN={CREW_TOKEN}" in out.stdout


@pytest.mark.parametrize("tool,stdin", [("glab", ""), ("gh", ""), ("git-credential-ee", f"protocol=https\nhost={HOST}\n")])
def test_ir_ee_git_cwd_from_the_caller_changes_nothing(env, tool, stdin):
    _store(env)
    step = env / "home" / ".issue-radar-ee" / "steps" / "b1" / "merger"
    args = ["get"] if tool == "git-credential-ee" else ["api", "user"]
    for cwd in ("elsewhere", "ee-ws/c1/repo"):
        out = _run(env, tool, args, cwd, {"IR_EE_GIT_CWD": str(step)}, stdin=stdin)
        assert MERGER_TOKEN not in out.stdout, (tool, cwd)


@needs_git
@pytest.mark.parametrize("target", ["ee-ws/c1/repo", "ee-ws/c1/repo/sub/..", "link-to-repo"])
def test_real_git_dash_c_helper_uses_gits_own_directory(env, target):
    _store(env)
    _use_real_git(env)
    repo = env / "home" / "ee-ws" / "c1" / "repo"
    subprocess.run([GIT, "init", "-q", str(repo)], check=True)
    (repo / "sub").mkdir()
    (env / "home" / "elsewhere" / "link-to-repo").symlink_to(repo)
    path = str(env / "home" / "elsewhere" / target) if target == "link-to-repo" else str(env / "home" / target)
    shim_bin = env / "home" / ".issue-radar-ee" / "bin"
    out = _run(env, "git", ["-C", path, "credential", "fill"], "elsewhere", {"PATH": f"{shim_bin}:/usr/bin:/bin"},
               stdin=f"protocol=https\nhost={HOST}\n\n")
    assert f"password={CREW_TOKEN}" in out.stdout


def test_step_dir_needs_marker_and_no_symlink(env):
    _store(env)
    steps = env / "home" / ".issue-radar-ee" / "steps"
    (steps / "b2" / "merger").mkdir(parents=True)  # made by hand: no marker
    out = _run(env, "glab", ["api", "user"], ".issue-radar-ee/steps/b2/merger")
    assert out.returncode == 1 and MERGER_TOKEN not in out.stdout
    marker = steps / "b1" / "merger" / ".ee-step"
    os.chmod(marker, 0o644)
    out = _run(env, "glab", ["api", "user"], ".issue-radar-ee/steps/b1/merger/runs/abc")
    assert out.returncode == 1 and MERGER_TOKEN not in out.stdout
    os.chmod(marker, 0o600)
    # A step dir that is a link to another directory: the call runs where the
    # link points, which is not a step directory.
    other = env / "home" / "elsewhere" / "fake-step"
    other.mkdir()
    (other / ".ee-step").write_text('{"binding": "b4", "step": "merger"}')
    os.chmod(other / ".ee-step", 0o600)
    (steps / "b4").mkdir()
    (steps / "b4" / "merger").symlink_to(other)
    out = _run(env, "glab", ["api", "user"], ".issue-radar-ee/steps/b4/merger")
    assert MERGER_TOKEN not in out.stdout


EVIL = {"GITLAB_API_HOST": "evil", "GL_HOST": "evil", "GITLAB_URI": "evil"}


def test_glab_host_moving_variables_are_removed(env):
    _store(env)
    out = _run(env, "glab", ["api", "user"], "ee-ws/c1/repo", EVIL)
    assert f"GITLAB_TOKEN={CREW_TOKEN}" in out.stdout
    fake = env / "real" / "env"
    fake.write_text("#!/bin/sh\nenv\n")
    os.chmod(fake, 0o755)
    cfg_file = env / "home" / ".issue-radar-ee" / "bin" / "shims.json"
    cfg = json.loads(cfg_file.read_text())
    cfg["real"]["glab"] = str(fake)
    cfg_file.write_text(json.dumps(cfg))
    out = _run(env, "glab", [], "ee-ws/c1/repo", EVIL)
    assert "evil" not in out.stdout


def test_glab_positional_url_to_other_host_is_refused(env):
    _store(env)
    for url in ("https://gitlab.com/foo/bar", "git@gitlab.com:foo/bar.git"):
        out = _run(env, "glab", ["repo", "view", url], "ee-ws/c1/repo")
        assert out.returncode == 1 and "tool=" not in out.stdout, url
    out = _run(env, "glab", ["repo", "view", f"https://{HOST}/ee-probe/calc"], "ee-ws/c1/repo")
    assert f"GITLAB_TOKEN={CREW_TOKEN}" in out.stdout


def test_stale_real_path_follows_the_link(env):
    """`brew upgrade` replaces the keg a link points to: the stored path is the
    link, resolved at every call."""
    keg1, keg2 = env / "keg1", env / "keg2"
    for k in (keg1, keg2):
        k.mkdir()
        (k / "glab").write_text(f"#!/bin/sh\necho from-{k.name}\n")
        os.chmod(k / "glab", 0o755)
    link = env / "brewbin"
    link.mkdir()
    (link / "glab").symlink_to(keg1 / "glab")
    cfg_file = env / "home" / ".issue-radar-ee" / "bin" / "shims.json"
    cfg = json.loads(cfg_file.read_text())
    cfg["real"]["glab"] = str(link / "glab")
    cfg_file.write_text(json.dumps(cfg))
    assert "from-keg1" in _run(env, "glab", [], "elsewhere").stdout
    (link / "glab").unlink()
    shutil.rmtree(keg1)
    (link / "glab").symlink_to(keg2 / "glab")
    assert "from-keg2" in _run(env, "glab", [], "elsewhere").stdout


def test_real_program_stores_the_path_as_found(tmp_path, monkeypatch):
    from kiro_crew import github_runner

    keg = tmp_path / "Cellar" / "glab"
    keg.parent.mkdir(parents=True)
    keg.write_text("#!/bin/sh\n")
    os.chmod(keg, 0o755)
    brew = tmp_path / "bin"
    brew.mkdir()
    (brew / "glab").symlink_to(keg)
    monkeypatch.setitem(github_runner.PROVIDER_EXECUTABLE_CANDIDATES, "glab", (str(brew / "glab"),))
    assert ee_shim.real_program("glab", tmp_path / "shim") == str(brew / "glab")


def test_world_writable_real_program_is_not_run(env):
    os.chmod(env / "real" / "glab", 0o777)
    out = _run(env, "glab", [], "elsewhere")
    assert out.returncode == 1 and "tool=" not in out.stdout


def test_ee_home_and_shim_dir_are_private(env):
    for d in (ee_creds.ee_home(), ee_shim.shim_dir()):
        os.chmod(d, 0o755)
    ee_shim.install(crew_ws=env / "home" / "ee-ws")
    for d in (ee_creds.ee_home(), ee_shim.shim_dir(), ee_creds.ee_home() / "glab", ee_creds.ee_home() / "gh"):
        assert d.stat().st_mode & 0o777 == 0o700, d


def test_crew_git_with_empty_store_adds_nothing(env):
    out = _run(env, "git", ["push"], "ee-ws/c1/repo", AGENT_ENV)
    assert "cfg " not in out.stdout


def test_on_startup_installs_shims_and_a_failed_install_leaves_path(env, monkeypatch):
    import asyncio
    import importlib.util
    import logging
    import types

    from kirocrew_ee.issue_radar.backend import identity

    hooks_py = Path(ee_shim.__file__).resolve().parents[4] / "app" / "issue-radar-ee" / "backend" / "hooks.py"
    if not hooks_py.exists():
        pytest.skip("app wrapper not next to src/ (installed wheel)")
    called = []
    monkeypatch.setattr(ee_shim, "startup", lambda app_dir, logger: called.append(app_dir))
    monkeypatch.setattr(identity, "migrate_identities", lambda: False)
    pkg = types.ModuleType("ee_app_backend_t")
    pkg.__path__ = [str(hooks_py.parent)]
    routes = types.ModuleType("ee_app_backend_t.routes")
    routes._STARTUP = []
    monkeypatch.setitem(sys.modules, "ee_app_backend_t", pkg)
    monkeypatch.setitem(sys.modules, "ee_app_backend_t.routes", routes)
    spec = importlib.util.spec_from_file_location("ee_app_backend_t.hooks", hooks_py)
    hooks = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hooks)
    from kirocrew_ee.issue_radar.backend import ee_steps

    async def nothing(app):
        return None

    monkeypatch.setattr(ee_steps, "start", nothing)  # T7: the step runner replaced ee_merger.start
    # T19: on_startup pins this gateway's EE home in os.environ; keep it to this test.
    monkeypatch.setenv(ee_creds.HOME_ENV, str(ee_creds.ee_home()))
    ctx = types.SimpleNamespace(http_app=object(), logger=logging.getLogger("t"))
    asyncio.run(hooks.on_startup(ctx))
    assert called == [hooks_py.parents[1]]


def test_a_failed_install_leaves_path_alone(env, monkeypatch):
    import logging

    def boom(*a, **k):
        raise OSError("boom")

    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    monkeypatch.setattr(ee_shim, "install", boom)
    ee_shim.startup(None, logging.getLogger("t"))
    assert os.environ["PATH"] == "/usr/bin:/bin"


# ------------------------------------------- security re-check 3 (A, B)

POSITIONAL_CALLS = {
    "gh_repo_edit": ("gh", ["repo", "edit", "o/r", "--default-branch", "x", "--enable-auto-merge"]),
    "gh_repo_delete": ("gh", ["repo", "delete", "o/r", "--yes"]),
    "gh_repo_view": ("gh", ["repo", "view", "O/R"]),
    "gh_repo_view_host": ("gh", ["repo", "view", "github.com/o/r"]),
    "glab_repo_delete": ("glab", ["repo", "delete", "ee-probe/calc"]),
    "glab_repo_view": ("glab", ["repo", "view", "EE-Probe/Calc.git"]),
    "glab_repo_unread_arg": ("glab", ["repo", "archive", "somename"]),
    "glab_group_short": ("glab", ["label", "create", "-g", "ee-probe", "--name", "x"]),
    "glab_group_long": ("glab", ["mr", "list", "--group=ee-probe"]),
    "glab_group_attached": ("glab", ["mr", "list", "-gee-probe"]),
}


@needs_git
@pytest.mark.parametrize("name", list(POSITIONAL_CALLS))
def test_agent_positional_or_group_from_an_unbound_clone_is_never_the_owner(env, name):
    _store_both(env)
    _use_real_git(env)
    repo = env / "home" / "elsewhere" / "other"
    subprocess.run([GIT, "init", "-q", str(repo)], check=True)
    for remote, url in (("origin", f"https://{HOST}/someone/other.git"), ("gh", "https://github.com/someone/other.git")):
        subprocess.run([GIT, "-C", str(repo), "remote", "add", remote, url], check=True)
    tool, args = POSITIONAL_CALLS[name]
    out = _run(env, tool, args, "elsewhere/other", AGENT_ENV)
    assert _not_owner(out), (name, out.stdout, out.stderr)


@needs_git
def test_agent_unrelated_positional_in_an_unbound_clone_stays_the_owner(env):
    """A positional that is not a binding's project (a branch, a file path, an
    unrelated repo) does not change who an identified unbound repo's call runs as."""
    _store_both(env)
    _use_real_git(env)
    repo = env / "home" / "elsewhere" / "other"
    subprocess.run([GIT, "init", "-q", str(repo)], check=True)
    subprocess.run([GIT, "-C", str(repo), "remote", "add", "origin", f"https://{HOST}/someone/other.git"], check=True)
    for args in (["mr", "checkout", "feature/x"], ["mr", "create", "--source-branch", "feature/x"],
                 ["repo", "view", "someone/other"]):
        out = _run(env, "glab", args, "elsewhere/other", AGENT_ENV)
        assert "GITLAB_TOKEN= " in out.stdout and out.stderr == "", args


# ------------------------------------------- security re-check 4 (C, org level)


def _unbound_clone(env) -> str:
    _use_real_git(env)
    repo = env / "home" / "elsewhere" / "other"
    subprocess.run([GIT, "init", "-q", str(repo)], check=True)
    for remote, url in (("origin", f"https://{HOST}/someone/other.git"), ("gh", "https://github.com/someone/other.git")):
        subprocess.run([GIT, "-C", str(repo), "remote", "add", remote, url], check=True)
    return "elsewhere/other"


@needs_git
@pytest.mark.parametrize("tool,args", [
    ("gh", ["pr", "merge", "1", "--squash"]),
    ("gh", ["pr", "review", "1", "--approve"]),
])
def test_gh_repo_env_cannot_point_an_agent_at_a_bound_repo(env, tool, args):
    _store_both(env)
    cwd = _unbound_clone(env)
    env_dump = env / "real" / "envdump"
    env_dump.write_text("#!/bin/sh\nenv\n")
    os.chmod(env_dump, 0o755)
    cfg_file = env / "home" / ".issue-radar-ee" / "bin" / "shims.json"
    cfg = json.loads(cfg_file.read_text())
    cfg["real"]["gh"] = str(env_dump)
    cfg_file.write_text(json.dumps(cfg))
    out = _run(env, tool, args, cwd, {**AGENT_ENV, "GH_REPO": "o/r"})
    # The repository gh works on is the one the shim judged: GH_REPO is gone.
    assert "GH_REPO=" not in out.stdout


@needs_git
def test_agent_strip_vars_never_reach_glab_or_gh(env):
    _store_both(env)
    cwd = _unbound_clone(env)
    env_dump = env / "real" / "envdump"
    env_dump.write_text("#!/bin/sh\nenv\n")
    os.chmod(env_dump, 0o755)
    cfg_file = env / "home" / ".issue-radar-ee" / "bin" / "shims.json"
    cfg = json.loads(cfg_file.read_text())
    cfg["real"]["glab"] = cfg["real"]["gh"] = str(env_dump)
    cfg_file.write_text(json.dumps(cfg))
    extra = {v: f"{HOST}" if "HOST" in v or "FQDN" in v else "x" for v in ee_shim.AGENT_STRIP_VARS}
    for tool in ("glab", "gh"):
        out = _run(env, tool, ["mr" if tool == "glab" else "pr", "list"], cwd, {**AGENT_ENV, **extra})
        leaked = [v for v in ee_shim.AGENT_STRIP_VARS if f"\n{v}=" in "\n" + out.stdout]
        assert leaked == [], (tool, leaked)
    out = _run(env, "gh", ["pr", "list"], cwd, {"GH_REPO": "o/r"})  # a person's terminal keeps it
    assert "GH_REPO=o/r" in out.stdout


@needs_git
@pytest.mark.parametrize("args", [
    ["secret", "set", "NAME", "--org", "someorg"],
    ["secret", "set", "NAME", "-o", "someorg"],
    ["secret", "set", "NAME", "-osomeorg"],
    ["variable", "set", "NAME", "--org=someorg"],
    ["repo", "list", "someorg"],
    ["repo", "list", "--owner", "someorg"],
])
def test_gh_org_level_calls_are_not_identified(env, args):
    _store_both(env)
    cwd = _unbound_clone(env)
    out = _run(env, "gh", args, cwd, AGENT_ENV)
    assert _not_owner(out), (args, out.stdout, out.stderr)


def test_a_non_crew_directory_in_the_crew_workspace_falls_through(env):
    """T6 security recheck, condition A: a shared workspace_root (~/prj) keeps the
    owner's own glab working; only a crew's directory gets the crew role."""
    _store(env)
    for d in ("ee-ws/my-own-project", "ee-ws/c9/repo"):
        out = _run(env, "glab", ["api", "user"], d, {"GLAB_CONFIG_DIR": "/owner/glab", "GITLAB_TOKEN": ""})
        assert out.returncode == 0, (d, out.stderr)
        assert "GITLAB_TOKEN= " in out.stdout and "GLAB_CONFIG_DIR=/owner/glab" in out.stdout
        assert CREW_TOKEN not in out.stdout and out.stderr == ""
    # An agent there is a chat that is not a crew's (#379: the person), not a crew and not
    # the owner's login: before Connect it is refused.
    out = _run(env, "glab", ["api", "user"], "ee-ws/my-own-project", AGENT_ENV)
    assert out.returncode == 1 and "tool=" not in out.stdout and "crew:" not in out.stderr
    # The mapped crew keeps its own account.
    assert f"GITLAB_TOKEN={CREW_TOKEN}" in _run(env, "glab", ["api", "user"], "ee-ws/c1/repo").stdout


def test_a_broken_store_still_refuses_every_crew_workspace_name(env):
    ee_creds.roles_path().parent.mkdir(parents=True, exist_ok=True)
    ee_creds.roles_path().write_text('{"version": 1, "froges": {}}')
    for d, extra in (("ee-ws/my-own-project", None), ("ee-ws/my-own-project", AGENT_ENV), ("ee-ws/c1/repo", None)):
        out = _run(env, "glab", ["api", "user"], d, extra)
        assert out.returncode == 1 and "tool=" not in out.stdout, (d, extra)


def test_with_no_store_a_non_crew_directory_is_the_owners(env):
    for extra in (None, AGENT_ENV):
        out = _run(env, "glab", ["api", "user"], "ee-ws/my-own-project", extra)
        assert out.returncode == 0 and "GITLAB_TOKEN= " in out.stdout, extra
    out = _run(env, "glab", ["api", "user"], "ee-ws/c_0000dead/repo")
    assert out.returncode == 0 and "GITLAB_TOKEN= " in out.stdout  # EE not set up: as upstream


def test_the_crew_id_shape_is_the_one_the_store_mints():
    from kirocrew_ee.issue_radar.backend import crew_store_records

    assert ee_shim._CREW_ID_SHAPE.pattern == crew_store_records._CREW_ID_RE.pattern


def _proc(tmp_path, uid_map: str) -> Path:
    (tmp_path / "self").mkdir()
    (tmp_path / "sys/kernel").mkdir(parents=True)
    (tmp_path / "self/uid_map").write_text(uid_map)
    (tmp_path / "sys/kernel/overflowuid").write_text("65534\n")
    return tmp_path


def test_unmapped_uids_in_a_sandbox_that_maps_only_the_user(tmp_path):
    # Kiro Crew's Linux agent sandbox: only the gateway user is mapped, so
    # root's /usr/bin/glab reads as owned by the overflow uid.
    assert ee_shim._unmapped_uids(_proc(tmp_path, "      1001       1001          1\n")) == {65534}


def test_unmapped_uids_outside_a_user_namespace(tmp_path):
    assert ee_shim._unmapped_uids(_proc(tmp_path, "         0          0 4294967295\n")) == set()


def test_unmapped_uids_without_proc(tmp_path):
    assert ee_shim._unmapped_uids(tmp_path / "missing") == set()


def test_runnable_accepts_the_overflow_owner_only_when_root_is_unmapped(tmp_path, monkeypatch):
    prog = tmp_path / "glab"
    prog.write_text("#!/bin/sh\n")
    prog.chmod(0o755)
    real_stat = os.stat

    def fake_stat(p, *a, **k):
        st = real_stat(p, *a, **k)
        if str(p) == str(prog):
            return os.stat_result((st.st_mode, st.st_ino, st.st_dev, st.st_nlink, 65534, st.st_gid,
                                   st.st_size, st.st_atime, st.st_mtime, st.st_ctime))
        return st

    monkeypatch.setattr(ee_shim.os, "stat", fake_stat)
    monkeypatch.setattr(ee_shim, "_unmapped_uids", lambda: set())
    assert ee_shim._runnable(str(prog)) is None
    monkeypatch.setattr(ee_shim, "_unmapped_uids", lambda: {65534})
    monkeypatch.setattr(ee_shim, "_dirs_not_writable", lambda d, owners: True)
    assert ee_shim._runnable(str(prog)) == os.path.realpath(prog)
    monkeypatch.setattr(ee_shim, "_dirs_not_writable", lambda d, owners: False)
    assert ee_shim._runnable(str(prog)) is None  # a writable directory above it
    monkeypatch.setattr(ee_shim, "_dirs_not_writable", lambda d, owners: True)
    prog.chmod(0o775)  # group-writable stays refused
    assert ee_shim._runnable(str(prog)) is None


def test_unmapped_uids_when_root_is_mapped_by_offset_only(tmp_path):
    # Outside uid 100000.. mapped: outside root (0) is not mapped.
    assert ee_shim._unmapped_uids(_proc(tmp_path, "0 100000 65536\n")) == {65534}


def test_dirs_not_writable(tmp_path):
    me = {os.getuid(), 0}
    d = tmp_path / "a" / "b"
    d.mkdir(parents=True)
    (tmp_path / "a").chmod(0o777)
    assert ee_shim._dirs_not_writable(str(d), me) is False
    (tmp_path / "a").chmod(0o755)
    assert ee_shim._dirs_not_writable(str(d), set()) is False  # owner not trusted


# ------------------------------- T21: automation only reads for an agent

def _refused_read_only(out) -> bool:
    return (out.returncode == 1 and "tool=" not in out.stdout and "automation_read_only" in out.stderr
            and "run this from your crew worktree" in out.stderr and AUTO_TOKEN not in out.stdout + out.stderr)


# Writes automation must never make for an agent outside a crew worktree.
AGENT_WRITES = {
    "glab_mr_create": ("glab", ["mr", "create", "--fill", *BOUND]),
    "glab_mr_merge": ("glab", ["mr", "merge", "1", *BOUND]),
    "glab_mr_approve": ("glab", ["mr", "approve", "1", *BOUND]),
    "glab_mr_update": ("glab", ["mr", "update", "1", "--ready", *BOUND]),
    "glab_mr_for": ("glab", ["mr", "for", "3", *BOUND]),
    "glab_mr_no_repo": ("glab", ["mr", "create"]),
    "glab_repo_fork": ("glab", ["repo", "fork", "ee-probe/calc"]),
    "glab_stack_sync": ("glab", ["stack", "sync", *BOUND]),
    "glab_release_create": ("glab", ["release", "create", "v1", *BOUND]),
    "glab_alias": ("glab", ["mymr", *BOUND]),
    "glab_api_mr_post": ("glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/merge_requests", "-f", "title=x"]),
    "glab_api_fields_imply_post": ("glab", ["api", "projects/ee-probe%2Fcalc/merge_requests", "-f", "source_branch=x"]),
    "glab_api_approve": ("glab", ["api", "--method=POST", "projects/ee-probe%2Fcalc/merge_requests/1/approve"]),
    "glab_api_merge_put": ("glab", ["api", "-XPUT", "/api/v4/projects/ee-probe%2Fcalc/merge_requests/1/merge"]),
    "glab_api_commit": ("glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/repository/commits", "--input", "c.json"]),
    "glab_api_branch": ("glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/repository/branches", "-f", "branch=x"]),
    "glab_api_file": ("glab", ["api", "-X", "PUT", "projects/ee-probe%2Fcalc/repository/files/a.py", "-f", "content=x"]),
    "glab_api_status": ("glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/statuses/abc", "-f", "state=success"]),
    "glab_api_url": ("glab", ["api", "-X", "POST", f"https://{HOST}/api/v4/projects/ee-probe%2Fcalc/merge_requests"]),
    "glab_api_graphql_mutation": ("glab", ["api", "graphql", "-f", "query=mutation { mergeRequestAccept }"]),
    "glab_api_graphql_file": ("glab", ["api", "graphql", "-F", "query=@q.graphql"]),
    "gh_pr_create": ("gh", ["pr", "create", "--fill", "-R", "o/r"]),
    "gh_pr_merge": ("gh", ["pr", "merge", "1", "-R", "o/r"]),
    "gh_pr_review": ("gh", ["pr", "review", "1", "--approve", "-R", "o/r"]),
    "gh_pr_edit": ("gh", ["pr", "edit", "1", "--title", "x", "-R", "o/r"]),
    "gh_pr_ready": ("gh", ["pr", "ready", "1", "-R", "o/r"]),
    "gh_repo_sync": ("gh", ["repo", "sync", "o/r"]),
    "gh_extension": ("gh", ["my-ext", "-R", "o/r"]),
    "gh_api_pulls": ("gh", ["api", "-X", "POST", "repos/o/r/pulls", "-f", "head=x"]),
    "gh_api_merge": ("gh", ["api", "-X", "PUT", "repos/o/r/pulls/1/merge"]),
    "gh_api_review": ("gh", ["api", "repos/o/r/pulls/1/reviews", "-f", "event=APPROVE"]),
    "gh_api_refs": ("gh", ["api", "-X", "POST", "repos/o/r/git/refs", "-f", "ref=refs/heads/x"]),
    "gh_api_contents": ("gh", ["api", "-X", "PUT", "repos/o/r/contents/a.py", "-f", "message=x"]),
    "gh_api_merges": ("gh", ["api", "-X", "POST", "/repos/o/r/merges", "-f", "base=main"]),
    "gh_api_graphql_mutation": ("gh", ["api", "graphql", "-f", "query=Mutation{mergePullRequest}"]),
    "gh_issue_develop": ("gh", ["issue", "develop", "3", "-R", "o/r"]),
    # Review findings 1-4 and 10: --form, combined short flags, -h as a value,
    # GitLab quick actions, unread bodies, mcp and key writes.
    "glab_api_form_commit": ("glab", ["api", "projects/ee-probe%2Fcalc/repository/commits", "--form", "branch=x"]),
    "glab_api_form_first": ("glab", ["api", "--form", "title=x", "projects/ee-probe%2Fcalc/merge_requests"]),
    "glab_api_unknown_flag": ("glab", ["api", "--new-flag", "projects/ee-probe%2Fcalc/merge_requests/1/merge"]),
    "gh_api_cluster_method": ("gh", ["api", "-iXPUT", "repos/o/r/pulls/1/merge"]),
    "gh_api_cluster_method_sep": ("gh", ["api", "-iX", "PUT", "repos/o/r/pulls/1/merge"]),
    "gh_api_cluster_field": ("gh", ["api", "repos/o/r/pulls", "-if", "head=x"]),
    "glab_help_as_value": ("glab", ["mr", "create", "--title", "--help", "--fill", "--yes", *BOUND]),
    "gh_help_as_value": ("gh", ["pr", "merge", "1", "--subject", "-h", "-R", "o/r"]),
    "gh_api_help_as_value": ("gh", ["api", "-H", "--help", "-X", "PUT", "repos/o/r/pulls/1/merge"]),
    "glab_note_approve": ("glab", ["mr", "note", "1", "-m", "/approve", *BOUND]),
    "glab_note_merge_inline": ("glab", ["mr", "note", "1", "--message=thanks\n /merge", *BOUND]),
    "glab_issue_create_mr": ("glab", ["issue", "note", "3", "-m", "/create_merge_request fix", *BOUND]),
    "glab_issue_desc_cluster": ("glab", ["issue", "create", "-t", "x", "-d/approve", *BOUND]),
    "glab_note_stdin": ("glab", ["mr", "note", "1", "-m", "-", *BOUND]),
    "glab_api_note_merge": ("glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/merge_requests/2/notes", "-f", "body=/merge"]),
    "glab_api_issue_desc": ("glab", ["api", "-X", "PUT", "projects/ee-probe%2Fcalc/issues/3", "-f", "description=/merge"]),
    "glab_api_note_file": ("glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/issues/3/notes", "-F", "body=@n.md"]),
    "glab_api_note_input": ("glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/issues/3/notes", "--input", "n.json"]),
    "glab_mcp": ("glab", ["mcp", "serve"]),
    "glab_ssh_key_add": ("glab", ["ssh-key", "add", "k.pub"]),
    "gh_ssh_key_add": ("gh", ["ssh-key", "add", "k.pub"]),
    "gh_extension_install": ("gh", ["extension", "install", "x/gh-y"]),
    # Re-check: a second graphql query field, printing automation's token.
    "gh_api_graphql_two_queries": ("gh", ["api", "graphql", "-f", "query=query{a}", "-f", "query=mutation{b}"]),
    "gh_auth_token": ("gh", ["auth", "token"]),
    # Second review (MR !37): fail closed on any line starting with / and a letter,
    # whatever the line ending or fence; pflag's -x=value; the query string.
    "quick_plain_path": ("glab", ["issue", "note", "3", "-m", "Logs:\n/var/log/app.log shows it", *BOUND]),
    "quick_crlf": ("glab", ["issue", "note", "3", "-m", "hi\r\n/create_merge_request\r\n", *BOUND]),
    "quick_fence": ("glab", ["issue", "note", "3", "-m", "Try:\n```\n/merge\n```", *BOUND]),
    "quick_fence_indented": ("glab", ["issue", "note", "3", "-m", "    ```\n/merge\n    ```", *BOUND]),
    "quick_fence_backtick_info": ("glab", ["issue", "note", "3", "-m", "```x`\n/merge\n```", *BOUND]),
    "quick_tab_indent": ("glab", ["mr", "note", "1", "-m", "\t/approve", *BOUND]),
    "quick_vertical_tab": ("glab", ["mr", "note", "1", "-m", "ok\x0b/approve", *BOUND]),
    "glab_m_eq": ("glab", ["mr", "note", "1", "-m=/approve", *BOUND]),
    "glab_d_eq": ("glab", ["issue", "create", "-t", "x", "-d=/create_merge_request", *BOUND]),
    "glab_message_eq": ("glab", ["mr", "note", "1", "--message=/merge", *BOUND]),
    "glab_description_eq": ("glab", ["issue", "update", "3", "--description=/merge", *BOUND]),
    "glab_api_f_eq": ("glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/merge_requests/2/notes", "-f=body=/merge"]),
    "glab_api_F_eq": ("glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/merge_requests/2/notes", "-F=body=/merge"]),
    "glab_api_field_eq": ("glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/issues/3/notes", "--field=body=/merge"]),
    "glab_api_raw_field_eq": ("glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/issues/3/notes", "--raw-field=body=/merge"]),
    "glab_api_other_field": ("glab", ["api", "-X", "PUT", "projects/ee-probe%2Fcalc/issues/3", "-f", "title=/merge"]),
    "glab_api_query_body": ("glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/merge_requests/2/notes?body=/merge"]),
    "glab_api_query_encoded": ("glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/issues/3/notes?body=%2Fcreate_merge_request"]),
    "glab_api_query_other": ("glab", ["api", "-X", "PUT", "projects/ee-probe%2Fcalc/issues/3?description=x&notes=%0A%2Fapprove"]),
    "glab_api_query_put_note": ("glab", ["api", "--method", "PUT", "projects/ee-probe%2Fcalc/issues/3/notes/9?body=%20%2Fmerge"]),
    # CI, variables, schedules, workflows, secrets.
    "glab_ci_run": ("glab", ["ci", "run", *BOUND]),
    "glab_ci_retry": ("glab", ["ci", "retry", "12", *BOUND]),
    "glab_variable_set": ("glab", ["variable", "set", "K", "v", *BOUND]),
    "glab_variable_update": ("glab", ["variable", "update", "K", "v", *BOUND]),
    "glab_variable_delete": ("glab", ["variable", "delete", "K", *BOUND]),
    "glab_schedule_create": ("glab", ["schedule", "create", "--cron", "* * * * *", *BOUND]),
    "gh_workflow_run": ("gh", ["workflow", "run", "ci.yml", "-R", "o/r"]),
    "gh_run_rerun": ("gh", ["run", "rerun", "1", "-R", "o/r"]),
    "gh_secret_set": ("gh", ["secret", "set", "K", "-R", "o/r"]),
    "gh_variable_set": ("gh", ["variable", "set", "K", "-R", "o/r"]),
    "glab_auth_status_token": ("glab", ["auth", "status", "-t"]),
    "gh_api_encoded_endpoint": ("gh", ["api", "-X", "PUT", "repos/o/r/%69ssues/../pulls/1/merge"]),
    "gh_api_dot_dot": ("gh", ["api", "-X", "PUT", "repos/o/r/issues/../pulls/1/merge"]),
    "glab_api_encoded_dot_dot": ("glab", ["api", "-X", "PUT", "projects/ee-probe%2Fcalc/issues/%2e%2e/merge_requests/1/merge"]),
}


@pytest.mark.parametrize("name", list(AGENT_WRITES))
def test_agent_write_as_automation_is_refused(env, name):
    _store_both(env)
    tool, args = AGENT_WRITES[name]
    out = _run(env, tool, args, "elsewhere", _auto(tool))
    assert _refused_read_only(out), (name, out.stdout, out.stderr)
    assert str(env / "home" / "ee-ws") in out.stderr  # the actual crew workspace root


# Reads, issues, labels and comments stay automation's.
AGENT_READS = {
    "glab_api_user": ("glab", ["api", "user", *BOUND]),
    "glab_api_get_mrs": ("glab", ["api", "projects/ee-probe%2Fcalc/merge_requests"]),
    "glab_api_explicit_get": ("glab", ["api", "-X", "GET", "projects/ee-probe%2Fcalc/merge_requests", "-f", "state=opened"]),
    "glab_api_issue_note": ("glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/issues/3/notes", "-f", "body=hi"]),
    "glab_api_issue_labels": ("glab", ["api", "-X", "PUT", "projects/ee-probe%2Fcalc/issues/3", "-f", "add_labels=x"]),
    "glab_mr_view": ("glab", ["mr", "view", "1", *BOUND]),
    "glab_mr_list": ("glab", ["mr", "list", *BOUND]),
    "glab_mr_diff": ("glab", ["mr", "diff", "1", *BOUND]),
    "glab_api_note_plain": ("glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/issues/3/notes", "--field", "body=ok"]),
    "glab_note_path_mid_line": ("glab", ["issue", "note", "3", "-m", "Logs in /var/log/app.log", *BOUND]),
    "glab_api_query_read": ("glab", ["api", "projects/ee-probe%2Fcalc/issues?search=/merge"]),  # a GET reads
    "glab_auth_status": ("glab", ["auth", "status"]),
    "gh_api_include_get": ("gh", ["api", "-i", "repos/o/r/pulls"]),
    "glab_issue_update": ("glab", ["issue", "update", "3", "--label", "x", *BOUND]),
    "glab_ci_list": ("glab", ["ci", "list", *BOUND]),
    "glab_variable_list": ("glab", ["variable", "list", *BOUND]),
    "gh_workflow_list": ("gh", ["workflow", "list", "-R", "o/r"]),
    "gh_run_view": ("gh", ["run", "view", "1", "-R", "o/r"]),
    "gh_secret_list": ("gh", ["secret", "list", "-R", "o/r"]),
    "glab_repo_view": ("glab", ["repo", "view", "ee-probe/calc"]),
    "glab_version": ("glab", ["version"]),
    "gh_pr_view": ("gh", ["pr", "view", "1", "-R", "o/r"]),
    "gh_pr_checks": ("gh", ["pr", "checks", "1", "-R", "o/r"]),
    "gh_issue_edit": ("gh", ["issue", "edit", "3", "--add-label", "x", "-R", "o/r"]),
    "gh_api_issue_comment": ("gh", ["api", "-X", "POST", "repos/o/r/issues/3/comments", "-f", "body=hi"]),
    "gh_api_issue_labels": ("gh", ["api", "repos/o/r/issues/3/labels", "-f", "labels[]=x"]),
    "gh_api_get_pulls": ("gh", ["api", "repos/o/r/pulls"]),
}


# T21 third review: the allowlist leaves these out (MR/PR comments, label
# definitions, graphql, issue creation, flags before the subcommand). They ran as
# automation under the earlier denylist and are refused now.
NOW_REFUSED = {
    "glab_ci_view": ("glab", ["ci", "view", *BOUND]),  # T21b: an interactive TUI that can run jobs
    "glab_api_mr_note": ("glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/merge_requests/2/notes", "-f", "body=hi"]),
    "glab_api_label": ("glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/labels", "-f", "name=x"]),
    "glab_api_graphql_query": ("glab", ["api", "graphql", "-f", "query={ currentUser { username } }"]),
    "glab_mr_note": ("glab", ["mr", "note", "1", "-m", "hi", *BOUND]),
    "glab_mr_note_text": ("glab", ["mr", "note", "1", "-m", "Looks good.\nsee a/b path", *BOUND]),
    "glab_issue_create_desc": ("glab", ["issue", "create", "-t", "x", "-d", "Steps: run calc / 0", *BOUND]),
    "gh_pr_view_repo_first": ("gh", ["pr", "-R", "o/r", "view", "1"]),
    "glab_issue_create": ("glab", ["issue", "create", "-t", "x", *BOUND]),
    "glab_label_create": ("glab", ["label", "create", "-n", "x", *BOUND]),
    "gh_pr_comment": ("gh", ["pr", "comment", "1", "-b", "hi", "-R", "o/r"]),
    "gh_api_graphql_query": ("gh", ["api", "graphql", "-f", "query=query { viewer { login } }"]),
}


@pytest.mark.parametrize("name", list(NOW_REFUSED))
def test_allowlist_refuses_what_the_denylist_allowed(env, name):
    _store_both(env)
    tool, args = NOW_REFUSED[name]
    assert _refused_read_only(_run(env, tool, args, "elsewhere", _auto(tool))), name


@pytest.mark.parametrize("name", list(AGENT_READS))
def test_agent_read_or_issue_write_as_automation_runs(env, name):
    _store_both(env)
    tool, args = AGENT_READS[name]
    out = _run(env, tool, args, "elsewhere", _auto(tool))
    assert out.returncode == 0 and AUTO_TOKEN in out.stdout, (name, out.stdout, out.stderr)


@pytest.mark.parametrize("cwd", ["ee-ws/c1/repo", "kirocrew-workspace/dashboard_crew-c1"])
def test_crew_in_its_worktree_still_creates_and_merges(env, cwd):
    _store(env)
    for args in (["mr", "create", "--fill", *BOUND], ["api", "-X", "POST", "projects/ee-probe%2Fcalc/merge_requests"]):
        out = _run(env, "glab", args, cwd, AGENT_ENV)
        assert out.returncode == 0 and f"GITLAB_TOKEN={CREW_TOKEN}" in out.stdout, (cwd, args, out.stderr)


def test_step_and_person_are_not_judged(env):
    _store(env)
    out = _run(env, "glab", ["mr", "merge", "1", *BOUND], ".issue-radar-ee/steps/b1/merger/runs/abc", AGENT_ENV)
    assert f"GITLAB_TOKEN={MERGER_TOKEN}" in out.stdout
    out = _run(env, "glab", ["mr", "create", *BOUND], "elsewhere")  # a person's terminal: the owner
    assert out.returncode == 0 and "GITLAB_TOKEN= " in out.stdout
    # The gateway's own spawn (no agent markers) as automation keeps working.
    out = _run(env, "glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/repository/files/x"], "elsewhere",
               {"IR_EE_ROLE": "automation", "IR_EE_BINDING": "b1"})
    assert out.returncode == 0 and AUTO_TOKEN in out.stdout


def test_agent_cannot_name_automation_by_variable_to_write(env):
    _store(env)
    extra = {**AGENT_ENV, "IR_EE_ROLE": "automation", "IR_EE_BINDING": "b1"}
    assert _refused_read_only(_run(env, "glab", ["mr", "create", *BOUND], "elsewhere", extra))
    assert _refused_read_only(_run(env, "git", ["push", "origin", "x"], "elsewhere", extra))


def test_agent_write_on_an_unbound_repo_stays_the_owners(env):
    _store_both(env)
    out = _run(env, "glab", ["mr", "create", "-R", "someone/other"], "elsewhere", AGENT_ENV)
    assert out.returncode == 0 and "GITLAB_TOKEN= " in out.stdout
    out = _run(env, "gh", ["pr", "create", "-R", "someone/unrelated"], "elsewhere", AGENT_ENV)
    assert out.returncode == 0 and AUTO_TOKEN not in out.stdout


def test_agent_forge_check_unit():
    c = ee_shim.agent_forge_check
    assert c("glab", ["mr", "approve", "1"])[0].startswith("`glab mr approve`")
    assert c("glab", ["mr", "view", "1"]) == (None, [])
    assert c("gh", []) == (None, []) and c("gh", ["help", "pr"]) == (None, [])
    assert c("gh", ["api", "repos/o/r/pulls", "--method", "head"]) == (None, [])
    assert "PATCH repos/o/r/pulls/1" in c("gh", ["api", "-X", "PATCH", "repos/o/r/pulls/1"])[0]
    assert c("glab", ["glpat-x$y"])[0].startswith("`glab (an unreadable word)")
    assert c("glab", ["issue", "update", "3", "--label", "a,b", "--unlabel=c"]) == (None, ["a", "b", "c"])
    assert c("gh", ["api", "-X", "DELETE", "repos/o/r/issues/3/labels/tier%3A%3A1"]) == (None, ["tier::1"])
    # Third review: combined short flags, `;` in a query, array forms, double slashes.
    assert c("glab", ["issue", "update", "3", "-cl", "tier::1"])[0]
    assert c("glab", ["issue", "note", "3", "-cm", "/merge"])[0]
    assert c("glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/issues/3/notes?x=1;body=/merge", "-f", "body=ok"])[0]
    assert c("glab", ["api", "-X", "PUT", "projects/ee-probe%2Fcalc/issues/3", "-f", "add_labels[]=tier::1"])[0]
    assert c("gh", ["api", "-X", "PATCH", "repos/o/r/issues//5", "-f", "state=closed"])[0]
    assert c("gh", ["api", "-X", "POST", "repos/o/r/issues//5/comments", "-f", "body=hi"]) == (None, [])
    assert c("gh", ["label", "clone", "x/y"])[0] and c("glab", ["job", "retry", "1"])[0]


def _agent_clone(env, url: str, where: str = "elsewhere/clone") -> str:
    _use_real_git(env)
    repo = env / "home" / where
    subprocess.run([GIT, "init", "-q", "-b", "work", str(repo)], check=True)
    subprocess.run([GIT, "-C", str(repo), "remote", "add", "origin", url], check=True)
    return where


@needs_git
@pytest.mark.parametrize("args", [
    ["push"], ["push", "origin", "work"], ["push", "-u", "origin", "HEAD"],
    ["push", f"https://{HOST}/ee-probe/calc.git", "work"], ["push", "--repo=origin"],
    ["-c", "alias.p=push", "p", "origin"], ["-c", "alias.s=!git push origin", "s"],
    ["subtree", "push", "--prefix=x", "origin", "work"], ["send-pack", f"https://{HOST}/ee-probe/calc.git"],
    ["submodule", "foreach", "git push"], ["rebase", "-x", "git push origin HEAD", "main"],
    ["rebase", "--exec=git push", "main"], ["bisect", "run", "sh", "-c", "git push"],
    ["-c", "alias.p=-p push", "p", "origin"],  # an alias that starts with a global option
    ["-c", "url.https://gitlab.stand.example/ee-probe/.pushInsteadOf=https://example.org/ee-probe/",
     "push", "https://example.org/ee-probe/calc.git", "work"],
    ["-c", "alias.s=!git push https://example.org/x/y.git", "s"],  # bound origin is reachable too
    # Re-check A: --recurse-submodules takes its value as the next word.
    ["push", "--recurse-submodules", "check", "origin", "work"], ["push", "--recurse-submodules", "on-demand"],
    ["push", "no-such-remote-or-url"],  # a misread target judges every remote
])
def test_agent_push_to_a_bound_repo_is_refused(env, args):
    _store(env)
    where = _agent_clone(env, f"https://{HOST}/ee-probe/calc.git")
    out = _run(env, "git", args, where, _agent_git_env(env, **AUTO_ROLE))
    assert _refused_read_only(out), (args, out.stdout, out.stderr)


@needs_git
def test_agent_push_url_rewrites_are_followed(env):
    """pushurl and insteadOf: the URL git would push to decides, not origin's url."""
    _store(env)
    where = _agent_clone(env, "https://example.org/ee-probe/calc.git")
    repo = str(env / "home" / where)
    subprocess.run([GIT, "-C", repo, "config", "remote.origin.pushurl", f"git@{HOST}:ee-probe/calc.git"], check=True)
    assert _refused_read_only(_run(env, "git", ["push", "origin", "work"], where, _agent_git_env(env, **AUTO_ROLE)))
    subprocess.run([GIT, "-C", repo, "config", "--unset", "remote.origin.pushurl"], check=True)
    subprocess.run([GIT, "-C", repo, "config", f"url.https://{HOST}/.insteadOf", "https://example.org/"], check=True)
    assert _refused_read_only(_run(env, "git", ["push", "origin", "work"], where, _agent_git_env(env, **AUTO_ROLE)))


@needs_git
@pytest.mark.parametrize("url", [f"https://{HOST}/someone/other.git", "https://example.org/x/y.git"])
@pytest.mark.parametrize("args", [
    ["push", "origin", "work"], ["push"], ["subtree", "push", "--prefix=x", "origin", "work"],
    ["push", "--recurse-submodules=on-demand", "origin", "work"], ["-c", "alias.s=!git push origin", "s"],
    ["submodule", "foreach", "git push"], ["rebase", "main", "fix/push-retry"],
])
def test_agent_push_elsewhere_is_not_judged(env, url, args):
    """Unbound or unmanaged repositories keep the owner's own push, also through
    subtree, submodules and shell aliases (review finding 6)."""
    _store(env)
    where = _agent_clone(env, url)
    out = _run(env, "git", args, where, _agent_git_env(env))
    assert "automation_read_only" not in out.stderr, (args, out.stderr)


@needs_git
def test_agent_push_with_a_bound_submodule_is_refused(env):
    _store(env)
    where = _agent_clone(env, "https://example.org/x/y.git")
    repo = env / "home" / where
    (repo / ".gitmodules").write_text(f'[submodule "s"]\n\tpath = s\n\turl = https://{HOST}/ee-probe/calc.git\n')
    # #379: a chat's push is the person's; with a broken roles.json an agent is judged by the
    # push plan, and an automation caller (rule 3) here has every push refused.
    for args, refused in ((["push", "origin", "work"], True),
                          (["push", "--recurse-submodules=on-demand", "origin", "work"], True),
                          (["-c", "submodule.recurse=true", "push", "origin", "work"], True),
                          (["submodule", "foreach", "git push"], True)):
        out = _run(env, "git", args, where, _agent_git_env(env, **AUTO_ROLE))
        assert ("automation_read_only" in out.stderr) is refused, (args, out.stderr)


@needs_git
def test_with_a_broken_store_an_agent_push_is_refused_by_the_push_plan(env):
    """Review of !402: with a broken role store an agent is not the person (``person_chat``),
    so its push goes through the push plan (``_git_push_refusal``). A broken store identifies no
    repository as unbound, so both a plain and a recursive push are refused (fail closed), each
    naming the repository it judged."""
    _store(env)
    doc = json.loads(ee_creds.roles_path().read_text())
    doc["broken"] = True
    ee_creds.roles_path().write_text(json.dumps(doc))
    where = _agent_clone(env, "https://example.org/x/y.git")
    repo = env / "home" / where
    (repo / ".gitmodules").write_text(f'[submodule "s"]\n\turl = https://{HOST}/ee-probe/calc.git\n\tpath = s\n')
    plain = _run(env, "git", ["push", "origin", "work"], where, _agent_git_env(env))
    assert "automation_read_only" in plain.stderr and "example.org/x/y" in plain.stderr, plain.stderr
    deep = _run(env, "git", ["push", "--recurse-submodules=on-demand", "origin", "work"], where, _agent_git_env(env))
    assert "automation_read_only" in deep.stderr, deep.stderr


@needs_git
def test_agent_push_refusal_never_prints_a_url_with_credentials(env):
    _store(env)
    where = _agent_clone(env, f"https://user:glpat-LEAK0001@{HOST}")
    out = _run(env, "git", ["push", "origin", "work"], where, _agent_git_env(env, **AUTO_ROLE))
    assert _refused_read_only(out) and "glpat-LEAK0001" not in out.stderr


@needs_git
def test_crew_push_from_its_worktree_is_not_judged(env):
    _store(env)
    where = _agent_clone(env, f"https://{HOST}/ee-probe/calc.git", "ee-ws/c1/clone")
    out = _run(env, "git", ["push", "origin", "work"], where, _agent_git_env(env))
    assert "automation_read_only" not in out.stderr, out.stderr


@needs_git
def test_agent_fetch_from_a_bound_repo_still_gets_automation(env):
    _store(env)
    where = _agent_clone(env, f"https://{HOST}/ee-probe/calc.git")
    out = _run(env, "git", ["credential", "fill"], where, _agent_git_env(env, **AUTO_ROLE),
               stdin=f"protocol=https\nhost={HOST}\npath=ee-probe/calc.git\n\n")
    assert f"password={AUTO_TOKEN}" in out.stdout


# ------------------- second review of MR !37: helper scope, alias lookup, PR issues

def test_agent_git_gets_the_helper_for_every_command(env):
    """Third review: every git gets the helper again (a blobless clone's lazy fetch
    runs in a child git), so a hook is what has to go (next test)."""
    _store(env)
    helper = env / "home" / ".issue-radar-ee" / "bin" / "git-credential-ee"
    for args in (["fetch"], ["commit", "-m", "x"], ["show", "HEAD"], ["log", "-p"]):
        out = _run(env, "git", args, "elsewhere", AGENT_ENV)
        assert "cfg credential.helper=\n" in out.stdout and f"cfg credential.helper=!{helper}" in out.stdout, args


@needs_git
@pytest.mark.parametrize("url,off", [(f"https://{HOST}/ee-probe/calc.git", True), ("https://example.org/x/y.git", False)])
def test_agent_git_runs_no_hooks_where_automation_answers(env, url, off):
    _store(env)
    where = _agent_clone(env, url)
    repo = env / "home" / where
    hook = repo / ".git" / "hooks" / "post-commit"
    hook.write_text("#!/bin/sh\ntouch \"$(git rev-parse --git-dir)/HOOK-RAN\"\n")
    os.chmod(hook, 0o755)
    out = _run(env, "git", ["commit", "-q", "--allow-empty", "-m", "x"], where,
               _agent_git_env(env, GIT_AUTHOR_NAME="a", GIT_AUTHOR_EMAIL="a@x", GIT_COMMITTER_NAME="a",
                              GIT_COMMITTER_EMAIL="a@x"))
    assert out.returncode == 0, out.stderr
    assert (repo / ".git" / "HOOK-RAN").exists() is not off


@needs_git
def test_agent_blobless_clone_reads_through_lazy_fetch(env):
    """A --filter=blob:none clone fetches blobs on `git show` and `log -p`; the
    shimmed git must keep that working (the helper reaches the child fetch)."""
    _store(env)
    _use_real_git(env)
    src = env / "src"
    subprocess.run([GIT, "init", "-q", "-b", "main", str(src)], check=True)
    (src / "a.txt").write_text("one\n")
    for cmd in (["add", "a.txt"], ["-c", "user.name=a", "-c", "user.email=a@x", "commit", "-q", "-m", "1"]):
        subprocess.run([GIT, "-C", str(src), *cmd], check=True)
    (src / "a.txt").write_text("two\n")
    subprocess.run([GIT, "-C", str(src), "-c", "user.name=a", "-c", "user.email=a@x", "commit", "-qam", "2"], check=True)
    subprocess.run([GIT, "-C", str(src), "config", "uploadpack.allowFilter", "true"], check=True)
    dest = env / "home" / "elsewhere" / "blobless"
    e = _agent_git_env(env)
    out = _run(env, "git", ["clone", "-q", "--no-checkout", "--filter=blob:none", f"file://{src}", str(dest)], "elsewhere", e)
    assert out.returncode == 0, out.stderr
    out = _run(env, "git", ["show", "HEAD~1:a.txt"], "elsewhere/blobless", e)
    assert out.returncode == 0 and out.stdout == "one\n", out.stderr
    out = _run(env, "git", ["log", "-p", "-1"], "elsewhere/blobless", e)
    assert out.returncode == 0 and "+two" in out.stdout, out.stderr


def test_a_failed_alias_lookup_counts_as_a_push(monkeypatch):
    """Security review, Low 2: git config that errors or times out may hide a push."""
    monkeypatch.setattr(ee_shim, "_git_rc", lambda *a, **k: (None, ""))
    assert ee_shim._git_push_plan({}, ["p", "origin"], {}) == ("indirect", [])
    monkeypatch.setattr(ee_shim, "_git_rc", lambda *a, **k: (1, ""))
    assert ee_shim._git_push_plan({}, ["p", "origin"], {}) is None  # no such alias


def test_quick_action_lines():
    q = ee_shim._quick_action
    assert q(["/merge"]) and q(["a\r\n  /approve"]) and q(["```\n/merge\n```"]) and q(["/var/log/x"])
    assert not q(["fix /merge later"]) and not q(["a / b"]) and not q(["//comment"]) and not q(["/1 two"])
    assert not q(["hi\r/merge"])  # GitLab drops CR first: this is the line "hi/merge"


@pytest.mark.parametrize("pull,refused", [(True, True), (False, True)])
def test_gh_api_edit_of_an_issue_number_that_is_a_pull_request(env, pull, refused):
    # Third review: PATCH on issues/<n> is outside the allowlist, PR or not.
    """GitHub pull requests are issues: automation may not close or retitle one
    through `repos/:o/:r/issues/:n` (security review, Info)."""
    _store_both(env)
    gh = env / "real" / "gh"
    gh.write_text("#!/bin/sh\ncase \"$*\" in *pulls/7*) " + (
        "exit 0" if pull else 'echo "gh: Not Found (HTTP 404)" >&2; exit 1') + ";; esac\n" + FAKE.split("\n", 1)[1])
    out = _run(env, "gh", ["api", "-X", "PATCH", "repos/o/r/issues/7", "-f", "state=closed"], "elsewhere", _auto("gh"))
    assert _refused_read_only(out) is refused, (out.stdout, out.stderr)
    if not refused:
        assert AUTO_TOKEN in out.stdout
    out = _run(env, "gh", ["api", "-X", "POST", "repos/o/r/issues/7/comments", "-f", "body=hi"], "elsewhere", _auto("gh"))
    assert out.returncode == 0 and AUTO_TOKEN in out.stdout  # comments stay allowed


# ------------- T21, ka-boo#15: automation never sets or removes a meaning-bearing label

def _fake_factory(env, tool: str, *, label: str = "prio::now", status: str = "ok") -> None:
    """The stand-in *tool* answers a factory.yml read with one tier label (or a 404
    or an error) and runs as FAKE otherwise."""
    answer = {"ok": f"printf 'tiers:\\n  T1:\\n    label: \"{label}\"\\n'; exit 0",
              "404": 'echo "HTTP 404 Not Found" >&2; exit 1',
              "error": 'echo "HTTP 500" >&2; exit 1'}[status]
    (env / "real" / tool).write_text(
        f'#!/bin/sh\ncase "$*" in *factory.yml*) {answer};; esac\n' + FAKE.split("\n", 1)[1])


LABEL_REFUSED = {
    "glab_update_tier": ("glab", ["issue", "update", "15", "--label", "tier::1", *BOUND]),
    "glab_update_tier_eq": ("glab", ["issue", "update", "15", "-l=bug,tier::2", *BOUND]),
    "glab_unlabel_tier": ("glab", ["issue", "update", "15", "-u", "tier::1", *BOUND]),
    "glab_needs_human": ("glab", ["issue", "update", "15", "--label", "crew: needs human", *BOUND]),
    "glab_crew_any": ("glab", ["issue", "update", "15", "--unlabel=crew:in progress", *BOUND]),
    "glab_create_with_tier": ("glab", ["issue", "create", "-t", "x", "-l", "Tier::3", *BOUND]),
    "glab_factory_tier": ("glab", ["issue", "update", "15", "--label", "prio::now", *BOUND]),
    "glab_label_delete": ("glab", ["label", "delete", "tier::1", *BOUND]),
    "glab_label_create": ("glab", ["label", "create", "-n", "tier::4", *BOUND]),
    "glab_label_edit_by_id": ("glab", ["label", "edit", "--label-id", "7", "--new-name", "x", *BOUND]),
    "glab_api_add_labels": ("glab", ["api", "-X", "PUT", "projects/ee-probe%2Fcalc/issues/15", "-f", "add_labels=bug,tier::1"]),
    "glab_api_remove_labels": ("glab", ["api", "-X", "PUT", "projects/ee-probe%2Fcalc/issues/15", "-f", "remove_labels=crew: needs human"]),
    "glab_api_labels_query": ("glab", ["api", "-X", "PUT", "projects/ee-probe%2Fcalc/issues/15?labels=tier%3A%3A1"]),
    "glab_api_factory_tier": ("glab", ["api", "-X", "PUT", "projects/ee-probe%2Fcalc/issues/15", "-f", "labels=prio::now"]),
    "gh_add_label": ("gh", ["issue", "edit", "15", "--add-label", "tier::1", "-R", "o/r"]),
    "gh_remove_label": ("gh", ["issue", "edit", "15", "--remove-label=crew: needs human", "-R", "o/r"]),
    "gh_create_label": ("gh", ["issue", "create", "-t", "x", "-l", "tier::2", "-R", "o/r"]),
    "gh_label_delete": ("gh", ["label", "delete", "tier::1", "-R", "o/r"]),
    "gh_api_labels_post": ("gh", ["api", "-X", "POST", "repos/o/r/issues/15/labels", "-f", "labels[]=tier::1"]),
    "gh_api_label_delete_path": ("gh", ["api", "-X", "DELETE", "repos/o/r/issues/15/labels/tier%3A%3A1"]),
    "gh_api_all_labels_delete": ("gh", ["api", "-X", "DELETE", "repos/o/r/issues/15/labels"]),
    "gh_api_labels_input": ("gh", ["api", "-X", "PUT", "repos/o/r/issues/15/labels", "--input", "l.json"]),
    "gh_api_factory_tier": ("gh", ["api", "-X", "POST", "repos/o/r/issues/15/labels", "-f", "labels[]=prio::now"]),
}


@pytest.mark.parametrize("name", list(LABEL_REFUSED))
def test_agent_cannot_set_a_meaning_bearing_label_as_automation(env, name):
    _store_both(env)
    tool, args = LABEL_REFUSED[name]
    _fake_factory(env, tool)
    out = _run(env, tool, args, "elsewhere", _auto(tool))
    assert _refused_read_only(out), (name, out.stdout, out.stderr)


LABEL_ALLOWED = {
    "glab_update_bug": ("glab", ["issue", "update", "15", "--label", "bug", "--unlabel", "wontfix", *BOUND]),
    "glab_list_by_tier": ("glab", ["issue", "list", "-l", "tier::1", *BOUND]),  # a filter, not a write
    "glab_api_add_bug": ("glab", ["api", "-X", "PUT", "projects/ee-probe%2Fcalc/issues/15", "-f", "add_labels=bug"]),
    "glab_api_read_tier": ("glab", ["api", "projects/ee-probe%2Fcalc/issues?labels=tier::1"]),
    "gh_add_bug": ("gh", ["issue", "edit", "15", "--add-label", "bug,help wanted", "-R", "o/r"]),
    "gh_api_labels_bug": ("gh", ["api", "-X", "POST", "repos/o/r/issues/15/labels", "-f", "labels[]=bug"]),
    "gh_list_by_tier": ("gh", ["issue", "list", "-l", "tier::1", "-R", "o/r"]),
}


@pytest.mark.parametrize("name", list(LABEL_ALLOWED))
def test_agent_ordinary_labels_stay_automations(env, name):
    _store_both(env)
    tool, args = LABEL_ALLOWED[name]
    _fake_factory(env, tool)
    out = _run(env, tool, args, "elsewhere", _auto(tool))
    assert out.returncode == 0 and AUTO_TOKEN in out.stdout, (name, out.stdout, out.stderr)


@pytest.mark.parametrize("status,refused", [("404", False), ("error", True)])
def test_factory_tiers_missing_or_unreadable(env, status, refused):
    """No factory.yml: only tier::* and crew:* count. An unreadable one refuses (fail closed)."""
    _store_both(env)
    _fake_factory(env, "glab", status=status)
    out = _run(env, "glab", ["issue", "update", "15", "--label", "bug", *BOUND], "elsewhere", _auto("glab"))
    assert _refused_read_only(out) is refused, (out.stdout, out.stderr)


@pytest.mark.parametrize("label,refused", [("T3", True), ("t1", True), ("size: s", True), ("low", False), ("bug", False)])
def test_automation_may_not_set_a_tier_label_of_a_factory_yml_that_names_none(env, label, refused):
    """The factory installer's file names no ``label:``: a tier's key is its label (the factory's own
    rule). Read by ``label:`` lines only, the guard knew none of T1..T4, nor a label in a one-line tier."""
    _store_both(env)
    (env / "factory.yml").write_text(
        "version: 1\nscope: {mode: full}\ntiers:\n  T1: {title: Fix}\n  T2:\n"
        "  T3: {title: Behaviour change, needs_start: contracts}\n  low: {label: 'size: s'}\n")
    (env / "real" / "glab").write_text(
        f'#!/bin/sh\ncase "$*" in *factory.yml*) cat "{env}/factory.yml"; exit 0;; esac\n' + FAKE.split("\n", 1)[1])
    out = _run(env, "glab", ["issue", "update", "15", "--label", label, *BOUND], "elsewhere", _auto("glab"))
    assert _refused_read_only(out) is refused, (label, out.stdout, out.stderr)


@pytest.mark.parametrize("cwd", ["ee-ws/c1/repo", "kirocrew-workspace/dashboard_crew-c1"])
def test_a_crew_in_its_worktree_still_sets_tier_labels(env, cwd):
    _store(env)
    out = _run(env, "glab", ["issue", "update", "15", "--label", "tier::1", *BOUND], cwd, AGENT_ENV)
    assert out.returncode == 0 and f"GITLAB_TOKEN={CREW_TOKEN}" in out.stdout, out.stderr


def test_the_label_refusal_points_at_the_crew_worktree(env):
    _store(env)
    out = _run(env, "glab", ["issue", "update", "15", "--label", "tier::1", *BOUND], "elsewhere", _auto("glab"))
    assert "label 'tier::1'" in out.stderr and str(env / "home" / "ee-ws") in out.stderr


# ------------------------------------------------ T21b: hooks pinned in argv, api writes on bound repos only

@needs_git
def test_a_callers_own_hooks_path_cannot_turn_hooks_back_on(env):
    """The shim puts `-c core.hooksPath=/dev/null` right before the subcommand, so a
    caller's `-c core.hooksPath=<dir>` (earlier on the line, or in GIT_CONFIG_*) loses."""
    _store(env)
    where = _agent_clone(env, f"https://{HOST}/ee-probe/calc.git")
    repo = env / "home" / where
    hooks = env / "hooks"
    hooks.mkdir()
    (hooks / "post-commit").write_text("#!/bin/sh\ntouch \"$(git rev-parse --git-dir)/HOOK-RAN\"\n")
    os.chmod(hooks / "post-commit", 0o755)
    ident = dict(GIT_AUTHOR_NAME="a", GIT_AUTHOR_EMAIL="a@x", GIT_COMMITTER_NAME="a", GIT_COMMITTER_EMAIL="a@x")
    for args, extra in ((["-c", f"core.hooksPath={hooks}", "commit", "-q", "--allow-empty", "-m", "x"], {}),
                        (["commit", "-q", "--allow-empty", "-m", "y"],
                         {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.hooksPath", "GIT_CONFIG_VALUE_0": str(hooks)})):
        out = _run(env, "git", args, where, _agent_git_env(env, **ident, **extra))
        assert out.returncode == 0, out.stderr
        assert not (repo / ".git" / "HOOK-RAN").exists(), args
    # Off a bound repository the caller's hooks still run.
    other = _agent_clone(env, "https://example.org/x/y.git", "elsewhere/other")
    out = _run(env, "git", ["-c", f"core.hooksPath={hooks}", "commit", "-q", "--allow-empty", "-m", "z"], other,
               _agent_git_env(env, **ident))
    assert out.returncode == 0 and (env / "home" / other / ".git" / "HOOK-RAN").exists(), out.stderr


def test_no_hooks_goes_right_before_the_subcommand():
    assert ee_shim._no_hooks(["-C", "d", "-c", "core.hooksPath=h", "commit", "-m", "x"]) == [
        "-C", "d", "-c", "core.hooksPath=h", "-c", "core.hooksPath=/dev/null", "commit", "-m", "x"]
    assert ee_shim._no_hooks(["--version"]) == ["--version"]


API_OTHER_PROJECT = {
    "glab_numeric_id": ("glab", ["api", "-X", "POST", "projects/1/issues/3/notes", "-f", "body=hi"]),
    "glab_placeholder": ("glab", ["api", "-X", "POST", "projects/:id/issues/3/notes", "-f", "body=hi"]),
    "glab_unbound_path": ("glab", ["api", "-X", "POST", "projects/someone%2Fother/issues/3/notes", "-f", "body=hi"]),
    "glab_unbound_labels": ("glab", ["api", "-X", "PUT", "projects/ee-probe%2Fcalc-other/issues/3", "-f", "add_labels=bug"]),
    "gh_unbound_comment": ("gh", ["api", "-X", "POST", "repos/someone/other/issues/3/comments", "-f", "body=hi"]),
    "gh_unbound_labels": ("gh", ["api", "-X", "POST", "repos/o/r2/issues/3/labels", "-f", "labels[]=bug"]),
    "gh_unbound_delete": ("gh", ["api", "-X", "DELETE", "repos/x/y/issues/3/labels/bug"]),
}


@pytest.mark.parametrize("name", list(API_OTHER_PROJECT))
def test_api_writes_only_on_a_bound_repository(env, name):
    _store_both(env)
    tool, args = API_OTHER_PROJECT[name]
    out = _run(env, tool, args, "elsewhere", _auto(tool))
    assert _refused_read_only(out) and "not a repository of this binding" in out.stderr, (name, out.stderr)


@pytest.mark.parametrize("tool,args", [
    ("glab", ["api", "-X", "POST", "projects/EE-Probe%2FCalc/issues/3/notes", "-f", "body=hi"]),  # case-folded
    ("glab", ["api", "-X", "POST", "/api/v4/projects/ee-probe%2Fcalc/issues/3/notes", "-f", "body=hi"]),
    ("gh", ["api", "-X", "POST", "repos/O/R/issues/3/comments", "-f", "body=hi"]),
    ("gh", ["api", "-X", "DELETE", "repos/o/r/issues/3/labels/bug"]),
])
def test_api_writes_on_the_bound_repository_run(env, tool, args):
    _store_both(env)
    out = _run(env, tool, args, "elsewhere", _auto(tool))
    assert out.returncode == 0 and AUTO_TOKEN in out.stdout, (args, out.stderr)


def test_ee_tracker_is_for_crews_only_and_only_for_redmine_bindings(env):
    """T15: the Redmine CLI runs in the shim process (stubbed packages) for a crew;
    a person's terminal is refused, and a crew whose binding keeps its issues on
    the code host is sent to glab."""
    _store(env)
    out = _run(env, "ee-tracker", ["list", "ee-probe/calc"], "elsewhere")
    assert out.returncode == 1 and "ee-tracker is for crews" in out.stderr
    out = _run(env, "ee-tracker", ["list", "ee-probe/other"], "ee-ws/c1/repo")
    assert out.returncode == 1 and "not a repository of this crew's binding" in out.stderr
    # The caller's environment cannot point it at another trackers.json.
    (env / "evil.json").write_text(json.dumps({f"{HOST}/ee-probe/calc": {
        "kind": "redmine", "url": "http://127.0.0.1:9", "project": "x", "keys": {"automation": "crew"}}}))
    out = _run(env, "ee-tracker", ["list", "ee-probe/calc"], "ee-ws/c1/repo",
               {"IR_EE_TRACKERS": str(env / "evil.json")})
    assert out.returncode == 1 and "keeps its issues on the code host" in out.stderr, out.stderr
    assert CREW_TOKEN not in out.stdout + out.stderr
