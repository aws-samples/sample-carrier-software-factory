"""Repository connect, backend tasks B5-B7: who approves merges, merging on/off,
the stored access check and ``GET /repos/state``.

The state fixtures reproduce the approved mockup views 2, 8, 9, 10, 11 and 12
(``northwind/storefront``, ``northwind/mobile-api``, ``platform/billing``,
``northwind/docs-site``): the lines, their states and the "N left" of the rail.
"""

from __future__ import annotations

import asyncio
import json
import os
import socket
import stat
import subprocess

import pytest

from kirocrew_ee.issue_radar.backend import (
    crew_store,
    ee_creds,
    ee_gateway,
    ee_merger,
    ee_merger_report,
    ee_needs_you,
    ee_repo_state,
    ee_setup_routes,
    ee_steps,
    gitlab_client,
    store,
)
from kirocrew_ee.issue_radar.backend import ee_account_record as record

from .test_ee_setup_routes import HOST, SECRETS, _setup_stand, gw, run  # noqa: F401 - gw is a fixture
from .test_merger import HEAD, JENKINS_OK, RULES, FakeGitLab
from .test_merger import _ctx as step_ctx
from .test_merger import _run as run_step
from .test_merger import HOST as MHOST
from .test_merger import _roles as merger_roles

KEYS = ["account", "role_accounts", "crews", "access_check", "approvers", "merging"]
#: The app's own reading of the factory, which the ``app_data`` fixture replaces for bound repositories.
FACTORY_STATE = ee_repo_state.factory_state
READ_AND_INSTALLED = {"state": "installed", "read_here": True, "config": "ok", "merger_file": "ok", "missing": [],
                      "unreadable": [], "merger_step": "factory", "steps": ["merger"], "stopped_by": []}
ROLE_REFS = {"operator": "op", "automation": "auto", "triager": "trg", "merger": "mrg"}


#: The mark of a release before #568 (built in two parts, so the code has no such word).
MARK = "not-" "on-this-gateway"


@pytest.fixture
def app_data(tmp_path, monkeypatch):
    """This gateway's app data (steps.json, verify/, own-logins.json) in tmp."""
    data = tmp_path / "app-data"
    data.mkdir()
    monkeypatch.setattr(ee_steps, "_data_dir", lambda: data)
    monkeypatch.setattr(ee_merger, "_past_logins_path", lambda: data / "own-logins.json")
    monkeypatch.setattr(ee_gateway, "_cache", None)
    # The bound repositories of these fixtures have no step or the built-in merger, and neither is ever
    # called set up (nothing reads the first; the second does not use the factory's merger). They stand
    # for repositories this gateway has read, with the factory in them and its merger as their step. A
    # repository without a binding gets the app's own reading; so do the tests of the factory's line and
    # of the tile, which put it back for every repository.
    monkeypatch.setattr(ee_repo_state, "factory_state",
                        lambda steps, bid: dict(READ_AND_INSTALLED) if bid else FACTORY_STATE(steps, bid))
    ee_merger._warned.clear()
    return data


# ------------------------------------------------------------ GET /repos/state


class Stand:
    """A role store written straight to ``roles.json``, with fake repositories and crews."""

    def __init__(self, tmp_path, monkeypatch):
        self.dir = tmp_path / "s"
        self.dir.mkdir()
        self.roles = {"secret_dirs": [str(self.dir)], "credentials": {}, "bindings": {},
                      "forges": {"nw": {"kind": "gitlab", "host": HOST, "roles": {}}}}
        self.repos: list[dict] = []
        self.crews: dict[tuple[str, str], list[dict]] = {}
        monkeypatch.setattr(store, "list_connected_repos", lambda: [dict(r) for r in self.repos])
        monkeypatch.setattr(ee_repo_state, "_crews", lambda entry: self.crews.get((entry["owner"], entry["repo"]), []))

    def cred(self, ref):
        (self.dir / ref).write_text(f"tok-{ref}")
        os.chmod(self.dir / ref, 0o600)
        self.roles["credentials"][ref] = {"kind": "file", "path": str(self.dir / ref)}
        return ref

    def forge_roles(self, *roles):
        self.roles["forges"]["nw"]["roles"] = {r: self.cred(ROLE_REFS[r]) for r in roles}

    def repo(self, project, *, binding=True, **fields):
        owner, name = project.split("/")
        self.repos.append({"provider": "gitlab", "host": HOST, "owner": owner, "repo": name})
        if binding:
            self.roles["bindings"][name] = {"forge": "nw", "project": project, "roles": {}, "crews": {}, **fields}

    def crew(self, project, cid, name, ref=None):
        self.crews.setdefault(tuple(project.split("/")), []).append({"id": cid, "name": name})
        if ref:
            self.roles["bindings"][project.split("/")[1]]["crews"][cid] = self.cred(ref)

    def save(self):
        ee_creds.save_roles(self.roles)

    def checked(self, bid, *, warnings=(), problems=(), logins=None):
        """Store an access check of *bid* as ``POST /bindings/{id}/verify`` would."""
        self.save()
        binding = self.roles["bindings"][bid]
        refs = {**self.roles["forges"]["nw"]["roles"], **{f"crew:{c}": r for c, r in binding["crews"].items()}}
        entries = [{"role": role, "ref": ref, "login": (logins or {}).get(role, f"ee-{ref}"), "expires_at": "2027-01-01"}
                   for role, ref in refs.items()]
        ee_repo_state.save_verify(ee_creds.load_roles(), {
            "binding": bid, "ok": not problems, "roles": entries,
            "problems": [{"code": c, "role": "merger", "detail": c} for c in problems],
            "warnings": [{"code": c, "role": "merger", "detail": c} for c in warnings]})
        ee_merger.record_ref_logins(HOST, {e["ref"]: e["login"] for e in entries if e["role"] != "operator"})


@pytest.fixture
def stand(gw, app_data, tmp_path, monkeypatch):  # noqa: F811
    return Stand(tmp_path, monkeypatch)


def factory_read(bid):
    """What a step run keeps from its checkout of a repository that has the factory."""
    ee_needs_you._keep_facts(bid, {**(ee_needs_you._facts(bid) or {"version": 1}),
                                   "factory": {"config": "ok", "merger": "ok"},
                                   "decides": {"humans": ["maria.keller"], "automerge": [], "triager": [],
                                               "feature_branches": "feature/*"}})


def _state(project):
    owner, name = project.split("/")
    (row,) = [r for r in ee_repo_state.repos_state()["repos"] if (r["owner"], r["repo"]) == (owner, name)]
    assert [i["key"] for i in row["items"]] == [*KEYS, "factory"] and row["host"] == HOST
    # The factory's line is the last one and has its own tests below: read and installed for a bound
    # repository of these fixtures (app_data), not read here without a binding. The six before it are read here.
    assert row["items"][-1].get("code") in ("factory_not_read_here", None)
    row = {**row, "items": row["items"][:-1]}
    made = {"created_at", "expires_at"}  # only on a line whose accounts the app created, and then both
    extra = {"account": {"shared_with"}, "role_accounts": {"shared_with", "elsewhere"} | made, "crews": made | {"can_start"},
             "merging": {"last_merge"}}
    assert all(set(i) - {"code"} - extra.get(i["key"], set()) == {"key", "state", "detail"} and i["detail"]
               for i in row["items"])
    assert all(made <= set(i) or not made & set(i) for i in row["items"])
    assert all("shared_with" in i for i in row["items"][:2]) and "connected_at" in row
    return row, [i["state"] for i in row["items"]], {i["key"]: i for i in row["items"]}


def _storefront(stand):
    """northwind/storefront, all set (the green dot of views 8-12)."""
    stand.forge_roles("operator", "automation", "triager", "merger")
    stand.repo("northwind/storefront", humans=["maria.keller"])
    stand.crew("northwind/storefront", "c_alpha", "Alpha", "crew-alpha")
    stand.checked("storefront")


def _mobile_api(stand, *, crew_ref=None, warnings=("branch_unprotected",), **fields):
    stand.repo("northwind/mobile-api", humans=["maria.keller", "tom.reyes"], **fields)
    stand.crew("northwind/mobile-api", "c_gamma", "Gamma", crew_ref)
    stand.checked("mobile-api", warnings=warnings, logins={"operator": "maria.keller", "crew:c_gamma": "ee-crew-gamma"})


def test_view_2_the_first_repository_right_after_connect(stand):
    stand.forge_roles("operator")  # the person's own token is all the connect dialog took
    stand.repo("northwind/storefront")
    stand.save()
    row, states, items = _state("northwind/storefront")
    assert states == ["done", "todo", "todo", "wait", "todo", "wait"]
    assert (row["left"], row["status"], row["binding"]) == (5, "unfinished", "storefront")
    assert items["role_accounts"]["detail"] == "No account yet for: automation, triager, merger."
    assert items["account"]["shared_with"] is None and items["role_accounts"]["shared_with"] is None  # "1 of 6 done"
    assert row["connected_at"] is None and "last_merge" not in items["merging"]  # a store from before: unknown
    assert items["access_check"]["detail"] == "Runs when the accounts above are saved."


def test_view_8_a_second_repository_reuses_the_accounts(stand):
    _storefront(stand)
    stand.repo("northwind/mobile-api", created_at="2026-11-08T09:30:00+00:00")
    stand.save()
    row, states, items = _state("northwind/mobile-api")
    assert states == ["done", "done", "todo", "todo", "todo", "wait"]
    # one line in the UI: "Accounts. Reused from northwind/storefront: you, automation, triager, merger"
    assert items["account"]["shared_with"] == items["role_accounts"]["shared_with"] == "northwind/storefront"
    assert items["role_accounts"]["detail"] == "Automation acts as ee-auto, triager as ee-trg, merger as ee-mrg."
    assert row["connected_at"] == "2026-11-08T09:30:00+00:00"  # "Connected a moment ago."
    first = _state("northwind/storefront")[2]  # the first repository reuses nobody's
    assert first["account"]["shared_with"] is None and first["role_accounts"]["shared_with"] is None
    assert (row["left"], row["status"]) == (4, "unfinished")
    assert (items["crews"]["code"], items["access_check"]["code"]) == ("no_crew", "not_run")
    assert items["merging"]["detail"] == "Off. Approved merge requests stay open. Name who approves first."
    assert _state("northwind/storefront")[0]["status"] == "working"


def test_view_9_partly_done(stand):
    _storefront(stand)
    _mobile_api(stand, merger_off=True)  # the crew was added without an account
    row, states, items = _state("northwind/mobile-api")
    assert states == ["done", "done", "todo", "warn", "done", "todo"]
    assert (row["left"], row["status"]) == (3, "unfinished")
    assert items["account"]["detail"] == "You act as maria.keller."
    assert items["crews"]["detail"] == "Crew Gamma is added but has no account of its own, so it cannot start."
    assert items["access_check"]["detail"] == "Checked 4 accounts, 1 problem."
    assert items["access_check"]["code"] == "branch_unprotected"
    assert items["approvers"]["detail"] == "maria.keller, tom.reyes"
    assert items["merging"]["detail"] == "Off. Approved merge requests stay open."


def test_view_10_all_set(stand):
    _storefront(stand)
    _mobile_api(stand, crew_ref="crew-gamma", warnings=("forge_gate_unavailable",))
    row, states, items = _state("northwind/mobile-api")
    assert states == ["done"] * 6 and (row["left"], row["status"]) == (0, "working")
    assert items["crews"]["detail"] == "Gamma, acting as ee-crew-gamma."
    assert items["access_check"]["detail"].startswith("Passed at 2026-11-08T")
    assert items["merging"]["detail"] == "On."


def test_a_refused_question_label_warns_on_the_crews_line(stand, monkeypatch):
    """#585: a needs-human label write for a crew's question the code host refused names the issue."""
    from kirocrew_ee.issue_radar.backend import crew_question_label

    _storefront(stand)
    _mobile_api(stand, crew_ref="crew-gamma", warnings=("forge_gate_unavailable",))
    monkeypatch.setattr(crew_question_label, "problems",
                        lambda owner, repo, root: [{"number": 23, "error": "403 Forbidden"}] if repo == "mobile-api" else [])
    row, states, items = _state("northwind/mobile-api")
    assert states == ["done", "done", "warn", "done", "done", "done"] and row["status"] == "unfinished"
    assert items["crews"]["code"] == "question_label_refused"
    assert items["crews"]["detail"] == ("Gamma, acting as ee-crew-gamma. The needs-human label for a crew's question "
                                        "could not be put on or taken off on #23 (403 Forbidden); tried again "
                                        "every sweep.")
    assert _state("northwind/storefront")[0]["status"] == "working"


def test_view_11_the_list_shows_the_three_states(stand, monkeypatch):
    _storefront(stand)
    _mobile_api(stand, merger_off=True)
    # platform/billing has a merger of its own, whose token ran out
    stand.repo("platform/billing", humans=["maria.keller"], roles={"merger": stand.cred("billing-merger")})
    stand.crew("platform/billing", "c_delta", "Delta", "crew-delta")
    stand.checked("billing")
    monkeypatch.setattr(ee_setup_routes, "_now", lambda: 1794268800.0)  # 2026-11-10
    monkeypatch.setitem(ee_setup_routes._EXPIRY_CACHE, ("billing-merger", "nw"), (b"", 0.0, ("expires", "2026-11-09")))
    out = {f"{r['owner']}/{r['repo']}": (r["status"], r["left"]) for r in ee_repo_state.repos_state()["repos"]}
    assert out == {"northwind/storefront": ("working", 0), "northwind/mobile-api": ("unfinished", 3),
                   "platform/billing": ("problem", 1)}
    _row, states, items = _state("platform/billing")
    assert states == ["done", "bad", "done", "done", "done", "done"]
    assert items["role_accounts"] == {"key": "role_accounts", "state": "bad", "code": "token_expired",
                                      "detail": "The merger's access token expired on 2026-11-09.", "shared_with": None}
    assert items["crews"]["detail"] == "Delta, acting as ee-crew-delta."
    # its own merger: the person's account is the shared one, the role accounts are not
    assert (items["account"]["shared_with"], items["role_accounts"]["shared_with"]) == ("northwind/storefront", None)


def test_your_account_is_not_done_without_the_persons_own_token(stand):
    """#32: "Design in chat" refuses without the person's token (`operator_missing`), so the
    line that stands for it is not green and says so, with and without a moved config."""
    _storefront(stand)
    row, _states, items = _state("northwind/storefront")
    assert (items["account"]["state"], row["status"]) == ("done", "working")
    # a moved config left the person's token behind
    stand.roles["credentials"]["op"] = {"kind": ee_creds.NOT_CARRIED}
    stand.save()
    row, _states, items = _state("northwind/storefront")
    assert (items["account"]["state"], items["account"]["code"]) == ("warn", "credential_not_carried")
    assert "Designing in chat does not work" in items["account"]["detail"] and row["status"] == "unfinished"
    # no account of the person's at all: the computer's own sign-in acts
    del stand.roles["forges"][stand.roles["bindings"]["storefront"]["forge"]]["roles"]["operator"]
    stand.save()
    row, _states, items = _state("northwind/storefront")
    assert (items["account"]["state"], items["account"]["code"]) == ("warn", "owner_login")
    assert "Designing in chat does not work" in items["account"]["detail"] and row["status"] == "unfinished"


def _added_gateway(stand):
    """northwind/storefront as a second-gateway bundle leaves it since #568: no merger and no
    triager named, and both of the repository's switches off."""
    _storefront(stand)
    for holder in (stand.roles["forges"]["nw"], stand.roles["bindings"]["storefront"]):
        for role in ("triager", "merger"):
            (holder.get("roles") or {}).pop(role, None)
    stand.roles["bindings"]["storefront"].update(merger_off=True, triager_off=True)
    stand.save()


def _marked_gateway(stand):
    """The same repository as an earlier second-gateway bundle left it, before the start-up
    migration ran: the merger and the triager name the `not-carried` mark."""
    _storefront(stand)
    stand.roles["credentials"][MARK] = {"kind": ee_creds.NOT_CARRIED}
    stand.roles["forges"]["nw"]["roles"].update(triager=MARK, merger=MARK)
    stand.save()


@pytest.mark.parametrize("shape", [_added_gateway, _marked_gateway], ids=["bundle", "old-mark"])
def test_a_gateway_set_up_from_a_second_gateway_bundle_offers_the_merger_and_the_triager(stand, shape):
    """#568: nothing runs "on another gateway": the two rows have no account here and the line
    names them as missing, so the page offers Create for them. The old mark (before the start-up
    migration) reads the same way."""
    shape(stand)
    row, _states, items = _state("northwind/storefront")
    accounts = items["role_accounts"]
    assert (accounts["state"], accounts["code"]) == ("todo", "role_account_missing")
    assert "elsewhere" not in accounts and "another gateway" not in accounts["detail"]
    assert accounts["detail"].startswith("No account yet for: ") and "triager" in accounts["detail"]
    assert "merger" in accounts["detail"] and "automation" not in accounts["detail"]
    assert items["merging"].get("code") not in ("merger_on_another_gateway", "merger_off_on_gateway")
    if shape is _added_gateway:  # the bundle switches merging off; the old mark may still say it is on
        assert row["status"] != "problem" and "bad" not in [i["state"] for i in row["items"]]


def test_an_added_gateway_still_reports_a_broken_automation_token(stand, monkeypatch):
    _added_gateway(stand)
    monkeypatch.setattr(ee_setup_routes, "_now", lambda: 1794268800.0)  # 2026-11-10
    monkeypatch.setitem(ee_setup_routes._EXPIRY_CACHE, ("auto", "nw"), (b"", 0.0, ("expires", "2026-11-09")))
    row, _states, items = _state("northwind/storefront")
    assert (items["role_accounts"]["state"], items["role_accounts"]["code"]) == ("bad", "token_expired")
    assert items["role_accounts"]["detail"] == "The automation's access token expired on 2026-11-09."
    assert row["status"] == "problem"


def test_an_added_gateway_access_check_passes_without_a_merger_here(stand):
    """The access check of a repository with no merger account here warns
    `merger_not_on_gateway` (ee_setup_routes, #568): that is not a problem, so the line passes."""
    _added_gateway(stand)
    stand.checked("storefront", warnings=("merger_not_on_gateway",))
    _row, _states, items = _state("northwind/storefront")
    assert items["access_check"]["state"] == "done" and items["access_check"]["detail"].startswith("Passed at ")


def test_view_12_a_repository_connected_without_its_accounts(stand):
    _storefront(stand)
    stand.repo("northwind/docs-site", binding=False)
    row, states, items = _state("northwind/docs-site")
    assert states == ["done", "todo", "wait", "wait", "wait", "wait"]
    # five of the six lines, and the factory's: nothing reads a repository without a binding
    assert (row["left"], row["status"], row["binding"]) == (6, "unfinished", None)
    assert items["role_accounts"]["code"] == "no_binding"
    # "Can be reused from northwind/storefront": the forge's accounts are the ones that repository uses
    assert items["account"]["shared_with"] == items["role_accounts"]["shared_with"] == "northwind/storefront"
    assert row["connected_at"] is None


def _made(ref, *, by="app", at="2026-11-08T14:02:00+00:00", expires="2027-11-08", checked=True):
    """The account record of *ref* as ``POST /accounts/create`` (or a paste) and its verify leave it."""
    record.record_created(ref, created_by=by, token_id=7 if by == "app" else None, created_at=at)
    if checked:
        record.record_check(ref, host=HOST, ok=True, facts={"login": f"ee-{ref}", "expires_at": expires})


def test_view_b2_accounts_the_app_created_say_when_and_until_when(stand):
    """Mockup B2, the folded done line: "Created today at 14:02 … They expire on …"."""
    _storefront(stand)
    for ref, at, expires in (("auto", "2026-11-08T14:02:00+00:00", "2027-11-08"),
                             ("trg", "2026-11-08T14:02:03+00:00", "2027-11-08"),
                             ("mrg", "2026-11-08T14:02:07+00:00", "2027-03-01")):
        _made(ref, at=at, expires=expires)
    _row, states, items = _state("northwind/storefront")
    assert states[1] == "done"
    # when the last of them was made, and the first day one of them stops working
    assert (items["role_accounts"]["created_at"], items["role_accounts"]["expires_at"]) == (
        "2026-11-08T14:02:07+00:00", "2027-03-01")
    # nothing is recorded about the crew's account yet; your own account never has the fields
    assert "created_at" not in items["crews"] and "created_at" not in items["account"]
    _made("crew-alpha", by="person")  # pasted
    assert "created_at" not in _state("northwind/storefront")[2]["crews"]
    _made("crew-alpha", at="2026-11-09T08:00:00+00:00", expires="2027-11-09")
    crews = _state("northwind/storefront")[2]["crews"]
    assert (crews["created_at"], crews["expires_at"]) == ("2026-11-09T08:00:00+00:00", "2027-11-09")


def test_a_line_with_one_account_the_person_pasted_has_no_created_time(stand):
    _storefront(stand)
    _made("auto")
    _made("trg")
    _made("mrg", by="person")
    assert "created_at" not in _state("northwind/storefront")[2]["role_accounts"]
    # nothing recorded at all (accounts from before the record existed)
    stand.crew("northwind/storefront", "c_beta", "Beta", "crew-beta")
    _made("crew-alpha")
    stand.save()
    assert "created_at" not in _state("northwind/storefront")[2]["crews"]  # Beta's is not known to be the app's


def test_created_accounts_that_were_never_checked_have_no_expiry_yet(stand):
    _storefront(stand)
    for ref in ("auto", "trg", "mrg"):
        _made(ref, checked=False)
    item = _state("northwind/storefront")[2]["role_accounts"]
    assert item["created_at"] == "2026-11-08T14:02:00+00:00" and item["expires_at"] is None


def test_view_e1_a_second_repository_reuses_the_created_accounts(stand):
    """Mockup E1: "Reused from northwind/storefront … Nothing to create.", with the same dates."""
    _storefront(stand)
    for ref in ("auto", "trg", "mrg"):
        _made(ref)
    stand.repo("northwind/mobile-api")
    stand.crew("northwind/mobile-api", "c_gamma", "Gamma")  # added, no account yet: "Its account is created with it."
    stand.save()
    _row, states, items = _state("northwind/mobile-api")
    assert states[:3] == ["done", "done", "todo"]
    assert items["role_accounts"]["shared_with"] == "northwind/storefront"
    assert (items["role_accounts"]["created_at"], items["role_accounts"]["expires_at"]) == (
        "2026-11-08T14:02:00+00:00", "2027-11-08")
    assert items["crews"]["code"] == "crew_no_account" and "created_at" not in items["crews"]


def test_a_crew_without_its_own_account_keeps_the_line_open_and_says_how_many_can_start(stand):
    """#56: one crew without an account keeps the crews line open; the others still start."""
    _storefront(stand)
    stand.crew("northwind/storefront", "c_beta", "Beta")  # added, no account of its own
    stand.save()
    items = _state("northwind/storefront")[2]
    assert items["crews"]["state"] == "todo" and items["crews"]["code"] == "crew_no_account"
    assert items["crews"]["can_start"] == 1
    stand.repo("northwind/mobile-api")
    stand.crew("northwind/mobile-api", "c_gamma", "Gamma")  # its only crew has none
    stand.save()
    assert _state("northwind/mobile-api")[2]["crews"]["can_start"] == 0


def test_only_a_done_line_says_when_its_accounts_were_created(stand, monkeypatch):
    _storefront(stand)
    for ref in ("auto", "trg", "mrg", "crew-alpha"):
        _made(ref)
    monkeypatch.setitem(ee_setup_routes._EXPIRY_CACHE, ("mrg", "nw"), (b"", 0.0, ("rejected", None)))
    monkeypatch.setitem(ee_setup_routes._EXPIRY_CACHE, ("crew-alpha", "nw"), (b"", 0.0, ("rejected", None)))
    _row, states, items = _state("northwind/storefront")
    assert states[1:3] == ["bad", "bad"]
    assert "created_at" not in items["role_accounts"] and "created_at" not in items["crews"]


def test_expiries_are_compared_as_times_and_only_a_check_on_this_host_counts(stand):
    _storefront(stand)
    _made("auto", at="2026-11-08T15:02:00+01:00", expires="2027-11-08")  # 14:02 UTC
    _made("trg", at="2026-11-08T14:30:00+00:00", expires="2027-06-01 10:00:00 UTC")  # the form GitHub sends
    _made("mrg", at="2026-11-08T14:10:00+00:00", checked=False)
    record.record_check("mrg", host="gitlab.other.test", ok=True, facts={"expires_at": "2026-12-01"})
    item = _state("northwind/storefront")[2]["role_accounts"]
    assert (item["created_at"], item["expires_at"]) == ("2026-11-08T14:30:00+00:00", "2027-06-01 10:00:00 UTC")
    # a time that cannot be read is not a time: the line then says nothing
    record.record_created("auto", created_by="app", token_id=7, created_at="yesterday")
    assert "created_at" not in _state("northwind/storefront")[2]["role_accounts"]


def test_a_damaged_account_record_takes_the_dates_away_not_the_answer(stand):
    _storefront(stand)
    for ref in ("auto", "trg", "mrg"):
        _made(ref)
    for damaged in ("{not json", '{"version": 1, "refs": {"auto": "x", "trg": [], "mrg": {"created_by": "app", '
                    '"created_at": 5, "check": "no"}}}'):
        record.path().write_text(damaged)
        row, states, items = _state("northwind/storefront")
        assert row["status"] == "working" and states[1] == "done" and "created_at" not in items["role_accounts"]


def test_a_gateway_from_before_the_account_record_has_no_dates(stand):
    """No ``accounts.json`` at all: the answer is as it was."""
    _storefront(stand)
    assert not record.path().exists()
    row, _states, _items = _state("northwind/storefront")
    assert row["status"] == "working" and not [i for i in row["items"] if "created_at" in i or "expires_at" in i]


def test_the_last_merge_comes_from_the_mergers_run_log(stand):
    _storefront(stand)
    _mobile_api(stand, merger_off=True)

    def last(project="northwind/storefront"):
        return _state(project)[2]["merging"].get("last_merge", "absent")

    assert last() is None and last("northwind/mobile-api") == "absent"  # on with no merge yet; off
    run = {"binding": "storefront", "step": "merger", "outcome": "ok"}
    ee_steps._append_run({**run, "run_id": "r_1", "ended_at": "2026-11-08T10:00:00Z", "summary": "merged",
                          "actions": ["merged northwind/storefront!11 (approved by maria.keller)",
                                      "merged northwind/storefront!12 (approved by maria.keller)"]})
    ee_steps._append_run({**run, "run_id": "r_2", "ended_at": "2026-11-08T12:00:00Z", "summary": "!13: waiting"})
    ee_steps._append_run({**run, "run_id": "r_3", "ended_at": "2026-11-08T12:01:00Z", "actions": "merged x!99"})
    assert last() == {"ref": "!12", "at": "2026-11-08T10:00:00Z"}  # "On. Last merge: !12, 2 hours ago."
    ee_steps._append_run({**run, "run_id": "r_4", "ended_at": "2026-11-08T13:00:00Z",
                          "actions": ["merged octo/site#5 (approved by maria.keller)"]})
    assert last() == {"ref": "#5", "at": "2026-11-08T13:00:00Z"}  # a pull request on GitHub


def test_a_token_the_forge_refused_and_one_the_last_check_saw_expire_are_problems(stand, monkeypatch):
    _storefront(stand)
    monkeypatch.setitem(ee_setup_routes._EXPIRY_CACHE, ("crew-alpha", "nw"), (b"", 0.0, ("rejected", None)))
    row, states, items = _state("northwind/storefront")
    assert row["status"] == "problem" and states[2] == "bad" and items["crews"]["code"] == "credential_rejected"
    # no cache (a restarted gateway): the expiry the last access check read is used
    monkeypatch.setattr(ee_setup_routes, "_EXPIRY_CACHE", {})
    monkeypatch.setattr(ee_setup_routes, "_now", lambda: 1830000000.0)  # past 2027-01-01
    _row, states, items = _state("northwind/storefront")
    assert states[:3] == ["bad", "bad", "bad"] and items["account"]["code"] == "token_expired"
    # a credential with a new secret is asked about again, not called expired
    ee_setup_routes._forget_login("crew-alpha")
    assert ("crew-alpha", "nw") not in ee_setup_routes._EXPIRY_CACHE


def test_a_failed_check_a_stale_check_and_a_step_that_merges_nothing_are_shown(stand):
    _storefront(stand)
    stand.checked("storefront", problems=("role_too_privileged",))
    row, states, items = _state("northwind/storefront")
    assert row["status"] == "problem" and items["access_check"]["code"] == "access_check_failed"
    stand.crew("northwind/storefront", "c_beta", "Beta", "crew-beta")  # the crews changed
    stand.save()
    assert _state("northwind/storefront")[2]["access_check"]["code"] == "stale"
    # a built-in step whose last run was refused: on, but it says why nothing is merged
    stand.checked("storefront")
    ee_steps.put_step("storefront", "merger", {"kind": "builtin", "rules_file": ".issue-radar-ee/merge.yml"})
    factory_read("storefront")  # a step runs here, and its run found the factory
    ee_steps._append_run({"run_id": "r_1", "binding": "storefront", "step": "merger", "outcome": "refused",
                          "error": "rules_missing", "summary": "nothing merged: no rule file"})
    merging = _state("northwind/storefront")[2]["merging"]
    assert (merging["state"], merging["code"]) == ("warn", "rules_missing") and "no rule file" in merging["detail"]
    # a step whose merger would act as automation merges nothing: a problem
    stand.roles["forges"]["nw"]["roles"].pop("merger")
    stand.save()
    assert _state("northwind/storefront")[2]["merging"]["code"] == "merger_no_credential"


def test_repos_state_reads_local_files_only(stand, monkeypatch):
    _storefront(stand)
    _mobile_api(stand)
    stand.repo("northwind/docs-site", binding=False)

    def no(*_a, **_kw):
        raise AssertionError("GET /repos/state must not call a forge, read a secret or start a program")

    for target, name in ((socket.socket, "connect"), (socket, "create_connection"), (subprocess, "Popen"),
                         (subprocess, "run"), (ee_setup_routes, "_http_get"), (gitlab_client, "_glab_api"),
                         (ee_creds, "token")):
        monkeypatch.setattr(target, name, no)
    out = ee_repo_state.repos_state()
    assert [r["status"] for r in out["repos"]] == ["working", "unfinished", "unfinished"]
    assert not [s for s in ("tok-", *SECRETS) if s in json.dumps(out)]


def test_the_crews_come_from_the_crew_store_and_reading_makes_no_directory(gw, app_data, monkeypatch):  # noqa: F811
    from kirocrew_ee.issue_radar.backend import provider

    key = provider.parse_repo_url(f"https://{HOST}/ee-probe/calc")
    root = store.provider_root(root=None, provider=key.provider, host=key.host)
    entry = {"provider": key.provider, "host": HOST, "owner": "ee-probe", "repo": "calc"}
    assert ee_repo_state._crews(entry) == [] and ee_repo_state._crews({**entry, "repo": None}) == []
    assert not crew_store._crews_path("ee-probe", "calc", root).exists()  # a polled read creates nothing
    beta = crew_store.create_crew("ee-probe", "calc", {"name": "Beta"}, root)["id"]
    gone = crew_store.create_crew("ee-probe", "calc", {"name": "Gone"}, root)["id"]
    crew_store.retire_crew("ee-probe", "calc", gone, root)
    assert [(c["id"], c["name"]) for c in ee_repo_state._crews(entry)] == [(beta, "Beta")]


def test_repos_state_is_for_the_owner_only(gw, app_data, monkeypatch):  # noqa: F811
    monkeypatch.setattr(store, "list_connected_repos", lambda: [])

    async def flow(call):
        await call("GET", "/repos/state", caller="crew", status=403)
        await call("GET", "/repos/state", caller="someone-else", status=403)
        return await call("GET", "/repos/state")

    assert run(flow) == {"repos": []}


# --------------------------------------------------- PUT /bindings/{id}/approvers


def _binding(bid="stand-calc"):
    return json.loads(ee_creds.roles_path().read_text())["bindings"][bid]


def test_approvers_are_validated_and_the_apps_own_accounts_are_refused(gw, app_data):  # noqa: F811
    async def flow(call):
        await _setup_stand(call)
        # #568: a new repository starts with merging off; this one merged before (its row turned it on)
        ee_setup_routes._mutate(lambda r: r["bindings"]["stand-calc"].__setitem__("merger_off", False))
        put = "/bindings/stand-calc/approvers"
        for bad in ("ee-operator", [""], ["a b"], [7], ["group_12_bot_abc"], ["project_3_bot"], ["x[bot]"],
                    [f"u{i}" for i in range(101)], None):
            assert (await call("PUT", put, {"humans": bad}, status=400))["error"] == "bad_request"
        assert (await call("PUT", put, {"humans": ["lead"], "roles": {}}, status=400))["error"] == "bad_request"
        # automation, triager, merger and the crew, in any spelling: never a person
        for own in ("ee-automation", "ee-triager", "EE-Merger", "@ee-crew-alpha"):
            out = await call("PUT", put, {"humans": ["lead", own]}, status=400)
            assert out["error"] == "approver_is_app_account" and own.lstrip("@") in out["message"]
        assert _binding()["humans"] == ["ee-operator"]  # nothing above changed the list
        await call("PUT", put, {"humans": ["lead"]}, caller="crew", status=403)
        await call("PUT", put, {"humans": ["lead"]}, caller="someone-else", status=403)
        await call("PUT", put, {"humans": ["lead"]}, content_type="text/plain", status=415)
        await call("PUT", "/bindings/nope/approvers", {"humans": ["lead"]}, status=404)
        # duplicates and mixed case are one login; the person's own login is a person
        named = await call("PUT", put, {"humans": ["Lead", " ee-operator ", "lead", "@tom.reyes", "Lead"]})
        listed = await call("GET", "/bindings")
        assert _binding()["merger_off"] is False  # this binding merged before; naming others keeps it merging
        emptied = await call("PUT", put, {"humans": []})
        return named, listed, emptied, await call("GET", "/bindings")

    named, listed, emptied, after = run(flow)
    assert named == {"id": "stand-calc", "humans": ["ee-operator", "Lead", "tom.reyes"], "merging_switched_off": False}
    assert listed["bindings"][0]["humans"] == ["ee-operator", "Lead", "tom.reyes"]
    assert emptied["humans"] == [] and after["bindings"][0]["humans"] == []
    # removing the people named is a restriction: merging is switched off with it, and the answer says so
    assert emptied["merging_switched_off"] is True and _binding()["merger_off"] is True


def test_approvers_are_refused_while_an_app_account_cannot_be_read(gw, app_data, monkeypatch):  # noqa: F811
    """Fail closed: a crew whose login is unknown could be the name being added."""
    from .test_ee_setup_routes import FORGE

    put = "/bindings/stand-calc/approvers"

    async def flow(call):
        await _setup_stand(call)
        monkeypatch.delitem(FORGE, "glpat-crew-0003")  # the crew's token stops working before any login was recorded
        blind = await call("PUT", put, {"humans": ["ee-crew-alpha"]}, status=409)
        assert _binding()["humans"] == ["ee-operator"]
        await call("PUT", put, {"humans": []})  # removing everybody needs no check
        ee_merger.record_ref_logins(HOST, {"stand-crew-alpha": "ee-crew-alpha"})  # as an access check records it
        known = await call("PUT", put, {"humans": ["EE-Crew-Alpha"]}, status=400)
        ok = await call("PUT", put, {"humans": ["lead"]})
        (app_data / "own-logins.json").write_text("not json")
        return blind, known, ok, await call("PUT", put, {"humans": ["lead"]}, status=409)

    blind, known, ok, unreadable = run(flow)
    assert blind["error"] == "app_accounts_unreadable" and "crew:c_16218cc3" in blind["message"]
    assert known["error"] == "approver_is_app_account" and ok["humans"] == ["lead"]
    assert unreadable["error"] == "app_accounts_unreadable"


def test_a_login_recorded_for_a_removed_crew_is_still_refused(gw, app_data):  # noqa: F811
    """own-logins.json remembers a crew retired from roles.json; its login is not a person's."""
    async def flow(call):
        await _setup_stand(call)
        ee_merger.remember_logins(HOST, {"ee-crew-old"})
        return await call("PUT", "/bindings/stand-calc/approvers", {"humans": ["EE-crew-old"]}, status=400)

    assert run(flow)["error"] == "approver_is_app_account"


def test_a_binding_save_without_humans_keeps_approvers_and_the_merging_switch(gw, app_data):  # noqa: F811
    """Risk (a): the setup page saves a crew token with PUT /bindings/{id} and sends no humans."""
    body = {"forge": "stand", "project": "ee-probe/calc", "roles": {"triager": "stand-triager", "merger": "stand-merger"},
            "crews": {"c_16218cc3": "stand-crew-alpha"}}

    async def flow(call):
        await _setup_stand(call)
        await call("PUT", "/bindings/stand-calc/approvers", {"humans": ["ee-operator", "lead"]})
        await call("PUT", "/bindings/stand-calc/merger", {"enabled": False})
        saved = await call("PUT", "/bindings/stand-calc", body)
        assert (await call("PUT", "/bindings/stand-calc", {**body, "merger_off": False}, status=400))["error"] == "bad_request"
        replaced = await call("PUT", "/bindings/stand-calc", {**body, "humans": ["lead"]})  # ee-config apply names them
        return saved, replaced

    saved, replaced = run(flow)
    assert saved["humans"] == ["ee-operator", "lead"] and saved["merger_off"] is True
    assert replaced["humans"] == ["lead"] and _binding()["merger_off"] is True
    # when the repository got its accounts: written once, kept by every later save
    assert saved["created_at"] == replaced["created_at"] == _binding()["created_at"] == "2026-11-08T00:00:00+00:00"


def test_a_binding_save_refuses_an_app_account_as_a_human_too(gw, app_data):  # noqa: F811
    """An app account is never a person, whatever route names it: PUT /bindings/{id}
    with humans (the binding form, ee-config apply) makes the approvers route's refusal."""
    sentence = "an account this app acts through cannot approve; name people"
    body = {"forge": "stand", "project": "ee-probe/calc", "roles": {"triager": "stand-triager", "merger": "stand-merger"},
            "crews": {"c_16218cc3": "stand-crew-alpha"}}

    async def flow(call):
        await _setup_stand(call)
        before = _binding()
        out = []
        for own in ("ee-automation", "ee-triager", "EE-Merger", "ee-crew-alpha"):
            out.append(await call("PUT", "/bindings/stand-calc", {**body, "humans": ["ee-operator", own]}, status=400))
        # a crew the same body adds counts before it is saved; and nothing is connected for a refused new binding
        await call("POST", "/credentials/stand-crew-boss/secret", {"value": "glpat-boss-0006"})
        out.append(await call("PUT", "/bindings/stand-calc", {
            **body, "crews": {**body["crews"], "c_beta": "stand-crew-boss"}, "humans": ["ee-crew-boss"]}, status=400))
        out.append(await call("PUT", "/bindings/other", {**body, "project": "ee-probe/other", "crews": {},
                                                         "humans": ["ee-merger"]}, status=400))
        assert _binding() == before and (HOST, "ee-probe", "other") not in gw.connected
        ee_merger.remember_logins(HOST, {"ee-crew-old"})  # a crew retired from roles.json
        out.append(await call("PUT", "/bindings/stand-calc", {**body, "humans": ["ee-crew-old"]}, status=400))
        ok = await call("PUT", "/bindings/stand-calc", {**body, "humans": ["ee-operator", "lead"]})
        return out, ok

    out, ok = run(flow)
    assert {o["error"] for o in out} == {"approver_is_app_account"} and all(sentence in o["message"] for o in out)
    assert ok["humans"] == ["ee-operator", "lead"]


# ------------------------------------------------------ PUT /bindings/{id}/merger


def test_merging_on_is_refused_without_people_or_a_merger_of_its_own(gw, app_data):  # noqa: F811
    put = "/bindings/stand-calc/merger"
    base = {"forge": "stand", "project": "ee-probe/calc", "crews": {"c_16218cc3": "stand-crew-alpha"}}

    async def flow(call):
        await _setup_stand(call)
        for bad in ({}, {"enabled": "yes"}, {"enabled": 1}, {"enabled": True, "step": "x"}):
            assert (await call("PUT", put, bad, status=400))["error"] == "bad_request"
        await call("PUT", put, {"enabled": True}, caller="crew", status=403)
        await call("PUT", put, {"enabled": True}, caller="someone-else", status=403)
        await call("PUT", put, {"enabled": True}, content_type="text/plain", status=415)
        await call("PUT", "/bindings/nope/merger", {"enabled": True}, status=404)
        await call("PUT", "/bindings/nope/merger", {"enabled": False}, status=404)
        codes = []
        await call("PUT", "/bindings/stand-calc/approvers", {"humans": []})
        codes.append((await call("PUT", put, {"enabled": True}, status=409))["error"])
        await call("PUT", "/bindings/stand-calc/approvers", {"humans": ["ee-operator"]})
        await call("PUT", "/bindings/stand-calc", {**base, "roles": {"triager": "stand-triager"}})
        codes.append((await call("PUT", put, {"enabled": True}, status=409))["error"])
        await call("PUT", "/bindings/stand-calc", {**base, "roles": {"merger": "stand-automation"}})
        codes.append((await call("PUT", put, {"enabled": True}, status=409))["error"])
        return codes

    assert run(flow) == ["merger_no_approvers", "merger_no_credential", "merger_is_automation"]
    assert _binding()["merger_off"] is True  # removing the people switched it off; naming them again did not turn it on


def test_merging_on_is_refused_when_the_merger_signs_in_as_the_person_or_as_automation(stand, monkeypatch):
    """Two tokens of one account are two references in the role store: the logins
    are read from the forge when merging is turned on, and an unread one refuses."""
    stand.forge_roles("operator", "automation", "triager", "merger")
    stand.repo("northwind/storefront", humans=["maria.keller"], roles={"merger": "op"}, merger_off=True)  # the person's token
    stand.repo("northwind/mobile-api", humans=["maria.keller"], merger_off=True)
    stand.save()
    logins = {"merger": "ee-merger", "automation": "ee-automation", "operator": "maria.keller", "triager": "ee-triager"}
    asked = []

    def login(host, role, scope, kind):
        asked.append((host, role, scope, kind))
        if logins[role] is None:
            raise RuntimeError("401")
        return logins[role]

    monkeypatch.setattr(ee_merger, "_login", login)

    def refused(bid, **changed):
        logins.update({"merger": "ee-merger", "automation": "ee-automation", "operator": "maria.keller", **changed})
        before = ee_creds.roles_path().read_bytes()
        with pytest.raises(ee_setup_routes.SetupError) as exc:
            ee_repo_state.set_merger(bid, {"enabled": True})
        assert ee_creds.roles_path().read_bytes() == before, "a refused switch wrote the store"
        return exc.value.status, exc.value.code

    assert refused("storefront") == (409, "merger_is_owner") and asked == []  # by reference: nothing asked
    assert refused("mobile-api", merger="EE-Automation") == (409, "merger_is_automation")
    assert refused("mobile-api", merger="Maria.Keller") == (409, "merger_is_owner")
    assert refused("mobile-api", merger=None) == (409, "merger_no_credential")
    assert refused("mobile-api", merger="") == (409, "merger_no_credential")
    assert refused("mobile-api", automation=None) == (409, "merger_unverified")
    assert refused("mobile-api", operator=None) == (409, "merger_unverified")
    assert json.loads(ee_creds.roles_path().read_text())["bindings"]["mobile-api"]["merger_off"] is True
    logins.update(merger="ee-merger", automation="ee-automation", operator="maria.keller")
    asked.clear()
    assert ee_repo_state.set_merger("mobile-api", {"enabled": True}) == {"id": "mobile-api", "enabled": True}
    assert asked[:3] == [(HOST, role, "mobile-api", "gitlab") for role in ("merger", "automation", "operator")]
    # nor as the triager or a crew: an account a crew holds a token of must not be able to merge
    stand.roles["bindings"]["mobile-api"]["merger_off"] = True
    stand.crew("northwind/mobile-api", "c_gamma", "Gamma", "crew-gamma")
    stand.save()
    assert refused("mobile-api", triager="EE-Merger") == (409, "merger_login_shared")
    logins["crew:c_gamma"] = "ee-merger"
    assert refused("mobile-api", triager="ee-triager") == (409, "merger_login_shared")
    logins["crew:c_gamma"] = None  # its token no longer answers: the login recorded for it counts
    ee_merger.record_ref_logins(HOST, {"crew-gamma": "EE-Merger"})
    assert refused("mobile-api", triager="ee-triager") == (409, "merger_login_shared")
    ee_merger.record_ref_logins(HOST, {"crew-gamma": "ee-crew-gamma"})
    logins.update({"triager": "ee-triager"})
    # a moved config leaves the person's token behind: there is no login of theirs to compare with here
    stand.roles["bindings"]["mobile-api"]["merger_off"] = True
    stand.roles["credentials"]["op"] = {"kind": ee_creds.NOT_CARRIED}
    stand.save()
    logins.update(merger="ee-merger", operator=None)
    assert ee_repo_state.set_merger("mobile-api", {"enabled": True})["enabled"] is True


def _sweep(monkeypatch, fake):
    """One old sweep, called as the step loop calls it (``ee_steps.tick``)."""
    monkeypatch.setattr(gitlab_client, "_glab_api", fake)
    monkeypatch.setattr(store, "list_connected_repos",
                        lambda: [{"provider": "gitlab", "host": MHOST, "owner": "ee", "repo": "calc"}])
    monkeypatch.setattr(ee_merger.redmine_tracker, "binding_for", lambda *a: None)
    return ee_merger.sweep_once(skip_bindings=ee_steps._covered_bindings(), runs=lambda b: ee_steps.may_run(b, "merger"))


class Forge(FakeGitLab):
    """test_merger's GitLab, where the gateway owner's own sign-in answers too
    (these bindings name no operator credential)."""

    def __call__(self, path, *, host, **kw):
        if path == "user" and "GITLAB_TOKEN" not in gitlab_client._glab_env(host):
            return {"username": "the-owner"}
        return super().__call__(path, host=host, **kw)


def test_a_binding_enabled_through_the_route_merges_only_after_a_listed_person_approves(app_data, monkeypatch, tmp_path):
    merger_roles(monkeypatch, tmp_path, humans=False)  # a GitLab binding with a merger account, nobody named
    monkeypatch.setattr(gitlab_client, "_glab_api", Forge([]))
    merged = "merged ee/calc!1 (approved by ee-operator)"
    # Naming people does not start merging: the old sweep would otherwise take the binding at once.
    assert ee_repo_state.set_approvers("calc", {"humans": ["ee-operator"]}) == {
        "id": "calc", "humans": ["ee-operator"], "merging_switched_off": False}
    approved = FakeGitLab(["ee-operator"])
    assert _sweep(monkeypatch, approved) == [] and approved.merged == [] and approved.reads == set()
    assert ee_steps.may_run("calc", "merger") is False
    # On, twice (the second changes nothing): only the listed person's approval merges.
    monkeypatch.setattr(gitlab_client, "_glab_api", Forge([]))
    assert ee_repo_state.set_merger("calc", {"enabled": True}) == {"id": "calc", "enabled": True}
    assert ee_repo_state.set_merger("calc", {"enabled": True}) == {"id": "calc", "enabled": True}
    assert ee_steps.load_steps() == {}  # GitLab: the old sweep merges, no step is added
    for approvers in ([], ["ee-crew-alpha"], ["drive-by"], ["ee-merger"]):  # nobody, a crew, an unnamed person, the merger
        fake = FakeGitLab(approvers)
        assert _sweep(monkeypatch, fake) == [] and fake.merged == []
    assert ee_repo_state._last_merge("calc") is None
    assert _sweep(monkeypatch, approved) == [merged]
    assert approved.merged == [("ee-merger", {"sha": HEAD, "should_remove_source_branch": True, "squash": False})]
    # the old sweep keeps what it merged, so the state can name the last merge without asking the forge
    (kept,) = ee_steps.read_runs("calc", "merger")
    assert (kept["kind"], kept["actions"], kept["outcome"]) == ("sweep", [merged], "ok")
    assert ee_repo_state._last_merge("calc") == {"ref": "!1", "at": kept["ended_at"]}
    # Off again: nothing merges, an approved merge request stays open.
    assert ee_repo_state.set_merger("calc", {"enabled": False}) == {"id": "calc", "enabled": False}
    again = FakeGitLab(["ee-operator"])
    assert _sweep(monkeypatch, again) == [] and again.merged == []
    # With the people removed, on is refused and nothing merges either way.
    ee_repo_state.set_approvers("calc", {"humans": []})
    with pytest.raises(ee_setup_routes.SetupError) as exc:
        ee_repo_state.set_merger("calc", {"enabled": True})
    assert exc.value.code == "merger_no_approvers"
    # Naming people again does not bring merging back by itself.
    monkeypatch.setattr(gitlab_client, "_glab_api", Forge([]))
    ee_repo_state.set_approvers("calc", {"humans": ["ee-operator"]})
    assert _sweep(monkeypatch, FakeGitLab(["ee-operator"])) == []
    # A hand-edited value that is not false still means off.
    roles = json.loads(ee_creds.roles_path().read_text())
    roles["bindings"]["calc"]["merger_off"] = "true"
    ee_creds.save_roles(roles)
    assert ee_steps.may_run("calc", "merger") is False and _sweep(monkeypatch, FakeGitLab(["ee-operator"])) == []


def test_switched_off_while_a_run_is_on_its_way_merges_nothing_more(app_data, monkeypatch, tmp_path):
    merger_roles(monkeypatch, tmp_path)
    fake = FakeGitLab(["ee-operator"])

    class MidRun:
        """The person turns merging off while the sweep reads the merge request."""

        def __call__(self, path, **kw):
            if path.endswith("/approvals"):
                ee_repo_state.set_merger("calc", {"enabled": False})
            return fake(path, **kw)

    assert _sweep(monkeypatch, MidRun()) == [] and fake.merged == []


def test_a_binding_that_already_merges_is_not_switched_off_by_naming_people(app_data, monkeypatch, tmp_path):
    merger_roles(monkeypatch, tmp_path)  # set up with ee-config: humans named, the old sweep merges
    monkeypatch.setattr(gitlab_client, "_glab_api", Forge([]))
    ee_repo_state.set_approvers("calc", {"humans": ["ee-operator", "lead"]})
    assert json.loads(ee_creds.roles_path().read_text())["bindings"]["calc"]["merger_off"] is False
    fake = FakeGitLab(["ee-operator"])
    assert _sweep(monkeypatch, fake) == ["merged ee/calc!1 (approved by ee-operator)"]


def test_off_stops_a_merger_step_too_and_a_github_binding_gets_the_builtin_step(app_data, monkeypatch, tmp_path):
    merger_roles(monkeypatch, tmp_path, host="github.com", kind="github", project="ee/calc")
    monkeypatch.setattr(ee_merger, "_login", lambda host, role, scope, kind: f"gh-{role}")  # GitHub's answers
    monkeypatch.setattr(ee_merger, "sweep_once", lambda **kw: [])
    step = {"kind": "builtin", "rules_file": ee_repo_state.DEFAULT_RULES_FILE, "every_secs": 60, "timeout_secs": 600}
    # disabling a binding that was never enabled only writes the switch
    assert ee_repo_state.set_merger("calc", {"enabled": False}) == {"id": "calc", "enabled": False}
    assert ee_steps.load_steps() == {}
    assert ee_repo_state.set_merger("calc", {"enabled": True}) == {"id": "calc", "enabled": True}
    assert ee_steps.load_steps() == {"calc": {"merger": step}} and ee_steps.may_run("calc", "merger") is True
    # a step somebody configured is kept as it is, on and off
    ee_steps.put_step("calc", "merger", {"kind": "command", "run": ["true"]})
    assert ee_repo_state.set_merger("calc", {"enabled": False}) == {"id": "calc", "enabled": False}
    assert ee_steps.load_steps()["calc"]["merger"]["kind"] == "command"
    assert ee_steps.may_run("calc", "merger") is False
    monkeypatch.setattr(ee_steps, "_now", lambda: 4e9)
    assert ee_steps.due_steps() == [("calc", "merger")]  # due, and the step loop starts nothing
    assert asyncio.run(ee_steps.tick()) == [] and not ee_steps._running
    assert ee_repo_state.set_merger("calc", {"enabled": True})["enabled"] is True
    assert ee_steps.load_steps()["calc"]["merger"]["kind"] == "command" and ee_steps.may_run("calc", "merger") is True


def test_a_refused_switch_leaves_no_step_behind(app_data, monkeypatch, tmp_path):
    """The step is added before the switch; when the save is then refused (the
    people were removed meanwhile) it is taken out again."""
    merger_roles(monkeypatch, tmp_path, host="github.com", kind="github", project="ee/calc")
    monkeypatch.setattr(ee_merger, "_login", lambda host, role, scope, kind: f"gh-{role}")
    ee_repo_state.set_merger("calc", {"enabled": False})
    real = ee_setup_routes._mutate

    def emptied_meanwhile(change, **kw):
        roles = json.loads(ee_creds.roles_path().read_text())
        roles["bindings"]["calc"]["humans"] = []
        ee_creds.save_roles(roles)
        return real(change, **kw)

    monkeypatch.setattr(ee_setup_routes, "_mutate", emptied_meanwhile)
    with pytest.raises(ee_setup_routes.SetupError) as exc:
        ee_repo_state.set_merger("calc", {"enabled": True})
    assert exc.value.code == "merger_no_approvers" and ee_steps.load_steps() == {}


def test_merging_is_turned_on_for_the_factorys_merger_with_nobody_named_on_the_page(monkeypatch, tmp_path):
    """The factory's merger asks factory.yml who approves: an empty list on the page does not hold it off."""
    merger_roles(monkeypatch, tmp_path, host="github.com", kind="github", project="ee/calc")
    monkeypatch.setattr(ee_merger, "_login", lambda host, role, scope, kind: f"gh-{role}")
    roles = json.loads(ee_creds.roles_path().read_text())
    roles["bindings"]["calc"].update(humans=[], merger_off=True)
    ee_creds.save_roles(roles)
    ee_steps.put_step("calc", "merger", {"kind": "builtin", "rules_file": ".issue-radar-ee/merge.yml"})
    with pytest.raises(ee_setup_routes.SetupError) as exc:
        ee_repo_state.set_merger("calc", {"enabled": True})
    assert exc.value.code == "merger_no_approvers"  # the built-in merger: as before
    ee_steps.put_step("calc", "merger", {"kind": "command", "run": ["python3", "-I", "factory/factory-merger.py", "--once"]})
    ee_repo_state.set_merger("calc", {"enabled": True})
    assert not json.loads(ee_creds.roles_path().read_text())["bindings"]["calc"].get("merger_off")


def test_a_binding_deleted_while_switched_off_comes_back_switched_off(gw, app_data):  # noqa: F811
    """DELETE then PUT /bindings/{id} with humans must not be a way around PUT .../merger and its checks."""
    body = {"forge": "stand", "project": "ee-probe/calc", "roles": {"triager": "stand-triager", "merger": "stand-merger"}}

    async def flow(call):
        await _setup_stand(call)
        await call("PUT", "/bindings/stand-calc/merger", {"enabled": False})
        await call("PUT", "/bindings/stand-calc", {**body, "crews": {}})
        await call("DELETE", "/bindings/stand-calc")
        back = await call("PUT", "/bindings/stand-calc", {**body, "humans": ["ee-operator"]})
        assert ee_steps.may_run("stand-calc", "merger") is False
        on = await call("PUT", "/bindings/stand-calc/merger", {"enabled": True})  # the checks pass: on
        await call("DELETE", "/bindings/stand-calc")
        return back, on, await call("PUT", "/bindings/stand-calc", {**body, "humans": ["ee-operator"]})

    back, on, again = run(flow)
    assert back["merger_off"] is True and on == {"id": "stand-calc", "enabled": True}
    assert again["merger_off"] is True  # #568: a binding made again starts off, like every new one


def test_an_empty_list_names_nobody_and_only_a_binding_without_the_key_follows_its_rule_file(stand, monkeypatch):
    """`humans: []` says "nobody": nothing merges, with or without a step, and "on" is
    refused. A binding with no humans key at all (set up with ee-config alone) and a
    merger step keeps the path it had: its rule file names the people."""
    monkeypatch.setattr(ee_merger, "_login", lambda host, role, scope, kind: f"ee-{role}")
    _storefront(stand)
    step = {"kind": "builtin", "rules_file": ".issue-radar-ee/merge.yml"}

    def lines(**binding):
        stand.roles["bindings"]["storefront"].pop("humans", None)
        stand.roles["bindings"]["storefront"].update(binding)
        stand.save()
        items = _state("northwind/storefront")[2]
        return ((items["approvers"]["state"], items["approvers"]["detail"]),
                (items["merging"]["state"], items["merging"].get("code"), items["merging"]["detail"]))

    def on():
        try:
            return ee_repo_state.set_merger("storefront", {"enabled": True})["enabled"]
        except ee_setup_routes.SetupError as exc:
            return exc.code

    # an empty list, switched off: with or without a step, "on" is refused
    approvers, merging = lines(humans=[], merger_off=True)
    assert approvers == ("todo", "Nobody named: nothing is merged until somebody is.") and merging[:2] == ("wait", "no_approvers")
    assert on() == "merger_no_approvers"
    ee_steps.put_step("storefront", "merger", step)
    factory_read("storefront")  # a step runs here, and its run found the factory
    assert lines(humans=[], merger_off=True)[1][:2] == ("wait", "no_approvers") and on() == "merger_no_approvers"
    # an empty list on a binding that is switched on: it says so, and does not say plain "On"
    approvers, merging = lines(humans=[], merger_off=False)
    assert merging[:2] == ("wait", "no_approvers") and merging[2].startswith("On, but nobody is named")
    # no humans key at all, with a step: the rule file decides, and it can be turned on
    approvers, merging = lines(merger_off=True)
    assert "merge rule file decides" in approvers[1] and merging[:2] == ("todo", "merging_off")
    assert on() is True
    # no key and no step: only the old sweep could merge, and it has nobody
    ee_steps.delete_step("storefront", "merger")
    assert lines(merger_off=True)[1][:2] == ("wait", "no_approvers") and on() == "merger_no_approvers"
    # an unreadable steps.json reads as off and refuses "on"; the store is not changed
    ee_steps.steps_path().write_text("not json")
    before = ee_creds.roles_path().read_bytes()
    assert lines(humans=["maria.keller"], merger_off=False)[1][:2] == ("todo", "merging_off")
    assert on() == "config_invalid"
    with pytest.raises(ee_setup_routes.SetupError):
        ee_repo_state.set_approvers("storefront", {"humans": ["lead"]})
    assert json.loads(ee_creds.roles_path().read_text())["bindings"]["storefront"]["humans"] == ["maria.keller"]
    assert before != b""


def test_removing_the_people_named_switches_merging_off_and_swapping_them_does_not(app_data, monkeypatch, tmp_path):
    """Security review of !61, M1. The binding names alice, the rule file names alice
    and bob, a built-in step merges. The owner removes alice so that her approval stops
    counting: merging stops, and bob's approval merges nothing."""
    merger_roles(monkeypatch, tmp_path)
    _people(tmp_path, ["alice"])
    monkeypatch.setattr(ee_merger, "_login", lambda host, role, scope, kind: f"ee-{role}")
    ee_steps.put_step("calc", "merger", {"kind": "builtin", "rules_file": ".issue-radar-ee/merge.yml"})
    stored = lambda: json.loads(ee_creds.roles_path().read_text())["bindings"]["calc"]  # noqa: E731
    # swapping people is one PUT: the switch stays on, and only the new person counts
    swapped = ee_repo_state.set_approvers("calc", {"humans": ["carol"]})
    assert swapped["merging_switched_off"] is False and stored()["merger_off"] is False
    assert ee_steps.may_run("calc", "merger") is True
    ee_repo_state.set_approvers("calc", {"humans": ["alice"]})
    assert _builtin(monkeypatch, tmp_path, ["bob"], ["alice", "bob"])[1] == []  # the ceiling: alice only
    # the owner removes alice
    monkeypatch.setattr(ee_merger, "_login", lambda host, role, scope, kind: f"ee-{role}")
    removed = ee_repo_state.set_approvers("calc", {"humans": []})
    assert removed == {"id": "calc", "humans": [], "merging_switched_off": True} and stored()["merger_off"] is True
    assert ee_steps.may_run("calc", "merger") is False  # the step does not run
    # and even a run that started anyway counts nobody: neither alice nor bob
    for approver in ("alice", "bob"):
        res, merged = _builtin(monkeypatch, tmp_path, [approver], ["alice", "bob"])
        assert (res["outcome"], res["error"], merged) == ("refused", "no_approvers", [])
    # an already-empty list stays as it is: no second switch, nothing reported
    again = ee_repo_state.set_approvers("calc", {"humans": []})
    assert again["merging_switched_off"] is False and stored()["merger_off"] is True
    roles = json.loads(ee_creds.roles_path().read_text())
    roles["bindings"]["calc"]["merger_off"] = False  # switched on by hand, still nobody named
    ee_creds.save_roles(roles)
    assert ee_repo_state.set_approvers("calc", {"humans": []})["merging_switched_off"] is False
    assert stored()["merger_off"] is False


def test_empty_lists_from_an_earlier_apply_become_a_missing_key_once(stand):
    """Earlier versions wrote `humans: []` for every binding without names, where it
    meant the same as no key. The first start removes them, once; an empty list written
    afterwards is one somebody chose and stays."""
    _storefront(stand)
    stand.repo("northwind/mobile-api", humans=[])
    stand.repo("northwind/docs-site", humans=[], merger_off=True)
    stand.save()
    stored = lambda: {b: v.get("humans", "no key") for b, v in  # noqa: E731
                      json.loads(ee_creds.roles_path().read_text())["bindings"].items()}
    assert ee_repo_state.migrate_empty_humans() == 2
    assert stored() == {"storefront": ["maria.keller"], "mobile-api": "no key", "docs-site": "no key"}
    assert json.loads(ee_creds.roles_path().read_text())["bindings"]["docs-site"]["merger_off"] is True  # the switch stays
    ee_repo_state.set_approvers("storefront", {"humans": []})  # the owner removes everybody, after the migration
    assert ee_repo_state.migrate_empty_humans() == 0 and stored()["storefront"] == []


def test_the_migration_waits_for_a_store_it_can_read(stand):
    ee_creds.roles_path().parent.mkdir(parents=True, exist_ok=True)
    ee_creds.roles_path().write_text("{")
    assert ee_repo_state.migrate_empty_humans() == 0
    assert not (ee_steps._data_dir() / "humans-key-migrated").exists()  # tried again at the next start


# ------------------------------------- the people named are a ceiling (review M1)


def _people(tmp_path, humans):
    roles = json.loads(ee_creds.roles_path().read_text())
    roles["bindings"]["calc"]["humans"] = humans
    if not humans:
        del roles["bindings"]["calc"]["humans"]
    ee_creds.save_roles(roles)


def _builtin(monkeypatch, tmp_path, approvers, file_names):
    """One run of the built-in merger with ``merge.approvers: file_names`` in the rule file."""
    fake = FakeGitLab(approvers, statuses=JENKINS_OK)
    monkeypatch.setattr(gitlab_client, "_glab_api", fake)
    monkeypatch.setattr(ee_merger.redmine_tracker, "binding_for", lambda *a: None)
    res = run_step(step_ctx(tmp_path, rules=RULES + f"  approvers: [{', '.join(file_names)}]\n"))
    return res, fake.merged_by


def test_the_rule_file_can_narrow_the_people_named_for_the_repository_never_add_to_them(app_data, monkeypatch, tmp_path):
    merger_roles(monkeypatch, tmp_path)
    # the file names bob, the owner named alice: bob's approval merges nothing, and neither does anybody's
    _people(tmp_path, ["alice"])
    res, merged = _builtin(monkeypatch, tmp_path, ["bob"], ["bob"])
    assert (res["outcome"], res["error"], res["approvers"], merged) == ("refused", "no_approvers", [], [])
    assert "not among the people named" in res["summary"] or "is among the people named" in res["summary"]
    assert _builtin(monkeypatch, tmp_path, ["alice"], ["bob"])[1] == []
    # the file names alice and bob, the owner named alice: only alice counts (in any spelling)
    res, merged = _builtin(monkeypatch, tmp_path, ["bob"], ["Alice", "bob"])
    assert (res["outcome"], res["approvers"], merged) == ("ok", ["Alice"], []) and "no human approval" in res["summary"]
    res, merged = _builtin(monkeypatch, tmp_path, ["alice"], ["Alice", "bob"])
    assert merged == ["ee-merger"] and res["actions"] == ["merged ee/calc!1 (approved by alice)"]
    # no humans key at all (a binding set up with ee-config alone): the file's list counts, as before
    _people(tmp_path, [])
    res, merged = _builtin(monkeypatch, tmp_path, ["bob"], ["bob"])
    assert merged == ["ee-merger"] and res["approvers"] == ["bob"]
    # an empty list is not that: the owner named nobody, so nobody counts, whatever the file names
    roles = json.loads(ee_creds.roles_path().read_text())
    roles["bindings"]["calc"]["humans"] = []
    ee_creds.save_roles(roles)
    res, merged = _builtin(monkeypatch, tmp_path, ["bob"], ["bob"])
    assert (res["outcome"], res["error"], res["approvers"], merged) == ("refused", "no_approvers", [], [])
    assert "the binding names nobody" in res["summary"]
    # the old sweep has nobody either
    assert _sweep(monkeypatch, FakeGitLab(["bob"])) == []
    # an app account is never a person, wherever it is named
    _people(tmp_path, ["alice", "ee-crew-alpha"])
    assert _builtin(monkeypatch, tmp_path, ["ee-crew-alpha"], ["ee-crew-alpha", "alice"])[1] == []


def test_the_approvers_line_states_the_list_in_force(stand):
    _storefront(stand)
    stand.roles["bindings"]["storefront"]["humans"] = ["alice", "bob"]
    stand.save()
    ee_steps.put_step("storefront", "merger", {"kind": "builtin", "rules_file": ".issue-radar-ee/merge.yml"})
    factory_read("storefront")  # a step runs here, and its run found the factory
    run = {"binding": "storefront", "step": "merger", "outcome": "ok", "summary": "no open merge requests"}

    def line():
        item = _state("northwind/storefront")[2]["approvers"]
        return item["state"], item.get("code"), item["detail"]

    assert line() == ("done", None, "alice, bob")  # no run yet: the people named here
    ee_steps._append_run({**run, "run_id": "r_1", "approvers": ["alice", "bob"]})
    assert line() == ("done", None, "alice, bob")
    ee_steps._append_run({**run, "run_id": "r_2", "approvers": ["Alice"]})
    assert line() == ("done", "rule_file_narrows",
                      "Alice (the repository's merge rule file narrows the list named here: alice, bob).")
    ee_steps._append_run({**run, "run_id": "r_3", "outcome": "refused", "error": "no_approvers", "approvers": []})
    assert line() == ("warn", "rule_file_excludes_all",
                      "Nobody counts: the repository's merge rule file names none of alice, bob.")
    # the list changed after that run: the record names somebody else, so it says nothing about today's list
    ee_steps._append_run({**run, "run_id": "r_4", "approvers": ["carol"]})
    assert line() == ("done", None, "alice, bob")
    # an empty list: nobody is named, whatever the rule file's last run had
    stand.roles["bindings"]["storefront"]["humans"] = []
    stand.save()
    assert line() == ("todo", "no_approvers", "Nobody named: nothing is merged until somebody is.")
    # no humans key at all (ee-config alone) and the rule file names people: said as such
    del stand.roles["bindings"]["storefront"]["humans"]
    stand.save()
    assert line() == ("done", "rule_file_approvers",
                      "carol (named in the repository's merge rule file; name people here to limit who counts).")


def test_the_merging_line_names_no_other_gateway(stand):
    """#568: whether this gateway merges a repository is its own switch; the line never speaks
    of another gateway."""
    _storefront(stand)
    _mobile_api(stand, merger_off=True)
    on, off = _state("northwind/storefront")[2]["merging"], _state("northwind/mobile-api")[2]["merging"]
    assert on.get("code") != "merger_off_on_gateway" and "gateway" not in on["detail"]
    assert (off["state"], off["code"], off["detail"]) == ("todo", "merging_off", "Off. Approved merge requests stay open.")


def test_small_points_of_the_security_review(gw, app_data):  # noqa: F811
    """L1, L5, L6 and the general review's points 1, 2 and 9."""
    body = {"forge": "stand", "project": "ee-probe/calc", "roles": {"triager": "stand-triager", "merger": "stand-merger"},
            "crews": {"c_16218cc3": "stand-crew-alpha"}}
    from .test_ee_setup_routes import FORGE

    async def flow(call):
        await _setup_stand(call)
        # look-alike letters and a trailing newline are not logins, on either route
        for bad in ("\u0131rmerger", "\u0130van", "ee-\u017fweeper", "\u212aai"):
            await call("PUT", "/bindings/stand-calc/approvers", {"humans": [bad]}, status=400)
            await call("PUT", "/bindings/stand-calc", {**body, "humans": [bad]}, status=400)
        await call("PUT", "/bindings/stand-calc", {**body, "humans": ["alice\n"]}, status=400)
        assert (await call("PUT", "/bindings/stand-calc/approvers", {"humans": ["alice\n"]}))["humans"] == ["alice"]
        # an unreadable steps.json: whether the binding merges cannot be told, so the names are not changed
        ee_steps.steps_path().write_text("not json")
        broken = await call("PUT", "/bindings/stand-calc/approvers", {"humans": ["lead"]}, status=409)
        ee_steps.steps_path().unlink()
        # emptying an empty list leaves the switch of a binding that merges alone: its
        # built-in step may take the people from the repository's rule file
        await call("PUT", "/bindings/stand-calc/approvers", {"humans": []})
        await call("PUT", "/bindings/stand-calc/approvers", {"humans": ["ee-operator"]})
        await call("PUT", "/bindings/stand-calc/merger", {"enabled": True})
        ee_steps.put_step("stand-calc", "merger", {"kind": "builtin", "rules_file": ".issue-radar-ee/merge.yml"})
        roles = json.loads(ee_creds.roles_path().read_text())
        roles["bindings"]["stand-calc"]["humans"] = []
        ee_creds.save_roles(roles)
        await call("PUT", "/bindings/stand-calc/approvers", {"humans": []})
        untouched = _binding()["merger_off"] is False
        on_again = await call("PUT", "/bindings/stand-calc/merger", {"enabled": True})  # it is on already: no change
        assert on_again == {"id": "stand-calc", "enabled": True}
        # a config moved to a gateway where a crew's token no longer answers still saves its
        # people: a login that cannot be looked up is not an app account; one this gateway
        # KNOWS as an app account (recorded earlier) is refused all the same
        del FORGE["glpat-crew-0003"]
        try:
            unknown = await call("PUT", "/bindings/stand-calc", {**body, "humans": ["ee-crew-alpha"]})
            ee_merger.record_ref_logins(HOST, {"stand-crew-alpha": "ee-crew-alpha"})
            known = await call("PUT", "/bindings/stand-calc", {**body, "humans": ["ee-crew-alpha"]}, status=400)
            moved = await call("PUT", "/bindings/stand-calc", {**body, "humans": ["lead"]})
        finally:
            FORGE["glpat-crew-0003"] = ("ee-crew-alpha", 3, 30)
        assert unknown["humans"] == ["ee-crew-alpha"] and known["error"] == "approver_is_app_account"
        # deleting a binding takes its stored access check with it
        await call("POST", "/bindings/stand-calc/verify")
        stored = ee_repo_state._verify_path("stand-calc").exists()
        await call("PUT", "/bindings/stand-calc", {**body, "crews": {}})
        await call("DELETE", "/bindings/stand-calc")
        return broken, untouched, moved, stored

    broken, untouched, moved, stored = run(flow)
    assert broken["error"] == "config_invalid" and untouched and moved["humans"] == ["lead"]
    assert stored and not ee_repo_state._verify_path("stand-calc").exists()
    # a store that cannot be used reads as switched off
    ee_creds.roles_path().write_text("{")
    assert ee_gateway.merger_switched_off("stand-calc") is True and ee_gateway.step_runs("stand-calc", "merger") is False


# ---------------------------------------------- the stored access check (B6)


def test_the_access_check_is_stored_read_back_and_goes_stale(gw, app_data):  # noqa: F811
    base = {"forge": "stand", "project": "ee-probe/calc", "roles": {"triager": "stand-triager", "merger": "stand-merger"}}

    async def flow(call):
        await _setup_stand(call)
        await call("GET", "/bindings/nope/verify", status=404)
        never = await call("GET", "/bindings/stand-calc/verify")
        ran = await call("POST", "/bindings/stand-calc/verify")
        stored = await call("GET", "/bindings/stand-calc/verify")
        await call("PUT", "/bindings/stand-calc", {**base, "crews": {}})  # the crews changed
        crews = await call("GET", "/bindings/stand-calc/verify")
        await call("PUT", "/bindings/stand-calc", {**base, "crews": {"c_16218cc3": "stand-crew-alpha"}})
        back = await call("GET", "/bindings/stand-calc/verify")
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST, "roles": {"operator": "stand-operator"}})
        roles = await call("GET", "/bindings/stand-calc/verify")  # a role changed
        await call("PUT", "/forges/stand", {"kind": "gitlab", "host": HOST,
                                            "roles": {"operator": "stand-operator", "automation": "stand-automation"}})
        return never, ran, stored, crews, back, roles

    never, ran, stored, crews, back, roles = run(flow)
    assert never == {"binding": "stand-calc", "at": None, "ok": None, "problems": [], "warnings": [], "roles": [],
                     "factory_logins": {"crew": [], "triager": [], "merger": []}, "stale": False}
    assert stored == {"binding": "stand-calc", "at": "2026-11-08T00:00:00+00:00", "stale": False,
                      **{k: ran[k] for k in ("ok", "problems", "warnings", "roles", "factory_logins")}}
    # #530: the logins factory.yml names are exactly verify's own logins of those roles.
    login = {e["role"]: e.get("login") for e in ran["roles"]}
    assert ran["factory_logins"] == {"crew": [login["crew:c_16218cc3"]], "triager": [login["triager"]],
                                     "merger": [login["merger"]]}
    assert all(ran["factory_logins"].values())
    assert stored["ok"] is True and len(stored["roles"]) == 5
    assert (crews["stale"], back["stale"], roles["stale"]) == (True, False, True)
    path = app_data / "verify" / "stand-calc.json"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert not [s for s in SECRETS if s in path.read_text()]
    # a replaced token file makes it stale too; a file that is not a stored check reads as "never ran"
    os.utime(ee_creds.secrets_dir() / "stand-merger", ns=(1, 1))
    assert ee_repo_state.get_verify("stand-calc")["stale"] is True
    path.write_text("{}")
    assert ee_repo_state.get_verify("stand-calc")["at"] is None


# ------------------------------------------------- the factory in the repository

MERGER_FILE = {"kind": "command", "run": ["python3", "-I", "factory/factory-merger.py", "--once"]}


def _with_step(stand, monkeypatch, tmp_path, files=None, spec=MERGER_FILE):
    """northwind/storefront with every other line done and a merger step that runs on this gateway.
    *files*: what the step run's checkout of the default branch holds (``None``: no run yet)."""
    _storefront(stand)
    monkeypatch.setattr(ee_repo_state, "_steps", lambda: {"storefront": {"merger": spec}})
    monkeypatch.setattr(ee_gateway, "step_runs", lambda _bid, _step: True)
    monkeypatch.setattr(ee_repo_state, "factory_state", FACTORY_STATE)  # the app's own reading
    if files is not None:
        wt = tmp_path / "checkout"
        wt.mkdir()
        for name, text in files.items():
            (wt / name).parent.mkdir(parents=True, exist_ok=True)
            (wt / name).write_text(text)
        ee_steps._keep_repo_facts("storefront", "main", wt)  # what every step run does with its checkout
    (row,) = ee_repo_state.repos_state()["repos"]
    assert [i["key"] for i in row["items"]] == [*KEYS, "factory"]
    assert [i["state"] for i in row["items"][:4]] == ["done"] * 4
    return row, row["items"][-1]


FACTORY_YML = "humans: [maria.keller, tom.reyes]\ntiers:\n  one: {label: 'tier::1', automerge: true}\n  two: {label: 'tier::2'}\n"
BOTH = {"factory.yml": FACTORY_YML, "factory/factory-merger.py": "print('merger')\n"}


def test_a_repository_without_the_factory_is_not_set_up(stand, monkeypatch, tmp_path):
    row, line = _with_step(stand, monkeypatch, tmp_path, files={"README.md": "hello\n"})
    assert (line["key"], line["state"], line["code"]) == ("factory", "todo", "factory_not_installed")
    assert line["detail"] == ("The factory is not installed in this repository: factory.yml and factory/factory-merger.py "
                              "were not on the default branch when a step last read it; the Carrier factory installer puts it there "
                              '(its README.md, "Use it").')
    assert line["missing"] == ["factory.yml", "factory/factory-merger.py"]
    assert row["status"] == "unfinished" and row["left"] >= 1
    assert row["factory"] == {"state": "missing", "read_here": True, "config": "absent", "merger_file": "absent",
                              "missing": ["factory.yml", "factory/factory-merger.py"], "unreadable": [],
                              "merger_step": "factory", "steps": ["merger"], "stopped_by": [], "merger_here": True}


def test_one_missing_file_is_named_alone(stand, monkeypatch, tmp_path):
    row, line = _with_step(stand, monkeypatch, tmp_path, files={"factory.yml": FACTORY_YML})
    assert line["missing"] == ["factory/factory-merger.py"] and row["status"] == "unfinished"
    assert "repository: factory/factory-merger.py was not on the default branch when a step last read it" in line["detail"]


def test_a_file_that_is_there_and_cannot_be_used_is_not_called_missing(stand, monkeypatch, tmp_path):
    row, line = _with_step(stand, monkeypatch, tmp_path, files={**BOTH, "factory.yml": "- just\n- a list\n"})
    assert (line["state"], line["code"], line["unreadable"]) == ("todo", "factory_unreadable", ["factory.yml"])
    assert line["detail"].startswith("factory.yml on the default branch cannot be used:") and "missing" not in line
    assert "not installed" not in line["detail"] and "not on the default branch" not in line["detail"]
    assert "at most 256 KB" in line["detail"]
    assert row["status"] == "unfinished" and row["factory"]["state"] == "unreadable"
    assert (row["factory"]["config"], row["factory"]["merger_file"]) == ("unreadable", "ok")


def test_what_a_step_that_runs_here_has_not_read_yet_is_not_called_set_up(stand, monkeypatch, tmp_path):
    row, line = _with_step(stand, monkeypatch, tmp_path)
    assert (line["state"], line["code"]) == ("wait", "factory_unread") and row["status"] == "unfinished"
    assert row["factory"]["state"] == "unknown" and row["factory"]["read_here"] is True and row["left"] >= 1
    assert line["detail"] == "Not read yet: no step of this repository has read its default branch on this gateway."
    # one reading per row: the line and the object never disagree
    assert row["items"][-1] is line


NOT_READ = "Not read here: no step of this repository runs on this gateway, so it has not read the repository's factory."
ELSEWHERE = "If another gateway runs this repository's steps, look there."


def test_a_gateway_that_has_not_read_the_factory_never_calls_the_repository_set_up(stand, monkeypatch, tmp_path):
    """Seen live: with no step of the repository running here, a repository without any
    factory file read "Set up and working, 6 of 6 done"."""
    row, line = _with_step(stand, monkeypatch, tmp_path, files={"README.md": "no factory here\n"})
    assert line["code"] == "factory_not_installed"  # while a step runs here, the page says what it read
    monkeypatch.setattr(ee_gateway, "step_runs", lambda _bid, step: False)
    monkeypatch.setattr(ee_gateway, "_shims_down", lambda: False)
    monkeypatch.setattr(ee_gateway, "merger_switched_off", lambda _bid: False)
    monkeypatch.setattr(ee_gateway, "role_here", lambda _bid, _role, _roles=None: False)  # no merger account here
    (row,) = ee_repo_state.repos_state()["repos"]
    # the factory's merger is the step and no factory.yml was read: who approves is not known here either
    assert [i["state"] for i in row["items"][:5]] == ["done"] * 4 + ["warn"]
    assert row["status"] == "unfinished" and row["left"] >= 1  # never "working"
    assert row["items"][-1] == {
        "key": "factory", "state": "wait", "code": "factory_not_read_here",
        "detail": f'{NOT_READ} To read it here, {GIVE_MERGER}. {ELSEWHERE}'}
    # an older reading says nothing about today, in either direction
    assert row["factory"] == {"state": "unknown", "read_here": False, "config": None, "merger_file": None,
                              "missing": [], "unreadable": [], "merger_step": "factory", "steps": ["merger"],
                              "stopped_by": ["merger_no_account"], "merger_here": False}


GIVE_TRIAGER = "give the triager an account of its own in its row (Merging and triage)"
GIVE_MERGER = "give the merger an account of its own in its row (Merging and triage)"


def test_the_line_names_what_keeps_the_steps_from_running_here(stand, monkeypatch):
    _storefront(stand)
    monkeypatch.setattr(ee_repo_state, "factory_state", FACTORY_STATE)
    here = {"triager": True, "merger": True}  # #568: whether the row has an account of its own here
    down, merging_off = [False], [False]
    monkeypatch.setattr(ee_gateway, "role_here", lambda bid, role, _roles=None: here[role] and not (
        role == "merger" and merging_off[0]) and not (role == "triager" and ee_gateway.triager_switched_off(bid)))
    monkeypatch.setattr(ee_gateway, "_shims_down", lambda: down[0])
    monkeypatch.setattr(ee_gateway, "merger_switched_off", lambda _bid: merging_off[0])
    step = {"kind": "command", "run": ["true"]}

    def said(*names):
        found = ee_repo_state.factory_state({"storefront": {n: step for n in names}}, "storefront")
        line = ee_repo_state._factory_item(found)
        assert line["code"] == "factory_not_read_here" and line["detail"].startswith(NOT_READ + " ")
        assert line["detail"].endswith(" " + ELSEWHERE) and found["read_here"] is False
        return found["stopped_by"], line["detail"][len(NOT_READ) + 1:-len(ELSEWHERE) - 1]

    here.update(triager=False, merger=False)
    assert said("triager", "merger") == (["merger_no_account", "triager_no_account"],
                                         f"To read it here, {GIVE_TRIAGER} or {GIVE_MERGER}.")
    # only the row of a step the repository has is named
    assert said("triager") == (["triager_no_account"], f"To read it here, {GIVE_TRIAGER}.")
    assert said("merger") == (["merger_no_account"], f"To read it here, {GIVE_MERGER}.")
    # the merger has an account, merging is switched off for the repository
    here.update(merger=True)
    merging_off[0] = True
    assert said("merger") == (["merging_off"], "To read it here, turn merging on for this repository.")
    assert said("triager", "merger") == (["merging_off", "triager_no_account"],
                                         f"To read it here, {GIVE_TRIAGER} or turn merging on for this repository.")
    # #496: the triager has an account, triage is switched off for the repository
    here.update(triager=True)
    monkeypatch.setattr(ee_gateway, "triager_switched_off", lambda _bid: True)
    assert said("triager", "merger") == (["merging_off", "triage_off"], "To read it here, turn merging on for this "
                                         "repository or turn triage on for this repository (Merging and triage).")
    monkeypatch.setattr(ee_gateway, "triager_switched_off", lambda _bid: False)
    # the shims are down: no switch is the repair
    merging_off[0], down[0] = False, True
    assert said("triager", "merger") == (["shims_down"], "The app's shims are not installed on this gateway (see the "
                                         "Setup page), so no step runs.")
    # a step that runs: read here, nothing stops it
    down[0] = False
    found = ee_repo_state.factory_state({"storefront": {"merger": step}}, "storefront")
    assert found["read_here"] is True and found["stopped_by"] == []


def test_a_repository_with_no_step_at_all_is_read_by_the_old_sweep_that_merges_it(stand, monkeypatch, tmp_path):
    # A GitLab binding the old sweep merges for: every other line done, and no step. #708: the
    # sweep reads the default branch itself (ee_merger.factory_waits), so its reading is today's.
    _storefront(stand)
    monkeypatch.setattr(ee_repo_state, "factory_state", FACTORY_STATE)
    monkeypatch.setattr(ee_gateway, "step_runs", lambda _bid, _step: True)  # it merges here
    (row,) = ee_repo_state.repos_state()["repos"]
    assert [i["state"] for i in row["items"][:6]] == ["done"] * 6
    assert (row["status"], row["left"]) == ("unfinished", 1)
    assert row["items"][-1] == {
        "key": "factory", "state": "wait", "code": "factory_unread",
        "detail": "Not read yet: no step of this repository has read its default branch on this gateway."}
    assert row["factory"]["steps"] == [] and row["factory"]["read_here"] is True and row["factory"]["merger_here"]
    # once the sweep read a default branch with the factory in it, the line offers the switch
    wt = tmp_path / "checkout"
    for name, text in BOTH.items():
        (wt / name).parent.mkdir(parents=True, exist_ok=True)
        (wt / name).write_text(text)
    ee_steps._keep_repo_facts("storefront", "main", wt)
    (row,) = ee_repo_state.repos_state()["repos"]
    assert (row["items"][-1]["state"], row["items"][-1]["code"]) == ("todo", "factory_merger_not_used")
    # merging off on this gateway: nothing reads it here, as before
    monkeypatch.setattr(ee_gateway, "step_runs", lambda _bid, _step: False)
    (row,) = ee_repo_state.repos_state()["repos"]
    assert row["items"][-1] == {
        "key": "factory", "state": "wait", "code": "factory_not_read_here",
        "detail": f"{NOT_READ} It has no triager or merger step in this gateway's config. {ELSEWHERE}"}
    assert row["factory"]["read_here"] is False and row["factory"]["stopped_by"] == []


OTHER_STEP = ("Installed, as a step last read the default branch. Its merger step is not the factory's own merger "
              "file; the switch puts the factory's merger in its place.")
SWITCH_WAITS = ("Installed, as a step last read the default branch. This gateway merges it, and not with the "
                "factory's own merger, so nothing is merged until you say yes to the switch.")


def test_the_factory_line_is_done_with_both_files_and_says_which_merger_runs(stand, monkeypatch, tmp_path):
    row, line = _with_step(stand, monkeypatch, tmp_path, files=BOTH)
    assert line == {"key": "factory", "state": "done", "detail": "Installed, as a step last read the default branch."}
    assert row["factory"]["state"] == "installed" and row["factory"]["merger_step"] == "factory"
    for spec, name in (({"kind": "builtin"}, "builtin"), ({"kind": "command", "run": ["python3", "other.py"]}, "other"),
                       ({"kind": "command", "run": "factory/factory-merger.py"}, "other")):
        found = ee_repo_state.factory_state({"storefront": {"merger": spec}}, "storefront")
        assert (found["state"], found["merger_step"]) == ("installed", name)
        # #708: a line to do where this gateway merges: the built-in rule merges nothing until a yes to the
        # switch (ee_use_factory); a command step of its own still runs and is not called stopped
        assert ee_repo_state._factory_item(found) == {
            "key": "factory", "state": "todo", "code": "factory_merger_not_used",
            "detail": SWITCH_WAITS if name == "builtin" else OTHER_STEP}
    # only a triager step: the files are read, and no merger step is named
    found = ee_repo_state.factory_state({"storefront": {"triager": {"kind": "command", "run": ["true"]}}}, "storefront")
    assert (found["state"], found["merger_step"]) == ("installed", None)
    assert ee_repo_state._factory_item(found) == {
        "key": "factory", "state": "todo", "code": "factory_merger_not_used", "detail": SWITCH_WAITS}
    # #708: where this gateway does not merge, there is nothing to do on this line: Merges here puts it in place
    monkeypatch.setattr(ee_gateway, "step_runs", lambda _bid, step: step == "triager")
    found = ee_repo_state.factory_state({"storefront": {"triager": {"kind": "command", "run": ["true"]}}}, "storefront")
    assert found["merger_here"] is False
    assert ee_repo_state._factory_item(found) == {
        "key": "factory", "state": "done",
        "detail": "Installed, as a step last read the default branch. This gateway does not merge it; turning on "
                  "Merges here (Merging and triage) puts the factory's merger in place."}
    # no step for the repository: nothing reads it here
    assert ee_repo_state.factory_state({}, "storefront")["merger_step"] is None


def test_a_merger_whose_newest_run_failed_is_not_called_on_or_working(stand, monkeypatch, tmp_path):
    """Seen live: every run of the factory's merger failed with HTTP 403, and the block said
    "Set up and working" and "Merging after approval: On"."""
    row, _line = _with_step(stand, monkeypatch, tmp_path, files=BOTH)
    merging = lambda: {i["key"]: i for i in ee_repo_state.repos_state()["repos"][0]["items"]}["merging"]  # noqa: E731
    assert row["status"] == "working" and merging()["detail"] == "On."
    said = "HTTP 403 on PUT /repos/northwind/storefront/pulls/5/merge: Resource not accessible by integration"
    ee_steps._append_run({"run_id": "r_1", "binding": "storefront", "step": "merger", "kind": "command",
                          "outcome": "failed", "error": "exit_1", "summary": said, "ended_at": "2026-11-12T07:00:00Z"})
    (row,) = ee_repo_state.repos_state()["repos"]
    line = merging()
    assert (line["state"], line["code"]) == ("warn", "exit_1")
    assert line["detail"] == "On, but the merger's last run failed: " + said  # the run's own words
    assert row["status"] != "working" and row["left"] == 1
    # a run without words still does not read as "On."
    ee_steps._append_run({"run_id": "r_2", "binding": "storefront", "step": "merger", "kind": "command",
                          "outcome": "failed", "ended_at": "2026-11-12T07:01:00Z"})
    assert merging()["detail"] == "On, but the merger's last run failed: no reason was recorded"
    assert merging()["code"] == "merger_run_failed"
    # a run that was killed is a run that failed
    ee_steps._append_run({"run_id": "r_2t", "binding": "storefront", "step": "merger", "kind": "command",
                          "outcome": "timeout", "summary": "killed after 600 s", "ended_at": "2026-11-12T07:01:30Z"})
    assert merging()["detail"] == "On, but the merger's last run failed: killed after 600 s"
    # the same for the built-in merger
    monkeypatch.setattr(ee_repo_state, "_steps", lambda: {"storefront": {"merger": {"kind": "builtin"}}})
    assert (merging()["state"], merging()["code"]) == ("warn", "merger_run_failed")
    monkeypatch.setattr(ee_repo_state, "_steps", lambda: {"storefront": {"merger": MERGER_FILE}})
    # the newest run decides: one that ended well says "On." again
    ee_steps._append_run({"run_id": "r_3", "binding": "storefront", "step": "merger", "kind": "command",
                          "outcome": "ok", "summary": "merged nothing", "ended_at": "2026-11-12T07:02:00Z"})
    assert merging()["detail"] == "On."


def test_with_the_factorys_merger_the_approvers_line_says_factory_yml_decides(stand, monkeypatch, tmp_path):
    """Security review B1, after the change: the factory's merger is handed no list of people, so the
    line must not show the page's people as the list in force."""
    line = lambda: {i["key"]: i for i in ee_repo_state.repos_state()["repos"][0]["items"]}["approvers"]  # noqa: E731
    _with_step(stand, monkeypatch, tmp_path, files=BOTH)
    assert line() == {
        "key": "approvers", "state": "done", "code": "factory_decides",
        "detail": "factory.yml on the default branch decides, not a list on this page. As a step last read it: "
                  "maria.keller, tom.reyes. Merged with no approval: tier::1.",
        "factory_humans": ["maria.keller", "tom.reyes"], "factory_automerge": ["tier::1"]}
    # a factory.yml that names nobody: said, and not "done"
    wt = tmp_path / "checkout"
    (wt / "factory.yml").write_text("tiers:\n  one: {label: 'tier::1'}\n")
    ee_steps._keep_repo_facts("storefront", "main", wt)
    assert (line()["state"], line()["detail"]) == (
        "warn", "factory.yml on the default branch decides, not a list on this page. As a step last read it: "
                "it names nobody. Nothing is merged with no approval.")

    # not kept yet (a reading from before this build): said, the page's people are still not shown as in force
    (wt / "factory.yml").write_text("- not a mapping\n")
    ee_steps._keep_repo_facts("storefront", "main", wt)
    assert line()["state"] == "warn" and "maria.keller" not in line()["detail"] and "not known here" in line()["detail"]
    # the built-in merger: the page's people, as before
    monkeypatch.setattr(ee_repo_state, "_steps", lambda: {"storefront": {"merger": {"kind": "builtin"}}})
    assert (line()["state"], line()["detail"], line().get("code")) == ("done", "maria.keller", None)


def _checked_app(bid, permissions):
    """The stored access check of *bid*, with the merger read as a GitHub App that has *permissions*."""
    doc = json.loads(ee_repo_state._verify_path(bid).read_text())
    for entry in doc["roles"]:
        if entry["role"] == "merger":
            entry.update(login="acme-merger[bot]", app_permissions=permissions)
    ee_repo_state._verify_path(bid).write_text(json.dumps(doc))


def test_the_factory_line_names_the_rights_the_mergers_app_lacks_and_where_to_grant_them(stand, monkeypatch, tmp_path):
    row, line = _with_step(stand, monkeypatch, tmp_path, files=BOTH)
    assert line["state"] == "done" and ee_repo_state.merger_rights("storefront") is None  # no App was read
    built_in = {"metadata": "read", "contents": "write", "pull_requests": "read", "checks": "read", "statuses": "read",
                "workflows": "write"}
    # #570: an App made before Workflows was the merger's own right: the line names it too.
    _checked_app("storefront", {k: v for k, v in built_in.items() if k != "workflows"})
    assert ee_repo_state.merger_rights("storefront") == {
        "login": "acme-merger[bot]",
        "missing": "Pull requests: Read and write · Workflows: Read and write · Issues: Read and write · Actions: Read-only"}
    _checked_app("storefront", built_in)  # the App the dashboard made for the built-in merger (#570: with Workflows)
    assert ee_repo_state.merger_rights("storefront") == {
        "login": "acme-merger[bot]",
        "missing": "Pull requests: Read and write · Issues: Read and write · Actions: Read-only"}
    (row,) = ee_repo_state.repos_state()["repos"]
    line = row["items"][-1]
    assert (line["state"], line["code"]) == ("warn", "factory_merger_rights") and row["status"] != "working"
    assert "acme-merger[bot] had no Pull requests: Read and write · Issues: Read and write · Actions: Read-only" in line["detail"]
    assert "the App's settings, Permissions and events, Save changes" in line["detail"]
    assert "accept the new permissions on the App's installation" in line["detail"]
    assert "This app cannot change an App's permissions" in line["detail"] and line["detail"].endswith("Then check access again.")
    # said before "does not report": an older run that ended well must not hide why the runs fail now
    ee_steps._append_run({"run_id": "r_1", "binding": "storefront", "step": "merger", "kind": "command",
                          "outcome": "ok", "summary": "merged nothing", "ended_at": "2026-11-12T07:00:00Z"})
    assert ee_repo_state.repos_state()["repos"][0]["items"][-1]["code"] == "factory_merger_rights"
    # nobody named a merger: the entry is the automation account's App, which is not told to take a merger's rights
    doc = json.loads(ee_repo_state._verify_path("storefront").read_text())
    fallen = {**doc, "roles": [{**e, "falls_back_to": "automation"} if e["role"] == "merger" else e for e in doc["roles"]]}
    ee_repo_state._verify_path("storefront").write_text(json.dumps(fallen))
    assert ee_repo_state.merger_rights("storefront") is None
    ee_repo_state._verify_path("storefront").write_text(json.dumps(doc))
    # the built-in merger needs none of them: nothing is said while it is the step
    monkeypatch.setattr(ee_repo_state, "_steps", lambda: {"storefront": {"merger": {"kind": "builtin"}}})
    assert ee_repo_state.repos_state()["repos"][0]["items"][-1]["code"] == "factory_merger_not_used"
    monkeypatch.setattr(ee_repo_state, "_steps", lambda: {"storefront": {"merger": MERGER_FILE}})
    # granted and checked again: the rights are no longer the line's subject (the run without a report is)
    _checked_app("storefront", {**built_in, "pull_requests": "write", "issues": "write", "actions": "read"})
    assert ee_repo_state.repos_state()["repos"][0]["items"][-1]["code"] == "factory_merger_no_report"
    monkeypatch.setattr(ee_merger_report, "latest", lambda _bid: ("ok", {"version": 1}, "2026-11-12T07:02:00Z"))
    assert ee_repo_state.repos_state()["repos"][0]["items"][-1]["state"] == "done"


def test_a_factory_merger_whose_newest_good_run_has_no_report_is_told_to_update(stand, monkeypatch, tmp_path):
    row, line = _with_step(stand, monkeypatch, tmp_path, files=BOTH)
    assert line["state"] == "done" and row["status"] == "working"  # no run of the merger is recorded: nothing is said
    ee_steps._append_run({"run_id": "r_1", "binding": "storefront", "step": "merger", "kind": "command",
                          "outcome": "ok", "summary": "merged nothing", "ended_at": "2026-11-12T07:00:00Z"})
    (row,) = ee_repo_state.repos_state()["repos"]
    assert row["items"][-1] == {"key": "factory", "state": "warn", "code": "factory_merger_no_report",
                                "detail": "The merger in this repository does not report; update the factory."}
    assert row["status"] == "unfinished" and row["factory"]["state"] == "installed"
    # a run that failed says nothing about the merger's age
    ee_steps._append_run({"run_id": "r_2", "binding": "storefront", "step": "merger", "kind": "command",
                          "outcome": "failed", "error": "exit_1", "ended_at": "2026-11-12T07:01:00Z"})
    assert ee_repo_state.repos_state()["repos"][0]["items"][-1]["code"] == "factory_merger_no_report"
    # a merger that reports: the line is done; a merger that is not the factory's file: a line to do
    monkeypatch.setattr(ee_merger_report, "latest", lambda _bid: ("ok", {"version": 1}, "2026-11-12T07:02:00Z"))
    assert ee_repo_state.repos_state()["repos"][0]["items"][-1] == {
        "key": "factory", "state": "done", "detail": "Installed, as a step last read the default branch."}
    monkeypatch.setattr(ee_merger_report, "latest", lambda _bid: ("none", None, ""))
    monkeypatch.setattr(ee_repo_state, "_steps", lambda: {"storefront": {"merger": {"kind": "command", "run": ["other"]}}})
    assert ee_repo_state.repos_state()["repos"][0]["items"][-1]["code"] == "factory_merger_not_used"


def test_the_report_line_never_hides_a_missing_factory():
    found = {"state": "installed", "read_here": True, "config": "ok", "merger_file": "ok", "missing": [],
             "unreadable": [], "merger_step": "factory"}
    assert ee_repo_state._factory_item(found, reports=False) == {
        "key": "factory", "state": "warn", "code": "factory_merger_no_report",
        "detail": "The merger in this repository does not report; update the factory."}
    assert ee_repo_state._factory_item(found, reports=True)["state"] == "done"
    # A repository without the factory is said as that, whatever its merger reports.
    missing = {**found, "state": "missing", "merger_file": "absent", "missing": ["factory/factory-merger.py"]}
    assert ee_repo_state._factory_item(missing, reports=False)["code"] == "factory_not_installed"


def test_factory_logins_are_verifys_own_logins():
    """#530: what Configure writes into factory.yml is read off verify's rows; a
    role with no account of its own (#568: never automation's) has no login to name, and a
    triage crew on the triager's account is the triager, not a crew."""
    rows = [
        {"role": "operator", "ref": "op", "login": "lead"},
        {"role": "automation", "ref": "auto", "login": "acme-ee-calc-automation[bot]"},
        {"role": "triager", "ref": "trg", "login": "acme-ee-calc-triager[bot]"},
        {"role": "merger", "ref": None, "error": "credential_not_found"},
        {"role": "crew:c_1", "ref": "c1", "login": "acme-ee-calc-crew-alpha[bot]"},
        {"role": "crew:c_2", "ref": "trg", "login": "acme-ee-calc-triager[bot]"},
        {"role": "crew:c_3", "ref": None, "error": "credential_missing"},
    ]
    assert ee_setup_routes.factory_logins(rows) == {
        "crew": ["acme-ee-calc-crew-alpha[bot]"], "triager": ["acme-ee-calc-triager[bot]"], "merger": []}
    rows[3] = {"role": "merger", "ref": "mrg", "login": "acme-ee-calc-merger[bot]"}
    assert ee_setup_routes.factory_logins(rows)["merger"] == ["acme-ee-calc-merger[bot]"]
