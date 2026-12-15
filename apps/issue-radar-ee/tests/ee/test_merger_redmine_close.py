"""T15b: which repositories of a Redmine issue have merged is read from the forge
(MRs merged into the default branch naming ``Redmine #n``, in each bound
repository), not kept in memory, so a gateway restart, or the other gateway's
merger merging one part (T22, its merger switch left on), still closes the issue."""

from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

import pytest

from kirocrew_ee.issue_radar.backend import ee_creds, ee_merger, redmine_tracker

HOST = "gitlab.stand.test"
MERGER = "merger-bot"
CREATED = "2026-11-09T08:00:00Z"  # the Redmine issue's creation
RM = {"kind": "redmine", "url": "http://redmine.test", "project": "ee-multi", "primary": True}


def roles(*ids):
    return {"forges": {"stand": {"kind": "gitlab", "host": HOST, "roles": {"automation": "auto"}}},
            "bindings": {ids[0]: {"forge": "stand", "project": "ee-probe/calc"},
                         ids[1]: {"forge": "stand", "project": "ee-probe/calc2"}}}


class Forge:
    """GitLab's merged MRs, filtered by the query the way GitLab does (state,
    target_branch, a text search in title and description)."""

    def __init__(self):
        self.mrs: dict[str, list[dict]] = {"ee-probe%2Fcalc": [], "ee-probe%2Fcalc2": []}
        self.queries: list[str] = []
        self.notes: dict[tuple[str, int], list[dict]] = {}
        self.notes_down = False
        self.branches: dict[str, list[str]] = {}  # commit sha -> branches holding it (default: main)
        self.refs_down = False

    def api(self, path, host, *, role, binding=None, paginate=False, **_kw):
        assert host == HOST
        if path == "user":  # the merger's login, read with its own token
            return {"username": MERGER} if role == "merger" else {"username": "someone"}
        pid, _, rest = path.removeprefix("projects/").partition("/")
        if not rest:
            return {"default_branch": "main"}
        if rest.startswith("repository/commits/"):  # commits/<sha>/refs?type=branch
            if self.refs_down:
                raise RuntimeError("502")
            sha = rest.split("/")[2]
            return [{"type": "branch", "name": b} for b in self.branches.get(sha, ["main"])]
        if "/notes" in rest:  # merge_requests/<iid>/notes
            if self.notes_down:
                raise RuntimeError("502")
            return self.notes.get((pid, int(rest.split("/")[1])), [])
        self.queries.append(path)
        q = parse_qs(urlsplit(path).query)
        assert q["state"] == ["merged"] and q["in"] == ["title,description"] and paginate
        return [m for m in self.mrs[pid] if m["state"] == "merged" and m["target_branch"] == q["target_branch"][0]
                and q["search"][0].lower() in (m["title"] + "\n" + m["description"]).lower()]


@pytest.fixture
def gw(monkeypatch):
    forge, calls = Forge(), []
    monkeypatch.setattr(ee_creds, "load_roles", lambda *a, **k: roles("calc", "calc2"))
    monkeypatch.setattr(ee_merger, "_api", forge.api)
    monkeypatch.setattr(ee_merger, "_reader", lambda host, b: "automation")
    monkeypatch.setattr(redmine_tracker, "binding_for", lambda h, o, r: RM)
    monkeypatch.setattr(redmine_tracker, "project_id", lambda b: 1)  # T15: the issue must be in the binding's project
    monkeypatch.setattr(redmine_tracker, "get_issue_detail",
                        lambda b, o, r, n: {"number": n, "repos": ["ee-probe/calc", "ee-probe/calc2"], "project_id": 1,
                                             "created_at": CREATED})
    monkeypatch.setattr(redmine_tracker, "add_issue_comment", lambda b, o, r, n, body: calls.append(body))
    monkeypatch.setattr(redmine_tracker, "set_issue_state", lambda b, o, r, n, st: calls.append(f"state {st}"))
    return forge, calls


def _mr(iid, title, target="main", at="2026-11-09T09:00:00Z", by=MERGER, description=""):
    return {"iid": iid, "title": title, "description": description, "state": "merged", "target_branch": target,
            "merged_at": at, "merged_by": {"username": by}, "merge_commit_sha": f"{iid:07x}abcdef"}


def _merge(forge, project, iid, text="fix (Redmine #7)", target="main"):
    """*project*!iid is merged: GitLab lists it from now on, then the merger's after-merge runs."""
    mr = _mr(iid, text, target)
    forge.mrs[project.replace("/", "%2F")].append(mr)
    owner, _, repo = project.rpartition("/")
    ee_merger._after_merge({"host": HOST, "owner": owner, "repo": repo}, mr)


def test_the_second_merge_closes_the_issue_after_a_restart(gw):
    forge, calls = gw
    _merge(forge, "ee-probe/calc", 25)
    assert calls == ["Merged ee-probe/calc!25. Still open in: ee-probe/calc2."]
    # A restart: nothing of the first merge is kept in the process (the merger has
    # no per-issue state at all; the old in-memory set is gone).
    assert not hasattr(ee_merger, "_landed")
    _merge(forge, "ee-probe/calc2", 10)
    assert calls[1:] == ["All parts merged (ee-probe/calc, ee-probe/calc2). Closing.", "state closed"]
    assert any("search=Redmine%20%237" in q and "target_branch=main" in q for q in forge.queries)


def test_a_handover_between_the_merges_closes_it_on_the_other_gateway(gw, monkeypatch):
    """Gateway A merges calc; gateway B (another config of the same projects, its
    own binding ids and memory) merges calc2 and closes the issue."""
    forge, calls = gw
    _merge(forge, "ee-probe/calc", 25)
    monkeypatch.setattr(ee_creds, "load_roles", lambda *a, **k: roles("b-calc", "b-calc2"))
    _merge(forge, "ee-probe/calc2", 10)
    assert calls == ["Merged ee-probe/calc!25. Still open in: ee-probe/calc2.",
                     "All parts merged (ee-probe/calc, ee-probe/calc2). Closing.", "state closed"]


def test_only_a_merge_into_the_default_branch_naming_this_issue_counts(gw):
    forge, calls = gw
    calc = forge.mrs["ee-probe%2Fcalc"]
    calc.append(_mr(3, "Redmine #70", description="see Redmine #8"))
    # A crew can merge into an unprotected feature branch itself: it does not count.
    calc.append(_mr(4, "Redmine #7", target="feature/x"))
    _merge(forge, "ee-probe/calc2", 10)
    assert calls == ["Merged ee-probe/calc2!10. Still open in: ee-probe/calc."]


def test_an_unreadable_forge_leaves_the_issue_open(gw, monkeypatch):
    forge, calls = gw
    forge.mrs["ee-probe%2Fcalc"].append(_mr(25, "Redmine #7"))

    def down(*a, **k):
        raise RuntimeError("502")

    monkeypatch.setattr(ee_merger, "_api", down)
    ee_merger._after_merge({"host": HOST, "owner": "ee-probe", "repo": "calc2"},
                           {"iid": 10, "title": "Redmine #7", "description": ""})
    assert calls == ["Merged ee-probe/calc2!10. Still open in: ee-probe/calc."]


@pytest.mark.parametrize("old", [
    _mr(5, "Redmine #7", at="2026-11-01T10:00:00Z"),  # merged before the issue existed, its text edited later
    _mr(6, "Redmine #7", by="ee-operator"),            # merged by a person, not the merger
    _mr(7, "Redmine #7", at="not a time"),             # unreadable time: not known to be after
    _mr(8, "Redmine #7", by="crew-bot"),               # merged by a crew into a branch, then retargeted to main
])
def test_a_part_counts_only_if_the_merger_merged_it_after_the_issue(gw, old):
    """T15b security review, Low 1: a Developer may edit a merged MR's description;
    adding `Redmine #n` to an old one, or to one the merger did not merge, is no part."""
    forge, calls = gw
    forge.mrs["ee-probe%2Fcalc"].append(old)
    _merge(forge, "ee-probe/calc2", 10)
    assert calls == ["Merged ee-probe/calc2!10. Still open in: ee-probe/calc."]


def test_an_issue_without_a_creation_time_closes_nothing(gw, monkeypatch):
    forge, calls = gw
    monkeypatch.setattr(redmine_tracker, "get_issue_detail",
                        lambda b, o, r, n: {"number": n, "repos": ["ee-probe/calc", "ee-probe/calc2"], "project_id": 1})
    forge.mrs["ee-probe%2Fcalc"].append(_mr(25, "Redmine #7"))
    _merge(forge, "ee-probe/calc2", 10)
    assert calls == ["Merged ee-probe/calc2!10. Still open in: ee-probe/calc."]


def _edit(at):
    return {"system": True, "body": "changed the description", "created_at": at}


@pytest.mark.parametrize("notes, counts", [
    ([_edit("2026-11-09T09:30:00Z")], False),                                   # edited after the merge
    ([{"system": True, "body": "changed title from **a** to **b**", "created_at": "2026-11-09T09:30:00Z"}], False),
    ([_edit("2026-11-09T08:30:00Z")], True),                                    # edited before the merge
    ([{"system": False, "body": "changed the description", "created_at": "2026-11-09T09:30:00Z"}], True),  # a comment
])
def test_a_part_edited_after_its_merge_does_not_count(gw, notes, counts):
    """T15b general review, M1: GitLab lets a Developer edit a merged MR's text. A
    system note dates every edit, and crews cannot delete system notes."""
    forge, calls = gw
    forge.mrs["ee-probe%2Fcalc"].append(_mr(25, "Redmine #7"))
    forge.notes[("ee-probe%2Fcalc", 25)] = notes
    _merge(forge, "ee-probe/calc2", 10)
    assert ("state closed" in calls) is counts


def test_unreadable_notes_leave_the_issue_open(gw):
    forge, calls = gw
    forge.mrs["ee-probe%2Fcalc"].append(_mr(25, "Redmine #7"))
    forge.notes_down = True
    _merge(forge, "ee-probe/calc2", 10)
    assert calls == ["Merged ee-probe/calc2!10. Still open in: ee-probe/calc."]


def test_a_part_whose_merge_commit_is_not_on_the_default_branch_does_not_count(gw):
    """Retargeted after the merge: the MR now says `main`, but its merge commit is
    only on the crew's branch (older GitLab allows the retarget)."""
    forge, calls = gw
    mr = _mr(25, "Redmine #7")
    forge.mrs["ee-probe%2Fcalc"].append(mr)
    forge.branches[mr["merge_commit_sha"]] = ["crew/x"]
    _merge(forge, "ee-probe/calc2", 10)
    assert calls == ["Merged ee-probe/calc2!10. Still open in: ee-probe/calc."]


def test_a_part_retargeted_after_its_merge_does_not_count(gw):
    forge, calls = gw
    forge.mrs["ee-probe%2Fcalc"].append(_mr(25, "Redmine #7"))
    forge.notes[("ee-probe%2Fcalc", 25)] = [{"system": True, "body": "changed target branch from `crew/x` to `main`",
                                             "created_at": "2026-11-09T09:30:00Z"}]
    _merge(forge, "ee-probe/calc2", 10)
    assert calls == ["Merged ee-probe/calc2!10. Still open in: ee-probe/calc."]


@pytest.mark.parametrize("change", ["refs_down", "no_sha"])
def test_an_unknown_merge_commit_leaves_the_issue_open(gw, change):
    forge, calls = gw
    mr = _mr(25, "Redmine #7")
    if change == "no_sha":
        mr["merge_commit_sha"] = None
    forge.refs_down = change == "refs_down"
    forge.mrs["ee-probe%2Fcalc"].append(mr)
    _merge(forge, "ee-probe/calc2", 10)
    assert calls == ["Merged ee-probe/calc2!10. Still open in: ee-probe/calc."]


@pytest.mark.parametrize("body", [
    "changed title from **calc fix** to **calc fix (Redmine #7)**",                                   # GitLab 17
    '<p>changed title from <code class="idiff">calc fix</code> to <code class="idiff">calc fix'
    ' (Redmine #7)</code></p>',                                                                        # GitLab 18
    "changed the description",                                                                         # 17 and 18
    "<p>changed the description</p>",
    "<p>changed target branch from <code>crew/x</code> to <code>main</code></p>",
    "&lt;b&gt;x&lt;/b&gt; ignored",                                                                    # not an edit
])
def test_title_and_description_edit_notes_are_read_from_gitlab_17_and_18(gw, body):
    """T15b general recheck: GitLab 18 wraps the title note in HTML; the anchored match
    runs on the note's text with tags removed and entities unescaped."""
    forge, calls = gw
    forge.mrs["ee-probe%2Fcalc"].append(_mr(25, "Redmine #7"))
    forge.notes[("ee-probe%2Fcalc", 25)] = [{"system": True, "body": body, "created_at": "2026-11-09T09:30:00Z"}]
    _merge(forge, "ee-probe/calc2", 10)
    assert ("state closed" in calls) is body.startswith("&lt;")


def test_t22_parts_merged_by_two_gateways_close_the_issue_once(gw):
    """T22: the merger switch was left on on both gateways (same bundle: same
    binding ids, same merger account). A merges calc, B merges calc2: B's run
    reads A's merge from the forge and closes the issue; nothing is said wrongly
    "still open" after the last part, and A's later run adds nothing."""
    forge, calls = gw
    _merge(forge, "ee-probe/calc", 25)   # on gateway A
    _merge(forge, "ee-probe/calc2", 10)  # on gateway B, in another process
    assert calls == ["Merged ee-probe/calc!25. Still open in: ee-probe/calc2.",
                     "All parts merged (ee-probe/calc, ee-probe/calc2). Closing.", "state closed"]


def test_t22_a_part_merged_by_another_merger_account_does_not_count(gw, monkeypatch):
    """The limit, written in config.md: when the other gateway's merger acts as a
    different account, its merge is not the binding's merger's here, so the
    issue stays open (fail closed) until a person closes it."""
    forge, calls = gw
    forge.mrs["ee-probe%2Fcalc"].append(_mr(25, "fix (Redmine #7)", by="other-merger-bot"))
    _merge(forge, "ee-probe/calc2", 10)
    assert calls == ["Merged ee-probe/calc2!10. Still open in: ee-probe/calc."]
