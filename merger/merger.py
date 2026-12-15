"""Factory merger: a deterministic Kiro Crew script cron. No model is called.

Register `merger/factory-merger.py:run` (the one-file build of this module plus
factory/fcore.py and factory/forges.py, made by merger/bundle.py) as a script cron every
60 s, and grant it the vault secret with the merger's forge token. The grant is pinned to
that file's exact content, which is why the merger ships as one file.

Configure also commits the same file to the repository as `.kcfactory/factory-merger.py`. With
Issue Radar EE it runs from there, from a checkout of the default branch, by its command-line
entry (`main`, `--once --forge ... --url ... --project ... --token-env ...`), instead of the cron.

The cron `message` is a JSON object with the forge address only; every rule comes from
factory.yml on the repository's default branch:

  {"forge": "gitlab", "url": "https://gitlab.example", "project": "group/repo",
   "token_env": "FACTORY_MERGER_TOKEN"}

An open MR into the default branch, or into a feature branch matching `designs.branches`,
is merged at its head SHA only when `fcore.check_mr` finds nothing against it: not a draft,
no hold label, every check finished on the head, every check its tier requires succeeded
(an AI review may instead be cleared by a person's `/factory override ai-review <sha> <class>
[model=<model>]: <reason>` comment for that head, or by the crew's own `false-positive`
override when the review's anchors allow it), no other check failed, no open thread, a screenshot when
`evidence.screenshot_when` matches, a person's approval for a gate path, for a tier with
`automerge: false`, and for a feature branch going into the default branch.

For a feature branch target the rules are the default branch's, made stricter (never
looser) by the feature branch's own factory.yml; with `designs.step_checks` set, a step
instead needs only those checks and no person, except for a change to factory.yml or the
designs folder (#96). After a merge into a feature branch the
merger closes the MR's `Fixes #N` issues itself, because the forge closes them only on the
default branch.

Before any merge it reads the default branch's latest result (on GitLab, the latest finished
pipeline that a schedule did not start, unless the newest one is a failed scheduled run). Red: it opens (or updates) one
issue labelled `factory: main red` with the failing jobs (and the scope label with `scope.mode:
own`, so a crew takes the fix), merges nothing into the default branch and says so once on
each waiting MR; green again: it closes the issue and resumes.

After each merge it says so once on the merge request (marker `merged`): the head, the target
and why it was allowed (tier, overrides). It also takes the crew's claim label
`crew: in progress` and its `crew: needs human` off the issues the merge request closes, which
nobody else removes (#6: the merge answered the question).

A branch behind its target is rebased (GitLab) or updated (GitHub), one at a time and only
while no pipeline runs; a branch with conflicts is handed to a person. Each refusal is one
comment per (head SHA, reason).

`scope.mode: own` limits all of this to the factory's own stream (`fcore.in_scope`): a merge
request into the default branch counts only when it carries `scope.label` or closes an issue
that carries it, each added by a person in `humans`; one into a feature branch always counts.
Any other merge request is not merged, rebased, commented on or reported, except one comment
when a `scope.label` on it or its issue was added by someone else (marker `scope-ignored`),
and one comment per head on a merge request the merger (an account in `merger`) already wrote
on that has since left the scope and is not adopted (`note_left_scope`, reason `left-scope`,
#336).
The red-main watch is unchanged.

An issue's tier below the highest counts only when a person in `humans` or the `triager` set it
(`fcore.issue_tier`); from anyone else the issue is the highest tier, and the merger says so once
per issue, tier and account (marker `tier-ignored`).

An **adopted** merge request (`fcore.is_adopted`: in scope only through its own label, so a
person's, not the crew's) goes through, in order: one comment to its author (marker
`adopt`, at most `scope.adopt_per_day` of them per UTC day, none while the default branch is
red or the merge request is a draft or held); a wait of `scope.adopt_wait_hours`, ended early
by any reply of the author; one refresh (rebase or update when behind, else a new pipeline on
the head, marker `adopt-refresh`); then the usual rules, but only on checks that ran after the
adoption comment. The author's latest reply saying "not yet" stops it until a later reply that
does not; removing the label takes it out of scope.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import sys

if __package__ in (None, ""):  # bundle: drop  (run from the package: factory/ is a sibling)
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "factory"))  # bundle: drop

try:
    from kiro_crew.cron_script import Report, Skip
except ImportError:  # run from the command line (`main`), outside Kiro Crew's cron host
    class Skip(Exception):
        pass

    class Report(Exception):
        pass

from fcore import (STALE, WAIT, Blocked, Config, ConfigError, ForgeError, NeedsApproval, Remerge, Rerun, check_mr,  # bundle: drop
                   feature_config, HOLD_LABELS, TIER_IGNORED, is_adopted, parse_config,  # bundle: drop
                   is_crew_author, RED_LABEL, scope_decision, ts, review_job, comment_job,  # bundle: drop
                   _is_merge_run)  # bundle: drop
from forges import make_forge  # bundle: drop

MARK = "<!-- factory-merger"
FILE = "factory.yml"
CLAIM_LABEL = "crew: in progress"   # Issue Radar's claim; the forge leaves it on a closed issue
NEEDS_HUMAN_LABEL = "crew: needs human"   # a crew's question; the merge answered it (#6)
MERGED_TAG = f"{MARK} merged -->"
ADOPT_TAG = f"{MARK} adopt -->"
REFRESH_TAG = f"{MARK} adopt-refresh -->"
NOT_YET = "not yet"
STUCK_HOURS = 2     # after a refresh, this long without a pipeline newer than the adoption: say so


def note_once(forge, mr, reason: str, body: str) -> bool:
    """Post `body` once per (head SHA, reason). True when it was posted now."""
    tag = f"{MARK} sha={mr.head} reason={reason[:40]} -->"
    try:
        if any(tag in c.body for c in forge.comments(mr)):
            return False
        forge.comment(mr, f"{body}\n\n{tag}")
    except ForgeError:
        return True  # report it this tick; the comment is tried again on the next one
    return True


GOAL_TAG = f"{MARK} goal -->"
# A `**Goal:**` line with a sentence on it; the template's own `<...>` placeholder is no goal.
GOAL_LINE = re.compile(r"^[ \t]*\*\*Goal:\*\*[ \t]*[^\s<]", re.M)


def note_goal(forge, mr, cfg: Config) -> bool:
    """Once per merge request: a crew's description without a `**Goal:**` line gets one advisory
    note that names the template (#225, `factory/schema.md`, "How an issue and a merge request
    are written"). It never blocks: nothing in `check_mr` reads it. True when it was posted now."""
    if mr.draft or GOAL_LINE.search(mr.body or ""):
        return False
    try:
        if not is_crew_author(forge, mr, cfg) or any(GOAL_TAG in c.body for c in forge.comments(mr)):
            return False
        where = (".gitlab/merge_request_templates/Default.md" if forge.kind == "gitlab"
                 else ".github/pull_request_template.md")
        forge.comment(mr, "Merger: advisory, this does not block. The description has no `**Goal:**` "
                          f"line: write it by the merge request template (`{where}`), as `factory/schema.md`, "
                          "\"How an issue and a merge request are written\", says. A person who approves "
                          f"reads it first.\n\n{GOAL_TAG}")
    except ForgeError:
        return False  # tried again on the next tick
    return True


def note_ignored(forge, mr, cfg: Config, ignored: list[str]) -> bool:
    """Say once, for each set of labels, that a `scope.label` someone outside `humans` added does not count."""
    tag = f"{MARK} scope-ignored {'; '.join(ignored)} -->"
    try:
        if any(tag in c.body for c in forge.comments(mr)):
            return False
        forge.comment(mr, f"Merger: the label `{cfg.scope_label}` {', '.join(ignored)} was not added by a "
                          "person in `humans`, so the factory does not take this merge request on. To bring "
                          "it in, a person in `humans` removes the label and puts it on again.\n\n" + tag)
    except ForgeError:
        return False  # tried again on the next tick
    return True


LEFT_SCOPE = "out of the factory's scope"


def note_left_scope(forge, mr, cfg: Config) -> bool:
    """#336 (the owner's ruling, way 1): a merge request the merger already wrote on that has left
    the factory's scope (its `Fixes` line changed to one that closes nothing, its `scope.label`
    taken off) is told so once per head. One never in scope (no note of the merger on it, or only
    its `scope-ignored` note) stays without a word, and so does an adopted person's merge request
    (`ADOPT_TAG`): there a person taking the label off is how the adoption stops. Only a note by an
    account in `merger` counts, since anyone who may comment can write the marker; with no
    `merger` account set, nothing does. True when the note was posted now."""
    reason = "left-scope"
    if not cfg.merger:
        return False
    try:
        comments = forge.comments(mr)
        # A scope-ignored note is written on a merge request that never entered the scope, so
        # it is no proof of an earlier in-scope pass.
        wrote = any(c.author in cfg.merger and MARK in c.body and f"{MARK} scope-ignored" not in c.body
                    for c in comments)
        if not wrote or any(ADOPT_TAG in c.body for c in comments):
            return False
        if any(f"{MARK} sha={mr.head} reason={reason} -->" in c.body for c in comments):
            return False
    except ForgeError:
        return False  # tried again on the next tick
    label = cfg.scope_label
    return note_once(forge, mr, reason,
                     f"Merger: not merged at `{mr.head[:8]}`: this merge request closes no issue labelled "
                     f"`{label}` and carries no `{label}` label, so it is {LEFT_SCOPE}; write `Fixes #<n>` "
                     f"in the description, or a person in `humans` adds the `{label}` label.")


TIER_IGNORED_RE = re.compile(r"#(\d+) has (\S+) from `([^`]*)`, " + re.escape(TIER_IGNORED))


FINISHED = ("success", "failed")


def rerun_comments(forge, mr, cfg) -> list[str]:
    """The comment jobs run again because a review job ran after them (#505, on GitHub #544). A
    person who retries a failed review job does not rerun the comment job that already finished
    after the earlier run, so the merge request kept the earlier comment (!518). When the newest
    finished review job of a model finished after its newest comment job, and that comment job
    has finished, it runs once more and posts this run's review. By the finish times: GitLab's
    own retry of an infra failure is a new job with a higher id that the comment job, created
    with the pipeline, still waits for and shows. Without both times, by the job ids. Best
    effort: a read or retry the forge refuses is skipped, and nothing here decides a merge. On
    GitHub a run's finish time is its check run's `completed_at`, and re-running a job there makes
    a new check run with a higher id (and re-runs the jobs that need it): a comment job GitHub
    already ran again after the review is left alone."""
    try:
        checks = forge.checks(mr) or []
    except ForgeError:
        return []
    done = []
    for m in cfg.review_models:
        reviews = [c for c in checks if c.name == review_job(m) and c.status in FINISHED]
        shown = [c for c in checks if c.name == comment_job(m)]
        if not reviews or not shown:
            continue
        last, review = max(shown, key=lambda c: c.id), max(reviews, key=lambda c: c.id)
        if last.status not in FINISHED:
            continue  # it runs now
        shown_at, reviewed_at = ts(last.finished), ts(review.finished)
        if (shown_at >= reviewed_at) if shown_at and reviewed_at else review.id < last.id:
            continue  # it ran after the newest review: it shows that one
        try:
            forge.retry(mr, last)
        except ForgeError:
            continue
        done.append(last.name)
    return done


def note_tier_ignored(forge, mr, note: str) -> bool:
    """Say once, per issue, tier and account, that a tier label set by someone outside `humans`
    and the triager does not count (the issue stays at the highest tier). True when posted now."""
    found = TIER_IGNORED_RE.search(note or "")
    if not found:
        return False
    issue, tier, who = found.groups()
    tag = f"{MARK} tier-ignored #{issue} {tier} {who} -->"
    try:
        if any(tag in c.body for c in forge.comments(mr)):
            return False
        forge.comment(mr, f"Merger: the tier `{tier}` on #{issue} was set by `{who}`, who is neither in "
                          "`humans` nor the `triager` in factory.yml, so it does not count: the issue is "
                          "read as the highest tier. A person in `humans`, or the triager, sets the tier "
                          f"again.\n\n{tag}")
    except ForgeError:
        return False  # tried again on the next tick
    return True


def close_fixed(forge, mr, cfg: Config):
    word = f"{forge.mr_ref}{mr.number}"
    for n in forge.closing_issues(mr):
        if not forge.issue_is_open(n):
            continue
        forge.comment_issue(n, f"Merger: done in `{mr.target}` by {word}. It reaches "
                               f"`{cfg.default_branch}` with the whole feature.\n\n{MARK} closed -->")
        forge.close_issue(n)


def after_merge(forge, mr, note: str):
    """The merge comment (once per merge request), and the claim and the crew's needs-human label
    off its closing issues: the merge made a question that was still open moot (#6)."""
    if not any(MERGED_TAG in c.body for c in forge.comments(mr)):
        forge.comment(mr, f"Merger: merged `{mr.head[:8]}` into `{mr.target}`. {note}.\n\n{MERGED_TAG}")
    for n in forge.closing_issues(mr):
        labels = forge.issue(n).labels
        for label in (CLAIM_LABEL, NEEDS_HUMAN_LABEL):
            if label in labels:
                forge.remove_issue_label(n, label)


REPORT_VERSION = 1
#: A refused merge a person has to change (#100, `report.blocked` kind `forge`): no right to merge
#: (401, 403), the forge's own merge rules (GitLab 405 and 406, GitHub 405 and 422). A 409 (the head
#: moved), a 429 or a 5xx is transient: the next tick tries again, and nobody is told.
PERSON_STATUSES = frozenset({401, 403, 405, 406, 422})


def _utc(value, now: datetime.datetime) -> str:
    """An ISO time as UTC with `Z`; the tick's own clock when the forge gave none."""
    when = ts(value) if value else None
    return (when or now).astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def report_waiting(forge, mr) -> dict:
    """A merge request that lacks only a person's approval, for `report.waiting`."""
    return {"number": mr.number, "head": mr.head, "target": mr.target, "reason": "approval",
            "url": forge.mr_url(mr), "title": mr.title}


def report_blocked(forge, mr, reason: Blocked) -> dict:
    """A merge request no crew can clear (#100), for `report.blocked`: `kind` says what a person
    fixes (`fcore.Blocked`), `text` is the refusal the merger posted on it."""
    return {"number": mr.number, "head": mr.head, "target": mr.target, "kind": reason.kind,
            "text": str(reason)[:300], "url": forge.mr_url(mr), "title": mr.title}


def report_merged(forge, mr, closes: list[int], now: datetime.datetime) -> dict:
    """A merge this tick made, for `report.merged`. What the forge does not say stays null;
    the time then is the tick's own."""
    try:
        info = forge.merged_info(mr) or {}
    except (ForgeError, KeyError, TypeError, ValueError, AttributeError):
        info = {}  # the merge is done; the report says less
    return {"number": mr.number, "head": mr.head, "target": mr.target,
            "merge_commit": info.get("merge_commit"), "closes": closes, "by": info.get("by"),
            "at": _utc(info.get("at"), now)}


def red_body(branch: str, failing: list[str], where: str) -> str:
    jobs = ", ".join(f"`{j}`" for j in failing) or "(the pipeline failed; no single job named)"
    return (f"The latest result on `{branch}` is red ({where}). Failing: {jobs}.\n\n"
            f"The merger holds every merge into `{branch}` until it is green again, then closes this "
            "issue. Fix this first. A merge request whose own checks fail only because of this does "
            f"not need its own fix; a person merges the fix of `{branch}` by hand when the merger "
            f"holds it too.\n\n{MARK} main-red -->")


def reopenable_red_issue(forge, cfg: Config) -> int | None:
    """#503: the newest closed `factory: main red` issue, when the merger did not close it: no
    `main-green` note of the merger after its last `main-reopened` one. A note counts only from an
    account in `merger`; with none set, the marker alone counts, so the merger never reopens an
    issue it closed itself. None when there is no such issue (a new red gets a new issue)."""
    # A lookup that fails is no reason to stop holding: the merger opens a new issue, as before.
    try:
        closed = forge.last_closed_issue(RED_LABEL)
        if closed is None:
            return None
        comments = forge.issue_comments(closed)
    except ForgeError:
        return None
    green = False
    for c in comments:
        if cfg.merger and c.author not in cfg.merger:
            continue
        if f"{MARK} main-green -->" in c.body:
            green = True
        elif f"{MARK} main-reopened -->" in c.body:
            green = False
    return None if green else closed


def watch_main(forge, cfg: Config, out: dict) -> int | None:
    """The open `factory: main red` issue while the default branch is red, else None.

    Red: open the issue, or update its body when the failing jobs changed; with none open, reopen
    the newest one the merger did not close itself (#503), else create one. Green: close it.
    Pending or unknown: keep what is there, so a hold lasts until a green result. A forge read
    that fails is reported and holds nothing (the merger then works as without this watch).
    """
    branch = cfg.default_branch
    try:
        state, failing, where = forge.branch_status(branch)
        found = forge.find_issues(RED_LABEL)
        issue = found[0] if found else None
        if state == "red":
            body = red_body(branch, failing, where)
            if issue is None and (closed := reopenable_red_issue(forge, cfg)) is not None:
                # #503: a fix that wrote `Fixes #<it>` closed it at the push, before the branch
                # was green: the same red keeps its one issue.
                forge.reopen_issue(closed)
                forge.update_issue(closed, body)
                forge.comment_issue(closed, f"Merger: `{branch}` is still red; reopened (it was closed before "
                                            f"the branch was green).\n\n{MARK} main-reopened -->")
                out["main"] = f"{branch} still red ({', '.join(failing) or where}): reopened #{closed}, holding merges"
                return closed
            if issue is None:
                # With `scope.mode: own` the issue carries the factory's label too (#189), so a crew
                # in that scope takes the fix and nobody files a second issue for it.
                labels = [RED_LABEL] + ([cfg.scope_label] if cfg.scope_mode == "own" else [])
                issue = forge.create_issue(f"factory: {branch} is red", body, labels)
                out["main"] = f"{branch} red ({', '.join(failing) or where}): opened #{issue}, holding merges"
            elif forge.issue(issue).body != body:
                forge.update_issue(issue, body)
                out["main"] = f"{branch} still red ({', '.join(failing) or where}): updated #{issue}"
            return issue
        if state == "green" and issue is not None:
            forge.comment_issue(issue, f"Merger: `{branch}` is green again ({where}). Merging resumes."
                                       f"\n\n{MARK} main-green -->")
            forge.close_issue(issue)
            out["main"] = f"{branch} green again: closed #{issue}, merging resumes"
            return None
        return issue
    except ForgeError as e:
        out["errors"].append(f"{branch}: could not read its status or the {RED_LABEL!r} issue ({e})")
        return None


def note_held(forge, mr, issue: int, branch: str) -> bool:
    """One comment per merge request and red issue. True when it was posted now."""
    tag = f"{MARK} main-red issue={issue} -->"
    try:
        if any(tag in c.body for c in forge.comments(mr)):
            return False
        forge.comment(mr, f"Merger: holding. `{branch}` is red (#{issue}); this merge request waits "
                          f"until it is green again. Nothing to fix here unless its own change "
                          f"broke it.\n\n{tag}")
    except ForgeError:
        return True
    return True


def adoption(mr, comments, cfg: Config, now: datetime.datetime):
    """(state, since) of an adopted merge request, from its comments.

    announce: no adoption comment yet. wait: less than `scope.adopt_wait_hours` since it and no
    reply from the author. stopped: the author's latest reply after it says "not yet". refresh:
    the wait is over (or the author replied) and the branch was not brought up to date yet.
    ready: it was; `since` is the adoption comment's time, and only checks newer than it count.
    The adoption comment is the first one with the marker that the author did not write.
    """
    marks = [c for c in comments if ADOPT_TAG in c.body and c.author != mr.author]
    if not marks:
        return "announce", None
    since = ts(marks[0].created_at)
    if since is None:
        return "wait", None  # a comment without a time is never the start of a merge
    replies = [c for c in comments if c.author == mr.author and (ts(c.created_at) or since) > since]
    if replies and NOT_YET in replies[-1].body.lower():
        return "stopped", since
    if not replies and now - since < datetime.timedelta(hours=cfg.adopt_wait_hours):
        return "wait", since
    if not any(REFRESH_TAG in c.body and c.author != mr.author for c in comments):
        return "refresh", since
    return "ready", since


def adopt_body(mr, cfg: Config) -> str:
    n = cfg.adopt_wait_hours
    hours = f"{n:g} hour" + ("" if n == 1 else "s")
    return (f"Merger: @{mr.author}, this merge request is labelled `{cfg.scope_label}`, so the factory "
            f"takes it on. In {hours}, or as soon as you reply here, it brings the branch up to "
            f"date with `{cfg.default_branch}` and merges it when the new pipeline passes the rules of "
            "its tier (the repository's checks, the tier, the docs check and both AI reviews). A "
            "pipeline from before this comment does not count. To stop it, reply \"not yet\" or "
            f"remove the label `{cfg.scope_label}`.\n\n{ADOPT_TAG}")


def rerun_running(forge, before: list) -> str:
    """#720 part 1: the merge request among *before* (those of the same target that wait, earlier in
    line) whose repo-wide-merge run is running now, or "". Its run is the one in line: a second
    re-run would be made stale by that merge request's merge. A read that fails counts as none."""
    for m in before:
        try:
            checks = forge.checks(m) or []
        except ForgeError:
            continue
        if any(_is_merge_run(forge, c) and c.status == "pending" for c in checks):
            return f"{forge.mr_ref}{m.number}"
    return ""


def merge_pass(forge, now: datetime.datetime | None = None) -> dict:
    """One tick. Returns {"merged": [...], "rebased": [...], "refused": [...], "error": str|None}."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    out = {"merged": [], "rebased": [], "rerun": [], "refused": [], "held": [], "adopted": [], "ignored": [], "tier_ignored": [],
           "errors": [],
           "error": None}
    default = forge.default_branch()
    text = forge.read_file(FILE, default)
    if text is None:
        out["quiet"] = True  # not configured yet (the configure MR is not merged): stay quiet
        return out
    try:
        base = parse_config(text)
    except ConfigError as e:
        out["error"] = f"{FILE} on {default} is invalid: {e}"
        return out
    if base.default_branch != default:
        out["error"] = f"{FILE} says default_branch {base.default_branch!r} but the forge says {default!r}"
        return out
    if base.forge_kind != forge.kind:
        out["error"] = f"{FILE} says forge {base.forge_kind!r} but the merger runs against {forge.kind!r}"
        return out
    forge.merge_method = base.merge_method
    # From here the tick looks at merge requests: the report is present, its lists may be empty.
    out["report"] = {"version": REPORT_VERSION, "default_branch": default, "waiting": [], "merged": [],
                     "blocked": []}
    mrs, adopted = [], {}
    for m in forge.open_mrs():
        if not (m.target == default or base.is_feature(m.target)):
            continue
        # Own mode: a merge request outside the factory's stream is not read further, merged,
        # rebased, commented on or reported. Full mode answers without a forge call.
        try:
            ok, _why, ignored = scope_decision(forge, m, base)
            if not ok:
                if ignored:
                    if note_ignored(forge, m, base, ignored):
                        out["ignored"].append(f"{forge.mr_ref}{m.number}")
                elif note_left_scope(forge, m, base):
                    out["refused"].append(f"{forge.mr_ref}{m.number}: {LEFT_SCOPE}")
                continue
            if is_adopted(forge, m, base):
                adopted[m.number] = forge.comments(m)
        except ForgeError as e:
            out["errors"].append(f"{forge.mr_ref}{m.number}: could not read its scope ({e})")
            continue
        mrs.append(m)
    today = sum(1 for cs in adopted.values() for c in cs if ADOPT_TAG in c.body
                and (ts(c.created_at) or now).date() == now.date() and (ts(c.created_at) or now) <= now)
    cfgs: dict[str, Config | None] = {default: base}
    for t in {m.target for m in mrs} - {default}:
        if not forge.branch_exists(t):
            cfgs[t] = None  # MRs into a deleted branch stay listed on GitLab: skip them
            continue
        try:
            own = forge.read_file(FILE, t)
            cfgs[t] = feature_config(base, parse_config(own) if own else None, t)
        except ConfigError as e:
            cfgs[t] = None
            out["refused"].append(f"{t}: {FILE} is invalid ({e})")
    red = watch_main(forge, base, out)
    behind, busy, refresh = [], False, []
    # #720 part 1: per target, the merge request whose repo-wide-merge re-run goes first. Each merge
    # makes the others stale again, so only the next one in line is re-run; the others wait.
    rerun_for: dict[str, str] = {}
    waiting: dict[str, list] = {}   # target -> merge requests before this one that wait
    for mr in mrs:
        cfg = cfgs.get(mr.target)
        if cfg is None:
            continue
        ref = f"{forge.mr_ref}{mr.number}"
        since = None
        if mr.number in adopted:
            comments = adopted[mr.number]
            state, since = adoption(mr, comments, base, now)
            if state == "announce":
                if mr.draft or HOLD_LABELS & set(mr.labels) or red is not None or today >= base.adopt_per_day:
                    continue  # adopted later: a person's draft, a hold, a red main or today's cap
                try:
                    forge.comment(mr, adopt_body(mr, base))
                except ForgeError as e:
                    out["errors"].append(f"{ref}: could not post the adoption comment ({e})")
                    continue
                today += 1
                out["adopted"].append(ref)
                continue
            if state in ("wait", "stopped"):
                continue
            if state == "refresh":
                if not mr.draft and not HOLD_LABELS & set(mr.labels) and red is None:
                    refresh.append(mr)
                continue
        note_goal(forge, mr, cfg)
        if red is not None and mr.target == default:
            if not mr.draft and note_held(forge, mr, red, default):
                out["held"].append(ref)
            continue
        try:
            reason, note = check_mr(forge, mr, cfg, since)
        except ForgeError as e:  # a rule never decides on a partial read: try again next tick
            out["errors"].append(f"{ref}: could not read it ({e})")
            continue
        if reason != WAIT:
            for job in rerun_comments(forge, mr, cfg):
                out["rerun"].append(f"{ref}@{mr.head[:8]}: {job}")
        if reason != WAIT and note_tier_ignored(forge, mr, note):
            out["tier_ignored"].append(ref)
        if reason == STALE:
            # Refreshed, but no pipeline newer than the adoption yet. Say so once if it lasts.
            done = [ts(c.created_at) for c in adopted.get(mr.number, []) if REFRESH_TAG in c.body]
            if done and done[0] and now - done[0] > datetime.timedelta(hours=STUCK_HOURS):
                reason = ("no pipeline ran after the adoption comment: push to the branch or run its "
                          "pipeline again")
                if note_once(forge, mr, reason, f"Merger: not merged at `{mr.head[:8]}`: {reason}."):
                    out["refused"].append(f"{ref}: {reason}")
            continue
        if reason == WAIT:
            busy = True  # a pipeline is running: it may end in a merge that moves the target
            waiting.setdefault(mr.target, []).append(mr)
            continue
        if isinstance(reason, Remerge):
            first = rerun_for.get(mr.target) or rerun_running(forge, waiting.get(mr.target, []))
            if first:
                # Not the next in line: its turn comes once that run has merged or failed.
                why = f"{reason}; waits for the run of {first} on `{mr.target}` first"
                if note_once(forge, mr, f"waits for {first}", f"Merger: not merged yet at `{mr.head[:8]}`: {why}."):
                    out["refused"].append(f"{ref}: {why}")
                busy = True
                continue
            # #240: every rule holds, but the target moved since the repo_wide tests ran on the
            # merge result: run them again on the current target and hold the merge until they pass.
            # A retry the forge refuses never merges: the merge request waits, and says so once.
            try:
                forge.retry(mr, reason.job)
            except ForgeError as e:
                why = f"could not re-run {reason.job.name} ({e}): run it again on the merge request"
                if note_once(forge, mr, why, f"Merger: not merged at `{mr.head[:8]}`: {reason}; {why}."):
                    out["refused"].append(f"{ref}: {why}")
                continue
            # #720: the one in line only once its run started; a refused retry leaves the place free.
            rerun_for[mr.target] = ref
            out["rerun"].append(f"{ref}@{mr.head[:8]}: {reason.job.name}")
            note_once(forge, mr, str(reason), f"Merger: not merged yet at `{mr.head[:8]}`: {reason}. It merges "
                      f"when that run passes on the current `{mr.target}`.")
            busy = True  # its run may end in a merge that moves the target
            continue
        if isinstance(reason, Rerun):
            # Every rule holds, but a person ruled on a review block after it ran (#60): run that
            # review once more, so it reads the ruling and the pipeline can turn green.
            retried = 0
            for run in reason.jobs:
                try:
                    forge.retry(mr, run)
                except ForgeError as e:
                    # No right to re-run (a GitHub token without Actions: write): say so once and
                    # merge on the override as before; the forge refuses if it needs a green run.
                    note_once(forge, mr, f"could not re-run {run.name}",
                              f"Merger: could not re-run `{run.name}` at `{mr.head[:8]}` after a "
                              f"person's override ({e}); merging on the override instead.")
                    continue
                retried += 1
                out["rerun"].append(f"{ref}@{mr.head[:8]}: {run.name}")
                try:
                    forge.comment(mr, f"Merger: re-running `{run.name}` at `{mr.head[:8]}` after a "
                                      "person's override, so the reviewer reads the ruling. The "
                                      "merge request merges when that job passes.")
                except ForgeError as e:
                    out["errors"].append(f"{ref}: re-ran {run.name}, but its comment failed ({e})")
            if retried:
                busy = True  # the rerun's pipeline may end in a merge that moves the target
                continue
            reason = None
        if reason is None and mr.mergeable == "checking":
            continue
        if reason is None and mr.mergeable == "conflict":
            reason = "has conflicts with the target branch: resolve them and push"
        if reason is None and mr.mergeable == "behind":
            behind.append(mr)
            continue
        if reason is None:
            try:
                forge.merge(mr)
                out["merged"].append(f"{ref}@{mr.head[:8]}" + (f" ({note})" if "overridden" in note or "infra failure" in note else ""))
                try:
                    closes = [int(n) for n in forge.closing_issues(mr)]
                except (ForgeError, TypeError, ValueError):
                    closes = []
                out["report"]["merged"].append(report_merged(forge, mr, closes, now))
                if mr.target != default:
                    try:
                        close_fixed(forge, mr, cfg)
                    except ForgeError as e:
                        out["errors"].append(f"{ref}: merged, but closing its issues failed ({e})")
                try:
                    after_merge(forge, mr, note)
                except ForgeError as e:
                    out["errors"].append(f"{ref}: merged, but its merge comment or claim label failed ({e})")
                continue
            except ForgeError as e:
                reason = f"merge refused by the forge: {e}"
                if getattr(e, "status", 0) in PERSON_STATUSES:
                    reason = Blocked(reason, "forge")
        if isinstance(reason, NeedsApproval) and mr.mergeable not in ("conflict", "checking"):
            out["report"]["waiting"].append(report_waiting(forge, mr))
        elif isinstance(reason, Blocked):
            out["report"]["blocked"].append(report_blocked(forge, mr, reason))
        if note_once(forge, mr, reason, f"Merger: not merged at `{mr.head[:8]}`: {reason}."):
            out["refused"].append(f"{ref}: {reason}")
    # One rebase at a time, and only while nothing runs and nothing merged this tick: either can
    # move the target again and waste the rebase (each one re-runs the whole pipeline). An
    # adopted merge request whose wait is over goes first, once.
    if refresh and not busy and not out["merged"]:
        mr = refresh[0]
        ref = f"{forge.mr_ref}{mr.number}"
        try:
            forge.comment(mr, f"Merger: bringing `{mr.head[:8]}` up to date with `{mr.target}` for the "
                              "adoption. The new pipeline runs every check; the merge request merges "
                              f"when it passes the rules of its tier.\n\n{REFRESH_TAG}")
            what = forge.refresh(mr)
            out["rebased"].append(f"{ref}@{mr.head[:8]} (adopted: {what})")
        except ForgeError as e:
            reason = f"could not bring the branch up to date for the adoption ({e}); rebase it by hand"
            if note_once(forge, mr, reason, f"Merger: not merged at `{mr.head[:8]}`: {reason}."):
                out["refused"].append(f"{ref}: {reason}")
    elif behind and not busy and not out["merged"]:
        mr = behind[0]
        ref = f"{forge.mr_ref}{mr.number}"
        if not forge.rebase_in_progress(mr):
            # The rebase note is per head: a second one for the same head means the last rebase
            # did not take (it would have produced a new head), so ask a person instead.
            if note_once(forge, mr, "rebase", f"Merger: `{mr.head[:8]}` is behind `{mr.target}`. "
                         "Updating it; the new commit runs its own checks and is merged when green."):
                try:
                    forge.rebase(mr)
                    out["rebased"].append(f"{ref}@{mr.head[:8]}")
                except ForgeError as e:
                    reason = f"rebase refused by the forge ({e}); rebase the branch by hand"
                    if note_once(forge, mr, reason, f"Merger: not merged at `{mr.head[:8]}`: {reason}."):
                        out["refused"].append(f"{ref}: {reason}")
            else:
                reason = "rebase did not complete; rebase the branch by hand"
                if note_once(forge, mr, reason, f"Merger: not merged at `{mr.head[:8]}`: {reason}."):
                    out["refused"].append(f"{ref}: {reason}")
    return out


def summary(out: dict) -> str:
    if out.get("error"):
        return f"merger: {out['error']}"
    return ("merger: merged " + (", ".join(out["merged"]) or "none")
            + ("; " + out["main"] if out.get("main") else "")
            + ("; adopted " + ", ".join(out["adopted"]) if out.get("adopted") else "")
            + ("; held " + ", ".join(out["held"]) if out.get("held") else "")
            + ("; scope label ignored on " + ", ".join(out["ignored"]) if out.get("ignored") else "")
            + ("; tier label ignored on " + ", ".join(out["tier_ignored"]) if out.get("tier_ignored") else "")
            + ("; rebased " + ", ".join(out["rebased"]) if out["rebased"] else "")
            + ("; re-ran " + ", ".join(out["rerun"]) if out.get("rerun") else "")
            + ("; refused " + "; ".join(out["refused"]) if out["refused"] else "")
            + ("; errors " + "; ".join(out["errors"]) if out.get("errors") else ""))


def actions(out: dict) -> list[str]:
    """What a tick did, one line each. Empty when there was nothing to do."""
    return ([f"merged {x}" for x in out["merged"]] + [f"rebased {x}" for x in out["rebased"]]
            + [f"re-ran {x}" for x in out.get("rerun", [])]
            + [f"refused {x}" for x in out["refused"]] + [f"held {x}" for x in out.get("held", [])]
            + [f"adopted {x}" for x in out.get("adopted", [])]
            + [f"scope label ignored on {x}" for x in out.get("ignored", [])]
            + [f"tier label ignored on {x}" for x in out.get("tier_ignored", [])]
            + ([out["main"]] if out.get("main") else []))


def run(ctx):
    """The Kiro Crew script cron entry (installs without Issue Radar EE)."""
    msg = json.loads(ctx.message)
    token = os.environ.get(msg.get("token_env") or "FACTORY_MERGER_TOKEN", "")
    if not token:
        raise Skip()  # secret not approved yet: Schedule shows the request; stay quiet
    forge = make_forge(msg["forge"], msg["url"], msg["project"], token)
    out = merge_pass(forge)
    if out.get("error") or out["errors"] or actions(out):
        raise Report(summary(out))
    raise Skip()


def main(argv: list[str] | None = None) -> int:
    """The command-line entry: one tick, as an Issue Radar EE step of kind `command` runs it
    from a checkout of the default branch:

      python3 -I .kcfactory/factory-merger.py --once --forge gitlab --url https://gitlab.example \\
          --project group/repo --token-env FACTORY_MERGER_TOKEN

    The token is read only from the variable `--token-env` names, never from an argument.
    The URL must be https (plain http only to the loopback). The last stdout line is JSON,
    {"summary": str, "actions": [str]}, also on an error, and with a third key `report`
    (merger/README.md, "The report") once the tick got as far as looking at merge requests.
    Exit 0 when the tick ran (merged,
    refused or found nothing to do); 1 when the forge could not be read or answered something
    unexpected, or factory.yml is invalid; 2 on a usage error, a missing token or a missing
    PyYAML.
    """
    import argparse
    import http.client

    def fail(code: int, text: str) -> int:
        print(json.dumps({"summary": f"merger: {text}", "actions": []}))
        return code

    p = argparse.ArgumentParser(prog="factory-merger.py",
                                description="Factory merger: one tick against one repository.",
                                allow_abbrev=False)  # `--token x` must not pass as `--token-env x`
    p.add_argument("--once", action="store_true", required=True, help="run one tick and exit")
    p.add_argument("--forge", required=True, choices=["gitlab", "github"])
    p.add_argument("--url", required=True, help="the forge's web URL, e.g. https://gitlab.example")
    p.add_argument("--project", required=True, help="GitLab project path or GitHub owner/name")
    p.add_argument("--token-env", default="FACTORY_MERGER_TOKEN",
                   help="name of the environment variable holding the merger's token")
    p.add_argument("--direct", action="store_true",
                   help="send every request straight to --url, through no outbound web proxy")
    a = p.parse_args(argv)
    token = os.environ.get(a.token_env, "")
    if not token:
        print(f"factory-merger: the variable {a.token_env} is empty or not set", file=sys.stderr)
        return fail(2, f"the variable {a.token_env} is empty or not set")
    try:
        import yaml  # noqa: F401, PLC0415 - factory.yml needs it; say so before reading the forge
    except ImportError:
        return fail(2, "pyyaml missing: install it for this python3 (python3-yaml or a system "
                       "`pip install pyyaml`; under -I the user site is not on the path)")
    # An Issue Radar EE step names the forge's own host in IR_EE_HOST. Behind `via` its `--url`
    # is the sign-in proxy's loopback address, and screenshot links point at that host (#483).
    host = os.environ.get("IR_EE_HOST", "") if a.forge == "gitlab" else ""
    try:
        out = merge_pass(make_forge(a.forge, a.url, a.project, token, direct=a.direct, host=host))
    except (ForgeError, OSError, http.client.HTTPException) as e:  # OSError: urllib's network errors
        return fail(1, f"could not read the forge ({e})")
    except (ValueError, KeyError, TypeError) as e:  # a bad URL, or an answer that is not the API's
        return fail(1, f"could not read the forge ({type(e).__name__}: {e})")
    line = {"summary": summary(out), "actions": actions(out)}
    if "report" in out:
        line["report"] = out["report"]
    print(json.dumps(line))
    return 1 if out.get("error") or out["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
