"""``carrier upgrade [NAME] --head [--force]`` (#609, #575): the newest green commit of the
default branch on a gateway, with no release.

1. :func:`newest_green` asks the person's own ``glab`` (GitLab) or ``gh`` (GitHub), as they are
   signed in in this terminal, for the default branch's recent commits and their pipeline state,
   and takes the newest whose pipeline passed. ``carrier`` keeps no token and stores nothing (the
   owner's choice A on #609). A head whose pipeline runs or failed is not taken: the line names
   the commit taken instead and how many commits behind the head it is. A CLI that is missing,
   not signed in or does not answer stops it, and the line names ``--commit <full sha>``.
2. :func:`plan_lines`: what it will do, before anything changes: the commit, its date and
   subject line, and how many commits after what the home runs it is.
3. ``uv tool install --python 3.12 --force "git+<address>@<sha>#subdirectory=carrier"``, then ``carrier skill``,
   then the new ``carrier``'s ``upgrade NAME --commit <sha>`` with the same mode: the check, the
   bundle built on this machine, ``install.sh factory upgrade`` and the end check, unchanged.
4. A home that already runs that commit is left as it is.

The default branch and the code host are read with ``git ls-remote`` over ssh, as the rest of
``carrier`` reads them; a machine that cannot reach the code host over ssh cannot install
``carrier`` with uv either, and is told so.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import urllib.parse
from dataclasses import dataclass

from carrier import carried as C

#: How many of the default branch's newest commits are looked at for a green one.
LOOK_BACK = 50
#: The pipeline states that are a green pipeline.
GREEN = {"success"}
#: The states a pipeline may still leave.
RUNNING = {"created", "waiting_for_resource", "preparing", "pending", "running", "scheduled", "manual",
           "queued", "in_progress", "requested", "waiting"}


class Unreadable(Exception):
    """The pipelines cannot be read: the line names ``--commit <full sha>``."""


@dataclass(frozen=True)
class Host:
    kind: str        # "gitlab" | "github"
    host: str        # the code host's name, as glab --hostname / gh --hostname take it
    project: str     # group/sub/repo or owner/repo


@dataclass(frozen=True)
class Green:
    sha: str
    date: str
    subject: str
    behind: int          # commits between the head and this one (0: the head itself)
    head: str            # the head's sha
    head_state: str      # the head's pipeline state ("success" when it is the one taken)


def host_of(url: str) -> Host:
    """The code host of ``ssh://git@host[:port]/group/repo(.git)`` (what uv wrote) or ``git@host:group/repo``."""
    if "://" in url:
        u = urllib.parse.urlsplit(url)
        host, path = (u.hostname or ""), u.path
    else:
        m = re.match(r"^[^@]+@([^:]+):(.*)$", url)
        if not m:
            raise Unreadable(f"the address {url} names no code host")
        host, path = m.group(1), m.group(2)
    path = path.strip("/")
    path = path[:-4] if path.endswith(".git") else path
    if not host or "/" not in path:
        raise Unreadable(f"the address {url} names no project")
    kind = "github" if "github" in host.lower() else "gitlab"
    return Host(kind, host.lower(), path)


def _cli(kind: str) -> str:
    return "gh" if kind == "github" else "glab"


def _api(host: Host, path: str, runner=subprocess.run):
    """One GET of the code host's API through the person's own CLI; the parsed JSON."""
    tool = _cli(host.kind)
    if runner is subprocess.run and shutil.which(tool) is None:
        raise Unreadable(f"{tool} is not on PATH, so the pipelines of {host.project} cannot be read")
    try:
        r = runner([tool, "api", "--hostname", host.host, path], capture_output=True, text=True, timeout=120,
                   env={**os.environ, "GLAB_NO_PROMPT": "1", "GH_PROMPT_DISABLED": "1"})
    except subprocess.TimeoutExpired:
        raise Unreadable(f"{tool} api gave no answer for {host.project} within 120 s") from None
    except OSError as e:
        raise Unreadable(f"{tool} could not be run ({e})") from None
    if r.returncode != 0:
        last = ((r.stderr or r.stdout or "").strip().splitlines() or [f"{tool} api ended with {r.returncode}"])[-1]
        raise Unreadable(f"{tool} api could not read {host.project} ({last[:200]}); sign in with "
                         f"`{tool} auth login --hostname {host.host}`")
    out = r.stdout
    # A wrapper may print a line of its own first: the answer starts at the first [ or {.
    at = min([i for i in (out.find("["), out.find("{")) if i >= 0], default=-1)
    try:
        return json.loads(out[at:]) if at >= 0 else None
    except ValueError:
        raise Unreadable(f"{tool} api gave no JSON for {host.project}") from None


def _gitlab_commits(host: Host, branch: str, runner) -> list[tuple[str, str, str, str]]:
    """(sha, date, subject, state) of the branch's newest commits, newest first; the state is that
    of the commit's newest pipeline on the branch ("" when it has none)."""
    p = urllib.parse.quote(host.project, safe="")
    b = urllib.parse.quote(branch, safe="")
    commits = _api(host, f"projects/{p}/repository/commits?ref_name={b}&per_page={LOOK_BACK}", runner) or []
    pipes = _api(host, f"projects/{p}/pipelines?ref={b}&per_page=100&order_by=id&sort=desc", runner) or []
    state: dict[str, str] = {}
    for pl in pipes if isinstance(pipes, list) else []:
        if isinstance(pl, dict) and pl.get("sha") and pl["sha"] not in state:
            state[pl["sha"]] = str(pl.get("status") or "")
    return [(c["id"], str(c.get("committed_date") or c.get("created_at") or ""), str(c.get("title") or ""),
             state.get(c["id"], "")) for c in commits if isinstance(c, dict) and c.get("id")]


def _github_commits(host: Host, branch: str, runner) -> list[tuple[str, str, str, str]]:
    commits = _api(host, f"repos/{host.project}/commits?sha={urllib.parse.quote(branch, safe='')}"
                         f"&per_page={LOOK_BACK}", runner) or []
    out = []
    for c in commits if isinstance(commits, list) else []:
        if not isinstance(c, dict) or not c.get("sha"):
            continue
        info = c.get("commit") or {}
        out.append((c["sha"], str((info.get("committer") or {}).get("date") or ""),
                    str(info.get("message") or "").split("\n", 1)[0], None))
    return out  # type: ignore[return-value]


def _github_state(host: Host, sha: str, runner) -> str:
    """success, running or failed: the commit's check runs (all ended well: success)."""
    runs = (_api(host, f"repos/{host.project}/commits/{sha}/check-runs?per_page=100", runner) or {}).get("check_runs") or []
    if not runs:
        return ""
    if any(r.get("status") != "completed" for r in runs):
        return "running"
    ok = {"success", "neutral", "skipped"}
    return "success" if all(r.get("conclusion") in ok for r in runs) else "failed"


def newest_green(url: str, branch: str, runner=subprocess.run) -> Green:
    """The newest commit of *branch* whose pipeline passed. Raises :class:`Unreadable`."""
    host = host_of(url)
    if host.kind == "github":
        rows = _github_commits(host, branch, runner)
    else:
        rows = _gitlab_commits(host, branch, runner)
    if not rows:
        raise Unreadable(f"no commit of {branch} could be read from {host.project}")
    head_state = None
    for i, (sha, date, subject, state) in enumerate(rows):
        if state is None:
            state = _github_state(host, sha, runner)
        if i == 0:
            head_state = state
        if state in GREEN:
            return Green(sha, date, subject, i, rows[0][0], head_state or "")
    raise Unreadable(f"none of the newest {len(rows)} commits of {branch} has a green pipeline")


def ahead_of(url: str, base: str, sha: str, runner=subprocess.run) -> int | None:
    """How many commits *sha* is after *base* (a tag or a commit), or None when it cannot be read."""
    host = host_of(url)
    try:
        if host.kind == "github":
            doc = _api(host, f"repos/{host.project}/compare/{urllib.parse.quote(base, safe='')}...{sha}", runner) or {}
            return int(doc.get("ahead_by")) if isinstance(doc.get("ahead_by"), int) else None
        p = urllib.parse.quote(host.project, safe="")
        doc = _api(host, f"projects/{p}/repository/compare?from={urllib.parse.quote(base, safe='')}&to={sha}", runner) or {}
        return len(doc.get("commits") or []) if isinstance(doc, dict) else None
    except Unreadable:
        return None


def head_state_line(g: Green, branch: str) -> str | None:
    """The line said when the head itself is not the commit taken."""
    if g.behind == 0:
        return None
    why = {"": "has no pipeline", "failed": "failed"}.get(g.head_state, f"is {g.head_state}")
    if g.head_state in RUNNING:
        why = "still runs"
    return (f"the head of {branch}, {g.head[:12]}, is not taken: its pipeline {why}; taking {g.sha[:12]}, "
            f"{g.behind} commit{'s' if g.behind != 1 else ''} behind the head, the newest with a green pipeline")


def runs_commit(runs: str) -> str | None:
    """The short commit a home's release names when it is a build of one commit (``stand-<commit12>``)."""
    m = re.match(r"^stand-([0-9a-f]{12})$", runs or "")
    return m.group(1) if m else None


def install_line(url: str, sha: str) -> list[str]:
    """The one line at that commit, as a command."""
    return ["uv", "tool", "install", "--python", "3.12", "--force", f"git+{url}@{sha}#subdirectory=carrier"]


def ssh_ok(url: str, runner=subprocess.run) -> str | None:
    """None when ``git ls-remote`` reaches the code host over ssh; else why not, in one line."""
    try:
        r = runner(["git", "ls-remote", "--symref", url, "HEAD"], capture_output=True, text=True, timeout=60,
                   env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    except (OSError, subprocess.TimeoutExpired) as e:
        return str(e)
    if r.returncode != 0:
        lines = (r.stderr or r.stdout or "").strip().splitlines()
        return lines[-1] if lines else f"git ls-remote ended with {r.returncode}"
    return None


def default_branch(url: str, runner=subprocess.run) -> str:
    try:
        r = runner(["git", "ls-remote", "--symref", url, "HEAD"], capture_output=True, text=True, timeout=60,
                   env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    except (OSError, subprocess.TimeoutExpired) as e:
        raise C.Refused("not_on_default_branch", f"the default branch of {url} could not be read ({e})") from None
    head = next((ln.split()[1] for ln in (r.stdout or "").splitlines()
                 if ln.startswith("ref: ") and ln.endswith("\tHEAD")), None)
    if r.returncode != 0 or not head or not head.startswith("refs/heads/"):
        raise C.Refused("not_on_default_branch", f"the default branch of {url} could not be read")
    return head[len("refs/heads/"):]
