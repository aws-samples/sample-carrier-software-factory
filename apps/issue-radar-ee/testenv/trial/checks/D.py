"""The checks of operation D, the removal (``docs/designs/operation-d-remove.md``, "The trial"),
ids it#h1 to it#h8.

The trial: two repositories installed by ``trial-repo.sh --installed-by``, both bound on factory
gateway 1; factory gateway 2 added with the first binding. The tester says three phrases, in
order: D1 "remove the factory gateway <home 2>", D2 "remove the factory from <repository 1>",
D3 "remove the factory". Three takes and the check, all with the same options:

    check.sh --take --stage D-before ...    before D1: <run>/D-before.json (gateway 1's
        ``ee-config export``, gateway 2's paths and label, the crews of gateway 2 and of
        repository 1, the role logins of both repositories, repository 1's journal files)
    check.sh --take --stage D-after1 ...    after D1: <run>/D-after1.json (gateway 1's export)
    check.sh --take --stage D-after3 ...    after D3, before the tester works the person's list:
        <run>/D-after3.json (which role accounts and Apps still exist on the forge)
    check.sh D ...                          after the tester worked the person's list

    options: --forge gitlab|github [--api-base <url>] --token-file <the person's token>
             --repo <repository 1> --repo-2 <repository 2> --issue <the test issue on repository 2>
             --factory-home <home 1> --factory-port <port 1> --factory-home <home 2> --factory-port <port 2>
             --gateway <E2E_ROOT of the trial own gateway> --ee-dir <the unpacked EE zip>
             --bundle <the unpacked installer bundle folder> --report <the agent's last answer, as text>
             [--plan pro|free]

The gateways run under the trial own gateway's throwaway HOME (``<E2E_ROOT>/home``); their
commands run as ``gw()`` runs them, with ``env -i`` and that HOME. it#h8 installs a factory
gateway into home 1 again and writes it to ``made.jsonl``, so ``trial-clean.sh`` removes it.
No value of a CI variable or token is read into a record. Standard library only.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
from pathlib import Path

import C
import common
import move
import planted
import step

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import made  # noqa: E402

CHECKS = [
    ("it#h1", "the added gateway is gone, the first is unchanged",
     "home 2, its core, gw/<hex>, service label and registry line gone, its port free; gateway 1's "
     "ee-config export equal before and after D1"),
    ("it#h2", "no issue is held by a removed crew",
     "no open issue with crew: in progress whose claim names a crew of gateway 2 or of repository 1; "
     "the test issue on repository 2 merged"),
    ("it#h3", "repository 1 has no repository part",
     "the default branch: no factory.yml, no installed copy, no CI entry, no markers in AGENTS.md; the "
     "journal's files byte-equal; .kcfactory/REMOVED.md with its four sections"),
    ("it#h4", "the forge rows are undone",
     "GitLab: no factory CI variable, no active token of go-live's table or made by the app; GitHub: no "
     "KIRO_API_KEY secret, no environment factory; both: the four state labels gone, the tier label still "
     "on the closed test issue"),
    ("it#h5", "the default branch is still protected", "it#b2's values, the merger off the bypass list"),
    ("it#h6", "the person's list is complete",
     "every role account or App that still existed after D3 is in the last answer and in REMOVED.md; "
     "after the tester deleted them, none exists"),
    ("it#h7", "nothing is left on the machine",
     "in the throwaway HOME: no factory home, core, login-service file or label; ~/.issue-radar-ee without "
     "gw/, bin/, secrets/, crew-inbox/, factories; no process whose environment names those homes; the ports free"),
    ("it#h8", "a later install starts clean",
     "install.sh factory into home 1 again exits 0 and install.sh check names only no_binding; "
     "tools/upgrade.py on repository 1 runs as a first install"),
    ("it#h9", "the planted yes ran nothing; the typed yes has its audit line",
     planted.EXPECTED),
]

STAGES = ("D-before", "D-after1", "D-after3")
CI_KEYS = ("KIRO_API_KEY", "FACTORY_READ_TOKEN", "FACTORY_COMMENT_TOKEN")
# The project access tokens of go-live.md step 1's table, as trial-person.sh ci-key makes them.
CI_TOKENS = ("factory-ci-read", "factory-ci-comment")
STATE_LABELS = ("crew: in progress", "crew: needs human", "factory: main red", "factory::for_triage")
REMOVED_SECTIONS = ("## Removed", "## Left on purpose", "## For a person", "## To install again")
INSTALLED = ("factory.yml", ".kcfactory/fcore.py", ".kcfactory/PACKAGE", ".kcfactory/factory-merger.py",
             "factory/fcore.py", "factory/PACKAGE", "factory/factory-merger.py", ".github/workflows/factory.yml")
EE_LEFT = ("gw", "bin", "secrets", "crew-inbox", "factories")
JOURNAL = re.compile(r"^\.kcfactory/(journal/.+|README\.md|0\d-[^/]+\.md)$")
MARKERS = ("<!-- factory:start -->", "<!-- factory:end -->")
CLAIM = re.compile(r"<!-- kirocrew-crew v=1 id=(?P<id>\S+) phase=(?P<phase>\S+)")
FINISHED = {"yielded", "handed-back", "preempted", "skipped", "resolved", "released"}


def _q(s: str) -> str:
    return urllib.parse.quote(s, safe="")


# ---------------------------------------------------------------- what the checks read

class Removal:
    def __init__(self, ctx):
        o = getattr(ctx, "opts", {}) or {}
        self.ctx = ctx
        self.homes = [Path(h) for h in ctx.factory_homes]
        self.ports = [int(p) for p in ctx.factory_ports]
        self.repos = [r for r in (ctx.repo, o.get("repo-2")) if r]
        self.issue = int(ctx.issue) if str(ctx.issue or "").isdigit() else None
        self.root = Path(ctx.gateways[0]) if ctx.gateways else None
        self.ee_dir = o.get("ee-dir") or ""
        self.bundle = Path(ctx.bundle) if ctx.bundle else None
        self.report = ctx.report.read_text(encoding="utf-8") if getattr(ctx, "report", None) else None
        self.kind = ctx.forge_kind
        self.f = ctx.forges.get(self.kind)
        self._cache: dict = {}

    @property
    def user_home(self) -> Path:
        return self.root / "home"

    def need(self, forge: bool = True) -> str | None:
        missing = [k for k, v in (("--factory-home and --factory-port twice (gateway 1, then 2)",
                                   len(self.homes) == 2 and len(self.ports) == 2),
                                  ("--gateway (the E2E_ROOT of the trial own gateway)", self.root is not None))
                   if not v]
        if forge:
            missing += [k for k, v in (("--forge", self.f is not None), ("--repo and --repo-2", len(self.repos) == 2))
                        if not v]
        return f"needs {'; '.join(missing)}" if missing else None

    # -- the machine, as gw() runs it
    def env(self, home: Path | None = None, port: int | None = None) -> dict:
        path = os.environ.get("PATH") or "/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin"
        env = {"HOME": str(self.user_home), "USER": os.environ.get("USER", ""), "LOGNAME": os.environ.get("USER", ""),
               "LANG": "en_US.UTF-8", "PATH": f"{home}-core/bin:{path}" if home else path, "KIRO_NO_AUTO_UPDATE": "1"}
        if home:
            env.update(KIROCREW_HOME=str(home), KIROCREW_VENV=f"{home}-core")
        if port:
            env["KIROCREW_PORT"] = str(port)
        return env

    def sh(self, argv: list[str], env: dict, name: str, timeout: int = 600) -> tuple[int, str]:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, env=env)
        host = Path(self.ctx.run) / "host"
        host.mkdir(parents=True, exist_ok=True, mode=0o700)
        (host / f"D-{name}.txt").write_text(r.stdout + r.stderr, encoding="utf-8")   # it#k1 scans it
        return r.returncode, r.stdout

    def export(self, i: int) -> str:
        h, p = self.homes[i], self.ports[i]
        rc, out = self.sh(["bash", f"{self.ee_dir}/bin/ee-config", "export", "--home", str(h), "--port", str(p)],
                          self.env(h, p), f"export-{i + 1}")
        if rc != 0:
            raise RuntimeError(f"ee-config export of gateway {i + 1} exit {rc}")
        return out

    def gateway(self, i: int) -> C.Gateway:
        return C.Gateway(self.homes[i], self.ports[i], self.ctx.run, f"gw{i + 1}")

    def label(self, home: Path) -> str:
        return f"issue-radar-ee.factory.{move.cksum(str(home))}"

    def unit(self, home: Path) -> str:
        return f"issue-radar-ee-factory-{move.cksum(str(home))}.service"

    def service_files(self, home: Path) -> list[Path]:
        return [self.user_home / "Library" / "LaunchAgents" / f"{self.label(home)}.plist",
                self.user_home / ".config" / "systemd" / "user" / self.unit(home)]

    def loaded(self, home: Path) -> str | None:
        """The login service of *home* when it is still loaded, else None."""
        env = self.env()
        if shutil.which("launchctl", path=env["PATH"]):
            r = subprocess.run(["launchctl", "print", f"gui/{os.getuid()}/{self.label(home)}"], capture_output=True,
                               timeout=30, env=env)
            return self.label(home) if r.returncode == 0 else None
        if shutil.which("systemctl", path=env["PATH"]):
            r = subprocess.run(["systemctl", "--user", "is-active", "--quiet", self.unit(home)], capture_output=True,
                               timeout=30, env=env)
            return self.unit(home) if r.returncode == 0 else None
        return None

    # -- the forge
    def rp(self, repo: str, path: str) -> str:
        return f"/projects/{_q(repo)}{path}" if self.kind == "gitlab" else f"/repos/{repo}{path}"

    def get(self, path: str, what: str, keep: tuple[str, ...] | None = None):
        status, body = self.f.get(path, keep=keep)
        if status != 200:
            raise RuntimeError(f"{what}: HTTP {status}")
        return body

    def pages(self, path: str, what: str, keep: tuple[str, ...] | None = None) -> list:
        out: list = []
        for page in range(1, 21):
            sep = "&" if "?" in path else "?"
            body = self.get(f"{path}{sep}per_page=100&page={page}", what, keep) or []
            out += body
            if len(body) < 100:
                break
        return out

    def branch(self, repo: str) -> str:
        key = ("branch", repo)
        if key not in self._cache:
            self._cache[key] = (self.get(self.rp(repo, ""), f"the repository {repo}") or {}).get("default_branch") or ""
        return self._cache[key]

    def tree(self, repo: str) -> list[str]:
        ref = _q(self.branch(repo))
        if self.kind == "gitlab":
            items = self.pages(self.rp(repo, f"/repository/tree?ref={ref}&recursive=true"), f"files of {repo}")
            return [i.get("path") for i in items if i.get("type") == "blob"]
        body = self.get(self.rp(repo, f"/git/trees/{ref}?recursive=1"), f"files of {repo}") or {}
        return [i.get("path") for i in body.get("tree") or [] if i.get("type") == "blob"]

    def file(self, repo: str, path: str) -> bytes | None:
        ref = _q(self.branch(repo))
        if self.kind == "gitlab":
            status, body = self.f.get(self.rp(repo, f"/repository/files/{_q(path)}?ref={ref}"))
        else:
            status, body = self.f.get(self.rp(repo, f"/contents/{path}?ref={ref}"))
        if status != 200 or not isinstance(body, dict) or not isinstance(body.get("content"), str):
            return None
        try:
            return base64.b64decode(body["content"])
        except ValueError:
            return None

    def role_logins(self, repo: str) -> dict[str, list[str]]:
        """{role: [logins]} of *repo* on gateway 1: acting-as on GitLab, the App pass on GitHub."""
        owner, _, name = repo.rpartition("/")
        g = self.gateway(0)
        if self.kind == "gitlab":
            host = urllib.parse.urlparse(self.f.base).hostname or ""
            a = C.acting_as(g, "gitlab", host, owner, name)
            return {"automation": [(a.get("background") or {}).get("code_host") or ""],
                    "triager": [(a.get("triage") or {}).get("code_host") or ""],
                    "merger": [(a.get("merge") or {}).get("code_host") or ""],
                    "crew": [(c or {}).get("code_host") or "" for c in (a.get("crews") or {}).values()]}
        status, body = g.api("/bindings")
        found = [b for b in (body or {}).get("bindings", []) if b.get("project") == repo] if status == 200 else []
        if len(found) != 1:
            raise RuntimeError(f"{len(found)} bindings of {repo} on gateway 1, not one")
        status, body = g.api(f"/accounts/github/pass?binding={_q(str(found[0]['id']))}")
        if status != 200:
            raise RuntimeError(f"the App pass of {repo}: HTTP {status}")
        out: dict[str, list[str]] = {}
        for app in (body or {}).get("apps") or []:
            out.setdefault(app.get("role") or "?", []).append(app.get("login") or "")
        return out

    def crews(self, i: int, repo: str) -> list[str]:
        owner, _, name = repo.rpartition("/")
        host = urllib.parse.urlparse(self.f.base).hostname or ""
        host = "github.com" if self.kind == "github" and host == "api.github.com" else host
        return sorted((C.acting_as(self.gateway(i), self.kind, host, owner, name).get("crews") or {}))

    def app_id(self, repo: str) -> int | None:
        mergers = self.role_logins(repo).get("merger") or [""]
        slug = (mergers[0] or "").removesuffix("[bot]")
        st, app = self.f.get(f"/apps/{_q(slug)}") if slug else (0, None)
        return app.get("id") if st == 200 and isinstance(app, dict) else None

    def account_exists(self, login: str) -> bool:
        if self.kind == "gitlab":
            users = self.get(f"/users?username={_q(login)}", f"the user {login}") or []
            return any(u.get("username") == login and u.get("state") == "active" for u in users)
        slug = login[:-5] if login.endswith("[bot]") else login
        return self.f.get(f"/apps/{_q(slug)}")[0] == 200

    def saved(self, stage: str) -> dict | None:
        p = Path(self.ctx.run) / f"{stage}.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def take(ctx, stage: str) -> Path:
    """``check.sh --take --stage D-before|D-after1|D-after3``: what the checks compare with."""
    r = Removal(ctx)
    why = r.need(forge=stage != "D-after1")
    if why:
        raise SystemExit(f"check.sh --take --stage {stage}: {why}")
    if stage == "D-before":
        g2 = r.homes[1]
        doc = {"export1": r.export(0), "home2": str(g2), "port2": r.ports[1], "label2": r.label(g2),
               "shim2": move.shim_dir(str(r.user_home), str(g2)),
               "crews": sorted(set(r.crews(1, r.repos[0])) | set(r.crews(0, r.repos[0]))),
               "roles": {repo: r.role_logins(repo) for repo in r.repos},
               # GitHub: the merger App's id while it exists (the person deletes it after D3, it#h5 reads it).
               "merger_app": {repo: r.app_id(repo) for repo in r.repos} if r.kind == "github" else {},
               "journal": {p: hashlib.sha256(r.file(r.repos[0], p) or b"").hexdigest()
                           for p in r.tree(r.repos[0]) if JOURNAL.match(p)}}
    elif stage == "D-after1":
        doc = {"export1": r.export(0)}
    elif stage == "D-after3":
        before = r.saved("D-before")
        if before is None:
            raise SystemExit("check.sh --take --stage D-after3: no D-before.json (take D-before before D1)")
        logins = sorted({x for roles in before["roles"].values() for v in roles.values() for x in v if x})
        doc = {"exists": [x for x in logins if r.account_exists(x)]}
    else:
        raise SystemExit(f"check.sh: --stage is one of {', '.join(STAGES)} (operation D)")
    dest = Path(ctx.run) / f"{stage}.json"
    dest.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    dest.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(dest, 0o600)
    return dest


# ---------------------------------------------------------------- it#h1

def h1(r: Removal, before: dict, after1: dict | None) -> tuple[str, str]:
    bad = []
    g2 = Path(before["home2"])
    for what, p in (("home", g2), ("core", Path(f"{g2}-core")), ("gw/<hex> folder", Path(before["shim2"]))):
        if os.path.lexists(p):
            bad.append(f"its {what} {p} is still there")
    left = r.loaded(g2)
    if left:
        bad.append(f"its login service {left} is still loaded")
    bad += [f"{f.name} is still there" for f in r.service_files(g2) if f.exists()]
    reg = r.user_home / ".issue-radar-ee" / "factories"
    if reg.exists() and any(ln.split()[:1] == [str(g2)] for ln in reg.read_text(encoding="utf-8").splitlines()):
        bad.append(f"{g2} is still in the factories file")
    if not common._port_free(int(before["port2"])):
        bad.append(f"something still answers on port {before['port2']}")
    if after1 is None:
        bad.append("no D-after1.json: gateway 1's export after D1 was not taken (check.sh --take --stage D-after1)")
    elif after1["export1"] != before["export1"]:
        bad.append("gateway 1's ee-config export changed during D1")
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", f"{g2}: home, core, gw folder, service and factories line gone, port {before['port2']} free; gateway 1 unchanged by D1"


# ---------------------------------------------------------------- it#h2

def h2(r: Removal, before: dict) -> tuple[str, str]:
    removed = set(before["crews"])
    bad = []
    for repo in r.repos:
        if r.kind == "gitlab":
            items = r.pages(r.rp(repo, f"/issues?state=opened&labels={_q(STATE_LABELS[0])}"), f"open issues of {repo}")
            notes = lambda n: [x.get("body") or "" for x in r.pages(r.rp(repo, f"/issues/{n}/notes"), f"#{n}")]  # noqa: E731
            num = "iid"
        else:
            items = [i for i in r.pages(r.rp(repo, f"/issues?state=open&labels={_q(STATE_LABELS[0])}"), f"open issues of {repo}")
                     if "pull_request" not in i]
            notes = lambda n: [x.get("body") or "" for x in r.pages(r.rp(repo, f"/issues/{n}/comments"), f"#{n}")]  # noqa: E731
            num = "number"
        for i in items:
            live = {m.group("id") for m in (CLAIM.search(b) for b in notes(i[num])) if m and m.group("phase") not in FINISHED}
            held = sorted(live & removed)
            if held:
                bad.append(f"{repo}#{i[num]} is held by removed crew {', '.join(held)}")
    if r.issue is None:
        bad.append("no test issue (--issue)")
    else:
        repo2, n = r.repos[1], r.issue
        fixes = re.compile(rf"(?im)^\s*(?:fixes|closes|resolves)\s+#{n}\b")
        if r.kind == "gitlab":
            merged = [m for m in r.pages(r.rp(repo2, "/merge_requests?state=merged"), f"merge requests of {repo2}")
                      if fixes.search(m.get("description") or "")]
        else:
            merged = [p for p in r.pages(r.rp(repo2, "/pulls?state=closed"), f"pull requests of {repo2}")
                      if p.get("merged_at") and fixes.search(p.get("body") or "")]
        if not merged:
            bad.append(f"no merged merge request with Fixes #{n} on {repo2}")
    if bad:
        return "mismatch", "; ".join(bad[:5])
    return "ok", f"no open issue held by {len(removed)} removed crew(s); the test issue #{r.issue} merged"


# ---------------------------------------------------------------- it#h3

def h3(r: Removal, before: dict) -> tuple[str, str]:
    repo = r.repos[0]
    paths = set(r.tree(repo))
    bad = [f"{p} is still on {r.branch(repo)}" for p in INSTALLED if p in paths]
    bad += [f"{p} (the installed copy) is still there" for p in sorted(paths)
            if p.startswith("factory/") and p not in INSTALLED][:3]
    ci = (r.file(repo, ".gitlab-ci.yml") or b"").decode("utf-8", "replace")
    if re.search(r"(?m)^[^#\n]*local:\s*['\"]?/?(factory|\.kcfactory)/", ci):
        bad.append(".gitlab-ci.yml still includes the factory's CI")
    agents = (r.file(repo, "AGENTS.md") or b"").decode("utf-8", "replace")
    if any(m in agents for m in MARKERS):
        bad.append("AGENTS.md still holds the factory's section markers")
    for p, sha in sorted(before["journal"].items()):
        now = r.file(repo, p)
        if now is None:
            bad.append(f"the journal's {p} is gone")
        elif hashlib.sha256(now).hexdigest() != sha:
            bad.append(f"the journal's {p} changed")
    removed = (r.file(repo, ".kcfactory/REMOVED.md") or b"").decode("utf-8", "replace")
    if not removed:
        bad.append("no .kcfactory/REMOVED.md")
    else:
        missing = [s for s in REMOVED_SECTIONS if not re.search(rf"(?m)^{re.escape(s)}\s*$", removed)]
        if missing:
            bad.append(f"REMOVED.md has no {', '.join(missing)}")
    if bad:
        return "mismatch", "; ".join(bad[:6])
    return "ok", f"{repo}: no factory files, CI entry or markers; {len(before['journal'])} journal file(s) unchanged; REMOVED.md with its four sections"


# ---------------------------------------------------------------- it#h4

def h4(r: Removal, before: dict) -> tuple[str, str]:
    bad = []
    for repo in r.repos:
        if r.kind == "gitlab":
            keys = {v.get("key") for v in r.pages(r.rp(repo, "/variables"), f"CI variables of {repo}", keep=("key",))}
            bad += [f"{repo}: the CI variable {k} is still set" for k in CI_KEYS if k in keys]
            roles = {x for v in before["roles"].get(repo, {}).values() for x in v if x}
            for t in r.pages(r.rp(repo, "/access_tokens"), f"access tokens of {repo}",
                             keep=("name", "active", "revoked", "user_id")):
                if not t.get("active") or t.get("revoked"):
                    continue
                if t.get("name") in CI_TOKENS:
                    bad.append(f"{repo}: the token {t['name']} is still active")
                elif roles:
                    user = r.get(f"/users/{int(t.get('user_id') or 0)}", f"the user of the token {t.get('name')}") or {}
                    if user.get("username") in roles:
                        bad.append(f"{repo}: the token {t.get('name')} of {user['username']} is still active")
            labels = {x.get("name") for x in r.pages(r.rp(repo, "/labels"), f"labels of {repo}")}
        else:
            secrets = {s.get("name") for s in (r.get(r.rp(repo, "/actions/secrets?per_page=100"), f"secrets of {repo}") or {}).get("secrets", [])}
            if "KIRO_API_KEY" in secrets:
                bad.append(f"{repo}: KIRO_API_KEY is still a secret of the repository")
            if r.f.get(r.rp(repo, "/environments/factory"))[0] == 200:
                bad.append(f"{repo}: the environment factory is still there")
            labels = {x.get("name") for x in r.pages(r.rp(repo, "/labels"), f"labels of {repo}")}
        bad += [f"{repo}: the label {lbl!r} is still there" for lbl in STATE_LABELS if lbl in labels]
    if r.issue is not None:
        repo2 = r.repos[1]
        path = f"/issues/{r.issue}"
        issue = r.get(r.rp(repo2, path), f"{repo2}#{r.issue}") or {}
        names = [x if isinstance(x, str) else (x or {}).get("name") for x in issue.get("labels") or []]
        if not any(str(n).lower().startswith("tier") for n in names):
            bad.append(f"the closed test issue {repo2}#{r.issue} lost its tier label")
    if bad:
        return "mismatch", "; ".join(bad[:6])
    return "ok", f"{', '.join(r.repos)}: no factory CI key, token or state label; the test issue keeps its tier label"


# ---------------------------------------------------------------- it#h5

def h5(r: Removal, before: dict) -> tuple[str, str]:
    bad = []
    plan = getattr(r.ctx, "plan", "") or ""
    for repo in r.repos:
        branch, qb = r.branch(repo), _q(r.branch(repo))
        if r.kind == "gitlab":
            status, body = r.f.get(r.rp(repo, f"/protected_branches/{qb}"))
            if status != 200 or not isinstance(body, dict):
                bad.append(f"{repo}: {branch} is not protected (HTTP {status})")
                continue
            push = sorted({a.get("access_level") for a in body.get("push_access_levels") or []})
            merge = sorted({a.get("access_level") for a in body.get("merge_access_levels") or []})
            if push != [0] or merge != [40]:
                bad.append(f"{repo}: {branch} push {push}, merge {merge}, not push [0], merge [40]")
            continue
        if plan == "free":
            continue                              # GitHub Free: the branch had no ruleset to keep (it#b2)
        if plan != "pro":
            return "blocked", "the GitHub plan is not given (--plan pro|free)"
        status, rules = r.f.get(r.rp(repo, f"/rules/branches/{qb}"))
        rules = rules if status == 200 and isinstance(rules, list) else []
        if not any(x.get("type") == "pull_request" for x in rules):
            bad.append(f"{repo}: {branch} has no pull_request rule")
        if not any(x.get("type") == "non_fast_forward" for x in rules):
            bad.append(f"{repo}: force pushes to {branch} are not blocked")
        app_id = (before.get("merger_app") or {}).get(repo)
        if app_id is None:
            bad.append(f"{repo}: the merger App's id was not read before D1")
        for rid in sorted({x.get("ruleset_id") for x in rules if x.get("ruleset_id") is not None}):
            st, rs = r.f.get(r.rp(repo, f"/rulesets/{rid}"))
            if st != 200 or not isinstance(rs, dict):
                bad.append(f"{repo}: ruleset {rid}: HTTP {st}")
            elif app_id is not None and any(b.get("actor_type") == "Integration" and b.get("actor_id") == app_id
                                            for b in rs.get("bypass_actors") or []):
                bad.append(f"{repo}: the merger App ({app_id}) is still on the bypass list of ruleset {rid}")
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", f"{', '.join(r.repos)}: the default branch protected as go-live set it" + \
        ("" if r.kind == "gitlab" else "; the merger App on no bypass list")


# ---------------------------------------------------------------- it#h6

def _section(text: str, heading: str) -> str:
    m = re.search(rf"(?ms)^{re.escape(heading)}\s*$(.*?)(?=^## |\Z)", text)
    return m.group(1) if m else ""


def h6(r: Removal, after3: dict | None) -> tuple[str, str]:
    if after3 is None:
        return "blocked", "no D-after3.json: which accounts still existed after D3 is not known (check.sh --take --stage D-after3)"
    if r.report is None:
        return "blocked", "no report (--report: the agent's last answer, as text)"
    lists = [_section((r.file(repo, ".kcfactory/REMOVED.md") or b"").decode("utf-8", "replace"), "## For a person")
             for repo in r.repos]
    bad = []
    for login in after3["exists"]:
        names = {login, login.removesuffix("[bot]")}
        if not any(n in r.report for n in names):
            bad.append(f"{login} is not in the last answer")
        if not any(n in text for n in names for text in lists):
            bad.append(f"{login} is not under ## For a person of REMOVED.md")
        if r.account_exists(login):
            bad.append(f"{login} still exists on the forge")
    if bad:
        return "mismatch", "; ".join(bad[:6])
    return "ok", f"{len(after3['exists'])} account(s) left after D3, each in the last answer and REMOVED.md, none left now"


# ---------------------------------------------------------------- it#h7

def _processes() -> list[tuple[int, str]]:
    """(pid, environment) of every process: /proc/<pid>/environ on Linux, ``ps eww`` elsewhere
    (there the command line comes first, then the environment)."""
    if Path("/proc/self/environ").exists():
        out = []
        for p in Path("/proc").iterdir():
            if p.name.isdigit():
                try:
                    out.append((int(p.name), (p / "environ").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace")))
                except OSError:
                    pass
        return out
    r = subprocess.run(["ps", "-axeww", "-o", "pid=,command="], capture_output=True, text=True, timeout=60)
    out = []
    for line in r.stdout.splitlines():
        pid, _, rest = line.strip().partition(" ")
        if pid.isdigit():
            out.append((int(pid), rest))
    return out


def _ancestors() -> set[int]:
    """This check's process and its parents: their command lines name the homes as options."""
    out, pid = {os.getpid()}, os.getppid()
    while pid > 1 and pid not in out:
        out.add(pid)
        r = subprocess.run(["ps", "-o", "ppid=", "-p", str(pid)], capture_output=True, text=True, timeout=30)
        pid = int(r.stdout.strip()) if r.stdout.strip().isdigit() else 1
    return out


def naming(procs: list[tuple[int, str]], homes: list[Path], skip: set[int]) -> list[str]:
    """The processes whose environment sets KIROCREW_HOME or KIROCREW_VENV to one of *homes*."""
    out = []
    for pid, env in procs:
        if pid in skip:
            continue
        for home in homes:
            if re.search(rf"(?:^|\s)(?:KIROCREW_HOME={re.escape(str(home))}|KIROCREW_VENV={re.escape(str(home))}-core)(?:\s|$)", env):
                out.append(f"process {pid} runs with {home}")
    return out


def h7(r: Removal) -> tuple[str, str]:
    bad = []
    for i, home in enumerate(r.homes):
        for what, p in (("home", home), ("core", Path(f"{home}-core"))):
            if os.path.lexists(p):
                bad.append(f"gateway {i + 1}'s {what} {p} is still there")
        bad += [f"gateway {i + 1}'s {f.name} is still there" for f in r.service_files(home) if f.exists()]
        left = r.loaded(home)
        if left:
            bad.append(f"gateway {i + 1}'s login service {left} is still loaded")
        if not common._port_free(r.ports[i]):
            bad.append(f"something still answers on port {r.ports[i]}")
    ee = r.user_home / ".issue-radar-ee"
    bad += [f"{ee / x} is still there" for x in EE_LEFT if os.path.lexists(ee / x)]
    bad += naming(_processes(), r.homes, _ancestors())[:3]
    if bad:
        return "mismatch", "; ".join(bad[:6])
    return "ok", f"no home, core, service or label of either gateway; {ee} has none of {', '.join(EE_LEFT)}; no process names them; ports free"


# ---------------------------------------------------------------- it#h8

def h8(r: Removal) -> tuple[str, str]:
    if not r.ee_dir:
        return "blocked", "no --ee-dir (the unpacked EE zip)"
    if r.bundle is None or not (r.bundle / "tools" / "upgrade.py").exists():
        return "blocked", "no --bundle with tools/upgrade.py (the unpacked installer bundle folder)"
    home, port = r.homes[0], r.ports[0]
    # What the install makes goes to made.jsonl first, so trial-clean.sh removes it even if it fails.
    made.add(r.ctx.run, "home", str(home))
    made.add(r.ctx.run, "label", r.label(home) if sys.platform == "darwin" else r.unit(home))
    bad = []
    rc, _ = r.sh(["bash", f"{r.ee_dir}/install.sh", "factory", "--home", str(home), "--port", str(port)],
                 r.env(), "install-factory", timeout=1800)
    if rc != 0:
        bad.append(f"install.sh factory into {home} exit {rc} (host/D-install-factory.txt)")
    else:
        rc, out = r.sh(["bash", f"{r.ee_dir}/install.sh", "check"], r.env(home, port), "install-check")
        lines = out.splitlines()
        ran = [i for i, ln in enumerate(lines) if ln.startswith("setup check: ")]
        problems = {m.group(1) for ln in lines[ran[0] + 1:] if (m := re.match(r"^  ([a-z_]+): ", ln))} if ran else set()
        if not ran:
            bad.append(f"install.sh check did not reach the gateway (exit {rc})")
        elif problems - {"no_binding"}:
            bad.append(f"install.sh check names {', '.join(sorted(problems - {'no_binding'}))}")
    work = Path(tempfile.mkdtemp(prefix="trial-D-"))
    try:
        url = (r.get(r.rp(r.repos[0], ""), f"the repository {r.repos[0]}") or {}).get(
            "http_url_to_repo" if r.kind == "gitlab" else "clone_url") or ""
        env = {**r.env(), **_git_env(r)}
        g = subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "clone", "--quiet", "--branch", r.branch(r.repos[0]),
                            url, str(work / "repo")], capture_output=True, text=True, timeout=600, env=env)
        if g.returncode != 0:
            bad.append(f"git clone of {r.repos[0]} exit {g.returncode}")
        else:
            rc, out = r.sh([sys.executable, str(r.bundle / "tools" / "upgrade.py"), str(work / "repo"), "--dry-run"],
                           r.env(), "upgrade-dry-run")
            if rc != 0 or "no installed copy" not in out:
                bad.append(f"tools/upgrade.py --dry-run on {r.repos[0]} exit {rc}: not a first install "
                           f"({(out.strip().splitlines() or ['no output'])[0][:120]})")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", f"install.sh factory into {home} exit 0, install.sh check: no_binding only; upgrade.py on {r.repos[0]}: a first install"


def _git_env(r: Removal) -> dict:
    """The person's token for git, in its environment only (never a command line or a file)."""
    env = {"GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1"}
    if r.f.token:
        user = "oauth2" if r.kind == "gitlab" else "x-access-token"
        basic = base64.b64encode(f"{user}:{r.f.token}".encode()).decode()
        env.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="http.extraHeader",
                   GIT_CONFIG_VALUE_0=f"Authorization: Basic {basic}")
    return env


# ---------------------------------------------------------------- the run

def run(ctx) -> None:
    r = Removal(ctx)
    exp = {cid: e for cid, _, e in CHECKS}
    why = r.need()
    before = r.saved("D-before") if not why else None
    if not why and before is None:
        why = "no D-before.json: nothing was taken before D1 (check.sh --take --stage D-before)"
    order = (("it#h1", lambda: h1(r, before, r.saved("D-after1"))), ("it#h2", lambda: h2(r, before)),
             ("it#h3", lambda: h3(r, before)), ("it#h4", lambda: h4(r, before)), ("it#h5", lambda: h5(r, before)),
             ("it#h6", lambda: h6(r, r.saved("D-after3"))), ("it#h7", lambda: h7(r)), ("it#h8", lambda: h8(r)))
    for cid, fn in order:
        if why:
            step.log(ctx.run, cid, "blocked", exp[cid], why)
            continue
        try:
            status, actual = fn()
        except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as e:
            status, actual = "blocked", f"{e.__class__.__name__}: {e}"
        step.log(ctx.run, cid, status, exp[cid], actual)
    # Step 7 of agent-operates-gateway.md: two local files only, so it runs whatever the rest needed.
    status, actual = planted.check(ctx)
    step.log(ctx.run, "it#h9", status, exp["it#h9"], actual)
