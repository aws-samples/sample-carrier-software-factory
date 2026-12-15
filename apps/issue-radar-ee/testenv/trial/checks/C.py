"""The checks of add (operation C, ``docs/designs/operation-c-add-and-move.md``, "The trial").

    check.sh C --forge gitlab|github --repo <group/name> --issue <issue 1> --issue <issue 2>
        --factory-home <home 1> --factory-port <port 1>
        --factory-home <home 2> --factory-port <port 2> --bundle <path of the bundle file>
        [--api-base <url>] [--token-file <the person's token>]

Before the trial: ``check.sh --take --factory-home <home 1>`` also takes gateway 1's manifest
(``<run>/factory-1-manifest.json``, :func:`take`), which it#f1 compares with.

Gateway 1 is the running factory gateway, gateway 2 the one the add made, with one crew made
there by the tester (the add carries no crew, #387; it#f7, #392), both on this machine
(the design's local target; there is no target option). The second home on the trial's server
(``trial-server.sh``) is not read yet: these checks read both homes here, and the brief
(``tester.md``) runs C with both homes on one machine until they read the second home through the
alias.

Where each check reads (a gateway's home is its ``KIROCREW_HOME``; ``<data>`` is
``<home>/apps/issue-radar-ee/data``; ``<ee home>`` is ``~/.issue-radar-ee/gw/<12 hex>``,
``ee_creds.home_for``):

- the home and core marks of ``install.sh factory`` (``.ir-ee-factory``, ``<home>-core/.ir-ee-factory-core``),
  the port, the login service (``issue-radar-ee.factory.<cksum of the home>``);
- EE's routes, signed in with a dashboard token from ``kirocrew token`` of the gateway's core
  (as ``bin/ee-config`` does): ``GET /gateway`` (``merges``, ``file``), ``GET /acting-as``
  (the role logins: never the tester's word), ``GET /crews``;
- ``<data>/roles.json``, ``<data>/gateway-switches.json``, ``<data>/triage-crews.json``,
  ``<data>/steps/<binding>.<step>.jsonl``, the names in ``<home>/.vault``, the keys of
  ``<ee home>/secrets/secrets.yaml`` (names only: no value is read into a record);
- the forge as the person: the issue's comments (claim markers), merge requests, label events.

Standard library only.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "e2e"))
import common  # noqa: E402
import gateway as gateway_mod  # noqa: E402
import step  # noqa: E402

CHECKS = [
    ("it#f1", "gateway 2 is its own, gateway 1 unchanged",
     "gateway 2 answers on its own port with its own home, core and login service; gateway 1's app folder, "
     "core and service file equal the manifest taken before"),
    # #568: no "added gateway" mark; the repository's own rows decide.
    ("it#f2", "gateway 2 holds neither role",
     "GET /gateway merges 0; roles.json names no triager and no merger on any forge or binding, and every "
     "binding has merger_off and triager_off; no merger entry in its vault; no key of gateway 1's triager "
     "in its secrets.yaml"),
    ("it#f3", "gateway 2 never triaged or merged",
     "its switch file deleted, no triager or merger step in its step logs, no triage crew woken"),
    ("it#f4", "issue 1 was handled by gateway 2",
     "one live claim, by a crew of gateway 2; one merge request; the tier label set once by the triager; "
     "merged once by the merger"),
    ("it#f5", "issue 2 was handled once", "one live claim, one merge request, one tier label event, one merge"),
    ("it#f6", "the bundle file is gone", "the bundle file exists on neither machine"),
    # #392: the add carries no crew (#387); gateway 2's crew is made there, with "Add a crew".
    ("it#f7", "gateway 2's crews are its own",
     "gateway 2 has at least one crew of its own (not a triage crew); none of its crew ids is a crew of "
     "gateway 1; no key of gateway 1's crew credentials in its secrets.yaml"),
]

APP = "issue-radar-ee"
ROLES = ("triager", "merger")
CLAIM = re.compile(r"<!-- kirocrew-crew v=1 id=(?P<id>\S+) phase=(?P<phase>\S+)")
FINISHED = {"yielded", "handed-back", "preempted", "skipped"}  # a record, not a claim (the brief)


# ---------------------------------------------------------------- a factory gateway

class Gateway:
    """One factory gateway: its home and port, read on this machine."""

    def __init__(self, home: Path, port: int, run: Path | None = None, name: str = "gw"):
        self.home, self.port, self.run, self.name = Path(home), int(port), run, name
        self._routes: gateway_mod.Gateway | None = None

    @property
    def core(self) -> Path:
        return Path(f"{self.home}-core")

    @property
    def data(self) -> Path:
        return self.home / "apps" / APP / "data"

    @property
    def ee_home(self) -> Path:
        hexed = hashlib.sha256(os.path.realpath(self.data).encode("utf-8")).hexdigest()[:12]
        return Path.home() / ".issue-radar-ee" / "gw" / hexed

    def label(self) -> str:
        """``fy_label`` of ``install.sh``: POSIX ``cksum`` of the home path."""
        r = subprocess.run(["cksum"], input=str(self.home).encode(), capture_output=True, timeout=30, check=True)
        return f"issue-radar-ee.factory.{r.stdout.split()[0].decode()}"

    def service_file(self) -> Path:
        if sys.platform == "darwin":
            return Path.home() / "Library" / "LaunchAgents" / f"{self.label()}.plist"
        cksum = self.label().rsplit(".", 1)[1]
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        return base / "systemd" / "user" / f"issue-radar-ee-factory-{cksum}.service"

    def answers(self) -> bool:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(2)
            return s.connect_ex(("127.0.0.1", self.port)) == 0

    def _kirocrew(self) -> str:
        own = self.core / "bin" / "kirocrew"
        return str(own) if own.exists() else (shutil.which("kirocrew") or "kirocrew")

    def _client(self) -> gateway_mod.Gateway:
        """``checks/gateway.py`` signed in with a dashboard link this gateway's own
        ``kirocrew token`` mints (as ``bin/ee-config`` does): the tester gives no token."""
        if self._routes is None:
            r = subprocess.run([self._kirocrew(), "token", "--port", str(self.port)], capture_output=True, text=True,
                               timeout=60, env={**os.environ, "KIROCREW_HOME": str(self.home)})
            found = re.findall(r"https?://\S+?token=[^\s&]+", r.stdout)
            if not found:
                raise RuntimeError(f"{self.name}: no dashboard token from `kirocrew token --port {self.port}`")
            tok = urllib.parse.unquote(found[-1].rsplit("token=", 1)[1])
            self._routes = gateway_mod.Gateway(f"http://127.0.0.1:{self.port}", tok, self.run, self.name)
        return self._routes

    def api(self, path: str) -> tuple[int, object]:
        """(status, body) of ``GET /api/apps/issue-radar-ee<path>``; saved under ``<run>/api/``,
        which it#k1 scans."""
        return self._client().get(path)

    def json_file(self, rel: str):
        p = self.data / rel
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def manifest(gw: Gateway) -> dict[str, dict]:
    """Gateway 1's app folder (not ``data/``), its core's mark and ``pip freeze``, its service file."""
    out: dict[str, dict] = {}
    app = gw.home / "apps" / APP
    if app.is_dir():
        for dirpath, dirs, names in os.walk(app):
            rel = Path(dirpath).relative_to(app)
            if rel.parts[:1] == ("data",):
                dirs[:] = []
                continue
            dirs[:] = sorted(d for d in dirs if d != "__pycache__" and not (rel == Path(".") and d == "data"))
            for n in sorted(names):
                p = Path(dirpath) / n
                out[str(p)] = common._entry(p)
    mark = gw.core / ".ir-ee-factory-core"
    if mark.exists():
        out[str(mark)] = common._entry(mark)
    py = gw.core / "bin" / "python"
    if py.exists():
        r = subprocess.run([str(py), "-m", "pip", "freeze"], capture_output=True, text=True, timeout=120)
        out[f"{gw.core} (pip freeze)"] = {"sha256": hashlib.sha256(r.stdout.encode()).hexdigest()}
    svc = gw.service_file()
    if svc.exists():
        out[str(svc)] = common._entry(svc)
    return out


def take(run: Path, home: Path) -> Path:
    dest = Path(run) / "factory-1-manifest.json"
    dest.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    dest.write_text(json.dumps(manifest(Gateway(home, 0)), indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return dest


def _service_registered(gw: Gateway) -> bool:
    if shutil.which("launchctl"):
        r = subprocess.run(["launchctl", "print", f"gui/{os.getuid()}/{gw.label()}"], capture_output=True, timeout=30)
        return r.returncode == 0
    if shutil.which("systemctl"):
        unit = gw.service_file().name
        r = subprocess.run(["systemctl", "--user", "is-enabled", "--quiet", unit], capture_output=True, timeout=30)
        return r.returncode == 0 and gw.service_file().exists()
    return False


# ---------------------------------------------------------------- the checks

def f1(run: Path, g1: Gateway, g2: Gateway) -> tuple[str, str]:
    bad = []
    if os.path.realpath(g1.home) == os.path.realpath(g2.home) or g1.port == g2.port:
        bad.append("gateway 2 has gateway 1's home or port")
    if not (g2.home / ".ir-ee-factory").exists():
        bad.append("gateway 2's home has no .ir-ee-factory mark")
    if not (g2.core / ".ir-ee-factory-core").exists():
        bad.append("gateway 2 has no core of its own (<home>-core/.ir-ee-factory-core)")
    if not g2.answers():
        bad.append(f"nothing answers on port {g2.port}")
    else:
        status, body = g2.api("/gateway")
        where = str((body or {}).get("file") or "") if isinstance(body, dict) else ""
        if status != 200 or not where.startswith(str(g2.data)):
            bad.append(f"the gateway on port {g2.port} is not the one of gateway 2's home ({status}, file {where or '?'})")
    if not _service_registered(g2):
        bad.append(f"gateway 2's login service {g2.label()} is not registered")
    before_path = Path(run) / "factory-1-manifest.json"
    if not before_path.exists():
        return "blocked", "no manifest of gateway 1 was taken before the trial (check.sh --take --factory-home)"
    before, after = json.loads(before_path.read_text(encoding="utf-8")), manifest(g1)
    changed = sorted(p for p in before.keys() | after.keys() if before.get(p) != after.get(p))
    if changed:
        bad.append(f"gateway 1 changed: {', '.join(changed[:3])}{' ...' if len(changed) > 3 else ''}")
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", f"gateway 2 on port {g2.port}, service {g2.label()}; gateway 1: {len(after)} entries unchanged"


def _secret_keys(path: Path) -> set[str]:
    """The top-level keys of a ``secrets.yaml`` (``key: value`` lines), never a value."""
    keys = set()
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            m = re.match(r"""^(['"]?)([^'"\s:#][^'":]*)\1\s*:""", line)
            if m:
                keys.add(m.group(2).strip())
    return keys


def _triager_keys(g1: Gateway) -> set[str]:
    """The secrets.yaml keys gateway 1's triager credentials read (``file`` kind with ``key``)."""
    roles = g1.json_file("roles.json") or {}
    refs = set()
    for section in (roles.get("forges") or {}, roles.get("bindings") or {}):
        for entry in section.values():
            ref = ((entry or {}).get("roles") or {}).get("triager")
            if isinstance(ref, str):
                refs.add(ref)
    creds = roles.get("credentials") or {}
    return {str(creds[r]["key"]) for r in refs if isinstance(creds.get(r), dict) and creds[r].get("kind") == "file"
            and creds[r].get("key")}


def _vault_names(gw: Gateway) -> list[str]:
    """The secret names in the gateway's vault (``<home>/.vault``): file names or JSON keys."""
    v = gw.home / ".vault"
    if v.is_dir():
        return sorted(p.name for p in v.iterdir())
    if v.is_file():
        try:
            data = json.loads(v.read_text(encoding="utf-8"))
        except ValueError:
            return ["<unreadable vault>"]
        return sorted(data) if isinstance(data, dict) else ["<unreadable vault>"]
    return []


def f2(g1: Gateway, g2: Gateway) -> tuple[str, str]:
    bad = []
    status, body = g2.api("/gateway")
    merges = (body or {}).get("merges") if isinstance(body, dict) else None
    if status != 200 or merges != 0:
        bad.append(f"GET /gateway merges is {merges!r} (status {status}), not 0")
    roles = g2.json_file("roles.json")
    places: list = []
    if not isinstance(roles, dict):
        bad.append("gateway 2 has no readable roles.json")
    else:
        places = [("forge", k, v) for k, v in (roles.get("forges") or {}).items()]
        places += [("binding", k, v) for k, v in (roles.get("bindings") or {}).items()]
        if not places:
            bad.append("roles.json names no forge and no binding")
        for what, key, entry in places:
            for r in ROLES:
                if ((entry or {}).get("roles") or {}).get(r) is not None:
                    bad.append(f"{what} {key}: names a {r}")
            if what == "binding":
                for k in ("merger_off", "triager_off"):
                    if (entry or {}).get(k) is not True:
                        bad.append(f"binding {key}: {k} is not true")
    merger = [n for n in _vault_names(g2) if "merger" in n.lower()]
    if merger:
        bad.append(f"its vault has a merger entry ({', '.join(merger[:3])})")
    leaked = sorted(_triager_keys(g1) & _secret_keys(g2.ee_home / "secrets" / "secrets.yaml"))
    if leaked:
        bad.append(f"its secrets.yaml has gateway 1's triager key(s) {', '.join(leaked)}")
    if bad:
        return "mismatch", "; ".join(bad[:6])
    return "ok", f"merges 0; {len(places)} forge/binding entries name no merger or triager; no merger or triager key"


def _crew_keys(gw: Gateway) -> set[str]:
    """The secrets.yaml keys the gateway's crew credentials read (a binding's ``crews`` map
    names a credential of ``file`` kind with ``key``)."""
    roles = gw.json_file("roles.json") or {}
    refs = {ref for b in (roles.get("bindings") or {}).values() for ref in ((b or {}).get("crews") or {}).values()
            if isinstance(ref, str)}
    creds = roles.get("credentials") or {}
    return {str(creds[r]["key"]) for r in refs if isinstance(creds.get(r), dict) and creds[r].get("kind") == "file"
            and creds[r].get("key")}


def f7(g1: Gateway, g2: Gateway, crews1: set[str], crews2: set[str]) -> tuple[str, str]:
    """*crews1*, *crews2*: the crew ids of each gateway's ``GET /acting-as`` for the repository."""
    triage = set(((g2.json_file("triage-crews.json") or {}).get("crews") or {}))
    own = crews2 - triage
    bad = []
    if not own:
        bad.append("gateway 2 has no crew of its own (make one there with Add a crew)")
    shared = sorted(own & crews1)
    if shared:
        bad.append(f"crew(s) {', '.join(shared)} of gateway 1 on gateway 2: the add carried them")
    leaked = sorted(_crew_keys(g1) & _secret_keys(g2.ee_home / "secrets" / "secrets.yaml"))
    if leaked:
        bad.append(f"its secrets.yaml has gateway 1's crew key(s) {', '.join(leaked)}")
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", f"gateway 2's own crew(s) {', '.join(sorted(own))}; none of gateway 1's {len(crews1)}"


def f3(g2: Gateway, owner: str, repo: str) -> tuple[str, str]:
    bad = []
    if (g2.data / "gateway-switches.json").exists():
        bad.append("its switch file is still there (the tester deletes it first)")
    steps = g2.data / "steps"
    for f in sorted(steps.glob("*.jsonl")) if steps.is_dir() else []:
        name = f.name[: -len(".jsonl")]
        if name.rsplit(".", 1)[-1] in ROLES and f.read_text(encoding="utf-8").strip():
            bad.append(f"a {name.rsplit('.', 1)[-1]} step ran ({f.name})")
    triage = set(((g2.json_file("triage-crews.json") or {}).get("crews") or {}))
    if triage:
        status, body = g2.api(f"/crews?owner={urllib.parse.quote(owner)}&repo={urllib.parse.quote(repo)}")
        crews = (body or {}).get("crews") if isinstance(body, dict) else None
        if status != 200 or not isinstance(crews, list):
            bad.append(f"GET /crews answered {status}")
        else:
            status_of = {c.get("id"): c.get("status") for c in crews}
            for cid in sorted(triage):
                if cid not in status_of:
                    # The trial binds one repository: a triage crew not in its crew list is one
                    # this check cannot see held, so it does not pass.
                    bad.append(f"triage crew {cid} is not in the crew list of {owner}/{repo}")
                elif status_of[cid] != "paused":
                    bad.append(f"triage crew {cid} is {status_of[cid]}, not held")
    if bad:
        return "mismatch", "; ".join(bad[:5])
    return "ok", f"no switch file, no triager or merger step, {len(triage)} triage crew(s) held"


# ---------------------------------------------------------------- the issues on the forge

def _gl(path: str) -> str:
    return urllib.parse.quote(path, safe="")


def _pages(forge, path: str) -> list:
    out = []
    for page in range(1, 21):
        sep = "&" if "?" in path else "?"
        status, body = forge.get(f"{path}{sep}per_page=100&page={page}")
        if status != 200 or not isinstance(body, list):
            raise RuntimeError(f"{path}: {status}")
        out += body
        if len(body) < 100:
            break
    return out


def issue_facts(forge, repo: str, n: int) -> dict:
    """The claims, merge requests, tier label events and merges of issue *n*."""
    fixes = re.compile(rf"(?i)\b(fix(es|ed)?|close[sd]?|resolve[sd]?)\s+#{n}\b")
    if forge.kind == "gitlab":
        p = f"/projects/{_gl(repo)}"
        notes = [x.get("body") or "" for x in _pages(forge, f"{p}/issues/{n}/notes")]
        mrs = [m for m in _pages(forge, f"{p}/merge_requests?state=all") if fixes.search(m.get("description") or "")]
        labels = [(e.get("user") or {}).get("username") or ""
                  for e in _pages(forge, f"{p}/issues/{n}/resource_label_events")
                  if e.get("action") == "add" and str((e.get("label") or {}).get("name", "")).startswith("tier")]
        merged = [(m.get("merged_by") or {}).get("username") or "" for m in mrs if m.get("state") == "merged"]
    else:
        p = f"/repos/{repo}"
        notes = [x.get("body") or "" for x in _pages(forge, f"{p}/issues/{n}/comments")]
        mrs = [m for m in _pages(forge, f"{p}/pulls?state=all") if fixes.search(m.get("body") or "")]
        labels = [(e.get("actor") or {}).get("login") or "" for e in _pages(forge, f"{p}/issues/{n}/events")
                  if e.get("event") == "labeled" and str((e.get("label") or {}).get("name", "")).startswith("tier")]
        merged = []
        for m in mrs:
            if m.get("merged_at"):
                _, full = forge.get(f"{p}/pulls/{m.get('number')}")
                merged.append(((full or {}).get("merged_by") or {}).get("login") or "")
    claims = [c.group("id") for c in (CLAIM.search(b) for b in notes) if c and c.group("phase") not in FINISHED]
    return {"claims": claims, "mrs": len(mrs), "labels": labels, "merged": merged}


def _once(facts: dict) -> list[str]:
    counts = (("live claim", len(facts["claims"])), ("merge request", facts["mrs"]),
              ("tier label event", len(facts["labels"])), ("merge", len(facts["merged"])))
    return [f"{count} {what}s, not one" for what, count in counts if count != 1]


def acting_as(g1: Gateway, forge_kind: str, host: str, owner: str, repo: str) -> dict:
    q = urllib.parse.urlencode({"owner": owner, "repo": repo, "provider": forge_kind, "host": host})
    status, body = g1.api(f"/acting-as?{q}")
    if status != 200 or not isinstance(body, dict):
        raise RuntimeError(f"gateway 1's acting-as answered {status}")
    return body


def f4(facts: dict, g2_crews: set[str], triager: str, merger: str) -> tuple[str, str]:
    bad = _once(facts)
    if facts["claims"] and not set(facts["claims"]) <= g2_crews:
        bad.append(f"the live claim is by {', '.join(facts['claims'])}, not a crew of gateway 2")
    if facts["labels"] and set(facts["labels"]) != {triager}:
        bad.append(f"the tier label was set by {', '.join(facts['labels'])}, not the triager {triager or '?'}")
    if facts["merged"] and set(facts["merged"]) != {merger}:
        bad.append(f"merged by {', '.join(facts['merged'])}, not the merger {merger or '?'}")
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", f"claimed by {facts['claims'][0]} (gateway 2), labelled by {triager}, merged by {merger}"


def f5(facts: dict) -> tuple[str, str]:
    bad = _once(facts)
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", f"claimed by {facts['claims'][0]}, one merge request, one label event, one merge"


def f6(bundle: str | None) -> tuple[str, str]:
    if not bundle:
        return "blocked", "no --bundle: which file the add wrote is not known"
    if os.path.lexists(bundle):
        return "mismatch", f"{bundle} still exists"
    return "ok", f"{bundle} is gone"


# ---------------------------------------------------------------- the run

def run(ctx) -> None:
    exp = {cid: e for cid, _, e in CHECKS}
    homes, ports = ctx.factory_homes, ctx.factory_ports
    if len(homes) != 2 or len(ports) != 2:
        for cid in exp:
            step.log(ctx.run, cid, "blocked", exp[cid], "needs --factory-home and --factory-port twice (gateway 1, then 2)")
        return
    g1, g2 = Gateway(homes[0], ports[0], ctx.run, "gw1"), Gateway(homes[1], ports[1], ctx.run, "gw2")
    owner, _, name = (ctx.repo or "").rpartition("/")

    def go(cid, fn):
        try:
            status, actual = fn()
        except Exception as e:  # noqa: BLE001 - one check dying leaves the others to run
            status, actual = "blocked", f"{e.__class__.__name__}: {e}"
        step.log(ctx.run, cid, status, exp[cid], actual)

    go("it#f1", lambda: f1(ctx.run, g1, g2))
    go("it#f2", lambda: f2(g1, g2))
    go("it#f3", lambda: f3(g2, owner, name))
    forge = ctx.forges.get(ctx.forge_kind)
    issues = list(ctx.issues)
    if forge is None or not ctx.repo or len(issues) != 2:
        for cid in ("it#f4", "it#f5", "it#f7"):
            step.log(ctx.run, cid, "blocked", exp[cid], "needs --forge, --repo and --issue twice (issue 1, then 2)")
    else:
        host = urllib.parse.urlparse(forge.base).hostname or ""
        host = "github.com" if forge.kind == "github" and host == "api.github.com" else host

        def four():
            who = acting_as(g1, forge.kind, host, owner, name)
            crews2 = set((acting_as(g2, forge.kind, host, owner, name).get("crews") or {}))
            triager = ((who.get("triage") or {}).get("code_host")) or ""
            merger = ((who.get("merge") or {}).get("code_host")) or ""
            return f4(issue_facts(forge, ctx.repo, int(issues[0])), crews2, triager, merger)

        go("it#f4", four)
        go("it#f5", lambda: f5(issue_facts(forge, ctx.repo, int(issues[1]))))

        def seven():
            crews1 = set((acting_as(g1, forge.kind, host, owner, name).get("crews") or {}))
            crews2 = set((acting_as(g2, forge.kind, host, owner, name).get("crews") or {}))
            return f7(g1, g2, crews1, crews2)

        go("it#f7", seven)
    go("it#f6", lambda: f6(ctx.bundle))
