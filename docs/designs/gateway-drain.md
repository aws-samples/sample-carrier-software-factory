# Drain: a gateway or a crew finishes what it holds, then stops itself

- Status: built with #393, in one merge request into `beta/v0.2`. The owner (the person who runs
  this factory and decides for it) answered the four open
  choices on #393 (2026-11-24 22:15 UTC) and asked for this text; it adds to
  `docs/designs/gateway-stop.md` (the design of Stop, Hard stop and Resume, its section "Stop")
  and changes D1, the removal of an added gateway, in `docs/designs/operation-d-remove.md`.
- Path shorthands as in `gateway-stop.md`: `B/` is
  `apps/issue-radar-ee/src/kirocrew_ee/issue_radar/backend/`, `U/` is
  `apps/issue-radar-ee/ui/issue-radar-ee/`, `T/` is `apps/issue-radar-ee/tests/`.
- Code read on `origin/beta/v0.2` at `3bc07539` (2026-11-24).

## Summary

A gateway (one running Kiro Crew with the Issue Radar EE app) runs crews: agents that each take
issues of one repository, one turn (one run of the agent) at a time. A crew takes an issue by
claiming it: a claim comment on the issue and the `crew: in progress` label. A gateway that has to
go out of service has two ways today: Stop (running crew turns end on their own, nothing new
starts) and Hard stop (they end at once); Resume starts it again. Both leave the issues its crews took as they were:
claimed, with draft merge requests open, until the claim goes stale (the claim TTL, 48 hours).

Drain is a fourth control, next to Stop, Hard stop and Resume:

1. **Drain**: this gateway takes no new issue. Its crews work the issues they hold (a crew holds
   an issue while its own record of the issue is still open: not resolved, passed or yielded),
   through replies, CI, reviews, approvals and the merge. Each crew that holds no issue is paused
   (stopped until someone resumes it: its record holds `enabled: false` and a reason) with the
   reason `drained: the gateway drains`, one after another as their issues end (#484). The triage
   crew (the crew that gives new issues their tier label) keeps working and is never paused by
   it. When no crew of the gateway holds an issue and no crew turn is
   running, the gateway goes to Stop by itself.
2. The same for one crew: **Drain** beside Pause on the crew page.
   When the crew holds no issue, it pauses itself with the reason `drained`.

A drain waits as long as the issues take. Resume ends it and runs again the crews the gateway's
drain paused; a crew paused by a person, or by its own drain, stays paused. Stop and Hard stop
work on a draining gateway as they do on a running one.

## Motivation

A turn is not an issue. Stop finishes turns, not the work behind them, so a gateway taken out of
service leaves claimed issues no other gateway's crew takes for 48 hours (#393). Removing an added
gateway (D1, the first of the three removals of `operation-d-remove.md`; an added gateway is a
second gateway of the factory) began with a Hard stop and could only list the open merge requests
it left.

## Goals

- One control per gateway, and one per crew, that lets the work it holds finish and then stops.
- No new issue is taken while draining, enforced by the app and not only asked of the crew.
- The person sees on every page that the gateway drains, by whom, since when, and how many issues
  are left.
- D1 (remove an added gateway) starts with Drain.

## Non-goals

- A time limit. Decided: a drain waits gracefully, for as long as it takes. The person who wants it now uses
  Stop or Hard stop.
- Handing back an issue that waits for a person. Decided: it waits for the answer, for the
  merge and finishes the merge (approvals included), and forces no stop until the issue is
  done. A claim in `awaiting-reply` (a work item that waits for a person's answer on the
  issue) holds the drain like any other.
- A drain across gateways. As Stop, Drain is per gateway.
- Draining the triager (the crew that gives new issues their tier label) or the merger (the step
  that merges what passed its checks): they keep working, so the merges a drain waits for happen.

## Terms

- **Owner**: the person who runs this factory and decides for it (on #393, the one who answered the
  four choices).
- **Gateway, crew, turn, claim**: as in "Summary".
- **Triager, merger**: the gateway's two roles besides its crews: a triage crew that gives new
  issues their tier label, and the step that merges what passed its checks.
- **Pause**: a crew's own stop on its page; the crew record holds `enabled: false` and a
  `paused_reason`, and the crew gets no turn until it is resumed.
- **Grant and loop**: what lets a crew take turns unattended: its auto-approve permission (the
  grant, held in memory) and the core's timer that gives it a turn every idle gap (the loop).
  Pause takes both away.
- **Added gateway**: a second gateway of the factory, made from a second-gateway bundle; it runs
  crews but no triager and no merger.
- **D1, D2, D3**: the three removals of `operation-d-remove.md`: an added gateway, one
  repository, everything.
- **Waiting phases**: the work-item phases in which a crew waits on someone else:
  `awaiting-ci` (its merge request's checks), `awaiting-merge` (the merger or a person) and
  `awaiting-reply` (a person's answer on the issue).
- **Stop, Hard stop, Resume**: the three controls of `gateway-stop.md`.
- **Switch file**: `<app data>/gateway-switches.json`, the gateway's own file with the `triager`
  and `merger` switches and the Stop keys (`gateway-stop.md`, "Where the state is kept").
- **Watcher**: the app's loop that reads the code host every interval and, in its pass, wakes the
  crews whose work moved (`B/watch.py`).
- **Nudge**: the text a crew's turn starts with: its scope, its open items and its rules
  (`B/crew_runtime_prompt.py`).
- **Ledger, work item**: a crew's own record of its work, one work item per issue with a phase
  (`claimed`, `implementing`, `awaiting-ci`, … `resolved`).
- **Crew-level sweep**: a crew's ledger write with no issue number, which says the crew looked
  at the queue and took nothing; it belongs to no issue, so a drain never refuses it.
- **Finishing**: the number of crew turns and steps still running on the gateway, which
  `GET /gateway` and `ee-config gateway` print (`finishing: <n>`); `ee-config remove` refuses
  while it is above 0.
- **Scope-label and new-issue wakes**: the watcher's wakes of a crew for an issue that came into
  its label scope or was opened.
- **Hold**: a crew holds an issue while the issue has an open work item in the crew's ledger, one
  whose phase is not terminal (`crew_store.TERMINAL_PHASES`: `resolved`, `skipped`, `yielded`,
  `handed-back`, `preempted`). A pass to a person (`skipped`) holds nothing: the crew has already
  released the claim.
- **New issue**: a number the crew holds no open work item for.
- **Draining**: the state between Drain and the Stop that ends it.

## Design

### The picture

```mermaid
stateDiagram-v2
    [*] --> Running
    Running --> Draining: Drain
    Draining --> Draining: Drain again (first who and when kept)
    Draining --> Running: Resume
    Draining --> Stopped: no crew holds an issue (the watcher's pass)
    Draining --> Stopped: Stop or Hard stop
    Running --> Stopped: Stop or Hard stop
    Stopped --> Running: Resume
    note right of Draining
        no new issue is taken;
        crews, triager and merger keep working
    end note
```

### Where the state is kept

The switch file `gateway-switches.json` (Stop, "Where the state is kept") gets three more keys:
`"draining": true`, `"draining_by"` and `"draining_at"`, with the same rules as the Stop keys (all
three or none, `draining` only ever `true`, `draining_by` a string of at most 255 characters,
`draining_at` `%Y-%m-%dT%H:%M:%SZ`). A file never holds the Drain keys and the Stop keys together;
one that does is not a valid switch file and counts as stopped, as any file that cannot be read.

- `state()` adds `draining`, `draining_by` and `draining_at` (`False`, `None`, `None` while not
  draining).
- `set_draining(who)` writes the Drain keys. A second Drain keeps the first `draining_by` and
  `draining_at`. On a stopped gateway it raises 409 `gateway_stopped`: Resume first.
- `set_stopped(True, who)` on a draining gateway removes the Drain keys and writes the Stop keys
  (a drain ends in Stop). `set_stopped(False, who)` (Resume) removes either set.
- `set_switches` keeps the Drain keys as it keeps the Stop keys: a switch never ends a drain.

An older EE reads a file with the Drain keys as not valid, so it counts the gateway as stopped.
Decided: an older core does not matter; failing closed is the safe side.

The crew record gets one field, `draining_since` (`""` when not draining, else when the drain
began, ISO 8601 UTC). `set_crew_draining(on)` sets or clears it; `set_crew_paused` clears it in
both directions, so a pause or a resume ends a crew's drain.

### No new issue

The reason, `ee_gateway.drain_reason(crew)`: "the factory is draining on this gateway" while the
gateway drains, "this crew is draining" while the crew does, else `None`. While it is set:

1. **The route refuses a claim.** `PUT /crew/work` with a `number` the crew holds no open work item
   for and a `phase` that is not terminal answers 409 `draining` ("… take no new issue; finish the
   ones you hold"); so does such a write with no `phase`, which would open an item too. A write on
   an issue the crew holds, a terminal phase (a pass, a yield) and a crew-level sweep go through.
   This is the check the drain rests on: the nudge and the wakes below only
   save the crew a wasted turn.
2. **The nudge says so.** `crew_runtime_prompt` adds the line "Draining: <reason>. Take no new
   issue; finish the ones you hold, through replies, CI, review and the merge." and, with no open
   item, replaces "Pick up new work if you are under your limit." with "Draining: take no new
   issue."
3. **No new-work wakes.** The watcher sends no `scope-label` or `new-issue` wake to a draining
   crew. Its marks are kept, so Resume (or the crew's drain ending) wakes it for what came in.
   Mention wakes and every wake on an issue it holds stay.

Nothing else changes: the crews keep their loops and grants until a crew holds no issue and is
paused ("The end of a drain", #484), `crew_off_reason` is unchanged, the
triager and the merger run, and a crew still fixes CI, a conflict or a review on its own merge
requests (decided). A triage crew is not held by the gateway's drain, only by its
own: the triager keeps working while the gateway drains, so new issues still get their tier.

**A claim posted when the drain began.** The brief has a crew post its claim comment first and
record `phase: claimed` right after, so a turn that picked an issue before the drain began can post
the comment and then be refused the record. In order:

1. The crew posts its claim comment and adds `crew: in progress`.
2. It records `phase: claimed`; the route answers 409 `draining`, with what to do.
3. It deletes its claim comment.
4. It takes `crew: in progress` off.
5. It records `phase: yielded` for the number; the route takes it, because `yielded` is terminal.

The brief's claiming step says the same. So no claim stays on the issue that the ledger does not
hold.

### The end of a drain

At the end of each watcher pass (`watch._poll_once`), `ee_gateway.drain_pass(state)`:

1. Every live crew of every connected repository whose record has `draining_since` and that holds
   no issue is paused with the reason `drained` (`set_crew_paused_if`), and its grant and loop are
   taken as Pause takes them. While the gateway drains, every other live crew but a triage crew
   that holds no issue is paused the same way with the reason `drained: the gateway drains`
   (#484). A crew with a turn running is paused on a later pass. Resume
   (`ee_gateway.resume_gateway_drained`) runs again the crews paused with that reason only; a
   list of repositories it cannot read is logged and Resume still succeeds.
   Both writes are compare-and-set (`crew_store.set_crew_paused_if`): under the crew record lock
   the pause is written only if the crew still runs and its own drain is as the pass read it, and
   the resume only if the reason is still `drained: the gateway drains`. A person's pause or a
   crew drain that lands between the pass's read and its write is kept.
2. When the gateway drains, no crew of any connected repository holds an issue and no crew turn
   is running, it runs Stop with `who` = `the drain asked by <draining_by>`. A turn that runs may
   still try to claim, and the route refuses it only while the gateway drains, so the Stop waits
   for a pass with no turn running. The stopped line then reads "The factory is stopped on this
   gateway by the drain asked by ada via dashboard at 11:40."

A repository whose crews or ledgers cannot be read counts as holding issues, so the drain waits
rather than stopping over work it could not see. Retired crews hold nothing.

### An upgrade or a move of a draining gateway

An upgrade (`install.sh factory upgrade`, operation B) of a draining gateway:

1. It reads `GET /gateway`, which says `draining`.
2. It sends its own Stop, which replaces the drain.
3. It waits until nothing is finishing.
4. It installs the new release and starts it.
5. It sends its own Resume.
6. It sends Drain again (`via ee-config`, so `draining_by` names the upgrade), because step 1
   said `draining`; the drain goes on.

A run cut off between steps 2 and 5 does not know of the drain any more; the person drains again.
A move's pause (`install.sh factory pause`, operation C) ends a drain: the move carries no drain to
the other machine.

### The routes and the CLI

- `PUT /gateway {"draining": true, "via"?: "ee-config"}`: Drain (op `gateway_drain`, one audit
  line with `who`). Anything mixed with it is 400 `bad_request`.
- `GET /gateway` adds `draining`, `draining_by`, `draining_at` and `held`: the number of issues the
  gateway's crews hold, counted only while draining (`null` otherwise).
- `POST /crew/drain {"owner", "repo", "id", "draining": bool}` -> `{"crew"}`: a crew's Drain and its
  undo. Not agent-reachable, as Pause.
- `ee-config gateway drain` sends Drain; `ee-config gateway` prints `draining since <time> by <who>,
  <n> issue(s) held` in place of `running`; the `--home` fallback accepts the three keys.

### What the person sees

- `U/ee/GatewayStopButtons.tsx`: "Drain" while running, beside Stop and Hard stop. Drain asks once:
  "Take no new issue on this gateway, and stop it once its crews' issues are done?" While draining:
  "Resume", "Stop" and "Hard stop".
- `U/ee/GatewayStoppedLine.tsx`: while draining, "The factory is draining on this gateway, asked by
  <who> at <time>. <n> issue(s) still held." with "Resume".
- The crew page: "Drain" beside Pause while the crew runs; while it drains, "Draining since <time>"
  and "Stop draining".
- Every sentence is in `U/ee/forkEnglish.json`: `apps.issueRadarEe.gateway.*` for the gateway,
  `apps.issueRadarEe.crews.*` for the crew page.

### D1: removing an added gateway

D1 (`operation-d-remove.md`) removes an added gateway: a second gateway of the factory, which runs
crews but no triager and no merger. Its second step becomes:

1. When `ee-config gateway --home <home>` already prints `stopped by …`, go to step 5.
2. `ee-config gateway drain --home <home>`.
3. Tell the person how many issues the gateway's crews hold (`ee-config gateway --home <home>`
   prints `draining since <time> by <who>, <n> issue(s) held`) and that the removal waits for them.
4. Check again until `ee-config gateway --home <home>` prints `stopped by the drain asked by …`.
   When the person says "right now", run `ee-config gateway hard-stop --home <home>` instead, as
   before.
5. Wait until `ee-config gateway --home <home>` prints `finishing: 0`: a crew turn that still runs
   after the Stop makes `ee-config remove` refuse (`gateway_finishing`).

D2 (one repository) and the main gateway's part of D3 (everything) are unchanged: they Hard stop.

## Decisions

1. **Where is the drain kept?** Three keys in the switch file, never with the Stop keys. Options:
   (a) the switch file; (b) a mode key `state: running|draining|stopped`. Cost: (b) rewrites what
   every gate, the CLI and `install.sh` read for Stop. Choice: (a), the shape Stop already has.
2. **What holds a drain?**
   - Options: (a) every open work item, `awaiting-reply` and `awaiting-merge` included, with no
     time limit; (b) the same, but an issue parked on a question to a person is released at once;
     (c) either, with a time limit that falls back to Hard stop.
   - Cost: (a) can wait as long as a person takes to answer or approve, and the line shows how many
     issues are left. (b) hands a half-done issue to another gateway's crew, which starts it again
     from the question. (c) ends work a person was about to answer.
   - Choice: (a), the owner's answers 2 and 4 on #393 ("wait for the response, wait for the merge
     … don't force stop until the issue is complete"; "drain is gracefully waiting forever").
3. **May a draining gateway still work its own merge requests?**
   - Options: (a) yes: a rebase, a CI fix or a review answer on a merge request of an issue it
     holds; (b) no: its merge requests wait as they are.
   - Cost: (a) needs no rule of its own, since those are writes on issues it holds. (b) leaves a red
     or conflicted merge request that nobody fixes, so the drain never ends.
   - Choice: (a), the owner's answer 3 on #393 ("yes sure").
4. **How is "no new issue" enforced?** By the write route (409 `draining`), with the nudge and the
   wakes as help. Options: the nudge alone; the route. Cost: the nudge alone is advice a crew may
   miss; the route refuses a write the crew can read and act on.
5. **Who ends the drain?** The watcher's pass, with Stop. Options: a timer of its own; the pass.
   Cost: a timer is one more loop to stop and restart; the pass already reads every crew.
6. **How does D1 end the work in flight?**
   - Options: (a) Drain first, Hard stop on the person's "right now"; (b) Hard stop first, as
     before.
   - Cost: (a) makes the removal wait as long as the issues take. (b) leaves the removed gateway's
     claims and draft merge requests for the first gateway's crews to find after the claim TTL.
   - Choice: (a), as #393 asks: an added gateway's repositories stay served by the main gateway, so
     its issues can finish first.

## Steps

One step, #393: everything above, with the docs (`docs/modules/config.md`, `ui.md`, `wake.md`)
and `skills/kirocrew-factory/remove.md`. Done when these tests pass:

1. A draining gateway: `PUT /crew/work` claiming a new issue answers 409 `draining`; a write on a
   held issue, a pass and a sweep pass; the nudge carries the drain line; no `scope-label` wake.

   after: nothing
2. The watcher's pass with an open item leaves the gateway draining; after the item is resolved
   the pass stops it, `stopped_by` names the drain.

   after: 1
3. Resume during a drain is running; Stop during a drain is stopped with the Drain keys gone; Drain
   on a stopped gateway answers 409 `gateway_stopped`; a switch keeps the drain.

   after: 2
4. A draining crew is refused a new claim, keeps its held issue, and is paused `drained` by the
   pass once it holds none; Pause and resume clear `draining_since`.

   after: 3
5. `ee-config gateway drain` sends the body; `ee-config gateway` prints the draining line; the
   `--home` fallback reads the keys.

   after: 4
6. UI: Drain shows while running and asks once; the draining line and Resume show while draining;
   the crew page's Drain and Stop draining.

   after: 5
7. `remove.md` names `ee-config gateway drain` in D1 before `ee-config remove`.

   after: 6

The order of the steps above, as their `after:` lines give it:

```mermaid
flowchart LR
  s1
  s1 --> s2
  s2 --> s3
  s3 --> s4
  s4 --> s5
  s5 --> s6
  s6 --> s7
```

## Backward compatibility

- A gateway that never drains has none of the new keys: an older EE reads its file as before.
- A draining gateway's file reads as stopped to an older EE (fail closed).
- `PUT /gateway` keeps its bodies; only `{"draining": true}` is new.
- A crew record without `draining_since` reads as not draining.

## Security considerations

- Drain is owner only on `PUT /gateway` and `POST /crew/drain`, and writes one audit line.
- A crew cannot drain or undrain itself: `POST /crew/drain` refuses an agent caller.
- Draining adds a refusal to the write route and takes nothing away.

## Alternatives considered

1. **Release parked issues at once.** The issue's first text asked for it; the owner chose to wait
   for the person's answer instead (owner answer 2).
2. **A time limit that falls back to Hard stop.** Rejected by the owner (answer 4).
3. **Pause every crew and let the issues go stale.** That is today's Stop and the defect.

## Open questions

None.

## Code references

On `origin/beta/v0.2` at `3bc07539`.

1. `B/ee_gateway.py`: `_read`, `STOP_KEYS`, `set_stopped`, `set_switches`, `stop`, `_parse`,
   `handle`.
2. `B/crew_routes.py`: `_handle_crew_work` (the write route), `_handle_crew_pause`.
3. `B/crew_runtime_prompt.py`: the nudge's "Open work items" lines.
4. `B/crew_runtime.py`: `_scope_wakes` and `_new_issue_wakes`, called per live crew.
5. `B/watch.py`: `_poll_once`.
6. `B/crew_store_records.py`: `_DEFAULT_CREW`, `_validated_crew_patch`, `set_crew_paused`, `set_crew_paused_if` (#484).
7. `apps/issue-radar-ee/bin/ee-config`: `gateway stop|hard-stop|resume`, `stopped_line`,
   `switches_from_file`.
8. `skills/kirocrew-factory/remove.md`: D1.
