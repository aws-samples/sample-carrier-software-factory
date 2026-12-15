# Pause and resume

**Work in:** the factory gateway's dashboard, or your own terminal · **Before you start:** a factory runs on this gateway, from [Install, a new project](../03-new-project/) or [Install, an existing repository](../04-existing-repository/)

> **Pictures from GitLab.** The pictures on this page were taken on GitLab. On GitHub, a merge request is
> a pull request, and the same buttons are on the pull request's page. GitHub pictures come with
> a later release.

This page pauses everything the factory does on one gateway at once, and later lets it work
again as it was. The gateway itself stays up. Use it before you change something by hand, when
the factory does something you do not want, or for a quiet night. **Drain**, beside **Pause**,
is the slow way: the factory takes no new issue, its crews finish the issues they already took,
and then it pauses by itself.

You're done when the Overview shows the factory running again and the crews took their work up
where they left it.

A *factory gateway* is the copy of Kiro Crew where the factory runs, and its *dashboard* is its
pages in your browser. *Crews* are the agents that take the issues. Every word is on [What the
factory is](../01-what-it-is/).

A pause changes nothing of the work: the crews' claims, their merge requests and their folders
stay as they are, and each repository's "Merges here" and "Triages here" stay as you set them.
Chats you opened yourself, such as a design chat, are never paused. A second gateway on the same
repository is not paused either: pause it on its own dashboard.

```mermaid
stateDiagram-v2
  [*] --> Running
  Running --> Paused: Pause, nothing new starts and what runs may finish
  Running --> Paused: Force pause, what runs is ended at once
  Paused --> Running: Resume, everything is as before the pause
```

## Step 1: Pause the factory

Pause starts no new crew turn and no step on this gateway. A crew turn that is already running
ends on its own; the line says how many still finish. While the factory runs, the Overview has
three buttons at the top right: **Drain**, **Pause** and **Force pause**. Before you pause, note
the tiles of the Overview, such as "1 In progress": Step 3 compares with them.

**Do.** In the factory gateway's dashboard, on the **Overview**, choose **Pause**.

**You should see:** within a few seconds, one yellow line at the top of the Overview: "The
factory is paused on this gateway by `<who>` on the dashboard at `<time>`.", and only **Resume**
beside it. `<who>` is your login on the code host. When a crew turn was running, the line ends
with "`<n>` still finishing."; when none was, it does not.

![The Overview with the yellow line that says the factory is paused, and the button Resume](stopped-line.png)
<!-- picture: 2 overview-stopped, gitlab, trial 20261213-walks719, bundle bfa21f86081c -->

**Compare:** the time in the line with the time you chose **Pause**, and "on the dashboard" after
the name.

<details>
<summary>If it went wrong</summary>

- There is no **Pause**. The factory does not run on this gateway: open the dashboard of the
  gateway it runs on.
- The time in the line is earlier than your pause. Someone paused it before you: a second pause
  keeps the first name and time. The factory is paused all the same.
- The line says "The factory is draining on this gateway". Someone chose **Drain**: the line
  says how many issues are still held. **Pause** beside it pauses the factory now.
- "still finishing" stays for a long time. A crew turn takes its time to end: wait. Once
  paused, the Overview shows only **Resume**, so to end the turns now use the `--force` line of
  Step 4.

</details>

## Step 2: End what still runs

Force pause is Pause, and it also ends every crew turn and every command step that is running
now. The work a crew did in its folder stays. A run of the merger is not cut off: it finishes. On
the Overview, **Force pause** stands beside **Pause** while the factory runs: choose it in place
of Pause when something that runs must end now. Once the factory is paused, the Overview shows
only **Resume**; then the `--force` line of Step 4 ends what still runs.

**Do.** While the factory runs, on the **Overview**, choose **Force pause**, then **Force pause**
again in the box **Force pause the factory?**.

**You should see:** within a minute, the line says the factory is paused, without "still
finishing". A turn that does not end at once is ended again after 20 seconds.

**Compare:** the time in the line with the time you chose **Force pause**, and nothing still
finishing.

<details>
<summary>If it went wrong</summary>

- There is only **Resume**. The factory is already paused, as after Step 1: run the `--force`
  line of Step 4, or choose **Resume** first and then **Force pause**.
- There is no **Force pause** beside **Pause**. This Kiro Crew cannot end a running crew turn
  from outside: the pause holds, and the turns end on their own. Wait until "still finishing" is
  gone.
- A merge request was merged after the Force pause. A merger run that had started finished: it
  is never cut off. Nothing new starts after it.

</details>

## Step 3: Resume the factory

Resume takes the pause away, whoever set it. Every crew of this gateway gets a turn at once and
takes its work up where it left it.

**Do.** On the **Overview**, choose **Resume**.

**You should see:** within a minute, the line is gone, and **Drain**, **Pause** and **Force
pause** are back.

![The Overview after Resume, with the buttons Drain, Pause and Force pause back](after-resume.png)
<!-- picture: 2 overview-running, gitlab, trial 20261213-walks719, bundle bfa21f86081c -->

**Compare:** the tiles of the Overview with the ones you noted before Step 1: the same work is
there again.

<details>
<summary>If it went wrong</summary>

- Resume says the gateway's switches cannot be read. The file of the switches is broken, and
  the factory stays paused until it is fixed: ask the agent, as on [When something goes
  wrong](../11-when-it-goes-wrong/).
- A crew does not take its work up. Its own line on the **Crews** page says why: see [When
  something goes wrong](../11-when-it-goes-wrong/).

</details>

## Step 4: Do the same from your terminal

> **Your own part.** These are the same actions from your own terminal, for when the dashboard
> does not open or you work on the server. The factory gateway's own chat can also pause it: it
> writes a plan into the chat, and the pause happens only after you type yes.

**Do.** In your own terminal, run the one line you need: the first checks that all is well and
prints the state, the others pause, force pause, drain and resume.

<!-- held-by: carrier/src/carrier/carrier.sh -->
```bash
carrier check <name>
carrier pause <name>
carrier pause <name> --force
carrier pause <name> --drain
carrier resume <name>
```

- `<name>`: the factory gateway's name, `kirocrew-factory` unless you chose another home when it
  was made; `carrier list` names them. With one factory gateway on the machine you may leave it
  out.

**You should see:** within a few seconds, a few lines for each pause, drain and resume line.
`carrier check` prints more: all its checks, under headings, one of them a long line of JSON.
Under its heading `== what it does now`, it says how many repositories the gateway merges
(`merges: <n> repositories`); other lines can follow it, such as `merger accounts: <n>` or a
repository that needs an account of its own. The state is the line that starts with `stopped by`,
`running` or `draining since`; while it is paused:

```console
stopped by <who> via ee-config at <time>
```

or `running` once it runs, or this while it drains:

```console
draining since <time> by <who> via ee-config, <n> issue(s) held
```

`<who>` is your user name on the machine, and `<n>` is the number of issues the crews still hold.
Once a drain has ended by itself, the state line reads
`stopped by the drain asked by <who> via ee-config at <time>`. The time is written as
`2026-11-23T05:37:18Z`, in UTC. `carrier pause <name> --force` first names the turns it cuts.

**Compare:** the state line with the line on the Overview, which says "a terminal on this machine
(user `<who>`)" and writes the same time in your own time zone, such as "Nov 23, 2026, 5:37 AM".

<details>
<summary>If it went wrong</summary>

- `--force` ends with an error. This Kiro Crew cannot end a running crew turn from outside, as
  in Step 2: the factory is paused all the same, and the turns end on their own.
- It says this machine has more than one factory. Name the one you mean, as `carrier list`
  names it.

</details>

## What you have now

- A factory you can pause at once, from the dashboard or from your terminal, with the gateway up.
- After Resume, the same factory as before the pause: the same claims, merge requests and
  switches.
- **Drain** for a slow pause: the crews finish what they took, then the factory pauses.

```mermaid
flowchart LR
  P([You]) -->|"Pause, Force pause, Drain, Resume"| G["Factory gateway: Overview or carrier"]
  G -->|"nothing new starts; later everything goes on"| C["Crews, triager, merger"]
```
