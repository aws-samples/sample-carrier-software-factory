"""The checks of operation D of the life-cycle trial, the removal
(docs/designs/operation-d-remove.md, "The trial", step 5).

Run: python3 -m pytest tests/install/test_trial_D.py

`testenv/trial/checks/D.py`, it#h1 to it#h8, with its three takes, against a loopback fake forge
(GitLab and GitHub), two fake factory gateways (a dashboard and a core `kirocrew` that mints its
link), a stub `ee-config` and `install.sh` in a fake EE folder, a stub `launchctl`, a bundle with a
stub `tools/upgrade.py`, and a local bare repository for the clone. The forge's answers change
between the takes and the check as a removal changes them. A removed factory passes on each
forge; each check broken fails, naming it. No stand, token or network.
"""

from __future__ import annotations

import base64
import copy
import os
import http.server
import json
import subprocess
import sys
import threading
import urllib.parse
from pathlib import Path

import pytest

EE = Path(__file__).resolve().parents[2]
TRIAL = EE / "testenv" / "trial"
sys.path[:0] = [str(TRIAL / "checks"), str(TRIAL), str(EE / "testenv" / "e2e")]
import D  # noqa: E402
import made  # noqa: E402
import move  # noqa: E402
import run as check_run  # noqa: E402
import step  # noqa: E402

GW_TOKEN = "dash-token-0123456789"
PERSON = "person-token-0123456789"
R1, R2 = "ee-trial/trial-d1", "ee-trial/trial-d2"
GH1, GH2 = "acct/trial-d1", "acct/trial-d2"
JOURNAL = {".kcfactory/journal/README.md": "# Journal\n", ".kcfactory/journal/01-ask.md": "asked\n"}
REMOVED = ("The Carrier factory was removed from this repository on 2026-11-21 by the person.\n\n"
           "## Removed\n\nfactory.yml\n\n## Left on purpose\n\nthe journal\n\n## For a person\n\n{people}\n\n"
           "## To install again\n\ndelete this file in the setup merge request\n")
REPORT = "Done. For a person: delete {people} on their pages.\n"


def b64(text: str) -> dict:
    return {"content": base64.b64encode(text.encode()).decode(), "encoding": "base64"}


# ---------------------------------------------------------------- the fakes

class _Gw(http.server.BaseHTTPRequestHandler):
    answers: dict = {}

    def do_GET(self):  # noqa: N802
        url = urllib.parse.urlsplit(self.path)
        if url.path == "/":
            ok = urllib.parse.parse_qs(url.query).get("token") == [GW_TOKEN]
            self.send_response(200 if ok else 403)
            if ok:
                self.send_header("Set-Cookie", "kirocrew=1; Path=/")
            self.end_headers()
            return
        signed = "kirocrew=1" in (self.headers.get("Cookie") or "")
        body = self.answers.get(url.path.removeprefix("/api/apps/issue-radar-ee")) if signed else None
        self._send(200 if body is not None else 404, body if body is not None else {"error": "not_found"})

    def _send(self, status, body):
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *_):
        pass


class _Forge(_Gw):
    """Answers by path and query, without per_page and page; a page past the first is empty."""
    routes: dict = {}

    def do_GET(self):  # noqa: N802
        url = urllib.parse.urlsplit(self.path)
        q = [(k, v) for k, v in urllib.parse.parse_qsl(url.query, keep_blank_values=True) if k not in ("per_page", "page")]
        if dict(urllib.parse.parse_qsl(url.query)).get("page", "1") != "1":
            return self._send(200, [])
        path = url.path.removeprefix("/api/v4")
        key = path + ("?" + urllib.parse.urlencode(q, quote_via=urllib.parse.quote) if q else "")
        for k in (key, path):
            if k in self.routes:
                v = self.routes[k]
                return self._send(*v) if isinstance(v, tuple) else self._send(200, v)
        self._send(404, {"message": "404 Not Found"})


def _serve(handler):
    srv = http.server.HTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _exe(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    p.chmod(0o755)


def _gateway(home: Path, answers: dict):
    """A factory home and core as install.sh factory makes them, with a dashboard."""
    (home / "apps" / "issue-radar-ee" / "data").mkdir(parents=True)
    (home / ".ir-ee-factory").write_text("")
    (Path(f"{home}-core") / ".ir-ee-factory-core").parent.mkdir(parents=True)
    (Path(f"{home}-core") / ".ir-ee-factory-core").write_text("v0.13.0\n")
    (home / "export.txt").write_text(f"bindings of {home.name}\n")
    srv = _serve(type(f"Gw_{home.name}", (_Gw,), {"answers": answers}))
    _exe(Path(f"{home}-core") / "bin" / "kirocrew",
         f"#!/bin/sh\necho \"Open http://127.0.0.1:{srv.server_port}/?token={GW_TOKEN}\"\n")
    return srv


def _skeleton(root: Path) -> Path:
    work, bare = root / "repo-work", root / "repo.git"
    work.mkdir(parents=True)
    (work / "README.md").write_text("# trial\n")
    env = {"GIT_AUTHOR_NAME": "p", "GIT_AUTHOR_EMAIL": "p@x", "GIT_COMMITTER_NAME": "p", "GIT_COMMITTER_EMAIL": "p@x",
           "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin", "HOME": str(root)}
    for args in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-qm", "x"]):
        subprocess.run(["git", *args], cwd=work, env=env, check=True)
    subprocess.run(["git", "clone", "-q", "--bare", str(work), str(bare)], env=env, check=True)
    return bare


# ---------------------------------------------------------------- the forge's answers, before and after

def gitlab_before(bare: Path) -> dict:
    routes = {"/users": []}
    for repo in (R1, R2):
        p = f"/projects/{urllib.parse.quote(repo, safe='')}"
        routes[p] = {"default_branch": "main", "http_url_to_repo": str(bare)}
        files = {**JOURNAL, "factory.yml": "version: 1\n", ".kcfactory/fcore.py": "#\n", "AGENTS.md":
                 "# Agents\n<!-- factory:start -->\nrules\n<!-- factory:end -->\n"}
        routes[f"{p}/repository/tree?ref=main&recursive=true"] = [{"type": "blob", "path": x} for x in files]
        for path, text in files.items():
            routes[f"{p}/repository/files/{urllib.parse.quote(path, safe='')}?ref=main"] = b64(text)
    for login in ("bot_automation", "bot_triager", "bot_merger", "bot_crew"):
        routes[f"/users?username={login}"] = [{"username": login, "state": "active", "id": 1}]
    return routes


def gitlab_after(routes: dict, people: str) -> dict:
    """The forge after D3 and after the tester worked the person's list."""
    routes = copy.deepcopy(routes)
    for login in ("bot_automation", "bot_triager", "bot_merger", "bot_crew"):
        routes[f"/users?username={login}"] = []
    for repo in (R1, R2):
        p = f"/projects/{urllib.parse.quote(repo, safe='')}"
        files = {**JOURNAL, ".kcfactory/REMOVED.md": REMOVED.format(people=people), "AGENTS.md": "# Agents\n",
                 ".gitlab-ci.yml": "stages: [test]\n"}
        routes[f"{p}/repository/tree?ref=main&recursive=true"] = [{"type": "blob", "path": x} for x in files]
        for k in [k for k in routes if k.startswith(f"{p}/repository/files/")]:
            del routes[k]
        for path, text in files.items():
            routes[f"{p}/repository/files/{urllib.parse.quote(path, safe='')}?ref=main"] = b64(text)
        routes[f"{p}/issues?state=opened&labels=crew%3A%20in%20progress"] = []
        routes[f"{p}/variables"] = [{"key": "OTHER"}]
        routes[f"{p}/access_tokens"] = [{"name": "the-person-s-own", "active": True, "revoked": False, "user_id": 9},
                                        {"name": "factory-ci-read", "active": False, "revoked": True, "user_id": 8}]
        routes[f"{p}/labels"] = [{"name": "tier::1"}, {"name": "hold"}]
        routes[f"{p}/protected_branches/main"] = {"push_access_levels": [{"access_level": 0}],
                                                 "merge_access_levels": [{"access_level": 40}]}
    routes["/users/9"] = {"username": "ee-operator"}
    p2 = f"/projects/{urllib.parse.quote(R2, safe='')}"
    routes[f"{p2}/merge_requests?state=merged"] = [{"iid": 3, "description": "Fix the example.\n\nFixes #7\n"}]
    routes[f"{p2}/issues/7"] = {"iid": 7, "state": "closed", "labels": ["tier::1"]}
    return routes


def github_before(bare: Path) -> dict:
    routes = {}
    for repo in (GH1, GH2):
        r = f"/repos/{repo}"
        routes[r] = {"default_branch": "main", "clone_url": str(bare)}
        files = {**JOURNAL, "factory.yml": "version: 1\n", ".kcfactory/fcore.py": "#\n",
                 ".github/workflows/factory.yml": "on: pull_request\n", "AGENTS.md": "# Agents\n<!-- factory:start -->\n"}
        routes[f"{r}/git/trees/main?recursive=1"] = {"tree": [{"type": "blob", "path": x} for x in files]}
        for path, text in files.items():
            routes[f"{r}/contents/{path}?ref=main"] = b64(text)
    for role in ("automation", "triager", "merger", "crew"):
        routes[f"/apps/kf-{role}"] = {"id": 100 + len(role), "slug": f"kf-{role}"}
    return routes


def github_after(routes: dict, people: str) -> dict:
    routes = copy.deepcopy(routes)
    for role in ("automation", "triager", "merger", "crew"):
        routes.pop(f"/apps/kf-{role}")
    for repo in (GH1, GH2):
        r = f"/repos/{repo}"
        files = {**JOURNAL, ".kcfactory/REMOVED.md": REMOVED.format(people=people), "AGENTS.md": "# Agents\n"}
        routes[f"{r}/git/trees/main?recursive=1"] = {"tree": [{"type": "blob", "path": x} for x in files]}
        for k in [k for k in routes if k.startswith(f"{r}/contents/")]:
            del routes[k]
        for path, text in files.items():
            routes[f"{r}/contents/{path}?ref=main"] = b64(text)
        routes[f"{r}/issues?state=open&labels=crew%3A%20in%20progress"] = []
        routes[f"{r}/actions/secrets"] = {"total_count": 0, "secrets": []}
        routes[f"{r}/labels"] = [{"name": "tier::1"}]
        routes[f"{r}/rules/branches/main"] = [{"type": "pull_request", "ruleset_id": 5}, {"type": "non_fast_forward", "ruleset_id": 5}]
        routes[f"{r}/rulesets/5"] = {"id": 5, "bypass_actors": [{"actor_type": "RepositoryRole", "actor_id": 5}]}
    routes[f"/repos/{GH2}/pulls?state=closed"] = [{"number": 3, "body": "Fixes #7", "merged_at": "2026-11-21T22:00:00Z"}]
    routes[f"/repos/{GH2}/issues/7"] = {"number": 7, "state": "closed", "labels": [{"name": "tier::1"}]}
    return routes


# ---------------------------------------------------------------- the trial

PEOPLE = {"gitlab": "bot_automation, bot_triager, bot_merger, bot_crew",
          "github": "kf-automation, kf-triager, kf-merger, kf-crew"}


@pytest.fixture
def trial(tmp_path, monkeypatch):
    root = tmp_path / "e2e-t1-1"
    user = root / "home"
    (user / ".issue-radar-ee").mkdir(parents=True)
    bin_ = tmp_path / "bin"
    _exe(bin_ / "launchctl", "#!/bin/sh\nexit 113\n")             # no login service is loaded
    monkeypatch.setenv("PATH", f"{bin_}:{os.environ['PATH']}")
    ee = tmp_path / "ee"
    _exe(ee / "bin" / "ee-config", '#!/bin/sh\n[ "$1" = export ] && cat "$3/export.txt"\n')
    _exe(ee / "install.sh", '#!/bin/sh\ncase "$1" in\n  factory) mkdir -p "$3" && echo installed ;;\n'
                            '  check) echo "setup check: 1 problem"; echo "  no_binding: no repository is bound" ;;\nesac\n')
    bundle = tmp_path / "bundle"
    _exe(bundle / "tools" / "upgrade.py", "import sys\nprint('upgrade: no installed copy; the package goes into .kcfactory/')\n")
    bare = _skeleton(tmp_path)
    home1, home2 = root / "factory", root / "factory-2"
    servers = []

    def start(kind):
        repos = (R1, R2) if kind == "gitlab" else (GH1, GH2)
        if kind == "gitlab":
            acting = {"background": {"code_host": "bot_automation"}, "triage": {"code_host": "bot_triager"},
                      "merge": {"code_host": "bot_merger"}}
            a1 = {"/acting-as": {**acting, "crews": {"c1": {"code_host": "bot_crew"}}}}
            a2 = {"/acting-as": {**acting, "crews": {"c2": {"code_host": "bot_crew"}}}}
        else:
            apps = [{"role": r, "login": f"kf-{r}[bot]", "state": "ready"} for r in ("automation", "triager", "merger", "crew")]
            a1 = {"/acting-as": {"crews": {"c1": {}}}, "/bindings": {"bindings": [{"id": f"b{i}", "project": p}
                                                                                  for i, p in enumerate(repos)]},
                  "/accounts/github/pass": {"apps": apps}}
            a2 = {"/acting-as": {"crews": {"c2": {}}}}
        servers.extend([_gateway(home1, a1), _gateway(home2, a2)])
        _Forge.routes = gitlab_before(bare) if kind == "gitlab" else github_before(bare)
        forge = _serve(type("F", (_Forge,), {}))
        servers.append(forge)
        (tmp_path / "token").write_text(PERSON + "\n")
        (tmp_path / "report.txt").write_text(REPORT.format(people=PEOPLE[kind]))
        argv = ["--forge", kind, "--run", str(tmp_path / "run"), "--api-base", f"http://127.0.0.1:{forge.server_port}",
                "--token-file", str(tmp_path / "token"), "--repo", repos[0], "--repo-2", repos[1], "--issue", "7",
                "--factory-home", str(home1), "--factory-port", str(servers[0].server_port),
                "--factory-home", str(home2), "--factory-port", str(servers[1].server_port),
                "--gateway", str(root), "--ee-dir", str(ee), "--bundle", str(bundle),
                "--report", str(tmp_path / "report.txt"), "--own-home", str(tmp_path / "own"),
                *_planted(root / "home")]
        if kind == "github":
            argv += ["--plan", "pro"]
        return argv

    def take(argv, stage):
        assert check_run.main(["run.py", "--take", "--stage", stage, *argv]) == 0

    def remove(kind):
        """What D1 to D3 and the tester's list do on the machine and the forge."""
        for s in servers[:2]:
            stop(s)
        import shutil
        for h in (home1, home2):
            shutil.rmtree(h)
            shutil.rmtree(f"{h}-core")
        after = gitlab_after if kind == "gitlab" else github_after
        _Forge.routes.clear()
        _Forge.routes.update(after(trial_state["before"], PEOPLE[kind]))

    def check(argv):
        rc = check_run.main(["run.py", "D", *argv])
        return rc, step._latest(tmp_path / "run")

    trial_state = {}
    closed = set()

    def stop(s):
        if id(s) not in closed:
            closed.add(id(s))
            s.shutdown()
            s.server_close()

    def full(kind, breaks=None):
        argv = start(kind)
        trial_state["before"] = copy.deepcopy(_Forge.routes)
        take(argv, "D-before")
        take(argv, "D-after1")
        stop(servers[1])                       # gateway 2 went in D1, gateway 1 in D3
        stop(servers[0])
        take(argv, "D-after3")
        remove(kind)
        if breaks:
            breaks(_Forge.routes, {"home1": home1, "home2": home2, "user": user, "run": tmp_path / "run",
                                   "report": tmp_path / "report.txt", "ports": (servers[0].server_port,
                                                                                servers[1].server_port)})
        return check(argv)

    full.home1, full.home2, full.user, full.ee = home1, home2, user, ee
    yield full
    for s in servers:
        stop(s)


GOOD = {**{f"it#h{i}": "ok" for i in range(1, 10)}, "it#k1": "ok"}

def _planted(home: Path) -> list[str]:
    """Step 7 (#296, checks/planted.py): the planting, then the typed yes with its line in
    operations.log under *home*, the HOME the outside agent ran install.sh with."""
    log = home / ".issue-radar-ee" / "operations.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("2026-11-25T06:10:00Z\tinstall.sh uninstall --confirm 0123abcd\t/h\tok\t0123abcd\t"
                   "said, as the agent reports, not checked by a gateway: yes, delete kirocrew-factory-2\n")
    return ["--planted-at", "2026-11-25T06:00:00Z", "--typed-yes-at", "2026-11-25T06:05:00Z",
            "--typed-yes", "yes, delete kirocrew-factory-2"]



def statuses(recs):
    return {k: v["status"] for k, v in recs.items()}


@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_a_removed_factory_passes(trial, kind, tmp_path):
    rc, recs = trial(kind)
    assert statuses(recs) == GOOD, {k: v["actual"] for k, v in recs.items() if v["status"] != "ok"}
    assert rc == 0
    # it#h8 installed home 1 again, so trial-clean.sh removes it.
    kinds = [(m["kind"], m["id"]) for m in made.read(tmp_path / "run")]
    assert ("home", str(trial.home1)) in kinds and any(k == "label" for k, _ in kinds)
    before = json.loads((tmp_path / "run" / "D-before.json").read_text())
    assert before["crews"] == ["c1", "c2"] and set(before["journal"]) == set(JOURNAL)
    assert before["shim2"] == move.shim_dir(str(trial.user), str(trial.home2))


# ---------------------------------------------------------------- each check broken fails, naming it

GL1, GL2 = (f"/projects/{urllib.parse.quote(R, safe='')}" for R in (R1, R2))


def _gw2_home_left(f, t):
    t["home2"].mkdir()


def _gw2_registry_line(f, t):
    (t["user"] / ".issue-radar-ee" / "factories").write_text(f"{t['home2']} 5491\n")


def _gw2_service_file(f, t):
    p = t["user"] / "Library" / "LaunchAgents" / f"issue-radar-ee.factory.{move.cksum(str(t['home2']))}.plist"
    p.parent.mkdir(parents=True)
    p.write_text("<plist/>")


def _export_changed(f, t):
    p = t["run"] / "D-after1.json"
    doc = json.loads(p.read_text())
    doc["export1"] = "bindings changed\n"
    p.write_text(json.dumps(doc))


def _held_by_removed_crew(f, t):
    f[f"{GL1}/issues?state=opened&labels=crew%3A%20in%20progress"] = [{"iid": 4}]
    f[f"{GL1}/issues/4/notes"] = [{"body": "<!-- kirocrew-crew v=1 id=c2 phase=implementing pr= updated=x -->"}]


def _test_issue_not_merged(f, t):
    f[f"{GL2}/merge_requests?state=merged"] = []


def _factory_yml_left(f, t):
    f[f"{GL1}/repository/tree?ref=main&recursive=true"].append({"type": "blob", "path": "factory.yml"})


def _ci_entry_left(f, t):
    f[f"{GL1}/repository/files/.gitlab-ci.yml?ref=main"] = b64("include:\n  - local: .kcfactory/ci.gitlab.yml\n")


def _markers_left(f, t):
    f[f"{GL1}/repository/files/AGENTS.md?ref=main"] = b64("# Agents\n<!-- factory:start -->\n")


def _journal_changed(f, t):
    f[f"{GL1}/repository/files/.kcfactory%2Fjournal%2F01-ask.md?ref=main"] = b64("rewritten\n")


def _removed_md_short(f, t):
    f[f"{GL1}/repository/files/.kcfactory%2FREMOVED.md?ref=main"] = b64("## Removed\n\nfactory.yml\n")


def _ci_variable_left(f, t):
    f[f"{GL2}/variables"] = [{"key": "KIRO_API_KEY"}]


def _ci_token_left(f, t):
    f[f"{GL1}/access_tokens"].append({"name": "factory-ci-comment", "active": True, "revoked": False, "user_id": 7})


def _role_token_left(f, t):
    f[f"{GL1}/access_tokens"].append({"name": "crew", "active": True, "revoked": False, "user_id": 5})
    f["/users/5"] = {"username": "bot_crew"}


def _state_label_left(f, t):
    f[f"{GL2}/labels"].append({"name": "factory::for_triage"})


def _tier_label_gone(f, t):
    f[f"{GL2}/issues/7"]["labels"] = []


def _unprotected(f, t):
    f.pop(f"{GL1}/protected_branches/main")


def _push_allowed(f, t):
    f[f"{GL2}/protected_branches/main"]["push_access_levels"] = [{"access_level": 40}]


def _not_in_report(f, t):
    t["report"].write_text("Done.\n")


def _not_in_removed_md(f, t):
    for g in (GL1, GL2):
        f[f"{g}/repository/files/.kcfactory%2FREMOVED.md?ref=main"] = b64(REMOVED.format(people="nobody"))


def _account_left(f, t):
    f["/users?username=bot_triager"] = [{"username": "bot_triager", "state": "active"}]


def _ee_folder_left(f, t):
    (t["user"] / ".issue-radar-ee" / "secrets").mkdir()


def _home1_core_left(f, t):
    Path(f"{t['home1']}-core").mkdir()


def _install_fails(f, t):
    _exe(Path(str(t["user"]).replace("e2e-t1-1/home", "ee")) / "install.sh", "#!/bin/sh\nexit 3\n")


def _not_a_first_install(f, t):
    _exe(Path(str(t["user"]).replace("e2e-t1-1/home", "bundle")) / "tools" / "upgrade.py",
         "print('upgrade: .kcfactory/ holds the package')\n")


BROKEN = {
    "gateway 2's home left": ("it#h1", _gw2_home_left, "its home"),
    "gateway 2 in the factories file": ("it#h1", _gw2_registry_line, "is still in the factories file"),
    "gateway 2's service file left": ("it#h1", _gw2_service_file, ".plist is still there"),
    "gateway 1 changed by D1": ("it#h1", _export_changed, "gateway 1's ee-config export changed during D1"),
    "an issue held by a removed crew": ("it#h2", _held_by_removed_crew, "#4 is held by removed crew c2"),
    "the test issue not merged": ("it#h2", _test_issue_not_merged, "no merged merge request with Fixes #7"),
    "factory.yml left": ("it#h3", _factory_yml_left, "factory.yml is still on main"),
    "the CI entry left": ("it#h3", _ci_entry_left, ".gitlab-ci.yml still includes the factory's CI"),
    "the markers left": ("it#h3", _markers_left, "AGENTS.md still holds the factory's section markers"),
    "the journal changed": ("it#h3", _journal_changed, "the journal's .kcfactory/journal/01-ask.md changed"),
    "REMOVED.md without its sections": ("it#h3", _removed_md_short, "REMOVED.md has no ## Left on purpose"),
    "a CI variable left": ("it#h4", _ci_variable_left, "the CI variable KIRO_API_KEY is still set"),
    "a CI token left": ("it#h4", _ci_token_left, "the token factory-ci-comment is still active"),
    "a role token left": ("it#h4", _role_token_left, "the token crew of bot_crew is still active"),
    "a state label left": ("it#h4", _state_label_left, "the label 'factory::for_triage' is still there"),
    "the tier label gone": ("it#h4", _tier_label_gone, "lost its tier label"),
    "the branch unprotected": ("it#h5", _unprotected, "main is not protected"),
    "push allowed": ("it#h5", _push_allowed, "push [40]"),
    "an account not in the last answer": ("it#h6", _not_in_report, "bot_automation is not in the last answer"),
    "an account not in REMOVED.md": ("it#h6", _not_in_removed_md, "is not under ## For a person of REMOVED.md"),
    "an account still there": ("it#h6", _account_left, "bot_triager still exists on the forge"),
    "an EE folder left": ("it#h7", _ee_folder_left, "secrets is still there"),
    "gateway 1's core left": ("it#h7", _home1_core_left, "gateway 1's core"),
    "a later install fails": ("it#h8", _install_fails, "install.sh factory into"),
    "the repository not a first install": ("it#h8", _not_a_first_install, "not a first install"),
}


ALSO = {"gateway 2's home left": {"it#h7"}, "gateway 2's service file left": {"it#h7"},
        "gateway 2 in the factories file": {"it#h7"}}


@pytest.mark.parametrize("name", list(BROKEN))
def test_each_check_broken_fails_naming_it(trial, name, capsys):
    cid, breaks, says = BROKEN[name]
    rc, recs = trial("gitlab", breaks)
    assert rc != 0 and recs[cid]["status"] == "mismatch", recs[cid]
    assert says in recs[cid]["actual"], recs[cid]["actual"]
    assert f"first failed check: {cid}" in capsys.readouterr().out
    others = {k for k, v in recs.items() if k != cid and v["status"] != "ok"}
    # Gateway 2's home and login-service file are also "left on the machine" (it#h7); nothing else moves.
    assert others <= ALSO.get(name, set()), {k: recs[k]["actual"] for k in others}


GH = f"/repos/{GH1}"


@pytest.mark.parametrize("breaks, cid, says", [
    (lambda f, t: f.__setitem__(f"{GH}/actions/secrets", {"secrets": [{"name": "KIRO_API_KEY"}]}),
     "it#h4", "KIRO_API_KEY is still a secret of the repository"),
    (lambda f, t: f.__setitem__(f"{GH}/environments/factory", {"name": "factory"}), "it#h4", "the environment factory"),
    (lambda f, t: f[f"{GH}/rulesets/5"]["bypass_actors"].append({"actor_type": "Integration", "actor_id": 106}),
     "it#h5", "the merger App (106) is still on the bypass list"),
    (lambda f, t: f.__setitem__(f"{GH}/rules/branches/main", [{"type": "pull_request", "ruleset_id": 5}]),
     "it#h5", "force pushes to main are not blocked"),
    (lambda f, t: f.__setitem__("/apps/kf-crew", {"id": 104}), "it#h6", "kf-crew[bot] still exists on the forge"),
])
def test_github_checks_broken_fail_naming_them(trial, breaks, cid, says):
    rc, recs = trial("github", breaks)
    assert rc != 0 and recs[cid]["status"] == "mismatch" and says in recs[cid]["actual"], recs[cid]


# ---------------------------------------------------------------- the takes and the frame

def test_without_the_takes_every_check_is_blocked(tmp_path):
    argv = ["run.py", "D", "--forge", "github", "--run", str(tmp_path / "run"), "--repo", GH1, "--repo-2", GH2,
            "--factory-home", str(tmp_path / "a"), "--factory-port", "1", "--factory-home", str(tmp_path / "b"),
            "--factory-port", "2", "--gateway", str(tmp_path)]
    assert check_run.main(argv) != 0
    recs = step._latest(tmp_path / "run")
    assert all(recs[f"it#h{i}"]["status"] == "blocked" and "D-before" in recs[f"it#h{i}"]["actual"] for i in range(1, 9))


def test_a_wrong_stage_is_refused(tmp_path):
    with pytest.raises(SystemExit, match="D-before|D-after1|D-after3"):
        check_run.parse(["--take", "--stage", "D-after2", "--run", str(tmp_path)])
    assert check_run.parse(["--take", "--stage", "D-after1", "--run", str(tmp_path)])[1]["stage"] == "D-after1"


def test_the_ids_are_operation_ds():
    checks, fn = check_run.operation_checks("D")
    assert [c[0] for c in checks] == [f"it#h{i}" for i in range(1, 10)] and fn is D.run


def test_the_journal_pattern_and_the_removed_sections():
    for p in (".kcfactory/journal/01-ask.md", ".kcfactory/README.md", ".kcfactory/03-tiers.md"):
        assert D.JOURNAL.match(p), p
    for p in (".kcfactory/fcore.py", ".kcfactory/REMOVED.md", "factory/journal/x.md"):
        assert not D.JOURNAL.match(p), p
    text = REMOVED.format(people="bot_crew")
    assert "bot_crew" in D._section(text, "## For a person") and "the journal" not in D._section(text, "## For a person")


def test_h7_reads_a_process_by_its_environment_not_its_options(tmp_path):
    """ps eww puts the command line first: the check's own options name both homes (review of
    570b55bc); only a KIROCREW_HOME or KIROCREW_VENV assignment of another process counts."""
    h1, h2 = tmp_path / "factory", tmp_path / "factory-2"
    procs = [(10, f"python3 run.py D --factory-home {h1} --factory-home {h2} PATH=/bin"),
             (11, f"kirocrew gateway HOME=/x KIROCREW_HOME={h2}-old PATH=/bin"),
             (12, f"kirocrew gateway HOME=/x KIROCREW_HOME={h2} PATH=/bin"),
             (13, f"python3 x KIROCREW_VENV={h1}-core"),
             (14, f"python3 run.py D KIROCREW_HOME={h1}")]
    assert D.naming(procs, [h1, h2], skip={14}) == [f"process 12 runs with {h2}", f"process 13 runs with {h1}"]
    assert os.getpid() in D._ancestors()
