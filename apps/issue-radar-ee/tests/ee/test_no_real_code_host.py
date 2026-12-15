"""The guards of ``conftest.py`` are on for every test: no real forge CLI, no
connection, datagram or lookup that leaves this computer, no proxy, no HTTP
request of the app without a fake; and a test in which a guard had to refuse
something fails.

This file names no real host. Each test first checks that the guard is the
function in place and only then calls it, with a documentation address that
routes nowhere (192.0.2.1 and 2001:db8::1, RFC 5737 and 3849) or a name under
``.invalid`` (RFC 2606). So even with a guard off, nothing here reaches a code host.
"""

from __future__ import annotations

import http.client
import os
import shutil
import socket
import subprocess
import urllib.request

import pytest

from kirocrew_ee.issue_radar.backend import azure_client_cli, ee_creds, ee_steps, github_client, github_transport, gitlab_client

from . import conftest as guard
from .conftest import FORGE_CLIS, STUB_EXIT, RealForgeCall

NOWHERE = "192.0.2.1"
NO_SUCH_HOST = "code-host.invalid"


def test_the_guards_are_the_functions_in_place():
    assert socket.socket.connect is guard._guarded_connect and socket.socket.connect_ex is guard._guarded_connect_ex
    assert socket.socket.sendto is guard._guarded_sendto
    for name, fn in guard._GUARDED_LOOKUP.items():
        assert getattr(socket, name) is fn, name
    assert http.client.HTTPConnection.set_tunnel is guard._no_tunnel
    # (The core's own test guard wraps Popen per test, around this one: the spawn guard is proven by what it refuses.)
    assert github_transport.resolve_binary is guard._no_real_cli and gitlab_client._glab_bin is guard._no_real_cli
    assert azure_client_cli._az_bin is guard._no_real_cli
    assert ee_creds.open_no_redirect is guard._no_real_http and ee_creds._http_post is guard._no_real_http


@pytest.mark.parametrize("cli", FORGE_CLIS)
def test_the_forge_cli_on_the_test_path_is_the_stub(cli, forge_cli_stubs):
    assert shutil.which(cli) == str(forge_cli_stubs / cli)
    out = subprocess.run([cli, "--version"], capture_output=True, text=True, timeout=30, check=False)
    assert out.returncode == STUB_EXIT and "test stub" in out.stderr
    # ... and for a child of a child (a shell), which is how a script would find it.
    out = subprocess.run(["/bin/sh", "-c", f"{cli} --version"], capture_output=True, text=True, timeout=30, check=False)
    assert out.returncode == STUB_EXIT


@pytest.mark.parametrize("cli", FORGE_CLIS)
def test_a_forge_cli_outside_the_tests_folders_is_not_started(cli, refusals, tmp_path, monkeypatch):
    """By its path, by a PATH of the caller's own, or as `executable`: a program
    named gh, glab or az that is no stub and no stand-in of a test does not start."""
    for call in (lambda: subprocess.run([f"/usr/local/bin/{cli}", "--version"], check=False),
                 lambda: subprocess.Popen(["anything"], executable=f"/opt/homebrew/bin/{cli}"),
                 lambda: os.execv(f"/usr/bin/{cli}", [cli])):
        with pytest.raises(RealForgeCall):
            call()
    assert len(refusals) == 3
    # A stand-in a test makes for itself is fine ...
    mine = tmp_path / cli
    mine.write_text("#!/bin/sh\necho stand-in\n")
    mine.chmod(0o755)
    assert subprocess.run([str(mine)], capture_output=True, text=True, check=False).stdout == "stand-in\n"
    # ... and the same file found through a PATH of the caller's own is refused
    # when its folder is not one of the tests' (shown by taking the folders away).
    monkeypatch.setattr(guard, "_ALLOWED_CLI_ROOTS", [])
    with pytest.raises(RealForgeCall):
        subprocess.run([cli, "--version"], env={"PATH": str(tmp_path)}, check=False)
    assert len(refusals) == 4


def test_the_cli_resolvers_raise(refusals):
    for resolve in (github_transport.resolve_binary, github_client._gh_bin, gitlab_client._glab_bin,
                    azure_client_cli._az_bin):
        with pytest.raises(RealForgeCall):
            resolve()
    for name in ("KIROCREW_ISSUE_RADAR_GH", "KIROCREW_ISSUE_RADAR_GLAB", "KIROCREW_GH_BIN"):
        assert name not in os.environ


def test_git_is_held_to_local_repositories(tmp_path):
    assert os.environ["GIT_ALLOW_PROTOCOL"] == "file" and ee_steps.GIT_PROTOCOLS == "file"
    for url in (f"https://{NOWHERE}/acme/factorycrew.git", f"ssh://git@{NOWHERE}/acme/factorycrew.git"):
        out = subprocess.run(["git", "ls-remote", url], capture_output=True, text=True, timeout=60, check=False, cwd=tmp_path)
        assert out.returncode != 0 and "not allowed" in out.stderr, url  # refused by git itself, before any connection


def test_a_connection_or_a_datagram_that_leaves_this_computer_is_refused(refusals):
    assert socket.socket.connect is guard._guarded_connect
    for family, address in ((socket.AF_INET, (NOWHERE, 443)), (socket.AF_INET6, ("2001:db8::1", 443, 0, 0))):
        with socket.socket(family, socket.SOCK_STREAM) as s:
            s.settimeout(0.2)
            with pytest.raises(RealForgeCall):
                s.connect(address)
            with pytest.raises(RealForgeCall):
                s.connect_ex(address)
        with socket.socket(family, socket.SOCK_DGRAM) as s:
            with pytest.raises(RealForgeCall):
                s.sendto(b"x", address)
    with pytest.raises(RealForgeCall):
        socket.create_connection((NOWHERE, 443), timeout=0.2)
    assert len(refusals) == 7


def test_a_name_that_is_not_this_computer_is_not_looked_up(refusals):
    assert all(getattr(socket, name) is fn for name, fn in guard._GUARDED_LOOKUP.items())  # first: no lookup with a guard off
    for lookup in (lambda: socket.getaddrinfo(NO_SUCH_HOST, 443), lambda: socket.gethostbyname(NO_SUCH_HOST),
                   lambda: socket.gethostbyname_ex(NO_SUCH_HOST), lambda: socket.getnameinfo((NOWHERE, 443), 0)):
        with pytest.raises(RealForgeCall):
            lookup()
    assert socket.getaddrinfo("localhost", 80) and socket.getaddrinfo("127.0.0.1", 80)
    assert socket.gethostbyname("127.0.0.1") == "127.0.0.1"


def test_this_computer_is_still_reachable():
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        with socket.create_connection(server.getsockname(), timeout=5) as client:
            assert client.getpeername()[0] == "127.0.0.1"


def test_no_proxy_is_used_and_a_tunnel_is_refused(refusals, monkeypatch, real_http_seams):
    """With a proxy, a request for another host would leave through a loopback
    address. No proxy is known to urllib or to the app's own opener, one set in
    the environment by a test is not picked up by them, and a tunnel is refused."""
    assert urllib.request.getproxies() == {}
    assert not [name for name in guard._PROXY_VARS if name in os.environ]
    with socket.socket() as proxy:  # a "proxy" on this computer that must never hear from us
        proxy.bind(("127.0.0.1", 0))
        proxy.listen(1)
        proxy.settimeout(0.5)
        monkeypatch.setenv("HTTPS_PROXY", f"http://127.0.0.1:{proxy.getsockname()[1]}")
        monkeypatch.setenv("https_proxy", f"http://127.0.0.1:{proxy.getsockname()[1]}")
        assert http.client.HTTPConnection.set_tunnel is guard._no_tunnel and socket.getaddrinfo is guard._GUARDED_LOOKUP["getaddrinfo"]
        for send in (lambda: urllib.request.urlopen(f"https://{NO_SUCH_HOST}/x", timeout=1),  # noqa: S310
                     lambda: ee_creds.open_no_redirect(urllib.request.Request(f"https://{NO_SUCH_HOST}/x"), timeout=1)):
            with pytest.raises(Exception) as exc:  # noqa: PT011 - urllib may wrap the refusal
                send()
            assert "only this computer is allowed" in str(exc.value)
        with pytest.raises(TimeoutError):
            proxy.accept()  # nothing came
    with pytest.raises(RealForgeCall):
        http.client.HTTPSConnection("127.0.0.1", 9).set_tunnel(NO_SUCH_HOST, 443)


def test_the_apps_http_seams_raise_without_a_fake(refusals):
    assert ee_creds.open_no_redirect is guard._no_real_http and ee_creds._http_post is guard._no_real_http
    with pytest.raises(RealForgeCall):
        ee_creds.open_no_redirect(urllib.request.Request(f"https://{NO_SUCH_HOST}/user"), timeout=1)
    with pytest.raises(RealForgeCall):
        ee_creds._http_post(f"https://{NO_SUCH_HOST}/app/installations/1/access_tokens", {})


def test_a_client_call_without_a_fake_starts_no_process(refusals, monkeypatch):
    started = []
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: started.append(a))
    with pytest.raises(Exception):  # noqa: B017, PT011 - the client may wrap the refusal
        github_client.verify_repo_access("acme", "factorycrew")
    assert started == [] and refusals


def test_the_teardown_fails_a_test_that_left_a_refusal(request):
    """Run the autouse fixture's own generator by hand around a body that
    swallows a refusal: its second half must fail."""
    import _pytest.outcomes

    class Node:
        nodeid = "test_x.py::test_y"

    class Request:
        node = Node()
        fixturenames = ()

    mp = pytest.MonkeyPatch()
    try:
        gen = guard._no_real_code_host.__wrapped__(Request(), mp, request.getfixturevalue("forge_cli_stubs"))
        next(gen)
        try:
            socket.getaddrinfo(NO_SUCH_HOST, 443)
        except Exception:  # noqa: BLE001 - what code under test does with it
            pass
        with pytest.raises(_pytest.outcomes.Failed, match="tried to leave this computer"):
            next(gen)
    finally:
        mp.undo()
        guard.REFUSALS.clear()


def test_the_real_functions_can_be_asked_for_and_the_other_guards_stay(real_forge_cli_resolvers, real_http_seams,
                                                                        forge_cli_stubs, refusals):
    assert github_transport.resolve_binary.__name__ == "resolve_binary"
    assert ee_creds.open_no_redirect.__name__ == "open_no_redirect"
    assert shutil.which("gh") == str(forge_cli_stubs / "gh") and socket.socket.connect is guard._guarded_connect
    with pytest.raises(Exception) as exc:  # noqa: PT011
        ee_creds.open_no_redirect(urllib.request.Request(f"https://{NO_SUCH_HOST}/user"), timeout=1)
    assert "only this computer is allowed" in str(exc.value)
