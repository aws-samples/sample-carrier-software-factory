# Issue Radar EE — module specs

What Issue Radar EE is and does today, one file per part. These files hold facts only: upstream behaviour we build on, and what our fork does and how it was verified. Anything not built yet is a GitLab issue in this project, labelled with the module it changes.

## What it is

Issue Radar EE is a fork of the built-in Kiro Crew Issue Radar app, packaged as a separately installed third-party app `issue-radar-ee`. The goal is to change it for customers at our own pace, on top of a stable Kiro Crew.

- Current fork: commit `37abc91` (2026-11-07), copied from upstream `main` `4312d22e40` with PR #22123 and the EE changes on top; since then the code lives in this repo and upstream comes in through `sync-upstream.sh` (`UPSTREAM` holds the commit).
- Tests: on 2026-11-07, `run-tests.sh` against `main` + core patch 0001: 3529 passed, 3 skipped. Today `run-tests.sh` runs on the development core (the #17015 branch) and on the stock `CORE` release (`v0.14.0`, no patch); see `packaging.md`, "Source of truth", and `docs/dev-and-test.md`.
- The live check on our test stand ran on the first fork (upstream `main` `2e648a709`, night of 2026-10-22/23); its results are in the module files. The EE features it covers were carried into the current fork. The current fork ran live on 2026-11-07 on a gateway built from the #17015 branch: a crew took an issue on the stand GitLab and opened an MR (`docs/dev-and-test.md`).

## Terms

- **Crew** — an Issue Radar agent session that takes issues from the tracker on its own and carries them to an MR.
- **Forge** — the service that holds code and/or issues: GitHub, GitLab, Azure DevOps.
- **Tracker** — where issues live. Upstream it is always the forge; in EE it can be a separate system (Redmine in the prototype).
- **Watcher** — Issue Radar's background loop with no model; polls the forge about every 60 s.
- **Turn** — one model call of a crew. Turns are what we pay for.
- **Operator** — the human who answers crews, approves and merges from the dashboard.
- **Merger** — the deterministic loop that merges approved MRs (see `merger.md`).

## Modules

| File | Part |
|---|---|
| [packaging.md](packaging.md) | How the fork is built from upstream and installed as an app; the UI bundle. |
| [core-boundary.md](core-boundary.md) | Where the app touches the Kiro Crew core: the core patch, internal imports, version pinning. |
| [identities.md](identities.md) | Forge accounts per role, who an action is recorded as, the "acting as" line. |
| [tracker.md](tracker.md) | Issues in a separate tracker (Redmine) while code and MRs stay on GitLab. |
| [caches.md](caches.md) | The list reconcile, cache age limits, work items closed on the code host, ledger reads. |
| [multi-repo.md](multi-repo.md) | One issue across several repositories; closing after the last merge. |
| [triage.md](triage.md) | The triage crew, scope as a code-level filter, labels a crew may write. |
| [wake.md](wake.md) | When a crew takes a turn: signals, the fallback timer, Wake now; measured latency. |
| [needs-human.md](needs-human.md) | A crew asks a human, the human answers, the crew resumes. |
| [needs-you.md](needs-you.md) | The Overview's list of what waits for the person, and what it reads. |
| [pull-files.md](pull-files.md) | The changed files of a merge request, for the Approve card. |
| [uploads.md](uploads.md) | Files attached on GitLab: pictures shown and files opened on the issue and merge request pages. |
| [merger.md](merger.md) | The deterministic merger and its merge rule. |
| [activity.md](activity.md) | What the gateway's own processes did: the Activity log, its writers, the tab and the door's read. |
| [routes.md](routes.md) | The order of a large task's steps: the route comment, its reader and how it is judged. |
| [ui.md](ui.md) | The dashboard page and what EE adds to it. |
| [config.md](config.md) | The declarative config and its reconcile; the setup API it shares with the setup page. |
| [release.md](release.md) | The release channel a factory gateway reads: the newest version, its sha256, whether the core fits. |
| [agent-operations.md](agent-operations.md) | Every operation on a gateway, who does it, and which rule stops an agent today (the stand's probe, #292). |

A section titled `## v0.1 design` in a module file holds what the v0.1 release
([`../design/v0.1.md`](../design/v0.1.md)) designed; its first lines say which parts
are built. A module file without such a section has no v0.1 design part.
