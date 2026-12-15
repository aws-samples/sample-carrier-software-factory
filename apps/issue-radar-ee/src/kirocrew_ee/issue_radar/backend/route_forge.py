"""The forge reads and the one write behind judging a route (#345; design
``docs/designs/workflow-routes.md``, section 2 and section 3 "Finding the route").

:func:`for_repo` gives a small object with the calls :mod:`route_judge` makes,
for a GitHub or a GitLab repository; any other forge, and a repository whose issues
live in another tracker, gets ``None`` (routes do not work there). Every call runs under the role the caller set (the walk sets
``automation``). :meth:`labelled` (#347) lists the open issues that carry one label: the walk
counts the ``route: waiting`` ones that no route in force names.

Whether a comment was edited is read differently on the two forges, because a
reaction counts as a change on one of them (checked live on 2026-11-25, design
ref 24): on GitHub a comment is edited when its ``updated_at`` differs from its
``created_at``; on GitLab a reaction changes a note's ``updated_at``, so the notes
are read through GraphQL and a note is edited when its ``lastEditedBy`` is set.

The mirror on the forge (#349, :mod:`route_mirror`) reads and writes the forge's own "blocked
by" links between two issues of this repository: :meth:`_Forge.blocked_by`, :meth:`_Forge.link`
and :meth:`_Forge.unlink`. GitHub keeps them as issue dependencies (``…/issues/{n}/dependencies/
blocked_by``, by the blocker's issue id, with the right to write issues); GitLab as issue links of
type ``is_blocked_by`` (``…/issues/:iid/links``, any member, paid plans only). A link to an issue
of another repository is never returned, so it is never touched.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from . import provider

#: The labels of a route (design D14).
PARENT_LABEL = "route: parent"
ROUTE_LABELS = ("route: parent", "route: waiting", "route: dropped")
#: ``{name: (colour, description)}`` of each route label, as go-live makes them
#: (``skills/kirocrew-factory/go-live.md``, "2. Labels"). A walk makes the missing ones (#576).
ROUTE_LABEL_SPECS = {
    "route: parent": ("0052CC", "The task of a route"),
    "route: waiting": ("FBCA04", "An earlier step of the route is open"),
    "route: dropped": ("D4C5F9", "A new route left this step out"),
}
#: Pages of 100 comments read on one parent; a busier issue is read up to here.
MAX_COMMENT_PAGES = 10

_NOTES_QUERY = (
    "query($path: ID!, $iid: String!, $after: String) { project(fullPath: $path) {"
    " issue(iid: $iid) { notes(first: 100, after: $after) {"
    " nodes { id body system createdAt author { username } lastEditedBy { username } }"
    " pageInfo { hasNextPage endCursor } } } } }"
)


class ForgeReadFailed(Exception):
    """A read the forge did not answer; the walk judges nothing more on that parent."""


def for_repo(key: provider.RepoKey) -> "_Forge | None":
    from . import redmine_tracker

    if key.host and redmine_tracker.binding_for(key.host, key.owner, key.repo) is not None:
        return None  # the issues live in another tracker: no routes there
    if key.provider == provider.GITHUB:
        return GitHubRoutes(key)
    if key.provider == provider.GITLAB:
        return GitLabRoutes(key)
    return None


class _Forge:
    def __init__(self, key: provider.RepoKey):
        self.key = key
        self.client = provider.client_for(key)
        self.kwargs = provider.call_kwargs(key)

    def login(self) -> str | None:
        """The account the calls run as: whose answers count."""
        return self.client.get_current_login(**self.kwargs)

    def labels(self) -> set[str]:
        rows = self.client.list_repo_labels(self.key.owner, self.key.repo, **self.kwargs)
        return {str(r.get("name")) for r in rows or [] if isinstance(r, dict) and r.get("name")}

    def create_label(self, name: str, colour: str, description: str) -> None:
        """Make the repository label *name* (#576). The forge's refusal is raised as it came."""
        raise NotImplementedError

    def post(self, number: int, body: str) -> int | None:
        made = self.client.add_issue_comment(self.key.owner, self.key.repo, int(number), body, **self.kwargs)
        found = made.get("id") if isinstance(made, dict) else None
        return found if isinstance(found, int) else None

    def add_label(self, number: int, label: str) -> None:
        """Put *label* on issue *number* (#439). The forge's refusal is raised as it came."""
        self.client.add_issue_labels(self.key.owner, self.key.repo, int(number), [label], **self.kwargs)

    def remove_label(self, number: int, label: str) -> None:
        """Take *label* off issue *number* (#439). The forge's refusal is raised as it came."""
        self.client.remove_issue_label(self.key.owner, self.key.repo, int(number), label, **self.kwargs)

    def issue(self, number: int) -> dict[str, Any] | None:
        """``{state: open|closed, labels: [..], is_pr: bool}``, or ``None`` when the
        repository has no such issue. Any other failure raises :class:`ForgeReadFailed`."""
        try:
            return self._issue(int(number))
        except ForgeReadFailed:
            raise
        except Exception as exc:  # noqa: BLE001 - the forge clients raise their own kinds
            if self._not_found(str(exc)):
                return None
            raise ForgeReadFailed(str(exc)) from exc

    def _not_found(self, message: str) -> bool:
        raise NotImplementedError

    def _issue(self, number: int) -> dict[str, Any] | None:
        raise NotImplementedError

    def labelled(self, label: str) -> list[int]:
        """The numbers of the open issues (never a merge request) that carry *label*, sorted.
        A read that fails raises :class:`ForgeReadFailed`."""
        raise NotImplementedError

    def parents(self) -> list[int]:
        return self.labelled(PARENT_LABEL)

    def comments(self, number: int) -> list[dict[str, Any]]:
        """``[{id, author, created_at, body, edited}]``, oldest first."""
        raise NotImplementedError

    def blocked_by(self, number: int) -> set[int]:
        """The issues of this repository that issue *number* is blocked by on the forge.
        A read the forge did not answer raises :class:`ForgeReadFailed`."""
        raise NotImplementedError

    def closing(self, number: int) -> list[int] | None:
        """#522: the issues merge request *number* closes as the forge itself links them, sorted, or
        ``None`` where the forge links none of its own (the description's closing lines are all the
        merger reads there). A read that fails raises :class:`ForgeReadFailed`."""
        return None

    def link(self, number: int, blocker: int) -> None:
        """Make issue *number* blocked by *blocker*. The forge's refusal is raised as it came."""
        raise NotImplementedError

    def unlink(self, number: int, blocker: int) -> None:
        """Take "blocked by *blocker*" off issue *number*. The forge's refusal is raised as it came."""
        raise NotImplementedError


class GitHubRoutes(_Forge):
    def _not_found(self, message: str) -> bool:
        # gh says "gh: Not Found (HTTP 404)"; the status is what the GitHub client reads too.
        return "HTTP 404" in message

    def _api(self, path: str, jq: str, *, paginate: bool) -> list[dict]:
        from . import github_client_cli

        return github_client_cli._run_gh_api(path, jq, paginate=paginate)

    def labelled(self, label: str) -> list[int]:
        try:
            rows = self._api(f"repos/{self.key.owner}/{self.key.repo}/issues?state=open&labels={_query(label)}"
                             "&per_page=100", ".[] | select(.pull_request == null) | {number}", paginate=True)
        except Exception as exc:  # noqa: BLE001
            raise ForgeReadFailed(str(exc)) from exc
        return sorted({r["number"] for r in rows if isinstance(r.get("number"), int)})

    def comments(self, number: int) -> list[dict[str, Any]]:
        try:
            rows = self._api(f"repos/{self.key.owner}/{self.key.repo}/issues/{int(number)}/comments?per_page=100",
                             ".[] | {id, author: .user.login, created_at, updated_at, body}", paginate=True)
        except Exception as exc:  # noqa: BLE001
            raise ForgeReadFailed(str(exc)) from exc
        out = [{"id": r["id"], "author": str(r.get("author") or ""), "created_at": str(r.get("created_at") or ""),
                "body": str(r.get("body") or ""),
                # A reaction leaves updated_at alone on GitHub; an edit moves it.
                "edited": r.get("updated_at") != r.get("created_at")}
               for r in rows if isinstance(r.get("id"), int)]
        return sorted(out, key=lambda c: c["id"])

    def _blockers(self, number: int) -> dict[int, int]:
        """``{blocker number: blocker issue id}`` of this repository's blockers of *number*."""
        own = f"/repos/{self.key.owner}/{self.key.repo}".casefold()
        try:
            rows = self._api(f"repos/{self.key.owner}/{self.key.repo}/issues/{int(number)}/dependencies/blocked_by"
                             "?per_page=100", ".[] | {number, id, repository_url}", paginate=True)
        except Exception as exc:  # noqa: BLE001
            raise ForgeReadFailed(str(exc)) from exc
        return {r["number"]: r["id"] for r in rows
                if isinstance(r.get("number"), int) and isinstance(r.get("id"), int)
                and str(r.get("repository_url") or "").casefold().endswith(own)}

    def blocked_by(self, number: int) -> set[int]:
        return set(self._blockers(number))

    def _issue_id(self, number: int) -> int:
        rows = self._api(f"repos/{self.key.owner}/{self.key.repo}/issues/{int(number)}", "{id}", paginate=False)
        found = rows[0].get("id") if rows and isinstance(rows[0], dict) else None
        if not isinstance(found, int):
            raise ForgeReadFailed(f"no id for #{number}")
        return found

    def _write(self, method: str, path: str, payload: dict | None) -> None:
        from . import github_client_writes

        github_client_writes._run_gh_write(method, path, payload)

    def create_label(self, name: str, colour: str, description: str) -> None:
        self._write("POST", f"repos/{self.key.owner}/{self.key.repo}/labels",
                    {"name": name, "color": colour, "description": description})

    def link(self, number: int, blocker: int) -> None:
        self._write("POST", f"repos/{self.key.owner}/{self.key.repo}/issues/{int(number)}/dependencies/blocked_by",
                    {"issue_id": self._issue_id(blocker)})

    def unlink(self, number: int, blocker: int) -> None:
        found = self._blockers(number).get(int(blocker))
        if found is None:
            return  # gone already
        self._write("DELETE", f"repos/{self.key.owner}/{self.key.repo}/issues/{int(number)}/dependencies/"
                              f"blocked_by/{int(found)}", None)

    def _issue(self, number: int) -> dict[str, Any] | None:
        rows = self._api(f"repos/{self.key.owner}/{self.key.repo}/issues/{number}",
                         "{state, labels: [.labels[].name], is_pr: (.pull_request != null)}", paginate=False)
        if not rows:
            raise ForgeReadFailed(f"no answer for #{number}")
        row = rows[0]
        return {"state": "closed" if row.get("state") == "closed" else "open",
                "labels": [str(x) for x in row.get("labels") or []], "is_pr": row.get("is_pr") is True}


class GitLabRoutes(_Forge):
    def _not_found(self, message: str) -> bool:
        from . import gitlab_transport

        return gitlab_transport.is_not_found(message)

    def _api(self, path: str, **kw: Any) -> Any:
        from . import gitlab_client

        return gitlab_client._glab_api(path, host=self.kwargs.get("host", ""), **kw)

    def _project(self) -> str:
        from . import gitlab_client

        return gitlab_client.project_path(self.key.owner, self.key.repo)

    def labelled(self, label: str) -> list[int]:
        try:
            rows = self._api(f"projects/{self._project()}/issues?state=opened&labels={_query(label)}",
                             paginate=True)
        except Exception as exc:  # noqa: BLE001
            raise ForgeReadFailed(str(exc)) from exc
        return sorted({r["iid"] for r in rows or [] if isinstance(r, dict) and isinstance(r.get("iid"), int)})

    def comments(self, number: int) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        after: str | None = None
        path = f"{self.key.owner}/{self.key.repo}"
        for _ in range(MAX_COMMENT_PAGES):
            body = {"query": _NOTES_QUERY, "variables": {"path": path, "iid": str(int(number)), "after": after}}
            try:
                data = self._api("graphql", method="POST", body=body)
            except Exception as exc:  # noqa: BLE001
                raise ForgeReadFailed(str(exc)) from exc
            try:
                notes = data["data"]["project"]["issue"]["notes"]
            except (KeyError, TypeError):
                raise ForgeReadFailed(f"no notes in the answer for #{number}") from None
            for node in notes.get("nodes") or []:
                note_id = _note_id(node.get("id"))
                if note_id is None or node.get("system"):
                    continue
                out.append({"id": note_id, "author": str((node.get("author") or {}).get("username") or ""),
                            "created_at": str(node.get("createdAt") or ""), "body": str(node.get("body") or ""),
                            # A reaction moves updated_at on GitLab; only an edit sets lastEditedBy.
                            "edited": bool(node.get("lastEditedBy"))})
            page = notes.get("pageInfo") or {}
            if not page.get("hasNextPage"):
                return sorted(out, key=lambda c: c["id"])
            after = page.get("endCursor")
        # Routes and their answers both live in the comments: a part of them is no reading.
        raise ForgeReadFailed(f"#{number} has more than {MAX_COMMENT_PAGES * 100} comments")

    def _links(self, number: int) -> dict[int, int]:
        """``{blocker iid: issue_link_id}`` of the ``is_blocked_by`` links of *number* to
        issues of this project (``references.relative`` is ``#<iid>`` only there)."""
        from . import gitlab_links

        try:
            rows = gitlab_links.list_issue_links(self.key.owner, self.key.repo, int(number),
                                                 host=self.kwargs.get("host", ""))
        except Exception as exc:  # noqa: BLE001
            raise ForgeReadFailed(str(exc)) from exc
        out: dict[int, int] = {}
        for r in rows or []:
            iid, link_id = (r.get("iid"), r.get("issue_link_id")) if isinstance(r, dict) else (None, None)
            refs = r.get("references") if isinstance(r, dict) else None
            if r.get("link_type") == "is_blocked_by" and isinstance(iid, int) and isinstance(link_id, int) \
                    and isinstance(refs, dict) and refs.get("relative") == f"#{iid}":
                out[iid] = link_id
        return out

    def blocked_by(self, number: int) -> set[int]:
        return set(self._links(number))

    def closing(self, number: int) -> list[int] | None:
        # The merger's own reading (`GitLab.closing_issues` in merger/factory-merger.py): GitLab's
        # `closes_issues` first; an empty answer (a feature branch) leaves the description to it.
        try:
            rows = self._api(f"projects/{self._project()}/merge_requests/{int(number)}/closes_issues",
                             paginate=True)
        except Exception as exc:  # noqa: BLE001
            raise ForgeReadFailed(str(exc)) from exc
        return sorted({r["iid"] for r in rows or [] if isinstance(r, dict) and isinstance(r.get("iid"), int)})

    def _project_id(self) -> int:
        if not hasattr(self, "_pid"):
            row = self._api(f"projects/{self._project()}")
            pid = row.get("id") if isinstance(row, dict) else None
            if not isinstance(pid, int):
                raise ForgeReadFailed("no id for the project")
            self._pid = pid
        return self._pid

    def create_label(self, name: str, colour: str, description: str) -> None:
        self._api(f"projects/{self._project()}/labels", method="POST",
                  body={"name": name, "color": f"#{colour}", "description": description})

    def link(self, number: int, blocker: int) -> None:
        self._api(f"projects/{self._project()}/issues/{int(number)}/links", method="POST",
                  body={"target_project_id": self._project_id(), "target_issue_iid": int(blocker),
                        "link_type": "is_blocked_by"})

    def unlink(self, number: int, blocker: int) -> None:
        found = self._links(number).get(int(blocker))
        if found is None:
            return  # gone already
        self._api(f"projects/{self._project()}/issues/{int(number)}/links/{int(found)}", method="DELETE")

    def _issue(self, number: int) -> dict[str, Any] | None:
        row = self._api(f"projects/{self._project()}/issues/{number}")
        if not isinstance(row, dict) or not isinstance(row.get("iid"), int):
            raise ForgeReadFailed(f"no answer for #{number}")
        # GitLab numbers issues and merge requests apart: #n is always an issue.
        return {"state": "closed" if row.get("state") == "closed" else "open",
                "labels": [str(x) for x in row.get("labels") or []], "is_pr": False}


def make_missing(forge: Any) -> list[str]:
    """Make the route labels the repository lacks (#576), with :data:`ROUTE_LABEL_SPECS`; the names
    still missing afterwards (a refused write, or a list that could not be read: all of them)."""
    try:
        have = set(forge.labels())  # the exact names, as route_judge asks for them
    except Exception:  # noqa: BLE001 - the forge clients raise their own kinds
        return list(ROUTE_LABELS)
    left: list[str] = []
    for name in ROUTE_LABELS:
        if name in have:
            continue
        colour, description = ROUTE_LABEL_SPECS[name]
        try:
            forge.create_label(name, colour, description)
        except Exception:  # noqa: BLE001 - refused (no right to make labels): the refusal names it
            left.append(name)
    return left


def label_lines(kind: str | None, names: list[str], repo: str | None = None) -> str:
    """The commands that make *names*, as go-live writes them: ``glab label create`` on GitLab,
    ``gh label create`` elsewhere; with *repo* (``owner/name``) they name the repository
    (``-R`` on GitLab, ``--repo`` on GitHub), so they work from any folder."""
    out = []
    for name in names:
        colour, description = ROUTE_LABEL_SPECS[name]
        if kind == provider.GITLAB:
            where = f" -R {repo}" if repo else ""
            out.append(f'`glab label create --name "{name}" --color "#{colour}" --description "{description}"{where}`')
        else:
            where = f" --repo {repo}" if repo else ""
            out.append(f'`gh label create "{name}" --color {colour} --description "{description}"{where}`')
    return "; ".join(out)


def _query(label: str) -> str:
    """A label as a query value: ``route: parent`` is ``route%3A%20parent``."""
    return quote(label, safe="")


def _note_id(gid: Any) -> int | None:
    """``gid://gitlab/Note/123`` (or ``DiscussionNote``) -> 123."""
    tail = str(gid or "").rsplit("/", 1)[-1]
    return int(tail) if tail.isdigit() else None
