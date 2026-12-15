"""Role shims for ``glab``, ``gh``, ``git`` and git's credential protocol (#6, #40).

Design v0.1 task T4; contract in ``docs/modules/identities.md`` ("Shims").

``install()`` runs in the gateway (at app start, later also from
``POST /shims/install``). It writes ``~/.issue-radar-ee/bin/ee-shim`` (a copy of
``bin/ee-shim`` whose first line is the gateway's own interpreter), the links
``glab``, ``gh``, ``git``, ``git-credential-ee`` to it, and ``shims.json`` with
the real programs and the role store's path. ``put_first_on_path()`` puts that
directory first on the gateway's ``PATH``, so crew sessions started afterwards
find the shims before the real programs.

``main()`` runs inside the shim process. It works out which role is calling from
the working directory (no variable picks a step, the merger or the operator; a
crew's chat is also told by its id, below), gets that role's token from the broker with the role store named in
``shims.json`` and execs the real program with it. A crew or step role whose
credential the broker refuses is refused here too: the call never falls back to
the owner's login. A crew's chat is that crew in any folder: the shim looks the
chat's id (``KIRO_SESSION_ID``) up in the core's session map (#379). Any other
Kiro Crew chat whose id the session map names runs the real program unchanged,
under the person's own sign-in on this machine, as their terminal does (#435); a
chat id the map does not name is refused where it would act as the person. A
person's own terminal runs the real program unchanged too, under the owner's own
login (``fallback: none``). The shim never resolves the ``operator`` credential:
that one is the gateway's own (the dashboard's requests).

A tool ``shims.json`` records as not found is looked up again by the call (#498,
:func:`look_again`), for an agent as for a person, with the start's candidates on the
well-known folders and the gateway's ``PATH`` the start recorded, never on the caller's own
``PATH``, and the core's strict provenance rule (root-owned, unwritable by the gateway user);
what it finds is recorded, so a tool installed there while the gateway runs works without a
restart. A recorded tool is never looked up by a call (#383).

The shim process imports only this module, ``identity`` and ``ee_creds`` (the
launcher stubs the app's packages so their ``__init__`` with the HTTP routes is
not run). It never prints a token: the token goes into the child's environment
or, for the credential helper, to git on stdout.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import re
import secrets as _secrets
import shlex
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote, urlsplit

from . import ee_creds, ee_git_ssh, ee_permissions, identity

TOOLS = ("glab", "gh", "git")
HELPER = "git-credential-ee"
#: The crews' ledger command on a core without app agent routes (``ee_crew_inbox``).
CREW_CLI = "ee-crew"
#: A Redmine-tracked crew's issue CLI (``ee_tracker``), found missing by the T15 e2e.
TRACKER = "ee-tracker"
#: The design chat's command (``ee_design_cmd``): it asks the gateway for a write.
DESIGN_CLI = "ee-design"
#: An agent asks the owner to do something as herself (``ee_owner_cmd``, #139).
OWNER_CLI = "ee-owner"
#: A factory chat reads the gateway through its door (``ee_door``, #285).
GATEWAY_CLI = "ee-gateway"
#: Every name the launcher is linked as.
LINKS = (*TOOLS, HELPER, CREW_CLI, TRACKER, DESIGN_CLI, OWNER_CLI, GATEWAY_CLI)
LAUNCHER = "ee-shim"
STEP_ROLES = (identity.MERGER, identity.TRIAGER)
GIT_TIMEOUT_SECS = 10
MAX_HELPER_INPUT = 64 * 1024
GITHUB_HOST = "github.com"
STEP_MARKER = ".ee-step"
#: The role an agent's call gets when its directory names no crew or step.
AGENT = "agent"
#: #379: an :data:`AGENT` call from a chat that is not a crew's (:func:`person_chat`). Since
#: #435 it runs under the person's own sign-in on this machine, never a stored credential.
PERSON = "person-chat"
#: #435: what the gateway's log says for such a call.
PERSON_SIGN_IN = "the person's own sign-in (a chat that is not a crew's)"
#: The chat's own id, set by Kiro Crew on every agent runtime (#379). The core's session
#: map names the slot it belongs to (:func:`chat_crew`).
SESSION_VAR = "KIRO_SESSION_ID"
#: The core's file of ``{slot key: {"sid": ..., ...}}`` in the gateway's home.
SESSION_MAP = "session_map.json"
#: A slot key of a crew's chat: ``dashboard:crew-<crew id>`` (``_is_crew_slot_key``).
_CREW_SLOT = re.compile(r"^(?:[a-z]+:)?crew-(c_[0-9a-f]{8})$")
#: The ids a slot's entry may carry for its chat: a crew's chat can be mid-rollover.
_SID_FIELDS = ("sid", "unlanded_sid", "discarded_sid")
#: Set by Kiro Crew on every agent runtime (crews, chats, subagents) and inherited
#: by its shell and the tools it starts; absent from a person's own terminal and
#: from the gateway's own tool spawns (checked on a crew and a chat session).
AGENT_MARKERS = ("KIROCREW_SCRATCH", "KIRO_SESSION_ID")
#: Set by the git shim for an agent: how many GIT_CONFIG_* entries were the
#: caller's own, the caller's GIT_SSH_COMMAND, and "inside an owner lookup".
CONFIG_BASE_VAR = "IR_EE_GIT_CONFIG_BASE"
SSH_ORIG_VAR = "IR_EE_SSH_ORIG"
INNER_VAR = "IR_EE_OWNER_LOOKUP"

# Variables through which glab / gh could pick up some other token or host than the role's.
_GLAB_TOKEN_VARS = ("GITLAB_TOKEN", "GITLAB_ACCESS_TOKEN", "OAUTH_TOKEN", "GITLAB_API_HOST", "GL_HOST", "GITLAB_URI")
#: Variables through which gh or glab choose a repository, remote, host or CI
#: login on their own, which the shim does not read; removed for an agent before
#: the shim decides, so the program works on what the shim judged. From `gh help
#: environment` (gh 2.93) and the strings of glab 1.125.
AGENT_STRIP_VARS = (
    "GH_REPO",                                   # gh: [HOST/]OWNER/REPO
    "REMOTE_ALIAS", "GLAB_REMOTE_ALIAS",         # glab: which remote is the repository
    "GL_HOST", "GITLAB_URI", "GITLAB_API_HOST",  # glab: host (GITLAB_HOST is read by the shim)
    "GLAB_ENABLE_CI_AUTOLOGIN", "CI_SERVER_FQDN", "CI_SERVER_PROTOCOL", "CI_JOB_TOKEN",  # glab CI login
)
_GH_TOKEN_VARS = ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN")


class Refused(Exception):
    """The call must not run: the shim prints why and exits non-zero."""


class OwnedElsewhere(ValueError):
    """The shim directory's ``shims.json`` belongs to another gateway (its owner
    marker names another app data path): install() writes nothing there."""


def _owner() -> str:
    """This gateway's owner marker: its app data path (where its ``roles.json`` is)."""
    return os.path.realpath(ee_creds.roles_path().parent)


def owned_elsewhere(d: Path) -> str | None:
    """The other gateway's app data path when ``<d>/shims.json`` carries an owner
    marker that is not this gateway's, else ``None``. Read from the raw JSON, so a
    file of a newer version or with a broken field is not taken for unowned. A file
    without a marker (written before T19) is taken over: its home is this
    gateway's by ``ee_creds.home_for``."""
    try:
        raw = json.loads((d / "shims.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    owner = raw.get("owner") if isinstance(raw, dict) else None
    if not isinstance(owner, str) or not owner or owner == _owner():
        return None
    # A marker whose gateway is gone (its app data folder no longer exists, e.g. a
    # reclaimed scratch test gateway) is stale: the file is taken over.
    return owner if os.path.isdir(owner) else None


#: Why the shims could not be installed at the last start or install, or ``None``.
#: While set, this gateway works no bound repository (``ee_gateway``): its
#: crews and steps would otherwise run another gateway's shims, or none at all.
_start_problem: str | None = None


def start_problem() -> str | None:
    return _start_problem


# ------------------------------------------------------------------ paths


def shim_dir() -> Path:
    return ee_creds.ee_home() / "bin"


def default_crew_ws() -> Path:
    return Path.home() / "ee-ws"


def steps_root() -> Path:
    return ee_creds.ee_home() / "steps"


def core_home() -> Path:
    """The gateway's Kiro Crew home: ``KIROCREW_HOME``, else ``~/.kiro/crew``. Read in the
    gateway at :func:`install`, never from a shim's caller."""
    v = os.environ.get("KIROCREW_HOME", "")
    return Path(v) if v and os.path.isabs(v) else Path.home() / ".kiro" / "crew"


def session_map_path() -> Path:
    """The core's session map of this gateway (#379)."""
    return core_home() / SESSION_MAP


# ------------------------------------------------------------- install


def _launcher_source(app_dir: Path | None) -> Path:
    """``bin/ee-shim``: in the app bundle (``<app>/bin``) or next to ``src/`` in a checkout."""
    import kirocrew_ee

    candidates = []
    if app_dir is not None:
        candidates.append(Path(app_dir) / "bin" / LAUNCHER)
    candidates.append(Path(kirocrew_ee.__file__).resolve().parents[2] / "bin" / LAUNCHER)
    for c in candidates:
        if c.is_file():
            return c
    raise FileNotFoundError(f"{LAUNCHER} not found in {', '.join(map(str, candidates))}")


def _src_root() -> str:
    """The directory that holds the ``kirocrew_ee`` package (``src/`` or the bundle's ``vendor/``)."""
    import kirocrew_ee

    return str(Path(kirocrew_ee.__file__).resolve().parents[1])


def render_launcher(text: str, *, python: str, src: str) -> str:
    """*text* of ``bin/ee-shim`` with the gateway's interpreter and package root written in."""
    lines = text.splitlines(keepends=True)
    if not lines or not lines[0].startswith("#!"):
        raise ValueError(f"{LAUNCHER} has no #! line")
    if any(c.isspace() for c in python):
        raise ValueError(f"the interpreter path {python!r} has a space; a #! line cannot carry it")
    # -I: a crew's PYTHONPATH / PYTHONHOME must not break or shadow the shim.
    out = [f"#!{python} -I\n"]
    marked = False
    for line in lines[1:]:
        if line.startswith("SRC = None"):
            out.append(f"SRC = {src!r}\n")
            marked = True
        else:
            out.append(line)
    if not marked:
        raise ValueError(f"{LAUNCHER} has no 'SRC = None' line")
    return "".join(out)


#: The well-known folders of git: the core lists them for gh and glab only; git gets the same ones.
GIT_KNOWN = ("/opt/homebrew/bin/git", "/usr/local/bin/git", "/usr/bin/git")


def _candidates(name: str, skip_dir: Path, *, protected: bool = False):
    """Each file the core's provider resolution would try for *name* (well-known install
    directories first, then ``PATH``), skipping the shim directory and anything that resolves
    into it, with ``None`` when it passes the core's provenance check and the reason when not.
    *protected*: the core's strict rule (``require_protected``: root-owned and unwritable by the
    gateway user through every parent)."""
    from kiro_crew.github_runner import provider_executable_candidates, validate_provider_executable

    skip = os.path.realpath(skip_dir)
    known = GIT_KNOWN if name == "git" else ()
    for cand in dict.fromkeys((*known, *provider_executable_candidates(name))):
        if not os.path.isfile(cand):
            continue
        if os.path.dirname(os.path.realpath(cand)) == skip or os.path.dirname(os.path.abspath(cand)) == skip:
            continue
        try:
            validate_provider_executable(cand, require_protected=protected)
            # The path as found (/opt/homebrew/bin/git), not the Cellar path it
            # points to today: `brew upgrade` deletes the old keg. The shim
            # resolves it again at every call (:func:`_runnable`).
            yield os.path.abspath(cand), None
        except (ValueError, OSError) as exc:
            # Untrusted provenance, as the app's own glab resolution does.
            yield os.path.abspath(cand), str(exc) or type(exc).__name__


def real_program(name: str, skip_dir: Path) -> str | None:
    """The real *name* the shim execs: the core's provider resolution (well-known
    install directories first, then ``PATH``), skipping the shim directory and
    anything that resolves into it."""
    for cand, why in _candidates(name, skip_dir):
        if why is None:
            return cand
    return None


def known_dirs(name: str) -> tuple[str, ...]:
    """The well-known folders the lookup tries for *name* before ``PATH``, for a message."""
    try:
        from kiro_crew.github_runner import PROVIDER_EXECUTABLE_CANDIDATES
    except ImportError:
        cands: tuple[str, ...] = ()
    else:
        cands = PROVIDER_EXECUTABLE_CANDIDATES.get(name, ())
    return tuple(dict.fromkeys(os.path.dirname(c) for c in (*(GIT_KNOWN if name == "git" else ()), *cands)))


def pick_real(name: str, skip_dir: Path, kept: Any = None) -> str | None:
    """The real *name* for ``shims.json``: *kept*, the one an earlier start recorded, while that
    file is still there and passes the same checks; else :func:`real_program`.

    #383: an upgrade wrote the ``PATH`` of the person who ran it into the gateway's start file,
    and the first ``glab`` on it was that person's wrapper, which unsets ``GITLAB_TOKEN``. Looked
    up again at that start, it became every crew's glab. The path found at the first start stays
    the real program until that file is gone or no longer passes."""
    from kiro_crew.github_runner import validate_provider_executable

    if isinstance(kept, str) and kept and os.path.isfile(kept):
        skip = os.path.realpath(skip_dir)
        if skip not in (os.path.dirname(os.path.realpath(kept)), os.path.dirname(os.path.abspath(kept))):
            try:
                validate_provider_executable(kept)
                return kept
            except (ValueError, OSError):
                pass
    return real_program(name, skip_dir)


def kept_real(cfg: dict[str, Any] | None, tool: str) -> str | None:
    """The real *tool* that ``shims.json`` (*cfg*) asks a later start to keep: its recorded
    path, unless the start check marked it to be looked up again (:func:`recheck_real`)."""
    if not cfg or tool in (cfg.get("recheck") or []):
        return None
    value = (cfg.get("real") or {}).get(tool)
    return value if isinstance(value, str) else None


def recheck_real(tool: str, path: str) -> bool:
    """#383: the next start looks the real *tool* up again instead of keeping *path*: the start
    check found that this program drops the role's token. Marked in ``shims.json`` only while
    it still records *path*; the next :func:`install` writes the file without the mark."""
    d = shim_dir()
    cfg = _read_config(d)
    if not cfg or owned_elsewhere(d) or cfg["real"].get(tool) != path:
        return False
    cfg["recheck"] = sorted({*(cfg.get("recheck") or []), tool})
    _write_if_changed(d / "shims.json", json.dumps(cfg, indent=2, sort_keys=True) + "\n", 0o600)
    return True


def _write_if_changed(path: Path, text: str, mode: int) -> bool:
    try:
        if path.read_text(encoding="utf-8") == text and (path.stat().st_mode & 0o777) == mode:
            return False
    except OSError:
        pass
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{_secrets.token_hex(4)}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise
    return True


def install(app_dir: Path | None = None, *, crew_ws: Path | None = None) -> dict[str, Any]:
    """Write the shims and ``shims.json``; rewrite only what changed. Returns
    :func:`status`."""
    from . import ee_glab_env

    # T2's writer: chmods ~/.issue-radar-ee to 0700 and keeps glab/config.yml
    # token-free with check_update: false and git_protocol: https.
    d = shim_dir()
    other = owned_elsewhere(d)
    if other:
        # Two gateways pinned to one EE home (IR_EE_HOME): never rewrite the other
        # one's launcher, links or roles_file. Fix the pin, then restart.
        raise OwnedElsewhere(f"{d} belongs to the gateway with app data {other}; give this gateway its own "
                             f"EE home (unset {ee_creds.HOME_ENV} or point it elsewhere) and restart it, or, if "
                             f"that gateway is gone, delete {d / 'shims.json'}")
    ee_glab_env.config_dir()
    d.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(d, 0o700)
    src = _src_root()
    launcher = render_launcher(
        _launcher_source(app_dir).read_text(encoding="utf-8"), python=sys.executable, src=src
    )
    # No crew_ws (app start, POST /shims/install): keep the one ee-config wrote.
    ws = Path(crew_ws or (_read_config(d) or {}).get("crew_ws") or default_crew_ws())
    home = os.path.realpath(Path.home())
    if os.path.realpath(ws) == home or _under(os.path.realpath(ee_creds.ee_home()), os.path.realpath(ws)) is not None:
        raise ValueError(f"crew workspace {ws} must be below the home directory and not contain {ee_creds.ee_home()}")
    _write_if_changed(d / LAUNCHER, launcher, 0o755)
    prev = _read_config(d)
    before = {t: kept_real(prev, t) for t in TOOLS}
    real = {t: pick_real(t, d, before[t]) for t in TOOLS}
    for t in TOOLS:
        if before[t] and real[t] != before[t]:
            logging.getLogger(__name__).warning(
                "issue-radar-ee: the real %s recorded at an earlier start (%s) is gone or no longer passes; "
                "using %s", t, before[t], real[t] or "none")
    for name in LINKS:
        link = d / name
        # Every tool gets its link, also one with no real program found: that link
        # refuses ("real glab not found on the gateway PATH"), so a crew never falls
        # through to an unshimmed glab further down PATH under the owner's login.
        if os.path.islink(link) and os.readlink(link) == LAUNCHER:
            continue
        with contextlib.suppress(FileNotFoundError):
            link.unlink()
        os.symlink(LAUNCHER, link)
    cfg = {
        "version": 1,
        "real": real,
        "roles_file": str(ee_creds.roles_path()),
        "crew_ws": str(ws),
        "steps_root": str(steps_root()),
        "ee_home": str(ee_creds.ee_home()),  # informational: the shim uses its own directory's parent
        "session_map": str(session_map_path()),  # #379: which chat is a crew's (chat_crew)
        "owner": _owner(),  # which gateway this directory belongs to (install() checks it)
        # #498: the gateway's PATH this lookup used; a call for a tool found nowhere looks
        # again on it (:func:`look_again`), never on the caller's own PATH.
        "path": os.environ.get("PATH", ""),
    }
    _write_if_changed(d / "shims.json", json.dumps(cfg, indent=2, sort_keys=True) + "\n", 0o600)
    # The role's gh config dir: no token, HTTPS clones, which the role's credential
    # helper serves (an SSH remote would use the owner's key). glab's is T2's above.
    conf = ee_creds.ee_home() / "gh"
    conf.mkdir(exist_ok=True, mode=0o700)
    os.chmod(conf, 0o700)
    if not (conf / "config.yml").exists():  # gh adds its own keys later; keep them
        _write_if_changed(conf / "config.yml", "git_protocol: https\n", 0o600)
    return status()


def workspace_note(crew_id: str) -> str:
    """The line a bound crew's nudge gets every turn: its worktree root.

    The brief tells a crew to ``git worktree add ... <worktree-root>/...`` without
    saying where that is, and Kiro Crew tells every agent to clone into
    ``$KIROCREW_SCRATCH``. Found by the T15 e2e: both crews of the Redmine scenario worked in
    ``$KIROCREW_SCRATCH``, where the shim then ran them as ``automation``, and their MRs were
    authored by the automation bot. Since #379 a crew's chat is that crew in any folder
    (:func:`chat_crew`); a subagent of it is that crew only under ``crew_ws/<crew id>/``. '' for a crew no binding maps (upstream behaviour)."""
    try:
        roles = ee_creds.load_roles()
    except Exception:  # noqa: BLE001 - no note; the shim still decides by directory
        return ""
    if roles.get("broken") or not any(crew_id in (b.get("crews") or {}) for b in roles["bindings"].values()):
        return ""
    ws = (_read_config(shim_dir()) or {}).get("crew_ws")
    if not isinstance(ws, str) or not ws:
        return ""
    root = os.path.join(ws, crew_id)
    return (f"Your <worktree-root> is `{root}` (create it if missing): make every clone and "
            f"`git worktree add` there, never in `$KIROCREW_SCRATCH` or elsewhere, even where your "
            "general instructions say to clone into `$KIROCREW_SCRATCH`: this rule is for this "
            "repository and wins. Your chat's `git`, `glab` and `gh` act as your own account in "
            "any folder (#379); a subagent of yours does so only inside that root, and anywhere "
            "else its calls on a connected repository are refused.")


def write_step_marker(binding: str, step: str) -> Path:
    """Mark ``steps_root/<binding>/<step>`` as a step directory the app made (T7
    calls this when it creates the checkout). Without the marker the shim does not
    give a directory there the step's role (:func:`_step_dir_ok`)."""
    if step not in STEP_ROLES or not ee_creds.REF_RE.match(binding):
        raise ValueError(f"not a step: {binding}/{step}")
    d = steps_root() / binding / step
    d.mkdir(parents=True, exist_ok=True, mode=0o700)
    marker = d / STEP_MARKER
    _write_if_changed(marker, json.dumps({"binding": binding, "step": step}) + "\n", 0o600)
    return marker


def status() -> dict[str, Any]:
    """Shim state for ``GET /shims`` and ``GET /setup/check``. No secrets."""
    d = shim_dir()
    cfg = _read_config(d)
    other = owned_elsewhere(d)
    first = (os.environ.get("PATH") or "").split(os.pathsep)[:1]
    return {
        "dir": str(d),
        "installed": cfg is not None and not other and not _start_problem
        and all(os.path.islink(d / n) for n in LINKS),
        "other_gateway": other,
        "start_problem": _start_problem,
        "first_on_path": bool(first) and os.path.realpath(first[0]) == os.path.realpath(d),
        "real": {} if other else (cfg or {}).get("real") or {},
    }


def put_first_on_path() -> None:
    """Prepend the shim directory to this process's ``PATH`` (once).

    The core starts kiro-cli with ``kiro_crew.env.augmented_path(PATH)``, which
    puts well-known tool directories (``~/.local/bin``, mise shims,
    ...) in FRONT of a ``PATH`` that does not list them yet, so a ``glab``
    there would win over the shim in a crew's shell. A directory the ``PATH``
    already lists keeps its place, so the shim directory goes in front of the
    already augmented ``PATH``.
    """
    d = str(shim_dir())
    current = os.environ.get("PATH") or os.defpath
    try:
        from kiro_crew.env import augmented_path

        current = augmented_path(current)
    except Exception:  # noqa: BLE001 - an older core without it: the plain PATH
        pass
    rest = [p for p in current.split(os.pathsep) if p and os.path.realpath(p) != os.path.realpath(d)]
    os.environ["PATH"] = os.pathsep.join(dict.fromkeys([d, *rest]))


def startup(app_dir: Path | None, logger: Any) -> None:
    """At app start: install or refresh the shims, keep the app's own glab/gh
    resolution off them, then put them first on the gateway's ``PATH``."""
    global _start_problem
    try:
        st = install(app_dir)
    except Exception as exc:  # noqa: BLE001 - a failed install must not stop the app
        # Fail closed: no bound repository is worked until an install succeeds
        # (POST /shims/install or a restart); repositories without a binding are.
        _start_problem = str(exc)[:500] or type(exc).__name__
        logger.error("issue-radar-ee: shims not installed (%s); no bound repository is worked until they are",
                     _start_problem)
        return
    _start_problem = None
    # The app's own calls set the role's token themselves (T2, T3) and must not
    # go through a shim: pin its glab/gh to the real programs unless the
    # operator pinned them already.
    for var, tool in (("KIROCREW_ISSUE_RADAR_GLAB", "glab"), ("KIROCREW_ISSUE_RADAR_GH", "gh")):
        if st["real"].get(tool):
            # glab by the path it was found by (#25): the app validates it, runs the
            # resolved file and passes this path as argv[0], so a multicall
            # launcher behind a link still sees "glab" (gitlab_client._glab_found).
            # gh by the resolved path, as the app resolved it once per process before EE.
            found = st["real"][tool]
            os.environ.setdefault(var, found if tool == "glab" else os.path.realpath(found))
    put_first_on_path()
    _start_glab_check()
    missing = [t for t in TOOLS if not st["real"].get(t)]
    logger.info(
        "issue-radar-ee: shims in %s, first on PATH%s",
        st["dir"], f"; no real {', '.join(missing)} found" if missing else "",
    )


def _start_glab_check() -> None:
    """#383: whether the glab just pinned passes a role's token, off the start's own thread
    (two reads on the network per GitLab host). IR_EE_NO_START_CHECK=1 leaves it out (tests)."""
    if os.environ.get("IR_EE_NO_START_CHECK") == "1":
        return
    import threading

    from . import ee_glab_probe

    threading.Thread(target=ee_glab_probe.check_at_start, name="ee-glab-start-check", daemon=True).start()


# ------------------------------------------------------- inside the shim


def _read_config(d: Path) -> dict[str, Any] | None:
    try:
        cfg = json.loads((d / "shims.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(cfg, dict) or cfg.get("version") != 1 or not isinstance(cfg.get("real"), dict):
        return None
    return cfg


def _under(path: str, base: str) -> tuple[str, ...] | None:
    """The parts of *path* below *base*, or ``None`` when it is not below it."""
    try:
        rel = Path(path).relative_to(base)
    except ValueError:
        return None
    return rel.parts


def _real_dir(path: str) -> bool:
    """*path* is an existing directory and not a symlink."""
    try:
        return os.path.isdir(path) and not os.path.islink(path)
    except OSError:
        return False


def _step_dir_ok(root: str, binding: str, step: str) -> bool:
    """``root/<binding>/<step>`` is a step directory the app made: both levels are
    real directories (no symlink) and it holds the 0600 marker of the gateway user
    naming this binding and step (:func:`write_step_marker`, written by T7)."""
    d = os.path.join(root, binding, step)
    if not (_real_dir(os.path.join(root, binding)) and _real_dir(d)):
        return False
    try:
        fd = os.open(os.path.join(d, STEP_MARKER), os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0))
    except OSError:
        return False
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or stat.S_IMODE(st.st_mode) != 0o600:
            return False
        if hasattr(os, "getuid") and st.st_uid != os.getuid():
            return False
        doc = json.loads(os.read(fd, 4096).decode("utf-8"))
    except (OSError, ValueError):
        return False
    finally:
        os.close(fd)
    return isinstance(doc, dict) and doc.get("binding") == binding and doc.get("step") == step


def is_agent(env: dict[str, str]) -> bool:
    """The call comes from a Kiro Crew agent session (crew, chat, subagent), not a
    person's own terminal: one of :data:`AGENT_MARKERS` is set."""
    return any(env.get(m) for m in AGENT_MARKERS)


#: The shape of an id the app mints for a crew (``crew_store_records._CREW_ID_RE``).
_CREW_ID_SHAPE = re.compile(r"^c_[0-9a-f]{8}$")


def _is_crew_dir(name: str, cfg: dict[str, Any]) -> bool:
    """Whether ``crew_ws/<name>`` is a crew's workspace: *name* is a crew id some
    binding maps, or has the shape of one (an unmapped crew is then refused, never
    run as someone else). Any other name falls through to the rules below, so a
    shared ``workspace_root`` such as ``~/prj`` keeps the owner's own git, glab and
    gh working there. A role store that exists but cannot be used fails closed:
    every name counts as a crew, and the crew is refused."""
    if _CREW_ID_SHAPE.match(name):
        return True
    roles_file = cfg.get("roles_file")
    if not isinstance(roles_file, str):
        return True
    roles = ee_creds.load_roles(Path(roles_file))
    if roles.get("broken"):
        return True
    return any(name in (b.get("crews") or {}) for b in roles["bindings"].values())


def pick_role(cwd: str, cfg: dict[str, Any], env: dict[str, str]) -> tuple[str, str | None] | None:
    """``(role, binding)`` of a shim call, or ``None`` for the forge's fallback.

    First match wins (``identities.md``):
    1. cwd under ``crew_ws/<crew id>/`` (a mapped crew id or one of its shape,
       :func:`_is_crew_dir`; another name there goes on to the next rule), a crew's
       chat by its id in any folder (:func:`chat_crew`, #379), or
       ``.../kirocrew-workspace/dashboard_crew-<id>`` -> ``crew:<id>``;
    2. cwd under ``steps_root/<binding>/<step>/`` with the step marker -> that
       step's role and binding;
    3. ``IR_EE_ROLE=automation`` and ``IR_EE_BINDING`` set -> those. Only
       ``automation``: ``operator`` comes only from a dashboard cookie and the
       crew and step roles only from a directory;
    4. a Kiro Crew agent session (:func:`is_agent`) -> :data:`AGENT`: a chat that is not
       a crew's, which acts as the person (:func:`person_chat`, :func:`scope_chat`) only
       when the session map names the chat: an id it does not name is refused where the
       person's credential would be used (:data:`UNLISTED_CHAT`);
    5. otherwise ``None`` (a person's own terminal).

    No variable picks a step, the merger or the operator: the directory decides, and
    for git's credential helper that is the directory git runs it in (the repository
    after ``git -C``). A crew is also told by the chat's id (:data:`SESSION_VAR`), which
    the environment carries: this guards against a crew's mistake, not against a crew
    that sets out to pass as another chat (``identities.md``, "Known limit").
    """
    real = os.path.realpath(cwd)
    crew_ws, steps = cfg.get("crew_ws"), cfg.get("steps_root")
    if crew_ws:
        parts = _under(real, os.path.realpath(crew_ws))
        if parts and _is_crew_dir(parts[0], cfg):
            return identity.crew_role(parts[0]), None
    crew = chat_crew(cfg, env) if is_agent(env) else ""
    if crew:
        return identity.crew_role(crew), None
    if steps:
        root = os.path.realpath(steps)
        parts = _under(real, root)
        if parts is not None and len(parts) >= 2:
            binding, step = parts[0], parts[1]
            if step not in STEP_ROLES or not _step_dir_ok(root, binding, step):
                raise Refused(f"{root}/{binding}/{step} is not a step directory the app made")
            return step, binding
    parts = Path(real).parts
    for i, part in enumerate(parts):
        if i and parts[i - 1] == "kirocrew-workspace" and part.startswith("dashboard_crew-") and len(part) > 15:
            return identity.crew_role(part[len("dashboard_crew-"):]), None
    role, binding = env.get("IR_EE_ROLE", ""), env.get("IR_EE_BINDING", "")
    if role == identity.AUTOMATION and binding:
        return role, binding
    if is_agent(env):
        return AGENT, None
    return None


def norm_host(host: str) -> str:
    """A forge host as ``roles.json`` stores it: lower case, no port, no trailing dot."""
    host = (host or "").strip().lower().rstrip(".")
    if host.startswith("["):  # [::1]:443
        return host.split("]", 1)[0] + "]"
    return host.rsplit(":", 1)[0] if host.count(":") == 1 else host


def norm_path(path: str) -> str:
    """A repository path for matching: URL-decoded, ``//`` collapsed, no leading or
    trailing ``/``, no ``.git``, case-folded (GitLab and GitHub paths are
    case-insensitive)."""
    path = re.sub(r"/+", "/", unquote(path or "")).strip("/")
    if path.endswith(".git"):
        path = path[:-4].rstrip("/")
    return path.casefold()


_SCP_URL = re.compile(r"^(?:[^@/\s]+@)?(\[[^\]]+\]|[^:/\s@]+):(?!//)(.*)$")


def _is_url(text: str) -> bool:
    return "://" in text or bool(re.match(r"^[^@/\s]+@[^:/\s]+:", text))


#: ``{address:port of a forge's local sign-in proxy: the forge host}`` (ee_via), set
#: from the store when the shim starts. Empty when no forge has ``via``.
_PROXIES: dict[str, str] = {}
#: The entries of :data:`_PROXIES` that are not a proxy's own address: other
#: spellings of its port. Judged as the forge's repository, never sent a token.
_PROXY_ALIASES: set[str] = set()
#: ``{SSH host of a forge that takes git over SSH: the forge host}`` (ee_git_ssh),
#: set from the store when the shim starts. Empty when no forge has ``git_ssh``.
_SSH_HOSTS: dict[str, str] = {}


def parse_repo(text: str, default_host: str = "") -> tuple[str, str] | None:
    """``(host, path)`` of a repository named in any spelling the shims see, both
    normalized (:func:`norm_host`, :func:`norm_path`), or ``None`` when *text*
    names none. The one normalizer for glab/gh arguments, git remotes and the
    credential helper:

    * a URL: ``https://H[:port]/g/p[.git][/]``, ``ssh://[user@]H[:port]/g/p``;
    * scp syntax with or without a user: ``git@H:g/p.git``, ``H:g/p``;
    * ``H[:port]/g/p`` (a first segment with a dot or a port);
    * ``g/p`` on *default_host*.
    """
    text = (text or "").strip()
    if not text:
        return None
    if "://" in text:
        parts = urlsplit(text)
        host = _PROXIES.get(parts.netloc.rsplit("@", 1)[-1].lower()) or norm_host(parts.hostname or "")
        host = _SSH_HOSTS.get(host, host)
        return (host, norm_path(parts.path)) if host and norm_path(parts.path) else None
    first, sep, rest = text.partition("/")
    if sep and rest and "@" not in first and (":" not in first or re.search(r":\d+$", first)) \
            and ("." in first or ":" in first):
        return _PROXIES.get(first.lower()) or norm_host(first), norm_path(rest)
    m = _SCP_URL.match(text)
    if m and ("." in m.group(1) or "@" in text):
        host = norm_host(m.group(1))
        return (_SSH_HOSTS.get(host, host), norm_path(m.group(2))) if norm_path(m.group(2)) else None
    if default_host and "/" in text and not text.startswith(("/", ".")):
        return norm_host(default_host), norm_path(text)
    return None


def _host_of(url: str) -> str:
    found = parse_repo(url)
    return found[0] if found else ""


def forge_on(roles: dict[str, Any], host: str) -> dict[str, Any] | None:
    host = norm_host(host)
    for forge in (roles.get("forges") or {}).values():
        if norm_host(forge.get("host") or "") == host:
            return forge
    return None


def binding_of(roles: dict[str, Any], host: str, path: str) -> str | None:
    """The binding whose forge is on *host* and whose ``project`` is *path* or
    contains it (``g/p/-/merge_requests/1``, ``o/r/pull/1``)."""
    forges = roles.get("forges") or {}
    host, path = norm_host(host), norm_path(path)
    for bid, binding in (roles.get("bindings") or {}).items():
        forge = forges.get(binding.get("forge"))
        project = norm_path(str(binding.get("project") or ""))
        if not (isinstance(forge, dict) and norm_host(forge.get("host") or "") == host and project):
            continue
        if path == project or path.startswith(project + "/"):
            return bid
    return None


def glab_host(env: dict[str, str], cwd: str, cfg: dict[str, Any], roles: dict[str, Any]) -> str:
    """``GITLAB_HOST``, else the host of ``origin`` in *cwd*, else the only GitLab forge."""
    h = env.get("GITLAB_HOST", "").strip()
    if h:
        return _host_of(h + "/x") if "://" not in h else norm_host(urlsplit(h).hostname or "")
    origin = _git_out(cfg, cwd, env, "remote", "get-url", "origin")
    if _host_of(origin):
        return _host_of(origin)
    gitlab = [f.get("host") for f in (roles.get("forges") or {}).values() if f.get("kind") == "gitlab"]
    return norm_host(gitlab[0]) if len(gitlab) == 1 and gitlab[0] else ""


def _git_rc(cfg: dict[str, Any], cwd: str, env: dict[str, str], *argv: str) -> tuple[int | None, str]:
    """(exit code, stripped stdout) of the real git in *cwd*; ``(None, "")`` when
    it could not run (no trusted git, an OS error, a timeout)."""
    git = _runnable((cfg.get("real") or {}).get("git"))
    if not git:
        return None, ""
    try:
        out = subprocess.run(
            [git, *argv], cwd=cwd, capture_output=True, text=True, errors="replace",
            timeout=GIT_TIMEOUT_SECS, check=False, env={**env, "GIT_TERMINAL_PROMPT": "0"},
        )
    except (OSError, subprocess.TimeoutExpired):
        return None, ""
    return out.returncode, out.stdout.strip()


def _git_out(cfg: dict[str, Any], cwd: str, env: dict[str, str], *argv: str) -> str:
    """stdout of the real git in *cwd*, ``""`` on any failure."""
    rc, out = _git_rc(cfg, cwd, env, *argv)
    return out if rc == 0 else ""


def _positional(args: list[str]) -> list[str]:
    return [a for a in args if not a.startswith("-")]


def cli_repos(
    tool: str, args: list[str], host: str, cfg: dict[str, Any], cwd: str, env: dict[str, str],
    roles: dict[str, Any] | None = None,
) -> list | None:
    """The repositories a glab/gh call works on, as ``(host, path)``, or ``None``
    when the shim cannot tell. An entry is ``None`` where a spelling did not parse.

    * ``None``: an ``api`` call (its path may name any project, by numeric id too,
      or ``graphql``); a group-level glab call (``-g``/``--group``); an
      organisation-level gh call (``--org``/``--owner``, ``-o`` in ``gh secret``
      and ``gh variable``, ``gh repo list``); a ``repo``
      subcommand with an argument the shim cannot read; or no ``-R``/``--repo``,
      URL argument or remote at all.
    * A positional argument that reads as ``group/project`` on *host* (``gh repo
      edit o/r``, ``glab repo view g/p``) that is a binding's project: that
      repository. Such an argument only ever makes a call bound; one that is not a
      binding's project (a file path, a branch ``feature/x``) does not count as an
      identified repository.
    * Else ``-R``/``--repo`` and URL arguments, else the cwd's remotes.
    """
    pos = _positional(args)
    if pos and pos[0] == "api":
        return None
    for a in args:
        if a in ("-g", "--group") or a.startswith("--group=") or (a.startswith("-g") and len(a) > 2 and not a.startswith("--")):
            return None
        # gh at organisation level: org secrets and variables reach a bound repo's CI.
        if tool == "gh" and (a in ("--org", "--owner") or a.startswith(("--org=", "--owner="))):
            return None
        if tool == "gh" and pos and pos[0] in ("secret", "variable") and (a == "-o" or (a.startswith("-o") and len(a) > 2)):
            return None
    if tool == "gh" and pos[:2] == ["repo", "list"]:
        return None
    for a in pos[1:]:
        cand = parse_repo(a, host)
        if cand and roles and binding_of(roles, *cand):
            return [cand]
    if pos and pos[0] == "repo" and any(parse_repo(a, host) is None for a in pos[2:]):
        return None
    found: list = []
    for i, a in enumerate(args):
        name, eq, val = a.partition("=")
        if name in ("-R", "--repo"):
            found.append(parse_repo(val if eq else (args[i + 1] if i + 1 < len(args) else ""), host))
        elif a.startswith("-R") and len(a) > 2:
            found.append(parse_repo(a[2:], host))
        elif _is_url(a):
            found.append(parse_repo(a))
    if found:
        return found
    # No repository on the command line: glab and gh pick one of the cwd's remotes.
    remotes = [line.split()[1] for line in _git_out(cfg, cwd, env, "remote", "-v").splitlines() if len(line.split()) > 1]
    return [parse_repo(u) for u in remotes] or None


def scope_agent(roles: dict[str, Any], host: str, repos: list | None) -> tuple[str, str | None] | None:
    """Who an :data:`AGENT` call on *host* acts as.

    The default is ``automation``: ``(AGENT, None)`` (the forge's), refused when it
    has no credential. ``(AGENT, binding)`` when a repository is a binding's
    project. The owner's login (``None``) only when *host* has no forge in
    ``roles.json`` (EE does not manage it), or when every repository of the call
    was identified and none is bound.
    """
    if _empty(roles) or (not roles.get("broken") and forge_on(roles, host) is None):
        return None
    if roles.get("broken"):
        return AGENT, None
    host = norm_host(host)
    # Unparsed, or a repository on another host than the call's: not identified.
    if not repos or any(r is None or r[0] != host for r in repos):
        return AGENT, None
    for r in repos:
        bid = binding_of(roles, *r)
        if bid:
            return AGENT, bid
    return None


#: #379, review of !402: a chat id the gateway's session map does not name. A crew's
#: subagent has its own id, which the map does not list, so such an id is never the person.
UNLISTED_CHAT = ("the shim cannot tell whether this chat is a crew's: the gateway's list of chats "
                 "does not name it (a subagent's own chat, or a chat that has just started); run "
                 "the call from the chat itself, or a crew's from inside its folder")


def chat_crew(cfg: dict[str, Any], env: dict[str, str]) -> str | None:
    """#379: the crew whose chat runs this call, ``""`` when the map names it as another chat
    of this gateway or the call carries no chat id, ``None`` when the caller is on this
    gateway and the map does not name its id; :class:`Refused` when the shim cannot tell.

    The chat's id is :data:`SESSION_VAR`; the core's session map (``shims.json``
    ``session_map``) names the slot of each chat, by every id the slot carries
    (:data:`_SID_FIELDS`). A slot ``dashboard:crew-<crew id>`` is a crew's. An agent with no
    chat id (a core that names none) is not a crew's: inside a crew's folder it is that
    crew (:func:`pick_role`, rule 1), anywhere else the person. An id the map does not name
    is never the person (a crew's subagent has such an id): on this gateway (its
    ``KIROCREW_HOME`` is the folder of that map) it is ``None``, and :func:`pick_role` still
    lets a crew's folder or a step's decide, and :func:`scope_chat` refuses it where the
    person's credential would be used; a caller of another
    gateway, a map that exists and cannot be read or a shim installed before #379 is
    refused here. A map that does not exist names no chat."""
    sid = env.get(SESSION_VAR, "")
    if not sid:
        return ""
    path = cfg.get("session_map")
    if not isinstance(path, str) or not path:
        raise Refused("this gateway's shims do not know where the chats are listed yet; restart the "
                      "gateway, then run the call again")
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        doc = {}  # the core has written no chat yet: it lists no crew's
    except (OSError, ValueError):
        doc = None
    if not isinstance(doc, dict):
        raise Refused("the shim cannot tell whether this chat is a crew's: the gateway's list of chats "
                      "cannot be read; the call is refused")
    for key, entry in doc.items():
        if isinstance(entry, dict) and any(entry.get(f) == sid for f in _SID_FIELDS):
            m = _CREW_SLOT.match(str(key))
            return m.group(1) if m else ""
    home = env.get("KIROCREW_HOME", "") or str(Path.home() / ".kiro" / "crew")
    if os.path.realpath(home) == os.path.realpath(os.path.dirname(path)):
        return None
    raise Refused("the shim cannot tell whether this chat is a crew's: it is not a chat of this "
                  "gateway; the call is refused")


def person_chat(env: dict[str, str], roles: dict[str, Any]) -> bool:
    """#379: an :data:`AGENT` call is a chat that is not a crew's (:func:`pick_role`), and
    acts as the person, with no question about who sent the turn. Never with EE not set up
    or a broken store."""
    del env
    return not (_empty(roles) or roles.get("broken"))


def persons_terminal(cfg: dict[str, Any], env: dict[str, str], picked: tuple[str, str | None] | None) -> bool:
    """#435, the owner's word on !450: an :data:`AGENT` call from a chat the session map names
    as not a crew's, or from an agent with no chat id, takes exactly the path of a call from the
    person's own terminal (``picked`` ``None``): the real program, the caller's environment as
    it is, the person's own helpers. The shim adds nothing of its own for it, only the log line
    (:data:`PERSON_SIGN_IN`). A chat id the map does not name stays :data:`AGENT`."""
    return picked is not None and picked[0] == AGENT and chat_crew(cfg, env) == ""


def scope_person(roles: dict[str, Any], host: str, repos: list | None) -> tuple[str, str | None] | None:
    """Who a :data:`PERSON` call on *host* acts as: ``(PERSON, binding)``, the binding of
    the repository the call names; ``(PERSON, None)`` when it names no repository that is
    identified on this host. Either way :func:`credential_ref` runs it under the person's own
    sign-in (#435); the role only decides that the session map is asked (:func:`scope_chat`).
    The owner's login (``None``), as for an agent (:func:`scope_agent`): on a host without a
    forge in ``roles.json``, and when every repository of the call was identified on this host
    and none is bound."""
    if forge_on(roles, host) is None:
        return None
    host = norm_host(host)
    for r in repos or []:
        if r is not None and r[0] == host:
            bid = binding_of(roles, *r)
            if bid:
                return PERSON, bid
    if repos and all(r is not None and r[0] == host for r in repos):
        return None
    return PERSON, None


def scope_chat(cfg: dict[str, Any], env: dict[str, str], roles: dict[str, Any], host: str,
               repos: list | None) -> tuple[str, str | None] | None:
    """:func:`scope_person` for a chat that is not a crew's, refused with
    :data:`UNLISTED_CHAT` when it would use the person's credential and the session map does
    not name the chat (a crew's subagent has its own id; review of !402). Where the call runs
    under the owner's own login, as before EE, the map is not asked."""
    picked = scope_person(roles, host, repos)
    if picked is not None and is_agent(env) and chat_crew(cfg, env) is None:
        raise Refused(UNLISTED_CHAT)
    return picked


def _empty(roles: dict[str, Any]) -> bool:
    """EE not set up: no ``roles.json``, or one with nothing in it."""
    return not (roles.get("forges") or roles.get("bindings") or roles.get("credentials") or roles.get("broken"))


def is_crew_or_step(role: str) -> bool:
    return role.startswith("crew:") or role in STEP_ROLES


def never_owner(roles: dict[str, Any], picked: tuple[str, str | None] | None) -> bool:
    """A call that must never reach the owner's helpers or SSH key on any host: a
    crew or a step, once EE is set up, and an agent with a broken store (whose
    hosts are unknown). Other agents: :func:`run_git`."""
    if picked is None or _empty(roles):
        return False
    return is_crew_or_step(picked[0]) or (picked[0] == AGENT and bool(roles.get("broken")))


def credential_ref(
    roles: dict[str, Any], host: str, picked: tuple[str, str | None] | None
) -> tuple[str, str | None]:
    """``(who, reference)`` for a call on *host*; reference ``None`` = the owner's own login.

    A picked role goes through the broker's resolution (``identity.resolve``); a
    crew or step role it refuses raises :class:`Refused`, never the owner's login.
    ``(AGENT, binding)`` (from :func:`scope_agent`) runs as ``automation`` of that
    binding, or of the forge for ``binding=None``, else (#298) of the one binding on
    the host that holds a verified project access token of its own project; it is
    refused when that finds none, and the refusal says to name the repository when
    two or more bindings hold one, or to make the accounts on the page first; on a host without a forge, and with EE not set up, it is the
    owner's login. No picked role -> the forge's ``fallback``: ``none`` (the
    default) is the owner's login.
    """
    if picked is not None and picked[0] == PERSON:
        # #435: the person's own program and sign-in on this machine, as in their terminal;
        # the shim never resolves `operator`, which is the gateway's own (the dashboard).
        return PERSON_SIGN_IN, None
    if picked is not None and picked[0] == AGENT:
        if _empty(roles) or (not roles.get("broken") and forge_on(roles, host) is None):
            return "owner", None
        try:
            ref = identity.resolve(roles, norm_host(host), identity.AUTOMATION, picked[1])
        except ee_creds.CredentialError as exc:
            raise Refused(f"{exc.code}: {exc.message}") from None
        if ref is None:
            held = identity.automation_holders(roles, norm_host(host))
            if picked[1] is None and len(held) > 1:
                raise Refused(
                    f"credential_not_found: an agent call outside a crew worktree runs as automation, and "
                    f"{len(held)} repositories on {host} have an automation account of their own; name the "
                    f"repository (-R <path>) and run the call again (a `glab api` call is never tied to one: use "
                    f"the command with -R); the call is refused"
                )
            if picked[1] is None and held:
                one = (roles.get("bindings") or {})[held[0]]
                state = identity.token_scope(roles, one["roles"][identity.AUTOMATION], norm_host(host),
                                             str(one.get("project") or ""))
                why = ("is not yet verified as that repository's own project token: verify it on the "
                       "repository's Setup page" if state == "unverified" else
                       "is a group, personal or another project's token, which an untied call never uses")
                raise Refused(
                    f"credential_not_found: an agent call outside a crew worktree runs as automation, and the "
                    f"automation account on {host} {why}; or name the repository (-R <path>); the call is refused"
                )
            raise Refused(
                f"credential_not_found: an agent call outside a crew worktree runs as automation, which has "
                f"no account {'for this repository' if picked[1] else 'on ' + host} yet: make the accounts on the "
                f"page first (\"Create the accounts for me\" on the repository's Setup page); the call is refused"
            )
        return "automation (agent outside a crew worktree)", ref
    if picked is not None:
        role, binding = picked
        try:
            ref = identity.resolve(roles, host, role, binding)
        except ee_creds.CredentialError as exc:
            raise Refused(f"{exc.code}: {exc.message}") from None
        return (role if ref else "owner"), ref
    forge = forge_on(roles, host) if not roles.get("broken") else None
    fb = (forge or {}).get("fallback") or "none"
    return ("owner", None) if fb == "none" else (f"fallback {fb}", fb)


def credential(
    roles: dict[str, Any], roles_file: str, host: str, picked: tuple[str, str | None] | None
) -> tuple[str, ee_creds.Token | None]:
    """``(who, token)`` for a call on *host*: :func:`credential_ref`, then the
    broker's token for exactly that host (``for_host``). Any broker error refuses."""
    who, ref = credential_ref(roles, host, picked)
    if ref is None:
        return who, None
    try:
        return who, ee_creds.token(ref, roles_file=Path(roles_file), for_host=norm_host(host))
    except ee_creds.CredentialError as exc:
        raise Refused(f"{exc.code}: {exc.message}") from None


def _note(line: str) -> None:
    print(f"[ee] {line}", file=sys.stderr)


def _unmapped_uids(proc: Path = Path("/proc")) -> set[int]:
    """``{overflowuid}`` when this process runs in a Linux user namespace that does
    not map root, else empty. Kiro Crew's agent sandbox on Linux is such a
    namespace: it maps only the gateway user, so ``/usr/bin/glab`` (root's) reads as
    owned by the overflow uid (65534) there. A file of that owner without group or
    other write is still not writable by this user; install() checked the path's
    full provenance outside the sandbox."""
    try:
        ranges = [line.split() for line in (proc / "self/uid_map").read_text().splitlines()]
        overflow = int((proc / "sys/kernel/overflowuid").read_text().strip())
    except (OSError, ValueError):
        return set()
    for r in ranges:
        if len(r) == 3 and r[1].isdigit() and r[2].isdigit() and int(r[1]) <= 0 < int(r[1]) + int(r[2]):
            return set()  # root is mapped: its files show their real owner
    return {overflow}


def _runnable(path: str | None) -> str | None:
    """Where the stored *path* (``/opt/homebrew/bin/git``) points now, if that is a
    regular executable file of root or the gateway user that nobody else may write.
    Resolved at every call, so ``brew upgrade`` moving the keg changes nothing.
    install() ran the core's full provenance check on the same path; this one
    looks at the target only, not its parent directories (cheap, every call)."""
    return _runnable_why(path)[0]


def _runnable_why(path: str | None) -> tuple[str | None, str]:
    """:func:`_runnable`, and what is wrong with *path* when it is not (#498: the refusal says it)."""
    if not path:
        return None, "no path"
    real = os.path.realpath(path)
    try:
        st = os.stat(real)
    except OSError:
        return None, "is gone"
    unmapped = _unmapped_uids() if hasattr(os, "getuid") else set()
    owners = ({0, os.getuid()} | unmapped) if hasattr(os, "getuid") else {st.st_uid}
    if not stat.S_ISREG(st.st_mode) or not os.access(real, os.X_OK):
        return None, "is not an executable file"
    if st.st_uid not in owners:
        return None, f"belongs to uid {st.st_uid}, neither root nor the gateway's user"
    if st.st_mode & 0o022:
        return None, "can be changed by other users (group- or world-writable)"
    if st.st_uid in unmapped and not _dirs_not_writable(os.path.dirname(real), owners):
        # The overflow uid also stands for every other unmapped user: then no
        # directory above the program may be writable by anyone but its owners.
        return None, "sits in a folder other users can change"
    return real, ""


def _dirs_not_writable(d: str, owners: set[int]) -> bool:
    """Whether *d* and every directory above it belong to *owners* and are not
    group- or other-writable."""
    while True:
        try:
            st = os.stat(d)
        except OSError:
            return False
        if st.st_uid not in owners or st.st_mode & 0o022:
            return False
        parent = os.path.dirname(d)
        if parent == d:
            return True
        d = parent


def _late_real(tool: str, env: dict[str, str]) -> str | None:
    """For a caller that is not an agent (a person's terminal, the gateway itself):
    the *tool* on its own ``PATH``, skipping the shim directory, when install found
    none. An agent never gets this: it is refused (:func:`_exec`)."""
    try:
        from kiro_crew.github_runner import validate_provider_executable
    except ImportError:
        return None  # no provenance check here: refuse rather than run an unchecked program
    here = os.path.realpath(shim_dir())
    for p in (env.get("PATH") or "").split(os.pathsep):
        # Neither this shim folder nor another gateway's (it would pick a role
        # from that gateway's roles.json).
        if not p or os.path.realpath(p) == here or os.path.exists(os.path.join(p, "shims.json")):
            continue
        cand = os.path.join(p, tool)
        if not os.path.isfile(cand) or os.path.dirname(os.path.realpath(cand)) == here or not _runnable(cand):
            continue
        try:
            validate_provider_executable(cand)  # the same check install() applies
        except (ValueError, OSError):
            continue
        return cand
    return None


def look_again(tool: str) -> tuple[str | None, list[tuple[str, str]]]:
    """#498: a call for a *tool* that ``shims.json`` records as not found looks it up again,
    for an agent as for a person: the candidates of the start (:func:`_candidates`) on the
    well-known folders and the gateway's ``PATH`` that start recorded, never the caller's own
    ``PATH`` (an agent sets that one: T19), under the core's strict provenance rule (a crew can
    write wherever the gateway user can). What it finds is
    written to ``shims.json``, so the lookup happens once. A tool the file records is never
    looked up by a call (#383). Returns what it found, and each candidate it refused with why."""
    d = shim_dir()
    cfg = _read_config(d)
    if not cfg or owned_elsewhere(d):
        return None, []
    recorded = (cfg.get("real") or {}).get(tool)
    if isinstance(recorded, str) and recorded:
        return recorded, []   # another call recorded it meanwhile: the caller checks it (_runnable)
    path = cfg.get("path") if isinstance(cfg.get("path"), str) else ""
    # Neither this shim folder nor another gateway's (it would pick a role from that
    # gateway's roles.json), as :func:`_late_real` skips them.
    here = os.path.realpath(d)
    entries = [p for p in path.split(os.pathsep)
               if p and os.path.realpath(p) != here and not os.path.exists(os.path.join(p, "shims.json"))]
    # Only a program nobody but root can change (the core's strict rule): this lookup runs while
    # crews work, and a crew can write every folder the gateway user can. A program it found there
    # would become every role's real one. The start takes those: a person installed them.
    refused: list[tuple[str, str]] = []
    found = None
    saved = os.environ.get("PATH")
    os.environ["PATH"] = os.pathsep.join(entries)
    try:
        for cand, why in _candidates(tool, d, protected=True):
            if why is None and not _runnable(cand):
                why = _runnable_why(cand)[1]
            if why is None:
                found = cand
                break
            refused.append((cand, why))
    except ImportError:
        return None, [("", "the gateway's provenance check cannot be loaded here")]
    finally:
        if saved is None:
            os.environ.pop("PATH", None)
        else:
            os.environ["PATH"] = saved
    if found:
        cfg = _read_config(d)   # read again: write only over a file that still records none
        if cfg and cfg["real"].get(tool):
            return cfg["real"][tool], []   # another call recorded one first: that one stays
        if cfg and not owned_elsewhere(d):
            cfg["real"][tool] = found
            with contextlib.suppress(OSError):   # a read-only home: the next call looks again
                _write_if_changed(d / "shims.json", json.dumps(cfg, indent=2, sort_keys=True) + "\n", 0o600)
    return found, refused


def _not_found(tool: str, refused: list[tuple[str, str]]) -> str:
    """#498: what was looked for and where; no restart is asked for."""
    dirs = list(known_dirs(tool))
    where = (", ".join(dirs) + " or on the gateway's PATH") if dirs else "on the gateway's PATH"
    text = f"{tool} is not installed in {where}; install it there and ask again"
    for cand, why in refused:
        text += f" ({cand} did not pass the check: {why})" if cand else f" ({why})"
    if any(cand for cand, _ in refused):
        text += (f"; while the gateway runs, a {tool} is taken only where nobody but root can change it, "
                 "so one installed elsewhere is taken at the gateway's next start")
    return text


def _exec(real: str | None, tool: str, args: list[str], env: dict[str, str]) -> None:
    if not real:
        real, refused = look_again(tool)
        if not real and not is_agent(env):
            real = _late_real(tool, env)
        if not real:
            raise Refused(_not_found(tool, refused))
    prog = _runnable(real)
    if not prog:
        why = _runnable_why(real)[1]
        raise Refused(f"the real {tool} recorded at the gateway's start, {real}, {why}; put a trusted {tool} "
                      "there, or restart the gateway so it looks the program up again")
    try:
        # The checked target runs, under the name it was found by (#25): a launcher
        # that picks its tool from argv[0] (a multicall link) would see the target's
        # own name otherwise. argv[0] is only a name; the file run is `prog`.
        os.execve(prog, [real, *args], env)
    except OSError as exc:
        raise Refused(f"cannot run {prog} ({exc.strerror})") from None


def _git_cwd(cwd: str, args: list[str]) -> str:
    """The directory git works in: *cwd* moved by leading ``-C <dir>`` options."""
    i = 0
    while i < len(args) and args[i].startswith("-"):
        if args[i] == "-C" and i + 1 < len(args):
            cwd = os.path.join(cwd, args[i + 1])
            i += 2
        elif args[i] in ("-c", "--git-dir", "--work-tree", "--namespace") and i + 1 < len(args):
            i += 2
        else:
            i += 1
    return cwd


def _crew_author(roles: dict[str, Any], picked: tuple[str, str | None] | None) -> dict[str, str]:
    if not picked or not picked[0].startswith("crew:"):
        return {}
    crew_id = picked[0][len("crew:"):]
    for binding in (roles.get("bindings") or {}).values():
        author = (binding.get("authors") or {}).get(crew_id)
        if (binding.get("crews") or {}).get(crew_id) and isinstance(author, dict):
            return {k: v for k, v in author.items() if k in ("name", "email") and isinstance(v, str) and v}
    return {}


def _https_rewrites(h: str) -> list[tuple[str, str]]:
    """``url.https://<h>/.insteadOf`` for the usual SSH spellings of host *h* (crews
    and steps; any other SSH remote is refused for them by ``protocol.ssh.allow``)."""
    return [(f"url.https://{h}/.insteadOf", s) for s in (f"git@{h}:", f"ssh://git@{h}/", f"ssh://git@{h}:22/", f"ssh://{h}/")]


def _via(roles: dict[str, Any], host: str) -> str | None:
    """The local sign-in proxy of the GitLab forge on *host* (``ee_via``), from the
    store only. A stored address that is not on this machine refuses the call."""
    from . import ee_via

    try:
        return ee_via.of_host(norm_host(host), roles)
    except ee_creds.CredentialError as exc:
        raise Refused(exc.message) from None


def _via_host(roles: dict[str, Any], protocol: str, host: str) -> str | None:
    """The forge host whose local sign-in proxy is ``<protocol>://<host>`` (*host*
    with its port, as git names it to a credential helper), or ``None``."""
    for h, via in _vias(roles).items():
        if via == f"{protocol}://{host.lower()}":
            return h
    return None


def _vias(roles: dict[str, Any]) -> dict[str, str]:
    """``{forge host: via}`` for the forges that have a usable one. A forge whose
    stored address is refused is left out: its own calls refuse (:func:`_via`),
    the other forges work as they did."""
    out: dict[str, str] = {}
    for forge in (roles.get("forges") or {}).values():
        h = norm_host(str(forge.get("host") or ""))
        with contextlib.suppress(Refused):
            via = _via(roles, h) if h else None
            if via:
                out[h] = via
    return out


_LOOPBACK_NAMES = ("127.0.0.1", "[::1]", "localhost")


def _proxy_names(roles: dict[str, Any]) -> dict[str, str]:
    """``{address:port: forge host}`` for every forge's local sign-in proxy, and for
    the other loopback spellings of its port (``localhost:<port>``, the other
    address family). The proxy's own address wins over another forge's spelling.
    A repository named by any of them is judged as the forge's; a token is given
    for the proxy's own address only (:func:`_via_host`)."""
    vias = _vias(roles)
    out = {urlsplit(via).netloc: h for h, via in vias.items()}
    for h, via in vias.items():
        for name in _LOOPBACK_NAMES:
            out.setdefault(f"{name}:{urlsplit(via).port}", h)
    return out


def _via_git(h: str, via: str) -> list[tuple[str, str]]:
    """git config that sends every spelling of host *h*'s remotes to its local
    sign-in proxy, follows no redirect there (the sign-in service must never get
    a token) and uses no outbound web proxy for it (``http_proxy`` would get the
    plain-http request, token included)."""
    return [(f"http.{via}/.followRedirects", "false"), (f"http.{via}/.proxy", ""),
            *((f"url.{via}/.insteadOf", s) for s in (f"https://{h}/", *(s for _, s in _https_rewrites(h))))]


#: git subcommands that always talk to a remote. `remote` and `submodule` are left
#: out: most of their forms only read the local repository (`remote -v`,
#: `submodule status`), and those must work while the sign-in has expired.
def _sshs(roles: dict[str, Any], bad: dict[str, str] | None = None) -> dict[str, str]:
    """``{forge host: its git_ssh}`` for the forges that take git over SSH
    (ee_git_ssh). A forge whose stored value is not one is left out and named in
    *bad* (host: why): a git that talks to it is refused (:func:`run_git`), the
    helper gives it no token, and the other forges work as they did."""
    out: dict[str, str] = {}
    for forge in (roles.get("forges") or {}).values():
        h = norm_host(str(forge.get("host") or ""))
        try:
            ssh = ee_git_ssh.of_forge(forge) if h else None
        except ee_creds.CredentialError as exc:
            if bad is not None:
                bad[h] = exc.message
            continue
        if ssh:
            out[h] = ssh
    return out


#: The one remote command git sends over SSH: a git service and one repository.
_SSH_GIT = re.compile(r"git[ -](upload-pack|receive-pack|upload-archive) '([^'\s;|&`$<>\\]+)'\Z")


def _ssh_argv(ssh: str, command: list[str]) -> list[str]:
    """ssh's arguments for a forge that takes git over SSH, built from the stored
    address: the user, the host and the port are the configured ones, whatever
    the caller named."""
    where, _, port = ssh.partition(":")
    return ["-o", "SendEnv=GIT_PROTOCOL", *(["-p", port] if port else []), where, *command]


def _ssh_git(h: str, ssh: str) -> list[tuple[str, str]]:
    """The git config that sends forge host *h*'s remotes, in every spelling, to
    where that forge takes git over SSH."""
    return [(f"url.{ee_git_ssh.base(ssh)}/.insteadOf", s)
            for s in (f"https://{h}/", *(s for _, s in _https_rewrites(h)))]


def _own_projects(roles: dict[str, Any], picked: tuple[str, str | None], host: str) -> set[str]:
    """The projects on *host* a crew or a step works on: its bindings' own."""
    role, binding = picked
    out: set[str] = set()
    for bid, b in (roles.get("bindings") or {}).items():
        forge = forge_on_id(roles, b) or {}
        if norm_host(forge.get("host") or "") == host and (
                bid == binding or (role.startswith("crew:") and role[len("crew:"):] in (b.get("crews") or {}))):
            out.add(norm_path(str(b.get("project") or "")))
    return out


_GIT_NETWORK = ("fetch", "pull", "push", "clone", "ls-remote")


def _git_remote_hosts(cfg: dict[str, Any], args: list[str], env: dict[str, str]) -> set[str]:
    """The hosts a git call can reach: its remotes' and the URLs it names."""
    head = args[:_git_subcommand(args)]
    urls = [w for w in args if _is_url(w)]
    urls += [u for r in _git_lines(cfg, env, head, "remote") for u in _git_lines(cfg, env, head, "remote", "get-url", "--all", r)]
    return {found[0] for found in map(parse_repo, urls) if found}


def _sign_in_check(via: str, host: str) -> None:
    """Before glab or git goes to a forge's local sign-in proxy: when the sign-in
    has expired, say so in the app's own sentence in place of the tool's error
    (a web page where JSON was expected). A proxy that is not running, and one
    that answers, change nothing."""
    from . import ee_via

    if ee_via.probe_expired(via):
        raise Refused(f"{ee_via.SIGN_IN_CODE}: {ee_via.sign_in_message(host)}")


def _ssh_sign_in_check(ssh: str, host: str, env: dict[str, str]) -> None:
    """Before a git that talks to a forge over SSH (ee_git_ssh): one sign-in to its
    SSH address, which never waits (BatchMode, a short timeout). When no key of the
    person's is accepted, say so in the app's own sentence in place of git's error.
    An SSH host that cannot be reached, and one that answers, change nothing."""
    program = shutil.which("ssh", path=env.get("PATH") or os.defpath)
    if not program:
        return
    where, _, port = ssh.partition(":")
    argv = [program, "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "-T", *(["-p", port] if port else []), where]
    try:
        out = subprocess.run(argv, capture_output=True, text=True, timeout=10, check=False, env=env,
                             stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return
    if out.returncode != 0 and ee_git_ssh.refused(out.stderr):
        raise Refused(f"{ee_git_ssh.SIGN_IN_CODE}: {ee_git_ssh.sign_in_message(host)}")


def _add_config(env: dict[str, str], entries: list[tuple[str, str]]) -> int:
    """Append *entries* as ``GIT_CONFIG_KEY_n``/``VALUE_n``; returns the count before."""
    count = env.get("GIT_CONFIG_COUNT", "0") or "0"
    if not count.isdigit():
        raise Refused(f"GIT_CONFIG_COUNT={count!r} is not a number")
    n = int(count)
    for i, (k, v) in enumerate(entries, start=n):
        env[f"GIT_CONFIG_KEY_{i}"], env[f"GIT_CONFIG_VALUE_{i}"] = k, v
    env["GIT_CONFIG_COUNT"] = str(n + len(entries))
    env["GIT_TERMINAL_PROMPT"] = "0"
    return n


def run_git(cfg: dict[str, Any], roles: dict[str, Any], args: list[str], env: dict[str, str]) -> None:
    """git with the role's credential helper, and the crew's author when
    ``authors`` names one. git runs the helper in its own working directory (the
    repository after ``git -C``), where the helper picks the same role again.

    An agent (outside crew and step directories, EE set up): git is not judged here
    at all. Our helper becomes the only one (``credential.helper=`` then ours), with
    ``useHttpPath`` on the forge hosts, and decides per request from the URL git
    actually uses (push URL, branch remote, submodule): a bound or unidentified
    repository on a forge host gets automation or nothing; anything else gets the
    owner's own helpers, which it runs through ``git credential fill`` with the
    caller's original config. SSH goes through ``core.sshCommand`` = our guard,
    which refuses SSH to a forge host unless the repository is identified and not
    bound (:func:`run_ssh_guard`).
    """
    cwd = os.path.abspath(_git_cwd(os.getcwd(), args))
    picked = pick_role(cwd, cfg, env)
    if persons_terminal(cfg, env, picked):
        # #435: a person's chat is the person's own terminal. A design clone still publishes
        # only through `ee-design push` (#49).
        if not _empty(roles) and _git_push_plan(cfg, args, env) is not None:
            design = _design_refusal(cwd, "git", args)
            if design is not None:
                raise design
        k = _git_subcommand(args)
        if k < len(args) and args[k] in _GIT_NETWORK:
            _note(f"git {args[k]} as {PERSON_SIGN_IN}")
        picked = None
    if picked is not None and is_agent(env) and not _empty(roles) and picked[0] in (AGENT, identity.AUTOMATION):
        plan = _git_push_plan(cfg, args, env)
        if plan is not None and picked[0] == AGENT and person_chat(env, roles):
            # #379: a push from a chat the session map does not name: the credential helper
            # refuses it where it would act as the person (UNLISTED_CHAT). A design clone still
            # publishes only through `ee-design push` (#49).
            design = _design_refusal(cwd, "git", args)
            if design is not None:
                raise design
            plan = None
        if plan is not None:
            why = "`git push`" if picked[0] == identity.AUTOMATION else _git_push_refusal(cfg, roles, plan, env)
            if why:
                raise _design_refusal(cwd, "git", args) or automation_refusal(cfg, why)
    entries: list[tuple[str, str]] = []
    helper_path = shlex.quote(str(shim_dir() / HELPER))
    helper = "!" + helper_path
    hosts = [norm_host(f.get("host") or "") for f in (roles.get("forges") or {}).values() if f.get("host")]
    vias = _vias(roles)
    bad: dict[str, str] = {}
    sshs = _sshs(roles, bad)  # git of these hosts goes over SSH, not through `via`
    k = _git_subcommand(args)
    if bad and picked is not None and k < len(args) and args[k] in _GIT_NETWORK:
        for h in bad.keys() & _git_remote_hosts(cfg, args, env):
            raise Refused(bad[h])  # never HTTPS with a token in its place
    if vias and picked is not None and k < len(args) and args[k] in _GIT_NETWORK:
        named = _git_remote_hosts(cfg, args, env)
        for h, via in vias.items():
            if h in named and h not in sshs:
                _sign_in_check(via, h)
    if sshs and picked is not None and k < len(args) and args[k] in _GIT_NETWORK:
        for h in sshs.keys() & _git_remote_hosts(cfg, args, env):
            _ssh_sign_in_check(sshs[h], h, env)
    if picked is not None and picked[0] == AGENT and not never_owner(roles, picked):
        if not _empty(roles):
            # Every git gets the helper: a blobless clone's lazy fetch (`git show`,
            # `log -p`) is a child git that never reaches the shim (T21 third review).
            entries += [("credential.helper", ""), ("credential.helper", helper)]
            entries += [(f"credential.https://{h}.useHttpPath", "true") for h in hosts]
            for h, via in vias.items():
                # The same for a forge's local sign-in proxy (ee_via): the helper
                # reads a request for that address as one for the forge.
                if h not in sshs:
                    entries += [(f"credential.{via}.useHttpPath", "true"), *_via_git(h, via)]
            for h, ssh in sshs.items():
                entries += _ssh_git(h, ssh)  # the guard below lets a bound repository be read only
            if _automation_repo(cfg, roles, args, env):
                # No hooks where automation answers: a hook's `git push` would skip the
                # shim and still get automation's login.
                args = _no_hooks(args)
            entries += [("core.sshCommand", f"{helper_path} ssh-guard"), ("ssh.variant", "ssh")]
            # The owner's own SSH command, which the guard runs for SSH it allows.
            for var in ("GIT_SSH_COMMAND", "GIT_SSH"):
                if env.get(var):
                    env[SSH_ORIG_VAR] = env.pop(var) if var == "GIT_SSH_COMMAND" else shlex.quote(env.pop(var))
                    break
            env[CONFIG_BASE_VAR] = str(_add_config(env, entries))
        _exec(cfg["real"].get("git"), "git", args, env)
    if never_owner(roles, picked):
        # A crew or step never reaches the owner's credential helper on any host:
        # ours answers for the configured hosts (or refuses), every other fails.
        entries.append(("credential.helper", ""))
        entries += [(f"credential.https://{h}.helper", helper) for h in hosts]
        # SSH would use the owner's key and never ask a helper: rewrite the
        # configured hosts' SSH remotes to HTTPS and refuse SSH to anything else.
        for h in hosts:
            if h in sshs:
                # A GitLab that takes git over SSH only (ee_git_ssh): the host's remotes
                # go there, under the person's key, through our guard.
                entries += _ssh_git(h, sshs[h])
            elif h in vias:
                # A GitLab behind single sign-on (ee_via): the host's remotes go to
                # the forge's local sign-in proxy, where our helper answers for the
                # full address.
                entries += [(f"credential.{vias[h]}.helper", helper), *_via_git(h, vias[h])]
            else:
                entries += _https_rewrites(h)
        if sshs:
            # SSH runs only through the guard, which lets this crew or step reach its
            # own projects on such a forge and nothing else.
            entries += [("core.sshCommand", f"{helper_path} ssh-guard"), ("ssh.variant", "ssh")]
            for var in ("GIT_SSH_COMMAND", "GIT_SSH"):
                env.pop(var, None)  # either would run in place of the guard
        else:
            entries.append(("protocol.ssh.allow", "never"))
    else:
        for host in hosts:
            try:
                _, ref = credential_ref(roles, host, picked)
            except Refused:
                ref = "refused"  # the helper refuses at use; the owner's helper must not answer
            if ref is None:
                continue  # this call runs under the owner's login on this host
            entries += [(f"credential.https://{host}.helper", ""), (f"credential.https://{host}.helper", helper)]
            if host in sshs:
                entries += _ssh_git(host, sshs[host])
            elif host in vias:
                entries += [(f"credential.{vias[host]}.helper", ""), (f"credential.{vias[host]}.helper", helper),
                            *_via_git(host, vias[host])]
                # The other spellings of the proxy's port (localhost, the other address
                # family, the other scheme): ours alone is asked, and it gives nothing,
                # so the owner's own login for such an address never answers here.
                port = urlsplit(vias[host]).port
                for url in (f"{s}://{n}:{port}" for s in ("http", "https") for n in _LOOPBACK_NAMES):
                    if url != vias[host]:
                        entries += [(f"credential.{url}.helper", ""), (f"credential.{url}.helper", helper)]
    if picked is not None and picked[0] == identity.AUTOMATION and is_agent(env) and not _empty(roles):
        args = _no_hooks(args)  # T21: as for an agent above
    author = _crew_author(roles, picked)
    entries += [(f"user.{k}", v) for k, v in sorted(author.items())]
    if entries:
        _add_config(env, entries)
    _exec(cfg["real"].get("git"), "git", args, env)


def _no_hooks(args: list[str]) -> list[str]:
    """*args* with ``-c core.hooksPath=/dev/null`` right before the subcommand: the
    last ``-c`` wins, so a caller's own ``-c core.hooksPath=…`` (or one in
    ``GIT_CONFIG_*``) cannot turn hooks back on (T21b)."""
    k = _git_subcommand(args)
    return [*args[:k], "-c", "core.hooksPath=/dev/null", *args[k:]] if k < len(args) else args


# ------------------------------------- automation for an agent: read only (T21)
#
# An agent that runs as automation on a bound repository: rule 3 (``IR_EE_ROLE=automation``),
# or an agent with a broken role store; since #379 a chat is its crew or the person. That
# account may read, and write issues, labels and comments; it must never push,
# open, approve or merge merge requests, because then the forge records
# automation as the author and the merger sees a second writer. These checks run
# only for an agent caller (:func:`is_agent`): the gateway's own spawns, steps
# and crews in their worktrees are judged by the rules above as before.
#
# shortcut: this stops a crew that works in the wrong directory, not an agent set
# on getting around it (it can read automation's token from the credential
# helper); the forge's own permissions are the hard limit (identities.md, "Shims").

#: T21 (third review): for an agent resolved to automation, glab and gh run only
#: what is on these lists; everything else is refused (fail closed). A read is
#: ``<group> <verb>`` as the FIRST two arguments (``()`` = the group alone), so no
#: flag before them can make the shim misread which subcommand runs.
_READS = {
    "glab": {
        "mr": {"list", "view", "diff", "issues", "approvers", "checkout"},
        "issue": {"list", "view"},
        "ci": {"list", "status", "trace", "get"},  # not `view`: an interactive TUI that can run jobs
        "job": {"list", "view", "trace", "artifact"},
        "repo": {"view", "list", "clone", "search", "contributors"},
        "release": {"list", "view", "download"},
        "label": {"list"}, "milestone": {"list"}, "iteration": {"list"},
        "variable": {"list"}, "schedule": {"list"},
        "auth": {"status"},
        "version": (), "help": (),
    },
    "gh": {
        "pr": {"list", "view", "diff", "checks", "status", "checkout"},
        "issue": {"list", "view", "status"},
        "run": {"list", "view", "watch", "download"},
        "workflow": {"list", "view"},
        "repo": {"view", "list", "clone"},
        "release": {"list", "view", "download"},
        "label": {"list"}, "secret": {"list"}, "variable": {"list"},
        "search": {"issues", "prs", "repos", "code", "commits"},
        "auth": {"status"},
        "status": (), "version": (), "help": (),
    },
}
#: The writes allowed, each in one canonical form: ``<group> <verb> <number>``
#: followed only by these flags, each with its value as the next argument or after
#: ``=`` (long flags) and never combined with another flag. ``text`` flags carry a
#: comment that must pass the quick-action line rule, ``labels`` flags carry
#: ordinary labels (comma-separated).
_WRITES = {
    "glab": {("issue", "note"): {"-m": "text", "--message": "text"},
             ("issue", "update"): {"--label": "labels", "--unlabel": "labels"}},
    "gh": {("issue", "comment"): {"-b": "text", "--body": "text"},
           ("issue", "edit"): {"--add-label": "labels", "--remove-label": "labels"}},
}
#: Flags any allowed write may also carry: the repository.
_REPO_FLAGS = {"-R", "--repo"}
#: What every write on the two lists (above and below) writes to. Whether
#: automation may write it is the one table's answer (``ee_permissions``, #48):
#: if the table gave automation read-only issues, both lists would be empty.
_WRITES_TO = "issues"


def _automation_writes() -> bool:
    return ee_permissions.may_write(identity.AUTOMATION, _WRITES_TO, options=False)


#: api writes allowed: (tool, method, path pattern on the normalised path) -> the
#: fields allowed, and what each carries. No query string, no other field, no
#: file or stdin body. ``label`` in a pattern is a path segment that names one label.
_API_WRITES = [
    ("glab", "POST", re.compile(r"projects/(?P<project>[^/]+)/issues/\d+/notes"), {"body": "text"}),
    ("glab", "PUT", re.compile(r"projects/(?P<project>[^/]+)/issues/\d+"), {"add_labels": "labels", "remove_labels": "labels"}),
    ("gh", "POST", re.compile(r"repos/(?P<project>[^/%]+/[^/%]+)/issues/\d+/comments"), {"body": "text"}),
    ("gh", "POST", re.compile(r"repos/(?P<project>[^/%]+/[^/%]+)/issues/\d+/labels"), {"labels[]": "labels"}),
    ("gh", "DELETE", re.compile(r"repos/(?P<project>[^/%]+/[^/%]+)/issues/\d+/labels/(?P<label>[^/]+)"), {}),
]

#: What a design chat may write besides the agents' list, only from a design clone
#: and only on its own binding (#44): a new issue with a title and a text, and a
#: comment on a merge or pull request. Never a label, an assignee or a milestone.
#: ``(group, verb)`` -> (the flags, each ``title``, ``text`` or ``yes`` (a boolean),
#: the kind of write, whether a number comes third).
_DESIGN_WRITES = {
    "glab": {("issue", "create"): ({"-t": "title", "--title": "title", "-d": "text", "--description": "text",
                                    "-y": "yes", "--yes": "yes"}, "issue", False),
             ("mr", "note"): ({"-m": "text", "--message": "text"}, "comment", True)},
    "gh": {("issue", "create"): ({"-t": "title", "--title": "title", "-b": "text", "--body": "text"}, "issue", False),
           ("pr", "comment"): ({"-b": "text", "--body": "text"}, "comment", True)},
}
#: The same writes as ``api`` calls: (tool, method, path pattern, fields, required
#: fields, kind). A pull request comment on GitHub is an issue comment, which every
#: agent may already write.
_DESIGN_API_WRITES = [
    ("glab", "POST", re.compile(r"projects/(?P<project>[^/]+)/issues"), {"title": "title", "description": "text"},
     {"title"}, "issue"),
    ("glab", "POST", re.compile(r"projects/(?P<project>[^/]+)/merge_requests/\d+/notes"), {"body": "text"},
     {"body"}, "comment"),
    ("gh", "POST", re.compile(r"repos/(?P<project>[^/%]+/[^/%]+)/issues"), {"title": "title", "body": "text"},
     {"title"}, "issue"),
]
#: At most this many design writes of each kind per design in an hour. A brake on a
#: loop (text injected through an issue), not a control: any process of the same OS
#: user can rewrite the count file.
DESIGN_CAPS = {"issue": 10, "comment": 30}
DESIGN_CAP_SECS = 3600
DESIGN_COUNT_FILE = ".ee-design-writes"
MAX_TITLE = 255


def _title_why(title: str) -> str | None:
    if not title.strip():
        return "an empty title"
    if "\n" in title or "\r" in title or len(title) > MAX_TITLE:
        return f"a title that is not one line of at most {MAX_TITLE} characters"
    return None


def design_forge_check(tool: str, args: list[str], project: str, binding_ok: bool, host: str = "",
                        design_host: str = "") -> tuple[str | None, str | None]:
    """``(why it is refused, kind)`` for a glab/gh call of a design chat that the
    agents' list refused: :data:`_DESIGN_WRITES` in their canonical form, or
    :data:`_DESIGN_API_WRITES` on *project* (``norm_path`` of the design's own
    repository on *design_host*). A CLI form names that repository with exactly
    one ``-R``/``--repo`` (read on *host*, the call's host), and *binding_ok* says
    the shim resolved the call to the design's binding too: text that reads like a
    repository (a title ``group/project``) never picks the target. *kind* is set
    whenever the call has the form of a design write, refused or not."""
    if not args:
        return "no command", None
    if args[0] == "api":
        method, endpoint, fields, unknown, _query = _api_parse(args[1:])
        if unknown:
            return "with an option the shim does not know", None
        method = (method or ("POST" if fields else "GET")).upper()
        path = _api_path(endpoint)
        if "?" in endpoint or "#" in endpoint or any(seg in (".", "..") for seg in unquote(path).split("/")):
            return f"{method} {path}", None
        for t, m, pattern, allowed, required, kind in _DESIGN_API_WRITES:
            hit = pattern.fullmatch(path) if t == tool and m == method else None
            if not hit:
                continue
            if norm_path(unquote(hit.group("project"))) != project:
                return f"{method} {path}: not this design's own repository", kind
            if not design_host or norm_host(host) != norm_host(design_host):
                return f"{method} {path}: not on this design's own code host", kind
            texts, seen = [], set()
            for opt, kv in fields:
                key, eq, val = kv.partition("=")
                if opt in ("--input", "--form") or not eq or key not in allowed or (
                        opt in ("F", "--field") and val.startswith("@")):
                    return f"{method} {path} with a field the shim does not allow ({_safe_word(key)})", kind
                if allowed[key] == "title" and _title_why(val):
                    return f"{method} {path} with {_title_why(val)}", kind
                texts.append(val)
                seen.add(key)
            if not required <= seen:
                return f"{method} {path} without {', '.join(sorted(required - seen))}", kind
            if _quick_action(texts):
                return f"{method} {path} with a GitLab quick action (a line starting with /)", kind
            return None, kind
        return f"{method} {path}", None
    entry = _DESIGN_WRITES[tool].get((args[0], args[1] if len(args) > 1 else ""))
    if entry is None:
        return "not a write a design chat may make", None
    flags, kind, numbered = entry
    group, verb = args[0], args[1]
    if not binding_ok:
        return f"`{tool} {group} {verb}` not on this design's own repository", kind
    i = 2
    if numbered:
        if len(args) < 3 or not args[2].isdigit():
            return f"`{tool} {group} {verb}` without a number as its third argument", kind
        i = 3
    texts, titles, repos = [], [], []
    while i < len(args):
        a = args[i]
        name, eq, val = a.partition("=") if a.startswith("--") else (a, "", "")
        if name not in flags and name not in _REPO_FLAGS:
            return f"`{tool} {group} {verb}` with {_safe_word(a.split('=', 1)[0])}", kind
        if flags.get(name) == "yes":
            if eq:
                return f"`{tool} {group} {verb}` with {name}=", kind
            i += 1
            continue
        if not eq:
            if i + 1 >= len(args):
                return f"`{tool} {group} {verb}` with {name} and no value", kind
            val, i = args[i + 1], i + 1
        if name in flags:
            if val == "-":
                return f"`{tool} {group} {verb}` with a text read from stdin", kind
            (titles if flags[name] == "title" else texts).append(val)
        else:
            repos.append(val)
        i += 1
    target = parse_repo(repos[0], host) if len(repos) == 1 else None
    if target != (norm_host(design_host), project) or not project:
        return (f"`{tool} {group} {verb}` without exactly one -R naming this design's own repository "
                f"({project or 'unknown'})"), kind
    if kind == "issue":
        if len(titles) != 1:
            return f"`{tool} {group} {verb}` without one title", kind
        if _title_why(titles[0]):
            return f"`{tool} {group} {verb}` with {_title_why(titles[0])}", kind
        if len(texts) != 1:
            return f"`{tool} {group} {verb}` without its text (an editor would open)", kind
    elif not texts:
        return f"`{tool} {group} {verb}` without its text (an editor would open)", kind
    if _quick_action(titles + texts):
        return f"`{tool} {group} {verb}` with a GitLab quick action (a line starting with /)", kind
    return None, kind


def design_count(binding: str, number: str, kind: str, now: float) -> str | None:
    """Count one design write of *kind*; why it is refused when the hour's cap is
    reached or the count file cannot be kept (fail closed)."""
    from . import ee_design_cmd

    d = ee_design_cmd.ws_root() / binding / number
    path = d / DESIGN_COUNT_FILE
    try:
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(fd, "rb") as fh:
                doc = json.loads(fh.read(64 * 1024).decode("utf-8") or "{}")
        except FileNotFoundError:
            doc = {}
        if not isinstance(doc, dict):
            doc = {}
        recent = {k: [t for t in v if isinstance(t, (int, float)) and now - DESIGN_CAP_SECS < t <= now]
                  for k, v in doc.items() if k in DESIGN_CAPS and isinstance(v, list)}
        if len(recent.get(kind, [])) >= DESIGN_CAPS[kind]:
            what = "issues" if kind == "issue" else "merge request comments"
            return (f"this design chat already wrote {DESIGN_CAPS[kind]} {what} in the last hour; "
                    "ask the person to write the next one")
        recent.setdefault(kind, []).append(now)
        tmp = d / f"{DESIGN_COUNT_FILE}.{_secrets.token_hex(6)}"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as fh:
            json.dump(recent, fh)
        os.replace(tmp, path)
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        return f"the design's write count cannot be kept ({type(exc).__name__})"
    return None
#: ``api`` flags of glab 1.125 and gh 2.93: short ones that take a value, short
#: booleans, long ones that take a value, long booleans. Any other flag on an
#: ``api`` call is refused for automation (the shim could misread the call).
_API_SHORT_VALUE = set("XHfFqtpR")
_API_SHORT_BOOL = set("i")
_API_LONG_VALUE = {"--method", "--header", "--raw-field", "--field", "--input", "--jq", "--template", "--hostname",
                   "--preview", "--cache", "--repo", "--form", "--placeholder", "--output"}
_API_LONG_BOOL = {"--paginate", "--include", "--silent", "--verbose", "--slurp", "--help"}
#: Options whose value is a request field (``key=value``); any of them makes the default method POST.
_API_FIELD_OPTS = {"f", "F", "--raw-field", "--field", "--form"}
#: A line GitLab could run as a quick action. Fail closed: any line that, after
#: leading whitespace, starts with ``/`` and a letter, inside a code block or not;
#: GitLab's markdown is not mirrored, so a path line such as ``/var/log/x`` counts too.
_QUICK_ACTION = re.compile(r"^\s*/[A-Za-z]")


def _api_parse(args: list[str]) -> tuple[str, str, list[tuple[str, str]], bool, str | None]:
    """``(method, endpoint, fields, unknown, query)`` of an ``api`` call (*args*
    after ``api``), read the way pflag reads them: short flags may be combined
    (``-iXPUT``), a value flag takes the rest of its cluster or the next argument,
    ``--`` ends the flags. *fields* are ``(option, key=value)`` pairs; *unknown* is
    set by a flag the shim does not know."""
    method, endpoint, fields, unknown, i = "", "", [], False, 0
    while i < len(args):
        a = args[i]
        i += 1
        if a == "--":
            endpoint = endpoint or (args[i] if i < len(args) else "")
            break
        if a.startswith("--"):
            name, eq, val = a.partition("=")
            if name in _API_LONG_BOOL:
                continue
            if name not in _API_LONG_VALUE:
                unknown = True
                continue
            if not eq:
                val = args[i] if i < len(args) else ""
                i += 1
            if name == "--method":
                method = val
            elif name in _API_FIELD_OPTS or name == "--input":
                fields.append((name, val))
            continue
        if a.startswith("-") and len(a) > 1:
            j = 1
            while j < len(a):
                c = a[j]
                j += 1
                if c in _API_SHORT_BOOL:
                    continue
                if c not in _API_SHORT_VALUE:
                    unknown = True
                    break
                val = _short_value(a[j:])
                if not a[j:]:
                    val = args[i] if i < len(args) else ""
                    i += 1
                if c == "X":
                    method = val
                elif c in _API_FIELD_OPTS:
                    fields.append((c, val))
                break
            continue
        endpoint = endpoint or a
    queries = [v[len("query="):] for o, v in fields if o != "--input" and v.startswith("query=")]
    query = None if not queries else ("@" if any(q.startswith("@") for q in queries) else "\n".join(queries))
    return method, endpoint, fields, unknown, query


def _quick_action(texts: list[str]) -> bool:
    """Whether any of *texts* has a line GitLab could run as a quick action. CR is
    dropped first, as GitLab does; ``\\v``, ``\\f`` and Unicode line breaks split lines."""
    return any(_QUICK_ACTION.match(line) for t in texts for line in t.replace("\r", "").splitlines())


def _short_value(val: str) -> str:
    """A short flag's attached value as pflag reads it: ``-m=x`` is ``-m x``."""
    return val[1:] if val.startswith("=") else val


def _split_labels(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


def _safe_word(word: str) -> str:
    return word if re.fullmatch(r"[A-Za-z0-9._-]{1,40}", word) else "(an unreadable word)"


def _api_path(endpoint: str) -> str:
    """The endpoint's path as the forge routes it: scheme, host and ``api/v4`` or
    ``api/v3`` dropped, ``\\`` as ``/``, repeated ``/`` collapsed, no leading or
    trailing ``/``. The query is not part of it."""
    path = endpoint.split("?", 1)[0].split("#", 1)[0]
    if "://" in path:
        path = urlsplit(path).path
    path = re.sub(r"/+", "/", path.replace("\\", "/")).strip("/")
    return re.sub(r"^(?:api/v[34]/)", "", path)


def _api_check(tool: str, args: list[str], projects: set[str] | None = None) -> tuple[str | None, list[str]]:
    """``(why it is refused, labels it sets or removes)`` for an ``api`` call (*args*
    after ``api``) of an agent resolved to automation: GET/HEAD anywhere, a write
    only on :data:`_API_WRITES` with its listed fields, and (T21b) only on one of
    *projects* (``norm_path`` of the bound repositories), named by its path: a
    numeric id or a ``:id`` placeholder cannot be compared and is refused."""
    method, endpoint, fields, unknown, _query = _api_parse(args)
    if unknown:
        return "with an option the shim does not know", []
    method = (method or ("POST" if fields else "GET")).upper()
    path = _api_path(endpoint)
    if method in ("GET", "HEAD") and unquote(path) != "graphql":
        return None, []
    shown = f"{method} {path or '(no endpoint)'}"
    if "?" in endpoint or "#" in endpoint:
        return f"{shown} with a query string", []
    if any(seg in (".", "..") for seg in unquote(path).split("/")):
        return shown, []
    for t, m, pattern, allowed in (_API_WRITES if _automation_writes() else ()):
        hit = pattern.fullmatch(path) if t == tool and m == method else None
        if not hit:
            continue
        project = norm_path(unquote(hit.group("project")))
        if projects is not None and project not in projects:
            return (f"{shown}: {_safe_word(project) if '/' not in project else project[:80]} is not a repository "
                    "of this binding (name it by its path, e.g. projects/group%2Fproject)"), []
        texts, labels = [], []
        if "label" in pattern.groupindex:
            labels.append(unquote(hit.group("label")))
        for opt, kv in fields:
            key, eq, val = kv.partition("=")
            if opt == "--input" or opt == "--form" or not eq or key not in allowed or (opt in ("F", "--field") and val.startswith("@")):
                return f"{shown} with a field the shim does not allow ({_safe_word(key)})", []
            if allowed[key] == "text":
                texts.append(val)
            else:
                labels += _split_labels(val)
        if not fields and allowed:
            return f"{shown} without the fields it needs", []
        if _quick_action(texts):
            return f"{shown} with a GitLab quick action (a line starting with /)", []
        return None, labels
    return shown, []


def agent_forge_check(tool: str, args: list[str], projects: set[str] | None = None) -> tuple[str | None, list[str]]:
    """``(why it is refused, labels it sets or removes)`` for a glab/gh call of an
    agent resolved to automation. Allowed: :data:`_READS`, :data:`_WRITES` in their
    canonical form, and ``api`` per :func:`_api_check`. Labels returned are
    checked against tier and crew labels by the caller."""
    if not args:
        return None, []
    group = args[0]
    if group == "api":
        why, labels = _api_check(tool, args[1:], projects)
        return (f"`{tool} api` {why}" if why else None), labels
    reads = _READS[tool].get(group)
    if reads == ():
        return None, []
    verb = args[1] if len(args) > 1 else ""
    if reads is not None and verb in reads:
        if group == "auth" and any(a in ("-t", "--show-token") or a.startswith("--show-token=") for a in args):
            return f"`{tool} auth status` printing automation's token", []
        return None, []
    flags = _WRITES[tool].get((group, verb)) if _automation_writes() else None
    if flags is None:
        return f"`{tool} {_safe_word(group)} {_safe_word(verb)}` (not a read or an allowed write)", []
    if len(args) < 3 or not args[2].isdigit():
        return f"`{tool} {group} {verb}` without an issue number as its third argument", []
    texts, labels, i = [], [], 3
    while i < len(args):
        a = args[i]
        name, eq, val = a.partition("=") if a.startswith("--") else (a, "", "")
        if name not in flags and name not in _REPO_FLAGS:
            return f"`{tool} {group} {verb}` with {_safe_word(a.split('=', 1)[0])} (only " \
                   f"{', '.join(sorted(flags))} and -R are allowed, each with its value)", []
        if not eq:
            if i + 1 >= len(args):
                return f"`{tool} {group} {verb}` with {name} and no value", []
            val, i = args[i + 1], i + 1
        if name in flags:
            if flags[name] == "text":
                if val == "-":
                    return f"`{tool} {group} {verb}` with a text read from stdin", []
                texts.append(val)
            else:
                labels += _split_labels(val)
        i += 1
    if _quick_action(texts):
        return f"`{tool} {group} {verb}` with a GitLab quick action (a line starting with /)", []
    if flags.get("-m") == "text" or flags.get("-b") == "text":
        if not texts:
            return f"`{tool} {group} {verb}` without its text (an editor would open)", []
    elif not labels:
        return f"`{tool} {group} {verb}` without a label to add or remove", []
    return None, labels


#: Labels that carry a decision (T21, ka-boo#15: the tier label came from the
#: automation bot because the triage crew worked from its scratch clone). Automation
#: may still set other labels for an agent; these, and every tier label the
#: binding's factory.yml names, only a crew, the triager or a person sets.
_MEANING_PREFIXES = ("tier::", "crew:")


def meaning_label(names: list[str], tiers: set[str]) -> str | None:
    """The first of *names* that carries a decision: ``tier::*``, ``crew:*``, a
    factory.yml tier label, or ``"*"`` (every label)."""
    for name in names:
        n = name.strip().casefold()
        if n == "*" or n.startswith(_MEANING_PREFIXES) or n in tiers:
            return name
    return None


def _factory_tiers(tool: str, cfg: dict[str, Any], env: dict[str, str], project: str) -> set[str] | None:
    """The tier labels of *project*'s ``factory.yml`` on its default branch, read
    with the call's own token: every ``label:`` value, and each tier's label as
    the factory reads it (its ``label``, else its key: the installer's file
    names no label, its tiers ``T1``..``T4`` are the labels). Empty without a
    factory.yml (404), ``None`` when it could not be read, or where this
    interpreter has no YAML reader (fail closed)."""
    prog = _runnable((cfg.get("real") or {}).get(tool))
    if not prog:
        return None
    if tool == "glab":
        argv = [prog, "api", f"projects/{quote(project, safe='')}/repository/files/factory.yml/raw?ref=HEAD"]
    else:
        argv = [prog, "api", f"repos/{project}/contents/factory.yml", "-H", "Accept: application/vnd.github.raw"]
    try:
        out = subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=30, check=False, env=env)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if out.returncode != 0:
        return set() if re.search(r"\b404\b|Not Found", out.stderr + out.stdout) else None
    labels = {m.group(1).strip().casefold() for m in re.finditer(
        r"""(?m)^\s*label:\s*["']?([^"'#\n]+?)["']?\s*(?:#.*)?$""", out.stdout)}
    try:
        import yaml
    except ImportError:  # no YAML reader here: which labels are tiers is not known (fail closed)
        return None
    try:
        doc = yaml.safe_load(out.stdout)
    except Exception:  # noqa: BLE001 - not YAML: the factory cannot use the file either; the lines above stand
        doc = None
    tiers = doc.get("tiers") if isinstance(doc, dict) else None
    for key, spec in (tiers.items() if isinstance(tiers, dict) else ()):
        label = spec.get("label") if isinstance(spec, dict) else None
        # a label that is not one plain value is not a label the factory can use: the key stands
        labels.add(str(label if label and not isinstance(label, (list, dict)) else key).strip().casefold())
    return labels


#: git subcommands that write to a remote.
_GIT_PUSHES = {"push", "send-pack", "http-push"}
#: Common git built-ins that never push: no alias lookup for them (git runs a
#: built-in before an alias of the same name).
_GIT_BUILTINS = frozenset(
    "add am apply archive blame branch cat-file checkout cherry-pick clean clone commit config credential "
    "describe diff fetch for-each-ref format-patch gc grep hash-object help init log ls-files ls-remote "
    "merge merge-base mv name-rev notes pull range-diff reflog remote reset restore rev-list rev-parse revert "
    "rm shortlog show show-ref sparse-checkout stash status switch symbolic-ref tag update-ref version "
    "worktree".split())
#: git's global options that take a separate value.
_GIT_VALUE_OPTS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env",
                   "--super-prefix", "--attr-source"}
_MENTIONS_PUSH = re.compile(r"\b(?:push|send-pack|http-push)\b")


def _git_subcommand(args: list[str]) -> int:
    """Index of git's subcommand in *args* (``len(args)`` when there is none)."""
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in _GIT_VALUE_OPTS else 1
    return i


def _git_commands_run(rest: list[str]) -> str | None:
    """The command text a git subcommand runs or pushes with (``rest[0]`` is the
    subcommand): ``rebase -x``, ``bisect run``, ``submodule foreach``,
    ``filter-branch --*-filter``, ``subtree push``, ``lfs push``. git puts its own
    exec path first for those, so an inner ``git push`` would not reach the shim."""
    sub, out = rest[0], []
    if sub in ("subtree", "lfs") and "push" in rest[1:3]:
        return " ".join(["push", *rest[rest.index("push") + 1:]])
    if sub == "bisect" and rest[1:2] == ["run"]:
        return " ".join(rest[2:])
    if sub == "submodule" and "foreach" in rest:
        return " ".join(rest[rest.index("foreach") + 1:])
    for i, a in enumerate(rest[1:], start=1):
        name, eq, val = a.partition("=")
        takes = (sub == "rebase" and name in ("-x", "--exec")) or (sub == "filter-branch" and name.endswith("-filter"))
        if takes:
            out.append(val if eq else (rest[i + 1] if i + 1 < len(rest) else ""))
        elif sub == "rebase" and a.startswith("-x") and len(a) > 2:
            out.append(a[2:])
    return " ".join(out) if out else None


def _git_push_plan(cfg: dict[str, Any], args: list[str], env: dict[str, str]) -> tuple[str, list[str]] | None:
    """How a git call pushes, aliases expanded: ``("push", args)`` for ``push``,
    ``send-pack``, ``http-push``; ``("indirect", words)`` for a command that runs
    commands mentioning push (a shell alias, :func:`_git_commands_run`), or an
    alias the shim cannot read; ``None`` when it does not push."""
    k = _git_subcommand(args)
    head, rest = args[:k], args[k:]
    for _ in range(10):  # bounds alias chains; git refuses loops itself
        if not rest:
            return None
        sub = rest[0]
        if sub in _GIT_PUSHES:
            return "push", [*head, *rest]
        ran = _git_commands_run(rest)
        if ran is not None:
            return ("indirect", ran.split()) if _MENTIONS_PUSH.search(ran) else None
        if sub in _GIT_BUILTINS:
            return None  # git runs a built-in, never an alias of that name
        rc, alias = _git_rc(cfg, os.getcwd(), env, *head, "config", "--get", f"alias.{sub}")
        if rc == 1:
            return None  # no such alias: git runs `git-<sub>` or fails
        if rc != 0 or not alias:
            return "indirect", []  # the lookup failed: it may be a push (fail closed)
        if alias.startswith("!"):
            return ("indirect", alias[1:].split()) if _MENTIONS_PUSH.search(alias) else None
        try:
            words = shlex.split(alias)
        except ValueError:
            return "indirect", []
        k = _git_subcommand(words)  # an alias may start with global options (`-p push`)
        head, rest = [*head, *words[:k]], [*words[k:], *rest[1:]]
    return "indirect", []


def _git_lines(cfg: dict[str, Any], env: dict[str, str], head: list[str], *argv: str) -> list[str]:
    return [line for line in _git_out(cfg, os.getcwd(), env, *head, *argv).splitlines() if line.strip()]


def _remote_push_urls(cfg: dict[str, Any], env: dict[str, str], head: list[str], repo: str) -> list[str]:
    """Push URLs of *repo*, a remote name or a URL, with ``pushurl``, ``insteadOf``
    and ``pushInsteadOf`` applied the way git applies them."""
    urls = _git_lines(cfg, env, head, "remote", "get-url", "--push", "--all", repo)
    if urls or not repo:
        return urls
    # A URL: git pushes to it rewritten by the longest matching pushInsteadOf, else
    # by insteadOf (what `ls-remote --get-url` applies).
    best = ""
    for line in _git_lines(cfg, env, head, "config", "--get-regexp", r"^url\..*\.pushinsteadof$"):
        key, _, prefix = line.partition(" ")
        if prefix and repo.startswith(prefix) and len(prefix) > len(best):
            best, base = prefix, key[len("url."):-len(".pushinsteadof")]
    if best:
        return [base + repo[len(best):]]
    return _git_lines(cfg, env, head, "ls-remote", "--get-url", repo)


def _all_push_urls(cfg: dict[str, Any], env: dict[str, str], head: list[str]) -> list[str]:
    """Push URLs of every remote of the repository and the URLs of its submodules
    (``.gitmodules`` and ``submodule.*.url``)."""
    urls = [u for r in _git_lines(cfg, env, head, "remote") for u in _remote_push_urls(cfg, env, head, r)]
    top = _git_out(cfg, os.getcwd(), env, *head, "rev-parse", "--show-toplevel")
    sub = [line.split(None, 1)[1] for line in _git_lines(
        cfg, env, head, "config", "--get-regexp", r"^submodule\..*\.url$") if " " in line]
    if top and os.path.isfile(os.path.join(top, ".gitmodules")):
        sub += [line.split(None, 1)[1] for line in _git_lines(
            cfg, env, head, "config", "--file", os.path.join(top, ".gitmodules"), "--get-regexp",
            r"^submodule\..*\.url$") if " " in line]
    return urls + [u for s in sub for u in (_remote_push_urls(cfg, env, head, s) or [s])]


def _automation_repo(cfg: dict[str, Any], roles: dict[str, Any], args: list[str], env: dict[str, str]) -> bool:
    """Whether the repository a git call works in reaches automation's login: any
    remote's fetch or push URL, or a submodule's, is bound or unidentified on a
    forge host. Outside a repository, nothing does."""
    head = args[:_git_subcommand(args)]
    fetch = [u for r in _git_lines(cfg, env, head, "remote") for u in _git_lines(cfg, env, head, "remote", "get-url", "--all", r)]
    return _automation_url(roles, fetch + _all_push_urls(cfg, env, head)) is not None


def _automation_url(roles: dict[str, Any], urls: list[str]) -> str | None:
    """The first of *urls* an agent's push would serve with automation: a bound or
    unidentified repository on a forge host (or any, with a broken store)."""
    for url in urls:
        found = parse_repo(url)
        if found is None:
            host = _host_of(url) or (urlsplit(url).hostname or "" if "://" in url else "")
            if host and (roles.get("broken") or forge_on(roles, host) is not None):
                return f"a URL on {norm_host(host)} the shim cannot read"
            continue  # a local path, or another host
        if scope_agent(roles, found[0], [found]) is not None:
            return f"{found[0]}/{found[1]}"
    return None


def _git_push_target(args: list[str]) -> str:
    """The repository argument of ``git push``/``send-pack``/``http-push``, or ``""``."""
    i = _git_subcommand(args) + 1
    while i < len(args):
        a = args[i]
        if a == "--":
            return args[i + 1] if i + 1 < len(args) else ""
        if a in ("-o", "--push-option", "--repo", "--receive-pack", "--exec", "--recurse-submodules"):
            if a == "--repo" and i + 1 < len(args):
                return args[i + 1]
            i += 2
            continue
        if a.startswith("--repo="):
            return a[len("--repo="):]
        if not a.startswith("-"):
            return a
        i += 1
    return ""


def _git_push_refusal(cfg: dict[str, Any], roles: dict[str, Any], plan: tuple[str, list[str]],
                      env: dict[str, str]) -> str | None:
    """For an agent's push (:func:`_git_push_plan`): what it would push as
    automation, or ``None`` when every URL it may push to is off the managed hosts
    or a repository identified as not bound (the owner's own helpers answer them,
    as before). git runs in the caller's directory with its own global options.

    A direct push is judged by its target's push URLs, plus the submodules' when
    it pushes them along. An indirect one (or a direct one whose target the shim
    cannot resolve) is judged by every URL it could reach: the URLs in its command
    text, every remote's push URLs and the submodules' URLs."""
    kind, args = plan
    head = args[:_git_subcommand(args)] if kind == "push" else []
    if kind == "indirect":
        urls = [w for w in args if _is_url(w)] + _all_push_urls(cfg, env, head)
        hit = _automation_url(roles, urls)
        return f"a command that pushes (to {hit})" if hit else None
    repo = _git_push_target(args)
    if not repo:
        branch = _git_out(cfg, os.getcwd(), env, *head, "symbolic-ref", "--short", "-q", "HEAD")
        get = lambda key: _git_out(cfg, os.getcwd(), env, *head, "config", "--get", key)  # noqa: E731
        repo = ((branch and get(f"branch.{branch}.pushRemote")) or get("remote.pushDefault")
                or (branch and get(f"branch.{branch}.remote")) or "origin")
    urls = _remote_push_urls(cfg, env, head, repo)
    recurse = ""
    for i, a in enumerate(args):
        if a.startswith("--recurse-submodules="):
            recurse = a.split("=", 1)[1]
        elif a == "--recurse-submodules":
            recurse = args[i + 1] if i + 1 < len(args) else ""
    recurse = recurse or _git_out(cfg, os.getcwd(), env, *head, "config", "--get", "push.recurseSubmodules")
    if not recurse and _git_out(cfg, os.getcwd(), env, *head, "config", "--bool", "--get", "submodule.recurse") == "true":
        recurse = "on-demand"
    # A target that is no remote, no URL and no local path is one the shim misread:
    # judge everything the push could reach (fail closed).
    known = (repo in _git_lines(cfg, env, head, "remote") or _is_url(repo)
             or os.path.exists(os.path.join(_git_cwd(os.getcwd(), head), repo)))
    if not urls or not known or recurse in ("on-demand", "only"):
        urls += _all_push_urls(cfg, env, head)
    hit = _automation_url(roles, urls)
    return f"`git push` to {hit}" if hit else None


def automation_refusal(cfg: dict[str, Any], what: str) -> Refused:
    root = cfg.get("crew_ws") or str(default_crew_ws())
    return Refused(
        f"automation_read_only: {what} would run as automation, which only reads and writes issues, ordinary "
        f"labels and comments for an agent outside a crew worktree; run this from your crew worktree "
        f"{os.path.join(root, '<crew id>')} (a clone in a session scratch folder is not one), or, for your "
        "own work, from your own terminal. A chat that works for the owner asks her with `ee-owner` "
        "(`ee-owner --help`): she approves each request on the dashboard")


def _owner_env(cfg: dict[str, Any], env: dict[str, str]) -> dict[str, str]:
    """*env* with the git shim's own ``GIT_CONFIG_*`` entries taken off again, so a
    git started with it sees the caller's original configuration."""
    out = dict(env)
    base = out.pop(CONFIG_BASE_VAR, "")
    count = out.get("GIT_CONFIG_COUNT", "0") or "0"
    if base.isdigit() and count.isdigit():
        for i in range(int(base), int(count)):
            out.pop(f"GIT_CONFIG_KEY_{i}", None)
            out.pop(f"GIT_CONFIG_VALUE_{i}", None)
        out["GIT_CONFIG_COUNT"] = base
    out[INNER_VAR] = "1"  # our helper stays silent inside (no recursion)
    out["GIT_TERMINAL_PROMPT"] = "0"
    # The owner's helpers (`!glab auth git-credential`) must run the real programs,
    # not the shims, which would answer as the agent again.
    shims = os.path.realpath(shim_dir())
    out["PATH"] = os.pathsep.join(p for p in (out.get("PATH") or "").split(os.pathsep) if p and os.path.realpath(p) != shims)
    return out


def _owner_credential(cfg: dict[str, Any], env: dict[str, str], op: str, request: str) -> int:
    """Answer *op* with the owner's own credential helpers: ``git credential
    fill|approve|reject`` with the caller's original configuration."""
    git = _runnable((cfg.get("real") or {}).get("git"))
    sub = {"get": "fill", "store": "approve", "erase": "reject"}.get(op)
    if not git or not sub:
        return 0
    try:
        out = subprocess.run([git, "credential", sub], input=request, capture_output=True, text=True,
                             timeout=60, check=False, env=_owner_env(cfg, env))
    except (OSError, subprocess.TimeoutExpired):
        return 0
    if op == "get" and out.returncode == 0:
        sys.stdout.write("".join(f"{line}\n" for line in out.stdout.splitlines() if line.startswith(("username=", "password="))))
    return 0


def run_agent_helper(cfg: dict[str, Any], roles: dict[str, Any], op: str, req: dict[str, str],
                     request: str, env: dict[str, str]) -> int:
    """The credential helper for an agent: automation for a bound or unidentified
    repository on a forge host (refused without a credential), the owner's own
    helpers for everything else."""
    if env.get(INNER_VAR):
        return 0
    # A request for a forge's local sign-in proxy (ee_via) is a request for that
    # forge: the owner's own login for that address must not answer for a bound
    # repository.
    behind = _via_host(roles, req.get("protocol", ""), req.get("host", ""))
    if not behind and req.get("host", "").lower() in _proxy_names(roles):
        # Another spelling of a proxy's port (localhost, the other address family,
        # another scheme): whatever listens there is not known to be the proxy, and
        # the owner's own login for it must not stand in for the forge's rules.
        _note(f"git credential for {req.get('host')} refused: name the forge's own address")
        return 1
    host = behind or norm_host(req.get("host", ""))
    if (forge_on(roles, host) or {}).get("git_ssh") is not None:
        return 0  # this forge's git goes over SSH (ee_git_ssh): no token, nobody's, answers for it
    if forge_on(roles, host) is None and not roles.get("broken"):
        return _owner_credential(cfg, env, op, request)
    path = req.get("path", "")
    served = bool(behind) or req.get("protocol") == "https"
    repos = [(host, norm_path(path))] if path and served else None
    # #379: a chat the session map does not name is refused where it would act as the person
    # (a person's chat never gets here, #435: :func:`persons_terminal`).
    picked = scope_chat(cfg, env, roles, host, repos) if person_chat(env, roles) else scope_agent(roles, host, repos)
    if picked is None:
        return _owner_credential(cfg, env, op, request)
    if op != "get":
        return 0
    if not served:
        _note(f"git credential for {host} refused: only HTTPS is served for an agent")
        return 1
    try:
        who, tok = credential(roles, cfg["roles_file"], host, picked)
    except Refused as exc:
        _note(f"git credential for {host} refused: {exc}")
        return 1
    forge = forge_on(roles, host) or {}
    user = "x-access-token" if forge.get("kind") == "github" else "oauth2"
    sys.stdout.write(f"username={user}\npassword={tok.value}\n")  # type: ignore[union-attr]
    _note(f"git credential for {host} as {who}")
    return 0


def credential_request(request: str) -> dict[str, str]:
    """A git credential request as git reads it (#621): lines end at ``\n`` only, ``key=value``.
    ``str.splitlines`` also breaks at ``\r`` and other separators, so a value holding one would
    be two fields here and one field to git, and the two could disagree about host or path. A
    request with a control character in any line is refused, not read."""
    req: dict[str, str] = {}
    for line in request.split("\n"):
        if any(ord(c) < 0x20 or ord(c) == 0x7F or c in "\x85\u2028\u2029" for c in line):
            raise Refused("a control character in the credential request")
        k, sep, v = line.partition("=")
        if sep:
            req[k] = v
    return req


def run_helper(cfg: dict[str, Any], roles: dict[str, Any], args: list[str], env: dict[str, str]) -> int:
    """``git-credential-ee get``: ``username`` and ``password`` for the calling
    role on the requested host; nothing for an unknown host or a refused role, so
    git fails instead of using another account. ``store``/``erase`` do nothing,
    except for an agent's requests the owner's helpers answer.
    ``git-credential-ee ssh-guard ...`` is the agent's SSH command."""
    if args and args[0] == "ssh-guard":
        return run_ssh_guard(cfg, roles, args[1:], env)
    if not args or args[0] not in ("get", "store", "erase"):
        return 0
    raw = getattr(sys.stdin, "buffer", None)
    # Bytes, not text: a text stdin turns a lone ``\r`` into a line break before it is read (#621).
    data = raw.read(MAX_HELPER_INPUT) if raw is not None else sys.stdin.read(MAX_HELPER_INPUT).encode()
    try:
        request = data.decode("utf-8")
        req = credential_request(request)
    except (UnicodeDecodeError, Refused) as exc:
        _note(f"git credential refused: {exc if isinstance(exc, Refused) else 'the request is not UTF-8'}")
        return 1
    picked = pick_role(os.getcwd(), cfg, env)
    if persons_terminal(cfg, env, picked):
        picked = None  # #435: as from the person's own terminal
    if picked is not None and picked[0] == AGENT and not _empty(roles):
        return run_agent_helper(cfg, roles, args[0], req, request, env)
    if args[0] != "get":
        return 0
    try:
        # A request for a forge's local sign-in proxy (ee_via) is a request for that
        # forge: matched on the full address, port included, never on the bare host.
        behind = _via_host(roles, req.get("protocol", ""), req.get("host", ""))
    except Refused as exc:
        _note(f"git credential refused: {exc}")
        return 1
    host = behind or req.get("host", "").split(":")[0].lower()
    forge = forge_on(roles, host)
    if forge is None or (not behind and req.get("protocol") != "https"):
        return 0
    if not behind and _via(roles, host):
        return 0  # this forge is reached through its proxy only: nothing for its https address
    if forge.get("git_ssh") is not None:
        return 0  # this forge's git goes over SSH (ee_git_ssh): no role's token ever goes to git
    try:
        who, tok = credential(roles, cfg["roles_file"], host, picked)
    except Refused as exc:
        _note(f"git credential for {host} refused: {exc}")
        return 1
    if tok is None:
        return 0
    user = "x-access-token" if forge.get("kind") == "github" else "oauth2"
    sys.stdout.write(f"username={user}\npassword={tok.value}\n")
    _note(f"git credential for {host} as {who}")
    return 0


# OpenSSH options that take a value (``ssh(1)``).
_SSH_VALUE_OPTS = set("BbcDEeFIiJLlmOoPpQRSWw")
_SSH_REPO = re.compile(r"\bgit[ -](?:upload-pack|receive-pack|upload-archive)\s+'?\"?([^'\"]+)")


def _ssh_dest(args: list[str]) -> tuple[str, list[str]]:
    """The destination of an ``ssh`` command line and the remote command after it."""
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--":
            i += 1
            break
        if a.startswith("-") and len(a) > 1:
            if a[-1] in _SSH_VALUE_OPTS and len(a) == 2:
                i += 2
            else:
                i += 1
            continue
        break
    return (args[i] if i < len(args) else ""), args[i + 1:]


def _ssh_hostname(dest: str, env: dict[str, str]) -> str:
    """The host ``ssh`` would connect to for *dest*: an alias from ``~/.ssh/config``
    resolved with ``ssh -G`` (the ``hostname`` line)."""
    name = dest.rsplit("@", 1)[-1]
    ssh = shutil.which("ssh", path="/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin")
    if ssh:
        try:
            # ssh reads the passwd home's config, not $HOME's; name the file so the
            # guard and git's ssh agree when they differ.
            conf = os.path.expanduser("~/.ssh/config")
            # `--` before the name so a host that starts with `-` is read as a name, not an option (#634).
            argv = [ssh, *(["-F", conf] if os.path.isfile(conf) else []), "-G", "--", name]
            out = subprocess.run(argv, capture_output=True, text=True, timeout=5, check=False, env=env)
            for line in out.stdout.splitlines():
                key, _, val = line.partition(" ")
                if key == "hostname" and val:
                    return norm_host(val)
        except (OSError, subprocess.TimeoutExpired):
            pass
    return norm_host(name)


def run_ssh_guard(cfg: dict[str, Any], roles: dict[str, Any], args: list[str], env: dict[str, str]) -> int:
    """An agent's SSH, from git's ``core.sshCommand``. SSH to a forge host runs only
    when the remote command names a repository that is identified and not bound;
    a bound or unreadable one is refused (use the HTTPS URL, which serves the
    caller's credential). A person's chat gets no guard: it is the person's own terminal (#435). Other hosts: the owner's SSH command as is.

    shortcut: an IP address or a second name of the forge host is not mapped to
    the forge (only ``ssh -G`` aliases are); see Limits.

    A forge that takes git over SSH only (``git_ssh``, ee_git_ssh): an agent may
    read a bound repository there (never write to it), and a crew or a step,
    which otherwise has no SSH at all, reaches its own projects there and
    nothing else, with an ssh that never waits for a person."""
    dest, command = _ssh_dest(args)
    host = _ssh_hostname(dest, env) if dest else ""
    host = _SSH_HOSTS.get(host, host)
    forge = forge_on(roles, host) if host else None
    ssh = _sshs(roles).get(host) if forge is not None else None
    over_ssh = bool(ssh)
    m = _SSH_REPO.search(" ".join(command))
    # For such a forge the remote command must be exactly one git service on one repository,
    # and ssh is started for the stored user, host and port, never for the caller's.
    exact = _SSH_GIT.match(" ".join(command)) if over_ssh else None
    picked = pick_role(os.getcwd(), cfg, env)
    if never_owner(roles, picked):
        if exact is None or norm_path(exact.group(2)) not in _own_projects(roles, picked, host):  # type: ignore[arg-type]
            _note(f"ssh to {host or dest} refused for {picked[0]}: not a repository it works on")  # type: ignore[index]
            return 1
        os.execve("/bin/sh", ["/bin/sh", "-c", f'{ee_git_ssh.SSH_COMMAND} "$@"', "ssh", *_ssh_argv(ssh, command)], env)  # type: ignore[arg-type]
    if host and (forge is not None or roles.get("broken")):
        repos = [(host, norm_path(m.group(1)))] if m and norm_path(m.group(1)) else None
        reads = exact is not None and exact.group(1) != "receive-pack"  # the service, not a word of the path
        if scope_agent(roles, host, repos) is not None:
            if not reads:
                _note(f"ssh to {host} refused for an agent: the repository is bound or unknown; use its https:// URL")
                return 1
            args = _ssh_argv(ssh, command)  # type: ignore[arg-type]
    orig = env.pop(SSH_ORIG_VAR, "") or _git_out(cfg, os.getcwd(), _owner_env(cfg, env), "config", "core.sshCommand")
    if not orig or HELPER in orig:  # never this guard again
        orig = "ssh"
    if over_ssh:
        # The person's own ssh command, but one that never waits for a person, as the app's own.
        orig += ee_git_ssh.SSH_COMMAND.removeprefix("ssh")
    os.execve("/bin/sh", ["/bin/sh", "-c", f'{orig} "$@"', "ssh", *args], _owner_env(cfg, env))
    return 1


def run_forge_cli(tool: str, cfg: dict[str, Any], roles: dict[str, Any], args: list[str], env: dict[str, str]) -> None:
    cwd = os.getcwd()
    picked = pick_role(cwd, cfg, env)
    # A glab call that names its host itself (-R host/..., a URL) is for that host.
    host = GITHUB_HOST if tool == "gh" else (_glab_target_host(args) or glab_host(env, cwd, cfg, roles))
    if persons_terminal(cfg, env, picked):
        # #435: a person's chat is the person's own terminal; the shim only says so in the log.
        _note(f"{tool} on {host or 'its default host'} as {PERSON_SIGN_IN}")
        picked = None
    if tool == "glab" and host in _PROXY_ALIASES and picked is not None:
        raise Refused(f"this call names {host}, another spelling of a forge's local sign-in proxy; "
                      "name the forge's own host instead")
    if picked is not None and picked[0] == AGENT:
        for v in AGENT_STRIP_VARS:
            env.pop(v, None)
        repos = cli_repos(tool, args, host, cfg, cwd, env, roles) if host else None
        if host and person_chat(env, roles):
            # #379: a chat the session map does not name is refused where it would act as the
            # person (a person's chat never gets here, #435: :func:`persons_terminal`).
            picked = scope_chat(cfg, env, roles, host, repos)
        else:
            # Automation unless the call is positively on an unbound repository.
            picked = scope_agent(roles, host, repos) if host else None
    agent_automation = (picked is not None and is_agent(env) and not _empty(roles)
                        and picked[0] in (AGENT, identity.AUTOMATION))
    if agent_automation:
        # T21: automation only reads and writes issues, labels and comments for an agent.
        # T21b: api writes only on the repositories bound on this host (the call's
        # own binding when the shim identified one).
        bound = roles.get("bindings") or {}
        ids = [picked[1]] if picked[1] in bound else [
            b for b, v in bound.items() if norm_host((forge_on_id(roles, v) or {}).get("host") or "") == norm_host(host)]
        why, labels = agent_forge_check(tool, args, {norm_path(str(bound[b].get("project") or "")) for b in ids})
        if why:
            allowed, design_why = _design_write(cwd, tool, args, picked, roles, host)
            why = None if allowed else (design_why or why)
        if why:
            raise _design_refusal(cwd, tool, args) or automation_refusal(cfg, why)
        hit = meaning_label(labels, set())
        if hit:
            raise automation_refusal(cfg, _label_why(tool, hit))
    if tool == "glab":
        # No usage_data call with the token after each glab call (#26), the owner's own included.
        env["GLAB_SEND_TELEMETRY"] = "false"
    if not host:
        if never_owner(roles, picked) or (picked is not None and roles.get("broken")):
            raise Refused(f"cannot tell which GitLab host this call is for; set GITLAB_HOST (role {picked[0]})")
        _exec(cfg["real"].get(tool), tool, args, env)  # as without EE, under the owner's login
    who, tok = credential(roles, cfg["roles_file"], host, picked)
    if tok is not None:
        home = ee_creds.ee_home()
        if tool == "glab":
            # GITLAB_TOKEN has no host binding: a call aimed at another host must
            # not carry this host's token.
            other = _glab_target_host(args)
            if other and other != norm_host(host):
                raise Refused(f"this call goes to {other}, but the role's token is for {host}")
            for v in _GLAB_TOKEN_VARS:
                env.pop(v, None)
            env.update(GITLAB_TOKEN=tok.value, GITLAB_HOST=norm_host(host), GLAB_CONFIG_DIR=str(home / "glab"))
            via = _via(roles, host)
            if via:
                # A GitLab behind single sign-on: the API address is the forge's own
                # local sign-in proxy, from the store, never what the caller set.
                parts = urlsplit(via)
                env.update(GITLAB_API_HOST=parts.netloc, API_PROTOCOL=parts.scheme)
                _sign_in_check(via, host)
        else:
            for v in _GH_TOKEN_VARS:
                env.pop(v, None)
            env.update(GH_TOKEN=tok.value, GH_HOST=GITHUB_HOST, GH_CONFIG_DIR=str(home / "gh"))
        if agent_automation and labels:
            # The binding's own tier labels: from factory.yml, as the call's account reads it.
            bindings = roles.get("bindings") or {}
            ids = [picked[1]] if picked[1] in bindings else [
                b for b, v in bindings.items() if norm_host((forge_on_id(roles, v) or {}).get("host") or "") == norm_host(host)]
            for bid in ids:
                tiers = _factory_tiers(tool, cfg, env, str(bindings[bid].get("project") or ""))
                if tiers is None:
                    raise automation_refusal(cfg, f"`{tool}` setting labels while {bid}'s factory.yml tiers are unreadable")
                hit = meaning_label(labels, tiers)
                if hit:
                    raise automation_refusal(cfg, _label_why(tool, hit))
        _note(f"{tool} on {host} as {who}")
        if tool == "glab" and picked is not None and is_crew_or_step(picked[0]) and args[:1] == ["api"]:
            _upload(roles, picked, norm_host(host), via, tok.value, args[1:])
    _exec(cfg["real"].get(tool), tool, args, env)


def _upload(roles: dict[str, Any], picked: tuple[str, str | None], host: str, via: str | None,
            token: str, args: list[str]) -> None:
    """A crew's or a step's ``glab api`` to a project's ``uploads``: the shim sends
    the picture itself as multipart, which glab cannot (``ee_shim_upload``, #45),
    and exits with glab's code. Any other ``api`` call returns and goes to glab."""
    method, endpoint, fields, _unknown, _query = _api_parse(args)
    path = _api_path(endpoint)
    if (method or ("POST" if fields else "GET")).upper() != "POST" or not re.fullmatch(r"projects/[^/]+/uploads", path):
        return  # listing a project's uploads (GET) is glab's as before
    from . import ee_shim_upload as up

    try:
        _m, endpoint, file = up.parse(args)
        if "?" in endpoint or "#" in endpoint:
            raise up.UploadRefused(f"an upload with a query string; {up.USAGE}")
        project = norm_path(up.project_of(path))
        if project not in _own_projects(roles, picked, host):
            raise up.UploadRefused(f"{project[:80] or 'that project'} is not a repository this role works on "
                                   "(name it by its path, e.g. projects/group%2Fproject)")
        code = up.send(host=host, via=via, token=token, project=project, path=file)
    except up.UploadRefused as exc:
        raise Refused(str(exc)) from None
    sys.exit(code)


def forge_on_id(roles: dict[str, Any], binding: dict[str, Any]) -> dict[str, Any] | None:
    return (roles.get("forges") or {}).get(binding.get("forge"))


def _label_why(tool: str, label: str) -> str:
    shown = label if label == "*" else repr(label[:60])
    return (f"`{tool}` setting or removing the label {shown} (tier and crew labels are set by a crew, the "
            "triager or a person, never by automation)")


def _glab_target_host(args: list[str]) -> str:
    """The first host a glab call names itself: ``--hostname H``; ``-R/--repo`` as a
    URL or ``host/group/project``; any argument that is a URL (``https://h/...``,
    ``ssh://...``, ``git@h:...``), such as ``glab repo view <url>``.

    shortcut: a bare ``host/group/project`` positional argument is not read and
    gets the resolved host's token.
    """
    for i, a in enumerate(args):
        name, eq, val = a.partition("=")
        if name in ("--hostname", "-R", "--repo"):
            if not eq:
                val = args[i + 1] if i + 1 < len(args) else ""
        elif a.startswith("-R") and len(a) > 2:
            name, val = "-R", a[2:]
        elif _is_url(a):
            name, val = "url", a
        else:
            continue
        # Another spelling of a proxy's port (localhost, the other address family) is
        # not the forge here: glab would send the role's token to the address as
        # written. It is returned as it is, so it never equals a forge host.
        where = (urlsplit(val).netloc.rsplit("@", 1)[-1] if "://" in val else val.split("/", 1)[0]).lower()
        if where in _PROXY_ALIASES:
            return where
        if name == "--hostname":
            return norm_host(urlsplit(val).hostname or "") if "://" in val else norm_host(val)
        found = parse_repo(val)
        if found and (name == "url" or _is_url(val) or "." in found[0]):
            return found[0]
    return ""


CREW_CLI_USAGE = (
    "usage: ee-crew read                       read your ledger\n"
    "       ee-crew record '<json>'            record work (PUT /crew/work); or the JSON on stdin\n"
    "       ee-crew investigation '<json>'     record an investigation (PUT /investigation)\n"
    "       ee-crew picture <mr> --state <s> --caption <c> <picture>...\n"
    "                                          attach screenshots to your merge request\n"
    "Run it from your crew's folder: the folder says which crew you are.\n"
    "Outside a crew's folder only `ee-crew investigation` works: an Investigate chat stores the\n"
    "findings of its own issue with the ticket its prompt gave it."
)


NOT_A_CREW = "this folder is not a crew's; run ee-crew from your crew's session folder or its worktree"


def _crew_picture(cfg: dict[str, Any], args: list[str], env: dict[str, str]) -> int:
    """``ee-crew picture <merge request> --state <s> --caption <c> <picture>...`` (#323, #500): a crew attaches its
    screenshots to its merge request. The core's data-egress gate refuses every
    ``-F field=@file`` on a command line, so the crew names the file and this reads it.

    The crew is the one whose folder the call runs in; the project is its own binding's
    (with two bindings, the one the worktree's ``origin`` names); the token is the crew's.
    Each picture is checked as for an upload (``ee_shim_upload``) before anything is sent.
    GitLab: an upload of the project. GitHub, which has no upload API (#541): a file on the
    repository's ``factory/pictures`` branch (``ee_shim_upload.attach_github``)."""
    from . import ee_shim_upload as up

    picked = pick_role(os.getcwd(), cfg, env)
    if not picked or not picked[0].startswith("crew:"):
        raise Refused(NOT_A_CREW)
    try:
        number, paths = up.parse_picture(args)
        for p, _state, _caption in paths:  # every picture is checked before anything goes to the network
            up.read_picture(p)
    except up.UploadRefused as exc:
        raise Refused(str(exc)) from None
    roles = ee_creds.load_roles(Path(cfg["roles_file"]))
    crew = picked[0][len("crew:"):]
    mine = [(bid, b) for bid, b in sorted((roles.get("bindings") or {}).items())
            if crew in ((b or {}).get("crews") or {})
            and (forge_on_id(roles, b) or {}).get("kind") in ("gitlab", "github")]
    if len(mine) > 1:
        origin = _git_out(cfg, os.getcwd(), env, "remote", "get-url", "origin")
        named = parse_repo(origin) if origin else None
        by_origin = [(bid, b) for bid, b in mine if named and bid == binding_of(roles, *named)]
        # No worktree origin to decide by: the GitLab binding, as before GitHub took pictures (#541).
        mine = by_origin or ([] if named else
                             [(bid, b) for bid, b in mine if (forge_on_id(roles, b) or {}).get("kind") == "gitlab"])
    if len(mine) != 1:
        raise Refused("cannot tell which repository this crew's merge request is in: run ee-crew picture "
                      "from the crew's worktree of that repository")
    bid, binding = mine[0]
    forge = forge_on_id(roles, binding) or {}
    host = norm_host(str(forge.get("host") or ""))
    who, tok = credential(roles, cfg["roles_file"], host, (picked[0], bid))
    if tok is None:
        raise Refused(f"the crew has no account on {host}")
    if forge.get("kind") == "github":
        owner, _, repo = str(binding.get("project") or "").partition("/")
        _note(f"ee-crew picture on {host} as {who}")
        try:
            return up.attach_github(host=host, token=tok.value, owner=owner, repo=repo, number=number,
                                    login=_recorded_login(cfg, roles, host, (picked[0], bid)), paths=paths)
        except up.UploadRefused as exc:
            raise Refused(str(exc)) from None
    via = _via(roles, host)
    if via:
        _sign_in_check(via, host)
    _note(f"ee-crew picture on {host} as {who}")
    try:
        return up.attach(host=host, via=via, token=tok.value, project=norm_path(str(binding.get("project") or "")),
                         number=number, paths=paths)
    except up.UploadRefused as exc:
        raise Refused(str(exc)) from None


def _recorded_login(cfg: dict[str, Any], roles: dict[str, Any], host: str,
                    picked: tuple[str, str | None]) -> str | None:
    """The login the access check recorded for this role's credential (``ee_account_record``,
    next to the roles file), or ``None``: a GitHub App's token cannot say whose it is (#541)."""
    from . import ee_account_record

    try:
        _who, ref = credential_ref(roles, host, picked)
        doc = json.loads(Path(cfg["roles_file"]).with_name(ee_account_record.FILE).read_text(encoding="utf-8"))
        login = (((doc.get("refs") or {}).get(ref) or {}).get("check") or {}).get("login")
    except (OSError, ValueError, AttributeError, Refused):
        return None
    return str(login) if isinstance(login, str) and login else None


def run_crew_cli(cfg: dict[str, Any], args: list[str], env: dict[str, str]) -> int:
    """``ee-crew``: a crew's ledger calls on a core without app agent routes
    (``ee_crew_inbox``). The crew is the one whose folder the call runs in
    (:func:`pick_role`), never one an argument names."""
    from . import ee_crew_inbox

    if args[:1] == ["picture"]:
        return _crew_picture(cfg, args[1:], env)
    if not args or args[0] not in ee_crew_inbox.COMMANDS or len(args) > 2:
        print(CREW_CLI_USAGE, file=sys.stderr)
        return 2
    method, path = ee_crew_inbox.COMMANDS[args[0]]
    picked = pick_role(os.getcwd(), cfg, env)
    crew = picked[0][len("crew:"):] if picked and picked[0].startswith("crew:") else None
    body: Any = None
    if method != "GET":
        if crew is None and not (args[0] == "investigation" and (picked is None or picked[0] == AGENT)):
            raise Refused(NOT_A_CREW)
        raw = args[1] if len(args) == 2 else sys.stdin.read(ee_crew_inbox.MAX_REQUEST + 1)
        try:
            body = json.loads(raw) if raw.strip() else {}
        except ValueError:
            raise Refused("the body is not JSON") from None
        if not isinstance(body, dict):
            raise Refused("the body must be a JSON object")
    elif len(args) == 2:
        print(CREW_CLI_USAGE, file=sys.stderr)
        return 2
    if args[0] == "investigation" and (crew is None or "ticket" in body):
        # An Investigate chat, whatever folder it runs in (a chat opened on a
        # crew's worktree included): the gateway takes the write only with the
        # ticket of the item it names (ee_investigate). A crew's own record has no ticket.
        crew_id = ee_crew_inbox.CHAT
    elif crew is not None:
        crew_id = crew
    else:
        raise Refused(NOT_A_CREW)
    try:
        status_code, answer = ee_crew_inbox.client_call(crew_id, method, path, body)
    except (OSError, ValueError, TimeoutError) as exc:
        raise Refused(str(exc)) from None
    text = json.dumps(answer, ensure_ascii=False)
    if 200 <= status_code < 300:
        print(f"OK {method} {path}\n{text}")
        return 0
    print(f"Error: issue-radar-ee answered {method} {path} with HTTP {status_code}: {text}")
    return 1


def _design_write(cwd: str, tool: str, args: list[str], picked: tuple[str, str | None] | None,
                  roles: dict[str, Any], host: str) -> tuple[bool, str | None]:
    """``(allowed, why)`` for a call the agents' list refused, made in a design
    clone (#44): a new issue or a merge request comment on the design's own
    binding, counted against the hour's cap. ``(False, None)`` outside a design
    clone and for any call that is not of that form, so the caller keeps its own
    answer (and the chat's words for an approval or a merge)."""
    from . import ee_design_cmd

    design = ee_design_cmd.design_of(cwd)
    if design is None or not _automation_writes():
        return False, None
    binding, number = design
    bound = roles.get("bindings") or {}
    if binding not in bound:
        return False, None
    project = norm_path(str(bound[binding].get("project") or ""))
    design_host = norm_host(str((forge_on_id(roles, bound[binding]) or {}).get("host") or ""))
    why, kind = design_forge_check(tool, args, project, picked is not None and picked[1] == binding, host, design_host)
    if kind is None:
        return False, None
    if why is None:
        why = design_count(binding, number, kind, time.time())
    return why is None, why


def _design_refusal(cwd: str, tool: str, args: list[str]) -> Refused | None:
    """In a design clone, the design chat's own words for a push, an approval or a
    merge the shim refuses anyway (``ee_design_cmd.REFUSALS``); ``None`` elsewhere
    and for every other refused call. It changes the wording only: the call is
    refused either way."""
    from . import ee_design_cmd

    if ee_design_cmd.design_of(cwd) is None:
        return None
    text = ee_design_cmd.REFUSALS["push_plain"] if tool == "git" else ee_design_cmd.forge_refusal(tool, args)
    return Refused(text) if text else None


def run_design_cli(cfg: dict[str, Any], args: list[str], env: dict[str, str]) -> int:
    """``ee-design``: the design chat asks the gateway to publish its design
    (``ee_design_cmd``). The design is the one whose clone the call runs in; a
    crew's or a step's folder is never one."""
    from . import ee_design_cmd

    if not args or args[0] not in ee_design_cmd.COMMANDS or len(args) > (2 if args[0] == "propose" else 1):
        print(ee_design_cmd.USAGE, file=sys.stderr)
        return 2
    cwd = os.getcwd()
    picked = pick_role(cwd, cfg, env)
    found = ee_design_cmd.design_of(cwd)
    if found is None or (picked is not None and picked[0] not in (AGENT, identity.AUTOMATION)):
        raise Refused("this folder is not a design's clone; `ee-design` works only in the clone the app made when "
                      "the design was started from the issue's page")
    # A push names nothing: the gateway reads the clone's branch and commit itself.
    doc: dict[str, Any] = {"command": args[0]}
    if args[0] == "propose":
        raw = args[1] if len(args) == 2 else sys.stdin.read(ee_design_cmd.MAX_REQUEST + 1)
        try:
            doc["body"] = json.loads(raw) if raw.strip() else {}
        except ValueError:
            raise Refused("the proposal is not JSON") from None
        if not isinstance(doc["body"], dict):
            raise Refused("the proposal must be a JSON object")
    try:
        status_code, answer = ee_design_cmd.client_call(found[0], found[1], doc)
    except (OSError, ValueError, TimeoutError) as exc:
        raise Refused(str(exc)) from None
    if 200 <= status_code < 300:
        print(f"OK ee-design {args[0]}\n{json.dumps(answer, ensure_ascii=False)}")
        return 0
    answer = answer if isinstance(answer, dict) else {}
    print(f"ee-design {args[0]} refused: {answer.get('error') or status_code}: {answer.get('message') or ''}")
    return 1


def run_owner_cli(cfg: dict[str, Any], roles: dict[str, Any], args: list[str], env: dict[str, str]) -> int:
    """``ee-owner``: ask the owner to create an issue or change labels as herself
    (``ee_owner_cmd``). Never from a crew's or a step's folder: a crew writes as
    its own account, and the owner's queue is not its way around that."""
    from . import ee_owner_cmd as own

    if not args or args[0] in ("-h", "--help", "help"):
        print(own.USAGE, file=sys.stderr)
        return 0 if args else 2
    try:
        doc, repo = own.parse_args(args)
    except own.UsageError as exc:
        print(f"ee-owner: {exc}\n{own.USAGE}", file=sys.stderr)
        return 2
    cwd = os.getcwd()
    picked = pick_role(cwd, cfg, env)
    if picked is not None and picked[0] not in (AGENT, identity.AUTOMATION):
        raise Refused("`ee-owner` is not for a crew's or a step's folder: they write as their own accounts")
    if doc["command"] == "submit":
        host = glab_host(env, cwd, cfg, roles)
        found = parse_repo(repo, host) if repo else parse_repo(_git_out(cfg, cwd, env, "remote", "get-url", "origin"))
        if not found or not binding_of(roles, *found):
            raise Refused("name a repository this gateway works with -R host/group/project (or run it in a clone "
                          "whose origin is one)")
        # #173: who asks, as a hint for the gateway: it tells the chat whose agent
        # process is among these when the owner decides.
        doc.update(host=found[0], path=found[1], cwd=cwd, pids=own.ancestor_pids())
    try:
        status_code, answer = own.client_call(doc)
        if not 200 <= status_code < 300 or not isinstance(answer, dict):
            answer = answer if isinstance(answer, dict) else {}
            print(f"ee-owner refused: {answer.get('error') or status_code}: {answer.get('message') or ''}")
            return 1
        if doc["command"] == "submit":
            print(f"asked the owner ({answer['id']}): {answer.get('summary')}", flush=True)
            # #173: no wait: an agent's shell call is shorter than the owner's
            # decision. The result comes to the asking chat, and `ee-owner status <id>`
            # reads it.
    except (OSError, ValueError, TimeoutError) as exc:
        raise Refused(str(exc)) from None
    print(own.outcome_line(answer))
    return 0 if answer.get("state") == own.DONE else (3 if answer.get("state") in (own.PENDING, own.RUNNING) else 1)


def run_gateway_cli(cfg: dict[str, Any], args: list[str], env: dict[str, str]) -> int:
    """``ee-gateway``: a dashboard chat reads its gateway through the door
    (``ee_door``), and changes it after the person's yes (``propose``, ``run``).
    Never from a crew's or a step's folder; the gateway checks again that a
    dashboard chat asked (``not_a_chat``)."""
    from . import ee_door as door

    if not args or args[0] in ("-h", "--help", "help"):
        print(door.USAGE, file=sys.stderr)
        return 0 if args else 2
    try:
        doc = door.parse_args(args)
    except door.UsageError as exc:
        print(f"ee-gateway: {exc}\n{door.USAGE}", file=sys.stderr)
        return 2
    picked = pick_role(os.getcwd(), cfg, env)
    if picked is not None and picked[0] not in (AGENT, identity.AUTOMATION):
        print(f"ee-gateway {doc['verb']} refused: not_a_chat: the door answers a dashboard chat of this gateway "
              "only, not a crew's or a step's folder")
        return 1
    # Who asks is not sent: the gateway reads this process from the kernel (#285).
    try:
        status_code, answer = door.client_call(doc)
    except (OSError, ValueError, TimeoutError) as exc:
        raise Refused(str(exc)) from None
    return door.print_answer(doc["verb"], status_code, answer)


def main(argv: list[str]) -> int:
    import logging

    # The broker logs (a broken store, an ignored secret dir) would reach stderr of
    # every call through Python's last-resort handler; the shim speaks only in
    # its own [ee] lines.
    logging.getLogger("kirocrew_ee").addHandler(logging.NullHandler())
    logging.getLogger("kirocrew_ee").propagate = False
    tool = Path(argv[0]).name
    d = Path(os.path.abspath(argv[0])).parent
    # The EE home is the one this shim was installed into (<home>/bin), never what
    # the caller's environment says: two gateways of one OS user each have their
    # own, and a crew must not point the shim at the other one (T19).
    os.environ[ee_creds.HOME_ENV] = str(d.parent)
    cfg = _read_config(d)
    try:
        if cfg is None or not isinstance(cfg.get("roles_file"), str):
            raise Refused(f"{d / 'shims.json'} is missing or unreadable; reinstall the shims")
        roles = ee_creds.load_roles(Path(cfg["roles_file"]))
        # #298: what credential verify read about each token lives beside that roles.json.
        identity.SCOPES_FILE = Path(cfg["roles_file"]).with_name("token-scopes.json")
        # A repository named by a forge's local sign-in proxy (ee_via) is that
        # forge's repository, for every check below.
        _PROXIES.clear()
        _PROXIES.update(_proxy_names(roles))
        _PROXY_ALIASES.clear()
        _PROXY_ALIASES.update(set(_PROXIES) - {urlsplit(via).netloc for via in _vias(roles).values()})
        _SSH_HOSTS.clear()
        _SSH_HOSTS.update({norm_host(ee_git_ssh.ssh_host(ssh)): h for h, ssh in _sshs(roles).items()})
        env = dict(os.environ)
        if tool == HELPER:
            return run_helper(cfg, roles, argv[1:], env)
        if tool == CREW_CLI:
            return run_crew_cli(cfg, argv[1:], env)
        if tool == DESIGN_CLI:
            return run_design_cli(cfg, argv[1:], env)
        if tool == OWNER_CLI:
            return run_owner_cli(cfg, roles, argv[1:], env)
        if tool == GATEWAY_CLI:
            return run_gateway_cli(cfg, argv[1:], env)
        if tool == TRACKER:
            from . import ee_tracker

            return ee_tracker.shim_main(cfg, roles, pick_role(os.getcwd(), cfg, env), argv[1:])
        if tool == "git":
            run_git(cfg, roles, argv[1:], env)
        elif tool in ("glab", "gh"):
            run_forge_cli(tool, cfg, roles, argv[1:], env)
        raise Refused(f"unknown shim name {tool!r}")
    except Refused as exc:
        _note(f"{tool} refused: {exc}")
        return 1
