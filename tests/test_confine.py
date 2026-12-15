"""review/confine.py: the agent's profile and environment, the secret scan, failing closed."""

from __future__ import annotations

import base64
import io
import json
import os
import shlex
import subprocess
import sys
import threading

import pytest

import confine

WS = "/tmp/factory-review-x"


def test_agent_profile_has_read_tools_only():
    c = confine.agent_config(WS)
    assert c["name"] == "factory-review"
    # No `code`: it can edit files, so a diff could talk the agent into rewriting its profile.
    assert c["tools"] == c["allowedTools"] == ["read", "grep", "glob", "subagent"]
    assert not {"shell", "execute_bash", "write", "fs_write", "web_fetch", "use_aws", "code", "*",
                "@builtin"} & set(c["tools"])
    # review.sh trusts exactly the profile's tools, no more.
    with open(os.path.join(os.path.dirname(confine.__file__), "review.sh"), encoding="utf-8") as fh:
        assert "--trust-tools=" + ",".join(confine.TOOLS) + " " in fh.read()
    assert c["includeMcpJson"] is False and c["mcpServers"] == {} and c["resources"] == []
    for tool in ("read", "grep", "glob"):
        ts = c["toolsSettings"][tool]
        assert ts["allowedPaths"] == [f"{WS}/repo/**", f"{WS}/inputs/**"]
        for p in (f"{WS}/home/**", f"{WS}/bin/**", "/proc/**", "/etc/**", "/root/**", "/builds/**"):
            assert p in ts["deniedPaths"]
        # a denied path wins over an allowed one: none may cover the two copies
        assert not any(d.rstrip("*").rstrip("/") in (WS, "/tmp", "") for d in ts["deniedPaths"])
    assert c["toolsSettings"]["subagent"] == {"availableAgents": ["factory-review"],
                                              "trustedAgents": ["factory-review"]}


def test_agent_env_holds_no_ci_credential():
    env = {"KIRO_API_KEY": "ksk-123456789", "KIRO_HEADLESS_WORKFLOW_TIMEOUT_SECS": "60",
           "CI_JOB_TOKEN": "glcbt-123456789", "FACTORY_READ_TOKEN": "glpat-123456789",
           "GITHUB_TOKEN": "ghs_123456789", "PATH": "/evil", "HOME": "/root", "LD_PRELOAD": "/x.so"}
    e = confine.agent_env(env, WS, with_key=True)
    assert e["KIRO_API_KEY"] == "ksk-123456789" and e["HOME"] == f"{WS}/home"
    assert e["PATH"].startswith(f"{WS}/bin:") and "/evil" not in e["PATH"]
    assert not {"CI_JOB_TOKEN", "FACTORY_READ_TOKEN", "GITHUB_TOKEN", "LD_PRELOAD"} & set(e)
    assert set(e) - {"KIRO_API_KEY", "KIRO_HEADLESS_WORKFLOW_TIMEOUT_SECS"} == {
        "PATH", "HOME", "USER", "LOGNAME", "LANG", "TERM", "NO_COLOR", "TMPDIR"}
    assert "KIRO_API_KEY" not in confine.agent_env(env, WS, with_key=False)


def test_lock_targets_are_the_jobs_own_dirs(tmp_path):
    proj = tmp_path / "builds" / "g" / "p"
    proj.mkdir(parents=True)
    env = {"CI_PROJECT_DIR": str(proj), "GITHUB_EVENT_PATH": str(tmp_path / "w" / "_temp" / "e.json"),
           "RUNNER_TEMP": "/tmp", "GITHUB_WORKSPACE": "/"}
    t = confine.lock_targets(env, "/root")
    assert os.path.realpath(proj) in t and os.path.realpath(str(proj) + ".tmp") in t
    assert os.path.realpath(tmp_path / "w" / "_temp") in t and "/root" in t
    assert "/" not in t and "/tmp" not in t


def test_needles_find_raw_and_base64_encoded_values():
    v = "glpat-AbCdEf0123456789xyz"
    ns = confine.needles({"FACTORY_READ_TOKEN": v, "CI_COMMIT_REF_NAME": "main", "SHORT_TOKEN": "x"})
    assert set(ns) == {"FACTORY_READ_TOKEN"}
    for pre in (b"", b"a", b"ab", b"x-access-token:"):
        for post in (b"", b"q", b"qq"):
            blob = base64.b64encode(pre + v.encode() + post)
            assert any(n in blob for n in ns["FACTORY_READ_TOKEN"]), (pre, post)


def test_scan_reports_paths_not_values_and_skips_fifos_and_symlinks(tmp_path):
    v = "s3cr3t-value-0123456789"
    ns = confine.needles({"SOME_SECRET": v})
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "plain.txt").write_text(f"token={v}\n")
    (tmp_path / "a" / "b64.txt").write_text("Authorization: basic "
                                             + base64.b64encode(f"x:{v}".encode()).decode())
    (tmp_path / "a" / "clean.txt").write_text("nothing\n")
    os.mkfifo(tmp_path / "a" / "pipe")  # must not block the scan
    (tmp_path / "outside").mkdir()
    (tmp_path / "outside" / "leak.txt").write_text(v)
    os.symlink(tmp_path / "outside", tmp_path / "a" / "link")  # not followed
    (tmp_path / "a" / "skipme").mkdir()
    (tmp_path / "a" / "skipme" / "leak.txt").write_text(v)
    res: list = []
    th = threading.Thread(target=lambda: res.append(confine.scan_files(
        [str(tmp_path / "a")], ns, skip=[str(tmp_path / "a" / "skipme")])))
    th.start()
    th.join(20)
    assert res, "the scan blocked"
    found, n = res[0]
    assert sorted(os.path.basename(p) for p, _ in found) == ["b64.txt", "plain.txt"]
    assert {name for _, name in found} == {"SOME_SECRET"} and n == 3
    assert all(v not in p for p, _ in found)


def test_the_runner_short_token_in_the_hostname_is_not_a_leak_but_a_secret_still_is(tmp_path):
    """#61: on a runner whose short token is lowercase, the docker executor's hostname holds it
    (runner-<short token>-project-...), so /etc/hostname and /etc/hosts did. It is public; a
    real credential in the same files still fails the scan."""
    short, key = "yz3tps-j3", "ksk-abcdef1234567890"
    env = {"CI_RUNNER_SHORT_TOKEN": short, "KIRO_API_KEY": key}
    ns = confine.needles(env)
    assert set(ns) == {"KIRO_API_KEY"}
    etc = tmp_path / "etc"
    etc.mkdir()
    (etc / "hostname").write_text(f"runner-{short}-project-186292-concurrent-0\n")
    (etc / "hosts").write_text(f"172.17.0.3\trunner-{short}-project-186292-concurrent-0\n")
    assert confine.scan_files([str(etc)], ns, skip=[]) == ([], 2)
    (etc / "hosts").write_text(f"172.17.0.3\trunner-{short}-project-186292-concurrent-0 {key}\n")
    found, _ = confine.scan_files([str(etc)], ns, skip=[])
    assert found == [(str(etc / "hosts"), "KIRO_API_KEY")]


def test_scan_fails_closed_past_its_budget(tmp_path):
    (tmp_path / "f").write_text("x")
    with pytest.raises(confine.ConfineError, match="did not finish"):
        confine.scan_files([str(tmp_path)], {"A": [b"zzzzzzzzzz"]}, skip=[], budget_s=-1)


def test_checkout_copy_ignores_the_merge_requests_export_attributes(tmp_path):
    import subprocess
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "hidden.go").write_text("package x\n")
    (repo / ".gitattributes").write_text("hidden.go export-ignore\n")
    g = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(g + ["add", "."], check=True)
    subprocess.run(g + ["commit", "-qm", "a"], check=True)
    dest = tmp_path / "copy"
    dest.mkdir()
    confine.copy_checkout(str(repo), str(dest))
    assert (dest / "hidden.go").read_text() == "package x\n"
    assert not (dest / ".git").exists()


def test_620_checkout_copy_is_byte_identical_to_the_blobs_whatever_the_mrs_gitattributes_say(tmp_path):
    # The merge request's own .gitattributes must not convert files on the way into the
    # reviewer's copy: eol, ident and working-tree-encoding all apply on checkout with no config.
    repo = tmp_path / "repo"
    repo.mkdir()
    files = {"eol.txt": b"line one\nline two\n", "ident.txt": b"rev $Id$ here\n",
             "enc.txt": b"plain ascii text\n"}
    for name, data in files.items():
        (repo / name).write_bytes(data)
    (repo / "bin").mkdir()
    (repo / "bin" / "run.sh").write_bytes(b"#!/bin/sh\n")
    os.chmod(repo / "bin" / "run.sh", 0o755)
    os.symlink("../eol.txt", repo / "bin" / "link")
    g = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(g + ["add", "."], check=True)
    subprocess.run(g + ["commit", "-qm", "a"], check=True)
    # Committed after the files, so `git add` stored them as they are.
    (repo / ".gitattributes").write_text(
        "eol.txt text eol=crlf\nident.txt ident\nenc.txt working-tree-encoding=UTF-16\n")
    subprocess.run(g + ["add", ".gitattributes"], check=True)
    # A submodule (gitlink, mode 160000): a checkout makes it an empty folder.
    subprocess.run(g + ["update-index", "--add", "--cacheinfo", "160000," + "a" * 40 + ",sub"], check=True)
    subprocess.run(g + ["commit", "-qm", "b"], check=True)
    dest = tmp_path / "copy"
    dest.mkdir()
    confine.copy_checkout(str(repo), str(dest))
    for name in [*files, ".gitattributes"]:
        blob = subprocess.run(["git", "-C", str(repo), "cat-file", "blob", "HEAD:" + name],
                              capture_output=True, check=True).stdout
        assert (dest / name).read_bytes() == blob, name
    assert (dest / "bin" / "run.sh").read_bytes() == b"#!/bin/sh\n"
    assert os.stat(dest / "bin" / "run.sh").st_mode & 0o777 == 0o755
    assert os.stat(dest / "eol.txt").st_mode & 0o777 == 0o644
    assert os.readlink(dest / "bin" / "link") == "../eol.txt"
    assert (dest / "sub").is_dir() and not (dest / "sub").is_symlink() and os.listdir(dest / "sub") == []
    assert sorted(os.listdir(dest)) == [".gitattributes", "bin", *sorted(files), "sub"]


def _forged_head(tmp_path, entries):
    """A repo whose HEAD tree is written byte by byte (`hash-object -t tree --literally`), so it
    can hold what `git add` never makes. `entries`: (mode, name, blob bytes or a list of entries)."""
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)

    def obj(kind, data):
        r = subprocess.run(["git", "-C", str(repo), "hash-object", "-w", "--literally", "-t", kind, "--stdin"],
                           input=data, capture_output=True, check=True)
        return bytes.fromhex(r.stdout.decode().strip())

    def tree(items):
        raw = b"".join(mode + b" " + name + b"\0" + (obj("tree", tree(body)) if isinstance(body, list) else obj("blob", body))
                       for mode, name, body in items)
        return raw

    head = obj("tree", tree(entries)).hex()
    c = subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", "commit-tree", head, "-m", "x"],
                       capture_output=True, check=True).stdout.decode().strip()
    subprocess.run(["git", "-C", str(repo), "update-ref", "HEAD", c], check=True)
    return repo


@pytest.mark.parametrize("entries", [
    [(b"100644", b"..", b"x\n")],
    [(b"40000", b"..", [(b"100644", b"escaped", b"x\n")])],
    [(b"40000", b".GIT", [(b"100644", b"config", b"x\n")])],
    # a symlink out of the copy and, under the same name, a folder with a file
    [(b"120000", b"a", b"../../outside"), (b"40000", b"a", [(b"100644", b"escaped", b"x\n")])],
    # a symlink out of the copy and a symlink under it
    [(b"120000", b"a", b"../../outside"), (b"40000", b"a", [(b"120000", b"escaped", b"x")])],
], ids=["dotdot-file", "dotdot-folder", "dot-git", "symlink-and-folder", "symlink-under-symlink"])
def test_620_a_tree_a_checkout_refuses_fails_closed_and_writes_nothing_outside(tmp_path, entries):
    repo = _forged_head(tmp_path, entries)
    (tmp_path / "outside").mkdir()
    dest = tmp_path / "work" / "copy"
    dest.mkdir(parents=True)
    with pytest.raises(confine.ConfineError):
        confine.copy_checkout(str(repo), str(dest))
    assert os.listdir(tmp_path / "outside") == []
    assert sorted(os.listdir(tmp_path / "work")) == ["copy"]
    assert not (tmp_path / "escaped").exists()


def test_symlinks_leading_out_of_the_checkout_are_removed(tmp_path):
    repo = tmp_path / "repo"
    (repo / "d").mkdir(parents=True)
    (repo / "d" / "f.txt").write_text("x")
    os.symlink("f.txt", repo / "d" / "inside")
    os.symlink("/proc/self/environ", repo / "env")
    os.symlink("../../outside", repo / "d" / "up")
    os.symlink("missing", repo / "dangling")
    os.symlink(tmp_path, repo / "dirlink")
    assert confine.remove_escaping_symlinks(str(repo)) == 4
    assert sorted(os.listdir(repo)) == ["d"] and sorted(os.listdir(repo / "d")) == ["f.txt", "inside"]


@pytest.mark.parametrize("step", [
    ["setup", "--ws", WS, "--repo", ".", "--inputs", ".", "--kiro-bin", "."],
    ["check", "--ws", WS],
    ["run", "--ws", WS, "--with-key", "--", "kiro-cli", "chat"],
])
def test_every_step_fails_closed_without_root(monkeypatch, capsys, step):
    monkeypatch.setattr(confine.os, "geteuid", lambda: 1000)
    assert confine.main(["confine.py", *step]) == confine.FAIL
    assert "needs root" in capsys.readouterr().err


def test_setup_needs_all_its_paths(capsys):
    assert confine.main(["confine.py", "setup", "--ws", WS]) == confine.FAIL
    assert "--kiro-bin" in capsys.readouterr().err


def test_run_needs_a_command(monkeypatch, capsys):
    assert confine.main(["confine.py", "run", "--ws", WS, "--"]) == confine.FAIL
    assert "needs a command" in capsys.readouterr().err


def test_check_fails_closed_without_secrets_to_check(monkeypatch, capsys):
    monkeypatch.setattr(confine.os, "geteuid", lambda: 0)
    monkeypatch.setattr(confine, "_user", lambda: None)
    monkeypatch.setattr(confine.os, "environ", {"PATH": "/usr/bin"})
    assert confine.main(["confine.py", "check", "--ws", WS]) == confine.FAIL
    assert "no secret-looking CI variable" in capsys.readouterr().err


# ---------------------------------------------------------------- the job's variables through sudo

JOB_ENV = {
    "KIRO_API_KEY": "ksk-123456789", "KIRO_HEADLESS_WORKFLOW_TIMEOUT_SECS": "60",
    "GITHUB_TOKEN": "ghs_123456789", "FACTORY_READ_TOKEN": "glpat-123456789",
    "GITHUB_WORKSPACE": "/home/runner/work/r/r", "RUNNER_TEMP": "/home/runner/work/_temp",
    "GITHUB_EVENT_PATH": "/home/runner/work/_temp/_github_workflow/event.json",
    "PATH": "/evil", "HOME": "/home/runner", "LD_PRELOAD": "/x.so", "PYTHONPATH": "/evil",
    "GITHUB_ENV": "/home/runner/work/_temp/_runner_file_commands/set_env_x",
}


def test_each_step_gets_an_allow_list_never_the_whole_environment():
    # setup: the job's directories to lock, and nothing that is a credential.
    assert confine.step_env("setup", JOB_ENV) == {
        k: JOB_ENV[k] for k in ("GITHUB_WORKSPACE", "RUNNER_TEMP", "GITHUB_EVENT_PATH")}
    # check: the credentials it looks for, as redact.py names them.
    assert confine.step_env("check", JOB_ENV) == confine.secrets(JOB_ENV)
    assert {"KIRO_API_KEY", "GITHUB_TOKEN", "FACTORY_READ_TOKEN"} <= set(confine.step_env("check", JOB_ENV))
    # run: what kiro-cli reads. The key is in no other step's list but check's.
    assert confine.step_env("run", JOB_ENV) == {
        "KIRO_API_KEY": "ksk-123456789", "KIRO_HEADLESS_WORKFLOW_TIMEOUT_SECS": "60"}
    assert "KIRO_API_KEY" not in confine.step_env("setup", JOB_ENV)
    for step in ("setup", "check", "run", "restore"):
        assert not {"PATH", "HOME", "LD_PRELOAD", "PYTHONPATH", "GITHUB_ENV"} & set(confine.step_env(step, JOB_ENV))
    assert confine.step_env("restore", JOB_ENV) == {}


def test_what_arrives_on_stdin_is_cut_to_the_steps_list_again():
    sent = json.dumps(dict(JOB_ENV, LD_PRELOAD="/x.so"))
    assert confine.parse_env(sent, "run") == confine.step_env("run", JOB_ENV)
    assert confine.parse_env(sent, "setup") == confine.step_env("setup", JOB_ENV)
    for bad in ("", "not json", "[]", '{"A": 1}', '{"A": null}'):
        with pytest.raises(confine.ConfineError, match="--env-stdin"):
            confine.parse_env(bad, "check")


def test_export_prints_the_steps_variables_and_needs_no_root(monkeypatch, capsys):
    monkeypatch.setattr(confine.os, "environ", dict(JOB_ENV))
    monkeypatch.setattr(confine.os, "geteuid", lambda: 1000)
    assert confine.main(["confine.py", "export", "--for", "run"]) == 0
    assert json.loads(capsys.readouterr().out) == confine.step_env("run", JOB_ENV)
    assert confine.main(["confine.py", "export"]) == confine.FAIL
    assert "--for" in capsys.readouterr().err


def test_with_env_stdin_the_step_uses_stdin_and_not_its_own_environment(monkeypatch, capsys):
    """Through sudo: the credentials to look for come from stdin. sudo's own environment (here
    with a credential the job does not have) is not read, and stdin ends as /dev/null."""
    got = {}
    monkeypatch.setattr(confine.os, "environ", {"PATH": "/usr/bin", "SUDO_SECRET_TOKEN": "not-the-jobs-1234"})
    monkeypatch.setattr(confine, "check", lambda ws, env: got.update(env))
    monkeypatch.setattr(confine.sys, "stdin", io.StringIO(json.dumps(JOB_ENV)))
    monkeypatch.setattr(confine.os, "dup2", lambda a, b: got.setdefault("_stdin", b))
    assert confine.main(["confine.py", "check", "--ws", WS, "--env-stdin"]) == 0
    assert got.pop("_stdin") == 0
    assert got == confine.secrets(JOB_ENV) and "SUDO_SECRET_TOKEN" not in got


def test_check_through_sudo_fails_closed_when_stdin_brings_no_credential(monkeypatch, capsys):
    """What the failed run did, now by the new path: no credential reaches check, so it refuses."""
    monkeypatch.setattr(confine.os, "geteuid", lambda: 0)
    monkeypatch.setattr(confine, "_user", lambda: None)
    monkeypatch.setattr(confine.os, "dup2", lambda a, b: None)
    for sent, said in (("{}", "no secret-looking CI variable"), ("", "--env-stdin")):
        monkeypatch.setattr(confine.sys, "stdin", io.StringIO(sent))
        assert confine.main(["confine.py", "check", "--ws", WS, "--env-stdin"]) == confine.FAIL
        assert said in capsys.readouterr().err


def test_review_sh_asks_sudo_to_keep_nothing_and_pipes_each_steps_variables():
    with open(os.path.join(os.path.dirname(confine.__file__), "review.sh"), encoding="utf-8") as fh:
        sh = fh.read()
    code = "\n".join(line for line in sh.splitlines() if not line.lstrip().startswith("#"))
    assert "AS_ROOT=(sudo -n); ENV_STDIN=(--env-stdin)" in code
    assert "sudo -n -E" not in code and "--preserve-env" not in code and "sudo -E" not in code
    # setup and check: `export --for <step>` piped into the same step with --env-stdin.
    assert 'step_vars() { python3 "$HERE/confine.py" export --for "$1"; }' in code
    assert 'step_vars "$step" | "${CONFINE[@]}" "$step" --env-stdin "$@"' in code
    assert "confine_step setup --ws" in code and "confine_step check --ws" in code
    # run: the key's variables on stdin only through sudo; root started by the job reads none.
    assert 'run --ws "$WS" --with-key "${ENV_STDIN[@]}" --' in code
    assert "run_agent < <(step_vars run)" in code
    # No value of a variable is put into a command line.
    assert "KIRO_API_KEY=" not in code


def test_the_pipe_of_review_sh_runs_end_to_end_without_sudo(tmp_path):
    """review.sh's own helper lines with a stand-in for sudo that empties the environment, as a
    sudo that ignores -E does: the step still gets its variables, and only those."""
    with open(os.path.join(os.path.dirname(confine.__file__), "review.sh"), encoding="utf-8") as fh:
        sh = fh.read()
    helpers = sh[sh.index("step_vars() {"):sh.index("confine_step setup")]
    fake = tmp_path / "confine.py"
    fake.write_text(
        "import json, os, sys\n"
        "sys.path.insert(0, %r)\n"
        "import confine\n"
        "if sys.argv[1] == 'export':\n"
        "    sys.exit(confine.main(sys.argv))\n"
        "env = confine.parse_env(sys.stdin.read(), sys.argv[1])\n"
        "print(json.dumps({'step': sys.argv[1], 'args': sys.argv[2:], 'stdin': sorted(env),\n"
        "                  'own': sorted(k for k in os.environ if 'TOKEN' in k or 'KIRO' in k)}))\n"
        % os.path.dirname(confine.__file__), encoding="utf-8")
    script = ("set -euo pipefail\nHERE=%s\nAS_ROOT=(env -i PATH=\"$PATH\")\n"
              "CONFINE=(\"${AS_ROOT[@]}\" %s \"$HERE/confine.py\")\n"
              "python3() { %s \"$@\"; }\n%s\nconfine_step check --ws /tmp/w\n"
              % (shlex.quote(str(tmp_path)), shlex.quote(sys.executable), shlex.quote(sys.executable), helpers))
    r = subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True, timeout=60,
                       env=dict(JOB_ENV, PATH=os.environ["PATH"]))
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out["step"] == "check" and out["args"] == ["--env-stdin", "--ws", "/tmp/w"]
    assert out["stdin"] == sorted(confine.secrets(JOB_ENV)) and out["own"] == []


def test_user_with_uid_zero_is_refused(monkeypatch):
    class P:
        pw_uid, pw_gid = 0, 0
    monkeypatch.setattr(confine.pwd, "getpwnam", lambda n: P())
    with pytest.raises(confine.ConfineError, match="uid or gid 0"):
        confine._user()


def _drop_as_user(monkeypatch, libc):
    """`_drop` with the id calls faked as if they worked, and `libc` in place of ctypes.CDLL."""
    class U:
        pw_uid, pw_gid = 990, 990
    for name in ("setgroups", "setgid", "setuid"):
        monkeypatch.setattr(confine.os, name, lambda *a: None)
    monkeypatch.setattr(confine.os, "getuid", lambda: 990)
    monkeypatch.setattr(confine.os, "geteuid", lambda: 990)
    monkeypatch.setattr(confine.os, "getgroups", lambda: [])
    monkeypatch.setattr(confine.ctypes, "CDLL", libc)
    confine._drop(U())


@pytest.mark.parametrize("libc, why", [
    (lambda *a, **k: type("L", (), {"prctl": staticmethod(lambda *a: -1)})(), "errno"),
    (lambda *a, **k: type("L", (), {})(), "AttributeError"),
    (lambda *a, **k: (_ for _ in ()).throw(OSError("no libc")), "OSError"),
])
def test_623_the_review_does_not_run_without_no_new_privs(monkeypatch, libc, why):
    with pytest.raises(confine.ConfineError, match=f"no_new_privs.*{why}"):
        _drop_as_user(monkeypatch, libc)


def test_623_no_new_privs_set_lets_the_drop_finish(monkeypatch):
    calls = []
    _drop_as_user(monkeypatch, lambda *a, **k: type("L", (), {"prctl": staticmethod(lambda *a: calls.append(a) or 0)})())
    assert calls == [(38, 1, 0, 0, 0)]
