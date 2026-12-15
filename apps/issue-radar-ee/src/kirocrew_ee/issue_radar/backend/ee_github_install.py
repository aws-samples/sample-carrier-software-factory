"""Finding and checking the installation of a GitHub App the pass created.
Contract: ``docs/modules/identities.md``, "GitHub Apps the app creates".

After "Create GitHub App" the person installs the App on the repository on
github.com. That cannot be done through an API, and the installation's ID is not
taken from any address the browser brings back (it can be made up). So while
the page polls ``GET /accounts/github/pass`` the gateway asks GitHub itself, as
the App: a JWT signed with the App's stored key, ``GET /app/installations``.

Rules this module keeps:

* An installation counts only when it is on the repository's owner, on selected
  repositories, and this repository is the only one selected. One on all
  repositories, or on other repositories too, is refused: nothing is written to
  the role store for it, and the pass says which (the person changes it on
  GitHub and the next poll reads it again).
* Only then is the ``github-app`` credential written (App ID, the installation
  ID GitHub gave, the key's reference), assigned to the role or crew on this
  repository's binding, and recorded as made by the app.
* The App's JWT and the installation token minted to list the repositories are
  used for these reads and dropped. Neither is stored, logged or returned.
* GitHub is asked at most once every few seconds per App, whatever the page does.
* What GitHub says now replaces what it said before: an App it refused a moment
  ago (its own signature, more permissions than asked) is asked about again on
  the next poll, so a clock that was off or a change the person made on GitHub
  is picked up without creating the App again.
* The merger's App is written only when its key is in the vault.

Nothing in this module was tried on github.com.
"""

from __future__ import annotations

import http.client
import json
import logging
import threading
import time
import urllib.error
from datetime import datetime, timezone
from typing import Any

from . import ee_account_create, ee_account_record, ee_connect, ee_creds, ee_github_return, identity
from . import ee_github_pass as gp
from . import ee_setup_routes as setup
from .ee_setup_routes import SetupError

logger = logging.getLogger(__name__)

#: GitHub is asked about one App at most this often.
POLL_SECS = 5.0
API = ee_creds.GITHUB_API
#: One look per binding at a time; a poll that finds one running does not wait for it.
_LOCKS: dict[str, threading.Lock] = {}
_LOCKS_LOCK = threading.Lock()
_LAST: dict[tuple[str, str], float] = {}


def _now_iso() -> str:
    return datetime.fromtimestamp(setup._now(), tz=timezone.utc).isoformat(timespec="seconds")


def _get(url: str, headers: dict[str, str]) -> tuple[int, Any]:
    """``(status, JSON)`` of a read on api.github.com; status 0 when GitHub did
    not answer. Nothing of the answer or the request goes into an error."""
    try:
        status, _headers, raw = setup._http_get(url, headers)
    except urllib.error.HTTPError as exc:
        return exc.code, None
    except (urllib.error.URLError, http.client.HTTPException, OSError, TimeoutError):
        return 0, None
    try:
        return status, json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return status, None


def _selected_repositories(installation_id: int, jwt: str) -> list[str] | None:
    """The full names of the repositories installation *installation_id* is on,
    or ``None`` when they could not be read. Read with an installation token
    made for this one read."""
    try:
        status, body = ee_creds._http_post(f"{API}/app/installations/{installation_id}/access_tokens",
                                           ee_creds.github_headers(jwt))
        token = json.loads(body).get("token") if status == 201 else None
    except (OSError, TimeoutError, ValueError, AttributeError):
        return None
    if not isinstance(token, str) or not token or not token.isascii() or any(c.isspace() for c in token):
        return None
    status, doc = _get(f"{API}/installation/repositories?per_page=100", ee_creds.github_headers(token))
    del token
    if status != 200 or not isinstance(doc, dict) or not isinstance(doc.get("repositories"), list):
        return None
    names = [str(r.get("full_name")) for r in doc["repositories"] if isinstance(r, dict) and isinstance(r.get("full_name"), str)]
    total = doc.get("total_count")
    if len(names) != len(doc["repositories"]) or (isinstance(total, int) and total != len(names)):
        return None  # a page of more, or an answer that is not what it says: not "exactly this repository"
    return names


def _judge(app: dict[str, Any], roles: dict[str, Any], owner: str, repo: str, role: str) -> dict[str, Any]:
    """What GitHub says about the App's installation now, as fields for its pass
    record (a field that is ``None`` is removed): ``{}`` when GitHub could not be
    read (the record stays as it is), else ``problem``, ``install`` and
    ``other_repos`` as they are now, or ``installation_id``."""
    key_ref = str(app["key_ref"])
    if key_ref not in roles["credentials"]:
        return {"problem": "key_missing"}  # the stored key was removed: this App cannot sign any more
    try:
        jwt = ee_creds._app_jwt(key_ref, {"app_id": app["app_id"], "private_key": key_ref}, roles, 300)
    except ee_creds.CredentialError:
        return {}  # the key cannot be read right now; the next poll tries again
    headers = ee_creds.github_headers(jwt)
    status, found = _get(f"{API}/app/installations?per_page=100", headers)
    if status == 401:
        # GitHub refuses the App's own signature: deleted there, not this key, or
        # this computer's clock is off. Said now, asked again on the next poll.
        return {"problem": "app_refused"}
    if status != 200 or not isinstance(found, list):
        return {}
    clear = {"problem": None, "install": None, "other_repos": None}
    found = [i for i in found if isinstance(i, dict)]
    if not found:
        status, asked = _get(f"{API}/app/installation-requests?per_page=100", headers)
        waiting = status == 200 and isinstance(asked, list) and len(asked) > 0
        return {**clear, "install": "waiting_owner" if waiting else None}
    mine = [i for i in found if str((i.get("account") or {}).get("login") or "").casefold() == owner.casefold()
            and isinstance(i.get("id"), int) and not isinstance(i.get("id"), bool) and i["id"] > 0]
    if len(mine) != 1 or len(found) != 1:
        # Installed somewhere else (too): not on this repository alone.
        others = sorted({str((i.get("account") or {}).get("login") or "another account") for i in found if i not in mine})
        return {**clear, "install": "refused_other_repo", "other_repos": others[:20]}
    if ee_github_return._more_than_asked(mine[0].get("permissions"), role):
        # Raised on GitHub after the App was created: not the App that was asked for.
        return {**clear, "problem": "permissions_differ"}
    if mine[0].get("repository_selection") != "selected":
        return {**clear, "install": "refused_all_repos"}
    names = _selected_repositories(mine[0]["id"], jwt)
    if names is None:
        return {}
    ours = f"{owner}/{repo}".casefold()
    if [n.casefold() for n in names] != [ours]:
        return {**clear, "install": "refused_other_repo",
                "other_repos": sorted(n for n in names if n.casefold() != ours)[:20]}
    return {**clear, "installation_id": mine[0]["id"]}


def _write_account(bid: str, want: dict[str, Any], app: dict[str, Any], installation_id: int) -> str | None:
    """Write the App's ``github-app`` credential and give it to the role (or the
    crew) on binding *bid*, in one read-check-write of the role store. Returns
    the reference, or ``None`` when the role has an account by now or the store
    refuses (the pass then stays as it is)."""
    crew = want.get("crew")
    key_ref = str(app["key_ref"])
    base = key_ref[:-len("-key")] if key_ref.endswith("-key") else f"{bid}-{want['role']}"
    made: list[str] = []

    def change(roles: dict[str, Any]) -> None:
        binding = roles["bindings"].get(bid)
        if binding is None or key_ref not in roles["credentials"]:
            raise SetupError(409, "config_invalid", "the repository or the App's key is gone")
        if ee_account_create._current(roles, bid, want["role"], crew["id"] if crew else None):
            raise SetupError(409, "config_invalid", "the role has an account by now")
        if want["role"] == identity.MERGER and roles["credentials"][key_ref].get("kind") not in ee_creds.CREW_HIDDEN_KINDS:
            # Whatever the pass file says: the merger's key is in the vault, or there is no merger.
            raise SetupError(409, "config_invalid", "the merger App's key is not in the vault")
        ref, _vault = ee_connect.fresh_ref(base, roles, vault=False)
        roles["credentials"][ref] = {"kind": "github-app", "app_id": int(app["app_id"]),
                                     "installation_id": int(installation_id), "private_key": key_ref}
        # On the repository's own binding: the App is installed on this one repository.
        holder, name = (binding.setdefault("crews", {}), crew["id"]) if crew else (binding.setdefault("roles", {}), want["role"])
        holder[name] = ref
        setup._check_refs_host(roles, {ref}, setup.GITHUB_HOST)
        made.append(ref)

    try:
        setup._mutate(change)
    except SetupError as exc:
        logger.warning("issue-radar-ee: a GitHub App's account was not written (%s)", exc.code)
        return None
    ref = made[0]
    ee_account_record.record_created(ref, created_by="app")
    return ref


def _lock_of(bid: str) -> threading.Lock:
    with _LOCKS_LOCK:
        return _LOCKS.setdefault(bid, threading.Lock())


def look(roles: dict[str, Any], bid: str) -> None:
    """Ask GitHub about every App of binding *bid* that is created and has no
    account yet (each at most every :data:`POLL_SECS`), and write what it says
    into the pass; an installation on this repository alone becomes the role's
    account. Never raises: a poll that cannot read GitHub changes nothing. A
    poll that finds another one at work on the same repository does nothing."""
    try:
        binding, owner, repo = gp._github_binding(roles, bid)
    except SetupError:
        return
    lock = _lock_of(bid)
    if not lock.acquire(blocking=False):
        return
    try:
        with gp._LOCK:
            apps = dict((gp._read()["bindings"].get(bid) or {}).get("apps") or {})
        for want in gp.wanted(roles, bid):
            app = apps.get(want["key"])
            if not isinstance(app, dict) or not app.get("app_id") or not isinstance(app.get("key_ref"), str):
                continue  # not created, or created and not usable (no key was stored)
            if app.get("installation_id") and app.get("ref") in roles["credentials"]:
                continue  # it is the role's account
            mark = (bid, want["key"])
            if time.monotonic() - _LAST.get(mark, -POLL_SECS) < POLL_SECS:
                continue
            _LAST[mark] = time.monotonic()
            try:
                found = _judge(app, roles, owner, repo, want["role"])
                if not found:
                    continue
                if "installation_id" in found:
                    ref = _write_account(bid, want, app, found["installation_id"])
                    if ref is None:
                        continue
                    found["ref"] = ref
                    roles = setup._load()
                    try:  # the login and what the App may do, for the Accounts page; the account stands without it
                        setup.verify_credential(ref, {"forge": binding["forge"]})
                    except Exception as exc:  # noqa: BLE001
                        logger.warning("issue-radar-ee: %s was made but its first check failed (%s)", ref, type(exc).__name__)
                else:
                    # No account (any more): what an earlier look wrote for one is dropped.
                    found = {"installation_id": None, "ref": None, **found}
                if all(app.get(name) == value for name, value in found.items()):
                    continue  # nothing new: the pass file is not written on every poll
                key = want["key"]

                def put(doc: dict[str, Any], key: str = key, found: dict[str, Any] = found) -> None:
                    record = gp.app_record(doc, bid, key)
                    record.update(at=_now_iso(), **found)
                    for name in [n for n, v in record.items() if v is None]:
                        del record[name]

                gp.change(put)
            except Exception as exc:  # noqa: BLE001 - one App failing must not stop the page or the others
                logger.error("issue-radar-ee: reading a GitHub App's installation failed (%s)", type(exc).__name__)
    finally:
        lock.release()
