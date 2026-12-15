#!/usr/bin/env python3
"""End-to-end check of the stand's Bitbucket + TeamCity, as the factory's roles.

Runs as root on the stand; prints no secret.

    e2e-forge.py <bitbucket state dir>

1. ee-crew-alpha pushes a branch and opens a pull request into main.
2. ee-merger tries to merge at once: Bitbucket must refuse (no approval, no build).
3. TeamCity builds the pull request by itself and reports EeCalc_Test to Bitbucket.
4. ee-operator approves.
5. ee-crew-alpha tries to merge: refused. ee-merger merges: accepted.
6. Whether an account that only writes code can report a build result itself
   (it would let a crew fake the required build): reported as a finding, not a failure.
"""
import base64
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

PORT = os.environ.get("BITBUCKET_PORT", "7990")
BASE = f"http://127.0.0.1:{PORT}"
PROJECT = os.environ.get("BITBUCKET_PROJECT", "EE")
SLUG = os.environ.get("BITBUCKET_REPO", "calc")
REPO = f"/rest/api/latest/projects/{PROJECT}/repos/{SLUG}"
# What TeamCity reports: the id of its build configuration (teamcity/seed.py).
BUILD_KEY = os.environ.get("BUILD_KEY") or os.environ.get("TEAMCITY_PROJECT", "EeCalc") + "_Test"
WAIT_SECS = int(os.environ.get("BUILD_WAIT_SECS", "600"))


def token(state: str, who: str) -> str:
    with open(os.path.join(state, "tokens", who)) as f:
        return f.read().strip()


def call(tok: str, method: str, path: str, body=None):
    req = urllib.request.Request(BASE + path, data=None if body is None else json.dumps(body).encode(), method=method,
                                 headers={"Authorization": f"Bearer {tok}", "Accept": "application/json",
                                          "Content-Type": "application/json", "X-Atlassian-Token": "no-check"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, {}


def why(body) -> str:
    out = []
    for e in (body or {}).get("errors", []):
        out.append(e.get("message", "?"))
        out += [v.get("detailedMessage", "") for v in e.get("vetoes", [])]
    return " | ".join(x for x in out if x)[:400] or "no message"


def git(who: str, tok: str, cwd: str, *argv: str) -> subprocess.CompletedProcess:
    auth = base64.b64encode(f"{who}:{tok}".encode()).decode()
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": "/nonexistent", "GIT_TERMINAL_PROMPT": "0",
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.extraHeader",
           "GIT_CONFIG_VALUE_0": f"Authorization: Basic {auth}",
           "GIT_AUTHOR_NAME": who, "GIT_AUTHOR_EMAIL": f"{who}@example.invalid",
           "GIT_COMMITTER_NAME": who, "GIT_COMMITTER_EMAIL": f"{who}@example.invalid"}
    return subprocess.run(["git", *argv], cwd=cwd, env=env, capture_output=True, text=True, timeout=120)


def main(state: str) -> int:
    crew, merger, operator = (token(state, w) for w in ("ee-crew-alpha", "ee-merger", "ee-operator"))
    fails = 0

    def step(ok: bool, text: str):
        nonlocal fails
        fails += not ok
        print(f"{'ok' if ok else 'FAIL':<8} {text}")

    stamp = time.strftime("%m%d-%H%M%S")
    branch = f"crew/e2e-{stamp}"
    with tempfile.TemporaryDirectory() as work:
        r = git("ee-crew-alpha", crew, work, "clone", "-q", f"{BASE}/scm/{PROJECT.lower()}/{SLUG}.git", "r")
        if r.returncode:
            print(f"FAIL     clone: {r.stderr.strip()[-200:]}")
            return 1
        repo = os.path.join(work, "r")
        with open(os.path.join(repo, "calc.py"), "a") as f:
            f.write(f"\n\ndef sub_{stamp.replace('-', '_')}(a, b):\n    return a - b\n")
        git("ee-crew-alpha", crew, repo, "checkout", "-q", "-b", branch)
        git("ee-crew-alpha", crew, repo, "commit", "-q", "-am", f"e2e {stamp}: add a function")
        r = git("ee-crew-alpha", crew, repo, "push", "-q", "origin", branch)
        step(r.returncode == 0, f"crew pushed {branch}" + ("" if r.returncode == 0 else f": {r.stderr.strip()[-200:]}"))
        sha = git("ee-crew-alpha", crew, repo, "rev-parse", "HEAD").stdout.strip()

    ref = lambda name: {"id": f"refs/heads/{name}", "repository": {"slug": SLUG, "project": {"key": PROJECT}}}
    code, pr = call(crew, "POST", f"{REPO}/pull-requests", {
        "title": f"e2e {stamp}: add a function", "description": "Opened by the stand e2e.",
        "fromRef": ref(branch), "toRef": ref("main")})
    step(code == 201, f"crew opened pull request #{pr.get('id')}" if code == 201 else f"open pull request: {code} {why(pr)}")
    if code != 201:
        return 1
    pid = pr["id"]
    merge = lambda tok: call(tok, "POST", f"{REPO}/pull-requests/{pid}/merge?version={call(tok, 'GET', f'{REPO}/pull-requests/{pid}')[1].get('version', 0)}")

    code, body = merge(merger)
    step(code == 409, f"merger refused before approval and build ({code}): {why(body)}")

    # 6. Can a code-writing account report the required build itself? Tried on a
    # key nobody requires, so the answer is learnt without faking the real one.
    code, body = call(crew, "POST", f"{REPO}/commits/{sha}/builds", {
        "key": "EeProbe_NotRequired", "state": "SUCCESSFUL", "url": "http://example.invalid/probe"})
    print(f"finding  a crew account {'CAN' if code in (200, 204) else 'cannot'} report a build result on its own commit "
          f"(HTTP {code}{'' if code in (200, 204) else ': ' + why(body)})")

    state_now, end = None, time.time() + WAIT_SECS
    while time.time() < end:
        code, body = call(operator, "GET", f"{REPO}/commits/{sha}/builds?key={BUILD_KEY}")
        # With ?key= Bitbucket answers the one build, not a page of them.
        states = [body["state"]] if code == 200 and body.get("key") == BUILD_KEY else []
        if states and states[0] != state_now:
            state_now = states[0]
            print(f"build    {BUILD_KEY} on {sha[:10]}: {state_now}")
        if state_now in ("SUCCESSFUL", "FAILED", "CANCELLED"):
            break
        time.sleep(5)
    step(state_now == "SUCCESSFUL", f"TeamCity built the pull request and reported {BUILD_KEY}: {state_now}")

    code, body = merge(merger)
    step(code == 409, f"merger refused with a green build but no approval ({code}): {why(body)}")
    code, body = call(operator, "POST", f"{REPO}/pull-requests/{pid}/approve")
    step(code == 200, f"operator approved ({code})")
    code, body = merge(crew)
    step(code in (401, 403, 409), f"crew refused to merge ({code}): {why(body)}")
    code, body = merge(merger)
    step(code == 200 and body.get("state") == "MERGED", f"merger merged #{pid} ({code} {body.get('state', why(body))})")
    print(f"done     {fails} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
