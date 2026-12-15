"""EE tests: the gateway exports IR_EE_HOME (and IR_EE_HOME_FOR) to its crews and
shells (T19). A test run started from such a shell must not write into that live
gateway's EE home, and a test that pins a home must not leak it into the next."""

import pytest


def pytest_collection_modifyitems(items):
    """Put the expected-failure marks on the ``tests/core-coupled`` tests that are
    expected to fail for this app on this core (``core_coupled_expected.py``).
    Strict: a marked test that passes fails the run."""
    from . import core_coupled_expected

    for item in items:
        reason = core_coupled_expected.reason_for(item.nodeid)
        if reason:
            item.add_marker(pytest.mark.xfail(reason=reason, strict=True))


@pytest.fixture(autouse=True)
def _no_inherited_ee_home(monkeypatch):
    for name in ("IR_EE_HOME", "IR_EE_HOME_FOR"):
        monkeypatch.setenv(name, "")  # recorded: restored after the test, whatever it set
        monkeypatch.delenv(name)


@pytest.fixture(autouse=True)
def _no_shim_start_problem(monkeypatch):
    """A test whose shim install fails (on purpose) sets ``ee_shim._start_problem``,
    which stops every bound repository; the next test starts clean."""
    from kirocrew_ee.issue_radar.backend import ee_shim

    monkeypatch.setattr(ee_shim, "_start_problem", None)


@pytest.fixture(autouse=True)
def _no_glab_start_check(monkeypatch):
    """The start check of the glab (#383) runs on its own thread at every shim startup; a test
    that wants it calls ``ee_glab_probe.check_at_start`` itself."""
    from kirocrew_ee.issue_radar.backend import ee_glab_probe

    monkeypatch.setenv("IR_EE_NO_START_CHECK", "1")
    monkeypatch.setattr(ee_glab_probe, "_start_notes", {})


@pytest.fixture(autouse=True)
def _no_crew_inbox_left_running(monkeypatch):
    """A test that runs the app's on_startup on a core without agent routes starts
    the ee-crew inbox loop (T20); the next test starts without it."""
    from kirocrew_ee.issue_radar.backend import ee_crew_inbox

    monkeypatch.setattr(ee_crew_inbox, "_task", None)
    monkeypatch.setattr(ee_crew_inbox, "_crews", True)  # start(crews=False) sets it (INV-012)


# ------------------------------------------------------- no test reaches a code host
#
# A test must never read from or write to a real code host. Each test fakes the
# answers it needs; these guards make the rest fail instead of going out, for
# every backend test of the run (this file is staged next to all of them),
# without opting in. Several layers, because none alone is enough:
#
# 1. The network, inside the test process, from the moment this file is imported
#    (so also at collection, in setUpClass and in a thread that outlives its
#    test): a connection, a datagram or a name lookup that is not loopback is
#    refused. No proxy is used: with one, a request for another host would leave
#    through a loopback address; the proxy settings are emptied and a tunnel
#    through a proxy is refused.
# 2. The forge CLIs. A child process is not stopped by anything inside Python,
#    so: the resolvers of gh, glab and az raise; a stub of each that only fails
#    is first on PATH; and starting a program named gh, glab or az from this
#    process is refused unless it is a stub or a stand-in a test made in its own
#    temporary folder.
# 3. git: held to local repositories (GIT_ALLOW_PROTOCOL=file, also for the git
#    the app starts with an environment of its own).
# 4. The app's own HTTP helpers (`ee_creds.open_no_redirect`, `_http_post`)
#    raise until a test installs its fake.
#
# A refusal raises RealForgeCall. Code under test may catch it like any other
# error, so each refusal is also recorded, and a test in which one happened
# FAILS at its end: a missing fake never passes quietly. A test that provokes a
# refusal on purpose asks for the fixture `refusals`.
#
# A test that needs the real function behind a guard (an HTTP helper tested
# against a server on this computer) asks for it by fixture: `real_http_seams`,
# `real_forge_cli_resolvers`. The resolver tests in files that come from
# upstream are named in `_RESOLVER_TESTS`. Every other layer stays on for them.
#
# Not covered: what a child process does on its own (a script that opens a
# socket). The stubs on PATH and git's limit are what reach into a child.

import http.client
import ipaddress
import os
import socket
import stat
import subprocess
import tempfile
import urllib.request

STUB_EXIT = 97
FORGE_CLIS = ("gh", "glab", "az")
_STUB = f"""#!/bin/sh
echo "test stub: a test must not run the real `basename "$0"`" >&2
exit {STUB_EXIT}
"""
#: Every refusal since the current test began (see the block comment).
REFUSALS: list[str] = []


class RealForgeCall(AssertionError):
    """A test tried to reach a real code host (or any host that is not this computer)."""


def _refuse(what: str):
    REFUSALS.append(what)
    return RealForgeCall(what)


def _is_loopback(host) -> bool:
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    if not isinstance(host, str):
        return False
    if host in ("localhost", "localhost.", ""):
        return True
    try:
        return ipaddress.ip_address(host.split("%", 1)[0]).is_loopback
    except ValueError:
        return False


def _check_address(sock, address) -> None:
    if sock.family in (socket.AF_INET, socket.AF_INET6) and not (
            isinstance(address, tuple) and address and _is_loopback(address[0])):
        raise _refuse(f"a test tried to reach {address!r}: only this computer is allowed")


_REAL_SOCKET = {name: getattr(socket.socket, name) for name in ("connect", "connect_ex", "sendto")}
_REAL_LOOKUP = {name: getattr(socket, name) for name in ("getaddrinfo", "gethostbyname", "gethostbyname_ex", "getnameinfo")}


def _guarded_connect(self, address):
    _check_address(self, address)
    return _REAL_SOCKET["connect"](self, address)


def _guarded_connect_ex(self, address):
    _check_address(self, address)
    return _REAL_SOCKET["connect_ex"](self, address)


def _guarded_sendto(self, data, *args):
    _check_address(self, args[-1] if args else None)
    return _REAL_SOCKET["sendto"](self, data, *args)


def _lookup_guard(name):
    def guarded(host, *args, **kwargs):
        subject = host[0] if name == "getnameinfo" and isinstance(host, tuple) and host else host
        if subject is not None and not _is_loopback(subject):
            raise _refuse(f"a test tried to look up {subject!r}: only this computer is allowed")
        return _REAL_LOOKUP[name](host, *args, **kwargs)

    guarded.__name__ = f"_guarded_{name}"
    return guarded


_GUARDED_LOOKUP = {name: _lookup_guard(name) for name in _REAL_LOOKUP}


def _no_tunnel(self, *_args, **_kwargs):
    raise _refuse("a test tried to send a request through a proxy")


# Layer 1 is installed here, at import, for the life of the test process.
socket.socket.connect = _guarded_connect
socket.socket.connect_ex = _guarded_connect_ex
socket.socket.sendto = _guarded_sendto
for _name, _fn in _GUARDED_LOOKUP.items():
    setattr(socket, _name, _fn)
http.client.HTTPConnection.set_tunnel = _no_tunnel
_PROXY_VARS = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "FTP_PROXY", "http_proxy", "https_proxy", "all_proxy", "ftp_proxy")
for _name in _PROXY_VARS:
    os.environ.pop(_name, None)
urllib.request.getproxies = lambda: {}  # also the system's proxy settings (macOS, Windows)
urllib.request.install_opener(urllib.request.build_opener(urllib.request.ProxyHandler({})))


def _no_real_cli(*_args, **_kwargs):
    raise _refuse("a test tried to find the real gh, glab or az: give the test a fake of the call it makes")


def _no_real_http(*_args, **_kwargs):
    raise _refuse("a test tried to send an HTTP request to a code host: give the test a fake of the answer")


_REAL_POPEN_INIT = subprocess.Popen.__init__
_REAL_EXEC = {name: getattr(os, name) for name in ("execv", "execve", "execvp", "execvpe")}
_ALLOWED_CLI_ROOTS: list[str] = [os.path.realpath(tempfile.gettempdir())]


def _check_program(program, env=None) -> None:
    """Refuse to start gh, glab or az unless the file started is a stub or a
    stand-in under a temporary folder of the tests."""
    try:
        name = os.fspath(program)
        name = name.decode("utf-8", "replace") if isinstance(name, bytes) else name
    except TypeError:
        return
    if os.path.basename(name) not in FORGE_CLIS:
        return
    path = name
    if os.sep not in name:
        import shutil

        path = shutil.which(name, path=(env or os.environ).get("PATH"))
        if path is None:
            return  # no such program on that PATH: nothing would start
    where = os.path.dirname(os.path.abspath(path))
    if not any(os.path.realpath(where) == root or os.path.realpath(where).startswith(root + os.sep)
               for root in _ALLOWED_CLI_ROOTS):
        raise _refuse(f"a test tried to run {path}: give the test a fake of the call it makes")


def _guarded_popen_init(self, args, *rest, **kwargs):
    # Positional order after args: bufsize, executable, stdin, stdout, stderr, preexec_fn, close_fds, shell.
    shell = kwargs.get("shell") or (len(rest) > 7 and rest[7])
    if not shell:  # a shell finds the program itself: there the stub on PATH is the guard
        executable = kwargs.get("executable") or (rest[1] if len(rest) > 1 else None)
        program = executable or (args if isinstance(args, (str, bytes, os.PathLike)) else (list(args) or [""])[0])
        _check_program(program, kwargs.get("env"))
    return _REAL_POPEN_INIT(self, args, *rest, **kwargs)


def _exec_guard(name):
    def guarded(file, *args):
        _check_program(file, args[-1] if name in ("execve", "execvpe") and args and isinstance(args[-1], dict) else None)
        return _REAL_EXEC[name](file, *args)

    guarded.__name__ = f"_guarded_{name}"
    return guarded


subprocess.Popen.__init__ = _guarded_popen_init
for _name in _REAL_EXEC:
    setattr(os, _name, _exec_guard(_name))


@pytest.fixture(scope="session")
def forge_cli_stubs(tmp_path_factory):
    """A folder with `gh`, `glab` and `az` that only fail (exit 97)."""
    d = tmp_path_factory.mktemp("forge-cli-stubs")
    for name in FORGE_CLIS:
        p = d / name
        p.write_text(_STUB)
        p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    for root in (str(tmp_path_factory.getbasetemp()), str(d)):
        if os.path.realpath(root) not in _ALLOWED_CLI_ROOTS:
            _ALLOWED_CLI_ROOTS.append(os.path.realpath(root))
    return d


def _resolvers():
    from kirocrew_ee.issue_radar.backend import azure_client_cli, github_transport, gitlab_client

    return ((github_transport, "resolve_binary"), (gitlab_client, "_glab_bin"), (azure_client_cli, "_az_bin"))


def _http_seams():
    from kirocrew_ee.issue_radar.backend import ee_creds

    return ((ee_creds, "open_no_redirect"), (ee_creds, "_http_post"))


_REAL = {}
#: Tests of the CLI resolvers themselves, in files that come from upstream (and
#: are replaced on the next sync, so they are named here, not marked in the file).
#: Each sets its own stand-in for the binary; none runs a real CLI.
_RESOLVER_TESTS = (
    "test_issue_radar_gh_bin.py::test_gh_bin_",
    "test_gitlab_client_coverage.py::test_glab_bin_",
    "test_gitlab_client_coverage.py::test_get_current_login_surfaces_a_host_setup_failure",
    "azure_transport.py::TestAzBinResolution::",
    "test_issue_radar_glab_invoked_name.py::test_issue_radar_glab",
    "test_issue_radar_recent_repos.py::TestGhSetupClassification::test_rejected_override_binary_is_a_setup_error",
)


@pytest.fixture(autouse=True)
def _no_real_code_host(request, monkeypatch, forge_cli_stubs):
    """Every test: see the block comment above."""
    from kirocrew_ee.issue_radar.backend import ee_creds, ee_steps

    for module, name in (*_resolvers(), *_http_seams()):
        _REAL.setdefault((module.__name__, name), getattr(module, name))
    if not any(part in request.node.nodeid for part in _RESOLVER_TESTS):
        for module, name in _resolvers():
            monkeypatch.setattr(module, name, _no_real_cli)
    for name in ("KIROCREW_ISSUE_RADAR_GH", "KIROCREW_ISSUE_RADAR_GLAB", "KIROCREW_ISSUE_RADAR_AZ", "KIROCREW_GH_BIN",
                 *_PROXY_VARS):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("PATH", str(forge_cli_stubs) + os.pathsep + os.environ.get("PATH", ""))
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")
    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")
    monkeypatch.setattr(ee_steps, "GIT_PROTOCOLS", "file")  # the git the app starts with its own environment
    for module, name in _http_seams():
        monkeypatch.setattr(module, name, _no_real_http)
    # The opener behind the real helper was built at import, with whatever proxy
    # was set then: one that uses none, for a test that asks for the real helper.
    monkeypatch.setattr(ee_creds, "_NO_REDIRECT_OPENER",
                        urllib.request.build_opener(urllib.request.ProxyHandler({}), ee_creds._NoRedirect))
    REFUSALS.clear()
    yield
    refused, REFUSALS[:] = list(REFUSALS), []
    if refused and "refusals" not in request.fixturenames:
        pytest.fail("this test tried to leave this computer, and the code under test went on:\n  " + "\n  ".join(refused[:5]))


@pytest.fixture
def refusals(_no_real_code_host):
    """For a test that provokes a refusal on purpose: the list of them, and no
    failure at the end of the test because of them."""
    return REFUSALS


@pytest.fixture
def real_forge_cli_resolvers(monkeypatch, _no_real_code_host):
    """The real resolvers of gh, glab and az, for a test of the resolvers
    themselves. The network guard stays on, and so does the refusal to start a
    gh, glab or az that is not a stub or a stand-in of the test."""
    for module, name in _resolvers():
        monkeypatch.setattr(module, name, _REAL[(module.__name__, name)])


@pytest.fixture
def real_http_seams(monkeypatch, _no_real_code_host):
    """The app's real HTTP helpers, for a test that serves them from this
    computer. A connection to any other host is still refused."""
    for module, name in _http_seams():
        monkeypatch.setattr(module, name, _REAL[(module.__name__, name)])


@pytest.fixture(autouse=True)
def _old_sweep_reads_no_default_branch(monkeypatch):
    """#708: the old sweep reads the default branch of each repository it merges (a checkout),
    and merges nothing while it cannot tell whether the factory is there. A test of the sweep
    itself fakes no such checkout, so the read answers "no factory" here; a test of the read
    asks for ``real_factory_waits``."""
    from kirocrew_ee.issue_radar.backend import ee_merger

    _REAL.setdefault(("factory_waits", ""), ee_merger.factory_waits)
    monkeypatch.setattr(ee_merger, "factory_waits", lambda _binding: None)


@pytest.fixture
def real_factory_waits(monkeypatch, _old_sweep_reads_no_default_branch):
    """The old sweep's real read of the default branch (#708)."""
    from kirocrew_ee.issue_radar.backend import ee_merger

    monkeypatch.setattr(ee_merger, "factory_waits", _REAL[("factory_waits", "")])
