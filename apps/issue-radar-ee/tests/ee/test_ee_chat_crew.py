"""#379: only a crew's chat is restricted on the code host; any other chat acts as the person.

The shim tells a crew's chat by the chat's id (``KIRO_SESSION_ID``), which it looks up in the
core's session map of the gateway (``shims.json`` ``session_map``): a slot
``dashboard:crew-<crew id>`` is that crew's chat, in any folder. Any other chat of the gateway
acts as the person, under the person's own sign-in on this machine (#435: their own ``glab`` and
``gh`` login and git credential helpers, never the ``operator`` token that "Connect a repository"
stored). ``docs/modules/identities.md``, "A chat that is not a crew's acts as the person (#379,
#435)".
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from kirocrew_ee.issue_radar.backend import ee_creds, ee_shim

from .test_ee_shim import AUTO_TOKEN, BOUND, CREW_TOKEN, HOST, OP_TOKEN, _agent_clone, _agent_git_env, _connected, _run, _store
from .test_ee_shim import needs_git
from .test_ee_shim import env  # noqa: F401 - the fixture

CREW_SID, CREW_NEXT, CHAT_SID = "sess_crew-0001", "sess_crew-0002", "sess_chat-0001"


def _map_file(env) -> Path:  # noqa: F811
    cfg = json.loads((env / "home" / ".issue-radar-ee" / "bin" / "shims.json").read_text())
    return Path(cfg["session_map"])


def _write_map(env, doc) -> Path:  # noqa: F811
    path = _map_file(env)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(doc if isinstance(doc, str) else json.dumps(doc))
    return path


def _sessions(env):  # noqa: F811
    """The core's map: the crew c1's chat (mid-rollover: a new id not landed yet) and a
    person's chat."""
    return _write_map(env, {
        "dashboard:crew-c_0000c001": {"sid": "sess_other-crew"},
        "dashboard:crew-c1": {"sid": "sess_not-a-crew-id"},  # not the shape of a crew id: not a crew's
        "dashboard:chat-1-1795549223": {"sid": CHAT_SID, "cwd": "/x"},
        "dashboard:crew-c_0000c1c1": {"sid": CREW_SID, "unlanded_sid": CREW_NEXT, "cwd": "/x"},
    })


def _chat(sid: str, **more) -> dict:
    return {"KIROCREW_SCRATCH": "/tmp/scratch", "KIRO_SESSION_ID": sid, **more}


def _crew_store(env):  # noqa: F811
    """:func:`_connected` with the crew ``c_0000c1c1`` mapped to the crew token."""
    _connected(env)
    doc = json.loads(ee_creds.roles_path().read_text())
    doc["bindings"]["b1"]["crews"]["c_0000c1c1"] = "crew"
    ee_creds.save_roles(doc)


def test_install_names_the_gateways_session_map(env):  # noqa: F811
    assert _map_file(env) == ee_shim.session_map_path()
    assert ee_shim.session_map_path().name == "session_map.json"


@pytest.mark.parametrize("cwd", ["ee-ws/c_0000c1c1/repo", "elsewhere", "ee-ws/my-own-project"])
@pytest.mark.parametrize("sid", [CREW_SID, CREW_NEXT])
def test_a_crews_chat_is_the_crew_in_its_folder_and_outside_it(env, cwd, sid):  # noqa: F811
    _crew_store(env)
    _sessions(env)
    (env / "home" / "ee-ws" / "c_0000c1c1" / "repo").mkdir(parents=True, exist_ok=True)
    out = _run(env, "glab", ["mr", "create", "--fill", *BOUND], cwd, _chat(sid))
    assert out.returncode == 0, out.stderr
    assert f"GITLAB_TOKEN={CREW_TOKEN} " in out.stdout and OP_TOKEN not in out.stdout and AUTO_TOKEN not in out.stdout
    assert "as crew:c_0000c1c1" in out.stderr


def test_a_crews_chat_outside_its_folder_is_never_the_person_even_unmapped(env):  # noqa: F811
    """A crew no binding maps is refused, never the person and never automation."""
    _connected(env)
    _sessions(env)
    out = _run(env, "glab", ["mr", "create", "--fill", *BOUND], "elsewhere", _chat(CREW_SID))
    assert out.returncode == 1 and "tool=" not in out.stdout
    assert OP_TOKEN not in out.stdout + out.stderr and AUTO_TOKEN not in out.stdout


def test_a_crews_git_credential_outside_its_folder_is_the_crews(env):  # noqa: F811
    _crew_store(env)
    _sessions(env)
    req = "protocol=https\nhost=gitlab.stand.example\npath=ee-probe/calc.git\n\n"
    out = _run(env, "git-credential-ee", ["get"], "elsewhere", _chat(CREW_SID), stdin=req)
    assert out.returncode == 0 and f"password={CREW_TOKEN}\n" in out.stdout, out.stderr


def test_another_chat_acts_as_the_person_after_connect(env):  # noqa: F811
    _crew_store(env)
    _sessions(env)
    out = _run(env, "glab", ["mr", "create", "--fill", *BOUND], "elsewhere", _chat(CHAT_SID))
    assert out.returncode == 0, out.stderr
    assert "GITLAB_TOKEN= " in out.stdout and OP_TOKEN not in out.stdout and AUTO_TOKEN not in out.stdout
    assert f"as {ee_shim.PERSON_SIGN_IN}" in out.stderr and OP_TOKEN not in out.stderr
    out = _run(env, "git", ["fetch", "origin"], "elsewhere", _chat(CHAT_SID))
    assert "cfg credential" not in out.stdout and OP_TOKEN not in out.stdout, out.stdout
    assert f"git fetch as {ee_shim.PERSON_SIGN_IN}" in out.stderr, out.stderr


def test_a_chat_the_map_does_not_name_is_never_the_person(env):  # noqa: F811
    """Review of !402: a crew's subagent has its own chat id, which the map does not list.
    Outside the crew's folder it is refused, never the person; inside it the folder decides."""
    _crew_store(env)
    _sessions(env)
    (env / "home" / "ee-ws" / "c_0000c1c1" / "repo").mkdir(parents=True, exist_ok=True)
    sub = _chat("sess_a-crews-subagent")
    out = _run(env, "glab", ["mr", "create", "--fill", *BOUND], "elsewhere", sub)
    assert out.returncode == 1 and "tool=" not in out.stdout
    assert OP_TOKEN not in out.stdout + out.stderr and AUTO_TOKEN not in out.stdout
    assert "the gateway's list of chats does not name it" in out.stderr
    req = "protocol=https\nhost=gitlab.stand.example\npath=ee-probe/calc.git\n\n"
    cred = _run(env, "git-credential-ee", ["get"], "elsewhere", sub, stdin=req)
    assert OP_TOKEN not in cred.stdout and AUTO_TOKEN not in cred.stdout, cred.stdout
    inside = _run(env, "glab", ["mr", "create", "--fill", *BOUND], "ee-ws/c_0000c1c1/repo", sub)
    assert inside.returncode == 0 and f"GITLAB_TOKEN={CREW_TOKEN} " in inside.stdout, inside.stderr


@needs_git
def test_a_persons_chat_pushes_as_the_person_and_an_unnamed_chat_gets_no_token(env):  # noqa: F811
    """Review of !402, #435: a chat that is not a crew's pushes a bound repository as the person
    (the shim does not refuse it as automation; git's helper answers with the person's own
    helpers on this machine, never the operator token). A chat id the map does not name gets no
    token for it."""
    _crew_store(env)
    _sessions(env)
    where = _agent_clone(env, f"https://{HOST}/ee-probe/calc.git")
    person = _agent_git_env(env, KIRO_SESSION_ID=CHAT_SID)
    out = _run(env, "git", ["push", "origin", "work"], where, person)
    assert "automation_read_only" not in out.stderr and AUTO_TOKEN not in out.stdout + out.stderr, out.stderr
    req = f"protocol=https\nhost={HOST}\npath=ee-probe/calc.git\n\n"
    out = _run(env, "git", ["credential", "fill"], where, person, stdin=req)
    assert "password=OWNER-SECRET" in out.stdout and OP_TOKEN not in out.stdout, out.stderr
    out = _run(env, "git", ["credential", "fill"], where, _agent_git_env(env, KIRO_SESSION_ID="sess_a-subagent"), stdin=req)
    assert OP_TOKEN not in out.stdout and AUTO_TOKEN not in out.stdout, out.stdout


def test_another_chat_before_connect_runs_under_the_machines_sign_in(env):  # noqa: F811
    """#435: before "Connect a repository" the chat is the person all the same: the real program
    runs under the machine's sign-in, with no refusal."""
    _store(env)
    _sessions(env)
    out = _run(env, "glab", ["mr", "create", "--fill", *BOUND], "elsewhere", _chat(CHAT_SID))
    assert out.returncode == 0 and "GITLAB_TOKEN= " in out.stdout and AUTO_TOKEN not in out.stdout, out.stderr
    assert "connect the repository on the page first" not in out.stderr


def test_a_chat_without_an_id_is_the_crew_in_its_folder_and_the_person_elsewhere(env):  # noqa: F811
    """A core that names no chat: the owner's rule on #379, folder first, else the person."""
    _crew_store(env)
    _sessions(env)
    (env / "home" / "ee-ws" / "c_0000c1c1" / "repo").mkdir(parents=True, exist_ok=True)
    scratch = {"KIROCREW_SCRATCH": "/tmp/scratch"}
    inside = _run(env, "glab", ["api", "user", *BOUND], "ee-ws/c_0000c1c1/repo", scratch)
    outside = _run(env, "glab", ["api", "user", *BOUND], "elsewhere", scratch)
    assert f"GITLAB_TOKEN={CREW_TOKEN} " in inside.stdout, inside.stderr
    assert "GITLAB_TOKEN= " in outside.stdout and OP_TOKEN not in outside.stdout, outside.stderr  # #435


def test_an_unknown_chat_is_refused_and_says_whether_it_is_of_this_gateway(env):  # noqa: F811
    """How the shim tells the caller is on this gateway: the caller's ``KIROCREW_HOME`` (else
    ``~/.kiro/crew``) is the folder of the map ``install()`` named. Neither is the person."""
    _crew_store(env)
    path = _sessions(env)
    here = _run(env, "glab", ["api", "user", *BOUND], "elsewhere",
                _chat("sess_unknown", KIROCREW_HOME=str(path.parent)))
    assert here.returncode == 1 and OP_TOKEN not in here.stdout, here.stderr
    assert "the gateway's list of chats does not name it" in here.stderr
    other = _run(env, "glab", ["api", "user", *BOUND], "elsewhere",
                 _chat("sess_unknown", KIROCREW_HOME=str(env / "another-gateway")))
    assert other.returncode == 1 and "tool=" not in other.stdout and OP_TOKEN not in other.stdout
    assert "it is not a chat of this gateway" in other.stderr
    # A chat the map lists is told by the map, whatever home it names.
    crew = _run(env, "glab", ["api", "user", *BOUND], "elsewhere",
                _chat(CREW_SID, KIROCREW_HOME=str(env / "another-gateway")))
    assert f"GITLAB_TOKEN={CREW_TOKEN} " in crew.stdout, crew.stderr


@pytest.mark.parametrize("text", ["not json", "[1, 2]"])
def test_a_map_that_cannot_be_read_is_refused_never_the_person(env, text):  # noqa: F811
    _crew_store(env)
    _write_map(env, text)
    out = _run(env, "glab", ["api", "user", *BOUND], "elsewhere", _chat(CHAT_SID))
    assert out.returncode == 1 and "tool=" not in out.stdout and OP_TOKEN not in out.stdout
    assert "the gateway's list of chats cannot be read" in out.stderr


def test_a_missing_map_names_no_chat(env):  # noqa: F811
    _crew_store(env)
    _map_file(env).unlink()
    out = _run(env, "glab", ["api", "user", *BOUND], "elsewhere", _chat(CREW_SID))
    assert out.returncode == 1 and OP_TOKEN not in out.stdout, out.stderr
    assert "the gateway's list of chats does not name it" in out.stderr


def test_shims_installed_before_379_are_refused_for_a_chat(env):  # noqa: F811
    _crew_store(env)
    f = env / "home" / ".issue-radar-ee" / "bin" / "shims.json"
    cfg = json.loads(f.read_text())
    del cfg["session_map"]
    f.write_text(json.dumps(cfg))
    out = _run(env, "glab", ["api", "user", *BOUND], "elsewhere", _chat(CHAT_SID))
    assert out.returncode == 1 and "restart the gateway" in out.stderr and OP_TOKEN not in out.stdout
    # A crew in its own folder is decided by the folder first, as before.
    assert f"GITLAB_TOKEN={CREW_TOKEN} " in _run(env, "glab", ["api", "user"], "ee-ws/c1/repo", _chat(CHAT_SID)).stdout
    # A person's own terminal is not a chat: unchanged.
    assert "GITLAB_TOKEN= " in _run(env, "glab", ["api", "user", *BOUND], "elsewhere").stdout


def test_the_door_has_no_person_chat_question_any_more():
    from kirocrew_ee.issue_radar.backend import ee_door

    status, body = ee_door.handle({"verb": "person-chat"}, None, [os.getpid()])
    assert status != 200 or "person" not in body
    with pytest.raises(ImportError):
        __import__("kirocrew_ee.issue_radar.backend.ee_person_chat")


def test_chat_crew_reads_every_id_of_a_slot(tmp_path):
    path = tmp_path / "session_map.json"
    path.write_text(json.dumps({"dashboard:crew-c_0000abcd": {"sid": "a", "unlanded_sid": "b", "discarded_sid": "c"},
                                "dashboard:chat-2-1": {"sid": "d"}}))
    cfg, home = {"session_map": str(path)}, {"KIROCREW_HOME": str(tmp_path)}
    for sid in ("a", "b", "c"):
        assert ee_shim.chat_crew(cfg, {"KIRO_SESSION_ID": sid, **home}) == "c_0000abcd"
    assert ee_shim.chat_crew(cfg, {"KIRO_SESSION_ID": "d", **home}) == ""
    assert ee_shim.chat_crew(cfg, {"KIRO_SESSION_ID": "e", **home}) is None
    assert ee_shim.chat_crew(cfg, {**home}) == ""
