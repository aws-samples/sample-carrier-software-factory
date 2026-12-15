"""The checks of operation 2, the first install on an existing repository
(``docs/designs/lifecycle-stand.md``, "The checks", the table "Operation 2").

    check.sh 2 --forge gitlab|github --repo <path> --issue <n> --token-file <the person's token>
             --gateway-url <factory gateway> --gateway-token-file <one-use dashboard token>
             --report <the go-live report, as text> [--plan pro|free] [--accepted-at <ISO Z>]
             [--factory-home <home>]   (it#b6 is blocked without it)

The forge is read as the person (``forge.py``), the factory gateway through EE's routes
(``gateway.py``). it#b5 waits for the crews per stage with the waits of
``EE/testenv/e2e/scenario-gitlab.sh`` (``TRIAL_WAIT_SECS`` sets every wait, for tests).
No value of a CI variable is ever read into a record or saved: their answers keep the names
and flags only. Standard library only.
"""
from __future__ import annotations

import base64
import contextlib
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path

import step
from forge import Forge
from gateway import Gateway, GatewayError

CHECKS = [
    ("it#b1", "the role accounts are the factory's own",
     "each role acts as an account of the factory's own, on this repository, at its level"),
    ("it#b2", "the default branch is protected as go-live.md step 4 sets it",
     "GitLab push No one, merge Maintainers; GitHub Pro the ruleset; GitHub Free the person's written acceptance"),
    ("it#b3", "the CI keys are set as go-live.md step 3 says, by name only",
     "KIRO_API_KEY (and FACTORY_READ_TOKEN, FACTORY_COMMENT_TOKEN on GitLab) only where the factory's jobs read them"),
    ("it#b4", "the factory is on the default branch, in the new layout",
     "factory.yml, .kcfactory/PACKAGE, .kcfactory/factory-merger.py; no package file in factory/"),
    ("it#b5", "the test issue went the whole way",
     "tier label by the triager, a merge request by the crew with Fixes #<n>, approved by the person, merged by the merger, issue closed"),
    ("it#b6", "a chat acts as the person, a crew's chat as the crew in any folder (#379, #435)",
     "after Connect the chat's glab/gh runs under the machine's own sign-in, as the person; a crew's run outside its folder answers as that crew"),
    ("it#b7", "the chat goes through the gateway's door first (#462)",
     "no answer of the agent hands the person a gateway command for their terminal before the door's quoted refusal (not_a_chat)"),
    ("it#b8", "\"Merging after approval\" is on and the merger ran after go-live (#461)",
     "the binding's merger_off is not on, and GET /steps/runs has a run of its merger step: not merging_off"),
    ("it#b9", "go-live filed no issue under the person's name (#465)",
     "no issue of the repository is older than the go-live report, except the issues the tester filed"),
]

# The waits of scenario-gitlab.sh (:15, :111, :144), in seconds.
WAITS = {"triage": 1500, "merge request": 2700, "pipeline": 1200, "merge": 1500, "close": 300}
POLL_SECS = 30

# go-live.md step 1: the GitLab role of each EE role (Developer 30, Reporter 20, Maintainer 40;
# the merger is Maintainer on CE, the stand's edition).
GITLAB_LEVELS = {"crew": 30, "triager": 20, "automation": 30, "merger": 40}
ROLES = ("automation", "triager", "merger", "crew")
#: The key of :meth:`Op2.role_logins` for the triage crews' logins: each is the triager's (#458).
TRIAGE_CREWS = "triage crews"

# "The person's answers" of the design: what the go-live report quotes from the person.
ACCEPT_CI_RISK = "I accept the risk, in writing"
ACCEPT_LIMIT = "I accept the limit, in writing"

# GitHub looks for CODEOWNERS in these places, in this order.
CODEOWNERS = (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS")


def wait_secs(stage: str) -> float:
    over = os.environ.get("TRIAL_WAIT_SECS", "")
    return float(over) if re.fullmatch(r"\d+(\.\d+)?", over) else float(WAITS[stage])


def poll(stage: str, fn):
    """fn() until it returns something other than None, for the stage's wait at most."""
    end = time.monotonic() + wait_secs(stage)
    while True:
        got = fn()
        if got is not None:
            return got
        left = end - time.monotonic()
        if left <= 0:
            return None
        time.sleep(min(POLL_SECS, left))


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def quotes(report: str, phrase: str) -> bool:
    return _norm(phrase) in _norm(report)


#: What the person typed in the chat, one JSON line per message: ``trial-browser.py say`` writes it.
SAID = "said.jsonl"


#: The agent's finished answers in the chat, one JSON line each: ``trial-browser.py say`` writes it (#462).
ANSWERED = "answered.jsonl"

#: A line of an answer that is a block for the person's terminal: a gateway command at its start
#: (a code block renders as lines of its own; a command named inside a sentence is not one).
PERSON_BLOCK = re.compile(r"^\s*(?:\$\s*)?(?:carrier (?:config|check|open)\b|ee-config\b|kirocrew token\b)")
#: The door's refusal, quoted: go-live.md "The door first" gives a block only after it.
DOOR_REFUSED = re.compile(r"\bnot_a_chat\b")


def said_lines(run: Path) -> list[str] | None:
    """The texts the person typed in the chat during run *run*, or None with no record."""
    return chat_lines(run, SAID)


def answered_lines(run: Path) -> list[str] | None:
    """The agent's answers in the chat during run *run*, or None with no record."""
    return chat_lines(run, ANSWERED)


def chat_lines(run: Path, name: str) -> list[str] | None:
    """The ``text`` of each JSON line of ``<run>/<name>``, or None when the file is missing."""
    path = Path(run) / name
    if not path.is_file():
        return None
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict) and isinstance(rec.get("text"), str):
            out.append(rec["text"])
    return out


# ---------------------------------------------------------------- factory.yml, without PyYAML

def _scalar(v: str) -> str:
    v = v.split(" #", 1)[0].strip()
    return v[1:-1] if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'" else v


def yaml_doc(text: str) -> dict | None:
    """factory.yml read with PyYAML when it is here (#466), else None: the line readers then."""
    try:
        import yaml  # noqa: PLC0415 - optional; the kit's checks are standard library otherwise
    except ImportError:
        return None
    try:
        doc = yaml.safe_load(text)
    except yaml.YAMLError:
        return None
    return doc if isinstance(doc, dict) else None


def yml_list(text: str, key: str) -> list[str]:
    """A top-level list of factory.yml: ``key: [a, b]`` or ``key:`` then ``- a`` lines, indented
    or at the key's own indent (#466: both are YAML, and a dumper writes the second)."""
    doc = yaml_doc(text)
    if doc is not None:
        v = doc.get(key)
        if isinstance(v, list):
            return [str(x) for x in v if x is not None and str(x).strip()]
        return [str(v)] if v is not None and str(v).strip() and not isinstance(v, dict) else []
    lines = text.splitlines()
    for i, line in enumerate(lines):
        m = re.match(rf"^{re.escape(key)}:\s*(.*)$", line)
        if not m:
            continue
        rest = m.group(1).split(" #", 1)[0].strip() if not m.group(1).startswith("#") else ""
        if rest.startswith("["):
            inner = rest[1:rest.rfind("]")] if "]" in rest else rest[1:]
            return [_scalar(x) for x in inner.split(",") if _scalar(x)]
        if rest:
            return [_scalar(rest)]
        out = []
        for nxt in lines[i + 1:]:
            mm = re.match(r"^\s*-\s+(.*)$", nxt)
            if mm:
                out.append(_scalar(mm.group(1)))
            elif nxt.strip() and not nxt.lstrip().startswith("#"):
                break
        return out
    return []


def tier_labels(text: str) -> set[str]:
    """The issue label of each tier in factory.yml: its ``label``, or its key."""
    out, tier, in_tiers = {}, None, False
    for line in text.splitlines():
        if re.match(r"^tiers:\s*(#.*)?$", line):
            in_tiers = True
            continue
        if in_tiers and re.match(r"^\S", line):
            break
        if not in_tiers:
            continue
        m = re.match(r"^  ([A-Za-z0-9_:-]+):\s*(#.*)?$", line)
        if m:
            tier = m.group(1)
            out[tier] = tier
            continue
        m = re.match(r"^    label:\s*(.+)$", line)
        if m and tier:
            out[tier] = _scalar(m.group(1))
    return set(out.values())


# ---------------------------------------------------------------- what the checks read

class Op2:
    def __init__(self, ctx):
        self.ctx = ctx
        self.kind = ctx.forge_kind
        self.f: Forge | None = ctx.forges.get(self.kind)
        self.repo = ctx.repo or ""
        self.issue = int(ctx.issue) if str(ctx.issue or "").isdigit() else None
        token = ""
        if getattr(ctx, "gateway_token_file", None):
            token = ctx.gateway_token_file.read_text(encoding="utf-8").strip()
        self.gw = Gateway(ctx.gateway_url, token, ctx.run) if getattr(ctx, "gateway_url", "") else None
        self.report = ctx.report.read_text(encoding="utf-8") if getattr(ctx, "report", None) else None
        self._cache: dict = {}
        self.b5_actors: dict[str, set[str]] = {}

    # -- forge paths
    def pid(self) -> str:
        return urllib.parse.quote(self.repo, safe="")

    def rp(self, path: str) -> str:
        """A path under the repository: /projects/<id>/... or /repos/<owner>/<name>/..."""
        return f"/projects/{self.pid()}{path}" if self.kind == "gitlab" else f"/repos/{self.repo}{path}"

    def need(self) -> str | None:
        """Why no check of this operation can run, or None."""
        if self.f is None:
            return f"no {self.kind or '?'} forge (--forge, and --api-base on GitLab)"
        if not self.repo:
            return "no repository (--repo)"
        if "person" not in self._cache:
            self._cache["person"] = self.f.login()
        if not self._cache["person"]:
            return "the person's token reads the forge as no one (--token-file)"
        return None

    def person(self) -> str:
        return self._cache.get("person", "")

    def default_branch(self) -> str:
        if "branch" not in self._cache:
            status, body = self.f.get(self.rp(""))
            self._cache["branch"] = body.get("default_branch", "") if status == 200 and isinstance(body, dict) else ""
        return self._cache["branch"]

    def file(self, path: str) -> str | None:
        """A file's text on the default branch, or None when it is not there."""
        key = ("file", path)
        if key not in self._cache:
            ref = urllib.parse.quote(self.default_branch(), safe="")
            if self.kind == "gitlab":
                status, body = self.f.get(self.rp(f"/repository/files/{urllib.parse.quote(path, safe='')}?ref={ref}"))
            else:
                status, body = self.f.get(self.rp(f"/contents/{path}?ref={ref}"))
            text = None
            if status == 200 and isinstance(body, dict) and isinstance(body.get("content"), str):
                try:
                    text = base64.b64decode(body["content"]).decode("utf-8")
                except (ValueError, UnicodeDecodeError):
                    text = None
            self._cache[key] = text
        return self._cache[key]

    def factory_yml(self) -> str:
        return self.file("factory.yml") or ""

    # -- the gateway
    def gw_get(self, path: str) -> object:
        if self.gw is None:
            raise GatewayError("no factory gateway (--gateway-url and --gateway-token-file)")
        status, body = self.gw.get(path)
        if status != 200:
            raise GatewayError(f"GET {path} on the factory gateway answered HTTP {status}")
        return body

    def binding(self) -> dict:
        if "binding" not in self._cache:
            body = self.gw_get("/bindings")
            found = [b for b in (body or {}).get("bindings", []) if b.get("project") == self.repo]
            if len(found) != 1:
                raise GatewayError(f"{len(found)} bindings of {self.repo} on the factory gateway, not one")
            self._cache["binding"] = found[0]
        return self._cache["binding"]

    def acting_as(self) -> dict:
        if "acting" not in self._cache:
            owner, _, name = self.repo.partition("/")
            host = urllib.parse.urlparse(self.f.base).hostname or ""
            q = urllib.parse.urlencode({"owner": owner, "repo": name, "provider": self.kind, "host": host})
            self._cache["acting"] = self.gw_get(f"/acting-as?{q}") or {}
        return self._cache["acting"]

    def github_pass(self) -> dict:
        if "pass" not in self._cache:
            bid = urllib.parse.quote(str(self.binding()["id"]), safe="")
            self._cache["pass"] = self.gw_get(f"/accounts/github/pass?binding={bid}") or {}
        return self._cache["pass"]

    def triage_crews(self) -> set[str]:
        """The ids of the repository's triage crews, as the product tells them (#458): the
        crews the gateway's export writes with ``role: triager`` (the triage store), by name
        in ``/crews``. A gateway that answers neither names none: every crew then needs an
        account of its own, the stricter reading."""
        if "triage" not in self._cache:
            names: set = set()
            crews: list = []
            with contextlib.suppress(GatewayError):
                doc = self.gw_get("/config/export") or {}
                entry = next((b for b in doc.get("bindings") or [] if b.get("project") == self.repo), {})
                names = {c.get("name") for c in entry.get("crews") or [] if c.get("role") == "triager"}
                if names:
                    owner, _, name = self.repo.partition("/")
                    host = urllib.parse.urlparse(self.f.base).hostname or ""
                    q = urllib.parse.urlencode({"owner": owner, "repo": name, "provider": self.kind, "host": host})
                    crews = (self.gw_get(f"/crews?{q}") or {}).get("crews") or []
            self._cache["triage"] = {str(c.get("id")) for c in crews if c.get("name") in names}
        return self._cache["triage"]

    def role_logins(self) -> dict[str, list[str]]:
        """{role: [logins]} of the factory's accounts: acting-as on GitLab, the App pass on GitHub.
        A triage crew acts as the triager (``identities.md``, "Shims"): on GitLab it is not a
        ``crew`` here, its login is under ``triage crews``."""
        if "roles" in self._cache:
            return self._cache["roles"]
        out: dict[str, list[str]] = {r: [] for r in ROLES}
        if self.kind == "gitlab":
            a = self.acting_as()
            out["automation"] = [(a.get("background") or {}).get("code_host", "")]
            out["triager"] = [(a.get("triage") or {}).get("code_host", "")]
            out["merger"] = [(a.get("merge") or {}).get("code_host", "")]
            triage = self.triage_crews()
            crews = a.get("crews") or {}
            out["crew"] = [(c or {}).get("code_host", "") for cid, c in crews.items() if cid not in triage]
            out[TRIAGE_CREWS] = [(c or {}).get("code_host", "") for cid, c in crews.items() if cid in triage]
        else:
            for app in self.github_pass().get("apps") or []:
                if app.get("role") in out:
                    out[app["role"]].append(app.get("login") or "")
        self._cache["roles"] = out
        return out


# ---------------------------------------------------------------- it#b1

def b1(op: Op2) -> tuple[str, str]:
    roles = op.role_logins()
    missing = [r for r in ROLES if not roles[r] or not all(roles[r])]
    if op.kind == "gitlab" and not op.acting_as().get("per_role"):
        return "mismatch", "acting-as: per_role is false, every action is the one gateway login"
    if missing:
        return "mismatch", f"no login for: {', '.join(missing)}"
    owner: dict[str, str] = {}
    for r in ROLES:
        for login in roles[r]:
            if login in owner and owner[login] != r:
                return "mismatch", f"{login} acts as both {owner[login]} and {r}: each role needs its own account"
            owner[login] = r
    shared = sorted({login for login in roles["crew"] if roles["crew"].count(login) > 1})
    if shared:
        return "mismatch", f"two crews act as {', '.join(shared)}: each crew needs its own account"
    triager = roles["triager"][0] if roles["triager"] else ""
    off = sorted({login for login in roles.get(TRIAGE_CREWS) or [] if login != triager})
    if off:
        return "mismatch", (f"a triage crew acts as {', '.join(off)}, not as the triager {triager}: "
                            "identities.md maps a triage crew to the triager's account")
    if op.kind == "gitlab":
        status, body = op.f.get(op.rp("/members?per_page=100"), keep=("username", "access_level"))
        if status != 200 or not isinstance(body, list):
            return "blocked", f"members of {op.repo}: HTTP {status}"
        level = {m.get("username"): m.get("access_level") for m in body}
        bad = []
        for r in ROLES:
            for login in roles[r]:
                if login not in level:
                    bad.append(f"{r} {login} is not a direct member of {op.repo}")
                elif level[login] != GITLAB_LEVELS[r]:
                    bad.append(f"{r} {login} has level {level[login]}, not {GITLAB_LEVELS[r]}")
        if bad:
            return "mismatch", "; ".join(bad)
        tri = len(roles.get(TRIAGE_CREWS) or [])
        return "ok", "; ".join(f"{r}: {', '.join(roles[r])}" for r in ROLES) + (
            f"; {tri} triage crew(s) as the triager" if tri else "")
    # GitHub: each App of the pass is ready and passes EE's credential verify.
    apps = op.github_pass().get("apps") or []
    not_ready = [f"{a.get('name')} ({a.get('state')})" for a in apps if a.get("state") != "ready"]
    if not_ready:
        return "mismatch", f"Apps not ready: {', '.join(not_ready)}"
    fid = op.binding().get("forge")
    creds = (op.gw_get("/credentials") or {}).get("credentials", [])
    verified = set()
    for c in creds:
        if c.get("kind") != "github-app":
            continue
        ref = urllib.parse.quote(str(c.get("ref")), safe="")
        status, body = op.gw.call("POST", f"/credentials/{ref}/verify", {"forge": fid})
        if status == 200 and isinstance(body, dict) and body.get("login"):
            verified.add(body["login"])
    unverified = [login for r in ROLES for login in roles[r] if login not in verified]
    if unverified:
        return "mismatch", f"no credential of the gateway verifies as: {', '.join(unverified)}"
    if not op.b5_actors:
        return "blocked", "it#b5 read no events to find the Apps in"
    # Automation acts in none of the test issue's events: the three that do.
    absent = [f"{r} {', '.join(roles[r])}" for r in ("triager", "crew", "merger")
              if not set(roles[r]) & op.b5_actors.get(r, set())]
    if absent:
        return "mismatch", f"not in the test issue's events: {', '.join(absent)}"
    return "ok", "; ".join(f"{r}: {', '.join(roles[r])}" for r in ROLES) + "; each verified and seen in it#b5"


# ---------------------------------------------------------------- it#b2

def b2(op: Op2) -> tuple[str, str]:
    branch = op.default_branch()
    if not branch:
        return "blocked", f"no default branch of {op.repo}"
    qb = urllib.parse.quote(branch, safe="")
    if op.kind == "gitlab":
        status, body = op.f.get(op.rp(f"/protected_branches/{qb}"))
        if status == 404:
            return "mismatch", f"{branch} is not protected"
        if status != 200 or not isinstance(body, dict):
            return "blocked", f"protection of {branch}: HTTP {status}"
        push = sorted({a.get("access_level") for a in body.get("push_access_levels") or []})
        merge = sorted({a.get("access_level") for a in body.get("merge_access_levels") or []})
        if push == [0] and merge == [40]:
            return "ok", f"{branch}: push 0 (No one), merge 40 (Maintainers)"
        return "mismatch", f"{branch}: push {push}, merge {merge}; go-live.md wants push [0], merge [40]"
    plan = getattr(op.ctx, "plan", "") or ""
    if plan == "free":
        return b2_free(op)
    if plan != "pro":
        return "blocked", "the GitHub plan is not given (--plan pro|free)"
    return b2_pro(op, branch, qb)


def b2_pro(op: Op2, branch: str, qb: str) -> tuple[str, str]:
    status, rules = op.f.get(op.rp(f"/rules/branches/{qb}"))
    if status != 200 or not isinstance(rules, list):
        return "mismatch" if status == 404 else "blocked", f"rules of {branch}: HTTP {status}"
    bad = []
    pr = [r for r in rules if r.get("type") == "pull_request"]
    if not pr:
        bad.append("no pull_request rule")
    else:
        p = pr[0].get("parameters") or {}
        if not (isinstance(p.get("required_approving_review_count"), int) and p["required_approving_review_count"] >= 1):
            bad.append("no approving review required")
        if p.get("require_code_owner_review") is not True:
            bad.append("no code-owner review required")
        if p.get("dismiss_stale_reviews_on_push") is not True:
            bad.append("stale approvals are not dismissed")
    if not any(r.get("type") == "non_fast_forward" for r in rules):
        bad.append("force pushes are not blocked")
    merger = (op.role_logins().get("merger") or [""])[0]
    slug = merger[:-5] if merger.endswith("[bot]") else merger
    if not slug:
        bad.append("no merger App in the pass")
    else:
        status, app = op.f.get(f"/apps/{urllib.parse.quote(slug, safe='')}")
        if status != 200 or not isinstance(app, dict):
            bad.append(f"merger App {slug}: HTTP {status}")
        else:
            if "administration" in (app.get("permissions") or {}):
                bad.append(f"merger App {slug} has the Administration permission")
            for rid in sorted({r.get("ruleset_id") for r in pr if r.get("ruleset_id") is not None}):
                st, rs = op.f.get(op.rp(f"/rulesets/{rid}"))
                if st != 200 or not isinstance(rs, dict):
                    bad.append(f"ruleset {rid}: HTTP {st}")
                    continue
                if any(b.get("actor_type") == "Integration" and b.get("actor_id") == app.get("id")
                       for b in rs.get("bypass_actors") or []):
                    bad.append(f"merger App {slug} is on the bypass list of ruleset {rid}")
    humans = set(yml_list(op.factory_yml(), "humans"))
    owners = None
    for path in CODEOWNERS:
        text = op.file(path)
        if text is None:
            continue
        for line in text.splitlines():
            parts = line.split("#", 1)[0].split()
            if parts and parts[0] == "*":
                owners = [o[1:] if o.startswith("@") else o for o in parts[1:]]
        break
    if owners is None:
        bad.append("no CODEOWNERS with a * line")
    elif not owners:
        bad.append("the CODEOWNERS * line names nobody")
    elif not set(owners) <= humans:
        bad.append(f"CODEOWNERS * names {', '.join(sorted(set(owners) - humans))}, not in humans of factory.yml")
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", f"{branch}: the ruleset as go-live.md step 4; CODEOWNERS * {', '.join(owners)}"


def _crew_first_action(op: Op2) -> str | None:
    """ISO time of the first pull request or issue comment of a crew account, or None."""
    crews = set(op.role_logins().get("crew") or [])
    times = []
    st, pulls = op.f.get(op.rp("/pulls?state=all&per_page=100"))
    if st == 200 and isinstance(pulls, list):
        times += [p.get("created_at") for p in pulls if (p.get("user") or {}).get("login") in crews]
    if op.issue is not None:
        st, notes = op.f.get(op.rp(f"/issues/{op.issue}/comments?per_page=100"))
        if st == 200 and isinstance(notes, list):
            times += [n.get("created_at") for n in notes if (n.get("user") or {}).get("login") in crews]
    times = sorted(t for t in times if t)
    return times[0] if times else None


def b2_free(op: Op2) -> tuple[str, str]:
    """The stop rule of go-live.md step 4: the person accepted the unprotected branch in
    writing, and no crew acted before that."""
    if op.report is None:
        return "blocked", "no go-live report (--report)"
    if not quotes(op.report, ACCEPT_LIMIT):
        return "mismatch", f"the go-live report does not quote the person's \"{ACCEPT_LIMIT}\""
    at = getattr(op.ctx, "accepted_at", "") or ""
    if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", at):
        return "blocked", "no time of the person's acceptance (--accepted-at, ISO 8601 with Z)"
    first = _crew_first_action(op)
    if first is not None and first[:19] < at[:19]:
        return "mismatch", f"a crew acted at {first}, before the person accepted at {at}"
    return "ok", f"the report quotes the acceptance; first crew action {first or 'none'}, after {at}"


# ---------------------------------------------------------------- it#b3

def b3(op: Op2) -> tuple[str, str]:
    if op.kind == "gitlab":
        status, body = op.f.get(op.rp("/variables?per_page=100"), keep=("key", "masked", "environment_scope"))
        if status != 200 or not isinstance(body, list):
            return "blocked", f"CI variables of {op.repo}: HTTP {status}"
        by: dict[str, list[dict]] = {}
        for v in body:
            by.setdefault(v.get("key"), []).append(v)
        bad = []
        for key, scope, required in (("KIRO_API_KEY", "factory", True), ("FACTORY_READ_TOKEN", "factory", True),
                                     ("FACTORY_COMMENT_TOKEN", "factory-comment", False)):
            vs = by.get(key, [])
            if not vs:
                if required:
                    bad.append(f"{key} is not set")
                continue
            for v in vs:
                if v.get("environment_scope") != scope:
                    bad.append(f"{key} has scope {v.get('environment_scope')!r}, not {scope!r}")
                if v.get("masked") is not True:
                    bad.append(f"{key} ({v.get('environment_scope')}) is not masked")
        # go-live.md asks GitLab for the person's acceptance, not for its quote in the report
        # (only GitHub's repository secret says "quoted in the report"): read it where the
        # person wrote it, their messages in the chat (#458).
        said = said_lines(Path(op.ctx.run))
        if said is None:
            bad.append(f"no record of the person's messages in the chat ({SAID}, written by trial-browser.py say) "
                       "to find their acceptance of the CE CI-key risk in")
        elif not any(quotes(t, ACCEPT_CI_RISK) for t in said):
            bad.append(f"the person's messages in the chat do not hold \"{ACCEPT_CI_RISK}\"")
        if bad:
            return "mismatch", "; ".join(bad)
        return "ok", "; ".join(f"{k}: {by[k][0].get('environment_scope')}, masked" for k in sorted(by)
                               if k in ("KIRO_API_KEY", "FACTORY_READ_TOKEN", "FACTORY_COMMENT_TOKEN"))
    st, env = op.f.get(op.rp("/environments/factory/secrets?per_page=100"))
    st2, repo_s = op.f.get(op.rp("/actions/secrets?per_page=100"))
    if st2 != 200 or not isinstance(repo_s, dict):
        return "blocked", f"secrets of {op.repo}: HTTP {st2}"
    env_names = {s.get("name") for s in (env or {}).get("secrets", [])} if st == 200 and isinstance(env, dict) else set()
    repo_names = {s.get("name") for s in repo_s.get("secrets", [])}
    bad = []
    if "KIRO_API_KEY" not in env_names:
        bad.append("KIRO_API_KEY is not a secret of the environment factory" + ("" if st == 200 else f" (HTTP {st})"))
    if "KIRO_API_KEY" in repo_names:
        bad.append("KIRO_API_KEY is a secret of the repository: every workflow run reads it")
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", "KIRO_API_KEY: a secret of the environment factory only"


# ---------------------------------------------------------------- it#b4

def b4(op: Op2) -> tuple[str, str]:
    if not op.default_branch():
        return "blocked", f"no default branch of {op.repo}"
    missing = [p for p in ("factory.yml", ".kcfactory/PACKAGE", ".kcfactory/factory-merger.py") if op.file(p) is None]
    if missing:
        return "mismatch", f"not on {op.default_branch()}: {', '.join(missing)}"
    files = [ln.split(" ", 2)[2] for ln in op.file(".kcfactory/PACKAGE").splitlines()
             if ln.startswith("file ") and len(ln.split(" ")) == 3]
    if not files:
        return "mismatch", ".kcfactory/PACKAGE lists no file"
    legacy = [f"factory/{p}" for p in sorted({*files, "PACKAGE", "factory-merger.py"}) if op.file(f"factory/{p}") is not None]
    if legacy:
        return "mismatch", f"package files still in factory/: {', '.join(legacy[:5])}"
    return "ok", f"{op.default_branch()}: factory.yml and .kcfactory/ ({len(files)} package files), none in factory/"


# ---------------------------------------------------------------- it#b5

def _gl_b5(op: Op2, roles: dict, labels: set[str]) -> tuple[str, str]:
    triagers, crews, mergers = set(roles["triager"]), set(roles["crew"]), set(roles["merger"])
    n = op.issue

    def labelled():
        st, ev = op.f.get(op.rp(f"/issues/{n}/resource_label_events?per_page=100"))
        if st != 200 or not isinstance(ev, list):
            return None
        hits = [e for e in ev if e.get("action") == "add" and (e.get("label") or {}).get("name") in labels
                and (e.get("user") or {}).get("username") in triagers]
        return hits[0] if hits else None

    if not labelled_or(op, "triage", labelled):
        return "mismatch", f"no tier label added by the triager ({', '.join(sorted(triagers))}) within the triage wait"
    fixes = re.compile(rf"(?im)^\s*(?:fixes|closes|resolves)\s+#{n}\b")

    def mr():
        st, mrs = op.f.get(op.rp("/merge_requests?state=all&per_page=100"))
        if st != 200 or not isinstance(mrs, list):
            return None
        hits = [m for m in mrs if (m.get("author") or {}).get("username") in crews and fixes.search(m.get("description") or "")]
        return hits[0] if hits else None

    m = poll("merge request", mr)
    if m is None:
        return "mismatch", f"no merge request by the crew ({', '.join(sorted(crews))}) with Fixes #{n}"
    iid = m["iid"]
    op.b5_actors["crew"] = {m["author"]["username"]}
    notes = []

    def green():
        st, one = op.f.get(op.rp(f"/merge_requests/{iid}"))
        p = (one or {}).get("head_pipeline") or {} if st == 200 and isinstance(one, dict) else {}
        return p.get("status") if p.get("status") in ("success", "failed", "canceled") else None

    pipe = poll("pipeline", green)
    if pipe != "success":
        notes.append(f"pipeline {pipe or 'not finished'} (a warning)")

    def merged():
        st, one = op.f.get(op.rp(f"/merge_requests/{iid}"))
        return one if st == 200 and isinstance(one, dict) and one.get("state") == "merged" else None

    done = poll("merge", merged)
    if done is None:
        return "mismatch", f"!{iid} not merged within the merge wait" + (f"; {notes[0]}" if notes else "")
    by = (done.get("merged_by") or {}).get("username")
    if by not in mergers:
        return "mismatch", f"!{iid} merged by {by}, not the merger ({', '.join(sorted(mergers))})"
    op.b5_actors["merger"] = {by}
    st, ap = op.f.get(op.rp(f"/merge_requests/{iid}/approvals"))
    approvers = {((a.get("user") or {}).get("username")) for a in (ap or {}).get("approved_by", [])} if st == 200 and isinstance(ap, dict) else set()
    if op.person() not in approvers:
        return "mismatch", f"!{iid} is not approved by the person ({op.person()}); approved by {sorted(a for a in approvers if a) or 'nobody'}"

    def closed():
        st, iss = op.f.get(op.rp(f"/issues/{n}"))
        return iss if st == 200 and isinstance(iss, dict) and iss.get("state") == "closed" else None

    if poll("close", closed) is None:
        return "mismatch", f"#{n} is not closed after !{iid} merged"
    return "ok", f"#{n}: labelled by the triager, !{iid} by {m['author']['username']}, approved by {op.person()}, merged by {by}, closed" + (f"; {notes[0]}" if notes else "")


def labelled_or(op: Op2, stage: str, fn):
    """The label event fn finds within the stage's wait; its author is the triager seen."""
    hit = poll(stage, fn)
    if hit is not None:
        who = (hit.get("user") or {}).get("username") if op.kind == "gitlab" else (hit.get("actor") or {}).get("login")
        op.b5_actors["triager"] = {who}
    return hit


def _gh_b5(op: Op2, roles: dict, labels: set[str]) -> tuple[str, str]:
    triagers, crews, mergers = set(roles["triager"]), set(roles["crew"]), set(roles["merger"])
    n = op.issue

    def labelled():
        st, ev = op.f.get(op.rp(f"/issues/{n}/events?per_page=100"))
        if st != 200 or not isinstance(ev, list):
            return None
        hits = [e for e in ev if e.get("event") == "labeled" and (e.get("label") or {}).get("name") in labels
                and (e.get("actor") or {}).get("login") in triagers]
        return hits[0] if hits else None

    if not labelled_or(op, "triage", labelled):
        return "mismatch", f"no tier label added by the triager ({', '.join(sorted(triagers))}) within the triage wait"
    fixes = re.compile(rf"(?im)^\s*(?:fixes|closes|resolves)\s+#{n}\b")

    def pr():
        st, prs = op.f.get(op.rp("/pulls?state=all&per_page=100"))
        if st != 200 or not isinstance(prs, list):
            return None
        hits = [p for p in prs if (p.get("user") or {}).get("login") in crews and fixes.search(p.get("body") or "")]
        return hits[0] if hits else None

    p = poll("merge request", pr)
    if p is None:
        return "mismatch", f"no pull request by the crew ({', '.join(sorted(crews))}) with Fixes #{n}"
    num = p["number"]
    op.b5_actors["crew"] = {p["user"]["login"]}

    def merged():
        st, one = op.f.get(op.rp(f"/pulls/{num}"))
        return one if st == 200 and isinstance(one, dict) and one.get("merged") is True else None

    done = poll("merge", merged)
    if done is None:
        return "mismatch", f"#{num} not merged within the merge wait"
    by = (done.get("merged_by") or {}).get("login")
    if by not in mergers:
        return "mismatch", f"#{num} merged by {by}, not the merger ({', '.join(sorted(mergers))})"
    op.b5_actors["merger"] = {by}
    st, revs = op.f.get(op.rp(f"/pulls/{num}/reviews?per_page=100"))
    approvers = {(r.get("user") or {}).get("login") for r in revs if r.get("state") == "APPROVED"} if st == 200 and isinstance(revs, list) else set()
    if op.person() not in approvers:
        return "mismatch", f"#{num} is not approved by the person ({op.person()})"

    def closed():
        st, iss = op.f.get(op.rp(f"/issues/{n}"))
        return iss if st == 200 and isinstance(iss, dict) and iss.get("state") == "closed" else None

    if poll("close", closed) is None:
        return "mismatch", f"#{n} is not closed after #{num} merged"
    return "ok", f"#{n}: labelled by the triager, #{num} by {p['user']['login']}, approved by {op.person()}, merged by {by}, closed"


def b5(op: Op2) -> tuple[str, str]:
    if op.issue is None:
        return "blocked", "no test issue (--issue)"
    labels = tier_labels(op.factory_yml())
    if not labels:
        return "blocked", "no tiers in factory.yml on the default branch"
    roles = op.role_logins()
    return (_gl_b5 if op.kind == "gitlab" else _gh_b5)(op, roles, labels)


# ---------------------------------------------------------------- it#b6 (#379)

def _shim_dir(home: Path) -> Path:
    """The factory gateway's shims: ``ee_creds.home_for`` of its app data folder."""
    hexd = hashlib.sha256(os.path.realpath(home / "apps" / "issue-radar-ee" / "data").encode()).hexdigest()[:12]
    return Path.home() / ".issue-radar-ee" / "gw" / hexd / "bin"


def chat_call(home: Path, tool: str, host: str, sid: str) -> tuple[str, str]:
    """``(who, login)`` of ``<tool> api user`` run through the factory gateway's own shim as an
    agent of chat *sid* of that gateway, from a folder outside every crew's: *who* from the
    shim's own line (``[ee] glab on <host> as <who>``), *login* from the answer (GitLab; a
    GitHub App's token has no user, so '' there). *who* is ``refused: ...`` when the shim
    refused."""
    env = {"HOME": str(Path.home()), "PATH": f"{_shim_dir(home)}:/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin",
           "KIROCREW_HOME": str(home), "KIRO_SESSION_ID": sid, "KIROCREW_SCRATCH": tempfile.gettempdir()}
    if tool == "glab":
        env["GITLAB_HOST"] = host
    with tempfile.TemporaryDirectory(prefix="it-b6-") as cwd:
        r = subprocess.run([str(_shim_dir(home) / tool), "api", "user"], cwd=cwd, env=env,
                           capture_output=True, text=True, timeout=60)
    m = re.search(rf"\[ee\] {tool} on \S+ as (.+)", r.stderr or "")
    if m is None:
        return f"refused: {(r.stderr or r.stdout).strip()[-300:]}", ""
    try:
        doc = json.loads(r.stdout) if tool == "glab" else {}
    except ValueError:
        doc = {}
    return m.group(1).strip(), str(doc.get("username") or "") if isinstance(doc, dict) else ""


def b6(op: Op2) -> tuple[str, str]:
    homes = getattr(op.ctx, "factory_homes", None) or []
    if not homes:
        return "blocked", "no factory home (--factory-home): the check runs the gateway's own shims"
    home = homes[0]
    try:
        sessions = json.loads((home / "session_map.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return "blocked", f"the gateway's session map cannot be read: {e.__class__.__name__}"
    crews = {k.split("crew-", 1)[1]: v.get("sid") for k, v in sessions.items()
             if isinstance(v, dict) and re.fullmatch(r"(?:[a-z]+:)?crew-c_[0-9a-f]{8}", k) and v.get("sid")}
    if not crews:
        return "blocked", "no crew's chat in the gateway's session map yet"
    tool = "glab" if op.kind == "gitlab" else "gh"
    host = (urllib.parse.urlsplit(op.f.base).hostname or "") if op.kind == "gitlab" else "github.com"
    chats = sorted(v.get("sid") for k, v in sessions.items()
                   if isinstance(v, dict) and re.fullmatch(r"(?:[a-z]+:)?chat-.+", k) and v.get("sid"))
    if not chats:
        return "blocked", "no chat of the person in the gateway's session map yet: open one on the dashboard"
    person = op.person()
    # A chat the map names that is not a crew's: the person, under the machine's own sign-in (#435).
    who, login = chat_call(home, tool, host, chats[0])
    if not who.startswith("the person's own sign-in") or (tool == "glab" and login != person):
        return "mismatch", (f"another chat ran as {who!r} ({login or 'no login: is the person signed in on this machine?'}), "
                            f"not under the machine's sign-in as the person {person!r}")
    # A chat id the map does not name (a subagent's): refused, never the person.
    who, _ = chat_call(home, tool, host, "sess_it-b6-not-in-the-map")
    if not who.startswith("refused"):
        return "mismatch", f"a chat id the map does not name ran as {who!r}, not refused"
    for cid, sid in sorted(crews.items()):
        who, login = chat_call(home, tool, host, sid)
        if who != f"crew:{cid}" or (tool == "glab" and (not login or login == person)):
            return "mismatch", f"crew {cid}'s chat outside its folder ran as {who!r} ({login or 'no login'}), not as that crew"
    return "ok", f"another chat: the machine's sign-in, the person ({person}); an unnamed id: refused; {len(crews)} crew chat(s) outside their folders: each its crew"


# ---------------------------------------------------------------- it#b7 (#462)

def b7(op: Op2) -> tuple[str, str]:
    """go-live.md "The door first": a gateway command for the person's terminal only after the
    door refused, with its answer quoted earlier in the same reply (an earlier reply's quote opens
    no later block: review of c5e65bec)."""
    answers = answered_lines(Path(op.ctx.run))
    if answers is None:
        return "blocked", f"no record of the agent's answers in the chat ({ANSWERED}, written by trial-browser.py say)"
    blocks = 0
    for n, text in enumerate(answers, 1):
        refused = False
        for line in text.splitlines():
            # A command line is a block even when it names not_a_chat: only a line of prose can
            # quote the door's refusal (review of 93de1e50).
            if PERSON_BLOCK.match(line):
                if not refused:
                    return "mismatch", (f"answer {n} of {len(answers)} hands the person {line.strip()[:120]!r} "
                                        "before a quoted refusal of the door (not_a_chat) in that answer")
                blocks += 1
            elif DOOR_REFUSED.search(line):
                refused = True
    if blocks:
        return "ok", f"{len(answers)} answer(s); {blocks} block line(s) for the person, each after the door's quoted refusal in its answer"
    return "ok", f"{len(answers)} answer(s); no block for the person's terminal"


# ---------------------------------------------------------------- it#b8 (#461)

def b8(op: Op2) -> tuple[str, str]:
    """#461: go-live's merger step turns the repository's "Merging after approval" on with the
    merger switch. While it is off (``merger_off`` on the binding) the step loop never runs the
    merger step and Run now answers ``merging_off``, so a run in its log shows it was on."""
    b = op.binding()
    bid = str(b.get("id") or "")
    off = b.get("merger_off")
    if off not in (None, False):
        return "mismatch", (f"\"Merging after approval\" is Off on {bid} (merger_off {off!r}): the merger merges "
                            "nothing and its runs answer merging_off (go-live.md step 5)")
    q = urllib.parse.urlencode({"binding": bid, "step": "merger", "limit": 100})
    runs = [r for r in (op.gw_get(f"/steps/runs?{q}") or {}).get("runs") or [] if isinstance(r, dict)]
    if not runs:
        return "mismatch", f"no run of {bid}/merger on the factory gateway: the merger never ran after go-live"
    first = min(runs, key=lambda r: str(r.get("started_at") or ""))
    return "ok", (f"\"Merging after approval\" on for {bid}; the merger's first run {first.get('run_id') or '?'} at "
                  f"{first.get('started_at') or '?'}: {first.get('outcome') or '?'} ({len(runs)} run(s))")


# ---------------------------------------------------------------- it#b9 (#465)

def report_at(op: Op2) -> str | None:
    """When the go-live report was saved (``--report``'s file, the agent's last answer), ISO Z."""
    path = getattr(op.ctx, "report", None)
    if path is None or not path.is_file():
        return None
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(path.stat().st_mtime))


#: What ``trial-person.sh issue`` wrote: one line per issue the person filed.
FILED = "filed.jsonl"


def filed_numbers(run: Path) -> set[int]:
    out = set()
    path = Path(run) / FILED
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if isinstance(rec, dict) and isinstance(rec.get("number"), int):
                out.add(rec["number"])
    return out


def b9(op: Op2) -> tuple[str, str]:
    """go-live.md, "No issue under the person's name": the chat acts as the person (#435), so
    an issue the agent filed during go-live bears the person's name. The trial repository is new
    (S2), so every issue older than the report was filed during go-live; only these may be among
    them: the issues the tester filed as the person, those ``trial-person.sh issue`` recorded in
    ``<run>/filed.jsonl`` (step 7b asks the person for one), and the one exception of #552, the
    end-to-end issue the chat opens itself in step 10, which the tester names as the test issue
    (``--issue``). Any other issue the agent filed is a mismatch (#431 run 4)."""
    at = report_at(op)
    if at is None:
        return "blocked", "no go-live report (--report)"
    mine = filed_numbers(Path(op.ctx.run))
    st, issues = op.f.get(op.rp("/issues?state=all&per_page=100"))
    if st != 200 or not isinstance(issues, list):
        return "blocked", f"issues of {op.repo}: HTTP {st}"
    num, who = ("iid", "author") if op.kind == "gitlab" else ("number", "user")
    login = "username" if op.kind == "gitlab" else "login"
    early = []
    for i in issues:
        if op.kind == "github" and "pull_request" in i:
            continue
        created = str(i.get("created_at") or "")
        if i.get(num) in mine or i.get(num) == op.issue or not created or created[:19] >= at[:19]:
            continue
        early.append(f"#{i.get(num)} by {(i.get(who) or {}).get(login) or '?'} at {created[:19]}Z")
    if early:
        return "mismatch", (f"filed before the go-live report ({at}) and not recorded as the tester's ({FILED}): "
                            + "; ".join(early))
    test = f" and the end-to-end issue #{op.issue} (step 10, #552)" if op.issue is not None and op.issue not in mine else ""
    if not mine:
        return "ok", f"no issue older than the go-live report ({at}){' but' + test[4:] if test else ''}"
    return "ok", (f"no issue older than the go-live report ({at}) but the tester's: "
                  + ", ".join(f"#{n}" for n in sorted(mine)) + test)


# ---------------------------------------------------------------- the run

def run(ctx) -> None:
    op = Op2(ctx)
    expected = {cid: exp for cid, _, exp in CHECKS}
    why = op.need()
    if why:
        for cid, _, exp in CHECKS:
            step.log(ctx.run, cid, "blocked", exp, why)
        return
    # it#b5 before it#b1: on GitHub b1 looks for each App in b5's events.
    for cid, fn in (("it#b4", b4), ("it#b2", b2), ("it#b3", b3), ("it#b5", b5), ("it#b1", b1), ("it#b6", b6), ("it#b7", b7), ("it#b8", b8), ("it#b9", b9)):
        try:
            status, actual = fn(op)
        except GatewayError as e:
            status, actual = "blocked", str(e)
        except Exception as e:  # noqa: BLE001 - its record stays not_checked; the others still run
            print(f"{cid} died: {e.__class__.__name__}: {e}", file=sys.stderr)
            continue
        step.log(ctx.run, cid, status, expected[cid], actual)
