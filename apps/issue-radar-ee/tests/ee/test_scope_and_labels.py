"""EE U4: crew scope in code (with negation) and per-repo writable labels; U1 multi-login."""

from __future__ import annotations

import pytest

from kirocrew_ee.issue_radar.backend import (
    crew_routes,
    crew_runtime,
    crew_runtime_prompt,
    crew_store,
)


@pytest.mark.parametrize(
    ("scope", "labels", "ok"),
    [
        ([], set(), True),
        (["bug"], {"bug"}, True),
        (["bug"], set(), False),
        (["!tier::*"], set(), True),
        (["!tier::*"], {"tier::2"}, False),
        (["tier::1", "!crew: in progress"], {"tier::1"}, True),
        (["tier::1", "!crew: in progress"], {"tier::1", "crew: in progress"}, False),
        (["Bug"], {"bug"}, True),
        # #47: one entry of alternatives is "any of"; the entries are still "all of".
        (["tier:T1 || tier:T2"], {"tier:t1"}, True),
        (["tier:T1 || tier:T2"], {"tier:t2", "bug"}, True),
        (["tier:T1 || tier:T2"], {"tier:t3"}, False),
        (["tier:T1 || tier:T2"], set(), False),
        (["tier:T1 || tier:T2", "bug"], {"tier:t1"}, False),           # mixed with a plain entry
        (["tier:T1 || tier:T2", "bug"], {"tier:t1", "bug"}, True),
        (["tier:T1 || tier:T2", "!crew: in progress"], {"tier:t2", "crew: in progress"}, False),
        (["tier::1 || area::*"], {"area::ui"}, True),                    # a prefix inside any-of
        (["tier::1 || area::*"], {"kind::bug"}, False),
        (["!tier:* || urgent"], set(), True),                            # a negation inside any-of
        (["!tier:* || urgent"], {"tier:t1"}, False),
        (["!tier:* || urgent"], {"tier:t1", "urgent"}, True),
        (["needs: review || good first issue"], {"good first issue"}, True),  # spaces and colons
        (["a || b", "c || d"], {"a", "d"}, True),                      # two groups: one of each
        (["a || b", "c || d"], {"a", "b"}, False),
        ([" || "], {"x"}, True),                                         # no alternatives: no constraint
        (["a ||  || b"], {"b"}, True),                                   # an empty alternative is skipped
        (["a||b"], {"a"}, False),                                        # not the separator: one odd label name
        (["a||b"], {"a||b"}, True),
    ],
)
def test_scope_allows(scope, labels, ok):
    assert crew_routes.scope_allows(scope, labels) is ok


@pytest.mark.parametrize(
    ("scope", "why"),
    [
        # the beta tester's config; a `key:value` family is exclusive by convention only: "if"
        (["tier:T1", "tier:T2"], "`tier:T1` and `tier:T2` are both required; if an issue carries one `tier:` label"),
        # a `key::value` family is exclusive for certain
        (["tier::1", "tier::2"], "`tier::1` and `tier::2` are both required, and an issue carries one `tier::` label"),
        (["Tier:T1", "tier:t2"], "`Tier:T1` and `tier:t2` are both required"),  # capitals: one family, names as typed
        (["tier:T1", "TIER:t1"], None),                         # the same label in other capitals
        (["bug", "!bug"], "excludes it"),
        (["tier:T1", "!tier:*"], "excludes it"),
        (["tier:T1 || tier:T2", "!tier:*"], "none of"),        # any-of against all-of
        (["tier:T1", "!tier:T1 || tier:T2"], "none of"),
        (["tier:T1 || tier:T2"], None),                         # what the tester meant
        (["tier:T1", "tier:T1"], None),                         # the same label twice
        (["bug", "ui"], None),                                  # no family: both can be on an issue
        (["needs: review", "needs: design"], "if an issue carries one `needs:` label"),  # may be valid: "if"
        (["tier:T1 || tier:T1", "!tier:*"], "none of `tier:T1` can match"),  # a repeated alternative is named once
        (["a || b", "!a || !b"], None),                         # two any-of entries are not checked against each other
        (["tier:T1", "tier:*"], None),
        (["tier:T1 || bug", "tier:T2"], None),                  # `bug` keeps the group alive
        (["!tier::*"], None),
        (["!a", "!b"], None),
        ([], None),
        ([" || "], None),
    ],
)
def test_a_scope_that_can_never_match_is_named(scope, why):
    got = crew_routes.scope_never_matches(scope)
    assert (got is None) if why is None else (got is not None and why in got), got


def test_the_prompt_spells_out_any_of():
    text = crew_runtime_prompt._scope_text(["tier:T1 || tier:T2", "!crew: in progress", "bug"])
    assert text == "all of any of (`tier:T1`, `tier:T2`), !crew: in progress, bug"
    assert crew_runtime_prompt._scope_text(["bug"]) == "bug" and crew_runtime_prompt._scope_text([]) == ""
    # entries typed by hand: one alternative left is that name, none is no entry
    assert crew_runtime_prompt._scope_text(["a || ", " || ", "b"]) == "all of a, b"
    snapshot = {"provider": "gitlab", "name": "Alpha", "owner": "o", "repo": "r", "id": "c_1",
                "labels": ["tier:T1 || tier:T2", "!blocked"], "open_count": 0, "max_open": 3}
    assert ("Label scope: all of any of (`tier:T1`, `tier:T2`), !blocked."
            in crew_runtime_prompt.compose_nudge(snapshot))


def test_a_scope_where_every_entry_must_hold_says_all_of():
    """#305: a bare comma list was read by a crew as "any of"; every row must hold."""
    from kirocrew_ee.issue_radar.backend import crew_scope

    scope = ["factory::urgent", "tier::1", "tier::2", "tier::5"]
    assert crew_scope.text(scope) == "all of factory::urgent, tier::1, tier::2, tier::5"
    snapshot = {"provider": "gitlab", "name": "Superman", "owner": "o", "repo": "r", "id": "c_1",
                "labels": scope, "open_count": 0, "max_open": 3}
    assert ("Label scope: all of factory::urgent, tier::1, tier::2, tier::5."
            in crew_runtime_prompt.compose_nudge(snapshot))
    # One row needs no "all of"; inside an OR's brackets the text already says every one holds.
    assert crew_scope.text(["tier::2"]) == "tier::2"
    assert crew_scope.text(["a", "b", "||", "c"]).startswith("either (a, b) OR (c)")


#: #147: scopes in the form before #147, as crews and configs store them today.
OLD_SCOPES = [
    [], ["bug"], ["!tier::*"], ["tier::1", "!crew: in progress"], ["Bug"],
    ["tier:T1 || tier:T2"], ["tier:T1 || tier:T2", "bug"], ["tier:T1 || tier:T2", "!crew: in progress"],
    ["tier::1 || area::*"], ["!tier:* || urgent"], ["a || b", "c || d"], [" || "], ["a ||  || b"], ["a||b"],
    ["a || ", "b"], ["tier:T1 || tier:T2", "!tier:*"], ["tier:T1", "!tier:T1 || tier:T2"],
    [f"!tier::{n} || factory::for_triage" for n in (1, 2, 3, 4)],                 # the triage crew's (#88)
    ["a || b", "!a || !b", "c || d || e", "!c"],
]
LABELS = ["bug", "tier::1", "tier::2", "tier:t1", "tier:t2", "area::ui", "urgent", "a", "b", "c", "d", "e",
          "a||b", "crew: in progress", "factory::for_triage"]


def _label_sets():
    import itertools
    yield from (set(c) for k in range(4) for c in itertools.combinations(LABELS, k))


@pytest.mark.parametrize("scope", OLD_SCOPES, ids=range(len(OLD_SCOPES)))
def test_a_scope_in_todays_form_gives_the_same_answer_after_conversion(scope):
    from kirocrew_ee.issue_radar.backend import crew_scope

    rows = crew_scope.to_rows(scope)
    assert crew_scope.is_rows(rows) and rows == crew_scope.to_rows(rows)       # converted once, then stable
    for labels in _label_sets():
        assert crew_scope.allows(rows, labels) is crew_scope.allows(scope, labels), (scope, rows, labels)


def _before_147(scope, labels):
    """How a release before #147 reads a stored scope (#47): every entry must hold, an
    entry holds when one of its " || " alternatives does, and "||" on its own is a label."""
    from kirocrew_ee.issue_radar.backend import crew_scope

    entries = [[a.strip() for a in str(e).split(" || ") if a.strip()] for e in scope if str(e).strip()]
    return all(any(crew_scope._holds(a.casefold(), labels) for a in alts) for alts in entries if alts)


NEW_SCOPES = [*OLD_SCOPES, ["a", "b", "||", "c"], ["!tier::*", "||", "factory::for_triage"],
              ["a", "||", "b", "||", "c", "d"], ["tier::1", "||", "tier::2", "bug"], ["a", "!b", "||", "!a", "b"]]


@pytest.mark.parametrize("scope", NEW_SCOPES, ids=range(len(NEW_SCOPES)))
def test_the_stored_form_reads_the_same_in_a_release_before_147(scope):
    """#154: after a roll back to a release before #147 a crew takes the same issues:
    the store keeps no "||" row where the form before #147 can say the same."""
    from kirocrew_ee.issue_radar.backend import crew_scope

    stored = crew_scope.to_stored(scope)
    assert crew_scope.OR not in stored, stored
    assert crew_scope.same(stored, scope) and crew_scope.to_stored(stored) == stored    # stable
    for labels in _label_sets():
        want = crew_scope.allows(scope, labels)
        assert crew_scope.allows(stored, labels) is want, (scope, stored, labels)
        assert _before_147(stored, labels) is want, (scope, stored, labels)


def test_the_stored_form_by_example():
    from kirocrew_ee.issue_radar.backend import crew_scope

    # the triage crew's scope as #147 wrote it comes back to the form it had before
    assert crew_scope.to_stored(["!T1", "!T2", "||", "R"]) == ["!T1 || R", "!T2 || R"]
    assert crew_scope.to_stored(["a", "b"]) == ["a", "b"]                         # no OR: the rows as they are
    assert crew_scope.to_stored([]) == []
    # too long in the form before #147 (65 entries): the new form is kept
    wide = [x for n in range(65) for x in (["||"] if n else []) + [f"a{n}", f"b{n}"]]
    assert crew_scope.to_stored(wide) == crew_scope.to_rows(wide)
    # meaning, not text: order, case and form do not matter
    assert crew_scope.same(["a || c", "b || c"], ["a", "b", "||", "c"])
    assert crew_scope.same(["B", "a"], ["a", "b"])
    assert not crew_scope.same(["a"], ["a", "||", "b"])


def test_and_binds_tighter_than_or():
    scope = ["a", "b", "||", "c"]                                               # a AND b OR c
    assert crew_routes.scope_allows(scope, {"c"})
    assert crew_routes.scope_allows(scope, {"a", "b"})
    assert not crew_routes.scope_allows(scope, {"a"})
    assert not crew_routes.scope_allows(scope, set())
    assert crew_routes.scope_allows(["!tier::*", "||", "factory::for_triage"], {"tier::1", "factory::for_triage"})
    # a stray "||" at an end or twice leaves no empty block that would take every issue
    assert not crew_routes.scope_allows(["a", "||"], {"x"}) and not crew_routes.scope_allows(["||", "a"], {"x"})
    assert not crew_routes.scope_allows(["a", "||", "||", "b"], {"x"})
    assert crew_routes.scope_allows(["||"], {"x"})                              # no condition at all: every issue
    # the triage crew's scope comes out short: no tier label, OR the request for a new triage
    from kirocrew_ee.issue_radar.backend import crew_scope
    assert crew_scope.to_rows([f"!T{n} || R" for n in (1, 2, 3)]) == ["!T1", "!T2", "!T3", "||", "R"]
    # and the wake asks the same rule, in the stored order
    crew = {"labels": ["a", "b", "||", "c"]}
    assert crew_runtime._in_scope(crew_runtime._crew_scope(crew), {"c"})
    assert not crew_runtime._in_scope(crew_runtime._crew_scope(crew), {"a"})


def test_a_scope_with_or_that_can_never_match_is_named_only_when_every_block_is_dead():
    assert crew_routes.scope_never_matches(["bug", "!bug", "||", "ui"]) is None
    why = crew_routes.scope_never_matches(["bug", "!bug", "||", "tier::1", "tier::2"])
    assert why and "no block" in why and "excludes it" in why and "both required" in why


def test_the_prompt_spells_out_or_between_blocks():
    text = crew_runtime_prompt._scope_text(["a", "!b", "||", "c"])
    assert text.startswith("either (a, !b) OR (c)")
    assert crew_runtime_prompt._scope_text(["a", "||"]) == "a"


def test_writable_labels_include_the_repo_grant():
    labels = crew_runtime_prompt.writable_labels(
        {"crew_writable_labels": ["tier::1", "tier::2"]}
    )
    assert labels[:2] == (crew_runtime_prompt.CLAIM_LABEL, "crew: needs human")
    assert labels[2:] == ("tier::1", "tier::2")


def test_writable_labels_default_is_upstreams():
    assert crew_runtime_prompt.writable_labels({}) == (
        crew_runtime_prompt.CLAIM_LABEL,
        "crew: needs human",
    )


def test_the_grant_round_trips_through_the_settings_store(tmp_path):
    root = tmp_path
    (root / "crews").mkdir(parents=True, exist_ok=True)
    stored = crew_store.write_settings(
        "o",
        "r",
        {"crew_writable_labels": ["tier::1", "tier::1", "", 5, "tier::2"]},
        root=root,
    )
    assert stored["crew_writable_labels"] == ["tier::1", "tier::2"]
    assert crew_store.read_settings("o", "r", root=root)["crew_writable_labels"] == [
        "tier::1",
        "tier::2",
    ]


def test_every_app_login_is_its_own_but_the_operator_is_not():
    identity = "ee-automation\nee-crew-alpha\nee-merger"
    assert crew_runtime._is_own("EE-Crew-Alpha", identity)
    assert not crew_runtime._is_own("ee-operator", identity)
    events = [
        {
            "kind": "unlabeled",
            "label": {"name": "crew: needs human"},
            "actor": "ee-crew-alpha",
            "created_at": "2026-10-22T19:20:00Z",
        },
        {
            "kind": "labeled",
            "label": {"name": "crew: needs human"},
            "actor": "ee-crew-alpha",
            "created_at": "2026-10-22T19:22:00Z",
        },
        {
            "kind": "unlabeled",
            "label": {"name": "crew: needs human"},
            "actor": "ee-operator",
            "created_at": "2026-10-22T19:25:00Z",
        },
    ]
    answer = crew_runtime.find_human_answer(
        events, "crew: needs human", "2026-10-22T19:00:00Z", identity
    )
    assert answer is not None and answer["actor"] == "ee-operator"
    # Upstream rule (#21541 as merged): only the newest removal counts, so a removal
    # under any of the app's own logins is never an answer.
    own_last = events[2:] + [{**events[0], "created_at": "2026-10-22T19:30:00Z"}]
    assert (
        crew_runtime.find_human_answer(
            own_last, "crew: needs human", "2026-10-22T19:00:00Z", identity
        )
        is None
    )
    assert crew_runtime.mentions("ping @ee-crew-alpha please", identity)


# ── #138: on a factory repository the tiers come from factory.yml, read every call ──


def _facts(monkeypatch, tiers):
    from kirocrew_ee.issue_radar.backend import ee_needs_you

    monkeypatch.setattr(ee_needs_you, "_facts", lambda binding: {"version": 1, "tiers": tiers} if binding == "b1" else None)


def test_a_tier_added_to_factory_yml_is_writable(monkeypatch):
    _facts(monkeypatch, {"auto": ["tier::1", "tier::2", "tier::3"], "design": ["tier::4", "tier::5"], "part": None})
    old = {"crew_writable_labels": ["tier::1", "tier::2", "tier::3", "tier::4"]}   # the switch-on's copy
    labels = crew_runtime_prompt.writable_labels(old, "b1")
    assert "tier::5" in labels and crew_runtime_prompt.RETRIAGE_LABEL in labels
    assert labels[:2] == (crew_runtime_prompt.CLAIM_LABEL, "crew: needs human")


def test_a_tier_removed_from_factory_yml_is_not_writable(monkeypatch):
    _facts(monkeypatch, {"auto": ["tier::1", "tier::2", "tier::3"], "design": [], "part": None})
    labels = crew_runtime_prompt.writable_labels({"crew_writable_labels": ["tier::1", "tier::4", "area: ui"]}, "b1")
    assert "tier::4" not in labels
    assert "area: ui" in labels                                 # hand-added, no tier: kept
    assert labels.count("tier::1") == 1


def test_without_factory_facts_the_setting_decides_as_before(monkeypatch):
    _facts(monkeypatch, {})
    setting = {"crew_writable_labels": ["tier::1", "tier::4"]}
    assert crew_runtime_prompt.writable_labels(setting, "other") == crew_runtime_prompt.writable_labels(setting)
    assert crew_runtime_prompt.RETRIAGE_LABEL not in crew_runtime_prompt.writable_labels(setting, "other")


def test_the_nudge_names_the_tier_factory_yml_added(tmp_path, monkeypatch):
    # The snapshot finds the repository's binding and names the facts' tiers (#138).
    from kirocrew_ee.issue_radar.backend import crew_store, identity, provider

    _facts(monkeypatch, {"auto": ["tier::1", "tier::2"], "design": ["tier::5"], "part": None})
    monkeypatch.setattr(identity, "binding_for", lambda host, project: "b1" if project == "o/r" else None)
    made = crew_store.create_crew("o", "r", {"name": "Andromeda"}, tmp_path)
    key = provider.key_from_parts("o", "r", "gitlab", "gitlab.example")
    snap = crew_runtime_prompt.build_snapshot("o", "r", made, tmp_path, key)
    assert "tier::5" in snap["writable_labels"] and crew_runtime_prompt.RETRIAGE_LABEL in snap["writable_labels"]
    assert "`tier::5`" in crew_runtime_prompt.compose_nudge(snap)
