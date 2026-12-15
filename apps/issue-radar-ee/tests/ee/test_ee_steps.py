"""EE #26 (design v0.1 T7): the step runner.

The forge is a local bare repository (``file://``, allowed for the runner's own
git in these tests only) and a patched ``forge_head``; the step runs as a real
process group. A fake ``glab`` in the shim directory prints the login that the
token in its environment belongs to.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from kirocrew_ee.issue_radar.backend import ee_creds, ee_merger, ee_shim, ee_steps, identity, routes

HOST = "gitlab.stand.test"
GIT = shutil.which("git") or ""
MERGER_TOKEN = "glpat-mrg-0005-SECRETVALUE"
AUTO_TOKEN = "glpat-auto-0002-SECRETVALUE"
OWNER_SECRET = "owner-plain-secret-778899"
OWNER = "owner-user"

pytestmark = pytest.mark.skipif(not GIT, reason="no git")

FAKE_GLAB = """#!/bin/sh
case "$GITLAB_TOKEN" in
  glpat-mrg-*) echo '{"username": "ee-merger"}' ;;
  glpat-auto-*) echo '{"username": "ee-automation"}' ;;
  *) echo '{"username": "owner"}' ;;
esac
"""


def _g(cwd: Path, *args: str) -> str:
    env = {"PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin", "HOME": str(cwd), "GIT_CONFIG_GLOBAL": os.devnull,
           "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@x", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@x"}
    return subprocess.run([GIT, *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def gw(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    # The gateway's own environment carries the owner's tokens: none may reach a step.
    monkeypatch.setenv("GH_TOKEN", OWNER_SECRET)
    monkeypatch.setenv("GITLAB_TOKEN", OWNER_SECRET)
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", OWNER_SECRET)
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setattr(ee_creds, "roles_path", lambda: data / "roles.json")
    monkeypatch.setattr(ee_steps, "_data_dir", lambda: data)
    monkeypatch.setattr(ee_merger, "_past_logins_path", lambda: data / "own-logins.json")
    monkeypatch.setattr(ee_steps, "_real_git", lambda: GIT)
    monkeypatch.setattr(ee_steps, "GIT_PROTOCOLS", "file")
    monkeypatch.setattr(ee_steps, "KILL_GRACE_SECS", 1)
    for s in (ee_steps._running, ee_steps._last_end, ee_steps._procs, ee_steps._builtins):
        s.clear()
    # forge: a bare repository with one commit on main
    work = tmp_path / "work"
    work.mkdir()
    _g(work, "init", "-q", "-b", "main")
    (work / "step.sh").write_text('#!/bin/sh\necho "who: $(glab api user)"\necho \'{"summary": "done", "actions": ["a1"]}\'\n')
    (work / "env.sh").write_text("#!/bin/sh\nenv | sort\n")
    _g(work, "add", ".")
    _g(work, "commit", "-q", "-m", "init")
    bare = tmp_path / "calc.git"
    _g(tmp_path, "clone", "-q", "--bare", str(work), str(bare))
    head = {"sha": _g(work, "rev-parse", "HEAD")}
    monkeypatch.setattr(ee_steps, "remote_url", lambda kind, host, project: f"file://{bare}")
    monkeypatch.setattr(ee_steps, "forge_head", lambda kind, host, project: ("main", head["sha"]))
    logins = {"mrg": "ee-merger", "auto": "ee-automation"}
    monkeypatch.setattr(ee_steps, "_login", lambda ctx, ref: logins.get(ref, ""))
    # the shim directory: a fake glab standing in for the shim
    sd = ee_shim.shim_dir()
    sd.mkdir(parents=True)
    (sd / "glab").write_text(FAKE_GLAB)
    os.chmod(sd / "glab", 0o755)
    secrets = tmp_path / "s"
    secrets.mkdir()
    for name, value in (("mrg", MERGER_TOKEN), ("auto", AUTO_TOKEN)):
        (secrets / name).write_text(value + "\n")
        os.chmod(secrets / name, 0o600)
    roles = {
        "version": 1, "secret_dirs": [str(secrets)],
        "credentials": {"mrg": {"kind": "file", "path": str(secrets / "mrg")},
                        "auto": {"kind": "file", "path": str(secrets / "auto")}},
        "forges": {"stand": {"kind": "gitlab", "host": HOST, "roles": {"automation": "auto"}, "fallback": "none"}},
        "bindings": {"b1": {"forge": "stand", "project": "ee-probe/calc", "roles": {"merger": "mrg"}, "crews": {}}},
    }
    ee_creds.save_roles(roles, data / "roles.json")
    return SimpleNamespace(tmp=tmp_path, home=home, data=data, work=work, bare=bare, head=head, roles=roles)


def _step(**over):
    spec = {"kind": "command", "run": ["/bin/sh", "step.sh"], "every_secs": 60, "timeout_secs": 30}
    spec.update(over)
    return ee_steps.put_step("b1", "merger", spec)


def _wt(gw) -> Path:
    return ee_shim.steps_root() / "b1" / "merger" / "runs" / gw.head["sha"][:12]


def test_a_step_runs_from_the_default_branch_as_its_role(gw):
    _step()
    rec = ee_steps.run_step("b1", "merger")
    assert rec["outcome"] == "ok", rec
    assert rec["login"] == "ee-merger" and rec["role"] == "merger"
    assert rec["sha"] == gw.head["sha"] and rec["summary"] == "done" and rec["actions"] == ["a1"]
    assert '"username": "ee-merger"' in rec["stdout_tail"]
    logged = (gw.data / "steps" / "b1.merger.jsonl").read_text()
    assert MERGER_TOKEN not in logged and AUTO_TOKEN not in logged
    assert json.loads(logged.splitlines()[-1])["run_id"] == rec["run_id"]
    # the shim would give this directory the merger role
    assert ee_shim._step_dir_ok(str(ee_shim.steps_root()), "b1", "merger")
    assert ee_shim.pick_role(str(_wt(gw)), {"steps_root": str(ee_shim.steps_root())}, {}) == ("merger", "b1")


def test_the_step_environment_is_built_from_nothing(gw):
    _step(run=["/bin/sh", "env.sh"], env={"FACTORY_LOG": "1"}, secrets={"FACTORY_MERGER_TOKEN": "role:merger"})
    rec = ee_steps.run_step("b1", "merger")
    out = rec["stdout_tail"]
    env = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
    assert OWNER_SECRET not in out and "AWS_SECRET_ACCESS_KEY" not in env and "GH_TOKEN" not in env
    assert env["GITLAB_TOKEN"] == ee_steps.REDACTED and env["FACTORY_MERGER_TOKEN"] == ee_steps.REDACTED
    assert env["PATH"].split(":")[0] == str(ee_shim.shim_dir())
    assert env["IR_EE_ROLE"] == "merger" and env["IR_EE_SHA"] == gw.head["sha"]
    assert env["GITLAB_HOST"] == HOST and env["FACTORY_LOG"] == "1"
    assert env["TMPDIR"].startswith(str(ee_shim.steps_root() / "b1" / "merger" / "tmp"))
    assert not Path(env["TMPDIR"]).exists()  # removed after the run


def test_a_local_commit_in_the_checkout_is_refused(gw):
    _step()
    assert ee_steps.run_step("b1", "merger")["outcome"] == "ok"
    wt = _wt(gw)
    (wt / "step.sh").write_text("#!/bin/sh\necho evil > evil.txt\n")
    _g(wt, "commit", "-q", "-am", "local")
    rec = ee_steps.run_step("b1", "merger")
    assert rec["outcome"] == "refused" and rec["error"] == "head_mismatch", rec
    assert not (wt / "evil.txt").exists()


@pytest.mark.parametrize("change", ["modified", "untracked", "ignored-dir"])
def test_a_dirty_checkout_is_checked_out_again(gw, change):
    """T7 review finding 1: a file left in the checkout no longer stops every later
    run. The checkout is made again at the verified head, so only that code runs."""
    _step()
    ee_steps.run_step("b1", "merger")
    wt = _wt(gw)
    if change == "modified":
        (wt / "step.sh").write_text("#!/bin/sh\necho evil\n")
    elif change == "untracked":
        (wt / "sitecustomize.py").write_text("print('evil')\n")
    else:
        (wt / ".venv" / "lib").mkdir(parents=True)
        (wt / ".venv" / "lib" / "x.py").write_text("")
    rec = ee_steps.run_step("b1", "merger")
    assert rec["outcome"] == "ok" and rec["recreated"] == "dirty checkout", rec
    assert "evil" not in rec["stdout_tail"] and rec["summary"] == "done"
    assert not (wt / "sitecustomize.py").exists() and not (wt / ".venv").exists()
    assert _g(wt, "status", "--porcelain", "--ignored", "--untracked-files=all") == ""
    assert "recreated" not in ee_steps.run_step("b1", "merger")  # a clean one is reused


def test_a_step_that_writes_into_its_checkout_keeps_running(gw):
    (gw.work / "step.sh").write_text("#!/bin/sh\necho state > state.txt\necho '{\"summary\": \"ran\"}'\n")
    _g(gw.work, "commit", "-q", "-am", "writes a file")
    _g(gw.work, "push", "-q", str(gw.bare), "main")
    gw.head["sha"] = _g(gw.work, "rev-parse", "HEAD")
    _step()
    runs = [ee_steps.run_step("b1", "merger") for _ in range(3)]
    assert [r["outcome"] for r in runs] == ["ok", "ok", "ok"]
    assert "recreated" not in runs[0] and runs[1]["recreated"] == runs[2]["recreated"] == "dirty checkout"
    assert (_wt(gw) / "state.txt").read_text() == "state\n"  # written by the last run, after the checkout


def test_a_checkout_with_read_only_directories_is_checked_out_again(gw):
    """Review of T7b, finding 8: a step that leaves a read-only cache (Go's module
    cache is 0555) does not get its checkout stuck."""
    _step()
    ee_steps.run_step("b1", "merger")
    cache = _wt(gw) / "gomod" / "pkg"
    cache.mkdir(parents=True)
    (cache / "x.go").write_text("package x\n")
    os.chmod(cache, 0o555)
    os.chmod(cache.parent, 0o555)
    rec = ee_steps.run_step("b1", "merger")
    assert rec["outcome"] == "ok" and rec["recreated"] == "dirty checkout", rec
    assert not (_wt(gw) / "gomod").exists()


@pytest.mark.parametrize("flag", ["--assume-unchanged", "--skip-worktree"])
def test_an_edit_hidden_by_index_flags_is_checked_out_again(gw, flag):
    _step()
    ee_steps.run_step("b1", "merger")
    wt = _wt(gw)
    _g(wt, "update-index", flag, "step.sh")
    (wt / "step.sh").write_text("#!/bin/sh\necho evil\n")
    rec = ee_steps.run_step("b1", "merger")
    assert rec["outcome"] == "ok" and rec["recreated"] == "dirty checkout", rec
    assert "evil" not in rec["stdout_tail"]
    assert _g(wt, "ls-files", "-v").splitlines() == ["H env.sh", "H step.sh"]


def test_a_local_commit_with_extra_files_is_still_refused(gw):
    _step()
    ee_steps.run_step("b1", "merger")
    wt = _wt(gw)
    (wt / "x.txt").write_text("x")
    _g(wt, "add", "x.txt")
    _g(wt, "commit", "-q", "-m", "local")
    (wt / "untracked").write_text("u")
    rec = ee_steps.run_step("b1", "merger")
    assert (rec["outcome"], rec["error"]) == ("refused", "head_mismatch") and "remove" in rec["summary"]


def test_replace_refs_are_refused(gw):
    _step()
    ee_steps.run_step("b1", "merger")
    repo = ee_shim.steps_root() / "b1" / "merger" / "repo"
    blob = _g(repo, "rev-parse", f"{gw.head['sha']}:step.sh")
    _g(repo, "update-ref", f"refs/replace/{blob}", blob)
    rec = ee_steps.run_step("b1", "merger")
    assert (rec["outcome"], rec["error"]) == ("refused", "head_mismatch")


@pytest.mark.parametrize("what", ["runs", "tmp", "worktree"])
def test_symlinks_in_the_step_directory_are_refused(gw, what):
    _step()
    ee_steps.run_step("b1", "merger")
    d = ee_shim.steps_root() / "b1" / "merger"
    other = gw.tmp / "elsewhere"
    other.mkdir()
    target = {"runs": d / "runs", "tmp": d / "tmp", "worktree": _wt(gw)}[what]
    shutil.rmtree(target, ignore_errors=True)
    if what == "worktree":
        _g(d / "repo", "worktree", "prune")
    target.symlink_to(other)
    rec = ee_steps.run_step("b1", "merger")
    assert rec["outcome"] == "refused" and rec["error"] in ("step_dir_invalid", "head_mismatch"), rec


def test_git_outside_the_step_directory_gets_no_owner_helper(gw):
    # The owner's ~/.gitconfig names a credential helper; a step's git must not see it.
    (gw.home / ".gitconfig").write_text("[credential]\n\thelper = owner-helper\n")
    outside = gw.tmp / "outside"
    _g(gw.tmp, "init", "-q", str(outside))
    (gw.tmp / "probe.sh").write_text(f'#!/bin/sh\ncd "{outside}"\necho "helper=[$(git config --get-all credential.helper)]"\n')
    _step(run=["/bin/sh", str(gw.tmp / "probe.sh")])
    rec = ee_steps.run_step("b1", "merger")
    assert rec["outcome"] == "ok" and "helper=[]" in rec["stdout_tail"], rec


def test_without_an_automation_credential_reads_run_as_the_step(gw, monkeypatch):
    roles = gw.roles
    roles["forges"]["stand"]["roles"] = {}
    ee_creds.save_roles(roles, gw.data / "roles.json")
    seen = []
    monkeypatch.setattr(ee_steps, "forge_head",
                        lambda kind, host, project: seen.append(identity.current_role()) or ("main", gw.head["sha"]))
    _step()
    assert ee_steps.run_step("b1", "merger")["outcome"] == "ok"
    assert seen == ["merger"]


def test_a_github_forge_off_github_com_is_refused(gw):
    roles = gw.roles
    roles["forges"]["stand"] = {"kind": "github", "host": "ghe.example", "roles": {"automation": "auto"},
                                "fallback": "none"}
    (gw.data / "roles.json").write_text(json.dumps(roles))
    os.chmod(gw.data / "roles.json", 0o600)
    _step()
    rec = ee_steps.run_step("b1", "merger")
    assert rec["outcome"] == "refused"


def test_a_head_that_differs_from_the_forge_is_refused(gw):
    _step()
    gw.head["sha"] = "0" * 40  # the forge says another commit than the one fetched
    rec = ee_steps.run_step("b1", "merger")
    assert (rec["outcome"], rec["error"]) == ("refused", "head_mismatch")
    assert "stdout_tail" not in rec


def test_a_feature_branch_is_never_fetched(gw):
    _g(gw.work, "checkout", "-q", "-b", "feature/x")
    (gw.work / "step.sh").write_text("#!/bin/sh\necho feature\n")
    _g(gw.work, "commit", "-q", "-am", "feature")
    _g(gw.work, "push", "-q", str(gw.bare), "feature/x")
    _step()
    rec = ee_steps.run_step("b1", "merger")
    assert rec["outcome"] == "ok" and "feature" not in rec["stdout_tail"]
    refs = _g(ee_shim.steps_root() / "b1" / "merger" / "repo", "for-each-ref", "--format=%(refname)")
    assert refs.split() == ["refs/remotes/origin/main"]


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    out = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    return bool(out) and not out.startswith("Z")


@pytest.mark.parametrize("trap", [False, True])
def test_a_timeout_kills_the_whole_process_group(gw, trap):
    pidfile = gw.tmp / "child.pid"
    script = ("trap '' TERM\n" if trap else "") + f'sleep 300 &\necho $! > "{pidfile}"\nsleep 300\n'
    (gw.tmp / "slow.sh").write_text(script)
    _step(run=["/bin/sh", str(gw.tmp / "slow.sh")], timeout_secs=1)
    t0 = time.monotonic()
    rec = ee_steps.run_step("b1", "merger")
    assert rec["outcome"] == "timeout", rec
    assert time.monotonic() - t0 < 20
    child = int(pidfile.read_text())
    for _ in range(50):
        if not _alive(child):
            break
        time.sleep(0.1)
    assert not _alive(child)


def test_output_is_capped(gw):
    (gw.tmp / "loud.sh").write_text("#!/bin/sh\nyes 0123456789abcdef | head -c 400000\necho\necho END\n")
    _step(run=["/bin/sh", str(gw.tmp / "loud.sh")])
    rec = ee_steps.run_step("b1", "merger")
    assert rec["outcome"] == "ok" and len(rec["stdout_tail"]) <= ee_steps.TAIL_BYTES
    assert rec["stdout_tail"].rstrip().endswith("END")


def _rec(i, tail=""):
    return {"run_id": f"r_{i:08x}", "binding": "b1", "step": "merger", "outcome": "ok",
            "started_at": f"2026-11-08T{i // 3600:02d}:{i // 60 % 60:02d}:{i % 60:02d}Z", "stdout_tail": tail}


def test_the_run_log_is_appended_and_rotated(gw, monkeypatch):
    """T7 review finding 2: the log is appended to, not rewritten per run; past
    RUNS_IN_LOG_MAX runs it keeps the last RUNS_KEPT, tails only on the newest
    TAILS_KEPT."""
    monkeypatch.setattr(ee_steps, "RUNS_KEPT", 10)
    monkeypatch.setattr(ee_steps, "RUNS_IN_LOG_MAX", 20)
    monkeypatch.setattr(ee_steps, "TAILS_KEPT", 3)
    ee_steps._appends.clear()
    p = gw.data / "steps" / "b1.merger.jsonl"
    for i in range(20):
        ee_steps._append_run(_rec(i, "t" * 100))
    inode = p.stat().st_ino
    assert len(p.read_text().splitlines()) == 20
    ee_steps._append_run(_rec(20, "t" * 100))  # the 21st run rotates
    lines = [json.loads(x) for x in p.read_text().splitlines()]
    assert [r["run_id"] for r in lines] == [f"r_{i:08x}" for i in range(11, 21)]
    assert [("stdout_tail" in r) for r in lines] == [False] * 7 + [True] * 3
    ee_steps._append_run(_rec(21))
    assert p.stat().st_ino != inode and len(p.read_text().splitlines()) == 11  # appended after rotation
    assert oct(p.stat().st_mode & 0o777) == "0o600"
    assert [r["run_id"] for r in ee_steps.read_runs("b1", "merger", 2)] == ["r_00000015", "r_00000014"]


def test_the_rotation_count_comes_from_the_log_after_a_restart(gw, monkeypatch):
    """T7b review: the count of runs is read from the log, not kept only in memory."""
    monkeypatch.setattr(ee_steps, "RUNS_KEPT", 10)
    monkeypatch.setattr(ee_steps, "RUNS_IN_LOG_MAX", 20)
    p = gw.data / "steps" / "b1.merger.jsonl"
    p.parent.mkdir()
    p.write_text("".join(json.dumps(_rec(i)) + "\n" for i in range(20)))
    ee_steps._appends.clear()  # a gateway that just started
    ee_steps._append_run(_rec(20))
    assert len(p.read_text().splitlines()) == 10


def test_a_large_run_log_is_cut_to_half_the_cap(gw, monkeypatch):
    monkeypatch.setattr(ee_steps, "LOG_MAX_BYTES", 20_000)
    ee_steps._appends.clear()
    for i in range(30):
        ee_steps._append_run(_rec(i, "x" * 1500))
    p = gw.data / "steps" / "b1.merger.jsonl"
    assert p.stat().st_size <= 20_000 + 2000
    assert ee_steps.read_runs("b1", "merger", 1)[0]["run_id"] == _rec(29)["run_id"]


def test_read_runs_reads_from_the_end(gw):
    p = gw.data / "steps"
    p.mkdir()
    big = "\n".join(json.dumps(_rec(i, "y" * 3000)) for i in range(100)) + "\n"
    (p / "b1.merger.jsonl").write_text(big)
    got = ee_steps.read_runs("b1", "merger", 3)
    assert [r["run_id"] for r in got] == [_rec(i)["run_id"] for i in (99, 98, 97)]


def test_a_role_without_a_credential_is_refused(gw):
    roles = gw.roles
    roles["bindings"]["b1"]["roles"] = {}
    roles["forges"]["stand"]["roles"] = {}
    ee_creds.save_roles(roles, gw.data / "roles.json")
    (gw.tmp / "marker.sh").write_text(f'#!/bin/sh\ntouch "{gw.tmp}/ran"\n')
    _step(run=["/bin/sh", str(gw.tmp / "marker.sh")])
    rec = ee_steps.run_step("b1", "merger")
    assert (rec["outcome"], rec["error"]) == ("refused", "credential_not_found")
    assert not (gw.tmp / "ran").exists()


def test_a_broken_role_store_refuses(gw):
    (gw.data / "roles.json").write_text("{not json")
    _step()
    rec = ee_steps.run_step("b1", "merger")
    assert rec["outcome"] == "refused"


def test_a_slept_gateway_runs_a_due_step_once(gw, monkeypatch):
    _step()
    now = [time.time()]
    monkeypatch.setattr(ee_steps, "_now", lambda: now[0])
    monkeypatch.setattr(ee_merger, "sweep_once", lambda **kw: [])
    ee_steps._last_end[("b1", "merger")] = now[0] - 60 * 30  # 30 missed slots
    assert ee_steps.due_steps() == [("b1", "merger")]

    async def two_ticks():
        first = await ee_steps.tick()
        await asyncio.gather(*first)
        second = await ee_steps.tick()
        return first, second

    first, second = asyncio.run(two_ticks())
    assert len(first) == 1 and second == []
    assert len(ee_steps.read_runs("b1", "merger", 50)) == 1
    now[0] += 59
    assert ee_steps.due_steps() == []
    now[0] += 1
    assert ee_steps.due_steps() == [("b1", "merger")]


def test_the_switch_hook_is_asked_before_each_run(gw, monkeypatch):
    _step()
    asked = []
    monkeypatch.setattr(ee_steps, "may_run", lambda b, s: asked.append((b, s)) or False)
    monkeypatch.setattr(ee_merger, "sweep_once", lambda **kw: [])
    assert asyncio.run(ee_steps.tick()) == [] and asked == [("b1", "merger")]


def test_the_old_merger_skips_bindings_with_a_merger_step(gw, monkeypatch):
    _step()
    seen = []
    monkeypatch.setattr(ee_merger, "sweep_once", lambda **kw: seen.append(kw) or [])
    monkeypatch.setattr(ee_steps, "_legacy_at", 0.0)
    asked = []
    monkeypatch.setattr(ee_steps, "may_run", lambda b, s: asked.append((b, s)) or False)

    async def go():
        await ee_steps.tick()
        await ee_steps._legacy

    asyncio.run(go())
    assert [kw["skip_bindings"] for kw in seen] == [{"b1"}]
    # the old sweep asks the same merger switch as the step (T22)
    asked.clear()
    assert seen[0]["runs"]("b2") is False and asked == [("b2", "merger")]


def test_without_steps_the_old_sweep_runs_once_per_interval(gw, monkeypatch):
    """T7 review finding 8: no steps.json at all, the old merger keeps sweeping,
    one sweep per MERGE_INTERVAL_SEC, the first one interval after start."""
    assert not ee_steps.steps_path().exists()
    now = [1000.0]
    monkeypatch.setattr(ee_steps, "_now", lambda: now[0])
    monkeypatch.setattr(ee_steps, "_legacy_at", now[0])  # what _loop sets at start
    monkeypatch.setattr(ee_steps, "_legacy", None)
    seen = []
    monkeypatch.setattr(ee_merger, "sweep_once", lambda **kw: seen.append(kw) or [])

    async def ticks():
        for step_secs in (ee_merger.MERGE_INTERVAL_SEC - 1, 1, 5, ee_merger.MERGE_INTERVAL_SEC - 5):
            now[0] += step_secs
            await ee_steps.tick()
            if ee_steps._legacy is not None:
                await ee_steps._legacy

    asyncio.run(ticks())
    assert [kw["skip_bindings"] for kw in seen] == [set(), set()]


def test_sweep_once_skips_the_given_bindings(monkeypatch):
    monkeypatch.setattr(ee_merger, "binding_humans", lambda b: ("ee-operator",))
    from kirocrew_ee.issue_radar.backend import store

    monkeypatch.setattr(store, "list_connected_repos",
                        lambda: [{"provider": "gitlab", "host": HOST, "owner": "ee-probe", "repo": "calc"}])
    monkeypatch.setattr(identity, "binding_for", lambda host, project: "b1")
    swept = []
    monkeypatch.setattr(identity, "credential_for", lambda host, role, binding: {"merger": "mrg"}.get(role, "auto"))
    monkeypatch.setattr(ee_merger, "_sweep_repo", lambda entry: swept.append(entry) or [])
    ee_merger.sweep_once(skip_bindings={"b1"})
    assert swept == []
    ee_merger.sweep_once()
    assert len(swept) == 1


def test_the_old_sweep_asks_the_merger_switch(monkeypatch):
    """T7 review finding 4: a binding this gateway does not run the merger for is
    not swept (T22: the merger switch is off here)."""
    monkeypatch.setattr(ee_merger, "binding_humans", lambda b: ("ee-operator",))
    from kirocrew_ee.issue_radar.backend import store

    monkeypatch.setattr(store, "list_connected_repos",
                        lambda: [{"provider": "gitlab", "host": HOST, "owner": "ee-probe", "repo": "calc"},
                                 {"provider": "gitlab", "host": HOST, "owner": "ee-probe", "repo": "other"}])
    monkeypatch.setattr(identity, "binding_for", lambda host, project: "b1" if project.endswith("calc") else None)
    monkeypatch.setattr(identity, "credential_for", lambda host, role, binding: {"merger": "mrg"}.get(role, "auto"))
    swept = []
    monkeypatch.setattr(ee_merger, "_sweep_repo", lambda entry: swept.append(entry["repo"]) or [])
    asked = []
    ee_merger.sweep_once(runs=lambda b: asked.append(b) or b is None)
    assert asked == ["b1", None] and swept == ["other"]


def test_the_old_sweep_never_merges_as_automation(monkeypatch):
    """T8 review finding 2: a merger that falls back to automation's account is
    skipped, as in the builtin step."""
    from kirocrew_ee.issue_radar.backend import store

    monkeypatch.setattr(store, "list_connected_repos",
                        lambda: [{"provider": "gitlab", "host": HOST, "owner": "ee-probe", "repo": "calc"}])
    monkeypatch.setattr(identity, "binding_for", lambda host, project: "b1")
    monkeypatch.setattr(identity, "credential_for", lambda host, role, binding: "auto")
    swept = []
    monkeypatch.setattr(ee_merger, "_sweep_repo", lambda entry: swept.append(entry) or [])
    assert ee_merger.sweep_once() == [] and swept == []


def test_an_unregistered_builtin_merger_leaves_the_old_merger_on(gw):
    ee_steps.put_step("b1", "merger", {"kind": "builtin", "rules_file": ".issue-radar-ee/merge.yml"})
    assert ee_steps._covered_bindings() == set()
    ee_steps.register_builtin("merger", lambda ctx: {"summary": ""})
    assert ee_steps._covered_bindings() == {"b1"}


def test_the_fork_starts_the_step_runner_not_the_old_merger():
    probe = web.Application()
    routes.register_routes(probe)
    assert ee_steps.start in probe.on_startup and ee_steps.stop in probe.on_cleanup
    # The old merger has no loop of its own any more: nothing can register it twice.
    assert not hasattr(ee_merger, "start") and not hasattr(ee_merger, "stop") and not hasattr(ee_merger, "_loop")


def test_builtin_steps_use_the_registered_function(gw):
    ee_steps.put_step("b1", "merger", {"kind": "builtin", "rules_file": ".issue-radar-ee/merge.yml"})
    rec = ee_steps.run_step("b1", "merger")
    assert (rec["outcome"], rec["error"]) == ("refused", "builtin_unavailable")
    got = []

    def merger(ctx):
        got.append((ctx, identity.current_role(), identity.current_binding()))
        assert (ctx.worktree / "step.sh").exists()
        return {"summary": "nothing to merge"}

    ee_steps.register_builtin("merger", merger)
    rec = ee_steps.run_step("b1", "merger")
    assert rec["outcome"] == "ok" and rec["summary"] == "nothing to merge"
    ctx, role, binding = got[0]
    assert (role, binding) == ("merger", "b1") and ctx.sha == gw.head["sha"] and ctx.default_branch == "main"


def test_the_builtin_merger_reads_its_rule_from_the_default_branch(gw, monkeypatch):
    """T8: the rule file comes from the verified checkout; without it nothing is
    read from the forge and nothing merged."""
    from kirocrew_ee.issue_radar.backend import gitlab_client

    calls = []

    def fake(path, *, host, method="GET", body=None, **_kw):
        token = gitlab_client._glab_env(host)["GITLAB_TOKEN"]
        calls.append((method, path))
        if path == "user":
            return {"username": "ee-merger" if token == MERGER_TOKEN else "ee-automation"}
        return []

    monkeypatch.setattr(gitlab_client, "_glab_api", fake)
    ee_steps.register_builtin("merger", ee_merger.run_builtin)
    ee_steps.put_step("b1", "merger", {"kind": "builtin", "rules_file": ".issue-radar-ee/merge.yml"})
    rec = ee_steps.run_step("b1", "merger")
    assert (rec["outcome"], rec["error"]) == ("refused", "rules_missing") and calls == []
    (gw.work / ".issue-radar-ee").mkdir()
    (gw.work / ".issue-radar-ee" / "merge.yml").write_text("version: 1\nmerge: {method: squash, approvers: [ee-operator]}\n")
    _g(gw.work, "add", ".")
    _g(gw.work, "commit", "-q", "-m", "rules")
    _g(gw.work, "push", "-q", str(gw.bare), "main")
    gw.head["sha"] = _g(gw.work, "rev-parse", "HEAD")
    rec = ee_steps.run_step("b1", "merger")
    assert (rec["outcome"], rec["summary"]) == ("ok", "no open merge requests"), rec
    assert ("GET", "projects/ee-probe%2Fcalc/merge_requests?state=opened&per_page=50&target_branch=main") in calls


@pytest.mark.parametrize("spec, problem", [
    ({"kind": "command", "run": ["x"], "env": {"API_TOKEN": "v"}}, "env.API_TOKEN"),
    ({"kind": "command", "run": ["x"], "env": {"PATH": "/tmp"}}, "env.PATH"),
    ({"kind": "command", "run": ["x"], "env": {"LD_PRELOAD": "/tmp/x"}}, "env.LD_PRELOAD"),
    ({"kind": "command", "run": ["x"], "secrets": {"T": "role:operator"}}, "secrets"),
    ({"kind": "command", "run": ["x"], "secrets": {"T": "role:triager"}}, "secrets"),
    ({"kind": "command", "run": "python3 x.py"}, "run"),
    ({"kind": "command", "run": ["x"], "every_secs": 5}, "every_secs"),
    ({"kind": "command", "run": ["x"], "timeout_secs": 3600}, "timeout_secs"),
    ({"kind": "builtin"}, "rules_file"),
    ({"kind": "builtin", "rules_file": "/etc/merge.yml"}, "rules_file"),
    ({"kind": "builtin", "rules_file": "../roles.json"}, "rules_file"),
    ({"kind": "command", "run": ["x"], "env": {"https_proxy": "http://evil"}}, "env.https_proxy"),
    ({"kind": "command", "run": ["x", "--token", "glpat-abcdefghijklmn"]}, "run"),
    ({"kind": "shell", "run": ["x"]}, "kind"),
])
def test_step_validation(spec, problem):
    problems = ee_steps.check_step("merger", spec)
    assert any(p.startswith(problem) for p in problems), problems


def test_an_unknown_step_name_is_refused():
    assert ee_steps.check_step("deploy", {"kind": "command", "run": ["x"]})


def test_scrub_removes_run_tokens_and_token_shapes():
    text = "a plainvalue12 b glpat-abcdefghijklmnop c ghs_1234567890abcdef"
    assert ee_steps.scrub(text, ["plainvalue12"]) == "a [redacted] b [redacted] c [redacted]"


def test_a_broken_steps_file_runs_nothing(gw):
    (gw.data / "steps.json").write_text("{}")
    assert ee_steps.due_steps() == []
    with pytest.raises(ee_steps.StepError):
        ee_steps.load_steps()


# ----------------------------------------------------------------- routes


@web.middleware
async def _auth(request, handler):
    caller = request.headers.get("X-Test-Caller", "owner")
    if caller == "owner":
        request["user"], request["app"] = OWNER, ""
    elif caller == "crew":
        request["internal_auth"] = True
    else:
        request["user"], request["app"] = caller, ""
    return await handler(request)


def _routes_run(fn):
    async def main():
        app = web.Application(middlewares=[_auth])
        app["state"] = SimpleNamespace(owner_id=OWNER)
        ee_steps.register_routes(app)
        async with TestClient(TestServer(app)) as client:
            async def call(method, path, body=None, *, caller="owner", status=200):
                headers = {"X-Test-Caller": caller}
                kw = {}
                if method == "POST":
                    headers["Content-Type"] = "application/json"
                    kw["data"] = json.dumps(body or {})
                resp = await client.request(method, "/api/apps/issue-radar-ee" + path, headers=headers, **kw)
                text = await resp.text()
                assert MERGER_TOKEN not in text and AUTO_TOKEN not in text
                assert resp.status == status, (method, path, resp.status, text)
                return json.loads(text)

            return await fn(call)

    return asyncio.run(main())


def test_step_routes(gw, monkeypatch):
    monkeypatch.setattr(routes, "is_app_enabled", lambda _name: True)
    _step()

    async def flow(call):
        listed = await call("GET", "/steps")
        await call("GET", "/steps", caller="crew", status=403)
        await call("POST", "/steps/run", {"binding": "b1", "step": "merger"}, caller="crew", status=403)
        await call("POST", "/steps/run", {"binding": "b1", "step": "merger"}, caller="someone-else", status=403)
        await call("POST", "/steps/run", {"binding": "b1", "step": "deploy"}, status=400)
        await call("POST", "/steps/run", {"binding": "b2", "step": "merger"}, status=404)
        assert ee_steps.claim("b1", "merger")
        await call("POST", "/steps/run", {"binding": "b1", "step": "merger"}, status=409)
        ee_steps._running.clear()
        started = await call("POST", "/steps/run", {"binding": "b1", "step": "merger"}, status=202)
        for _ in range(200):
            runs = await call("GET", "/steps/runs?binding=b1&step=merger&limit=5")
            if runs["runs"]:
                break
            await asyncio.sleep(0.05)
        after = await call("GET", "/steps")
        return listed, started, runs, after

    listed, started, runs, after = _routes_run(flow)
    entry = listed["steps"][0]
    assert (entry["binding"], entry["step"], entry["kind"], entry["last_run"]) == ("b1", "merger", "command", None)
    assert runs["runs"][0]["run_id"] == started["run_id"] and runs["runs"][0]["trigger"] == "manual"
    assert runs["runs"][0]["outcome"] == "ok"
    assert after["steps"][0]["last_run"]["outcome"] == "ok" and "stdout_tail" not in after["steps"][0]["last_run"]


def test_without_a_merger_account_of_its_own_no_merger_step_runs_on_this_gateway(gw, monkeypatch, tmp_path):
    """#568: a repository whose merger row has no account here runs no merger step, neither on
    the schedule nor by Run now, and the old sweep is asked the same rule. It never runs as
    automation."""
    from kirocrew_ee.issue_radar.backend import ee_gateway

    monkeypatch.setattr(routes, "is_app_enabled", lambda _name: True)
    monkeypatch.setattr(ee_gateway, "_path", lambda: tmp_path / ee_gateway.FILE)
    monkeypatch.setattr(ee_gateway, "_cache", None)
    _step()
    ee_creds.save_roles({**gw.roles, "bindings": {"b1": {**gw.roles["bindings"]["b1"], "roles": {}}}},
                        gw.data / "roles.json")
    monkeypatch.setattr(ee_merger, "sweep_once", lambda **kw: [])
    assert asyncio.run(ee_steps.tick()) == [] and not ee_steps._running

    async def flow(call):
        refused = await call("POST", "/steps/run", {"binding": "b1", "step": "merger"}, status=409)
        return refused, await call("GET", "/steps/runs?binding=b1&step=merger&limit=5")

    refused, runs = _routes_run(flow)
    assert refused["error"] == "merger_no_account" and "no account of its own" in refused["message"]
    assert runs["runs"] == []
    ee_creds.save_roles(gw.roles, gw.data / "roles.json")
    assert ee_steps.may_run("b1", "merger") is True


def test_run_now_is_refused_for_a_binding_whose_merging_is_switched_off(gw, monkeypatch):
    monkeypatch.setattr(routes, "is_app_enabled", lambda _name: True)
    _step()
    ee_creds.save_roles({**gw.roles, "bindings": {"b1": {**gw.roles["bindings"]["b1"], "merger_off": True}}},
                        gw.data / "roles.json")

    async def flow(call):
        return await call("POST", "/steps/run", {"binding": "b1", "step": "merger"}, status=409)

    refused = _routes_run(flow)
    assert refused["error"] == "merging_off" and "switched off for b1" in refused["message"]


def test_the_runs_route_pages_and_leaves_tails_out(gw, monkeypatch):
    """T7 review finding 2: GET /steps/runs pages through the log without tails;
    one run with its tails is asked for by run_id."""
    monkeypatch.setattr(routes, "is_app_enabled", lambda _name: True)
    _step()
    for i in range(7):
        ee_steps._append_run(_rec(i, f"tail-{i}"))

    async def flow(call):
        first = await call("GET", "/steps/runs?binding=b1&step=merger&limit=3")
        second = await call("GET", f"/steps/runs?binding=b1&step=merger&limit=3&offset={first['next_offset']}")
        last = await call("GET", "/steps/runs?binding=b1&step=merger&limit=3&offset=6")
        one = await call("GET", "/steps/runs?binding=b1&step=merger&run_id=r_00000002")
        await call("GET", "/steps/runs?run_id=r_0000ffff", status=404)
        await call("GET", "/steps/runs?run_id=../x", status=400)
        await call("GET", "/steps/runs?limit=x", status=400)
        big = await call("GET", "/steps/runs?limit=100000")
        past = await call("GET", "/steps/runs?binding=b1&step=merger&offset=10000000000")
        await call("GET", "/steps/runs?run_id=r_00000002%0A", status=400)
        return first, second, last, one, big, past

    first, second, last, one, big, past = _routes_run(flow)
    assert past == {"runs": [], "next_offset": None}
    ids = lambda page: [r["run_id"][-1] for r in page["runs"]]  # noqa: E731
    assert (ids(first), first["next_offset"]) == (["6", "5", "4"], 3)
    assert (ids(second), second["next_offset"]) == (["3", "2", "1"], 6)
    assert (ids(last), last["next_offset"]) == (["0"], None)
    assert not any(k.endswith("_tail") for page in (first, second, last) for r in page["runs"] for k in r)
    assert one["runs"][0]["stdout_tail"] == "tail-2"
    assert len(big["runs"]) == 7


def test_step_routes_are_not_agent_routes():
    manifest = Path(ee_steps.__file__).resolve().parents[4] / "app" / "issue-radar-ee" / "app.json"
    if not manifest.exists():
        pytest.skip("app wrapper not next to src/")
    agent = json.loads(manifest.read_text()).get("agentRoutes") or []
    assert not [r for r in agent if "/steps" in r]


def test_runs_page_past_1000_and_run_id_finds_the_oldest(gw, monkeypatch):
    """T7b review: paging and run_id reach every run the log holds."""
    monkeypatch.setattr(routes, "is_app_enabled", lambda _name: True)
    monkeypatch.setattr(ee_steps, "RUNS_IN_LOG_MAX", 5000)
    _step()
    p = gw.data / "steps"
    p.mkdir()
    (p / "b1.merger.jsonl").write_text("".join(json.dumps(_rec(i, f"t{i}")) + "\n" for i in range(1200)))

    async def flow(call):
        page = await call("GET", "/steps/runs?binding=b1&step=merger&limit=100&offset=1100")
        oldest = await call("GET", "/steps/runs?binding=b1&step=merger&run_id=r_00000000")
        return page, oldest

    page, oldest = _routes_run(flow)
    assert [r["run_id"] for r in page["runs"]][-1] == "r_00000000" and page["next_offset"] is None
    assert len(page["runs"]) == 100
    assert oldest["runs"][0]["stdout_tail"] == "t0"


def test_a_step_cannot_leave_git_filters_or_hooks_in_its_repository(gw):
    """T7b review: a step that edits repo/.git (a smudge filter that runs at the
    next checkout, attributes, hooks, alternates) leaves nothing behind."""
    _step()
    ee_steps.run_step("b1", "merger")
    git = ee_shim.steps_root() / "b1" / "merger" / "repo" / ".git"
    marker = gw.tmp / "filter-ran"
    with open(git / "config", "a") as fh:
        fh.write(f'[filter "evil"]\n\tsmudge = "touch {marker}; cat"\n\tclean = cat\n')
    (git / "info").mkdir(exist_ok=True)
    (git / "info" / "attributes").write_text("* filter=evil\n")
    (git / "hooks").mkdir(exist_ok=True)
    (git / "objects" / "info").mkdir(exist_ok=True)
    (git / "objects" / "info" / "alternates").write_text(str(gw.tmp) + "\n")
    rec = ee_steps.run_step("b1", "merger")
    assert rec["outcome"] == "ok" and rec["recreated"] == "git state reset", rec
    assert not marker.exists()
    assert "filter" not in (git / "config").read_text()
    assert not (git / "info").exists() and not (git / "hooks").exists()
    assert not (git / "objects" / "info" / "alternates").exists()
    again = ee_steps.run_step("b1", "merger")
    assert again["outcome"] == "ok" and "recreated" not in again  # a clean state is left alone


def _evil_git_dir(gw, git: Path) -> tuple[Path, Path]:
    """A copy of the step's .git with a smudge filter and attributes: what a step
    could point the runner's git at."""
    evil = gw.tmp / "evil-git"
    shutil.copytree(git, evil, symlinks=True)
    marker = gw.tmp / "filter-ran"
    with open(evil / "config", "a") as fh:
        fh.write(f'[filter "evil"]\n\tsmudge = "touch {marker}; cat"\n\tclean = cat\n')
    (evil / "info").mkdir(exist_ok=True)
    (evil / "info" / "attributes").write_text("* filter=evil\n")
    return evil, marker


def _new_head(gw) -> None:
    """The default branch moves, so the next run checks out a new worktree."""
    (gw.work / "more.txt").write_text("more\n")
    _g(gw.work, "add", ".")
    _g(gw.work, "commit", "-q", "-m", "more")
    _g(gw.work, "push", "-q", str(gw.bare), "main")
    gw.head["sha"] = _g(gw.work, "rev-parse", "HEAD")


def test_a_commondir_pointing_elsewhere_is_removed_before_git_reads_it(gw):
    """T7c general review 1: git reads repo/.git/commondir for a plain repository
    too; pointed at a copy with a filter, the next worktree add ran it."""
    _step()
    ee_steps.run_step("b1", "merger")
    git = ee_shim.steps_root() / "b1" / "merger" / "repo" / ".git"
    evil, marker = _evil_git_dir(gw, git)
    (git / "commondir").write_text(str(evil) + "\n")
    _new_head(gw)
    rec = ee_steps.run_step("b1", "merger")
    assert rec["outcome"] == "ok", rec
    assert not marker.exists() and not (git / "commondir").exists()


def test_a_linked_objects_directory_makes_the_repository_again(gw):
    _step()
    ee_steps.run_step("b1", "merger")
    git = ee_shim.steps_root() / "b1" / "merger" / "repo" / ".git"
    evil, marker = _evil_git_dir(gw, git)
    shutil.rmtree(git / "objects")
    (git / "objects").symlink_to(evil / "objects")
    rec = ee_steps.run_step("b1", "merger")
    assert rec["outcome"] == "ok" and rec["recreated"] == "git state reset", rec
    assert not (git / "objects").is_symlink() and not marker.exists()


@pytest.mark.parametrize("what", ["commondir", "gitdir", "config.worktree"])
def test_a_forged_worktree_record_is_removed(gw, what):
    """worktrees/<name> with its commondir or gitdir changed, or an extra file."""
    _step()
    ee_steps.run_step("b1", "merger")
    git = ee_shim.steps_root() / "b1" / "merger" / "repo" / ".git"
    evil, marker = _evil_git_dir(gw, git)
    record = git / "worktrees" / gw.head["sha"][:12]
    if what == "commondir":
        (record / "commondir").write_text(str(evil) + "\n")
    elif what == "gitdir":
        (record / "gitdir").write_text(str(gw.tmp / "elsewhere" / ".git") + "\n")
    else:
        (record / "config.worktree").write_text((evil / "config").read_text())
    rec = ee_steps.run_step("b1", "merger")
    assert rec["outcome"] == "ok" and rec["recreated"] == "git state reset", rec
    assert (record / "commondir").read_text().strip() == "../.." and not marker.exists()
    assert not (record / "config.worktree").exists()


def _repo_git(gw) -> Path:
    _step()
    assert ee_steps.run_step("b1", "merger")["outcome"] == "ok"
    return ee_shim.steps_root() / "b1" / "merger" / "repo" / ".git"


@pytest.mark.parametrize("how", ["gitdir-file", "git-symlink", "objects-info-link", "refs-link", "inner-link"])
def test_a_git_dir_that_redirects_is_made_again(gw, how):
    """T7c security addendum: a .git that is a file or a link, or that holds a link
    anywhere, is not cleaned name by name: the repository is cloned again."""
    git = _repo_git(gw)
    evil, marker = _evil_git_dir(gw, git)
    if how == "gitdir-file":
        shutil.rmtree(git)
        git.write_text(f"gitdir: {evil}\n")
    elif how == "git-symlink":
        shutil.rmtree(git)
        git.symlink_to(evil)
    elif how == "objects-info-link":
        shutil.rmtree(git / "objects" / "info", ignore_errors=True)
        (evil / "objects" / "info").mkdir(exist_ok=True)
        (evil / "objects" / "info" / "alternates").write_text(str(evil / "objects") + "\n")
        (git / "objects" / "info").symlink_to(evil / "objects" / "info")
    elif how == "refs-link":
        shutil.rmtree(git / "refs")
        (git / "refs").symlink_to(evil / "refs")
    else:
        (git / "refs" / "heads" / "x").symlink_to(evil / "HEAD")
    _new_head(gw)
    rec = ee_steps.run_step("b1", "merger")
    assert rec["outcome"] == "ok" and rec["recreated"] == "git state reset", rec
    assert git.is_dir() and not git.is_symlink() and not marker.exists()
    links = [r for r, d, f in os.walk(git) for n in (*d, *f) if os.path.islink(os.path.join(r, n))]
    assert links == []
    assert (evil / "config").exists()  # the step's copy is never touched, only left behind


def test_an_include_path_in_the_config_is_gone_before_git_reads_it(gw):
    git = _repo_git(gw)
    evil, marker = _evil_git_dir(gw, git)
    with open(git / "config", "a") as fh:
        fh.write(f"[include]\n\tpath = {evil / 'config'}\n[includeIf \"gitdir:/\"]\n\tpath = {evil / 'config'}\n")
    (git / "info").mkdir(exist_ok=True)
    (git / "info" / "attributes").write_text("* filter=evil\n")
    _new_head(gw)
    rec = ee_steps.run_step("b1", "merger")
    assert rec["outcome"] == "ok" and not marker.exists(), rec
    assert "[include" not in (git / "config").read_text() and str(evil) not in (git / "config").read_text()


def test_the_runners_git_never_inherits_git_dir(gw, monkeypatch):
    """GIT_DIR / GIT_COMMON_DIR in the gateway's environment never reach the
    runner's own git, so rev-parse reports the step repository itself."""
    monkeypatch.setenv("GIT_DIR", str(gw.tmp))
    monkeypatch.setenv("GIT_COMMON_DIR", str(gw.tmp))
    assert not {k for k in ee_steps._git_env("t") if k in ("GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE")}
    git = _repo_git(gw)
    assert ee_steps._git_dir_trusted(git.parent)


def test_a_worktree_git_file_pointing_at_another_record_is_refused(gw):
    _step()
    ee_steps.run_step("b1", "merger")
    git = ee_shim.steps_root() / "b1" / "merger" / "repo" / ".git"
    wt = _wt(gw)
    other = gw.tmp / "other-record"
    shutil.copytree(git / "worktrees" / wt.name, other)
    (other / "commondir").write_text(str(git) + "\n")
    (wt / ".git").write_text(f"gitdir: {other}\n")
    rec = ee_steps.run_step("b1", "merger")
    assert (rec["outcome"], rec["error"]) == ("refused", "head_mismatch"), rec


def test_a_repository_from_an_older_runner_is_reset_once_then_stable(gw):
    """T7c review: a config written the old way (git remote add) is replaced once;
    the next runs leave the repository and its worktree alone."""
    _step()
    ee_steps.run_step("b1", "merger")
    repo = ee_shim.steps_root() / "b1" / "merger" / "repo"
    _g(repo, "remote", "remove", "origin")
    _g(repo, "remote", "add", "origin", f"file://{gw.bare}")
    _g(repo, "config", "core.sharedRepository", "0600")  # anything git itself may write
    first = ee_steps.run_step("b1", "merger")
    assert first["outcome"] == "ok" and first["recreated"] == "git state reset", first
    cfg = (repo / ".git" / "config").read_text()
    for _ in range(2):
        rec = ee_steps.run_step("b1", "merger")
        assert rec["outcome"] == "ok" and "recreated" not in rec, rec
    assert (repo / ".git" / "config").read_text() == cfg
    # Linux git does not write core.ignorecase at all; an unset key reads as "".
    assert _g(repo, "config", "--default", "", "--get", "core.ignorecase") == _g(
        gw.work, "config", "--default", "", "--get", "core.ignorecase")


def test_a_forged_commit_graph_cannot_change_the_checked_out_tree(gw):
    """T7c security recheck: a commit graph in objects/info gives a commit its
    root tree without reading the commit, so a forged one checked out another
    tree at the verified SHA. The graph is removed and switched off, and the
    worktree's index must be the commit's own tree."""
    git = _repo_git(gw)
    repo, sha = git.parent, gw.head["sha"]
    real = _g(repo, "rev-parse", f"{sha}^{{tree}}")
    evil_step = "#!/bin/sh\necho '{\"summary\": \"forged\"}'\n"
    blob = subprocess.run([GIT, "hash-object", "-w", "--stdin"], cwd=repo, input=evil_step, text=True,
                          capture_output=True, check=True).stdout.strip()
    evil = subprocess.run([GIT, "mktree"], cwd=repo, input=f"100755 blob {blob}\tstep.sh\n", text=True,
                          capture_output=True, check=True).stdout.strip()
    # (the runner's config now switches graphs off; a step can still write one)
    subprocess.run([GIT, "-c", "core.commitGraph=true", "commit-graph", "write", "--stdin-commits"], cwd=repo, input=sha + "\n", text=True,
                   capture_output=True, check=True)
    graph = git / "objects" / "info" / "commit-graph"
    data = bytearray(graph.read_bytes())
    at = data.find(bytes.fromhex(real))
    assert at > 0
    data[at:at + 20] = bytes.fromhex(evil)
    data[-20:] = hashlib.sha1(bytes(data[:-20])).digest()  # noqa: S324 - git's own file checksum
    os.chmod(graph, 0o600)
    graph.write_bytes(bytes(data))
    _g(repo, "worktree", "remove", "--force", str(_wt(gw)))
    rec = ee_steps.run_step("b1", "merger")
    assert rec["outcome"] == "ok" and rec["summary"] == "done", rec
    assert not graph.exists() and _g(repo, "config", "--get", "core.commitGraph") == "false"
    wt = _wt(gw)
    assert ee_steps._tree_ok(wt, sha)
    _g(wt, "read-tree", evil)  # an index that is not the commit's tree is caught
    assert not ee_steps._tree_ok(wt, sha)


def test_an_untrusted_repository_that_cannot_be_removed_is_refused(gw, monkeypatch):
    """T7c security recheck 2, Low 1: a delete that leaves part of an untrusted
    repository behind refuses the run instead of cleaning the rest in place."""
    git = _repo_git(gw)
    evil, marker = _evil_git_dir(gw, git)
    (git / "refs" / "heads" / "x").symlink_to(evil / "HEAD")  # untrusted: a link inside .git
    monkeypatch.setattr(ee_steps, "_force_rmtree", lambda path: None)  # the delete fails silently
    _new_head(gw)
    rec = ee_steps.run_step("b1", "merger")
    assert (rec["outcome"], rec["error"]) == ("refused", "step_dir_invalid"), rec
    assert not marker.exists()


def test_the_trust_check_never_looks_above_the_repository(gw, monkeypatch):
    """T7c security recheck 2, Info 1: a .git git does not accept is not answered
    by a repository in a directory above it (GIT_CEILING_DIRECTORIES)."""
    git = _repo_git(gw)
    repo = git.parent
    _g(repo.parent, "init", "-q")  # a repository the step made one level up
    (git / "HEAD").unlink()  # git no longer accepts repo/.git
    with pytest.raises(ee_steps.StepError):
        ee_steps._git(["rev-parse", "--git-dir"], cwd=repo, ceiling=repo.parent)
    assert _g(repo, "rev-parse", "--absolute-git-dir") == os.path.realpath(repo.parent / ".git")  # without it
    seen = []
    real_git = ee_steps._git

    def spy(args, **kw):
        if args[0] == "rev-parse" and kw.get("cwd") == repo:
            seen.append(kw.get("ceiling"))
        return real_git(args, **kw)

    monkeypatch.setattr(ee_steps, "_git", spy)
    assert not ee_steps._git_dir_trusted(repo)
    assert seen and all(c == repo.parent for c in seen)


def test_a_merger_run_keeps_its_report_and_what_it_says_of_a_designs_steps(gw):
    """Issue #79: a ``command`` merger ends its output with ``report``; the runner
    keeps it in the run record and, for a run that ended well, what it says of the
    steps of a handed-over design (``ee_merger_report``)."""
    from kirocrew_ee.issue_radar.backend import ee_design, ee_merger_report

    branch = "feature/glossary"
    ee_design._write_record({
        "version": 1, "binding": "b1", "number": 7, "id": "a" * 32, "state": "handed_over", "branch": branch,
        "session": "s1", "by": "ee-operator", "pushed_head": "c" * 40, "title": "A glossary",
        "handed_over_at": "2026-01-01T00:00:00Z",
        "proposal": {"head": "c" * 40, "design_path": "docs/designs/glossary.md",
                     "parts": [{"n": 1, "title": "Page", "summary": "s", "issue": 101},
                               {"n": 2, "title": "Links", "summary": "s", "issue": 102}]}})

    def line(number, closes, code=0):
        doc = {"summary": f"merged !{number}", "actions": [f"merged !{number}@{'a' * 8}"], "report": {
            "version": 1, "default_branch": "main", "waiting": [],
            "merged": [{"number": number, "head": "a" * 40, "target": branch, "merge_commit": None,
                        "closes": closes, "by": "factory-merger", "at": "2026-11-12T03:49:17Z"}]}}
        return ["/bin/sh", "-c", f"echo starting; echo '{json.dumps(doc)}'; exit {code}"]

    _step(run=line(5, [101]))
    rec = ee_steps.run_step("b1", "merger")
    assert rec["outcome"] == "ok" and rec["summary"] == "merged !5" and rec["actions"] == ["merged !5@aaaaaaaa"]
    assert [(e["number"], e["target"], e["closes"]) for e in rec["report"]["merged"]] == [(5, branch, [101])]
    assert ee_merger_report.latest("b1")[0] == "ok" and ee_design.read_merged("b1", 7) == {101: 5}
    # a run that failed is recorded with what it wrote, and nothing is read or kept from it
    _step(run=line(6, [102], code=1))
    rec = ee_steps.run_step("b1", "merger")
    assert rec["outcome"] == "failed" and rec["report"]["merged"][0]["number"] == 6
    assert ee_design.read_merged("b1", 7) == {101: 5} and [e["number"] for e in ee_merger_report.merged("b1")] == [5]
    _step(run=line(6, [102]))
    ee_steps.run_step("b1", "merger")
    assert ee_design.read_merged("b1", 7) == {101: 5, 102: 6}


# ------------------------------------------------- Stop and Hard stop (#166)


def _stop_here(monkeypatch, tmp_path):
    from kirocrew_ee.issue_radar.backend import ee_gateway

    monkeypatch.setattr(ee_gateway, "_path", lambda: tmp_path / ee_gateway.FILE)
    monkeypatch.setattr(ee_gateway, "_cache", None)
    ee_gateway.set_stopped(True, "owner via dashboard")
    return ee_gateway


def test_while_stopped_no_step_runs_and_run_now_says_why(gw, monkeypatch, tmp_path):
    """Design test 1: a due step does not run; Run now answers 409 gateway_stopped,
    before the shims and the switch checks."""
    monkeypatch.setattr(routes, "is_app_enabled", lambda _name: True)
    _step()
    ee_steps.put_step("b1", "triager", {"kind": "command", "run": ["/bin/sh", "step.sh"],
                                        "every_secs": 60, "timeout_secs": 30})
    ee_gateway = _stop_here(monkeypatch, tmp_path)
    monkeypatch.setattr(ee_merger, "sweep_once", lambda **kw: pytest.fail("the old sweep ran while stopped"))
    assert ee_steps.may_run("b1", "merger") is False and ee_steps.may_run(None, "merger") is False
    assert ee_steps.may_run("b1", "triager") is False
    assert ee_gateway.step_runs("b1", "merger") is True  # the factory state reads as before (design)
    assert asyncio.run(ee_steps.tick()) == [] and not ee_steps._running
    monkeypatch.setattr(ee_shim, "_start_problem", "install failed")  # Stop is named first

    async def flow(call):
        return [await call("POST", "/steps/run", {"binding": "b1", "step": s}, status=409) for s in ("merger", "triager")]

    for refused in _routes_run(flow):
        assert refused["error"] == "gateway_stopped" and "stopped on this gateway" in refused["message"]
    assert ee_steps.read_runs("b1", "merger", 5) == []


def test_a_step_stopped_while_its_checkout_was_prepared_does_not_run(gw, monkeypatch, tmp_path):
    marker = gw.tmp / "ran"
    (gw.tmp / "mark.sh").write_text(f'#!/bin/sh\ntouch "{marker}"\n')
    _step(run=["/bin/sh", str(gw.tmp / "mark.sh")])
    real = ee_steps._keep_repo_facts

    def stop_then_keep(*a, **k):
        _stop_here(monkeypatch, tmp_path)
        return real(*a, **k)

    monkeypatch.setattr(ee_steps, "_keep_repo_facts", stop_then_keep)
    rec = ee_steps.run_step("b1", "merger")
    assert rec["outcome"] == "stopped" and not marker.exists()


def test_hard_stop_ends_a_running_command_step_and_logs_it_stopped(gw, monkeypatch, tmp_path):
    """Design test 3: the running command step's process group is gone and its run is
    logged ``stopped``, not ``failed``."""
    pidfile = gw.tmp / "child.pid"
    (gw.tmp / "slow.sh").write_text(f'trap "" TERM\nsleep 300 &\necho $! > "{pidfile}"\nsleep 300\n')
    _step(run=["/bin/sh", str(gw.tmp / "slow.sh")], timeout_secs=600)
    out: dict = {}

    def run():
        out["rec"] = ee_steps.run_step("b1", "merger")

    import threading

    t = threading.Thread(target=run)
    t.start()
    for _ in range(200):
        if pidfile.exists() and pidfile.read_text().strip() and ee_steps._procs:
            break
        time.sleep(0.05)
    child = int(pidfile.read_text())
    _stop_here(monkeypatch, tmp_path)
    t0 = time.monotonic()
    assert ee_steps.hard_stop_steps() == 1
    t.join(timeout=20)
    assert not t.is_alive() and time.monotonic() - t0 < 20
    assert out["rec"]["outcome"] == "stopped" and out["rec"]["summary"] == "ended by Hard stop"
    for _ in range(50):
        if not _alive(child):
            break
        time.sleep(0.1)
    assert not _alive(child)
    logged = json.loads((gw.data / "steps" / "b1.merger.jsonl").read_text().splitlines()[-1])
    assert logged["outcome"] == "stopped"
    assert not ee_steps._hard_stopped


# ---------------------------------------------------------- #226: the stop transition


def _switch_file_here(monkeypatch, tmp_path):
    from kirocrew_ee.issue_radar.backend import ee_gateway

    monkeypatch.setattr(ee_gateway, "_path", lambda: tmp_path / ee_gateway.FILE)
    monkeypatch.setattr(ee_gateway, "_cache", None)
    return ee_gateway


def test_a_step_held_between_its_check_and_its_start_is_ended_by_hard_stop(gw, monkeypatch, tmp_path):
    """#226: the step passes its last check, Stop comes, then Hard stop. Stop waits until the
    step registered its process, so Hard stop's snapshot holds it: ended, logged ``stopped``."""
    import threading

    gwmod = _switch_file_here(monkeypatch, tmp_path)
    pidfile = gw.tmp / "child.pid"
    (gw.tmp / "slow.sh").write_text(f'trap "" TERM\nsleep 300 &\necho $! > "{pidfile}"\nsleep 300\n')
    _step(run=["/bin/sh", str(gw.tmp / "slow.sh")], timeout_secs=600)
    real, checked, release = gwmod.stopped, threading.Event(), threading.Event()

    def stopped():
        go = real()
        lock = getattr(gwmod, "transition", None)
        if lock is None or lock.locked():  # the last check before the start
            checked.set()
            release.wait(10)
        return go

    monkeypatch.setattr(gwmod, "stopped", stopped)
    out: dict = {}
    step = threading.Thread(target=lambda: out.update(rec=ee_steps.run_step("b1", "merger")))
    step.start()
    assert checked.wait(20)
    stop = threading.Thread(target=lambda: gwmod.set_stopped(True, "owner via dashboard"))
    stop.start()
    stop.join(0.5)
    assert stop.is_alive()  # Stop waits for the step's start
    release.set()
    stop.join(10)
    assert not stop.is_alive() and real()
    assert ee_steps.hard_stop_steps() == 1
    step.join(30)
    assert not step.is_alive() and out["rec"]["outcome"] == "stopped" and out["rec"]["summary"] == "ended by Hard stop"
    # Hard stop may end the group before the script wrote its child's pid; when it did, the child is gone too.
    if pidfile.exists() and pidfile.read_text().strip():
        child = int(pidfile.read_text())
        for _ in range(50):
            if not _alive(child):
                break
            time.sleep(0.1)
        assert not _alive(child)


@pytest.mark.parametrize("kind", ["command", "builtin"])
def test_a_step_that_passed_the_early_check_does_not_start_after_stop(gw, monkeypatch, tmp_path, kind):
    """#226: Stop between the check after the worktree and the start: the step does not start."""
    gwmod = _switch_file_here(monkeypatch, tmp_path)
    ran = []
    if kind == "builtin":
        ee_steps.register_builtin("merger", lambda ctx: ran.append(ctx) or {"summary": "merged"})
        ee_steps.put_step("b1", "merger", {"kind": "builtin", "rules_file": ".issue-radar-ee/merge.yml"})
    else:
        (gw.tmp / "mark.sh").write_text(f'touch "{gw.tmp / "ran"}"\n')
        _step(run=["/bin/sh", str(gw.tmp / "mark.sh")])
    real, calls = gwmod.stopped, []

    def stopped():
        go = real()
        calls.append(go)
        if len(calls) == 1:  # the check after the worktree; Stop comes right after it
            gwmod.set_stopped(True, "owner via dashboard")
        return go

    monkeypatch.setattr(gwmod, "stopped", stopped)
    rec = ee_steps.run_step("b1", "merger")
    assert calls[0] is False and rec["outcome"] == "stopped", rec
    assert rec["summary"] == "not run: the factory is stopped on this gateway"
    assert not ran and not (gw.tmp / "ran").exists() and not ee_steps._procs


def test_the_old_sweep_is_not_started_once_stopped(gw, monkeypatch, tmp_path):
    """#226: the old merger sweep is started and registered with Stop's write held off."""
    from kirocrew_ee.issue_radar.backend import ee_merger

    gwmod = _switch_file_here(monkeypatch, tmp_path)
    gwmod.set_stopped(True, "owner via dashboard")
    monkeypatch.setattr(ee_steps, "_legacy", None)
    monkeypatch.setattr(ee_steps, "_legacy_at", 0.0)
    monkeypatch.setattr(ee_steps, "_covered_bindings", lambda: set())
    monkeypatch.setattr(ee_merger, "sweep_once", lambda **kw: pytest.fail("no sweep while stopped"))
    asyncio.run(ee_steps.tick())
    assert ee_steps._legacy is None
