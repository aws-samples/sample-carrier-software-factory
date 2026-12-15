"""trial-clean.sh, the clean-up of a life-cycle trial (docs/designs/lifecycle-stand.md, step 7).

Run: python3 -m pytest tests/install/test_trial_clean.py

A fake run folder: a made.jsonl as the trial's scripts write it (two repositories, a GitHub App, a
trial own gateway with a factory gateway in it, their ports and a login-service label), stub
`trial-repo.sh`, `trial-browser.py` and `install-gw.sh` that log each call, a stub `install.sh` in
the trial gateway's unpacked EE that logs its environment, and stub `launchctl` and `systemctl`.
Nothing is deleted outside tmp_path.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

EE = Path(__file__).resolve().parents[2]
TRIAL = EE / "testenv" / "trial"
sys.path[:0] = [str(TRIAL)]
import made  # noqa: E402

LABEL = "issue-radar-ee.factory.123456789"

TOOL = r'''#!/usr/bin/env python3
import json, os, sys
keep = ("HOME", "E2E_ROOT", "E2E_PORT", "KIROCREW_HOME")
with open(os.environ["CALLS"], "a") as f:
    f.write(json.dumps({"tool": sys.argv[1], "argv": sys.argv[2:], **{k: os.environ.get(k) for k in keep}}) + "\n")
if sys.argv[1] == "install-gw.sh" and os.environ.get("E2E_ROOT"):
    import shutil
    shutil.rmtree(os.environ["E2E_ROOT"])
'''

# install.sh as the gateway's unpacked EE holds it; env -i leaves it only what trial-clean.sh passes.
INSTALL_SH = r'''#!/bin/bash
printf '{"tool": "install.sh", "argv": ["%s", "%s", "%s", "%s", "%s"], "HOME": "%s", "KIROCREW_HOME": "%s", "PATH": "%s", "CALLS_SET": "%s"}\n' \
  "$1" "$2" "$3" "$4" "$5" "$HOME" "$KIROCREW_HOME" "$PATH" "${CALLS:-}" >>"CALLS_FILE"
rm -rf "$3"
'''

MANAGER = r'''#!/bin/sh
name=$(basename "$0")
echo "$name $*" >>"LOG"
case "$name $1 $2" in
  "launchctl print "*) [ -f "STATE/$(basename "$2")" ] ;;
  "launchctl bootout "*) rm -f "STATE/$(basename "$2")" ;;
  "systemctl --user is-enabled"|"systemctl --user is-active") [ -f "STATE/$4" ] ;;
  "systemctl --user disable") rm -f "STATE/$4" ;;
esac
'''


@pytest.fixture
def trial(tmp_path):
    """The fake run, its tools and (clean(env=...) -> CompletedProcess, calls(), manager log)."""
    prefix = tmp_path / "e2e"
    root = Path(f"{prefix}-t1-1")
    (root / "home" / "tmp").mkdir(parents=True)
    (root / ".ir-ee-e2e-home").touch()
    # The EE zip as install-gw.sh unpacks it: install.sh at its top, beside app/.
    ee = root / "home" / "ee" / "issue-radar-ee-0.1.0+kc0.12.0"
    (ee / "app" / "issue-radar-ee").mkdir(parents=True)
    calls = tmp_path / "calls.jsonl"
    (ee / "install.sh").write_text(INSTALL_SH.replace("CALLS_FILE", str(calls)))
    fy = root / "factory"
    fy.mkdir()
    (fy / ".ir-ee-factory").write_text(f"{fy}\n")

    run = tmp_path / "run"
    for kind, ident, forge in (("repository", "ee-trial/trial-t1", "gitlab"), ("home", str(root), ""),
                               ("port", "5601", ""), ("home", str(fy), ""), ("port", "5602", ""),
                               ("label", LABEL, ""), ("app", "ee-trial-t1-crew", "github"),
                               ("repository", "acct/trial-t1", "github")):
        made.add(run, kind, ident, forge, by="test")
    for name in ("also", "browser"):
        (run / name).mkdir()
        (run / name / "secret").write_text("needle\n")
    (run / "report.md").write_text("# kept\n")

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "tool.py").write_text(TOOL)
    state = tmp_path / "manager-state"
    state.mkdir()
    (state / LABEL).touch()          # the label's service is loaded; the factory home's own is not
    log = tmp_path / "manager.log"
    for name in ("launchctl", "systemctl"):
        (bin_dir / name).write_text(MANAGER.replace("LOG", str(log)).replace("STATE", str(state)))
        (bin_dir / name).chmod(0o755)
    real_home = tmp_path / "real-home"
    real_home.mkdir()
    tool = f"{sys.executable} {bin_dir / 'tool.py'}"
    env = {**os.environ, "HOME": str(real_home), "E2E_HOME_PREFIX": str(prefix), "CALLS": str(calls),
           "PATH": f"{bin_dir}:{os.environ['PATH']}", "TRIAL_REPO_CMD": f"{tool} trial-repo.sh",
           "TRIAL_BROWSER_CMD": f"{tool} trial-browser.py", "INSTALL_GW_CMD": f"{tool} install-gw.sh"}

    def clean(**over):
        e = {**env, **over}
        for k in [k for k, v in e.items() if v is None]:
            del e[k]
        return subprocess.run(["bash", str(TRIAL / "trial-clean.sh"), str(run)], env=e,
                              capture_output=True, text=True, timeout=120)

    def logged():
        return [json.loads(x) for x in calls.read_text().splitlines()] if calls.exists() else []

    return {"clean": clean, "calls": logged, "log": log, "run": run, "root": root, "fy": fy, "real_home": real_home}


def test_each_line_is_removed_once_in_reverse_order_with_the_throwaway_home(trial):
    r = trial["clean"]()
    assert r.returncode == 0, r.stdout + r.stderr
    calls = trial["calls"]()
    root, fy, run = trial["root"], trial["fy"], trial["run"]
    assert [(c["tool"], c["argv"]) for c in calls] == [
        ("trial-repo.sh", ["delete", "--forge", "github", "--id", "t1"]),
        ("trial-browser.py", ["--run", str(run), "gh-app-delete", "ee-trial-t1-crew"]),
        ("install.sh", ["uninstall", "--home", str(fy), "--purge", "--yes"]),
        ("install-gw.sh", ["clean"]),
        ("trial-repo.sh", ["delete", "--forge", "gitlab", "--id", "t1"]),
    ]
    inst = calls[2]
    # As gw() runs it: env -i, the trial gateway's own HOME, the factory home, nothing of the caller.
    assert inst["HOME"] == f"{root}/home" and inst["KIROCREW_HOME"] == str(fy)
    assert inst["PATH"].startswith(f"{root}/home/.local/bin:") and inst["CALLS_SET"] == ""
    gw = calls[3]
    assert (gw["E2E_ROOT"], gw["E2E_PORT"]) == (str(root), "5601")
    # The label's service was loaded: booted out once; the factory home's own was not loaded.
    log = trial["log"].read_text().splitlines()
    assert f"launchctl bootout gui/{os.getuid()}/{LABEL}" in log
    # #327: and enabled again, so a later run's bootstrap of the same label is not refused.
    assert f"launchctl enable gui/{os.getuid()}/{LABEL}" in log
    assert sum(" bootout " in x or " disable " in x for x in log) == 1
    assert not (run / "also").exists() and not (run / "browser").exists()
    assert (run / "report.md").exists() and (run / "made.jsonl").exists()
    assert not root.exists()


def test_a_second_run_calls_no_tool(trial):
    assert trial["clean"]().returncode == 0
    n, log = len(trial["calls"]()), trial["log"].read_text()
    again = trial["clean"]()
    assert again.returncode == 0, again.stderr
    assert len(trial["calls"]()) == n and trial["log"].read_text() == log
    assert again.stdout == ""


def test_a_repository_made_again_under_the_same_id_is_deleted_again(trial):
    """#447: a run that made its repository twice (deleted, then made again with the same trial id)
    has a later line of it in made.jsonl than the one cleaned.jsonl covers: it is removed again,
    even within the same second as the clean (the review of 9e19e072); an earlier line, already
    cleaned, still calls nothing."""
    assert trial["clean"]().returncode == 0
    n = len(trial["calls"]())
    done = (trial["run"] / "cleaned.jsonl").read_text().splitlines()
    ts = json.loads(done[-1])["ts"]
    # The same second as the clean's last line: only the line's place tells them apart.
    with (trial["run"] / "made.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"ts": ts, "kind": "repository", "forge": "gitlab", "id": "ee-trial/trial-t1",
                             "by": "trial-repo.sh"}) + "\n")
    again = trial["clean"]()
    assert again.returncode == 0, again.stderr
    calls = trial["calls"]()[n:]
    assert [(c["tool"], c["argv"]) for c in calls] == [("trial-repo.sh", ["delete", "--forge", "gitlab", "--id", "t1"])]
    assert len(trial["calls"]()) == n + 1
    third = trial["clean"]()
    assert third.returncode == 0 and len(trial["calls"]()) == n + 1, third.stderr


def test_the_real_home_is_refused_and_install_sh_never_runs_with_it(trial):
    # The trial gateway's HOME is the caller's own HOME: an uninstall --purge would reach its
    # ~/.issue-radar-ee.
    r = trial["clean"](HOME=str(trial["root"] / "home"))
    assert r.returncode == 1
    assert "is the real one" in r.stderr
    tools = [c["tool"] for c in trial["calls"]()]
    assert "install.sh" not in tools and "install-gw.sh" not in tools
    assert trial["fy"].is_dir() and trial["root"].is_dir()
    # The rest went; the refused lines stay to be removed by a later run.
    assert tools == ["trial-repo.sh", "trial-browser.py", "trial-repo.sh"]
    again = trial["clean"]()
    assert again.returncode == 0, again.stderr
    assert [c["tool"] for c in trial["calls"]()][3:] == ["install.sh", "install-gw.sh"]


def test_without_e2e_home_prefix_no_gateway_is_removed(trial):
    r = trial["clean"](E2E_HOME_PREFIX=None)
    assert r.returncode == 1 and "E2E_HOME_PREFIX is not set" in r.stderr
    assert {c["tool"] for c in trial["calls"]()} == {"trial-repo.sh", "trial-browser.py"}
    assert trial["root"].is_dir()


def test_a_home_outside_the_prefix_is_refused(trial, tmp_path):
    other = tmp_path / "elsewhere"
    (other / "home").mkdir(parents=True)
    (other / ".ir-ee-e2e-home").touch()
    made.add(trial["run"], "home", str(other), by="test")
    made.add(trial["run"], "port", "5603", by="test")
    r = trial["clean"]()
    assert r.returncode == 1 and f"{other} is not under" in r.stderr
    assert other.is_dir()
    assert [c["E2E_ROOT"] for c in trial["calls"]() if c["tool"] == "install-gw.sh"] == [str(trial["root"])]


def test_a_label_of_another_service_is_never_touched(trial):
    made.add(trial["run"], "label", "com.apple.Finder", by="test")
    r = trial["clean"]()
    assert r.returncode == 1 and "not a factory gateway's login service" in r.stderr
    assert "com.apple.Finder" not in trial["log"].read_text()


def test_a_home_already_gone_calls_nothing(trial):
    import shutil
    shutil.rmtree(trial["root"])
    r = trial["clean"]()
    assert r.returncode == 0, r.stderr
    assert [c["tool"] for c in trial["calls"]()] == ["trial-repo.sh", "trial-browser.py", "trial-repo.sh"]


def test_a_loaded_systemd_unit_is_disabled_once(trial, tmp_path):
    unit = "issue-radar-ee-factory-42.service"
    (tmp_path / "manager-state" / unit).touch()
    made.add(trial["run"], "label", unit, by="test")
    r = trial["clean"]()
    assert r.returncode == 0, r.stderr
    log = trial["log"].read_text().splitlines()
    assert log.count(f"systemctl --user disable --now {unit}") == 1
    assert not (tmp_path / "manager-state" / unit).exists()
    again = trial["clean"]()
    assert again.returncode == 0 and trial["log"].read_text().splitlines() == log


def test_homes_carrier_made_are_uninstalled_with_the_release_they_keep(trial, tmp_path):
    # Operation V (brief-V.md): carrier install and carrier add made the homes with the real HOME;
    # the root has no bundle and no unpacked EE zip, each home keeps its release in carrier/ee/.
    root = Path(f"{tmp_path / 'e2e'}-t1-2")
    root.mkdir()
    (root / ".ir-ee-e2e-home").touch()
    (root / "factory.user-home").write_text(f"{trial['real_home']}\n")
    homes = [root / "factory", root / "factory-2"]
    for fy in homes:
        (fy / "carrier" / "ee").mkdir(parents=True)
        (fy / ".ir-ee-factory").write_text(f"{fy}\n")
        (fy / "carrier" / "ee" / "install.sh").write_text(INSTALL_SH.replace("CALLS_FILE", str(tmp_path / "calls.jsonl")))
    for kind, ident in (("home", str(root)), ("port", "5611"), ("home", str(homes[0])), ("home", str(homes[1])),
                        ("port", "5612")):
        made.add(trial["run"], kind, ident, by="test")
    r = trial["clean"]()
    assert r.returncode == 0, r.stdout + r.stderr
    calls = trial["calls"]()
    kept = [c for c in calls if c["tool"] == "install.sh" and c["KIROCREW_HOME"] != str(trial["fy"])]
    assert [c["argv"][2] for c in kept] == [str(homes[1]), str(homes[0])]
    assert all(c["HOME"] == str(trial["real_home"]) for c in kept)
    assert [c["E2E_ROOT"] for c in calls if c["tool"] == "install-gw.sh"][0] == str(root)
    done = [json.loads(x) for x in (trial["run"] / "cleaned.jsonl").read_text().splitlines()]
    assert sum("its kept release's install.sh uninstall --purge" in json.dumps(d) for d in done) == 2
    assert not root.exists()
