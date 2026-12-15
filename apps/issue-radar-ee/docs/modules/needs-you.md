# The needs-you list

The Overview shows what waits for the person, grouped by what they do. The backend part is
`backend/ee_needs_you.py`.

## `GET /needs-you?owner&repo[&provider&host]`

Owner only (the same gate as the setup routes): a crew, an agent session, another app and a
non-owner get 403. It is not in the manifest's `agentRoutes`. A repository that is not connected
answers 404 `repo_not_connected`.

```
{counts: {total, issues, pulls, stopped, fix, route},
 headline?: "merging_stopped" | "triage_stopped" | "crews_stopped",
 groups: [{key: "stopped" | "approve" | "fix" | "route" | "answer" | "design", count, rows: [Row]}],
 tiers: {auto: [label], design: [label], part: label | null},
 scope_label: label | null,
 working: {crews: n, binding: bool, setup_left: n | null, setup_done: bool, merging: bool},
 with_crews: [issue number],
 as_of: time | null, stale: bool}
```

The `route` group (#347; `backend/route_view.py`, kinds and rules in `routes.md`) stands after Fix and
before Answer, and `counts.route` is in `total`. Its rows have `kind: "route"` and a `route: {kind, parent,
step[, line]}` object, and their `ref` can be `null` (`not_kept`: the routes of the repository). A step of
a route in force with the needs-human label is a `question` when a crew's claim marker
(`<!-- kirocrew-crew v=1 `) is on the issue and its comment is by one of the factory's own accounts (never one
named in `humans`, never an unknown account; `routes.md` says which and why), else a `person_step`. An
Answer row of kind `answer` is removed only for an issue the route group takes over (a question, a
person's step, one held until its lock goes, a dropped one: one issue, one row, one action); a step the walk
has not recorded yet, and a `set_tier`, design or part row, stay in Answer and the route group has no row for
that issue. Two exceptions for `set_tier` (#508): a person's step held until its lock goes has no row at all,
and a dropped step has its `dropped` row in place of it. A `question`
row carries what an Answer row carries for answering: `ref` (the issue), `crew` when this gateway knows it,
and `action` `{type: "answer", label_key: "answer", target: {view: "issue", number}}`; the answer goes
through `POST /needs-you/answer` as for any Answer row.

Groups come in that order; a group with no rows is left out. Each row has one action. On the
Overview two of them act in the row: Approve (`POST /pull/review`) and Set the tier, which offers
the tiers of `tiers` that exist as labels and sends `POST /needs-you/tier`, as the issue's page
does, with Open beside it (#143). Every other action opens the page where it is done.

The rows of `approve`, `fix`, `answer` and `design` come by `at`, the oldest first, so the row that
has waited longest is among the first (#618); a row whose `at` is not a time comes last, and rows of
one time keep the order of the list they came from. `route` keeps the order the person set for the
steps, and `stopped` the order of what broke.

On the Overview a group with more than three rows shows its first three and, under them, the
button "Show N more", N being the rows not shown; a click shows the whole group and the button
reads "Show fewer". A group of three rows or fewer has no button, and `stopped` is always whole: its
rows say what keeps the factory from working. Which groups are open is kept in the browser (its
storage belongs to the page's address, so each gateway keeps its own) and holds after a reload.
A bell's address that names a hidden row opens its group and moves the focus to that row; that
does not change what is kept. The count beside a group's title and the tile's count are every row,
folded or open.

`working` says whether this repository is being worked at all, so that an empty list is not read
as "everything is with the crews" where nothing runs. `crews` counts the crews that take issues
(not retired, not switched off, not paused); `binding` is whether accounts are attached to the
repository; `setup_left` is the number of setup lines of `GET /repos/state` that are not done,
the factory's line among them (`null` when the repository is not in that answer) and `setup_done` is "none left"; `merging` is
whether merging is on. All from local files. None of these is a Stopped row: a repository that was
never set up has nothing broken.

An `approved_blocked` row carries `checks_state`, what the cached merge request says of its checks
(`success`, `failure`, `running`, `other`, or `null` when the list has no tally): the approval may
have been given while they ran.

`with_crews` is the issues a crew is working on now: the issues with an open work item of a crew
that is not retired, in one of the phases `claimed`, `investigating`, `implementing`,
`awaiting-ci`, `addressing-review`, `awaiting-merge`. The "With the crews" count of the rail and
of the issue list filter is its length. It comes from the crew store, not from a forge. These are
the phases the "In progress" tile of `GET /needs-you/numbers` counts, so the two numbers agree;
they differ only when two crews hold the same issue open at once (the tile counts two work items,
the list one issue). An issue that waits for the person's answer is in the Answer group instead.

| Row | Group | When |
|---|---|---|
| `account_broken` | stopped | a line of `GET /repos/state` for this repository is `bad` with a token or account code |
| `account_broken`, code `sign_in_required` | stopped | the forge has `via` (`config.md`, "A GitLab behind single sign-on") and one of the app's own calls met the sign-in page. ONE row for the repository, "Your account", with the action "Open the settings". While it is shown it replaces every other `account_broken` row of the repository and its `merger_failed` row: they all fail for this one reason. It goes at the next answer GitLab gives through the proxy. The same one row is shown for a forge with `git_ssh` (`config.md`, "A GitLab that takes git over SSH only") after a git of the app itself over SSH (a step's checkout, the design chat's, the access check's) found that the code host accepts no SSH key of the person's; a crew's own refused git says the sentence to the crew and does not make the row. It goes when a git of the app over SSH works again |
| `crew_paused` | stopped | the app paused a crew itself (its triage prompt could not be read, or its turns kept failing). A pause the person made is not a row |
| `merger_failed` | stopped | merging is on and the merger's last run was refused for a reason only the person can change (no rule file, nobody named, an account it cannot read or use) |
| `role_idle`, `stopped.who` `merger` | stopped | #711: "Merges here" is on and nothing merges the repository (`ee_should.merging_idle`): code `merging_no_merger` (no merger step, on GitHub) or `merging_shims_down` (a merger step, and the app's shims are not installed). The reason is the Activity log's sentence; the consequence "Nothing merges in this repository until a merger runs for it"; the action "Open the settings" (`repair`, `open_settings`, `repo_settings`) |
| `role_idle`, `stopped.who` `triager` | stopped | #711: "Triages here" is on, no triager step, and no live triage crew of the repository (`ee_should.triage_idle`, code `triage_no_crew`). The consequence "No issue is triaged until a triage crew runs for it"; the action as above. A triage crew a person paused (`triage_crew_paused`) is no row: the log still says it. See `activity.md`, "What the gateway is set to do and cannot" |
| `account_broken`, code `code_host_unreadable` | stopped | #611: the sweep's read of the open issues (`crew_runtime._read_updated_open_issues`) failed in 5 passes of the watcher in a row, for any reason but an expired sign-in (`backend/ee_reach.py`: a pass with one good read is good, a pass with no read changes nothing). ONE row for the repository, "Automation": "The radar cannot read <host>: <reason>", "Crews are not woken until it answers", with "Open the settings". The reason is the kind of failure ("the read timed out", "the network failed (ConnectionResetError)", "it answered HTTP 502"), never the error's text. It goes with the first good read. Not shown while the sign-in row above is. It is the one Stopped row that rings the bell: once while it lasts, whatever the reason of the latest failure (`needs_you_notify`, key `unreadable`), and again only when it went away and came back. The count is kept in memory, so a restart starts it again. A change made on the code host during the outage wakes its crew on the first good pass, because a failed read leaves every mark as it was |
| `approved_blocked` | approve | the person approved this head through the dashboard while a Stopped row about the merger is open |
| `approve` | approve | merging is on, the merge request is open and not a draft, and an approval is all it waits for |
| `fix`, `fix.kind` `infra` | fix | merging is on and the merger's report names the merge request in `blocked` at its cached head: every review job that did not pass ended as an infra failure twice on this head and none passed (`factory/fcore.py`, `Blocked`; `merger/merger.py`, `report_blocked`). One that failed once is still a crew's retry |
| `fix`, `fix.kind` `forge` | fix | as above: every rule held and the code host refused the merge with 401, 403, 405, 406 or 422; a 409, 429 or 5xx is retried and is no row |
| `fix`, `fix.kind` `decision` | fix | an open issue with the needs-human label whose crew wrote `Decision for a person: <what>`: in its `awaiting-reply` `why`, or on a line of the last comment of one of the app's accounts (#48 item 3). The row's reason is the `<what>`. Without that line the issue is an Answer or a Set-the-tier row |
| `design` | design | an open issue with a design tier label |
| `set_tier` | answer | an open issue with the needs-human label, or whose crew's item is in `awaiting-reply` (#585, label or not; not once the gateway recorded the question as answered, until the crew records `awaiting-reply` again), and no tier label |
| `answer` | answer | an open issue with the needs-human label, or whose crew's item is in `awaiting-reply` (#585, label or not; not once the gateway recorded the question as answered, until the crew records `awaiting-reply` again), and a tier label |

An Answer or Set-the-tier row listed from the item alone (the label not on yet, #585) carries the
`open` action for the issue: the Answer route takes the label off and answers `not_waiting` without it.

A crew's question whose issue the cached open list does not hold (#752) is an Answer row too, made
from the crew's `awaiting-reply` item alone (`_unlisted_questions`): its reason is the item's `why`,
its title the one the issue's page cached or `#<n>`, its action `open`. It is not listed once the
gateway recorded the question as answered, nor for an issue the cached closed list or its own
cached page says is closed; two crews asking on one issue make one row. Before #752 the rows came from that list only, so a
crew could wait on the person while the tile said "0 Need you"
(`tests/ee/test_ee_needs_you.py::test_752_a_crews_question_counts_when_the_cached_list_lacks_its_issue`).

"An approval is all it waits for" is read from the merger's own report (`merger.md`, "The
merger's report"): the `waiting` entries with `reason: "approval"` of the newest of the merger's
last five runs that ended well, whatever the merger's kind. A row is shown for a merge request
of the cached list whose head is the entry's `head`. Its title and address are the cached
list's, never the report's, so a report cannot show one change and have the person approve
another. A merge request whose pipeline still runs, or whose review failed, is in no
`waiting` entry, so it has no row: the factory's merger answers "ask again later" while a check
of the head is pending and refuses on a failed one before it asks about approvals
(`merger/factory-merger.py`, `check_mr`), and the built-in merger names a change as waiting only
when, with its approvals left out, it would merge (`ee_merger.py`, `_only_approval`). Crews open
their merge requests ready, not as drafts (#480), so this is what keeps a change off the list
until its pipeline and both AI reviews passed at its head. When the newest report and the cached list disagree (a waiting change the list lacks
or has at another head, or a change that run merged which the list still shows as open), the
gateway reads the repository's open list again itself, in the background, as "Refresh merge
requests" does (the open list, then its checks and sizes: two calls), under the identity of the
request that asked. Until the list has the change, the answer carries `waiting_unlisted` (how
many wait without a row; they are counted in `counts.pulls`, so the tile does not say 0) and
the page says that they wait and that the list is being read.
A list whose checks could not be read is not kept as the cached list (neither here nor by the
list route, which also drops the older one; the watcher's list reconcile drops the rows that are
no longer open from it every 10 minutes, `caches.md`). Seen live on GitHub:
the person's access could not read the checks, so `pulls-cache.json` never existed and the row
never came. Of such a read the rows the report asked for (the same number at the same head)
are held in memory and shown: number, head, title and address are the code host's; the checks
are the merger's word (it names a change as waiting for an approval only when everything else
holds), so a row that has no checks state of its own reads `success`, without a tally. A held
row is shown only while the newest report names that number at that head and into that branch;
a draft has no row, except (#339) one the cached list read as a draft before the run of the
newest report ended, at the head that report names as waiting: the crew marked it ready in
between, the merger's is the newer read, and the row comes at once, its title without the draft
mark; the list is read again for its own row. Seen on the stand: 7 minutes with "1 waits for
approval" and no row, until the list's next read. The row's `reason` is what that run's
`actions` say of the change (`refused !3: <why>`): the tier, or the gate path the merger names. On GitHub the list's checks are now read as whoever asked for the list:
the two queries ran on worker threads that lost the role and so ran as the automation account. Nothing is written
for it, a gateway restart reads the list once more, and what the Approve button checks when
it is pressed is unchanged.
At most one such read runs per repository, and not sooner than 60 seconds after the last;
while the same disagreement stays, the wait doubles (1, 2, 4, 8, then 15 minutes), so a report
that keeps naming a change the code host does not list costs seven reads in the first hour and four an hour after. A
read that fails, or whose rows come without their checks, keeps the older list. The cached
checks are not asked: the merger read them later than the list did, and where the list row has
no checks at all (GitLab) the card says "checks passed". The answer carries `merger_report`
(`merger.md` has the values); `GET /needs-you/numbers` carries the same. Each merge request has
one row, from one source: the report when there is one, else the two older ways below.

Without a report (a merger that does not write one yet, or a run record written before this
build), the built-in merger's run log is read (the newest of its
last five runs that looked at the merge requests): its note for the merge request is `no human
approval on the head commit` (or `n of m human approvals …`), and the cached merge request shows
no failed or running check. The second half is needed because the merger asks about approvals
before it asks about checks. The merger counts only the people named for the repository, so an
approval by one of the app's own accounts never removes the row. With a `command` merger or the
old sweep there are no such notes; then the cached merge request decides: it targets the default
branch and its checks passed. The default branch's name is recorded by a step run and by the old
sweep. Until one of them has run, no such row is shown on a guess, and the answer says
`stale: true` with `stale_reason: "default_branch_unknown"`: a merge request into another branch
must never get an approval that the merger will not act on.

An approval the person gives through the dashboard takes the row away at once. If the merger's
next run still says the approval is missing (the person is not named for the repository, or took
the approval back), the row comes back.

A row's summary, check list and diff counts come from what the merge request's page cached, and
only when that cache describes the row's head commit. After a push they are left out until the
page is opened again, so the person never approves a new commit under an old description.

## What it reads, and what it costs

The route is polled, so it starts no program and writes no AI text, and a poll makes no forge call
of its own. There is one forge read, made once and kept ("The size of the change", below), and two
reads it can start in the background: the open merge requests again, when the merger's report names
a change the cached list lacks, and the closed list for the designs' steps (below). Everything else
is local files: the list caches (open issues, open and closed merge requests), the
detail cache of a merge request or issue whose page was opened once, the cached AI summary, the
crew store (crews, open work items, recorded passes), the last line of the merger's run log, and
`GET /repos/state`'s own sources. That is one crew log fold per crew (`crew_store.one_fold_per_crew`,
`caches.md`) and one small file per row.

The designs' steps also read the closed merge-request cache (#124). When a handed-over design (or
one whose last merge request is open) has a step that is not merged and has no merge request open
(`closed`, `waiting` or `needs_you`) and that cache is missing or
older than 15 minutes, the route starts one read of the closed list in the background (one call on
GitLab, three or more on GitHub), at most every 15 minutes per repository. A list that could not be
kept for want of checks is held in memory for the designs only, and the older file is dropped.

Because it only reads caches, the list can be behind the forge. `stale` is true, with a
`stale_reason`, when the issue cache is missing (`no_cache`) or older than ten minutes
(`cache_old`), or when the default branch is not known yet (`default_branch_unknown`, above); the
page then shows "as of" with a refresh instead of "nothing needs you".

Limits that follow from "no forge call":

- The question of an Answer row is the work item's `why` (phase `awaiting-reply`), else the first
  line of the last comment by a crew's or the triager's account if the issue's page was opened
  once, else the reason of the pass the crew recorded. It can be empty. Of a comment, its frame
  is passed over: the crew's header ("👻 **Andromeda** · Kiro Crew Issue Radar", also "Claim
  taken over by …"), its status line ("… · updated 18:02 UTC"), the folded progress list and
  the `<!-- kirocrew-crew … -->` marker. A claim comment that is only its frame gives its newest
  progress line; a comment with nothing else keeps its first line (#128).
- An approval given on the forge itself is seen at the merger's next run, not at once.
- The merger's notes (read only when it does not report) live in its run summary, which is cut at
  1000 characters (about twenty open merge requests). A report keeps 100 entries of each list.
- "merged" of `GET /needs-you/numbers` counts the `merged` entries of the reports in the run log,
  each merge once, and the older records' words (`merged <project>!5 …`, and the factory merger's
  `merged !14@<sha>`). When the merger does not report and the count is 0, the page writes "the
  merger does not report what it merged" instead of the zero, and says under the list that some
  merge requests that wait for an approval may be missing from it.
- In `in_progress`, a merge request the report lists as waiting counts as "waits for approval";
  one it does not list counts as approved only when the person approved it on the dashboard, and
  otherwise (#339) as "in review" (a draft, red checks): the tile counts what the Approve group shows.
  A draft of the cached list counts as waiting only where the group shows its row (`_ready_since`).

## The size of the change on an Approve row

The person decides by `changed_files`, `additions` and `deletions`, so an Approve row carries them.
GitHub's list of pull requests has them. GitLab's list and its merge request detail do not, so
there they are counted from the merge request's diffs:

- one read per merge request and head commit, made by the app's read account (automation's, else
  the merger's; never the person's token), then kept in `<repository data>/ee-diff-counts.json`
  (0600, numbers only). The 30-second poll finds them there and asks nothing;
- a new head is read again; a merge request that is no Approve row any more is dropped;
- at most five new reads in one call, the rest at the next poll.
- two pages that poll at the same moment make one read: the second answers `not_read_yet` and
  finds the numbers at its next poll;
- every line of GitLab's diff text that starts with `+` or `-` is counted (it has no file headers,
  so a removed line that reads `-- comment` or `---` is a line too);
- an entry of the file that is not what the app writes is read again, never an error.

The three numbers are `null` only when the read did not give them, and `counts_error` then says
why: `forge_error` (the forge did not answer; tried again after 5 minutes, then 10, 20, 40, and
every hour from then on, for as long as the row is there with this head), a credential code
such as `credential_not_found` (the read account cannot sign in), `diff_too_large` (GitLab left a
file's diff out: the files are counted, the lines are not), `not_read_yet` (the next poll reads
it). This is the only place where `GET /needs-you` can call a forge.

## Reviews and screenshots on an Approve row

The person also decides by which reviews the change passed and by its screenshots:

```
approve: {…, reviews: [{name: "general" | "security", by, verdict: "approve" | "reject" | null, code?, note, url}],
          screenshots: 2, screenshot_urls: ["https://…"]}
approve: {…, reviews: null, screenshots: null, screenshot_urls: null, evidence_error: "forge_error"}
```

Nothing in the app records "a review". What exists is on the forge:

- **Reviews** are the checks of the row's head commit whose name has `review` as a word (the
  factory's AI review is the job `ai-review-<model>`; `security-review`, `legal/review` count too,
  `deploy-preview` does not). Left out: the factory's `review-comment-<model>` job, which only posts
  a comment, and the jobs of GitLab's review apps (`review`, `review:deploy`, `review_app`,
  `stop_review`). One entry per check name, at most ten, the ones that did not pass first.
  - `by` is the check's own name; `name` is `security` when that name contains `security`, else
    `general`.
  - `verdict` is `approve` when the check succeeded and `reject` when it failed (also a job that is
    allowed to fail). A check that is still running has `verdict: null, code: "running"`; one that
    was skipped, cancelled or waits for a manual start has `code: "not_run"`.
  - `url` is the job's or the status's own `https` address, `note` the status's one-line
    description (empty for a job).
  - Which run counts: on GitLab the latest job of a name in the head pipeline, and a commit status
    only for a name no job has; on GitHub the latest check run and the latest status, the worse of
    the two when a name is reported both ways. Jobs of child pipelines are not read.
  - A status or check run posted by one of the app's own accounts (a crew, automation) is not a
    review. The accounts are known from the logins the app recorded; while that record is
    unreadable, or an account has no login in it yet, nothing is shown (`own_logins_unreadable`).
    A job that the merge request's own CI file defines is what the pipeline ran, for this list as
    for the merger: the list shows what ran, it does not vouch for it.
  - A repository with no such check has `reviews: []`.
- **Screenshots** are the images in the merge request's description and its newest hundred
  comments (a markdown image or an `<img src=`, as the factory's screenshot rule finds them; an
  image inside a code block counts too): `screenshots` counts them, `screenshot_urls` holds the
  ones with a plain `https` address (at most 20; an upload GitLab keeps with the project,
  `/uploads/<hash>/<file>`, gets the project's address).

They are read as the size is: by the app's read account, kept in the same file (section
`evidence`), with the same bounds (five new reads per call, counts and evidence together; a
growing pause after a failure; one read across pages). One read is four forge calls: the merge
request, the jobs of its head pipeline (GitHub: its check runs), the commit's statuses, the
comments. A poll reads the kept entry.

Checks and comments change while the head stays (a job is retried, a screenshot is added in a
comment). The kept entry is read again when the cached list row of the merge request changed: its
update time or its check tally. An unchanged row is never read twice.

Not known is `null` for all three with `evidence_error`: `forge_error`, a credential code,
`own_logins_unreadable`, `head_moved` (the forge's head is not the cached row's),
`no_pipeline_yet` (the forge still shows the pipeline of the commit before), `no_head` or
`not_read_yet`.

## Tiers

`tiers` says which labels are tiers: `auto` tiers are built without a person, `design` tiers start
from a design, `part` is the tier a design's parts get. In order:

1. `factory.yml` at the head of the default branch, read as the factory reads it (`fcore.Config`
   of the factory installer): a tier's label is its `label`, and its key where it has none (the
   file the installer writes names no label: tiers `T1`..`T4`, labels `T1`..`T4`); every tier
   from the first one with `needs_start` up is a design tier; `part` is the highest tier below
   those, whether it merges alone (`automerge`) or not (#165): a design's step merges into the
   design's feature branch, and the merger merges the feature's last merge request into the default
   branch only with a person's approval ("only a person ships a whole feature"), so that is where
   the person stands. With no tier below the design tiers, or no label for it on the forge, the
   hand-over answers `no_part_tier` and says which. The role shim reads a tier's label by the same
   rule for "automation sets no tier label" (`ee_shim._factory_tiers`).
2. The `tiers` setting of `PUT /crews/settings`.
3. The built-in names `tier::1`, `tier::2`, `tier:T1`, `tier:T2` (auto) and `tier::3`, `tier::4`,
   `tier:T3`, `tier:T4` (design); `part` is then the highest auto label the repository has.

`scope_label` is the label the factory works by: `scope.label` of `factory.yml` (`factory` where
it names none) when its `scope.mode` is `own`, else `null` (#167). A design's steps get it beside
the part tier, and the "Design ready" card names it. It is only shown from here: the hand-over
reads `factory.yml` from the forge itself and answers `no_scope_label` when the repository has no
such label.

## The bell (#100)

`backend/needs_you_notify.py`, called by the watcher (`watch.py`) for every connected repository
each cycle (60 s by default). It builds this list as the route does, from local files, and for
each Approve row and each Fix row that is new, or whose kind, reason or head changed, pushes one
note on the app's `needs-you` channel (both `app.json` files declare it):

| Field | Value |
|---|---|
| title | `!N needs you: <reason>` (`#N` for an issue, and on GitHub) |
| body | `Approve: <title>` or `Fix: <title>` |
| `group_key` | `needs-you:<owner>/<repo>!N` |
| `url` | `/apps/issue-radar-ee?owner&repo&provider&host&needs=pull-N` (or `issue-N`) |

A row that stays as it was pushes nothing; a row that went away is forgotten, so it pushes again
when it comes back. The note goes through the app's rate limiter and counts once the history kept
it; a deferred one is tried on the next cycle. What was pushed is kept in
`<repository data>/ee-needs-you-notified.json` (0600, the last 500 rows). The first pass on a
repository, with no such file, only writes it, so turning the app on announces nothing that was
already waiting. The page reads the `url` once (`ui/issue-radar-ee/ee/needsLink.ts`): a connected
repository of that whole identity becomes the active one on the Overview, and the row is brought
into view and focused.

## Two small files

- `<app data>/repo-facts/<binding>.json` (0600): the default branch's name, and the tiers and
  the scope label (`scope`) of `factory.yml`, and whether it names `gate_paths` (`gates`, #572),
  and the copy's record (`factory.copy`: `record` `ok` or `absent`, and its `tag`, #579).
  Every step run writes it from the checkout it already verified. The old sweep, which has no
  checkout, writes the branch's name only and keeps the tiers, the scope and `gates` a step run
  found, so a repository without a step uses the `tiers` setting. With `gates` true the crew's
  turn (`crew_runtime_prompt.never_block`) lets a crew change, in a merge request into the
  default branch, a file `gate_paths` matches (any other CI or gate file, and any gate file in a
  design's step, stays banned) that a person in `humans`
  asks for (the issue when they wrote it, a comment of theirs, or the owner in the crew's chat),
  named first in the merge request description, never arm native auto-merge on that merge
  request, and still never change a gate just so its own merge request passes; without it the
  turn keeps the ban on every CI and gate file.
- `<repository data>/ee-approved.json` (0600): the merge requests the person approved through the
  dashboard, with the head commit (the last 200). It only moves a row in this list. The merger
  never reads it; it asks the forge who approved, every time.

Every text that comes from a forge (a title, a question, a reason, a tier label) is returned as
plain text, one line without control characters, at most 160 characters (a longer line ends with "…", cut at a space where
there is one in its second half, #123); the cached summary of a merge request is cleaned the
same way and cut to 400, with no "…". The page shows them as text, never as markup.
`approve.url` is sent only when it is an `https` address on the repository's own host.

The reason line of a Design row and the sentences of a Stopped row are written here, not in the
UI, and are the approved ones word for word: "Tier 3: too large to build without a design" (the
tier's number, then the triager's first line past the comment's frame (see "Limits") where the issue's page cached it, else that
sentence), "The merger's access token expired on Nov 9", "Approved merge requests are not merged
until it is replaced", "Crew Beta is paused", "It could not read its instructions from the main
branch: factory/triage-prompt.md is missing" (the branch's own name once a step run recorded it,
else "the default branch"). The page shows them as they are sent.

## `GET /needs-you/numbers?owner&repo[&provider&host]`

The line "On its own today" and the "In progress" tile. Same gate, same rule: local files only.

```
{on_its_own: {since: date, taken, opened, merged,
              items: [{type: "taken" | "opened" | "merged", number, title, crew?, closes?, at}]},
 in_progress: {total, coding, in_review, waiting_approval, approved_not_merged},
 week?: {rounds, hours_to_merge, person_clicks, why?}}
```

"Today" is the gateway's local day.

- `taken`: issues a crew claimed today, each issue once, at its first claim today. A claim is
  the item's first entry, in its current round, into any phase past `selected` that is not an end
  (`claimed` to `awaiting-merge`, or `awaiting-reply`): a crew that claims, builds and opens the
  merge request in one turn may write its first line straight into `awaiting-ci` (#54). An issue
  a crew looked at and passed over (`selected`, then `skipped`) is not taken.
- `opened`: work items with a merge request whose current round first entered a phase after
  "implementing" today (`awaiting-ci`, `addressing-review` or `awaiting-merge`). The crew's ledger
  keeps when a phase was entered, not when the merge request's number was written. A round ends
  when the item is finished, so an issue that came back counts again on the day of its new merge
  request. `number` is the merge request's.
- `merged`: `merged !N` actions in the merger's run log today. The log has only the number. A
  merged item's `crew` and `closes` (the issue) come from the work item that carries that merge
  request's number, and are absent when no crew recorded it. Its `title` is the merge request's
  from the list caches or its own page cache; where none has it, the title of the issue in
  `closes`; else `""`. A step run and the old sweep write
  to the same log; a merge request named twice is merged once, the first time.
- `in_progress`: open work items of the crews that are not retired, by phase. `coding` is `claimed`,
  `investigating`, `implementing`; `in_review` is `awaiting-ci`, `addressing-review`;
  `awaiting-merge` is `approved_not_merged` when the merger got past the approvals or the person
  approved this head through the dashboard, else `waiting_approval`; with a merger report, only
  one the report lists as waiting is `waiting_approval`, another is `in_review` (#339). `total` is the sum of the
  four, and it equals the length of `with_crews` of `GET /needs-you` unless two crews hold one
  issue at once; an item that waits for the person's answer (`awaiting-reply`) is in the needs-you
  list instead. With a `command` merger or the old sweep only an approval through the dashboard is
  known, so one given on the forge's own page shows as waiting until the merge.
- `week` (#101), only with the built-in merger (no other merger reads them; the key is then absent): three medians over the merge requests merged in the last 7 days of the
  gateway's local time (today and the 6 days before). Each of `rounds`, `hours_to_merge` and
  `person_clicks` is `{median, count, items: [{number, value}]}` (newest merge first), or `null`
  with its reason in `why` ("none merged in 7 days", or "the merger has not read these numbers
  yet" before the first read). The route reads only `steps/<binding>.numbers-week.json`; the
  merger's tick writes it (`ee_numbers_week.tick`, called by the built-in merger), at most every
  10 minutes, reading each merge request merged in the last 14 days once, 20 tried per tick (a failed read counts). A merge
  request whose read fails is read again next time; one merged is never read again.
  - `rounds`: the distinct head commits on which an `ai-review-*` job gave a verdict, PASS (the
    job passed) or BLOCK (its own script failed; on GitLab `failure_reason: script_failure`, on
    GitHub conclusion `failure`). A job that failed for the runner, a timeout or a cancel gave
    none, so a rerun on that head after it is not a round. Source: the merge request's
    pipelines and their jobs with the retried ones (GitLab), the check runs of every commit of
    the pull request (GitHub).
  - `hours_to_merge`: from the merge request's creation to its merge, one decimal.
  - `person_clicks`: what a person in the binding's `humans` did on the merge request or on the
    issue it closes (`closes_issues`, and `Fixes #N` in the description; the 5 lowest numbers at most, since each costs forge calls), up to the merge: an
    approval (GitLab: the "approved this merge request" note; GitHub: an `APPROVED` review), a
    `/factory override` comment, a comment on the issue, a label added (label events), a job
    retried (GitLab: a later job of the same name in one pipeline, by its user; GitHub: a
    workflow run past its first attempt, by its triggering actor, once per run). An approval
    through the dashboard is the person's own on the forge and counts once; one in the
    dashboard's log (`ee-approved.json`) with none on the forge adds one.
  - GitHub's merged list is read page by page (100 closed pull requests each, newest update
    first) until a page ends before the 14 days, at most 10 pages. A merged list that cannot be
    read waits 10 minutes too; until a list and one listed merge request were read, the route still says "not read yet".
  - Shortcut: a run retried twice on GitHub counts once: the API keeps only the last attempt.

Cost per call: one ledger fold per crew (a crew retired before today is skipped), the open list
caches, the merger's run log read once in full (rotated at 1000 runs or 8 MB), and the closed list
caches only when a title of today's items is not in the open ones. The run log keeps the last 500
to 1000 runs: with a merger step that runs every minute that is 8 to 16 hours, so a merge early in
a long day can drop out of `merged`.

## "Open a chat" on a row (#441)

Every row of the list that names an issue has the button "Open a chat" after its action. This includes the route rows, where the issue is the step or the parent the row is about. A merge request row has none. The button opens a new chat on this gateway about that issue. The chat starts with the issue (where it is, number, title, address, state, labels) and, when the issue is on a route, the route in force: the parent, each step with its state (waits, free, taken, merge request open, needs you, dropped, done) and the order. It is told to load the skill `kirocrew-routes`, to act on the code host as the person with their own login, to file nothing before the person's "go", and never to approve or merge a merge request. The list itself does not change and reads no new route: the page reads the deps (the same answer the issue page draws the route from) when the button is pressed.
