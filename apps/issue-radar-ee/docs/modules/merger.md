# Merger

Merges approved MRs under its own account. A crew cannot merge.

## Upstream

Issue Radar has no merger. On the workshop stand the merger is a separate cron with its own token (`kirocrew-merger`).

## EE

`backend/ee_merger.py`, with no model. Two ways it runs:

- as the built-in merger step (`steps.merger.kind: builtin`, T8) on GitLab and
  GitHub, with the rule from the repository's rule file ("Built-in merger" below);
- as the old sweep every 60 s, from the step runner's loop, for connected GitLab
  repositories with EE roles whose binding has no merger step and is not switched
  off ("Merging on and off per repository" below). It uses the fixed
  rule `ee_merger.LEGACY_RULE` (one person, a pipeline that did not fail) and the
  same checks as the step otherwise. Since T7c it merges only into the
  repository's default branch (`GET projects/:id`), as the step does, and says
  once per repository, not on every sweep, why it skips one. It runs only under a
  merger account of its own (never automation's, as the step) and only for
  when the repository's merger row has an account of its own here and "Merges here" is on
  (`ee_steps.may_run`, `ee_gateway.role_here`, #568).

Either way it merges an MR when:
- a human approved its current head commit (a login that is not an app account);
- the head pipeline ran CI and did not fail, and no commit status of the head
  failed or is running ("Pipeline", below);
- the forge reports it mergeable.

It merges as the binding's merger account, with the head SHA pinned. For issues in a separate tracker it also tracks multi-repo completion and closes the issue (`multi-repo.md`; GitLab only).

## Merging on and off per repository

`PUT /bindings/{id}/merger` `{enabled: bool}` (`backend/ee_repo_state.py`; the
repository page's "Merging after approval").

**Off** writes `merger_off: true` on the binding in `roles.json`. While it is
there nothing merges on that binding: `ee_gateway.step_runs` answers no for its
`merger` step, which the step loop, `POST /steps/run` (409 `merging_off`) and the
old sweep all ask, and a run already on its way asks again right before each
merge. A configured step stays in `steps.json` and does not run. Any value but
`false` or `null` means off, so a hand-edited `"true"` does not read as on. A
binding without the key behaves as described above and below; nothing changes
for a setup made with `ee-config`.

Limits. A `command` merger step that is already running finishes its run (up to
`timeout_secs`): the app cannot stop a merge inside another program. The switch
is in this gateway's `roles.json`. It travels with the config (`merger_off: true`
on the binding in the ee-config file, exported while it is off), so a second
gateway on the same binding stops merging only once that export is applied
there, or the switch is turned off there too; `GET /repos/state` says so on a
gateway where that repository's merging is off. A config file switches merging off
with `merger_off: true`, or on with `merger_off: false`, which runs the checks below
through `PUT /bindings/{id}/merger` after the binding is written (#568); any other
value is a config error.

**On** writes `merger_off: false`. It is refused (409) with:

| Code | When |
|---|---|
| `merger_no_approvers` | the binding names nobody: `humans` is an empty list, or it has no `humans` key and no merger step whose rule file could name people |
| `merger_no_credential` | no merger credential is named for the binding or its forge, a moved config left it out, or it cannot sign in |
| `merger_is_automation` | the merger's credential is automation's, or both sign in with the same login |
| `merger_is_owner` | the merger's credential is the operator's, or it signs in with the person's login (the operator credential's, or the computer's own sign-in when there is none) |
| `merger_unverified` | automation's or the person's login cannot be read, so the accounts cannot be told apart |
| `merger_login_shared` | the merger signs in with the login the triager or a crew uses (a crew holding a token of the merger's account could merge) |

The logins are read from the forge when merging is turned on (the merger's,
automation's, the person's, then the triager's and each crew's), inside the locked
save of the role store, since two tokens of one account are two references in the
role store. The approvers route compares the names with the app's accounts inside
its locked save as well. Where a moved config left the
person's token out, there is no login of theirs to compare with. Limits, accepted:
- The login check is made once, when merging is turned on. A credential re-pointed
  afterwards at automation's or the person's account by a second token is not seen
  again; at run time the merger compares references only. The access check reports
  shared logins (`role_login_shared`, `operator_login_shared`).
- On a forge with no operator credential the person's login is the computer's own
  sign-in on that host. A gateway that has neither (a config moved to a server) cannot
  turn merging on again once it was turned off (`merger_unverified`); merging carried
  over by the export keeps working.
- `DELETE /bindings/{id}` removes the stored access check. A binding made again under
  the same id starts with merging and triage off, as every new binding (#568), until
  `PUT /bindings/{id}/merger` and `/triager` turn them on.

What merges after "on" (decided for v0.1: no built-in step is added on GitLab):
a merger step when the binding has one; otherwise, on
GitLab, the old sweep with its fixed rule (one named person approved the head
commit, the pipeline did not fail), so merging works without a file in the
repository. On GitHub, where there is no old sweep, "on" adds the built-in step
with `rules_file: .issue-radar-ee/merge.yml`; until that file is on the default
branch its runs end `refused` / `rules_missing`, and `GET /repos/state` shows the
`merging` line as `warn` with that reason. A binding that already merges is left
as it is, so "on" twice changes nothing.

These refusals are the early answer, not the guard. The guard is the merger
itself, on every run: only a named person's approval of the head commit counts,
an app account's never does, and it runs only under a merger account of its own.

`PUT /bindings/{id}/approvers` writes `humans`. Naming people must not start
merging by itself, and on GitLab the old sweep takes a binding with a merger
account as soon as it has `humans`. So the first change through this route
writes the switch down as it is at that moment (`merger_off: true` for a binding
that does not merge yet, `false` for one that does), so naming people never
starts merging, and swapping people (one `PUT` with the new list) leaves the
switch alone. Removing the last person named is a restriction and acts as one:
a list that had names and becomes empty writes `merger_off: true`, and the
answer carries `merging_switched_off: true` so the page can say "merging was
switched off because nobody is named". It comes back only through
`PUT /bindings/{id}/merger`. A list that was empty already is left as it is. An empty list means "the binding names nobody", everywhere:
nothing is merged by a step or by the old sweep, "on" is refused
(`merger_no_approvers`), and a binding that is switched on shows "On, but nobody
is named". While `steps.json` cannot be read the route answers `config_invalid` and
changes nothing, because whether the binding merges cannot be told. Both routes
log what they set (the binding and the logins, or on/off).

An app account is never counted as a person, whatever names it. `PUT
/bindings/{id}` with `humans` (the setup page's binding form and `ee-config
apply`) makes the same refusal, `approver_is_app_account` with the same
sentence, before anything is connected or written, and it counts the crews and
role accounts the same body adds. So `ee-config apply` of a config that names
automation, the triager, the merger or a crew as a human fails on that binding
and writes nothing for it. One difference: an account that does not answer is
left out there (a config with a retired crew's revoked token must still apply),
where the approvers route refuses the whole list. `PUT /bindings/{id}` still
writes `humans` without touching `merger_off`, so on GitLab a config that names
people for a binding with a merger account starts the old sweep, as before.

A sweep that merged something appends one line to the merger's run log
(`<app data>/steps/<binding>.merger.jsonl`, `kind: sweep`, the merges in
`actions`), as a step run does; `GET /steps/runs` lists it.

`GET /repos/state` reports `merging` as on whenever the binding is not switched
off and has a merger step or is taken by the old sweep: it never says "off" while
something can merge.

## "Merges here" and "Triages here" alone decide (#708)

The two switches of a repository's Merging and triage block are all a person sets. The
gateway reads the default branch itself and puts in place what the switch needs; there is no
separate "Use the factory's merger" step any more.

**The reading.** `ee_steps.read_default_branch_facts(binding, role)` makes the checkout a step
of *role* makes (`_prepare`, in that step's own directory, the same head and clean-tree checks,
one user of the directory at a time), keeps what it holds of the factory
(`ee_needs_you.remember_repo_facts`, the facts every step run keeps) and runs nothing. It uses
*role*'s own account (never automation's for the step role, #568). "The factory is in the
repository" means `factory.yml` and the factory's merger file both on the default branch and
usable (`ee_merger.factory_in`), the condition of the plan below.

**"Merges here" on** (`PUT /bindings/{id}/merger {enabled: true}`, `ee_repo_state.merges_here`):

- Where merging is on already, the answer is the same as before (`enabled: true`) and nothing is
  read or asked; where the factory arrived since, the factory line offers the switch (below).
- Where the binding's merger step is not the factory's merger and the merger has an account of
  its own here, the default branch is read first, as the merger. A read that fails keeps the
  last reading for this answer; the sweep's own guard (below) still holds merging.
- The factory is there: nothing is switched. The answer is `{id, enabled: false, needs_yes:
  "factory_merger"}`, and the page opens the plan of the factory's merger at once
  (`POST /bindings/{id}/factory-merger`, `ee_use_factory`, unchanged): who decides by
  `factory.yml` (`humans`), the tiers merged with no approval, the merger step, the triager crew
  and the labels. "Change it" applies that plan with its digest and then turns merging on again,
  which now finds the factory's merger in place. Cancel changes nothing.
- The factory is not there: as before ("Merging on and off per repository"): on GitLab the old
  sweep, elsewhere the built-in step.

**Off** keeps the step and stops running it (`merger_off: true`), as before.

**Never by the built-in rule where the factory is.** The built-in step refuses its run
(`factory_waits`) when its own checkout holds the factory. The old sweep reads the default branch
of each repository it takes at most every `ee_steps.FACTS_READ_SECS` (300 s; `busy_wait=0`, so a
running step's checkout is not waited for) and skips one that holds the factory, with
`FACTORY_WAITS` said once (`ee_merger.factory_waits`). A read that fails holds it too, also with a
kept reading that said "no factory": that reading may be from before the factory arrived, so
whether the factory is there now is not known, and it merges nothing. Because the sweep
reads the branch, `factory_state` counts a GitLab repository it takes as read here
(`ee_repo_state.old_sweep_here`), and its factory line is today's.

**The factory arrives later.** Where the factory is in a repository this gateway merges and its
merger is not the step (`merger_here` of `factory_state`), the factory line is `todo`
`factory_merger_not_used`, "This gateway merges it, and not with the factory's own merger, so
nothing is merged until you say yes to the switch.", with the button "Switch to the factory's
merger" and the same plan and yes. Where its merger step is a command of its own (`other`), that
step still runs and is not held: the line says its step is not the factory's merger file, and
offers the same switch. The setup check's `merger_step_missing` is only for the built-in merger or
no step. Where this gateway does not merge the repository the line is done and says that turning
on Merges here puts the factory's merger in place.

**"Triages here" on** (`PUT /bindings/{id}/triager {enabled: true}`, `ee_role_rows.triages_here`)
switches triage on as before, then reads the default branch as the triager and, where the
factory and its triage prompt are there and no crew of the repository has the triager's role,
makes the crew `Triage` (`ee_use_factory.place_triage_crew`): the scope a new triager gets from
the plan (no tier label yet, or `factory::for_triage`, inside `scope.label` in own mode), its
prompt in the copy's folder, through `ee_config.plan_or_apply` with only the crews named. The
answer carries `triage_crew: {made, note}` (`note`: `factory_not_installed`, `triager_exists`,
`no_tier_labels`, `no_triage_prompt`, `no_triager_account`, `triage_name_taken`,
`default_branch_unread` when the read failed and nothing kept says the factory is there,
`not_applied` when the apply wrote it in part or not at all, `config_invalid` when the binding cannot be
written as a config, `internal` or a credential code when the read or the apply raised), and the page says the crew it made or why it made none (it says nothing for the
first two). Off keeps the crew and stops it working here (#496).

**The setup check** names both gaps as warnings of the repository: `merger_step_missing` (Merges
here on, the factory there, its merger not the step) and `triage_crew_missing` (Triages here on,
the triage prompt there, no crew of the repository a triage crew) (`ee_repo_state.role_gaps`).

**Not changed.** `ee-config apply` and the door's yes (`ee_door_yes`) call `set_merger` and
`set_triager` themselves, so a config file turns the switches on as it did and makes no crew of
its own accord; where its binding has no factory merger step the built-in rule still holds
nothing there, and the factory line offers the switch.

## Verified (stand, 2026-10-22)

- Operator approved `ee/service!1`; 40 s later it was merged with `merged_by: ee-merger`.
- `ee/service!2` and `ee/webapp!1` merged the same way.
- A crew enabling auto-merge itself got 401.

## Limits

- The old sweep is GitLab only and its rule is fixed in code; the built-in merger
  step works on both forges with a rule per repository.
- Since T8 the old sweep uses the step's checks with `LEGACY_RULE`, so it merges
  less than before: an approval given before the last push (or one without
  `approved_at`) no longer counts, a failed or running commit status of the head
  blocks, and the merge pins the head SHA. Its reads fall back to the merger's
  credential, not the owner's login, when there is no automation credential.
  Since T7b it skips a repository whose merger resolves to automation's account.
- Neither path checks that a GitHub reviewer has write access (only the review's
  `author_association`) or excludes the MR's author. Both ask
  `ee_steps.may_run`: a gateway where the repository's merging is off or its merger row
  has no account of its own (an added gateway, #568) runs neither. With it left on by mistake on both gateways, both
  merge, and still only once: each MR is read again right before the decision
  (merged or closed since: `already merged`, left alone) and merged at the SHA it
  checked.
- Required checks and the head pipeline come from CI that the MR's own branch
  defines. A crew can edit `.gitlab-ci.yml` or `.github/workflows/*` in its branch
  so that a job named `unit` passes trivially, or delete the CI file so that no
  pipeline runs. The merger cannot tell such a job from a real one: `checks`
  protect against mistakes, not against a crew. The guard is the person's review
  of the diff they approve, which includes the CI change.
- The logins of the app's own accounts are remembered in
  `<app data>/own-logins.json` (per forge host) the first time a merger run reads
  them, so a crew removed from `roles.json` still does not count as a person. A
  login read before that file existed (a crew retired before T7b) is not in it.
  To forget a login (an account given to a person), remove it from the file by
  hand. `ee-config export` carries it as `own_logins` and apply merges it into the
  target's file (T19, `config.md`), so a crew retired before a move still does not
  count as a person on the new gateway. Apply only adds logins: one removed by hand
  comes back with an older bundle, so remove it on every gateway.
  A login dropped because it is in the file is not named in the run summary.
- `_after_merge` closes any `Redmine #N` the merged MR's title or description
  names, as before T8.
- Merge state for multi-repo issues is read from the forge after each merge (T15b, `multi-repo.md`); it survives a restart and a merge of another part on the other gateway (T22).

## v0.1 design

Built (T7, T8; review follow-ups T7b). Issues #26, #27. Plan:
`docs/design/v0.1.md`, tasks T7 and T8.

### Steps

A step is a background job the app runs on a schedule for one binding, under its
own role and without a model. In v0.1 the one step is `merger` (role `merger`); a
binding has at most one. Triage is a crew, not a step (`triage.md`). The step
runner is written so another step name can be added later; `triager` as a
`command` step stays possible for a deterministic triage script, but nothing in
v0.1 uses it.

Kinds:
- `command`: a command run from a checkout of the repository's default branch. The
  factory merger runs this way, and so does the e2e (plan, decision 15).
- `builtin`: the app's own merger (`ee_merger`), for repositories without a merger
  of their own.

Config fragment (full schema in `config.md`):

```yaml
steps:
  merger:
    kind: command                 # or: builtin
    run: [<core python>, factory/factory-merger.py, --once, --forge, gitlab,
          --url, "https://gitlab.stand.example", --project, ee-probe/calc,
          --token-env, FACTORY_MERGER_TOKEN]
    every_secs: 60                # min 30
    timeout_secs: 600             # max 1800
    env: {FACTORY_LOG: "1"}       # plain values only; names with TOKEN, SECRET, KEY, PASSWORD refused here
    secrets:                      # name -> role:<this step's role> or role:automation, resolved per run
      FACTORY_MERGER_TOKEN: role:merger
```

`<core python>` is the absolute path of the Python the gateway runs on, its Kiro Crew core's
(on a factory gateway `<home>-core/bin/python`), which has PyYAML; not a `python3` of the
step's `PATH` (#463, `config.md`, `steps.merger`).

### Running a `command` step

1. **Checkout.** `~/.issue-radar-ee/steps/<binding>/<step>/repo` is a clone made
   once and fetched before each run as `automation`
   (`git fetch --no-tags origin +refs/heads/<default>:refs/remotes/origin/<default>`).
   The default branch name and its head SHA are read from the forge API in the same
   run (GitLab `GET projects/:id` and `repository/branches/:name`; GitHub
   `GET repos/:o/:r` and `branches/:name`). If `origin/<default>` is not that SHA,
   the run ends `refused` with `head_mismatch`. Then
   `git worktree add --detach ../runs/<sha12> <sha>` (reused when it is clean;
   checked out again when it is not; the last 3 are kept). The step never reads an MR's source or target branch, a feature
   branch, or the local working copy of a crew.
2. **Env.** Built from nothing, not from the gateway env: `PATH` =
   `~/.issue-radar-ee/bin:/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin`, `HOME`,
   `LANG=C.UTF-8`, `TMPDIR` = a per-run directory, plus:
   `IR_EE_ROLE`, `IR_EE_BINDING`, `IR_EE_FORGE` (`gitlab`|`github`), `IR_EE_HOST`,
   `IR_EE_PROJECT`, `IR_EE_API_URL`, `IR_EE_DEFAULT_BRANCH`, `IR_EE_SHA`,
   `IR_EE_RUN_ID`; the role's token as `GITLAB_TOKEN`+`GITLAB_HOST` or
   `GH_TOKEN`+`GH_HOST`, minted with `min_valid_secs = timeout_secs + 300`; each
   `secrets` entry the same way; `env` as given. `glab`/`gh`/`git` in the step
   resolve to the shims, which pick the step's role from the cwd under
   `~/.issue-radar-ee/steps/`.
3. **Process.** `subprocess.Popen` with a list argv, cwd = the run worktree, new
   process group, stdin closed. On `timeout_secs` the group gets SIGTERM, then
   SIGKILL after 10 s; outcome `timeout`.
4. **Result.** Exit 0 → `ok`, else `failed`. stdout and stderr are kept up to 64 KB
   each (tail). If the last stdout line is a JSON object with `summary` (string) and
   optional `actions` (list of strings), they are shown in the dashboard.

### Schedule

One asyncio loop per gateway in `ee_steps.py`, ticking every 5 s on wall-clock
time (`time.time()`). A step is due when `now ≥ last_end + every_secs`. After a
machine sleep a due step runs once; missed slots are not replayed. One run per
`(binding, step)` at a time; a due step that is still running is skipped. Runs go
to the step pool (4 threads) with the role context copied. The loop starts from
`on_startup`; `ee_merger` has no loop of its own.

### Run log

`<app data>/steps/<binding>.<step>.jsonl`, one line appended per run (mode 0600).
Past 1000 runs (counted from the file itself when the gateway starts) or 8 MB it
is rotated: the last 500 runs are kept, only the newest 20 with their tails, and
at most 4 MB of them. So a log holds at most 1000 runs and about 8 MB:

```json
{"run_id": "r_8f2c", "binding": "stand-calc", "step": "merger", "kind": "command",
 "role": "merger", "login": "ee-merger", "sha": "4b1e…", "trigger": "schedule",
 "started_at": "2026-11-20T10:00:00Z", "ended_at": "2026-11-20T10:00:04Z",
 "outcome": "ok", "exit_code": 0, "summary": "merged !12", "actions": ["merged !12"],
 "stdout_tail": "…", "stderr_tail": "…"}
```

`outcome`: `ok`, `failed`, `timeout`, `refused` (with `error`: `head_mismatch`,
`credential_unreadable`, …), `skipped_busy`, `stopped` (#166: a `command` step ended
by Hard stop, summary `ended by Hard stop`, or a run whose checkout was being
prepared when Stop came, summary `not run: the factory is stopped on this gateway`).
While the factory is stopped no step runs and Run now answers 409 `gateway_stopped`. `login` is the login the role's
credential answers (cached as in `acting-as`).

Routes: `GET /steps` (per binding and step: kind, schedule, `next_due_at`,
last run), `POST /steps/run {binding, step}` (now; `409 step_busy` if running),
`GET /steps/runs?binding=&step=&limit=50&offset=0` (newest first, at most 100 per
page, no `stdout_tail`/`stderr_tail`; `next_offset` is `null` on the last page, an
offset past the end answers an empty page),
`GET /steps/runs?run_id=r_…` (that one run with its tails, from the whole log;
`404 run_not_found`). Paging reaches every run in the log.

### Built (T7)

`backend/ee_steps.py`. Facts the later tasks build on:

- Store: `<app data>/steps.json` = `{"version": 1, "bindings": {<binding>: {<step>: spec}}}`.
  `ee-config apply` writes it through `ee_steps.put_step(binding, step, spec)`
  (`create`/`update`/`noop` per step, defaults filled in before comparing), and
  `parse` adds `ee_steps.check_step`'s rules to its own. A step in the store that the
  file does not name is `unmanaged` and kept; `export` writes each binding's steps. A file that cannot be used runs
  no step at all. Step names are `merger` and `triager` only (the name is the role).
- `secrets` values are `role:<the step's own role>` or `role:automation`; never
  `role:operator` or another step's role. `env` refuses names the runner sets or
  that change how programs load (`PATH`, `HOME`, `IR_EE_*`, `GIT*`, `GH_*`,
  `LD_*`, `DYLD_*`, `PYTHON*`, ...).
- The runner's own git (init, fetch, worktree) runs the real git with
  `GIT_CONFIG_GLOBAL=/dev/null`, no system config, `core.hooksPath=/dev/null`, no
  replace objects, no redirects, only `https`, and the automation token from an
  inline credential helper scoped to the binding's host that reads it from git's
  environment. Without an automation credential the API reads and the fetch use
  the step role's own token, never the owner's login.
- `head_mismatch` covers: the fetched head is not the API's, the worktree's HEAD
  moved (a local commit), replace refs, and a worktree that is not one of the step
  repository's. Symlinks for `repo`, `repo/.git`, `runs`, `tmp` or the worktree
  are refused (`step_dir_invalid`). A worktree at the right HEAD with changed,
  untracked or ignored files, or index entries flagged
  `assume-unchanged`/`skip-worktree` (a step's cache or `.venv`, say), is removed
  and checked out again at the verified SHA before the run, and the run log says
  `"recreated": "dirty checkout"` (T7b; before, every later run was refused until
  the default branch moved, which stopped a merger). Read-only directories a step
  left (a Go module cache) are made writable first. If it still cannot be removed
  the run is `refused` and its summary names the directory. Steps run with
  `PYTHONDONTWRITEBYTECODE=1` so they do not dirty their own checkout.
- `repo/.git` is not trusted: the step's code runs as the same OS user and can
  write it. Before any fetch, the runner checks it without cleaning anything:
  `.git` must be a real directory with no link anywhere inside it, and git
  (with the runner's own environment, so no `GIT_DIR`/`GIT_COMMON_DIR`) must
  report `repo/.git` as both its `--git-dir` and its `--git-common-dir`. A
  `gitdir:` file, a symlinked `.git`, a `commondir`, or a link to another
  `objects/`, `objects/info` or `refs/` fails that check, and the whole
  repository is deleted and cloned again; if any of it cannot be deleted, the
  run is refused. No file name is chased. These `rev-parse` calls run with
  `GIT_CEILING_DIRECTORIES` set to the step directory, so they never find a
  repository above `repo/`. Otherwise it is
  cleaned in place to what git writes for an init, a fetch and detached
  worktrees (T7c):
  - `config` is written from scratch (core settings and `origin` only, so no
    filter, include, hook or worktree-config setting), with the commit graph
    switched off (`core.commitGraph` and `gc.writeCommitGraph` false);
  - every other top-level entry is removed: `commondir` (which would point git at
    another directory's config, attributes and objects), `info/`, `hooks/`, a
    `gitdir` file, and anything else that is not `HEAD`, `FETCH_HEAD`,
    `ORIG_HEAD`, `packed-refs`, `index`, `description`, `COMMIT_EDITMSG`,
    `logs/`, `objects/`, `refs/` or `worktrees/`;
  - `objects/info` keeps only `packs`: no `alternates`, and no commit graph,
    which hands git a commit's root tree without reading the commit;
  - a record under `worktrees/` whose `commondir` is not `../..`, whose `gitdir`
    is not `runs/<name>/.git`, or that holds another file, is removed with its
    worktree;
  - then git itself must report `repo/.git` as both its git directory and its
    common directory, and in the worktree, `repo/.git` as the common directory
    and `repo/.git/worktrees/<name>` as the git directory. Otherwise the run is
    refused;
  - after the checkout, `git write-tree` of the worktree's index must equal
    `<sha>^{tree}`. Otherwise it is checked out once more, then refused.

  When anything was replaced, the worktree is checked out again under the clean
  state (`"recreated": "git state reset"`). A moved HEAD is still refused first.
  What stays is limited to the same OS user running approved code, and is not
  checked:
  - the object store and refs are kept. A step can write a loose object under
    another object's name. git 2.54 rejects a forged tree (`hash mismatch`); a
    forged blob is checked out, but `git status` shows the file as changed, so
    the checkout is made again and the run is refused rather than run;
  - `git status` trusts the index's stat data, so a step that edits a tracked
    file and writes a matching index has its edit reused at the same commit.

  Only default-branch code a person approved runs in a step.
- The step's `HOME` is the real one (the shims and user-installed tools live
  there), with the owner's credentials there switched off: `GIT_CONFIG_GLOBAL` and
  `NETRC` are `/dev/null`, no system git config, and `GH_CONFIG_DIR` /
  `GLAB_CONFIG_DIR` are EE's token-free directories. So a step's git run outside its
  directory, where the shim does not see the step role, has no credential helper at
  all instead of the owner's.
- `TMPDIR` is `steps_root/<binding>/<step>/tmp/<run id>`, removed after the run, so
  the shims still see the step's directory there.
- Steps run on their own pool of 4 threads, not the gateway's default executor.
- `builtin` (T8): `ee_steps.register_builtin("merger", fn)`; `fn(StepContext)` runs
  under `acting_as(merger, binding)` with the verified worktree and returns
  `{outcome, summary, actions, error}`. It has no timeout of its own: T8 bounds its
  forge calls. Unregistered: `refused`, `builtin_unavailable`. `rules_file` must be
  a relative path inside the repository.
- `ee_steps.may_run(binding, step)` is asked before every scheduled run, by
  `POST /steps/run` (409 `merging_off` / `triage_off`, or `merger_no_account` / `triager_no_account`, #568) and by the old sweep for each
  repository (`None` for a repository with no binding). It is this gateway's switch
  for the step (T22, `config.md`, "Two gateways on one binding"), and for a binding
  also the shims (`shims_start_failed`). A run already started when the switch goes
  off finishes.
- The step loop also runs the old `ee_merger.sweep_once` every 60 s; `ee_merger`
  has no loop of its own (`start`, `stop` and `_loop` were removed in T7b). The
  sweep skips bindings whose merger step can run (`command`, or the registered
  `builtin`, T8), so a repository has exactly one merger.
- Limits: a process that leaves the step's process group (`setsid`) survives the
  timeout. Anyone who can write `~/.issue-radar-ee/steps` (the gateway's OS user,
  so also its crews) can still tamper with the checkout in ways the checks above do
  not see, for example the repository's own `.git/config`; this is attribution,
  not isolation (`identities.md`, "Limits"). A follow-up for the shim (T4's file):
  refuse, instead of using the owner's login, a call whose environment carries
  `IR_EE_ROLE=<step role>` from outside a step directory.

Checked on a test gateway against the stand GitLab (project `ee-t7/steps`,
2026-11-08): a `command` step running `glab api user` every 30 s recorded
`ee-t7-merger` and the shim line `[ee] glab ... as merger`; a local commit in the
run worktree gave `refused` / `head_mismatch`; `sleep 600 & sleep 600` with
`timeout_secs: 5` ended `timeout` with the background child gone; a gateway stopped
for 110 s (three missed slots) ran the step once at start; `POST /steps/run`
without a session or with another `Origin` got 403.

### Built-in merger (`kind: builtin`, built in T8)

`ee_merger.run_builtin(ctx)`, registered with
`ee_steps.register_builtin("merger", ...)` in `routes.py`. The step runner calls it
under `acting_as(merger, binding)` with the verified default-branch checkout. Reads
run as `automation` (as the step's role when the binding has no automation
credential, never as the owner); the merge runs as `merger`. The merger must
have an account of its own: when the role store has none for it, or it resolves to
the same credential as `automation` (the store's fallback), the run raises
`CredentialError` and is `refused`. Before
anything is read the run checks that every own account's login can be read
(`identity.own_accounts`); if one cannot, the run is `refused`
(`own_logins_unreadable`) and nothing is merged.

**Where the rule comes from (decision 16).** The rule is a file on the
repository's default branch, read from the runner's verified checkout on every
run, the way the factory merger reads `factory.yml`. A rule then changes only
through a merge request a person approves. The binding names only the file:
`merger: {kind: builtin, rules_file: .issue-radar-ee/merge.yml}`. While the file is
missing, invalid, a symlink out of the checkout or larger than 64 KB, the merger
merges nothing and reads no merge request: the run is `refused` with
`rules_missing` and the reason. Open question 1 stays as designed: our own file
below is what T8 reads; whether the binding may set a floor and what the setup
page shows are not decided.

Rule file:

```yaml
# .issue-radar-ee/merge.yml on the default branch
version: 1
merge:
  approvals: 1          # human approvals of the head commit needed, 1..20 (default 1)
  approvers: []         # logins whose approval counts; empty = the binding's humans; nobody named: nothing merged
  checks: [unit, ci/jenkins/pr-merge]   # must be success on the head SHA (default none)
  pipeline: success     # GitLab head pipeline: success (default) | not_failed (none, or finished without failing)
  method: merge         # GitHub: merge | squash | rebase; GitLab: merge (the project's merge method) | squash
  delete_branch: true   # GitLab only; GitHub uses the repository's "delete head branches" setting
```

Unknown keys, other values and a `version` other than 1 make the file invalid.

The rule file itself should be a path only a person can approve changes to
(protected by `CODEOWNERS` or the project's approval rules); the merger cannot check
that and does not try.

The step looks at up to 50 open merge requests that target the default branch.
Readiness, in order; the first failing reason goes into the run summary
(`!12: waiting for unit`, `#5: no human approval on the head commit`):

| Check | GitLab | GitHub |
|---|---|---|
| target | `target_branch` = default branch | `base.ref` = default branch |
| not draft | `draft` | `draft` |
| human approvals of the head | `GET …/approvals` `approved_by[].approved_at` not before the `created_at` of the newest `GET …/versions` entry, whose `head_commit_sha` must be the MR's `sha` (GitLab CE keeps approvals across a push and gives no SHA per approval; an approval without `approved_at` does not count) | `GET pulls/:n/reviews`: the latest `APPROVED` / `CHANGES_REQUESTED` / `DISMISSED` review per user is `APPROVED`, its `commit_id` = head SHA and its `author_association` is `OWNER`, `MEMBER` or `COLLABORATOR` (anyone may review a public repository) |
| pipeline | `head_pipeline` of the head SHA, per `pipeline`, if it counts ("Pipeline", below) | n/a |
| checks | jobs of the head pipeline (`GET pipelines/:id/jobs`), latest per `name`, plus `GET repository/commits/:sha/statuses` for names that are not jobs of that pipeline (outside CI); `allow_failure`, `skipped` and `manual` do not block | `GET commits/:sha/check-runs` (latest per name; `neutral`, `skipped` do not block) + `GET commits/:sha/statuses` (latest per context); the worse one when a name is reported both ways |
| mergeable | `detailed_merge_status` = `mergeable` | `mergeable` true and `mergeable_state` in `clean`, `unstable`, `has_hooks` |
| merge | `PUT …/merge` with `sha` = head, `should_remove_source_branch` and `squash` (true only for `method: squash`, so the MR author's own squash flag does not decide) | `PUT pulls/:n/merge` with `sha` = head and `merge_method` |

**Who counts as a person (T22).** Only a login that is named. The binding's `humans`
(`humans: [<login>, ...]` on the binding: the repository page's "Who approves merges",
`PUT /bindings/{id}/approvers`, or the ee-config file; carried by export and the bundle)
are a ceiling. The rule file's `merge.approvers` can narrow that list and never widen
it: when both name people, only the logins in both count (compared case-folded), so a
merge request that adds somebody to the rule file gives that person nothing. When the
rule file names nobody, the binding's `humans` count. When the binding names nobody
(`humans: []`), nobody counts, whatever the rule file names. When the file names
people and none of them is among the `humans`, nobody counts either; both end the
step `refused` / `no_approvers`, with a sentence that says which. One path stays as
it was before the repository page: a binding with NO `humans` key at all (set up with
`ee-config` alone; existing installs name their people only in the rule file) uses the
rule file's own list. It ends with the first change on the page or through
`PUT /bindings/{id}/approvers`, which always write the key. On such a binding a merge
request that edits the rule file can still change who approves; name the people for
the repository to close that.

`ee-config` keeps the three states apart. A binding whose config has no `humans`
line gets no `humans` key (and an existing key is left as it is); `humans: []` in
the config writes the empty list, and then nothing merges; export writes the line
for a list that is there, empty or not, and none for a missing key. Earlier
versions wrote `humans: []` for every binding without names, where it meant the
same as no key. So at the first start of this version each gateway removes
`humans: []` from its bindings once (`ee_repo_state.migrate_empty_humans`, marker
`<app data>/humans-key-migrated`): an install that names its people only in the
rule file keeps merging. An empty list written after that is one somebody chose. Each built-in run records the list it had in force
(`approvers` in the run record), and `GET /repos/state` shows it on the `approvers`
line: `rule_file_narrows` when the file narrows the people named, `warn`
`rule_file_excludes_all` when nobody is left, `rule_file_approvers` when only the file
names people. With nobody named
the merger merges nothing: the step ends `refused` with `no_approvers`, the old sweep
skips the repository and logs why, and `GET /setup/check` and binding verify report
`merger_no_humans` with the fix. An allowlist, as the factory merger's `humans`:
with two gateways on one binding, a crew account made later on the other gateway is
unknown here and must not count. As an extra layer a named login still does not
count when it is one of the app's own accounts (`own-logins.json`) or a forge bot
(GitLab `project_<n>_bot…` / `group_<n>_bot…`, GitHub `<app>[bot]`); `humans` refuses
bot names. `merger_no_humans` is reported for the old sweep at once, and for a
`builtin` step after its first run refused with `no_approvers` (the rule file is read
only by the run). A commit status
or check run posted by one of the app's own accounts is ignored, so a crew cannot
make a check green by posting a status itself; on GitLab a status never overrides
a job of the head pipeline with the same name.

**Pipeline (GitLab, T7b).** A commit status joins the head commit's pipeline or,
when there is none, creates one with `source: external`; either way the posted
state becomes the pipeline's status. Checked on the stand (GitLab 19.5 CE,
`ee-probe/calc`, 2026-11-08): `ee-crew-alpha` pushed `[skip ci]` (GitLab made
`skipped` pipelines with no job), posted `success`, and the merge request's
`head_pipeline` read `success`; with no CI file the same status made an
`external` pipeline. So:

- a head pipeline counts when its `source` is `push`, `merge_request_event`,
  `schedule` or `external_pull_request_event` (the repository's CI, whoever
  pushed), or, for any other source (`external`, `api`, `web`, `trigger`, ...),
  when its `user` is not one of the app's accounts. An answer without `source`, or
  without the user where one is needed, does not count. A head pipeline that does
  not count blocks under both rules (`waiting for a pipeline that a push or a
  person started`); it never reads as "no pipeline";
- a counted head pipeline must show CI work: a job or a bridge (trigger job) of
  that pipeline (`GET pipelines/:id/jobs` and `/bridges`, which list no commit
  statuses), or, for an `external` pipeline (outside CI such as Jenkins with no
  CI file in the repository), a status in it that no app account posted. With
  none: `no CI job ran on the head commit (CI skipped)`, under both rules;
- under `pipeline: success` that CI work must include one success
  (`no CI job succeeded on the head commit`);
- with `not_failed`, no head pipeline at all (a project without CI) still passes;
  statuses posted by the app's accounts never count as checks.

An outside CI whose first status on a head comes after a crew's own status gets
the crew's `external` pipeline, which does not count: that merge request waits
until the next push. A crew can still set variables on a push pipeline
(`git push -o ci.variable=...`), which the diff does not show; as with CI from the
branch ("Limits"), the pipeline gate protects against mistakes, not against a
crew that tries.

`git push -o ci.skip` skips only the push pipeline; the merge-request pipeline
still runs the jobs (stand, `!5`).

Every name in `checks` must be `success`; a name the forge does not report is
`waiting for <name>`, never a pass. Any other check or status reported for the head
that failed blocks the merge too (`check ci/jenkins/pr-merge failed`), and one that
is still running is waited for. A push between the check and the merge makes the
forge refuse the pinned SHA (GitLab 409, GitHub 409); the run notes
`not merged` and tries again next time. On GitHub the merger role is a GitHub App
with the permissions of the one table (`identities.md`, "What each role may read
and write"). The default-branch ruleset lets it bypass only on a repository
without the code-host approval gate; with the gate the merger must not be able to
bypass the rule (`config.md`, row `enforced`). `POST /bindings/{id}/verify` cannot
read rulesets without admin and reports that as `unverified`.

The step's outcome is `ok` with a summary of what it merged and why each other
merge request waits; `actions` lists the merges.

With `steps.merger.kind: command` the built-in merger does not run on that binding;
the repository's own merger applies its own rules (for example `factory.yml`).

Multi-repo completion (`multi-repo.md`) is read from the forge after each merge (T15b).

### The factory merger as a step

The factory merger (`kirocrew-factory-installer`, `merger/`) is the first `command`
step and the one the e2e runs on the stand: deterministic, GitLab and GitHub, rules
from `factory.yml` on the default branch. Two installer changes are in v0.1 for this
(plan, tasks I1 and I2): the merger lives in the repository's `factory/` and gets a
command-line entry next to its cron `run(ctx)` that reads the token from the
variable `--token-env` names; and the GitLab CI template stops taking scripts from a
feature branch.

### The merger's report (issue #79, slice 1)

A merger says what it did in fields, and the app's screens read those fields from any
merger. They parse no sentence. A `command` merger (the factory's, a file in the
repository) writes `report` as a key of its last output line, next to `summary` and
`actions`; the built-in merger writes the same `report` in its result. The step runner
keeps it, cleaned, in the run record. One module reads it: `backend/ee_merger_report.py`.

```json
{"version": 1, "default_branch": "main",
 "waiting": [{"number": 20, "head": "<full sha>", "target": "main", "reason": "approval",
              "url": "https://...", "title": "..."}],
 "merged":  [{"number": 18, "head": "<full sha>", "target": "feature/glossary",
              "merge_commit": "<sha or null>", "closes": [25], "by": "<login>",
              "at": "2026-11-12T03:49:17Z"}],
 "blocked": [{"number": 21, "head": "<full sha>", "target": "main", "kind": "infra",
              "text": "check not green: ...", "url": "https://...", "title": "..."}]}
```

- `waiting`: every open change the run looked at that is ready in every respect except a
  person's approval. `reason` is `approval` in version 1; an entry with another reason is
  ignored by the readers. The built-in merger lists a change when its verdict is the
  approvals one and the same checks pass with the approvals left out.
- `merged`: every change the run merged, the branch it went INTO, and the issues it
  closed (`closes`; the built-in merger fills it for the steps of a design).
- `blocked` (#100): every open change the run refused for a reason no crew can clear.
  `kind` is `infra` (every review job that did not pass ended as an infra failure twice on
  this head, and none passed), `forge` (every rule held and the forge refused the merge with
  401, 403, 405, 406 or 422; a 409, 429 or 5xx is retried on the next tick and not listed) or
  `setup` (read, not yet written by any merger). `text` is the refusal the merger posted. A
  kind the reader does not know is left out; a report without `blocked` reads as an empty list.
- `waiting` and `merged` are there and may be empty. A run that was refused or failed is not
  read, whatever it wrote.

| Screen | Reads |
|---|---|
| Needs-you list, row "Approve" | `waiting` of the newest of the last five runs that ended well |
| Needs-you list, row "Fix", and the bell (`needs-you.md`) | `blocked` of the same run, at the head of the cached list |
| Overview, "merged" | `merged` of the runs that ended well, over the run log, each merge once |
| A design's steps: "Merged", the design "built", the row "All n steps are built" | `merged` whose `target` is the design's branch and whose `closes` names a step; also, from the closed-list cache and not from a report, a merge request merged into the design's branch that names the step (#124) |

What a report says of a design is written to `designs/<binding>/<n>.merged.json` when the
run is recorded (`ee_merger_report.keep`), so it outlives the run log and a restart. The
built-in merger still writes that file itself as before; both write the same thing.

`merger_report` in `GET /needs-you`, `GET /needs-you/numbers` and a handed-over design's
view says what the newest run that ended well gave:

| Value | Meaning | The page |
|---|---|---|
| `ok` | a version-1 report | rows and counts from it |
| `none` | a `command` merger's run without a report | "the merger does not report" where it would show a zero it did not read, an empty list, or "Closed without a merge" |
| `unknown_version` | a report of a version this build does not know | the same |
| `words` | a record of the built-in merger from before it reported, or of the old sweep | read from its words, as before |
| `failed` | the merger ran and none of its last five runs ended well | the Stopped row says why |
| `no_runs` | no run recorded | nothing |

Limits:
- A report is what a merger SAYS. It decides what a screen shows and nothing else: the
  Approve route, the hand-over and the built-in merger each ask the forge themselves. A
  `command` merger's file comes from the repository's default branch, so whoever can
  change that file can make a row or a "built" appear. They cannot make a merge. The same
  holds for whoever writes the title or body of a merge request that merges into a design's
  branch, also after the merge: naming a step there makes it read "Merged", and with every
  step the design "built" and its row "All n steps are built" (#124).
- An entry that is not of the shape above is left out; text is one line, a `url` only a
  plain `https` address. 100 entries of each list are kept per run. A report's `title` and
  `url` are kept and shown nowhere: a row's title and address are the cached list's.
- The built-in merger lists a change as waiting also when the forge's own approval rule is
  all that holds it (GitLab `not_approved`, GitHub `blocked`).
- A `command` step's last output line is read from the last 64 KB of its output. A line
  longer than that loses `summary`, `actions` and `report` together.
- A report has no age of its own: five failed runs in a row (five minutes) end it.
- A report is in every run record, so a merger that lists many waiting changes every
  minute fills the run log sooner (it is rotated at 8 MB).

### Own logins when a token stops working (T15b)

The merger reads the login of every account the role store maps, so that no app
account's approval counts as a person's, and merges nothing while one cannot be
read. `own-logins.json` keeps, next to `hosts` (every login ever read), `refs`:
credential reference -> the login last read for it, written by every merger run and
by `POST /bindings/{id}/verify`. When an account's login cannot be read (a retired
crew whose token was revoked: the forge answers 401), the merger uses the login
recorded for its reference, goes on and says so in the run's summary; with none
recorded, or on any other failure (a timeout, a 5xx), it still merges nothing. A new
secret or source for a reference (`PUT /credentials/{ref}`, `POST
/credentials/{ref}/secret`) forgets its recorded login, since it may name another
account now; a secret changed outside the app (a hand-edited `secrets.yaml`) is not
seen, which is safe only because a recorded login is used for a rejected token alone. Verify reports a
retired crew's credential problem as a warning (`retired: true`), not a problem. A
bundle (`ee-config export`) carries `hosts` only; the target's first verify (at
`ee-config apply`) records its own `refs`. Limit: a retired crew whose token was
already revoked before the move has no recorded login on the target, so the
target's merger merges nothing on that host until the crew's mapping is removed
(`PUT /bindings/{id}` without it) or `refs` travel in the bundle (follow-up).

## The branch of a handed-over design (issues plan H3)

The built-in merger merges into the default branch only, with one addition: the
feature branch of a design a person handed over (`identities.md`, "The
hand-over"). The parts of the design are merge requests into that branch, and
they merge there **on green checks, with no approval**. The last merge request,
from the feature branch into the default branch, is judged like any other: a
named person's approval on its head commit.

**Which branches.** After the default branch, each run looks at the design
records of the binding that say "handed over". A record is a file an agent can
write, so it only says where to look. A branch is swept only when all of these
hold, each read from the forge in that run:

- its name is `feature/<slug>` and it is not the default branch;
- no branch protection covers it (wildcards are matched by the merger), and the
  forge could say so. A read that fails counts as "protected";
- the designed issue is open and carries the hand-over note: its first line is
  "Handed over to the factory.", it names exactly this branch, its author is one
  of the binding's `humans` and none of the app's own accounts, and it was not
  edited since it was written (a forge keeps the first author on a comment
  somebody else edited). A system note never counts. On GitLab "edited" is the
  note's `lastEditedBy`, read over GraphQL: a note's `updated_at` also moves
  when somebody reacts to it, replies in its thread or resolves the thread
  (seen live on a 19.5), so the two times cannot tell an edit. A reaction or a
  reply leaves the hand-over in force. Seen live: once the account that edited
  is deleted, `lastEditedBy` is the Ghost user, not null, and an editor from a
  private group the reading account is not in is shown as well; only a
  Maintainer or an Owner can edit another person's note (a Developer is
  refused). Not tried: an editor an administrator hid or blocked. On GitHub the
  comments are read over GraphQL too, by the app's read account, and "edited"
  is any of the four edit fields GitHub's schema gives a comment:
  `lastEditedAt`, `editor`, `includesCreatedEdit` and `userContentEdits`. The
  REST comment has only two times, in whole seconds, and an account with
  Issues: write (every crew's App) can rewrite anybody's comment: a rewrite in
  the second the comment was made left the two times equal. A field that is
  missing, an answer with errors (also next to data), a part that is missing
  or more than 20 pages of comments merge nothing. Seen on public comments: an
  edited one has all four fields set, and one edited by an account that no
  longer exists keeps `lastEditedAt`. The author counts only when GitHub says
  it is a `User`: GraphQL gives a bot's login without `[bot]`, so an App named
  like a person is not that person. A comment somebody hid (minimized) stays in
  force: hiding changes none of its text. Not verified live: what an edit by an
  App leaves in these fields, and the read with an App's installation token.
- the branch still contains the commit that note names (`(commit <full id>)`
  on its `Design:` line; the hand-over writes the whole id, 40 characters, or
  64 in a SHA-256 repository). The merger reads the branch's head with the
  forge's branch call (so a tag of the same name cannot answer for it), and
  then asks the forge what that head and the note's commit have in common, by
  their two full ids: it must be the note's commit. No call is made with a
  shortened id or with the branch's bare name, and a note with a shortened id
  does not count (none exists: nothing was released with one). A branch made
  again under the same name from other history is not the one the person
  handed over; one made again from that commit, or from a commit that contains
  it, still counts. The check is made once per run, before the merge requests
  are read: a branch replaced in the seconds after it is merged into once. A
  note with no such commit, or with two, and a forge that cannot say, count
  as no.

Otherwise the run notes why (`design #7: no hand-over note by a named person
for feature/x …`) and merges nothing there. A merge request into any other
branch is never looked at. At most 20 branches per run.

**Who merges a part, so that nothing can land on the default branch.** The
author of a merge request can change its target at any moment, also between the
merger's read and its merge call, and a merge call names no target. A part is
therefore never merged by an account that could merge into the default branch:

- GitLab: parts are merged by the **automation** account, and only when the
  forge itself keeps that account out of the default branch: the default branch
  is protected, merging into it is allowed to Maintainers or above only (no
  account or group named one by one), and automation is below Maintainer on the
  project. Each of these is read in the run; if one cannot be read or does not
  hold, no part is merged and the run says which (`steps of handed-over designs
  are not merged: …`). A part retargeted to the default branch is then refused
  by GitLab itself. A repository without an automation account merges no parts.
- GitHub: parts are merged by the merger through `POST /repos/{o}/{r}/merges`
  with `base` = the feature branch and `head` = the checked commit, never
  through the pull request's own merge call. Whatever the pull request's base
  says by then, the commit lands on the feature branch or nowhere. It is always
  a merge commit (`method` applies to the default branch only).

**The rule for a part** is the repository's rule (`.issue-radar-ee/merge.yml` on
the default branch) with three changes:

- `approvals: 0`;
- `pipeline: success`, whatever the file says: without an approval a pipeline
  that merely did not fail is not enough (GitLab). On GitHub at least one check
  must have succeeded on the head commit;
- the checks of the new key `feature_checks: [name]` are required as well as
  `checks` (for example the review statuses a factory posts). As for `checks`,
  a status posted by one of the app's own accounts does not count, so these
  must come from CI or from an account that is not a crew's.

**A part that changes a gate path needs a person.** The gate paths are
`.gitlab-ci.yml`, `.github/`, `.gitlab/`, `.issue-radar-ee/`, `factory.yml`,
`factory/`, `.kcfactory/` and the rule file. The repository's own rule, approvals included,
applies:

- to a part whose changes, at the commit that would be merged, touch one of
  them (GitLab: the merge request's version with that head; GitHub: the
  comparison of the feature branch with that commit). A list that cannot be
  read, or has 100 entries or more, counts as a gate change;
- to every part of a feature branch that itself differs from the default branch
  in one of them. A crew can push to an unprotected branch directly, and a
  part's own changes would not show that.

**After a part is merged** the merger closes the part issues its title or
description names (`Fixes #N`), because a forge closes them itself only on a
merge into the default branch. Only the issues the person's hand-over note
lists as steps are closed; whatever else the text names is left alone. An issue
that cannot be closed is noted and the merge stands. The tracker (Redmine) is
not told about a part.

The run's line for such a merge reads `merged g/p!5 (into feature/x, a step of
#7; green checks, no approval; closes #101)`, or `…; approved by <login>; …`
for a part that needed a person.

**Limits.**

- What "green" means on a feature branch is decided by the CI of that branch.
  The gate paths cover the usual CI and merge files; a repository whose CI file
  lives elsewhere (`ci_config_path`), includes other local files, or runs
  scripts of the repository (a Makefile, a test runner's config) lets a crew
  change those without a gate change being seen. Only the last approval, on the
  merge request into the default branch, protects the default branch.
- The old sweep (a binding without a merger step) merges into the default
  branch only.
- On GitLab a part is merged with the repository's `method` through the merge
  request; on GitHub always as a merge commit.
- The account that merges parts needs the right to close issues (GitHub: the
  merger's Issues permission); without it the merge still happens and the
  summary says the step was not closed.
- A failure anywhere in this part of the run is noted and does not lose what
  the default branch's sweep merged.
- Not tried on a live GitLab or GitHub: that GitLab refuses a Developer's merge
  into a branch protected for Maintainers, that a merge request counts as
  merged after its target was changed back, `POST /merges` on GitHub and that a
  pull request shows as merged after it, and the `created_at`/`updated_at` of an
  edited comment.
