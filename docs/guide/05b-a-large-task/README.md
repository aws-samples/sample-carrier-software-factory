# A large task, in order

<!-- reading page -->

**Work in:** nothing; this page is for reading · **Before you start:** a repository with the factory on it ([Install, an existing repository](../04-existing-repository/)), and the words of [What the factory is](../01-what-it-is/)

> **Pictures from GitLab.** The pictures on this page were taken on GitLab. On GitHub, a merge request is
> a pull request, and the same buttons are on the pull request's page. GitHub pictures come with
> a later release.

Some work is too big for one issue. It is several steps, and some steps must wait for others.
This page shows how you give the factory such a task and its order, how the factory keeps to
the order, and how you change the order while the task runs. Masha's CSV export is the example,
as the factory ran it on a test repository; Masha is a person in `humans`. Issue Radar is the
app Issue Radar EE on the factory gateway: it reads the repository again and again, and each
read is a *pass*.

You're done when you can say what a route comment holds, which steps wait and why, and what
happens to work in flight when you change the route.

```mermaid
flowchart LR
  subgraph B1["Before"]
    I1["Six issues, all open to the crews at once"]
  end
  subgraph A1["After this page"]
    I2["One task with a route: the steps that must wait carry route: waiting, and go in order"]
  end
  I1 -->|"reading"| I2
```

## The task and its steps

- **The task** is one issue, the *parent*, with the label `route: parent`. You put the label
  on the parent yourself, before you post the route: a route on an issue without it is not read.
  In the example it is #2, "CSV export".
- **A step** is an ordinary issue of the same repository. A step for a crew is an issue a
  crew's tiers take. A *step for you* is an issue that carries the repository's needs-human
  label (`crew: needs human` unless its settings name another) from the
  start and says what to do: you do it and close it. It is the same label a crew sets when it
asks you a question; on a step for you, it means the step is yours.
- **The route** is one comment on the parent that draws the order of the steps. It is written by
  you, or by anyone in `humans`, the list of people in the factory's rules. A comment of the
  same form by anybody else, a crew included, is ignored.
- **Issue Radar's answer** is a comment it posts under each route it read: accepted or refused,
  and what changed. That answer is the record; without one, the route has not been read yet.

File the steps with `route: waiting` already on each one that has an earlier step, then post
the route: until Issue Radar has read the route, a step without the label is open to a crew.
Masha did so.

The example had six steps: #3 writes the export format, #4 is Masha's: she reads the format, #5
writes the writer, #6 the download button, #7 is Masha's: the bucket and its credentials, and #8
is the end-to-end test. The parent #2 itself comes last.

## The route comment

The comment's first line is exactly `<!-- factory-route -->`. Under it, any words for people,
then exactly one `mermaid` block. Every box of the diagram starts with `#` and an issue number;
the rest of the box is for people. `A --> B` means B comes after A, and `&` joins several
boxes. Only these lines are read: `flowchart` with a direction (`LR`), boxes `id["text"]`,
`id("text")` and `id{{"text"}}`, arrows `-->` with or without `|text|` on them, `&`,
`subgraph … end` as plain grouping, `classDef`, `class` and `:::name` for colours, and `%%`
lines. A box may have no arrow into it. This is the route of the example:

```markdown
<!-- factory-route -->
The order of the CSV export.

~~~mermaid
flowchart LR
  f["#3 export format"] --> ok["#4 I read the format"]:::human
  ok --> w["#5 writer"] & b["#6 download button"]
  cr["#7 bucket and credentials"]:::human
  w & b & cr --> t["#8 end-to-end test"]
  t --> p["#2 CSV export"]
  classDef human fill:#ffe9a8,stroke:#b58900
~~~
```

Write the fence of the `mermaid` block with three backticks in your comment; this page shows it
with tildes only so that it fits inside its own block. GitLab and GitHub both draw the diagram
in the comment. The colour class marks your own steps for people; nothing reads it.

![Parent #2, "CSV export", with the labels route: parent and route: waiting, and the route comment below](route-on-parent.png)
<!-- picture: routes route-on-parent, gitlab, trial 20261128-e2eeg1, bundle 57ecf0b90611 -->

The parent with `route: parent` and the route comment, its diagram drawn by GitLab.

Within about a minute Issue Radar answered under it: "Route accepted: 7 steps", then which step
waits for which: "#4 waits for #3. #5 waits for #4. #6 waits for #4. #8 waits for #5, #6, #7."
and "#2 waits for #8."

## Which steps wait

A step with an earlier step that is still open carries the label `route: waiting`, the
*lock*. While the
label is on, no crew is given the step, and the merger does not merge its merge request. Once
every earlier step is closed, Issue Radar takes the label off, and a crew takes the step as
any other issue.

On the first day two things were free: #3 for a crew, and #7 for Masha. The rest waited.

![Step #5, the writer, with the label route: waiting](waiting-step.png)
<!-- picture: routes waiting-step, gitlab, trial 20261128-e2eeg1, bundle 57ecf0b90611 -->

A step that waits: #5 carries `route: waiting` until #4 is closed.

A crew that tries to take a waiting step is refused. In the run a crew asked to take #8 while it
waited got the answer "#8 carries route: waiting: it is not free to take", and left it; when #8
was free, the same crew took it.

When one step frees two others, both go at once. Masha closed #4, and #5 and #6 lost
`route: waiting` in the same pass; the crew opened a merge request for each.

![Issue Radar with #5 and #6 in work at the same time](parallel-steps.png)
<!-- picture: routes parallel-steps, gitlab, trial 20261128-e2eeg1, bundle 57ecf0b90611 -->

Two steps in work at once, after the one step they both waited for was closed.

## Your own steps

Your step gets its row in "Needs you" on the factory gateway's Overview, the list of what waits
for you, once it is free: at once when it waits for nothing (#7), otherwise when its lock goes.
From its row you open a chat about that one issue; the chat acts on the code host under your
login, and writes on the issue what it did.

![The Overview's Needs you with the rows of steps #7 and #4, each with Open and Open a chat](needs-you.png)
<!-- picture: routes needs-you, gitlab, trial 20261128-e2eeg1, bundle 57ecf0b90611 -->

"Needs you" with Masha's two steps, #7 and #4, each with "Open a chat". In the run #4 showed
while it still waited for #3; that is a fault of the factory, and its row belongs after the lock
goes. "Open" goes to the issue on the code host.

Masha opened the chat from the row of #7, said she had made the bucket by hand, and asked it to
close the step. It closed #7 and wrote a short note on it. For #4 she first asked what the
format decides, read the answer, and then had the chat close #4.

![The chat of the row of #7: what the step is, which step waits for it, then "Issue #7 is closed"](needs-you-chat.png)
<!-- picture: routes needs-you-chat, gitlab, trial 20261128-e2eeg1, bundle 57ecf0b90611 -->

The chat from a "Needs you" row: it says where the step stands, and closes it on your word.

## Changing the route while it runs

New facts change the plan. Masha found three bugs by hand while the end-to-end test #8 had its
merge request open. To put them before the test, she did these three things, in this order:

1. Filed the three new steps, #9, #10 and #11.
2. Put `route: waiting` on #8, the step that now has to wait.
3. Posted a new route comment on the parent, with `#9 & #10 & #11 --> #8` added.

The order matters: the old route still says #8 is free until the new one is read. Post the new
route within about a minute of the lock. Issue Radar takes a lock off a step the route in force
calls free after about a minute and two walks, so a slower comment loses the lock until the new
route is read.

![Parent #2 with Issue Radar's answer to the changed route: added #9, #10, #11, and #8 now waits for them](changed-route-answer.png)
<!-- picture: routes changed-route-answer, gitlab, trial 20261128-e2eeg1, bundle 57ecf0b90611 -->

The answer says what changed: "added #9, #10, #11; new arrows #9 → #8, #10 → #8, #11 → #8."

What happens to the step that now waits depends on where its work stands:

- **Not taken yet:** it gets the lock and is not given out.
- **Taken, no merge request yet:** the crew finishes and opens its merge request.
- **With an open merge request:** the merger does not merge it while the lock is on, even when
  you approved it.
- **Already merged and closed:** nothing; it stays done.

A change can pause work under way; it never throws work away.

![Merge request 7 of step #8: approved by the person, its pipeline passed, still open](held-mr.png)
<!-- picture: routes held-mr, gitlab, trial 20261128-e2eeg1, bundle 57ecf0b90611 -->

The held merge request: approved, its pipeline passed, and still not merged while #8 waits.
The merger's note on it, further down the page, said "not merged at `6034ffc8`: step #8 waits by
its route".

![Needs you with the held merge request 7 as a row: "not merged: step #8 waits by its route"](needs-you-held.png)
<!-- picture: routes needs-you-held, gitlab, trial 20261128-e2eeg1, bundle 57ecf0b90611 -->

A held merge request is also a row in "Needs you".

When #9, #10 and #11 were merged and closed, #8 lost its lock, and the merger merged its merge request on
its next pass.

## A step that leaves the route

A new route can leave a step out. An open step the old route had and the new one does not, and
that no other route names, gets `route: dropped`, and loses `route: waiting` if it had it. This
holds whether the step waited, was free or was in work: while `route: dropped` is on, no crew is
given the step, and its merge request is not merged. A closed step that is left out gets
nothing. You then do one of these:
close the issue, put it back into a route, or take the label off by hand, which makes it an
ordinary issue.

In the run, a release checklist #12 had the route `#13 --> #14 --> #15`. A new route without the
second read #14 was answered "left out #14", and #14 got `route: dropped`.

![Step #14 with the labels crew: needs human and route: dropped](dropped-step.png)
<!-- picture: routes dropped-step, gitlab, trial 20261128-e2eeg1, bundle 57ecf0b90611 -->

The step the new route left out. It is one of your own steps, so it also carries
`crew: needs human`.

## A route that is refused

A route is refused as a whole, and its answer says why. Two kinds of reasons:

- **From the text:** a line the reader does not know, no diagram or more than one, a box without
  `#` and a number, two boxes for one issue, or arrows that come back to an earlier step.
- **From the code host:** a box names an issue that does not exist or a merge request, the
  route names only the parent, an arrow goes from the parent to another box, the three route
  labels are missing in the repository, or the arrows would close a cycle with another route
  in force (an accepted route that is the newest on its parent), or the repository is not set
  up for routes (for example, crews arm automatic merging themselves). For a reason that can
  change, such as missing labels, the answer says to post the route again once it is fixed.

Never edit a route comment. An edited route is not followed, and the task stands still as with a
refused one; a change is always a new comment.

A refused route puts nothing new in place: the route before it stays in force, and the refusal
is a row in "Needs you". While the newest route on a task is refused, no lock is taken off in
that task, so its waiting steps stand still until you post a route that is accepted. You fix it
with a new comment that holds the whole route; deleting the bad one does not help.

![Parent #16 with the answer "Route refused: #13 and #15 would wait for each other: #13 → #15 → #13 (the route of #12)"](refused-cycle.png)
<!-- picture: routes refused-cycle, gitlab, trial 20261128-e2eeg1, bundle 57ecf0b90611 -->

A second task's route `#15 --> #13` would make #13 and #15 wait for each other, with the route
of #12. The answer names the cycle and the route it closes with.

## The end of the task

The parent may be the last box of its own route, with no arrow out of it. It then waits like a
step, and is freed when the steps before it are closed. In the run #2 lost `route: waiting` about
two minutes after #8 was closed. A freed parent is work like any step: the triager gave #2 a
tier, and a crew could have taken it. Masha closed #2 herself, which ended the task.

![Parent #2 with route: parent only, after its last step closed](parent-freed.png)
<!-- picture: routes parent-freed, gitlab, trial 20261128-e2eeg1, bundle 57ecf0b90611 -->

The parent, freed.

Where your code host has its own "blocked by" links (GitHub, and GitLab's paid plans), Issue
Radar keeps them equal to the arrows, so each step shows which steps it is blocked by. They show
the order; the labels keep it. GitLab Community Edition and GitLab's free plan have no such links,
so there the labels and the answers are the whole record.

## What you have now

- A route comment: its first line `<!-- factory-route -->`, one `mermaid` block, a box per issue
  with its number, and `-->` for "comes after".
- Which steps wait: those with an earlier open step, marked `route: waiting`, never given to a
  crew and never merged while the label is on.
- Your own steps: issues with `crew: needs human`, in "Needs you", closed by you or by the chat
  from their row.
- A change: file the new steps, lock the step that must wait, post the new route; work in flight
  is paused, never thrown away.
- A step left out gets `route: dropped`; a refused route keeps the route before it, holds the
  task's locks until a new route is accepted, and its answer says why.

```mermaid
flowchart LR
  R["Route comment"] --> A["Issue Radar's answer"]
  A --> W["route: waiting on steps with an open earlier step"]
  W -->|"earlier steps closed"| F["Step free: a crew, or you, takes it"]
  F --> M["Merged or closed"] --> W
```
