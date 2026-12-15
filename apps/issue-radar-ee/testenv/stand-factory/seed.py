"""Seed a GitLab for the Issue Radar EE e2e (design v0.1, T9). Standard library only.

Run through ``testenv/stand-seed.sh`` (README.md next to this file). Every step reads
first and changes only what differs from the wanted state, so a second run reports
no change.

Who does what, as on a real GitLab:

* the instance admin only creates the people's accounts (``ee-owner``, ``ee-operator``,
  ``ee-reporter``) with their tokens, the groups ``ee-probe`` and ``ee-trial`` (the
  life-cycle trial's throwaway projects, with no group access token), and makes
  ``ee-owner`` the Owner of both;
* ``ee-owner`` (the team lead), as group Owner, does everything else: the machine
  roles (automation, crew Alpha, triager, merger) are GROUP ACCESS TOKENS of the
  group, each with its own bot account; the projects, their settings, protection and
  factory files (through a merge request ``ee-owner`` merges).

``ee-owner``'s token is the seed's own: it is kept in its own 0600 file next to the
output folder (``--owner-token-file``), never in the gateway's secrets.yaml. The
gateway's ``operator`` is ``ee-operator``, a Developer: enough to approve.

Tokens are written only to ``<out>/secrets.yaml`` (0600) and never printed. A token
that has to be replaced is never revoked silently: a copy of secrets.yaml on
another gateway may still use it. It is reported and revoked only with
``--revoke-old``.
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
import os
import re
import secrets
import stat
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]

# The merger is the one-file build of kirocrew-factory-installer (merger/bundle.py writes
# merger/factory-merger.py there), copied byte for byte from its branch beta/ee-v0.1 at the
# commit below. A copy that differs is refused, so a hand edit cannot reach the stand
# unnoticed. To update: copy the file from a newer installer commit, then change both lines.
MERGER_SOURCE = "kirocrew-factory-installer 6338b73bffc06e0a4ab6c5a97b19621ede891b0e merger/factory-merger.py"
MERGER_SHA256 = "ad71459fb0b86bb21e72d141d67f183a5f79525f940bc4a7ae0bea3becd46abd"

GUEST, REPORTER, DEVELOPER, MAINTAINER, OWNER = 10, 20, 30, 40, 50
GROUP = "ee-probe"
# The life-cycle trial's repositories (docs/designs/lifecycle-stand.md): a group of its own,
# without the role tokens of GROUP, which reach every project in it.
TRIAL_GROUP = "ee-trial"
TRIAL_NOTE = "Issue Radar EE life-cycle trial repositories (testenv/trial/trial-repo.sh)"
SCOPES = ["api"]  # `api` covers Git over HTTP too; the access level is what limits a role

# People: secrets.yaml key -> account, group access level. Their tokens are
# personal access tokens.
HUMANS = {
    "owner": ("ee-owner", OWNER),  # the team lead; its token stays with the seed (OWNER_KEY)
    "operator": ("ee-operator", DEVELOPER),
    "reporter": ("ee-reporter", REPORTER),
}
# Machines: secrets.yaml key -> group access token access level.
BOTS = {
    "automation": DEVELOPER,
    "crew_alpha": DEVELOPER,
    "triager": REPORTER,
    "merger": MAINTAINER,
}
NAMES = {"ee-owner": "EE Owner", "ee-operator": "EE Operator", "ee-reporter": "EE Reporter"}
# The one role whose token never goes into a gateway's secrets.yaml.
OWNER_KEY = "owner"
# The accounts the first version of this seed made for the machine roles. They
# are migrated: their project memberships are removed and they are blocked.
OLD_MACHINE_USERS = ["ee-automation", "ee-crew-alpha", "ee-triager", "ee-merger"]
# What marks an account as this seed's own: it adopts no account a person made.
SEED_NOTE = "Issue Radar EE test account (testenv/stand-seed.sh)"
LABELS = {"tier::1": "#428BCA"}
SEED_TITLE = "Seed the factory for Issue Radar EE (testenv/stand-seed.sh)"
SEED_BRANCH = "ee-seed/"
# (short name, binding id, project path, old path it is moved from)
PROJECTS = [("calc", "stand-calc", f"{GROUP}/calc", None),
            ("kaboo", "beta-kaboo", f"{GROUP}/ka-boo", "ee-beta/ka-boo"),
            # calc2, calc3: the two repositories of the Redmine multi-repo e2e (T15), same
            # content as calc; calc itself stays on GitLab issues for the other scenarios
            ("calc2", "stand-calc2", f"{GROUP}/calc2", None),
            ("calc3", "stand-calc3", f"{GROUP}/calc3", None)]


class SeedError(Exception):
    pass


def log(kind: str, what: str) -> None:
    print(f"{kind:8} {what}", flush=True)


class Tally:
    def __init__(self):
        self.changes = 0
        self.violations = 0
        self.warnings = 0

    def change(self, what: str) -> None:
        self.changes += 1
        log("change", what)

    def violation(self, what: str) -> None:
        self.violations += 1
        log("FAIL", what)

    def warn(self, what: str) -> None:
        self.warnings += 1
        log("WARN", what)


class GitLab:
    """One account's view of the API. Several share one :class:`Tally`."""

    def __init__(self, url: str, token: str, tally: Tally | None = None):
        self.url = url.rstrip("/")
        self.api = self.url + "/api/v4"
        self.token = token
        self.tally = tally or Tally()
        self.username = ""

    def call(self, method: str, path: str, body: dict | None = None, *, token: str | None = None,
             ok404: bool = False, raw: bool = False):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.api + path, data=data, method=method, headers={
            "PRIVATE-TOKEN": token or self.token, "Content-Type": "application/json"})
        try:
            with _OPENER.open(req, timeout=60) as resp:
                text = resp.read()
        except urllib.error.HTTPError as e:
            if e.code == 404 and ok404:
                return None
            detail = e.read()[:300].decode("utf-8", "replace")
            raise SeedError(f"{method} {path}: HTTP {e.code} {detail}") from None
        except urllib.error.URLError as e:
            raise SeedError(f"{method} {path}: {e.reason}") from None
        if raw:
            return text
        return json.loads(text) if text.strip() else {}

    def pages(self, path: str) -> list:
        out, page = [], 1
        sep = "&" if "?" in path else "?"
        while True:
            chunk = self.call("GET", f"{path}{sep}per_page=100&page={page}")
            out += chunk
            if len(chunk) < 100:
                return out
            page += 1

    def as_user(self, token: str) -> GitLab:
        other = type(self)(self.url, token, self.tally)
        other.username = other.call("GET", "/user")["username"]
        return other

    def upload(self, path: str, name: str, data: bytes, ctype: str) -> dict:
        """POST *data* as the one file of a multipart form (GitLab's uploads API)."""
        boundary = "ee-seed-" + hashlib.sha256(data).hexdigest()[:24]
        body = b"".join([
            f"--{boundary}\r\n".encode(),
            f'Content-Disposition: form-data; name="file"; filename="{name}"\r\n'.encode(),
            f"Content-Type: {ctype}\r\n\r\n".encode(), data, f"\r\n--{boundary}--\r\n".encode()])
        req = urllib.request.Request(self.api + path, data=body, method="POST", headers={
            "PRIVATE-TOKEN": self.token, "Content-Type": f"multipart/form-data; boundary={boundary}"})
        try:
            with _OPENER.open(req, timeout=60) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as e:
            raise SeedError(f"POST {path}: HTTP {e.code} {e.read()[:300].decode('utf-8', 'replace')}") from None
        except urllib.error.URLError as e:
            raise SeedError(f"POST {path}: {e.reason}") from None

    def change(self, what: str) -> None:
        self.tally.change(what)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would carry the token to another address: refuse it."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise SeedError(f"{req.get_method()} {req.full_url}: the forge answered {code}, a redirect to "
                        f"{urllib.parse.urlparse(newurl).netloc}; use that address as --url")


_OPENER = urllib.request.build_opener(_NoRedirect)


def enc(path: str) -> str:
    return urllib.parse.quote(path, safe="")


# ---------- inputs

def check_url(url: str) -> str | None:
    """Why *url* may not carry a token, or None. Plain http only to the loopback."""
    u = urllib.parse.urlparse(url)
    if u.scheme == "https" and u.hostname:
        return None
    if u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost", "::1"):
        return None
    return f"{url}: use https (plain http only to 127.0.0.1 or localhost)"


def read_admin_token(env: dict[str, str]) -> str:
    """GITLAB_TOKEN, or the content of GITLAB_TOKEN_FILE, which must be the user's own 0600/0400 file."""
    if env.get("GITLAB_TOKEN"):
        return env["GITLAB_TOKEN"].strip()
    path = env.get("GITLAB_TOKEN_FILE", "")
    if not path:
        return ""
    st = os.stat(path)
    if stat.S_IMODE(st.st_mode) not in (0o600, 0o400) or st.st_uid != os.getuid():
        raise SeedError(f"GITLAB_TOKEN_FILE {path} must be your own file with mode 0600 or 0400")
    return Path(path).read_text().strip()


def check_out(out: Path, home: Path) -> str | None:
    """Why *out* may not hold secrets.yaml, or None. The app reads a config's secrets
    only from a folder with no hidden component below home (identities.md), and the
    seed makes the folder private, so it must not be a shared or system folder."""
    try:
        out.relative_to(REPO_ROOT)
        return f"{out} is inside the repository"
    except ValueError:
        pass
    if out == home or out in home.parents or str(out) in ("/tmp", "/private/tmp", "/var/tmp"):
        return f"{out} is home, above it or a shared temp folder"
    try:
        rel = out.relative_to(home)
    except ValueError:
        rel = out
    if any(part.startswith(".") for part in rel.parts):
        return f"{out} has a hidden folder in its path; the app does not read secrets from there"
    if out.exists() and stat.S_IMODE(out.stat().st_mode) & 0o077:
        return f"{out} exists and is not private (chmod 700 it, or choose a new folder)"
    return None


# ---------- secrets.yaml (one `key: "value"` line per secret, other lines kept)

LINE_RE = re.compile(r'^([A-Za-z0-9_]+):\s*"?([^"\s#]*)"?\s*$')


def read_secrets(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    out = {}
    for line in path.read_text().splitlines():
        m = LINE_RE.match(line)
        if m:
            out[m.group(1)] = m.group(2)
    return out


def write_secrets(path: Path, values: dict[str, str]) -> None:
    """Set *values* in *path*, keeping every other line. The new text goes into a
    0600 temporary file next to it that replaces the old one, so a failed write
    never loses the file's other secrets."""
    lines = path.read_text().splitlines() if path.exists() else [
        "# Issue Radar EE role tokens for the seeded test projects (testenv/stand-seed.sh).",
        "# Private: 0600, never commit. Keys match the credentials in the <binding>.yaml next to it."]
    left = dict(values)
    for i, line in enumerate(lines):
        m = LINE_RE.match(line)
        if m and m.group(1) in left:
            lines[i] = f'{m.group(1)}: "{left.pop(m.group(1))}"'
    lines += [f'{k}: "{v}"' for k, v in left.items()]
    tmp = path.with_name(path.name + ".tmp")
    if tmp.exists():
        tmp.unlink()
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w") as f:
            f.write("\n".join(lines) + "\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def days_left_ok(exp: str | None, today: dt.date, min_days: int) -> bool:
    return bool(exp) and dt.date.fromisoformat(exp) - today >= dt.timedelta(days=min_days)


def token_ok(info: dict | None, user_id: int, scopes: list[str], today: dt.date, min_days: int) -> bool:
    """Whether a personal token's self-description fits the person: active, the
    right user, exactly the wanted scopes, at least *min_days* left."""
    if not info or not info.get("active") or info.get("revoked") or info.get("user_id") != user_id:
        return False
    if sorted(info.get("scopes") or []) != sorted(scopes):
        return False
    return days_left_ok(info.get("expires_at"), today, min_days)


def group_token_ok(rec: dict | None, name: str, level: int, today: dt.date, min_days: int) -> bool:
    """Whether a group access token record (``GET /groups/:id/access_tokens/:id``)
    is this seed's token of that role: its name, access level, scopes, active, days left."""
    if not rec or not rec.get("active") or rec.get("revoked") or rec.get("name") != name:
        return False
    if rec.get("access_level") != level or sorted(rec.get("scopes") or []) != sorted(SCOPES):
        return False
    return days_left_ok(rec.get("expires_at"), today, min_days)


def handle_older(tally: Tally, others: list[dict], what: str, revoke: Callable[[dict], None],
                 revoke_old: bool) -> None:
    """Older active tokens of a role: a copy of secrets.yaml on another gateway may
    use one, so they are revoked only on request."""
    for t in others:
        if revoke_old:
            revoke(t)
            tally.change(f"older {what} #{t['id']} revoked (--revoke-old)")
        else:
            tally.warn(f"older {what} #{t['id']} is still active (until {t.get('expires_at')}); once every "
                       "gateway has the new secrets.yaml, run again with --revoke-old")


# ---------- people

def seed_owned(user: dict, *, legacy: bool = False) -> bool:
    """An account this seed made: its note says so. *legacy*: also the first seed's
    accounts, made before the note, by their <name>@example.invalid address. That is
    used only to block old machine accounts; a person's account is adopted only
    with the note, because anyone may register such an address where sign-up is open."""
    if user.get("note") == SEED_NOTE:
        return True
    return legacy and (user.get("email") or "") == f"{user['username']}@example.invalid"


def find_user(gl: GitLab, username: str) -> dict | None:
    found = [u for u in gl.call("GET", f"/users?username={enc(username)}") if u["username"] == username]
    return found[0] if found else None


def ensure_human(gl: GitLab, username: str) -> dict:
    user = find_user(gl, username)
    if user:
        if not seed_owned(user):
            raise SeedError(f"user {username} exists and was not made by this seed; use another GitLab or rename it")
        if user.get("state") != "active":
            raise SeedError(f"user {username} exists but is {user.get('state')}; unblock it by hand")
        if user.get("is_admin"):
            raise SeedError(f"user {username} is an admin; the test people must not be")
        log("ok", f"user {username}")
        return user
    pw = secrets.token_urlsafe(24) + "aA1!"  # set a password in the UI to sign in; it is not kept
    user = gl.call("POST", "/users", {"username": username, "name": NAMES[username],
                                      "email": f"{username}@example.invalid", "password": pw,
                                      "skip_confirmation": True, "note": SEED_NOTE,
                                      "projects_limit": 0, "can_create_group": False})
    gl.change(f"user {username} created")
    return user


def create_longest(gl: GitLab, path: str, body: dict, days: list[int], today: dt.date) -> dict:
    """POST a token with the first lifetime in *days* the instance accepts. Past its
    maximum GitLab answers 400 (group tokens) or 422 "Expiration date must be
    before ..." (personal tokens, whose limit is counted from the server's clock);
    any other refusal is passed on."""
    err = None
    for d in days:
        try:
            return gl.call("POST", path, {**body, "expires_at": (today + dt.timedelta(days=d)).isoformat()})
        except SeedError as e:
            text = str(e)
            if not ("HTTP 400" in text or ("HTTP 422" in text and "xpir" in text)):
                raise
            err = e
    raise err or SeedError(f"could not create {body.get('name')}")


def ensure_human_token(gl: GitLab, role: str, user: dict, current: str | None, days: list[int], min_days: int,
                       save: Callable[[str, str], None], revoke_old: bool) -> str:
    """The person's personal access token, issued by the admin (on a real GitLab the
    person creates it in their own settings). Replaced when it does not fit; the
    replaced one is kept active unless --revoke-old."""
    name = f"ee-seed-{role}"
    today = dt.date.today()
    keep_id, token = None, current
    if current:
        try:
            info = gl.call("GET", "/personal_access_tokens/self", token=current)
        except SeedError:
            info = None  # revoked, expired or from another GitLab
        if token_ok(info, user["id"], SCOPES, today, min_days):
            log("ok", f"token {name} ({user['username']}, until {info['expires_at']})")
            keep_id = info["id"]
    if keep_id is None:
        new = create_longest(gl, f"/users/{user['id']}/personal_access_tokens", {"name": name, "scopes": SCOPES},
                             days, today)
        gl.change(f"token {name} issued for {user['username']} (api, until {new['expires_at']})")
        save(role, new["token"])
        keep_id, token = new["id"], new["token"]
    others = [t for t in gl.pages(f"/personal_access_tokens?user_id={user['id']}&state=active")
              if t["name"] == name and t["id"] != keep_id]
    handle_older(gl.tally, others, f"token {name} of {user['username']}",
                 lambda t: gl.call("DELETE", f"/personal_access_tokens/{t['id']}"), revoke_old)
    return token


def ensure_group(gl: GitLab, path: str, projects: set[str]) -> dict:
    """The seed's group. Its tokens reach every project in it (the merger's as
    Maintainer), so an existing group is used only when it holds no project but
    *projects* and no subgroup; it is then marked as the seed's (description)."""
    group = gl.call("GET", f"/groups/{enc(path)}", ok404=True)
    if group is None:
        group = gl.call("POST", "/groups", {"name": path, "path": path, "visibility": "private",
                                            "description": SEED_NOTE})
        gl.change(f"group {path} created")
        return group
    other = sorted({p["path_with_namespace"] for p in gl.pages(f"/groups/{group['id']}/projects?include_subgroups=true")}
                   - projects)
    subs = [g["full_path"] for g in gl.pages(f"/groups/{group['id']}/subgroups")]
    if other or subs:
        raise SeedError(f"group {path} also holds {', '.join(other + subs)}; the role tokens would reach "
                        "them too. Move them out or use another GitLab")
    if group.get("description") != SEED_NOTE:
        gl.call("PUT", f"/groups/{group['id']}", {"description": SEED_NOTE})
        gl.change(f"group {path}: marked as the seed's group")
    else:
        log("ok", f"group {path}")
    return group


def ensure_trial_group(gl: GitLab, owner: dict) -> dict:
    """The life-cycle trial's group (``docs/designs/lifecycle-stand.md``, "Where the trial's
    repositories live"): private, made by the admin (``ee-owner`` cannot create groups),
    ``ee-owner`` its Owner, who makes and deletes its ``trial-<id>`` projects
    (``testenv/trial/trial-repo.sh``). It has no group access token: one would reach every
    trial project before any install, so an install there would prove nothing. An existing
    group is taken only when it holds nothing but ``trial-*`` projects."""
    group = gl.call("GET", f"/groups/{enc(TRIAL_GROUP)}", ok404=True)
    if group is None:
        group = gl.call("POST", "/groups", {"name": TRIAL_GROUP, "path": TRIAL_GROUP, "visibility": "private",
                                            "description": TRIAL_NOTE})
        gl.change(f"group {TRIAL_GROUP} created")
    else:
        if group.get("description") != TRIAL_NOTE:
            other = sorted(p["path_with_namespace"] for p in gl.pages(f"/groups/{group['id']}/projects?include_subgroups=true")
                           if not p["path_with_namespace"].startswith(f"{TRIAL_GROUP}/trial-"))
            subs = [g["full_path"] for g in gl.pages(f"/groups/{group['id']}/subgroups")]
            if other or subs:
                raise SeedError(f"group {TRIAL_GROUP} also holds {', '.join(other + subs)}; it is not the trial's. "
                                "Move them out or use another GitLab")
            gl.call("PUT", f"/groups/{group['id']}", {"description": TRIAL_NOTE})
            gl.change(f"group {TRIAL_GROUP}: marked as the trial's group")
        else:
            log("ok", f"group {TRIAL_GROUP}")
        if group.get("visibility") not in (None, "private"):
            gl.call("PUT", f"/groups/{group['id']}", {"visibility": "private"})
            gl.change(f"group {TRIAL_GROUP}: made private")
    ensure_group_member(gl, group, owner, OWNER)
    tokens = [t["name"] for t in gl.pages(f"/groups/{group['id']}/access_tokens?state=active") if t.get("active")]
    if tokens:
        gl.tally.violation(f"group {TRIAL_GROUP} has group access tokens ({', '.join(sorted(tokens))}): they reach "
                           "every trial project before any install; revoke them")
    return group


def ensure_group_member(gl: GitLab, group: dict, user: dict, level: int) -> None:
    gid, where = group["id"], f"group {group['full_path']}: {user['username']}"
    m = gl.call("GET", f"/groups/{gid}/members/{user['id']}", ok404=True)
    if m is None:
        gl.call("POST", f"/groups/{gid}/members", {"user_id": user["id"], "access_level": level})
        gl.change(f"{where} added with access {level}")
    elif m["access_level"] != level:
        gl.call("PUT", f"/groups/{gid}/members/{user['id']}", {"access_level": level})
        gl.change(f"{where} access {m['access_level']} -> {level}")
    else:
        log("ok", f"{where} access {level}")


# ---------- machines: group access tokens, made by the group Owner

def ensure_bot_token(op: GitLab, group: dict, role: str, level: int, current: str | None, days: list[int],
                     min_days: int, save: Callable[[str, str], None], revoke_old: bool) -> tuple[str, str]:
    """The role's group access token and its bot's username. *days* are tried in
    order (the longest the instance allows comes first)."""
    gid, name = group["id"], f"ee-seed-{role}"
    today = dt.date.today()
    keep, token = None, current
    if current:
        try:
            info = op.call("GET", "/personal_access_tokens/self", token=current)
            rec = op.call("GET", f"/groups/{gid}/access_tokens/{info['id']}", ok404=True)
        except SeedError:
            rec = None  # a personal token of the first seed, revoked, or another group's
        if group_token_ok(rec, name, level, today, min_days):
            keep = rec
            log("ok", f"group token {name} (access {level}, until {rec['expires_at']})")
    if keep is None:
        new = create_longest(op, f"/groups/{gid}/access_tokens",
                             {"name": name, "scopes": SCOPES, "access_level": level}, days, today)
        op.change(f"group token {name} created (access {level}, api, until {new['expires_at']})")
        save(role, new["token"])
        keep, token = new, new["token"]
    others = [t for t in op.pages(f"/groups/{gid}/access_tokens?state=active")
              if t["name"] == name and t["id"] != keep["id"] and t.get("active")]
    handle_older(op.tally, others, f"group token {name}",
                 lambda t: op.call("DELETE", f"/groups/{gid}/access_tokens/{t['id']}"), revoke_old)
    bot = op.call("GET", f"/users/{keep['user_id']}")["username"]
    return token, bot


def bot_usernames(op: GitLab, group: dict, role: str, *, active_only: bool) -> list[str]:
    """Bot accounts of the ee-seed-<role> group tokens, sorted. *active_only*: the
    ones that can still act (every one of them belongs in factory.yml, so a gateway
    on an older copy of secrets.yaml keeps being recognised); otherwise revoked ones
    too (a revoked token's bot can linger as a member until GitLab removes it)."""
    out = set()
    for t in op.pages(f"/groups/{group['id']}/access_tokens"):
        if t["name"] == f"ee-seed-{role}" and (t.get("active") or not active_only):
            user = op.call("GET", f"/users/{t['user_id']}", ok404=True)
            if user:
                out.add(user["username"])
    return sorted(out)


# ---------- projects

def ensure_project(op: GitLab, admin: GitLab, path: str, old: str | None, *, readme: bool) -> tuple[dict, bool]:
    proj = op.call("GET", f"/projects/{enc(path)}", ok404=True)
    if proj and proj.get("path_with_namespace") == path:
        log("ok", f"project {path}")
        return proj, False
    if old:
        # Migration from the first seed: the project moves into the group whose
        # tokens the roles use. Moving between namespaces is an admin's job here.
        moved = admin.call("GET", f"/projects/{enc(old)}", ok404=True)
        if moved and moved.get("path_with_namespace") == old:
            group = op.call("GET", f"/groups/{enc(path.rsplit('/', 1)[0])}")
            admin.call("PUT", f"/projects/{moved['id']}/transfer", {"namespace": group["id"]})
            admin.change(f"project {old} moved to {path}")
            return op.call("GET", f"/projects/{moved['id']}"), False
    ns, name = path.rsplit("/", 1)
    group = op.call("GET", f"/groups/{enc(ns)}")
    proj = op.call("POST", "/projects", {"name": name, "path": name, "namespace_id": group["id"],
                                         "visibility": "private", "initialize_with_readme": readme,
                                         "default_branch": "main", "auto_devops_enabled": False})
    op.change(f"project {path} created")
    return proj, True


def ensure_settings(gl: GitLab, proj: dict) -> None:
    if proj.get("auto_devops_enabled"):
        gl.call("PUT", f"/projects/{proj['id']}", {"auto_devops_enabled": False})
        gl.change(f"{proj['path_with_namespace']}: Auto DevOps turned off")


def drop_direct_members(gl: GitLab, proj: dict, usernames: set[str]) -> None:
    """The seed's own accounts act through the group (people) or as bots: remove
    their direct project memberships (left by the first seed)."""
    for m in gl.pages(f"/projects/{proj['id']}/members"):
        if m["username"] in usernames:
            gl.call("DELETE", f"/projects/{proj['id']}/members/{m['id']}")
            gl.change(f"{proj['path_with_namespace']}: direct member {m['username']} removed")


def check_maintainers(gl: GitLab, proj: dict, allowed: set[str], prune: bool) -> None:
    """Only the merger's bot may merge into main besides people (the humans of
    factory.yml and admins): any other member at Maintainer or above fails the run.
    With --prune a direct member is lowered to Developer."""
    pid, where = proj["id"], proj["path_with_namespace"]
    for m in gl.pages(f"/projects/{pid}/members/all"):
        if m["access_level"] < MAINTAINER or m["username"] in allowed:
            continue
        direct = gl.call("GET", f"/projects/{pid}/members/{m['id']}", ok404=True)
        if prune and direct and direct["access_level"] >= MAINTAINER:
            gl.call("PUT", f"/projects/{pid}/members/{m['id']}", {"access_level": DEVELOPER})
            gl.change(f"{where}: {m['username']} access {m['access_level']} -> {DEVELOPER}")
        else:
            how = "direct; --prune lowers it to Developer" if direct else "inherited from the group; fix it there"
            gl.tally.violation(f"{where}: {m['username']} has access {m['access_level']} and can merge into main ({how})")


def protection_ok(pb: dict | None) -> bool:
    if not pb:
        return False
    push = sorted(a["access_level"] for a in pb.get("push_access_levels") or [])
    merge = sorted(a["access_level"] for a in pb.get("merge_access_levels") or [])
    return push == [0] and merge == [MAINTAINER] and not pb.get("allow_force_push")


def ensure_protection(gl: GitLab, proj: dict) -> None:
    """main: push no one, merge Maintainers, no force push. GitLab Free cannot edit
    the access levels of a rule, so a rule that differs is replaced; if the new rule
    is refused the error says main is unprotected."""
    pid, where = proj["id"], proj["path_with_namespace"]
    for attempt in (1, 2):
        pb = gl.call("GET", f"/projects/{pid}/protected_branches/main", ok404=True)
        if protection_ok(pb):
            if attempt == 1:
                log("ok", f"{where}: main protected (push: no one, merge: Maintainers)")
                return
            break
        if pb:
            gl.call("DELETE", f"/projects/{pid}/protected_branches/main")
        try:
            gl.call("POST", f"/projects/{pid}/protected_branches",
                    {"name": "main", "push_access_level": 0, "merge_access_level": MAINTAINER, "allow_force_push": False})
            break
        except SeedError as e:
            # A new project: GitLab adds its default protection of main a moment after
            # the read above (seen on calc3), so the POST meets "already exists".
            # Read it again and replace it once.
            if attempt == 1 and "409" in str(e):
                continue
            raise SeedError(f"{where}: main is UNPROTECTED, protect it by hand: {e}") from None
    gl.change(f"{where}: main protected (push: no one, merge: Maintainers)")


#: Attachments of each calc project, for UI checks of a page that shows GitLab files
#: (docs/dev-and-test.md, "Test gateway for a UI fix"). A crew may not upload a file
#: of its machine, so the seed, which a person runs, does it once.
ATTACHMENTS_FILE = "attachments.json"
ATTACHMENTS = {"picture": ("e2e-picture.png", "image/png"), "file": ("e2e-sync.log", "text/plain")}
_UPLOAD_URL = re.compile(r"/uploads/[0-9a-f]{32}/[A-Za-z0-9._-]{1,255}")


def attachment_bytes(kind: str) -> bytes:
    """The seed's own test files, made here: a 480x180 PNG (a page with one red row) or a short log."""
    if kind == "file":
        return b"12:00:01 sync start\n12:00:02 item 2 dropped: offline\n12:00:03 sync failed\n"
    import struct
    import zlib

    w, h = 480, 180

    def px(x: int, y: int) -> tuple[int, int, int]:
        if 16 <= y < 46:
            return (60, 110, 200)
        if 16 <= x < w - 16 and 64 <= y < 104:
            return (225, 230, 238)
        if 16 <= x < w - 16 and 116 <= y < 156:
            return (210, 60, 60)
        return (250, 250, 252)

    raw = b"".join(b"\x00" + b"".join(bytes(px(x, y)) for x in range(w)) for y in range(h))

    def chunk(t: bytes, d: bytes) -> bytes:
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def ensure_attachments(gl: GitLab, proj: dict, out: Path) -> None:
    """One picture and one log file uploaded to *proj*, their `/uploads/<secret>/<file>`
    paths in `<out>/attachments.json` (no secret: anyone who reads the project reads them).
    A path that still answers is kept."""
    path = out / ATTACHMENTS_FILE
    try:
        have = json.loads(path.read_text()) if path.exists() else {}
    except ValueError:
        have = {}
    name = proj["path_with_namespace"]
    mine = dict(have.get(name) or {})
    for kind, (filename, ctype) in ATTACHMENTS.items():
        url = mine.get(kind)
        if isinstance(url, str) and _UPLOAD_URL.fullmatch(url) and gl.call(
                "GET", f"/projects/{proj['id']}{url}", raw=True, ok404=True) is not None:
            log("ok", f"{name}: attachment {kind} {url}")
            continue
        up = gl.upload(f"/projects/{proj['id']}/uploads", filename, attachment_bytes(kind), ctype)
        mine[kind] = up["url"]
        gl.change(f"{name}: attachment {kind} uploaded ({up['url']})")
    have[name] = mine
    path.write_text(json.dumps(have, indent=2, sort_keys=True) + "\n")


def ensure_labels(gl: GitLab, proj: dict) -> None:
    have = {lb["name"] for lb in gl.pages(f"/projects/{proj['id']}/labels")}
    for name, color in LABELS.items():
        if name in have:
            log("ok", f"{proj['path_with_namespace']}: label {name}")
        else:
            gl.call("POST", f"/projects/{proj['id']}/labels", {"name": name, "color": color})
            gl.change(f"{proj['path_with_namespace']}: label {name} created")


def ensure_files(gl: GitLab, proj: dict, files: dict[str, str], wait_secs: int = 120) -> None:
    """Bring every file of *files* onto main: the ones missing or different go into
    one commit on a branch ``ee-seed/<hash>``, merged through a merge request by the
    group Owner. main's protection is never lifted."""
    pid, where = proj["id"], proj["path_with_namespace"]
    actions = []
    for path, text in files.items():
        have = gl.call("GET", f"/projects/{pid}/repository/files/{enc(path)}/raw?ref=main", ok404=True, raw=True)
        if have is None:
            actions.append({"action": "create", "file_path": path, "content": text})
        elif have.decode("utf-8", "replace") != text:
            actions.append({"action": "update", "file_path": path, "content": text})
        else:
            log("ok", f"{where}: {path}")
    if not actions:
        return
    branch = SEED_BRANCH + hashlib.sha256(json.dumps(actions, sort_keys=True).encode()).hexdigest()[:12]
    # A run that failed half way may have left a seed branch and its merge request.
    for mr in gl.pages(f"/projects/{pid}/merge_requests?state=opened&target_branch=main"):
        if mr["source_branch"].startswith(SEED_BRANCH):
            gl.call("PUT", f"/projects/{pid}/merge_requests/{mr['iid']}", {"state_event": "close"})
            gl.change(f"{where}: stale seed merge request !{mr['iid']} closed")
    for b in gl.pages(f"/projects/{pid}/repository/branches?search=^{enc(SEED_BRANCH)}"):
        if b["name"].startswith(SEED_BRANCH):
            gl.call("DELETE", f"/projects/{pid}/repository/branches/{enc(b['name'])}")
            gl.change(f"{where}: stale seed branch {b['name']} deleted")
    c = gl.call("POST", f"/projects/{pid}/repository/commits",
                {"branch": branch, "start_branch": "main", "commit_message": SEED_TITLE, "actions": actions})
    mr = gl.call("POST", f"/projects/{pid}/merge_requests",
                 {"source_branch": branch, "target_branch": "main", "title": SEED_TITLE,
                  "description": "Files from testenv/stand-factory in issue-radar-ee, merged by the seed.",
                  "remove_source_branch": True})
    deadline = time.monotonic() + wait_secs
    while True:  # GitLab checks mergeability in the background
        state = gl.call("GET", f"/projects/{pid}/merge_requests/{mr['iid']}")
        status = state.get("detailed_merge_status") or state.get("merge_status")
        if status in ("mergeable", "can_be_merged"):
            break
        if status not in ("checking", "unchecked", "preparing", "approvals_syncing", "ci_still_running") \
                or time.monotonic() > deadline:
            raise SeedError(f"{where}: seed merge request !{mr['iid']} is {status}; merge or close it by hand")
        time.sleep(2)
    merged = gl.call("PUT", f"/projects/{pid}/merge_requests/{mr['iid']}/merge",
                     {"sha": c["id"], "should_remove_source_branch": True})
    if merged.get("state") != "merged":
        raise SeedError(f"{where}: seed merge request !{mr['iid']} is {merged.get('state')} after merge")
    gl.change(f"{where}: !{mr['iid']} merged ({c['short_id']}: "
              + ", ".join(f"{a['action']} {a['file_path']}" for a in actions) + ")")


def push_source(gl: GitLab, proj: dict, src: str, ref: str) -> None:
    """Push *ref* of the git repository *src* (a path or URL) as main of an empty
    project, as *gl*'s account. The token goes in an HTTP header through git's
    environment, never on a command line, and git may not follow a redirect with it."""
    if proj.get("default_branch") and gl.call("GET", f"/projects/{proj['id']}/repository/branches/main", ok404=True):
        log("ok", f"{proj['path_with_namespace']}: main exists, source not pushed")
        return
    if not src:
        raise SeedError(f"{proj['path_with_namespace']} has no main; pass --kaboo-src")
    basic = base64.b64encode(f"{gl.username}:{gl.token}".encode()).decode()
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_COUNT": "3",
           "GIT_CONFIG_KEY_0": "http.extraHeader", "GIT_CONFIG_VALUE_0": f"Authorization: Basic {basic}",
           "GIT_CONFIG_KEY_1": "credential.helper", "GIT_CONFIG_VALUE_1": "",
           "GIT_CONFIG_KEY_2": "http.followRedirects", "GIT_CONFIG_VALUE_2": "false"}
    with tempfile.TemporaryDirectory() as tmp:
        def git(*args: str, auth: bool = False) -> str:
            r = subprocess.run(["git", *args], cwd=tmp, env=env if auth else None,
                               capture_output=True, text=True, timeout=600, check=False)
            if r.returncode:
                raise SeedError(f"git {args[0]} failed: {r.stderr.strip()[-300:]}")
            return r.stdout.strip()
        git("init", "-q", "--bare", ".")
        git("fetch", "-q", "--no-tags", src, ref)
        sha = git("rev-parse", "FETCH_HEAD^{commit}")
        git("push", "-q", f"{gl.url}/{proj['path_with_namespace']}.git", f"{sha}:refs/heads/main", auth=True)
    gl.call("PUT", f"/projects/{proj['id']}", {"default_branch": "main"})
    gl.change(f"{proj['path_with_namespace']}: {ref} ({sha[:12]}) pushed as main")


def render(text: str, values: dict[str, str]) -> str:
    for k, v in values.items():
        text = text.replace("{{" + k + "}}", v)
    left = re.findall(r"\{\{\w+\}\}", text)
    if left:
        raise SeedError(f"template placeholders left: {sorted(set(left))}")
    return text


def factory_files(url: str, host: str, project: str, crew_bots: list[str], triager_bots: list[str]) -> dict[str, str]:
    merger = (HERE / "factory" / "factory-merger.py").read_bytes()
    if hashlib.sha256(merger).hexdigest() != MERGER_SHA256:
        raise SeedError(f"factory/factory-merger.py is not the build from {MERGER_SOURCE}")
    v = {"url": url, "host": host, "project": project, "project_enc": enc(project),
         "crew_bots": ", ".join(crew_bots), "triager_bots": ", ".join(triager_bots)}
    return {
        "factory.yml": render((HERE / "factory.yml.in").read_text(), v),
        "factory/factory-merger.py": merger.decode(),
        "factory/triage-prompt.md": render((HERE / "factory" / "triage-prompt.md.in").read_text(), v),
        # The built-in merger's rule, for the Redmine multi-repo variant (stand-redmine.sh).
        ".issue-radar-ee/merge.yml": (HERE / "merge.yml").read_text(),
    }


def write_config(out: Path, binding: str, url: str, host: str, project: str) -> None:
    text = render((HERE / "ee-config.example.yaml").read_text(),
                  {"url": url, "host": host, "binding": binding, "project": project})
    path = out / f"{binding}.yaml"
    if path.exists() and path.read_text() == text:
        log("ok", f"config {path}")
        return
    path.write_text(text)
    os.chmod(path, 0o644)
    log("wrote", f"config {path}")


def check_owner_file(path: Path, out: Path) -> str | None:
    """Why *path* may not hold the group Owner's token, or None: never in the folder
    a gateway reads secrets from, never in the repository, a plain name."""
    if path.parent == out or out in path.parents:
        return f"{path} is inside {out}, where a gateway reads secrets from"
    try:
        path.relative_to(REPO_ROOT)
        return f"{path} is inside the repository"
    except ValueError:
        pass
    if path.exists() and (stat.S_IMODE(path.stat().st_mode) & 0o077 or path.stat().st_uid != os.getuid()):
        return f"{path} must be your own file with mode 0600"
    return None


def read_private_line(path: Path) -> str:
    return path.read_text().strip()


def write_private_line(path: Path, value: str) -> None:
    """One secret in a new 0600 file, renamed into place."""
    tmp = path.with_name(path.name + ".tmp")
    if tmp.exists():
        tmp.unlink()
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(value + "\n")
    os.replace(tmp, path)


def write_expiry(out: Path, op: GitLab, admin: GitLab, group: dict, people: dict[str, dict]) -> None:
    """<out>/tokens.txt: the seed's active tokens and until when (no secret in it)."""
    rows = sorted((t["name"], str(t["access_level"]), t["expires_at"] or "", t["id"])
                  for t in op.pages(f"/groups/{group['id']}/access_tokens?state=active")
                  if t["name"].startswith("ee-seed-") and t.get("active"))
    for role, user in people.items():
        rows += sorted((t["name"], user["username"], t["expires_at"] or "", t["id"])
                       for t in admin.pages(f"/personal_access_tokens?user_id={user['id']}&state=active")
                       if t["name"] == f"ee-seed-{role}")
    text = ("# Active tokens of the seed (testenv/stand-seed.sh): name, group access level or person, "
            "expires, id\n" + "".join(f"{n}\t{lvl}\t{exp}\t#{tid}\n" for n, lvl, exp, tid in rows))
    path = out / "tokens.txt"
    if not path.exists() or path.read_text() != text:
        path.write_text(text)
        log("wrote", f"token expiry list {path}")


def migrate_old_users(admin: GitLab, projects: list[dict]) -> None:
    """The first seed's machine accounts: no project membership, blocked (not deleted,
    so their history stays readable). Only accounts this seed made are touched."""
    for name in OLD_MACHINE_USERS:
        user = find_user(admin, name)
        if not user:
            continue
        if not seed_owned(user, legacy=True):
            admin.tally.warn(f"user {name} was not made by this seed; left as it is")
            continue
        for proj in projects:
            if admin.call("GET", f"/projects/{proj['id']}/members/{user['id']}", ok404=True):
                admin.call("DELETE", f"/projects/{proj['id']}/members/{user['id']}")
                admin.change(f"{proj['path_with_namespace']}: old machine account {name} removed")
        if user.get("state") == "active":
            admin.call("POST", f"/users/{user['id']}/block")
            admin.change(f"old machine account {name} blocked (its tokens stop working)")
        else:
            log("ok", f"old machine account {name} {user.get('state')}")


def main(argv: list[str] | None = None, env: dict[str, str] | None = None, gl: GitLab | None = None) -> int:
    env = os.environ if env is None else env
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--url", default=env.get("GITLAB_URL", ""),
                   help="GitLab address for the API and git (env GITLAB_URL)")
    p.add_argument("--forge-url", default=env.get("FORGE_URL", ""),
                   help="the web address people and the merger use (factory.yml forge.url); default --url")
    p.add_argument("--out", default="", help="folder for secrets.yaml and the configs; default ~/issue-radar-ee-stand/<host>")
    p.add_argument("--kaboo-src", default=env.get("KABOO_SRC", ""),
                   help="Ka-Boo! git repository (path or URL); needed only while the project has no main")
    p.add_argument("--kaboo-ref", default="ws-t0.2", help="Ka-Boo! ref to push as main (default ws-t0.2)")
    p.add_argument("--only", choices=["calc", "kaboo", "calc2", "calc3"], help="seed one project only")
    p.add_argument("--token-days", type=int, default=0,
                   help="lifetime of new tokens; default the instance's longest (tries 400, 365, 364 days)")
    p.add_argument("--min-days", type=int, default=30, help="a token with fewer days left is replaced (default 30)")
    p.add_argument("--revoke-old", action="store_true",
                   help="revoke the older tokens of a role that a new one replaced (default: report them)")
    p.add_argument("--owner-token-file", default="",
                   help="the group Owner's token, the seed's own (default ~/issue-radar-ee-stand/<host>.seed-owner-token); "
                        "never inside --out, which a gateway reads secrets from")
    p.add_argument("--prune", action="store_true",
                   help="lower direct members above Developer, other than the merger's bot and people, to Developer")
    a = p.parse_args(argv)

    token = read_admin_token(env)
    if not a.url or not token:
        p.error("set GITLAB_URL (or --url) and GITLAB_TOKEN or GITLAB_TOKEN_FILE (an admin's personal access token)")
    days = [a.token_days] if a.token_days else [400, 365, 364]
    if not all(0 < a.min_days < d <= 400 for d in days):
        p.error("need 0 < --min-days < --token-days <= 400")
    for u in (a.url, a.forge_url or a.url):
        why = check_url(u)
        if why:
            p.error(why)
    forge_url = (a.forge_url or a.url).rstrip("/")
    host = urllib.parse.urlparse(forge_url).hostname or ""
    home = Path(env.get("HOME") or Path.home()).resolve()
    out = Path(a.out or str(home / "issue-radar-ee-stand" / host)).expanduser().resolve()
    why = check_out(out, home)
    if why:
        p.error(f"--out: {why}")
    out.mkdir(parents=True, exist_ok=True, mode=0o700)
    secrets_path = out / "secrets.yaml"
    owner_file = Path(a.owner_token_file or str(out.parent / f"{host}.seed-owner-token")).expanduser().resolve()
    why = check_owner_file(owner_file, out)
    if why:
        p.error(f"--owner-token-file: {why}")

    admin = gl or GitLab(a.url, token)
    me = admin.call("GET", "/user")
    if not me.get("is_admin"):
        raise SeedError(f"the admin token belongs to {me.get('username')}, who is not an admin")
    admin.username = me["username"]
    log("ok", f"GitLab {admin.call('GET', '/version')['version']} at {admin.url}, admin {admin.username}")
    admins = {u["username"] for u in admin.pages("/users?admins=true")}
    have = read_secrets(secrets_path)
    if OWNER_KEY in have:
        raise SeedError(f"{secrets_path} holds an `{OWNER_KEY}` key: the group Owner's token must not be where a "
                        "gateway reads secrets; move it to the owner token file and remove the line")
    if owner_file.exists():
        have[OWNER_KEY] = read_private_line(owner_file)

    def save(role: str, value: str) -> None:
        if role == OWNER_KEY:
            write_private_line(owner_file, value)
            log("wrote", f"group Owner token {owner_file} (0600, the seed's own)")
            return
        write_secrets(secrets_path, {role: value})
        log("wrote", f"secrets {secrets_path} ({role})")

    # 1. The admin's part: the people, their tokens, the group and its Owner.
    people = {role: ensure_human(admin, acct) for role, (acct, _lvl) in HUMANS.items()}
    tokens = {role: ensure_human_token(admin, role, people[role], have.get(role), days, a.min_days, save,
                                       a.revoke_old) for role in HUMANS}
    group = ensure_group(admin, GROUP, {path for _s, _b, path, _o in PROJECTS})
    for role, (_acct, level) in HUMANS.items():
        ensure_group_member(admin, group, people[role], level)
    ensure_trial_group(admin, people[OWNER_KEY])

    # 2. The group Owner's part: machine roles as group access tokens, then the projects.
    op = admin.as_user(tokens[OWNER_KEY])
    bots = {}
    for role, level in BOTS.items():
        _tok, bots[role] = ensure_bot_token(op, group, role, level, have.get(role), days, a.min_days, save,
                                            a.revoke_old)
    humans = {acct for acct, _lvl in HUMANS.values()}
    allowed = humans | admins | set(bot_usernames(op, group, "merger", active_only=False))
    crew_bots = bot_usernames(op, group, "crew_alpha", active_only=True)
    triager_bots = bot_usernames(op, group, "triager", active_only=True)
    log("ok", "bots in secrets.yaml: " + ", ".join(f"{r}={b}" for r, b in bots.items()))
    write_expiry(out, op, admin, group, people)

    seeded = []
    for short, binding, path, old in PROJECTS:
        if a.only and a.only != short:
            continue
        proj, created = ensure_project(op, admin, path, old, readme=short in ("calc", "calc2", "calc3"))
        ensure_settings(op, proj)
        files = factory_files(forge_url, host, path, crew_bots, triager_bots)
        if short in ("calc", "calc2", "calc3"):
            files[".gitlab-ci.yml"] = (HERE / "calc" / ".gitlab-ci.yml").read_text()
            if created:
                for name in ("calc.py", "test_calc.py"):
                    files[name] = (HERE / "calc" / name).read_text()
        else:
            push_source(op, proj, a.kaboo_src, a.kaboo_ref)
        ensure_protection(op, proj)
        ensure_files(op, proj, files)
        ensure_labels(op, proj)
        if short in ("calc", "calc2", "calc3"):
            ensure_attachments(op, proj, out)
        drop_direct_members(op, proj, humans)
        seeded.append(proj)
        if created and short == "calc":
            issue = op.call("POST", f"/projects/{proj['id']}/issues", {
                "title": "Add a subtract function",
                "description": "calc.py has add(a, b). Add subtract(a, b) that returns a - b, with a test "
                               "in test_calc.py like test_add. Keep the change small."})
            op.change(f"{path}: issue #{issue['iid']} filed")
        write_config(out, binding, forge_url, host, path)

    # 3. Migration from the first seed (admin): its machine accounts leave and are blocked.
    migrate_old_users(admin, seeded)
    for proj in seeded:
        check_maintainers(op, proj, allowed, a.prune)

    t = admin.tally
    tail = f"{t.changes} change(s), {t.warnings} warning(s), {t.violations} violation(s); secrets in {secrets_path}"
    log("done", tail)
    return 1 if t.violations else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (SeedError, OSError) as e:
        print(f"error    {e}", file=sys.stderr)
        sys.exit(1)
