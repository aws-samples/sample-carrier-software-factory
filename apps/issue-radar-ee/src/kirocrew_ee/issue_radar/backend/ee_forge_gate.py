"""EE T18c: whether the code host itself makes a person approve before the
default branch takes a merge.

The app's merger merges only what one of ``humans`` approved, but that check is
code in the gateway, and on Kiro Crew v0.12.0 a crew can rewrite the gateway's
code. A rule the forge enforces does not move with it: it is the backstop. It
holds only if the merger, with its own token, can neither satisfy it (approve
by itself or as another bot), skip it (bypass, push to the branch) nor change it
(admin on GitHub, Maintainer on GitLab). Each check reads the forge's own
settings as the merger, so a GitHub ruleset says whether *that* account may
bypass it, and needs no admin where the forge allows it.

``get(path)`` returns the parsed JSON answer or raises :class:`GateHttpError`
with the HTTP status. The answer is ``{"state", "via", "reasons", "caveats"}``:

- ``enforced``: the rule exists and binds the merger (``via`` names it;
  ``caveats`` say what could not be read and is left to the person);
- ``missing``: it does not (``reasons`` say what is missing);
- ``unavailable``: the forge has no such rule (GitLab CE / Free), a known limit;
- ``unverified``: the settings could not be read.
"""

from __future__ import annotations

import base64
import re
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

ENFORCED, MISSING, UNAVAILABLE, UNVERIFIED = "enforced", "missing", "unavailable", "unverified"

#: The user name GitLab gives a group or project access token's bot user.
# shortcut: approvers are judged by the ``bot`` field when the answer has it, else
# by this name pattern; a service account named like a person passes. Read
# ``users/:id`` per approver if that ever matters.
_GITLAB_BOT_RE = re.compile(r"^((group|project)_\d+_bot(_[0-9a-f]+)?|service_account(_group)?_\d+_.*)$")
_GITLAB_DEVELOPER = 30
_GITLAB_MAINTAINER = 40
_CODEOWNERS = (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS")


class GateHttpError(Exception):
    def __init__(self, status: int, message: str = "") -> None:
        super().__init__(message or str(status))
        self.status = status


Get = Callable[[str], Any]


def _result(state: str, *, via: str = "", reasons: list[str] | None = None,
            caveats: list[str] | None = None) -> dict[str, Any]:
    return {"state": state, "via": via, "reasons": reasons or [], "caveats": caveats or []}


def unverified(why: str) -> dict[str, Any]:
    return _result(UNVERIFIED, reasons=[why])


def _count(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def gitlab_gate(get: Get, project: str, branch: str, *, merger_id: int | None = None,
                merger_level: int | None = None, machine_logins: frozenset[str] = frozenset(),
                git_as_person: bool = False) -> dict[str, Any]:
    """GitLab Premium/Ultimate: a regular approval rule on *branch* that needs
    at least one approval from people only, approvals reset on push, the author
    cannot approve, a merge request cannot lower its own rules, the merger
    (user *merger_id*, access level *merger_level*) is below Maintainer, so it
    cannot change those rules, and it cannot push to *branch* directly. With
    *git_as_person* (the forge's git runs over SSH under the person's own key,
    ``ee_git_ssh``) nobody may push to *branch* directly: a crew's git would
    otherwise be let in as the person."""
    pp = quote(project, safe="")
    if git_as_person:
        # Asked first, so it is also said where the approval rules cannot be read at
        # all (a license without them, a token without the right).
        open_push = _gitlab_push(get, pp, branch, None, 0, nobody=True)
        if open_push:
            return _result(MISSING, reasons=open_push)
    try:
        meta = get("metadata")
    except GateHttpError as exc:
        if exc.status != 404:  # 404: older than GitLab 15.2, read the settings below
            return unverified(f"metadata: HTTP {exc.status}")
        meta = {}
    if isinstance(meta, dict) and meta.get("enterprise") is False:
        return _result(UNAVAILABLE, reasons=["GitLab Community Edition has no approval rules"])
    answers = []
    for what in ("approvals", "approval_rules?per_page=100"):
        try:
            answers.append(get(f"projects/{pp}/{what}"))
        except GateHttpError as exc:
            name = what.split("?")[0]
            if exc.status == 404:
                return _result(UNAVAILABLE, reasons=["this GitLab has no approval rules (a Premium feature)"])
            # 403: no rights to read them, or a license without approval rules (gitlab.com Free).
            return unverified(f"{name}: HTTP {exc.status}")
    settings, rules = answers
    if not isinstance(merger_level, int) or isinstance(merger_level, bool) or merger_level < _GITLAB_DEVELOPER:
        # A merger that can merge has Developer or more: a lower or missing level
        # means it was not read, so whether it can change the rules is unknown.
        return unverified("the merger's access level on the project could not be read")
    if not isinstance(settings, dict) or not isinstance(rules, list):
        return unverified("approval settings: unexpected answer")
    reasons: list[str] = []
    best = None
    for rule in rules:
        if not isinstance(rule, dict) or not _gitlab_rule_on(rule, branch):
            continue
        need = _count(rule.get("approvals_required"))
        if need < 1:
            continue
        if rule.get("rule_type") == "any_approver":
            reasons.append(f"rule {rule.get('name')!r}: any member may approve, bots included")
            continue
        if rule.get("rule_type") != "regular":  # code owner and report rules: not on every merge request
            continue
        people = rule.get("eligible_approvers")
        if not isinstance(people, list):
            reasons.append(f"rule {rule.get('name')!r}: its approvers could not be read")
            continue
        bots = sorted(str(u.get("username")) for u in people
                      if isinstance(u, dict) and (_gitlab_bot(u) or (merger_id is not None and u.get("id") == merger_id)
                                                  or _login(u.get("username")) in machine_logins))
        if bots:
            reasons.append(f"rule {rule.get('name')!r}: bots may approve ({', '.join(bots)})")
            continue
        if len(people) < need:
            reasons.append(f"rule {rule.get('name')!r}: needs {need} approvals but names {len(people)} people")
            continue
        best = best or rule
    if best is None and not reasons:
        reasons.append(f"no approval rule needs one or more approvals on {branch}")
    if best is not None:
        reasons = []
    if settings.get("reset_approvals_on_push") is not True:
        reasons.append("approvals are not reset when new commits are pushed")
    if settings.get("merge_requests_author_approval") is not False:
        reasons.append("the author may approve their own merge request")
    if settings.get("disable_overriding_approvers_per_merge_request") is not True:
        reasons.append("a merge request may change its own approval rules")
    if merger_level >= _GITLAB_MAINTAINER:
        reasons.append("the merger is Maintainer (or more) and can change these approval rules and settings: "
                       "make it Developer and let only it merge (Protected branches, Allowed to merge: "
                       "the merger's bot user)")
    reasons += _gitlab_push(get, pp, branch, merger_id, merger_level)
    if reasons:
        return _result(MISSING, reasons=reasons)
    return _result(ENFORCED, via=f"approval rule {best.get('name')!r}")


def _gitlab_push(get: Get, pp: str, branch: str, merger_id: int | None, merger_level: int | None,
                 nobody: bool = False) -> list[str]:
    """Whether the merger may push to *branch* directly, past every merge request;
    with *nobody*, whether anyone may."""
    try:
        pb = get(f"projects/{pp}/protected_branches/{quote(branch, safe='')}")
    except GateHttpError as exc:
        if exc.status == 404:
            return [f"{branch} is not protected: anyone with Developer access can push to it"]
        return [f"protected branch {branch}: HTTP {exc.status}"]
    for entry in (pb.get("push_access_levels") if isinstance(pb, dict) else None) or []:
        if not isinstance(entry, dict):
            continue
        if nobody and (entry.get("user_id") is not None or entry.get("group_id") is not None
                       or _count(entry.get("access_level")) > 0):
            return [f"{branch} can be pushed to directly ({entry.get('access_level_description') or 'a named user or group'}) "
                    "and git for this code host runs under your own SSH key, so a crew's git could push there "
                    "as you: under Protected branches set Allowed to push and merge to No one"]
        if entry.get("user_id") is not None:
            if entry.get("user_id") == merger_id:
                return [f"the merger may push to {branch} directly"]
        elif entry.get("group_id") is None:
            need = _count(entry.get("access_level"))
            if need > 0 and (not isinstance(merger_level, int) or merger_level >= need):
                return [f"the merger may push to {branch} directly ({entry.get('access_level_description') or need})"]
    return []


def _gitlab_rule_on(rule: dict[str, Any], branch: str) -> bool:
    if rule.get("applies_to_all_protected_branches"):
        return True
    branches = rule.get("protected_branches") or []
    return not branches or any(isinstance(b, dict) and b.get("name") == branch for b in branches)


def _gitlab_bot(user: dict[str, Any]) -> bool:
    """A machine account: GitLab's own ``bot`` flag, a ``user_type`` other than
    ``human`` where the answer has one, or the name of an access token's bot or a
    service account."""
    user_type = user.get("user_type")
    return (user.get("bot") is True or (isinstance(user_type, str) and user_type != "human")
            or bool(_GITLAB_BOT_RE.match(str(user.get("username") or ""))))


def _login(name: Any) -> str:
    return str(name or "").lstrip("@").casefold()


def github_gate(get: Get, owner: str, repo: str, branch: str, merger_login: str | None,
                *, merger_admin: bool | None = None, machine_logins: frozenset[str] = frozenset()) -> dict[str, Any]:
    """GitHub: a ruleset or branch protection on *branch* that needs at least one
    approving review from a code owner (CODEOWNERS naming no bot and not the
    merger: a plain review counts from any account with write access, crews and
    Apps included), dismisses approvals on a new push, and that the merger (the
    account *get* acts as) cannot bypass or, as an admin (*merger_admin*), edit."""
    base = f"repos/{quote(owner, safe='')}/{quote(repo, safe='')}"
    b = quote(branch, safe="")
    reasons: list[str] = []
    caveats: list[str] = []
    if merger_admin:
        return _result(MISSING, reasons=["the merger has admin on the repository and can change its rulesets "
                                         "and branch protection"])
    if merger_admin is None:
        caveats.append("whether the merger can change the rules was not readable (a GitHub App: give it no "
                       "Administration permission)")
    try:
        active = get(f"{base}/rules/branches/{b}?per_page=100")
    except GateHttpError as exc:
        return unverified(f"rules of {branch}: HTTP {exc.status}")
    owners: list[tuple[str, list[str]]] | None = None
    machines = machine_logins | ({_login(merger_login)} if merger_login else set())
    for rule in active if isinstance(active, list) else []:
        if not isinstance(rule, dict) or rule.get("type") != "pull_request":
            continue
        p = rule.get("parameters") if isinstance(rule.get("parameters"), dict) else {}
        rid = _count(rule.get("ruleset_id"))
        if _count(p.get("required_approving_review_count")) < 1:
            continue
        if not p.get("dismiss_stale_reviews_on_push"):
            reasons.append(f"ruleset {rid}: approvals stay after a new push")
            continue
        if not p.get("require_code_owner_review"):
            reasons.append(f"ruleset {rid}: an approval from any account with write access counts, crews and "
                           "bots included; require a review from Code Owners and list only people in CODEOWNERS")
            continue
        try:
            rs = get(f"{base}/rulesets/{rid}?includes_parents=true")
        except GateHttpError as exc:
            reasons.append(f"ruleset {rid}: HTTP {exc.status}")
            continue
        # Said for the account the call runs as, so no admin is needed.
        bypass = rs.get("current_user_can_bypass") if isinstance(rs, dict) else None
        if bypass != "never":
            reasons.append(f"ruleset {rid}: the merger may bypass it ({bypass or 'unknown'})")
            continue
        owners = _codeowners(get, base, b) if owners is None else owners
        bad = _bad_owners(owners, machines)
        if bad:
            reasons.append(bad)
            continue
        if rs.get("bypass_actors") is None:
            caveats.append("its bypass list is readable by admins only: check that no crew or automation "
                           "account is in it")
        return _result(ENFORCED, via=f"ruleset {rs.get('name') or rid!r}, code owners {_owner_names(owners)}",
                       caveats=caveats)
    try:
        prot = get(f"{base}/branches/{b}/protection")
    except GateHttpError as exc:
        if exc.status == 404 and "not protected" in str(exc).lower():
            return _result(MISSING, reasons=reasons or [
                f"{branch} has no ruleset or branch protection that needs an approving review"])
        if reasons:
            return _result(MISSING, reasons=reasons)
        # Reading branch protection needs admin on the repository.
        return unverified(f"branch protection of {branch}: HTTP {exc.status} (reading it needs admin)")
    classic = _github_protection(prot, branch)
    if not classic:
        owners = _codeowners(get, base, b) if owners is None else owners
        bad = _bad_owners(owners, machines)
        if not bad:
            return _result(ENFORCED, via=f"branch protection, code owners {_owner_names(owners)}", caveats=caveats)
        classic = [bad]
    return _result(MISSING, reasons=reasons + classic)


def _github_protection(prot: Any, branch: str) -> list[str]:
    """What the classic branch protection *prot* lacks (empty: it binds the merger)."""
    rpr = prot.get("required_pull_request_reviews") if isinstance(prot, dict) else None
    if not isinstance(rpr, dict) or _count(rpr.get("required_approving_review_count")) < 1:
        return [f"the branch protection of {branch} needs no approving review"]
    out = []
    if not rpr.get("dismiss_stale_reviews"):
        out.append("the branch protection keeps approvals after a new push")
    if not rpr.get("require_code_owner_reviews"):
        out.append("the branch protection counts an approval from any account with write access, crews and bots "
                   "included; require a review from Code Owners and list only people in CODEOWNERS")
    allow = rpr.get("bypass_pull_request_allowances") or {}
    who = sorted({str(u.get("login")) for u in allow.get("users") or [] if isinstance(u, dict)}
                 | {f"{a.get('slug')}[bot]" for a in allow.get("apps") or [] if isinstance(a, dict)}
                 | {f"team {t.get('slug')}" for t in allow.get("teams") or [] if isinstance(t, dict)})
    if who:
        out.append(f"{', '.join(who)} may bypass the required review")
    if not (prot.get("enforce_admins") or {}).get("enabled"):
        out.append("admins may bypass the branch protection")
    return out


#: Patterns that match every path in CODEOWNERS.
# Not "/*/**": it matches only paths inside a top-level directory, never a root file.
_CATCH_ALL = ("*", "**", "/**")


def _codeowners(get: Get, base: str, b: str) -> list[tuple[str, list[str]]]:
    """The rules of CODEOWNERS on *b*, in file order: ``(pattern, owners)``
    (``[]`` when there is no such file)."""
    for path in _CODEOWNERS:
        try:
            doc = get(f"{base}/contents/{path}?ref={b}")
        except GateHttpError as exc:
            if exc.status == 404:
                continue
            raise
        raw = doc.get("content") if isinstance(doc, dict) else None
        if not isinstance(raw, str):
            return []
        text = base64.b64decode(raw).decode("utf-8", "replace")
        rules = []
        for line in text.splitlines():
            words = line.split("#", 1)[0].split()
            if words:
                rules.append((words[0], [o for o in words[1:] if o.startswith("@") or "@" in o]))
        return rules
    return []


def _owner_names(rules: list[tuple[str, list[str]]] | None) -> str:
    return ", ".join(sorted({o for _p, owners in rules or [] for o in owners}))


def _bad_owners(rules: list[tuple[str, list[str]]], machines: set[str] | frozenset[str]) -> str:
    """Why CODEOWNERS *rules* do not make every change need a person's review, or ``""``.

    The last matching line wins, so the last catch-all line gives every path its
    owners, and each line after it re-owns its own paths: all of those must name
    people only. *machines* are the merger's and the other machine roles' logins.

    shortcut: a machine user named like a person and not configured here, or a
    team, passes: GitHub does not say which accounts are machines. The owners are
    named in ``via`` so the person can check them."""
    last = max((i for i, (pattern, _o) in enumerate(rules) if pattern in _CATCH_ALL), default=None)
    if last is None:
        return "CODEOWNERS must give every path a person as owner: it has no `*` line"
    for pattern, owners in rules[last:]:
        if not owners:
            return f"CODEOWNERS line {pattern!r} leaves its paths without an owner"
        bots = [o for o in owners if o.endswith("[bot]") or _login(o) in machines]
        if bots:
            return f"CODEOWNERS line {pattern!r} names bots or machine roles ({', '.join(bots)})"
    return ""


# ---------------------------------------------------------------- #713: the Kiro key's environment

#: The states of the GitHub environment that holds KIRO_API_KEY (docs/designs/workflow-key.md,
#: section 5), each a warning of the setup check. `unverified`: the read failed.
KEY_ENV = "factory"
KEY_ENV_OK, KEY_ENV_OPEN, KEY_REPOSITORY_SECRET, KEY_ENV_UNVERIFIED = (
    "key_env_ok", "key_env_open", "key_repository_secret", "key_env_unverified")


def github_key_env(get: Get, owner: str, repo: str, branch: str, private: bool | None) -> dict[str, Any]:
    """#713: whether a branch's own workflow file can get the Kiro key, read as the merger
    (Environments: Read-only). ``{"state", "detail"}``:

    - ``key_env_ok``: the environment ``factory`` lets in exactly the default branch *branch*
      ("Selected branches and tags", one branch rule of that name, no tag rule);
    - ``key_env_open``: it exists and lets in more ("No restriction", "Protected branches only",
      or other rules); the detail names the setting;
    - ``key_repository_secret``: no such environment (not made, or GitHub refused it: on a private
      repository of GitHub Free it documents none, though one run had it, #755);
    - ``key_env_unverified``: the read failed.
    """
    base = f"repos/{quote(owner, safe='')}/{quote(repo, safe='')}/environments/{KEY_ENV}"
    setting = (f'Settings, Environments, "{KEY_ENV}", "Deployment branches and tags": choose "Selected '
               f'branches and tags" with one rule, the default branch "{branch}"')
    try:
        env = get(base)
    except GateHttpError as exc:
        if exc.status == 404:
            where = ("a public repository has environments: make the environment"
                     if private is False else
                     "make the environment where GitHub lets it; on a private repository of GitHub "
                     "Free it documents none, so try it, and the limit is accepted in writing either way")
            return {"state": KEY_REPOSITORY_SECRET,
                    "detail": f'no environment "{KEY_ENV}": KIRO_API_KEY is a repository secret, which '
                              f"any workflow of any branch can read; {where} (go-live.md step 3)"}
        return {"state": KEY_ENV_UNVERIFIED, "detail": f'environment "{KEY_ENV}": HTTP {exc.status}'}
    policy = env.get("deployment_branch_policy") if isinstance(env, dict) else None
    if not isinstance(policy, dict):
        return {"state": KEY_ENV_OPEN, "detail": f'environment "{KEY_ENV}" has "No restriction": a workflow '
                                                 f"file of any branch can get the key. {setting}"}
    if policy.get("protected_branches"):
        return {"state": KEY_ENV_OPEN, "detail": f'environment "{KEY_ENV}" lets in "Protected branches only": '
                                                 f"every protected branch, not only the default one. {setting}"}
    if not policy.get("custom_branch_policies"):
        return {"state": KEY_ENV_UNVERIFIED, "detail": f'environment "{KEY_ENV}": an unknown branch policy'}
    try:
        rules = get(f"{base}/deployment-branch-policies?per_page=100")
    except GateHttpError as exc:
        return {"state": KEY_ENV_UNVERIFIED, "detail": f'the branch rules of "{KEY_ENV}": HTTP {exc.status}'}
    rows = rules.get("branch_policies") if isinstance(rules, dict) else None
    if not isinstance(rows, list):
        return {"state": KEY_ENV_UNVERIFIED, "detail": f'the branch rules of "{KEY_ENV}": an unknown answer'}
    names = [(str(r.get("type") or "branch"), str(r.get("name") or "")) for r in rows if isinstance(r, dict)]
    if names == [("branch", branch)]:
        return {"state": KEY_ENV_OK, "detail": f'environment "{KEY_ENV}" lets in only the default branch "{branch}"'}
    listed = ", ".join(f"{t} {n}" for t, n in names) or "none"
    return {"state": KEY_ENV_OPEN, "detail": f'environment "{KEY_ENV}" lets in {listed}, not only the default '
                                             f'branch "{branch}". {setting}'}
