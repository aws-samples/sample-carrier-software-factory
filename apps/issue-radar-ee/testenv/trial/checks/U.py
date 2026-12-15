"""The checks of the update from the notice (``docs/designs/release-and-update.md``, "Step 5. The
trial's check"; sections 6 to 9), ids it#u1 to it#u6.

Factory gateway 1 runs the release before, and reads the rehearsal channel through the setting
``release_channel``. The person updates it twice from the notice: first to a bundle broken on
purpose (``break-bundle.py``), served from a channel on this machine (``u-channel.py``), then to the
rehearsal channel's own bundle. Four reads, all with the same options:

    check.sh --take --stage U-start  --factory-home <home> --factory-port <port>
        with the setting applied, before "Check now": <run>/U-start.json
    check.sh --take --stage U-before --factory-home <home> --factory-port <port>
        after "Check now", with the notice shown and before any "Update": <run>/U-before.json
    check.sh --take --stage U-broken --factory-home <home> --factory-port <port>
        after the broken bundle's update ended: <run>/U-broken.json
    check.sh U --forge gitlab|github --repo <path> --token-file <the person's token>
        --factory-home <home> --factory-port <port>
        after the rehearsal's update and the repository part's merge request

Each take holds the notice (``GET /release/notice``), what the package folder says (``TAG``,
``COMMIT``), the sha256 of ``factory.state.json``, whether the request file and the updates folder
exist, ``ee-config export`` without secrets and ``ee-config gateway`` (the gateway's own
``ee-config``, run with its own core first on PATH) and the core's kirocrew version. Standard
library only.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import urllib.parse
from pathlib import Path

import B
import step

CHECKS = [
    ("it#u1", "the notice appears",
     "U-before.json: the notice is offered, for a rehearsal version newer than the installed TAG, read from "
     "release_channel, for the core this gateway runs, with a sha256 and the note's \"What changed\""),
    ("it#u2", "nothing changed before the yes",
     "U-start.json and U-before.json: TAG, COMMIT, factory.state.json, ee-config export and the switches "
     "equal; no request file and no updates folder in either"),
    ("it#u3", "after the yes the new TAG runs",
     "data/package/TAG is the notice's version; factory.state.json result ok, previous_commit the one "
     "before; the request file done with ok; the notice says ok; /api/health answers"),
    ("it#u4", "the core did not change", "the kirocrew version in <home>-core, at U-start and now"),
    ("it#u5", "the repository's merge request exists and is a draft",
     "one merge request from a branch factory/upgrade-* opened after the update's request, opened as a "
     "draft (a draft now, or marked ready later)"),
    ("it#u6", "after a broken bundle the previous release runs and the notice names the step",
     "U-broken.json: the notice's update failed at a step of operation B for the version offered; TAG and "
     "COMMIT as before; factory.state.json names that step with the gateway running; /api/health answered"),
]

STAGES = ("U-start", "U-before", "U-broken")
FILES = {s: f"{s}.json" for s in STAGES}
REQUEST_FILE = "release-update.json"
UPDATES_DIR = "updates"
#: Section 9, item 5: the steps of operation B after which the previous release runs again.
FAILED_STEPS = ("stop", "core", "install", "tools", "start", "verify")
#: The branch the repository part opens its merge request from (``upgrade.md``, "The repository").
BRANCH_PREFIX = "factory/upgrade-"


class Update(B.Upgrade):
    """Operation B's reads of the factory gateway, with the gateway's own ``ee-config``."""

    def __init__(self, ctx):
        super().__init__(ctx)
        if self.home is not None:
            self.ee_dir = str(self.home / "apps" / B.APP)

    def need(self) -> str | None:
        if self.gw is None:
            return "needs --factory-home and --factory-port once each (factory gateway 1)"
        if not (Path(self.ee_dir) / "bin" / "ee-config").is_file():
            return f"no bin/ee-config in {self.ee_dir}: the factory gateway's app is not installed"
        return None

    def package(self, name: str) -> str:
        p = self.gw.data / "package" / name
        return p.read_text(encoding="utf-8").strip() if p.is_file() else ""

    def state_sha(self) -> str | None:
        p = self.home / "factory.state.json"
        return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None

    def request(self) -> dict | None:
        try:
            doc = json.loads((self.home / REQUEST_FILE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return doc if isinstance(doc, dict) else None

    def notice(self) -> dict:
        status, body = self.gw.api("/release/notice")
        if status != 200 or not isinstance(body, dict):
            raise RuntimeError(f"GET /release/notice answered HTTP {status}")
        return body

    def snapshot(self) -> dict:
        return {"notice": self.notice(), "tag": self.package("TAG"), "commit": self.package("COMMIT"),
                "state_sha": self.state_sha(), "state": self.state(), "request": (self.home / REQUEST_FILE).exists(),
                "updates": (self.home / UPDATES_DIR).exists(), "export": self.export(),
                "gateway": self.gateway_lines(), "core": self.core_version(), "health": self.health()}


def take(ctx, stage: str) -> Path:
    """``check.sh --take --stage U-start|U-before|U-broken``: what the checks compare with, in <run>."""
    if stage not in STAGES:
        raise SystemExit(f"check.sh: --stage is one of {', '.join(STAGES)} (the update from the notice)")
    u = Update(ctx)
    why = u.need()
    if why:
        raise SystemExit(f"check.sh --take --stage {stage}: {why}")
    dest = Path(ctx.run) / FILES[stage]
    dest.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    dest.write_text(json.dumps(u.snapshot(), indent=1, sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(dest, 0o600)
    return dest


# ---------------------------------------------------------------- the checks

def _blocked(name: str) -> tuple[str, str]:
    stage = name.removesuffix(".json")
    return "blocked", f"no {name}: check.sh --take --stage {stage} was not run"


def u1(before: dict | None) -> tuple[str, str]:
    if before is None:
        return _blocked(FILES["U-before"])
    n = before.get("notice") or {}
    bad = []
    if n.get("state") != "offered":
        bad.append(f"the notice is {n.get('state')!r}, not 'offered'" + (f" ({n['error']})" if n.get("error") else ""))
    if n.get("from") != "release_channel":
        bad.append(f"the channel came from {n.get('from')!r}, not the setting release_channel")
    if not n.get("rehearsal"):
        bad.append(f"{n.get('version')} is not a rehearsal version")
    if not n.get("version") or n.get("installed") != before.get("tag") or n.get("version") == before.get("tag"):
        bad.append(f"the version offered is {n.get('version')!r} over {n.get('installed')!r}; TAG is {before.get('tag')!r}")
    if not n.get("kirocrew") or n.get("kirocrew") != n.get("core"):
        bad.append(f"built for Kiro Crew {n.get('kirocrew')!r}, this gateway runs {n.get('core')!r}")
    if not n.get("sha256"):
        bad.append("no sha256")
    if not n.get("changed"):
        bad.append(f"no \"What changed\" ({n.get('note_error') or 'empty'})")
    if (n.get("update") or {}).get("kind"):
        bad.append(f"an update was already asked for ({n['update']['kind']})")
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", f"rehearsal {n['version']} offered over {n['installed']}, Kiro Crew {n['core']}, sha256 {n['sha256'][:12]}"


def u2(start: dict | None, before: dict | None) -> tuple[str, str]:
    if start is None:
        return _blocked(FILES["U-start"])
    if before is None:
        return _blocked(FILES["U-before"])
    bad = []
    for key, what in (("tag", "TAG"), ("commit", "COMMIT"), ("state_sha", "factory.state.json"),
                      ("export", "ee-config export"), ("gateway", "ee-config gateway")):
        if start.get(key) != before.get(key):
            bad.append(f"{what} changed before the yes")
    for doc, stage in ((start, "U-start"), (before, "U-before")):
        if doc.get("request"):
            bad.append(f"a request file {REQUEST_FILE} at {stage}")
        if doc.get("updates"):
            bad.append(f"an {UPDATES_DIR}/ folder at {stage}")
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", f"TAG {before.get('tag')}, COMMIT {str(before.get('commit'))[:12]}, the state file, the export and the switches as before; no request"


def u3(u: Update, before: dict | None) -> tuple[str, str]:
    if before is None:
        return _blocked(FILES["U-before"])
    version = (before.get("notice") or {}).get("version")
    tag, st, req = u.package("TAG"), u.state() or {}, u.request() or {}
    bad = []
    if tag != version:
        bad.append(f"TAG is {tag or 'missing'}, not {version}")
    if st.get("result") != "ok":
        bad.append(f"factory.state.json result is {st.get('result')!r}, not 'ok'")
    if st.get("previous_commit") != before.get("commit"):
        bad.append(f"previous_commit is {str(st.get('previous_commit'))[:12]}, not {str(before.get('commit'))[:12]}")
    if req.get("to") != version or req.get("state") != "done" or req.get("result") != "ok":
        bad.append(f"the request file is {req.get('state')!r} with {req.get('result')!r} for {req.get('to')!r}")
    kind = ((u.notice().get("update")) or {}).get("kind")
    if kind != "ok":
        bad.append(f"the notice's update is {kind!r}, not 'ok'")
    if not u.health():
        bad.append("/api/health does not answer")
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", f"TAG {tag}, result ok after {before['commit'][:12]}, the notice says ok, /api/health answers"


def u4(u: Update, start: dict | None) -> tuple[str, str]:
    if start is None:
        return _blocked(FILES["U-start"])
    now, then = u.core_version(), start.get("core") or ""
    if not now or not then:
        return "blocked", f"no kirocrew version in {u.gw.core} (at U-start {then or '?'}, now {now or '?'})"
    if now != then:
        return "mismatch", f"kirocrew {then} at U-start, {now} now"
    return "ok", f"kirocrew {now} at U-start and now"


def _was_draft_gitlab(f, enc: str, mr: dict) -> bool:
    if mr.get("draft") or mr.get("work_in_progress"):
        return True
    status, notes = f.get(f"/projects/{enc}/merge_requests/{mr['iid']}/notes?per_page=100&sort=asc", keep=("body", "system"))
    return status == 200 and isinstance(notes, list) and any(
        n.get("system") and "marked this merge request as **ready**" in str(n.get("body")) for n in notes)


def _was_draft_github(f, repo: str, pr: dict) -> bool:
    if pr.get("draft"):
        return True
    status, events = f.get(f"/repos/{repo}/issues/{pr['number']}/events?per_page=100", keep=("event",))
    return status == 200 and isinstance(events, list) and any(e.get("event") == "ready_for_review" for e in events)


def u5(ctx, u: Update) -> tuple[str, str]:
    f = ctx.forges.get(ctx.forge_kind)
    if f is None or not ctx.repo:
        return "blocked", "needs --forge, --repo and --token-file (the person's token)"
    if not f.signed_in():
        return "blocked", "the person's token does not read the forge (--token-file)"
    since = (u.request() or {}).get("requested_at") or ""
    if not since:
        return "blocked", f"no {REQUEST_FILE} with requested_at in the factory home"
    if ctx.forge_kind == "gitlab":
        enc = urllib.parse.quote(ctx.repo, safe="")
        status, mrs = f.get(f"/projects/{enc}/merge_requests?state=all&per_page=100",
                            keep=("iid", "draft", "work_in_progress", "source_branch", "created_at", "state", "web_url"))
        branch, num, sigil = "source_branch", "iid", "!"
    else:
        status, raw = f.get(f"/repos/{ctx.repo}/pulls?state=all&per_page=100",
                            keep=("number", "draft", "head", "created_at", "state", "html_url"))
        mrs = [{**p, "source_branch": ((p.get("head") or {}).get("ref") if isinstance(p.get("head"), dict) else None)}
               for p in raw] if isinstance(raw, list) else raw
        branch, num, sigil = "source_branch", "number", "#"
    if status != 200 or not isinstance(mrs, list):
        return "blocked", f"the merge requests of {ctx.repo} answered HTTP {status}"
    found = [m for m in mrs if str(m.get(branch) or "").startswith(BRANCH_PREFIX) and str(m.get("created_at") or "") >= since]
    if len(found) != 1:
        names = ", ".join(f"{sigil}{m.get(num)} ({m.get(branch)})" for m in found) or "none"
        return "mismatch", f"{len(found)} merge requests from {BRANCH_PREFIX}* opened after {since}: {names}"
    mr = found[0]
    draft = _was_draft_gitlab(f, enc, mr) if ctx.forge_kind == "gitlab" else _was_draft_github(f, ctx.repo, mr)
    if not draft:
        return "mismatch", f"{sigil}{mr[num]} from {mr[branch]} was not opened as a draft"
    return "ok", f"{sigil}{mr[num]} from {mr[branch]}, opened as a draft ({'a draft now' if mr.get('draft') else 'marked ready later'})"


def u6(before: dict | None, broken: dict | None) -> tuple[str, str]:
    if before is None:
        return _blocked(FILES["U-before"])
    if broken is None:
        return _blocked(FILES["U-broken"])
    n = broken.get("notice") or {}
    up = n.get("update") or {}
    st = broken.get("state") or {}
    bad = []
    if up.get("kind") != "failed" or up.get("step") not in FAILED_STEPS:
        bad.append(f"the notice's update is {up.get('kind')!r} at step {up.get('step')!r}, not failed at one of "
                   f"{', '.join(FAILED_STEPS)}")
    if up.get("to") != (before.get("notice") or {}).get("version"):
        bad.append(f"the update was for {up.get('to')!r}, not {(before.get('notice') or {}).get('version')!r}")
    if broken.get("tag") != before.get("tag") or broken.get("commit") != before.get("commit"):
        bad.append(f"TAG {broken.get('tag')!r} and COMMIT {str(broken.get('commit'))[:12]}, before "
                   f"{before.get('tag')!r} and {str(before.get('commit'))[:12]}")
    if st.get("result") != up.get("step") or st.get("gateway") != "running":
        bad.append(f"factory.state.json result {st.get('result')!r} with the gateway {st.get('gateway')!r}")
    if not broken.get("health"):
        bad.append("/api/health did not answer")
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", f"failed at step {up['step']}, {before['tag']} ({before['commit'][:12]}) runs again, /api/health answered"


# ---------------------------------------------------------------- the run

def run(ctx) -> None:
    u = Update(ctx)
    expected = {cid: exp for cid, _, exp in CHECKS}
    why = u.need()
    saved = {s: (u.saved(FILES[s]) if not why else None) for s in STAGES}
    start, before, broken = saved["U-start"], saved["U-before"], saved["U-broken"]
    fns = (("it#u1", lambda: u1(before)), ("it#u2", lambda: u2(start, before)), ("it#u3", lambda: u3(u, before)),
           ("it#u4", lambda: u4(u, start)), ("it#u5", lambda: u5(ctx, u)), ("it#u6", lambda: u6(before, broken)))
    for cid, fn in fns:
        if why:
            step.log(ctx.run, cid, "blocked", expected[cid], why)
            continue
        try:
            status, actual = fn()
        except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as e:
            status, actual = "blocked", str(e)
        step.log(ctx.run, cid, status, expected[cid], actual)
