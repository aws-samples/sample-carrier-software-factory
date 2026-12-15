"""``ee-gateway``: the door a factory chat reads the gateway through (#285).

The design is ``docs/designs/agent-operates-gateway.md``, section 5, in the
installer's repository; this module is its step 2, the reads, and the way in for step 3,
the changing verbs (``propose``, ``run``: ``ee_door_yes``).

* ``ee-gateway status``           the switches, and whether the factory is stopped here
* ``ee-gateway check``            the setup check: its problems and warnings by their codes
* ``ee-gateway export``           the config without secret values
* ``ee-gateway plan <file>``      what applying the binding file would create and change
* ``ee-gateway repo <host>/<path>`` one repository read as ``automation``: names, levels, counts
* ``ee-gateway runs <binding> <step>`` the step's last five runs: when, outcome, login, summary,
  exit code (#539); never a token, the environment or the command line
* ``ee-gateway verify <binding>`` the last stored access check (**Check access**): when, passed,
  each role's login, the logins ``factory.yml`` names, ``stale``, problem codes (#690); it runs
  no new check, and no problem's detail
* ``ee-gateway activity [process=<p>] [binding=<id>] [number=<n>] [limit=<n>]`` the last lines of
  the Activity log (#710), newest first, what holds now, and when each process last ran

``ee-gateway`` is one more name of the role shim, next to ``ee-crew`` and
``ee-owner``. The command names no port, no home and no token. The shim connects
to the gateway's local socket ``<EE home>/gateway-door/door.sock`` and sends the
verb. The gateway reads the caller's process id from the kernel (the socket's
peer credentials: ``SO_PEERCRED`` on Linux, ``LOCAL_PEERPID`` on macOS), walks that
process's parents itself, and finds the dashboard chat whose agent process is one
of them (:func:`ee_owner_cmd.asking_chat`). Nothing the request says about who
sent it counts. A caller that is no dashboard chat of this gateway (a crew, whose
chain leads to the crew's own slot, a step, a process with no chat) is refused
with ``not_a_chat``; so is a caller whose process id the kernel does not give.

What this proves and what it does not: the process that connected descends from
that chat's agent process. It does not tell two processes of that tree apart
(anything the chat's agent starts reads as the chat), and a process of the same
OS user outside every chat's tree is refused. There is no file inbox: every
caller of the door runs on the gateway's machine, where it can reach the socket
(owner's ruling on #285, 2026-11-23).

The setup routes do not change and still refuse every agent: the door is a second,
narrow way to the same functions (``ee_gateway.get_state``,
``ee_setup_routes.setup_check``, ``ee_config.export_doc`` and ``plan_or_apply``).
Its reads run as ``automation``, never as the person (``operator``). A ``run`` after the
person's own yes does its operation as the Setup page does, as ``operator`` (``ee_door_yes``).

Every refusal, and every ``repo`` read, writes one audit line
``issue_radar_ee.door.<verb>`` with the source ``chat``; another read that succeeds
writes none (section 7). Strings that came from the code host are cut to
:data:`MAX_TEXT` characters, and a hidden character in them is replaced.

The shim process imports this module: its top level needs only the standard
library, ``ee_creds`` and the inbox helpers.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import re
import socket
import struct
import sys
from pathlib import Path
from typing import Any
from urllib.parse import quote

from . import ee_creds
from . import ee_crew_inbox as _files
from . import ee_owner_cmd as _own

logger = logging.getLogger("kirocrew.app.issue-radar-ee.gateway-door")

GATEWAY_CLI = "ee-gateway"
#: The reads (step 2) and the yes (step 3: ``ee_door_yes``).
READS = ("status", "check", "export", "plan", "repo", "runs", "verify", "activity")
VERBS = (*READS, "propose", "run")
#: The audit operations of a ``run``, by what it ran (section 7: ``issue_radar_ee.door.apply``).
RUN_OPS = ("apply", "switches", "stop", "resume", "hard-stop", "remove", "handover")
MAX_REQUEST = 16 * 1024
#: A string from the code host is cut to this many characters (section 5, point 6).
MAX_TEXT = 200
#: The most names of one kind a ``repo`` answer lists; the count says how many there were.
MAX_NAMES = 200
#: ``repo`` makes up to eight calls to the code host, each with its own time limit.
CLIENT_TIMEOUT_SECS = 120.0
#: The most answer bytes the shim reads.
MAX_ANSWER = 8 * 1024 * 1024
#: A unix socket's path is at most 104 bytes on macOS, 108 on Linux, with the final NUL.
MAX_SOCKET_PATH = 103
#: Parents walked from the caller, as ``ee-owner`` walks its own.
MAX_PIDS = 16
#: ``runs`` answers this many runs of the step, newest first (#539).
RUNS_SHOWN = 5
#: ``activity`` answers this many lines unless ``limit=`` says otherwise (#710).
ACTIVITY_SHOWN = 20
#: A binding id and a step name as ``runs`` takes them: the shapes the step store uses.
_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
_HOST_RE = re.compile(r"^[a-z0-9]([a-z0-9.-]{0,251}[a-z0-9])?(:[0-9]{1,5})?$")
_SEGMENT_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,254}$")

USAGE = (
    "usage: ee-gateway status            the switches, and whether the factory is stopped here\n"
    "       ee-gateway check             the setup check: problems and warnings by their codes\n"
    "       ee-gateway export            the config without secret values\n"
    "       ee-gateway plan <file>       what applying the binding file would create and change\n"
    "       ee-gateway repo <host>/<path>  one repository as the automation account: names, levels, counts\n"
    "       ee-gateway runs <binding> <step>  the step's last five runs: when, outcome, login, summary, exit code\n"
    "       ee-gateway verify <binding>   the last stored access check (Check access): when, passed, each role's\n"
    "                                     login, the logins factory.yml names, and stale; it runs no new check\n"
    "       ee-gateway activity [process=<watcher|wake|step|merger|check>] [binding=<id>] [number=<n>] [limit=<n>]\n"
    "                                              what the gateway's own processes did, newest first\n"
    "       ee-gateway propose apply <file> [merging <binding>] [triage <binding>]\n"
    "                                              connect the repository as the file says; then turn\n"
    "                                              \"Merging after approval\" or \"Triages here\" on for it\n"
    "       ee-gateway propose switches [merging <binding>] [triage <binding>]\n"
    "                                              turn \"Merging after approval\" or \"Triages here\" on\n"
    "                                              for that repository (no gateway-wide switch)\n"
    "       ee-gateway propose stop | resume       Stop or Resume the factory on this gateway\n"
    "       ee-gateway propose hard-stop           Hard stop: the running crew turns and steps are ended\n"
    "       ee-gateway propose remove <binding>    remove a repository from this gateway (once stopped)\n"
    "       ee-gateway propose handover            hand this design chat's design over to the factory\n"
    "       ee-gateway run                         do this chat's proposal, after the person's yes\n"
    "Only from a dashboard chat of this gateway: a crew, a step or a process with no chat is refused\n"
    "(not_a_chat). A proposal changes nothing: the gateway writes its plan into the chat once the turn\n"
    "is over, the person answers there, and only then does run do it. After propose, end the turn\n"
    "with one short closing reply."
)


class UsageError(ValueError):
    """The command line is not one :data:`USAGE` describes."""


class DoorError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


# ------------------------------------------------------------------ the command line


def parse_repo_arg(text: str) -> tuple[str, str]:
    """``(host, path)`` of ``<host>/<path>``: a host, then two or more path segments."""
    host, sep, path = (text or "").strip().strip("/").partition("/")
    host = host.lower()
    parts = [p for p in path.split("/")] if sep else []
    if not _HOST_RE.match(host) or "." not in host.split(":", 1)[0] or len(parts) < 2 \
            or not all(_SEGMENT_RE.match(p) and not p.endswith((".git", ".atom")) for p in parts):
        raise UsageError("repo takes <host>/<group>/<project>, for example gitlab.example.com/shop/tipsplit")
    return host, "/".join(parts)


def parse_args(args: list[str], cwd: str | None = None) -> dict[str, Any]:
    """The request of an ``ee-gateway`` command line (without the caller's parents)."""
    if not args or args[0] not in VERBS:
        raise UsageError("unknown command" if args else "name a command")
    verb, rest = args[0], args[1:]
    if verb == "propose":
        from . import ee_door_yes

        try:
            return ee_door_yes.parse_propose(rest, cwd or os.getcwd())
        except ValueError as exc:
            raise UsageError(str(exc)) from None
    if verb in ("status", "check", "export", "run"):
        if rest:
            raise UsageError(f"{verb} takes nothing more")
        return {"verb": verb}
    if verb == "runs":
        if len(rest) != 2 or not all(_NAME_RE.match(x) for x in rest):
            raise UsageError("runs takes <binding> <step>, for example runs gitlab-shop-tipsplit merger")
        return {"verb": "runs", "binding": rest[0], "step": rest[1]}
    if verb == "verify":
        if len(rest) != 1 or not _NAME_RE.match(rest[0]):
            raise UsageError("verify takes <binding>, for example verify gitlab-shop-tipsplit")
        return {"verb": "verify", "binding": rest[0]}
    if verb == "activity":
        from . import ee_activity

        pairs = [x.partition("=") for x in rest]
        if any(not sep or name not in ("process", "binding", "number", "limit") for name, sep, _ in pairs) \
                or len({name for name, _, _ in pairs}) != len(pairs):
            raise UsageError("activity takes process=, binding=, number= and limit=, each at most once")
        try:
            filters = ee_activity.query({name: value for name, _, value in pairs})
        except ValueError as exc:
            raise UsageError(f"activity: {exc}") from None
        return {"verb": "activity", **filters}
    if len(rest) != 1 or rest[0].startswith("-"):
        raise UsageError("plan takes the binding file" if verb == "plan" else "repo takes <host>/<path>")
    if verb == "plan":
        return {"verb": "plan", "file": os.path.abspath(os.path.join(cwd or os.getcwd(), rest[0]))}
    host, path = parse_repo_arg(rest[0])
    return {"verb": "repo", "host": host, "path": path}


# ------------------------------------------------------------------ the ee-gateway side


def socket_path() -> Path:
    """The door's socket: in a folder only this OS user can enter."""
    return ee_creds.ee_home() / "gateway-door" / "door.sock"


def client_call(doc: dict[str, Any], timeout: float = CLIENT_TIMEOUT_SECS) -> tuple[int, Any]:
    """One request to the gateway over its socket and its answer: ``(HTTP-like status, body)``."""
    data = json.dumps(doc, ensure_ascii=False).encode("utf-8")
    if len(data) > MAX_REQUEST:
        raise ValueError(f"the request is {len(data)} bytes; at most {MAX_REQUEST} are accepted")
    path = socket_path()
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout)
        try:
            sock.connect(str(path))
        except (FileNotFoundError, ConnectionRefusedError):
            raise OSError("the gateway's door is not open (is the gateway running?); nothing was asked") from None
        sock.sendall(data + b"\n")
        sock.shutdown(socket.SHUT_WR)
        chunks, size = [], 0
        while True:
            try:
                chunk = sock.recv(65536)
            except socket.timeout:
                raise TimeoutError("the gateway took the request but did not answer in time") from None
            if not chunk:
                break
            size += len(chunk)
            if size > MAX_ANSWER:
                return 500, {"error": "bad_answer", "message": "the gateway's answer is too large"}
            chunks.append(chunk)
    try:
        answer = json.loads(b"".join(chunks).decode("utf-8"))
        return int(answer.get("status") or 500), answer.get("body")
    except (UnicodeDecodeError, ValueError, AttributeError):
        return 500, {"error": "bad_answer", "message": "the gateway's answer could not be read"}


def print_answer(verb: str, status_code: int, answer: Any) -> int:
    """What ``ee-gateway`` prints, and its exit code: 0 an answer, 1 a refusal."""
    if not 200 <= status_code < 300 or not isinstance(answer, dict):
        answer = answer if isinstance(answer, dict) else {}
        print(f"ee-gateway {verb} refused: {answer.get('error') or status_code}: {answer.get('message') or ''}")
        if isinstance(answer.get("text"), str):  # not_all_applied: what was written and what was not
            print(answer["text"], end="" if answer["text"].endswith("\n") else "\n")
        return 1
    if isinstance(answer.get("text"), str):  # export (YAML) and plan (the plan's lines)
        print(answer["text"], end="" if answer["text"].endswith("\n") else "\n")
    else:
        print(json.dumps(answer, ensure_ascii=False, indent=2))
    return 0


# ------------------------------------------------------------------ the answers (gateway)


def clean(value: Any, limit: int = MAX_TEXT) -> str:
    """A string from the code host as the door returns it: at most *limit*
    characters, each hidden character (``ee_owner_cmd.hidden_char``) replaced by ``?``."""
    text = value if isinstance(value, str) else ("" if value is None else str(value))
    return "".join(c if _own.hidden_char(c) is None else "?" for c in text[:limit])


def _names(values: list[Any]) -> dict[str, Any]:
    names = [clean(v) for v in values if isinstance(v, str) and v]
    return {"count": len(names), "names": names[:MAX_NAMES]}


def _gateway_state() -> Any:
    return _own._gateway_state()


def _parent(pid: int) -> int:
    """The parent of *pid*: ``/proc`` where there is one (Linux), else ``ps``."""
    try:
        with open(f"/proc/{pid}/stat", encoding="ascii", errors="replace") as fh:
            # pid (comm) state ppid ...: comm may hold spaces and parentheses.
            return int(fh.read().rsplit(")", 1)[1].split()[1])
    except (OSError, IndexError, ValueError):
        pass
    import subprocess

    out = subprocess.run(["ps", "-o", "ppid=", "-p", str(pid)], capture_output=True, text=True,
                         timeout=2, check=False).stdout
    return int(out.strip() or 0)


def walk(pid: int | None, parent=None) -> tuple[list[int], str]:
    """*pid* and its parents, read by the gateway itself, at most :data:`MAX_PIDS`, and
    why the walk stopped (#378): ``no pid`` (the kernel gave none), ``pid 1``, ``pid 0``
    (a parent read as 0: the process is gone), ``a loop``, ``the limit of 16``, or
    ``a read failure at <pid>``."""
    if not isinstance(pid, int) or isinstance(pid, bool):
        return [], "no pid"
    read = parent or _parent
    pids: list[int] = []
    while True:
        if pid <= 1:
            return pids, f"pid {max(pid, 0)}"
        if pid in pids:
            return pids, "a loop"
        if len(pids) >= MAX_PIDS:
            return pids, f"the limit of {MAX_PIDS}"
        pids.append(pid)
        try:
            pid = int(read(pid))
        except Exception:  # noqa: BLE001 - a failed read ends the walk, as in ancestor_pids
            return pids, f"a read failure at {pid}"


def chain(pid: int | None, parent=None) -> list[int]:
    """*pid* and its parents, read by the gateway itself, at most :data:`MAX_PIDS`."""
    return walk(pid, parent)[0]


def program(pid: int) -> str:
    """The name of *pid*'s program, without its command line: ``/proc/<pid>/comm``
    where there is one, else ``ps -o comm=`` cut to its last part; ``?`` when unread."""
    name = ""
    try:
        with open(f"/proc/{pid}/comm", encoding="utf-8", errors="replace") as fh:
            name = fh.read().strip()
    except OSError:
        import subprocess

        try:
            name = subprocess.run(["ps", "-o", "comm=", "-p", str(pid)], capture_output=True, text=True,
                                  timeout=2, check=False).stdout.strip().rsplit("/", 1)[-1]
        except (OSError, subprocess.SubprocessError):
            name = ""
    name = re.sub(r"[^A-Za-z0-9_.+:@-]", "_", name)[:32]
    return name or "?"


def chat_pids() -> dict[str, int | None]:
    """Each open chat's agent process id, as :func:`ee_owner_cmd.asking_chat` reads it;
    ``None`` where a chat has none."""
    state = _gateway_state()
    slots = getattr(state, "_slots", None)
    get = getattr(getattr(state, "sessions", None), "get_provider", None)
    if not isinstance(slots, dict) or not callable(get):
        return {}
    out: dict[str, int | None] = {}
    for key in list(slots):
        try:
            pid = _own.agent_pid(get(f"dashboard:{key}"))
        except Exception:  # noqa: BLE001 - one chat must not hide the others
            pid = None
        out[str(key)] = pid
    return out


def unplaced_line(pids: list[int], stop: str, names=None, chats: dict[str, int | None] | None = None) -> str:
    """The log line of a caller no chat is found for (#378): the chain with each
    program's name, why the walk stopped, and each open chat's agent pid or ``none``.
    Ids and program names only: no command line, no environment, no token."""
    name = names or program
    walked = " > ".join(f"{p} {name(p)}" for p in pids) or "nothing"
    seen = ", ".join(f"{k} {v if v is not None else 'none'}" for k, v in (chats or {}).items()) or "no chat is open"
    return f"issue-radar-ee: door: no chat placed the caller; walked {walked}; stopped: {stop}; chats' agent pids: {seen}"


def log_unplaced(pids: list[int], stop: str) -> None:
    """Write :func:`unplaced_line`; a failure here never changes the answer."""
    try:
        try:
            chats = chat_pids()
        except Exception:  # noqa: BLE001 - the line still says what was walked
            chats = {}
        logger.warning(unplaced_line(pids, stop, chats=chats))
    except Exception:  # noqa: BLE001 - the log never changes the answer
        logger.debug("issue-radar-ee: door: the unplaced caller's line failed", exc_info=True)


def peer(sock: Any) -> tuple[int | None, int | None]:
    """``(pid, uid)`` of the process on the other end of unix socket *sock*, from the
    kernel; ``(None, None)`` where this system does not say."""
    try:
        if sys.platform.startswith("linux"):
            pid, uid, _gid = struct.unpack("3i", sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED,
                                                                struct.calcsize("3i")))
            return pid, uid
        if sys.platform == "darwin":
            # <sys/un.h>: SOL_LOCAL 0, LOCAL_PEERCRED 1 (struct xucred: version, uid, ...), LOCAL_PEERPID 2.
            pid = struct.unpack("i", sock.getsockopt(0, 2, 4))[0]
            _version, uid = struct.unpack_from("II", sock.getsockopt(0, 1, 76))
            return pid, uid
    except (OSError, struct.error):
        pass
    return None, None


def caller_chat(pids: list[int], stop: str = "not told") -> str:
    """The dashboard chat that asked, or :class:`DoorError` ``not_a_chat``.

    *pids* is the caller's chain as the gateway read it from the kernel; a chat is
    one whose agent process is in it. A crew's chat is a dashboard slot too, and
    is refused by its key. A caller no chat is found for leaves one log line
    (:func:`log_unplaced`; *stop* is why its walk stopped)."""
    from .crew_runtime_supervision import _is_crew_slot_key

    key = _own.asking_chat(pids)
    if not key:
        log_unplaced(pids, stop)
        raise DoorError(403, "not_a_chat", "the door answers a dashboard chat of this gateway only; no chat of this "
                        "gateway is among the processes that asked (a crew's step, a script, another gateway's chat)")
    if _is_crew_slot_key(key):
        raise DoorError(403, "not_a_chat", "the door answers a dashboard chat of this gateway only, not a crew: a crew "
                        "works its repository with its own account")
    return key


def do_status() -> dict[str, Any]:
    from . import ee_gateway

    out = ee_gateway.get_state(_gateway_state())
    keep = ("merges", "stopped", "stopped_by", "stopped_at", "draining", "draining_by", "draining_at",
            "finishing", "problem", "written", "migrated")
    return {k: out[k] for k in keep if k in out}


def do_check(agent_ready: bool | None) -> dict[str, Any]:
    from . import ee_setup_routes

    out = ee_setup_routes.setup_check(agent_ready)

    def rows(items: Any) -> list[dict[str, str]]:
        # A problem says it in `message`; most warnings say it in `detail`.
        return [{"code": clean(p.get("code"), 80), "message": clean(p.get("message") or p.get("detail"), 1000)}
                for p in items or [] if isinstance(p, dict)]

    problems, warnings = rows(out.get("problems")), rows(out.get("warnings"))
    return {"ok": bool(out.get("ok")) and not problems, "problems": problems, "warnings": warnings}


def do_export() -> dict[str, Any]:
    from . import ee_config

    doc, _values, not_carried = ee_config.export_doc()
    missing = [n for n in not_carried if n.startswith(("steps (", "own_logins ("))]
    head = "".join(f"# Not carried: {clean(n, 1000)}\n" for n in missing)
    return {"text": head + ee_config.export_yaml(doc)}


def do_plan(file: Any) -> dict[str, Any]:
    from . import ee_config

    if not isinstance(file, str) or not os.path.isabs(file):
        raise DoorError(400, "bad_request", "plan takes the binding file's absolute path")
    result, _post = ee_config.plan_or_apply({"path": file}, write=False)
    return {"text": ee_config.render_text(result), "counts": result.get("counts") or {}}


#: The fields of a run that ``runs`` shows; the rest of the record (the tails of stdout and
#: stderr, the worktree's commit, a report) stays on the Setup page.
RUN_FIELDS = ("run_id", "started_at", "ended_at", "trigger", "outcome", "login", "summary", "exit_code", "error")
#: The words of a run record ``runs`` passes on as they are: the step runner's own vocabulary.
_WORD_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_TIME_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:.+Z-]{8,30}$")
_RUN_ID_RE = re.compile(r"^r_[0-9a-f]{8}$")
#: A code host login: what the hosts allow in a user name, a GitHub App's ``[bot]`` after it.
_LOGIN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}(\[bot\])?$")
#: The causes of a failed run the summary may name, by a fixed start of the stored summary: the
#: factory merger's own failure lines (``merger/factory-merger.py``, ``main``) and the runner's.
_CAUSES = (("merger: pyyaml missing", "pyyaml_missing"), ("merger: could not read the forge", "forge_unreadable"),
           ("merger: the variable ", "token_missing"), ("cannot start ", "command_not_found"))
#: A merge request or issue reference in a merger action, ``!12`` or ``#12``: digits only.
_REF_RE = re.compile(r"([!#][0-9]{1,9})\b")


def safe_summary(rec: dict[str, Any], step: str = "merger") -> str:
    """#539: a run's summary in fixed words and numbers only. The stored summary is free text
    that can hold the code host's words (a check's name, a title), which must not reach the
    chat as model input; it is not passed on. This one is built from the record's structured
    fields: the outcome, its error code, and for the merger the references of the actions that
    merged (an action that starts with ``merged ``); any other action is only counted."""
    outcome = rec.get("outcome") if isinstance(rec.get("outcome"), str) and _WORD_RE.match(rec["outcome"]) else ""
    error = rec.get("error") if isinstance(rec.get("error"), str) and _WORD_RE.match(rec["error"]) else ""
    summary = rec.get("summary") if isinstance(rec.get("summary"), str) else ""
    if outcome != "ok":
        cause = error or next((word for start, word in _CAUSES if summary.startswith(start)), "")
        return f"{outcome or 'unknown'}" + (f": {cause}" if cause else "") + "; the reason is on the Setup page"
    actions = [a for a in rec.get("actions") or [] if isinstance(a, str)]
    if not summary and not actions:
        return "ok, no result line; the reason is on the Setup page"  # a command that wrote no result JSON
    merged = [a for a in actions if a.startswith("merged ")] if step == "merger" else []
    refs = [m for a in merged for m in _REF_RE.findall(a)[:1]]  # the first: the item merged
    other = len(actions) - len(merged)
    if step == "merger":
        text = f"merged {', '.join(refs)}" if refs else "merged none"
        if other:
            text += f"; {other} other action(s)"
    else:
        text = f"{len(actions)} action(s)" if actions else "no action"
    if summary and not _says_only_actions(summary, actions):
        text += "; more notes on the Setup page"
    return text


def _says_only_actions(summary: str, actions: list[str]) -> bool:
    """Whether a stored summary says nothing beyond its run's actions: the built-in merger's
    ``"; "``-joined actions or ``no open merge requests``, or the factory merger's
    ``merger: merged ...`` line whose every part is an action (``merger/factory-merger.py``,
    ``summary``)."""
    if summary in ("; ".join(actions), "no open merge requests"):
        return True
    if not summary.startswith("merger: merged "):
        return False
    first, *rest = summary[len("merger: "):].split("; ")
    merged = [a for a in actions if a.startswith("merged ")]
    if first != ("merged " + ", ".join(a[len("merged "):] for a in merged) if merged else "merged none"):
        return False
    words = {a.split(" ", 1)[0] for a in actions if not a.startswith("merged ")}
    return all(part.split(" ", 1)[0] in words for part in rest)


#: The fields of an Activity line the door passes on, each only in its own shape (#710): a time,
#: a word of the log's vocabulary, a number, an id. Never ``text``: it can hold the code host's words
#: (a check's name in a merger reason, a step's summary), so the door builds its own line instead.
_ACTIVITY_SHAPES: dict[str, re.Pattern[str]] = {
    "at": re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:]{8}Z$"),
    "since": re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:]{8}Z$"),
    "seen_at": re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:]{8}Z$"),
    # #711: the processes of ``ee_activity.PROCESSES``; a test holds the two equal.
    "process": re.compile(r"^(watcher|wake|step|merger|check)$"),
    "event": re.compile(r"^[a-z_]{1,20}$"),
    "kind": re.compile(r"^(issue|mr)$"),
    "reason": re.compile(r"^[a-z0-9_]{1,60}$"),
    "binding": _NAME_RE,
    "crew_id": _NAME_RE,
    "ref": _NAME_RE,
}


def _activity_fields(rec: dict[str, Any]) -> dict[str, Any]:
    from . import ee_activity

    out: dict[str, Any] = {k: v for k, v in rec.items() if k in _ACTIVITY_SHAPES and isinstance(v, str)
                           and _ACTIVITY_SHAPES[k].match(v)}
    if "reason" in rec:
        # Only this code's own words: a merger reason can be made of a check's name (#710).
        fixed = ee_activity.fixed_reason(rec.get("reason"))
        out["reason"] = fixed if fixed else "other"
    if isinstance(rec.get("number"), int) and not isinstance(rec.get("number"), bool) and "kind" in out:
        out["number"] = rec["number"]
    return out


def _activity_line(r: dict[str, Any]) -> str:
    item = f" {'!' if r.get('kind') == 'mr' else '#'}{r['number']}" if "number" in r else ""
    return " ".join(x for x in (r.get("process"), r.get("event") + item if r.get("event") else None,
                                r.get("reason"), f"crew {r['crew_id']}" if r.get("crew_id") else None,
                                f"on {r['binding']}" if r.get("binding") else None) if x)


def do_activity(doc: dict[str, Any]) -> dict[str, Any]:
    """#710: the Activity log as the tab shows it, newest first, filtered: so a factory chat can
    answer "is the merger working". Each field only in its own shape (:data:`_ACTIVITY_SHAPES`);
    the sentences of the tab are on the page."""
    from . import ee_activity

    try:
        filters = ee_activity.query({k: str(doc[k]) for k in ("process", "binding", "number", "limit") if doc.get(k)})
    except ValueError as exc:
        raise DoorError(400, "bad_request", f"activity: {exc}") from None
    filters.setdefault("limit", ACTIVITY_SHOWN)
    out = ee_activity.read(**filters)
    rows = [_activity_fields(r) for r in out["rows"]]
    held = [_activity_fields(e) for e in out["open"]]
    last = {p: ({"at": v["at"], "ok": bool(v.get("ok"))} if isinstance(v, dict) else None)
            for p, v in out["last"].items()}
    lines = [f"{p}: " + (f"last ran {v['at']}, {'ok' if v['ok'] else 'failed'}" if v else "not run since the gateway started")
             for p, v in last.items()]
    lines += [f"holds since {e.get('since')}, last seen {e.get('seen_at')}: {_activity_line(e)}" for e in held]
    lines.append(f"the last {len(rows)} line(s), newest first; the sentences are on the Activity tab:" if rows else "no lines")
    lines += [f"{r.get('at')} {_activity_line(r)}" for r in rows]
    return {**filters, "rows": rows, "open": held, "last": last, "text": "\n".join(lines) + "\n"}


def do_runs(binding: Any, step: Any) -> dict[str, Any]:
    """#539: the last :data:`RUNS_SHOWN` runs of one step, newest first, as the Setup page's
    "Last runs" has them: when, outcome, the login it ran as, its summary and exit code. Each
    field passes only in its own shape, and the summary is rebuilt from fixed words
    (:func:`safe_summary`); the tails, the environment and the command line are never read."""
    from . import ee_steps

    if not isinstance(binding, str) or not isinstance(step, str) or not ee_creds.REF_RE.match(binding) \
            or step not in ee_steps.STEP_NAMES:
        raise DoorError(400, "bad_request",
                        f"runs takes <binding> <step>, the step one of {', '.join(ee_steps.STEP_NAMES)}")
    try:
        steps = ee_steps.load_steps()
    except ee_steps.StepError as exc:
        raise DoorError(exc.status, exc.code, clean(exc.message, 1000)) from None
    if binding not in steps:
        raise DoorError(404, "binding_not_found", f"no steps for binding {binding} on this gateway")
    if step not in steps[binding]:
        raise DoorError(404, "step_not_found",
                        f"binding {binding} has no step {step}; it has: {', '.join(sorted(steps[binding])) or 'none'}")
    runs = []
    for rec in ee_steps.read_runs(binding, step, RUNS_SHOWN):
        def word(k: str, pattern: re.Pattern[str], limit: int = 64) -> str:
            v = rec.get(k)
            return clean(v, limit) if isinstance(v, str) and pattern.match(v) else ""

        code = rec.get("exit_code")
        runs.append({
            "run_id": word("run_id", _RUN_ID_RE), "started_at": word("started_at", _TIME_RE),
            "ended_at": word("ended_at", _TIME_RE), "trigger": word("trigger", _WORD_RE),
            "outcome": word("outcome", _WORD_RE),
            # The login the run acted as: the app's own account, read from the code host by the runner.
            "login": word("login", _LOGIN_RE, 100),
            "summary": safe_summary(rec, step),
            "exit_code": code if isinstance(code, int) and not isinstance(code, bool) else None,
            "error": word("error", _WORD_RE)})
    lines = [f"{binding} {step}: the last {len(runs)} run(s), newest first"] if runs else \
        [f"{binding} {step}: no run yet"]
    for r in runs:
        code = "" if r["exit_code"] is None else f", exit {r['exit_code']}"
        who = f" as {r['login']}" if r["login"] else ""
        lines.append(f"- {r['started_at'] or '?'} to {r['ended_at'] or '?'}: {r['outcome'] or '?'}{who}{code}"
                     f"{': ' + r['summary'] if r['summary'] else ''}")
    return {"binding": binding, "step": step, "runs": runs, "text": "\n".join(lines) + "\n"}


#: A role of an access check row: ``merger``, ``triager``, ``automation``, ``operator`` or ``crew:<id>``.
_ROLE_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}(:[A-Za-z0-9_.-]{1,64})?$")
#: The kinds of login ``factory.yml`` names (``ee_setup.factory_logins``).
LOGIN_KINDS = ("crew", "triager", "merger")


def do_verify(binding: Any) -> dict[str, Any]:
    """#690: the last stored access check of one binding, the one the repository page's
    **Check access** made (``ee_repo_state.get_verify``): when it ran, whether it passed, each
    role's login, the logins ``factory.yml`` names and whether the accounts changed since
    (``stale``). It only reads: a new check calls the code host as each role, and stays the
    person's button. A problem's detail can hold the code host's words, so only its code and
    role pass; every other field passes only in its own shape."""
    from . import ee_repo_state

    if not isinstance(binding, str) or not ee_creds.REF_RE.match(binding):
        raise DoorError(400, "bad_request", "verify takes <binding>")
    out = ee_repo_state.get_verify(binding)

    def word(v: Any, pattern: re.Pattern[str], limit: int = 64) -> str:
        return clean(v, limit) if isinstance(v, str) and pattern.match(v) else ""

    roles = [{"role": word(e.get("role"), _ROLE_RE, 130), "login": word(e.get("login"), _LOGIN_RE, 100),
              "error": word(e.get("error"), _WORD_RE)}
             for e in out.get("roles") or [] if isinstance(e, dict)]
    logins_in = out.get("factory_logins") if isinstance(out.get("factory_logins"), dict) else {}
    logins = {k: [x for x in (word(v, _LOGIN_RE, 100) for v in logins_in.get(k) or []) if x] for k in LOGIN_KINDS}

    def codes(items: Any) -> list[dict[str, str]]:
        return [{"code": word(p.get("code"), _WORD_RE), "role": word(p.get("role"), _ROLE_RE, 130)}
                for p in items or [] if isinstance(p, dict)]

    ok = out.get("ok") if isinstance(out.get("ok"), bool) else None
    body = {"binding": binding, "at": word(out.get("at"), _TIME_RE) or None, "ok": ok,
            "stale": out.get("stale") is True, "roles": roles, "factory_logins": logins,
            "problems": codes(out.get("problems")), "warnings": codes(out.get("warnings"))}
    if body["at"] is None:
        lines = [f"{binding}: no access check yet; the person presses Check access on the repository page"]
    else:
        state = "passed" if ok else "failed"
        lines = [f"{binding}: access check of {body['at']}, {state}"
                 + ("; stale: the accounts changed since, so it needs Check access again" if body["stale"] else "")]
        lines += [f"- {r['role'] or '?'}: {r['login'] or 'no login'}" + (f" ({r['error']})" if r["error"] else "")
                  for r in roles]
        lines += [f"factory.yml {k}: {', '.join(logins[k]) or 'none'}" for k in LOGIN_KINDS]
        lines += [f"{kind}: {p['code'] or '?'}" + (f" ({p['role']})" if p["role"] else "")
                  for kind, items in (("problem", body["problems"]), ("warning", body["warnings"])) for p in items]
    body["text"] = "\n".join(lines) + "\n"
    return body


def automation_account(host: str, path: str) -> tuple[str, str | None, str]:
    """``(forge kind, binding id or None, credential ref)`` of the ``automation``
    account the door reads *host*/*path* as, or ``no_account_for_host``.

    Never the person's login: where no ``automation`` account is set up
    (``identity.resolve`` gives ``None``, which means the owner's login) the read is
    refused."""
    from . import identity

    roles = ee_creds.load_roles()
    forge = next((f for f in (roles.get("forges") or {}).values()
                  if isinstance(f, dict) and f.get("host") == host), None)
    binding = identity.binding_for(host, path) if forge else None
    ref = identity.resolve(roles, host, identity.AUTOMATION, binding) if forge else None
    if not ref:
        raise DoorError(409, "no_account_for_host", f"this gateway has no automation account for {host}: the "
                        "accounts are made on the Setup page first")
    return ("github" if forge.get("kind") == "github" else "gitlab"), binding, ref


def _not_found(exc: Exception) -> bool:
    from .errors import ProviderNotFoundError

    return isinstance(exc, ProviderNotFoundError) or bool(re.search(r"\b404\b", str(exc)))


def _first(read, host: str, path: str) -> Any:
    """The repository's own record, which every other read needs: a refusal of the
    code host ends the command with ``repo_unreadable`` (a wrong name, no access)."""
    from .errors import ProviderCliError

    try:
        return read()
    except ProviderCliError as exc:
        code = "repo_not_found" if _not_found(exc) else "repo_unreadable"
        raise DoorError(404 if code == "repo_not_found" else 502, code,
                        f"{host} did not show {path} to the automation account: {clean(str(exc))}") from None


def _part(read) -> Any:
    """One read of :func:`do_repo`; a refusal of the code host is that part's ``error``."""
    from .errors import ProviderCliError

    try:
        return read()
    except ProviderCliError as exc:
        return {"error": clean(str(exc))}


def _gitlab_repo(host: str, path: str) -> dict[str, Any]:
    from . import gitlab_client as gl

    owner, _, repo = path.rpartition("/")
    base = f"projects/{gl.project_path(owner, repo)}"

    def api(p: str, **kw: Any) -> Any:
        return gl._glab_api(p, host=host, **kw)

    project = gl._obj(_first(lambda: api(base), host, path))
    branch = project.get("default_branch") if isinstance(project.get("default_branch"), str) else ""
    ref = quote(branch, safe="")
    out: dict[str, Any] = {"default_branch": clean(branch), "empty": bool(project.get("empty_repo"))}
    out["members"] = _part(lambda: [{"name": clean(m.get("username")), "level": m.get("access_level")}
                                    for m in gl._rows(api(f"{base}/members/all", paginate=True))][:MAX_NAMES])
    if branch and not out["empty"]:
        out["top"] = _part(lambda: _names([f"{e.get('name')}/" if e.get("type") == "tree" else e.get("name")
                                           for e in gl._rows(api(f"{base}/repository/tree?ref={ref}&per_page=100"))]))
        out["more_than_one_commit"] = _part(
            lambda: len(gl._rows(api(f"{base}/repository/commits?ref_name={ref}&per_page=2"))) > 1)
    out["any_issue"] = _part(lambda: bool(gl._rows(api(f"{base}/issues?scope=all&per_page=1"))))
    if branch:
        def protection() -> Any:
            from .errors import ProviderCliError

            try:
                p = gl._obj(api(f"{base}/protected_branches/{ref}"))
            except ProviderCliError as exc:
                if _not_found(exc):
                    return {"protected": False}
                raise

            def levels(rows: Any) -> list[Any]:
                return [r.get("access_level") for r in rows or [] if isinstance(r, dict)]

            return {"protected": True, "push": levels(p.get("push_access_levels")),
                    "merge": levels(p.get("merge_access_levels")), "force_push": bool(p.get("allow_force_push"))}

        out["protection"] = _part(protection)
    out["labels"] = _part(lambda: _names([x.get("name") for x in gl._rows(api(f"{base}/labels?per_page=100",
                                                                                paginate=True))]))
    return out


def _github_repo(host: str, path: str) -> dict[str, Any]:
    from . import github_client_cli as gh
    from .errors import ProviderCliError

    base = f"repos/{path}"

    def rows(p: str, jq: str = ".[]", paginate: bool = False) -> list[dict]:
        return [r for r in gh._run_gh_api(p, jq, paginate=paginate) if isinstance(r, dict)]

    project = (_first(lambda: rows(base, "."), host, path) or [{}])[0]
    branch = project.get("default_branch") if isinstance(project.get("default_branch"), str) else ""
    ref = quote(branch, safe="")
    out: dict[str, Any] = {"default_branch": clean(branch)}
    out["members"] = _part(lambda: [{"name": clean(m.get("login")), "level": clean(m.get("role_name"), 40)}
                                    for m in rows(f"{base}/collaborators?affiliation=all&per_page=100",
                                                  paginate=True)][:MAX_NAMES])

    def top() -> Any:
        try:
            return _names([f"{e.get('name')}/" if e.get("type") == "dir" else e.get("name")
                           for e in rows(f"{base}/contents?ref={ref}")])
        except ProviderCliError as exc:
            if _not_found(exc):  # an empty repository has no contents
                return _names([])
            raise

    out["top"] = _part(top)
    out["more_than_one_commit"] = _part(lambda: len(rows(f"{base}/commits?sha={ref}&per_page=2")) > 1)
    # The issues list holds pull requests too; the search counts issues only.
    out["any_issue"] = _part(lambda: int((rows(f"search/issues?q={quote(f'repo:{path} is:issue', safe='')}&per_page=1",
                                               ".") or [{}])[0].get("total_count") or 0) > 0)

    def protection() -> Any:
        try:
            p = (rows(f"{base}/branches/{ref}/protection", ".") or [{}])[0]
        except ProviderCliError as exc:
            if _not_found(exc):
                return {"protected": False}
            raise
        reviews = p.get("required_pull_request_reviews") or {}
        return {"protected": True, "reviews": reviews.get("required_approving_review_count"),
                "admins_too": bool((p.get("enforce_admins") or {}).get("enabled")),
                "force_push": bool((p.get("allow_force_pushes") or {}).get("enabled"))}

    out["protection"] = _part(protection)
    out["labels"] = _part(lambda: _names([x.get("name") for x in rows(f"{base}/labels?per_page=100", paginate=True)]))
    return out


def do_repo(host: Any, path: Any) -> dict[str, Any]:
    """The fixed list of reads of section 5, as ``automation``. Names, levels and
    counts only: no file content, no commit message, no issue text."""
    from . import identity

    try:
        host, path = parse_repo_arg(f"{host}/{path}")
    except UsageError as exc:
        raise DoorError(400, "bad_request", str(exc)) from None
    kind, binding, _ref = automation_account(host, path)
    with identity.acting_as(identity.AUTOMATION, binding):
        body = _github_repo(host, path) if kind == "github" else _gitlab_repo(host, path)
    return {"repo": f"{host}/{path}", "as": identity.AUTOMATION, **body}


# ------------------------------------------------------------------ audit and dispatch


def audit(verb: str, outcome: str, *, error: str = "", chat: str = "", repo: str = "",
          run: dict[str, Any] | None = None) -> None:
    """One line of the gateway's audit (section 7). *run*: a ``run``'s fields (``op``,
    ``proposal``, ``digest``, ``yes``, ``yes_message``); the line is then named by the
    operation it ran, and carries the person's message, its first 200 characters."""
    parts = [f"chat={chat}" if chat else "", f"repo={repo}" if repo else ""]
    if run:
        verb = run.get("op") if run.get("op") in RUN_OPS else verb
        yes = clean(run.get("yes"), MAX_TEXT).replace('"', "'")
        parts += [f"proposal={run.get('proposal')}" if run.get("proposal") else "",
                  f"digest={str(run.get('digest') or '')[:12]}" if run.get("digest") else "",
                  f'yes="{yes}"' if run.get("yes") is not None else "",
                  f"yes_message={clean(run.get('yes_message'), 80)}" if run.get("yes_message") else ""]
    resources = " ".join(x for x in parts if x)
    try:
        from kiro_crew.sel import sel

        sel().log_api_access(
            caller="app:issue-radar-ee",
            operation=f"issue_radar_ee.door.{verb if verb in VERBS or verb in RUN_OPS else 'unknown'}",
            outcome=outcome,
            source="chat",
            error=error[:200],
            resources=resources,
        )
    except Exception:  # noqa: BLE001 - audit never changes the answer
        logger.debug("issue-radar-ee: door audit failed", exc_info=True)


def handle(doc: dict[str, Any] | str, agent_ready: bool | None = None, pids: list[int] | None = None,
           stop: str = "not told") -> tuple[int, Any]:
    """One request, from the caller whose chain (from the kernel) is *pids*; *stop*
    says why that walk stopped. Every refusal is ``{error, message}`` and writes an
    audit line. A ``pids`` field in the request itself is never read."""
    verb = doc.get("verb") if isinstance(doc, dict) else None
    verb = verb if isinstance(verb, str) and verb in VERBS else "unknown"
    chat = ""
    repo = f"{doc.get('host')}/{doc.get('path')}" if verb == "repo" and isinstance(doc, dict) else ""
    from . import ee_door_yes

    try:
        if isinstance(doc, str):
            raise DoorError(400, "bad_request", doc)
        chat = caller_chat(list(pids or []), stop)
        from . import identity

        if verb in ("propose", "run"):
            return _yes(verb, doc, chat)

        # Never as the person: a forge call a read makes runs as the app's account.
        with identity.acting_as(identity.AUTOMATION):
            if verb == "status":
                body = do_status()
            elif verb == "check":
                body = do_check(agent_ready)
            elif verb == "export":
                body = do_export()
            elif verb == "plan":
                body = do_plan(doc.get("file"))
            elif verb == "repo":
                body = do_repo(doc.get("host"), doc.get("path"))
            elif verb == "runs":
                body = do_runs(doc.get("binding"), doc.get("step"))
            elif verb == "verify":
                body = do_verify(doc.get("binding"))
            elif verb == "activity":
                body = do_activity(doc)
            else:
                raise DoorError(400, "bad_request", "unknown command")
        if verb == "repo":
            audit(verb, "success", chat=chat, repo=clean(repo))
        return 200, body
    except (DoorError, ee_door_yes.YesError) as exc:
        audit(verb, "denied", error=exc.code, chat=chat, repo=clean(repo))
        return exc.status, {"error": exc.code, "message": exc.message}
    except ee_creds.CredentialError as exc:
        audit(verb, "denied", error=exc.code, chat=chat, repo=clean(repo))
        return 409, {"error": exc.code, "message": exc.message}
    except _gateway_error() as exc:
        # A Stop or Resume the switch file refuses (it cannot be read): its own code (#293 review).
        if not getattr(exc, "door_audited", False):
            audit(verb, "denied", error=exc.code, chat=chat, repo=clean(repo))
        return exc.status, {"error": exc.code, "message": clean(exc.message, 2000)}
    except Exception as exc:  # noqa: BLE001 - answer the agent, log the cause
        from .ee_config import ConfigInvalid
        from .ee_setup_routes import SetupError

        if isinstance(exc, SetupError):
            if not getattr(exc, "door_audited", False):
                audit(verb, "denied" if exc.status < 500 else "error", error=exc.code, chat=chat, repo=clean(repo))
            body = {"error": exc.code, "message": clean(exc.message, 2000)}
            if isinstance(exc, ConfigInvalid):
                body["problems"] = exc.problems
            return exc.status, body
        logger.exception("issue-radar-ee: door request failed")
        if not getattr(exc, "door_audited", False):
            audit(verb, "error", error="internal", chat=chat, repo=clean(repo))
        return 500, {"error": "internal", "message": "the app failed to handle the request"}


def _gateway_error() -> type:
    from .ee_gateway import GatewayError

    return GatewayError


def _yes(verb: str, doc: dict[str, Any], chat: str) -> tuple[int, Any]:
    """``propose`` and ``run`` of chat *chat* (``ee_door_yes``). A proposal works out its
    plan as ``automation``, as the reads do; a run does the operation as the Setup page
    does it, after the person's own yes: ``operator`` (``routes._require_enabled``). A
    refusal raises; a run that ran writes its audit line here, with its outcome."""
    from . import ee_door_yes, identity

    if verb == "propose":
        with identity.acting_as(identity.AUTOMATION):
            return 200, ee_door_yes.propose(chat, doc)
    with identity.acting_as(identity.OPERATOR):
        try:
            fields, body = ee_door_yes.run(chat)
        except ee_door_yes.YesError:
            raise
        except Exception as exc:
            # The checks passed and the operation failed: one line, with the person's yes.
            fields = getattr(exc, "door_run", None)
            if fields:
                code = getattr(exc, "code", "") or "internal"
                audit("run", "denied" if 400 <= getattr(exc, "status", 500) < 500 else "error", error=code,
                      chat=chat, run=fields)
                exc.door_audited = True  # type: ignore[attr-defined]
            raise
    ok = not (fields["op"] == "apply" and not body.get("applied"))
    audit("run", "success" if ok else "error", error="" if ok else "not_all_applied", chat=chat, run=fields)
    if not ok:
        # Some of it was written and some not: a refusal, with the plan's lines (#293 review).
        return 409, {"error": "not_all_applied", "message": "the apply stopped part way; its lines say what was "
                     "written", **body}
    return 200, body


# ------------------------------------------------------------------ the socket (gateway)

_server: asyncio.AbstractServer | None = None


def running() -> bool:
    return _server is not None and _server.is_serving()


async def start() -> None:
    """Open the door's socket: a 0700 folder of this user, the socket 0600 in it."""
    global _server
    if running():
        return
    path = socket_path()
    if len(os.fsencode(str(path))) > MAX_SOCKET_PATH:
        raise OSError(f"the door's socket path is {len(os.fsencode(str(path)))} bytes, more than a unix socket "
                      f"takes ({MAX_SOCKET_PATH}); the door stays closed")
    _files._mkdir_private(path.parent)
    with contextlib.suppress(FileNotFoundError):
        path.unlink()
    _server = await asyncio.start_unix_server(_serve, path=str(path), limit=MAX_REQUEST + 2)
    os.chmod(path, 0o600)
    from . import ee_door_yes

    # The plan's row, Stop and Resume are done on the gateway's loop (#293).
    ee_door_yes._loop = asyncio.get_running_loop()


async def stop() -> None:
    global _server
    server, _server = _server, None
    if server is not None:
        server.close()
        with contextlib.suppress(Exception):
            await server.wait_closed()
        with contextlib.suppress(OSError):
            socket_path().unlink()


def _read_request(raw: bytes) -> dict[str, Any] | str:
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        doc = None
    return doc if isinstance(doc, dict) else "the request is not a JSON object"


async def _agent_ready() -> bool | None:
    """The core's latched "can an agent session start", as ``GET /setup/check`` reads it."""
    from . import ee_design

    try:
        service = ee_design._app.get("kiro_prerequisite_service")
    except Exception:  # noqa: BLE001 - no application handed over yet
        return None
    from . import ee_setup_routes

    # #785: the same answer as GET /setup/check, the KAS sign-in question included.
    return await ee_setup_routes.core_agent_ready(service)


async def answer(raw: bytes, pid: int | None, uid: int | None) -> tuple[int, Any]:
    """The answer to request *raw* from the process *pid* of user *uid* (the kernel's)."""
    doc = _read_request(raw)
    if uid is not None and hasattr(os, "getuid") and uid != os.getuid():
        return 403, {"error": "not_a_chat", "message": "the door answers this gateway's own user only"}
    pids, stop = await asyncio.to_thread(walk, pid)
    ready = await _agent_ready() if isinstance(doc, dict) and doc.get("verb") == "check" else None
    return await asyncio.to_thread(handle, doc, ready, pids, stop)


async def _serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        pid, uid = peer(writer.get_extra_info("socket"))
        try:
            raw = await asyncio.wait_for(reader.readline(), timeout=10)
        except (ValueError, asyncio.LimitOverrunError):
            raw = b""
        status_code, body = await answer(raw, pid, uid)
        writer.write(json.dumps({"status": status_code, "body": body}, ensure_ascii=False).encode("utf-8"))
        await writer.drain()
    except Exception:  # noqa: BLE001 - one caller must not end the door
        logger.warning("issue-radar-ee: a door request failed", exc_info=True)
    finally:
        writer.close()
        with contextlib.suppress(Exception):
            await writer.wait_closed()
