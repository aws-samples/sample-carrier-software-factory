# Triage

Classifying new issues by a crew instead of a separate cron script.

## Upstream

A crew cannot do triage:
- scope (CrewEditor, "Scoped to any open issue") can only say "has label X"; "has no label X" cannot be expressed;
- scope is advisory prompt text: `crew_runtime_prompt.py` says no backend code filters on it, the crew self-applies it, so it is not a gate;
- the crew brief forbids writing taxonomy labels (only its own claim label and `needs-human`); it is aimed at foreign OSS repos and cannot be lifted for your own repo.

The built-in auto-triage pipeline (Scan → Triage → Dispatch → Implement → Verify → Cleanup, `src/kiro_crew/docs/issue-radar-pipeline.md`) is GitHub-only: its data is keyed by owner/repo with no forge, and on GitLab it misreads. On the workshop stand triage is a separate cron script; a participant asked about it in team GitLab #6 ("T2: why is this not a crew again?").

## EE

- Scope is a code-level filter: recording work on an out-of-scope issue (`PUT /crew/work`) returns 409 `out_of_scope`. The check reads the crew from the project's own data root (`routes._st`), so it holds on GitLab too; before #305 it read a GitLab project's crew from the GitHub tree, found none and refused nothing. The crew's prompt puts "all of" before a scope of several rows. Scope supports negation and prefixes: `!tier::*` means "not classified yet". A scope of plain labels needs all of them on the issue. Since #147 a scope is a flat list of conditions with AND or OR between neighbours, the way a Factorio train schedule reads its wait conditions: the entry `||` on its own is an OR, rows with nothing between them are joined by AND, and AND binds tighter, so `a, b, ||, c` takes an issue with `c` and one with `a` and `b`, not one with only `a` (`config.md`, "Scope"). One crew covers two tiers with `tier:T1, ||, tier:T2`. Before #147 one entry could hold alternatives instead, stored as `tier:T1 || tier:T2` (#47); such an entry is still read where it stands, inside its block. `ee-config apply` stores the form before #147 wherever it says the same (#154, `crew_scope.to_stored`), so a roll back to a release before #147, which reads `||` as a label, does not switch a crew off; both forms live in the store (`config.md`, "Scope"). Since #381 a scope is a tree: the entries `(` and `)` bracket a group, groups nest to any depth, and the crew editor stores the tree as entered (in the form before #147 when that says it as entered, `crew_scope.entries`). One function decides (`crew_scope.allows`, behind `crew_routes.scope_allows`): the watcher's new-issue wakes and mention routing (`crew_runtime._in_scope`), `PUT /crew/work`, the crew's prompt text, and on the pages `ee/scope.ts`, its copy for the crew editor, the crew list's words and the merger screen. So a `!tier::*` triage crew is woken for an untiered issue. Before T15 these two used a literal match: a negated scope woke nothing, and a crew with several plain labels was woken when the issue had any one of them.
- **Free hands** (#512, `ee_coverage.py`, `GET /crews/coverage?owner&repo[&provider&host]`, owner only, local files only): the Overview's panel of which kinds of issue this gateway's crews take (`ui.md`, "Free hands, by kind of issue"). It reads this gateway's crews that are not retired, the open issues of the list the app keeps, and the claim label; no label, family or tier name is in its code. A crew is running when it is enabled, not draining and not held by this gateway's switches or Stop (`ee_gateway.drain_reason`, `ee_gateway.crew_off_reason`); any other crew gives no hands. Every scope is read as its blocks (`crew_scope.to_rows`); a scope it cannot flatten gives no row and is listed with `too_long`; an empty scope is one block, "any open issue". A family is a label's text up to its last `::`; the families are the ones the scopes name, and the default cut is the one most crews name, a tie to the first by name; with no family only the kinds of their own are rows. For the chosen family there is one row per label of it that a scope names or an open issue carries, and one "no `<family>` label". A block belongs to a row when it names the family and does not rule the row's label out, or when it names no label of the family and every label it requires is required by some block that names the family (a remark block); any other block is a kind of its own, one row per distinct block. An open issue is counted in one row: the first kind of its own that takes it, else the row of its family label (the first by name), else "no `<family>` label". Waiting: not claimed and in a running crew's scope (`crew_scope.allows`); No crew: not claimed and in none; In progress: claimed. The main answer of a row is, among the blocks that require the row's label, the set of required labels that the most running crews accept (fewest labels on a tie); with no such block, the remark block with the fewest labels ("Only as an extra"); with no block, "Nobody takes it"; otherwise "Hands free" when its crews have a free slot, else "Hands busy". Each other answer is an exception line: "without" the main answer's labels it lacks, naming its crews, or "with" its extra labels, naming the crews it adds. The issue's mockup counted an issue in every kind of its own that takes it; the route counts it once.
- Repository setting `crew_writable_labels`: labels a crew may write in addition to claim and needs-human. Editable in the EE settings (`ui.md`).
  On a factory repository the tier labels are not taken from it (#138): on every turn
  `crew_runtime_prompt.writable_labels` takes the tier labels the last step run read from
  `factory.yml` (the repository facts, `auto` and `design`), plus `factory::for_triage`. A tier
  added to `factory.yml` is writable at the next step run, one removed is not; the setting's
  `tier::*` entries are ignored there, and its other labels stay.

## Verified (stand, 2026-10-22)

Crew Triage with scope `!tier::*` and the right to write `tier::1..3`, woken with Wake now, read both open `ee/service` issues, set `tier::1` on each with a one-line reason, as `ee-crew-triage`. Crew Alpha got scope `tier::1`. No cron triager.

## Limits

- The label rights are per repository, not per role: every crew on the repo may write the listed labels.
- The label table the triage crew applies lives in its prompt.

## v0.1 design

Built in T17 (`backend/ee_triage.py`, the hook in `crew_runtime_prompt.build_snapshot`,
`ee_steps.read_default_branch_file`, the triage crew keys in `ee_config.py`). Issue
#26. Plan: `docs/design/v0.1.md`, decision 11, task T17.

The `triager` role labels new issues. It has its own forge account, so the merger
and the people reading the issue can tell the triager's tier from the crew's.

### The triager is a triage crew with its prompt on the default branch

As in the factory, triage is done by a model following a prompt
(`templates/triage-prompt.md` in the installer, filled for the repository). In EE it
is a crew of the binding with `role: triager`:

```yaml
settings:
  crew_writable_labels: ["tier::1", "tier::2", "tier::3", "tier::4"]   # per repository; a crew has no such key
crews:
  - name: Triage
    role: triager                  # forge account = the binding's triager credential
    scope: "!tier::*"              # only issues with no tier yet
    prompt_file: factory/triage-prompt.md
```

- **Account.** The crew acts under `roles.triager`, not a credential of its own;
  `roles.json` maps the crew's id to that credential, and the shims find it the
  same way as for any crew (`identities.md`).
- **Prompt from the default branch only.** Every time the app composes the crew's
  turn prompt (launch, every wake, a refresh after `ee-config apply`) it reads
  `prompt_file` at the head the forge reports for the default branch, through the
  step runner's checkout for the binding's `triager` step
  (`steps_root/<binding>/triager`; same fetch, `head_mismatch` and clean-tree
  checks as a step, `merger.md`; never while a `triager` step runs). The text is
  taken from the verified commit's tree, not from the file system, so a symlink, a
  local edit or another branch cannot supply it. Only a regular UTF-8 file of at
  most 32 KiB is read. The text becomes the crew's operator prompt in place of
  `extra_prompt`, headed with the path and the commit it came from. A change to the
  file on any other branch has no effect until it is merged.
- **Waiting for the checkout** (#540). A read that meets the `triager` step's
  directory in use (`busy`: the step runs, or makes the checkout, as on a crew's first
  turn right after the binding) or a fetch that fails (`git_failed`) is asked again every
  5 s for up to two minutes (`READ_WAIT_SECS`), so the turn starts once the file is read.
- **When it cannot be read**, the turn's operator prompt tells the crew to do
  nothing. A forge or network error, an expired sign-in (`sign_in_required`: the
  person's session or SSH key for the forge, which lapses daily and ends when they sign in
  again), the `triager` step holding the checkout
  past the wait above, or a default branch that moved during two reads in a row
  (`head_moved`; one move, such as the merger merging between the API read and
  the fetch, is read again at once) ends there: the next wake reads the file
  again. That text says why in plain words (`REASONS` of `ee_triage.py`, with the code),
  that the next wake reads it again, and asks the crew to say both in its answer. Until a
  later turn reads the file, the crew's row on the Crews page shows the reason in short
  (`ROW_REASONS`, `triage_note` of `GET /crews`, from `<app data>/triage-notes.json`), on up to
  two lines; a pause for a lasting failure (below), or the crew no longer being a triage crew,
  drops it too. A person's pause keeps it: the row shows the pause reason meanwhile. Every failed read,
  of any code, is one line in `<app data>/triage-prompt.log` (time, crew, code and detail;
  kept under 256 KiB), which the crew's text names. Any other
  failure (file missing, too large, not a regular UTF-8 file, `head_mismatch`, a
  refused credential, a binding that is not the crew's repository) also pauses the
  crew with the reason `triage prompt not read: <code>: <detail>`, which the crew
  page shows, and the wake's own liveness re-read then drops the turn. A person
  resumes the crew after the fix; `ee-config apply` does not, because it only
  undoes its own pause.
- **Store.** `<app data>/triage-crews.json` maps a crew id to its binding and
  `prompt_file`; only reconcile writes it. The crew record's own `extra_prompt` is a
  fixed "do nothing" text, so a triage crew whose entry cannot be read still does
  nothing.
- **Account check.** Binding verify reports `role_too_privileged` for a named
  triager, and for a triage crew's own mapping, with access level 30 (Developer,
  can push and merge) or more; the triager needs Reporter (20). Reconcile leaves a
  triage crew paused while either is flagged. A GitHub App triager is read from
  the permissions GitHub issued its token with (`config.md`, "GitHub levels"):
  `issues: write` and no `contents: write`. Only when GitHub sent none does verify
  warn `unverified` for it and for the triage crew.
- **Outside its directories** the triage crew's chat is still the triage crew, told by
  its chat id (#379, `identities.md`), as for every crew; a subagent of it there is refused
  where the person's credential would be used (a connected repository).
- **Scope** stays the code-level filter that exists today (`!tier::*`). With the
  factory's request for a new triage (#88) it is "no tier yet, or the label
  `factory::for_triage`": `["!tier::*", "||", "factory::for_triage"]` in a config
  (with `scope.mode: own`, #535: `[factory, "!tier::*", "||", factory, "factory::for_triage"]`,
  the scope label in each block, and so from the factory's merger plan and "Triages here" too),
  and from the factory's merger plan and "Triages here" (#708, `merger.md`) `!<label>` for each tier label,
  then `||`, then `factory::for_triage` (#147; before it, one
  `!<label> || factory::for_triage` entry per tier label, which reads the same). The crew then also takes a tiered issue a person
  asked to triage again, and `factory::for_triage` is in `crew_writable_labels`
  so it may take the label off. The rule put before every triage prompt
  (`ee_triage.TWO_GATEWAYS`, `config.md`) leaves such an issue alone only for a
  triage comment newer than that label. A crew made before #88 keeps the old
  scope until its binding is applied again.
- **Labels.** The factory merger counts a first tier only from the account
  `factory.yml` lists as `triager`; the seeded `factory.yml` on the stand names
  the bot of the triager's group access token (T9).

This is what the e2e runs (plan, T15): the triage crew labels each new issue as
the triager's bot, quoting the documented line a T1 restores, and crew Alpha (scope
`tier::1`) takes it from there.

### When the triager cannot decide

A triager that cannot choose a tier sets no tier. It puts the repository's
needs-human label on the issue and posts one comment whose first line is the
reason, in one sentence ("Unclear whether this is a bug or a feature request").
The app shows that line to the person as "Triage could not decide a tier", with
two actions (`needs-human.md`, "Answer and Set the tier"); a reason the app cut
(it ends with "…") is followed by "The triager left it for a person." as a sentence
of its own (#123). The person sets the
tier, or asks the reporter and leaves the issue waiting. The triage prompt of the
repository says this; a crew may always write the needs-human label.

### Not used in v0.1

A deterministic triage script as a `command` step under the `triager` role remains
possible with the step runner, but no binding in v0.1 and no test uses it.

### Limits that stay

- The label rights are still per repository (`crew_writable_labels`), not per role.
- An idle-timer turn sends the loop's stored message, which is the prompt of the
  last launch, wake or refresh. A merged prompt change reaches the crew at its next
  wake (a signal or Wake now), not at the next idle-timer turn.
- Each prompt composition fetches the default branch once: one forge read and one
  `git fetch` per wake of a triage crew.
- The default branch is assumed protected (only a merge a person approves changes
  it). Verify warns `branch_unprotected` for the merger role; nothing else checks it.

### Verified (T17, stand, 2026-11-08)

Test gateway on the #17015 core without core patches, app from `task/t17`, its own
`HOME` (so `~/.issue-radar-ee` is its own), stand GitLab users
`ee-t17-operator` (40), `ee-t17-automation` (30), `ee-t17-triager` (20),
`ee-t17-merger` (40), project `ee-t17/calc` with `factory/triage-prompt.md` (v1) on
`main`, config with one `role: triager` crew (`scope: "!tier::*"`):
- apply created the triage crew mapped to `t17-triager`; verify had no problems;
  `GET /acting-as` showed `triage` and the crew's row as `ee-t17-triager`; a plan
  of `ee-config export` was all `noop`, with the crew exported as `role: triager`
  and its `prompt_file`;
- woken, the crew was told "version 1" from `33f981f2c974` and labelled issue #1
  `tier::1` with a "Triage v1" comment, both as `ee-t17-triager`;
- prompt v2 on branch `prompt-v2` with an open MR: on the next wake the crew was
  still told v1 at `33f981f2c974` and commented "Triage v1" on issue #2;
- after the MR was merged (`5aca3364f7d3`), the next wake told it v2 from that
  commit, and it commented on issue #3 in the v2 format;
- a config pointing `prompt_file` at a missing file: the refresh after apply paused
  the crew with `triage prompt not read: file_missing: ...`, and Wake now started
  no turn;
- no token value appeared in any file of the gateway home.
