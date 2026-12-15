"""EE T18c: the forge-side human approval gate (``ee_forge_gate``).

Answers marked "recorded" were read from the live APIs on 2026-11-09 (GitHub as a
non-admin user; GitLab CE 19.5.3 on the test stand; GitLab EE 18.11.13 as the
project's owner) and trimmed to the fields the check reads. The others follow
the shapes in the GitHub and GitLab REST docs, with values changed per case.
"""

from __future__ import annotations

import base64
import copy

import pytest

from kirocrew_ee.issue_radar.backend import ee_forge_gate as fg
from kirocrew_ee.issue_radar.backend.ee_forge_gate import GateHttpError

# --- GitLab -----------------------------------------------------------------

# recorded: GET metadata on GitLab CE (the stand)
GL_CE_METADATA = {"version": "19.5.3", "revision": "x", "enterprise": False}
# recorded: GET metadata and GET projects/:id/approvals on GitLab EE (defaults)
GL_EE_METADATA = {"version": "18.11.13-ee", "revision": "x", "enterprise": True}
GL_EE_APPROVALS_DEFAULT = {
    "approvers": [], "approver_groups": [], "approvals_before_merge": 0, "reset_approvals_on_push": False,
    "selective_code_owner_removals": False, "disable_overriding_approvers_per_merge_request": False,
    "merge_requests_author_approval": False, "merge_requests_disable_committers_approval": False,
    "require_password_to_approve": False, "require_reauthentication_to_approve": False,
}
GL_EE_APPROVALS_STRICT = {**GL_EE_APPROVALS_DEFAULT, "reset_approvals_on_push": True,
                          "disable_overriding_approvers_per_merge_request": True}
HUMAN = {"id": 7, "username": "ee-operator", "name": "EE Operator", "state": "active"}
BOT = {"id": 9, "username": "group_46_bot_24d5c0ffee", "name": "ee-crew-alpha", "state": "active"}
# GET projects/:id/approval_rules (docs shape)
GL_RULE = {"id": 1, "name": "humans", "rule_type": "regular", "approvals_required": 1,
           "eligible_approvers": [HUMAN], "users": [HUMAN], "groups": [],
           "applies_to_all_protected_branches": False, "protected_branches": [{"id": 3, "name": "main"}]}
# GET projects/:id/protected_branches/main (docs shape): merge only the merger's user, push nobody
GL_PROTECTED = {"name": "main", "push_access_levels": [{"access_level": 0, "user_id": None, "group_id": None}],
                "merge_access_levels": [{"access_level": None, "user_id": 5, "group_id": None}]}
#: The merger as Developer (30) with its own user id.
MERGER = {"merger_id": 5, "merger_level": 30}
PROJECT = "ee-probe/ka-boo"
PP = "ee-probe%2Fka-boo"


def answers(table):
    """``get`` over a path -> answer table; an int answer is that HTTP error."""
    def get(path):
        if path not in table:
            raise AssertionError(path)
        out = table[path]
        if isinstance(out, int):
            raise GateHttpError(out, f"{out} Not Found" if out == 404 else f"{out} Forbidden")
        return copy.deepcopy(out)
    return get


def gl(metadata=GL_EE_METADATA, approvals=GL_EE_APPROVALS_STRICT, rules=(GL_RULE,), protected=GL_PROTECTED):
    return answers({"metadata": metadata, f"projects/{PP}/approvals": approvals,
                    f"projects/{PP}/approval_rules?per_page=100": list(rules) if not isinstance(rules, int) else rules,
                    f"projects/{PP}/protected_branches/main": protected})


def test_gitlab_ce_has_no_approval_rules_a_known_limit():
    get = answers({"metadata": GL_CE_METADATA})  # nothing else is asked
    out = fg.gitlab_gate(get, PROJECT, "main", **MERGER)
    assert out["state"] == fg.UNAVAILABLE and "Community Edition" in out["reasons"][0]


def test_gitlab_ee_with_a_human_rule_and_strict_settings_is_enforced():
    out = fg.gitlab_gate(gl(), PROJECT, "main", **MERGER)
    assert out == {"state": fg.ENFORCED, "via": "approval rule 'humans'", "reasons": [], "caveats": []}


def test_gitlab_ee_defaults_are_missing_and_say_why():
    # recorded settings, and no rule at all
    out = fg.gitlab_gate(gl(approvals=GL_EE_APPROVALS_DEFAULT, rules=()), PROJECT, "main", **MERGER)
    assert out["state"] == fg.MISSING
    text = " ".join(out["reasons"])
    assert "no approval rule" in text and "not reset" in text and "change its own approval rules" in text


@pytest.mark.parametrize("rule, why", [
    ({**GL_RULE, "rule_type": "any_approver", "eligible_approvers": []}, "any member may approve"),
    ({**GL_RULE, "eligible_approvers": [HUMAN, BOT]}, "bots may approve (group_46_bot_24d5c0ffee)"),
    ({**GL_RULE, "eligible_approvers": [{**HUMAN, "username": "svc", "bot": True}]}, "bots may approve (svc)"),
    ({**GL_RULE, "eligible_approvers": [{"id": 5, "username": "ee-merger"}]}, "bots may approve (ee-merger)"),
    # GitLab service accounts (Premium): by name, and by user_type where the answer has it.
    ({**GL_RULE, "eligible_approvers": [{"id": 8, "username": "service_account_group_46_3f2a"}]},
     "bots may approve (service_account_group_46_3f2a)"),
    ({**GL_RULE, "eligible_approvers": [{"id": 8, "username": "svc-merge", "user_type": "service_account"}]},
     "bots may approve (svc-merge)"),
    ({**GL_RULE, "approvals_required": 2}, "needs 2 approvals but names 1 people"),
    ({**GL_RULE, "approvals_required": 0}, "no approval rule needs"),
    ({**GL_RULE, "protected_branches": [{"id": 4, "name": "release"}]}, "no approval rule needs"),
    ({**GL_RULE, "rule_type": "code_owner"}, "no approval rule needs"),
])
def test_gitlab_rules_that_a_bot_or_nobody_can_satisfy_are_missing(rule, why):
    out = fg.gitlab_gate(gl(rules=(rule,)), PROJECT, "main", **MERGER)
    assert out["state"] == fg.MISSING and why in " ".join(out["reasons"])


def test_gitlab_a_machine_role_login_is_not_a_person():
    """A crew's or the automation's account named like a person (a separate user,
    not an access token's bot) is still a machine role."""
    rule = {**GL_RULE, "eligible_approvers": [HUMAN, {"id": 3, "username": "EE-Crew-Alpha"}]}
    out = fg.gitlab_gate(gl(rules=(rule,)), PROJECT, "main", **MERGER, machine_logins=frozenset({"ee-crew-alpha"}))
    assert out["state"] == fg.MISSING and "bots may approve (EE-Crew-Alpha)" in out["reasons"][0]
    assert fg.gitlab_gate(gl(rules=({**GL_RULE, "eligible_approvers": [{**HUMAN, "user_type": "human"}]},)),
                          PROJECT, "main", **MERGER)["state"] == fg.ENFORCED


def test_gitlab_rule_on_all_branches_counts_and_author_approval_does_not_pass():
    rule = {**GL_RULE, "protected_branches": [], "applies_to_all_protected_branches": True}
    assert fg.gitlab_gate(gl(rules=(rule,)), PROJECT, "main", **MERGER)["state"] == fg.ENFORCED
    out = fg.gitlab_gate(gl(approvals={**GL_EE_APPROVALS_STRICT, "merge_requests_author_approval": True}),
                         PROJECT, "main", **MERGER)
    assert out["state"] == fg.MISSING and out["reasons"] == ["the author may approve their own merge request"]


def test_gitlab_a_merger_that_can_change_the_rules_or_push_is_missing():
    """A crew that rewrites the gateway acts with the merger's token: a
    Maintainer can edit the rules, a pusher can skip merge requests."""
    out = fg.gitlab_gate(gl(), PROJECT, "main", merger_id=5, merger_level=40)
    assert out["state"] == fg.MISSING and "the merger is Maintainer" in out["reasons"][0]
    dev_push = {**GL_PROTECTED, "push_access_levels": [
        {"access_level": 30, "access_level_description": "Developers + Maintainers"}]}
    out = fg.gitlab_gate(gl(protected=dev_push), PROJECT, "main", **MERGER)
    assert out["reasons"] == ["the merger may push to main directly (Developers + Maintainers)"]
    out = fg.gitlab_gate(gl(protected={**GL_PROTECTED, "push_access_levels": [{"user_id": 5}]}),
                         PROJECT, "main", **MERGER)
    assert out["reasons"] == ["the merger may push to main directly"]
    out = fg.gitlab_gate(gl(protected=404), PROJECT, "main", **MERGER)
    assert out["reasons"] == ["main is not protected: anyone with Developer access can push to it"]


@pytest.mark.parametrize("level", [None, 0, 20])
def test_gitlab_an_unknown_merger_level_is_unverified_not_below_maintainer(level):
    """A merger that can merge has Developer or more: None or 0 (access through a
    shared group the project details do not show) means the level was not read."""
    out = fg.gitlab_gate(gl(), PROJECT, "main", merger_id=5, merger_level=level)
    assert out == {"state": fg.UNVERIFIED, "via": "", "caveats": [],
                   "reasons": ["the merger's access level on the project could not be read"]}


def test_gitlab_unreadable_rules_are_unverified_and_absent_ones_unavailable():
    # recorded: approval_rules answered 403 on the EE host, approvals 200
    out = fg.gitlab_gate(gl(rules=403), PROJECT, "main", **MERGER)
    assert out["state"] == fg.UNVERIFIED and out["reasons"] == ["approval_rules: HTTP 403"]
    # recorded: CE answers 404 for both; an old GitLab without /metadata goes on to them
    out = fg.gitlab_gate(answers({"metadata": 404, f"projects/{PP}/approvals": 404}), PROJECT, "main", **MERGER)
    assert out["state"] == fg.UNAVAILABLE


# --- GitHub -----------------------------------------------------------------

# recorded: GET repos/kirodotdev/KiroCrew/rules/branches/main (the pull_request rule and one other)
GH_RULES = [
    {"type": "deletion", "ruleset_source_type": "Repository", "ruleset_source": "o/r", "ruleset_id": 20088190},
    {"type": "pull_request", "parameters": {
        "required_approving_review_count": 1, "dismiss_stale_reviews_on_push": True, "required_reviewers": [],
        "require_code_owner_review": True, "dismissal_restriction": {"enabled": False, "allowed_actors": []},
        "require_last_push_approval": True, "required_review_thread_resolution": False,
        "allowed_merge_methods": ["merge", "squash", "rebase"]},
     "ruleset_source_type": "Repository", "ruleset_source": "o/r", "ruleset_id": 20088190},
]
# recorded: GET repos/kirodotdev/KiroCrew/rulesets/20088190?includes_parents=true (as a non-admin)
GH_RULESET = {"id": 20088190, "name": "protected-branches", "target": "branch", "enforcement": "active",
              "current_user_can_bypass": "never", "bypass_actors": None, "source_type": "Repository"}
# recorded: GET .../contents/.github/CODEOWNERS?ref=main (its owner line; the other two paths answered 404)
CODEOWNERS = "# owners\n*                                   @kirodotdev/kirocrew-pr-review @KiroCrewCaptain\n"
GH_CODEOWNERS = {"path": ".github/CODEOWNERS", "encoding": "base64",
                 "content": base64.b64encode(CODEOWNERS.encode()).decode()}
# recorded: GET .../branches/main/protection, as an admin of an unprotected repo / as a non-admin
NOT_PROTECTED = GateHttpError(404, "gh: Branch not protected (HTTP 404)")
NOT_FOUND = GateHttpError(404, "gh: Not Found (HTTP 404)")
# GET .../branches/main/protection (docs shape)
GH_PROTECTION = {
    "required_pull_request_reviews": {"required_approving_review_count": 1, "dismiss_stale_reviews": True,
                                      "require_code_owner_reviews": True,
                                      "bypass_pull_request_allowances": {"users": [], "teams": [], "apps": []}},
    "enforce_admins": {"enabled": True},
}
BASE = "repos/o/r"
MERGER_APP = "ir-merger[bot]"


def gh(rules=(), ruleset=GH_RULESET, protection=NOT_PROTECTED, codeowners=GH_CODEOWNERS):
    table = {f"{BASE}/rules/branches/main?per_page=100": list(rules),
             f"{BASE}/rulesets/20088190?includes_parents=true": ruleset,
             f"{BASE}/contents/.github/CODEOWNERS?ref=main": codeowners,
             f"{BASE}/contents/CODEOWNERS?ref=main": 404, f"{BASE}/contents/docs/CODEOWNERS?ref=main": 404}

    def get(path):
        if path == f"{BASE}/branches/main/protection":
            if isinstance(protection, Exception):
                raise protection
            return copy.deepcopy(protection)
        return answers(table)(path)
    return get


def test_github_code_owner_ruleset_the_merger_cannot_bypass_is_enforced():
    out = fg.github_gate(gh(GH_RULES), "o", "r", "main", MERGER_APP, merger_admin=False)
    assert out["state"] == fg.ENFORCED
    assert out["via"] == "ruleset 'protected-branches', code owners @KiroCrewCaptain, @kirodotdev/kirocrew-pr-review"
    # Bypass actors are readable by admins only: left to the person.
    assert out["caveats"] == [
        "its bypass list is readable by admins only: check that no crew or automation account is in it"]


def test_github_an_app_merger_gets_a_caveat_and_an_admin_merger_fails():
    out = fg.github_gate(gh(GH_RULES), "o", "r", "main", MERGER_APP)  # an App token: permissions unknown
    assert out["state"] == fg.ENFORCED and "Administration permission" in out["caveats"][0]
    out = fg.github_gate(gh(GH_RULES), "o", "r", "main", "ir-merger", merger_admin=True)
    assert out["state"] == fg.MISSING and "admin on the repository" in out["reasons"][0]


@pytest.mark.parametrize("change, why", [
    ({"require_code_owner_review": False}, "any account with write access counts"),
    ({"dismiss_stale_reviews_on_push": False}, "approvals stay after a new push"),
    ({"required_approving_review_count": 0}, "no ruleset or branch protection"),
])
def test_github_rulesets_a_bot_can_satisfy_or_that_keep_old_approvals_are_missing(change, why):
    rules = copy.deepcopy(GH_RULES)
    rules[1]["parameters"].update(change)
    out = fg.github_gate(gh(rules), "o", "r", "main", MERGER_APP, merger_admin=False)
    assert out["state"] == fg.MISSING and why in " ".join(out["reasons"])


def test_github_ruleset_the_merger_may_bypass_is_missing():
    out = fg.github_gate(gh(GH_RULES, ruleset={**GH_RULESET, "current_user_can_bypass": "always"}),
                         "o", "r", "main", MERGER_APP, merger_admin=False)
    assert out["state"] == fg.MISSING and "may bypass it (always)" in out["reasons"][0]


def _owners_file(text: str) -> dict:
    return {**GH_CODEOWNERS, "content": base64.b64encode(text.encode()).decode()}


@pytest.mark.parametrize("text, why", [
    # Only /docs/ has an owner: every other path needs no code owner's review.
    ("/docs/ @alice\n", "CODEOWNERS must give every path a person as owner: it has no `*` line"),
    # "/*/**" matches only paths inside a top-level directory: root files have no owner.
    ("/*/** @alice\n", "CODEOWNERS must give every path a person as owner: it has no `*` line"),
    # The last match wins: a later line without owners un-owns its paths.
    ("* @alice\n/src/generated/\n", "CODEOWNERS line '/src/generated/' leaves its paths without an owner"),
    # A later line hands its paths to a bot or to another machine role.
    ("* @alice\n/src/ @ci-helper[bot]\n", "CODEOWNERS line '/src/' names bots or machine roles (@ci-helper[bot])"),
    ("* @alice\n/src/ @EE-Crew-Alpha\n", "CODEOWNERS line '/src/' names bots or machine roles (@EE-Crew-Alpha)"),
    ("* @alice @ir-merger[bot]\n", "CODEOWNERS line '*' names bots or machine roles (@ir-merger[bot])"),
])
def test_github_codeowners_that_leave_a_path_to_a_machine_or_to_nobody_are_missing(text, why):
    out = fg.github_gate(gh(GH_RULES, codeowners=_owners_file(text)), "o", "r", "main", MERGER_APP,
                         merger_admin=False, machine_logins=frozenset({"ee-crew-alpha"}))
    assert out["state"] == fg.MISSING and out["reasons"] == [why]


def test_github_a_good_codeowners_is_enforced_and_earlier_lines_do_not_matter():
    text = "# owners\n/docs/ @ci-helper[bot]\n/** @alice\n/src/ @alice @bob\n*.md @team-org/writers\n"
    out = fg.github_gate(gh(GH_RULES, codeowners=_owners_file(text)), "o", "r", "main", MERGER_APP,
                         merger_admin=False, machine_logins=frozenset({"ee-crew-alpha"}))
    assert out["state"] == fg.ENFORCED  # the bot line comes before the catch-all, which overrides it
    out = fg.github_gate(gh(GH_RULES, codeowners=404), "o", "r", "main", MERGER_APP, merger_admin=False)
    assert out["reasons"] == ["CODEOWNERS must give every path a person as owner: it has no `*` line"]


def test_github_nothing_on_the_branch_is_missing():
    # recorded: rules [] and "Branch not protected" (an admin's answer)
    out = fg.github_gate(gh(), "o", "r", "main", MERGER_APP, merger_admin=False)
    assert out["state"] == fg.MISSING and "no ruleset or branch protection" in out["reasons"][0]


def test_github_protection_a_non_admin_cannot_read_is_unverified():
    # recorded: rules [] and a plain 404 for a non-admin
    out = fg.github_gate(gh(protection=NOT_FOUND), "o", "r", "main", MERGER_APP, merger_admin=False)
    assert out["state"] == fg.UNVERIFIED and "needs admin" in out["reasons"][0]


def test_github_classic_protection():
    out = fg.github_gate(gh(protection=GH_PROTECTION), "o", "r", "main", MERGER_APP, merger_admin=False)
    assert out["state"] == fg.ENFORCED and out["via"].startswith("branch protection, code owners")
    bypass = copy.deepcopy(GH_PROTECTION)
    bypass["required_pull_request_reviews"]["bypass_pull_request_allowances"].update(
        apps=[{"slug": "ir-merger"}], users=[{"login": "ee-crew-alpha"}], teams=[{"slug": "bots"}])
    out = fg.github_gate(gh(protection=bypass), "o", "r", "main", MERGER_APP, merger_admin=False)
    assert out["reasons"] == ["ee-crew-alpha, ir-merger[bot], team bots may bypass the required review"]
    stale = copy.deepcopy(GH_PROTECTION)
    stale["required_pull_request_reviews"].update(dismiss_stale_reviews=False, require_code_owner_reviews=False)
    stale["enforce_admins"]["enabled"] = False
    out = fg.github_gate(gh(protection=stale), "o", "r", "main", MERGER_APP, merger_admin=False)
    assert [r.split(";")[0] for r in out["reasons"]] == [
        "the branch protection keeps approvals after a new push",
        "the branch protection counts an approval from any account with write access, crews and bots included",
        "admins may bypass the branch protection"]


def test_github_classic_protection_rescues_a_ruleset_the_merger_bypasses():
    out = fg.github_gate(gh(GH_RULES, ruleset={**GH_RULESET, "current_user_can_bypass": "pull_requests_only"},
                            protection=GH_PROTECTION), "o", "r", "main", MERGER_APP, merger_admin=False)
    assert out["state"] == fg.ENFORCED and out["via"].startswith("branch protection")


def test_github_an_unexpected_status_on_codeowners_is_left_to_the_caller():
    with pytest.raises(GateHttpError):
        fg.github_gate(gh(GH_RULES, codeowners=500), "o", "r", "main", MERGER_APP, merger_admin=False)


# ---------------------------------------------------------------- #713: the Kiro key's environment

def _env_get(answers):
    def get(path):
        hit = answers.get(path)
        if isinstance(hit, int):
            raise GateHttpError(hit, f"HTTP {hit}")
        return hit
    return get


ENV = "repos/o/r/environments/factory"


def test_713_no_environment_names_the_plan_where_one_can_be_made():
    out = fg.github_key_env(_env_get({ENV: 404}), "o", "r", "main", private=False)
    assert out["state"] == fg.KEY_REPOSITORY_SECRET and "a public repository has environments" in out["detail"]
    out = fg.github_key_env(_env_get({ENV: 404}), "o", "r", "main", private=True)
    assert out["state"] == fg.KEY_REPOSITORY_SECRET and "GitHub Free it documents none, so try it" in out["detail"]


def test_713_an_unreadable_environment_is_unverified_never_ok():
    assert fg.github_key_env(_env_get({ENV: 403}), "o", "r", "main", None)["state"] == fg.KEY_ENV_UNVERIFIED
    custom = {"deployment_branch_policy": {"protected_branches": False, "custom_branch_policies": True}}
    got = fg.github_key_env(_env_get({ENV: custom, f"{ENV}/deployment-branch-policies?per_page=100": 403}),
                            "o", "r", "main", None)
    assert got["state"] == fg.KEY_ENV_UNVERIFIED
    got = fg.github_key_env(_env_get({ENV: custom, f"{ENV}/deployment-branch-policies?per_page=100": {"x": 1}}),
                            "o", "r", "main", None)
    assert got["state"] == fg.KEY_ENV_UNVERIFIED


def test_713_only_exactly_the_default_branch_is_ok():
    custom = {"deployment_branch_policy": {"protected_branches": False, "custom_branch_policies": True}}
    rules = f"{ENV}/deployment-branch-policies?per_page=100"
    for policies, state in (([{"name": "main", "type": "branch"}], fg.KEY_ENV_OK),
                            ([{"name": "main"}], fg.KEY_ENV_OK),                       # GitHub's older answer: no type
                            ([{"name": "trunk", "type": "branch"}], fg.KEY_ENV_OPEN),
                            ([{"name": "main", "type": "tag"}], fg.KEY_ENV_OPEN),
                            ([], fg.KEY_ENV_OPEN)):
        got = fg.github_key_env(_env_get({ENV: custom, rules: {"branch_policies": policies}}), "o", "r", "main", None)
        assert got["state"] == state, policies
