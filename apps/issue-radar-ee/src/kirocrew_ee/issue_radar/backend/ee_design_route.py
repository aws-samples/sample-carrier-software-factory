"""The order of a design's parts and the route its hand-over posts (#348;
``docs/designs/workflow-routes.md``, decision D17, build step 8).

* :func:`check_after` reads each part's ``after`` in ``ee-design propose``: the
  numbers of the parts it comes after, ``[]`` when it waits for nothing. There is no
  default order (D17): a part without ``after``, a number that is not a part of this
  proposal, a part after itself, or ``after`` lists that come back to a part are each
  refused.
* :func:`route_text` builds the route comment the hand-over posts on the parent as
  the person, from the parts' issue numbers and their ``after`` lists. It is the
  route the reader (:mod:`route_reader`) accepts: the marker line, one ``mermaid``
  flowchart, a node ``#<issue> <title>`` per part, an arrow per ``after``.
* :func:`posted_route` finds a route this hand-over posted already, so a repeated
  hand-over posts it once.
* :func:`file_order` reads the order the design file itself gives (#580): in its ``## Steps``
  section, each step (a numbered item) has a line ``after: 2, 3`` or ``after: nothing``, and
  one ``mermaid`` flowchart draws it, a node ``sN`` per step and an arrow ``sA --> sB`` per
  "after". :func:`order_problem` compares it with a proposal's ``after`` lists.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from . import route_reader

PARENT_LABEL = "route: parent"
WAITING_LABEL = "route: waiting"
ROUTE_LABELS = ("route: parent", "route: waiting", "route: dropped")


class AfterError(ValueError):
    """A proposal whose order cannot be read; the message says which part and why."""


def check_after(parts: list[dict[str, Any]]) -> list[list[int]]:
    """Each part's ``after``, checked, in the order of *parts* (part ``n`` is index
    ``n - 1``); raises :class:`AfterError`."""
    total = len(parts)
    out: list[list[int]] = []
    for n, part in enumerate(parts, 1):
        after = part.get("after") if isinstance(part, dict) else None
        if not isinstance(after, list):
            raise AfterError(f"step {n} has no after: give the numbers of the steps it comes after, "
                             "or [] when it waits for nothing")
        seen: list[int] = []
        for value in after:
            if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= total:
                raise AfterError(f"step {n} comes after {value!r}, which is not a step of this proposal "
                                 f"(1 to {total})")
            if value == n:
                raise AfterError(f"step {n} comes after itself")
            if value not in seen:
                seen.append(value)
        out.append(sorted(seen))
    cycle = _cycle(out)
    if cycle:
        raise AfterError(f"the steps {' → '.join(map(str, cycle))} come after each other in a circle; "
                         "a step can only come after steps that do not wait for it")
    return out


def _cycle(after: list[list[int]]) -> list[int] | None:
    """A circle among the parts (as numbers, closed), or ``None``. Iterative."""
    state: dict[int, int] = {}  # 1 on the path, 2 done
    for root in range(1, len(after) + 1):
        if root in state:
            continue
        path = [root]
        stack = [iter(after[root - 1])]
        state[root] = 1
        while stack:
            for earlier in stack[-1]:
                if state.get(earlier) == 1:
                    return [*path[path.index(earlier):], earlier]
                if earlier not in state:
                    state[earlier] = 1
                    path.append(earlier)
                    stack.append(iter(after[earlier - 1]))
                    break
            else:
                state[path.pop()] = 2
                stack.pop()
    return None


def _label(text: str) -> str:
    """A part's title as node text: the reader takes no ``"`` inside a label."""
    return text.replace('"', "'")


def route_text(branch: str, parts: list[dict[str, Any]]) -> str:
    """The route comment for handed-over *parts*, each with ``n``, ``issue``,
    ``title`` and ``after``."""
    lines = [route_reader.FIRST_LINE,
             f"The order of the steps of the design on `{branch}`. The factory starts each step when the "
             "steps it comes after are done.",
             "", "```mermaid", "flowchart LR"]
    for part in parts:
        lines.append(f'  s{part["n"]}["#{part["issue"]} {_label(part["title"])}"]')
    for part in parts:
        for earlier in part["after"]:
            lines.append(f"  s{earlier} --> s{part['n']}")
    lines += ["```", "", f"Feature branch: `{branch}`"]
    return "\n".join(lines)


def posted_route(timeline: list[Any], login: str, branch: str) -> bool:
    """Whether the parent already carries a route by *login* for the design on
    *branch*: the marker first line and the design's ``Feature branch`` line."""
    tail = f"Feature branch: `{branch}`"
    for event in timeline:
        if not isinstance(event, dict) or event.get("kind") != "comment":
            continue
        if str(event.get("actor") or "").casefold() != login.casefold():
            continue
        body = str(event.get("body") or "").replace("\r\n", "\n")
        if body.split("\n", 1)[0] == route_reader.FIRST_LINE and body.rstrip().endswith(tail):
            return True
    return False


# ------------------------------------------------------------------ the order in the design file (#580)

_STEP = re.compile(r"^([1-9][0-9]?)\.[ \t]+\S")
# No two quantifiers that can take the same characters, so a match is linear in the line (the
# GPT review of !610): the text after the colon is taken whole and trimmed in code (`_after`).
_AFTER = re.compile(r"^[ \t]*(?:[-*][ \t]+)?(?:\*\*|_)?after(?:\*\*|_)?[ \t]*:(.*)$", re.I)
_NOTHING = ("nothing", "none", "-", "—", "")
_BOX = re.compile(r"\bs([1-9][0-9]?)\b")
#: What a flowchart line labels: a quoted text, a box's shape with its text, an arrow's |text|.
_LABEL = re.compile(r'"[^"\n]*"|\[[^\]\n]*\]|\([^)\n]*\)|\{[^}\n]*\}|\|[^|\n]*\|')
_TARGET = re.compile(r"[ \t]*(?:\|[^|\n]*\|[ \t]*)?s([1-9][0-9]?)\b")
#: An `after:` line and an arrow line are short: a longer line is neither, and is not scanned.
MAX_LINE = 500
_FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,})[ \t]*([A-Za-z0-9_-]*)")


def _heading_key(name: str) -> str:
    """A `## ` heading as the review's `design_shape._key` reads it: trailing spaces and
    `:.?!` dropped by a plain scan from the end, then folded, so a heading the review takes as
    `## Steps` is the one this reader takes too (the GPT review of !610)."""
    end = len(name)
    while end and (name[end - 1].isspace() or name[end - 1] in ":.?!"):
        end -= 1
    return name[:end].strip().casefold()


def _after(line: str) -> str | None:
    """The text after `after:` on an `after:` line (bold closing marks dropped), else None."""
    if len(line) > MAX_LINE:
        return None
    found = _AFTER.match(line)
    if not found:
        return None
    raw = found.group(1).strip()
    return raw[2:].strip() if raw.startswith("**") else raw


def _arrows(line: str) -> set[tuple[int, int]]:
    """The arrows of one flowchart line: each box sN before a `-->` to the box right after it,
    so a chain `s1 --> s2 --> s3` and a group `s1 & s2 --> s3` give every edge they draw."""
    if len(line) > MAX_LINE:
        return set()
    # #583: a box's or an arrow's label is text, not boxes: "Move uploads to s3" names no s3.
    parts = _LABEL.sub("", line).split("-->")
    out: set[tuple[int, int]] = set()
    for before, nxt in zip(parts, parts[1:]):
        target = _TARGET.match(nxt)
        if target:
            out.update((int(a), int(target.group(1))) for a in _BOX.findall(before))
    return out


@dataclass
class FileOrder:
    """What the design file says of the order: one entry per step (``None`` where a step has
    no ``after:`` line, or one that cannot be read), and the flowchart's arrows (``None``
    without a ``mermaid`` block in ``## Steps``)."""

    after: list[list[int] | None]
    arrows: set[tuple[int, int]] | None
    #: #583: each step's lines, from its numbered line to the next one, as written.
    steps: list[str] = field(default_factory=list)
    #: #583: each step's body: the lines under its numbered line while they belong to that list
    #: item (indented, or blank), without its `after:` line. Its text in the proposal is this.
    bodies: list[str] = field(default_factory=list)
    #: #583: the whole of ``## Steps`` after its heading.
    section: str = ""


def _numbers(raw: str) -> list[int] | None:
    raw = raw.strip().rstrip(".").strip("`").strip()
    if raw.casefold() in _NOTHING:
        return []
    out = []
    for piece in re.split(r"[,;]|\band\b", raw):
        piece = piece.strip().lstrip("#").strip()
        piece = re.sub(r"^steps?\b", "", piece, flags=re.I).strip()
        if not piece:  # "1, 2, and 3": the comma before "and" leaves an empty piece
            continue
        if not (piece.isascii() and piece.isdigit()):  # "²" is a digit to isdigit, not to int
            return None
        out.append(int(piece))
    return sorted(set(out))


def file_order(text: str) -> FileOrder:
    """The order the ``## Steps`` section of the design file *text* gives (see the module)."""
    lines = text.replace("\r\n", "\n").split("\n")
    in_steps, fence, info = False, "", ""
    after: list[list[int] | None] = []
    arrows: set[tuple[int, int]] | None = None
    steps: list[list[str]] = []
    bodies: list[list[str]] = []
    in_item = False
    section: list[str] = []
    for line in lines:
        if in_steps and not line.startswith("## "):
            section.append(line)
            if steps:
                steps[-1].append(line)
            # A list item holds its indented and blank lines; a line at the margin ends it.
            if in_item and line.strip() and line[0] not in " \t":
                in_item = False
            # The item's own `after:` line (the first that gives the order) is not text; any other
            # line that starts so is (the Claude review of !612). Inside a fenced block such a line
            # is code, not the order, so it stays in the body -- the order is read from outside a
            # fence only (the !612 reviews, GPT round 11). ``fence`` here is the state as of the
            # line's start; the fence delimiters themselves open/close below and belong to the body.
            said = _after(line) if (not fence and in_item and after and after[-1] is None) else None
            if in_item and (said is None or _numbers(said) is None):
                bodies[-1].append(line)
        m = _FENCE.match(line)
        if m:
            if not fence:
                fence, info = m.group(1)[0] * len(m.group(1)), m.group(2).casefold()
                if in_steps and info == "mermaid" and arrows is None:
                    arrows = set()
            elif line.strip().startswith(fence):
                fence, info = "", ""
            continue
        if fence:
            if in_steps and info == "mermaid" and arrows is not None:
                arrows.update(_arrows(line))
            continue
        if line.startswith("## "):
            if in_steps:
                break
            in_steps = _heading_key(line[3:]) == "steps"
            continue
        if not in_steps:
            continue
        if _STEP.match(line):
            after.append(None)
            steps.append([line])
            bodies.append([])
            in_item = True
            continue
        found = _after(line)
        if found is not None and after and after[-1] is None:
            after[-1] = _numbers(found)
    return FileOrder(after=after, arrows=arrows, steps=["\n".join(s) for s in steps],
                     bodies=["\n".join(b) for b in bodies], section="\n".join(section))


def order_problem(text: str, proposed: list[list[int]]) -> tuple[str, str] | None:
    """``(code, message)`` when the design file *text* does not give the order of the
    proposal's *proposed* ``after`` lists, else ``None``. A design of one step needs no order."""
    if len(proposed) < 2:
        return None
    found = file_order(text)
    if len(found.after) != len(proposed):
        return ("order_differs", f"the design file's ## Steps has {len(found.after)} steps and the proposal "
                f"{len(proposed)}; give the same steps in the same order")
    for n, (mine, theirs) in enumerate(zip(found.after, proposed), 1):
        if mine is None:
            return ("order_missing", f"step {n} of the design file has no line `after: <steps>` (or `after: "
                    "nothing`): the file gives the order, and the proposal takes it from there")
        if mine != theirs:
            return ("order_differs", f"step {n} comes after {_said(mine)} in the design file and after "
                    f"{_said(theirs)} in the proposal; give the file's order")
    if found.arrows is None:
        return ("order_missing", "the design file's ## Steps has no ```mermaid flowchart of the order: a box sN "
                "per step and an arrow sA --> sB for each `after`")
    want = {(a, n) for n, earlier in enumerate(proposed, 1) for a in earlier}
    if found.arrows != want:
        wrong = sorted({b for _a, b in found.arrows ^ want})
        return ("order_differs", f"the flowchart in ## Steps does not draw the `after` lines at step {wrong[0]}: "
                "one arrow sA --> sB for each step A that step B comes after, and no other")
    return None


def _flat(text: str) -> str:
    """*text* with every run of white space, line breaks included, as one space."""
    return " ".join(text.split())


def text_problem(text: str, texts: list[str]) -> tuple[str, str] | None:
    """#583: ``("text_differs", message)`` when a step's text of the proposal is not the body of
    that step in ``## Steps`` of the design file *text*, the same words with white space aside and
    nothing more or less (the GPT review of !612), else ``None``."""
    found = file_order(text)
    if len(found.bodies) != len(texts):
        return ("text_differs", f"## Steps of the design file numbers {len(found.bodies)} steps and the proposal "
                f"has {len(texts)}; write each step's text under its number and propose again")
    for n, (mine, body) in enumerate(zip(texts, found.bodies), 1):
        if _flat(mine) != _flat(body):
            return ("text_differs", f"the text of step {n} is not the text under step {n} in ## Steps of the "
                    "design file; write the issue's text there, the same words and nothing else, and propose again")
    return None


def _said(after: list[int]) -> str:
    return "nothing" if not after else ", ".join(map(str, after))
