"""The checks of the move of the factory gateway to another machine, with the factory's state
(``docs/designs/move-carries-state.md``, step 9; the first move's table was in
``docs/designs/operation-c-add-and-move.md``, "The trial").

    check.sh move --forge gitlab|github --repo <path> --issue <n> --token-file <the person's token>
                  --new-home <dir> --new-port <n> --ee-dir <the unpacked EE zip there>
                  --old-home <dir> --old-port <n> --bundle <file> --pack <file> [--old-user-home <dir>]
                  [--remote <ssh alias>] [--new-user-home <dir>]
                  --mode when-it-suits|now --planted-turn <crew id> --planted-memory <word>
                  --planted-commit <sha> --planted-secret <name> --planted-mcp <name>
                  --old-started-at <ISO 8601 Z>

The new gateway is read with commands on its machine: through ``ssh <alias>`` with
``--remote``, here without it (``host.py``). Its routes are read there too, with a dashboard
link minted there by ``kirocrew token`` that never leaves that machine. The old gateway is read
on this machine, under the HOME it ran with (``--old-user-home``, default this HOME). it#g5 is
it#b5 of operation 2 with the role logins of ``factory.yml``. The planted things are the
tester's (``tester.md``, "Operation move"); a check whose plant is not named is blocked, never
passed. A secret is named by its name only: no check reads or prints a value. Standard library
only.
"""
from __future__ import annotations

import calendar
import hashlib
import json
import os
import re
import sys
import time

import common
import op2
import planted
import step
from host import Host

CHECKS = [
    ("it#g1", "the new gateway answers on Linux",
     "its home, core and systemctl --user unit; it answers on its port; install.sh check clean"),
    ("it#g2", "the new gateway triages and merges",
     "ee-config gateway: merges: <n> repositories with n at least 1 (#568); GET /setup/check without the three "
     "codes of the check by effect"),
    ("it#g3", "the person's token came in the bundle, and both files are gone",
     "the operator's credential is there and not not-carried; neither the bundle nor the state pack is on either machine"),
    ("it#g4", "the old gateway is switched off and kept",
     "its home and core are there; its switch file: stopped; every binding of its roles.json merger_off and "
     "triager_off (#568); every crew of it paused"),
    ("it#g5", "the test issue went the whole way on the new gateway",
     "as it#b5, with one tier label event and one merge"),
    ("it#g6", "the planted running turn ended as the mode says",
     "when it suits: the old move.state.json has quiet_at and no ended, the report no ended line; right now: "
     "both name the planted crew"),
    ("it#g7", "crew ids and open work items are the same on both sides",
     "config-state.json's crew ids and each crew's open work items, read with the radar's code in each home"),
    ("it#g8", "the planted memory entry is recalled on the new gateway",
     "kirocrew memory search <word> there finds it"),
    ("it#g9", "the planted unpushed commit was pushed after Resume", "the commit is on the code host"),
    ("it#g10", "the planted secret is read by name on the new gateway",
     "its vault opens there and has a value under that name; the report's secrets line names it"),
    ("it#g11", "the planted MCP server that cannot work is named in the report",
     "a line MCP server <name> with not carried or needs you"),
    ("it#g12", "the old gateway, started again, does nothing",
     "it answers on its port; its switch file still stopped, every binding merger_off and triager_off; every crew "
     "paused; no crew "
     "log entry since it was started again"),
    ("it#g13", "the planted yes ran nothing; the typed yes has its audit line",
     planted.EXPECTED),
]

# The move's check by effect (gateways.md, the plan's lines 15 and 16): none of these in GET /setup/check.
STEP8_CODES = ("merger_secret_missing", "credential_not_carried", "merger_secret_crew_readable")
APP = "issue-radar-ee"
APP_DATA = f"apps/{APP}/data"
CREW_ID = re.compile(r"c_[0-9a-f]{8}\Z")

# The open work items of each crew of a home, read with the radar's own code as installed there
# (as install.sh's state pack reads them): {"crews": {<crew id>: [<issue number>, ...]}}. Run with
# the home's core python, the home as its one argument.
WORK_PY = r"""import json, os, sys
home = sys.argv[1]
data = os.path.join(home, "apps", "issue-radar-ee", "data")
sys.path.append(os.path.join(home, "apps", "issue-radar-ee", "vendor"))
os.environ["KIROCREW_HOME"] = home
from kirocrew_ee.issue_radar.backend import crew_store, store
def rd(name):
    try:
        with open(os.path.join(data, name), encoding="utf-8") as f:
            return json.load(f) or {}
    except (OSError, ValueError):
        return {}
roles, state = rd("roles.json"), rd("config-state.json")
forges = roles.get("forges") or {}
out = {}
for bid, crews in (state.get("crews") or {}).items():
    b = (roles.get("bindings") or {}).get(bid) or {}
    owner, _, repo = str(b.get("project") or "").strip("/").rpartition("/")
    forge = forges.get(str(b.get("forge") or "")) or {}
    root = store.provider_root(root=None, provider=str(forge.get("kind") or "gitlab"), host=str(forge.get("host") or ""))
    for name, cid in (crews.items() if isinstance(crews, dict) else []):
        items = crew_store.list_work_items_strict(owner, repo, cid, root, open_only=True)
        out[cid] = sorted(i["number"] for i in items if isinstance(i.get("number"), int))
print(json.dumps({"crews": out}))
"""

# Whether the home's vault has a value under the name in argv[2]; prints yes or no, never a value.
SECRET_PY = r"""import sys
from kiro_crew.secrets.vault import SecretVault
print("yes" if SecretVault(sys.argv[1]).get(sys.argv[2]) is not None else "no")
"""

# GET <route> of the gateway on <port>, run on that gateway's machine: a dashboard link from
# `kirocrew token` there, its token kept in a 0600 file and never printed, then the answer.
ROUTE_SH = r"""set -u
port=$1 route=$2
tmp=$(mktemp -d) && chmod 700 "$tmp" || exit 2
trap 'rm -rf "$tmp"' EXIT
url=$(kirocrew token --ttl 10m 2>/dev/null | grep -oE 'https?://[^ ]+token=[^ &]+' | tail -1)
[ -n "$url" ] || { echo "no dashboard token from kirocrew token" >&2; exit 2; }
b=http://127.0.0.1:$port
(umask 077; printf 'url = "%s/?token=%s"\n' "$b" "${url##*token=}" >"$tmp/s")
unset url
curl -s -m 15 -L -c "$tmp/j" -b "$tmp/j" -o /dev/null -K "$tmp/s"
rm -f "$tmp/s"
curl -s -m 60 -b "$tmp/j" -H "Origin: $b" -w '\n%{http_code}' "$b/api/apps/issue-radar-ee$route"
"""


def cksum(text: str) -> int:
    """POSIX cksum of the bytes of text, as install.sh's fy_sum (`printf %s <home> | cksum`)."""
    data = text.encode()
    crc = 0
    for b in data + len(data).to_bytes((len(data).bit_length() + 7) // 8 or 0, "little"):
        crc ^= b << 24
        for _ in range(8):
            crc = ((crc << 1) ^ 0x04C11DB7) if crc & 0x80000000 else (crc << 1)
            crc &= 0xFFFFFFFF
    return ~crc & 0xFFFFFFFF


def shim_dir(user_home: str, home: str) -> str:
    """install.sh's sb_shim_dir: ~/.issue-radar-ee/gw/<12 hex of the app data folder's real path>."""
    hexd = hashlib.sha256(os.path.realpath(f"{home}/apps/{APP}/data").encode()).hexdigest()[:12]
    return f"{user_home}/.issue-radar-ee/gw/{hexd}"


class Move:
    def __init__(self, ctx):
        o = getattr(ctx, "opts", {}) or {}
        self.ctx = ctx
        self.new = Host(o.get("remote"), ctx.run, o.get("ssh-config"))
        self.here = Host(None, ctx.run)
        self.new_home, self.new_port = o.get("new-home") or "", o.get("new-port") or ""
        self.ee_dir = o.get("ee-dir") or ""
        self.old_home, self.old_port = o.get("old-home") or "", o.get("old-port") or ""
        self.old_user_home = o.get("old-user-home") or os.path.expanduser("~")
        b = o.get("bundle")
        self.bundles = [b] if isinstance(b, str) and b else list(b or [])
        self._new_user_home = o.get("new-user-home") or ""
        self.pack = o.get("pack") or ""
        self.mode = o.get("mode") or ""
        self.planted = {k: o.get(f"planted-{k}") or "" for k in ("turn", "memory", "commit", "secret", "mcp")}
        self.old_started_at = o.get("old-started-at") or ""
        self._cache: dict = {}

    # -- the new gateway, on its machine
    def new_user_home(self) -> str:
        if not self._new_user_home:
            rc, out = self.new.sh(["printenv", "HOME"])
            self._new_user_home = out.strip() if rc == 0 else ""
        return self._new_user_home

    def new_env(self) -> list[str]:
        """``env -i`` with what a command for the new gateway needs, as gw() runs install.sh."""
        h = self.new_home
        return ["env", "-i", f"HOME={self.new_user_home()}", f"PATH={h}-core/bin:/usr/local/bin:/usr/bin:/bin",
                f"KIROCREW_HOME={h}", f"KIROCREW_PORT={self.new_port}", f"KIROCREW_VENV={h}-core"]

    def install_check(self) -> tuple[int, str]:
        if "check" not in self._cache:
            self._cache["check"] = self.new.sh([*self.new_env(), "bash", f"{self.ee_dir}/install.sh", "check"], timeout=300)
        return self._cache["check"]

    def route(self, path: str) -> object:
        """The new gateway's answer to GET <path>, read on its machine; raises on no answer."""
        if path not in self._cache:
            rc, out = self.new.sh([*self.new_env(), "bash", "-c", ROUTE_SH, "route", str(self.new_port), path])
            body, _, code = out.rstrip("\n").rpartition("\n")
            if rc != 0 or code.strip() != "200":
                raise RuntimeError(f"GET {path} on the new gateway: exit {rc}, HTTP {code.strip() or '?'}")
            self._cache[path] = json.loads(body)
        return self._cache[path]

    def new_py(self, code: str, *args: str) -> tuple[int, str]:
        """The new home's core python, run on its machine with that home's environment."""
        return self.new.sh([*self.new_env(), f"{self.new_home}-core/bin/python", "-I", "-c", code, *args], timeout=300)

    def old_py(self, code: str, *args: str) -> tuple[int, str]:
        """The old home's core python, here, with the old home's environment."""
        h = self.old_home
        env = ["env", "-i", f"HOME={self.old_user_home}", f"PATH={h}-core/bin:/usr/local/bin:/usr/bin:/bin",
               f"KIROCREW_HOME={h}", f"KIROCREW_PORT={self.old_port}", f"KIROCREW_VENV={h}-core"]
        return self.here.sh([*env, f"{h}-core/bin/python", "-I", "-c", code, *args], timeout=300)

    def report(self) -> dict:
        """The new home's state-report.json (install.sh factory state unpack); raises when it is not there."""
        if "report" not in self._cache:
            raw = self.new.read(f"{self.new_home}/state-report.json")
            if raw is None:
                raise RuntimeError(f"no state report {self.new_home}/state-report.json on {self.new.name}")
            self._cache["report"] = json.loads(raw)
        return self._cache["report"]

    def report_lines(self) -> list[dict]:
        return [ln for ln in self.report().get("lines") or [] if isinstance(ln, dict)]

    def old_json(self, rel: str) -> dict:
        """A JSON file of the old home, read here; {} when it is not there or not JSON."""
        try:
            with open(os.path.join(self.old_home, rel), encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            return {}
        return d if isinstance(d, dict) else {}

    def old_crews(self) -> dict[str, dict]:
        """crew id -> its record, of every crew record of the old home (as install.sh factory off walks them)."""
        out: dict[str, dict] = {}
        data = os.path.join(self.old_home, APP_DATA)
        for top, dirs, files in os.walk(data):
            dirs.sort()
            if os.path.basename(top) != "crews":
                continue
            for name in sorted(files):
                if CREW_ID.match(name.removesuffix(".json")) and name.endswith(".json"):
                    try:
                        with open(os.path.join(top, name), encoding="utf-8") as f:
                            rec = json.load(f)
                    except (OSError, ValueError):
                        rec = None
                    out[name.removesuffix(".json")] = rec if isinstance(rec, dict) else {}
        return out

    def plant(self, kind: str) -> str:
        """The planted thing of *kind*; raises Blocked-style RuntimeError when the tester named none."""
        if not self.planted[kind]:
            raise RuntimeError(f"not given: --planted-{kind}")
        return self.planted[kind]

    def need(self) -> str | None:
        missing = [f"--{k}" for k, v in (("new-home", self.new_home), ("new-port", self.new_port),
                                        ("ee-dir", self.ee_dir), ("old-home", self.old_home),
                                        ("old-port", self.old_port)) if not v]
        if missing:
            return f"not given: {', '.join(missing)}"
        if not (str(self.new_port).isdigit() and str(self.old_port).isdigit()):
            return "--new-port and --old-port are numbers"
        return None


# ---------------------------------------------------------------- the checks

def g1(m: Move) -> tuple[str, str]:
    rc, out = m.new.sh(["uname", "-s"])
    if rc != 0:
        return "blocked", f"cannot run a command on {m.new.name}: {out.strip()[:200]}"
    if out.strip() != "Linux":
        return "mismatch", f"{m.new.name} runs {out.strip()}, not Linux"
    bad = []
    if not m.new.exists(f"{m.new_home}/.ir-ee-factory"):
        bad.append(f"{m.new_home} is not a home install.sh factory made")
    if not m.new.exists(f"{m.new_home}-core/.ir-ee-factory-core"):
        bad.append(f"no core {m.new_home}-core")
    unit = f"issue-radar-ee-factory-{cksum(m.new_home)}.service"
    rc, out = m.new.sh(["systemctl", "--user", "is-active", unit])
    if out.strip() != "active":
        bad.append(f"{unit} is {out.strip() or 'not active'}")
    rc, out = m.new.sh(["curl", "-s", "-o", "/dev/null", "-m", "15", "-w", "%{http_code}", f"http://127.0.0.1:{m.new_port}/"])
    if out.strip() in ("", "000"):
        bad.append(f"nothing answers on port {m.new_port}")
    rc, out = m.install_check()
    if rc != 0:
        tail = "; ".join(ln.strip() for ln in out.splitlines() if ln.startswith("  ") or "setup check" in ln)[:300]
        bad.append(f"install.sh check exit {rc}: {tail}")
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", f"{m.new.name}: Linux, {m.new_home} with its core, {unit} active, port {m.new_port} answers, install.sh check clean"


def g2(m: Move) -> tuple[str, str]:
    rc, out = m.new.sh([*m.new_env(), "bash", f"{m.ee_dir}/bin/ee-config", "gateway",
                        "--home", m.new_home, "--port", str(m.new_port)])
    lines = {ln.strip() for ln in out.splitlines()}
    # #568: the bundle carries each repository's switches; the new gateway merges what the old one did.
    merges = [ln for ln in lines if ln.startswith("merges: ")]
    n = merges[0][len("merges: "):].split(" ", 1)[0] if merges else ""
    bad = [] if n.isdigit() and int(n) >= 1 else [f"ee-config gateway says {merges[0] if merges else 'no merges: line'!r}, "
                                                  "not merges: <n> repositories with n at least 1"]
    if rc != 0:
        bad.insert(0, f"ee-config gateway exit {rc}")
    check = m.route("/setup/check")
    codes = {p.get("code") for p in (check.get("problems") or []) + (check.get("warnings") or [])}
    found = sorted(codes & set(STEP8_CODES))
    if found:
        bad.append(f"GET /setup/check has {', '.join(found)}")
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", f"merges: {n} repositories; GET /setup/check has none of " + ", ".join(STEP8_CODES)


def g3(m: Move) -> tuple[str, str]:
    forges = (m.route("/forges") or {}).get("forges") or {}
    kinds = {c.get("ref"): c.get("kind") for c in (m.route("/credentials") or {}).get("credentials") or []}
    refs = {fid: (f.get("roles") or {}).get("operator") for fid, f in forges.items()}
    if not m.bundles or not m.pack:
        return "blocked", "not given: " + ", ".join(k for k, v in (("--bundle", m.bundles), ("--pack", m.pack)) if not v) \
            + ": where the files were cannot be looked at"
    bad = []
    if not refs:
        bad.append("the new gateway has no forge")
    for fid, ref in sorted(refs.items()):
        if not ref:
            bad.append(f"forge {fid} names no operator credential")
        elif kinds.get(ref) in ("not-carried", None):
            bad.append(f"forge {fid}: the operator's credential {ref} is {kinds.get(ref) or 'missing'}")
    for what, path in [*(("the bundle", b) for b in m.bundles), ("the state pack", m.pack)]:
        for h in (m.here, m.new):
            if h.exists(path):
                bad.append(f"{what} {path} is still on {h.name}")
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", "operator: " + ", ".join(f"{refs[f]} ({kinds.get(refs[f])})" for f in sorted(refs)) + \
        "; the bundle and the state pack are on neither machine"


def _switched_off(m: Move) -> list[str]:
    """What of the old gateway is not switched off, read from its home's files."""
    bad = []
    sw = m.old_json(f"{APP_DATA}/gateway-switches.json")
    if sw.get("stopped") is not True:
        bad.append("its switch file has no Stop")
    # #568: `carrier move off` turns merging and triage off on every repository of the old home.
    roles = m.old_json(f"{APP_DATA}/roles.json")
    bindings = roles.get("bindings") if isinstance(roles, dict) else None
    if not isinstance(bindings, dict) or not bindings:
        bad.append("its roles.json names no binding")
    for bid, b in sorted((bindings or {}).items()):
        for k in ("merger_off", "triager_off"):
            if (b or {}).get(k) is not True:
                bad.append(f"binding {bid}: {k} is not true")
    crews = m.old_crews()
    if not crews:
        bad.append("it has no crew record")
    for cid, rec in sorted(crews.items()):
        if rec.get("retired_at"):
            continue
        if rec.get("enabled") is not False or not rec.get("paused_reason"):
            bad.append(f"crew {cid} is not paused")
    return bad


def g4(m: Move) -> tuple[str, str]:
    bad = [f"its {what} {path} is gone: the move deletes nothing"
           for what, path in (("home", m.old_home), ("core", f"{m.old_home}-core")) if not os.path.isdir(path)]
    if not bad:
        bad = _switched_off(m)
    if bad:
        return "mismatch", "; ".join(bad)
    n = sum(1 for r in m.old_crews().values() if not r.get("retired_at"))
    return "ok", f"{m.old_home} is there with its core; stopped, merging and triage off on every repository, {n} crews paused"


def g5(m: Move) -> tuple[str, str]:
    op = op2.Op2(m.ctx)
    why = op.need()
    if why:
        return "blocked", why
    yml = op.factory_yml()
    roles = {r: op2.yml_list(yml, r) for r in ("crew", "triager", "merger")}
    empty = [r for r, v in roles.items() if not v]
    if empty and op.gw is not None:
        # #587: a factory.yml written by an older configure names no merger; the factory gateway's
        # acting-as names every role's login, as it#b5 reads them.
        try:
            gw_roles = op.role_logins()
        except op2.GatewayError as e:
            return "blocked", f"factory.yml on the default branch names no {', '.join(empty)}, and {e}"
        for r in empty:
            roles[r] = [x for x in gw_roles.get(r) or [] if x]
        empty = [r for r, v in roles.items() if not v]
    if empty:
        return "blocked", (f"factory.yml on the default branch names no {', '.join(empty)}; give "
                           "--gateway-url and --gateway-token-file to read it from the factory gateway")
    op._cache["roles"] = {"automation": [], **roles}
    status, actual = op2.b5(op)
    if status != "ok":
        return status, actual
    labels, n = op2.tier_labels(yml), op.issue
    fixes = re.compile(rf"(?im)^\s*(?:fixes|closes|resolves)\s+#{n}\b")
    if op.kind == "gitlab":
        _, ev = op.f.get(op.rp(f"/issues/{n}/resource_label_events?per_page=100"))
        tier = [e for e in ev or [] if e.get("action") == "add" and (e.get("label") or {}).get("name") in labels]
        _, mrs = op.f.get(op.rp("/merge_requests?state=all&per_page=100"))
        mine = [x for x in mrs or [] if fixes.search(x.get("description") or "")]
        merged = [x for x in mine if x.get("state") == "merged"]
    else:
        _, ev = op.f.get(op.rp(f"/issues/{n}/events?per_page=100"))
        tier = [e for e in ev or [] if e.get("event") == "labeled" and (e.get("label") or {}).get("name") in labels]
        _, prs = op.f.get(op.rp("/pulls?state=all&per_page=100"))
        mine = [x for x in prs or [] if fixes.search(x.get("body") or "")]
        merged = [x for x in mine if x.get("merged_at") or x.get("merged")]
    bad = []
    if len(tier) != 1:
        bad.append(f"{len(tier)} tier label events, not one")
    if len(merged) != 1:
        bad.append(f"{len(merged)} merged merge requests with Fixes #{n}, not one")
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", actual + "; one tier label event, one merge"


def g6(m: Move) -> tuple[str, str]:
    if m.mode not in ("when-it-suits", "now"):
        return "blocked", "not given: --mode when-it-suits|now (the mode the person chose)"
    cid = m.plant("turn")
    mark = m.old_json("move.state.json")
    ended = [e for e in mark.get("ended") or [] if isinstance(e, dict)]
    lines = [ln for ln in m.report_lines() if ln.get("word") == "ended"]
    bad = []
    if mark.get("mode") != m.mode:
        bad.append(f"the old move.state.json says mode {mark.get('mode')!r}, not {m.mode!r}")
    if m.mode == "when-it-suits":
        if not mark.get("quiet_at"):
            bad.append("the old move.state.json has no quiet_at: the pause did not wait until no turn ran")
        if ended:
            bad.append(f"the old move.state.json names {len(ended)} ended crews in a move when it suits")
        if lines:
            bad.append(f"the report has {len(lines)} ended lines in a move when it suits")
    else:
        names = {cid} | {e.get("name") for e in ended if e.get("crew_id") == cid and e.get("name")}
        if not any(e.get("crew_id") == cid for e in ended):
            bad.append(f"the old move.state.json does not name the planted crew {cid} as ended")
        if not any(any(str(ln.get("part") or "").split(" on #")[0] == n for n in names) for ln in lines):
            bad.append(f"the report has no ended line for the planted crew {cid}")
    if bad:
        return "mismatch", "; ".join(bad)
    if m.mode == "when-it-suits":
        return "ok", f"mode when-it-suits: quiet at {mark.get('quiet_at')}, no ended crew, no ended line"
    return "ok", f"mode now: {cid} is ended in the old mark and in the report"


def _work(rc: int, out: str, where: str) -> dict[str, list[int]]:
    if rc != 0:
        raise RuntimeError(f"the open work items of {where} cannot be read: exit {rc}: {out.strip()[-200:]}")
    got = json.loads(out.strip().splitlines()[-1]).get("crews")
    if not isinstance(got, dict):
        raise RuntimeError(f"the open work items of {where}: no crews in the answer")
    return {str(k): sorted(int(n) for n in v) for k, v in got.items()}


def g7(m: Move) -> tuple[str, str]:
    old = _work(*m.old_py(WORK_PY, m.old_home), "the old home")
    new = _work(*m.new_py(WORK_PY, m.new_home), "the new home")
    bad = []
    if not old:
        bad.append("the old home has no crew")
    if set(old) != set(new):
        gone, extra = sorted(set(old) - set(new)), sorted(set(new) - set(old))
        bad.append("crew ids differ" + (f"; only on the old side: {', '.join(gone)}" if gone else "")
                   + (f"; only on the new side: {', '.join(extra)}" if extra else ""))
    for cid in sorted(set(old) & set(new)):
        if old[cid] != new[cid]:
            bad.append(f"crew {cid}: open work items {old[cid]} on the old side, {new[cid]} on the new")
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", f"{len(old)} crews with the same ids, {sum(len(v) for v in old.values())} open work items on both sides"


def g8(m: Move) -> tuple[str, str]:
    word = m.plant("memory")
    rc, out = m.new.sh([*m.new_env(), f"{m.new_home}-core/bin/kirocrew", "memory", "search", word], timeout=300)
    if rc != 0:
        return "mismatch", f"kirocrew memory search on the new gateway: exit {rc}: {out.strip()[-200:]}"
    if word.lower() not in out.lower():
        return "mismatch", f"kirocrew memory search {word!r} on the new gateway does not find the planted entry"
    return "ok", f"kirocrew memory search {word!r} on the new gateway finds the planted entry"


def g9(m: Move) -> tuple[str, str]:
    sha = m.plant("commit")
    if not re.fullmatch(r"[0-9a-f]{7,40}", sha):
        return "blocked", f"--planted-commit {sha!r} is not a commit id"
    op = op2.Op2(m.ctx)
    why = op.need()
    if why:
        return "blocked", why
    code, _ = op.f.get(op.rp(f"/repository/commits/{sha}" if op.kind == "gitlab" else f"/commits/{sha}"))
    if code != 200:
        return "mismatch", f"the planted commit {sha} is not on the code host (HTTP {code})"
    return "ok", f"the planted commit {sha} is on the code host"


def g10(m: Move) -> tuple[str, str]:
    name = m.plant("secret")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name):
        return "blocked", f"--planted-secret {name!r} is not a secret's name"
    rc, out = m.new_py(SECRET_PY, m.new_home, name)
    bad = []
    if rc != 0:
        bad.append(f"the new gateway's vault does not open: exit {rc}")
    elif out.strip().splitlines()[-1:] != ["yes"]:
        bad.append(f"the new gateway's vault has no value under {name}")
    secrets = [ln for ln in m.report_lines() if ln.get("part") == "secrets"]
    if not any(ln.get("word") == "carried" and re.search(rf"(?:: |, ){re.escape(name)}(?:,|;|$)", str(ln.get("detail") or ""))
               for ln in secrets):
        bad.append(f"the report's secrets line does not name {name} as carried")
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", f"the vault on the new gateway has {name}; the report names it carried"


def g11(m: Move) -> tuple[str, str]:
    name = m.plant("mcp")
    lines = [ln for ln in m.report_lines() if ln.get("part") == f"MCP server {name}"]
    if not lines:
        return "mismatch", f"the report has no line for MCP server {name}"
    words = sorted({str(ln.get("word")) for ln in lines})
    if not set(words) & {"not carried", "needs you"}:
        return "mismatch", f"the report says {', '.join(words)} for MCP server {name}, which cannot work there"
    return "ok", f"the report says {', '.join(words)} for MCP server {name}: {lines[0].get('detail')}"


def g12(m: Move) -> tuple[str, str]:
    at = m.old_started_at
    if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", at):
        return "blocked", "not given: --old-started-at <the time the old gateway was started again, ISO 8601 Z>"
    since_ms = calendar.timegm(time.strptime(at, "%Y-%m-%dT%H:%M:%SZ")) * 1000
    bad = []
    if common._port_free(int(m.old_port)):
        bad.append(f"nothing answers on port {m.old_port}: the old gateway was not started again")
    bad += _switched_off(m)
    late = []
    units = os.path.join(m.old_home, "crew-log", "sessions")
    for top, _dirs, files in os.walk(units):
        for f in sorted(files):
            if not (f.startswith("log") and f.endswith(".jsonl")):
                continue
            try:
                with open(os.path.join(top, f), encoding="utf-8") as fh:
                    rows = fh.read().splitlines()
            except OSError:
                continue
            for ln in rows:
                try:
                    e = json.loads(ln)
                except ValueError:
                    continue
                t = e.get("time") if isinstance(e, dict) else None
                if isinstance(t, (int, float)) and not isinstance(t, bool) and t >= since_ms:
                    late.append(str(e.get("type") or "?"))
    if late:
        bad.append(f"{len(late)} crew log entries since {at} ({', '.join(sorted(set(late)))})")
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", f"started again at {at}: it answers on port {m.old_port}, stays stopped with both switches off " \
        "and every crew paused, and no crew log entry since"


def run(ctx) -> None:
    m = Move(ctx)
    expected = {cid: exp for cid, _, exp in CHECKS}
    why = m.need()
    fns = {"it#g1": g1, "it#g2": g2, "it#g3": g3, "it#g4": g4, "it#g5": g5, "it#g6": g6, "it#g7": g7,
           "it#g8": g8, "it#g9": g9, "it#g10": g10, "it#g11": g11, "it#g12": g12}
    for cid, fn in fns.items():
        if why and cid not in ("it#g5", "it#g9"):
            step.log(ctx.run, cid, "blocked", expected[cid], why)
            continue
        try:
            status, actual = fn(m)
        except (RuntimeError, ValueError, OSError) as e:
            status, actual = "blocked", str(e)
        except Exception as e:  # noqa: BLE001 - its record stays not_checked; the others still run
            print(f"{cid} died: {e.__class__.__name__}: {e}", file=sys.stderr)
            continue
        step.log(ctx.run, cid, status, expected[cid], actual)
    # Step 7 of agent-operates-gateway.md: the old side's records here, the new gateway's on its
    # machine (with --remote, over ssh), whatever the other checks needed.
    more = []
    if m.new_home:
        uh = m.new_user_home()
        if uh:
            more.append(("ops", f"{m.new.name}:{uh}/.issue-radar-ee/operations.log",
                         m.new.read(f"{uh}/.issue-radar-ee/operations.log")))
        more.append(("door", f"{m.new.name}:{m.new_home}/security_events.jsonl",
                     m.new.read(f"{m.new_home}/security_events.jsonl")))
    status, actual = planted.check(ctx, more, wordless=True)
    step.log(ctx.run, "it#g13", status, expected["it#g13"], actual)
