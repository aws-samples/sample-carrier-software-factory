"""Issues plan D2 (#49): `ee-design` and the design chat's refusals through the
installed shim launcher, as a chat's shell runs them."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from kirocrew_ee.issue_radar.backend import ee_design_cmd, ee_shim

from .test_ee_shim import AUTO_TOKEN, HOST, OP_TOKEN, _auto, _connected, _run, _store, env, needs_git  # noqa: F401 - env is a fixture

AGENT = {"KIROCREW_SCRATCH": "/tmp/x", "KIRO_SESSION_ID": "s1"}


def _agent() -> dict:
    """:data:`AGENT` with the gateway's home, which Kiro Crew gives every agent (#379,
    ``ee_shim.chat_crew``), for a call made in this process."""
    return {**AGENT, **({"KIROCREW_HOME": os.environ["KIROCREW_HOME"]} if os.environ.get("KIROCREW_HOME") else {})}
# #379: a design chat is a chat that is not a crew's, so it acts as the person. The design
# shim's limits below hold for an agent call that resolves to automation (rule 3, `_auto`).
CLONE = ".issue-radar-ee/design_ws/b1/7/repo"


@pytest.fixture
def design(env):  # noqa: F811
    """A design clone as the gateway makes it: the folder and, next to it, the marker."""
    _store(env)
    home = env / "home"
    (home / CLONE).mkdir(parents=True)
    marker = home / ".issue-radar-ee/design_ws/b1/7" / ee_design_cmd.DESIGN_MARKER
    marker.write_text(json.dumps({"binding": "b1", "number": 7, "id": "a" * 32}))
    os.chmod(marker, 0o600)
    return env


def test_the_launcher_has_the_ee_design_name(design):
    link = design / "home/.issue-radar-ee/bin/ee-design"
    assert os.path.islink(link) and os.readlink(link) == ee_shim.LAUNCHER
    out = _run(design, "ee-design", [], CLONE, AGENT)
    assert out.returncode == 2 and "ee-design push" in out.stderr and "ee-design propose" in out.stderr
    assert _run(design, "ee-design", ["merge"], CLONE, AGENT).returncode == 2  # there is no such command
    assert _run(design, "ee-design", ["approve", "58"], CLONE, AGENT).returncode == 2
    assert _run(design, "ee-design", ["push", "--force"], CLONE, AGENT).returncode == 2


@pytest.mark.parametrize("cwd", ["ee-ws/c1/repo", "kirocrew-workspace/dashboard_crew-c1", "elsewhere",
                                 ".issue-radar-ee/steps/b1/merger/runs/abc", ".issue-radar-ee/design_ws/b1/7",
                                 ".issue-radar-ee/design_ws"])
def test_ee_design_works_only_in_a_design_clone(design, cwd):
    """A crew's folder, a step's folder, a scratch folder and the design's own
    parent folder are refused before anything is asked of the gateway."""
    for args in (["push"], ["status"], ["propose", "{}"]):
        out = _run(design, "ee-design", args, cwd, AGENT)
        assert out.returncode == 1 and "is not a design's clone" in out.stderr, (cwd, args, out.stderr)
    assert not (design / "home/.issue-radar-ee/design-inbox").exists()


def test_a_marker_that_is_a_link_or_missing_makes_no_design(design, tmp_path):
    marker = design / "home/.issue-radar-ee/design_ws/b1/7" / ee_design_cmd.DESIGN_MARKER
    text = marker.read_text()
    marker.unlink()
    assert "is not a design's clone" in _run(design, "ee-design", ["status"], CLONE, AGENT).stderr
    (tmp_path / "m").write_text(text)
    os.symlink(tmp_path / "m", marker)
    assert "is not a design's clone" in _run(design, "ee-design", ["status"], CLONE, AGENT).stderr


def test_the_command_asks_the_gateway_and_prints_its_answer(design, monkeypatch):
    sent = []

    def call(binding, number, doc):
        sent.append((binding, number, doc))
        if doc["command"] == "status":
            return 200, {"state": "designing", "branch": None}
        return 409, {"error": "push_default_refused", "message": "I cannot push to main as you. Do this instead."}

    monkeypatch.setattr(ee_design_cmd, "client_call", call)
    monkeypatch.setattr(ee_shim, "_git_out", lambda *_a: pytest.fail("ee-design runs no git"))
    monkeypatch.chdir(design / "home" / CLONE)
    cfg = ee_shim._read_config(design / "home/.issue-radar-ee/bin")
    assert ee_shim.run_design_cli(cfg, ["status"], _agent()) == 0
    assert ee_shim.run_design_cli(cfg, ["push"], _agent()) == 1
    assert ee_shim.run_design_cli(cfg, ["propose", '{"design_path": "docs/designs/x.md", "parts": []}'], _agent()) == 1
    assert sent == [("b1", "7", {"command": "status"}),
                    ("b1", "7", {"command": "push"}),
                    ("b1", "7", {"command": "propose", "body": {"design_path": "docs/designs/x.md", "parts": []}})]
    for bad in ("not json", "[1]"):
        with pytest.raises(ee_shim.Refused):
            ee_shim.run_design_cli(cfg, ["propose", bad], _agent())
    assert len(sent) == 3


@needs_git
def test_a_plain_git_push_in_a_design_clone_names_ee_design(design):
    from .test_ee_shim import _use_real_git

    _use_real_git(design)
    clone = design / "home" / CLONE
    import subprocess

    genv = {"PATH": "/usr/bin:/bin", "HOME": str(design / "home"), "GIT_CONFIG_GLOBAL": os.devnull}
    for args in (["init", "-q", "-b", "main"], ["remote", "add", "origin", f"https://{HOST}/ee-probe/calc.git"]):
        subprocess.run(["git", *args], cwd=clone, env=genv, check=True, capture_output=True)
    for args in (["push", "origin", "main"], ["push"], ["push", "origin", "HEAD:feature/x"], ["push", "--force", "origin", "main"]):
        out = _run(design, "git", args, CLONE, AGENT)
        assert out.returncode == 1, (args, out.stderr)
        assert "I cannot push with `git push` as you." in out.stderr and "`ee-design push`" in out.stderr
        assert AUTO_TOKEN not in out.stdout + out.stderr
    # the same push from a clone that is no design: a chat acts as the person there (#379), and
    # a caller that runs as automation keeps the ordinary refusal
    other = design / "home" / "elsewhere"
    for args in (["init", "-q", "-b", "main"], ["remote", "add", "origin", f"https://{HOST}/ee-probe/calc.git"]):
        subprocess.run(["git", *args], cwd=other, env=genv, check=True, capture_output=True)
    out = _run(design, "git", ["push", "origin", "main"], "elsewhere", AGENT)
    assert "automation_read_only" not in out.stderr and "ee-design" not in out.stderr, out.stderr
    out = _run(design, "git", ["push", "origin", "main"], "elsewhere",
               {**AGENT, "IR_EE_ROLE": "automation", "IR_EE_BINDING": "b1"})
    assert out.returncode == 1 and "automation_read_only" in out.stderr and "ee-design" not in out.stderr


@pytest.mark.parametrize("tool,args,text", [
    ("glab", ["mr", "approve", "58", "-R", "ee-probe/calc"], "I cannot approve a merge request as you."),
    ("glab", ["mr", "merge", "58", "-R", "ee-probe/calc"], "I cannot merge."),
    ("glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/merge_requests/58/approve"], "I cannot approve"),
    ("glab", ["api", "-X", "PUT", "projects/ee-probe%2Fcalc/merge_requests/58/merge"], "I cannot merge."),
    ("gh", ["pr", "review", "58", "--approve", "-R", "o/r"], "I cannot approve a merge request as you."),
    ("gh", ["pr", "merge", "58", "-R", "o/r"], "I cannot merge."),
    ("gh", ["api", "-X", "PUT", "repos/o/r/pulls/58/merge"], "I cannot merge."),
])
def test_an_approval_and_a_merge_in_a_design_clone_are_refused_in_the_chats_words(design, tool, args, text):
    out = _run(design, tool, args, CLONE, _auto(tool))
    assert out.returncode == 1 and "tool=" not in out.stdout, out.stdout  # the real program never ran
    assert text in out.stderr and AUTO_TOKEN not in out.stdout + out.stderr
    # outside a design clone: refused as before, in the shim's ordinary words
    out = _run(design, tool, args, "elsewhere", _auto(tool))
    assert out.returncode == 1 and "automation_read_only" in out.stderr and "I cannot" not in out.stderr


def test_a_design_chat_acts_as_the_person_and_no_variable_names_the_operator(design):
    """#379, #435: a read in a design clone runs as the person after Connect, like any chat that
    is not a crew's, under the machine's own sign-in; no variable makes a call `operator`, and a
    crew's folder stays the crew's."""
    _connected(design)
    out = _run(design, "glab", ["mr", "list", "-R", "ee-probe/calc"], CLONE, AGENT)
    assert out.returncode == 0 and "GITLAB_TOKEN= " in out.stdout and OP_TOKEN not in out.stdout, out.stderr
    assert f"as {ee_shim.PERSON_SIGN_IN}" in out.stderr and AUTO_TOKEN not in out.stdout
    cfg = ee_shim._read_config(design / "home/.issue-radar-ee/bin")
    home = design / "home"
    assert ee_shim.pick_role(str(home / CLONE), cfg, _agent()) == (ee_shim.AGENT, None)
    assert ee_shim.pick_role(str(home / "ee-ws/c1/repo"), cfg, _agent()) == ("crew:c1", None)
    for cwd in (CLONE, "ee-ws/c1/repo", "elsewhere"):
        for variables in ({"IR_EE_ROLE": "operator", "IR_EE_BINDING": "b1"}, {"IR_EE_ROLE": "operator"}):
            picked = ee_shim.pick_role(str(home / cwd), cfg, {**_agent(), **variables})
            assert picked is None or picked[0] != "operator"


# ------------------------------------------------- #44: a new issue and a merge request comment

CREATE = ["issue", "create", "-t", "Step limit 24", "-d", "Part of #7.\n\nThe text.", "-R", "ee-probe/calc"]
NOTE = ["mr", "note", "58", "-m", "The design answers this.", "-R", "ee-probe/calc"]
API_CREATE = ["api", "-X", "POST", "projects/ee-probe%2Fcalc/issues", "-f", "title=Step limit 24", "-f", "description=x"]
API_NOTE = ["api", "-X", "POST", "projects/ee-probe%2Fcalc/merge_requests/58/notes", "-f", "body=x"]


@pytest.mark.parametrize("args", [CREATE, NOTE, API_CREATE, API_NOTE, CREATE[:-2] + ["-y", "-R", "ee-probe/calc"]])
def test_a_design_chat_creates_an_issue_and_comments_on_a_merge_request_as_automation(design, args):
    out = _run(design, "glab", args, CLONE, _auto("glab"))
    assert out.returncode == 0, out.stderr
    assert f"GITLAB_TOKEN={AUTO_TOKEN}" in out.stdout and "as automation" in out.stderr
    # the same call outside a design clone is refused, as before
    out = _run(design, "glab", args, "elsewhere", _auto("glab"))
    assert out.returncode == 1 and "automation_read_only" in out.stderr and "tool=" not in out.stdout


@pytest.mark.parametrize("args", [
    ["mr", "approve", "58", "-R", "ee-probe/calc"],
    ["mr", "merge", "58", "-R", "ee-probe/calc"],
    ["mr", "note", "58", "-m", "/approve", "-R", "ee-probe/calc"],
    ["mr", "note", "58", "-m", "ok\n/merge", "-R", "ee-probe/calc"],
    ["mr", "update", "58", "--label", "x", "-R", "ee-probe/calc"],
    ["issue", "create", "-t", "T", "-d", "x", "-l", "factory", "-R", "ee-probe/calc"],
    ["issue", "create", "-t", "T", "-d", "x", "-a", "someone", "-R", "ee-probe/calc"],
    ["issue", "create", "-t", "T", "-d", "x", "-m", "v1", "-R", "ee-probe/calc"],
    ["issue", "create", "-t", "/close", "-d", "x", "-R", "ee-probe/calc"],
    ["issue", "create", "-t", "T", "-R", "ee-probe/calc"],
    ["label", "create", "x", "-R", "ee-probe/calc"],
    ["ci", "run", "-R", "ee-probe/calc"],
    ["api", "-X", "POST", "projects/ee-probe%2Fcalc/issues", "-f", "title=T", "-f", "labels=factory"],
    ["api", "-X", "POST", "projects/ee-probe%2Fcalc/merge_requests/58/approve"],
    ["api", "-X", "POST", "projects/other%2Frepo/issues", "-f", "title=T"],
    ["api", "-X", "POST", "projects/ee-probe%2Fcalc/merge_requests/58/notes", "-f", "body=/approve"],
])
def test_a_design_chat_still_never_approves_merges_labels_or_writes_elsewhere(design, args):
    out = _run(design, "glab", args, CLONE, _auto("glab"))
    assert out.returncode == 1 and "tool=" not in out.stdout, (args, out.stdout)
    assert AUTO_TOKEN not in out.stdout + out.stderr


def _cfg_roles(design):
    from kirocrew_ee.issue_radar.backend import ee_creds

    return ee_creds.load_roles(Path(ee_shim._read_config(design / "home/.issue-radar-ee/bin")["roles_file"]))


def test_design_writes_are_only_its_own_bindings_and_only_in_its_clone(design, monkeypatch):
    """The decision without the launcher: allowed in the clone on the design's own
    binding; refused on another binding, outside the clone and for a step's folder."""
    monkeypatch.setenv("HOME", str(design / "home"))
    monkeypatch.setenv("IR_EE_HOME", str(design / "home/.issue-radar-ee"))
    roles = _cfg_roles(design)
    home = design / "home"
    own = (identity_automation(), "b1")
    for args in (CREATE, NOTE, API_CREATE, API_NOTE):
        assert ee_shim._design_write(str(home / CLONE), "glab", args, own, roles, HOST) == (True, None), args
        for cwd in ("elsewhere", "ee-ws/c1/repo", ".issue-radar-ee/steps/b1/merger/runs/abc",
                    ".issue-radar-ee/design_ws/b1/7"):
            assert ee_shim._design_write(str(home / cwd), "glab", args, own, roles, HOST) == (False, None), (cwd, args)
    for args in (CREATE, NOTE):  # the shim found another binding, or none, for the call
        for picked in ((identity_automation(), "g1"), (identity_automation(), None)):
            allowed, why = ee_shim._design_write(str(home / CLONE), "glab", args, picked, roles, HOST)
            assert not allowed and "not on this design's own repository" in why
    for args in (["mr", "approve", "58"], ["mr", "merge", "58"], ["api", "-X", "PUT", "projects/ee-probe%2Fcalc/merge_requests/58/merge"]):
        assert ee_shim._design_write(str(home / CLONE), "glab", args, own, roles, HOST) == (False, None)


@pytest.mark.parametrize("repos", [
    [],                                                   # no -R: the clone's remote is not enough
    ["-R", "ee-probe/calc", "-R", "someone/other"],       # glab and gh take the last one
    ["-R", "someone/other", "-R", "ee-probe/calc"],
    ["--repo=someone/other"],
    ["-R", "gitlab.other.example/ee-probe/calc"],         # the same path on another host
    ["-Ree-probe/calc"],                                  # an attached value is not the canonical form
])
def test_a_design_write_names_its_own_repository_once(repos):
    """The review of !65: a repeated -R (the CLI takes the last), or text that reads
    like a repository, must never pick another target than the design's own."""
    for base in (["issue", "create", "-t", "someone/other", "-d", "x"], ["mr", "note", "58", "-m", "someone/other"]):
        why, kind = ee_shim.design_forge_check("glab", base + repos, "ee-probe/calc", True, HOST, HOST)
        assert why and kind, (base, repos)
    ok = ee_shim.design_forge_check("glab", ["mr", "note", "58", "-m", "x", "--repo", "ee-probe/calc"],
                                    "ee-probe/calc", True, HOST, HOST)
    assert ok == (None, "comment")


def test_an_api_design_write_on_another_code_host_is_refused(design, monkeypatch):
    """The second review of !65: the same project path on another forge EE manages
    is not the design's repository. Every api form checks the call's host."""
    monkeypatch.setenv("HOME", str(design / "home"))
    roles = _cfg_roles(design)
    clone = str(design / "home" / CLONE)
    own = (identity_automation(), None)  # an api call names no binding the shim resolved
    for args in (API_CREATE, API_NOTE):
        assert ee_shim._design_write(clone, "glab", args, own, roles, HOST) == (True, None), args
        allowed, why = ee_shim._design_write(clone, "glab", args, own, roles, "gitlab.other.example")
        assert not allowed and "not on this design's own code host" in why, args
        why, kind = ee_shim.design_forge_check("glab", args, "ee-probe/calc", False, HOST, "")
        assert why and kind  # a design whose host is unknown writes nothing


def test_a_repeated_repo_in_a_design_clone_is_refused_through_the_launcher(design):
    # #435: as automation (rule 3); a person's chat runs under the person's own sign-in.
    auto = {**AGENT, "IR_EE_ROLE": "automation", "IR_EE_BINDING": "b1"}
    for args in (CREATE + ["-R", "someone/other"], NOTE + ["-R", "someone/other"]):
        out = _run(design, "glab", args, CLONE, auto)
        assert out.returncode == 1 and "tool=" not in out.stdout, (args, out.stdout)


def identity_automation():
    from kirocrew_ee.issue_radar.backend import identity

    return identity.AUTOMATION


@pytest.mark.parametrize("tool,args,kind", [
    ("glab", CREATE, "issue"), ("glab", NOTE, "comment"),
    ("gh", ["issue", "create", "-t", "T", "-b", "x", "-R", "o/r"], "issue"),
    ("gh", ["pr", "comment", "58", "-b", "x", "-R", "o/r"], "comment"),
    ("gh", ["api", "-X", "POST", "repos/o/r/issues", "-f", "title=T", "-f", "body=x"], "issue"),
])
def test_the_design_write_forms(tool, args, kind):
    project, host = ("ee-probe/calc", HOST) if tool == "glab" else ("o/r", "github.com")
    assert ee_shim.design_forge_check(tool, args, project, True, host, host) == (None, kind)


@pytest.mark.parametrize("tool,args", [
    ("glab", ["issue", "create", "-t", "a\nb", "-d", "x"]),
    ("glab", ["issue", "create", "-t", "x" * 256, "-d", "x"]),
    ("glab", ["issue", "create", "-t", " ", "-d", "x"]),
    ("glab", ["issue", "create", "-t", "T", "-d", "-"]),
    ("glab", ["issue", "create", "-t", "T", "-d", "x", "--label=factory"]),
    ("glab", ["issue", "create", "-t", "T", "-d", "x", "--yes=1"]),
    ("glab", ["mr", "note", "x", "-m", "hi"]),
    ("glab", ["mr", "note", "58"]),
    ("gh", ["issue", "create", "-t", "T", "-b", "x", "-l", "factory"]),
    ("gh", ["issue", "create", "-t", "T", "-b", "x", "-w"]),
    ("gh", ["pr", "comment", "58", "-b", "x", "--edit-last"]),
    ("gh", ["api", "-X", "POST", "repos/o/r/issues", "-f", "title=T", "-f", "assignees[]=x"]),
    ("gh", ["api", "-X", "POST", "repos/o/r/issues", "-F", "title=@file"]),
    ("gh", ["api", "-X", "POST", "repos/o/r/issues", "--input", "body.json"]),
])
def test_a_design_write_with_anything_more_is_refused(tool, args):
    project, host = ("ee-probe/calc", HOST) if tool == "glab" else ("o/r", "github.com")
    why, kind = ee_shim.design_forge_check(tool, args + ["-R", project], project, True, host, host)
    assert why and kind, (args, why, kind)


def test_a_design_chat_writes_at_most_its_hours_cap(design, monkeypatch):
    monkeypatch.setenv("IR_EE_HOME", str(design / "home/.issue-radar-ee"))
    t = 1_800_000_000.0
    for i in range(ee_shim.DESIGN_CAPS["issue"]):
        assert ee_shim.design_count("b1", "7", "issue", t + i) is None
    why = ee_shim.design_count("b1", "7", "issue", t + 20)
    assert why and "10 issues in the last hour" in why
    assert ee_shim.design_count("b1", "7", "comment", t + 20) is None  # each kind has its own count
    assert ee_shim.design_count("b1", "7", "issue", t + ee_shim.DESIGN_CAP_SECS + 1) is None  # an hour later
    count = design / "home/.issue-radar-ee/design_ws/b1/7" / ee_shim.DESIGN_COUNT_FILE
    assert count.stat().st_mode & 0o777 == 0o600
    count.unlink()
    os.symlink(design / "elsewhere", count)  # a link is never followed: fail closed
    assert "cannot be kept" in ee_shim.design_count("b1", "7", "issue", t)
