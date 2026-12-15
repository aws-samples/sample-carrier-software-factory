"""#585: a crew's question to a person is always visible. The gateway keeps the
needs-human label in step with an item in awaiting-reply, "Needs you" lists the issue
from the item, a refused label write is a setup problem, and a person's removal of the
label wakes the crew. The texts give the crew one rule."""

import asyncio
import re
from pathlib import Path

import pytest

import kirocrew_ee
from kirocrew_ee.issue_radar.backend import crew_question_label as ql
from kirocrew_ee.issue_radar.backend import crew_runtime, crew_store, ee_needs_you, ee_repo_state

LABEL = "crew: needs human"
CREW = {"id": "c_1", "name": "Lyra"}
KEY = type("Key", (), {"owner": "o", "repo": "r", "host": "gitlab.example", "provider": "gitlab"})()


class Forge:
    """The open issues as the code host has them, and its label writes."""

    def __init__(self):
        self.issues = {23: {"number": 23, "labels": ["crew: in progress"], "updated_at": "x", "state": "open"},
                       24: {"number": 24, "labels": [LABEL], "updated_at": "x", "state": "open"}}
        self.writes = []
        self.refuse = None
        self.events = {}

    def write(self, key, crew_id, number, label, add):
        self.writes.append((crew_id, number, label, add))
        if self.refuse:
            return self.refuse
        labels = self.issues[number]["labels"]
        if add and label not in labels:
            labels.append(label)
        if not add and label in labels:
            labels.remove(label)
        return None


@pytest.fixture
def world(monkeypatch, tmp_path):
    forge = Forge()
    items = {"c_1": []}
    answers = []
    skips = {}
    monkeypatch.setattr(crew_store, "read_skips", lambda owner, repo, scope: dict(skips))
    monkeypatch.setattr(crew_store, "read_settings", lambda owner, repo, scope: {"needs_human_label": LABEL})
    monkeypatch.setattr(crew_store, "list_work_items",
                        lambda owner, repo, cid, scope, open_only=True: list(items.get(cid, [])))
    monkeypatch.setattr(crew_store, "record_human_answer",
                        lambda owner, repo, cid, number, actor, at, scope: answers.append((cid, number, actor)))
    monkeypatch.setattr(crew_runtime, "_read_updated_open_issues",
                        lambda key: [dict(i, labels=list(i["labels"])) for i in forge.issues.values()])
    monkeypatch.setattr(crew_runtime, "_read_one_issue", lambda key, n: None)
    monkeypatch.setattr(crew_runtime, "_forge_identity", lambda key: "lyra-bot\nautomation-bot")
    monkeypatch.setattr(crew_runtime, "_list_label_events", lambda key, n: list(forge.events.get(n, [])))
    monkeypatch.setattr(ql, "_write_label", forge.write)
    monkeypatch.setattr(ql, "_now", lambda: "2026-11-30T10:00:00.000000Z")

    def sweep(live=(CREW,)):
        return asyncio.run(ql.keep(None, KEY, list(live), tmp_path))

    sweep.skips = skips
    return forge, items, answers, sweep, tmp_path


def _waiting(number=23, why="Which default: on or off?", at="2026-11-30T09:59:00.000000Z"):
    return {"number": number, "phase": "awaiting-reply", "why": why, "last_progress_at": at}


def test_an_item_in_awaiting_reply_gets_the_label_as_the_crew(world):
    forge, items, _answers, sweep, root = world
    items["c_1"] = [_waiting()]
    assert sweep() == {}
    assert forge.writes == [("c_1", 23, LABEL, True)]
    assert LABEL in forge.issues[23]["labels"] and "crew: in progress" in forge.issues[23]["labels"]
    assert ql.read("o", "r", root)["23"]["own"] is True
    sweep()  # once: the label is there now
    assert len(forge.writes) == 1


def test_the_item_leaving_awaiting_reply_takes_off_only_the_gateways_label(world):
    forge, items, _answers, sweep, root = world
    items["c_1"] = [_waiting()]
    sweep()
    items["c_1"] = [{"number": 23, "phase": "implementing"}]
    sweep()
    assert forge.writes[-1] == ("c_1", 23, LABEL, False)
    assert LABEL not in forge.issues[23]["labels"]
    # #24 carries the label from a person and has no item of the crew: never touched.
    assert LABEL in forge.issues[24]["labels"] and all(w[1] != 24 for w in forge.writes)
    assert ql.read("o", "r", root) == {}


def test_a_label_already_on_the_issue_is_never_the_gateways_to_remove(world):
    forge, items, _answers, sweep, _root = world
    items["c_1"] = [_waiting(24)]
    sweep()
    items["c_1"] = []
    sweep()
    assert forge.writes == [] and LABEL in forge.issues[24]["labels"]


def test_a_refused_label_is_a_setup_problem_and_the_row_is_there_anyway(world, monkeypatch):
    forge, items, _answers, sweep, root = world
    forge.refuse = "403 Forbidden"
    items["c_1"] = [_waiting()]
    sweep()
    assert ql.problems("o", "r", root) == [{"number": 23, "error": "403 Forbidden"}]
    sweep()  # tried again on the next sweep
    assert forge.writes == [("c_1", 23, LABEL, True)] * 2
    entry = {"owner": "o", "repo": "r", "host": "gitlab.example", "provider": "gitlab"}
    monkeypatch.setattr(ee_repo_state.store, "provider_root", lambda **kw: root)
    assert ee_repo_state._question_label_problems(entry) == [{"number": 23, "error": "403 Forbidden"}]
    # "Needs you" reads the item, not the label: the issue is listed with the crew's why.
    issues = [{"number": 23, "state": "open", "title": "V-Sync", "labels": ["crew: in progress", "tier::2"]}]
    tiers = {"design": ["tier::3"], "auto": ["tier::1", "tier::2"]}
    monkeypatch.setattr(ee_needs_you, "_skips", lambda *a: {})
    answer, _design, _finals = ee_needs_you._issue_rows(KEY, root, issues, tiers, LABEL, [(CREW, _waiting())],
                                                        [CREW], {})
    assert [(r["ref"]["number"], r["reason"]) for r in answer] == [(23, "Which default: on or off?")]
    # Without the label the Answer action would be refused (`not_waiting`): the row opens the issue.
    assert answer[0]["action"]["type"] == "open"
    with_label = [{**issues[0], "labels": [*issues[0]["labels"], LABEL]}]
    answer, _design, _finals = ee_needs_you._issue_rows(KEY, root, with_label, tiers, LABEL, [(CREW, _waiting())],
                                                        [CREW], {})
    assert answer[0]["action"]["type"] == "answer"


def test_a_person_removing_the_label_wakes_the_crew(world):
    forge, items, answers, sweep, root = world
    items["c_1"] = [_waiting()]
    sweep()
    forge.issues[23]["labels"].remove(LABEL)
    forge.events[23] = [{"kind": "labeled", "label": {"name": LABEL}, "actor": "lyra-bot",
                         "created_at": "2026-11-30T10:00:01Z"},
                        {"kind": "unlabeled", "label": {"name": LABEL}, "actor": "migh000",
                         "created_at": "2026-11-30T10:05:00Z"}]
    assert sweep() == {"c_1": [(23, "migh000")]}
    assert answers == [("c_1", 23, "migh000")]
    assert len(forge.writes) == 1  # not put back for the answered question
    assert sweep() == {}  # woken once
    # The crew asks again: a newer record of awaiting-reply puts the label back.
    items["c_1"] = [_waiting(at="2026-11-30T11:00:00.000000Z")]
    sweep()
    assert forge.writes[-1] == ("c_1", 23, LABEL, True)


def test_a_removal_under_one_of_the_apps_own_logins_is_no_answer(world):
    forge, items, answers, sweep, _root = world
    items["c_1"] = [_waiting()]
    sweep()
    forge.issues[23]["labels"].remove(LABEL)
    forge.events[23] = [{"kind": "unlabeled", "label": {"name": LABEL}, "actor": "lyra-bot",
                         "created_at": "2026-11-30T10:05:00Z"}]
    assert sweep() == {} and answers == []
    assert forge.writes[-1] == ("c_1", 23, LABEL, True)  # put back: the crew still waits


def test_the_sweep_wakes_the_crew_for_an_answered_question(monkeypatch, tmp_path):
    """crew_runtime.sweep_repo folds the question labels' answers into its human-answered wakes."""
    seen = []

    async def keep(state, key, live, scope):
        seen.append([c["id"] for c in live])
        return {"c_1": [(23, "migh000")]}

    async def no_answers(state, key, live, scope):
        return {}

    async def no_work(state, key, live, scope, held_back):
        return {}, {}

    async def on_sweep(state, key, crews):
        return crews

    async def watchdog(*a, **k):
        return None

    async def wake_and_settle(state, key, crews_by_id, reasons, scope, plan):
        seen.append(reasons)
        return {}

    async def stall_pass(*a, **k):
        return []

    async def stall_commit(*a, **k):
        return None

    from kirocrew_ee.issue_radar.backend import ee_gateway

    monkeypatch.setattr(ql, "keep", keep)
    monkeypatch.setattr(crew_runtime, "detect_human_answers", no_answers)
    monkeypatch.setattr(crew_runtime, "detect_new_work", no_work)
    monkeypatch.setattr(crew_runtime, "watchdog_cycle", watchdog)
    monkeypatch.setattr(crew_runtime, "is_live", lambda c: True)
    monkeypatch.setattr(crew_runtime, "_wake_and_settle", wake_and_settle)
    monkeypatch.setattr(crew_runtime, "_stall_pass", stall_pass)
    monkeypatch.setattr(crew_runtime, "_stall_commit", stall_commit)
    monkeypatch.setattr(ee_gateway, "on_sweep", on_sweep)
    monkeypatch.setattr(crew_store, "list_crews", lambda owner, repo, scope: [CREW])
    monkeypatch.setattr(crew_store, "list_work_items", lambda *a, **k: [])
    app = {"state": object()}
    woken = asyncio.run(crew_runtime.sweep_repo(app, KEY, tmp_path))
    assert woken == {"c_1": [crew_runtime.SIG_HUMAN_ANSWERED]}
    assert seen[-1] == {"c_1": ["#23 human-answered by @migh000"]}


def _root() -> Path:
    return Path(kirocrew_ee.__file__).resolve().parents[4]


def _flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def test_the_prompt_and_the_brief_give_one_rule_for_a_question():
    """#585: both texts say: ask with a recommendation, record awaiting-reply with the reason,
    keep the claim, set no label; the gateway sets and removes it."""
    prompt = _root() / "templates" / "additional-prompt.md"
    if not prompt.is_file():
        pytest.skip("EE installed outside the installer's checkout")
    brief = _flat((Path(ee_needs_you.__file__).with_name("crew_brief.md")).read_text())
    head = _flat(prompt.read_text()).split("Read `scope`")[0]
    for text in (head, brief.split("## When you ask the author")[1].split("## When a human has to decide")[0]):
        assert "recommendation" in text and "`awaiting-reply`" in text
        assert "claim" in text and "set no label" in text.casefold()
        assert "the gateway" in text.casefold()
    # Neither tells a crew to set the label for a question it waits on: rule 1 of "Where you talk"
    # sends a waited-on question to the gateway's label, and only a pass gets the label from the crew.
    rule = brief.split("1. **The tracker is the only channel.**")[1].split("2. **")[0]
    assert "the gateway sets the needs-human label" in rule and "a decision you pass on" in rule
    assert "keep the issue in `awaiting-reply`" not in head


def test_a_pass_after_the_question_keeps_the_label(world):
    """Claude's block on round 1 of !613: the crew asked, then passed the issue to a person.
    The label now marks the pass; the gateway does not take it off."""
    forge, items, _answers, sweep, _root = world
    items["c_1"] = [_waiting()]
    sweep()
    items["c_1"] = []
    sweep.skips["23"] = {"crew_id": "c_1", "scope": "needs-decision"}
    sweep()
    assert forge.writes == [("c_1", 23, LABEL, True)] and LABEL in forge.issues[23]["labels"]


def test_a_label_a_person_put_back_after_answering_stays(world):
    forge, items, _answers, sweep, _root = world
    items["c_1"] = [_waiting()]
    sweep()
    forge.issues[23]["labels"].remove(LABEL)
    forge.events[23] = [{"kind": "unlabeled", "label": {"name": LABEL}, "actor": "migh000",
                         "created_at": "2026-11-30T10:05:00Z"}]
    sweep()  # the answer
    forge.issues[23]["labels"].append(LABEL)  # the person puts it back
    items["c_1"] = [{"number": 23, "phase": "implementing"}]
    sweep()
    assert all(w[3] for w in forge.writes) and LABEL in forge.issues[23]["labels"]


def test_a_removal_the_timeline_does_not_show_yet_changes_nothing(world):
    """An event read that came back empty is no answer, and no reason to put the label back."""
    forge, items, answers, sweep, _root = world
    items["c_1"] = [_waiting()]
    sweep()
    forge.issues[23]["labels"].remove(LABEL)
    assert sweep() == {} and answers == [] and len(forge.writes) == 1
    forge.events[23] = [{"kind": "unlabeled", "label": {"name": LABEL}, "actor": "migh000",
                         "created_at": "2026-11-30T10:05:00Z"}]
    assert sweep() == {"c_1": [(23, "migh000")]}  # read again on the next sweep


def test_a_paused_crews_question_keeps_its_label(world):
    forge, items, _answers, sweep, root = world
    items["c_1"] = [_waiting()]
    sweep()
    sweep(live=[{"id": "c_2", "name": "Vega"}])  # c_1 paused, another crew live
    assert forge.writes == [("c_1", 23, LABEL, True)] and ql.read("o", "r", root)["23"]["own"] is True


def test_a_closed_issue_off_the_page_drops_its_mark_with_no_write(world, monkeypatch):
    """Claude's advisory on round 3 of !613: a marked issue missing from the updated-issues page is
    read on its own; closed, its mark goes and nothing is written to the code host."""
    forge, items, _answers, sweep, root = world
    items["c_1"] = [_waiting()]
    sweep()
    closed = forge.issues.pop(23)
    monkeypatch.setattr(crew_runtime, "_read_one_issue", lambda key, n: {**closed, "state": "closed"} if n == 23 else None)
    items["c_1"] = []
    sweep()
    assert forge.writes == [("c_1", 23, LABEL, True)] and ql.read("o", "r", root) == {}


def test_every_factory_text_leaves_a_waited_on_question_to_the_gateway():
    """The GPT review's block on round 3 of !613: the T2 questions rule in AGENTS.md, its template
    and both triage prompts said "set `crew: needs human`" for a question the crew waits on."""
    root = _root()
    if not (root / "AGENTS.md").is_file():
        pytest.skip("EE installed outside the installer's checkout")
    for name in ("AGENTS.md", "templates/agents-factory-section.md", "templates/triage-prompt.md",
                 ".factory/triage-prompt.md"):
        text = _flat((root / name).read_text())
        assert "then `crew: needs human`." not in text and "in one comment and set `crew: needs human`" not in text, name
        assert "`awaiting-reply`" in text and "the gateway sets `crew: needs human`" in text, name


def test_the_real_writer_adds_and_removes_as_the_crew_and_returns_a_refusal(monkeypatch):
    """The GPT review's advisory on round 3 of !613: one test of the writer itself, with a fake
    code host client, so a role, binding or argument mistake in it fails a test."""
    from kirocrew_ee.issue_radar.backend import identity, provider

    calls = []

    class Client:
        def add_issue_labels(self, owner, repo, number, labels, **kw):
            calls.append(("add", identity.current_role(), identity.current_binding(), owner, repo, number, labels, kw))

        def remove_issue_label(self, owner, repo, number, label, **kw):
            calls.append(("remove", identity.current_role(), identity.current_binding(), owner, repo, number, label, kw))
            raise RuntimeError("403 Forbidden")

    monkeypatch.setattr(provider, "client_for", lambda key: Client())
    monkeypatch.setattr(provider, "call_kwargs", lambda key: {"host": "gitlab.example"})
    monkeypatch.setattr(identity, "binding_for", lambda host, project: "b1" if project == "o/r" else None)
    assert ql._write_label(KEY, "c_1", 23, LABEL, True) is None
    assert ql._write_label(KEY, "c_1", 23, LABEL, False) == "403 Forbidden"
    assert calls == [("add", "crew:c_1", "b1", "o", "r", 23, [LABEL], {"host": "gitlab.example"}),
                     ("remove", "crew:c_1", "b1", "o", "r", 23, LABEL, {"host": "gitlab.example"})]


def test_an_answered_question_leaves_needs_you(world, monkeypatch):
    """The GPT review's advisory on round 4 of !613: once a person answered (took the label off), the
    item still in awaiting-reply is not listed again; a new record of the phase lists it again."""
    forge, items, _answers, sweep, root = world
    items["c_1"] = [_waiting()]
    sweep()
    forge.issues[23]["labels"].remove(LABEL)
    forge.events[23] = [{"kind": "unlabeled", "label": {"name": LABEL}, "actor": "migh000",
                         "created_at": "2026-11-30T10:05:00Z"}]
    sweep()
    issues = [{"number": 23, "state": "open", "title": "V-Sync", "labels": ["crew: in progress", "tier::2"]}]
    tiers = {"design": ["tier::3"], "auto": ["tier::1", "tier::2"]}
    monkeypatch.setattr(ee_needs_you, "_skips", lambda *a: {})
    rows = lambda item: ee_needs_you._issue_rows(KEY, root, issues, tiers, LABEL, [(CREW, item)], [CREW], {})[0]
    assert rows(_waiting()) == []
    assert [r["ref"]["number"] for r in rows(_waiting(at="2026-11-30T11:00:00.000000Z"))] == [23]


def test_a_restart_after_the_label_write_keeps_the_label_the_gateways(world, monkeypatch):
    """The GPT review's block on round 7 of !613: the label was put on, then the save of the mark
    failed (or the gateway stopped). The intent saved before the write makes it the gateway's, so the
    label still comes off when the question ends."""
    forge, items, _answers, sweep, root = world
    items["c_1"] = [_waiting()]
    real_write, calls = ql.write, []

    def failing_second_write(owner, repo, marks, scope=None, probes=None):
        calls.append(dict(marks))
        if len(calls) == 2:
            raise OSError("disk full")
        real_write(owner, repo, marks, scope, probes)

    monkeypatch.setattr(ql, "write", failing_second_write)
    with pytest.raises(OSError):
        sweep()
    assert LABEL in forge.issues[23]["labels"] and ql.read("o", "r", root)["23"]["pending"] is True
    monkeypatch.setattr(ql, "write", real_write)
    sweep()  # after the restart: the label is there and the mark was pending
    assert ql.read("o", "r", root)["23"] == {"crew_id": "c_1", "own": True, "since": "2026-11-30T10:00:00.000000Z"}
    items["c_1"] = []
    sweep()
    assert forge.writes[-1] == ("c_1", 23, LABEL, False) and LABEL not in forge.issues[23]["labels"]


def test_a_pending_add_that_never_landed_is_tried_again(world):
    forge, items, _answers, sweep, root = world
    items["c_1"] = [_waiting()]
    ql.write("o", "r", {"23": {"crew_id": "c_1", "own": True, "pending": True, "since": "2026-11-30T09:00:00.000000Z"}}, root)
    sweep()
    assert forge.writes == [("c_1", 23, LABEL, True)] and LABEL in forge.issues[23]["labels"]
    assert "pending" not in ql.read("o", "r", root)["23"]


def test_issues_off_the_page_are_read_in_turn(world, monkeypatch):
    """The GPT review's block on round 8 of !613: with more waiting issues off the first page than
    one sweep may read, the least recently read go first, so every one is reached."""
    forge, items, _answers, sweep, root = world
    numbers = list(range(100, 100 + ql.MAX_EVENT_READS + 3))
    for n in numbers:
        forge.issues[n] = {"number": n, "labels": ["crew: in progress"], "updated_at": "x", "state": "open"}
    items["c_1"] = [_waiting(n) for n in numbers]
    off = {n: forge.issues.pop(n) for n in numbers}  # none is on the first page
    read_one = []

    def one(key, n):
        read_one.append(n)
        return {**off[n], "labels": list(off[n]["labels"])}

    monkeypatch.setattr(crew_runtime, "_read_one_issue", one)
    clock = iter(range(1, 1000))
    monkeypatch.setattr(ql, "_clock", lambda: float(next(clock)))
    monkeypatch.setattr(ql, "_write_label", lambda key, cid, n, label, add: off[n]["labels"].append(label))
    sweep()
    assert read_one == numbers[:ql.MAX_EVENT_READS]
    read_one.clear()
    sweep()
    assert read_one[:3] == numbers[ql.MAX_EVENT_READS:]  # the ones not read last time come first
    assert set(numbers) <= {int(k) for k in ql.read("o", "r", root)}


def test_a_failed_intent_save_keeps_the_wakes_already_found(world, monkeypatch):
    """The GPT review's advisory on round 8 of !613: an answer found on #23 still wakes the crew when
    saving the intent for a later issue fails; that issue gets no write and is tried next sweep."""
    forge, items, _answers, sweep, root = world
    items["c_1"] = [_waiting()]
    sweep()
    forge.issues[23]["labels"].remove(LABEL)
    forge.events[23] = [{"kind": "unlabeled", "label": {"name": LABEL}, "actor": "migh000",
                         "created_at": "2026-11-30T10:05:00Z"}]
    forge.issues[30] = {"number": 30, "labels": [], "updated_at": "x", "state": "open"}
    items["c_1"] = [_waiting(), _waiting(30)]
    real_write = ql.write

    def refuse_intent(owner, repo, marks, scope=None, probes=None):
        if (marks.get("30") or {}).get("pending"):
            raise OSError("disk full")
        real_write(owner, repo, marks, scope, probes)

    monkeypatch.setattr(ql, "write", refuse_intent)
    assert sweep() == {"c_1": [(23, "migh000")]}
    assert all(w[1] != 30 for w in forge.writes)
    assert ql.read("o", "r", root)["23"]["answered_at"] and "30" not in ql.read("o", "r", root)
