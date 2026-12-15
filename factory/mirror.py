#!/usr/bin/env python3
"""Copy work items from a live repository into its mirror (`skills/kirocrew-factory/onboard.md`, step 3).

An onboarding tool the agent runs from the package checkout. It is not vendored into the
customer repository: configure copies `factory/` without it.

Usage:
  python3 factory/mirror.py [forge options] [--state F] [--workdir D] [--dry-run]
                            [--skip-label L ...] [--label L ...] COMMAND <n>

  issue <n>    the live issue's title, body and comments as a new issue on the mirror
               (--comments fold: in the body, the default; notes: one note each; none)
  mr <n>       the live merge request's head (refs/merge-requests/<n>/head on GitLab,
               refs/pull/<n>/head on GitHub, forks included) pushed to the mirror as branch
               live/mr-<n>, and a merge request into the mirror's default branch
  replay <n>   a closed live issue fixed by one merged merge request: its merge commit is
               reverted on branch replay/issue-<n> of a clone of the MIRROR, a merge request
               "replay: revert fix of #<n>" is opened, and the issue is filed (title and body;
               --comments fold/notes adds the comments, which often give the fix away).
               A fix that does not revert cleanly, or is not on the mirror, is skipped, and so is
               one merged by rebase (a GitHub squash merge of several commits is reverted).
               The revert is committed as --git-identity "Name <email>" (default: GIT_AUTHOR_* /
               GIT_COMMITTER_* from the environment, else "factory mirror"); a git error that is
               not a conflict is reported as git's own message.
  compare <n>  for a replayed issue: the files and lines of the person's fix next to the
               crew's merge request on the mirror, as Markdown (--crew-mr M to pick one,
               --post to also comment it on that merge request)
  batch        a whole backlog: --what issues|mrs|all (default all), --items open|closed|all
               (default open; `--state` is the state file), --limit N items copied this run,
               oldest first (--newest-first to turn it), --max-wait S seconds of rate-limit
               sleep in total before it stops (default: no limit)

Batch mode lists the items with the list endpoints (GitHub /issues, which returns issues and
pull requests with their bodies, split by `pull_request`; GitLab /issues and /merge_requests,
100 a page) and copies each through the same code as `issue` and `mr`: cleaning, markers,
skip rules, idempotency. Comments are fetched for an item only when its count is above zero
(GitHub `comments`, GitLab `user_notes_count`). Merge request heads come with git (one
`git fetch` of many refs at a time), which costs no API calls. The source's rate-limit headers
are read on every answer (GitHub X-RateLimit-Remaining/-Reset, GitLab RateLimit-Remaining/
-Reset, Retry-After on both): when few requests are left, or a 403/429 says the limit is hit,
the tool prints one line with the reset time, sleeps, and asks again; a batch never fails on
the limit. Past --max-wait it stops cleanly and the same command later continues. Progress is
in the state file: a copied item is not touched again, a failed one is recorded with why and
retried on the next run once, then only listed. The source item's labels go into the footer as
text (nothing is created on the mirror); --label still adds a mirror label. At the end: copied,
already there, skipped and failed per kind, API calls used, time slept. Exit 0 when complete,
1 when an item failed, 3 when stopped by --max-wait.

Forge options (tokens are read from the named environment variables, never from argv):
  --source-kind gitlab|github --source-url URL --source-project PATH [--source-token-env VAR]
  --mirror-kind K (default: source kind) --mirror-url URL (default: source URL)
  --mirror-project PATH --mirror-token-env VAR

  python3 factory/mirror.py --source-kind github --source-url https://github.com \\
      --source-project owner/app --mirror-kind gitlab --mirror-url https://gitlab.example \\
      --mirror-project demo/app-mirror --mirror-token-env MIRROR_TOKEN replay 412

Both forges and all four live -> mirror combinations take the same flags and print the same
lines; a GitHub pull request is called a merge request in the output. The differences between
the forges' APIs, and how the tool keeps the behaviour equivalent, are in onboard.md step 3.

The source is only read. Its client has no write method and its transport refuses any
method but GET; git only fetches from it. Every copy is cleaned (`clean`) so that nothing it
says notifies a live person, carries a footer with the live URL and a marker line
`<!-- factory-mirror source=<kind>:<project>#<n> -->`; an item whose marker is already on the
mirror, or in the state file (default mirror-state.json), is not copied again. A skipped item
is recorded with its reason and tried again by the same command on a later run (after a fix of
the tool, say); nothing has to be removed from the state file. Items marked
confidential or labelled with a --skip-label (default: private, confidential), and items
whose text matches a credential pattern, are skipped and reported.

The tool does not otherwise classify text by confidentiality: everything else a reader of the
live project can read through the token is copied, internal (non-system) notes included. Make
the mirror project at least as private as the live one (#646, T-051).
"""

from __future__ import annotations

import argparse
import atexit
import datetime
import email.utils
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import NamedTuple

from fcore import ForgeError, fixes_issues
from forges import OPENER, Transport, _Http, check_url, github_api, q, redirect_body

DEFAULT_SKIP_LABELS = ("private", "confidential")
CHANGELOG = re.compile(r"(?i)^(changes|changelog|history|news)(\.[a-z]+)?$")
TOOL = "factory/mirror.py"


class MirrorError(Exception):
    pass


# ---------------------------------------------------------------- the live project and its text


class Live(NamedTuple):
    kind: str          # gitlab | github
    web: str           # https://gitlab.example or https://github.com
    project: str       # group/sub/proj or owner/repo

    def item_url(self, n: int, mr: bool = False) -> str:
        base = f"{self.web.rstrip('/')}/{self.project}"
        if self.kind == "gitlab":
            return f"{base}/-/{'merge_requests' if mr else 'issues'}/{n}"
        return f"{base}/{'pull' if mr else 'issues'}/{n}"

    def git_url(self) -> str:
        return f"{self.web.rstrip('/')}/{self.project}.git"

    def ref(self, n: int, mr: bool = False) -> str:
        return f"{self.kind}:{self.project}{'!' if mr and self.kind == 'gitlab' else '#'}{n}"


def marker(live: Live, n: int, mr: bool = False, role: str = "") -> str:
    return f"<!-- factory-mirror source={live.ref(n, mr)}{' ' + role if role else ''} -->"


def footer(live: Live, n: int, mr: bool = False, role: str = "", labels=()) -> str:
    # The URL sits in a code span: a link to an issue on the same forge would put a
    # "mentioned in" note on the live item. Labels are text: none is created on the mirror.
    tags = ", ".join(f"`{x.replace('`', '')}`" for x in labels or ())
    tags = f"Labels on the live item: {tags}\n" if tags else ""
    return f"\n\n---\n{tags}Copied from `{live.item_url(n, mr)}` by {TOOL}\n{marker(live, n, mr, role)}\n"


_MARKER = re.compile(r"<!-- factory-mirror source=\S+(?: [\w\-]+)? -->")


_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_URLISH = re.compile(r"\[(?P<text>[^\]\n]*)\]\(\s*(?P<link>https?://[^)\s]+)\s*\)"
                     r"|<(?P<auto>https?://[^>\s]+)>"
                     r"|(?P<url>https?://[^\s<>()\[\]`]+)")
_REF_URL = re.compile(r"^/(?P<proj>[\w.\-]+(?:/[\w.\-]+)+?)(?:/-)?/(?P<what>issues|merge_requests|pull|pulls)"
                      r"/(?P<n>\d+)(?:[/?#].*)?$")
_XREF = re.compile(r"(?<![\w/.\-@])(?P<proj>[A-Za-z0-9_.\-]+(?:/[A-Za-z0-9_.\-]+)+)(?P<sig>[#!])(?P<n>\d+)\b")
_HASH = re.compile(r"(?<![\w&/#!\-])#(?P<n>\d+)\b")
_BANG = re.compile(r"(?<![\w!\]\[\-])!(?P<n>\d+)\b")
_MENTION = re.compile(r"(?<![\w.+\-/@=])@(?=[A-Za-z0-9_])")


def _code_spans(line: str) -> list[tuple[bool, str]]:
    """A line split into (is_code, text): inline code spans are kept as they are."""
    out, i, start = [], 0, 0
    while i < len(line):
        if line[i] != "`":
            i += 1
            continue
        j = i
        while j < len(line) and line[j] == "`":
            j += 1
        run = line[i:j]
        k = j
        close = -1
        while True:
            k = line.find(run, k)
            if k < 0:
                break
            if (k + len(run) >= len(line) or line[k + len(run)] != "`") and (k == 0 or line[k - 1] != "`"):
                close = k
                break
            k += len(run)
        if close < 0:
            i = j
            continue
        if i > start:
            out.append((False, line[start:i]))
        out.append((True, line[i:close + len(run)]))
        i = start = close + len(run)
    if start < len(line):
        out.append((False, line[start:]))
    return out


class _Cleaner:
    def __init__(self, live: Live):
        self.live = live
        u = urllib.parse.urlsplit(live.web.rstrip("/"))
        self.host = u.netloc.lower()
        self.prefix = u.path.rstrip("/")
        self.mr_word = "merge request" if live.kind == "gitlab" else "pull request"
        self.hash_word = "issue" if live.kind == "gitlab" else "issue or pull request"

    def _ref_text(self, proj: str, what: str, n: str) -> str:
        word = {"issues": "issue", "merge_requests": "merge request"}.get(what, "pull request")
        return f"{proj} {word} {n}"

    def url(self, url: str) -> str:
        """A URL on the live forge as text that links nothing; other URLs unchanged."""
        u = urllib.parse.urlsplit(url)
        if u.netloc.lower() != self.host:
            return url
        path = u.path
        if self.prefix:
            if not (path == self.prefix or path.startswith(self.prefix + "/")):
                return url
            path = path[len(self.prefix):]
        m = _REF_URL.match(path + (f"#{u.fragment}" if u.fragment else ""))
        if m:
            return self._ref_text(m["proj"], m["what"], m["n"])
        if path.lower().rstrip("/") == "/" + self.live.project.lower() or \
                path.lower().startswith("/" + self.live.project.lower() + "/"):
            return f"`{url}`"
        return url

    def refs(self, text: str) -> str:
        def xref(m):
            word = "issue" if m["sig"] == "#" else "merge request"
            if self.live.kind == "github" and m["sig"] == "#":
                word = "issue or pull request"
            if self.live.kind == "github" and m["sig"] == "!":
                return m[0]
            return f"{m['proj']} {word} {m['n']}"
        text = _XREF.sub(xref, text)
        text = _HASH.sub(lambda m: f"{self.hash_word} {m['n']}", text)
        if self.live.kind == "gitlab":
            text = _BANG.sub(lambda m: f"merge request {m['n']}", text)
        return _MENTION.sub("", text)

    def chunk(self, text: str) -> str:
        out, pos = [], 0
        for m in _URLISH.finditer(text):
            out.append(self.refs(text[pos:m.start()]))
            if m["link"]:
                new = self.url(m["link"])
                out.append(m[0] if new == m["link"] else f"{self.refs(m['text'])} ({new})")
            elif m["auto"]:
                new = self.url(m["auto"])
                out.append(m[0] if new == m["auto"] else new)
            else:
                url, tail = m["url"], ""
                while url and url[-1] in ".,;:!?'\"":
                    url, tail = url[:-1], url[-1] + tail
                out.append(self.url(url) + self.refs(tail))
            pos = m.end()
        out.append(self.refs(text[pos:]))
        return "".join(out)

    def __call__(self, text: str) -> str:
        lines, fence = [], None
        for line in (text or "").replace("\r\n", "\n").split("\n"):
            m = _FENCE.match(line)
            if fence is not None:
                lines.append(line)
                if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and \
                        not line.strip()[len(m.group(1)):].strip():
                    fence = None
                continue
            if m:
                fence = m.group(1)
                lines.append(line)
                continue
            lines.append("".join(t if code else self.chunk(t) for code, t in _code_spans(line)))
        return "\n".join(lines)


def clean(text: str, live: Live) -> str:
    """Text from the live repository made safe to post on the mirror.

    `@user` becomes `user` (emails and code are untouched), `#12`, `!3`, `group/proj#12`,
    `group/proj!3` and links to the live forge's issues and merge requests become words
    ("issue 12", "group/proj merge request 3"), and other links into the live project become
    code spans. Code spans and fenced blocks are kept as they are. No footer: see `footer`.
    """
    return _Cleaner(live)(text)


_SECRETS = [
    ("AWS access key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("GitLab token", re.compile(r"glpat-[0-9A-Za-z_\-]{20,}")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[0-9A-Za-z]{30,}")),
    ("GitHub fine-grained token", re.compile(r"github_pat_[0-9A-Za-z_]{20,}")),
    ("private key", re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----")),
]


def secret_in(text: str) -> str | None:
    """The kind of credential the text holds (never the value), or None."""
    for name, rx in _SECRETS:
        if rx.search(text or ""):
            return name
    return None


def skip_reason(item: dict, comments: list[dict], skip_labels) -> str | None:
    if item.get("confidential"):
        return "confidential"
    wanted = {s.casefold() for s in skip_labels}
    for label in item.get("labels") or ():
        if label.casefold() in wanted:
            return f"label {label!r}"
    for where, text in [("title", item.get("title")), ("body", item.get("body"))] + \
            [(f"comment {i}", c.get("body")) for i, c in enumerate(comments, 1)]:
        found = secret_in(text or "")
        if found:
            return f"{where} matches a credential pattern ({found})"
    return None


def fold_comments(comments: list[dict], live: Live) -> str:
    if not comments:
        return ""
    parts = ["\n\n---\n**Comments on the live item**"]
    for c in comments:
        parts.append(f"\n\n**{c['author']}** ({c['at'][:10]}):\n\n{clean(c['body'], live)}")
    return "".join(parts)


# ---------------------------------------------------------------- HTTP


class _GetOnly:
    """A transport that refuses every method but GET: the second lock on the source."""

    def __init__(self, transport):
        self._t = transport or Transport()

    def __call__(self, method, url, headers, body):
        if method != "GET" or body is not None:
            raise MirrorError(f"refused {method} to the live repository: the source is read only")
        return self._t(method, url, headers, body)


class _HeaderTransport:
    """One HTTP request. Returns (status, body bytes, headers): the rate limit is in the headers."""

    def __call__(self, method, url, headers, body):
        req = urllib.request.Request(url, data=body, method=method, headers=headers)
        try:
            with OPENER.open(req, timeout=30) as r:  # never follows a redirect with the token
                return r.status, r.read(), dict(r.headers.items())
        except urllib.error.HTTPError as e:
            return e.code, redirect_body(e) or e.read() or b"", dict((e.headers or {}).items())


class RateStop(MirrorError):
    """Waiting for the rate limit would pass --max-wait: stop, the state file has the progress."""


RATE_RESERVE = 2     # requests kept back: below this many left, sleep until the reset


class RateLimit:
    """A transport that keeps to the forge's rate limit and counts the calls.

    Reads GitHub's X-RateLimit-Remaining / X-RateLimit-Reset and GitLab's RateLimit-Remaining /
    RateLimit-Reset (both an epoch second) and Retry-After (seconds or an HTTP date). Sleeps
    until the reset before a call when fewer than RATE_RESERVE are left, and on a 429, or a 403
    that says the limit is hit, sleeps and asks again instead of failing. `max_wait` caps the
    total sleep; past it RateStop is raised before sleeping.
    """

    def __init__(self, transport=None, *, max_wait=None, clock=None, sleep=None, out=None):
        self._t = transport or _HeaderTransport()
        self.max_wait = max_wait
        self.clock = clock or time.time
        self.sleep = sleep or time.sleep
        self.out = out or sys.stdout
        self.calls = 0
        self.slept = 0.0
        self.remaining = None
        self.reset = None

    def _header(self, h, *names):
        for n in names:
            if n in h:
                return h[n]
        return None

    def _read(self, h):
        rem = self._header(h, "x-ratelimit-remaining", "ratelimit-remaining")
        reset = self._header(h, "x-ratelimit-reset", "ratelimit-reset")
        try:
            self.remaining = int(rem) if rem is not None else self.remaining
        except ValueError:
            pass
        try:
            self.reset = float(reset) if reset is not None else self.reset
        except ValueError:
            pass

    def _retry_after(self, h):
        v = self._header(h, "retry-after")
        if v is None:
            return None
        try:
            return max(1.0, float(v))
        except ValueError:
            try:
                return max(1.0, email.utils.parsedate_to_datetime(v).timestamp() - self.clock())
            except (TypeError, ValueError):
                return None

    def _wait(self, seconds, host, why):
        seconds = max(1.0, float(seconds))
        until = datetime.datetime.fromtimestamp(self.clock() + seconds, datetime.timezone.utc)
        when = until.strftime("%Y-%m-%d %H:%M:%S UTC")
        if self.max_wait is not None and self.slept + seconds > self.max_wait:
            raise RateStop(f"rate limit on {host} ({why}): it resets at {when}, past --max-wait "
                           f"{int(self.max_wait)}s; run the same command again then to continue")
        print(f"rate limit on {host} ({why}): sleeping {int(seconds)}s until {when}", file=self.out)
        if hasattr(self.out, "flush"):
            self.out.flush()
        self.sleep(seconds)
        self.slept += seconds
        self.remaining = None

    def _limited(self, status, data, h) -> bool:
        if status == 429:
            return True
        if status != 403:
            return False
        return self.remaining == 0 or self._header(h, "retry-after") is not None or \
            b"rate limit" in (data or b"").lower()

    def __call__(self, method, url, headers, body):
        host = urllib.parse.urlsplit(url).netloc
        while True:
            if self.remaining is not None and self.remaining < RATE_RESERVE and self.reset and \
                    self.reset > self.clock():
                self._wait(self.reset - self.clock() + 1, host, f"{self.remaining} requests left")
            r = self._t(method, url, headers, body)
            self.calls += 1
            status, data = r[0], r[1]
            h = {str(k).lower(): str(v) for k, v in (r[2] if len(r) > 2 else {}).items()}
            self._read(h)
            if not self._limited(status, data, h):
                return status, data
            wait = self._retry_after(h)
            if wait is None:
                wait = (self.reset - self.clock() + 1) if self.reset and self.reset > self.clock() else 60
            self._wait(wait, host, f"HTTP {status}")


class _ReadOnlyHttp:
    """GET and paged GET. The source clients hold only this."""

    __slots__ = ("_h",)

    def __init__(self, api: str, headers: dict, transport):
        check_url(api)
        self._h = _Http(api, headers, _GetOnly(transport))

    def get(self, path: str, ok404: bool = False):
        return self._h.call("GET", path, ok404=ok404)

    def pages(self, path: str) -> list:
        return self._h.pages(path)


def _count_patch(diff: str) -> tuple[int, int]:
    add = rem = 0
    for line in (diff or "").splitlines():
        if line.startswith(("+++ a/", "+++ b/", "+++ /dev/null", "--- a/", "--- b/", "--- /dev/null")):
            continue
        if line.startswith("+"):
            add += 1
        elif line.startswith("-"):
            rem += 1
    return add, rem


def _gl_files(rows) -> list[dict]:
    out = []
    for d in rows:
        add, rem = _count_patch(d.get("diff") or "")
        out.append({"path": d.get("new_path") or d.get("old_path"), "old_path": d.get("old_path"),
                    "add": add, "del": rem})
    return out


def _gh_files(rows) -> list[dict]:
    return [{"path": f["filename"], "old_path": f.get("previous_filename") or f["filename"],
             "add": int(f.get("additions") or 0), "del": int(f.get("deletions") or 0)} for f in rows]


def _gh_headers(token: str) -> dict:
    h = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h


# ---------------------------------------------------------------- the source: read only


class GitLabSource:
    """The live GitLab project. Reads only: there is no method here that writes."""

    def __init__(self, live: Live, token: str = "", transport=None):
        self.live = live
        self.http = _ReadOnlyHttp(live.web.rstrip("/") + "/api/v4", {"PRIVATE-TOKEN": token} if token else {},
                                  transport)
        self.p = f"/projects/{q(live.project)}"

    def default_branch(self) -> str:
        return self.http.get(self.p)["default_branch"]

    def issue(self, n: int) -> dict:
        i = self.http.get(f"{self.p}/issues/{n}")
        return {"number": n, "title": i.get("title") or "", "body": i.get("description") or "",
                "labels": list(i.get("labels") or []), "open": i.get("state") == "opened",
                "confidential": bool(i.get("confidential"))}

    def _notes(self, path: str) -> list[dict]:
        rows = self.http.pages(f"{path}/notes?sort=asc&order_by=created_at")
        return [{"author": (r.get("author") or {}).get("username", ""), "body": r.get("body") or "",
                 "at": r.get("created_at") or ""} for r in rows if not r.get("system")]

    def comments(self, n: int, mr: bool = False) -> list[dict]:
        return self._notes(f"{self.p}/{'merge_requests' if mr else 'issues'}/{n}")

    def mr(self, n: int) -> dict:
        m = self.http.get(f"{self.p}/merge_requests/{n}")
        return {"number": n, "title": m.get("title") or "", "body": m.get("description") or "",
                "labels": list(m.get("labels") or []), "open": m.get("state") == "opened",
                "draft": bool(m.get("draft") or m.get("work_in_progress")), "head": m.get("sha") or "",
                "head_ref": f"refs/merge-requests/{n}/head"}

    def fix_of(self, n: int) -> dict | str:
        merged = [m for m in self.http.pages(f"{self.p}/issues/{n}/closed_by") if m.get("state") == "merged"]
        if not merged:
            return "no merged merge request closes it"
        if len(merged) > 1:
            return "closed by several merge requests: " + ", ".join(f"!{m['iid']}" for m in merged)
        m = self.http.get(f"{self.p}/merge_requests/{merged[0]['iid']}")
        sha = m.get("merge_commit_sha") or m.get("squash_commit_sha")
        if not sha:
            return f"!{m['iid']} was merged without a merge or squash commit (fast-forward): nothing single to revert"
        return {"mr": int(m["iid"]), "sha": sha}

    def mr_files(self, n: int) -> list[dict]:
        return _gl_files(self.http.pages(f"{self.p}/merge_requests/{n}/diffs"))

    def list_items(self, what: str, state: str = "open", oldest_first: bool = True):
        """(issues, merge requests) in the shape of `issue` and `mr`, with comment counts."""
        s = {"open": "opened", "closed": "closed", "all": "all"}[state]
        order = f"state={s}&scope=all&order_by=created_at&sort={'asc' if oldest_first else 'desc'}"
        issues, mrs = [], []
        if what in ("issues", "all"):
            for i in self.http.pages(f"{self.p}/issues?{order}"):
                issues.append({"number": int(i["iid"]), "title": i.get("title") or "",
                               "body": i.get("description") or "", "labels": list(i.get("labels") or []),
                               "open": i.get("state") == "opened", "confidential": bool(i.get("confidential")),
                               "comments": int(i.get("user_notes_count") or 0), "created": i.get("created_at") or ""})
        if what in ("mrs", "all"):
            for m in self.http.pages(f"{self.p}/merge_requests?{order}"):
                n = int(m["iid"])
                mrs.append({"number": n, "title": m.get("title") or "", "body": m.get("description") or "",
                            "labels": list(m.get("labels") or []), "open": m.get("state") == "opened",
                            "draft": bool(m.get("draft") or m.get("work_in_progress")), "head": m.get("sha") or "",
                            "head_ref": f"refs/merge-requests/{n}/head",
                            "comments": int(m.get("user_notes_count") or 0), "created": m.get("created_at") or ""})
        return issues, mrs


class GitHubSource:
    """The live GitHub repository. Reads only: there is no method here that writes."""

    def __init__(self, live: Live, token: str = "", transport=None):
        self.live = live
        self.http = _ReadOnlyHttp(github_api(live.web), _gh_headers(token), transport)
        owner, repo = live.project.split("/", 1)
        self.r = f"/repos/{q(owner)}/{q(repo)}"

    def default_branch(self) -> str:
        return self.http.get(self.r)["default_branch"]

    def issue(self, n: int) -> dict:
        i = self.http.get(f"{self.r}/issues/{n}")
        if i.get("pull_request") is not None:
            raise MirrorError(f"#{n} is a pull request: use `mr {n}`")
        return {"number": n, "title": i.get("title") or "", "body": i.get("body") or "",
                "labels": [x["name"] for x in i.get("labels") or []], "open": i.get("state") == "open",
                "confidential": False}

    def comments(self, n: int, mr: bool = False) -> list[dict]:
        rows = self.http.pages(f"{self.r}/issues/{n}/comments")
        return [{"author": (c.get("user") or {}).get("login", ""), "body": c.get("body") or "",
                 "at": c.get("created_at") or ""} for c in rows]

    def mr(self, n: int) -> dict:
        p = self.http.get(f"{self.r}/pulls/{n}")
        return {"number": n, "title": p.get("title") or "", "body": p.get("body") or "",
                "labels": [x["name"] for x in p.get("labels") or []], "open": p.get("state") == "open",
                "draft": bool(p.get("draft")), "head": (p.get("head") or {}).get("sha") or "",
                "head_ref": f"refs/pull/{n}/head"}

    def fix_of(self, n: int) -> dict | str:
        events = self.http.pages(f"{self.r}/issues/{n}/timeline")
        closed = [e for e in events if e.get("event") == "closed"]
        sha = (closed[-1].get("commit_id") if closed else None) or None
        cands = []
        for e in events:
            src = (e.get("source") or {}).get("issue") or {}
            repo = (src.get("repository") or {}).get("full_name")
            if e.get("event") == "cross-referenced" and src.get("pull_request") is not None and \
                    (repo is None or repo.lower() == self.live.project.lower()) and src["number"] not in cands:
                cands.append(src["number"])
        prs = []
        for c in cands:
            pr = self.http.get(f"{self.r}/pulls/{c}")
            if not pr.get("merged_at"):
                continue
            if (sha and pr.get("merge_commit_sha") == sha) or (not sha and n in fixes_issues(pr.get("body") or "")):
                prs.append(pr)
        if not prs:
            return "no merged pull request closed it" + (f" (closed by commit {sha[:12]})" if sha else "")
        if len(prs) > 1:
            return "closed by several pull requests: " + ", ".join(f"#{p['number']}" for p in prs)
        pr = prs[0]
        commits = self.http.pages(f"{self.r}/pulls/{pr['number']}/commits")
        out = {"mr": int(pr["number"]), "sha": pr["merge_commit_sha"], "commits": len(commits)}
        if len(commits) > 1 and self.merged_by_rebase(pr["merge_commit_sha"], commits):
            # A rebase merge leaves one rebased commit per pull request commit and merge_commit_sha
            # names only the last: the tool skips it, as GitLab's fast-forward merges.
            return (f"merge request {pr['number']} was merged by rebase ({len(commits)} commits, no merge "
                    "or squash commit): nothing single to revert")
        return out

    def merged_by_rebase(self, sha: str, commits: list[dict]) -> bool:
        """Whether a pull request of several commits landed as rebased copies of them.

        A merge commit has two parents. A squash commit and the last rebased commit have one,
        and both can carry the pull request head's tree, so the tree does not tell them apart.
        A rebase keeps every commit's message and author date: the merge commit's parent is then
        the copy of the pull request's second-to-last commit. A squash commit's parent is the
        base branch, which is not.
        """
        merge = self.http.get(f"{self.r}/git/commits/{sha}")
        parents = [p.get("sha") for p in merge.get("parents") or []]
        if len(parents) != 1:
            return False
        parent = self.http.get(f"{self.r}/git/commits/{parents[0]}")
        prev = commits[-2].get("commit") or {}

        def key(c):
            return ((c.get("message") or "").strip(), (c.get("author") or {}).get("date") or "")

        return key(parent) == key(prev) and key(parent) != ("", "")

    def mr_files(self, n: int) -> list[dict]:
        return _gh_files(self.http.pages(f"{self.r}/pulls/{n}/files"))

    def list_items(self, what: str, state: str = "open", oldest_first: bool = True):
        """(issues, pull requests) from one listing: GitHub's /issues holds both, with bodies."""
        rows = self.http.pages(f"{self.r}/issues?state={state}&sort=created"
                               f"&direction={'asc' if oldest_first else 'desc'}")
        issues, mrs = [], []
        for i in rows:
            n = int(i["number"])
            item = {"number": n, "title": i.get("title") or "", "body": i.get("body") or "",
                    "labels": [x["name"] if isinstance(x, dict) else str(x) for x in i.get("labels") or []],
                    "open": i.get("state") == "open", "comments": int(i.get("comments") or 0),
                    "created": i.get("created_at") or ""}
            if i.get("pull_request") is not None:
                if what in ("mrs", "all"):
                    mrs.append(dict(item, draft=bool(i.get("draft")), head="", head_ref=f"refs/pull/{n}/head"))
            elif what in ("issues", "all"):
                issues.append(dict(item, confidential=False))
        return issues, mrs


# ---------------------------------------------------------------- the mirror: read and write


class GitLabMirror:
    def __init__(self, live: Live, token: str, transport=None):
        self.live = live
        check_url(live.web)
        self.http = _Http(live.web.rstrip("/") + "/api/v4", {"PRIVATE-TOKEN": token}, transport)
        self.p = f"/projects/{q(live.project)}"

    def default_branch(self) -> str:
        return self.http.call("GET", self.p)["default_branch"]

    def find_marker(self, mark: str):
        for i in self.http.pages(f"{self.p}/issues?scope=all&state=all&search=factory-mirror&in=description"):
            if mark in (i.get("description") or ""):
                return "issue", int(i["iid"]), i.get("web_url") or ""
        for m in self.http.pages(f"{self.p}/merge_requests?scope=all&state=all&search=factory-mirror"):
            if mark in (m.get("description") or ""):
                return "mr", int(m["iid"]), m.get("web_url") or ""
        return None

    def markers(self) -> dict:
        """Every copy's marker on the mirror -> (kind, number, url): one listing for a batch."""
        out = {}
        for what, kind in (("issues", "issue"), ("merge_requests", "mr")):
            extra = "&in=description" if what == "issues" else ""
            for i in self.http.pages(f"{self.p}/{what}?scope=all&state=all&search=factory-mirror{extra}"):
                for m in _MARKER.findall(i.get("description") or ""):
                    out.setdefault(m, (kind, int(i["iid"]), i.get("web_url") or ""))
        return out

    def create_issue(self, title, body, labels):
        out = self.http.call("POST", f"{self.p}/issues", {"title": title, "description": body,
                                                        "labels": ",".join(labels)})
        return int(out["iid"]), out.get("web_url") or ""

    def note_issue(self, n, body):
        self.http.call("POST", f"{self.p}/issues/{n}/notes", {"body": body})

    def create_mr(self, branch, target, title, body, labels):
        out = self.http.call("POST", f"{self.p}/merge_requests", {
            "source_branch": branch, "target_branch": target, "title": title, "description": body,
            "labels": ",".join(labels), "remove_source_branch": True})
        return int(out["iid"]), out.get("web_url") or ""

    def mr_files(self, n):
        return _gl_files(self.http.pages(f"{self.p}/merge_requests/{n}/diffs"))

    def mrs_for_issue(self, n) -> list[int]:
        return sorted(int(m["iid"]) for m in self.http.pages(f"{self.p}/issues/{n}/related_merge_requests"))

    def comment_mr(self, n, body):
        self.http.call("POST", f"{self.p}/merge_requests/{n}/notes", {"body": body})


class GitHubMirror:
    def __init__(self, live: Live, token: str, transport=None):
        self.live = live
        check_url(live.web)
        self.http = _Http(github_api(live.web), _gh_headers(token), transport)
        owner, repo = live.project.split("/", 1)
        self.r = f"/repos/{q(owner)}/{q(repo)}"

    def default_branch(self) -> str:
        return self.http.call("GET", self.r)["default_branch"]

    def find_marker(self, mark: str):
        for i in self.http.pages(f"{self.r}/issues?state=all"):
            if mark in (i.get("body") or ""):
                return ("mr" if i.get("pull_request") is not None else "issue"), int(i["number"]), i.get("html_url") or ""
        return None

    def markers(self) -> dict:
        out = {}
        for i in self.http.pages(f"{self.r}/issues?state=all"):
            kind = "mr" if i.get("pull_request") is not None else "issue"
            for m in _MARKER.findall(i.get("body") or ""):
                out.setdefault(m, (kind, int(i["number"]), i.get("html_url") or ""))
        return out

    def create_issue(self, title, body, labels):
        out = self.http.call("POST", f"{self.r}/issues", {"title": title, "body": body, "labels": list(labels)})
        return int(out["number"]), out.get("html_url") or ""

    def note_issue(self, n, body):
        self.http.call("POST", f"{self.r}/issues/{n}/comments", {"body": body})

    def create_mr(self, branch, target, title, body, labels):
        out = self.http.call("POST", f"{self.r}/pulls", {"title": title, "head": branch, "base": target,
                                                       "body": body})
        n = int(out["number"])
        if labels:
            self.http.call("POST", f"{self.r}/issues/{n}/labels", {"labels": list(labels)})
        return n, out.get("html_url") or ""

    def mr_files(self, n):
        return _gh_files(self.http.pages(f"{self.r}/pulls/{n}/files"))

    def mrs_for_issue(self, n) -> list[int]:
        return sorted(int(p["number"]) for p in self.http.pages(f"{self.r}/pulls?state=all")
                      if n in fixes_issues(p.get("body") or ""))

    def comment_mr(self, n, body):
        self.http.call("POST", f"{self.r}/issues/{n}/comments", {"body": body})


def make_source(live: Live, token: str = "", transport=None):
    return {"gitlab": GitLabSource, "github": GitHubSource}[live.kind](live, token, transport)


def make_mirror(live: Live, token: str, transport=None):
    return {"gitlab": GitLabMirror, "github": GitHubMirror}[live.kind](live, token, transport)


# ---------------------------------------------------------------- git


_ASKPASS = """#!/bin/sh
case "$1" in
  [Uu]sername*) printf '%s\\n' "$FACTORY_MIRROR_GIT_USER" ;;
  *) printf '%s\\n' "$FACTORY_MIRROR_GIT_PASS" ;;
esac
"""


def _run(argv, cwd, env):
    r = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True, timeout=900)
    return r.returncode, r.stdout, r.stderr


class Git:
    """git with credentials from the environment through GIT_ASKPASS, never in argv or a URL."""

    def __init__(self, runner=None):
        self.runner = runner or _run
        self._askpass = ""

    def askpass(self) -> str:
        if not self._askpass:
            d = tempfile.mkdtemp(prefix="factory-mirror-")
            atexit.register(shutil.rmtree, d, True)
            path = os.path.join(d, "askpass.sh")
            with open(path, "w", encoding="utf-8") as f:
                f.write(_ASKPASS)
            os.chmod(path, 0o700)
            self._askpass = path
        return self._askpass

    def __call__(self, args, cwd=None, auth=None, check=True):
        env = {k: v for k, v in os.environ.items() if not k.startswith("FACTORY_MIRROR_GIT_")}
        env["GIT_TERMINAL_PROMPT"] = "0"
        if auth:
            env.update(GIT_ASKPASS=self.askpass(), FACTORY_MIRROR_GIT_USER=auth[0], FACTORY_MIRROR_GIT_PASS=auth[1])
        rc, out, err = self.runner(["git", "-c", "credential.helper=", *args], cwd, env)
        if check and rc:
            if auth and auth[1]:
                err = (err or "").replace(auth[1], "***")
            raise MirrorError(f"git {args[0]} failed: {(err or out or '').strip()[:300]}")
        return rc, out or "", err or ""


def _git_user(kind: str) -> str:
    return "oauth2" if kind == "gitlab" else "x-access-token"


# ---------------------------------------------------------------- state


class State:
    def __init__(self, path: str):
        self.path = path
        self.data = {"version": 1, "items": {}}
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                self.data = json.load(f)
            self.data.setdefault("items", {})

    def get(self, key):
        return self.data["items"].get(key)

    def put(self, key, value):
        value = dict(value, at=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"))
        self.data["items"][key] = value
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2, sort_keys=True)
            f.write("\n")
        os.replace(tmp, self.path)


# ---------------------------------------------------------------- compare


_TEST_FILE = re.compile(r"(^|/)(tests?|__tests__|specs?|testing)/|(^|/)test_[^/]*$|_test\.[^/]+$"
                        r"|\.(test|spec)\.[^/]+$|Tests?\.[^/.]+$")


def is_test_file(path: str) -> bool:
    return bool(_TEST_FILE.search(path or ""))


def compare_markdown(n: int, live_label: str, person: list[dict], crew_label: str, crew: list[dict]) -> str:
    pf = {f["path"] for f in person}
    cf = {f["path"] for f in crew}
    both, only_p, only_c = sorted(pf & cf), sorted(pf - cf), sorted(cf - pf)
    pt = sorted(p for p in pf if is_test_file(p))
    ct = sorted(p for p in cf if is_test_file(p))

    def lines(fs):
        return f"+{sum(f['add'] for f in fs)} / -{sum(f['del'] for f in fs)}"

    def names(xs):
        return ", ".join(f"`{x}`" for x in xs) or "none"

    return "\n".join([
        f"## Replay of live issue {n}: the person's fix and the crew's",
        "",
        f"| | person ({live_label}) | crew ({crew_label}) |",
        "|---|---|---|",
        f"| files | {len(pf)} | {len(cf)} |",
        f"| lines | {lines(person)} | {lines(crew)} |",
        f"| test files | {len(pt)} | {len(ct)} |",
        "",
        f"- Files both touched: {len(both)} of the person's {len(pf)}: {names(both)}",
        f"- Only the person: {names(only_p)}",
        f"- Only the crew: {names(only_c)}",
        f"- The crew's merge request adds or changes a test file: {'yes, ' + names(ct) if ct else 'no'}",
        f"- The person's fix adds or changes a test file: {'yes, ' + names(pt) if pt else 'no'}",
        "",
    ])


# ---------------------------------------------------------------- the tool


MR_RETRY_WAITS = (2, 4, 8, 16)   # seconds between tries; five tries in all, about 30s
_BRANCH_NOT_YET = re.compile(r"branch|\bhead\b|ref", re.I)


class Tool:
    def __init__(self, live: Live, source, mirror_live: Live, mirror, git: Git, state: State, *,
                 source_token: str = "", mirror_token: str = "", workdir: str = "", dry_run: bool = False,
                 skip_labels=DEFAULT_SKIP_LABELS, labels=(), out=None, identity=None, sleep=None):
        self.live, self.source = live, source
        self.sleep = sleep or time.sleep
        self.mlive, self.mirror = mirror_live, mirror
        self.git, self.state = git, state
        self.source_auth = (_git_user(live.kind), source_token) if source_token else None
        self.mirror_auth = (_git_user(mirror_live.kind), mirror_token)
        self.workdir = workdir or os.path.join(".mirror-work", mirror_live.project.replace("/", "__"))
        self.dry_run = dry_run
        self.skip_labels = tuple(skip_labels)
        self.labels = list(labels)
        self.out = out or sys.stdout
        # Who commits the revert: git refuses to commit without an identity, and an isolated
        # git config (GIT_CONFIG_GLOBAL=/dev/null) has none. GIT_AUTHOR_* / GIT_COMMITTER_* in the
        # environment still win over these.
        self.identity = identity or ("factory mirror", "factory-mirror@users.noreply.invalid")
        self._markers = None    # a batch reads the mirror's markers once
        self.meters = {}        # name -> RateLimit, for the batch summary

    def _who(self) -> list[str]:
        return ["-c", f"user.name={self.identity[0]}", "-c", f"user.email={self.identity[1]}"]

    def say(self, line: str):
        print(line, file=self.out)

    def _create_mr(self, branch, target, title, body, labels):
        """Open a merge request for a branch just pushed. A forge can answer the push before the
        branch is visible to its API (GitLab: "Source branch does not exist", GitHub: 422 on
        `head`), so a 404/422 that names the branch is asked again, with a short backoff. Any other
        error, or the same one after the last try, is raised: nothing was created, so a retry
        cannot open a second merge request."""
        for wait in MR_RETRY_WAITS:
            try:
                return self.mirror.create_mr(branch, target, title, body, labels)
            except ForgeError as e:
                if e.status not in (404, 422) or not _BRANCH_NOT_YET.search(str(e)):
                    raise
                self.say(f"branch {branch} not visible to the mirror's API yet, asking again in {wait}s")
                self.sleep(wait)
        return self.mirror.create_mr(branch, target, title, body, labels)

    # -- shared

    def _already(self, key: str, mark: str):
        rec = self.state.get(key)
        if rec and not rec.get("skipped") and not rec.get("failed"):
            self.say(f"already copied: {key} -> mirror {rec.get('kind', 'item')} {rec.get('mirror')} {rec.get('url', '')}".rstrip())
            return rec
        found = self._markers.get(mark) if self._markers is not None else self.mirror.find_marker(mark)
        if found:
            kind, n, url = found
            self.say(f"already copied: {key} -> mirror {kind} {n} {url}".rstrip())
            if not self.dry_run:
                self.state.put(key, {"kind": kind, "mirror": n, "url": url})
            return {"kind": kind, "mirror": n, "url": url}
        return None

    def _keep_changelog(self, sha: str) -> bool:
        """A revert whose only conflicts are release notes: keep the current notes and finish it.

        A changelog conflicts on almost every old fix, because later entries are written around
        the fix's own; the notes do not change what the code does, so the replay keeps today's.
        """
        rc, out, _e = self.git(["diff", "--name-only", "--diff-filter=U"], cwd=self.workdir, check=False)
        paths = [p for p in out.splitlines() if p.strip()]
        if rc or not paths or not all(CHANGELOG.match(os.path.basename(p)) for p in paths):
            return False
        for p in paths:
            self.git(["checkout", "--ours", "--", p], cwd=self.workdir)
            self.git(["add", "--", p], cwd=self.workdir)
        rc, _o, _e = self.git([*self._who(), "-c", "core.editor=true", "revert", "--continue"],
                              cwd=self.workdir, check=False)
        if rc:
            return False
        self.say(f"replay: kept the current {', '.join(paths)} (the revert conflicted only there) for {sha[:12]}")
        return True

    def _skip(self, key: str, reason: str) -> dict:
        self.say(f"skipped {key}: {reason}")
        if not self.dry_run:
            self.state.put(key, {"skipped": reason})
        return {"status": "skipped", "reason": reason}

    def _push(self, local_ref: str, branch: str):
        url = self.mlive.git_url()
        if url == self.live.git_url():
            raise MirrorError("the mirror and the live repository are the same: refusing to push")
        self.git(["push", url, f"{local_ref}:refs/heads/{branch}"], cwd=self.workdir, auth=self.mirror_auth)

    def _clone(self):
        url = self.mlive.git_url()
        if os.path.isdir(os.path.join(self.workdir, ".git")):
            _rc, got, _e = self.git(["remote", "get-url", "origin"], cwd=self.workdir)
            if got.strip() != url:
                raise MirrorError(f"{self.workdir} is not a clone of the mirror ({got.strip()})")
            self.git(["fetch", "--no-tags", "--prune", "origin"], cwd=self.workdir, auth=self.mirror_auth)
        else:
            os.makedirs(os.path.dirname(os.path.abspath(self.workdir)), exist_ok=True)
            self.git(["clone", "--no-tags", url, self.workdir], auth=self.mirror_auth)

    def _file(self, title, body, comments, mode, mark_role, n, labels=()):
        body = clean(body, self.live)
        if mode == "fold":
            body += fold_comments(comments, self.live)
        body += footer(self.live, n, role=mark_role, labels=labels)
        m, url = self.mirror.create_issue(clean(title, self.live), body, self.labels)
        if mode == "notes":
            for c in comments:
                self.mirror.note_issue(m, f"**{c['author']}** wrote on the live issue ({c['at'][:10]}):\n\n"
                                          f"{clean(c['body'], self.live)}")
        return m, url

    # -- commands

    def issue(self, n: int, comments: str = "fold", item: dict | None = None) -> dict:
        key = "issue:" + self.live.ref(n)
        if self._already(key, marker(self.live, n)):
            return {"status": "exists"}
        item = item or self.source.issue(n)
        # A listed item carries its comment count: no request for an item without comments.
        notes = self.source.comments(n) if comments != "none" and item.get("comments", 1) else []
        reason = skip_reason(item, notes, self.skip_labels)
        if reason:
            return self._skip(key, reason)
        if self.dry_run:
            self.say(f"would create a mirror issue from live #{n}: {item['title']!r}, {len(notes)} comments ({comments})")
            return {"status": "dry-run"}
        m, url = self._file(item["title"], item["body"], notes, comments, "", n, item.get("labels"))
        self.state.put(key, {"kind": "issue", "mirror": m, "url": url})
        self.say(f"created mirror issue {m} {url} from live issue {n}".rstrip())
        return {"status": "created", "mirror": m}

    def mr(self, n: int, item: dict | None = None, fetched: bool = False) -> dict:
        key = "mr:" + self.live.ref(n, mr=True)
        if self._already(key, marker(self.live, n, mr=True)):
            return {"status": "exists"}
        item = item or self.source.mr(n)
        reason = skip_reason(item, [], self.skip_labels)
        if reason:
            return self._skip(key, reason)
        branch = f"live/mr-{n}"
        target = self.mirror.default_branch()
        if self.dry_run:
            head = f" ({item['head'][:12]})" if item.get("head") else ""
            self.say(f"would push live {item['head_ref']}{head} to mirror branch {branch} "
                     f"and open a merge request into {target}: {item['title']!r}")
            return {"status": "dry-run"}
        local = f"refs/factory-mirror/mr-{n}"
        if not fetched:
            self._clone()
            self.git(["fetch", "--no-tags", self.live.git_url(), f"+{item['head_ref']}:{local}"],
                     cwd=self.workdir, auth=self.source_auth)
        self._push(local, branch)
        body = clean(item["body"], self.live) + footer(self.live, n, mr=True, labels=item.get("labels"))
        m, url = self._create_mr(branch, target, clean(item["title"], self.live), body, self.labels)
        self.state.put(key, {"kind": "mr", "mirror": m, "url": url, "branch": branch, "head": item["head"]})
        self.say(f"created mirror merge request {m} {url} from live merge request {n} (branch {branch})".rstrip())
        return {"status": "created", "mirror": m}

    def replay(self, n: int, comments: str = "none") -> dict:
        key = "replay:" + self.live.ref(n)
        if self._already(key, marker(self.live, n, role="replay")):
            return {"status": "exists"}
        item = self.source.issue(n)
        if item["open"]:
            return self._skip(key, "the issue is open: replay needs a closed issue")
        notes = self.source.comments(n) if comments != "none" else []
        reason = skip_reason(item, notes, self.skip_labels)
        if reason:
            return self._skip(key, reason)
        fix = self.source.fix_of(n)
        if isinstance(fix, str):
            return self._skip(key, fix)
        target = self.mirror.default_branch()
        branch = f"replay/issue-{n}"
        if self.dry_run:
            self.say(f"would revert {fix['sha'][:12]} (live merge request {fix['mr']}) on mirror branch {branch}, "
                     f"open a merge request into {target} and file live issue {n}: {item['title']!r}")
            return {"status": "dry-run"}
        self._clone()
        base = f"origin/{target}"
        rc, _o, _e = self.git(["cat-file", "-e", f"{fix['sha']}^{{commit}}"], cwd=self.workdir, check=False)
        if rc or self.git(["merge-base", "--is-ancestor", fix["sha"], base], cwd=self.workdir, check=False)[0]:
            return self._skip(key, f"the fix {fix['sha'][:12]} is not on the mirror's {target}")
        self.git(["checkout", "-f", "-B", branch, base], cwd=self.workdir)
        # `rev-list --parents` prints the commit and then its parents. Rebase merges were told
        # apart by the source (`fix_of`), so this runs the same way under --dry-run.
        parents = self.git(["rev-list", "--parents", "-n", "1", fix["sha"]], cwd=self.workdir)[1].split()[1:]
        args = ["revert", "--no-edit"] + (["-m", "1"] if len(parents) > 1 else []) + [fix["sha"]]
        rc, out, err = self.git([*self._who(), *args], cwd=self.workdir, check=False)
        if rc and not self._keep_changelog(fix["sha"]):
            conflict = self.git(["diff", "--name-only", "--diff-filter=U"], cwd=self.workdir, check=False)[1].strip()
            self.git(["revert", "--abort"], cwd=self.workdir, check=False)
            if conflict or "CONFLICT" in (out + err):
                return self._skip(key, f"the fix {fix['sha'][:12]} does not revert cleanly")
            return self._skip(key, f"git revert of {fix['sha'][:12]} failed: {(err or out).strip()[:300]}")
        self._push("HEAD", branch)
        mr_body = (f"Reverts the fix of live issue {n} (live merge request {fix['mr']}, commit `{fix['sha']}`), so the crew can fix the issue again on the "
                   f"mirror. Merge this before the crew takes the issue."
                   + footer(self.live, fix["mr"], mr=True, role="replay-revert"))
        rmr, rurl = self._create_mr(branch, target, f"replay: revert fix of #{n}", mr_body, [])
        m, url = self._file(item["title"], item["body"], notes, comments, "replay", n)
        rec = {"kind": "issue", "mirror": m, "url": url, "fix_mr": fix["mr"], "fix_sha": fix["sha"],
               "replay_mr": rmr, "replay_url": rurl}
        self.state.put(key, rec)
        self.say(f"replay of live issue {n}: revert merge request {rmr} {rurl}, issue {m} {url}. "
                 f"Merge {rmr} before the crew takes {m}.")
        return {"status": "created", **rec}

    def compare(self, n: int, crew_mr: int | None = None, post: bool = False) -> dict:
        key = "replay:" + self.live.ref(n)
        rec = self.state.get(key)
        if not rec or rec.get("skipped") or "fix_mr" not in rec:
            raise MirrorError(f"live issue {n} has no replay in {self.state.path}")
        if crew_mr is None:
            cands = [x for x in self.mirror.mrs_for_issue(rec["mirror"]) if x != rec.get("replay_mr")]
            if not cands:
                raise MirrorError(f"no crew merge request for mirror issue {rec['mirror']} yet")
            crew_mr = cands[-1]
            if len(cands) > 1:
                self.say(f"several merge requests for mirror issue {rec['mirror']}: {cands}; comparing {crew_mr}")
        md = compare_markdown(n, f"live merge request {rec['fix_mr']}", self.source.mr_files(rec["fix_mr"]),
                              f"mirror merge request {crew_mr}", self.mirror.mr_files(crew_mr))
        if post and not self.dry_run:
            self.mirror.comment_mr(crew_mr, md)
        self.say(md)
        return {"status": "compared", "crew_mr": crew_mr, "markdown": md}

    # -- batch

    FETCH_CHUNK = 50    # merge request heads per `git fetch`

    def _prefetch(self, mrs: list[dict]) -> set[int]:
        """Fetch the heads of many merge requests with few git fetches; the numbers fetched."""
        if not mrs:
            return set()
        self._clone()
        got = set()
        for i in range(0, len(mrs), self.FETCH_CHUNK):
            chunk = mrs[i:i + self.FETCH_CHUNK]
            specs = [f"+{m['head_ref']}:refs/factory-mirror/mr-{m['number']}" for m in chunk]
            rc, _o, err = self.git(["fetch", "--no-tags", self.live.git_url(), *specs], cwd=self.workdir,
                                   auth=self.source_auth, check=False)
            if rc:
                # One missing head fails the whole fetch: those items fetch one by one in `mr`.
                last = (err or "").strip().splitlines()[-1:]
                if last and self.source_auth and self.source_auth[1]:
                    last = [last[0].replace(self.source_auth[1], "***")]
                self.say(f"batch: fetching {len(chunk)} heads at once failed ({last[0][:200] if last else 'git'}), "
                         "fetching them one by one")
                continue
            got.update(m["number"] for m in chunk)
        _rc, out, _e = self.git(["for-each-ref", "--format=%(objectname) %(refname)", "refs/factory-mirror/"],
                                cwd=self.workdir, check=False)
        heads = {}
        for line in out.splitlines():
            sha, _, ref = line.partition(" ")
            if ref.startswith("refs/factory-mirror/mr-"):
                heads[ref.rsplit("-", 1)[1]] = sha
        for m in mrs:
            if m["number"] in got and not m.get("head"):
                m["head"] = heads.get(str(m["number"]), "")
        return got

    def batch(self, what: str = "all", state: str = "open", limit: int | None = None,
              oldest_first: bool = True, comments: str = "fold") -> dict:
        """Copy a backlog: list, then each item through `issue` / `mr`. Resumable from the state file."""
        started = time.monotonic()
        issues, mrs = self.source.list_items(what, state, oldest_first)
        items = [("issue", i) for i in issues] + [("mr", m) for m in mrs]
        items.sort(key=lambda x: (x[1].get("created") or "", x[1]["number"]), reverse=not oldest_first)
        counts = {k: {"copied": 0, "already": 0, "skipped": 0, "failed": 0} for k in ("issue", "mr")}
        given_up, todo = [], []
        for kind, it in items:
            key = (kind + ":") + self.live.ref(it["number"], mr=kind == "mr")
            rec = self.state.get(key) or {}
            if rec and not rec.get("skipped") and not rec.get("failed"):
                counts[kind]["already"] += 1
            elif rec.get("failed") and int(rec.get("attempts") or 1) >= 2:
                counts[kind]["failed"] += 1
                given_up.append((key, rec["failed"]))
            else:
                todo.append((kind, key, it, rec))
        if limit is not None:
            todo = todo[:limit]
        self.say(f"batch: {len(issues)} issues and {len(mrs)} merge requests listed ({state}), "
                 f"{len(todo)} to copy this run")
        stopped = ""
        try:
            if todo:
                self._markers = self.mirror.markers()
            fetched = set() if self.dry_run else self._prefetch([it for k, _key, it, _r in todo if k == "mr"])
            for kind, key, it, rec in todo:
                n = it["number"]
                try:
                    r = self.issue(n, comments, item=it) if kind == "issue" else self.mr(n, item=it, fetched=n in fetched)
                except RateStop:
                    raise
                except (MirrorError, ForgeError) as e:
                    attempts = int(rec.get("attempts") or 0) + 1 if rec.get("failed") else 1
                    why = str(e)[:300]
                    if not self.dry_run:
                        self.state.put(key, {"failed": why, "attempts": attempts})
                    self.say(f"failed {key}: {why}" + (" (will not be retried)" if attempts >= 2 else
                                                       " (retried on the next run)"))
                    counts[kind]["failed"] += 1
                    if attempts >= 2:
                        given_up.append((key, why))
                    continue
                status = r["status"]
                counts[kind]["copied" if status in ("created", "dry-run") else
                             "already" if status == "exists" else "skipped"] += 1
        except RateStop as e:
            stopped = str(e)
            self.say(f"batch stopped: {stopped}")
        finally:
            self._markers = None
        names = {"issue": "issues", "mr": "merge requests"}
        for kind in ("issue", "mr"):
            c = counts[kind]
            self.say(f"{names[kind]}: {c['copied']} {'would be copied' if self.dry_run else 'copied'}, "
                     f"{c['already']} already on the mirror, {c['skipped']} skipped, {c['failed']} failed")
        for key, why in given_up:
            self.say(f"failed twice, not retried: {key}: {why}")
        calls = ", ".join(f"{name} {m.calls}" for name, m in self.meters.items()) or "not counted"
        slept = sum(m.slept for m in self.meters.values())
        self.say(f"API calls: {calls}; slept {int(slept)}s; took {int(time.monotonic() - started)}s")
        return {"status": "stopped" if stopped else "done", "counts": counts, "given_up": given_up,
                "reason": stopped}


# ---------------------------------------------------------------- CLI


def parse_args(argv):
    p = argparse.ArgumentParser(
        prog="mirror.py",
        description="Copy live work items into the mirror. Items marked confidential or carrying "
                    "a skip label (default: private, confidential), and items whose text matches "
                    "a credential pattern, are skipped; everything else a reader of the live "
                    "project can read through the token is copied, internal (non-system) notes "
                    "included -- so make the mirror project at least as private as the live one.")
    p.add_argument("--source-kind", required=True, choices=("gitlab", "github"))
    p.add_argument("--source-url", required=True)
    p.add_argument("--source-project", required=True)
    p.add_argument("--source-token-env", default="")
    p.add_argument("--mirror-kind", choices=("gitlab", "github"))
    p.add_argument("--mirror-url")
    p.add_argument("--mirror-project", required=True)
    p.add_argument("--mirror-token-env", required=True)
    p.add_argument("--state", default="mirror-state.json")
    p.add_argument("--workdir", default="")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--git-identity", default="", metavar='"NAME <EMAIL>"',
                   help="who commits a replay's revert (default: the environment's, else factory mirror)")
    p.add_argument("--skip-label", action="append", help="default: private, confidential")
    p.add_argument("--label", action="append", default=[], help="label for what is created on the mirror")
    p.add_argument("--comments", choices=("fold", "notes", "none"))
    p.add_argument("--crew-mr", type=int)
    p.add_argument("--post", action="store_true")
    p.add_argument("--what", choices=("issues", "mrs", "all"), default="all", help="batch: what to copy")
    p.add_argument("--items", choices=("open", "closed", "all"), default="open",
                   help="batch: which live items (--state is the state file)")
    p.add_argument("--limit", type=int, help="batch: copy at most this many items this run")
    order = p.add_mutually_exclusive_group()
    order.add_argument("--oldest-first", dest="oldest_first", action="store_true", default=True,
                       help="batch: oldest first (the default)")
    order.add_argument("--newest-first", dest="oldest_first", action="store_false")
    p.add_argument("--max-wait", type=float, help="batch: seconds of rate-limit sleep in total, then stop")
    p.add_argument("command", choices=("issue", "mr", "replay", "compare", "batch"))
    p.add_argument("number", type=int, nargs="?")
    a = p.parse_args(argv)
    if a.command != "batch" and a.number is None:
        p.error(f"{a.command} needs a number")
    if a.limit is not None and a.limit < 0 or a.max_wait is not None and a.max_wait < 0:
        p.error("--limit and --max-wait cannot be negative")
    return a


def main(argv=None, env=None, transport=None, mirror_transport=None, git=None, out=None,
         clock=None, sleep=None) -> int:
    a = parse_args(sys.argv[1:] if argv is None else argv)
    env = os.environ if env is None else env
    out = out or sys.stdout
    live = Live(a.source_kind, a.source_url.rstrip("/"), a.source_project.strip("/"))
    mlive = Live(a.mirror_kind or a.source_kind, (a.mirror_url or a.source_url).rstrip("/"),
                 a.mirror_project.strip("/"))
    src_token = env.get(a.source_token_env, "") if a.source_token_env else ""
    m_token = env.get(a.mirror_token_env, "")
    if not m_token:
        print(f"mirror.py: ${a.mirror_token_env} is empty: the mirror needs a token", file=sys.stderr)
        return 2
    if (live.web.lower(), live.project.lower()) == (mlive.web.lower(), mlive.project.lower()):
        print("mirror.py: the mirror is the live project", file=sys.stderr)
        return 2
    identity = None
    if a.git_identity:
        m = re.fullmatch(r"\s*([^<>]+?)\s*<([^<>\s]+@[^<>\s]+)>\s*", a.git_identity)
        if not m:
            print('mirror.py: --git-identity must be "Name <email>"', file=sys.stderr)
            return 2
        identity = (m.group(1), m.group(2))
    src_rate = RateLimit(transport, max_wait=a.max_wait, clock=clock, sleep=sleep, out=out)
    mir_rate = RateLimit(mirror_transport, clock=clock, sleep=sleep, out=out)
    tool = Tool(live, make_source(live, src_token, src_rate), mlive,
                make_mirror(mlive, m_token, mir_rate), git or Git(), State(a.state),
                source_token=src_token, mirror_token=m_token, workdir=a.workdir, dry_run=a.dry_run,
                skip_labels=a.skip_label if a.skip_label is not None else DEFAULT_SKIP_LABELS,
                labels=a.label, out=out, identity=identity, sleep=sleep)
    tool.meters = {"source": src_rate, "mirror": mir_rate}
    try:
        if a.command == "batch":
            r = tool.batch(a.what, a.items, a.limit, a.oldest_first, a.comments or "fold")
            if r["status"] == "stopped":
                return 3
            return 1 if any(c["failed"] for c in r["counts"].values()) else 0
        if a.command == "issue":
            tool.issue(a.number, a.comments or "fold")
        elif a.command == "mr":
            tool.mr(a.number)
        elif a.command == "replay":
            tool.replay(a.number, a.comments or "none")
        else:
            tool.compare(a.number, a.crew_mr, a.post)
    except (MirrorError, ForgeError) as e:
        msg = str(e)
        for t in (src_token, m_token):
            if t:
                msg = msg.replace(t, "***")
        print(f"mirror.py: {msg}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
