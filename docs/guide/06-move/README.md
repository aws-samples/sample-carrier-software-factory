# Move the factory gateway to a server

**Work in:** your own gateway's chat, your own terminal, and the new gateway's dashboard · **Before you start:** a factory runs, from [Install, a new project](../03-new-project/) or [Install, an existing repository](../04-existing-repository/); `ssh <server>` from this machine opens a shell there without a password; on the server, `uv` and your ssh key for the code host, for the one line that gets `carrier`

> **Pictures from GitLab.** The pictures on this page were taken on GitLab. On GitHub, a merge request is
> a pull request, and the same buttons are on the pull request's page. GitHub pictures come with
> a later release.

This page moves your factory gateway from this machine to a server that is always on. The
factory goes on there with what it knew: its crews, their work and the agents' memory.

You're done when, on the server, each crew with open work has had a turn, or a test issue went
from open to merged there.

A *factory gateway* is a copy of Kiro Crew where the factory runs. The *triager* gives each new
issue its tier, the *merger* merges what passed, and *crews* take the issues. Your *own gateway*
is the Kiro Crew you use every day; its agent does the move. Every word is on [What the factory
is](../01-what-it-is/).

```mermaid
flowchart LR
  subgraph B6["Before"]
    L1["Laptop: own gateway, and the factory gateway with crews, triager and merger"]
    S1["Server: nothing of the factory"]
  end
  subgraph A6["After"]
    L2["Laptop: own gateway; the old factory gateway switched off, not deleted"]
    S2["Server: the factory gateway with the same crews, their ledgers, the memory and the secrets"]
  end
  L1 -->|"settings, crews with their ids, ledgers, work not pushed, memory and secrets, in two files that are deleted after"| S2
```

What travels: the crews with their ids, their ledgers and the work they had not pushed yet, the
agents' memory, the gateway's MCP servers, and the secrets, the merger's and your own token among
them. What stays on this machine: the chats, your sign-ins (Kiro and the code host's; you sign in
again on the server), your own MCP servers, a secret kept outside the vault, and the Factory Costs
settings, which you set again on the new gateway after the move.

## Step 1: Ask for the move

The move's steps need your ssh keys and the gateways' dashboards, which no agent can reach. So
`carrier` prints the whole move for you, with your factory's own values, and you run it in your
own terminal. The agent reads which factory gateway this machine has, asks how the factory
stops, and gives you the one line that prints the move. You choose how the factory stops: *when
it suits* lets the running turns finish first, *right now* cuts them at once.

**Do.** In your own gateway's chat, say:

<!-- held-by: skills/kirocrew-factory/gateways.md -->
```text
move my factory gateway to <server>
```

- `<server>`: the server as `ssh` reaches it, for example `me@build1`.

When the agent asks how to stop, answer "when it suits" or "right now".

**You should see:** within a few minutes, one line for your own terminal, `carrier move <old>
<user@host>` (with `--force` for *right now*), and the sentence "It prints the whole move as
numbered lines. Run them in your own terminal in their order; paste an output here when a line
fails or you want it read, and the outputs of lines 16 and 19." Nothing else: the agent writes no
plan and no line of the move.

**Compare:** in your own terminal on this machine, `carrier list` names each factory gateway and,
under it, its home; the name in the agent's line (`<old>` of `carrier move`) is one of them.

<details>
<summary>If it went wrong</summary>

- The agent says this machine has no factory gateway to move. `carrier` lists none here: run
  the move on the machine where the factory gateway runs.
- The agent names a home of the old sandbox kind. It was made by the trial install, which is
  gone: the agent converts it into a factory home first, as it says, and then gives the line.

</details>

## Step 2: Print the move in your own terminal

> **Your own part.** The line reads only files of this machine and changes nothing. What it
> prints is the move, and running its line 1 later is your yes.

**Do.** In your own terminal on this machine, run the line the agent gave:

<!-- held-by: skills/kirocrew-factory/gateways.md -->
```bash
carrier move <old> <user@host>
```

- `<old>`: the factory gateway's name, as the agent gave it.
- `<user@host>`: the server, the same as in Step 1.

**You should see:** within a minute, "carrier move: the plan to move <old> ... Nothing was changed.",
then the plan: "What travels", "What stays here", "The gateway's secrets travel in the pack" with
their count, the mode ("When it suits: the factory pauses. The turns that run go on to their
end ..." or the same for right now), the release the new gateway gets, its port, "Lines 13 and 14
are your sign-ins on the server", and "Running line 1 is your yes to this plan." Then 19 numbered
lines: line 1 pauses the factory here; lines 2 and 3 make the bundle and the state pack; lines 4
to 7 get `carrier` on the server and make the empty gateway there, its factory paused; line 8
copies both files over `ssh`; lines 9 to 12 lay them into the new gateway; lines 13 and 14 are
your sign-ins; lines 15 and 16 check it and print the report; line 17 switches the old gateway
off; line 18 deletes the two files on both machines; line 19 starts the factory on the server.
Since release 0.4 there is no line that turns the triager and the merger on: the bundle carries each
repository's own switches.

**Compare:** the same `carrier list` names the release of the old gateway in its first line; it is
the release of the line "The factory runs ...".

<details>
<summary>If it went wrong</summary>

- The plan says line 6 gives a port the server uses already. Change the port in line 6 before
  you run it.
- `carrier` says `not_a_release`: the `carrier` of this machine was installed from a commit of
  the installer, not a release. The plan then names that commit on its own lines; run them as
  they are.

</details>

## Step 3: Pause the factory and make the new gateway

> **Your own part.** Each line needs your ssh keys or a gateway's dashboard, so you run every
> line yourself, in your own terminal, in its order. The agent reads an output you paste and
> says whether the next line can run.

**Do.** Run lines 1 to 7 in their order, each when the one before it ended without an error.
When you chose *when it suits*, line 1 waits and says how many turns still run. To stop waiting,
run line 1 again with `--force` at its end: that cuts the turns at once. When a line fails, paste its output into your own gateway's chat.

**You should see:** within 30 minutes once no turn runs (longer while turns still run), line 4
saying "linger is on already" or turning it on, line 6 ending with "The gateway is installed and
empty: it has no repository and no Kiro sign-in yet.", and line 7 printing `stopped by <who> via ee-config at <time>`: its factory is paused.

**Compare:** the port line 6 names with the one in the plan's line "Line 6 gives the new gateway
port ...".

<details>
<summary>If it went wrong</summary>

- Line 6 stops and names programs the server still needs (git, the code host's program,
  kiro-cli). Install them there, then run line 6 again. Nothing was changed on this machine.
- Line 4 says "Could not enable linger: Access denied". Linger is off on the server, and its
  policy does not let you turn it on: ask the server's administrator to turn it on for you, then
  run line 4 again. Without it, the gateway stops when the last SSH session ends.
- Line 1 says the pause ended because someone resumed the factory. The move stopped there, and
  nothing else was changed: print the move again when you want it.
- A line fails after line 1. The old gateway is paused but intact. Paste the output to the
  agent: it says which row of "A move that fails" fits and what brings the old gateway back.

</details>

## Step 4: Open the dashboard of the new gateway

> **Your own part.** The sign-in link is a password for the new gateway's dashboard, so you open
> it from your own terminal and no agent sees it.

**Do.** In your own terminal:

<!-- held-by: skills/kirocrew-factory/gateways.md -->
```bash
ssh <server>
carrier open <name>
```

- `<server>`: the same as in Step 1.
- `<name>`: the new gateway's name, the last part of its home in line 6.

The server has no browser, so `carrier open` prints "no browser this command can open", the
one-time link, and then a line `ssh -N -L <port>:127.0.0.1:<port> ...` for another machine. Run that
`ssh -N -L` line in a second terminal on this machine and leave it open: it is the tunnel to the
server.

**You should see:** within a minute, the link. Open it in your browser: the new gateway's
dashboard opens. In it, open the app **Issue Radar EE**: with no repository yet it shows **Start
the factory**; choose **Setup** under its buttons. Opened now, after line 7 and before line 8, it shows an empty gateway before the
move fills it: no repository bound yet (`no_binding`), so nothing is triaged or merged.

![The new gateway's Setup page before your part](new-setup-before.png)
<!-- picture: move new-setup-before, gitlab, trial 20261213-walks719, bundle bfa21f86081c -->

**Compare:** the page says "The factory is paused on this gateway": line 19 starts it.

<details>
<summary>If it went wrong</summary>

- The tunnel line says its port is in use on this machine. Put another free port before its
  first colon, such as `15490`, and change the link's port to the same one.
- The link does not open. The tunnel's terminal was closed: open it again.
- The browser shows no page. The gateway is still starting: wait a minute and reload.

</details>

## Step 5: Lay the factory into the new gateway

> **Your own part.** These lines copy your factory's files to the server over your `ssh` and lay
> them into the new gateway, so you run them yourself, as in Step 3.

**Do.** Run lines 8 to 12 of the move in their order, each when the one before it ended without
an error. When a line fails, paste its output into your own gateway's chat.

**You should see:** within 10 minutes, line 9 saying the moved settings are applied, line 11 the
state unpacked, and line 12 ending with "listening on".

**Compare:** the new gateway's Setup page of Step 4, reloaded: it now names the repository.

<details>
<summary>If it went wrong</summary>

- Line 9 is refused with `credential_unreadable`: the new gateway checks your own token before
  the vault arrives. Paste the output to the agent: it gives the row of "A move that
  fails" for it, with the lines that bring the old gateway back.
- Line 9 stops with `agent_not_ready`: Kiro is not signed in on the server yet. Do Step 6 first,
  then run line 9 again.

</details>

## Step 6: Sign in to Kiro on the server

> **Your own part.** The Kiro sign-in is your account, so you sign in yourself, in your own
> terminal.

**Do.** Run lines 13 and 14 of the move: the Kiro sign-in on the server, then the new gateway's
restart.

**You should see:** within 5 minutes, `kiro-cli login` first shows the menu "Select login method":
choose the way you sign in to Kiro with on this machine. Then it prints an address or says you are
signed in, and the restart ends without an error.

**Compare:** the account `kiro-cli` names with the one you use on this machine.

<details>
<summary>If it went wrong</summary>

- `kiro-cli` is not found on the server. Install it there first with
  `curl -fsSL https://cli.kiro.dev/install | bash`, then run lines 13 and 14 again.
- `kiro-cli login` prints an address, and the server has no browser to open it. Open it on any
  machine with a browser. When you cannot, sign the new gateway in with your Kiro API key, as
  [Before you start](../02-before-you-start/) says: on the server, put the line
  `KIRO_API_KEY=<your key>` into the `.env` of the new gateway's home, run `chmod 600` on that
  file, and run line 14. On this way `kiro-cli` names no account, so skip this step's Compare.

</details>

## Step 7: Type the secrets the move could not carry

> **Your own part.** A secret goes into the gateway's own page, never into a chat. Most secrets
> travel in the pack; a secret that was kept outside the vault on this machine does not.

**Do.** For each secret the plan of Step 2 or the report of line 16 (Step 8) names as `needs
you`, open **Settings → Secrets** in the new gateway's dashboard and type it there. When your code
host stands behind a company sign-in, sign in to it there. When none is named, skip this step.

Your own `glab` or `gh` sign-in does not travel either. A chat of the new gateway that is not a
crew's acts as you, with the server's sign-in: before you use one, run `glab auth login` or
`gh auth login` on the server in your own terminal.

**You should see:** within a minute of each, the secret listed by its name under **Settings →
Secrets**, without its value.

**Compare:** the names under **Settings → Secrets** with the names the plan or the report
listed.

<details>
<summary>If it went wrong</summary>

- You do not know a secret's value. Ask the agent: it says whether the move can go on without
  it, or which row of "A move that fails" ends it.

</details>

## Step 8: Read the report of what moved

Line 15 checks the new gateway, and line 16 prints the report of the move, one line per part,
each with its word: `carried`, `stays`, `not carried`, `needs you` or `ended`.

**Do.** Run lines 15 and 16. Paste the output of line 16 into your own gateway's chat: the agent
reads it with you. For each line `needs you` or `not carried`, do it now, go on without it, or
end the move, as the agent says for that line.

**You should see:** within 10 minutes, line 15's setup check, and the report of line 16 with
`carried` on the lines of the crew ids, the ledgers, the memory and the secrets, and a line
`ended` for each crew whose turn *right now* cut.

**Compare:** the crews named on the line of the crew ids with the crews on the new gateway's
**Crews** page.

<details>
<summary>If it went wrong</summary>

- A line says an MCP server is `not carried`: its program is not on the server, or it points to
  a folder of this machine. Install it there, or remove the server on the MCP page.
- A line says a named store `member-mate-...` is `not carried`, and that no agent of this gateway
  uses it: it is the memory of a Kiro Crew member of your own, not the factory's. Go on: it
  stays in the old home.
- A line says a crew is `not carried`: the new gateway has no crew of that id. Its ledger stays
  in the old home; tell the agent whether to go on without it.

</details>

## Step 9: Watch the factory go on on the server

Line 17 switches the old gateway off (merging and triage off on each of its repositories), line
18 deletes the two files on both machines, and line 19 resumes the factory on the new gateway,
which merges and triages what the old one did. Every
crew wakes and reads its ledger.

**Do.** Run lines 17 to 19, and paste the output of line 19 into your own gateway's chat. Then
watch the new gateway's **Crews** page. When no crew has open work, open a small issue on the
code host, and watch it on the new gateway's Issue Radar EE page.

**You should see:** within 10 minutes, each crew with an open work item has had a turn and
written to its ledger: its work log on the **Crews** page has a new line. For a test issue,
within 20 minutes, the triager gives it its tier, a crew takes it, both reviews pass, and the
merger merges it; when the tier waits for a person, approve the merge request on the code host
first.

![The new gateway's Setup page after your part](new-setup-after.png)
<!-- picture: move new-setup-after, gitlab, trial 20261128-fornax7, bundle c51c0d8091de -->

![The merged merge request on the new gateway](mr-reviews.png)
<!-- picture: move mr-reviews, gitlab, trial 20261128-fornax7, bundle c51c0d8091de -->

**Compare:** the crews' names on the new gateway's **Crews** page with the names they had on this
machine, and their open work items with the ones they had before the move.

<details>
<summary>If it went wrong</summary>

- The crews on the new gateway's **Crews** page say "paused by ee-config", and a test issue gets
  no tier: press **Resume** on each crew's page; within 10 minutes the issue gets its tier.
- A test issue gets no tier, and `carrier check <name>` on the server names `agent_not_ready`:
  the new gateway is not signed in to Kiro. Do Step 6 again, then wait 10 minutes for the tier.
- A crew had no turn within 10 minutes. Open that crew's page and press **Wake now**; if it
  still has none, see [When something goes wrong](../11-when-it-goes-wrong/).
- No crew takes the test issue: see [When something goes wrong](../11-when-it-goes-wrong/).

</details>

## Step 10: Remove the old gateway when you want

> **Your own part.** The move switches the old gateway off and deletes nothing. You delete it
> yourself, whenever you want, from your own terminal.

The old gateway is switched off: its process is down and does not start at login, merging and
triage are off on each of its repositories, every crew is paused, and the factory is stopped in its home. The lines `stays`
and `not carried` of the report exist only there.

**Do.** When you no longer need those, in your own terminal on this machine, run this line and
read its plan:

<!-- held-by: skills/kirocrew-factory/remove.md -->
```bash
carrier remove <home> --purge --plan
```

- `<home>`: the old factory gateway's name, as `carrier` lists it on this machine.

Then run the same line with `--confirm` and the plan's last line, its digest, in place of
`--plan`. It shows the plan again and asks for your yes: type `yes, delete` and the same name
there, such as `yes, delete kirocrew-factory`.

**You should see:** within a minute, the plan of the removal, as on [Remove](../10-remove/), and
after your yes the old home gone.

**Compare:** `ls` of the old home in your terminal says "No such file".

<details>
<summary>If it went wrong</summary>

- You want the old gateway back. The move has no way back: stop the new gateway first, then
  start the old one by hand. Never run both.

</details>

## What you have now

- The factory gateway on the server, with the same crews, their ledgers and the agents' memory.
- The old gateway on this machine, switched off, until you remove it.

```mermaid
flowchart LR
  G1["Server: factory gateway with crews, triager and merger"] -->|"tiers, merge requests, merges"| H[(Code host)]
  O["Laptop: old gateway, switched off"]
```
