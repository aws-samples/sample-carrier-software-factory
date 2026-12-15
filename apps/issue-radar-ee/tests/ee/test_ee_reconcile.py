"""The watcher's list reconcile (#137): the open issue and merge request lists are
read again from the code host on a timer, through the repository's own provider
client, and a failed read leaves the cache as it was and says so."""
from __future__ import annotations

import pytest

from kirocrew_ee.issue_radar.backend import ee_reconcile, provider, store

from .test_ee_repo_state import app_data  # noqa: F401 - app_data is a fixture

KEYS = [
    provider.key_from_parts("northwind", "storefront", "github", "github.com"),
    provider.key_from_parts("northwind", "storefront", "gitlab", "gitlab.example"),
    provider.key_from_parts("northwind", "storefront", "azure", "dev.azure.com"),
]


class FakeClient:
    """A code host with *pulls* and *issues* open; ``complete`` is whether enrichment
    read every row's checks; ``fail`` names the list whose read raises."""

    def __init__(self, pulls, issues, *, complete=True, fail=""):
        self.pulls, self.issues, self.complete, self.fail = pulls, issues, complete, fail

    def list_open_pulls(self, owner, repo, **_):
        if self.fail == "pulls":
            raise OSError("the code host did not answer")
        return [dict(p) for p in self.pulls]

    def enrich_pulls(self, owner, repo, pulls, state, **_):
        return [{**p, "checks": "success" if self.complete else None} for p in pulls]

    def enrichment_complete(self, pulls):
        return self.complete

    def list_open_issues(self, owner, repo, **_):
        if self.fail == "issues":
            raise OSError("the code host did not answer")
        return [dict(i) for i in self.issues]


def _root(key):
    return store.provider_root(root=None, provider=key.provider, host=key.host)


def _open_pulls(key):
    return [p["number"] for p in store.read_pulls_snapshot(key.owner, key.repo, root=_root(key))["rows"]]


@pytest.fixture(autouse=True)
def _fresh_state(monkeypatch):
    monkeypatch.setattr(ee_reconcile, "_STATE", {})
    monkeypatch.setattr(provider, "call_kwargs", lambda key: {})


@pytest.mark.parametrize("key", KEYS, ids=lambda k: k.provider)
@pytest.mark.parametrize("complete", [True, False], ids=["enriched", "not-enriched"])
def test_a_merged_merge_request_leaves_the_open_list_after_one_pass(app_data, monkeypatch, key, complete):  # noqa: F811
    store.write_pulls_cache(key.owner, key.repo, [{"number": 74}, {"number": 76}, {"number": 80}], root=_root(key))
    store.write_issues_cache(key.owner, key.repo, [{"number": 88}, {"number": 89}], root=_root(key))
    client = FakeClient([{"number": 80}], [{"number": 89}], complete=complete)
    monkeypatch.setattr(provider, "client_for", lambda k: client)

    out = ee_reconcile.reconcile(key)

    assert out["error"] == "" and out["dropped"] == [74, 76]
    assert _open_pulls(key) == [80]
    issues = store.read_issues_snapshot(key.owner, key.repo, root=_root(key))["rows"]
    assert [i["number"] for i in issues] == [89]
    assert ee_reconcile.freshness(key)["reconciled_at"] > 0


def test_a_failed_read_keeps_the_cache_and_says_so(app_data, monkeypatch):  # noqa: F811
    key = KEYS[1]
    store.write_pulls_cache(key.owner, key.repo, [{"number": 74}], root=_root(key))
    monkeypatch.setattr(provider, "client_for", lambda k: FakeClient([], [], fail="pulls"))

    out = ee_reconcile.reconcile(key)

    assert out["pulls"] is None and "pulls: OSError" in out["error"]
    assert _open_pulls(key) == [74]
    seen = ee_reconcile.freshness(key)
    assert seen["reconciled_at"] == 0 and "pulls: OSError" in seen["reconcile_error"]
    # The cache's own age is what the list answer carries next to it.
    assert store.read_pulls_snapshot(key.owner, key.repo, root=_root(key))["age_sec"] >= 0


def test_a_pass_is_due_at_start_and_then_every_interval(monkeypatch):
    key = KEYS[0]
    assert ee_reconcile.is_due(key, now=1000.0)
    monkeypatch.setitem(ee_reconcile._STATE, ee_reconcile._slot(key), {"at": 1000.0})
    assert not ee_reconcile.is_due(key, now=1000.0 + ee_reconcile.RECONCILE_SECS - 1)
    assert ee_reconcile.is_due(key, now=1000.0 + ee_reconcile.RECONCILE_SECS)


def test_the_kept_rows_of_a_list_without_checks_keep_their_read_time(app_data, monkeypatch):  # noqa: F811
    key = KEYS[0]
    store.write_pulls_cache(key.owner, key.repo, [{"number": 74}, {"number": 80}], root=_root(key),
                            fetched_at=1.0)
    monkeypatch.setattr(provider, "client_for", lambda k: FakeClient([{"number": 80}], [], complete=False))
    ee_reconcile.reconcile(key)
    snap = store.read_pulls_snapshot(key.owner, key.repo, root=_root(key))
    assert [p["number"] for p in snap["rows"]] == [80] and snap["age_sec"] > 3600


# ── age limits on the detail and member caches (#137, part 2) ───────────────


class DetailClient:
    def __init__(self):
        self.calls = 0

    def get_issue_detail(self, owner, repo, number, **_):
        self.calls += 1
        return {"number": number, "state": "closed"}

    def list_issue_timeline(self, owner, repo, number, **_):
        return [{"event": "closed"}]


def _age(path, seconds):
    import os
    import time

    then = time.time() - seconds
    os.utime(path, (then, then))


def test_the_detail_and_member_caches_say_how_old_they_are(app_data):  # noqa: F811
    key = KEYS[1]
    root = _root(key)
    store.write_issue_detail_cache(key.owner, key.repo, 88, {"number": 88, "state": "open"}, [], root=root)
    store.write_members_cache(key.owner, key.repo, [{"login": "a", "role": "write"}], source="collaborators", root=root)
    assert store.read_issue_detail_cache(key.owner, key.repo, 88, root)["age_sec"] < store.ISSUE_DETAIL_CACHE_TTL_SEC
    _age(store.issue_detail_cache_path(key.owner, key.repo, 88, root), store.ISSUE_DETAIL_CACHE_TTL_SEC + 60)
    _age(store.members_cache_path(key.owner, key.repo, root), store.MEMBERS_CACHE_TTL_SEC + 60)
    assert store.read_issue_detail_cache(key.owner, key.repo, 88, root)["age_sec"] > store.ISSUE_DETAIL_CACHE_TTL_SEC
    assert store.read_members_cache(key.owner, key.repo, root)["age_sec"] > store.MEMBERS_CACHE_TTL_SEC


@pytest.mark.asyncio
async def test_a_detail_past_its_limit_is_read_again_behind_the_answer_once(app_data):  # noqa: F811
    import asyncio
    from functools import partial

    from kirocrew_ee.issue_radar.backend.http_routes import items

    key = KEYS[1]
    root = _root(key)
    store.write_issue_detail_cache(key.owner, key.repo, 88, {"number": 88, "state": "open"}, [], root=root)
    client = DetailClient()
    slot = ("issue", key.provider, key.host, key.owner, key.repo, 88)
    read = partial(items._read_issue_again, key, client, {}, 88)
    assert items._again(slot, read) is True
    assert items._again(slot, read) is True        # one read at a time per slot
    for _ in range(100):
        if slot not in items._AGAIN:
            break
        await asyncio.sleep(0.01)
    assert client.calls == 1
    assert store.read_issue_detail_cache(key.owner, key.repo, 88, root)["detail"]["state"] == "closed"


@pytest.mark.asyncio
async def test_get_issue_past_its_limit_answers_from_the_cache_and_reads_it_again(app_data, monkeypatch):  # noqa: F811
    import asyncio
    import json

    from aiohttp.test_utils import make_mocked_request

    from kirocrew_ee.issue_radar.backend.http_routes import items

    key = KEYS[1]
    root = _root(key)
    monkeypatch.setattr(store, "is_repo_connected", lambda *a, **k: True)
    store.write_issue_detail_cache(key.owner, key.repo, 88, {"number": 88, "state": "open"}, [], root=root)
    client = DetailClient()
    monkeypatch.setattr(provider, "client_for", lambda k: client)
    url = f"/api/apps/issue-radar-ee/issue?owner={key.owner}&repo={key.repo}&number=88&provider=gitlab&host={key.host}"

    fresh = json.loads((await items._handle_issue_detail(make_mocked_request("GET", url))).body.decode())
    assert fresh["from_cache"] is True and fresh["refreshing"] is False and client.calls == 0

    _age(store.issue_detail_cache_path(key.owner, key.repo, 88, root), store.ISSUE_DETAIL_CACHE_TTL_SEC + 60)
    old = json.loads((await items._handle_issue_detail(make_mocked_request("GET", url))).body.decode())
    assert old["from_cache"] is True and old["refreshing"] is True
    assert old["detail"]["state"] == "open" and old["age_sec"] > store.ISSUE_DETAIL_CACHE_TTL_SEC
    for _ in range(100):
        if not items._AGAIN:
            break
        await asyncio.sleep(0.01)
    assert client.calls == 1
    assert store.read_issue_detail_cache(key.owner, key.repo, 88, root)["detail"]["state"] == "closed"


# ------------------------------------------- GET /issues without poll=1 (#803)


class ClosedClient:
    """A code host whose closed list holds one issue, in the shape ``list_closed_issues`` returns."""

    CLOSED = {"number": 5, "title": "Add a tip button", "url": "https://github.com/northwind/storefront/issues/5",
              "labels": ["factory"], "comments": 2, "reactions": 0, "thumbs_up": 0,
              "author_association": "OWNER", "updated_at": "2026-12-14T11:58:53Z",
              "created_at": "2026-12-14T11:40:02Z", "state": "closed", "author": "migh002",
              "assignees": [], "body": ""}

    def __init__(self):
        self.calls = 0

    def list_closed_issues(self, owner, repo, **_):
        self.calls += 1
        return [dict(self.CLOSED)]


def _backdate_list(path, seconds):
    """The list's age is its payload's ``fetched_at``, not the file's time."""
    import json
    import time

    data = json.loads(path.read_text(encoding="utf-8"))
    data["fetched_at"] = time.time() - seconds
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.mark.asyncio
@pytest.mark.parametrize("age, read_again", [(600 + 60, True), (600 - 60, False)], ids=["old", "young"])
async def test_the_first_read_of_the_closed_list_reads_an_old_copy_again(app_data, monkeypatch, age, read_again):  # noqa: F811
    """#803: the UI's first read of the Closed list sends no ``poll=1``. A stored copy of
    ``"issues": []`` (schema 2) older than ``LIST_POLL_MAX_STALENESS_SEC`` is read again and the
    closed issue is answered; a younger copy still answers it."""
    import json

    from aiohttp.test_utils import make_mocked_request

    from kirocrew_ee.issue_radar.backend import routes
    from kirocrew_ee.issue_radar.backend.http_routes import items

    assert routes.LIST_POLL_MAX_STALENESS_SEC == 600
    key = KEYS[0]
    root = _root(key)
    monkeypatch.setattr(store, "is_repo_connected", lambda *a, **k: True)
    store.write_issues_cache(key.owner, key.repo, [], root=root, state="closed")
    path = store.issues_cache_path(key.owner, key.repo, root, "closed")
    assert json.loads(path.read_text(encoding="utf-8"))["schema"] == 2
    _backdate_list(path, age)
    client = ClosedClient()
    monkeypatch.setattr(provider, "client_for", lambda k: client)
    url = f"/api/apps/issue-radar-ee/issues?owner={key.owner}&repo={key.repo}&state=closed&provider=github&host={key.host}"

    body = json.loads((await items._handle_issues(make_mocked_request("GET", url))).body.decode())

    if read_again:
        assert body["from_cache"] is False and client.calls == 1
        assert [i["number"] for i in body["issues"]] == [5] and body["issues"][0]["state"] == "closed"
        assert [i["number"] for i in store.read_issues_snapshot(key.owner, key.repo, root, "closed")["rows"]] == [5]
    else:
        assert body["from_cache"] is True and client.calls == 0 and body["issues"] == []
