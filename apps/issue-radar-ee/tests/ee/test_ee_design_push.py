"""Issues plan D2 (#49): `ee-design` publishes a design as the person, within a
fixed list, and refuses the rest.

The forge is the step runner's local bare repository (``test_ee_steps.gw``), so
the gateway's own repository, the copy out of the design clone, the content check
and the push are the real ones. The forge's API answers are read from that bare
repository by small stubs.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from kirocrew_ee.issue_radar.backend import ee_creds, ee_design, ee_design_cmd, ee_steps, identity

from .test_ee_design import OPERATOR_TOKEN, REPO, SECRETS, _g, _start, dg  # noqa: F401 - dg is a fixture
from .test_ee_steps import AUTO_TOKEN, GIT, gw  # noqa: F401 - gw is a fixture

pytestmark = pytest.mark.skipif(not GIT, reason="no git")

BRANCH = "feature/offline-cart"
DESIGN = "docs/designs/offline-cart.md"


def _forge_ref(bare: Path, branch: str) -> str | None:
    out = subprocess.run([GIT, "rev-parse", "-q", "--verify", f"refs/heads/{branch}^{{commit}}"], cwd=bare,
                         capture_output=True, text=True, check=False)
    return out.stdout.strip() or None


@pytest.fixture
def dp(dg, monkeypatch):  # noqa: F811
    """A started design with a linked chat, on a forge that takes push options."""
    bare = dg.gw.bare
    _g(bare, "config", "receive.advertisePushOptions", "true")
    forge = SimpleNamespace(protected=["main"], open=True, request_open=False, calls=[])
    monkeypatch.setattr(ee_design, "_request_open", lambda ctx, branch: forge.request_open)
    monkeypatch.setattr(ee_design, "_branch_head", lambda ctx, branch: _forge_ref(bare, branch))
    monkeypatch.setattr(ee_design, "_protections", lambda ctx, branch: list(forge.protected))
    monkeypatch.setattr(ee_design, "_issue_open", lambda ctx, number: forge.open)
    monkeypatch.setattr(ee_design, "_file_at", lambda ctx, path, sha: subprocess.run(
        [GIT, "cat-file", "-e", f"{sha}:{path}"], cwd=bare, capture_output=True, check=False).returncode == 0)

    def file_text(ctx, path, sha):  # #580: what the forge has of the design file at the commit
        out = subprocess.run([GIT, "show", f"{sha}:{path}"], cwd=bare, capture_output=True, text=True, check=False)
        return out.stdout if out.returncode == 0 else None

    monkeypatch.setattr(ee_design, "_file_text", file_text)
    # #583: a step's text has to stand under its step in the file. The tests of other rules
    # commit files without the texts they propose; the tests of #583 set `dp.forge.texts`.
    from kirocrew_ee.issue_radar.backend import ee_design_route

    forge.texts = False
    real_text_problem = ee_design_route.text_problem
    monkeypatch.setattr(ee_design_route, "text_problem",
                        lambda text, texts: real_text_problem(text, texts) if forge.texts else None)
    real = ee_steps._git

    def git(args, *, cwd, token=None, **kw):  # which git ran where, and with whose token
        plain = list(args)
        while plain[:1] == ["-c"]:  # the gateway's pinned settings come first
            forge.pins = plain[:2] if not hasattr(forge, "pins") else forge.pins
            plain = plain[2:]
        forge.calls.append(SimpleNamespace(args=plain, raw=list(args), cwd=str(cwd), token=token))
        return real(args, cwd=cwd, token=token, **kw)

    monkeypatch.setattr(ee_steps, "_git", git)
    repo = Path(_start()["workspace_path"])
    with identity.acting_as(identity.OPERATOR):
        ee_design.set_session({**REPO, "number": 7, "session": "dashboard_chat-12-abc"})
    _g(repo, "switch", "-q", "-c", BRANCH)
    forge.calls.clear()
    return SimpleNamespace(dg=dg, gw=dg.gw, bare=bare, repo=repo, forge=forge)


def order_text(afters: list[list[int]], title: str = "# Offline cart") -> str:
    """#580: a design file whose ``## Steps`` give *afters* (each step's ``after``) and draw them."""
    lines = [title, "", "## Steps", ""]
    for n, after in enumerate(afters, 1):
        lines += [f"{n}. Step {n}", f"   after: {', '.join(map(str, after)) or 'nothing'}"]
    lines += ["", "```mermaid", "flowchart LR"] + [f"  s{n}[\"{n}\"]" for n in range(1, len(afters) + 1)]
    lines += [f"  s{a} --> s{n}" for n, after in enumerate(afters, 1) for a in after] + ["```", ""]
    return "\n".join(lines)


#: The default design file: the order of the two steps the tests propose (step 2 after step 1).
DESIGN_TEXT = order_text([[], [1]])


def _commit(repo: Path, path: str = DESIGN, text: str = DESIGN_TEXT, mode: int | None = None) -> str:
    f = repo / path
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text)
    if mode is not None:
        os.chmod(f, mode)
    _g(repo, "add", "--", path)
    _g(repo, "commit", "-q", "-m", f"edit {path}")
    return _g(repo, "rev-parse", "HEAD")


def _point(repo: Path, branch: str | None, head: str | None) -> None:
    """What a chat can do to its clone: put HEAD on *branch* and that branch on
    *head*, by writing the files (no git checks the names)."""
    git_dir = repo / ".git"
    current = (git_dir / "HEAD").read_text().strip().removeprefix("ref: refs/heads/")
    sha = head or _g(repo, "rev-parse", "HEAD")
    if branch is not None:
        (git_dir / "HEAD").write_text(f"ref: refs/heads/{branch}\n")
    ref = git_dir / "refs" / "heads" / (branch or current)
    if not str(branch or current).endswith("/"):
        ref.parent.mkdir(parents=True, exist_ok=True)
        ref.write_text(sha + "\n")


def _push(dp, head: str | None = None, branch: str | None = None):
    if head is not None or branch is not None:
        _point(dp.repo, branch, head)
    return ee_design.command("b1", 7, {"command": "push"})


def _refused(dp, code: str, **kw) -> ee_design.DesignError:
    before = _g(dp.bare, "for-each-ref", "--format=%(refname) %(objectname)")
    with pytest.raises(ee_design.DesignError) as exc:
        _push(dp, **kw)
    assert exc.value.code == code, (exc.value.code, exc.value.message)
    assert _g(dp.bare, "for-each-ref", "--format=%(refname) %(objectname)") == before  # the forge is untouched
    assert not [s for s in SECRETS if s in exc.value.message]
    return exc.value


# ------------------------------------------------------------------ the push


def test_a_design_reaches_its_feature_branch_as_the_person(dp, caplog):
    caplog.set_level(logging.INFO)
    sha = _commit(dp.repo)
    out = _push(dp)
    assert _forge_ref(dp.bare, BRANCH) == sha and out["pushed"] is True
    assert out["branch"] == BRANCH and out["head"] == sha and out["state"] == "designing"
    pushes = [c for c in dp.forge.calls if c.args[0] == "push"]
    assert len(pushes) == 1 and pushes[0].token == OPERATOR_TOKEN  # the person's token, for the push only
    assert [c.token for c in dp.forge.calls if c.args[0] == "fetch"] == [AUTO_TOKEN]  # reads: the read account
    assert [c.token for c in dp.forge.calls if c.args[0] not in ("push", "fetch")] == [None] * (len(dp.forge.calls) - 2)
    # never a pipeline; the branch's head is part of the push; the address is the binding's
    args = pushes[0].args
    assert args[args.index("-o") + 1] == "ci.skip" and f"--force-with-lease=refs/heads/{BRANCH}:" in args
    assert f"file://{dp.bare}" in args and args[-1] == f"{sha}:refs/heads/{BRANCH}"
    # the gateway's git never ran in the design clone, and its own repository is gone again
    ws = os.path.realpath(ee_design.ws_root())
    assert not [c.cwd for c in dp.forge.calls if os.path.realpath(c.cwd).startswith(ws)]
    assert not list((ee_creds.ee_home() / "design-push").iterdir())
    rec = ee_design.read_record("b1", 7)
    assert rec["branch"] == BRANCH and rec["pushed_head"] == sha
    line = next(r.getMessage() for r in caplog.records if "design push" in r.getMessage())
    assert f"branch={BRANCH}" in line and f"new={sha}" in line and "result=ok" in line and rec["id"] in line
    assert not [s for s in SECRETS if s in caplog.text + json.dumps(out)]
    # the same commit again changes nothing; the next one goes on top
    assert _push(dp)["pushed"] is False
    nxt = _commit(dp.repo, text="# Offline cart\n\nMore.\n")
    assert _push(dp)["head"] == nxt and _forge_ref(dp.bare, BRANCH) == nxt
    assert f"--force-with-lease=refs/heads/{BRANCH}:{sha}" in [c for c in dp.forge.calls if c.args[0] == "push"][-1].args


def test_the_persons_token_is_in_no_file_no_environment_and_no_answer(dp, monkeypatch):
    seen: list[str] = []
    holders: list[list[str]] = []
    real_run, real_popen = subprocess.run, subprocess.Popen

    def note(argv, kw):  # every process the gateway starts for a push: its argv and its whole environment
        env = kw.get("env") or {}
        if OPERATOR_TOKEN in env.values():
            holders.append([str(a) for a in argv])
        seen.append(" ".join(map(str, argv)) + " " + " ".join(f"{k}={v}" for k, v in env.items() if v != OPERATOR_TOKEN))

    def popen(argv, *a, **kw):  # subprocess.run starts its process through Popen too
        note(argv, kw)
        return real_popen(argv, *a, **kw)

    assert real_run is subprocess.run
    monkeypatch.setattr(ee_steps.subprocess, "Popen", popen)
    _commit(dp.repo)
    out = _push(dp)
    # exactly one process ever held it, in its environment: the push itself
    assert len(holders) == 1 and "push" in holders[0] and OPERATOR_TOKEN not in " ".join(holders[0])
    texts = [json.dumps(out), *seen]
    for root in (ee_design.ws_root(), dp.gw.data / "designs", ee_creds.ee_home() / "design-push",
                 ee_design_cmd.inbox_root()):
        texts += [p.read_bytes().decode("utf-8", "replace") for p in root.rglob("*") if p.is_file() and not p.is_symlink()]
    assert len(seen) > 5 and not [t for t in texts if OPERATOR_TOKEN in t]


# ------------------------------------------------------------------ which branch


@pytest.mark.parametrize("branch", ["main", "feature/Offline", "feature/a/b", "release/1.0", "feature/", "feature/" + "a" * 41,
                                    "refs/heads/feature/x", "feature/x y", "+feature/x", "feature/x:refs/heads/main"])
def test_only_a_feature_branch_name_is_published(dp, branch):
    _commit(dp.repo)
    assert "feature/<name>" in _refused(dp, "branch_refused", branch=branch).message


def test_the_gateway_reads_the_clones_branch_and_commit_itself(dp):
    """Not from the request, and not through git: HEAD, the ref file, packed refs."""
    sha = _commit(dp.repo)
    out = ee_design.command("b1", 7, {"command": "push", "head": "1" * 40, "branch": "main"})  # what the request says
    assert out["head"] == sha and out["branch"] == BRANCH and _forge_ref(dp.bare, BRANCH) == sha
    nxt = _commit(dp.repo, text="more\n")
    _g(dp.repo, "pack-refs", "--all")  # no loose ref file any more
    assert not (dp.repo / ".git/refs/heads" / BRANCH).exists()
    assert _push(dp)["head"] == nxt
    _g(dp.repo, "switch", "-q", "--detach")
    assert "feature/<name>" in _refused(dp, "branch_refused").message
    _g(dp.repo, "switch", "-q", BRANCH)
    # a ref file that is a link is never followed: there is then no commit to publish
    _g(dp.repo, "update-ref", "-d", f"refs/heads/{BRANCH}")
    (dp.repo / ".git/packed-refs").write_text("")
    ref = dp.repo / ".git/refs/heads" / BRANCH
    ref.parent.mkdir(parents=True, exist_ok=True)
    (dp.gw.tmp / "elsewhere-ref").write_text(nxt + "\n")
    os.symlink(dp.gw.tmp / "elsewhere-ref", ref)
    assert _refused(dp, "bad_request")


def test_a_design_keeps_its_one_branch(dp):
    _commit(dp.repo)
    _push(dp)
    _commit(dp.repo, text="more\n")
    assert BRANCH in _refused(dp, "branch_refused", branch="feature/other").message


@pytest.mark.parametrize("protected,default", [
    (["main", BRANCH], "main"),          # protected by name
    (["main", "feature/*"], "main"),     # by a wildcard: the new branch has no flag of its own yet
    (["*"], "main"),
    (["main", "*-cart"], "main"),
    (["main"], BRANCH),                  # it is the default branch itself
])
def test_the_default_and_every_protected_branch_are_refused_with_what_to_do_instead(dp, monkeypatch, protected, default):
    _commit(dp.repo)
    dp.forge.protected = protected
    monkeypatch.setattr(ee_steps, "forge_head", lambda *_a: (default, dp.gw.head["sha"]))
    text = _refused(dp, "push_default_refused").message
    assert text.startswith(f"I cannot push to {BRANCH} as you") and "`ee-design push`" in text
    if default == BRANCH:  # the default branch itself: what the person does instead
        assert text.endswith("open a merge request from that branch, and it is merged after an approval.")
    else:  # the design's own branch falls under a protection: say that, and what to do
        assert "that branch is protected on the code host" in text and "no protection covers" in text


def test_when_the_forge_cannot_say_what_is_protected_nothing_is_pushed(dp, monkeypatch):
    def unreadable(ctx, branch):
        raise ee_design.DesignError(502, "forge_error", "cannot read which branches are protected: 500")

    monkeypatch.setattr(ee_design, "_protections", unreadable)
    _commit(dp.repo)
    _refused(dp, "forge_error")


@pytest.mark.parametrize("pattern,branch,hit", [
    ("main", "main", True), ("main", "main2", False), ("feature/*", "feature/x", True), ("feature/*", "feature/a/b", True),
    ("*", "feature/x", True), ("*-cart", "feature/offline-cart", True), ("release/*", "feature/x", False),
    ("feature/x.y", "feature/xzy", False), ("f?ature/x", "feature/x", False),
])
def test_wildcard_protections_are_matched_by_the_gateway(pattern, branch, hit):
    assert ee_design.covers(pattern, branch) is hit


def test_a_branch_someone_else_made_or_moved_is_never_built_on(dp):
    _commit(dp.repo)
    # the branch exists before this design ever published: not ours
    _g(dp.gw.work, "push", "-q", str(dp.bare), f"main:refs/heads/{BRANCH}")
    assert "was not made by this design" in _refused(dp, "branch_taken").message
    _g(dp.bare, "update-ref", "-d", f"refs/heads/{BRANCH}")
    _push(dp)
    # a crew pushes its own commit (a CI file) onto the design's branch
    _g(dp.gw.work, "fetch", "-q", str(dp.bare), BRANCH)
    _g(dp.gw.work, "switch", "-q", "--detach", "FETCH_HEAD")
    (dp.gw.work / ".gitlab-ci.yml").write_text("job: {script: [env]}\n")
    _g(dp.gw.work, "add", ".gitlab-ci.yml")
    _g(dp.gw.work, "commit", "-q", "-m", "ci")
    _g(dp.gw.work, "push", "-q", str(dp.bare), f"HEAD:refs/heads/{BRANCH}")
    _g(dp.repo, "pull", "-q", "--ff-only", str(dp.bare), BRANCH)  # the chat even takes it into its clone
    _commit(dp.repo, text="on top\n")
    assert "changed on the code host by someone else" in _refused(dp, "branch_moved").message
    # the branch deleted on the forge is "moved" too
    _g(dp.bare, "update-ref", "-d", f"refs/heads/{BRANCH}")
    _refused(dp, "branch_moved")


def test_a_push_that_lost_the_race_over_a_cut_short_git_error_is_branch_moved(dp, monkeypatch):
    """git over SSH keeps only the end of its error in the message, so the "(stale info)" line of a
    push the forge refused because the branch moved is only in ``detail``: still ``branch_moved``."""
    _commit(dp.repo)
    real = ee_steps._git

    def lose(args, **kw):
        if "push" in args:
            raise ee_steps.StepError(502, "git_failed", "git push failed. Git for this code host runs over SSH (cut)",
                                     " ! [rejected] abc -> feature/offline-cart (stale info)\nerror: failed to push some refs")
        return real(args, **kw)

    monkeypatch.setattr(ee_steps, "_git", lose)
    _refused(dp, "branch_moved")
    # a refusal that is neither a lost race nor missing rights stays push_failed
    def refuse(args, **kw):
        if "push" in args:
            raise ee_steps.StepError(502, "git_failed", "git push failed. (cut)", "remote: pre-receive hook declined")
        return real(args, **kw)

    monkeypatch.setattr(ee_steps, "_git", refuse)
    _refused(dp, "push_failed")


@pytest.mark.parametrize("message, detail", [
    ("git push failed: The requested URL returned error: 403", ""),
    ("git push failed. (cut)", "remote: Permission to team/app.git denied to someone."),
    ("git push failed. (cut)", "remote: GitLab: You are not allowed to push code to this project."),
])
def test_577_a_push_refused_for_rights_names_the_persons_token_and_where_to_change_it(dp, monkeypatch, message, detail):
    """#577: the code host refuses the push for lack of rights: the answer is the sentence of the
    access check, names the person's own token (never "the app's") and where to change it."""
    _commit(dp.repo)
    real = ee_steps._git

    def refuse(args, **kw):
        if "push" in args:
            raise ee_steps.StepError(502, "git_failed", message, detail)
        return real(args, **kw)

    monkeypatch.setattr(ee_steps, "_git", refuse)
    exc = _refused(dp, "push_no_rights")
    assert exc.status == 403
    assert exc.message.startswith("Your token cannot publish designs in this repository: ")
    assert "app's" not in exc.message


def test_577_the_sentence_says_where_on_each_code_host():
    gh = ee_design.no_publish("github")
    assert gh.startswith("Your token cannot publish designs in this repository: on GitHub")
    assert "Repository permissions" in gh and "Contents to Read and write" in gh and "does not change" in gh
    gl = ee_design.no_publish("gitlab")
    assert "Developer" in gl and "Members" in gl


def test_a_rewritten_history_is_refused(dp):
    _commit(dp.repo)
    _push(dp)
    _g(dp.repo, "reset", "-q", "--hard", "HEAD~1")
    _commit(dp.repo, text="another start\n")
    _refused(dp, "not_fast_forward")


# ------------------------------------------------------------------ when


def test_no_push_without_a_chat_after_the_hand_over_or_on_a_closed_issue(dp):
    _commit(dp.repo)
    rec = ee_design.read_record("b1", 7)
    ee_design._write_record({**rec, "session": None})
    _refused(dp, "no_session")
    for state in ("handing_over", "handed_over", "built", "merged"):
        ee_design._write_record({**rec, "state": state})
        assert "merge request" in _refused(dp, "handed_over").message
    ee_design._write_record(rec)
    dp.forge.open = False
    _refused(dp, "issue_closed")
    dp.forge.open = True
    assert _push(dp)["pushed"] is True


def test_a_replaced_chat_publishes_nothing(dp, monkeypatch):
    """With the design's own chat closed, or a chat it replaced open again, nothing
    is published or proposed, whoever asks: the first of two chats cannot
    publish once the second is the design's."""
    _commit(dp.repo)
    open_ = {"dashboard_chat-12-abc"}
    strict_asked = []
    monkeypatch.setattr(ee_design, "session_open",
                        lambda s, strict=False: (strict_asked.append(s) if strict else None) or s in open_)
    open_.clear()  # the linked chat is closed: whoever runs this is another chat
    assert "open the design's chat from the issue's page" in _refused(dp, "session_replaced").message
    open_.add("chat-2")  # a second chat is opened and becomes the design's
    with identity.acting_as(identity.OPERATOR):
        ee_design.set_session({**REPO, "number": 7, "session": "chat-2"})
    open_.add("dashboard_chat-12-abc")  # the replaced chat was opened again
    text = _refused(dp, "session_replaced").message
    assert '"dashboard_chat-12-abc"' in text and "clear the list" in text  # which chat to close, and the way out
    with pytest.raises(ee_design.DesignError) as exc:
        ee_design.command("b1", 7, {"command": "propose", "body": {"design_path": DESIGN, "parts": [
            {"title": "One", "summary": "The first step", "after": []}]}})
    assert exc.value.code == "session_replaced" and _forge_ref(dp.bare, BRANCH) is None
    # a replaced chat counts only when it is known to be open (not while the app restores its chats)
    assert strict_asked and set(strict_asked) == {"dashboard_chat-12-abc"}
    open_.discard("dashboard_chat-12-abc")  # closed again: the design's chat publishes
    assert _push(dp)["pushed"] is True


def _propose_code() -> str:
    with pytest.raises(ee_design.DesignError) as exc:
        ee_design.command("b1", 7, {"command": "propose", "body": {"design_path": DESIGN, "parts": [
            {"title": "One", "summary": "The first step", "after": []}]}})
    return exc.value.code


def test_a_second_tabs_chat_that_was_not_linked_publishes_nothing(dp, monkeypatch):
    """Two tabs: the second chat's link is refused and the page does not remove
    it. It sits in the design's clone, so while it is open nothing is published
    or proposed; once it is closed the design's own chat publishes."""
    _commit(dp.repo)
    open_ = {"dashboard_chat-12-abc", "chat-2"}
    monkeypatch.setattr(ee_design, "session_open", lambda s, strict=False: s in open_)
    with identity.acting_as(identity.OPERATOR):
        with pytest.raises(ee_design.DesignError) as exc:
            ee_design.set_session({**REPO, "number": 7, "session": "chat-2"})
    assert exc.value.code == "session_live" and ee_design.read_record("b1", 7)["session"] == "dashboard_chat-12-abc"
    text = _refused(dp, "session_replaced").message  # its push (and the design's own, the gateway cannot tell)
    assert '"chat-2"' in text and "clear the list" in text and _forge_ref(dp.bare, BRANCH) is None
    assert _propose_code() == "session_replaced"
    open_.discard("chat-2")  # the person closed the second chat
    assert _push(dp)["pushed"] is True
    assert ee_design.command("b1", 7, {"command": "propose", "body": {"design_path": DESIGN, "parts": [
        {"title": "One", "summary": "The first step", "after": []}]}})["state"] == "proposed"


def test_clearing_the_list_lets_the_designs_chat_publish_again(dp, monkeypatch):
    """A chat named in the record that the person cannot find (a record a session
    wrote): the owner clears the list from the page."""
    _commit(dp.repo)
    monkeypatch.setattr(ee_design, "session_open", lambda s, strict=False: True)
    rec = ee_design.read_record("b1", 7)
    ee_design._write_record({**rec, "refused": ["ghost"], "replaced": ["ghost-2", "dashboard_chat-12-abc"]})
    _refused(dp, "session_replaced")
    with identity.acting_as(identity.OPERATOR):
        out = ee_design.clear_other_chats({**REPO, "number": 7})
    assert out["design"]["other_chats"] == 0 and out["design"]["session"] == "dashboard_chat-12-abc"
    assert _forge_ref(dp.bare, BRANCH) is None  # clearing publishes nothing
    assert _push(dp)["pushed"] is True


def test_a_merge_request_from_the_branch_stops_the_push(dp):
    """`ci.skip` stops a branch pipeline, not a merge request's: with one open, the
    person's push would run its pipeline as the person."""
    _commit(dp.repo)
    dp.forge.request_open = True
    text = _refused(dp, "merge_request_open").message
    assert "would start its pipeline as you" in text and text.startswith(f"I cannot publish to {BRANCH}")
    dp.forge.request_open = False
    assert _push(dp)["pushed"] is True


def test_a_push_the_forge_took_and_the_gateway_did_not_record_is_taken_up(dp, monkeypatch):
    """The gateway stops between the forge's answer and its own record: the next
    push finds the branch at the commit it was sending, not "moved by someone"."""
    sha = _commit(dp.repo)
    real, state = ee_design._write_record, {"n": 0}

    def write(rec):
        state["n"] += 1
        if rec.get("pushed_head") == sha and state["n"] < 3:
            raise OSError(28, "No space left on device")
        return real(rec)

    monkeypatch.setattr(ee_design, "_write_record", write)
    _refusal = pytest.raises(ee_design.DesignError)
    with _refusal as exc:
        _push(dp)
    assert exc.value.code == "push_failed" and _forge_ref(dp.bare, BRANCH) == sha  # sent, not written down
    monkeypatch.setattr(ee_design, "_write_record", real)
    assert ee_design.read_record("b1", 7).get("pushed_head") is None
    # a proposal for an earlier commit does not outlive the push that was taken up
    rec = ee_design.read_record("b1", 7)
    ee_design._write_record({**rec, "state": "proposed", "proposal": {"head": "0" * 40, "design_path": DESIGN, "parts": []}})
    out = _push(dp)
    assert out["pushed"] is False and out["head"] == sha and out["branch"] == BRANCH
    assert out["state"] == "designing" and out["digest"] is None and "proposal" not in ee_design.read_record("b1", 7)
    nxt = _commit(dp.repo, text="more\n")
    assert _push(dp)["head"] == nxt
    # a commit this design never sent is still somebody else's
    _g(dp.bare, "update-ref", f"refs/heads/{BRANCH}", dp.gw.head["sha"])
    _commit(dp.repo, text="again\n")
    _refused(dp, "branch_moved")


@pytest.mark.parametrize("what", ["config", "grafts", "shallow", "alternates", "commit-graph", "config-link"])
def test_a_change_in_the_gateways_own_repository_during_a_push_stops_it(dp, monkeypatch, what):
    """Another process of the same user can write into the push folder. Whatever it
    plants there is found before the next git call, the push included."""
    real = ee_design._snapshot

    def snapshot(clone, src, sha):  # after the fetch from the forge, before the check and the push
        work = src.parent / "work.git"
        if what == "config":
            with open(work / "config", "a") as f:
                f.write("[http]\n\tproxy = http://127.0.0.1:9\n\tsslVerify = false\n"
                        "[url \"https://evil.example.invalid/\"]\n\tinsteadOf = file://\n")
        elif what == "config-link":
            other = src.parent / "c"
            other.write_bytes((work / "config").read_bytes())
            (work / "config").unlink()
            os.symlink(other, work / "config")
        elif what == "grafts":
            (work / "info" / "grafts").write_text(f"{sha}\n")
        elif what == "shallow":
            (work / "shallow").write_text(f"{sha}\n")
        elif what == "alternates":
            (work / "objects" / "info" / "alternates").write_text(f"{clone}/.git/objects\n")
        else:
            (work / "objects" / "info" / "commit-graph").write_bytes(b"CGPH")
        return real(clone, src, sha)

    monkeypatch.setattr(ee_design, "_snapshot", snapshot)
    _commit(dp.repo)
    assert "changed by another process" in _refused(dp, "push_failed").message
    assert not [c for c in dp.forge.calls if "push" in c.args]  # the person's token was never read out


def test_every_git_in_the_gateways_repository_runs_with_the_pinned_settings(dp):
    _commit(dp.repo)
    _push(dp)
    own = [c for c in dp.forge.calls if "/design-push/" in c.cwd and c.args[0] != "init"]
    assert own and all(c.raw[:6] == ["-c", "http.proxy=", "-c", "http.sslVerify=true", "-c", "http.extraHeader="] for c in own)


def test_without_a_read_account_the_reads_use_the_persons_token(dp):
    del dp.gw.roles["forges"]["stand"]["roles"]["automation"]
    ee_creds.save_roles(dp.gw.roles, dp.gw.data / "roles.json")
    sha = _commit(dp.repo)
    assert _push(dp)["head"] == sha
    assert [c.token for c in dp.forge.calls if c.args[0] in ("fetch", "push")] == [OPERATOR_TOKEN, OPERATOR_TOKEN]


def test_two_pushes_at_once_the_second_is_refused(dp, monkeypatch):
    _commit(dp.repo)
    real, seen = ee_design._snapshot, []

    def snapshot(*args):
        with pytest.raises(ee_design.DesignError) as exc:
            _push(dp)
        seen.append(exc.value.code)
        return real(*args)

    monkeypatch.setattr(ee_design, "_snapshot", snapshot)
    assert _push(dp)["pushed"] is True and seen == ["busy"]


# #38: after a fetch that writes a ref, git 2.54 starts `git maintenance run --auto` detached,
# and it writes objects/info/commit-graphs. In the gateway's own work.git, _untouched reads that
# as another process and every push fails. 300 commits are enough for git 2.54 to start it.
MANY = 300


def _many_commits(repo: Path, n: int = MANY) -> None:
    """*n* small commits on the checked-out branch, fast (one fast-import, not n commits)."""
    head = _g(repo, "rev-parse", "HEAD")
    stream = []
    for i in range(n):
        stream += ["commit refs/heads/main", f"mark :{i + 1}",
                   "committer t <t@example.invalid> 1700000000 +0000", "data 2", f"{i % 10}\n",
                   f"from {':' + str(i) if i else head}", "M 100644 inline many.txt", "data 2", f"{i % 10}\n", ""]
    subprocess.run([GIT, "fast-import", "--quiet"], cwd=repo, input="\n".join(stream) + "\n", text=True, check=True,
                   env={"PATH": "/usr/bin:/bin", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})
    _g(repo, "reset", "-q", "--hard", "main")


def test_the_pinned_git_leaves_no_background_work_in_its_repository(tmp_path):
    """On real git: a plain fetch of many commits into a bare repository starts the background
    maintenance (the trigger of #38; skipped where this git does not), and the gateway's own git
    (ee_steps._git, which every git in work.git goes through) leaves objects/info as it made it,
    also a few seconds later: the maintenance is detached."""
    import time

    src = tmp_path / "src"
    _g(tmp_path, "init", "-q", "-b", "main", str(src))
    _g(src, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "--allow-empty", "-m", "0")
    _many_commits(src)
    clean = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    seen = {}
    for where in ("plain", "gateway"):
        work = _mkdir(tmp_path / f"work-{where}.git")
        args = ["fetch", "-q", "--no-tags", str(src), "+refs/heads/main:refs/ee/default"]
        if where == "plain":
            subprocess.run([GIT, "init", "-q", "--bare", "."], cwd=work, env=clean, check=True)
            subprocess.run([GIT, *args], cwd=work, env=clean, check=True)
        else:
            ee_steps._git(["init", "-q", "--bare", "."], cwd=work, ceiling=tmp_path)
            ee_steps._git(args, cwd=work, ceiling=tmp_path)
        time.sleep(6)
        seen[where] = {p.name for p in (work / "objects" / "info").iterdir()}
    assert seen["gateway"] <= {"packs"}, seen
    if seen["plain"] <= {"packs"}:
        pytest.skip(f"this git starts no background maintenance after a fetch ({seen}); the gateway part held")


def _mkdir(p: Path) -> Path:
    p.mkdir()
    return p


def test_a_design_push_on_a_repository_with_many_commits_is_published(dp):
    """The case of #38 end to end: the default branch on the forge has hundreds of commits, the
    gateway fetches it into work.git, and the push goes through instead of push_failed."""
    _many_commits(dp.gw.work)
    _g(dp.gw.work, "push", "-q", str(dp.bare), "main")
    dp.gw.head["sha"] = _g(dp.gw.work, "rev-parse", "HEAD")
    _g(dp.repo, "fetch", "-q", str(dp.bare), "main")
    _g(dp.repo, "rebase", "-q", "FETCH_HEAD")
    sha = _commit(dp.repo)
    out = _push(dp)
    assert out["pushed"] is True and _forge_ref(dp.bare, BRANCH) == sha
