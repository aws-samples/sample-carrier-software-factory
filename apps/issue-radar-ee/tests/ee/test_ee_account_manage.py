"""Renewing an account from the Accounts page: ``POST /accounts/{ref}/renew``
(``ee_account_manage``).

The gateway, its auth and the fake GitLab are those of
``test_ee_account_create``; every answer passes through ``call``, which fails
the test when a secret appears in it. Nothing here was tried on a real GitLab.
"""

from __future__ import annotations

import json
import logging
import re
import unittest.mock
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from aiohttp import web

from kirocrew_ee.issue_radar.backend import (
    ee_account_manage,
    ee_account_record,
    ee_creds,
    ee_forge_write,
    ee_setup_routes,
    gitlab_client,
    identity,
)

from . import test_ee_setup_routes as base
from .test_ee_account_create import (  # noqa: F401 - forge is a fixture
    ECHO,
    MADE,
    OP,
    PROJECT,
    _clean,
    _connected,
    _crew,
    _files,
    _roles,
    forge,
)
from .test_ee_connect import _leaks, _vault, cgw  # noqa: F401 - cgw is a fixture
from .test_ee_setup_routes import HOST, gw, run  # noqa: F401 - gw is a fixture


def _renew(forge, ref="stand-automation", *, made=("automation",), status=200, before=None, caller="owner",  # noqa: ARG001
           content_type="application/json"):
    """Create the accounts *made* for stand-calc, run *before(call)*, then renew *ref*."""
    async def flow(call):
        await _connected(call)
        for what in made:
            body = {"binding": "stand-calc", "role": what} if isinstance(what, str) else {"binding": "stand-calc", **what}
            await call("POST", "/accounts/create", body)
        if before:
            await before(call)
        return await call("POST", f"/accounts/{ref}/renew", {}, status=status, caller=caller, content_type=content_type)

    return run(flow)


def test_a_renewed_account_has_a_new_token_stored_before_the_old_one_is_revoked(forge, caplog):
    caplog.set_level(logging.DEBUG)
    stored_at_revoke = []
    real = forge.send

    def send(req):
        if req.get_method() == "DELETE":  # what is stored at the moment the old token is revoked
            stored_at_revoke.append(_files().get("stand-automation"))
        return real(req)

    with unittest.mock.patch.object(ee_forge_write, "_send", send):
        out = _renew(forge)
    assert out == {"ref": "stand-automation", "expires_at": "2027-11-08", "login": "group_7_bot_0002",
                   "old_revoked": True, "recorded": True}
    # The same account: name, access level and scopes of the role table, in the same group.
    assert forge.creates[1] == ("groups/7/access_tokens", {"name": "ee-automation", "scopes": ["api"],
                                                           "access_level": 30, "expires_at": "2027-11-08"})
    assert stored_at_revoke == [MADE[1]]  # the new one was in place first
    assert forge.tokens[MADE[0]]["revoked"] is True and forge.tokens[MADE[1]]["revoked"] is False
    assert _files()["stand-automation"] == MADE[1] and ee_creds.held(MADE[1]) == HOST
    roles = _roles(forge)
    assert roles["forges"]["stand"]["roles"]["automation"] == "stand-automation"  # the reference did not change
    entry = ee_account_record.get("stand-automation")
    assert (entry["created_by"], entry["token_id"]) == ("app", 102)
    assert entry["check"]["ok"] is True and entry["check"]["expires_at"] == "2027-11-08"
    assert ("account_renew", "success", {}) in forge.audit
    _clean(forge, caplog)


def test_a_renewed_merger_stays_in_the_vault(forge, caplog):
    caplog.set_level(logging.DEBUG)
    out = _renew(forge, "stand-merger", made=("merger",))
    assert out["old_revoked"] is True and out["login"] == "group_7_bot_0002"
    assert _roles(forge)["credentials"]["stand-merger"] == {"kind": "crew-vault", "name": "IR_EE_STAND_MERGER"}
    assert _vault(forge.gw) == {"IR_EE_STAND_MERGER": MADE[1]}
    assert not [name for name, text in _files().items() if text in MADE]  # in no file a crew could read
    with identity.acting_as(identity.MERGER, "stand-calc"):
        assert gitlab_client._glab_env(HOST)["GITLAB_TOKEN"] == MADE[1]
    _clean(forge, caplog)


def test_a_renewed_crew_account_keeps_the_crews_name_and_project(forge):
    cid = _crew("Epsilon Team")
    out = _renew(forge, "stand-calc-crew-epsilon-team", made=({"crew": cid},))
    assert out["login"] == "project_42_bot_0002" and out["old_revoked"] is True
    assert forge.creates[1] == ("projects/42/access_tokens", {
        "name": "ee-crew-epsilon-team", "scopes": ["api", "write_repository"], "access_level": 30,
        "expires_at": "2027-11-08"})
    assert _roles(forge)["bindings"]["stand-calc"]["crews"] == {cid: "stand-calc-crew-epsilon-team"}


@pytest.mark.parametrize(("refusal", "status", "code", "extra"), [
    ((403, b'{"message": "403 Forbidden - not allowed"}'), 409, "account_create_refused", {"reason": "unknown"}),
    ((403, b'{"error": "insufficient_scope"}'), 409, "account_create_refused", {"reason": "token_scope"}),
    ((401, b'{"message": "401 Unauthorized glpat-echo-8888"}'), 400, "credential_rejected", {}),
    ((502, b"<html>glpat-echo-8888</html>"), 502, "forge_error", {"made": "unknown"}),
])
def test_a_refused_renewal_leaves_the_old_token_stored_and_alive(forge, caplog, refusal, status, code, extra):
    caplog.set_level(logging.DEBUG)

    async def refuse_next(_call):
        forge.refuse = [refusal]

    out = _renew(forge, status=status, before=refuse_next)
    assert out["error"] == code and {k: out.get(k) for k in extra} == extra
    assert _files()["stand-automation"] == MADE[0] and forge.tokens[MADE[0]]["revoked"] is False
    assert len(forge.tokens) == 1 and ee_account_record.get("stand-automation")["token_id"] == 101
    _clean(forge, caplog)


def test_a_renewal_that_gets_no_answer_says_it_is_not_known_whether_a_token_was_made(forge, monkeypatch):
    async def down(_call):
        def send(req):
            raise urllib.error.URLError(f"timed out {ECHO}")

        monkeypatch.setattr(ee_forge_write, "_send", send)

    out = _renew(forge, status=502, before=down)
    assert (out["error"], out["made"]) == ("forge_error", "unknown")
    # not create's "if GitLab did create ee-automation, revoke it": two tokens of that name would be listed
    assert "the old token is still in use" in out["message"] and "revoke it there" not in out["message"]
    assert re.search(r"created about \d{4}-\d\d-\d\d \d\d:\d\d UTC, that one is left over: delete it, and no other", out["message"])
    assert re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d UTC", out["left_token_created_at"])
    assert _files()["stand-automation"] == MADE[0]


def test_a_new_token_that_cannot_be_stored_is_revoked_and_the_old_one_stays(forge, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    real = ee_creds._write_private

    def write(path, text):
        if text == MADE[1]:
            raise OSError(28, f"No space left on device ({MADE[1]})")
        return real(path, text)

    async def full_disk(_call):
        monkeypatch.setattr(ee_creds, "_write_private", write)

    out = _renew(forge, status=500, before=full_disk)
    assert out["error"] == "account_not_stored" and out["revoked"] is True
    # a renew leaves the old token on the host on purpose: the message says so
    assert "old token is still in use" in out["message"] and "left on" not in out["message"]
    assert forge.tokens[MADE[1]]["revoked"] is True and forge.tokens[MADE[0]]["revoked"] is False
    assert _files()["stand-automation"] == MADE[0]
    assert ee_account_record.get("stand-automation")["token_id"] == 101  # still the old one's
    _clean(forge, caplog)


def _store_fails_after_it_saved(monkeypatch):
    """``store_secret`` raises AFTER the file and ``roles.json`` are written (its last step fails)."""
    real, armed = ee_setup_routes._forget_login, [True]

    def forget(ref):
        real(ref)
        if armed[0] and ref == "stand-automation":
            armed[0] = False
            raise OSError(f"cannot write ({MADE[1]})")

    monkeypatch.setattr(ee_setup_routes, "_forget_login", forget)


def test_a_store_that_fails_after_it_saved_keeps_the_new_token_and_revokes_the_old(forge, monkeypatch, caplog):
    """Deciding by what IS stored: the new value is in place, so the renewal goes on."""
    caplog.set_level(logging.DEBUG)

    async def late_failure(_call):
        _store_fails_after_it_saved(monkeypatch)

    out = _renew(forge, before=late_failure)
    assert out["old_revoked"] is True and out["login"] == "group_7_bot_0002"  # and the new token is usable
    assert _files()["stand-automation"] == MADE[1] and ee_creds.held(MADE[1]) == HOST
    assert forge.tokens[MADE[0]]["revoked"] is True and forge.tokens[MADE[1]]["revoked"] is False
    assert ee_account_record.get("stand-automation")["token_id"] == 102
    _clean(forge, caplog)


def test_when_it_cannot_be_read_which_token_is_stored_neither_is_revoked(forge, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)

    async def unreadable_after(_call):
        _store_fails_after_it_saved(monkeypatch)
        monkeypatch.setattr(ee_account_manage, "_stored_is",
                            lambda ref, value: True if value == MADE[0] else None)

    out = _renew(forge, status=500, before=unreadable_after)
    assert (out["error"], out["revoked"], out["stored"]) == ("account_not_stored", False, "unknown")
    assert forge.tokens[MADE[0]]["revoked"] is False and forge.tokens[MADE[1]]["revoked"] is False
    assert not _leaks(caplog, (*MADE, OP))


def test_a_new_token_that_cannot_be_held_to_its_host_never_replaces_the_old_one(forge, monkeypatch, caplog):
    """On a host allowed from the setup page a token without its hold is refused on every use."""
    caplog.set_level(logging.DEBUG)
    real = ee_creds.hold

    def hold(value, host, roles_file=None):
        if value == MADE[1] and host is not None:
            raise OSError("credential-hosts.json cannot be written")
        return real(value, host, roles_file)

    async def no_hold(_call):
        monkeypatch.setattr(ee_creds, "hold", hold)

    out = _renew(forge, status=500, before=no_hold)
    assert out["error"] == "account_not_stored" and out["revoked"] is True
    assert _files()["stand-automation"] == MADE[0] and forge.tokens[MADE[0]]["revoked"] is False
    assert forge.tokens[MADE[1]]["revoked"] is True
    _clean(forge, caplog)


def test_a_new_token_that_does_not_work_never_replaces_the_old_one(forge, monkeypatch):
    async def dead_on_arrival(_call):
        def http_get(url, headers):
            if headers.get("PRIVATE-TOKEN") == MADE[1]:
                raise urllib.error.HTTPError(url, 401, "Unauthorized", {}, None)
            return forge.http_get(url, headers)

        monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)

    out = _renew(forge, status=500, before=dead_on_arrival)
    assert out["error"] == "account_not_stored" and out["revoked"] is True
    assert _files()["stand-automation"] == MADE[0] and forge.tokens[MADE[0]]["revoked"] is False


def test_a_renewed_account_works_on_a_host_allowed_from_the_setup_page(forge):
    async def typed_only(_call):
        ee_creds.typed_only(HOST)

    out = _renew(forge, before=typed_only)
    assert out["login"] == "group_7_bot_0002" and out["old_revoked"] is True
    assert ee_creds.token("stand-automation", for_host=HOST).value == MADE[1]


def test_a_renewal_that_cannot_be_recorded_says_so_and_still_revokes_the_old_token(forge, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    real = ee_account_record.record_created

    async def no_record(_call):
        def record(ref, *, created_by="app", **kw):  # the app's own note fails; a stored secret's does not
            if created_by == "app":
                raise OSError(28, "No space left on device")
            return real(ref, created_by=created_by, **kw)

        monkeypatch.setattr(ee_account_record, "record_created", record)

    out = _renew(forge, before=no_record)
    assert out["recorded"] is False and out["old_revoked"] is True and _files()["stand-automation"] == MADE[1]
    # both of GitLab's IDs are in the answer, not only in the log: a later Remove will not revoke this account
    assert (out["old_token_id"], out["new_token_id"]) == (101, 102)
    # the IDs, which are no secrets, are in the log for whoever has to tidy up
    assert "token 102 replaces token 101" in caplog.text
    _clean(forge, caplog)


def test_a_secret_swapped_by_hand_is_not_the_token_the_app_made(forge, monkeypatch):
    """The record's token ID must be the ID of what is stored: nothing is made or revoked otherwise."""
    async def swapped(_call):
        (ee_creds.secrets_dir() / "stand-automation").write_text("glpat-auto-0002")

    monkeypatch.setattr(ee_setup_routes, "_http_get", lambda url, headers: (
        forge.fixture_get if headers.get("PRIVATE-TOKEN") == "glpat-auto-0002" else forge.http_get)(url, headers))
    monkeypatch.setitem(base.BOTS, "glpat-auto-0002", ("group_7_bot_ffff", "ee-automation"))
    out = _renew(forge, status=409, before=swapped)
    assert out["error"] == "renew_unsupported" and "replaced" in out["message"]
    assert len(forge.creates) == 1 and forge.tokens[MADE[0]]["revoked"] is False


def test_an_account_the_forge_already_refuses_is_not_renewed(forge):
    async def revoked_there(_call):
        forge.tokens[MADE[0]]["revoked"] = True

    out = _renew(forge, status=400, before=revoked_there)
    assert out["error"] == "credential_rejected" and "create a new one" in out["message"] and len(forge.creates) == 1


def test_a_secret_pasted_while_gitlab_is_asked_is_not_written_over(forge):
    async def paste_meanwhile(_call):
        forge.meanwhile = lambda: ee_setup_routes.store_secret("stand-automation", {"value": "glpat-auto-0002"})

    out = _renew(forge, status=500, before=paste_meanwhile)
    assert out["error"] == "account_not_stored" and out["revoked"] is True
    assert _files()["stand-automation"] == "glpat-auto-0002" and forge.tokens[MADE[1]]["revoked"] is True
    assert forge.tokens[MADE[0]]["revoked"] is False  # the app does not revoke what it no longer holds


def test_a_merger_whose_new_token_cannot_go_into_the_vault_keeps_the_old_one(forge, monkeypatch):
    from kiro_crew.secrets import SecretVault

    real = SecretVault.set_sync

    async def vault_full(_call):
        def set_sync(self, name, value):
            if value == MADE[1]:
                raise OSError(28, "No space left on device")
            return real(self, name, value)

        monkeypatch.setattr(SecretVault, "set_sync", set_sync)

    out = _renew(forge, "stand-merger", made=("merger",), status=500, before=vault_full)
    assert out["error"] == "account_not_stored" and out["revoked"] is True
    assert _vault(forge.gw) == {"IR_EE_STAND_MERGER": MADE[0]} and forge.tokens[MADE[0]]["revoked"] is False


def test_an_account_used_for_two_roles_is_not_renewed(forge):
    """Renewed as the first role a merger would come back as a Developer."""
    async def also_triager(call):
        roles = (await call("GET", "/forges"))["forges"]["stand"]["roles"]
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST,
                                            "roles": {**roles, "triager": "stand-automation"}})

    out = _renew(forge, status=409, before=also_triager)
    assert out["error"] == "renew_unsupported" and "more than one role" in out["message"] and len(forge.creates) == 1


def test_an_account_used_only_as_a_fallback_is_not_renewed(forge):
    async def fallback_only(call):
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST, "roles": {"operator": "stand-operator"},
                                            "fallback": "stand-automation"})

    out = _renew(forge, status=409, before=fallback_only)
    assert out["error"] == "renew_unsupported" and len(forge.creates) == 1


def test_the_account_of_a_crew_that_no_longer_exists_is_not_renewed(forge):
    from kirocrew_ee.issue_radar.backend import crew_store, provider, store

    cid = _crew("Epsilon Team")

    async def retire(_call):
        key = provider.parse_repo_url(f"https://{HOST}/{PROJECT}")
        crew_store.retire_crew("ee-probe", "calc", cid, store.provider_root(root=None, provider=key.provider, host=key.host))

    out = _renew(forge, "stand-calc-crew-epsilon-team", made=({"crew": cid},), status=409, before=retire)
    assert out["error"] == "renew_unsupported" and "no longer exists" in out["message"] and len(forge.creates) == 1


@pytest.mark.parametrize("revoke_status", [500, 403])
def test_an_old_token_that_cannot_be_revoked_is_said_and_the_renewal_stands(forge, revoke_status):
    async def no_revoke(_call):
        forge.revoke_status = revoke_status

    out = _renew(forge, before=no_revoke)
    assert out["old_revoked"] is False and out["login"] == "group_7_bot_0002"
    # the record holds the new token's ID now, so the answer names the old one and says which to revoke
    assert out["old_token"] == {"id": 101, "expires_at": forge.tokens[MADE[0]]["expires_at"]}
    assert "revoke the OLDER one, the one that was there before this renewal (ID 101" in out["message"] and "created today is the one in use" in out["message"]
    assert ee_account_record.get("stand-automation")["token_id"] == 102
    assert _files()["stand-automation"] == MADE[1] and forge.tokens[MADE[0]]["revoked"] is False


def test_an_old_token_that_is_already_gone_on_the_forge_counts_as_revoked(forge):
    async def gone(_call):
        forge.revoke_status = 404

    assert _renew(forge, before=gone)["old_revoked"] is True


def test_a_first_check_that_fails_leaves_the_renewed_account_with_no_login(forge, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    real = ee_setup_routes.verify_credential

    async def failing_check(_call):
        def verify(ref, body):
            if ref == "stand-automation":
                raise ValueError(f"Invalid header value b'{MADE[1]}'")
            return real(ref, body)

        monkeypatch.setattr(ee_setup_routes, "verify_credential", verify)

    out = _renew(forge, before=failing_check)
    assert out == {"ref": "stand-automation", "expires_at": "2027-11-08", "login": None, "old_revoked": True,
                   "recorded": True}
    _clean(forge, caplog)  # the error that quoted the token is in no log line


def _pasted(ref, token, role):
    async def paste(call):
        await call("POST", f"/credentials/{ref}/secret", {"value": token, "forge": "stand"})
        roles = (await call("GET", "/forges"))["forges"]["stand"]["roles"]
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST, "roles": {**roles, role: ref}})

    return paste


def test_a_pasted_account_is_not_renewed(forge, monkeypatch):
    monkeypatch.setattr(ee_setup_routes, "_http_get", forge.fixture_get)
    out = _renew(forge, "pasted-triager", made=(), status=409, before=_pasted("pasted-triager", "glpat-trg-0004", "triager"))
    assert out["error"] == "renew_unsupported" and forge.writes == []
    assert _files()["pasted-triager"] == "glpat-trg-0004"


def test_the_persons_own_token_is_not_renewed(forge):
    out = _renew(forge, "stand-operator", made=(), status=409)
    assert out["error"] == "renew_unsupported" and "your own" in out["message"] and forge.writes == []


def test_an_account_nothing_uses_is_not_renewed(forge):
    async def unassign(call):
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST, "roles": {"operator": "stand-operator"}})

    out = _renew(forge, status=409, before=unassign)
    assert out["error"] == "renew_unsupported" and len(forge.creates) == 1


def test_where_the_token_lives_is_read_from_the_token_itself_not_from_an_old_check(forge):
    """An account never checked, or checked long ago: its group is in its own bot login, read now."""
    async def never_checked(_call):
        entry = json.loads(ee_account_record.path().read_text())
        entry["refs"]["stand-automation"].pop("check")
        ee_account_record.path().write_text(json.dumps(entry))

    out = _renew(forge, before=never_checked)
    assert out["old_revoked"] is True and forge.creates[1][0] == "groups/7/access_tokens"


def test_a_github_app_is_not_renewed(forge, monkeypatch):
    monkeypatch.setattr(ee_setup_routes, "connect_read", lambda key, bid: None)

    async def an_app(call):
        await call("PUT", "/forges/github", {"kind": "github"})
        await call("POST", "/credentials/gh-key/secret", {"value": "-----BEGIN RSA PRIVATE KEY-----\nx\n"})
        await call("PUT", "/credentials/gh-automation", {"kind": "github-app", "app_id": 1, "installation_id": 2,
                                                         "private_key": "gh-key"})
        await call("PUT", "/forges/github", {"kind": "github", "roles": {"automation": "gh-automation"}})

    monkeypatch.setattr(base, "SECRETS", (*base.SECRETS, "-----BEGIN RSA PRIVATE KEY-----"))
    out = _renew(forge, "gh-automation", made=(), status=409, before=an_app)
    assert out["error"] == "renew_unsupported" and forge.writes == []
    # a GitHub App's private key is no account at all
    async def the_key(call):
        return await call("POST", "/accounts/gh-key/renew", {}, status=404)

    assert run(the_key)["error"] == "credential_not_found"


def test_without_a_token_of_the_person_nothing_is_renewed(forge):
    async def no_operator(call):
        roles = (await call("GET", "/forges"))["forges"]["stand"]["roles"]
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST,
                                            "roles": {k: v for k, v in roles.items() if k != "operator"}})

    out = _renew(forge, status=409, before=no_operator)
    assert (out["error"], out["reason"]) == ("account_create_refused", "unknown") and len(forge.creates) == 1


def test_nothing_is_sent_to_an_address_the_gateway_does_not_allow(forge, monkeypatch):
    def no_token(*_a, **_kw):
        raise AssertionError("a token was read for an address that is not allowed")

    async def not_allowed(_call):
        monkeypatch.setattr(gitlab_client, "allowed_hosts", lambda: frozenset())
        monkeypatch.setattr(ee_creds, "token", no_token)

    out = _renew(forge, status=409, before=not_allowed)
    assert (out["error"], out["reason"]) == ("account_create_refused", "forge_unsupported") and len(forge.creates) == 1


def test_the_persons_token_held_to_another_host_is_not_used(forge, monkeypatch):
    other = "gitlab.other.test"

    async def moved(_call):
        roles = json.loads(ee_creds.roles_path().read_text())
        roles["forges"]["stand"]["host"] = other  # as a hand edit of roles.json would
        ee_creds.roles_path().write_text(json.dumps(roles))
        monkeypatch.setattr(ee_setup_routes, "_forge_host_allowed", lambda forge: other)

    out = _renew(forge, status=409, before=moved)
    assert (out["error"], out["reason"]) == ("account_create_refused", "unknown") and len(forge.writes) == 1


@pytest.mark.parametrize(("ref", "status", "code"), [("nope", 404, "credential_not_found"),
                                                    ("Bad Ref", 400, "bad_request")])
def test_renew_knows_its_account(forge, ref, status, code):
    assert _renew(forge, ref, made=(), status=status)["error"] == code and forge.writes == []


def test_renew_takes_no_fields(forge):
    async def flow(call):
        await _connected(call)
        await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "automation"})
        return await call("POST", "/accounts/stand-automation/renew", {"expires_at": "2099-01-01"}, status=400)

    assert run(flow)["error"] == "bad_request" and len(forge.creates) == 1


@pytest.mark.parametrize("caller", ["crew", "app", "allowlisted-channel-user"])
def test_only_the_owner_renews(forge, caller):
    out = _renew(forge, status=403, caller=caller)
    assert "owner_only" in (out.get("code"), out.get("error")) and len(forge.creates) == 1
    assert _files()["stand-automation"] == MADE[0]


def test_an_agent_session_cannot_renew(forge):
    @web.middleware
    async def agent(request, handler):
        if request.path.endswith("/renew"):
            request["kirocrew_agent_session"] = "sess-1"
        return await handler(request)

    real = base._app

    def app(extra=None):
        a = real(extra)
        a.middlewares.append(agent)
        return a

    with unittest.mock.patch.object(base, "_app", app):
        out = _renew(forge, status=403)
    assert out["error"] == "owner_only" and len(forge.creates) == 1


def test_renew_needs_json(forge):
    out = _renew(forge, status=415, content_type="application/x-www-form-urlencoded")
    assert out["error"] == "json_required" and len(forge.creates) == 1


def test_the_renew_route_is_registered_and_is_not_an_agent_route():
    import kirocrew_ee

    paths = {(m, p) for m, p, *_ in ee_account_manage.ROUTES}
    assert ("POST", "/accounts/{ref}/renew") in paths
    manifest = Path(kirocrew_ee.__file__).resolve().parents[2] / "app" / "issue-radar-ee" / "app.json"
    if manifest.is_file():
        assert not [r for r in json.loads(manifest.read_text())["agentRoutes"] if "/accounts" in r]


def test_nothing_renews_on_a_timer():
    """A renewal is the person's click: no scheduler, sweep or step calls it. Nothing
    in the package but the module itself names the module, its route or its functions."""
    package = Path(ee_account_manage.__file__).resolve().parents[2]
    words = ("ee_account_manage", "account_renew", "_renew(", "/renew")
    callers = sorted(str(p.relative_to(package)) for p in package.rglob("*.py")
                     if p.name != "ee_account_manage.py" and any(w in p.read_text() for w in words))
    # the one place that registers the route with the owner-only handler, the removal of a
    # repository (#202) and a crew retired by a binding file (#582), which remove or forget
    # accounts and never renew one
    assert callers == ["issue_radar/backend/ee_config.py", "issue_radar/backend/ee_remove.py",
                       "issue_radar/backend/ee_setup_routes.py"]
    for name in ("ee_remove.py", "ee_config.py"):
        assert "renew" not in (package / "issue_radar" / "backend" / name).read_text()
    registration = (package / "issue_radar" / "backend" / "ee_setup_routes.py").read_text()
    assert registration.count("ee_account_manage") == 2 and "_renew(" not in registration


def test_a_new_token_neither_stored_nor_revoked_is_named_as_the_one_created_today(forge, monkeypatch):
    """GitLab then lists two tokens of the name; deleting the wrong one stops the role."""
    real = ee_creds._write_private

    def write(path, text):
        if text == MADE[1]:
            raise OSError(28, "No space left on device")
        return real(path, text)

    async def full_disk_and_no_revoke(_call):
        monkeypatch.setattr(ee_creds, "_write_private", write)
        forge.revoke_status = 403

    out = _renew(forge, status=500, before=full_disk_and_no_revoke)
    assert (out["error"], out["revoked"], out["left_token_id"]) == ("account_not_stored", False, 102)
    assert re.search(r"delete the token with ID 102, created about \d{4}-\d\d-\d\d \d\d:\d\d UTC, and no other token of that name", out["message"])
    assert "The older one is the one in use: leave it." in out["message"] and "delete the token ee-automation" not in out["message"]
    assert re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d UTC", out["left_token_created_at"])
    assert _files()["stand-automation"] == MADE[0] and forge.tokens[MADE[0]]["revoked"] is False


def test_an_answer_without_old_token_when_the_old_one_was_revoked(forge):
    out = _renew(forge)
    assert out["old_revoked"] is True and "old_token" not in out and "message" not in out
    assert "old_token_id" not in out and "new_token_id" not in out  # only with `recorded: false`


def test_a_404_to_the_old_tokens_revoke_counts_only_because_the_place_answered_the_person(forge):
    """A 404 can mean "you may not see this group". The same call read the group with the person's token (200) first."""
    async def gone(_call):
        forge.revoke_status = 404

    out = _renew(forge, before=gone)
    assert out["old_revoked"] is True
    assert forge.gets.index("groups/7") < len(forge.gets) and forge.writes[-1][:2] == ("DELETE", "groups/7/access_tokens/101")


def _tamper_record(**check):
    path = ee_account_record.path()
    doc = json.loads(path.read_text())
    doc["refs"]["stand-automation"]["check"].update(check)
    path.write_text(json.dumps(doc))


def test_the_place_of_a_renewal_is_read_from_gitlab_not_from_the_account_record(forge):
    """The record is a file other sessions can write: a changed login in it must not move the renewal."""
    async def tampered(_call):
        _tamper_record(login="group_9_bot_evil", scope="group", scoped_to="elsewhere")

    out = _renew(forge, before=tampered)
    assert out["old_revoked"] is True and [c[0] for c in forge.creates] == ["groups/7/access_tokens"] * 2


def test_a_token_whose_own_login_names_no_place_is_not_renewed_in_the_place_the_record_names(forge):
    """Before, the record's login or path stood in when the token's own login was no bot's."""
    async def tampered(_call):
        forge.tokens[MADE[0]]["bot"] = "somebody"  # GitLab's answer to the token names no group or project
        _tamper_record(login="group_9_bot_evil", scope="group", scoped_to="ee-probe")

    out = _renew(forge, status=409, before=tampered)
    assert out["error"] == "renew_unsupported" and len(forge.creates) == 1
    assert not [g for g in forge.gets if g.startswith("groups/9")]


@pytest.mark.parametrize(("revoke_status", "says", "not_says"), [
    (204, "It was revoked again. The old token is still in use", "no working token is left"),
    (403, "delete the token with ID 102, created about ", "delete the token ee-automation"),
])
def test_a_new_token_gitlab_made_without_a_usable_answer_is_worded_for_a_renewal(forge, revoke_status, says, not_says):
    async def odd_answer(_call):
        forge.answer = {"id": 102}  # created, and no token value in the answer
        forge.revoke_status = revoke_status

    out = _renew(forge, status=500, before=odd_answer)
    assert out["error"] == "account_not_stored" and out["revoked"] is (revoke_status == 204)
    assert says in out["message"] and not_says not in out["message"] and "did not give its ID" not in out["message"]
    assert out.get("left_token_id") == (None if revoke_status == 204 else 102)  # the ID GitLab did give is not dropped
    assert _files()["stand-automation"] == MADE[0]


def test_a_secret_changed_during_the_renewal_is_not_called_the_old_token_in_use(forge):
    async def swap_meanwhile(_call):
        forge.meanwhile = lambda: (ee_creds.secrets_dir() / "stand-automation").write_text("glpat-other-0042")

    out = _renew(forge, status=500, before=swap_meanwhile)
    assert out["error"] == "account_not_stored" and out["revoked"] is True
    assert "changed meanwhile" in out["message"] and "old token is still in use" not in out["message"]


def test_a_token_outside_the_repositorys_group_is_not_renewed(forge):
    async def elsewhere(_call):
        forge.group_path = "another-group"  # group 7 does not hold ee-probe/calc

    out = _renew(forge, status=409, before=elsewhere)
    assert out["error"] == "renew_unsupported" and "group or project of the repository" in out["message"]
    assert len(forge.creates) == 1 and forge.tokens[MADE[0]]["revoked"] is False
    assert _files()["stand-automation"] == MADE[0]


def test_a_place_the_person_cannot_read_is_not_renewed_in(forge, monkeypatch):
    async def hidden(_call):
        real = forge.http_get

        def http_get(url, headers):
            if url.endswith("/api/v4/groups/7") and headers.get("PRIVATE-TOKEN") == OP:
                raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
            return real(url, headers)

        monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)

    out = _renew(forge, status=409, before=hidden)
    assert out["error"] == "renew_unsupported" and len(forge.creates) == 1


# ------------------------------------------------------------------ remove


@pytest.fixture
def gl(forge, monkeypatch):  # noqa: F811
    """The fake GitLab plus a token revoking itself (``DELETE /personal_access_tokens/self``)."""
    real = forge.send
    forge.self_status = None  # what GitLab answers to a self-revoke, when a test overrides it
    forge.self_revoked = []  # GitLab's ID of each token that asked to revoke itself (None: not a live one)

    def send(req):
        if req.full_url.endswith("/api/v4/personal_access_tokens/self") and req.get_method() == "DELETE":
            forge.writes.append(("DELETE", "personal_access_tokens/self", None))
            if forge.self_status:
                return forge.self_status, b""
            made = forge._live(req.get_header("Private-token"))
            forge.self_revoked.append(made["id"] if made else None)
            if made is None:
                return 401, b'{"message": "401 Unauthorized"}'
            made["revoked"] = True
            return 204, b""
        return real(req)

    monkeypatch.setattr(ee_forge_write, "_send", send)
    return forge


def _remove(gl, ref="stand-automation", *, made=("automation",), status=200, before=None, caller="owner",
            body=None, preview=False, content_type="application/json"):
    """Create the accounts *made* for stand-calc, run *before(call)*, then remove (or preview) *ref*."""
    async def flow(call):
        await _connected(call)
        for what in made:
            create = {"binding": "stand-calc", "role": what} if isinstance(what, str) else {"binding": "stand-calc", **what}
            await call("POST", "/accounts/create", create)
        if before:
            await before(call)
        path = f"/accounts/{ref}/remove" + ("/preview" if preview else "")
        sent = ({} if preview else {"confirm": ref}) if body is None else body
        return await call("POST", path, sent, status=status, caller=caller, content_type=content_type)

    return run(flow)


def _state(gl):
    """Everything a remove may change, to compare before and after."""
    return (_roles(gl), _files(), _vault(gl.gw), ee_account_record.read(),
            {v: t["revoked"] for v, t in gl.tokens.items()})


def test_preview_says_what_stops_before_anything_is_removed(gl):
    out = _remove(gl, "stand-merger", made=("automation", "merger"), preview=True)
    assert out == {"ref": "stand-merger", "login": "group_7_bot_0002", "on_forge": "revoke",
                   "stops": [{"binding": "stand-calc", "project": PROJECT, "as": "merger", "effect": "merging",
                              "then": "nothing"}]}
    assert not [w for w in gl.writes if w[0] == "DELETE"] and "stand-merger" in _roles(gl)["credentials"]


def test_preview_of_a_crews_account_names_the_crew(gl):
    cid = _crew("Epsilon Team")
    out = _remove(gl, "stand-calc-crew-epsilon-team", made=({"crew": cid},), preview=True)
    assert out["stops"] == [{"binding": "stand-calc", "project": PROJECT, "as": "crew Epsilon Team", "effect": "crew",
                             "then": "nothing"}]


def test_preview_of_your_own_token_in_use_says_it_is_refused(gl):
    out = _remove(gl, "stand-operator", made=(), preview=True)
    assert out["refused"] == "operator_in_use" and out["on_forge"] == "none"
    assert out["stops"] == [{"binding": "stand-calc", "project": PROJECT, "as": "operator", "effect": "own_actions",
                             "then": "owner_login"}]


def test_an_app_made_account_is_revoked_on_the_forge_before_it_is_removed_here(gl, caplog):
    caplog.set_level(logging.DEBUG)
    at_revoke = []
    real = ee_forge_write._send

    def send(req):
        if req.get_method() == "DELETE":  # what is still here at the moment GitLab is asked
            at_revoke.append(("stand-automation" in _roles(gl)["credentials"],
                              ee_account_record.get("stand-automation").get("token_id")))
        return real(req)

    with unittest.mock.patch.object(ee_forge_write, "_send", send):
        out = _remove(gl)
    assert out == {"removed": True, "on_forge": "revoked"}
    assert at_revoke == [(True, 101)]  # the credential and its record were still there
    assert ("DELETE", "groups/7/access_tokens/101", None) in gl.writes and gl.tokens[MADE[0]]["revoked"] is True
    roles = _roles(gl)
    assert list(roles["credentials"]) == ["stand-operator"] and roles["forges"]["stand"]["roles"] == {"operator": "stand-operator"}
    assert list(_files()) == ["stand-operator"] and ee_creds.held(MADE[0]) is None
    assert ee_account_record.get("stand-automation") == {}
    assert ("account_remove", "success", {}) in gl.audit
    _clean(gl, caplog)


def test_removing_the_merger_stops_merging_and_empties_the_vault(gl, monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_repo_state, ee_steps

    monkeypatch.setattr(ee_steps, "_data_dir", lambda: gl.gw.tmp / "data")

    async def merging(_call):  # people named and merging on: the repository merges with the created merger
        roles = json.loads(ee_creds.roles_path().read_text())
        roles["bindings"]["stand-calc"]["humans"] = ["maria.keller"]
        roles["bindings"]["stand-calc"]["merger_off"] = False
        ee_creds.roles_path().write_text(json.dumps(roles))
        assert ee_repo_state.merging_on(ee_creds.load_roles(), ee_repo_state._steps(), "stand-calc")

    out = _remove(gl, "stand-merger", made=("automation", "merger"), before=merging)
    assert out == {"removed": True, "on_forge": "revoked"}
    roles = ee_creds.load_roles()
    assert roles["bindings"]["stand-calc"]["merger_off"] is True
    assert not ee_repo_state.merging_on(roles, ee_repo_state._steps(), "stand-calc")
    assert "merger" not in roles["forges"]["stand"]["roles"] and _vault(gl.gw) == {}
    # nothing merges as another account: the merger role has no credential of its own any more
    assert ee_repo_state._ref(roles, roles["bindings"]["stand-calc"], identity.MERGER) is None


def test_removing_a_crews_account_takes_it_off_the_crew(gl):
    cid = _crew("Epsilon Team")
    out = _remove(gl, "stand-calc-crew-epsilon-team", made=({"crew": cid},))
    assert out["on_forge"] == "revoked" and gl.tokens[MADE[0]]["revoked"] is True
    assert not _roles(gl)["bindings"]["stand-calc"].get("crews")


def test_a_pasted_account_is_forgotten_and_never_touched_on_the_forge(gl, monkeypatch):
    monkeypatch.setattr(ee_setup_routes, "_http_get", gl.fixture_get)
    out = _remove(gl, "pasted-triager", made=(), before=_pasted("pasted-triager", "glpat-trg-0004", "triager"))
    assert out == {"removed": True, "on_forge": "none"} and gl.writes == []
    roles = _roles(gl)
    assert "pasted-triager" not in roles["credentials"] and "triager" not in roles["forges"]["stand"]["roles"]
    assert "pasted-triager" not in _files() and ee_creds.held("glpat-trg-0004") is None


def test_your_own_token_in_use_is_not_removed(gl):
    before_state = []

    async def snapshot(_call):
        before_state.append(_state(gl))

    out = _remove(gl, "stand-operator", made=(), status=409, before=snapshot)
    assert out["error"] == "operator_in_use" and _state(gl) == before_state[0] and gl.writes == []


@pytest.mark.parametrize("body", [{}, {"confirm": "stand-triager"}, {"confirm": True}, {"confirm": "stand-automation", "force": True}])
def test_remove_needs_the_reference_repeated_and_knows_its_fields(gl, body):
    out = _remove(gl, status=400, body=body)
    assert out["error"] == "bad_request" and gl.tokens[MADE[0]]["revoked"] is False
    assert "stand-automation" in _roles(gl)["credentials"]


def _unchanged_but_for(gl, snapshot):
    assert _state(gl) == snapshot, "a failed remove must leave everything as it was"


@pytest.mark.parametrize(("failure", "known"), [
    (urllib.error.URLError("timed out glpat-echo-8888"), "unknown"),
    (ee_creds.RedirectRefused("https://gitlab.stand.test/a", 302, "https://elsewhere.example.com/", {}, None), "no"),
])
def test_a_forge_that_cannot_be_asked_removes_nothing(gl, monkeypatch, caplog, failure, known):
    caplog.set_level(logging.DEBUG)
    snapshot = []

    async def down(_call):
        snapshot.append(_state(gl))

        def send(_req):
            raise failure

        monkeypatch.setattr(ee_forge_write, "_send", send)

    out = _remove(gl, status=502, before=down)
    assert (out["error"], out["revoked"]) == ("forge_error", known) and "glpat" not in out["message"]
    _unchanged_but_for(gl, snapshot[0])
    assert not _leaks(caplog, (*MADE, OP, ECHO))


def test_a_server_error_of_the_forge_removes_nothing_and_says_it_is_not_known(gl):
    snapshot = []

    async def broken(_call):
        gl.revoke_status = 502
        snapshot.append(_state(gl))

    out = _remove(gl, status=502, before=broken)
    assert (out["error"], out["revoked"]) == ("forge_error", "unknown")
    _unchanged_but_for(gl, snapshot[0])


def test_a_token_the_person_may_not_revoke_revokes_itself(gl):
    async def not_allowed(_call):
        gl.revoke_status = 403  # the person is no longer Owner or Maintainer there

    out = _remove(gl, before=not_allowed)
    assert out == {"removed": True, "on_forge": "revoked"} and gl.tokens[MADE[0]]["revoked"] is True
    assert ("DELETE", "personal_access_tokens/self", None) in gl.writes
    assert "stand-automation" not in _roles(gl)["credentials"]


def test_without_a_token_of_the_person_the_account_revokes_itself(gl):
    async def no_operator(call):
        roles = (await call("GET", "/forges"))["forges"]["stand"]["roles"]
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST,
                                            "roles": {k: v for k, v in roles.items() if k != "operator"}})

    out = _remove(gl, before=no_operator)
    assert out["on_forge"] == "revoked" and gl.tokens[MADE[0]]["revoked"] is True
    assert [w for w in gl.writes if w[0] == "DELETE"] == [("DELETE", "personal_access_tokens/self", None)]


def test_a_token_that_nobody_can_revoke_stays_and_the_answer_says_so(gl):
    snapshot = []

    async def refused(_call):
        gl.revoke_status, gl.self_status = 403, 403
        snapshot.append(_state(gl))

    out = _remove(gl, status=502, before=refused)
    assert (out["error"], out["revoked"]) == ("forge_error", "no") and "Access tokens" in out["message"]
    _unchanged_but_for(gl, snapshot[0])


def test_a_404_to_the_persons_token_is_no_proof_so_the_token_revokes_itself(gl):
    """GitLab answers 404 for a group the person may no longer see: the token may be alive."""
    async def not_seen(_call):
        gl.revoke_status = 404

    out = _remove(gl, before=not_seen)
    assert out == {"removed": True, "on_forge": "revoked"} and gl.tokens[MADE[0]]["revoked"] is True
    assert [w[1] for w in gl.writes if w[0] == "DELETE"] == ["groups/7/access_tokens/101", "personal_access_tokens/self"]


def test_a_404_and_a_refused_self_revoke_remove_nothing(gl):
    snapshot = []

    async def not_seen(_call):
        gl.revoke_status, gl.self_status = 404, 403
        snapshot.append(_state(gl))

    out = _remove(gl, status=502, before=not_seen)
    assert (out["error"], out["revoked"]) == ("forge_error", "no")
    _unchanged_but_for(gl, snapshot[0])


def _left(token_id, place="groups/7"):
    """What remove answers when it could not show that the recorded token is the one the app made."""
    return {"left_token_id": token_id, "left_token_place": place,
            "message": f"This app could not show that the token with ID {token_id} is the one it made, so it revoked "
                       f"nothing on the code host. If GitLab still lists it (under {place}), revoke it there."}


def test_a_stored_secret_gitlab_no_longer_accepts_revokes_nothing(gl):
    """It cannot be asked whether it is the token the app made; the record alone proves nothing."""
    async def already_gone(_call):
        gl.tokens[MADE[0]]["revoked"] = True  # GitLab answers 401 to the token itself

    out = _remove(gl, before=already_gone)
    assert out == {"removed": True, "on_forge": "none", **_left(101)}
    assert "stand-automation" not in _roles(gl)["credentials"]
    assert not [w for w in gl.writes if w[0] == "DELETE"] and not gl.self_revoked
    assert not [g for g in gl.gets if g.startswith("groups/7/access_tokens/")]  # nor is the recorded ID looked up


def test_a_dead_stored_secret_does_not_prove_the_recorded_token_is_gone(gl):
    """A secret swapped by hand for a dead one answers 401 like the app's own revoked token. The
    recorded token is alive, and the record alone does not prove whose it is: nothing is revoked."""
    async def dead(_call):
        (ee_creds.secrets_dir() / "stand-automation").write_text("glpat-dead-0009")

    assert _remove(gl, before=dead) == {"removed": True, "on_forge": "none", **_left(101)}
    assert not [w for w in gl.writes if w[0] == "DELETE"] and gl.tokens[MADE[0]]["revoked"] is False
    assert "stand-automation" not in _roles(gl)["credentials"]


@pytest.mark.parametrize("login", ["group_7_bot_other", "group_9_bot_evil", "project_42_bot_x"])
def test_a_record_whose_token_id_and_login_were_changed_makes_no_delete_at_all(gl, login):
    """The record is a file other sessions can write. With a stored secret made unusable and another
    token's ID and place written into it, the owner's Remove must not revoke that token: here another
    Kiro Crew's live token, in the same group, in another group, in a project."""
    async def tampered(_call):
        (ee_creds.secrets_dir() / "stand-automation").write_text("glpat-dead-0009")
        _stray(gl, 150)
        path = ee_account_record.path()
        doc = json.loads(path.read_text())
        doc["refs"]["stand-automation"]["token_id"] = 150
        doc["refs"]["stand-automation"]["check"]["login"] = login
        path.write_text(json.dumps(doc))

    out = _remove(gl, before=tampered)
    place = {"group_7_bot_other": "groups/7", "group_9_bot_evil": "groups/9", "project_42_bot_x": "projects/42"}[login]
    assert {k: out[k] for k in ("removed", "on_forge", "left_token_id", "left_token_place")} == {
        "removed": True, "on_forge": "none", "left_token_id": 150, "left_token_place": place}
    assert out["message"] == _left(150, place)["message"]
    assert not [w for w in gl.writes if w[0] == "DELETE"] and not gl.self_revoked
    assert gl.tokens["glpat-stray-0150"]["revoked"] is False and gl.tokens[MADE[0]]["revoked"] is False


def test_without_the_persons_token_a_dead_stored_secret_names_the_token_that_may_be_left(gl):
    async def dead(call):
        roles = (await call("GET", "/forges"))["forges"]["stand"]["roles"]
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST,
                                            "roles": {k: v for k, v in roles.items() if k != "operator"}})
        (ee_creds.secrets_dir() / "stand-automation").write_text("glpat-dead-0009")

    assert _remove(gl, before=dead) == {"removed": True, "on_forge": "none", **_left(101),
                                        "strays": {"checked": False, "found": []}}
    assert not [w for w in gl.writes if w[0] == "DELETE"]


@pytest.mark.parametrize(("path", "status"), [("user", 403), ("user", 404), ("personal_access_tokens/self", 403),
                                              ("personal_access_tokens/self", 404)])
def test_only_a_401_says_the_token_is_gone(gl, monkeypatch, path, status):
    """A 403 (a blocked bot, an IP rule) or a 404 comes from a token that may be alive."""
    snapshot = []

    async def odd(_call):
        snapshot.append(_state(gl))
        real = gl.http_get

        def http_get(url, headers):
            if url.endswith(f"/api/v4/{path}") and headers.get("PRIVATE-TOKEN") == MADE[0]:
                raise urllib.error.HTTPError(url, status, "No", {}, None)
            return real(url, headers)

        monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)

    out = _remove(gl, status=502, before=odd)
    assert (out["error"], out["revoked"]) == ("forge_error", "no") and "Access tokens" in out["message"]
    _unchanged_but_for(gl, snapshot[0])
    assert not [w for w in gl.writes if w[0] == "DELETE"]


def test_a_remove_that_fails_here_after_the_revoke_says_so_and_a_second_one_finishes(gl, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    real = ee_account_manage._forget
    fail = [True]

    def forget(ref):
        if fail[0]:
            raise OSError(28, f"No space left on device ({MADE[0]})")
        return real(ref)

    monkeypatch.setattr(ee_account_manage, "_forget", forget)

    async def flow(call):
        await _connected(call)
        await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "automation"})
        first = await call("POST", "/accounts/stand-automation/remove", {"confirm": "stand-automation"}, status=500)
        fail[0] = False
        return first, await call("POST", "/accounts/stand-automation/remove", {"confirm": "stand-automation"})

    first, again = run(flow)
    assert (first["error"], first["on_forge"]) == ("account_not_removed", "revoked") and "again" in first["message"]
    # GitLab answers 401 to the revoked token itself: nothing more is revoked, and the removal completes
    assert again == {"removed": True, "on_forge": "none", **_left(101)}
    assert "stand-automation" not in _roles(gl)["credentials"] and list(_files()) == ["stand-operator"]
    _clean(gl, caplog)


def test_an_account_nothing_uses_is_revoked_and_removed_too(gl):
    async def unassign(call):
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST, "roles": {"operator": "stand-operator"}})

    pre = _remove(gl, before=unassign, preview=True)
    assert pre["stops"] == [] and pre["on_forge"] == "revoke"
    out = run(lambda call: call("POST", "/accounts/stand-automation/remove", {"confirm": "stand-automation"}))
    # nothing uses it, so its name on GitLab is not known and no stray is looked for
    assert out == {"removed": True, "on_forge": "revoked", "strays": {"checked": False, "found": []}}
    assert gl.tokens[MADE[0]]["revoked"] is True and list(_roles(gl)["credentials"]) == ["stand-operator"]


def test_nothing_is_revoked_on_an_address_the_gateway_does_not_allow(gl, monkeypatch):
    snapshot = []

    def no_token(*_a, **_kw):
        raise AssertionError("a token was read for an address that is not allowed")

    async def not_allowed(_call):
        snapshot.append(_state(gl))
        monkeypatch.setattr(gitlab_client, "allowed_hosts", lambda: frozenset())
        monkeypatch.setattr(ee_creds, "token", no_token)

    hosts, token = gitlab_client.allowed_hosts, ee_creds.token
    out = _remove(gl, status=502, before=not_allowed)
    monkeypatch.setattr(gitlab_client, "allowed_hosts", hosts)
    monkeypatch.setattr(ee_creds, "token", token)
    assert (out["error"], out["revoked"]) == ("forge_error", "no")
    assert len(gl.writes) == 1  # the create only
    _unchanged_but_for(gl, snapshot[0])


def test_a_github_app_is_forgotten_with_its_key_and_github_is_not_called(gl, monkeypatch):
    monkeypatch.setattr(ee_setup_routes, "connect_read", lambda key, bid: None)
    monkeypatch.setattr(base, "SECRETS", (*base.SECRETS, "-----BEGIN RSA PRIVATE KEY-----"))

    async def an_app(call):
        await call("PUT", "/forges/github", {"kind": "github"})
        await call("POST", "/credentials/gh-key/secret", {"value": "-----BEGIN RSA PRIVATE KEY-----\nx\n"})
        await call("PUT", "/credentials/gh-automation", {"kind": "github-app", "app_id": 1, "installation_id": 2,
                                                         "private_key": "gh-key"})
        await call("PUT", "/forges/github", {"kind": "github", "roles": {"automation": "gh-automation"}})

    out = _remove(gl, "gh-automation", made=(), before=an_app)
    assert out == {"removed": True, "on_forge": "none"} and gl.writes == []
    roles = _roles(gl)
    assert "gh-automation" not in roles["credentials"] and "gh-key" not in roles["credentials"]
    assert "gh-key" not in _files() and not roles["forges"]["github"].get("roles")


@pytest.mark.parametrize("path", ["/remove", "/remove/preview"])
@pytest.mark.parametrize("caller", ["crew", "app", "allowlisted-channel-user"])
def test_only_the_owner_removes_or_previews(gl, caller, path):
    out = _remove(gl, status=403, caller=caller, preview=path.endswith("preview"))
    assert "owner_only" in (out.get("code"), out.get("error"))
    assert gl.tokens[MADE[0]]["revoked"] is False and "stand-automation" in _roles(gl)["credentials"]


def test_an_agent_session_cannot_remove(gl):
    @web.middleware
    async def agent(request, handler):
        if "/remove" in request.path:
            request["kirocrew_agent_session"] = "sess-1"
        return await handler(request)

    real = base._app

    def app(extra=None):
        a = real(extra)
        a.middlewares.append(agent)
        return a

    with unittest.mock.patch.object(base, "_app", app):
        out = _remove(gl, status=403)
    assert out["error"] == "owner_only" and gl.tokens[MADE[0]]["revoked"] is False


def test_remove_needs_json(gl):
    out = _remove(gl, status=415, content_type="text/plain")
    assert out["error"] == "json_required" and gl.tokens[MADE[0]]["revoked"] is False


def test_the_remove_routes_are_registered():
    paths = {(m, p) for m, p, *_ in ee_account_manage.ROUTES}
    assert {("POST", "/accounts/{ref}/remove"), ("POST", "/accounts/{ref}/remove/preview")} <= paths


def test_a_secret_swapped_by_hand_is_somebodys_pasted_token_and_is_only_forgotten(gl, monkeypatch):
    """The record names the app's token, the file holds another one: nothing is revoked on a guess,
    and the answer names the token the app made, which is left on GitLab."""
    async def swapped(_call):
        (ee_creds.secrets_dir() / "stand-automation").write_text("glpat-auto-0002")

    def http_get(url, headers):
        if headers.get("PRIVATE-TOKEN") != "glpat-auto-0002":
            return gl.http_get(url, headers)
        if url.endswith("/personal_access_tokens/self"):
            return 200, {}, json.dumps({"id": 999, "scopes": ["api"], "expires_at": "2027-01-01"}).encode()
        return gl.fixture_get(url, headers)

    monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)
    monkeypatch.setitem(base.BOTS, "glpat-auto-0002", ("group_7_bot_ffff", "ee-automation"))
    out = _remove(gl, before=swapped)
    assert out == {"removed": True, "on_forge": "none", **_left(101)}
    assert not [w for w in gl.writes if w[0] == "DELETE"] and gl.tokens[MADE[0]]["revoked"] is False
    assert "stand-automation" not in _roles(gl)["credentials"]


def test_a_forge_that_does_not_answer_who_the_token_is_removes_nothing(gl, monkeypatch):
    snapshot = []

    async def down(_call):
        snapshot.append(_state(gl))

        def http_get(url, _headers):
            raise urllib.error.URLError(f"no route to {url}")

        monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)

    out = _remove(gl, status=502, before=down)
    assert (out["error"], out["revoked"]) == ("forge_error", "no") and "api/v4" not in out["message"]
    _unchanged_but_for(gl, snapshot[0])
    assert not [w for w in gl.writes if w[0] == "DELETE"]


# ---- remove: what the review of R2 asked for


def _edit_roles(change):
    roles = json.loads(ee_creds.roles_path().read_text())
    change(roles)
    ee_creds.roles_path().write_text(json.dumps(roles))


def test_preview_asks_the_forge_nothing(gl):
    seen = []

    async def mark(_call):
        seen.append((len(gl.gets), len(gl.writes)))

    _remove(gl, before=mark, preview=True)
    assert (len(gl.gets), len(gl.writes)) == seen[0]


def test_preview_of_a_triager_says_nothing_takes_over(gl):
    out = _remove(gl, "stand-triager", made=("automation", "triager"), preview=True)
    # #568: a triager never falls back to automation, so triage stops
    assert out["stops"] == [{"binding": "stand-calc", "project": PROJECT, "as": "triager", "effect": "triage",
                             "then": "nothing"}]


def test_preview_lists_a_use_on_the_code_host_that_no_repository_takes(gl):
    async def fallback(_call):
        _edit_roles(lambda roles: roles["forges"]["stand"].update(fallback="stand-automation"))

    out = _remove(gl, before=fallback, preview=True)
    assert out["stops"] == [
        {"binding": "stand-calc", "project": PROJECT, "as": "automation", "effect": "automation", "then": "owner_login"},
        {"binding": None, "project": None, "as": "fallback", "effect": "automation", "then": "owner_login"}]
    out = run(lambda call: call("POST", "/accounts/stand-automation/remove", {"confirm": "stand-automation"}))
    assert out["removed"] is True and _roles(gl)["forges"]["stand"]["fallback"] == "none"


def test_what_the_save_would_refuse_is_refused_before_the_forge_is_asked(gl, monkeypatch):
    snapshot = []

    async def invalid(_call):
        snapshot.append(_state(gl))
        real = ee_setup_routes._mutate

        def mutate(change, *args, dry_run=False, **kwargs):
            if dry_run:
                raise ee_setup_routes.SetupError(400, "config_invalid", "the role store would not be valid")
            return real(change, *args, dry_run=dry_run, **kwargs)

        monkeypatch.setattr(ee_setup_routes, "_mutate", mutate)

    out = _remove(gl, status=400, before=invalid)
    assert out["error"] == "config_invalid" and not [w for w in gl.writes if w[0] == "DELETE"]
    _unchanged_but_for(gl, snapshot[0])


def test_an_app_made_token_whose_code_host_is_not_known_is_not_forgotten(gl, monkeypatch):
    """Forgetting it would leave a valid token on a GitLab nobody can name any more."""
    snapshot = []
    real = ee_account_manage._account

    async def lost(_call):
        snapshot.append(_state(gl))
        monkeypatch.setattr(ee_account_manage, "_account", lambda ref: (*real(ref)[:4], None))

    out = _remove(gl, status=409, before=lost)
    assert out["error"] == "account_host_unknown" and not [w for w in gl.writes if w[0] == "DELETE"]
    _unchanged_but_for(gl, snapshot[0])


def _three_repositories(roles):
    """stand-calc and stand-site take the code host's merger; stand-own names its own."""
    roles["credentials"]["other-merger"] = dict(roles["credentials"]["stand-merger"])
    roles["bindings"]["stand-calc"]["merger_off"] = False
    roles["bindings"]["stand-site"] = {**roles["bindings"]["stand-calc"], "project": "ee-probe/site"}
    roles["bindings"]["stand-own"] = {**roles["bindings"]["stand-calc"], "project": "ee-probe/own",
                                      "roles": {"merger": "other-merger"}}


def test_removing_the_code_hosts_merger_stops_merging_in_every_repository_it_served_and_in_no_other(gl):
    async def three(_call):
        _edit_roles(_three_repositories)

    out = _remove(gl, "stand-merger", made=("automation", "merger"), before=three)
    assert out == {"removed": True, "on_forge": "revoked"}
    bindings = _roles(gl)["bindings"]
    assert [bindings[b]["merger_off"] for b in ("stand-calc", "stand-site", "stand-own")] == [True, True, False]
    assert bindings["stand-own"]["roles"] == {"merger": "other-merger"}


def test_removing_a_repositorys_own_merger_does_not_hand_it_to_the_code_hosts_merger(gl):
    async def three(_call):
        _edit_roles(_three_repositories)

    out = _remove(gl, "other-merger", made=("automation", "merger"), before=three)
    assert out == {"removed": True, "on_forge": "none"} and not [w for w in gl.writes if w[0] == "DELETE"]
    roles = _roles(gl)
    assert [roles["bindings"][b]["merger_off"] for b in ("stand-calc", "stand-site", "stand-own")] == [False, False, True]
    assert roles["forges"]["stand"]["roles"]["merger"] == "stand-merger" and not roles["bindings"]["stand-own"].get("roles")
    assert _vault(gl.gw)  # the vault entry stand-merger still names is kept


def test_a_github_apps_key_stays_while_another_app_uses_it(gl, monkeypatch):
    monkeypatch.setattr(ee_setup_routes, "connect_read", lambda key, bid: None)
    monkeypatch.setattr(base, "SECRETS", (*base.SECRETS, "-----BEGIN RSA PRIVATE KEY-----"))

    async def two_apps(call):
        await call("PUT", "/forges/github", {"kind": "github"})
        await call("POST", "/credentials/gh-key/secret", {"value": "-----BEGIN RSA PRIVATE KEY-----\nx\n"})
        for ref, app_id in (("gh-automation", 1), ("gh-triager", 3)):
            await call("PUT", f"/credentials/{ref}", {"kind": "github-app", "app_id": app_id, "installation_id": 2,
                                                      "private_key": "gh-key"})
        await call("PUT", "/forges/github", {"kind": "github", "roles": {"automation": "gh-automation",
                                                                         "triager": "gh-triager"}})

    out = _remove(gl, "gh-automation", made=(), before=two_apps)
    assert out == {"removed": True, "on_forge": "none"} and gl.writes == []
    roles = _roles(gl)
    assert "gh-automation" not in roles["credentials"] and {"gh-key", "gh-triager"} <= set(roles["credentials"])
    assert "gh-key" in _files() and roles["forges"]["github"]["roles"] == {"triager": "gh-triager"}


def test_nothing_cached_about_a_removed_account_stays(gl):
    cache = []

    async def cached(_call):
        cache.extend(ee_creds._cache_dir() / f"stand-automation{end}" for end in (".json", ".lock"))
        for path in cache:
            path.write_text("{}")

    assert _remove(gl, before=cached)["removed"] is True
    assert cache and not [p for p in cache if p.exists()]
    assert not [p.name for p in ee_creds._cache_dir().iterdir() if p.name.startswith("stand-automation")]


def test_a_part_left_behind_after_the_save_does_not_undo_the_remove(gl, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)

    def broken(_ref):
        raise OSError(13, f"Permission denied ({MADE[0]})")

    async def breaks(_call):
        monkeypatch.setattr(ee_setup_routes, "_forget_login", broken)

    out = _remove(gl, before=breaks)
    assert out == {"removed": True, "on_forge": "revoked"} and "stand-automation" not in _roles(gl)["credentials"]
    assert "stand-automation" not in _files() and ee_creds.held(MADE[0]) is None
    assert "left a part behind (PermissionError)" in caplog.text
    _clean(gl, caplog)


@pytest.mark.parametrize("damage", ["not json", '{"refs": []}', "[]"])
@pytest.mark.parametrize("preview", [True, False])
def test_a_record_that_cannot_be_read_stops_the_remove(gl, damage, preview):
    """Else every account reads as pasted and an app-made token is forgotten while it is valid."""
    snapshot = []

    async def damaged(_call):
        ee_account_record.path().write_text(damage)
        snapshot.append(_state(gl))

    out = _remove(gl, status=409, before=damaged, preview=preview)
    assert out["error"] == "account_record_unreadable" and not [w for w in gl.writes if w[0] == "DELETE"]
    _unchanged_but_for(gl, snapshot[0])
    assert ee_account_record.path().read_text() == damage


def test_without_a_record_file_a_pasted_account_is_still_removed(gl, monkeypatch):
    monkeypatch.setattr(ee_setup_routes, "_http_get", gl.fixture_get)

    async def pasted(call):
        await _pasted("pasted-triager", "glpat-trg-0004", "triager")(call)
        ee_account_record.path().unlink(missing_ok=True)

    assert _remove(gl, "pasted-triager", made=(), before=pasted) == {"removed": True, "on_forge": "none"}


def test_the_store_is_judged_again_when_it_is_saved(gl):
    """A repository that starts using the code host's merger while GitLab is asked is switched off too."""
    real = ee_forge_write._send

    def send(req):
        if req.get_method() == "DELETE":
            _edit_roles(lambda roles: roles["bindings"].update(
                {"stand-site": {**roles["bindings"]["stand-calc"], "project": "ee-probe/site", "merger_off": False}}))
        return real(req)

    with unittest.mock.patch.object(ee_forge_write, "_send", send):
        out = _remove(gl, "stand-merger", made=("automation", "merger"))
    assert out == {"removed": True, "on_forge": "revoked"}
    assert _roles(gl)["bindings"]["stand-site"]["merger_off"] is True


def test_a_refusal_after_the_revoke_says_the_token_is_revoked(gl):
    """The account became your own token while GitLab was asked: refused, and the answer says what is done."""
    real = ee_forge_write._send

    def send(req):
        if req.get_method() == "DELETE":
            _edit_roles(lambda roles: roles["forges"]["stand"]["roles"].update(operator="stand-automation"))
        return real(req)

    with unittest.mock.patch.object(ee_forge_write, "_send", send):
        out = _remove(gl, status=409)
    assert (out["error"], out["on_forge"]) == ("operator_in_use", "revoked")
    assert "stand-automation" in _roles(gl)["credentials"]


def test_a_hold_another_account_shares_is_kept(gl, monkeypatch):
    monkeypatch.setattr(ee_setup_routes, "_http_get", gl.fixture_get)

    async def twice(call):
        await _pasted("pasted-triager", "glpat-trg-0004", "triager")(call)
        _edit_roles(lambda roles: roles["credentials"].update({"pasted-twin": dict(roles["credentials"]["pasted-triager"])}))
        (ee_creds.secrets_dir() / "pasted-twin").write_text("glpat-trg-0004")

    assert ee_creds.held("glpat-trg-0004") is None
    assert _remove(gl, "pasted-triager", made=(), before=twice)["removed"] is True
    assert ee_creds.held("glpat-trg-0004") == HOST and "pasted-twin" in _roles(gl)["credentials"]


def test_preview_of_the_automation_account_names_no_triage_where_no_triager_is_named(gl):
    out = _remove(gl, preview=True)
    # #568: a repository without a triager of its own triaged nothing as automation
    assert out["stops"] == [
        {"binding": "stand-calc", "project": PROJECT, "as": "automation", "effect": "automation", "then": "owner_login"}]


def test_preview_of_the_automation_account_leaves_triage_out_where_a_triager_is_named(gl):
    out = _remove(gl, made=("automation", "triager"), preview=True)
    assert [s["as"] for s in out["stops"]] == ["automation"]


# ---- strays: other live tokens of the account's name, LISTED and never revoked (issue #70)
#
# "This gateway does not hold it" does not show that this app made it: another
# Kiro Crew bound to a repository of the same group has its own live token of the
# same name, and so may a person. A revoked token cannot be brought back.


@pytest.fixture(autouse=True)
def only_recorded_tokens_are_ever_revoked(request):
    """Every test of this module: the only DELETEs GitLab sees are of a token the
    app itself made (an ID its create answer gave and the account record held),
    or of the token revoking itself. Never one it found by its name."""
    fake = request.getfixturevalue("forge") if "forge" in request.fixturenames else None
    recorded, real = set(), ee_account_record.record_created

    def record_created(ref, *args, **kwargs):
        recorded.add(kwargs.get("token_id"))
        return real(ref, *args, **kwargs)

    with unittest.mock.patch.object(ee_account_record, "record_created", record_created):
        yield
    if fake is None:
        return
    # What this gateway may revoke: an ID its account record held, or one a create answer of the
    # fake gave it. Never a token a test put on GitLab as somebody else's (`not_ours`).
    ours = (recorded | {t["id"] for t in fake.tokens.values()}) - getattr(fake, "not_ours", set())
    for method, path, _body in fake.writes:
        if method == "DELETE" and path != "personal_access_tokens/self":
            assert int(path.rsplit("/", 1)[1]) in ours, path
    for token_id in getattr(fake, "self_revoked", []):  # which token revoked itself
        assert token_id in ours, f"a token that is not the app's revoked itself: {token_id}"


def _stray(gl, token_id=150, name="ee-automation", where="groups/7"):
    """A live token on GitLab of the account's name that this gateway does not hold."""
    value = f"glpat-stray-{token_id:04d}"
    gl.tokens[value] = {"id": token_id, "where": where, "revoked": False, "name": name, "scopes": ["api"],
                        "bot": "group_7_bot_stray", "access_level": 30, "expires_at": "2027-01-01"}
    gl.not_ours = {*getattr(gl, "not_ours", set()), token_id}
    return value


def _live_ids(gl):
    return sorted(t["id"] for t in gl.tokens.values() if not t["revoked"])


WHOSE = pytest.mark.parametrize("whose", ["another Kiro Crew bound to a repository of the same group",
                                          "a person who made it by hand"])


def _not_held(gl, whose):
    """Put a live token of the account's name on GitLab that this gateway does not hold; its ID."""
    if whose.startswith("a person"):
        _stray(gl, 150)
        return 150
    # Another Kiro Crew creates its own ee-automation in the same group, through the same API,
    # with the same person's token. Nothing of it is on this gateway.
    request = urllib.request.Request(
        f"https://{HOST}/api/v4/groups/7/access_tokens", method="POST", headers={"PRIVATE-TOKEN": OP},
        data=json.dumps({"name": "ee-automation", "scopes": ["api"], "access_level": 30, "expires_at": "2027-11-08"}).encode())
    status, raw = gl.send(request)
    made = json.loads(raw)
    assert status in (200, 201) and made["id"] not in {e.get("token_id") for e in ee_account_record.read().values()}
    gl.not_ours = {*getattr(gl, "not_ours", set()), made["id"]}
    return made["id"]


@WHOSE
def test_a_same_named_token_this_gateway_does_not_hold_survives_a_remove(gl, caplog, whose):
    caplog.set_level(logging.DEBUG)

    async def theirs(_call):
        seen.append(_not_held(gl, whose))
        _stray(gl, 151, name="ee-triager")  # another name
        _stray(gl, 152, where="projects/42")  # another place

    seen = []
    out = _remove(gl, before=theirs)
    assert out == {"removed": True, "on_forge": "revoked", "strays": {"checked": True, "found": seen}}
    assert _live_ids(gl) == sorted([*seen, 151, 152])  # only the account's own token (101) is gone
    assert [w[1] for w in gl.writes if w[0] == "DELETE"] == ["groups/7/access_tokens/101"]
    _clean(gl, caplog)


@WHOSE
def test_a_same_named_token_this_gateway_does_not_hold_survives_a_renew(gl, whose):
    async def theirs(_call):
        seen.append(_not_held(gl, whose))

    seen = []
    out = _renew(gl, before=theirs)
    assert out["strays"] == {"checked": True, "found": seen} and out["old_revoked"] is True
    new = ee_account_record.get("stand-automation")["token_id"]
    assert _live_ids(gl) == sorted([*seen, new])
    assert [w[1] for w in gl.writes if w[0] == "DELETE"] == ["groups/7/access_tokens/101"]  # the old one, by its recorded ID


def test_another_app_made_account_of_the_same_name_is_not_listed(gl):
    """Two repositories in one group each have an ee-automation; the record holds both."""
    async def twin(_call):
        _stray(gl, 150)
        ee_account_record.record_created("stand-other", created_by="app", token_id=150)

    assert _remove(gl, before=twin) == {"removed": True, "on_forge": "revoked"}
    assert _live_ids(gl) == [150]


def _pasted_under_the_apps_name(gl, monkeypatch, status=200):
    """A token the person made by hand, named ee-automation, and pasted as the triager: GitLab's ID 150."""
    def http_get(url, headers):
        if headers.get("PRIVATE-TOKEN") != "glpat-trg-0004":
            return gl.http_get(url, headers)
        if url.endswith("/personal_access_tokens/self"):
            if status != 200:
                raise urllib.error.HTTPError(url, status, "No", {}, None)
            return 200, {}, json.dumps({"id": 150, "scopes": ["api"], "expires_at": "2027-01-01"}).encode()
        return gl.fixture_get(url, headers)

    async def pasted(call):
        monkeypatch.setattr(ee_setup_routes, "_http_get", gl.fixture_get)
        await _pasted("pasted-triager", "glpat-trg-0004", "triager")(call)
        monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)
        _stray(gl, 150)

    return pasted


def test_a_pasted_token_this_app_holds_is_not_listed_as_one_it_does_not_hold(gl, monkeypatch):
    out = _remove(gl, before=_pasted_under_the_apps_name(gl, monkeypatch))
    assert out == {"removed": True, "on_forge": "revoked"} and _live_ids(gl) == [150]


def test_when_the_apps_accounts_cannot_be_told_apart_the_token_is_listed_and_left(gl, monkeypatch):
    out = _remove(gl, before=_pasted_under_the_apps_name(gl, monkeypatch, status=403))
    # the answer says that a token this app holds may be among them
    assert out == {"removed": True, "on_forge": "revoked",
                   "strays": {"checked": True, "found": [150], "held_known": False}}
    assert _live_ids(gl) == [150]


def test_a_failed_list_changes_nothing(gl):
    async def no_list(_call):
        _stray(gl, 150)
        gl.list_status = 403

    out = _remove(gl, before=no_list)
    assert out == {"removed": True, "on_forge": "revoked", "strays": {"checked": False, "found": []}}
    assert _live_ids(gl) == [150] and "stand-automation" not in _roles(gl)["credentials"]
    assert [w[1] for w in gl.writes if w[0] == "DELETE"] == ["groups/7/access_tokens/101"]


def test_a_failed_list_does_not_fail_a_renew(gl):
    async def no_list(_call):
        _stray(gl, 150)
        gl.list_status = 500

    out = _renew(gl, before=no_list)
    assert out["strays"] == {"checked": False, "found": []} and out["old_revoked"] is True
    assert 150 in _live_ids(gl)


def test_a_failed_remove_lists_nothing(gl):
    async def refused(_call):
        _stray(gl, 150)
        gl.revoke_status, gl.self_status = 403, 403

    out = _remove(gl, status=502, before=refused)
    assert out["revoked"] == "no" and "strays" not in out and _live_ids(gl) == [101, 150]
    assert not [g for g in gl.gets if "access_tokens?" in g]


def test_a_pasted_account_is_removed_without_listing_tokens(gl, monkeypatch):
    monkeypatch.setattr(ee_setup_routes, "_http_get", gl.fixture_get)
    out = _remove(gl, "pasted-triager", made=(), before=_pasted("pasted-triager", "glpat-trg-0004", "triager"))
    assert out == {"removed": True, "on_forge": "none"} and not [g for g in gl.gets if "access_tokens" in g]


def test_a_pasted_token_stored_under_the_account_itself_is_left_alone(gl, monkeypatch):
    """The secret was swapped by hand for a token of the app's name in the same group: only forgotten."""
    async def swapped(_call):
        (ee_creds.secrets_dir() / "stand-automation").write_text("glpat-auto-0002")
        _stray(gl, 999)

    def http_get(url, headers):
        if headers.get("PRIVATE-TOKEN") != "glpat-auto-0002":
            return gl.http_get(url, headers)
        if url.endswith("/personal_access_tokens/self"):
            return 200, {}, json.dumps({"id": 999, "scopes": ["api"], "expires_at": "2027-01-01"}).encode()
        return gl.fixture_get(url, headers)

    monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)
    monkeypatch.setitem(base.BOTS, "glpat-auto-0002", ("group_7_bot_ffff", "ee-automation"))
    out = _remove(gl, before=swapped)
    assert out == {"removed": True, "on_forge": "none", **_left(101)}
    assert _live_ids(gl) == [101, 999] and not [w for w in gl.writes if w[0] == "DELETE"]


def test_a_token_on_a_later_page_of_the_list_is_found(gl):
    async def paged(_call):
        _stray(gl, 150)
        gl.page_size = 1

    out = _remove(gl, before=paged)
    assert out["strays"] == {"checked": True, "found": [150]} and _live_ids(gl) == [150]
    assert len([g for g in gl.gets if g.startswith("groups/7/access_tokens?")]) == 2


def test_a_list_that_does_not_end_is_not_called_checked(gl, monkeypatch):
    async def endless(_call):
        _stray(gl, 150)
        real = gl.http_get

        def http_get(url, headers):
            status, answered, raw = real(url, headers)
            return status, ({"x-next-page": "2"} if "/access_tokens?" in url else answered), raw

        monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)

    out = _remove(gl, before=endless)
    assert out["strays"] == {"checked": False, "found": []} and _live_ids(gl) == [150]


def test_the_module_has_no_revoke_by_name():
    """Every DELETE it sends names a token by an ID the account record held (or the
    create answer of the same call gave), or is the token revoking itself."""
    source = Path(ee_account_manage.__file__).read_text()
    deletes = [line.strip() for line in source.splitlines() if 'forge_write("DELETE"' in line]
    assert len(deletes) == 3 and source.count("forge_write(") == 3, deletes  # no other write to the forge at all
    by_recorded_id = [d for d in deletes if "access_tokens/{int(old_id)}" in d or "access_tokens/{int(entry['token_id'])}" in d]
    itself = [d for d in deletes if "/api/v4/personal_access_tokens/self" in d]
    assert len(by_recorded_id) == 2 and len(itself) == 1
    # the fifth revoke is the create helper's, of the ID the create answer just gave
    assert source.count("create._revoke(plan, new_id)") == 1 and source.count("_revoke(") == 1
    listing = source[source.index("def _token_list("):source.index("def _what(")]
    assert "forge_write" not in listing and "_revoke" not in listing


def test_a_dead_secret_and_a_changed_record_revoke_nothing_in_another_place(gl):
    """The token cannot be asked where it lives; the record (a file other sessions can write) is not believed."""
    async def tampered(_call):
        (ee_creds.secrets_dir() / "stand-automation").write_text("glpat-dead-0009")
        _tamper_record(login="group_9_bot_evil")
        path = ee_account_record.path()
        doc = json.loads(path.read_text())
        doc["refs"]["stand-automation"]["token_id"] = 777
        path.write_text(json.dumps(doc))

    out = _remove(gl, before=tampered)
    assert out == {"removed": True, "on_forge": "none", **_left(777, "groups/9"),
                   "strays": {"checked": False, "found": []}}  # nor is anything listed there
    assert not [w for w in gl.writes if w[0] == "DELETE"] and not [g for g in gl.gets if "groups/9/access" in g]


def test_a_record_changed_to_call_a_pasted_personal_token_the_apps_does_not_make_it_revoke_itself(gl, monkeypatch):
    """The app makes group and project access tokens only: a token whose login on GitLab is not such
    a bot's is not one it made, whatever the record says. A pasted token is only forgotten."""
    def http_get(url, headers):
        if headers.get("PRIVATE-TOKEN") == "glpat-trg-0004" and url.endswith("/personal_access_tokens/self"):
            return 200, {}, json.dumps({"id": 150, "scopes": ["api"], "expires_at": "2027-01-01"}).encode()
        return gl.fixture_get(url, headers)

    async def pasted_then_tampered(call):
        await _pasted("pasted-triager", "glpat-trg-0004", "triager")(call)
        ee_account_record.record_created("pasted-triager", created_by="app", token_id=150)

    monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)
    out = _remove(gl, "pasted-triager", made=(), before=pasted_then_tampered)
    assert (out["removed"], out["on_forge"], out["left_token_id"]) == (True, "none", 150)
    assert not [w for w in gl.writes if w[0] == "DELETE"] and not gl.self_revoked


# ---- a GitLab behind single sign-on (`via`, ee_via): every call of this page goes to the forge's local sign-in proxy


def test_every_account_call_of_a_forge_with_via_goes_to_its_proxy(gl):
    """Plan, create, the account's own check, renew, the list of same-named tokens with this
    gateway's own token IDs, and the login read: the fake GitLab answers at the proxy's address
    only (`Forge.base`), so one call sent to `https://<host>` fails the test."""
    from kirocrew_ee.issue_radar.backend import ee_repo_state

    via = "http://127.0.0.1:9"  # nothing is sent: the fake stands in for the HTTP helpers

    async def flow(call):
        await _connected(call)
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST, "roles": {"operator": "stand-operator"},
                                            "via": via})
        gl.base = via
        gl.gets.clear()
        plan = await call("POST", "/accounts/plan", {"binding": "stand-calc"})
        planned = list(gl.gets)
        await call("POST", "/accounts/create", {"binding": "stand-calc", "role": "automation"})
        _stray(gl, 150)
        renewed = await call("POST", "/accounts/stand-automation/renew", {})
        roles = ee_creds.load_roles()
        return plan, planned, renewed, ee_repo_state._login_of_ref(roles, roles["forges"]["stand"], "stand-automation")

    plan, planned, renewed, login = run(flow)
    assert plan["can_create"] is True and "user" in planned and f"projects/{PROJECT}" in planned  # `_plan` read GitLab
    assert renewed["old_revoked"] is True and renewed["strays"] == {"checked": True, "found": [150]}  # `_renew`, `_strays`
    assert [g for g in gl.gets if g.startswith("groups/7/access_tokens?")]  # the list `_strays` reads
    assert gl.gets.count("personal_access_tokens/self") >= 3  # the account's check, `_renew`, `_held_tokens_ids`
    assert login == "group_7_bot_0003"  # `_login_of_ref`: the renewed token's bot (the third token on the fake)
    assert [w[0] for w in gl.writes] == ["POST", "POST", "DELETE"]  # create, the renewal, the old token revoked
    assert _roles(gl)["forges"]["stand"]["via"] == via
