"""Step runner (#26, design v0.1 task T7).

A step is a background job the app runs on a schedule for one binding, under its
own role and without a model (``docs/modules/merger.md``, "Steps"). In v0.1 the
step names are the step roles (``merger``, ``triager``), which is also what the
shims read from a step's directory (``identities.md``, "Shims", rule 2).

Every run:

1. Resolves the step role's credential for the binding. No credential, or a
   ``CredentialError``, ends the run ``refused``; it never runs under the owner.
2. Reads the default branch and its head SHA from the forge API (as
   ``automation``), fetches that branch into ``steps_root/<binding>/<step>/repo``
   and checks out a detached worktree ``runs/<sha12>`` at that SHA. A fetched
   head that differs from the API's, or a worktree whose HEAD is not that SHA
   (a local commit) or that is not a worktree of the step repository, ends the
   run ``refused`` with ``head_mismatch``. A worktree at that SHA with any change
   or extra file (a step's cache, say) is checked out again from scratch
   (``recreated`` in the run log). Code from a feature branch or a merge request
   never runs.
3. ``command``: runs ``run`` (a list argv) in that worktree with an environment
   built from nothing (:func:`step_env`), in its own process group, stdin closed.
   On ``timeout_secs`` the whole group gets SIGTERM, then SIGKILL. ``builtin``:
   calls the function registered with :func:`register_builtin` (T8's merger).
4. Appends one line to ``<app data>/steps/<binding>.<step>.jsonl`` with the
   outcome and the scrubbed tails of stdout and stderr. The log is rotated to
   the last :data:`RUNS_KEPT` runs, only the newest :data:`TAILS_KEPT` with tails.

The schedule is one asyncio loop ticking every :data:`TICK_SECS` on wall-clock
time. A step is due when ``now >= last_end + every_secs``, so a gateway that slept
past several slots runs the step once after waking. One run per (binding, step)
at a time. Before each run the runner asks :func:`may_run`: Stop, the shims, and for a
``triager`` or ``merger`` step whether this gateway runs that role for the repository
(``ee_gateway.role_here``, #568).

Steps live in ``<app data>/steps.json`` (``{"version": 1, "bindings": {<binding>:
{<step>: spec}}}``), written by reconcile (T6) through :func:`put_step`.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import contextlib
import contextvars
import json
import logging
import os
import re
import secrets as _secrets
import shutil
import signal
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import partial
from pathlib import Path
from typing import Any
from urllib.parse import quote

from aiohttp import web

from . import ee_creds, ee_git_ssh, ee_shim, ee_via, identity

logger = logging.getLogger("kirocrew.app.issue-radar.steps")

TICK_SECS = 5
DEFAULT_EVERY_SECS = 60
MIN_EVERY_SECS = 30
DEFAULT_TIMEOUT_SECS = 600
MAX_TIMEOUT_SECS = 1800
KILL_GRACE_SECS = 10
TAIL_BYTES = 64 * 1024
RUNS_KEPT = 500
#: The run log is appended to; past this size it is rotated (:func:`_rotate`).
LOG_MAX_BYTES = 8 * 1024 * 1024
#: Runs that keep their stdout and stderr tails when the log is rotated.
TAILS_KEPT = 20
#: Runs per page of ``GET /steps/runs``.
RUNS_PAGE_MAX = 100
RUN_ID_RE = re.compile(r"r_[0-9a-f]{8}")
#: A log holds at most about this many runs between rotations (:func:`_append_run`).
RUNS_IN_LOG_MAX = 2 * RUNS_KEPT
WORKTREES_KEPT = 3
GIT_TIMEOUT_SECS = 300
KINDS = ("command", "builtin")
STEP_NAMES = ee_shim.STEP_ROLES
STEP_KEYS = ("kind", "run", "rules_file", "every_secs", "timeout_secs", "env", "secrets")
ENV_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")
#: ``env`` holds plain values only; anything secret goes into ``secrets``.
ENV_SECRET_RE = re.compile(r"TOKEN|SECRET|KEY|PASSWORD", re.IGNORECASE)
#: Names the runner sets itself or that change how programs load code.
#: Compared case-insensitively.
ENV_RESERVED = ("PATH", "HOME", "TMPDIR", "LANG", "USER", "LOGNAME", "SHELL", "NETRC", "ENV", "BASH_ENV",
                "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "CURL_CA_BUNDLE", "REQUESTS_CA_BUNDLE",
                "NODE_OPTIONS", "NODE_EXTRA_CA_CERTS", "PERL5OPT", "PERL5LIB", "RUBYOPT", "GCONV_PATH")
ENV_RESERVED_PREFIX = ("IR_EE_", "GIT", "GH_", "GLAB_", "LD_", "DYLD_", "PYTHON", "KIRO", "AWS_", "SSL_", "SSH_",
                       "LC_")
STEPS_POOL_SIZE = 4
SECRET_RE = re.compile(r"^role:([a-z]+)$")
BRANCH_RE = re.compile(r"^(?!-)(?!.*\.\.)[A-Za-z0-9._/-]{1,255}$")
SHA_RE = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
#: Token shapes scrubbed from every tail even when not one of the run's own values.
TOKEN_SHAPED = re.compile(
    r"(?:glpat-|gldt-|glptt-|glrt-|glcbt-|ghp_|gho_|ghu_|ghs_|ghr_|github_pat_)[A-Za-z0-9_\-.]{8,}"
)
REDACTED = "[redacted]"
#: Protocols the runner's own git may use; tests add ``file``.
GIT_PROTOCOLS = "https"
STEP_PATH = ("/usr/local/bin", "/opt/homebrew/bin", "/usr/bin", "/bin")

_now: Callable[[], float] = time.time  # seam for tests
_lock = threading.Lock()
_log_lock = threading.Lock()
_running: set[tuple[str, str]] = set()
_procs: dict[tuple[str, str], subprocess.Popen] = {}
#: Steps Hard stop ended (#166): their run is logged ``stopped``, not ``failed``.
_hard_stopped: set[tuple[str, str]] = set()
_last_end: dict[tuple[str, str], float] = {}
#: A run that the stop transition kept from starting (#166, #226).
STOPPED_BEFORE_START = {"outcome": "stopped", "summary": "not run: the factory is stopped on this gateway"}
_appends: dict[Path, int] = {}
_builtins: dict[str, Callable[[StepContext], dict[str, Any]]] = {}
_task: asyncio.Task | None = None
_legacy: asyncio.Future | None = None
_executor: concurrent.futures.ThreadPoolExecutor | None = None
_tasks: set[asyncio.Future] = set()
_legacy_at = 0.0
_bad_store_logged: str | None = None


class StepError(Exception):
    """A route answer other than 200, or a run refused before it started."""

    def __init__(self, status: int, code: str, message: str, detail: str = "") -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        #: Git's own error text, scrubbed and longer than the message keeps. For a caller
        #: that looks for a marker in it; never shown and never logged.
        self.detail = detail


@dataclass(frozen=True)
class StepContext:
    """What a ``builtin`` step gets (T8): the binding, the role it runs as and the
    verified default-branch checkout. The function runs under
    ``identity.acting_as(role, binding)``."""

    run_id: str
    binding: str
    step: str
    role: str
    forge_kind: str  # gitlab | github
    host: str
    project: str
    default_branch: str
    sha: str
    worktree: Path
    spec: dict[str, Any] = field(default_factory=dict)


def register_builtin(step: str, fn: Callable[[StepContext], dict[str, Any]]) -> None:
    """Make *fn* the ``builtin`` implementation of *step* (T8: the merger).

    *fn* returns ``{"outcome": "ok"|"failed"|"refused", "summary": str,
    "actions": [str], "error": code}``; only ``summary`` is required. It runs in a
    worker thread with no timeout of its own: keep its forge calls bounded."""
    if step not in STEP_NAMES:
        raise ValueError(f"not a step name: {step}")
    _builtins[step] = fn


def may_run(binding: str | None, step: str) -> bool:
    """Whether this gateway runs *binding*'s *step* now (``None``: the old merger
    sweep of a repository without a binding). Off for a ``merger`` or ``triager`` step
    whose repository's row has no account of its own here or is switched off (#568),
    and for a binding while the shims are not installed."""
    from . import ee_gateway

    if ee_gateway.stopped():
        return False  # #166: Stop holds every step and the old sweep; step_runs stays as it is
    return ee_gateway.step_runs(binding, step)


def hard_stop_steps() -> int:
    """Hard stop (#166): end every running ``command`` step's process group, SIGTERM
    and then SIGKILL after ``KILL_GRACE_SECS``. Its run is logged ``stopped``. Call
    it off the event loop. Returns how many it ended."""
    with _lock:
        procs = dict(_procs)
        _hard_stopped.update(procs)
    for proc in procs.values():
        _kill_group(proc, signal.SIGTERM)
    deadline = time.monotonic() + KILL_GRACE_SECS
    for proc in procs.values():
        try:
            proc.wait(timeout=max(0.0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            _kill_group(proc, signal.SIGKILL)
    return len(procs)


# ------------------------------------------------------------------ store


def _data_dir() -> Path:
    from .store import APP_NAME, app_data_dir

    return app_data_dir(APP_NAME)


def steps_path() -> Path:
    return _data_dir() / "steps.json"


def check_step(step: str, spec: Any) -> list[str]:
    """Problems with one step, as ``"<field>: <message>"``; empty when it is valid."""
    if step not in STEP_NAMES:
        return [f"step: must be one of {', '.join(STEP_NAMES)} (the step name is its role)"]
    if not isinstance(spec, dict):
        return ["step: must be a mapping"]
    out = [f"{k}: unknown key" for k in spec if k not in STEP_KEYS]
    kind = spec.get("kind")
    if kind == "command":
        run = spec.get("run")
        if not isinstance(run, list) or not run or not all(isinstance(x, str) and x and "\x00" not in x for x in run):
            out.append("run: must be a non-empty list of strings (argv)")
        elif any(TOKEN_SHAPED.search(x) for x in run):
            out.append("run: looks like it holds a token; pass it through secrets")
    elif kind == "builtin":
        if not isinstance(spec.get("rules_file"), str) or not _repo_path_ok(spec["rules_file"]):
            out.append("rules_file: a builtin step needs rules_file, a relative path inside the repository")
    else:
        out.append(f"kind: must be one of {', '.join(KINDS)}")
    every = spec.get("every_secs", DEFAULT_EVERY_SECS)
    if isinstance(every, bool) or not isinstance(every, int) or every < MIN_EVERY_SECS:
        out.append(f"every_secs: must be an integer >= {MIN_EVERY_SECS}")
    t = spec.get("timeout_secs", DEFAULT_TIMEOUT_SECS)
    if isinstance(t, bool) or not isinstance(t, int) or not 0 < t <= MAX_TIMEOUT_SECS:
        out.append(f"timeout_secs: must be an integer from 1 to {MAX_TIMEOUT_SECS}")
    env = spec.get("env") or {}
    if not isinstance(env, dict):
        out.append("env: must be a mapping")
        env = {}
    secrets = spec.get("secrets") or {}
    if not isinstance(secrets, dict):
        out.append("secrets: must be a mapping")
        secrets = {}
    for name, value in env.items():
        if not isinstance(name, str) or not ENV_NAME_RE.match(name):
            out.append("env: names must be environment variable names")
        elif ENV_SECRET_RE.search(name):
            out.append(f"env.{name}: a TOKEN, SECRET, KEY or PASSWORD goes into secrets, not env")
        elif _reserved(name):
            out.append(f"env.{name}: set by the runner, cannot be overridden")
        if not isinstance(value, str) or "\x00" in value:
            out.append("env: values must be strings")
    for name, value in secrets.items():
        if not isinstance(name, str) or not ENV_NAME_RE.match(name) or _reserved(name):
            out.append(f"secrets: {name!r} is not a variable name the runner may set")
        m = SECRET_RE.match(value) if isinstance(value, str) else None
        # Only the step's own role or automation: a step never gets a person's
        # (operator) token or another step's.
        if not m or m.group(1) not in (step, identity.AUTOMATION):
            out.append(f"secrets: values must be role:{step} or role:{identity.AUTOMATION}")
        if name in env:
            out.append(f"secrets.{name}: also in env")
    return out


def _reserved(name: str) -> bool:
    up = name.upper()
    return up in ENV_RESERVED or up.startswith(ENV_RESERVED_PREFIX)


def _repo_path_ok(path: str) -> bool:
    """A relative path inside the checkout: no absolute path, no ``..``, no ``\\``."""
    parts = path.split("/")
    return bool(path) and not path.startswith("/") and "\\" not in path and "\x00" not in path and \
        ".." not in parts and "" not in parts


def _normal(spec: dict[str, Any]) -> dict[str, Any]:
    out = dict(spec)
    out.setdefault("every_secs", DEFAULT_EVERY_SECS)
    out.setdefault("timeout_secs", DEFAULT_TIMEOUT_SECS)
    return out


def load_steps(path: Path | None = None) -> dict[str, dict[str, dict[str, Any]]]:
    """``{binding: {step: spec}}`` with defaults filled in. No file: no steps.
    Raises :class:`StepError` (``config_invalid``) for a file that cannot be
    used; then no step runs (fail closed)."""
    p = path or steps_path()
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise StepError(409, "config_invalid", f"{p.name} is not readable JSON ({type(exc).__name__})") from None
    if not isinstance(doc, dict) or doc.get("version") != 1 or not isinstance(doc.get("bindings"), dict):
        raise StepError(409, "config_invalid", f"{p.name} must be {{version: 1, bindings: {{...}}}}")
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for binding, steps in doc["bindings"].items():
        if not isinstance(binding, str) or not ee_creds.REF_RE.match(binding) or not isinstance(steps, dict):
            raise StepError(409, "config_invalid", f"{p.name}: bad binding entry {binding!r}")
        for step, spec in steps.items():
            problems = check_step(step, spec)
            if problems:
                raise StepError(409, "config_invalid", f"{p.name}: {binding}/{step}: {problems[0]}")
            out.setdefault(binding, {})[step] = _normal(spec)
    return out


def _save(doc: dict[str, dict[str, dict[str, Any]]]) -> None:
    p = steps_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f".{p.name}.{os.getpid()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump({"version": 1, "bindings": doc}, fh, indent=2, sort_keys=True)
        fh.write("\n")
    os.replace(tmp, p)


def put_step(binding: str, step: str, spec: dict[str, Any]) -> dict[str, Any]:
    """Create or replace one step (reconcile, T6). Raises :class:`StepError`
    ``config_invalid`` with the first problem."""
    if not isinstance(binding, str) or not ee_creds.REF_RE.match(binding):
        raise StepError(400, "config_invalid", "binding id must match " + ee_creds.REF_RE.pattern)
    problems = check_step(step, spec)
    if problems:
        raise StepError(400, "config_invalid", "; ".join(problems))
    with _lock:
        doc = load_steps()
        raw = {b: {s: dict(v) for s, v in steps.items()} for b, steps in doc.items()}
        raw.setdefault(binding, {})[step] = dict(spec)
        _save(raw)
    return {"binding": binding, "step": step, **_normal(spec)}


def delete_step(binding: str, step: str) -> bool:
    """Remove one step; ``False`` when there was none. Its run log stays."""
    with _lock:
        doc = load_steps()
        if step not in doc.get(binding, {}):
            return False
        del doc[binding][step]
        if not doc[binding]:
            del doc[binding]
        _save(doc)
    return True


# ---------------------------------------------------------------- run log


def _log_path(binding: str, step: str) -> Path:
    return _data_dir() / "steps" / f"{binding}.{step}.jsonl"


def _append_run(record: dict[str, Any]) -> None:
    """Append one line; past :data:`LOG_MAX_BYTES` the file is rotated (:func:`_rotate`)."""
    p = _log_path(record["binding"], record["step"])
    line = json.dumps(record, sort_keys=True) + "\n"
    with _log_lock:
        p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if p not in _appends:
            # The count of runs comes from the log itself the first time, so a
            # gateway restart does not let it grow past RUNS_IN_LOG_MAX.
            _appends[p] = _count_lines(p)
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as fh:
            fh.write(line)
        _appends[p] += 1
        # Past RUNS_IN_LOG_MAX runs or the size cap, keep the last RUNS_KEPT.
        if _appends[p] > RUNS_IN_LOG_MAX or p.stat().st_size > LOG_MAX_BYTES:
            _appends[p] = _rotate(p)


def _activity_run(binding: str, step: str, rec: dict[str, Any]) -> None:
    """#710: a step run in the Activity log, when its outcome is not the last run's. The line
    names the run by ``ref`` (its ``run_id``); the run's own record is not copied."""
    from . import ee_activity

    outcome = str(rec.get("outcome") or "")
    reason = "_".join(x for x in (outcome, ee_activity.code(rec.get("error")) if rec.get("error") else "") if x)
    key = f"step:{step}"
    ee_activity.clear("step", binding=binding, key=key, keep={reason})
    ee_activity.condition("step", "step_run", reason=reason, binding=binding, key=key, ref=str(rec.get("run_id") or ""),
                     text=f"{step}: {outcome}" + (f" ({rec['error']})" if rec.get("error") else "")
                     + (f": {rec['summary']}" if outcome != "ok" and rec.get("summary") else ""))
    ee_activity.ran("step", outcome == "ok", f"{binding} {step}: {outcome}")


def _count_lines(p: Path) -> int:
    try:
        with open(p, "rb") as fh:
            return sum(chunk.count(b"\n") for chunk in iter(lambda: fh.read(1 << 20), b""))
    except FileNotFoundError:
        return 0


def _no_tails(rec: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in rec.items() if not k.endswith("_tail")}


def _rotate(p: Path) -> int:
    """Keep the last :data:`RUNS_KEPT` runs, the tails only of the newest
    :data:`TAILS_KEPT`, and at most half of :data:`LOG_MAX_BYTES`, so the next
    rotation is many runs away."""
    lines = p.read_text(encoding="utf-8").splitlines()[-RUNS_KEPT:]
    out: list[str] = []
    for i, line in enumerate(lines):
        if i < len(lines) - TAILS_KEPT:
            with contextlib.suppress(ValueError):
                rec = json.loads(line)
                if isinstance(rec, dict):
                    line = json.dumps(_no_tails(rec), sort_keys=True)
        out.append(line)
    size = sum(len(x.encode("utf-8")) + 1 for x in out)
    while len(out) > 1 and size > LOG_MAX_BYTES // 2:
        size -= len(out.pop(0).encode("utf-8")) + 1
    tmp = p.with_name(f".{p.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out) + "\n")
    os.replace(tmp, p)
    return len(out)


def _last_lines(path: Path, n: int) -> list[str]:
    """The last *n* lines of *path*, read from its end."""
    with open(path, "rb") as fh:
        pos = fh.seek(0, os.SEEK_END)
        buf = b""
        while pos > 0 and buf.count(b"\n") <= n:
            size = min(64 * 1024, pos)
            pos -= size
            fh.seek(pos)
            buf = fh.read(size) + buf
    lines = buf.split(b"\n")
    if pos > 0:
        lines = lines[1:]  # the first one may be cut
    return [x.decode("utf-8", errors="replace") for x in lines if x.strip()][-n:]


def read_runs(binding: str, step: str, limit: int | None = 50) -> list[dict[str, Any]]:
    """The last *limit* runs (``None``: all of the log), newest first."""
    path = _log_path(binding, step)
    try:
        if limit is None:
            lines = path.read_text(encoding="utf-8").splitlines()
        else:
            lines = _last_lines(path, limit)
    except FileNotFoundError:
        return []
    out = []
    for line in reversed(lines):
        with contextlib.suppress(ValueError):
            rec = json.loads(line)
            if isinstance(rec, dict):
                out.append(rec)
    return out


def _iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _epoch(iso: Any) -> float | None:
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def last_end(binding: str, step: str) -> float | None:
    key = (binding, step)
    if key not in _last_end:
        runs = read_runs(binding, step, 1)
        end = _epoch(runs[0].get("ended_at")) if runs else None
        if end is None:
            return None
        _last_end[key] = end
    return _last_end[key]


def next_due(binding: str, step: str, spec: dict[str, Any], now: float) -> float:
    """When the step is due: *now* for a step that never ran."""
    end = last_end(binding, step)
    return now if end is None else end + int(spec["every_secs"])


# ------------------------------------------------------------- scrubbing


def scrub(text: str, values: list[str]) -> str:
    """*text* without any of *values* (the run's own tokens) or token-shaped strings."""
    for v in sorted({v for v in values if v and len(v) >= 4}, key=len, reverse=True):
        text = text.replace(v, REDACTED)
    return TOKEN_SHAPED.sub(REDACTED, text)


class _Tail:
    """Reads a pipe to its end and keeps only the last :data:`TAIL_BYTES`."""

    def __init__(self, pipe: Any) -> None:
        self.buf = bytearray()
        self.cut = False
        self.thread = threading.Thread(target=self._read, args=(pipe,), daemon=True)
        self.thread.start()

    def _read(self, pipe: Any) -> None:
        with contextlib.suppress(OSError, ValueError):
            for chunk in iter(partial(pipe.read1, 65536), b""):
                self.buf += chunk
                if len(self.buf) > 2 * TAIL_BYTES:
                    del self.buf[: len(self.buf) - TAIL_BYTES]
                    self.cut = True
        with contextlib.suppress(OSError):
            pipe.close()

    def text(self, values: list[str]) -> str:
        self.thread.join(timeout=5)
        data = bytes(self.buf[-TAIL_BYTES:])
        text = data.decode("utf-8", errors="replace")
        if self.cut or len(self.buf) > TAIL_BYTES:
            # The first line may be the end of a cut token: drop it.
            text = text.split("\n", 1)[1] if "\n" in text else ""
        return scrub(text, values)


# -------------------------------------------------------------- checkout


def _real_git() -> str:
    git = ee_shim.real_program("git", ee_shim.shim_dir())
    if not git:
        raise StepError(500, "git_missing", "no real git found")
    return git


def _git_env(token: str | None = None) -> dict[str, str]:
    """The runner's own git: no owner config, helpers, hooks or SSH."""
    env = {
        "PATH": os.pathsep.join(STEP_PATH),
        "HOME": str(Path.home()),
        "LANG": "C",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_ALLOW_PROTOCOL": GIT_PROTOCOLS,
        "GIT_NO_REPLACE_OBJECTS": "1",
    }
    # KIROCREW_HOME: a step's shim reads the same data home (and vault) as the gateway.
    for name in ("SSL_CERT_FILE", "SSL_CERT_DIR", "KIROCREW_HOME"):
        if os.environ.get(name):
            env[name] = os.environ[name]
    if token:
        env["IR_EE_FETCH_TOKEN"] = token
    return env


#: No background work after a command: git 2.54 starts `git maintenance run --auto` detached after a
#: fetch that writes a ref, which can still be writing into a checked folder (#38).
_NO_BACKGROUND = ("-c", "maintenance.auto=false", "-c", "gc.auto=0", "-c", "fetch.writeCommitGraph=false")
_SAFE_GIT = ("-c", f"core.hooksPath={os.devnull}", "-c", "core.fsmonitor=false", "-c", "protocol.ext.allow=never",
             "-c", "http.followRedirects=false", *_NO_BACKGROUND)


def _git(args: list[str], *, cwd: Path, token: str | None = None, user: str = "oauth2", host: str = "",
         raw: bool = False, ceiling: Path | None = None) -> Any:
    """git's stdout, stripped; the bytes as they are with *raw*. With *ceiling*,
    git never looks for a repository in that directory or above it."""
    argv = [_real_git(), *_SAFE_GIT, "-c", "credential.helper="]
    # Where this host's git goes: https://<host>, or the forge's local sign-in
    # proxy (ee_via). The remote keeps the forge's own address (the shims and the
    # checks read it); this git alone is sent to the proxy, and the token helper
    # is bound to the proxy's full address, port included.
    base = ee_via.git_base(host) if host else ""
    # A forge that takes git over SSH only (ee_git_ssh): this git goes there under
    # the person's own key, and no token goes to it at all.
    ssh = ee_git_ssh.of_host(host) if host else None
    if ssh:
        argv += ["-c", f"url.{ee_git_ssh.base(ssh)}/.insteadOf=https://{host}/"]
        token = None
    elif host and base != f"https://{host}":
        # No outbound web proxy for it: an empty value switches git's proxy off.
        argv += ["-c", f"url.{base}/.insteadOf=https://{host}/", "-c", f"http.{base}/.proxy="]
    if token:
        # The token reaches git only in its environment; the helper prints it,
        # and only for the binding's host (a rewritten URL gets nothing).
        argv += ["-c", f"credential.{base}.helper="
                 f'!f() {{ echo username={user}; echo "password=$IR_EE_FETCH_TOKEN"; }}; f']
    env = _git_env(token)
    if ssh:
        # Only ssh, the person's own agent, and an ssh that never waits for a person.
        env.update(GIT_ALLOW_PROTOCOL="ssh", GIT_SSH_COMMAND=ee_git_ssh.SSH_COMMAND)
        if os.environ.get("SSH_AUTH_SOCK"):
            env["SSH_AUTH_SOCK"] = os.environ["SSH_AUTH_SOCK"]
    elif base.startswith("http://"):
        env["GIT_ALLOW_PROTOCOL"] = "http"  # only for a forge whose via is http, and then only http
    if ceiling is not None:
        env["GIT_CEILING_DIRECTORIES"] = str(ceiling)
    # The git command that talks to the code host over SSH, if this is one: it may come
    # after options of git itself (the design chat's calls start with `-c ...`).
    verb = next((a for a in args if a in _SSH_NETWORK), "") if ssh else ""
    proc = subprocess.run(
        [*argv, *args], cwd=cwd, env=env, capture_output=True, text=not raw,
        timeout=GIT_TIMEOUT_SECS, stdin=subprocess.DEVNULL, check=False,
    )
    if proc.returncode != 0:
        err = proc.stderr.decode(errors="replace") if raw else proc.stderr
        said = scrub(err.strip()[-300:], [token or ''])
        full = scrub(err.strip()[-DETAIL_CHARS:], [token or ''])
        if verb:
            if ee_git_ssh.refused(err):
                # The person's sign-in has expired: said as that, and noted for the one needs-you row.
                raise StepError(502, ee_git_ssh.SIGN_IN_CODE, ee_git_ssh.note_refused(host))
            raise StepError(502, "git_failed", f"git {verb} failed. {ee_git_ssh.hint(ssh, err)} ({said[-160:]})", full)
        raise StepError(502, "git_failed", f"git {args[0]} failed: {said}", full)
    if verb:
        ee_git_ssh.note_answer(host)  # a sign-in noted as expired works again
    return proc.stdout if raw else proc.stdout.strip()


DETAIL_CHARS = 2000  # how much of git's error text a StepError keeps in ``detail``

_SSH_NETWORK = ("fetch", "push", "ls-remote")  # the git commands of the app that talk to the code host


def _step_dir(binding: str, step: str) -> Path:
    """``steps_root/<binding>/<step>``, real directories only, with the marker the
    shim checks (``ee_shim.write_step_marker``)."""
    root = ee_shim.steps_root()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    for d in (root / binding, root / binding / step):
        if os.path.islink(d) or (d.exists() and not d.is_dir()):
            raise StepError(409, "step_dir_invalid", f"{d} is not a real directory")
    ee_shim.write_step_marker(binding, step)
    for d in (root / binding, root / binding / step):
        os.chmod(d, 0o700)  # mkdir(parents=True) leaves the umask's mode on the binding level
    return root / binding / step


def remote_url(forge_kind: str, host: str, project: str) -> str:
    return f"https://{host}/{project}.git"


def _no_link(path: Path) -> None:
    if os.path.islink(path):
        raise StepError(409, "step_dir_invalid", f"{path} is a symlink")


def _prepare(ctx: dict[str, Any], fetch_token: str | None) -> Path:
    """Fetch the default branch, check it against the API head, and return a
    clean detached worktree at that SHA. Raises :class:`StepError`."""
    d = _step_dir(ctx["binding"], ctx["step"])
    repo, runs = d / "repo", d / "runs"
    for p in (repo, runs):
        _no_link(p)
    url = remote_url(ctx["forge_kind"], ctx["host"], ctx["project"])
    # repo/.git is writable by the step's own code (same OS user), so it is not
    # trusted: before any git command reads it, it is cut back to what the runner
    # itself makes (:func:`_reset_git_state`), or made again from nothing.
    reset = _reset_git_state(repo, runs, url)
    branch, sha = ctx["default_branch"], ctx["sha"]
    user = "x-access-token" if ctx["forge_kind"] == "github" else "oauth2"
    _git(["fetch", "-q", "--no-tags", "origin", f"+refs/heads/{branch}:refs/remotes/origin/{branch}"],
         cwd=repo, token=fetch_token, user=user, host=ctx["host"])
    fetched = _git(["rev-parse", "--verify", f"refs/remotes/origin/{branch}^{{commit}}"], cwd=repo)
    if fetched != sha:
        raise StepError(409, "head_mismatch", f"origin/{branch} is {fetched[:12]}, the forge says {sha[:12]}")
    if _git(["for-each-ref", "--format=%(refname)", "refs/replace/"], cwd=repo):
        raise StepError(409, "head_mismatch", "the step repository has replace refs")
    runs.mkdir(exist_ok=True, mode=0o700)
    wt = runs / sha[:12]
    _no_link(wt)
    if not wt.exists():
        _git(["worktree", "prune"], cwd=repo)
        _git(["worktree", "add", "-q", "--detach", str(wt), sha], cwd=repo)
    hint = f"; remove {wt} to check it out again"
    if os.path.dirname(os.path.realpath(wt)) != os.path.realpath(runs) or os.path.realpath(
        _git(["rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=wt)
    ) != os.path.realpath(repo / ".git") or os.path.realpath(
        # its own record, the one _reset_git_state checked, not one the step made
        _git(["rev-parse", "--path-format=absolute", "--git-dir"], cwd=wt)
    ) != os.path.realpath(repo / ".git" / "worktrees" / wt.name):
        raise StepError(409, "head_mismatch", f"{wt} is not a worktree of the step repository{hint}")
    head = _git(["rev-parse", "HEAD"], cwd=wt)
    if head != sha:
        raise StepError(409, "head_mismatch",
                        f"the checkout is at {head[:12]}, not the default branch head {sha[:12]}{hint}")
    # A worktree checked out under the git state just replaced (a smudge filter,
    # say) is checked out again under the clean one, like a dirty one. A moved
    # HEAD was refused above, whatever else changed.
    dirty = not _clean(wt) or not _tree_ok(wt, sha)
    if reset or dirty:
        # A step that leaves a file in its checkout (a cache, a .venv, a log) must
        # not stop every later run until the default branch moves. HEAD is the
        # verified commit, so check that commit out again from scratch; the code
        # that runs is still exactly the verified head.
        _remove_worktree(repo, wt)
        if os.path.lexists(wt):
            raise StepError(409, "head_mismatch", f"the checkout at {sha[:12]} has extra files that cannot be "
                            f"removed{hint}")
        _git(["worktree", "add", "-q", "--detach", str(wt), sha], cwd=repo)
        ctx["recreated"] = "dirty checkout" if dirty else "git state reset"
        if _git(["rev-parse", "HEAD"], cwd=wt) != sha or not _clean(wt) or not _tree_ok(wt, sha):
            raise StepError(409, "head_mismatch", f"the checkout at {sha[:12]} has local changes or extra files{hint}")
    os.utime(wt)
    _prune(repo, runs, keep=wt)
    return wt


_GIT_CONFIG = """\
[core]
\trepositoryformatversion = 0
\tfilemode = true
\tbare = false
\tlogallrefupdates = true
\tcommitGraph = false
{platform}[gc]
\twriteCommitGraph = false
[remote "origin"]
\turl = {url}
\tfetch = +refs/heads/*:refs/remotes/origin/*
"""
#: What ``repo/.git`` may hold: the files and directories git itself writes for
#: an init, a fetch and detached worktrees. Anything else (``commondir``,
#: ``info/``, ``hooks/``, a ``gitdir`` file, ...) can redirect or extend git's
#: state and is removed before the runner's git reads it.
_GIT_TOP = frozenset({"config", "description", "HEAD", "FETCH_HEAD", "ORIG_HEAD", "packed-refs", "index",
                      "COMMIT_EDITMSG", "logs", "objects", "refs", "worktrees"})
#: ``objects/info`` may hold only the pack list. ``alternates`` and
#: ``http-alternates`` would add another object store; a commit graph (off in
#: the config) could give a commit another root tree.
_GIT_OBJECTS_INFO = frozenset({"packs"})
#: What git writes into ``worktrees/<name>/`` for a detached worktree.
_GIT_WORKTREE = frozenset({"commondir", "gitdir", "HEAD", "ORIG_HEAD", "FETCH_HEAD", "index", "logs", "refs",
                           "COMMIT_EDITMSG", "AUTO_MERGE"})


def _case_insensitive(d: Path) -> bool:
    probe = d / f".ee-case-{os.getpid()}-{threading.get_ident()}"
    probe.touch()
    try:
        return os.path.exists(str(probe).upper().replace(str(d).upper(), str(d), 1))
    finally:
        probe.unlink()


def _remove_path(path: Path) -> None:
    if os.path.islink(path) or path.is_file():
        path.unlink()
    elif path.is_dir():
        _force_rmtree(path)


def _reset_git_state(repo: Path, runs: Path, url: str) -> bool:
    """Cut ``repo/.git`` back to what the runner makes, before any git command
    reads it: ``config`` written from scratch (no filter, hook, include or
    worktree-config setting), nothing outside :data:`_GIT_TOP`, nothing in
    ``objects/info`` but git's own indexes, and only worktree records whose
    ``commondir`` and ``gitdir`` are the ones ``git worktree add`` writes for
    ``runs/<name>``. A ``.git`` that fails :func:`_git_dir_trusted` (a file or a
    link, a link anywhere inside, or a git or common directory elsewhere) is
    deleted with the repository and made again from nothing (the next fetch
    fills it). Last, git itself must report ``repo/.git`` as both
    its git directory and its common directory.

    True when something a step could have written was replaced or removed; the
    caller then checks the worktree out again."""
    if any(c in url for c in "\n\r\t \"\\") or not url:
        raise StepError(409, "step_dir_invalid", "the remote URL cannot be written into git's config")
    g = repo / ".git"
    changed = False
    if os.path.lexists(repo) and not _git_dir_trusted(repo):
        _force_rmtree(repo)  # made again from nothing; the fetch below fills it
        if os.path.lexists(repo):  # a part that cannot be removed is never cleaned in place
            raise StepError(409, "step_dir_invalid", f"{repo} is not a trusted repository and cannot be removed")
        changed = True
    fresh = not os.path.lexists(g)
    if fresh:
        _remove_path(runs)  # worktrees of a repository that is gone
        repo.mkdir(mode=0o700, exist_ok=True)
        _git(["init", "-q"], cwd=repo)
    platform = "\tignorecase = true\n" if _case_insensitive(g) else ""
    if os.uname().sysname == "Darwin":
        platform += "\tprecomposeunicode = true\n"
    want = _GIT_CONFIG.format(platform=platform, url=url)
    cfg = g / "config"
    try:
        have: str | None = cfg.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        have = None
    if have != want:
        changed = changed or not fresh
        tmp = g / f".config.{os.getpid()}.{threading.get_ident()}.tmp"
        with contextlib.suppress(FileNotFoundError):
            tmp.unlink()  # a name planted there (a link) is never followed
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(want)
        os.replace(tmp, cfg)
    extras = [g / n for n in os.listdir(g) if n not in _GIT_TOP]
    info = g / "objects" / "info"
    if info.is_dir():
        extras += [info / n for n in os.listdir(info) if n not in _GIT_OBJECTS_INFO]
    wts = g / "worktrees"
    if wts.is_dir():
        for name in os.listdir(wts):
            if not _worktree_record_ok(wts / name, runs / name):
                extras += [wts / name, runs / name]
    for path in extras:
        if os.path.lexists(path):
            _remove_path(path)
            # git init writes info/ and hooks/, and an older git also branches/ (Debian's
            # 2.39 does, 2.54 does not); removing those is not a step's doing.
            changed = changed or not (fresh and path.name in ("info", "hooks", "branches") and path.parent == g)
    real = os.path.realpath(g)
    for flag in ("--git-dir", "--git-common-dir"):
        where = _git(["rev-parse", "--path-format=absolute", flag], cwd=repo, ceiling=repo.parent)
        if os.path.realpath(where) != real:
            raise StepError(409, "step_dir_invalid", f"git reads {where} for {repo}, not its own .git")
    return changed


def _git_dir_trusted(repo: Path) -> bool:
    """Whether ``repo/.git`` can be cleaned in place: a real directory with no
    link anywhere inside it, which git itself reports as both its git directory
    and its common directory (no ``commondir``, no ``gitdir:`` file). Anything
    else is not cleaned name by name; the repository is made again."""
    g = repo / ".git"
    if os.path.islink(g) or not g.is_dir():
        return False
    for root, dirs, files in os.walk(g, followlinks=False):
        if any(os.path.islink(os.path.join(root, n)) for n in (*dirs, *files)):
            return False
    real = os.path.realpath(g)
    for flag in ("--git-dir", "--git-common-dir"):
        try:
            where = _git(["rev-parse", "--path-format=absolute", flag], cwd=repo, ceiling=repo.parent)
        except StepError:
            return False
        if os.path.realpath(where) != real:
            return False
    return True


def _worktree_record_ok(rec: Path, wt: Path) -> bool:
    """``worktrees/<name>`` exactly as ``git worktree add`` writes it for
    ``runs/<name>``: a real directory of known files, ``commondir`` = ``../..``
    and ``gitdir`` = ``runs/<name>/.git``."""
    try:
        if os.path.islink(rec) or not rec.is_dir() or set(os.listdir(rec)) - _GIT_WORKTREE:
            return False
        if any(os.path.islink(rec / n) for n in os.listdir(rec)):
            return False
        common = (rec / "commondir").read_text(encoding="utf-8").strip()
        gitdir = (rec / "gitdir").read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return False
    return common == "../.." and os.path.realpath(gitdir) == os.path.realpath(wt / ".git")


def _tree_ok(wt: Path, sha: str) -> bool:
    """The index of *wt* is exactly the tree of *sha*, as read from the commit."""
    return _git(["write-tree"], cwd=wt) == _git(["rev-parse", f"{sha}^{{tree}}"], cwd=wt)


def _clean(wt: Path) -> bool:
    """No change, untracked or ignored file, and no index flag in *wt*."""
    if _git(["status", "--porcelain", "--ignored", "--untracked-files=all"], cwd=wt):
        return False
    # assume-unchanged / skip-worktree flags hide an edited file from status.
    return not [ln for ln in _git(["ls-files", "-v"], cwd=wt).splitlines() if ln and not ln.startswith("H ")]


def _force_rmtree(path: Path) -> None:
    """Remove *path* even when a step left read-only directories in it (a Go
    module cache, say): each directory is made writable before it is entered.
    Symlinks are never followed."""
    with contextlib.suppress(OSError):
        os.chmod(path, 0o700)
    for root, dirs, _files in os.walk(path, followlinks=False):
        for d in dirs:
            full = os.path.join(root, d)
            if not os.path.islink(full):
                with contextlib.suppress(OSError):
                    os.chmod(full, 0o700)
    shutil.rmtree(path, ignore_errors=True)


def _remove_worktree(repo: Path, wt: Path) -> None:
    try:
        _git(["worktree", "remove", "--force", "--force", str(wt)], cwd=repo)
    except StepError:
        if not os.path.islink(wt):
            _force_rmtree(wt)
    with contextlib.suppress(StepError):
        _git(["worktree", "prune"], cwd=repo)


def _prune(repo: Path, runs: Path, *, keep: Path) -> None:
    old = sorted((p for p in runs.iterdir() if p.is_dir() and p != keep), key=lambda p: p.stat().st_mtime)
    for p in old[: max(0, len(old) - (WORKTREES_KEPT - 1))]:
        _remove_worktree(repo, p)


# ----------------------------------------------------------------- forge


def _binding(binding: str) -> dict[str, Any]:
    roles = ee_creds.load_roles()
    if roles.get("broken"):
        raise StepError(409, "credential_not_found", "roles.json cannot be used")
    b = (roles.get("bindings") or {}).get(binding)
    forge = (roles.get("forges") or {}).get((b or {}).get("forge"))
    if not isinstance(b, dict) or not isinstance(forge, dict) or not b.get("project"):
        raise StepError(404, "binding_not_found", f"no binding {binding} with a forge and a project")
    kind, host = forge.get("kind"), str(forge.get("host") or "")
    if kind not in ("gitlab", "github") or not host or (kind == "github" and host != "github.com"):
        raise StepError(409, "forge_unsupported", f"binding {binding}: forge {kind!r} on {host!r}")
    return {"forge_kind": kind, "host": host, "project": str(b["project"])}


def cli_words(exc: Exception, host: str) -> str:
    """What a failed forge call says to a person. The CLI's own text for a call
    that was not signed in names its interactive login, which is wrong here: a
    step or a route runs with an account's stored token, never a CLI login."""
    if getattr(exc, "reason", "") == "not_authenticated":
        role = identity.current_role()
        whose = ("your account" if role == identity.OPERATOR
                 else f"the {role} account" if role in (identity.AUTOMATION, identity.TRIAGER, identity.MERGER)
                 else "the account this ran as")
        return (f"{host} did not accept the access token of {whose}, or none was sent; "
                "check that account in the repository's settings")
    return str(exc)


def forge_head(forge_kind: str, host: str, project: str) -> tuple[str, str]:
    """``(default branch, head sha)`` from the forge API, under the current role."""
    from .errors import ProviderCliError

    try:
        if forge_kind == "gitlab":
            from . import gitlab_client as gl

            owner, _, repo = project.rpartition("/")
            pp = gl.project_path(owner, repo)
            branch = str(gl._obj(gl._glab_api(f"projects/{pp}", host=host)).get("default_branch") or "")
            if not BRANCH_RE.match(branch):
                raise StepError(502, "forge_error", f"{project}: no usable default branch")
            info = gl._obj(gl._glab_api(f"projects/{pp}/repository/branches/{quote(branch, safe='')}", host=host))
            sha = str((info.get("commit") or {}).get("id") or "")
        else:
            from . import github_client as gh

            rows = gh._run_gh_api(f"repos/{project}", "{default_branch}", paginate=False)
            branch = str((rows[0] if rows else {}).get("default_branch") or "")
            if not BRANCH_RE.match(branch):
                raise StepError(502, "forge_error", f"{project}: no usable default branch")
            rows = gh._run_gh_api(f"repos/{project}/branches/{quote(branch, safe='')}", "{sha: .commit.sha}",
                                  paginate=False)
            sha = str((rows[0] if rows else {}).get("sha") or "")
    except ProviderCliError as exc:
        raise StepError(502, "forge_error", f"cannot read {project} on {host}: {cli_words(exc, host)}") from None
    if not SHA_RE.match(sha):
        raise StepError(502, "forge_error", f"{project}: no head commit for {branch}")
    return branch, sha


def _login(ctx: dict[str, Any], ref: str) -> str:
    """The login the role's credential answers, cached as in ``acting-as``."""
    from . import ee_acting_as, provider

    try:
        key = provider.parse_repo_url(f"https://{ctx['host']}/{ctx['project']}")
        client = provider.client_for(key)
        read = partial(client.get_current_login, **provider.call_kwargs(key))
        return ee_acting_as._login(f"code:{ref}", ctx["host"], ctx["step"], read, ctx["binding"])
    except Exception:  # noqa: BLE001 - an unknown login never stops the run
        return ""


def _role_token(host: str, role: str, binding: str, min_valid: int) -> ee_creds.Token:
    """*role*'s token for *binding*; never the owner's (``None`` is refused)."""
    ref = identity.credential_for(host, role, binding)
    if not ref:
        raise ee_creds.CredentialError("credential_not_found", f"{role} has no credential on {host}")
    return ee_creds.token(ref, for_host=host, min_valid_secs=min_valid, roles_file=ee_creds.roles_path())


def _head(ctx: dict[str, Any], role_token: str, values: list[str]) -> str:
    """Put the default branch and its head SHA from the forge API into *ctx* and
    return the token to fetch it with (added to *values* for scrubbing).

    The API reads and the fetch are the app's background work (automation).
    Without an automation credential of its own they run as the step's role,
    never under the owner's login."""
    host, binding = ctx["host"], ctx["binding"]
    auto_ref = identity.credential_for(host, identity.AUTOMATION, binding)
    reader = identity.AUTOMATION if auto_ref else ctx["step"]
    with identity.acting_as(reader, binding):
        branch, sha = forge_head(ctx["forge_kind"], host, ctx["project"])
    fetch_token = (ee_creds.token(auto_ref, for_host=host, roles_file=ee_creds.roles_path()).value
                   if auto_ref else role_token)
    values.append(fetch_token)
    ctx.update(default_branch=branch, sha=sha)
    return fetch_token


def _prepare_retrying(ctx: dict[str, Any], role_token: str, values: list[str]) -> Path:
    """:func:`_head` + :func:`_prepare`, once more when the default branch moved in
    between (a merge landing after the API read: the fetch then finds a newer
    head). ``head_mismatch`` with an unchanged forge head is a changed checkout and
    is raised as it is; a head that moves again is ``head_moved``."""
    for attempt in (0, 1):
        fetch_token = _head(ctx, role_token, values)
        try:
            return _prepare(ctx, fetch_token)
        except StepError as exc:
            if exc.code != "head_mismatch":
                raise
            seen = ctx["sha"]
            _head(ctx, role_token, values)
            if ctx["sha"] == seen:
                raise
            if attempt:
                raise StepError(409, "head_moved", "the default branch moved during two reads in a row") from None
    raise AssertionError("unreachable")


FILE_MODES = ("100644", "100755")  # a regular file; never a symlink (120000) or a submodule
BUSY_WAIT_SECS = 20


def read_default_branch_file(binding: str, role: str, path: str, *, max_bytes: int,
                             busy_wait: float = BUSY_WAIT_SECS) -> tuple[str, str]:
    """``(text, sha)``: *path* at the head of *binding*'s default branch (T17: the
    triage crew's prompt).

    The same fetch, ``head_mismatch`` and clean-tree checks as a step of *role*
    (:func:`_prepare`, in that step's own directory, never while the step runs).
    The text comes from the verified commit's tree, not from the file system, so a
    symlink, a local edit or any other branch can never supply it. *busy_wait*: how long it
    waits while the step directory is in use before ``busy``. The read uses *role*'s
    token, or automation's when *role* has no account of its own (#568). Raises
    :class:`StepError` (``file_missing``, ``file_invalid``, ``file_too_large``,
    ``busy`` and the checkout's own codes) or ``ee_creds.CredentialError``."""
    if role not in STEP_NAMES:
        raise ValueError(f"not a step role: {role}")
    if not _repo_path_ok(path) or "." in path.split("/") or path.startswith(":"):
        raise StepError(400, "file_invalid", "the path must be relative, inside the repository")
    deadline = time.monotonic() + busy_wait  # #579: a read for a page line waits for no step
    while not claim(binding, role):  # one user of the step directory at a time
        if time.monotonic() > deadline:
            raise StepError(409, "busy", f"{binding}/{role} is running")
        time.sleep(1)
    values: list[str] = []
    try:
        ctx = {"run_id": "", "binding": binding, "step": role, **_binding(binding)}
        try:
            token = _role_token(ctx["host"], role, binding, 300).value
        except ee_creds.CredentialError as exc:
            # #568: a step role never acts as automation, but this is only a read of one
            # file for a prompt: with no account of the role's own it reads as automation.
            if exc.code != "credential_not_found":
                raise
            token = _role_token(ctx["host"], identity.AUTOMATION, binding, 300).value
        values.append(token)
        wt = _prepare_retrying(ctx, token, values)
        sha = ctx["sha"]
        entry = _git(["--literal-pathspecs", "ls-tree", "-z", "--full-tree", sha, "--", path], cwd=wt).split("\0")[0]
        meta, _, name = entry.partition("\t")
        fields = meta.split()
        if not entry or name != path:
            raise StepError(404, "file_missing", f"{path} is not on the default branch at {sha[:12]}")
        if len(fields) != 3 or fields[0] not in FILE_MODES or fields[1] != "blob":
            raise StepError(409, "file_invalid", f"{path} at {sha[:12]} is not a regular file")
        size = int(_git(["cat-file", "-s", fields[2]], cwd=wt) or 0)
        if size > max_bytes:
            raise StepError(413, "file_too_large", f"{path} at {sha[:12]} has {size} bytes; at most {max_bytes}")
        data = _git(["cat-file", "blob", fields[2]], cwd=wt, raw=True)
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            raise StepError(409, "file_invalid", f"{path} at {sha[:12]} is not UTF-8 text") from None
        if "\x00" in text:
            raise StepError(409, "file_invalid", f"{path} at {sha[:12]} is not text")
        return text, sha
    except StepError as exc:
        exc.message = scrub(exc.message, values)
        raise
    finally:
        with _lock:
            _running.discard((binding, role))


#: #708: how often the old sweep reads the default branch of a repository it merges, so a
#: factory that arrives there is seen (and its merge requests are not merged by the fixed rule).
FACTS_READ_SECS = 300
_facts_read_at: dict[str, float] = {}


def read_default_branch_facts(binding: str, role: str, *, busy_wait: float = BUSY_WAIT_SECS,
                              max_age: float | None = None) -> bool:
    """#708: read the head of *binding*'s default branch as a step of *role* would, and keep
    what is there of the factory (``ee_needs_you.remember_repo_facts``), with no step run.

    "Merges here" and "Triages here" call it when they are turned on, and the old sweep every
    :data:`FACTS_READ_SECS` (*max_age*): so the gateway knows whether the factory is in the
    repository without a step of it having run here. The same checkout, ``head_mismatch`` and
    clean-tree checks as a step (:func:`_prepare`, in that step's own directory, never while the
    step runs), under *role*'s own account (it never acts as automation, #568; the API reads and
    the fetch are automation's where it has one, as in a step). ``False`` when *max_age* says the
    last read is recent enough and nothing was read. Raises :class:`StepError` (``busy`` and the
    checkout's own codes) or ``ee_creds.CredentialError``."""
    if role not in STEP_NAMES:
        raise ValueError(f"not a step role: {role}")
    if max_age is not None and _now() - _facts_read_at.get(binding, float("-inf")) < max_age:
        return False
    deadline = time.monotonic() + busy_wait
    while not claim(binding, role):  # one user of the step directory at a time
        if time.monotonic() > deadline:
            raise StepError(409, "busy", f"{binding}/{role} is running")
        time.sleep(1)
    values: list[str] = []
    try:
        ctx = {"run_id": "", "binding": binding, "step": role, **_binding(binding)}
        token = _role_token(ctx["host"], role, binding, 300).value
        values.append(token)
        wt = _prepare_retrying(ctx, token, values)
        from . import ee_needs_you  # imports this module

        if not ee_needs_you.remember_repo_facts(binding, ctx["default_branch"], wt):
            # The checkout was read, its facts were not kept: the kept ones are not today's.
            raise StepError(500, "facts_unwritten", f"the facts of {binding}'s default branch could not be kept")
        _facts_read_at[binding] = _now()
        return True
    except StepError as exc:
        exc.message = scrub(exc.message, values)
        raise
    finally:
        with _lock:
            _running.discard((binding, role))


# ------------------------------------------------------------------ run


def step_env(ctx: dict[str, Any], spec: dict[str, Any], tokens: dict[str, str], tmp: Path) -> dict[str, str]:
    """The environment of a ``command`` step, built from nothing: the gateway's
    own environment (owner tokens, ``GH_TOKEN``, ``GITLAB_TOKEN``, AWS keys) never
    reaches it. The shims come first on ``PATH``."""
    import pwd

    user = pwd.getpwuid(os.getuid()).pw_name
    env = {
        "PATH": os.pathsep.join([str(ee_shim.shim_dir()), *STEP_PATH]),
        "HOME": str(Path.home()),
        "USER": user,
        "LOGNAME": user,
        "LANG": "en_US.UTF-8" if os.uname().sysname == "Darwin" else "C.UTF-8",
        "TMPDIR": str(tmp),
        "PYTHONDONTWRITEBYTECODE": "1",  # a clean checkout stays clean
        "GIT_TERMINAL_PROMPT": "0",
        # HOME stays the real one (the shims and user-installed tools live there),
        # so the owner's own credentials that it holds are switched off: git
        # config (credential helpers), netrc, gh and glab logins. A step's git
        # outside its directory then has no helper at all, never the owner's.
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "NETRC": os.devnull,
        "GH_CONFIG_DIR": str(ee_creds.ee_home() / "gh"),
        "GLAB_CONFIG_DIR": str(ee_creds.ee_home() / "glab"),
        "GLAB_SEND_TELEMETRY": "false",   # no usage_data call with the role's token (#26)
        "IR_EE_ROLE": ctx["step"],
        "IR_EE_BINDING": ctx["binding"],
        "IR_EE_FORGE": ctx["forge_kind"],
        "IR_EE_HOST": ctx["host"],
        "IR_EE_PROJECT": ctx["project"],
        "IR_EE_API_URL": ee_via.api_base(ctx["host"]) if ctx["forge_kind"] == "gitlab" else ee_creds.GITHUB_API,
        "IR_EE_DEFAULT_BRANCH": ctx["default_branch"],
        "IR_EE_SHA": ctx["sha"],
        "IR_EE_RUN_ID": ctx["run_id"],
    }
    # KIROCREW_HOME: a step's shim reads the same data home (and vault) as the gateway.
    for name in ("SSL_CERT_FILE", "SSL_CERT_DIR", "KIROCREW_HOME"):
        if os.environ.get(name):
            env[name] = os.environ[name]
    if ctx["forge_kind"] == "gitlab":
        env.update(GITLAB_TOKEN=tokens[ctx["step"]], GITLAB_HOST=ctx["host"], **ee_via.glab_env(ctx["host"]))
    else:
        env.update(GH_TOKEN=tokens[ctx["step"]], GH_HOST="github.com")
    env.update({k: str(v) for k, v in (spec.get("env") or {}).items()})
    for name, value in (spec.get("secrets") or {}).items():
        env[name] = tokens[SECRET_RE.match(value).group(1)]
    return env


def _kill_group(proc: subprocess.Popen, sig: int) -> None:
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(proc.pid, sig)


def _run_argv(ctx: dict[str, Any], spec: dict[str, Any], wt: Path | None = None) -> list[str]:
    """The step's command as stored, except that for a GitLab forge with ``via``
    (ee_via) an argument that is exactly the forge's web address becomes the
    proxy's. The stored step never changes: the forge record alone holds the
    proxy address, so setting or removing ``via`` takes effect at the next run.
    The factory's merger is also told ``--direct`` then (no outbound web proxy for
    the proxy's address): it skips such a proxy only when it is told to. Whether
    ``merger/factory-merger.py`` is the factory's merger (#576) is read from *wt*,
    the checkout the command runs in, never from a kept fact that may be stale."""
    argv = list(spec["run"])
    if ctx["forge_kind"] != "gitlab":
        return argv
    own, base = f"https://{ctx['host']}", ee_via.git_base(ctx["host"])
    if base == own or own not in argv:
        return argv
    argv = [base if a == own else a for a in argv]
    from .ee_layout import merger_arg

    from .ee_needs_you import source_of

    merger = merger_arg(argv, wt is not None and source_of(wt))  # either path of the factory's merger (#72, #576)
    if merger is not None and "--direct" not in argv:
        argv.insert(argv.index(merger) + 1, "--direct")
    return argv


def _run_command(ctx: dict[str, Any], spec: dict[str, Any], wt: Path, env: dict[str, str],
                 values: list[str]) -> dict[str, Any]:
    key = (ctx["binding"], ctx["step"])
    from . import ee_gateway

    # #226: the last check and the registration are one action with Stop's write: Hard stop's
    # snapshot of ``_procs``, taken after that write, holds this process, or it never starts.
    with ee_gateway.starting() as go:
        if not go:
            return dict(STOPPED_BEFORE_START)
        try:
            proc = subprocess.Popen(
                _run_argv(ctx, spec, wt), cwd=wt, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, start_new_session=True, close_fds=True,
            )
        except OSError as exc:
            return {"outcome": "failed", "error": "command_not_found", "summary": f"cannot start {spec['run'][0]}: "
                    f"{type(exc).__name__}"}
        with _lock:
            _procs[key] = proc
    out, err = _Tail(proc.stdout), _Tail(proc.stderr)
    timed_out = False
    try:
        proc.wait(timeout=int(spec["timeout_secs"]))
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_group(proc, signal.SIGTERM)
        try:
            proc.wait(timeout=KILL_GRACE_SECS)
        except subprocess.TimeoutExpired:
            _kill_group(proc, signal.SIGKILL)
            proc.wait()
    finally:
        # Whatever the step left running in its group goes too.
        _kill_group(proc, signal.SIGKILL)
        with _lock:
            _procs.pop(key, None)
            ended = key in _hard_stopped
            _hard_stopped.discard(key)
    result: dict[str, Any] = {
        "exit_code": proc.returncode,
        "stdout_tail": out.text(values),
        "stderr_tail": err.text(values),
    }
    if ended:
        result.update(outcome="stopped", summary="ended by Hard stop")
        return result
    if timed_out:
        result.update(outcome="timeout", summary=f"killed after {spec['timeout_secs']} s")
        return result
    result["outcome"] = "ok" if proc.returncode == 0 else "failed"
    last = (result["stdout_tail"].strip().splitlines() or [""])[-1]
    with contextlib.suppress(ValueError):
        doc = json.loads(last)
        if isinstance(doc, dict) and isinstance(doc.get("summary"), str):
            result["summary"] = doc["summary"][:500]
            acts = doc.get("actions")
            if isinstance(acts, list) and all(isinstance(a, str) for a in acts):
                result["actions"] = [a[:300] for a in acts[:50]]
            _keep_report(result, doc)
    return result


def _keep_report(result: dict[str, Any], doc: dict[str, Any]) -> None:
    """A merger's report (``ee_merger_report``), cleaned, into the run's result."""
    from . import ee_merger_report

    report = ee_merger_report.clean(doc.get("report"))
    if report is not None:
        result["report"] = report


def _run_builtin(ctx: dict[str, Any], spec: dict[str, Any], wt: Path) -> dict[str, Any]:
    fn = _builtins.get(ctx["step"])
    if fn is None:
        return {"outcome": "refused", "error": "builtin_unavailable", "summary": f"no builtin {ctx['step']} in this build"}
    sc = StepContext(
        run_id=ctx["run_id"], binding=ctx["binding"], step=ctx["step"], role=ctx["step"],
        forge_kind=ctx["forge_kind"], host=ctx["host"], project=ctx["project"],
        default_branch=ctx["default_branch"], sha=ctx["sha"], worktree=wt, spec=dict(spec),
    )
    with identity.acting_as(ctx["step"], ctx["binding"]):
        res = fn(sc) or {}
    out = {k: res[k] for k in ("outcome", "summary", "actions", "error") if k in res}
    _keep_report(out, res)
    people = res.get("approvers")
    if isinstance(people, list) and all(isinstance(p, str) for p in people):
        out["approvers"] = [p[:255] for p in people[:100]]  # the built-in merger's list in force (logins)
    if out.get("outcome") not in ("ok", "failed", "refused"):
        out["outcome"] = "ok"
    return out


def new_run_id() -> str:
    return "r_" + _secrets.token_hex(4)


def claim(binding: str, step: str) -> bool:
    """Mark (binding, step) as running; ``False`` when it already is."""
    with _lock:
        if (binding, step) in _running:
            return False
        _running.add((binding, step))
        return True


def _keep_repo_facts(binding: str, default_branch: str, worktree: Path) -> None:
    """Keep the default branch's name and ``factory.yml``'s tiers for ``GET
    /needs-you``, which calls no forge. Nothing here can fail a run."""
    try:
        from . import ee_needs_you  # imports this module

        ee_needs_you.remember_repo_facts(binding, default_branch, worktree)
    except Exception:  # noqa: BLE001
        logger.warning("step: could not keep the repository facts of %s", binding, exc_info=True)


def run_step(binding: str, step: str, *, trigger: str = "schedule", run_id: str | None = None,
             claimed: bool = False) -> dict[str, Any] | None:
    """Run one step now and record it. ``None`` when it is already running.
    Blocking: the loop and the route call it on the step pool (:func:`_spawn`)."""
    if not claimed and not claim(binding, step):
        return None
    started = _now()
    rec: dict[str, Any] = {"run_id": run_id or new_run_id(), "binding": binding, "step": step,
                           "role": step, "trigger": trigger, "started_at": _iso(started)}
    values: list[str] = []
    tmp: Path | None = None
    try:
        spec = load_steps().get(binding, {}).get(step)
        if spec is None:
            raise StepError(404, "step_not_found", f"no step {binding}/{step}")
        rec["kind"] = spec["kind"]
        ctx = {"run_id": rec["run_id"], "binding": binding, "step": step, **_binding(binding)}
        host = ctx["host"]
        min_valid = min(int(spec["timeout_secs"]) + 300, 2100)
        tokens = {step: _role_token(host, step, binding, min_valid).value}
        values.append(tokens[step])
        needs_auto = any(v == f"role:{identity.AUTOMATION}" for v in (spec.get("secrets") or {}).values())
        if needs_auto:
            tokens[identity.AUTOMATION] = _role_token(host, identity.AUTOMATION, binding, min_valid).value
            values.append(tokens[identity.AUTOMATION])
        fetch_token = _head(ctx, tokens[step], values)
        rec["sha"] = ctx["sha"]
        wt = _prepare(ctx, fetch_token)
        _keep_repo_facts(binding, ctx["default_branch"], wt)
        if ctx.get("recreated"):
            rec["recreated"] = ctx["recreated"]
        rec["login"] = _login(ctx, identity.credential_for(host, step, binding) or "")
        from . import ee_gateway

        if ee_gateway.stopped():
            # #166: Stop came while the worktree was being prepared.
            rec.update(STOPPED_BEFORE_START)
        elif spec["kind"] == "builtin":
            # #226: decided with Stop's write held off. A built-in that starts here started before
            # the stop transition: Stop counts it as finishing (``_running``), and it runs to its
            # end, Hard stop included (design #166, decision 5).
            with ee_gateway.starting() as go:
                pass
            rec.update(_run_builtin(ctx, spec, wt) if go else STOPPED_BEFORE_START)
        else:
            tmp = _step_dir(binding, step) / "tmp"
            _no_link(tmp)
            tmp.mkdir(exist_ok=True, mode=0o700)
            os.chmod(tmp, 0o700)
            tmp = tmp / rec["run_id"]
            tmp.mkdir(mode=0o700)
            env = step_env({**ctx, "run_id": rec["run_id"]}, spec, tokens, tmp)
            rec.update(_run_command(ctx, spec, wt, env, values))
    except ee_creds.CredentialError as exc:
        rec.update(outcome="refused", error=exc.code, summary=exc.message)
    except StepError as exc:
        refused = exc.code in ("head_mismatch", "step_not_found", "binding_not_found", "step_dir_invalid",
                               "forge_unsupported", "credential_not_found")
        rec.update(outcome="refused" if refused else "failed", error=exc.code, summary=exc.message)
    except Exception as exc:  # noqa: BLE001 - a run never takes the loop down
        logger.warning("step %s/%s failed", binding, step, exc_info=True)
        rec.update(outcome="failed", error="internal", summary=type(exc).__name__)
    finally:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)
        ended = _now()
        rec["ended_at"] = _iso(ended)
        for k in ("summary", "error"):
            if isinstance(rec.get(k), str):
                rec[k] = scrub(rec[k], values)[:1000]
        rec.setdefault("summary", "")
        if step == "merger" and rec.get("report") and rec.get("outcome") == "ok":
            from . import ee_merger_report

            ee_merger_report.keep(binding, rec["report"])  # what the designs' pages read; never raises
        try:
            _append_run(rec)
        except OSError:
            logger.warning("step %s/%s: run log not written", binding, step, exc_info=True)
        _activity_run(binding, step, rec)
        with _lock:
            _last_end[(binding, step)] = ended
            _running.discard((binding, step))
    if rec["outcome"] != "ok":
        logger.info("step %s/%s %s: %s", binding, step, rec["outcome"], rec.get("error", ""))
    return rec


# -------------------------------------------------------------- schedule


def due_steps(now: float | None = None) -> list[tuple[str, str]]:
    """(binding, step) pairs that are due now and not running."""
    global _bad_store_logged
    now = _now() if now is None else now
    try:
        steps = load_steps()
    except StepError as exc:
        if _bad_store_logged != exc.message:
            logger.error("issue-radar-ee: no step runs: %s", exc.message)
            _bad_store_logged = exc.message
        return []
    _bad_store_logged = None
    out = []
    for binding, by_step in sorted(steps.items()):
        for step, spec in sorted(by_step.items()):
            with _lock:
                busy = (binding, step) in _running
            if not busy and now >= next_due(binding, step, spec, now):
                out.append((binding, step))
    return out


def _covered_bindings() -> set[str] | None:
    """Bindings whose merger step can run (``command``, or a registered
    ``builtin``): the old merger leaves those alone. ``None``: unusable store."""
    try:
        steps = load_steps()
    except StepError:
        return None
    ok = ("command", "builtin") if "merger" in _builtins else ("command",)
    return {b for b, s in steps.items() if s.get("merger", {}).get("kind") in ok}


def _pool() -> concurrent.futures.ThreadPoolExecutor:
    """Steps run on their own small pool: a step holds a thread for up to
    ``timeout_secs`` and must not starve the gateway's default executor."""
    global _executor
    if _executor is None:
        _executor = concurrent.futures.ThreadPoolExecutor(STEPS_POOL_SIZE, thread_name_prefix="ee-step")
    return _executor


def _spawn(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> asyncio.Future:
    """Run *fn* on the step pool with the caller's role context; the future is
    kept until it is done."""
    ctx = contextvars.copy_context()
    fut = asyncio.get_running_loop().run_in_executor(_pool(), partial(ctx.run, fn, *args, **kwargs))
    _tasks.add(fut)
    fut.add_done_callback(_tasks.discard)
    return fut


async def tick() -> list[asyncio.Future]:
    """Start every due step; returns the started tasks (tests await them)."""
    global _legacy, _legacy_at
    started = []
    from . import ee_should

    for binding, step in due_steps():
        runs = may_run(binding, step)
        # #711: a due step that is not run says why, once; it ends when the step runs again.
        ee_should.note_step(binding, step, runs)
        if not runs or not claim(binding, step):
            continue
        started.append(_spawn(run_step, binding, step, trigger="schedule", claimed=True))
    # The old merger loop keeps sweeping the repositories whose binding has no
    # merger step (ee_merger.LEGACY_RULE). A broken steps.json stops it too, so two
    # mergers never run on one repository.
    from . import ee_gateway, ee_merger

    if _now() - _legacy_at >= ee_merger.MERGE_INTERVAL_SEC and (_legacy is None or _legacy.done()):
        _legacy_at = _now()
        covered = _covered_bindings()
        if covered is not None:
            # The same rule as the merger step: a repository this gateway does not merge
            # is skipped by the old sweep too (``runs``). #226: started and
            # registered (``_legacy``, which Stop counts as finishing) with Stop's write held
            # off, or not started at all.
            with ee_gateway.starting() as go:
                if go:
                    _legacy = _spawn(ee_merger.sweep_once, skip_bindings=covered,
                                     runs=lambda b: may_run(b, "merger"))
    return started


async def _loop() -> None:
    global _legacy_at
    _legacy_at = _now()  # the old merger waited one interval before its first sweep
    while True:
        try:
            await tick()
            await asyncio.sleep(TICK_SECS)
        except asyncio.CancelledError:
            break
        except Exception:  # noqa: BLE001
            logger.warning("step runner tick failed", exc_info=True)
            await asyncio.sleep(TICK_SECS)


async def start(_app: Any = None) -> None:
    global _task
    if _task is None or _task.done():
        _task = asyncio.create_task(_loop(), name="issue-radar-ee-steps")


async def stop(_app: Any = None) -> None:
    """Stop the loop and kill the process groups of running steps."""
    global _task
    if _task is not None:
        _task.cancel()
        _task = None
    with _lock:
        procs = list(_procs.values())
    for proc in procs:
        _kill_group(proc, signal.SIGKILL)


# ----------------------------------------------------------------- routes


def list_steps() -> dict[str, Any]:
    out = []
    for binding, by_step in sorted(load_steps().items()):
        for step, spec in sorted(by_step.items()):
            with _lock:
                running = (binding, step) in _running
            last = read_runs(binding, step, 1)
            out.append({
                "binding": binding, "step": step, "kind": spec["kind"], "role": step,
                "every_secs": spec["every_secs"], "timeout_secs": spec["timeout_secs"],
                "run": spec.get("run"), "rules_file": spec.get("rules_file"),
                "env": sorted((spec.get("env") or {}).keys()), "secrets": spec.get("secrets") or {},
                "running": running, "next_due_at": _iso(next_due(binding, step, spec, _now())),
                "last_run": {k: v for k, v in last[0].items() if not k.endswith("_tail")} if last else None,
            })
    return {"steps": out}


def _ids(binding: Any, step: Any) -> tuple[str, str]:
    if not isinstance(binding, str) or not ee_creds.REF_RE.match(binding) or step not in STEP_NAMES:
        raise StepError(400, "bad_request", "binding and step are required")
    return binding, step


async def _handle(request: web.Request, op: str, fn: Callable[[web.Request], Any]) -> web.Response:
    from . import ee_setup_routes as setup

    denied = await setup._gate(request, op)
    if denied is not None:
        return denied
    try:
        result = await fn(request)
    except StepError as exc:
        setup._audit(op, "denied" if exc.status < 500 else "error", error=exc.code)
        return web.json_response({"error": exc.code, "message": exc.message}, status=exc.status)
    except setup.SetupError as exc:
        return web.json_response({"error": exc.code, "message": exc.message}, status=exc.status)
    if request.method != "GET":
        setup._audit(op, "success")
    status = 202 if request.method == "POST" else 200
    return web.json_response(result, status=status)


async def _get_steps(request: web.Request) -> Any:  # noqa: ARG001
    return await asyncio.to_thread(list_steps)


async def _post_run(request: web.Request) -> Any:
    from . import ee_setup_routes as setup

    body = await setup._body(request)
    binding, step = _ids(body.get("binding"), body.get("step"))
    if set(body) - {"binding", "step"}:
        raise StepError(400, "bad_request", "only binding and step are accepted")
    steps = await asyncio.to_thread(load_steps)
    if step not in steps.get(binding, {}):
        raise StepError(404, "step_not_found", f"no step {binding}/{step}")
    from . import ee_gateway, ee_shim

    if ee_gateway.stopped():
        raise StepError(409, "gateway_stopped", f"{ee_gateway.REASON_STOPPED}; resume it first")
    if ee_shim.start_problem():
        raise StepError(409, "shims_start_failed", f"the shims are not installed ({ee_shim.start_problem()}); "
                                                   "install them on the setup page")
    if step == "merger" and ee_gateway.merger_switched_off(binding):
        raise StepError(409, "merging_off", f"merging is switched off for {binding}; turn it on for the repository first")
    if step == "triager" and ee_gateway.triager_switched_off(binding):
        raise StepError(409, "triage_off", f"triage is switched off for {binding}; turn it on for the repository first")
    if step in ("merger", "triager") and not may_run(binding, step):
        raise StepError(409, f"{step}_no_account", f"the {step} has no account of its own for {binding} on this "
                                                    "gateway; create one or paste one in its row first")
    if not claim(binding, step):
        raise StepError(409, "step_busy", f"{binding}/{step} is running")
    run_id = new_run_id()
    _spawn(run_step, binding, step, trigger="manual", run_id=run_id, claimed=True)
    return {"binding": binding, "step": step, "run_id": run_id, "started": True}


async def _get_runs(request: web.Request) -> Any:
    """Newest first, ``limit`` (at most :data:`RUNS_PAGE_MAX`) from ``offset``,
    without the stdout and stderr tails; ``next_offset`` is ``None`` on the last
    page. ``run_id`` answers that one run with its tails."""
    q = request.query
    try:
        limit = max(1, min(int(q.get("limit") or 50), RUNS_PAGE_MAX))
        offset = max(0, int(q.get("offset") or 0))
    except ValueError:
        raise StepError(400, "bad_request", "limit and offset must be numbers") from None
    run_id = q.get("run_id") or None
    if run_id is not None and not RUN_ID_RE.fullmatch(run_id):
        raise StepError(400, "bad_request", "run_id is not a run id")
    steps = await asyncio.to_thread(load_steps)
    want_b, want_s = q.get("binding") or None, q.get("step") or None
    pairs = [(b, s) for b, by in sorted(steps.items()) for s in sorted(by)
             if (want_b in (None, b)) and (want_s in (None, s))]
    runs: list[dict[str, Any]] = []
    for b, s in pairs:
        # run_id: the whole log (it holds at most about RUNS_IN_LOG_MAX runs).
        runs += await asyncio.to_thread(read_runs, b, s, None if run_id else offset + limit + 1)
    if run_id is not None:
        found = [r for r in runs if r.get("run_id") == run_id]
        if not found:
            raise StepError(404, "run_not_found", f"no run {run_id}")
        return {"runs": found[:1], "next_offset": None}
    runs.sort(key=lambda r: str(r.get("started_at") or ""), reverse=True)
    page = [_no_tails(r) for r in runs[offset:offset + limit]]
    return {"runs": page, "next_offset": offset + limit if len(runs) > offset + limit else None}


def register_routes(app: web.Application) -> None:
    """``GET /steps``, ``POST /steps/run``, ``GET /steps/runs``: the gateway owner
    only (dashboard cookie, CSRF-checked JSON POST), never in ``agentRoutes``."""
    from . import ee_setup_routes as setup
    from . import routes

    for method, path, op, fn in (
        ("GET", "/steps", "steps_list", _get_steps),
        ("POST", "/steps/run", "steps_run", _post_run),
        ("GET", "/steps/runs", "steps_runs", _get_runs),
    ):
        async def handle(request: web.Request, _op: str = op, _fn: Callable = fn) -> web.Response:
            return await _handle(request, _op, _fn)

        handle.__name__ = f"ee_{op}"
        app.router.add_route(method, f"{setup.BASE}{path}", routes._require_enabled(handle))
