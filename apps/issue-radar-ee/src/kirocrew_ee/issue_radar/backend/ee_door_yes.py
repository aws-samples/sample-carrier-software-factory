"""The yes at the door ``ee-gateway`` (#293): propose, the plan in the chat, run, the checks.

The design is ``docs/designs/agent-operates-gateway.md``, sections 6 and 7, in the
installer's repository; this module is its step 3. A chat's agent proposes an operation
that changes the gateway, the gateway writes the plan into that chat as a message of its
own, the person answers there, and on a yes the agent runs it:

* ``ee-gateway propose apply <file> [merging <binding>] [triage <binding>]``  apply the binding
  file; ``merging`` then turns that repository's "Merging after approval" on, in the same plan
  (#552), and ``triage`` its "Triages here" (#568)
* ``ee-gateway propose switches [merging <binding>] [triage <binding>]``  turn a repository's
  "Merging after approval" (#461) and its "Triages here" on; there is no gateway-wide switch (#568)
* ``ee-gateway propose stop`` / ``propose resume``        Stop, Resume
* ``ee-gateway propose hard-stop``                        Hard stop (step 4, #294)
* ``ee-gateway propose remove <binding>``                 remove a repository, once stopped (step 4, #294)
* ``ee-gateway run``                                      do the chat's waiting proposal

A yes is the person's own message, typed in that chat, right after the gateway's plan, in
any words: the gateway checks whose message it is and where it stands; the agent reads the
wording. That is the product owner's decision O1 (b) of 2026-11-22 in the design: no word
list and no code to type back, with its cost stated there and accepted (an agent misled by
text it read may take a question for a yes). The checks below are what the gateway can prove
by code; the skills (step 5) carry the rule that a "no", a question, a new request or a paste
is not a yes. ``run`` checks, in this order, and refuses with the first that
fails:

1. the caller is a dashboard chat of this gateway (``not_a_chat``, ``ee_door.caller_chat``);
2. that chat has a proposal, at most :data:`MAX_AGE_SECS` old (``no_proposal``,
   ``proposal_expired``);
3. the core's owner mark is set for the running turn (``not_the_person``); a core whose
   slot has no mark: ``yes_unreadable``, and nothing runs;
4. in the chat's record, the message right after the plan is a message of the person, and
   it opened this turn (``yes_not_next``);
5. a deletion's yes names what goes (``name_missing``, decision O4): ``hard stop`` for
   Hard stop, the binding's id for ``remove`` (step 4, #294);
6. the plan worked out again has the same digest (``plan_changed``).

The owner mark is the core's ``slot._turn_owner_sent``: True only while a turn runs that
the gateway's owner sent from the dashboard. A loop's wake, a scheduled job, a message from
another session, a channel's message (Slack) and an app's own message never set it.

The plan is written once the turn is over (#453, the owner's choice A): ``propose`` keeps
the proposal and answers at once, and the plan row is appended only when the chat's slot has
no turn running and none queued, so after the agent's closing reply and after any turn the
core adds of its own: the core queues its recovery of a turn that ended on a tool call during
that turn (``turn_ledgers._queue_recovery``), and a queued prompt being started keeps
``running`` true (``_turn_admission_reserved``). Check 4 is unchanged: the plan is then the last row before the person's answer, and a
message the person typed before the plan row appeared is not a yes to it.

A chat has one proposal at a time: a new one replaces the old one. Proposals live in the
gateway's memory: a restart drops them, and the agent proposes again.
"""

from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import re
import secrets
import threading
import time
from typing import Any, Callable

#: The changing verbs, as ``propose`` takes them: step 3's, and the deletions of step 4 (#294).
OPS = ("apply", "switches", "stop", "resume", "hard-stop", "remove", "handover")
#: A binding's id, as ``ee-gateway export`` names it.
BINDING_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}")
APPLY_USAGE = ("propose apply takes the binding file, then merging <binding> to turn that repository's merging on, "
               "triage <binding> to turn its triage on, or both")
SWITCHES_USAGE = ("propose switches takes merging <binding> to turn \"Merging after approval\" on for that "
                  "repository, triage <binding> to turn its triage on, or both; the triager and the merger are "
                  "switched per repository (no gateway-wide switch)")
#: The deletions: their yes must name what goes (decision O4).
DELETIONS = ("hard-stop", "remove")
#: A proposal is run within this many seconds, or it is ``proposal_expired``.
MAX_AGE_SECS = 30 * 60
#: A plan with more changing lines than this is ``plan_too_long``: a person cannot read it in a chat.
MAX_PLAN_LINES = 40
#: The plan row's ``meta.kind`` in the chat's record.
PLAN_KIND = "ee-door-plan"
#: The last line of every plan this step writes.
SAY_YES = "Say yes to go on."
#: The kinds of plan line ``apply`` refuses to create or change (section 5): an account (a
#: credential, the person's own logins), a key's place (the secrets folder) and a code host
#: entry. Those are made by the person on the Setup page.
PERSONS_KINDS = frozenset({"credential", "own_logins", "secret_dir", "forge"})
#: #582: the fields of a binding that is already here that name accounts: ``roles`` (the
#: triager's, the merger's, automation's) and ``crews`` (which account each crew acts as). A
#: plan that changes them is ``accounts_are_the_persons`` too. A new crew's own account
#: (``account: new``) is made by apply itself, as the page's "Add a crew" makes it.
PERSONS_BINDING_FIELDS = frozenset({"roles", "crews"})
#: Rows of the chat's record that are messages: what "right after the plan" counts.
MESSAGE_ROLES = ("user", "assistant", "nudge", "subagent", "inject")
#: Rows that open a turn, as the core finds a turn's opener (``turn_entry``).
OPENER_ROLES = ("user", "nudge", "subagent", "inject")
#: The most lines of the file's values a plan shows; a longer file is ``plan_too_long``.
MAX_VALUE_LINES = 200
#: Sections of a binding file never shown in a chat: a bundle's secret values.
HIDDEN_SECTIONS = ("secrets",)
#: How long a call waits for the gateway's loop (the plan's row, Stop, Resume).
LOOP_SECS = 60.0
#: How often the gateway looks whether the proposing chat's turn is over (#453).
POLL_SECS = 0.5
#: The ops of an apply's plan row that change something; every other row stays as it is (#537).
CHANGING_OPS = ("create", "update", "delete", "error")
#: How the plan's first line names a kind of row, in plain words (#537); a kind not here keeps its name.
KIND_WORDS = {"binding": "repository", "repo": "repository", "crew": "crew", "step": "step",
              "tracker": "tracker", "settings": "settings", "credential": "credential", "forge": "code host",
              "gateway": "gateway setting", "own_logins": "own logins", "shims": "shims", "config": "config",
              "secret_dir": "secrets folder"}
#: The fold under the changing rows: the whole plan and the file's values (#537).
FOLD_SUMMARY = "The whole plan, and the values from the file"
#: What ``propose`` answers: the agent's turn ends with a short reply, and the plan comes after it.
PROPOSE_NEXT = ("the gateway writes this plan into the chat once your turn is over: end the turn now with one "
                "short closing reply (for example \"The gateway's plan follows below; answer yes or no.\"), "
                "then wait for the person's answer")

_lock = threading.Lock()
_proposals: dict[str, dict[str, Any]] = {}
#: The gateway's event loop, kept by ``ee_door.start``: the chat's record and Stop live there.
_loop: asyncio.AbstractEventLoop | None = None


class YesError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


# ------------------------------------------------------------------ the command line


def parse_propose(rest: list[str], cwd: str) -> dict[str, Any]:
    """The request of ``ee-gateway propose <op> ...`` (*rest* is what follows ``propose``);
    ``ValueError`` with the reason for anything else."""
    import os

    if not rest or rest[0] not in OPS:
        raise ValueError(f"propose takes one of: {', '.join(OPS)}")
    op, args = rest[0], rest[1:]
    if op == "remove":
        if len(args) != 1 or not BINDING_ID.fullmatch(args[0]):
            raise ValueError("propose remove takes the binding's id, as ee-gateway export names it")
        return {"verb": "propose", "op": "remove", "binding": args[0]}
    if op in ("stop", "resume", "hard-stop", "handover"):
        # #769: `handover` takes no number: the design is the one whose linked chat asks.
        if args:
            raise ValueError(f"propose {op} takes nothing more")
        return {"verb": "propose", "op": op}
    if op == "apply":
        # #552: `merging <binding>` after the file turns that repository's "Merging after
        # approval" on in the same plan, after the file is applied: one yes for go-live.
        # #568: `triage <binding>` its "Triages here" the same way.
        if not args or len(args) % 2 == 0 or len(args) > 5 or args[0].startswith("-"):
            raise ValueError(APPLY_USAGE)
        doc = {"verb": "propose", "op": "apply", "file": os.path.abspath(os.path.join(cwd, args[0]))}
        for name, value in zip(args[1::2], args[2::2]):
            if name not in ("merging", "triage") or name in doc or not BINDING_ID.fullmatch(value):
                raise ValueError(APPLY_USAGE)
            doc[name] = value
        return doc
    if not args or len(args) % 2 or len(args) > 4:
        raise ValueError(SWITCHES_USAGE)
    doc: dict[str, Any] = {"verb": "propose", "op": "switches"}
    for name, value in zip(args[::2], args[1::2]):
        if name not in ("merging", "triage") or name in doc or not BINDING_ID.fullmatch(value):
            raise ValueError(SWITCHES_USAGE)
        doc[name] = value
    return doc


# ------------------------------------------------------------------ the gateway's loop


def _on_loop(fn: Callable[[], Any]) -> Any:
    """``fn()`` on the gateway's loop, from the door's worker thread; its result.

    *fn* returns a value or an awaitable. With no loop kept (a test that calls the door
    straight), *fn* runs here and an awaitable is run to its end."""
    loop = _loop
    if loop is None or loop.is_closed():
        out = fn()
        return asyncio.run(out) if asyncio.iscoroutine(out) else out

    async def call() -> Any:
        out = fn()
        return await out if asyncio.iscoroutine(out) else out

    return asyncio.run_coroutine_threadsafe(call(), loop).result(timeout=LOOP_SECS)


def _state() -> Any:
    from . import ee_owner_cmd

    return ee_owner_cmd._gateway_state()


def _slot(key: str) -> Any:
    state = _state()
    get = getattr(state, "get_slot", None)
    if callable(get):
        return get(key)
    slots = getattr(state, "_slots", None)
    return slots.get(key) if isinstance(slots, dict) else None


def _app() -> Any:
    from . import ee_design

    return ee_design._app


# ------------------------------------------------------------------ the plans


def read_file(file: Any) -> tuple[Any, str | None]:
    """The binding file, read once at ``propose`` (``ee_config.read_config_file``): what the
    person says yes to, and what ``run`` applies. A later edit of the file changes nothing."""
    import os

    from . import ee_config

    if not isinstance(file, str) or not os.path.isabs(file):
        raise YesError(400, "bad_request", "propose apply takes the binding file's absolute path")
    return ee_config.read_config_file(file)


def _apply_plan(source: tuple[Any, str | None]) -> tuple[dict[str, Any], list[str]]:
    """``(the plan, its lines)`` of applying the read file *source*; ``accounts_are_the_persons``
    or ``plan_too_long`` (section 5, "What apply takes")."""
    from . import ee_config

    result, _post = ee_config.plan_or_apply({}, write=False, source=copy.deepcopy(source))
    changing = [c for c in result.get("changes") or [] if c.get("op") in ("create", "update")]
    from . import ee_accounts
    from . import ee_setup_routes as setup

    used = set(ee_accounts._uses(setup._load()))
    # Two new crews of one plan that name the same account would share one identity too.
    named = [c.get("credential") for c in changing if c.get("kind") == "crew" and c.get("op") == "create"
             and c.get("credential")]
    used |= {ref for ref in named if named.count(ref) > 1}
    # #582: a new crew names an account another part of the factory already uses (the merger's,
    # the triager's, another crew's): the account would move to it, which is the person's.
    theirs = [c for c in changing if c.get("kind") in PERSONS_KINDS
              or (c.get("kind") == "binding" and c.get("op") == "update"
                  and PERSONS_BINDING_FIELDS & set(c.get("fields") or ()))
              or (c.get("kind") == "crew" and c.get("op") == "create" and c.get("credential") in used)]
    if theirs:
        names = ", ".join(f"{c.get('op')} {c.get('kind')} {c.get('id')}"
                          + (f" ({', '.join(sorted(PERSONS_BINDING_FIELDS & set(c.get('fields') or ())))})"
                             if c.get("kind") == "binding" else "")
                          + (f" (account {c.get('credential')}, already in use)" if c.get("kind") == "crew" else "")
                          for c in theirs[:10])
        raise YesError(409, "accounts_are_the_persons", f"the plan would {names}: the operator's, automation's, the "
                       "triager's and the merger's accounts, keys and code host entries are the person's, on the "
                       "Setup page; the door applies bindings and crews, and makes a new crew's own account")
    if len(changing) > MAX_PLAN_LINES:
        raise YesError(409, "plan_too_long", f"the plan changes {len(changing)} things, more than {MAX_PLAN_LINES} "
                       "a person can read in a chat: apply a smaller file")
    return result, ee_config.render_text(result).rstrip("\n").splitlines()


def values_shown(doc: Any) -> list[str]:
    """The file's values as the plan shows them (#293 review): every value ``run`` would
    apply (a step's command line, a tracker's address, which credential a crew uses), as
    YAML, without a bundle's secret values. The person says yes to these, not to field
    names; the digest holds the same file, so what runs is what was shown."""
    import yaml

    shown = {k: v for k, v in doc.items() if k not in HIDDEN_SECTIONS} if isinstance(doc, dict) else doc
    text = yaml.safe_dump(shown, sort_keys=False, allow_unicode=True, default_flow_style=False, width=100)
    lines = text.rstrip("\n").splitlines()
    if len(lines) > MAX_VALUE_LINES:
        raise YesError(409, "plan_too_long", f"the binding file is {len(lines)} lines as the plan would show it, "
                       f"more than {MAX_VALUE_LINES} a person can read in a chat: apply a smaller file")
    return lines


def _switches_now() -> dict[str, Any]:
    from . import ee_gateway

    return {"stopped": bool(ee_gateway.state().get("stopped"))}


def _triage_now(bid: str) -> bool:
    """Whether triage is switched on for binding *bid* here (its "Triages here"); 404 as
    :func:`_merging_now` for a binding that is not here."""
    from . import ee_gateway
    from . import ee_setup_routes as setup

    entry = (setup._load().get("bindings") or {}).get(bid)
    if not isinstance(entry, dict):
        raise YesError(404, "binding_not_found", f"no binding {bid} on this gateway: ee-gateway export names them")
    return not ee_gateway.binding_switched_off(entry, "triager_off")


def _merging_now(bid: str) -> tuple[str, bool, dict[str, str]]:
    """``(the repository's path, whether it merges now, the repository's identity)`` of binding
    *bid*, as the repository's page reads its "Merging after approval"; 404 for a binding that is
    not here. The identity (the forge's id, kind and host, and the project) goes into the digest:
    a binding replaced under the same id after the plan is ``plan_changed`` (review of fe886d95)."""
    from . import ee_repo_state
    from . import ee_setup_routes as setup

    roles = setup._load()
    entry = (roles.get("bindings") or {}).get(bid)
    if not isinstance(entry, dict):
        raise YesError(404, "binding_not_found", f"no binding {bid} on this gateway: ee-gateway export names them")
    forge = (roles.get("forges") or {}).get(entry.get("forge")) or {}
    forge = forge if isinstance(forge, dict) else {}
    ident = {"forge": str(entry.get("forge") or ""), "kind": str(forge.get("kind") or ""),
             "host": str(forge.get("host") or ""), "project": str(entry.get("project") or "")}
    return (str(entry.get("project") or bid), ee_repo_state.merging_on(roles, ee_repo_state._steps(), bid),
            ident)


def work_out(doc: dict[str, Any], source: tuple[Any, str | None] | None = None
             ) -> tuple[dict[str, Any], list[str], str, str, tuple[Any, str | None] | None]:
    """``(the operation, the plan's lines, the chat's message of it, its digest, the read file)``
    of a proposal, from the gateway's state as it is now. Worked out again at ``run`` from the
    same read file: another digest is ``plan_changed``. An apply's digest holds the file's whole
    content and every line of the plan with what it changes, so the yes is bound to those values.
    The lines are what ``propose`` answers the agent; the message is what the gateway writes
    into the chat, from the same plan (#537)."""
    op = doc.get("op")
    if op == "apply":
        source = source if source is not None else read_file(doc.get("file"))
        result, lines = _apply_plan(source)
        what = {"op": "apply", "file": doc["file"]}
        state: Any = {"file": source[0], "dir": source[1],
                      "changes": [{k: c.get(k) for k in ("op", "kind", "id", "fields", "detail", "error")}
                                  for c in result.get("changes") or []]}
        values = values_shown(source[0])
        body = [f"Apply {doc['file']} on this gateway:", *(f"  {ln}" for ln in lines),
                "With these values from the file (as they are applied):",
                *(f"  {ln}" for ln in values)]
        also = ""
        merging = doc.get("merging") or ""
        if merging:
            if not isinstance(merging, str) or not BINDING_ID.fullmatch(merging):
                raise YesError(400, "bad_request", APPLY_USAGE)
            project, on, ident = _merging_now(merging)
            what["merging"] = merging
            state = {**state, "merging": on, "repository": ident}
            also = (f"then turns merging after approval on for {_code(project)} "
                    "(the merger merges an approved merge request)")
            # #552: one line of its own, so the yes covers the repository's switch too.
            body.append(f"Then: merging after approval on {project}: {'on' if on else 'off'} -> on "
                        "(the merger merges an approved merge request)")
        triage = doc.get("triage") or ""
        if triage:
            if not isinstance(triage, str) or not BINDING_ID.fullmatch(triage):
                raise YesError(400, "bad_request", APPLY_USAGE)
            project, _on, ident = _merging_now(triage)
            on = _triage_now(triage)
            what["triage"] = triage
            state = {**state, "triage": on, "triage_repository": ident}
            then = (f"turns triage on for {_code(project)} (the triager sets the tier of a new issue)")
            also = f"{also}, and {then}" if also else f"then {then}"
            body.append(f"Then: triage on {project}: {'on' if on else 'off'} -> on "
                        "(the triager sets the tier of a new issue)")
        shown = (lines, list(result.get("changes") or []), values, also)
    elif op == "switches":
        merging = doc.get("merging") or ""
        triage = doc.get("triage") or ""
        if set(doc) - {"verb", "op", "merging", "triage"} or not (merging or triage) \
                or any(not isinstance(v, str) or (v and not BINDING_ID.fullmatch(v)) for v in (merging, triage)):
            raise YesError(400, "bad_request", SWITCHES_USAGE)
        what = {"op": "switches"}
        state = {}
        word = {True: "on", False: "off"}
        body = ["Turn on, for one repository on this gateway:"]
        if merging:
            project, on, ident = _merging_now(merging)
            what["merging"] = merging
            state.update(merging=on, repository=ident)
            # #461: one line, so the yes covers the repository's switch.
            body.append(f"  merging after approval on {project}: {word[on]} -> on "
                        "(the merger merges an approved merge request)")
        if triage:
            project, _on, ident = _merging_now(triage)
            on = _triage_now(triage)
            what["triage"] = triage
            state.update(triage=on, triage_repository=ident)
            body.append(f"  triage on {project}: {word[on]} -> on (the triager sets the tier of a new issue)")
    elif op in ("stop", "resume"):
        now = _switches_now()
        what, state = {"op": op}, now
        body = (["Stop the factory on this gateway: no crew takes new work, and the turns that run finish."]
                if op == "stop" else ["Resume the factory on this gateway: the crews take work again."])
        body.append(f"  now: {'stopped' if now['stopped'] else 'running'}")
    elif op == "hard-stop":
        now = _switches_now()
        from . import core_compat

        what, state = {"op": op}, now
        body = ["Hard stop the factory on this gateway: no crew takes new work, and what is running now goes:",
                "  the crew turns that run are ended, and the steps that run are stopped;",
                f"  now: {'stopped' if now['stopped'] else 'running'}"]
        if not core_compat.has_stop_slot_turn():
            body.append("  this Kiro Crew cannot end a running turn: it is a plain Stop here")
    elif op == "remove":
        what, state, body = _remove_plan(doc.get("binding"))
    elif op == "handover":
        what, state, body = _handover_plan(doc.get("chat"))
    else:
        raise YesError(400, "bad_request", f"propose takes one of: {', '.join(OPS)}")
    digest = hashlib.sha256(json.dumps({"what": what, "state": state}, sort_keys=True,
                                       default=str).encode("utf-8")).hexdigest()
    lines = [*body, say_line(what)]
    _refuse_hidden(lines, what.get("file"))
    text = apply_text(what["file"], *shown[:3], lines[-1], also=shown[3]) if op == "apply" else plan_text(lines)
    return what, lines, text, digest, source


def _refuse_hidden(lines: list[str], file: Any) -> None:
    """A plan whose text holds a hidden character (a bidirectional or zero-width control,
    ``ee_owner_cmd.hidden_char``) is refused: a browser could show the person other text than
    what ``run`` applies. So is a file path with a line break (#293 review)."""
    from . import ee_owner_cmd

    if isinstance(file, str) and ("\n" in file or "\r" in file):
        raise YesError(400, "hidden_text", "the binding file's path holds a line break: the plan could not show it "
                       "as it is")
    for line in lines:
        bad = next((c for c in line if ee_owner_cmd.hidden_char(c) is not None), None)
        if bad is not None:
            raise YesError(400, "hidden_text", f"the plan would hold the hidden character {ee_owner_cmd.hidden_char(bad)}"
                           ": a chat could show it as other text; remove it from the file")


def name_of(what: dict[str, Any]) -> str:
    """What a deletion's yes must name (decision O4), or "" for an operation that deletes nothing."""
    if what.get("op") == "hard-stop":
        return "hard stop"
    if what.get("op") == "remove":
        return str(what.get("binding") or "")
    return ""


def say_line(what: dict[str, Any]) -> str:
    """The plan's last line: what to answer."""
    name = name_of(what)
    if not name:
        return SAY_YES
    return f"To go on, say yes and name it: {'hard stop' if what['op'] == 'hard-stop' else 'remove ' + name}."


def _fenced(lines: list[str], info: str = "text") -> list[str]:
    """*lines* as one fenced code block of the chat's markdown, its fence longer than any run of
    backticks inside, so no line of the plan can close it early."""
    longest = max((len(run) for ln in lines for run in re.findall(r"`+", ln)), default=0)
    fence = "`" * max(3, longest + 1)
    return [f"{fence}{info}", *lines, fence]


def _code(text: Any) -> str:
    """*text* as an inline code span, its fence longer than any run of backticks inside: a name
    from the binding file is shown as it is and never read as the chat's markdown or HTML."""
    text = str(text)
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * (longest + 1)
    pad = " " if text.startswith("`") or text.endswith("`") else ""
    return f"{fence}{pad}{text}{pad}{fence}"


def change_clause(change: dict[str, Any]) -> str:
    """One changing row of an apply's plan in plain words (#537): "adds the crew `calc/Lyra`"."""
    word = KIND_WORDS.get(str(change.get("kind")), str(change.get("kind")))
    what = f"the {word} {_code(change.get('id'))}"
    op = change.get("op")
    if op == "create":
        return f"adds {what}"
    if op == "delete":
        return f"removes {what}"
    if op == "update":
        fields = ", ".join(str(f) for f in change.get("fields") or [])
        return f"changes {fields} of {what}" if fields else f"changes {what}"
    planned = change.get("planned") or "change"
    return f"cannot {planned} {what} ({_code(change.get('error'))})"


def plain_line(file: str, changes: list[dict[str, Any]], also: str = "") -> str:
    """The first line of an apply's plan (#537): what will change, one clause per change;
    *also* (#552) is what the run does after the file, as one more clause."""
    clauses = [change_clause(c) for c in changes if c.get("op") in CHANGING_OPS]
    if also:
        clauses.append(also)
    if not clauses:
        return f"Apply {_code(file)} on this gateway: nothing changes."
    said = clauses[0] if len(clauses) == 1 else ", ".join(clauses[:-1]) + " and " + clauses[-1]
    return f"Apply {_code(file)} on this gateway: it {said}."


def apply_text(file: str, rows: list[str], changes: list[dict[str, Any]], values: list[str], say: str,
               also: str = "") -> str:
    """The chat message of an apply's plan (#537). *rows* is the table ``ee-config`` prints
    (``ee_config.render_text``: a header, one row per change in order, the warnings, then the
    notes and the counts), *changes* the plan's changes, *values* the file's values as shown.
    First the plain line, then the rows that change something in a code block, then one line
    that counts the rest, then the whole plan and the values folded, then what to answer."""
    header, per_change = rows[:1], rows[1:1 + len(changes)]
    warnings = [r for r in rows[1 + len(changes):] if r.startswith("warning")]
    changing = [r for r, c in zip(per_change, changes) if c.get("op") in CHANGING_OPS] + warnings
    rest = len(changes) - sum(1 for c in changes if c.get("op") in CHANGING_OPS)
    out = [plain_line(file, changes, also), ""]
    if changing:
        out += [*_fenced(header + changing), ""]
    if rest:
        out += [f"{rest} other {'entry stays' if rest == 1 else 'entries stay'} as {'it is' if rest == 1 else 'they are'}.",
                ""]
    out += [f"<details><summary>{FOLD_SUMMARY}</summary>", "", *_fenced(rows), "",
            "With these values from the file (as they are applied):", "", *_fenced(values, "yaml"), "",
            "</details>", "", say]
    return "\n".join(out)


def plan_text(lines: list[str]) -> str:
    """The chat message of a plan that is not an apply (#537): its first line, its indented
    lines as one code block (the chat's markdown would join them into one paragraph), and
    what to answer last."""
    first, body, say = lines[0], lines[1:-1], lines[-1]
    return "\n".join([first, "", *(_fenced(body) + [""] if body else []), say])


def names_it(text: str, name: str) -> bool:
    """Whether the person's message *text* holds *name* as words of its own, in any case;
    for ``hard stop`` also ``hard-stop``. The one check on the wording (decision O4). A dot
    between name characters joins them (``tipsplit.v2`` is not ``tipsplit``); a dot that ends
    the sentence does not."""
    words = r"[\s-]+".join(re.escape(w) for w in name.split())
    return re.search(rf"(?<![\w-])(?<![\w-]\.){words}(?![\w-]|\.[\w-])", text or "", re.IGNORECASE) is not None


def _remove_plan(bid: Any) -> tuple[dict[str, Any], Any, list[str]]:
    """``(the operation, its state, the plan's lines)`` of removing binding *bid*: what goes,
    as ``ee_remove.remove_binding`` will do it (its claims, its crews, its steps, the binding
    and its connection, the accounts only it uses). Refused while the factory runs here."""
    from . import crew_store, ee_config, ee_gateway, ee_remove, ee_steps, store
    from . import ee_setup_routes as setup

    if not isinstance(bid, str) or not bid:
        raise YesError(400, "bad_request", "propose remove takes the binding's id")
    roles = setup._load()
    binding = roles["bindings"].get(bid)
    if binding is None:
        raise YesError(404, "binding_not_found", f"this gateway has no binding {bid}")
    if not ee_gateway.stopped():
        raise YesError(409, "gateway_not_stopped", "the factory runs on this gateway: propose stop (or hard-stop) "
                       "first, and remove once it is stopped")
    forge = roles["forges"].get(binding.get("forge")) or {}
    key = setup._repo_key(forge, str(binding.get("project") or ""))
    root = store.provider_root(root=None, provider=key.provider, host=key.host)
    from . import redmine_tracker

    if redmine_tracker.binding_for(key.host, key.owner, key.repo):
        # As remove_binding refuses it: its crews' claims are in Redmine, which this removal does not release.
        raise YesError(409, "tracker_not_supported", "this repository's issues are in Redmine; removing it is not "
                       "supported yet, because its crews' claims there would stay live")
    crews = []
    for cid in sorted(binding.get("crews") or {}):
        crew = crew_store.read_crew(key.owner, key.repo, cid, root) or {}
        if crew and not crew.get("retired_at"):
            crews.append({"id": cid, "name": str(crew.get("name") or "")})
    try:
        steps = sorted(ee_steps.load_steps().get(bid) or {})
    except ee_steps.StepError as exc:
        raise YesError(409, "steps_unreadable", f"the steps file cannot be read: {exc.message}") from None
    own = ee_config.human_refs(roles)[0]
    accounts = [r for r in ee_remove._accounts_of(roles, bid) if r not in own]
    project = f"{key.host}/{key.owner}/{key.repo}"
    body = [f"Remove the repository {project} (binding {bid}) from this gateway. What goes:",
            "  each claim its crews hold is released (the label comes off, the claim comment says it was handed back);",
            *(f"  the crew {c['name'] or c['id']} ({c['id']}) is retired" for c in crews),
            *(f"  the step {s} is deleted" for s in steps),
            f"  the binding {bid} and the repository's connection go",
            *(f"  the account {r}, which only this repository uses, is removed (a token the app made is revoked on "
              "the code host; one that cannot be removed is kept and listed in the answer)" for r in accounts),
            "  your own token stays; nothing on the code host but those tokens and the claims is changed"]
    state = {"binding": binding, "crews": crews, "steps": steps, "accounts": accounts, "project": project}
    return {"op": "remove", "binding": bid}, state, body


def _handover_plan(chat: Any) -> tuple[dict[str, Any], Any, list[str]]:
    """``(the operation, its state, the plan's lines)`` of handing over the design whose linked
    chat is *chat* (#769): what the issue's page shows before its button. The state holds the
    proposal's digest and what is still missing, so a design pushed or proposed again after the
    plan, or a hand-over that moved on, is ``plan_changed``."""
    from . import ee_design

    try:
        plan = ee_design.handover_plan(chat)
    except ee_design.DesignError as exc:
        raise YesError(exc.status, exc.code, exc.message) from None
    parts = plan["parts"]
    missing = [p["n"] for p in parts if not p["done"]]
    resuming = plan["state"] == "handing_over"
    first = (f"Hand over the design of #{plan['number']} ({plan['project']}) to the factory" +
             (", continuing the hand-over that stopped part way" if resuming else "") + ":")
    tier = plan["tier"] or "(the repository's part tier)"
    body = [first,
            f"  design file: {plan['design_path']}",
            f"  feature branch: {plan['branch']}",
            f"  commit: {plan['head']}",
            f"  {len(parts)} steps; each becomes an issue with the tier {tier}, and the crews build them in this order:"]
    for p in parts:
        after = p["after"]
        order = ("" if after is None else
                 "; starts at once" if not after else f"; after {', '.join(str(a) for a in after)}")
        done = "; its issue is already there" if p["done"] else ""
        body.append(f"    {p['n']}. {p['title']}{order}{done}")
    if resuming:
        body.append(f"  still missing: steps {', '.join(map(str, missing))}" if missing
                    else "  still missing: the order and the note on the issue")
    body.append(f"  then the hand-over note on #{plan['number']}; this chat's design grant ends")
    what = {"op": "handover", "chat": chat}
    state = {"binding": plan["binding"], "number": plan["number"], "head": plan["head"], "digest": plan["digest"],
             "state": plan["state"], "missing": missing}
    return what, state, body


# ------------------------------------------------------------------ propose


def _turn_over(slot: Any) -> bool:
    """No turn runs in *slot* and none is queued behind it (the core's ``running`` and
    ``queue_depth``)."""
    return not bool(getattr(slot, "running")) and not int(getattr(slot, "queue_depth") or 0)


def _readable(slot: Any) -> None:
    """``yes_unreadable`` for a core whose chat does not say whether a turn runs: the plan
    could not wait for the turn's end, and nothing is proposed."""
    if not (hasattr(slot, "running") and hasattr(slot, "queue_depth")):
        raise YesError(409, "yes_unreadable", "this Kiro Crew does not say whether the chat's turn is over, so the "
                       "gateway cannot write its plan after it: nothing is proposed")


def _current(key: str, rec: dict[str, Any], now: float) -> bool:
    with _lock:
        live = _proposals.get(key) is rec and not rec.get("used")
    return live and now - float(rec["at"]) <= MAX_AGE_SECS


def plan_tick(key: str, now: float | None = None) -> bool:
    """On the gateway's loop: write the plan of chat *key*'s waiting proposal once the chat
    has no turn running and none queued. True when nothing is left to wait for (written,
    replaced, used, expired or the chat gone)."""
    now = time.time() if now is None else now
    with _lock:
        rec = _proposals.get(key)
    if rec is None or rec.get("plan_mid") or not _current(key, rec, now):
        return True
    slot = _slot(key)
    if slot is None:
        return True
    if not _turn_over(slot):
        return False
    row = slot.append("assistant", rec.get("text") or "\n".join(rec["lines"]), "msg msg-a",
                      meta={"kind": PLAN_KIND, "proposal": rec["id"]})
    push = getattr(_state(), "push_slots_update", None)
    if callable(push):
        push()
    meta = row.get("meta") if isinstance(row, dict) else None
    rec["plan_mid"] = str((meta or {}).get("mid") or "") or "?"
    return True


def _plan_writer(key: str, loop: asyncio.AbstractEventLoop, done: Callable[[], Any] | None = None) -> None:
    """On *loop*: one :func:`plan_tick` of chat *key*, and the next one :data:`POLL_SECS` later
    until the plan is written or nothing is left to wait for; then *done*."""
    try:
        finished = plan_tick(key)
    except Exception:
        finished = True
    if not finished:
        loop.call_later(POLL_SECS, _plan_writer, key, loop, done)
    elif done is not None:
        done()


def _start_writer(key: str) -> None:
    """On the gateway's loop, a task that writes the plan; with no loop kept (a test that calls
    the door straight) one :func:`plan_tick` now, and the test ticks again itself."""
    loop = _loop
    if loop is None or loop.is_closed():
        plan_tick(key)
        return

    loop.call_soon_threadsafe(_plan_writer, key, loop)


def propose(key: str, doc: dict[str, Any], now: float | None = None) -> dict[str, Any]:
    """Keep the proposal of chat *key* (replacing the one it had); its plan is written into the
    chat once the turn is over (#453)."""
    if doc.get("op") == "handover":
        doc = {**doc, "chat": key}  # #769: the design is the asking chat's, named from the kernel
    what, lines, text, digest, source = work_out(doc)
    slot = _slot(key)
    if slot is None:
        raise YesError(409, "not_a_chat", "the chat that proposed is gone")
    _readable(slot)
    pid = secrets.token_hex(6)
    rec = {"id": pid, "chat": key, "what": what, "digest": digest, "at": time.time() if now is None else now,
           "plan_mid": "", "source": source, "lines": lines, "text": text}
    with _lock:
        _proposals[key] = rec
    _start_writer(key)
    return {"proposal": pid, "op": what["op"], "plan": lines, "next": PROPOSE_NEXT}


# ------------------------------------------------------------------ run


def _row_id(row: Any) -> str:
    meta = row.get("meta") if isinstance(row, dict) else None
    return str((meta or {}).get("mid") or "")


def _yes_row(slot: Any, rec: dict[str, Any]) -> dict[str, Any]:
    """The person's message right after the plan of *rec*, which opened the running turn;
    ``yes_not_next`` otherwise (check 4)."""
    rows = list(getattr(slot, "messages", None) or [])
    at = next((i for i, r in enumerate(rows) if isinstance(r, dict)
               and ((r.get("meta") or {}).get("kind") == PLAN_KIND and (r.get("meta") or {}).get("proposal") == rec["id"])),
              None)
    if at is None:
        raise YesError(409, "yes_not_next", "the gateway's plan is not in this chat's record any more: propose again")
    after = [r for r in rows[at + 1:] if isinstance(r, dict) and r.get("role") in MESSAGE_ROLES]
    if not after:
        raise YesError(409, "yes_not_next", "no message came after the gateway's plan: the person answers first, "
                       "in the next turn")
    nxt = after[0]
    if nxt.get("role") != "user":
        raise YesError(409, "yes_not_next", "the message right after the gateway's plan is not the person's: "
                       "propose again, and end the turn after the plan")
    opener = next((r for r in reversed(rows) if isinstance(r, dict) and r.get("role") in OPENER_ROLES), None)
    if opener is not nxt:
        raise YesError(409, "yes_not_next", "the person's message after the plan did not open this turn: "
                       "propose again")
    return nxt


def _person_check(slot: Any) -> None:
    """Check 3: the core's owner mark for the running turn."""
    if not hasattr(slot, "_turn_owner_sent"):
        raise YesError(409, "yes_unreadable", "this Kiro Crew does not say whether the person sent the running turn; "
                       "nothing runs")
    if getattr(slot, "_turn_owner_sent", False) is not True:
        raise YesError(403, "not_the_person", "the running turn was not opened by the person's own message in this "
                       "chat (a loop's wake, a scheduled job, another session or a channel): nothing runs")
    if bool(getattr(slot, "_lineage_minted", False)) or str(getattr(slot, "_created_by", "") or ""):
        raise YesError(403, "not_the_person", "this chat was opened by automation, not by the person")


def checked(key: str, now: float | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """``(the proposal, the person's yes row)`` of chat *key* after checks 2 to 6."""
    now = time.time() if now is None else now
    with _lock:
        rec = _proposals.get(key)
    if rec is None or rec.get("used"):
        raise YesError(409, "no_proposal", "this chat has no proposal waiting: propose first")
    if now - float(rec["at"]) > MAX_AGE_SECS:
        with _lock:
            if _proposals.get(key) is rec:
                _proposals.pop(key, None)
        raise YesError(409, "proposal_expired", f"the proposal is more than {MAX_AGE_SECS // 60} minutes old: "
                       "propose again")
    if not rec.get("plan_mid"):
        raise YesError(409, "yes_not_next", "the gateway's plan is not in the chat yet: it is written once the turn "
                       "that proposed is over, and the person answers it after it shows")
    slot = _slot(key)
    if slot is None:
        raise YesError(409, "not_a_chat", "the chat that proposed is gone")
    _person_check(slot)
    yes = _yes_row(slot, rec)
    name = name_of(rec["what"])
    if name and not names_it(str(yes.get("content") or ""), name):
        raise YesError(409, "name_missing", f"a deletion's yes names what goes, and a plain yes deletes nothing: "
                       "propose again, and the person answers the new plan with "
                       f"{'yes, hard stop' if name == 'hard stop' else 'yes, remove ' + name}")
    if rec["what"]["op"] == "apply" and read_file(rec["what"]["file"]) != rec.get("source"):
        # The file was edited after the plan: the person said yes to the copy read then.
        raise YesError(409, "plan_changed", "the binding file changed after the person saw the plan: propose again")
    _what, _lines, _text, digest, _source = work_out(rec["what"], rec.get("source"))
    if digest != rec["digest"]:
        raise YesError(409, "plan_changed", "what the plan would do is no longer what the person saw: propose again")
    return rec, yes


def _do(key: str, rec: dict[str, Any]) -> dict[str, Any]:
    """The operation, with the functions the setup routes call; an apply applies the file
    as it was read at ``propose``."""
    from . import ee_gateway

    what = rec["what"]
    op = what["op"]
    if op == "apply":
        from . import ee_config

        app = _app()
        result, actions = ee_config.plan_or_apply({}, write=True, source=copy.deepcopy(rec["source"]),
                                                  revoke=ee_config.revoker(app, _on_loop))
        if actions and app is not None:
            import types

            _on_loop(lambda: ee_config._post_actions(types.SimpleNamespace(app=app), actions))
        out = {"applied": bool(result.get("applied")), "counts": result.get("counts") or {},
               "text": ee_config.render_text(result)}
        merging = what.get("merging")
        if merging and out["applied"]:
            from . import ee_repo_state, watch
            from .ee_setup_routes import SetupError

            # #552: after the file, which may name the people and the merger account the
            # repository's page checks: those checks refuse with their own code, and the
            # applied file stays applied (the answer says so).
            try:
                out["merging"] = bool(ee_repo_state.set_merger(merging, {"enabled": True}).get("enabled"))
            except SetupError as exc:
                raise SetupError(exc.status, exc.code, "the file is applied; merging after approval stays off: "
                                 f"{exc.message}", {**exc.extra, "applied": True}) from None
            _on_loop(lambda: watch.request_pass(resume=True))
        triage = what.get("triage")
        if triage and out["applied"]:
            from . import ee_role_rows, watch
            from .ee_setup_routes import SetupError

            # #568: with the row's own check (a triager account of its own here).
            try:
                out["triage"] = bool(ee_role_rows.set_triager(triage, {"enabled": True}).get("enabled"))
            except SetupError as exc:
                raise SetupError(exc.status, exc.code, "the file is applied; triage stays off: "
                                 f"{exc.message}", {**exc.extra, "applied": True}) from None
            _on_loop(lambda: watch.request_pass(resume=True))
        return out
    if op == "switches":
        merging, triage = what.get("merging"), what.get("triage")
        done: dict[str, Any] = {}
        if merging:
            from . import ee_repo_state

            # #461: with the checks of the repository's page (people named, a merger account
            # of its own): a refusal stops the run before the triage switch moved.
            done["merging"] = bool(ee_repo_state.set_merger(merging, {"enabled": True}).get("enabled"))
        if triage:
            from . import ee_role_rows

            # #568: with the row's own check (a triager account of its own here).
            done["triage"] = bool(ee_role_rows.set_triager(triage, {"enabled": True}).get("enabled"))
        from . import watch

        # On the gateway's loop, as the route asks for it (#239): the watcher lives there.
        _on_loop(lambda: watch.request_pass(resume=True))
        return done
    if op == "handover":
        from . import ee_design
        from .ee_setup_routes import SetupError

        # #769: with the button's own function, as the person; the plan is the state seen at propose.
        _what, state, _body = _handover_plan(what["chat"])
        try:
            return ee_design.handover_from_chat(what["chat"], state)
        except ee_design.DesignError as exc:
            raise SetupError(exc.status, exc.code, exc.message) from None
    if op == "remove":
        from . import ee_remove
        from .ee_setup_routes import SetupError

        # As the route: nothing may still be finishing after Stop (read on the gateway's loop).
        n = _on_loop(lambda: ee_gateway.finishing(_state()))
        if n:
            raise SetupError(409, "gateway_finishing", f"{n} crew turn(s) or step(s) are still finishing after Stop: "
                             "wait for them, or hard-stop first, then remove", {"finishing": n})
        return ee_remove.remove_binding(what["binding"], {"confirm": what["binding"]})
    who = f"chat:{key}"[:ee_gateway.STOPPED_BY_MAX]
    if op == "stop":
        _on_loop(lambda: ee_gateway.stop(_state(), who))
    elif op == "hard-stop":
        done = _on_loop(lambda: ee_gateway.stop(_state(), who, hard=True)) or {}
        return {"stopped": _switches_now()["stopped"], "hard_done": bool(done.get("hard_done"))}
    else:
        _on_loop(lambda: ee_gateway.resume(_app(), who))
    return {"stopped": _switches_now()["stopped"]}


def run(key: str, now: float | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run chat *key*'s proposal after the checks: ``(its audit fields, the answer)``."""
    rec, yes = checked(key, now)
    with _lock:
        if _proposals.get(key) is not rec or rec.get("used"):
            raise YesError(409, "no_proposal", "this chat has no proposal waiting: propose first")
        rec["used"] = True
        _proposals.pop(key, None)
    fields = {"op": rec["what"]["op"], "proposal": rec["id"], "digest": rec["digest"],
              "yes": str(yes.get("content") or ""), "yes_message": _row_id(yes)}
    try:
        done = _do(key, rec)
    except Exception as exc:
        exc.door_run = fields  # type: ignore[attr-defined] - the door's audit line names the yes
        raise
    return fields, {"op": rec["what"]["op"], "proposal": rec["id"], **done}


def waiting(key: str) -> dict[str, Any] | None:
    """The proposal chat *key* has waiting (the tests read it)."""
    with _lock:
        rec = _proposals.get(key)
    return dict(rec) if rec else None


def forget_all() -> None:
    with _lock:
        _proposals.clear()
