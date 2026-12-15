"""The forge reads behind judging a route (#345), on recorded GitHub and GitLab
answers: an edit is told from a reaction on each forge, the parents are asked for by
label, a missing issue is told from a failed read, and the route labels are written (#439)."""

import pytest

from kirocrew_ee.issue_radar.backend import github_client_cli, gitlab_client, provider, route_forge

# GitHub, live 2026-11-25 (design ref 24): a reaction leaves updated_at alone, an edit moves it.
GH_COMMENTS = [
    {"id": 11, "author": "masha", "created_at": "2026-11-25T10:00:00Z", "updated_at": "2026-11-25T10:00:00Z",
     "body": "<!-- factory-route -->\nwith a reaction"},
    {"id": 12, "author": "masha", "created_at": "2026-11-25T10:01:00Z", "updated_at": "2026-11-25T10:05:00Z",
     "body": "<!-- factory-route -->\nedited"},
]
# GitLab, live 2026-11-25: a reaction moves the REST note's updated_at, but GraphQL's
# lastEditedBy stays empty; an edit names the editor.
GL_NOTES = {"data": {"project": {"issue": {"notes": {
    "nodes": [
        {"id": "gid://gitlab/Note/22", "body": "<!-- factory-route -->\nedited", "system": False,
         "createdAt": "2026-11-25T10:01:00Z", "author": {"username": "masha"}, "lastEditedBy": {"username": "masha"}},
        {"id": "gid://gitlab/DiscussionNote/21", "body": "<!-- factory-route -->\nwith a reaction", "system": False,
         "createdAt": "2026-11-25T10:00:00Z", "author": {"username": "masha"}, "lastEditedBy": None},
        {"id": "gid://gitlab/Note/23", "body": "added ~route: parent", "system": True,
         "createdAt": "2026-11-25T10:02:00Z", "author": {"username": "masha"}, "lastEditedBy": None},
    ],
    "pageInfo": {"hasNextPage": False, "endCursor": None}}}}}}


def github():
    return route_forge.for_repo(provider.key_from_parts("o", "r", "github", "github.com"))


def gitlab():
    return route_forge.for_repo(provider.key_from_parts("o", "r", "gitlab", "gitlab.example"))


def test_github_tells_an_edit_from_a_reaction(monkeypatch):
    calls = []
    monkeypatch.setattr(github_client_cli, "_run_gh_api",
                        lambda path, jq, **kw: calls.append(path) or [dict(c) for c in GH_COMMENTS])
    comments = github().comments(300)
    assert [(c["id"], c["edited"]) for c in comments] == [(11, False), (12, True)]
    assert calls == ["repos/o/r/issues/300/comments?per_page=100"]


def test_gitlab_tells_an_edit_from_a_reaction(monkeypatch):
    bodies = []
    monkeypatch.setattr(gitlab_client, "_glab_api", lambda path, **kw: bodies.append((path, kw)) or GL_NOTES)
    comments = gitlab().comments(300)
    assert [(c["id"], c["author"], c["edited"]) for c in comments] == [(21, "masha", False), (22, "masha", True)]
    path, kw = bodies[0]
    assert path == "graphql" and kw["method"] == "POST" and kw["host"] == "gitlab.example"
    assert kw["body"]["variables"] == {"path": "o/r", "iid": "300", "after": None}


def test_the_parents_are_asked_for_by_label(monkeypatch):
    seen = []
    monkeypatch.setattr(github_client_cli, "_run_gh_api",
                        lambda path, jq, **kw: seen.append((path, jq)) or [{"number": 300}, {"number": 9}])
    monkeypatch.setattr(gitlab_client, "_glab_api", lambda path, **kw: seen.append((path, kw)) or [{"iid": 300}])
    assert github().parents() == [9, 300]
    assert gitlab().parents() == [300]
    assert seen[0][0] == "repos/o/r/issues?state=open&labels=route%3A%20parent&per_page=100"
    assert "select(.pull_request == null)" in seen[0][1]
    assert seen[1] == ("projects/o%2Fr/issues?state=opened&labels=route%3A%20parent",
                       {"host": "gitlab.example", "paginate": True})


def test_the_open_issues_that_carry_a_label_are_asked_for_by_that_label(monkeypatch):
    """#347: the walk counts the open issues that carry ``route: waiting``, asked for as the parents are."""
    seen = []
    monkeypatch.setattr(github_client_cli, "_run_gh_api",
                        lambda path, jq, **kw: seen.append((path, jq)) or [{"number": 304}, {"number": 302}])
    monkeypatch.setattr(gitlab_client, "_glab_api", lambda path, **kw: seen.append((path, kw)) or [{"iid": 303}])
    assert github().labelled("route: waiting") == [302, 304]
    assert gitlab().labelled("route: waiting") == [303]
    assert seen[0][0] == "repos/o/r/issues?state=open&labels=route%3A%20waiting&per_page=100"
    assert "select(.pull_request == null)" in seen[0][1]
    assert seen[1][0] == "projects/o%2Fr/issues?state=opened&labels=route%3A%20waiting"
    monkeypatch.setattr(github_client_cli, "_run_gh_api", lambda path, jq, **kw: (_ for _ in ()).throw(OSError("502")))
    with pytest.raises(route_forge.ForgeReadFailed):
        github().labelled("route: waiting")


def test_the_issues_a_merge_request_closes_are_gitlab_s_own_and_github_links_none(monkeypatch):
    """#522: the merger's reading on GitLab (``closes_issues``); GitHub's merger reads the description only."""
    seen = []
    monkeypatch.setattr(gitlab_client, "_glab_api", lambda path, **kw: seen.append((path, kw)) or [{"iid": 8}, {"iid": 3}])
    assert gitlab().closing(10) == [3, 8]
    assert seen == [("projects/o%2Fr/merge_requests/10/closes_issues", {"host": "gitlab.example", "paginate": True})]
    assert github().closing(10) is None
    monkeypatch.setattr(gitlab_client, "_glab_api", lambda path, **kw: (_ for _ in ()).throw(OSError("502")))
    with pytest.raises(route_forge.ForgeReadFailed):
        gitlab().closing(10)


def test_an_issue_is_read_and_a_missing_one_is_told_from_a_failure(monkeypatch):
    answers = {"repos/o/r/issues/301": [{"state": "closed", "labels": ["T2"], "is_pr": False}],
               "repos/o/r/issues/302": [{"state": "open", "labels": [], "is_pr": True}]}

    def gh(path, jq, **kw):
        if path in answers:
            return answers[path]
        if path.endswith("/404"):
            raise github_client_cli.GhCliError("gh api repos/o/r/issues/404 failed (exit 1): gh: Not Found (HTTP 404)")
        if path.endswith("/501"):  # a 404 in the text that is not the answer's status
            raise github_client_cli.GhCliError("gh api repos/o/r/issues/404 failed (exit 1): not found in cache")
        raise github_client_cli.GhCliError("gh api failed (exit 1): HTTP 502")

    monkeypatch.setattr(github_client_cli, "_run_gh_api", gh)
    forge = github()
    assert forge.issue(301) == {"state": "closed", "labels": ["T2"], "is_pr": False}
    assert forge.issue(302)["is_pr"] is True
    assert forge.issue(404) is None
    for number in (500, 501):
        with pytest.raises(route_forge.ForgeReadFailed):
            forge.issue(number)
    def missing(path, **kw):
        raise gitlab_client.ProviderCliError("glab api projects/o%2Fr/issues/8 failed (exit 1): 404 Not Found")

    monkeypatch.setattr(gitlab_client, "_glab_api", missing)
    assert gitlab().issue(8) is None
    monkeypatch.setattr(gitlab_client, "_glab_api", lambda path, **kw: {"iid": 7, "state": "opened",
                                                                       "labels": ["route: parent"]})
    assert gitlab().issue(7) == {"state": "open", "labels": ["route: parent"], "is_pr": False}


def test_a_forge_without_routes():
    assert route_forge.for_repo(provider.key_from_parts("o", "r", "azure", "dev.azure.com")) is None


def test_gitlab_refuses_to_judge_from_a_part_of_the_comments(monkeypatch):
    page = {"data": {"project": {"issue": {"notes": {
        "nodes": [], "pageInfo": {"hasNextPage": True, "endCursor": "next"}}}}}}
    calls = []
    monkeypatch.setattr(gitlab_client, "_glab_api", lambda path, **kw: calls.append(1) or page)
    with pytest.raises(route_forge.ForgeReadFailed):
        gitlab().comments(300)
    assert len(calls) == route_forge.MAX_COMMENT_PAGES


def test_a_repository_whose_issues_are_in_another_tracker_has_no_routes(monkeypatch):
    from kirocrew_ee.issue_radar.backend import redmine_tracker

    monkeypatch.setattr(redmine_tracker, "binding_for",
                        lambda host, owner, repo: {"kind": "redmine"} if repo == "r" else None)
    assert route_forge.for_repo(provider.key_from_parts("o", "r", "gitlab", "gitlab.example")) is None
    assert route_forge.for_repo(provider.key_from_parts("o", "s", "gitlab", "gitlab.example")) is not None


def test_gitlab_reads_every_page_of_notes_with_its_cursor(monkeypatch):
    def page(note_id, more, cursor):
        return {"data": {"project": {"issue": {"notes": {
            "nodes": [{"id": f"gid://gitlab/Note/{note_id}", "body": "x", "system": False, "createdAt": "",
                       "author": {"username": "masha"}, "lastEditedBy": None}],
            "pageInfo": {"hasNextPage": more, "endCursor": cursor}}}}}}

    pages = [page(1, True, "c1"), page(2, False, None)]
    afters = []
    monkeypatch.setattr(gitlab_client, "_glab_api",
                        lambda path, **kw: afters.append(kw["body"]["variables"]["after"]) or pages.pop(0))
    assert [c["id"] for c in gitlab().comments(300)] == [1, 2]
    assert afters == [None, "c1"]


@pytest.mark.parametrize("forge, kwargs", [(github, {}), (gitlab, {"host": "gitlab.example"})])
def test_the_login_and_the_answer_go_through_the_forge_client(monkeypatch, forge, kwargs):
    adapter = forge()
    calls = []
    monkeypatch.setattr(adapter.client, "get_current_login", lambda **kw: calls.append(("login", kw)) or "automation")
    monkeypatch.setattr(adapter.client, "add_issue_comment",
                        lambda owner, repo, number, body, **kw: calls.append(("post", owner, repo, number, body, kw))
                        or {"id": 4242, "url": None, "created_at": ""})
    assert adapter.login() == "automation"
    assert adapter.post(300, "answer") == 4242
    assert calls == [("login", kwargs), ("post", "o", "r", 300, "answer", kwargs)]


@pytest.mark.parametrize("forge, kwargs", [(github, {}), (gitlab, {"host": "gitlab.example"})])
def test_a_route_label_is_put_on_and_taken_off_through_the_forge_client(monkeypatch, forge, kwargs):
    """#439: one label per call; a refusal comes back as the client raised it."""
    adapter = forge()
    calls = []
    monkeypatch.setattr(adapter.client, "add_issue_labels",
                        lambda owner, repo, number, labels, **kw: calls.append(("add", number, labels, kw)) or [])
    monkeypatch.setattr(adapter.client, "remove_issue_label",
                        lambda owner, repo, number, label, **kw: calls.append(("remove", number, label, kw)) or [])
    adapter.add_label(302, "route: waiting")
    adapter.remove_label(303, "route: dropped")
    assert calls == [("add", 302, ["route: waiting"], kwargs), ("remove", 303, "route: dropped", kwargs)]

    def refuse(*a, **kw):
        raise RuntimeError("HTTP 403")

    monkeypatch.setattr(adapter.client, "add_issue_labels", refuse)
    with pytest.raises(RuntimeError, match="HTTP 403"):
        adapter.add_label(302, "route: waiting")
