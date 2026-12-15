# Caches and the code host (#137)

What Issue Radar EE keeps on disk about a repository, how old it may get, and how it is
brought back in line with the code host. Every read goes through the repository's own
provider client (`provider.client_for`), so GitHub, GitLab and Azure DevOps take the same path.

## The list reconcile

The watcher (`watch.py`, the app's only always-on loop) runs `ee_reconcile.reconcile` for every
connected repository at its first cycle after the gateway starts and then every
`ee_reconcile.RECONCILE_SECS` (600 s), before the crew sweep, so a crew's briefing reads the lists
it just read. One pass makes three list reads (open issues, open merge requests and their
enrichment) plus one issue read per crew work item that looks closed (below).

- **Open issues**: `issues-cache.json` is rewritten, as `GET /issues?refresh=1` writes it.
- **Open merge requests**: `pulls-cache.json` is rewritten with the enriched list, as
  `GET /pulls?refresh=1` writes it. A list whose checks could not all be read is not written
  (its rows would read "checks unknown"); the cached rows that are no longer open are dropped
  from it instead, and the rows kept keep the time they were read. So a merged or closed merge
  request leaves the cached list after one pass either way.
- **A failed read** changes no cache. `ee_reconcile.freshness(key)` answers `reconciled_at` (the
  last pass that read everything; 0 until the first one) and `reconcile_error` (why the last pass
  failed, `""` when it did not). State is in memory: a gateway restart reads again at once.

The cached answers of `GET /issues` and `GET /pulls` (open lists) carry `age_sec` (how old the
cached rows are), `reconciled_at` and `reconcile_error`, so a page can say "as of <time>" and
that the last read failed.

## Age limits

| Cache | File | Limit | Past it |
|---|---|---|---|
| Issue detail | `issue-<n>.json` | 30 min (`store.ISSUE_DETAIL_CACHE_TTL_SEC`) | `GET /issue` answers from the cache with `refreshing: true` and reads the issue again behind the answer |
| Members | `members-cache.json` | 1 day (`store.MEMBERS_CACHE_TTL_SEC`) | `GET /members` the same, for the roster |
| Issue lists, open and closed | `issues-cache.json`, `issues-closed-cache.json` | 600 s (`routes.LIST_POLL_MAX_STALENESS_SEC`, by the payload's `fetched_at`) | `GET /issues` without `poll=1` (the UI's first read of a list) reads the list again before it answers, as a `poll=1` read past the limit does (#803); a younger copy still answers it |

The first two answers carry `age_sec`. One background read runs per item at a time
(`http_routes/items._again`); a failed one only logs, and the next read past the limit tries again.

## Work items closed on the code host

A crew's work item leaves its open phase only when the crew records it, and the gateway cannot
record into a crew's ledger: a ledger write goes into the crew's own session log
(`crew_store_ledger._require_crew_log`), which a stopped crew does not have. So after its list
read the reconcile marks every crew's open work item whose issue is done on the code host: the
issue is not in the open list and is `closed` when read on its own (a list can be capped). One
failed read skips that item only. A merged or closed merge request alone marks nothing (#649): an
open issue is not done because of its merge request. The marks are the app's own
`crew-forge-closed.json` (`crew_forge_closed.py`), the way a person's answer to a needs-human pass
is kept in `crew-answer-checks.json`.

A later pass that sees a marked issue open again (#649) gives it back to its crew when the crew is
working (`is_live`: not paused, stopped or retired) and has a free slot under `max_open`: the mark
is dropped, whatever made it, the item reads as the crew left it, and the crew is woken once with
`#N reopened` (the file's `reopened` list, cut once that wake started a turn). Otherwise the mark
is kept for good (`kept: true`): the item stays `resolved` and holds no slot, also once the crew
works again, and the issue is new work. Any free crew in scope is offered it, also a crew whose own
work on it is `resolved` (`crew_runtime.detect_new_work`). A mark made for a merge request before
#649 is given back the same way.

A crew whose log is locked (#772: `crew_store.CrewLogLocked`, raised by its ledger read when the
crew log's file lock is not taken, never read as an empty log; `crew_ledger_spec.md`) is skipped
in that pass: nothing of it is marked or given back, its items stay as they are, and the other
crews are read. The pass names it in `locked_crews` and in its error ("locked crew logs: <crew
ids>"), so `reconcile_error` says why; the next pass reads it again
(`tests/ee/test_reopened_issues.py::test_772_a_crew_log_that_stays_locked_is_never_read_as_empty`,
`::test_772_a_crew_log_locked_for_a_moment_is_waited_for_on_the_event_loop`).

`read_ledger` reads a marked item as phase `resolved`, `why` "closed on the forge" (or "merge
request !N merged on the forge" for a mark made before #649),
`closed_on_forge: true`, so it frees its slot (`open_slot_count`) and shows so on the crew page.
A mark counts only while it is newer than the item's own `last_progress_at`: a crew that records
on the item again (a reopened issue) is read as it recorded. At most 200 marks are kept per crew.

## Ledger reads

A crew's ledger is the fold of its crew log, continued from where the last read left it
(`fold_slot_warm`, about 15 ms warm against 0.2 s cold on a crew with ~300 events). One page used
to fold the same ledgers several times: its own for items, events, counts and evictions, and every
crew's (retired ones too) for the skip index, the recent passes and the answers.
`crew_store.one_fold_per_crew()` keeps each fold for one request; `GET /crew`, `GET /crews` and
`GET /needs-you` run inside it. Every ledger write drops what was kept, before and after, so a
read after a write in the same request folds again. Nothing is kept between requests.
