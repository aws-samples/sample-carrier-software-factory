"""factory/mirror.py on recorded API responses (GitLab and GitHub) and a fake git."""

from __future__ import annotations

import io
import json
import urllib.parse

import pytest

from harness import Fake

import mirror
from mirror import Live, clean, footer, marker, secret_in

FORGES = ["gitlab", "github"]
TOKEN = "glpat-SECRETSECRETSECRET1234"   # the mirror token in the tests
SRC_TOKEN = "ghp_" + "s" * 36
FIX = "f" * 40

LIVE = {"gitlab": Live("gitlab", "https://git.example/gitlab", "grp/app"),
        "github": Live("github", "https://github.com", "owner/app")}
MIRROR = {"gitlab": Live("gitlab", "https://mirror.example", "demo/app-mirror"),
          "github": Live("github", "https://ghe.example", "demo/app-mirror")}
API = {"https://git.example/gitlab": "https://git.example/gitlab/api/v4",
       "https://github.com": "https://api.github.com",
       "https://mirror.example": "https://mirror.example/api/v4",
       "https://ghe.example": "https://ghe.example/api/v3"}


@pytest.fixture(params=FORGES)
def kind(request):
    """The live forge."""
    return request.param


@pytest.fixture(params=FORGES)
def mkind(request):
    """The mirror's forge: with `kind`, every test runs on all four combinations."""
    return request.param


# ---------------------------------------------------------------- recorded responses


def source_routes(kind, issue=None, notes=None, mr=None, fix="ok", files=None):
    issue = {"title": "Counter is off by one", "body": "Seen by @alice, see #3.", "labels": [],
             "state": "open", "confidential": False, **(issue or {})}
    notes = notes if notes is not None else [("bob", "I can reproduce, cc @carol", False),
                                             ("ghost", "changed the description", True)]
    mr = {"title": "Fix the counter", "body": "Fixes #12\n\nThanks @alice", "labels": [], **(mr or {})}
    files = files or [("app/counter.py", 3, 1), ("tests/test_counter.py", 10, 0)]
    if kind == "gitlab":
        p = "/projects/grp/app"
        r = {("GET", p): {"default_branch": "main"},
             ("GET", f"{p}/issues/12"): {"iid": 12, "title": issue["title"], "description": issue["body"],
                                         "labels": issue["labels"],
                                         "state": "opened" if issue["state"] == "open" else "closed",
                                         "confidential": issue["confidential"]},
             ("GET", f"{p}/issues/12/notes"): [{"author": {"username": a}, "body": b, "system": s,
                                                "created_at": "2026-10-01T10:00:00Z"} for a, b, s in notes],
             ("GET", f"{p}/merge_requests/5"): {"iid": 5, "title": mr["title"], "description": mr["body"],
                                                "labels": mr["labels"], "state": "merged", "sha": "a" * 40,
                                                "merge_commit_sha": FIX},
             ("GET", f"{p}/merge_requests/5/diffs"): [
                 {"old_path": f, "new_path": f, "diff": "@@ -1 +1 @@\n" + "+x\n" * a + "-y\n" * d}
                 for f, a, d in files]}
        if fix == "ok":
            r[("GET", f"{p}/issues/12/closed_by")] = [{"iid": 5, "state": "merged"}]
        elif fix == "none":
            r[("GET", f"{p}/issues/12/closed_by")] = [{"iid": 6, "state": "opened"}]
        return r
    r_ = "/repos/owner/app"
    r = {("GET", r_): {"default_branch": "main"},
         ("GET", f"{r_}/issues/12"): {"number": 12, "title": issue["title"], "body": issue["body"],
                                      "labels": [{"name": x} for x in issue["labels"]], "state": issue["state"]},
         ("GET", f"{r_}/issues/12/comments"): [{"user": {"login": a}, "body": b,
                                                "created_at": "2026-10-01T10:00:00Z"}
                                               for a, b, s in notes if not s],
         ("GET", f"{r_}/pulls/5"): {"number": 5, "title": mr["title"], "body": mr["body"],
                                    "labels": [{"name": x} for x in mr["labels"]], "state": "closed",
                                    "head": {"sha": "a" * 40}, "merged_at": "2026-10-02T00:00:00Z",
                                    "merge_commit_sha": FIX},
         ("GET", f"{r_}/pulls/5/files"): [{"filename": f, "additions": a, "deletions": d} for f, a, d in files],
         ("GET", f"{r_}/pulls/5/commits"): [{"sha": "1" * 40}]}
    if fix == "ok":
        r[("GET", f"{r_}/issues/12/timeline")] = [
            {"event": "cross-referenced", "source": {"issue": {"number": 5, "pull_request": {},
                                                               "repository": {"full_name": "owner/app"}}}},
            {"event": "closed", "commit_id": FIX}]
    elif fix == "none":
        r[("GET", f"{r_}/issues/12/timeline")] = [{"event": "closed", "commit_id": None}]
    return r


def mirror_routes(kind, existing=None):
    existing = existing or []
    if kind == "gitlab":
        p = "/projects/demo/app-mirror"
        return {("GET", p): {"default_branch": "main"},
                ("GET", f"{p}/issues"): [{"iid": n, "description": b, "web_url": f"https://mirror.example/i/{n}"}
                                         for n, b in existing],
                ("GET", f"{p}/merge_requests"): [],
                ("POST", f"{p}/issues"): {"iid": 3, "web_url": "https://mirror.example/demo/app-mirror/-/issues/3"},
                ("POST", f"{p}/merge_requests"): {"iid": 9, "web_url": "https://mirror.example/mr/9"},
                ("GET", f"{p}/issues/3/related_merge_requests"): [{"iid": 9}, {"iid": 11}],
                ("GET", f"{p}/merge_requests/11/diffs"): [
                    {"old_path": "app/counter.py", "new_path": "app/counter.py", "diff": "@@\n+a\n+b\n-c\n"},
                    {"old_path": "app/util.py", "new_path": "app/util.py", "diff": "@@\n+d\n"}]}
    r_ = "/repos/demo/app-mirror"
    return {("GET", r_): {"default_branch": "main"},
            ("GET", f"{r_}/issues"): [{"number": n, "body": b, "html_url": f"https://ghe.example/i/{n}"}
                                      for n, b in existing],
            ("POST", f"{r_}/issues"): {"number": 3, "html_url": "https://ghe.example/demo/app-mirror/issues/3"},
            ("POST", f"{r_}/pulls"): {"number": 9, "html_url": "https://ghe.example/pull/9"},
            ("GET", f"{r_}/pulls"): [{"number": 9, "body": "revert"}, {"number": 11, "body": "Fixes #3"}],
            ("GET", f"{r_}/pulls/11/files"): [{"filename": "app/counter.py", "additions": 2, "deletions": 1},
                                              {"filename": "app/util.py", "additions": 1, "deletions": 0}]}


class FakeGit:
    """Answers git subcommands; records argv, cwd and env."""

    def __init__(self, revert_rc=0, parents=2, ancestor=0, has_commit=0, origin="", unmerged="", revert_err=None):
        self.calls = []
        self.revert_err = revert_err
        self.unmerged = unmerged
        self.revert_rc, self.parents, self.ancestor, self.has_commit = revert_rc, parents, ancestor, has_commit
        self.origin = origin

    def __call__(self, argv, cwd, env):
        self.calls.append((list(argv), cwd, dict(env)))
        assert argv[:3] == ["git", "-c", "credential.helper="]
        sub = _no_identity(argv[3:])
        if sub[0] == "revert" and sub[1] == "--no-edit":
            if self.revert_err is not None:
                return self.revert_rc, "", self.revert_err
            return self.revert_rc, "", "CONFLICT (content): Merge conflict in app/counter.py" if self.revert_rc else ""
        if sub[:3] == ["diff", "--name-only", "--diff-filter=U"]:
            return 0, self.unmerged, ""
        if sub[0] == "rev-list":
            return 0, " ".join([FIX] + ["p%d" % i for i in range(self.parents)]) + "\n", ""
        if sub[0] == "merge-base":
            return self.ancestor, "", ""
        if sub[0] == "cat-file":
            return self.has_commit, "", ""
        if sub[0:2] == ["remote", "get-url"]:
            return 0, self.origin + "\n", ""
        return 0, "", ""

    def subs(self):
        return [_no_identity(c[0][3:]) for c in self.calls]


def _no_identity(sub):
    """git arguments without the leading `-c user.name=... -c user.email=...` of a commit."""
    while len(sub) > 1 and sub[0] == "-c" and sub[1].startswith(("user.name=", "user.email=")):
        sub = sub[2:]
    return sub


class Setup:
    def __init__(self, tmp_path, kind, mkind=None, src=None, mir=None, git=None, **tool):
        mkind = mkind or kind
        self.live, self.mlive = LIVE[kind], MIRROR[mkind]
        self.src = Fake(API[self.live.web], src if src is not None else source_routes(kind), kind)
        self.mir = Fake(API[self.mlive.web], mir if mir is not None else mirror_routes(mkind), mkind)
        self.git = git or FakeGit()
        self.out = io.StringIO()
        self.state_path = str(tmp_path / "mirror-state.json")
        stoken = tool.pop("source_token", "")
        self.tool = mirror.Tool(self.live, mirror.make_source(self.live, stoken, self.src),
                                self.mlive, mirror.make_mirror(self.mlive, TOKEN, self.mir),
                                mirror.Git(self.git), mirror.State(self.state_path), mirror_token=TOKEN,
                                workdir=str(tmp_path / "work"), out=self.out, source_token=stoken, **tool)

    def created(self, what="issues"):
        return [c for c in self.mir.writes("POST") if c[1].endswith("/" + what)]

    def state(self):
        with open(self.state_path) as f:
            return json.load(f)["items"]


# ---------------------------------------------------------------- cleaning


GL, GH = LIVE["gitlab"], LIVE["github"]


@pytest.mark.parametrize("text,want", [
    ("thanks @alice and @bob.", "thanks alice and bob."),
    ("mail alice@example.com", "mail alice@example.com"),
    ("(@grp/team)", "(grp/team)"),
    ("see #12 and !3", "see issue 12 and merge request 3"),
    ("grp/other#4, grp/sub/app!5", "grp/other issue 4, grp/sub/app merge request 5"),
    ("&#123; x#1 a/#2 page#3", "&#123; x#1 a/#2 page#3"),
    ("# Heading", "# Heading"),
    ("![img](pic.png) !important", "![img](pic.png) !important"),
    ("`@carol #9` and ``a ` @b``", "`@carol #9` and ``a ` @b``"),
    ("unclosed `@x", "unclosed `x"),
])
def test_clean_gitlab_references(text, want):
    assert clean(text, GL) == want


def test_clean_keeps_fenced_blocks():
    text = "before @a\n```python\n@decorator #1\n```\n~~~\n!2\n~~~\nafter #3"
    assert clean(text, GL) == "before a\n```python\n@decorator #1\n```\n~~~\n!2\n~~~\nafter issue 3"


def test_clean_unclosed_fence_protects_to_the_end():
    assert clean("x @a\n```\n@b #1", GL) == "x a\n```\n@b #1"


def test_clean_live_urls():
    base = "https://git.example/gitlab/grp/app"
    text = (f"{base}/-/issues/77#note_1, [the MR]({base}/-/merge_requests/8) {base}/-/blob/main/x.py "
            f"<{base}/-/issues/3> https://git.example/gitlab/grp/other/-/issues/2 https://other.org/a#3 "
            f"https://git.example/elsewhere/-/issues/1")
    assert clean(text, GL) == (
        "grp/app issue 77, the MR (grp/app merge request 8) `https://git.example/gitlab/grp/app/-/blob/main/x.py` "
        "grp/app issue 3 grp/other issue 2 https://other.org/a#3 https://git.example/elsewhere/-/issues/1")


def test_clean_github():
    text = "Fixes #12, cc @x; owner/repo#3; https://github.com/owner/app/pull/9 and !4 and https://github.com/owner/app"
    assert clean(text, GH) == ("Fixes issue or pull request 12, cc x; owner/repo issue or pull request 3; "
                               "owner/app pull request 9 and !4 and `https://github.com/owner/app`")


def test_clean_url_in_a_code_span_is_untouched():
    assert clean("`https://github.com/owner/app/issues/1`", GH) == "`https://github.com/owner/app/issues/1`"


def test_footer_and_marker():
    f = footer(GL, 12)
    assert "Copied from `https://git.example/gitlab/grp/app/-/issues/12` by factory/mirror.py" in f
    assert f.rstrip().endswith("<!-- factory-mirror source=gitlab:grp/app#12 -->")
    assert marker(GL, 5, mr=True) == "<!-- factory-mirror source=gitlab:grp/app!5 -->"
    assert marker(GH, 5, mr=True) == "<!-- factory-mirror source=github:owner/app#5 -->"
    assert "/pull/5`" in footer(GH, 5, mr=True)


@pytest.mark.parametrize("text,kind", [
    ("key AKIAABCDEFGHIJKLMNOP here", "AWS access key"),
    ("glpat-abcdefghijklmnopqrst", "GitLab token"),
    ("ghp_" + "a" * 36, "GitHub token"),
    ("github_pat_" + "A1_" * 10, "GitHub fine-grained token"),
    ("-----BEGIN OPENSSH PRIVATE KEY-----", "private key"),
    ("-----BEGIN PRIVATE KEY-----", "private key"),
])
def test_secret_patterns(text, kind):
    assert secret_in(text) == kind


def test_no_secret_in_ordinary_text():
    assert secret_in("AKIA is a prefix; glpat- alone; ghp_short; BEGIN PUBLIC KEY") is None


# ---------------------------------------------------------------- issue


def test_issue_folds_cleaned_comments(tmp_path, kind, mkind):
    s = Setup(tmp_path, kind, mkind)
    assert s.tool.issue(12)["status"] == "created"
    (post,) = s.created()
    data = post[2]
    body = data.get("description") or data.get("body")
    assert data["title"] == "Counter is off by one"
    assert body.startswith("Seen by alice, see issue")
    assert "**bob** (2026-10-01):\n\nI can reproduce, cc carol" in body
    assert "changed the description" not in body          # GitLab system note
    assert "@" not in body.split("<!--")[0]
    assert marker(LIVE[kind], 12) in body
    assert s.state()["issue:" + LIVE[kind].ref(12)]["mirror"] == 3


def test_issue_comments_as_notes(tmp_path, kind, mkind):
    s = Setup(tmp_path, kind, mkind)
    s.tool.issue(12, comments="notes")
    notes = [c for c in s.mir.writes("POST") if "/issues/3/" in c[1]]
    assert len(notes) == 1 and notes[0][2]["body"].startswith("**bob** wrote on the live issue")
    assert "carol" in notes[0][2]["body"] and "@carol" not in notes[0][2]["body"]


def test_issue_is_idempotent_by_marker(tmp_path, kind, mkind):
    mir = mirror_routes(mkind, existing=[(7, "x\n" + marker(LIVE[kind], 12) + "\n")])
    s = Setup(tmp_path, kind, mkind, mir=mir)
    assert s.tool.issue(12)["status"] == "exists"
    assert not s.mir.writes()
    assert "already copied" in s.out.getvalue() and " 7 " in s.out.getvalue()


def test_marker_of_another_number_does_not_match(tmp_path, kind, mkind):
    mir = mirror_routes(mkind, existing=[(7, marker(LIVE[kind], 123))])
    s = Setup(tmp_path, kind, mkind, mir=mir)
    assert s.tool.issue(12)["status"] == "created"


def test_issue_is_idempotent_by_state(tmp_path, kind, mkind):
    s = Setup(tmp_path, kind, mkind)
    s.tool.issue(12)
    before = len(s.mir.calls)
    s2 = Setup(tmp_path, kind, mkind)
    assert s2.tool.issue(12)["status"] == "exists"
    assert not s2.mir.calls and not s2.src.calls
    assert before


def test_issue_dry_run_writes_nothing(tmp_path, kind, mkind):
    s = Setup(tmp_path, kind, mkind, dry_run=True)
    assert s.tool.issue(12)["status"] == "dry-run"
    assert not s.mir.writes() and not (tmp_path / "mirror-state.json").exists()
    assert "would create" in s.out.getvalue()


@pytest.mark.parametrize("issue,why", [
    ({"labels": ["Private"]}, "label 'Private'"),
    ({"body": "token glpat-abcdefghijklmnopqrstuv"}, "body matches a credential pattern (GitLab token)"),
    ({"title": "AKIAABCDEFGHIJKLMNOP leaked"}, "title matches"),
])
def test_issue_skip_rules(tmp_path, kind, mkind, issue, why):
    s = Setup(tmp_path, kind, mkind, src=source_routes(kind, issue=issue))
    r = s.tool.issue(12)
    assert r["status"] == "skipped" and why in r["reason"]
    assert not s.mir.writes()
    assert "glpat-abc" not in s.out.getvalue() and "AKIAABCD" not in s.out.getvalue()


def test_secret_in_a_comment_skips(tmp_path, kind, mkind):
    s = Setup(tmp_path, kind, mkind, src=source_routes(kind, notes=[("bob", "here: ghp_" + "z" * 36, False)]))
    assert "comment 1 matches" in s.tool.issue(12)["reason"]


def test_custom_skip_label(tmp_path, kind, mkind):
    s = Setup(tmp_path, kind, mkind, src=source_routes(kind, issue={"labels": ["security"]}), skip_labels=["security"])
    assert s.tool.issue(12)["status"] == "skipped"
    s2 = Setup(tmp_path / "b", kind, mkind, src=source_routes(kind, issue={"labels": ["private"]}), skip_labels=[])
    (tmp_path / "b").mkdir(exist_ok=True)
    assert s2.tool.issue(12)["status"] == "created"


def test_gitlab_confidential_issue_skipped(tmp_path, mkind):
    s = Setup(tmp_path, "gitlab", mkind, src=source_routes("gitlab", issue={"confidential": True}))
    assert s.tool.issue(12)["reason"] == "confidential"


def test_github_issue_that_is_a_pull_request(tmp_path, mkind):
    src = source_routes("github")
    src[("GET", "/repos/owner/app/issues/12")]["pull_request"] = {}
    s = Setup(tmp_path, "github", mkind, src=src)
    with pytest.raises(mirror.MirrorError, match="use `mr 12`"):
        s.tool.issue(12)


def test_labels_for_the_mirror(tmp_path, kind, mkind):
    s = Setup(tmp_path, kind, mkind, labels=["factory"])
    s.tool.issue(12)
    labels = s.created()[0][2]["labels"]
    assert labels in ("factory", ["factory"])


# ---------------------------------------------------------------- mr


def test_mr_pushes_head_and_opens_merge_request(tmp_path, kind, mkind):
    s = Setup(tmp_path, kind, mkind, source_token=SRC_TOKEN)
    assert s.tool.mr(5)["status"] == "created"
    subs = s.git.subs()
    ref = "refs/merge-requests/5/head" if kind == "gitlab" else "refs/pull/5/head"
    fetch = [x for x in subs if x[0] == "fetch" and LIVE[kind].git_url() in x][0]
    assert f"+{ref}:refs/factory-mirror/mr-5" in fetch
    push = [x for x in subs if x[0] == "push"][0]
    assert push == ["push", MIRROR[mkind].git_url(), "refs/factory-mirror/mr-5:refs/heads/live/mr-5"]
    (post,) = s.created("merge_requests" if mkind == "gitlab" else "pulls")
    d = post[2]
    assert (d.get("source_branch") or d.get("head")) == "live/mr-5"
    assert (d.get("target_branch") or d.get("base")) == "main"
    body = d.get("description") or d.get("body")
    assert body.startswith("Fixes issue") and "Thanks alice" in body and marker(LIVE[kind], 5, mr=True) in body


def _mr_post(mkind):
    return ("POST", "/projects/demo/app-mirror/merge_requests" if mkind == "gitlab" else "/repos/demo/app-mirror/pulls")


def _branch_missing(mkind):
    if mkind == "gitlab":
        return (404, {"message": "404 Source branch does not exist"})
    return (422, {"message": "Validation Failed", "errors": [{"field": "head", "code": "invalid"}]})


def test_mr_retries_while_the_pushed_branch_is_not_visible(tmp_path, kind, mkind):
    routes = mirror_routes(mkind)
    ok = routes[_mr_post(mkind)]
    answers = [_branch_missing(mkind), _branch_missing(mkind), ok]
    routes[_mr_post(mkind)] = lambda data: answers.pop(0)
    slept = []
    s = Setup(tmp_path, kind, mkind, mir=routes, source_token=SRC_TOKEN, sleep=slept.append)
    assert s.tool.mr(5) == {"status": "created", "mirror": 9}
    assert slept == [2, 4]
    assert len(s.created("merge_requests" if mkind == "gitlab" else "pulls")) == 3
    assert "not visible to the mirror's API yet" in s.out.getvalue()


def test_mr_other_errors_are_not_retried(tmp_path, kind, mkind):
    routes = mirror_routes(mkind)
    routes[_mr_post(mkind)] = (403, {"message": "403 Forbidden"})
    slept = []
    s = Setup(tmp_path, kind, mkind, mir=routes, source_token=SRC_TOKEN, sleep=slept.append)
    with pytest.raises(Exception, match="403"):
        s.tool.mr(5)
    assert slept == []


def test_mr_gives_up_after_the_last_try(tmp_path, kind, mkind):
    routes = mirror_routes(mkind)
    routes[_mr_post(mkind)] = _branch_missing(mkind)
    slept = []
    s = Setup(tmp_path, kind, mkind, mir=routes, source_token=SRC_TOKEN, sleep=slept.append)
    with pytest.raises(Exception):
        s.tool.mr(5)
    assert slept == [2, 4, 8, 16]


def test_mr_credentials_only_in_env(tmp_path, kind, mkind):
    s = Setup(tmp_path, kind, mkind, source_token=SRC_TOKEN)
    s.tool.mr(5)
    for argv, _cwd, env in s.git.calls:
        assert not any(TOKEN in a or SRC_TOKEN in a for a in argv)
        assert not any("@" in urllib.parse.urlsplit(a).netloc for a in argv if a.startswith("http"))
        if argv[3] == "push":
            assert env["FACTORY_MIRROR_GIT_PASS"] == TOKEN and env["GIT_ASKPASS"]
        if argv[3] == "fetch" and LIVE[kind].git_url() in argv:
            assert env["FACTORY_MIRROR_GIT_PASS"] == SRC_TOKEN
        assert env["GIT_TERMINAL_PROMPT"] == "0"


def test_public_source_fetch_has_no_credentials(tmp_path, kind, mkind):
    s = Setup(tmp_path, kind, mkind)
    s.tool.mr(5)
    fetch = [c for c in s.git.calls if c[0][3] == "fetch" and LIVE[kind].git_url() in c[0]][0]
    assert "FACTORY_MIRROR_GIT_PASS" not in fetch[2]


def test_mr_dry_run(tmp_path, kind, mkind):
    s = Setup(tmp_path, kind, mkind, dry_run=True)
    assert s.tool.mr(5)["status"] == "dry-run"
    assert not s.git.calls and not s.mir.writes()


def test_mr_skip_label(tmp_path, kind, mkind):
    s = Setup(tmp_path, kind, mkind, src=source_routes(kind, mr={"labels": ["confidential"]}))
    assert s.tool.mr(5)["status"] == "skipped"
    assert not s.git.calls


def test_mr_idempotent(tmp_path, kind, mkind):
    mir = mirror_routes(mkind, existing=[(9, marker(LIVE[kind], 5, mr=True))])
    if mkind == "gitlab":
        mir[("GET", "/projects/demo/app-mirror/issues")] = []
        mir[("GET", "/projects/demo/app-mirror/merge_requests")] = [
            {"iid": 9, "description": marker(LIVE[kind], 5, mr=True), "web_url": "u"}]
    else:
        mir[("GET", "/repos/demo/app-mirror/issues")][0]["pull_request"] = {}
    s = Setup(tmp_path, kind, mkind, mir=mir)
    assert s.tool.mr(5)["status"] == "exists"
    assert not s.git.calls and not s.mir.writes()
    assert "mirror mr 9" in s.out.getvalue()


def test_existing_workdir_must_be_the_mirror(tmp_path, kind, mkind):
    (tmp_path / "work" / ".git").mkdir(parents=True)
    s = Setup(tmp_path, kind, mkind, git=FakeGit(origin="https://elsewhere.example/x.git"))
    with pytest.raises(mirror.MirrorError, match="not a clone of the mirror"):
        s.tool.mr(5)
    s2 = Setup(tmp_path, kind, mkind, git=FakeGit(origin=MIRROR[mkind].git_url()))
    assert s2.tool.mr(5)["status"] == "created"
    assert ["fetch", "--no-tags", "--prune", "origin"] in s2.git.subs()


# ---------------------------------------------------------------- replay


def test_replay_reverts_and_files(tmp_path, kind, mkind):
    s = Setup(tmp_path, kind, mkind, src=source_routes(kind, issue={"state": "closed"}))
    r = s.tool.replay(12)
    assert r["status"] == "created", s.out.getvalue()
    subs = s.git.subs()
    assert ["checkout", "-f", "-B", "replay/issue-12", "origin/main"] in subs
    assert ["revert", "--no-edit", "-m", "1", FIX] in subs
    assert ["push", MIRROR[mkind].git_url(), "HEAD:refs/heads/replay/issue-12"] in subs
    (mr,) = s.created("merge_requests" if mkind == "gitlab" else "pulls")
    assert mr[2]["title"] == "replay: revert fix of #12"
    (issue,) = s.created()
    body = issue[2].get("description") or issue[2].get("body")
    assert "Comments on the live item" not in body       # comments give the fix away: off by default
    assert marker(LIVE[kind], 12, role="replay") in body
    rec = s.state()["replay:" + LIVE[kind].ref(12)]
    assert rec["fix_mr"] == 5 and rec["fix_sha"] == FIX and rec["replay_mr"] == 9 and rec["mirror"] == 3
    assert "Merge 9 before the crew takes 3" in s.out.getvalue()


def test_replay_squash_commit_has_no_mainline(tmp_path, kind, mkind):
    s = Setup(tmp_path, kind, mkind, src=source_routes(kind, issue={"state": "closed"}), git=FakeGit(parents=1))
    s.tool.replay(12)
    assert ["revert", "--no-edit", FIX] in s.git.subs()


def test_replay_commits_as_the_agent_identity(tmp_path, kind, mkind):
    # An isolated git config has no user: the revert must not fail as "does not revert cleanly".
    s = Setup(tmp_path, kind, mkind, src=source_routes(kind, issue={"state": "closed"}),
              identity=("kiro", "kiro@users.noreply.invalid"))
    assert s.tool.replay(12)["status"] == "created", s.out.getvalue()
    (revert,) = [c[0][3:] for c in s.git.calls if "revert" in c[0] and "--no-edit" in c[0]]
    assert revert[:4] == ["-c", "user.name=kiro", "-c", "user.email=kiro@users.noreply.invalid"]
    s = Setup(tmp_path / "default", kind, mkind, src=source_routes(kind, issue={"state": "closed"}))
    s.tool.replay(12)
    (revert,) = [c[0][3:] for c in s.git.calls if "revert" in c[0] and "--no-edit" in c[0]]
    assert "user.name=factory mirror" in revert


def test_replay_reports_gits_own_error(tmp_path, kind, mkind):
    git = FakeGit(revert_rc=128, revert_err="Committer identity unknown\n*** Please tell me who you are.")
    s = Setup(tmp_path, kind, mkind, src=source_routes(kind, issue={"state": "closed"}), git=git)
    r = s.tool.replay(12)
    assert r["status"] == "skipped" and "Committer identity unknown" in r["reason"], r
    assert "does not revert cleanly" not in r["reason"]


@pytest.mark.parametrize("arg, ok", [("kiro <kiro@users.noreply.invalid>", True), ("kiro", False)])
def test_git_identity_flag(tmp_path, kind, mkind, arg, ok):
    argv = ["--source-kind", kind, "--source-url", LIVE[kind].web, "--source-project", LIVE[kind].project,
            "--mirror-kind", mkind, "--mirror-url", MIRROR[mkind].web, "--mirror-project", MIRROR[mkind].project,
            "--mirror-token-env", "T", "--state", str(tmp_path / "s.json"), "--workdir", str(tmp_path / "w"),
            "--git-identity", arg, "replay", "12"]
    git = FakeGit()
    src = Fake(API[LIVE[kind].web], source_routes(kind, issue={"state": "closed"}), kind)
    mir = Fake(API[MIRROR[mkind].web], mirror_routes(mkind), mkind)
    rc = mirror.main(argv, env={"T": TOKEN}, transport=src, mirror_transport=mir, git=mirror.Git(git),
                     out=io.StringIO())
    assert (rc == 0) == ok
    if ok:
        assert any("user.name=kiro" in c[0] for c in git.calls)


def test_replay_conflict_aborts_and_skips(tmp_path, kind, mkind):
    s = Setup(tmp_path, kind, mkind, src=source_routes(kind, issue={"state": "closed"}), git=FakeGit(revert_rc=1))
    r = s.tool.replay(12)
    assert r["status"] == "skipped" and "does not revert cleanly" in r["reason"]
    subs = s.git.subs()
    assert ["revert", "--abort"] in subs
    assert not [x for x in subs if x[0] == "push"]
    assert not s.mir.writes()
    assert s.state()["replay:" + LIVE[kind].ref(12)]["skipped"]


def test_skipped_replay_is_tried_again_on_the_next_run(tmp_path, kind, mkind):
    s = Setup(tmp_path, kind, mkind, src=source_routes(kind, issue={"state": "closed"}), git=FakeGit(revert_rc=1))
    assert s.tool.replay(12)["status"] == "skipped"
    s.git.revert_rc = 0
    assert s.tool.replay(12)["status"] == "created", s.out.getvalue()
    assert not s.state()["replay:" + LIVE[kind].ref(12)].get("skipped")


def test_replay_changelog_only_conflict_keeps_current_notes(tmp_path, kind, mkind):
    git = FakeGit(revert_rc=1, unmerged="CHANGES.md\n")
    s = Setup(tmp_path, kind, mkind, src=source_routes(kind, issue={"state": "closed"}), git=git)
    r = s.tool.replay(12)
    assert r["status"] == "created", s.out.getvalue()
    subs = s.git.subs()
    assert ["checkout", "--ours", "--", "CHANGES.md"] in subs and ["add", "--", "CHANGES.md"] in subs
    assert ["-c", "core.editor=true", "revert", "--continue"] in subs
    assert ["revert", "--abort"] not in subs
    assert "kept the current CHANGES.md" in s.out.getvalue()


def test_replay_code_conflict_still_skips(tmp_path, kind, mkind):
    git = FakeGit(revert_rc=1, unmerged="CHANGES.md\napp/counter.py\n")
    s = Setup(tmp_path, kind, mkind, src=source_routes(kind, issue={"state": "closed"}), git=git)
    assert s.tool.replay(12)["status"] == "skipped"
    assert ["revert", "--abort"] in s.git.subs() and not s.mir.writes()


def test_replay_fix_not_on_mirror(tmp_path, kind, mkind):
    s = Setup(tmp_path, kind, mkind, src=source_routes(kind, issue={"state": "closed"}), git=FakeGit(ancestor=1))
    r = s.tool.replay(12)
    assert r["status"] == "skipped" and "not on the mirror" in r["reason"]
    assert not [x for x in s.git.subs() if x[0] in ("revert", "push")]


def test_replay_needs_a_closed_issue(tmp_path, kind, mkind):
    s = Setup(tmp_path, kind, mkind)
    assert "open" in s.tool.replay(12)["reason"]
    assert not s.git.calls


def test_replay_without_merged_fix(tmp_path, kind, mkind):
    s = Setup(tmp_path, kind, mkind, src=source_routes(kind, issue={"state": "closed"}, fix="none"))
    r = s.tool.replay(12)
    assert r["status"] == "skipped" and "no merged" in r["reason"]


def test_replay_dry_run(tmp_path, kind, mkind):
    s = Setup(tmp_path, kind, mkind, src=source_routes(kind, issue={"state": "closed"}), dry_run=True)
    assert s.tool.replay(12)["status"] == "dry-run"
    assert not s.git.calls and not s.mir.writes()
    assert "would revert ffffffffffff" in s.out.getvalue()


def test_replay_with_comments(tmp_path, kind, mkind):
    s = Setup(tmp_path, kind, mkind, src=source_routes(kind, issue={"state": "closed"}))
    s.tool.replay(12, comments="fold")
    body = s.created()[0][2].get("description") or s.created()[0][2].get("body")
    assert "Comments on the live item" in body


def test_github_fix_must_be_the_closing_commit(tmp_path, mkind):
    src = source_routes("github", issue={"state": "closed"})
    src[("GET", "/repos/owner/app/issues/12/timeline")][1]["commit_id"] = "9" * 40
    s = Setup(tmp_path, "github", mkind, src=src)
    r = s.tool.replay(12)
    assert r["status"] == "skipped" and "no merged pull request" in r["reason"]


def _gh_multi_commit(how):
    """GitHub source routes for a pull request of two commits merged by `how` (squash | rebase | merge)."""
    r_ = "/repos/owner/app"
    src = source_routes("github", issue={"state": "closed"})
    first = {"message": "Fix the counter", "author": {"date": "2026-10-01T09:00:00Z"}, "tree": {"sha": "t1"}}
    last = {"message": "Add a test", "author": {"date": "2026-10-01T09:30:00Z"}, "tree": {"sha": "t2"}}
    src[("GET", f"{r_}/pulls/5/commits")] = [{"sha": "1" * 40, "commit": first}, {"sha": "2" * 40, "commit": last}]
    parents = [{"sha": "8" * 40}, {"sha": "2" * 40}] if how == "merge" else [{"sha": "8" * 40}]
    # Squash and rebase both carry the head's tree: the parent tells them apart.
    src[("GET", f"{r_}/git/commits/{FIX}")] = {"sha": FIX, "parents": parents, "tree": {"sha": "t2"},
                                               "message": "Fix the counter (#5)" if how == "squash" else "Add a test"}
    src[("GET", f"{r_}/git/commits/{'8' * 40}")] = (
        {"message": "Fix the counter", "author": {"date": "2026-10-01T09:00:00Z"}} if how == "rebase"
        else {"message": "Release 1.2", "author": {"date": "2026-09-30T00:00:00Z"}})
    return src


@pytest.mark.parametrize("dry_run", [False, True])
@pytest.mark.parametrize("how, reverted", [("squash", True), ("merge", True), ("rebase", False)])
def test_github_squash_of_several_commits_is_not_a_rebase(tmp_path, mkind, how, reverted, dry_run):
    parents = 2 if how == "merge" else 1
    s = Setup(tmp_path, "github", mkind, src=_gh_multi_commit(how), git=FakeGit(parents=parents), dry_run=dry_run)
    r = s.tool.replay(12)
    if not reverted:
        assert r["status"] == "skipped" and "merged by rebase (2 commits" in r["reason"], r
        assert not s.git.calls  # the dry run says the same, before any git
        return
    assert r["status"] == ("dry-run" if dry_run else "created"), s.out.getvalue()
    if not dry_run:
        want = ["revert", "--no-edit"] + (["-m", "1"] if how == "merge" else []) + [FIX]
        assert want in s.git.subs()


def test_gitlab_fast_forward_fix_is_skipped(tmp_path, mkind):
    src = source_routes("gitlab", issue={"state": "closed"})
    src[("GET", "/projects/grp/app/merge_requests/5")]["merge_commit_sha"] = None
    s = Setup(tmp_path, "gitlab", mkind, src=src)
    assert "fast-forward" in s.tool.replay(12)["reason"]


# ---------------------------------------------------------------- compare


def test_compare(tmp_path, kind, mkind):
    s = Setup(tmp_path, kind, mkind, src=source_routes(kind, issue={"state": "closed"}))
    s.tool.replay(12)
    r = s.tool.compare(12, post=True)
    md = r["markdown"]
    assert r["crew_mr"] == 11
    assert "| files | 2 | 2 |" in md
    assert "| lines | +13 / -1 | +3 / -1 |" in md
    assert "Files both touched: 1 of the person's 2: `app/counter.py`" in md
    assert "Only the person: `tests/test_counter.py`" in md
    assert "Only the crew: `app/util.py`" in md
    assert "The crew's merge request adds or changes a test file: no" in md
    assert "The person's fix adds or changes a test file: yes" in md
    posted = [c for c in s.mir.writes("POST") if "/11/" in c[1]]
    assert posted and posted[0][2]["body"] == md


def test_compare_without_replay(tmp_path, kind, mkind):
    s = Setup(tmp_path, kind, mkind)
    with pytest.raises(mirror.MirrorError, match="no replay"):
        s.tool.compare(12)


def test_compare_explicit_crew_mr_no_post(tmp_path, kind, mkind):
    s = Setup(tmp_path, kind, mkind, src=source_routes(kind, issue={"state": "closed"}))
    s.tool.replay(12)
    n = len(s.mir.writes())
    assert s.tool.compare(12, crew_mr=11)["crew_mr"] == 11
    assert len(s.mir.writes()) == n


@pytest.mark.parametrize("path,test", [
    ("tests/test_a.py", True), ("src/foo_test.go", True), ("web/a.test.tsx", True), ("a.spec.ts", True),
    ("src/FooTest.java", True), ("x/__tests__/a.js", True), ("src/contest.py", False), ("app/main.py", False),
])
def test_is_test_file(path, test):
    assert mirror.is_test_file(path) is test


# ---------------------------------------------------------------- the source is read only


def _all_commands(s):
    s.tool.issue(12)
    s.tool.mr(5)
    s2_src = source_routes(s.live.kind, issue={"state": "closed"})
    s.src.routes.update(s2_src)
    s.tool.replay(12)
    s.tool.compare(12, post=True)


def test_source_only_gets(tmp_path, kind, mkind):
    s = Setup(tmp_path, kind, mkind, source_token=SRC_TOKEN)
    _all_commands(s)
    assert s.src.calls and all(c[0] == "GET" and c[2] is None for c in s.src.calls)
    assert s.mir.writes()
    for argv, _cwd, _env in s.git.calls:
        if argv[3] == "push":
            assert LIVE[kind].git_url() not in argv and MIRROR[mkind].git_url() in argv
        assert not (argv[3] in ("remote",) and "add" in argv)


def test_source_clients_have_no_write_methods():
    for cls in (mirror.GitLabSource, mirror.GitHubSource):
        names = [n for n in dir(cls) if not n.startswith("__")]
        assert not [n for n in names if any(w in n for w in ("create", "post", "put", "push", "update",
                                                              "delete", "comment_", "note_", "merge("))]
    assert [n for n in dir(mirror._ReadOnlyHttp) if not n.startswith("_")] == ["get", "pages"]


def test_source_transport_refuses_writes(kind):
    calls = []
    t = mirror._GetOnly(lambda *a: calls.append(a) or (200, b"{}"))
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        with pytest.raises(mirror.MirrorError, match="read only"):
            t(method, "https://x/api", {}, b"{}")
    assert not calls
    src = mirror.make_source(LIVE[kind], "", t)
    with pytest.raises(mirror.MirrorError):
        src.http._h.call("POST", "/x", {"a": 1})


def test_push_to_the_live_repository_is_refused(tmp_path, kind, mkind):
    s = Setup(tmp_path, kind, mkind)
    s.tool.mlive = s.live
    with pytest.raises(mirror.MirrorError, match="same"):
        s.tool._push("HEAD", "x")
    assert not [c for c in s.git.calls if c[0][3] == "push"]


# ---------------------------------------------------------------- cross-forge and CLI


def test_output_is_the_same_on_every_combination(tmp_path, kind, mkind):
    s = Setup(tmp_path, kind, mkind, src=source_routes(kind, issue={"state": "closed"}))
    s.tool.replay(12)
    md = s.tool.compare(12)["markdown"]
    assert "| person (live merge request 5) | crew (mirror merge request 11) |" in md
    assert s.out.getvalue().startswith("replay of live issue 12: revert merge request 9 ")
    mr = s.created("merge_requests" if mkind == "gitlab" else "pulls")[0][2]
    body = mr.get("description") or mr.get("body")
    assert body.startswith(f"Reverts the fix of live issue 12 (live merge request 5, commit `{FIX}`)")


def _cli(tmp_path, kind, mkind, *args, env=None, src=None, git=None):
    live, ml = LIVE[kind], MIRROR[mkind]
    srcf = Fake(API[live.web], src if src is not None else source_routes(kind), kind)
    mirf = Fake(API[ml.web], mirror_routes(mkind), kind)
    out, err = io.StringIO(), io.StringIO()
    argv = ["--source-kind", kind, "--source-url", live.web, "--source-project", live.project,
            "--source-token-env", "LIVE_T", "--mirror-kind", mkind, "--mirror-url", ml.web, "--mirror-project", ml.project,
            "--mirror-token-env", "MIRROR_T", "--state", str(tmp_path / "s.json"),
            "--workdir", str(tmp_path / "w"), *args]
    env = {"MIRROR_T": TOKEN, "LIVE_T": SRC_TOKEN} if env is None else env
    import contextlib
    with contextlib.redirect_stderr(err):
        rc = mirror.main(argv, env=env, transport=srcf, mirror_transport=mirf, git=mirror.Git(git or FakeGit()),
                         out=out)
    return rc, out.getvalue(), err.getvalue(), srcf, mirf


def test_cli_issue(tmp_path, kind, mkind):
    rc, out, err, srcf, mirf = _cli(tmp_path, kind, mkind, "issue", "12")
    assert rc == 0, err
    assert "created mirror issue 3" in out
    assert TOKEN not in out + err and SRC_TOKEN not in out + err


def test_cli_needs_mirror_token(tmp_path, kind, mkind):
    rc, _o, err, _s, _m = _cli(tmp_path, kind, mkind, "issue", "12", env={})
    assert rc == 2 and "MIRROR_T" in err


def test_cli_refuses_mirror_equal_to_live(tmp_path):
    live = LIVE["gitlab"]
    rc = mirror.main(["--source-kind", "gitlab", "--source-url", live.web, "--source-project", live.project,
                      "--mirror-project", live.project, "--mirror-token-env", "M", "issue", "1"],
                     env={"M": "x"}, out=io.StringIO())
    assert rc == 2


def test_cli_forge_error_hides_tokens(tmp_path, kind, mkind):
    src = source_routes(kind)
    key = ("GET", "/projects/grp/app/issues/12") if kind == "gitlab" else ("GET", "/repos/owner/app/issues/12")
    src[key] = (500, {"message": f"boom {SRC_TOKEN}"})
    rc, _o, err, _s, _m = _cli(tmp_path, kind, mkind, "issue", "12", src=src)
    assert rc == 1 and "HTTP 500" in err and SRC_TOKEN not in err


def test_cli_git_error_hides_token(tmp_path, kind, mkind):
    class Bad(FakeGit):
        def __call__(self, argv, cwd, env):
            if argv[3] == "push":
                self.calls.append((argv, cwd, env))
                return 1, "", f"fatal: auth failed for {TOKEN}"
            return super().__call__(argv, cwd, env)
    rc, _o, err, _s, _m = _cli(tmp_path, kind, mkind, "mr", "5", git=Bad())
    assert rc == 1 and "git push failed" in err and TOKEN not in err


def test_askpass_script_reads_env_only(tmp_path):
    g = mirror.Git(lambda *a: (0, "", ""))
    path = g.askpass()
    text = open(path).read()
    assert "$FACTORY_MIRROR_GIT_PASS" in text and TOKEN not in text
    import os
    import stat
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o700
    import subprocess
    r = subprocess.run([path, "Password for 'https://x':"], capture_output=True, text=True,
                       env={"FACTORY_MIRROR_GIT_PASS": "pw", "FACTORY_MIRROR_GIT_USER": "u"})
    assert r.stdout == "pw\n"
    r = subprocess.run([path, "Username for 'https://x':"], capture_output=True, text=True,
                       env={"FACTORY_MIRROR_GIT_PASS": "pw", "FACTORY_MIRROR_GIT_USER": "u"})
    assert r.stdout == "u\n"


# ---------------------------------------------------------------- with real git


def _sh(*args, cwd):
    import subprocess
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def _real_mirror(tmp_path, conflict=False):
    """A bare mirror repository whose main holds a merge commit (the person's fix)."""
    import subprocess
    seed = tmp_path / "seed"
    seed.mkdir()
    _sh("init", "-q", "-b", "main", cwd=seed)
    (seed / "counter.py").write_text("n = 0\n")
    _sh("add", ".", cwd=seed)
    _sh("commit", "-qm", "base", cwd=seed)
    _sh("checkout", "-qb", "fix", cwd=seed)
    (seed / "counter.py").write_text("n = 1\n")
    _sh("commit", "-qam", "fix", cwd=seed)
    _sh("checkout", "-q", "main", cwd=seed)
    _sh("merge", "-q", "--no-ff", "-m", "Merge fix", "fix", cwd=seed)
    sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=seed, capture_output=True, text=True).stdout.strip()
    if conflict:
        (seed / "counter.py").write_text("n = 2\n")
        _sh("commit", "-qam", "later change", cwd=seed)
    bare = tmp_path / "srv" / "demo" / "app-mirror.git"
    bare.parent.mkdir(parents=True)
    _sh("clone", "-q", "--bare", str(seed), str(bare), cwd=tmp_path)
    return sha, bare


@pytest.mark.parametrize("conflict", [False, True])
def test_replay_with_real_git(tmp_path, monkeypatch, kind, mkind, conflict):
    for k, v in {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@x", "GIT_COMMITTER_NAME": "t",
                 "GIT_COMMITTER_EMAIL": "t@x", "GIT_CONFIG_GLOBAL": "/dev/null"}.items():
        monkeypatch.setenv(k, v)
    sha, bare = _real_mirror(tmp_path, conflict)
    src = source_routes(kind, issue={"state": "closed"})
    for key, v in src.items():
        if isinstance(v, dict) and v.get("merge_commit_sha") == FIX:
            v["merge_commit_sha"] = sha
        if isinstance(v, list):
            for e in v:
                if isinstance(e, dict) and e.get("commit_id") == FIX:
                    e["commit_id"] = sha
    s = Setup(tmp_path, kind, mkind, src=src)
    s.tool.git = mirror.Git()
    s.tool.mlive = Live(mkind, "file://" + str(tmp_path / "srv"), "demo/app-mirror")
    r = s.tool.replay(12)
    import subprocess
    heads = subprocess.run(["git", "branch", "--list"], cwd=bare, capture_output=True, text=True).stdout
    if conflict:
        assert r["status"] == "skipped" and "does not revert cleanly" in r["reason"]
        assert "replay/issue-12" not in heads
        return
    assert r["status"] == "created", s.out.getvalue()
    assert "replay/issue-12" in heads
    show = subprocess.run(["git", "show", "replay/issue-12:counter.py"], cwd=bare, capture_output=True,
                          text=True).stdout
    assert show == "n = 0\n"


# ---------------------------------------------------------------- batch


class HFake(Fake):
    """A recorded transport that also answers headers: `script(method, path, n)` -> (status or None, headers)."""

    def __init__(self, base, routes, kind, script=None):
        super().__init__(base, routes, kind)
        self.script = script or (lambda method, path, n: (None, {}))

    def __call__(self, method, url, headers, body):
        status, data = super().__call__(method, url, headers, body)
        override, h = self.script(method, self.calls[-1][1], len(self.calls))
        return (override or status), (b'{"message":"API rate limit exceeded"}' if override else data), h


class Clock:
    def __init__(self, t=1_800_000_000.0):
        self.t, self.sleeps = t, []

    def time(self):
        return self.t

    def sleep(self, s):
        self.sleeps.append(s)
        self.t += s


ISSUES = [(1, "2026-01-01T00:00:00Z", 0, ["bug"]), (2, "2026-01-03T00:00:00Z", 2, [])]
MRS = [(3, "2026-01-02T00:00:00Z", ["feat"]), (4, "2026-01-04T00:00:00Z", [])]


def backlog_routes(kind, issues=ISSUES, mrs=MRS):
    note = {"body": "I see it too, cc @carol", "created_at": "2026-01-05T00:00:00Z"}
    if kind == "gitlab":
        p = "/projects/grp/app"
        r = {("GET", f"{p}/issues"): [{"iid": n, "title": f"Issue {n}", "description": f"Body {n} by @alice",
                                       "labels": labels, "state": "opened", "confidential": False,
                                       "user_notes_count": c, "created_at": at} for n, at, c, labels in issues],
             ("GET", f"{p}/merge_requests"): [{"iid": n, "title": f"MR {n}", "description": "Fixes #1",
                                               "labels": labels, "state": "opened", "sha": str(n) * 40,
                                               "user_notes_count": 1, "created_at": at} for n, at, labels in mrs]}
        for n, _at, c, _l in issues:
            if c:
                r[("GET", f"{p}/issues/{n}/notes")] = [dict(note, author={"username": "bob"}, system=False)] * c
        return r
    r_ = "/repos/owner/app"
    rows = [{"number": n, "title": f"Issue {n}", "body": f"Body {n} by @alice", "labels": [{"name": x} for x in labels],
             "state": "open", "comments": c, "created_at": at} for n, at, c, labels in issues]
    rows += [{"number": n, "title": f"MR {n}", "body": "Fixes #1", "labels": [{"name": x} for x in labels],
              "state": "open", "comments": 1, "created_at": at, "pull_request": {"url": "x"}, "draft": False}
             for n, at, labels in mrs]
    r = {("GET", f"{r_}/issues"): rows}
    for n, _at, c, _l in issues:
        if c:
            r[("GET", f"{r_}/issues/{n}/comments")] = [dict(note, user={"login": "bob"})] * c
    return r


def _batch(tmp_path, kind, mkind, *args, routes=None, script=None, clock=None, git=None, mir=None):
    live, ml = LIVE[kind], MIRROR[mkind]
    srcf = HFake(API[live.web], routes if routes is not None else backlog_routes(kind), kind, script)
    mirf = Fake(API[ml.web], mir if mir is not None else mirror_routes(mkind), mkind)
    git = git or FakeGit()
    clock = clock or Clock()
    out, err = io.StringIO(), io.StringIO()
    argv = ["--source-kind", kind, "--source-url", live.web, "--source-project", live.project,
            "--mirror-kind", mkind, "--mirror-url", ml.web, "--mirror-project", ml.project,
            "--mirror-token-env", "MIRROR_T", "--state", str(tmp_path / "s.json"),
            "--workdir", str(tmp_path / "w"), "batch", *args]
    import contextlib
    with contextlib.redirect_stderr(err):
        rc = mirror.main(argv, env={"MIRROR_T": TOKEN}, transport=srcf, mirror_transport=mirf, git=mirror.Git(git),
                         out=out, clock=clock.time, sleep=clock.sleep)
    return rc, out.getvalue() + err.getvalue(), srcf, mirf, git


def _created(mirf, mkind):
    """(kind, body) of every item created on the mirror, in order."""
    out = []
    for m, path, data in mirf.writes("POST"):
        if path.endswith("/issues"):
            out.append(("issue", data.get("description") or data.get("body"), data.get("labels")))
        elif path.endswith(("/merge_requests", "/pulls")):
            out.append(("mr", data.get("description") or data.get("body"), data.get("labels")))
    return out


def _state(tmp_path):
    with open(tmp_path / "s.json") as f:
        return json.load(f)["items"]


def test_batch_copies_a_backlog_oldest_first(tmp_path, kind, mkind):
    rc, out, srcf, mirf, git = _batch(tmp_path, kind, mkind)
    assert rc == 0, out
    made = _created(mirf, mkind)
    # Oldest first across kinds: issue 1, MR 3, issue 2, MR 4. On GitHub the pull requests in
    # /issues became merge requests, not issues.
    assert [k for k, _b, _l in made] == ["issue", "mr", "issue", "mr"]
    assert "Body 1 by alice" in made[0][1] and "Labels on the live item: `bug`" in made[0][1]
    assert "Labels on the live item: `feat`" in made[1][1]
    assert "Labels on the live item" not in made[2][1] and "I see it too, cc carol" in made[2][1]
    assert all(not labels for _k, _b, labels in made)        # nothing created as a label on the mirror
    paths = [c[1] for c in srcf.calls]
    # One listing per kind (GitHub: one for both), comments only for the item that has some,
    # never a per-item read.
    assert [p for p in paths if p.endswith(("/notes", "/comments"))] == \
        [p for p in paths if "/issues/2/" in p] and len([p for p in paths if "/issues/2/" in p]) == 1
    assert not [p for p in paths if p.rstrip("/").split("/")[-1].isdigit()]
    assert len(srcf.calls) == (3 if kind == "gitlab" else 2)
    assert all(c[0] == "GET" and c[2] is None for c in srcf.calls)
    fetches = [s for s in git.subs() if s[0] == "fetch" and LIVE[kind].git_url() in s]
    ref = "refs/merge-requests/{}/head" if kind == "gitlab" else "refs/pull/{}/head"
    assert len(fetches) == 1 and f"+{ref.format(3)}:refs/factory-mirror/mr-3" in fetches[0] \
        and f"+{ref.format(4)}:refs/factory-mirror/mr-4" in fetches[0]
    assert [s[-1] for s in git.subs() if s[0] == "push"] == ["refs/factory-mirror/mr-3:refs/heads/live/mr-3",
                                                            "refs/factory-mirror/mr-4:refs/heads/live/mr-4"]
    assert "issues: 2 copied, 0 already on the mirror, 0 skipped, 0 failed" in out
    assert "merge requests: 2 copied" in out and f"API calls: source {len(srcf.calls)}, mirror " in out
    assert "slept 0s" in out
    # A rerun copies nothing and reads only the listing.
    rc, out, srcf, mirf, _g = _batch(tmp_path, kind, mkind)
    assert rc == 0 and not mirf.writes() and "issues: 0 copied, 2 already on the mirror" in out
    assert len(srcf.calls) == (2 if kind == "gitlab" else 1)


def test_batch_newest_first_limit_and_what(tmp_path, kind):
    rc, out, _s, mirf, _g = _batch(tmp_path, kind, "gitlab", "--what", "issues", "--newest-first", "--limit", "1")
    assert rc == 0
    made = _created(mirf, "gitlab")
    assert len(made) == 1 and "Body 2" in made[0][1]
    assert "1 to copy this run" in out and "merge requests: 0 copied" in out


def test_batch_marker_on_the_mirror_counts_as_copied(tmp_path, kind):
    mir = mirror_routes("gitlab", existing=[(7, "copy" + footer(LIVE[kind], 1))])
    rc, out, _s, mirf, _g = _batch(tmp_path, kind, "gitlab", "--what", "issues", mir=mir)
    assert rc == 0 and len(_created(mirf, "gitlab")) == 1
    assert "issues: 1 copied, 1 already on the mirror" in out
    # The mirror's markers are read once for the batch, not once per item.
    assert len([c for c in mirf.calls if c[0] == "GET" and c[1].endswith("/issues")]) == 1


def _limit_headers(kind, remaining, reset):
    if kind == "github":
        return {"X-RateLimit-Remaining": str(remaining), "X-RateLimit-Reset": str(int(reset))}
    return {"RateLimit-Remaining": str(remaining), "RateLimit-Reset": str(int(reset))}


def test_batch_sleeps_on_a_rate_limit_answer(tmp_path, kind):
    clock = Clock()
    reset = clock.t + 1200
    hit = []

    def script(method, path, n):
        if path.endswith(("/issues/2/notes", "/issues/2/comments")) and not hit:
            hit.append(n)
            if kind == "github":
                return 403, _limit_headers(kind, 0, reset)
            return 429, {"Retry-After": "30"}
        return None, {}

    rc, out, srcf, mirf, _g = _batch(tmp_path, kind, "gitlab", "--what", "issues", script=script, clock=clock)
    assert rc == 0, out
    want = 1201 if kind == "github" else 30
    assert clock.sleeps == [want]
    lines = [x for x in out.splitlines() if x.startswith("rate limit on ")]
    when = datetime_utc(1_800_000_000 + want)
    assert len(lines) == 1 and f"sleeping {want}s until {when}" in lines[0]
    assert len(_created(mirf, "gitlab")) == 2 and f"slept {want}s" in out


def datetime_utc(t):
    import datetime
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def test_batch_sleeps_before_a_call_when_few_are_left(tmp_path, kind):
    clock = Clock()
    reset = clock.t + 600
    first = "/projects/grp/app/issues" if kind == "gitlab" else "/repos/owner/app/issues"

    def script(method, path, n):
        return None, (_limit_headers(kind, 1, reset) if path == first else _limit_headers(kind, 59, reset + 3600))

    rc, out, srcf, _m, _g = _batch(tmp_path, kind, "gitlab", "--what", "issues", script=script, clock=clock)
    assert rc == 0, out
    assert clock.sleeps == [601] and all(c[0] == "GET" for c in srcf.calls)
    assert "(1 requests left): sleeping 601s" in out


def test_batch_stops_at_max_wait_and_resumes(tmp_path, kind):
    clock = Clock()
    last_listing = "/projects/grp/app/merge_requests" if kind == "gitlab" else "/repos/owner/app/issues"

    def script(method, path, n):
        return None, (_limit_headers(kind, 0, clock.t + 3000) if path == last_listing else {})

    rc, out, srcf, mirf, _g = _batch(tmp_path, kind, "gitlab", "--max-wait", "60", script=script, clock=clock)
    # Issue 1 and merge request 3 need no API call of the source; issue 2's comments do, and
    # the wait for them is past --max-wait: a clean stop with the progress saved, before 4.
    assert rc == 3, out
    assert clock.sleeps == [] and "batch stopped: rate limit on" in out and "past --max-wait 60s" in out
    assert set(_state(tmp_path)) == {f"issue:{LIVE[kind].ref(1)}", f"mr:{LIVE[kind].ref(3, mr=True)}"}
    rc, out, srcf, mirf, _g = _batch(tmp_path, kind, "gitlab", clock=clock)
    assert rc == 0, out
    made = _created(mirf, "gitlab")
    assert [k for k, _b, _l in made] == ["issue", "mr"] and "Body 2" in made[0][1]
    assert "issues: 1 copied, 1 already on the mirror" in out and "merge requests: 1 copied, 1 already" in out
    assert len(_state(tmp_path)) == 4


def test_batch_failed_item_is_retried_once_then_listed(tmp_path, kind):
    mir = mirror_routes("gitlab")
    mir[("POST", "/projects/demo/app-mirror/issues")] = (500, {"message": "boom"})
    args = ("--what", "issues")
    rc, out, *_ = _batch(tmp_path, kind, "gitlab", *args, mir=mir)
    assert rc == 1 and "(retried on the next run)" in out
    key = f"issue:{LIVE[kind].ref(1)}"
    assert _state(tmp_path)[key]["attempts"] == 1 and "HTTP 500" in _state(tmp_path)[key]["failed"]
    rc, out, *_ = _batch(tmp_path, kind, "gitlab", *args, mir=mir)
    assert rc == 1 and "(will not be retried)" in out and _state(tmp_path)[key]["attempts"] == 2
    rc, out, _s, mirf, _g = _batch(tmp_path, kind, "gitlab", *args, mir=mir)
    assert rc == 1 and not mirf.writes()
    assert f"failed twice, not retried: {key}: HTTP 500" in out
    assert "issues: 0 copied, 0 already on the mirror, 0 skipped, 2 failed" in out


def test_batch_skip_rules_still_hold(tmp_path, kind):
    routes = backlog_routes(kind, issues=[(1, "2026-01-01T00:00:00Z", 0, ["private"]),
                                          (2, "2026-01-02T00:00:00Z", 0, [])], mrs=[])
    key = ("GET", "/projects/grp/app/issues") if kind == "gitlab" else ("GET", "/repos/owner/app/issues")
    routes[key][1]["description" if kind == "gitlab" else "body"] = "token " + "ghp_" + "a" * 36
    rc, out, _s, mirf, _g = _batch(tmp_path, kind, "gitlab", "--what", "issues", routes=routes)
    assert rc == 0 and not _created(mirf, "gitlab")
    assert "issues: 0 copied, 0 already on the mirror, 2 skipped" in out


def test_batch_dry_run_writes_nothing(tmp_path, kind, mkind):
    rc, out, _s, mirf, git = _batch(tmp_path, kind, mkind, "--dry-run")
    assert rc == 0 and not mirf.writes() and not git.calls
    assert "issues: 2 would be copied" in out and not (tmp_path / "s.json").exists()


def test_batch_falls_back_to_one_fetch_per_head(tmp_path, kind):
    class OneAtATime(FakeGit):
        def __call__(self, argv, cwd, env):
            if argv[3] == "fetch" and len([a for a in argv if a.startswith("+refs/")]) > 1:
                self.calls.append((list(argv), cwd, dict(env)))
                return 128, "", "fatal: couldn't find remote ref refs/pull/4/head"
            return super().__call__(argv, cwd, env)

    rc, out, _s, mirf, git = _batch(tmp_path, kind, "gitlab", "--what", "mrs", git=OneAtATime())
    assert rc == 0, out
    assert "fetching 2 heads at once failed" in out and "one by one" in out
    single = [s for s in git.subs() if s[0] == "fetch" and LIVE[kind].git_url() in s and len(s) == 4]
    assert len(single) == 2 and len(_created(mirf, "gitlab")) == 2


def test_rate_limited_source_still_refuses_writes(kind):
    calls = []
    rl = mirror.RateLimit(lambda *a: calls.append(a) or (200, b"{}", {}))
    src = mirror.make_source(LIVE[kind], "", rl)
    with pytest.raises(mirror.MirrorError, match="read only"):
        src.http._h.call("POST", "/x", {"a": 1})
    assert not calls and rl.calls == 0
    assert "list_items" in dir(type(src))


def test_cli_batch_takes_no_number_and_others_need_one(tmp_path, kind):
    with pytest.raises(SystemExit):
        mirror.parse_args(["--source-kind", kind, "--source-url", "x", "--source-project", "a/b",
                           "--mirror-project", "c/d", "--mirror-token-env", "T", "issue"])
    a = mirror.parse_args(["--source-kind", kind, "--source-url", "x", "--source-project", "a/b",
                           "--mirror-project", "c/d", "--mirror-token-env", "T", "batch"])
    assert a.number is None and a.oldest_first and a.what == "all" and a.items == "open"
