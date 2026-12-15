"""ISS-H5: `GET /design` names the default branch (`final.target`) and shows a
last merge request somebody opened by hand, as the forge has it. Display only:
nothing is recorded, opened, approved or merged, and a read that is not certain
says "not known", never "merged". The forge is stubbed; nothing was tried live."""

from __future__ import annotations

import json
import logging
import subprocess

import pytest

from kirocrew_ee.issue_radar.backend import ee_design, ee_needs_you, ee_steps, identity
from kirocrew_ee.issue_radar.backend.errors import ProviderCliError

from .test_ee_design_progress import BRANCH, _design, _merged
from .test_ee_needs_you import HOST, _issue, _pull, repo  # noqa: F401 - repo is a fixture
from .test_ee_repo_state import app_data  # noqa: F401
from .test_ee_setup_routes import gw  # noqa: F401

QUERY = {"owner": "northwind", "repo": "storefront", "provider": "gitlab", "host": HOST, "number": "142"}
URL = f"https://{HOST}/northwind/storefront/-/merge_requests/90"


AFTER = "2026-02-01T10:00:00.000Z"  # after the hand-over of the fixture's design (2026-01-01)
BEFORE = "2025-06-01T10:00:00Z"


def _row(**over):
    return {"number": 90, "url": URL, "state": "merged", "same": True, "source": BRANCH, "target": "main",
            "created": AFTER, **over}


@pytest.fixture
def built(repo, monkeypatch):  # noqa: F811
    """A handed-over design whose four parts are merged, and a forge that counts its reads."""
    _design()
    repo.cache([_issue(142, "Offline mode for the cart", "tier::3")], [])
    for pull, part in ((70, 143), (71, 144), (72, 145), (73, 146)):
        _merged(repo, pull, part)
    forge = type("Forge", (), {"rows": [], "calls": [], "roles": []})()

    def rows(ctx, branch, default):
        forge.calls.append((ctx["project"], branch, default))
        forge.roles.append(identity.current_role())
        if isinstance(forge.rows, Exception):
            raise forge.rows
        return forge.rows

    from kirocrew_ee.issue_radar.backend import routes

    monkeypatch.setattr(routes, "_connected", lambda key: True)  # the fixture's repository list is the stand's own
    monkeypatch.setattr(ee_design, "_last_rows", rows)
    ee_design._last_cache.clear()
    forge.repo = repo
    return forge


def _get():
    return ee_design.get(dict(QUERY))["design"]


def _fresh():
    ee_design._last_cache.clear()
    return _get()


def test_the_default_branch_is_named_and_never_guessed(built, monkeypatch):
    assert _get()["final"]["target"] == "main"
    # not known (no merger run recorded it yet): null, no address built from a guess, and no forge read
    built.calls.clear()
    monkeypatch.setattr(ee_needs_you, "_facts", lambda binding: None)
    final = _fresh()["final"]
    assert final["target"] is None and "new_url" not in final and "known" not in final and built.calls == []


def test_a_last_merge_request_opened_by_hand_shows_up_with_its_state(built):
    """On GitHub the route never opens it, so the person does: the page still sees
    it open, merged or closed."""
    record = json.dumps(ee_design.read_record("storefront", 142), sort_keys=True)
    design = _get()  # the forge has none yet
    assert design["state"] == "built" and design["final"]["known"] is True and "pull" not in design["final"]
    built.rows = [_row(state="open")]
    design = _fresh()
    assert design["state"] == "final_open"
    assert {k: design["final"][k] for k in ("pull", "url", "state", "known", "target")} == {
        "pull": 90, "url": URL, "state": "open", "known": True, "target": "main"}
    built.rows = [_row()]
    design = _fresh()
    assert design["state"] == "merged" and design["final"]["state"] == "merged" and design["final"]["pull"] == 90
    built.rows = [_row(state="closed")]
    design = _fresh()  # closed without a merge: the design is still only built
    assert design["state"] == "built" and design["final"]["state"] == "closed" and design["final"]["pull"] == 90
    # read with the app's read account, for this design's branch into the default branch
    assert set(built.roles) == {"automation"} and set(built.calls) == {("northwind/storefront", BRANCH, "main")}
    # display only: the record is as it was, and nothing else was written beside it
    assert json.dumps(ee_design.read_record("storefront", 142), sort_keys=True) == record
    assert ee_design.final_merged("storefront", 142) is None
    assert sorted(p.name for p in ee_design.record_path("storefront", 142).parent.iterdir()) == ["142.json", "142.merged.json"]


@pytest.mark.parametrize("rows", [
    [_row(), _row(number=91, state="closed")],          # several merge requests
    [_row(same=False)],                                 # from another project (a fork)
    [_row(same=None)],
    [_row(target="release")],                           # another target in the answer
    [_row(source="feature/other")],
    [_row(state=None)],                                 # a state the forge words differently
    [_row(state="locked")],
    [_row(number="90")],
    [_row(number=True)],
    [_row(number=0)],
    [_row(created=None)],                               # no time: cannot be told from an old one
    [_row(created="yesterday")],
    [_row(created="2026-02-01T10:00:00")],              # a time without a zone
    [_row(state="closed", number=n) for n in range(1, 6)],  # a full page: there may be more
    [_row(created=BEFORE)] * 5,
    [{}],
    ["x"],
    None,                                               # not a list
    ProviderCliError("glab api failed: 500 glpat-SECRET"),
    ValueError("odd"),
])
def test_a_read_that_is_not_certain_says_not_known_never_merged(built, rows, caplog):
    caplog.set_level(logging.DEBUG)
    built.rows = rows
    design = _get()
    assert design["state"] == "built" and design["final"]["known"] is False
    assert "pull" not in design["final"] and "state" not in design["final"]
    assert "SECRET" not in caplog.text and "SECRET" not in json.dumps(design)
    if isinstance(rows, Exception):
        assert "cannot be read" in caplog.text  # logged, by the error's kind only


def test_a_merge_request_older_than_the_hand_over_is_not_the_designs(built):
    """A branch name can be used again: last year's merged `feature/offline-cart`
    is not this design's, and does not hide the one that is."""
    built.rows = [_row(number=12, created=BEFORE)]
    design = _get()
    assert design["state"] == "built" and design["final"]["known"] is True and "pull" not in design["final"]
    built.rows = [_row(number=12, created=BEFORE), _row(number=90, state="open")]
    design = _fresh()
    assert design["state"] == "final_open" and design["final"]["pull"] == 90
    built.rows = [_row(number=12, created=BEFORE), _row(number=90)]
    assert _fresh()["state"] == "merged"
    # a record without the hand-over's time: nothing can be compared, so nothing is said
    rec = ee_design.read_record("storefront", 142)
    for bad in (None, "soon", 5):
        ee_design._write_record({**rec, "handed_over_at": bad})
        design = _fresh()
        assert design["state"] == "built" and design["final"]["known"] is False and "pull" not in design["final"]


@pytest.mark.parametrize("branch", ["main", "release/1.0", "feature/UPPER", "feature/a b", ["feature/x"], None])
def test_a_record_whose_branch_is_no_feature_branch_asks_nothing(built, branch):
    ee_design._write_record({**ee_design.read_record("storefront", 142), "branch": branch})
    design = _get()
    assert built.calls == [] and "known" not in (design.get("final") or {})


def test_without_a_read_account_the_person_reads(built, monkeypatch):
    monkeypatch.setattr(identity, "credential_for", lambda host, role, scope=None: None)
    built.rows = [_row()]
    assert _get()["state"] == "merged" and built.roles == ["operator"]


def test_an_address_from_another_host_is_not_shown(built):
    for url in ("https://evil.example/x", f"https://{HOST}.evil.example/x", f"http://{HOST}/x", "javascript:alert(1)",
                f"https://{HOST}", ["x"], None, f"https://{HOST}/" + "x" * 600):
        built.rows = [_row(url=url)]
        design = _fresh()
        assert design["state"] == "merged" and design["final"]["url"] is None and design["final"]["pull"] == 90


def test_the_read_is_kept_for_a_while_and_one_get_makes_one_call(built, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(ee_design.time, "monotonic", lambda: clock[0])
    built.rows = [_row(state="open")]
    for _ in range(5):
        assert _get()["state"] == "final_open"
    assert len(built.calls) == 1  # a page that asks every 15 seconds does not ask the forge every time
    clock[0] += 61
    built.rows = [_row()]
    assert _get()["state"] == "merged" and len(built.calls) == 2
    clock[0] += 3000  # merged stays merged: kept for an hour
    assert _get()["state"] == "merged" and len(built.calls) == 2
    clock[0] += 700
    _get()
    assert len(built.calls) == 3
    # a failed read is asked again sooner
    ee_design._last_cache.clear()
    built.rows, n = ProviderCliError("x"), len(built.calls)
    assert _get()["final"]["known"] is False and _get()["final"]["known"] is False and len(built.calls) == n + 1
    clock[0] += 31
    _get()
    assert len(built.calls) == n + 2


@pytest.mark.parametrize("change", ["designing", "proposed", "handing_over", "not-built", "final-open", "merged-by-merger"])
def test_the_forge_is_asked_only_for_a_built_design_without_a_known_last_merge_request(built, change):
    repo_ = built.repo
    if change in ("designing", "proposed", "handing_over"):
        ee_design._write_record({**ee_design.read_record("storefront", 142), "state": change})
    elif change == "not-built":
        ee_design._merged_path("storefront", 142).write_text('{"parts": {"143": 70}}')
    elif change == "final-open":  # the open list already has it
        repo_.cache([_issue(142, "Offline mode for the cart", "tier::3")],
                    [{**_pull(80, "Offline cart", "e" * 40), "head": BRANCH, "base": "main"}])
    else:  # the merger kept that it merged the one the click opened
        ee_design._write_record({**ee_design.read_record("storefront", 142), "final_pull": 80})
        ee_design.note_final_merged("storefront", {80})
    design = _get()
    assert built.calls == [] and "known" not in (design.get("final") or {})
    if change == "final-open":
        assert design["final"]["state"] == "open" and design["final"]["pull"] == 80
    if change == "merged-by-merger":
        assert design["state"] == "merged" and design["final"]["state"] == "merged"


def test_the_needs_you_list_makes_no_forge_read(built):
    """The list reads local files only; a merge request found by hand changes no row and no gate."""
    built.rows = [_row()]
    out, groups = built.repo.get()
    assert built.calls == [] and [r["kind"] for r in groups["approve"]] == ["final_merge"]
    assert out["designs"]["142"]["state"] == "built"


def test_the_forge_calls_and_how_their_answers_are_read(monkeypatch):
    from kirocrew_ee.issue_radar.backend import github_client, gitlab_client

    sent = []
    gl = {"forge_kind": "gitlab", "host": HOST, "project": "northwind/storefront"}
    answer = [{"iid": 90, "web_url": URL, "state": "merged", "source_project_id": 4, "target_project_id": 4,
               "source_branch": BRANCH, "target_branch": "main", "created_at": AFTER},
              {"iid": 91, "web_url": "u", "state": "opened", "source_project_id": 9, "target_project_id": 4,
               "source_branch": BRANCH, "target_branch": "main"},
              {"iid": 92, "state": "locked", "source_project_id": None, "target_project_id": None}, "x"]
    monkeypatch.setattr(gitlab_client, "_glab_api", lambda path, **kw: sent.append((path, kw)) or answer)
    rows = ee_design._last_rows(gl, BRANCH, "main")
    assert sent[0][0].endswith("/merge_requests?state=all&per_page=5&source_branch=feature%2Foffline-cart&target_branch=main")
    assert "method" not in sent[0][1] and "body" not in sent[0][1]  # a read
    assert rows[0] == {"number": 90, "url": URL, "state": "merged", "same": True, "source": BRANCH, "target": "main",
                       "created": AFTER}
    assert (rows[1]["state"], rows[1]["same"]) == ("open", False) and (rows[2]["state"], rows[2]["same"]) == (None, False)
    assert rows[3] == {}
    monkeypatch.setattr(gitlab_client, "_glab_api", lambda path, **kw: {"message": "404"})
    assert ee_design._last_rows(gl, BRANCH, "main") is None

    gh = {"forge_kind": "github", "host": "github.com", "project": "o/r"}
    calls = []
    answer = [{"number": 3, "url": "https://github.com/o/r/pull/3", "state": "closed", "merged": True, "same": True,
               "source": BRANCH, "target": "main"},
              {"number": 4, "state": "closed", "merged": False, "same": False},
              {"number": 5, "state": "open", "merged": False, "same": True},
              {"number": 6, "state": "closed", "merged": None}, 7]
    monkeypatch.setattr(github_client, "_run_gh_api", lambda path, jq, **kw: calls.append((path, jq, kw)) or answer)
    rows = ee_design._last_rows(gh, BRANCH, "main")
    assert calls[0][0] == "repos/o/r/pulls?state=all&per_page=5&base=main&head=o%3Afeature%2Foffline-cart"
    assert ".merged_at != null" in calls[0][1] and ".head.repo.full_name == .base.repo.full_name" in calls[0][1]
    assert [r.get("state") for r in rows] == ["merged", "closed", "open", None, None]


@pytest.mark.skipif(subprocess.run(["sh", "-c", "command -v jq"], capture_output=True).returncode != 0, reason="no jq")
def test_the_github_filter_reads_githubs_shape():
    raw = [{"number": 3, "html_url": "h", "state": "closed", "merged_at": "2026-03-01T00:00:00Z", "created_at": AFTER,
            "head": {"ref": BRANCH, "repo": {"full_name": "o/r"}}, "base": {"ref": "main", "repo": {"full_name": "o/r"}}},
           {"number": 4, "html_url": "h", "state": "open", "merged_at": None,
            "head": {"ref": BRANCH, "repo": None}, "base": {"ref": "main", "repo": {"full_name": "o/r"}}}]
    seen = {}

    def run(path, jq, **kw):
        seen["jq"] = jq
        out = subprocess.run(["jq", "-c", jq], input=json.dumps(raw), capture_output=True, text=True, check=True)
        return [json.loads(line) for line in out.stdout.splitlines() if line.strip()]

    from kirocrew_ee.issue_radar.backend import github_client

    real, github_client._run_gh_api = github_client._run_gh_api, run
    try:
        rows = ee_design._last_rows({"forge_kind": "github", "host": "github.com", "project": "o/r"}, BRANCH, "main")
    finally:
        github_client._run_gh_api = real
    assert rows[0] == {"number": 3, "url": "h", "state": "merged", "merged": True, "same": True, "source": BRANCH,
                       "target": "main", "created": AFTER}
    assert rows[1]["created"] is None
    assert (rows[1]["state"], rows[1]["same"]) == ("open", False)


def test_a_get_writes_nothing_into_the_designs_folder(built):
    before = sorted(p.name for p in (ee_steps._data_dir() / "designs" / "storefront").iterdir())
    built.rows = [_row()]
    _get()
    assert sorted(p.name for p in (ee_steps._data_dir() / "designs" / "storefront").iterdir()) == before
