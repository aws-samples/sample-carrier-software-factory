"""Redmine as the ISSUE tracker of a repository whose CODE lives elsewhere (EE, U2/U3).

Implements the issue half of the provider contract (the same function names and
row shapes ``gitlab_client`` returns), so every existing caller -- the dashboard
issue list, the crew watcher's answer/mention/new-work sweeps, the detail pane --
reads Redmine without knowing it. Merge requests, CI and merge stay on the code
host: :class:`TrackedClient` routes each call to the right side.

Mapping:

* number      -> Redmine issue id (global, so one issue can feed several repos).
* labels      -> the multi-value custom field named ``Labels``.
* repos       -> the multi-value custom field named ``Repos`` (U3): an issue is in a
                 repository's list when ``Repos`` names it, or when ``Repos`` is empty
                 and the repository is the binding's ``primary``.
* open/closed -> Redmine's ``is_closed`` status flag; close writes ``closed_status``.
* author/actor-> the Redmine LOGIN (journal users are resolved to logins, so the
                 crew sweep can tell the app's own accounts from a person).

Credentials (U1): ``keys`` maps a role to a credential reference in ``roles.json``,
read through ``ee_creds`` (#6), or to the absolute path of a file holding that
role's API key (the older form). A reference the broker cannot read refuses the
call. Crews and the merger fall back to ``automation``, never to ``operator``.

Config: ``<app data>/trackers.json``::

    {"<code host>/<owner>/<repo>": {"kind": "redmine", "url": "http://127.0.0.1:3000",
       "project": "shop", "primary": true,
       "keys": {"operator": "rm-operator", "automation": "/path/rm-automation.key"}}}
"""

from __future__ import annotations

import functools
import json
import logging
import os
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from .errors import ProviderCliError, ProviderNotFoundError

_logger = logging.getLogger(__name__)
TIMEOUT = 20
#: Redmine labels carry no colour. Hex WITHOUT '#', the shape every provider
#: normaliser returns (the UI prepends the '#').
LABEL_COLOR = "6699cc"
_PAGE = 100
_lock = threading.Lock()


# ── configuration ───────────────────────────────────────────────────────────


#: Set by the ``ee-tracker`` shim (``ee_tracker.shim_main``) from its own
#: ``shims.json``, so a crew's environment never picks the files it reads.
TRACKERS_FILE: Path | None = None
ROLES_FILE: Path | None = None


def _trackers_file() -> Path:
    if TRACKERS_FILE is not None:
        return TRACKERS_FILE
    override = os.environ.get("IR_EE_TRACKERS", "")
    if override:
        return Path(override)
    from .store import APP_NAME, app_data_dir

    return app_data_dir(APP_NAME) / "trackers.json"


def load_bindings() -> dict[str, dict[str, Any]]:
    try:
        raw = json.loads(_trackers_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return (
        {k: v for k, v in raw.items() if isinstance(k, str) and isinstance(v, dict)}
        if isinstance(raw, dict)
        else {}
    )


def binding_for(host: str, owner: str, repo: str) -> dict[str, Any] | None:
    b = load_bindings().get(f"{host}/{owner}/{repo}")
    return b if b and b.get("kind") == "redmine" else None


def _key(binding: dict[str, Any]) -> str:
    from . import identity

    keys = binding.get("keys") or {}
    role = identity.current_role()
    path = keys.get(role) or keys.get(identity.AUTOMATION) or ""
    from . import ee_creds

    if ee_creds.REF_RE.match(path):
        # A credential reference (#6), read through the broker. A reference
        # name has no "/" and no ".", so it can never be a key file path; one the
        # broker cannot read (unknown, a broken roles.json, a bad file mode) refuses
        # the call instead of sending it with no key. A key file path is read as
        # before; only no key configured at all sends an anonymous request.
        host = urllib.parse.urlparse(str(binding.get("url") or "")).hostname or ""
        try:
            return ee_creds.token(path, for_host=host, roles_file=ROLES_FILE or ee_creds.roles_path()).value.strip()
        except ee_creds.CredentialError as exc:
            # Like the GitLab refusal: the detail to the log, the caller (maybe a
            # crew) gets only the role and the code.
            _logger.warning("issue-radar-ee: Redmine call refused for %s: %s", role, exc.message)
            hint = ee_creds.NOT_CARRIED_HINT if exc.code == "credential_not_carried" else ""
            raise ProviderCliError(f"Redmine call refused for {role} ({exc.code}){hint}") from None
    if not path:
        return ""
    try:
        return Path(path).read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        raise ProviderCliError(f"Redmine call refused for {role}: its key file cannot be read") from None


# ── transport ───────────────────────────────────────────────────────────────


def _call(
    binding: dict[str, Any],
    method: str,
    path: str,
    *,
    params: dict | None = None,
    body: Any = None,
) -> Any:
    url = binding["url"].rstrip("/") + path
    if params:
        url += "?" + urllib.parse.urlencode(params, doseq=True)
    headers = {"Accept": "application/json", "X-Redmine-API-Key": _key(binding)}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    from . import ee_creds

    try:
        # Never follow a redirect: urllib would copy X-Redmine-API-Key to the Location.
        with ee_creds.open_no_redirect(req, timeout=TIMEOUT) as resp:
            raw = resp.read().decode("utf-8", "replace")
    except ee_creds.RedirectRefused as exc:
        raise ProviderCliError(f"redmine {method} {path} failed: HTTP {exc.code}, {exc.reason}") from None
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise ProviderNotFoundError(f"redmine {path}: not found") from None
        raise ProviderCliError(
            f"redmine {method} {path} failed: HTTP {exc.code}"
        ) from None
    except (urllib.error.URLError, OSError) as exc:
        raise ProviderCliError(f"redmine {method} {path} failed: {exc}") from None
    return json.loads(raw) if raw.strip() else {}


#: Per-Redmine schema caches. Bindings are re-read from disk on every call, so a
#: cache on the binding dict would never be hit.
_FIELDS: dict[str, dict[str, int]] = {}
_STATUS_CLOSED: dict[str, dict[str, bool]] = {}


def _fields(binding: dict[str, Any]) -> dict[str, int]:
    with _lock:
        cache = _FIELDS.setdefault(binding["url"], {})
        if cache:
            return cache
    from . import identity

    # The field schema is admin-readable only; read it as the app, never as the
    # person whose request happened to need it.
    with identity.acting_as(identity.AUTOMATION):
        data = _call(binding, "GET", "/custom_fields.json")
    for cf in data.get("custom_fields") or []:
        if cf.get("name") in ("Labels", "Repos"):
            cache[cf["name"]] = int(cf["id"])
    return cache


_LOGINS: dict[tuple[str, int], str] = {}


def _login(binding: dict[str, Any], user: dict | None) -> str:
    if not isinstance(user, dict) or user.get("id") is None:
        return ""
    uid = int(user["id"])
    k = (binding["url"], uid)
    if k not in _LOGINS:
        from . import identity

        try:
            with identity.acting_as(identity.AUTOMATION):
                _LOGINS[k] = str(
                    _call(binding, "GET", f"/users/{uid}.json")["user"].get("login")
                    or ""
                )
        except Exception:  # noqa: BLE001 - fall back to the display name
            _LOGINS[k] = str(user.get("name") or "")
    return _LOGINS[k]


def _cf(issue: dict, fid: int | None) -> list[str]:
    for cf in issue.get("custom_fields") or []:
        if fid is not None and cf.get("id") == fid:
            val = cf.get("value")
            if isinstance(val, list):
                return [str(v) for v in val if v]
            return [str(val)] if val else []
    return []


def _iso(ts: object) -> str | None:
    return ts if isinstance(ts, str) else None


# ── reads ───────────────────────────────────────────────────────────────────


_PROJECT_IDS: dict[tuple[str, str], int] = {}


def project_id(binding: dict[str, Any]) -> int | None:
    """The numeric id of the binding's Redmine project (cached per Redmine)."""
    k = (binding["url"], str(binding.get("project") or ""))
    if k not in _PROJECT_IDS:
        from . import identity

        with identity.acting_as(identity.AUTOMATION):
            data = _call(binding, "GET", f"/projects/{urllib.parse.quote(k[1], safe='')}.json")
        pid = (data.get("project") or {}).get("id")
        if not isinstance(pid, int):
            return None
        _PROJECT_IDS[k] = pid
    return _PROJECT_IDS[k]


def in_binding_project(binding: dict[str, Any], issue: dict[str, Any]) -> bool:
    """Whether *issue* (a :func:`get_issue_detail` row) is in the binding's project."""
    pid = issue.get("project_id")
    return isinstance(pid, int) and pid == project_id(binding)


def issue_in_repo(binding: dict[str, Any], issue: dict[str, Any], slug: str) -> bool:
    """*issue* belongs to repository *slug* of this binding: in the binding's
    project, and named in ``Repos`` (or ``Repos`` empty and the binding primary)."""
    if not in_binding_project(binding, issue):
        return False
    repos = issue.get("repos") or []
    return slug in repos if repos else bool(binding.get("primary"))


def _in_repo(binding: dict[str, Any], issue: dict, slug: str) -> bool:
    repos = _cf(issue, _fields(binding).get("Repos"))
    if repos:
        return slug in repos
    return bool(binding.get("primary"))


def _norm(binding: dict[str, Any], raw: dict) -> dict:
    f = _fields(binding)
    closed = bool((raw.get("status") or {}).get("is_closed"))
    return {
        "number": raw.get("id"),
        "title": raw.get("subject") or "",
        "url": f"{binding['url'].rstrip('/')}/issues/{raw.get('id')}",
        "labels": _cf(raw, f.get("Labels")),
        "repos": _cf(raw, f.get("Repos")),
        "comments": 0,
        "reactions": 0,
        "thumbs_up": 0,
        "author_association": None,
        "updated_at": _iso(raw.get("updated_on")),
        "created_at": _iso(raw.get("created_on")),
        "state": "closed" if closed else "open",
        "author": _login(binding, raw.get("author")),
        "assignees": [_login(binding, raw.get("assigned_to"))]
        if raw.get("assigned_to")
        else [],
        "body": raw.get("description") or "",
        "tracker": "redmine",
        # Redmine issue ids are global across projects: callers that take a number
        # from outside (``ee-tracker``, an MR's ``Redmine #n``) check it is this
        # binding's project (:func:`in_binding_project`).
        "project_id": (raw.get("project") or {}).get("id"),
    }


def _list(
    binding: dict[str, Any], slug: str, status: str, *, sort: str, limit: int | None
) -> list[dict]:
    out: list[dict] = []
    offset = 0
    while True:
        data = _call(
            binding,
            "GET",
            "/issues.json",
            params={
                "project_id": binding["project"],
                "status_id": status,
                "sort": sort,
                "limit": _PAGE,
                "offset": offset,
            },
        )
        rows = data.get("issues") or []
        out.extend(_norm(binding, r) for r in rows if _in_repo(binding, r, slug))
        offset += len(rows)
        if (
            not rows
            or offset >= int(data.get("total_count") or 0)
            or (limit and len(out) >= limit)
        ):
            break
    return out[:limit] if limit else out


def list_open_issues(binding, owner, repo, **_kw) -> list[dict]:
    return _list(binding, f"{owner}/{repo}", "open", sort="updated_on:desc", limit=None)


def list_open_issues_first_page(binding, owner, repo, **_kw) -> list[dict]:
    return _list(
        binding, f"{owner}/{repo}", "open", sort="updated_on:desc", limit=_PAGE
    )


def list_closed_issues(binding, owner, repo, **_kw) -> list[dict]:
    return _list(
        binding, f"{owner}/{repo}", "closed", sort="updated_on:desc", limit=_PAGE
    )


def list_recent_open_issues(binding, owner, repo, limit: int = 30, **_kw) -> list[dict]:
    return _list(
        binding,
        f"{owner}/{repo}",
        "open",
        sort="created_on:desc",
        limit=max(1, int(limit)),
    )


def list_repo_labels(binding, owner, repo, **_kw) -> list[dict]:
    from . import identity

    with identity.acting_as(identity.AUTOMATION):
        data = _call(binding, "GET", "/custom_fields.json")
    for cf in data.get("custom_fields") or []:
        if cf.get("name") == "Labels":
            return [
                {"name": v.get("value"), "color": LABEL_COLOR, "description": ""}
                for v in cf.get("possible_values") or []
                if v.get("value")
            ]
    return []


def get_issue_detail(binding, owner, repo, number, **_kw) -> dict:
    raw = _call(binding, "GET", f"/issues/{int(number)}.json")["issue"]
    row = _norm(binding, raw)
    row["labels"] = [
        {"name": n, "color": LABEL_COLOR, "description": ""} for n in row["labels"]
    ]
    row.update(
        {
            "state_reason": None,
            "closed_at": _iso(raw.get("closed_on")),
            "closed_by": None,
            "locked": False,
            "milestone": None,
            "reactions": None,
        }
    )
    return row


def get_ref_summary(binding, owner, repo, number, **_kw) -> dict:
    d = get_issue_detail(binding, owner, repo, number)
    return {**d, "is_pr": False}


def list_issue_timeline(binding, owner, repo, number, **_kw) -> list[dict]:
    raw = _call(
        binding, "GET", f"/issues/{int(number)}.json", params={"include": "journals"}
    )["issue"]
    lab_id = str(_fields(binding).get("Labels") or "")
    events: list[dict] = []
    for j in raw.get("journals") or []:
        actor = _login(binding, j.get("user"))
        at = _iso(j.get("created_on"))
        if (j.get("notes") or "").strip():
            events.append(
                {
                    "kind": "comment",
                    "actor": actor,
                    "created_at": at,
                    "body": j["notes"],
                    "author_association": None,
                    "reactions": None,
                    "id": str(j.get("id")),
                }
            )
        for d in j.get("details") or []:
            if d.get("property") == "cf" and str(d.get("name")) == lab_id:
                old, new = d.get("old_value"), d.get("new_value")
                if old and not new:
                    events.append(
                        {
                            "kind": "unlabeled",
                            "actor": actor,
                            "created_at": at,
                            "label": {"name": old, "color": LABEL_COLOR},
                        }
                    )
                elif new and not old:
                    events.append(
                        {
                            "kind": "labeled",
                            "actor": actor,
                            "created_at": at,
                            "label": {"name": new, "color": LABEL_COLOR},
                        }
                    )
            elif d.get("property") == "attr" and d.get("name") == "status_id":
                # The shape the GitLab normalizer emits for a state event, so the
                # detail pane renders "closed" / "reopened" rather than a bare row.
                closed = _status_closed(binding)
                was, now = (
                    closed.get(str(d.get("old_value"))),
                    closed.get(str(d.get("new_value"))),
                )
                if now and not was:
                    events.append(
                        {
                            "kind": "closed",
                            "actor": actor,
                            "created_at": at,
                            "state_reason": None,
                            "commit_id": None,
                        }
                    )
                elif was and not now:
                    events.append(
                        {"kind": "reopened", "actor": actor, "created_at": at}
                    )
    return events


def _status_closed(binding: dict[str, Any]) -> dict[str, bool]:
    """Redmine status id -> whether it is a closed status, cached on the binding."""
    cache = _STATUS_CLOSED.get(binding["url"])
    if cache:
        return cache
    from . import identity

    with identity.acting_as(identity.AUTOMATION):
        data = _call(binding, "GET", "/issue_statuses.json")
    cache = {
        str(s.get("id")): bool(s.get("is_closed"))
        for s in data.get("issue_statuses") or []
    }
    _STATUS_CLOSED[binding["url"]] = cache
    return cache


def list_thread_comments(
    binding, owner, repo, number, *, pr: bool = False, limit: int = 50, **_kw
) -> list[dict]:
    if pr:
        return []
    rows = [
        e
        for e in list_issue_timeline(binding, owner, repo, number)
        if e["kind"] == "comment"
    ]
    return [
        {
            "id": e["id"],
            "actor": e["actor"],
            "created_at": e["created_at"],
            "body": e["body"][:4000],
        }
        for e in rows
    ][-limit:]


def derive_members(issues: list[dict]) -> list[dict]:
    seen: dict[str, dict] = {}
    for i in issues:
        for login in [i.get("author"), *(i.get("assignees") or [])]:
            if login and login not in seen:
                seen[login] = {"login": login}
    return list(seen.values())


# ── writes ──────────────────────────────────────────────────────────────────


def _put_issue(binding, number: int, issue: dict) -> None:
    _call(binding, "PUT", f"/issues/{int(number)}.json", body={"issue": issue})


def _set_labels(binding, number: int, labels: list[str]) -> list[dict]:
    fid = _fields(binding).get("Labels")
    _put_issue(
        binding, number, {"custom_fields": [{"id": fid, "value": labels or [""]}]}
    )
    return [{"name": n, "color": LABEL_COLOR, "description": ""} for n in labels]


def add_issue_labels(binding, owner, repo, number, labels, **_kw) -> list[dict]:
    raw = _call(binding, "GET", f"/issues/{int(number)}.json")["issue"]
    cur = _cf(raw, _fields(binding).get("Labels"))
    return _set_labels(binding, number, cur + [lab for lab in labels if lab not in cur])


def remove_issue_label(binding, owner, repo, number, label, **_kw) -> list[dict]:
    raw = _call(binding, "GET", f"/issues/{int(number)}.json")["issue"]
    cur = _cf(raw, _fields(binding).get("Labels"))
    return _set_labels(binding, number, [lab for lab in cur if lab != label])


def set_issue_repos(binding, number: int, repos: list[str]) -> None:
    """U3: which repositories one tracker issue spans (written by triage)."""
    fid = _fields(binding).get("Repos")
    _put_issue(
        binding, number, {"custom_fields": [{"id": fid, "value": repos or [""]}]}
    )


def set_issue_state(
    binding, owner, repo, number, state, state_reason=None, **_kw
) -> dict:
    status = (
        binding.get("closed_status", 5)
        if state == "closed"
        else binding.get("open_status", 1)
    )
    _put_issue(binding, number, {"status_id": int(status)})
    return {"state": state, "state_reason": None}


def add_issue_comment(binding, owner, repo, number, body, **_kw) -> dict:
    _put_issue(binding, number, {"notes": body})
    return {"ok": True}


def get_current_login(binding, **_kw) -> str | None:
    try:
        return (
            str(_call(binding, "GET", "/users/current.json")["user"].get("login") or "")
            or None
        )
    except ProviderCliError:
        return None


ISSUE_METHODS = (
    "list_open_issues",
    "list_open_issues_first_page",
    "list_closed_issues",
    "list_recent_open_issues",
    "list_repo_labels",
    "get_issue_detail",
    "get_ref_summary",
    "list_issue_timeline",
    "list_thread_comments",
    "add_issue_labels",
    "remove_issue_label",
    "set_issue_state",
    "add_issue_comment",
)


class TrackedClient:
    """The code host's client, with the ISSUE half answered by a separate tracker.

    Every name in :data:`ISSUE_METHODS` goes to Redmine with the binding prepended;
    everything else (merge requests, CI, merge, repo access, members) is the code
    host's. ``derive_members`` is the code host's too: members are who can push.
    """

    def __init__(self, code_client: Any, binding: dict[str, Any]) -> None:
        self._code = code_client
        self._binding = binding

    def __getattr__(self, name: str) -> Any:
        if name in ISSUE_METHODS:
            fn = globals()[name]
            return functools.partial(fn, self._binding)
        return getattr(self._code, name)
