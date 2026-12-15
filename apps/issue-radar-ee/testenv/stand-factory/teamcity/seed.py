#!/usr/bin/env python3
"""Seed the stand's TeamCity for the Issue Radar EE e2e.

Runs as root on the stand. Idempotent: it creates what is missing and reports `ok`
for what is there. Standard library only; no secret is printed or put into argv.

    seed.py <teamcity state dir> <bitbucket state dir> <teamcity log dir>

What it makes:

* the administrator ee-admin (password in <teamcity state>/admin.pw). On a server
  with no users it is created with the super user token of the current start, read
  from <log dir>/teamcity-server.log;
* the agent ee-agent-1 authorized (the container is started by setup.sh);
* project EeCalc with a Git root on the stand's Bitbucket (EE/calc, as ee-teamcity,
  which only reads) and the build EeCalc_Test: it runs the tests on `main` and on
  every pull request, and reports the result to Bitbucket as a build status, which
  the repository's "required build" merge check waits for.
"""
import base64
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

PORT = os.environ.get("TEAMCITY_PORT", "8111")
BASE = f"http://127.0.0.1:{PORT}"
BITBUCKET = os.environ.get("BITBUCKET_INNER_URL", "http://ee-bitbucket:7990")   # as TeamCity reaches it
BB_PROJECT = os.environ.get("BITBUCKET_PROJECT", "EE")
BB_REPO = os.environ.get("BITBUCKET_REPO", "calc")
PROJECT = os.environ.get("TEAMCITY_PROJECT", "EeCalc")       # a TeamCity id: letters, digits, _
BUILD, ROOT, AGENT = f"{PROJECT}_Test", f"{PROJECT}_Calc", "ee-agent-1"
SCRIPT = """set -e
python3 -m venv "$PWD/.venv"
"$PWD/.venv/bin/pip" -q --disable-pip-version-check install pytest
"$PWD/.venv/bin/python" -m pytest -q
"""


class Api:
    def __init__(self, user: str, password: str):
        self.auth = "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()

    def call(self, method: str, path: str, body=None, text=None):
        data, ctype = None, "application/json"
        if text is not None:
            data, ctype = text.encode(), "text/plain"
        elif body is not None:
            data = json.dumps(body).encode()
        req = urllib.request.Request(BASE + path, data=data, method=method, headers={
            "Authorization": self.auth, "Accept": "text/plain" if text is not None else "application/json",
            "Content-Type": ctype,
            "Origin": BASE})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace")[:400]
        try:
            return 200, json.loads(raw) if raw else None
        except ValueError:
            return 200, raw.decode("utf-8", "replace")


def read(path: str) -> str:
    with open(path) as f:
        return f.read().strip()


def super_token(logs: str) -> str:
    found = ""
    with open(os.path.join(logs, "teamcity-server.log"), errors="replace") as f:
        for line in f:
            m = re.search(r"Super user authentication token: (\d+)", line)
            if m:
                found = m.group(1)
    return found


def main(state: str, bb_state: str, logs: str) -> int:
    changes = 0

    def say(kind: str, what: str):
        nonlocal changes
        changes += kind == "change"
        print(f"{kind:<8} {what}")

    def need(code, body, what: str) -> bool:
        if code != 200:
            print(f"error    {what}: {code} {str(body)[:300]}")
            return False
        return True

    admin = Api("ee-admin", read(os.path.join(state, "admin.pw")))
    code, body = admin.call("GET", "/app/rest/server")
    if code in (401, 403):
        root = Api("", super_token(logs))
        # Roles can be given only with per-project permissions on (TeamCity's
        # "simple" mode has no REST way to make an administrator).
        code, auth = root.call("GET", "/app/rest/server/authSettings")
        if not need(code, auth, "super user login"):
            return 1
        if not auth.get("perProjectPermissions"):
            auth["perProjectPermissions"] = True
            code, body = root.call("PUT", "/app/rest/server/authSettings", auth)
            if not need(code, body, "turn per-project permissions on"):
                return 1
            say("change", "per-project permissions turned on")
        code, users = root.call("GET", "/app/rest/users")
        if not need(code, users, "list users"):
            return 1
        if not any(u.get("username") == "ee-admin" for u in users.get("user", [])):
            code, body = root.call("POST", "/app/rest/users", {
                "username": "ee-admin", "name": "EE Admin", "email": "ee-admin@example.invalid",
                "password": read(os.path.join(state, "admin.pw"))})
            if not need(code, body, "create ee-admin"):
                return 1
            say("change", "user ee-admin created")
        code, body = root.call("PUT", "/app/rest/users/username:ee-admin/roles/SYSTEM_ADMIN/g")
        if not need(code, body, "make ee-admin the administrator"):
            return 1
        say("change", "ee-admin is the system administrator")
        code, body = admin.call("GET", "/app/rest/server")
    if not need(code, body, "admin login (is admin.pw its password?)"):
        return 1
    print(f"ok       TeamCity {body.get('version')}")

    code, auth = admin.call("GET", "/app/rest/server/authSettings")
    if not need(code, auth, "auth settings"):
        return 1
    default = next((m for m in auth["modules"]["module"] if m["name"] == "Default"), {})
    free = {p["name"]: p["value"] for p in default.get("properties", {}).get("property", [])}.get("freeRegistrationAllowed")
    if auth.get("allowGuest") or free != "false":
        print(f"error    guest login is {auth.get('allowGuest')}, registration from the login page is {free}; both must be off")
        return 1
    say("ok", "no guest login, no registration from the login page")

    # The agent registers by itself a minute or two after its container starts.
    agent = None
    for _ in range(60):
        code, body = admin.call("GET", f"/app/rest/agents/name:{AGENT}")
        if code == 200:
            agent = body
            break
        time.sleep(5)
    if agent is None:
        print(f"error    agent {AGENT} did not register in 5 minutes")
        return 1
    if agent.get("authorized"):
        say("ok", f"agent {AGENT} authorized")
    else:
        code, body = admin.call("PUT", f"/app/rest/agents/name:{AGENT}/authorized", text="true")
        if not need(code, body, "authorize the agent"):
            return 1
        say("change", f"agent {AGENT} authorized")

    code, _ = admin.call("GET", f"/app/rest/projects/id:{PROJECT}")
    if code == 404:
        code, body = admin.call("POST", "/app/rest/projects", {
            "id": PROJECT, "name": f"{BB_PROJECT} {BB_REPO}", "parentProject": {"locator": "id:_Root"}})
        if not need(code, body, "project"):
            return 1
        say("change", f"project {PROJECT} created")
    else:
        say("ok", f"project {PROJECT}")

    token = read(os.path.join(bb_state, "tokens", "ee-teamcity"))
    code, _ = admin.call("GET", f"/app/rest/vcs-roots/id:{ROOT}")
    if code == 404:
        code, body = admin.call("POST", "/app/rest/vcs-roots", {
            "id": ROOT, "name": f"{BB_PROJECT}/{BB_REPO} on the stand Bitbucket", "vcsName": "jetbrains.git",
            "project": {"id": PROJECT},
            "properties": {"property": [
                {"name": "url", "value": f"{BITBUCKET}/scm/{BB_PROJECT.lower()}/{BB_REPO}.git"},
                {"name": "branch", "value": "refs/heads/main"},
                {"name": "teamcity:branchSpec", "value": "+:refs/heads/main"},
                {"name": "authMethod", "value": "PASSWORD"},
                {"name": "username", "value": "ee-teamcity"},
                {"name": "secure:password", "value": token},
                {"name": "usernameStyle", "value": "USERID"},
                {"name": "agentCleanPolicy", "value": "ALWAYS"},
                {"name": "useAlternates", "value": "AUTO"}]}})
        if not need(code, body, "VCS root"):
            return 1
        say("change", f"VCS root {ROOT} created")
    else:
        say("ok", f"VCS root {ROOT}")

    code, _ = admin.call("GET", f"/app/rest/buildTypes/id:{BUILD}")
    if code == 404:
        code, body = admin.call("POST", "/app/rest/buildTypes", {
            "id": BUILD, "name": "Test", "project": {"id": PROJECT},
            "vcs-root-entries": {"vcs-root-entry": [{"id": ROOT, "vcs-root": {"id": ROOT}}]},
            "steps": {"step": [{"name": "pytest", "type": "simpleRunner", "properties": {"property": [
                {"name": "use.custom.script", "value": "true"},
                {"name": "script.content", "value": SCRIPT}]}}]},
            "triggers": {"trigger": [{"type": "vcsTrigger", "properties": {"property": [
                {"name": "branchFilter", "value": "+:*"},
                {"name": "quietPeriodMode", "value": "DO_NOT_USE"}]}}]},
            "features": {"feature": [
                {"type": "pullRequests", "properties": {"property": [
                    {"name": "providerType", "value": "bitbucketServer"},
                    {"name": "serverUrl", "value": BITBUCKET},
                    {"name": "authenticationType", "value": "vcsRoot"},
                    {"name": "vcsRootId", "value": ROOT},
                    {"name": "filterTargetBranch", "value": "+:refs/heads/main"}]}},
                {"type": "commit-status-publisher", "properties": {"property": [
                    {"name": "publisherId", "value": "atlassianStashPublisher"},
                    {"name": "stashBaseUrl", "value": BITBUCKET},
                    {"name": "authType", "value": "password"},
                    {"name": "stashUsername", "value": "ee-teamcity"},
                    {"name": "secure:stashPassword", "value": token},
                    {"name": "vcsRootId", "value": ROOT}]}}]}})
        if not need(code, body, "build configuration"):
            return 1
        say("change", f"build {BUILD} created: tests on main and on every pull request, status to Bitbucket")
    else:
        say("ok", f"build {BUILD}")

    print(f"done     {changes} change(s)")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))
