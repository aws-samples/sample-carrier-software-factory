"""EE U1 / #6: the acting-as preview names each role's own login."""

from __future__ import annotations

import json
import os

import pytest

from kirocrew_ee.issue_radar.backend import (
    ee_acting_as,
    ee_creds,
    identity,
    provider,
    redmine_tracker,
)

HOST = "gitlab.example.test"
REFS = ("op", "auto", "alpha", "beta", "svc-merger", "svc-triager")


@pytest.fixture
def setup(tmp_path, monkeypatch):
    (tmp_path / "home").mkdir()
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    roles_file = tmp_path / "data" / "roles.json"
    monkeypatch.setattr(ee_creds, "roles_path", lambda: roles_file)
    s = tmp_path / "s"
    s.mkdir()
    for ref in REFS:
        (s / ref).write_text(f"tok-{ref}")
        os.chmod(s / ref, 0o600)
    ee_creds.save_roles({
        "secret_dirs": [str(s)],
        "credentials": {ref: {"kind": "file", "path": str(s / ref)} for ref in REFS},
        "forges": {"stand": {"kind": "gitlab", "host": HOST,
                             "roles": {"operator": "op", "automation": "auto"}}},
        "bindings": {
            "service": {"forge": "stand", "project": "ee/service",
                        "roles": {"merger": "svc-merger", "triager": "svc-triager"},
                        "crews": {"c_1": "alpha"}},
            "webapp": {"forge": "stand", "project": "ee/webapp", "crews": {"c_2": "beta"}},
        },
    })
    trackers = tmp_path / "trackers.json"
    trackers.write_text(
        json.dumps(
            {
                f"{HOST}/ee/webapp": {
                    "kind": "redmine",
                    "url": "http://rm",
                    "project": "shop",
                    "keys": {},
                }
            }
        )
    )
    monkeypatch.setenv("IR_EE_TRACKERS", str(trackers))
    ee_acting_as._cache.clear()

    # The fake forge answers with the login of the token the real call would send.
    login_of = {
        "tok-op": "ee-operator",
        "tok-auto": "ee-automation",
        "tok-alpha": "ee-crew-alpha",
        "tok-beta": "ee-crew-beta",
        "tok-svc-merger": "ee-merger",
        "tok-svc-triager": "ee-triager",
    }

    def current_login(host, **_kw):
        from kirocrew_ee.issue_radar.backend import gitlab_client

        env = gitlab_client._glab_env(host)
        return login_of.get(env.get("GITLAB_TOKEN", ""), "owner")

    monkeypatch.setattr(
        provider._CLIENTS["gitlab"], "get_current_login", current_login, raising=False
    )
    tracker = {"operator": "operator", "automation": "ee-automation"}
    monkeypatch.setattr(
        redmine_tracker,
        "get_current_login",
        lambda binding, **_kw: tracker.get(identity.current_role(), "ee-automation"),
    )
    crews = {"service": [{"id": "c_1"}], "webapp": [{"id": "c_2"}]}
    monkeypatch.setattr(
        ee_acting_as.crew_store, "list_crews", lambda owner, repo, root: crews.get(repo, [])
    )
    return tmp_path


def _key(repo):
    return provider.RepoKey(provider="gitlab", host=HOST, owner="ee", repo=repo)


def test_each_role_is_its_own_login_on_the_code_host(setup):
    out = ee_acting_as.acting_as(_key("service"), None)
    assert out["per_role"] is True
    assert out["you"] == {"code_host": "ee-operator"}
    assert out["background"] == {"code_host": "ee-automation"}
    assert out["merge"] == {"code_host": "ee-merger"}
    assert out["triage"] == {"code_host": "ee-triager"}
    assert out["crews"] == {"c_1": {"code_host": "ee-crew-alpha"}}
    assert out["tracker"] == ""


def test_a_triage_crew_is_shown_as_the_triager(setup, monkeypatch):
    """T17: reconcile maps a triage crew to the binding's triager reference, so its
    row and the ``triage`` row name the same account."""
    roles = ee_creds.load_roles()
    roles["bindings"]["service"]["crews"]["c_3"] = "svc-triager"
    ee_creds.save_roles({k: roles[k] for k in ("secret_dirs", "credentials", "forges", "bindings")})
    monkeypatch.setattr(ee_acting_as.crew_store, "list_crews",
                        lambda owner, repo, root: [{"id": "c_1"}, {"id": "c_3"}] if repo == "service" else [])
    out = ee_acting_as.acting_as(_key("service"), None)
    assert out["triage"] == {"code_host": "ee-triager"}
    assert out["crews"]["c_3"] == {"code_host": "ee-triager"}


def test_a_tracker_bound_repo_also_names_the_tracker_login(setup):
    out = ee_acting_as.acting_as(_key("webapp"), None)
    assert out["tracker"] == "redmine"
    assert out["you"] == {"code_host": "ee-operator", "tracker": "operator"}
    assert out["crews"]["c_2"] == {
        "code_host": "ee-crew-beta",
        "tracker": "ee-automation",
    }
    # No merger of its own: nothing merges, never as automation (#568).
    assert out["merge"] == {}


def test_a_crew_without_a_credential_shows_no_login(setup, monkeypatch):
    monkeypatch.setattr(
        ee_acting_as.crew_store, "list_crews", lambda *a, **k: [{"id": "c_new"}]
    )
    out = ee_acting_as.acting_as(_key("service"), None)
    assert out["crews"] == {"c_new": {"code_host": ""}}


def test_without_roles_json_it_says_so(setup):
    ee_creds.roles_path().unlink()
    ee_acting_as._cache.clear()
    out = ee_acting_as.acting_as(_key("service"), None)
    assert out["per_role"] is False
    assert out["merge"] == {} and out["triage"] == {}
    assert out["you"] == {"code_host": "owner"}


def test_an_unreadable_login_is_blank_not_an_error(setup, monkeypatch):
    def boom(**_kw):
        raise RuntimeError("glab down")

    monkeypatch.setattr(
        provider._CLIENTS["gitlab"], "get_current_login", boom, raising=False
    )
    ee_acting_as._cache.clear()
    assert ee_acting_as.acting_as(_key("service"), None)["you"] == {"code_host": ""}


def test_you_and_background_resolve_as_the_dashboard_runs_without_a_binding(setup):
    # A binding-level operator is not what a dashboard button runs under (the
    # route sets no binding), so the preview must not name it.
    doc = json.loads(ee_creds.roles_path().read_text())
    doc["bindings"]["service"]["roles"]["operator"] = "alpha"
    ee_creds.roles_path().write_text(json.dumps(doc))
    ee_acting_as._cache.clear()
    assert ee_acting_as.acting_as(_key("service"), None)["you"] == {"code_host": "ee-operator"}
