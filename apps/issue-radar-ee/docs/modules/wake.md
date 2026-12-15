# Wake

When a crew takes a turn, and what that costs.

## Upstream

- A crew wakes on a timer, default 86400 s (once a day, #611), allowed range 15..86400 s. Every tick is a full turn: reread, "nothing to do", sleep.
- The watcher already polls the forge without a model, every ~60 s.
- A new crew gets no first turn on creation; it waits for the first timer tick ([#18489](https://github.com/kirodotdev/KiroCrew/issues/18489), team answer: needs an RFC).
- Cost of idle patrol on our test stand: $6–11/h for one crew, about 90% of all spend in a week (~$134 of ~$150). On the same stand from 2026-11-01: ~31k credits a day, 71% of it nine idle crews patrolling every ~5.5 min with ~700k-token contexts (all on claude-opus-5.5). Upstream issue for idle crew cost: kirodotdev/KiroCrew#20552; fix PRs #25435 and #22123 are drafts (as of 2026-11-06).

## EE

- A wake or nudge turn talks only on the tracker (#141, the brief's "Where you talk"): a question goes into an issue or merge request comment; for a question the crew waits on it keeps its claim and the gateway sets the needs-human label (`needs-human.md`, "A crew's question (#585)"), while a pass gets the label from the crew, and the turn ends with `nothing_to_do` or one line, never with `[OPTIONS: ...]`, `suggest_followup`, `ask_question` or `send_message`. The turns arrive as dashboard messages, whose prompt asks for those; the owner does not read crew chats. A message that is neither a wake nor a nudge is the owner's own, and the crew answers it in the chat.
- A crew opens one merge request per item, ready from the start, and pushes to it until CI is green (#480, the
  brief's "Opening the PR"). A red pipeline or a blocking review says it is not ready: the merger merges it, or
  names the approval it waits for, only once CI and the reviews pass at its head, and "Needs you" shows it only
  then (`needs-you.md`). Before, from #193, a crew opened it as a Draft and marked it ready when green; a finished
  merge request then waited for that step (!482 on 2026-11-26). Kept from #193: no throwaway "probe" merge request
  first, and a green one is never closed to be opened again. Before #193 the crews kept a stored rule to open a
  probe: every change ran CI twice, and the probe's review comments were lost. The merger and "Needs you" still
  skip a draft, which a person may open by hand.
- A crew whose git is refused works through the code host's API with its own token (#386, the brief's
  "Reaching the repository"): git first; when git cannot fetch or push, a working copy from the archive of the
  target branch's head (plus the `export-ignore` files it needs, one by one), the `AGENTS.md` checks on it, commits
  through the API onto `crew/<name>/issue-<n>`, the merge request's own rebase to keep up; when neither works, it
  hands the issue back with the error word for word. Never another account's token, the person's login or a way
  round the sandbox; no commit before the checks; the issue comment says "git" or "API". Before, the brief named
  only git: on 2026-11-24 two of four crews on a gateway that refuses git over HTTPS and could not start SSH in the
  sandbox handed their issues back at the first clone.
- A turn works its one item until the item waits on CI, a review or a person, or is done (#148, the nudge line and the brief's "When a turn may end"). Before, the nudge said "advance ONE item": crews ended a turn after one step with the item still `implementing` and then sat out `crew_idle_secs`. `tools/idle_stops.py --home <KIROCREW_HOME>` counts such idle stops per crew from the crew log (`turn/completed` with `end_turn` while an item is in an acting phase) and the wait after them. On 2026-11-19 03:00 to 2026-11-20 03:00 UTC: Factory 18 stops (66 min idle), Bode 22 (185 min), FactoryAI 13 (40 min).
- Our PR [#22123](https://github.com/kirodotdev/KiroCrew/pull/22123) is carried in our code: the watcher wakes a crew on signals. Observed signal reasons: `#N human answered`, `requester-replied, merge`.
- Fallback timer: the per-repo setting `crew_idle_secs` in the EE settings, default 86400 s (once a day), settable from 15 to 86400 s. Since #611 the default is the store's own (`crew_store_records.DEFAULT_SETTINGS`, `crew_runtime_session.DEFAULT_IDLE_SECS`), so a repository connected before #477, with no settings file, has a day too; a value stored in a repository's settings file is kept. Connecting writes no settings file any more (#477 wrote 86400 for a new repository). The example config `docs/examples/issue-radar-ee.yaml` sets 86400 s.
  The watcher's pass sets each crew's loop to this value, so an interval changed by hand on the loop itself is set
  back at the next pass: the setting is the one place to change it.
- Upgrade note (#611, replacing #477's): a repository with no `crew_idle_secs` of its own now wakes its crews once a day; one
  whose settings file holds a value keeps it. To set a stored value to a day, use the repository's settings page or its config (`settings:
  crew_idle_secs: 86400`). Watch first, for a day at the old value: `tools/timer_catches.py
  --home <KIROCREW_HOME> --hours 24` lists no timer catch, and each stalled wake (`stalled_wakes`
  in `GET /crews`, Factory Costs) names a change some signal missed. The release's
  `UPGRADE-NOTE.md` takes this line in its note merge request (`tools/app_versions.py`: a change
  to the note is the release's).
- Upgrade note: builds between the re-fork and E0 did not keep `crew_idle_secs`. A value still in a repository's
  settings file from before (the settings page or an older build wrote it) takes effect again after the upgrade,
  at the watcher's first pass. Check the setting if the crews' fallback turns change pace after an upgrade.
- Two gateways on one binding (T22, `config.md`): both wake their crews, which share
  the issues through their claims. A triage crew whose repository's triager row has no account
  of its own on this gateway gets no signal wake, idle loop or Wake now (409 `triager_no_account`,
  #568); one whose repository's "Triages here" is off (#496, "Merging and triage") the same, with
  409 `triage_off`. There is no gateway-wide triager switch.
- Pause and Resume on a crew's page (#654, `POST /crew/pause`). A pause keeps what the watcher knew about the crew's items: their marks in `crew-signals.json` are not updated while it is paused, and not removed. The pass removes a mark only when its item is closed, or its crew is retired or deleted. Resume (`"paused": false`) gives the crew no turn of its own: it asks the watcher for a pass at once (`watch.request_pass`). That pass compares the kept marks with the code host and wakes the crew for what changed while it was paused (`pr-comment`, `ci-changed`, ...), as for any crew. A resumed crew that holds an item in a working phase (`claimed`, `investigating`, `implementing`, `addressing-review`) is marked in `crew-resume.json`, the file of the factory's Resume below (#653), with `"by": "crew"` (`crew_resume.mark_crew`), and woken for it, `#N: you hold it in <phase>; you were resumed`, at each pass until a wake starts a turn. A resumed crew with nothing changed and nothing held takes no turn. A pause drops the crew's mark. Every write of `crew-resume.json` takes one lock per repository (`crew-resume.lock`) and reads the file again inside it, and a pass settles only the marks it read (`crew_resume.settle`), so a Resume or a pause during a pass is not lost or undone. The route answers `{crew}`, and the page says "Resumed. The crew takes a turn as soon as something waits for it." Before, from #337, Resume gave the crew one turn at once (reason `resumed by the operator`) and answered `woken`, and a pause lost the marks as soon as another crew of the repository was swept: after Resume the items were seen as new, a first mark wakes nobody, and a crew whose resume turn did not start waited for its timer, a day since #611.
- `POST /crew/wake` (Wake now): a turn now, through the same path as signals. The UI button reports "Woken", "Busy — not woken" (crew mid-turn) or "Wake failed"; it is disabled on a paused crew. Wake requests in flight are tracked in `crew_wake_inflight.py`.
- Stop (#166, `config.md`, "Stop, Hard stop and Resume"): while the factory is stopped on this gateway no crew is woken, Wake now answers 409 `gateway_stopped` (the button says "Factory paused"), and a turn queued on a crew's slot does not start. Resume asks the watcher for a pass at once (`watch.request_pass`), and at the end of that pass a live crew the sweep did not wake gets a turn (`crew_runtime.wake_on_resume`) only when it holds an item in a working phase (`claimed`, `investigating`, `implementing`, `addressing-review`) -- work a turn cut by Stop, Hard stop or an upgrade left half done -- with the reason `#N: you hold it in <phase>; the factory was resumed` (#653). A crew holding no such item gets no turn, so Resume and an upgrade no longer spend a turn per idle crew. The wake is recorded in `crew-resume.json`; a wake that started no turn (the crew was mid-turn, the wake failed) is given again at the next sweep pass, until a turn starts.
- Drain (#393, `config.md`, "Drain"): a draining crew, or every crew of a draining gateway but its triage crews (the triager keeps working; only a triage crew's own drain holds it), gets no `scope-label` or `new-issue` wake (its marks stay, so the end of the drain wakes it for what came in); mention wakes and the wakes on the issues it holds go on, and its loop keeps running while it holds an issue; once it holds none the drain pass pauses it (`drained`, or `drained: the gateway drains` for the gateway's drain, #484). Its nudge says `Draining: <reason>. Take no new issue; finish the ones you hold …`, and `PUT /crew/work` refuses a new claim (409 `draining`).
- After a gateway restart (#51) the app gives every live unattended crew its auto-approve grant back as the watcher
  starts, before its first sleep (`crew_runtime.restore_trust_at_start`, `watch._restore_crew_trust`). Before, the
  grant came back at the watcher's first pass, a poll interval later, while the core fired a loop that was overdue at
  the restart at once. That turn asked for its first tool approval, nobody answered, and after 180 s the core declined
  it and held the loop ("paused for approval"). A held crew shows "Awaiting approval" in the crew list (`GET /crews`
  `status: awaiting_approval`, read off the core's `loop.approval_stalled`), and its page has a note with Resume
  (`GET /crew` `approval_stalled`; `POST /crew/approval/release`, not open to a crew). Resume gives the grant back,
  then ends the hold, so the next cycle runs soon and asks for nothing.
- What each signal reads on GitLab (#446, `crew_runtime.fingerprint_item`; one issue read and one merge request read per due item, plus the merge request's timeline where named):
  - `requester-replied`: the issue's comment count (`user_notes_count` of the issue).
  - `ci-changed`: the merge request's head pipeline (`head_pipeline.status` of `GET merge_requests/:iid`, the detail the sweep reads anyway). Before #446 the checks came only from the batched enrichment, which on GitLab hands its rows back unchanged, so every item had `checks: null` and no crew was ever woken for CI.
  - `review-verdict`: the merge request's own timeline (`GET merge_requests/:iid/discussions`): GitLab's system notes "approved this merge request" (`approved`), "requested changes" (`changes_requested`) and "unapproved this merge request" (clears it). Read on every due cycle in `awaiting-ci`, `addressing-review` and `awaiting-merge`, since an approval is not known to move the merge request's `updated_at`; a failed read keeps the verdict it had. Before #446 it read `list_issue_timeline` with the merge request's number, which on GitLab is the issue of that number.
  - `pr-comment` (new, GitLab only; GitHub is unchanged): the merge request is open, its comment count (`user_notes_count`) grew, and one of the new comments in its timeline (plain or inline on the diff) is not by one of the app's own accounts (every crew, the merger, automation: the logins the human-answer check reads). The AI reviews write their verdict as a comment; the merger's "not merged" note and the crew's own answer wake nobody. An author that cannot be read counts as someone else's.
  - `merge-conflict`, `pr-merged`, `post-merge-comment`: the merge request detail, as before.
  - A signal whose wake started no turn (the crew was mid-turn, the wake failed) keeps the item's previous mark, so the next sweep finds the same change and wakes again. Before #446 the new mark was written before the wake, and a change that came mid-turn was lost; only the new-work signals were kept (`settle_new_work`).
  - How new work reaches a crew (`scope-label`, `new-issue` for a crew with an empty scope; `crew_runtime.detect_new_work`). These wakes run only while the repo setting `crew_wake_on_new_work` is true, which is the EE default (#455, `config.md`). from the first page of open issues, an issue in the crew's scope is free when it carries neither the claim label nor the needs-human label, is not in the shared skip index and is not one of the crew's own items. A crew that can take one (`crew_runtime._can_take`: no turn running, no item in an acting phase, fewer open items than its `max_open`) is woken for every free issue, also one it was woken for before, at most 5 of those named again per wake plus every new one. A busy crew is woken only for an issue it has not been told about (`seen` in `crew-wake-checks.json`), as before. The first sight of a crew or of a changed scope records what is there and wakes nobody; the next sweep wakes a free crew for that backlog. A crew that reads such an issue and does not take it records a pass, or it is woken for it on every sweep (the brief's "When someone asks you"). Before #446 a crew was woken for an issue once, and one it did not take in that turn (it was busy with its own item; another crew took the issue and handed it back; it finished its item later) waited for the idle timer.
  - `tools/timer_catches.py --home <KIROCREW_HOME> --hours 24` lists, per crew, the timer turns (`[auto-nudge cycle N]`) that moved an issue to another phase, with the issue, the two phases and the time: each is something a signal should have told the crew. It also lists, under `claims`, the timer turns whose first ledger write is a claim: new work found by patrol, not by a wake. On the crew Carina, 2026-11-24 23:00 to 2026-11-25 23:00 UTC, before this change: 228 timer turns, 24 catches (17 from `awaiting-ci`, 4 from `awaiting-merge`), 1 claim.
- The stall check (#477, `crew_stall.py`), in the same sweep and with no model call, is the
  net under the signals. It wakes a crew with `#N stalled (<cause>)` in two cases:
  - **a working phase with no turn**: the item is in `claimed`, `investigating`,
    `implementing` or `addressing-review`, the crew has no turn running, and its last turn
    ended more than 15 minutes ago;
  - **a change no signal read**: the item waits (any other open phase), its issue or merge
    request changed on the forge more than 15 minutes ago (the issue's or the merge request's
    `updated_at`, the pipeline's state, a comment count), and the crew took no turn since.

  One wake per item and change: a second one needs a new change, or another 15 minutes of a
  working phase with no turn. A wake that started no turn is found again by the next sweep;
  a crew another signal woke in the same sweep gets no stall reason. A paused, draining or
  stopped crew follows the rules of its other wakes. An item that waits on a person with no
  change on the forge is never woken. A change the crew made itself is no stall: a new
  reading counts as someone else's change only when the reading before it was taken after
  the crew's last turn ended (an item is read on its phase's cadence, up to 5 minutes, so a
  write in a turn may first be read after it); a reading taken while the turn runs, or while
  the item is in a working phase, starts no clock either. A wake that started a turn counts as
  the crew's activity at once, so a turn shorter than a sweep is not missed. When the last turn ended is not read
  from a log: the sweep sees each minute whether the crew's slot is running, and the last
  minute it did is the end of its last turn. A crew seen first counts as having just ended
  one, and so does every crew after more than 30 minutes with no sweep (a restart, a stopped
  gateway; the watcher's longest poll interval is 5 minutes), so nothing wakes for the time
  nobody watched. State and counts are in `crew-stall.json` beside `crew-signals.json`. `GET /crews`
  gives each crew `stalled_wakes` (`count` and the `last` wake's `number`, `cause`, `at`)
  for the last 24 hours. Factory Costs splits "Crew patrol, idle" into turns the timer started
  and turns a signal started, and counts the stalled wakes of its window.
- `merge-conflict` (#149): on GitLab the signal is the merge request's own conflict, `has_conflicts: true` or a
  `detailed_merge_status` of `conflict` or `need_rebase` (the client's `conflicted`, `gitlab_normalization._conflicted`).
  A merge request that is only not ready to merge (`ci_still_running`, `ci_must_pass`, `not_approved`,
  `discussions_not_resolved`, `draft_status`, ...) is no conflict, and GitLab still checking is none either. On
  GitHub it stays `mergeable: false` or `mergeable_state: dirty` (`crew_runtime._is_conflicted`).

## Verified (stand, 2026-10-22/23)

No idle turns during the night; crews woke only on signals and Wake now.

Measured latency (session journals of Alpha, Beta, Triage and GitLab MR timestamps; small tasks, so a lower bound):

| Stage | Time | Measured on |
|---|---|---|
| Forge event → crew wakes | 61–62 s | merge `ee/service!1` 20:15:55 → Alpha turn 20:16:57; merge `ee/service!2` 20:26:10 → 20:27:12 |
| Wake → first model reply | 2–10 s | 2–4 s warm session, 9–10 s first turn (cold kiro-cli) |
| Radar protocol before work: ledger, claim, worktree | 22–34 s | worktree created at +22, +27, +34 s |
| `git push` | +79 s | Alpha, turn 20:19:27 |
| MR opened | +95…128 s | Alpha `!1` +95 s, Alpha `!2` +109 s, Beta `!1` +128 s |
| End of turn | 128–151 s | ledger and comment after the MR |

Wake now → MR opened end to end: ~1:50 (Alpha), ~2:08 (Beta). No CI on these repos.

Observations from the same data:
- the longest reactive stage is forge polling: 60 s interval, 30 s average wait;
- cold vs warm session differs by 7–8 s;
- the radar protocol costs ~30 s and ~5 tool calls before the first line of code, plus 20–40 s after the MR;
- idle patrol turns (before the change) took 15–35 s with 4–8 tool calls; one Alpha turn (19:14) took 204 s with no task, waiting on GitLab.

Not measured: model vs tool share inside a turn (journals have only call start times), CI.

## Limits

- The timer cannot be turned off: the upstream range stops at 86400 s. Since #611 it is one day
  for every repository without a stored value, with the stall check as the net.
- A settings file written by any change of a repository's settings holds every setting, the
  default `crew_idle_secs` of that build too (`crew_store_records.write_settings`): such a 300 counts
  as stored and stays.
- There is no metric for "woke and found no work".
- The first turn on crew creation still needs Wake now.
