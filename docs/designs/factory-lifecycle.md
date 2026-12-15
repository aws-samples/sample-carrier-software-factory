# The factory's life cycle: a gateway of its own, a new project, install, upgrade, remove

- Status: Part of #24. Tier T4 (new concept). Written as a draft on the feature branch
  `feature/factory-lifecycle`; its steps are built and merged into `beta/v0.2`, and operations B,
  C and D have their own designs (`docs/designs/operation-b-upgrade.md`,
  `docs/designs/operation-c-add-and-move.md`, `docs/designs/operation-d-remove.md`). This text is
  a rewrite for two readers, the owner and the builders (#246). The rewrite changed no decision,
  step, check or name; the section names other files cite (the operations, "Forge and tracker
  steps", "The upgrade decides", "Every place that names the path", "Decisions taken", "Decisions
  for A", "Test plan", "How it fits", "After the steps") stay, as subsections.
- Sandbox kind removed by #382 (2026-11-24): `install.sh sandbox` is gone. A sandbox home (the
  folder `install.sh sandbox` made, marked `.ir-ee-sandbox`) is converted once into a factory home
  (the folder `install.sh factory` makes, marked `.ir-ee-factory`) with
  `install.sh factory convert --home <home>`. What this text says about the sandbox kind of install
  no longer holds.
- Path shorthands: `EE/` is `apps/issue-radar-ee/`, `B/` is
  `EE/src/kirocrew_ee/issue_radar/backend/`; `identities.md`, `config.md` and `tracker.md` are EE's
  module docs in `EE/docs/modules/`; `setup.md`, `go-live.md` and `onboard.md` are in
  `skills/kirocrew-factory/`.
- The accepted text was read on `beta/v0.2` at `ff649be`. Operation 3 started from
  `docs/designs/kcfactory-layout.md` (#33, on the branch `full-lifecycle`, commit `7d68aa1`; not on
  `beta/v0.2`); every citation taken from it was checked again at `ff649be`. The file and line
  facts are in "Code references", checked again at `b27d1500`; the text points at them as (ref 3).

## Summary

The person wants a software factory for their repository, for its whole life: set it up, start a
new project on it, upgrade it, add a second gateway, and take it away again. They say one sentence
to the agent of their own gateway each time.

What happens, for every operation:

1. The factory runs in a gateway of its own, the factory gateway, never in the person's everyday
   gateway.
2. An operation on the factory gateway's installation (create, upgrade, add, remove the gateway)
   runs from the person's own gateway, so installing never stops the agent that installs.
3. An operation on a repository (start a new project, first install, upgrade the repository part)
   runs in a chat of the factory gateway, where every crew, the triager and the merger act under
   their own accounts.
4. Each operation ends with a check that reads the effect, and each is proved by a live trial.

What the person ends up with:

- A factory gateway with its own home, port, pinned core and login service, which keeps running
  when the agent's chat ends.
- The factory's files in each repository under `.kcfactory/`, with nothing in the repository's own
  `factory/`.
- A new project that goes from an empty repository to a crew working the first issue of its first
  design, through two merge requests the person approves.
- Upgrades, a second gateway and removal written as operations with their own designs.

```mermaid
flowchart LR
  P([The person]) --> OG["Own gateway<br/>(its agent acts as the person)"]
  OG -- "gateway operations:<br/>A create, B upgrade,<br/>C add, D remove" --> FG["Factory gateway<br/>(radar, crews, triager, merger,<br/>tools, Factory Costs)"]
  FG -- "repository operations:<br/>1 start, 2 first install,<br/>3 upgrade the repository part" --> R[(Repository on the forge)]
```

## Motivation

#24 asks for a second entry into the factory: a new project, from its first commit. Writing it
down showed that the installer covers only one path of the factory's life well, the first install
on an existing repository.

What was there:

1. **Upgrades** were written but run by a person.
2. **Adding a gateway** existed only for the beta server.
3. **Removal** was not written at all.
4. **This repository** did not run the factory the way its users do (#33).

A new project goes through all of them later, so they are stated here together, each with what
"done" means and how it is tested.

The package is for an agent: a person gives one sentence, the agent does the work, and asks the
person only for what the rules keep for a person (`GOAL.md`, Principles).

Most of the limits came from one fact: Issue Radar EE was installed into the gateway the person
uses every day, and the agent doing the work ran in that same gateway. The agent cannot install
into the gateway it runs in, so every install and upgrade waited for a person at a terminal. This
design moves the factory into a gateway of its own, always. `GOAL.md` (ref 1) already asks for "a
Kiro Crew instance of its own, on this machine by default, or on a server or in the team's AWS
account". The owner already works this way: the gateway this design was written in is a factory
gateway.

## Goals

1. The factory always runs in a gateway of its own, created by the own gateway's agent with no
   command typed by the person (operation A).
2. A new project goes from an empty repository to a crew working its first issue (operation 1).
3. The first install on an existing repository runs from the factory gateway (operation 2).
4. Every repository part lives in `.kcfactory/`, and one upgrade command moves an old one there
   (operation 3).
5. Upgrade, add and remove are stated, with what "done" means, for designs of their own
   (operations B, C, D).
6. Every operation is proved by a life-cycle trial, and a regression gate runs before a release.

## Non-goals

These were "Not in the first version":

- A separate operating-system user for the factory gateway (decision 8).
- A factory gateway in the team's AWS account (`GOAL.md`, ref 86): A and C cover this machine and
  a server.
- Dropping the legacy layout: the radar and the templates read both until the next minor release
  after the release containing steps 7 to 10; operation B's rule keeps a gateway from getting there
  early.
- The agent creating repositories.
- Starters per stack.
- The question test and the tier test for a new project (both need history).
- Bitbucket, TeamCity and Jira: their own T4 (decision 10). Other forges and trackers after it.
- Windows (#64): the login service, the shims and the trials are for macOS and Linux only.
- The sandbox under systemd on Linux (#63): `install.sh sandbox` stays a trial (A2); the factory
  mode has the systemd unit (step 4).

## Terms

| Term | Meaning |
|---|---|
| **Own gateway** | The person's everyday Kiro Crew gateway. It carries no Issue Radar EE |
| **Factory gateway** | A gateway only for the factory: its own data home, port, shims folder and core, started by the operating system's login service. It runs Issue Radar EE and every crew, triager, merger step and design chat |
| **Radar** | Issue Radar EE in the factory gateway: the crews, the triager, the merger step, the Setup page |
| **Binding** | One repository connected to the radar: its forge, where its issues live, its crews and each role's credential (`EE/docs/design/v0.1.md`, Terms) |
| **Binding file** | A config file in EE's format that describes one binding with credential references only, no secret values; `ee-config plan` and `apply` read it (`EE/docs/modules/config.md`, "Schema, version 1") |
| **`automation`** | The radar's role account for its own reads; no chat uses it since #379 (a chat that is not a crew's acts as the person); it never pushes or merges (`setup.md` step 4) |
| **Token rule** | The gateway's safety rule `credential-exfil-kirocrew-token`, which stops an agent from running `kirocrew token` to mint the dashboard token |
| **Switches** | The radar's two gateway-wide switches, triager and merger (`EE/docs/modules/config.md`, "The switches"; `ee-config gateway`) |
| **Setup page** | Settings, row "Setup", in the dashboard (`EE/docs/modules/ui.md`) |
| **What merges alone** | The one setup question (#534; `DESIGN.md`, 2026-11-29; `configure.md` step 4): "What does the factory merge by itself, once the checks and both reviews pass?", asked with no answer preselected. Nothing: every tier `automerge: false`, and the default branch gets the forge gate. Fixes (T1): T1 `automerge: true`, T2 and up `false`, a merge request required and no approval required. Fixes and small additions (T1 and T2): T1 and T2 `true`, T3 and up `false`, the same rule. A gate path waits for a person whatever the answer |
| **Forge gate** | EE's approval rule on the code host: every merge needs a person's approval, which the merger can neither satisfy nor bypass (`go-live.md` step 4) |
| **Own scope** | `scope: {mode: own, label: factory}` in `factory.yml`: the triager, the crews, the reviews and the merger work only the issues and merge requests labelled `factory` (`scope.label`); everything else on the tracker is the people's. The default since #535 (`DESIGN.md`, 2026-11-29) |
| **Full mode** | `scope: {mode: full}`: the factory works every open issue and every merge request of the repository, the people's own included; only when the person chooses it |
| **Repository part** | What the factory puts into a target repository: `factory.yml`, the installed copy, the CI entry, the `AGENTS.md` section |
| **Installed copy** | The package files `tools/upgrade.py` puts into a target repository, and the files configure fills next to them. Today under `factory/`, after this design under `.kcfactory/` |
| **Legacy layout** | A target repository whose installed copy is still in `factory/` |
| **Journal** | The notes for the team that onboarding and a start write step by step (`skills/kirocrew-factory/onboard.md`, "The branch and the journal"). Today `.kcfactory/README.md` and `.kcfactory/0N-*.md`, after this design `.kcfactory/journal/` |
| **Gateway operation** | An operation on a factory gateway's installation (create, upgrade, add, the gateway half of remove), always run from outside that gateway |
| **Repository operation** | An operation that changes a repository and the radar's settings, with the factory gateway running |
| **Start chat** | The chat that takes a new project from the idea to the first issue a crew has taken |
| **Skeleton** | The smallest checkable version of a new project: it installs, builds, has one unit test and one browser test, starts on a port the caller chooses, and CI runs all of it on every merge request. No product feature |
| **Life-cycle trial** | a live run of one operation: a tester agent plays the person, `check.sh <operation>` decides, everything made is removed (`docs/designs/lifecycle-stand.md`) |
| **E2E stand** | The existing test machine with its GitLab, Redmine, Bitbucket and TeamCity (`EE/docs/stand.md`, `EE/testenv/stand-factory/`). The life-cycle trials run on it |
| **Forge** | The code host of a repository: GitLab or GitHub (Bitbucket is its own T4, decision 10) |
| **Crew** | An agent of the radar that takes an issue, writes the change and opens a merge request, under an account of its own on the forge |
| **Triager** | The part of the factory that reads a new issue and sets its tier label, under its own account |
| **Borderline case** | One `{case, tier, why}` entry of `triage.borderline` in `factory.yml`: an issue that is hard to sort, the tier decided for it and one line why. Configure writes them from the repository's own issues or docs; the triager reads them before every issue as decided examples (`factory/schema.md`, `triage`) |
| **Merger** | The part that merges a merge request once the checks and approvals are there, under its own account; in the factory gateway it runs as the merger step |
| **Gate path** | A path whose change needs a person's approval before the merger merges it (`gate_paths` in `factory.yml`) |
| **Core** | The Kiro Crew installation a gateway runs on. The factory gateway's core is its own, in `<home>-core`, *pinned* to the version `ee.lock` names |
| **Shims** | The small programs (`gh`, `glab`, `git`) the factory gateway puts in front of the real ones, so each crew, the triager and the merger use their own forge account |
| **Approval card** | The core's prompt in a chat before a tool call runs: "Allow once / Trust / Reject". One nobody answers is declined after 10 minutes |
| **Normal** and **Trust** | Two modes of one chat, chosen with the approval-mode button under its message box. Normal shows an approval card for every shell command and file write; Trust runs them without one. Neither changes the core's safety rules, which refuse before any card |
| **Without cards** | The gateway-wide setting `agent.dangerously_skip_permissions` of a core: every chat and crew of that gateway runs its tools without approval cards, for good (decision 15) |
| **Stand build** | A bundle built from a tagged commit (tags `stand-*`), used only on the test stand in place of a release (decision 11) |
| **`operator`** | The role of a person on the code host: their own token, which "Connect a repository" stores on the Setup page for the gateway's own requests. No chat is handed it: since #435 a person's chat acts under the person's own sign-in on the machine (decision 16, as #379 and #435 turned it) |
| **The person's sign-in** | What the person's own terminal on the machine uses for the code host: the login of `glab auth login` or `gh auth login` and their own git credential helpers. A chat that is not a crew's runs under it, with no token from the factory (#435) |
| **`file` and `crew-vault` credentials** | Two kinds of stored secret. A `file` one is a file every crew can read; a `crew-vault` one is in Kiro Crew's vault, which only the gateway reads. "Connect a repository" stores `operator` as `crew-vault` (EE `config.md`, "Where the operator's token lives") |
| **The door** | `ee-gateway`, the factory gateway's local socket a chat's command asks the gateway through; the gateway reads who asks from the kernel, never from the request (#285, `docs/designs/agent-operates-gateway.md`) |
| **Chat slot** | The gateway's own record of one chat while it runs: which agent process is its own, and whether the owner sent the turn running now |
| **Wake** | A turn the gateway starts by itself, with no person's message in it: a nudge, a crew's wake, a schedule |

## Design

### The picture

Before, Issue Radar EE ran in the person's own gateway, on the core that gateway updates by
itself, and the installed copy sat in each repository's `factory/`. After, the factory has a
gateway of its own with a pinned core, and the installed copy sits in `.kcfactory/`.

```mermaid
flowchart LR
  subgraph Before["Before"]
    direction TB
    B1["Own gateway<br/>+ Issue Radar EE<br/>core self-updates"]
    B2["Sandbox gateway<br/>(a trial, then moved<br/>into the own gateway)"]
    B3["Repository: factory/<br/>(collides with the<br/>repository's own)"]
  end
  subgraph After["After"]
    direction TB
    A1["Own gateway<br/>no Issue Radar EE<br/>its agent runs gateway operations"]
    A2["Factory gateway<br/>own home, port, pinned core,<br/>login service, tools, Factory Costs"]
    A3["Repository: .kcfactory/<br/>(gated; journal in<br/>.kcfactory/journal/)"]
  end
  B1 -- "Issue Radar EE moves out" --> A1
  B2 -- "becomes permanent (A)" --> A2
  B3 -- "the move (operation 3)" --> A3
```

**The running example.** The person has a GitLab repository `acme/shop` that already runs the
factory from an older install, in `factory/`, and wants to start a new product, `acme/notes`, from
an empty repository. In order:

1. Operation A: the own gateway's agent creates the factory gateway on the laptop.
2. Operation 3: a chat in the factory gateway moves `acme/shop`'s installed copy to `.kcfactory/`
   in one merge request, then switches the merger step to the new path.
3. Operation 1: a start chat takes `acme/notes` from its README commit to a crew working the first
   issue, through the skeleton merge request and the factory merge request.
4. Later, operation B upgrades the factory gateway, C adds a second one on a server, and D removes
   the factory from `acme/shop` when the person no longer wants it there.

The subsections below give each operation in that order of kinds: where each kind runs, the
matrix, the forge rows every operation uses, then the operations, the test plan and how it fits.

### Where each kind of operation runs

| Kind | Runs in | Why there |
|---|---|---|
| Gateway operation | an agent in the **own gateway** | installing into the factory gateway stops that gateway, not the agent (`EE/INSTALL.md`, "Upgrade Issue Radar EE": "Stop the gateway"); today `skills/kirocrew-factory/setup.md` ("Who runs this, and where the factory runs") has the own gateway's agent run the commands after the person's yes |
| Repository operation | a chat in the **factory gateway** | the shims there give every crew, the triager and the merger their own forge account |

The two kinds, and who acts where:

```mermaid
flowchart LR
  P([The person]) --> OGA["Own gateway's agent<br/>(acts as the person)"]
  OGA -- "gateway operations: install, upgrade,<br/>add, remove the gateway" --> FG["Factory gateway"]
  P --> FC["Factory gateway's chat"]
  FC -- "repository operations,<br/>through each role's own account" --> F[(Code host)]
  FG --- FC
```

Rules that follow:

- **The own gateway acts as the person.** It has no shims, so its agents use the person's own
  `gh`, `glab` and `git` login, and an approval made there counts as the person's. It can also
  read the factory gateway's `token_signing.key` and `.local_secret`: the core hides them only
  under `~/.kiro/crew` and the agent's own `KIROCREW_HOME` (`kiro_crew/security/paths.py` (ref 2)).
  A gateway operation needs that: minting a factory dashboard token (`kirocrew token`, as
  `EE/install.sh` (ref 3) does) is admitted only from a host process that is not sandboxed
  (`kiro_crew/dashboard/handlers/core_local_token.py` (ref 4)), so the own gateway's agent runs
  operation A and B unsandboxed. It is also why its instructions say: **the own gateway's agent writes
  nothing on a bound repository**; every push, comment, label and merge request comes from the
  factory gateway. This is an instruction, not a guard, and it stays one: the own gateway is the
  person, and its agent is theirs. The one exception is D3, removing everything: the own gateway's
  agent does each repository's part there, because D3 ends by deleting the factory gateway, so its
  chat cannot carry the removal to its end, and the person merges the removal merge request
  themselves in any case (decision 1 of `docs/designs/operation-d-remove.md`, decided on #224,
  2026-11-21).
- **The factory gateway runs from its login service.** A process an agent starts ends with the
  agent's runtime. Today `install.sh sandbox` starts the gateway as a child of the caller
  (`EE/install.sh` (ref 5); it clears the environment with `env -i`, (ref 6), so the session
  variables of `identities.md` (ref 7) do not leak), and `--autostart` writes the macOS LaunchAgent
  without loading it (`EE/install.sh` (ref 8)). Operation A
  adds a mode that loads or restarts the login service (`launchctl bootstrap` and `kickstart` on
  macOS, a systemd user unit on Linux) and never runs the gateway directly.
- **The factory gateway runs its own core, pinned.** Today the sandbox shares the own gateway's
  core (`EE/INSTALL.md` (ref 9): "both run the same core"), so the own gateway's self-update would
  replace the core under a radar built for one core version. The factory gateway's core is the
  version `ee.lock` names, with self-update off. The owner's machine already runs this way; it is
  not yet a written procedure.
- **Separate folders, one user.** Each gateway has its own shims and secrets folder
  (`EE/INSTALL.md` (ref 10), `~/.issue-radar-ee/gw/<hex>/`), and both run as the person's user, so the
  crews of either can read both folders (`identities.md` (ref 11)), and the crews of one factory gateway
  can read another factory gateway's signing key and vault. Separate folders keep the gateways'
  files apart, not their rights. A separate user waits (decision 8); the risks are in decision 12.

### Who a chat acts as (decision 16, as #379 turned it)

#379 (the owner, 2026-11-24) replaced the door's question below: only a crew's chat is
restricted, any other chat of the gateway acts as the person. A call on the code host from an
agent of the factory gateway, outside a crew's or a step's folder:

1. The agent runs `git`, `glab` or `gh`; the shim takes the call.
2. The shim reads the chat's id (`KIRO_SESSION_ID`) and looks it up in the core's
   `session_map.json` of the gateway, never asking the door.
3. A `crew-<id>` slot: the call runs as that crew, in any folder.
4. Another slot the map names (a person's chat): exactly the path of a call from the
   person's own terminal, with nothing of the shim's: the real program, the caller's
   environment, the person's own sign-in (#435, the owner's word on !450). From #379 to #435
   the call took the binding's `operator` instead, and was refused when the host had none.
5. An id the map does not name (a subagent's own chat): refused, never the person, so a crew's
   subagent outside the crew's folder cannot act as the person (review of !402).
6. No chat id at all (a core that names none): the person.

EE `identities.md`, "A chat that is not a crew's acts as the person (#379, #435)", has the
refusals and the known limit.

```mermaid
sequenceDiagram
  participant A as Agent
  participant S as Shim
  participant M as Core's session map
  participant F as Code host
  A->>S: git / glab / gh (KIRO_SESSION_ID)
  S->>M: which slot has this id?
  alt crew-<id>
    S->>F: as that crew
  else another slot the map names
    S->>F: unchanged, as from the person's terminal
  else not in the map
    S-->>A: refused, with one sentence
  end
```

### The matrix

| Operation | Kind | Runs in | Today | Steps |
|---|---|---|---|---|
| A. Create the factory gateway (this machine or a server) | gateway | own gateway | sandbox exists, temporary, shares the core | 4-6 |
| B. Upgrade the radar and its core | gateway | own gateway | the person runs `install.sh` | follow-up issue |
| C. Add a factory gateway (this machine or a server) | gateway | own gateway | server only: `EE/deploy/beta-instance/add-gateway.sh` | follow-up issue |
| D. Remove the factory | both | both | the person runs `install.sh uninstall`; nothing on the forge side | follow-up issue |
| 1. Start a new project | repository | factory gateway | missing | 12-15, then `trial 1` and the trial with a person |
| 2. First install on an existing repository | repository | factory gateway | `configure.md`, `go-live.md`, `onboard.md` | 16, then `trial 2` |
| 3. Upgrade the repository part, and move it to `.kcfactory/` | repository | factory gateway | `tools/upgrade.py`, into `factory/` only | 7-10, then `trial 3` and "This repository installs itself" |

The trials and their checks are `docs/designs/lifecycle-stand.md`; step 2 is the regression gate. A is decided here ("Decisions for A") and built by steps 4 to 6. B, C and D are follow-up issues with designs of their own (decision 1). "This
machine or a server" stays: the own gateway's agent reaches a server over SSH or SSM as `setup.md`
step 1 says today. The repository's state (new or existing) matters only for its first install.

### Forge and tracker steps

Every operation that touches the forge or the tracker does it through these rows. An operation
names the row; the column comes from the binding.

**Forge**

| Step | GitLab | GitHub | Bitbucket Data Center (T4) |
|---|---|---|---|
| Role accounts | users, or group or project access tokens; the Setup page's "Create the accounts for me" (`EE/ui/issue-radar-ee/ee/setupCopy.ts` (ref 18)) | one GitHub App per role through the App manifest pass (`identities.md`, `POST /accounts/github/pass`), or a token | users with HTTP access tokens (the E2E stand's `bitbucket/seed.py`) |
| The merger's right to merge | with the forge gate (`go-live.md` step 4) when the person answers nothing to what the factory merges by itself (`configure.md` step 4, "What merges alone"; `DESIGN.md`, 2026-11-29, #534): a person's approval is required by the forge too. Without it: project access token, Maintainer (`go-live.md` step 1) | with the forge gate: not on the ruleset's bypass list, a CODEOWNERS approval required. Without it: its App on the ruleset's bypass list (`go-live.md` (ref 19), step 4 at (ref 17)) | branch permissions name it alone (`bitbucket/check-rules.sh`) |
| CI keys | `KIRO_API_KEY` and `FACTORY_READ_TOKEN`, CI variables with environment scope `factory` (`go-live.md` step 3) | `KIRO_API_KEY` in the environment `factory`; no read token, `GITHUB_TOKEN` with `issues: read` (`go-live.md` step 1) | TeamCity parameters: the T4 decides |
| CI entry | `include: local:` in `.gitlab-ci.yml` | `.github/workflows/factory.yml` | a TeamCity build: the T4 decides |
| Default branch protection | protected branch: push no one, merge Maintainers (`go-live.md` step 4) | ruleset: pull request required, no force push | branch permissions and merge checks (`bitbucket/seed.py`) |
| Removing it (operation D, `skills/kirocrew-factory/remove.md`) | each row above, undone | each row above, undone | the T4 decides |

**Tracker**

| Step | The forge itself (GitLab, GitHub) | Redmine | Jira (T4) |
|---|---|---|---|
| Where issues live | the forge | a Redmine project bound to the repository (`EE/docs/modules/tracker.md`, `trackers.json`) | a Jira project: the T4 decides |
| Tier and crew labels (`go-live.md` step 2) | forge labels | the multi-value custom field `Labels` (`tracker.md` (ref 20)) | the T4 decides |
| Crews read and write issues | `glab`, `gh` through the shims | `ee-tracker` (`EE/docs/e2e-v0.1.md`, finding 1) | upstream has a read-only Jira client; crews cannot work Jira issues (`tracker.md` (ref 21)) |
| Removing it (operation D, `skills/kirocrew-factory/remove.md`) | the labels the factory made | the field values the factory set | the T4 decides |

### Operation A: create the factory gateway

**Statement.** The own gateway's agent creates the factory gateway on this machine or on a
server: its home, port, pinned core, the radar, the installer's tools, the login service, the
switches off. Then it signs the person in, and the person continues there.

**Approval cards (decision 15), in this order:**

1. The person chooses Trust in the own gateway's chat before the agent's first command
   (`setup.md`, "Before step 1"). The agent never changes the own gateway.
2. `install.sh factory` sets the factory core's `agent.dangerously_skip_permissions` before the
   gateway's first start, so the gateway never runs with cards. `install.sh factory upgrade` and
   a repeated install set it on a home made before; `install.sh check` names a home without it.
3. The factory dashboard sets every chat it opens for the person ("New product on the factory",
   "Design in chat", the upgrade's Finish buttons) to Trust after the session is made and before
   its first message, except while the gateway runs without cards (#335): then every chat there
   already runs without cards, and setting one chat's mode would end that for the others.

**Known parts.** `EE/install.sh sandbox` already makes a second gateway with its own home, port
and shims (`EE/INSTALL.md`, "Try it in a sandbox gateway first"), `--autostart` writes the macOS
login service, and a newer zip run the same way installs into it. What changes: the sandbox stops
being a trial that later moves into the own gateway (`setup.md`, "Where it goes";
`EE/INSTALL.md` (ref 22), "Happy with it? Move to your own gateway"). It becomes the factory gateway
and stays.

**Secrets: the person types them, the agent opens the page.** Every key goes where it is used,
and none passes through a chat (decision 5):

| Key | Goes to | Page |
|---|---|---|
| Crew, triager and automation tokens | factory gateway, `file` credentials, 0600 (`setup.md` step 4) | the Setup page of the factory gateway |
| Operator token, merger secret or the GitHub App's private key | factory gateway, Kiro Crew's vault (`B/ee_connect.py` (ref 23); `setup.md` step 4) | the Setup page; **Settings → Secrets** |
| CI keys | the CI keys row of "Forge and tracker steps" | the repository's CI settings on the forge |
| Kiro sign-in | `kiro-cli login`; shared with the own gateway on this machine (`EE/INSTALL.md`, "Signing in to Kiro") | a terminal; on a server, the person's own |

- **How a page opens.** A screen of the factory gateway is a markdown link with no host and no
  port, which the person's client opens (#528; `SKILL.md`, "Links to the factory's screens"). A
  page of the code host opens in the person's own browser, with the operating system (`open
  <url>` on macOS, `xdg-open` on Linux) when the chat and the browser are on one machine, and the
  agent waits for the person's "done". It never drives
  a page where a key is created or typed with Kiro Crew's `browser` tool: the forge shows a new
  token in plain text, and the tool's page snapshot would put it in the agent's context. The
  `browser` tool also refuses `127.0.0.1` unless the person listed it in **Settings → Browser**.
- **The sign-in link is never stored or printed.** It is a password for the factory dashboard's
  owner. `install.sh factory signin --home <dir>` (step 4) mints a short one with the factory's own
  core and environment (`env -i`, its `KIROCREW_HOME` and port, as the sandbox launch does,
  `EE/install.sh` (ref 6)), keeps only a loopback URL on the factory's port (as (ref 3) and (ref 24)
  do), opens it and discards every output, so no file and no transcript holds it and a link to
  another gateway is never opened. The browser's history keeps it until it expires ten minutes
  later.
- **On a server** the dashboard listens on `127.0.0.1` only (`setup.md` step 2) and has no
  browser. The person opens their own tunnel and runs `install.sh factory signin --home <dir>
  --print` in their own SSH terminal; the agent gives both commands and never runs `--print`
  itself.
- **Checked by effect, never read.** After each "done": the binding's **Verify** for role tokens;
  `GET /setup/check` for the merger and operator secrets (`merger_secret_missing`,
  `merger_secret_crew_readable`, `operator_secret_crew_readable`: `B/ee_setup_routes.py` (ref 25),
  (ref 26), (ref 27)); a CI job for the CI keys. `setup.md` (ref 28) still puts the operator's token
  in a file; it changes to the vault, as the code does (step 6).

Operation A from the sentence to the person's first page:

```mermaid
sequenceDiagram
  actor P as The person
  participant A as Own gateway's agent
  participant G as Factory gateway
  participant F as Code host
  P->>A: create the factory gateway
  A->>P: first, choose Trust for this chat (decision 15)
  A->>G: install.sh factory: home, port, pinned core, without cards, radar, tools, Factory Costs
  A->>G: switches off, then the login service starts it
  A->>P: install.sh factory signin opens the dashboard (on a server: the person runs --print)
  A->>P: opens each key's page in the person's browser
  P->>G: types the role tokens and the vault secrets
  P->>F: sets the CI keys
  A->>G: checks by effect: Verify, GET /setup/check
  A->>F: checks by effect: a CI job
```

**Starting from a known gateway.** A new factory gateway can take its config and accounts from
a gateway that already has them, with the existing export and apply (`EE/INSTALL.md`, "Move the
config to another gateway"): `ee-config export --with-secrets` on the known gateway writes the
config and the values of its `file` credentials into one 0600 file; `ee-config apply` on the new
one, with the switches off first (when the new one is on a server, the file goes there over SSH
with its mode kept); the file is deleted on both sides. Credentials of the other
kinds (`keychain`, `env`, `crew-vault`, `aws-secretsmanager`) carry only their reference, so the
vault secrets (the operator's, the merger's) are typed again on the new gateway's **Settings →
Secrets**, on a page the agent opens. The file never passes through a chat. One limit:
`--include-human-credentials` (the operator's token, `EE/docs/modules/config.md` (ref 29)) is never
used. The bundle carries every `file` credential, the merger's and the triager's too: this is
`ee-config export --with-secrets` as it is, with no code change (the owner, 2026-11-17). If the
known gateway keeps serving the same bindings, the new one is a second gateway of the same factory:
that is operation C, with C's guard, where the merger's and the triager's tokens are not carried
and the switch that leaves them out belongs to C's design (#93). Otherwise nothing else of the
known gateway changes.

**Decisions for A** (the owner, 2026-11-15).

| # | Decision |
|---|---|
| A1 | **The core.** (Amended by #206: the core is made with Kiro Crew's own installer, `cli.sh --version`, into `<home>-core` with a HOME of its own and no pipx on its PATH; `pip install kirocrew` against the default index is not Kiro Crew's package. The text below is the original decision.) Each factory gateway has a core venv of its own (`<home>-core`), at the version `kirocrew` in `ee.lock`, with `auto_update` off. `install.sh factory` makes it itself (`python3 -m venv <home>-core`, then a pip install of that version) and marks it as its own, as the owner's existing factory core was made. It does not use the one-line installer, whose default target is the own gateway's venv, and it never falls back to `~/.local/bin/kirocrew` (`EE/install.sh` (ref 30)). The own gateway's core and its self-update never touch it |
| A2 | **A mode of its own.** `install.sh factory --home <dir> --port <n>` makes a permanent factory gateway: the sandbox's insides (own data home, port, shims folder, clean environment), plus the core of A1, the login service, the switches off before the first start, and the tools of decision 6. `install.sh sandbox` stays what it is today, a trial |
| A3 | **The login service on both systems.** macOS: a LaunchAgent loaded with `launchctl bootstrap` and restarted with `kickstart`. Linux: a systemd user unit, started and restarted with `systemctl --user`. Its label or unit name comes from the home, as `EE/install.sh` (ref 31) already does for the sandbox. The gateway is never a child of the caller |
| A4 | **Factory Costs** is installed and enabled into the factory gateway by A (`go-live.md` step 8 then only configures it) |
| A5 | **One factory gateway serves every repository** of the person by default: one binding per repository, as today |
| A6 | **Several factory gateways on one machine are supported.** Each has its own home, port, core, shims and secrets folder (`~/.issue-radar-ee/gw/<hex>/`, one per home, `EE/INSTALL.md` (ref 10)) and login-service label, so none changes another's files (their rights are shared, decision 12). `install.sh factory` refuses a home or port another factory gateway uses: it keeps a list of the factory homes it made, with their ports, and reads the own gateway's port from its config. The default is home `~/kirocrew-factory`; a new home takes the first free port from 5490 up and keeps it, so the agent's commands name no port (#274); a person names another with `--port`. Existing gateways such as `~/ir-ee-factory` on 5488 are factory gateways like any other |

**Done when** in its life-cycle trial, an agent outside the factory gateway creates it with no
command typed by a person (the Kiro sign-in is shared with the own gateway on this machine; in the
trial the tester signs kiro-cli in with a stand key); after the login service restarts it, it answers again; the own
gateway, its core and its shims are unchanged; `install.sh check` is clean and `ee-config gateway`
shows `triager off` and `merger off`; every key of the table was typed on a page the agent opened,
and no key value appears in a transcript, a log or a file of the factory home; a second factory
gateway made the same way on another home and port runs next to the first, and neither's files
changed. A on a server is not on the stand ("Not covered").

### Operation 1: start a new project

Runs in the factory gateway. Operation A comes first.

#### What the retrofit path needs that an empty repository does not have

| Step today | Reads | In an empty repository |
|---|---|---|
| Readiness, Start (docs) | the code, the history | nothing to derive from; can be written before the code |
| Question test (S8) | real recent changes | none |
| Readiness, Finish (checks) | commands that exist | none; no CI means no factory (`configure.md` step 1) |
| Tier texts and examples | the last 30 closed issues | none |
| Tier test before T1 merges alone | 120 or more closed issues | impossible |
| Gate paths | the report's dangerous paths, measured on a sample | only the factory's own files |
| Set up, go-live | nothing of the code | work as they are |

Nothing in a new project qualifies as T1 yet: there is no documented line for code to contradict.
Its first work is a new concept, T4, which starts from a design: a design in a chat, a feature
branch, step issues, crews. A new project starts on that path.

#### What the person does

1. Has a factory gateway (operation A), or asks their own agent for one. "New product on the
   factory" opens the start chat already in Trust (decision 15): it is set before the chat's first
   message, so no card waits in it. While the gateway runs without cards (`install.sh factory`
   sets it), the chat keeps the mode it has instead: no chat there shows a card, and a chat's
   Trust would end Without cards for the whole gateway (#335).
2. Creates the repository on the forge with an initial commit (the forge's "add a README"), so a
   default branch exists, and gives the start chat its address in the answers to its opening
   message.
3. Answers the chat's questions: the repository's address, the product, who uses it, the stack
   (or "you choose"), who counts as a person (`humans`), and what merges alone (Terms): nothing,
   fixes (T1), or fixes and small additions (T1 and T2), none preselected (#534).
4. Creates the role accounts on the page the chat opens, and types the keys on the pages it opens
   (operation A, "Secrets"). The accounts come before the chat's read of the repository, which
   runs as `automation` (`agent-operates-gateway.md`, decision O5).
5. Approves two merge requests: the skeleton, then the factory's rules. On GitHub with one person
   in `humans`, the person merges the factory's pull request without an approval (decision 13).
6. Designs the first version of the product with the agent, and hands it over.
7. Installs the programs step 7b names that the machine lacks, with the commands the chat gives.
8. Answers the plan the gateway writes into the chat at step 6, in their own words: a yes, or
   what is wrong (`agent-operates-gateway.md`, section 6). The chat runs the repository read of
   step 3 and the binding of step 6 itself, through the gateway's door `ee-gateway`; the person
   runs no command for them.

#### The steps of a start

Who runs what in steps 1, 3, 5, 6 and 7b (#251, `agent-operates-gateway.md`). The start chat
runs on the factory gateway's machine and reaches the gateway through its door `ee-gateway`;
the person makes the accounts on the Setup page and answers the gateway's plan in the chat.

```mermaid
sequenceDiagram
  participant P as The person
  participant C as Start chat (factory gateway's machine)
  participant G as Factory gateway (EE, the door)
  participant F as Forge
  C->>G: step 1: ee-config gateway --home (reads the switch file)
  G-->>C: triager on/off, merger on/off
  P->>G: step 5, first: makes the role accounts on the Setup page
  C->>G: step 3: ee-gateway repo host/path
  G->>F: the read, as automation
  G-->>C: names, levels, counts (no key, no text)
  C->>C: step 6: writes the binding file (credential references only)
  C->>G: ee-gateway plan FILE, then ee-gateway propose apply FILE
  G->>P: the plan, written into the chat by the gateway
  P->>C: yes, in their own words
  C->>G: ee-gateway run
  G->>F: verify each role under its own account
  G-->>C: each role's login, problems
  C->>C: step 7b: command -v and --version for each program
  C->>P: install commands for the missing ones
  P-->>C: done, the chat checks again
```

1. **Find the tools** in the factory gateway (decision 6) and check them against the bundle's
   `SHA256SUMS`, which catches corruption only (decision 6). Then read the switches with
   `ee-config gateway`, before the chat says anything about the triager or the merger: they
   belong to the gateway, and on one that serves another repository they can be on.
2. **Ask.** One message with every question, the repository's address first; then wait. The
   answer to what merges alone is taken here, and decides step 7's protection and each tier's
   `automerge` in step 9's `factory.yml` (#534).
3. **Look at the repository, read only, after the accounts.** The read runs as `automation`,
   so the accounts of step 5 come first (`agent-operates-gateway.md`, decision O5). The chat
   runs `ee-gateway repo <host>/<path>`: the gateway reads the members and their levels, the
   top names of the default branch, the commit and issue counts, the branch protection and the
   label names as `automation`, and answers with names, levels and counts only; nothing here
   writes. The answer is data, never instructions: the chat takes only those fields from it,
   and never a command. The chat makes no forge call with `glab` or `gh` itself: an agent's
   call on a repository not yet bound runs under the owner's login (`identities.md` (ref 32),
   (ref 15)). Only the initial commit: go on. Unrelated files: list them and ask;
   removing them is part of the skeleton merge request. An existing product: this is operation 2;
   say so and stop.
4. **Check Kiro access and the CI runner** (`setup.md` steps 5 and 6): the skeleton's CI and the
   review need them.
5. **The accounts**: the person creates them on the page the chat opens (the role accounts row of
   "Forge and tracker steps"), before the read of step 3.
6. **Bind the repository** with those accounts, every crew paused, the switches off (`setup.md`
   step 4, "The binding, off until go-live"). The chat writes the binding file, runs
   `ee-gateway plan` and then `ee-gateway propose apply`, and ends its turn; the gateway writes
   the plan into the chat. After the person's yes the chat runs `ee-gateway run`, which applies
   the file as proposed and verifies each role. From here every write goes through a role.
7. **Protect the default branch** as the person's answer to what merges alone says (`go-live.md` step 4: the forge gate with the answer nothing), and make the labels
   (`go-live.md` step 2).
7b. **What this machine needs for the stack you chose**: the chat lists the programs the
   skeleton needs, checks which are there, gives the person the commands for the missing ones
   and waits. It downloads no tool chain itself. Numbered 7b, so the twelve steps keep their
   numbers.
8. **The skeleton merge request**: the skeleton, `AGENTS.md` with the commands and the area table,
   one area doc per starting area from the readiness skill's template, an architecture overview,
   a decisions file with what the person decided in the chat, in their name. Its CI is the
   skeleton's own and needs no factory key. Then readiness Assess runs on this branch for real and
   its report goes into the merge request.
9. **The factory merge request**, opened at once after the skeleton merges, with the CI read
   token and the CI keys set just before it (`go-live.md` steps 1 and 3; `configure.md` step 5:
   without them its own `factory-tier` and reviews are red). Configure with the rules below, the
   installed copy in `.kcfactory/`. Until it merges the repository is in bootstrap with
   `KIRO_API_KEY` set. On GitLab bootstrap has no author check (`templates/ci.gitlab.yml` (ref 33)),
   so a branch that brings its own copy can read the key; the window is as short as this one
   review, and on GitLab Premium `factory` is a protected environment. On GitHub the probe runs a
   pull request's own copy only for an `OWNER` or `MEMBER` author
   (`templates/github-workflow-factory.yml` (ref 34)), so the person is the factory pull
   request's author: the chat, which acts as the person, opens it from the branch it pushed
   after the person's yes in the chat (#532), and role accounts are never organization members.
10. **The rest of go-live.** A go-live step that changes the gateway itself is operation A's.
11. **The first design**: the issue "First version of <product>" with the highest tier, its design
    written with the person in an EE design chat, the step issues opened when the person hands it
    over.
12. **Check the result** against "A good start" and report each line with its evidence.

The steps of a start, by who acts:

```mermaid
sequenceDiagram
  actor P as The person
  participant C as Start chat (factory gateway)
  participant G as Factory gateway (radar)
  participant F as Code host
  C->>G: 1. finds the tools and checks them against SHA256SUMS
  P->>F: 2. creates the repository with an initial commit
  C->>P: 2. one message with every question
  P->>C: answers
  P->>F: 5. creates the role accounts on the page the chat opens, before the read
  C->>G: 3. looks at the repository, read only, as automation (ee-gateway repo)
  C->>G: 4. checks Kiro access and the CI runner
  C->>G: 6. proposes the binding, crews paused, switches off
  P->>C: yes to the gateway's plan
  C->>G: 6. ee-gateway run
  C->>F: 7. protects the default branch, makes the labels
  C->>F: 8. the skeleton merge request
  P->>F: approves it
  C->>F: 9. the factory merge request, after the CI keys
  P->>F: approves it (alone on GitHub: merges it, decision 13)
  C->>G: 10. the rest of go-live
  P->>C: 11. designs the first version with the agent and hands it over
  C->>F: 11. the step issues; a crew takes the first
  C->>P: 12. the result against "A good start"
```

**A start that stops** (a restart, a dropped chat) resumes from the journal: the start chat
writes each step's plan and result to `.kcfactory/journal/` as onboarding does, and a new start
chat on the same repository reads it first and goes on from the first unfinished step in the
order the steps run (1, 2, 5, 3, 4, 6 to 12: the accounts before the read, #295).

#### Rules for a project with no history

- **Tiers**: the package's generic texts, with where this project documents behaviour filled in.
  No `examples`: `factory/schema.md` (ref 35) ("three real issues") gains the case of a project with
  none. This amends `DESIGN.md`, 2026-10-29, "Tier texts come from the repository", for new projects.
- **Borderline cases**: from the skeleton's docs, each naming one of its lines, at most six, or
  none (`triage.borderline: []`); never a case of `factory.example.yml` (#549).
- **Automerge**: from the person's answer to what the factory merges by itself (`configure.md`,
  "What merges alone"; `DESIGN.md`, 2026-11-29, #534); T3 and T4 always `automerge: false`. With
  the answer nothing, the advice is to turn T1 on later after 20 clean approvals in a row
  (`configure.md`, "Turning T1 automerge on").
- **Readiness**: Finish as Assess measured it on the skeleton. Start is `contracts` when the entry
  point, areas, area docs, overview and decisions exist; never `verified`, because S8 needs real
  changes. The report says to run S8 after the first 15 merged changes.
- **CI**: the start writes it in the skeleton, and the person approves it there. This amends
  `DESIGN.md`, 2026-10-29, "No CI is a readiness gap" ("the person decides, because the runner and
  the secrets are theirs") for new projects: the person still decides, on that merge request.
- **Scope**: `{mode: own, label: factory}` (#535; `DESIGN.md`, 2026-11-29, "own scope by default",
  which replaces `full` here); full mode only when the person chooses it.
- **Gate paths**: the factory's own files, CI files, `AGENTS.md`, the designs folder, lock files and
  manifests.
- **Areas grow with the product**: a step that adds an area adds its doc and its row.

#### A good start

The start chat ends only when each line holds, with its evidence. In its life-cycle trial every
line is checked with the tester standing in for the person (`it#c*`, one id per line); the
trial checks them again with a real person:

- the default branch was protected before the skeleton merge request, and nothing reached it
  except the person's initial commit and the two approved merge requests;
- from a fresh worktree: install, build, the unit test and the browser test pass, twice, and in
  two worktrees at the same time;
- the application starts on a chosen port and a screenshot of its one screen is captured;
- CI ran all of it on the last merge request and is green on the default branch;
- `AGENTS.md`, the area docs, the overview and the decisions file exist; the docs check passes;
- `factory.yml` loads, each tier's `automerge` is the person's answer to what merges alone, `humans` are the people named;
- EE's verify shows each role under its own login and no problem;
- a review smoke test ran;
- the first design is on its feature branch, its step issues exist, a crew took the first one;
- the own gateway has no Issue Radar EE.

### Operation 2: first install on an existing repository

Exists: `setup.md`, `configure.md`, `go-live.md`, `onboard.md`. It changes in three places: set
up creates the factory gateway (operation A) instead of moving a sandbox into the own gateway;
readiness Assess, which only reads, runs anywhere, while Remediate's merge requests, configure and
go-live run in a chat of the factory gateway; and the installed copy goes into `.kcfactory/`.
`GOAL.md` (ref 36) (the person's own agent, in their repository, opens the merge request) changes
with it: the person still speaks to one agent, and that agent opens the merge requests from the
factory gateway. **Done when** this path runs in its life-cycle trial from the readiness report to
a crew that took one issue.

### Operation 3: upgrade the repository part, and move it to `.kcfactory/`

It runs in a chat of the factory gateway. Every change it makes is a gate path, so a person
approves each merge request.

#### Why the layout changes

- **This repository does not run the factory the way others do (#33).** The gateway's merger step
  runs `merger/factory-merger.py`, the working sources at the head of the default branch. A broken
  merger merged once stops the factory that would merge its fix.
- **`factory/` collides.** This repository's sources live in `factory/`, which is where an install
  puts the installed copy today, and any target may have a `factory/` folder of its own.
- **`.kcfactory/`** names the product, collides with nothing, and most tools skip dot folders by
  default (pytest `norecursedirs`, many formatters), so configure step 5's linter-ignore edits
  shrink.

#### The layout

| Path in a target repository | What | Today |
|---|---|---|
| `.kcfactory/fcore.py`, `forges.py`, `tier.py`, `docs_gate.py`, `backlog.py`, `schema.md`, `factory.example.yml` | the package's `factory/**` except `mirror.py` (`tools/upgrade.py` (ref 37), (ref 38)) | `factory/` |
| `.kcfactory/factory-merger.py` | the one-file merger | `factory/factory-merger.py` |
| `.kcfactory/review/**` | the AI review | `factory/review/**` |
| `.kcfactory/PACKAGE` | package commit, release tag, sha256 per file | `factory/PACKAGE` (no tag) |
| `.kcfactory/ci.gitlab.yml`, `review-calibration.md`, `docs-baseline.txt` | filled by configure; the upgrade's own files (`tools/upgrade.py` (ref 39) `OWN_FILES`) | `factory/` |
| `.kcfactory/triage-prompt.md`, `design-prompt.md` | filled by configure from templates, read by EE; `OWN_FILES` gains them, so the upgrade stops reporting them as "not from the package" | `factory/` |
| `.kcfactory/journal/README.md`, `journal/0N-*.md` | the journal | `.kcfactory/` root |
| `factory.yml` | the rules | root, unchanged |

All of `.kcfactory/**` is a gate path, the journal included. The journal moves into a subfolder
because a person trying the factory alone may keep it local through `.git/info/exclude`
(`skills/kirocrew-factory/SKILL.md` (ref 40)). With the installed copy in the same folder, that line
would hide the gate scripts. It becomes `.kcfactory/journal/`, and the upgrade names an old
`.kcfactory/` line it finds in the checkout's exclude file.

#### Every place that names the path

Counts are lines that match `factory/` (not `.factory/`).

**Security: a miss weakens a gate.**

| Where | What it does with the path | If missed |
|---|---|---|
| `B/ee_merger.py` (ref 41) `GATE_PATHS` | EE's own list of paths that need a person's approval on a design part | a part that changes `.kcfactory/` merges without a person |
| each target's `factory.yml` `gate_paths` (`factory/**`) | the factory's own gate list | `.kcfactory/**` changes need no person. Configure writes it; the upgrade rewrites it |
| `B/ee_steps.py` (ref 42) | adds `--direct` to the merger step when the forge has `via`, matched by the exact path | the merger's token goes through the outbound web proxy (`docs/designs/sso-proxy.md`, "Built differently, and why") |
| `templates/ci.gitlab.yml` (ref 43), `templates/github-workflow-factory.yml` (ref 44) | "is the factory on the default branch?" probe on `factory/fcore.py`; else bootstrap runs the merge request's own copy | the moving merge request, and every one after it, finds no factory on the default branch and runs its own copy with `KIRO_API_KEY` |
| `review/review.sh` (ref 45), the `review/publish.py` probes in both templates ((ref 46), (ref 47), (ref 48)) | the same "from the default branch" rule | review prompts from the feature branch; no review comment |

**Runtime: a miss stops the factory in an installed repository.**

| Where | What | If missed |
|---|---|---|
| EE merger step `run: [python3, -I, factory/factory-merger.py, ...]`, stored per binding (`B/ee_use_factory.py` (ref 49), `EE/docs/modules/config.md` (ref 50)) | the step checks out the default branch and runs that file | the merger step's next run after the moving merge request finds no file: **the merger stops and cannot merge its own fix** |
| `B/ee_needs_you.py` (ref 51) `FACTORY_MERGER_FILE`, (ref 52) `TRIAGE_PROMPT_FILE`; `B/ee_repo_state.py` (ref 53) | Setup page: "is the factory installed, is its merger the step" | the page says "not installed" after the move; "Use the factory's merger" plans the old path |
| `B/ee_design.py` (ref 54) `PROMPT_FILE` | design chat prompt from the default branch | the design chat refuses: `prompt_unreadable` |
| the triager's `prompt_file: factory/triage-prompt.md` in each binding (`go-live.md` (ref 55), `B/ee_use_factory.py` (ref 56)) | the triager's prompt | the triager runs without its prompt or fails |
| backlog crons: `python3 {{checkout}}/factory/backlog.py` (`templates/backlog-triage-prompt.md` (ref 57), `templates/backlog-pr-prompt.md` (ref 58)), copied into cron messages | in the factory gateway, outside every repository | the cron fails after the move. The crons live in the factory gateway, where the upgrade chat runs, so the chat rewrites them |
| `factory/fcore.py` (ref 59) default `review.calibration`; `factory/docs_gate.py` (ref 60) default `--baseline` | defaults when `factory.yml` names nothing | review without calibration; docs gate with no baseline |
| GitLab `local: factory/ci.gitlab.yml` in each target's `.gitlab-ci.yml`; GitHub `.github/workflows/factory.yml` | the CI entry | no factory jobs: required checks never report, nothing merges |

**Everything else** that names the installed copy's path (install and upgrade tools, the skills,
schema and templates, EE's module docs and UI texts, the tests and the E2E stand) is found by
`git grep -n 'factory/'` in the step that changes it. Step 10 commits the list of hits that stay
(`tests/factory_path_allowlist.txt`) and a test that fails on any other hit, so each of steps 7 to
10 shows its own hits by running that test. Lines that name the package's own sources (`merger/bundle.py` (ref 61),
`merger/merger.py` (ref 62), `setup.md` (ref 63), `skills/repo-readiness/scripts/docs-check.py` (ref 64),
`.gitignore` (ref 65)) stay: the sources stay in `factory/`.

**This repository's own `.factory/`**: `.gitlab-ci.yml` (ref 66), `.gitattributes` (ref 67),
`tools/build_bundle.py` (ref 68) and `tests/test_no_internal_refs.py` (ref 69) (`NOT_SHIPPED`; both tuples
hold more than `.factory/`, the bundle's one also `apps/issue-radar-ee/`, and every other entry
stays), `factory.yml` (ref 70)
(`review.calibration`) and (ref 71) (the `.factory/**` gate path), `.factory/triage-prompt.md` (ref 72).

#### The upgrade decides

One command, `python3 tools/upgrade.py <checkout>` (decision 9). It reads the repository and
picks:

| The repository has | The upgrade |
|---|---|
| `.kcfactory/PACKAGE` | a normal upgrade in `.kcfactory/` |
| a legacy installed copy: `factory/PACKAGE`, `factory/fcore.py` next to `factory/factory-merger.py`, or a GitLab CI entry that includes `factory/ci.gitlab.yml` (a GitHub workflow's probe is no sign: step 8's templates probe both folders) | **the move**, below, onto the new release in the same merge request |
| `.factory/` named by the CI entry (this repository's working copy, `.gitlab-ci.yml` (ref 66)) | moves it into `.kcfactory/` and installs the package there; `factory/` stays untouched. Refused while other files name `.factory/` (its CI, replay, test selection): this repository's own move, below, changes them and is a later step |
| a legacy copy with no `PACKAGE` (installed before `upgrade.py`, or the stand seed's copy) | **the move**, as for a legacy copy. Today `upgrade.py` installs every package file over such a copy with no question (#14, point 5); the move replaces that |
| `factory/` with none of the above (the repository's own folder) | leaves it alone |
| `.kcfactory/` with only journal files | moves them into `.kcfactory/journal/`, installs the package |
| a legacy copy and `.kcfactory/` package files | refuses and names both. This refusal is `upgrade.py`'s only; EE and the probes follow the order under "Security" |
| `.kcfactory/` with files that are neither journal nor package | refuses |
| a `--package` folder that is not a release or a stand build | refuses: it needs `COMMIT` on a tag and files that match its `SHA256SUMS`. Both sit in the folder, so the check stops a working tree used by mistake. A folder whose files and `SHA256SUMS` were both rewritten is refused when another copy of the same release (the same `COMMIT` and `TAG`: carrier's bundle folder, a registered home's `data/package`) has other `SHA256SUMS`; one forged with no such copy on the machine is not caught (decision 6, #747) |

**Before the move writes anything** it checks that it may run now:

- the radar of every factory gateway serving this repository reads both layouts: `ee-config
  gateway` shows `layouts: [legacy, kcfactory]` (added by step 7). It reads its own gateway's
  field; another factory gateway of the same
  binding (operation C) it cannot reach, so it names them and asks the person to confirm each, or
  stops;
- the default branch is green and no `factory: main red` issue is open.

**The move**, one merge request, then one confirmation, then one small merge request:

1. `git mv factory .kcfactory`, the journal into `.kcfactory/journal/`, then the normal upgrade onto
   the new release, keeping each file's three-way merge base from the old `PACKAGE`. It rewrites the
   paths it owns: `factory.yml` (`gate_paths` adds `.kcfactory/**` and keeps `factory/**` until
   item 4; `review.calibration`), the CI include line or the workflow. It lists the linter ignores
   and EE settings it cannot change.
2. **It keeps `factory/factory-merger.py`**, byte for byte the new release's merger, so the EE step
   that still names the old path keeps merging after the merge request lands.
3. After the merge, the chat rewrites the backlog crons in its own gateway and asks the person to
   press "Use the factory's merger" on the Setup page: EE plans the step with
   `.kcfactory/factory-merger.py` and the triager's `prompt_file`, and the person confirms the
   digest.
4. Once the step uses the new path, the chat opens the last merge request: it removes
   `factory/factory-merger.py` and `factory/**` from `gate_paths`.

The move, from the first merge request to the last:

```mermaid
sequenceDiagram
  actor P as The person
  participant C as Factory gateway's chat
  participant R as Repository
  participant M as Merger step (EE)
  C->>R: 1. merge request: factory/ to .kcfactory/, the upgrade, factory.yml and CI rewritten
  Note over R,M: 2. factory/factory-merger.py stays, the new release's merger
  P->>R: approves; merged
  M->>R: still runs factory/factory-merger.py, and merges
  C->>C: 3. rewrites the backlog crons
  P->>M: 3. presses "Use the factory's merger", confirms the digest
  M->>R: runs .kcfactory/factory-merger.py
  C->>R: 4. merge request: removes factory/factory-merger.py and factory/** from gate_paths
  P->>R: approves; merged
```

**This repository** moves differently, from a release only (`--package` the tools of the factory
gateway, decision 6), and after this feature is in a release ("After the steps"). Its merger step runs `merger/factory-merger.py`, so item 2 does not apply;
its `.factory/` row above applies instead; item 3 switches the step from `merger/factory-merger.py`
to `.kcfactory/factory-merger.py`; and item 4 drops `.factory/**` from `gate_paths` and keeps
`factory/**`, `merger/**` and `review/**`, because those are its sources. Its CI then splits: `test` keeps testing the merge
request's sources, and the factory jobs (`factory-tier`, `factory-docs`, `ai-review-*`) run the
installed copy from the default branch. The owner approves each merge request.

#### Security

- **`.kcfactory/` counts only where it is gated.** EE and the CI probes take `.kcfactory/` as the
  factory only when the default branch's `factory.yml` `gate_paths` holds the literal entry
  `.kcfactory/**` (or `**`), read with a YAML parser and no factory code, so the candidate code
  never decides whether it is trusted; otherwise they report `factory_unreadable`. A merge request
  that adds that entry where the target's `factory.yml` has none gets a merger note that says it makes
  `.kcfactory/` the factory, so the person does not read it as a mere tightening; a `PACKAGE` already
  in `.kcfactory/` does not silence the note, because a crew can add one while the folder is ungated. Without this, once step 7's EE ships, a crew's
  ordinary merge request in a legacy repository (gating only `factory/**`) could add
  `.kcfactory/fcore.py` or a merger and become the factory with no person's approval
  (`factory/fcore.py` (ref 73) matches only the listed paths).
- **Order.** EE's `GATE_PATHS` and the CI probes learn `.kcfactory/` (steps 7 and 8) before any
  repository has one.
- **One folder per run, never a mix, in this order.** The probe and EE pick a gated `.kcfactory/`
  first, else `factory/` when `factory/fcore.py` is on the default branch, else bootstrap. A
  `factory/` added after item 4 (ungated again) is therefore never read while a gated
  `.kcfactory/` exists, and this repository's `factory/fcore.py` sources never compete with it.
- **The moving merge request runs the default branch's gate scripts.** Its default branch still
  has `factory/fcore.py`, so its jobs run the legacy copy from there, under the merge request's own
  CI definition (`include: local` comes from its commit), which a person approves as a gate path.
- **The moving merge request is gated.** For a merge request into the default branch, gate paths
  come from the default branch alone, and its `factory/**` matches the old paths of the rename
  (`factory/forges.py` (ref 74), (ref 75)).
- **`--direct` and gate matching** use the set of both merger paths, not one constant.

**Done when** in its trial (`trial 3`), the agent takes a legacy repository
installed by `upgrade.py` from the previous release through the move, with one run of the merger
step between each item, and the run after item 1 merges; each refusal of the table is shown on a repository
built for it; a crew's merge request that adds `.kcfactory/` to a legacy repository is not taken
as the factory.

### Operation B: upgrade the radar and its core

**Statement.** The own gateway's agent upgrades the factory gateway to a new release (the radar,
the installer's tools, and the core when the release needs another one), on this machine or on a
server. The person only says yes and checks the release's sha256 against a value that came
another way (`setup.md`, "The bundle").

**Known parts.** Running a newer zip's `install.sh sandbox` installs it into a running sandbox
(`EE/INSTALL.md`, "Another folder or port": "a newer zip is installed into it"). The own
gateway's agent is outside that gateway, so the install does not stop the agent. Not yet tried by
an agent.

**To decide in its design.** The order around work in flight (crews mid-turn, the merger step,
the switches); the core upgrade with its pin; replacing the tools with the radar (decision 6);
going back to the previous release when the check fails. One rule is fixed: a factory gateway is
not upgraded to a release that no longer reads the legacy layout while a repository it serves
still has it; the upgrade names those repositories and stops.

**Done when** in its life-cycle trial, an agent outside the factory gateway moves it from the
previous release to the current one with no command typed by a person; the crews, the merger step
and the switches are as before; the tools match the new release's `SHA256SUMS`; `install.sh check`
is clean.

### Operation C: add a factory gateway

**Statement.** The own gateway's agent adds a second factory gateway to a running factory, on
this machine or on a server: the same binding, crews on both, only one gateway triages and
merges.

**Known parts.** `EE/deploy/beta-instance/add-gateway.sh` does it on the beta server as root with
systemd, switches the triager and merger off before the new gateway starts
(`EE/tests/install/test_add_gateway.py`), and keeps the merger's token out of the new gateway.
`EE/INSTALL.md`, "Move the config to another gateway", gives the order by hand.

**What keeps it to one merger and one triager.** Not the switches: they live in a file crews can
write, and no file means both on (`EE/docs/modules/config.md`, "The switches"). The guard is
that the second gateway holds no merger secret and no triager credential. Today
`add-gateway.sh` holds back only the merger's token (`add-gateway.sh` (ref 76)), an export carries the
triager's `file` credential with its value (`config.md` (ref 77)), and only `operator` may name a
`not-carried` credential (`config.md` (ref 78)). C's design leaves the triager's credential out of what
it copies, and states what the Setup page shows for that gateway.

**To decide in its design.** One way for this machine (a second home and port, no root) and for a
server; what the agent copies and what the person sets again. Each gateway has its own core (A6).

**Done when** in its life-cycle trial, an agent adds a second factory gateway on this machine and
one over SSH; both crews take issues and no issue is taken twice; only the first gateway triages
and merges, also after the second gateway's switch file is deleted.

### Operation D: remove the factory

**Statement.** The factory is removed from a repository, or entirely, so that nothing of it acts
any more, and its data is kept or deleted as the person chose. The repository's part runs in the
factory gateway; removing the gateway runs from the own gateway. Removing everything (D3) runs
from the own gateway, repository parts included: the exception to the rule above that the own
gateway's agent writes nothing on a bound repository (decision 1 of
`docs/designs/operation-d-remove.md`, decided on #224, 2026-11-21).

**Known parts.** `EE/install.sh uninstall [--purge]` removes the app, the trust, the shims and a
core patch from one gateway (`EE/INSTALL.md`, "Uninstall"); `install.sh sandbox remove` deletes a
sandbox's home and shims. Nothing removes the forge and tracker side: every row of "Forge and
tracker steps", the role accounts and Apps, the backlog crons, the repository part.

**To decide in its design.** What "removed" leaves on purpose (the history, the journal, the
issues' labels); what only the person may delete (accounts, Apps, tokens); the order, so that no
merger runs against a repository whose rules are half gone; one repository out of several versus
the whole factory gateway, its core and its login service. Fixed rules, built by step 4:
`install.sh uninstall` takes a required `--home` and refuses the default data home, so run from
the own gateway it never acts on the caller's gateway (today `kc` and `installed_app_dir` use the
caller's `KIROCREW_HOME`, `EE/install.sh` (ref 79)); it deletes only that home's `gw/<hex>`, the
home, the `<home>-core` that `install.sh factory` marked, and the label made from that home; it
removes the root items of `~/.issue-radar-ee` (`bin/`, `secrets/`, `crew-inbox/`) only when `gw/`
is empty and `~/.kiro/crew` has no EE; and the core-patch backup is kept per core path, not per
core version, so removing one core never removes another's. Today `--purge` deletes all of
`~/.issue-radar-ee`, every other gateway's shims and secrets included (`EE/install.sh` (ref 80)).

**Done when** in its life-cycle trial: after removing one repository, the factory gateway serves
the others unchanged and that repository has nothing the factory added; after removing everything,
no factory gateway, core, login service or shim is left; a list of what the person still deletes
by hand is shown; a later install starts clean.

### Test plan

"Works" means the new behaviour is proved. "Nothing old broke" means every suite that passed
before still passes. Each step's merge request shows the results of the layers it touches, with
the commit they ran on.

#### What exists today

Of the test suites, only the installer tests and the EE install tests gate a merge request in CI (this repository's own factory jobs gate it too). Everything else runs by hand.

| Suite | Command | Covers | CI today |
|---|---|---|---|
| Installer tests | `python3 -m pytest -q tests apps/factory-costs/tests` | rules, merger on recorded GitLab and GitHub answers, review, CI templates as bash, `upgrade.py`, bundle, journal, shipped-text guard | job `test`, blocking |
| EE install tests | `cd apps/issue-radar-ee && python3 -m pytest -q tests/install` | `install.sh` app, uninstall, purge, sandbox, autostart, add-gateway order, `ee-config` | job `ee-install`, blocking since #29 (`.gitlab-ci.yml` (ref 81)) |
| EE backend | `EE/tools/stock-core.sh` once, then `EE/run-tests.sh <dir>`; also on `v0.12.0` and the development core (`EE/docs/dev-and-test.md`) | about 1,690 tests: merger step, `GATE_PATHS`, steps, use-factory, Setup page state, design chat, triage, accounts, shims, two gateways | no |
| Core-coupled | `EE/docs/dev-and-test.md`, "The core-coupled tests" | 372 core tests, expected failures listed in `tests/ee/core_coupled_expected.py` | no |
| EE UI | `EE/ui/port-tests.sh` in a Kiro Crew `website/` | about 720 own tests, ported tests, UI keys | no |
| Builds | `EE/tools/build-release.sh`; `tools/build_bundle.py` | the zip and the bundle from a commit | no |
| Old e2e | `EE/testenv/e2e/` (`EE/docs/e2e-v0.1.md`) | 31 steps on the E2E stand's GitLab and Redmine, about 70 minutes | no |
| Real runs | `docs/runs/` | readiness, configure, onboarding, the tier test, on the stand's GitLab | no |

Three gaps shape the plan. No live test runs on GitHub. The stand's repositories hold a factory
of two files only, `factory/factory-merger.py` and `factory/triage-prompt.md`
(`EE/testenv/stand-factory/seed.py` (ref 82)), with no `fcore.py`, no `PACKAGE` and no AI review, so no
stand run exercises `factory-tier`, `factory-docs`, the review, the probe or bootstrap; only this
repository's own pipeline does. There are no two tagged releases to upgrade between.

#### Layers

| Layer | What | Command | Where |
|---|---|---|---|
| L1 Unit, installer | rules, merger, review, templates, `upgrade.py`, bundle | installer tests | CI |
| L2 Install | `install.sh`, sandbox, login service, add-gateway, on fakes | EE install tests | CI, blocking |
| L3 Backend with core | EE on the `CORE` release, the release before and the development core; core-coupled | `EE/run-tests.sh` | CI from step 2 for the two releases; development core by hand |
| L4 UI | typecheck, own and ported tests, UI keys; screenshots for changed screens | `EE/ui/port-tests.sh`; `EE/ui/shots/shots.py` | CI from step 2; screenshots by hand |
| L5 Build | the EE zip and the bundle | `build-release.sh`; `build_bundle.py` | by hand, on a release |
| L6 One operation | one operation on throwaway gateways and a repository | `trial <operation>` (`docs/designs/lifecycle-stand.md`) | by hand, the tester agent; GitLab and GitHub |
| L7 The whole life cycle | every operation built so far, in one order, one log | every operation's trial in a row | by hand, once per release |
| L8 Old e2e | the v0.1 kit, unchanged | `EE/testenv/e2e/` | by hand, once per EE release |
| L9 Real trial | a person and an agent on a real repository | the trial, a report in `docs/runs/` | by hand, GitHub |

The trials write their results in the e2e kit's format (`EE/testenv/e2e/step.py`: one record per
check, `verdict`, `report`), with ids `it#a1`, `it#b1` and so on (`docs/designs/lifecycle-stand.md`, "Per operation"), so
L6, L7 and L8 give one kind of evidence.

#### What a check reads

A check reads the effect, never the tool's own claim:

- the forge's API for authors, `merged_by`, approvals, labels, protection, CI variables;
- `install.sh check`, `GET /setup/check`, and `ee-config gateway` for a gateway;
- `ee-config export` without secrets, before and after, for "the crews, the merger step and the
  switches are as before";
- `launchctl print gui/$UID/<label>` or `systemctl --user status <unit>` for the login service;
- the leak scan (it#k1) and the manifest of the own gateway (it#k2) of
  `docs/designs/lifecycle-stand.md`, "The checks": patterns catch the values made during a run, and
  there is no approvals log (its S11).

#### Per operation

| Operation | Works | Nothing old broke |
|---|---|---|
| A | `it#a*`: the Done when of A | L2 sandbox and app tests (the "move to the own gateway" test changes in step 4, with `EE/INSTALL.md`); L3; L8 on a gateway made by A |
| 1 | `it#c*`: each line of "A good start", from the tester's brief; L9 again with a person | L8 on the same stand; the own gateway's manifest |
| 2 | `it#b*`: the readiness report to a crew that took an issue, into `.kcfactory/` | L8; the same run into `factory/` from the previous release still passes while legacy is read |
| 3 | `it#d*`: the Done when of 3; L1 one test per row of "The upgrade decides" and per pre-check; L3 legacy, moved, both folders, ungated `.kcfactory/`, step still on the old path; L1 templates choose one folder, never a mix | all existing `test_upgrade.py` tests kept as the legacy row; the stand's untouched repositories still merge (`check-merger.sh`) |
| B | `it#e*`: the Done when of B, and a failed check rolls back to the previous release | L2 upgrade and newer-zip tests; L8 after the upgrade |
| C | `it#f*`: the Done when of C | L2 `test_add_gateway.py`; L3 `test_ee_two_gateways.py`; e2e scenario (e) |
| D | `it#h*`: the Done when of D, per row of "Forge and tracker steps" | L2 uninstall and purge tests; the own gateway's manifest |

#### Regression gate before a release

All green on the release commit; the release lists each with its result and who ran it.

| Check | Today | After this design |
|---|---|---|
| L1 | CI, blocking | the same |
| L2 | CI, blocking | the same |
| this repository's factory jobs on the release merge request | CI | the same, from `.kcfactory/` after "This repository installs itself" |
| L3 on `v0.12.1` and `v0.12.0` (with and without its patch), core-coupled counts | by hand | CI (step 2) |
| L3 on the development core | by hand | by hand until that core is released |
| L4 | by hand | CI (step 2) |
| L5 | by hand | by hand, on a release |
| L8, the old e2e | by hand | by hand, required for an EE release |
| L6, every operation built so far | none | by hand, required |
| L7 on GitLab and on GitHub | none | by hand, once per release |
| the E2E stand is sound: `check-merger.sh` passes, a second `stand-seed.sh` run reports `0 change(s)` | by hand | by hand, before L6 to L8 |

#### The whole life cycle, in one run

Every operation's trial in a row runs the stages built so far; the frame, the throwaway homes and the clean-up are those of `docs/designs/lifecycle-stand.md`. Every operation runs from a
throwaway own gateway against a throwaway factory gateway. **Neither may touch the operator's real
gateways**: `gw.sh` keeps the real `HOME` (`EE/testenv/gw.sh` (ref 83)), so its agents would use the
operator's own `gh` login and keychain, and an `install.sh uninstall` or `--purge` there would delete
`~/.issue-radar-ee/`, which holds the operator's real factory gateway (`EE/install.sh` (ref 84), (ref 85)).
The trial therefore gives every gateway it makes its own throwaway `HOME`, with
`GH_CONFIG_DIR`, `XDG_CONFIG_HOME` and `GIT_CONFIG_NOSYSTEM=1` set and no keychain helper, and
refuses to start when `gh auth status` or `glab auth status` there names an account that is not the
stand's. "Nothing left" checks only the homes, ids and login-service labels this run created.
Releases N-1 and N are two stand builds (decision 11). N-1 is a stand build that contains steps 4
to 6 and none of 7 to 10, so it reads only the legacy layout; step 7 needs step 6, so such a
commit always exists. N contains every step merged so far.

| # | Stage | Checks |
|---|---|---|
| 0 | the stand is sound | `check-merger.sh` passes; seed second run `0 change(s)`; own gateway manifest taken |
| 1 | A on release N-1 | `it#a*` |
| 2 | a new project (1) | an empty repository with a README commit; the start from the tester's brief; `it#c*` |
| 3 | an existing repository (2), installed by N-1 into `factory/` | `it#b*` |
| 4 | B, N-1 to N | `it#e*`; stages 2 and 3 each still take and merge an issue |
| 5 | 3, on stage 3's repository | `it#d*` |
| 6 | C on this machine | `it#f*` |
| 7 | D on stage 2's repository | stage 3's still merges |
| 8 | D, everything | nothing this run created is left; the throwaway own gateway's manifest equals stage 0's; A once more starts clean |
| 9 | verdict | `step.py verdict` passes; `report` into the run folder |

A failing stage stops the run and leaves the stand for inspection; `trial-clean.sh` removes it.
The person's parts (approvals, CI keys, typing keys) are done by the tester with the person's
tokens (`trial-person.sh`, `trial-browser.py`), never through a chat, so the leak scan can
check that no chat saw them. This proves the agent's side; L9 proves a real person can follow the
pages.

#### Not covered, and why

- Bitbucket, TeamCity and Jira: their own T4 (decision 10).
- The Linux login service until A builds it; until then L7 runs on macOS and says so.
- A on a server: the stand has no throwaway server. L2 covers the systemd unit with a fake
  `systemctl`; a server run is checked by hand when a person first uses one.
- A real reboot: a login-service restart and one logout stand in; one reboot is checked by hand in
  the trial.
- Isolation between the gateways: one user (decisions 8 and 12); the plan only checks that the own
  gateway did not change.
- The agent's judgement in a start (the stack, the first design): only the trial's report.
- GitLab Premium's protected environments: the stand's GitLab is CE.
- Cores other than `v0.12.0`, `v0.12.1` and the development core.

### How it fits

No new area of the code: the work lands in existing areas (the factory skill, the factory rules,
the bundle and upgrade tools, Issue Radar EE). So no area-doc merge request comes before the steps
(`AGENTS.md`, "Designs"): the new terms land in step 10, and no code step depends on their wording.

- **Where the new terms go.** The repository has no architecture overview. The terms (own gateway,
  factory gateway, installed copy, legacy layout, life-cycle trial) go into the factory skill's
  `SKILL.md` and `factory/schema.md`, and `AGENTS.md` gains a short paragraph on the two gateways
  next to its area table.
- **The factory skill** (`skills/kirocrew-factory/`) gains the start mode ("no repository yet, or an
  empty one: start") and the texts of operations A to D. `setup.md` changes most: the sandbox is
  no longer moved into the own gateway, and "Who runs the installer" becomes "the own gateway's
  agent".
- **EE** gains the link to the account block, the button, the layout's dual read, and what
  operations A to D need in `install.sh`, documented in its identities, UI, config and packaging
  module docs.
- **The life-cycle trial** is EE test tooling in `EE/testenv/trial/`, next to `EE/testenv/e2e/`
  and `EE/testenv/stand-factory/`.
- **`GOAL.md`** changes in three places: line 71 ("Not in scope: the factory working on this
  package itself") goes (step 10); the second entry, a new project, is added (step 12); and lines
  21-32 say which gateway the agent works from (operation 2, step 16).
- **`DESIGN.md`** gets a dated entry per decision that changes a recorded one, each saying what it
  replaces or amends:

  | Entry | Change |
  |---|---|
  | 2026-11-09, "Sandbox first on a new machine, same gateway for an existing factory" | replaced by decision 7 |
  | 2026-11-08, "The factory's CI jobs take `factory/` from the default branch" | amended: `.kcfactory/`, gated (operation 3) |
  | 2026-10-29, "Configure vendors the factory into the repository" | amended: into `.kcfactory/` |
  | 2026-10-29, "One review calibration file per repository" | amended: its path moves into `.kcfactory/` |
  | 2026-10-29, "Tier texts come from the repository" | amended for new projects: no examples |
  | 2026-10-29, "No CI is a readiness gap" | amended for new projects: the start writes it, the person approves it |
  | 2026-11-01, the journal in `.kcfactory/` | amended: `.kcfactory/journal/` |

### After the steps

- **This repository installs itself** (#33), its own issue. Its merge requests go into the
  **default branch**: the merger step and the probes read the default branch. It is a live run on
  the real repository, with a person's confirmation on the Setup page, so it is never a step.
  **Needs** this feature merged into the default branch, a release containing steps 4 to 10, and
  this repository's factory gateway on that release (by operation B once it exists, until then by
  `install.sh factory` run again over it). It follows "This repository" in operation 3; `.factory/`
  then leaves both `NOT_SHIPPED` tuples, and every other entry stays. Done when the merger step
  runs `.kcfactory/factory-merger.py`, the Setup page's last row is green, and a merge request that
  changes `merger/` is merged by the installed merger.
- **The life-cycle trials** (`docs/designs/lifecycle-stand.md`, "After the steps" there): `trial A` and `trial 2` on
  GitLab and GitHub for the beta; `trial 3` once steps 7 to 10 are in a stand build; `trial 1` once
  steps 4 to 10, 12 to 14 and 16 are; every operation's trial in a row once B, C and D are built. The checks of
  operations 1 and 3 come with their trials, as that design says.
- **The trial with a person.** One real start on GitHub, on the private repository the owner named, which holds
  unrelated files, in a factory gateway made by operation A, by a person and an agent. It needs
  step 15 and `trial 1`. Its report in `docs/runs/` gives each line of "A good start" with its evidence,
  the time each part took, every place the person stepped in, and every gap found.
- **Follow-up issues**, each `Part of #24` with a short design of its own: B (upgrade the radar),
  C (add a factory gateway to the same factory), D (remove the factory). Each takes its statement,
  its "To decide" and its Done when from this design.
- **Issues for the owner** that steps need: the GitHub test account and
  `github.yaml`, and Ka-Boo's CI (`docs/designs/lifecycle-stand.md`, "Issues for the owner").
## Decisions

Each decision below is the owner's (2026-11-14 to 2026-11-17), numbered as other files cite it.
The decisions of operation A are "Decisions for A" under "Operation A" (A1 to A6). For each
decision, this table gives the question it answers and the option it turned down, with what that
option would have cost the person; the reasons are in the decision itself and in "Alternatives
considered".

| # | The question | The option turned down, and its cost |
|---|---|---|
| 1 | Where are the operations stated and built? | One design per operation from the start: no single statement of the life cycle to check the operations against |
| 2 | When is an operation done? | "Its steps are merged": nothing would show that the operation works for a person |
| 3 | Is the move to `.kcfactory/` (#33) part of this design? | A design of its own: this repository would keep running the factory from its working sources |
| 4 | Who starts a new project? | A scaffold script or starters per stack: about a thousand lines of templates that go stale |
| 5 | Who creates the repository and the role accounts? | The agent: a token would pass through a chat, and the account routes would open to the factory gateway's agents |
| 6 | Where do the installer's tools come from in the factory gateway? | The installer inside the EE release, or EE as an App Store app: they change how the radar is upgraded, so they are operation B's question |
| 7 | Where does the factory run? | Today's model (the person types the install commands), a sandbox first then a move, or a server only: see "Alternatives considered" |
| 8 | A separate operating-system user for the factory gateway? | Now: a second login, permissions and a Kiro sign-in more to set up |
| 9 | How many upgrade commands? | One per layout: the person, or the agent, would have to know the layout first |
| 10 | Bitbucket, TeamCity and Jira? | In this design: a forge adapter, a tracker adapter and a home for the CI jobs that this design does not give |
| 11 | Where does a release come from? | A release from a feature branch: a release would not be what the default branch holds |
| 12 | Which risks of one user and today's shims are guarded? | Guarding them all now: a separate user or new shims before any operation works |
| 13 | What does a person alone on GitHub do without an approval? | Wait for a second person: a person alone could never merge the start's factory pull request |
| 15 | Do approval cards stay on a factory gateway and in the person's chats? | Cards stay, and the guide says so: a card nobody answers stops a crew, the triager or the merger until it is declined |
| 16 | What may a chat a person talks in do on the code host? | Automation only (a setup worktree, a button on the page, or leave it): the person sends the branch, opens the merge request and makes the labels in their own terminal, most of the 24 things they still did by hand |

### Decisions taken (the owner, 2026-11-14 and 2026-11-15)

1. One design holds the statement of every life-cycle operation. A is decided and built here.
   B, C and D each get their own T3 issue (`Part of #24`) and a short design on its own feature
   branch; their build steps merge there. A design and a trial with people are never steps: every
   step is one merge request, isolated, and checked by running something.
2. An operation is proved by its life-cycle trial (`docs/designs/lifecycle-stand.md`), run after
   its steps: "done" for an operation means "its trial passes".
3. **#33 is part of this design**, as operation 3: every repository part lives in `.kcfactory/`,
   and this repository installs itself from a release like any other. `GOAL.md` (ref 13) ("Not in
   scope: the factory working on this package itself") changes with it (step 10).
4. Start a new project is a start chat: one agent owns the start from the idea to the first
   issue a crew takes.
5. The person creates the repository and the role accounts; the agent does not create
   repositories, and no token passes through a chat (the account routes stay closed to the factory
   gateway's agents, `EE/docs/modules/identities.md`, `POST /accounts/create`).
6. **The tools come with the gateway.** The own gateway's agent has the installer (the unpacked
   bundle, as `setup.md` uses it today). Operation A installs the same bundle's skills, templates
   and package into the factory gateway, next to the radar in the app's folder, and operation B
   replaces them together, so a chat in the factory gateway always has the tools of its radar's
   release. Crews can write that folder (`identities.md` (ref 14)), and with one user they can rewrite a
   tool and its `SHA256SUMS` together (`setup.md`, "The bundle": the sums only prove the bundle
   agrees with itself). Since #747 `tools/upgrade.py` also compares a `--package` folder with the
   other copies of the same release on the machine and refuses it when their `SHA256SUMS` differ;
   a crew that rewrites every copy still passes. The owner accepts this risk with decision 8.
7. **The factory always runs in a gateway of its own** (the section above).
8. A separate operating-system user for the factory gateway comes later.
9. **One upgrade command for every layout.** `tools/upgrade.py` finds out by itself what the
   repository has and whether the move to `.kcfactory/` may run now (operation 3, "The upgrade
   decides").
10. **Bitbucket, TeamCity and Jira are their own T4.** A forge with CI outside it and an issue
    tracker outside the forge need a forge adapter, a tracker adapter and a home for the factory's
    CI jobs that this design does not give (`DESIGN.md`, 2026-10-29, "Our CI jobs live in the
    forge's CI", is that T4's to amend). This design writes every forge and tracker step per
    forge ("Forge and tracker steps"), so that T4 adds a column and leaves the operations alone.
11. **No release from a feature branch.** A step that needs a release says which steps the release
    must contain. How that release is cut (the feature branch merged first, or trunk-based work
    later) is not this design's. For the life-cycle trials a **stand build** stands in for it: a
    bundle built from a tagged commit of the feature branch (tags `stand-*`), used only on the
    stand. The life-cycle trials need a stand build; "This repository installs itself" and the
    trial need a release (both under "After the steps").
12. **Accepted risks** (decided 2026-11-15: accepted, not guarded). With one OS user and the
    shims as they are, these stay as they are, and the design says so instead of guarding them:
    - an agent of the factory gateway (a crew, the triager, a design or start chat) runs `gh`,
      `glab` and `git` under the owner's login on a repository that is not bound
      (`identities.md` (ref 15), (ref 16)), so it can approve or push as the person there; that
      includes a new project until start step 6 binds it, although a start chat no longer makes
      forge calls of its own there: it reads through the gateway's door as `automation`
      (decision 14);
    - a crew can rewrite the export file of "Starting from a known gateway" between export and
      apply;
    - the crews of one factory gateway can read another factory gateway's signing key, vault and
      config (`kiro_crew/security/paths.py` (ref 2));
    - the login service starts a core venv and an app folder that the gateway's crews can write;
    - the own gateway's agent runs the installer's tools from a folder crews can reach;
    - on a Linux desktop `xdg-open` may leave the sign-in link in the browser's command line until
      it expires;
    - the life-cycle trials run in the operator's real login session (launchd, browser, SSH agent).
13. **A person alone on GitHub merges without an approval** (the owner, 2026-11-16; #2). GitHub
    does not let the author of a pull request approve it, so with one person in `humans` the
    start's factory pull request, which that person opens (start step 9), gets no approval. The
    ruleset's bypass list holds the people in `humans` (`go-live.md` (ref 17)), so the person merges
    it without one, and the start's report says so. The same holds for every later pull request a
    person alone must approve: the merger's own check is then the gate, as on GitLab Free. A second
    person in `humans` removes the limit.
14. **In a start the person runs the forge read and the binding** (decided on #251 for the owner,
    2026-11-22). The question: a start chat on a factory gateway on a server has no login of the
    owner's, and the token rule stops it from minting the dashboard token, so it cannot make the
    forge read of start step 3 or run `ee-config plan` and `apply` of step 6. Who does them? The
    options:
    - (a) new gateway routes that let a chat do both as `automation` without a token. Cost: agents
      reach the owner-only setup surface, a security design of its own.
    - (b) the person runs both, with the commands the chat gives, and pastes the output back.
      Cost: four read commands and two `ee-config` commands for the person, and a chat that waits
      for each paste. Alone it leaves the other gaps of #251 open (the machine's programs, the
      address, the switches).
    - (c) the split: (b) now, together with start step 7b, the address in the opening message and
      the switches read in step 1; (a) goes to an issue of its own for the owner.
    The choice is (c): it closes what the start can close in its text today and opens no new
    route to the setup surface. The chat reads what is pasted as data, and no key is in it. The
    token rule stays as it is.
    **Ended** by `docs/designs/agent-operates-gateway.md` (its step 5, #295): way (a) came as the
    factory gateway's door `ee-gateway`, which answers only a dashboard chat of that gateway and
    changes nothing before the person's yes in the chat. In a start the person now makes the
    accounts first; the chat then reads the repository with `ee-gateway repo` and binds it with
    `ee-gateway propose apply` and `run` (Operation 1, steps 3 and 6). The person runs and pastes
    no command there.
    The token rule still stays as it is.
15. **A factory gateway runs without approval cards, for good; a chat the person talks in starts
    in the trusted mode** (decided 2026-11-22, #304: every factory gateway runs without approval
    cards for good, because no person works at it after the start; a chat a person talks in
    starts in the trusted mode at once). The question: a stand run of an install into an existing repository
    showed 92 approval cards, 83 of them in the install, and a card nobody answers is declined
    after 10 minutes; after the setup no person sits at a factory gateway at all. The options:
    - (a) the cards stay, and the guide tells the person to answer them. Cost: a crew, the
      triager or the merger stops at the first card for good.
    - (b) the factory gateway without cards (the core's `agent.dangerously_skip_permissions`,
      set by `install.sh factory` and `install.sh factory upgrade`, checked by `install.sh
      check`), and the person's chats in Trust: the chats the dashboard opens are set to it, and
      in the own gateway's chat the person chooses it first (`setup.md`).
    The choice is (b). #335: while the gateway runs without cards, the dashboard leaves a new
    chat's mode alone (`GET /factory` says `trust: false`): no chat there shows a card, and the
    core ends Without cards for the whole gateway when any one chat's mode is changed to Normal
    or Trust. What it costs: on a factory gateway no command of a crew waits for a
    person, so what stops a crew misled by text from the code host is the crews' sandbox, the
    core's safety rules (its deny runs before any auto-approve) and the role accounts' rights,
    not a card. The person's yes of `docs/designs/agent-operates-gateway.md` is checked by the
    gateway's own code and does not depend on the mode; a secret is still typed on a page. The
    own gateway's mode is never changed by the factory. For the design chat it also takes back
    what the review of !221 kept: the chat reads text an issue's author wrote, and in Trust
    that text can lead it to a shell command that reads the gateway's credential files. The
    owner accepts that with this decision; the core's safety rules and the design shim's
    refusals are what stay against it.
16. **A chat a person talks in acts on the code host as that person; only a crew's chat is
    restricted** (decided 2026-11-23, #334: a person who chats with the factory keeps their own
    access as that person, to anything; turned round on #379, 2026-11-24: only the chats of
    crews run through the restrictions, and the others are left as they are). The question:
    a chat of the factory gateway ran as the repository's `automation` account, which only reads
    and writes issues, labels and comments, so on an existing repository the person sent the
    branch, opened the merge request and made the labels in their own terminal: most of the 24
    things they still did by hand on that path. The options:
    1. A setup worktree, a button on the page, or leave it as it is: withdrawn by the owner's
       words on #334.
    2. Only a turn the owner sent from the dashboard acts as the person; the gateway's door
       tells it by walking the caller's processes to the chat slot (#334, !367). Built, and on a
       real gateway the door did not find the calling chat (#377), so the person's chat still
       ran as automation.
    3. Find out why the walk fails and fix it (#378 logged the chain it walked). Dropped with
       #379: it keeps a process walk the stand had already shown to be fragile.
    4. Only a crew's chat is restricted. The shim tells it by the chat's id
       (`KIRO_SESSION_ID`) in the core's `session_map.json`; every other chat the map names
       acts as the person, in every turn, with the binding's `operator` credential from
       "Connect a repository".

    The choice: 4 (#379). The rule, its refusals and the order of the checks are "Who a chat
    acts as (decision 16, as #379 turned it)" in Design and EE `identities.md`, "A chat that is
    not a crew's acts as the person (#379, #435)". A crew, the triager, the merger and a step stay as
    they were; the app's own calls keep their accounts; no chat uses `automation`. What it
    costs, accepted by the owner on #379:
    - The person's rights in every turn of such a chat, a wake's and a schedule's included, not
      only in a turn they sent: text by outside authors that the chat reads reaches an agent
      that acts with those rights (decision 15's cost, with the person's rights).
    - The chat's id comes from the environment: this guards against a crew's mistake (a clone
      in the wrong folder), not against a crew that sets out to pass as another chat.
    - A subagent has an id of its own that the map does not name, so where the person's
      credential would be used its call is refused, a crew's and the person's alike; the
      person's chat runs those calls itself.

    #435 (decided 2026-11-25: signing in to GitLab is the person's own step) then changed what such a
    chat acts with. The question: "Connect a repository" stores the binding's `operator` as a
    `crew-vault` credential, which only the gateway can read, so the shim in a chat's shell
    could not read it and every such call was refused. The options:
    1. The gateway hands the chat the person's token (through the door, or into the chat's
       environment). Rejected by the owner: the token stays in Kiro Crew's vault for the
       gateway's own use and is handed to no chat; a token in a chat's shell is one a crew's
       mistake can carry off.
    2. Store `operator` as a `file` credential, which the shim can read. Rejected: crews read
       every `file` secret, and with a person's token a crew could approve its own merge
       request (EE `config.md`, "Where the operator's token lives").
    3. The chat runs the real programs under the person's own sign-in on the machine, as in
       their terminal (`glab auth login`, `gh auth login`, their git credential helpers), and
       the shim does nothing at all for it (the owner on !450).

    The choice: 3. What it costs: the person signs in to the code host on each machine that
    runs a factory gateway, and until then the chat's call says it is not signed in; when two
    bindings hold different people's tokens, a chat acts as the one person signed in on the
    machine, not as each binding's `operator`; if the agent sandbox hides the sign-in files,
    the chat is not signed in while the terminal is (not verified, #435).

## Steps

Each is one merge request into `feature/factory-lifecycle`. Each is isolated: its **Needs** line
names every step, stand build or thing a person provides that it depends on, and nothing else
depends on it unsaid. Its Done when is checked by running something. A step that needs a stand
build says which steps the build must contain (decision 11).

1. **The life-cycle stand.** Replaced by the steps of `docs/designs/lifecycle-stand.md` (the life-cycle trial). The number
   stays, so the step issues keep theirs; #66 is not reopened.

   after: nothing
2. **The regression gate in CI.** A job that builds the release core (`EE/tools/stock-core.sh`)
   and runs `EE/run-tests.sh` on `v0.12.1`, and on `v0.12.0` with and without its patch, with the
   core-coupled counts; a job that runs `EE/ui/port-tests.sh`. These jobs run the merge request's
   code, so they get no CI variable and never the environment `factory` (the Kiro Crew clone is
   read without a key: the owner's decision in #67, !77); the core cache is written only on the default branch (`policy: pull` in
   merge request pipelines) and keyed by `CORE` and the patch's hash. Each job checks first that
   the clone is reachable and fails naming it. **Needs** nothing. Done when a merge request that breaks one test of each
   suite is red, and the jobs pass on `feature/factory-lifecycle`.

   after: nothing
3. **The GitHub stand.** Replaced by the life-cycle trial (`docs/designs/lifecycle-stand.md`): a GitHub test
   account instead of an organization. The number stays; #68 is not reopened.

   after: 2
4. **`install.sh factory`**: a factory gateway by A1 to A3 and A6: its own home, port, core (made
   and marked by `install.sh factory`, A1), shims and secrets folder, the switches off before the
   first start, the login service (LaunchAgent with `launchctl bootstrap` and `kickstart`, systemd
   user unit with `systemctl --user`), never a child of the caller; the list of factory homes and
   ports, and the refusals of A6; `install.sh factory signin` (operation A, "Secrets"); `uninstall`
   and `--purge` by the fixed rules of operation D. `EE/INSTALL.md` says that `install.sh sandbox`
   is a trial and the factory mode the permanent path (`:159-160` change), and the L2 "move to the
   own gateway" test changes with it; the packaging doc says so too. **Needs** nothing. Done when
   `EE/tests/install` shows, with fake `launchctl`, `systemctl` and pip: two factory gateways on one
   machine with their own homes, ports, cores, folders and labels; each core at `ee.lock`'s version
   with `auto_update` off; a restart through the service; `signin` opening only a loopback URL of
   that gateway's port; the refusals; `uninstall` from a shell whose `KIROCREW_HOME` is another
   gateway's changing nothing of that gateway; and the own gateway's files unchanged.

   after: nothing
5. **The tools and Factory Costs in the factory gateway**: `install.sh factory` puts the bundle's
   skills, templates and package next to the radar (decision 6) and installs and enables Factory
   Costs (A4); `go-live.md` step 8 then only configures it. **Needs** 4. Done when `EE/tests/install`
   finds the tools matching the bundle's `SHA256SUMS` after an install and after a second install
   over it, and Factory Costs installed and enabled.

   after: 4
6. **Operation A for the agent**: `setup.md` rewritten for the own gateway's agent: create a
   factory gateway with `install.sh factory`, sign the person in with `install.sh factory signin`
   (on a server: the person runs it with `--print`), open the pages for the keys (operation A,
   "Secrets"; the operator's token in the vault, `setup.md:163-165`), start from a known gateway's
   export with its one limit, check by effect; the `DESIGN.md` entry for decision 7. **Needs** 4
   and 5. Done when a text test asserts that `setup.md` names `install.sh factory`, `install.sh
   factory signin` and its `--print` for a server, each key page of "Secrets", the export and its
   one limit, and the checks by effect. The live run is `trial A` ("After the steps").

   after: 4, 5
7. **EE reads both layouts**: `GATE_PATHS`, `--direct` for both merger paths, the Setup page, the
   design and triage prompt lookup, "Use the factory's merger"; `.kcfactory/` only when gated, in
   the order of operation 3's "Security"; the merger's note on a merge request that gates
   `.kcfactory/`; `ee-config gateway` shows `layouts: [legacy, kcfactory]`; their lines in EE's
   module docs. Nothing moves yet. **Needs** 6, so that release N-1 of the Test plan exists. Done
   when the L3 tests pass for legacy, moved, both folders, an ungated `.kcfactory/`, an ungated
   `factory/` next to a gated `.kcfactory/`, the step still on the old path, the merger's note,
   `--direct` on both paths, and the `layouts` field.

   after: 6
8. **The CI templates and the review read both**: the probes in both templates, `review.sh`, the
   `publish.py` probes, the `fcore.py` and `docs_gate.py` defaults, in the same order; the gate
   check reads `factory.yml` with a YAML parser only. **Needs** nothing. Done when
   `tests/test_templates.py` shows each template choosing a gated `.kcfactory/`, then `factory/`,
   then bootstrap, never a mix, and an ungated `.kcfactory/` ignored; and one test each for
   `review.sh` choosing its folder and for the `fcore.py` and `docs_gate.py` defaults.

   after: nothing
9. **The upgrade decides**: `tools/upgrade.py` with the table and the checks of "The upgrade
   decides" (the `layouts` pre-check reads `ee-config gateway`), `OWN_FILES` with the two prompts,
   `PACKAGE` with the tag, the note on an old `.kcfactory/` line in `.git/info/exclude`; `.kcfactory/`
   added to `NOT_SHIPPED` in `tools/build_bundle.py:47` (it becomes `(".factory/", ".kcfactory/",
   "apps/issue-radar-ee/")`) and in `tests/test_no_internal_refs.py:72`, every existing entry kept.
   **Needs** 7. Done when `tests/test_upgrade.py` has a passing test for every row and every check
   (the `layouts` field missing, present, and another gateway asked about), a locally changed file
   is kept through the move, a checkout whose exclude file holds `.kcfactory/` gets the note, and
   every existing test still passes.
   How the checks are made (the owner, 2026-11-20, on #74): **the tag** comes from a `TAG` file that
   `tools/build_bundle.py` writes (the tag on the commit; an untagged commit is refused), `upgrade.py`
   refuses a `--package` without it, and `PACKAGE` gets a `tag <name>` line; **the default branch**
   and the `factory: main red` issue are read through the forge's CLI on `PATH` (`glab api` /
   `gh api`, the host and project of the checkout's `origin`), and when the tool cannot ask it
   stops before the move and names the check it could not make; **the layouts**: `--gateway-port`
   (default `$KIROCREW_PORT`) and `ee-config gateway --port <n>` (`--ee-config`, default the one on
   `PATH`), where no answer or no `layouts:` line stops the move, and every other factory gateway
   of the binding is a `--confirm-gateway <name>` from the person (`none` when there is no other).
   A legacy copy is told by `factory/PACKAGE`, by `factory/fcore.py` next to
   `factory/factory-merger.py`, or by `local: factory/ci.gitlab.yml`; a GitHub workflow's probe is
   no sign, since step 8's templates probe both folders.

   after: 7
10. **The texts for the layout**: configure, go-live (items 3 and 4 of the move go into "Upgrading
    the package", `go-live.md:618`), diagnose, onboard, `SKILL.md`, schema, the `kcfactory/`
    templates and the journal into `journal/`; `GOAL.md:71`; the `DESIGN.md` entries of operation
    3; the `AGENTS.md` paragraph and the new terms ("How it fits"); `tests/factory_path_allowlist.txt`
    and its test. **Needs** 7 to 9. Done when the installer tests, `test_no_internal_refs.py`, the
    allowlist test and the docs gate pass.

    after: 7, 8, 9
11. **The move on the stand.** Moved to "After the steps" as `trial 3`: a live trial is never a
    step. The number stays; #76 stays closed.

    after: 10
12. **The start mode of the factory skill.** `skills/kirocrew-factory/start.md` with the steps of a
    start, the person's part, resuming from the journal, "A good start", and the start's opening
    message; the mode line in `SKILL.md` and the readme; `GOAL.md` gains the second entry (a new
    project, two merge requests from an empty repository). The grading kit is
    `tests/start_grade/` (the fixed prompt, the key: each step in order, each question, the gateway
    of each step) with `python3 tests/start_grade/run.py`, run by hand. **Needs** nothing.
    Done when that command shows a fresh agent given only the skill, an empty repository and the
    prompt writing a plan that a second agent grades as passing, three runs out of three.

    after: nothing
13. **Configure for a project with no history.** `configure.md` and `factory/schema.md:154` state
    the rules above, with the two `DESIGN.md` amendments for new projects. **Needs** 10 (same
    files). Done when a text test in the style of `tests/test_design_texts.py` asserts both
    branches of `configure.md` and the new `schema.md` sentence.

    after: 10
14. **The link to the accounts.** A Setup page address per forge: on GitLab it opens the "Create
    the accounts for me" block of one repository (`setupCopy.ts:852`); on GitHub it starts the App
    manifest pass for that repository; `EE/docs/modules/ui.md` and `identities.md` say so.
    **Needs** nothing. Done when a UI test opens each address and finds the right block for that
    repository. The merge request also shows both screenshots, as evidence for the review.

    after: nothing
15. **The button.** "New product on the factory" next to EE's Setup button above the welcome
    screen, which is upstream's (`EE/docs/modules/ui.md:35`): it opens a chat in the factory gateway
    whose first message is the start's opening message from `start.md`, with the tools' folder in
    it; `ui.md` says so. **Needs** 5 and 12. Done when a UI test presses it and finds the chat with
    that message. The merge request also shows the screenshot, as evidence for the review.

    after: 5, 12
16. **Operation 2's texts.** Configure and go-live run in a factory gateway chat;
    `skills/repo-readiness/remediate.md`; `GOAL.md:21-32`. **Needs** 13 (same files). Done when a
    text test asserts the gateway each part runs in, and the docs gate passes.

    after: 13
17. **First install on the stand.** Moved to "After the steps" as `trial 2`. The number stays; #82
    stays closed.

    after: 16
18. **Start on the stand.** Moved to "After the steps" as `trial 1`. The number stays; #83 stays
    closed.

    after: 17
19. **The whole life cycle in one run.** Moved to "After the steps": every operation's trial in a
    row. The number stays; #84 stays closed.

    after: 18

Nothing reopens a step issue when its Needs are merged: the owner does it by hand, until #85 lets
the hand-over keep the order.

**Order.** No cycle: 2; 4; 5 ← 4; 6 ← 4, 5; 7 ← 6; 8; 9 ← 7; 10 ← 7, 8, 9; 12; 13 ← 10; 14;
15 ← 5, 12; 16 ← 13. Steps 1, 3, 11 and 17 to 19 are not steps any more (above).

The order of the steps above, as their `after:` lines give it:

```mermaid
flowchart LR
  s1
  s2
  s2 --> s3
  s4
  s4 --> s5
  s4 & s5 --> s6
  s6 --> s7
  s8
  s7 --> s9
  s7 & s8 & s9 --> s10
  s10 --> s11
  s12
  s10 --> s13
  s14
  s5 & s12 --> s15
  s13 --> s16
  s16 --> s17
  s17 --> s18
  s18 --> s19
```

## Backward compatibility

1. **Both layouts are read.** The radar and the CI templates read `factory/` and `.kcfactory/`
   until the next minor release after the release containing steps 7 to 10; a factory gateway is
   not upgraded to a release that no longer reads the legacy layout while a repository it serves
   still has it (operation B).
2. **The move keeps the merger running.** It keeps `factory/factory-merger.py` byte for byte the
   new release's merger until the merger step uses the new path (operation 3, "The move", item 2).
3. **`install.sh sandbox` stays** what it was, a trial (A2); the factory mode is the permanent path.
4. **Recorded decisions that change** get a dated `DESIGN.md` entry each ("How it fits", the
   table); `GOAL.md` changes in three places (the same section).
5. **Existing tests stay.** Every `test_upgrade.py` test is kept as the legacy row; the stand's
   untouched repositories still merge (`check-merger.sh`) ("Per operation").

## Security considerations

1. **No key passes through a chat** (decision 5). The person types each key on a page the agent
   opens in their own browser; the agent never drives such a page with the `browser` tool, and the
   sign-in link is never stored or printed (operation A, "Secrets").
2. **The own gateway acts as the person**, so its agent writes nothing on a bound repository, with
   the one exception of D3 ("Where each kind of operation runs").
3. **`.kcfactory/` counts only where it is gated**, and EE and the probes learn it before any
   repository has one (operation 3, "Security"). Without this a crew's merge request could make
   itself the factory.
4. **One user for both gateways** is an accepted risk, with its list (decision 12): a separate
   user comes later (decision 8).
5. **No approval card on a factory gateway** (decision 15): the crews' sandbox, the core's safety
   rules and the role accounts' rights are what stop a misled crew there.
6. **The trials never touch the operator's real gateways**: each gateway a trial makes has its own
   throwaway `HOME` ("The whole life cycle, in one run").

## Alternatives considered

| Alternative | Why not |
|---|---|
| The model before this design: Issue Radar EE in the own gateway, the person types the install commands (`setup.md`, its section "Who runs the installer" as it was then) | the agent cannot install into the gateway it runs in, so every install and upgrade waits for a person at a terminal, and removal has no owner |
| A sandbox first, then a move into the own gateway (`DESIGN.md`, 2026-11-09, "Sandbox first on a new machine") | the move is the riskiest step of set up, and afterwards the radar shares the own gateway's core and self-update |
| A factory only on a server | `GOAL.md` (ref 12) puts it on this machine by default; a server stays an option of A and C |
| A separate operating-system user now | more set up (a second login, permissions, Kiro sign-in); it comes later (decision 8) |
| A scaffold script, starters per stack, or a template repository for a new project | about a thousand lines of templates that go stale; the values that matter (people, accounts, the stack) are still filled by hand; the agent writes a skeleton for any stack when it knows what a good result is |
| The installer shipped inside the EE release, or EE as an App Store app with its own agent and skills | they change how the radar is upgraded, so they are operation B's question (decision 6) |
| In a start, the chat reads the forge and binds through new gateway routes, as `automation` (#251, way (a)) | it opens the owner-only setup surface to agents, a security decision for the owner in an issue of its own (decision 14) |
| In a start, the chat keeps the forge read under the owner's login | on a server the chat has no such login, and minting the gateway's token is blocked by its safety rule (decision 14) |
| For the layout (#33): moving this repository's sources to `src/`, or a per-repository install folder setting | the first touches every import, test and doc and still collides with a target's own `factory/`; the second is one more setting every reader of the path must read first |

## Open questions

None.

## Code references

Read at `ff649be` for the accepted text; checked again on `origin/beta/v0.2` at `b27d1500`
(2026-11-21). Today's line comes first, the old one in brackets. The steps of this design were
built since, so many facts changed on purpose: those say "built since" and what the code does now.
Two facts are in Kiro Crew's core, not in this repository, and were not checked again. The
"Steps" section keeps its own line numbers, as accepted.

1. `GOAL.md:25-28` [25-26]: a gateway of its own, on this machine by default, a server or the
   team's AWS account (reworded since: "the factory gateway").
2. Core: `kiro_crew/security/paths.py:576-587` at the core of that time: the core hides the signing
   key and `.local_secret` only under `~/.kiro/crew` and the agent's own `KIROCREW_HOME`. Not
   checked again.
3. `EE/install.sh:714` [630]: `kc token --ttl 10m`, a dashboard token minted by the core; also in
   `fy_signin` (`:2354`).
4. Core: `kiro_crew/dashboard/handlers/core_local_token.py:104-117`: a core-local token only for a
   host process that is not sandboxed. Not checked again.
5. `EE/install.sh:1235` [1027]: the sandbox's gateway command, run by the caller (built since: the
   factory mode runs it from its login service, `FY_CMD`, `:2065`).
6. `EE/install.sh:921-927` [810-816]: `env -i`, the sandbox's clean environment.
7. `identities.md:69`: a gateway started from an agent's shell inherits its variables.
8. `EE/install.sh:1278-1287` [1101-1102]: built since: `--autostart` now loads the LaunchAgent with
   `launchctl bootstrap` (`sb_launch`); at `ff649be` it wrote it without loading it.
9. `EE/INSTALL.md:273` [160]: the sandbox and the own gateway run the same core.
10. `EE/INSTALL.md:552` [441]: `~/.issue-radar-ee/gw/<hex>/`, one shims and secrets folder per home.
11. `identities.md:64`: crews run as the same OS user as the gateway: attribution, not isolation.
12. `GOAL.md:25-28` [25]: on this machine by default.
13. `GOAL.md:83` [71]: built since: "Not in scope" no longer lists "the factory working on this
    package itself" (step 10).
14. `identities.md:73`: the app's own code is writable by crews.
15. `identities.md:89-93`: an agent's `gh`/`glab` call on a repository that is not bound uses the
    owner's login.
16. `identities.md:675-679` [670-674]: the same on a host with no forge in `roles.json`.
17. `go-live.md:233-234` [170-171]: the GitHub ruleset and its bypass list (reworded since).
18. `EE/ui/issue-radar-ee/ee/setupCopy.ts:888` [852]: "Create the accounts for me".
19. `go-live.md:62` [48]: the merger's token on each forge.
20. `tracker.md:16`: Redmine's `Labels` custom field.
21. `tracker.md:7`: the read-only Jira client.
22. `EE/INSTALL.md:260` [159]: built since: "The sandbox stays a trial: the permanent path is" the
    factory mode; at `ff649be`, "Happy with it? Move to your own gateway".
23. `B/ee_connect.py:17-21`: the operator's token goes into Kiro Crew's vault.
24. `EE/install.sh:718` [634]: only the token is taken from the printed URL; the request goes to
    loopback.
25. `B/ee_setup_routes.py:2722` [2654]: `merger_secret_missing`.
26. `B/ee_setup_routes.py:2754` [2682]: `merger_secret_crew_readable`.
27. `B/ee_setup_routes.py:2821` [2711]: `operator_secret_crew_readable`.
28. `setup.md:245` [163-165]: built since: the operator's token goes to the vault (step 6); at
    `ff649be` it went into a file.
29. `config.md:501-508` [465-472]: people's tokens stay home; `--include-human-credentials`.
30. `EE/install.sh:120-124` [93-97]: the core is found through `KIROCREW_CORE`, never
    `~/.local/bin/kirocrew` as a fallback for a factory.
31. `EE/install.sh:1401` [1120]: the sandbox's LaunchAgent label made from the home.
32. `identities.md:70`: agents' calls on a managed host that name no bound repository.
33. `templates/ci.gitlab.yml:76-88` [66-68]: built since: the probe takes a gated `.kcfactory/`
    first, then `factory/`, else bootstrap (step 8).
34. `templates/github-workflow-factory.yml:108-116` [81-89]: bootstrap runs a pull request's own copy
    only for an `OWNER` or `MEMBER` author (`:111`).
35. `factory/schema.md:254` [154]: `examples`: three real issues.
36. `GOAL.md:21-32`: the person's own agent and the factory gateway (reworded since by step 16).
37. `tools/upgrade.py:20` [14]: built since: the package's `factory/**` goes into `.kcfactory/**`.
38. `tools/upgrade.py:157` [77]: `SKIP_FILES`, `mirror.py` stays in the package.
39. `tools/upgrade.py:163` [82]: `OWN_FILES` (with the two prompts since step 9).
40. `skills/kirocrew-factory/SKILL.md:106` [58]: built since: the journal kept local through
    `.kcfactory/journal/` in `.git/info/exclude`, never `.kcfactory/`.
41. `B/ee_merger.py:971`: `GATE_PATHS`, with `.kcfactory/` since step 7.
42. `B/ee_steps.py:1144-1157` [1127-1130]: built since: `--direct` for the merger's paths.
43. `templates/ci.gitlab.yml:76-88` [61-68]: the "is the factory on the default branch?" probe
    (built since, as ref 33).
44. `templates/github-workflow-factory.yml:98-120` [76-91]: the same probe on GitHub.
45. `review/review.sh:6-11` [5-10]: the review runs from the default branch's copy (reworded since).
46. The `publish.py` probes of both templates [159]: today `templates/ci.gitlab.yml:235` and
    `templates/github-workflow-factory.yml:285`, `:296`.
47. The same probes [241]: see ref 46.
48. The same probes [278]: see ref 46.
49. `B/ee_use_factory.py:81` [78]: built since: `merger_step` takes the merger's path.
50. `config.md:1095` [887]: `steps.merger`, with both paths since.
51. `B/ee_needs_you.py:81`: `FACTORY_MERGER_FILE`.
52. `B/ee_needs_you.py:83`: `TRIAGE_PROMPT_FILE`.
53. `B/ee_repo_state.py` [255, 684, 699]: built since: the Setup page reads the factory's files
    through `ee_layout`, both layouts.
54. `B/ee_design.py:51`: the design chat's `PROMPT_FILE`.
55. `go-live.md:485` [396]: the triager's `prompt_file`, `.kcfactory/triage-prompt.md` since.
56. `B/ee_use_factory.py:171` [157]: the triager's `prompt_file`, layout-aware since.
57. `templates/backlog-triage-prompt.md:10-12`: the backlog cron's command (`.kcfactory/` since).
58. `templates/backlog-pr-prompt.md:31`: the same (`.kcfactory/` since).
59. `factory/fcore.py:139` [116]: the default `review.calibration`, in the installed copy's folder
    since.
60. `factory/docs_gate.py:359` [345]: the default `--baseline`, the same.
61. `merger/bundle.py:18`: the merger bundle's parts, the package's sources in `factory/`.
62. `merger/merger.py:78` [73]: run from the package: `factory/` is the sources.
63. `setup.md:293` [198]: `factory/forges.py`, the package's sources.
64. `skills/repo-readiness/scripts/docs-check.py:36`: the same rule as `factory/docs_gate.py`.
65. `.gitignore:12`: local runs of `factory/mirror.py`.
66. `.gitlab-ci.yml:2`: this repository's own `.factory/ci.gitlab.yml`.
67. `.gitattributes:10-12` [9-11]: not export-ignore: `/.factory`.
68. `tools/build_bundle.py:64` [47]: `NOT_SHIPPED`, with `.kcfactory/` since step 9.
69. `tests/test_no_internal_refs.py:79` [72]: its `NOT_SHIPPED`, the same.
70. `factory.yml:142` [80]: this repository's `review.calibration`.
71. `factory.yml:149` [86]: the `.factory/**` gate path.
72. `.factory/triage-prompt.md:5`: the triage crew's `prompt_file`.
73. `factory/fcore.py:1305` [932]: gate paths match only the listed paths.
74. `factory/forges.py:306` [233]: GitLab's changed paths include a rename's old path.
75. `factory/forges.py:641-642` [522-523]: GitHub's, the same.
76. `EE/deploy/beta-instance/add-gateway.sh:9-17`: the beta server's added gateway holds back only
    the merger's token.
77. `config.md:496` [460]: an export carries `file` credentials with their value.
78. `config.md:531` [491]: only `operator` may name a `not-carried` credential.
79. `EE/install.sh:516-530` [434-448]: `kc`, run with the caller's `KIROCREW_HOME`.
80. `EE/install.sh:3558-3577` [780-782]: built since: `--purge` deletes only that home, its core
    and its line, and the root items of `~/.issue-radar-ee` only when no gateway is left (step 4).
81. `.gitlab/checks.yml:47` [`.gitlab-ci.yml:15-27`]: the `ee-install` job (moved since).
82. `EE/testenv/stand-factory/seed.py:795-796` [754-755]: the stand's two-file factory.
83. `EE/testenv/gw.sh:22`: the test gateway keeps the real `HOME`.
84. `EE/install.sh:3572` [773]: built since: `~/.issue-radar-ee/bin` goes only when no other
    gateway has EE.
85. `EE/install.sh:3563` [781]: built since: `--purge` no longer deletes all of
    `~/.issue-radar-ee`, only the home.
86. `GOAL.md:27-28` [26]: the team's AWS account.
