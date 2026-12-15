# Add a factory gateway

**Work in:** your own gateway's chat, the added gateway's dashboard, the code host, and on a server your own terminal · **Before you start:** a factory runs, from [Install, a new project](../03-new-project/) or [Install, an existing repository](../04-existing-repository/); for a server, `ssh <server>` from this machine opens a shell there without a password, and on the server an ssh key that may read the installer's repository, as `carrier` needs on this machine

> **Pictures from GitLab.** The pictures on this page were taken on GitLab. On GitHub, a merge request is
> a pull request, and the same buttons are on the pull request's page. GitHub pictures come with
> a later release.

This page gives the factory a second gateway: a second machine, or a second home on this one,
that runs crews of its own on the same repository. The factory then works more issues at a
time. The added gateway brings each repository with "Merges here" and "Triages here" off, so
the first gateway still triages and merges it, and nothing is merged twice.

You're done when an issue filed after the add was taken by a crew of the added gateway and
merged by the first gateway's merger.

A *factory gateway* is a copy of Kiro Crew where the factory runs. The *triager* gives each new
issue its tier, the *merger* merges what passed, and *crews* take the issues. Your *own gateway*
is the Kiro Crew you use every day; its agent does the add. Every word is on [What the factory
is](../01-what-it-is/).

```mermaid
flowchart LR
  subgraph B7["Before"]
    L1["Laptop: own gateway, and the first factory gateway with crews, triager and merger"]
    S1["Server: nothing of the factory"]
  end
  subgraph A7["After"]
    L2["Laptop: unchanged. The first factory gateway still triages and merges"]
    S2["Server: the added gateway with its own crews, and no account of the triager or the merger"]
  end
  L1 -->|"settings and the automation account, without the triager's, the merger's or any crew's, copied in a file that is deleted after"| S2
```

## Step 1: Ask for the added gateway

`carrier add` makes an empty factory gateway, then copies the first gateway's settings and its
automation account to it in a file that is deleted at the end. The keys of the triager and the
merger are never copied, and the file never passes through a chat. No crew is copied either: the
added gateway gets crews of its own in Step 6. From its own session the agent usually cannot read
the first gateway's settings, so it hands you `carrier add` for your own terminal (Step 2).

**Do.** In your own gateway's chat, say:

<!-- held-by: skills/kirocrew-factory/gateways.md -->
```text
Add a factory gateway on <where>
```

- `<where>`: the name you give `ssh` for the server, for example `build1`, or `this machine`
  for a second home here.

**You should see:** within a few minutes, either the line `carrier add` (with the options the
agent fills in, such as the server) for your own terminal, which is Step 2, or a plan that ends by
waiting for your yes: answer "yes" or choose the choice that says yes. A plan names the added
gateway's home (on this machine such as `kirocrew-factory-2` beside the first one's), its port
(the first free one from 5600), crews only with no merger and no triager, and nothing changed on
your own gateway or the first one. Then, within 15 minutes (7 in our November 2026 stand run), the
agent says the added gateway is made, with its home and its port. The agent may ask more; answer
what you know, and say "you decide" for the rest.

**Compare:** the added gateway's home exists where the agent put it: `ls` of it in your own
terminal (on a server, after `ssh` to it) lists its files. On this machine it is another folder
than the first factory gateway's home.

<details>
<summary>If it went wrong</summary>

- The plan says the first gateway has no repository connected, while it works your repository.
  Tell the agent the repository is connected on the first gateway, and ask it to read the first
  gateway's settings again.
- The agent stops and names programs the machine still needs (git, the code host's program,
  kiro-cli), from the installer's list "This machine still needs: ..." Install them on the server with the commands it gives, then tell
  the agent "done".
- On a server the agent stops with `agent_not_ready`: Kiro is not signed in there yet. Do Step 3
  first, tell the agent "done", and it goes on with the copy.
- The agent stops and gives you `loginctl enable-linger`. Linux refused it to the agent: run it
  on the server in your own terminal, then tell the agent "done". Without it, the gateway stops
  when the last SSH session ends.
- `carrier add` says that on the server uv could not fetch carrier from the code host. The
  server has no key that may read the installer's repository: ask whoever gave you the factory
  to let the server's key read it, then run `carrier add` again. Nothing was changed.
- The agent gives you `carrier add ... --commit <sha>` while the first gateway runs a release
  (`carrier` names it, such as `release v0.2.7`). Leave out `--commit`: the added gateway then
  gets the release of your `carrier`.
- The agent says the copy was refused. Nothing changed: the agent says why, and asking again
  after the fix starts over.

</details>

## Step 2: Copy the settings when the agent hands it to you

> **Your own part.** The copy is a file with the automation account's key. Kiro Crew does not
> let an agent read the first gateway's settings, so `carrier add` run from the agent's session
> makes nothing and prints `carrier add` with its options for you: run that one line in
> your own terminal, where the keys stay on your machine; it makes the added gateway and copies
> the settings in one go, and its first line names the home and the port it makes. The two
> commands below are the copy alone, for an added gateway that holds no settings yet. When the
> agent says the copy is done, skip this step.

**Do.** Run the commands the agent gave, in your own terminal, in the order it gave them: most
often the one line `carrier add`, which makes the added gateway and copies the settings itself.
When the agent gives the copy by hand instead, its
form, with the values the agent fills in:

<!-- held-by: skills/kirocrew-factory/gateways.md -->
```bash
ee-config export --with-secrets --second-gateway -o <file> --home <home 1>
bash install.sh factory config --home <home 2> --from <file> --as added
```

- `<file>`: the file the agent names, such as `~/second-gateway.bundle`.
- `<home 1>`: the first factory gateway's home, `~/kirocrew-factory` unless you chose another.
- `<home 2>`: the added gateway's home, as the agent named it in Step 1.

**You should see:** within 2 minutes for the copy by hand, within 15 minutes for `carrier add`
(it also makes the gateway), lines that include "deleted `<file>`" (`carrier add` names its own
bundle file), "merges: 0 repositories", "as expected: This gateway merges and triages no
repository" and "setup check: all green". When Kiro is
not signed in there yet, the last line says `agent_not_ready` instead: do Step 3.

**Compare:** the file is gone: `ls` of it in your terminal says "No such file".
Tell the agent the last lines when it asks; never paste a key or a sign-in link into a chat.

<details>
<summary>If it went wrong</summary>

- The agent's commands start with a `cd` into a folder that is not there. That was the agent's
  own copy of the bundle, cleaned up since: run the commands from the EE folder of your own
  unpacked installer bundle (the EE zip unpacked inside the bundle's `ee/` folder).
- `carrier add` says that an added gateway of the first one holds no settings (an add that
  stopped at the copy) and makes nothing. It prints the copy for that home as `carrier config
  <home 1> export --with-secrets --second-gateway -o <file>` and `carrier move apply <home 2> --from
  <file> --as added`, the same copy as the commands above: run those two in your own terminal,
  in a folder only you can read.
- `carrier add` says `not_a_release`: your `carrier` was installed from a commit of the
  installer, not a release. Run `carrier add` again with `--commit <full sha>` of that commit,
  as the line and the agent name it.
- The second command refuses. Nothing changed: tell the agent what it printed. The file is
  deleted however it ends, except when the refusal names a missing program (git or the code
  host's program): install it and run the command again, or delete the file.

</details>

## Step 3: Sign in to Kiro on the server

> **Your own part.** The Kiro sign-in is your account. On a server you sign in yourself, in your
> own terminal; the agent waits for your "done". On this machine the added gateway shares your
> `kiro-cli` sign-in, and you skip this step, unless the agent says `agent_not_ready` (see "If
> it went wrong").

**Do.** In your own terminal:

<!-- held-by: skills/kirocrew-factory/gateways.md -->
```bash
ssh <server>
kiro-cli login
```

- `<server>`: the same name as in Step 1.

**You should see:** within 5 minutes, `kiro-cli login` says you are signed in. Tell the agent
"done": it then says the gateway is added, with its home and its port.

**Compare:** the account `kiro-cli` names with the one you use on this machine.

<details>
<summary>If it went wrong</summary>

- `kiro-cli` is not found on the server. The agent's list of Step 1 named it: install it first.
- `kiro-cli login` prints an address, and the server has no browser to open it. Open it on any
  machine with a browser. When you cannot, the gateway signs in with your Kiro API key, as
  [Before you start](../02-before-you-start/) says. On the server, put the line
  `KIRO_API_KEY=<your key>` into the `.env` of the added gateway's home, run `chmod 600` on that
  file, and run `carrier restart <home>`. Then tell the agent "done".
- On this machine the agent says `agent_not_ready` for the added gateway. Your own gateway
  signs in with `KIRO_API_KEY` from its own `.env`, and the added gateway does not read that
  file. Put the same line into the `.env` of the added gateway's home, as above, and run
  `carrier restart <home>`.

</details>

## Step 4: Open the dashboard of the added gateway

> **Your own part.** The sign-in link is a password for the added gateway's dashboard, so you
> open it from your own terminal and no agent sees it.

Follow 4a when the added gateway is on this machine, 4b when it is on a server.

### 4a. On this machine

**Do.** In your own terminal:

<!-- held-by: skills/kirocrew-factory/gateways.md -->
```bash
carrier open <home>
```

- `<home>`: the added gateway's name or home, as the agent named it in Step 1, such as
  `kirocrew-factory-2`.

**You should see:** within a minute, the added gateway's dashboard opens in your browser. On a
machine without a browser, `carrier open` prints "no browser this command can open", the link
and a tunnel line instead. With a browser on this same machine, open the link and leave the tunnel
line alone; from another machine, run the tunnel line there first, then open the link there.

**Compare:** the port in your browser's address bar with the port the agent named.

<details>
<summary>If it went wrong</summary>

- The browser shows no page. The gateway is still starting: wait a minute and reload.

</details>

### 4b. On a server

**Do.** In your own terminal, run the first line and leave it open: it is the tunnel to the
server. In a second terminal, run the second line:

<!-- held-by: apps/issue-radar-ee/install.sh -->
```bash
ssh -L <local port>:127.0.0.1:<port> <server>
ssh <server>
```

- `<local port>`: a port that is free on this machine, such as `15490`; not the first factory
  gateway's port, which this machine already uses.
- `<port>`: the added gateway's port on the server, as the agent named it.
- `<server>`: the same name as in Step 1.

Then, on the server:

<!-- held-by: skills/kirocrew-factory/gateways.md -->
```bash
carrier open <home>
```

- `<home>`: the added gateway's name or home on the server, as the agent named it, such as
  `kirocrew-factory-2`.

**You should see:** within a minute, `carrier open` prints a link. Open it in your browser with
its port changed to `<local port>`: the added gateway's dashboard opens.

**Compare:** the Setup page of Step 5 says "This is an added gateway": the dashboard is the added
one, not the first.

<details>
<summary>If it went wrong</summary>

- The link does not open. The tunnel's terminal was closed: open it again.
- The browser shows no page. The gateway is still starting: wait a minute and reload.

</details>

## Step 5: Look at the Setup page of the added gateway

The Setup page shows each account and switch of a gateway. On the added gateway it says that it
merges and triages no repository, and each repository's Merging and triage block shows the
merger and the triager rows with no account and their switches off.

**Do.** In the added gateway's dashboard, open the app **Issue Radar EE**, choose **SETTINGS** on
its left side, then **Setup**.

**You should see:** within a few seconds, the Setup page with, plain and with no warning sign,
"This gateway merges and triages no repository: each repository's Merging and triage block on
that repository's settings page says who does." (since release 0.3 the switches that are off here are no warnings; since
release 0.4 there is no "added gateway" line). The picture shows a release before 0.4.

![The added gateway's Setup page, with the triager and the merger off](added-setup.png)
<!-- picture: C added-setup, gitlab, trial 20261128-fornax7, bundle e76e06443315 -->

**Compare:** the first gateway's Setup page: there the repository's "Merges here" and "Triages
here" are on.

<details>
<summary>If it went wrong</summary>

- **Settings** opened a page without **Setup**. That is the gateway's own settings: open the app
  **Issue Radar EE** first, and choose **SETTINGS** on its left side.
- The page also lists lines marked "Problem" that name the operator's token ("Problem:
  not_carried.", the code `credential_not_carried`; "This person's token was not brought to this
  gateway, so their actions here are refused.") and "Could not read whether the code host needs a
  person's approval before a merge.". On an added gateway these are meant: your own token stays on
  the first gateway. Approve and comment on the code host. That the gateway neither triages nor
  merges is the plain line under "This is an added gateway", not a warning.

</details>

## Step 6: Watch an issue merge

The crews of both gateways take issues of the same repository. The first gateway still gives
each new issue its tier and merges what passed; an issue whose tier waits for a person waits for
your approval as before.

**Do.** The added gateway has no crew yet: the first gateway's crews are not copied. In the
added gateway's dashboard, open the app **Issue Radar EE** and add a crew with **Add a crew** on
the repository's page, as on the first gateway, with a name the first gateway's crews do not use.
Your token is not on the added gateway, so the page then asks for the crew's own token: make a
project access token on the code host as the line says (role Developer, scopes `api` and
`write_repository`) and paste it there. Then, on the code host, open a small issue in the repository, and watch it
on the Issue Radar page of either gateway.

**You should see:** within 20 minutes for a small issue (9 in our November 2026 stand run), the
triager gives it its tier, a crew takes it and opens a merge request, and both reviews pass.
When the tier waits for a person (`tier::2`), approve the merge request on the code host; then
the merger merges it, and the issue is closed on the code host and leaves the Issue Radar
page's list of open issues.

![The merged merge request on the Issue Radar page](mr-reviews.png)
<!-- picture: C mr-reviews, gitlab, trial 20261123-4, bundle c5d5be676de76727917b559867d2c88221acadbe -->

**Compare:** on the **Crews** page of the added gateway, the crew with the issue among its open
work items, such as "OPEN WORK ITEMS 1 / 3"; and the account of the merger's note on the code
host with the one that merged before the add: it is the same.

<details>
<summary>If it went wrong</summary>

- Both gateways list a crew of the same name, and the crew's note on the issue does not say
  which gateway it came from. Read the open work items on each gateway's **Crews** page: the one
  that lists the issue took it.
- A crew of the first gateway took the issue. Both gateways take work: open a second small
  issue while the first is still in work, and see a crew of the added gateway take it.
- The merge request's `factory-tier` check says it changes what users see but no screenshot is
  attached, and the crew says it cannot take one: the server has no Node or no browser. Attach
  a picture of the change yourself, as a comment on the merge request, then run its pipeline
  again.
- No crew takes the issue: see [When something goes wrong](../11-when-it-goes-wrong/).

</details>

## What you have now

- Two factory gateways with crews on the same repository.
- One gateway that triages and merges: the first one, as before.

```mermaid
flowchart LR
  G1["First factory gateway: crews, triager, merger"] -->|"tiers and merges"| H[(Code host)]
  G2["Added gateway: crews only"] -->|"merge requests"| H
```
