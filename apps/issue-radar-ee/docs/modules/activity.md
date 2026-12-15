# Activity — what the gateway's own processes did

#710. One list, newest first, of what the watcher, the crew wakes, the step runs and the built-in
merger did on this gateway and when. Written by `backend/ee_activity.py`; read by the dashboards'
tab "Activity" (`ui/issue-radar-ee/ee/ActivityView.tsx`), by `GET /activity` and by the door's
`ee-gateway activity`.

## The owner's decisions (2026-12-11)

1. **One log per gateway, JSON Lines.** `activity.jsonl` in the app's data folder, one JSON object
   per line, append only, bounded the way the step runs are (`ee_steps._append_run`, `_rotate`).
2. **Who writes**: the watcher, every crew wake, every step run and the built-in merger (below).
3. **Changes only.** A repeat writes nothing; a condition is written when it appears and when it
   ends. What holds now is in `activity-open.json`.
4. **The tab** "Activity": newest first, filters, links, a 15-second re-read, and per process when
   it last ran and how it ended.
5. **Safety.** Text that came from the code host is shown as text. No token, key or secret value is
   written. The read is the owner's, as the other set-up reads are.
6. **Outside the page.** `ee-gateway activity` returns the last lines with the same filters.

## A line

| Field | What |
|---|---|
| `at` | UTC time, ISO 8601 with `Z` |
| `process` | `watcher`, `wake`, `step`, `merger` or `check` |
| `event` | `woken`, `wake_dropped`, `wake_refused`, `merged`, `not_merged`, `pass_failed`, `pass_recovered`, `step_run`, `cannot`, `cleared` |
| `binding` | the repository's binding, when there is one |
| `kind`, `number` | `issue` or `mr` and its number, when the line is about one |
| `crew_id` | the crew, for a wake |
| `reason` | a fixed code: `started`, `queued`, `mid_turn`, `not_run_here`, `no_session`, `no_readable_record`, `stopped`; for the merger the words of its reason before any bracket (`draft`, `no_human_approval_on_the_head_commit`, `waiting_for_the_pipeline`); for a step run its outcome and error code (`ok`, `failed_internal`); for `check`, the code of its state (below) |
| `text` | the short sentence the tab shows, at most 300 characters |
| `ref` | a step run's `run_id`: the run's record (`steps/<binding>.<step>.jsonl`) is linked, not copied |
| `since` | on a `cleared` or `pass_recovered` line: when the state it ends began |

Each line is written by one `write` of a file opened for appending (`O_APPEND`, `0600`). No line
is changed in place.

## Who writes what

| Process | Where | Lines |
|---|---|---|
| `wake` | `crew_runtime_supervision.wake_crew` | `woken` (`started` or `queued`) on every wake that gave the crew a turn or queued one; it ends the crew's open wake conditions first. `wake_dropped` (`mid_turn`) and `wake_refused` (the reasons above) are one condition per crew, whatever issue woke it: written once, then `cleared` when the crew is woken. `number` is the issue or merge request the wake named, when it named one. |
| `merger` | `ee_merger._sweep_gitlab`, `_sweep_github`, from `run_builtin` | per merge request: `merged`, or `not_merged` with its reason, held while the reason is the same; a new reason ends the old one. After a whole run (the default branch and the handed-over designs' branches), what the run did not see again is `cleared`; a run that merging switched off stopped before the end of its list ends nothing it did not look at. The old sweep (`sweep_once`) writes nothing. |
| `step` | `ee_steps._activity_run`, after `_append_run` | `step_run` when a step's outcome (with its error code) is not the one of its last run; `ref` names the run. The same outcome again moves `seen_at` only. |
| `watcher` | `watch._activity_pass`, once per repository per pass | `pass_failed`, one per part of the pass that failed (`new issues`, `needs-you notes`, `list reconcile`, `routes`, `crew sweep`; a list reconcile that answers an `error` counts, as one that raises does); `pass_recovered` on the first pass that tried that part and it worked. A part a pass did not try (switched off, not due) keeps its failure. |
| `check` | `ee_should`: `check_repo` from `watch.py` once per repository per pass; `note_step` from `ee_steps.tick`; `note_issues` and `note_first_sight` from `crew_runtime.detect_new_work` on every pass, whatever the new-work switch (the page the pass read, else the open list of the cache), and from `crew_runtime._check_without_crews` for a repository of the factory with no live crew | `cannot` with the code of a state that holds, once; `cleared` when it ends. A changed cause ends the old line first, then writes the new one. A first sight is one line and holds nothing. (#711) |

## What holds now: `activity-open.json`

`{"version": 1, "open": {<key>: {process, event, reason, since, seen_at, text, binding, kind, number, crew_id, ref}}}`,
one entry per (process, binding, item, reason), written as a new file and renamed over the old one.
`condition` adds an entry and its line when the key is new; when it is there, it moves `seen_at` and
writes no line. `clear` removes entries and writes one `cleared` line each. The tab shows an entry
as "since 21:40, last seen 22:15".

## Bounds

As the step runs: past 5000 lines (`LINES_MAX`) or 2 MiB (`MAX_BYTES`), the file keeps its last
3000 lines (`LINES_KEPT`), at most 1 MiB, written to a new file that replaces it. The count of
lines is read from the file the first time after a start, so a restart does not let it grow past
the bound. Tested: `tests/ee/test_ee_activity.py`, `test_every_line_is_one_object_with_the_fields_and_the_file_stays_in_bounds`, `test_the_size_cap_holds_too`.

## Reads

- `GET /api/apps/issue-radar-ee/activity?process=&binding=&number=&limit=`: owner only
  (`ee_setup_routes._gate`), never an agent or an internal caller. Answers `{rows, open, last, repos}`:
  `rows`, the last `limit` lines (default 200, at most 500) newest first; `open`, what holds now
  (the entries of `activity-open.json`); `last`, per process `{at, ok, text}` of its last run since
  the gateway started (in memory, `null` before); `repos`, per binding id its repository
  `{provider, host, owner, repo}` from `roles.json`, for the tab's links and its repository filter.
  A filter reads up to 3000 lines back. A bad filter is 400 `bad_request`.
- `ee-gateway activity [process=<p>] [binding=<id>] [number=<n>] [limit=<n>]`: the door's read
  (`ee_door.do_activity`), default 20 lines. Each field is passed on only in its own shape (a time,
  a word of the log's vocabulary, a number, an id; `reason` only when it is one of this code's fixed
  words, `ee_activity.FIXED_REASONS` or a step run's outcome with its error code, else `other`), and
  `text` never:
  a merger reason can quote a check's name and a step's summary is free text, so the door builds
  its own line from the fields, and the sentences stay on the tab. See `agent-operations.md`.

A write that fails is a warning in the gateway's log and never fails the process it describes.

## What the gateway is set to do and cannot (#711)

The owner's decisions (2026-12-11): a check each pass, written on change; one function per state in
`backend/ee_should.py`, which the log, the pages and "Needs you" call, so the words are the same
everywhere; the two role states are "Needs you" rows; the issue and merge request pages show the
newest line about the item.

| Code | When | Text |
|---|---|---|
| `merging_no_merger` | "Merges here" is on (`ee_gateway.role_here`), no merger step for the repository in `steps.json`, and the repository is on GitHub (on GitLab the old sweep merges) | "Merging is on here and nothing merges: this repository has no merger step in this gateway's config." |
| `merging_shims_down` | "Merges here" is on, the repository has a merger step, and the app's shims are not installed | "Merging is on here and nothing merges: the app's shims are not installed on this gateway (see the Setup page), so no step runs." |
| `triage_no_crew` | "Triages here" is on, no triager step, and no live crew of the repository is a triage crew (`ee_triage`) | "Triage is on here and nothing is triaged: no crew with the role triager exists for this repository." |
| `triage_crew_paused` | as above, and every triage crew of the repository is paused | "Triage is on here and nothing is triaged: its triage crew Tess is paused." |
| `step_stopped`, `step_shims_down`, `step_off_here` | a step is due and `ee_steps.may_run` says no: the factory is stopped, the shims are down, or "Merges here" / "Triages here" is off or has no account | "The merger step is due and is not run: " and the cause (`ee_gateway.REASON_STOPPED` for a stop) |
| `no_crew_covers` | an open issue of the factory (with its scope label, when the repository has one) that no live crew's scope covers | "No crew takes this: no scope covers `factory, tier::2`." |
| `waiting` | an issue that crews' scopes cover and none can take now; per crew one cause (`crew_runtime.take_block`): `at_limit`, `mid_turn`, `acting_item`, or `draining` (the crew is draining, `ee_gateway.drain_reason`) | "Waiting: Cigar is at its limit of 3, Butterfly is in a turn." ("is working on another item" for an acting-phase item, "is finishing its work and takes no new issue" for a draining one) |
| `first_sight` | a crew or a scope seen for the first time: the matching open issues are marked as seen and nobody is woken | "Cigar: marked 4 open issues as seen; the next change wakes it." |

An issue line's key holds its text, so a changed cause is a new line and the old one is `cleared`.
The sweep reads one page of open issues, so only an issue that page shows can end: one that fell
off the page keeps its line until a page shows it no longer waiting. A repository with no binding
names its keys by its repository, so two such repositories never end each other's lines. A
waiting issue that is not in the repository's open list (the cache) closed, so its line ends,
unless it is newer than every issue of that list (the list was read before it was opened).
Each check of a repository also ends the lines of a step no longer in `steps.json` and every line of
a binding no longer in the role store: neither is seen again, so nothing else would end them.
`check_repo` sets the tab's top line for `check` ("Setup checks"): `<binding>: ok`, or the codes
that hold.
A check that fails is a warning in the gateway's log and never fails the pass it runs in.

- **"Needs you"** (`ee_needs_you`): `merging_*` and `triage_no_crew` are rows of the group
  "stopped", kind `role_idle`, with the action "Open settings". A triage crew a person paused is no
  row (the pause is that person's choice; the log still says it).
- **The issue and merge request pages** (`ui/issue-radar-ee/ee/ItemActivityLine.tsx`): the newest
  line about the item from `GET /activity?number=<n>`, of this repository's binding only, with a link
  to the tab filtered to it. No line about the item: nothing is shown.
- **The free hands table** (`ee_coverage`): a row whose crews are all busy has `why`, the
  `waiting` text with each crew's cause from `crew_runtime.take_block` on its open items (an acting
  item before a full limit), so the table and the issue say the same.
- **The door**: the codes are fixed words (`ee_activity.FIXED_REASONS`), so `ee-gateway activity`
  passes them on.

## Not here

Making "Merges here" and "Triages here" enough by themselves (#708); a first turn for a new crew on
creation; when an issue will be taken. No push updates; the gateway's log file itself is unchanged.
