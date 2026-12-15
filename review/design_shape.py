"""The shape of a design (#222, `factory/schema.md`, "The shape of a design").

Which of the sections a design file lacks, and which it has out of order. Only `## `
headings outside code fences count; a heading matches a section by its name, case and
trailing punctuation aside. `prepare.py` writes the result for each changed design file into
`design_shape.md`, and the review's `design_doc` lens reports each line as a finding.
Standard library only.
"""

from __future__ import annotations

import re

SECTIONS = ("Summary", "Motivation", "Goals", "Non-goals", "Terms", "Design", "Decisions", "Steps",
            "Backward compatibility", "Security considerations", "Alternatives considered",
            "Open questions", "Code references")


def _key(name: str) -> str:
    # A plain scan from the end, not a regex: a heading is text from the merge request, and a
    # long run of spaces or punctuation before another character must not cost more than its
    # length (review of !263).
    end = len(name)
    while end and (name[end - 1].isspace() or name[end - 1] in ":.?!"):
        end -= 1
    return name[:end].strip().casefold()


def headings(text: str) -> list[str]:
    """The `## ` headings of *text*, in order, outside fenced code blocks."""
    out, fence = [], ""
    for line in text.splitlines():
        stripped = line.lstrip()
        m = re.match(r"(`{3,}|~{3,})", stripped)
        if m:
            if not fence:
                fence = m.group(1)[0] * len(m.group(1))
            elif stripped.startswith(fence):
                fence = ""
            continue
        if not fence and line.startswith("## "):
            out.append(line[3:].strip())
    return out


def check(text: str) -> list[str]:
    """One line per problem: a section that is missing, one that comes too early, or a step
    order that is not given (#580)."""
    return section_problems(text) + order_problems(text)


def section_problems(text: str) -> list[str]:
    """The sections of the shape a design lacks or has too early (no order check)."""
    known = {_key(s): s for s in SECTIONS}
    seen = [known[_key(h)] for h in headings(text) if _key(h) in known]
    problems = [f"missing section: ## {s}" for s in SECTIONS if s not in seen]
    order = [s for s in SECTIONS if s in seen]
    first = []
    for s in seen:
        if s not in first:
            first.append(s)
    for i, s in enumerate(first):
        if s != order[i]:
            problems.append(f"out of order: ## {s} comes before ## {order[i]}")
            break
    return problems


# The order of the steps (#580): in `## Steps`, each step (a numbered item) has a line
# `after: 2, 3` or `after: nothing`, and one ```mermaid flowchart draws it (a box sN per step,
# an arrow sA --> sB per "after"). Issue Radar EE's `ee-design propose` reads the same lines
# (`ee_design_route.file_order`); keep the two readers alike.
_STEP = re.compile(r"^([1-9][0-9]?)\.[ \t]+\S")
# No two quantifiers that can take the same characters, so a match is linear in the line (the
# GPT review of !610): the text after the colon is taken whole and trimmed in code (`_after`).
_AFTER = re.compile(r"^[ \t]*(?:[-*][ \t]+)?(?:\*\*|_)?after(?:\*\*|_)?[ \t]*:(.*)$", re.I)
_BOX = re.compile(r"\bs([1-9][0-9]?)\b")
#: What a flowchart line labels: a quoted text, a box's shape with its text, an arrow's |text|.
_LABEL = re.compile(r'"[^"\n]*"|\[[^\]\n]*\]|\([^)\n]*\)|\{[^}\n]*\}|\|[^|\n]*\|')
_TARGET = re.compile(r"[ \t]*(?:\|[^|\n]*\|[ \t]*)?s([1-9][0-9]?)\b")
#: An `after:` line and an arrow line are short: a longer line is neither, and is not scanned.
MAX_LINE = 500
_FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,})[ \t]*([A-Za-z0-9_-]*)")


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


def _numbers(raw: str) -> list[int] | None:
    raw = raw.strip().rstrip(".").strip("`").strip()
    if raw.casefold() in ("nothing", "none", "-", "—", ""):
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


def steps_order(text: str) -> tuple[list[list[int] | None], set[tuple[int, int]] | None]:
    """Each step's `after` in `## Steps` (None where a step has none) and the flowchart's arrows
    (None without a mermaid block there)."""
    in_steps, fence, info = False, "", ""
    after: list[list[int] | None] = []
    arrows: set[tuple[int, int]] | None = None
    for line in text.replace("\r\n", "\n").split("\n"):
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
            in_steps = _key(line[3:]) == "steps"
            continue
        if not in_steps:
            continue
        if _STEP.match(line):
            after.append(None)
            continue
        found = _after(line)
        if found is not None and after and after[-1] is None:
            after[-1] = _numbers(found)
    return after, arrows


def order_problems(text: str) -> list[str]:
    """One line when a design of two or more steps does not give their order (#580)."""
    after, arrows = steps_order(text)
    if len(after) < 2:
        return []
    for n, a in enumerate(after, 1):
        if a is None:
            return [f"no order: step {n} of ## Steps has no line `after: <steps>` (or `after: nothing`)"]
    if arrows is None:
        return ["no order: ## Steps has no ```mermaid flowchart of the order (a box sN per step, an arrow sA --> sB "
                "per `after`)"]
    want = {(x, n) for n, a in enumerate(after, 1) for x in a if a is not None}
    if arrows != want:
        wrong = sorted({b for _a, b in arrows ^ want})
        return [f"no order: the flowchart in ## Steps does not draw the `after:` lines at step {wrong[0]}"]
    return []


OLD = "old design: advisory"
HELD = "held to the shape"
#: #504: a design a merge request into a feature branch brings in byte for byte as the default
#: branch has it (a sync of the default branch): it was reviewed there, so the lens only advises.
UNCHANGED = "from the default branch unchanged: reviewed there, advisory"


def held(target_text: str | None) -> bool:
    """Whether a changed design is held to the shape (the owner on !263): a file the merge
    request adds (no copy on the target branch), or one that holds the shape there. A design
    on the target that does not hold it is an old design, and the lens only advises on it.
    Holding is judged by the sections alone: a design shaped before #580 gave no step order, and
    judging it by the order too would make it old, so a section it then loses would not block
    (the Claude review of !610)."""
    return target_text is None or not section_problems(target_text)


def report(files: dict[str, str | None], targets: dict[str, str | None] | None = None,
           reviewed: set[str] | frozenset[str] = frozenset()) -> str:
    """The text of `design_shape.md` for {path: content}; a deleted file (None) is skipped.
    *targets*: {path: content on the target branch, None when the file is not there}; each
    file then gets the line `old design: advisory` or `held to the shape`. Without it every
    file is held. *reviewed*: the paths whose content equals the default branch's copy on a
    merge request into a feature branch (#504); they get `from the default branch unchanged`."""
    lines = []
    for path, text in files.items():
        if text is None:
            lines.append(f"{path}: deleted")
            continue
        problems = check(text)
        lines.append(f"{path}: " + ("every section, in order" if not problems else f"{len(problems)} problem(s)"))
        mark = UNCHANGED if path in reviewed else HELD if held((targets or {}).get(path)) else OLD
        lines.append(f"- {mark}")
        lines += [f"- {p}" for p in problems]
    return "\n".join(lines) + "\n"
