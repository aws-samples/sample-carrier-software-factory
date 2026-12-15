"""EE U2/U3: Redmine answers the issue half of a GitLab repository."""

from __future__ import annotations

import json

import pytest

from kirocrew_ee.issue_radar.backend import (
    identity,
    provider,
    redmine_tracker,
)

HOST = "gitlab.example.test"


class FakeRedmine:
    def __init__(self):
        self.issues = {
            1: {
                "id": 1,
                "subject": "Footer shows version",
                "description": "x",
                "status": {"is_closed": False},
                "author": {"id": 5, "name": "Operator EE"},
                "created_on": "2026-10-22T19:00:00Z",
                "updated_on": "2026-10-22T19:10:00Z",
                "custom_fields": [
                    {"id": 1, "value": ["crew: needs human"]},
                    {"id": 2, "value": ["ee/service", "ee/webapp"]},
                ],
                "journals": [
                    {
                        "id": 7,
                        "user": {"id": 5},
                        "created_on": "2026-10-22T19:20:00Z",
                        "notes": "go ahead",
                        "details": [
                            {
                                "property": "cf",
                                "name": "1",
                                "old_value": "crew: needs human",
                                "new_value": None,
                            }
                        ],
                    },
                    {
                        "id": 8,
                        "user": {"id": 6},
                        "created_on": "2026-10-22T20:27:00Z",
                        "notes": "",
                        "details": [
                            {
                                "property": "attr",
                                "name": "status_id",
                                "old_value": "1",
                                "new_value": "5",
                            }
                        ],
                    },
                    {
                        "id": 9,
                        "user": {"id": 5},
                        "created_on": "2026-10-22T21:00:00Z",
                        "notes": "",
                        "details": [
                            {
                                "property": "attr",
                                "name": "status_id",
                                "old_value": "5",
                                "new_value": "1",
                            }
                        ],
                    },
                ],
            },
            2: {
                "id": 2,
                "subject": "Only webapp",
                "description": "",
                "status": {"is_closed": False},
                "author": {"id": 6},
                "custom_fields": [
                    {"id": 1, "value": []},
                    {"id": 2, "value": ["ee/webapp"]},
                ],
            },
            3: {
                "id": 3,
                "subject": "Untriaged",
                "description": "",
                "status": {"is_closed": False},
                "author": {"id": 6},
                "custom_fields": [{"id": 1, "value": []}, {"id": 2, "value": []}],
            },
        }
        self.calls: list[tuple[str, str, object, str]] = []

    def __call__(self, binding, method, path, *, params=None, body=None):
        self.calls.append((method, path, body, identity.current_role()))
        if path == "/custom_fields.json":
            return {
                "custom_fields": [
                    {
                        "id": 1,
                        "name": "Labels",
                        "possible_values": [{"value": "tier::1"}],
                    },
                    {"id": 2, "name": "Repos"},
                ]
            }
        if path == "/issue_statuses.json":
            return {
                "issue_statuses": [
                    {"id": 1, "name": "New", "is_closed": False},
                    {"id": 5, "name": "Closed", "is_closed": True},
                ]
            }
        if path.startswith("/users/"):
            uid = int(path.split("/")[2].split(".")[0])
            return {"user": {"login": {5: "operator", 6: "ee-automation"}[uid]}}
        if path == "/issues.json":
            rows = [dict(i) for i in self.issues.values()]
            return {"issues": rows, "total_count": len(rows)}
        if path.startswith("/issues/") and method == "GET":
            return {"issue": dict(self.issues[int(path.split("/")[2].split(".")[0])])}
        if path.startswith("/issues/") and method == "PUT":
            return {}
        raise AssertionError(path)


@pytest.fixture
def fake(tmp_path, monkeypatch):
    f = FakeRedmine()
    monkeypatch.setattr(redmine_tracker, "_call", f)
    redmine_tracker._LOGINS.clear()
    redmine_tracker._FIELDS.clear()
    redmine_tracker._STATUS_CLOSED.clear()
    cfg = tmp_path / "trackers.json"
    cfg.write_text(
        json.dumps(
            {
                f"{HOST}/ee/service": {
                    "kind": "redmine",
                    "url": "http://rm",
                    "project": "shop",
                    "primary": True,
                    "keys": {},
                },
                f"{HOST}/ee/webapp": {
                    "kind": "redmine",
                    "url": "http://rm",
                    "project": "shop",
                    "keys": {},
                },
            }
        )
    )
    monkeypatch.setenv("IR_EE_TRACKERS", str(cfg))
    return f


def _key(repo):
    return provider.RepoKey(provider="gitlab", host=HOST, owner="ee", repo=repo)


def test_an_unbound_repo_keeps_the_code_hosts_client(fake):
    assert provider.client_for(_key("other")) is provider._CLIENTS["gitlab"]


def test_issues_come_from_the_tracker_and_mrs_from_the_code_host(fake):
    client = provider.client_for(_key("service"))
    assert [i["number"] for i in client.list_open_issues("ee", "service")] == [1, 3]
    assert client.list_open_pulls is provider._CLIENTS["gitlab"].list_open_pulls


def test_one_issue_spans_two_repositories(fake):
    web = provider.client_for(_key("webapp"))
    assert [i["number"] for i in web.list_open_issues("ee", "webapp")] == [1, 2]


def test_label_removal_reads_as_an_unlabeled_event_with_the_login(fake):
    client = provider.client_for(_key("service"))
    ev = [
        e
        for e in client.list_issue_timeline("ee", "service", 1)
        if e["kind"] == "unlabeled"
    ]
    assert ev == [
        {
            "kind": "unlabeled",
            "actor": "operator",
            "created_at": "2026-10-22T19:20:00Z",
            "label": {"name": "crew: needs human", "color": "6699cc"},
        }
    ]


def test_status_changes_read_as_closed_and_reopened(fake):
    client = provider.client_for(_key("service"))
    ev = [
        e
        for e in client.list_issue_timeline("ee", "service", 1)
        if e["kind"] in ("closed", "reopened")
    ]
    assert [(e["kind"], e["actor"]) for e in ev] == [
        ("closed", "ee-automation"),
        ("reopened", "operator"),
    ]


def test_writes_run_under_the_acting_role(fake):
    client = provider.client_for(_key("service"))
    with identity.acting_as(identity.OPERATOR):
        client.add_issue_labels("ee", "service", 3, ["tier::1"])
    put = [c for c in fake.calls if c[0] == "PUT"][-1]
    assert put[2] == {"issue": {"custom_fields": [{"id": 1, "value": ["tier::1"]}]}}
    assert put[3] == identity.OPERATOR


# ── #6 (T2): Redmine keys are credential references ──────────────────────────


@pytest.fixture
def rm_roles(tmp_path, monkeypatch):
    import os

    from kirocrew_ee.issue_radar.backend import ee_creds

    (tmp_path / "home").mkdir()
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr(ee_creds, "roles_path", lambda: tmp_path / "data" / "roles.json")
    s = tmp_path / "s"
    s.mkdir()
    for ref, value in (("rm-op", "rmkey-opSECRET"), ("rm-auto", "rmkey-autoSECRET")):
        (s / ref).write_text(value + "\n")
        os.chmod(s / ref, 0o600)
    ee_creds.save_roles({
        "secret_dirs": [str(s)],
        "credentials": {r: {"kind": "file", "path": str(s / r)} for r in ("rm-op", "rm-auto")},
    })
    legacy = tmp_path / "legacy.key"
    legacy.write_text("rmkey-legacy\n")
    return {"url": "http://rm", "keys": {"operator": "rm-op", "automation": "rm-auto"}}, legacy


def test_a_reference_is_read_through_the_broker(rm_roles):
    binding, _ = rm_roles
    assert redmine_tracker._key(binding) == "rmkey-autoSECRET"
    with identity.acting_as(identity.OPERATOR):
        assert redmine_tracker._key(binding) == "rmkey-opSECRET"
    # Crews write to Redmine as automation, never as the operator.
    with identity.acting_as(identity.crew_role("c_1")):
        assert redmine_tracker._key(binding) == "rmkey-autoSECRET"


def test_a_key_file_path_still_works(rm_roles):
    binding, legacy = rm_roles
    assert redmine_tracker._key({**binding, "keys": {"automation": str(legacy)}}) == "rmkey-legacy"


def test_an_unknown_reference_refuses_the_call_before_any_request(rm_roles, monkeypatch):
    binding, _ = rm_roles
    sent = []
    monkeypatch.setattr(redmine_tracker.urllib.request, "urlopen", lambda *a, **k: sent.append(a))
    bad = {**binding, "keys": {"automation": "rm-missing"}}
    with pytest.raises(redmine_tracker.ProviderCliError) as err:
        redmine_tracker._call(bad, "GET", "/users/current.json")
    assert "credential_not_found" in str(err.value)
    assert sent == []
    assert redmine_tracker.get_current_login(bad) is None


def test_a_broken_roles_json_refuses_instead_of_sending_no_key(rm_roles):
    from kirocrew_ee.issue_radar.backend import ee_creds

    binding, _ = rm_roles
    ee_creds.roles_path().write_text("not json")
    with pytest.raises(redmine_tracker.ProviderCliError) as err:
        redmine_tracker._key(binding)
    assert "SECRET" not in str(err.value)


def test_an_unreadable_key_file_refuses_instead_of_going_anonymous(rm_roles, tmp_path):
    binding, _ = rm_roles
    with pytest.raises(redmine_tracker.ProviderCliError):
        redmine_tracker._key({**binding, "keys": {"automation": str(tmp_path / "gone.key")}})
    assert redmine_tracker._key({**binding, "keys": {}}) == ""  # no key at all: as before
