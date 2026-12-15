# One forge interface for the gateway: tracker, code host, CI

- Status: draft for #436 (tier 3). Branch `design/forge-interface`. The one merger inside Issue
  Radar EE is #437; it builds on this design, which only gives the merger the methods it needs.
- Decisions 1 to 12 in "Decisions" are the owner's, sent with the brief of this design,
  decisions 17 and 18 are the owner's of 2026-11-26, and decision 16 and the changes marked
  "2026-11-27" are the owner's of that day; none is reopened here. Inside them, and in decisions
  13 to 15, every part the owner did not state is marked "this design's choice". The choices
  this design made on its own, and how the owner ruled on each, are in "Open points for the
  owner" at the end.
- #436's "Not in scope" says "No webhooks, no persistent copy". The owner's decisions 8 and 9 add
  both to this design, as the last two steps of #436's route ("Steps", open point 1).
- Path shorthands: `EE/` is `apps/issue-radar-ee/`, `B/` is
  `EE/src/kirocrew_ee/issue_radar/backend/`, `T/` is `EE/tests/`, `FC/` is
  `apps/factory-costs/backend/`. "Core" is Kiro Crew 0.12.1 as installed (`kiro_crew/`).
- Evidence. Three research notes, kept outside the repository, next to the review notes of
  this MR:
  - **C**: `consumers.md`, every forge call made by gateway code, in ten parts. `C9 §2` is part 9,
    section 2.
  - **D**: `devlake.md`, Apache DevLake's domain layer read from its Go source at `52d63a14`.
    `D1.4` is section 1.4.
  - **O**: `overlay.md`, our consumers laid over DevLake and CDEvents v0.5.1. `O1.4` is section
    1.4.
- Code. C and O were read at `c165f09d`. This design was written at `8b46999e`
  (`origin/beta/v0.2`). Between the two, `git diff --stat` over `B/`, `factory/`, `merger/` and
  `FC/` shows one changed file, `B/ee_shim.py`, which this design does not cite by line. Every
  `path:line` this design relies on was read again at `8b46999e`; they are in "Code references"
  and the text points at them as (ref N). For review r8 every reference was read again at
  `b00b5403` (`origin/beta/v0.2` on 2026-11-26, 41 commits after `8b46999e`); for review r16
  they were looked up again at `954a7893`, and **the references are pinned to `954a7893`**. Of the cited files only `B/crew_runtime.py`,
  `B/gitlab_client.py` and `B/ee_owner_cmd.py` changed in between; their line numbers were moved,
  and the review verdict row of the Redmine table now says what #446 changed. The consumer
  lists of "Who uses the interface" and "Steps" were checked with `git grep` at `4febcd91`
  (`origin/beta/v0.2` on 2026-11-27), and #481's modules at `dc0d6c1f`
  (`origin/feature/workflow-routes`); the line numbers in those lists are at those commits.

## Summary

Code on the gateway reaches the forge in four ways today: the radar's `ProviderClient`
(ref 1), raw `glab api` and `gh api` calls in about 25 EE modules (C3), the factory merger's
`fcore.Forge` over its own HTTP client (ref 3), and Factory Costs' own GitLab and GitHub
readers with their own copy of the sign-in proxy rules (ref 6). The radar cache is ten JSON
files, each with its own lifetime (C2, "Caches").

After this design, every forge read and write made by code on the gateway goes through one
Python package, `arbiter` (the subproject Arbiter; decision 16). It has:

1. **Three roles and a links layer.** A tracker (issues, labels, comments), a code host
   (repositories, branches, files, merge requests, reviews) and CI (pipelines, jobs, checks,
   artifacts). The links layer joins them: issue to merge request, merge request to pipeline,
   issue to issue. Each repository binding names the system that plays each role.
2. **Read modes the caller chooses.** Cached; no older than N seconds; live. A write always goes
   live and drops the cached copy of what it changed. The rule for callers: look in the cache,
   read live before acting.
3. **One transport.** Direct HTTPS with a token the gateway hands in per binding and role. No `gh`,
   `glab` or `az` inside the package, and no fallback to the owner's own CLI login.
4. **Systems in v1.** GitLab and GitHub for all three roles, Redmine for the tracker only. Azure
   DevOps leaves the radar.
5. **Events.** The package emits its own events (`mr.merged`, `comment.created`, `label.added`,
   `pipeline.finished` and others) into an event log in SQLite with one read position per consumer.
   Webhooks are the main source; polling by poll mark takes over by itself, for one kind of change
   at a time, when no webhook of that kind came for a minute. A webhook is only a signal: the
   package reads the named object live before it stores anything or emits an event. Events come
   from comparing that read with an event baseline kept apart from the cache, so a page's or the
   merger's own reads cannot hide a change. Nine invariants (E1 to E9, "The event path", checked
   with a state-space model) say who may write the baseline and the poll marks, how reads of one
   object are ordered, and what a first sight and a duplicate are.
6. **A standalone mode.** The same package runs as a library inside the EE process, or as its own
   process started with `uvx`, with a config file, a token from the environment and a store
   path.

What the person sees: the same pages with the same data, faster where a webhook arrives before
the next poll. Three behaviour changes come from the owner's decisions: Azure DevOps support
is removed, a call with no token is refused instead of running under the
owner's CLI login, and a Redmine-bound repository answers "not supported" where Redmine has no
such feature instead of asking the code host. Following decision 7 brings a few more, about
which issues a merge closes and how lists are paged and retried. "Backward compatibility"
lists every one.

## Motivation

#436 states the problem: Factory Costs broke because it reached GitLab by its own path while the
radar worked; a page shows stale data or waits about 10 seconds for the forge; and every new
forge has to be written three times.

The research adds what each path costs:

- **The same object is read three times, three ways.** A merge request, its checks and its
  approvals are fetched by the radar's clients, by `B/ee_merger.py` with raw `glab api` and
  `gh api graphql`, and by `factory/forges.py` for the factory merger, each with its own field
  shape (C, "Main findings" 1).
- **Seven issue-link rules decide closing, counts and cost.** Three of them close issues:
  the factory merger's line-anchored `Fixes #N` (`fcore.FIXES`, ref 3); the built-in merger's
  `Redmine #N` anywhere in the title or description, which closes Redmine issues (`_REF`,
  ref 25); and its unanchored `close #N` / `fixes #N`, which closes the part issues of a
  feature branch (`_PART_REF`, ref 25). Factory Costs attributes cost by an unanchored
  `close #N`, else `issue-N` in the branch name, two rules (ref 5). The week numbers and the
  design progress view each count with their own unanchored `close #N`, two more (ref 26).
- **Redmine-bound repositories mix two systems in one view.** `TrackedClient` sends 13 issue
  methods to Redmine and every other name to the code host (ref 2). So assignees, label creation,
  comment batches, the open-list probe and the mention scan go to the code host's issue that
  happens to carry the Redmine number (C1 §7).
- **Nothing reacts to events.** Every reaction is a poll compared with a high-water mark, a
  fingerprint, a cursor or a comment marker, and every detector seeds on first sight, so what
  happened while the gateway was down is lost (C9 §1). On GitHub a check run finishing does not
  move the pull request's `updated_at`, so it is invisible to list probes (ref 11); this design
  assumes the same for GitLab pipelines, which nothing in our code shows either way.
- **Retries differ by path.** Only the GitLab CLI transport backs off on HTTP 429 (ref 9); the
  GitHub, Azure and Redmine paths and `factory/forges.py` do not (C6 B).
- **Tests patch many seams.** About 919 patch-shaped call sites over 39 test files go through the
  core's `_facade_mirror` facades (C10 §2). A new forge needs a new set of fakes at each.

## Goals

1. One interface for every forge read and write made by code on the gateway (decision 1).
2. Roles split into tracker, code host and CI, with a links layer, and a binding that names the
   system per role (decision 2).
3. Read modes chosen by the caller; writes go live and drop the cached copy (decision 3).
4. One HTTPS transport with per-role tokens from the gateway, the sign-in proxy handled once
   (decision 4).
5. GitLab, GitHub and Redmine (tracker) in v1 (decision 5).
6. Events with our own names and full fields, an event log with a cursor per consumer, webhooks
   first and polling as the fallback (decisions 6, 8, 9).
7. A package in this monorepo, free of EE and core imports, runnable standalone with `uvx`
   (decision 12).
8. No behaviour change apart from those listed in "Backward compatibility" (decision 14).

## Non-goals

- Crews' own `glab` and `gh` calls. The shim is not changed and parses nothing new
  (decision 1). The digest is a crew in this sense: a cron agent prompt that reads with
  `{{cli}}` (ref 17), so it keeps `glab` and `gh` like the other crews (owner, 2026-11-27).
- CI jobs in the forge's runners (`review/publish.py`, `factory/tier.py`, `factory/backlog.py`
  and the others in C6 F). They are examples the customer configures and keep their own client.
- Onboarding and release tools that run outside the gateway: `factory/mirror.py`,
  `tools/upgrade.py`, `tools/release.py`, the stand scripts (C6 F).
- Setup-only calls: token issuing, GitHub App installation, account creation (decision 5). They
  stay in EE.
- Azure DevOps. Its code leaves the radar and stays in git history (decision 5).
- The one merger (#437). This design gives it methods; the merger's rules and its move are #437
  (decision 15).
- Publishing the package to a registry (decision 12).
- Sharing a store between gateways, and Valkey. Valkey is an open-source key-value server (a
  fork of Redis); its Streams are an append-only log with per-reader positions. A future
  deployment through `carrier` (the command that installs factory gateways,
  `docs/designs/carrier-by-uv.md`) may run one; nothing in the repository runs one today.
  Decision 9 keeps the event log behind an interface Valkey Streams can implement later; nothing
  here builds it.
- The factory merger as a Kiro Crew script cron with no EE (`merger/merger.py`, registered as
  `merger/factory-merger.py:run` every 60 s, `merger/merger.py:1-10`). The owner ruled on
  2026-11-27 that the merger lives only inside EE and runs as no script cron, so this design
  serves no such mode (open point 17). The same file run by an EE `command` step as
  `.kcfactory/factory-merger.py` is in scope: see "Packaging and standalone mode".

## Terms

| Term | Meaning |
|---|---|
| **Forge** | A system the factory reads and writes: GitLab, GitHub, Redmine |
| **Role** | What a system does for one repository: tracker, code host or CI |
| **Tracker** | The role that holds issues, their labels, comments, assignees and links |
| **Code host** | The role that holds the repository, branches, files, merge requests, reviews and approvals |
| **CI** | The role that holds pipelines, jobs, check runs, commit statuses, job logs and artifacts |
| **Links layer** | The part of the package that stores how objects of different roles belong together, and how each link was found |
| **Binding** | The gateway's link to one repository (EE `config.md`). In this design it also names which system plays each role |
| **Adapter** | The package code for one system (GitLab, GitHub, Redmine) |
| **Store** | The package's on-disk SQLite file: the cache, the event baseline, the due reads, the poll marks and the event log |
| **Cache** | The part of the store that answers `cached` and `within(n)` reads. Any read may fill it; a write drops from it |
| **Event object** | An object the event path tracks: an issue, a merge request, a comment, the checks of one commit, a branch ("The event path", table) |
| **Event read** | The one live read the event path makes of an event object, the same whatever started it ("The event path", E2) |
| **Event baseline** | Per event object, the fields of the last event read the event path applied (E1). Events come only from comparing an event read with it |
| **Due read** | An event read that a poll or a signal asked for and that has not been applied yet, kept in the store so a restart does not lose it (E3) |
| **Poll mark** | Per binding and polled list, the forge's time at the start of that list's last complete poll (E5). Only that list's own poll writes it |
| **Event log** | An append-only list of events in the store, read from a position |
| **Cursor** | One consumer's committed position in the event log |
| **Consumer** | Gateway code that reacts to events: the watcher's bell, the crew sweep, the merger and the others in "Events" |
| **Fuse** | Per binding, system and webhook kind: the switch that turns polling on when no webhook of that kind came for one minute, and off when that kind arrives again. A polled list polls while the fuse of any kind that feeds it is on |
| **Polled list** | One "changed since" read the poll makes per binding: issues, merge requests, comments, CI per head (E9). Each is fed by named webhook kinds (see "Change sources") |
| **Signal** | What a webhook is in this design: news that a named object changed. The package reads that object live; the payload's fields are never stored |
| **Read mode** | What a caller asks of a read: `cached`, `within(n)` (no older than n seconds) or `live` |
| **Port** | A small interface the host process supplies to the package: credentials, config, audit, redactor, sign-in proxy policy, logger |
| **Host** | The process the package runs in: the EE app in the gateway, or the package's own process in standalone mode |
| **Sign-in proxy** | A local proxy (`via`) on 127.0.0.1 that reaches a GitLab behind single sign-on (#306, `B/ee_via.py`) |
| **Facade** | An EE module name (`github_client`, `gitlab_client`, `store`) kept as a thin re-export during the move, so callers and tests keep working |
| **Fake** | The package's stateful test forge, one per system, answering the real adapters over the package's HTTP transport |
| **Merge request** | GitLab's merge request or GitHub's pull request. Entity names follow DevLake (`PullRequest`); event names use `mr.` (decision 6) |
| **Versions (GitLab)** | GitLab keeps one "version" of a merge request's diff per push (`/merge_requests/:iid/versions`). The merger uses them to tell which approvals came after the newest push |
| **Merge-result pipeline** | A GitLab pipeline that runs on a temporary commit merging the source branch into the target, instead of on the head commit itself |
| **SEL access log** | Kiro Crew core's security event log (`kiro_crew.sel`); EE writes an entry before each forge call it makes today |
| **Stand** | The test environment where the factory's end-to-end runs happen (`apps/issue-radar-ee/docs/design/v0.1.md`) |
| **`ee-gateway` door** | A command a chat of the factory gateway runs in its shell to read its gateway through the gateway, not through files (`apps/issue-radar-ee/docs/modules/agent-operations.md`, "The door") |
| **T22** | The EE task after which two gateways can serve one Redmine project, so a part of a multi-repository issue may be merged by the other gateway |

## Design

### The picture

```mermaid
flowchart LR
  subgraph Before["Before"]
    direction TB
    R1["Radar routes, watcher,<br/>crew sweep"] --> P1["provider.py<br/>gh / glab / az CLI"]
    E1["EE flow modules<br/>(steps, design, needs-you,<br/>built-in merger)"] --> CLI1["raw glab api / gh api"]
    M1["Factory merger"] --> F1["fcore.Forge<br/>forges.py over urllib"]
    FC1["Factory Costs"] --> G1["own gitlab.py / github.py<br/>own via.py"]
    P1 --> RM1["redmine_tracker<br/>13 methods"]
  end
  subgraph After["After"]
    direction TB
    ALL["Radar, EE flow modules,<br/>built-in merger, Factory Costs"] --> K["arbiter<br/>tracker / code host / CI / links<br/>read modes, store, event log"]
    K --> GL[(GitLab)]
    K --> GH[(GitHub)]
    K --> RD[(Redmine, tracker)]
    WH["Webhooks"] --> K
    K -- "events" --> ALL
  end
```

**The running example.** The owner's factory runs on `acme/shop`, a GitLab project whose issues
live in GitLab. A second binding, `acme/plant`, keeps its code on GitLab and its issues in
Redmine. In order:

1. A crew pushes a new head to `!42` on `acme/shop`. GitLab sends a `Push Hook` and a
   `Merge Request Hook`; the receiver checks the token and makes an event read of `!42` due. The
   read compares `!42` with the event baseline, stores the new copy as baseline and in the cache,
   and appends `mr.updated` with `head_sha` to the event log, all in one transaction.
2. The crew sweep reads the event from its cursor and wakes nothing yet; the merger reads it and
   asks, live, for the checks on the new head.
3. The pipeline finishes. GitLab sends a `Pipeline Hook`; the package reads that pipeline live and
   appends `pipeline.finished` with the sha, source, status and attempt. The crew sweep wakes the
   crew with `ci-changed`; the merger reads approvals live, then merges at the pinned head.
4. The package appends `mr.merged` with the closing issues it found, and the source of each link.
   The crew's work item reads "closed on the forge"; the week numbers count it.
5. On `acme/plant`, a person removes the needs-human label in Redmine. v1 uses no Redmine
   webhook ("Change sources"), so the fuse keeps polling on; the next poll by `updated_on` finds the change and appends
   `label.removed` with the actor from the journal. `detect_human_answers` wakes the crew.
6. The gateway's webhook endpoint goes down for ten minutes. After one minute without a webhook
   of a kind, that kind's fuse turns polling of the list it feeds on. Its first poll catches up
   from that list's poll mark and makes an event read due for each object the forge lists as
   changed since the baseline. When webhooks of that kind arrive again, the fuse turns polling
   off.

### Who uses the interface

Every consumer below moves onto the package (decision 1). "Today" is from C, "Consumers in
scope".

| Consumer | Today | Roles it uses |
|---|---|---|
| Radar routes and caches (`B/routes.py`, `B/http_routes/*`, `B/store_*.py`) | `provider.client_for` (ref 1); `/ci-runs`, `/deps` call clients directly (C2) | all three, links |
| Watcher, list reconcile, new-issue bell (`B/watch.py`, `B/ee_reconcile.py`) | `client_for` (C9 §1) | tracker, code host |
| CI-failure bell (`B/ci_watch.py`) | `github_client_ci` with the person's own `gh` session (ref 14) | code host, CI |
| Crew sweep and wake-up, mention scan, dependency graph (`B/crew_runtime*.py`, `B/crew_mention_scan.py`) | `client_for`, `_CLIENTS`, direct `gitlab_queries` / `github_client` (C5) | all three, links |
| EE steps and triager wiring (`B/ee_steps.py` `forge_head`, `read_default_branch_file`; `B/ee_triage.py`) | raw `_glab_api` / `_run_gh_api` (C5, "How a forge call is routed here") | code host |
| Design step (`B/ee_design*.py`) | raw `glab api` POST/PUT, `_run_gh_write`, `create_pull_request` (C3 open point 5) | tracker, code host |
| Needs-you and its bell (`B/ee_needs_you*.py`, `B/needs_you_notify.py`) | `_read_counts`, `_read_evidence`, background list reads (C3 open point 2) | code host, CI |
| Weekly counters (`B/ee_numbers_week.py`) | raw reads through `ee_merger` helpers (C9 §1) | code host, CI |
| Built-in merger (`B/ee_merger.py`) and its report | raw `glab api` / `gh api graphql` (C3); Redmine close through `redmine_tracker` | all three, links |
| Pull files, forge gate, uploads (`B/ee_pull_files.py`, `B/ee_forge_gate.py`, `B/ee_uploads.py`, `B/ee_shim_upload.py`) | raw reads and writes (C3, C4) | code host |
| Gateway door (`B/ee_door.py` `_gitlab_repo` `:463`, `_github_repo` `:507`) | raw `_glab_api` `:470`, `_run_gh_api` `:514` | code host |
| Acting-as and repo state (`B/ee_acting_as.py` `acting_as` `:68`, `B/ee_repo_state.py`) | `provider._CLIENTS` `get_current_login` `:75`, `redmine_tracker.get_current_login`; `ee_merger._login` `:103`, `:133`, `:172` | code host, tracker |
| Crew titles and pipeline view (`B/crew_store_fabric.py` `:206`, `B/pipeline_fold.py` `_read_issue_cache` `:1023`) | issue and pulls cache through `store.read_*_cache`; `issue-<n>.json` by path `:1038` | cache only |
| Workflow routes (#481: `B/route_forge.py`, used by `B/route_judge.py`, `B/route_locks.py`, `B/route_state.py`, `B/route_mirror.py`) | `client_for` `:64`, `_glab_api` `:220`, `_run_gh_api` `:140`, `_run_gh_write` `:188`, `gitlab_links` `:270`; `route_judge` patches the caches with `apply_label_change_to_caches` `:455` | tracker, code host, links |
| Owner commands, remove (`B/ee_owner_cmd.py`, `B/ee_remove.py`) | `client_for` plus direct `glab` / `gh` for the claim comment and issue create (C4 open point 1) | tracker |
| `ee-tracker` shim backend (`B/ee_tracker.py`) | `redmine_tracker` functions directly (C5) | tracker |
| Factory Costs (`FC/`) | own `gitlab.py`, `github.py`, `via.py`, `mrstore.py` (C6 D), over the repositories and token EE's `ee_costs_read` gives it (`FC/radar.py:1-13`) | all three, links |
| Setup routes' non-setup reads (`B/ee_setup_routes.py` `connect_read` `:1331`, `_surely_missing` `:1391`, `_gitlab_facts` `:1467`, `_github_facts` `:1611`; `B/ee_glab_probe.py` `_glab_login` `:34`) | clients and raw `_glab_api` / `_run_gh_api` (C4) | code host, tracker |

Setup-only calls stay in EE: token issuing and account creation (`B/ee_account_*.py`, and
`B/ee_forge_write.py`, whose only callers are `ee_account_create`, `ee_account_manage` and
`ee_github_return`), GitHub App manifest and install
(`B/ee_github_*.py`), and the release channel (`B/ee_release*.py`, a package registry read, C9
open point 13). The digest is not a consumer: it is a crew and stays on `glab` and `gh` (see
"Non-goals").

### Three roles and the links layer

A binding names one system per role (decision 2):

```toml
# a binding, as the package sees it, in the standalone config's TOML. EE keeps its own config
# format and hands the same fields in through the config port.
[[bindings]]
binding = "gitlab.example.com/acme/plant"
code_host = {system = "gitlab", host = "gitlab.example.com", project = "acme/plant"}
ci = {system = "gitlab", host = "gitlab.example.com", project = "acme/plant"}
tracker = {system = "redmine", url = "https://redmine.example.com", project = "plant", primary = true}
```

- With no `tracker` entry the tracker is the code host's own system, as today.
- The GitLab adapter and the GitHub adapter each implement all three roles. The Redmine adapter
  implements the tracker only.
- The Redmine binding fields are today's `trackers.json` fields (`url`, `project`, `primary`,
  `keys`, `open_status`, `closed_status`; C1 §5). The config port hands them in (decision 13).
- A caller asks a role, never a system: `forge.tracker(binding).issue(17)`. Every issue question
  goes to the tracker role (decision 10). A method the tracker's system does not have raises
  `NotSupported(role, system, method)`; it never falls back to the code host.

The roles and their objects, with DevLake's names where DevLake has the object (decision 11;
D1.3 to D1.6, O1):

| Role | Objects (DevLake name where it has one) |
|---|---|
| Tracker | `Issue` (`issues`), `IssueLabel` (`issue_labels`), label definitions, `IssueComment` (`issue_comments`), label events, state events, `IssueAssignee` (`issue_assignees`), `IssueRelationship` (`issue_relationships`), `Account` (`accounts`) with who-am-I per role and members with access level |
| Code host | `Repo` (`repos`), branch with head and protection, file at a ref with its blob id, `PullRequest` (`pull_requests`), `PullRequestLabel`, changed files, `PullRequestComment` (`pull_request_comments`, `type` `REVIEW` / `NORMAL` / `DIFF`), approvals valid on the head, threads with a resolved flag, versions (GitLab), uploads |
| CI | `CicdPipeline` (`cicd_pipelines`), `CicdTask` (`cicd_tasks`), `CicdPipelineCommit` (`cicd_pipeline_commits`), commit status, job log markers, artifacts |
| Links | issue to merge request (closing), merge request to pipeline (by head and source), issue to issue (blocked by), account to person |

Field names follow DevLake where the meaning is the same: `issue_key`, `title`, `description`,
`status` with `original_status` next to it, `created_date`, `updated_date`,
`resolution_date`, `creator_name`; on merge requests `pull_request_key`, `head_ref`,
`base_ref`, `head_commit_sha`, `is_draft`, `merged_date`, `merged_by_name`,
`merge_commit_sha`; on CI `result` with `original_result`, `started_date`, `finished_date`,
`duration_sec`, `queued_duration_sec`. DevLake's `created_at` and `updated_at` are its own write
times (D1.1); in the package, the source's times are the `*_date` fields and the store's own
write time is `stored_at`, so the two cannot be confused.

#### First-class fields DevLake does not have

O1.4 lists what our merge and wake rules decide on and DevLake lacks. Each is a typed field or
method of the package, not an extra dictionary (decision 11):

| What | Role | Where it lives in the package |
|---|---|---|
| Mergeability: whether the forge can merge it now. Our value is one of `ok`, `checking`, `conflict`, `behind`. The forge's own value is kept next to it (GitHub `mergeable_state`, GitLab `detailed_merge_status`) | code host | `PullRequest.mergeable`, `PullRequest.original_mergeable` |
| Checks on the head: check runs of every app, commit statuses, pipelines with `source` and owning project, child pipelines, `allow_failure`, `attempt` | CI | `ci.checks(pr, mode)` returns `Check` rows (from `fcore.Check`, ref 3) with `source`, `project`, `parent_pipeline`, `allow_failure`, `attempt` |
| Approvals valid on the head | code host | `code_host.approvers(pr)`: GitHub latest review per person at `head_commit_sha`; GitLab `/approvals` plus versions and approval note times, as `gitlab_head_approvers` does (ref 12) |
| Unresolved thread count, threads with a resolved flag | code host | `code_host.open_threads(pr)`, `Thread.resolved` |
| Label events with actor and time, on issues and merge requests | tracker, code host | `LabelEvent(label, action, actor, created_date)` (the `fcore` dict shape, C6 A) |
| Source `updated_date` on merge requests; edit time on every comment | code host, tracker | `PullRequest.updated_date`, `Comment.updated_date` |
| File content and blob id at a ref; branch protection; branch head from the API | code host | `read_file`, `blob_id`, `branch_head`, `branch_protection` |
| CI artifacts (`plan.json`, `kiro-usage/*.json`) and job-log markers (`[FACTORY-MERGE-BASE]`, pytest `FAILED`, `[FACTORY-SKIPPED]`, review anchors) | CI | `ci.artifact(job, name)`, `ci.job_log(job)`, and the `fcore` marker readers on top |
| Issue `state_reason`; state events; comment thread ids | tracker | `Issue.state_reason`, `StateEvent`, `Comment.thread_id` |
| Who am I per role; members with access level | tracker, code host | `whoami(role)`, `members()` |
| Writes for all of the above | all | the write methods in "Methods per role" |

### Status values

The package keeps the forge's raw value and its own enum next to it, as DevLake keeps
`original_status` (decision 11). Decisions read only our enum (O3):

| Object | Our enum (`status`) | Raw value kept as |
|---|---|---|
| Issue | `open`, `closed`, plus `state_reason` `completed` / `not_planned` / `""` | `original_status` (GitHub `state`, GitLab `state`, Redmine status name and `is_closed`) |
| Merge request | `open`, `closed`, `merged`, plus `is_draft` and `mergeable` | `original_status` (GitLab `locked` is kept here and reads `closed`) |
| Review | `approved`, `changes_requested`, `commented`, `dismissed`, `approval_withdrawn` | `original_status`. A GitLab unapproval is `approval_withdrawn`, never `changes_requested` (O3.3) |
| Check | `success`, `failed`, `pending`, `skipped`, `manual`, `cancelled`, `neutral`, `not_needed` (the eight values of `fcore.Check.status`, ref 3) | `original_status`, `original_result` (GitHub `status` and `conclusion`; GitLab job `status`) |

`not_needed` comes from the `factory-plan` job's `plan.json`, not from the forge (O3.4). GitHub
`action_required` counts as waiting and maps to `pending`, with a test (owner, 2026-11-27; open
point 6).

### Methods per role

The surface below is the union of `ProviderClient` (42 methods, C1 §3), the extra public
functions (C1 §4), `fcore.Forge` (C6 A) and the raw calls of C3 and C6 D, grouped by role.
Every read takes a read mode; every write is live (decision 3).

**Tracker**

| Reads | Writes |
|---|---|
| `issues(state, order, since, limit)` (open, closed, recent, first page); `issue(number)`; `ref_summary(number)`; `timeline(number)` (comments, label events, state events, cross-references); `comments(number, since)`; `labels()` (definitions); `label_events(number)`; `members()`; `whoami(role)`; `relationships(numbers)` (blocked by); `open_list_probe()` (`total_count`, `top_updated_date`); Redmine only: `watchers(number)` | `add_labels`, `remove_label`, `set_state(state, reason)`, `set_assignees(expected, new)`, `create_label`, `comment(number, body)`, `comments_batch(items)`, `edit_comment(id, body)`, `create_issue(title, body, labels)`, `update_body(number, body)`; Redmine only: `set_repos(number, repos)` (today `set_issue_repos`, C1 §5), `add_watcher(number, user)`, `remove_watcher(number, user)` ("Redmine in v1") |

**Code host**

| Reads | Writes |
|---|---|
| `repo()` (`full_name`, `private`, `default_branch`, permissions of the acting role); `branch_head(branch)`; `branch_exists`; `branch_protection(branch)`; `read_file(path, ref)`; `blob_id(path, ref)`; `compare(base, head)` (`behind_by`, merge base); `prs(state, order, since, limit)`; `pr(number)`; `pr_search(query)`; `changed_files(pr)`; `reviews(pr)`; `approvers(pr)`; `open_threads(pr)`; `pr_comments(pr, since)`; `pr_label_events(pr)`; `versions(pr)` (GitLab); `merged_info(pr)`; `rebase_in_progress(pr)`; `contributed_repos(login)`; `group_reviews(group)` (GitLab); `upload(path)` read | `merge(pr, head_sha, method)`; `create_pr`; `set_pr_state`; `review(pr, verdict, head_sha, body)`; `pr_comment`; `pr_comments_batch` with replies; `reply(thread, body)`; `rebase(pr)`; `refresh(pr)` (update the branch or start a pipeline); `set_auto_merge(on)`; `update_pr_body`; `upload(file)` (decision 5) |

**CI**

| Reads | Writes |
|---|---|
| `pipelines(sha or pr or branch)` with `source`, project, children; `checks(pr)` (check runs, statuses, jobs, `not_needed` from `plan.json`); `jobs(pipeline)` with retried ones on request; `job_log(job)`; `artifact(job, name)`; `artifacts(run)`; `branch_status(branch)` (green, red, pending, unknown, failing jobs); `recent_runs()` | `retry(job)`; `cancel(pipeline)`; `rerun(pipeline, failed_only)` |

**Links**

| Reads | Writes |
|---|---|
| `closing_issues(pr, trusted_only=True)`; `prs_for_issue(issue)`; `pipelines_for_pr(pr)`; `blocked_by(issue)`; `person(account)` | none: links are found, not written (a `Fixes` line is written as part of a merge request body) |

Rules every method keeps from today:

- **Merge and verdict reviews need the head.** A merge or an approve without `head_sha` is
  refused before any call (ref 13). The forge's own refusal of a stale head (a push between read
  and merge) comes back as `HeadMoved` and is never retried inside the call (C9 open point 11).
- **Assignees compare first.** `set_assignees(expected, new)` reads live and refuses when the
  current set is not `expected`, as today (C2 open point 5).
- **A failed page is a failed read.** A list never returns a partial result as if complete; a
  truncated list says so (`truncated: true`), as `factory/forges.py` and the GitLab transport do
  (C1 §2, C6 B).

### Read modes

Every read names how fresh its answer must be (decision 3):

| Mode | Answer |
|---|---|
| `cached` | what the cache holds; a miss reads the forge once and stores it in the cache, under the rules below |
| `within(n)` | the cached answer when it is at most `n` seconds old, else a live read |
| `live` | always the forge; the answer is stored in the cache |

A write goes to the forge, then drops the cached copy of what it changed: a label write drops the
issue and the issue lists it is in, a merge drops the merge request, its lists and its checks. It
does not patch the cached rows the way `B/store_issues.py` does today (C2, "Caches"); the next
read fetches them, and a page that just wrote reads `live` for that one object, so the person
still sees the change at once (owner, 2026-11-27; open point 7).

**Reads fill the cache, never the event baseline** (this design's choice, invariant E1 of "The
event path"). A caller's read in any mode, a `stale_ok` background re-read and a write's drop
change only the cache. So a person opening a merge request page, or the merger's own live read
before it acts, cannot hide a change from the event path, and a drop cannot leave the event path
with nothing to compare.

**A slow read never overwrites a newer row** (this design's choice). Without a guard, a read
that started before a write can store the old value after the write dropped it, and that stale
row would answer every `cached` read until the object changes again. Two rules prevent it:

- Each cached key (one object, or one list) has a generation number. A drop raises it. A read
  notes the generation when it starts, and stores its answer in the cache only if the generation
  is still the same; otherwise it returns the answer to its caller and stores nothing.
- A row whose source `updated_date` is older than the cached row's is never stored in the cache,
  whoever wrote the cached row: a caller's read or an event read. Equal dates replace the row, so
  a change the forge made without moving `updated_date` is still taken. These two rules are for
  the cache only; the event baseline has its own order rule (E3, E4).

The caller's rule (decision 3): look in the cache, read live before acting. The merge decision,
the approval count, the head before a verdict, the assignees before a change and a crew's scope
check before it claims are live reads. A page and a wake reason read `cached` or `within(n)`,
except the value of a field an event named: a consumer takes that from the event, or from
`signalled_value` for `field.changed` (E4, the consumer's rule), never from the cache.

To keep #436's "cache lifetimes stay as they are", each consumer passes today's lifetime as its
`n`:

| Read | Today | Mode after |
|---|---|---|
| Merge request detail, timeline, checks (`/pull`) | 30 s hard TTL (ref 15) | `within(30)` |
| Hover card (`/ref`) | 300 s (C2) | `within(300)` |
| Labels | 600 s (C2) | `within(600)` |
| Open lists with `poll=1` | probe-gated, 600 s ceiling (ref 15) | `within(600)`, probe first (see below) |
| Issue detail (`/issue`) | 1800 s, serve stale with one background re-read (ref 15) | `cached` plus a background `live` re-read past 1800 s |
| Members | 86400 s, serve stale with a background reload (C2) | as above, 86400 s |
| Dependency graph | 600 s, serve stale (C2) | as above, 600 s |
| Merger, needs-you counts and evidence, week numbers | live on each run (C6 C, C3) | `live` |

The open-list probe stays: while that list's fuse has polling off, the store knows when the
list changed and the probe is answered from the store; while polling is on, the probe runs as
today. Serve-stale with a background re-read is a helper in the package (`stale_ok(n)`), so the
radar's three copies of it become one.

**A host with no store.** A library host may run with no store at all. Then `cached` and
`within(n)` read live, nothing is stored, no event is written and no lock is taken. The
command-step merger runs this way (see "Packaging and standalone mode").

### Transport and credentials

- **One HTTP transport** (decision 4) on `urllib`, as `factory/forges.py` and Factory Costs already
  use: HTTPS only, or HTTP to the loopback; never follows a redirect, so a token is never resent to
  a `Location` (ref 4, ref 2); timeouts of 20 s per call and 120 s per paginated read, as the CLI
  transports have today (C1 §2).
- **One exception: CI downloads from GitHub's storage.** GitHub answers an artifact download and a
  job-log download with a redirect to short-lived storage (by GitHub's documentation; Factory
  Costs handles it today, `FC/github.py:17-21`, `:155-168`). For those two calls only,
  `ci.artifact` and `ci.job_log` on GitHub, a 3xx is followed once, to a `Location` whose host is
  on the storage list of the GitHub adapter: `*.blob.core.windows.net` and
  `*.actions.githubusercontent.com` for github.com (from GitHub's documentation, not checked here;
  the stand check of open point 19 confirms them). `*.blob.core.windows.net` matches any Azure
  storage account, not only GitHub's; that is accepted, because only GitHub's own TLS answer
  supplies the `Location` and no credential is sent with the second request. The `Location` is fetched with no credential
  header and no cookie, over https only (or http when the API itself is plain http, as Factory
  Costs allows today), with the same size cap and timeout, and a second 3xx is an error. A
  `Location` on any other host, and any 3xx of any other call, is an error that names the host.
  A GitHub Enterprise Server binding has no storage hosts until its config names them
  (`storage_hosts`, this design's choice), so its downloads fail with that host named. GitLab's
  downloads keep today's rule: every 3xx is an error, as in today's GitLab adapter
  (`FC/gitlab.py:20`, "it never follows redirects") and `factory/forges.py:47-48` (ref 4).
- **A bounded `Retry-After`.** A caller's read or write waits for `Retry-After` at most its own
  time budget (20 s per call, 120 s per paginated read); a longer wait raises `RateLimited` with
  the wait the forge asked for. A background event read or poll waits the whole time, with its due
  row left in place (E3).
- **Back-off on 429** for every system, reads and writes alike: 1, 2 and 4 s, the GitLab budget
  of today (ref 9). Two parts of this are new and listed in "Backward compatibility": GitHub,
  Redmine and `factory/forges.py` back off at all, and every system waits `Retry-After` when the
  forge sends it. Today's GitLab back-off cannot see `Retry-After`, because `glab api` exits on
  the first 429 without it (`B/gitlab_transport.py:278-286`). GitHub's secondary rate limit
  answers 403 with a `Retry-After` (GitHub's documentation, not checked in our code); the
  transport treats it the same.
- **Pagination** of a caller's reads per system as today (the event path's polls page by key,
  E5): GitLab `page` and `per_page=100` until a short page, at most
  40 pages (C1 §2); GitHub `Link` headers to the last page with no page cap, as `gh --paginate`
  reads today (C1 §2), with search capped as today (C1 §3.1 `search_pulls`); Redmine
  `limit=100&offset` until `total_count`. GitHub reads that
  need GraphQL today (enrichment, readiness, auto-merge, open threads, the viewer's open heads) use
  the GraphQL endpoint over the same transport.
- **A token per binding and role, from the credentials port** (decision 4; the port's shape is
  decision 13). The package asks `credentials.token(binding, system, host, role)` for every
  call and never stores a token past the call. The binding is part of the question because the
  gateway's credentials are per binding today: `identity.credential_for(host, role,
  binding_id)` (`B/identity.py:240`), `identity.acting_as(role, binding)` (`B/identity.py:77`),
  and the merger's reads name the binding (`B/ee_merger.py:1592-1603`). Two bindings on one
  GitLab host with different accounts so get different tokens. `contextvars` carry the acting
  role and binding across the package's threads, as `B/github_client_pulls.py` copies the
  context today (O5.2).
- **No token means refusal** (decision 4). When the port returns nothing, the call raises
  `NoCredential(role, system, host)` and sends nothing. Today the GitHub and GitLab transports run
  under the owner's own `gh` or `glab` login when EE has no credential for the role (ref 8); that
  path goes away.
- **No CLI.** No `gh`, `glab` or `az` is spawned, so the binary resolvers, the CLI config folders
  and the core's `github_runner` are not needed by the package (O5.2, C10 §2).
- **The GitLab host allowlist** is the config port's `gitlab_hosts()`; a host not on it and not
  `gitlab.com` is refused, and a port that fails returns an empty set, so every self-managed host
  is refused rather than widened (ref 10).
- **The sign-in proxy, once** (decision 4). The package implements the rules of `B/ee_via.py`
  (ref 7) that Factory Costs copied (ref 6): the `via` address is checked at every use (http(s) on
  127.0.0.1, `[::1]` or `localhost`, with a port and nothing else); one `via` for two hosts is
  refused; a call to `via` skips the outbound web proxy and never follows a redirect; a sign-in
  page instead of JSON is a `SignInExpired` error. The optional sign-in proxy port gives the `via`
  per host and the sentences the person reads (decision 13). `FC/via.py` is deleted.
- **Audit before the call.** Each call reports to the audit port before it is sent; a port that
  raises refuses the call, as the Azure transport refuses a spawn whose audit cannot be written
  today (C10 §3, O5.2).
- **Redaction.** Every error text passes the redactor port before it leaves the package (O5.2).
- **Errors.** One family in the package: `ForgeError(status, message)` with `NotFound`,
  `PermissionDenied`, `SetupError`, `SignInExpired`, `RateLimited`, `HeadMoved`, `NotSupported`,
  `NoCredential`, `Unreachable`. EE's `errors.py` classes become aliases during the move, so
  `except` clauses keep working (C10 §3).

### Systems in v1, and refusals

GitLab and GitHub for all three roles, Redmine for the tracker (decision 5).

Azure DevOps leaves the radar in #436: the ten `B/azure_*.py` modules, the `AZURE` entry in
`PROVIDERS` and `_CLIENTS` (ref 24, ref 1), the URL parsing for `dev.azure.com` and
`*.visualstudio.com` (`B/provider.py:164-183`), and the tests that cover them. A grep at
`8b46999e` finds "azure" in 21 test files and 13 UI files. No gateway has an Azure repository
connected, so Azure is removed with no "not supported" display in its place (owner, 2026-11-27;
open point 4). The code stays in git history.

Refusals the package keeps, each as `NotSupported` with the reason (C1 §6):

| Method | System | Why |
|---|---|---|
| `review(REQUEST_CHANGES)` | GitLab | GitLab has no such verb |
| `set_auto_merge` | GitLab | merge-when-pipeline-succeeds rides on `/merge` and merges at once when no pipeline runs |
| `merge(method=REBASE)` | GitLab | the endpoint cannot honour it |
| `open_list_probe(kind=pr)` | GitLab | no cheap open merge request count (the store answers it when webhooks are on) |
| `reply(thread)` on an issue | GitHub | only pull request review comments are threaded |
| merge or verdict review without a head | all | a verdict names the revision it was formed on |
| a call with no token for the role | all | decision 4 |

### Redmine in v1

Redmine is the model case of a tracker on its own system, and the first real one (owner,
2026-11-27). So besides the 13 methods `TrackedClient` sends to Redmine today (ref 2), the
Redmine adapter has these features, which the code does not use today (open point 5; assignment
added by the owner on 2026-11-27):

| Feature | Tracker method | Redmine REST API |
|---|---|---|
| Issue relations: the dependency graph and the `dependency-unblocked` wake | `relationships(numbers)`; `blocks` / `blocked` become our `blocked_by`, the raw `relation_type` is kept as `original_type` | `GET /issues/:id/relations.json`, or `GET /issues/:id.json?include=relations` ([Issue Relations](https://www.redmine.org/projects/redmine/wiki/Rest_IssueRelations)) |
| Participants: watchers of an issue | `watchers(number)`, `add_watcher(number, user)`, `remove_watcher(number, user)` | `GET /issues/:id.json?include=watchers`, `POST /issues/:id/watchers.json` with `user_id`, `DELETE /issues/:id/watchers/:user_id.json`, since Redmine 2.3.0 ([Issues](https://www.redmine.org/projects/redmine/wiki/Rest_Issues)) |
| Participants: the project's members, with whether each may be assigned | `members()`; a member's roles come with its membership, and a role's `assignable` flag from the role | `GET /projects/:id/memberships.json`, paged, a member being a user or a group ([Memberships](https://www.redmine.org/projects/redmine/wiki/Rest_Memberships)); `GET /roles/:id.json` with `assignable` ([Roles](https://www.redmine.org/projects/redmine/wiki/Rest_Roles)) |
| Assignment: who took the issue, which the crews' claim uses | `set_assignees(expected, new)` and the `assignees` of `issue(number)`, a list of at most one on Redmine; more than one in `new` is refused with `NotSupported` ("Redmine has one assignee") before any call, and nothing is written | read: `assigned_to` of `GET /issues/:id.json`; write: `PUT /issues/:id.json` with `assigned_to_id`, a user id ("currently no mechanism to assign by name", [Issues](https://www.redmine.org/projects/redmine/wiki/Rest_Issues)). The adapter maps a login to that id: `members()` gives each member's id and name, and Redmine returns a user's `login` only to an administrator or to that user ([Users](https://www.redmine.org/projects/redmine/wiki/Rest_Users)), so the adapter reads `GET /users/:id.json` as the app, as today's `_login` does (`B/redmine_tracker.py:189-205` at `4febcd91`); a key without administrator rights gets no login there, and the display name stands in, as today. `add_watcher` and `remove_watcher` take a `user_id` through the same mapping. A member that is a group has no login and is not offered for assignment in v1 (this design's choice). The Issues page lists `assigned_to_id` for creating an issue and elides the update fields, and does not say how the API clears the field; both the update and the clearing are checked on a real Redmine before the fake answers them |
| Issue creation, for the owner command "create an issue" | `create_issue(title, body, labels)`: the binding's project, the labels in the `Labels` custom field, and this repository in the `Repos` field as `set_repos` writes it (this design's choice) | `POST /issues.json` with `project_id`, `subject`, `description`, `custom_fields` ([Issues](https://www.redmine.org/projects/redmine/wiki/Rest_Issues)) |

Whether the reader's key may read `/roles/:id.json` without Redmine administrator rights is not
stated in the docs and was not checked; if it may not, `members()` lists the members and marks
`assignable` as unknown. Step 3 builds these methods into the Redmine adapter and its fake.

### Redmine: what changes, and what is not supported

Every issue question goes to the tracker; a capability Redmine's adapter does not have answers
`NotSupported`, never the code host and never an empty answer (decision 10). An empty list
would read as "there are none", so the package never returns one for a
missing capability, and the page or crew view that asked states it in words. The places that change
for a Redmine-bound repository, from C1 §5 and §7, C2 open points and C5 open points:

| Place | Today on a Redmine-bound repository | After |
|---|---|---|
| Assign people on the issue page (`set_issue_assignees`, `B/http_routes/issue_writes.py:380-384`) | writes the code host's issue with the Redmine number (C2 open point 2) | writes Redmine's single assignee ("Redmine in v1"); a request naming several people is refused with "Redmine has one assignee" and changes nothing |
| Create a label (`/labels/create`, `create_label`) | creates it on the code host, while the list comes from Redmine | "not supported" (labels are the `Labels` custom field's values; changing them is Redmine administration) |
| Members list and its fallback (`/members`, `list_repo_collaborators`, `derive_members`) | the code host's members | the Redmine project's members ("Redmine in v1") |
| Open-issue list probe (`poll=1`, `probe_open_list(kind=issue)`) | asks the code host about a list Redmine serves (C1 §7 point 2) | not supported; the list refreshes at the 600 s ceiling while polling, and from the store when Redmine changes are polled |
| Reply in a thread on an issue (`post_comment_batch` with replies) | the code host | "not supported"; plain comments in a batch are sent one by one to Redmine |
| Mention wakes on Redmine issues (`list_threads_updated_since`, `list_repo_comments_since`) | code host numbers read as Redmine ids, or Redmine never read (C5 open point 2) | `NotSupported` for issue mentions, and the crew page says mentions in Redmine issues do not wake the crew; merge request mentions still come from the code host role |
| Dependency graph (`/deps`) and the `dependency-unblocked` wake | the code host's links walked with Redmine numbers (C2 open point 3, C5 open point 3) | Redmine's issue relations ("Redmine in v1"), so the graph and the wake use Redmine ids |
| `requester-replied` wake (issue comment count) | `comments` is always 0 (ref 2, C5 open point 5), so it never fires | `NotSupported` from the package, and the crew page says the `requester-replied` wake does not fire on Redmine |
| Reactions, `thumbs_up`, `author_association` in issue lists | not in Redmine rows | `NotSupported` for these fields; the list shows them as not available, never as zero |
| Owner command "create an issue" (`_create_issue`, `B/ee_owner_cmd.py:684-701`) | creates it on the code host | creates it in Redmine ("Redmine in v1") |
| Edit the claim comment on remove (`B/ee_remove.py:74-85`) | edits on the code host | "not supported"; the remove step says what it could not change |
| Review verdict wake (`_latest_review_decision`, `B/crew_runtime.py:551`, its read at `:563`) | on GitHub reads the issue timeline with the pull request number; since #446 GitLab reads the merge request's own timeline (`_pr_events`, `:516-523`). C5 open point 1 was written before #446 | reads the code host's reviews |

Who-am-I on Redmine (`GET /users/current.json`) and `derive_members` exist in
`B/redmine_tracker.py:555` and `:494` but are not reachable through `TrackedClient` (C1 §7 point 4);
the adapter exposes `whoami`, so `_forge_identity` compares Redmine logins with Redmine actors.

### Links layer

Each issue to merge request link is stored with its source and the time it was found
(decision 7; O2):

| Source | Found from | Systems |
|---|---|---|
| `forge_closing` | the forge's own closing list: GitLab `closes_issues`, GitHub `closingIssuesReferences` | GitLab, GitHub |
| `fixes_line` | the merger's line-anchored rule `fcore.FIXES` / `fixes_issues` (ref 3) over the merge request body | all, and the only source on Redmine |
| `closing_word` | a closing word and `#N` anywhere in the title or description (`close #N`, `fixes: #N`), the unanchored rule that Factory Costs, the week numbers and the design progress view use today (ref 5, ref 26) | all |
| `mention` | a cross-reference in the issue timeline, or `#N` elsewhere in the text | GitLab, GitHub |
| `branch_name` | `issue-N` in the source branch, Factory Costs' rule (ref 5) | all |

**Which links decide.** Merge, issue closing and tier choice use only `forge_closing` and
`fixes_line` (`closing_issues(pr, trusted_only=True)`, the default). The other three sources are
for display, counts and cost only (decision 7). The merger reads `closing_issues` `live`, at the
head it merges, because a crew can edit the description until the merge (O2 point 6).

**The merger closes, and a close is idempotent.** A forge closes issues by a closing line only on
a merge into the project's default branch: GitLab's and GitHub's own issues, and Jira issues
through GitLab's Jira issues integration ("The commit or merge request must target your
project's default branch", [GitLab docs](https://docs.gitlab.com/integration/jira/issues/);
the Jira part is from the docs and was not checked live). The steps of a route merge into a
feature branch, so the forge closes nothing for them, and the merger closes the issues of
`closing_issues` itself after every merge it makes. Closing an issue that is already closed, by
the forge or by a person, is a no-op and no error (owner, 2026-11-27).

**Tracker issues.** On a binding whose tracker is not the code host's system (Redmine in v1) only
`fixes_line` counts: the forges' closing list APIs (`closes_issues`, `closingIssuesReferences`)
do not return the tracker's issues, though GitLab's Jira integration may close Jira issues itself
on a merge into the default branch (above; decision 7, O2 point 5).
The line is plain `Fixes <tracker id>` on its own line, with no tracker name: `Fixes #123` on
Redmine, `Fixes PROJ-123` on Jira. The binding's tracker reads the id (owner, 2026-11-27; open
point 13). The owner's reason: in an enterprise setup the forge is never the tracker, so the id
has one reader. For Redmine the line rule is today's `fcore.FIXES` (ref 3) with `#N` read as the
Redmine id; a Jira adapter, not in v1, would bring its own id pattern. Known limit: on a merge
into the default branch GitLab and GitHub also read `Fixes #123` as their own issue #123 of that
project, which matters only for a project that keeps issues of its own next to its tracker.

**Two closing rules of the built-in merger go away** (#437's part, "What the merger gets").
Both are looser than decision 7 allows, so both are behaviour changes, listed in "Backward
compatibility":

- `_REF` (`\bRedmine\s*#(\d+)\b` anywhere in the title or description, ref 25). Today
  `_after_merge` comments on or closes every Redmine issue it names (`B/ee_merger.py:1523-1540`).
  After: `_after_merge` acts only on the Redmine issues of `fixes_line` in the description.
  `_has_merged_ref` (`B/ee_merger.py:1568-1618`), which decides whether another repository's
  part of a multi-repository issue has landed, keeps its four checks of the forge's record
  (merged by the merger login, after the issue was created, commit on the default branch, text
  not edited after the merge). Its forge search looks for the text `Fixes #N` in title and
  description instead of `Redmine #N` (`:1603`), and it keeps a row only when that row's
  description has the `Fixes #N` line, instead of matching `_REF`. The text the crews are told
  to write changes with it: the Redmine crew note "Put `Redmine #<n>` in the merge request's
  description" (`B/ee_tracker.py:273`) becomes "Put `Fixes #<n>` on its own line in the merge
  request's description". The docs that describe the old rule change in the same merge request
  (`EE/docs/modules/merger.md:181`, `EE/docs/modules/multi-repo.md:13`, `:27`, `:29`,
  `EE/docs/modules/tracker.md:20`, `EE/testenv/e2e/scenario.v0.1.md:37`, `:44`). Two run records
  that describe the old rule stay as they are, as history of the runs they record:
  `EE/docs/e2e-v0.1.md:82` and `EE/docs/e2e-v0.1-t15b.md:47`.
- `_PART_REF` (`\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+#(\d{1,9})\b` anywhere in the title
  or description, ref 25). Today `_close_parts` (`B/ee_merger.py:1372-1393`) closes the part
  issues of a feature branch it names. After: it closes the parts named by `fixes_line` in the
  description, still only those the hand-over note lists as steps. The crews' instructions
  already ask for a `Fixes #<n>` line in step merge requests into a feature branch
  (`templates/agents-factory-section.md:141`), so no prompt changes; a step merge request whose
  only closing text is mid-sentence or in the title no longer closes its part.

**The counters read named sources and fields** (this design's choice). Each `closing_word` link
records the field it was found in (`title` or `description`) and its order in that field. The
package's `closing_word` rule is the week numbers' one, the widest of the three: a closing word,
an optional colon, then `#N` (`B/ee_numbers_week.py:56`). Each counter then reads:

| Counter | Today | After |
|---|---|---|
| Week numbers (`B/ee_numbers_week.py:230-231`) | GitLab's `closes_issues` united with its own `_CLOSES` over the description only | `forge_closing` united with `closing_word` in `description`, then the `[:CLOSES_READ]` cap of `B/ee_numbers_week.py:231` applied after the union, as today: the same set |
| Factory Costs' cost per issue (`FC/common.py:32-33`, `:162`) | the first `close #N` in the description, else `issue-N` in the branch; no colon | the first `closing_word` in `description`, else `branch_name` |
| Design progress view (`B/ee_design_progress.py:42`, `:87`, `:92`) | `close #N` in the title and the body; no colon | `closing_word` in `title` and `description` |

Their own regexes go away. One count changes and is listed in "Backward compatibility": Factory
Costs and the design progress view also take the colon form (`Fixes: #N`), which they skip today.
- Merge request to pipeline: by head sha, filtered by `source` and by the owning project, so fork
  pipelines and parent pipelines are told apart, as `_own_pipelines` and `_CI_SOURCES` do today
  (ref 12, O2). GitLab merge-result pipelines run on a merge commit; the package links them through
  `merge_base_target` as the merger does (C6 A). Whether DevLake stores the merge-result sha is not
  confirmed (O2) and does not matter here, since we do not use DevLake's links.
- Issue to issue: GitHub's dependencies API and GraphQL, GitLab `issues/:iid/links` (C1 §4), as
  `relationships` with `original_type` next to ours (`blocked_by`).

### Events

The package emits its own event names, with every field a consumer reads as a plain field
(decision 6). The starting vocabulary is O4, which comes from C9 §2. An event is:

```json
{"position": 81234, "name": "mr.merged", "at": "2026-11-25T21:14:03Z",
 "binding": "gitlab.example.com/acme/shop", "role": "code_host", "system": "gitlab",
 "source": "webhook", "number": 42, "head_sha": "9f3c…", "target": "beta/v0.2",
 "merged_date": "2026-11-25T21:14:01Z", "merged_by": "factory-merger",
 "merge_commit_sha": "1a2b…", "closing_issues": [{"number": 436, "source": "fixes_line"}],
 "object": "gitlab:gitlab.example.com:acme/shop:pr:42", "version": 17}
```

Every event comes from an event read applied against the event baseline, never from the cache or
a webhook payload (E2, E4 in "The event path"). `source` (`webhook`, `poll`, `branch` for the
mergeability trigger of E7) names only what made that read due. `at` is when the package learnt
it, by the gateway's clock; the object's own times, by the forge's clock, are in its fields.
`object` and `version` name the event object and the send number of the read that produced the
event (E1, E3). One read can emit several events with the same `object` and `version`, so a
consumer recognises a repeat by `position` (E8). Events of one object come in the order of its
reads; events of different objects are not ordered. For example, `comment.created` can come
before `issue.opened` for a new issue, and `mr.merged` before its head's `pipeline.finished`, so
a consumer does not assume an order across objects.

| Event | Fields | Consumers that react (C9 §1, §2) |
|---|---|---|
| `issue.opened` | `number`, `title`, `url`, `created_date`, `author`, `labels`, `updated_date` | the new-issue bell (`watch._poll_repo`); the crew wake for a new issue (`_new_issue_wakes`); the crew wake for an issue in a crew's scope, when it is labelled at creation (`_scope_wakes`); the list reconcile (`ee_reconcile`); the open-list probe |
| `issue.closed` | `number`, `status`, `state_reason`, `resolution_date`, `actor` | the mark that a crew's work item was closed on the forge (`_mark_closed_items`); the `dependency-unblocked` wake; the list reconcile (`ee_reconcile`); the crew sweep's per-item fingerprint (`fingerprint_item`) |
| `issue.reopened` | `number`, `status`, `actor` | the closed mark is cleared (`_mark_closed_items`); the crew sweep takes the item up again (`sweep_repo`) |
| `issue.updated` | `number`, `updated_date`, `title`, `description` (changed fields only) | the human-answer wake re-arms (`detect_human_answers`); the open-list probe; the merger's check whether another repository's part landed (`_has_merged_ref`) |
| `issue.links.changed` | `number`, `blocked_by` added and removed, each with `original_type` | the `dependency-unblocked` wake (dependency graph) |
| `label.added` | `object` (`issue` or `mr`), `number`, `label`, `actor`, `created_date`, `labels` after | the crew wake for an issue that enters a crew's scope, including `factory::for_triage` (`_scope_wakes`); the merger's scope, tier and who-added-the-label rules (`scope_labels`, `issue_tier`, `label_adder`); the merger's notes that a label was ignored (`note_ignored`, `note_tier_ignored`). The merger re-reads label events live ("Decisions still read live"); the event only starts its evaluation, so `actor` is never a trust input |
| `label.removed` | as `label.added` | the human-answer wake when the needs-human label goes (`detect_human_answers`); the merger's note that a merge request left its scope (`note_left_scope`); the backlog decision |
| `comment.created` | `object`, `number`, `id`, `thread_id`, `author`, `body`, `created_date`, `updated_date`, `thread_labels` (GitLab) | the `requester-replied` and `post-merge-comment` wakes (by comment id, no longer by count); the mention wake (`_detect_mentions`); the merger's override command (`fcore.parse_overrides`); the merger's adoption of a person's merge request (`merger.adoption`); the hand-over note that names a feature branch (`feature_targets`); the merger's own markers |
| `comment.edited` | `object`, `number`, `id`, `author`, `body`, `created_date`, `updated_date` | the mention wake (`_detect_mentions`); the hand-over note, which must be unedited to count (`feature_targets`, `B/ee_merger.py:1291`, through `_unedited`, `:1181`) |
| `mr.opened` | `number`, `head_sha`, `head_ref`, `base_ref`, `is_draft`, `author`, `title`, `description` | the list reconcile (`ee_reconcile`); the open-list probe; the merger |
| `mr.updated` | `number`; `changed`, the names of the fields that changed (`head_sha`, `is_draft`, `mergeable`, `base_ref`, `description`, `title`); the new value of each; `versions` (GitLab) when the head moved | the merger: approvals after the newest push, and one note per head (`note_once`); the merger's scope and tier when the target or description changed; the needs-you list and its counts per head (`_read_list_again`, `needs_you_notify`); the CI-failure bell (`ci_watch`); the time a draft became ready (`_ready_since`); the `merge-conflict` wake when `mergeable` changed |
| `mr.merged` | `number`, `head_sha`, `base_ref`, `merged_date`, `merged_by`, `merge_commit_sha`, `description`, `closing_issues` with sources | the `pr-merged` wake; the closed mark on crews' work items (`_mark_closed_items`); the week numbers; the design progress view for a part (`_read_closed_again`); the merger's check whether another repository's part landed (`_has_merged_ref`); the merger's after-merge work: closing issues on the default branch and on a feature branch, and Redmine (`after_merge`, `close_fixed`, `_close_parts`, `_after_merge`) |
| `mr.closed` | `number`, `status`, `actor` | the closed mark on crews' work items (`_mark_closed_items`); the list reconcile (`ee_reconcile`) |
| `mr.reopened` | `number`, `status` | the closed mark is cleared (`_mark_closed_items`) |
| `review.submitted` | `number`, `reviewer`, `verdict` (our review enum), `original_status`, `commit_sha`, `submitted_date` | the `review-verdict` wake; GitHub's approvals valid on the head (`github_head_approvers`); the needs-you evidence |
| `approval.changed` | `number`, `approver`, `verdict` (`approved` or `approval_withdrawn`), `at`, `head_sha` | GitLab's approvals valid on the head (`gitlab_head_approvers`); the merger's approver rule; the week numbers |
| `pipeline.finished` | `pipeline_id`, `sha`, `ref`, `source`, `project`, `parent_pipeline`, `status` (our check enum), `original_status`, `attempt`, `failed_jobs`, `url` | the `ci-changed` wake; the CI-failure bell, once per failed attempt; the merger's check reading and its wait; the merger's watch of the default branch going red or green (`watch_main`); the needs-you evidence |
| `check.completed` | `sha`, `id`, `name`, `app`, `workflow`, `status`, `original_status`, `attempt`, `allow_failure` | the `ci-changed` wake; the merger's check reading (GitHub check runs of any app) |
| `job.status` | `job_id`, `pipeline_id`, `name`, `sha`, `status`, `started_date`, `retried` | the merger's retry of a review job, and its re-merge of a stale repository-wide merge (`Remerge`) |
| `commit.status` | `sha`, `context`, `state`, `creator` | the merger's check reading (`github_check_results`, `gitlab_status_results`); the needs-you evidence |
| `branch.pushed` | `branch`, `before`, `after`, `is_default` | an EE step that waits for a new head (`ee_steps.run_step`); the merger, which reads its rule file again at the new head; the triage prompt at the head; the merger's re-merge (`Remerge`) |
| `branch.protection.changed` | `branch`, `rules` | the hand-over check that a feature branch is protected (`feature_targets`); polled only, every 10 minutes by E9's safety net (decision 17) |
| `artifact.published` | `job_id`, `name`, `size`, `expired` | Factory Costs' usage records; the merger's `not_needed` checks read from `plan.json` |
| `field.changed` | `object` (`issue`, `mr`, `comment`, `branch`, `branch_protection` or `checks`), `number`, `id` (comment), `branch`, `sha` and run id (checks), `fields`: the names of the fields that changed with no forge order (E4), no values | the consumers of the events it replaces; each takes the value with `forge.signalled_value(event)`, never by a live or cached read (E4, "the consumer's rule") |

The path emits `field.changed` instead of the event that would carry the value for every change
E4 cannot order by a forge marker (E4, "Signal-only fields"):

- on GitHub every change of a compared field of an issue, pull request or comment after its first
  read: `label.added`, `label.removed`, `issue.closed`, `issue.reopened`, `issue.updated`,
  `mr.closed`, `mr.reopened`, `mr.updated` and `comment.edited` are not emitted there;
- on every system the change of an approval, of an existing review, of links and of `mergeable`,
  so `approval.changed` and `issue.links.changed` are never emitted and stay in the table only
  as the names `field.changed` replaces; a branch head (`branch.pushed`) and a branch protection
  (`branch.protection.changed`);
- on GitLab and Redmine a change whose answer E4 orders only by the settled read (an equal
  `updated_date` with no newer Redmine journal id), whatever the field; with the vendor facts of
  E4 that is only the fields above;
- a run of a commit's checks whose finished status changes within one attempt (E4).

A review id seen for the first time still emits `review.submitted`, a first read still emits
`issue.opened`, `mr.opened` and `comment.created` with their values, and a merge emits
`mr.merged`, since none of them has an older value.

Left out on purpose:

- `package.published` (the release channel). It is a package registry read, not a repository
  event, and the release channel stays in EE (C9 open point 13).
- `label.created` and `label.edited`. No consumer reacts today; the label list stays a read
  (C9 §2).
- Derived events such as "needs you" and crew wakes. They are reactions inside the gateway, not
  forge events (O4).

**CDEvents** is only an outbound translator (decision 6): a function from our event to the
CDEvents v0.5.1 type where one exists (`ticket.created`, `ticket.updated`, `ticket.closed`,
`change.created`, `change.updated`, `change.merged`, `change.abandoned`, `change.reviewed`,
`pipelinerun.finished`, `taskrun.started`, `taskrun.finished`), with the fields CDEvents' closed
subjects cannot carry in `customData` (O4). Events with no CDEvents type are not translated. Nothing
in the gateway reads CDEvents.

### The event path

Every event comes from one path, and the rules below are its invariants (this design's choice).
Other sections refer to them as E1 to E9 and do not restate them. The path tracks six kinds of
event objects, each with one event read that every source uses:

| Event object | Key | Event read | Found by |
|---|---|---|---|
| Issue (with labels, state, assignees, its `blocked_by` links; on Redmine its journal comments) | binding, number | the tracker's issue read: GitLab `GET /projects/:id/issues/:iid` and `issues/:iid/links`, GitHub `GET /repos/:o/:r/issues/:n` and its dependencies (`issues/:n/dependencies/blocked_by`), Redmine `GET /issues/:id.json?include=journals,relations` (relations in v1, "Redmine in v1") | the issues list; Issue Hook, `issues` |
| Merge request (with labels, head, draft, `mergeable`, reviews and approvals) | binding, number | the code host's single read, GitLab `GET .../merge_requests/:iid` plus `/approvals`, GitHub `GET /repos/:o/:r/pulls/:n` plus `/reviews` | the merge requests list; Merge Request Hook, `pull_request`, `pull_request_review`; E7 |
| Comment | binding, comment id | the single comment read: GitLab `GET .../notes/:id` on its issue or merge request, GitHub `GET .../issues/comments/:id` or `.../pulls/comments/:id` | the comments list; Note Hook, `issue_comment`, `pull_request_review_comment` |
| Checks of one commit | binding, sha | the CI read for that sha: GitLab pipelines for the sha with their jobs, and for the head of an open merge request also that merge request's pipelines (`merge_requests/:iid/pipelines`), which list the merged-results and merge-train pipelines that run on a temporary merge commit and that `pipelines?sha=<head>` may not list ("Checks for #436", item 15), and the sha's commit statuses (`repository/commits/:sha/statuses`), which hold statuses posted from outside GitLab CI; GitHub check runs, the commit statuses (`commits/:ref/statuses`, every status, as the merger and needs-you read them today) and the workflow runs (`actions/runs?head_sha=`) of the sha, with each finished workflow run's artifacts (`actions/runs/:id/artifacts`) for `artifact.published`; GitLab jobs carry their artifacts | CI per head (E9); Pipeline Hook, Job Hook, `check_run`, `check_suite`, `workflow_run`, `status` |
| Branch | binding, branch | `branch_head(branch)` | E7; Push Hook, `push` |
| Branch protection | binding, branch | `branch_protection(branch)`: GitLab `GET /projects/:id/protected_branches/:name`, GitHub `GET /repos/:o/:r/branches/:b/protection`; one call, with no order of its own, so it is applied as a branch head is (E4) | E9's safety net only; no webhook covers it |

An event read made of several calls is one read: if any call fails, the whole read fails under
E3, so a failed second call never reads as "not read" while the first call's `updated_date` moves
the baseline on. Each call can be answered by its own replica, and every page of a paged call is
a call of its own. E4's rule for composite answers says which parts of such an answer may be
applied. These are all the event reads made of more than one call or page, each call with what
orders it and the model scenario that checks it ("How the event path is checked"). A Redmine issue
(`include=journals` returns the journals in the same response), a comment
and a branch are one call each.

| Read | Call (every page is a call) | What orders it (E4) | Scenarios |
|---|---|---|---|
| Issue, GitLab and GitHub | the issue call (`issues/:iid`, `issues/:n`) | its date, else the settled read | `R12A`, the issue scenarios of the pass set |
| | the links call (`issues/:iid/links`, GitHub's `blocked_by` dependencies; paged) | composite answers: no shared marker, so a links difference waits for the settled read | `R14C`, `R14D`, `R14E` |
| | the actor calls, when the labels or the state differ: GitLab `resource_label_events` and `resource_state_events`, GitHub's issue timeline (paged) | nothing: they give only `actor` ("Label events carry their actor"), which is not compared | not modelled (items 30, 35) |
| Merge request, GitLab | `merge_requests/:iid` | its date, else the settled read | `R12D`, `R13C` |
| | `/approvals` | composite answers: no shared marker, so the settled read | `R11B`, `R11C`, `R13C` |
| | the actor calls as for an issue; `/versions` (paged) when the head moved, for `versions`; `closes_issues` (paged) on a merge, for `closing_issues` | nothing: not compared; the merger reads approvals, versions and the closing list live ("Decisions still read live") | not modelled |
| Pull request, GitHub | `pulls/:n` | its date, else the settled read | `R12C`, `R12E`, `R13D` |
| | `/reviews` (paged) | composite answers: no shared marker, so the settled read | `R11A`, `R13D`, `R14B` (its pages as one call) |
| | the timeline for `actor`; GraphQL `closingIssuesReferences` on a merge, for `closing_issues` | nothing, as for GitLab | not modelled |
| Checks of a commit, GitLab | `pipelines?sha`, `merge_requests/:iid/pipelines` (paged) | they list which pipelines the commit has; a pipeline missing from a lagging page is a missing run | `R12F` |
| | each pipeline's jobs (paged) | composite answers: every page names the pipeline's status; pages that disagree make the pipeline an older run | `R13A`, `R13B`, `R12F` |
| | the commit statuses (`repository/commits/:sha/statuses`, paged) | per run: a status context is one run, its newest status id the attempt, one row of one page | `R12G` (the GitHub shape) |
| Checks of a commit, GitHub | check runs, commit statuses, workflow runs (each paged) | per run: a run's status and attempt are one row of one page, so per run by attempt and status | `R12G` |
| | each finished workflow run's artifacts (`actions/runs/:id/artifacts`, paged) | per artifact id: an artifact missing from a lagging page is a missing run | not modelled |
| A read that got 404 | the object, its parent, for a comment whose parent is gone also the project | composite answers: no shared marker, so the settled read when the object has a baseline row (E3) | `R12H`, `R12I`, `R15P`, `R15D`, `R15Q` |
| A poll (E5) or the seed (E6) | each page of the list | nothing is compared: a page only makes reads due; a row a lagging page leaves out is listed by the next poll's 60 s overlap | not modelled (a lagging list) |

**E1. What the baseline holds.** Per event object, the event baseline holds the fields the event
path compares, each either a value or "not read", plus the source `updated_date`, the send number (E3)
and the answer time of the read that wrote it (when its last call answered, E4), and, for a Redmine issue, the id of the newest
journal that read saw (E4). Titles, descriptions and comment
bodies are kept as a hash.
Only the apply step of E4 writes it. A caller's read in any mode, a `stale_ok` re-read and a
write's drop change the cache only. A row lives as long as its binding and is removed with the
binding, never by age, so an object the path has seen is never "first seen" again. An object
that E3 marks gone keeps its row, marked gone, until a complete poll lists it again (E3).

**E2. Only an event read is compared.** Polls, signals, the mergeability trigger (E7), the CI
per-head poll (E9) and the seed (E6) only make an event read due. None of them compares a list
row or a webhook payload with the baseline, and none writes a compared field from one. So every
source compares the same shape of an object, and a field a list does not return (GitHub's pull
request list has no `mergeable`, by GitHub's documentation, not checked in our code) never looks
like a change. Shortcut: an adapter may later take a list row as the event read for one kind,
when a test with recorded answers shows the list returns every compared field; v1 does not.

**E3. One read of an object at a time, applied in send order.** A due read is a row in the
store's due table, written before the receiver answers 200 and, for a poll, in the transaction
that ends the poll (E5), so a restart does not lose it. Per object the path is in one of four
states: idle; a read due; a read running; a read running with one more due. At most one event read
of an object runs at a time. Reads of one object start at most once per 5 s, and one more read
due while a read runs starts after that read has finished. Each read takes the object's next send
number when it is sent. So the reads of one object finish in the order they were sent, and the
read applied last is always the one sent last. A read that fails (timeout, 5xx, 429 past its
budget) leaves its due row; it is sent again after 30 s, then every 60 s (the polling cadence of
"Change sources", whatever the object's fuse says), and the setup page names an object that
stayed due for 10 minutes. A store has one writer process (E3 holds within it; a second writer is
refused by the lock, see "Packaging and standalone mode"). Two cases are not failures:

- **At start**, the package turns every "a read running" and every "a read running with one more
  due" into "a read due", because a read that was in flight when the gateway stopped never
  finishes.
- **A 404 ends the object's path only when its parent is readable.** GitLab and GitHub also
  answer 404 when the token cannot see the project or the object, so a 404 alone does not prove a
  deletion. On a 404 the same read also reads the object's parent: the project
  (`GET /projects/:id`, `GET /repos/:o/:r`, Redmine `GET /projects/:id.json`) for an issue, a merge
  request, a commit's checks or a branch, and the issue or merge request for a comment. For an
  object that has a baseline row, only a settled read (E4) can end its path. An earlier 404 is dropped, marks nothing and makes the settled
  read due, because a replica that does not have the object yet answers 404 while the parent call
  reads, and a gone mark would stop every later read of an object no list lifts, such as an E7
  target branch (scenario `R12I`). A deleted
  issue or merge request takes its comments with it, so when a comment's parent answers 404 or 410
  as well, the same read also reads the project. When the parent read succeeds, or, for a comment
  whose parent is gone, the project read succeeds, in one transaction the due row is removed and
  the baseline row, if there is one, is marked gone; nothing is emitted. The parent's own read
  ends the parent's path. When the last read fails too, the 404 is a failed read under the rule
  above: the due row stays, and the setup page names the object after 10 minutes as one the token
  may no longer see. Redmine answers 403, not 404, for an issue the key cannot see (Redmine's
  behaviour, not checked here); a 403 is a failed read under the same rule, so it stays due and is
  named after 10 minutes. Two GitHub answers end the path the same way with no parent read, because
  they say the object left the repository (by GitHub's documentation of "Get an issue"): 410 for a
  deleted issue, and for an issue of a repository whose issues are disabled; and 301 for an issue
  transferred to another repository, which the transport does not follow ("Transport and
  credentials"). A 301 ends the path only when its `Location` names a repository id other than the
  binding's: that is a transfer, which reads as gone and emits nothing. A 301 whose `Location`
  stays under the binding's repository id (the repository itself was renamed or moved) marks
  nothing gone: it is a binding error, a failed read under the rule above, so the object stays due
  and the setup page names the binding. A GitLab issue made confidential
  answers 404 to a reader without access while its project reads, so it is marked gone the same
  way, and consumers keep it as they last saw it. When it is made public again, only a complete
  poll that lists it lifts the mark, which E9's safety net runs within 10 minutes. A signal or a trigger for a gone
  object makes nothing due, with one exception: E7's read of the target branch of an open merge
  request, on each poll of the merge requests list, lifts that branch's gone mark, since the open
  merge request names it. A replica lagging past 60 s can answer even a settled read with 404
  for a branch just created, and no list lists branches, so without it every later push to that
  branch would be missed (scenarios `R15D`, `R15Q`). A target branch that is really deleted costs
  one read per such poll until its merge requests close. A row of a complete poll (E5) lifts the gone mark and makes the
  object's event read due, since a listed row proves the object exists. A signal for an object
  the binding never had ends at its first read the same way and writes no baseline row, and a
  comment signal that names a made-up parent ends at the project read, so made-up ids cannot keep
  the due table growing. A replica that does not have a new object yet answers 404 too; that
  object has no baseline row, so the 404 stores nothing, and the object's next poll row or signal
  reads it. With E9's safety net that is within 10 minutes.

**E4. How a read is applied.** In one SQLite transaction (`BEGIN IMMEDIATE`) the package reads the
object's baseline row, compares, appends one event per difference, writes the new baseline,
removes the due row and fills the cache under the rules of "Read modes". The compare inside the
transaction is what keeps two applies from both comparing with the same old row. The rules:

- A read whose send number is not above the baseline's is dropped. Under E3 this cannot happen in
  one host; the check makes a broken order visible in a test instead of emitting it.
- A read is a stale answer from the forge (a lagging replica) when its source `updated_date` is
  older than the baseline's. It is dropped, emits nothing, and makes one more read due 10 s later,
  once. For the checks of a commit the order is per run. A run whose attempt in the answer is
  earlier than the baseline's, or whose status is earlier within the same attempt (running comes
  before finished), is left out of the compare: it keeps its baseline status and emits nothing,
  and the other runs of the answer are compared as usual. When no run of the answer is left to
  compare, the answer is a stale answer as above. Such a run comes from a lagging replica, or on
  GitLab from a manual job played on a finished pipeline, which sends that pipeline back to running
  within the same attempt; the commit's other pipelines are not held back while it runs. A
  later attempt of a run is not older: its statuses are compared as changes, so a run that fails
  again after a retry emits its second failure. A run the baseline holds that is missing from the
  answer does not make the answer stale. It is left out of the compare, keeps its baseline status
  and emits nothing, and the other runs are compared as usual. A run can be missing because a
  lagging replica does not have it yet, or because it was deleted: GitLab lets a Maintainer delete
  a pipeline and can delete old pipelines on its own, and GitHub lets a person delete a workflow
  run (vendor behaviour, not checked here). Neither is a change consumers act on. So a new
  pipeline on a commit whose old pipeline was deleted is compared as usual and emits. The baseline
  keeps the deleted run's status, so a commit's row holds at most the runs it ever had. The CI read
  of a commit pages every run and status of that commit, and a failed page fails the whole read
  ("Methods per role"). What a run and its attempt are, per system:
  - GitHub: a check run is one run per id, and a re-run gets a new id. A workflow run is one run
    per id, with `run_attempt` as its attempt; its status and attempt are one row of
    `actions/runs?head_sha=` (item 34). A commit status is one run per context, and its
    attempt is the id of the context's newest status in `commits/:ref/statuses`, which lists every
    status, so a context that goes from `success` back to `pending` starts a new attempt. GitLab's
    commit statuses (`repository/commits/:sha/statuses`) are runs the same way.
  - GitLab: a job is one run per id, and a retry gets a new id. A pipeline is one run per id, and
    its attempt is the number of its jobs that were retried (the `retried` flag of the pipeline's
    jobs read with `include_retried=true`, by GitLab's documentation, not checked here), so a job
    retried in place starts a new attempt of its pipeline. `pipeline.finished` carries that number
    as `attempt`. A pipeline's status and attempt both come from its jobs call, each of whose jobs
    names its pipeline's status, and the pages of that call must agree on it (composite answers,
    below; "Checks for #436", items 28 and 33). The pipelines calls only list which pipelines the
    commit has. A pipeline with no job on any page yet takes its status from them; a pipeline with
    jobs takes it from its jobs pages only.

  Within one attempt, a run whose finished status in the answer differs from a finished status
  in the baseline (GitLab: a manual job played on a passed pipeline that then fails) has no order
  either: its status is applied only from a settled read (below), and its change is emitted as
  `field.changed` (scenarios `R15S`, `R15R`). Until then that run keeps its baseline status and
  the read is due again as for a settled read; the other runs of the answer wait with it.

  A branch has no such order, because a force-push can move its head back, so a lagging replica
  could set the head back inside the 60 s bound (scenario `R15V`). A branch answer, and a branch
  protection answer, that differs from the baseline is applied only from a settled read, as an
  equal-date answer is (below), and its change is emitted as `field.changed`. A force-push back
  is applied the same way. So a branch's `field.changed`, and E7's reads of the merge requests
  that target it, come about 60 s after the push.
- Otherwise each compared field is checked. A field the read did not return is "not read": it is
  no change, and the baseline keeps its value. `mergeable` = `checking` counts as "not read" and
  starts the recheck of E7, so a forge that recomputes mergeability does not flip the value back
  and forth. A field the baseline holds as "not read" that the read returns emits its event, with
  no previous value. For example, a merge request opened conflicted emits `field.changed` naming
  `mergeable` (a signal-only field, below) when its recheck reads `conflict`. Only the seed's fill read (E6)
  writes such a field with no event.
- An equal `updated_date` is not stale, because the forge changes some fields without moving it
  (mergeability, ref 11 for checks), and because GitHub and Redmine give dates to the second, so
  two changes within one second carry the same date. But an equal date cannot order two answers
  either: an answer with the baseline's `updated_date` that differs from the baseline in a
  compared field may come from a lagging replica, on the first read and on any read after it. Such
  an answer is ordered in one of two ways:
  - **By change record**, on Redmine only. Its journal ids are ordered, and `include=journals`
    returns them in the same response as the issue, so the newest id and the issue's fields come
    from one replica. The apply step stores the newest journal id on the baseline row (E1). An
    equal-date answer whose newest id is above the baseline's is newer and is applied at once. One
    whose id is below is a stale answer and is dropped as above. GitHub's records, the issue's
    events, come from another call than the issue or pull request, so by the rule for composite
    answers they order nothing (scenario `R12A`): GitHub is ordered by the settled read, and its
    event read makes no events call.
  - **By a settled read**, for everything else: GitHub, GitLab (whose dates are finer than a
    second, so an equal date there comes from a field that moves no date), and on Redmine a field
    with no journal, an equal journal id and a row with no journal id. Such an answer
    is applied only from a settled read: a read sent at least 60 s after the answer time of the
    read that wrote the baseline row (E1). The answer time is the gateway's clock when that read's
    last call answered: its last page, after any `Retry-After` wait. It is a wall clock, so it
    survives a restart, and it never goes back: the store keeps the newest answer time it wrote,
    and an answer time below it is written as it. A clock stepped back by X would otherwise make
    a settled read early by X, which matters for E3's settled 404. An earlier answer is dropped,
    emits nothing, and makes one read due 60 s after that answer time. While a replica lags by
    less than 60 s, the bound E5's overlap already assumes, a read sent 60 s after another read's
    last answer answers a forge state at least as new as any call of that read showed, so the
    settled read is never older than the baseline (scenarios `R14A`, `R14B`, `R14E`, `R14F`). A
    replica that lags longer can answer older; every change this orders is emitted as
    `field.changed` (signal-only, below), so that costs a false "changed" signal, never an older
    value in an event.

  An equal-date answer that differs in nothing is applied at once.
- **Composite answers.** An event read made of several calls, every page of a paged call counted
  as a call, can get each call from its own replica (the multi-call table above the invariants).
  The calls of one read are served one after another, and each answers the forge as it is when
  it is served, so a later call can show a change made after the read was sent; this is why the
  settled read counts from the read's last answer, not from its send.
  A marker orders only the fields of the call that returned it: the object call's `updated_date`
  and Redmine journal id order that call's fields, and a run's attempt and status order that run
  when one row names both. A date or record of one call never orders another call. A part of the
  answer that comes from other calls, or from several pages, is applied only when one of these
  holds:
  - The calls that gave the part agree on a marker each of them returns. Every page of a GitLab
    pipeline's jobs call names the pipeline's `status`. When all pages name one status, the
    attempt is counted over all of them, each job id once, since a job retried in place pushes
    the rows down and one job can show on two pages. When they do not, the pipeline is an older run as
    above: it is left out of the compare, keeps its baseline status and emits nothing, and the
    read is a stale answer when no run is left (scenarios `R13A`, `R13B`). This holds on a first
    read too.
  - The calls share no such marker, and the read is a settled read, as above, whatever its date
    says. This orders a merge request's approvals (`/approvals`, `/reviews`), an issue's links,
    and E3's 404 of an object with a baseline row. An earlier answer whose part differs from the
    baseline is dropped with all its fields, emits nothing, and makes the settled read due. The
    pages of `/reviews` can come from different replicas and so combine into a set the forge
    never held (a dismissal on page 1, a newer approval missing from page 2); under a settled read
    each review is no older than the baseline, so no review goes back, consumers act per review
    id, and the merger reads approvals live. A
    first read, with no baseline row, is applied at once, since consumers hold nothing older.

  A call that gives only fields the path does not compare (an event's `actor`, `versions`,
  `closing_issues`) orders nothing and holds nothing back; the consumers that decide on those
  fields read them live ("Decisions still read live"). An approval or links change is late by
  about 60 s, and by up to 10 minutes when the second call of the read that should see it answers
  the baseline's value while the first call shows another change: that read is applied, finds a
  difference, so gets no late re-read, and E9's safety net reads it. A change read with such a
  change waits with it. The merger is not affected, because it reads approvals live
  (decision 3).
- **Signal-only fields** (the owner's decision of 2026-11-26, decision 18). A change carries its
  value in an event only when a forge marker orders it against the baseline: a newer
  `updated_date` of the call that returned the field, on a forge whose dates are finer than its
  changes; a newer Redmine journal id; a run's attempt, and its status within the attempt; or a
  first read, since consumers hold nothing older. Every other change is ordered by the settled
  read alone, and is signal-only: the path emits `field.changed` ("Events"), which names the
  object and the fields and carries no old or new value. Per field:

  | Field | GitLab | GitHub | Redmine |
  |---|---|---|---|
  | labels, state, title, description | value: every change moves `updated_at`, finer than a second ("Checks for #436", item 43) | signal-only: dates are to the second, so two changes in one second share a date | value: each change writes a journal, whose id orders it (item 44) |
  | `head_sha`, `is_draft`, `base_ref` | value when `updated_at` moved, else signal-only by the rule below (item 43) | signal-only, as above | none |
  | comment body | value: the note's `updated_at` | signal-only, as above | signal-only: an edited journal note keeps its id |
  | `mergeable`, approvals, a review's state, links | signal-only: they move no date, or come from another call | signal-only | none (links `NotSupported`) |
  | branch head, branch protection | signal-only: no order at all (above) | signal-only | none |
  | a run's status | value, by attempt and status; a second finished status within one attempt is signal-only (above) | value, as GitLab | none |

  Whatever the table says, a change that E4 applies from a settled read because no marker
  ordered it (an equal-date answer with no newer journal id, a composite part, a branch, a run's
  second finished status) is emitted as `field.changed`. So no "value" entry above rests on a
  vendor fact for its order: if a GitLab field changes without moving `updated_at`, or a Redmine
  field without a journal, that change comes as `field.changed` (scenario `R15W`), and items 43
  and 44 only say how often.

  **The consumer's rule.** A consumer of `field.changed` takes the value of each named field with
  `forge.signalled_value(event)`: the value the read that emitted the event applied, which E4
  writes into the event's row in the same transaction (the full text for a title, description or
  body, whose baseline is a hash, E1). The value is not in the event's payload and is not
  translated to CDEvents. The consumer never takes it from a live or cached read, because a live
  read can be answered by a replica one change behind the event read inside the 60 s bound (or
  by GitHub's `mergeable: null`), and the cache keeps an equal-date row ("Read modes"): the
  consumer would hold the old value while the baseline holds the new one, and no later read
  signals again, since every later read finds the baseline equal to the forge (scenarios
  `R15X1`, `R15X2`). So a consumer gets the values the baseline went through, in order, as from
  an event that carried them. Read-before-write stays live (decision 3, "Decisions still read
  live"): a write that a `field.changed` started reads the field live first, and when that answer
  differs from `signalled_value` and was sent less than 60 s after the event read's answer time
  (E1), it reads once more at that time, a settled read, and decides on that answer. The store
  keeps the last value it applied of each field, for display and for reads that are not
  read-before-write, with no freshness promise and no "confirmed" mark, since two equal answers
  can come from the same lagging replica.

  What holds. Within the 60 s bound, each value a consumer gets, from an event or from
  `signalled_value`, is no older than the one before it. For every replica lag: no event carries
  an older value. Past the bound it does not hold that a consumer's values only move forward:
  reads of an object that changed within the lag can alternate between an older and the newest
  answer, each emits a `field.changed`, and a consumer that reads `signalled_value` for each sees
  A, B, A, B before it settles on the forge's value. A consumer that only displays or compares
  pays one look at the store per false signal. A consumer that acts on the value must be
  idempotent to such a sequence, so that acting on A again, then B again, ends where acting once
  on B would. That is a requirement on #436, not something today's code shows (item 59 of "Checks
  for #436"). The consumers that act are the closed-item marks, the `dependency-unblocked` wake and
  the human-answer wakes, which may fire again for a change they already handled.
  `_mark_closed_items` (`B/ee_reconcile.py:137-176`) drops the closed mark of an item whose issue
  looks open again, and "a mark frees a crew's slot", so on A, B, A, B the crew's slot is taken
  back and freed again between the two ends. Whether that effect is acceptable is the owner's call.
  A change that lagging answers hide is late
  until E9's safety net or its daily reconciliation reads it (scenarios `R10H`, `R10I`, `R10J`,
  `R15A` to `R15C`, `R15R`, `R15T`, `R15U`, `R15W`, `R15Y`).

So the event path never applies a read sent earlier after one sent later, and never applies an
answer it can tell is older, whether by date, attempt, Redmine journal id or the 60 s bound, and past that bound it emits no
value it cannot order. It can
still emit a value that returns to an earlier one, for
example `mergeable` from `conflict` back to `ok` after a rebase, but only when the forge's own
answer changed back.

**E5. Who writes a poll mark, and to what.** Each polled list of each binding has a poll mark. Only
that list's own poll writes it, once, at the end of a complete poll: every page read without
error, and the due rows it found written in the same transaction. An event-path poll pages with
no page cap, in the background with the 429 rule, as the seed does; a poll that stopped before
its last page, for an error or for any cap, is not complete, so the mark stays and no due rows are
written. The value is the forge's time when the first page was sent: the `Date` header of the
first page's response minus the time that call took on the gateway's monotonic clock, from its
send to its answer (after a `Retry-After` wait, the send of the call that was answered). The
forge stamps `Date` when it answers, after it read the page, so a change made while the page was
served is not on it and is dated before `Date`; counted from the send, the mark is at or before
that change and the 60 s overlap is left whole for a lagging replica (scenario `R14H`). The next poll lists what changed since the mark minus 60 s. A listed row makes an
event read due when its object has no baseline row, is marked gone (E3), or the row's
`updated_date` is newer than the baseline's. A row whose `updated_date` is the same as the
baseline's makes a read due only when that date is inside this poll's window, at or after the
mark minus 60 s. Every other row is skipped. An equal date is read because GitHub and Redmine give
dates to the second, so a second change within the same second as the change the baseline holds
carries the same date. An equal-date row older than the window can be skipped: a second change at
time T happened before the first complete poll that started after T, that poll's window starts at
or before the previous poll's start, which was at or before T, and so that poll made the read due.
The window matters most on GitLab's comments list, whose rows are every note of each listed
parent: an unchanged old note always carries its baseline's date, and without the window each
poll that lists its parent would read it again. So an equal date costs at most one extra read per
object changed inside the window, and an unchanged old note of a changed parent costs none. On
GitLab the comments list is the issues and merge requests changed since the mark, and those
parents are never skipped by their own baselines: every listed
parent's notes are read whole, and each note row is compared with that note's baseline. GitLab
system notes (`system: true`: "approved this merge request", "added 1 commit", "mentioned in")
are left out of the compare and emit no `comment.created` or `comment.edited`, as today's readers
leave them out: the mention wake reads `list_thread_comments` (`B/crew_mention_scan.py:161`),
which drops them (`_human_notes`, `B/gitlab_client_crew_reads.py:82-86`), and the
`post-merge-comment` wake counts `user_notes_count` (`B/gitlab_client.py:812`), which counts user
notes only. Approvals come from the approvals read of the merge request, not from system notes. A
caller's read, an event read and another list's poll never write a mark. The gateway's own clock
is not used, except in the fallback below.

Why nothing is skipped: every change made after the poll started has a time at or after the new
mark, so the next poll lists it, whatever call it was in. Every change made before the poll started
and after the old mark minus 60 s was in the list when the poll started, and the poll reads it,
because every list is paged by key: each next call is defined by its filter and by the last row
read. Offset pages are left in two places. The GitHub pull request list keeps them because no
user action shrinks it (item 52 of "Checks for #436"). The rows of one second on GitHub keep them
although a row can leave them between two pages: an issue is deleted or transferred, or it is
updated again and moves to a later second. Every row after it then moves up by one, so a pass can
end with rows of that second unread. That is why the second is read again until two passes in a
row return the same ids: a shift removes a row that the pass before listed, so two equal passes
cannot have skipped a row, and a row joins a second only during that second, when its date is at
or after the new mark, so the next poll lists it (`TieBlock.tla` of the
[model](forge-interface-model/README.md); the earlier rule, "until a pass returns no new id",
skips a row there with one deletion). Elsewhere, a row deleted, transferred, made confidential or otherwise leaving the
filter set while the poll pages moves no other row, and a row that joins it (an old object updated
during the poll) is either read or has a date at or after the new mark. Repeats are dropped by id,
and a row read twice makes no second due read, since the object already has one. The seed (E6) and
E9's daily reconciliation page the same way:

| System and list | Filter | Order and key |
|---|---|---|
| GitLab issues, merge requests | `updated_after`, `scope=all`, every state | `order_by=created_at&sort=desc`; each next call adds `created_before=` the `created_at` of the last row read, and a call that returns only rows already read ends the poll (rows with one `created_at` past a page: item 58 of "Checks for #436") |
| GitLab comments | issues and merge requests by `updated_after`, keyed as above; then each listed one's notes | each parent's notes are read whole and their distinct ids are compared with the `X-Total` of that parent's first notes call: fewer is an incomplete poll; with no `X-Total`, the notes are read again until two passes give the same ids. A note created while the notes are paged can balance a deleted one, but it moves its parent's `updated_at` (open point 19), so the next poll lists the parent and reads its notes whole again |
| GitHub issues | `since`, `state=all` | `sort=updated&direction=asc`; each next call moves `since` to the `updated_at` of the last row read (`since` is inclusive), rows with `pull_request` are left to the next list. Rows that share one second: when a call returns no row not already read and its last row has the same `updated_at` as `since`, the rows of that second are paged by offset, and read again until two passes in a row return the same ids; only then does `since` move past that second |
| GitHub pull requests | `state=all` (the endpoint has no `since`, and its default is `state=open`, by GitHub's documentation, not checked in our code) | `sort=updated&direction=desc`, read until a row older than the mark minus 60 s: a row updated during the poll moves to the top, which only pushes rows down, and no user action removes a pull request from `state=all` (item 52 of "Checks for #436"). If that check fails, the list is read through the search API (`is:pr updated:>=` the mark minus 60 s, `sort=updated&order=asc`), keyed as GitHub issues are |
| GitHub comments | `since` on `issues/comments` and `pulls/comments` | as GitHub issues: `sort=updated&direction=asc`, `since` moved per call, with the same rule for one second |
| Redmine issues | `updated_on=>=…`, `status_id=*` | `sort=id:desc`; each next call adds `id=<` the last id read (`created_on=<=` where the version has no id filter) |

The GitHub order is today's readers' order (`B/github_client_repo_reads.py:218-247`,
`B/gitlab_client_crew_reads.py:100-133`, ref 27), with the cursor moved per call as they do; only
their offset pages are dropped. Where the first page states a total (GitLab `X-Total`, Redmine
`total_count`) and the poll read fewer distinct rows than that total, the poll is not complete and
the mark stays. The model has these keys (`KeyNext` and `ReadPage` of the [model](forge-interface-model/README.md)):
with a row deleted while the issues list pages, the earlier offset paging loses a change on GitHub
and on GitLab, the latter with an old row joining the filter set so that the total still matches
(scenarios `R16A`, `R16B`, which fail on the rules before review r16), and the keys pass both. The
setup page names a list that is meant to poll (its fuse is on, or the safety net of E9 runs) and
whose last complete poll is more than 30 minutes old, so a list that keeps failing is seen. That
is three of the safety net's intervals.

Vendor behaviour not confirmed in our code: that the `Date` header is the forge's clock when the
host is reached through the sign-in proxy `via`, which may answer with its own. Fallback: for a
host reached through `via`, and for any response with no parseable `Date`, the mark is the
gateway's clock at the start of the poll minus 10 minutes, and it never moves backwards. The wider
window costs list rows, and an extra read only for a row whose date equals its baseline's (the
date skip above). `arbiter check` and the setup check report the difference between the `Date`
header and the gateway's clock, so the stand can show whether `via` passes the forge's header; the
fallback stays until it does.

The 60 s overlap also covers a list answered by a lagging replica, but only while that replica
lags by less than 60 s. A list that lags more can leave out a row changed just before the mark,
and E9's safety net polls from the same mark and does not catch it; E9's daily reconciliation
does, for a lag under its one-hour overlap at the reconciliation itself (E9). The lag of list
answers was not measured ("Checks for #436", item 24).

**E6. Seeding and first sight.** A polled list that has no poll mark seeds, once per binding, even
while its fuse is off. The seeding poll lists every object of the list in every state with no
filter and no page cap (it runs in the background, with the 429 rule). It takes no compared field
from a list row (E2). For each listed object it makes a fill read due: the object's own event read,
which writes the whole baseline row and emits nothing. The seed is done when every fill read has
been applied, and it then sets the mark from its own start (E5). Other event reads for that list's
objects wait until the seed is done. The cost is the paged list plus one single read per object,
once, in the background: a repository with 5000 issues costs 50 list calls and 5000 reads. The CI
per-head list of E9 seeds the same way: for every head of E9 present at the seed (the head of each
open merge request, of the default branch and of each E7 target branch) it makes a fill read of
that commit's checks due, which writes the checks' baseline and emits nothing, so a newly connected
binding does not ring for pipelines that finished before it. After seeding, an object with no
baseline row is new, whatever its `created_date`: its event read emits `issue.opened` or
`mr.opened`, and the first read of a commit's checks emits the event of every run that already
finished; for checks, that holds only for a head that appeared after the seed (a new push or a new
merge request). Comments are not seeded, because GitLab has no project-wide notes list and GitHub's
would read every comment ever written. The comments list seeds its mark only, at time S0. Under the
`Date` fallback of E5, S0 is the gateway's clock minus 10 minutes, so a comment created in the 10
minutes before the binding was connected emits `comment.created` at first sight and can fire a
mention wake. A comment with no baseline row then emits `comment.created` when its `created_date`
is at or after S0, else `comment.edited` when its `updated_date` is at or after S0; otherwise its
row is written with no event, since it has not changed since S0. A branch's first read writes its
baseline and emits no event.

A change made while the seed runs, before its object's fill read, is not lost: a fill read whose
answer's `updated_date` is at or after the seed's start (the mark the seed will set, E5, minus the
60 s overlap) emits `field.changed` naming every compared field it read, with no value, and
consumers take the values with `signalled_value` (E4) (scenario `R15Z`). For a commit's checks
the same holds per run: a fill read emits the event of each run whose finish time is at or after
the seed's start. Consumers switch from today's readers to the event log at the seed's start, so a
change before it was seen by today's readers. The cost is a false signal for each object changed
in the minute before the seed. A restart does not restart the seed: each due fill read keeps its
fill flag in the due table, the seed's start is stored with it, and "the seed is done" is
written to the store in the transaction of the last fill read's apply. So after a restart the
remaining fill reads stay fill reads, and an object not filled yet never reads as new.

**E7. Where `mergeable` changes come from.** A merge request usually becomes conflicted because its
target branch moved, and then it gets no webhook of its own. Whether GitLab moves `updated_at`
when `detailed_merge_status` changes is not confirmed, so the design does not rely on it. Instead
every branch that is the target of an open merge request is a branch event object. It is read on
a push signal for it, on every `mr.merged` into it, and on every poll of the merge requests list,
one call per distinct target branch. When its head changes, the path emits `branch.pushed` and
makes an event read due for every open merge request that targets it, with `source: branch`. An
event read that returns `checking` (GitLab `checking` or `unchecked`, GitHub `mergeable: null`,
which GitHub computes on request, by its documentation, not checked here) makes a recheck due 10
s later, up to 12 times; then the next trigger or the safety net (E9) reads it. So the
`merge-conflict` wake is driven by `field.changed` naming `mergeable` (a signal-only field, E4),
including the first known value of E4, and takes the value with `signalled_value`. The forge also recomputes mergeability in the background after the
target moves: GitLab marks the merge requests unchecked in a background job, and GitHub
recomputes `mergeable` (vendor behaviour, not checked here). So E7's read of a merge request can
still get the old value, with no `checking` yet, and the later change sends no webhook and may
move no `updated_at`. Each safety-net poll of the merge requests list (E9) therefore also makes
the event read of every open merge request due, so such a change is emitted within 10 minutes.

**E8. What a duplicate is, and why consumers tolerate it.** By E3 and E4 the event path emits a
change once: the events, the new baseline and the removed due row commit together, and the reads
of one object are applied in send order. A consumer can still see one event twice, when it acted
and stopped before it committed its cursor. The repeat is the same event at the same position.
Consumers tolerate it as follows. The merger keeps its state on the forge: its markers, the
adoption and merged tags, the red issue and the backlog decisions (C9 open point 12). The crew
wakes and bells keep their detector state files ("The store and the event log"), so a repeat
finds its mark already set. A consumer that replaces its state file with a cursor keeps the
position of the last event it acted on, written together with what it did, and skips an event at
or below that position. It never skips by `object` and `version`, because one read emits one event
per difference, all with the same `object` and `version`. Not an event: a state the forge passed
through between two event reads, such as a label added and removed within one read interval.

**E9. What is polled besides the fuses.** Two polls run whatever the fuses say:

- **CI per head** covers the head of every open merge request, the head of the default branch and
  the head of every target branch of E7. A head with no run yet counts as a head whose run has not
  finished.
- **A safety net** (the owner's decision of 2026-11-26, decision 17): every polled
  list of each binding, with E7's target branches and E9's CI heads, polls from its mark every 10
  minutes, even while its fuse has polling off. It is each list's own poll of E5, so it costs list
  rows and one event read per changed object. A safety-net poll of the merge requests list also
  makes the event read of every open merge request due (E7), one read per open merge request every
  10 minutes. It catches these cases within 10 minutes: a delivery the forge lost while other
  deliveries of its kind keep coming; a change made after the last complete poll started and
  before the first webhook that turned the fuse off; an event read answered by a lagging replica
  whose `updated_date` is newer than the baseline but older than the forge; a stale answer whose
  one retry 10 s later is stale too (E4); an approval or links change that the second call of its
  read did not show yet (E4); and a merge request
  field the forge changes with no webhook and no `updated_at` move, such as a mergeability
  recomputed in the background (E7), or an approval if approving does not move GitLab's
  `updated_at` (open point 19). It also keeps every mark less than 10 minutes old, so a fuse that
  turns on after a long webhook period does not start from a months-old mark. Branch protection,
  which no webhook covers, is polled at the same 10 minutes.
- **A daily reconciliation** (this design's choice, in support of decision 18): once a day each polled list is polled as in E5, but
  from its own reconciliation mark minus 1 hour instead of from its poll mark, and it does not
  move the poll mark. The reconciliation mark is written at the end of a complete
  reconciliation, by E5's rule: the first page's `Date` minus that call's duration, or under
  E5's `via` fallback the gateway's clock at the start minus 10 minutes; it never moves
  backwards, and a first reconciliation starts 25 hours back. The hour of overlap is for a list
  answered by a lagging replica: a row the last reconciliation left out because it changed in
  the hour before it is listed again by the next one. A listed row whose `updated_date` is at or
  after its baseline's makes the event read due. It catches a row a list answered by a replica
  lagging past E5's 60 s overlap left out, and a change that lagging answers hid, for any lag
  under an hour at the reconciliation and any lag at the poll (scenario `R15T`). It costs one
  list per day reaching back about 25 hours, and one read per object changed then.

**How the event path is checked.** Four review rounds found interleaving flaws in earlier versions
of these rules, so E1 to E9 were checked with a model of the event path rather than by reading.
The model is in TLA+, in [the model folder](forge-interface-model/README.md), and it is the primary
model: `EventPath.tla`, checked with TLC, and `LagPath.tla`, checked with Apalache for a replica lag
of any size. It was ported from an explicit-state Python model, which it replaces: on all 90
scenarios TLC gives that model's verdict and, on every scenario that passes, the same number of
states, and each of its 39 broken variants is caught. The model has the forge objects with their
versions and field shapes, the
baseline, the cache, the due table, paged polls, the seed, webhook signals that can be lost,
repeated or late, fuse flips, a gateway restart and a consumer that crashes before its cursor
commit. Changes can share one `updated_date`, as two changes within one second do on GitHub and
Redmine, and a replica can lag on two answers in a row. Each call of a read made of several calls,
and each page of a GitLab pipeline's jobs call, can be answered by its own replica (the multi-call
table above the invariants). The model has 92 scenarios of at most 4 objects and 4 forge changes:
a pass set of 90, and 2 kept out of it, named below. Over them it checks six invariants: no
event older than what consumers hold or than the forge's value at the version its answer claims,
no spurious event, no change written to the baseline without an event, nothing due forever and
the consumers' view equal to the forge's once the forge is quiet,
every event acted on exactly once after a replay, and no cache row older than a write's drop.
Consumers start out knowing what a single read returns at the seed, checks included, as today's
detectors seed on first sight. The safety invariants are checked on every reachable state; the
liveness one is a temporal property that TLC checks on every behaviour that is weakly fair to the
fault-free steps (deliveries, sends, applies, polls), with every fault bounded. E1
to E9 pass all 90 of the pass set. Of the thirty-two rule changes made since the rules the model
first checked and before review r16, thirty were needed, because removing any one failed a
scenario (an ablation run on the Python model before it was retired), and review r16's key paging
is needed by `R16A` and `R16B`. Review r10 replaced review r5's
equal-date confirming read, which applied the read 10 s later whatever it answered and so emitted
an older state when the replica lagged on that read too (scenarios `R10A` to `R10D`), with two
rules of E4: the settled read, needed by `B1B-same-second-replica`; and the change-record order,
now on Redmine only. It was needed by `R12R-redmine-same-second-long-lag`, where the replica lags
past 60 s, until review r15 made every change that only the settled read orders a `field.changed`:
since then removing it fails nothing, and it keeps a Redmine change applied at once with its value
instead of about 60 s later as `field.changed`. The model takes the 60 s
bound as given: a settled read is never answered older than the baseline, except in scenarios
marked as lagging past it. Review r11 added a merge request read whose approvals call is answered
by a replica behind the first call (`R11A` to `R11C`), which an approvals rule fixed. It
also added a manual job played on a finished pipeline (`R11D`, `R11E`); E4's per-run order is
needed by `R11E`, where the played job still runs when the forge goes quiet. Review r12 found that
GitHub's issue events, a call apart from the object call, ordered an older object (`R12A`, and
`R12C` for a pull request), which limiting the record order to Redmine fixed. Its inventory of
multi-call reads added `R12B` to `R12I`, and E3's settled 404 for an object with a baseline row
fixed `R12I`; `R12B` checks only the earlier rules, since E4 makes no events call. Review r13
found that the pages of one GitLab jobs call can name different pipeline statuses (`R13A`,
`R13B`), and added both calls of a merge request read lagging at once (`R13C`, `R13D`). It
replaced the four per-read rules (approvals, record order, settled 404, jobs pages) with E4's one
rule for composite answers. Removing it fails `R11B`, and its parts are needed by `R11B`, `R12A`,
`R15P` and `R13A`, one each: a broken variant of each part is caught. (`R12I` needed the settled
404 until review r15's lift of a target branch's gone mark, with which an early 404 there only
delays the branch to the next poll; `R15P`, the checks of a new head, which no list lifts, still
needs it.) Review r14 found that the
settled read counted from the baseline read's send, while that read's later calls, its last page
and even a single call answer after the send: a change in between put a newer state in the
baseline than a settled read sent 60 s later could see (`R14A`, `R14B`, `R14E`, `R14F`). Counting
from the last answer (E1, E4) fixes all four, and the links call is now modelled as its own
field (`R14C` to `R14E`). An audit of the other timers found the same mistake in E5's poll mark,
the first page's `Date`, which the forge stamps after it read the page (`R14H`); the mark now
counts from the send. Decision 18 then made every field the settled read orders signal-only (E4),
which the long-lag scenarios below need. Review r15 found that this was not yet the whole kind:
a consumer that read a signalled field live could keep the old value for good (`R15X1`,
`R15X2`), so consumers take `signalled_value`; GitHub's title, description and head fields and a
GitLab change with an unchanged `updated_at` still carried values past the bound (`R15Y`,
`R15W`), so every change only the settled read orders is signal-only; a change made while the
seed ran entered the baseline with no event (`R15Z`), so a fill read dated after the seed's start
signals. Applying it found two more fields with no order inside the bound: a branch head
(`R15V`, `R15U` past the bound) and a run's second finished status within one attempt (`R15S`,
`R15R`), which now wait for the settled read; and, with the branch's settled read, that a
settled 404 from a replica past 60 s marked a new target branch gone for good (`R15D`, `R15Q`),
so E7's read of an open merge request's target lifts the mark. The other one not needed,
review r9's rule that
a delivery counts for a fuse only when its read emits an event ("Which deliveries count for a
fuse"), replaces review r8's body-hash rule and is needed only without E9's safety net: with the
net, removing it fails nothing (scenarios `R8-replay-holds-fuse`, `R9A-replay-stream-gitlab` and
`R9B-replay-stream-github` are then late, not lost); without the net, removing it fails all three,
and review r8's body-hash rule in its place still fails R9A and R9B, whose replays are never
dropped as repeats. Thirty-nine deliberately broken variants of the rules are each caught. Review r16 found that offset paging lost a change when a row left the filter set while a poll paged (`R16A` on GitHub, `R16B` on GitLab); E5's keys fix both, and the scenarios fail on the rules before ("Why nothing is skipped"). The final review found that E5's GitHub rule for the rows of one second, "read again until a pass returns no new id", skips a row when one is deleted while that second pages by offset; `TieBlock.tla` checks that rule on its own (`MC_pre_fixed_final_tie_*` fail), and the rule "until two passes in a row return the same ids" passes there with up to 3 rows removed from a second of 5 (`MC_tie_*`). The model has E3's 404 rule: the parent read, the project read
for a comment whose parent is gone, GitHub's 410 and 301, no row for an object never seen, and the
lift by a complete poll; a checks answer carries its attempt (E4), and a commit can have two
pipelines, one of them deleted (E4). The forge can recompute mergeability in the background with no
signal (E7). The model's clock moves only with a forge change or an explicit tick, its polls list
from the mark itself, so the 60 s overlap is implicit, and its safety net polls at every step, not
every 10 minutes; so "pass" checks the order of steps, not their timing. Every list in the model
lists objects in every state, which is what the `state=all` filter of E5 gives. The model does
not cover:

- two reads of one object at once (E3 forbids it); the seed is atomic, with one change between
  its start and the fill read in `R15Z`;
- the GitHub pull request list order and its state filter, and the paging of one parent's notes
  (E5's `X-Total` rule; the model reads a parent's notes in one step);
- in `EventPath.tla`, the offset pages of GitHub rows that share one second: its `KeyNext` reads
  the rows of a tie not yet read. `TieBlock.tla` checks E5's rule for one second on its own, with
  one row per page, up to 5 rows and up to 3 of them removed, apart from the rest of the path;
- failed reads other than 404, 410 and 301 (5xx, timeouts) and their retry after 30 s, and the
  301 of a renamed repository, which E3 makes such a failed read;
- how a delivery's read decides whether it counts for the fuse: the model lets the fuse of a kind
  whose real deliveries stopped turn polling on while replays never count; a sender who names
  objects that really changed ("What a sender can do") was checked by reading only, as the lost
  delivery it amounts to (scenario X1);
- a 404 caused by lost access, where the parent read fails too, which was checked by reading only;
- how the attempt is derived from a forge's answer (E4), which is a vendor fact for the stand;
- a list answered by a lagging replica (E5's overlap), and so a poll's or the seed's pages, and
  E9's daily reconciliation, which only `R15T` has, as every complete poll also reading each row
  at or after its baseline's date;
- writes: the read-before-write's second, settled read after a `field.changed` (E4);
- several bindings, and timer durations;
- the calls that give only fields the path does not compare: the actor calls (label actors and
  the actor of a close), `/versions` and the closing lists;
- the pages of GitHub's `/reviews` as separate replicas: the model has one approvals value per
  merge request, so `/reviews` is one call (its last page answering late is `R14B`);
- a GitLab pipeline whose jobs pages agree on its status but that a replica answers with a job
  shown twice or not at all across pages, which item 33 measures;
- E7's branch read "on every `mr.merged` into it";
- the 60 s timing of the settled read itself: the model lets a settled read lag down to the
  newest version any call of the baseline read answered and no lower, which is what counting from
  the last answer gives (`R14A` to `R14F`).

Fourteen scenarios have a replica lagging past 60 s on a change ordered by the settled read:
`R10H-same-second-long-lag`, `R10I-comment-long-lag`, `R10J-mergeable-long-lag`, `R15A` to
`R15C` (GitLab approvals, links, GitHub pull request labels), `R15Y` (a GitHub field that kept
its value), `R15W` (a GitLab equal-date change), `R15U` (a branch head), `R15R` (a run's second
finished status), `R15Q` (a target branch pushed after a settled 404) and `R15T` (the clock moves past the change, so only the daily reconciliation
reads it again). They fail on the rules before decision 18 and review r15 and pass with
signal-only changes, where the model checks past the bound only that no event carries an older
value and that the consumers' values equal the forge's once it is quiet; within the bound it
checks every value consumers get, from an event or from `signalled_value`, as before. The model's
consumer takes the value the emitting read applied, which is `signalled_value`. `R15D` replays `R12I` past the bound and
passes on both. One scenario, a GitLab approval that does not move `updated_at`, is kept out of
the pass set until a stand settles it (open point 19); it passes with the safety net, which reads
every open merge request (E9), and fails without it. `R14G`, a GitLab jobs call answered by a
replica with no job of the pipeline yet, is kept out until item 37 of "Checks for #436" settles it.

For a replica lag of any size, Apalache finds no event older than one already emitted when the
order comes from the date, from a change record in the same response (Redmine journals), or when
the change is signal-only. An order by the settled read alone holds only for a lag under 60 s: it
finds an older event at a lag of 120 s, which is why such changes are signal-only past the bound,
and, with the 60 s counted from the baseline read's send, at a lag of 0.1 s (review r14). A field
whose changes move no date (a branch head, a run's second finished status) behaves the same: safe
with the settled read under 60 s and signal-only past it, and applying a difference at once fails
inside the bound (review r15). This is a bounded check (14 steps, 4 changes), not a proof. The
code is held to the model as "Code conforms to the model" says.

### Change sources: webhooks, polling, the fuse

Webhooks are the main source and are on by default; polling is the fallback; a fuse turns
polling on after one minute without webhooks (decision 8, the owner's). The rest of this
section is this design's choice of how to do that safely.

```mermaid
stateDiagram-v2
  [*] --> Polling: start (no webhook of this kind seen yet)
  Polling --> Webhooks: a counted delivery of this kind (its read emits an event)
  Webhooks --> Polling: no counted delivery of this kind for 60 s
  Polling --> Polling: each poll of the list from its poll mark
  note right of Polling
    one fuse per binding, system and webhook kind.
    each poll of a list:
    changed-since its poll mark minus 60 s,
    an event read due per row newer than its baseline,
    then the mark := forge time at this poll's start (E5)
  end note
```

- **One fuse per binding, system and webhook kind.** Webhooks are registered per kind, so a
  binding can get some kinds and not others (a hook registered with too few kinds, or one kind
  failing). A single fuse per binding would then switch polling off for kinds that never arrive.
  So each kind has its own fuse, and each polled list polls while any kind that feeds it has its
  fuse on:

  | Polled list | GitLab webhook kinds | GitHub webhook events |
  |---|---|---|
  | Issues and their labels | Issue Hook, Confidential Issue Hook | `issues` |
  | Merge requests, heads, approvals | Merge Request Hook, Push Hook | `pull_request`, `push`, `pull_request_review` |
  | Comments | Note Hook, Confidential Note Hook | `issue_comment`, `pull_request_review_comment` |
  | CI per head (E9) | Pipeline Hook, Job Hook | `check_run`, `check_suite`, `workflow_run`, `status` |

  The kind names are from the vendors' documentation and were not checked against our code or a
  live forge. GitLab sends changes of confidential issues and of their notes as their own kinds
  (`confidential_issues_events`, `confidential_note_events` on the hook), so a hook with Issue Hook
  but without Confidential Issue Hook would leave confidential issues with no signal; both are in
  the table so their fuses keep the list polling until they arrive. The kind of a delivery comes
  only from signed or proven data, never from a header alone: on GitHub from the signed body
  (the payload's shape: `issue` with no `comment` is `issues`, `comment` with `issue` is
  `issue_comment`, `check_run`, `workflow_run` and so on), and a delivery whose `X-GitHub-Event`
  header disagrees with that shape is refused; on GitLab from the body's `object_kind` and
  `event_type`, read once `X-Gitlab-Token` has
  been verified: `object_kind` is `issue` or `note` for public and confidential deliveries alike,
  and `event_type` names the confidential ones (`confidential_issue`, `confidential_note`); a Job
  Hook's `object_kind` is `build` (GitLab's documentation, not checked here; "Checks for #436",
  item 20). v1 uses no Redmine webhook, so every Redmine list stays on polling: Redmine's core
  gets webhooks only in 7.0.0 ([feature #29664](https://www.redmine.org/issues/29664), resolved),
  older cores have none, and plugins were not looked at (this design's choice).
- **The setup check reads which kinds are registered.** EE's setup (setup stays in EE,
  decision 5) reads the registered hook (GitLab `GET /projects/:id/hooks`, its `*_events` flags;
  GitHub `GET /repos/:owner/:repo/hooks`, its `events`) and the setup page names every kind of the
  table that is missing, the GitLab confidential kinds (`confidential_issues_events`,
  `confidential_note_events`) included. It also names a hook the forge has disabled after failed deliveries
  (GitLab disables a hook that keeps failing, first for a while and then for good, by its
  documentation, not checked here), because every fuse of that hook would then poll with no
  visible reason. A missing kind is safe without the check, because its fuse never sees a
  webhook and its list keeps polling; the check tells the owner why that list is not faster. Reading
  hooks needs a Maintainer (GitLab) or admin (GitHub) token; without one the page says the kinds
  could not be read.
- **A webhook is a signal, never data.** The receiver takes from the payload only which event
  object it names (an issue or merge request number, a comment id, a sha, a branch) and makes an
  event read of it due (E2, E3). Nothing from the payload is stored or emitted. So a forged or
  replayed delivery cannot put a false label state on a page or wake a crew with a
  `label.removed` that did not happen; what it can do is stated once, in "What a sender can do" of
  "Security considerations". It also keeps payload-versus-API field differences out of the store.
- **Signals are coalesced on the trailing edge** (this design's choice), by the per-object states
  of E3. A signal for an idle object makes a read due, which starts at once, or when 5 s have
  passed since the last start. A signal while a read is due adds nothing, because that read has not
  been sent and will see the change. A signal while a read is running never joins it, since that
  read may already have its answer: it makes one more read due. Any number of signals during one
  running read make exactly one more read, so every signal is followed by an event read sent after
  it arrived. Example: a crew pushes (signal, read starts), and two seconds later a person removes
  the needs-human label (signal, one more read due); the second read, five seconds after the first,
  sees the label change and `label.removed` is emitted.
- **One late re-read after a signal** (this design's choice). The forge's API can trail its own
  webhook (GitHub computes `mergeable` after the push, by its documentation, not checked here). A
  signal whose event read found no difference makes one more read due 10 s later, once; that read
  makes no further one. So a lagging API costs one extra read per such signal. A lagging answer
  that found a difference, but not the newest one, gets no late re-read; E9's safety net reads
  the object again within 10 minutes.
- **The triager's own write still becomes an event.** The write drops the cached issue (E1 keeps
  the baseline as it was), the forge's own Issue Hook or the next poll makes an event read due, and
  one event is emitted (E4): `label.added` on GitLab and Redmine, `field.changed` naming the labels
  on GitHub. `detect_human_answers` already skips a change made by the
  gateway's own login (`detect_human_answers`, `B/crew_runtime.py:894-912`, and
  `find_human_answer`, `:828-845`), so the gateway's own label events do not wake a
  crew for its own write.
- **Label events carry their actor.** An event read of an issue or merge request gives its labels
  but not who changed them. When the labels differ from the baseline, the event path also reads
  the label events of that object since the baseline's `updated_date` (GitLab
  `resource_label_events`, GitHub the issue timeline's `labeled` and `unlabeled`, Redmine the
  journal's change of the `Labels` field) and takes `actor` and `created_date` from the matching
  entry. When none matches, the event carries `actor: null` and is still emitted. A consumer reads
  a null actor as "unknown": it reads the object's timeline as it does today before it decides who
  acted, and never counts a null actor as a person. So `detect_human_answers` cannot take the
  gateway's own removal for a human answer.
- **The receiver.** It runs on its own listener on 127.0.0.1, separate from the dashboard's, and
  serves one path, `POST /hooks/<binding>/<system>`, and nothing else; in EE it is started by the
  EE app, in standalone mode by `arbiter serve`. So whatever the owner sets up to let a forge reach
  it can expose only the webhook path, never the dashboard. `<binding>` is the binding's id
  percent-encoded as one path segment (`/` becomes `%2F`); the receiver splits the raw path
  before it decodes it, so a proxy that decodes `%2F` sends a path that names no known binding
  and is refused. The receiver holds at most 32 connections at a time and answers 503 to more, so
  slow bodies cannot tie up the listener (this design's choice). In this order it:
  1. refuses a body over 1 MiB (by `Content-Length`, and by stopping the read at 1 MiB) with 413,
     and a request whose headers and body are not received within 10 s. A GitLab merge request
     description can be about 1 MB (by GitLab's documentation, not checked here), so a Merge
     Request Hook can exceed the cap and get 413. That delivery is lost, a lost delivery of "Known
     limits", caught by E9's safety net;
  2. checks the forge's proof over the raw body before it parses anything: GitHub's
     `X-Hub-Signature-256` HMAC-SHA256 with the webhook secret, GitLab's `X-Gitlab-Token` secret
     header, each compared in constant time against the current and, during a rotation, the
     previous secret. GitLab's token is a shared secret, not a signature over the body; whether
     the GitLab versions we support can sign webhooks is not confirmed (open point 2);
  3. drops a delivery it has seen, by its delivery id and by the SHA-256 of its raw body: GitHub's
     `X-GitHub-Delivery` id, and on GitLab its per-delivery id header where the supported
     versions send one. GitLab's documentation names `Idempotency-Key` and
     `X-Gitlab-Event-UUID` for recent versions; neither was checked here, and the design names
     the header once the stand shows which one arrives. The body hash is there because GitHub's
     `X-Hub-Signature-256` covers the body only: `X-GitHub-Delivery` and `X-GitHub-Event` are not
     signed, so a replayed body can carry a new delivery id ("What a sender can do"). Seen ids and
     body hashes are kept 24 h in the store. A repeat by either gets 200 and does nothing: it makes
     no read due and does not count for any fuse. This drop is load shedding only: it saves the
     reads a repeat would cost. What keeps a replay from holding a fuse off is the counting rule
     below, which does not depend on it;
  4. parses the payload for the object it names and for its kind (from the body, see the fuse
     table), and validates every identifier it takes from the body before it is used: the
     payload's numeric project or repository id (GitLab `project.id`, GitHub `repository.id`,
     which survive a rename or a transfer; never `path_with_namespace` or `full_name`) must equal
     the binding's, or the delivery gets 401 and
     nothing else happens; issue, merge request and comment numbers and ids must be integers, a
     sha must be 40 or 64 hex characters, and a branch or ref is percent-encoded as one path
     segment when the event read puts it into a URL, never placed raw. A body that fails a check
     gets 400 and makes no read due. GitLab's token proves only who holds it, and anyone who holds
     it can write a body, so without these checks a body could steer the reader token to another
     endpoint on the same host (item 51 of "Checks for #436"). It then hands the signal to the
     package, which writes the seen delivery id, the body hash
     and the due row (E3) in one transaction before the receiver answers 200. So a crash between the two cannot make the forge's redelivery look like a repeat.

  The receiver binds its port only once its process holds the store's lock ("Packaging and
  standalone mode"), so it never accepts a delivery it cannot record. A new process that waits for
  the lock leaves the port to the old process, which still serves it. Between the old process
  stopping and the new one taking the lock, a delivery is refused at the connection. A receiver
  whose store cannot be written answers 503 and records nothing. Whether GitLab and GitHub deliver
  a refused or 503 delivery again was not checked; one that is not delivered again is a lost
  delivery of "Known limits", caught by E9's safety net.

  A request that fails a check gets 401 (413 for size) and changes nothing; so does one for a
  binding or system the package does not know, since there is no secret to verify it with. 401
  is kept for a failed proof. A verified delivery of a kind the package does not use (a GitLab
  Tag Push, Wiki Page, Release or Emoji hook when the owner ticks every box, a GitHub `ping`,
  which carries `zen` and `hook` and names no object) gets 200 and is logged as ignored; it makes
  no read due and counts for no fuse. So the forge's delivery log stays readable, the setup page's
  first test of a hook does not show a failure, and an unused kind cannot count toward the forge
  disabling the hook ("Checks for #436", items 21 and 22).

  **Which deliveries count for a fuse.** A delivery that passed every check makes its event read
  due (E3), under the kind taken from the signed body or from `object_kind` (see the fuse table).
  It counts for that kind's fuse only when an event read it made (that read, or its late re-read)
  emits at least one event, that is, when the forge answers with a change the baseline did not
  hold. A delivery whose reads emit nothing does not count: a replayed or forged body, a delivery
  for a change a poll already read, one for a field the event path does not compare, and one
  whose read was dropped to wait for E4's settled read (an equal-date difference, an approval
  change), since the settled read is not that delivery's read. So the
  fuse of a kind whose real deliveries have stopped (a disabled hook, a kind not subscribed, a
  broken forward) turns polling on after 60 s however many replayed or forged deliveries that name
  unchanged objects arrive. The model's scenarios `R9A-replay-stream-gitlab` and `R9B-replay-stream-github` show the loss
  without this rule when the safety net is off (rejected alternative 6). A real delivery whose reads emit nothing
  leaves polling on, the safe direction; it costs that list's polls for as long as such deliveries
  are the only ones. This rule replaces review r8's, which counted a delivery whose body hash was
  new: a store of bodies older than 24 h, or a GitLab token holder minting new bodies, defeated it.
  The rule counts an emitted event rather than a source time close to the answer's `Date`,
  because it needs no `Date` header (which may not pass the sign-in proxy, E5), it also covers
  branch heads, approvals and mergeability, whose changes move no date, and it bounds the counted
  deliveries by the changes the gateway learns, as a date rule would. What a sender can still do
  is in "What a sender can do" of "Security considerations".
- **The webhook secret.** EE setup creates it: 32 random bytes from `secrets`, one per binding and
  system, kept in the gateway's vault and handed to the package by the credentials port
  (`webhook_secrets(binding, system)`). Setup shows it once, to paste into the forge's hook, or
  writes it into the hook itself when its token may. Rotation: setup creates a new secret; for
  24 h the receiver accepts the new and the previous one, while the forge's hook is updated; then
  the previous one is dropped.
- **Decisions still read live** (decision 8). A consumer that acts (merge, close, label) reads live
  before it acts, whatever the store says.
- **Polling is cheap, by poll mark.** Each poll asks "changed since" per polled list, with the
  filter and page order of E5, and makes event reads due only for rows newer than their baseline.
  One poll per binding covers every consumer, instead of each loop reading for itself (C9, "Who
  drives the polls").
- **CI is polled per head.** On GitHub a check run finishing does not move the pull
  request's `updated_at` (ref 11); the package assumes the same for GitLab pipelines. For each
  head of E9 whose run has not finished, the poll makes the event read of that commit's checks
  due (E2); a head whose runs all finished is read again every 300 s, the `SETTLED_RECHECK_SEC`
  of `ci_watch` (C9 §1, ref 14).
- **Catch-up after the fuse switches on.** The first poll after a fuse switches on is the list's
  ordinary poll from its mark (E5), so it reads every change since the list last polled. The poll
  pages with no cap (E5), so a long webhook period cannot leave more rows than a poll reads. With
  E9's safety net the mark is at most 10 minutes old, because the net keeps polling while webhooks
  flow, and a change made after the last complete poll started and before the webhook that turned
  the fuse off is caught by the same net. A consumer that was down reads from its own cursor in the
  event log, so the gap is not lost (C9 open point 6).
- **Cadence.** While polling, the package polls each binding every 60 s, the watcher's interval
  today (ref 15, `B/watch.py:78`), and keeps `KIROCREW_ISSUE_RADAR_POLL_SECS` (15 to 300 s) as the
  override (C9 §3).

### The store and the event log

The store is one SQLite file per host under the store path (EE: `<app data>/arbiter/store.sqlite3`;
standalone: `--store`), or none for a library host that runs without one (see "Read modes"). It
holds five separate parts, each in its own tables:

| Part | Holds | Written by | Read by |
|---|---|---|---|
| Cache | the objects of "Three roles and the links layer" and their lists, keyed by binding, role and natural key, each with `stored_at` and a generation; the links with their sources | any read in any mode, and the apply step of E4; dropped by writes | `cached` and `within(n)` reads, the open-list probe |
| Event baseline | per event object, the compared fields, source `updated_date` and send number, or a gone mark after a 404 whose parent read succeeded (E1, E3) | the apply step of E4 only; removed with the binding | the event path only |
| Due reads | per event object, its state and whether one more read is due (E3) | signals, polls, E7, E9 and the recheck rules; removed by the apply step or a 404 that marks the object gone | the event path |
| Poll marks | per binding and polled list, the forge's time at the start of its last complete poll (E5) | that list's own poll only | that list's poll |
| Event log | the events, with positions, and one cursor per consumer | the apply step appends; consumers commit cursors | consumers |

Why an event cannot be lost to a caller's read, a write's drop or another list's poll is E1 and
E5: none of them writes the baseline or a poll mark. The baseline costs one row per event object
the path has seen, with long texts kept as a hash, since an event takes the new text from the
event read. The event log is different: it holds the texts its events carry
(`comment.created.body`, `mr.opened.description`, `mr.merged.description`) in clear for its 30
days of retention (open point 12).

The event log sits behind a small interface (decision 9):

```python
class EventLog(Protocol):
    def append(self, event: Event) -> int: ...                       # returns the position
    def read(self, after: int, limit: int = 500,
             match: EventFilter | None = None) -> tuple[list[Event], int]: ...
        # the matching events, oldest first, and the last position scanned
    def position(self, consumer: str) -> int: ...                     # 0 for a new consumer
    def commit(self, consumer: str, position: int) -> None: ...
```

- One cursor per consumer, committed by the consumer after it acted (decision 9).
- `match` (optional) has three fields: a set of object ids, a set of event names (the kind), and a
  set of labels. An event matches when it passes every field that is not empty: its `object` is in
  the first set, its `name` is in the second, and it carries a label of the third. An empty field
  is ignored, and a filter with every field empty matches every event. An event carries a label
  when one of its own fields names it: `label` of `label.added` and `label.removed`, `labels` of
  `issue.opened`, and `thread_labels` of a GitLab `comment.created`. So a chat that watches a label
  on GitHub does not see a comment on an issue with that label; it watches the issue's object id
  for that. On GitHub labels are signal-only (E4), so a label filter there matches only
  `issue.opened`; a chat that follows label changes on GitHub matches `field.changed` naming
  `labels` and takes them with `signalled_value` (E4). `read` returns the matching events and the last position it scanned, so a consumer
  whose next 500 events match nothing still commits its cursor past them and does not scan the
  same span again. A consumer that watches a few merge requests, issues or labels reads only
  those.
- **Example consumer: a chat session** (owner, 2026-11-26; source #338). A conductor chat that today
  wakes on a 5-minute timer and polls pipelines and merge requests with `glab` instead reads the
  forge events of the merge requests, issues or labels it watches, through `match`. It is an
  `EventLog` consumer with its own cursor, so events that arrive while it sleeps or is busy reach
  its next turn. It keeps an hourly safety wake, the chat-side counterpart of E9's 10-minute
  safety net. A chat on another gateway than the factory runs its own `arbiter` there, with its
  own store and its own bindings, because a store is one file per host. Sharing a store or an
  event log between gateways is a non-goal; a shared log through the carrier is later (see
  "Non-goals"). Turning an event into a
  chat turn is the gateway's (Kiro Crew's) job and is out of scope for this design.
- Retention 30 days (decision 9). A consumer whose cursor is older than the oldest kept event gets
  one `log.gap` event and seeds itself as it does on first sight today.
- A new consumer starts at the newest position, as every detector seeds on first sight today, so a
  new gateway does not replay a month of events (C9 open point 6). A detector that replaces its
  state file with a cursor (step 10) is not a new consumer: once the event log exists, its old
  detector records the log's newest position at each run, before its own forge reads, and the
  cursor starts at the last position recorded. Recorded after those reads, an event appended
  between a read and the record would be skipped by both the old detector and the cursor. The
  cursor starts there (at 0 when the log was created in the same deploy). So the events appended
  between the old detector's last run and the cursor's first read, catch-up after the deploy's
  restart included, are not skipped.
- SQLite runs in WAL mode with one writer in the host; readers in other threads read committed
  rows. Valkey Streams (see "Non-goals") can implement the same four methods later
  (decision 9).
- **File modes** (this design's choice). The folder is 0700. The package opens the database with
  the process umask set to 077 and then sets 0600 on the database and on the `-wal` and `-shm`
  files SQLite creates next to it, and again whenever SQLite recreates them after a checkpoint.
  A test checks all three modes. This keeps other OS users out; it does not keep crews out, see
  open point 12.
- **Schema version** (this design's choice). The store file carries its schema version in
  SQLite's `user_version`. Step 2 creates the cache tables at version 1; step 10 adds the
  baseline, due, mark and event log tables. On open the package migrates forward, one version at
  a time, each in one transaction, so a store made by an earlier step gains the new tables empty
  and the lists then seed (E6). A file with a newer version than the package knows is not opened,
  as in "What fails, and what then" for a store that cannot be opened. So after a downgrade the
  older package runs with live reads and emits no events until it is upgraded again.

**Kept artifact content** (this design's choice). CI artifacts expire on the forge, so what was
read from one cannot be read again. The store keeps the content `ci.artifact(job, name)` read,
keyed by binding, job id and name, with no expiry of its own, for the artifact names a host asks it
to keep. EE asks it to keep `kiro-usage/*.json`, the Factory Costs usage records. A job whose
archive had already expired when it was first read is kept as "expired", as `FC/mrstore.py` keeps
`null` today (`FC/mrstore.py:1-15`). Retention of these rows follows the bindings: they are
removed when the binding is removed, as `mrstore.prune` removes the files of repositories the radar
no longer serves. Step 8 migrates the records that exist today.

What becomes of the ten cache files (C2, "Caches"): the issue, merge request, ref, label, member
and dependency caches move into the store, and callers stop reading the files (#436). The radar's
AI caches, recommendations, tagging and investigation records are not forge data and stay in EE;
`store_issues` dropping the issue AI cache on a label change becomes EE reacting to
`label.added` and `label.removed` (O5.1) in step 10; until then the direct drop stays (step 6). The detector state files (`watch-state.json`,
`ci-watch-state.json`, `crew-signals.json`, `crew-wake-checks.json`, `crew-answer-checks.json`)
stay with their consumers in this step; each consumer may replace its own with a cursor when it
moves, keeping the position guard of E8.

### Host ports

The host supplies these ports; the package imports nothing from `kirocrew_ee` or `kiro_crew`
(decision 13, O5.2):

| Port | Methods | EE implements it with | Standalone mode |
|---|---|---|---|
| Credentials | `token(binding, system, host, role)`, `current_role()` (returns role and binding), `acting_as(role, binding)`, `webhook_secrets(binding, system)` (the current secret, and the previous one during a rotation) | `ee_creds`, `identity`, the role store (`roles.json`), the vault | token and secret from environment variables named in the config file |
| Config | `gitlab_hosts()`, `bindings()` (roles per binding, tracker fields), `paths()` (store) | `KiroCrewConfig.dashboard.gitlab_hosts`, EE `config.json` and `trackers.json` | the config file |
| Audit sink | `audit(op, target, outcome, error, critical)`; may raise to refuse the call | the core's SEL access log | one JSON line per call to stderr |
| Redactor | `redact(text) -> text` | `redact_local_paths`, `redact_credentials`, `redact_exfiltration_urls` | the package's own token and path redaction |
| Sign-in proxy policy (optional) | `via(host)`, `sentences` | `ee_via` and `roles.json` `forges[].via` | `via` per host in the config file |
| Logger | a `logging.Logger` | the EE logger | stderr |

The redactor and the audit sink are never optional: a host that gives none gets the package's
own, which redacts tokens and writes the line (O5.2 "security behaviour; never optional").

Factory Costs is not a host of its own. It runs in the gateway process and reads through EE's
`ee_costs_read` seam (`FC/radar.py:1-13`); from step 8 that seam hands it a package client per
binding built on EE's ports, so Factory Costs implements no port.

Three import cycles join the clients to EE route code today, broken only by function-local
imports (C10 §3). Each breaks because the package never imports EE (O5.3):

| Cycle | How it breaks |
|---|---|
| `gitlab_client` → `ee_glab_probe` → `ee_setup_routes` → `gitlab_client` | the auth-failure note (`dropped_token_note`) is EE's reaction to a `SetupError`; the package never imports `ee_glab_probe` |
| `provider` → `redmine_tracker` → `identity` → `ee_connect` → `provider` | bindings with their tracker come through the config port; the Redmine adapter gets its key from the credentials port |
| `github_transport` → `identity` → `ee_creds` → `store` (loads the cache facade and `kiro_crew.apps.manager`) | the credentials port; no `gh` runner exists to need `ee_gh` |

The transitive core reach through the credential modules (`ee_creds` → `kiro_crew.config.paths`,
`SecretVault`, `ee_via`; `ee_gh` → `github_runner`, `sel`) goes with them (O5.3). A package test
fails the build when any module of the package imports `kirocrew_ee` or `kiro_crew`
(decision 12).

### Packaging and standalone mode

- **A folder of this monorepo** with its own `pyproject.toml` and tests, like `carrier/`
  (ref 21): `arbiter/` with `arbiter/src/arbiter/` and `arbiter/tests/` (decision 16). Standard
  library only, as `factory/forges.py` is: SQLite comes with Python, and the standalone config is
  TOML, read with `tomllib` (Python 3.11 and later; EE and `carrier` already require 3.12,
  `EE/pyproject.toml`, `carrier/pyproject.toml`).
- **EE depends on it from the same repo** (decision 12). EE runs from the release bundle's
  `vendor/` folder (ref 22), so `EE/tools/build-release.sh` puts `arbiter` into `vendor/` next to
  `kirocrew_ee`, and a test checks the bundle carries it. Publishing is decided later. The PyPI
  name `arbiter` is taken by an unrelated library ([arbiter 1.1.2](https://pypi.org/project/arbiter/),
  2021), so a PyPI release would need another distribution name; the import and the command can
  stay `arbiter`.
- **Two modes, one code.** As a library inside a host process, with that host's ports: the EE
  app with its store, or the command-step merger with no store. As its own process (standalone
  mode), started with `uvx`, with ports built from a config file and the environment.
- **A console entry point**, `arbiter` (`[project.scripts] arbiter = "arbiter.cli:main"`), so
  `uvx --from "<path or git URL>#subdirectory=arbiter" arbiter <command>` starts it, the way
  `carrier` is installed today (ref 21). Commands:

| Command | Does |
|---|---|
| `arbiter poll --config <file> [--binding B] [--once]` | polls each binding from each list's poll mark and appends events |
| `arbiter serve --config <file> [--listen 127.0.0.1:8787]` | runs the webhook receiver and the fuse; polls while the fuse says so. `--listen` takes only a loopback address (`127.0.0.1`, `::1`); any other address is refused at start, so exposing the receiver always goes through a tunnel or proxy the owner sets up ("Security considerations") |
| `arbiter tail --config <file> [--from N] [--consumer NAME] [--follow]` | prints events as JSON lines; with `--consumer`, commits the position |
| `arbiter read --config <file> <role> <object> <key> [--live]` | reads one object, for example `arbiter read --config arbiter.toml code_host pr acme/shop!42 --live` |
| `arbiter check --config <file>` | checks the config, the tokens per role (who-am-I) and the store, and says what is missing |

What standalone mode needs:

```toml
# arbiter.toml
store = "~/.local/state/arbiter/store.sqlite3"
gitlab_hosts = ["gitlab.example.com"]

[[bindings]]
binding = "gitlab.example.com/acme/shop"
code_host = {system = "gitlab", host = "gitlab.example.com", project = "acme/shop"}
ci = {system = "gitlab", host = "gitlab.example.com", project = "acme/shop"}
tokens = {reader = "ARBITER_GITLAB_TOKEN"}         # environment variable names, never values
webhook_secret = "ARBITER_GITLAB_HOOK_SECRET"
```

- A token is read from the named environment variable at each call and never written to the store
  or the log; a file holding a token value is refused by `check`.
- `serve` listens on 127.0.0.1 by default and serves only the webhook path. A forge on another
  machine can reach it only through something the owner sets up (a tunnel or a reverse proxy
  that forwards only that path), which is the owner's exposure decision (see "Security
  considerations").
- The standalone process has its own store. Two processes never share one store file; a second
  writer is refused by a lock on a file next to it. The lock is an OS advisory lock
  (`fcntl.flock`, exclusive and non-blocking), which the kernel frees when its holder dies, not a
  pid file that a crash leaves behind. It lands in step 2 with the store, since the cache already
  needs one writer. A new process that finds the lock held retries it
  every second, so when an EE upgrade starts the new gateway before the old one has stopped, the
  new one takes the store as soon as the old one lets go, and does not run without events until
  its next restart. While it waits, live reads work and nothing is polled.

The command-step merger (`.kcfactory/factory-merger.py`, run by an EE `command` step, C3) is a
separate process; #436 asks for "a small client" for it. This design uses the package as a library
inside the step's process, with no store (see "Read modes"): every read is live, no event is
written, and no store file or lock is opened, so it never meets the gateway's single-writer lock.
Its ports are built from the step's environment: the step's token, as the merger reads its token
from the environment today (C6 E, `test_merger_cli.py`), and the audit and redaction defaults.
Open point 3.

### The fake

`arbiter.testing` holds one stateful fake per system, built from what exists (decision 14; C6 E,
C7 §1, C8 §1):

- **GitLab** from `FakeGitLab` (`T/ee/test_merger.py:371`) and its subclasses, and from
  `gitlab_routes` of `tests/harness.py`.
- **GitHub** from `FakeGitHub` (`T/ee/test_merger.py:758`) and its `Hub` subclass, and from
  `github_routes` of `tests/harness.py`.
- **Redmine** from `FakeRedmine` (`T/ee/test_redmine_tracker.py:18`), extended with the
  relations, watchers, memberships, roles, the single assignee and issue creation of "Redmine in
  v1".

Like `tests/harness.py` (ref 23), the fake answers at the HTTP transport, so the real adapters run
under test; unlike the harness, it keeps state (a label write is seen by the next read), and an
unknown call fails the test instead of answering `{}` (C7 §1.6). It must cover:

| Concern | What the fake does |
|---|---|
| Pagination | page sizes per system, GitLab's default of 20 when `per_page` is missing (C6 E), short last page, GitLab's 40-page cap for a caller's read and no cap for the event path's polls and seed (E5, E6), GitHub `Link` headers with no cap and GraphQL `hasNextPage` |
| Permission and setup errors | 401, 403, 404, an HTML sign-in page instead of JSON, an expired `via` |
| 429 back-off | 429 with and without `Retry-After`, GitHub 403 secondary limit; the test clock skips the waits |
| Head-sha conflict on merge | a push between read and merge: the forge's refusal of the pinned `sha` (409, C9 open point 11) on GitLab `/merge` and GitHub `merge-async` |
| Per-forge refusals | every row of "Systems in v1, and refusals" |
| Redirects | a 3xx is refused and the token is not resent (as `tests/test_forge_transport.py`); a GitHub artifact and job-log download that redirects to a storage host is fetched once with no `Authorization` header, which the fake checks on the second request; a `Location` with plain http, or on a host not on the storage list, is refused with the host named; a second 3xx from storage is refused; a GitLab artifact download that redirects is refused |
| Webhooks | a replayed GitHub body under a new `X-GitHub-Delivery` (dropped by its body hash, makes no read due, does not count for the fuse); with the real Issue Hook deliveries stopped, a stream of GitHub bodies older than 24 h and of GitLab bodies minted with the token, each naming an issue that did not change: each makes a read due, none counts for the fuse, and the issues fuse turns polling on after 60 s ("Which deliveries count for a fuse"); a real delivery whose read emits nothing does not count either; a GitHub delivery whose `X-GitHub-Event` disagrees with its body (refused); a body whose project or repository id is not the binding's (401, no read due), and bodies whose issue number, comment id, sha or branch is not of its shape (`12x`, `../../users`, a 39-character sha, a branch with `/` and `?`) answered 400 with no read due, while a valid branch with `/` is read with it encoded as one segment (receiver step 4); a GitLab Confidential Issue Hook and Confidential Note Hook; signed and unsigned deliveries, a wrong secret, the previous secret during a rotation, an unknown binding (401), a verified delivery of an unused kind and a GitHub `ping` (200, logged as ignored, no read due, no fuse credit), a body over the cap, a repeated delivery id, a payload whose fields differ from the live object (the live object wins); trailing-edge coalescing: a push signal starts a read, the fake holds that read while a second signal for the same object arrives and the needs-human label is removed, and the test checks that exactly one more read runs after the first and `label.removed` is emitted; many signals during one read make exactly one more read; a signal read that gets a 5xx stays due and is sent again (E3); a restart while a read is due or running sends it after the restart (E3); a signal for an object that answers 404 on its settled read while its project reads fine removes its due row, marks its baseline gone and emits nothing, and a later signal for it makes nothing due, while an earlier 404 for an object with a baseline row marks nothing and makes the settled read due (E3); on GitHub, a deleted issue that answers 410 and a transferred issue that answers 301 each leave the due table with no event and are not named on the setup page (E3); on GitLab, an issue deleted with its notes: the note read and the issue read answer 404, the project reads, and both leave the due table with no event (E3); a Note Hook that names a made-up issue number ends at the project read and leaves no row (E3); access lost and restored: the reader token loses the project, `#9` and `!42` change, their reads and the project read answer 404, both stay due and the setup page names them; access comes back, and the next change of each is emitted, `mr.merged` included (E3); a gone object that a complete poll lists again has its gone mark lifted and its change emitted (E3, E5); a crash while a delivery is recorded leaves neither its seen id nor its due row, so the forge's redelivery is not dropped as a repeat; a 33rd open connection gets 503; a binding id with `/` is matched percent-encoded, and a decoded `/` names no binding; a forge API that lags its webhook: the first read after the signal sees the old object and the late re-read emits the change; with the safety net on (E9): a delivery lost while its kind keeps arriving, a change made before the first webhook that turns the fuse off, and a lagging answer whose `updated_date` is newer than the baseline but older than the forge are each emitted by the next safety-net poll |
| Polling | "changed since" filters by the forge's clock, a pipeline that finishes without moving `updated_at`, one webhook kind delivered and another not; a label change carries the actor from the label events, and a label change with no matching label event carries `actor: null`; a cursor jump: issue #8 changes at T1, then a caller reads issue #9 live with `updated_date` T2 later than T1, and the next poll of the issue list still lists #8 and emits its event (E1, E5); a poll that fails on page 2 leaves the poll mark where it was; a long poll (E5): the poll reads page 1 holding issue X, waits on a 429 for more than 60 s, X changes meanwhile, issue Y on page 5 has a newer date, and the next poll still lists X because the mark is the first page's send time (its `Date` minus the call's duration), not Y's date; rows moving while a poll pages (E5's keys): during a poll, in each system's order and key of the E5 table, an issue already read is updated, a new issue is created, a row already read is deleted, a GitHub issue is transferred away and an old issue joins the filter set, and the test checks that every row that was in the list at the poll's start is read (scenarios `R16A`, `R16B`); the same test with offset pages shows the skip, so the keys are pinned; on GitHub, more rows than one page sharing one `updated_at` second are all read before `since` moves past that second, also when a row of the first page is deleted while that second pages by offset (`TieBlock.tla`), and the same with offset pages ended at the first pass with no new id shows the skip; on GitLab, a parent's notes with one deleted while they are paged are read again, by `X-Total`; the `Date` fallback: a response through `via` or with no `Date` header takes the gateway's clock minus 10 minutes; seeding (E6): a seed with more than 40 pages lists them all, makes a fill read due for every object and emits nothing; after the seed, approving a GitLab merge request whose list row had no approvals emits `field.changed` naming the approvals, and a merge request whose list row held a stale `mergeable` emits no `field.changed` for it; a label removed between the seed's start and its issue's fill read emits `field.changed` naming the labels, and `signalled_value` returns the new labels (E6); a restart during the seed leaves the remaining fill reads as fill reads and emits no `issue.opened` for them; catch-up (E5): more changed rows than 40 pages hold while webhooks ran, then the fuse turns on, and the first poll reads every page and emits each change; a poll stopped before its last page leaves the mark and writes no due rows; GitHub pull requests under polling (E5): with no `pull_request` webhook, `#42` is merged and closed, the next poll of the pull request list (`state=all`) lists it, and `mr.merged` is emitted; CI per head (E9): with the CI fuse on, a pipeline on the default branch fails and `pipeline.finished` is emitted, and an open merge request head with no run yet is read as not finished; a lagging checks answer that moves the commit's only finished run back to running is dropped and read again once (E4); a manual job played on the finished pipeline `p1` while `p2` on the same commit fails emits `p2`'s `pipeline.finished` at once and nothing for `p1` until it finishes (E4); a GitLab job retried in place fails again: the pipeline goes from `failed` back to `running` and to `failed`, and a second `pipeline.finished` is emitted with the new `attempt` (E4); a GitHub commit status context goes from `success` to `pending` to `failure` and emits the failure (E4); a deleted pipeline (E4): the failed pipeline `p1` of a commit is deleted and `p2` runs on the same commit; the read with `p2` running and `p1` missing is applied, `p1` keeps its status and emits nothing, and `p2`'s failure emits `pipeline.finished`; the same on GitHub with a deleted workflow run; a CI read of a commit whose second page of pipelines fails leaves the baseline as it was; GitLab comments (E5, E6): a label added to an old issue whose notes were all written before S0 emits no `comment.edited`, and a note added to an issue whose own event read already took the new `updated_date` still emits `comment.created`; an issue created while a poll pages, on a page already read, emits `issue.opened` on the next poll; an old closed issue reopened with `factory::for_triage` after the seed emits `issue.reopened` and `label.added`; an old comment edited after the seed emits `comment.edited`, a new one `comment.created`; a signal that arrives during the seed waits for it; same-second dates (E4, E5): on GitHub and on Redmine, a label is added to `#9`, a poll reads `#9`, and a second label change within the same second leaves `updated_at` unchanged; the next poll lists `#9` with the baseline's date, reads it and emits the second change; on GitLab, an old note of `#8` is edited twice within one second and the second edit is emitted, and a label change of `#8` whose three old notes are unchanged reads none of them (E5's window); CI seed (E6): a binding added while 12 open merge request heads and the default branch have failed pipelines emits no `pipeline.finished`, and a run that finishes on a new push after the seed emits one |
| Store races | a read that started before a write stores nothing in the cache after the write's drop; an older `updated_date` never replaces a newer row in the cache, and an event read with an older one is dropped and read again once (E4); a caller's read before the poll: a person's `within(30)` read and the merger's `live` read store a new head of `!42` in the cache, and the next poll or signal still emits `mr.updated` with the new `head_sha`; a write drop: the triager adds a label through the package, the cached issue is dropped, and the next poll emits `label.added` once and no `issue.opened`; one order per object (E3, E4): the poll lists `!42` while a signal for `!42` arrives, both with the same `updated_date`, the fake answers `checking` first and `conflict` second and holds the first answer back; exactly one read runs at a time, the read sent last is applied last, one `field.changed` naming `mergeable` is emitted, whose `signalled_value` is `conflict`, after the settled read of an equal-date answer 60 s after the baseline read's answer time (E4), and none back to `checking`; an equal-date lagging answer (E4): on Redmine `#9` gets two changes within one second, the signal read applies the second, and the next two answers come from a replica that holds the first; both are dropped by their older journal id and nothing is emitted; the same on GitHub and GitLab, where the two lagging answers come before the settled read 60 s after the baseline read's answer time, which answers `c` and emits nothing; a GitHub comment edited twice in one second with the same two lagging answers emits nothing until the settled read; and on GitHub an issue call one change behind its events (item 29) emits nothing before the settled read; a forced second apply of the same read inside the store emits nothing (the compare inside the transaction); a GitHub pull request list row has no `mergeable` and emits nothing for it; on GitLab, one read that finds a head change and a label removal with a newer `updated_at` emits `mr.updated` and `label.removed` with the same `version`, and a consumer with a cursor acts on both (E8); a merge request read whose `/approvals` or `/reviews` call fails fails as a whole and leaves the baseline as it was; a lagging approvals call (E4): `!42` is approved by `bob` instead of `alice` and then gets label `y`, and the next read answers `y` with the `/approvals` or `/reviews` call one version behind (`alice`); nothing is emitted for approvals until the settled read, which emits one `field.changed` whose `signalled_value` is `bob`, and nothing gives `alice`; the consumer's rule (E4): after a `field.changed` for `#9`'s labels, a consumer's live read answered by a replica one change behind is not used, and `signalled_value` returns the new labels (scenarios `R15X1`, `R15X2`); a branch read one push behind after the baseline took the newest head is dropped until the settled read (`R15V`); a manual job played on a passed pipeline that then fails, with a lagging jobs call answering `passed`, emits the failure once, as `field.changed`, and never `passed` (`R15S`) |
| Mergeability (E7) | merge request `!41` merges into `beta`, which makes `!42` conflict; `!42` gets no webhook and its `updated_date` does not move; with the fuse off (a Push Hook for `beta`) and with the fuse on (the poll reads the target branch), the path emits, after the branch's settled read, `field.changed` for the branch and one `field.changed` for `!42` naming `mergeable`, whose `signalled_value` is `conflict`; a read answering `checking` is read again after 10 s, at most 12 times; a GitHub pull request opened conflicted, answered `mergeable: null` first, emits `mr.opened` and then, on its recheck, `field.changed` naming `mergeable` (E4); a background recompute (E7): after `beta` moves, the read of `!42` still answers `ok` with no `checking`, then the fake flips `!42` to `conflict` with no webhook and no `updated_at` move, and the next safety-net poll of the merge requests list reads `!42` and emits `field.changed` naming `mergeable` |

**Calls no test drives today.** C found forge calls that no test runs through their real call site
(C7 §4, C8 §4, C6 E "Forge methods and costs endpoints with no test"). They are the calls most
likely to behave differently after the move, so the fake must cover each, and each gets a test
of today's behaviour before its consumer moves (see "Steps"):

- `ee_steps.forge_head`, all four reads, and `ee_steps._login` (C8 §4 items 1-2);
- `ee_design._person`, `_find_part` on GitLab and GitHub, `_issue_open`, `_request_open`,
  `_file_at` (C8 §4 items 3-7);
- `ee_repo_state._login_of_ref`, the GitHub branch of `ee_setup_routes.forge_gate`, and
  `ee_remove`'s GitHub claim lookup (C8 §4 items 8-10);
- `redmine_tracker._call` and the eleven Redmine reads and writes with no direct test, and
  `TrackedClient` as a whole (C8 §4 items 11-12, C7 §4 item 12);
- the GitHub client functions that tests only patch: `verify_repo_access`,
  `get_repo_permissions`, `list_open_issues`, `list_closed_issues`, `list_recent_open_issues`,
  `list_repo_labels`, `get_issue_detail`, `create_label`, `disable_auto_merge` (C7 §4 items 1-9);
- the `github_transport` spawn, write and GraphQL paths, and 429 on GitHub (C7 §4 items 13-15);
- GitLab at route level through the real client, and `watch.py` and `ci_watch.py` on GitLab
  (C7 §4 items 17-18);
- GitHub `open_threads` with `hasNextPage: true`, GitHub `retry`'s check-run-id-is-job-id
  assumption, GitLab `_own_pipelines` past one page, GitLab `branch_status` past 20 pipelines,
  the GitHub variants of `blocked_review_heads`, `passed_review_heads` and `issue_comments`
  (C6 E, same list);
- Factory Costs: `_pages` past page 1 for `/issues`, `project_path` with a numeric project id
  (C6 E, same list).

The process-wide guard (`T/ee/conftest.py`, proven by `T/ee/test_no_real_code_host.py`) stays and
gains the package's transport as a blocked seam. The package's own tests have the same guard.

### Code conforms to the model

The model checks the rules E1 to E9; this section is how the package's code is held to the model
(owner decision of 2026-11-26). Teams that tie shipped code to a TLA+ model mostly use trace
validation: the code records each step in the model's terms, and TLC checks that the recorded run
is a behaviour of the spec. The examples read for this design are internal company packages,
named here without links because their code hosts are internal: AWSQuickPDF,
EngineConfigPersistence, Kipu and AtoZFoundryAPI do trace validation, and WISE turns model
counterexamples into tests. MongoDB's server is the public case where adding it to code written
long before the spec failed. It works when the code has the spec's step structure from the start,
which the event path can still have, since it is not written yet.

**Package functions and simulator choices.** The actions of `EventPath.tla` split in two.

| Kind | Actions | In the code |
|---|---|---|
| Package functions | `Deliver` (the receiver hands a signal over, E3), `SendFresh` (send a due event read), `ApplyA` (apply its answer, E4), `PollStep` (a poll's first page, next page, its end and its mark, E5), `CiPollA` (the CI poll per head, E9), `FuseOn` and `Flip` (the fuse of a kind turning polling on or off), `Restart` (the package's start after a crash, E3), `CallerAnswer` (a caller's read stored in the cache) | one function each, with the clock, the forge client and the read queue injected |
| Simulator choices | `ForgeStep` (a forge change), `LoseWh`, `DupWh` (a delivery lost or repeated), `FinishComp` (the forge finishes computing mergeability), `SendLagging`, `SendMix`, `SendMixAppr`, `SendSplit`, `SendNoJobs`, `SendLag404`, `LateSecond`, `LateSingle` (which replica answers which call of a read, and when), `CallerSend` (a caller asks) | the seeded simulator's choice points |

A test checks that the package's registered functions are exactly the first row, and that the
simulator's choice points are exactly the second. Where the code needs a step the spec does not
have, the spec is split first.

**The fake forge is a seeded simulator.** The fake of "The fake" keeps each object's versions as
the model does, answers each call of a read from a replica it picks, loses, repeats and delays
webhooks and pages lists, each choice taken from a seed, so a run reproduces from its seed. Its
replica lag is a time in seconds: under 60 s for most seeds, past 60 s for the long-lag seeds, so
the settled-read rule meets real lags.

**The trace and the trace module.** A run writes one JSON line per step:
`{"step": n, "action": "<action name>", "obj": <object index or null>, "list": <list index or
null>, "obs": {...}}`. `obs` holds what the package and the fake can see after the step: for the
object, its due row (state, more, settled mark), its baseline row, the version and date the fake
answered, the events appended to the log; for a poll, its page, key and mark. The first line names
the run's objects (kind, parent, target, head), its system and modes. A generator turns a trace
into a module of `models/`'s shape, `MC_trace_<seed>.tla`, whose constants come from the trace:
the objects from its first line, `Script` from its `ForgeStep` lines in order, the budgets
(`Lost`, `Dup`, `Stale`, `Restarts`) from the number of lines of each fault, and the rule set
`R` of the code under test. `EventPathTrace.tla` extends `EventPath.tla`: its next-state relation
takes, at line n, the action that line names and requires the observed fields of `S'` to equal
`obs`; the fields no run observes, such as which replica answered or the consumers' view, are left
to TLC. A trace is accepted when TLC reaches its last line. The simulator's seeds draw runs within
the model's bounds, at most 4 objects and 4 forge changes, so each trace is a small check.

**The trace check is a required check of every #436 merge request.** CI runs the package against
the simulator with a fixed set of seeds and the regression scenarios, writes their traces and
runs TLC on every one. It also runs negative controls, which must be rejected or the check fails:
hand-forged traces (a step that skips a due read, an event older than the baseline, a mark moved
past an unread row), and runs of the code with one rule switched off, one per bait of the model.
The bait switches live only in the package's test tree, as replacements of the one function that
implements each rule part, so that no flag, setting or environment variable in the shipped package
can turn a rule off; a test checks that the shipped package has none.

**What is checked in time, and what is not.** The spec has no real time: its clock moves only with
forge changes and ticks, and its safety net polls at every step, so a trace check checks the order
of steps, not their timing. The timers are checked by tests with the fake's injected clock instead:
the 60 s fuse, the settled read 60 s after the baseline read's last answer, the mergeability
recheck every 10 s at most 12 times, the 30 s retry of a failed read, the 10-minute safety net and
the daily reconciliation's 25 hours (item 57 of "Checks for #436"). The settled-read rule is also
met by the simulator's real-time lag.

**Counterexamples become tests.** Each counterexample TLC finds, in the model or in a trace,
becomes a pytest case that runs the real code with the fake in the counterexample's order.

**The stand.** Before the package replaces the radar's polling, a run on the stand against real
GitLab writes its trace, and the same TLC check accepts it (item 50 of "Checks for #436"). The stand
project is changed only by the stand's driver, which writes each of its own changes into the trace
as a `ForgeStep` line with the object's version after the change (the count of the driver's changes
to that object, and the `updated_at` the write returned). So TLC does not guess the forge's
history; the replica that answered stays hidden, as in CI.

**When the model changes.** From step 10, a change to a file of the [model folder](forge-interface-model/README.md)
runs `tlarun.py` in a CI job of that merge request, in an image with Java and Apalache (about 30
minutes, so only when those files change). Whoever changes a `.tla` file updates `expected.tsv` in
the same merge request, and the job fails when a result differs from it. Until step 10, the person
who changes the model runs `tlarun.py` and commits `expected.tsv`.

**What the trace check cannot catch.** A path no seed reaches. Timing, which the timer tests above
cover. What the model leaves out ("The model does not cover" under "How the event path is
checked"): several bindings, writes and their settled read, failed reads other than 404, 410 and
301, a list answered by a lagging replica, the paging of one parent's notes, the offset pages of
GitHub rows that share one `updated_at` second (`EventPath.tla` does not page them; `TieBlock.tla`
checks the rule on its own), and the daily reconciliation beyond `R15T`. And a vendor behaviour the fake gets wrong, since the simulator is
our model of the forge: the stand run and "Checks for #436" cover that.

**One model.** The Python model is retired; the TLA+ model and these checks replace it.

**A nightly run with many more seeds** (owner decision, 2026-11-27; open point 21). Once the
trace check runs in CI, a scheduled job runs the same check nightly with many more seeds and
opens an issue for each new counterexample, which then becomes a pytest case as above.

### What the merger gets (#437)

Decision 15 keeps the merger itself in #437. The package gives it every `fcore.Forge` method
(C6 A) under the roles above, and fills the gaps C6 B found: GitHub `branch_head`,
`merge_base_target`, `merge_failures` and `job_skipped` are not implemented in
`factory/forges.py` today, and the package implements them. It also gives:

- `code_host.approvers(pr)` and `ci.checks(pr)` that read live and say which head they read;
- `code_host.merge(pr, head_sha)` that raises `HeadMoved` on a moved head;
- `links.closing_issues(pr)` with sources, trusted only by default, read `live` at the head it
  merges;
- `tracker.close(issue)` and `tracker.comment(issue)` on the tracker role, so Redmine closing after
  a merge (`_after_merge`, C9 §1) is the same call as GitLab's;
- `ci.artifact(job, "plan.json")` and `ci.job_log(job)` for the `not_needed` checks and the log
  markers.

#437's part of this design is the built-in merger itself, in `B/ee_merger.py`: it reads through
the package, and `_REF` and `_PART_REF` give way to `fixes_line` as "Links layer" says, with the
crew note, docs and e2e scenario texts in the same merge request. Its upgrade note says that a
Redmine issue with a part merged before the upgrade under the old text is closed by hand (open
point 18). Step 9's guard lands after it ("Steps").

### What fails, and what then

| Failure | What the package does | What the caller sees |
|---|---|---|
| No token for the role | sends nothing | `NoCredential`; the page says which role has no token |
| Forge unreachable or 5xx | no retry beyond the 429 rule for a caller's read or a write | `Unreachable`; a `cached` read still answers from the store |
| An event read fails (timeout, 5xx, 429 past its budget) | the due row stays; sent again after 30 s, then each poll interval (E3) | the event is late, not lost; the setup page names an object due for 10 minutes |
| An event read answers 404 | the same read reads the object's parent, and for a comment whose parent answers 404 or 410 also the project; when that succeeds, the due row goes, the baseline row is marked gone and nothing is emitted; when it fails too, the read counts as failed and stays due (E3) | nothing for a deleted object; for lost access, the setup page names the object due for 10 minutes |
| A GitHub event read answers 410 (a deleted issue) or 301 to another repository id (a transferred issue) | the due row goes, the baseline row is marked gone and nothing is emitted, with no parent read (E3); a 301 under the binding's own repository id (a renamed repository) is a binding error and stays due | nothing; a transferred issue is no longer served by this binding |
| A poll fails on a page, or stops before its last page | the poll mark stays and no due rows are written (E5); the next poll repeats the window | nothing; the setup page names a list with no complete poll for 30 minutes |
| The process restarts with reads due or running | the due rows are in the store; a read that was running becomes due at the start, and all are sent (E3) | nothing |
| 429 after the back-off budget | stops | `RateLimited` with the wait the forge asked for |
| Sign-in page instead of JSON | stops | `SignInExpired` with the proxy's sentence |
| A webhook fails verification, is too big, is a repeat or is of a kind the package does not use | 401, 413 or 200, nothing read or stored | nothing; the fuse does not count it as a webhook |
| A webhook kind is never delivered | its fuse stays on polling | that list is as fast as today; the setup page names the missing kind |
| The store cannot be opened | live reads still work; events are not written | `cached` reads read live; a setup check names the store |
| A consumer is down | events wait in the log | it catches up from its cursor, up to 30 days |

### Known limits

These are costs and delays of the design. None of them loses a change, repeats one, reorders one
or emits an older value.

- Webhooks from forges are signals. A single delivery the forge loses while other webhooks of
  the same kind keep coming is caught by E9's safety net within 10 minutes. A kind
  that is never delivered is not a gap: its fuse keeps its list polling. That holds because a
  delivery counts for a fuse only when its read emits an event ("Which deliveries count for a
  fuse" in "Change sources"); what replayed and forged deliveries can still do is in "What a
  sender can do" of "Security considerations".
- Under polling, a change that moves no `updated_date` is seen only through E7 (mergeability),
  E9's CI heads, or the safety net's read of every open merge request, so within 10 minutes with
  the net. That covers GitLab approvals unless a stand check
  shows that approving moves `updated_at` (open point 19).
- On a quiet repository no webhook of a kind comes for a minute, so that kind's fuse keeps its
  list polling most of the time. The cost is one cheap poll by poll mark per list per interval, the
  same as today, plus one event read per changed object (E2).
- Each signal costs at most two live reads: its event read and, when that read found nothing, the
  one late re-read. Reads of one object start at most once per 5 s, and signals during a read make
  one more read after it, so a burst of deliveries does not multiply reads. The reads a sender
  who is not the forge can cause are in "What a sender can do".
- A change is at most about 5 s late after its signal, by the trailing-edge rule, plus the
  read's own time.
- Events are differences between event reads. A state the forge passed through between two reads
  (a label added and removed within one interval) emits nothing (E8).
- A change made in the minute before a list's seed costs a false `field.changed` (E6).
- A branch head and a branch protection change is applied about 60 s after it is read, from a
  settled read (E4), so a branch's `field.changed` and E7's reads of the merge requests that
  target it are about 60 s late. So is a run's second finished status within one attempt.
- A GitLab parent's notes call can leave out `X-Total` (GitLab omits it on large results, by its
  documentation, not checked here; item 53 of "Checks for #436"). Then the parent's notes are read
  again until two passes give the same ids (E5's table), which costs one more notes call per such
  parent, and more only while notes are deleted during the reads.
- Through the sign-in proxy, until the stand shows that `via` passes the forge's `Date` header,
  the poll window is 10 minutes wider (E5). It costs list rows, and an extra read only for a row
  whose date equals its baseline's.
- An equal-date answer that differs costs one more read: 60 s after the baseline read's answer time when it is
  ordered by a settled read, so such a change is up to about 60 s late, plus any `Retry-After`
  wait of the baseline's read, and none when a Redmine
  journal orders it (E4). An approval or links change waits as E4 says: about 60 s, up to 10
  minutes when its second call lags. A row with an equal date inside the poll overlap costs one read (E5).
- Redmine has no events of its own; everything about Redmine issues is at most one poll interval
  late.

## Decisions

Decisions 1 to 12 are the owner's, sent with the brief, in the format of the other designs.
"Options" and "Cost" are written for this design from the research notes; "Choice" is the
owner's. A part of a choice the owner did not state is marked "this design's choice". Decisions
13 to 15 are this design's choices in full, apart from the credentials port in decision 13, which
decision 4 names. Decisions 17 and 18 are the owner's, of 2026-11-26. Decision 16 and the parts
marked "2026-11-27" are the owner's of that day, from the open points.

1. **What goes through the interface?** Every forge read and write made by code on the gateway:
   radar, EE steps, needs-you, counters, crew wake-up, the built-in merger, triager wiring,
   Factory Costs. The brief also named the digest; the owner changed that on 2026-11-27: the
   digest is a crew and stays outside, on `glab` and `gh` (open point 9).
   - Options: (a) all gateway code; (b) only the radar and the merger.
   - Cost: (a) is about 25 modules that skip `provider.py` today (#436) plus Factory Costs. (b)
     keeps two paths, the one that broke Factory Costs among them.
   - Choice: (a). Crews' own `glab` and `gh` calls are out, and so are CI jobs in forge runners.
     This design's choice: the shim is unchanged and parses nothing new.
2. **How is the interface split?** Three roles, tracker, code host and CI, plus a links layer;
   each binding names the system per role; the GitLab and GitHub adapters cover all three.
   - Options: (a) roles; (b) one client per forge, as `ProviderClient` is.
   - Cost: (a) needs a binding format with roles. (b) keeps the Redmine split that sends issue
     questions to the code host (C1 §7).
   - Choice: (a).
3. **How fresh is a read?** The caller chooses: cached, no older than N seconds, or live. Writes go
   live and drop the cached copy. Look in the cache, read live before acting; the merge decision
   and the approval count are live.
   - Options: (a) per-call modes; (b) fixed lifetimes per object, as the ten cache files have.
   - Cost: (a) makes every caller name its need. (b) cannot serve both a page and the merger.
   - Choice: (a).
4. **How does the package talk to the forge?** Direct HTTPS with a token the gateway supplies per
   role through an injected credentials port; no `gh`, `glab` or `az`; the GitLab sign-in proxy
   handled once in the package; no fallback to the owner's CLI login.
   - Options: (a) HTTPS; (b) the CLIs as the radar uses them (O6 question 1).
   - Cost: (a) changes the radar's transport and ends the owner-login fallback (a behaviour
     change). (b) needs binary checks, a CLI runner and config folders in the package.
   - Choice: (a). No token means refusal. This design's choice: the token is asked per binding
     as well as per role (see "Transport and credentials").
5. **Which systems are in v1?** GitLab, GitHub, and Redmine as a tracker. Azure DevOps leaves the
   radar in #436 (this design's choice: it can return when a user appears). Setup-only calls stay in
   EE; merge request screenshot and file upload is in the package. The owner's additions of
   2026-11-27: Redmine is the model case of a separate tracker, and its issue relations,
   watchers, members, the single assignee and issue creation are in v1 ("Redmine in v1"); no repository uses Azure,
   so nothing shows in its place.
   - Options: (a) these three; (b) also Azure.
   - Cost: (a) drops a forge nobody uses and that has no per-role credential (C1 §7 point 6). (b)
     carries ten modules and their tests through the move.
   - Choice: (a).
6. **Which event names?** The package's own names with full fields as plain fields
   (`mr.merged`, `comment.created`, `label.added`, `pipeline.finished`); CDEvents only as an
   outbound translator. O4 is the starting vocabulary.
   - Options: (a) our names; (b) CDEvents types plus `dev.cdeventsx.` custom types (O6 question 3).
   - Cost: (a) needs a translator to speak CDEvents. (b) fits about a third of our triggers and
     cannot carry head sha, verdict or label deltas outside `customData` (O0).
   - Choice: (a).
7. **Which issue link may a merge trust?** Links are stored with their source: the forge's closing
   list, the `Fixes`/`Closes` line (the merger's line-anchored rule), a mention, or a branch name.
   Merge, issue closing and tier use only the first two; on Redmine only the `Fixes` line. The
   owner's of 2026-11-27: the line is plain `Fixes <tracker id>` with no tracker name, the merger
   closes after its merges and a close of a closed issue is a no-op, and on GitHub the closing
   list is trusted with its sidebar links (open points 13, 14). This design's choices: a fifth
   source, `closing_word`, keeps today's counts; the built-in merger's `_REF` and `_PART_REF`
   rules go away (see "Links layer").
   - Options: (a) sourced links; (b) one regex for everything, as DevLake does (O2).
   - Cost: (a) keeps one more field per link. (b) closes issues on "this does not fix #12" (O2
     point 1).
   - Choice: (a).
8. **Where do changes come from?** Webhooks first, on by default; polling as the fallback; a fuse
   turns polling on when no webhook came for one minute, and off when webhooks resume. This
   design's choices, in "Change sources": one fuse per binding, system and webhook kind, with a
   setup check of the registered kinds; a webhook is a signal that starts a live read of the
   object it names, and its payload is never stored; signals are coalesced on the trailing edge;
   events come from one event path with the invariants E1 to E9 of "The event path" (baseline
   apart from the cache, one event read per object in send order, poll marks from the forge's
   clock at the start of a complete poll, a seed by fill reads, a named source for mergeability,
   position as the repeat key); CI per head; a 10-minute safety-net poll (E9, decision 17); the receiver on its own loopback
   listener, with a size cap, a read timeout, the forge's proof checked and repeats dropped;
   decisions read live.
   - Options: (a) webhooks with a fuse; (b) polling only (O6 question 5).
   - Cost: (a) needs an endpoint the forge can reach, an exposure the owner decides per gateway.
     (b) keeps today's delay.
   - Choice: (a).
9. **How are events kept?** An event log in SQLite in the store behind a small interface: append,
   read from a position, commit a position; one cursor per consumer; 30 days. Valkey Streams can
   sit behind the same interface under the carrier.
   - Options: (a) a log with cursors; (b) no log, each consumer diffs as today (O6 question 6).
   - Cost: (a) is a store and a retention job. (b) loses what happened during downtime.
   - Choice: (a).
10. **Who answers an issue question?** Always the tracker role. A missing capability returns "not
    supported", never a silent fallback to the code host.
    - Options: (a) tracker only; (b) today's split.
    - Cost: (a) shows "not supported" in the places listed in "Redmine: what changes, and what is not supported". (b)
      writes to the wrong issue.
    - Choice: (a).
11. **What do we take from DevLake?** Names and shapes only (entity and field names, status
    values, `original_status` next to the normalised one); Python written from scratch, no struct
    copy; our own status enum for decisions; the must-add fields of O1.4 first-class.
    - Options: (a) names only; (b) a port of DevLake's Go structs (O5.4).
    - Cost: (a) is our own work. (b) carries Apache-2.0 notices and DevLake's lossy enums.
    - Choice: (a).
12. **How is it packaged?** A folder in this monorepo with its own `pyproject.toml` and tests; a
    test fails the build if the package imports `kirocrew_ee` or `kiro_crew`; EE depends on it from
    the same repo; publishing later; runnable with `uvx` through a console entry point.
    - Options: (a) a package folder; (b) a module inside EE.
    - Cost: (a) needs bundling into `vendor/`. (b) cannot run standalone and keeps the import
      cycles.
    - Choice: (a).
13. **What does the host supply?** This design's choice, apart from the injected credentials port,
    which is the owner's (decision 4). Credentials, config (GitLab host allowlist,
    tracker bindings, paths), an audit sink that may block a call, a redactor, an optional sign-in
    proxy policy, a logger (O5.2). The three import cycles break as in "Host ports" (O5.3).
    - Options: (a) ports; (b) the package imports EE's credential modules.
    - Cost: (a) is one EE module that implements them. (b) keeps the cycles.
    - Choice: (a).
14. **How is the move done?** This design's choice. No behaviour change except those listed in
    "Backward compatibility"; consumers move one at a time, each with a test of its old behaviour;
    EE facades are thin re-exports during the move; the package's stateful fake covers pagination,
    permission and setup errors, 429 back-off, head-sha conflict on merge and per-forge refusals.
    - Options: (a) one consumer at a time behind facades; (b) one big change.
    - Cost: (a) keeps two paths alive for a while. (b) touches about 919 patch sites at once
      (C10 §2).
    - Choice: (a), in the order of "Steps".
15. **Where is the merger?** This design's choice, following #437's text: one merger inside EE is
    #437, which depends on this design; this design only gives the merger the methods it needs.
    - Choice: as stated.
16. **What is it called?** The owner's decision of 2026-11-27: the subproject is Arbiter, and
    the distribution, the import, the command and the monorepo folder are all plain `arbiter`
    (`arbiter/`). A PyPI release would need another distribution name ("Packaging and
    standalone mode").
17. **Is there a safety-net poll while webhooks flow?** The owner's decision of 2026-11-26.
    - Options: (a) every polled list polls from its mark every 10 minutes even while its fuse has
      polling off (E9); (b) no net, with two replacement rules (rejected alternative 6).
    - Cost: (a) list rows every 10 minutes per list and one event read per open merge request
      every 10 minutes. (b) loses a change for good after one lost or replayed delivery.
    - Choice: (a).
18. **What happens when a replica lags past 60 s?** The owner's decision of 2026-11-26: the gap
    is not accepted.
    - Options: (a) accept that a field only the settled read orders can emit an older value and
      then the newest one back; (b) make those fields signal-only (E4): their event names the
      field and carries no value, the store keeps the last value it read with no freshness
      promise and no "confirmed" mark, and read-before-write stays live.
    - Cost: (a) a spurious pair of events per such answer. (b) consumers of those fields take the
      value the event's read applied from the store (`signalled_value`, E4), since a live read
      can be answered by a replica one change behind and lose the change (review r15); past the
      bound a consumer can see a value go back and forth (A, B, A, B), and the consumers that act
      on it must be idempotent to that (E4, "What holds"); a hidden change waits for E9's net or its
      daily reconciliation; a branch head and a run's second finished status within one attempt
      wait about 60 s for a settled read.
    - Choice: (b).

## Steps

#436 is the parent of a route of sub-issues, one per step below, and closes when the last step
lands (owner, 2026-11-27; open point 1). Each step is one or more merge requests into the route's
feature branch, which merges into `beta/v0.2`, and each merge request leaves every test green.
Steps 10 and 11 add the event log and the webhooks, which #436's text put out of scope and
decisions 8 and 9 add.

**The rule for every consumer that moves** (steps 6 to 8, and the merger's reads in #437): its
merge request first adds a test of today's behaviour that runs against the old path, through the
fake where the old path can be reached at the transport, else against a recorded answer of the old path. The same test then runs
against the package. A consumer whose calls are in the list "Calls no test drives today" in "The
fake" moves only with that test. This is how "the same data as before" is shown, call by call.

1. **The package skeleton.** `arbiter/` with `pyproject.toml`, the `arbiter` entry point with
   `check`, errors, the HTTP transport (no redirect except the GitHub storage download of "Transport
   and credentials", 429 back-off with a bounded `Retry-After`, pagination, `via`), the ports and
   their default implementations, the import guard test, and the bundle step into `vendor/`.
2. **Types, enums, links, read modes, store.** The role types of "Three roles", the status enums,
   the links layer with sources, the SQLite store's cache with `cached`, `within(n)` and `live`,
   the generation and `updated_date` rules, the file modes, the schema version, the single-writer
   lock with its retry ("Packaging and standalone mode"), and the store-less mode. The event
   baseline and the poll marks come in step 10, with the event path, as a schema migration.
3. **Adapters and their fakes.** GitLab and GitHub for the three roles, Redmine for the tracker,
   written over the transport from the endpoints of C1 §3, C1 §4, C6 B and C6 D. The Redmine
   adapter also gets the relations, watchers, members, the single assignee and issue creation of
   "Redmine in v1".
   Each adapter's fake is written with it, with the response shapes per endpoint, and covers the
   table and the list of "The fake". `arbiter read` works.
4. **EE ports, and the missing-credential check.** One EE module implements the ports from
   `ee_creds`, `identity`, `ee_via`, the SEL log and the config. Nothing moves yet; the facades
   `github_client`, `gitlab_client`, `provider` and `store` become thin re-exports in step 6 and
   later, as each consumer moves. This step also ships the check that names every role of every
   binding with no stored credential (the roles that run under the owner's own CLI login today,
   ref 8), on the setup page and as a warning on the radar page, while the fallback still works.
   It runs on the stand and on the factory's own gateway; step 5 starts only when both show no
   missing role, or each missing one is filled or accepted by the owner.
5. **Azure out, CLI fallback out.** Remove the Azure modules and their tests, and the Azure parts
   of the 13 UI files that mention Azure; most of those files, such as `IssueRadarPage.tsx`,
   `IssueList.tsx` and `apiTypes.ts`, are shared and stay. Two UI test files
   mention Azure: `EE/ui/tests-ee/NoIssues.test.tsx` has an Azure case ("keeps the upstream words
   on Azure DevOps", `:83-84`), which goes; `EE/ui/tests-ee/EeConnect.test.tsx` only checks that
   the connect dialog does not offer Azure (`:230`), which stays. The UI test port script
   `EE/ui/port-tests.sh` loses the `azure` alternative of its identity rewrite (`:69-71`). No
   "not supported" display replaces Azure (open point 4). The radar's reads run with tokens from
   the port; no token is a refusal with the role named. With the CLI path, `gitlab_client`'s call
   of `ee_glab_probe.dropped_token_note` on a failed `glab` (`B/gitlab_client.py:367-371`) goes
   away; `ee_glab_probe` keeps its start check of the pinned `glab` (`B/ee_shim.py:505`) and its
   setup-route uses (`B/ee_setup_routes.py:1368-1382`, `:2494-2498`). What upgrade does on a gateway that still fails the step-4 check: it installs, and
   it prints the missing roles at the end of the upgrade. The setup page and the radar page keep
   the warning. Each call for a missing role is refused with the role named; nothing falls back to
   the owner's login and nothing else stops (this design's choice).
6. **Radar routes and caches**, one route group per merge request: lists and probe, issue and
   merge request detail, labels and members, writes, dependency graph, CI runs. Besides
   `B/routes.py`, `B/http_routes/items.py`, `B/store_*.py` and the other route modules, the groups
   take: `B/http_routes/repositories.py` (`_handle_repos` `:199`, `_handle_me` `:264`,
   `_handle_recent_repos` `:295`) and `B/http_routes/gitlab_groups.py` (`:106`, `:149`, `:158`) in
   lists and probe; `B/http_routes/ai.py` (`_load_detail_for_ai` `:317`, `_handle_pull_ai` `:770`)
   and `B/crew_routes.py` `_ee_scope_refusal` `:1279` in detail; `repositories.py` `_load_members`
   `:26`, `_handle_labels` `:73`, `_load_labels_for_ai` `:119`, `_handle_members` `:141` in labels and
   members; `B/http_routes/recommendations.py` `_handle_create_label` `:385`, `B/crew_routes.py`
   `_handle_issue_comment` `:1617` and `B/http_routes/pr_actions.py` (`_run_pr_action` `:346`,
   whose client the merge request actions use) in writes; `B/http_routes/ci_runs.py`
   (`_handle_ci_runs`, `github_client.list_recent_workflow_runs` `:74`) and `pr_actions.py`
   `_handle_pull_runs` (`list_pr_workflow_runs` `:1047`) in CI runs. The cache files go behind the store; the `store`
   facade keeps answering `read_*_cache` for the consumers of step 7 until step 9. A module that
   opens a cache file by its path moves its read in the merge request that moves that cache:
   `B/pipeline_fold.py` `:1038`, `B/crew_routes.py` `_drop_issue_detail_cache` `:726`,
   `B/http_routes/comments.py` `:82` and `B/ee_pull_files.py` `_cache_path` `:157` with the detail
   cache. Redmine-bound repositories answer "not supported" as listed. Today a label,
   state or assignee write patches the cached list and detail rows in place
   (`B/store_issues.py:373` `apply_label_change_to_caches`, `:411` `apply_state_change_to_caches`,
   `:445` `apply_assignees_change_to_caches`), so the page shows the change at once. Each cache
   therefore moves its reads and the writes that patch it in the same merge request: whichever of
   the "lists and probe" and "issue and merge request detail" merge requests lands first also
   moves the label, state and assignee writes, which then drop the package's cached keys (open
   point 7), and the page reads `live` for the object just written. That merge request keeps the
   direct drop of the issue AI cache on a label change (`apply_label_change_to_caches` calls
   `delete_issue_ai_cache` at `B/store_issues.py:408`; its callers are
   `B/http_routes/issue_writes.py:70`, `:111` and, with #481, `B/route_judge.py:455`) until step 10. The "writes" merge request
   moves the remaining writes. Each of these merge requests has a test that writes through the
   route and then reads through the moved read routes, and checks that the page shows the write
   at once.
7. **Background readers and the other EE consumers**, one per merge request: watcher and
   reconcile, CI-failure bell, crew sweep and mention scan, `forge_head` and the triager prompt,
   needs-you, week numbers, pull files, forge gate, uploads, design step, owner commands, remove,
   the `ee-tracker` backend, and these, which "Who uses the interface" lists:
   - setup checks: `B/ee_setup_routes.py` `connect_read`, `_surely_missing`, `_gitlab_facts`,
     `_github_facts`, and `B/ee_glab_probe.py` `_glab_login`, which after step 5 checks the
     shim's pinned `glab`, the one the crews run, and so stays a `glab api user` run, made by EE itself instead of through `gitlab_client`;
   - the gateway door, `B/ee_door.py` `_gitlab_repo` and `_github_repo`;
   - acting-as and repo state, `B/ee_acting_as.py` and `B/ee_repo_state.py`;
   - crew titles, `B/crew_store_fabric.py`, which reads the issue and pulls lists through the
     `store` facade;
   - workflow routes: `B/route_forge.py` and its users `B/route_judge.py`, `B/route_locks.py`,
     `B/route_state.py` and `B/route_mirror.py` arrive with #481 (`feature/workflow-routes`) and
     move after it lands; `route_forge.py` is the only `route_*` module that calls a client.
     #481 also adds client calls to two modules moved elsewhere: `B/crew_routes.py`
     `_ee_route_refusal` (`provider.client_for(key).get_issue_detail` `:1389` at `dc0d6c1f`)
     moves with this bullet, and `B/ee_design.py` `:204` with the design step.
     `B/ee_design_route.py`, also from #481, only builds and matches the route comment text and
     calls no forge; it needs no move of its own.
8. **Factory Costs**, after step 4. Factory Costs runs in the gateway process and already gets
   its repositories and the read account's token from EE through
   `kirocrew_ee.issue_radar.backend.ee_costs_read` (`FC/radar.py:1-13`, `FC/routes.py:159`). It gets
   no ports of its own: through that same seam EE hands it a ready package client per binding,
   built on EE's ports of step 4, so its token, `via` and config are EE's. Its readers call that
   client. Before `FC/mrstore.py` goes, the step migrates
   its usage records: every `usage` entry of `data/mr-store/*.json` (job id to kiro-usage records,
   or `null` for an expired archive) is written into the store's kept artifact content (see "The
   store and the event log"), under the binding the file's project belongs to. A test runs the
   migration on a copy of today's files and compares the cost view before and after. The old files
   are moved to `data/mr-store.migrated/`, not deleted, for one release. The files' merge request
   cache (`mrs`, `complete_from`, `newest`, `FC/mrstore.py:6-9`) is not migrated: the merge
   requests are forge data the package's cache reads again, so the first refresh after this step
   reads every window from the forge once, as a fresh install does (listed in "Backward
   compatibility"). Then `FC/gitlab.py`,
   `FC/github.py`, `FC/via.py` and `FC/mrstore.py` are deleted; Factory Costs keeps no forge
   address, project or token of its own.
9. **The guard, and the helper switch.** No module outside the package imports a forge client
   or reads a forge cache file; a test fails the build when one does (#436 "Done when"). Every module that calls a client or reads a cache is moved by step 6, 7, 8 or
   #437 by then; the built-in merger's reads and closing rules are #437's part ("What the merger
   gets"), so this step lands after it. This step does not touch `B/ee_merger.py`: it does not
   rename or move the `ee_merger` helpers that background readers and other modules use, such as
   `_api`, `_gh`, `_reader`, `_login`, `_ref_logins` and `past_logins`, which
   `B/ee_needs_you.py`, `B/ee_numbers_week.py`, `B/ee_design.py` and seven other modules call at
   `4febcd91`. The modules that import `provider`, `gitlab_client` or `redmine_tracker` only for
   helpers that make no forge call switch in this merge request: the repository key and URL
   helpers (`RepoKey`, `key_from_parts`, `parse_repo_url`, `normalize_host`, `terms`,
   `investigation_kind`, `GITHUB_URL_HOSTS`, `ITEM_KINDS`, the `GITHUB` and `GITLAB` names,
   `_provider_for_url_host` and `gitlab_client.parse_gitlab_repo_url`) go to the package's types, the host allowlist
   (`allowed_hosts`) and the Redmine bindings (`load_bindings`, `binding_for`, `_trackers_file`)
   to EE's config port, and `_access_level` to EE's account code. At `4febcd91` these are
   `B/crew_runtime_session.py`, `B/crew_runtime_supervision.py`, `B/crew_runtime_prompt.py`,
   `B/pipeline_routes.py`, `B/ee_crew_inbox.py`, `B/ee_gateway.py`, `B/ee_release.py`,
   `B/http_routes/investigation.py`, `B/ee_connect.py`, `B/ee_allow_host.py`,
   `B/ee_account_create.py`, `B/ee_accounts.py`, `B/ee_config.py`, `B/ee_door_yes.py` and the
   helper uses of `B/ee_setup_routes.py`; with #481 also `B/route_judge.py`, which uses
   `provider.GITHUB`, `GITLAB` and `redmine_tracker.binding_for` (`:372-376` at `dc0d6c1f`). The
   guard's test finds any module this list misses.
10. **Events and the event log.** The event path of "The event path", E1 to E9: the event
    baseline, the due reads and the poll marks in the store; event reads with the apply step in
    one transaction; polling by poll mark in the E5 orders and keys with the `Date` fallback and no page
    cap; the seed with its fill reads; the branch trigger and the mergeability recheck; CI per
    head; label events read for their actor. The fake's "Polling", "Store races" and
    "Mergeability" cases land with it. The code follows the model's actions and passes the trace
    check of "Code conforms to the model", a required check of every #436 merge request, so a
    later change to E1 to E9 or to the code is checked against the same model. Each consumer
    reads with its own cursor, one per merge request. The AI-cache drop of step 6 becomes an EE
    consumer of `label.added` and `label.removed`, in the same merge request that removes the
    direct drop from the label write path. `arbiter poll` and `tail` work. Until step
    11 adds the fuses, every list polls at each interval.
11. **Webhooks and the fuse.** The last step of #436's route. The receiver on its own loopback listener in EE, `arbiter serve`,
    the fuses per kind, the catch-up poll, the safety net of E9 (decision 17), signals as due reads (E3) with trailing-edge coalescing and the late re-read, and the
    fake's "Webhooks" cases; a setup page section to create the secret, register the webhook, read
    back its kinds and rotate the secret (setup stays in EE).

Done when, for the whole design: the existing tests pass, apart from those that patched a client
directly; on the factory's own project the radar, the merger and Factory Costs show the same data
as before (#436); on the stand a webhook delivery moves the crew sweep before its next poll; and
the trace check of "Code conforms to the model" accepts every simulator run and the stand run of
item 50 of "Checks for #436", and rejects every bait.

## Backward compatibility

- **Azure DevOps** support is removed (decision 5). No gateway has an Azure repository
  connected, so nothing shows in its place (open point 4).
- **No owner-login fallback** (decision 4). A read or write with no token for the acting role is
  refused. This affects at least: the CI-failure bell, which reads with the person's own `gh`
  session today (ref 14) and will need the operator token; and any gateway whose `operator` or
  `automation` has no stored credential (ref 8). The check of step 4 names each missing role on
  the setup and radar pages before the fallback is removed in step 5; an upgrade that still finds
  one installs, prints the missing roles and refuses only the calls of those roles.
- **Redmine-bound repositories** answer "not supported", stated on the page or crew view, in the
  places of "Redmine: what changes, and what is not supported", where they asked the code host before
  (decision 10).
- **Cache lifetimes** stay as they are: each consumer passes today's lifetime as its read mode.
  Writes drop the cached copy instead of patching it (open point 7).
- **The GitLab and GitHub transports change** from CLIs to HTTPS. The endpoints and fields are the
  same; error texts may change, which the setup check and the pages show.
- **Tests that patched a client directly** move to the fake. The facades keep the others working
  during the move.
- **Which issues a merge closes** (from decision 7, listed here because decision 14 allows no
  unlisted change):
  - GitHub: today the merger closes by the `Fixes` line only (`fixes_issues`, O2). Trusting the
    forge's closing list (`closingIssuesReferences`) adds issues linked in GitHub's sidebar and
    issues GitHub's own keyword rule finds, which is not line-anchored. Decision 7 trusts that
    list, and the owner kept it on 2026-11-27 (open point 14).
  - Redmine: `Redmine #N` anywhere in the title or description no longer closes or comments on a
    Redmine issue, and no longer counts another repository's part as landed; only a
    `Fixes #N` line in the description does. Crews are told the new text (see "Links
    layer"). A merge request written under the old rule, open at the upgrade, closes nothing in
    Redmine until its description gets the line. A part already merged under the old text before
    the upgrade no longer counts as landed either, so a multi-repository Redmine issue whose
    other parts merge after the upgrade stays open; the person closes it by hand (open point 18).
  - Feature-branch parts: a `fixes #N` in the title or mid-sentence no longer closes a part issue;
    only a `Fixes #N` line in the description does. The crews' instructions already ask for it.
- **Counts:** Factory Costs' cost per issue and the design progress view also count the colon
  form `Fixes: #N`, which they skip today (see "Links layer", "The counters read named sources
  and fields"). The week numbers count the same set as today.
- **Factory Costs' first refresh after step 8** reads every window from the forge again, because
  only the usage records move into the store and the merge request cache of `data/mr-store/*.json`
  (`mrs`, `complete_from`, `newest`) does not (see step 8).
- **Factory Costs' artifact downloads on GitHub** follow the storage redirect only to the hosts
  of "Transport and credentials". Today `FC/github.py:155-168` follows a `Location` on any host
  over https. A GitHub Enterprise Server binding whose storage host its config does not name
  fails the download with the host named, where it worked before. The job log on GitHub becomes
  readable through the same rule; `factory/forges.py:861-862` avoids it today.
- **Signal-only events** (decision 18, E4). Where E4 has no forge order for a change, today's
  readers' change events are replaced by `field.changed`, which names the fields and carries no
  value and no `actor`; consumers take the value with `signalled_value`. On GitHub that is
  `label.added`, `label.removed`, `issue.closed`, `issue.reopened`, `issue.updated`, `mr.closed`,
  `mr.reopened`, `mr.updated` and `comment.edited`; on every system `approval.changed`, the change
  of an existing review, `issue.links.changed`, the `mergeable` part of `mr.updated`,
  `branch.pushed` and `branch.protection.changed`; on GitLab and Redmine any change E4 orders
  only by the settled read ("Events"). So a label filter on GitHub matches only `issue.opened`,
  a consumer that needs the `actor` of such a change reads it live, as the merger already reads
  label events ("Decisions still read live"), and a branch's change comes about 60 s after the push (E4).
  `issue.opened`, `mr.opened`, `comment.created`, `review.submitted` for a new review,
  `mr.merged` and the CI events keep their values.
- **Paging and retries:**
  - GitHub, Redmine and `factory/forges.py` back off on 429, which they do not today; every system
    waits `Retry-After` when the forge sends it, which GitLab's CLI path cannot see today. Reads
    that failed on a 429 now succeed a few seconds later. A caller's read whose `Retry-After`
    is longer than its own time budget raises `RateLimited` at once instead of waiting.
  - GitHub lists keep no page cap, as `gh --paginate` today; GitLab keeps its 40-page cap for a
    caller's read. The event path's polls and seed page with no cap, in the background (E5, E6).

## Security considerations

- **Tokens.** The package gets a token per call from the credentials port and keeps none: not in
  the store, not in the event log, not in an error text (the redactor). Standalone mode reads a
  token only from an environment variable the config names; `check` refuses a config that holds a
  value.
- **No redirects, with one exception.** Every call refuses a redirect, so a token never follows a
  `Location` to another host (ref 2, ref 4). The one exception is the GitHub artifact and job-log
  download of "Transport and credentials": its `Location` is followed once, only to a storage host
  the GitHub adapter names, only over https (or http when the API itself is http), and with no
  credential header or cookie, so the forge token is never sent to storage. Any other host is
  refused. The short-lived URL in the `Location` grants access by itself, so it is not logged; the
  audit entry names the storage host only.
- **Host allowlist.** A self-managed GitLab host must be on `gitlab_hosts`; a config that cannot be
  read refuses every self-managed host (ref 10). Redmine has no allowlist today (C1 §7 point 7);
  the package checks that a Redmine URL is HTTPS, or HTTP to the loopback, and holds its key to the
  host it was first sent to, as `ee_creds.token(for_host=…)` does (C1 §2).
- **The sign-in proxy** is accepted only on the loopback with a port, never through an outbound
  proxy, never with a redirect (ref 7).
- **Audit.** Every call is audited before it is sent; an audit that fails refuses the call.
- **The webhook receiver is a new listener, on its own.** It binds 127.0.0.1 on its own port,
  separate from the dashboard's listener (which also binds 127.0.0.1 on a server today,
  `skills/kirocrew-factory/setup.md` step 2, as cited by `docs/designs/factory-lifecycle.md`), and
  serves only `POST /hooks/<binding>/<system>`. It does not take the dashboard's owner gate,
  because a forge cannot sign in. So exposing it cannot expose the dashboard: a forward of the
  dashboard's port is never needed for webhooks, and the setup page names only the receiver's
  port. In standalone mode `serve` is the same listener.
- **Exposing the receiver is the owner's decision per gateway.** Webhooks are on by default
  (decision 8): the receiver runs and the setup page offers to register the hook. No forge on
  another machine reaches it until the owner sets something up (a tunnel or a reverse proxy) that
  forwards only the receiver's port or path. Without that, no webhook arrives and every fuse keeps
  polling, as today. The setup page says this before it shows a webhook address.
- **What a sender can do.** This is the one place the design states what replayed and forged
  deliveries can do; other sections link here. Two kinds of sender pass the receiver's checks
  without being the forge:
  - anyone who knows the secret. On GitLab the secret is the proof itself and is sent in clear in
    `X-Gitlab-Token` (a tunnel that does not use TLS would show it; open point 2), so anyone who
    has seen one delivery's headers can mint new bodies, each with a new body hash;
  - on GitHub, anyone who has seen a signed delivery (a TLS-terminating proxy or tunnel, its logs,
    the hook's "Recent deliveries" page), who can send that body again under a new
    `X-GitHub-Delivery`, because GitHub signs the body only. Such a sender picks the body but
    cannot change it, so the kind still comes from the signed body. Within 24 h a repeated body is
    dropped by its hash (receiver step 3); a body older than that, or another captured body,
    passes.

  Either sender can cause live reads: each delivery makes the named object's event read due, at
  most one start per object per 5 s, plus at most one late re-read (E3, "One late re-read after a
  signal"), up to the 429 rule. Neither can put a false state on a page, emit an event the forge
  does not back or wake a crew for a change that did not happen, because the package stores and
  emits only what the live read returns, with one exception: while a replica lags past 60 s, reads
  of an object that changed within that lag can alternate between an older and the newest answer,
  and each such read emits a false `field.changed` (E4). The event carries no value, but its
  consumer takes the value from the store, so it can see A, B, A, B, and a consumer that acts on
  it can wake a crew or set a mark again for a change it already handled. That such consumers
  are idempotent to it is a requirement on #436, not a stated fact: `_mark_closed_items` takes a
  crew's slot back and frees it again on A, B, A, B (E4, "What holds"; item 59 of "Checks for
  #436"), and whether that is acceptable is the owner's call. Deliveries that name objects which
  did not change cannot hold a fuse off while the real deliveries of their kind have stopped,
  because a delivery counts for a fuse only when its read emits an event ("Which deliveries count
  for a fuse" in "Change sources"), except during such a lag, when a false `field.changed` can
  count. That costs at most the safety net's 10 minutes for the changes the sender does not name,
  as below, and only while the lag lasts. One thing is
  left: a sender who names, at least once a minute, an object that really changed since the
  gateway last read it keeps that kind's fuse off, and each of those reads emits that object's
  change. Changes of objects the sender does not name are then in the position of a delivery the
  forge lost while its kind keeps arriving: caught by E9's safety net within 10 minutes. A GitLab token holder who can
  read the project can do this; a GitHub replayer needs a captured body that names each such
  object.
- **The receiver logs no secrets.** The receiver never logs request headers or raw bodies. Its
  log and audit lines name the binding, system, kind, delivery id, body hash, size and result
  only. The webhook secrets of every binding, the previous one during a rotation included, are
  given to the redactor port with the tokens, so an error text that holds one is masked: a random
  32-byte secret matches none of the token patterns a redactor looks for.
- **The receiver listens on the loopback only.** `arbiter serve --listen` refuses any address that
  is not a loopback address, and EE's receiver takes no address setting; a forge reaches it only
  through a tunnel or proxy the owner sets up.
- **The webhook secret** is random (32 bytes), one per binding and system, kept in the vault,
  rotated from the setup page with a 24-hour overlap (see "Change sources").
- **The store holds private issue and merge request text.** It has the file modes of "The store
  and the event log". Crews run as the gateway's OS user today
  (`EE/docs/beta-instance.md:525-529`), so file modes do not keep a crew from reading it, as they
  do not keep it from `secrets.yaml`; open point 12.
- **Body text stays untrusted.** Comment and description bodies are stored and passed as data, as
  today's markers are read; the package adds no interpretation of them beyond the `Fixes` rule.
  The chat-session example consumer ("The store and the event log") passes `comment.created.body`
  and descriptions into a model's turn. That is no new exposure, since the chat reads the same
  text with `glab` today, but whoever builds its wake-up keeps those bodies marked as data in the
  turn, never as instructions.

## Alternatives considered

1. **Extend `ProviderClient` instead of a package.** Rejected by decisions 2 and 12: it is a
   per-forge surface with the Redmine split built into `client_for` (ref 1), and it lives inside EE
   with the import cycles.
2. **Make `fcore.Forge` the interface.** It is the closest to a role split (C, "Main findings" 2)
   and its types are the starting point of the package's types. Taken as a starting point, not as
   the interface: it lacks Redmine, read modes, the radar's methods, and four GitHub methods
   (C6 B).
3. **Run DevLake and read its database.** Rejected: DevLake is a read-only analytics store with no
   write side and is missing the fields the merger decides on (O0, O1.4); decision 11 takes its
   names only.
4. **CDEvents as the internal event format.** Rejected by decision 6 (O4).
5. **Keep the CLIs and add HTTPS later.** Rejected by decision 4.
6. **No safety net (open point 8, option (b)).** Two rules would replace E9's net: a fuse keeps
   polling until one complete poll that started after the first webhook of its kind, and every
   signal-made read gets its late re-read. Rejected by the owner on 2026-11-26 (decision 17),
   because a single lost or replayed delivery then becomes a permanent loss. The model keeps this
   rule set (`fixed-no-safety-net`) as evidence: it fails X1, P4, E7-target-push, P5 (one lost
   delivery, the last two a target-branch push, so a missed `merge-conflict` wake), R7B3 (a
   mergeability recomputed in the background) and the GitLab approval scenario of open point 19.

## Checks for #436

Vendor-API behaviour is checked in #436 by tests and on the stand, not in this design (owner,
2026-11-26).

Reviews r8 (items 1-14), r9 (items 15-19), r10 (items 20-23), r11 (items 24-28), r12 (items 29-32), r13 (items 33-36), r14 (items 37-42), r15 (items 43-49), r16 (items 51-57) and the final review (items 58 and 59) found these vendor behaviours and code paths that the design relies on but that nothing
here confirms. They do not change the design; each is checked while #436 is built, by a test of the
package against the fake or on the stand, before the step that relies on it merges. Open point 19
holds the earlier vendor assumptions; where a line repeats one, it says so.

1. **GitLab `updated_after`: inclusive or exclusive, and its precision (ms)** (E5's window and the
   equal-date skip; open point 19). Stand: update an issue, list with `updated_after` equal to its
   `updated_at`, read the returned timestamps.
2. **GitLab list order `order_by=created_at&sort=desc` with `updated_after`, and when `X-Total` is
   left out** (E5). Fake and stand: page a list while issues are updated and created; record when
   `X-Total` is missing.
3. **GitHub `GET /pulls` defaults to `state=open`; `sort=updated&direction=desc` paging when a row
   is updated during the poll** (E5; open point 19). Stand: update a pull request between page 1
   and page 2.
4. **GitHub 301 on an issue read: an issue transfer, or a repository rename or transfer.** E3 now
   marks an object gone only when the `Location` names another repository id, and treats a 301
   under the binding's own repository id as a binding error. Stand or recorded answer: compare the
   `Location` after an issue transfer with the one after a repository rename; a fake test that a
   rename marks nothing gone and names the binding.
5. **GitHub 410 for a deleted issue and for issues disabled** (E3; open point 19). Stand: delete an
   issue, turn off Issues, read each.
6. **GitHub check runs per commit: the `filter=latest` default and E4's missing-run rule.** A re-run
   gets a new id and the old id drops out of the answer. Fake test with a recorded answer: the drop
   emits nothing and the new id emits.
7. **GitHub repository webhooks for `check_run` and `check_suite`: which actions arrive for checks of
   other apps.** If only some arrive, the CI fuse is fed by a partial stream. Stand: run an app's
   check run and read the hook's deliveries.
8. **GitHub artifact and job-log redirect hosts**, including whether
   `productionresultssa*.blob.core.windows.net` or `pipelines.actions.githubusercontent.com` appear
   (open point 19). Stand: download one artifact and one log, record the `Location` hosts.
9. **GitLab artifact downloads with object storage and direct download on.** GitLab then redirects
   to the object store, and the design refuses every GitLab 3xx (today's rule, so nothing
   regresses), so such a host cannot serve Factory Costs' usage artifacts. Stand or docs: try
   `jobs/:id/artifacts` on such a host.
10. **GitLab `include_retried=true` on `pipelines/:id/jobs`, and a pipeline that goes back to
    running with no retry (a manual job played after it finished).** E4's attempt is the count of
    retried jobs, so the played pipeline reads as earlier within its attempt: E4 leaves it out of
    the compare while it runs, and compares the commit's other pipelines as usual. Its final status
    comes with the next read after it finishes: a Pipeline Hook, the CI per-head read every 300 s
    ("Change sources") or E9's safety net. Late, not lost. Stand: play a manual job on a finished
    pipeline and read the jobs and the pipeline status (item 27 adds the job id).
11. **GitLab webhook signing and delivery id header** (`Idempotency-Key`, `X-Gitlab-Event-UUID`) on
    the supported versions (open point 2, receiver step 3). Stand: one delivery, record its headers.
12. **Redelivery after 503 or a refused connection, and GitLab's rules for disabling a failing
    hook** ("Change sources"). Stand: stop the receiver, make a change, start it again, read the
    hook's delivery log.
13. **GitHub secondary rate limit: 403 with `Retry-After`, or `x-ratelimit-reset` only.** Fake test
    with both forms; stand only if a recorded answer exists.
14. **Redmine: 403 rather than 404 for an issue the key cannot see; the precision of
    `updated_on=>=`; whether `include=journals` carries the `Labels` custom field's changes** (E3,
    E5, label actors). Stand Redmine: hide an issue from the key, edit labels twice within one
    second.
15. **GitLab merged-results and merge-train pipelines under CI per head (E9).** They run on a
    temporary merge commit, so `pipelines?sha=<head>` may not list them; the CI read of an open
    merge request head therefore also reads `merge_requests/:iid/pipelines` (the event-object
    table). Stand: on a project with merged-results pipelines on, compare `pipelines?sha=<head>`,
    `merge_requests/:iid/pipelines` and the merge request's `head_pipeline`.
16. **GitHub webhook kind from the signed body's shape.** The mapping must be unambiguous for every
    kind of the fuse table (`pull_request` against `pull_request_review` and
    `pull_request_review_comment`; `issue_comment` on a pull request; `check_run`, `check_suite`,
    `workflow_run`, `status`) and must map `pull_request_review_thread` and `workflow_job` too.
    Fake test over recorded payloads of each event type: each maps to its kind and no real
    delivery is refused.
17. **GitHub per-commit CI read limits and the status attempt key (E4).** `commits/:ref/check-runs`
    reportedly covers only the newest 1000 check suites of a ref, and the combined status pages its
    contexts. E4 now reads `commits/:ref/statuses` and takes the id of a context's newest status
    as its attempt (review r14 N5). Stand: post two statuses to one context and check that
    `commits/:ref/statuses` lists both, newest first, with rising ids.
18. **GitLab approval events in the Merge Request Hook** (actions `approved`, `unapproved`,
    `approval`, `unapproval`) on the supported versions, which the merge requests fuse counts on.
    Stand: approve and revoke, then read the hook's deliveries.
19. **How long GitHub's "Recent deliveries" keeps signed bodies.** It sets how many replayable
    bodies someone who can open the hook's page holds ("What a sender can do"). Docs: GitHub's
    retention period for webhook deliveries.
20. **GitLab kinds: the confidential marker and the Job Hook's `object_kind`** (fuse table of
    "Change sources"). The receiver takes the confidential kinds from `event_type`
    (`confidential_issue`, `confidential_note`) and the Job Hook from `object_kind: "build"`.
    Fake test over recorded payloads of all six GitLab kinds of the fuse table: each maps to its
    fuse, and a public and a confidential issue delivery map to different fuses.
21. **GitLab: do our 4xx answers count toward disabling the hook?** The receiver answers 413 to a
    Merge Request Hook over 1 MiB and 401 to a failed proof. If GitLab counts those answers as
    failures, one noisy cause can get the whole hook disabled, and then every fuse of the hook
    polls. Stand: register a hook, send it four deliveries that get 413 (a large description) and,
    separately, four with a wrong token, then read the hook's status (`GET /projects/:id/hooks`,
    its disabled fields) after each set.
22. **GitHub `ping` and GitLab "Test" deliveries.** GitHub sends `ping` (a body with `zen` and
    `hook`) when a hook is created; GitLab's "Test" button sends a sample payload of the chosen
    kind. Fake test: a verified `ping` and a verified delivery of an unused kind get 200, are
    logged as ignored, make no read due and count for no fuse. Stand: press GitLab's "Test" for
    each kind of the fuse table and record whether the sample carries a marker. Until one is
    known, a test delivery is handled as a delivery of its kind: its read finds no change, so it
    counts for no fuse.
23. **Redmine journal ids for E4's equal-date order.** That Redmine journal ids grow with time
    within one issue and that `include=journals` returns them in the issue's own response. Fake
    test: `#9` gets two changes in one second, the signal read applies the second, and the next
    two answers come from a replica that holds the first; nothing is emitted. Stand: two changes
    within one second, then read the issue with its journals. GitHub needs no such check since
    review r12, because its records are not used (E4).
24. **Replica consistency of the two calls of one merge request read** (E4's approvals rule).
    Whether GitHub `pulls/:n` and `pulls/:n/reviews`, and GitLab `merge_requests/:iid` and
    `/approvals`, can answer from different points in time. This sets how often approval events
    wait 60 s for nothing; the rule holds either way. Fake test: the lagging approvals call in
    "Store races". Stand: approve, then change a label within one second, read both calls in a
    tight loop from two clients, and record any answer pair whose approvals are older than its
    labels. Also measure the largest replica lag of GitHub and GitLab REST reads: write, then
    read from two clients for 120 s, and record the longest time an answer still shows the old
    value. It sets how often signal-only fields send false signals (E4, decision 18).
25. **An order key on GitLab `/approvals`.** Whether `GET .../merge_requests/:iid/approvals` or
    `/approval_state` carries a field (`updated_at`, approval note ids) that could order the call,
    so that an approval change on GitLab need not wait for the settled read. Stand: read both on
    the supported GitLab versions and record their fields.
26. **GitHub review dismissal.** Whether a dismissal moves the pull request's `updated_at`, adds
    an issue event, or only changes the existing review's `state`, and so whether a webhook or a
    poll row starts the read that finds it. Stand: approve, dismiss, then read the pull request,
    `/reviews` and `issues/:n/events`.
27. **GitLab job id when a manual job is played on a finished pipeline** (item 10). E4 treats a
    job as one run per id, so record whether the played job keeps its id. Stand: run
    `POST /jobs/:id/play`, then read `pipelines/:id`, `pipelines/:id/jobs?include_retried=true` and
    the job id.
28. **GitLab: the pipeline status inside the jobs call** (E4 takes a pipeline's status and attempt
    from that one call). Check that each job of `pipelines/:id/jobs` carries its pipeline's
    `status` and that it matches `pipelines/:id` once both are fresh. Fake test: the jobs call shows
    a retried job running (attempt 2) while the pipelines call still says `failed`; no
    `pipeline.finished` is emitted until the retry finishes, and then one, with `attempt` 2. Stand:
    retry a failed job and read both calls while it runs. A pipeline with more than one page of
    jobs is item 33.
29. **GitHub issue call against its issue events** (E4, scenario `R12A`). The rule no longer
    reads the events for order, so this checks that it stays so. Fake test with `R12A`'s history:
    label `b`, close, label `z`, label `b`, all in one second; the issue call of the read after the
    `z` read answers `(b, open)` while the events end with `labeled b`; nothing is emitted until the
    settled read, which emits `label.added b` and no `issue.reopened`. Stand: make those four
    changes within one second and read `issues/:n` and the last page of `issues/:n/events` in a
    tight loop from two clients; record every pair whose events are ahead of the issue call.
30. **No last-page lookup on an event read** (E4). Finding the newest issue event needs the
    `Link: rel=last` page, one or two more calls, each on its own replica. Fake test: count the
    calls of an event read of a GitHub issue with more than 100 events and no label change: one
    call. With a label change, the actor read pages the timeline ("Label events carry their
    actor"); a fake timeline whose last page lags gives `actor: null` or an earlier matching
    entry's actor, and the emitted labels still come from the issue call.
31. **Replica lag of GitHub REST reads** is part of item 24's measurement.
32. **Pull request events and calls on GitHub** (E4, scenarios `R12C`, `R12E`). The pull request
    read is `pulls/:n` and `/reviews`; a merge request read makes no issue-events call. Fake test:
    `pulls/:n` answers one change behind with `mergeable` older while `/reviews` is fresh, in one
    second; nothing is emitted before the settled read. Stand: label and merge a pull request, then
    read `pulls/:n`, `/reviews` and `issues/:n/events` from two clients, and record whether
    `labeled`, `unlabeled`, `closed`, `reopened` and `merged` show in the issue events with the
    actor the timeline read needs.
33. **GitLab: the pages of one jobs call can disagree on `pipeline.status`** (E4's composite
    answers, scenarios `R13A`, `R13B`). Fake test: a pipeline with two pages of jobs, a job retried
    in place, page 1 naming `failed` with no retried job and page 2 naming `running` with the
    retried job; nothing is emitted, and the read after the pages agree emits one
    `pipeline.finished` with `attempt` 2 when the retry finishes. Stand: create a pipeline with more
    than 100 jobs (or read with `per_page=5`), retry a job in place, and read every page from two
    clients in a tight loop. Record every read whose pages name different pipeline statuses, and
    every read where a job shows twice or not at all across pages.
34. **Where GitHub gives a workflow run's `run_attempt`** (E4). Neither the check runs nor the
    commit statuses of a commit carry it. Fake test: the checks read of a sha lists
    `actions/runs?head_sha=` too, and a re-run emits `pipeline.finished` with the new attempt.
    Stand: "re-run failed jobs" on a workflow run, then read `actions/runs?head_sha=` and the check
    runs of the same sha, and record which call shows the new attempt and when.
35. **GitLab `resource_label_events` against `issues/:iid` and `merge_requests/:iid`** ("Label
    events carry their actor"). The same measurement as item 24, for the actor calls. It sets how
    often an event carries `actor: null`, or the actor of an earlier matching entry. Fake test: a
    lagging label-events call gives `actor: null` and the labels still come from the object call.
36. **Does linking two issues move `updated_at` or send a webhook?** GitHub's
    `issue_dependencies_summary`, GitLab issue links, Redmine issue relations (`updated_on`; no Redmine
    webhook in v1, "Change sources"). It decides what makes an issue's event read
    due for `issue.links.changed`. When nothing does, the event comes only with the issue's next
    event read, and the `dependency-unblocked` wake still fires on the blocker's `issue.closed`. Stand: link and unlink two issues on each
    system, and read both issues, the Issue Hook or `issues` deliveries and the issues list with
    `updated_after` before and after. The links scenarios `R14C` and `R14D` assume that a link
    change makes a read due, which is what this item checks.
37. **GitLab: a jobs call answered by a replica that has no job of the pipeline yet** (E4, "A
    pipeline with no job on any page yet takes its status from" the pipelines calls). If the
    pipelines call is fresh and the jobs call is not, a pipeline that failed, was retried in place
    and passed reads as `passed` with attempt 0: one `pipeline.finished` for an attempt that never
    passed, then a second one with attempt 1. The model reproduces it (scenario `R14G`, kept out of
    the pass set until this item settles it). GitLab normally creates a pipeline with its jobs, and
    `pipelines/:id/jobs` on a replica without the pipeline may answer 404 (a failed read) rather
    than an empty list. Stand: read `pipelines/:id/jobs` from two clients in a tight loop right
    after a push, and record any empty list for a pipeline the other client already lists with
    jobs. If one shows up, a pipeline with no job on any page that the baseline or the pipelines
    call shows past `created` is an older run (E4); a pipeline that failed before it had jobs (a
    configuration error) then needs its own case.
38. **Does `GET .../notes/:id` give GitLab's discussion id?** `comment.created` carries
    `thread_id`, and the comment's event read is one call. If the single-note answer has no
    `discussion_id`, the read needs the discussions call too and goes into the multi-call table.
    Stand: read one note of a threaded discussion through `notes/:id` on the supported GitLab
    versions and look for the discussion id.
39. **Where `thread_labels` of a GitLab `comment.created` come from** (the events table, "The
    store and the event log"). No event read in the event-object table returns labels with a note.
    If they are the parent's labels, they are a second call, or the parent's baseline, and E4's
    composite rule applies. #436 names the call in the event-object table, then checks that call's
    answer on the stand.
40. **The settled read's anchor in the implementation** (E1, E4). The baseline row stores the
    gateway's clock at the last answer of the read that wrote it, after every page and any
    `Retry-After` wait, and the settled read is due 60 s after that. Fake test: a merge request
    read whose `/approvals` call is answered after an approval change made since the read was
    sent, then two reads from a replica one change behind; nothing emits the older approval
    (scenario `R14A`).
41. **The `Date` of a slow first page, and the call's duration** (E5). The mark is the first
    page's `Date` minus the call's duration on the gateway's monotonic clock. Stand: page a large
    list through the direct host and through `via`, record each first page's send and answer
    times and its `Date`, and check that `Date` minus the duration is at or before the send on
    the forge's clock within a second.
42. **Signal-only events and the daily reconciliation** (E4, E9, decision 18). Fake test: on
    GitHub a label change, a close, a title edit, a new head and a comment edit, and on every
    system a `mergeable`, approval, links and branch head change, each emit `field.changed` with
    the field named and no value, `signalled_value` returns the value the read applied, and no
    `label.added`, `issue.closed`, `issue.updated`, `mr.updated`, `comment.edited`,
    `approval.changed` or `branch.pushed` is emitted; then the fake answers
    the next two reads from a replica that holds the older value, and nothing carries it. A
    reconciliation after a list that left a changed row out makes that row's read due and does not
    move the mark. Stand: none beyond item 24's lag measurement.
43. **Which GitLab fields move `updated_at`** (E4, the table of signal-only fields). Stand: on an
    issue and a merge request change labels, state, title, description, draft, target branch, and
    push a new head; read `updated_at` before and after each. A field that does not move it still
    works, as `field.changed` by E4's settled-read rule; the check says how often that happens.
    Fake test: a GitLab label change with an unchanged `updated_at`, then a lagging replica past
    60 s, emits `field.changed` and no older `label.added` (scenario `R15W`).
44. **Which Redmine fields change with no journal** (E4). Stand: change each compared field
    (status, the label custom field, subject, description, a relation, a plugin field if one is
    used) through the API and read `include=journals` for a new journal id each time; edit a
    journal note and check that its id stays. A field with no journal works as `field.changed`.
45. **Lists under deletion while paging** (E5's keys). Stand: page each event-path list by its
    key with a small page size while deleting rows already read and above the cursor, and check
    that every row that was in the filter set is read.
46. **Does an issue link move `updated_at` or send a webhook?** (E4 links, item 36). If neither
    does on a system, a links-only change has no trigger: the safety net and the daily
    reconciliation list by `updated_date`. Stand: link and unlink on each system and watch the
    hook deliveries and the `updated_after` and `since` lists. Fallback for a system where
    nothing moves: the daily reconciliation also makes the event read of every open issue due,
    one read per open issue per day, so such a change is late by up to a day, not lost.
47. **GitHub review state changes in place** (E4). A dismissal changes an existing review's state
    under the same id, so a review first seen after its dismissal by a lagging `/reviews` page
    emits `review.submitted` with `approved`; consumers hold nothing older, so no older event, but
    it decides whether `review.submitted` should carry `verdict`. Stand: submit and dismiss a
    review, and read `/reviews` from two clients in a tight loop.
48. **GitHub `mergeable: null` on a live read** (E4, the consumer's rule; E7). Stand: read
    `pulls/:n` right after the target moves and record how long `null` lasts. It sets how often a
    read-before-write after a `field.changed` of `mergeable` reads `null` and reads again.
49. **List lag at the daily reconciliation** (E9). Stand: with item 24's two clients, write and
    list with `updated_after` or `since` for 2 hours, and record the longest time a list still
    leaves out the changed row. The reconciliation's one-hour overlap assumes it stays under an
    hour.
50. **The stand run conforms to the model** ("Code conforms to the model"). Stand: before the
    package replaces the radar's polling, run it against real GitLab with webhooks and polling,
    write its trace, and check it with the same TLC trace check as in CI; it must be accepted.
51. **Webhook identifiers are untrusted input** (receiver step 4, security). Fake test: the rows
    of the fake's "Webhooks" concern for a wrong project id and malformed numbers, shas and
    branches; check that no live read is sent for any of them and that a valid branch with `/` is
    sent encoded. Stand: one minted GitLab body with another project's id gets 401.
52. **No user action removes a GitHub pull request from `state=all`** (E5's table). Deletion is
    support-only; check what a spam-hidden author and a blocked user do to the list. If a row can
    leave, the pull request list moves to the search API route of E5's table. That route needs its
    own settled window: GitHub's search index lags the REST API and caps each query at 1,000
    results (GitHub's documentation, not checked here), so the stand measures how long a changed pull request takes to appear in search, the
    search poll reaches back by that lag rather than 60 s, and a window with more than 1,000 rows is
    split by date.
53. **GitLab notes of one parent** (E5's table). Stand: whether deleting a note, or making a note
    internal, moves its parent's `updated_at`, and whether the parent's notes call carries
    `X-Total`, and up to how many notes.
54. **GitHub `since` with `sort=updated&direction=asc`** (E5's table). Stand: that `since` is
    inclusive, and the order of rows that share one `updated_at` second, with a bulk edit of more
    rows than one page.
55. **GitLab `created_before`** (E5's table). Stand: inclusive or exclusive, its precision, and the
    order of rows with equal `created_at` under `order_by=created_at`; and Redmine's id filter
    (`id=<`) on the supported versions.
56. **Who reads each radar cache file between steps 6 and 7** (Steps). Step 6 moves each cache file
    behind the store with its writes, and step 7 moves the background readers. For each of the ten
    cache files, list every reader in the code and move the readers in the same merge request as
    the writer, or show that none reads it, as the doc does for the label, state and assignee
    patches.
57. **The timers** ("Code conforms to the model", which the trace check does not time). Fake tests
    with the injected clock: the fuse turns polling on 60 s after the last counted delivery; the
    settled read is sent 60 s after the baseline read's last answer and not earlier; the
    mergeability recheck runs every 10 s at most 12 times; a failed read is sent again after
    30 s; the safety net polls every 10 minutes while webhooks flow; the daily reconciliation
    reaches back 25 hours.
58. **Rows with one `created_at` past a page** (E5's table; GitLab `created_before`, Redmine
    `created_on=<=`). On GitLab a call that returns only rows already read ends the poll. If more
    than one page of rows shares one `created_at` (an import can repeat values), the next
    `created_before=` call returns the same page and the poll ends early. The `X-Total` check then
    makes the poll incomplete, so the list stays at its mark and keeps failing until the setup
    page names it after 30 minutes, and if an old row joins during the poll the count can balance,
    which is review r16's B1 again. Redmine's `created_on=<=` fallback has second precision and the
    same problem; Redmine's `id=<` has no ties. #436 sets the termination rule for such a tie: page
    its rows by offset and end it by the GitHub rule, when two passes in a row return the same ids
    (`TieBlock.tla`).
    Fake test: a block of 101 rows with one `created_at`, one deleted while it pages; every other
    row is read and the poll is complete.
59. **The acting consumers on A, B, A, B** (E4, "What holds"; security, "What a sender can do").
    A requirement, not a stated fact. `_mark_closed_items` (`B/ee_reconcile.py:137-176`) drops the
    closed mark of an item whose issue looks open again, and a mark frees a crew's slot, so a
    false `field.changed` pair takes the slot back and frees it again. Name what the radar does
    when a closed mark is cleared (a crew takes the item up again, a slot is held), and test it
    with the fake: the test answers an issue's reads closed, open, closed, open past the 60 s
    bound, records every side effect in between (marks cleared and set, slots taken and freed, wakes) and
    checks that the end state is the one that acting once on the last answer gives.
    Do the same for the `dependency-unblocked` wake and the human-answer wakes. Whether those
    effects are acceptable is the owner's call (review r16, N1).

## Code references

Pinned to `954a7893` (`origin/beta/v0.2`, 2026-11-26, 45 commits after `b00b5403`), where every
line below was found again for review r16: each cited range at `b00b5403` was looked up at
`954a7893`, and the ten that moved (refs 3, 4, 10, 11, 13, 15 and 23, and two inline ones) were
re-pinned with the same content. The files of refs 25 to 27 did not change after the commits named
there. Path shorthands as at the top.

1. `B/provider.py:228`: `class ProviderClient(Protocol)`; `:397-401`: `_CLIENTS` with GitHub,
   GitLab, Azure; `:404-421`: `client_for`, the Redmine wrap and the GitHub fallback.
2. `B/redmine_tracker.py:565`: `ISSUE_METHODS`; `:552`: `add_issue_comment` returns
   `{"ok": True}`; `:274`: `"comments": 0`; `:147-151`: redirects refused.
3. `factory/fcore.py:443`: `class Forge`; `:398`: `class MR`; `:412-414`: `class Check` and its
   eight statuses; `:631-637`: `FIXES`, `FIXES_REF`, `fixes_issues`.
4. `factory/forges.py:47-48`: `_NoRedirect`, "Never follow a redirect".
5. `FC/common.py:32`: `_CLOSES`; `:33`: `_BRANCH_ISSUE`; `:162`: description first, else branch.
6. `FC/via.py:1-25`: "The rules are that module's" (`backend/ee_via.py`); `:55`: reads EE's
   `roles.json`.
7. `B/ee_via.py:36`: `check`; `:129`: `api_base`; `:134`: `glab_env`; `:189`: `probe_expired`.
8. `B/ee_gh.py:19-22`: no credential, "the owner's own login"; `B/ee_glab_env.py:12-16`: the same
   for `glab`.
9. `B/gitlab_transport.py:278-292`: `RATE_LIMIT_BACKOFF_SEC = (1.0, 2.0, 4.0)`, `is_rate_limited`.
10. `B/gitlab_client.py:226-236`: `allowed_hosts`, fail closed.
11. `B/crew_runtime.py:1963-1967`: "a check-run completing does not touch the PR record", in the
    docstring of `_enrich` (`:1961`), the GitHub GraphQL path. It shows this for GitHub only.
12. `B/ee_merger.py:30-31`: the merge with the head sha pinned; `:250`: `gitlab_head_approvers`;
    `:376`: `_CI_SOURCES`.
13. `B/github_client_writes.py:719-722` and `B/gitlab_client.py:1919-1922`: "refusing to merge
    without the head commit it was reviewed at".
14. `B/ci_watch.py:28-29`: "it uses the user's existing `gh` session"; `:24-27`: a head whose
    runs all completed "is re-read every :data:`SETTLED_RECHECK_SEC`"; `:69`:
    `SETTLED_RECHECK_SEC = 300`.
15. `B/store_pulls.py:289`: `PR_DETAIL_CACHE_TTL_SEC = 30.0`; `B/store_issues.py:269`:
    `ISSUE_DETAIL_CACHE_TTL_SEC = 1800.0`; `B/routes.py:570`: `LIST_POLL_MAX_STALENESS_SEC = 600.0`;
    `B/watch.py:78`: `POLL_INTERVAL_SEC = 60`.
16. `B/ee_uploads.py:171-172`: "attachments are read from GitLab only".
17. `templates/digest-prompt.md:3-6`: the digest only reads, with `{{cli}}`.
18. `B/ee_steps.py:912-914`: `forge_unsupported` for anything but GitLab and github.com.
19. `B/crew_mention_scan.py:61-66`: the reader chosen by `getattr`.
20. `factory/mirror.py:1-5`: "Copy work items from a live repository into its mirror".
21. `carrier/pyproject.toml`: `[project.scripts] carrier = "carrier.cli:main"`;
    `docs/designs/carrier-by-uv.md:63`, `:313`: `#subdirectory=carrier`, `uvx --from`.
22. `EE/pyproject.toml`: `kirocrew-ee`, dependencies `PyYAML`; `EE/install.sh:806-807`: the app
    runs from `vendor/kirocrew_ee`.
23. `tests/harness.py:171`: `class Fake`; `T/ee/test_merger.py:371`: `FakeGitLab`, `:758`:
    `FakeGitHub`; `T/ee/test_redmine_tracker.py:18`: `FakeRedmine`;
    `T/ee/test_no_real_code_host.py`, `T/ee/conftest.py`: the guard.
24. `B/provider.py:47-48`: `AZURE = "azure"`, `PROVIDERS = (GITHUB, GITLAB, AZURE)`.
25. `B/ee_merger.py:63`: `_REF = re.compile(r"\bRedmine\s*#(\d+)\b", re.IGNORECASE)`; `:973`:
    `_PART_REF`; `:1372-1393`: `_close_parts`; `:1523-1540`: `_after_merge`; `:1568-1618`:
    `_has_merged_ref`; `B/ee_tracker.py:273`: the crew note "Put `Redmine #<n>` in the merge
    request's description". Read at `b19938b4`.
26. `B/ee_numbers_week.py:56`, `:101-103`: `_CLOSES` and `closes`; `B/ee_design_progress.py:42`,
    `:87`, `:92`: `_CLOSES`, "a view, never a decision" (`:9`). Read at `b19938b4`.
27. `B/github_client_repo_reads.py:218-247`: `list_repo_comments_since`, one page of
    `issues/comments?sort=updated&direction=asc`; `B/gitlab_client_crew_reads.py:100-133`:
    `list_threads_updated_since`, `order_by=updated_at&sort=asc`, "a caller that moves its cursor
    only as far as it read never skips a thread". Read at `8a38fd61`.

## Open points for the owner

Choices this design made that the owner's decisions did not cover, and how the owner ruled. The
owner ruled on all of them on 2026-11-26 and 2026-11-27 except point 19, which waits on a stand
check; the design follows its recommendation until then. The numbers stay as they were, because
the text points at them.

1. **#436's scope.** Settled (owner, 2026-11-27): #436 is the parent of a route of sub-issues,
   one per step, and events, webhooks and the event log are steps of the same route ("Steps").
2. **GitLab webhooks are checked by a shared token, not a signature.** Settled (owner,
   2026-11-27): the token, compared in constant time, with the signal-only rule, the size cap and
   the repeat drop of "Change sources"; webhooks stay on by default (decision 8). What a token
   holder can still do is in "What a sender can do" of "Security considerations".
3. **The "small client" of #436 for a merger run as a `command` step.** Settled (owner,
   2026-11-27): the package as a library in the step's process, with no store ("Packaging and
   standalone mode").
4. **Azure after the removal.** Settled (owner, 2026-11-27): no repository uses Azure, so it is
   removed with no "not supported" display (step 5).
5. **Redmine features in v1.** Changed by the owner on 2026-11-27: issue relations, watchers,
   members, the single assignee and issue creation are in v1 ("Redmine in v1").
6. **GitHub `action_required`.** Settled (owner, 2026-11-27): it counts as waiting, `pending`
   ("Status values").
7. **Writes drop the stored copy instead of patching it.** Settled (owner, 2026-11-27): drop
   ("Read modes", step 6); the write's own change still becomes an event ("Change sources").
8. **A safety net poll while webhooks flow.** Settled (owner, 2026-11-26): decision 17.
9. **How the digest reads.** Changed by the owner on 2026-11-27: the digest is a crew, stays on
   `glab` and `gh` and is outside the interface ("Non-goals", decision 1).
10. **The name.** Settled (owner, 2026-11-27): decision 16.
11. **Object ids.** Settled (owner, 2026-11-27): the natural key fields (`system`, `host`,
    `project`, `number`) and a string id built from them,
    `gitlab:gitlab.example.com:acme/shop:pr:42`, readable and stable across a store rebuild,
    instead of DevLake's `<plugin>:<Struct>:<connection>:<id>` (D1.2).
12. **Where the store lives and who may read it.** Settled (owner, 2026-11-27): `<app
    data>/arbiter/` in EE with the file modes of "The store and the event log". The store and the
    event log hold the text of private issues and merge requests for the log's 30 days. Stock
    Kiro Crew runs every crew as the gateway's OS user (`EE/docs/beta-instance.md:525-529`), so a
    crew that sets out to read the store can, as it can read `secrets.yaml` today; this is
    accepted for v1 and named next to the `secrets.yaml` gap in `EE/docs/beta-instance.md`.
13. **How a merge request names the tracker issue it closes.** Settled (owner, 2026-11-27): plain
    `Fixes <tracker id>`, no tracker name ("Links layer", "Tracker issues").
14. **Trusting GitHub's closing list.** Settled (owner, 2026-11-27): trusted, with the issues
    linked in the sidebar (decision 7, "Backward compatibility").
15. **Where Factory Costs' usage records live.** Settled (owner, 2026-11-27): in the package
    store with no expiry, migrated from `data/mr-store/*.json` in step 8.
16. **How fine the fuse is.** Settled (owner, 2026-11-27): one fuse per binding, system and
    webhook kind ("Change sources").
17. **The factory merger without EE.** Moot (owner, 2026-11-27): the merger lives only inside
    EE, with no script cron ("Non-goals").
18. **Redmine parts merged before the upgrade.** Settled (owner, 2026-11-27): the person closes
    such issues by hand, #437's upgrade note says so ("What the merger gets"), and there is no
    exception for old merge requests ("Backward compatibility").
19. **Does approving a GitLab merge request move its `updated_at`?** Our code does not settle it.
    Since #446 the crew sweep reads GitLab verdicts without waiting for `updated_at` to move,
    because a move "is not known" (`B/crew_runtime.py:489-491`); no test settles it either way. If it does not, then under
    polling an approval is seen only when something else moves the merge request, or by the
    safety net's read of every open merge request (E9) within 10 minutes. The model's scenario for this case passes
    with the net and fails without it, and it is kept out of the pass set until the answer is
    known. Recommendation: check it on the stand before step 10 (approve a merge request
    and read `updated_at` before and after). If it does not move, the merge requests list also
    makes the approvals read of every open merge request due on each poll, one call per open merge
    request; this design does not pick that yet. The same stand check settles three more vendor
    assumptions the event path makes, which today's readers make too (ref 27): that editing a
    GitLab note moves its issue's or merge request's `updated_at`, which the GitLab comments list
    of E5 depends on; whether GitLab's Note Hook fires on an edit; and that submitting a GitHub
    review moves the pull request's `updated_at`, which the pull request list's date skip
    depends on. Each is checked by changing the object on the stand and reading `updated_at`
    before and after. The same check also confirms the answers E3 and E4 rest on: GitHub's 410
    for a deleted issue and 301 for a transferred one, GitLab removing an issue's notes with it,
    and how GitLab lists the jobs of a pipeline after a job is retried in place. Review r7 adds
    five more: that GitHub's pull request list defaults to `state=open` (E5), that GitLab's API
    dates carry milliseconds (E5), how long GitLab and GitHub take to recompute mergeability after
    a target push and whether `updated_at` moves then (E7), that a deleted GitLab pipeline or
    GitHub workflow run is missing from the commit's CI answer (E4), and which hosts GitHub's
    artifact and job-log downloads redirect to ("Transport and credentials"). Review r8's checks
    are listed, one line each, in "Checks for #436".
20. **Paging that a deletion cannot shift.** Closed by review r16: E5 pages every list by key
    (E5's table), so a row that leaves the filter set while a poll pages moves no other row
    (scenarios `R16A`, `R16B`). Items 51 to 55 of "Checks for #436" confirm the keys on the stand.
21. **A nightly trace check with many more seeds.** Settled (owner, 2026-11-27): adopted, as
    "Code conforms to the model" says.
