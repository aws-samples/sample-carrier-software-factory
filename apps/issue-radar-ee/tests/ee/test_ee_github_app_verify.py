"""EE #45: binding verify for roles that are GitHub Apps.

GitHub answers an App's installation token on ``GET /repos/{owner}/{repo}`` with
``permissions`` all false. What the App may do is in the answer of the token mint
(``POST /app/installations/{id}/access_tokens``), which ``ee_creds`` keeps with
the token. Every GitHub answer here is hand-written in the shape GitHub's REST
documentation gives; nothing in this file was checked against github.com.

The forge is faked at ``ee_creds._http_post`` (the mint, one installation per
role) and at the ``github_client`` functions verify calls.
"""

from __future__ import annotations

import json
import time

import pytest

from kirocrew_ee.issue_radar.backend import (
    ee_creds,
    ee_forge_gate,
    ee_permissions,
    ee_setup_routes,
    ee_triage,
    github_client,
    identity,
)
from kirocrew_ee.issue_radar.backend.errors import ProviderCliError

from .test_ee_config import cfg  # noqa: F401 - a fixture
from .test_ee_setup_routes import gw, run  # noqa: F401 - gw is a fixture

CREW = "c_16218cc3"
#: What GitHub answers an installation token on GET /repos/{owner}/{repo} (#45).
ALL_FALSE = {"admin": False, "maintain": False, "push": False, "triage": False, "pull": False}
#: The permissions each role's App has when it is set up as the guides say: the
#: one table (#48), plus Metadata, which GitHub sets by itself.
DOCUMENTED = {role: {"metadata": "read", **ee_permissions.github(role)}
              for role in ("automation", "crew", "triager", "merger")}
#: App name -> installation id; the credential reference is ``gh-<name>``.
INSTALLATION = {"automation": 11, "crew": 12, "triager": 13, "merger": 14}
ROLES = ("automation", f"crew:{CREW}", "triager", "merger")
PAT = "ghp_m45personal0001"


@pytest.fixture
def gh(gw, monkeypatch):  # noqa: F811 - the fixture of test_ee_setup_routes
    """Four Apps as documented. A test changes ``mint`` (App name -> the mint
    answer's fields, or an HTTP status) and ``repo`` (role -> the
    ``permissions`` of GET /repos, or an exception) before it runs verify."""
    state = {
        "mint": {name: {"permissions": dict(perms), "repository_selection": "selected"}
                 for name, perms in DOCUMENTED.items()},
        "repo": {}, "minted": [], "gate": [],
        # #713: the environment `factory` as GitHub answers it (None: 404) and its branch rules.
        "env": None, "policies": [], "env_reads": [],
    }
    monkeypatch.setattr(ee_creds, "_app_jwt", lambda ref, spec, roles, secs: "jwt-of-" + ref)
    monkeypatch.setattr(ee_creds, "_MEM_CACHE", {})
    by_installation = {str(i): name for name, i in INSTALLATION.items()}

    def post(url, headers):
        name = by_installation[url.split("/")[-2]]
        answer = state["mint"][name]
        state["minted"].append(name)
        if isinstance(answer, int):
            return answer, b'{"message": "no"}'
        expires = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 3600))
        return 201, json.dumps({"token": f"ghs_m45{name}{len(state['minted'])}", "expires_at": expires, **answer}).encode()

    monkeypatch.setattr(ee_creds, "_http_post", post)

    def answer_for_role():
        answer = state["repo"].get(identity.current_role(), ALL_FALSE)
        if isinstance(answer, Exception):
            raise answer
        return answer

    def login(**_kw):
        # The login of the credential the acting role is mapped to: gh-<name> -> ee-<name>[bot].
        role, roles = identity.current_role(), ee_creds.load_roles()
        binding = roles["bindings"].get("gh-calc") or {}
        ref = (binding.get("crews") or {}).get(role.removeprefix("crew:")) or (binding.get("roles") or {}).get(role) \
            or (roles["forges"]["gh"].get("roles") or {}).get(role)
        return f"ee-{ref.removeprefix('gh-')}[bot]" if ref else "the-owner"

    def repo_access(owner, repo, **_kw):
        return {"full_name": f"{owner}/{repo}", "private": True, "permissions": answer_for_role()}

    def gh_api(path, jq="", paginate=True, **_kw):
        if path == "repos/acme/calc":
            if jq.startswith("{b:"):
                return [{"b": "main"}]
            return [{"v": {"default_branch": "main", "permissions": answer_for_role()}}]
        if path == "repos/acme/calc/branches/main":
            return [{"p": True}]
        if path.startswith("repos/acme/calc/environments/factory"):
            state["env_reads"].append((identity.current_role(), path))
            if state["env"] is None:
                raise ProviderCliError(f"gh api {path} failed: HTTP 404")
            if path.endswith("/deployment-branch-policies?per_page=100"):
                return [{"v": {"total_count": len(state["policies"]), "branch_policies": state["policies"]}}]
            return [{"v": state["env"]}]
        raise ProviderCliError(f"gh api {path} failed: HTTP 404")

    monkeypatch.setattr(github_client, "get_current_login", login)
    monkeypatch.setattr(github_client, "verify_repo_access", repo_access)
    monkeypatch.setattr(github_client, "_run_gh_api", gh_api)

    def gate(get, owner, repo, branch, merger_login, *, merger_admin=None, machine_logins=frozenset()):
        state["gate"].append(merger_admin)
        return ee_forge_gate.unverified("not read in this test")

    monkeypatch.setattr(ee_forge_gate, "github_gate", gate)
    return state


async def _bind(call, *, roles=("triager", "merger"), pat_for: str | None = None):
    """A GitHub forge with one App per role and a binding of acme/calc."""
    await call("PUT", "/forges/gh", {"kind": "github"})
    for name, installation in INSTALLATION.items():
        await call("POST", f"/credentials/gh-{name}-key/secret", {"value": f"-----BEGIN KEY-----\n{name}\n-----END KEY-----\n"})
        await call("PUT", f"/credentials/gh-{name}", {"kind": "github-app", "app_id": installation * 10,
                                                      "installation_id": installation, "private_key": f"gh-{name}-key"})
    if pat_for:
        await call("POST", f"/credentials/gh-{pat_for}/secret", {"value": PAT})
    await call("PUT", "/forges/gh", {"kind": "github", "roles": {"automation": "gh-automation"}})
    await call("PUT", "/bindings/gh-calc", {
        "forge": "gh", "project": "acme/calc", "roles": {r: f"gh-{r}" for r in roles},
        "crews": {CREW: "gh-crew"}, "humans": ["a-person"],
        "authors": {CREW: {"name": "EE Crew", "email": "ee-crew@example.invalid"}},
    })


def _verify(**kw):
    async def flow(call):
        await _bind(call, **kw)
        return await call("POST", "/bindings/gh-calc/verify")

    return run(flow)


def _codes(items, role=None):
    return sorted(p["code"] for p in items if role is None or p.get("role") == role)


def _detail(out, code, role):
    (hit,) = [p for p in out["problems"] if p["code"] == code and p["role"] == role]
    return hit["detail"]


# ------------------------------------------------------------- the level


@pytest.mark.parametrize("perms, app, level", [
    (ALL_FALSE, None, "unverified"),  # the all-false dict of #45, whatever the token
    (None, None, "unverified"),
    ({}, None, "unverified"),
    ("not an object", None, "unverified"),
    # A person's token: as before.
    ({**ALL_FALSE, "pull": True}, None, 10),
    ({**ALL_FALSE, "pull": True, "triage": True}, None, 20),
    ({**ALL_FALSE, "pull": True, "triage": True, "push": True}, None, 30),
    ({"admin": False, "maintain": True, "push": True, "triage": True, "pull": True}, None, 40),
    ({"admin": True, "maintain": True, "push": True, "triage": True, "pull": True}, None, 50),
    # A GitHub App: its own permissions.
    (ALL_FALSE, DOCUMENTED["automation"], 20),
    (ALL_FALSE, DOCUMENTED["triager"], 20),
    (ALL_FALSE, {"metadata": "read", "issues": "write"}, 20),  # a triager App with Issues only
    (ALL_FALSE, DOCUMENTED["merger"], 30),
    (ALL_FALSE, DOCUMENTED["crew"], 30),
    (ALL_FALSE, {**DOCUMENTED["crew"], "administration": "write"}, 50),
    (ALL_FALSE, {**DOCUMENTED["triager"], "organization_administration": "write"}, 50),  # org rulesets
    (None, DOCUMENTED["triager"], 20),  # no permissions object in the repository answer
    # Read is not write; Pull requests: write neither labels issues nor merges.
    (ALL_FALSE, {"metadata": "read", "issues": "read", "contents": "read", "administration": "read"}, 10),
    (ALL_FALSE, {"metadata": "read", "pull_requests": "write"}, 10),
    # Permissions verify does not know (extra, or renamed by GitHub) give nothing.
    (ALL_FALSE, {"metadata": "read", "workflows": "write", "checks": "write", "repository_contents": "write"}, 10),
    # "admin" is more than "write".
    (ALL_FALSE, {"administration": "admin"}, 50),
    # Both readable: the higher one counts, so nothing gets weaker.
    ({**ALL_FALSE, "pull": True, "admin": True}, DOCUMENTED["triager"], 50),
    ({**ALL_FALSE, "pull": True}, DOCUMENTED["merger"], 30),
])
def test_github_level(perms, app, level):
    assert ee_setup_routes._github_level(perms, app) == level


# ----------------------------------------------------------- binding verify


def test_documented_apps_pass_verify(gh):
    out = _verify()
    assert out["ok"] is True, out["problems"]
    rows = {e["role"]: e for e in out["roles"]}
    assert {r: rows[r]["access_level"] for r in ROLES} == {
        "automation": 20, f"crew:{CREW}": 30, "triager": 20, "merger": 30}
    assert rows["merger"]["can_merge"] is True
    assert rows["automation"]["can_push_default"] is False
    assert rows["triager"]["app_permissions"] == DOCUMENTED["triager"]
    # Nothing left to check by hand: no "could not read" warning for any role.
    assert "unverified" not in _codes(out["warnings"])
    # Each App has exactly what the table lists: nothing extra, nothing missing.
    assert not {"app_extra_permissions", "app_missing_permissions"} & set(_codes(out["warnings"]))
    # The forge-side gate knows the merger App has no Administration permission,
    # from a token issued for the gate itself, not from the cache.
    assert gh["gate"] == [False]
    assert gh["minted"].count("merger") == 2


def test_a_documented_triage_crew_passes(gh, monkeypatch):
    gh["mint"]["crew"]["permissions"] = dict(DOCUMENTED["triager"])
    monkeypatch.setattr(ee_triage, "load", lambda: {CREW: {"binding": "gh-calc", "prompt_file": "p.md"}})
    out = _verify()
    assert out["ok"] is True, out["problems"]
    assert "unverified" not in _codes(out["warnings"])


@pytest.mark.parametrize("app, role, permissions, code, names, extra", [
    ("triager", "triager", {"metadata": "read", "issues": "read"}, "role_cannot_label", "Issues: write", None),
    # #48: Pull requests: write is not the triager's to have, and is named too.
    ("triager", "triager", {"metadata": "read", "pull_requests": "write"}, "role_cannot_label", "Issues: write",
     "pull_requests"),
    # The merger's Workflows: write (#570) is there: only Contents is missing.
    ("merger", "merger", {"metadata": "read", "contents": "read", "pull_requests": "read", "workflows": "write"},
     "merger_cannot_merge", "Contents: write", None),
    # An App's permissions do not include each other: Administration does not merge
    # (and, #48, is not the merger's to have).
    ("merger", "merger", {"metadata": "read", "contents": "read", "administration": "write", "workflows": "write"},
     "merger_cannot_merge", "Contents: write", "administration"),
])
def test_an_app_missing_a_permission_fails_and_the_sentence_names_it(gh, app, role, permissions, code, names, extra):
    gh["mint"][app]["permissions"] = permissions
    out = _verify()
    assert out["ok"] is False
    assert _codes(out["problems"]) == sorted([code, *(["app_extra_permissions"] if extra else [])])
    detail = _detail(out, code, role)
    assert names in detail and "GitHub App" in detail and f"ee-{app}[bot]" in detail
    if extra:
        assert extra in _detail(out, "app_extra_permissions", role)


@pytest.mark.parametrize("app, role, extra, names", [
    ("crew", f"crew:{CREW}", {"administration": "write"}, "Administration: write"),
    ("automation", "automation", {"administration": "write"}, "Administration: write"),
    ("triager", "triager", {"administration": "write"}, "Administration: write"),
    ("triager", "triager", {"contents": "write"}, "Contents: write"),
    ("triager", "triager", {"contents": "write", "administration": "write"},
     "Administration: write and Contents: write"),
    ("crew", f"crew:{CREW}", {"organization_administration": "write"}, "Organization Administration: write"),
])
def test_an_app_with_too_much_is_too_privileged(gh, app, role, extra, names):
    gh["mint"][app]["permissions"].update(extra)
    out = _verify()
    assert "role_too_privileged" in _codes(out["problems"], role), out["problems"]
    assert names in _detail(out, "role_too_privileged", role)


def test_a_triage_crew_app_that_can_push_is_too_privileged(gh, monkeypatch):
    monkeypatch.setattr(ee_triage, "load", lambda: {CREW: {"binding": "gh-calc", "prompt_file": "p.md"}})
    out = _verify()  # the crew App has Contents: write, as a coding crew does
    # #48: and Pull requests: write, which the table gives a crew, not a triager.
    assert _codes(out["problems"]) == ["app_extra_permissions", "role_too_privileged"]
    assert "Contents: write" in _detail(out, "role_too_privileged", f"crew:{CREW}")
    extra = _detail(out, "app_extra_permissions", f"crew:{CREW}")
    assert "pull_requests" in extra and "contents" not in extra and "triager role" in extra


def test_a_triage_crew_app_with_administration_is_told_to_remove_it(gh, monkeypatch):
    gh["mint"]["crew"]["permissions"] = {**DOCUMENTED["triager"], "administration": "write"}
    monkeypatch.setattr(ee_triage, "load", lambda: {CREW: {"binding": "gh-calc", "prompt_file": "p.md"}})
    detail = _detail(_verify(), "role_too_privileged", f"crew:{CREW}")
    assert "Administration: write" in detail and "remove that" in detail and "Contents" not in detail


def test_no_named_triager_is_a_warning_and_is_never_judged_as_automation(gh):
    """#568: a triager nobody named does not act as automation, so automation's App is
    not asked to label; the unset row is a warning."""
    gh["mint"]["automation"]["permissions"] = {"metadata": "read", "contents": "write", "issues": "read"}
    out = _verify(roles=("merger",))
    assert ("role_cannot_label", "triager") not in {(p["code"], p["role"]) for p in out["problems"]}
    assert ("credential_not_found", "triager") in {(w["code"], w["role"]) for w in out["warnings"]}


def test_write_permissions_outside_the_table_are_a_problem(gh):
    """#48 (was a warning in #45): the table says what a role writes; anything
    else the App can write is refused, read access is not."""
    gh["mint"]["triager"]["permissions"].update(secrets="write", repository_hooks="write", actions="read")
    out = _verify()
    assert out["ok"] is False
    detail = _detail(out, "app_extra_permissions", "triager")
    assert "repository_hooks, secrets" in detail and "actions" not in detail and "triager role" in detail


#: Every permission a GitHub App can be given that some role of the table writes
#: or reads, and the three the #45 reviews named: checks, statuses, workflows.
JUDGED = sorted({*ee_permissions.GITHUB_NAMES, "checks", "statuses", "workflows"})


@pytest.mark.parametrize("app, role", [("automation", "automation"), ("crew", f"crew:{CREW}"),
                                       ("triager", "triager"), ("merger", "merger")])
@pytest.mark.parametrize("permission", JUDGED)
def test_every_write_is_allowed_or_refused_by_the_table_for_every_role(gh, app, role, permission):
    """One rule (#48): write access to a permission passes verify exactly when
    the table lets the role write it, options included."""
    gh["mint"][app]["permissions"][permission] = "write"
    out = _verify()
    flagged = [p for p in out["problems"] if p["role"] == role
               and p["code"] in ("app_extra_permissions", "role_too_privileged")]
    if ee_permissions.may_write(app, permission):
        assert not flagged, flagged
    else:
        assert flagged and any(permission in p["detail"] or ee_setup_routes._GH_APP_NAMES.get(permission, "\0") in p["detail"]
                               for p in flagged), out["problems"]


def test_the_options_of_the_table_pass(gh):
    """The beta's merger App (factory merger, workflow files) and a crew that
    edits workflows and re-runs jobs have only what the table lists as options."""
    gh["mint"]["merger"]["permissions"].update(pull_requests="write", issues="write", workflows="write", actions="write")
    gh["mint"]["crew"]["permissions"].update(workflows="write", actions="write")
    out = _verify()
    assert out["ok"] is True, out["problems"]
    assert "app_extra_permissions" not in _codes(out["problems"])


def test_an_app_below_the_table_is_told_what_it_lacks(gh):
    """The first beta: the automation App was given Issues: Read-only, verify
    passed, and ordinary chats could no longer comment (#48)."""
    gh["mint"]["automation"]["permissions"]["issues"] = "read"
    del gh["mint"]["crew"]["permissions"]["actions"]
    out = _verify()
    # A write the role lives by is a problem; a read it lacks is a warning.
    assert out["ok"] is False and _codes(out["problems"]) == ["app_missing_permissions"]
    detail = _detail(out, "app_missing_permissions", "automation")
    assert "Issues: Read and write" in detail and "Contents" not in detail
    (note,) = [w for w in out["warnings"] if w["code"] == "app_missing_permissions"]
    assert note["role"] == f"crew:{CREW}" and "Actions: Read-only" in note["detail"]


def test_a_merger_app_made_for_the_built_in_merger_is_told_what_the_factory_merger_lacks(gh, monkeypatch):
    """Seen live: the binding was switched to the factory's merger, the App had the built-in merger's
    rights, and every run failed with HTTP 403 while the access check passed."""
    assert _verify()["ok"] is True  # the built-in merger's rights are enough for the built-in merger
    monkeypatch.setattr(ee_setup_routes, "_factory_merger_step", lambda _bid: True)
    out = _verify()
    assert out["ok"] is False and _codes(out["problems"]) == ["app_missing_permissions"]
    detail = _detail(out, "app_missing_permissions", "merger")
    assert "without Pull requests: Read and write · Issues: Read and write · Actions: Read-only, which the factory merger uses" in detail
    # where a person grants them: the app cannot
    assert "Permissions and events" in detail and "accept the new permissions on the App's installation" in detail
    assert "cannot change an App's permissions" in detail
    # with the rights of the table's factory option the check passes again
    gh["mint"]["merger"]["permissions"].update(pull_requests="write", issues="write", actions="read")
    assert _verify()["ok"] is True


def _pass_knows(organization, app=None):
    """The GitHub pass of gh-calc: whether the repository's owner is an organization,
    and optionally one App's own record (its slug, owner and kind of owner)."""
    from kirocrew_ee.issue_radar.backend import ee_github_pass

    def put(doc):
        entry = doc["bindings"].setdefault("gh-calc", {})
        if organization is not None:
            entry["organization"] = organization
        if app:
            entry.setdefault("apps", {})["crew:" + CREW] = app

    ee_github_pass.change(put)


@pytest.mark.parametrize("app, role, verb", [("crew", f"crew:{CREW}", "push"), ("merger", "merger", "merge")])
def test_an_app_without_workflows_is_one_problem_with_its_permissions_page(gh, app, role, verb):
    """#570: Workflows: Read and write is a crew's and the merger's own right. An App made
    before that lacks it (GitHub does not add it by itself): one problem per App, named,
    with the link to its permissions page; the generic "lacks" problem does not repeat it."""
    _pass_knows(True)
    del gh["mint"][app]["permissions"]["workflows"]
    out = _verify()
    assert out["ok"] is False and _codes(out["problems"]) == ["app_no_workflows"]
    (hit,) = [p for p in out["problems"] if p["code"] == "app_no_workflows"]
    link = f"https://github.com/organizations/acme/settings/apps/ee-{app}/permissions"
    assert hit["role"] == role and hit["link"] == link
    assert hit["detail"] == (f"`ee-{app}` has no Workflows: Read and write: it cannot {verb} a change to "
                             f"`.github/workflows/`. Add it here: {link}")
    assert "app_missing_permissions" not in _codes(out["warnings"])
    # With the right (given and accepted on GitHub) the check passes again.
    gh["mint"][app]["permissions"]["workflows"] = "write"
    assert _verify()["ok"] is True


def test_the_workflows_link_follows_the_apps_own_record_and_is_never_guessed(gh):
    """The App's own record of the pass wins (a personal account's App); with nothing
    known there is no link, and the problem says where the right is added instead."""
    gh["mint"]["crew"]["permissions"]["workflows"] = "read"
    out = _verify()
    (hit,) = [p for p in out["problems"] if p["code"] == "app_no_workflows"]
    assert "link" not in hit and "Permissions and events" in hit["detail"] and "Add it here" not in hit["detail"]
    _pass_knows(True, {"slug": "ee-crew", "owner": "a-person", "organization": False})
    (hit,) = [p for p in _verify()["problems"] if p["code"] == "app_no_workflows"]
    assert hit["link"] == "https://github.com/settings/apps/ee-crew/permissions"


def test_a_missing_permission_is_named_once(gh):
    """The triager without Issues: write and the merger without Contents: write
    have a problem of their own; the "lacks" warning does not repeat them."""
    gh["mint"]["triager"]["permissions"] = {"metadata": "read", "contents": "read"}
    gh["mint"]["merger"]["permissions"]["contents"] = "read"
    out = _verify()
    assert _codes(out["problems"]) == ["merger_cannot_merge", "role_cannot_label"]
    assert "app_missing_permissions" not in _codes(out["warnings"])


def test_a_merger_app_with_administration_is_seen_by_the_forge_gate(gh):
    gh["mint"]["merger"]["permissions"]["administration"] = "write"
    out = _verify()
    assert gh["gate"] == [True]  # the gate is told, and says what is wrong
    # #48 (was ok in #45): the table gives the merger no Administration, so verify
    # refuses it like any other write outside the table.
    assert _codes(out["problems"]) == ["app_extra_permissions"]
    assert "administration" in _detail(out, "app_extra_permissions", "merger")


CUSTOM = {"name": "factory", "deployment_branch_policy": {"protected_branches": False, "custom_branch_policies": True}}


@pytest.mark.parametrize("env, policies, code, words", [
    (CUSTOM, [{"name": "main", "type": "branch"}], "key_env_ok", 'lets in only the default branch "main"'),
    ({"name": "factory", "deployment_branch_policy": None}, [], "key_env_open", '"No restriction"'),
    ({"name": "factory", "deployment_branch_policy": {"protected_branches": True, "custom_branch_policies": False}},
     [], "key_env_open", '"Protected branches only"'),
    (CUSTOM, [{"name": "main", "type": "branch"}, {"name": "feature/*", "type": "branch"}], "key_env_open",
     "branch main, branch feature/*"),
    (CUSTOM, [{"name": "main", "type": "branch"}, {"name": "v*", "type": "tag"}], "key_env_open", "tag v*"),
    (None, [], "key_repository_secret", "KIRO_API_KEY is a repository secret"),
])
def test_713_the_setup_check_reads_the_key_environment_as_the_merger(gh, env, policies, code, words):
    """#713 (docs/designs/workflow-key.md, section 5): on GitHub the merger reads the environment
    `factory` and its branch rule; one of the three states is a warning, the others none, and no
    problem: nothing stops."""
    gh["env"], gh["policies"] = env, policies
    out = _verify()
    keys = [w for w in out["warnings"] if w["code"].startswith("key_")]
    assert [(w["code"], w["role"]) for w in keys] == [(code, "merger")], out["warnings"]
    assert words in keys[0]["detail"] and keys[0]["detail"].startswith("acme/calc: ")
    assert not [p for p in out["problems"] if p["code"].startswith("key_")]
    assert gh["env_reads"] and all(role == "merger" for role, _path in gh["env_reads"])
    if code == "key_env_open":
        assert '"Selected branches and tags"' in keys[0]["detail"]   # it names the setting to change


def test_713_a_failed_environment_read_keeps_the_gate_as_read(gh, monkeypatch):
    """Review of 09bc31ce (both models): a read of the environment that fails with no HTTP status
    (a timeout) is `key_env_unverified`; the forge gate read before it keeps its state."""
    def gate(get, owner, repo, branch, merger_login, *, merger_admin=None, machine_logins=frozenset()):
        return ee_forge_gate._result(ee_forge_gate.ENFORCED, via="a ruleset")

    monkeypatch.setattr(ee_forge_gate, "github_gate", gate)
    from kirocrew_ee.issue_radar.backend import github_client
    plain = github_client._run_gh_api

    def timeout(path, *a, **kw):
        if path.startswith("repos/acme/calc/environments/"):
            raise ProviderCliError("gh api timed out")
        return plain(path, *a, **kw)

    monkeypatch.setattr(github_client, "_run_gh_api", timeout)
    out = _verify()
    codes = {(w["code"], w["role"]) for w in out["warnings"]}
    assert ("key_env_unverified", "merger") in codes, out["warnings"]
    assert out["forge_gate"]["state"] == "enforced", out["forge_gate"]
    assert out["ok"] is True, out["problems"]


def test_713_a_merger_app_made_before_713_is_told_to_add_environments_and_still_works(gh):
    """An App made before #713 has no Environments: a read it lacks is a warning (the merger still
    merges)."""
    del gh["mint"]["merger"]["permissions"]["environments"]
    out = _verify()
    assert ("app_missing_permissions", "merger") in {(w["code"], w["role"]) for w in out["warnings"]}
    assert "Environments: Read-only" in [w["detail"] for w in out["warnings"] if w["code"] == "app_missing_permissions"][0]
    assert "app_missing_permissions" not in _codes(out["problems"])


def test_713_the_merger_app_may_read_environments_and_nothing_more():
    assert ee_permissions.github("merger")["environments"] == "read"
    assert not ee_permissions.may_write("merger", "environments")


def test_no_named_merger_says_this_gateway_does_not_merge_and_automation_keeps_its_own_row(gh):
    """#568: a merger nobody named does not act as automation: the row warns that this
    gateway does not merge, and automation's App is judged by automation's own row."""
    gh["mint"]["automation"]["permissions"]["contents"] = "write"
    out = _verify(roles=("triager",))
    assert ("merger_not_on_gateway", "merger") in {(w["code"], w["role"]) for w in out["warnings"]}
    assert ("app_extra_permissions", "automation") in {(p["code"], p["role"]) for p in out["problems"]}


def test_a_mint_answer_without_permissions_is_a_warning_not_a_level(gh):
    for name in ("triager", "merger"):
        gh["mint"][name] = {}
    out = _verify()
    assert out["ok"] is True, out["problems"]
    rows = {e["role"]: e for e in out["roles"]}
    assert rows["triager"]["access_level"] == "unverified" and rows["merger"]["can_merge"] == "unverified"
    assert "app_permissions" not in rows["triager"]
    assert _codes(out["warnings"], "triager") == ["unverified"]
    assert "unverified" in _codes(out["warnings"], "merger")  # next to the gate's own warning
    assert gh["gate"] == [None]


@pytest.mark.parametrize("selection", ["selected", "all"])
def test_an_installation_that_includes_the_repository_passes(gh, selection):
    for answer in gh["mint"].values():
        answer["repository_selection"] = selection
    assert _verify()["ok"] is True


def test_an_installation_on_selected_repositories_without_this_one(gh):
    gh["repo"]["triager"] = ProviderCliError("could not read acme/calc (exit 1): gh: Not Found (HTTP 404)")
    out = _verify()
    assert _codes(out["problems"]) == ["app_repo_missing"]
    assert out["problems"][0]["role"] == "triager"


def test_a_refused_installation_token_is_named(gh):
    """An installation token GitHub no longer accepts (expired, revoked, the App
    suspended) answers 401; one GitHub will not issue fails at the mint."""
    gh["repo"]["triager"] = ProviderCliError("could not read acme/calc (exit 1): gh: Bad credentials (HTTP 401)")
    gh["mint"]["merger"] = 401
    out = _verify()
    assert {(p["code"], p["role"]) for p in out["problems"]} == {
        ("credential_rejected", "triager"), ("app_refused", "merger")}


def test_a_rate_limited_read_is_not_read_as_a_missing_permission(gh):
    gh["repo"]["triager"] = ProviderCliError(
        "could not read acme/calc (exit 1): gh: API rate limit exceeded for installation ID 13 (HTTP 403)")
    out = _verify()
    assert _codes(out["problems"]) == ["unverified"]  # as before #45: not role_cannot_label


def test_verify_reads_the_permissions_github_has_now(gh):
    """The person adds the missing permission on GitHub and checks again: the
    cached token of the first check (an hour's life) must not decide."""
    gh["mint"]["triager"]["permissions"] = {"metadata": "read"}

    async def flow(call):
        await _bind(call)
        first = await call("POST", "/bindings/gh-calc/verify")
        gh["mint"]["triager"]["permissions"] = dict(DOCUMENTED["triager"])
        return first, await call("POST", "/bindings/gh-calc/verify")

    first, second = run(flow)
    assert _codes(first["problems"]) == ["role_cannot_label"]
    assert second["ok"] is True, second["problems"]
    assert gh["minted"].count("triager") == 2


# -------------------------------------------------- a person's token (unchanged)


@pytest.mark.parametrize("permissions, level, problems", [
    ({**ALL_FALSE, "pull": True, "triage": True}, 20, []),
    ({**ALL_FALSE, "pull": True}, 10, ["role_cannot_label"]),
    ({**ALL_FALSE, "pull": True, "triage": True, "push": True}, 30, ["role_too_privileged"]),
    ({"admin": True, "maintain": True, "push": True, "triage": True, "pull": True}, 50, ["role_too_privileged"]),
])
def test_a_personal_access_token_is_read_as_before(gh, monkeypatch, permissions, level, problems):
    monkeypatch.setattr(ee_setup_routes, "_token_expiry", lambda tok, forge, host: None)
    gh["repo"]["triager"] = permissions
    out = _verify(pat_for="triager")
    row = next(e for e in out["roles"] if e["role"] == "triager")
    assert row["access_level"] == level and "app_permissions" not in row
    assert _codes(out["problems"]) == problems
    for p in out["problems"]:
        assert "GitHub App" not in p["detail"] and f"access level {level}" in p["detail"]
    assert gh["minted"].count("triager") == 0
    assert PAT not in json.dumps(out)


def test_an_operator_token_is_not_judged_against_the_apps_permissions(gh, monkeypatch):
    """#529: the operator's fine-grained token, with the table's five permissions and no
    Checks (a token has no such permission), gives verify no problem and no warning about
    a permission: the check against the table is an App's."""
    monkeypatch.setattr(ee_setup_routes, "_token_expiry", lambda tok, forge, host: None)
    gh["repo"]["operator"] = {**ALL_FALSE, "pull": True, "triage": True, "push": True}
    out = _verify(roles=("triager", "merger", "operator"), pat_for="operator")
    row = next(e for e in out["roles"] if e["role"] == "operator")
    assert row["access_level"] == 30 and "app_permissions" not in row
    assert _codes(out["problems"], "operator") == [] and _codes(out["warnings"], "operator") == []
    assert "Checks" not in json.dumps(out)


def test_an_all_false_answer_to_a_personal_token_is_unverified(gh, monkeypatch):
    monkeypatch.setattr(ee_setup_routes, "_token_expiry", lambda tok, forge, host: None)
    out = _verify(pat_for="triager")  # the repository answer stays ALL_FALSE
    row = next(e for e in out["roles"] if e["role"] == "triager")
    assert row["access_level"] == "unverified"
    assert _codes(out["problems"]) == [] and _codes(out["warnings"], "triager") == ["unverified"]


def test_the_forge_gate_reads_an_all_false_answer_as_unknown(gh, monkeypatch):
    monkeypatch.setattr(ee_setup_routes, "_token_expiry", lambda tok, forge, host: None)
    _verify(pat_for="merger")  # a personal token as the merger, repository answer ALL_FALSE
    assert gh["gate"] == [None]


@pytest.mark.parametrize("permissions, admin", [
    ({**ALL_FALSE, "pull": True, "push": True}, False),
    ({"admin": True, "maintain": True, "push": True, "triage": True, "pull": True}, True),
])
def test_the_forge_gate_reads_a_personal_token_as_before(gh, monkeypatch, permissions, admin):
    monkeypatch.setattr(ee_setup_routes, "_token_expiry", lambda tok, forge, host: None)
    gh["repo"]["merger"] = permissions
    _verify(pat_for="merger")
    assert gh["gate"] == [admin]


# ------------------------------------------------------------ ee-config apply


CONFIG = """\
version: 1
credentials:
  gh-automation-key: {kind: file, path: secrets.yaml, key: automation}
  gh-crew-key:       {kind: file, path: secrets.yaml, key: crew}
  gh-triager-key:    {kind: file, path: secrets.yaml, key: triager}
  gh-merger-key:     {kind: file, path: secrets.yaml, key: merger}
  gh-automation: {kind: github-app, app_id: 110, installation_id: 11, private_key: gh-automation-key}
  gh-crew:       {kind: github-app, app_id: 120, installation_id: 12, private_key: gh-crew-key}
  gh-triager:    {kind: github-app, app_id: 130, installation_id: 13, private_key: gh-triager-key}
  gh-merger:     {kind: github-app, app_id: 140, installation_id: 14, private_key: gh-merger-key}
forges:
  gh:
    kind: github
    roles: {automation: gh-automation}
workspace_root: WSROOT
bindings:
  - id: gh-calc
    forge: gh
    project: acme/calc
    tracker: {kind: forge}
    humans: [a-person]
    roles: {triager: gh-triager, merger: gh-merger}
    crews:
      - name: Triage
        role: triager
        prompt_file: factory/triage-prompt.md
        scope: "!tier::*"
      - name: Alpha
        credential: gh-crew
        author: {name: EE Crew Alpha, email: ee-crew-alpha@example.invalid}
        scope: "tier::1"
"""


def _apply(gh, cfg, tmp_path):
    from . import test_ee_config as tc

    tc._write(cfg.dir / "secrets.yaml", "".join(
        f"{name}: |\n  -----BEGIN KEY-----\n  {name}\n  -----END KEY-----\n" for name in INSTALLATION))
    tc._write(cfg.path, CONFIG.replace("WSROOT", str(cfg.ws)), 0o644)
    return tc.run(lambda call: call("POST", "/config/apply", {"path": str(cfg.path)}))


def test_a_crew_paused_for_its_apps_permission_runs_after_the_next_apply(gh, cfg, tmp_path):
    """Verify paused it; the permission is added on GitHub; the next apply sets it
    running, with no manual resume."""
    from . import test_ee_config as tc

    gh["mint"]["triager"]["permissions"] = {"metadata": "read", "issues": "read"}
    _apply(gh, cfg, tmp_path)
    assert _triage_crew()["enabled"] is False
    gh["mint"]["triager"]["permissions"] = dict(DOCUMENTED["triager"])
    out = _apply(gh, cfg, tmp_path)
    assert not tc._ops(out, "error"), tc._ops(out, "error")
    assert _triage_crew()["enabled"] is True


def _triage_crew():
    from kirocrew_ee.issue_radar.backend import crew_store, ee_config, provider

    key = provider.parse_repo_url("https://github.com/acme/calc")
    (tid,) = ee_triage.load()
    return crew_store.read_crew("acme", "calc", tid, ee_config._scope(key))


def test_apply_leaves_the_triage_crew_of_documented_apps_running(gh, cfg, tmp_path):
    """The beta report: after every `ee-config apply` the triage crew stayed
    paused and was resumed by hand."""
    from . import test_ee_config as tc

    out = _apply(gh, cfg, tmp_path)
    assert not tc._ops(out, "error"), tc._ops(out, "error")
    assert _triage_crew()["enabled"] is True
    assert "unverified" not in {w["code"] for w in out.get("warnings", []) if w.get("role") != "merger"}


def test_apply_leaves_the_triage_crew_paused_when_its_app_cannot_label(gh, cfg, tmp_path):
    from . import test_ee_config as tc

    gh["mint"]["triager"]["permissions"] = {"metadata": "read", "issues": "read"}
    out = _apply(gh, cfg, tmp_path)
    assert ("role_cannot_label", "triager") in {(c["error"], c.get("role")) for c in tc._ops(out, "error")}
    assert _triage_crew()["enabled"] is False
