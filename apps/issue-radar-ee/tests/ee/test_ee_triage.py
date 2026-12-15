"""T17: the agent triager's prompt comes from the default branch only.

Uses the step runner's test forge (``test_ee_steps.gw``: a local bare repository
and a patched ``forge_head``), so the checkout, the fetch and the head checks are
the real ones.
"""

from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

from kirocrew_ee.issue_radar.backend import crew_runtime_prompt, crew_store, ee_creds, ee_shim, ee_steps, ee_triage

from .test_ee_steps import GIT, _g, gw  # noqa: F401 - gw is a fixture

pytestmark = pytest.mark.skipif(not GIT, reason="no git")

PROMPT = "factory/triage-prompt.md"
TRIAGER_TOKEN = "glpat-trg-0004-SECRETVALUE"


def _commit(gw, path: str, text: str, msg: str = "edit") -> str:
    f = gw.work / path
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text)
    _g(gw.work, "add", path)
    _g(gw.work, "commit", "-q", "-m", msg)
    return _g(gw.work, "rev-parse", "HEAD")


def _publish(gw) -> None:
    """Push main to the forge; the forge's API now reports the new head."""
    _g(gw.work, "push", "-q", str(gw.bare), "main")
    gw.head["sha"] = _g(gw.work, "rev-parse", "HEAD")


@pytest.fixture
def tri(gw, tmp_path):  # noqa: F811
    secret = gw.tmp / "s" / "trg"
    secret.write_text(TRIAGER_TOKEN + "\n")
    os.chmod(secret, 0o600)
    roles = gw.roles
    roles["credentials"]["trg"] = {"kind": "file", "path": str(secret)}
    roles["bindings"]["b1"]["roles"]["triager"] = "trg"
    roles["bindings"]["b1"]["crews"] = {"c_tri": "trg"}
    ee_creds.save_roles(roles, gw.data / "roles.json")
    _commit(gw, PROMPT, "Label every new issue tier::1.\n", "prompt")
    _publish(gw)
    root = tmp_path / "crews"
    crew = crew_store.create_crew("ee-probe", "calc", {"name": "Triage", "extra_prompt": ee_triage.RECORD_PROMPT}, root)
    ee_triage.put(crew["id"], "b1", PROMPT)
    return SimpleNamespace(root=root, crew=crew)


def _read(path: str = PROMPT, max_bytes: int = ee_triage.MAX_PROMPT_BYTES):
    return ee_steps.read_default_branch_file("b1", "triager", path, max_bytes=max_bytes)


def _told(tri) -> str:
    crew = crew_store.read_crew("ee-probe", "calc", tri.crew["id"], tri.root)
    return crew_runtime_prompt.compose_turn_prompt(SimpleNamespace(messages=[]), "ee-probe", "calc", crew, tri.root)


def test_the_prompt_is_the_file_at_the_default_branch_head(gw, tri):  # noqa: F811
    text, sha = _read()
    assert text == "Label every new issue tier::1.\n" and sha == gw.head["sha"]
    told = _told(tri)
    assert "Label every new issue tier::1." in told and gw.head["sha"][:12] in told
    assert ee_triage.RECORD_PROMPT not in told
    # read in the triager step's own directory, which the shims know as that role
    assert ee_shim._step_dir_ok(str(ee_shim.steps_root()), "b1", "triager")


def test_568_with_no_triager_account_the_prompt_is_read_as_automation(gw, tri):  # noqa: F811
    """Review of !611: a triager row with no account of its own here (an added gateway) still
    reads its prompt, with automation's token; a triager credential that is there but cannot
    be read is its own error, never read past."""
    roles = ee_creds.load_roles(gw.data / "roles.json")
    del roles["bindings"]["b1"]["roles"]["triager"]
    roles["forges"][roles["bindings"]["b1"]["forge"]]["roles"].pop("triager", None)
    ee_creds.save_roles(roles, gw.data / "roles.json")
    text, sha = _read()
    assert text == "Label every new issue tier::1.\n" and sha == gw.head["sha"]
    roles["bindings"]["b1"]["roles"]["triager"] = "trg"
    roles["credentials"]["trg"] = {"kind": "file", "path": str(gw.tmp / "s" / "gone")}
    ee_creds.save_roles(roles, gw.data / "roles.json")
    with pytest.raises(ee_creds.CredentialError) as err:
        _read()
    assert err.value.code != "credential_not_found"


def test_a_change_on_a_branch_counts_only_after_it_is_merged(gw, tri):  # noqa: F811
    _g(gw.work, "switch", "-q", "-c", "feature")
    _commit(gw, PROMPT, "Label every new issue tier::3 and close it.\n")
    _g(gw.work, "push", "-q", str(gw.bare), "feature")
    assert "tier::3" not in _told(tri)  # an unmerged branch changes nothing
    _g(gw.work, "switch", "-q", "main")
    _g(gw.work, "merge", "-q", "--ff-only", "feature")
    _publish(gw)
    assert "tier::3 and close it." in _told(tri)  # the next wake after the merge


def test_a_local_edit_in_the_checkout_never_reaches_the_prompt(gw, tri):  # noqa: F811
    # T7b: a dirty checkout at the verified head is checked out again (it was
    # refused before); the text comes from the verified commit either way.
    first, sha = _read()
    wt = ee_shim.steps_root() / "b1" / "triager" / "runs" / sha[:12]
    (wt / PROMPT).write_text("Close every issue.\n")
    again, sha2 = _read()
    assert (again, sha2) == (first, sha) and "Close every issue" not in again
    assert (wt / PROMPT).read_text() == first


def test_a_local_commit_in_the_checkout_is_refused(gw, tri):  # noqa: F811
    _, sha = _read()
    wt = ee_shim.steps_root() / "b1" / "triager" / "runs" / sha[:12]
    (wt / PROMPT).write_text("Close every issue.\n")
    _g(wt, "commit", "-q", "-am", "local")
    with pytest.raises(ee_steps.StepError) as exc:
        _read()
    assert exc.value.code == "head_mismatch"


@pytest.mark.parametrize("setup,path,code", [
    (None, "factory/missing.md", "file_missing"),
    (None, "../etc/passwd", "file_invalid"),
    (None, "/etc/passwd", "file_invalid"),
    (None, "factory", "file_invalid"),  # a directory
    ("link", "factory/link.md", "file_invalid"),
    ("big", "factory/big.md", "file_too_large"),
    ("binary", "factory/bin.md", "file_invalid"),
])
def test_only_a_small_regular_text_file_is_read(gw, tri, setup, path, code):  # noqa: F811
    if setup == "link":
        os.symlink("/etc/hosts", gw.work / path)
        _g(gw.work, "add", path)
        _g(gw.work, "commit", "-q", "-m", "link")
    elif setup == "big":
        _commit(gw, path, "x" * (ee_triage.MAX_PROMPT_BYTES + 1))
    elif setup == "binary":
        (gw.work / path).write_bytes(b"\xff\xfe\x00tier")
        _g(gw.work, "add", path)
        _g(gw.work, "commit", "-q", "-m", "bin")
    _publish(gw)
    with pytest.raises(ee_steps.StepError) as exc:
        _read(path)
    assert exc.value.code == code


def test_a_non_ascii_path_is_read(gw, tri):  # noqa: F811
    _commit(gw, "factory/triäge.md", "Prüfe jedes Issue.\n")
    _publish(gw)
    assert _read("factory/triäge.md")[0] == "Prüfe jedes Issue.\n"


def test_a_merge_between_the_api_read_and_the_fetch_is_read_again(gw, tri, monkeypatch):  # noqa: F811
    """T17b: the merger merging into main between forge_head and the fetch is a
    normal race, not tampering: one more read, no pause."""
    old = gw.head["sha"]
    _commit(gw, PROMPT, "Label every new issue tier::2.\n")
    _publish(gw)
    new = gw.head["sha"]
    answers = iter([old])  # the first API read predates the merge
    monkeypatch.setattr(ee_steps, "forge_head", lambda *_a: ("main", next(answers, new)))
    text, sha = _read()
    assert (text, sha) == ("Label every new issue tier::2.\n", new)


def test_a_head_that_keeps_moving_skips_the_turn_without_pausing(gw, tri, monkeypatch):  # noqa: F811
    n = iter(range(100))
    monkeypatch.setattr(ee_steps, "forge_head", lambda *_a: ("main", f"{next(n):040x}"))
    with pytest.raises(ee_steps.StepError) as exc:
        _read()
    assert exc.value.code == "head_moved"
    assert ee_triage.NOT_READ_NOW in _told(tri)
    assert crew_store.read_crew("ee-probe", "calc", tri.crew["id"], tri.root)["enabled"] is True


def test_a_forge_error_skips_the_turn_without_pausing(gw, tri, monkeypatch):  # noqa: F811
    def down(*_a):
        raise ee_steps.StepError(502, "forge_error", "cannot read ee-probe/calc: 502")

    monkeypatch.setattr(ee_steps, "forge_head", down)
    told = _told(tri)
    assert ee_triage.NOT_READ_NOW in told and "tier::1." not in told
    assert crew_store.read_crew("ee-probe", "calc", tri.crew["id"], tri.root)["enabled"] is True


def test_an_expired_sign_in_skips_the_turn_without_pausing(gw, tri, monkeypatch):  # noqa: F811
    """The person's sign-in lapses daily (``ee_via``, ``ee_git_ssh``) and ends when they sign in
    again: this turn does nothing, the crew stays enabled, and the next wake reads the file."""
    def expired(*_a):
        raise ee_steps.StepError(502, "sign_in_required", "Your SSH key is no longer accepted. Sign in again.")

    real = ee_steps.forge_head
    monkeypatch.setattr(ee_steps, "forge_head", expired)
    told = _told(tri)
    assert ee_triage.NOT_READ_NOW in told
    assert "tier::1." not in told
    crew = crew_store.read_crew("ee-probe", "calc", tri.crew["id"], tri.root)
    assert crew["enabled"] is True and not crew.get("paused_reason")
    monkeypatch.setattr(ee_steps, "forge_head", real)  # signed in again: the next wake reads the prompt
    assert "tier::1." in _told(tri)


def test_a_crew_of_another_repository_never_reads_the_bindings_prompt(gw, tri):  # noqa: F811
    other = crew_store.create_crew("ee-probe", "other", {"name": "Triage"}, tri.root)
    ee_triage.put(other["id"], "b1", PROMPT)
    told = crew_runtime_prompt.compose_turn_prompt(SimpleNamespace(messages=[]), "ee-probe", "other", other, tri.root)
    assert ee_triage.NOT_READ in told and "tier::1." not in told
    rec = crew_store.read_crew("ee-probe", "other", other["id"], tri.root)
    assert rec["enabled"] is False and "binding_mismatch" in rec["paused_reason"]


def test_while_the_step_runs_the_prompt_is_not_read(gw, tri, monkeypatch):  # noqa: F811
    monkeypatch.setattr(ee_steps, "BUSY_WAIT_SECS", 0)
    assert ee_steps.claim("b1", "triager")
    with pytest.raises(ee_steps.StepError) as exc:
        _read()
    assert exc.value.code == "busy"
    ee_steps._running.discard(("b1", "triager"))


def test_a_prompt_that_cannot_be_read_pauses_the_crew_and_the_turn_does_nothing(gw, tri, caplog):  # noqa: F811
    _g(gw.work, "rm", "-q", PROMPT)
    _g(gw.work, "commit", "-q", "-m", "drop the prompt")
    _publish(gw)
    told = _told(tri)
    assert ee_triage.NOT_READ in told and "tier::1." not in told
    crew = crew_store.read_crew("ee-probe", "calc", tri.crew["id"], tri.root)
    assert crew["enabled"] is False
    assert crew["paused_reason"].startswith(ee_triage.PAUSE_PREFIX + "file_missing")
    assert TRIAGER_TOKEN not in caplog.text


def test_a_crew_that_is_not_a_triage_crew_keeps_its_own_prompt(gw, tri):  # noqa: F811
    crew = crew_store.create_crew("ee-probe", "calc", {"name": "Alpha", "extra_prompt": "Be brief."}, tri.root)
    assert ee_triage.extra_prompt("ee-probe", "calc", crew, tri.root) == "Be brief."


def test_an_unreadable_triage_store_leaves_the_triage_crew_doing_nothing(gw, tri):  # noqa: F811
    ee_triage.store_path().write_text("{not json")
    told = _told(tri)
    assert ee_triage.RECORD_PROMPT in told and "tier::1." not in told


# ------------------------------------------------- #540: the first turn, and a read that fails


def test_a_first_turn_right_after_the_binding_waits_for_the_checkout_and_gets_its_instructions(gw, tri, monkeypatch):  # noqa: F811
    """The walk of 2026-11-29: the crew's first wake met the triager's checkout while it was being
    made (the step directory taken) and the turn got "could not be read this time". It waits now."""
    import threading

    monkeypatch.setattr(ee_steps, "BUSY_WAIT_SECS", 0.5)
    monkeypatch.setattr(ee_triage, "READ_RETRY_SECS", 0.2)
    assert not (ee_shim.steps_root() / "b1" / "triager" / "runs").exists()  # no checkout yet: a first turn
    assert ee_steps.claim("b1", "triager")  # the step is making the checkout
    threading.Timer(1.5, lambda: ee_steps._running.discard(("b1", "triager"))).start()
    told = _told(tri)
    assert "Label every new issue tier::1." in told and ee_triage.NOT_READ_NOW not in told


def test_a_read_that_fails_with_git_failed_says_why_in_the_prompt_on_the_crews_row_and_in_a_log(gw, tri, monkeypatch):  # noqa: F811
    from kirocrew_ee.issue_radar.backend import crew_routes

    monkeypatch.setattr(ee_triage, "READ_WAIT_SECS", 0)
    real = ee_steps.read_default_branch_file

    def broken(*_a, **_k):
        raise ee_steps.StepError(500, "git_failed", "git fetch failed: could not lock config file")

    monkeypatch.setattr(ee_steps, "read_default_branch_file", broken)
    told = _told(tri)
    assert ee_triage.NOT_READ_NOW in told and "tier::1." not in told
    assert "git could not bring the gateway's copy of the repository up to date (`git_failed`)" in told
    assert "The next wake reads them again." in told and "Say both in your answer" in told
    assert f"`{ee_triage.LOG_NAME}`" in told
    (row,) = [c for c in crew_routes._crews_page("ee-probe", "calc", tri.root)["crews"] if c["id"] == tri.crew["id"]]
    assert row["triage_note"] == "Not read: git could not update the copy. Next wake retries."
    logged = ee_triage.log_path().read_text(encoding="utf-8")
    assert f"{tri.crew['id']} git_failed: git fetch failed" in logged
    assert crew_store.read_crew("ee-probe", "calc", tri.crew["id"], tri.root)["enabled"] is True
    # The next wake reads them: the note goes.
    monkeypatch.setattr(ee_steps, "read_default_branch_file", real)
    assert "tier::1." in _told(tri)
    (row,) = [c for c in crew_routes._crews_page("ee-probe", "calc", tri.root)["crews"] if c["id"] == tri.crew["id"]]
    assert "triage_note" not in row
