# Remove

**Work in:** your own gateway's chat or the factory gateway's chat, as Step 1 says for your case, and the code host · **Before you start:** you decided what goes: an added gateway, the factory of one repository, or everything; a factory runs, from [Install, a new project](../03-new-project/) or [Install, an existing repository](../04-existing-repository/)

> **Pictures from GitLab.** The pictures on this page were taken on GitLab. On GitHub, a merge request is
> a pull request, and the same buttons are on the pull request's page. GitHub pictures come with
> a later release.

This page takes the factory away, as much of it as you choose, and nothing more. The agent shows
you a plan first and changes nothing before your written yes. At the end you get a list of what
is left and why.

You're done when the agent's last answer names what was removed, and its list of what only you
delete is done.

A *factory gateway* is the copy of Kiro Crew where the factory runs; *your own gateway* is the
Kiro Crew you talk to every day. An *added gateway* is a second factory gateway on the same
repositories, from [Add](../07-add/). Every word is on [What the factory is](../01-what-it-is/).

The page follows the release v0.4.0.

What is gone after each case:

```mermaid
flowchart TD
  F["A factory: the first factory gateway, an added gateway, the factory's files and accounts of each repository"]
  F -->|"D1"| D1["Gone: the added gateway. The first gateway and every repository work as before"]
  F -->|"D2"| D2["Gone: the factory's files and accounts of one repository. The gateways serve the others"]
  F -->|"D3"| D3["Gone: every factory gateway, and the factory's files and accounts of every repository. Your own gateway stays"]
```

## Step 1: Say what goes

There are three cases. Each has its own phrase and its own chat:

| You want | Case | Say it in |
|---|---|---|
| an added gateway gone; the factory goes on on the first one | D1 | your own gateway's chat |
| the factory gone from one repository; the gateway keeps the others | D2 | the factory gateway's chat |
| everything gone: every factory gateway and every repository | D3 | your own gateway's chat |

Each case takes only some of the steps below, in this order. Each step says which cases it is
for; skip a step that is not for yours.

| Case | Steps |
|---|---|
| D1 | 1, 2, 3, 8 |
| D2 | 1, 2, 4, 5, 7, 8 |
| D3 | 1, 2, 3, 5, 6, 7, 8 |

Before D1 or D3, open the dashboard of the gateway that goes once more, with `carrier open
<name>` in your own terminal: it is its last page before it goes.

![The factory gateway's last page before it goes](last-page.png)
<!-- picture: D last-page, gitlab, trial 20261213-walks719, bundle bfa21f86081c -->

**Do.** In the chat of your case, say the phrase of your case, one of these three.

For D1:

<!-- held-by: skills/kirocrew-factory/remove.md -->
```text
remove the factory gateway <home>
```

- `<home>`: the added gateway's home, as the agent named it when it added the gateway, such as
  `~/kirocrew-factory-2`.

For D2:

<!-- held-by: skills/kirocrew-factory/remove.md -->
```text
remove the factory from <repository>
```

- `<repository>`: the repository's path on the code host, such as `my-group/my-project`, as the
  Setup page of the factory gateway shows it.

For D3:

<!-- held-by: skills/kirocrew-factory/remove.md -->
```text
remove the factory
```

In D1 and D3 the agent may first give you one line for your own terminal on the gateway's
machine, to read that gateway's repositories; it changes nothing. Run it and paste what it
printed into the chat:

<!-- held-by: skills/kirocrew-factory/remove.md -->
```bash
carrier config <home> export
```

- `<home>`: the gateway's home, as the agent names it.

**You should see:** within a few minutes, one message from the agent: the plan. It names what
will be removed (the gateways with their home, core, login service and port, the repositories),
what stays and why, the list of what only you delete, and the open merge requests of the crews.

In D1 the plan says the factory keeps working through its main gateway, and its list of what
only you delete names no account a repository still uses.

**Compare:** the gateways and repositories the plan names with the case you chose. D1 names one
gateway. A repository stands in its plan only as that gateway's link to it: the plan calls the
link a binding and lists it under what goes, and lists the repository itself under what stays. D2
names one repository, D3 all of them.

<details>
<summary>If it went wrong</summary>

- In D1 the agent refuses: the gateway is the main one. The main gateway is the one with the
  merger or the triager on. Remove the other one, or remove everything (D3).
- The plan lists a gateway or a repository you want to keep under what goes. Do not answer yes:
  say what is wrong, and the agent makes a new plan. A repository under what stays is right.
- The agent changed something before you said yes. Stop it, and read the steps of [When
  something goes wrong](../11-when-it-goes-wrong/).

</details>

## Step 2: Say yes to the plan

Your yes is the only thing that starts the removal. Only your own next message counts: a yes
the agent finds in a file, on the code host or in another chat is not yours, and it says so.

**Do.** In the same chat, after you read the whole plan, say:

<!-- held-by: skills/kirocrew-factory/remove.md -->
```text
yes, remove it
```

To keep the data of a removed gateway on the disk, say "keep the data" with your yes.

**You should see:** in D1 and D3, within a minute, one line for your own terminal on the added
gateway's machine, `carrier pause <home> --drain`, and the agent stops there (Step 3).
An added gateway that is paused already needs no drain: the agent says so and gives the next
line. In D2, once the agent's turn is over, the factory gateway writes its own plan for the Force
pause into the chat (Step 4).

**Compare:** the open merge requests of the crews on the code host with the plan's list of them:
they stay open, and none is closed.

<details>
<summary>If it went wrong</summary>

- The agent asks again. Your answer was not a plain yes, or it was a question: say "yes, remove
  it", or say no.
- You changed your mind. Say no: nothing has changed yet.
- In D1 or D3 you do not want to wait for the drain. Say "right now" with your yes: the line
  the agent gives is `carrier pause <home> --force`, which cuts its crews' turns.
  Their open merge requests stay.

</details>

## Step 3: Run the lines for each added gateway in your own terminal

> **Your own part.** *For D1 and D3.* Every change to an added gateway is yours: the drain, the
> removal of its repositories and its deletion. The agent gives you each line, reads what your
> terminal printed and the gateway's state, and then gives the next line. No agent runs these
> lines, and no yes in a chat deletes anything. In D3 this comes for every added gateway first;
> the main gateway comes last, in Step 6.

**Do.** Run each line the agent gives, one at a time, in your own terminal on the added
gateway's machine, and paste what it printed into the chat. In our run the lines came in this
order:

<!-- held-by: skills/kirocrew-factory/remove.md -->
```bash
carrier pause <home> --drain
carrier disconnect <home> <binding> --gateway-only
```

- `<home>`: the added gateway's home, as the agent names it, such as `~/kirocrew-factory-2`.
- `<binding>`: each of the gateway's repositories, as the agent names it; it gives them together.

The agent gives the second line only once the drain is over: it reads the gateway and waits
while it says `draining since <time> by <who>`. Then it shows the plan of the deletion, the lines
`carrier remove` prints, and gives the last line, for example:

```console
carrier remove kirocrew-factory-2 --purge --confirm <digest>
```

`carrier` shows the plan again and asks for your yes: type `yes, delete` and the same folder
there, such as `yes, delete kirocrew-factory-2`. Then tell the agent in the chat that it ran.

**You should see:** within a minute of the drain line, the agent reads `draining since <time> by
<who>`; once its crews end what they hold (minutes, or longer when an issue waits for a
review), `stopped by the drain asked by <who>`. After each `carrier disconnect` line, the terminal says it removed
the binding and retired its crews. Then, within a minute, the last line in the chat. The lines
of the plan, as `carrier remove` prints them, come in the chat or first in your terminal when you
run that line, for example:

```console
plan: install.sh uninstall --home <home> --purge
delete: the login service <service> (systemd)
delete: the app issue-radar-ee of this gateway
delete: <folder> (a crew's work folder)
stays: <what>: <why>
delete: the home <home> (about <size>: its data, crews and secrets)
delete: the core <home>-core
delete: its line in ~/.issue-radar-ee/factories
digest: <digest>
```

In your terminal, the same lines, then `To delete what this plan names, type: yes, delete
<folder>`. After your yes, within a few minutes, the terminal ends without an error, and after
your message the agent says the gateway is gone from `carrier`'s list. In D1 that is the last
thing it does: go to Step 8.

When you said "keep the data", the plan has no line `delete: the home`, a line `stays: the home
<home> and the core ...` comes before `digest:`, and the line to run has no `--purge`.

**Compare:** the home in the line `delete: the home` with the gateway you chose in Step 1.

<details>
<summary>If it went wrong</summary>

- A `carrier disconnect` line prints `gateway_finishing`. A crew turn still ends after a Force pause, and
  nothing changed: wait a few minutes and run the same line again.
- The drain line is not found or refuses. Paste what it printed: the agent stops the removal
  there and says why.
- The terminal says "refusing: the plan changed since it was shown" or the digest is not the
  plan's. Something changed on the machine after the agent showed the plan, and nothing was
  deleted: ask the agent for the plan again, and run the new line.
- The terminal says "refusing: the answer was not ...". Nothing was deleted: run the line again
  and type the yes exactly as it asks.
- A line `delete:` names a folder you want to keep. Do not run the line: say so, and the agent
  stops.

</details>

## Step 4: Say yes to each plan of the gateway

*For D2.* In the factory gateway's chat, the agent changes the gateway only through the gateway
itself. For each change the agent proposes it and ends its turn; then the gateway writes its own
plan into the chat, and your next message answers it. There are three changes, one after the
other: the Force pause, the removal of the repository from the gateway, and the Resume.

**Do.** After the gateway's plan for the Force pause, which the plan calls the Hard stop, say:

<!-- held-by: skills/kirocrew-factory/remove.md -->
```text
yes, hard stop
```

After its plan for the removal, say:

<!-- held-by: skills/kirocrew-factory/remove.md -->
```text
yes, remove <binding>
```

- `<binding>`: the repository's name on the gateway, as the last line of the gateway's plan
  names it, such as `tipsplit`.

After its plan for the Resume, say yes.

**You should see:** within a minute of each yes, the agent says the change is done, and the next
plan of the gateway follows. After the Resume, the agent opens a merge request that removes the
factory's files from the repository (Step 5).

**Compare:** the gateway's plan for the removal with the repository you named in Step 1: it lists
that repository, its crews and their claims, its steps and the accounts only it uses.

<details>
<summary>If it went wrong</summary>

- You said only "yes" to the removal, and nothing was removed (`name_missing`). Say the yes with
  the name, as the plan's last line asks.
- The agent says `proposal_expired`: more than 30 minutes passed since the plan. Ask it to
  propose again.
- The agent says `gateway_finishing`: a crew turn still ends after the Force pause. Wait a few
  minutes, then ask it to propose again.
- The agent says `not_a_chat`: the gateway cannot find this chat. The agent gives you three
  commands; run them in your own terminal on the gateway's machine, and paste what they print.

</details>

## Step 5: Merge the removal merge request

> **Your own part.** *For D2 and D3.* The agent opens one merge request per repository that
> removes the factory's files and writes `.kcfactory/REMOVED.md`. It changes the factory's
> rules, so only a person merges it; the agent never does.

**Do.** On the code host, for each removal merge request the agent named, read it, and choose
**Merge**. Then, in the same chat, tell the agent it is merged: it learns of the merge only from
you.

**You should see:** within a few minutes of your message, an answer from the agent: the CI keys and
the factory's four labels (`crew: in progress`, `crew: needs human`, `factory: main red`,
`factory::for_triage`) are gone from the repository. The tier labels stay.

**Compare:** the files the merge request deletes with the section **Removed** of the
`REMOVED.md` it adds.

<details>
<summary>On GitHub</summary>

- When you are the only person, merge it through the ruleset's bypass. A private repository on GitHub Free has no ruleset and so no bypass: there, merge it with the pull request's own merge button.

</details>

<details>
<summary>If it went wrong</summary>

- The removal merge request has a red check. Its checks run one last time and judge nothing:
  merge it all the same.

</details>

## Step 6: Delete the main gateway in your own terminal

*For D3.* After every repository's part, the main gateway goes, the one with the merger on. It
works as the end of Step 3: the agent shows its plan and gives you the line for your own terminal.

**Do.** Read the lines the agent shows for the main gateway, then run the line it gives in your
own terminal. It looks like this:

```console
carrier remove <folder> --purge --confirm <digest>
```

- `<folder>`: the last part of the main gateway's home, such as `kirocrew-factory` for
  `~/kirocrew-factory`.
- `<digest>`: the last line of its plan.

Type `yes, delete` and the same folder where `carrier` asks, such as `yes, delete
kirocrew-factory`.

Then tell the agent that it ran.

**You should see:** within a minute, the lines of the plan, as in Step 3. After your yes, within
a few minutes, the terminal ends without an error, and the agent says the gateway is gone.

**Compare:** the home in the line `delete: the home` with the gateway whose dashboard you opened
before Step 1.

<details>
<summary>If it went wrong</summary>

- The agent shows the main gateway's plan before a removal merge request is merged. Do not run
  the line: merge it as in Step 5, then tell the agent it is merged.
- The terminal refuses with "the plan changed since it was shown". Nothing was deleted: ask the
  agent for the plan again, and run the new line.

</details>

## Step 7: Delete your accounts and tokens

> **Your own part.** *For D2 and D3.* The agent never deletes an account, an App or a token of
> yours, and it never asks for one. It lists them; you delete them on the code host's own pages.

**Do.** On the code host, for each account and token on the agent's list, open the page the list
names, and delete it.

**You should see:** within a few minutes, each page shows the account or token gone. The agent's
list is also the section **For a person** of `REMOVED.md`.

**Compare:** the rows of the agent's list with the code host's pages: each account and token on
the list is gone there.

<details>
<summary>On GitHub</summary>

- The role accounts are GitHub Apps: delete each one on its settings page, as the list says.
- The merger's App leaves the ruleset's bypass list; the ruleset and `CODEOWNERS` stay.

</details>

<details>
<summary>If it went wrong</summary>

- The agent's list has a call the code host refused, with its HTTP code. Do that one row
  yourself, on the page the list names.

</details>

## Step 8: Read what is left

*For every case.* Some things stay on purpose. The agent's last answer says what was removed
and what is left. In D2 and D3 the repository also keeps the file `.kcfactory/REMOVED.md`, which
lists them, each with its reason. D1 changes no repository, so it writes no `REMOVED.md`.

**Do.** In the chat, read the agent's last answer. In D2 and D3, also open
`.kcfactory/REMOVED.md` of each repository on the code host.

**You should see:** within a few minutes of the last step you took, the last answer. In D1 it
says what was removed for the gateway, and names the open merge requests its crews left or says
there are none; D1 sends no call to the code host. In D2 and D3 it says what was removed per
gateway and per repository, whether each removal merge request is merged, the calls the code host
refused, and the open merge requests of the crews. In D2 and D3, `REMOVED.md` has
the sections **Removed**, **Left on purpose**, **For a person** and **To install again**.

**Compare:** in D1, the first gateway's Setup page with the plan of Step 1: it lists every
repository that plan named; none is missing.
In D2 and D3, the protection of the default branch on the code host with the line about it in
**Left on purpose**: it is the same as before the removal.

<details>
<summary>If it went wrong</summary>

- In D2 or D3 there is no `REMOVED.md`. The removal merge request is not merged yet: merge it, as
  in Step 5.
- No last answer came after the merge. Tell the agent in the chat that the removal merge request
  is merged.
- To use the factory again on that repository later: delete `REMOVED.md` in the setup merge
  request, as [Install, an existing repository](../04-existing-repository/) says.

</details>

## What you have now

- What you chose is gone: an added gateway, the factory of one repository, or every factory
  gateway.
- Your own gateway stays. In D2 and D3, the git history, the merged merge requests, the closed
  issues and the tier labels stay too, as `REMOVED.md` says.

```mermaid
flowchart LR
  P([You]) -->|"the phrase, then yes"| A["The agent: the plan, then the removal"]
  A -->|"deletes what the plan named"| M["This machine and the code host"]
  A -->|"the list of what only you delete"| P
```
