"""What is known about each account besides its credential: ``accounts.json``.

A sibling of ``roles.json`` (0600), keyed by credential reference. It holds who
made the account (the app or the person), when, the code host's own ID of an
access token the app created, the last check of the account on its code host,
successful or not, and what the account was last used as. It never holds a
token or a key.

It is a file of its own, not fields of the credential record, because that
record is hashed for the token caches (``ee_creds._spec_hash``) and ``PUT
/credentials`` keeps the known fields only. An entry goes away with its
credential and whenever the credential's secret or source changes
(``ee_setup_routes._forget_login``), like the kept token scope.

Only the gateway writes this file (credential verify and the account routes),
so one lock inside the process is enough.

shortcut: an entry is tied to the reference, not to the secret; a secret changed
outside the app (a file replaced by hand, another value in the environment or the
vault) keeps its entry until the account is checked again.
"""

from __future__ import annotations

import contextlib
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import ee_creds

FILE = "accounts.json"
#: What a check reads about an account. Kept from the last successful check when a later one fails.
FACTS = ("login", "name", "kind", "scope", "scoped_to", "expires_at", "scopes", "access")
CREATED_BY = ("app", "person")
#: What the code host says about an account is kept only as short text.
MAX_TEXT = 256
MAX_ITEMS = 64

_LOCK = threading.Lock()
# How often each reference was forgotten since this process started: a check that
# was running while the secret changed must not be kept for the new secret.
_GENERATION: dict[str, int] = {}


def generation(ref: str) -> int:
    """Take this before a check reads the secret, and give it to :func:`record_check`."""
    with _LOCK:
        return _GENERATION.get(ref, 0)


def path() -> Path:
    return ee_creds.roles_path().with_name(FILE)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read() -> dict[str, dict[str, Any]]:
    """Every entry by credential reference. A missing or damaged file is no entries:
    the accounts then read as never checked, which a check puts right."""
    try:
        doc = json.loads(path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    refs = doc.get("refs") if isinstance(doc, dict) else None
    if not isinstance(refs, dict):
        return {}
    return {str(ref): entry for ref, entry in refs.items() if isinstance(entry, dict)}


def get(ref: str) -> dict[str, Any]:
    return read().get(ref) or {}


def _read_to_change() -> dict[str, dict[str, Any]]:
    """The entries, for a writer (under the lock). A file that is there but cannot
    be read as entries is moved aside (``accounts.json.damaged``) rather than
    written over: it may be the only place that has an app-made token's ID."""
    p = path()
    if p.exists():
        try:
            ok = isinstance(json.loads(p.read_text(encoding="utf-8")).get("refs"), dict)
        except (OSError, ValueError, AttributeError):
            ok = False
        if not ok:
            with contextlib.suppress(OSError):
                os.replace(p, p.with_name(FILE + ".damaged"))
    return read()


def _fact(value: Any) -> Any:
    """A fact as it is kept: short text, or a short list of short texts; else nothing."""
    if isinstance(value, str):
        return value if 0 < len(value) <= MAX_TEXT else None
    if isinstance(value, list):
        return [v for v in value[:MAX_ITEMS] if isinstance(v, str) and 0 < len(v) <= MAX_TEXT]
    return None


def _write(refs: dict[str, dict[str, Any]]) -> None:
    ee_creds._write_private(path(), json.dumps({"version": 1, "refs": refs}, indent=2, sort_keys=True) + "\n")


def record_created(ref: str, *, created_by: str = "app", token_id: int | None = None,
                   created_at: str | None = None) -> None:
    """Note who made the account behind *ref* and when (now, unless *created_at*).

    *token_id* is the code host's own ID of the access token, for an account the
    app created, so that it can be revoked there later. Call this after the
    secret is stored: storing a secret drops the entry of the secret before it.
    Raises ``OSError`` when the file cannot be written."""
    if created_by not in CREATED_BY:
        raise ValueError(f"created_by must be one of {', '.join(CREATED_BY)}")
    if token_id is not None and (isinstance(token_id, bool) or not isinstance(token_id, int)):
        raise ValueError("token_id must be the code host's numeric ID of the token")
    with _LOCK:
        refs = _read_to_change()
        entry = refs.setdefault(ref, {})
        entry.update(created_by=created_by, created_at=created_at or _now())
        entry.pop("token_id", None)
        if token_id is not None:
            entry["token_id"] = token_id
        _write(refs)


def record_check(ref: str, *, host: str, ok: bool, code: str | None = None,
                 facts: dict[str, Any] | None = None, generation: int | None = None) -> None:
    """Keep the outcome of a check of *ref* on *host*: when, whether the account
    signs in, the error code when it does not, and what was read about it
    (:data:`FACTS`, as short text only). A failed check keeps the facts of the last
    good one on the same host, so the list can still say which account it is that
    stopped working. With *generation* (:func:`generation`, taken before the check
    read the secret) nothing is kept when the reference was forgotten since: the
    check was of a secret that is no longer there."""
    check: dict[str, Any] = {"at": _now(), "ok": bool(ok), "host": host}
    if code:
        check["code"] = code
    with _LOCK:
        if generation is not None and generation != _GENERATION.get(ref, 0):
            return
        refs = _read_to_change()
        entry = refs.setdefault(ref, {})
        old = entry.get("check") if isinstance(entry.get("check"), dict) else {}
        kept = old if not ok and old.get("host") == host else {}
        for name in FACTS:
            value = _fact((facts or {}).get(name) if ok else kept.get(name))
            if value is not None:
                check[name] = value
        entry["check"] = check
        _write(refs)


def record_uses(uses: dict[str, dict[str, Any]], known: set[str] | None = None) -> None:
    """Keep what each account is used as (``{role, crew?, host}`` by reference), so
    the Accounts list can still name an account that nothing uses any more. One
    write for all of them, and none when nothing changed. With *known* (every
    credential reference there is), entries of references that are gone are dropped."""
    with _LOCK:
        refs = _read_to_change()
        changed = False
        for ref, use in uses.items():
            entry = refs.get(ref) if isinstance(refs.get(ref), dict) else {}
            old = entry.get("use") if isinstance(entry.get("use"), dict) else {}
            crew = use.get("crew")
            if isinstance(crew, dict):
                was = old.get("crew") if isinstance(old.get("crew"), dict) else {}
                # The crew's name is the owner's text: kept short like every other. When
                # the crew store no longer names the crew, the name it had is kept.
                name = _fact(crew.get("name"))
                if (not name or name == crew.get("id")) and was.get("id") == crew.get("id") and was.get("name"):
                    name = was["name"]
                use = {**use, "crew": {"id": crew.get("id"), "name": name or crew.get("id")}}
            if old != use:
                refs[ref] = {**entry, "use": use}
                changed = True
        for ref in [r for r in refs if known is not None and r not in known]:
            del refs[ref]
            changed = True
        if changed:
            _write(refs)


def record_use(ref: str, use: dict[str, Any]) -> None:
    """:func:`record_uses` for one account."""
    record_uses({ref: use})


def forget(ref: str) -> None:
    """*ref*'s secret or source changed, or it is gone: who made it and its last check no longer hold."""
    with _LOCK:
        _GENERATION[ref] = _GENERATION.get(ref, 0) + 1
        refs = _read_to_change()
        entry = refs.pop(ref, None)
        if entry is None:
            return
        # What the account is used as is not about its secret: it stays (and goes with
        # the credential itself, see record_uses).
        if isinstance(entry, dict) and isinstance(entry.get("use"), dict) and set(entry) != {"use"}:
            refs[ref] = {"use": entry["use"]}
        elif isinstance(entry, dict) and set(entry) == {"use"}:
            return
        _write(refs)
