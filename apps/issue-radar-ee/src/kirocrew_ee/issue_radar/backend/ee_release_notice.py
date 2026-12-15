"""EE (#271, step 3 of ``docs/designs/release-and-update.md``, section 6): the notice.

The factory gateway looks at its release channel (``ee_release.check``) at its start, every
3 minutes after, and when the person chooses "Check now" (#602). How often is the gateway's own
value (``GET``/``PUT /release/look``, ``ee-config``'s ``release_look_secs``): one of
``LOOK_CHOICES``, 0 being only at start and on "Check now". The loop reads it each round, so a
new value holds without a restart. After a look that could not read the channel the next one
waits at least ``BACKOFF_SECS`` (30 minutes); "Check now" always looks at once. What the last
look found is the notice on the factory dashboard (``GET /release/notice``):

* ``offered``: a newer version for the core this gateway runs. The notice names the version,
  the note's whole "What changed" (Markdown, #651) and the bundle's sha256. Until step 4 it has no "Update" button:
  it names the bundle's address and the phrase of the upgrade (``skills/kirocrew-factory/upgrade.md``).
* ``other_core``: a newer version built for another Kiro Crew; nothing will change here.
* ``current``: nothing newer. One grey line with the version and "Check now".
* ``unreadable``: one grey line, "Could not read the release channel", the address and the
  reason. No bell.
* ``no_channel``: no channel at all (no setting, no ``CHANNEL``: the first release on GitHub, a
  stand build; #692). One grey line: this install has no update channel, and how to upgrade with
  carrier's install line at the newer tag; "Check now". No bell.
* ``none``: no look yet: nothing.

The bell rings once for each version (``offered`` or ``other_core``), not at every look: the
versions it rang for are kept in ``<app data>/ee-release-notified.json``. "Later" hides the
notice of that version until a newer one or the next start (kept in memory only).

Looking changes nothing on the gateway except the notice: nothing is downloaded or installed,
and Kiro Crew's core is never touched.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from typing import Any

from . import ee_release

logger = logging.getLogger("kirocrew.app.issue-radar")

APP_NAME = "issue-radar-ee"
#: Channel id, as ``app.json``'s ``notifications.channels`` declares it.
CHANNEL = "release"
STATE_FILE = "ee-release-notified.json"
#: #602: how often this gateway looks, the gateway's own value (``GET``/``PUT /release/look``,
#: ``ee-config``'s ``release_look_secs``), kept in ``<app data>/ee-release-look.json``.
LOOK_FILE = "ee-release-look.json"
LOOK_SECS = 180
#: The choices of the settings line; 0 is "only at start and on Check now".
LOOK_CHOICES = (0, 120, 180, 300, 600, 1800, 3600, 6 * 3600)
#: While the channel cannot be read, the looks wait at least this long (#602, item 5).
BACKOFF_SECS = 1800
KEPT_MAX = 50
#: The phrase of the upgrade (``skills/kirocrew-factory/upgrade.md``), said in the own gateway's chat.
PHRASE = "upgrade my factory gateway to <zip>"

_lock = threading.Lock()
_last: dict[str, Any] | None = None
_checked_at: float | None = None
_hidden: str | None = None
_task: asyncio.Task[None] | None = None
_looking: asyncio.Lock | None = None
_changed: asyncio.Event | None = None
_loop_ref: asyncio.AbstractEventLoop | None = None


def _path():
    from .store import app_data_dir

    return app_data_dir(APP_NAME) / STATE_FILE


def _rung() -> list[str]:
    try:
        doc = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rows = doc.get("rung") if isinstance(doc, dict) else None
    return [v for v in rows if isinstance(v, str)] if isinstance(rows, list) else []


def _write_rung(versions: list[str]) -> None:
    from . import ee_creds

    p = _path()
    p.parent.mkdir(parents=True, exist_ok=True)
    ee_creds._write_private(p, json.dumps({"version": 1, "rung": versions[-KEPT_MAX:]}, indent=2) + "\n")


def _look_path():
    from .store import app_data_dir

    return app_data_dir(APP_NAME) / LOOK_FILE


def look_setting() -> int | None:
    """The value a person set (one of LOOK_CHOICES), or ``None`` when none is set or the file
    cannot be read (then the default holds)."""
    try:
        doc = json.loads(_look_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    value = doc.get("every_secs") if isinstance(doc, dict) else None
    return value if type(value) is int and value in LOOK_CHOICES else None


def look_every() -> int:
    """Seconds between two looks; 0 means only at start and on "Check now"."""
    value = look_setting()
    return LOOK_SECS if value is None else value


def set_look_every(value: Any) -> int:
    """Keep *value*, one of LOOK_CHOICES, and wake the loop so it waits by the new value at
    once. Raises ``ValueError`` for any other value."""
    from . import ee_creds

    if type(value) is not int or value not in LOOK_CHOICES:
        raise ValueError("every_secs must be one of " + ", ".join(str(c) for c in LOOK_CHOICES))
    p = _look_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    ee_creds._write_private(p, json.dumps({"version": 1, "every_secs": value}, indent=2) + "\n")
    _wake()
    return value


def look_answer() -> dict[str, Any]:
    """``GET /release/look``: the value, whether a person set it, the default and the choices."""
    return {"every_secs": look_every(), "set": look_setting() is not None, "default": LOOK_SECS,
            "choices": list(LOOK_CHOICES), "backoff_secs": BACKOFF_SECS}


def wait_secs(every: int, state: str) -> int | None:
    """How long after a look the next one comes: ``None`` for never (0, only at start and on
    "Check now"); at least BACKOFF_SECS after a look that could not read the channel."""
    if every <= 0:
        return None
    return max(every, BACKOFF_SECS) if state == "unreadable" else every


def state_of(answer: dict[str, Any] | None) -> str:
    """Which notice *answer* (an ``ee_release.check`` answer) gives."""
    # No look yet: nothing. No channel at all (no setting, no CHANNEL): one grey line that says
    # so and how to upgrade (#692). An address that is not valid has a source (`from`) and an
    # error: the unreadable line says why.
    if answer is None:
        return "none"
    if answer.get("channel") is None and answer.get("from") is None:
        return "no_channel"
    if answer.get("error"):
        return "unreadable"
    if not answer.get("newer"):
        return "current"
    return "offered" if answer.get("core_fits") else "other_core"


def notice() -> dict[str, Any]:
    """``GET /release/notice``: what the last look found, as the dashboard shows it."""
    with _lock:
        answer, checked_at, hidden = _last, _checked_at, _hidden
    state = state_of(answer)
    a = answer or {}
    if state in ("offered", "other_core") and hidden == a.get("newest"):
        state = "later"
    out: dict[str, Any] = {
        "state": state,
        "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(checked_at)) if checked_at else None,
        "installed": a.get("installed"), "version": a.get("newest"), "sha256": a.get("sha256"),
        "kirocrew": a.get("kirocrew"), "core": a.get("core"), "channel": a.get("channel"),
        "bundle_url": a.get("bundle_url"), "changed": a.get("changed"), "note_error": a.get("note_error"),
        # #651: the note went on past its size limit; the release and the project #123 links to.
        "changed_cut": bool(a.get("changed_cut")), "release_url": a.get("release_url"),
        "repository": a.get("repository"),
        "error": a.get("error"), "phrase": PHRASE,
        # A rehearsal is offered only from the setting release_channel; the notice says so (#271).
        "rehearsal": bool(a.get("rehearsal")), "from": a.get("from"),
    }
    # Step 4 (#272): the update after the yes, and how it ended (sections 7 to 9).
    from . import ee_release_update as up

    doc = up.read_request()
    out["update"] = up.result(doc)
    # A finished update speaks only for the version it was for: once the look names another
    # release, the notice of that release is shown again (both reviews of 788a43a4).
    if out["update"] and out["update"]["kind"] != "updating" and \
            out["update"].get("to") != (a.get("newest") or ee_release.installed_version()):
        out["update"] = None
    out["first_gateway"] = up.is_first_gateway()
    if out["update"] and out["update"]["kind"] == "ok":
        # Section 7, item 8 (decision A on #272): one button per repository this gateway serves,
        # which opens the chat of the repository part with its first message.
        out["update"]["finish"] = up.finish_messages(doc or {})
    return out


def _note(answer: dict[str, Any]) -> Any:
    from kiro_crew.notifications.bus import NotificationPayload

    from .app_page import PAGE

    version = answer["newest"]
    kind = "Rehearsal version" if answer.get("rehearsal") else "Version"
    if answer.get("core_fits"):
        title = f"{kind} {version} is out"
        body = f"Issue Radar EE {version} is out for this factory. The notice on the dashboard says how to update."
        if answer.get("rehearsal"):
            body += " It is a rehearsal, offered because the setting release_channel points at a rehearsal channel."
    else:
        title = f"{kind} {version} is out, for another Kiro Crew"
        body = (f"It needs Kiro Crew {answer.get('kirocrew')}; this gateway runs {answer.get('core')}. "
                "Nothing will change here.")
    return NotificationPayload(
        source=f"app:{APP_NAME}", channel=f"{APP_NAME}.{CHANNEL}", title=title[:200], body=body[:1000],
        group_key=f"release:{version}".lower(), url=PAGE,
        meta={"app": APP_NAME, "version": version, "core_fits": bool(answer.get("core_fits"))})


async def _bell(app: Any, answer: dict[str, Any]) -> None:
    """Ring once for this version. A note the bus defers is tried at the next look."""
    from . import needs_you_notify

    if state_of(answer) not in ("offered", "other_core"):
        return
    version = answer["newest"]
    rung = await asyncio.to_thread(_rung)
    if version in rung:
        return
    state = app.get("state") if hasattr(app, "get") else None
    result = await needs_you_notify.push(state, _note(answer), channel=CHANNEL)
    if result != needs_you_notify.DEFERRED:
        await asyncio.to_thread(_write_rung, [*rung, version])


async def look(app: Any) -> dict[str, Any]:
    """One look: read the channel, keep the answer, ring the bell. Never raises."""
    global _last, _checked_at, _hidden, _looking
    if _looking is None:
        _looking = asyncio.Lock()
    async with _looking:
        try:
            answer = await asyncio.to_thread(ee_release.check, None, notice=True)
        except Exception as exc:  # noqa: BLE001 - a look never breaks the gateway
            logger.warning("issue-radar: the release channel look failed", exc_info=True)
            answer = ee_release._answer(error=f"the look failed ({type(exc).__name__})", channel="")
        with _lock:
            # "Later" holds until a look that read the index names another version: a failed
            # look (no version) keeps it.
            if (_hidden is not None and not answer.get("error") and answer.get("newest")
                    and answer["newest"] != _hidden):
                _hidden = None
            _last, _checked_at = answer, _now()
        try:
            await _bell(app, answer)
            await _stopped_bell(app)
        except Exception:  # noqa: BLE001
            logger.warning("issue-radar: the release bell failed", exc_info=True)
    return notice()


async def _stopped_bell(app: Any) -> None:
    """Section 9, item 5: an update that left the gateway stopped rings the bell, once."""
    from kiro_crew.notifications.bus import NotificationPayload

    from . import ee_release_update as up
    from . import needs_you_notify
    from .app_page import PAGE

    doc = await asyncio.to_thread(up.read_request)
    res = up.result(doc)
    if not res or res["kind"] != "stopped":
        return
    key = f"stopped:{doc.get('requested_at')}"
    rung = await asyncio.to_thread(_rung)
    if key in rung:
        return
    note = NotificationPayload(
        source=f"app:{APP_NAME}", channel=f"{APP_NAME}.{CHANNEL}",
        title=f"The update to {res.get('to')} failed and the factory gateway is stopped",
        body=(f"The copy of {res.get('from')} is kept; the next run puts it back first. "
              "The notice on the dashboard says at which step."),
        group_key=key.lower(), url=PAGE, meta={"app": APP_NAME, "version": res.get("to"), "result": "stopped"})
    state = app.get("state") if hasattr(app, "get") else None
    if await needs_you_notify.push(state, note, channel=CHANNEL) != needs_you_notify.DEFERRED:
        await asyncio.to_thread(_write_rung, [*rung, key])


def later() -> dict[str, Any]:
    """``POST /release/later``: hide the notice of the version it shows until the next one."""
    global _hidden
    with _lock:
        if _last and state_of(_last) in ("offered", "other_core"):
            _hidden = _last.get("newest")
    return notice()


def _wake() -> None:
    """Tell the loop the value changed (from any thread): it works out its wait again."""
    loop, event = _loop_ref, _changed
    if loop is None or event is None or loop.is_closed():
        return
    try:
        loop.call_soon_threadsafe(event.set)
    except RuntimeError:  # the loop closed in between
        pass


def _now() -> float:
    return time.time()


async def _wait(due: float | None) -> None:
    """Until *due* seconds have passed (``None``: no end) or the value changes."""
    if _changed is None:
        return
    try:
        await asyncio.wait_for(_changed.wait(), timeout=due)
    except asyncio.TimeoutError:
        pass


def _next_in() -> float | None:
    """Seconds until the next look is due (0 or less: now), or ``None`` for no look until a
    change of the value. Read each round, so a new value holds without a restart (#602)."""
    with _lock:
        answer, checked_at = _last, _checked_at
    wait = wait_secs(look_every(), state_of(answer))
    if wait is None:
        return None
    return (checked_at or 0) + wait - _now()


async def _loop(app: Any) -> None:
    global _changed, _loop_ref
    _changed, _loop_ref = asyncio.Event(), asyncio.get_running_loop()
    try:
        await look(app)
        while True:
            _changed.clear()
            due = await asyncio.to_thread(_next_in)
            if due is not None and due <= 0:
                await look(app)
                continue
            await _wait(due)
    except asyncio.CancelledError:
        pass
    finally:
        _changed = _loop_ref = None


async def start(app: Any = None) -> None:
    global _task
    if _task is None or _task.done():
        _task = asyncio.create_task(_loop(app), name="issue-radar-ee-release-look")


async def stop(_app: Any = None) -> None:
    global _task
    if _task is not None:
        _task.cancel()
        _task = None


async def handle(request: Any) -> Any:
    """``GET /release/notice``, ``POST /release/check`` and ``POST /release/later``: owner only,
    as the setup routes."""
    from aiohttp import web

    from . import ee_setup_routes as setup

    path = request.path.rsplit("/", 1)[-1]
    if path == "look":
        op = "release_look_set" if request.method == "PUT" else "release_look"
    else:
        op = {"notice": "release_notice", "check": "release_check", "later": "release_later"}[path]
    denied = await setup._gate(request, op)
    if denied is not None:
        return denied
    if path == "notice":
        return web.json_response(notice())
    if path == "look":
        # #602: how often this gateway looks for a new release, the gateway's own value.
        if request.method == "PUT":
            try:
                body = await setup._body(request)
                await asyncio.to_thread(set_look_every, body.get("every_secs"))
            except setup.SetupError as exc:
                return setup._err(exc.status, exc.code, exc.message)
            except ValueError as exc:
                return setup._err(400, "bad_request", str(exc))
            except OSError:
                logger.warning("issue-radar: the release look setting could not be written", exc_info=True)
                return setup._err(500, "not_written", "the setting could not be written")
            setup._audit(op, "ok")
        return web.json_response(await asyncio.to_thread(look_answer))
    if path == "check":
        return web.json_response(await look(request.app))
    return web.json_response(later())


def register(app: Any) -> None:
    from . import routes
    from .ee_setup_routes import BASE

    app.router.add_get(f"{BASE}/release/notice", routes._require_enabled(handle))
    app.router.add_post(f"{BASE}/release/check", routes._require_enabled(handle))
    app.router.add_post(f"{BASE}/release/later", routes._require_enabled(handle))
    app.router.add_get(f"{BASE}/release/look", routes._require_enabled(handle))
    app.router.add_put(f"{BASE}/release/look", routes._require_enabled(handle))


def _reset() -> None:
    """For tests: forget the last look and the Later."""
    global _last, _checked_at, _hidden, _looking
    with _lock:
        _last = _checked_at = _hidden = None
    _looking = None
