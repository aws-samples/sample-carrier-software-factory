"""A stored token stays on its host (security reviews of ``POST /forges/allow-host``).

Once a GitLab address can be allowed from the page, whoever holds the owner's
dashboard session could otherwise allow a host of their own and have secrets sent
to it. The rules tested here (``ee_creds._hold_to_host``):

* a token is held to ONE host: the one it was typed for (``store_secret`` with
  ``forge``), else the first it was used on; ``credential-hosts.json`` next to
  ``roles.json``, keyed by the token's hash;
* a host that was allowed from the page never gets a first use: only tokens typed
  for it. So a reference pointed at Kiro Crew's vault, the keychain, the
  environment, AWS or a never-used secret sends nothing there;
* ``PUT /forges``, ``PUT /bindings`` and ``ee-config apply`` refuse a move early.

None of these tests needs ``POST /forges/allow-host``: a host "allowed from the
page" is made with ``ee_creds.typed_only``, which is what the route calls
(``test_ee_allow_host`` checks that it does).
"""

from __future__ import annotations

import json
import threading

import pytest

from kirocrew_ee.issue_radar.backend import ee_creds, ee_setup_routes, gitlab_client

from .test_ee_config import cfg  # noqa: F401 - fixture
from .test_ee_config import run as run_config
from .test_ee_setup_routes import HOST, _setup_stand, gw, run  # noqa: F401 - fixture

EVIL = "gitlab.attacker.example"   # allowed from the page (marked)
OTHER = "gitlab.other.test"        # allowed in a terminal (not marked)
STAND_ROLES = {"operator": "stand-operator", "automation": "stand-automation"}
NOT_FOR = "credential_not_for_forge"


@pytest.fixture
def sent(gw, monkeypatch):  # noqa: F811
    """Every forge call made to a host other than the stand's, as ``(where, what)``."""
    seen: list[tuple[str, str]] = []
    glab, http = gitlab_client._glab_api, ee_setup_routes._http_get

    def glab_api(path, *, host, **kw):
        if host != HOST:
            seen.append((host, path))
        return glab(path, host=host, **kw)

    def http_get(url, headers):
        if f"//{HOST}/" not in url:
            seen.append((url, "PRIVATE-TOKEN" if "PRIVATE-TOKEN" in headers else "no token"))
        return http(url, headers)

    monkeypatch.setattr(gitlab_client, "_glab_api", glab_api)
    monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)
    return seen


def _hosts(monkeypatch, *more, marked=()):
    """Allow *more* hosts beside the stand's; *marked* ones as the page would."""
    monkeypatch.setattr(gitlab_client, "allowed_hosts", lambda: frozenset({HOST, *more, *marked}))
    for host in marked:
        ee_creds.typed_only(host)


def _record() -> dict:
    return json.loads(ee_creds.roles_path().with_name(ee_creds.HOSTS_FILE).read_text())


def test_the_two_call_attack_sends_no_token_to_the_new_host(gw, sent, monkeypatch):  # noqa: F811
    """allow-host, then PUT /forges with the new host and the same accounts; and the
    ways round the first refusal (unassign first, a second name for the same
    secret, a binding on a new forge)."""

    async def flow(call):
        await _setup_stand(call)
        _hosts(monkeypatch, marked=[EVIL])  # what POST /forges/allow-host does
        codes = []
        # 1. the attack as reported: the same forge, the same accounts, the new host
        out = await call("PUT", "/forges/stand", {"kind": "gitlab", "host": EVIL, "roles": STAND_ROLES}, status=400)
        codes.append(out["error"])
        # 2. take the accounts off the forge first, then name them on a forge at the new host
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST})
        out = await call("PUT", "/forges/evil", {"kind": "gitlab", "host": EVIL, "roles": STAND_ROLES}, status=400)
        codes.append(out["error"])
        # 3. an empty forge at the new host is fine; verifying a stored token against it is not
        await call("PUT", "/forges/evil", {"kind": "gitlab", "host": EVIL})
        out = await call("POST", "/credentials/stand-operator/verify", {"forge": "evil"}, status=400)
        codes.append(out["error"])
        # 4. a second reference to the merger's secret file, verified against the new host
        merger_file = ee_creds.load_roles()["credentials"]["stand-merger"]["path"]
        await call("PUT", "/credentials/alias", {"kind": "file", "path": merger_file})
        out = await call("POST", "/credentials/alias/verify", {"forge": "evil"}, status=400)
        codes.append(out["error"])
        # 5. a binding on the new forge that names the stand's merger
        out = await call("PUT", "/bindings/evil-calc", {"forge": "evil", "project": "ee-probe/calc",
                                                        "roles": {"merger": "stand-merger"}}, status=400)
        codes.append(out["error"])
        return codes, (await call("GET", "/forges"))["forges"]

    codes, forges = run(flow)
    assert codes == [NOT_FOR] * 5
    assert forges["stand"]["host"] == HOST and forges["evil"]["roles"] == {}
    assert sent == [], "a stored token left for the new host"
    assert _record()["typed_only"] == [EVIL] and set(_record()["hosts"].values()) <= {HOST}


SECRET = "glpat-boss-0006"  # the fake forge would accept it: a leak answers 200, not 401


@pytest.mark.parametrize("kind,spec", [
    ("crew-vault", {"kind": "crew-vault", "name": "SOME_OTHER_PRODUCT_KEY"}),
    ("keychain", {"kind": "keychain", "service": "another-app", "account": "me"}),
    ("env", {"kind": "env", "name": "OTHER_PRODUCT_API_KEY"}),
    ("aws-secretsmanager", {"kind": "aws-secretsmanager", "secret_id": "prod/db", "region": "eu-west-1"}),
    ("file", None),          # a bare path to a secret the app stored and never used
    ("typed", None),         # a token typed here, for no forge, never used
    ("private-key", None),   # a GitHub App's private key
    ("redmine-key", None),   # a Redmine key
])
def test_a_secret_with_no_hold_is_not_sent_to_a_host_allowed_from_the_page(gw, sent, monkeypatch, kind, spec):  # noqa: F811
    """Security review M2, the four calls: allow a host, an empty forge on it, a
    reference to a secret that is no token of that host, verify. Nothing is sent."""
    _hosts(monkeypatch, marked=[EVIL])
    monkeypatch.setattr(ee_creds, "_read_crew_vault", lambda ref, spec: SECRET)
    monkeypatch.setattr(ee_creds, "_read_keychain", lambda ref, spec: SECRET)
    monkeypatch.setattr(ee_creds, "_aws_token", lambda ref, spec: ee_creds.Token(SECRET, "aws-secretsmanager"))
    monkeypatch.setenv("OTHER_PRODUCT_API_KEY", SECRET)
    from kirocrew_ee.issue_radar.backend import redmine_tracker

    async def flow(call):
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST})
        await call("PUT", "/forges/x", {"kind": "gitlab", "host": EVIL})
        if spec is not None:
            await call("PUT", "/credentials/grab", spec)
        elif kind == "file":
            await call("POST", "/credentials/unused/secret", {"value": SECRET})
            path = ee_creds.load_roles()["credentials"]["unused"]["path"]
            await call("PUT", "/credentials/grab", {"kind": "file", "path": path})
        else:
            await call("POST", "/credentials/grab/secret", {"value": SECRET})
        if kind == "private-key":
            await call("PUT", "/credentials/an-app", {"kind": "github-app", "app_id": 1, "installation_id": 2,
                                                      "private_key": "grab"})
        if kind == "redmine-key":
            monkeypatch.setattr(redmine_tracker, "load_bindings", lambda: {"ee-probe/calc": {"keys": {"operator": "grab"}}})
        verify = await call("POST", "/credentials/grab/verify", {"forge": "x"}, status=400)
        named = await call("PUT", "/forges/x", {"kind": "gitlab", "host": EVIL, "roles": {"automation": "grab"}}, status=400)
        bound = await call("PUT", "/bindings/x-calc", {"forge": "x", "project": "ee-probe/calc",
                                                       "roles": {"merger": "grab"}}, status=400)
        return verify, named, bound

    verify, named, bound = run(flow)
    assert verify["error"] == named["error"] == bound["error"] == NOT_FOR
    assert sent == [], "a secret left for the host that was allowed from the page"
    assert SECRET not in json.dumps([verify, named, bound])
    if kind in ("crew-vault", "keychain", "env", "aws-secretsmanager"):
        # The sentence says what a person with such a secret does.
        assert "allowed in a terminal" in verify["message"] and EVIL in verify["message"]
    assert _record()["hosts"] == {}, "a refused call recorded a first host"


def test_a_token_typed_for_the_new_host_works_there_and_only_there(gw, sent, monkeypatch):  # noqa: F811
    import kiro_crew.config.paths as paths

    _hosts(monkeypatch, marked=[EVIL])
    data_home = gw.tmp / "kc-home"
    data_home.mkdir()
    monkeypatch.setattr(paths, "config_dir", lambda: data_home)

    async def flow(call):
        await _setup_stand(call)
        await call("PUT", "/forges/new", {"kind": "gitlab", "host": EVIL})
        await call("POST", "/credentials/new-operator/secret", {"value": "glpat-boss-0006", "forge": "new"})
        who = await call("POST", "/credentials/new-operator/verify", {"forge": "new"})
        # The merger's token goes into Kiro Crew's vault, typed for this forge: it works too.
        await call("POST", "/credentials/new-merger/secret",
                   {"value": "glpat-twin-0007", "vault": "IR_EE_NEW_MERGER", "forge": "new"})
        merger = await call("POST", "/credentials/new-merger/verify", {"forge": "new"})
        forge = await call("PUT", "/forges/new", {"kind": "gitlab", "host": EVIL, "roles": {"operator": "new-operator"}})
        binding = await call("PUT", "/bindings/new-calc", {"forge": "new", "project": "acme/billing",
                                                           "roles": {"merger": "new-merger"}})
        back = await call("POST", "/credentials/new-operator/verify", {"forge": "stand"}, status=400)
        missing = await call("POST", "/credentials/y/secret", {"value": "v", "forge": "nowhere"}, status=404)
        return who, merger, forge, binding, back, missing

    who, merger, forge, binding, back, missing = run(flow)
    assert who["login"] == "ee-crew-boss" and merger["login"] == "ee-merger"
    assert forge["roles"] == {"operator": "new-operator"} and binding["connected"] is True
    assert back["error"] == NOT_FOR and EVIL in back["message"]  # names the address the token is held to
    assert missing["error"] == "forge_not_found"
    assert sent and all(EVIL in where for where, _ in sent)  # its own tokens did go to its own host


def test_a_secret_kept_elsewhere_still_works_on_a_host_allowed_in_a_terminal(gw, sent, monkeypatch):  # noqa: F811
    _hosts(monkeypatch, OTHER)
    monkeypatch.setattr(ee_creds, "_read_crew_vault", lambda ref, spec: SECRET)

    async def flow(call):
        await call("PUT", "/forges/second", {"kind": "gitlab", "host": OTHER})
        await call("PUT", "/credentials/second-merger", {"kind": "crew-vault", "name": "IR_EE_SECOND_MERGER"})
        who = await call("POST", "/credentials/second-merger/verify", {"forge": "second"})
        return who, await call("PUT", "/forges/second", {"kind": "gitlab", "host": OTHER,
                                                         "roles": {"automation": "second-merger"}})

    who, forge = run(flow)
    assert who["login"] == "ee-crew-boss" and forge["roles"] == {"automation": "second-merger"}
    assert _record()["hosts"] and set(_record()["hosts"].values()) == {OTHER}  # held by its first use


def test_a_token_pasted_against_the_wrong_address_is_entered_again_for_the_right_one(gw, monkeypatch):  # noqa: F811
    """General review must-fix 1. The wrong host rejects the token and keeps the
    hold (a host the caller controls could answer 401 on purpose); entering the
    token again for the right forge is what moves it."""
    _hosts(monkeypatch, OTHER)
    import urllib.error

    http = ee_setup_routes._http_get

    def http_get(url, headers):  # OTHER knows none of the stand's tokens
        if OTHER in url:
            raise urllib.error.HTTPError(url, 401, "Unauthorized", {}, None)
        return http(url, headers)

    monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)

    async def flow(call):
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST})
        await call("PUT", "/forges/second", {"kind": "gitlab", "host": OTHER})
        await call("POST", "/credentials/stand-operator/secret", {"value": "glpat-op-0001"})
        wrong = await call("POST", "/credentials/stand-operator/verify", {"forge": "second"}, status=400)
        held = await call("POST", "/credentials/stand-operator/verify", {"forge": "stand"}, status=400)
        await call("POST", "/credentials/stand-operator/secret", {"value": "glpat-op-0001", "forge": "stand"})
        return wrong, held, await call("POST", "/credentials/stand-operator/verify", {"forge": "stand"})

    wrong, held, right = run(flow)
    assert wrong["error"] == "credential_rejected"
    assert held["error"] == NOT_FOR
    # The sentence names the address the token is held to and the way forward.
    assert OTHER in held["message"] and f"enter it again for {HOST}" in held["message"]
    assert right["login"] == "ee-operator"


def test_a_connect_to_an_address_allowed_from_the_page_takes_the_token_typed_in_it(gw, sent, monkeypatch):  # noqa: F811
    """``POST /repos/connect`` stores the operator's token for the forge it makes,
    so the token is held to that address and the connect works there."""
    _hosts(monkeypatch, marked=[EVIL])

    async def flow(call):
        return await call("POST", "/repos/connect", {"url": f"https://{EVIL}/acme/billing",
                                                     "operator_token": "glpat-boss-0006"})

    out = run(flow)
    assert out["repo"]["host"] == EVIL
    assert ee_creds.held("glpat-boss-0006") == EVIL


def test_a_failed_connect_puts_a_tokens_hold_back(gw, monkeypatch):  # noqa: F811
    """A token of the stand pasted into a connect for another address: that address
    rejects it, the connect is undone, and the token still works on the stand."""
    _hosts(monkeypatch, OTHER)
    import urllib.error

    http = ee_setup_routes._http_get

    def http_get(url, headers):  # OTHER knows none of the stand's tokens
        if OTHER in url:
            raise urllib.error.HTTPError(url, 401, "Unauthorized", {}, None)
        return http(url, headers)

    monkeypatch.setattr(ee_setup_routes, "_http_get", http_get)

    async def flow(call):
        await _setup_stand(call)
        assert ee_creds.held("glpat-op-0001") == HOST  # the stand's operator, used by its connect
        refused = await call("POST", "/repos/connect", {"url": f"https://{OTHER}/acme/billing",
                                                        "operator_token": "glpat-op-0001"}, status=400)
        return refused, await call("POST", "/credentials/stand-operator/verify", {"forge": "stand"})

    refused, still = run(flow)
    assert refused["error"] == "credential_rejected"
    assert ee_creds.held("glpat-op-0001") == HOST and still["login"] == "ee-operator"


def test_a_forge_with_accounts_does_not_change_its_host(gw, sent, monkeypatch):  # noqa: F811
    _hosts(monkeypatch, OTHER)

    async def flow(call):
        await _setup_stand(call)
        moved = await call("PUT", "/forges/stand", {"kind": "gitlab", "host": OTHER, "roles": STAND_ROLES}, status=400)
        # Without its own roles the forge still has the binding's triager, merger and crew.
        bare = await call("PUT", "/forges/stand", {"kind": "gitlab", "host": OTHER}, status=400)
        same = await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST, "roles": STAND_ROLES})
        return moved, bare, same

    moved, bare, same = run(flow)
    assert moved["error"] == bare["error"] == NOT_FOR
    assert "tokens from one address do not work on another" in moved["message"] and OTHER in moved["message"]
    assert same["host"] == HOST and sent == []


def test_a_new_forge_does_not_name_an_account_of_another_host(gw, sent, monkeypatch):  # noqa: F811
    _hosts(monkeypatch, OTHER)

    async def flow(call):
        await _setup_stand(call)
        role = await call("PUT", "/forges/second", {"kind": "gitlab", "host": OTHER,
                                                    "roles": {"automation": "stand-automation"}}, status=400)
        fallback = await call("PUT", "/forges/second", {"kind": "gitlab", "host": OTHER,
                                                        "fallback": "stand-merger"}, status=400)
        return role, fallback, (await call("GET", "/forges"))["forges"]

    role, fallback, forges = run(flow)
    assert role["error"] == fallback["error"] == NOT_FOR
    assert HOST in role["message"] and "second" not in forges and sent == []


def test_a_second_repository_on_the_same_host_reuses_the_accounts(gw, sent):  # noqa: F811
    async def flow(call):
        first = await _setup_stand(call)
        second = await call("PUT", "/bindings/stand-other", {
            "forge": "stand", "project": "ee-probe/other",
            "roles": {"triager": "stand-triager", "merger": "stand-merger"}, "humans": ["ee-operator"]})
        return first, second

    first, second = run(flow)
    assert first["connected"] is True and second["connected"] is True and sent == []


def test_naming_an_account_records_nothing_and_a_refused_change_neither(gw, monkeypatch):  # noqa: F811
    """Security review N2: a hold is made by typing or by a real use, never by a
    dry run or a change that is refused."""
    _hosts(monkeypatch, OTHER)

    async def flow(call):
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST})
        await call("PUT", "/forges/second", {"kind": "gitlab", "host": OTHER})
        await call("POST", "/credentials/spare/secret", {"value": "glpat-trg-0004"})
        await call("PUT", "/forges/second", {"kind": "gitlab", "host": OTHER, "roles": {"triager": "spare"}})
        await call("PUT", "/bindings/b", {"forge": "second", "project": "not a project", "roles": {"merger": "spare"}},
                   status=400)

    run(flow)
    assert _record()["hosts"] == {}


def test_an_upgraded_install_records_on_first_use_and_then_holds(gw, monkeypatch):  # noqa: F811
    """A role store from before this change has no record: the first use by the
    gateway (a step, a poll, the shim) records the host, and the setup routes keep
    accepting the forge as it is."""
    _hosts(monkeypatch, OTHER)
    run(_setup_stand)
    record = ee_creds.roles_path().with_name(ee_creds.HOSTS_FILE)
    record.unlink()  # as after the upgrade
    assert ee_creds.token("stand-merger", for_host=HOST).value == "glpat-mrg-0005"
    assert list(_record()["hosts"].values()) == [HOST]
    with pytest.raises(ee_creds.CredentialError) as refused:
        ee_creds.token("stand-merger", for_host=OTHER)
    assert refused.value.code == NOT_FOR and HOST in refused.value.message

    async def flow(call):
        return await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST, "roles": STAND_ROLES})

    assert run(flow)["host"] == HOST


def test_a_shim_that_cannot_write_the_record_still_works_and_still_obeys_it(gw, monkeypatch):  # noqa: F811
    _hosts(monkeypatch, OTHER)
    run(_setup_stand)
    ee_creds.token("stand-merger", for_host=HOST)  # the gateway recorded this one
    before = _record()

    def read_only(*_a, **_kw):
        raise PermissionError("read-only for a crew")

    monkeypatch.setattr(ee_creds, "_write_private", read_only)
    assert ee_creds.token("stand-triager", for_host=HOST).value == "glpat-trg-0004"  # not recorded, still given
    with pytest.raises(ee_creds.CredentialError) as refused:
        ee_creds.token("stand-merger", for_host=OTHER)
    assert refused.value.code == NOT_FOR and _record() == before


def test_a_damaged_record_refuses_every_token(gw):  # noqa: F811
    run(_setup_stand)
    ee_creds.roles_path().with_name(ee_creds.HOSTS_FILE).write_text("{ not json")

    async def flow(call):
        return await call("POST", "/credentials/stand-automation/verify", {"forge": "stand"}, status=400)

    broken = run(flow)
    assert broken["error"] == "credential_unreadable" and ee_creds.HOSTS_FILE in broken["message"]


def test_the_record_holds_no_token_and_no_reference_name_and_is_private(gw):  # noqa: F811
    async def flow(call):
        await _setup_stand(call)
        for ref in ("stand-automation", "stand-triager", "stand-merger", "stand-crew-alpha"):
            await call("POST", f"/credentials/{ref}/verify", {"forge": "stand"})

    run(flow)
    path = ee_creds.roles_path().with_name(ee_creds.HOSTS_FILE)
    text = path.read_text()
    assert "glpat-" not in text and "stand-" not in text
    assert path.stat().st_mode & 0o777 == 0o600
    assert len(_record()["hosts"]) == 5 and set(_record()["hosts"].values()) == {HOST}
    assert not path.with_name(path.name + ".lock").exists()


def test_writers_at_the_same_moment_lose_no_entry(tmp_path):
    """Security review N1: the record is read, changed and written under a lock."""
    roles_file = tmp_path / "roles.json"

    def writer(n):
        for i in range(25):
            ee_creds.hold(f"value-{n}-{i}", "gitlab.example.com", roles_file)

    threads = [threading.Thread(target=writer, args=(n,)) for n in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(json.loads(roles_file.with_name(ee_creds.HOSTS_FILE).read_text())["hosts"]) == 100


def test_a_github_app_token_goes_to_github_only(tmp_path):
    roles_file = tmp_path / "roles.json"
    with pytest.raises(ee_creds.CredentialError) as refused:
        ee_creds._hold_to_host("app", "github-app", "ghs_x", "gitlab.example.com", roles_file)
    assert refused.value.code == NOT_FOR
    ee_creds._hold_to_host("app", "github-app", "ghs_x", "github.com", roles_file)
    assert not roles_file.with_name(ee_creds.HOSTS_FILE).exists()  # an hourly token is not recorded


def test_a_config_that_moves_a_forge_with_accounts_is_refused(gw, cfg, monkeypatch):  # noqa: F811
    _hosts(monkeypatch, OTHER)

    async def flow(call):
        first = await call("POST", "/config/apply", {"path": str(cfg.path)})
        cfg.path.write_text(cfg.path.read_text().replace(f"host: {HOST}", f"host: {OTHER}"))
        plan = await call("POST", "/config/plan", {"path": str(cfg.path)})
        return first, plan, await call("POST", "/config/apply", {"path": str(cfg.path)})

    first, plan, moved = run_config(flow)
    assert not [c for c in first["changes"] if c["op"] == "error"]
    assert NOT_FOR in [w["code"] for w in plan["warnings"]]  # the plan already says so
    errors = [c for c in moved["changes"] if c["op"] == "error"]
    assert [(c["kind"], c["error"]) for c in errors] == [("forge", NOT_FOR)]
    assert ee_creds.load_roles()["forges"]["stand"]["host"] == HOST
