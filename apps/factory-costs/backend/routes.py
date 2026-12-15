"""In-gateway routes for the Factory Costs page (backend.hooks.routes).

GET  /api/apps/factory-costs/summary?days=1&tz=Europe/Berlin   all panels (metrics.build)
                                       &day=YYYY-MM-DD cuts every panel to one local day of the window
                                       &repo=<binding> cuts it to one repository of the radar (#319)
GET  /api/apps/factory-costs/attempts?issue=N  raw attempt rows for one issue ("" = unattributed);
                                       &unmetered=1 those without a cost, &outcome=<name> one outcome,
                                       &repo=<binding> as above (#608: needed only when the number is
                                       in several repositories); &page=N, 500 rows a page: page 1 the newest
                                       500, each page oldest first
GET  /api/apps/factory-costs/settings          current settings
PUT  /api/apps/factory-costs/settings          {usd_per_credit, budget_usd}
POST /api/apps/factory-costs/refresh           the background read starts its next round now (#569)

#319: Factory Costs has no connection of its own. The repositories it reads are those the
radar (Issue Radar EE) serves on this gateway, each read the way the radar reads it: its code
host entry, its sign-in proxy and its read account, whose token the radar's own credential
broker gives for one collection (radar.py). Nothing is written except the app's own settings,
which keep only what is about money. Settings of an older release (``forge``, ``forge_url``,
``forge_project``, ``forge_token_file``, the ``gitlab_*`` keys, ``data/forge.json``) are
ignored, the token file is not read, and GET /settings says ``old_connection`` once they exist.

With one repository the page is as before. With several, the totals cover all of them, each
task carries its repository (``repo``, the radar's binding id) and ``?repo=`` cuts the page to
one; a repository the radar cannot read carries the radar's reason (``coverage.repos``).

#569: the gateway reads the code hosts in the background (reader.py, started by the app's
``on_startup`` hook); a request of the page never starts a read and never waits for one. It
answers from the last read that ended, with the time it ended, and until the first read of a
repository has ended, with a first-read notice and how far it got.
"""

from __future__ import annotations

import asyncio
import json
import math
import re
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from aiohttp import web

from kiro_crew.apps.route_registry import AppRoute

from . import collect, forge, metrics, names, radar, reader

DEFAULTS: dict[str, Any] = {
    "usd_per_credit": collect.USD_PER_CREDIT_DEFAULT,
    "budget_usd": 0.0,
}
#: #548: the bot accounts typed in Settings by an older release: ignored, the radar names them per
#: repository; Settings say so once (``old_bot_users``).
OLD_BOT_USERS = "bot_users"
#: The connection of an older release: ignored, and named once in Settings (#319).
OLD_CONNECTION = ("forge", "forge_url", "forge_project", "forge_token_file",
                  "gitlab_url", "gitlab_project", "gitlab_token_file")
MAX_RUNS = 500  # rows of one /attempts answer: the newest
FETCH_DAYS = 30
_MAX_FIELD = 512
_REPO = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")


# Provisioned defaults of an older release (data/forge.json, data/gitlab.json): only their
# money fields are read now; a connection in them is ignored (#319).
DATA = Path(__file__).resolve().parent.parent / "data"
PROVISIONED = DATA / "forge.json"
PROVISIONED_LEGACY = DATA / "gitlab.json"


def _load(raw: Any) -> dict[str, Any]:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return {}
    return dict(raw) if isinstance(raw, dict) else {}


def _file(path: Path) -> dict[str, Any]:
    try:
        return _load(path.read_text(encoding="utf-8"))
    except OSError:
        return {}


def _layers(ctx) -> list[dict[str, Any]]:
    saved = _load(ctx.storage.get("settings") if ctx is not None and ctx.storage else None)
    return [_file(PROVISIONED_LEGACY), _file(PROVISIONED), saved]


def _settings(ctx) -> dict[str, Any]:
    out = dict(DEFAULTS)
    for layer in _layers(ctx):
        for k, default in DEFAULTS.items():
            if k not in layer or layer[k] in (None, ""):
                continue
            v = layer[k]
            if isinstance(default, float):
                v = _rate(v, 1e6)
                if v is not None:
                    out[k] = v
            elif isinstance(v, str):
                out[k] = v[:_MAX_FIELD]
    return out


def _old_connection(ctx) -> bool:
    return any(layer.get(k) not in (None, "") for layer in _layers(ctx) for k in OLD_CONNECTION)


def _old_bot_users(ctx) -> bool:
    return any(layer.get(OLD_BOT_USERS) not in (None, "") for layer in _layers(ctx))


def _flags(ctx) -> dict[str, bool]:
    return {"old_connection": _old_connection(ctx), "old_bot_users": _old_bot_users(ctx)}


def _rate(raw: Any, hi: float) -> float | None:
    """A finite number in [0, hi), else None."""
    if isinstance(raw, bool):
        return None
    try:
        v = float(raw)
    except (TypeError, ValueError, OverflowError):
        return None
    return v if math.isfinite(v) and 0 <= v < hi else None



# ---------------------------------------------------------------- the radar's repositories


def _radar_unread(repo: radar.Repo) -> dict[str, Any]:
    """A repository the radar cannot read, with its reason and (#517) where it is put right."""
    return forge.unread(repo.reason, "radar", **({"fix": repo.fix} if repo.fix else {}))


def _fetch(repo: radar.Repo, days: int, bots: frozenset[str]) -> dict[str, Any]:  # noqa: ARG001 - #569
    """One repository's code host data, from the background read (reader.py, #569). Before its
    first read ended: a first-read result, ``unread`` with cause ``first_read`` and the counts
    of how far it got, so the page shows the notice and no number that needs the code host."""
    if repo.reason:
        return _radar_unread(repo)
    res = reader.result(repo)
    if res is not None:
        read_days = int(res.get("read_days") or days)
        if read_days < days and not res.get("unread"):
            # A wider window than the last read: its numbers are partial until a wider read ends.
            wider = f"the last read covers {read_days} days; a read of {days} days is on its way"
            res = {**res, "error": f"{res['error']}; {wider}" if res.get("error") else wider}
        return res
    got = reader.progress(repo)
    note = {"repo": repo.project or repo.binding, **got}
    return forge.unread(f"first read of {repo.project or repo.binding}", "first_read", first_read=[note])


def _crew_repo(repos: list[radar.Repo]) -> dict[str, str]:
    return {c: r.binding for r in repos for c in r.crews}


def _repo_of_slot(slot: str, crews: dict[str, str]) -> str | None:
    return crews.get(metrics._crew_id(slot or "")) if (slot or "").startswith("crew") else None


def _repo_of_chat(key: str, chats: dict[str, str]) -> str | None:
    """#547: the repository of a design chat, by its session key (with or without the
    surface's prefix, ``web:chat-1``)."""
    key = key or ""
    return (chats.get(key) or chats.get(key.split(":", 1)[-1])) if key else None


def _tag_local(local: dict[str, Any], repos: list[radar.Repo], *, cut: bool = True) -> dict[str, Any]:
    """The local runs, radar rows and messages, each with its repository and how it got it
    (``via``):

    - ``crew`` (#319): a crew's own slot, or for a subagent the crew slot that started it
      (``session``);
    - ``design`` (#547): a design chat of the repository, by the radar's design records;
    - ``setup`` (#547): a chat that named the repository in its session ledger
      (``artifacts.repo``, the row's ``bound``), from that record on. Only a binding the radar
      serves counts.

    A row of none of them carries no repository; with several repositories its issue number
    could be any of theirs, so it counts as no issue's (*cut*; with one repository nothing is
    cut, and the tags only say which chats were the repository's upkeep)."""
    crews = _crew_repo(repos)
    chats = {s: r.binding for r in repos for s in r.sessions}
    known = {r.binding for r in repos}
    for part in ("attempts", "radar", "human_messages"):
        for row in local.get(part, []):
            repo = _repo_of_slot(row.get("slot", ""), crews) or _repo_of_slot(row.get("session", ""), crews)
            via = "crew" if repo else ""
            if repo is None:
                repo = _repo_of_chat(row.get("slot", ""), chats) or _repo_of_chat(row.get("session", ""), chats)
                via = "design" if repo else ""
            if repo is None and row.get("bound") in known:
                repo, via = row["bound"], "setup"
            row["repo"], row["via"] = repo, via
            if cut and row["repo"] is None:
                # With several repositories a bare number could be any of theirs, so a row of
                # no repository is no issue's. #606 (review of !657): the same holds for an idle
                # poll's held issue -- left scoped, two unmapped polls of the same number in two
                # repositories would share one ambiguous polling-only row.
                if row.get("issue") is not None:
                    row["issue"] = None
                    if "mr" in row:
                        row["mr"] = None
                if row.get("polling_issue") is not None:
                    row["polling_issue"] = None
    return local


def _merge(results: list[tuple[radar.Repo, dict[str, Any] | None]]) -> dict[str, Any] | None:
    """The code host data of several repositories as one, keyed per repository (metrics.key_of)."""
    issues: dict[str, Any] = {}
    mrs: dict[str, Any] = {}
    attempts: list[dict[str, Any]] = []
    errors, unread = [], []
    first: list[dict[str, Any]] = []
    for repo, res in results:
        res = res or forge.unread("not read", "other")
        b = repo.binding
        for k, v in res.get("issues", {}).items():
            issues[metrics.key_of(k, b)] = {**v, "repo": b}
        for k, m in res.get("mrs", {}).items():
            mrs[metrics.key_of(k, b)] = {**m, "repo": b}
        attempts += [{**a, "repo": b} for a in res.get("attempts", [])]
        if res.get("unread"):
            unread.append(b)
        if res.get("first_read"):
            first += list(res["first_read"])  # #569: a notice, never an error
        elif res.get("error"):
            errors.append(f"{repo.project or b}: {res['error']}")
    kinds = {r.kind for r, _ in results}
    every = bool(results) and len(unread) == len(results)
    # How far back merge requests were read: the oldest of the repositories that say so (#322).
    reaches = [res.get("mrs_reach") for _, res in results if res and res.get("mrs_reach") is not None]
    reviews = [res.get("review") for _, res in results if res and res.get("review")]
    review = None
    if reviews:
        # #607: the review runs of every repository, added up; per day too (metrics.review_badge).
        review = {k: sum(float(r.get(k) or 0) if k == "credits" else int(r.get(k) or 0) for r in reviews)
                  for k in ("runs", "jobs", "no_cost", "credits", "short", "not_started")}
        days: dict[str, list[int]] = {}
        for r in reviews:
            for d, v in (r.get("days") or {}).items():
                if isinstance(v, list) and len(v) == 2:
                    days.setdefault(str(d), [0, 0])
                    days[str(d)][0] += int(v[0] or 0)
                    days[str(d)][1] += int(v[1] or 0)
        review["days"] = days
    # #569: a first read is the cause only when it is every unread repository's; a failure of
    # another one comes first, so the page names it.
    causes = sorted((res.get("cause") for _, res in results if res and res.get("unread")),
                    key=lambda c: c == "first_read")
    read_ats = [res["read_at"] for _, res in results if res and isinstance(res.get("read_at"), (int, float))]
    # #517: one place to put it right, when every repository is unread for the same one.
    fixes = {str(res.get("fix") or "") for _, res in results if res and res.get("unread")}
    return {"issues": issues, "mrs": mrs, "attempts": attempts, "error": "; ".join(errors), "unread": every,
            "cause": (causes[0] or "other") if every and causes else "", "unread_repos": unread,
            **({"fix": fixes.pop()} if every and len(fixes) == 1 and "" not in fixes else {}),
            "forge": kinds.pop() if len(kinds) == 1 else "mixed",
            # Every newer merge request of every repository was read back to the latest reach.
            "mrs_reach": max(reaches) if reaches else None, "review": review,
            # #569: the repositories whose first read has not ended, and when the oldest read ended.
            "first_read": first, "read_at": min(read_ats) if read_ats else None}


def _repos_coverage(results: list[tuple[radar.Repo, dict[str, Any] | None]]) -> list[dict[str, Any]]:
    return [{"binding": r.binding, "project": r.project, "kind": r.kind,
             "unread": bool((res or {}).get("unread")),
             "error": "" if (res or {}).get("first_read") else str((res or {}).get("error") or ""),
             "fix": str((res or {}).get("fix") or ""),
             # #569: its first read has not ended: the page shows the notice, not a failure.
             "first_read": bool((res or {}).get("first_read"))}
            for r, res in results]


def _gather(cfg: dict[str, Any], days: int, since: float, until: float | None, want: str | None
            ) -> tuple[dict[str, Any], dict[str, Any] | None, dict[str, Any]]:
    """(the local collection, the code host data, coverage additions) for the window."""
    every, reason = radar.repositories()
    repos = every
    if want:
        picked = [r for r in repos if r.binding == want]
        repos = picked or repos
        want = want if picked else None
    project = repos[0].project if len(repos) == 1 else ""
    local = collect.collect(days=days, project=project)
    fetch_days = max(FETCH_DAYS, days)
    reader.want_days(fetch_days)  # #569: the background read reads that far back from now on
    # #548: each repository's own bots, named by the radar; nothing is typed anywhere.
    results = [(r, forge.window(_fetch(r, fetch_days, frozenset(r.bots)), since, until)) for r in repos]
    # The picker keeps every repository, also on a page cut to one.
    read = {q.binding: x for q, x in results}
    # A repository not read for this cut page shows the radar's own reason, if it has one.
    listed = [(r, read.get(r.binding) or (_radar_unread(r) if r.reason else None))
              for r in every] if want else results
    extra = {"repos": _repos_coverage(listed), "repos_reason": reason, "repo": want or ""}
    if not results:
        return local, None, extra
    if want:
        # One repository of several: its crews' runs and its code host only, as a page of one.
        local = _tag_local(local, every)
        # #608: the page's days start where the gateway's records start, of every repository,
        # so the pages of the repositories add up to All (review of !665).
        local["covered_by"] = {part: local.get(part, []) for part in ("attempts", "radar", "human_messages")}
        for part in ("attempts", "radar", "human_messages"):
            local[part] = [{k: v for k, v in row.items() if k != "repo"}
                           for row in local.get(part, []) if row.get("repo") == want]
        repo, res = results[0]
        return local, {**res, "forge": repo.kind}, extra
    if len(results) == 1:
        # One repository: every run is its own; the tags only mark its upkeep (#547).
        local = _tag_local(local, repos, cut=False)
        for part in ("attempts", "radar", "human_messages"):
            local[part] = [{k: v for k, v in row.items() if k != "repo"} for row in local.get(part, [])]
        repo, res = results[0]
        return local, {**res, "forge": repo.kind}, extra
    return _tag_local(local, repos), _merge(results), extra


def _days(request: web.Request) -> int:
    try:
        return max(1, min(90, int(request.query.get("days", "7"))))
    except ValueError:
        return 7


def _int_param(request: web.Request, name: str, default: int, lo: int, hi: int) -> int:
    try:
        return max(lo, min(hi, int(request.query.get(name, str(default)))))
    except ValueError:
        return default


def _tz(request: web.Request) -> str:
    raw = request.query.get("tz", "")
    return raw if re.fullmatch(r"[A-Za-z0-9_+\-/]{1,64}", raw) else ""


def _repo_param(request: web.Request) -> str | None:
    raw = request.query.get("repo", "")
    return raw if _REPO.match(raw) else None


def _day_param(request: web.Request, days: int, tz: str) -> str | None:
    """?day=YYYY-MM-DD inside the current window, else None (the whole window)."""
    raw = request.query.get("day", "")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        return None
    try:
        start = datetime.fromisoformat(raw).replace(tzinfo=metrics.zone(tz)).timestamp()
    except ValueError:
        return None
    now = time.time()
    return raw if metrics.window_start(days, now, tz) <= start <= now else None


async def summary(request: web.Request, ctx) -> web.Response:
    days = _days(request)
    tz = _tz(request)
    day = _day_param(request, days, tz)
    want = _repo_param(request)
    cfg = _settings(ctx)

    def work() -> dict[str, Any]:
        now = time.time()
        if day:
            start = datetime.fromisoformat(day).replace(tzinfo=metrics.zone(tz))
            since, until = start.timestamp(), min(now, (start + timedelta(days=1)).timestamp())
        else:
            since, until = metrics.window_start(days, now, tz), None
        local, gl, extra = _gather(cfg, days, since, until, want)
        out = metrics.build(local, gl, usd_per_credit=cfg["usd_per_credit"], window_days=days,
                            budget_usd=cfg["budget_usd"], tz=tz, day=day, crew_names=names.crew_names())
        out["coverage"].update(extra)
        return out

    return web.json_response(await asyncio.to_thread(work))


async def attempts(request: web.Request, ctx) -> web.Response:
    days = _days(request)
    # #308: one issue's runs ("" = no issue), the runs that ended before a cost was reported
    # (unmetered=1), or one outcome's (outcome=failed); with none of them, the runs of no issue.
    want = request.query.get("issue")
    want = want[:80] if want is not None else None
    unmetered = request.query.get("unmetered") == "1"
    outcome = (request.query.get("outcome") or "")[:32] or None
    if want is None and not unmetered and not outcome:
        want = ""
    cfg = _settings(ctx)
    tz = _tz(request)
    day = _day_param(request, days, tz)  # as the summary checks it: a day of the window, else the window
    repo = _repo_param(request)

    page = _int_param(request, "page", 1, 1, 10_000)

    def work() -> tuple[int, dict[str, Any]]:
        # #308: the runs behind a row are those the summary counted there: the same bounds
        # (the window, or the picked day; #608: from the first gateway turn) and the same
        # MR-to-issue resolution.
        since, until = metrics.bounds(days, time.time(), tz, day)
        local, gl, _extra = _gather(cfg, days, since, None, repo)
        since = metrics.covered_since(local, since, until, tz, day)
        rows = [dict(a) for a in local["attempts"] if since <= a["end"] <= until]
        rows += [dict(a) for a in (gl or {}).get("attempts", []) if since <= a["end"] <= until]
        metrics.resolve_issues(rows, (gl or {}).get("mrs", {}))
        issue = want
        # #608: a plain number on a page of several repositories ("binding:N" there) names the
        # issue of the one repository that has it; of several, the answer says to add `repo`.
        if issue and issue.isdigit() and not repo:
            keys = {metrics.key_of(n, a.get("repo")) for a in rows
                    for n in (a.get("issues") or [a["issue"]]) + [a.get("polling_issue")]
                    if n is not None and str(n) == issue}
            if len(keys) > 1:
                return 400, {"error": f"issue {issue} is in several repositories: add &repo=<binding>",
                             "code": "repo_needed", "repos": sorted(k.rsplit(":", 1)[0] for k in keys)}
            if keys:
                issue = keys.pop()
        picked = sorted((a for a in rows if metrics.pick_attempt(a, issue=issue, unmetered=unmetered, outcome=outcome)),
                        key=lambda a: a["ts"])
        # #608: MAX_RUNS a page, the newest first page; "total" and "pages" say how many there are,
        # so the page never shows a cut list as all.
        pages = max(1, -(-len(picked) // MAX_RUNS))
        hi = len(picked) - (page - 1) * MAX_RUNS
        return 200, {"attempts": picked[max(0, hi - MAX_RUNS):max(0, hi)], "total": len(picked),
                     "page": page, "pages": pages}

    status, body = await asyncio.to_thread(work)
    return web.json_response(body, status=status)


async def get_settings(request: web.Request, ctx) -> web.Response:
    return web.json_response({**_settings(ctx), **_flags(ctx)})


def _bad(msg: str) -> web.Response:
    return web.json_response({"error": msg}, status=400)


async def _owner_only(request: web.Request, operation: str) -> web.Response | None:
    """#645 (T-055): a changing route refuses a caller that is not the dashboard owner, the same
    shared 403 ``owner_only`` the Issue Radar EE routes return. The three GET routes stay open."""
    from kiro_crew.dashboard.handlers._shared import require_owner_dashboard_request
    return await require_owner_dashboard_request(request, operation)


async def put_settings(request: web.Request, ctx) -> web.Response:
    denied = await _owner_only(request, "factory-costs: save settings")
    if denied is not None:
        return denied
    try:
        body = await request.json()
    except ValueError:
        return _bad("invalid JSON")
    if not isinstance(body, dict):
        return _bad("expected an object")
    cfg = _settings(ctx)
    for k, hi in (("usd_per_credit", 10.0), ("budget_usd", 1e6)):
        if k in body:
            v = _rate(body[k], hi)
            if v is None:
                return _bad(f"{k} must be a number from 0 to {hi:g}")
            cfg[k] = v
    # A connection or bot accounts sent by an older page are ignored: the radar names both (#319, #548).
    ctx.storage.set("settings", cfg)
    return web.json_response({**cfg, **_flags(ctx)})


async def refresh(request: web.Request, ctx) -> web.Response:  # noqa: ARG001
    """``POST /refresh`` (#569): the background read starts its next round now; returns at once.
    Owner-only (#645, T-055)."""
    denied = await _owner_only(request, "factory-costs: refresh")
    if denied is not None:
        return denied
    reader.read_now()
    return web.json_response({"ok": True, "running": reader.running()})


def register_routes(ctx) -> list[AppRoute]:
    return [
        AppRoute("POST", "/refresh", refresh),
        AppRoute("GET", "/summary", summary),
        AppRoute("GET", "/attempts", attempts),
        AppRoute("GET", "/settings", get_settings),
        AppRoute("PUT", "/settings", put_settings),
    ]
