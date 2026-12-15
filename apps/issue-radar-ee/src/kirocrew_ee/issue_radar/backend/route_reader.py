"""The reader of a route comment (issue #344; ``docs/designs/workflow-routes.md``,
section 2, decisions D2 and D20, build step 1).

A route is one comment whose first line is exactly ``<!-- factory-route -->`` and
which holds exactly one fenced ``mermaid`` block, a flowchart in a strict subset of
Mermaid. :func:`read_route` reads the text of such a comment and answers either

* ``{"steps": [number], "edges": [[earlier, later]], "settings": {number: {key:
  value}}, "labels": {number: text}}``, or
* a refusal ``{"line": n, "reason": text}``: the 1-based line of the comment that is
  wrong and why. A route that cannot be read is refused as a whole (D20), never read
  in part.

Accepted inside the block, and nothing more: ``flowchart`` with a direction; nodes
``id["text"]``, ``id("text")``, ``id{{"text"}}``, each optionally followed by
``:::name``; arrows ``-->``, with or without ``|text|``; ``&`` on either side of an
arrow; chains ``A --> B --> C``; ``subgraph … end`` as plain grouping; ``classDef``;
``class``; ``%%`` lines. Every node's label starts with ``#<number>``, the step's
issue. ``%% <node>: key=value, key=value`` is a setting of that step: kept, acted on
by nothing.

This module makes no forge call and imports nothing else of the app: whether a step
exists, who wrote the comment and whether it was edited is build step 2's business.
Its work is bounded: lines are scanned once by hand, the few patterns have no nested
repetition, and the sizes are capped (200 nodes, 1,000 arrows, 500 characters a line
inside the diagram).
"""

from __future__ import annotations

import re

FIRST_LINE = "<!-- factory-route -->"
MAX_NODES = 200
MAX_ARROWS = 1000
MAX_LINE = 500

_DIRECTION = re.compile(r"flowchart[ \t]+(TB|TD|BT|RL|LR)")
_STEP = re.compile(r"#([1-9][0-9]*)(?![0-9])")
_SETTING_HEAD = re.compile(r"%%[ \t]*([A-Za-z0-9_]+)[ \t]*:(.*)")
_KEY_VALUE = re.compile(r"[ \t]*([A-Za-z0-9_.-]+)=([^,=]*[^,= \t]|)[ \t]*")
_CLASS_DEF = re.compile(r"classDef[ \t]+[A-Za-z0-9_,]+[ \t]+\S.*")
_CLASS = re.compile(r"class[ \t]+[A-Za-z0-9_,]+[ \t]+[A-Za-z0-9_]+")
_SUBGRAPH = re.compile(r"subgraph[ \t]+([A-Za-z0-9_]+)(.*)")
_ID_CHARS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")
#: Opening bracket of a node's shape -> its closing bracket.
_SHAPES = (('{{"', '"}}'), ('["', '"]'), ('("', '")'))


class Refused(Exception):
    """A route that cannot be read; carries the line and the reason."""

    def __init__(self, line: int, reason: str):
        super().__init__(f"line {line}: {reason}")
        self.line = line
        self.reason = reason


def read_route(text: str) -> dict:
    """Read one comment's text as a route, or say which line is wrong and why."""
    try:
        return _read(text)
    except Refused as refused:
        return {"line": refused.line, "reason": refused.reason}


def _read(text: str) -> dict:
    lines = text.split("\n")
    if lines[0].rstrip("\r") != FIRST_LINE:
        raise Refused(1, f"the first line is not exactly {FIRST_LINE}")
    opened_at, block = _the_block(lines)
    graph = _Graph()
    for number, raw in block:
        if len(raw) > MAX_LINE:
            raise Refused(number, f"the line is longer than {MAX_LINE} characters")
        graph.line(number, raw.strip())
    return graph.result(opened_at)


def _the_block(lines: list[str]) -> tuple[int, list[tuple[int, str]]]:
    """The line of the ``mermaid`` fence and the block's lines, numbered as in the comment."""
    block: list[tuple[int, str]] | None = None
    inside: str | None = None  # "mermaid", "other" or None
    opened_at = mermaid_at = 0
    for index, raw in enumerate(lines[1:], start=2):
        stripped = raw.strip()
        if inside is None:
            if stripped.startswith("```"):
                info = stripped[3:].strip()
                if info == "mermaid":
                    if block is not None:
                        raise Refused(index, "more than one diagram")
                    block, inside, opened_at = [], "mermaid", index
                    mermaid_at = index
                else:
                    inside = "other"
            continue
        if stripped == "```":
            inside = None
            continue
        if inside == "mermaid":
            block.append((index, raw.rstrip("\r")))
    if inside == "mermaid":
        raise Refused(opened_at, "the diagram is not closed with ```")
    if block is None:
        raise Refused(1, "no diagram: the comment holds no ```mermaid block")
    return mermaid_at, block


class _Graph:
    def __init__(self) -> None:
        self.started = False
        self.label: dict[str, tuple[str, int]] = {}  # node id -> (label, line)
        self.step_of: dict[int, str] = {}  # step number -> node id
        self.edges: dict[tuple[str, str], int] = {}  # (earlier, later) -> line
        self.used: dict[str, int] = {}  # node id -> first line it appears on
        self.subgraphs: set[str] = set()
        self.open_subgraphs: list[int] = []
        self.settings: list[tuple[int, str, dict[str, str]]] = []

    # -- one line ---------------------------------------------------------------

    def line(self, number: int, line: str) -> None:
        if not line:
            return
        if line.startswith("%%"):
            self._comment(number, line)
            return
        if not self.started:
            if not _DIRECTION.fullmatch(line):
                raise Refused(number, "the diagram does not start with flowchart and a direction")
            self.started = True
            return
        if _CLASS_DEF.fullmatch(line) or _CLASS.fullmatch(line):
            return
        if line == "end":
            if not self.open_subgraphs:
                raise Refused(number, "end without a subgraph")
            self.open_subgraphs.pop()
            return
        sub = _SUBGRAPH.fullmatch(line)
        if sub:
            if sub.group(1) in self.label:
                raise Refused(number, f"subgraph {sub.group(1)} has the name of a node")
            title = sub.group(2).strip()
            if title and not (title.startswith('["') and title.endswith('"]') and '"' not in title[2:-2]):
                raise Refused(number, "outside the accepted syntax")
            self.subgraphs.add(sub.group(1))
            self.open_subgraphs.append(number)
            return
        self._statement(number, line)

    def _comment(self, number: int, line: str) -> None:
        head = _SETTING_HEAD.fullmatch(line)
        if not head:
            return
        pairs: dict[str, str] = {}
        for part in head.group(2).split(","):
            pair = _KEY_VALUE.fullmatch(part)
            if not pair:
                return  # a plain comment that happens to hold a colon
            pairs[pair.group(1)] = pair.group(2)
        self.settings.append((number, head.group(1), pairs))

    def _statement(self, number: int, line: str) -> None:
        """``group (--> [|text|] group)*``, where a group is ``node (& node)*``."""
        scan = _Scan(line, number)
        previous = self._group(scan)
        while not scan.done():
            scan.arrow()
            group = self._group(scan)
            for earlier in previous:
                for later in group:
                    self._edge(number, earlier, later)
            previous = group

    def _group(self, scan: "_Scan") -> list[str]:
        group = [self._node(scan)]
        while scan.take("&"):
            group.append(self._node(scan))
        return group

    def _node(self, scan: "_Scan") -> str:
        node = scan.ident()
        label = scan.shape()
        if label is not None:
            if node in self.subgraphs:
                raise Refused(scan.number, f"node {node} has the name of a subgraph")
            known = self.label.get(node)
            if known is not None and known[0] != label:
                raise Refused(scan.number, f"node {node} has two labels")
            if known is None:
                self._define(scan.number, node, label)
        if scan.take(":::"):
            scan.ident()
        self.used.setdefault(node, scan.number)
        return node

    def _define(self, number: int, node: str, label: str) -> None:
        step = _STEP.match(label)
        if not step:
            raise Refused(number, f"node {node} has no #<number> at the start of its label")
        issue = int(step.group(1))
        if issue in self.step_of:
            raise Refused(number, f"two nodes for #{issue}")
        if len(self.label) >= MAX_NODES:
            raise Refused(number, f"more than {MAX_NODES} nodes")
        self.label[node] = (label, number)
        self.step_of[issue] = node

    def _edge(self, number: int, earlier: str, later: str) -> None:
        if later in self.subgraphs:
            raise Refused(number, f"an arrow ends on subgraph {later}")
        if earlier in self.subgraphs:
            raise Refused(number, f"an arrow starts on subgraph {earlier}")
        if earlier == later:
            raise Refused(number, f"an arrow from {earlier} to itself")
        if (earlier, later) in self.edges:
            return
        if len(self.edges) >= MAX_ARROWS:
            raise Refused(number, f"more than {MAX_ARROWS} arrows")
        self.edges[(earlier, later)] = number

    # -- the whole diagram --------------------------------------------------------

    def result(self, fence: int) -> dict:
        if not self.started:
            raise Refused(fence, "the diagram does not start with flowchart and a direction")
        if self.open_subgraphs:
            raise Refused(self.open_subgraphs[-1], "a subgraph without end")
        for node, first in sorted(self.used.items(), key=lambda item: item[1]):
            if node not in self.label and node not in self.subgraphs:
                raise Refused(first, f"node {node} has no #<number> at the start of its label")
        for (earlier, later), number in self.edges.items():
            if later in self.subgraphs:
                raise Refused(number, f"an arrow ends on subgraph {later}")
            if earlier in self.subgraphs:
                raise Refused(number, f"an arrow starts on subgraph {earlier}")
        cycle = self._cycle()
        if cycle is not None:
            raise Refused(cycle, "a cycle: the arrows come back to an earlier step")
        number_of = {node: int(_STEP.match(label).group(1)) for node, (label, _) in self.label.items()}
        settings: dict[int, dict[str, str]] = {}
        for number, node, pairs in self.settings:
            if node not in number_of:
                raise Refused(number, f"a setting for {node}, which is not a node of the diagram")
            settings.setdefault(number_of[node], {}).update(pairs)
        return {
            "steps": sorted(number_of.values()),
            "edges": sorted([number_of[a], number_of[b]] for a, b in self.edges),
            "settings": settings,
            "labels": {number_of[node]: label for node, (label, _) in self.label.items()},
        }

    def _cycle(self) -> int | None:
        """The line of an arrow on a cycle, or None. Iterative, so depth is no limit."""
        after: dict[str, list[str]] = {}
        for earlier, later in self.edges:
            after.setdefault(earlier, []).append(later)
        state: dict[str, int] = {}  # 1 on the current path, 2 finished
        for root in after:
            if root in state:
                continue
            state[root] = 1
            stack = [(root, iter(after.get(root, ())))]
            while stack:
                node, nexts = stack[-1]
                for later in nexts:
                    seen = state.get(later)
                    if seen == 1:
                        return self.edges[(node, later)]
                    if seen is None:
                        state[later] = 1
                        stack.append((later, iter(after.get(later, ()))))
                        break
                else:
                    state[node] = 2
                    stack.pop()
        return None


class _Scan:
    """A left-to-right reader of one statement line; every step moves forward."""

    def __init__(self, line: str, number: int):
        self.line = line
        self.number = number
        self.at = 0

    def _space(self) -> None:
        while self.at < len(self.line) and self.line[self.at] in " \t":
            self.at += 1

    def done(self) -> bool:
        self._space()
        return self.at >= len(self.line)

    def take(self, token: str) -> bool:
        self._space()
        if self.line.startswith(token, self.at):
            self.at += len(token)
            return True
        return False

    def fail(self) -> Refused:
        return Refused(self.number, "outside the accepted syntax")

    def ident(self) -> str:
        self._space()
        start = self.at
        while self.at < len(self.line) and self.line[self.at] in _ID_CHARS:
            self.at += 1
        if self.at == start:
            raise self.fail()
        return self.line[start:self.at]

    def shape(self) -> str | None:
        for opening, closing in _SHAPES:
            if self.line.startswith(opening, self.at):
                end = self.line.find(closing, self.at + len(opening))
                text = self.line[self.at + len(opening):end] if end >= 0 else ""
                if end < 0 or '"' in text:
                    raise self.fail()
                self.at = end + len(closing)
                return text
        return None

    def arrow(self) -> None:
        if not self.take("-->"):
            raise self.fail()
        if self.take("|"):
            end = self.line.find("|", self.at)
            if end < 0:
                raise self.fail()
            self.at = end + 1
