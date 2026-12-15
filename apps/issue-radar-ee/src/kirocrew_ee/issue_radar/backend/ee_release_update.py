"""EE (#272, step 4 of ``docs/designs/release-and-update.md``, sections 7 to 9): the update
after the person's yes.

"Update" on the notice (``POST /release/update``) is the only thing that starts an update; the
person's yes to the agent of their own gateway is the other way in, the same update (the owner's
rule on #259). Before it nothing is downloaded or run.

1. The gateway writes the request file ``<home>/release-update.json`` (0600, no secret): the
   version, the index it read (bundle, sha256, channel), the time, who asked.
2. It downloads the bundle into ``<home>/updates/<version>-<id>/`` with the channel's login
   (``ee_release.download``) and compares its sha256 with the index. Then it reads the release
   on the code host (``ee_release.check_release``, #643): the tag must name the commit the
   bundle was built from (its ``COMMIT``), and the release page must name the bundle with that
   sha256. Either differs: the file is deleted, the result is ``download``, nothing was changed.
3. It starts the updater (``ee_updater.py``) as a process of its own, outside the gateway's
   process group, and the notice shows "Updating to <version>". The updater runs the checks and
   ``install.sh factory upgrade --home <home>`` (operation B) in the mode of the person's yes
   (``--when-it-suits`` or ``--now``, #340), which stops this gateway.
4. The gateway that runs afterwards reads the request file and ``factory.state.json`` and shows
   how it ended (section 9). It never tries again by itself: "Try again" is the person's.

**The first gateway** is one that merges at least one repository, or holds a merger account of its
own for one while its "Merges here" is off (#568, ``ee_gateway.merges_count``, ``merger_accounts_count``),
or whose role store cannot be read. Its "Update" asks for the person's confirmation
that the factory's added gateways were updated first (section 8). After any gateway's update the
phrase of the repository part is named for each of its repositories, first gateway or not (the
owner's decision on #568): the person says it once, after every gateway is upgraded.
"""
from __future__ import annotations

import asyncio
import calendar
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from . import ee_release

logger = logging.getLogger("kirocrew.app.issue-radar")

REQUEST_FILE = "release-update.json"
UPDATES_DIR = "updates"
UPDATER = Path(__file__).with_name("ee_updater.py")

#: Section 9: what each result of operation B (``factory.state.json``) means on the notice.
UNCHANGED = ("check", "quiet", "called_off", "download", "in_progress")
#: The gateway hands the request to the updater with this state; the updater writes everything
#: after it. A hand-over older than this and with no updater is a start that did not happen.
STARTING_SECS = 120

_task: asyncio.Task[None] | None = None
_lock = threading.Lock()
# The id of the request this process wrote and has not handed to its download task yet. Set under
# ``_lock`` with the request file, so a second yes between the write and the task sees it running;
# a restarted gateway has none, so a request left "downloading" by a dead process reads as stopped.
_reserved: str | None = None


class UpdateError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def home() -> Path:
    """This factory gateway's home (``KIROCREW_HOME``): three folders above the app's data."""
    from .store import APP_NAME, app_data_dir

    return app_data_dir(APP_NAME).parents[2]


def _request_path() -> Path:
    return home() / REQUEST_FILE


def read_request() -> dict[str, Any] | None:
    try:
        doc = json.loads(_request_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) and doc.get("version") == 1 else None


def _write_request(doc: dict[str, Any]) -> None:
    path = _request_path()
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".release-update.")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=2)
        f.write("\n")
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def read_state() -> dict[str, Any] | None:
    """``<home>/factory.state.json``: how the last run of operation B ended."""
    try:
        doc = json.loads((home() / "factory.state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


def is_first_gateway() -> bool:
    """A gateway that merges at least one repository is the first gateway (#568), and so is
    one that holds a merger account of its own for a repository whose "Merges here" is off
    right now: an only gateway with its switches off still updates its repositories (review
    of !611). A role store that cannot be read counts as the first: ask the person, rather
    than skip the confirmation."""
    from . import ee_gateway

    try:
        merges = ee_gateway.merges_count()
        accounts = ee_gateway.merger_accounts_count()
    except Exception:  # noqa: BLE001 - cannot say: ask the person, as for the first
        return True
    return merges is None or merges > 0 or accounts is None or accounts > 0


def _pid_alive(pid: Any) -> bool:
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _age(stamp: Any) -> float:
    try:
        return time.time() - calendar.timegm(time.strptime(str(stamp), "%Y-%m-%dT%H:%M:%SZ"))
    except (TypeError, ValueError, OverflowError):
        return float("inf")


def running(doc: dict[str, Any] | None) -> bool:
    """Whether an update is under way: downloading in this gateway, handed over to an updater that
    has not written yet, or an updater that runs."""
    if not doc or doc.get("state") == "done":
        return False
    if doc.get("state") == "downloading":
        return (_reserved is not None and doc.get("id") == _reserved) or (_task is not None and not _task.done())
    if doc.get("state") == "starting":
        return _age(doc.get("handed_at")) < STARTING_SECS
    return _pid_alive(doc.get("updater_pid"))


def result(doc: dict[str, Any] | None) -> dict[str, Any] | None:
    """Section 9, for the notice: ``{"kind", "to", "from", "result", "step", "lines", ...}`` or
    ``None`` when no update was asked for."""
    if not doc:
        return None
    out: dict[str, Any] = {"to": doc.get("to"), "from": doc.get("from"), "result": doc.get("result"),
                           "lines": doc.get("lines") or [], "requested_at": doc.get("requested_at"),
                           "ended_at": doc.get("ended_at"), "reason": doc.get("reason")}
    if running(doc):
        return {**out, "kind": "updating", "step": doc.get("step") or doc.get("state")}
    gateway = doc.get("gateway")
    if doc.get("state") != "done":
        # Started and no longer running, with no end written: this gateway was restarted by
        # operation B, or the updater died. Only a factory.state.json that this run of operation B
        # wrote (it differs from the one before it) says what happened; before operation B ran,
        # nothing was changed.
        from .ee_updater import digest

        if doc.get("step") != "upgrade":
            return {**out, "kind": "unchanged", "result": "check",
                    "reason": "the update stopped before the upgrade began; nothing was changed"}
        state = read_state() if digest(home() / "factory.state.json") not in (None, doc.get("state_before")) else None
        if not state or not state.get("result"):
            return {**out, "kind": "failed", "result": "start", "step": "start"}
        out["result"], gateway = state.get("result"), state.get("gateway")
    res = out["result"]
    if res == "ok":
        return {**out, "kind": "ok"}
    if res == "resume":
        # The new release runs; only operation B's last step, the Resume, was not taken.
        return {**out, "kind": "resume", "step": res}
    if res in UNCHANGED:
        return {**out, "kind": "unchanged"}
    if gateway == "stopped":
        return {**out, "kind": "stopped", "step": res}
    return {**out, "kind": "failed", "step": res}


#: The second phrase of ``skills/kirocrew-factory/upgrade.md`` (step 6).
FINISH_PHRASE = "finish the upgrade on {repository}"
#: #655: the phrase of the one button that finishes the upgrade on every repository this gateway
#: serves, with one yes. Its button label is "Finish the upgrade on all repositories" (the i18n
#: template ``apps.issueRadarEe.release.finish`` over :data:`FINISH_ALL_LABEL`).
FINISH_ALL_PHRASE = "finish the upgrade on every repository this gateway serves"
FINISH_ALL_LABEL = "all repositories"


def _folder_note(doc: dict[str, Any]) -> str:
    if not doc.get("ee_folder"):
        return ""
    return f"\n\nThe unpacked EE zip of {doc.get('to')}, with `install.sh`, is in `{doc['ee_folder']}`."


def finish_messages(doc: dict[str, Any]) -> list[dict[str, str]]:
    """``[{"repository", "message"}]`` for each repository this gateway serves: the chat's first
    message names the phrase and the folder of the unpacked EE zip, as ``upgrade.md`` step 6 asks.
    Named after every gateway update, whatever its merger rows say (the owner's decision on #568):
    the repository part is never automatic, a person says the phrase once after every gateway of
    the factory is upgraded, and a phrase said twice finds the repository's copy at the release.

    #655: when the gateway serves two or more repositories, one button comes first,
    "Finish the upgrade on all repositories", whose one press is the person's yes for all of them;
    its chat is told to finish the upgrade on every repository this gateway serves. The
    per-repository buttons stay after it. A single repository gets its own button only."""
    from . import ee_creds

    try:
        roles = ee_creds.load_roles()
    except Exception:  # noqa: BLE001 - an unreadable store: no button, the notice still says ok
        return []
    note = _folder_note(doc)
    out = []
    for _bid, binding in sorted((roles.get("bindings") or {}).items()):
        project = str((binding or {}).get("project") or "").strip() if isinstance(binding, dict) else ""
        if not project:
            continue
        out.append({"repository": project, "message": FINISH_PHRASE.format(repository=project) + note})
    if len(out) >= 2:
        out.insert(0, {"repository": FINISH_ALL_LABEL, "message": FINISH_ALL_PHRASE + note})
    return out


#: The two modes of an update (#340): the running crew turns end first, or they are cut at once.
MODES = ("when-it-suits", "now")


def _check_offer(notice: dict[str, Any]) -> None:
    if notice.get("state") not in ("offered", "later"):
        raise UpdateError(409, "not_offered", "no newer release for this Kiro Crew is offered: check again first")
    if not notice.get("bundle_url") or not notice.get("sha256") or not notice.get("version"):
        raise UpdateError(409, "not_offered", "the last look named no bundle and sha256")
    # "later" hides a release for another core as well: the release must be for this core.
    if not notice.get("kirocrew") or notice.get("kirocrew") != notice.get("core"):
        raise UpdateError(409, "not_offered", f"the release is for Kiro Crew {notice.get('kirocrew')}, "
                                              f"this gateway runs {notice.get('core')}")


def start(body: dict[str, Any], who: str) -> dict[str, Any]:
    """``POST /release/update``: the person's yes. Writes the request file; the download and the
    updater follow in the background (:func:`kick`)."""
    with _lock:  # one yes at a time: the check and the request file go together
        return _start(body, who)


def _start(body: dict[str, Any], who: str) -> dict[str, Any]:
    import secrets

    global _reserved

    from . import ee_release_notice

    notice = ee_release_notice.notice()
    _check_offer(notice)
    doc = read_request()
    if running(doc):
        raise UpdateError(409, "update_running", f"an update to {doc.get('to')} is under way")
    mode = body.get("mode")
    if mode not in MODES:
        raise UpdateError(400, "mode_required", "say how the factory stops for the update: mode "
                                                "\"when-it-suits\" (the running crew turns end first) or \"now\" "
                                                "(they are cut at once)")
    first = is_first_gateway()
    if first and body.get("added_gateways_done") is not True:
        raise UpdateError(409, "confirm_added_gateways",
                          "this is the factory's first gateway: update its added gateways first, then confirm")
    version = notice["version"]
    rid = secrets.token_hex(6)
    folder = home() / UPDATES_DIR / f"{version}-{rid}"  # one folder per request, never shared
    folder.mkdir(parents=True, mode=0o700)
    bundle = notice["bundle_url"].rsplit("/", 1)[-1]
    doc = {"version": 1, "id": rid, "to": version, "from": notice.get("installed"), "sha256": notice["sha256"],
           "bundle": bundle, "channel": notice.get("channel"), "home": str(home()), "folder": str(folder),
           "first_gateway": first, "mode": mode, "requested_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "requested_by": who[:120], "state": "downloading", "result": None, "lines": []}
    _write_request(doc)
    _reserved = rid  # running() from here on, before kick() creates the task
    return doc


def _release(rid: Any) -> None:
    global _reserved
    with _lock:
        if _reserved == rid:
            _reserved = None


async def kick(doc: dict[str, Any]) -> None:
    """Download and check the bundle here, then start the updater. Never raises."""
    global _task

    async def go() -> None:
        dest = Path(doc["folder"]) / doc["bundle"]
        why = await asyncio.to_thread(ee_release.download, doc["to"], doc["bundle"], doc["sha256"], dest)
        if why is None:
            # #643: the index and the sums come from the channel alone; the release's tag and page
            # on the code host say which commit and bundle it is. Nothing of the bundle has run yet.
            try:
                why = await asyncio.to_thread(ee_release.check_release, doc["to"], doc["bundle"], doc["sha256"], dest)
            except Exception as exc:  # noqa: BLE001 - review of !675: any failure of the check refuses
                why = f"the bundle could not be checked against its release ({type(exc).__name__}); the update is refused"
        if why is not None:
            doc.update(state="done", result="download", reason=why, lines=[why],
                       ended_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
            await asyncio.to_thread(_write_request, doc)
            shutil.rmtree(doc["folder"], ignore_errors=True)
            return
        # The hand-over: after this write the updater is the request file's only writer.
        doc.update(state="starting", handed_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        await asyncio.to_thread(_write_request, doc)
        try:
            await asyncio.to_thread(spawn_updater, _request_path())
        except (OSError, subprocess.SubprocessError) as exc:
            # No updater started, so this gateway is still the only writer: nothing was changed.
            why = f"the updater could not be started: {exc}"[:300]
            doc.update(state="done", result="check", reason=why, lines=[why],
                       ended_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
            await asyncio.to_thread(_write_request, doc)

    async def held() -> None:
        try:
            await go()
        finally:
            _release(doc.get("id"))

    _task = asyncio.create_task(_guard(held()), name="issue-radar-ee-release-update")


async def _guard(coro: Any) -> None:
    try:
        await coro
    except Exception:  # noqa: BLE001
        logger.warning("issue-radar: the release update could not start", exc_info=True)


def _updater_python() -> str:
    """The base interpreter, never the venv's: operation B's stop waits for every process that runs
    an executable of the venv with this home in its environment (``fy_processes`` in
    ``install.sh``), and the updater must not be one. ``-I``: the updater uses the standard
    library only."""
    venvs = {Path(sys.prefix), Path(sys.prefix).resolve()}
    for cand in (getattr(sys, "_base_executable", None), shutil.which("python3")):
        if cand and Path(cand).is_absolute() and not any(Path(cand).is_relative_to(v) for v in venvs):
            return str(cand)
    return sys.executable


def _updater_env() -> dict[str, str]:
    """The gateway's environment without ``KIROCREW_HOME``: the updater gets its home from the
    request file, and the stop's scan selects by that variable."""
    return {k: v for k, v in os.environ.items() if k != "KIROCREW_HOME"}


def _systemd_service() -> bool:
    """Whether this gateway runs as a systemd unit (``install.sh factory`` on Linux). Stopping a
    unit ends every process of its control group, a new session included."""
    try:
        groups = Path("/proc/self/cgroup").read_text(encoding="utf-8")
    except OSError:
        return False
    return any(line.rsplit("/", 1)[-1].endswith(".service") for line in groups.splitlines())


def updater_command(request: Path, rid: str, log: Path) -> list[str] | None:
    """The ``systemd-run`` command that starts the updater as a transient unit of its own, outside
    the gateway's control group, or ``None`` when the gateway is not a systemd unit (launchd and a
    gateway run by hand end the job's process group only, which a new session leaves). Only
    variable names go on its command line (``-E NAME`` copies the value), never a value."""
    if not _systemd_service():
        return None
    run = shutil.which("systemd-run")
    if not run:
        raise OSError("this gateway runs as a systemd unit and systemd-run is not found")
    cmd = [run, "--user", "--quiet", "--collect", f"--unit=issue-radar-ee-updater-{rid}",
           "-p", f"WorkingDirectory={request.parent}",
           "-p", f"StandardOutput=append:{log}", "-p", f"StandardError=append:{log}"]
    for name in sorted(_updater_env()):
        if name.replace("_", "").isalnum():
            cmd.append(f"--setenv={name}")
    return [*cmd, _updater_python(), "-I", str(UPDATER), str(request)]


def spawn_updater(request: Path) -> int:
    """The updater, outside what stops when operation B stops this gateway: a transient systemd
    unit of its own under systemd, else a session of its own (outside the gateway's process
    group). Its output goes to a log next to the bundle. The pid, or 0 under systemd (the updater
    writes its own pid to the request file)."""
    doc = json.loads(request.read_text())
    log = Path(doc["folder"]) / "updater.log"
    cmd = updater_command(request, str(doc.get("id") or "x"), log)
    if cmd is not None:
        subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                       env=_updater_env(), timeout=60, check=True)
        return 0
    out = open(log, "ab")  # noqa: SIM115
    try:
        proc = subprocess.Popen([_updater_python(), "-I", str(UPDATER), str(request)], stdin=subprocess.DEVNULL,
                                stdout=out, stderr=subprocess.STDOUT, start_new_session=True, close_fds=True,
                                cwd=str(request.parent), env=_updater_env())
    finally:
        out.close()
    return proc.pid


async def handle(request: Any) -> Any:
    """``POST /release/update``: owner only, as the setup routes; one audit line."""
    from aiohttp import web

    from . import ee_release_notice
    from . import ee_setup_routes as setup

    denied = await setup._gate(request, "release_update")
    if denied is not None:
        return denied
    try:
        body = await setup._body(request)
        who = "dashboard"
        user = request.get("user")
        if isinstance(user, str) and user:
            who = f"{user} via dashboard"
        doc = await asyncio.to_thread(start, body, who)
        await kick(doc)
    except setup.SetupError as exc:
        return setup._err(exc.status, exc.code, exc.message)
    except UpdateError as exc:
        setup._audit("release_update", "denied", error=exc.code)
        return setup._err(exc.status, exc.code, exc.message)
    setup._audit("release_update", "success")
    return web.json_response(ee_release_notice.notice())


def register(app: Any) -> None:
    from . import routes
    from .ee_setup_routes import BASE

    app.router.add_post(f"{BASE}/release/update", routes._require_enabled(handle))
