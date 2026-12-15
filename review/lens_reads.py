"""Which subagents of a review answered without having read the diff (#22).

A lens that cannot read its inputs does not fail: it answers "no candidates", so it never lands
in `lens_errors` and the review looks clean. The model's word cannot settle that, so this reads
the review's raw stream (kiro-run.sh keeps it as <text-out>.stream.jsonl) and names every child
session that

- went for the review's inputs (the inputs folder `factory-review-*`, or a file of it such as
  `diff.patch`, `intent.txt`, `inputs.txt`): that is what a lens is given,
- had at least one read or search fail there or elsewhere (`Permission denied`),
- never completed a read of `diff.patch` (a search or a folder listing does not count: either
  can see nothing of the diff), unless a person's override ruled on findings at this head
  (`ruled.txt`, #60) and it completed reads of `ledger.md` and of EVERY ruled file: the rerun
  checks the ruling against those files, as #60 decided, and
- still delivered its answer to the main agent (its `Summarizing` call completed).

That is a lens that did not read the diff and reported. A subagent that never went for the inputs
(the adjudicator gets its items in its prompt and reads source files) is not named, whatever
read of its failed.

diff_reads() reads the same stream for the review's comment (publish.py, #191): which parts of
diff.patch each lens read, from the read titles alone. A child session started by a subagent call
whose stages are all `blind_read` or `adjudicator` (the names the prompt fixes, #617) is no lens:
the blind read of the pictures opens only `inputs/shots/` and is not given the diff on purpose.
blind_sessions() does not read the calls.

Usage: python3 -I lens_reads.py <stream.jsonl> [ruled.txt]   prints one session id per line; exit 0.
A stream that cannot be read prints `unreadable` (the caller fails closed).
"""

from __future__ import annotations

import json
import os
import re
import sys

DIFF = re.compile(r"(?<![\w.-])diff\.patch(?![\w.-])")
# #613: a later round gives the lenses delta.patch to walk; a completed read of it is a read of
# the diff then (blind_sessions(delta=True)).
DELTA = re.compile(r"(?<![\w.-])delta\.patch(?![\w.-])")
LEDGER = re.compile(r"(?<![\w.-])ledger\.md(?![\w.-])")
# The inputs folder and the files review.sh puts in it (prepare.py writes them).
INPUTS = re.compile(r"factory-review-|(?<![\w.-])(?:diff\.patch|delta\.patch|intent\.txt|inputs\.txt|design\.md|issues\.md"
                    r"|calibration\.md|rules\.md|advisory-rules\.txt|repo-context\.md|ledger\.md|prompt\.md"
                    r"|lock-state\.json)(?![\w.-])")


def _names(path: str):
    """A pattern for one ruled path, as a read's title names it."""
    return re.compile(r"(?<![\w.-])" + re.escape(path) + r"(?![\w.-])")


def blind_sessions(lines, ruled: list[str] | None = None, delta: bool = False) -> list[str]:
    """The child sessions of the stream that answered without reading the diff (or a ruled file).
    `delta`: the review gave delta.patch (#613), and a completed read of it counts as one."""
    ruled_re = [_names(p) for p in (ruled or []) if p]
    seen: dict[str, set[int]] = {}  # session -> indexes of ruled files it read
    read_ledger: set[str] = set()
    parent = ""
    titles: dict[str, str] = {}  # toolCallId -> title, from the tool_call that opened it
    failed: set[str] = set()
    inputs: set[str] = set()
    read_diff: set[str] = set()
    answered: list[str] = []
    for line in lines:
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        d = ev.get("data") or {}
        sid = d.get("sessionId") or parent
        parent = parent or sid
        u = d.get("update") or {}
        kind = u.get("sessionUpdate")
        if kind not in ("tool_call", "tool_call_update") or sid == parent:
            continue
        call = str(u.get("toolCallId") or "")
        title = str(u.get("title") or titles.get(call, ""))
        if kind == "tool_call":
            titles[call] = title
            if INPUTS.search(title):
                inputs.add(sid)
            continue
        status = u.get("status")
        tool = u.get("kind")
        if status == "failed" and tool in ("read", "search"):
            failed.add(sid)
        elif status == "completed" and tool == "read" and not title.startswith("Reading listing"):
            if DIFF.search(title) or (delta and DELTA.search(title)):
                read_diff.add(sid)
            if LEDGER.search(title):
                read_ledger.add(sid)
            seen.setdefault(sid, set()).update(i for i, r in enumerate(ruled_re) if r.search(title))
        elif status == "completed" and title == "Summarizing" and sid not in answered:
            answered.append(sid)
    ruled_ok = {s for s, got in seen.items()
                if ruled_re and s in read_ledger and len(got) == len(ruled_re)}
    return [s for s in answered if s in inputs and s in failed and s not in read_diff | ruled_ok]


# One read of diff.patch in a read's title: `diff.patch` alone or `diff.patch:<first>` (to its
# end), or `diff.patch:<first>-<last>`. One title can name several reads: `Reading a:1, b:3-9`.
DIFF_PART = re.compile(r"(?<![\w.-])diff\.patch(?::(\d{1,9})(?:-(\d{1,9}))?)?(?![\w.-])")
DELTA_PART = re.compile(r"(?<![\w.-])delta\.patch(?::(\d{1,9})(?:-(\d{1,9}))?)?(?![\w.-])")
# The review's inputs folder. The checkout is its sibling (`factory-review-*/repo`), which the
# adjudicator reads, so the folder's name alone does not make a session a lens.
# Anchored: an absolute path whose ONE `factory-review-*` folder is the workspace, with `inputs`
# right below it. A folder of that name nested in the checkout (`.../repo/x/factory-review-y/
# inputs/diff.patch`) has the workspace before it, so it never matches.
_WS = r"\A(?:/(?!factory-review-)[^/]+)*/factory-review-[^/]+/inputs"
INPUTS_DIR = re.compile(_WS + r"(?:/|\Z)")
INPUT_FILE = re.compile(r"(?<![\w.-])(?:diff\.patch|delta\.patch|intent\.txt|inputs\.txt|design\.md|issues\.md"
                        r"|calibration\.md|rules\.md|advisory-rules\.txt|repo-context\.md|ledger\.md|prompt\.md"
                        r"|lock-state\.json)(?![\w.-])")


THE_DIFF = re.compile(_WS + r"/diff\.patch\Z")
THE_DELTA = re.compile(_WS + r"/delta\.patch\Z")


def _paths(u: dict) -> list[str]:
    return [str(loc.get("path") or "") for loc in (u.get("locations") or []) if isinstance(loc, dict)]


def _diff_parts(title: str, paths: list[str], delta: bool = False) -> list[tuple[int, int | None]]:
    """The parts of the review's diff.patch one completed read covered. Each item of the title
    (`Reading a:1, diff.patch:5-9`) is paired with the path of the same place in the call's
    locations, and a `diff.patch` item counts only when that path is the review's input: a file
    of the checkout can have the same name. No paths, or not one per item: nothing counts."""
    if not title.startswith("Reading "):
        return []
    items = title[len("Reading "):].split(", ")
    if len(items) != len(paths):
        return []
    part, the = (DELTA_PART, THE_DELTA) if delta else (DIFF_PART, THE_DIFF)
    out = []
    for item, path in zip(items, paths):
        m = part.fullmatch(item.strip())
        if m and the.match(path):
            out.append((int(m.group(1) or 1), int(m.group(2)) if m.group(2) else None))
    return out


def _went_for_inputs(u: dict, title: str) -> bool:
    """A tool call of a lens: one that names a path inside the inputs folder, or, when it names
    no path, a title that names an input file. A call with paths is judged by its paths only: a
    file of the checkout can share an input's name (a `design.md` in the repository)."""
    paths = _paths(u)
    if paths:
        return any(INPUTS_DIR.match(p) for p in paths)
    return bool(INPUT_FILE.search(title))


#: #617: the stage names of the subagents that are not lenses (the prompt fixes them: Step 0 of
#: prepare.py, 35-adjudicate.md). A lens's stage is named by its lens id (20-fan-out.md).
NOT_LENSES = frozenset({"blind_read", "adjudicator"})
SPAWN = "Spawning agent crew"


def _stage_names(u: dict) -> set[str]:
    """The stage names of one subagent call's ``rawInput`` (``stages: [{name: ...}]``)."""
    raw = u.get("rawInput")
    stages = raw.get("stages") if isinstance(raw, dict) else None
    if not isinstance(stages, list):
        return set()
    return {str(st.get("name")) for st in stages if isinstance(st, dict) and st.get("name")}


def diff_reads(lines, delta: bool = False):
    """What each lens read of diff.patch, from the stream's read titles alone (#191): the child
    sessions that went for the review's inputs folder (never the adjudicator, which reads only
    the checkout), in the order they first did, each with the parts of the review's own
    diff.patch (by its path, `_diff_parts`) its COMPLETED reads covered, as (first line, last line or None for "to its
    end"). A listing or a search is no read. None: not one line of the stream is an event.
    `delta`: the parts of delta.patch instead (#613: a later round's lenses walk that one).

    #617: a child session belongs to the main agent's subagent calls ("Spawning agent crew") that
    are open when it first appears, and has their stage names. One whose names are all of
    NOT_LENSES (the blind read of the pictures, the adjudicator) is no lens; any other name, no
    name, or a session that appears while no call is open, is a lens, as before: an unknown
    subagent is never hidden."""
    parent = ""
    events = 0
    open_calls: dict[str, set[str]] = {}   # the main agent's subagent calls not yet ended
    stages: dict[str, set[str]] = {}       # child session -> the stage names of its calls
    met: set[str] = set()
    titles: dict[str, str] = {}
    call_paths: dict[str, list[str]] = {}
    lenses: list[str] = []
    parts: dict[str, list[tuple[int, int | None]]] = {}
    for line in lines:
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if not isinstance(ev, dict):
            continue
        events += 1
        d = ev.get("data") or {}
        if not isinstance(d, dict):
            continue
        sid = d.get("sessionId") or parent
        parent = parent or sid
        u = d.get("update") or {}
        if not isinstance(u, dict):
            continue
        if sid == parent:
            kind = u.get("sessionUpdate")
            call = str(u.get("toolCallId") or "")
            if kind == "tool_call" and str(u.get("title") or "") == SPAWN:
                open_calls[call] = _stage_names(u)
            elif kind == "tool_call_update" and call in open_calls:
                open_calls[call] |= _stage_names(u)
                if u.get("status") in ("completed", "failed"):
                    del open_calls[call]
            continue
        if sid not in met:
            met.add(sid)
            stages[sid] = set().union(*open_calls.values()) if open_calls else set()
        kind = u.get("sessionUpdate")
        call = str(u.get("toolCallId") or "")
        title = str(u.get("title") or titles.get(call, ""))
        if kind == "tool_call":
            titles[call] = title
            call_paths[call] = _paths(u)
            if sid not in parts and _went_for_inputs(u, title) and not (stages[sid] and stages[sid] <= NOT_LENSES):
                lenses.append(sid)
                parts[sid] = []
        elif (kind == "tool_call_update" and u.get("status") == "completed" and u.get("kind") == "read"
              and sid in parts and not title.startswith("Reading listing")):
            parts[sid] += _diff_parts(title, _paths(u) or call_paths.get(call, []), delta)
    if not events:
        return None
    return [(s, parts[s]) for s in lenses]


def main(argv: list[str]) -> int:
    ruled: list[str] = []
    if len(argv) > 2:
        try:
            with open(argv[2], errors="replace") as f:
                ruled = [ln.strip() for ln in f if ln.strip()]
        except OSError:
            ruled = []  # no ruled files: only diff.patch counts, as before
    # #613: prepare.py writes delta.patch next to ruled.txt for a later round.
    delta = len(argv) > 2 and os.path.isfile(os.path.join(os.path.dirname(argv[2]), "delta.patch"))
    try:
        with open(argv[1], errors="replace") as f:
            found = blind_sessions(f, ruled, delta)
    except (IndexError, OSError):
        print("unreadable")
        return 0
    for sid in found:
        print(sid)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
