"""EE (#512): which kinds of issue have free hands on this gateway.

``GET /crews/coverage`` answers the Overview's free-hands panel. It reads this gateway's
crews that are not retired, the open issues of the list the app already keeps, and the
claim label, and cuts them by a *family*: the text of a label up to its last ``::``. The
page computes nothing about scopes; every rule below is here. No label, family or tier
name is written in this module: the rows come from the crews' scopes alone.

* Every scope is read as its blocks (:func:`crew_scope.to_rows`): blocks joined by OR,
  each a list of conditions that all hold. A crew whose scope ``to_rows`` cannot flatten
  gives no rows, and its crews row says so (``too_long``). An empty scope is one block
  with no condition ("any open issue").
* The families are the ones the scopes name; the default cut is the family the most
  crews name, a tie to the first by name. With no family there is no cut, and only the
  kinds of their own (below) are rows.
* For the chosen family: one row per label of the family that a scope names or an open
  issue carries, and one row for an issue with no label of the family. A block *belongs*
  to a row when it names the family and does not rule the row's label out, or when it
  names no label of the family and every label it requires is also required by a block
  that names the family (a *remark block*). Any other block is a *kind of its own*, a row
  of its own.
* An open issue is counted in one row: the first kind of its own that takes it, else the
  row of its family label, else the row with no label of the family.

A crew is *running* when it is enabled, not draining and not held by this gateway's
switches or Stop (``ee_gateway``); any other crew gives no hands.
"""

from __future__ import annotations

from typing import Any, Iterable

from . import crew_scope

#: A family ends at its label's last ``::``.
SEP = "::"
#: The verdicts of a row.
HANDS_FREE, HANDS_BUSY, ONLY_EXTRA, NOBODY = "hands_free", "hands_busy", "only_extra", "nobody"


def family(label: str) -> str:
    """The family of *label*: its text up to and with its last ``::``; empty without one.
    A prefix condition (``x::*``) has the family of its text."""
    label = label[1:] if label.startswith("!") else label
    at = label.rfind(SEP)
    return label[: at + len(SEP)] if at >= 0 else ""


def _neg(cond: str) -> bool:
    return cond.startswith("!")


def _has(pattern: str, labels: Iterable[str]) -> bool:
    labels = list(labels)
    if pattern.endswith("*"):
        return any(lab.startswith(pattern[:-1]) for lab in labels)
    return pattern in labels


def _takes(block: list[str], labels: set[str]) -> bool:
    return all((not _has(c[1:], labels)) if _neg(c) else _has(c, labels) for c in block)


def _blocks(scope: Iterable[str]) -> list[list[str]] | None:
    """The scope as blocks of casefolded conditions, ``[[]]`` for an empty scope; ``None``
    when ``to_rows`` cannot flatten it."""
    rows = crew_scope.to_rows(scope)
    if not crew_scope.is_rows(rows):
        return None
    out = [[c.casefold() for alts in block for c in alts] for block in crew_scope.blocks(rows)]
    return out or [[]]


def _slots(crews: list[dict[str, Any]]) -> dict[str, int]:
    total = sum(c["max_open"] for c in crews)
    return {"free": sum(max(0, c["max_open"] - c["open"]) for c in crews), "total": total}


def _names(crews: list[dict[str, Any]]) -> list[str]:
    return [c["name"] for c in crews]


class _Cut:
    """The rows for one family (``None``: no family, every block a kind of its own)."""

    def __init__(self, fam: str | None, crews: list[dict[str, Any]]) -> None:
        self.fam = fam
        self.crews = [c for c in crews if c["blocks"] is not None]
        self.on = [c for c in self.crews if c["running"]]
        self.combined = {x for c in self.crews for b in c["blocks"] if self.names(b) for x in b if not _neg(x)}

    def names(self, block: list[str]) -> bool:
        return self.fam is not None and any(family(x) == self.fam for x in block)

    def own(self, block: list[str]) -> bool:
        """A kind of its own: names no label of the family and is no remark block."""
        if self.names(block):
            return False
        req = [x for x in block if not _neg(x)]
        return not (req and all(x in self.combined for x in req))

    def needs(self, crew: dict[str, Any], value: str | None) -> list[dict[str, Any]]:
        """What an issue with row label *value* (``None``: no label of the family) needs
        besides it for *crew* to take it, one entry per block that belongs to the row."""
        out = []
        for b in crew["blocks"]:
            if self.own(b):
                continue
            if value is not None and any(_neg(x) and _has(x[1:], [value]) for x in b):
                continue  # the block rules the row's label out
            req = [x for x in b if not _neg(x)]
            if any(family(x) == self.fam and not (value is not None and _has(x, [value])) for x in req):
                continue  # it requires another label of the family
            out.append({"extra": sorted(x for x in req if not (value is not None and _has(x, [value]))),
                        "base": any(value is not None and _has(x, [value]) for x in req)})
        return out

    def answers(self, value: str | None) -> list[dict[str, Any]]:
        merged: dict[tuple[str, ...], dict[str, Any]] = {}
        per_crew = {c["id"]: self.needs(c, value) for c in self.on}
        for c in self.on:
            for n in per_crew[c["id"]]:
                k = tuple(n["extra"])
                merged[k] = {"extra": n["extra"], "base": n["base"] or merged.get(k, {}).get("base", False)}
        out = sorted(merged.values(), key=lambda n: (not n["base"], len(n["extra"])))
        for n in out:
            n["crews"] = [c for c in self.on if any(set(x["extra"]) <= set(n["extra"]) for x in per_crew[c["id"]])]
        return out


def _row(key: dict[str, Any], answers: list[dict[str, Any]], issues: list[dict[str, Any]],
         in_scope: Any) -> dict[str, Any]:
    base = sorted((a for a in answers if a["base"]), key=lambda a: (-len(a["crews"]), len(a["extra"])))
    main = base[0] if base else (answers[0] if answers else None)
    notes = []
    if main is not None:
        for o in answers:
            if o is main:
                continue
            less = [x for x in main["extra"] if x not in o["extra"]]
            more = [x for x in o["extra"] if x not in main["extra"]]
            added = [c for c in o["crews"] if c not in main["crews"]]
            if less and not more:
                notes.append({"kind": "without", "labels": less, "crews": _names(o["crews"])})
            elif added:
                notes.append({"kind": "with", "labels": more, "crews": _names(added)})
    free = _slots(main["crews"]) if main is not None else {"free": 0, "total": 0}
    verdict = NOBODY if main is None else ONLY_EXTRA if not base else HANDS_FREE if free["free"] else HANDS_BUSY
    # #711: why it waits, in the words the Activity log and the issue page use (ee_should).
    why = None
    if verdict == HANDS_BUSY:
        from . import ee_should

        # Each crew's own cause (``crew_runtime.take_block``, as the issue check has it), read with
        # the crews; a crew given without one is at its limit when its slots are full.
        why = ee_should.waiting_text([(c, c.get("cause") or (ee_should.AT_LIMIT if c["open"] >= c["max_open"] else None))
                                      for c in main["crews"]])
    claimed = [i for i in issues if i["claimed"]]
    free_issues = [i for i in issues if not i["claimed"]]
    waiting = sum(1 for i in free_issues if in_scope(i["labels"]))
    return {**key,
            "waiting": waiting, "in_progress": len(claimed), "no_crew": len(free_issues) - waiting,
            "also_needs": None if main is None else main["extra"],
            "crews": [] if main is None else _names(main["crews"]),
            "notes": notes, "slots": free, "verdict": verdict, "why": why}


def _rows(cut: _Cut, issues: list[dict[str, Any]], in_scope: Any) -> list[dict[str, Any]]:
    kinds: dict[tuple[str, ...], dict[str, Any]] = {}
    for c in cut.crews:
        for b in c["blocks"]:
            if cut.own(b):
                kinds.setdefault(tuple(b), {"block": b, "crews": []})["crews"].append(c)
    kind_list = list(kinds.values())

    def kind_of(i: dict[str, Any]) -> int | None:
        return next((n for n, k in enumerate(kind_list) if _takes(k["block"], i["labels"])), None)

    placed: dict[Any, list[dict[str, Any]]] = {}
    values: set[str] = set()
    if cut.fam is not None:
        values = {x.lstrip("!") for c in cut.crews for b in c["blocks"] for x in b
                  if family(x) == cut.fam and not x.endswith("*")}
        values |= {lab for i in issues for lab in i["labels"] if family(lab) == cut.fam}
    for i in issues:
        k = kind_of(i)
        if k is not None:
            placed.setdefault(("kind", k), []).append(i)
            continue
        mine = sorted(lab for lab in i["labels"] if cut.fam is not None and family(lab) == cut.fam)
        placed.setdefault(("label", mine[0]) if mine else ("none",), []).append(i)

    rows = []
    if cut.fam is not None:
        for v in sorted(values):
            rows.append(_row({"kind": "label", "label": v}, cut.answers(v), placed.get(("label", v), []), in_scope))
        rows.append(_row({"kind": "none", "family": cut.fam}, cut.answers(None), placed.get(("none",), []), in_scope))
    for n, k in enumerate(kind_list):
        on = [c for c in k["crews"] if c["running"]]
        answers = [{"extra": [], "base": True, "crews": on}] if on else []
        rows.append(_row({"kind": "own", "labels": [x for x in k["block"] if not _neg(x)],
                          "excludes": [x[1:] for x in k["block"] if _neg(x)]},
                         answers, placed.get(("kind", n), []), in_scope))
    return rows


def families(crews: list[dict[str, Any]]) -> list[str]:
    """The families the flattened scopes name, the most named by crews first, a tie by name."""
    count: dict[str, int] = {}
    for c in crews:
        if c["blocks"] is None:
            continue
        for f in {family(x) for b in c["blocks"] for x in b} - {""}:
            count[f] = count.get(f, 0) + 1
    return sorted(count, key=lambda f: (-count[f], f))


def _state(crew: dict[str, Any]) -> str:
    return crew.get("state") or ("running" if crew["running"] else "paused")


def _count(value: Any) -> int:
    """A stored count, 0 when it is missing or not a whole number."""
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def build(crews: list[dict[str, Any]], issues: list[dict[str, Any]], claim_label: str) -> dict[str, Any]:
    """The panel's rows from plain data, so a test needs no gateway.

    *crews*: ``{"id", "name", "scope", "running", "max_open", "open", "state"?, "cause"?}``, *cause*
    the crew's ``crew_runtime.take_block`` (#711);
    *issues*: ``{"number", "labels"}``; *claim_label*: the label a claim carries."""
    claim = claim_label.casefold()
    cs = [{**c, "blocks": _blocks(c.get("scope") or []),
           "max_open": _count(c.get("max_open")), "open": _count(c.get("open"))} for c in crews]
    on = [c for c in cs if c["running"]]
    rows_in = []
    for i in issues:
        labels = {str(x).casefold() for x in i.get("labels") or []}
        rows_in.append({"number": i.get("number"), "labels": labels - {claim}, "claimed": claim in labels})

    def in_scope(labels: set[str]) -> bool:
        return any(crew_scope.allows(c.get("scope") or [], labels) for c in on)

    fams = families(cs)
    cuts = [{"family": f, "rows": _rows(_Cut(f, cs), rows_in, in_scope)} for f in fams] or [
        {"family": None, "rows": _rows(_Cut(None, cs), rows_in, in_scope)}]
    groups: dict[tuple[str, str], dict[str, Any]] = {}
    for c in cs:
        text = crew_scope.text(c.get("scope") or [])
        g = groups.setdefault((text, _state(c)), {"crews": [], "scope": text, "state": _state(c),
                                                   "too_long": c["blocks"] is None, "members": []})
        g["crews"].append(c["name"])
        g["members"].append(c)
    table = [{k: v for k, v in g.items() if k != "members"} | {"slots": _slots(g["members"])}
             for g in groups.values()]
    return {"crews_running": len(on), "crews_total": len(cs), "slots": _slots(on),
            "default_family": cuts[0]["family"], "cuts": cuts, "crews": table}


# ---------------------------------------------------------------- reading the gateway


def _label_names(row: dict[str, Any]) -> list[str]:
    out = []
    for label in row.get("labels") or []:
        name = label.get("name") if isinstance(label, dict) else label
        if isinstance(name, str) and name:
            out.append(name)
    return out


def _crew_state(key: Any, crew: dict[str, Any]) -> str:
    from . import ee_gateway

    if crew.get("enabled") is False:
        return "paused"
    if ee_gateway.drain_reason(crew):
        return "draining"
    if ee_gateway.crew_off_reason(key.host, key.owner, key.repo, crew):
        return "held"
    return "running"


def coverage(key: Any, lang: str = "") -> dict[str, Any]:
    """``GET /crews/coverage``: :func:`build` on this gateway's crews and open issues."""
    from . import crew_runtime, crew_store, ee_gateway, ee_needs_you, store
    from .crew_runtime_prompt import CLAIM_LABEL
    from .ee_release_update import home

    root = store.provider_root(root=None, provider=key.provider, host=key.host)
    crews = []
    with crew_store.one_fold_per_crew():
        for crew in ee_needs_you._crews(key.owner, key.repo, root):
            if crew.get("retired_at"):
                continue
            state = _crew_state(key, crew)
            cause = None
            try:
                open_items = crew_store.list_work_items(key.owner, key.repo, str(crew.get("id")), root, open_only=True)
                used = len(open_items)
                # #711: the cause the issue check gives (an acting item before a full limit). A turn
                # running is not known here, and it never fills the slots this table counts.
                cause = crew_runtime.take_block(None, crew, open_items)
            except Exception:  # noqa: BLE001 - an unreadable ledger reads as every slot used: no hands claimed
                used = _count(crew.get("max_open"))
            crews.append({"id": str(crew.get("id") or ""), "name": str(crew.get("name") or crew.get("id") or ""),
                          "scope": list(crew.get("labels") or []), "running": state == "running",
                          "state": state, "max_open": crew.get("max_open") or 0, "open": used, "cause": cause})
    snap = store.read_issues_snapshot(key.owner, key.repo, root) or {}
    issues = [{"number": r.get("number"), "labels": _label_names(r)}
              for r in snap.get("rows") or [] if isinstance(r, dict) and not r.get("pull_request")]
    switches = ee_gateway.state()
    try:
        name = home().name
    except Exception:  # noqa: BLE001 - the line shows no name then
        name = ""
    return {"gateway": {"name": name, "stopped": bool(switches.get("stopped"))},
            **build(crews, issues, CLAIM_LABEL)}


ROUTES = (("GET", "/crews/coverage", "crews_coverage", coverage),)


def register_routes(app: Any) -> None:
    from . import routes
    from .ee_needs_you import _handler
    from .ee_setup_routes import BASE

    for method, path, op, fn in ROUTES:
        app.router.add_route(method, f"{BASE}{path}", routes._require_enabled(_handler(op, fn)))

