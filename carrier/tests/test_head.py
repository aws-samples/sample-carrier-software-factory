"""``carrier upgrade [NAME] --head`` (#609), with a fake code host: ``git ls-remote``, the person's
``glab``/``gh`` and ``uv`` are a stand-in runner, so nothing leaves the machine."""

from __future__ import annotations

import json
import subprocess

import pytest

from carrier import head as HD
from carrier import upgrade as U
from test_install import machine  # noqa: F401 - the fixture
from test_upgrade import _home

URL = "ssh://git@gitlab.example/team/kirocrew-factory-installer.git"
DOC = {"url": f"git+{URL}", "vcs_info": {"vcs": "git", "requested_revision": "v0.4.0", "commit_id": "a" * 40}}
SHAS = [c * 40 for c in "fedcb"]          # the default branch, newest first


class Host:
    """The code host and the tools, as a runner: every command is recorded."""

    def __init__(self, states: dict[str, str] | None = None, *, kind: str = "gitlab", ssh: bool = True,
                 api_ok: bool = True, uv_rc: int = 0, carrier_rc: int = 0) -> None:
        self.states = states if states is not None else {SHAS[0]: "success"}
        self.kind, self.ssh, self.api_ok = kind, ssh, api_ok
        self.uv_rc, self.carrier_rc = uv_rc, carrier_rc
        self.calls: list[list[str]] = []
        self.envs: list[dict] = []

    def __call__(self, cmd, **kw):
        self.calls.append(list(cmd))
        self.envs.append(dict(kw.get("env") or {}))
        done = lambda rc=0, out="", err="": subprocess.CompletedProcess(cmd, rc, out, err)  # noqa: E731
        if cmd[:2] == ["git", "ls-remote"]:
            if not self.ssh:
                return done(128, err="ssh: connect to host gitlab.example port 22: Connection refused")
            return done(out=f"ref: refs/heads/main\tHEAD\n{SHAS[0]}\tHEAD\n")
        if cmd[0] in ("glab", "gh"):
            if not self.api_ok:
                return done(1, err="401 Unauthorized")
            path = cmd[-1]
            if "/repository/commits?" in path:
                return done(out=json.dumps([{"id": s, "committed_date": f"2026-12-0{i + 1}T10:00:00Z",
                                             "title": f"commit {i}"} for i, s in enumerate(SHAS)]))
            if "/pipelines?" in path:
                return done(out=json.dumps([{"sha": s, "status": st} for s, st in self.states.items()]))
            if "/repository/compare?" in path:
                return done(out=json.dumps({"commits": [{}, {}, {}]}))
            if "/check-runs" in path:
                sha = path.split("/commits/")[1].split("/")[0]
                st = self.states.get(sha, "")
                runs = [] if not st else [{"status": "in_progress" if st == "running" else "completed",
                                           "conclusion": st if st != "running" else None}]
                return done(out=json.dumps({"check_runs": runs}))
            if "/commits?" in path:
                return done(out=json.dumps([{"sha": s, "commit": {"committer": {"date": "2026-12-01T10:00:00Z"},
                                                                  "message": f"commit {i}\n\nbody"}}
                                            for i, s in enumerate(SHAS)]))
            if "/compare/" in path:
                return done(out=json.dumps({"ahead_by": 3}))
            return done(1, err=f"no route {path}")
        if cmd[0] == "uv":
            return done(self.uv_rc)
        if cmd[0] == "carrier":
            return done(self.carrier_rc if cmd[1] == "upgrade" else 0)
        raise AssertionError(cmd)


def _run(machine, host, *extra, tag="v0.4.0"):  # noqa: F811
    _home(machine, tag)
    return U.run(["kirocrew-factory", "--head", *extra], doc=DOC, tty=False, runner=host)


def test_the_green_head_goes_on_the_gateway_through_a_new_carrier(machine, capfd):  # noqa: F811
    host = Host()
    rc = _run(machine, host)
    out = capfd.readouterr()
    assert rc == 0, out.err
    assert ["uv", "tool", "install", "--python", "3.12", "--force", f"git+{URL}@{SHAS[0]}#subdirectory=carrier"] in host.calls
    i_uv = host.calls.index(["uv", "tool", "install", "--python", "3.12", "--force", f"git+{URL}@{SHAS[0]}#subdirectory=carrier"])
    assert host.calls[i_uv + 1] == ["carrier", "skill"]
    assert host.calls[i_uv + 2] == ["carrier", "upgrade", "kirocrew-factory", "--commit", SHAS[0], "--when-it-suits"]
    assert f"goes to {SHAS[0]} of main" in out.out and "commit 0" in out.out
    assert "3 commits after v0.4.0" in out.out
    assert out.out.strip().splitlines()[-1].startswith(f"carrier upgrade --head: kirocrew-factory runs stand-{SHAS[0][:12]} "
                                                       "now: a build of one commit of main, not a release.")


def test_a_running_head_is_passed_over_for_the_newest_green_commit(machine, capfd):  # noqa: F811
    host = Host({SHAS[0]: "running", SHAS[1]: "failed", SHAS[2]: "success"})
    assert _run(machine, host) == 0
    out = capfd.readouterr().out
    assert f"the head of main, {SHAS[0][:12]}, is not taken: its pipeline still runs; taking {SHAS[2][:12]}, " \
           "2 commits behind the head" in out
    assert ["carrier", "upgrade", "kirocrew-factory", "--commit", SHAS[2], "--when-it-suits"] in host.calls


def test_no_green_commit_changes_nothing_and_names_commit(machine, capfd):  # noqa: F811
    host = Host({s: "failed" for s in SHAS})
    assert _run(machine, host) == 1
    err = capfd.readouterr().err
    assert "none of the newest 5 commits of main has a green pipeline" in err
    assert "carrier upgrade kirocrew-factory --commit <full sha>" in err
    assert not any(c[0] in ("uv", "carrier") for c in host.calls)


def test_a_home_already_at_that_commit_is_left_as_it_is(machine, capfd):  # noqa: F811
    host = Host()
    assert _run(machine, host, tag=f"stand-{SHAS[0][:12]}") == 0
    out = capfd.readouterr().out
    assert f"already runs stand-{SHAS[0][:12]}, the newest green commit of main; nothing was changed" in out
    assert not any(c[0] in ("uv", "carrier") for c in host.calls)


def test_pipelines_that_cannot_be_read_stop_it_and_name_commit(machine, capfd):  # noqa: F811
    host = Host(api_ok=False)
    assert _run(machine, host) == 1
    err = capfd.readouterr().err
    assert "the pipelines cannot be read" in err and "401 Unauthorized" in err
    assert "--commit <full sha>" in err
    assert not any(c[0] in ("uv", "carrier") for c in host.calls)


def test_no_ssh_to_the_code_host_says_uv_cannot_install_here(machine, capfd):  # noqa: F811
    host = Host(ssh=False)
    assert _run(machine, host) == 1
    err = capfd.readouterr().err
    assert "cannot be reached over ssh" in err and "port 22" in err and "uv installs carrier over ssh" in err


def test_a_carrier_not_installed_by_uv_is_refused(machine, capfd):  # noqa: F811
    _home(machine, "v0.4.0")
    host = Host()
    rc = U.run(["kirocrew-factory", "--head", "--force"], doc={"url": "file:///x/carrier_cli-1-py3-none-any.whl"},
               tty=False, runner=host)
    assert rc == 1
    assert "not_a_release" in capfd.readouterr().err and host.calls == []


def test_a_failed_reinstall_leaves_the_home_as_it_was(machine, capfd):  # noqa: F811
    host = Host(uv_rc=2)
    assert _run(machine, host) == 2
    assert f"uv could not install carrier at {SHAS[0][:12]}" in capfd.readouterr().err
    assert not any(c[:2] == ["carrier", "upgrade"] for c in host.calls)


def test_github_reads_the_check_runs_through_gh(machine, capfd):  # noqa: F811
    url = "ssh://git@github.com/team/kirocrew-factory-installer.git"
    doc = {**DOC, "url": f"git+{url}"}
    host = Host({SHAS[0]: "running", SHAS[1]: "success"}, kind="github")
    _home(machine, "v0.4.0")
    assert U.run(["kirocrew-factory", "--head", "--force"], doc=doc, tty=False, runner=host) == 0
    assert any(c[0] == "gh" and c[1:4] == ["api", "--hostname", "github.com"] for c in host.calls)
    assert ["carrier", "upgrade", "kirocrew-factory", "--commit", SHAS[1], "--now"] in host.calls


def test_head_and_commit_do_not_go_together():
    with pytest.raises(ValueError):
        U.parse(["--head", "--commit", "a" * 40])
    with pytest.raises(ValueError):
        U.parse(["--commit", "a" * 40, "--head"])


def test_a_home_on_a_commit_build_can_go_back_to_a_release():
    # "To find out" of #609: from stand-<commit12>, a release is not refused (no order between them).
    assert U.already(f"stand-{SHAS[0][:12]}", "v0.5.0") is None
    assert HD.runs_commit(f"stand-{SHAS[0][:12]}") == SHAS[0][:12] and HD.runs_commit("v0.5.0") is None


def test_a_cli_that_does_not_answer_in_time_stops_it_and_names_commit(machine, capfd):  # noqa: F811
    # Review of !644: a timeout of glab or gh is unreadable pipelines, not a traceback.
    class Slow(Host):
        def __call__(self, cmd, **kw):
            if cmd[0] in ("glab", "gh"):
                raise subprocess.TimeoutExpired(cmd, 120)
            return super().__call__(cmd, **kw)

    host = Slow()
    assert _run(machine, host) == 1
    err = capfd.readouterr().err
    assert "gave no answer" in err and "within 120 s" in err and "--commit <full sha>" in err
    assert not any(c[0] in ("uv", "carrier") for c in host.calls)


def test_a_home_of_the_old_kind_is_refused_before_anything_is_asked(machine, capfd):  # noqa: F811
    _home(machine, "v0.4.0", kind="sandbox")
    host = Host()
    rc = U.run(["kirocrew-factory", "--head", "--force"], doc=DOC, tty=False, runner=host)
    assert rc == 1 and host.calls == []
    assert "old sandbox kind" in capfd.readouterr().err


def test_a_refusal_with_no_doc_given_names_the_repository_this_carrier_came_from(
        machine, capfd, monkeypatch):  # noqa: F811
    """#668, review round 2: with no *doc*, ``--head`` reads this carrier's own
    ``direct_url.json``, and its refusal prints the one line at that repository."""
    from carrier import carried as C
    _home(machine, "v0.4.0")
    host = Host()
    recorded = {"url": "git+https://github.com/o/r", "vcs_info": {"vcs": "git", "requested_revision": "v0.4.0"}}
    monkeypatch.setattr(C, "direct_url", lambda: recorded)
    rc = U.run(["kirocrew-factory", "--head", "--now"], tty=False, runner=host)
    err = capfd.readouterr().err
    assert rc == 1 and "not_a_release" in err and host.calls == []
    assert 'uv tool install --python 3.12 --force "git+https://github.com/o/r@vX.Y.Z#subdirectory=carrier"' in err


def test_the_head_hands_its_mode_word_on_and_the_new_carrier_says_no_old_word(machine, capfd, monkeypatch):  # noqa: F811
    """#797: the mode word the head passes is for any carrier; the one it installed prints no
    old-word line for it, since the person never typed it. The person's own old word still does."""
    host = Host()
    assert _run(machine, host) == 0
    i = next(n for n, c in enumerate(host.calls) if c[:2] == ["carrier", "upgrade"])
    assert host.envs[i].get(U.SAID_BY_HEAD) == "1"
    capfd.readouterr()
    monkeypatch.setenv(U.SAID_BY_HEAD, "1")
    U.parse(["kirocrew-factory", "--commit", "a" * 40, "--when-it-suits"])
    assert "is now" not in capfd.readouterr().err
    monkeypatch.delenv(U.SAID_BY_HEAD)
    U.parse(["kirocrew-factory", "--when-it-suits"])
    assert "'carrier upgrade --when-it-suits' is now 'carrier upgrade'" in capfd.readouterr().err
