# Factory Costs

A Kiro Crew app: what each factory task cost in credits, dollars, agent time and waiting time, and whether today's spend is within the budget. Version 0.4.0. It reads two sources:

- **Kiro Crew's own records** on the instance (session logs, crew Issue Radar records, subagent and cron runs): every agent turn the crew, the triager or a person's chat spent, attributed to an issue by evidence.
- **The forge**, GitLab or GitHub, read-only: issues, merge requests (pull requests on GitHub), CI job times, and the `kiro-usage/<job>-<step>.json` files that the factory's `review/kiro-run.sh` writes (schema `kirocrew.ci-usage/v1`) and CI keeps as job artifacts. Those files carry the credits of each AI review run in CI. A `factory-replay` job (#87) writes one file per model run, `kiro-usage/<job>-<name>-replay.json` (step `replay`); each one counts.

Themes, picked in Settings: every built-in Kiro Crew theme (light and dark; the default follows the theme picked in Kiro Crew) and **Factory** ([design-system/](design-system/DESIGN.md), the orange cost console). `ui/src/palettes.css` and `palettes.ts` are generated from the Kiro Crew design language and are not edited by hand.

## Install

The package ships the built UI (`ui/dist/index.mjs`), so installing needs no node. Pack only what the instance needs:

```bash
tar -czf factory-costs.tar.gz -C apps/factory-costs app.json README.md assets backend ui/dist ui/icons
```

On the Kiro Crew instance, as the user the gateway runs as:

```bash
mkdir -p ~/.kiro/crew/app-src/factory-costs
tar -xzf factory-costs.tar.gz -C ~/.kiro/crew/app-src/factory-costs
kirocrew app install ~/.kiro/crew/app-src/factory-costs
kirocrew app enable factory-costs
```

The app has backend code, which runs inside the gateway process with the gateway's rights. Kiro Crew runs it only if its name is in both `agent.apps_trusted` and `agent.apps_trusted_local`; the owner of the instance gives that grant (the dashboard asks for it on enable, or `kirocrew config set` on both lists). `kirocrew app install` copies the directory to `~/.kiro/crew/apps/factory-costs/`.

## Configure

Nothing for the code host (#319). Factory Costs reads the repositories Issue Radar EE serves on
this gateway, each the way the radar reads it: its code host entry (GitLab or GitHub), its local
sign-in proxy (`via`) and its read account, whose token the radar's own credential broker gives
for one collection (`backend/radar.py`, the radar's `ee_costs_read`). Both apps run in the
gateway process, so nothing is copied into this app's data, and it keeps no address, project or
token. With several repositories the page covers all of them, names each task's repository, and
can be cut to one (`?repo=<binding>`); with one it looks as it did. A repository the radar cannot
read is shown with the radar's own reason. No Issue Radar EE on the gateway: no repository, and
the page says so.

Settings on the page keep what is about money:

- `usd_per_credit` (default 0.02) and `budget_usd` (per day, 0 = none).
- The accounts that are not people are not set here (#548): for each repository the radar names
  its crews, triager, merger and app account, as the binding's Verify read their logins
  (`bots` of the radar's `ee_costs_read`). Their approvals do not count on the "Approvals, overrides and messages" tile, which counts only approvals and `/factory override` commands on the code host and gateway messages whose turn's `actor` is `user` (#608).
  GitLab token accounts (`project_N_bot...`) and GitHub Apps (`name[bot]`) are recognised as well.
  A `bot_users` list saved by an older release is ignored, and Settings say so (`old_bot_users`):
  until the next Save for one saved on the page, until the file is deleted for one in an older
  release's `data/forge.json` or `data/gitlab.json`.

An older release's connection (`forge`, `forge_url`, `forge_project`, `forge_token_file`, the
`gitlab_*` keys, `data/forge.json`, `data/gitlab.json`) is ignored and its token file is not
read; Settings say so once (`old_connection`). The money fields of those files
are still read, under the saved settings: press Save in Settings before deleting them.

**Who reads, and how often (#569).** The gateway reads, not the page. When the app starts (its `on_startup` hook), one loop reads every repository the radar serves, one after another, then waits 2 minutes and reads them all again; `on_shutdown` stops it. A read as a whole has no time limit; each request keeps its own timeout. The page answers from the last read that ended ("Updated" is when it ended; before the first one ended, when the page was built) and never waits for one; "Refresh" asks the loop to read now, and the page says "Reading <code host>…" until a read ended after it (`dev/shoot.py --refresh` shows it). Until the first read of a repository has ended, the page says "First read of <repository>: merge requests N of M, CI records N of M." ("not counted yet" for a count the read has not reached) and the numbers that need the code host say "not read yet". The window read is 30 days, or more when the page asks for more.

**What is kept.** On both code hosts the app keeps what it read in `data/mr-store/` (one file per repository the radar serves, removed when it serves it no more; mode 0600): on GitLab the merge requests with their pipelines and jobs, on GitHub the pull requests with their runs, jobs and review artifacts; note, description and body text cut short; and the usage records of finished CI jobs. Once a whole window was read, a read asks only for what changed since the newest record and for what is still open or running, so a restart does not read the whole month again. Deleting the folder only costs the next reads that time.

**Which archives are read.** Only those that can hold a usage record: on GitLab the archives of the jobs named `ai-review*`, `factory-replay-review*` and `factory-replay-triage*`; on GitHub the artifacts named `review-*`. Nothing else is downloaded.

The token is the radar's, held in memory for one collection and never returned or written. The forge is never followed across redirects, with one exception: GitHub answers an artifact download with a redirect to blob storage, which is fetched over https **without** the token. One read runs at a time, in the gateway's loop. A read that fails names the first error once and how many more requests failed ("(+N more)").

A GitLab behind single sign-on answers a token alone with a redirect to the sign-in page ("HTTP 302 from GitLab"). When Issue Radar EE on the same gateway names a local sign-in proxy (`via`) for the repository's code host, the app calls that proxy instead, with the same token, and reads it again at each refresh: nothing is set up for it here. A `via` that is not on this machine (127.0.0.1, [::1] or localhost) is refused and nothing is sent.

## Tests

From the package root, with the package's test suite:

```bash
python3 -m pytest -q apps/factory-costs/tests
```

The settings tests need `aiohttp` (the package's `requirements-dev.txt` installs it) and are skipped without it. `tests/test_github.py` runs the GitHub adapter on recorded REST responses; `tests/test_review_fixes.py` covers the GitLab adapter, attribution and settings.

## Preview without Kiro Crew

`dev/fixture.py` builds a synthetic factory day (one crew working T1-T4 issues, a chat, subagents, CI review, background calls) and folds it with the real `collect` + `metrics` code. `dev/shoot.py` renders the page with that data in headless Chrome and writes `design-system/preview/*.png`:

```bash
cd apps/factory-costs
PYTHONPATH=. uv run --with playwright==1.64.0 python dev/shoot.py --name kiro --fc-theme kiro
PYTHONPATH=. uv run --with playwright==1.64.0 python dev/shoot.py --name state-partial -- --gitlab-error
PYTHONPATH=. uv run --with playwright==1.64.0 python dev/shoot.py --name state-unread -- --forge-unread sign_in
```

Rebuild the UI after changing `ui/src` (`@kirocrew/app-sdk` and `lucide-react` come from the host through its import map, so `package.json` does not list them):

```bash
cd ui && npm ci && npm run build
```

## Layout

```
factory-costs/
├── app.json             manifest: page /apps/factory-costs, routes hook
├── backend/
│   ├── collect.py       session logs + usage shards -> attempt rows (one agent turn = one row)
│   ├── forge.py         picks the forge adapter by the kind of each repository the radar serves
│   ├── common.py        what both adapters share: the result shape, usage-file parsing, bounds
│   ├── gitlab.py        GitLab: issues, MRs, CI jobs (GraphQL), job artifact archives
│   ├── github.py        GitHub: issues, pull requests, Actions runs and jobs, run artifacts
│   ├── metrics.py       fold attempts into dashboard panels
│   ├── mrstore.py       what each code host's adapter keeps on disk between reads and restarts
│   ├── reader.py        the gateway's background read of every repository (#569)
│   ├── names.py         crew names from Issue Radar EE's crew records
│   ├── radar.py         the repositories the radar serves and their read tokens
│   ├── via.py           the local sign-in proxy for a GitLab behind single sign-on
│   └── routes.py        GET summary / attempts, POST refresh, GET/PUT settings
├── design-system/       Open Design package: DESIGN.md, tokens.css, components.html, previews
├── dev/                 fixture data and the screenshot harness
├── ui/src/App.tsx       the page; ui/src/styles.css applies the design system
├── ui/dist/index.mjs    built UI (the entry in app.json is relative to ui/)
├── ui/icons/nav-idle.svg  the grey sidebar icon (iconInactiveUrl); assets/ holds icon.png, icon-dark.png and their drawing
└── tests/               fold, attribution, GitLab, GitHub and settings tests
```

## API

- `GET /api/apps/factory-costs/summary?days=1&tz=Europe/Berlin`: all panels. #319: `&repo=<binding>` cuts it to one repository of the radar (its crews' runs, its design and setup chats' runs, #547, and its code host). #547: `kpis.upkeep_credits` is the spend of those chats; `kpis.no_repo_credits`, on a page of several repositories, the spend of runs of no repository (`null` where every run is one repository's). `coverage.repos` lists the radar's repositories, each `{binding, project, kind, unread, error, fix, first_read}` (#517: `fix` is the address of the radar's row that puts a repository's reason right, a path of the radar's own page `/apps/issue-radar-ee?...`, or empty; the page links it in that repository's banner); `coverage.repos_reason` says why there is none (no radar on the gateway, or no repository bound); `coverage.repo` is the repository the page is cut to, or empty. With several repositories each issue row has `repo` and `key` (`<binding>:<number>`), and `/attempts?issue=` takes that key; one repository unread makes `kpis.merged_mrs`, `kpis.usd_per_merged_mr` and `kpis.human_interventions` null. `tz` (IANA name, sent by the UI) sets the local day for "today" and the daily buckets; default UTC. #647: `days=N` runs from local midnight `N - 1` days ago to now, so `days=1` is today since local midnight (no longer the last 24 hours); the page's Yesterday asks `days=2&day=<yesterday>`. `coverage.forge` names the connected forge (empty when none), `coverage.forge_error` says why its data is partial. When not one answer came from the forge (#307), `coverage.forge_unread` is true and `coverage.forge_cause` says why: `sign_in` (a 302, 303 or 307: a sign-in page in front of the API), `token` (401 or 403), `not_found` (404), `timeout` (no answer in time), `radar` (the radar cannot read that repository, or its broker gave no token: the radar's own reason) or `other`; with `radar`, `coverage.forge_fix` is the radar's address that puts it right when every unread repository has the same one (#517), else empty. Then every number that needs the forge is null, not 0: `kpis.merged_mrs`, `kpis.usd_per_merged_mr`, and per issue `ci_ms` and `waiting_ms` (kept only for an issue whose crew recorded its awaiting-merge span); no issue is `runaway`; and `kpis.resolved_by_crews`, the issues the crews' own records show as resolved in the window, is what the page counts as finished. A partial read is not unread: the numbers it gave stand. On GitLab, `coverage.forge_mrs_reach` is the time (epoch seconds) back to which every newer merge request was read when not the whole window was, else null; `coverage.forge_review` is `{runs, jobs, no_cost, no_cost_usd, full_from, short, not_started}` (#607): the review jobs (`ai-review-*`) that ran, those whose usage record was read, those with none here (it expired, or the job never wrote one), about what those cost at the recorded runs' mean (null with no recorded run), the first day (`YYYY-MM-DD`) from which 90% of runs have a record (null when none), and apart from the runs the jobs shorter than 90 s with no record and the jobs that never started; or null without GitLab. Each issue row has `incomplete`: a read of one of its merge requests stopped before the end.
  #569: the code host is read by the gateway in the background, not by this request. `coverage.forge_read_at` is when the last read ended (epoch seconds; the oldest of several repositories; null before any ended). Until a repository's first read has ended its data is unread with `coverage.forge_cause` `first_read` (when every repository is in its first read), `coverage.forge_first_read` lists `{repo, mrs, mrs_total, ci, ci_total}` for each such repository (how far its read got; a total of 0 is not counted yet), and its `coverage.repos[]` entry has `first_read: true` and no `error`. A first read is never in `coverage.forge_error`; another repository's error is, and when every repository is unread `coverage.forge_cause` is the cause of one that failed, `first_read` only when none did. A window wider than the last read is partial (`forge_error` says so) until a read that wide has ended.
  #308: `kpis.active_days` is the number of local days from the first run in the window to today (the average per day divides by it); `kpis.unattributed` splits the spend of no task into `patrol` (idle turns: a crew woke, changed no issue's phase and edited nothing, whatever waiting item it held, #606), `chat` (a person's chats), `helpers` (subagents) and `other`, in credits; `idle` lists the patrol spend by what the crew waited on, each `{wait, turns, credits, usd}` (`Waiting for CI`/`approval`/`reporter`, else `No issue held`), and each issue row carries `polling_credits`/`polling_usd`, the idle spend of turns that only polled that issue while it waited, apart from its work cost, tier median and runaway mark (#606); a crew's row in `breakdown.agent` is `Crew <name>` from the radar's crew records (`Crew <name> (<id>)` when two crews share the name, `Crew <id>` without a record) and carries its `id`; a phase that is not one of the factory's is the stage `Other stage`.
- `GET /api/apps/factory-costs/attempts?days=7&tz=...&day=YYYY-MM-DD`: the runs behind a row or a badge of the summary, cut to the same bounds (the window, or the picked `day`) and with the same MR-to-issue resolution (#308). Pick them with `issue=N` (`issue=` for unattributed rows), `unmetered=1` (the runs that ended before a cost was reported, the gateway's background turns not among them, as on the badge) or `outcome=<name>` (one outcome of the failed and cut-off runs); with none of these, the unattributed rows. It answers `{attempts, total, page, pages}`: 500 runs a page, page 1 the newest 500 and `&page=N` (from 1) the older ones, each page oldest first, and how many there are in all (the page says "the newest 500 of N" when it is more). #608: the runs start at the first gateway turn in the window, as the summary's numbers do (`kpis.covered_since`); `issue=N` without `repo` answers when one repository has that number, else 400 with `code: "repo_needed"`, an `error` that names the `&repo=` parameter, and the `repos` that have it. CI review rows have `source: "ci"` and `id: "ci:<job id>:<step>"`; a run of a merge request that closes several issues is one row with `issues` (all of them, #607), and `issue=N` finds it under each; a replay row's id is `ci:<job id>:replay:<file name>`, one per model run.
- `POST /api/apps/factory-costs/refresh` (#569): asks the gateway's background read to start its next round now and answers at once with `{ok: true, running}` (`running`: the loop is started); the read that runs is not cut short. The new numbers come with a later `summary`, once `coverage.forge_read_at` is after the request. Owner-only (#645, T-055): a caller that is not the dashboard owner gets 403 `owner_only`.
- `GET|PUT /api/apps/factory-costs/settings`: the keys under Configure. `PUT` is owner-only (#645, T-055): a non-owner gets 403 `owner_only`; the three `GET` routes stay open.

## Limits

- GitHub: human wait is measured from the last successful workflow run of the pull request to its merge, across all workflows. A usage record is matched to its job by the artifact name the factory template uses (`review-<model>` -> job `ai-review-<model>`), then by the job key; a record that matches neither keeps the artifact as its job. Runs from forks are matched to their pull request by head repository and branch, and only when exactly one pull request has that pair (#569).
- The factory's CI templates keep review artifacts 400 days (`expire_in: 400 days`, `retention-days: 400`, #605), so a review's cost stays readable for the whole window. On GitHub the repository's own artifact retention limit caps that when it is lower; a project that lowers either value loses the review costs older than it.
