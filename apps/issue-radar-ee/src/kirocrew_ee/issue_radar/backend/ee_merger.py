"""The merger (EE, U1/U3, #27): the ONE component allowed to merge, and it is not an agent.

Two ways it runs, both with no model call:

* **The built-in merger step** (design v0.1 T8): a binding whose ``steps.merger``
  is ``kind: builtin`` runs :func:`run_builtin` through the step runner
  (``ee_steps``), on GitLab and GitHub. Its rule is a file on the repository's
  default branch (``rules_file``), read from the runner's verified checkout of
  that branch on every run (:func:`load_rule`). A missing or invalid file merges
  nothing (``rules_missing``).
* **The old sweep** (:func:`sweep_once`): every connected GitLab repository with
  EE roles and no merger step of its own, with the fixed :data:`LEGACY_RULE`.

Neither merges a repository the factory is in (#708): its ``factory.yml`` and its merger
file on the default branch (``ee_needs_you.factory_files``). The step reads them from its
own checkout, the old sweep every ``ee_steps.FACTS_READ_SECS`` (:func:`factory_waits`).
There the factory's merger takes over once a person said yes to its plan on the repository's
page (``ee_use_factory``); until then nothing is merged.

Either way a merge request is merged only when:

* it is not a draft and targets the repository's default branch;
* enough PEOPLE approved its CURRENT head commit. A person is a login that is not
  one of the app's own accounts (``identity.own_accounts``: automation, crews,
  triager, merger, ...), now or in an earlier run (``own-logins.json``). GitHub: the latest review of each person is ``APPROVED``
  on the head SHA. GitLab gives no SHA per approval, so an approval counts only
  when it was given after the push that made the current head (the MR's newest
  diff version);
* the rule's required checks are ``success`` on the head SHA and no other check
  or commit status reported for it failed or is still running (outside CI such as
  ``ci/jenkins/...`` included); on GitLab also the head pipeline per the rule,
  counted only when it ran CI jobs and no app account made it
  (:func:`_pipeline_verdict`);
* the forge says it can be merged.

The merge runs under the ``merger`` role, which no agent path can select, with
the head SHA pinned (GitLab ``sha``, GitHub ``sha``): a push between the check and
the merge makes the forge refuse it. A merger without a credential of its own is
refused, never run under the owner's login.

After a merge, a tracker issue that spans several repositories (U3, Redmine
``Repos`` field) is closed only when EVERY listed repository has a merged merge
request referencing it (``Redmine #N`` in title or description). Until then it
stays open and gets one comment per landed part.
"""

from __future__ import annotations

import html
import json
import logging
import os
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

from . import ee_creds, gitlab_client, identity, redmine_tracker, store

logger = logging.getLogger("kirocrew.app.issue-radar.merger")

MERGE_INTERVAL_SEC = 60
MAX_MRS = 50  # open merge requests looked at per run (one page)
RULES_MAX_BYTES = 64 * 1024
_REF = re.compile(r"\bRedmine\s*#(\d+)\b", re.IGNORECASE)
_GH_PROJECT = re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")
_SHA = re.compile(r"^[0-9a-f]{40}$|^[0-9a-f]{64}$")
_past_lock = threading.Lock()


# ------------------------------------------------------------------- rule


@dataclass(frozen=True)
class Rule:
    """The merge rule of one repository (``merger.md``, "Rule file")."""

    approvals: int = 1
    approvers: tuple[str, ...] = ()  # empty: the binding's humans (:func:`with_people`); none: nobody
    checks: tuple[str, ...] = ()
    pipeline: str = "success"  # GitLab head pipeline: success | not_failed
    method: str = "merge"  # GitHub: merge | squash | rebase; GitLab: merge | squash
    delete_branch: bool = True  # GitLab; GitHub uses the repository's own setting
    feature_checks: tuple[str, ...] = ()  # also required for a part merged into a handed-over design's branch


#: The old sweep's fixed rule: one person, a pipeline that did not fail.
LEGACY_RULE = Rule(pipeline="not_failed")

RULE_KEYS = ("approvals", "approvers", "checks", "pipeline", "method", "delete_branch", "feature_checks")
METHODS = {"gitlab": ("merge", "squash"), "github": ("merge", "squash", "rebase")}


class RulesMissing(Exception):
    """The rule file is missing or invalid: merge nothing."""


def _strings(value: Any, field: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(x, str) and x.strip() and len(x) <= 255 for x in value):
        raise RulesMissing(f"merge.{field} must be a list of names")
    return tuple(x.strip() for x in value)


def parse_rule(text: str, forge_kind: str) -> Rule:
    """The :class:`Rule` in rule-file *text*; :class:`RulesMissing` when invalid."""
    try:
        import yaml
    except ImportError:
        raise RulesMissing("reading the rule file needs PyYAML") from None
    try:
        doc = yaml.safe_load(text)
    except yaml.YAMLError:
        raise RulesMissing("the rule file is not valid YAML") from None
    if not isinstance(doc, dict) or type(doc.get("version")) is not int or doc["version"] != 1 \
            or set(doc) - {"version", "merge"}:
        raise RulesMissing("the rule file must be {version: 1, merge: {...}}")
    body = doc.get("merge")
    if not isinstance(body, dict):
        raise RulesMissing("merge: must be a mapping")
    unknown = sorted(str(k) for k in body if k not in RULE_KEYS)
    if unknown:
        raise RulesMissing(f"merge: unknown key {unknown[0]}")
    d = Rule()
    approvals = body.get("approvals", d.approvals)
    if isinstance(approvals, bool) or not isinstance(approvals, int) or not 1 <= approvals <= 20:
        raise RulesMissing("merge.approvals must be an integer from 1 to 20")
    pipeline = body.get("pipeline", d.pipeline)
    if pipeline not in ("success", "not_failed"):
        raise RulesMissing("merge.pipeline must be success or not_failed")
    method = body.get("method", d.method)
    if method not in METHODS.get(forge_kind, ()):
        raise RulesMissing(f"merge.method must be one of {', '.join(METHODS.get(forge_kind, ()))} on {forge_kind}")
    delete = body.get("delete_branch", d.delete_branch)
    if not isinstance(delete, bool):
        raise RulesMissing("merge.delete_branch must be true or false")
    return Rule(
        approvals=approvals,
        approvers=_strings(body.get("approvers", []), "approvers"),
        checks=_strings(body.get("checks", []), "checks"),
        pipeline=pipeline,
        method=method,
        delete_branch=delete,
        feature_checks=_strings(body.get("feature_checks", []), "feature_checks"),
    )


def load_rule(worktree: Path, rules_file: str, forge_kind: str) -> Rule:
    """The rule from *rules_file* in the verified default-branch checkout.

    Only a regular file inside the checkout: a committed symlink that points out
    of it (to the role store, say) is refused like a missing file."""
    root = os.path.realpath(worktree)
    path = os.path.realpath(os.path.join(root, rules_file))
    if os.path.commonpath([root, path]) != root or not os.path.isfile(path):
        raise RulesMissing(f"{rules_file} is not on the default branch")
    if os.path.getsize(path) > RULES_MAX_BYTES:
        raise RulesMissing(f"{rules_file} is larger than {RULES_MAX_BYTES} bytes")
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        raise RulesMissing(f"{rules_file} is not readable UTF-8") from None
    return parse_rule(text, forge_kind)


# -------------------------------------------------------------- readiness

#: GitLab's project and group access-token users: bots, never a person.
_FORGE_BOT = re.compile(r"^(?:project|group)_\d+_bot", re.IGNORECASE)
#: GitHub review authors who belong to the repository. Anyone may review a public
#: repository; an outsider's approval never counts.
PEOPLE = ("OWNER", "MEMBER", "COLLABORATOR")
_ORDER = ("success", "neutral", "pending", "failed")


def _counted(logins: list[str], own: set[str], rule: Rule) -> list[str]:
    """The people among *logins*: named in the rule's approvers (an allowlist:
    the merge rule's ``approvers``, else the binding's ``humans``,
    :func:`with_people`), and, as an extra layer, not one of the app's accounts and
    not a forge bot (``project_12_bot...``, ``<app>[bot]``). With nobody named,
    nobody counts: a crew account another gateway made is unknown here (T22).
    Case-insensitive, each login once."""
    allowed = {a.casefold() for a in rule.approvers}
    out: list[str] = []
    for login in logins:
        key = login.casefold()
        if not login or key in own or _FORGE_BOT.match(login) or key.endswith("[bot]"):
            continue
        if key in allowed and key not in {x.casefold() for x in out}:
            out.append(login)
    return out


def binding_humans(binding: str | None) -> tuple[str, ...]:
    """The binding's ``humans`` in ``roles.json``: the people whose approval counts
    when the merge rule names no approvers."""
    if not binding:
        return ()
    entry = (ee_creds.load_roles().get("bindings") or {}).get(binding) or {}
    humans = entry.get("humans") or []
    return tuple(h for h in humans if isinstance(h, str) and h) if isinstance(humans, list) else ()


def humans_named(binding: str | None) -> tuple[str, ...] | None:
    """:func:`binding_humans`, or ``None`` when the binding has no ``humans`` key at
    all: a binding set up with ``ee-config`` alone, before anybody named people for
    it. An empty list is not that: it says "nobody"."""
    entry = (ee_creds.load_roles().get("bindings") or {}).get(binding) if binding else None
    return binding_humans(binding) if isinstance(entry, dict) and "humans" in entry else None


def with_people(rule: Rule, binding: str | None) -> Rule:
    """*rule* with the allowlist in force. The binding's ``humans`` are a ceiling:
    the rule file's ``approvers`` can narrow them, never widen them, so a person the
    owner did not name for the repository never counts, whatever a merge request
    writes into the rule file.

    * both name people: only the logins in both count (case-folded);
    * the file names nobody: the binding's humans;
    * the binding names nobody (``humans: []``): nobody, whatever the file says;
    * the binding has no ``humans`` key at all: the file's own list. This is the
      ``ee-config``-only path from before the repository page; the page and
      ``PUT /bindings/{id}/approvers`` always write the key, so it ends with the
      first change made there."""
    named = humans_named(binding)
    if named is None:
        return rule
    if not rule.approvers:
        return replace(rule, approvers=named)
    allowed = {h.casefold() for h in named}
    return replace(rule, approvers=tuple(a for a in rule.approvers if a.casefold() in allowed))


#: Why a binding's built-in merger merges nothing: no person is named.
NO_APPROVERS = ("nothing merged: no person is named whose approval counts; list them as humans: "
                "[<login>, ...] on the binding (ee-config) or as merge.approvers in the rule file")
#: The binding's ``humans`` is an empty list.
NOBODY_NAMED = ("nothing merged: the binding names nobody (humans is an empty list); name who approves for this "
                "repository")
#: The rule file names people, and none of them is among the binding's humans.
#: #708: the factory is in the repository, and its merger is not this repository's merger yet.
FACTORY_WAITS = ("merging waits for your yes. The factory is in this repository, so its own "
                 "merger merges here, not the built-in rule: say yes to the switch under \"The factory in this "
                 "repository\" (Switch to the factory's merger)")
NOT_AMONG_HUMANS = ("nothing merged: none of merge.approvers in the rule file is among the people named for this "
                    "repository (the binding's humans); the rule file can narrow that list, not add to it")


def _ts(value: Any) -> datetime | None:
    try:
        t = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def gitlab_head_approvers(approvals: dict, versions: list, sha: str, own: set[str], rule: Rule) -> list[str] | None:
    """People who approved *sha*, the MR's current head; ``None`` while GitLab has
    not recorded *sha* as the MR's newest diff version.

    GitLab keeps an approval across a push unless the project resets approvals
    (a paid feature), and gives no SHA per approval. So an approval counts only
    when its ``approved_at`` is not before the newest version was created, the
    push that made *sha* the head. No ``approved_at``: it does not count."""
    rows = [v for v in versions if isinstance(v, dict)]
    rows.sort(key=lambda v: int(v.get("id") or 0), reverse=True)
    if not rows or rows[0].get("head_commit_sha") != sha:
        return None
    pushed = _ts(rows[0].get("created_at"))
    if pushed is None:
        return None
    logins = []
    for row in approvals.get("approved_by") or []:
        at = _ts((row or {}).get("approved_at"))
        if at is not None and at >= pushed:
            logins.append(str(((row or {}).get("user") or {}).get("username") or ""))
    return _counted(logins, own, rule)


def github_head_approvers(reviews: list, sha: str, own: set[str], rule: Rule) -> list[str]:
    """People of the repository (:data:`PEOPLE`) whose latest review (approve,
    request changes, dismissed) is ``APPROVED`` on *sha*. An approval of an older
    commit does not count."""
    latest: dict[str, dict] = {}
    for r in sorted((r for r in reviews if isinstance(r, dict)), key=lambda r: int(r.get("id") or 0)):
        if r.get("state") in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED") and r.get("login"):
            latest[str(r["login"]).casefold()] = r
    return _counted([str(r["login"]) for r in latest.values()
                     if r.get("state") == "APPROVED" and r.get("commit_id") == sha
                     and r.get("association") in PEOPLE], own, rule)


def checks_verdict(results: dict[str, str], rule: Rule) -> str | None:
    """``None`` when the head's checks allow a merge, else the reason.

    *results*: check or status name -> ``success`` | ``neutral`` (skipped, manual,
    allowed to fail) | ``pending`` | ``failed``. Every name the rule requires must
    be ``success``; a name the forge does not report is waited for, never a pass.
    Any other reported check that failed or is still running blocks too."""
    for name in rule.checks:
        state = results.get(name)
        if state in ("failed", "neutral"):
            return f"check {name} did not succeed" if state == "neutral" else f"check {name} failed"
        if state != "success":
            return f"waiting for {name}"
    for name, state in sorted(results.items()):
        if state == "failed":
            return f"check {name} failed"
    for name, state in sorted(results.items()):
        if state == "pending":
            return f"waiting for {name}"
    return None


def _latest(rows: list[tuple[int, str, str]]) -> dict[str, str]:
    """``{name: state}`` of the highest id per name, from ``(id, name, state)``."""
    best: dict[str, tuple[int, str]] = {}
    for rid, name, state in rows:
        if name not in best or rid > best[name][0]:
            best[name] = (rid, state)
    return {k: v for k, (_, v) in best.items()}


def _gitlab_state(row: dict) -> str:
    st = str(row.get("status") or "")
    if st == "success":
        return "success"
    if st in ("skipped", "manual") or (st in ("failed", "canceled") and row.get("allow_failure")):
        return "neutral"
    return "failed" if st in ("failed", "canceled") else "pending"


def gitlab_status_results(jobs: list, statuses: list, own: set[str]) -> dict[str, str]:
    """The head commit's checks on GitLab: the jobs of its head pipeline, latest per
    name, plus the commit statuses outside that pipeline (outside CI such as
    ``ci/jenkins/...``). A status with a name of a head-pipeline job does not
    override the job, and a status posted by one of the app's own accounts (a
    crew faking a green check) is ignored."""
    out = _latest([(int(j.get("id") or 0), str(j["name"]), _gitlab_state(j))
                   for j in jobs if isinstance(j, dict) and j.get("name")])
    outside = _latest([
        (int(s.get("id") or 0), str(s["name"]), _gitlab_state(s)) for s in statuses
        if isinstance(s, dict) and s.get("name") and str(s["name"]) not in out
        and str(((s.get("author") or {}).get("username")) or "").casefold() not in own
    ])
    return {**out, **outside}


def github_check_results(check_runs: list, statuses: list, own: set[str]) -> dict[str, str]:
    """The head commit's checks on GitHub: check runs and commit statuses
    (``ci/jenkins`` style contexts), latest per name, the worse one when a name is
    reported both ways. Runs of an app and statuses posted by one of the app's own
    accounts are ignored."""
    runs = []
    for c in check_runs:
        if not isinstance(c, dict) or not c.get("name") or f"{c.get('app') or ''}[bot]".casefold() in own:
            continue
        if c.get("status") != "completed":
            v = "pending"
        elif c.get("conclusion") == "success":
            v = "success"
        elif c.get("conclusion") in ("neutral", "skipped"):
            v = "neutral"
        else:
            v = "failed"
        runs.append((int(c.get("id") or 0), str(c["name"]), v))
    out = _latest(runs)
    sts = _latest([
        (int(s.get("id") or 0), str(s["context"]),
         "success" if s.get("state") == "success" else "pending" if s.get("state") == "pending" else "failed")
        for s in statuses
        if isinstance(s, dict) and s.get("context") and str(s.get("creator") or "").casefold() not in own
    ])
    for name, v in sts.items():
        if name not in out or _ORDER.index(v) > _ORDER.index(out[name]):
            out[name] = v
    return out


#: Pipeline sources that run the repository's own CI for a push or a merge
#: request, whoever pushed. Any other source (``api``, ``web``, ``trigger``, ...)
#: counts only when a person started it; ``external`` never does.
_CI_SOURCES = ("push", "merge_request_event", "schedule", "external_pull_request_event")


def _pipeline_counts(hp: dict, own: set[str]) -> bool:
    """Whether the head pipeline is CI that the rule may rely on: one of
    :data:`_CI_SOURCES`, or any other source (``external``, ``api``, ``web``,
    ``trigger``, ...) when it was started by someone who is not one of the app's
    accounts. A commit status creates (or joins) a pipeline: a crew that posts one
    on a head with no pipeline gets an ``external`` pipeline whose user is the
    crew (GitLab 19.5 CE, stand, 2026-11-08). An answer without ``source``, or
    without the user for a source that needs one, does not count."""
    source = str(hp.get("source") or "")
    if not source:
        return False
    if source in _CI_SOURCES:
        return True
    by = str(((hp.get("user") or {}).get("username")) or "").casefold()
    return bool(by) and by not in own


def _ci_work(hp: dict, jobs: list, statuses: list, own: set[str]) -> list[dict]:
    """What CI ran for the head pipeline: its jobs and bridges
    (``pipelines/:id/jobs`` and ``/bridges``, which list no commit statuses) or,
    for an ``external`` pipeline, the statuses in it that no app account posted."""
    if hp.get("source") == "external":
        return [x for x in statuses if isinstance(x, dict) and x.get("name")
                and x.get("pipeline_id") in (None, hp.get("id"))
                and str(((x.get("author") or {}).get("username")) or "").casefold() not in own]
    return [x for x in jobs if isinstance(x, dict) and x.get("name")]


def _pipeline_verdict(mr: dict, sha: str, rule: Rule, jobs: list | None = None,
                      own: set[str] | frozenset[str] = frozenset(), statuses: list | None = None) -> str | None:
    """``None`` when the head pipeline allows a merge, else the reason.

    A head pipeline with no CI work (:func:`_ci_work`) ran no CI, whatever its
    status says: a ``[skip ci]`` head gets a ``skipped`` pipeline with no job, and
    a status a crew posts on it turns it ``success`` (stand, 2026-11-08). A head
    pipeline that does not count (:func:`_pipeline_counts`) blocks under both
    rules; only no pipeline at all passes ``not_failed`` (a project without CI)."""
    hp = mr.get("head_pipeline") or None
    if not hp:
        return "waiting for a pipeline" if rule.pipeline == "success" else None
    if not _pipeline_counts(hp, own):
        return "waiting for a pipeline that a push or a person started"
    if hp.get("sha") != sha:
        return "waiting for the head commit's pipeline"
    if not _ci_work(hp, jobs or [], statuses or [], own):
        return "no CI job ran on the head commit (CI skipped)"
    status = str(hp.get("status") or "")
    if status == "success" or (rule.pipeline == "not_failed" and status in ("skipped", "manual")):
        return None
    if status in ("failed", "canceled"):
        return f"pipeline {status}"
    return f"waiting for the pipeline ({status or 'unknown'})"


def _job_succeeded_verdict(mr: dict, jobs: list, statuses: list, own: set[str], rule: Rule) -> str | None:
    """Under ``pipeline: success``, the head pipeline must have CI work that
    succeeded: a pipeline of manual or skipped jobs that a crew's status turned
    ``success`` is not a green pipeline."""
    hp = mr.get("head_pipeline") or None
    if rule.pipeline != "success" or not hp:
        return None
    if any(_gitlab_state(x) == "success" for x in _ci_work(hp, jobs, statuses, own)):
        return None
    return "no CI job succeeded on the head commit"


#: The verdicts of :func:`_approvals_verdict`: all a change may still wait for to be "waiting" in the report.
_APPROVAL_WHY = re.compile(r"^(?:no human approval|\d+ of \d+ human approvals) on the head commit$")


def _approvals_verdict(people: list[str], rule: Rule) -> str | None:
    if len(people) >= rule.approvals:
        return None
    if not people:
        return "no human approval on the head commit"
    return f"{len(people)} of {rule.approvals} human approvals on the head commit"


def gitlab_ready(mr: dict, approvals: dict, versions: list, jobs: list, statuses: list, own: set[str],
                 rule: Rule, target: str | None = None) -> tuple[bool, str]:
    """Whether a GitLab MR may be merged now; the first failing reason otherwise."""
    if not mr.get("iid"):
        return False, "unreadable"
    if mr.get("state") != "opened":
        # Read fresh, after the list: another gateway's merger (or a person) may
        # have merged or closed it since. Never merged twice (T22).
        return False, f"already {mr.get('state') or 'not open'}"
    if target is not None and mr.get("target_branch") != target:
        return False, f"targets {mr.get('target_branch')}, not {target}"
    if mr.get("draft") or mr.get("work_in_progress"):
        return False, "draft"
    sha = str(mr.get("sha") or "")
    if not _SHA.match(sha):
        return False, "no head commit"
    people = gitlab_head_approvers(approvals, versions, sha, own, rule)
    if people is None:
        return False, "waiting for GitLab to record the head commit"
    why = (_approvals_verdict(people, rule) or _pipeline_verdict(mr, sha, rule, jobs, own, statuses)
           or checks_verdict(gitlab_status_results(jobs, statuses, own), rule)
           or _job_succeeded_verdict(mr, jobs, statuses, own, rule))
    if why:
        return False, why
    status = mr.get("detailed_merge_status") or mr.get("merge_status") or ""
    if status not in ("mergeable", "can_be_merged"):
        return False, f"merge status {status}"
    return True, "ok"


def github_ready(pr: dict, reviews: list, check_runs: list, statuses: list, own: set[str], rule: Rule,
                 target: str) -> tuple[bool, str]:
    """Whether a GitHub pull request may be merged now; the first failing reason otherwise."""
    if not pr.get("number"):
        return False, "unreadable"
    if pr.get("merged") is not False or pr.get("state") != "open":
        # Read fresh, after the list (T22): merged or closed since, never merged twice.
        if pr.get("merged") is True:
            return False, "already merged"
        if pr.get("state") != "open":
            return False, f"already {pr.get('state') or 'not open'}"
        return False, "merge state unreadable"
    if pr.get("base") != target:
        return False, f"targets {pr.get('base')}, not {target}"
    if pr.get("draft"):
        return False, "draft"
    sha = str(pr.get("sha") or "")
    if not _SHA.match(sha):
        return False, "no head commit"
    why = (_approvals_verdict(github_head_approvers(reviews, sha, own, rule), rule)
           or checks_verdict(github_check_results(check_runs, statuses, own), rule))
    if why:
        return False, why
    if pr.get("mergeable") is not True or pr.get("mergeable_state") not in ("clean", "unstable", "has_hooks"):
        return False, f"merge state {pr.get('mergeable_state') or 'unknown'}"
    return True, "ok"


# ------------------------------------------------------------ forge calls


def _api(
    path: str,
    host: str,
    *,
    method: str = "GET",
    body: dict | None = None,
    role: str,
    binding: str | None = None,
    paginate: bool = False,
) -> Any:
    with identity.acting_as(role, binding):
        if paginate:
            return gitlab_client._glab_api(path, host=host, paginate=True)
        return gitlab_client._glab_api(path, host=host, method=method, body=body)


def _gh(path: str, jq: str, *, role: str, binding: str | None, paginate: bool = False) -> list[dict]:
    from . import github_client as gh

    with identity.acting_as(role, binding):
        timeout = gh.GH_PAGINATE_TIMEOUT_SEC if paginate else gh.GH_TIMEOUT_SEC
        return gh._run_gh_api(path, jq, paginate=paginate, timeout=timeout)


def _login(host: str, role: str, scope: str | None, forge_kind: str) -> str:
    if forge_kind == "github":
        from . import github_client as gh

        with identity.acting_as(role, scope):
            return str(gh.get_current_login() or "")
    user = _api("user", host, role=role, binding=scope)
    return str(user.get("username") or "") if isinstance(user, dict) else ""


def _own_logins(host: str, forge_kind: str = "gitlab", notes: list[str] | None = None) -> set[str] | None:
    """The logins of every non-person account on *host* (``identity.own_accounts``,
    all bindings), or ``None`` when one of them cannot be read: then that
    account's approval would look like a person's, so the run merges nothing."""
    out: set[str] = set()
    known = _ref_logins(host)
    fresh: dict[str, str] = {}
    for role, scope in identity.own_accounts(host):
        try:
            ref = identity.credential_for(host, role, scope)
        except ee_creds.CredentialError:
            ref = None
        rejected = False
        try:
            login = _login(host, role, scope, forge_kind)
        except Exception as exc:  # noqa: BLE001 - an unreadable login is handled below
            login = ""
            # Only a token the forge rejects (401) falls back to its recorded login: a
            # timeout or a 5xx may hide a reference re-pointed at another account.
            rejected = bool(re.search(r"\b401\b", str(exc)))
        if login:
            out.add(login.casefold())
            if ref:
                fresh[ref] = login.casefold()
            continue
        # T15b: an account whose token no longer works (a retired crew's revoked
        # token) still has the login this app read for it before; with it, that
        # account's old approvals stay the app's, and the rest of the run goes on.
        old = known.get(ref) if ref and rejected else None
        if not old:
            logger.warning("merger: login for %s unreadable; merging nothing on %s", role, host)
            return None
        logger.warning("merger: the token of %s is rejected; using the login recorded for %s (%s)", role, ref, old)
        if notes is not None:
            notes.append(f"{ref}: token rejected, its recorded login {old} still counts as the app's")
        out.add(old)
    record_ref_logins(host, fresh)
    return _with_past_logins(host, out)


def _past_logins_path() -> Path:
    return store.app_data_dir(store.APP_NAME) / "own-logins.json"


def _with_past_logins(host: str, now: set[str]) -> set[str] | None:
    """*now* plus every login the app's accounts had on *host* in an earlier run,
    kept in ``own-logins.json``. A crew removed from the role store (retired, its
    credential renamed or rotated to another account) then still does not count as
    a person for an approval it gave before. ``None`` when the file cannot be read
    (merge nothing); to forget a login, remove it from the file by hand."""
    p = _past_logins_path()
    with _past_lock:
        return _merge_past_logins(p, host, now)


def past_logins() -> dict[str, list[str]] | None:
    """``own-logins.json`` as ``{host: [login]}`` (``{}`` when there is none), or
    ``None`` when it is unreadable. For ``ee-config export`` (T19)."""
    try:
        doc = json.loads(_past_logins_path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        return None
    hosts = doc.get("hosts") if isinstance(doc, dict) else None
    if not isinstance(hosts, dict) or not all(
        isinstance(v, list) and all(isinstance(x, str) for x in v) for v in hosts.values()
    ):
        return None
    return {h: sorted({x.casefold() for x in v}) for h, v in hosts.items() if v}


def _ref_logins(host: str) -> dict[str, str]:
    """``own-logins.json``'s ``refs``: credential reference -> the login last read
    for it on *host* ({} when there is none or the file is unreadable; the caller
    then refuses as before)."""
    try:
        doc = json.loads(_past_logins_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    refs = (doc.get("refs") or {}).get(host) if isinstance(doc, dict) and isinstance(doc.get("refs"), dict) else None
    if not isinstance(refs, dict):
        return {}
    return {k: v.casefold() for k, v in refs.items() if isinstance(k, str) and isinstance(v, str) and v}


def forget_ref_login(ref: str) -> None:
    """Drop *ref*'s recorded login on every host (its secret or source changed:
    the next read records the account it names now). Best effort."""
    p = _past_logins_path()
    with _past_lock:
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        refs = doc.get("refs") if isinstance(doc, dict) else None
        if not isinstance(refs, dict) or not any(isinstance(v, dict) and ref in v for v in refs.values()):
            return
        for v in refs.values():
            if isinstance(v, dict):
                v.pop(ref, None)
        tmp = p.with_name(f".{p.name}.{os.getpid()}.{threading.get_ident()}.tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=2, sort_keys=True)
            fh.write("\n")
        os.replace(tmp, p)


def record_ref_logins(host: str, logins: dict[str, str]) -> None:
    """Record *logins* (credential reference -> login) for *host* in
    ``own-logins.json`` (``refs``), next to ``hosts``. Called by every merger run
    and by binding verify, which read each account's login anyway. ``hosts`` is
    left to the merger run (``_with_past_logins``), which adds every login it reads.
    Best effort: an unreadable file is left alone (the run then refuses through
    ``_with_past_logins``)."""
    if not logins:
        return
    p = _past_logins_path()
    with _past_lock:
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except FileNotFoundError:
            doc = {"version": 1, "hosts": {}}
        except (OSError, ValueError):
            return
        if not isinstance(doc, dict) or not isinstance(doc.get("hosts", {}), dict):
            return
        refs = doc.setdefault("refs", {})
        if not isinstance(refs, dict):
            return
        cur = refs.setdefault(host, {})
        if not isinstance(cur, dict):
            return
        new = {k: v.casefold() for k, v in logins.items()}
        if all(cur.get(k) == v for k, v in new.items()):
            return
        cur.update(new)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(f".{p.name}.{os.getpid()}.{threading.get_ident()}.tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=2, sort_keys=True)
            fh.write("\n")
        os.replace(tmp, p)


def remember_logins(host: str, logins: set[str]) -> bool:
    """Add *logins* to ``own-logins.json`` for *host* (``ee-config apply`` of a
    config from another gateway, T19). False when the file is unreadable."""
    with _past_lock:
        return _merge_past_logins(_past_logins_path(), host, {x.casefold() for x in logins}) is not None


def _merge_past_logins(p: Path, host: str, now: set[str]) -> set[str] | None:
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        doc = {"version": 1, "hosts": {}}
    except (OSError, ValueError):
        logger.warning("merger: %s is not readable JSON; merging nothing on %s", p, host)
        return None
    hosts = doc.get("hosts") if isinstance(doc, dict) else None
    past = hosts.get(host, []) if isinstance(hosts, dict) else None
    if not isinstance(past, list) or not all(isinstance(x, str) for x in past):
        logger.warning("merger: %s must be {version: 1, hosts: {host: [login]}}; merging nothing on %s", p, host)
        return None
    merged = now | {x.casefold() for x in past}
    if merged != set(past):
        hosts[host] = sorted(merged)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(f".{p.name}.{os.getpid()}.{threading.get_ident()}.tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=2, sort_keys=True)
            fh.write("\n")
        os.replace(tmp, p)
    return merged


#: Merging was switched off for the binding (``PUT /bindings/{id}/merger``) while a run was on its way.
SWITCHED_OFF = "merging was switched off for this repository; nothing more is merged"


def _switched_off(binding: str | None) -> bool:
    """Asked again right before each merge: a run that started before the switch
    went off merges nothing after it."""
    from . import ee_gateway

    return bool(binding) and ee_gateway.merger_switched_off(binding)


def _reader(host: str, binding: str | None) -> str:
    """Reads are the app's background work (automation); without an automation
    credential of its own they run as the merger, never under the owner's login."""
    return identity.AUTOMATION if identity.credential_for(host, identity.AUTOMATION, binding) else identity.MERGER


Seen = set[tuple[str | None, int | None, str]]


def _activity_not_merged(seen: Seen | None, binding: str | None, sigil: str, n: Any, why: str) -> None:
    """#710: a merge request this run did not merge, and why. Written once while the reason holds."""
    if seen is None or not isinstance(n, int):
        return
    from . import ee_activity

    reason = ee_activity.code(why)
    seen.add(("mr", n, reason))
    ee_activity.clear("merger", binding=binding, kind="mr", number=n, keep={reason})
    ee_activity.condition("merger", "not_merged", reason=reason, binding=binding, kind="mr", number=n,
                     text=f"{sigil}{n} not merged: {why}")


def _activity_merged(seen: Seen | None, binding: str | None, sigil: str, n: int, who: str) -> None:
    """#710: a merge request this run merged."""
    if seen is None:
        return
    from . import ee_activity

    ee_activity.clear("merger", binding=binding, kind="mr", number=n, text=f"{sigil}{n} merged")
    ee_activity.record("merger", "merged", binding=binding, kind="mr", number=n,
                       text=f"{sigil}{n} merged" + (f" (approved by {who})" if who else ""))


def _sweep_gitlab(host: str, project: str, binding: str | None, rule: Rule, own: set[str], *,
                  target: str | None, reader: str, feature: Feature | None = None,
                  report: dict[str, Any] | None = None, seen: Seen | None = None) -> tuple[list[str], list[str]]:
    """Merge the ready MRs of one GitLab project. ``(actions, notes)``. A failure
    on one MR is noted and the next one is looked at. With *feature*, *target* is
    a handed-over design's branch and *rule* its rule without approvals; a merge
    request that touches a gate path is judged by ``feature.gated`` instead."""
    owner, _, repo = project.rpartition("/")
    pid = gitlab_client.project_path(owner, repo)
    actions: list[str] = []
    notes: list[str] = []
    query = "state=opened&per_page=%d" % MAX_MRS
    if target is not None:
        query += "&target_branch=" + quote(target, safe="")
    mrs = _api(f"projects/{pid}/merge_requests?{query}", host, role=reader, binding=binding)
    for mr in (mrs if isinstance(mrs, list) else [])[:MAX_MRS]:
        iid = mr.get("iid") if isinstance(mr, dict) else None
        try:
            iid = int(iid)
            base = f"projects/{pid}/merge_requests/{iid}"
            detail = _api(base, host, role=reader, binding=binding)
            detail = detail if isinstance(detail, dict) else {}
            approvals = _api(f"{base}/approvals", host, role=reader, binding=binding)
            approvals = approvals if isinstance(approvals, dict) else {}
            versions = _api(f"{base}/versions", host, role=reader, binding=binding, paginate=True)
            versions = versions if isinstance(versions, list) else []
            sha = str(detail.get("sha") or "")
            jobs: list = []
            statuses: list = []
            if _SHA.match(sha):
                hp = detail.get("head_pipeline") or {}
                if isinstance(hp.get("id"), int) and hp.get("sha") == sha:
                    jobs = _api(f"projects/{pid}/pipelines/{hp['id']}/jobs", host, role=reader,
                                binding=binding, paginate=True) or []
                    # trigger jobs (parent/child, multi-project) are listed apart
                    bridges = _api(f"projects/{pid}/pipelines/{hp['id']}/bridges", host, role=reader,
                                   binding=binding, paginate=True) or []
                    jobs = [*(jobs if isinstance(jobs, list) else []),
                            *(bridges if isinstance(bridges, list) else [])]
                statuses = _api(f"projects/{pid}/repository/commits/{sha}/statuses", host,
                                role=reader, binding=binding, paginate=True) or []
            use = rule
            if feature is not None and _touches_gate(
                    _gitlab_paths(pid, iid, versions, sha, host, reader, binding), feature.gate_paths):
                use = feature.gated  # a part that changes what is checked needs a person, like any merge request
            ok, why = gitlab_ready(detail, approvals, versions, jobs if isinstance(jobs, list) else [],
                                   statuses if isinstance(statuses, list) else [], own, use, target)
        except Exception as exc:  # noqa: BLE001 - one unreadable MR never stops the run
            notes.append(f"!{iid}: not readable ({type(exc).__name__})")
            _activity_not_merged(seen, binding, "!", iid, f"not readable ({type(exc).__name__})")
            continue
        if not ok:
            notes.append(f"!{iid}: {why}")
            _activity_not_merged(seen, binding, "!", iid, why)
            if report is not None and _APPROVAL_WHY.match(why) and _only_approval(gitlab_ready(
                    detail, approvals, versions, jobs if isinstance(jobs, list) else [],
                    statuses if isinstance(statuses, list) else [], own, replace(use, approvals=0), target)):
                _report_waiting(report, iid, sha, detail.get("target_branch"), detail.get("web_url"), detail.get("title"))
            continue
        body = {"sha": sha, "should_remove_source_branch": rule.delete_branch, "squash": rule.method == "squash"}
        if _switched_off(binding):
            notes.append(SWITCHED_OFF)
            break
        try:
            # A part is merged by an account the forge keeps out of the default branch (_part_merger): the
            # call names no target, and the author can change the merge request's target at any moment.
            merged = _api(f"{base}/merge", host, method="PUT", body=body,
                          role=feature.merge_role if feature is not None else identity.MERGER, binding=binding)
        except Exception as exc:  # noqa: BLE001 - a moved head (409) or a refusal: next MR
            notes.append(f"!{iid}: not merged ({type(exc).__name__})")
            _activity_not_merged(seen, binding, "!", iid, f"the merge was refused ({type(exc).__name__})")
            continue
        if not (isinstance(merged, dict) and merged.get("state") == "merged"):
            notes.append(f"!{iid}: not merged")
            _activity_not_merged(seen, binding, "!", iid, "the code host did not merge it")
            continue
        who = ", ".join(gitlab_head_approvers(approvals, versions, sha, own, rule) or [])
        _activity_merged(seen, binding, "!", iid, who)
        by = merged.get("merged_by") or merged.get("merge_user") or {}
        entry = _report_merged(report, iid, sha, merged.get("target_branch") or target, merged.get("merge_commit_sha"),
                               by.get("username") if isinstance(by, dict) else None)
        if feature is not None:
            if merged.get("target_branch") not in (None, target):
                notes.append(f"!{iid}: merged into {merged.get('target_branch')}, not {target}: its target was changed")
            parts, more = _close_parts("gitlab", host, project, binding, feature, detail, reader, f"!{iid}")
            entry["closes"] = parts
            notes += more
            _note_parts(binding, feature, iid, parts)
            actions.append(_feature_action(project, f"!{iid}", str(target), feature, use.approvals == 0, who, parts))
            continue  # the tracker is told when the design reaches the default branch, not per part
        actions.append(f"merged {project}!{iid} (approved by {who})")
        try:
            _after_merge({"host": host, "owner": owner, "repo": repo}, detail)
        except Exception as exc:  # noqa: BLE001 - the merge stands; the tracker is told next time
            logger.warning("merger: tracker update after %s!%s failed", project, iid, exc_info=True)
            notes.append(f"!{iid}: tracker not updated ({type(exc).__name__})")
    return actions, notes


def _sweep_github(project: str, binding: str, rule: Rule, own: set[str], *, target: str,
                  reader: str, feature: Feature | None = None,
                  report: dict[str, Any] | None = None, seen: Seen | None = None) -> tuple[list[str], list[str]]:
    """Merge the ready pull requests of one GitHub repository. ``(actions, notes)``.
    A failure on one pull request is noted and the next one is looked at. With
    *feature*, as :func:`_sweep_gitlab`."""
    from . import github_client as gh

    if not _GH_PROJECT.match(project):
        raise ValueError(f"not a GitHub repository: {project!r}")
    owner, repo = project.split("/")
    actions: list[str] = []
    notes: list[str] = []
    rows = _gh(f"repos/{project}/pulls?state=open&base={quote(target, safe='')}&per_page={MAX_MRS}",
               ".[] | {number}", role=reader, binding=binding)
    for row in rows[:MAX_MRS]:
        n = row.get("number") if isinstance(row, dict) else None
        try:
            n = int(n)
            found = _gh(f"repos/{project}/pulls/{n}",
                        "{number, state, merged, draft, mergeable, mergeable_state, sha: .head.sha, base: .base.ref, "
                        "title, description: .body}",
                        role=reader, binding=binding)
            pr = found[0] if len(found) == 1 else {}
            sha = str(pr.get("sha") or "")
            reviews: list = []
            check_runs: list = []
            statuses: list = []
            if _SHA.match(sha):
                reviews = _gh(f"repos/{project}/pulls/{n}/reviews?per_page=100",
                              ".[] | {id, state, commit_id, login: .user.login, association: .author_association}",
                              role=reader, binding=binding, paginate=True)
                check_runs = _gh(f"repos/{project}/commits/{sha}/check-runs?per_page=100",
                                 ".check_runs[] | {id, name, status, conclusion, app: .app.slug}",
                                 role=reader, binding=binding, paginate=True)
                statuses = _gh(f"repos/{project}/commits/{sha}/statuses?per_page=100",
                               ".[] | {id, context, state, creator: .creator.login}",
                               role=reader, binding=binding, paginate=True)
            use = rule
            if feature is not None and _touches_gate(_github_paths(project, target, sha, reader, binding),
                                                     feature.gate_paths):
                use = feature.gated
            ok, why = github_ready(pr, reviews, check_runs, statuses, own, use, target)
            if ok and feature is not None and use.approvals == 0 and not any(
                    v == "success" for v in github_check_results(check_runs, statuses, own).values()):
                # Without an approval, "nothing failed" is not enough: something must have passed.
                ok, why = False, "no check succeeded on the head commit"
        except Exception as exc:  # noqa: BLE001 - one unreadable pull request never stops the run
            notes.append(f"#{n}: not readable ({type(exc).__name__})")
            _activity_not_merged(seen, binding, "#", n, f"not readable ({type(exc).__name__})")
            continue
        if not ok:
            notes.append(f"#{n}: {why}")
            _activity_not_merged(seen, binding, "#", n, why)
            if report is not None and _APPROVAL_WHY.match(why) and _only_approval(github_ready(
                    pr, reviews, check_runs, statuses, own, replace(use, approvals=0), target)):
                _report_waiting(report, n, sha, pr.get("base"), f"https://{GITHUB_HOST}/{project}/pull/{n}", pr.get("title"))
            continue
        if _switched_off(binding):
            notes.append(SWITCHED_OFF)
            break
        try:
            with identity.acting_as(identity.MERGER, binding):
                if feature is not None:
                    # The call that names the branch to merge into: a pull request whose base was
                    # changed after the read is still merged into the feature branch, or not at all.
                    done = gh._run_gh_write("POST", f"repos/{owner}/{repo}/merges",
                                            {"base": target, "head": sha,
                                             "commit_message": f"Merge #{n} into {target} (a step of #{feature.parent})"})
                    merged = {"merged": isinstance(done, dict) and isinstance(done.get("sha"), str)}
                else:
                    merged = gh._run_gh_write("PUT", f"repos/{owner}/{repo}/pulls/{n}/merge",
                                              {"sha": sha, "merge_method": rule.method})
        except Exception as exc:  # noqa: BLE001 - a moved head (409), 405, a refusal: next PR
            notes.append(f"#{n}: not merged ({type(exc).__name__})")
            _activity_not_merged(seen, binding, "#", n, f"the merge was refused ({type(exc).__name__})")
            continue
        if isinstance(merged, dict) and merged.get("merged") is True:
            who = ", ".join(github_head_approvers(reviews, sha, own, rule))
            _activity_merged(seen, binding, "#", n, who)
            entry = _report_merged(report, n, sha, target, done.get("sha") if feature is not None else merged.get("sha"), None)
            if feature is not None:
                parts, more = _close_parts("github", GITHUB_HOST, project, binding, feature, pr, reader, f"#{n}")
                entry["closes"] = parts
                notes += more
                _note_parts(binding, feature, n, parts)
                actions.append(_feature_action(project, f"#{n}", target, feature, use.approvals == 0, who, parts))
            else:
                actions.append(f"merged {project}#{n} (approved by {who})")
        else:
            notes.append(f"#{n}: not merged")
            _activity_not_merged(seen, binding, "#", n, "the code host did not merge it")
    return actions, notes


# ------------------------------------------------------------- the report
# What a run says it did, in fields: the screens read these and no sentence
# (``ee_merger_report``, the same shape the factory's merger writes).


#: With the approvals left out, what a forge that asks for an approval itself still says of a ready change.
_FORGE_WAITS_APPROVAL = ("merge status not_approved", "merge state blocked")


def _only_approval(verdict: tuple[bool, str]) -> bool:
    """Whether a change judged without its approvals lacks nothing else: it would be
    merged, or the forge's own approval rule is all that holds it."""
    return verdict[0] or verdict[1] in _FORGE_WAITS_APPROVAL


def _report_waiting(report: dict[str, Any], number: int, head: str, target: Any, url: Any, title: Any) -> None:
    """A change that is ready in every respect except a person's approval."""
    report["waiting"].append({"number": number, "head": head, "target": target, "reason": "approval",
                              "url": url, "title": title})


def _report_merged(report: dict[str, Any] | None, number: int, head: str, target: Any, commit: Any,
                   by: Any) -> dict[str, Any]:
    """A change this run merged. The entry is returned so its ``closes`` can be filled."""
    entry = {"number": number, "head": head, "target": target, "merge_commit": commit, "closes": [], "by": by or "",
             "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    if report is not None:
        report["merged"].append(entry)
    return entry


# ------------------------------------------------- feature branches of handed-over designs

GITHUB_HOST = "github.com"
#: A part that changes one of these is judged like any merge request (a named
#: person's approval on its head): they decide what "green checks" means and
#: what the merger does. The rule file itself is added per run.
GATE_PATHS = (".gitlab-ci.yml", ".github/", ".gitlab/", ".issue-radar-ee/", "factory.yml", "factory/", ".kcfactory/")
MAX_FEATURES = 20
_PART_REF = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+#(\d{1,9})\b", re.IGNORECASE)
_NOTE_STEP = re.compile(r"^\d{1,3}\. #(\d{1,9}) ", re.MULTILINE)
_NOTE_COMMIT = re.compile(r"^Design: .* \(commit ([0-9a-f]{40}|[0-9a-f]{64})\)$", re.MULTILINE)


@dataclass(frozen=True)
class Feature:
    """The branch of a handed-over design that the forge itself vouches for."""

    branch: str
    parent: int  # the designed issue
    parts: frozenset[int]  # the part issues the person's hand-over note lists
    rule: Rule  # for a part: no approval, a green pipeline, the feature checks as well
    gated: Rule  # for a part that touches a gate path: the repository's own rule
    gate_paths: tuple[str, ...]
    merge_role: str  # GitLab: an account the forge itself keeps out of the default branch


def _touches_gate(paths: list[str] | None, gate_paths: tuple[str, ...]) -> bool:
    """Whether a change set touches a gate path. ``None`` (the paths could not be
    read in full) counts as touching one."""
    if paths is None:
        return True
    clean = [p[2:] if p.startswith("./") else p for p in paths]
    return any(p.casefold() == g.casefold() or (g.endswith("/") and p.casefold().startswith(g.casefold()))
               for p in clean for g in gate_paths)


def _paths_of(rows: Any, old: str, new: str) -> list[str] | None:
    if not isinstance(rows, list) or len(rows) >= 100:
        return None
    out: list[str] = []
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get(new), str):
            return None
        out += [p for p in (row.get(old), row[new]) if isinstance(p, str)]
    return out


def _gitlab_paths(pid: str, iid: int, versions: list, sha: str, host: str, reader: str,
                  binding: str | None) -> list[str] | None:
    """The paths the merge request changes AT *sha* (the head that is merged), read
    from the version of the merge request with that head; ``None`` when unknown."""
    version = next((v.get("id") for v in versions if isinstance(v, dict) and v.get("head_commit_sha") == sha), None)
    if not isinstance(version, int):
        return None
    try:
        got = _api(f"projects/{pid}/merge_requests/{iid}/versions/{version}", host, role=reader, binding=binding)
    except Exception:  # noqa: BLE001 - unreadable: judged as a gate change
        return None
    if not isinstance(got, dict) or got.get("head_commit_sha") != sha:
        return None
    return _paths_of(got.get("diffs"), "old_path", "new_path")


def _github_paths(project: str, base: str, sha: str, reader: str, binding: str | None) -> list[str] | None:
    """The paths *sha* changes against *base*; ``None`` when they cannot be read in full."""
    try:
        rows = _gh(f"repos/{project}/compare/{quote(base, safe='')}...{sha}?per_page=100",
                   ".files[] | {filename, previous_filename}", role=reader, binding=binding)
    except Exception:  # noqa: BLE001
        return None
    return _paths_of(rows, "previous_filename", "filename")


def _branch_gate(ctx: Any, branch: str, gate_paths: tuple[str, ...], reader: str) -> bool:
    """Whether the feature branch itself, against the default branch, changes a
    gate path (a crew can push to an unprotected branch directly, so a part's own
    diff would not show it). Unknown counts as yes."""
    try:
        if ctx.forge_kind == "gitlab":
            owner, _, repo = ctx.project.rpartition("/")
            got = _api(f"projects/{gitlab_client.project_path(owner, repo)}/repository/compare?from="
                       f"{quote(ctx.default_branch, safe='')}&to={quote(branch, safe='')}&straight=false",
                       ctx.host, role=reader, binding=ctx.binding)
            if not isinstance(got, dict) or got.get("compare_timeout") or got.get("compare_same_ref"):
                return True
            paths = _paths_of(got.get("diffs"), "old_path", "new_path")
        else:
            paths = _github_paths(ctx.project, ctx.default_branch, branch, reader, ctx.binding)
    except Exception:  # noqa: BLE001
        return True
    return _touches_gate(paths, gate_paths)


def _contains(ctx: Any, branch: str, text: str, reader: str) -> bool:
    """Whether *branch* on the forge still contains the commit the hand-over note
    *text* names: a branch made again under the same name from other history is
    not the one the person handed over (one made again from that commit, or
    from a commit that contains it, still counts).

    Only full commit ids are used. The branch's head is read by the forge's
    branch call (a tag of the same name cannot stand in for it), and the forge
    is then asked what the two commits have in common, by their full ids: it
    must be the note's commit. No call names a shortened id or a bare branch
    name. A note without exactly one full id, and a forge that cannot say,
    count as no. Raises nothing."""
    from . import ee_design, ee_steps

    found = _NOTE_COMMIT.findall(text.replace("\r\n", "\n"))
    if len(found) != 1:
        return False
    try:
        with identity.acting_as(reader, ctx.binding):
            head = ee_design._branch_head({"forge_kind": ctx.forge_kind, "host": ctx.host, "project": ctx.project}, branch)
        if not isinstance(head, str) or not ee_steps.SHA_RE.match(head):
            return False
        if head == found[0]:
            return True
        if ctx.forge_kind == "gitlab":
            owner, _, repo = ctx.project.rpartition("/")
            got = _api(f"projects/{gitlab_client.project_path(owner, repo)}/repository/merge_base?refs[]={found[0]}"
                       f"&refs[]={head}", ctx.host, role=reader, binding=ctx.binding)
            base = got.get("id") if isinstance(got, dict) else None
        else:
            rows = _gh(f"repos/{ctx.project}/compare/{found[0]}...{head}?per_page=1",
                       "{base: .merge_base_commit.sha}", role=reader, binding=ctx.binding)
            base = rows[0].get("base") if rows and isinstance(rows[0], dict) else None
    except Exception:  # noqa: BLE001
        return False
    # The commit both have in common is the note's commit itself: the branch grew from it.
    return isinstance(base, str) and base == found[0]


#: The notes of one issue with who last edited each. GitLab's REST notes have no
#: such field, and a note's ``updated_at`` also moves on a reaction, on a reply
#: in its thread and when a thread is resolved (seen live, 19.5), so "created
#: equals updated" would drop a hand-over note somebody put a thumbs-up on.
#: ``lastEditedBy`` is null until the text is edited, by its author or anyone.
#: Seen live (19.5): after the editing account is deleted (a group token's bot,
#: gone with its group) it is the Ghost user, not null; an editor from a private
#: group the reader is not in is shown too. Only a Maintainer or an Owner can
#: edit another person's note. Not tried: an editor an administrator hid.
_GITLAB_NOTES_QUERY = (
    "query($path:ID!,$iid:String!,$after:String){project(fullPath:$path){issue(iid:$iid){"
    "notes(first:100,after:$after){pageInfo{hasNextPage endCursor} "
    "nodes{system body author{username} lastEditedBy{username}}}}}}")
_GITLAB_NOTE_PAGES = 20


def _gitlab_issue_notes(host: str, project: str, number: int, reader: str, binding: str | None) -> list[tuple[str, str, bool]]:
    """``(author login, text, edited)`` of every note on the issue, system notes
    left out. Raises when any page cannot be read as expected: an unreadable
    note must not count as "not edited"."""
    out: list[tuple[str, str, bool]] = []
    after = None
    for _page in range(_GITLAB_NOTE_PAGES):
        got = _api("graphql", host, method="POST", role=reader, binding=binding,
                   body={"query": _GITLAB_NOTES_QUERY, "variables": {"path": project, "iid": str(int(number)), "after": after}})
        notes = None
        if isinstance(got, dict) and not got.get("errors"):
            notes = (((got.get("data") or {}).get("project") or {}).get("issue") or {}).get("notes")
        nodes, page = (notes.get("nodes"), notes.get("pageInfo")) if isinstance(notes, dict) else (None, None)
        if not isinstance(nodes, list) or not isinstance(page, dict) or not all(isinstance(n, dict) for n in nodes):
            raise ValueError("the issue's notes cannot be read")
        # A note without the field (an answer of another shape) counts as edited.
        out += [(str((n.get("author") or {}).get("username") or ""), str(n.get("body") or ""),
                 "lastEditedBy" not in n or n["lastEditedBy"] is not None)
                for n in nodes if n.get("system") is not True]
        if page.get("hasNextPage") is not True:
            return out
        after = page.get("endCursor")
        if not isinstance(after, str) or not after:
            raise ValueError("the issue's notes cannot be read")
    raise ValueError("the issue has more notes than are read")


#: The comments of one issue with GitHub's own record of an edit. The REST
#: comment has two times only, in whole seconds: an account with Issues: write
#: (every crew's App) can rewrite anybody's comment, and a rewrite in the second
#: the comment was made left the two times equal. GitHub's schema has four fields
#: for an edit (IssueComment): ``lastEditedAt`` and ``editor`` (null until an
#: edit), ``includesCreatedEdit`` (false until an edit) and ``userContentEdits``
#: (no entries until an edit). A comment counts as unedited only when all four
#: say so. Seen on public comments: an edited one has all four set; one edited by
#: an account that no longer exists keeps ``lastEditedAt`` with ``editor`` null.
#: Not verified live: what an edit by an App leaves in these fields, and the
#: read with an App's installation token (the read account's kind).
#: The author counts only when GitHub says it is a ``User``: GraphQL gives a
#: bot's login without the ``[bot]`` the REST answer has, so an App whose name
#: is a person's login would otherwise read as that person.
_GITHUB_COMMENTS_QUERY = (
    "query($owner:String!,$repo:String!,$number:Int!,$after:String){repository(owner:$owner,name:$repo){"
    "issue(number:$number){comments(first:100,after:$after){pageInfo{hasNextPage endCursor} "
    "nodes{body lastEditedAt includesCreatedEdit author{__typename login} editor{login} "
    "userContentEdits(first:1){totalCount}}}}}}")
_GITHUB_COMMENT_PAGES = 20


def _gh_graphql(query: str, variables: dict[str, Any], *, role: str, binding: str | None) -> Any:
    """One GraphQL read through ``gh`` as *role*: the whole JSON answer, ``errors``
    included (the caller judges them). A text variable goes as ``-f``, a number as
    ``-F``; a variable that is ``None`` is left out (GraphQL reads it as null).
    Raises when ``gh`` fails or answers something that is not JSON."""
    from . import github_client_cli as cli

    argv = ["gh", "api", "graphql", "-f", f"query={query}"]
    for name, value in variables.items():
        if value is None:
            continue
        argv += ["-F" if isinstance(value, int) and not isinstance(value, bool) else "-f", f"{name}={value}"]
    with identity.acting_as(role, binding):
        proc = cli._gh_run(argv, timeout=cli.GH_TIMEOUT_SEC)
    if proc.returncode != 0:  # gh exits non-zero for an HTTP error and for an answer with errors
        raise ValueError("the GraphQL read failed")
    return json.loads(proc.stdout or "null")


def _unedited(node: dict) -> bool:
    """Whether every edit field of a GitHub comment says "never edited". A field
    that is missing or of another type than GitHub's schema gives says nothing,
    and then the comment counts as edited."""
    edits = node.get("userContentEdits")
    return ("lastEditedAt" in node and node["lastEditedAt"] is None
            and "editor" in node and node["editor"] is None
            and node.get("includesCreatedEdit") is False
            and isinstance(edits, dict) and type(edits.get("totalCount")) is int and edits["totalCount"] == 0)


def _github_issue_comments(project: str, number: int, reader: str, binding: str | None) -> list[tuple[str, str, bool]]:
    """``(author login, text, edited)`` of every comment on the issue; author,
    text and the edit fields come from the same node of the same answer. Raises
    when any page is not what was asked for: an answer with ``errors`` (also
    next to data), a missing part, or more pages than are read."""
    owner, _, repo = project.partition("/")
    out: list[tuple[str, str, bool]] = []
    after = None
    for _page in range(_GITHUB_COMMENT_PAGES):
        got = _gh_graphql(_GITHUB_COMMENTS_QUERY, {"owner": owner, "repo": repo, "number": int(number), "after": after},
                          role=reader, binding=binding)
        comments = None
        if isinstance(got, dict) and not got.get("errors"):
            comments = (((got.get("data") or {}).get("repository") or {}).get("issue") or {}).get("comments")
        nodes, page = (comments.get("nodes"), comments.get("pageInfo")) if isinstance(comments, dict) else (None, None)
        if not isinstance(nodes, list) or not isinstance(page, dict) or not all(isinstance(n, dict) for n in nodes):
            raise ValueError("the issue's comments cannot be read")
        for n in nodes:
            author = n.get("author")
            if not isinstance(n.get("body"), str) or not (author is None or isinstance(author, dict)):
                raise ValueError("the issue's comments cannot be read")
            # A Bot, a Mannequin, an organization or an author GitHub no longer has: nobody named.
            person = isinstance(author, dict) and author.get("__typename") == "User" and isinstance(author.get("login"), str)
            out.append((author["login"] if person else "", n["body"], not _unedited(n)))
        if page.get("hasNextPage") is not True:
            return out
        after = page.get("endCursor")
        if not isinstance(after, str) or not after:
            raise ValueError("the issue's comments cannot be read")
    raise ValueError("the issue has more comments than are read")


def _issue_comments(forge_kind: str, host: str, project: str, number: int, reader: str,
                    binding: str | None) -> list[tuple[str, str, bool]]:
    """``(author login, text, edited)`` of every comment on issue *number* (no
    system notes). A forge keeps the first author on a comment somebody else
    edited, so an edited comment is told apart. Raises when unreadable."""
    if forge_kind == "gitlab":
        return _gitlab_issue_notes(host, project, number, reader, binding)
    return _github_issue_comments(project, number, reader, binding)


def _issue_open(forge_kind: str, host: str, project: str, number: int, reader: str, binding: str | None) -> bool:
    if forge_kind == "gitlab":
        owner, _, repo = project.rpartition("/")
        got = _api(f"projects/{gitlab_client.project_path(owner, repo)}/issues/{int(number)}", host, role=reader,
                   binding=binding)
        return isinstance(got, dict) and got.get("state") == "opened"
    found = _gh(f"repos/{project}/issues/{int(number)}", "{state, pr: (.pull_request != null)}", role=reader, binding=binding)
    return len(found) == 1 and found[0].get("state") == "open" and found[0].get("pr") is False


def _part_merger(ctx: Any) -> tuple[str | None, str]:
    """``(role, why not)``: the account that merges parts on this forge.

    A crew can change the target of its merge request between the merger's read
    and its merge call, and a forge's merge call names no target. So a part is
    never merged by an account that could merge into the default branch:

    * GitLab: the automation account, and only when the forge itself keeps it out
      of the default branch (the branch is protected, merging is for Maintainers
      or above, nobody is named individually, and automation is below Maintainer
      on the project). A merge request retargeted to the default branch is then
      refused by GitLab.
    * GitHub: the merger, through the call that names the branch to merge into
      (``POST /merges``), so a changed target changes nothing."""
    if ctx.forge_kind != "gitlab":
        return identity.MERGER, ""
    if not identity.credential_for(ctx.host, identity.AUTOMATION, ctx.binding):
        return None, "steps are merged by the automation account, and this repository has none"
    from . import ee_design

    owner, _, repo = ctx.project.rpartition("/")
    pid = gitlab_client.project_path(owner, repo)
    rows = _api(f"projects/{pid}/protected_branches?per_page=100", ctx.host, role=identity.AUTOMATION, binding=ctx.binding)
    covering = [r for r in rows if isinstance(r, dict) and isinstance(r.get("name"), str)
                and ee_design.covers(r["name"], ctx.default_branch)] if isinstance(rows, list) and len(rows) < 100 else []
    if not covering:
        return None, f"{ctx.default_branch} is not protected (or its protection cannot be read)"
    for row in covering:
        levels = row.get("merge_access_levels")
        if not isinstance(levels, list) or not levels:
            return None, f"who may merge into {ctx.default_branch} cannot be read"
        for level in levels:
            access = level.get("access_level") if isinstance(level, dict) else None
            if not isinstance(access, int) or isinstance(access, bool) or 0 < access < 40 or any(
                    level.get(k) is not None for k in ("user_id", "group_id", "deploy_key_id")):
                return None, (f"{ctx.default_branch} may be merged into by accounts below Maintainer or named one by "
                              "one; restrict merging there to Maintainers")
    project = _api(f"projects/{pid}", ctx.host, role=identity.AUTOMATION, binding=ctx.binding)
    perms = project.get("permissions") if isinstance(project, dict) else None
    found = [(perms.get(k) or {}).get("access_level") for k in ("project_access", "group_access")] \
        if isinstance(perms, dict) else []
    known = [x for x in found if isinstance(x, int) and not isinstance(x, bool)]
    if not known or max(known) >= 40:
        return None, "the automation account is a Maintainer here (or its level cannot be read); make it a Developer"
    return identity.AUTOMATION, ""


def feature_targets(ctx: Any, rule: Rule, own: set[str], reader: str) -> tuple[list[Feature], list[str]]:
    """The feature branches this run may merge parts into without an approval,
    and why the others are left alone.

    A design record on disk only says where to look: it is a file an agent can
    write, and alone it changes nothing. A branch counts when ALL of these hold,
    each read from the forge now:

    * its name is ``feature/<slug>`` and it is not the default branch;
    * no branch protection covers it, and the forge could say so;
    * the designed issue is open and carries a hand-over note
      (``ee_design.note_branch``) that names this branch, was written by a person
      named for the binding (``humans``) who is none of the app's own accounts,
      and was not edited since;
    * the branch still contains the commit that note names (:func:`_contains`).
    """
    from . import ee_design

    people = {h.casefold() for h in binding_humans(ctx.binding)}
    mine = {o.casefold() for o in own}
    facts = {"forge_kind": ctx.forge_kind, "host": ctx.host, "project": ctx.project}
    rules_file = str(ctx.spec.get("rules_file") or "")
    gate_paths = (*GATE_PATHS, rules_file) if rules_file else GATE_PATHS
    out: list[Feature] = []
    notes: list[str] = []
    records = ee_design.handed_over(ctx.binding)
    if not records:
        return out, notes
    try:
        role, why = _part_merger(ctx)
    except Exception as exc:  # noqa: BLE001 - the forge could not say: no part is merged
        role, why = None, f"the protection of {ctx.default_branch} cannot be read ({type(exc).__name__})"
    if role is None:
        return out, [f"steps of handed-over designs are not merged: {why}"]
    for number, branch in records:
        if len(out) >= MAX_FEATURES:
            notes.append(f"more than {MAX_FEATURES} handed-over designs; the rest wait for the next run")
            break
        if not ee_design.BRANCH_RE.match(branch) or branch == ctx.default_branch:
            notes.append(f"design #{number}: {branch[:60]!r} is not a feature branch; nothing merged there")
            continue
        try:
            with identity.acting_as(reader, ctx.binding):
                protected = any(ee_design.covers(p, branch) for p in ee_design._protections(facts, branch))
            comments = _issue_comments(ctx.forge_kind, ctx.host, ctx.project, number, reader, ctx.binding)
            vouching = [text for login, text, edited in comments
                        if not edited and login.casefold() in people and login.casefold() not in mine
                        and ee_design.note_branch(text) == branch]
            is_open = bool(vouching) and _issue_open(ctx.forge_kind, ctx.host, ctx.project, number, reader, ctx.binding)
        except Exception as exc:  # noqa: BLE001 - the forge could not say: nothing merged there
            notes.append(f"design #{number}: {branch} not looked at ({type(exc).__name__})")
            continue
        if protected:
            notes.append(f"design #{number}: {branch} is protected; its merge requests wait for an approval")
            continue
        if not vouching:
            notes.append(f"design #{number}: no hand-over note by a named person for {branch} on the issue; "
                         "nothing merged there without an approval")
            continue
        if not is_open:
            notes.append(f"design #{number}: the issue is closed; nothing more is merged into {branch} without an approval")
            continue
        vouching = [text for text in vouching if _contains(ctx, branch, text, reader)]
        if not vouching:
            notes.append(f"design #{number}: {branch} does not contain the commit that was handed over (or the "
                         "note names no full commit id, or that cannot be read); nothing merged there without an "
                         "approval")
            continue
        free = replace(rule, approvals=0, pipeline="success",
                       checks=tuple(dict.fromkeys((*rule.checks, *rule.feature_checks))))
        if _branch_gate(ctx, branch, gate_paths, reader):
            # The branch itself already differs from the default branch in what is checked or
            # merged (or that cannot be read): every part there needs a person.
            notes.append(f"design #{number}: {branch} changes a gate path against {ctx.default_branch}; "
                         "its steps wait for an approval")
            free = rule
        out.append(Feature(branch=branch, parent=number, gated=rule, gate_paths=gate_paths, rule=free, merge_role=role,
                           parts=frozenset(int(n) for text in vouching for n in _NOTE_STEP.findall(text))))
    return out, notes


def _close_parts(forge_kind: str, host: str, project: str, binding: str | None, feature: Feature, mr: dict,
                 reader: str, name: str) -> tuple[list[int], list[str]]:
    """Close the part issues a merged merge request names (``Fixes #N``); a forge
    closes them itself only on a merge into the default branch. ``(the parts it
    named, notes)``. Only an issue the person's hand-over note lists as a step is
    a part; whatever else the merge request names is left alone."""
    notes: list[str] = []
    text = f"{mr.get('title') or ''}\n{mr.get('description') or ''}"
    named = sorted({int(m) for m in _PART_REF.findall(text)} & feature.parts)
    for n in named:
        try:
            if forge_kind == "gitlab":
                owner, _, repo = project.rpartition("/")
                _api(f"projects/{gitlab_client.project_path(owner, repo)}/issues/{n}", host, method="PUT",
                     body={"state_event": "close"}, role=feature.merge_role, binding=binding)
            else:
                from . import github_client as gh

                with identity.acting_as(feature.merge_role, binding):
                    gh._run_gh_write("PATCH", f"repos/{project}/issues/{n}", {"state": "closed"})
        except Exception as exc:  # noqa: BLE001 - the merge stands; the issue stays open
            notes.append(f"{name}: step #{n} not closed ({type(exc).__name__})")
    return named, notes


def _note_parts(binding: str | None, feature: Feature, pull: int, parts: list[int]) -> None:
    """Keep which steps a merged part closed, for the issue page (the run log
    forgets after its last runs). Never fails a run."""
    try:
        from . import ee_design

        if binding:
            ee_design.note_merged(binding, feature.parent, pull, parts)
    except Exception:  # noqa: BLE001
        logger.warning("issue-radar merger: could not keep the merged steps of #%s", feature.parent, exc_info=True)


def _feature_action(project: str, name: str, target: str, feature: Feature, free: bool, who: str, parts: list[int]) -> str:
    """The run log's line for a merged part. The needs-you list and the design's
    part states are read from it."""
    how = "green checks, no approval" if free else f"approved by {who}"
    closes = f"; closes {', '.join(f'#{n}' for n in parts)}" if parts else ""
    return f"merged {project}{name} (into {target}, a step of #{feature.parent}; {how}{closes})"


# ------------------------------------------------------------ the step


def run_builtin(ctx: Any) -> dict[str, Any]:
    """The ``builtin`` merger step (``ee_steps.register_builtin``). *ctx* is an
    ``ee_steps.StepContext``; the runner already runs this under
    ``acting_as(merger, binding)`` at the verified default-branch head."""
    from . import ee_needs_you  # imports this module

    # #708: the runner kept what its checkout holds of the factory just before this call.
    if factory_in(ee_needs_you.factory_files(ctx.binding)):
        return {"outcome": "refused", "error": "factory_waits", "summary": FACTORY_WAITS}
    try:
        rule = load_rule(ctx.worktree, str(ctx.spec.get("rules_file") or ""), ctx.forge_kind)
    except RulesMissing as exc:
        return {"outcome": "refused", "error": "rules_missing", "summary": f"nothing merged: {exc}"}
    # The merge runs under a merger account of its own: not the owner's login, and
    # not automation's (a row may name automation's own reference; #568: nothing falls
    # back to it any more). A CredentialError refuses the run.
    merger_ref = identity.credential_for(ctx.host, identity.MERGER, ctx.binding)
    if not merger_ref or merger_ref == identity.credential_for(ctx.host, identity.AUTOMATION, ctx.binding):
        raise ee_creds.CredentialError("credential_not_found",
                                       f"merger has no account of its own on {ctx.host}; nothing merged")
    in_file = bool(rule.approvers)
    rule = with_people(rule, ctx.binding)
    # Kept in the run record: the list in force, for GET /repos/state ("Who approves").
    people = list(rule.approvers)
    if not rule.approvers:
        why = NOBODY_NAMED if humans_named(ctx.binding) == () else NOT_AMONG_HUMANS if in_file else NO_APPROVERS
        return {"outcome": "refused", "error": "no_approvers", "approvers": people, "summary": why}
    login_notes: list[str] = []
    own = _own_logins(ctx.host, ctx.forge_kind, login_notes)
    if own is None:
        return {"outcome": "refused", "error": "own_logins_unreadable", "approvers": people,
                "summary": "nothing merged: the login of one of the app's accounts cannot be read"}
    reader = _reader(ctx.host, ctx.binding)
    report: dict[str, Any] = {"version": 1, "default_branch": ctx.default_branch, "waiting": [], "merged": []}
    # #710: what each merge request came to, for the Activity log; a reason that holds is written once.
    seen: Seen = set()
    whole = True
    if ctx.forge_kind == "gitlab":
        actions, notes = _sweep_gitlab(ctx.host, ctx.project, ctx.binding, rule, own,
                                       target=ctx.default_branch, reader=reader, report=report, seen=seen)
    else:
        actions, notes = _sweep_github(ctx.project, ctx.binding, rule, own, target=ctx.default_branch,
                                       reader=reader, report=report, seen=seen)
    if SWITCHED_OFF in notes:
        whole = False  # stopped before the end of its list: what it did not look at still holds
    # A design whose last merge request was just merged: kept for the issue page.
    try:
        from . import ee_design
        from .ee_repo_state import _MERGED

        done = {int(m.group(1)[1:]) for m in map(_MERGED.match, actions) if m}
        ee_design.note_final_merged(ctx.binding, done)
    except Exception:  # noqa: BLE001 - a view's bookkeeping never fails a run
        logger.warning("issue-radar merger: could not keep which designs were merged", exc_info=True)
    # The branches of handed-over designs: parts merge there on green checks, with no approval. A
    # branch counts only when the forge itself shows the hand-over (feature_targets).
    try:
        features, feature_notes = feature_targets(ctx, rule, own, reader)
        notes += feature_notes
        for feature in features:
            sweep = _sweep_gitlab if ctx.forge_kind == "gitlab" else _sweep_github
            args = (ctx.host, ctx.project) if ctx.forge_kind == "gitlab" else (ctx.project,)
            more, more_notes = sweep(*args, ctx.binding, feature.rule, own, target=feature.branch, reader=reader,
                                     feature=feature, report=report, seen=seen)
            actions += more
            notes += more_notes
            if SWITCHED_OFF in more_notes:
                whole = False
                break
    except Exception as exc:  # noqa: BLE001 - what the default branch's sweep merged is still recorded
        logger.warning("issue-radar merger: the steps of handed-over designs were not looked at", exc_info=True)
        notes.append(f"steps of handed-over designs not looked at ({type(exc).__name__})")
        whole = False
    # The week's numbers of the Overview (#101): the newly merged merge requests read once.
    try:
        from . import ee_needs_you, ee_numbers_week, store

        owner, _, repo = ctx.project.rpartition("/")
        root = store.provider_root(root=None, provider=ctx.forge_kind, host=ctx.host)
        dashboard = {int(k) for k in ee_needs_you._approved(owner, repo, root) if k.isdigit()}
        ee_numbers_week.tick(ctx, reader, binding_humans(ctx.binding), dashboard)
    except Exception:  # noqa: BLE001 - a view's numbers never fail a run
        logger.warning("issue-radar merger: the week's numbers were not read", exc_info=True)
    for a in actions:
        logger.warning("issue-radar merger: %s", a)
    summary = "; ".join([*actions, *notes, *login_notes]) or "no open merge requests"
    from . import ee_activity

    if whole:
        # A merge request this run did not see again (closed, merged by hand, its reason gone): ended.
        ee_activity.clear_others("merger", ctx.binding, seen)
    ee_activity.ran("merger", True, f"{len(actions)} merged, {len(seen)} waiting")
    return {"outcome": "ok", "summary": summary, "actions": actions, "approvers": people, "report": report}


# --------------------------------------------------------- the old sweep


def _sweep_repo(entry: dict) -> list[str]:
    host, binding = entry["host"], entry.get("binding")
    own = _own_logins(host)
    if own is None:
        return []
    project = f"{entry['owner']}/{entry['repo']}"
    reader = _reader(host, binding)
    # Only into the default branch, as the builtin step: an approved MR into a
    # release branch is not the old sweep's to merge.
    pid = gitlab_client.project_path(entry["owner"], entry["repo"])
    info = _api(f"projects/{pid}", host, role=reader, binding=binding)
    target = str((info if isinstance(info, dict) else {}).get("default_branch") or "")
    if not target:
        raise ValueError(f"{project}: no default branch")
    if binding:
        try:  # for GET /needs-you, which calls no forge to ask; never stops a sweep
            from . import ee_needs_you  # imports this module

            ee_needs_you.remember_default_branch(binding, target)
        except Exception:  # noqa: BLE001
            logger.warning("merger: could not keep the default branch of %s", project, exc_info=True)
    actions, _ = _sweep_gitlab(host, project, binding, with_people(LEGACY_RULE, binding), own, target=target,
                               reader=reader)
    return actions

def _after_merge(entry: dict, mr: dict) -> None:
    host, owner, repo = entry["host"], entry["owner"], entry["repo"]
    binding = redmine_tracker.binding_for(host, owner, repo)
    if binding is None:
        return
    text = f"{mr.get('title') or ''}\n{mr.get('description') or ''}"
    for num in {int(n) for n in _REF.findall(text)}:
        with identity.acting_as(identity.AUTOMATION):
            issue = redmine_tracker.get_issue_detail(binding, owner, repo, num)
            # `Redmine #n` is text the crew wrote: act only on an issue of this
            # binding's project that this repository is part of.
            if not redmine_tracker.issue_in_repo(binding, issue, f"{owner}/{repo}"):
                logger.warning("merger: %s/%s!%s names Redmine #%s, which is not an issue of this repository; "
                               "left alone", owner, repo, mr.get("iid"), num)
                continue
            spans = issue.get("repos") or [f"{owner}/{repo}"]
            # T15b: read from the forge, not kept in memory, so a restart, or the other
            # gateway merging one part (T22), between two merges still closes it.
            since = str(issue.get("created_at") or "")
            landed = {f"{owner}/{repo}"} | {r for r in spans
                                            if r != f"{owner}/{repo}" and _has_merged_ref(host, r, num, since)}
        missing = [r for r in spans if r not in landed]
        # Written as the merger (its own tracker key, ``tracker.roles.merger``), so
        # Redmine records who closed the issue; a binding without one falls back to
        # automation in ``redmine_tracker._key``. Until T15 these ran as automation.
        with identity.acting_as(identity.MERGER):
            if missing:
                redmine_tracker.add_issue_comment(
                    binding,
                    owner,
                    repo,
                    num,
                    f"Merged {owner}/{repo}!{mr.get('iid')}. Still open in: {', '.join(missing)}.",
                )
            else:
                redmine_tracker.add_issue_comment(
                    binding,
                    owner,
                    repo,
                    num,
                    f"All parts merged ({', '.join(sorted(landed))}). Closing.",
                )
                redmine_tracker.set_issue_state(binding, owner, repo, num, "closed")


def _has_merged_ref(host: str, project: str, num: int, since: str) -> bool:
    """Whether *project* on *host* has an MR merged into its default branch that
    names ``Redmine #num`` (title or description) and that the forge's record backs.
    A crew bot (Developer) can edit a merged MR, so the row counts only when ALL hold
    (T15b security and general reviews):

    * ``merged_by`` is that binding's merger login;
    * ``merged_at`` is after *since*, the Redmine issue's creation;
    * the merge (or squash, or fast-forwarded head) commit is on the default branch;
    * no "changed title" / "changed the description" / "changed target branch"
      system note is dated after ``merged_at`` (crews cannot delete system notes).

    Read as that project's binding's reader. A project no binding of this gateway
    covers, an unknown *since*, or any failed read is not merged: the issue then
    stays open and the next merge looks again."""
    owner, _, repo = project.rpartition("/")
    if not owner:
        return False
    bid = _binding_of(host, project)
    if bid is None:
        return False
    after = _stamp(since)
    if after is None:
        return False
    pid = gitlab_client.project_path(owner, repo)
    try:
        merger = _login(host, identity.MERGER, bid, "gitlab").casefold()
        if not merger:
            return False
        reader = _reader(host, bid)
        info = _api(f"projects/{pid}", host, role=reader, binding=bid)
        target = str((info if isinstance(info, dict) else {}).get("default_branch") or "")
        if not target:
            return False
        rows = _api(f"projects/{pid}/merge_requests?state=merged&target_branch={quote(target, safe='')}"
                    f"&search={quote(f'Redmine #{num}', safe='')}&in=title,description&per_page=100",
                    host, role=reader, binding=bid, paginate=True)
    except Exception:  # noqa: BLE001 - not known to be merged
        logger.warning("merger: merged MRs of %s not readable; Redmine #%s stays open", project, num, exc_info=True)
        return False
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        text = f"{row.get('title') or ''}\n{row.get('description') or ''}"
        at = _stamp(row.get("merged_at"))
        by = str((row.get("merged_by") or {}).get("username") or "").casefold()
        if num in {int(n) for n in _REF.findall(text)} and at is not None and at > after and by == merger \
                and _text_unchanged_since(host, pid, row.get("iid"), at, reader, bid) \
                and _commit_on_branch(host, pid, row, target, reader, bid):
            return True
    return False


def _commit_on_branch(host: str, pid: str, row: dict, branch: str, reader: str, bid: str) -> bool:
    """Whether the MR's merge (or squash, or fast-forwarded head) commit is on
    *branch*, the default branch: the forge's record of where the merge landed,
    whatever the MR's ``target_branch`` says now. A failed read is "not on it"."""
    sha = next((str(row.get(k)) for k in ("merge_commit_sha", "squash_commit_sha", "sha") if row.get(k)), "")
    if not re.fullmatch(r"[0-9a-f]{7,64}", sha):
        return False
    try:
        refs = _api(f"projects/{pid}/repository/commits/{sha}/refs?type=branch&per_page=100",
                    host, role=reader, binding=bid, paginate=True)
    except Exception:  # noqa: BLE001 - not known to be on the branch
        logger.warning("merger: branches of %s@%s not readable; its part does not count", pid, sha[:12], exc_info=True)
        return False
    return isinstance(refs, list) and any(isinstance(r, dict) and r.get("name") == branch for r in refs)


#: GitLab's system notes for an edit of an MR's text or its target branch.
_TEXT_EDIT = re.compile(r"^changed (the description|title|target branch)\b", re.IGNORECASE)


def _note_text(body: object) -> str:
    """A system note's text without markup: GitLab 18 writes the title note as HTML
    (``<p>changed title from <code class="idiff">…``), GitLab 17 as Markdown."""
    return html.unescape(re.sub(r"<[^>]*>", "", str(body or ""))).strip()


def _text_unchanged_since(host: str, pid: str, iid: object, merged: datetime, reader: str, bid: str) -> bool:
    """Whether MR *iid*'s title, description and target are as they were at *merged*:
    no "changed the description" / "changed title" / "changed target branch" system
    note after it (T15b general
    review, M1: a Developer may edit a merged MR to name an issue). Crews cannot
    delete system notes. A failed read is "changed" (fail closed)."""
    try:
        notes = _api(f"projects/{pid}/merge_requests/{int(str(iid))}/notes?sort=asc&per_page=100",
                     host, role=reader, binding=bid, paginate=True)
    except Exception:  # noqa: BLE001 - not known to be unchanged
        logger.warning("merger: notes of %s!%s not readable; its part does not count", pid, iid, exc_info=True)
        return False
    for note in notes if isinstance(notes, list) else []:
        if not isinstance(note, dict) or not note.get("system"):
            continue
        at = _stamp(note.get("created_at"))
        if _TEXT_EDIT.match(_note_text(note.get("body"))) and (at is None or at > merged):
            return False
    return True


def _stamp(value: object) -> datetime | None:
    """An ISO time (``Z`` or an offset) as an aware datetime; ``None`` when unreadable."""
    try:
        t = datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else None


def _binding_of(host: str, project: str) -> str | None:
    roles = ee_creds.load_roles()
    for bid, b in (roles.get("bindings") or {}).items():
        forge = (roles.get("forges") or {}).get(b.get("forge")) or {}
        if forge.get("host") == host and str(b.get("project") or "").casefold() == project.casefold():
            return bid
    return None


_warned: dict[tuple[str, str, str], str] = {}


def _repo_id(entry: dict) -> tuple[str, str, str]:
    return (str(entry.get("host") or ""), str(entry.get("owner") or ""), str(entry.get("repo") or ""))


def _warn_once(entry: dict, why: str) -> None:
    """Log why the old sweep skips a repository once, not on every sweep."""
    key = _repo_id(entry)
    if _warned.get(key) != why:
        _warned[key] = why
        logger.warning("merger: %s/%s skipped: %s", entry.get("owner"), entry.get("repo"), why)


def factory_in(files: dict[str, str] | None) -> bool:
    """#708: whether ``ee_needs_you.factory_files`` says the factory is in the repository: its
    ``factory.yml`` and its merger file both on the default branch and usable, as the plan of
    the factory's merger (``ee_use_factory``) asks."""
    return bool(files) and files.get("config") == "ok" and files.get("merger") == "ok"


def factory_waits(binding: str) -> str | None:
    """#708: why the old sweep must not merge *binding* now, or ``None``. It reads the default
    branch at most every ``ee_steps.FACTS_READ_SECS`` (``ee_steps.read_default_branch_facts``,
    as the merger). A read that fails holds the sweep: a kept reading from before may predate the
    factory's arrival, so whether the factory is there now is not known and nothing is merged."""
    from . import ee_needs_you, ee_steps

    problem = None
    try:
        ee_steps.read_default_branch_facts(binding, identity.MERGER, busy_wait=0, max_age=ee_steps.FACTS_READ_SECS)
    except (ee_steps.StepError, ee_creds.CredentialError) as exc:
        problem = exc.code
    except Exception:  # noqa: BLE001 - never stops a sweep
        logger.warning("merger: could not read the default branch of %s", binding, exc_info=True)
        problem = "internal"
    files = ee_needs_you.factory_files(binding)
    if problem is not None or files is None:
        return (f"nothing merged: the default branch could not be read ({problem or 'not read yet'}), so whether "
                "the factory is in this repository is not known")
    return FACTORY_WAITS if factory_in(files) else None


def _record_sweep(binding: str, merged: list[str]) -> None:
    """Keep what one old sweep merged in the merger's run log, as a step run is
    kept, so ``GET /repos/state`` can name the last merge without asking the forge.
    Best effort: the merges stand whether or not the line is written."""
    try:
        from . import ee_steps

        now = ee_steps._iso(ee_steps._now())
        ee_steps._append_run({"run_id": ee_steps.new_run_id(), "binding": binding, "step": "merger", "kind": "sweep",
                              "role": identity.MERGER, "trigger": "schedule", "started_at": now, "ended_at": now,
                              "outcome": "ok", "summary": "; ".join(merged), "actions": merged})
    except Exception:  # noqa: BLE001
        logger.warning("merger: could not record the sweep of %s", binding, exc_info=True)


def sweep_once(skip_bindings: set[str] | frozenset[str] = frozenset(),
               runs: Callable[[str | None], bool] = lambda _binding: True) -> list[str]:
    """One sweep of the old merger. *skip_bindings* have a merger step of their
    own (``ee_steps``); a repository for whose binding this gateway does not *run*
    the merger (``ee_steps.may_run``: the merger is off here, T22) is left alone."""
    actions: list[str] = []
    for entry in store.list_connected_repos():
        host = entry.get("host", "")
        if entry.get("provider") != "gitlab" or not host:
            continue
        binding = identity.binding_for(host, f"{entry.get('owner')}/{entry.get('repo')}")
        if binding in skip_bindings or not runs(binding):
            continue
        try:
            # Only where EE roles are set up, and only under a merger account of
            # its own: never the owner's login, and never automation's (which also
            # carries the crews' app-tool writes). The same rule as the builtin step.
            try:
                merger_ref = identity.credential_for(host, identity.MERGER, binding)
            except ee_creds.CredentialError as exc:
                if exc.code != "credential_not_found" or binding is None:
                    raise
                merger_ref = ""  # #568: no merger account here; it never acts as automation
                _warn_once(entry, "the merger has no account of its own")
                continue
            if not merger_ref:
                continue
            if merger_ref == identity.credential_for(host, identity.AUTOMATION, binding):
                _warn_once(entry, "the merger has no account of its own")
                continue
            if binding is not None:
                # #708: the factory's own merger merges a repository the factory is in, never this sweep.
                waits = factory_waits(binding)
                if waits:
                    _warn_once(entry, waits)
                    continue
            if not binding_humans(binding):
                _warn_once(entry, NO_APPROVERS)
                continue
        except ee_creds.CredentialError as exc:
            _warn_once(entry, exc.code)
            continue
        _warned.pop(_repo_id(entry), None)  # said again if it comes back
        try:
            merged = _sweep_repo({**entry, "binding": binding})
            actions += merged
            if merged and binding:
                _record_sweep(binding, merged)
        except Exception:
            logger.warning(
                "merger: sweep of %s/%s failed",
                entry.get("owner"),
                entry.get("repo"),
                exc_info=True,
            )
    for a in actions:
        logger.warning("issue-radar merger: %s", a)
    return actions
