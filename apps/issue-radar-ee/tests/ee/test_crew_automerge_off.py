"""EE: "Arm auto-merge when green" is OFF for a new crew, wherever EE creates one.

Seen live on GitHub: a crew created with the switch on (the old default) armed
auto-merge on its own pull request, and a repository that asks for no approval
merged it at once. A person may still switch it on for a crew; a crew that
already has it on keeps it. The crew is told what holds for it in every turn.
"""

from __future__ import annotations

import yaml

from kirocrew_ee.issue_radar.backend import crew_runtime_prompt, crew_store, crew_store_records, ee_config

from .test_ee_config import CONFIG, SECRETS, _alpha, _changes, _key, _write, cfg, run  # noqa: F401 - cfg is a fixture
from .test_ee_setup_routes import gw  # noqa: F401 - gw is a fixture


def test_a_new_crew_has_auto_merge_off_and_an_older_record_keeps_what_it_stored(tmp_path):
    made = crew_store.create_crew("o", "r", {"name": "Andromeda"}, tmp_path)
    assert made["auto_merge"] is False
    assert crew_store.read_crew("o", "r", made["id"], tmp_path)["auto_merge"] is False
    # a person's choice: on for this one crew, and it stays on
    on = crew_store.create_crew("o", "r", {"name": "Bellatrix", "auto_merge": True}, tmp_path)
    assert on["auto_merge"] is True
    assert crew_store.read_crew("o", "r", on["id"], tmp_path)["auto_merge"] is True
    updated = crew_store.update_crew("o", "r", made["id"], {"auto_merge": True}, tmp_path)
    assert updated["auto_merge"] is True
    # a record without the key (hand-made, or from another version) reads as off
    assert crew_store_records._coerce_crew({"id": "c_00000001", "name": "Old"})["auto_merge"] is False
    assert crew_store_records._coerce_crew({"id": "c_00000001", "name": "Old", "auto_merge": True})["auto_merge"] is True
    # anything that is not true or false is not a choice
    odd = crew_store.create_crew("o", "r", {"name": "Cassiopeia", "auto_merge": "yes"}, tmp_path)
    assert odd["auto_merge"] is False


def _nudge(tmp_path, forge="github", **crew):
    from kirocrew_ee.issue_radar.backend import provider

    made = crew_store.create_crew("o", "r", {"name": "Andromeda", **crew}, tmp_path)
    key = provider.key_from_parts("o", "r", forge, "github.com" if forge == "github" else "gitlab.example")
    snap = crew_runtime_prompt.build_snapshot("o", "r", made, tmp_path, key)
    return snap, crew_runtime_prompt.compose_nudge(snap)


def test_a_crew_with_the_switch_off_is_told_every_turn_not_to_merge_or_arm_auto_merge(tmp_path):
    snap, nudge = _nudge(tmp_path)
    assert snap["auto_merge"] is False
    assert "Auto-merge: OFF for this crew. Do not merge a PR and do not arm auto-merge on one" in nudge
    assert "the merger or a person merges it, not you." in nudge
    # #455: upstream's merge rule (#31713) is the Never list's clause now.
    assert "never merge a PR yourself or arm auto-merge; leave it for a person to merge. Never edit" in nudge
    assert "Auto-merge: ON" not in nudge


def test_a_crew_a_person_switched_on_is_told_it_may_arm_auto_merge_and_nothing_more(tmp_path):
    snap, nudge = _nudge(tmp_path, auto_merge=True)
    assert snap["auto_merge"] is True and snap["arm_auto_merge"] is True
    assert "Auto-merge: ON for this crew. Arm the code host's auto-merge on your own PR once its checks are green" in nudge
    assert "never merge a PR yourself; arm GitHub's own auto-merge once it is green and mergeable." in nudge
    assert "Auto-merge: OFF" not in nudge and "or arm auto-merge" not in nudge
    assert "Never push to main" in nudge  # the rest of the list is as before
    # security review of !173, B1: a design as a whole always goes through a person, also for this crew
    assert ("Never on a PR from a design's feature branch into the default branch, whoever opened it: "
            "a named person approves that one.") in nudge


def test_on_gitlab_a_crew_is_never_told_to_arm_auto_merge_whatever_its_switch(tmp_path):
    """#455 (D1): upstream's rule. On GitLab `merge_when_pipeline_succeeds` is the merge
    call itself, so the nudge says OFF and the Never list names the flag."""
    snap, nudge = _nudge(tmp_path, forge="gitlab", auto_merge=True)
    assert snap["auto_merge"] is True and snap["arm_auto_merge"] is False
    assert "Auto-merge: OFF for this crew. Do not merge a MR and do not arm auto-merge on one" in nudge
    assert "Auto-merge: ON" not in nudge
    assert "never merge a MR yourself or arm auto-merge (`merge_when_pipeline_succeeds` is a merge)" in nudge


def test_the_brief_never_lets_a_crew_arm_auto_merge_on_a_designs_last_pull_request():
    from kirocrew_ee.issue_radar.backend import crew_runtime_prompt

    brief = " ".join(crew_runtime_prompt._BRIEF_PATH.read_text(encoding="utf-8").split())
    assert ("Never arm it on a PR from a design's feature branch into the default branch, whoever opened it and "
            "whatever the nudge says: a named person approves that one.") in brief


def test_only_an_explicit_true_in_the_record_counts_as_on():
    for value in (None, "true", 1, "yes", [True]):
        nudge = crew_runtime_prompt.compose_nudge({"name": "A", "owner": "o", "repo": "r", "id": "c_1", "auto_merge": value})
        assert "Auto-merge: OFF" in nudge and "do not arm auto-merge" in nudge and "except by arming" not in nudge
    assert "except by arming" not in crew_runtime_prompt.never_block()  # the default of the list itself


def test_the_merge_request_word_follows_the_code_host(tmp_path):
    from kirocrew_ee.issue_radar.backend import provider

    made = crew_store.create_crew("o", "r", {"name": "Andromeda"}, tmp_path)
    key = provider.key_from_parts("o", "r", "gitlab", "gitlab.example")
    nudge = crew_runtime_prompt.compose_nudge(crew_runtime_prompt.build_snapshot("o", "r", made, tmp_path, key))
    assert "Do not merge a MR and do not arm auto-merge on one" in nudge and "never merge a MR yourself or arm" in nudge


def test_the_brief_asks_for_auto_merge_only_when_the_nudge_says_it_is_on():
    """The brief is one text for every crew: its two "arm auto-merge" steps and its
    Never line must point at the nudge, which carries the crew's own switch."""
    brief = " ".join(crew_runtime_prompt.brief_text().split())
    assert "re-arm auto-merge unconditionally" not in brief
    assert "PR approved / mergeable — re-arm auto-merge 6." not in brief
    assert "only when the nudge says auto-merge is ON for you: re-arm auto-merge" in brief
    assert "only when the nudge says auto-merge is ON for you, re-arm auto-merge" in brief
    assert "When the nudge says OFF, never arm it." in brief
    assert "The one exception is arming the code host's auto-merge, and only when the nudge says auto-merge is ON" in brief


def test_a_session_that_carries_the_brief_from_before_is_sent_the_current_one():
    """The old brief told every crew to arm auto-merge, whatever its switch said: a
    running session must not keep only that one."""
    from types import SimpleNamespace

    brief = crew_runtime_prompt.brief_text()
    current = SimpleNamespace(messages=[{"content": brief + "\n\n[crew turn] ..."}])
    assert crew_runtime_prompt.brief_is_present(current) is True
    old = brief + "\n\nAfter resolving a conflict, re-arm auto-merge unconditionally. It is idempotent"
    assert crew_runtime_prompt.brief_is_present(SimpleNamespace(messages=[{"content": old}])) is False
    both = SimpleNamespace(messages=[{"content": old}, {"content": brief}])
    assert crew_runtime_prompt.brief_is_present(both) is True  # sent again once, not on every turn


def test_a_change_of_the_switch_refreshes_what_the_idle_loop_sends(gw, cfg, monkeypatch):  # noqa: F811
    """The armed loop caches its prompt: without a refresh an idle turn would keep
    saying "Auto-merge: ON" after the switch was turned off (and the other way)."""
    from kirocrew_ee.issue_radar.backend import crew_runtime

    refreshed = []

    async def refresh(state, owner, repo, crew, root, key):
        refreshed.append((crew["name"], crew["auto_merge"]))

    monkeypatch.setattr(crew_runtime, "refresh_crew_loop_message", refresh)
    on = "        extra_prompt: \"\"\n        auto_merge: true\n"

    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        refreshed.clear()
        await call("POST", "/config/apply", {"path": str(cfg.path)})  # nothing changed: nothing refreshed
        same = list(refreshed)
        _write(cfg.path, cfg.path.read_text().replace("        extra_prompt: \"\"\n", on), 0o644)
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        switched_on = list(refreshed)
        refreshed.clear()
        _write(cfg.path, cfg.path.read_text().replace("auto_merge: true", "auto_merge: false"), 0o644)
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        return same, switched_on, list(refreshed)

    same, switched_on, switched_off = run(flow)
    assert [r for r in same if r[0] == "Alpha"] == []
    assert ("Alpha", True) in switched_on and ("Alpha", False) in switched_off


# ------------------------------------------------------------------ ee-config: apply, export, import


def test_a_crew_made_by_ee_config_has_auto_merge_off_and_an_export_does_not_name_it(gw, cfg):  # noqa: F811
    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        return await call("GET", "/config/export?format=yaml", accept="application/yaml")

    exported = run(flow)
    assert _alpha()["auto_merge"] is False
    crews = {c["name"]: c for c in yaml.safe_load(exported)["bindings"][0]["crews"]}
    assert "auto_merge" not in crews["Alpha"] and "auto_merge" not in crews["Triage"]


def test_a_file_that_says_on_makes_it_on_and_an_export_carries_it_to_another_gateway(gw, cfg, tmp_path):  # noqa: F811
    _write(cfg.path, cfg.path.read_text().replace("        extra_prompt: \"\"\n", "        extra_prompt: \"\"\n        auto_merge: true\n"), 0o644)

    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        exported = await call("GET", "/config/export?format=yaml", accept="application/yaml")
        out = _write(tmp_path / "elsewhere" / "current.yaml", exported, 0o644)
        return exported, await call("POST", "/config/plan", {"path": str(out)})

    exported, plan = run(flow)
    assert not [s for s in SECRETS if s in exported]
    assert _alpha()["auto_merge"] is True
    crews = {c["name"]: c for c in yaml.safe_load(exported)["bindings"][0]["crews"]}
    assert crews["Alpha"]["auto_merge"] is True and "auto_merge" not in crews["Triage"]
    assert not _changes(plan), _changes(plan)  # applying the export again changes nothing


def test_a_file_without_the_key_leaves_an_existing_crews_choice_alone_and_false_switches_it_off(gw, cfg):  # noqa: F811
    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        alpha = _alpha()
        root = ee_config._scope(_key())
        crew_store.update_crew("ee-probe", "calc", alpha["id"], {"auto_merge": True}, root)  # a person, on the page
        again = await call("POST", "/config/apply", {"path": str(cfg.path)})
        kept = _alpha()["auto_merge"]
        _write(cfg.path, cfg.path.read_text().replace("        extra_prompt: \"\"\n", "        extra_prompt: \"\"\n        auto_merge: false\n"), 0o644)
        off = await call("POST", "/config/apply", {"path": str(cfg.path)})
        return again, kept, off

    again, kept, off = run(flow)
    assert kept is True and not [c for c in _changes(again) if "auto_merge" in (c.get("fields") or [])]
    assert _alpha()["auto_merge"] is False
    assert [c["fields"] for c in _changes(off) if c["kind"] == "crew" and c["op"] == "update"] == [["auto_merge"]]


def test_a_triage_crew_has_no_auto_merge_key(gw, cfg):  # noqa: F811
    _write(cfg.path, cfg.path.read_text().replace("        scope: \"!tier::*\"\n", "        scope: \"!tier::*\"\n        auto_merge: true\n"), 0o644)

    async def flow(call):
        return await call("POST", "/config/plan", {"path": str(cfg.path)}, status=400)

    assert "a triage crew opens no merge request" in str(run(flow))


def test_a_value_that_is_not_true_or_false_is_refused(gw, cfg):  # noqa: F811
    _write(cfg.path, cfg.path.read_text().replace("        extra_prompt: \"\"\n", "        extra_prompt: \"\"\n        auto_merge: \"yes\"\n"), 0o644)

    async def flow(call):
        return await call("POST", "/config/plan", {"path": str(cfg.path)}, status=400)

    out = run(flow)
    assert "auto_merge" in str(out) and "must be true or false" in str(out)


def test_a_change_of_the_writable_labels_or_the_scope_refreshes_what_the_idle_loop_sends(gw, cfg, monkeypatch):  # noqa: F811
    """#146: the scope and the repository's writable labels are in the armed loop's cached prompt."""
    from kirocrew_ee.issue_radar.backend import crew_runtime

    refreshed = []

    async def refresh(state, owner, repo, crew, root, key):
        refreshed.append(crew["name"])

    monkeypatch.setattr(crew_runtime, "refresh_crew_loop_message", refresh)

    async def flow(call):
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        refreshed.clear()
        _write(cfg.path, cfg.path.read_text().replace('crew_writable_labels: ["tier::1"]',
                                                      'crew_writable_labels: ["tier::1", "tier::3"]'), 0o644)
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        labels = list(refreshed)
        refreshed.clear()
        _write(cfg.path, cfg.path.read_text().replace('        scope: "tier::1"\n', '        scope: "tier::2"\n'), 0o644)
        await call("POST", "/config/apply", {"path": str(cfg.path)})
        scope = list(refreshed)
        refreshed.clear()
        await call("POST", "/config/apply", {"path": str(cfg.path)})  # nothing changed: nothing refreshed
        return labels, scope, list(refreshed)

    labels, scope, again = run(flow)
    assert "Alpha" in labels and "Alpha" in scope and again == []
