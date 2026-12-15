Page: docs/guide/07-add/README.md
Do-hash: 34c62212d4118962918365d0a690c0f99df258a4b9e59c8b98f1ae88e0ba9576
Bundle: fd361ac64d7b (carrier from that commit of the default branch, not a release; EE the pinned a0bad4ffd9a6)
Trial: 20261128-fornax7
Result: reached "What you have now"

The page of !542 at `b984dc2d` (its words fixed after the third walk), walked a fourth time in #478 by the crew Fornax as the person, on
the path "this machine", on a stand build that carries the fix of #515. The first factory gateway
is the one moved in stage 6, on the stand's second machine (port 5490, crews Alpha and Triage,
the triager and the merger on). The own gateway is the one of that machine (port 5476).

**Set-up around the walk, not part of it** (the owner, #478, 2026-11-29):

- On the second machine, `carrier` and its skill from commit `fd361ac6` of the default branch
  (`uv tool install --force "git+ssh://<code host>/<group>/kirocrew-factory-installer@fd361ac64d7bf684753f2007b321212b21a237a0#subdirectory=carrier"`,
  then `carrier skill`).
- `carrier remove <home> --purge` of this run's added homes: `kirocrew-factory-2` (crew Beta;
  trial issues 9, 10 and 11) and `kirocrew-factory-3` (crew Gamma; trial issue 12) before the third
  walk, and the third walk's `kirocrew-factory-2` (crew Delta; trial issue 13) before this one.
- `carrier upgrade kirocrew-factory --when-it-suits --commit fd361ac64d7bf684753f2007b321212b21a237a0`:
  the first gateway runs the tools of that commit, app 0.1.2, setup check no problem.
- From the second walk and still in place: the trial repository's `factory.yml` names the
  standing triager (its merge request 12), and the own gateway's `skills.extra_paths` names the
  factory skill's folder.
- The walk paused from 06:10 to 09:20 UTC at step 2, while the operator's sign-in to the code
  host was renewed (the owner); nothing on the stand changed meanwhile.
- The walker is the crew that did the set-up: this gateway starts no agent of another crew. The
  server path is not walked: port 22 from the second machine to the first one is closed.

| Step | What you did | What you saw | How long | Verdict |
|---|---|---|---|---|
| 1 | New own chat, Trust, "Add a factory gateway on this machine" (06:05) | The agent: one factory gateway (port 5490), and it wanted me to pick the number of the added one; answered "One added gateway. You decide the number." It then: "I could not add it. The sandbox blocks the step that reads the first gateway's settings. Nothing was made. Run this in your own terminal: carrier add" | 4 min | ok |
| 2 | `carrier add` in my own terminal (09:21) | "carrier add: not_a_release: this carrier was installed at fd361ac6..., not at a release tag ... name one commit of the default branch with --commit <full sha>; nothing was changed". The step's help: `--commit` | 1 min | recovered |
| 2 | `carrier add --commit fd361ac6...` (09:21-09:29) | "makes /home/<user>/kirocrew-factory-2 on port 5600", "deleted /tmp/carrier-add-.../added-gateway.bundle", "triager off", "merger off", "triager not held: ... (an added gateway)"; last line "setup check: agent_not_ready". Told the agent the last lines | 9 min | ok |
| 3 | `agent_not_ready`: the step's help; the agent gave the same two lines (the key line into the home's `.env`, `carrier restart kirocrew-factory-2`); ran them, mode 600 (09:31) | listening on 5600; `carrier check`: "setup check: all green"; the agent: ready, triager and merger off | 2 min | recovered |
| 4a | `carrier open kirocrew-factory-2` (no browser: tunnel and link) | the added gateway's dashboard | 1 min | ok |
| 5 | Issue Radar EE, SETTINGS, Setup (09:33) | "This is an added gateway ...", "The triager is off ...", "The merger is off ...", and the help's meant lines | 1 min | ok |
| 6 | Add a crew: Epsilon; its project access token made by the person and pasted (09:34); issue 14, a README line (09:35) | Triager T2 at 09:36; Epsilon took it at 09:36, MR 15; both AI reviews PASS 09:38; merger waited for a person (T2); approved 09:42; merged 09:43:22 by the merger account that merged before the add | 8 min | ok |

**The page.** Unchanged since the third walk (`b984dc2d`): this walk passes on its words.

**What a person did in this walk.**

- Made crew Epsilon's project access token and pasted it.
- Filed issue 14 and approved merge request 15.
