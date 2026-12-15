# Upgrade the factory gateway to a new release (operation B)

- Status: accepted on 2026-11-20. Its steps were filed as #207, #208 and #209 and are merged into
  `beta/v0.2`. This text is a rewrite of the accepted design for two readers, the owner and the
  builders (#223). The rewrite changed no decision, step, check or name.
- Sandbox kind removed by #382 (2026-11-24): `install.sh sandbox` is gone. A sandbox home (the
  folder `install.sh sandbox` made, marked `.ir-ee-sandbox`) is converted once into a factory home
  (the folder `install.sh factory` makes, marked `.ir-ee-factory`) with
  `install.sh factory convert --home <home>`. What this text says about the sandbox kind of install
  no longer holds.
- Short design (T3, a behaviour change). Part of #92 and #24. Its steps merge into `beta/v0.2`.
- Builds on `docs/designs/factory-lifecycle.md` (shorthand `L`) and its stand,
  `docs/designs/lifecycle-stand.md` (shorthand `S`). `E/` is `apps/issue-radar-ee/`.
- Code read on `origin/beta/v0.2` at `a768c225` (2026-11-21). The accepted text was read at
  `1ce9c04e`. The file and line facts are in "Code references"; the text points at them as
  (ref 3).

## Summary

Words used from here on, in short ("Terms" below has them in full): the **own gateway** is the
person's everyday Kiro Crew gateway, and its **agent** talks to the person; a **factory gateway**
is a separate gateway made by `install.sh factory`, with its own home and core (Kiro Crew
itself), that runs the crews; **Stop** pauses a factory gateway (running work ends, no new work
starts) and **Resume** undoes it.

The person has a factory gateway that works one or more repositories. A new release of the
package is out. The person says to the agent of their own gateway: "upgrade my factory gateway to
<zip>".

What happens:

1. The agent asks the person to confirm the zip's sha256, then to say yes to the upgrade. A
   factory can run on several factory gateways. The merger switch says whether a gateway merges
   what passed review: the first gateway has it on. An added gateway, made by operation C (which
   adds a gateway to a factory or moves one to another machine), has it off and runs crews only. On the first gateway the
   yes also confirms that every added gateway was upgraded already (#272).
2. The agent runs one command on the factory gateway, `install.sh factory upgrade`.
3. The command checks the new release, waits until no crew is working, installs the new release
   and checks that it works.
4. If the new release does not work, the command puts the previous release back and says which
   step failed.
5. On the first gateway, the agent tells the person to say "finish the upgrade on
   <repository>" in the factory gateway's chat. An added gateway ends at step 4: the added
   gateways go first and the first gateway last (#272).
6. That chat opens one merge request that brings the repository's copy of the factory up to the
   new release. The person approves it.

What the person ends up with:

- The factory gateway runs the new release of its three parts: the radar (the app that runs the
  crews), the installer's tools (the factory's scripts) and Factory Costs (a second app).
- The crews and the triager and merger switches (whether the gateway sorts new issues and
  merges) are as they were. The core (Kiro Crew itself) is as it was when the release is built
  for the same Kiro Crew, and the release's Kiro Crew when it is built for another one (#468).
- The repository holds the new release's factory files, merged by a person (after the first
  gateway's upgrade; an added gateway's upgrade ends with its gateway part).
- The person typed no command.

```mermaid
sequenceDiagram
  actor P as The person
  participant A as Own gateway's agent
  participant G as Factory gateway
  participant C as Factory gateway's chat
  participant F as Code host
  P->>A: upgrade my factory gateway to <zip>
  A->>P: is this the sha256?
  P->>A: yes
  A->>G: install.sh factory upgrade
  G->>G: check, Stop, wait until quiet, install, verify, Resume
  G->>A: result ok (or: the step that failed, previous release runs)
  Note over A,F: from here on the first gateway only; an added gateway ends above
  A->>P: say "finish the upgrade on <repository>" in the factory gateway's chat
  P->>C: finish the upgrade on <repository>
  C->>F: one merge request with the new factory files
  P->>F: approve
```

The core, Kiro Crew itself, was not upgraded in the beta (the milestone, "Not in the beta"): a
release built for another Kiro Crew version was refused before anything changed, with a message
that names the version found and the version needed (#170). Since #468 (v0.2.7, on Kiro Crew
0.13.1) the upgrade replaces it, with the same way back as the rest (section 2, steps 1, 7a and
10; section 5).

## Motivation

Before the steps of this design, the person had two ways to move a factory gateway to a new
release, and neither was safe.

1. Run `install.sh factory` again from the newer bundle. It stops the service, installs the app,
   replaces the tools and Factory Costs, and starts the service (ref 1). It has no way back: a
   failed install, or a gateway that does not answer after it, leaves the service stopped
   (ref 2). The person is left with a factory that does nothing and no message saying how to
   get the old one back.
2. Use `install.sh sandbox upgrade`, which has a way back (ref 3). It refuses a factory home,
   and it does not touch the tools or Factory Costs.

Stopping the service did not wait for a crew turn or a merger run (ref 4). An upgrade could cut
a crew in the middle of a push or the merger in the middle of a merge.

The repository's part had a tool, `tools/upgrade.py`, but no text told the agent when to run it
or how to bring the result to the person (ref 9, ref 10). The person had to know the steps.

The trial frame knew operation B by name and said its checks were not built (ref 11). Nothing
proved that an upgrade keeps a factory working.

## Goals

1. One sentence to the own gateway's agent upgrades the factory gateway. The person types no
   command.
2. No crew turn and no merger run is cut by the upgrade.
3. A failed upgrade leaves the previous release running, and says which step failed.
4. The crews and the switches stay as they were. The core stays when the release is built for
   the same Kiro Crew, and becomes the release's Kiro Crew when not, with the old core kept until
   the new gateway passed its check (#468).
5. The repository's part is one merge request a person approves.
6. A tester upgrades a real throwaway gateway with the new release and shows all of the above.
   That a failed upgrade puts the previous release back is shown by automated tests instead (#587).

## Non-goals

1. Upgrading Kiro Crew on its own, without a release of the package built for it: the core
   changes only to the Kiro Crew a release is built for (#468).
2. A sandbox gateway: `install.sh sandbox upgrade` stays as it is.
3. A release that notices a newer one and upgrades by itself.
4. A second factory gateway on the same repository: each is upgraded on its own (operation C).
5. The skill's text, the release note and the version message: other issues build them (see
   "Who builds what").

## Terms

- **Own gateway**: the person's everyday Kiro Crew gateway. Its agent talks to the person. It
  writes nothing on a bound repository (ref 18).
- **Factory gateway**: a separate gateway made by `install.sh factory`, with its own home,
  port, core and login service. It runs the crews, the triager and the merger.
- **Operation C**: adding a factory gateway to a factory, or moving one to another machine
  (`docs/designs/operation-c-add-and-move.md`).
- **First gateway** and **added gateway**: a factory can run on several factory gateways. The
  first gateway is the one with the merger switch on: it sorts issues and merges. An added
  gateway is made by operation C (`docs/designs/operation-c-add-and-move.md`) with the triager
  and the merger off, and runs crews only. A switch file that cannot be read counts as the first
  gateway (#272).
- **Home**: the factory gateway's folder. It carries the **factory mark**, a file that says
  `install.sh factory` made it. The home's **lock** (`sb_lock`) keeps two commands from running
  in it at once.
- **Core**: the Kiro Crew installation the factory gateway runs on, in `<home>-core`. The
  **previous core** is `<home>-core.previous` (and `<home>-core.previous-python`), where an
  upgrade that changes the core keeps the old one until it is done (#468).
- **The radar**: the Issue Radar EE app, the part of the factory gateway that runs crews.
- **The installer's tools**: the factory's scripts, kept in
  `<home>/apps/issue-radar-ee/data/package`, inside the app folder.
- **Factory Costs**: a second app of the factory gateway.
- **Bundle**: the unpacked release zip. It holds the app, the tools, Factory Costs and the
  checksum files `SHA256SUMS` (the bundle) and `MANIFEST.sha256` (the app).
- **Release N-1, release N**: the release that runs now and the one the person upgrades to.
- **Switches**: two on/off settings of the factory gateway, `triager` (sorts new issues) and
  `merger` (merges), kept in a file in the app's data.
- **Stop, Resume, Hard stop**: the factory gateway's own pause (#166). Stop lets running work
  end and starts no new crew turn or step; Resume undoes it; Hard stop ends running work at once.
  A Stop is recorded with `stopped_by` and `stopped_at`.
- **Finishing**: the number of crew turns and step runs still running after a Stop. **Quiet**
  means finishing is 0.
- **Setup check**: `GET /setup/check`, the factory gateway's list of problem codes.
- **Agent engine**: the program that runs the crews' agents (Kiro's `kiro-cli`, signed in with
  `kiro-cli login`). The gateway starts it a few seconds after it answers on its port.
- **`agent_not_ready`**: the setup check's code while the agent engine cannot run an agent: it
  is still starting, or it is not installed or not signed in (`EE/INSTALL.md`).
- **The copy**: what the upgrade saves in `<home>/upgrade-backup` before it installs, to put back
  on a failure. **The way back** is putting it back.
- **State file**: `<home>/factory.state.json`, how the last upgrade ended.
- **The repository part**: the factory's files inside the repository (`.kcfactory/`, or
  `factory/` in an older install), brought up to date by `tools/upgrade.py`.
- **Gate path**: a path that only a person can merge a change to.
- **Trial**: a live run of an operation by a tester on a stand, with check ids `it#…`.

## Design

### 1. The picture

The upgrade replaces three things on the factory gateway's machine and keeps the rest; a release
built for another Kiro Crew replaces the core too (#468).

```mermaid
flowchart LR
  subgraph Before["Factory gateway, before"]
    direction TB
    B1["radar N-1<br/>with data/ and tools N-1"]
    B2["Factory Costs N-1"]
    B3["switches, crews, Stop state<br/>(in the app's data)"]
    B4["core"]
  end
  subgraph After["Factory gateway, after"]
    direction TB
    A1["radar N<br/>with data/ and tools N"]
    A2["Factory Costs N"]
    A3["switches, crews<br/>unchanged"]
    A4["core<br/>unchanged, or the release's<br/>Kiro Crew (#468)"]
  end
  B1 -- replaced --> A1
  B2 -- replaced --> A2
  B3 -- kept --> A3
  B4 -- "kept, or replaced" --> A4
```

The repository is not touched by the gateway part. Its part comes later, as a merge request from
the factory gateway's chat.

**The running example.** The person's laptop runs a factory gateway for the repository
`acme/shop`, on release N-1. No one has stopped it. A crew is in the middle of a turn on issue
#12. The person downloads release N's zip and says "upgrade my factory gateway to
~/Downloads/release-N.zip". The sections below follow this case.

### 2. The gateway part

`install.sh factory upgrade` holds the home's lock and does the steps below, in order. The
numbers are the ones the "Steps" section and the state file use.

1. **Check, nothing changed yet.** The reason: a bad zip must be refused before the gateway is
   touched. The home has the factory mark. The bundle matches its `SHA256SUMS`
   (`fy_package_sync verify`) and the app its `MANIFEST.sha256` (`bundle_verify`). The bundle
   names its Kiro Crew (`core-patches/core-versions`); a bundle that names none is refused
   (#170). When that is another version than the core's, and not another tag of the same
   commit, the command says both and the core is replaced at step 7a (#468). The app next to the command must also be the one in the
   bundle's EE zip; another app is refused, so the upgrade never installs a release other than
   the one the person confirmed (added while it was built, #207; ref 20). A failure here ends with
   "nothing was changed".
2. **Note what is there.** The reason: step 9 must tell a new problem from an old one, and step
   10 must know who stopped the gateway. The command notes the installed commit
   (`data/package/COMMIT`), whether the gateway answers, whether it was already stopped and by
   whom, and the problem codes of `GET /setup/check` (`setup_check`). A gateway that does not
   answer, or whose `/setup/check` does not answer, is refused (`check`, nothing changed):
   without those problem codes step 9 has nothing to compare with, so it could not tell a new
   problem from an old one (added while it was built, #207; ref 20).
3. **Stop** the factory on this gateway. The reason: no crew may push and no merger may merge
   while the radar is replaced. The command sends `PUT /gateway {"stopped": true, "via":
   "ee-config"}`, with a dashboard token minted by the factory's own core, as `setup_check` signs
   in. It then writes its own mark into `factory.state.json`: `stopped: "upgrade"` with the
   `stopped_by` and `stopped_at` the gateway answered. A gateway that a person stopped stays
   stopped by that person, and the upgrade writes no mark for it. A radar that answers 400 has no
   Stop: the command refuses, nothing changed.
4. **Wait until quiet, in the mode the person chose** (#340, the owner's decision of 2026-11-23:
   the same holds for the upgrade). The reason: Stop starts no new work, but running work must
   end. The command reads `GET /gateway` every 10 seconds until `finishing` is 0. "When it
   suits" (`--when-it-suits`): no time limit, unless `--wait-quiet` names one; Ctrl-C or TERM
   while it waits calls the upgrade off (the gateway is resumed by the rule below, nothing is
   installed, `called_off`). "Right now" (`--now`): the move's Hard stop at once (the same one
   `install.sh factory pause --now` sends, `docs/designs/move-carries-state.md`, section 5,
   step 3), which names the crews whose turns it cut, then at most two minutes. Past a limit the
   command resumes the gateway, names how many still run, and ends with "nothing was changed".
   Without either option the command asks in a terminal and refuses with no terminal, except
   when the Update button of an earlier release runs it from `<home>/updates/` (that release's
   way: when it suits, at most 30 minutes). The wait also ends, resuming the upgrade's own Stop
   and changing nothing (`quiet`), when the Stop it waits under is ended or replaced, and when
   `GET /gateway` does not answer for 10 minutes; a Resume the gateway does not take is said,
   with `ee-config gateway resume`.
5. **Stop the service** (`fy_service_stop`).
6. **Copy for the way back** into `<home>/upgrade-backup`: the app folder with its `data/` (the
   tools are in it), `<home>/apps/factory-costs`, `<home>/app-src/factory-costs`, and the
   service file. The marker and the cut-off rule are the sandbox's (ref 3): a copy left by an
   upgrade that was cut off stays the one to put back. The marker is a file written only after
   the last part of the copy succeeded, so it says the copy is whole. The reason: a run cut off
   after the copy may have half-installed the new release, so the next run must put back that
   whole copy, never copy the half-installed app over it.
7. **Core, only when step 1 found another Kiro Crew** (7a, #468): `<home>-core-python`, then
   `<home>-core`, are renamed to the previous core, and the bundle's Kiro Crew is made in
   `<home>-core` by Kiro Crew's own installer, as `install.sh factory` makes a core
   (`fy_core_swap`, `fy_core_ensure`). A rename, not a copy: a venv names its own path in its
   scripts, so it runs only from that path. A failure here is the step `core`.
   **Install**: the app (`cmd_app`, with that core), the tools (`fy_package_sync copy`, then `check`), Factory
   Costs (`fy_factory_costs`). The switches file is not written, so the person's switches stay.
8. **Start** the service and wait for `/api/health` on loopback (`fy_wait_up`).
9. **Verify** the new build: `GET /setup/check` answers, and it has no problem code that step 2
   did not see. `gateway_stopped` is not counted, since the gateway is stopped on purpose. For
   some seconds after a start the check names `agent_not_ready` until the agent engine is up:
   while that is the only new code, the check is read again every 5 seconds for at most 120
   seconds, and any other new code fails at once (`setup_settled` in `install.sh`, #270).
10. **Resume**, unless step 2 found the gateway stopped by a person. A Stop left by a cut-off
    upgrade is resumed here, by the run that finishes. Delete the copy, then the previous core
    (#468: a run cut off between the two leaves only a previous core, which the next run deletes
    as left over). Write the state.

**Why the copy is still true at step 9.** The Stop state is a file in the app's data, so it holds
over the restart: the new radar starts no crew turn and no step before step 10.

In the running example: steps 1 and 2 pass, and step 2 notes that the gateway runs and is not
stopped. Step 3 sends Stop and writes `stopped: "upgrade"`. Step 4 sees `finishing` at 1 (the turn
on #12), waits 40 seconds, and sees 0. Steps 5 to 9 install release N and find no new problem.
Step 10 resumes, and the crews take issues again on release N.

```mermaid
sequenceDiagram
  participant U as install.sh factory upgrade
  participant G as Factory gateway (radar)
  participant S as State file
  U->>U: 1. check the bundle, the app, the core
  U->>G: 2. GET /setup/check, GET /gateway
  U->>G: 3. PUT /gateway stopped, via ee-config
  G-->>U: stopped_by, stopped_at
  U->>S: stopped: "upgrade", result: in_progress
  opt --now (#340)
    U->>G: PUT /gateway hard stop
  end
  loop every 10 s: when it suits with no limit (or --wait-quiet), right now at most 2 minutes
    U->>G: 4. GET /gateway
    G-->>U: finishing
  end
  U->>U: 5. stop the service, 6. copy, 7a. core (another Kiro Crew only), 7. install
  U->>G: 8. start, wait for /api/health
  U->>G: 9. GET /setup/check, no new problem
  U->>G: 10. PUT /gateway Resume (own Stop only)
  U->>S: result: ok
```

### 3. Who stopped the gateway

The upgrade must never resume a gateway that a person stopped. It must also finish a Stop of its
own that an earlier, cut-off run left behind.

1. The upgrade keeps its own Stop in `factory.state.json` (decided on #207, 2026-11-21).
2. A Stop it did not record there is a person's.
3. A Stop whose `stopped_by` and `stopped_at` are the ones that file records is an upgrade's own:
   an earlier upgrade was cut off between Stop and Resume (a killed command, a reboot). It does
   not count as "stopped before".
4. Just before it sends the Stop, the upgrade writes a pending mark into the same file:
   `stopped: "pending"` with `stop_sent_at`, the time it sends the Stop. The reason: a run can be
   cut off after the Stop but before step 3 writes its own mark. The next run then finds a Stop
   via ee-config within 60 seconds of `stop_sent_at`, takes it as the cut-off run's own, and
   resumes it at its end (added while it was built, #207; ref 14).

**One rule for every Resume in this design.** The command sends Resume only to undo a Stop that
is an upgrade's own: the one this run placed, or one a cut-off upgrade left. It never resumes a
gateway that a person stopped: not on success, not on a failed step, not when the wait for quiet
runs out, not after the previous release is put back. Wherever the text says "resumes", it means
under this rule.

```mermaid
stateDiagram-v2
  [*] --> Running
  Running --> Pending: step 3, pending mark written
  Pending --> StoppedByUpgrade: Stop sent, mark written
  Pending --> StoppedByUpgrade: run cut off, next run finds a Stop within 60 s
  Running --> StoppedByPerson: a person's Stop
  StoppedByUpgrade --> Running: step 10, or after the wait or the way back
  StoppedByPerson --> StoppedByPerson: upgrade runs, never resumes
  StoppedByUpgrade --> StoppedByUpgrade: run cut off, next run finds its mark
```

**Known gap, accepted.** A person who presses Stop while the upgrade's own Stop is on cannot be
told apart (a Stop over a Stop keeps the first record), and the upgrade resumes at its end. The
same holds for a person's `ee-config gateway stop` in the second between the upgrade's read and its
own Stop: both say "via ee-config". Telling them apart needs an operation id the radar records, a
radar change decision B did not take (#207). A Stop from the dashboard in that second says "via
dashboard" and is a person's.

### 4. The state file

`<home>/factory.state.json`, mode 0600, no secret, written at every end. The own gateway's agent
and the trial read it.

- `version`.
- `result`: `ok`, or the step that failed: `check` for step 1, `quiet`, `called_off` (the
  person called it off while it waited, #340), `stop`, `core` (step 7a, #468), `install`,
  `tools`, `start`, `verify`; `resume` when the new release did not take the Resume;
  `in_progress` between the Stop and the end.
- `commit`, `previous_commit`.
- `gateway`: `running` or `stopped`.
- `stopped`: `upgrade` with `stopped_by` and `stopped_at`, `person`, or null; `pending` with
  `stop_sent_at` for the moment between the pending mark and the Stop's answer (section 3).
- `triager`, `merger`, `time`.

Exit 0 only for `ok`.

### 5. What "fails" means

**The gateway part.** The upgrade fails when any of steps 5 to 9 does not pass. A failure in
steps 1 to 4 changed nothing, so there is nothing to put back. On a failure in steps 5 to 9 the
command:

1. stops the service;
2. when step 7a ran, renames the previous core back to `<home>-core` (what the new install left
   there goes), so the previous release is put back and started by its own core (#468), and
   deletes from the home the files only the new core writes that the home did not have at the
   copy (#485: Kiro Crew 0.13.1's endorsed copies in `config-provenance/endorsed`, which would
   refuse every save of the next upgrade, and the others `install.sh` lists in
   `FY_NEWER_CORE_FILES`);
3. puts the copy back: the app with data and tools, Factory Costs, the service file;
4. trusts and enables both apps again;
5. starts the service and waits for `/api/health`;
6. resumes, unless a person had stopped the gateway before;
7. writes the failed step into the state file and exits 1.

The message says which step failed and that the previous release runs.

If the previous release does not start either, the state says `gateway: stopped`, the copy is
kept, and the next run puts it back first.

A run cut off with a previous core there (#468), with the copy for the way back whole: the next
run, under the home's lock and before anything else,

1. puts the previous core back in `<home>-core`: at once when no core is there, otherwise right
   after it stops the service;
2. deletes the new core's files the home did not have at the copy, as in point 2 above (#485);
3. puts the copy back and starts it, as above.

A previous core with no copy is what a finished upgrade left, and is deleted. A file of the new
core that cannot be deleted does not stop either way back: the command says which, and puts the
previous release back anyway.

A home that went back before #485 still holds the endorsed copies while a core without them runs.
An upgrade that changes the core, after step 5 and before step 6:

1. asks whether the running core has `kirocrew config pending`;
2. when it has not, deletes `config-provenance/endorsed` and says so;
3. when that delete fails, deletes the copy's empty folder, starts the gateway as it was, and ends
   with `stop`, nothing installed.

In the running example with a broken zip: step 9 finds a new problem code. The command puts
release N-1 back, starts it, resumes (the Stop was the upgrade's own), writes `result: verify` and
exits 1. The crews go on with #12 on release N-1.

**The repository part.** The previous version is what the default branch holds: the merger step
and the CI jobs read the default branch (ref 18).

1. `upgrade.py` stops on a conflict and changes nothing. The chat says which files and stops.
2. The chat opens one merge request. `factory/**` and `.kcfactory/**` are gate paths, so only a
   person merges it.
3. A red pipeline on that merge request: the chat does not ask for the approval. It says what
   failed and leaves the merge request as a draft. The default branch is untouched.
4. After the merge the chat checks that the default branch's pipeline is green and that
   `install.sh check` reports no new problem. If not, it opens a merge request that reverts the
   merge and says so.

The gateway stays on the new release in all these cases. Rule for every release: its radar works
with the repository part of the release before it. The trial checks it (it#e6).

### 6. The two phrases

On the first gateway, the own gateway's agent ends its part by telling the person to say "finish
the upgrade on <repository>" in the factory gateway's chat; an added gateway ends after its
gateway part (#272). That keeps the rule of `L` that the own gateway's
agent writes nothing on a bound repository (ref 18). The factory gateway's chat acts with the
factory's accounts, and the person approves a merge request they did not open.

The note for the agent is a file of the bundle, so `fy_package_sync` puts it into `data/package`
and the factory gateway's chat can read it. #169 names the file: `UPGRADE-NOTE.md` at the top of
the installer's tree, with `# Upgrade note: <release>`, `Previous release: <tag>`, `## What
changed` and `## After the upgrade`. `tools/build_bundle.py` refuses a tree without it, and a
release tag whose note names another release; a note that says `next` is taken for any release
tag, because the manual release job of the default branch (`tools/release.py`, #257) gives the
version and checks that the note differs from the previous release's.

### 7. Who builds what

| Issue | Builds | Does not build |
|---|---|---|
| #92, this design, steps 1 to 3 | `install.sh factory upgrade` with the way back and the state file; Stop, wait and Resume around it; `checks/B.py` and the brief's section | the skill's text, the note, the version message, `upgrade.py` |
| #170 | The wording and the tests of the refusal of another Kiro Crew version, for install and for upgrade; the `E/INSTALL.md` text about the pinned version | the check's place in the upgrade: step 1 calls the existing check before any change |
| #169 | `skills/kirocrew-factory/upgrade.md` and its trigger phrase; the note for the agent in every release and the build that fails without it; the two phrases; the rules of "The repository part" above as skill text | any change to `install.sh` or `upgrade.py` |
| #74, step 9 of `L` | `tools/upgrade.py`'s table and pre-checks ("The upgrade decides"), `PACKAGE` with the tag | the merge request, the checks after it |
| #171 | The tag and the tagged package. From then on "the previous release" of a real upgrade is a tagged package | |

### 8. The previous release in a test

There is one tag, `beta-0.1`, and its layout is another one. So in a test:

- **N-1** is a bundle built from the first commit of `beta/v0.2` that has both !199 and the merge
  of #166. It has the factory gateway and Stop. It has none of this design's steps, and needs
  none: the command comes from N's folder.
- **N** is a bundle built from the commit under test.
- Both are built the usual way, with `--ref`: `E/tools/build-release.sh`, then
  `tools/build_bundle.py --ref` (ref 17). The operator tags the two commits `stand-b-prev` and
  `stand-b-new` (decision 11 of `L`).

This replaces the N-1 rule of `L` for B (ref 18): N-1 no longer has to be a build that reads only
the legacy layout.

### 9. The trial's checks

The row of operation B in `S` stays (ref 19): the agent under test is the trial's own gateway,
the phrase is "upgrade my factory gateway to <zip>", the finish is the test issue. The trial runs
the phrase once, with N.

**Not walked since #587: the broken bundle's way back (it#e1).** `carrier upgrade` builds its bundle
from a tag or a default-branch commit and takes no zip, so a broken bundle cannot reach step 9 in
the walk, and the tester never runs `install.sh`. The rollback of a failed step is held by
`E/tests/install/test_factory.py::test_a_failed_step_puts_the_previous_release_back` and
`test_a_new_core_that_does_not_start_puts_the_old_core_and_release_back`. `break-bundle.py` stays
for an operator's own run with `install.sh factory upgrade --package`.

**The broken bundle** is N with one line added to the app's backend so that it does not load, and
`MANIFEST.sha256` and `SHA256SUMS` written again. It passes steps 1 to 8 and fails step 9.
`E/testenv/trial/break-bundle.py <bundle folder>` makes it.

**The check file** `E/testenv/trial/checks/B.py`, ids `it#e2` to `it#e7` (it#e1 not walked, above):

| # | Check | Reads |
|---|---|---|
| it#e1 | not walked (#587): after the broken bundle, the previous release runs | the install tests above |
| it#e2 | after N, the new release runs | `factory.state.json`: `result` is `ok`, `commit` is N's `COMMIT`, `previous_commit` is N-1's; the login service is registered; `/api/health` answers |
| it#e3 | the tools and Factory Costs are N's | every file of `data/package` against N's `SHA256SUMS`; `data/package/COMMIT`; Factory Costs against the bundle |
| it#e4 | the crews, the merger step and the switches are as before | `ee-config export` without secrets, taken before the phrase and after it, equal; `ee-config gateway`: `triager` and `merger` as before, not stopped |
| it#e5 | the core is N's Kiro Crew: unchanged when N-1 and N are built for the same one, N's when not (#468) | the `kirocrew` version in `<home>-core`, before and after, against N's `core-patches/core-versions` |
| it#e6 | the factory works, with the repository part still N-1's | the test issue goes the whole way, as it#b5 (ref 19) |
| it#e7 | `install.sh check` from N's folder is clean | its exit code and problem codes, against those taken before |

**The tester's brief section** is the file `E/testenv/trial/brief-B.md`: prepare (factory gateway 1
on N-1 with a bound repository, N's zip, the export taken), the phrase to the own gateway's
agent, the answers a person gives (yes to the sha256, yes to the upgrade), the
finish (the test issue), and what the tester never does (run `install.sh` itself, resume the
gateway by hand).

### 10. After the steps

Trial B on GitLab, run by the tester from `brief-B.md`, its report in `docs/runs/`. Not a step.
It needs steps 1 to 3 here, #166, #169 (the skill), and the stand's steps 5, 7 and 9 of `S`
(`install-gw.sh` for the trial, the person's helpers, `install-gw.sh install --factory`). The
beta's full run (#168) uses the same check file for its upgrade stage.

## Decisions

### The design's decisions

1. **How does the upgrade know its own Stop from a person's?**
   - Options: (a) a mark the upgrade writes into `factory.state.json` with the `stopped_by` and
     `stopped_at` the gateway answered; (b) an operation id the radar records with each Stop.
   - Cost to the person: (a) a person's Stop in the same second as the upgrade's, or over it, is
     taken for the upgrade's and resumed at its end; (b) a radar change and another release
     before B.
   - Choice: (a), decided on #207 (2026-11-21). The gap is named under "Known gap, accepted".
2. **When may the upgrade send Resume?** Only to undo a Stop that is an upgrade's own ("One rule
   for every Resume"). The other option, resume whenever the upgrade ends, would undo a person's
   deliberate pause without asking.
3. **Where does the outcome go?** Into `factory.state.json`, written at every end, exit 0 only
   for `ok`. The other option, only the exit code and the message, leaves the own gateway's agent
   and the trial nothing to read after a cut-off run.

### Decisions for the owner

1. **B needs Stop (#166).**
   - Options: use Stop; or stop the service and cut the turns.
   - Cost: Stop makes B wait for #166. Cutting the turns is what #51 is about: a cut merger run is
     not tested, and without Stop the new radar could act in the repository before the check, so
     the way back would not be clean.
   - Choice: Stop.
2. **What happens when the work does not end?**
   - Options: wait 30 minutes, then give up; or Hard stop after the limit.
   - Cost: giving up means the person runs the upgrade again later. Hard stop ends work a crew has
     not pushed.
   - Choice: wait 30 minutes, then give up; never Hard stop. The person can press Hard stop and
     run the upgrade again. Replaced on 2026-11-23 (#340) by two modes the person names: "when
     it suits" waits with no limit for the running turns, "right now" sends Hard stop at once
     (step 4).
3. **What about a gateway whose release has no Stop?**
   - Options: refuse it; or upgrade it without the wait.
   - Cost: refusing leaves such a gateway to a plain reinstall. Upgrading without the wait is two
     behaviours to test.
   - Choice: refuse. The first release handed out has Stop.
4. **A new command, or the old one with a way back?**
   - Options: a new action `factory upgrade`; or add the way back to plain `install.sh factory`.
   - Cost: a new action is one more word for the agent. The plain command also makes a gateway,
     and a first install has nothing to go back to.
   - Choice: a new action `factory upgrade`.
5. **Which app data does the way back restore?**
   - Options: the data as it was at the stop; or keep the data the new release wrote.
   - Cost: restoring could lose what the new release wrote, but nothing ran while stopped, so
     nothing is lost. A newer format may not be readable by the previous release.
   - Choice: the data as it was at the stop.
6. **What does "works" mean for the command?**
   - Options: `/setup/check` has no new problem; or also run a test issue inside the command.
   - Cost: a test issue takes up to an hour and needs a repository.
   - Choice: `/setup/check` has no new problem. The trial runs the test issue.
7. **Who opens the repository's merge request?**
   - Options: two phrases, two chats; or the own gateway's agent opens it with the person's
     login.
   - Cost: two phrases ask the person to say one more sentence. The person's login breaks the rule
     of `L` that the own gateway's agent writes nothing on a bound repository, and on GitHub the
     person could not approve their own pull request (decision 13 of `L`).
   - Choice: two phrases, two chats.
8. **What happens after a bad merge?**
   - Options: a revert merge request, and the gateway stays on the new release; or also take the
     gateway back.
   - Cost: taking the gateway back is a second way back to build and test. It is not needed: the
     new radar works with the previous repository part.
   - Choice: a revert merge request; the gateway stays on the new release.
9. **Which commit is N-1 in a test?**
   - Options: the first commit of `beta/v0.2` with !199 and #166; or the commit before step 1.
   - Cost: the commit before step 1 may have no Stop, and decision 3 would refuse it.
   - Choice: the first commit of `beta/v0.2` with !199 and #166.
10. **Where does the tester's brief for B live?**
    - Options: its own file, `brief-B.md`; or a section inside `tester.md`.
    - Cost: `tester.md` does not exist at this ref (the stand's step 8), so step 3 would wait for
      it.
    - Choice: its own file, `brief-B.md`.
11. **Is the legacy-layout rule of `L` built now?**
    - Options: not now; or now, in B.
    - Cost: building it now is a refusal no release needs yet: both builds read both layouts
      (ref 8).
    - Choice: not now. The release that stops reading the legacy layout adds the refusal (ref 18).

## Steps

Each is one merge request into `beta/v0.2`, T2. Tests are in `E/tests/install/`, run by the CI job
`ee-install`, on the fake `launchctl` and `systemctl` of `E/tests/install/test_factory.py:33`.

1. **`install.sh factory upgrade` with the way back**

   A person who upgrades a factory gateway today has no command for it, and a step that fails can
   leave the gateway half on the new release. When this step is done, one command installs the new
   release, and a failed step puts the previous release back and says which step failed.

   For the builder: steps 1, 2 and 5 to 10 of "The gateway part" without Stop, wait and Resume; the state file; the
   way back of "What fails means"; `E/INSTALL.md` gets "Upgrade the factory gateway" and loses "not
   built yet" (`:121-123`); the header of `install.sh` names the action.

   **Needs** nothing more: !199 is merged.

   **Done when** these tests pass in `E/tests/install/test_factory.py`:

   1. An upgrade from one fake bundle to another ends with the new app, tools and Factory Costs, the
      service running, the switches file byte for byte as before, and `result: ok` with both commits.
   2. A bundle whose `SHA256SUMS` or `MANIFEST.sha256` does not match changes nothing and leaves the
      gateway running.
   3. For a failure of each of install, tools, start and verify: the old app, its data, the old
      tools, Factory Costs and the service file are back byte for byte, the gateway answers, the
      state names the step, the exit code is 1.
   4. An upgrade cut off after the copy, then run again, puts the first copy back, never the
      half-installed app.
   5. A home without the factory mark and a sandbox home are refused, nothing changed.
   6. `install.sh factory` without the action behaves as before (the existing tests pass unchanged).

   after: nothing

2. **Stop, wait until quiet, Resume**

   An upgrade that stops the gateway while crews work cuts their turns. When this step is done, the
   upgrade stops new work first, waits until the running turns end, and starts work again after,
   unless a person had stopped the gateway.

   For the builder: steps 3, 4 and 10 of "The gateway part", `--wait-quiet`, and `stopped` in the state file.

   **Needs** step 1, and #166 merged into `beta/v0.2`.

   **Done when** these tests pass, with a fake gateway that answers `GET` and `PUT /gateway`:

   1. The command sends Stop before it stops the service, and Resume after the check.
   2. With `finishing` above 0 it waits; when it reaches 0 it goes on.
   3. Past `--wait-quiet` it sends Resume, changes nothing, and the state says `quiet`. When a
      person had stopped the gateway before, it sends no Resume there either, and the Stop record
      is unchanged.
   4. A gateway that a person stopped before the upgrade gets no Resume, on success and on failure,
      and its Stop record is unchanged.
   5. After a failed step the previous release is started and gets Resume, unless a person had
      stopped the gateway before.
   6. A gateway whose radar answers 400 to Stop is refused, nothing changed, and the message says the
      installed release has no Stop.
   7. An upgrade cut off after its Stop, then run again: the second run finds the Stop that
      `factory.state.json` records as its own, goes on, and sends Resume at the end; the gateway is
      not left stopped. A Stop it did not record there is a person's and is not resumed.

   after: 1

3. **The checks and the brief of operation B**

   The upgrade has to be shown on a real gateway before a release, the way a person would do it.
   When this step is done, a tester runs the upgrade from the own gateway's chat on a throwaway
   gateway, and a script decides whether the new release runs and the factory still works.

   For the builder: `E/testenv/trial/checks/B.py` with it#e2 to it#e7, `brief-B.md`, and the row of
   `E/testenv/trial/README.md`; `break-bundle.py` for an operator's own run (it#e1 is not walked,
   #587).

   **Needs** steps 1 and 2.

   **Done when** these tests pass in `E/tests/install/test_trial_check.py`, on fake gateways and the
   loopback fake forge: a good upgrade passes; each of it#e2 to it#e7 broken fails and names the
   check; `break-bundle.py` gives a bundle that matches its own sums and whose app does not load; a
   text test finds in `brief-B.md` the one phrase, the two install tests that hold the way back, and
   each forbidden action.

   after: 1, 2

The order of the steps:

```mermaid
flowchart LR
  s1["1 Upgrade with the way back"]
  s2["2 Stop, wait, Resume"]
  s3["3 Checks and brief of B"]
  s1 --> s2
  s1 --> s3
  s2 --> s3
```

## Backward compatibility

1. `install.sh factory` without the action behaves as before (step 1, "Done when" 6).
2. The switches file and the crews' settings are not rewritten by an upgrade.
3. The new radar works with the previous release's repository part, so the gateway can be
   upgraded before the repository's merge request is merged (it#e6).
4. A factory gateway whose release has no Stop cannot be upgraded with this command (decision 3).
5. `install.sh sandbox upgrade` is unchanged.

## Security considerations

1. The person checks the zip's sha256 against a value that came another way before the agent
   runs anything (`L`, operation B).
2. The command checks the bundle against `SHA256SUMS` and the app against `MANIFEST.sha256`
   before any change (step 1).
3. Stop is signed in with a dashboard token minted by the factory's own core, as `setup_check`
   signs in. No token of the person is used.
4. `factory.state.json` is mode 0600 and holds no secret.
5. The own gateway's agent writes nothing on a bound repository. The repository's change is a merge
   request on gate paths, so only a person merges it.
6. The copy in `<home>/upgrade-backup` holds the app's data, secrets included. Its folder is mode
   0700 and the files keep their modes (ref 21). It is deleted at the end of a good run.

## Alternatives considered

The rejected options of each decision are in "Decisions". Two larger ones:

1. **Reuse `install.sh sandbox upgrade` for a factory home.** It has the way back, but no tools,
   no Factory Costs and no Stop, and it is a sandbox's command. Rejected for decision 4.
2. **Upgrade the core with the radar**, as `L` first said. Rejected for the beta (#170); taken
   for v0.2.7 (#468), with the core renamed aside rather than upgraded in place, so the way back
   is a rename. A core upgraded in place (`pip install` of the new wheel into it) was not taken:
   it has no way back, and Kiro Crew's installer is the one source of a core (#206).

## Open questions

None. The one the rewrite found (three behaviours the build added and the text did not state)
was answered on !296: the design states them, in section 2, steps 1 and 2, and in section 3,
each marked "(added while it was built, #207)".

## Code references

Checked on `origin/beta/v0.2` at `a768c225` (2026-11-21). The accepted text was read at
`1ce9c04e`; the line numbers in brackets are the old ones. Since then steps 1 to 3 (#207, #208,
#209) and #74 were merged, so a fact the steps changed says so. Path shorthands as at the top.

What was there before the steps (the problem):

1. `E/install.sh:3378` [2393]: `cmd_factory`. Run again from a newer bundle it stops the service
   (`:3411` [2463]), installs the app, the tools and Factory Costs, and starts it
   (`:3427-3438` [2479-2488]).
2. `E/install.sh:3473-3500` [2106-2117]: no way back in plain `install.sh factory`: a failure
   between the stop and the start ends the command with the service stopped.
3. `E/install.sh:1641-1709` [1525-1592]: `sb_upgrade`, the sandbox's way back. It refuses a home
   without the sandbox mark (`:1604` [1527]), copies the app folder with its done marker
   (`:1627-1633` [1547-1557]), puts it back on a failed step, and writes `sandbox.state.json`
   (`:1510-1526` [1446]).
4. `E/install.sh:2268` [2035-2054]: `fy_service_stop` does not wait for a crew turn or a merger run.
5. `E/install.sh:2065-2087` [1886]: `fy_core_ensure` refuses a zip built for another Kiro Crew and
   names both versions; `:639-660` [589-606]: `require_bundle_core` does the same for the app.
6. `E/install.sh:2459-2509` [2224-2226]: `fy_package_sync` replaces `data/package` as a whole and
   checks it against the bundle's `SHA256SUMS` (`:2407`).
7. `E/install.sh:2368-2377` [2135-2142]: `fy_switches_off` writes the switches file only when the
   gateway has none, so a reinstall keeps it.
8. `E/src/kirocrew_ee/issue_radar/backend/ee_layout.py:30`: this build reads both layouts.
9. `tools/upgrade.py:11`: it commits nothing; `:91`: on a conflict it stops and changes nothing.
   At `1ce9c04e` it still wrote into `factory/` (`:74`); #74 has since built the table, and it
   writes into `.kcfactory/` (`:20-22`).
10. `skills/kirocrew-factory/go-live.md:756-765` [722]: the manual text "Upgrading the package".
    There is no `skills/kirocrew-factory/upgrade.md` yet (#169).
11. `E/testenv/trial/checks/run.py:51`, `:165-181`: operation B's checks are built (#209). At
    `1ce9c04e` it said they were not (`:34-35`, `:66`), and there was no tester's brief file.

What the steps use and built:

12. `E/install.sh:1176` [1066]: `sb_lock`; `:1562` [1485]: `bundle_verify`; `:735` [658]:
    `setup_check`; `:2283`: `fy_wait_up`.
13. `E/install.sh:3215-3377`: `fy_upgrade`, steps 1 to 10 of "The gateway part" as comments at
    `:3194`, `:3220`, `:3232`, `:3234`, `:3258`, `:3271`, `:3278`, `:3282`, `:3311`.
14. `E/install.sh:2857-2907`: `fy_state` writes `factory.state.json`; `:2836-2840`: the pending
    mark; `:2988-3002`: reading the mark.
15. `E/INSTALL.md:609`: "Upgrade the factory gateway". At `1ce9c04e` the text said "not built
    yet" (`:121-123`).
16. `E/tests/install/test_factory.py:35` [33]: the fake `launchctl` and `systemctl`. "Steps" keeps
    the old line number, as accepted.
17. `E/tools/build-release.sh:4`, `:9`: `--ref`; `tools/build_bundle.py:230` [195]: `--ref`.
18. `L:66-67`: the own gateway's agent writes nothing on a bound repository. `L:149`: decision 11
    (no release from a feature branch; the stand's tags). `L:170`: decision 13 (a person alone on
    GitHub). `L:485-503`: "The upgrade decides". `L:567-571`: operation B with the core.
    `L:581-583`: the legacy-layout rule. `L:744-746`: the old N-1 rule. `L:959` [947]: the merger
    step and the probes read the default branch.
19. `S:171`: the row of operation B; `S:283`: it#b5.
20. `E/install.sh:3271`: an app not from the bundle's EE zip is refused; `:3221-3229`: a gateway or
    a `/setup/check` that does not answer is refused at step check.
21. `E/install.sh:2926-2941`: `fy_backup` makes `<home>/upgrade-backup` with mode 0700 (`:2878`)
    and copies with `cp -Rp`.
