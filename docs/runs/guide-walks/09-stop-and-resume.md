Page: docs/guide/09-stop-and-resume/README.md
Do-hash: c0060ad21f3768f388912f2e0ad3bcdef427a47ce4f82f6e304eba317e145cbd
Bundle: bfa21f86081c (the stand build `stand-bfa21f86081c`, a build of the head of `crew/draco/issue-575`, not a release)
Trial: 20261213-walks719
Result: reached "What you have now" with 1 stumble (Step 4)

The walk of this page for #575 (!719), on 2026-12-13 from 16:08 to 16:20 UTC, on machine A, by
a fresh walker agent that had the page, the pages it links to, the walker's brief and the stand's
hands. The rows, the lines of "What you have now" and what follows them are the walker's own text, unchanged.

**The heads.** The build walked is of `bfa21f86081c58fe8e9a2d1f9cedfb033d75709a`, the head of
`crew/draco/issue-575` when the walk began. This report was pushed onto `10071fa36d2a1fba605b6441005535ae37108166`. Between the
two the crew merged `beta/v0.2` into the branch (after #758 landed there) and `carrier check` now
asks whether the gateway on the port is this home's; the page's Do-hash is the same on both.

**The stand, made by the operator before the walk (not part of it):**

- Two machines made for this run with the kit's `trial-server.sh machine new` (machine A and
  machine B), both used as the trial user `ee-trial`, with what guide page 02 asks for.
- **How the build was installed.** The head of `crew/draco/issue-575` is not on the installer's
  default branch, and `carrier` installs one commit only when it is. So each run machine got a
  copy of the installer repository whose only branch, and default branch, is
  `crew/draco/issue-575` at that head, with the release tag `v0.5.0` as the installer's code host
  has it. `carrier` was installed by uv from that copy, and its own checks ran unchanged.
- **The factory.** `carrier` at the release `v0.5.0` (`447f189c46f9`), by the one line from that
  copy, made the factory gateway `kirocrew-factory` on machine A (port 5490, Kiro Crew 0.14.0). A
  new-project start ("Install, a new project", operation 1) on the repository
  `ee-probe/trial-20261213-walks719` of the stand's code host took it to go-live at 15:05 UTC;
  its first step issue (#2) merged at 15:18 UTC. The guide's design names an install on an
  existing repository (operation 2) as the clean stand for pages 8 to 10; operation 1 was taken
  for the time it costs, and the page's "Before you start" allows either.
- **The own gateway** was a new Kiro Crew of the trial user on machine A, made for this run (it
  took Kiro Crew 0.15.0 from its own update at its first start), with the stand's Kiro key and
  `~/.carrier/skills` of the head's `carrier`. Its chats were in the mode **Normal**. It is the
  same own gateway for the walks of pages 06, 08 and 10 of this trial, each in a new chat, so it
  could remember the earlier ones.
- **The release channel.** The stand's code host is not the installer's, so a gateway there
  cannot read the release channel, and its Overview then names the installer's code host. As for
  the earlier walks of pages 08 and 09, the operator served a copy of the real channel index
  (`v0.5.0`) on the machine's own loopback address and pointed the repository's setting
  `release_channel` at it (16:06 UTC). The Overview's line is then "No newer version is out. This
  gateway runs stand-bfa21f86081c."

**The hands.** The walker acted through the kit's `trial-browser.py` on the machine where a
gateway runs (say, read, press, fill a box, take a picture), through a terminal on the machines
as `ee-trial`, and on the code host as `ee-operator` through its API. The operator added three
things the kit has no command for, built from the kit's own functions: one that only prints what
a page shows, one that says a message and presses **Allow once** on the cards of that turn as a
person does, and one that leaves a command running in a second terminal. The walker's note of
these hands is the `HANDS.md` its rows name, and `hands/...` are their names. The terminal
printed only when its command had ended.

**For the reviewer.** The dashboard's account badge shows the letters "MI" in the pictures of
machine A's gateways. It is none of the stand's accounts on the code host; which account it
names was not looked up. No key and no host other than the stand's is in a picture.

The earlier walks of this page are in the history of this file.

**Before this walk.** The walk of page 08 of this trial had upgraded the gateway from `v0.5.0` to
`stand-bfa21f86081c` (15:45 to 15:49 UTC). When this walk began the factory ran, no crew turn ran
and no crew held a claim, so nothing was cut by the force pause and the drain had no issue to
finish; the upgrade's merge request of page 08's walk (!4) was open as a draft. The terminal had
no time stamp of its own, so Step 4's times are those the state lines carry.

**The pictures on the page** are the walk's two, `overview-stopped` (16:10:41 UTC) and
`overview-running` (16:14:11 UTC), as `stopped-line.png` and `after-resume.png`.

Before Step 1 (the page: "note the tiles of the Overview"), seen at 16:08:56Z: buttons "Drain", "Pause", "Force pause"; "2 Need you"; "2 of 2 crews running · 2 of 2 free"; tiles "1 Open issues", "0 In progress", "0 Untriaged", "0 Unanswered", "0 Stale", "1 New this week"; row `tier::4` "Waiting 1, In progress 0, No crew 0".

| Step | What you did | What you saw | How long | Verdict |
|---|---|---|---|---|
| 1 | On the Overview of the factory gateway's dashboard, chose **Pause** (pressed at 16:09:24Z). Took the picture `overview-stopped` at 16:10:41Z. | At the top of the Overview: "The factory is paused on this gateway by ee-operator on the dashboard at Dec 13, 2026, 4:09 PM." and only "Resume" beside it; "Drain", "Pause", "Force pause" gone. No "still finishing" (no crew turn was running: "2 of 2 free" before). Compare: the line's time 4:09 PM is the time of the press (16:09Z); "on the dashboard" follows the name `ee-operator`, my login on the code host. Not checked: that the line is yellow (the hand shows text; the picture has the colour). The hand showed the page 34 s after the press; when in those 34 s the line came, I cannot say. | press 16:09:24Z, line seen 16:09:58Z | ok |
| 2 | After Step 1 the factory was paused and the Overview had only "Resume", no "Force pause", so the Do ("While the factory runs ... choose **Force pause**") could not be done as written. Followed "If it went wrong", first line, its second way: chose **Resume** first (pressed 16:11:06Z; at 16:11:37Z the line was gone and "Drain", "Pause", "Force pause" were back, "2 of 2 crews running"), then chose **Force pause** and **Force pause** again in the box "Force pause the factory?" (pressed 16:12:04Z). | "The factory is paused on this gateway by ee-operator on the dashboard at Dec 13, 2026, 4:12 PM." and only "Resume". No "still finishing". Crews Alpha and Triage: "held by this gateway", "0 of 2 crews running". Compare: the line's time 4:12 PM is the time of the Force pause (16:12Z); nothing still finishing. Not exercised: no crew turn was running ("2 of 2 free" before), so no turn was there to be ended. | Force pause 16:12:04Z, line seen 16:12:26Z (22 s; the page allows a minute) | recovered |
| 3 | On the Overview, chose **Resume** (pressed 16:13:00Z). Took the picture `overview-running` at 16:14:11Z. | The line is gone; "Drain", "Pause", "Force pause" are back. "2 of 2 crews running · 2 of 2 free"; Alpha and Triage "running". Compare: the tiles are the ones noted before Step 1: "2 Need you", "1 Open issues", "0 In progress", "0 Untriaged", "0 Unanswered", "0 Stale", "1 New this week"; row `tier::4` again "Waiting 1, In progress 0, No crew 0". Not exercised: no crew held a claim before the pause ("0 In progress"), so no crew had work to take up. | press 16:13:00Z, seen 16:13:31Z (31 s; the page allows a minute) | ok |
| 4 | In my own terminal on machine A ran the page's lines with `<name>` = `kirocrew-factory`, in this order: `carrier check`, `carrier pause`, `carrier check`, `carrier pause --force`, `carrier resume`, `carrier pause --drain`, `carrier check` twice, `carrier resume`. Looked at the Overview after the pause (16:15:42Z), after the drain (16:17:43Z, 16:18:28Z) and after the last resume (16:20:02Z). | `carrier check` while running: under "== what it does now", "merges: 1 repositories", next line "running". `carrier pause`: "stopped by ee-trial via ee-config at 2026-12-13T16:15:29Z"; `carrier check` said the same. Compare: the Overview said "The factory is paused on this gateway by a terminal on this machine (user ee-trial) at Dec 13, 2026, 4:15 PM." with only "Resume": same name, same time. `carrier pause --force` first printed "carrier pause --force cuts what runs now on kirocrew-factory:" and "finishing: 0", then the same stopped line with the first time. `carrier resume`: "running". `carrier pause --drain`: "draining since 2026-12-13T16:17:29Z by ee-trial via ee-config, 0 issue(s) held"; the Overview: "The factory is draining on this gateway, asked by a terminal on this machine (user ee-trial) at Dec 13, 2026, 4:17 PM. 0 issues still held." with "Resume", "Pause", "Force pause". About a minute later the drain had paused the factory by itself: `carrier check` said "stopped by the drain asked by ee-trial via ee-config at 2026-12-13T16:18:25Z" and the Overview "The factory is paused on this gateway by a terminal on this machine (user the drain asked by ee-trial) at Dec 13, 2026, 4:18 PM.". Last `carrier resume`: "running"; the Overview had "Drain", "Pause", "Force pause" again. Differences from the page: (a) after the drain ended, `<who>` in the state line was "the drain asked by ee-trial", not my user name, and the Overview's line read "(user the drain asked by ee-trial)"; the page says `<who>` is my user name and says nothing of this case. (b) `carrier check` printed 18 lines, one of them a long line of JSON, where the page says "a few lines"; the other lines printed 6 to 8 lines each. (c) The draining line ended with ", 0 issue(s) held", which the page's line does not have. No "If it went wrong" line covers these. Not exercised: `--force` had no turn to name ("finishing: 0"). The terminal hand printed no time of its own; the times are those in the state lines. | each line answered within the hand's call; drain asked 16:17:29Z, paused by itself 16:18:25Z | stumbled (accepted by the owner, 2026-12-13): product: 4, after the drain ended the paused state named "the drain asked by ee-trial" where the page says my user name, and the Overview read "(user the drain asked by ee-trial)"; also page: 4, `carrier check` is 18 lines with a long line of JSON, not "a few lines", and the draining line has ", 0 issue(s) held" |

## What you have now

- "A factory you can pause at once, from the dashboard or from your terminal, with the gateway up." True. Dashboard: Step 1 (**Pause**) and Step 2 (**Force pause**), the line came within the hand's 22 to 34 s. Terminal: Step 4, `carrier pause` answered "stopped by ee-trial ...". The gateway stayed up: every view of the dashboard while paused said "Gateway connected", and `carrier check` while paused said "ee-config: gateway on port 5490".
- "After Resume, the same factory as before the pause: the same claims, merge requests and switches." True as far as the stand shows it. Overview at 16:20:02Z against the one at 16:08:56Z: "2 Need you", "1 issue taken", "1 merge request opened", "1 merged after an approval", "2 of 2 crews running · 2 of 2 free", "1 Open issues", "0 In progress", row `tier::4` "Waiting 1": all the same. `carrier check` said "merges: 1 repositories" before and after. The code host at the end: merge requests !1, !2, !3 merged and !4 "opened draft" (Draft: Upgrade the factory to bfa21f86081c); issues #1 opened, #2 closed. Not checked: the page did not have me note the code host's merge requests or the "Merges here" and "Triages here" switches before the pause, so for those I have only the after. Not exercised: no crew held a claim when I paused ("0 In progress"), so no crew had work to take up again.
- "**Drain** for a slow pause: the crews finish what they took, then the factory pauses." True for the part the stand could show. **Drain** stands beside **Pause** on the Overview while the factory runs. `carrier pause kirocrew-factory --drain` (Step 4) gave "draining since 2026-12-13T16:17:29Z ..." with "0 issue(s) held", and the factory paused by itself at 16:18:25Z. Not exercised: no crew had an issue to finish. I did not choose **Drain** on the dashboard: no step's Do says to.

## The pictures

I took two pictures and could not look at them: the hand gave only where each is kept on the stand. The names below are those in the text of the page at the time of each picture.

- `overview-stopped` (taken 16:10:41Z, `shots-gitlab/03-overview-stopped.png` of the run 20261213-walks719): the stand's code host; the dashboard's address `127.0.0.1:5490`, if the picture has the address; repository `ee-probe/trial-20261213-walks719`; account `ee-operator` (in the yellow line and beside issue #1); gateway `kirocrew-factory`; crews Alpha and Triage; the letters "MI" in the bar at the top, a badge of an account that is not one of the stand's accounts I was given.
- `overview-running` (taken 16:14:11Z, `shots-gitlab/04-overview-running.png` of the same run): the same host, address, repository and gateway; account `ee-operator` (beside issue #1); crews Alpha and Triage; the letters "MI" in the bar at the top, as above.
