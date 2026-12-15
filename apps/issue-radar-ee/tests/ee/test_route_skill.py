"""The skill for routes (#441, workflow-routes build step 7): ``skills/kirocrew-routes``.

Code holds what a route may say; the skill only *asks* the chat to file after the person's "go",
in a set order, never to edit a route and never to merge (design, section 10, "What code holds,
and what is only asked"). Nothing else checks those lines, so this test pins them, and runs the
skill's own route examples through the real reader.

The skill is read from the repository root: the folder above ``apps/``, found from the installed
``kirocrew_ee`` package (the CI job installs it editable from the checkout). The test is skipped
only where there is no ``skills/`` folder at all, in an EE checkout of its own. In the whole
repository a missing skill is a failure.
"""

import re
from pathlib import Path

import pytest

import kirocrew_ee
from kirocrew_ee.issue_radar.backend.route_reader import read_route

ROOT = Path(kirocrew_ee.__file__).resolve().parents[4]
SKILL_DIR = ROOT / "skills" / "kirocrew-routes"

pytestmark = pytest.mark.skipif(
    not (ROOT / "skills").is_dir(),
    reason="no skills/ folder above apps/: an EE checkout of its own, not the whole repository")


def skill() -> str:
    return (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")


def change() -> str:
    return (SKILL_DIR / "change.md").read_text(encoding="utf-8")


def in_order(text: str, *marks: str) -> bool:
    """Every mark is in the text once, and they come in this order."""
    spots = [text.find(mark) for mark in marks]
    return all(s >= 0 for s in spots) and spots == sorted(spots) and len(set(spots)) == len(spots)


def section(text: str, heading: str) -> str:
    start = text.index(heading)
    nxt = re.search(r"^## ", text[start + len(heading):], re.M)
    return text[start:start + len(heading) + nxt.start()] if nxt else text[start:]


def filing_order_ok(text: str) -> bool:
    body = section(text, "## File a route, in this order")
    return in_order(body, "1. **The parent.** Put `route: parent`", "2. **The steps.** File each one",
                    "3. **The route comment.** Post it on the parent")


def go_first_ok(text: str) -> bool:
    return in_order(text, "## Agree the task, then show the final list", "Do not file until the person says go",
                    "## File a route, in this order")


def change_order_ok(text: str) -> bool:
    return in_order(text, "1. **File the new issues.**", "2. **Put `route: waiting` on every step",
                    "3. **Post the NEW route comment**")


def examples(text: str) -> list[str]:
    """The route comments in the text: a four-backtick ``markdown`` block that opens with the marker."""
    found = re.findall(r"^````markdown\n(.*?)^````$", text, re.M | re.S)
    return [f for f in found if f.startswith("<!-- factory-route -->")]


# ------------------------------------------------------------------ the skill is there


def test_the_skill_is_in_the_repository_with_its_front_matter():
    assert SKILL_DIR.is_dir(), f"{SKILL_DIR} is missing: the skill for routes ships in the root skills/ folder"
    assert SKILL_DIR.parent.name == "skills" and SKILL_DIR.parent.parent == ROOT
    text = skill()
    head = re.match(r"---\nname: (\S+)\ndescription: (.+)\n---\n", text)
    assert head, "front matter: name, description, between --- lines"
    assert head.group(1) == "kirocrew-routes"
    description = head.group(2)
    for word in ("large task", "steps", "route", "step that is theirs", "answering a crew", "closing their own step",
                 "changing the plan"):
        assert word in description, word


def test_it_does_not_live_in_the_tier_five_folder():
    """``skills/kirocrew-factory/`` makes a merge request tier 5; a new folder of the root ships on its own."""
    assert not (ROOT / "skills" / "kirocrew-factory" / "kirocrew-routes").exists()


# ------------------------------------------------------------------ the rules it pins


def test_the_filing_order_is_parent_then_steps_then_route():
    assert filing_order_ok(skill())


def test_the_change_order_is_new_issues_then_locks_then_new_route():
    assert change_order_ok(change())


def test_the_chat_files_only_after_the_persons_go():
    text = skill()
    assert go_first_ok(text)
    assert "File only after the person's \"go\"" in text


def test_the_chat_never_merges_and_never_edits_a_route():
    text = skill()
    assert "Never approve or merge a merge request" in text
    assert "Never edit a route comment" in text
    assert "An edited route is refused" in text
    assert "Never edit an old route comment" in " ".join(change().split())


def test_the_route_is_posted_before_the_persons_own_step_is_closed():
    assert "**Post the route before you close a step of the person's own.**" in change()
    assert "post the new route **before** you close" in skill()


def test_it_acts_for_the_person_only_where_the_person_said_so():
    text = skill()
    assert "only when the person said so" in text
    assert "Then write on the issue what" in text


def test_it_looks_first_and_finishes_a_halfway_filing():
    text = skill()
    assert in_order(text, "## Look first", "## Agree the task, then show the final list")
    assert "finished, not repeated" in text
    assert "Part of #" in text


def test_it_waits_for_the_answer_and_fixes_a_refusal_with_a_new_comment():
    body = section(skill(), "## After you post")
    assert "`accepted`" in body and "`refused`" in body
    assert "new comment" in body and "Never edit the refused one" in body


def test_it_names_the_commands_of_both_forges():
    text = skill()
    for command in ("glab issue create", "glab issue note", "glab issue close", "glab issue update",
                    "gh issue create", "gh issue comment", "gh issue close", "gh issue edit"):
        assert command in text, command


def test_it_never_removes_a_route_label_the_factory_put_on_unasked():
    assert "Never remove a `route:` label that Issue Radar put on" in skill()
    assert "Never remove a `route:` label" in change()


# ------------------------------------------------------------------ the checks catch a swap


def test_a_swapped_filing_order_is_caught():
    text = skill()
    swapped = text.replace("1. **The parent.**", "TMP").replace("3. **The route comment.**", "1. **The parent.**") \
        .replace("TMP", "3. **The route comment.**")
    assert swapped != text and not filing_order_ok(swapped)


def test_a_swapped_change_order_is_caught():
    text = change()
    swapped = text.replace("1. **File the new issues.**", "TMP").replace("3. **Post the NEW route comment**",
                                                                      "1. **File the new issues.**") \
        .replace("TMP", "3. **Post the NEW route comment**")
    assert swapped != text and not change_order_ok(swapped)


def test_a_skill_that_files_before_the_go_is_caught():
    text = skill()
    head, tail = text.split("## Agree the task, then show the final list")
    agree, filing = tail.split("## File a route, in this order", 1)
    swapped = head + "## File a route, in this order" + filing.split("## After you post")[0] + \
        "## Agree the task, then show the final list" + agree + "## After you post" + filing.split("## After you post", 1)[1]
    assert not go_first_ok(swapped)


# ------------------------------------------------------------------ its examples are real routes


def test_the_example_of_the_skill_is_accepted_by_the_reader():
    (comment,) = examples(skill())
    answer = read_route(comment)
    assert "reason" not in answer, answer
    assert answer["steps"] == [301, 302, 303, 304, 305, 306]
    assert answer["edges"] == [[301, 302], [302, 303], [302, 304], [303, 306], [304, 306], [305, 306]]


def test_the_changed_route_of_the_skill_is_accepted_by_the_reader():
    (comment,) = examples(change())
    answer = read_route(comment)
    assert "reason" not in answer, answer
    assert answer["steps"] == [301, 302, 303, 304, 305, 306, 307, 308, 309]
    assert [307, 306] in answer["edges"] and [308, 306] in answer["edges"] and [309, 306] in answer["edges"]
