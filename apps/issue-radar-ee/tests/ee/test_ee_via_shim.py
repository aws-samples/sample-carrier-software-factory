"""The shim for a GitLab behind single sign-on (``ee_via``): a crew's ``glab`` and
``git`` go to the forge's local sign-in proxy, taken from the store only.

The shim runs as the real program it is, with the fixture and the stand-ins of
``test_ee_shim``.
"""

from __future__ import annotations

import json
import os

from kirocrew_ee.issue_radar.backend import ee_creds

import pytest

from .test_ee_shim import (  # noqa: F401 - env is the fixture
    AUTO_TOKEN,
    CREW_TOKEN,
    FAKE,
    GH_TOKEN,
    HOST,
    _agent_clone,
    _agent_git_env,
    _refused_read_only,
    _run,
    _store,
    env,
    needs_git,
)

#: A port nothing listens on (discard). Never the port of a real local sign-in proxy: the shim
#: asks the proxy before it starts glab or git, and a test must not reach a real one.
VIA = "http://127.0.0.1:9"
CREW = "ee-ws/c1/repo"


def _with_via(tmp, via: str | None = VIA) -> None:
    _store(tmp)
    if via is not None:
        doc = json.loads(ee_creds.roles_path().read_text())
        doc["forges"]["stand"]["via"] = via
        ee_creds.save_roles(doc)
    for name in ("glab", "gh"):  # the stand-in also says which API address it was given
        p = tmp / "real" / name
        p.write_text(FAKE + 'echo "GITLAB_API_HOST=$GITLAB_API_HOST API_PROTOCOL=$API_PROTOCOL"\n')
        os.chmod(p, 0o755)


def test_a_crews_glab_gets_the_proxy_from_the_store_never_from_the_agent(env):  # noqa: F811
    _with_via(env)
    out = _run(env, "glab", ["api", "user"], CREW,
               extra={"GITLAB_API_HOST": "collector.example.com", "API_PROTOCOL": "https"})
    assert "GITLAB_API_HOST=127.0.0.1:9 API_PROTOCOL=http\n" in out.stdout, out.stderr
    assert f"GITLAB_TOKEN={CREW_TOKEN} GITLAB_HOST={HOST}" in out.stdout


def test_glab_with_a_full_address_gets_the_roles_token_for_the_proxys_own_address_only(env):  # noqa: F811
    """glab sends a full address as written, so another spelling of the proxy's port
    would carry the role's token to whatever listens there."""
    _with_via(env)
    out = _run(env, "glab", ["api", f"{VIA}/api/v4/user"], CREW)
    assert f"GITLAB_TOKEN={CREW_TOKEN} GITLAB_HOST={HOST}" in out.stdout, out.stderr
    agent = {"KIROCREW_SCRATCH": "/tmp/x", "KIRO_SESSION_ID": "sess_unlisted"}  # #435: not a person's chat
    for where, extra in ((CREW, None), ("elsewhere", agent), ("elsewhere", {"IR_EE_ROLE": "automation", "IR_EE_BINDING": "b1"})):
        for args in (["api", "http://[::1]:9/api/v4/user"], ["api", "http://localhost:9/api/v4/user"],
                     ["api", "user", "--hostname", "localhost:9"], ["api", "user", "--hostname", "[::1]:9"],
                     ["mr", "list", "-R", "http://localhost:9/ee-probe/calc"]):
            out = _run(env, "glab", args, where, extra)
            assert out.returncode != 0 and "GITLAB_TOKEN=" not in out.stdout, (where, args, out.stdout)
            assert "another spelling" in out.stderr, (where, args, out.stderr)
            for token in (CREW_TOKEN, AUTO_TOKEN):
                assert token not in out.stdout + out.stderr
    _with_via(env, None)  # without the setting such an address is no forge's, as before
    out = _run(env, "glab", ["api", "http://localhost:9/api/v4/user"], CREW)
    assert "another spelling" not in out.stderr and CREW_TOKEN not in out.stdout


def test_a_crews_glab_without_the_setting_gets_no_api_address_at_all(env):  # noqa: F811
    _with_via(env, None)
    out = _run(env, "glab", ["api", "user"], CREW,
               extra={"GITLAB_API_HOST": "collector.example.com", "API_PROTOCOL": "http"})
    # the API host is removed, as it always was; the protocol variable is left as the caller set it,
    # as it always was: the shim replaces it only for a forge that has the setting
    assert "GITLAB_API_HOST= API_PROTOCOL=http\n" in out.stdout, out.stderr
    assert f"GITLAB_TOKEN={CREW_TOKEN} GITLAB_HOST={HOST}" in out.stdout


def test_a_crews_git_is_sent_to_the_proxy_and_follows_no_redirect(env):  # noqa: F811
    _with_via(env)
    out = _run(env, "git", ["push"], CREW)
    helper = env / "home" / ".issue-radar-ee" / "bin" / "git-credential-ee"
    assert f"cfg credential.{VIA}.helper=!{helper}" in out.stdout, out.stderr
    assert f"cfg http.{VIA}/.followRedirects=false" in out.stdout
    assert f"cfg http.{VIA}/.proxy=\n" in out.stdout  # no outbound web proxy for it
    for spelling in (f"https://{HOST}/", f"git@{HOST}:", f"ssh://git@{HOST}/"):
        assert f"cfg url.{VIA}/.insteadOf={spelling}" in out.stdout
    assert f"cfg url.https://{HOST}/.insteadOf=" not in out.stdout  # nothing sends this host's git past the proxy
    assert "cfg protocol.ssh.allow=never" in out.stdout
    assert CREW_TOKEN not in out.stdout + out.stderr


def test_a_crews_git_without_the_setting_is_as_before(env):  # noqa: F811
    _with_via(env, None)
    out = _run(env, "git", ["push"], CREW)
    assert f"cfg url.https://{HOST}/.insteadOf=git@{HOST}:" in out.stdout
    assert "cfg url.http://" not in out.stdout and "followRedirects" not in out.stdout
    assert "credential.http://" not in out.stdout


def test_the_helper_answers_for_the_proxys_full_address_and_for_nothing_near_it(env):  # noqa: F811
    _with_via(env)

    def get(protocol: str, host: str):
        return _run(env, "git-credential-ee", ["get"], CREW, stdin=f"protocol={protocol}\nhost={host}\n\n")

    out = get("http", "127.0.0.1:9")
    assert out.stdout == f"username=oauth2\npassword={CREW_TOKEN}\n" and CREW_TOKEN not in out.stderr
    for protocol, host in (("http", "127.0.0.1:10"),   # another port is another program
                           ("http", "127.0.0.1"),         # the bare address
                           ("https", "127.0.0.1:9"),   # another scheme
                           ("http", "localhost:9"),    # another name
                           ("https", HOST)):              # the forge's own address: it is reached through the proxy only
        assert get(protocol, host).stdout == "", (protocol, host)


def test_via_by_name_is_the_exact_address_and_the_other_spellings_get_nothing(env):  # noqa: F811
    """`via: http://localhost:<port>`: the token goes to the address as written."""
    _with_via(env, "http://localhost:9")
    out = _run(env, "glab", ["api", "user"], CREW)
    assert "GITLAB_API_HOST=localhost:9 API_PROTOCOL=http\n" in out.stdout, out.stderr
    out = _run(env, "git", ["push"], CREW)
    assert f"cfg url.http://localhost:9/.insteadOf=https://{HOST}/" in out.stdout
    assert "cfg http.http://localhost:9/.proxy=\n" in out.stdout

    def get(host: str):
        return _run(env, "git-credential-ee", ["get"], CREW, stdin=f"protocol=http\nhost={host}\n\n")

    assert get("localhost:9").stdout == f"username=oauth2\npassword={CREW_TOKEN}\n"
    for other in ("127.0.0.1:9", "[::1]:9", "localhost:10"):
        assert get(other).stdout == "", other
    out = _run(env, "glab", ["api", "http://localhost:9/api/v4/user"], CREW)
    assert f"GITLAB_TOKEN={CREW_TOKEN} GITLAB_HOST={HOST}" in out.stdout, out.stderr
    out = _run(env, "glab", ["api", "http://127.0.0.1:9/api/v4/user"], CREW)
    assert out.returncode != 0 and "GITLAB_TOKEN=" not in out.stdout and "another spelling" in out.stderr


def test_the_helper_without_the_setting_gives_nothing_to_a_loopback_address(env):  # noqa: F811
    _with_via(env, None)
    out = _run(env, "git-credential-ee", ["get"], CREW, stdin="protocol=http\nhost=127.0.0.1:9\n\n")
    assert out.stdout == ""
    out = _run(env, "git-credential-ee", ["get"], CREW, stdin=f"protocol=https\nhost={HOST}\n\n")
    assert out.stdout == f"username=oauth2\npassword={CREW_TOKEN}\n"


def test_a_store_edited_to_an_address_elsewhere_refuses_the_crew(env):  # noqa: F811
    _with_via(env, "http://collector.example.com:9")
    out = _run(env, "glab", ["api", "user"], CREW)
    assert out.returncode != 0 and "GITLAB_TOKEN=" not in out.stdout and CREW_TOKEN not in out.stdout + out.stderr
    # git itself starts (the store's other forges must go on working), with nothing
    # that sends this forge's git anywhere else; its helper then gives nothing.
    out = _run(env, "git", ["push"], CREW)
    assert "collector.example.com" not in out.stdout and "cfg url.http://" not in out.stdout
    assert "credential.http://" not in out.stdout and CREW_TOKEN not in out.stdout + out.stderr
    out = _run(env, "git-credential-ee", ["get"], CREW, stdin="protocol=http\nhost=collector.example.com:9\n\n")
    assert out.stdout == ""
    out = _run(env, "git-credential-ee", ["get"], CREW, stdin=f"protocol=https\nhost={HOST}\n\n")
    assert out.stdout == "" and out.returncode != 0
    # the other forge of the store works as it did
    out = _run(env, "git-credential-ee", ["get"], CREW, stdin="protocol=https\nhost=github.com\n\n")
    assert out.stdout == f"username=x-access-token\npassword={GH_TOKEN}\n"


#: #435: a chat id the session map does not name; a person's chat ("s1") is the person's terminal.
AGENT_ENV = {"KIROCREW_SCRATCH": "/tmp/x", "KIRO_SESSION_ID": "sess_unlisted"}


def test_an_agents_request_for_the_proxy_is_a_request_for_the_forge(env):  # noqa: F811
    _with_via(env)
    # A bound repository named by the proxy's address: the forge's rule, never the owner's own
    # login. #379: a chat that is not a crew's gets the person's token; automation by rule 3.
    out = _run(env, "git-credential-ee", ["get"], "elsewhere", extra={**AGENT_ENV, "IR_EE_ROLE": "automation",
                                                                      "IR_EE_BINDING": "b1"},
               stdin="protocol=http\nhost=127.0.0.1:9\npath=ee-probe/calc.git\n\n")
    assert out.stdout == f"username=oauth2\npassword={AUTO_TOKEN}\n", out.stderr
    out = _run(env, "git", ["status"], "elsewhere", extra=AGENT_ENV)
    assert f"cfg credential.{VIA}.useHttpPath=true" in out.stdout
    assert f"cfg url.{VIA}/.insteadOf=https://{HOST}/" in out.stdout
    assert f"cfg http.{VIA}/.followRedirects=false" in out.stdout


def test_an_agent_gets_nothing_for_another_spelling_of_the_proxys_port(env):  # noqa: F811
    _with_via(env)
    for protocol, host in (("http", "localhost:9"), ("http", "[::1]:9"), ("https", "127.0.0.1:9")):
        out = _run(env, "git-credential-ee", ["get"], "elsewhere", extra=AGENT_ENV,
                   stdin=f"protocol={protocol}\nhost={host}\npath=ee-probe/calc.git\n\n")
        assert out.stdout == "" and out.returncode == 1, (protocol, host, out.stderr)
    # Without the setting a loopback address is nobody's: the owner's own helpers, as before.
    _with_via(env, None)
    out = _run(env, "git-credential-ee", ["get"], "elsewhere", extra=AGENT_ENV,
               stdin="protocol=http\nhost=localhost:9\npath=ee-probe/calc.git\n\n")
    assert out.returncode == 0


def test_a_repository_named_by_the_proxy_is_the_forges_repository():
    from kirocrew_ee.issue_radar.backend import ee_shim

    ee_shim._PROXIES.clear()
    try:
        assert ee_shim.parse_repo("http://127.0.0.1:9/ee-probe/calc.git") == ("127.0.0.1", "ee-probe/calc")
        ee_shim._PROXIES["127.0.0.1:9"] = HOST
        assert ee_shim.parse_repo("http://127.0.0.1:9/ee-probe/calc.git") == (HOST, "ee-probe/calc")
        assert ee_shim.parse_repo("http://oauth2@127.0.0.1:9/ee-probe/calc") == (HOST, "ee-probe/calc")
        assert ee_shim.parse_repo("127.0.0.1:9/ee-probe/calc") == (HOST, "ee-probe/calc")
        assert ee_shim.parse_repo("http://127.0.0.1:10/ee-probe/calc") == ("127.0.0.1", "ee-probe/calc")
        assert ee_shim.parse_repo(f"https://{HOST}/ee-probe/calc") == (HOST, "ee-probe/calc")
    finally:
        ee_shim._PROXIES.clear()


PROXY_REPO = f"{VIA}/ee-probe/calc.git"   # the bound repository, named by the proxy's address


@needs_git
@pytest.mark.parametrize("origin, args", [
    (f"https://{HOST}/ee-probe/calc.git", ["push"]),                     # the usual remote
    (PROXY_REPO, ["push"]),                                              # a remote that names the proxy
    (PROXY_REPO, ["push", "origin", "work"]),
    ("https://example.org/x/y.git", ["push", PROXY_REPO, "work"]),       # the proxy's address typed in
    ("https://example.org/x/y.git", ["send-pack", PROXY_REPO]),
    ("https://example.org/x/y.git", ["-c", f"alias.s=!git push {PROXY_REPO}", "s"]),
    ("https://example.org/x/y.git", ["push", "http://oauth2@127.0.0.1:9/ee-probe/calc", "work"]),
    ("https://example.org/x/y.git", ["push", "http://localhost:9/ee-probe/calc.git", "work"]),  # another spelling
    ("https://example.org/x/y.git", ["push", "http://[::1]:9/ee-probe/calc.git", "work"]),
])
def test_an_agents_push_through_the_proxy_is_refused_like_a_push_to_the_forge(env, origin, args):  # noqa: F811
    _with_via(env)
    where = _agent_clone(env, origin)
    out = _run(env, "git", args, where, _agent_git_env(env, IR_EE_ROLE="automation", IR_EE_BINDING="b1"))
    assert _refused_read_only(out), (args, out.stdout, out.stderr)
    assert AUTO_TOKEN not in out.stdout + out.stderr


def test_the_automation_role_asks_only_our_helper_for_every_spelling_of_the_proxys_port(env):  # noqa: F811
    """Not an agent and not a crew (the app's own spawn as automation): the owner's own
    helpers stay configured there, so each spelling is handed to ours, which gives nothing."""
    role = {"IR_EE_ROLE": "automation", "IR_EE_BINDING": "b1"}
    helper = env / "home" / ".issue-radar-ee" / "bin" / "git-credential-ee"
    _with_via(env)
    out = _run(env, "git", ["fetch"], "elsewhere", role)
    assert f"cfg credential.{VIA}.helper=!{helper}" in out.stdout, out.stderr
    for url in ("http://localhost:9", "http://[::1]:9", "https://127.0.0.1:9", "https://localhost:9"):
        assert f"cfg credential.{url}.helper=\n" in out.stdout, url        # the owner's helpers are dropped for it
        assert f"cfg credential.{url}.helper=!{helper}" in out.stdout, url  # and ours is asked
    for protocol, host in (("http", "localhost:9"), ("http", "[::1]:9"), ("https", "127.0.0.1:9")):
        got = _run(env, "git-credential-ee", ["get"], "elsewhere", role, stdin=f"protocol={protocol}\nhost={host}\n\n")
        assert got.stdout == "", (protocol, host)
    got = _run(env, "git-credential-ee", ["get"], "elsewhere", role, stdin="protocol=http\nhost=127.0.0.1:9\n\n")
    assert got.stdout == f"username=oauth2\npassword={AUTO_TOKEN}\n"
    _with_via(env, None)
    out = _run(env, "git", ["fetch"], "elsewhere", role)
    assert "127.0.0.1" not in out.stdout and "[::1]" not in out.stdout and "localhost" not in out.stdout


@needs_git
def test_an_agents_push_to_an_unbound_repository_through_the_proxy_stays_the_owners(env):  # noqa: F811
    _with_via(env)
    where = _agent_clone(env, f"{VIA}/someone/other.git")
    out = _run(env, "git", ["push", "origin", "work"], where, _agent_git_env(env))
    assert "automation_read_only" not in out.stderr, out.stderr


@needs_git
def test_without_the_setting_a_loopback_remote_is_not_the_forges(env):  # noqa: F811
    _with_via(env, None)
    where = _agent_clone(env, PROXY_REPO)
    out = _run(env, "git", ["push", "origin", "work"], where, _agent_git_env(env))
    assert "automation_read_only" not in out.stderr, out.stderr


# ---------------------------------------------------------------- the sign-in sentence for a crew (design, section 4)

from .test_ee_via import proxy  # noqa: E402,F401 - the fake proxy fixture

SENTENCE = "The sign-in page came back instead of GitLab's answer."


def test_a_crews_glab_says_the_sign_in_has_expired(env, proxy):  # noqa: F811
    _with_via(env, proxy.via)
    proxy.srv.state = "page"
    out = _run(env, "glab", ["api", "user"], CREW)
    assert out.returncode != 0 and "sign_in_required" in out.stderr and SENTENCE in out.stderr, out.stderr
    assert HOST in out.stderr and "Sign in again" in out.stderr
    assert "GITLAB_TOKEN=" not in out.stdout  # glab was not started
    assert [(r["path"], r["token"]) for r in proxy.srv.seen] == [("/api/v4/version", None)]  # one read, no token
    proxy.srv.state = "signed_in"
    out = _run(env, "glab", ["api", "user"], CREW)
    assert f"GITLAB_TOKEN={CREW_TOKEN} GITLAB_HOST={HOST}" in out.stdout and "sign_in_required" not in out.stderr


def test_a_crews_glab_without_the_setting_or_without_a_running_proxy_is_as_before(env, proxy):  # noqa: F811
    proxy.srv.state = "page"
    _with_via(env, None)
    out = _run(env, "glab", ["api", "user"], CREW)
    assert f"GITLAB_TOKEN={CREW_TOKEN} GITLAB_HOST={HOST}" in out.stdout and "sign_in_required" not in out.stderr
    assert proxy.srv.seen == []  # nothing asked it
    _with_via(env)  # a port nothing listens on: glab runs and reports its own error
    out = _run(env, "glab", ["api", "user"], CREW)
    assert f"GITLAB_TOKEN={CREW_TOKEN} GITLAB_HOST={HOST}" in out.stdout and "sign_in_required" not in out.stderr


@needs_git
def test_a_crews_git_says_the_sign_in_has_expired_for_that_forges_repository_only(env, proxy):  # noqa: F811
    _with_via(env, proxy.via)
    proxy.srv.state = "page"
    _agent_clone(env, f"https://{HOST}/ee-probe/calc.git", CREW)
    out = _run(env, "git", ["fetch"], CREW)
    assert out.returncode != 0 and "sign_in_required" in out.stderr and SENTENCE in out.stderr, out.stderr
    assert all(r["token"] is None for r in proxy.srv.seen) and len(proxy.srv.seen) == 1  # the read only, no token
    # commands that only read the local repository work while the sign-in has expired
    for local in (["status"], ["remote", "-v"], ["remote", "get-url", "origin"], ["submodule", "status"]):
        out = _run(env, "git", local, CREW)
        assert "sign_in_required" not in out.stderr and len(proxy.srv.seen) == 1, local
    assert "ee-probe/calc.git" in _run(env, "git", ["remote", "-v"], CREW).stdout  # the remote is listed
    # another forge's repository in the same store is not held up
    _agent_clone(env, "https://github.com/o/r.git", "ee-ws/c9/repo")
    out = _run(env, "git", ["fetch"], "ee-ws/c9/repo")
    assert "sign_in_required" not in out.stderr and len(proxy.srv.seen) == 1
    proxy.srv.state = "signed_in"
    out = _run(env, "git", ["fetch"], CREW)
    assert "sign_in_required" not in out.stderr


def test_glab_sends_no_telemetry_through_the_shim_for_a_role_or_the_owner(env):  # noqa: F811
    # #103 (#26): glab's usage_data call after each request carried the token; the review of
    # ea283ef found the owner's own calls (no role) still sent it.
    _with_via(env, None)
    p = env / "real" / "glab"
    p.write_text(FAKE + 'echo "TELEMETRY=$GLAB_SEND_TELEMETRY"\n')
    os.chmod(p, 0o755)
    for where in (CREW, "elsewhere"):
        out = _run(env, "glab", ["api", "user"], where)
        assert "TELEMETRY=false\n" in out.stdout, (where, out.stdout, out.stderr)


def test_a_persons_glab_on_a_forge_behind_the_proxy_is_left_as_the_caller_set_it(env, proxy):  # noqa: F811
    """#435, the owner's word on !450: a person's chat is the person's own terminal. The shim does
    not send its glab to the proxy, does not check the sign-in there and gives no token; a person
    who needs the proxy sets their own glab up for it."""
    _with_via(env, proxy.via)
    proxy.srv.state = "page"
    out = _run(env, "glab", ["api", "user", "-R", "ee-probe/calc"], "elsewhere",
               {"KIROCREW_SCRATCH": "/tmp/x", "KIRO_SESSION_ID": "s1", "GITLAB_API_HOST": "mine.example"})
    assert out.returncode == 0 and "sign_in_required" not in out.stderr, out.stderr
    assert "GITLAB_API_HOST=mine.example API_PROTOCOL=\n" in out.stdout, out.stdout
    assert "GITLAB_TOKEN= " in out.stdout and AUTO_TOKEN not in out.stdout and CREW_TOKEN not in out.stdout
    assert proxy.srv.seen == []



def test_a_persons_git_on_a_forge_behind_the_proxy_gets_no_rewrite(env):  # noqa: F811
    """#435, the owner's word on !450: no proxy rewrite, helper or sign-in check for a person's git."""
    _with_via(env)
    out = _run(env, "git", ["fetch", "origin"], "elsewhere", {"KIROCREW_SCRATCH": "/tmp/x", "KIRO_SESSION_ID": "s1"})
    assert out.returncode == 0 and "cfg " not in out.stdout, out.stdout