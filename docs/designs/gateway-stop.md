# Stop, Hard stop and Resume for the factory on one gateway

- Status: accepted and built. Its one step (#166) merged into `feature/gateway-stop` and, with
  that branch, into `beta/v0.2` (`5809be57`, 2026-11-21). This text is a rewrite of the accepted
  design for two readers, the owner and the builders (#244). The rewrite changed no decision,
  step, check or name. As for operations B and D, the behaviours the build added are stated where
  their part is described, each marked "(added while it was built, #N)".
- Short design (T3, a behaviour change). Part of #97. Feature branch: `feature/gateway-stop`.
- Drain, a fourth control (a gateway or a crew finishes what it holds, then stops), is
  `docs/designs/gateway-drain.md` (#393).
- Path shorthands: `B/` is `apps/issue-radar-ee/src/kirocrew_ee/issue_radar/backend/`, `U/` is
  `apps/issue-radar-ee/ui/issue-radar-ee/`, `T/` is `apps/issue-radar-ee/tests/`. "Core" is Kiro
  Crew 0.12.1 as installed (`kiro_crew/`).
- Code read on `origin/beta/v0.2` at `0d1284d1` (2026-11-21). The accepted text was read at
  `5bfb9c4e`. The file and line facts are in "Code references"; the text points at them as
  (ref 3).

## Summary

The person runs a factory gateway (one running Kiro Crew with the Issue Radar EE app): crews
(agents) that work issues, a triager that sorts them and a merger that merges what passed.
Sometimes everything there has to stop at once: before an upgrade, while something looks wrong,
or before a removal. The person presses one of three controls, on the dashboard or with
`ee-config` (the gateway's command-line tool for its settings):

1. **Stop**: nothing new starts on this gateway. A crew turn that is running finishes on its own.
2. **Hard stop**: Stop, and every running crew turn is ended at once.
3. **Resume**: everything is as it was before Stop, and every live crew is woken at once.

What they end up with: one line on every page that says the factory is stopped, by whom and
since when, and how much is still finishing. The state survives a restart and an update. Chats
the person opened themselves (a design chat, Investigate) are never stopped, and nothing the
crews wrote is lost: their claims on issues, their work records and their worktrees (the
checkouts they work in) stay.

## Motivation

Before this design the gateway had two switches, `triager` and `merger`: each says whether this
gateway runs that role (ref 1). Turning both off stops triage and merging, but the crews go on:
each crew has a wake loop, a timer in Kiro Crew's core that gives it a turn every few minutes,
and the watcher, the app's loop that reads the code host, wakes crews on new signals. To stop a factory the person had to
pause every crew by hand, one record each, and then unpause them one by one, which also loses
which crews they had paused on purpose. A crew turn that was running at that moment could not
be ended at all from the factory's pages.

So the person had no way to say "stop everything here, now" before an upgrade or a removal, and
no way back that keeps things as they were.

## Goals

- One control per gateway that stops everything the factory does there (Stop), one that also
  ends what is running (Hard stop), and one that starts it again as it was (Resume).
- The stopped state survives a restart and an update, and a file that cannot be read counts as
  stopped.
- Resume wakes every live crew at once, not at the watcher's next interval.
- The person can see on every page that the factory is stopped and how much is still finishing.

## Non-goals

- Stopping another gateway. Stop is per gateway: a second gateway on the same binding (the
  gateway's link to one repository) is not stopped.
- Stopping chats a person opened (a design chat, Investigate).
- Changing a crew's record, the two switches, claims, work records, worktrees or the crews'
  folders. Hard stop does not touch them either.
- Stopping the watcher's forge reads: the pages stay fresh while stopped.
- Changing `ee_gateway.step_runs`: `factory_state` (`GET /repos/state`) and the
  `merger_no_humans` warning read as before. Stop is shown by its own line.
- Stopping a background process a crew turn left running (see "Known gaps, accepted").

## Terms

- **Gateway**: one running Kiro Crew with the Issue Radar EE app; the factory runs there.
- **`ee-config`**: the gateway's command-line tool for its settings (`apps/issue-radar-ee/bin/ee-config`).
- **Binding**: the gateway's link to one repository on a code host.
- **Switches**: `triager` and `merger`, whether this gateway runs that role.
- **Claim, work record, worktree**: a crew's mark on the issue it works, its own notes of that
  work, and the checkout it works in.
- **Shims**: the gateway's wrappers of `git`, `glab` and `gh` that hand a crew its token by
  folder.
- **Stand, stand run**: the test GitLab and test machines where the factory is tried live before
  a release; a stand run is one such live try of an operation.
- **Crew**: an agent that works issues of one repository; its record holds `enabled`,
  `paused_reason` and `retired_at`. A **live** crew is enabled, not paused and not retired.
- **Crew turn**: one run of a crew's agent in its chat slot. A **slot** is the core's place for
  one chat; a crew's slot has a crew key (`crew_runtime_supervision._is_crew_slot_key`, ref 22).
- **Wake loop** (autonudge loop): the core's timer that gives a crew a turn every idle gap.
- **Grant**: the crew's auto-approve permission, held in memory while it runs unattended.
- **Watcher**: the app's loop that reads the forge every interval and, in its pass, wakes crews
  whose work moved (`watch.py`).
- **Step**: a job the gateway runs per repository, such as the `merger` or the `triager`; a
  `command` step runs a process, a `builtin` step runs inside the app. The **old merger sweep** is
  the merger that runs without a step (`ee_steps._legacy`).
- **Switch file**: `<app data>/gateway-switches.json`, which holds the `triager` and `merger`
  switches and, from this design, the Stop keys (ref 1).
- **Stand down**: take a crew's grant and switch its wake loop off (`stand_down`, ref 7).
- **`finishing`**: how many crew turns, steps and the old sweep are still running while stopped.

## Design

### The picture

The gateway has two states. The switch file says which one it is in.

```mermaid
stateDiagram-v2
    [*] --> Running
    Running --> Stopped: Stop (file written, crews stood down)
    Running --> Stopped: Hard stop (as Stop, then running turns ended)
    Stopped --> Stopped: Stop or Hard stop again (first who and when kept)
    Stopped --> Running: Resume (keys removed, every live crew woken)
    note right of Stopped
        no crew turn starts, no step runs;
        the watcher still reads the forge;
        a file that cannot be read counts as Stopped
    end note
```

Who talks to whom, for Stop and Resume:

```mermaid
sequenceDiagram
    actor P as The person
    participant UI as Dashboard or ee-config
    participant EE as The gateway's EE app
    participant Core as The core (slots, wake loops)
    participant W as The watcher
    P->>UI: Stop
    UI->>EE: PUT /gateway {"stopped": true}
    EE->>EE: write the Stop keys to the switch file
    EE->>Core: switch off each idle crew's grant and wake loop
    EE-->>UI: GET /gateway body (stopped, finishing)
    Note over EE,Core: every turn start and step start reads the file: none starts
    P->>UI: Resume
    UI->>EE: PUT /gateway {"stopped": false}
    EE->>EE: remove the Stop keys
    EE->>W: request_pass(resume=True)
    W->>Core: in that pass: loops back on, a turn for every live crew
```

The running example: the person is about to upgrade the radar on a gateway with two crews,
Andromeda (working an issue, its turn is running) and Bode (idle), and a merger step every
minute. They press Stop on the Overview. Bode is stood down at once; Andromeda's turn runs to its
end and no new one starts; the merger step does not run again. The Overview says "The factory is
stopped on this gateway by ada via dashboard at 10:00. 1 still finishing." A minute later
it says 0. After the upgrade they press Resume, and both crews get a turn in the next few
seconds.

### Where the state is kept

The switch file stays `version: 1` (decision 1).

1. While stopped it has `"stopped": true`, `"stopped_by": "<who>"` (a string, at most 255
   characters) and `"stopped_at": "<%Y-%m-%dT%H:%M:%SZ>"` (ref 2).
2. While running none of the three keys is there: Resume removes them, so a running gateway's
   file stays readable by an older EE.
3. `_read` accepts exactly these keys besides `version`, `triager` and `merger` (ref 3). Any other
   key, such as `lease`, stays invalid.
4. `state()` adds `stopped` (bool), `stopped_by` and `stopped_at` (`None` while running) (ref 4);
   `stopped` is true while `problem` is set. The exact-dict asserts in `T/ee/test_ee_gateway.py`
   are updated.

`set_switches` and the new `set_stopped(on, who)` both read and write the whole file under
`ee_gateway._lock`, and each keeps the keys it does not change (ref 5): `set_switches` keeps the
three Stop keys, `set_stopped` keeps `triager` and `merger`. The reason: a switch must never
resume. So `PUT /gateway {"merger": false}`, `ee-config gateway triager on` and `ee-config apply`
with a `gateway:` record (`ee_config._gateway`) never resume. A second Stop or Hard stop while
stopped keeps the first `stopped_by` and `stopped_at`. The `gateway:` record of a config file
cannot carry `stopped` (it stays an unknown key, `config_invalid`), export never writes it, and
`add-gateway.sh` is unchanged (a missing key is running).

**Who.** `<who>` is `request.get("user")` when the core set it, otherwise the gateway's OS user
(`getpass.getuser()`), followed by ` via dashboard` or ` via ee-config` (ref 6). The CLI sends
`"via": "ee-config"` in the body; the dashboard sends nothing. Since #337 a dashboard Stop on a
local gateway names the person's code host login instead of the OS user, and the Overview says
"<login> on the dashboard" or "a terminal on this machine (user <name>)";
`apps/issue-radar-ee/docs/modules/config.md` states both.

### Stop

1. `set_stopped(True, who)` writes the file (ref 5).
2. Before the answer, every crew of every connected repository (`store.list_connected_repos()`)
   whose slot is not running is stood down at once: `stand_down` with `REASON_STOPPED`, grants
   first, then the loop, as `suspend_crews` does in `B/crew_runtime_supervision.py` (refs 7, 8,
   21). The reason: an armed loop could otherwise fire on the core's own timer before the next
   watcher pass.
3. From then on `ee_gateway.crew_off_reason` answers `REASON_STOPPED` ("the factory is stopped on
   this gateway") for every crew, before the triager and shim checks (ref 9). The paths that
   already ask it then act as for `triager off`: no wake, the watcher's pass revokes again, a turn
   that starts anyway reads its crew as paused, and `GET /crew` answers `paused_reason` without
   writing the record.
4. `_capped_run_chat` (`B/crew_runtime_session.py`), the one place a crew turn starts, checks
   `ee_gateway.stopped()` before `_run_chat` and starts no turn while stopped (ref 10). This covers
   a prompt queued on the slot before Stop and a turn waiting for a permit: such a prompt is
   dropped and logged (`issue-radar-ee: crew <id>: turn not started, the factory is stopped`).
   Resume wakes the crew anyway (decision 6).
5. `POST /crew/wake` (`B/crew_routes.py`) maps `REASON_STOPPED` to 409 `gateway_stopped` (ref 11);
   before, every reason but the shims' mapped to `triager_off`.
6. Steps: `ee_steps.may_run` answers false while `ee_gateway.stopped()`, for every step and for
   the old sweep (`binding` `None`) (ref 12). "Run now" (`B/ee_steps.py`, its refusals) checks
   `gateway_stopped` first, before the shims and `merging_off`, for every step, and answers 409
   `gateway_stopped` (ref 13).
7. Crew sessions are the slots whose key is a crew key (`crew_runtime_supervision._is_crew_slot_key`,
   ref 22). A design chat or Investigate is not a crew, so nothing here reaches it.

A step's last "may it start" check and its start are one action with Stop: Stop and Resume hold
`ee_gateway.transition` while they write, and a step takes `ee_gateway.starting()` for that last
check, so a step either starts before the Stop lands (and Hard stop can then end it) or sees the
stop and is logged `stopped` without starting (added while it was built, #226; ref 14).

### Hard stop

Stop comes first: the file and the stand-down come before any turn is touched (ref 15). Then:

1. For every slot in `state._slots` with a crew key that is `running`, concurrently
   (`asyncio.gather`): `core_compat.stop_slot_turn(state, slot, source="ee-hard-stop",
   escalate=True)`, and the core's subagent manager `cancel_for_parent(<slot key>)` for its
   sub-agents (refs 16, 17).
2. The answer comes after those calls return.
3. One task, kept in `ee_gateway._hard_task`, waits `ee_gateway.HARD_STOP_WAIT_SECS = 20` (ref 18)
   and calls `stop_slot_turn` again only for the crew slots that are still `running` with
   `_stop_state == "soft_pending"`, and only while the gateway is still stopped (ref 19). A new
   Hard stop cancels and replaces the task; Resume and the app's stop cancel it.
4. A Hard stop while already stopped does all of this again.

Steps, after the turns (ref 20):

1. Hard stop puts each key of `ee_steps._procs` (the running `command` steps) into a new set
   `ee_steps._hard_stopped`.
2. On a worker thread it kills each one's process group with `_kill_group`: SIGTERM, then after
   `KILL_GRACE_SECS` SIGKILL.
3. `_run_command` sees its key in the set and records `outcome: "stopped"`, `summary: "ended by Hard
   stop"`, instead of `failed`.
4. A step still preparing its worktree (git) finishes that, and `may_run` refuses its run.
5. A `builtin` run is left to end.

Why no core patch is needed: core 0.12.1 has
`kiro_crew.dashboard.chat_api.turn_stop.stop_slot_turn(state, slot, *, source, escalate, ...)`, the
function behind the chat's Stop button (ref 23). Its first call sends a cooperative cancel (ACP
`session/cancel`); the core itself turns a cancel that is not acknowledged into a hard reset of the
session (`stop_turn`); a call while the slot's `_stop_state` is `"soft_pending"` kills at once. It
does not clear the slot's queue ("Do NOT clear the queue here"), so this design gates turn starts
itself (Stop, item 4). The app already calls the core in-process (`B/crew_runtime_session.py`
imports `_run_chat`); a route reaches the slots through `request.app["state"]`.

`stop_slot_turn` is called through a new helper `core_compat.stop_slot_turn` (`B/core_compat.py`,
and a line in `docs/modules/core-boundary.md`) (ref 16). The builder checks whether the stock 0.12.0
core has it. On a core without it the helper returns `None`; Hard stop then does a plain Stop and
answers 200 with `hard_done: false`, and `GET /gateway` says `hard_stop: false`, so the page hides
the button. Such a Hard stop ends nothing, steps included (added while it was built, #166 review;
ref 15).

One Stop, Hard stop or Resume runs at a time, whole: a Resume never runs between a Hard stop's
file write and the turns and steps it ends, and it waits for a Hard stop in progress to finish
(added while it was built, #166 review; ref 24).

### `finishing`

The number of slots in `state._slots` with a crew key that are `running`, plus
`len(ee_steps._running)`, plus 1 while the old sweep (`ee_steps._legacy`) is not done (ref 25).
Counted on the event loop on each `GET /gateway`.

### Resume

1. `set_stopped(False, who)` removes the keys, and `_hard_task` is cancelled (ref 26).
2. The watcher gets a request: `watch.request_pass(resume=True)` sets a new `asyncio.Event` that the
   watch loop waits on together with its interval (`asyncio.wait_for(event.wait(), interval)` in
   place of `asyncio.sleep(interval)`) (ref 27). A request before the watcher's first wait is kept
   (added while it was built, #226).
3. The pass runs as usual over `store.list_connected_repos()`. In it, for each repository,
   `crew_runtime.sweep_repo` runs the watchdog over the crews it keeps, which switches each live
   crew's wake loop back on (ref 28).
4. With the resume flag the pass then calls `wake_crew` (reason "the factory was resumed") for
   every live crew of the repository that the pass did not wake (ref 29). The accepted text had
   this at the end of `sweep_repo`; it was built as `crew_runtime.wake_on_resume`, called by the
   watcher's `_poll_once` right after `sweep_repo` for the same repository, also when the sweep
   failed (#220).
5. The triager and merger switches decide as before what runs.

Doing the wake inside the watcher's own pass keeps one pass at a time (nothing else calls
`sweep_repo`), so its cursors and the wake-inflight carry are not raced.

A switch that goes on asks for the same waking pass, so the triager and the crews start at once,
not at the watcher's next interval (added while it was built, #239; ref 30).

### What fails, and what then

1. **A file that cannot be read.** It counts as stopped (decision 1). Resume then answers 409
   `gateway_switches_invalid` with the problem and writes nothing (ref 26). Stop and Hard stop still
   work and rewrite the file with triager and merger off, as `set_switches` does. The text of
   `gateway_switches_invalid` in `GET /setup/check` says that the factory is stopped as well.
2. **A restart while stopped.** Nothing to do: the gates read the file, and a gateway that comes up
   with `stopped: true` starts no crew turn and no step.
3. **A turn that ignores the cancel of Hard stop.** The second call after the wait kills it (Hard
   stop, item 3).
4. **A core without `stop_slot_turn`.** Hard stop is a plain Stop with `hard_done: false`, and the
   page hides its button.
5. **Halfway through Stop** (the file written, some crews not yet stood down): the turn gate and
   the steps' gate already read the file, so nothing new starts, and the watcher's next pass stands
   down the rest.

### The `/gateway` route

`GET` and `PUT /gateway` leave `ROUTES` in `B/ee_setup_routes.py` (whose `_handler` runs a function
in a thread with the body only and writes its own audit line) for an async handler of their own,
registered in `register_routes` as `ee_pull_files.handle` is (refs 31, 32). It runs `_gate` first
(owner only, CSRF, JSON), passes `request.app` and `request.app.get("state")` to `ee_gateway`, and
writes exactly one `_audit` line itself. Bodies (ref 33):

- `{"triager"?: bool, "merger"?: bool}` as before (op `gateway_put`);
- `{"stopped": true}` (op `gateway_stop`), `{"stopped": true, "hard": true}` (op
  `gateway_hard_stop`), `{"stopped": false}` (op `gateway_resume`), each with an optional
  `"via": "ee-config"`;
- anything else, also `stopped` mixed with a switch or `hard` without `"stopped": true`: 400
  `bad_request`.

The answer is `GET /gateway`'s body (plus `hard_done` for Hard stop).

**Audit.** `_audit` gets an optional `who` that goes into its `resources` (ref 34). Each of the three
actions writes one line with its op and `who`. A non-owner is refused by the core's owner gate
before the body is read; that stays the line it was (`gateway_put`, denied).

### The CLI and the setup check

`apps/issue-radar-ee/bin/ee-config` (ref 35):

1. `ee-config gateway stop`, `ee-config gateway hard-stop` and `ee-config gateway resume` take
   exactly one word and send the `PUT /gateway` above with `"via": "ee-config"`; the
   `triager|merger on|off` pairs stay.
2. `ee-config gateway` prints a third line after `merger …`: `stopped by <who> at <time>` or
   `running`.
3. The `--home` fallback without a token accepts the three keys in its file regex and prints the
   same line.

`install.sh`'s `sb_state` accepts the three keys and adds `"stopped": bool` to `sandbox.state.json`
(ref 36). `GET /setup/check` has a warning `gateway_stopped` while stopped (ref 37).

### What the person sees

- `U/ee/GatewayStopButtons.tsx`: "Stop" and "Hard stop" while running, "Resume" while stopped.
  Hard stop asks once ("End every running crew turn now? Their work in the folders stays."); it is
  hidden while `hard_stop` is false. Mounted in the Overview's title row (`U/views/OverviewView.tsx`,
  one `// EE:` import and one line) and in `GatewayBlock` (`U/ee/SetupPage.tsx`) (ref 38).
- `U/ee/GatewayStoppedLine.tsx`: while stopped, one line "The factory is stopped on this gateway by
  <who> at <time>. <n> still finishing." with "Resume". Mounted with one `// EE:` line at the top of
  `U/views/OverviewView.tsx`, `U/components/CrewList.tsx`, `U/views/CrewPageView.tsx`,
  `U/views/PipelineDashboardView.tsx` and in `GatewayBlock` (ref 38). It reads `GET /gateway` every
  5 s while `finishing` is above 0, else every 30 s.
- One react-query key `[...KEY, 'gateway']`, shared with `GatewayBlock`; `setGateway` and
  `GatewaySwitches` (`U/ee/setupTypes.ts`) get the new fields and bodies.
- `U/ee/WakeNowButton.tsx` and the Steps panel's Run now show the 409's sentence.
  `U/ee/StepsPanel.tsx` gets `stopped` in its outcome map.
- Every sentence is in `U/ee/setupCopy.ts` and `U/ee/forkEnglish.json`.

### Known gaps, accepted

- A process a crew turn left running (a background command) can still reach the forge through the
  shims after Hard stop: the shims hand out tokens by folder and do not read Stop.
- A prompt dropped by the gate in `_capped_run_chat` is not kept for later; Resume's wake replaces
  it.
- A stand run on 2026-11-21 saw crews without a turn for 23 minutes after a Resume on a gateway
  that had just been moved; three later passes on an unmoved gateway did not show it (#252).

## Decisions

The accepted design gave each decision as its choice only, in a table. The options and their
costs below are written for this rewrite from the design's own text ("Goal", "What stays" and the
behaviour it describes); where it gives no reason, that is said. No choice changed.

1. **Where is the state kept?** Keys in `<app data>/gateway-switches.json` (format in "Where the
   state is kept"). A file that cannot be read counts as stopped (fail closed, as the two switches
   count as off).
   - Options: (a) keys in the switch file; (b) a file of its own; (c) a setting in the app's store.
   - Cost: (a) needs `_read` to accept three more keys and both writers to keep each other's keys.
     (b) and (c) are a second place a gate must read, and a restart or an update could find the two
     out of step; the accepted design records no other cost for them.
   - Choice: (a). One file is read by every gate, the CLI's `--home` fallback and `install.sh`.
2. **What does Stop cover?** Every crew of this gateway in every repository, the `merger` and
   `triager` steps, the old merger sweep. The watcher's forge reads go on.
   - Options: everything the factory runs on the gateway; or only the crews.
   - Cost: only the crews leaves the merger merging on a gateway the person meant to stop.
     Stopping the forge reads too would leave the pages stale while stopped.
   - Choice: everything the factory runs, not the forge reads.
3. **What happens to a running turn on Stop?** It runs to its own end. No steer is sent. No queued
   prompt starts after it.
   - Options: let it finish; or send it a steer to wrap up; or end it.
   - Cost: letting it finish keeps the gateway busy until the turn ends (`finishing` shows how
     long). A steer is a prompt the crew may follow or not. Ending it is Hard stop's job.
   - Choice: let it finish; Hard stop is there to end it.
4. **How does Hard stop end a turn?** `stop_slot_turn` on every running crew slot, concurrently;
   after `HARD_STOP_WAIT_SECS` (20) a second call kills what still runs. The crew's sub-agents are
   cancelled too.
   - Options: the core's own `stop_slot_turn` (cancel, then kill); or a core patch that kills at
     once.
   - Cost: the core's function gives a turn up to 20 s to stop on its own and needs a second call
     for one that does not. A patch is a change to the core that every core update must carry.
   - Choice: the core's function, through `core_compat`, with the second call after the wait.
5. **What does Hard stop do to running steps?** A `command` step's process group gets SIGTERM, then
   SIGKILL; the run is logged `stopped`. A `builtin` step (the merger) runs to its end.
   - Options: end every step; or end `command` steps and let `builtin` ones finish.
   - Cost: a `builtin` run is in the app's own process and has no process group to end; ending it
     halfway could leave a merge half done.
   - Choice: end `command` steps, let `builtin` ones finish.
6. **What does Resume do?** It removes the keys, then the watcher runs a pass at once, and in it
   every live crew gets a turn through `wake_crew`, also a crew with nothing due.
   - Options: wake every live crew at once; or let the crews come back on their own timers.
   - Cost: waking every crew spends one turn each at once. Waiting leaves a crew idle up to its
     idle gap after the person pressed Resume.
   - Choice: wake every live crew at once, inside the watcher's own pass.
7. **What is the API?** `PUT /gateway {"stopped": true}` (Stop), `{"stopped": true, "hard": true}`
   (Hard stop), `{"stopped": false}` (Resume). `GET /gateway` adds `stopped`, `stopped_by`,
   `stopped_at`, `finishing`, `hard_stop`.
   - Options: the same route as the switches; or a route of its own (`/gateway/stop`).
   - Cost: the same route needs bodies that cannot be mixed (400 `bad_request`); a route of its own
     is one more route the CLI, the UI and the owner gate must know.
   - Choice: the same route, `PUT /gateway`.
8. **Where does the stopped line show?** Overview, the crew list, a crew's page, the Pipeline
   board, the setup page's "This gateway" block.
   - Options: everywhere the person looks at crews or the gateway; or only the setup page.
   - Cost: only the setup page leaves a person on the Overview wondering why nothing moves.
   - Choice: the five places listed.

## Steps

### Step 1. Stop, Hard stop and Resume, end to end

One merge request into `feature/gateway-stop`, built on `beta/v0.2`, needing nothing else. It does
everything in "Behaviour in detail" and the docs: `apps/issue-radar-ee/docs/modules/config.md`
("Two gateways on one binding (T22)"), `wake.md`, `merger.md` (the `stopped` outcome), `ui.md` and
`core-boundary.md`.

Screenshots come from `apps/issue-radar-ee/ui/shots`: new views `gw-run`, `gw-stopped` and
`gw-hard-ask` in `ee-shots.tsx` with a `GET /gateway` fixture, light and dark, attached to the merge
request.

Tests: crew turns use `_FakeState` and `_FakeSlot` (`T/up/ee_issue_radar_crew_runtime_helpers.py`)
with `running = True`, and `core_compat.stop_slot_turn` monkeypatched with a recorder that sets
`slot._stop_state = "soft_pending"`; "ignores the cancel" means `running` stays true, and the kill is
the second recorded call. `T/ee/test_core_compat.py` gets one test with the core function and one
without.

Done when these tests pass (EE backend, install and UI suites, the commands `bash
tools/selected-tests.sh` prints):

1. After Stop, an idle crew's grants and loop are revoked before the answer (no watcher pass in
   between); a watcher pass wakes no crew; Wake now answers 409 `gateway_stopped`; a due step does
   not run; Run now answers 409 `gateway_stopped`.
2. After Stop a running crew turn is not revoked by the pass and ends normally; a prompt queued on
   its slot does not start after it; `GET /gateway` counts the turn in `finishing` until it ends.
3. After Hard stop a running crew turn is cancelled once; one that keeps running is called again
   after the wait (shortened in the test); a Resume during the wait means no second call; a running
   `command` step's process is gone and its run logged `stopped`.
4. After Stop then Resume, a crew the person paused before Stop is still paused and its record is
   byte-identical; the triager and merger switches have their values from before Stop; every live
   crew, also one with nothing due, gets a turn in the pass Resume asked for, before the interval.
5. While stopped, `PUT /gateway {"merger": false}`, `ee-config gateway triager on` and `ee-config apply`
   with `gateway: {merger: off}` leave the gateway stopped; a config with `gateway: {stopped: ...}` is
   `config_invalid`.
6. A switch file with `stopped: true` read at start-up (a fresh `ee_gateway` cache) keeps every crew
   and step stopped; a file that cannot be read counts as stopped and Resume answers 409
   `gateway_switches_invalid` without writing.
7. A design chat slot and an Investigate slot get no cancel from Hard stop.
8. `PUT /gateway` from a non-owner answers 403 `owner_only`; each of the three actions writes one
   audit line with its op and `who`; a body mixing `stopped` with a switch is 400 `bad_request`.
9. `ee-config gateway stop`, `hard-stop` and `resume` send the right body; `ee-config gateway` and its
   `--home` fallback print the stopped line (`T/install/test_ee_config_cli.py`); the sandbox state
   carries `stopped` (`T/install/test_sandbox.py`, removed with the sandbox kind of install by #382).
10. UI (`apps/issue-radar-ee/ui/tests-ee/GatewayStop.test.tsx`): the Overview shows Stop and Hard stop
    while running and Resume while stopped; Hard stop asks once; the stopped line with its count
    shows on each screen of decision 8; Hard stop is hidden when `hard_stop` is false.

"Behaviour in detail" is the name the step had for what this rewrite puts under `## Design`, from
"Where the state is kept" to "What the person sees".

## Backward compatibility

- A running gateway's file has none of the three keys, so an older EE reads it as before.
- `add-gateway.sh` is unchanged: a file without the keys is running.
- A config file's `gateway:` record cannot carry `stopped`, and export never writes it, so configs
  move between gateways as before.
- `PUT /gateway` with a switch body behaves as before; only the new bodies are new.
- On a core without `stop_slot_turn` Hard stop is a plain Stop, and the button is hidden.
- `factory_state` (`GET /repos/state`) and the `merger_no_humans` warning read as before.

## Security considerations

- `PUT /gateway` is owner only (the core's owner gate, CSRF, JSON) and every action writes one audit
  line with its op and `who`.
- A file that cannot be read counts as stopped: a broken or edited file fails closed.
- A switch, `ee-config apply` or a config bundle cannot resume a stopped gateway.
- Stop takes each idle crew's grant before it answers, so no auto-approved turn runs on a stopped
  gateway; a turn that starts anyway reads its crew as paused.
- Known gap: a background process a crew turn left running can still reach the forge through the
  shims after Hard stop ("Known gaps, accepted").

## Alternatives considered

The accepted design names no alternatives; these are the ones its decisions and "What stays" rule
out.

1. **Pause every crew record.** Rejected: it writes the crews' records, so Resume could not tell a
   crew the person paused on purpose from one Stop paused, and a Stop would be undone crew by crew.
2. **Turn the `triager` and `merger` switches off.** Rejected: the crews go on, and Resume would have
   to remember the switches' old values.
3. **A core patch to end a turn.** Rejected: core 0.12.1 already has `stop_slot_turn`, and a patch
   would have to be carried through every core update.
4. **Stop on every gateway of the binding at once.** Not done: Stop is per gateway, and another
   gateway is stopped on that gateway.

## Open questions

None.

## Code references

Checked on `origin/beta/v0.2` at `0d1284d1` (2026-11-21). The accepted text was read at `5bfb9c4e`
and named functions and files without line numbers; the build (#166) and #194, #220, #226, #227 and
#239 were merged since. Path shorthands as at the top.

1. `B/ee_gateway.py:55`: `FILE = "gateway-switches.json"`; `:61`: `STOP_KEYS = ("stopped",
   "stopped_by", "stopped_at")`.
2. `B/ee_gateway.py:30-31`: the module text, the file carries `"stopped": true` with `stopped_by`
   and `stopped_at` while stopped.
3. `B/ee_gateway.py:95`: `_read`; `:113`: the Stop keys it accepts.
4. `B/ee_gateway.py:137`: `state()`.
5. `B/ee_gateway.py:186`: `set_switches`; `:201`: `set_stopped(on, who)`; `:70`: `_lock`.
6. `B/ee_gateway.py:589-593`: `_who`, the OS user from `getpass.getuser()`.
7. `B/ee_gateway.py:340`: `stand_down`; `:402`: `_stand_down_all`.
8. `B/ee_gateway.py:60`: `REASON_STOPPED = "the factory is stopped on this gateway"`.
9. `B/ee_gateway.py:316`: `crew_off_reason`, Stop first.
10. `B/crew_runtime_session.py:386`: `_capped_run_chat`; `:456-460`: no turn while stopped, the log
    line.
11. `B/crew_routes.py:1328`: `REASON_STOPPED` maps to `gateway_stopped`.
12. `B/ee_steps.py:177-184`: `may_run`, false while stopped.
13. `B/ee_steps.py:1542-1543`: Run now's 409 `gateway_stopped`.
14. `B/ee_gateway.py:76`: `transition`; `:227`: `starting()` (#226); `B/ee_steps.py:1168`, `:1319`,
    `:1441`: a step's last check inside `starting()`; `:1312`: a step that sees Stop after preparing
    its worktree.
15. `B/ee_gateway.py:475`: `stop`, the file and the stand-down first; Hard stop without the core
    function returns `hard_done: false` and ends nothing.
16. `B/core_compat.py:103`: `has_stop_slot_turn`; `:108`: `stop_slot_turn`; `:118`:
    `cancel_subagents`.
17. `B/ee_gateway.py:425`: `_end_turns`, concurrently, and the sub-agents.
18. `B/ee_gateway.py:65`: `HARD_STOP_WAIT_SECS = 20.0`.
19. `B/ee_gateway.py:444`: `_kill_late`, only `soft_pending` slots, only while stopped; `:455`:
    `_cancel_hard_task`.
20. `B/ee_steps.py:120`: `_hard_stopped`; `:189-195`: `hard_stop_steps`; `:1198-1206`: the run
    logged `stopped`, "ended by Hard stop".
21. `B/crew_runtime_supervision.py:77`: `revoke_crew_execution`, the grant then the loop;
    `:1143`: `suspend_crews`.
22. `B/crew_runtime_supervision.py:56`: `_is_crew_slot_key`.
23. Core `kiro_crew/dashboard/chat_api/turn_stop.py:469`: `stop_slot_turn`; `:831`: "Do NOT clear
    the queue here".
24. `B/ee_gateway.py:465`: `_actions`, one action at a time; `:504`: Resume cancels the task only
    once it took.
25. `B/ee_gateway.py:391`: `finishing`.
26. `B/ee_gateway.py:499-507`: `resume`; `:204-215`: a file that cannot be read, 409
    `gateway_switches_invalid`.
27. `B/watch.py:161`: `request_pass`; `:181`: `asyncio.wait_for(_pass_event.wait(), interval)`.
28. `B/crew_runtime_supervision.py:786`: `watchdog_cycle`; `:878`: a live crew's inactive loop is
    switched back on.
29. `B/crew_runtime.py:1691`: `wake_on_resume`; `B/watch.py:354-365`: called after `sweep_repo`,
    also when it failed.
30. `B/ee_gateway.py:618-624`: a switch that goes on asks for a waking pass (#239).
31. `B/ee_setup_routes.py:2966-2967`: `GET` and `PUT /gateway` registered on `ee_gateway.handle`.
32. `B/ee_gateway.py:599`: `handle`, `_gate` first, one audit line.
33. `B/ee_gateway.py:539-556`: `_parse`, the bodies and 400 `bad_request`.
34. `B/ee_setup_routes.py:139`: `_audit(..., who="")`.
35. `apps/issue-radar-ee/bin/ee-config:16`: the usage line; `:208`: the Hard stop body; `:106`:
    `stopped_line`.
36. `apps/issue-radar-ee/install.sh:1556`: `sb_state`; `:1530-1536`: the three keys.
37. `B/ee_setup_routes.py:2562`: the `gateway_stopped` warning.
38. `U/views/OverviewView.tsx:12-13`, `:123`, `:127`; `U/ee/SetupPage.tsx:26-27`, `:618-620`;
    `U/components/CrewList.tsx:23`, `:173`: where the buttons and the line are mounted.
