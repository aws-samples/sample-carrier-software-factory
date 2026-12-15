Page: docs/guide/10-remove/README.md
Do-hash: c08025fb8a7b2f5a1394241eccbb4ca79941d06f520bd85397b36bedf54c4902
Bundle: bfa21f86081c (the stand build `stand-bfa21f86081c`, a build of the head of `crew/draco/issue-575`, not a release)
Trial: 20261213-walks719
Result: reached "What you have now" with 2 stumbles (Steps 1, 8)

The walk of this page for #575 (!719), case D1, on 2026-12-13 from 17:02 to 17:13 UTC, on
machine A, by a fresh walker agent that had the page, the pages it links to, the walker's brief
and the stand's hands. The rows, the lines of "What you have now" and what follows them are the walker's own text, unchanged.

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

**Before this walk.** The walk of page 08 of this trial had upgraded the first gateway to
`stand-bfa21f86081c`. The gateway that went was made for this walk on machine A, beside the first
one: `carrier add --from kirocrew-factory --commit bfa21f86…` (16:48 to 16:57 UTC: home
`~/kirocrew-factory-2`, port 5600), then `carrier kiro-key kirocrew-factory-2`. It had no crew and
held no issue. The own gateway's chat was a new one.

**Two things of the operator's hands, not of the page.** The terminal typed the walker's `yes,
delete kirocrew-factory-2` in the same call that showed the plan, so the walker read the plan's
lines after the yes. And the operator edited the chat hand while this walk ran and broke it for
about 80 seconds (17:06:20 to 17:07:40 UTC); the walker saw a line "syntax error near unexpected
token" of the hand after two of its calls (17:07:48 and 17:12:34 UTC; the second is after the
repair and was not reproduced). The agent's answers were whole both times.

**Not walked:** D2 and D3 (Steps 4 to 7), as in the earlier walks of this page.

**The picture on the page** is the walk's `last-page` (17:02:46 UTC): the Overview of
`kirocrew-factory-2` before the phrase.

| Step | What you did | What you saw | How long | Verdict |
|---|---|---|---|---|
| 1 | Ran `carrier open kirocrew-factory-2` in my own terminal; looked at the added gateway's Overview and took the picture `last-page` (17:02:46Z). In my own gateway's chat said `remove the factory gateway ~/kirocrew-factory-2` (17:03:12Z). The agent gave `carrier config /home/ee-trial/kirocrew-factory-2 export`; ran it in my own terminal and pasted what it printed into the chat (17:04:35Z). Compared the plan with my case. As "If it went wrong" says for a plan that names a repository I want to keep, did not answer yes and said what is wrong (17:05:47Z). | `carrier open`: "no browser this command can open. Open Issue Radar EE in your browser on this machine" (as the stand shows it). First answer (17:03:43Z): "is an added gateway ... the factory keeps working on /home/ee-trial/kirocrew-factory", "I can't read its bindings without a dashboard token. Run this in your own terminal and paste what it prints. It changes nothing." Plan (17:05:00Z): "Plan: remove the added gateway /home/ee-trial/kirocrew-factory-2 (port 5600)"; under "Goes": "Binding ee-probe/trial-20261213-walks719 (0 crews, merger and triager off)", Home, Core, "Service issue-radar-ee.factory.3300498146 (systemd)"; under "Stays": "/home/ee-trial/kirocrew-factory (port 5490) The factory keeps working there.", "The repository, its accounts, its merge requests"; "Your list: the code host account ee-probe-trial-20261213-walks719-automation and the operator token stay. Nothing in this removal deletes them."; "Open crew merge requests: none"; "To go on, type: yes, remove /home/ee-trial/kirocrew-factory-2". Compare says "D1 names one gateway and no repository": the plan names one gateway and one repository, as a binding that goes. After I said what is wrong (17:05:58Z) the agent made no new plan; it answered "You are right, and I worded it badly. Only this gateway's link to the repository goes. The repository ee-probe/trial-20261213-walks719, its accounts and its merge requests stay", and added "I did not read whether /home/ee-trial/kirocrew-factory is bound to the same repository. If it is not, no gateway works that repository after this removal. Say so if that matters to you." Also: the page says the list of what only you delete "names no account a repository still uses"; the plan's "Your list" names the account `ee-probe-trial-20261213-walks719-automation`, as one that stays. | Plan 1 min 48 s after the phrase (25 s after the paste); the whole step about 4 min | stumbled (accepted by the owner, 2026-12-13): page or product: 4, Compare says D1 names no repository, the plan names the repository `ee-probe/trial-20261213-walks719` under "Goes" as a binding; "If it went wrong" brought an explanation ("Only this gateway's link to the repository goes"), not the new plan the page promises |
| 2 | In the same chat said `yes, remove it` (17:07:35Z). Looked at the merge requests on the code host. | The plan had ended "To go on, type: yes, remove /home/ee-trial/kirocrew-factory-2"; the page's `yes, remove it` was taken: "Yes received. Step 1: run this in your own terminal. It stops new issues, and the gateway stops when its running turns end." with the line `carrier pause /home/ee-trial/kirocrew-factory-2 --drain`, then "Tell me when it ran. I will then read the gateway's state and give you step 2." The agent stopped there. Code host: five merge requests, !1 to !5, all `merged`, none open, none closed; the plan said "Open crew merge requests: none". After the answer the chat hand printed one line of its own, "syntax error near unexpected token" (the stand's, not the product's); the answer was whole. | 13 s | ok |
| 3 | Ran each line the agent gave in my own terminal, one at a time, and pasted what it printed into the chat: `carrier pause /home/ee-trial/kirocrew-factory-2 --drain` (pasted 17:08:44Z); `carrier disconnect /home/ee-trial/kirocrew-factory-2 ee-probe-trial-20261213-walks719 --gateway-only` (pasted 17:09:47Z); `carrier remove kirocrew-factory-2 --purge --confirm <digest>`, where I typed `yes, delete kirocrew-factory-2`. Then told the agent that it ran (17:11:26Z). | Drain: "draining since 2026-12-13T17:08:16Z by ee-trial via ee-config, 0 issue(s) held", "finishing: 0". Agent (17:09:01Z): "The gateway has stopped: "stopped by the drain asked by ee-trial". It held 0 issues." and the disconnect line. Disconnect: one line of JSON, `"removed": true, "gateway_only": true ... "retired": [] ... "disconnected": true`, then "kept_on_code_host lists the accounts this gateway forgot; the code host keeps them for the repository's other gateways, and none of them is to delete while the repository stays." Agent (17:10:06Z): "The binding is gone. The accounts and the repository stay on the code host." and the last line, with "It asks you to type yes, delete kirocrew-factory-2" and "Risk: this deletes about 1991 MB of data for good." The agent did not show the lines of the deletion plan in the chat; they came first in my terminal, which the page allows: "plan: install.sh uninstall --home /home/ee-trial/kirocrew-factory-2 --purge", "delete: the login service issue-radar-ee.factory.3300498146 (systemd)", "delete: the app issue-radar-ee of this gateway", four "stays:" lines, "delete: the home /home/ee-trial/kirocrew-factory-2 (about 1991 MB: its data, crews and secrets)", "delete: the core /home/ee-trial/kirocrew-factory-2-core", "delete: its line in ~/.issue-radar-ee/factories", then "To delete what this plan names, type: yes, delete kirocrew-factory-2". The terminal's plan had no line `digest:` (the page's example ends with one); the digest was only in the line the agent gave. After the yes: "service: removed", "removed the core ...", "removed /home/ee-trial/kirocrew-factory-2", "left on this machine:" with the four things that stay, `exit 0`. Agent (17:11:53Z): "/home/ee-trial/kirocrew-factory-2 is gone: its home, core, service and its line in the factories list. /home/ee-trial/kirocrew-factory still runs on port 5490 ... and merges 1 repository." Compare: the home in `delete: the home` is `/home/ee-trial/kirocrew-factory-2`, the gateway I chose in Step 1. On the stand the hand typed the yes in the same call that showed the plan, so I read the plan's lines after the yes, not before. | The agent read the stop 45 s after the drain began; the last line came 19 s after the paste; the terminal ended within the call; the agent's "is gone" came 27 s after my message. The whole step 3 min 37 s (17:08:16Z to 17:11:53Z) | ok |
| 4 | - | - | - | - |
| 5 | - | - | - | - |
| 6 | - | - | - | - |
| 7 | - | - | - | - |
| 8 | In the chat, read the agent's last answer again (17:12:34Z). Looked at the first gateway's Setup page (17:12:34Z) for the Compare. | Last answer (it came at 17:11:53Z, 27 s after the last thing I did): "/home/ee-trial/kirocrew-factory-2 is gone: its home, core, service and its line in the factories list. /home/ee-trial/kirocrew-factory still runs on port 5490, release stand-bfa21f86081c, and merges 1 repository." and "The repository ee-probe/trial-20261213-walks719, its accounts and your operator token were not touched." It names what was removed for the gateway and that the repository was not touched. It does not name the open merge requests of the crews, nor the calls the code host refused (not even "none"), both of which "You should see" lists for the last answer; it has no word on a removal merge request (D1 has none). It does not carry the four things the terminal listed under "left on this machine", though the page's start says "At the end you get a list of what is left and why". "If it went wrong" has no line for this in D1. Compare: the first gateway's Setup page shows "Repository ee-probe/trial-20261213-walks719" and under "5. Connect the repository" the one repository `ee-probe/trial-20261213-walks719`; that is the repository the factory had before. The page never had me open the Setup page before the removal, so "the one before" is what I knew when I started, not a page I had seen. | 27 s from my last message to the last answer | stumbled (accepted by the owner, 2026-12-13): page or product: 4, the last answer does not name the open merge requests of the crews or the calls the code host refused, which "You should see" lists; "If it went wrong" has nothing for it in D1. Also page: Compare asks for the Setup page "before", which no step had me look at |

## What you have now

- "What you chose is gone: an added gateway": true. Checked: the terminal's `carrier remove` ended with "removed the core /home/ee-trial/kirocrew-factory-2-core", "removed /home/ee-trial/kirocrew-factory-2", `exit 0`; the agent's last answer says it "is gone: its home, core, service and its line in the factories list"; the added gateway's dashboard, asked for at 17:13:05Z, gave "no kirocrew of this gateway".
- "Your own gateway stays": true. Checked: my own gateway's chat answered at 17:11:53Z, after the removal, and gave its last answer again at 17:12:34Z. The first factory gateway also stays: its Setup page opened at 17:12:34Z, with the repository `ee-probe/trial-20261213-walks719` and the merger's last run "ok 2026-12-13T17:12:11Z". (The second sentence of this line is for D2 and D3.)

## The picture

`last-page` (taken 17:02:46Z, the added gateway's Overview, `06-last-page.png` in the trial's `shots-gitlab` folder). I did not open the picture file; these are the names the same page showed as text 44 s earlier:

- Host names: the stand's code host; the page's own address was `127.0.0.1:5600`.
- Account names: `ee-operator` (the author of issue #1, twice); the initials `MI` at the top of the page.
- Also on it: the repository `ee-probe/trial-20261213-walks719`.

## Things of the stand, not of the page

- `carrier open kirocrew-factory-2` printed "no browser this command can open" and where the dashboard is, as the stand's note says.
- The chat hand printed a line "syntax error near unexpected token" of its own after two of its calls (17:07:48Z, 17:12:34Z); the agent's answers were whole both times.
- The terminal hand printed no time of its own; the times of the terminal lines are from the lines themselves and from the chat calls around them.
