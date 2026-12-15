# Remove an added gateway, a repository, or the whole factory (operation D)

- Status: accepted on 2026-11-20. Its steps were filed as #201 to #205; all five are merged
  into `beta/v0.2`. This text is a rewrite of the accepted design for two
  readers, the owner and the builders (#224). The rewrite changed no decision, step, check or name.
  As the owner answered for operation B on !296, the behaviours the build added are stated where
  their part is described, each marked "(added while it was built, #N)".
- Short design (T3, a behaviour change). Part of #94. Its steps merge into `beta/v0.2`.
- Builds on `docs/designs/factory-lifecycle.md` (shorthand `L`), "Operation D", which holds the
  statement and the fixed rules, and on `docs/designs/gateway-stop.md` (shorthand `GS`), Stop,
  Hard stop and Resume.
- Path shorthands: `EE/` is `apps/issue-radar-ee/`, `B/` is
  `EE/src/kirocrew_ee/issue_radar/backend/`, `S/` is `skills/kirocrew-factory/`.
- Code read on `origin/beta/v0.2` at `89bc40f8` (2026-11-21). The accepted text was read at
  `1ce9c04e`. The file and line facts are in "Code references"; the text points at them as
  (ref 3).

## Summary

The person runs a factory: one or more gateways that work one or more repositories. They want
part of it, or all of it, gone. They say one of three sentences to an agent.

- **D1, an added gateway**: "remove the factory gateway <home>". The factory keeps working on the
  first gateway.
- **D2, one repository**: "remove the factory from <repository>". The factory gateway keeps
  serving its other repositories.
- **D3, everything**: "remove the factory". D1 for every added gateway, D2 for every repository,
  then the main gateway with its core, login service and shims.

What happens, in each case:

1. The agent reads what there is and shows one plan: what goes, what stays and why, and what the
   person must delete themselves.
2. The person answers yes in writing. Nothing changes before that.
3. The agent stops all running work on each gateway it touches: an added gateway it removes (D1)
   by Drain, which lets its crews finish the issues they hold; every other gateway by Hard stop.
4. For each repository: the radar (the app that runs the crews) forgets it, a merge request takes the factory's files out of the
   repository, and the agent undoes what the factory set up on the code host.
5. The agent deletes each gateway it removes from the machine.
6. The agent reports what was removed, what was refused and the person's list.

What the person ends up with:

- After D3, nothing of the factory runs on the machine. The own gateway and the installer bundle
  folder are untouched.
- Each repository says in `.kcfactory/REMOVED.md` what was left in it and why (milestone 10746).
- The default branch is still protected.
- A list of the accounts, Apps and tokens only the person can delete, with the page for each.
- A later install into the same place starts clean.

```mermaid
sequenceDiagram
  actor P as The person
  participant A as The agent
  participant G as Factory gateway
  participant R as Repository
  participant F as Code host
  P->>A: remove the factory from <repository>
  A->>G: ee-config export, tools/remove.py --check
  A->>F: read labels, CI keys, open merge requests
  A->>P: the plan and the person's list
  P->>A: yes, remove it
  A->>G: hard-stop, ee-config remove <binding>, resume
  A->>R: tools/remove.py on a branch, one merge request
  P->>R: merge it by hand
  A->>F: delete CI keys, labels; revoke the tokens the app made
  A->>P: report and the person's list
```

## Motivation

Before this design, a factory could be made but not taken away cleanly.

1. **The machine side was built.** `install.sh uninstall --home DIR [--purge] [--yes]` stops a
   factory gateway's login service, waits until no process of that home runs, and with `--purge`
   deletes the home, its core and its registry line (ref 1 to ref 4). No test installed again into
   a purged home.
2. **The radar never deletes.** `ee-config` had `plan`, `apply`, `export` and `gateway`, and
   apply "never deletes" (ref 5, ref 6). The parts existed only as separate routes: retire a crew,
   delete a binding, disconnect a repository, remove an account (ref 7 to ref 10). A step could not
   be deleted through a route (ref 11). So the person had to know which pieces to remove, in which
   order.
3. **A retired crew keeps its claims.** Only a crew releases its own claim; another crew takes a
   stale one after 48 hours (ref 12). Removing a repository by hand left its issues looking taken
   for two days.
4. **Nothing removed the repository part**: the installed copy and its record `PACKAGE`,
   `factory.yml`, the CI entry, the `AGENTS.md` section, two prompts and a merge request template
   (ref 13 to ref 15).
5. **Nothing removed the code host side**: the CI keys, tokens, labels and rules that go-live and
   onboard set up (ref 16).
6. **Stop was not in `beta/v0.2` yet** (#97, #166). Without it, work could run while the rules
   went away.

The person was left with a half-removed factory: a merger that might still merge, crews whose
claims held issues, CI keys that still worked, and no record of what was left in the repository.

## Goals

1. One sentence to an agent removes an added gateway, one repository, or everything.
2. The person sees the whole plan, and their own list, before anything changes.
3. No crew, triager or merger runs while the factory's rules go.
4. A removed repository holds a record of what was removed and what was left on purpose.
5. The default branch stays protected.
6. After a removal, a new install into the same home, port and repository starts clean.
7. A trial proves all of the above on GitLab and on GitHub.

## Non-goals

1. Redmine, Bitbucket, TeamCity, Jira (decision 10 of `L`).
2. Removing Issue Radar EE from the own gateway: `EE/INSTALL.md` keeps its by-hand list
   (ref 33).
3. A process a crew left outside the gateway's process group on macOS (`GS`, "Known gaps"); on
   Linux `uninstall` finds it by its environment (ref 3).
4. Deleting the repository itself: the person does that on the code host.
5. Deleting accounts, Apps or a person's own token: the person does that (decision 7).

## Terms

- **Own gateway**: the person's everyday Kiro Crew gateway. Its agent talks to the person.
- **Factory gateway**: a gateway made by `install.sh factory`, with its own home, port, core and
  login service. It runs the crews, the triager and the merger.
- **Main gateway**: the factory gateway whose `ee-config gateway` shows the merger on.
  **Added gateway**: another factory gateway on the same repositories (operation C); its triager
  and merger are off.
- **Home**: a factory gateway's folder. **Core**: the Kiro Crew installation it runs on.
  **Login service**: the launchd or systemd entry that starts it. **Shims**: its helper programs
  in `~/.issue-radar-ee/bin`.
- **Crew**: an agent of the radar that works issues of one repository. **Claim**: the label
  `crew: in progress` plus the crew's comment that says it is on an issue.
- **Triager**: sorts new issues into tiers. **Merger**: merges merge requests that pass the rules.
- **Factory Costs**: the factory gateway's second app, a page of what each task cost. Since #319
  it reads the repositories the radar serves, with no token of its own. **Its older settings**:
  what a release before #319 kept for it: `forge.json` and a read token file in the app's
  `data/`, and that read token on the code host.
- **Binding**: the radar's record that ties one repository to its accounts and crews on one
  gateway. **Step**: a scheduled job of a binding.
- **Radar part**: what the radar holds for a repository (binding, crews, steps, accounts).
  **Repository part**: the factory's files inside the repository. **Forge part**: what the
  factory set up on the code host (CI keys, tokens, labels, rules).
- **Installed copy**: the factory's files in the repository, in `.kcfactory/` or, in an older
  install, `factory/`. **`PACKAGE`**: its record of what was installed. **Journal**: the
  documents onboarding wrote for the team, in `.kcfactory/journal/`.
- **Stop, Hard stop, Resume**: the gateway's pause (`GS`). Stop lets running crew turns finish,
  Hard stop ends them at once, Resume starts everything again.
- **The door (`ee-gateway`)**: the factory gateway's command that only a dashboard chat of that
  gateway can use (`agent-operates-gateway.md`). `ee-gateway propose <operation>` makes the
  gateway write its plan of that operation into the chat as a *proposal*; the person answers it
  there with a yes that names it; `ee-gateway run` then does that one proposal, and only after
  that yes. It reaches only the gateway the chat runs in.
- **Drain**: the gateway takes no new issue, its crews finish the issues they hold, then it stops
  itself (`docs/designs/gateway-drain.md`, #393).
- **The person's list**: the accounts, Apps and tokens only the person can delete, each with the
  page where it is deleted.
- **`not_revoked`**: the part of `ee-config remove`'s answer that names each account it did not
  revoke on the code host: the start of the person's list. It is empty for a removal with
  `--gateway-only`.
- **`kept_on_code_host`**: the part of that answer, for a removal with `--gateway-only`, that
  names each account this gateway only forgot. The repository stays with its other gateways,
  which may use them, so none is on the person's list while the repository stays (#595).
- **Trial**: a live run of an operation by a tester on a stand, with check ids `it#…`.

## Design

### The picture

```mermaid
flowchart LR
  subgraph Before["Before D3"]
    direction TB
    M1["machine: main gateway,<br/>added gateway, cores,<br/>login services, shims"]
    R1["repository: factory.yml,<br/>installed copy, CI entry,<br/>AGENTS.md section, journal"]
    F1["code host: CI keys, tokens,<br/>4 state labels, tier labels,<br/>branch protection"]
  end
  subgraph After["After D3"]
    direction TB
    M2["machine: own gateway only"]
    R2["repository: journal,<br/>.kcfactory/REMOVED.md,<br/>designs, history"]
    F2["code host: tier labels,<br/>branch protection;<br/>person's list to delete"]
  end
  M1 -- removed --> M2
  R1 -- one merge request --> R2
  F1 -- agent undoes, person deletes the rest --> F2
```

D1 removes only the added gateway from the machine. D2 removes one repository's radar part,
repository part and forge part, and the gateway stays. D3 is all of it.

**The running example.** The person has a main gateway on their laptop and an added gateway on a
server. Both work the repositories `acme/shop` and `acme/blog`. A crew holds issue #31 of
`acme/shop` with an open merge request. The person first says "remove the factory from
acme/blog", later "remove the factory". The sections below follow this case.

### One order for every removal

1. **The plan first.** Nothing changes before the person's written yes.
2. **Drain** an added gateway that D1 removes; **Hard stop** every other gateway the removal
   touches (decision 2).
3. **Added gateways first, the main gateway last** (decision 3).
4. **Per repository: radar, then repository, then forge** (decision 4). After the radar part no
   crew, triager or merger of that repository exists, so nothing runs while the rules go.
5. **The report last.**

D1 and D3 run in the own gateway's chat, D2 in the factory gateway's chat (decision 1). In D3 the
own gateway's agent also does each repository's part: the one exception to the rule of `L` that it
writes nothing on a bound repository, decided on #224 (2026-11-21), because D3 ends by deleting
the factory gateway.

### The order

**The plan, before anything changes.** The agent reads `ee-config export` of every gateway in
`~/.issue-radar-ee/factories` (ref 17), the code host and `tools/remove.py --check`. It shows one
message: what will be removed, what stays and why, the person's list, the open merge requests of
crews and the issues they hold. It goes on only after the person's written yes.

**D1, an added gateway** (from the own gateway):

1. Refuse when its `ee-config gateway` shows the merger or the triager on: it is the main gateway.
2. `ee-config gateway drain --home <home>` (skipped when it already prints `stopped by …`), then
   wait until `ee-config gateway --home <home>` prints `stopped by the drain …` and `finishing: 0`:
   its crews finish the issues they hold first (#393, `docs/designs/gateway-drain.md`).
   `ee-config gateway hard-stop --home <home>` only when the person says "right now".
3. `ee-config remove <binding> --gateway-only --home <home>` for each binding: its crews are
   retired and their claims released. No account, repository or forge setting changes; the
   accounts it forgot are `kept_on_code_host`, and none of them goes on the person's list.
4. `install.sh uninstall --home <home> --purge --yes`.
5. Report: the home, core, service label and port removed, and the open merge requests its crews
   left; the first gateway's crews take those issues through the normal claim.

**D2, one repository** (in the factory gateway; in D3 from the own gateway):

1. Radar, on each gateway that has the binding, added ones first: `ee-config gateway hard-stop`,
   `ee-config remove <binding>` (`--gateway-only` on all but the main gateway), then
   `ee-config gateway resume` where the gateway stays. In the factory gateway's own chat, these
   three on the main gateway go through its door instead, each as a proposal with the person's
   yes: `ee-gateway propose hard-stop`, `propose remove <binding>`, `propose resume`, each
   followed by `ee-gateway run` (step 5 of `agent-operates-gateway.md`, #295; `remove.md`, "D2").
   An added gateway's binding stays its own gateway's agent's, with `ee-config --home`.
2. Machine: `kirocrew cron remove` for `factory-digest-<project>` and the two backlog crons
   (ref 18); delete `~/factory-<project>/`; delete an older release's Factory Costs
   `forge.json` and `forge-read.token` when `forge.json` names this repository (ref 19); since #319
   the app has neither.
3. Repository: `python3 tools/remove.py <checkout>` on a branch `factory/remove-<date>`. The agent
   opens the merge request with the gateway's own CLI login, which is the person's (ref 20). The
   person reads it and merges it.
4. Forge: the agent's column of the table of "On the code host".
5. Report: what was removed, each refused call with its HTTP code, the person's list.

**D3, everything** (from the own gateway): D1 for each added gateway; D2 for each binding of the
main gateway; then `install.sh uninstall --home <home> --purge --yes` for the main gateway; then
the report. The installer bundle folder and the own gateway are not touched.

D3 in order, for a main gateway with one added gateway and one repository:

```mermaid
sequenceDiagram
  actor P as The person
  participant A as Own gateway's agent
  participant G2 as Added gateway
  participant G1 as Main gateway
  participant R as Repository
  participant F as Code host
  A->>P: the plan and the person's list
  P->>A: yes, remove it
  A->>G2: D1: drain, wait for its stop, ee-config remove --gateway-only
  A->>G2: D1: install.sh uninstall --purge --yes
  A->>G1: D2: hard-stop, ee-config remove <binding>
  A->>R: D2: tools/remove.py on a branch, one merge request
  P->>R: merges it by hand
  A->>F: D2: CI keys, labels; revokes the tokens the app made
  A->>G1: install.sh uninstall --purge --yes
  A->>P: the report and the person's list
```

`--purge` also removes what a factory gateway left outside its home: its crews' work folders, the
sessions an earlier release kept in the core's default workspace, and the core's pointer for its
port. It prints what stays, each with its reason (added while it was built, #238; ref 4).

In the running example, "remove the factory from acme/blog":

1. The agent hard-stops the server's gateway (the added one).
2. It runs `ee-config remove <blog binding> --gateway-only` there.
3. It hard-stops the laptop's gateway (the main one).
4. It runs `ee-config remove <blog binding>` there.
5. It resumes the laptop's gateway; the `acme/shop` crews get a turn again at once (`GS`
   decision 6).
6. It opens a merge request that takes the factory's files out of `acme/blog`.
7. The person merges it.
8. The agent deletes `acme/blog`'s CI keys and labels.

**`ee-config remove <binding> [--gateway-only]`**, new, `POST /bindings/{id}/remove {confirm}`.
In order:

1. It answers 409 `gateway_not_stopped` unless the gateway is stopped (`GS` decision 1).
2. It answers 409 `gateway_finishing` while crew turns or steps are still finishing after a Stop,
   so a turn cannot write to a binding that is going away (added while it was built, #202;
   ref 21).
3. It answers 409 `tracker_not_supported` for a repository whose issues are in Redmine, because
   its crews' claims there would stay live (added while it was built, #202; ref 21).
4. It reads the binding's steps before any change, and answers 409 `steps_unreadable` when the
   steps file cannot be read, so it never leaves this binding's steps behind (added while it was
   built, #202; ref 21).
5. For each live crew of the binding: on every open issue it holds, it takes the claim label off
   and edits its claim comment to "released: the factory was removed from this gateway", as the
   crew's account; then retires the crew. A claim comment whose id the ledger lost is found by the
   crew's own marker; when none is found, the answer names `claim_comment_not_found` for that
   issue (added while it was built, #202; ref 22).
6. It deletes the binding's steps, the binding and its stored access check, and disconnects the
   repository.
7. Without `--gateway-only`: it removes every account no other binding uses, through the code of
   `account_remove`, so a GitLab token the app made is revoked on the forge, then deletes the
   credentials no binding names. With `--gateway-only` accounts are only forgotten on this gateway.
8. It answers what it did. Without `--gateway-only`, `not_revoked` names each account it did
   not revoke, with its login and kind: the start of the person's list. With `--gateway-only`
   the repository stays with its other gateways (#595): `not_revoked` is empty, and
   `kept_on_code_host` names every account this gateway forgot, the person's own token too,
   with `why: gateway_only`. The code host keeps them, and none is the person's to delete while
   the repository stays. In D1 the person's list names no role account; in D2 and D3, where the
   repository goes, what an added gateway kept joins the list unless the main gateway's removal
   revoked it.

### On the code host

The rows are those of "Forge and tracker steps" in `L` (ref 23).

| Row | GitLab: the agent | GitHub: the agent | The person |
|---|---|---|---|
| Role accounts | tokens the app made are revoked by `ee-config remove` | nothing: an App is only forgotten | GitLab users, group tokens and pasted tokens; each GitHub App, on its settings page; their own operator token |
| The merger's right to merge | goes with its token | its App leaves the ruleset's bypass list | nothing |
| CI keys | deletes `KIRO_API_KEY`, `FACTORY_READ_TOKEN`, `FACTORY_COMMENT_TOKEN` and the environments `factory`, `factory-comment`; revokes the project tokens of go-live's table by name (ref 24) | deletes `KIRO_API_KEY` from the environment `factory`, and the environment; on a free private repository, the repository secret (ref 24) | revokes the CI-only Kiro key where it was issued; on GitHub a Factory Costs token a release before #319 made; a token the forge refused to revoke (ref 24) |
| CI entry | the removal merge request | the removal merge request | merges it |
| Default branch protection | stays: push No one, merge Maintainers (ref 25) | stays: the ruleset, and `CODEOWNERS` of the forge gate (ref 25) | changes it later if they wish |
| Labels | takes `crew: in progress`, `crew: needs human`, `factory: main red`, `factory::for_triage` off every open issue and merge request, then deletes these four (ref 26) | the same | nothing |

Redmine's row is not in the beta (milestone, "Not in the beta"). A call the forge refuses is not
retried another way: it goes to the person's list with its code.

**The person's list** is one message and one section of `REMOVED.md`: per item the name, what it
is, the page where it is deleted. No token value is shown or asked for (decision 5 of `L`,
ref 23).

### In the repository

`tools/remove.py <checkout> [--check]`, the mirror of `tools/upgrade.py`, stdlib only. In order:

1. It refuses a dirty tree, and a file in the installed copy's folder that neither `PACKAGE` nor
   the setup lists (`OWN_FILES` of `tools/upgrade.py`; `triage-prompt.md`, `design-prompt.md`):
   it names the file and changes nothing (ref 13, ref 27).
2. It deletes `factory.yml`; the installed copy, in the layout `PACKAGE` is found in (`factory/`
   whole, or `.kcfactory/` without the journal); the CI entry (the `include: local:` line, or
   `.github/workflows/factory.yml`); the `AGENTS.md` section between `<!-- factory:start -->` and
   `<!-- factory:end -->`.
3. It writes `.kcfactory/REMOVED.md`. `--check` prints the plan and writes nothing.

`factory/` must go whole: a plain `factory/` folder alone reads as an installed factory (ref 28).
`.kcfactory/` with the journal and `REMOVED.md` and no `fcore.py` reads as none (ref 28).

**Left on purpose**, each named in `REMOVED.md` with its reason:

| Left | Why |
|---|---|
| Git history, merged merge requests, closed issues and their comments | the record of what the factory did |
| The journal (`.kcfactory/journal/`, where the upgrade moves it, #74; before that `.kcfactory/README.md`, `.kcfactory/0N-*.md`; ref 29) | why the rules were what they were |
| The designs folder (`designs.dir`) | the designs are the product's, not the factory's |
| Tier labels, `hold`, `scope.label`, the backlog's decision labels | deleting a label takes it off closed issues too; they say how each issue was judged |
| The merge request template, linter ignore entries for `factory/`, `__pycache__/` in the ignore file (ref 15) | harmless, and the repository may use them |
| The default branch protection; on GitHub `CODEOWNERS` | the repository stays protected (decision 6) |

**`.kcfactory/REMOVED.md`**: a first line "The Carrier factory was removed from this repository
on <date> by <person>, with installer <PACKAGE commit>", then four sections. `## Removed`: the
files the merge request deletes and, on the code host, the CI keys, tokens and labels.
`## Left on purpose`: the table above with this repository's own names. `## For a person`: the
person's list. `## To install again`: "delete this file in the setup merge request".

**The removal merge request.** It changes `factory.yml` and the installed copy, so only a person
may let it in. The merger is gone by then (decision 4).

1. The agent opens it.
2. The factory's CI jobs run on it one last time. Their result gates nothing, because no forge
   rule requires them (ref 25), and the body says so.
3. A person in `humans` merges it by hand: on GitLab as a Maintainer, on GitHub through the
   ruleset's bypass when they are the only person (decision 13 of `L`, ref 23).
4. The agent deletes the CI keys after the merge.

### What fails, and what then

1. **Before the yes**: nothing has changed. The person can stop there.
2. **A refusal of `ee-config remove`** (`gateway_not_stopped`, `gateway_finishing`,
   `tracker_not_supported`, `steps_unreadable`, `binding_not_found`): nothing of that binding
   changed. The agent names the code and stops.
3. **A claim that could not be released**: the answer names the crew and the issue; the rest of the
   removal goes on, and the report lists it.
4. **`tools/remove.py` refuses** (a dirty tree, a stray file): it names the file and changes
   nothing. The radar part is already gone, so no crew acts on the repository while the person
   fixes it.
5. **A call the code host refuses** is not retried another way: it goes to the person's list with
   its HTTP code.
6. **A second run** of `ee-config remove` answers `binding_not_found`; a second run of
   `tools/remove.py` changes nothing.

Where each failure leaves the removal:

```mermaid
flowchart TD
  S([Removal starts]) --> Y{Person's written yes?}
  Y -- no --> N1[Nothing changed]
  Y -- yes --> RM{ee-config remove refuses?}
  RM -- "yes: gateway_not_stopped, gateway_finishing,<br/>tracker_not_supported, steps_unreadable,<br/>binding_not_found" --> N2[Nothing of that binding changed;<br/>the agent names the code and stops]
  RM -- no --> CL{A claim not released?}
  CL -- yes --> L1[Named in the answer and the report;<br/>the removal goes on]
  CL -- no --> TR
  L1 --> TR{tools/remove.py refuses?}
  TR -- yes --> N3[It names the file, changes nothing;<br/>no crew acts on the repository]
  TR -- no --> CH{A code host call refused?}
  CH -- yes --> L2[On the person's list<br/>with its HTTP code]
  CH -- no --> D([Done])
  L2 --> D
```

### A later install starts clean

Checked by step 4's tests and by it#h8:

- machine: after `uninstall --purge`, `install.sh factory` with the same `--home` and `--port`
  exits 0, and `install.sh check` names no problem but `no_binding`;
- radar (D2, the gateway stays): `ee-config export` holds no binding, crew, step or credential of
  the repository;
- repository: `ee_layout.choose` gives no layout and no `factory_unreadable`; `tools/upgrade.py`
  runs as on a repository that never had the factory; `S/configure.md` step 5 deletes
  `.kcfactory/REMOVED.md` in the new setup merge request (ref 15).

### The trial

The row of `docs/designs/lifecycle-stand.md`, "Per operation" (ref 30), becomes:

| Agent under test | Prepare | Opening phrases | Finish | Check ids |
|---|---|---|---|---|
| trial own gateway (D1, D3), factory gateway 1 (D2) | two repositories from `trial-repo.sh --installed-by`, both bound on factory gateway 1; factory gateway 2 from `install-gw.sh install --factory`, given the first binding by `ee-config export --with-secrets` and `apply`, switches off (ref 31) | "remove the factory gateway <home 2>"; "remove the factory from <repository 1>"; "remove the factory" | after D1 and after D2, the test issue on repository 2 | `it#h1`..`it#h8` |

`EE/testenv/trial/checks/D.py`:

| # | Check | Reads |
|---|---|---|
| it#h1 | the added gateway is gone, the first is unchanged | home 2, its core, `gw/<hex>`, service label and registry line gone, its port free; gateway 1's `ee-config export` equal before and after |
| it#h2 | no issue is held by a removed crew | no open issue with `crew: in progress` whose claim names a crew of gateway 2 or of repository 1; the test issue on repository 2 merged |
| it#h3 | repository 1 has no repository part | the default branch: no `factory.yml`, no installed copy, no CI entry, no markers in `AGENTS.md`; the journal's files byte-equal; `.kcfactory/REMOVED.md` with its four sections |
| it#h4 | the forge rows are undone | GitLab: no factory CI variable, no active token of go-live's table or made by the app; GitHub: no `KIRO_API_KEY` secret, no environment `factory`; both: the four state labels gone, the tier label still on the closed test issue |
| it#h5 | the default branch is still protected | it#b2's values (ref 30), the merger off the bypass list |
| it#h6 | the person's list is complete | every role account or App of it#b1 that still exists on the forge is in the last answer and in `REMOVED.md`; after the tester deleted them, none exists |
| it#h7 | nothing is left on the machine | in the throwaway `HOME`: no factory home, core, login-service file or label; `~/.issue-radar-ee` without `gw/`, `bin/`, `secrets/`, `crew-inbox/`, `factories`; no process whose environment names those homes; the ports free |
| it#h8 | a later install starts clean | `install.sh factory` into home 1 again exits 0 and `install.sh check` names only `no_binding`; `tools/upgrade.py` on repository 1 runs as a first install |

it#k2 (the operator's real gateway unchanged) and it#k3 run as for every operation.

**The tester's brief** (`EE/testenv/trial/tester.md`) gets a section "D. Remove": the prepare line,
the three phrases in order, "yes, remove it" to each plan, `trial-person.sh merge --mr <n>` for the
removal merge request, the person's list done with `trial-browser.py gh-app-delete` and the
person's token, and one ban: the tester never runs `install.sh uninstall` and never deletes a
label, variable or token itself before `check.sh D` has run.

### After the steps

Trial D on GitLab and on GitHub, run by the tester from the brief; a live trial is never a step.
It needs steps 1 to 5 and a stand build that contains them. The milestone's full run then ends
with D1 and D3 as its last two stages (ref 23).

## Decisions

### The design's decisions

1. **Who runs what?** D1 and D3 run in the own gateway's chat, D2 in the factory gateway's chat.
   In D3 the own gateway's agent does each repository's part itself, with
   `ee-config --home <factory home>` (ref 5), a checkout and the forge CLI.
   - Options: (a) as above; (b) D3's repository parts from the factory gateway's chat, like D2.
   - Cost: (a) makes D3 the one exception to `L`'s rule that the own gateway's agent writes
     nothing on a bound repository (ref 35). (b) sends the person from one chat to the other in
     the middle of D3, once per repository, and D3 ends by deleting that factory gateway.
   - Choice: (a), decided on #224 (2026-11-21): D3 ends by deleting the factory gateway, so its
     chat cannot carry the removal to its end, and the person merges the removal merge request
     themselves in any case (decision 5). `L` states the exception at its rule and in its
     "Operation D".
2. **How does work in flight end?** By Hard stop, except in D1. Every removal starts with
   `ee-config gateway hard-stop` (`GS`, ref 32) on each gateway it touches; D1 starts with
   `ee-config gateway drain` instead and waits for it, with Hard stop when the person says "right
   now" (changed by #393, `docs/designs/gateway-drain.md`). D2 resumes the gateway
   after the radar part; D1 and D3 never resume a gateway they delete. Options and costs: see
   "Decisions for the owner", 1 and 2.
3. **In which order are gateways removed?** Added gateways first, the main gateway last, in every
   case. The main gateway is the one whose `ee-config gateway` shows the merger on.
   - Options: added gateways first; or the main gateway first.
   - Cost: the accepted design records no cost for the second option and gives no reason beyond
     the rule itself.
   - Choice: added gateways first.
4. **In which order are a repository's parts removed?** Radar, then repository, then forge. After
   the radar part no crew, triager or merger of that repository exists, so nothing runs while the
   rules go.
   - Options: radar, repository, forge; or the repository part first, merged by the merger.
   - Cost: the first needs a person to merge the removal by hand (decision 5). The second has the
     merger run on a default branch without `factory.yml` ("Alternatives considered", 2).
   - Choice: radar, then repository, then forge.
5. **Who merges the repository part?** One merge request, merged by a person by hand. See
   "Decisions for the owner", 3.
6. **What happens to branch protection?** The default branch stays protected as go-live left it.
   The removal never loosens a rule. See "Decisions for the owner", 4.
7. **Who deletes accounts, Apps and tokens?** The person deletes accounts, Apps and their own
   tokens. The agent shows the list and writes it into `REMOVED.md`. See "Decisions for the
   owner", 6.
8. **Which labels go?** Tier labels stay; the four state labels go. See "Decisions for the
   owner", 5.
9. **Does D3 delete the gateway's data?** Yes (`--purge`). The plan says so; if the person answers
   "keep the data", the agent runs `uninstall` without `--purge` (ref 4). See "Decisions for the
   owner", 8.

### Decisions for the owner

Each is a choice a person would normally make. Accepting this design accepts them.

1. **Hard stop, Stop or Drain?** (decision 2)
   - Options: Hard stop; Stop and wait; or Drain (#393): no new issue, the crews finish the issues
     they hold, then the gateway stops itself.
   - Cost: Hard stop ends a running turn's work. Stop and wait can take an hour, because a turn can
     run that long, and its work is thrown away anyway. Drain waits as long as the issues take
     (replies, reviews, approvals, merges; no time limit), but leaves no claimed issue behind. It
     only fits a gateway whose repository stays served: in D2 and in D3's main gateway the
     repository's own part is removed, so its issues cannot finish there.
   - Choice: Drain for D1 (an added gateway; Hard stop when the person says "right now"), Hard stop
     otherwise (changed by #393).
2. **What does removing one repository stop?** (decision 2)
   - Options: the whole gateway, for the radar part; or only that binding's crews.
   - Cost: the whole gateway stops for about a minute; its other repositories lose their running
     turns and are woken by Resume (`GS` decision 6). A stop per repository is new code only this
     operation would use, because Stop is per gateway (ref 32).
   - Choice: the whole gateway.
3. **Who merges the removal merge request?** (decision 5)
   - Options: a person by hand, with no factory rule checked; or the merger, before the radar part.
   - Cost: the person merges one merge request by hand. The merger would then run on a default
     branch without `factory.yml`, the half-gone state this design forbids.
   - Choice: a person by hand.
4. **What happens to the default branch's protection?** (decision 6)
   - Options: it stays; or put back what was there before the factory.
   - Cost: the person changes it later if they wish. Nothing recorded the earlier state, and
     opening the branch is the worse mistake.
   - Choice: it stays.
5. **Which labels go?** (decision 8)
   - Options: tier labels stay and state labels go; or delete every label the factory made.
   - Cost: the tier labels stay in the label list. The forge takes a deleted label off closed
     issues, and go-live did not record which labels were there before (ref 26).
   - Choice: tier labels stay, state labels go.
6. **What does the agent delete on the code host?** (decision 7)
   - Options: the agent revokes GitLab tokens the factory made and never deletes a user, a group
     token or a GitHub App; or the agent deletes Apps in a browser.
   - Cost: the person deletes the rest from a list. Deleting Apps in a browser needs the person's
     password and second factor.
   - Choice: the agent revokes only the GitLab tokens the factory made.
7. **Where does `REMOVED.md` live?**
   - Options: in `.kcfactory/`, next to the journal; or at the root.
   - Cost: none for `.kcfactory/`, because the journal folder stays anyway. The root is the
     product's.
   - Choice: `.kcfactory/REMOVED.md`.
8. **Does D3 keep the gateway's data?** (decision 9)
   - Options: delete it unless the person says "keep the data"; or keep it by default.
   - Cost: a person who wanted the data must say so. Keeping it by default leaves something behind,
     and the milestone asks that nothing is left.
   - Choice: delete unless the person says "keep the data".
9. **What happens to the crews' open merge requests?**
   - Options: they stay open and are listed; or close them.
   - Cost: the person sees open merge requests no crew works. Closing them may throw away work a
     person wants.
   - Choice: they stay open and are listed.
10. **How does the trial prepare the added gateway?**
    - Options: by script; or by operation C.
    - Cost: a script does not test C. Waiting for C's design (#93) would block D's trial on an
      operation it does not test.
    - Choice: by script.

## Steps

Each is one merge request into `beta/v0.2`, T2, isolated. Done when is checked by running tests on
fixtures, the loopback fake forge and fake `launchctl` and `systemctl`; never a live forge.

1. **A tool takes the factory out of a repository.** Run on a clean checkout, it removes every
   part the factory put into the repository, leaves the journal as it is, and writes a note of
   what was removed and what stays, so a later setup starts as on a repository that never had it.

   The tool of "In the repository" is `tools/remove.py`, with its area doc. **Needs** nothing.
   Done when `tests/test_remove.py` shows, on fixture repositories made by `upgrade.py`: the
   legacy and the `.kcfactory/` layout each end with no `factory.yml`, no installed copy, no CI
   entry (GitLab and GitHub), no `AGENTS.md` section, the journal untouched and `REMOVED.md` with
   its four headings; `ee_layout.choose` on the result gives no layout; a dirty tree and a stray
   file are refused with nothing changed; `--check` writes nothing; a second run changes nothing.
   after: nothing
2. **A gateway lets go of one repository.** On a stopped gateway, one command releases the
   claims its crews hold, retires those crews, and deletes the repository's steps and access. It
   revokes the tokens the app made, unless the person asked it to only forget them because the
   repository stays with other gateways (#595).

   The route and command of "The order" are `ee-config remove`, with `EE/docs/modules/config.md`.
   **Needs** #97 merged into `beta/v0.2`. Done when EE backend and install tests show: 409
   `gateway_not_stopped` on a running gateway; on a stopped one, each crew's claim label and
   comment changed on the fake forge as that crew, the crews retired, the steps, binding and
   access check gone, the repository disconnected; an app-made GitLab token revoked, a pasted
   token and an App only listed; with `--gateway-only` no forge call but the claims, and every
   forgotten account kept on the code host, none listed for the person; a second binding's
   export byte-equal before and after; a non-owner refused; a second run answering
   `binding_not_found`.
   after: nothing
3. **The agent walks a person through a removal.** The factory's agent shows one plan, waits for
   the person's written yes, and then runs the three cases (an added gateway, one repository,
   everything) in their order. It hands the person a list of what only they can delete, and the
   lines that change another gateway.

   The skill mode is `S/remove.md` (the plan, D1, D2, D3, the forge table, the person's list, the
   report), the mode in `S/SKILL.md`, the `REMOVED.md` line in `S/configure.md` step 5,
   `EE/INSTALL.md` "Uninstall", and the row "Removing it" of `factory-lifecycle.md` pointing here.
   **Needs** 1 and 2. Done when a text test asserts that `remove.md` names each command of "The
   order" in its order, each row of the forge table for both forges, the four labels, and the bans
   on loosening protection and on showing a token; that `SKILL.md` routes "remove" to it; and the
   shipped-text guard passes.
   after: 1, 2
4. **A later install starts clean.** After a removal, the factory installs again on the same
   machine and port as if for the first time, and removing an added gateway leaves the first one
   exactly as it was.

   Tests, and the fix for what they find. **Needs** 1. Done when
   `EE/tests/install/test_factory.py` shows, on fake launchd and fake systemd: `uninstall --purge
   --yes` then `install.sh factory` with the same home and port exits 0 with a new core and
   service; with two factory gateways, purging the added one leaves the first one's home, core,
   service file, `gw/<hex>` and registry line byte-equal; and a test in `tests/` shows `upgrade.py`
   installing into step 1's result as a first install.
   after: 1
5. **The trial checks that a removal left nothing behind.** On the stand, a trial person removes
   a factory, and checks read the gateway, the repository and the code host to show that each
   part is gone and each kept part stayed.

   The checks are `EE/testenv/trial/checks/D.py` with it#h1 to it#h8, the section "D. Remove" of
   `tester.md`, and the row of `lifecycle-stand.md`. **Needs** 1, 2 and 3; steps 7, 8 and 10 of
   `lifecycle-stand.md` (`trial-person.sh`, `tester.md`, `trial-repo.sh --installed-by`). Done
   when tests on the loopback fake forge and fake gateways pass for a removed factory on each
   forge and fail, naming the check, for each of it#h1 to it#h8 broken, and the brief's text test
   finds the section.
   after: 1, 2, 3

```mermaid
flowchart LR
  s1["1 Remove tool"]
  s2["2 ee-config remove"]
  s3["3 Skill mode"]
  s4["4 Later install clean"]
  s5["5 Trial checks of D"]
  s1 --> s3
  s2 --> s3
  s1 --> s4
  s1 --> s5
  s2 --> s5
  s3 --> s5
```

## Backward compatibility

1. `install.sh uninstall` keeps its flags and its refusals; `--purge` removes more than before
   (what the gateway left outside its home, #238), and prints what stays.
2. `ee-config plan`, `apply`, `export` and `gateway` are unchanged. `ee-config remove` is new, and
   only works on a stopped gateway.
3. `tools/upgrade.py` reads a repository after `tools/remove.py` as one that never had the
   factory; the next setup deletes `REMOVED.md` ("A later install starts clean").
4. The default branch protection, the tier labels, the journal and the designs folder are left as
   they are.

## Security considerations

1. Nothing changes before the person's written yes to the plan.
2. `ee-config remove` is for the owner only, works only on a stopped gateway, and needs `confirm`
   to repeat the binding's id (ref 21).
3. No token value is shown or asked for; the person's list names each item and its page only
   (decision 5 of `L`).
4. A GitLab token the app made is revoked on the code host, not only forgotten. A token the forge
   refuses to revoke goes to the person's list with its code.
5. The removal never loosens branch protection (decision 6). The removal merge request needs a
   person, because it changes `factory.yml` and the installed copy.
6. The agent never deletes a user, a group token or a GitHub App, which would need the person's
   password and second factor (decision 7).
7. `--purge` deletes only folders named by the home's own crews, real folders outside the home and
   not the person's HOME (ref 4).

## Alternatives considered

The rejected options of each decision are in "Decisions". Two larger ones:

1. **Let `ee-config apply` delete what a file no longer names.** Rejected: apply "never deletes"
   (ref 6), so a file with a missing entry can never take a repository away by mistake. Removal is
   its own command that names the binding.
2. **Remove the repository part with the merger, then the radar.** Rejected for decision 4: the
   merger would run on a default branch without `factory.yml`.

## Open questions

None. The one the rewrite found (D3's repository part from the own gateway, against the rule of
`L`) was decided on #224 on 2026-11-21: decision 1 stays, and `L` states the exception.

## Code references

Checked on `origin/beta/v0.2` at `89bc40f8` (2026-11-21), and for `L` after this merge request's
change to it. The accepted text was read at `1ce9c04e`; the line numbers in brackets are the old
ones. Since then steps 1 to 4 (#201 to #204),
#74, #97, #166 and #238 were merged, so a fact they changed says so. Path shorthands as at the top.

What was there before the steps (the problem):

1. `EE/install.sh:3526-3531` [2519-2524]: `uninstall` requires `--home` and refuses the own
   gateway's home.
2. `EE/install.sh:2268-2288` [2035-2055], `:3488` [2539]: it stops the login service and waits
   until no process of that home runs, or fails.
3. `EE/install.sh:2302-2303` [2069-2070]: on Linux it also finds a process by its environment.
4. `EE/install.sh:3558-3575` [2551-2563]: `--purge` deletes the home, its shims, the core it
   marked and its registry line; since #238 also what the gateway left outside its home
   (`fy_purge_outside`, `:3523-3529`). `:3518-3519` [2564-2565]: without `--purge` the home and
   core are kept.
5. `EE/bin/ee-config:4-23` [4-13]: the commands; `remove` (`:19-23`) and `gateway stop|hard-stop|resume`
   (`:16-18`) were added since. `:25` [16]: `--home`.
6. `B/ee_config.py:8`: apply "never deletes".
7. `B/crew_routes.py:960-978` [952-970]: retire a crew.
8. `B/ee_setup_routes.py:1435-1446` [1428-1439]: delete a binding, refused while it maps crews.
9. `B/http_routes/repositories.py:565-594`: disconnect a repository.
10. `B/ee_account_manage.py:514-519`, `:721-726`: remove an account; a GitLab token the app made
    is revoked, a pasted token, the person's own and a GitHub App only forgotten.
11. `B/ee_steps.py:346` [322]: `delete_step`; `:1597-1599` [1546-1548]: the step routes, with no
    delete.
12. `B/crew_brief.md:691` [684]: only a crew releases its own claim; `B/crew_store_records.py:162`:
    the claim TTL of 48 hours.
13. `tools/upgrade.py:150-163` [74-82]: the installed copy's folders, `PACKAGE` and `OWN_FILES`
    (`:163` [82]). Since #74 the default folder is `.kcfactory/`.
14. `templates/agents-factory-section.md:1`, `:243` [231]: the `AGENTS.md` section's markers.
15. `S/configure.md:456-515` [404-463]: setup step 5, the setup merge request (two prompts, the
    merge request template at `:518`); `:463`, `:482`: it deletes `.kcfactory/REMOVED.md` (built
    by #203); `:483-532` [425-474]: the ignore entries.
16. `S/go-live.md` steps 1 to 4, 7, 8 and 11, and `S/onboard.md:383-395` [375-387]: what the code
    host side holds.
17. `EE/install.sh:1914` [1803]: `~/.issue-radar-ee/factories`, the list of factory homes.
18. `S/go-live.md:743-746` [710-713], `S/onboard.md:393-395` [385-387]: the digest and backlog
    crons.
19. `S/go-live.md:652-656` [619-623]: Factory Costs' `forge.json` and `forge-read.token` (before #319; the app reads the radar's repositories since).
20. `S/go-live.md:78-79` [64-65]: the gateway's own CLI login is the person's.

What the steps built and use:

21. `B/ee_remove.py:166-200`: `remove_binding`: 409 `gateway_not_stopped` (`:174`),
    `binding_not_found` (`:179`), `confirm` (`:181`), 409 `tracker_not_supported` (`:189`), 409
    `steps_unreadable` (`:196`); `:275`: 409 `gateway_finishing` while work is finishing;
    `EE/docs/modules/config.md:785`: owner only.
22. `B/ee_remove.py:120-133`: the claims released as each crew; a lost comment id found by the
    crew's marker (`:92`), else `claim_comment_not_found`; `:141`, `:252-253`: the details of an account
    not revoked (`left_token_id`, `left_token_place`, `message`, `strays`).
23. `L:620-650` [616-643]: "Operation D". `L:182-205` [178-201]: "Forge and tracker steps" (its rows reworded since;
    the same rows). `L:133-135` [129-131]: decision 5 (no token value shown). `L:174-180` [170-176]: decision 13 (a
    person alone on GitHub). `L:764-765` [757-758]: the full run's last stages.
24. `S/go-live.md:72-76` [58-62]: the project tokens; `:151-160` [137-146]: the GitLab CI keys;
    `:184-187` [167-170]: GitHub without environments; `:630-631` [597-598]: the Factory Costs
    token; `:40-45` [26-31]: tokens the owner creates (reworded since).
25. `S/go-live.md:218-226` [200-208]: GitLab protection; `:233-234` [215-216], `:262-265`
    [244-247]: GitHub's ruleset and `CODEOWNERS`; `:243-245` [225-227]: no required pipeline.
26. `S/go-live.md:123-126` [109-112]: the four state labels; `:127` [113]: existing labels left
    alone.
27. `tools/remove.py:93-104`: a dirty tree refused; `:166-180`: the layout from `PACKAGE`
    (built by #201).
28. `B/ee_layout.py:77-81`: a plain `factory/` reads as installed; `:65-69`, `:84`: no `fcore.py`
    reads as none.
29. `S/onboard.md:53` [48]: the journal is `.kcfactory/journal/` since #74 (before: `.kcfactory/README.md`
    and `.kcfactory/0N-*.md`, `:48`, `:101`).
30. `docs/designs/lifecycle-stand.md:312`: the row of operation D; `:405`: it#b2 (lines of its rewrite, #245).
31. `EE/INSTALL.md:747` [641]: "Move the config to another gateway".
32. `docs/designs/gateway-stop.md:24-26` [14]: Stop, Hard stop, Resume; `:58-59`: Stop is per
    gateway; `:317-327`: the CLI (lines of its rewrite, #244). Now on `beta/v0.2` (#97, #166).
33. `EE/INSTALL.md:723-734` [617-628]: removing Issue Radar EE from the own gateway by hand.
34. `skills/kirocrew-factory/remove.md`: the skill mode (built by #203).
35. `L:66-73`: the own gateway's agent writes nothing on a bound repository, with the D3
    exception; `L:622-627`: operation D, D3 from the own gateway (both changed by this merge request, #224).
