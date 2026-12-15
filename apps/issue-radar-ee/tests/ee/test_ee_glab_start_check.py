"""#383: the real glab is kept by path across starts, and a glab that drops the role's token
is found at start and reported by the setup check.

On 2026-11-24 an upgrade wrote a person's PATH into the factory gateway's start file. The
first glab on it was that person's wrapper, which unsets GITLAB_TOKEN; it became every crew's
glab, and for 25 minutes the crews saw only "401 Unauthorized" and "404 Project Not Found".
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from kirocrew_ee.issue_radar.backend import ee_creds, ee_glab_probe, ee_setup_routes, ee_shim, identity

HOST = "gitlab.stand.example"


def _prog(path: Path) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n")
    os.chmod(path, 0o755)
    return str(path)


@pytest.fixture
def shim_home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(ee_creds, "roles_path", lambda: tmp_path / "data" / "roles.json")
    from kiro_crew import github_runner

    monkeypatch.setattr(github_runner, "validate_provider_executable", lambda p: None)
    return tmp_path


def _recorded() -> dict:
    return json.loads((ee_shim.shim_dir() / "shims.json").read_text())["real"]


def test_a_start_keeps_the_glab_an_earlier_start_recorded(shim_home, monkeypatch):
    first = _prog(shim_home / "brew" / "glab")
    wrapper = _prog(shim_home / "me" / ".local" / "bin" / "glab")
    found = {"glab": first, "gh": None, "git": None}
    monkeypatch.setattr(ee_shim, "real_program", lambda name, skip: found[name])
    ee_shim.install(crew_ws=shim_home / "home" / "ee-ws")
    assert _recorded()["glab"] == first
    # The next start runs with another PATH, whose first glab is the person's wrapper.
    found["glab"] = wrapper
    ee_shim.install()
    assert _recorded()["glab"] == first
    # The setup check finds the same program, so it reports no stale shims.
    assert ee_shim.pick_real("glab", ee_shim.shim_dir(), first) == first


def test_a_recorded_glab_that_is_gone_is_replaced_with_one_line(shim_home, monkeypatch, caplog):
    first = _prog(shim_home / "brew" / "glab")
    other = _prog(shim_home / "usr" / "glab")
    found = {"glab": first, "gh": None, "git": None}
    monkeypatch.setattr(ee_shim, "real_program", lambda name, skip: found[name])
    ee_shim.install(crew_ws=shim_home / "home" / "ee-ws")
    os.unlink(first)
    found["glab"] = other
    import logging

    with caplog.at_level(logging.WARNING, logger=ee_shim.__name__):
        ee_shim.install()
    assert _recorded()["glab"] == other
    lines = [r.getMessage() for r in caplog.records if "real glab" in r.getMessage()]
    assert len(lines) == 1 and first in lines[0] and other in lines[0]


def test_a_recorded_glab_that_no_longer_passes_the_check_is_not_kept(shim_home, monkeypatch):
    first = _prog(shim_home / "brew" / "glab")
    from kiro_crew import github_runner

    def check(p):
        if p == first:
            raise ValueError("untrusted")

    monkeypatch.setattr(github_runner, "validate_provider_executable", check)
    monkeypatch.setattr(ee_shim, "real_program", lambda name, skip: "/other/glab" if name == "glab" else None)
    assert ee_shim.pick_real("glab", ee_shim.shim_dir(), first) == "/other/glab"


def _one_gitlab_forge(monkeypatch, roles=("automation", "merger")):
    monkeypatch.setattr(ee_creds, "load_roles", lambda *a, **k: {
        "forges": {"stand": {"kind": "gitlab", "host": HOST}, "gh": {"kind": "github", "host": "github.com"}},
        "bindings": {}, "credentials": {}})
    monkeypatch.setattr(identity, "automated_roles", lambda host: list(roles) if host == HOST else [])
    from kirocrew_ee.issue_radar.backend import gitlab_client

    monkeypatch.setattr(gitlab_client, "glab_path", lambda: "/Users/me/.local/bin/glab")


def test_a_glab_that_drops_the_token_is_reported_by_the_setup_check(monkeypatch):
    _one_gitlab_forge(monkeypatch)
    asked = []

    def note(host):
        asked.append((host, identity.current_role()))
        return ee_glab_probe.message("/Users/me/.local/bin/glab", host)

    monkeypatch.setattr(ee_glab_probe, "dropped_token_note", note)
    ee_glab_probe.check_at_start()
    assert asked == [(HOST, "automation")] * 2  # per GitLab host, as automation; a mismatch read twice
    problems = [p for p in ee_setup_routes.setup_check()["problems"] if p["code"] == "glab_token_dropped"]
    assert len(problems) == 1
    text = problems[0]["message"]
    assert "/Users/me/.local/bin/glab" in text and HOST in text and "token" in text
    assert "glpat-" not in text


def test_a_flagged_glab_is_looked_up_again_at_the_next_start(shim_home, monkeypatch):
    """The reviews of d068ade0: a kept wrapper stayed the real glab whatever the PATH, so the
    problem's remedy (the real glab first on PATH, a restart) could not work."""
    from kirocrew_ee.issue_radar.backend import gitlab_client

    wrapper = _prog(shim_home / "me" / ".local" / "bin" / "glab")
    real = _prog(shim_home / "brew" / "glab")
    found = {"glab": wrapper, "gh": None, "git": None}
    monkeypatch.setattr(ee_shim, "real_program", lambda name, skip: found[name])
    ee_shim.install(crew_ws=shim_home / "home" / "ee-ws")
    _one_gitlab_forge(monkeypatch)
    monkeypatch.setattr(gitlab_client, "glab_path", lambda: wrapper)
    monkeypatch.setattr(ee_glab_probe, "dropped_token_note", lambda host: ee_glab_probe.message(wrapper, host))
    ee_glab_probe.check_at_start()
    cfg = json.loads((ee_shim.shim_dir() / "shims.json").read_text())
    assert cfg["recheck"] == ["glab"] and cfg["real"]["glab"] == wrapper
    msg = next(p["message"] for p in ee_setup_routes.setup_check()["problems"] if p["code"] == "glab_token_dropped")
    assert "looks its glab up again at its next start" in msg and "--new-path" in msg
    # The person restarts with the real glab first on PATH: it is taken, and the mark is gone.
    found["glab"] = real
    ee_shim.install()
    cfg = json.loads((ee_shim.shim_dir() / "shims.json").read_text())
    assert cfg["real"]["glab"] == real and "recheck" not in cfg
    # A mark for another path than the recorded one changes nothing.
    assert ee_shim.recheck_real("glab", wrapper) is False


def test_a_glab_that_passes_the_token_leaves_no_problem(monkeypatch):
    _one_gitlab_forge(monkeypatch, roles=("merger",))
    asked = []
    monkeypatch.setattr(ee_glab_probe, "dropped_token_note", lambda host: asked.append(identity.current_role()))
    ee_glab_probe.check_at_start()
    assert asked == ["merger"]  # no automation credential: another role with one
    assert "glab_token_dropped" not in {p["code"] for p in ee_setup_routes.setup_check()["problems"]}


def test_one_failed_read_does_not_flag_the_glab(monkeypatch):
    """The review of eeb4cd98: a timeout also leaves glab naming no account."""
    _one_gitlab_forge(monkeypatch)
    answers = iter([ee_glab_probe.message("/x/glab", HOST), None])
    monkeypatch.setattr(ee_glab_probe, "dropped_token_note", lambda host: next(answers))
    ee_glab_probe.check_at_start()
    assert ee_glab_probe.start_notes() == {}


def test_a_start_check_that_fails_stops_nothing(monkeypatch):
    def broken():
        raise OSError("roles.json unreadable")

    monkeypatch.setattr(ee_creds, "load_roles", broken)
    ee_glab_probe.check_at_start()
    assert ee_glab_probe.start_notes() == {}


def test_the_start_check_runs_off_the_start_thread(monkeypatch):
    monkeypatch.delenv("IR_EE_NO_START_CHECK")
    started = []

    class FakeThread:
        def __init__(self, target, name, daemon):
            started.append((target, name, daemon))

        def start(self):
            pass

    import threading

    monkeypatch.setattr(threading, "Thread", FakeThread)
    ee_shim._start_glab_check()
    assert started == [(ee_glab_probe.check_at_start, "ee-glab-start-check", True)]
