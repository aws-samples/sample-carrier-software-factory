"""T15: after each merge the merger comments on the Redmine issue and closes it
once every repository in Repos has merged, writing as the merger (its own Redmine
account), not as automation. The e2e found the close recorded as ee-automation."""

from __future__ import annotations

from kirocrew_ee.issue_radar.backend import ee_merger, identity, redmine_tracker

RM = {"kind": "redmine", "url": "http://redmine.test", "project": "ee-multi"}


def test_comments_then_closes_after_the_last_repository_as_the_merger(monkeypatch):
    calls = []
    merged: set[str] = set()  # T15b: what the forge says is merged, read per merge
    monkeypatch.setattr(ee_merger, "_has_merged_ref", lambda host, project, num, since: project in merged)
    monkeypatch.setattr(redmine_tracker, "binding_for", lambda h, o, r: RM)
    monkeypatch.setattr(redmine_tracker, "project_id", lambda b: 1)
    issues = {4: {"repos": ["ee-probe/calc", "ee-probe/calc2"], "project_id": 1},
              8: {"repos": [], "project_id": 9},                  # another project
              9: {"repos": ["ee-probe/calc2"], "project_id": 1}}  # not this repository's

    def detail(b, o, r, n):
        calls.append(("read", identity.current_role(), n))
        return {"number": n, **issues[n]}

    monkeypatch.setattr(redmine_tracker, "get_issue_detail", detail)
    monkeypatch.setattr(redmine_tracker, "add_issue_comment",
                        lambda b, o, r, n, body: calls.append(("comment", identity.current_role(), body)))
    monkeypatch.setattr(redmine_tracker, "set_issue_state",
                        lambda b, o, r, n, state: calls.append(("state", identity.current_role(), state)))

    ee_merger._after_merge({"host": "h", "owner": "ee-probe", "repo": "calc"}, {"iid": 12, "description": "Redmine #4"})
    assert calls == [("read", identity.AUTOMATION, 4),
                     ("comment", identity.MERGER, "Merged ee-probe/calc!12. Still open in: ee-probe/calc2.")]
    calls.clear()
    merged.add("ee-probe/calc")
    ee_merger._after_merge({"host": "h", "owner": "ee-probe", "repo": "calc2"}, {"iid": 3, "title": "fix (Redmine #4)"})
    assert calls == [("read", identity.AUTOMATION, 4),
                     ("comment", identity.MERGER, "All parts merged (ee-probe/calc, ee-probe/calc2). Closing."),
                     ("state", identity.MERGER, "closed")]


def test_an_mr_naming_an_issue_outside_its_repository_closes_nothing(monkeypatch):
    """A crew writes the MR description: `Redmine #n` of another project, or of an
    issue this repository is not part of, is left alone (review of T15)."""
    calls = []
    monkeypatch.setattr(ee_merger, "_has_merged_ref", lambda *a: True)
    monkeypatch.setattr(redmine_tracker, "binding_for", lambda h, o, r: {**RM, "primary": True})
    monkeypatch.setattr(redmine_tracker, "project_id", lambda b: 1)
    monkeypatch.setattr(redmine_tracker, "get_issue_detail", lambda b, o, r, n: {
        8: {"repos": [], "project_id": 9}, 9: {"repos": ["ee-probe/calc2"], "project_id": 1}}[n])
    monkeypatch.setattr(redmine_tracker, "add_issue_comment", lambda *a, **k: calls.append("comment"))
    monkeypatch.setattr(redmine_tracker, "set_issue_state", lambda *a, **k: calls.append("state"))
    ee_merger._after_merge({"host": "h", "owner": "ee-probe", "repo": "calc"},
                           {"iid": 1, "description": "Redmine #8 and Redmine #9"})
    assert calls == []
