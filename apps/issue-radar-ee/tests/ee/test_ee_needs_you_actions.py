"""Issues plan N3: ``POST /needs-you/answer`` and ``POST /needs-you/tier``.

The routes run on the setup tests' aiohttp server (``run``: the real
``_require_enabled`` and owner gate; every answer is searched for secrets). The
forge is one fake client that records, per call, the role it ran under.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from kirocrew_ee.issue_radar.backend import (
    crew_store,
    ee_creds,
    ee_crew_inbox,
    ee_merger,
    ee_needs_you,
    ee_needs_you_actions as actions,
    ee_setup_routes,
    identity,
    provider,
    routes,
)
from kirocrew_ee.issue_radar.backend.errors import ProviderCliError

from .test_ee_setup_routes import BASE, HOST, OWNER, gw, run  # noqa: F401 - gw is a fixture

NH = "crew: needs human"
REPO = {"owner": "ee-probe", "repo": "calc", "provider": "gitlab", "host": HOST}
ISSUE_URL = f"https://{HOST}/ee-probe/calc/-/issues/7"


class Forge:
    """Issue 7 of ee-probe/calc. ``calls`` is ``(role, what)`` in order."""

    def __init__(self):
        self.labels = ["bug", NH]
        self.repo_labels = ["bug", NH, "tier::1", "tier::2", "tier::3"]
        self.comments: list[str] = []
        self.calls: list[tuple[str, str]] = []
        self.fail: set[str] = set()
        self.error: Exception = ProviderCliError("glab api failed: 500 Internal Server Error")
        self.login = "maria.keller"
        self.remove_lands = True  # False: the forge answers, the label stays (another spelling)
        # What the forge itself says was written, and by whom. A crew asked the question.
        self.timeline: list[dict] = [{"kind": "labeled", "actor": "ee-crew-alpha", "label": {"name": NH}}]

    def _call(self, what):
        self.calls.append((identity.current_role(), what))
        if what.split(":", 1)[0] in self.fail:
            raise self.error

    def _labels(self):
        return [{"name": n} for n in self.labels]

    def get_issue_detail(self, owner, repo, number, **_kw):
        self._call("read")
        return {"number": number, "state": "open", "url": ISSUE_URL, "labels": self._labels()}

    def add_issue_comment(self, owner, repo, number, body, **_kw):
        self._call("comment")
        self.comments.append(body)
        self.timeline.append({"kind": "comment", "id": 900 + len(self.comments), "actor": self.login, "body": body})
        return {"id": 900 + len(self.comments), "url": None}

    def _take_off(self, label):
        self.labels = [n for n in self.labels if n != label]
        self.timeline.append({"kind": "unlabeled", "actor": self.login, "label": {"name": label}})

    def remove_issue_label(self, owner, repo, number, label, **_kw):
        if "remove-after-it-landed" in self.fail:
            self._take_off(label)
            self.fail = {"remove"}
        self._call(f"remove:{label}")
        if self.remove_lands:
            self._take_off(label)
        return self._labels()

    def add_issue_labels(self, owner, repo, number, labels, **_kw):
        self._call("add:" + ",".join(labels))
        self.labels += [n for n in labels if n not in self.labels]
        self.timeline += [{"kind": "labeled", "actor": self.login, "label": {"name": n}} for n in labels]
        return self._labels()

    def get_current_login(self, **_kw):
        self._call("login")
        return self.login

    def list_issue_timeline(self, owner, repo, number, **_kw):
        self._call("timeline")
        return [dict(row) for row in self.timeline]

    def list_repo_labels(self, owner, repo, **_kw):
        self._call("repo-labels")
        return [{"name": n} for n in self.repo_labels]

    def writes(self):
        return [c for c in self.calls if c[1] not in ("read", "repo-labels", "login", "timeline")]


@pytest.fixture
def forge(gw, tmp_path, monkeypatch):  # noqa: F811
    fake = Forge()
    monkeypatch.setattr(provider, "client_for", lambda _key: fake)
    monkeypatch.setattr(routes, "_scope", lambda _key: tmp_path / "store")
    monkeypatch.setattr(routes, "_repo_can_write", lambda _key: True)
    monkeypatch.setattr(actions, "_posted", {})
    monkeypatch.setattr(actions, "_tiered", {})
    monkeypatch.setattr(actions, "_locks", {})
    monkeypatch.setattr(ee_merger, "_past_logins_path", lambda: tmp_path / "own-logins.json")
    gw.connected.add((HOST, "ee-probe", "calc"))
    return fake


def post(path, body, **kw):
    async def flow(call):
        return await call("POST", path, {**REPO, **body}, **kw)

    return run(flow)


def answer(text="Take the second fix.", release=True, comment_id=None, **kw):
    more = {} if comment_id is None else {"comment_id": comment_id}
    return post("/needs-you/answer", {"number": 7, "body": text, "release": release, **more}, **kw)


def restart(monkeypatch):
    """A gateway restart: the module's state is what a new process starts with."""
    for name in ("_posted", "_tiered", "_locks"):
        monkeypatch.setattr(actions, name, {})


def tier(name="tier::1", **kw):
    return post("/needs-you/tier", {"number": 7, "tier": name}, **kw)


# ------------------------------------------------------------------ answer


def test_the_answer_is_posted_as_the_person_and_then_the_label_is_removed(forge):
    assert answer() == {"comment_id": 901, "url": ISSUE_URL, "released": True}
    # Before it is posted the forge is asked whether this answer is there already.
    assert forge.calls == [("operator", "read"), ("operator", "login"), ("operator", "timeline"),
                           ("operator", "comment"), ("operator", f"remove:{NH}")]
    assert forge.comments == ["Take the second fix."] and forge.labels == ["bug"]


def test_ask_the_reporter_posts_the_comment_and_keeps_the_label(forge):
    assert answer("Which version?", release=False) == {"comment_id": 901, "url": ISSUE_URL, "released": False}
    assert forge.calls == [("operator", "read"), ("operator", "comment")] and NH in forge.labels


def test_a_failed_label_removal_says_so_and_the_retry_posts_no_second_comment(forge):
    forge.fail = {"remove"}
    out = answer(status=502)
    assert out["error"] == "comment_posted_label_kept" and (out["comment_id"], out["url"]) == (901, ISSUE_URL)
    assert NH in out["message"] and forge.comments == ["Take the second fix."] and NH in forge.labels
    forge.fail = set()
    assert answer() == {"comment_id": 901, "url": ISSUE_URL, "released": True, "already_posted": True}
    assert forge.comments == ["Take the second fix."] and forge.labels == ["bug"]
    assert actions._posted == {}


def test_a_changed_answer_is_posted_and_an_unchanged_one_never_twice(forge, monkeypatch):
    forge.fail = {"remove"}
    answer(status=502)
    assert answer("No, the first one.", status=502)["comment_id"] == 902
    # Later than this process remembers: the forge still says the answer is there.
    monkeypatch.setattr(actions, "RETRY_SECS", 0)
    out = answer("No, the first one.", status=502)
    assert (out["comment_id"], out["already_posted"]) == (902, True)
    assert len(forge.comments) == 2


def test_a_retry_without_the_comment_id_after_a_gateway_restart_posts_no_second_comment(forge, monkeypatch):
    """Today's page, an older tab, a script: none of them sends ``comment_id``."""
    half_done(forge, monkeypatch)
    assert answer() == {"comment_id": 901, "url": ISSUE_URL, "released": True, "already_posted": True}
    assert forge.calls == [("operator", "read"), ("operator", "login"), ("operator", "timeline"),
                           ("operator", f"remove:{NH}")]
    assert forge.comments == ["Take the second fix."] and forge.labels == ["bug"]


def test_a_retry_without_the_comment_id_whose_removal_fails_again_says_it_was_there(forge, monkeypatch):
    half_done(forge, monkeypatch)
    forge.fail = {"remove"}
    out = answer(status=502)
    assert (out["error"], out["comment_id"], out["already_posted"]) == ("comment_posted_label_kept", 901, True)
    assert forge.comments == ["Take the second fix."]


def test_the_same_words_to_a_new_question_are_posted_also_while_the_gateway_remembers_the_first(forge):
    forge.fail = {"remove"}
    assert answer("Yes.", status=502)["comment_id"] == 901  # remembered for 15 minutes
    forge.fail = set()
    forge._take_off(NH)  # the person took the label off on the code host; the crew asks again
    forge.labels.append(NH)
    forge.timeline.append({"kind": "labeled", "actor": "ee-crew-alpha", "label": {"name": NH}})
    assert answer("Yes.") == {"comment_id": 902, "url": ISSUE_URL, "released": True}


def test_a_comment_the_forges_list_does_not_show_yet_is_not_posted_again(forge):
    """Only here does what this process remembers decide."""
    forge.fail = {"remove"}
    answer(status=502)
    forge.fail = set()
    del forge.timeline[-1]  # the forge's list lags its own write
    assert answer() == {"comment_id": 901, "url": ISSUE_URL, "released": True, "already_posted": True}
    assert forge.comments == ["Take the second fix."]


def test_another_label_put_on_after_the_answer_does_not_make_it_an_old_one(forge, monkeypatch):
    half_done(forge, monkeypatch)
    forge.timeline.append({"kind": "labeled", "actor": "ee-triage", "label": {"name": "tier::2"}})
    assert answer()["already_posted"] is True and len(forge.comments) == 1


def test_a_forge_that_hides_its_label_events_is_a_forge_that_did_not_say(forge, monkeypatch):
    """GitLab's reader gives no label events when that read failed. A comment with
    these words may then answer an earlier question: nothing is posted and nothing
    is removed, unless the request names the comment."""
    comment_id = half_done(forge, monkeypatch)
    forge.timeline = [row for row in forge.timeline if row["kind"] == "comment"]
    assert answer(status=502)["error"] == "comment_not_checked"
    assert forge.writes() == [] and NH in forge.labels and len(forge.comments) == 1
    assert answer(comment_id=comment_id)["released"] is True and len(forge.comments) == 1


def test_a_line_that_starts_with_a_slash_is_compared_where_the_forge_keeps_it():
    half = "Take the second fix.\n/cc the release notes"
    assert actions._plain(half, False) != actions._plain("Take the second fix.", False)
    assert actions._plain(half, True) == actions._plain("Take the second fix.", True)
    assert actions._plain("/close", True) == ""  # and a text of such lines only is never "already there"


def test_the_same_words_to_a_new_question_are_posted(forge, monkeypatch):
    assert answer("Yes.") == {"comment_id": 901, "url": ISSUE_URL, "released": True}
    restart(monkeypatch)
    forge.labels.append(NH)  # the crew asks again
    forge.timeline.append({"kind": "labeled", "actor": "ee-crew-alpha", "label": {"name": NH}})
    assert answer("Yes.") == {"comment_id": 902, "url": ISSUE_URL, "released": True}
    assert forge.comments == ["Yes.", "Yes."] and forge.labels == ["bug"]


@pytest.mark.parametrize("how", ["foreign", "edited", "another-kind"])
def test_only_the_persons_own_unchanged_comment_counts_as_the_answer(forge, monkeypatch, how):
    half_done(forge, monkeypatch)
    if how == "foreign":  # the same words by someone else
        forge.timeline[-1]["actor"] = "ee-crew-alpha"
    if how == "edited":
        forge.timeline[-1]["body"] = "Take the second fix. Or the third."
    if how == "another-kind":
        forge.timeline[-1]["kind"] = "review_comment"
    assert answer() == {"comment_id": 902, "url": ISSUE_URL, "released": True}
    assert len(forge.comments) == 2


@pytest.mark.parametrize("how", ["timeline", "login", "no-login"])
@pytest.mark.parametrize("first", [True, False])
def test_an_answer_is_not_posted_when_the_forge_does_not_say_whether_it_is_there(forge, monkeypatch, how, first):
    if not first:
        half_done(forge, monkeypatch)
    forge.fail = {how}
    if how == "no-login":
        forge.login = None
    before = list(forge.comments)
    out = answer(status=502)
    assert out["error"] == "comment_not_checked" and "nothing was posted" in out["message"]
    assert forge.writes() == [] and forge.comments == before and NH in forge.labels


def half_done(forge, monkeypatch):
    """The comment is posted, the label stayed, the gateway restarted."""
    forge.fail = {"remove"}
    out = answer(status=502)
    assert out["error"] == "comment_posted_label_kept" and "not posted a second time" in out["message"]
    restart(monkeypatch)
    forge.fail = set()
    del forge.calls[:]
    return out["comment_id"]


def test_a_half_done_answer_is_finished_after_a_gateway_restart_without_a_second_comment(forge, monkeypatch):
    comment_id = half_done(forge, monkeypatch)
    assert answer(comment_id=comment_id) == {"comment_id": 901, "url": ISSUE_URL, "released": True,
                                             "already_posted": True}
    # Checked on the forge before anything is written; then only the label.
    assert forge.calls == [("operator", "read"), ("operator", "login"), ("operator", "timeline"),
                           ("operator", f"remove:{NH}")]
    assert forge.comments == ["Take the second fix."] and forge.labels == ["bug"]
    # Sent once more (the answer was lost on the way): done, nothing written.
    del forge.calls[:]
    assert answer(comment_id=comment_id)["released"] is True and forge.writes() == []


def test_a_retry_whose_removal_fails_again_carries_the_same_comment(forge, monkeypatch):
    comment_id = half_done(forge, monkeypatch)
    forge.fail = {"remove"}
    out = answer(comment_id=comment_id, status=502)
    assert (out["error"], out["comment_id"], out["url"]) == ("comment_posted_label_kept", 901, ISSUE_URL)
    assert forge.comments == ["Take the second fix."]


def test_the_forge_may_have_stored_other_line_ends(forge, monkeypatch):
    forge.fail = {"remove"}
    comment_id = answer("One.\nTwo.", status=502)["comment_id"]
    restart(monkeypatch)
    forge.fail, forge.timeline[-1]["body"] = set(), "One.\r\nTwo.\n"
    assert answer("One.\nTwo.", comment_id=comment_id)["released"] is True and len(forge.comments) == 1


def test_a_quick_action_line_the_forge_took_out_of_the_note_does_not_lose_the_answer(forge, monkeypatch):
    forge.fail = {"remove"}
    comment_id = answer("Take the second fix.\n/assign me", status=502)["comment_id"]
    restart(monkeypatch)
    forge.fail, forge.timeline[-1]["body"] = set(), "Take the second fix."
    assert answer("Take the second fix.\n/assign me", comment_id=comment_id)["released"] is True
    assert len(forge.comments) == 1


def test_a_comment_the_forge_gave_no_id_is_still_not_posted_twice(forge, monkeypatch):
    def no_id(owner, repo, number, body, **_kw):
        forge.comments.append(body)
        forge.timeline.append({"kind": "comment", "id": None, "actor": forge.login, "body": body})
        return {"id": None}

    monkeypatch.setattr(forge, "add_issue_comment", no_id)
    forge.fail = {"remove"}
    assert answer(status=502)["comment_id"] is None
    restart(monkeypatch)
    forge.fail = set()
    assert answer() == {"comment_id": None, "url": ISSUE_URL, "released": True, "already_posted": True}
    assert len(forge.comments) == 1


@pytest.mark.parametrize("how", ["no-such-id", "another-issue", "foreign", "edited", "other-text", "not-a-comment",
                                 "asked-again"])
def test_a_comment_id_that_is_not_this_answer_posts_nothing_and_keeps_the_label(forge, monkeypatch, how):
    comment_id = half_done(forge, monkeypatch)
    text = "Take the second fix."
    if how == "no-such-id":
        comment_id = 555
    if how == "another-issue":  # the person's own comment, same text, on issue 8: not in this timeline
        comment_id, forge.timeline = 801, []
    if how == "foreign":  # someone else's comment with the same words
        forge.timeline = [{"kind": "comment", "id": 901, "actor": "ee-crew-alpha", "body": text}]
    if how == "edited":
        forge.timeline[-1]["body"] = "Take the second fix. Or the third."
    if how == "other-text":
        text = "Close it."
    if how == "not-a-comment":  # an event of another kind with that id
        forge.timeline = [{"kind": "labeled", "id": 901, "actor": "maria.keller", "body": text, "label": {"name": NH}}]
    if how == "asked-again":  # the crew took the answer and asks a second question: the old answer is not it
        forge.timeline += [{"kind": "unlabeled", "actor": "maria.keller", "label": {"name": NH}},
                           {"kind": "labeled", "actor": "ee-crew-alpha", "label": {"name": NH}}]
    out = answer(text, comment_id=comment_id, status=409)
    assert out["error"] == "comment_not_matched" and "nothing was posted" in out["message"]
    assert forge.writes() == [] and forge.comments == ["Take the second fix."] and NH in forge.labels


@pytest.mark.parametrize("how", ["timeline", "login", "no-login"])
def test_a_forge_that_does_not_answer_the_check_posts_nothing(forge, monkeypatch, how):
    comment_id = half_done(forge, monkeypatch)
    forge.fail = {how}
    if how == "no-login":
        forge.login = None
    out = answer(comment_id=comment_id, status=502)
    assert out["error"] == "comment_not_checked" and "nothing was posted" in out["message"]
    assert forge.writes() == [] and forge.comments == ["Take the second fix."] and NH in forge.labels


def test_a_comment_id_never_posts_also_when_this_process_remembers_another_answer(forge):
    forge.fail = {"remove"}
    answer(status=502)
    forge.fail = set()
    assert answer(comment_id=555, status=409)["error"] == "comment_not_matched"
    assert len(forge.comments) == 1 and NH in forge.labels


def test_nothing_of_a_half_done_action_is_written_to_a_file(forge, tmp_path, monkeypatch):
    forge.fail = {"remove"}
    answer("A sentence only this test writes.", status=502)
    forge.labels = ["bug", NH]
    tier(status=502)
    for path in tmp_path.rglob("*"):
        if path.is_file():
            assert b"only this test writes" not in path.read_bytes(), path


@pytest.mark.parametrize("error", [ee_creds.CredentialError("credential_unreadable", "gone"), OSError("disk")])
def test_any_failure_of_the_removal_still_names_the_posted_comment(forge, error):
    forge.fail, forge.error = {"remove"}, error
    out = answer(status=502)
    assert (out["error"], out["comment_id"]) == ("comment_posted_label_kept", 901)
    out = tier(status=502)
    assert out["error"] == "tier_set_label_kept" and "tier::1 is set" in out["message"]


def test_a_removal_that_was_reported_failed_but_landed_is_answered_as_released(forge):
    forge.fail = {"remove-after-it-landed"}
    assert answer(status=502)["error"] == "comment_posted_label_kept"
    forge.fail = set()
    assert answer() == {"comment_id": 901, "url": ISSUE_URL, "released": True}
    assert forge.comments == ["Take the second fix."] and actions._posted == {}
    assert answer(status=409)["error"] == "not_waiting"


def test_the_label_is_removed_by_the_spelling_on_the_issue_and_a_removal_that_did_nothing_is_a_failure(forge):
    forge.labels = ["bug", "Crew: Needs Human"]
    assert answer()["released"] is True
    assert forge.writes()[-1] == ("operator", "remove:Crew: Needs Human") and forge.labels == ["bug"]
    forge.labels, forge.remove_lands = ["bug", NH], False
    assert answer(status=502)["error"] == "comment_posted_label_kept"
    assert tier(status=502)["error"] == "tier_set_label_kept"


def test_an_issue_that_no_longer_waits_gets_no_comment(forge):
    forge.labels = ["bug"]
    assert answer(status=409)["error"] == "not_waiting"
    assert answer(release=False, status=409)["error"] == "not_waiting"
    assert forge.writes() == []


def test_a_comment_the_forge_refused_changes_nothing(forge):
    forge.fail = {"comment"}
    assert answer(status=502)["error"] == "forge_error"
    assert forge.writes() == [("operator", "comment")] and NH in forge.labels and actions._posted == {}


@pytest.mark.parametrize("body,code", [
    ({"number": 7, "body": "  ", "release": True}, "body_required"),
    ({"number": 7, "body": ["x"], "release": True}, "body_required"),
    ({"number": 7, "release": True}, "body_required"),
    ({"number": 7, "body": "x" * 65_537, "release": True}, "bad_request"),
    ({"number": 7, "body": "x"}, "bad_request"),
    ({"number": 7, "body": "x", "release": "true"}, "bad_request"),
    ({"number": True, "body": "x", "release": True}, "bad_request"),
    ({"number": 0, "body": "x", "release": True}, "bad_request"),
    ({"number": 10**12, "body": "x", "release": True}, "bad_request"),
    ({"number": "7", "body": "x", "release": True}, "bad_request"),
    *[({"number": 7, "body": "x", "release": True, "comment_id": bad}, "bad_request")
      for bad in ("901", True, 0, -1, 1.5, 2**63, [901], {"id": 901})],
    ({"number": 7, "body": "x", "release": False, "comment_id": 901}, "bad_request"),
])
def test_a_malformed_answer_is_refused_before_any_forge_call(forge, body, code):
    assert post("/needs-you/answer", body, status=400)["error"] == code
    assert forge.calls == []


# -------------------------------------------------------------------- tier


def test_the_tier_is_set_as_the_person_and_then_the_label_is_removed(forge):
    out = tier("tier::2")
    assert [lab["name"] for lab in out["labels"]] == ["bug", "tier::2"]
    assert forge.writes() == [("operator", "add:tier::2"), ("operator", f"remove:{NH}")]
    assert {role for role, _what in forge.calls} == {"operator"}


def test_an_issue_without_the_needs_human_label_only_gets_the_tier(forge):
    forge.labels = ["bug"]
    assert [lab["name"] for lab in tier()["labels"]] == ["bug", "tier::1"]
    assert forge.writes() == [("operator", "add:tier::1")]


@pytest.mark.parametrize("name", ["bug", "tier::4", "tier::9", NH, "", None, ["tier::1"]])
def test_only_a_tier_label_the_repository_has_is_accepted(forge, name):
    # "tier::4" is a default tier name, but this repository has no such label.
    assert tier(name, status=400)["error"] == "not_a_tier"
    assert forge.writes() == []


def test_an_issue_that_has_a_tier_is_refused(forge):
    forge.labels = ["bug", "tier::3"]
    assert tier("tier::1", status=409)["error"] == "already_tiered"
    assert tier("tier::3", status=409)["error"] == "already_tiered"  # nothing is half-done here
    assert forge.writes() == []


def test_a_tier_someone_else_set_is_never_taken_for_the_persons(forge):
    """A triage crew may write tier labels: its tier plus the needs-human label is
    not this action half-done, so the label is not removed as if the person had tiered."""
    forge.labels = ["bug", NH, "tier::1"]
    forge.timeline = [{"kind": "labeled", "actor": "ee-triage", "label": {"name": "tier::1"}}]
    assert tier("tier::1", status=409)["error"] == "already_tiered"
    assert forge.writes() == [] and NH in forge.labels
    # The person had set it, then a crew took it off and put it on again: the newest addition counts.
    forge.timeline = [{"kind": "labeled", "actor": "maria.keller", "label": {"name": "tier::1"}},
                      {"kind": "unlabeled", "actor": "ee-triage", "label": {"name": "tier::1"}},
                      {"kind": "labeled", "actor": "ee-triage", "label": {"name": "tier::1"}}]
    assert tier("tier::1", status=409)["error"] == "already_tiered"
    assert forge.writes() == [] and NH in forge.labels


def test_a_failed_label_removal_is_finished_by_the_same_call_again(forge):
    forge.fail = {"remove"}
    out = tier("tier::1", status=502)
    assert out["error"] == "tier_set_label_kept" and "tier::1 is set" in out["message"]
    assert (out["tier"], out["label"]) == ("tier::1", NH) and "forge_error" not in json.dumps(out)
    assert forge.labels == ["bug", NH, "tier::1"]
    forge.fail = set()
    out = tier("tier::2", status=409)
    assert out["error"] == "already_tiered" and "still waits for an answer" in out["message"]
    del forge.calls[:]
    assert [lab["name"] for lab in tier("tier::1")["labels"]] == ["bug", "tier::1"]
    assert forge.writes() == [("operator", f"remove:{NH}")] and actions._tiered == {}
    assert ("operator", "timeline") not in forge.calls  # this process remembered its own tier


def test_a_half_set_tier_is_finished_after_a_gateway_restart(forge, monkeypatch):
    """The forge's label events say who put the tier on; nothing is remembered."""
    forge.fail = {"remove"}
    assert tier("tier::1", status=502)["error"] == "tier_set_label_kept"
    restart(monkeypatch)
    assert tier("tier::1", status=502)["error"] == "tier_set_label_kept"  # still failing: the same answer
    restart(monkeypatch)
    forge.fail = set()
    del forge.calls[:]
    assert [lab["name"] for lab in tier("tier::1")["labels"]] == ["bug", "tier::1"]
    assert forge.writes() == [("operator", f"remove:{NH}")]
    assert [what for _role, what in forge.calls][-3:] == ["login", "timeline", f"remove:{NH}"]
    assert {role for role, _what in forge.calls} == {"operator"}


@pytest.mark.parametrize("how", ["timeline", "login", "no-login", "no-events"])
def test_a_tier_whose_setter_the_forge_does_not_name_changes_nothing(forge, monkeypatch, how):
    forge.fail = {"remove"}
    tier("tier::1", status=502)
    restart(monkeypatch)
    forge.fail = {how}
    if how == "no-login":
        forge.login = None
    if how == "no-events":  # a GitLab that serves no label events
        forge.timeline = []
    del forge.calls[:]
    out = tier("tier::1", status=502)
    assert out["error"] == "tier_not_checked" and "nothing was changed" in out["message"]
    assert "send one to hand it back" in out["message"]
    assert forge.writes() == [] and forge.labels == ["bug", NH, "tier::1"]


def test_the_persons_older_tier_on_an_issue_that_was_asked_about_again_is_not_half_done(forge):
    forge.labels = ["bug", NH, "tier::1"]
    forge.timeline = [{"kind": "labeled", "actor": "maria.keller", "label": {"name": "tier::1"}},
                      {"kind": "labeled", "actor": "ee-crew-alpha", "label": {"name": NH}}]
    out = tier("tier::1", status=409)
    assert out["error"] == "already_tiered" and "still waits for an answer" in out["message"]
    assert forge.writes() == [] and NH in forge.labels


@pytest.mark.parametrize("restarted", [False, True])
def test_a_tier_removal_that_was_reported_failed_but_landed_is_answered_as_done(forge, monkeypatch, restarted):
    forge.fail = {"remove-after-it-landed"}
    assert tier("tier::1", status=502)["error"] == "tier_set_label_kept"
    if restarted:
        restart(monkeypatch)
    forge.fail = set()
    del forge.calls[:]
    assert [lab["name"] for lab in tier("tier::1")["labels"]] == ["bug", "tier::1"]
    assert forge.writes() == [] and actions._tiered == {}


def test_a_tier_the_forge_refused_leaves_the_issue_waiting(forge):
    forge.fail = {"add"}
    assert tier(status=502)["error"] == "forge_error"
    assert forge.labels == ["bug", NH] and forge.writes() == [("operator", "add:tier::1")]


def test_the_tiers_in_force_are_the_ones_the_needs_you_list_reads(forge, monkeypatch):
    """``ee_needs_you.tiers_for``: factory.yml, else the ``tiers`` setting, else the defaults."""
    monkeypatch.setattr(ee_needs_you, "tiers_for", lambda _key: {"auto": ["size:S"], "design": ["size:L"], "part": "size:S"})
    forge.repo_labels += ["size:S", "size:L"]
    assert tier("tier::1", status=400)["error"] == "not_a_tier"  # a default name, not in force here
    assert [lab["name"] for lab in tier("size:L")["labels"]] == ["bug", "size:L"]


# ----------------------------------------------------------- who may call

PATHS = ["/needs-you/answer", "/needs-you/tier"]
BODY = {"number": 7, "body": "x", "release": True, "tier": "tier::1"}


@pytest.mark.parametrize("caller", ["crew", "app", "allowlisted-channel-user"])
@pytest.mark.parametrize("path", PATHS)
def test_only_the_owner_reaches_the_actions(forge, caller, path):
    out = post(path, BODY, caller=caller, status=403)
    assert "owner_only" in (out.get("code"), out.get("error"))
    assert forge.calls == []


@pytest.mark.parametrize("path", PATHS)
def test_an_agent_session_acting_for_the_owner_is_refused(forge, path):
    """The ee-crew inbox replays a crew's request with the owner's identity and marks
    it ``kirocrew_agent_session``; the mark alone refuses it."""

    @web.middleware
    async def as_agent(request, handler):
        request["user"], request["app"], request["kirocrew_agent_session"] = OWNER, "", "crew-c_1"
        return await handler(request)

    async def main():
        app = web.Application(middlewares=[as_agent])
        app["state"] = SimpleNamespace(owner_id=OWNER)
        ee_setup_routes.register_routes(app)
        async with TestClient(TestServer(app)) as client:
            resp = await client.post(BASE + path, json={**REPO, **BODY})
            return resp.status, await resp.json()

    status, out = asyncio.run(main())
    assert (status, out["error"]) == (403, "owner_only") and forge.calls == []


@pytest.mark.parametrize("content_type", ["text/plain", "application/x-www-form-urlencoded", "multipart/form-data"])
@pytest.mark.parametrize("path", PATHS)
def test_a_cross_site_form_cannot_trigger_an_action(forge, path, content_type):
    """A page of another site can send only these content types without a preflight."""
    assert post(path, BODY, content_type=content_type, status=415)["error"] == "json_required"
    assert forge.calls == []


def test_the_actions_are_not_agent_routes():
    import kirocrew_ee

    ours = {f"{method} {path}" for method, path, *_ in actions.ROUTES}
    assert ours == {"POST /needs-you/answer", "POST /needs-you/tier"}
    assert not {(m, p) for m, p, *_ in actions.ROUTES} & set(ee_crew_inbox.ROUTES)
    manifest = Path(kirocrew_ee.__file__).resolve().parents[2] / "app" / "issue-radar-ee" / "app.json"
    if manifest.is_file():
        assert not ours & set(json.loads(manifest.read_text())["agentRoutes"])


@pytest.mark.parametrize("path", PATHS)
def test_a_person_whose_token_is_not_on_this_gateway_is_refused(forge, path):
    ee_creds.save_roles({"credentials": {"op": {"kind": ee_creds.NOT_CARRIED}}, "bindings": {},
                         "forges": {"nw": {"kind": "gitlab", "host": HOST, "roles": {"operator": "op"}}}})
    assert post(path, BODY, status=409)["error"] == "credential_not_carried"
    assert forge.calls == []


@pytest.mark.parametrize("path", PATHS)
def test_a_sign_in_that_is_one_of_the_apps_accounts_is_not_the_person(forge, tmp_path, path):
    """No credential of the person's: the computer's own sign-in acts."""
    (tmp_path / "own-logins.json").write_text(json.dumps({"hosts": {HOST: ["ee-automation", "ee-crew-alpha"]}}))
    forge.login = "EE-Automation"
    assert post(path, BODY, status=409)["error"] == "operator_is_app_account"
    assert forge.calls == [("operator", "login")]
    forge.login = "maria.keller"  # a person's sign-in goes on
    post(path, BODY)
    forge.fail, forge.labels = {"login"}, ["bug", NH]  # a sign-in that cannot be read: not refused as an app account
    del forge.calls[:]
    if path.endswith("/answer"):  # but an answer needs the login to see that it is not posted twice
        assert post(path, BODY, status=502)["error"] == "comment_not_checked" and not forge.writes()
    else:
        post(path, BODY)
        assert ("operator", "login") in forge.calls and forge.writes()


def test_a_person_with_a_credential_of_their_own_is_not_asked_who_signed_in(forge, tmp_path):
    (tmp_path / "own-logins.json").write_text(json.dumps({"hosts": {HOST: ["ee-automation"]}}))
    secrets = tmp_path / "s"
    secrets.mkdir()
    (secrets / "op").write_text("glpat-op-0001")
    (secrets / "op").chmod(0o600)
    ee_creds.save_roles({"secret_dirs": [str(secrets)], "bindings": {},
                         "credentials": {"op": {"kind": "file", "path": str(secrets / "op")}},
                         "forges": {"nw": {"kind": "gitlab", "host": HOST, "roles": {"operator": "op"}}}})
    # "Ask the reporter": an answer that hands the issue back reads the login for another reason.
    assert answer(release=False)["released"] is False and ("operator", "login") not in forge.calls


@pytest.mark.parametrize("path", PATHS)
def test_a_repository_that_is_not_connected_or_is_read_only_is_refused(forge, gw, monkeypatch, path):  # noqa: F811
    monkeypatch.setattr(routes, "_repo_can_write", lambda _key: None)  # unknown is refused too
    assert post(path, BODY, status=403)["error"] == "repo_read_only"
    gw.connected.clear()
    assert post(path, BODY, status=404)["error"] == "repo_not_connected"
    assert forge.calls == []


def test_the_needs_human_label_is_the_repositorys_own(forge, tmp_path):
    crew_store.write_settings("ee-probe", "calc", {"needs_human_label": "needs: maintainer"}, tmp_path / "store")
    assert answer(status=409)["error"] == "not_waiting"  # "crew: needs human" is just a label here
    forge.labels = ["bug", "needs: maintainer"]
    assert answer()["released"] is True and forge.labels == ["bug"]
