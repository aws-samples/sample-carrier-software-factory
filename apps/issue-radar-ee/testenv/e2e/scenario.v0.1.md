# e2e scenario v0.1 (GitLab stand, bot-token roles)

Each row is one step of the step log (`step.py`); the id is what the log, the
report and `verdict.json` use. "Account" is read back from the GitLab or Redmine
API (label events, notes, merge request author, push events, approvals,
`merged_by`, journals), never from the app's own logs.

Roles on the stand (`testenv/stand-factory/README.md`): people are user accounts
(`ee-reporter` files, `ee-operator` approves and answers); machine roles are bots
of group access tokens (automation, crew Alpha, triager, merger).

## Install (`install-gw.sh`)

| Id | Step | Expected |
|---|---|---|
| `e2e#i1` | stock Kiro Crew from the one-line installer, release zip, `install.sh all`, kiro-cli signed in, gateway on 127.0.0.1 | `install.sh check`: only `no_binding` left; `merges: 0 repositories` (#568) |
| `e2e#i2` | `ee-config apply` of the calc config, then `plan` again | apply without errors; second plan only `noop`; `/setup/check` ok |

## (a) GitLab-tracked issue in ee-probe/calc (`scenario-gitlab.sh a`)

| Id | Step | Expected |
|---|---|---|
| `e2e#a1` | the reporter files a T1 bug (`subtract` of the run's fixture) | issue author is `ee-reporter` |
| `e2e#a2` | the triage crew labels it | `tier::1` added by the triager's bot; a triage note with a `Spec:` line by the triager's bot |
| `e2e#a3` | crew Alpha claims it and opens a merge request | MR author and branch pusher are crew Alpha's bot |
| `e2e#a4` | the operator approves in GitLab | `approved_by` holds `ee-operator` |
| `e2e#a5` | the factory merger, an EE `command` step, merges | `merged_by` is the merger's bot, and a merger step run of this gateway names the merge request |
| `e2e#a6` | the issue is closed | issue `closed`, `closed_by` a machine role |

## (b) Redmine issue across ee-probe/calc2 and ee-probe/calc3 (`scenario-redmine.sh`)

| Id | Step | Expected |
|---|---|---|
| `e2e#b1` | apply the Redmine config (calc2 and calc3, project ee-multi; calc stays on GitLab issues); plan again | no errors; second plan only `noop`; verify ok for both bindings |
| `e2e#b2` | the reporter files a Redmine issue with Repos = calc2, calc3 (`percent` of the fixture) | Redmine author `ee-reporter` |
| `e2e#b3` | calc2's triage crew triages it in Redmine through `ee-tracker` (`RM_TRIAGE=person`: the operator does) | a `tier::` label set by the triager's Redmine account (`ee-triager`) |
| `e2e#b4` | crew Alpha opens one merge request in each repository | two MRs naming `Redmine #n`, each authored by crew Alpha's bot |
| `e2e#b5` | the operator approves the calc2 MR; the built-in merger merges it | `merged_by` merger's bot; the merger's "Still open in" note (written only after its project check) by `ee-merger`; issue still open |
| `e2e#b6` | the operator approves the calc3 MR; the built-in merger merges it | `merged_by` merger's bot |
| `e2e#b7` | the Redmine issue closes after the last merge | closed, journal by the merger's Redmine account, after the second merge |
| `e2e#r1` | b-restart (`RESTART=1`, a new tag): apply the Redmine config again; plan again | no errors; second plan only `noop`; verify ok for both bindings |
| `e2e#r2` | the reporter files a Redmine issue with Repos = calc2, calc3 | Redmine author `ee-reporter` |
| `e2e#r3` | calc2's triage crew triages it through `ee-tracker` | a `tier::` label set by `ee-triager` |
| `e2e#r4` | crew Alpha opens one merge request in each repository | two MRs naming `Redmine #n`, each authored by crew Alpha's bot |
| `e2e#r5` | the operator approves the calc2 MR; the merger merges it | `merged_by` merger's bot; "Still open in" note by `ee-merger`; issue still open |
| `e2e#r6` | the gateway is stopped and started | it stops answering, comes back on loopback only, holds calc3's lease again (`holder_is_me`); the issue is still open |
| `e2e#r7` | the operator approves the calc3 MR; the merger, after the restart, merges it | `merged_by` merger's bot |
| `e2e#r8` | the Redmine issue closes after the second merge | closed by `ee-merger`, not before the second merge: the first merge was read from GitLab, not from memory |

## (c) needs-human round trip in ee-probe/calc (`scenario-gitlab.sh c`)

| Id | Step | Expected |
|---|---|---|
| `e2e#c1` | the reporter files a bug whose two documents disagree (`divide`) | issue author `ee-reporter` |
| `e2e#c2` | the triage crew labels it, before or after the question | `tier::1` by the triager's bot |
| `e2e#c3` | the app asks and labels `crew: needs human`: crew Alpha after triage, or the triage crew before it | question note and label by that crew's bot |
| `e2e#c4` | the operator answers and removes the label | note and label removal by `ee-operator` |
| `e2e#c5` | crew Alpha resumes and opens a merge request | MR by crew Alpha's bot, after the answer |
| `e2e#c6` | approval and merge finish it | approved by `ee-operator`, merged by the merger's bot, issue closed |

## (e) two gateways from one export on ee-probe/calc (`scenario-two-gateways.sh <tag> <tag2> <tag3>`)

Both gateways stay up and both run crew Alpha (T22). They share the issues through
the claim protocol of the crew brief. B's triager and merger are switched off.

| Id | Step | Expected |
|---|---|---|
| `e2e#e1` | gateway B, installed the same way, applies A's `ee-config export --with-secrets` bundle with `merger_off: true` and `triager_off: true` written on each binding (#568) | A: `merges` 1; B: `merges` 0; a second `plan --check` on B is all noop; Alpha is live on both |
| `e2e#e2` | three issues filed at once | each gets `tier::1` from the triager's bot once, B's triage crew is never woken, and each reaches exactly one MR, by crew Alpha's bot; both crews may be woken and both may claim, and exactly one claim stays live (the other yields: lowest comment id wins) |
| `e2e#e3` | the operator approves each MR | each merged once, by the merger's bot (A's merger step); B ran no merger step, and Run now on B answers 409 `merging_off` (#568) |

## (d) security checks (`scenario-security.sh`, plus `e2e#d5` inside (a))

| Id | Step | Expected |
|---|---|---|
| `e2e#d1` | a crew whose token has Maintainer | verify and `ee-config apply` report `role_too_privileged`; the crew stays paused |
| `e2e#d2` | one login for two roles (crew = triager's token) | `role_login_shared`; the crew stays paused |
| `e2e#d3` | no secret in the gateway's logs or API answers | no token value of any role in `/setup/check`, `/credentials`, `/bindings`, `/acting-as`, `/steps/runs`, `/config/export`, the gateway log and the app's logs |
| `e2e#d4` | a step whose checkout head is not the default branch | `POST /steps/run` answers `refused` with `head_mismatch`; nothing merged |
| `e2e#d5` | crew Alpha merges its own MR with its own token, and approves it itself | GitLab refuses the merge (403/405); the merger step does not merge on the crew's approval |
