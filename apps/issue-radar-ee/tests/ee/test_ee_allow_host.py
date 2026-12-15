"""``POST /forges/allow-host`` (repo-connect B4): allow a self-hosted GitLab address
from the setup page.

The route runs on the same aiohttp harness as the other setup routes
(``test_ee_setup_routes``). The core's config is REAL: a ``config.json`` in a
temporary Kiro Crew home, written by the core's own writer and read back by
``KiroCrewConfig.load()``, so "a connect works after the call, without a restart"
is checked against the code that decides it. Only DNS is faked.
"""

from __future__ import annotations

import json
import socket
import time

import pytest

from kirocrew_ee.issue_radar.backend import ee_allow_host, ee_creds, ee_setup_routes, gitlab_client, routes

from .test_ee_setup_routes import run

PUBLIC = "203.0.114.10"  # outside every reserved range (203.0.113.0/24 is documentation space)
NEW = "gitlab.example.com"


@pytest.fixture
def core(tmp_path, monkeypatch):
    """An isolated Kiro Crew home with a real config.json; DNS answers from ``dns``."""
    from kiro_crew.config.loader import config_path

    monkeypatch.setenv("KIROCREW_HOME", str(tmp_path / "kc"))
    path = config_path()
    assert tmp_path in path.parents, f"the test would write the live config: {path}"
    monkeypatch.setattr(ee_creds, "roles_path", lambda: tmp_path / "data" / "roles.json")
    monkeypatch.setattr(routes, "is_app_enabled", lambda _name: True)
    dns: dict[str, list[str]] = {NEW: [PUBLIC]}
    asked: list[str] = []

    def getaddrinfo(name, *_a, **_kw):
        asked.append(name)
        if name not in dns:
            raise socket.gaierror("no such host")
        return [(socket.AF_INET6 if ":" in a else socket.AF_INET, socket.SOCK_STREAM, 6, "", (a, 0)) for a in dns[name]]

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    audits: list[tuple] = []
    monkeypatch.setattr(ee_setup_routes, "_audit", lambda op, outcome, **kw: audits.append((op, outcome, kw)))
    monkeypatch.setattr(ee_allow_host, "_audit", lambda op, outcome, **kw: audits.append((op, outcome, kw)))

    def write(doc):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(doc))

    def stored():
        return json.loads(path.read_text())["dashboard"]["gitlab_hosts"] if path.exists() else None

    class Core:
        pass

    c = Core()
    c.path, c.dns, c.asked, c.audits, c.write, c.stored = path, dns, asked, audits, write, stored
    return c


def allow(host, *, status=200, **kw):
    async def flow(call):
        return await call("POST", "/forges/allow-host", {"host": host}, status=status, **kw)

    return run(flow)


def test_a_new_host_is_allowed_at_once_and_a_connect_to_it_is_accepted(core):
    core.write({"dashboard": {"gitlab_hosts": ["old.example.org"], "verbosity": "less"}, "agent": {"x": 1}})
    forge = {"kind": "gitlab", "host": NEW}
    with pytest.raises(ee_setup_routes.SetupError) as refused:
        ee_setup_routes._forge_host_allowed(forge)
    assert refused.value.code == "forge_unsupported"

    assert allow(NEW) == {"host": NEW, "added": True, "restart_required": False}

    # The same process, no restart: the connect path's own checks take the host now.
    assert ee_setup_routes._forge_host_allowed(forge) == NEW
    assert gitlab_client._resolve_host(NEW) == NEW
    assert routes.provider.parse_repo_url(f"https://{NEW}/platform/billing").host == NEW
    # Existing hosts and every other setting are kept.
    doc = json.loads(core.path.read_text())
    assert doc["dashboard"]["gitlab_hosts"] == ["old.example.org", NEW]
    assert doc["dashboard"]["verbosity"] == "less" and doc["agent"] == {"x": 1}
    # Recorded like the other setup writes, plus one record that names the host.
    assert ("forge_allow_host", "success", {}) in core.audits
    assert ("forge_allow_host", "success", {"resources": NEW}) in core.audits


def test_a_put_forge_on_the_new_host_works_after_the_call(core, tmp_path, monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_creds

    monkeypatch.setattr(ee_creds, "roles_path", lambda: tmp_path / "data" / "roles.json")

    async def flow(call):
        before = await call("PUT", "/forges/acme", {"kind": "gitlab", "host": NEW}, status=400)
        await call("POST", "/forges/allow-host", {"host": NEW})
        after = await call("PUT", "/forges/acme", {"kind": "gitlab", "host": NEW})
        return before, after

    before, after = run(flow)
    assert before["error"] == "forge_unsupported"
    assert after["host"] == NEW


def test_a_host_added_here_only_gets_tokens_entered_for_it(core, tmp_path):
    """The route marks its host before it allows it (``ee_creds.typed_only``); a
    host that was already in the list, as from a terminal, is not marked. What the
    mark does is tested in ``test_ee_token_hosts``."""
    core.write({"dashboard": {"gitlab_hosts": ["old.example.org"]}})
    assert allow("old.example.org")["added"] is False
    record = tmp_path / "data" / ee_creds.HOSTS_FILE
    assert not record.exists()
    assert allow(NEW)["added"] is True
    assert json.loads(record.read_text())["typed_only"] == [NEW]
    with pytest.raises(ee_creds.CredentialError) as refused:
        ee_creds._hold_to_host("ref", "file", "a-secret-nobody-typed-for-it", NEW, tmp_path / "data" / "roles.json")
    assert refused.value.code == "credential_not_for_forge"


def test_a_host_is_not_allowed_when_it_cannot_be_marked(core, tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / ee_creds.HOSTS_FILE).write_text("{ not json")
    assert allow(NEW, status=500)["error"] == "config_unwritable"
    assert core.stored() is None


def test_adding_twice_adds_once(core):
    assert allow(NEW)["added"] is True
    assert allow(NEW) == {"host": NEW, "added": False, "restart_required": False}
    assert core.stored() == [NEW]
    assert core.asked == [NEW]  # the second call resolved nothing


def test_a_host_with_a_port_is_stored_as_typed(core):
    core.dns["gitlab.example.com"] = [PUBLIC]
    assert allow("gitlab.example.com:8443")["added"] is True
    assert core.stored() == ["gitlab.example.com:8443"]
    assert core.asked == ["gitlab.example.com"]  # the name, never the port


def test_gitlab_com_needs_no_entry(core):
    assert allow("gitlab.com")["added"] is False
    assert core.stored() is None and core.asked == []


@pytest.mark.parametrize("host", [
    "GitLab.Example.com",                # uppercase
    "gitlab.example.com.",               # trailing dot
    ".gitlab.example.com", "gitlab..example.com", "-gitlab.example.com", "gitlab-.example.com",
    "gitlab.example.com:0",              # port 0
    "gitlab.example.com:08443",          # leading zero
    "gitlab.example.com:65536", "gitlab.example.com:123456", "gitlab.example.com:", "gitlab.example.com:80:443",
    "gitlab.example.com:443",            # the core would store it as the bare host
    "gitlab.example.com:١٢",             # digits of another script
    "https://gitlab.example.com",        # scheme
    "gitlab.example.com/platform",       # path
    "user@gitlab.example.com", "user:pw@gitlab.example.com",  # credentials
    "gitlab.example.com?x=1", "gitlab.example.com#x", "gitlab.example.com\n", " gitlab.example.com",
    "gitlab.example.com\\@evil.example", "*.example.com", "gitlab_ci.example.com",
    "gitläb.example.com", "例え.example.com",  # IDN typed as Unicode (its xn-- form is accepted)
    "[::1]", "[2001:db8::1]:443", "::1",  # IPv6 literals
    "127.1", "2130706433", "0x7f.0.0.1", "0177.0.0.1", "1.2.3",  # other spellings of an IPv4 address
    "0x7f000001", "gitlab.0x7f",
    "www.gitlab.com",                    # it is gitlab.com; nothing else accepts this spelling
    "a" * 64 + ".example.com",           # a label over 63 characters
    ".".join(["a" * 60] * 5),            # over 255 characters
    "",
])
def test_anything_but_a_lowercase_host_and_port_is_refused(core, host):
    out = allow(host, status=400)
    assert out["error"] == "host_invalid"
    assert core.stored() is None and core.asked == []  # nothing written, nothing looked up


@pytest.mark.parametrize("value", [None, 5, ["gitlab.example.com"], {"host": "x"}])
def test_a_host_that_is_not_text_is_refused(core, value):
    assert allow(value, status=400)["error"] == "host_invalid"
    assert core.stored() is None


@pytest.mark.parametrize("address", [
    "127.0.0.1", "127.8.8.8",            # loopback
    "10.1.2.3", "172.16.0.9", "192.168.1.5",  # private
    "169.254.169.254",                   # link-local (cloud metadata)
    "100.64.0.1",                        # carrier-grade NAT
    "0.0.0.0", "224.0.0.1", "240.0.0.1", "192.0.2.7",  # unspecified, multicast, reserved, documentation
    "::1", "fe80::1", "fe80::1%en0", "fc00::1", "fd12:3456::1", "fec0::1", "ff02::1",
    "192.88.99.1", "2001:20::1",         # special-purpose ranges Python calls global
    "::ffff:10.0.0.1", "::ffff:127.0.0.1",  # IPv4 inside IPv6
    "2002:a00:1::", "64:ff9b::a00:1", "64:ff9b::7f00:1", "64:ff9b:1::a00:1",
])
def test_a_name_that_resolves_to_a_non_public_address_is_refused(core, address):
    core.dns["inner.example.com"] = [address]
    assert allow("inner.example.com", status=400)["error"] == "host_not_public"
    assert core.stored() is None
    # Recorded with the host that was asked for, not only with the code.
    assert ("forge_allow_host", "denied", {"error": "host_not_public", "resources": "inner.example.com"}) in core.audits


def test_the_list_stops_growing_at_its_cap(core):
    full = [f"g{n}.example.org" for n in range(ee_allow_host.MAX_HOSTS)]
    core.write({"dashboard": {"gitlab_hosts": full}})
    assert allow(NEW, status=409)["error"] == "too_many_hosts"
    assert core.stored() == full


def test_one_private_address_among_public_ones_is_enough_to_refuse(core):
    core.dns["mixed.example.com"] = [PUBLIC, "2606:4700::1111", "10.0.0.7"]
    assert allow("mixed.example.com", status=400)["error"] == "host_not_public"
    assert core.stored() is None


@pytest.mark.parametrize("host", ["127.0.0.1", "10.0.0.5:8443", "192.168.1.1", "169.254.169.254", "localhost"])
def test_a_private_address_or_localhost_typed_as_the_host_is_refused(core, host):
    name = host.partition(":")[0]
    core.dns[name] = ["127.0.0.1"] if name == "localhost" else [name]
    assert allow(host, status=400)["error"] == "host_not_public"
    assert core.stored() is None


def test_public_addresses_are_accepted_as_ipv4_ipv6_and_punycode(core):
    core.dns.update({"8.8.8.8": ["8.8.8.8"], "v6.example.com": ["2606:4700::1111", PUBLIC],
                     "xn--gitlb-jra.example.com": [PUBLIC]})
    for host in ("8.8.8.8", "v6.example.com", "xn--gitlb-jra.example.com"):
        assert allow(host)["added"] is True
    assert core.stored() == ["8.8.8.8", "v6.example.com", "xn--gitlb-jra.example.com"]


def test_a_name_that_does_not_resolve_is_refused(core):
    assert allow("nowhere.example.com", status=400)["error"] == "host_unresolved"
    assert core.stored() is None


def test_a_lookup_that_hangs_is_refused_in_bounded_time(core, monkeypatch):
    monkeypatch.setattr(ee_allow_host, "DNS_TIMEOUT_SECS", 0.2)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_a, **_kw: time.sleep(1.5) or [])
    started = time.monotonic()
    assert allow("slow.example.com", status=400)["error"] == "host_unresolved"
    assert time.monotonic() - started < 1.2


def test_a_private_host_that_is_already_in_the_list_stays_allowed(core):
    core.write({"dashboard": {"gitlab_hosts": ["gitlab.corp.example"]}})
    core.dns["gitlab.corp.example"] = ["10.0.0.5"]
    assert allow("gitlab.corp.example") == {"host": "gitlab.corp.example", "added": False, "restart_required": False}
    assert core.stored() == ["gitlab.corp.example"] and core.asked == []


@pytest.mark.parametrize("listed", [NEW, "GitLab.Example.com", "gitlab.example.com."])
def test_a_host_of_another_host_list_is_refused(core, listed):
    core.write({"dashboard": {"github_hosts": [listed], "gitlab_hosts": []}})
    assert allow(NEW, status=409)["error"] == "host_in_use"
    assert core.stored() == []
    assert ("forge_allow_host", "denied", {"error": "host_in_use"}) in core.audits  # a refusal is recorded too


def test_the_audit_record_carries_the_host_to_the_security_log(monkeypatch):
    rows: list[dict] = []
    import kiro_crew.sel as sel_module

    monkeypatch.setattr(sel_module, "sel", lambda: type("S", (), {"log_api_access": lambda self, **kw: rows.append(kw)})())
    ee_setup_routes._audit("forge_allow_host", "success", resources=NEW)
    assert rows == [{"caller": "app:issue-radar-ee", "operation": "issue_radar_ee.setup.forge_allow_host",
                     "outcome": "success", "source": "dashboard", "error": "", "resources": NEW}]


def test_a_list_that_is_not_a_list_is_left_alone(core):
    core.write({"dashboard": {"gitlab_hosts": "old.example.org"}})
    assert allow(NEW, status=409)["error"] == "config_unwritable"
    assert core.stored() == "old.example.org"


def test_a_corrupt_config_is_not_overwritten(core):
    core.path.parent.mkdir(parents=True, exist_ok=True)
    core.path.write_text("{ not json")
    out = allow(NEW, status=500)
    assert out["error"] == "config_unwritable" and str(core.path.parent) not in out["message"]
    assert core.path.read_text() == "{ not json"


def test_an_override_in_config_local_json_is_reported_not_hidden(core):
    core.write({"dashboard": {"gitlab_hosts": []}})
    (core.path.parent / "config.local.json").write_text(json.dumps({"dashboard": {"gitlab_hosts": ["pinned.example.org"]}}))
    assert allow(NEW, status=409)["error"] == "host_not_applied"
    assert NEW not in gitlab_client.allowed_hosts()
    assert ("forge_allow_host", "success", {"resources": NEW}) not in core.audits
    # The entry stays in config.json, so the security log names the host that was written.
    assert ("forge_allow_host", "error", {"error": "host_not_applied", "resources": NEW}) in core.audits
    assert NEW in json.loads(core.path.read_text())["dashboard"]["gitlab_hosts"]


@pytest.mark.parametrize("caller", ["crew", "app", "allowlisted-channel-user"])
def test_only_the_owner_may_allow_a_host(core, caller):
    out = allow(NEW, status=403, caller=caller)
    assert "owner_only" in (out.get("code"), out.get("error"))
    assert core.stored() is None and core.asked == []


def test_the_call_needs_a_json_content_type(core):
    assert allow(NEW, status=415, content_type="text/plain")["error"] == "json_required"
    assert allow(NEW, status=415, content_type="application/x-www-form-urlencoded")["error"] == "json_required"
    assert core.stored() is None


def test_the_route_is_not_an_agent_route_and_never_calls_the_host(core, monkeypatch):
    def no_network(*_a, **_kw):
        raise AssertionError("allow-host must not call the host")

    monkeypatch.setattr(ee_setup_routes, "_http_get", no_network)
    monkeypatch.setattr(gitlab_client, "_glab_api", no_network)
    monkeypatch.setattr(socket, "create_connection", no_network)
    assert allow(NEW)["added"] is True
    assert ("POST", "/forges/allow-host") in {(m, p) for m, p, *_ in ee_setup_routes.ROUTES}
