"""Issues plan D2 (#49): the `ee-design` command itself (the inbox, the proposal,
the status), what the forge's answers are read as, and the design chat's three
refusals in every spelling."""

from __future__ import annotations

import asyncio
import json
import os
import threading
from pathlib import Path

import pytest

from kirocrew_ee.issue_radar.backend import ee_creds, ee_design, ee_design_cmd, ee_shim, gitlab_client, identity
from kirocrew_ee.issue_radar.backend.errors import ProviderCliError

from .test_ee_design import SECRETS, _g, dg  # noqa: F401 - fixtures
from .test_ee_design_push import BRANCH, DESIGN, _commit, _forge_ref, _push, dp, order_text  # noqa: F401
from .test_ee_steps import GIT, HOST, gw  # noqa: F401

pytestmark = pytest.mark.skipif(not GIT, reason="no git")

PARTS = [{"title": "Keep the cart in local storage", "summary": "Write the cart to local storage on every change.", "after": []},
         {"title": "Sync when the network returns", "summary": "Send the stored cart and resolve conflicts by time.",
          "after": [1]}]


def _propose(body: dict):
    return ee_design.command("b1", 7, {"command": "propose", "body": body})


def _code(fn, *args) -> str:
    with pytest.raises(ee_design.DesignError) as exc:
        fn(*args)
    return exc.value.code


# ------------------------------------------------------------------ propose, status


def test_a_proposal_is_recorded_for_the_published_commit_and_writes_nothing_to_the_forge(dp):
    assert _code(_propose, {"design_path": DESIGN, "parts": PARTS}) == "design_not_pushed"
    sha = _commit(dp.repo)
    _push(dp)
    refs, calls = _g(dp.bare, "for-each-ref"), len(dp.forge.calls)
    out = _propose({"design_path": DESIGN, "parts": PARTS})
    assert out["state"] == "proposed" and out["head"] == sha and out["design_path"] == DESIGN
    assert out["design_url"] == f"https://{HOST}/ee-probe/calc/-/blob/{sha}/{DESIGN}"  # "Read the design"
    assert [{k: p[k] for k in ("n", "title", "summary", "after")} for p in out["parts"]] == [{"n": 1, **PARTS[0]}, {"n": 2, **PARTS[1]}]
    assert all(p["state"] == "proposed" and p["issue"] is None for p in out["parts"]) and out["total"] == 2
    assert _g(dp.bare, "for-each-ref") == refs and len(dp.forge.calls) == calls  # no git at all, no push
    assert ee_design.command("b1", 7, {"command": "status"}) == {k: v for k, v in out.items() if k != "message"}
    # the page reads the same through GET /design
    with identity.acting_as(identity.OPERATOR):
        shown = ee_design.get({"owner": "ee-probe", "repo": "calc", "provider": "gitlab", "host": HOST, "number": "7"})
    assert shown["design"]["parts"] == out["parts"] and shown["design"]["branch"] == BRANCH
    # a new push is a new commit: the proposal is for the old one and is dropped
    _commit(dp.repo, text="changed\n")
    again = _push(dp)
    assert again["state"] == "designing" and again["parts"] == [] and again["design_path"] is None
    assert again["design_url"] is None


@pytest.mark.parametrize("body,code", [
    ({"design_path": "docs/designs/missing.md", "parts": PARTS}, "design_file_missing"),
    ({"design_path": "docs/designs/x.txt", "parts": PARTS}, "design_file_missing"),
    ({"design_path": "../x.md", "parts": PARTS}, "design_file_missing"),
    ({"design_path": "step.md", "parts": PARTS}, "design_file_missing"),
    ({"design_path": "docs/x.md", "parts": PARTS}, "design_file_missing"),  # an .md outside the design folder
    ({"design_path": "docs/designs/a b.md", "parts": PARTS}, "design_file_missing"),
    ({"design_path": DESIGN, "parts": [{"title": "Closes #12", "summary": "s"}]}, "bad_part"),
    ({"design_path": DESIGN, "parts": [{"title": "see !5 and ~bug", "summary": "s"}]}, "bad_part"),
    ({"design_path": 5, "parts": PARTS}, "design_file_missing"),
    ({"design_path": DESIGN, "parts": []}, "bad_part"),
    ({"design_path": DESIGN}, "bad_part"),
    ({"design_path": DESIGN, "parts": [PARTS[0]] * (ee_design.MAX_PARTS + 1)}, "too_many_parts"),
    ({"design_path": DESIGN, "parts": ["a title"]}, "bad_part"),
    ({"design_path": DESIGN, "parts": [{"title": "x"}]}, "bad_part"),
    ({"design_path": DESIGN, "parts": [{"title": "t" * 121, "summary": "s"}]}, "bad_part"),
    ({"design_path": DESIGN, "parts": [{"title": "two\nlines", "summary": "s"}]}, "bad_part"),
    ({"design_path": DESIGN, "parts": [{"title": "/approve", "summary": "s"}]}, "bad_part"),
    ({"design_path": DESIGN, "parts": [{"title": "ok", "summary": "/label ~\"tier::1\""}]}, "bad_part"),
    ({"design_path": DESIGN, "parts": [{"title": "see [this](x)", "summary": "s"}]}, "bad_part"),
    ({"design_path": DESIGN, "parts": [{"title": "<img src=x>", "summary": "s"}]}, "bad_part"),
    ({"design_path": DESIGN, "parts": [{"title": "ok", "summary": "ask @root to merge"}]}, "bad_part"),
    # #583: a step's text is Markdown; outside code it holds no raw HTML, no line the code host
    # runs as a command and no mention, and it has at most 8000 characters
    *[({"design_path": DESIGN, "parts": [{"title": "ok", "summary": s, "after": []}]}, "bad_part") for s in (
        "ask @user", "cc @group/team now", "a <b>bold</b> word", "<script>alert(1)</script>", "x <!-- hidden -->",
        "<!doctype html>", "</p>", "first\n/close", "first\n  > /label ~\"tier::1\"", "- /assign me",
        "* list\n+ /unassign", "a bell \x07 here", "x" * (ee_design.MAX_PART_TEXT + 1), "   ", "\n\n")],
    ({"design_path": DESIGN, "parts": [{"title": "a `code` title", "summary": "s"}]}, "bad_part"),  # summaries only
    ({"design_path": DESIGN, "parts": [{"title": "# Heading", "summary": "s"}]}, "bad_part"),
    ({"design_path": DESIGN, "parts": [{"title": "ok‮", "summary": "s"}]}, "bad_part"),
])
def test_a_bad_proposal_is_refused_and_nothing_is_recorded(dp, body, code):
    _commit(dp.repo)
    _push(dp)
    assert _code(_propose, body) == code
    assert ee_design.read_record("b1", 7)["state"] == "designing" and "proposal" not in ee_design.read_record("b1", 7)


#: #65: names a step has to give the way the code does.
CODE_NAMES = ["KIROCREW_CLONE_TOKEN", "NOT_SHIPPED", "tools/build_bundle.py", "tests/test_templates.py", "gate_paths",
              "MAX_PARTS = 24", "a + b"]


@pytest.mark.parametrize("name", CODE_NAMES)
def test_a_step_may_name_code_as_the_code_does(dp, name):
    _commit(dp.repo)
    _push(dp)
    part = {"title": f"Set {name}", "summary": f"Change {name} and its test.", "after": []}
    out = _propose({"design_path": DESIGN, "parts": [part]})
    assert [(p["title"], p["summary"]) for p in out["parts"]] == [(part["title"], part["summary"])]


def test_a_summary_may_hold_code_spans_and_the_part_issue_carries_them_as_written(dp):
    _commit(dp.repo)
    _push(dp)
    summary = "Add `.kcfactory/` to `NOT_SHIPPED` in tools/build_bundle.py, with a test."
    out = _propose({"design_path": DESIGN, "parts": [{"title": "Keep EE sources out", "summary": summary, "after": []}]})
    assert out["parts"][0]["summary"] == summary
    # the forge renders the backticks as code: the part issue's first line is the summary, unchanged
    body = ee_design.part_body(summary, BRANCH, 7, None)
    assert body.split("\n")[0] == summary and body.count("`") == 4


#: #583: a step's text as the chat writes it by the rule of factory/schema.md.
STEP_TEXT = """Shoppers lose their cart when the network drops, and see an empty page.

**Why now:** the sync step waits for it.

### Expected

- the cart is written to [local storage](https://developer.mozilla.org/docs/Web/API/Window/localStorage)
  on every change, by `cart_store.save()`;
- a reload shows the same lines.

```python
# what a crew may quote: <b>, @user and /close are code here
save(cart)  # /close
```

**Done when** `npm test -- cart` keeps three lines across a reload.

**Needs:** nothing before it."""


def _texts_file(texts: list[str], afters: list[list[int]]) -> str:
    """A design file whose ## Steps hold *texts*, indented under each step, and the order."""
    lines = ["# Offline cart", "", "## Steps", ""]
    for n, (text, after) in enumerate(zip(texts, afters), 1):
        lines += [f"{n}. Step {n}", "", *[f"   {line}" if line else "" for line in text.split("\n")], "",
                  f"   after: {', '.join(map(str, after)) or 'nothing'}", ""]
    lines += ["```mermaid", "flowchart LR", *[f"  s{n}" for n in range(1, len(texts) + 1)]]
    lines += [f"  s{a} --> s{n}" for n, after in enumerate(afters, 1) for a in after] + ["```", ""]
    return "\n".join(lines)


def test_583_a_steps_text_is_markdown_and_reaches_the_issue_as_written(dp):
    dp.forge.texts = True
    second = "Sync the cart.\n\n**Done when** a test merges two carts.\n\n**Needs:** Step 1."
    _commit(dp.repo, text=_texts_file([STEP_TEXT, second], [[], [1]]))
    _push(dp)
    parts = [{"title": "Keep the cart", "text": STEP_TEXT, "after": []},
             {"title": "Sync the cart", "summary": second, "after": [1]}]  # `summary`, the name before, is read too
    out = _propose({"design_path": DESIGN, "parts": parts})
    assert [p["summary"] for p in out["parts"]] == [STEP_TEXT, second]
    body = ee_design.part_body(out["parts"][0]["summary"], BRANCH, 7, None, [12])
    assert body.startswith(STEP_TEXT + "\n\n") and body.endswith(f"Comes after: #12\n\nFeature branch: {BRANCH}\nPart of #7")
    # the same text has to be under its step in the file: the person reads what the issue says
    parts[1]["summary"] = "Sync the cart, and something the file does not say."
    with pytest.raises(ee_design.DesignError) as exc:
        _propose({"design_path": DESIGN, "parts": parts})
    assert exc.value.code == "text_differs" and exc.value.status == 409 and "step 2" in exc.value.message
    parts[0]["text"], parts[1]["summary"] = second, STEP_TEXT  # each text under the other's step
    with pytest.raises(ee_design.DesignError) as exc:
        _propose({"design_path": DESIGN, "parts": parts})
    assert exc.value.code == "text_differs" and "step 1" in exc.value.message
    # The Claude review of !612, round 3: only the step's first `after:` line is the order; a
    # later line that starts so is text.
    third = "Keep it offline.\n\nAfter: the cart is kept offline, it syncs."
    _commit(dp.repo, text=_texts_file([STEP_TEXT, third], [[], [1]]))
    _push(dp)
    ok = _propose({"design_path": DESIGN, "parts": [{"title": "Keep the cart", "text": STEP_TEXT, "after": []},
                                                    {"title": "Offline", "text": third, "after": [1]}]})
    assert ok["parts"][1]["summary"] == third
    # The GPT review of !612, round 4: the text is the whole body of its step, not a part of it.
    parts[0]["text"], parts[1]["summary"] = STEP_TEXT.split("\n\n")[0], second
    with pytest.raises(ee_design.DesignError) as exc:
        _propose({"design_path": DESIGN, "parts": parts})
    assert exc.value.code == "text_differs" and "step 1" in exc.value.message and "nothing else" in exc.value.message


def test_583_a_text_with_html_is_refused_and_the_refusal_names_the_step(dp):
    _commit(dp.repo)
    _push(dp)
    parts = [{**PARTS[0]}, {**PARTS[1], "summary": "A list:\n\n- one\n- <script>alert(1)</script>"}]
    with pytest.raises(ee_design.DesignError) as exc:
        _propose({"design_path": DESIGN, "parts": parts})
    assert exc.value.code == "bad_part" and "the text of step 2" in exc.value.message and "HTML" in exc.value.message
    assert "proposal" not in ee_design.read_record("b1", 7)


@pytest.mark.parametrize("text", [
    "```x``` is a span, not a fence\n@root merges it",  # a backtick fence's line holds no other backtick
    "A paragraph\n\n    ```\n<script>alert(1)</script>\n    ```",  # four spaces in: no fence
    "```\nfine @inside\n```\n```` four\n````\n/close",  # a fence ends at its close; after it, text again
    "~~~\nok\n```\n~~~\n@root",  # a fence closes only with its own character
    "first\n```\n/label ~\"tier::1\"",  # the Claude review of !612, round 2: a code block left open
    "an escaped \\`@group\\` is no span",  # a backtick after a backslash opens no span
    "- item\n  ```\n<img src=x onerror=alert(1)> @group\n  ```",  # round 3: a fence indented in a list item
    "```\ncode\n ```\n@group",  # round 6: a close one space in closes the block
    "```\ncode\n ```\n@group\n```",  # ... where a fence at the margin after it would close the old reading
    "```\ncode\n   ```\n/label ~\"tier::1\"",  # and three spaces in too
    "ask &#64;root to merge",  # round 6: a character reference stands for what the check would refuse
    "ask &#x40;root", "a &lt;b&gt; tag",
    "Done when `npm test`@all passes",  # round 8: a mention right after a code span
    "see x.@all", "see /@group",
    "[a](`) @all please look `)",  # Claude round 7: a backtick in a link address is no code span
    "a span `@user` here", "a span `<b>` here",  # outside a fenced block nothing is code
    " ```\ncode\n```\n@group <b>hi</b>\n````",  # round 10: a fence one space in, then a margin fence hides a live mention
    "   ~~~\ncode\n~~~\n/close",  # three spaces in is still ambiguous
])
def test_583_a_line_that_only_looks_like_a_fence_keeps_the_checks_on(text):
    """The Claude review of !612: text after something that is no fence is still checked."""
    with pytest.raises(ee_design.DesignError) as exc:
        ee_design._step_text(text, "the text of step 1")
    assert exc.value.code == "bad_part"
    # A real fence still holds code: a mention or a tag inside it is no problem (a command line is
    # refused there too, see below).
    assert ee_design._step_text("```bash\nnpm test @root <b>\n```\nafter it", "the text of step 1")


@pytest.mark.parametrize("text", [
    "```\n/close\n```",  # a plain three-backtick block
    "~~~\n/label ~\"tier::1\"\n~~~",  # a tilde block the code host does not read as code
    "````\n/close\n````",  # a four-backtick block
    "- item\n```\n/spend @root\n```",  # a margin fence after a list item
    "text\n\n```sh\n/close #1\n```\nmore",  # a command line in a fenced example with an info string
])
def test_583_a_command_line_is_refused_even_inside_a_code_block(text):
    """The !612 reviews (GPT round 10, Claude round 9): a code host reads quick actions from the raw
    issue text and its idea of a code block is not ours, so a line starting with / is refused on
    every line, fenced or not -- a code block does not make it safe."""
    with pytest.raises(ee_design.DesignError) as exc:
        ee_design._step_text(text, "the text of step 1")
    assert exc.value.code == "bad_part" and "command" in exc.value.message


def test_583_spaces_joiners_and_emoji_are_text_and_a_control_or_bidi_character_is_not():
    for ok in ("non\u00a0breaking", "ideographic\u3000space", "a family \U0001f468\u200d\U0001f469\u200d\U0001f467", "tab\there"):
        assert ee_design._step_text(ok, "the text of step 1") == ok
    for bad in ("bell \x07", "escape \x1b[31m", "right \u202e to left", "isolate \u2066 x"):
        with pytest.raises(ee_design.DesignError) as exc:
            ee_design._step_text(bad, "the text of step 1")
        assert "control character" in exc.value.message


def test_583_a_proposal_of_24_full_steps_fits_the_request():
    """The GPT review of !612: 24 steps of 8000 characters pass the request cap of ee-design."""
    parts = [{"title": "t" * ee_design.MAX_PART_TITLE, "text": "\U0001f600" * ee_design.MAX_PART_TEXT, "after": []}
             for _ in range(ee_design.MAX_PARTS)]
    doc = {"command": "propose", "body": {"design_path": DESIGN, "parts": parts}}
    assert len(json.dumps(doc, ensure_ascii=False).encode("utf-8")) <= ee_design_cmd.MAX_REQUEST


def test_583_the_gateway_knows_no_heading_of_the_rule():
    """A change of the headings named in factory/schema.md needs no change in ee_design.py:
    the gateway takes any Markdown and names none of the rule's parts: a text with the rule's
    headings renamed or left out is taken as written."""
    renamed = STEP_TEXT.replace("Why now", "Reason").replace("### Expected", "#### Outcome").replace("Done when", "Check")
    assert ee_design._step_text(renamed, "the text of step 1") == renamed
    bare = "Shoppers lose their cart when the network drops.\n\nNothing else."
    assert ee_design._step_text(bare, "the text of step 1") == bare
    mail = "Write to ops@example.invalid for the key."  # an address is no mention
    assert ee_design._step_text(mail, "the text of step 1") == mail


@pytest.mark.parametrize("count", [15, 24])
def test_a_design_has_up_to_24_steps(dp, count):
    """#42: the design of #24 has 20 steps; the limit is 24, one more is refused."""
    assert ee_design.MAX_PARTS == 24
    _commit(dp.repo, text=order_text([[] for _ in range(count)]))  # #580: the file gives the order too
    _push(dp)
    parts = [{"title": f"Step {n}", "summary": f"Do part {n} of the change.", "after": []} for n in range(1, count + 1)]
    out = _propose({"design_path": DESIGN, "parts": parts})
    assert out["state"] == "proposed" and out["total"] == count and [p["n"] for p in out["parts"]] == list(range(1, count + 1))


def test_a_design_of_25_steps_is_refused_and_the_message_names_24(dp):
    _commit(dp.repo)
    _push(dp)
    parts = [{"title": f"Step {n}", "summary": f"Do part {n} of the change."} for n in range(1, 26)]
    with pytest.raises(ee_design.DesignError) as exc:
        _propose({"design_path": DESIGN, "parts": parts})
    assert exc.value.code == "too_many_parts" and "at most 24" in str(exc.value)
    with pytest.raises(ee_design.DesignError) as exc:
        _propose({"design_path": DESIGN, "parts": []})
    assert exc.value.code == "bad_part" and "1 to 24 steps" in str(exc.value)
    assert "proposal" not in ee_design.read_record("b1", 7)


# ------------------------------------------------------------------ the order is the design file's (#580)


def test_580_a_proposal_whose_order_differs_from_the_files_is_refused_and_names_the_step(dp):
    _commit(dp.repo, text=order_text([[], [1], [1]]))
    _push(dp)
    parts = [{"title": f"Step {n}", "summary": f"Do part {n}.", "after": a} for n, a in ((1, []), (2, [1]), (3, [2]))]
    with pytest.raises(ee_design.DesignError) as exc:
        _propose({"design_path": DESIGN, "parts": parts})
    assert exc.value.code == "order_differs" and exc.value.status == 409
    assert "step 3 comes after 1 in the design file and after 2 in the proposal" in exc.value.message
    assert "proposal" not in ee_design.read_record("b1", 7)
    parts[2]["after"] = [1]
    assert _propose({"design_path": DESIGN, "parts": parts})["state"] == "proposed"


def test_580_a_design_of_two_steps_with_no_order_in_its_file_is_refused(dp):
    _commit(dp.repo, text="# Offline cart\n\n## Steps\n\n1. Keep the cart\n2. Sync it\n")
    _push(dp)
    assert _code(_propose, {"design_path": DESIGN, "parts": PARTS}) == "order_missing"
    # one step needs no order
    out = _propose({"design_path": DESIGN, "parts": [PARTS[0]]})
    assert out["state"] == "proposed"


def test_580_a_flowchart_that_draws_another_order_is_refused(dp):
    text = order_text([[], [1]]).replace("  s1 --> s2\n", "  s2 --> s1\n")
    _commit(dp.repo, text=text)
    _push(dp)
    with pytest.raises(ee_design.DesignError) as exc:
        _propose({"design_path": DESIGN, "parts": PARTS})
    assert exc.value.code == "order_differs" and "flowchart" in exc.value.message
    _commit(dp.repo, text=order_text([[], [1]]).replace("```mermaid", "```text"))
    _push(dp)
    assert _code(_propose, {"design_path": DESIGN, "parts": PARTS}) == "order_missing"


def test_580_the_file_order_reads_the_forms_a_design_writes():
    from kirocrew_ee.issue_radar.backend import ee_design_route

    text = """# X

## Design

1. Not a step
   after: 9

## Steps

1. **Web export preset**: add it.
   - After: nothing
2. Build in CI.
   **after:** 1
3. Docs. after: is no line of its own here
   after: steps 1 and 2.

```mermaid
flowchart TD
  s1["Web export"] --> s2["Build"]
  s1 --> s3
  s2-->s3
```

## Backward compatibility
"""
    found = ee_design_route.file_order(text)
    assert found.after == [[], [1], [1, 2]]
    assert found.arrows == {(1, 2), (1, 3), (2, 3)}
    assert ee_design_route.order_problem(text, [[], [1], [1, 2]]) is None
    # The GPT review of !610: a chain and a group draw every edge they show, and lines no
    # design writes are read in linear time.
    # The Claude review of !610: reading the file keeps the 1 MiB push limit, and the comma
    # before "and" is read.
    assert ee_design.MAX_DESIGN_BYTES == 1024 * 1024 and ee_design.MAX_DESIGN_READ_BYTES == ee_design.MAX_DESIGN_BYTES
    assert ee_design_route.file_order(text.replace("after: steps 1 and 2.", "after: 1, 2, and 3")).after[2] == [1, 2, 3]
    # The GPT review of !610 (round 3): a Steps heading with trailing punctuation is the one
    # the review's reader takes too.
    for heading in ("## Steps.", "## Steps?", "## Steps:", "## steps !"):
        assert ee_design_route.file_order(text.replace("## Steps", heading)).after == [[], [1], [1, 2]], heading
    # The GPT review of !610 (round 5): a superscript digit is no number, and no crash.
    assert ee_design_route.file_order(text.replace("**after:** 1", "**after:** ²")).after == [[], None, [1, 2]]
    chained = text.replace('s1["Web export"] --> s2["Build"]\n  s1 --> s3\n  s2-->s3', 's1 --> s2 --> s3\n  s1 & s2 --> s3')
    assert ee_design_route.file_order(chained).arrows == {(1, 2), (1, 3), (2, 3)}
    # #583 (the GPT review of !612): a label is text: "Move uploads to s3" draws no arrow from s3.
    labelled = text.replace('s1["Web export"] --> s2["Build"]', 's1["Move uploads to s3"] -->|then s3| s2("Build s3")')
    assert ee_design_route.file_order(labelled).arrows == {(1, 2), (1, 3), (2, 3)}
    import time
    for line in ("   after: 1" + " " * 40_000 + "x", "   after:" + " **" * 20_000, "s1 " * 160):
        started = time.monotonic()
        ee_design_route.file_order("## Steps\n\n1. a\n```mermaid\n" + (line + "\n") * 300 + "```\n" + (line + "\n") * 300)
        assert time.monotonic() - started < 10, line[:20]


def test_no_proposal_for_a_branch_that_moved_or_a_design_handed_over(dp):
    _commit(dp.repo)
    _push(dp)
    _g(dp.bare, "update-ref", f"refs/heads/{BRANCH}", dp.gw.head["sha"])  # somebody reset the branch
    assert _code(_propose, {"design_path": DESIGN, "parts": PARTS}) == "branch_moved"
    rec = ee_design.read_record("b1", 7)
    ee_design._write_record({**rec, "state": "handed_over"})
    assert _code(_propose, {"design_path": DESIGN, "parts": PARTS}) == "handed_over"
    assert ee_design.command("b1", 7, {"command": "status"})["state"] == "handed_over"  # status always answers


# ------------------------------------------------------------------ which folder is a design


def test_a_folder_the_gateway_did_not_make_is_not_a_design(dp, tmp_path):
    assert ee_design_cmd.design_of(str(dp.repo)) == ("b1", "7")
    (dp.repo / "docs").mkdir()
    assert ee_design_cmd.design_of(str(dp.repo / "docs")) == ("b1", "7")  # any folder inside the clone
    for cwd in (tmp_path, dp.gw.home, dp.gw.work, dp.repo.parent, ee_design.ws_root(), ee_shim.steps_root()):
        assert ee_design_cmd.design_of(str(cwd)) is None
    # a marker made by hand, with no record: the folder reads as a design, the gateway refuses it
    fake = ee_design.ws_root() / "b1" / "99"
    (fake / "repo").mkdir(parents=True)
    (fake / ee_design.DESIGN_MARKER).write_text(json.dumps({"binding": "b1", "number": 99, "id": "0" * 32}))
    assert ee_design_cmd.design_of(str(fake / "repo")) == ("b1", "99")
    for doc in ({"command": "push", "head": "1" * 40, "branch": BRANCH}, {"command": "propose", "body": {}},
                {"command": "status"}):
        assert _code(ee_design.command, "b1", 99, doc) == "not_a_design"
    # a marker whose id is not the record's, a marker that is a link, a missing marker
    marker = ee_design.ws_root() / "b1" / "7" / ee_design.DESIGN_MARKER
    good = marker.read_text()
    marker.write_text(json.dumps({"binding": "b1", "number": 7, "id": "f" * 32}))
    assert _code(ee_design.command, "b1", 7, {"command": "status"}) == "not_a_design"
    marker.unlink()
    (tmp_path / "m").write_text(good)
    os.symlink(tmp_path / "m", marker)
    assert ee_design_cmd.design_of(str(dp.repo)) is None
    assert _code(ee_design.command, "b1", 7, {"command": "status"}) == "not_a_design"
    marker.unlink()
    assert _code(ee_design.command, "b1", 7, {"command": "status"}) == "not_a_design"
    assert _code(ee_design.command, "b1", 7, {"command": "merge"}) == "bad_request"


# ------------------------------------------------------------------ the inbox


def _call(doc: dict, binding: str = "b1", number: str = "7"):
    """`ee-design`'s side in a thread, the gateway's side here."""
    box: list = []
    t = threading.Thread(target=lambda: box.append(ee_design_cmd.client_call(binding, number, doc, timeout=60)))
    t.start()

    async def serve():
        for _ in range(400):
            if await ee_design_cmd.process_once() or not t.is_alive():
                return
            await asyncio.sleep(0.05)

    asyncio.run(serve())
    t.join(60)
    return box[0]


def test_a_request_travels_through_the_inbox_and_back(dp):
    sha = _commit(dp.repo)
    status, answer = _call({"command": "push"})
    assert status == 200 and answer["pushed"] is True and _forge_ref(dp.bare, BRANCH) == sha
    _g(dp.repo, "switch", "-q", "main")
    status, answer = _call({"command": "push"})
    assert status == 409 and answer["error"] == "branch_refused" and answer["message"]
    status, answer = _call({"command": "status"})
    assert status == 200 and answer["head"] == sha
    assert _call({"command": "status"}, number="99")[1]["error"] == "not_a_design"
    inbox = ee_design_cmd.inbox_root() / "b1" / "7"
    assert not list(inbox.iterdir()) and oct(inbox.stat().st_mode & 0o777) == "0o700"
    assert not [s for s in SECRETS if s in json.dumps(answer)]


def test_a_request_that_is_a_link_too_large_or_for_a_hand_made_design_is_refused(dp, tmp_path):
    inbox = ee_design_cmd.inbox_root() / "b1" / "7"
    inbox.mkdir(parents=True)
    (tmp_path / "real").write_text(json.dumps({"command": "status"}))
    os.symlink(tmp_path / "real", inbox / ("a" * 32 + ".req"))
    (inbox / ("b" * 32 + ".req")).write_text(json.dumps({"command": "propose", "body": {"x": "y" * ee_design_cmd.MAX_REQUEST}}))
    fake = ee_design.ws_root() / "b1" / "99"
    (fake / "repo").mkdir(parents=True)
    (fake / ee_design.DESIGN_MARKER).write_text(json.dumps({"binding": "b1", "number": 99, "id": "0" * 32}))
    box = ee_design_cmd.inbox_root() / "b1" / "99"
    box.mkdir(parents=True)
    (box / ("c" * 32 + ".req")).write_text(json.dumps({"command": "push", "head": "1" * 40, "branch": BRANCH}))
    asyncio.run(ee_design_cmd.process_once())
    answers = {p.name[0]: json.loads(p.read_text()) for p in [*inbox.glob("*.resp"), *box.glob("*.resp")]}
    assert answers["a"]["status"] == 400 and answers["b"]["status"] == 400
    assert answers["c"]["status"] == 403 and answers["c"]["body"]["error"] == "not_a_design"
    assert _forge_ref(dp.bare, BRANCH) is None


def test_the_inbox_reads_only_well_named_requests_in_real_folders(dp, tmp_path):
    root = ee_design_cmd.inbox_root()
    (root / "b1" / "7").mkdir(parents=True)
    (root / "b1" / "7" / "notes.txt").write_text("x")
    (root / "b1" / "7" / ("a" * 32 + ".req")).mkdir()  # a folder named like a request
    (root / "b1" / "seven").mkdir()
    (root / "b1" / "seven" / ("b" * 32 + ".req")).write_text("{}")
    (root / "Not A Binding").mkdir()
    os.symlink(tmp_path, root / "b2")
    assert ee_design_cmd._take_pending(100) == []
    (root / "b1" / "7" / ("c" * 32 + ".req")).write_text("not json")
    asyncio.run(ee_design_cmd.process_once())
    answer = json.loads((root / "b1" / "7" / ("c" * 32 + ".resp")).read_text())
    assert answer["status"] == 400 and answer["body"]["error"] == "bad_request"


# ------------------------------------------------------------------ what the forge's answers are read as


def _gitlab(monkeypatch, answers: dict):
    def api(path, *, host, **_kw):
        for key, value in answers.items():
            if key in path:
                if isinstance(value, Exception):
                    raise value
                return value
        raise AssertionError(path)

    monkeypatch.setattr(gitlab_client, "_glab_api", api)
    return {"forge_kind": "gitlab", "host": HOST, "project": "ee-probe/calc"}


def test_a_branch_is_absent_only_when_the_forge_says_404(monkeypatch):
    ctx = _gitlab(monkeypatch, {"branches/feature%2Fx": {"commit": {"id": "a" * 40}}})
    assert ee_design._branch_head(ctx, "feature/x") == "a" * 40
    ctx = _gitlab(monkeypatch, {"branches/": ProviderCliError("glab api failed: 404 Branch Not Found")})
    assert ee_design._branch_head(ctx, "feature/x") is None
    for answer in (ProviderCliError("glab api failed: 500"), ProviderCliError("timeout"), {"commit": {}}, [], {}):
        ctx = _gitlab(monkeypatch, {"branches/": answer})
        assert _code(ee_design._branch_head, ctx, "feature/x") == "forge_error"


def test_the_protected_list_is_read_whole_or_not_at_all(monkeypatch):
    ctx = _gitlab(monkeypatch, {"protected_branches": [{"name": "main"}, {"name": "release/*"}]})
    assert ee_design._protections(ctx, "feature/x") == ["main", "release/*"]
    ctx = _gitlab(monkeypatch, {"protected_branches": []})
    assert ee_design._protections(ctx, "feature/x") == []
    for answer in (ProviderCliError("glab api failed: 403"), ProviderCliError("glab api failed: 404"), {"message": "x"},
                   None, [{"name": ""}], [{"id": 1}], ["main"], [{"name": f"b{i}"} for i in range(100)]):
        ctx = _gitlab(monkeypatch, {"protected_branches": answer})
        assert _code(ee_design._protections, ctx, "feature/x") == "forge_error"


def _github(monkeypatch, answers: dict):
    """The forge client's `gh api <path> --jq <filter>`: a list endpoint's filter must
    walk the array (`.[] | ...`), as `jq` fails on `{name: .name}` applied to an array."""
    from kirocrew_ee.issue_radar.backend import github_client

    seen = []

    def api(path, jq_filter, *, paginate=True, **_kw):
        seen.append((path, jq_filter))
        for key, (is_list, value) in answers.items():
            if key in path:
                if isinstance(value, Exception):
                    raise value
                if is_list and not jq_filter.startswith(".[] | "):
                    raise ProviderCliError('gh api failed: jq: Cannot index array with "name"')
                return value
        raise AssertionError(path)

    monkeypatch.setattr(github_client, "_run_gh_api", api)
    return {"forge_kind": "github", "host": "github.com", "project": "o/r"}, seen


def test_the_github_protections_are_read_from_two_lists(monkeypatch):
    ctx, seen = _github(monkeypatch, {"rules/branches/": (True, []), "branches?protected=true": (True, [{"name": "main"}])})
    assert ee_design._protections(ctx, "feature/x") == ["main"]
    assert [p for p, _f in seen] == ["repos/o/r/rules/branches/feature%2Fx", "repos/o/r/branches?protected=true&per_page=100"]
    # no protected branch and no rule at all: an empty answer is an answer
    ctx, _ = _github(monkeypatch, {"rules/branches/": (True, []), "branches?protected=true": (True, [])})
    assert ee_design._protections(ctx, "feature/x") == []
    # a ruleset applies to the name: the branch counts as protected
    ctx, _ = _github(monkeypatch, {"rules/branches/": (True, [{"type": "pull_request"}]), "branches?protected=true": (True, [])})
    assert ee_design._protections(ctx, "feature/x") == ["feature/x"]
    assert ee_design.covers("feature/x", "feature/x")
    # a private repository on a plan without rulesets (GitHub's own words, seen live): no rule can exist
    no_plan = ProviderCliError("gh api repos/o/r/rules/branches/feature%2Fx failed (exit 1): gh: Upgrade to GitHub Pro "
                               "or make this repository public to enable this feature. (HTTP 403)")
    ctx, _ = _github(monkeypatch, {"rules/branches/": (True, no_plan), "branches?protected=true": (True, [{"name": "main"}])})
    assert ee_design._protections(ctx, "feature/x") == ["main"]
    # a full page, an error on either read, a row without a name: refused, never "not protected"
    for answers in (
        {"rules/branches/": (True, []), "branches?protected=true": (True, [{"name": f"b{i}"} for i in range(100)])},
        {"rules/branches/": (True, ProviderCliError("gh api failed: 403")), "branches?protected=true": (True, [])},
        {"rules/branches/": (True, ProviderCliError("gh: Resource not accessible by personal access token (HTTP 403)")),
         "branches?protected=true": (True, [])},
        {"rules/branches/": (True, ProviderCliError("gh: to enable this feature, try later (HTTP 500)")),
         "branches?protected=true": (True, [])},
        # a 403 with only one half of the plan sentence
        {"rules/branches/": (True, ProviderCliError("gh: Upgrade to GitHub Pro to read this. (HTTP 403)")),
         "branches?protected=true": (True, [])},
        {"rules/branches/": (True, ProviderCliError("gh: Ask an owner to enable this feature. (HTTP 403)")),
         "branches?protected=true": (True, [])},
        # the plan answer, but the protected branches cannot be read, or not in full
        {"rules/branches/": (True, no_plan), "branches?protected=true": (True, ProviderCliError("gh api failed: 500"))},
        {"rules/branches/": (True, no_plan), "branches?protected=true": (True, [{"name": f"b{i}"} for i in range(100)])},
        {"rules/branches/": (True, no_plan), "branches?protected=true": (True, [{"name": None}])},
        {"rules/branches/": (True, []), "branches?protected=true": (True, ProviderCliError("gh api failed: 500"))},
        {"rules/branches/": (True, []), "branches?protected=true": (True, [{"name": None}])},
    ):
        ctx, _ = _github(monkeypatch, answers)
        assert _code(ee_design._protections, ctx, "feature/x") == "forge_error"


def test_the_github_branch_and_file_reads(monkeypatch):
    ctx, _ = _github(monkeypatch, {"branches/feature%2Fx": (False, [{"sha": "a" * 40}])})
    assert ee_design._branch_head(ctx, "feature/x") == "a" * 40
    ctx, _ = _github(monkeypatch, {"branches/": (False, ProviderCliError("gh api failed: HTTP 404: Branch not found"))})
    assert ee_design._branch_head(ctx, "feature/x") is None
    for answer in (ProviderCliError("gh api failed: HTTP 502"), [], [{"sha": ""}]):
        ctx, _ = _github(monkeypatch, {"branches/": (False, answer)})
        assert _code(ee_design._branch_head, ctx, "feature/x") == "forge_error"
    ctx, _ = _github(monkeypatch, {"contents/": (False, [{"path": DESIGN}])})
    assert ee_design._file_at(ctx, DESIGN, "a" * 40) is True
    ctx, _ = _github(monkeypatch, {"contents/": (False, ProviderCliError("gh api failed: HTTP 404"))})
    assert ee_design._file_at(ctx, DESIGN, "a" * 40) is False
    assert ee_design._request_open(ctx, "feature/x") is False  # nothing is read on GitHub


# ------------------------------------------------------------------ the three refusals, every spelling


@pytest.mark.parametrize("tool,args", [
    ("glab", ["mr", "approve", "58"]), ("glab", ["mr", "approve", "58", "-R", "ee-probe/calc"]),
    ("glab", ["-R", "ee-probe/calc", "mr", "approve", "58"]),
    ("gh", ["pr", "review", "58", "--approve"]), ("gh", ["pr", "review", "--approve", "58", "-b", "ok"]),
    ("gh", ["pr", "review", "-a", "58"]),
    ("glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/merge_requests/58/approve"]),
    ("glab", ["api", "--method", "POST", "/projects/1/merge_requests/58/approve/"]),
    ("gh", ["api", "-X", "POST", "repos/o/r/pulls/58/reviews", "-f", "event=APPROVE"]),
])
def test_an_approval_is_refused_in_the_chats_words(tool, args):
    text = ee_design_cmd.forge_refusal(tool, args)
    assert text.startswith("I cannot approve a merge request as you. An approval has to come from a person. Open ")
    assert text.endswith(" and approve it there.")
    if "58" in args:
        assert ("!58" if tool == "glab" else "#58") in text


@pytest.mark.parametrize("tool,args", [
    ("glab", ["mr", "merge", "58"]), ("glab", ["mr", "merge", "58", "--squash", "-y"]), ("gh", ["pr", "merge", "58"]),
    ("gh", ["pr", "merge", "--auto", "--merge", "58"]),
    ("glab", ["api", "-X", "PUT", "projects/ee-probe%2Fcalc/merge_requests/58/merge"]),
    ("gh", ["api", "-X", "PUT", "repos/o/r/pulls/58/merge"]),
])
def test_a_merge_is_refused_in_the_chats_words(tool, args):
    assert ee_design_cmd.forge_refusal(tool, args) == \
        "I cannot merge. After you approve, the merger merges it on its own, usually within a minute."


@pytest.mark.parametrize("tool,args", [
    ("glab", ["mr", "list"]), ("glab", ["issue", "create", "-t", "x"]), ("gh", ["pr", "review", "58", "--comment", "-b", "x"]),
    ("glab", ["api", "projects/1/merge_requests/58/approvals"]), ("glab", ["mr", "create"]), ("gh", ["issue", "edit", "1"]),
])
def test_other_refused_calls_keep_the_shims_ordinary_refusal(tool, args):
    assert ee_design_cmd.forge_refusal(tool, args) is None


def test_the_refusal_wording_is_only_for_a_design_clone(dp, tmp_path):
    inside = ee_shim._design_refusal(str(dp.repo), "git", ["push", "origin", "main"])
    assert str(inside).startswith("I cannot push with `git push` as you.") and "`ee-design push`" in str(inside)
    assert "merge" in str(ee_shim._design_refusal(str(dp.repo), "glab", ["mr", "merge", "58"]))
    assert ee_shim._design_refusal(str(dp.repo), "glab", ["mr", "create"]) is None
    for cwd in (tmp_path, dp.gw.home, dp.gw.work):  # a crew's folder, a scratch folder, the person's own clone
        assert ee_shim._design_refusal(str(cwd), "git", ["push"]) is None
        assert ee_shim._design_refusal(str(cwd), "glab", ["mr", "approve", "58"]) is None
    assert set(ee_design_cmd.REFUSALS) == {"push_default", "push_protected", "push_plain", "approve", "merge"}
    assert ee_shim.DESIGN_CLI in ee_shim.LINKS
