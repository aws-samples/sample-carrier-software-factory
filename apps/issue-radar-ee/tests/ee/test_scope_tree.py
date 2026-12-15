"""EE (#381): a crew's scope is a tree of groups of any depth (``crew_scope.tree``).

The reader is checked against a plain evaluation of the same tree, the store keeps the
tree as entered (``entries``), and a flat scope stored before #381 gives the same answer
as the blocks rule of #147.
"""

from __future__ import annotations

import itertools
import random

import pytest

from kirocrew_ee.issue_radar.backend import crew_scope as cs

NAMES = ["a", "b", "c", "d", "e"]


def plain(node, labels: set[str]):
    """The tree's answer the obvious way: a group with no condition says nothing."""
    if isinstance(node, str):
        neg = node.startswith("!")
        name = node[1:] if neg else node
        hit = any(lab.startswith(name[:-1]) for lab in labels) if name.endswith("*") else name in labels
        return not hit if neg else hit
    vals = [v for v in (plain(k, labels) for k in node[1]) if v is not None]
    if not vals:
        return None
    return all(vals) if node[0] == "and" else any(vals)


def every_label_set(names=NAMES):
    for n in range(len(names) + 1):
        for combo in itertools.combinations(names, n):
            yield set(combo)


def random_tree(rng: random.Random, depth: int):
    if depth <= 0 or rng.random() < 0.3:
        name = rng.choice(NAMES + ["a*", "x"])
        return rng.choice([name, "!" + name])
    return (rng.choice(["and", "or"]), [random_tree(rng, depth - 1) for _ in range(rng.randint(0, 3))])


A, B, C, D, E = NAMES
CASES = [
    ("one condition", ("and", [A])),
    ("all AND", ("and", [A, B, C])),
    ("all OR", ("or", [A, B, C])),
    ("(A and B) or C", ("or", [("and", [A, B]), C])),
    ("A and (B or C or D)", ("and", [A, ("or", [B, C, D])])),
    ("A and (B or (C or D))", ("and", [A, ("or", [B, ("or", [C, D])])])),
    ("A and (B or (C or (D and E)))", ("and", [A, ("or", [B, ("or", [C, ("and", [D, E])])])])),
    ("a negation inside a nested group", ("and", [A, ("or", [B, ("and", ["!c", D])])])),
    ("a prefix inside a nested group", ("or", [E, ("and", [A, ("or", ["b*", "!d"])])])),
    ("an empty group", ("and", [A, ("or", [])])),
]


@pytest.mark.parametrize("name,node", CASES, ids=[c[0] for c in CASES])
def test_a_tree_is_stored_as_entered_and_read_back(name, node):
    stored = cs.entries(node)
    assert cs.tree(stored) == node, stored
    assert cs.entries(cs.tree(stored)) == stored
    for labels in every_label_set():
        want = plain(node, labels)
        assert cs.allows(stored, labels) is (want is not False), (stored, labels)
        # the new form (#147) spells the same answer
        assert cs.allows(cs.to_rows(stored), labels) is (want is not False), (stored, labels)


def test_the_example_of_the_issue():
    stored = cs.entries(("and", ["factory::urgent", ("or", ["tier::1", "tier::2", "tier::3"])]))
    # the form before #147 says this tree as entered, so a roll back reads it too (#154)
    assert stored == ["factory::urgent", "tier::1 || tier::2 || tier::3"]
    assert cs.allows(stored, {"factory::urgent", "tier::2"})
    assert not cs.allows(stored, {"tier::2"})
    assert not cs.allows(stored, {"factory::urgent"})
    deep = cs.entries(("and", [A, ("or", [B, ("and", [C, D])])]))
    assert deep == [A, "(", B, "||", C, D, ")"]


def test_a_flat_scope_stored_before_381_reads_as_before():
    """The blocks rule of #147 (``crew_scope.blocks``), scope by scope."""
    def blocks_rule(scope, labels):
        bs = cs.blocks(scope)
        return not bs or any(all(any(cs._holds(alt, labels) for alt in row) for row in b) for b in bs)

    scopes = [["a", "b", "||", "c"], ["!T1 || R", "!T2 || R"], ["a", "||"], ["||", "a"], [], ["x || y", "z"],
              ["a", "!b", "||", "!a", "b"], ["tier::*"], ["!tier::*"], ["a || b || c", "||", "d"]]
    names = ["a", "b", "c", "d", "x", "y", "z", "t1", "t2", "r", "tier::1"]
    for scope in scopes:
        for n in range(len(names) + 1):
            for combo in itertools.combinations(names, n):
                labels = set(combo)
                assert cs.allows(scope, labels) is blocks_rule(scope, labels), (scope, labels)


def test_a_flat_scope_shows_as_the_tree_it_means():
    assert cs.tree(["a", "b", "||", "c"]) == ("or", [("and", ["a", "b"]), "c"])
    assert cs.tree(["!T1 || R", "!T2 || R"]) == ("and", [("or", ["!T1", "R"]), ("or", ["!T2", "R"])])
    assert cs.tree(["tier::1 || tier::2"]) == ("or", ["tier::1", "tier::2"])
    assert cs.tree([]) == ("and", [])
    assert cs.tree(["a", "||"]) == ("and", ["a"])  # a stray OR makes no group


def test_a_half_written_bracket_never_widens_the_scope():
    assert cs.tree(["a", "(", "b"]) == ("and", ["a", ("and", ["b"])])
    assert cs.tree([")", "a"]) == ("and", ["a"])
    assert not cs.allows(["a", "(", ")"], {"b"})
    assert not cs.allows(["a", "||", "(", ")"], {"b"})
    assert cs.allows(["(", ")"], {"b"})  # no condition at all: every issue, as an empty scope


def test_random_trees_up_to_depth_6():
    rng = random.Random(381)
    names = NAMES + ["a1", "x"]
    for _ in range(400):
        node = random_tree(rng, 6)
        stored = cs.entries(node)
        back = cs.tree(stored)
        for _ in range(12):
            labels = {n for n in names if rng.random() < 0.5}
            want = plain(node, labels)
            assert cs.allows(stored, labels) is (want is not False), (node, stored, labels)
            assert plain(back, labels) == want, (node, back)
        rows = cs.to_rows(stored)
        if cs.is_rows(rows):
            for labels in every_label_set(["a", "b", "c", "d", "e", "a1"]):
                assert cs.allows(rows, labels) is cs.allows(stored, labels), (stored, rows, labels)


def test_text_and_the_other_readers_follow_the_tree():
    stored = [A, "(", B, "||", C, D, ")"]
    assert cs.text(stored) == "all of (`a`, any of (`b`, all of (`c`, `d`)))"
    assert cs.text(["a", "||", "b"]).startswith("either ")  # #305's wording without groups
    assert cs.same(stored, cs.to_rows(stored))
    assert cs.to_stored(stored) == cs.to_stored(cs.to_rows(stored))  # the roll back form of #154
    assert cs.never_matches(["x", "(", "!x", ")"]) is not None
    assert cs.never_matches(stored) is None


def _nested(n: int) -> list[str]:
    """``a and (b and (b and ... ))`` with *n* groups."""
    return ["a", *(["(", "b"] * n), *([")"] * n)]


def test_groups_nest_up_to_the_cap_and_a_deeper_scope_takes_nothing():
    """#381 review: a few hundred nested groups must not exhaust Python's stack."""
    ok = _nested(cs.MAX_DEPTH)
    assert cs.depth(ok) == cs.MAX_DEPTH and not cs.too_deep(ok)
    assert cs.allows(ok, {"a", "b"}) and not cs.allows(ok, {"a"})
    for n in (cs.MAX_DEPTH + 1, 500, 5000):
        deep = _nested(n)
        assert cs.too_deep(deep)
        assert cs.allows(deep, {"a", "b"}) is False  # never widens, never raises
        assert cs.to_rows(deep) == deep
        assert "deeper than" in cs.never_matches(deep)
        assert "deeper than" in cs.text(deep)
        assert cs.same(deep, deep) and not cs.same(deep, ["a"])
        with pytest.raises(ValueError):
            cs.tree(deep)


def test_ee_config_refuses_a_scope_nested_past_the_cap():
    from kirocrew_ee.issue_radar.backend import ee_config

    assert ee_config._scope_in(_nested(cs.MAX_DEPTH)) is not None
    assert ee_config._scope_in(_nested(cs.MAX_DEPTH + 1)) is None
    assert ee_config._scope_in(_nested(5000)) is None


def _between_147_and_381(scope, labels: set[str]) -> bool:
    """How a release between #147 and #381 reads a scope: blocks at every ``"||"``, and a
    bracket is a label (no issue carries one)."""
    bs = cs.blocks(scope)
    return not bs or any(all(any(alt not in (cs.OPEN, cs.CLOSE) and cs._holds(alt, labels) for alt in row)
                             for row in b) for b in bs)


def _before_147(scope, labels: set[str]) -> bool:
    """How a release before #147 reads it: every entry must hold, ``" || "`` inside one is
    "any of", and ``"||"``, ``"("`` and ``")"`` are labels."""
    def entry(e):
        alts = [a.strip() for a in str(e).split(" || ") if a.strip()]
        return any(a not in (cs.OR, cs.OPEN, cs.CLOSE) and cs._holds(a, labels) for a in alts) if alts else True
    return all(entry(e) for e in scope)


def test_a_roll_back_never_takes_more_than_the_tree():
    """#381 review: the stored tree fails closed in both older readers."""
    deep_middle = ("and", ["a", ("or", ["b", ("and", ["c", "d"]), "e"])])
    stored = cs.entries(deep_middle)
    assert stored == ["a", "(", "b", "||", "(", "c", "d", ")", "||", "e", ")"]
    assert cs.tree(stored) == deep_middle
    assert not _between_147_and_381(stored, {"c", "d"})  # was a match before this fix
    rng = random.Random(1381)
    for node in [c[1] for c in CASES] + [random_tree(rng, 6) for _ in range(600)]:
        stored = cs.entries(node)
        for labels in every_label_set(["a", "b", "c", "d", "e", "a1"]):
            new = cs.allows(stored, labels)
            assert not _between_147_and_381(stored, labels) or new, (node, stored, labels)
            assert not _before_147(stored, labels) or new, (node, stored, labels)


def test_ee_config_stores_a_bracketed_scope_in_the_roll_back_form():
    from kirocrew_ee.issue_radar.backend import ee_config

    stored = ee_config._scope_in(["urgent", "(", "t1", "||", "t2", ")"])
    assert stored == ["urgent", "t1 || t2"]
    stored = ee_config._scope_in(["a", "(", "b", "||", "c", "d", ")"])
    assert stored == ["a", "b || c", "b || d"]


def test_a_top_level_or_of_one_condition_is_stored_as_that_condition():
    assert cs.entries(("or", ["a"])) == ["a"]
    assert cs.entries(("and", ["a", ("or", ["b"])])) == ["a", "(", "b", "||", ")"]
