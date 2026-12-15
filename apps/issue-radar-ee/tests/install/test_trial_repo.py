"""trial-repo.sh, the throwaway repository of a life-cycle trial (docs/designs/lifecycle-stand.md,
step 4).

Run: python3 -m pytest tests/install/test_trial_repo.py

A loopback fake forge for each code host, which keeps its projects in memory and makes a bare git
repository for each under TRIAL_GIT_BASE, and a fixture Ka-Boo checkout with a tag. Nothing here
needs a stand, a token or a network.
"""

from __future__ import annotations

import http.server
import json
import os
import re
import subprocess
import sys
import threading
import urllib.parse
from pathlib import Path

import pytest

EE = Path(__file__).resolve().parents[2]
TRIAL = EE / "testenv" / "trial"
sys.path[:0] = [str(TRIAL)]
import made  # noqa: E402
import trial_repo  # noqa: E402

OWNER_TOKEN = "glpat-owner-0123456789abcdef"
GH_TOKEN = "ghp_trialaccount0123456789abcdefghijkl"
TAG = "ws-t0.3-ci"


def git(cwd, *args):
    # No one's global git config: no signing, hooks or templates in the fixture.
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True, env=env).stdout.strip()


class _Forge(http.server.BaseHTTPRequestHandler):
    kind = "gitlab"
    state: dict = {}

    def _send(self, status, body=None):
        raw = json.dumps(body).encode() if body is not None else b""
        self.send_response(status)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n)) if n else {}

    def _go(self, method):
        s = self.state
        body = self._body() if method in ("POST", "PUT", "PATCH") else {}
        s["calls"].append((method, self.path, body))
        auth = self.headers.get("PRIVATE-TOKEN", "") + self.headers.get("Authorization", "")
        if (OWNER_TOKEN if self.kind == "gitlab" else GH_TOKEN) not in auth:
            return self._send(401, {"message": "401 Unauthorized"})
        path, _, query = self.path.partition("?")
        q = dict(urllib.parse.parse_qsl(query))
        return (self._gitlab if self.kind == "gitlab" else self._github)(method, path, q, body)

    def _bare(self, full):
        d = Path(self.state["git_base"]) / f"{full}.git"
        d.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "init", "-q", "--bare", str(d)], check=True)

    def _gitlab(self, method, path, q, body):  # noqa: C901 - a router
        s = self.state
        projects = s["projects"]
        if path == "/api/v4/user":
            return self._send(200, {"username": "ee-owner"})
        gm = re.fullmatch(r"/api/v4/groups/([^/]+)(/projects)?", path)
        if gm:
            group = urllib.parse.unquote(gm[1])
            if group not in s["groups"]:
                return self._send(404, {"message": "404 Group Not Found"})
            if not gm[2]:
                return self._send(200, {"id": s["groups"][group], "full_path": group})
            return self._send(200, [{"id": p["id"], "path_with_namespace": p["path_with_namespace"]}
                                    for p in projects.values() if p["path_with_namespace"].startswith(group + "/")
                                    and q.get("search", "") in p["path_with_namespace"]])
        if path == "/api/v4/users":
            return self._send(200, [{"id": 3, "username": "ee-operator"}] if q.get("username") == "ee-operator" else [])
        um = re.fullmatch(r"/api/v4/users/(\d+)", path)
        if um and int(um[1]) in s["users"]:
            return self._send(200, {"id": int(um[1]), "username": s["users"][int(um[1])]})
        if path == "/api/v4/projects" and method == "POST":
            group = next(g for g, gid in s["groups"].items() if gid == body["namespace_id"])
            full = f"{group}/{body['path']}"
            pid = 100 + len(s["calls"])
            projects[full] = {"id": pid, "path_with_namespace": full, "body": body, "members": {}, "files": {}}
            self._bare(full)
            return self._send(201, {"id": pid, "path_with_namespace": full})
        m = re.fullmatch(r"/api/v4/projects/([^/]+)(/.*)?", path)
        if not m:
            return self._send(404, {"message": "404 Not Found"})
        key = urllib.parse.unquote(m[1])
        proj = projects.get(key) or next((p for p in projects.values() if str(p["id"]) == key), None)
        if proj is None:
            return self._send(404, {"message": "404 Project Not Found"})
        rest = m[2] or ""
        if rest == "" and method == "GET":
            out = {"id": proj["id"], "path_with_namespace": proj["path_with_namespace"]}
            if proj.get("marked"):
                out["marked_for_deletion_on"] = "2026-11-28"
            return self._send(200, out)
        if rest == "" and method == "PUT":
            proj.setdefault("puts", []).append(body)
            return self._send(200, {})
        if rest == "" and method == "DELETE":
            if s.get("delayed") and not proj.get("marked"):
                # Delayed deletion: only marked, and renamed as GitLab does, so its old path 404s.
                proj["marked"] = True
                old = proj["path_with_namespace"]
                proj["path_with_namespace"] = f"{old}-deletion_scheduled-{proj['id']}"
                projects[proj["path_with_namespace"]] = projects.pop(old)
                return self._send(202, {"message": "202 Accepted"})
            if proj.get("marked") and not (q.get("permanently_remove") == "true"
                                           and q.get("full_path") == proj["path_with_namespace"]):
                return self._send(400, {"message": "already marked for deletion"})
            del projects[proj["path_with_namespace"]]
            return self._send(202, {"message": "202 Accepted"})
        if rest == "/members" and method == "POST":
            proj["members"][body["user_id"]] = body["access_level"]
            return self._send(201, {})
        if rest == "/repository/commits" and method == "POST":
            for a in body["actions"]:
                proj["files"][a["file_path"]] = a["content"]
            return self._send(201, {"id": "c" * 40})
        if rest == "/runners":
            return self._send(200, s["runners"])
        if rest == "/pipelines" and method == "GET":
            # #447: main's first pipeline; `pipeline` is its status (None: there is none yet).
            status = s.get("pipeline", "success")
            seen = s.setdefault("pipeline_asks", [])
            seen.append(q.get("sha"))
            if status is None:
                return self._send(200, [])
            return self._send(200, [{"id": 7, "sha": q.get("sha"), "ref": q.get("ref"), "status": status,
                                     "web_url": f"http://127.0.0.1/{proj['path_with_namespace']}/-/pipelines/7"}])
        if rest == "/access_tokens" and method == "POST":
            uid = 900 + len(s["users"])
            s["users"][uid] = f"project_{proj['id']}_bot_{body['name']}"
            proj.setdefault("tokens", []).append(body)
            return self._send(201, {"id": uid, "user_id": uid, "token": f"glpat-{body['name']}-0123456789abcdef"})
        if rest == "/protected_branches/main" and method == "DELETE":
            return self._send(204) if proj.pop("protected", None) is not None else self._send(404, {})
        if rest == "/protected_branches" and method == "POST":
            proj["protected"] = body
            return self._send(201, body)
        return self._send(404, {"message": "404 Not Found"})

    def _github(self, method, path, q, body):
        s = self.state
        repos = s["projects"]
        if path == "/user":
            return self._send(200, {"login": s.get("gh_login", "acct")})
        if path == "/user/repos" and method == "POST":
            full = f"acct/{body['name']}"
            repos[full] = {"body": body, "files": {}}
            self._bare(full)
            return self._send(201, {"full_name": full})
        m = re.fullmatch(r"/repos/(acct/[^/]+)(/.*)?", path)
        if not m or m[1] not in repos:
            return self._send(404, {"message": "Not Found"})
        repo, rest = repos[m[1]], m[2] or ""
        if rest == "" and method == "GET":
            return self._send(200, {"full_name": m[1]})
        if rest == "" and method == "PATCH":
            repo.setdefault("patches", []).append(body)
            return self._send(200, {})
        if rest == "" and method == "DELETE":
            del repos[m[1]]
            return self._send(204)
        if rest.startswith("/contents/") and method == "PUT":
            repo["files"][rest[len("/contents/"):]] = body
            return self._send(201, {})
        return self._send(404, {"message": "Not Found"})

    def do_GET(self):  # noqa: N802
        self._go("GET")

    def do_POST(self):  # noqa: N802
        self._go("POST")

    def do_PUT(self):  # noqa: N802
        self._go("PUT")

    def do_PATCH(self):  # noqa: N802
        self._go("PATCH")

    def do_DELETE(self):  # noqa: N802
        self._go("DELETE")

    def log_message(self, *_):
        pass


@pytest.fixture
def kaboo(tmp_path):
    """A fixture Ka-Boo checkout: the tag with its CI, and a later commit on trunk."""
    src = tmp_path / "kaboo"
    src.mkdir()
    git(src, "init", "-q", "-b", "trunk")
    git(src, "config", "user.email", "t@example.invalid")
    git(src, "config", "user.name", "T")
    (src / "ci").mkdir()
    (src / "ci" / "check.sh").write_text("#!/bin/sh\nexit 0\n")
    git(src, "add", ".")
    git(src, "commit", "-q", "-m", "Ka-Boo with its CI")
    git(src, "tag", TAG)
    tagged = git(src, "rev-parse", "HEAD")
    (src / "later.txt").write_text("not in the tag\n")
    git(src, "add", ".")
    git(src, "commit", "-q", "-m", "later")
    return src, tagged


@pytest.fixture
def stand(tmp_path, monkeypatch):
    """(start(kind) -> api base, state, run folder); the stand folder with its secrets."""
    st = tmp_path / "stand"
    st.mkdir(mode=0o700)
    st.chmod(0o700)
    for name, text in (("127.0.0.1.seed-owner-token", OWNER_TOKEN + "\n"),
                       ("github.yaml", f"login: acct\npassword: \"twelve-chars-pw\"\ntoken: {GH_TOKEN}\n")):
        (st / name).write_text(text)
        (st / name).chmod(0o600)
    (st / "stand.yaml").write_text(f"kaboo_tag: {TAG}   # Ka-Boo's tag with its CI (S3)\ndaily_limit: 10\n")
    monkeypatch.setenv("TRIAL_STAND", str(st))
    monkeypatch.setenv("TRIAL_GIT_BASE", str(tmp_path / "git"))
    servers = []
    state = {"calls": [], "projects": {}, "runners": [{"id": 1, "status": "online"}], "git_base": str(tmp_path / "git"),
             "users": {}, "groups": {"ee-trial": 47}}

    def start(kind):
        h = type(f"F_{kind}", (_Forge,), {"kind": kind, "state": state})
        srv = http.server.HTTPServer(("127.0.0.1", 0), h)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        servers.append(srv)
        base = f"http://127.0.0.1:{srv.server_port}"
        if kind == "gitlab":
            monkeypatch.setenv("GITLAB_URL", base)
        return base

    yield start, state, tmp_path / "run", st
    for s in servers:
        s.shutdown()


def tr(*args, api=None):
    argv = list(args) + (["--api-base", api] if api else [])
    return trial_repo.main(argv)


def calls(state, method=None):
    return [(m, p) for m, p, _ in state["calls"] if method is None or m == method]


# ---------------------------------------------------------------- GitLab

def test_gitlab_new_kaboo_makes_the_project_with_the_tag_as_main(stand, kaboo, capsys):
    start, state, run, _ = stand
    src, tagged = kaboo
    base = start("gitlab")
    rc = tr("new", "--forge", "gitlab", "--mode", "kaboo", "--id", "t1", "--kaboo-src", str(src), "--run", str(run),
            api=f"{base}/api/v4")
    out = capsys.readouterr()
    assert rc == 0, out.err
    assert out.out.strip() == "ee-trial/trial-t1"
    proj = state["projects"]["ee-trial/trial-t1"]
    assert proj["body"]["namespace_id"] == 47 and proj["body"]["visibility"] == "private"
    assert proj["body"]["initialize_with_readme"] is False
    assert proj["members"] == {3: 40}                         # ee-operator, Maintainer
    assert proj["files"] == {"docs/trial.md": trial_repo.TRIAL_MD}
    assert {"default_branch": "main"} in proj["puts"]
    bare = Path(state["git_base"]) / "ee-trial" / "trial-t1.git"
    assert git(bare, "rev-parse", "refs/heads/main") == tagged  # the tag, not trunk's tip
    assert [(r["kind"], r["forge"], r["id"]) for r in made.read(run)] == [("repository", "gitlab", "ee-trial/trial-t1")]
    assert any(p.startswith("/api/v4/projects/") and p.endswith("/runners?per_page=100") for _, p in calls(state, "GET"))
    assert OWNER_TOKEN not in out.out + out.err


@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_the_push_carries_the_token_in_an_auth_header_never_on_the_command_line(stand, kaboo, tmp_path, monkeypatch,
                                                                                  kind):
    """The local bare repositories take any push, so the header is checked at the git call: a git
    stub records the push's argv and git's environment and runs every other git command."""
    import base64
    import shutil
    start, state, run, _ = stand
    real = shutil.which("git")
    log = tmp_path / "push"
    bin_ = tmp_path / "gitbin"
    bin_.mkdir()
    (bin_ / "git").write_text('#!/bin/sh\nif [ "$1" = push ]; then printf "%s\\n" "$@" >"$PUSH_LOG.argv"; '
                              'env | grep "^GIT_" | sort >"$PUSH_LOG.env"; exit 0; fi\n'
                              f'exec "{real}" "$@"\n')
    (bin_ / "git").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}:{os.environ['PATH']}")
    monkeypatch.setenv("PUSH_LOG", str(log))
    base = start(kind)
    user, token, api = (("ee-owner", OWNER_TOKEN, f"{base}/api/v4") if kind == "gitlab" else ("acct", GH_TOKEN, base))
    rc = tr("new", "--forge", kind, "--mode", "kaboo", "--id", "h1", "--kaboo-src", str(kaboo[0]), "--run", str(run),
            api=api)
    assert rc == 0
    argv = Path(f"{log}.argv").read_text().splitlines()
    env = dict(line.split("=", 1) for line in Path(f"{log}.env").read_text().splitlines())
    want = "Authorization: Basic " + base64.b64encode(f"{user}:{token}".encode()).decode()
    pairs = {env[f"GIT_CONFIG_KEY_{i}"]: env[f"GIT_CONFIG_VALUE_{i}"] for i in range(int(env["GIT_CONFIG_COUNT"]))}
    assert pairs == {"http.extraHeader": want, "credential.helper": "", "http.followRedirects": "false"}
    assert env["GIT_TERMINAL_PROMPT"] == "0"
    path = "ee-trial/trial-h1" if kind == "gitlab" else "acct/trial-h1"
    assert argv[:2] == ["push", "-q"] and argv[2] == f"{state['git_base']}/{path}.git"
    assert argv[3] == f"{kaboo[1]}:refs/heads/main"
    assert not [a for a in argv if token in a]


def test_gitlab_new_empty_is_the_forges_one_readme_commit_and_the_marker_in_the_description(stand, capsys):
    """#276 item 7: operation 1's start expects only the code host's initial commit."""
    start, state, run, _ = stand
    base = start("gitlab")
    assert tr("new", "--forge", "gitlab", "--mode", "empty", "--id", "t2", "--run", str(run), api=f"{base}/api/v4") == 0
    proj = state["projects"]["ee-trial/trial-t2"]
    assert proj["body"]["initialize_with_readme"] is True and "puts" not in proj
    assert proj["files"] == {}                                # no second commit
    assert not [p for m, p in calls(state, "POST") if p.endswith("/repository/commits")]
    assert proj["body"]["description"] == trial_repo.MARKER.format(id="t2")
    assert "t2" in proj["body"]["description"]
    bare = Path(state["git_base"]) / "ee-trial" / "trial-t2.git"
    assert subprocess.run(["git", "rev-parse", "--verify", "-q", "refs/heads/main"], cwd=bare).returncode != 0


def test_the_test_doc_has_the_two_lines_of_the_test_issue():
    lines = trial_repo.TRIAL_MD.splitlines()
    assert lines[0] == "The greeting is `hello`." and lines[2] == "Example: the greeting is `helo`."


def test_gitlab_new_without_a_runner_online_fails_naming_it(stand, capsys):
    start, state, run, _ = stand
    base = start("gitlab")
    state["runners"] = [{"id": 1, "status": "offline"}]
    rc = tr("new", "--forge", "gitlab", "--mode", "empty", "--id", "t3", "--run", str(run), api=f"{base}/api/v4")
    err = capsys.readouterr().err
    assert rc == 1 and "no runner is online for ee-trial/trial-t3" in err
    # Made already: listed, so trial-clean.sh deletes it.
    assert [r["id"] for r in made.read(run)] == ["ee-trial/trial-t3"]


def test_gitlab_new_refuses_a_project_that_is_there_and_does_not_list_it(stand, capsys):
    start, state, run, _ = stand
    base = start("gitlab")
    state["projects"]["ee-trial/trial-t4"] = {"id": 5, "path_with_namespace": "ee-trial/trial-t4", "members": {}, "files": {}}
    rc = tr("new", "--forge", "gitlab", "--mode", "empty", "--id", "t4", "--run", str(run), api=f"{base}/api/v4")
    assert rc == 1 and "exists already" in capsys.readouterr().err
    assert made.read(run) == [] and not calls(state, "POST")


@pytest.mark.parametrize("delayed", [False, True])
def test_gitlab_delete_removes_for_good_and_a_second_delete_changes_nothing(stand, capsys, delayed):
    start, state, run, _ = stand
    base = start("gitlab")
    state["delayed"] = delayed
    assert tr("new", "--forge", "gitlab", "--mode", "empty", "--id", "t5", "--run", str(run), api=f"{base}/api/v4") == 0
    capsys.readouterr()
    assert tr("delete", "--forge", "gitlab", "--id", "t5", api=f"{base}/api/v4") == 0
    assert "ee-trial/trial-t5" not in state["projects"]
    deletes = [p for m, p in calls(state, "DELETE")]
    assert not state["projects"]          # nothing left, under any name
    if delayed:   # marked and renamed first, then removed for good under its new path
        assert len(deletes) == 2 and "permanently_remove=true" in deletes[1]
        assert "full_path=ee-trial%2Ftrial-t5-deletion_scheduled-" in deletes[1]
    else:
        assert len(deletes) == 1
    before = len(state["calls"])
    assert tr("delete", "--forge", "gitlab", "--id", "t5", api=f"{base}/api/v4") == 0
    assert "gone already" in capsys.readouterr().out
    assert not [c for c in state["calls"][before:] if c[0] != "GET"]


def test_gitlab_delete_goes_on_after_an_earlier_delete_only_marked_it(stand, capsys):
    """A delete stopped after GitLab marked and renamed the project: the next one finds it under
    its new name and removes it for good, instead of answering "gone already"."""
    start, state, run, _ = stand
    base = start("gitlab")
    assert tr("new", "--forge", "gitlab", "--mode", "empty", "--id", "t8", "--run", str(run), api=f"{base}/api/v4") == 0
    proj = state["projects"].pop("ee-trial/trial-t8")
    proj.update(marked=True, path_with_namespace=f"ee-trial/trial-t8-deletion_scheduled-{proj['id']}")
    state["projects"][proj["path_with_namespace"]] = proj
    # A project of another trial whose name starts the same is never touched.
    state["projects"]["ee-trial/trial-t80"] = {"id": 7, "path_with_namespace": "ee-trial/trial-t80", "members": {},
                                               "files": {}}
    capsys.readouterr()
    assert tr("delete", "--forge", "gitlab", "--id", "t8", api=f"{base}/api/v4") == 0
    assert "deleted" in capsys.readouterr().out
    assert list(state["projects"]) == ["ee-trial/trial-t80"]
    deletes = [p for m, p in calls(state, "DELETE")]
    assert len(deletes) == 1 and "permanently_remove=true" in deletes[0]


# ---------------------------------------------------------------- GitHub

def test_github_new_kaboo_and_empty_then_delete(stand, kaboo, capsys):
    start, state, run, _ = stand
    src, tagged = kaboo
    base = start("github")
    assert tr("new", "--forge", "github", "--mode", "kaboo", "--id", "g1", "--kaboo-src", str(src), "--run", str(run),
              api=base) == 0
    assert capsys.readouterr().out.strip() == "acct/trial-g1"
    repo = state["projects"]["acct/trial-g1"]
    assert repo["body"]["private"] is True and repo["body"]["auto_init"] is False
    assert {"default_branch": "main"} in repo["patches"]
    doc = repo["files"]["docs/trial.md"]
    assert doc["branch"] == "main" and __import__("base64").b64decode(doc["content"]).decode() == trial_repo.TRIAL_MD
    assert git(Path(state["git_base"]) / "acct" / "trial-g1.git", "rev-parse", "refs/heads/main") == tagged
    assert repo["body"]["description"] == trial_repo.MARKER.format(id="g1")
    assert tr("new", "--forge", "github", "--mode", "empty", "--id", "g2", "--run", str(run), api=base) == 0
    empty = state["projects"]["acct/trial-g2"]
    assert empty["body"]["auto_init"] is True and empty["files"] == {}     # #276 item 7: the one initial commit
    assert empty["body"]["description"] == trial_repo.MARKER.format(id="g2")
    assert [r["id"] for r in made.read(run)] == ["acct/trial-g1", "acct/trial-g2"]
    assert tr("delete", "--forge", "github", "--id", "g1", api=base) == 0
    assert "acct/trial-g1" not in state["projects"]
    before = len(state["calls"])
    assert tr("delete", "--forge", "github", "--id", "g1", api=base) == 0
    assert not [c for c in state["calls"][before:] if c[0] != "GET"]


def test_github_a_token_of_another_account_is_refused_before_anything_is_made(stand, capsys):
    start, state, run, _ = stand
    base = start("github")
    state["gh_login"] = "someone-else"
    rc = tr("new", "--forge", "github", "--mode", "empty", "--id", "g3", "--run", str(run), api=base)
    assert rc == 1 and "someone-else's, not acct's" in capsys.readouterr().err
    assert made.read(run) == [] and not calls(state, "POST") and not state["projects"]


# ---------------------------------------------------------------- refusals

def test_a_secret_file_others_can_read_is_refused(stand, capsys):
    start, _state, run, st = stand
    base = start("gitlab")
    (st / "127.0.0.1.seed-owner-token").chmod(0o644)
    rc = tr("new", "--forge", "gitlab", "--mode", "empty", "--id", "t6", "--run", str(run), api=f"{base}/api/v4")
    assert rc == 1 and "mode 0600" in capsys.readouterr().err
    (st / "127.0.0.1.seed-owner-token").chmod(0o600)
    st.chmod(0o755)
    assert tr("delete", "--forge", "gitlab", "--id", "t6", api=f"{base}/api/v4") == 1
    assert "mode 0700" in capsys.readouterr().err


def test_kaboo_on_github_needs_a_checkout_and_says_which_tag(stand, kaboo, capsys):
    start, _state, run, st = stand
    base = start("github")
    rc = tr("new", "--forge", "github", "--mode", "kaboo", "--id", "t7", "--run", str(run), api=base)
    err = capsys.readouterr().err
    assert rc == 1 and "--kaboo-src" in err
    assert f"Ka-Boo tag {TAG} (kaboo_tag of {st / 'stand.yaml'})" in err
    assert made.read(run) == []


def _stand_kaboo(git_base: Path, project: str = "ee-probe/ka-boo", tag: str | None = None) -> str:
    """The stand's copy of Ka-Boo under TRIAL_GIT_BASE: Ka-Boo as pushed, then the seed's commit
    (and a later one). Returns the commit before the seed."""
    work = git_base.parent / "stand-kaboo-work"
    work.mkdir(parents=True)
    git(work, "init", "-q", "-b", "main")
    git(work, "config", "user.email", "t@example.invalid")
    git(work, "config", "user.name", "T")
    (work / "ci").mkdir()
    (work / "ci" / "check.sh").write_text("#!/bin/sh\nexit 0\n")
    git(work, "add", ".")
    git(work, "commit", "-q", "-m", "Ka-Boo with its CI")
    before = git(work, "rev-parse", "HEAD")
    if tag:
        git(work, "tag", tag)
    (work / "factory.yml").write_text("tiers: []\n")
    git(work, "add", ".")
    git(work, "commit", "-q", "-m", trial_repo.SEED_TITLE)
    (work / "later.txt").write_text("after the seed\n")
    git(work, "add", ".")
    git(work, "commit", "-q", "-m", "a crew's change")
    bare = git_base / f"{project}.git"
    bare.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "clone", "-q", "--bare", str(work), str(bare)], check=True)
    return before


@pytest.mark.parametrize("tagged", [False, True])
def test_kaboo_with_no_source_clones_the_stands_project_and_takes_the_commit_before_the_seed(
        stand, person, capsys, tagged):
    """#442 item 2: no --kaboo-src and no kaboo_src: the stand's ee-probe/ka-boo, cloned with the
    person's token into the run folder; its tag when it has one, else the commit before the seed."""
    start, state, run, st = stand
    before = _stand_kaboo(Path(state["git_base"]), tag=TAG if tagged else None)
    base = start("gitlab")
    rc = tr("new", "--forge", "gitlab", "--mode", "kaboo", "--id", "k1", "--run", str(run), api=f"{base}/api/v4")
    out = capsys.readouterr()
    assert rc == 0, out.err
    assert git(Path(state["git_base"]) / "ee-trial" / "trial-k1.git", "rev-parse", "refs/heads/main") == before
    assert (run / "kaboo-src" / ".git").is_dir()
    how = f"its tag {TAG}" if tagged else f"the commit before the seed, {before[:7]}, tagged {TAG} there"
    assert f"Ka-Boo source ee-probe/ka-boo of the stand's GitLab, cloned into {run / 'kaboo-src'} ({how})" in out.err
    assert person not in out.out + out.err and OWNER_TOKEN not in out.out + out.err


def test_kaboo_clone_takes_kaboo_project_of_stand_yaml_and_the_persons_token_in_a_header(
        stand, person, capsys, monkeypatch):
    start, state, run, st = stand
    (st / "stand.yaml").write_text(f"kaboo_tag: {TAG}\nkaboo_project: ee-probe/ka-boo-copy\n")
    before = _stand_kaboo(Path(state["git_base"]), "ee-probe/ka-boo-copy")
    seen = []
    real = subprocess.run

    def spy(cmd, *a, **kw):
        if cmd[:2] == ["git", "clone"]:
            seen.append((cmd, (kw.get("env") or {}).get("GIT_CONFIG_VALUE_0", "")))
        return real(cmd, *a, **kw)
    monkeypatch.setattr(trial_repo.subprocess, "run", spy)
    base = start("gitlab")
    assert tr("new", "--forge", "gitlab", "--mode", "kaboo", "--id", "k2", "--run", str(run),
              api=f"{base}/api/v4") == 0, capsys.readouterr().err
    assert git(Path(state["git_base"]) / "ee-trial" / "trial-k2.git", "rev-parse", "refs/heads/main") == before
    (cmd, header), = seen
    assert cmd[-2].endswith("ee-probe/ka-boo-copy.git") and person not in " ".join(cmd)
    import base64
    assert header == "Authorization: Basic " + base64.b64encode(f"ee-operator:{person}".encode()).decode()


def test_kaboo_src_of_stand_yaml_is_a_source_too(stand, kaboo, capsys):
    start, state, run, st = stand
    (st / "stand.yaml").write_text(f"kaboo_tag: {TAG}\nkaboo_src: {kaboo[0]}\n")
    base = start("gitlab")
    assert tr("new", "--forge", "gitlab", "--mode", "kaboo", "--id", "k3", "--run", str(run), api=f"{base}/api/v4") == 0
    assert f"Ka-Boo source {kaboo[0]} (kaboo_src of stand.yaml)" in capsys.readouterr().err
    assert git(Path(state["git_base"]) / "ee-trial" / "trial-k3.git", "rev-parse", "refs/heads/main") == kaboo[1]


def test_kaboo_clone_without_tag_or_seed_is_refused_and_makes_nothing(stand, person, capsys):
    start, state, run, st = stand
    work = Path(state["git_base"]).parent / "plain"
    work.mkdir()
    git(work, "init", "-q", "-b", "main")
    (work / "a").write_text("a\n")
    git(work, "add", ".")
    git(work, "-c", "user.email=t@example.invalid", "-c", "user.name=T", "commit", "-q", "-m", "x")
    (Path(state["git_base"]) / "ee-probe").mkdir(parents=True)
    subprocess.run(["git", "clone", "-q", "--bare", str(work), str(Path(state["git_base"]) / "ee-probe" / "ka-boo.git")],
                   check=True)
    base = start("gitlab")
    assert tr("new", "--forge", "gitlab", "--mode", "kaboo", "--id", "k4", "--run", str(run), api=f"{base}/api/v4") == 1
    assert "neither the tag" in capsys.readouterr().err
    assert made.read(run) == [] and not [p for m, p in calls(state, "POST")]


def test_kaboo_without_a_tag_in_stand_yaml_takes_the_kits_own(stand, kaboo, capsys, monkeypatch):
    """#303 item 1: a stand.yaml that names no kaboo_tag stopped the trial; the kit has a default
    tag, and the command says it took it."""
    start, _state, run, st = stand
    base = start("gitlab")
    (st / "stand.yaml").write_text("daily_limit: 10\n")
    monkeypatch.setattr(trial_repo, "KABOO_TAG", TAG)  # the fixture's checkout carries the test tag
    rc = tr("new", "--forge", "gitlab", "--mode", "kaboo", "--id", "t7", "--kaboo-src", str(kaboo[0]), "--run", str(run),
            api=f"{base}/api/v4")
    err = capsys.readouterr().err
    assert rc == 0, err
    assert f"Ka-Boo tag {TAG} (the kit default)" in err


@pytest.mark.parametrize("bad", ["../x", "a/b", "", "-x"])
def test_an_id_that_is_not_a_plain_name_is_refused(stand, bad):
    with pytest.raises(SystemExit):
        tr("delete", "--forge", "github", "--id", bad)


def test_the_shell_wrapper_runs_the_tool(stand):
    r = subprocess.run(["bash", str(TRIAL / "trial-repo.sh"), "--help"], capture_output=True, text=True)
    assert r.returncode == 0 and "new" in r.stdout and "delete" in r.stdout


# ---------------------------------------------------------------- --installed-by <bundle> (operation 3)

import stat  # noqa: E402
import zipfile  # noqa: E402

PERSON_GL = "glpat-person-0123456789abcdef"
TOP = "kirocrew-factory-0123456789ab"
# An older release's upgrade.py: it installs into factory/, as beta-0.1's does; `layout` picks the
# folder, so a release that already installs .kcfactory/ is refused.
OLD_UPGRADE = """import sys, pathlib
assert len(sys.argv) == 2, sys.argv
repo = pathlib.Path(sys.argv[1])
d = repo / "{layout}"
(d / "review").mkdir(parents=True, exist_ok=True)
for name, text in (("fcore.py", "# fcore\\n"), ("factory-merger.py", "# merger\\n"), ("review/review.sh", "# review\\n")):
    (d / name).write_text(text)
(d / "PACKAGE").write_text("package 0123456789ab\\nfile " + "a" * 64 + " fcore.py\\n")
print("installed into {layout}/")
"""
CI_TEMPLATE = ("# Configure copies this file to factory/ci.gitlab.yml.\nfactory-tier:\n  stage: test\n"
               "  script: [python3 factory/tier.py]\nreview-{{model_a_slug}}:\n  script: [review.sh \"{{model_a}}\"]\n"
               "review-{{model_b_slug}}:\n  script: [review.sh \"{{model_b}}\"]\n")
TRIAGE_TEMPLATE = ("# Factory triager\n\nYou sort new issues of the {{forge}} project `{{project}}` into tiers. "
                   "Use `{{cli}}`.\n\n    {{read_rules}}\n")
EXAMPLE_YML = "review:\n  models: [claude-opus-5.5, gpt-5.6-sol]   # two different model families\n"


def bundle(tmp_path, layout="factory", extra=None) -> Path:
    z = tmp_path / f"bundle-{layout}.zip"
    files = {"COMMIT": "0123456789ab" + "0" * 28 + "\n", "TAG": "beta-0.1\n",
             "tools/upgrade.py": OLD_UPGRADE.format(layout=layout), "templates/ci.gitlab.yml": CI_TEMPLATE,
             "templates/triage-prompt.md": TRIAGE_TEMPLATE, "templates/review-calibration.md": "# calibration\n",
             "factory/factory.example.yml": EXAMPLE_YML, **(extra or {})}
    with zipfile.ZipFile(z, "w") as zf:
        for name, text in files.items():
            zf.writestr(name if name.startswith(("/", "..")) else f"{TOP}/{name}", text)
    return z


@pytest.fixture
def person(stand):
    """The person's token where the stand keeps it: `operator` of <stand>/<host>/secrets.yaml."""
    st = stand[3]
    host = st / "127.0.0.1"
    host.mkdir(mode=0o700)
    host.chmod(0o700)
    (host / "secrets.yaml").write_text(f'operator: "{PERSON_GL}"\ncrew_alpha: "glpat-stand-crew-0123456789"\n')
    (host / "secrets.yaml").chmod(0o600)
    return PERSON_GL


def _kaboo_with_ci(tmp_path, ci: str | None):
    src = tmp_path / "kaboo-ci"
    src.mkdir()
    git(src, "init", "-q", "-b", "trunk")
    git(src, "config", "user.email", "t@example.invalid")
    git(src, "config", "user.name", "T")
    (src / "ci").mkdir()
    (src / "ci" / "check.sh").write_text("#!/bin/sh\nexit 0\n")
    if ci is not None:
        (src / ".gitlab-ci.yml").write_text(ci)
    git(src, "add", ".")
    git(src, "commit", "-q", "-m", "Ka-Boo with its CI")
    git(src, "tag", TAG)
    return src


def show(bare: Path, path: str) -> str:
    return git(bare, "show", f"refs/heads/main:{path}")


def has(bare: Path, path: str) -> bool:
    return subprocess.run(["git", "cat-file", "-e", f"refs/heads/main:{path}"], cwd=bare).returncode == 0


KABOO_CI = "stages: [test]\ninclude:\n  - local: ci/jobs.yml\ncheck:\n  script: [ci/check.sh]\n"


@pytest.mark.parametrize("ci", [KABOO_CI, "check:\n  script: [ci/check.sh]\n", None])
def test_gitlab_installed_by_makes_a_legacy_repository_and_its_binding(stand, person, tmp_path, capsys, ci):
    start, state, run, st = stand
    base = start("gitlab")
    src = _kaboo_with_ci(tmp_path, ci)
    rc = tr("new", "--forge", "gitlab", "--mode", "kaboo", "--id", "o3", "--kaboo-src", str(src), "--run", str(run),
            "--installed-by", str(bundle(tmp_path)), api=f"{base}/api/v4")
    out = capsys.readouterr()
    assert rc == 0, out.err
    assert out.out.strip().splitlines()[0] == "ee-trial/trial-o3"
    proj = state["projects"]["ee-trial/trial-o3"]
    bare = Path(state["git_base"]) / "ee-trial" / "trial-o3.git"
    # The repository part as that release left it: its upgrade.py's copy in factory/, nothing in .kcfactory/
    # but the journal, Ka-Boo's tree and the test's doc.
    for path in ("factory/PACKAGE", "factory/fcore.py", "factory/factory-merger.py", "factory/review/review.sh",
                 "ci/check.sh", "docs/trial.md", ".kcfactory/01-installed.md"):
        assert has(bare, path), path
    assert not has(bare, ".kcfactory/PACKAGE")
    assert show(bare, "docs/trial.md") + "\n" == trial_repo.TRIAL_MD
    assert "beta-0.1" in show(bare, ".kcfactory/01-installed.md")
    # The CI entry from that release's templates, filled.
    fci = show(bare, "factory/ci.gitlab.yml")
    assert "{{" not in fci and 'review.sh "claude-opus-5.5"' in fci and "review-gpt-5-6-sol:" in fci
    top = show(bare, ".gitlab-ci.yml")
    assert re.search(r"(?m)^  - local: factory/ci\.gitlab\.yml$", top)
    assert top.count("include:") == 1
    if ci is not None:
        assert "check:\n  script: [ci/check.sh]" in top
    if ci == KABOO_CI:
        assert "  - local: ci/jobs.yml" in top
    prompt = show(bare, "factory/triage-prompt.md")
    assert "{{" not in prompt and "ee-trial/trial-o3" in prompt and "glab api --hostname 127.0.0.1" in prompt
    assert has(bare, "factory/review-calibration.md")
    # factory.yml gates factory/** only, with the role accounts the trial made.
    yml = show(bare, "factory.yml")
    gates = re.search(r"(?ms)^gate_paths:\n(.*?)(?=^\S|\Z)", yml)[1]
    assert '"factory/**"' in gates and ".kcfactory" not in gates
    assert "humans: [ee-operator]" in yml
    assert re.search(r"(?m)^crew: \[project_\d+_bot_trial-crew\]$", yml)
    assert re.search(r"(?m)^triager: \[project_\d+_bot_trial-triager\]$", yml)
    assert "calibration: factory/review-calibration.md" in yml and "{{" not in yml
    # The role accounts: one project access token each, at go-live.md's levels; main protected after the push.
    levels = {t["name"]: t["access_level"] for t in proj["tokens"]}
    assert levels == {"trial-automation": 30, "trial-crew": 30, "trial-triager": 20, "trial-merger": 40}
    assert all(t.get("expires_at") for t in proj["tokens"])
    assert proj["protected"] == {"name": "main", "push_access_level": 0, "merge_access_level": 40}
    assert {"default_branch": "main"} in proj["puts"]
    # The binding the tester applies: <run>/also/binding/ee-config.yaml with its secrets.yaml, both private.
    d = run / "also" / "binding"
    cfg, sec = d / "ee-config.yaml", d / "secrets.yaml"
    assert stat.S_IMODE(d.stat().st_mode) == 0o700 and stat.S_IMODE((run / "also").stat().st_mode) == 0o700
    assert stat.S_IMODE(sec.stat().st_mode) == 0o600
    text = cfg.read_text()
    assert "{{" not in text and "project: ee-trial/trial-o3" in text and "host: 127.0.0.1" in text
    assert "factory/factory-merger.py" in text and "prompt_file: factory/triage-prompt.md" in text
    assert "glpat-" not in text
    secrets = sec.read_text()
    assert f'operator: "{PERSON_GL}"' in secrets
    for role in ("automation", "crew", "triager", "merger"):
        assert f'{role}: "glpat-trial-{role}-0123456789abcdef"' in secrets
        needle = run / "also" / f"op3-{role}-token"           # it#k1's needles
        assert needle.read_text() == f"glpat-trial-{role}-0123456789abcdef\n"
        assert stat.S_IMODE(needle.stat().st_mode) == 0o600
    # No token printed.
    assert "glpat-" not in out.out + out.err and OWNER_TOKEN not in out.out + out.err
    assert str(cfg) in out.out


def test_installed_by_config_is_one_ee_config_reads(stand, person, tmp_path):
    """The rendered binding has the shape of the stand's own example config: the same top-level keys,
    the merger step and the triager crew (``testenv/stand-factory/ee-config.example.yaml``)."""
    yaml = pytest.importorskip("yaml")
    start, _state, run, _ = stand
    base = start("gitlab")
    src = _kaboo_with_ci(tmp_path, KABOO_CI)
    assert tr("new", "--forge", "gitlab", "--mode", "kaboo", "--id", "o4", "--kaboo-src", str(src), "--run", str(run),
              "--installed-by", str(bundle(tmp_path)), api=f"{base}/api/v4") == 0
    doc = yaml.safe_load((run / "also" / "binding" / "ee-config.yaml").read_text())
    assert doc["version"] == 1 and set(doc) == {"version", "credentials", "forges", "bindings"}
    for ref, spec in doc["credentials"].items():
        assert spec == {"kind": "file", "path": "secrets.yaml", "key": spec["key"]}, ref
    (forge,) = doc["forges"].values()
    assert forge["kind"] == "gitlab" and forge["host"] == "127.0.0.1"
    (b,) = doc["bindings"]
    assert b["id"] == "trial-o4" and b["project"] == "ee-trial/trial-o4" and b["tracker"] == {"kind": "forge"}
    assert set(b["roles"]) == {"triager", "merger"}
    step = b["steps"]["merger"]
    assert step["kind"] == "command" and step["run"][:3] == ["python3", "-I", "factory/factory-merger.py"]
    assert step["run"][step["run"].index("--project") + 1] == "ee-trial/trial-o4"
    assert step["secrets"] == {"FACTORY_MERGER_TOKEN": "role:merger"}
    triage = [c for c in b["crews"] if c.get("role") == "triager"]
    assert triage and triage[0]["prompt_file"] == "factory/triage-prompt.md"
    refs = set(doc["credentials"])
    assert {*forge["roles"].values(), *b["roles"].values(), *(c["credential"] for c in b["crews"] if "credential" in c)} <= refs


def test_installed_by_a_release_that_installs_kcfactory_is_refused(stand, person, tmp_path, capsys):
    start, state, run, _ = stand
    base = start("gitlab")
    src = _kaboo_with_ci(tmp_path, KABOO_CI)
    rc = tr("new", "--forge", "gitlab", "--mode", "kaboo", "--id", "o5", "--kaboo-src", str(src), "--run", str(run),
            "--installed-by", str(bundle(tmp_path, layout=".kcfactory")), api=f"{base}/api/v4")
    err = capsys.readouterr().err
    assert rc == 1 and "installs .kcfactory/" in err and "release before the move" in err
    bare = Path(state["git_base"]) / "ee-trial" / "trial-o5.git"
    assert subprocess.run(["git", "rev-parse", "--verify", "-q", "refs/heads/main"], cwd=bare).returncode != 0
    assert not (run / "also" / "binding").exists()
    assert [r["id"] for r in made.read(run)] == ["ee-trial/trial-o5"]     # made: trial-clean.sh deletes it


@pytest.mark.parametrize("bad, why", [
    ({"../evil.txt": "x"}, "outside its folder"),
    ({"/abs.txt": "x"}, "outside its folder"),
])
def test_installed_by_a_bundle_with_a_path_out_of_its_folder_is_refused(stand, person, tmp_path, capsys, bad, why):
    start, state, run, _ = stand
    base = start("gitlab")
    src = _kaboo_with_ci(tmp_path, KABOO_CI)
    rc = tr("new", "--forge", "gitlab", "--mode", "kaboo", "--id", "o6", "--kaboo-src", str(src), "--run", str(run),
            "--installed-by", str(bundle(tmp_path, extra=bad)), api=f"{base}/api/v4")
    assert rc == 1 and why in capsys.readouterr().err
    assert not state["projects"] and made.read(run) == []      # read before anything is made


def test_installed_by_needs_gitlab_kaboo_and_a_bundle_with_upgrade_py(stand, person, tmp_path, capsys):
    start, state, run, _ = stand
    base = start("gitlab")
    src = _kaboo_with_ci(tmp_path, KABOO_CI)
    rc = tr("new", "--forge", "gitlab", "--mode", "empty", "--id", "o7", "--run", str(run),
            "--installed-by", str(bundle(tmp_path)), api=f"{base}/api/v4")
    assert rc == 1 and "--mode kaboo" in capsys.readouterr().err
    gh = start("github")
    rc = tr("new", "--forge", "github", "--mode", "kaboo", "--id", "o7", "--kaboo-src", str(src), "--run", str(run),
            "--installed-by", str(bundle(tmp_path)), api=gh)
    assert rc == 1 and "GitLab only" in capsys.readouterr().err
    no_tool = tmp_path / "no-tool.zip"
    with zipfile.ZipFile(no_tool, "w") as zf:
        zf.writestr(f"{TOP}/COMMIT", "0" * 40 + "\n")
    rc = tr("new", "--forge", "gitlab", "--mode", "kaboo", "--id", "o7", "--kaboo-src", str(src), "--run", str(run),
            "--installed-by", str(no_tool), api=f"{base}/api/v4")
    assert rc == 1 and "tools/upgrade.py" in capsys.readouterr().err
    assert not state["projects"] and made.read(run) == []


# ---------------------------------------------------------------- #447: from a tag, stages, a green main


def _installer_checkout(tmp_path, layout="factory") -> Path:
    """The tester's installer checkout with the tag beta-0.1: the tree a bundle of it would hold."""
    src = tmp_path / "installer"
    src.mkdir()
    git(src, "init", "-q", "-b", "main")
    git(src, "config", "user.email", "t@example.invalid")
    git(src, "config", "user.name", "T")
    for name, text in {"tools/upgrade.py": OLD_UPGRADE.format(layout=layout), "templates/ci.gitlab.yml": CI_TEMPLATE,
                       "templates/triage-prompt.md": TRIAGE_TEMPLATE, "templates/review-calibration.md": "# c\n",
                       "factory/factory.example.yml": EXAMPLE_YML}.items():
        (src / name).parent.mkdir(parents=True, exist_ok=True)
        (src / name).write_text(text)
    git(src, "add", ".")
    git(src, "commit", "-q", "-m", "the installer before the move")
    git(src, "tag", "beta-0.1")
    (src / "later.txt").write_text("after the tag\n")
    git(src, "add", ".")
    git(src, "commit", "-q", "-m", "later")
    return src


KABOO_STAGES = "stages: [check, deploy]\ncheck:\n  stage: check\n  script: [ci/check.sh]\n"


def test_installed_by_tag_prepares_from_the_checkout_and_adds_the_test_stage(stand, person, tmp_path, capsys):
    start, state, run, _ = stand
    base = start("gitlab")
    src = _kaboo_with_ci(tmp_path, KABOO_STAGES)
    inst = _installer_checkout(tmp_path)
    rc = tr("new", "--forge", "gitlab", "--mode", "kaboo", "--id", "t1", "--kaboo-src", str(src), "--run", str(run),
            "--installed-by-tag", "--installer-src", str(inst), api=f"{base}/api/v4")
    out = capsys.readouterr()
    assert rc == 0, out.err
    bare = Path(state["git_base"]) / "ee-trial" / "trial-t1.git"
    assert has(bare, "factory/PACKAGE") and not has(bare, "later.txt")
    assert "beta-0.1" in show(bare, ".kcfactory/01-installed.md")
    assert git(inst, "rev-parse", "beta-0.1")[:12] in show(bare, ".kcfactory/01-installed.md")
    top = show(bare, ".gitlab-ci.yml")
    assert re.search(r"(?m)^stages: \[check, deploy, test\]$", top), top
    # main's first pipeline was asked for, of the commit pushed, before the binding was written.
    assert state["pipeline_asks"] and all(len(x or "") == 40 for x in state["pipeline_asks"])
    assert "main's first pipeline is green" in out.err
    assert (run / "also" / "binding" / "ee-config.yaml").is_file()


def test_installed_by_tag_without_that_tag_makes_nothing(stand, person, tmp_path, capsys):
    start, state, run, _ = stand
    base = start("gitlab")
    src = _kaboo_with_ci(tmp_path, KABOO_CI)
    inst = _installer_checkout(tmp_path)
    rc = tr("new", "--forge", "gitlab", "--mode", "kaboo", "--id", "t2", "--kaboo-src", str(src), "--run", str(run),
            "--installed-by-tag", "beta-0.9", "--installer-src", str(inst), api=f"{base}/api/v4")
    assert rc == 1 and "has no tag beta-0.9" in capsys.readouterr().err
    assert not state["projects"] and made.read(run) == []


@pytest.mark.parametrize("status", ["failed", "canceled"])
def test_a_red_first_pipeline_stops_new_with_one_line(stand, person, tmp_path, capsys, status):
    start, state, run, _ = stand
    base = start("gitlab")
    state["pipeline"] = status
    src = _kaboo_with_ci(tmp_path, KABOO_CI)
    rc = tr("new", "--forge", "gitlab", "--mode", "kaboo", "--id", "t3", "--kaboo-src", str(src), "--run", str(run),
            "--installed-by-tag", "--installer-src", str(_installer_checkout(tmp_path)), api=f"{base}/api/v4")
    err = capsys.readouterr().err
    assert rc == 1, err
    line = next(ln for ln in err.splitlines() if "first pipeline" in ln)
    assert f"main's first pipeline is {status}" in line and "/-/pipelines/7" in line and "made.jsonl" in line
    assert not (run / "also" / "binding").exists()
    assert [r["id"] for r in made.read(run)] == ["ee-trial/trial-t3"]     # trial-clean.sh deletes it


def test_no_first_pipeline_within_the_wait_stops_new(stand, person, tmp_path, capsys, monkeypatch):
    start, state, run, _ = stand
    base = start("gitlab")
    state["pipeline"] = None
    monkeypatch.setattr(trial_repo, "PIPELINE_WAIT", 0)
    src = _kaboo_with_ci(tmp_path, KABOO_CI)
    rc = tr("new", "--forge", "gitlab", "--mode", "kaboo", "--id", "t4", "--kaboo-src", str(src), "--run", str(run),
            "--installed-by-tag", "--installer-src", str(_installer_checkout(tmp_path)), api=f"{base}/api/v4")
    assert rc == 1 and "is not there after 0 s" in capsys.readouterr().err


@pytest.mark.parametrize("text, want", [
    ("stages: [check, deploy]\n", "stages: [check, deploy, test]\n"),
    ("stages: [test, deploy]\n", "stages: [test, deploy]\n"),
    ("stages:\n  - check\n  - deploy\njob:\n  script: [x]\n", "stages:\n  - check\n  - deploy\n  - test\njob:\n  script: [x]\n"),
    ("job:\n  script: [x]\n", "job:\n  script: [x]\n"),
])
def test_add_stages_adds_what_the_factory_s_jobs_use_when_stages_are_declared(text, want):
    assert trial_repo.add_stages(text, ["test"]) == want


def test_a_repository_made_again_after_its_clean_gets_a_line_of_its_own(stand, kaboo, capsys):
    """#447: the first line was removed by trial-clean.sh (cleaned.jsonl); the repository made again
    under the same id is a new line, so trial-clean.sh deletes it too."""
    start, state, run, _ = stand
    base = start("gitlab")
    src, _ = kaboo
    args = ("new", "--forge", "gitlab", "--mode", "kaboo", "--id", "t5", "--kaboo-src", str(src), "--run", str(run))
    assert tr(*args, api=f"{base}/api/v4") == 0
    del state["projects"]["ee-trial/trial-t5"]              # trial-clean.sh deleted it and wrote its line
    first = made.read(run)
    (run / made.CLEANED).write_text(json.dumps({"ts": first[0]["ts"], "kind": "repository", "forge": "gitlab",
                                                "id": "ee-trial/trial-t5", "how": "deleted", "line": 0}) + "\n")
    assert tr(*args, api=f"{base}/api/v4") == 0             # within the same second: no clock is read
    lines = made.read(run)
    assert [r["id"] for r in lines] == ["ee-trial/trial-t5"] * 2
    done = made.cleaned(run)
    assert made.is_open(1, lines[1], done) and not made.is_open(0, lines[0], done)


@pytest.mark.parametrize("extra, why", [
    (["--installed-by", "x.zip", "--installed-by-tag"], "name the release once"),
    (["--installer-src", "/nowhere"], "--installer-src goes with --installed-by-tag"),
])
def test_installed_by_and_the_tag_and_installer_src_alone_are_refused(stand, tmp_path, capsys, extra, why):
    start, state, run, _ = stand
    base = start("gitlab")
    rc = tr("new", "--forge", "gitlab", "--mode", "kaboo", "--id", "t6", "--kaboo-src", str(tmp_path), "--run",
            str(run), *extra, api=f"{base}/api/v4")
    assert rc == 1 and why in capsys.readouterr().err
    assert not state["projects"] and made.read(run) == []


# ---------------------------------------------------------------- #276 item 1: the trial group

def test_the_group_is_trial_group_of_stand_yaml_and_is_named(stand, kaboo, capsys):
    start, state, run, st = stand
    state["groups"] = {"factory-stand": 61}
    (st / "stand.yaml").write_text(f"kaboo_tag: {TAG}\ntrial_group: factory-stand\n")
    base = start("gitlab")
    assert tr("new", "--forge", "gitlab", "--mode", "empty", "--id", "g7", "--run", str(run), api=f"{base}/api/v4") == 0
    out = capsys.readouterr()
    assert out.out.strip() == "factory-stand/trial-g7"
    assert "group factory-stand (trial_group of stand.yaml)" in out.err
    assert state["projects"]["factory-stand/trial-g7"]["body"]["namespace_id"] == 61
    assert [r["id"] for r in made.read(run)] == ["factory-stand/trial-g7"]
    assert tr("delete", "--forge", "gitlab", "--id", "g7", api=f"{base}/api/v4") == 0
    assert "group factory-stand" in capsys.readouterr().err
    assert "factory-stand/trial-g7" not in state["projects"]


def test_without_trial_group_the_tool_says_it_uses_ee_trial(stand, capsys):
    start, state, run, _ = stand
    base = start("gitlab")
    assert tr("new", "--forge", "gitlab", "--mode", "empty", "--id", "g8", "--run", str(run), api=f"{base}/api/v4") == 0
    assert "group ee-trial (stand.yaml names no trial_group)" in capsys.readouterr().err


def test_a_group_the_stand_does_not_have_is_refused_by_name_and_makes_nothing(stand, capsys):
    start, state, run, st = stand
    (st / "stand.yaml").write_text("trial_group: nowhere\n")
    base = start("gitlab")
    assert tr("new", "--forge", "gitlab", "--mode", "empty", "--id", "g9", "--run", str(run), api=f"{base}/api/v4") == 1
    err = capsys.readouterr().err
    assert "the stand has no group nowhere: set trial_group in stand.yaml" in err
    assert not [p for m, p in calls(state, "POST")]


@pytest.mark.parametrize("bad", ["../x", "-x", "a b"])
def test_a_trial_group_that_is_not_a_group_path_is_refused(stand, capsys, bad):
    start, state, run, st = stand
    (st / "stand.yaml").write_text(f"trial_group: '{bad}'\n")
    base = start("gitlab")
    assert tr("new", "--forge", "gitlab", "--mode", "empty", "--id", "gx", "--run", str(run), api=f"{base}/api/v4") == 1
    assert "is not a group path" in capsys.readouterr().err
    assert not state["calls"]


def test_the_seeds_group_as_trial_group_gets_a_warning_and_the_repository(stand, capsys):
    """#442 item 3, as the owner decided on !458: ee-probe is the seed's group (its role tokens
    reach every project there); new warns in one line naming ee-trial and docs/stand.md, and goes
    on, so runs whose stand.yaml still names it are not stopped."""
    start, state, run, st = stand
    (st / "stand.yaml").write_text("trial_group: ee-probe\n")
    state["groups"]["ee-probe"] = 12
    base = start("gitlab")
    assert tr("new", "--forge", "gitlab", "--mode", "empty", "--id", "gp", "--run", str(run), api=f"{base}/api/v4") == 0
    out = capsys.readouterr()
    warn = [ln for ln in out.err.splitlines() if "warning" in ln]
    assert len(warn) == 1 and "ee-trial" in warn[0] and "docs/stand.md" in warn[0], out.err
    assert out.out.strip() == "ee-probe/trial-gp"
    assert state["projects"]["ee-probe/trial-gp"]["body"]["namespace_id"] == 12
    assert [r["id"] for r in made.read(run)] == ["ee-probe/trial-gp"]
    # delete has nothing to warn about, and removes it.
    assert tr("delete", "--forge", "gitlab", "--id", "gp", api=f"{base}/api/v4") == 0
    assert "warning" not in capsys.readouterr().err
    assert "ee-probe/trial-gp" not in state["projects"]


@pytest.mark.repo_wide   # #495: reads the real testenv/
def test_the_example_stand_yaml_and_docs_stand_md_agree():
    """#442 item 3: the example names trial_group ee-trial, and every key docs/stand.md lists."""
    text = (TRIAL / "stand.yaml.example").read_text()
    example = trial_repo.flat_yaml(text)
    assert example["trial_group"] == trial_repo.GROUP == "ee-trial"
    named = set(re.findall(r"(?m)^#? ?([A-Za-z_][A-Za-z0-9_]*): ", text))  # a commented key is named too
    doc = (EE / "docs" / "stand.md").read_text()
    row = next(ln for ln in doc.splitlines() if ln.startswith("| `stand.yaml` |"))
    keys = set(re.findall(r"`([a-z_A-Z0-9]+)`", row.split("|")[2])) - {"pro", "free", "ee-trial"}
    assert keys <= named, keys - named
    assert "stand.yaml.example" in doc
