"""Issues plan N5: ``GET /pull/files``, the changed files of one merge request.

The route runs on the setup tests' aiohttp server (the real owner gate). The forges
are faked at their transport: ``gitlab_client._glab_api`` and ``github_client_cli._gh_run``.
Hand-written answers; not verified live on GitLab or GitHub.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from kirocrew_ee.issue_radar.backend import ee_crew_inbox, ee_pull_files, github_client_cli, gitlab_client, provider, routes
from kirocrew_ee.issue_radar.backend.errors import ProviderCliError

from .test_ee_setup_routes import HOST, gw, run  # noqa: F401 - gw is a fixture

GL = f"owner=northwind&repo=storefront&provider=gitlab&host={HOST}"
GH = "owner=octo&repo=shop"
FILES = [{"path": "src/cart/offline.ts", "additions": 120, "deletions": 4},
         {"path": "src/cart/sync.ts", "additions": 31, "deletions": 12},
         {"path": "README.md", "additions": 0, "deletions": 1}]


HEAD = "3f2a9c1e" * 5


def many(n):
    return [{"path": f"src/f{i:03}.py", "additions": i, "deletions": 1} for i in range(n)]


@pytest.fixture
def forges(gw, tmp_path, monkeypatch):  # noqa: F811
    """``gitlab`` / ``github`` hold what each forge answers; ``calls`` what was asked."""
    state = SimpleNamespace(calls=[], error=None, diffs_error=None, diffs=[], patches=[],
                            gitlab={"diffHeadSha": HEAD, "diffStatsSummary": {"fileCount": 3}, "diffStats": FILES},
                            github={"headRefOid": HEAD, "changedFiles": 3, "files": {"nodes": FILES}})

    def glab_api(path, *, host, method="GET", body=None, **_kw):
        if path.endswith("/diffs?per_page=100"):  # the second read, for binary files only
            state.calls.append(("gitlab", path, method, None))
            if state.diffs_error:
                raise state.diffs_error
            return state.diffs
        assert body["query"] == ee_pull_files._GITLAB_QUERY
        state.calls.append(("gitlab", path, method, body["variables"]))
        if state.error:
            raise state.error
        return state.gitlab if "data" in (state.gitlab or {}) or "errors" in (state.gitlab or {}) else {
            "data": {"project": {"mergeRequest": state.gitlab}}}

    def gh_run(argv, *, timeout):
        if argv[2].endswith("/files?per_page=100"):  # the second read, for binary files only
            state.calls.append(("github", *argv[:3]))
            if state.diffs_error:
                return SimpleNamespace(returncode=1, stdout="", stderr="HTTP 502: Bad Gateway")
            return SimpleNamespace(returncode=0, stdout=json.dumps(state.patches), stderr="")
        # -f sends a string, -F a typed value: the number must be an Int for GitHub.
        assert argv[:5] == ["gh", "api", "graphql", "-f", f"query={ee_pull_files._GITHUB_QUERY}"]
        assert argv[5:] == ["-f", argv[6], "-f", argv[8], "-F", argv[10], "--jq", ".data.repository.pullRequest"]
        state.calls.append(("github", *argv[:3], [argv[6], argv[8], argv[10]]))
        if state.error:
            return SimpleNamespace(returncode=1, stdout="", stderr="HTTP 502: Bad Gateway")
        return SimpleNamespace(returncode=0, stdout=json.dumps(state.github), stderr="")

    monkeypatch.setattr(gitlab_client, "_glab_api", glab_api)
    monkeypatch.setattr(github_client_cli, "_gh_run", gh_run)
    monkeypatch.setattr(routes, "_scope", lambda key: tmp_path / "store" / key.provider)
    gw.connected.add((HOST, "northwind", "storefront"))
    gw.connected.add((provider.key_from_parts("octo", "shop").host, "octo", "shop"))
    return state


def get(query, **kw):
    async def flow(call):
        return await call("GET", "/pull/files?" + query, **kw)

    return run(flow)


def test_gitlab_lists_the_files_with_one_forge_call(forges):
    out = get(GL + "&number=58")
    assert out == {"owner": "northwind", "repo": "storefront", "provider": "gitlab", "host": HOST, "number": 58,
                   "head_sha": HEAD, "files": FILES, "more": 0, "from_cache": False}
    assert forges.calls == [("gitlab", "graphql", "POST", {"path": "northwind/storefront", "iid": "58"})]


def test_github_lists_the_files_with_one_forge_call(forges):
    out = get(GH + "&number=12")
    assert (out["files"], out["more"], out["provider"], out["from_cache"]) == (FILES, 0, "github", False)
    assert out["head_sha"] == HEAD
    assert forges.calls == [("github", "gh", "api", "graphql", ["owner=octo", "repo=shop", "number=12"])]


def test_the_list_is_cached_like_the_detail_and_refresh_reads_again(forges, monkeypatch):
    get(GL + "&number=58")
    assert get(GL + "&number=58")["from_cache"] is True and len(forges.calls) == 1
    assert get(GL + "&number=59")["from_cache"] is False  # another merge request, another entry
    assert get(GL + "&number=58&refresh=1")["from_cache"] is False and len(forges.calls) == 3
    monkeypatch.setattr(ee_pull_files.store, "PR_DETAIL_CACHE_TTL_SEC", -1.0)  # the entry is too old
    assert get(GL + "&number=58")["from_cache"] is False


def test_the_queries_ask_for_counts_only_and_fifty_files_at_most():
    assert ee_pull_files._GITHUB_QUERY == (
        "query($owner:String!,$repo:String!,$number:Int!){repository(owner:$owner,name:$repo){"
        "pullRequest(number:$number){headRefOid changedFiles files(first:50){nodes{path additions deletions}}}}}")
    assert ee_pull_files._GITLAB_QUERY == (
        "query($path:ID!,$iid:String!){project(fullPath:$path){mergeRequest(iid:$iid){"
        "diffHeadSha diffStatsSummary{fileCount} diffStats{path additions deletions}}}}")


def test_a_data_directory_that_cannot_be_made_only_skips_the_cache(forges, monkeypatch):
    def no_dir(*_a, **_kw):
        raise OSError("read-only file system")

    monkeypatch.setattr(ee_pull_files.store, "pr_detail_cache_path", no_dir)
    assert get(GL + "&number=58")["files"] == FILES and get(GL + "&number=58")["from_cache"] is False


def test_the_answer_names_the_head_commit_the_list_describes(forges):
    """The card compares it with the head its Approve is pinned to."""
    assert get(GL + "&number=58")["head_sha"] == HEAD
    assert get(GL + "&number=58")["head_sha"] == HEAD  # from the cache too
    new = "b7" * 20
    forges.gitlab = {"diffHeadSha": new, "diffStatsSummary": {"fileCount": 1}, "diffStats": FILES[:1]}
    out = get(GL + "&number=58&refresh=1")
    assert (out["head_sha"], out["files"]) == (new, FILES[:1])
    forges.gitlab = {"diffHeadSha": new, "diffStatsSummary": {"fileCount": 9000}, "diffStats": None}
    out = get(GL + "&number=58&refresh=1")
    assert (out["head_sha"], out["files"], out["code"]) == (new, None, "unlistable")
    for junk in (None, 7, "main", "3F2A" * 10, "abc"):  # not a commit id: no head is claimed
        forges.github = {"headRefOid": junk, "changedFiles": 3, "files": {"nodes": FILES}}
        assert get(GH + "&number=12&refresh=1")["head_sha"] is None
    forges.error = ProviderCliError("glab api failed: 502")
    assert get(GL + "&number=58&refresh=1")["head_sha"] is None


def test_the_first_fifty_files_and_how_many_more(forges):
    forges.gitlab = {"diffStatsSummary": {"fileCount": 73}, "diffStats": many(73)}
    out = get(GL + "&number=58")
    assert out["files"] == many(50) and out["more"] == 23
    forges.github = {"changedFiles": 4000, "files": {"nodes": many(50)}}  # GitHub was asked for 50 only
    out = get(GH + "&number=12")
    assert len(out["files"]) == 50 and out["more"] == 3950


@pytest.mark.parametrize("gitlab,github", [
    ({"diffStatsSummary": {"fileCount": 5200}, "diffStats": None}, {"changedFiles": 5200, "files": None}),
    ({"diffStatsSummary": {"fileCount": 5200}, "diffStats": []}, {"changedFiles": 5200, "files": {"nodes": []}}),
])
def test_a_merge_request_the_forge_cannot_list_answers_null_with_a_code(forges, gitlab, github):
    forges.gitlab, forges.github = gitlab, github
    for query in (GL + "&number=58", GH + "&number=12"):
        out = get(query)
        assert (out["files"], out["more"], out["code"]) == (None, 0, "unlistable") and out["message"]
        assert get(query)["from_cache"] is True  # the forge is not asked again at once


def test_a_merge_request_without_changes_is_an_empty_list(forges):
    forges.gitlab = {"diffStatsSummary": {"fileCount": 0}, "diffStats": []}
    out = get(GL + "&number=58")
    assert (out["files"], out["more"]) == ([], 0) and "code" not in out


@pytest.mark.parametrize("answer", [
    {"errors": [{"message": "complexity"}]}, {"data": {"project": None}}, {"data": {"project": {"mergeRequest": None}}}])
def test_a_forge_that_fails_is_not_an_error_page_and_is_not_cached(forges, answer):
    forges.gitlab = answer
    out = get(GL + "&number=58")
    assert (out["files"], out["code"], out["from_cache"]) == (None, "forge_error", False)
    forges.error = ProviderCliError("glab api failed: 502")
    assert get(GL + "&number=58")["code"] == "forge_error"
    assert get(GH + "&number=12")["code"] == "forge_error"
    forges.error = RuntimeError("/secret/path")
    out = get(GL + "&number=58")
    assert (out["code"], out["message"]) == ("forge_error", "RuntimeError")
    forges.error, forges.gitlab = None, {"diffStatsSummary": {"fileCount": 3}, "diffStats": FILES}
    assert get(GL + "&number=58")["files"] == FILES  # nothing bad was cached


def test_rows_the_forge_sent_malformed_are_left_out_or_counted_as_zero(forges):
    forges.gitlab = {"diffStatsSummary": {"fileCount": 3}, "diffStats": [
        {"path": "a.py", "additions": None, "deletions": "7"}, {"path": ""}, "junk", {"additions": 1}]}
    out = get(GL + "&number=58")
    assert out["files"] == [{"path": "a.py", "additions": 0, "deletions": 0}] and out["more"] == 2


def test_another_forge_is_not_supported(forges):
    key = provider.RepoKey(provider=provider.AZURE, host="dev.azure.com", owner="contoso/Widgets", repo="ledger")
    out = ee_pull_files.pull_files(key, 5)
    assert (out["files"], out["code"]) == (None, "not_supported") and forges.calls == []


@pytest.mark.parametrize("caller", ["crew", "app", "allowlisted-channel-user"])
def test_only_the_owner_reads_the_files(forges, caller):
    out = get(GL + "&number=58", caller=caller, status=403)
    assert "owner_only" in (out.get("code"), out.get("error")) and forges.calls == []
    assert ("GET", "/pull/files") not in set(ee_crew_inbox.ROUTES)


def test_an_agent_session_acting_for_the_owner_is_refused(forges):
    import asyncio

    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer

    from kirocrew_ee.issue_radar.backend import ee_setup_routes

    from .test_ee_setup_routes import BASE, OWNER

    @web.middleware
    async def as_agent(request, handler):
        request["user"], request["app"], request["kirocrew_agent_session"] = OWNER, "", "crew-c_1"
        return await handler(request)

    async def main():
        app = web.Application(middlewares=[as_agent])
        app["state"] = SimpleNamespace(owner_id=OWNER)
        ee_setup_routes.register_routes(app)
        async with TestClient(TestServer(app)) as client:
            resp = await client.get(f"{BASE}/pull/files?{GL}&number=58")
            return resp.status, await resp.json()

    status, out = asyncio.run(main())
    assert (status, out["error"]) == (403, "owner_only") and forges.calls == []


@pytest.mark.parametrize("query,status,code", [
    (GL, 400, "bad_request"), (GL + "&number=x", 400, "bad_request"), (GL + "&number=0", 400, "bad_request"),
    (GL + "&number=99999999999999999999", 400, "bad_request"), ("repo=storefront&number=1", 400, "bad_request"),
    (f"owner=northwind&repo=other&provider=gitlab&host={HOST}&number=1", 404, "repo_not_connected"),
])
def test_a_bad_request_or_an_unconnected_repository_asks_no_forge(forges, query, status, code):
    assert get(query, status=status)["error"] == code and forges.calls == []


# ---------------------------------------------------------------- binary files (#53)

PYC = {"path": "__pycache__/calc.cpython-39.pyc", "additions": 0, "deletions": 0}
EMPTY = {"path": "pkg/__init__.py", "additions": 0, "deletions": 0}
WITH_BINARY = [*FILES[:2], PYC, EMPTY]


def test_gitlab_marks_a_binary_file_from_its_diff(forges):
    # GitLab's REST diff of a binary file is "Binary files ... differ"; an empty file's is "".
    forges.gitlab = {"diffHeadSha": HEAD, "diffStatsSummary": {"fileCount": 4}, "diffStats": WITH_BINARY}
    forges.diffs = [{"new_path": FILES[0]["path"], "diff": "@@ -1 +1 @@\n"},
                    {"new_path": PYC["path"], "diff": f"Binary files /dev/null and b/{PYC['path']} differ\n"},
                    {"new_path": EMPTY["path"], "diff": ""}]
    out = get(GL + "&number=58")
    assert out["files"] == [*FILES[:2], {**PYC, "binary": True}, EMPTY]
    assert [c[1] for c in forges.calls] == ["graphql", "projects/northwind%2Fstorefront/merge_requests/58/diffs?per_page=100"]
    assert get(GL + "&number=58")["files"][2]["binary"] is True  # kept with the list


def test_github_marks_a_binary_file_by_its_missing_patch(forges):
    # No patch: a binary file, or an empty one (the empty blob), a rename or a removal.
    forges.github = {"headRefOid": HEAD, "changedFiles": 4, "files": {"nodes": WITH_BINARY}}
    forges.patches = [{"filename": FILES[0]["path"], "status": "modified", "sha": "1" * 40, "has_patch": True},
                      {"filename": PYC["path"], "status": "added", "sha": "2" * 40, "has_patch": False},
                      {"filename": EMPTY["path"], "status": "added", "sha": ee_pull_files.EMPTY_BLOB, "has_patch": False}]
    out = get(GH + "&number=12")
    assert out["files"] == [*FILES[:2], {**PYC, "binary": True}, EMPTY]
    assert forges.calls[1] == ("github", "gh", "api", "repos/octo/shop/pulls/12/files?per_page=100")
    for status in ("renamed", "removed", "changed", "copied"):  # "changed": a mode-only change, no patch
        forges.patches[1]["status"] = status
        assert "binary" not in get(GH + "&number=12&refresh=1")["files"][2], status
    forges.patches[1]["status"] = "modified"
    assert get(GH + "&number=12&refresh=1")["files"][2]["binary"] is True


def test_a_change_with_lines_in_every_file_costs_one_call(forges):
    get(GL + "&number=58")
    get(GH + "&number=12")
    assert [c[0] for c in forges.calls] == ["gitlab", "github"]


def test_a_file_with_lines_is_never_marked_binary(forges):
    # The second read can name any path: only a +0 -0 row of the list takes the mark.
    forges.gitlab = {"diffStatsSummary": {"fileCount": 4}, "diffStats": WITH_BINARY}
    forges.diffs = [{"new_path": f["path"], "diff": "Binary files a and b differ\n"} for f in WITH_BINARY]
    out = get(GL + "&number=58")
    assert [f.get("binary", False) for f in out["files"]] == [False, False, True, True]


@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_a_failed_second_read_leaves_the_list_without_marks(forges, kind):
    forges.gitlab = {"diffHeadSha": HEAD, "diffStatsSummary": {"fileCount": 4}, "diffStats": WITH_BINARY}
    forges.github = {"headRefOid": HEAD, "changedFiles": 4, "files": {"nodes": WITH_BINARY}}
    forges.diffs_error = ProviderCliError("glab api failed: 502")
    out = get((GL + "&number=58") if kind == "gitlab" else (GH + "&number=12"))
    assert out["files"] == WITH_BINARY and "code" not in out
    forges.diffs_error, forges.diffs = None, "not a list"
    assert get(GL + "&number=58&refresh=1")["files"] == WITH_BINARY
