"""EE (#147): a crew's scope -- which issues the crew takes -- read and decided in ONE place.

The crew store keeps a scope as a list of strings (``crew["labels"]``). Since #147 the
list is a flat list of conditions with AND or OR between neighbours, the way a Factorio
train schedule reads its wait conditions:

* a condition is ``x`` (the issue carries label ``x``), ``!x`` (it does not), and a
  trailing ``*`` is a prefix (``tier::*`` = any label that starts so);
* the string :data:`OR` (``"||"``, exactly) on its own is an OR between the rows around it; two
  rows with no ``"||"`` between them are joined by AND;
* AND binds tighter than OR. The list is read as blocks joined by OR, and inside a
  block every row must hold: ``["a", "b", "||", "c"]`` is ``(a AND b) OR c``.

The form before #147 (#47) had no OR between rows: every entry had to hold, and ONE
entry could hold alternatives joined by :data:`ANY` (``"tier::1 || tier::2"``). Those
entries are still read where they stand -- inside a block, an entry with ``" || "`` is
"any of" -- so a stored scope gives the same answer before and after #147 without being
rewritten. A list with neither form's ``||`` means the same in both: every row holds.
:func:`to_rows` turns any scope into the new form (no any-of entries), for the editor
and ``ee-config``. The store keeps :func:`to_stored` (#154): the form before #147 where
that says the same, so a roll back to a release before #147 takes the same issues.

An empty scope, or one with no condition at all, means every open issue (upstream's
"any open issue"). A block left empty by a stray ``||`` (``["a", "||"]``) is dropped
rather than read as "every issue", so a half-edited list never widens a crew to all.

#381: a scope is a tree. The entries :data:`OPEN` (``"("``) and :data:`CLOSE` (``")"``)
on their own bracket a group, which nests to any depth: ``["a", "(", "b", "||", "c",
")"]`` is ``a AND (b OR c)``. Inside a group the same rules hold (AND binds tighter than
OR). :func:`tree` reads any stored scope as its tree: a list with no bracket reads as
before, an any-of entry is an OR group. A group with no condition in it is dropped like
an empty block. :func:`entries` writes a tree back as the person entered it, in the form
before #147 when that form says it as entered (an AND of conditions and any-of groups).
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Union

#: A row on its own: OR between the rows before and after it.
OR = "||"
#: Before #147: inside ONE entry, the separator of "any of" alternatives (#47).
ANY = " || "
#: #381: entries on their own that open and close a group.
OPEN = "("
CLOSE = ")"
#: :func:`to_rows` keeps a scope as it is when its new form would need more blocks.
MAX_BLOCKS = 64
#: #381: groups nest at most this deep. A deeper scope matches no issue, ``ee-config``
#: refuses it, and the editor offers no deeper group: the readers below recurse once
#: per level, and a few hundred levels would exhaust Python's stack.
MAX_DEPTH = 32

Block = list[list[str]]  # rows that all must hold; a row is its alternatives (one, in the new form)
#: #381: a node of the tree, a condition or ``(joiner, children)`` with joiner "and" or "or".
Node = Union[str, tuple]


def depth(scope: Iterable[str]) -> int:
    """How deep the brackets of *scope* nest, counted without recursion (a ``")"`` with
    no ``"("`` before it counts nothing, as :func:`tree` skips it)."""
    level = deepest = 0
    for x in scope or []:
        x = str(x)
        if x == OPEN:
            level += 1
            deepest = max(deepest, level)
        elif x == CLOSE and level:
            level -= 1
    return deepest


def too_deep(scope: Iterable[str]) -> bool:
    """Whether *scope*'s groups nest deeper than :data:`MAX_DEPTH`."""
    return depth(scope) > MAX_DEPTH


def has_groups(scope: Iterable[str]) -> bool:
    """Whether *scope* holds a bracket entry, so only :func:`tree` reads it right."""
    return any(str(x) in (OPEN, CLOSE) for x in scope or [])


def _group(joiner: str, kids: list) -> tuple:
    return (joiner, kids)


def _root(node: Node) -> tuple:
    """The tree's top group: a lone condition is an AND of one, and a group of one group
    is that group (``["b || c"]`` and ``["(", "b", "||", "c", ")"]`` are one tree)."""
    if isinstance(node, str):
        return _group("and", [node])
    while len(node[1]) == 1 and not isinstance(node[1][0], str):
        node = node[1][0]
    return node


def tree(scope: Iterable[str]) -> tuple:
    """*scope* as its tree (#381), whatever form it is stored in. The top is a group.
    A ``"("`` with no ``")"`` closes at the end, and a ``")"`` with no ``"("`` is skipped.
    A scope deeper than :data:`MAX_DEPTH` is refused with ``ValueError``; the readers below
    check :func:`too_deep` first."""
    items = [str(x) for x in scope or [] if str(x).strip()]
    if too_deep(items):
        raise ValueError(f"the scope's groups nest deeper than {MAX_DEPTH}")
    pos = 0
    depth = 0

    def expr() -> Node | None:
        nonlocal pos
        terms = [term()]
        while pos < len(items) and items[pos] == OR:
            pos += 1
            terms.append(term())
        saw_or = len(terms) > 1
        terms = [t for t in terms if t is not None]  # a stray "||" makes no group
        if saw_or:  # a bracketed lone condition between ORs is that condition (see _tokens)
            terms = [t[1][0] if _is_group(t) and t[0] == "and" and len(t[1]) == 1 and isinstance(t[1][0], str)
                     else t for t in terms]
        if saw_or and depth and len(terms) < 2:
            return _group("or", terms)  # a bracketed OR of one or none: "(", "a", "||", ")"
        if not terms:
            return None
        return terms[0] if len(terms) == 1 else _group("or", terms)

    def term() -> Node | None:
        nonlocal pos, depth
        factors: list = []
        while pos < len(items) and items[pos] != OR:
            item = items[pos]
            if item == CLOSE:
                if depth:
                    break  # the bracket's own: its OPEN consumes it
                pos += 1
                continue
            pos += 1
            if item == OPEN:
                depth += 1
                inner = expr()
                depth -= 1
                if pos < len(items) and items[pos] == CLOSE:
                    pos += 1
                factors.append(_group("and", [] if inner is None else [inner]) if not _is_group(inner) else inner)
                continue
            alts = alternatives(item)
            if len(alts) == 1:
                factors.append(alts[0])
            elif alts:
                factors.append(_group("or", list(alts)))
        if not factors:
            return None
        return factors[0] if len(factors) == 1 else _group("and", factors)

    out = expr()
    return _group("and", []) if out is None else _root(out)


def _is_group(node: Node | None) -> bool:
    return isinstance(node, tuple)


def _bare_in(child: Node, parent_joiner: str) -> bool:
    """Whether *child* reads back as itself without brackets inside a *parent_joiner*
    group: a condition, or an AND of two or more inside an OR (AND binds tighter)."""
    if isinstance(child, str):
        return True
    return parent_joiner == "or" and child[0] == "and" and len(child[1]) > 1


def _tokens(node: Node, nested: bool = False) -> list[str]:
    """*node* as entries. Inside brackets (*nested*), every child of an OR but the first
    and the last is bracketed too: a release between #147 and #381 splits the list at
    every ``"||"``, and each piece it reads then holds a bracket, which it takes for a
    label no issue carries. So such a release never takes an issue the tree does not."""
    if isinstance(node, str):
        return [node]
    joiner, kids = node
    out: list[str] = []
    for i, kid in enumerate(kids):
        if i and joiner == "or":
            out.append(OR)
        middle = nested and joiner == "or" and 0 < i < len(kids) - 1
        if _bare_in(kid, joiner) and not middle:
            out.extend(_tokens(kid, nested))
        else:
            out.extend([OPEN, *_tokens(kid, True), CLOSE])
    if nested and joiner == "or" and len(kids) < 2:
        out.append(OR)  # keeps the joiner of a bracketed OR of one or none; the empty side is dropped
    return out


def entries(node: Node) -> list[str]:
    """The tree as the store keeps it, as entered (#381). In the form before #147 when that
    form says this tree as it is -- the top an AND (or an OR of conditions) whose children
    are conditions and OR groups of conditions -- so a roll back reads it too (#154);
    otherwise conditions, ``"||"`` and brackets."""
    root = _root(node)
    joiner, kids = root
    plain = lambda k: isinstance(k, str)  # noqa: E731
    if joiner == "or" and len(kids) > 1 and all(map(plain, kids)):
        return [ANY.join(kids)]
    if joiner == "and" and all(plain(k) or (k[0] == "or" and len(k[1]) > 1 and all(map(plain, k[1]))) for k in kids):
        return [k if plain(k) else ANY.join(k[1]) for k in kids]
    return _tokens(root)


def _eval(node: Node, labels: set[str]) -> bool | None:
    """The tree's answer for *labels*; ``None`` for a group with no condition in it."""
    if isinstance(node, str):
        return _holds(node, labels)
    vals = [v for v in (_eval(k, labels) for k in node[1]) if v is not None]
    if not vals:
        return None
    return all(vals) if node[0] == "and" else any(vals)


def alternatives(entry: str) -> list[str]:
    """The alternatives of one stored entry: one item for a plain condition, several
    for an any-of entry written before #147, none for ``"||"`` or an empty entry."""
    entry = str(entry)
    if entry == OR:
        return []
    return [alt.strip() for alt in entry.split(ANY) if alt.strip()]


def blocks(scope: Iterable[str]) -> list[Block]:
    """The scope as blocks joined by OR; each block is a list of rows that all must
    hold, each row a list of alternatives. Empty blocks are dropped (see the module)."""
    out: list[Block] = []
    cur: Block = []
    for raw in scope or []:
        entry = str(raw)
        if entry == OR:  # exactly: " || " typed by hand before #147 was an entry with no alternative
            if cur:
                out.append(cur)
            cur = []
            continue
        alts = alternatives(entry)
        if alts:
            cur.append(alts)
    if cur:
        out.append(cur)
    return out


def _has(pattern: str, labels: set[str]) -> bool:
    p = pattern.casefold()
    if p.endswith("*"):
        return any(lab.startswith(p[:-1]) for lab in labels)
    return p in labels


def _holds(cond: str, labels: set[str]) -> bool:
    return not _has(cond[1:], labels) if cond.startswith("!") else _has(cond, labels)


def allows(scope: Iterable[str], labels: set[str]) -> bool:
    """Whether an issue with *labels* (casefolded names) is in *scope*. THE rule: the
    wake, ``PUT /crew/work`` (409 ``out_of_scope``) and mention routing all ask it.
    #381: read as the tree, so a group nests to any depth; with no bracket the tree is
    the blocks above, and the answer is the same as before. A scope nested deeper than
    :data:`MAX_DEPTH` takes no issue: it never widens a crew."""
    scope = list(scope or [])
    if too_deep(scope):
        return False
    return _eval(tree(scope), labels) is not False


def _absorb(rows: list[tuple[str, ...]]) -> list[tuple[str, ...]]:
    """Drop every block that holds whenever a smaller one does (a superset of it): an
    issue matching the bigger block also matches the smaller, so OR keeps the answer."""
    sets = [frozenset(c.casefold() for c in r) for r in rows]
    keep: list[tuple[str, ...]] = []
    for i, r in enumerate(rows):
        if any(j != i and sets[j] <= sets[i] and (sets[j] != sets[i] or j < i) for j in range(len(rows))):
            continue
        keep.append(r)
    return keep


class _TooLong(Exception):
    pass


def _dnf(node: Node) -> list[tuple[str, ...]] | None:
    """*node* as blocks joined by OR, each a tuple of conditions that all must hold;
    ``None`` for a group with no condition. :class:`_TooLong` past :data:`MAX_BLOCKS`."""
    if isinstance(node, str):
        return [(node,)]
    parts = [d for d in (_dnf(k) for k in node[1]) if d is not None]
    if not parts:
        return None
    if node[0] == "or":
        out = _absorb([b for d in parts for b in d])
    else:
        out = [()]
        for d in parts:
            out = _absorb([tuple(dict.fromkeys((*p, *b))) for p in out for b in d])
            if len(out) > MAX_BLOCKS:
                raise _TooLong
    if len(out) > MAX_BLOCKS:
        raise _TooLong
    return out


def to_rows(scope: Iterable[str]) -> list[str]:
    """*scope* in the new form: conditions and ``"||"`` only, the same answer for every
    issue. An any-of entry is spread out (``(a or b) and c`` -> ``a and c or b and c``),
    and so is a group (#381), and blocks that a smaller block already covers are
    dropped, so the triage crew's ``!tier::1 || for_triage``, ``!tier::2 || for_triage``
    becomes ``!tier::1 and !tier::2 or for_triage``. When that would need more than
    :data:`MAX_BLOCKS` blocks, the scope is returned cleaned but in its old form, which
    is read the same."""
    scope = [str(x) for x in scope or [] if str(x).strip()]
    if too_deep(scope):
        return scope
    try:
        out_blocks = _dnf(tree(scope)) or []
    except _TooLong:
        return scope
    rows: list[str] = []
    for i, block in enumerate(out_blocks):
        if i:
            rows.append(OR)
        rows.extend(block)
    return rows


def _meaning(scope: Iterable[str]) -> frozenset[frozenset[str]] | None:
    """The blocks of *scope* in the new form, names casefolded; None when that form
    would be too long (``to_rows`` kept the old one)."""
    rows = to_rows(scope)
    if not is_rows(rows):
        return None
    return frozenset(frozenset(c.casefold() for b in block for c in b) for block in blocks(rows))


def same(a: Iterable[str], b: Iterable[str]) -> bool:
    """Whether two stored scopes take the same issues, whichever form each is in (#154:
    ``ee-config plan`` compares by meaning, so a store in the form before #147 and a
    config in the new form plan no change)."""
    a, b = [str(x) for x in a or [] if str(x).strip()], [str(x) for x in b or [] if str(x).strip()]
    ma, mb = _meaning(a), _meaning(b)
    return ma == mb if ma is not None and mb is not None else a == b


def to_stored(scope: Iterable[str]) -> list[str]:
    """*scope* as the store keeps it (#154): in the form before #147 whenever that form
    says the same, so a release before #147, which reads ``"||"`` as a label, still
    takes the same issues after a roll back. A scope with no OR between blocks is its
    rows (the same in both forms); one with an OR is written as entries that all must
    hold, each "any of" (``a and b or c`` -> ``a || c``, ``b || c``). Only a scope whose
    form before #147 would need more than :data:`MAX_BLOCKS` entries keeps the new form."""
    rows = to_rows(scope)
    if OR not in rows or not is_rows(rows):
        return rows
    clauses: list[tuple[str, ...]] = [()]
    for block in blocks(rows):
        clauses = _absorb([tuple(dict.fromkeys((*c, row[0]))) for c in clauses for row in block])
        if len(clauses) > MAX_BLOCKS:
            return rows
    old = [ANY.join(c) for c in clauses]
    return old if same(old, rows) else rows


def is_rows(scope: Iterable[str]) -> bool:
    """Whether *scope* is already in the new form (no any-of entry, no bracket)."""
    return all(str(x) == OR or (str(x) not in (OPEN, CLOSE) and len(alternatives(x)) <= 1) for x in scope or [])


def _family(label: str) -> str:
    """The exclusive family of a label: its text up to the last ``:`` (``tier:`` of
    ``tier:T1``, ``tier::`` of ``tier::1``); empty for a label with no ``:``."""
    return label[: label.rfind(":") + 1]


def _block_dead(block: Block) -> str | None:
    """Why no issue can hold every row of *block*, as far as the names show, or None.

    A label both required and excluded, or two labels of one family both required (an
    issue carries one tier). An any-of row is dead when each alternative is ruled out
    by the plain rows; two any-of rows are not checked against each other. Only a
    ``key::value`` family is exclusive for certain (GitLab scoped labels), so for any
    other family the text says "if"."""
    plain = [alts[0] for alts in block if len(alts) == 1]
    required = [e for e in plain if not e.startswith("!")]
    excluded = [e[1:] for e in plain if e.startswith("!")]

    def covers(pattern: str, label: str) -> bool:
        pattern, label = pattern.casefold(), label.casefold()
        if pattern.endswith("*"):
            return label.startswith(pattern[:-1])
        return pattern == label

    def dead(alt: str) -> str | None:
        if alt.startswith("!"):
            hit = next((r for r in required if covers(alt[1:], r)), None)
            return f"`{hit}` is required and `{alt}` excludes it" if hit else None
        hit = next((x for x in excluded if covers(x, alt)), None)
        if hit:
            return f"`{alt}` is required and `!{hit}` excludes it"
        family = _family(alt.casefold())
        if family and not alt.endswith("*"):
            other = next((r for r in required if r.casefold() != alt.casefold() and not r.endswith("*")
                          and _family(r.casefold()) == family), None)
            if other and family.endswith("::"):
                return f"`{alt}` and `{other}` are both required, and an issue carries one `{family}` label"
            if other:
                return (f"`{alt}` and `{other}` are both required; if an issue carries one `{family}` label, "
                        "none has both")
        return None

    for alts in block:
        reasons = [dead(alt) for alt in alts]
        if alts and all(reasons):
            if len(alts) == 1:
                return reasons[0]
            return f"none of {', '.join(f'`{a}`' for a in dict.fromkeys(alts))} can match: {reasons[0]}"
    return None


def never_matches(scope: Iterable[str]) -> str | None:
    """Why no issue can be in *scope*, as far as the names alone show, or ``None``: every
    OR block is ruled out. A warning for a person, never a refusal. A tree (#381) is read
    in its new form; one too long for that form gets no answer (``None``), and one nested
    deeper than :data:`MAX_DEPTH` is named."""
    scope = list(scope or [])
    if too_deep(scope):
        return f"its groups nest deeper than {MAX_DEPTH}, and such a scope takes no issue"
    if has_groups(scope):
        scope = to_rows(scope)
        if not is_rows(scope):
            return None
    bs = blocks(scope)
    if not bs:
        return None
    reasons = [_block_dead(b) for b in bs]
    if not all(reasons):
        return None
    if len(bs) == 1:
        return reasons[0]
    return "no block between the ORs can match: " + "; ".join(f"{i + 1}: {r}" for i, r in enumerate(reasons))


def outside_label(scope: Iterable[str], label: str) -> str | None:
    """#535: why *scope* can take an issue that does not carry *label*, or ``None``.

    The repository's ``factory.yml`` with ``scope.mode: own`` works only issues labelled
    *label*; a crew whose scope can match an issue without it would take work the
    reviews and the merger skip (#512). A scope can match such an issue when one of its
    OR blocks does not require *label* itself (a prefix condition does not count: another
    label can satisfy it) and is not ruled out by its names alone. An empty scope takes
    every open issue. A tree too long for its blocks gets no answer (``None``); one nested
    deeper than :data:`MAX_DEPTH` takes no issue."""
    want = str(label or "").strip().casefold()
    scope = list(scope or [])
    if not want or too_deep(scope):
        return None
    try:
        rows = _dnf(tree(scope))
    except _TooLong:
        return None
    if rows is None:
        return f"it takes every open issue, also one without `{label}`"
    for block in rows:
        if any(c.casefold() == want for c in block):
            continue
        if _block_dead([[c] for c in block]):
            continue
        shown = " and ".join(f"`{c}`" for c in block)
        return f"{shown} takes an issue without `{label}`"
    return None


def with_label(scope: Iterable[str], label: str) -> list[str]:
    """#573: *scope* with *label* added to each of its OR blocks: the same issues, less those
    without *label*. An empty scope (every open issue) becomes *label* alone."""
    scope = [str(x) for x in scope or [] if str(x).strip()]
    if not scope:
        return [label]
    return to_rows([label, OPEN, *scope, CLOSE])


def text(scope: Iterable[str]) -> str:
    """The scope in words, for the crew's prompt: ``a || b`` is this app's notation, not
    a label, so it is spelled out. Empty when the scope has no condition.

    #305: one block of more than one row starts with "all of", because a crew read the
    bare comma list as "any of".

    #381: a scope with groups reads "all of (...)" and "any of (...)", nested."""
    scope = list(scope or [])
    if too_deep(scope):
        return f"no issue (the scope's groups nest deeper than {MAX_DEPTH})"
    if has_groups(scope):
        return _tree_text(tree(scope), top=True)

    def row(alts: list[str]) -> str:
        return "any of (" + ", ".join(f"`{a}`" for a in alts) + ")" if len(alts) > 1 else alts[0]

    rows = [[row(r) for r in b] for b in blocks(scope)]
    parts = [", ".join(r) for r in rows]
    if len(parts) <= 1:
        if not parts:
            return ""
        return ("all of " + parts[0]) if len(rows[0]) > 1 else parts[0]
    return "either " + " OR ".join(f"({p})" for p in parts) + " -- one of these is enough; inside the brackets every one holds"


def _tree_text(node: Node, top: bool = False) -> str:
    """A tree in the prompt's words: ``all of (`a`, any of (`b`, `c`))``; a group with no
    condition is left out, and so is the top's own bracket word when it has one child."""
    if isinstance(node, str):
        return f"`{node}`"
    kids = [t for t in (_tree_text(k) for k in node[1]) if t]
    if not kids:
        return ""
    if len(kids) == 1:
        return kids[0]
    return ("all of " if node[0] == "and" else "any of ") + "(" + ", ".join(kids) + ")"
