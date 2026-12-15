#!/usr/bin/env python3
"""Seed the stand's Bitbucket Data Center for the Issue Radar EE e2e.

Runs as root on the stand (it reads <state>/admin.pw). Idempotent: it creates what
is missing and reports `ok` for what is there. Standard library only.

    seed.py <state dir> [<folder with the repository's first files>]   (default <state dir>/calc)

What it makes, the way testenv/stand-factory/seed.py does on GitLab:

* project EE, repository calc with `main` (BITBUCKET_PROJECT, BITBUCKET_REPO);
* one account per role: a person (ee-operator) and machines (ee-automation,
  ee-crew-alpha, ee-triager, ee-merger) that write to the repository, and
  ee-teamcity that only reads it; each with an HTTP access token written to
  <state>/tokens/<name> (0600). Passwords and tokens are never printed;
* who may do what: the operator and the machines write to the repository;
  only ee-merger may merge into `main`, and only through a pull request;
* merge checks on `main`: one approval, and a successful build (TeamCity reports
  it as a commit status; the required build key is BUILD_KEY).
"""
import base64
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request

PORT = os.environ.get("BITBUCKET_PORT", "7990")
BASE = f"http://127.0.0.1:{PORT}"
PROJECT = os.environ.get("BITBUCKET_PROJECT", "EE")
REPO = os.environ.get("BITBUCKET_REPO", "calc")
# What TeamCity reports: the id of its build configuration (teamcity/seed.py).
BUILD_KEY = os.environ.get("BUILD_KEY") or os.environ.get("TEAMCITY_PROJECT", "EeCalc") + "_Test"
PEOPLE = {"ee-operator": "EE Operator"}
MACHINES = {"ee-automation": "EE Automation", "ee-crew-alpha": "EE Crew Alpha",
            "ee-triager": "EE Triager", "ee-merger": "EE Merger"}
# TeamCity's own account: it reads the repository and reports build results, nothing else.
READERS = {"ee-teamcity": "EE TeamCity"}
MAIN = {"id": "refs/heads/main", "displayId": "main", "type": {"id": "BRANCH", "name": "Branch"}}


class Api:
    def __init__(self, user: str, password: str):
        self.auth = "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()

    def call(self, method: str, path: str, body=None, query=None, ok=(200, 201, 204)):
        url = BASE + path + ("?" + urllib.parse.urlencode(query) if query else "")
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(url, data=data, method=method, headers={
            "Authorization": self.auth, "Accept": "application/json",
            "Content-Type": "application/json", "X-Atlassian-Token": "no-check"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read()
                return r.status, (json.loads(raw) if raw else None)
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                parsed = json.loads(raw)
            except ValueError:
                parsed = None
            return e.code, parsed


def errors(body) -> str:
    return "; ".join(e.get("message", "?") for e in (body or {}).get("errors", []))[:300] or "no message"


def secret_file(state: str, sub: str, name: str, value=None) -> str:
    folder = os.path.join(state, sub)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    path = os.path.join(folder, name)
    if value is not None:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(value + "\n")
    return path


def first_commit(admin: Api, source: str) -> str:
    """Push the files of `source` as the first commit of main. Returns a problem or ''."""
    if not os.path.isdir(source) or not os.listdir(source):
        return f"no files in {source}"
    # The login goes to git through its environment, never through argv or a URL.
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": "/nonexistent", "GIT_TERMINAL_PROMPT": "0",
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.extraHeader",
           "GIT_CONFIG_VALUE_0": f"Authorization: {admin.auth}",
           "GIT_AUTHOR_NAME": "EE Admin", "GIT_AUTHOR_EMAIL": "ee-admin@example.invalid",
           "GIT_COMMITTER_NAME": "EE Admin", "GIT_COMMITTER_EMAIL": "ee-admin@example.invalid"}
    with tempfile.TemporaryDirectory() as work:
        shutil.copytree(source, work, dirs_exist_ok=True)
        for argv in (["git", "init", "-q", "-b", "main"], ["git", "add", "-A"],
                     ["git", "commit", "-q", "-m", "Calc: the Issue Radar EE test project"],
                     ["git", "push", "-q", f"{BASE}/scm/{PROJECT.lower()}/{REPO}.git", "main"]):
            run = subprocess.run(argv, cwd=work, env=env, capture_output=True, text=True, timeout=120)
            if run.returncode:
                return f"{' '.join(argv[:2])} failed: {run.stderr.strip()[-200:]}"
    return ""


def main(state: str, source: str) -> int:
    with open(os.path.join(state, "admin.pw")) as f:
        admin = Api("ee-admin", f.read().strip())
    changes = 0

    def say(kind: str, what: str):
        nonlocal changes
        changes += kind == "change"
        print(f"{kind:<8} {what}")

    code, body = admin.call("GET", "/rest/api/latest/application-properties")
    if code != 200:
        print(f"error    admin login refused ({code})")
        return 1
    print(f"ok       Bitbucket {body.get('version')} ({body.get('displayName')})")

    code, _ = admin.call("GET", f"/rest/api/latest/projects/{PROJECT}")
    if code == 404:
        code, body = admin.call("POST", "/rest/api/latest/projects", {"key": PROJECT, "name": "EE probe"})
        if code != 201:
            print(f"error    project: {code} {errors(body)}")
            return 1
        say("change", f"project {PROJECT} created")
    else:
        say("ok", f"project {PROJECT}")

    code, _ = admin.call("GET", f"/rest/api/latest/projects/{PROJECT}/repos/{REPO}")
    if code == 404:
        code, body = admin.call("POST", f"/rest/api/latest/projects/{PROJECT}/repos",
                                {"name": REPO, "scmId": "git", "defaultBranch": "main", "forkable": False})
        if code != 201:
            print(f"error    repository: {code} {errors(body)}")
            return 1
        say("change", f"repository {PROJECT}/{REPO} created")
    else:
        say("ok", f"repository {PROJECT}/{REPO}")

    for name, display in {**PEOPLE, **MACHINES, **READERS}.items():
        level = "REPO_READ" if name in READERS else "REPO_WRITE"
        pw_path = secret_file(state, "passwords", name)
        code, _ = admin.call("GET", f"/rest/api/latest/users/{name}")
        if code == 404:
            password = secrets.token_urlsafe(24) + "aA1"
            code, body = admin.call("POST", "/rest/api/latest/admin/users", query={
                "name": name, "password": password, "displayName": display,
                "emailAddress": f"{name}@example.invalid", "addToDefaultGroup": "true", "notify": "false"})
            if code not in (200, 204):
                print(f"error    user {name}: {code} {errors(body)}")
                return 1
            secret_file(state, "passwords", name, password)
            say("change", f"user {name} created")
        else:
            say("ok", f"user {name}")
        code, body = admin.call("PUT", f"/rest/api/latest/projects/{PROJECT}/repos/{REPO}/permissions/users",
                                query={"name": name, "permission": level})
        if code != 204:
            print(f"error    permission for {name}: {code} {errors(body)}")
            return 1
        token_path = secret_file(state, "tokens", name)
        if not os.path.exists(token_path) and os.path.exists(pw_path):
            with open(pw_path) as f:
                user = Api(name, f.read().strip())
            code, body = user.call("PUT", f"/rest/access-tokens/latest/users/{name}", {
                "name": "ee-stand", "permissions": [level, "PROJECT_READ"], "expiryDays": 365})
            if code != 200 or not (body or {}).get("token"):
                print(f"error    token for {name}: {code} {errors(body)}")
                return 1
            secret_file(state, "tokens", name, body["token"])
            say("change", f"HTTP access token for {name} (365 days) -> {token_path}")
        else:
            say("ok", f"HTTP access token for {name}")

    # Branch rules on main. Bitbucket answers the existing ones; add what is missing.
    path = f"/rest/branch-permissions/latest/projects/{PROJECT}/repos/{REPO}/restrictions"
    code, body = admin.call("GET", path, query={"limit": 100})

    # The first commit goes in before the rules: once they are on, nobody pushes to
    # main. Rules found on a repository that is still empty protect nothing; they are
    # taken off for the push and put back below.
    code, branches = admin.call("GET", f"/rest/api/latest/projects/{PROJECT}/repos/{REPO}/branches", query={"limit": 1})
    if code == 200 and not branches.get("values"):
        for rule in (body or {}).get("values", []):
            admin.call("DELETE", f"{path}/{rule['id']}")
        body = {"values": []}
        problem = first_commit(admin, source)
        if problem:
            print(f"error    first commit: {problem}")
            return 1
        say("change", f"first commit pushed to {PROJECT}/{REPO} main")
    else:
        say("ok", f"{PROJECT}/{REPO} has commits")
    have = {r["type"]: r for r in (body or {}).get("values", []) if r["matcher"]["id"] == MAIN["id"]}
    # `users` are the accounts a rule does NOT bind.
    want = {
        "pull-request-only": [],              # nobody pushes to main directly, the merger included
        "fast-forward-only": [],              # no history rewrite
        "no-deletes": [],
        "read-only": ["ee-merger"],           # only the merger changes main at all: it merges pull requests
    }
    for kind, users in want.items():
        rule = have.get(kind)
        if rule is not None:
            exempt = sorted(u["name"] for u in rule.get("users", []))
            if exempt == sorted(users) and not rule.get("groups") and not rule.get("accessKeys"):
                say("ok", f"branch rule {kind} on main")
                continue
            code, body = admin.call("DELETE", f"{path}/{rule['id']}")
            if code != 204:
                print(f"error    branch rule {kind}: cannot replace it: {code} {errors(body)}")
                return 1
        code, body = admin.call("POST", path, {"type": kind, "matcher": MAIN, "users": users, "groups": []})
        if code != 200:
            print(f"error    branch rule {kind}: {code} {errors(body)}")
            return 1
        say("change", f"branch rule {kind} on main (exempt: {', '.join(users) or 'nobody'})")

    # Merge checks: one approval; a successful required build.
    path = f"/rest/api/latest/projects/{PROJECT}/repos/{REPO}/settings/pull-requests"
    code, body = admin.call("GET", path)
    wanted = ("requiredApprovers", "requiredAllTasksComplete", "needsWork")
    code, body = admin.call("POST", path, {
        "mergeConfig": (body or {}).get("mergeConfig"), "requiredApprovers": 1,
        "requiredAllApprovers": False, "requiredAllTasksComplete": False, "requiredSuccessfulBuilds": 0,
        "needsWork": True})
    print(f"{'ok' if code == 200 else 'error':<8} merge check: 1 approval ({code}) "
          f"{json.dumps({k: (body or {}).get(k) for k in wanted}) if code == 200 else errors(body)}")
    if code != 200:
        return 1

    path = f"/rest/required-builds/latest/projects/{PROJECT}/repos/{REPO}"
    code, body = admin.call("GET", path + "/conditions", query={"limit": 100})
    keys = [k for c in (body or {}).get("values", []) for k in c.get("buildParentKeys", [])]
    if code != 200:
        print(f"error    required builds: {code} {errors(body)}")
        return 1
    if BUILD_KEY in keys:
        say("ok", f"required build {BUILD_KEY} on main")
    else:
        code, body = admin.call("POST", path + "/condition", {"buildParentKeys": [BUILD_KEY], "refMatcher": MAIN})
        if code != 200:
            print(f"error    required build: {code} {errors(body)}")
            return 1
        say("change", f"required build {BUILD_KEY} on main")

    print(f"done     {changes} change(s)")
    return 0


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1], sys.argv[2] if len(sys.argv) == 3 else os.path.join(sys.argv[1], "calc")))
