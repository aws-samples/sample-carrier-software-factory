"""The changed files of one merge request, for the Approve card.

``GET /pull/files?owner=&repo=[&provider=&host=]&number=[&refresh=1]`` answers::

    {owner, repo, provider, host, number,
     head_sha: str | null,                            # the commit the list describes
     files: [{path, additions, deletions, binary?: true}] | null,   # the first MAX_FILES
     more: int,                                       # files not in the list
     code?: "unlistable" | "forge_error" | "not_supported", message?: str,
     from_cache: bool}

Owner only (``ee_setup_routes._gate``), not an agent route. ONE forge call per
merge request: a GraphQL read that gives the per-file counts and the total without
the diff text. Cached per merge request for as long as its detail is
(``store.PR_DETAIL_CACHE_TTL_SEC``); a forge failure is not cached.

``binary`` (#53): a binary file counts no lines, so only a listed file with
``+0 -0`` can be one. When there is such a file, ONE more call reads the first
page of the change's files: GitLab says ``Binary files ... differ`` in its diff,
GitHub sends no ``patch`` for it (and for an empty file, told apart by the empty
blob's id). A failed second call only leaves the marks out.

A merge request whose files cannot be listed is not an error page: the answer is
200 with ``files: null`` and a ``code``.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from functools import partial
from pathlib import Path
from typing import Any

from aiohttp import web

from . import ee_setup_routes, github_client_cli, gitlab_client, provider, routes, store
from .errors import ProviderCliError

logger = logging.getLogger(__name__)

#: Files listed per merge request; the rest is the count ``more``.
MAX_FILES = 50

_GITHUB_QUERY = (
    "query($owner:String!,$repo:String!,$number:Int!){repository(owner:$owner,name:$repo){"
    f"pullRequest(number:$number){{headRefOid changedFiles files(first:{MAX_FILES}){{nodes{{path additions deletions}}}}}}}}}}"
)
# diffStats has no paging: it is every file's counts, without the diff text.
_GITLAB_QUERY = (
    "query($path:ID!,$iid:String!){project(fullPath:$path){mergeRequest(iid:$iid){"
    "diffHeadSha diffStatsSummary{fileCount} diffStats{path additions deletions}}}}"
)


def _count(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0


def _sha(value: Any) -> str | None:
    """The head commit the forge says the list describes, or ``None``."""
    return value if isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40,64}", value) else None


def _listed(rows: Any, total: Any) -> dict[str, Any]:
    """The answer's ``files`` and ``more`` from the forge's rows and its file count."""
    if not isinstance(rows, list):
        return {"files": None, "more": 0, "code": "unlistable",
                "message": "the code host gives no file list for this merge request"}
    files = [{"path": r["path"], "additions": _count(r.get("additions")), "deletions": _count(r.get("deletions"))}
             for r in rows if isinstance(r, dict) and isinstance(r.get("path"), str) and r["path"]]
    if not files and _count(total):
        return {"files": None, "more": 0, "code": "unlistable",
                "message": "the code host gives no file list for this merge request"}
    return {"files": files[:MAX_FILES], "more": max(_count(total), len(files)) - len(files[:MAX_FILES])}


#: Git's id of the empty blob: an empty file sends no patch either, and is not binary.
EMPTY_BLOB = "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"


def _no_lines(out: dict[str, Any]) -> set[str]:
    """The listed paths with ``+0 -0``: the only ones that can be binary."""
    return {f["path"] for f in out.get("files") or [] if not f["additions"] and not f["deletions"]}


def _github_binary(key: provider.RepoKey, number: int) -> set[str]:
    argv = ["gh", "api", f"repos/{key.owner}/{key.repo}/pulls/{int(number)}/files?per_page=100",
            "--jq", "[.[] | {filename, status, sha, has_patch: has(\"patch\")}]"]
    proc = github_client_cli._gh_run(argv, timeout=github_client_cli.GH_TIMEOUT_SEC)
    if proc.returncode != 0:
        raise ProviderCliError(f"gh api (changed files' patches) failed (exit {proc.returncode})")
    rows = json.loads((proc.stdout or "").strip() or "[]")
    return {r["filename"] for r in rows if isinstance(r, dict) and isinstance(r.get("filename"), str)
            and r.get("has_patch") is False and r.get("status") in ("added", "modified")
            and r.get("sha") != EMPTY_BLOB}


def _gitlab_binary(key: provider.RepoKey, number: int) -> set[str]:
    rows = gitlab_client._glab_api(
        f"projects/{gitlab_client.project_path(key.owner, key.repo)}/merge_requests/{int(number)}/diffs?per_page=100",
        host=key.host)
    if not isinstance(rows, list):
        raise ProviderCliError("the code host gave no diffs for the changed files")
    return {r["new_path"] for r in rows if isinstance(r, dict) and isinstance(r.get("new_path"), str)
            and isinstance(r.get("diff"), str) and r["diff"].startswith("Binary files ")}


def _mark_binary(key: provider.RepoKey, number: int, out: dict[str, Any]) -> dict[str, Any]:
    """*out* with ``binary: true`` on its binary files; one forge call, only when needed."""
    maybe = _no_lines(out)
    if not maybe:
        return out
    read = {provider.GITHUB: _github_binary, provider.GITLAB: _gitlab_binary}[key.provider]
    try:
        binary = read(key, number) & maybe
    except Exception as exc:  # noqa: BLE001 - the list stands without the marks
        logger.info("issue-radar-ee: binary files of %s#%s not read: %s", key.slug, number, type(exc).__name__)
        return out
    return {**out, "files": [{**f, "binary": True} if f["path"] in binary else f for f in out["files"]]}


def _github(key: provider.RepoKey, number: int) -> dict[str, Any]:
    argv = ["gh", "api", "graphql", "-f", f"query={_GITHUB_QUERY}", "-f", f"owner={key.owner}",
            "-f", f"repo={key.repo}", "-F", f"number={int(number)}", "--jq", ".data.repository.pullRequest"]
    proc = github_client_cli._gh_run(argv, timeout=github_client_cli.GH_TIMEOUT_SEC)
    if proc.returncode != 0:
        tail = github_client_cli._stderr_tail(proc)
        github_client_cli._raise_if_auth_failure(tail)
        raise ProviderCliError(f"gh api graphql (changed files) failed (exit {proc.returncode}): {tail}")
    try:
        pull = json.loads((proc.stdout or "").strip() or "null")
    except json.JSONDecodeError:
        raise ProviderCliError("gh returned unexpected output for the changed files") from None
    if not isinstance(pull, dict):
        raise ProviderCliError(f"{key.slug}#{number} is not a pull request the code host shows")
    return {"head_sha": _sha(pull.get("headRefOid")),
            **_listed((pull.get("files") or {}).get("nodes"), pull.get("changedFiles"))}


def _gitlab(key: provider.RepoKey, number: int) -> dict[str, Any]:
    out = gitlab_client._glab_api(
        "graphql", host=key.host, method="POST",
        body={"query": _GITLAB_QUERY, "variables": {"path": f"{key.owner}/{key.repo}", "iid": str(int(number))}})
    if not isinstance(out, dict) or out.get("errors"):
        raise ProviderCliError("the code host refused the changed-files query")
    mr = ((out.get("data") or {}).get("project") or {}).get("mergeRequest")
    if not isinstance(mr, dict):
        raise ProviderCliError(f"{key.slug}!{number} is not a merge request the code host shows")
    return {"head_sha": _sha(mr.get("diffHeadSha")),
            **_listed(mr.get("diffStats"), (mr.get("diffStatsSummary") or {}).get("fileCount"))}


def _cache_path(key: provider.RepoKey, number: int) -> Path | None:
    """Next to the merge request's detail cache; ``None`` when the data directory
    cannot be made, and the answer is then not cached."""
    try:
        detail = store.pr_detail_cache_path(key.owner, key.repo, number, routes._scope(key))
    except OSError:
        return None
    return detail.with_name(f"pull-{int(number)}-files.json")


def pull_files(key: provider.RepoKey, number: int, *, refresh: bool = False) -> dict[str, Any]:
    """``{files, more[, code, message], from_cache}`` for one merge request."""
    path = _cache_path(key, number)
    if path is not None and not refresh:
        try:
            if time.time() - path.stat().st_mtime <= store.PR_DETAIL_CACHE_TTL_SEC:
                cached = json.loads(path.read_text("utf-8"))
                if isinstance(cached, dict) and "files" in cached and "head_sha" in cached:
                    return {**cached, "from_cache": True}
        except (OSError, ValueError):
            pass  # no cache, or one that cannot be read: ask the forge
    read = {provider.GITHUB: _github, provider.GITLAB: _gitlab}.get(key.provider)
    if read is None:
        return {"head_sha": None, "files": None, "more": 0, "code": "not_supported",
                "message": "changed files are listed for GitHub and GitLab only", "from_cache": False}
    try:
        out = _mark_binary(key, number, read(key, number))
    except Exception as exc:  # noqa: BLE001 - the card shows "not listed", never an error page
        # A forge error's text is the client's own; anything else is named by its type only.
        text = str(exc)[:300] if isinstance(exc, ProviderCliError) else type(exc).__name__
        logger.warning("issue-radar-ee: changed files of %s#%s not read: %s", key.slug, number, text)
        return {"head_sha": None, "files": None, "more": 0, "code": "forge_error", "message": text,
                "from_cache": False}
    try:
        if path is not None:
            store.atomic_write(path, json.dumps(out))
    except OSError:
        logger.debug("issue-radar-ee: changed-files cache not written", exc_info=True)
    return {**out, "from_cache": False}


async def handle(request: web.Request) -> web.Response:
    denied = await ee_setup_routes._gate(request, "pull_files")
    if denied is not None:
        return denied
    key = routes._key_from_request(request)
    raw = (request.query.get("number") or "").strip()
    if not key.owner or not key.repo or not raw:
        return ee_setup_routes._err(400, "bad_request", "owner, repo and number are required")
    number, bad = routes._parse_item_number(raw)
    if bad is not None:
        return ee_setup_routes._err(400, "bad_request", "number must be a positive integer")
    if not await asyncio.to_thread(routes._connected, key):
        return ee_setup_routes._err(404, "repo_not_connected", f"{key.slug} is not connected")
    out = await asyncio.to_thread(partial(pull_files, key, number, refresh=request.query.get("refresh") == "1"))
    return web.json_response({**routes._identity(key), "number": number, **out})
