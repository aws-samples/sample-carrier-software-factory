"""EE T19: each gateway has its own EE home, so two gateways of one OS user never
share shims (one roles.json each), typed secrets, token caches or step checkouts."""

from __future__ import annotations

import json
import os
from pathlib import Path

from kirocrew_ee.issue_radar.backend import ee_creds, ee_shim


def test_the_default_kiro_crew_home_keeps_the_old_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    data = tmp_path / ".kiro" / "crew" / "apps" / "issue-radar-ee" / "data"
    assert ee_creds.home_for(data) == tmp_path / ".issue-radar-ee"
    # A test gateway whose KIROCREW_HOME is in a session's scratch below ~/.kiro/crew
    # gets its own home (T10b review: it used to share the main gateway's).
    scratch = tmp_path / ".kiro" / "crew" / "scratch" / "runtime-1" / "gw-home" / "apps" / "issue-radar-ee" / "data"
    assert ee_creds.home_for(scratch).parent == tmp_path / ".issue-radar-ee" / "gw"


def test_another_kiro_crew_home_gets_its_own_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    a = ee_creds.home_for(tmp_path / ".kirocrew-a" / "apps" / "issue-radar-ee" / "data")
    b = ee_creds.home_for(tmp_path / ".kirocrew-b" / "apps" / "issue-radar-ee" / "data")
    assert a != b and a.parent == b.parent == tmp_path / ".issue-radar-ee" / "gw"
    assert ee_creds.home_for(tmp_path / ".kirocrew-a" / "apps" / "issue-radar-ee" / "data") == a  # stable


def test_pin_home_sets_it_once_and_keeps_an_operators_choice(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv(ee_creds.HOME_ENV, "")  # recorded, so the test restores it
    data = tmp_path / ".kirocrew-a" / "data"
    assert ee_creds.pin_home(data) == ee_creds.home_for(data) == ee_creds.ee_home()
    monkeypatch.setenv(ee_creds.HOME_ENV, str(tmp_path / "chosen"))
    assert ee_creds.pin_home(data) == tmp_path / "chosen"
    monkeypatch.setenv(ee_creds.HOME_ENV, "relative/not/taken")
    assert ee_creds.pin_home(data) == ee_creds.home_for(data)


def test_two_gateways_of_one_user_install_separate_shims(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(ee_shim, "real_program", lambda name, skip: "/usr/bin/true")
    seen = {}
    for gw in ("a", "b"):
        data = tmp_path / f".kirocrew-{gw}" / "apps" / "issue-radar-ee" / "data"
        monkeypatch.setenv(ee_creds.HOME_ENV, "")  # recorded, so the test restores it
        home = ee_creds.pin_home(data)
        monkeypatch.setattr(ee_creds, "roles_path", lambda data=data: data / "roles.json")
        ee_shim.install(crew_ws=tmp_path / f"ee-ws-{gw}")
        seen[gw] = (home, json.loads((home / "bin" / "shims.json").read_text()))
    (ha, ca), (hb, cb) = seen["a"], seen["b"]
    assert ha != hb
    assert ca["roles_file"].endswith(".kirocrew-a/apps/issue-radar-ee/data/roles.json")
    assert cb["roles_file"].endswith(".kirocrew-b/apps/issue-radar-ee/data/roles.json")
    assert ca["steps_root"] == str(ha / "steps") and cb["steps_root"] == str(hb / "steps")
    assert os.readlink(ha / "bin" / "glab") == os.readlink(hb / "bin" / "glab") == "ee-shim"
    assert (ha / "glab").is_dir() and (hb / "glab").is_dir()  # each its own token-free glab dir
    # gateway b's shims did not rewrite a's
    assert json.loads((ha / "bin" / "shims.json").read_text()) == ca


def test_the_shim_takes_its_home_from_its_own_folder_not_the_callers_env(tmp_path, monkeypatch):
    import logging

    # main() silences the package logger for the shim's own process; keep that to this test.
    lg = logging.getLogger("kirocrew_ee")
    monkeypatch.setattr(lg, "propagate", lg.propagate)
    monkeypatch.setattr(lg, "handlers", list(lg.handlers))
    monkeypatch.setenv(ee_creds.HOME_ENV, str(tmp_path / "other-gateway"))  # what a crew might set
    d = tmp_path / "gw-b" / "bin"
    d.mkdir(parents=True)
    assert ee_shim.main([str(d / "glab"), "api", "user"]) == 1  # no shims.json here: refused
    assert os.environ[ee_creds.HOME_ENV] == str(Path(tmp_path / "gw-b"))
    assert ee_creds.ee_home() == tmp_path / "gw-b"


def test_a_pin_inherited_from_another_gateway_is_replaced(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv(ee_creds.HOME_ENV, "")
    monkeypatch.setenv(ee_creds.HOME_FOR_ENV, "")
    a, b = tmp_path / ".kirocrew-a" / "data", tmp_path / ".kirocrew-b" / "data"
    ha = ee_creds.pin_home(a)  # gateway a pins; gateway b is started from a's shell
    hb = ee_creds.pin_home(b)
    assert hb == ee_creds.home_for(b) != ha
    assert (tmp_path / ".issue-radar-ee" / "gw").stat().st_mode & 0o777 == 0o700


def test_an_operators_home_is_kept_and_pinned_for_this_gateway(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv(ee_creds.HOME_ENV, str(tmp_path / "srv-ee"))
    # no IR_EE_HOME_FOR (conftest): an operator's own setting
    data = tmp_path / ".kirocrew-a" / "data"
    assert ee_creds.pin_home(data) == tmp_path / "srv-ee"
    assert ee_creds.pin_home(data) == tmp_path / "srv-ee"  # again for the same gateway


def test_a_gateway_with_its_own_home_does_not_read_the_shared_secrets(tmp_path, monkeypatch):
    """Security review Low 2: only the default gateway reads ~/.issue-radar-ee/secrets."""
    monkeypatch.setenv("HOME", str(tmp_path))
    own = ee_creds.home_for(tmp_path / ".kirocrew-b" / "apps" / "issue-radar-ee" / "data")
    monkeypatch.setenv(ee_creds.HOME_ENV, str(own))
    roots = ee_creds.secret_roots({})
    assert roots == [os.path.realpath(own / "secrets")]
    assert os.path.realpath(tmp_path / ".issue-radar-ee" / "secrets") not in roots
