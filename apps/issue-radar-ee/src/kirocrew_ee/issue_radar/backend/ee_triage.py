"""Agent triager (#26, design v0.1 task T17; ``docs/modules/triage.md``).

A triage crew is a crew of a binding whose operator prompt is a file of the
repository, read at the head of the default branch at every wake. Its forge
account is the binding's ``triager`` credential: reconcile maps the crew's id to
that reference in ``roles.json`` (``ee_config``), so the shims and the app act for
it as for any crew and never fall back to another role.

``<app data>/triage-crews.json`` (``{"version": 1, "crews": {<crew id>:
{"binding": <id>, "prompt_file": <path>}}}``) is written only by reconcile.
:func:`extra_prompt` is the hook ``crew_runtime_prompt.build_snapshot`` calls.

The file's text is repository data that becomes the crew's instructions by
design, so it is taken only from the verified default-branch commit
(``ee_steps.read_default_branch_file``) and capped at :data:`MAX_PROMPT_BYTES`.
When it cannot be read the turn is told to do nothing. A failure the next wake may
not have (:data:`TRANSIENT`) leaves it at that; any other (the file, the checkout,
the credential) also pauses the crew with the reason, which the crew page shows,
and a person resumes it after the fix.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from pathlib import Path
from typing import Any

from . import ee_creds, ee_steps, identity

logger = logging.getLogger("kirocrew.app.issue-radar.triage")

MAX_PROMPT_BYTES = 32 * 1024
PAUSE_PREFIX = "triage prompt not read: "
#: The crew record's own extra prompt. Reconcile writes it; a turn sees it only
#: when the triage store cannot be read, and then the crew does nothing.
RECORD_PROMPT = (
    "This is a triage crew: its instructions are a file on the repository's default "
    "branch. If you can read this text, they were not loaded: do nothing in this turn "
    "(no forge call, no label, no comment) and end it."
)
#: Put before the prompt file's text (T22). Two gateways may run the same triage
#: crew when the second one's triager was not switched off; this makes that harmless.
TWO_GATEWAYS = (
    "Another gateway may run this triage crew on the same repository. Right before "
    "you label an issue or comment on it, read its labels and comments again, and "
    "leave it alone when it already has a tier label or a triage comment (one with the "
    "marker your instructions name, such as `<!-- factory-triage -->`), whoever wrote it. "
    "One exception: an issue that still carries `factory::for_triage` (a person asked for "
    "a new triage) is not left alone for a tier label or a triage comment older than that "
    "label; leave it alone only when a triage comment newer than the label is there."
)
NOT_READ = (
    "Your triage instructions could not be read from the default branch, and this "
    "crew is being paused. Do nothing in this turn (no forge call, no label, no "
    "comment) and end it."
)
NOT_READ_NOW = (
    "Your triage instructions could not be read from the default branch this time. "
    "Do nothing in this turn (no forge call, no label, no comment) and end it."
)
#: Failures the next wake may not have (the forge or the network, the triager step
#: running): the turn does nothing and the crew is not paused.
#: ``sign_in_required``: the person's sign-in has expired (``ee_via``, ``ee_git_ssh``), which
#: happens daily and ends when they sign in again; a crew must not stay paused after that.
TRANSIENT = frozenset({"busy", "forge_error", "git_failed", "head_moved", "internal", "sign_in_required"})
#: #540: a read that meets the triager's checkout in use or in the making (a crew's first turn
#: right after the binding, while the step clones) waits for it up to this long, asking again
#: every :data:`READ_RETRY_SECS`, in place of skipping the turn.
READ_WAIT_SECS = 120
READ_RETRY_SECS = 5
WAIT_FOR = frozenset({"busy", "git_failed"})
#: #540: what each transient failure means, in plain words, for the crew to repeat.
REASONS = {
    "busy": "the gateway's copy of the repository was in use or still being made for two minutes",
    "git_failed": "git could not bring the gateway's copy of the repository up to date",
    "forge_error": "the code host did not answer",
    "head_moved": "the default branch moved while it was being read",
    "sign_in_required": "the sign-in to the code host has expired; a person signs in again",
    "internal": "the gateway hit an unexpected error",
}
#: The same, short enough for the crew's one row on the Crews page (#540).
ROW_REASONS = {
    "busy": "the repository's copy was busy",
    "git_failed": "git could not update the copy",
    "forge_error": "the code host did not answer",
    "head_moved": "the default branch moved",
    "sign_in_required": "the sign-in has expired; a person signs in again",
    "internal": "the gateway hit an error",
}
_NOTES_LOCK = threading.Lock()
#: The log's size check, trim and append are one step: two turns failing at once lose no line.
_LOG_LOCK = threading.Lock()
LOG_NAME = "triage-prompt.log"
LOG_MAX_BYTES = 256 * 1024


def store_path() -> Path:
    return ee_steps._data_dir() / "triage-crews.json"


def notes_path() -> Path:
    return ee_steps._data_dir() / "triage-notes.json"


def log_path() -> Path:
    return ee_steps._data_dir() / LOG_NAME


def notes() -> dict[str, dict[str, Any]]:
    """#540: crew id -> ``{reason, at}``: why that triage crew's last turn could not read its
    instructions; gone once a turn reads them. The Crews page shows it on the crew's row."""
    try:
        raw = json.loads(notes_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    got = raw.get("crews") if isinstance(raw, dict) else None
    return {k: v for k, v in got.items() if isinstance(v, dict) and isinstance(v.get("reason"), str)} \
        if isinstance(got, dict) else {}


def _set_note(cid: str, reason: str | None) -> None:
    """Keep or drop *cid*'s note; a write that fails is logged, never raised."""
    try:
        with _NOTES_LOCK:  # two crews' turns may end at once
            _write_note(cid, reason)
    except Exception:  # noqa: BLE001 - the note is for the page; the turn goes on
        logger.warning("issue-radar-ee: the triage note of %s was not written", cid, exc_info=True)


def _write_note(cid: str, reason: str | None) -> None:
    """The read-modify-write of :func:`_set_note`, under its lock."""
    current = notes()
    if reason is None:
        if cid not in current:
            return
        current.pop(cid)
    else:
        current[cid] = {"reason": reason, "at": int(time.time())}
    ee_creds._write_private(notes_path(), json.dumps({"version": 1, "crews": current}, indent=2,
                                                     sort_keys=True) + "\n")


def _log(cid: str, why: str) -> None:
    """#540: one line per failed read in :data:`LOG_NAME` of the app's data folder, for a person
    to find (the gateway's own log is not always kept). The older half goes past
    :data:`LOG_MAX_BYTES`."""
    try:
        path = log_path()
        line = f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {cid} {why}".replace("\n", " ")[:1000] + "\n"
        with _LOG_LOCK:
            if path.is_file() and path.stat().st_size > LOG_MAX_BYTES:
                keep = path.read_bytes()[-LOG_MAX_BYTES // 2:]
                keep = keep[keep.find(b"\n") + 1:]
                path.write_bytes(keep)
            with path.open("a", encoding="utf-8") as fh:
                fh.write(line)
    except OSError:
        logger.warning("issue-radar-ee: %s could not be written", LOG_NAME, exc_info=True)


def not_read_now(code: str) -> str:
    """#540: :data:`NOT_READ_NOW` with why, what happens next and where the gateway logged it."""
    reason = REASONS.get(code, REASONS["internal"])
    return (f"{NOT_READ_NOW} Why: {reason} (`{code}`). The next wake reads them again. Say both in your "
            f"answer: why, and that the next wake reads them again; the gateway logged it in `{LOG_NAME}` "
            "in Issue Radar EE's data folder on the gateway.")


def load() -> dict[str, dict[str, str]]:
    """Crew id -> ``{binding, prompt_file}``. Missing file: ``{}``; an unreadable
    one raises ``ValueError`` (the caller fails closed)."""
    try:
        raw = json.loads(store_path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise ValueError(f"{store_path().name} cannot be read: {type(exc).__name__}") from None
    crews = raw.get("crews") if isinstance(raw, dict) else None
    if not isinstance(crews, dict):
        raise ValueError(f"{store_path().name} has no crews mapping")
    return {
        cid: {"binding": e["binding"], "prompt_file": e["prompt_file"]}
        for cid, e in crews.items()
        if isinstance(e, dict) and isinstance(e.get("binding"), str) and isinstance(e.get("prompt_file"), str)
    }


def put(crew_id: str, binding: str, prompt_file: str) -> None:
    """Record *crew_id* as a triage crew of *binding* (reconcile only)."""
    try:
        crews = load()
    except ValueError:
        crews = {}  # rewritten whole from what reconcile knows
    crews[crew_id] = {"binding": binding, "prompt_file": prompt_file}
    ee_creds._write_private(store_path(), json.dumps({"version": 1, "crews": crews}, indent=2, sort_keys=True) + "\n")


def remove(crew_id: str) -> None:
    """*crew_id* is no longer a triage crew (reconcile only)."""
    try:
        crews = load()
    except ValueError:
        crews = {}
    crews.pop(crew_id, None)
    ee_creds._write_private(store_path(), json.dumps({"version": 1, "crews": crews}, indent=2, sort_keys=True) + "\n")
    _set_note(crew_id, None)  # #540: no "Next wake retries" on a crew that no longer triages


def extra_prompt(owner: str, repo: str, crew: dict[str, Any], root: Path | None = None) -> str:
    """The operator prompt of *crew*'s next turn. A crew that is not a triage crew
    keeps its own ``extra_prompt``. Blocking (a forge read and a fetch for a
    triage crew): called off the event loop by ``compose_turn_prompt_async``."""
    own = str(crew.get("extra_prompt") or "")
    cid = str(crew.get("id") or "")
    try:
        entry = load().get(cid)
    except ValueError as exc:
        # A triage crew's record carries RECORD_PROMPT, so it still does nothing.
        logger.warning("issue-radar-ee: %s; crews get their own extra prompt", exc)
        return own
    if entry is None:
        return own
    path, binding = entry["prompt_file"], entry["binding"]
    try:
        project = ((ee_creds.load_roles().get("bindings") or {}).get(binding) or {}).get("project")
        if project != f"{owner}/{repo}":
            raise ee_steps.StepError(409, "binding_mismatch", f"binding {binding} is not this crew's repository")
        text, sha = _read_waiting(binding, path)
    except (ee_steps.StepError, ee_creds.CredentialError) as exc:
        code, why = exc.code, f"{exc.code}: {exc.message}"
    except Exception as exc:  # noqa: BLE001 - any failure stops the turn, never a prompt from elsewhere
        logger.warning("issue-radar-ee: triage prompt for %s failed", cid, exc_info=True)
        code, why = "internal", f"internal: {type(exc).__name__}"
    else:
        _set_note(cid, None)
        return f"(Read from `{path}` at {sha[:12]}, the head of the default branch.)\n\n{TWO_GATEWAYS}\n\n{text.strip()}"
    _log(cid, why)
    if code in TRANSIENT:
        # The next wake reads it again; this turn does nothing, and says why.
        logger.warning("issue-radar-ee: triage prompt for %s not read this time: %s", cid, why)
        _set_note(cid, f"Not read: {ROW_REASONS.get(code, ROW_REASONS['internal'])}. Next wake retries.")
        return not_read_now(code)
    _set_note(cid, None)  # the pause reason says why now; no wake retries a paused crew
    _pause(owner, repo, crew, root, (PAUSE_PREFIX + why)[:300])
    return NOT_READ


def _read_waiting(binding: str, path: str) -> tuple[str, str]:
    """:func:`ee_steps.read_default_branch_file` as the triager, asked again while the checkout
    is in use or in the making (:data:`WAIT_FOR`) up to :data:`READ_WAIT_SECS` (#540)."""
    deadline = time.monotonic() + READ_WAIT_SECS
    while True:
        try:
            return ee_steps.read_default_branch_file(binding, identity.TRIAGER, path, max_bytes=MAX_PROMPT_BYTES)
        except ee_steps.StepError as exc:
            # Each read itself waits up to BUSY_WAIT_SECS for the step directory.
            if exc.code not in WAIT_FOR or time.monotonic() + READ_RETRY_SECS + ee_steps.BUSY_WAIT_SECS > deadline:
                raise
            logger.info("issue-radar-ee: triage prompt of %s: %s, asking again", binding, exc.code)
            time.sleep(READ_RETRY_SECS)


def _pause(owner: str, repo: str, crew: dict[str, Any], root: Path | None, reason: str) -> None:
    from . import crew_store

    cid = str(crew.get("id") or "")
    logger.warning("issue-radar-ee: triage crew %s paused: %s", cid, reason)
    try:
        current = crew_store.read_crew(owner, repo, cid, root)
        if current is not None and current.get("enabled") is not False:
            crew_store.set_crew_paused(owner, repo, cid, True, reason, root)
    except Exception:  # noqa: BLE001 - the turn is still told to do nothing
        logger.warning("issue-radar-ee: could not pause triage crew %s", cid, exc_info=True)
