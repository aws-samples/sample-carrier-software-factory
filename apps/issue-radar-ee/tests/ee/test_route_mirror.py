"""The mirror on the forge (#349; design ``docs/designs/workflow-routes.md``, section 3 "The
mirror on the forge", section 8, D18; build step 9), on recorded GitHub and GitLab answers: a
missing link is added; a link the route does not have is removed; a link to an issue outside the
route, or of another repository, is left alone; a link removed by hand comes back, after the
labels are kept; a dropped step loses its links, also when the first try fails; a forge that
refuses the write turns the mirror off for that repository and reports it once, and a failure
that is not a refusal (an issue numbered 403 included) does not."""

from __future__ import annotations

import re

import pytest

from kirocrew_ee.issue_radar.backend.errors import ProviderCliError

from kirocrew_ee.issue_radar.backend import (ee_steps, github_client_cli, github_client_writes, gitlab_client,
                                             provider, route_forge, route_judge, route_locks, route_mirror)

#: Masha's task (design section 1): the writer #302 and the button #303 come after #301, her own
#: step #304 after both, the test #305 after #304.
ROUTE = {"comment": 900, "steps": [301, 302, 303, 304, 305],
         "edges": [[301, 302], [301, 303], [302, 304], [303, 304], [304, 305]]}
WANT = {(302, 301), (303, 301), (304, 302), (304, 303), (305, 304)}


class _Recorded:
    """A forge's "blocked by" links, as its API answers them: ``(blocked, blocker)`` pairs of
    this repository, plus the ones it holds to another repository (left alone)."""

    def __init__(self, links=(), elsewhere=(), refuse: str = ""):
        self.links = set(links)
        self.elsewhere = set(elsewhere)  # (blocked here, "other/repo#n")
        self.refuse = refuse
        self.writes: list[tuple[str, int, int]] = []


@pytest.fixture
def gh(monkeypatch):
    rec = _Recorded()

    def api(path, jq, **kw):
        m = re.fullmatch(r"repos/o/r/issues/(\d+)/dependencies/blocked_by\?per_page=100", path)
        if m:
            n = int(m.group(1))
            rows = [{"number": b, "id": 5000 + b, "repository_url": "https://api.github.com/repos/o/r"}
                    for blocked, b in sorted(rec.links) if blocked == n]
            rows += [{"number": int(o.rsplit("#", 1)[1]), "id": 9000 + i,
                      "repository_url": f"https://api.github.com/repos/{o.rsplit('#', 1)[0]}"}
                     for i, (blocked, o) in enumerate(sorted(rec.elsewhere)) if blocked == n]
            return rows
        m = re.fullmatch(r"repos/o/r/issues/(\d+)", path)
        if m and jq == "{id}":
            return [{"id": 5000 + int(m.group(1))}]
        raise AssertionError(path)

    def write(method, path, payload=None, **kw):
        if rec.refuse:
            raise github_client_cli.GhCliError(f"gh api {path} failed (exit 1): {rec.refuse}")
        m = re.fullmatch(r"repos/o/r/issues/(\d+)/dependencies/blocked_by(?:/(\d+))?", path)
        assert m, path
        n = int(m.group(1))
        if method == "POST":
            b = payload["issue_id"] - 5000
            rec.links.add((n, b))
        else:
            assert method == "DELETE"
            b = int(m.group(2)) - 5000
            rec.links.discard((n, b))
        rec.writes.append((method, n, b))
        return None

    monkeypatch.setattr(github_client_cli, "_run_gh_api", api)
    monkeypatch.setattr(github_client_writes, "_run_gh_write", write)
    return rec, route_forge.for_repo(provider.key_from_parts("o", "r", "github", "github.com"))


@pytest.fixture
def gl(monkeypatch):
    rec = _Recorded()
    ids: dict[tuple[int, int], int] = {}

    def link_id(pair):
        return ids.setdefault(pair, 700 + len(ids))

    def api(path, **kw):
        method = kw.get("method", "GET")
        if path == "projects/o%2Fr" and method == "GET":
            return {"id": 77, "path_with_namespace": "o/r"}
        m = re.fullmatch(r"projects/o%2Fr/issues/(\d+)/links(?:/(\d+))?", path)
        assert m, path
        n = int(m.group(1))
        if method == "GET":
            rows = [{"iid": b, "issue_link_id": link_id((n, b)), "link_type": "is_blocked_by",
                     "references": {"relative": f"#{b}"}} for blocked, b in sorted(rec.links) if blocked == n]
            # The other side of a link this issue blocks: not a "blocked by" of this one.
            rows += [{"iid": blocked, "issue_link_id": link_id((blocked, b)), "link_type": "blocks",
                      "references": {"relative": f"#{blocked}"}} for blocked, b in sorted(rec.links) if b == n]
            rows += [{"iid": int(o.rsplit("#", 1)[1]), "issue_link_id": 990, "link_type": "is_blocked_by",
                      "references": {"relative": o}} for blocked, o in sorted(rec.elsewhere) if blocked == n]
            rows.append({"iid": 999, "issue_link_id": 991, "link_type": "relates_to", "references": {"relative": "#999"}})
            return rows
        if rec.refuse:
            raise ProviderCliError(f"glab api {path} failed: {rec.refuse}")
        if method == "POST":
            body = kw["body"]
            assert body["target_project_id"] == 77 and body["link_type"] == "is_blocked_by"
            b = body["target_issue_iid"]
            rec.links.add((n, b))
        else:
            assert method == "DELETE"
            lid = int(m.group(2))
            b = next(bb for (nn, bb), i in ids.items() if i == lid and nn == n)
            rec.links.discard((n, b))
        rec.writes.append((method, n, b))
        return {}

    monkeypatch.setattr(gitlab_client, "_glab_api", api)
    return rec, route_forge.for_repo(provider.key_from_parts("o", "r", "gitlab", "gitlab.example"))


@pytest.fixture(params=["gh", "gl"])
def forge(request):
    return request.getfixturevalue(request.param)


@pytest.fixture(autouse=True)
def data_dir(monkeypatch, tmp_path):
    monkeypatch.setattr(ee_steps, "_data_dir", lambda: tmp_path)
    return tmp_path


def parents(route=ROUTE, number=300, held=None):
    return [route_judge.Parent(number, in_force=route, held=held)]


def test_a_missing_link_is_added_for_every_arrow(forge):
    rec, f = forge
    rec.links = {(302, 301)}
    done = route_mirror.mirror(f, parents())
    assert rec.links == WANT
    assert sorted(done.added) == sorted(WANT - {(302, 301)}) and not done.removed and done.off is None
    assert route_mirror.mirror(f, parents()).added == []   # nothing more on the next walk


def test_a_link_the_route_does_not_have_is_removed(forge):
    rec, f = forge
    rec.links = set(WANT) | {(305, 301), (303, 302)}
    done = route_mirror.mirror(f, parents())
    assert rec.links == WANT and sorted(done.removed) == [(303, 302), (305, 301)]


def test_a_link_to_an_issue_outside_the_route_is_left_alone(forge):
    rec, f = forge
    rec.links = set(WANT) | {(305, 410), (410, 301)}     # #410 is no step of the route
    rec.elsewhere = {(304, "other/repo#7")}              # and one to another repository
    route_mirror.mirror(f, parents())
    assert rec.links == WANT | {(305, 410), (410, 301)}
    assert not [w for w in rec.writes if 410 in w[1:]]
    assert rec.elsewhere == {(304, "other/repo#7")}


def test_a_link_removed_by_hand_comes_back(forge):
    """The links are never read back as truth; the walk keeps the labels before the mirror runs
    (test_the_walk_keeps_the_links_after_the_labels_and_not_when_off), so no lock depends on them."""
    rec, f = forge
    route_mirror.mirror(f, parents())
    rec.links.discard((305, 304))                        # somebody removed it on the forge
    done = route_mirror.mirror(f, parents())
    assert done.added == [(305, 304)] and rec.links == WANT


def test_a_dropped_step_loses_its_links(forge):
    rec, f = forge
    rec.links = set(WANT) | {(410, 301)}
    new = {"comment": 901, "steps": [301, 302, 304, 305], "edges": [[301, 302], [302, 304], [304, 305]]}
    done = route_mirror.mirror(f, parents(new), last={300: ROUTE})
    assert rec.links == {(302, 301), (304, 302), (305, 304), (410, 301)}
    assert sorted(done.removed) == [(303, 301), (304, 303)]


@pytest.mark.parametrize("which,said", [("gh", "gh: Resource not accessible by integration (HTTP 403)"),
                                        ("gl", "403 Forbidden - Blocked issues not available for current license")])
def test_a_forge_that_refuses_the_write_turns_the_mirror_off_and_says_so_once(request, which, said, data_dir):
    rec, f = request.getfixturevalue(which)
    rec.refuse = said
    done = route_mirror.mirror(f, parents())
    assert done.off and said.split(" - ")[0][:20] in done.off and not rec.links
    route_mirror.turn_off("b1", done.off)
    route_mirror.turn_off("b1", "a later answer")        # said once: the first answer stays
    lines = route_mirror.off_lines({"b1": {"project": "o/r"}, "b2": {"project": "o/s"}})
    assert len(lines) == 1 and lines[0]["code"] == route_mirror.OFF_CODE and lines[0]["binding"] == "b1"
    assert lines[0]["detail"].startswith("o/r: the forge refused a \"blocked by\" link") and said[:20] in lines[0]["detail"]
    assert "the order of each route is kept all the same" in lines[0]["detail"]
    assert route_mirror.is_off("b1") and route_mirror.is_off("b2") is None


def test_a_dropped_steps_cleanup_is_kept_until_it_is_done(forge):
    """The walk after the change stores the new route; the left-out step stays pending until a
    walk has removed every one of its links."""
    rec, f = forge
    rec.links = set(WANT)
    new = {"comment": 901, "steps": [301, 302, 304, 305], "edges": [[301, 302], [302, 304], [304, 305]]}
    real = f.unlink
    f.unlink = lambda n, b: (_ for _ in ()).throw(RuntimeError("connection reset by peer"))
    done = route_mirror.mirror(f, parents(new), last={300: ROUTE})
    assert done.pending == {300: [303]} and done.off is None and (303, 301) in rec.links
    route_mirror.keep_pending("b1", done.pending)
    f.unlink = real
    # The next walk: the route before is the new one, the left-out step comes from the pending list.
    again = route_mirror.mirror(f, parents(new), last={300: new}, left=route_mirror.pending("b1"))
    assert sorted(again.removed) == [(303, 301), (304, 303)] and again.pending == {}
    route_mirror.keep_pending("b1", again.pending)
    assert route_mirror.pending("b1") == {}
    assert rec.links == {(302, 301), (304, 302), (305, 304)}


@pytest.mark.parametrize("said", ["glab api projects/o%2Fr/issues/403/links failed: connection reset by peer",
                                  "gh api repos/o/r/issues/403/dependencies/blocked_by failed: timeout (404 ms)"])
def test_a_network_failure_on_issue_403_does_not_turn_it_off(said):
    assert route_mirror.refused(RuntimeError(said)) is False
    assert route_mirror.refused(RuntimeError("gh: Resource not accessible by integration (HTTP 403)")) is True
    assert route_mirror.refused(RuntimeError("glab: 403 Forbidden")) is True
    assert route_mirror.refused(RuntimeError("gh: API rate limit exceeded (HTTP 429)")) is False


@pytest.mark.parametrize("said", [
    "gh: API rate limit exceeded for installation ID 4711. (HTTP 403)",
    "gh: You have exceeded a secondary rate limit. Please wait a few minutes before you try again. (HTTP 403)",
    "gh: You have triggered an abuse detection mechanism. Please wait a few minutes before you try again. (HTTP 403)",
])
def test_a_github_rate_limit_403_is_a_throttle_and_the_next_walk_tries_again(gh, said, data_dir):
    """#556: GitHub answers its rate limits with 403. The mirror stays on, the link is not written, and the
    next walk, with the limit gone, writes it; a plain 403 still turns it off, a 429 is as it was."""
    rec, f = gh
    rec.refuse = said
    done = route_mirror.mirror(f, parents())
    assert done.off is None and not rec.links and route_mirror.refused(RuntimeError(said)) is False
    rec.refuse = None
    again = route_mirror.mirror(f, parents())
    assert again.off is None and sorted(rec.links) == sorted(WANT)
    assert route_mirror.refused(RuntimeError("gh: Resource not accessible by integration (HTTP 403)")) is True
    assert route_mirror.refused(RuntimeError("gh: API rate limit exceeded (HTTP 429)")) is False


def test_a_throttle_or_a_failed_read_does_not_turn_it_off(gh):
    rec, f = gh
    rec.refuse = "gh: API rate limit exceeded (HTTP 429)"
    done = route_mirror.mirror(f, parents())
    assert done.off is None and not rec.links

    class Unread:
        def blocked_by(self, n):
            raise route_forge.ForgeReadFailed("timed out")

    assert route_mirror.mirror(Unread(), parents()).off is None


def test_the_walk_keeps_the_links_after_the_labels_and_not_when_off(monkeypatch, data_dir):
    """route_judge._run_once: the mirror runs after route_locks.keep with the route in force the
    walk before saw, and not at all for a repository whose mirror is off."""
    order = []
    monkeypatch.setattr(route_mirror, "mirror", lambda forge, ps, last, left: order.append(("mirror", last))
                        or route_mirror.Mirrored(off="HTTP 403"))
    monkeypatch.setattr(route_locks, "keep", lambda *a, **kw: order.append(("keep",)) or route_locks.Kept())
    walk = _walker(monkeypatch)
    walk()
    assert order == [("keep",), ("mirror", {300: ROUTE})]
    assert route_mirror.is_off("b1")["said"] == "HTTP 403"
    order.clear()
    walk()
    assert order == [("keep",)]


def _walker(monkeypatch):
    from kirocrew_ee.issue_radar.backend import identity, store

    class F:
        def login(self):
            return "automation"

        def labelled(self, label):
            return []   # #347: the walk lists the locked issues for "waits, but no route names it"

    monkeypatch.setattr(route_forge, "for_repo", lambda key: F())
    monkeypatch.setattr(identity, "binding_for", lambda host, slug: "b1")
    monkeypatch.setattr(route_judge, "repo_facts", lambda key, b, me: route_judge.Facts(humans=("masha",), me=me))
    monkeypatch.setattr(route_judge, "walk", lambda forge, facts, last, problems, written=None: parents())
    root = route_mirror._path().parent / "store"
    monkeypatch.setattr(store, "provider_root", lambda **kw: root)
    key = provider.key_from_parts("o", "r", "github", "github.com")

    def walk():
        store.write_route_edges("o", "r", [], root=root, routes={300: ROUTE})   # the walk before
        route_judge.run_once(key)
    return walk


def test_two_routes_that_share_issues_keep_each_other_s_links():
    """#482: #302 and #303 are in both routes; only #309's route orders them. #300's turn does
    not remove the link #309's route wants, and no walk adds and removes it again."""
    from .test_route_judge import FakeForge

    forge = FakeForge()
    one = route_judge.Parent(300, in_force={"comment": 1, "steps": [301, 302, 303], "edges": [[301, 302], [301, 303]]})
    two = route_judge.Parent(309, in_force={"comment": 2, "steps": [302, 303], "edges": [[302, 303]]})
    first = route_mirror.mirror(forge, [one, two])
    assert sorted(first.added) == [(302, 301), (303, 301), (303, 302)] and first.removed == []
    for _ in range(2):
        again = route_mirror.mirror(forge, [one, two])
        assert again.added == [] and again.removed == []
    assert forge.blocks == {(302, 301), (303, 301), (303, 302)}
    # #309's route goes: the link only it wanted is removed by #300's route, which has both issues.
    gone = route_mirror.mirror(forge, [one])
    assert gone.removed == [(303, 302)] and forge.blocks == {(302, 301), (303, 301)}
