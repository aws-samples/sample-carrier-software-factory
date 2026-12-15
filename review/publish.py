#!/usr/bin/env python3
"""Show one AI review on its pull request (GitHub) or merge request (GitLab).

Usage: publish.py --model <model> --dir <folder that holds .review/> [--summary <file>]

The CI job review-comment-<model slug> runs it after ai-review-<model slug>, on that job's
artifact. Every run posts a NEW comment for its round (#505): the verdict, what the change does,
the findings by severity, and folded under it how the review ran and, for a blocked review, the
`/factory override` lines a person can copy. The model's earlier comments are folded, word for
word, under their heading. A run whose head and verdict the newest comment already gives posts
nothing. With --summary it also writes the whole review there (GitHub's job summary).

The job that runs this holds a token that can comment and nothing else: no model key, and no
code of the merge request. Everything in the artifact is DATA an author can influence (the
review quotes the diff, and a folder named .review/ can be committed or left behind), so:

- the verdict is the review job's exit code, which review.sh records in `result` together
  with the commit; no `result`, one for another commit, or exit 3 (the review was not
  needed) publishes nothing;
- PASS is said only when the FORGE also reports the review job as succeeded, so a planted
  `result` cannot say it; a PASS the job reused (`reused`, #613) gets a short comment that
  names the earlier head and says no model ran;
- every piece of the review's text goes into the comment as one inline code span on a line
  this script starts, except two plain-text fields, each one escaped paragraph (plain()) on a
  line this script starts: a blocking finding's `explain` (#86), after `> `, and the review's
  `summary` (#505), after `**What it changes:** `. None can become a heading, a link, a
  mention, an image, a quick action, an HTML comment or an override line;
- the override lines are ready up to the reason and end in `: ` with none, so the comment
  itself is never an override, whoever posts it (a class word alone is no reason);
- nothing from the review is printed to the job log (GitHub reads workflow commands there).

A run for a commit that is not the merge request's head publishes nothing, so a late job does
not put an old verdict over a newer one. That also covers a GitLab merged-results pipeline or
merge train, which runs on a merge commit: the factory does not support those (go-live.md), and
an override line with that commit would be ignored by the merger.

It reads from the environment what tier.py reads, with a token that may write: GITHUB_TOKEN,
GITHUB_REPOSITORY, FACTORY_PR_NUMBER, FACTORY_HEAD_SHA, FACTORY_REVIEW_RESULT (GitHub);
FACTORY_COMMENT_TOKEN, CI_API_V4_URL, CI_PROJECT_ID, CI_MERGE_REQUEST_IID, CI_COMMIT_SHA,
CI_PIPELINE_ID (GitLab).

Exit 0: posted, or nothing to post (no review ran, no token, the token cannot write).
Exit 1: the forge refused or failed otherwise. Exit 2: wrong usage.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
for p in (os.path.join(HERE, ".."), os.path.join(HERE, "..", "factory")):  # vendored, package
    if os.path.isfile(os.path.join(p, "fcore.py")):
        sys.path.insert(0, os.path.abspath(p))
        break

from fcore import ForgeError, review_job  # noqa: E402
from forges import GitHub, GitLab  # noqa: E402

sys.path.insert(0, HERE)
import lens_reads  # noqa: E402
import repo_rules  # noqa: E402

MAX_REVIEW = 2 * 1024 * 1024   # bytes of review.md read, from its end (the verdict is there)
MAX_LISTED = 20                # findings listed per severity; the rest are counted
MAX_FIELD = 200                # characters of one field of a finding
MAX_SUMMARY = 900_000          # bytes; GitHub takes 1 MiB of job summary per step
ANCHORS = {"security", "crash", "data-loss", "corruption", "guard-removal", "broken-contract",
           "design-one-way-door", "product-shape", "evidence-gap", "evidence-mismatch", "none"}
GITHUB_BOT = "github-actions[bot]"   # the author of what a workflow's own token posts
SHA = re.compile(r"[0-9a-f]{40}\Z")
MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,99}\Z")
RESULT = re.compile(r"(\d{1,3}) ([0-9a-f]{40})\n?\Z", re.ASCII)

PASS, BLOCK, INFRA, FAILED = "PASS", "BLOCK", "INFRA FAILURE", "FAILED"
SAYS = {
    PASS: "No blocking finding.",
    BLOCK: "The review blocks this change.",
    INFRA: "A part of the review did not run and nothing was found: retry the job.",
    FAILED: "The review did not finish with a verdict (see the job's log): not checked is not clean.",
}


def mark(job: str) -> str:
    """The first line of the comment: how a later run finds the comment to edit."""
    return f"<!-- factory-review {job} -->"


def inline(text, limit: int = MAX_FIELD) -> str:
    """Untrusted text as one inline code span: one line, no control or invisible characters,
    no backtick to end the span early, and none of the tokens another reader of comments looks
    for anywhere in a body (an image for the screenshot rule, an HTML comment marker)."""
    s = "".join(" " if c.isspace() else c for c in str(text)[:50 * limit]
                if c.isspace() or unicodedata.category(c) not in ("Cc", "Cf", "Cs", "Co", "Cn"))
    s = " ".join(s.split()).replace("`", "'")
    s = s.replace("![", "! [").replace("<!--", "<! --").replace("-->", "-- >")
    s = re.sub(r"(?i)<(?=/?img)", "< ", s)
    if len(s) > limit:
        s = s[:limit].rstrip() + "…"
    return f"`{s}`" if s else "`-`"


def _read(root: str, path: str) -> str | None:
    """The end of a plain file inside `root`, never a link out of it."""
    if os.path.islink(path) or not os.path.isfile(path) or \
            not os.path.realpath(path).startswith(os.path.realpath(root) + os.sep):
        return None
    with open(path, "rb") as fh:
        fh.seek(max(0, os.path.getsize(path) - MAX_REVIEW))
        return fh.read(MAX_REVIEW).decode("utf-8", "replace")


def read_result(root: str, slug: str, head: str):
    """(exit code, review text) of the review of `head`, or None when there is nothing to
    publish: review.sh recorded no result, one for another commit, or exit 3 (not needed)."""
    base = os.path.join(root, ".review", slug)
    m = RESULT.match(_read(root, os.path.join(base, "result")) or "")
    if not m or m.group(2) != head or int(m.group(1)) == 3:
        return None
    return int(m.group(1)), _read(root, os.path.join(base, "review.md")) or ""


def read_advisory(root: str, slug: str) -> set[str]:
    """The ids of the advisory review rules this review was given (#156, prepare.py's
    advisory-rules.txt in the artifact); none when the file is not there."""
    return repo_rules.read_advisory(_read(root, os.path.join(root, ".review", slug, repo_rules.ADVISORY_FILE)))


def verdict(code: int, text: str, job_ok: bool) -> str:
    """review.sh's own decision, read from its exit code; never from the review's words alone.
    `job_ok`: the forge reports the review job as succeeded. Without that there is no PASS."""
    if code == 0:
        return PASS if job_ok else FAILED
    if code == 4:
        return INFRA
    lines = [ln.rstrip("\r").strip() for ln in text.split("\n") if ln.strip()]
    return BLOCK if code == 1 and lines and lines[-1] == "VERDICT: BLOCK" else FAILED


def last_json(text: str) -> dict | None:
    """The review's last JSON block as an object; None when it cannot be read."""
    # The last block only, found from the end: a pattern over the whole text is tried again
    # from every "```json" in it, minutes on a crafted review of a few hundred kilobytes.
    start = text.rfind("```json")
    line_end = text.find("\n", start)
    end = text.find("\n```", line_end)
    if start < 0 or line_end < 0 or end < 0 or text[start + len("```json"):line_end].strip():
        return None
    try:
        data = json.loads(text[line_end + 1:end])
    except (ValueError, TypeError, RecursionError):
        return None
    return data if isinstance(data, dict) else None


def findings(text: str, advisory: set[str] | frozenset = frozenset()):
    """(blocking, advisory) from the review's last JSON block; None when it cannot be read. A
    blocking finding under one of the *advisory* review rules is advisory, as review.sh read it."""
    data = last_json(text)
    if data is None:
        return None
    rows = data.get("findings")
    if rows is None:
        rows = []
    if not isinstance(rows, list):
        return None
    rows = repo_rules.demote([f for f in rows if isinstance(f, dict)], set(advisory))
    return ([f for f in rows if f.get("severity") == "blocking"],
            [f for f in rows if f.get("severity") != "blocking"])


MAX_PLAIN = 900                # characters of a finding's explanation for the person


def plain(text, limit: int = MAX_PLAIN) -> str:
    """Untrusted text as one plain paragraph a person reads (#86): sentences, not code marks.
    Every character Markdown, a mention, a link, a quick action or an HTML comment could start
    from is escaped or broken, so the text stays text; the caller puts it after `> `, so no
    line of it starts with `/`. Control and invisible characters go, whitespace folds."""
    s = "".join(" " if c.isspace() else c for c in str(text)[:4 * limit]
                if c.isspace() or unicodedata.category(c) not in ("Cc", "Cf", "Cs", "Co", "Cn"))
    s = " ".join(s.split())
    if len(s) > limit:
        s = s[:limit].rstrip() + "…"
    # No `<` or `>` at all (an HTML tag, a comment marker, an image the screenshot rule would
    # count), and no backtick (a code span the text could open): look-alike characters.
    s = s.replace("<", "\u2039").replace(">", "\u203a").replace("`", "'")
    s = re.sub(r"([\\*_{}\[\]()#+\-.!|~^$&])", r"\\\1", s)
    # A mention and an autolinked address need their characters side by side: a code mark breaks
    # them, and the person still reads the word.
    s = s.replace("@", "`@`").replace("://", "`:`//").replace("www\\.", "www`.`")
    return s


def _finding(f: dict) -> list[str]:
    """One finding as four short lines (#505): what is wrong; what breaks; where; how to fix it."""
    line = f.get("line")
    where = str(f.get("file") or "?")[:MAX_FIELD] + (
        f":{line}" if isinstance(line, int) and not isinstance(line, bool) else "")
    head = f"- {inline(f.get('headline') or f.get('consequence') or '')}"
    anchor = f.get("anchor")
    if f.get("severity") == "blocking":
        head += f" (anchor {inline(anchor if isinstance(anchor, str) and anchor in ANCHORS else 'unknown', 30)})"
    rule = f.get("rule")
    if isinstance(rule, str) and rule.strip():
        head += f" (rule {inline(rule.strip(), 60)}" + (", advisory: never blocks)" if f.get("demoted") else ")")
    out = [head]
    if f.get("consequence") and f.get("headline"):
        out.append(f"  Breaks: {inline(f['consequence'])}")
    out.append(f"  Where: {inline(where)}")
    if f.get("fix"):
        out.append(f"  Fix: {inline(f['fix'])}")
    return out


def held_of(f: dict) -> str | None:
    """#626: the head sha an advisory finding is held back by (the convergence rule), or None.
    ``held`` on a blocking finding means nothing."""
    h = f.get("held")
    if f.get("severity") == "blocking" or not isinstance(h, str) or not h.strip():
        return None
    return h.strip()


def _section(title: str, rows: list, note: str = "") -> list[str]:
    out = [f"**{title} ({len(rows)})**", ""] + ([note, ""] if note else [])
    for f in rows[:MAX_LISTED]:
        # A blocking finding's explanation for the person comes first (#86), in plain words.
        if f.get("severity") == "blocking" and isinstance(f.get("explain"), str) and f["explain"].strip():
            out += [f"> {plain(f['explain'])}", ""]
        out += _finding(f) + [""]
    if len(rows) > MAX_LISTED:
        out += [f"- and {len(rows) - MAX_LISTED} more, in the full review", ""]
    return out


def ready_lines(model: str, head: str, both: bool = False) -> list[str]:
    """The override lines a person pastes and ends with a reason (#86). Each ends in `: ` with
    no reason, so as it stands it is no override, whoever posts it (a reason has 20 to 500
    characters; a person's free line needs some words)."""
    out = ["To release this block, a person in `humans` pastes one of these lines and writes the "
           "reason at the end (20 to 500 characters, in their own words).", "",
           "- Classes: `owner-decision`, you decide to merge it as it is; `false-positive`, the finding is "
           "wrong; `not-applicable`, the rule does not apply to this change.",
           "- With an argument: `pre-existing #<issue>` (the defect was there before this change, the "
           "issue tracks it), `deferred #<issue>` (fixed later, in that issue), `infra-failure <job URL>` "
           "(the review did not run properly; that job shows it).", "", "```"]
    out += [f"/factory override ai-review {head} {cls} model={model}: "
            for cls in ("owner-decision", "false-positive", "not-applicable")]
    out += ["```", ""]
    if both:
        out += ["Both reviews block this commit. One line without `model=` releases both:", "", "```",
                f"/factory override ai-review {head} owner-decision: ", "```", ""]
    return out


# ---------------------------------------------------------------- what the review did (#191)

MAX_STREAM = 64 * 1024 * 1024  # bytes of the review's stream; a longer one is not read at all
MAX_PATCH = 16 * 1024 * 1024   # bytes of diff.patch, read from its start (lines are counted)
MAX_SMALL = 256 * 1024         # bytes of inputs.txt, rules.md, ledger.md, one usage record
NOT_CHECKED = "what the lenses read could not be checked"


class Did:
    """What the review job recorded about its own run, read from its artifact (never from the
    model's words, except where a field says "per the review"). Every field may be None: then
    it was not recorded or could not be read, and the comment says so."""

    def __init__(self):
        self.lenses = None       # [(first, last or None)] per lens session, from the stream
        self.files = None        # [(first line, last line)] of each changed file in diff.patch
        self.given = None        # lens names prepare.py gave the review (inputs.txt)
        self.passes = 1          # #721: how many times each lens runs (inputs.txt `passes:`)
        self.closes = None       # issue numbers the merge request closes (inputs.txt)
        self.rules = None        # [(id, advisory)] of the rules given (rules.md)
        self.passed = None       # (short sha of the earlier passed head, files changed since)
        self.blocked = None      # earlier heads a review blocked (inputs.txt), None: not counted
        self.unread = []         # (files, globs, check) left out of diff.patch (#603, inputs.txt)
        self.pictures = None     # (read, attached, why) of the attached pictures (#656, inputs.txt)
        self.cost = None         # (wall ms, credits or None when not metered)
        self.since = None        # #613: the earlier head a later round's delta.patch starts from


def _whole(root: str, path: str, limit: int) -> str | None:
    """A whole plain file inside `root` from its start, never a link out of it; None when it is
    not there or longer than `limit` (a part of it would count wrong)."""
    if os.path.islink(path) or not os.path.isfile(path) or \
            not os.path.realpath(path).startswith(os.path.realpath(root) + os.sep) or \
            os.path.getsize(path) > limit:
        return None
    with open(path, "rb") as fh:
        return fh.read(limit).decode("utf-8", "replace")


def patch_files(patch: str) -> list[tuple[int, int]]:
    """The lines (first, last, counted from 1) of each file's part of a `git diff`."""
    lines = patch.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    starts = [i + 1 for i, ln in enumerate(lines) if ln.startswith("diff --git ")]
    return [(s, (starts[k + 1] - 1) if k + 1 < len(starts) else len(lines)) for k, s in enumerate(starts)]


def files_read(parts: list, files: list[tuple[int, int]]) -> int:
    """How many changed files a lens read whole: every line of the file's part of diff.patch is
    inside one of its reads (a read with no last line runs to the end)."""
    end = files[-1][1] if files else 0
    spans = sorted((a, end if b is None else b) for a, b in parts)
    covered: list[list[int]] = []
    for a, b in spans:
        if covered and a <= covered[-1][1] + 1:
            covered[-1][1] = max(covered[-1][1], b)
        else:
            covered.append([a, b])
    return sum(1 for f, l in files if any(a <= f and l <= b for a, b in covered))


def read_did(root: str, slug: str) -> Did:
    """The Did of the review in `root`/.review/`slug` (what the review job left in its artifact)."""
    did = Did()
    base = os.path.join(root, ".review", slug)
    inputs = _whole(root, os.path.join(base, "inputs.txt"), MAX_SMALL) or ""
    # #613: a later round's lenses walk delta.patch; what they read is counted on that one.
    delta = _whole(root, os.path.join(base, "delta.patch"), MAX_PATCH)
    since = re.search(r"(?m)^delta: since ([0-9a-f]{40}),", inputs)
    if delta is not None and since:
        did.since = since.group(1)
    stream = _whole(root, os.path.join(base, "raw.md.stream.jsonl"), MAX_STREAM)
    if stream is not None:
        did.lenses = lens_reads.diff_reads(stream.split("\n"), did.since is not None)
    patch = delta if did.since else _whole(root, os.path.join(base, "diff.patch"), MAX_PATCH)
    if patch is not None:
        did.files = patch_files(patch)
    for ln in inputs.split("\n"):
        if ln.startswith("lenses: ") and not ln.startswith("lenses: the "):
            did.given = [x.strip() for x in ln[len("lenses: "):].split(",") if x.strip()]
        elif ln.startswith("closed issues: ") and "NOT read" not in ln:
            did.closes = [int(n) for n in re.findall(r"#(\d{1,9})\b", ln)]
        elif m := re.match(r"passes: ([1-9]\d{0,1})$", ln):
            did.passes = int(m.group(1))   # #721
        elif m := re.match(r"push budget: (\d{1,6}) earlier blocked head", ln):
            did.blocked = int(m.group(1))
        elif m := re.match(r"not read: (\d{1,9}) files under (.{1,400}), verified by ([\w.-]{1,100})$", ln):
            did.unread.append((int(m.group(1)), m.group(2), m.group(3)))
        elif m := re.match(r"pictures: read (\d{1,9}) of (\d{1,9})(?: \((.{1,200})\))?$", ln):
            did.pictures = (int(m.group(1)), int(m.group(2)), m.group(3) or "")
    rules = _whole(root, os.path.join(base, "rules.md"), MAX_SMALL)
    if rules is not None:
        adv = read_advisory(root, slug)
        did.rules = [(r, r in adv) for r in re.findall(r"(?m)^- `([^`\n]{1,100})` \(", rules)]
    ledger = _whole(root, os.path.join(base, "ledger.md"), MAX_SMALL) or ""
    m = re.search(r"(?m)^@ passed: a review job of this merge request passed head ([0-9a-f]{40})\b", ledger)
    if m:
        rest = ledger[m.end():].split("\n@ ", 1)[0]
        more = re.search(r"\(and (\d{1,9}) more files\)", rest)
        n = 0 if re.search(r"(?m)^files changed since: none$", rest) else \
            len(re.findall(r"(?m)^- ", rest)) + (int(more.group(1)) if more else 0)
        did.passed = (m.group(1)[:12], n)
    return did


def read_cost(root: str, did: Did, model: str, head: str) -> None:
    """The wall time and credits of this review job, from kiro-run.sh's usage record of it."""
    folder = os.path.join(root, "kiro-usage")
    if os.path.islink(folder) or not os.path.isdir(folder):
        return
    best = None
    for name in sorted(os.listdir(folder))[:200]:
        if not name.endswith("-review.json"):
            continue
        try:
            rec = json.loads(_whole(root, os.path.join(folder, name), MAX_SMALL) or "")
        except (ValueError, RecursionError):
            continue
        # Not by job name: GitHub records the workflow's job id (GITHUB_JOB), not the
        # model's job name. The commit, the model and the step name this review's record.
        if not isinstance(rec, dict) or rec.get("commit") != head or rec.get("model") != model \
                or rec.get("step") != "review":
            continue
        wall, credits, at = rec.get("wall_ms"), rec.get("credits"), rec.get("finished_at_ms")
        if not isinstance(wall, int) or isinstance(wall, bool) or wall < 0:
            continue
        ok = isinstance(credits, (int, float)) and not isinstance(credits, bool) and rec.get("metered") is True
        at = at if isinstance(at, int) and not isinstance(at, bool) else 0
        if best is None or at > best[0]:
            best = (at, wall, float(credits) if ok else None)
    if best:
        did.cost = best[1:]


def missing(did: Did) -> int:
    """How many of the lens runs the job gave never went for the inputs in the stream: each lens
    given runs `passes` times (#721), so a first round of 5 lenses and 3 passes expects 15."""
    return max(0, len(did.given or []) * max(1, did.passes) - len(did.lenses or []))


def not_read(did: Did | None) -> int | None:
    """How many lenses did not read the whole diff, from the stream alone: those whose reads did
    not cover it, and the given lenses the stream never shows going for the inputs. None when
    that cannot be checked (no stream, no lens in it, no diff.patch, no record of the lenses
    given)."""
    if did is None or not did.lenses or not did.files or not did.given:
        return None
    return missing(did) + sum(1 for _, parts in did.lenses if files_read(parts, did.files) < len(did.files))


def first_line(v: str, did: Did | None) -> str:
    """The comment's first sentence. A PASS says what the stream shows the lenses did not read."""
    if v != PASS or did is None:
        return SAYS[v]
    n = not_read(did)
    if n is None:
        return f"PASS, but {NOT_CHECKED}."
    if n:
        what = "the changes since the earlier round" if did.since else "the whole diff"
        return f"PASS, but {n} lens{'es' if n > 1 else ''} did not read {what}."
    return SAYS[v]


def candidates(data: dict | None):
    """(candidates, dropped) the review reports (#191), or None when it reports none or numbers
    that cannot be: fewer candidates than its findings and its dropped ones together."""
    if data is None:
        return None
    c, dropped, rows = data.get("candidates"), data.get("dropped"), data.get("findings")
    rows = [f for f in rows if isinstance(f, dict)] if isinstance(rows, list) else []
    if not isinstance(c, int) or isinstance(c, bool) or c < 0 or not isinstance(dropped, list) \
            or not all(isinstance(d, dict) for d in dropped) or c < len(rows) + len(dropped):
        return None
    return c, dropped


def did_block(did: Did, data: dict | None) -> list[str]:
    """The "What the review did" block (#191). A count stated as a fact is the job's record; what
    only the model can say is marked "per the review"."""
    out = ["**What the review did**", ""]
    change = data.get("change") if data else None
    line = f"- Change (per the review): {inline(change)}." if isinstance(change, str) and change.strip() \
        else "- Change: the review did not say."
    if did.closes:
        line += " It closes " + ", ".join(f"#{n}" for n in did.closes[:MAX_LISTED]) + "."
    out.append(line)
    given = f"{len(did.given)} given (" + ", ".join(inline(g, 40) for g in did.given[:MAX_LISTED]) + ")" \
        if did.given else "which were given is not recorded"
    if did.lenses is None:
        out.append(f"- Lenses: {given}. **The review's stream could not be read: {NOT_CHECKED}.**")
    elif not did.lenses:
        out.append(f"- Lenses: {given}. **No lens went for the inputs in the stream: {NOT_CHECKED}.**")
    elif not did.files:
        out.append(f"- Lenses: {given}; {len(did.lenses)} went for the inputs. "
                   f"**diff.patch is not in the artifact: {NOT_CHECKED}.**")
    else:
        m = len(did.files)
        of = (f"the changes since {inline(did.since[:12], 12)} (delta.patch, a later round)" if did.since
              else "the diff")
        out.append(f"- Lenses: {given}; {len(did.lenses)} went for the inputs. What each read of {of}, "
                   "from the stream:")
        for i, (_, parts) in enumerate(did.lenses[:MAX_LISTED], 1):
            n = files_read(parts, did.files)
            if n == m:
                out.append(f"  - lens {i}: the whole diff ({m} of {m} changed files)")
            elif not parts:
                out.append(f"  - **lens {i}: did not read the diff (0 of {m} changed files)**")
            else:
                out.append(f"  - **lens {i}: read {n} of {m} changed files whole**")
        if len(did.lenses) > MAX_LISTED:
            out.append(f"  - and {len(did.lenses) - MAX_LISTED} more")
        if did.given and missing(did):
            k = missing(did)
            if did.passes > 1:   # #721: each lens given runs `passes` times
                out.append(f"  - **{k} of the {len(did.given) * did.passes} lens runs ({len(did.given)} lenses, "
                           f"{did.passes} passes) never went for the inputs**")
            else:
                out.append(f"  - **{k} of the {len(did.given)} given lens{'es' if len(did.given) > 1 else ''} "
                           "never went for the inputs**")
    if not did.given and did.lenses is not None:
        out.append(f"- **The lenses given are not recorded (inputs.txt): {NOT_CHECKED}.**")
    for n, globs, check in did.unread[:MAX_LISTED]:
        out.append(f"- Not read: {n} files under {inline(globs, 200)}, verified by {inline(check, 60)}.")
    # #656: when fewer pictures were read than attached, say so, and that no evidence finding
    # rests on a picture the review did not read. No line when every attached picture was read.
    if did.pictures and did.pictures[0] != did.pictures[1]:
        read, attached, why = did.pictures
        out.append(f"- Pictures: read {read} of {attached}" + (f" ({inline(why, 120)})" if why else "")
                   + "; no evidence finding rests on a picture that was not read.")
    errors = data.get("lens_errors") if data else None
    if isinstance(errors, list) and errors:
        out.append("- **Lens errors (per the review): " + ", ".join(inline(e, 60) for e in errors[:MAX_LISTED]) + "**")
    # #599: a lens whose first call failed runs once more, alone; the comment names it.
    again = data.get("lens_reruns") if data else None
    if isinstance(again, list) and again:
        out.append("- Run twice (per the review): " + ", ".join(inline(e, 60) for e in again[:MAX_LISTED])
                   + " (the first call failed)")
    got = candidates(data)
    if got is None:
        out.append("- Candidates: not reported.")
    else:
        c, dropped = got
        out.append(f"- Candidates (per the review): {c} raised by the lenses, {len(dropped)} dropped "
                   "by the review" + (":" if dropped else "."))
        for d in dropped[:MAX_LISTED]:
            out.append(f"  - {inline(d.get('what') or '')}: {inline(d.get('why') or '')}")
        if len(dropped) > MAX_LISTED:
            out.append(f"  - and {len(dropped) - MAX_LISTED} more, in the full review")
    if did.rules is None:
        out.append("- Rules: not recorded.")
    else:
        out.append("- Rules: " + (", ".join(inline(r, 60) + (" (advisory)" if a else "")
                                            for r, a in did.rules[:MAX_LISTED]) or "none given") + ".")
    if did.blocked is None:
        rnd = "- Round: the earlier heads of this merge request could not be counted."
    elif did.blocked == 0 and did.passed is None:
        rnd = ("- Round: no earlier head of this merge request was blocked, and none it builds on "
               "passed; it judged the whole diff.")
    else:
        rnd = f"- Round: a later one, after {did.blocked} blocked head{'' if did.blocked == 1 else 's'}."
    if did.passed is not None:
        sha, n = did.passed
        rnd += (f" Head {inline(sha, 12)} passed a review; {n} file{'' if n == 1 else 's'} changed since, "
                "and on the rest only the five severe anchors block.")
    elif did.blocked and not did.since:
        rnd += " No earlier head passed: it judged the whole diff."
    if did.since:
        rnd += (f" A review of {inline(did.since[:12], 12)} finished (it passed or blocked, by either model, #721): "
                "the lenses walked the changes since then and checked that round's findings.")
    out.append(rnd)
    if did.cost is None:
        out.append("- Cost: not recorded.")
    else:
        wall, credits = did.cost
        out.append(f"- Cost: {wall / 60000:.1f} minutes, "
                   + (f"{credits:.2f} credits." if credits is not None else "credits not metered."))
    return out + [""]


def comment_body(model: str, head: str, code: int, text: str, full: str, job_ok: bool = True,
                 both: bool = False, advisory: set[str] | frozenset = frozenset(),
                 did: Did | None = None, round_no: int = 1) -> str:
    """The whole comment. `full` says where the complete review is; it is this job's own text.
    `both`: the other review blocks this head too (its comment says so). `advisory`: the ids of
    the advisory review rules the review was given (#156). `did`: what the review job recorded
    (#191); a PASS or a BLOCK then carries the "What the review did" block."""
    job = review_job(model)
    v = verdict(code, text, job_ok)
    out = [mark(job), heading(model, v, head, round_no), ""]
    found = findings(text, advisory)
    late = [f for f in (found[1] if found else []) if held_of(f)]
    if v == PASS and first_line(v, did) != SAYS[v]:
        out += [first_line(v, did), ""]
    elif v != PASS:
        out += [SAYS[v], ""]
    if late:
        # #626: the first line counts what the convergence rule held back apart from advice.
        rest = len(found[1]) - len(late)
        out += [f"{len(late)} found late, not blocking; {rest} advisory.", ""]
    data = last_json(text)
    out += [f"**What it changes:** {what_it_changes(data)}", ""]
    kept = None
    if found is None:
        out += ["The review's list of findings could not be read.", ""]
    else:
        blocking, advisory = found
        if blocking:
            out += _section("Blocking", blocking)
        late = [f for f in advisory if held_of(f)]
        advisory = [f for f in advisory if not held_of(f)]
        if late:
            shas = ", ".join(inline(s[:12], 12) for s in dict.fromkeys(held_of(f) for f in late))
            # True for a `passed`, `fixed`, `rebutted` or `@ review` record alike (owner on !648, #721):
            # an earlier round read these lines; it did not settle what it never raised.
            heads = "head" if len(dict.fromkeys(held_of(f) for f in late)) == 1 else "heads"
            out += _section("Found late, not blocking", late,
                            f"The review would block on these, but an earlier round, at {heads} {shas}, already "
                            "read these lines and they have not changed since, so the convergence rule holds "
                            "them back as advice.")
        if advisory:
            out += _section("Advisory", advisory)
        if not blocking and not advisory and not late:
            got = candidates(data) if did is not None else (0, [])
            kept = ("No findings." if got is not None and got[0] == 0 else
                    "No finding was kept; the review did not report its candidates." if got is None else
                    "No finding was kept.")
    out += checked(did, data)
    ran = [f"Commit {inline(head, 40)}. The check {inline(job, 120)} is what the merger reads; this "
           "comment reports it.", ""] + ([kept, ""] if kept else [])
    if did is not None and v in (PASS, BLOCK):
        ran += did_block(did, data)
    out += details("How the review ran", ran + [full])
    if v != PASS:
        out += details("Release this block" if v == BLOCK else "Release it, if a person decides to",
                       ready_lines(model, head, both and v == BLOCK))
    return "\n".join(out).rstrip("\n") + "\n"


def read_reused(root: str, slug: str) -> str | None:
    """The earlier head whose PASS the review job reused (#613, review.sh's `reused`), or None."""
    s = (_read(root, os.path.join(root, ".review", slug, "reused")) or "").strip()
    return s if SHA.match(s) else None


def reused_body(model: str, head: str, earlier: str, full: str, round_no: int = 1) -> str:
    """The comment of a reused PASS (#613): no model ran, so there is no review text to show."""
    job = review_job(model)
    out = [mark(job), heading(model, PASS, head, round_no), "",
           f"Same patch as {inline(earlier, 40)}, which this model passed under the same prompt: the "
           "verdict is reused and no model ran.", ""]
    out += details("How the review ran", [
        f"Commit {inline(head, 40)}. The check {inline(job, 120)} is what the merger reads; this "
        "comment reports it.", "",
        f"The merge request's own diff is the text of {inline(earlier, 40)}'s, whitespace included, and the "
        "run that passed it read the same prompt folder (its `[FACTORY-PROMPT]` line). No person's "
        "override stands at this head. The review job recorded 0 credits.", "", full])
    return "\n".join(out).rstrip("\n") + "\n"


def read_capped(root: str, slug: str) -> tuple[int, str] | None:
    """(rounds, last blocked head) of a review job that reached the round cap (#614, review.sh's
    `capped`), or None."""
    m = re.fullmatch(r"(\d{1,4}) ([0-9a-f]{40})", (_read(root, os.path.join(root, ".review", slug, "capped")) or "").strip())
    return (int(m.group(1)), m.group(2)) if m else None


def capped_body(model: str, head: str, rounds: int, last: str, full: str, round_no: int = 1) -> str:
    """The comment of a review job at the round cap (#614): no model ran; a person decides."""
    job = review_job(model)
    out = [mark(job), heading(model, FAILED, head, round_no), "",
           f"Round cap reached: {rounds} blocked review rounds on this merge request "
           "(`review.max_blocked_rounds`), so no model ran on this head and nothing merges. "
           f"The open findings are those of the last round, at {inline(last, 40)}.", "",
           "A person in `humans` arms one more round with a comment that says `/factory review`, "
           "or rules on the findings with a `/factory override ai-review` line.", ""]
    out += details("How the review ran", [
        f"Commit {inline(head, 40)}. The check {inline(job, 120)} is what the merger reads; this "
        "comment reports it.", "", "The review job recorded 0 credits.", "", full])
    return "\n".join(out).rstrip("\n") + "\n"


def heading(model: str, v: str, head: str, round_no: int = 1) -> str:
    """The comment's heading (#505): the model, the verdict, the short commit, the round."""
    return f"### {inline(model, 100)} · {v} · {inline(head[:8], 8)} · round {max(1, int(round_no))}"


def what_it_changes(data: dict | None) -> str:
    """The change as the model understood it (#505): `summary` in plain words; an older result
    has only the one-line `change`."""
    s = data.get("summary") if data else None
    if isinstance(s, str) and s.strip():
        return plain(s)
    c = data.get("change") if data else None
    return inline(c) if isinstance(c, str) and c.strip() else "The review did not say."


def checked(did: Did | None, data: dict | None) -> list[str]:
    """One line on the run (#505); only an exception gets a line of its own under it."""
    parts = []
    n = len(did.given) if did is not None and did.given else None
    unread = not_read(did) if did is not None else None
    if n is None:
        parts.append("Checked: lenses not recorded.")
    elif unread == 0:
        parts.append(f"Checked: {n} lens{'es' if n != 1 else ''}, the whole diff.")
    else:
        parts.append(f"Checked: {n} lens{'es' if n != 1 else ''}.")
    got = candidates(data)
    if got is None:
        parts.append("Candidates not reported.")
    else:
        parts.append(f"{got[0]} candidate{'' if got[0] == 1 else 's'}, {len(got[1])} dropped.")
    out = [" ".join(parts)]
    if did is not None:
        if did.lenses is None and did.given:
            out.append(f"**The review's stream could not be read: {NOT_CHECKED}.**")
        elif unread is None and did.given:
            # No lens in the stream, or no diff.patch: said here, not only in the folded block.
            out.append(f"**{NOT_CHECKED[0].upper() + NOT_CHECKED[1:]}.**")
        elif unread:
            out.append(f"**{unread} lens{'es' if unread > 1 else ''} did not read the whole diff.**")
    errors = data.get("lens_errors") if data else None
    if isinstance(errors, list) and errors:
        out.append("**Lens errors (per the review): " + ", ".join(inline(e, 60) for e in errors[:MAX_LISTED]) + "**")
    return out + [""]


def details(title: str, lines: list[str]) -> list[str]:
    """A folded block: GitLab and GitHub show the title, and the lines when opened."""
    body = list(lines)
    while body and body[-1] == "":
        body.pop()
    return [f"<details><summary>{title}</summary>", ""] + body + ["", "</details>", ""]


def summary(model: str, head: str, code: int, text: str, job_ok: bool = True) -> str:
    """The whole review for the job summary, inside a code fence its text cannot close."""
    text = text.replace("\x00", "")
    data = text.encode("utf-8")
    if len(data) > MAX_SUMMARY:
        text = data[:MAX_SUMMARY].decode("utf-8", "ignore") + "\n[cut here: the rest is in the job's artifact]"
    fence = "`" * (max([len(m) for m in re.findall(r"`+", text)] + [2]) + 1)
    return (f"## AI review, {inline(model, 100)}: {verdict(code, text, job_ok)}\n\n"
            f"Commit {inline(head, 40)}.\n\n{fence}text\n{text}\n{fence}\n")


# ---------------------------------------------------------------- the forge


class Target:
    """Where the comment goes on one forge, and what the forge itself says about this run."""

    def __init__(self, http, listing, one, edit, ours, head, full):
        self.http, self.listing, self.one, self.edit, self.ours = http, listing, one, edit, ours
        self.head, self.full = head, full
        self.mr_head = ""        # the merge request's head now, as the forge has it
        self.job_ok = False      # the forge reports the review job as succeeded


def target(env, job: str, transport=None):
    """The Target, or a string saying why there is nothing to do."""
    if env.get("GITLAB_CI") or env.get("CI_API_V4_URL"):
        token = env.get("FACTORY_COMMENT_TOKEN")
        if not token:
            return "FACTORY_COMMENT_TOKEN is not set in this job: no comment (go-live.md says how to set it)"
        forge = GitLab(env["CI_API_V4_URL"], env["CI_PROJECT_ID"], token, transport)
        mr = f"{forge.p}/merge_requests/{int(env['CI_MERGE_REQUEST_IID'])}"
        me = (forge.http.call("GET", "/user") or {}).get("id")

        def ours(c):
            return not c.get("system") and me is not None and (c.get("author") or {}).get("id") == me

        full = "Full review: the artifact `.review/` of the review job"
        if env.get("CI_PIPELINE_URL"):
            full += f", in [this pipeline]({env['CI_PIPELINE_URL']})"
        t = Target(forge.http, f"{mr}/notes", f"{mr}/notes", "PUT", ours, env.get("CI_COMMIT_SHA", ""), full + ".")
        t.mr_head = (forge.http.call("GET", mr) or {}).get("sha") or ""
        jobs = [j for j in forge.http.pages(f"{forge.p}/pipelines/{int(env['CI_PIPELINE_ID'])}/jobs")
                if j.get("name") == job]
        t.job_ok = bool(jobs) and max(jobs, key=lambda j: j.get("id") or 0).get("status") == "success"
        return t
    if env.get("GITHUB_ACTIONS") or env.get("GITHUB_REPOSITORY"):
        forge = GitHub(env.get("GITHUB_API_URL") or "https://api.github.com", env["GITHUB_REPOSITORY"],
                       env["GITHUB_TOKEN"], transport)
        number = int(env["FACTORY_PR_NUMBER"])

        def ours(c):
            return (c.get("user") or {}).get("login") == GITHUB_BOT

        full = "Full review: the summary of the job that posted this comment"
        if env.get("GITHUB_SERVER_URL") and env.get("GITHUB_RUN_ID"):
            full += (f", in [this run]({env['GITHUB_SERVER_URL']}/{env['GITHUB_REPOSITORY']}"
                     f"/actions/runs/{env['GITHUB_RUN_ID']})")
        t = Target(forge.http, f"{forge.r}/issues/{number}/comments", f"{forge.r}/issues/comments", "PATCH",
                   ours, env.get("FACTORY_HEAD_SHA", ""), full + ".")
        t.mr_head = (((forge.http.call("GET", f"{forge.r}/pulls/{number}") or {}).get("head")) or {}).get("sha") or ""
        t.job_ok = env.get("FACTORY_REVIEW_RESULT") == "success"   # `needs.<review job>.result`
        return t
    raise SystemExit("publish.py: not in GitLab CI or GitHub Actions (no CI_API_V4_URL / GITHUB_REPOSITORY)")


# #520: the title says what the block holds and that a newer round exists, in fixed words. No
# round number: it would be counted from the comments that exist, and a deleted one shifts it.
FOLD = "<details><summary>Found in an earlier round — not the latest</summary>"
# The title #505 folded under: a comment folded with it is folded already and keeps it.
FOLDED_BEFORE = ("<details><summary>Earlier round</summary>",)


def says(body: str, head: str) -> str | None:
    """The verdict a review comment gives for `head`, None when it is about another commit or is
    not in either form: the heading of #505 (`### <model> · <VERDICT> · ...`) or the older one."""
    if f"`{head}`" not in body:
        return None
    lines = body.split("\n")
    second = lines[1].strip() if len(lines) > 1 else ""
    m = re.match(r"### `[^`\n]*` · (PASS|BLOCK|INFRA FAILURE|FAILED) · ", second)
    if m:
        return m.group(1)
    m = re.match(r"### AI review, `[^`\n]*`: (PASS|BLOCK|INFRA FAILURE|FAILED)\Z", second)
    return m.group(1) if m else None


def ours_of(t: Target, job: str, comments: list) -> list:
    """This job's comments by this job's account, oldest first. Ours by its author AND its first
    line: anyone can write the marker into a comment."""
    first = mark(job)
    rows = [c for c in comments if t.ours(c) and (c.get("body") or "").split("\n", 1)[0].strip() == first]
    return sorted(rows, key=lambda c: (c.get("created_at") or "", int(c.get("id") or 0)))


def other_blocks(t: Target, model: str, comments: list | None = None) -> bool:
    """Whether the NEWEST comment of the OTHER review model, posted by this job's account, says
    BLOCK for this head (#86: then this comment also gives one line that releases both)."""
    try:
        comments = t.http.pages(t.listing) if comments is None else comments
        jobs = {(c.get("body") or "").split("\n", 1)[0].strip() for c in comments}
        for first in jobs:
            if not first.startswith("<!-- factory-review ai-review-") or first == mark(review_job(model)):
                continue
            rows = ours_of(t, first[len("<!-- factory-review "):-len(" -->")], comments)
            if rows and says(rows[-1].get("body") or "", t.head) == BLOCK:
                return True
    except ForgeError:
        return False
    return False


def fold(body: str) -> str | None:
    """An earlier round's comment folded (#505): its marker and heading stay, the rest goes
    under one <details>. None when it is folded already. No word of it changes."""
    lines = body.rstrip("\n").split("\n")
    if FOLD in lines or any(t in lines for t in FOLDED_BEFORE) or len(lines) <= 2:
        return None
    return "\n".join(lines[:2] + ["", FOLD, ""] + lines[2:] + ["", "</details>"]) + "\n"


def publish(t: Target, job: str, body: str, head: str = "", v: str = "", comments: list | None = None) -> str:
    """Posts this round's comment and folds this job's earlier ones (#505). Posts nothing when
    this job's newest comment already says the same verdict for this head (a retried job, a
    re-run pipeline). Returns what it did."""
    comments = t.http.pages(t.listing) if comments is None else comments
    mine = ours_of(t, job, comments)
    kept = bool(mine and head and v and says(mine[-1].get("body") or "", head) == v)
    if not kept:
        t.http.call("POST", t.listing, {"body": body})
    # Kept: the newest stays open; an earlier one a cut-off run left open is folded now.
    for c in (mine[:-1] if kept else mine):
        folded = fold(c.get("body") or "")
        if folded is not None:
            t.http.call(t.edit, f"{t.one}/{int(c['id'])}", {"body": folded})
    return "kept" if kept else "posted"


def main(argv, env=os.environ, transport=None, out=sys.stdout) -> int:
    ap = argparse.ArgumentParser(prog="publish.py")
    ap.add_argument("--model", required=True)
    ap.add_argument("--dir", required=True)
    ap.add_argument("--summary")
    a = ap.parse_args(argv[1:])
    if not MODEL.match(a.model):
        print("publish.py: --model is not a model name", file=sys.stderr)
        return 2
    job = review_job(a.model)
    try:
        t = target(env, job, transport)
    except ForgeError as e:
        print(f"publish.py: the forge refused this job's token (HTTP {e.status})", file=out)
        return 1
    except (KeyError, ValueError) as e:
        print(f"publish.py: this job's environment lacks {e}", file=sys.stderr)
        return 2
    if isinstance(t, str):
        print(f"publish.py: {t}", file=out)
        return 0
    if not SHA.match(t.head):
        print("publish.py: the head commit of this run is not known", file=sys.stderr)
        return 2
    got = read_result(a.dir, job[len("ai-review-"):], t.head)
    if got is None:
        print(f"publish.py: no result of {job} for {t.head}: nothing to post", file=out)
        return 0
    if t.mr_head != t.head:
        print(f"publish.py: {t.head} is not the merge request's head: nothing to post", file=out)
        return 0
    code, text = got
    try:
        slug = job[len("ai-review-"):]
        try:
            did = read_did(a.dir, slug)
            read_cost(a.dir, did, a.model, t.head)
        except OSError:
            did = Did()   # nothing of it read: the comment says what could not be checked
        comments = t.http.pages(t.listing)
        v = verdict(code, text, t.job_ok)
        earlier = read_reused(a.dir, slug) if code == 0 and t.job_ok else None
        capped = read_capped(a.dir, slug) if code == 1 and not t.job_ok else None
        if capped:
            body = capped_body(a.model, t.head, capped[0], capped[1], t.full, len(ours_of(t, job, comments)) + 1)
        elif earlier:
            body = reused_body(a.model, t.head, earlier, t.full, len(ours_of(t, job, comments)) + 1)
        else:
            body = comment_body(a.model, t.head, code, text, t.full, t.job_ok, other_blocks(t, a.model, comments),
                                read_advisory(a.dir, slug), did, len(ours_of(t, job, comments)) + 1)
        if a.summary:
            with open(a.summary, "a", encoding="utf-8") as fh:
                fh.write(summary(a.model, t.head, code, text, t.job_ok))
        did = publish(t, job, body, t.head, v, comments)
        if did == "kept":
            print(f"publish.py: the comment of {job} for {t.head} already says {v}: nothing to post", file=out)
            return 0
    except ForgeError as e:
        if e.status in (401, 403):
            # A pull request from a fork runs with a read-only token: no comment, not a failure.
            print(f"publish.py: this job's token may not comment here (HTTP {e.status}): no comment", file=out)
            if env.get("GITHUB_ACTIONS"):
                print("::warning::factory: the review's comment was not posted: the token cannot write "
                      "to this pull request (a fork?)", file=out)
            return 0
        print(f"publish.py: the forge answered HTTP {e.status}", file=out)
        return 1
    print(f"publish.py: {did} the comment of {job}: {verdict(code, text, t.job_ok)}", file=out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
