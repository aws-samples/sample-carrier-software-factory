"""Text anyone can write (a description, a comment) and lists a forge may cut short.

The merger and the CI jobs read both on every pass, so a pattern must stay linear in its input
and a list that is shorter than the forge's own count must stop the rule that reads it.
"""

from __future__ import annotations

import os
import time

import pytest

import backlog
import fcore
import merger
import shots
from fcore import Comment, ForgeError, fixes_issues, parse_config, parse_overrides, triage_citation
from harness import Scn, build, factory_yml, merged

N = 65536  # the longest comment or description GitHub accepts, in characters


def cpu_seconds(call, runs=3):
    """The least CPU time of this process over a few runs of `call`. Wall time on a busy runner
    measures the other jobs: one of these tests took over a second there with nothing wrong."""
    best = None
    for _ in range(runs):
        start = time.process_time()
        call()
        took = time.process_time() - start
        best = took if best is None else min(best, took)
        if best < 0.5:
            break
    return best
SHA = "a" * 40
WHY = "the finding names a file this change does not touch"
OVERRIDE_LINE = f"/factory override ai-review {SHA} false-positive: {WHY}"

# What made the old patterns slow: under `(?m)` a `\s*` after `^` walks every blank line that
# follows, from each of them; two neighbouring runs share one long run of spaces; an unbounded
# `[^x]*` is walked again from every place the pattern can start.
HOSTILE = {
    "blank lines": "\n" * N,
    "blank lines, then text": "\n" * (N - 1) + "x",
    "spaces": " " * N,
    "fixes, spaces": "Fixes" + " " * (N - 10) + "x",
    "fixes, number, spaces": "Fixes #1" + " " * (N - 10) + "x",
    "spec, spaces": "Spec: `a.md:1`" + " " * (N - 20) + "x",
    "spec, quotes": 'Spec: `a.md:1` "' + '" ' * (N // 2 - 20) + "x",
    "override, spaces": f"/factory override ai-review {SHA} false-positive" + " " * (N - 100) + "x",
    "override, reason and spaces": OVERRIDE_LINE + " " * (N - 200) + "x" + " " * 50 + "y",
    "override repeated": ("/factory override ai-review " * (N // 28)),
    "open image": "![" * (N // 2),
    "open image, link": "![a](" * (N // 5),
    "open tag": "<img " * (N // 5),
    "open tag, src": "<img src " * (N // 9),
    "open tag, open quote": "<img src='" * (N // 10),
    "open tag, src, spaces": "<img src=" + " " * (N - 20) + "x",
    "open image, long link": "![a](" + "x" * (N - 10),
    # A part that can end at each of many colons, then a line end the tail could fail on.
    "override, url of colons, lone CR": f"/factory override ai-review {SHA} infra-failure https://"
                                        + ":x" * 32700 + "\rz",
    "override, model of colons, lone CR": f"/factory override ai-review {SHA} false-positive model="
                                          + ":x" * 32700 + "\r\r\n",
    "override, url of colons": f"/factory override ai-review {SHA} infra-failure https://" + ":" * 65000,
    # The reviewers' own texts.
    "override, model of colons, CR, x": f"/factory override ai-review {SHA} false-positive model="
                                        + ":" * 32768 + "\rx",
    "override, url of colons, CR, x": f"/factory override ai-review {SHA} infra-failure https://"
                                      + ":" * 32768 + "\rx",
    "backlog mark, pairs, no end": "<!-- factory-backlog " + "a=b" * 40,
    "backlog mark, many pairs": "<!-- factory-backlog " + "a=b " * 16000 + "!",
}
PATTERNS = ["SPEC_LINE", "FIXES", "OVERRIDE", "IMAGE", "IMAGE_LINK", "LINK", "STEP_BRANCH", "MARK"]


@pytest.mark.parametrize("pattern", PATTERNS)
@pytest.mark.parametrize("name", sorted(HOSTILE))
def test_patterns_over_untrusted_text_stay_fast(pattern, name):
    rx = getattr({"LINK": shots, "STEP_BRANCH": backlog, "MARK": backlog}.get(pattern, fcore), pattern)
    text = HOSTILE[name]
    assert len(text) <= N
    took = cpu_seconds(lambda: rx.findall(text))
    # The old patterns took 10 to 40 seconds on these; the new ones 0.35 s at most.
    assert took < 1.0, f"{pattern} took {took:.1f}s on {name}"


def test_the_patterns_still_read_what_they_read_before():
    cfg = parse_config(factory_yml("gitlab"))
    # Fixes lines: one per line, any of the verbs, CRLF line ends as a web form sends them.
    assert fixes_issues("Repro\r\n\r\nFixes #12\r\n  closes: #3 .\r\nResolved #4.\r\n") == [3, 4, 12]
    assert fixes_issues("\tFIXED\t#7\t") == [7]
    # A non-breaking space, as a Mac keyboard or pasted rich text leaves it.
    assert fixes_issues("Fixes\xa0#8\xa0\nCloses\xa0:\xa0#9") == [8, 9]
    assert fixes_issues("fixes#2\nprefixes #3\nFixes\n#5") == []


def test_a_closing_line_may_go_on_after_the_issue():
    # A crew's real first lines (stand run of 2026-11-12, parts of a design): the merger read no
    # issue in them, said "closes no open issue" and reported `closes: []`.
    assert fixes_issues("Closes #35. Step 1 of docs/designs/host-checklist.md: new "
                        "docs/guides/host-checklist.md with the four groups in order.") == [35]
    assert fixes_issues("Closes #36. Step 2 of docs/designs/host-checklist.md: one Hosts line under the "
                        "Players line in README.md.\r\n\r\nOnly these two files change.") == [36]
    # Text, punctuation or more references after the first one.
    assert fixes_issues("Fixes #1 and more") == [1]
    assert fixes_issues("Fixes #12: the counter\nResolves #3, #4 and #5 (see the design)\ncloses #6 & #7") \
        == [3, 4, 5, 6, 7, 12]
    assert fixes_issues("Closes #8 #9, then text about #10") == [8, 9]
    # Not a reference right after the keyword: nothing is read from the line.
    assert fixes_issues("Fixes #12abc\nCloses #1#2\nFixes the bug in #4\nCloses group/app#5\nFixes # 6") == []
    # The keyword is the start of the line: not inside a sentence, a quote or a list item.
    assert fixes_issues("This closes #3.\n> Fixes #4\n- Closes #5\n`Fixes #6`") == []
    # A reference that is none ends the list; the ones before it stay.
    assert fixes_issues("Closes #1, #2x and #3") == [1]


def test_a_long_closing_line_is_read_in_linear_time():
    for text in ("Closes #1" + ", #2" * (N // 4 - 10), "Closes #1" + " " * (N - 20) + "#",
                 "Closes #1 " + "and " * (N // 4 - 10), "\n".join(["Closes #1. x"] * (N // 13))):
        assert len(text) <= N
        assert cpu_seconds(lambda: fixes_issues(text)) < 1.0, text[:30]


def test_the_other_patterns_still_read_what_they_read_before():
    cfg = parse_config(factory_yml("gitlab"))
    # The triager's citation.
    for line in ('Spec: `docs/a.md:42` "the line"', '  Spec: docs/a.md:42 — “the line”  \r',
                 'Spec:`docs/a.md:42`:"the line"', 'Spec: `docs/a.md:42` - "the line"\t'):
        c = triage_citation([Comment("crew", f"{fcore.TRIAGE_MARK}\r\nTier 1.\r\n{line}\nmore")], cfg)
        assert c and (c.path, c.line, c.quote) == ("docs/a.md", 42, "the line"), line
    assert triage_citation([Comment("crew", f'{fcore.TRIAGE_MARK}\nSpec: `docs/a.md:42`\n"the line"')], cfg) is None
    # An override: the reason without the spaces or the CR that end the line.
    for body in (OVERRIDE_LINE, "  " + OVERRIDE_LINE + " \t", OVERRIDE_LINE.replace(" ", "\xa0", 5) + "\xa0",
                 OVERRIDE_LINE + "\r\r\n", "x\r\n" + OVERRIDE_LINE + "  \r\ny",
                 OVERRIDE_LINE.replace(" ", "\t", 5),
                 OVERRIDE_LINE.replace("false-positive:", "false-positive model=m-one :")):
        got = parse_overrides([Comment("alice", body)], SHA, cfg)
        assert [o.reason for o in got] == [WHY], body
    for cls in ("pre-existing #12", "deferred #3 model=m-two", "infra-failure https://ci.example/j/1?a=b:c"):
        got = parse_overrides([Comment("alice", OVERRIDE_LINE.replace("false-positive", cls))], SHA, cfg)
        assert [(o.cls + " " + o.ref, o.reason) for o in got] == [(" ".join(cls.split()[:2]), WHY)], cls
    # A placeholder left where the reason goes is no reason, whatever its length.
    for left in ("<reason, 20 to 500 characters>", "<why this block is released, in a sentence>"):
        assert parse_overrides([Comment("alice", OVERRIDE_LINE.replace(WHY, left))], SHA, cfg) == [], left
    for kept in ("<b>a reason that only starts with a tag", "the type is List<int> and not a set, see #1",
                 "<the finding> names a file this change does not touch"):
        assert len(parse_overrides([Comment("alice", OVERRIDE_LINE.replace(WHY, kept))], SHA, cfg)) == 1, kept
    # An override is one line: its parts on separate lines are not one.
    split = OVERRIDE_LINE.replace(" false-positive", "\nfalse-positive")
    assert parse_overrides([Comment("alice", split)], SHA, cfg) == []
    # A screenshot.
    for text in ("![lobby](https://x.example/a.png)", "![](a.png)", "![a\nb]( a.png)", '<img src="a.png">',
                 '<IMG width="10"\nalt="x" SRC = "a.png">', "![" * 50 + "![a](b)"):
        assert fcore.IMAGE.search(text), text
    for text in ("![lobby]", "![lobby]()", "<img alt='x'>", "<imgsrc=a>", "[a](b)"):
        assert not fcore.IMAGE.search(text), text


def test_a_backlog_decision_mark_reads_as_before():
    from backlog import parse_decision

    for body, want in [("x\n<!-- factory-backlog decision=keep -->", {}),
                       ("<!--factory-backlog   decision=keep  until=2026-12-01 by=alice-->", {"until": "2026-12-01", "by": "alice"}),
                       ("<!-- factory-backlog decision=keep a=b-->", {"a": "b"})]:
        m = backlog.MARK.search(body)
        attrs = dict(kv.split("=", 1) for kv in m.group(1).split())
        assert attrs.pop("decision") == "keep" and attrs == want, body
    assert parse_decision(Comment("alice", "<!-- factory-backlog decision -->")) is None
    assert backlog.MARK.search("<!-- factory-backlog -->") is None


def test_a_github_file_list_shorter_than_the_pull_request_stops_the_merge():
    # GitHub lists at most 3,000 files; the pull request itself says how many it changes.
    forge, fake = build("github", Scn(paths=["app/counter.py"], changed_files=3001))
    mr = forge.get_mr(7)
    with pytest.raises(ForgeError, match="changes 3001 files and GitHub lists at most 3000"):
        forge.changed_paths(mr)
    assert not any(c[1].endswith("/files") for c in fake.calls)      # not paged for nothing
    out = merger.merge_pass(forge)
    assert not merged(fake), out
    forge, fake = build("github", Scn(paths=["app/counter.py"], changed_files=2))
    with pytest.raises(ForgeError, match="changes 2 files and GitHub listed 1"):
        forge.changed_paths(forge.get_mr(7))
    # A push between the merger's read of the pull request and this one: the list is another
    # commit's, so it is not used.
    forge, fake = build("github", Scn())
    mr = forge.get_mr(7)
    fake.routes[("GET", "/repos/grp/app/pulls/7")]["head"]["sha"] = "c" * 40
    with pytest.raises(ForgeError, match="moved on"):
        forge.changed_paths(mr)
    assert not any(c[1].endswith("/files") for c in fake.calls)
    # A row GitHub repeats across pages during a push does not stand in for a missing file.
    forge, fake = build("github", Scn(paths=["app/counter.py", "app/counter.py"], changed_files=2))
    with pytest.raises(ForgeError, match="listed 1"):
        forge.changed_paths(forge.get_mr(7))
    # The same pull request with the whole list merges, renames counted once.
    forge, fake = build("github", Scn(paths=["app/counter.py", "app/b.py"], changed_files=2))
    assert forge.changed_paths(forge.get_mr(7)) == ["app/b.py", "app/counter.py"]
    # A list longer than the count (a push between the two reads) is still a whole list.
    forge, _ = build("github", Scn(paths=["a.py", "b.py"], changed_files=1))
    assert forge.changed_paths(forge.get_mr(7)) == ["a.py", "b.py"]


@pytest.mark.parametrize("count", [None, "2", True, 1.0])
def test_a_github_pull_request_without_a_file_count_stops_the_merge(count):
    forge, fake = build("github", Scn())
    pr = fake.routes[("GET", "/repos/grp/app/pulls/7")]
    if count is None:
        del pr["changed_files"]
    else:
        pr["changed_files"] = count
    with pytest.raises(ForgeError):
        forge.changed_paths(forge.get_mr(7))
    merger.merge_pass(forge)
    assert not merged(fake)


# #347, review of !474: Issue Radar's page reads the closing lines of a merge request as the merger
# does, so a request the merger holds for a locked step it closes is the one the page calls held. The
# app cannot import the merger (a script of its own) and keeps a copy in route_view.py; this holds the
# copy to fixes_issues above. The copy is run from its source: the app's imports need its venv.
ROUTE_VIEW = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "apps", "issue-radar-ee",
                          "src", "kirocrew_ee", "issue_radar", "backend", "route_view.py")


def test_issue_radar_reads_closing_lines_as_the_merger_does():
    import re
    with open(ROUTE_VIEW, encoding="utf-8") as fh:
        src = fh.read()
    ns = {"re": re}
    exec(compile(src[src.index("\n_W = ") + 1:src.index("\ndef closed_by")], ROUTE_VIEW, "exec"), ns)  # noqa: S102
    for body in ("Closes #301, #302 and #303", "Fixes: #5", "this closes #3", "> Closes #4", "- Closes #6",
                 "Resolves #3, #4 and #5: done", "Closes #12abc", "Closes #1#2", "Closes #35. Step 1",
                 "closes #7 & #8", "Fixed #9\nCloses #10", "Closes\u00a0#11", "  Resolved: #12, #13",
                 "Repro\r\n\r\nFixes #12\r\n  closes: #3 .\r\nResolved #4.\r\n", "\tFIXED\t#7\t", ""):
        assert ns["fixes_issues"](body) == fixes_issues(body), body


def test_many_image_links_are_read_in_linear_time():
    # #456, review of !480: one comment of distinct image links, written by anyone who can comment.
    text = "".join(f"![a](https://x.example/{i}.png)" for i in range(N // 30))
    took = cpu_seconds(lambda: fcore.image_links([text, text]))
    assert took < 1.0, f"image_links took {took:.1f}s"
    links = fcore.image_links([text])
    assert len(links) == N // 30 and links[0] == "https://x.example/0.png"
    assert fcore.image_links(["![a](b) ![c](b) <img src='d'>"]) == ["b", "d"]
