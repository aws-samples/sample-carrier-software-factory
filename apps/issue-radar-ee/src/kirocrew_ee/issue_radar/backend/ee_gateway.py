"""What this gateway runs, and its Stop, Hard stop, Drain and Resume (design v0.1, T22).

Two gateways may apply the same config (``ee-config export --with-secrets`` on one,
``ee-config apply`` on the other) and stay up together. Their crews work at the
same time and share the issues through the claim protocol of the crew brief (claim
comment, marker, ``crew: in progress``; the lowest comment id wins; a dead claim is
taken over). Nothing here changes that.

The triager and the merger are not shared that way. Whether this gateway merges or
triages a repository is said in one place, that repository's "Merging and triage"
block (#568): its binding in ``roles.json`` names a ``merger`` (``triager``) account of
its own, and ``merger_off`` (``triager_off``) is not set (:func:`role_here`). Nothing
else decides it: there is no gateway-wide switch and no "added gateway" mark. A
repository connected here starts with both switched off.

- no triager here: the repository's triage crew gets no wake, no loop and no Wake
  now, and a turn that starts anyway reads its crew as paused; its ``triager`` step
  does not run.
- no merger here: its ``merger`` step does not run, and the old merger sweep skips it.

Two gateways that both merge one repository are harmless: a triage crew skips an
issue that already has a tier label or a triage comment, whichever gateway wrote it
(``ee_triage.TWO_GATEWAYS``), and the merger looks at open merge requests only and
merges at the head it checked, so it never merges one twice.

The file ``<app data>/gateway-switches.json`` (``{"version": 1}`` plus the Stop or the
Drain keys) belongs to this gateway: export never writes it and a bundle never carries
it. A file of an earlier version may still hold ``"triager"`` and ``"merger"``; they are
read as valid and ignored, and :func:`migrate_role_switches` moves them onto the
repositories once, at start.

This module also keeps the gate of the per-gateway EE home (T19): while the shims
could not be installed (``ee_shim.start_problem``) no bound repository is worked.

Stop, Hard stop and Resume (#166, ``docs/designs/gateway-stop.md``): the same file
carries ``"stopped": true`` with ``stopped_by`` and ``stopped_at`` while the factory is
stopped on this gateway, and none of the three keys while it runs. While stopped no
crew turn and no step starts here; Hard stop also ends the running crew turns and
command steps. A file that cannot be read counts as stopped.

Drain (#393, ``docs/designs/gateway-drain.md``): ``"draining": true`` with ``draining_by``
and ``draining_at``, never together with the Stop keys. While draining the crews take no
new issue and finish the ones they hold; the watcher's pass (:func:`drain_pass`) then runs
Stop. A crew drains the same way through its record's ``draining_since``.
"""

from __future__ import annotations

import asyncio
import contextlib
import getpass
import json
import logging
import re
import threading
import time
from functools import partial
from pathlib import Path
from typing import Any, Callable, Iterator

from . import ee_creds

logger = logging.getLogger("kirocrew.app.issue-radar.gateway")

#: The two step roles a repository's "Merging and triage" block switches (#568).
ROLES = ("triager", "merger")
#: Keys of an earlier switch file (#568): read as valid, ignored, removed by the migration.
LEGACY_KEYS = ROLES
FILE = "gateway-switches.json"
#: The migration's record (#568): its presence means it ran.
MIGRATED_FILE = "role-switches-migrated.json"
#: What a migration that saved roles.json has to record, written just before that save, so a start
#: cut off before the record still reports it (review of !611).
PENDING_FILE = "role-switches-migrating.json"
REASON_TRIAGE_UNREADABLE = ("triage is off for this repository on this gateway and triage-crews.json cannot be "
                            "read, so no crew is known not to be a triage crew; fix the file")
SHIMS_DOWN = "the shims are not installed on this gateway; install them on the setup page"
REASON_STOPPED = "the factory is stopped on this gateway"
STOP_KEYS = ("stopped", "stopped_by", "stopped_at")
#: The Drain keys (#393): the same rules as the Stop keys, never in a file with them.
DRAIN_KEYS = ("draining", "draining_by", "draining_at")
REASON_DRAINING = "the factory is draining on this gateway"
REASON_CREW_DRAINING = "this crew is draining"
#: The paused reason of a crew whose drain ended (#393).
DRAINED = "drained"
#: The paused reason of a crew the gateway's drain paused (#484): it held no issue while the
#: gateway drained. Resume of the gateway resumes it; a crew paused for any other reason stays.
GATEWAY_DRAINED = "drained: the gateway drains"
STOPPED_AT_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
STOPPED_BY_MAX = 255
#: Seconds between Hard stop's cooperative cancel and the kill of what still runs.
HARD_STOP_WAIT_SECS = 20.0
#: #496: a triage crew of a repository whose own triager switch is off (``triager_off`` on its binding).
REASON_TRIAGE_REPO_OFF = "triage is off for this repository on this gateway"
#: #568: a triage crew of a repository whose triager row has no account of its own here.
REASON_TRIAGER_NO_ACCOUNT = "the triager has no account of its own for this repository on this gateway"

_lock = threading.Lock()
#: The stop transition (#226): held while Stop or Resume writes the switch file. A step's last
#: "may it start" check and the registration of what it starts take it too
#: (:func:`starting`), so a step is either registered before Stop writes (Stop counts it as
#: finishing, Hard stop ends a ``command`` step) or sees the stop and does not start. Taken
#: before ``_lock``, never inside it.
transition = threading.Lock()
_cache: tuple[tuple[int, int, int] | None, dict[str, Any]] | None = None  # ((mtime_ns, size, inode), state)
_hard_task: asyncio.Task | None = None


class GatewayError(Exception):
    """A gateway action refused (``status``, ``code``, ``message``)."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def _path() -> Path:
    from . import ee_steps

    return ee_steps._data_dir() / FILE


def _read() -> dict[str, Any]:
    p = _path()
    try:
        raw = p.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {"problem": None, **_running()}
    except (OSError, UnicodeDecodeError) as exc:
        return {"problem": f"{p} cannot be read ({type(exc).__name__})", **_unreadable()}
    try:
        doc = json.loads(raw)
        if not isinstance(doc, dict) or doc.get("version") != 1 \
                or set(doc) - {"version", *LEGACY_KEYS, *STOP_KEYS, *DRAIN_KEYS} \
                or any(not isinstance(doc.get(s, True), bool) for s in LEGACY_KEYS) or not _stop_keys_ok(doc) \
                or not _stop_keys_ok(doc, DRAIN_KEYS) or ("stopped" in doc and "draining" in doc):
            raise ValueError("not a version 1 switch file")
    except (ValueError, RecursionError):
        return {"problem": f"{p} is not a valid switch file; fix it, or delete it to run the factory here",
                **_unreadable()}
    stop = ({"stopped": True, "stopped_by": doc["stopped_by"], "stopped_at": doc["stopped_at"]}
            if "stopped" in doc else _running())
    drain = ({"draining": True, "draining_by": doc["draining_by"], "draining_at": doc["draining_at"]}
             if "draining" in doc else _not_draining())
    return {"problem": None, **stop, **drain}


def _running() -> dict[str, Any]:
    return {"stopped": False, "stopped_by": None, "stopped_at": None, **_not_draining()}


def _not_draining() -> dict[str, Any]:
    return {"draining": False, "draining_by": None, "draining_at": None}


def _unreadable() -> dict[str, Any]:
    return {"stopped": True, "stopped_by": None, "stopped_at": None, **_not_draining()}


def _stop_keys_ok(doc: dict[str, Any], keys: tuple[str, str, str] = STOP_KEYS) -> bool:
    """All three Stop keys (or Drain keys, #393) or none; ``stopped`` (``draining``) is only
    ever ``true`` in the file."""
    present = [k for k in keys if k in doc]
    if not present:
        return True
    flag, by_key, at_key = keys
    by, at = doc.get(by_key), doc.get(at_key)
    return (len(present) == len(keys) and doc[flag] is True
            and isinstance(by, str) and 0 < len(by) <= STOPPED_BY_MAX
            and isinstance(at, str) and bool(STOPPED_AT_RE.match(at)))


def state() -> dict[str, Any]:
    """``{"problem": str | None, "stopped": bool,
    "stopped_by": str | None, "stopped_at": str | None, "draining": bool, "draining_by":
    str | None, "draining_at": str | None}``. ``stopped`` is true while
    ``problem`` is set. Re-read only when the file changed (mtime, size or inode), so
    it is cheap on the event loop."""
    global _cache
    try:
        st = _path().stat()
        mtime: tuple[int, int, int] | None = (st.st_mtime_ns, st.st_size, st.st_ino)
    except OSError:
        mtime = None
    with _lock:
        if _cache is None or _cache[0] != mtime:
            _cache = (mtime, _read())
        return dict(_cache[1])


def stopped() -> bool:
    """Whether the factory is stopped on this gateway (a file that cannot be read
    counts as stopped)."""
    return bool(state().get("stopped"))


def draining() -> bool:
    """Whether the factory drains on this gateway (#393): no new issue, then Stop."""
    return bool(state().get("draining"))


def drain_reason(crew: dict[str, Any] | None) -> str | None:
    """Why *crew* may take no new issue now (#393): the gateway drains, or the crew does. A
    triage crew is not held by the gateway's drain (the triager keeps working while it
    drains), only by its own."""
    if draining() and not _is_triage_crew(crew):
        return REASON_DRAINING
    if isinstance(crew, dict) and str(crew.get("draining_since") or ""):
        return REASON_CREW_DRAINING
    return None


#: ``stopped_by`` when a Stop or a Drain rewrites a file that could not be read: it counted as
#: stopped, and only Resume starts the factory again.
UNREADABLE_BY = "unknown (the switch file could not be read)"


def _stop_part(now: dict[str, Any]) -> dict[str, Any]:
    """The Stop keys of *now* as the file keeps them: none while running; a file that
    could not be read counted as stopped, so it stays stopped when it is rewritten."""
    if not now["stopped"]:
        return {}
    return {"stopped": True, "stopped_by": now["stopped_by"] or UNREADABLE_BY,
            "stopped_at": now["stopped_at"] or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


def _is_triage_crew(crew: dict[str, Any] | None) -> bool:
    """Whether *crew* is one of this gateway's triage crews; a triage store that cannot be read
    answers no, so the gateway's drain holds the crew (fail closed)."""
    from . import ee_triage

    if not isinstance(crew, dict):
        return False
    try:
        return str(crew.get("id") or "") in ee_triage.load()
    except ValueError:
        return False


def _drain_part(now: dict[str, Any]) -> dict[str, Any]:
    """The Drain keys of *now* as the file keeps them: none unless draining."""
    if not now.get("draining"):
        return {}
    return {"draining": True, "draining_by": now["draining_by"], "draining_at": now["draining_at"]}


def _legacy_part() -> dict[str, bool]:
    """The ``triager`` / ``merger`` keys of an earlier file, as they are (#568), so a Stop or
    a Drain before the migration ran never loses what the migration has to move. Read under
    ``_lock``."""
    try:
        doc = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError, RecursionError):
        return {}
    if not isinstance(doc, dict):
        return {}
    return {k: doc[k] for k in LEGACY_KEYS if isinstance(doc.get(k), bool)}


def _write(doc: dict[str, Any]) -> None:
    global _cache
    ee_creds._write_private(_path(), json.dumps(doc, indent=2, sort_keys=True) + "\n")
    _cache = None


def set_stopped(on: bool, who: str) -> dict[str, Any]:
    """Stop (*on*) or Resume. A second Stop keeps the first ``stopped_by`` and
    ``stopped_at``. Resume of a file that cannot be read raises ``GatewayError`` 409
    ``gateway_switches_invalid`` and writes nothing; Stop rewrites such a file. Both end
    a drain (#393): Stop writes the Stop keys in place of the Drain keys, Resume removes
    them. Keys of an earlier version (#568) are kept until the migration removes them."""
    with transition, _lock:
        now = _read()
        if on:
            kept = _stop_part(now) if now["problem"] is None else {}
            stop = kept or {"stopped": True, "stopped_by": (who or "unknown")[:STOPPED_BY_MAX],
                            "stopped_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            _write({"version": 1, **_legacy_part(), **stop})
        else:
            if now["problem"] is not None:
                raise GatewayError(409, "gateway_switches_invalid", now["problem"])
            _write({"version": 1, **_legacy_part()})
    out = state()
    logger.warning("issue-radar-ee: the factory is %s on this gateway (%s)",
                   "stopped" if out["stopped"] else "running again", who)
    return out


def set_draining(who: str) -> dict[str, Any]:
    """Drain (#393): write the Drain keys; a second Drain keeps the first ``draining_by`` and ``draining_at``. A stopped gateway (or a file that
    cannot be read, which counts as stopped) raises ``GatewayError`` 409 ``gateway_stopped``:
    Resume first."""
    with transition, _lock:
        now = _read()
        if now["stopped"]:
            raise GatewayError(409, "gateway_stopped", now["problem"] or
                               "the factory is stopped on this gateway: Resume it before you drain it")
        drain = _drain_part(now) or {"draining": True, "draining_by": (who or "unknown")[:STOPPED_BY_MAX],
                                     "draining_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        _write({"version": 1, **_legacy_part(), **drain})
    out = state()
    logger.warning("issue-radar-ee: the factory drains on this gateway (%s)", who)
    return out


# --------------------------------------------------------------- the gates


@contextlib.contextmanager
def starting() -> Iterator[bool]:
    """``with starting() as go:``: *go* is whether the factory runs on this gateway, and Stop
    cannot write until the block ends (#226). Register what the step starts inside the block,
    so Hard stop's snapshot, taken after Stop's write, holds it. Keep the block short: Stop
    waits for it."""
    with transition:
        yield not stopped()


def _shims_down() -> bool:
    from . import ee_shim

    return ee_shim.start_problem() is not None


def has_own_account(roles: dict[str, Any], binding: str, role: str) -> bool:
    """Whether *binding*'s row for *role* (``triager``, ``merger``) in the role store *roles*
    names an account of its own on this gateway (#568): a reference on the binding or on its
    forge, to a credential that exists and is not a ``not-carried`` placeholder. Nothing falls
    back to automation. An unusable store, or no such binding, answers no."""
    if roles.get("broken"):
        return False
    entry = (roles.get("bindings") or {}).get(binding)
    if not isinstance(entry, dict):
        return False
    forge = (roles.get("forges") or {}).get(entry.get("forge"))
    ref = (entry.get("roles") or {}).get(role) or ((forge.get("roles") or {}).get(role) if isinstance(forge, dict) else None)
    spec = (roles.get("credentials") or {}).get(ref) if isinstance(ref, str) else None
    return isinstance(spec, dict) and spec.get("kind") != ee_creds.NOT_CARRIED


def role_here(binding: str, role: str, roles: dict[str, Any] | None = None) -> bool:
    """Whether this gateway runs *role* (``triager``, ``merger``) for *binding* (#568): its
    row has an account of its own (:func:`has_own_account`) and its switch, "Triages here"
    or "Merges here" (``triager_off`` / ``merger_off``), is not off. The one rule; there is
    no gateway-wide switch."""
    if role not in ROLES:
        raise ValueError(f"not a step role: {role}")
    roles = ee_creds.load_roles() if roles is None else roles
    if roles.get("broken"):
        return False
    entry = (roles.get("bindings") or {}).get(binding)
    if not isinstance(entry, dict) or binding_switched_off(entry, f"{role}_off"):
        return False
    if _legacy_off(role):
        return False  # the migration has not moved this gateway's old switch yet (review of !611)
    return has_own_account(roles, binding, role)


def _legacy_off(role: str) -> bool:
    """Whether the switch file still holds an earlier release's ``"<role>": false`` and the
    start-up migration has not run yet (it failed, and is tried again at the next start): that
    role stays off here until then, as it was before the upgrade. Once its record is written
    the repositories' own switches say it, whatever key a file that could not be cleaned
    still holds (review of !611)."""
    if _migrated_path().exists():
        return False
    try:
        doc = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError, RecursionError):
        return False  # no file, or one that cannot be read: that one counts as stopped already
    return isinstance(doc, dict) and doc.get(role) is False


def merges_count() -> int | None:
    """How many repositories this gateway merges (:func:`role_here`), or ``None`` when the
    role store cannot be read (#568). The release update and the upgrade call a gateway that
    merges at least one, or cannot say, the first gateway."""
    roles = ee_creds.load_roles()
    if roles.get("broken"):
        return None
    return sum(1 for bid in (roles.get("bindings") or {}) if role_here(bid, "merger", roles))


def merger_accounts_count() -> int | None:
    """How many repositories this gateway holds a merger account of its own for, its switch
    on or off, or ``None`` when the role store cannot be read (review of !611). With
    :func:`merges_count` it tells the first gateway: one that merges a repository, or holds
    its merger account while "Merges here" is off, is still the first; an added gateway holds
    none."""
    roles = ee_creds.load_roles()
    if roles.get("broken"):
        return None
    return sum(1 for bid in (roles.get("bindings") or {}) if has_own_account(roles, bid, "merger"))


#: The reference an earlier second-gateway bundle named for the merger and the triager
#: (kind ``not-carried``, #388): the "added gateway" mark. Only the migration reads it (#568).
LEGACY_MARK_REF = "not-" "on-this-gateway"


def _migrated_path() -> Path:
    from . import ee_steps

    return ee_steps._data_dir() / MIGRATED_FILE


def _pending_path() -> Path:
    return _migrated_path().with_name(PENDING_FILE)


def _read_pending() -> dict[str, Any]:
    try:
        doc = json.loads(_pending_path().read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError, RecursionError):
        return {}
    return doc if isinstance(doc, dict) and doc.get("version") == 1 else {}


def _merge_reports(report: dict[str, Any], earlier: dict[str, Any]) -> None:
    """*earlier*'s entries (a pending record of a start that was cut off) into *report*, each
    once, earlier first: that start's changes are already in roles.json, so this run does not
    see them again."""
    for key in ("triager_off", "merger_off", "mark_removed", "needs_account"):
        old = earlier.get(key) if isinstance(earlier.get(key), list) else []
        merged = list(old)
        merged += [e for e in report[key] if e not in old]
        report[key] = merged


def migrated() -> dict[str, Any] | None:
    """What :func:`migrate_role_switches` changed on this gateway, or ``None`` (not run, or
    its record cannot be read)."""
    try:
        doc = json.loads(_migrated_path().read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError, RecursionError):
        return None
    return doc if isinstance(doc, dict) and doc.get("version") == 1 else None


def _legacy_switches() -> dict[str, bool]:
    """What the gateway-wide switches of an earlier switch file said: no file or no key is on;
    a file that cannot be read or is not valid was both off (fail closed, as it was read then)."""
    p = _path()
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {r: True for r in ROLES}
    except (OSError, UnicodeDecodeError, ValueError, RecursionError):
        return {r: False for r in ROLES}
    if not isinstance(doc, dict) or _read()["problem"] is not None:
        return {r: False for r in ROLES}
    return {r: doc.get(r, True) is not False for r in ROLES}


def migrate_role_switches() -> dict[str, Any] | None:
    """Once per gateway, at start (#568): move the gateway-wide ``triager`` and ``merger``
    switches and the "added gateway" mark onto each repository's own switches, keeping what
    the gateway did:

    - a role switched off for the gateway: every repository's switch for it is off;
    - a row that named the mark (a ``not-carried`` merger or triager): the reference goes,
      its switch is off; a Redmine tracker key that named it goes the same way, and the
      mark's credential goes once nothing names it, a tracker key included;
    - a merger or triager with no account of its own, which ran on automation's account by
      fallback: its switch is off, and it is named in ``needs_account``.

    Then the two keys leave the switch file. The record ``role-switches-migrated.json``
    says what changed, and its presence means done. A role store that cannot be read is
    left for the next start. Returns the record, or ``None`` when nothing ran."""
    from . import ee_setup_routes as setup

    if _migrated_path().exists():
        _drop_legacy_keys_or_warn()  # a file that could not be cleaned before (it was not valid) is, once fixed
        return None
    legacy = _legacy_switches()
    report: dict[str, Any] = {"version": 1, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                              "triager_off": [], "merger_off": [], "mark_removed": [], "needs_account": []}

    def change(roles: dict[str, Any]) -> None:
        creds = roles["credentials"]
        forges = roles["forges"]

        def marked(ref: Any) -> bool:
            return isinstance(ref, str) and (creds.get(ref) or {}).get("kind") == ee_creds.NOT_CARRIED

        for bid, binding in sorted(roles["bindings"].items()):
            forge = forges.get(binding.get("forge")) or {}
            for role in ROLES:
                key = f"{role}_off"
                was_off = binding_switched_off(binding, key)
                own = (binding.get("roles") or {}).get(role)
                ref = own or (forge.get("roles") or {}).get(role)
                off = False
                if marked(ref):
                    if own:
                        del binding["roles"][role]
                    report["mark_removed"].append({"binding": bid, "role": role})
                    off = True
                elif not isinstance(ref, str) or ref not in creds:
                    fell_back = bool((binding.get("roles") or {}).get("automation")
                                     or (forge.get("roles") or {}).get("automation"))
                    if fell_back and not was_off and legacy[role]:
                        report["needs_account"].append({"binding": bid, "role": role})
                    off = True
                if not legacy[role]:
                    if not was_off:
                        report[key].append(bid)
                    off = True
                if off and not was_off:
                    binding[key] = True
        for forge in forges.values():
            froles = forge.get("roles") or {}
            for role in ROLES:
                if marked(froles.get(role)):
                    del froles[role]
        # A Redmine tracker's keys (trackers.json) may name the mark too, as a bundle's
        # apply drops them (review of !611): the key goes and the repository's switch is off,
        # so the credential is never deleted while a tracker still names it.
        for tkey, tracker in sorted(trackers.items()):
            keys = tracker.get("keys") if isinstance(tracker, dict) else None
            if not isinstance(keys, dict):
                continue
            for role in ROLES:
                if not marked(keys.get(role)):
                    continue
                del keys[role]
                trackers_changed.append(tkey)
                for bid, binding in sorted(roles["bindings"].items()):
                    host = (forges.get(binding.get("forge")) or {}).get("host")
                    if f"{host}/{binding.get('project')}" == tkey:
                        if not binding_switched_off(binding, f"{role}_off"):
                            binding[f"{role}_off"] = True
                        report["mark_removed"].append({"binding": bid, "role": role, "tracker": tkey})
        named = {r for f in forges.values() for r in (f.get("roles") or {}).values()}
        named |= {r for b in roles["bindings"].values() for r in (b.get("roles") or {}).values()}
        named |= {r for b in roles["bindings"].values() for r in (b.get("crews") or {}).values()}
        named |= {r for t in trackers.values() if isinstance(t, dict) and isinstance(t.get("keys"), dict)
                  for r in t["keys"].values()}
        if LEGACY_MARK_REF in creds and LEGACY_MARK_REF not in named:
            del creds[LEGACY_MARK_REF]

    from . import redmine_tracker

    tfile = redmine_tracker._trackers_file()
    trackers_changed: list[str] = []

    def save_trackers(_roles: dict[str, Any]) -> None:
        # Written just before roles.json, and put back if that save fails: the two stores
        # change together or not at all. The pending record goes first: a start cut off after
        # the roles.json save still reports what it changed at the next start.
        pending = {**report}
        _merge_reports(pending, _read_pending())
        ee_creds._write_private(_pending_path(), json.dumps(pending, indent=2, sort_keys=True) + "\n")
        if trackers_changed:
            ee_creds._write_private(tfile, json.dumps(trackers, indent=2, sort_keys=True) + "\n")

    def restore_trackers() -> None:
        if trackers_changed and tracker_text is not None:
            ee_creds._write_private(tfile, tracker_text)

    try:
        roles = ee_creds.load_roles()
        if roles.get("broken"):
            return None  # tried again at the next start
        try:
            tracker_text: str | None = tfile.read_text(encoding="utf-8")
        except FileNotFoundError:
            tracker_text = None
        trackers = json.loads(tracker_text) if tracker_text is not None else {}
        if not isinstance(trackers, dict):
            raise ValueError(f"{tfile} is not a JSON object")  # tried again at the next start
        if roles.get("bindings") or roles.get("forges"):
            setup._mutate(change, before_save=save_trackers, on_save_error=restore_trackers)
        _merge_reports(report, _read_pending())
        ee_creds._write_private(_migrated_path(), json.dumps(report, indent=2, sort_keys=True) + "\n")
        _pending_path().unlink(missing_ok=True)
    except Exception:  # noqa: BLE001 - never stops the gateway; tried again at the next start
        logger.warning("issue-radar-ee: could not move the gateway-wide switches onto the repositories",
                       exc_info=True)
        return None
    _drop_legacy_keys_or_warn()
    if any(report[k] for k in ("triager_off", "merger_off", "mark_removed", "needs_account")):
        logger.warning("issue-radar-ee: the gateway-wide triager and merger switches are gone (#568); switched off "
                       "per repository: triager %s, merger %s; mark removed %s; needs an account of its own %s",
                       report["triager_off"], report["merger_off"], report["mark_removed"], report["needs_account"])
    return report


def _drop_legacy_keys_or_warn() -> None:
    """:func:`_drop_legacy_keys`, where a write that fails (a full or read-only data volume)
    never stops the gateway's start (review of !611): the keys stay, count for nothing once
    the record exists, and go at a later start."""
    try:
        _drop_legacy_keys()
    except Exception:  # noqa: BLE001 - never stops the gateway; tried again at the next start
        logger.warning("issue-radar-ee: could not drop the old triager and merger keys from the switch file; "
                       "tried again at the next start", exc_info=True)


def _drop_legacy_keys() -> None:
    """The switch file without ``triager`` and ``merger``; a file that cannot be read stays
    as it is (its problem is named until a person fixes it)."""
    with _lock:
        if _read()["problem"] is not None:
            return
        try:
            doc = json.loads(_path().read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        if isinstance(doc, dict) and set(doc) & set(LEGACY_KEYS):
            _write({k: v for k, v in doc.items() if k not in LEGACY_KEYS})


def step_runs(binding: str | None, step: str) -> bool:
    """Whether this gateway runs *binding*'s *step* now (``None``: the old merger
    sweep of a repository without a binding). A ``merger`` or ``triager`` step runs
    only where :func:`role_here` says so (#568)."""
    if binding is not None and _shims_down():
        return False
    if binding is not None and step in ROLES:
        return role_here(binding, step)
    return True


def merger_switched_off(binding: str) -> bool:
    """Whether merging is switched off for *binding* (``merger_off: true`` on it in
    ``roles.json``, ``PUT /bindings/{id}/merger``): then neither its merger step
    nor the old sweep runs, on any gateway that has this config."""
    roles = ee_creds.load_roles()
    if roles.get("broken"):
        return True  # an unusable store: a switch whose job is to stop merging answers "off"
    entry = (roles.get("bindings") or {}).get(binding)
    return isinstance(entry, dict) and binding_switched_off(entry)


def binding_switched_off(entry: dict[str, Any], key: str = "merger_off") -> bool:
    """Off for anything but an absent key, ``null`` or ``false``: a hand-edited
    ``"true"`` or ``1`` must not read as on."""
    return entry.get(key) not in (None, False)


def triager_switched_off(binding: str) -> bool:
    """Whether triage is switched off for *binding* (``triager_off: true`` on it in
    ``roles.json``, ``PUT /bindings/{id}/triager``, #496): then neither its
    ``triager`` step nor its triage crew runs on this gateway."""
    roles = ee_creds.load_roles()
    if roles.get("broken"):
        return True  # as merger_switched_off: a switch whose job is to stop triage answers "off"
    entry = (roles.get("bindings") or {}).get(binding)
    return isinstance(entry, dict) and binding_switched_off(entry, "triager_off")


def _triage_reason(crew: dict[str, Any], why: str) -> str | None:
    """*why* when *crew* is one of this gateway's triage crews, else ``None``. A triage store
    that cannot be read holds every crew (fail closed)."""
    from . import ee_triage

    try:
        return why if str(crew.get("id") or "") in ee_triage.load() else None
    except ValueError:
        return REASON_TRIAGE_UNREADABLE


def crew_off_reason(host: str | None, owner: str, repo: str, crew: dict[str, Any]) -> str | None:
    """Why *crew* must not work here now, or ``None``. A repository without a
    binding (plain upstream use) is never stopped by the shims. Stop comes first:
    it holds every crew of this gateway. A triage crew works only where its
    repository is triaged here (:func:`role_here`, #568)."""
    if stopped():
        return REASON_STOPPED
    if host is not None:
        from . import identity

        bid = identity.binding_for(host, f"{owner}/{repo}")
        if bid is not None:
            if triager_switched_off(bid):
                if why := _triage_reason(crew, REASON_TRIAGE_REPO_OFF):
                    return why
            elif not role_here(bid, "triager") and (why := _triage_reason(crew, REASON_TRIAGER_NO_ACCOUNT)):
                return why
    if _shims_down():
        from . import identity

        if host is None or identity.binding_for(host, f"{owner}/{repo}"):
            return SHIMS_DOWN
    return None


async def stand_down(state_: Any, crews: list[dict[str, Any]], reason: str) -> int:
    """Revoke every crew in *crews* that is not mid-turn: no auto-approval, no armed
    loop. A crew mid-turn finishes its turn; the next sweep revokes it."""
    if state_ is None:
        return 0
    from .crew_runtime_session import _slot_key
    from .crew_runtime_supervision import revoke_crew_execution

    n = 0
    for crew in crews:
        slot = state_.get_slot(_slot_key(crew)) if hasattr(state_, "get_slot") else None
        if slot is not None and getattr(slot, "running", False):
            continue
        if await revoke_crew_execution(state_, crew, reason):
            n += 1
    return n


async def on_sweep(state_: Any, key: Any, crews: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The watcher's crew pass for *key*'s repository asks first
    (``crew_runtime.sweep_repo``): the crews that work here; the others are stood
    down (revoked at every pass, since the core restores saved idle loops on its own
    schedule)."""
    import asyncio

    off: dict[str, list[dict[str, Any]]] = {}
    keep = []
    for crew in crews:
        why = await asyncio.to_thread(crew_off_reason, key.host, key.owner, key.repo, crew)
        if why is None:
            keep.append(crew)
        else:
            off.setdefault(why, []).append(crew)
    for why, group in off.items():
        await stand_down(state_, group, why)
    return keep


# --------------------------------------------------------------- Stop and Hard stop


def _crew_slots(state_: Any) -> list[Any]:
    """The crew slots this gateway holds (design chats and Investigate are not crews)."""
    from .crew_runtime_supervision import _is_crew_slot_key

    slots = getattr(state_, "_slots", None)
    if not isinstance(slots, dict):
        return []
    return [slot for key, slot in list(slots.items()) if _is_crew_slot_key(str(key))]


def finishing(state_: Any) -> int:
    """Running crew turns, running steps and the old merger sweep while it runs.
    Counted on the event loop."""
    from . import ee_steps

    n = sum(1 for slot in _crew_slots(state_) if getattr(slot, "running", False))
    n += len(ee_steps._running)
    legacy = ee_steps._legacy
    return n + (1 if legacy is not None and not legacy.done() else 0)


async def _stand_down_all(state_: Any) -> int:
    """Stand down every crew of every connected repository whose turn is not running,
    before Stop answers: an armed loop must not fire on the core's own timer first."""
    if state_ is None:
        return 0
    from . import crew_store, provider, store

    n = 0
    for entry in await asyncio.to_thread(store.list_connected_repos):
        owner, repo = entry.get("owner"), entry.get("repo")
        if not owner or not repo:
            continue
        key = provider.key_from_parts(str(owner), str(repo), entry.get("provider"), entry.get("host"))
        scope = store.provider_root(root=None, provider=key.provider, host=key.host)
        try:
            crews = await asyncio.to_thread(crew_store.list_crews, key.owner, key.repo, scope)
        except Exception:  # noqa: BLE001 - one repository must not keep the others running
            logger.warning("issue-radar-ee: Stop could not list the crews of %s/%s", owner, repo, exc_info=True)
            continue
        n += await stand_down(state_, list(crews), REASON_STOPPED)
    return n


def _crews_of(slot_keys: set[str]) -> list[dict[str, Any]]:
    """The crews whose session keys are *slot_keys*, as ``{"crew_id", "name", "number"}``
    (#313, design move-carries-state, section 5, step 3): ``number`` is the open work item the
    crew progressed last, or ``None``. A slot no connected repository's crew holds is left out."""
    from . import crew_store, provider, store
    from .crew_runtime_session import _slot_key

    out: list[dict[str, Any]] = []
    if not slot_keys:
        return out
    for entry in store.list_connected_repos():
        owner, repo = entry.get("owner"), entry.get("repo")
        if not owner or not repo:
            continue
        key = provider.key_from_parts(str(owner), str(repo), entry.get("provider"), entry.get("host"))
        scope = store.provider_root(root=None, provider=key.provider, host=key.host)
        try:
            crews = crew_store.list_crews(key.owner, key.repo, scope)
        except Exception:  # noqa: BLE001 - one repository must not hide the others
            logger.warning("issue-radar-ee: could not list the crews of %s/%s", owner, repo, exc_info=True)
            continue
        for crew in crews:
            if _slot_key(crew) not in slot_keys:
                continue
            number = None
            try:
                items = crew_store.list_work_items(key.owner, key.repo, str(crew.get("id")), scope, open_only=True)
                number = next((i["number"] for i in items if isinstance(i.get("number"), int)), None)
            except Exception:  # noqa: BLE001 - a crew without a readable ledger is still named
                logger.warning("issue-radar-ee: could not read the ledger of %s", crew.get("id"), exc_info=True)
            out.append({"crew_id": str(crew.get("id")), "name": str(crew.get("name") or ""), "number": number})
    return sorted(out, key=lambda c: c["crew_id"])


def _with_unnamed(named: list[dict[str, Any]], slot_keys: set[str]) -> list[dict[str, Any]]:
    """*named* plus every ended crew slot its lookup did not name (a record or a ledger that
    could not be read): the id from the slot key ``crew-c_<8 hex>``, with no name and no number,
    so ``ended`` never leaves out a turn that was cut."""
    have = {c["crew_id"] for c in named}
    extra = [{"crew_id": key[len("crew-"):], "name": "", "number": None} for key in slot_keys
             if re.fullmatch(r"crew-c_[0-9a-f]{8}", key) and key[len("crew-"):] not in have]
    return sorted([*named, *extra], key=lambda c: c["crew_id"])


async def _end_turns(state_: Any, slots: list[Any]) -> bool:
    """Ask the core to stop each slot's turn, concurrently, and cancel its sub-agents.
    ``False`` when the core has no stop function."""
    from . import core_compat

    if not core_compat.has_stop_slot_turn():
        return False

    async def one(slot: Any) -> None:
        try:
            await core_compat.stop_slot_turn(state_, slot, source="ee-hard-stop", escalate=True)
        except Exception:  # noqa: BLE001 - one slot must not keep the others running
            logger.warning("issue-radar-ee: Hard stop could not stop %s", getattr(slot, "key", "?"), exc_info=True)
        await core_compat.cancel_subagents(state_, slot)

    await asyncio.gather(*(one(slot) for slot in slots))
    return True


async def _kill_late(state_: Any, wait: float) -> None:
    await asyncio.sleep(wait)
    if not stopped():
        return
    late = [slot for slot in _crew_slots(state_)
            if getattr(slot, "running", False) and getattr(slot, "_stop_state", None) == "soft_pending"]
    if late:
        logger.warning("issue-radar-ee: Hard stop: %d crew turn(s) ignored the cancel; ending them", len(late))
        await _end_turns(state_, late)


def _cancel_hard_task() -> None:
    global _hard_task
    task, _hard_task = _hard_task, None
    if task is not None and not task.done():
        task.cancel()


_action_lock: tuple[Any, asyncio.Lock] | None = None  # (event loop, lock)


def _actions() -> asyncio.Lock:
    """One Stop, Hard stop or Resume at a time, whole: a Resume never runs between a
    Hard stop's file write and the turns and steps it ends. Made per event loop."""
    global _action_lock
    loop = asyncio.get_running_loop()
    if _action_lock is None or _action_lock[0] is not loop:
        _action_lock = (loop, asyncio.Lock())
    return _action_lock[1]


async def stop(state_: Any, who: str, *, hard: bool = False) -> dict[str, Any]:
    """Stop (and with *hard*, Hard stop). The file and the stand-down come first.
    Returns ``{"hard_done": bool, "ended": [...]}`` for Hard stop: ``ended`` names the crews
    whose turn ran when it was ended (:func:`_crews_of`), empty when none was. On a core
    without the stop function Hard stop is a plain Stop (``hard_done`` false, ``ended``
    empty): no turn and no step is ended."""
    global _hard_task
    from . import core_compat, ee_steps

    async with _actions():
        await asyncio.to_thread(set_stopped, True, who)
        await _stand_down_all(state_)
        if not hard:
            return {}
        if not core_compat.has_stop_slot_turn():
            return {"hard_done": False, "ended": []}
        await asyncio.to_thread(ee_steps.hard_stop_steps)
        running = [slot for slot in _crew_slots(state_) if getattr(slot, "running", False)]
        done = await _end_turns(state_, running)
        _cancel_hard_task()
        if done and state_ is not None:
            _hard_task = asyncio.create_task(_kill_late(state_, HARD_STOP_WAIT_SECS), name="issue-radar-ee-hard-stop")
        keys = {str(getattr(slot, "key", "")) for slot in running}
        try:
            ended = await asyncio.to_thread(_crews_of, keys)
        except Exception:  # noqa: BLE001 - the names never undo a Hard stop that was done
            logger.warning("issue-radar-ee: Hard stop could not name the ended crews", exc_info=True)
            ended = []
        return {"hard_done": done, "ended": _with_unnamed(ended, keys) if done else []}


async def resume(app: Any, who: str) -> None:
    """Resume: remove the Stop keys, then ask the watcher for a pass now that wakes
    every live crew. Waits for a Stop or Hard stop in progress to finish first."""
    async with _actions():
        await asyncio.to_thread(set_stopped, False, who)
        _cancel_hard_task()  # only once Resume took: a refused Resume keeps Hard stop's second call
        await asyncio.to_thread(resume_gateway_drained)
    from . import watch

    watch.request_pass(resume=True)


# --------------------------------------------------------------- Drain (#393)


def resume_gateway_drained() -> int:
    """The crews the gateway's drain paused (#484, reason :data:`GATEWAY_DRAINED`) run again;
    a crew paused by a person, or by its own drain (:data:`DRAINED`), stays paused. The number
    resumed. A repository or a crew that cannot be read or written is left as it is and logged;
    so is a list of repositories that cannot be read, so the Resume that already took still
    asks for its pass (review of !508). The resume is written only if the crew's record still
    names the gateway's drain under the record lock: a person's pause since is kept.
    Blocking: call it in a thread."""
    from . import crew_store, provider, store

    n = 0
    try:
        entries = store.list_connected_repos()
    except Exception:  # noqa: BLE001 - the crews stay paused; Resume on the crew page still works
        logger.warning("issue-radar-ee: Resume could not list the repositories", exc_info=True)
        return 0
    for entry in entries:
        owner, repo = entry.get("owner"), entry.get("repo")
        if not owner or not repo:
            continue
        key = provider.key_from_parts(str(owner), str(repo), entry.get("provider"), entry.get("host"))
        scope = store.provider_root(root=None, provider=key.provider, host=key.host)
        try:
            crews = crew_store.list_crews(key.owner, key.repo, scope)
        except Exception:  # noqa: BLE001 - its crews stay paused; Resume on the crew page still works
            logger.warning("issue-radar-ee: Resume could not list the crews of %s/%s", owner, repo, exc_info=True)
            continue
        for crew in crews:
            if crew.get("enabled", True) or crew.get("retired_at") or crew.get("paused_reason") != GATEWAY_DRAINED:
                continue
            try:
                done = crew_store.set_crew_paused_if(key.owner, key.repo, str(crew.get("id")), False, "", scope,
                                                     when=_gateway_paused)
            except Exception:  # noqa: BLE001 - this crew stays paused; the others resume
                logger.warning("issue-radar-ee: Resume could not resume the drained crew %s", crew.get("id"),
                               exc_info=True)
                continue
            n += done is not None
    if n:
        logger.warning("issue-radar-ee: Resume resumed %d crew(s) the gateway's drain had paused", n)
    return n


def _gateway_paused(crew: dict[str, Any]) -> bool:
    """The crew record is still paused by the gateway's drain (#484)."""
    return (not crew.get("enabled", True) and not crew.get("retired_at")
            and crew.get("paused_reason") == GATEWAY_DRAINED)


def _still_idle(own: bool) -> Callable[[dict[str, Any]], bool]:
    """What the drain read of a crew it pauses, checked again on the record under its lock
    (review of !508): still running, not retired, and still draining on its own (*own*) or not.
    A person's pause, a Resume of the crew or a crew drain that landed since keeps its state."""
    def check(crew: dict[str, Any]) -> bool:
        return (bool(crew.get("enabled", True)) and not crew.get("retired_at")
                and bool(str(crew.get("draining_since") or "")) == own)
    return check


def holdings(*, only_draining: bool = False) -> tuple[list[tuple[Any, Any, dict[str, Any], int]], bool]:
    """``([(key, scope, crew, held), ...], complete)``: every crew of every connected
    repository with the number of issues it holds (open work items), and whether every
    repository's crews and ledgers could be read. *only_draining*: only the crews whose
    record drains, so a pass with nothing draining reads no ledger. Blocking: call it in
    a thread."""
    from . import crew_store, provider, store

    out: list[tuple[Any, Any, dict[str, Any], int]] = []
    complete = True
    for entry in store.list_connected_repos():
        owner, repo = entry.get("owner"), entry.get("repo")
        if not owner or not repo:
            continue
        key = provider.key_from_parts(str(owner), str(repo), entry.get("provider"), entry.get("host"))
        scope = store.provider_root(root=None, provider=key.provider, host=key.host)
        try:
            crews = crew_store.list_crews(key.owner, key.repo, scope)
        except Exception:  # noqa: BLE001 - a repository not read holds its issues
            logger.warning("issue-radar-ee: the drain could not list the crews of %s/%s", owner, repo, exc_info=True)
            complete = False
            continue
        for crew in crews:
            if only_draining and not str(crew.get("draining_since") or ""):
                continue
            try:
                # The strict reader (review of !413): a crew log that cannot be listed or folded
                # raises here instead of reading as the empty record, so it holds the drain.
                held = len(crew_store.list_work_items_strict(key.owner, key.repo, str(crew.get("id")), scope,
                                                             open_only=True))
            except Exception:  # noqa: BLE001 - a ledger not read holds its issues
                logger.warning("issue-radar-ee: the drain could not read the ledger of %s", crew.get("id"),
                               exc_info=True)
                complete = False
                continue
            out.append((key, scope, crew, held))
    return out, complete


def held_count() -> int | None:
    """The issues this gateway's crews hold (#393), for ``GET /gateway`` while draining;
    ``None`` when a repository's crews or a ledger could not be read (the drain holds then,
    so the line shows no number rather than too small a one)."""
    crews, complete = holdings()
    return sum(n for *_rest, n in crews) if complete else None


async def drain_pass(state_: Any) -> None:
    """The end of a drain, at the end of each watcher pass (#393). A draining crew that
    holds no issue is paused ``drained``; while the gateway drains every crew but a triage crew
    drains, and one that holds no issue is paused :data:`GATEWAY_DRAINED` (#484); a draining
    gateway whose crews hold none and run no turn goes to Stop, named ``the drain asked by
    <who>``. A repository that could not be read holds."""
    from . import crew_store
    from .crew_runtime_supervision import revoke_crew_execution

    from .crew_runtime_session import _slot_key

    now = state()
    crews, complete = await asyncio.to_thread(partial(holdings, only_draining=not now["draining"]))
    running = {str(getattr(slot, "key", "")) for slot in _crew_slots(state_) if getattr(slot, "running", False)}
    for key, scope, crew, held in crews:
        if held or not crew.get("enabled", True):
            continue
        own = bool(str(crew.get("draining_since") or ""))
        # #484: the gateway's drain pauses each crew once it holds nothing, one after another; the
        # triage crew keeps working while the gateway drains (review of !413) and stops with its Stop.
        if not own and not (now["draining"] and not _is_triage_crew(crew)):
            continue
        if _slot_key(crew) in running:
            continue  # a turn that runs may still try to claim; the next pass pauses it (review of !413)
        reason = DRAINED if own else GATEWAY_DRAINED
        try:
            if own:
                done = await asyncio.to_thread(partial(crew_store.set_crew_paused_if, key.owner, key.repo,
                                                       str(crew.get("id")), True, reason, scope,
                                                       when=_still_idle(True)))
            else:
                # The gateway's pause is taken under the action lock Resume holds, and only while the
                # same drain still runs: a Resume between this pass's read and its write would miss the
                # pause and leave the crew paused on a running gateway (review of !508).
                async with _actions():
                    again = state()
                    if not again["draining"] or again["draining_at"] != now["draining_at"]:
                        continue
                    done = await asyncio.to_thread(partial(crew_store.set_crew_paused_if, key.owner, key.repo,
                                                           str(crew.get("id")), True, reason, scope,
                                                           when=_still_idle(False)))
        except Exception:  # noqa: BLE001 - the next pass tries again
            logger.warning("issue-radar-ee: could not pause the drained crew %s", crew.get("id"), exc_info=True)
            continue
        if done is None:
            continue  # its record changed since the pass read it; the next pass reads it again
        logger.warning("issue-radar-ee: crew %s holds no issue: %s, paused", crew.get("id"), reason)
        if state_ is not None:
            try:
                await revoke_crew_execution(state_, done, reason)
            except Exception:  # noqa: BLE001 - the watchdog revokes a paused crew too
                logger.warning("issue-radar-ee: could not stand down %s", crew.get("id"), exc_info=True)
    if not now["draining"] or not complete or any(held for *_rest, held in crews):
        return
    if any(getattr(slot, "running", False) for slot in _crew_slots(state_)):
        # A turn still running may be about to claim: the route refuses it while draining, so
        # Stop waits for a pass with no crew turn running (review of !413).
        return
    async with _actions():
        again = state()
        if not again["draining"] or again["draining_at"] != now["draining_at"]:
            return  # resumed, stopped or drained again meanwhile
        who = f"the drain asked by {again['draining_by']}"[:STOPPED_BY_MAX]
        await asyncio.to_thread(set_stopped, True, who)
        await _stand_down_all(state_)


async def drain(who: str) -> None:
    """Drain: one action at a time with Stop, Hard stop and Resume."""
    async with _actions():
        await asyncio.to_thread(set_draining, who)


async def shutdown(_app: Any = None) -> None:
    """The app's stop: no Hard stop wait outlives it."""
    _cancel_hard_task()


# --------------------------------------------------------------- the routes


def _answer(now: dict[str, Any], state_: Any = None) -> dict[str, Any]:
    """The gateway's state plus where it is kept, so a person can tell which gateway
    answered (#46). ``written`` false: no file yet, the factory runs."""
    from . import core_compat
    from .ee_layout import LAYOUTS

    p = _path()
    # ``layouts``: the installed-copy folders this build reads (#72); the upgrade's
    # pre-check for the move to .kcfactory/ asks for both.
    # ``merges`` (#568): how many repositories this gateway merges, ``None`` when the role
    # store cannot be read; the upgrade and the release update tell the first gateway by it.
    # ``migrated``: what the migration of the gateway-wide switches changed, or ``None``.
    return {**now, "file": str(p), "written": p.is_file(), "layouts": list(LAYOUTS),
            "finishing": finishing(state_), "hard_stop": core_compat.has_stop_slot_turn(), "held": None,
            "merges": merges_count(), "merger_accounts": merger_accounts_count(), "migrated": migrated()}


def get_state(state_: Any = None) -> dict[str, Any]:
    """``GET /gateway`` (``held`` is ``None`` here; :func:`_get_with_held` counts it)."""
    return _answer(state(), state_)


async def _get_with_held(state_: Any, running: bool = False) -> dict[str, Any]:
    """``GET /gateway`` with ``held``, the issues the crews hold, counted only while
    draining (#393): it reads every crew's ledger, so not on the event loop. ``running``
    (``?running=1``, #574): name what runs also while not stopped, for ``carrier stop --force``."""
    out = get_state(state_)
    if out.get("draining"):
        try:
            out["held"] = await asyncio.to_thread(held_count)
        except Exception:  # noqa: BLE001 - the line shows no count then
            logger.warning("issue-radar-ee: could not count the issues held", exc_info=True)
    if out.get("stopped") or running:
        # #574: `carrier stop` names what it waits for, and `--force` what it cuts.
        out["running"] = await running_now(state_)
    return out


async def running_now(state_: Any) -> dict[str, Any]:
    """What still runs (#574): ``{"crews": [{crew_id, name, number}], "steps": [{binding, step}]}``,
    the crews whose turn runs (named as a Hard stop names them, :func:`_crews_of`) and the
    steps that run, the old merger sweep as the step ``merger sweep``. Read while stopped only:
    the names read every connected repository's crews, so not on the event loop."""
    from . import ee_steps

    keys = {str(getattr(slot, "key", "")) for slot in _crew_slots(state_) if getattr(slot, "running", False)}
    try:
        named = await asyncio.to_thread(_crews_of, keys)
    except Exception:  # noqa: BLE001 - the ids from the slot keys still name them
        logger.warning("issue-radar-ee: could not name the crews that run", exc_info=True)
        named = []
    steps = [{"binding": b, "step": s} for b, s in sorted(ee_steps._running)]
    legacy = ee_steps._legacy
    if legacy is not None and not legacy.done():
        steps.append({"binding": "", "step": "merger sweep"})
    return {"crews": _with_unnamed(named, keys), "steps": steps}


def _parse(body: Any) -> tuple[str, dict[str, Any]]:
    """The op and its arguments, or ``SetupError`` 400."""
    from .ee_setup_routes import SetupError

    if isinstance(body, dict) and "draining" in body:
        via = body.get("via")
        if set(body) - {"draining", "via"} or body["draining"] is not True or via not in (None, "ee-config"):
            raise SetupError(400, "bad_request", "send {\"draining\": true}, with \"via\": \"ee-config\" or nothing; "
                                                 "Resume ({\"stopped\": false}) ends a drain")
        return "gateway_drain", {"via": via or "dashboard"}
    if isinstance(body, dict) and "stopped" in body:
        extra = set(body) - {"stopped", "hard", "via"}
        via = body.get("via")
        if extra or not isinstance(body["stopped"], bool) or via not in (None, "ee-config") \
                or ("hard" in body and (body["hard"] is not True or body["stopped"] is not True)):
            raise SetupError(400, "bad_request", "send {\"stopped\": true}, {\"stopped\": true, \"hard\": true} "
                                                 "or {\"stopped\": false}, with \"via\": \"ee-config\" or nothing")
        op = "gateway_resume" if not body["stopped"] else "gateway_hard_stop" if body.get("hard") else "gateway_stop"
        return op, {"via": via or "dashboard"}
    if isinstance(body, dict) and set(body) & set(ROLES):
        raise SetupError(400, "bad_request", ROLES_PER_REPOSITORY)
    raise SetupError(400, "bad_request", "send {\"stopped\": true}, {\"stopped\": true, \"hard\": true}, "
                                         "{\"stopped\": false} or {\"draining\": true}")


#: #568: the answer to a request for the gateway-wide triager or merger switch.
ROLES_PER_REPOSITORY = ("the triager and the merger are switched per repository, in its Merging and triage "
                        "block on the Setup page")


#: The core's subject for a local token with no owner (``core_local_token``): what
#: ``ee-config`` calls with. Not a name, so Stop names the OS user instead (#239).
LOCAL_APP_SUBJECT = "local-app"


#: #337: a dashboard Stop on a gateway whose person's code host login is not known.
DASHBOARD_PERSON = "the person signed in to the dashboard"


def _person_login() -> str | None:
    """The person's login on the code host: what their ``operator`` account signed in as at its
    last check (``ee_account_record``), when every operator account of this gateway names the same
    one; else ``None``."""
    try:
        from . import ee_account_record, ee_creds

        roles = ee_creds.load_roles()
        refs = {(f.get("roles") or {}).get("operator") for f in (roles.get("forges") or {}).values()
                if isinstance(f, dict)}
        refs |= {(b.get("roles") or {}).get("operator") for b in (roles.get("bindings") or {}).values()
                 if isinstance(b, dict)}
        logins = {str((ee_account_record.get(r).get("check") or {}).get("login") or "") for r in refs if r}
    except Exception:  # noqa: BLE001 - the line names the person then, never fails the Stop
        return None
    logins.discard("")
    return logins.pop() if len(logins) == 1 else None


def _who(request: Any, via: str) -> str:
    """Who stopped or resumed, as the stopped line shows it. A dashboard press names the
    signed-in person: the core's user when it names one, else (a local gateway's subject
    ``local-app``) the person's code host login (#337), never the machine's user. A terminal
    (``ee-config``) names the machine's user. The ``via`` suffix stays: the upgrade and the move
    tell their own Stop by ``via ee-config``."""
    user = request.get("user") if hasattr(request, "get") else None
    if not isinstance(user, str) or not user or user == LOCAL_APP_SUBJECT:
        user = None
        if via == "dashboard":
            user = _person_login() or DASHBOARD_PERSON
        if user is None:
            try:
                user = getpass.getuser()
            except Exception:  # noqa: BLE001
                user = "unknown"
    return f"{user} via {via}"[:STOPPED_BY_MAX]


async def handle(request: Any) -> Any:
    """``GET`` and ``PUT /gateway``: owner only, one audit line per change."""
    from aiohttp import web

    from . import ee_setup_routes as setup

    op = "gateway_get" if request.method == "GET" else "gateway_put"
    denied = await setup._gate(request, op)
    if denied is not None:
        return denied
    state_ = request.app.get("state")
    if request.method == "GET":
        return web.json_response(await _get_with_held(state_, request.query.get("running") == "1"))
    who = ""
    try:
        op, args = _parse(await setup._body(request))
        extra: dict[str, Any] = {}
        who = _who(request, args["via"])
        if op == "gateway_resume":
            await resume(request.app, who)
        elif op == "gateway_drain":
            await drain(who)
        else:
            extra = await stop(state_, who, hard=op == "gateway_hard_stop")
    except setup.SetupError as exc:
        setup._audit(op, "denied", error=exc.code, who=who)
        return setup._err(exc.status, exc.code, exc.message)
    except GatewayError as exc:
        setup._audit(op, "denied", error=exc.code, who=who)
        return setup._err(exc.status, exc.code, exc.message)
    except OSError as exc:
        setup._audit(op, "error", error="gateway_write_failed", who=who)
        return setup._err(500, "gateway_write_failed", f"the switch file could not be written ({type(exc).__name__})")
    setup._audit(op, "success", who=who)
    return web.json_response({**(await _get_with_held(state_)), **extra})
