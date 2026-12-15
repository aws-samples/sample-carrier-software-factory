# Steps of a large task start in the order the person set, and wait when the plan changes

- Status: accepted. The owner approved it with !366, merged 2026-11-25, after four independent
  reviews of version 1; the feature is built on `feature/workflow-routes` (#343, !561), as of
  2026-11-29.
- `## Summary` and `## Motivation` are the view of the person who decides; a reader with no
  code open can stop after `## Design`. The rest is for the builder too.
- Code read on `origin/beta/v0.2` at `eefac3f1` (2026-11-25). The file and line facts are in the
  section "Code references"; the text points at them as (ref 3). Statements about today's code
  were checked against the code, the forges' documentation, or a live repository, as each
  reference says. Two things needed a small write to a repository to check; the owner allowed it
  on 2026-11-25 and the results are in ref 24.

## Summary

The *factory* is the set of agents and programs that work on a person's repository. Its agents,
the *crews*, each take one issue, write the change and open a merge request on the code host,
the *forge* (GitLab or GitHub). The person follows the factory in its dashboard, *Issue Radar*:
an app that watches the forge, wakes the crews and lists what waits for the person.

A person who gives the factory a task too large for one change gets it split into steps. Today
the crews may start every step at once, also a step that needs the code of an earlier one, so
somebody has to hold steps back and release them by hand. When this is built:

1. The person asks for a large task. In a chat opened from Issue Radar on the task's issue, the
   *parent issue*, they agree its steps and their order once.
2. The chat files one issue per step and posts the order on the parent as a diagram, the
   *route*.
3. The factory keeps the order. A step that has to wait carries a *lock label*,
   `route: waiting`: no crew takes it and nothing is merged for it. A step starts when the steps
   before it are finished, and steps that do not depend on each other run together.
4. When the plan changes, a new diagram replaces the old one, and work that now has to wait is
   not merged.
5. The person ends up with the task built in the order they set, without releasing a step by
   hand, and with every step that needs them shown in one list when it becomes theirs.

### Story

Masha's factory works on her repository. She wants CSV export. It is six steps: four changes for
agents and two things only she can do.

1. Masha files a task, "CSV export", in her tracker. In the factory's dashboard she opens the
   chat on that task (a chat about one issue that acts on the forge under her login), talks it
   through, and says "go". The chat files the six steps and posts the diagram on the task, under
   Masha's login.
2. Masha sees on the code host the task, six steps under it, and the diagram that shows which
   step comes after which. This is the first diagram:

```mermaid
flowchart LR
  f["#301 export format"] --> ok["#302 Masha reads the format"]:::human
  ok --> w["#303 writer"] & b["#304 download button"]
  cr["#305 Masha: bucket and credentials"]:::human
  w & b & cr --> t["#306 end-to-end test"]
  classDef human fill:#ffe9a8,stroke:#b58900
```

3. An agent starts the first step. Masha's step "bucket and credentials" waits for nothing, so
   it is in her "Needs you" list from the start (Issue Radar's list of everything that waits for
   her, with a bell for some rows); she does it and closes it. The steps that have to wait carry
   the lock label `route: waiting`.
4. The first step is merged. Masha hears the bell and sees her step "read the format" in "Needs
   you". From that row she opens a chat, asks what the format decides, reads it, and has the
   chat close the step.
5. Two agents start the writer and the button at the same time. When both are merged, an agent
   starts the test and opens its merge request.
6. Masha tries the export by hand and finds three bugs. On the task's page she opens the chat
   and says: "put these before the end-to-end test". The chat files three new steps and posts a
   new diagram.
7. Under the new diagram Masha sees the factory's answer: "added #307, #308, #309; #306 now
   waits for them". The test's merge request, already open, stays unmerged until they are done.
8. Where her code host has "blocked by" links (its own mark that one issue waits for another),
   Masha opens a step and sees there which steps it is blocked by.

What Masha does not do: draw the diagram, release steps by hand, remember the order, watch the
clock, stop an agent, change a setting.

### Decided

What the owner has decided so far. The factory's *merger* is its program that merges a merge
request when its rules hold. A *design* is the written plan of a large task; it is *handed over*
when a click turns its parts into step issues.

| What | By whom, when |
|---|---|
| The order is a diagram in a comment on the task. The newest one posted under the login of a person named for the repository counts. An edited comment does not count: a change is a new comment | the owner, 2026-11-21 |
| This sets the order of work only. What an agent's step is and which agent does it stay as today. A step for a person is new | the owner, 2026-11-23 |
| A step is done when its issue is closed. The merge closes an agent's step; a person closes their own | the owner, 2026-11-25 |
| A step that waits carries the label `route: waiting` from its birth. An agent is refused when it tries to take it, and a merge request for it is not merged | the owner, 2026-11-25 |
| When the plan changes, an agent already at work is not stopped; its merge request waits | the owner, 2026-11-25 |
| A step that a new diagram leaves out is held with the label `route: dropped` until the person closes it, puts it back, or frees it | the owner, 2026-11-25 |
| The agents are told not to remove these labels and not to close a step, and no code checks it. Accepted cost: an agent that breaks the rule can get a waiting step merged, or start the steps after a step it closed | the owner, 2026-11-25 |
| It works only where the factory's own merger merges and the agents may not switch on the code host's auto-merge. Elsewhere the factory refuses the diagram and says why | the owner, 2026-11-25 |
| A design that is handed over says for every part what it comes after, or that it waits for nothing. There is no default order | the owner, 2026-11-25 |
| The person works from the factory's dashboard: the "Needs you" list and a chat opened from it. Any other chat that has the person's login to the code host can do the same; the dashboard only saves carrying the task there | the owner, 2026-11-25 |
| An error never unlocks a step. What the factory cannot repair by itself becomes a row in "Needs you". The exceptions are listed under "Known gaps" | the owner, 2026-11-25 |
| Where the code host has "blocked by" links, the order shows there too, in the first version | the owner, 2026-11-23 |
| The labels are `route: parent`, `route: waiting`, `route: dropped` (D14) | the owner, 2026-11-27 |
| The task itself may be one of the issues in its own diagram, as the last one: nothing comes after it | the owner, 2026-11-27 |
| Any issue of the repository may be in a diagram: one made before it, an issue of another task's diagram, another task itself. An issue may be in several diagrams | the owner, 2026-11-27 |
| The diagrams that count, taken together, never make issues wait for each other in a circle. The factory checks this every minute, not only when a diagram is posted | the owner, 2026-11-27 |

## Motivation

**Why now.** On 2026-11-20 and 21 the milestone ran on an agent chat that released steps by hand
once an hour; the order lived in that chat's memory and in a file on one laptop.

### What is there today

- **Every step can be taken at once.** A design is handed over as a list of step issues with no
  order (ref 9). A design of 17 steps becomes 17 issues that crews may all start.
- **Issue Radar has code for "this issue waits for that one" that hardly anything fills.** It
  keeps such links as a graph, draws them, and wakes a crew when the issues that one of its own
  issues waits for are closed (refs 1 to 3, 5). The links come from the forges' "blocked by"
  feature, which nobody here sets, and on GitHub from guesses out of cross-references (ref 1).
  Nothing stops a crew from taking an issue that waits (ref 6).
- **The order is kept by a chat.** On 2026-11-20 and 21 a conductor chat (an agent chat that
  steered the crews) held steps back and released each one by hand: "released #214: it waited
  only for #213". It looked once an hour. The order lived in the chat's memory and in a file on
  one laptop.
- **The one existing order of work is code.** Issue Radar's "Design in chat" (write a design
  with the person, hand it over, file the steps) is 2,261 lines of one module (ref 9). Changing
  the process means changing code and shipping a release.
- **Where a design stands is known to one gateway only** (ref 10). A *gateway* is one running
  copy of Kiro Crew, the agent app Issue Radar runs in.

### What goes wrong for the person

- They cannot say "do this first, then these two together, then call me".
- A step that starts early is built on code that is not there, fails review, and costs a round.
- A long piece of agent work can sit inside a conversation: on #98 the person answered a few
  questions, asked for a review of the spec, and the chat went away for an hour.
- To try another order of work somebody has to program it.

## Goals

1. The order of a large task's steps is written once, in one place, and the factory keeps it.
2. Independent steps run in parallel.
3. A step can be a person's, and the steps after it wait for the person.
4. The person can do all of it from the factory's dashboard, in one list and one chat.
5. The route and everything decided about it are on the forge, so several gateways agree.
6. A new order of work is a new route, not new code.
7. The route language can also describe a process like AI-DLC's (AI-Driven Development Life
   Cycle, a published set of staged workflows for agents; section 6).

## Non-goals

- The content of a step: kinds of steps, which crews do them, with what prompts. A design of
  its own. Here a step is any issue.
- Tiers. A tier says how risky a change is and what a merge needs. A route says in what order
  work is done. This design changes no tier rule.
- Ready-made routes to pick from, and an editor for them.
- Conditions and arrows back acted on by the factory. Conditions are read and shown; an arrow
  back is refused.
- Reading the forge's own "blocked by" as a lock (#482). A route may wait for another route's
  parent, which is how one route waits for another whole route.
- Repositories where something other than the factory's merger merges (section 3, "Where routes
  work").
- Taking apart the existing "Design in chat" code. Its hand-over starts writing a route (build
  step 8, the eighth merge request under `## Steps`); nothing else changes there.
- Enforcement by the forge's own "blocked by" links. They show the order; they do not keep it.

## Terms

| Term | What it is |
|---|---|
| **Forge** | The code host: GitLab or GitHub |
| **Gateway** | One running copy of Kiro Crew. A *factory gateway* runs the crews and the merger |
| **Issue Radar** | The app in a factory gateway that watches the forge, wakes the crews and shows the dashboard. In full, Issue Radar EE |
| **Walk** | One pass of Issue Radar over the forge, with no model. Every 60 seconds by default (ref 15) |
| **Crew** | An agent that takes an issue, writes the change and opens a merge request, under its own account on the forge |
| **Scope** | The rule that says which issues a crew takes, written over labels |
| **Merger** | The model-free program that merges a merge request when its rules hold. *The factory's merger* runs once the factory is installed in the repository; before that Issue Radar's *built-in merger* runs (ref 20) |
| **`automation`** | Issue Radar's own account on the forge, for what no crew and no person does |
| **`humans`** | The people named for the repository in `factory.yml`. The merger counts approvals only from them |
| **Triager** | The agent that reads a new issue and sets its first tier label, under a forge account of its own, never a crew's. Named by `triager` in `factory.yml` (`factory/schema.md`, "triager") |
| **Tester agent** | The agent that plays the person in a live run of the trial on the stand, from the brief `tester.md`; `check.sh` decides the run (`apps/issue-radar-ee/testenv/trial/README.md`) |
| **Hand-over** | The person's click "Hand over to the factory" that turns a design's parts into step issues (ref 9) |
| **Go-live** | The part of setting a factory up where its labels are created (ref 22) |
| **Parent issue** | The issue for the large task as a whole. It carries the label `route: parent` |
| **Step** | One issue that is part of the large task: one merge request for a crew, or one action for a person |
| **Build step** | One of the nine merge requests that build this design (`## Steps`) |
| **Route** | A comment on the parent issue that lists the steps and says which comes after which |
| **Route in force** | The newest route on a parent that Issue Radar accepted |
| **Earlier steps** of a step | The steps an arrow leads from, into this step |
| **Done** (of a step) | Its issue is closed |
| **Free** (of a step) | Open, and all its earlier steps are done |
| **Lock labels** | `route: waiting`: the step has to wait. `route: dropped`: a new route left the step out. An issue with either is not given to a crew and its merge request is not merged |
| **Needs-human label** | `crew: needs human` by default. A crew puts it on an issue when a person must act (ref 7) |
| **Needs you** | The list in Issue Radar of everything that waits for the person. Its bell rings for some rows (ref 8) |
| **The chat** | A chat about one issue, opened from Issue Radar. It acts on the forge as the person (ref 26) |
| **Dependency graph** | What Issue Radar keeps per repository: "issue A waits for issue B", cached for 10 minutes (refs 1, 2) |

## Design

One example runs through this section, the one of the story: the parent issue #300, "CSV
export", and six steps.

- #301 the export format (a short document a crew writes)
- #302 Masha reads the format and closes the step
- #303 the writer, #304 the download button: both need the format, not each other
- #305 Masha creates a storage bucket and its credentials
- #306 the end-to-end test: needs #303, #304 and #305

### 1. The picture

Before: six issues, all open to crews at once. After: the same six issues, one comment with the
diagram of the story, and a lock label on each step that waits. On day one two things are free:
#301 for a crew and #305 for Masha. #302, #303, #304 and #306 carry `route: waiting`.

### 2. The route comment

A route is one comment on the parent issue, and the parent carries the label `route: parent`.
The comment's first line is exactly `<!-- factory-route -->`. It holds exactly one fenced
`mermaid` block. Text before and after the block is for people and is ignored.

**Why a diagram and not a list.** GitLab and GitHub both draw Mermaid inside a comment, and it is
the only graph format both draw (ref 23). On a forge that does not draw it, the comment shows as
text and is read the same.

**What is read from it.**

- Every node's label starts with `#<number>`: that issue of the same repository is a step. The
  rest of the label is for people.
- `A --> B` means B comes after A. `A --> B --> C`, `A & B --> C` and `A --> B & C` are read as
  all the pairs they stand for. Text on an arrow, `-->|text|`, is kept and shown.
- A line `%% <node>: key=value, key=value` gives a step a setting. Settings are kept; the first
  version acts on none.

**What is accepted, and nothing more:** the keyword `flowchart` with a direction; nodes
`id["text"]`, `id("text")`, `id{{"text"}}`; arrows `-->`, with or without `|text|`; `&`;
`subgraph … end`, read as plain grouping; `classDef`, `class`, `:::name`; `%%` lines. This is
the old, stable part of Mermaid. The newer node form `id@{ … }` is left out: its keys are a
closed list and GitHub does not say which Mermaid version it runs (ref 23).

**A route is refused as a whole** when any of these holds. The reader (build step 1) finds the
first group from the text alone; Issue Radar (build step 2) finds the second from the forge.

- From the text: a line outside the accepted syntax; no diagram or more than one; a node
  without `#<number>`; two nodes for one issue; an arrow that ends on a subgraph; a cycle,
  also an arrow from a step to itself; more than 200 nodes or 1,000 arrows; a line longer than
  500 characters.
- From the forge: a node names an issue that does not exist or a merge request; the route
  names only the parent, or an arrow goes out of the parent; the three route labels do not
  exist in the repository; the repository is not one where routes work (section 3); its arrows
  would close a cycle with the routes in force (section 3, "The union of the routes").

**Which issues a route may name** (#482). Any issue of the repository: one made before the
route, a step of another route in force, another route's parent. An issue may be in several
routes. The parent may be a node of its own route, once and with no arrow out of it: it is then
the last thing done, and a crew takes it when it is freed. When it is closed it leaves the
forge's list of parents; Issue Radar reads it once more, so its route gets "every step is done"
like any other. A route that waits for a whole other
route names that route's parent. A merge request is never a node.

**Who is believed.** Only a comment whose author is in `humans` is a route at all. A comment
with the first line of a route by anybody else, a crew included, is ignored: it gets no answer
and changes nothing, so nobody outside `humans` can move a step or hold a task up. The newest
route by a person in `humans` is the one Issue Radar judges, and it must never have been edited.
A change is a new comment.

"Never edited" is read differently on the two forges, because a reaction counts as a change on
one of them (checked live on 2026-11-25, ref 24):

- GitHub: the comment's `updated_at` equals its `created_at`. A reaction does not change
  `updated_at`; an edit does.
- GitLab: the note's `lastEditedBy`, read through GraphQL, is empty. A reaction changes the
  note's `updated_at`, so the rule the triage texts use (ref 11) would call a route with a
  thumbs-up edited; the REST answer has no field for an edit.

**Issue Radar's answer is the record.** Under each route it has judged, Issue Radar posts one
comment as `automation`, whose first line is hidden:
`<!-- factory-route-reply route=<id of the route comment> result=accepted -->` or
`result=refused`. The visible text says what was accepted and what changed, or the line and the
reason of a refusal. This comment is what makes a route accepted or refused, on the forge, for
every gateway and after every restart:

- a route comment with an `accepted` answer is accepted; the newest such is the *route in
  force*;
- with a `refused` answer it is refused, and is not judged again;
- with no answer it has not been judged yet.

Only an answer whose author is the `automation` account counts; the same hidden line in
anybody else's comment is ignored. Issue Radar posts once, in this order:

1. It looks for an answer by `automation` that names the route.
2. When there is one, it posts nothing.
3. When there is none, it posts its answer.
4. Its own comment changes the parent, so the parent is read once more.
5. It finds the answer and does nothing.

(Two gateways that judge in the same minute may both post; the answers say the same.)

**While the newest route by a person in `humans` is refused or edited, or the newest answer
names a route comment that is gone, no lock is taken off in that task.** The route in force
before it still says which steps wait, and locks are still put on. The person fixes it with a
new comment; deleting the bad one does not help. A refusal for something on the forge that can
change (a step still in another route, missing labels, the merger) is not judged again by
itself: the answer says "post it again when this is fixed".

### 3. How the factory keeps the order

**Where routes work.** A route is accepted only for a repository where (a) the merger step is
the factory's merger, (b) the merger file on the default branch is a version that knows the
lock (build step 5 puts a line in it that says so), and (c) no crew of the repository has
auto-merge switched on. The reason is that the lock is kept at the merge, and only the factory's
merger is taught to keep it. The other ways a merge request gets merged do not know the lock:
Issue Radar's built-in merger, which runs before the factory is installed and does not know
which issue a merge request closes (ref 20); its old sweep for GitLab repositories without a
merger step (ref 20); and the forge's own auto-merge, which a crew arms when its `auto_merge`
setting is on (ref 27). Anywhere else Issue Radar refuses the route and says which condition
fails. The three conditions are looked at again on every walk for a repository with a route in
force; when one stops holding, nothing is unlocked and the person gets a row (section 10).

**Finding the route.** On every walk Issue Radar does this, in this order:

1. It asks the forge for the open issues that carry `route: parent`.
2. It reads the comments of each.
3. It judges the newest route by a person in `humans` on each parent and posts its answer
   (section 2). The routes to judge are taken in the order their comments were made.
4. It takes the union of the routes in force and refuses a route that would close a cycle
   (below).
5. It reads the states of the steps of every route in force from the forge.
6. It puts locks on and takes them off by the rules below.

Step 1 is a question by label, so a parent is found however old it is; the walk's usual list
holds only the 100 issues changed last (ref 16). Step 2 reads the comments every time, not only
when the issue changed, so an edited or deleted route is noticed on the next walk and nothing
has to be remembered between walks or across a restart, but one thing: which routes were in
force on the last walk, for the order of the cycle check below. A repository has few parents, so this
is a few reads a minute. The walk does not read comments today except for mentions, behind a
setting (ref 16), so this read is new. The routes are judged before the locks are set.

**The union of the routes** (#482). The graph is the union of the arrows of all routes in
force. A step waits while any arrow into it comes from an open issue, and `route: waiting` goes
only when no route holds the step any more. A cycle can come from a new route and also from a
route that comes back without a new comment, so on every walk Issue Radar checks the union
whole, in this order:

1. It reads which routes were in force on the last walk. They are kept with the route arrows in
   `route-deps.json` (`store.read_routes_in_force`), which every walk writes. With no last walk
   (a new gateway, the file gone), every route counts as coming in now.
2. It takes those routes first, by the time of their accepted answer, and adds their arrows to
   the graph. None of them is refused here.
3. It takes the routes coming in now, by the creation time of their comment, so every gateway
   gets the same order. A route comes in now when it is new, and also when it comes back
   without a new comment: its parent was reopened, the newer route on the same parent was
   edited or deleted, `route: parent` was put back, or the repository qualifies again.
4. For each of them in turn: when its arrows close no cycle with the graph, they join it.
5. When they would close one, the route does not come into force. It gets a `refused` answer
   that names the issues on the cycle and the routes their arrows come from, for example
   "#380 and #470 would wait for each other: #380 → #470 → #380 (the route of #470)". The
   routes already in the graph keep their locks.
6. The route before it on the same parent, if there is one, now comes in, and is taken next by
   steps 4 and 5.

A new route is judged against the graph already when it is posted (section 2), so a cycle it
would close is refused in its first answer; the steps above catch the routes that come back.

**The states of the steps are read from the forge on every walk,** for the steps of every route
in force: open or closed, and the labels. They are not taken from the dependency graph, which is
cached for 10 minutes and holds open issues only (ref 2). Two gateways that read the forge in
the same minute see the same thing.

**The lock.** A step that waits carries `route: waiting`. It is there from the step's birth:
whoever files a step with earlier steps files it with the label. From then on Issue Radar keeps
the label equal to the route in force:

- *On.* A step with an earlier step that is open gets the label at once.
- *Off.* A step loses the label when Issue Radar has seen it carry the label, with all its
  earlier steps closed in every route that holds it, under the same routes in force, on every
  walk for at least 60 seconds
  and on at least two walks. The count starts when Issue Radar first sees the label on a free
  step, and starts again when the route in force changes. This wait is what makes a change of
  route safe: the chat puts new locks on a few seconds before it posts the new route, and for
  those seconds the old route still says "free" (section 9).
- A step that no arrow points to never gets the label.

Two facts the build has to respect (ref 22). Issue Radar writes labels today as the person, as
a crew or as the triager, never as `automation`; writing the route labels as `automation` is a
new path, and the account's rights allow it (ref 13). And Issue Radar applies only labels that
exist: the factory's labels are created at go-live. The three route labels join that list, and
a factory that is already live gets them with its next upgrade. A route in a repository without
them is refused (section 2).

**What "done" means.** A step is done when its issue is closed. For a crew's step the merge
closes it: into the default branch the forge closes the issue named by `Fixes #N`; into a
feature branch the forges do not, and the factory's merger closes it right after the merge
(refs 20, 23). A person closes their own step. Checked on this repository on 2026-11-25: two
issues whose merge requests went into `beta/v0.2` are closed, by the merger's account (ref 24).

**The lock keeps a crew from taking the step, in three places.**

- *Issue Radar does not offer it.* On a walk Issue Radar wakes crews for free issues; an issue
  with `crew: in progress` or the needs-human label is skipped (ref 17). The three route labels
  join that list: a locked step and a parent are not offered. A parent that is a node of its
  own route is work of its own: once it does not wait, its `route: parent` does not keep it
  from a crew (#482).
- *The crew does not pick it.* A crew chooses its next issue itself, from the list of open
  issues, by its scope and by dropping "anything already carrying a `crew:` label" (ref 25).
  The brief gets a line: drop anything carrying a `route:` label.
- *Issue Radar refuses the claim.* A crew takes an issue in this order (ref 25):
  1. It posts its claim comment on the forge.
  2. It records `phase: claimed` in Issue Radar. The record is where the scope is checked
     today, with the issue read from the forge at that moment (ref 18). A second check sits
     there: the issue carries a `route:` label. The answer is 409 `not_free`.
  3. It adds `crew: in progress`.

  On 409 `not_free` the brief tells the crew what it already does for 409 `draining`:
  1. Delete the claim comment.
  2. Record `yielded`.
  3. Pick another issue.

The refusal is given only to a record that opens work on an issue: `phase: claimed`, or any
numbered record from a crew that holds no work on that issue. Records of progress are never
refused, so a crew that is already working when a lock arrives is not stopped (section 9). Two
weaknesses of today's check are closed for this one: it runs for a crew with no scope, and when
the issue cannot be read it refuses, if the issue is a step of a route in force or the gateway
last saw a `route:` label on it (ref 18).

**Freeing a step.** When Issue Radar takes `route: waiting` off, it wakes the crews whose scope
allows the issue, with a reason of its own, `step-freed`. The existing reasons would miss it: a
crew with a scope is not shown again an issue it has seen, and a crew with no scope is only
shown issues newer than the last one it saw (ref 17).

**The lock keeps the merge request from merging.** The factory's merger does not merge a merge
request that closes an issue carrying `route: waiting` or `route: dropped`. On each merge
request it does this, in this order:

1. It finds the issues the merge request closes, as it already does.
2. It asks the forge whether each is open; the same read returns the labels (ref 19).
3. When one of them carries a lock label, it does not merge, and posts one comment per head
   commit, in the form it uses for `hold`: "not merged: step #N waits by its route".

Its list of holding labels is checked on the merge request only (ref 14); this rule is checked
on the issues. It reads the forge at the moment of the merge, so a lock that is on is never
missed.

A merge request that closes no issue is not a way round: the merger gives it the highest tier,
which needs a person's approval (ref 19).

**Crews are told four things** in the brief: drop an issue that carries a `route:` label; never
remove such a label; never close a step yourself, also where the brief today says to close an
issue after a "don't do it" decision (ref 25): say so and set the needs-human label; and if a
`route:` label appears on a step you already work, finish and open the merge request, it will
wait.

**Unknown is not free.** A lock goes only when Issue Radar has read every earlier step as
closed, twice. A forge that does not answer changes nothing.

**When the last step is done** Issue Radar posts once for a route, in this order:

1. It looks on the parent for a comment whose hidden first line is
   `<!-- factory-route-done route=<id> -->`.
2. When there is none, it posts one comment on the parent as `automation`, "every step of the
   route is done", with that hidden first line.
3. The person gets a row in "Needs you".

It sets no label. The parent is closed by the person, or by the merge that brings the feature
branch into the default branch.

**The graph.** The route's arrows also go into Issue Radar's dependency graph, as a third
source, `route`, so that the Graph view and an issue's page draw them. Today the store turns a
source it does not know into `inferred`, and the screen hides an inferred edge that a longer
path implies (ref 21). So the store keeps `route` and lets it win for the same pair of issues;
the screen never hides a route edge and draws it as a full line. The graph is for drawing: no
lock is decided from it.

**The mirror on the forge.** Where the forge has "blocked by" links, Issue Radar keeps them
equal to the route in force, one way: for every arrow `A --> B` it makes sure B carries "blocked
by A", and it removes a "blocked by" link between two issues of the route that the route does
not have, also the links of a step that left the route. Both forges have the calls (ref 23):
GitHub adds and removes a blocker by the issue's id, with the right to write issues; GitLab
creates and deletes an issue link of type `is_blocked_by`, open to any member, on its paid plans
only.

- The mirror is never read back as truth. A link removed by hand comes back on the next walk.
- A link that touches an issue outside the route is never added or removed.
- When the forge refuses the write, the mirror turns itself off for that repository and says so
  once on the Setup page. The order is kept all the same.

Neither forge stops anyone from closing or working on a blocked issue: GitLab asks for a
confirmation, GitHub shows a mark (ref 23).

**The whole exchange, in the example.** Masha's chat, Issue Radar, a crew and the factory's
merger each act on the forge under their own account; nothing passes between them except
through the forge and Issue Radar's claim record.

1. Masha's chat posts the route on #300, as Masha (section 5).
2. On its next walk Issue Radar reads the comments of #300, judges the route and posts its
   answer `accepted` as `automation`.
3. Issue Radar makes the labels equal to the route: #302, #303, #304 and #306 keep
   `route: waiting`.
4. A crew that tries to claim #303 anyway posts its claim comment and records `phase: claimed`.
5. Issue Radar answers 409 `not_free`.
6. The crew deletes its claim comment and records `yielded`.
7. A merge request that closes #306 (a crew that went round the claim record, "Known gaps") is
   not merged: the merger reads the lock on #306 and comments "not merged: step #306 waits by
   its route".
8. #301 merges and is closed.
9. About a minute later Issue Radar takes the lock off #302; it is Masha's step, so she gets a
   row and the bell.
10. She has the chat close #302.
11. A minute after that the locks go from #303 and #304, crews are woken with `step-freed`, and
    two of them claim the steps.
12. #306 keeps its lock until #303, #304 and #305 are all closed.

```mermaid
sequenceDiagram
  participant Ch as Masha's chat<br/>as Masha
  participant F as Forge
  participant IR as Issue Radar<br/>as automation
  participant C as Crew
  participant M as Factory's merger
  Ch->>F: post the route on #35;300
  IR->>F: walk: read the comments of #35;300
  IR->>F: answer under the route: accepted
  IR->>F: keep route: waiting on #35;302, #35;303, #35;304, #35;306
  C->>F: claim comment on #35;303
  C->>IR: record phase claimed for #35;303
  IR-->>C: 409 not_free
  C->>F: delete the claim comment
  C->>IR: record yielded
  M->>F: read the issues the merge request closes
  F-->>M: #35;306 carries route: waiting
  M->>F: comment: not merged, step #35;306 waits by its route
  Note over F: #35;301 is merged and closed
  IR->>F: after 60 seconds and two walks: take route: waiting off #35;302
  Ch->>F: close #35;302, for Masha
  IR->>F: take route: waiting off #35;303 and #35;304
  IR->>C: wake with step-freed
  C->>IR: record phase claimed for #35;303
  IR-->>C: accepted
```

### 4. Where a person joins

A route has one kind of node, an issue. Who does it is decided by the issue, not by the route:

- **A step for a crew**: an issue with the labels a crew's scope asks for.
- **A step for a person**: an issue that carries the needs-human label from the start and says
  what to do. The person closes it when it is done. The diagram may mark it with a class for
  colour; nothing reads the class.

Every way the person takes part, and what carries it:

| The person… | How | New here? |
|---|---|---|
| agrees the task and its order | in the chat, before the steps are filed (section 5) | yes |
| answers a question from a crew | the crew comments and sets the needs-human label; the person answers and takes the label off (ref 7) | no |
| does something by hand | a step for a person | yes |
| reads a result before work goes on | a step for a person placed after the step that produced it | yes |
| approves a merge | the merger's rules for the tier | no |
| decides about a block | `/factory override`, or a fix | no |
| changes the order | a new route comment (section 9) | yes |
| decides about a step that fell out of the route | closes it, puts it back, or takes `route: dropped` off | yes |
| lets the chat act for them | says so in the chat, for that one step; the chat writes on the issue what it did | yes |

A question can come out of **any** crew step at any time. It is not a node of the route: the
step waits with the needs-human label and goes on after the answer.

**Long work is its own step, never part of a conversation.** "Review the design and fix what
you find" is a crew step between "write the design" and "the person reads it". The person is not
held while it runs.

**The person is told once, at the right moment.** A step for a person gets its row in "Needs
you", and the bell, when it is *free*: at once if it waits for nothing (#305), otherwise when
its lock goes (#302). Today the bell rings for Approve and Fix rows only (ref 8).

### 5. The chat in the dashboard

**The person's two ways to act on something that is theirs.**

- *The quick way, the one this design builds.* They go nowhere else and copy nothing:
  1. The person opens Issue Radar.
  2. They find the row in "Needs you".
  3. They open a chat from that row.
  4. They settle the matter in that chat.
- *Any other Kiro Crew chat, on any gateway.* The person opens any chat where their login to the
  forge works and says "let's look at this issue together". It works the same way, because the
  factory does not trust a chat: it trusts the person's login on the forge and checks what was
  written (section 10). The skill for routes is shipped with the factory's other skills, so such
  a chat can load it. The only difference is that the person carries the issue there by hand.

**Where the chat opens.** A button on every issue's page in Issue Radar and on every row of
"Needs you" opens a chat about that issue on the factory gateway. The chat starts with the
issue and, when the issue is a parent or a step, its route and the state of each step. A chat on
the factory gateway that is not a crew's acts on the forge as the person since #379 (ref 26).
Issue Radar already opens a chat for one issue in two cases, "Design in chat" and "Investigate";
this is a third, with no limit on what it may write to issues.

**Starting a large task.** There is no screen for "a new large task". The person files an
issue for the task, or picks one that exists, and opens the chat on it. That issue becomes the
parent.

**What the chat does for a route.**

- *Writes it,* in this order (the diagram below shows who writes what on the forge):
  1. When the person and the chat have agreed the task, the chat shows the final list: each
     step with its text, and the diagram.
  2. The person says "go".
  3. Acting as the person, the chat puts `route: parent` on the parent.
  4. It files the steps, each with `route: waiting` when it has an earlier step, and with the
     needs-human label when it is the person's.
  5. It posts the route comment.
  6. On its next walk Issue Radar reads the route, judges it and posts its answer as
     `automation`; from then on the labels follow the route (sections 2 and 3).
- *Changes it,* in the order of section 9.
- *Answers a crew* on a step and takes the needs-human label off, which is what wakes the crew
  (ref 7).
- *Closes the person's own step* when the person says it is done.
- *Looks before it files.* A chat that is opened on a parent first reads what is already there,
  so a filing that stopped halfway is finished, not repeated.

The chat's route write, in the example:

```mermaid
sequenceDiagram
  actor P as Masha
  participant Ch as The chat, as Masha
  participant F as Forge
  participant IR as Issue Radar<br/>as automation
  Ch->>P: the final list of steps and the diagram
  P->>Ch: go
  Ch->>F: put route: parent on #35;300
  Ch->>F: file #35;301 to #35;306, route: waiting on #35;302, #35;303, #35;304, #35;306
  Ch->>F: needs-human label on #35;302 and #35;305
  Ch->>F: post the route comment on #35;300
  IR->>F: next walk: read and judge the route
  IR->>F: answer under the route: accepted
  IR->>F: from then on: keep the labels equal to the route
```

**Nothing wakes the chat.** The person learns that something is theirs from "Needs you" and the
bell, and opens the chat when they want it.

**The chat is expendable.** Everything it knows is on the forge. A new chat opened from the
same row reads it and carries on. The person can also work with no chat: close a step or answer
on the forge.

**Acting for the person.** When the person says "you close this one", the chat may close that
step or answer that question itself, and writes on the issue what it did and why. It never
approves or merges a merge request.

### 6. Room for more: what the route language can say later

The first version acts on arrows only. The same diagram can carry more:

| Need | In the diagram | First version |
|---|---|---|
| a step only under a condition | text on the arrow | read and shown, not acted on |
| going back to an earlier step | an arrow to an earlier node | a cycle: refused |
| a small route per part of the work | `subgraph` | read as plain steps |
| limits of a step (rounds, time) | `%% node: max_rounds=2` | kept, not acted on |
| a check done by code, no agent | a step issue that a model-free job closes | not built |

Measured against AI-DLC's workflows (`awslabs/aidlc-workflows` at `4f8277d3b`): its stages with
"requires stage" map to steps and arrows, its sets of stages (`bugfix`, `feature`, `enterprise`)
map to different routes, and its units of work with dependencies are a route's parallel steps.
Its agents would map to crews with their own prompts, which is the other design. Not taken from
it: a stop for the person after every stage, one conducting chat that must stay alive, state
kept in files in the repository, and its proof-of-presence hooks.

### 7. What the person sees

- **On the forge:** the parent issue with the diagram, Issue Radar's answer under it, a lock
  label on each step that waits, and, where the forge has them, "blocked by" links.
- **In Issue Radar:** the parent's page and each step's page draw the route with the state of
  each step: waits, free, taken, merge request open, needs the person, dropped, done.
- **In "Needs you",** with the bell: a person's step that is free; a question on a step; a step
  that was dropped; a step whose merge request is held by a lock that arrived after work began;
  a route that was refused; a route that is finished; and the rows of section 10 for things
  that are stuck.
- **In the chat,** when the person opens it: the issue, its route and where each step stands.

The rows are built in each gateway from what it has read (ref 28). Two gateways on one
repository show the same rows for everything that is on the forge. The one row that depends on
a gateway's own records is "taken, no merge request yet": only the gateway whose crew took the
step knows it.

### 8. How it is checked

- The reader: every accepted form and every refusal of section 2's first group, with its
  reason; a text of 65,536 blank lines returns in well under a second.
- Judging a route: by a person, by a crew account, edited, on a parent without the label, in a
  repository with the built-in merger, in one with a crew's auto-merge on, naming a missing
  issue or a merge request, naming only the parent or with an arrow out of it; a step of
  another route and another route's parent accepted; a route that closes a cycle of two routes,
  a reopened parent, a returning route and two routes posted in one walk, each refused with the
  cycle while the running routes keep their locks; the answer is posted once, also
  with two gateways and after a restart; a comment that carries the hidden answer line and is
  not by `automation` is ignored; a route by an account outside `humans` gets no answer.
- The lock: on at once; off only after the wait of section 3, counted from the first walk that
  saw the label; a lock put on a free step just before a new route is posted is still there
  when the route is judged; never off while the newest route is
  refused; states read from the forge, with the dependency cache stale.
- Crews: a locked issue is not offered; a claim on it is 409 `not_free`, also for a crew with no
  scope and when the issue cannot be read; a progress record of a crew already at work is not
  refused; `step-freed` wakes the crews in scope once, also for an issue they had seen.
- The merger: a merge request that closes a locked issue is not merged, into the default branch
  and into a feature branch; it is merged on the first run after the lock goes; one that closes
  a locked and an unlocked issue is not merged; one that closes no issue behaves as today.
- A changed route (section 9): locks put on by the chat survive the walks before the route is
  posted; a dropped step is labelled once and not again after the person frees it; a closed
  step that is left out gets nothing.
- The mirror, on recorded forge answers: added, removed, left alone, put back, switched off.
- The page and "Needs you": UI tests for each state of a step in the example and for each row
  of section 7; the bell fires once per row.
- The chat: the button on an issue's page and on a row opens a chat that holds the issue, its
  route and the steps' states.
- Hand-over: the route it posts is accepted; `after` decides the arrows; a proposal without
  `after` is refused; a repeated hand-over leaves one route.
- Section 10: one test per row of the table, in the build step that owns the row (3 for labels
  and locks, 6 for what the person sees).
- One live run on the stand: the example of sections 1 and 3 and the change of section 9, with
  the tester agent as the person, on GitLab. The owner ruled on 2026-11-28 that the release
  runs on GitLab only; the run on GitHub is a later one, not a condition of this release.

### 9. Changing a route while it runs

New facts change the plan. In the example, #303 and #304 are merged, #305 is done, and a crew
has opened a merge request for #306. Masha tries the export by hand and finds three bugs. She
tells the chat "put these before the end-to-end test". The new route:

```mermaid
flowchart LR
  f["#301 export format"] --> ok["#302 Masha reads the format"]:::human
  ok --> w["#303 writer"] & b["#304 download button"]
  cr["#305 Masha: bucket and credentials"]:::human
  w & b & cr --> t["#306 end-to-end test"]
  b1["#307 bug"] & b2["#308 bug"] & b3["#309 bug"] --> t
  classDef human fill:#ffe9a8,stroke:#b58900
```

**The order of actions, in place of a transaction.** The forge has no transactions. Whoever
changes a route acts in this order:

1. File the new issues (#307, #308, #309).
2. Put `route: waiting` on every step that will now have to wait (#306).
3. Post the new route comment.
4. Issue Radar then judges the route, and from the next walk the labels follow it.

The same change, between the person, the chat acting as the person, and Issue Radar acting as
`automation`:

```mermaid
sequenceDiagram
  actor P as Masha
  participant Ch as The chat, as Masha
  participant F as Forge
  participant IR as Issue Radar<br/>as automation
  P->>Ch: put these three bugs before the end-to-end test
  Ch->>F: file #35;307, #35;308, #35;309
  Ch->>F: put route: waiting on #35;306
  Ch->>F: post the new route comment on #35;300
  IR->>F: next walk: read and judge the new route
  IR->>F: answer: added #35;307, #35;308, #35;309, and #35;306 now waits for them
  IR->>F: from then on: keep the labels equal to the new route
```

Between the lock and the comment, the route in force is still the old one, and it says #306 is
free. That is why Issue Radar takes a lock off only after it has seen the label on a free step
for at least 60 seconds and two walks (section 3): a chat that posts the route within a minute
of the lock is never undone. If the filing stops for longer, the lock goes, and comes back when
the route arrives; this is one of the "Known gaps".

**The answer under the route** says what changed: "added: #307, #308, #309. #306 now waits for
them." The person sees that it was read as meant.

**Work in flight.**

| The step that now has to wait is… | What happens |
|---|---|
| not taken | it gets the lock and is not given out |
| taken, no merge request yet | the crew is not stopped; it finishes and opens its merge request |
| has an open merge request | the merger does not merge it while the lock is on the issue |
| already merged and closed | nothing; the answer says "#N was closed before the route asked it to wait" |

In the second and third case the person gets a row in "Needs you". A changed route can pause
work that is under way; it never throws work away.

**A step that falls out of the route.** When Issue Radar accepts a new route, it does this, in
this order:

1. It compares the new route with the route that was in force.
2. An *open* step that the old one had and the new one does not, and that no other route in
   force names, gets `route: dropped`, and loses `route: waiting` and its mirrored links. A step
   that leaves one of its routes and stays in another gets nothing: it still waits by that one.
3. It posts the answer, which names the step.

The labels are written before the answer is posted, and the answer is what says it was done: it
is never done twice for one route, on any gateway, and a label the person took off does not
come back. While the label is on, the step is not given to a crew and its merge request is not
merged. The person then does one of these:

- closes the issue;
- puts it back into a route (Issue Radar then takes the label off);
- takes the label off by hand, which makes it an ordinary issue.

A closed step that is left out gets nothing.

**A step that is opened again** is not done any more. The steps after it get their locks back
at once, by the table above.

**Testing again is a new issue,** not an arrow back.

**Done steps stay in the diagram.** Issue Radar does not need them; the person keeps the
history.

**One habit that remains.** If the bugs come out of a step of the person's own ("try it by
hand") and the person closes that step before the new route is posted, the next step may lose
its lock and a crew may start it. Its merge request is held as soon as the new route is read,
so nothing wrong is merged, but work may be spent. The chat posts the route before it closes
the step. Before a step that must never start by itself (a release, a migration) the person
puts a step of their own: "I give the go".

### 10. When something goes wrong

**The rule.** An error never takes a lock off. Issue Radar repairs by itself only what has one
possible repair. Everything else becomes a row in "Needs you" that says what is wrong and what
the person can do. Issue Radar takes `route: waiting` off for one reason only: the route in
force is the newest route by a person, and the step has been seen locked and free for the wait
of section 3. The exceptions to "never unlocked" are the first four of "Known gaps".

| What happened | What the factory does | What the person sees |
|---|---|---|
| The route cannot be accepted, for any reason of section 2 | It is refused as a whole. The route in force before it still puts locks on. No lock is taken off in that task until a newer route is accepted | The answer under the route, with the line and the reason; a row |
| The first route of a task is refused | Nothing is in force. The steps filed with locks stay locked | The same |
| A person in `humans` edited their route | It is refused, and nothing is unlocked until a newer route is accepted | The answer: "edited; post it as a new comment"; a row |
| A comment that looks like a route is by an account outside `humans` | It is ignored: no answer, no change | Nothing |
| The merger step, the merger file or a crew's auto-merge changes, so the repository is no longer one where routes work | Nothing is unlocked. Locks are still put on | A row: "the routes of this repository are not kept at the merge", with the condition |
| The repository is not one where routes work | The route is refused | The answer names the condition: the built-in merger, or a crew with auto-merge on |
| The comment of the route in force is deleted | The answer that named it stays. Issue Radar sees its newest answer without its route: nothing is unlocked. Deleting an older route that a newer one replaced changes nothing | A row: "the route of #N is gone; post it again" |
| A route is on an issue without `route: parent` | It is not seen | Nothing; the skill and the hand-over always set the label |
| A route would close a cycle with the routes in force, when it is posted or when it comes back without a new comment | It is refused and does not come into force. The routes already running keep their locks | The answer names the issues on the cycle and the routes they come from; a row |
| The parent is closed, or loses `route: parent`, while steps wait | The route is no longer read. The steps keep their locks | A row for each step: "waits, but no route names it" |
| A step carries `route: waiting` and no route in force names it, for ten walks | The lock stays. Issue Radar does not guess | The same row. The person puts the step into a route, takes the label off, or closes it |
| A closed step is opened again | The steps after it get their locks back (section 9) | The rows for work in flight |
| The forge refuses a label write | Issue Radar tries again on every walk. A lock it could not take off stays on. A lock it could not put on is missing, so the merger does not hold that step | A row, at once: "cannot write the route's labels", with the forge's answer |
| The forge does not answer, or Issue Radar is down | Nothing changes. The merger goes on holding by the labels | Nothing new |
| Issue Radar cannot post its answer | The route counts as not judged and is judged again on the next walk. Until the answer is posted, the only labels written for it are locks put on and the labels of a dropped step; no lock is taken off | The answer arrives late. After ten walks, a row: "cannot post the answer on #N" |
| A merge request closes a locked step and an unlocked one | It is not merged | The merger's comment on the merge request; the row for a held merge request |
| A step is merged but its issue stays open | The route does not move | A row after a day: "nothing moved in the route of #N", with the open steps that are free |
| A step is free for a day and no crew's scope matches it | Nothing | The same row |
| Two gateways serve the repository | Both write the same labels from the same forge state. An answer may appear twice | Possibly a doubled answer |
| The chat stops halfway through filing | Steps exist with locks and no route | Rows "waits, but no route names it" after ten walks. A chat opened again finishes the filing |
| The forge refuses a "blocked by" link | The mirror turns itself off for the repository | One line on the Setup page |

**What code holds, and what is only asked.**

| Held by code | Only asked, in a prompt |
|---|---|
| Whose route counts: a person in `humans`, a comment never edited | The chat files a task only after the person's "go" |
| What a route may say: the accepted syntax and the forge checks, refused as a whole otherwise | The chat puts the locks on before it posts a route |
| Where a route works: the factory's merger, no crew with auto-merge | A crew drops an issue with a `route:` label when it picks work |
| A locked step is not offered, and a claim on it is refused | A crew does not remove a `route:` label |
| A merge request for a locked step is not merged | A crew does not close a step itself |
| The locks are made equal to the route on every walk, whoever wrote the route and however | The chat acts for the person only where the person said so |

The left column is why the right one is acceptable. A chat that does its part badly costs a
refused route, or a step without its lock until the next walk. The lines about crews are the
real openings, accepted by the owner (D12).

### Known gaps, accepted

- **A crew that removes a lock.** Issue Radar puts `route: waiting` back on the next walk. A
  merge request of that step that is already green may be merged in between. A `route: dropped`
  label that a crew removes does not come back.
- **A crew that closes a step** starts the steps after it, two walks later.
- **A lock the forge refused to write** is not on the forge, so the merger does not hold that
  step. The person has a row at once.
- **A change of route that stops halfway.** A lock that the chat put on a free step is taken
  off again after the wait of section 3 when the new route has not arrived by then, and comes
  back when it does.
- **A route posted by hand with no labels.** Its steps are unlocked until the walk after it is
  accepted. They were free before the route too.
- **One walk.** A new route, a freed step and a new lock each take effect within one or two
  walks: 60 seconds each by default, 15 to 300 by the gateway's setting (ref 15).
- **A crew that goes round the claim record** and works straight on the forge is stopped only
  at the merge. The same holds for scope today.
- **A merge request that closes a person's step** closes it. The brief already asks for one
  issue per merge request.
- **A misled chat can write a route as the person.** It cannot merge. The same risk was
  accepted for issues and labels in #139 and #379.
- **Relabelling a step** changes which crew takes it. Order is guarded; assignment is as today.
- **GitLab can be set not to close issues on a merge.** Then a crew's step into the default
  branch is never closed and the route does not move. The factory already depends on that
  setting.
- **GitLab without paid blocking links** has no mirror. Routes work.

## Decisions

**D1. Where does the order of steps live?**
- (a) A comment on the parent issue.
- (b) A line "after #12, #14" in each step issue. Cost: to see or change the order the person
  opens every step.
- (c) The forge's "blocked by" links. Cost: not on every GitLab plan, anyone who edits issues
  can change them, no single place.
- (d) A file in the repository. Cost: every change of order is a merge request.

Choice: (a). One place, changed in seconds, trusted by its author.

**D2. In what form?**
- (a) A Mermaid flowchart. (b) YAML. Cost of (b): the person reads a list, not a picture, and a
  picture next to it would be a second copy.

Choice: (a), with a strict accepted subset and settings in `%%` lines.

**D3. Who may write a route?**
- (a) Only an account in `humans`, in a comment never edited. (b) Anyone who can comment. Cost of
  (b): a crew can put its own step first.

Choice: (a).

**D4. How does a route get onto an issue?**
- (a) The person or the chat writes it for this task.
- (b) The person picks one of a few ready routes kept in the settings. Cost: a route made for
  one task cannot be expressed, and ready routes need a home and an editor first.

Choice: (a).

**D5. How does Issue Radar know which issues to read for a route?**
- (a) The parent carries `route: parent`, and Issue Radar asks the forge by that label.
- (b) It reads the comments of every open issue. Cost: a read of comments per issue per walk.
- (c) It looks in the walk's usual list. Cost: that list holds the 100 issues changed last; an
  old parent in a busy repository is not in it.

Choice: (a).

**D6. Where is it kept what Issue Radar decided about a route?**
- (a) In Issue Radar's answer under the route, on the forge, with a hidden first line.
- (b) Nowhere; everything is worked out again each time. Cost: "post once" and "drop once"
  cannot be told after a restart or on a second gateway.
- (c) In the gateway's files. Cost: two gateways disagree.
- (d) In the route comment itself. Cost: Issue Radar would write into a comment that is trusted
  because a person wrote it.

Choice: (a). Only an answer by the `automation` account counts. The gateway keeps only caches,
and the one thing it counts by itself is the wait before a lock comes off, which starts again
after a restart.

**D7. What holds a step back?**
- (a) A lock label on the step, on from its birth, kept by Issue Radar; a claim on it is
  refused; its merge request is not merged.
- (b) Only a refusal worked out from the route when a crew claims. Cost: the merger would have
  to read and judge routes too.
- (c) A label that the factory adds when the step is free. Cost: the labels that let a crew
  work count only when a person set them.
- (d) A chat releases steps. Cost: a model watching the clock.

Choice: (a).

**D8. When does a lock come off?**
- (a) When Issue Radar has seen the step locked and free, under the same route in force, for at
  least 60 seconds and two walks.
- (b) On the first walk that sees it free. Cost: a lock that a chat puts on just before it
  posts a changed route is taken off again, because the old route still says "free".

Choice: (a). A freed step starts about a minute later than it could.

**D9. When is a step done?**
- (a) Its issue is closed.
- (b) Closed, and the account that closed it is a person or the merger. Cost: a read of who
  closed each step and a rule per forge; the owner called it a crutch.
- (c) A merged merge request closes it. Cost: for a merge into a feature branch the forges keep
  no link between the issue and the merge request, and a person's step has none.

Choice: (a).

**D10. Is a person's part a different kind of node?**
- (a) No: it is an issue with the needs-human label. (b) Yes: a node type in the route. Cost of
  (b): the route language grows, and the needs-human flow is doubled.

Choice: (a).

**D11. What happens to work under way when a changed route makes its step wait?**
- (a) The crew goes on; its merge request is not merged until the step is free.
- (b) Nothing is paused. Cost: a test or a release goes out over the bugs just found.
- (c) The crew is stopped. Cost: nothing stops a crew in the middle of a turn today.

Choice: (a).

**D12. Does code check that a crew keeps the rules about labels and closing?**
- (a) No; the crews are told. (b) Yes, from the history of the label and of the issue. Cost of
  (b): more reads on every merge, for cases the crew's rules forbid.

Choice: (a), the owner's, because (b) would be a complication out of nothing. The cost is in "Known gaps".

**D13. What happens to a step that a new route leaves out?**
- (a) It is held with `route: dropped` until the person decides.
- (b) It becomes an ordinary issue at once. Cost: leaving a step out by mistake starts it.

Choice: (a). The label also marks that the step was taken out along the way.

**D14. What are the labels called?**
- (a) `route: parent`, `route: waiting`, `route: dropped`: plain labels with a colon and a space.
- (b) The same three names with a double colon in place of the colon and the space. Cost: on
  GitLab Premium and Ultimate a `key::value` label is scoped, and labels that share the part
  before the last `::` exclude each other on one issue
  ([docs](https://docs.gitlab.com/user/project/labels/#scoped-labels)): adding the waiting label
  would take the parent label off a parent that waits as the last node of its
  own route. The GitLab this factory runs on does not enforce it (#119 carries `tier::2` and `tier::5`), but
  users' forges may.
- (c) Names under `factory::`, such as `factory::route-parent`. Cost: long names on every step,
  and `factory::` is a scoped group of its own: a shorter form (`factory::waiting`) would push
  `factory::urgent` and `factory::for_triage` off an issue.

Choice: (a), the owner's, 2026-11-27 (#482), in place of (b) chosen on 2026-11-25. A plain label
is plain on every plan, like `crew: needs human`, and an issue may now carry two of the three:
a parent that is the last node of its own route carries `route: parent` and `route: waiting`.

**D15. Where do routes work?**
- (a) Only where the factory's merger merges and no crew has auto-merge on.
- (b) Everywhere. Cost: the lock would have to be taught to the built-in merger, which does not
  know which issue a merge request closes, to the old sweep, and to the forge's auto-merge,
  which no code of ours runs.

Choice: (a).

**D16. Where does the person work on what is theirs?**
- (a) In Issue Radar: the "Needs you" list, and a chat opened from a row or from an issue's
  page. Any other chat with the person's login can do the same by the same skill.
- (b) Also a script on the person's own gateway that wakes a chat there. Cost: something to
  ship and keep running on another machine.

Choice: (a).

**D17. What order do the parts of a handed-over design get?**
- (a) The design says for every part what it comes after, or that it waits for nothing. A
  proposal without that is refused.
- (b) In listed order when nothing is said. Cost: a design of 17 parts becomes a chain.
- (c) No order when nothing is said. Cost: today's problem stays.

Choice: (a).

**D18. Do the forge's own "blocked by" links take part?**
- (a) They are a one-way mirror of the route, where the forge has them. They never hold work.
- (b) They also hold work. Cost: anyone who can edit an issue can block or unblock a crew.
- (c) They are not written. Cost: on a step's page the forge shows nothing about what it waits
  for.

Choice: (a).

**D19. Is a route tied to a tier?**
- (a) No. (b) Each tier has its route. Cost of (b): a small risky change and a large safe one
  would be forced through the same order.

Choice: (a). An issue with no route behaves as today, for every tier.

**D20. What does an error do?**
- (a) It never takes a lock off, and what cannot be repaired in one way goes to the person.
- (b) It frees what it cannot judge. Cost: a typo in a diagram starts every step.

Choice: (a). A typo in a new route therefore pauses the unlocking of that task until it is
fixed.

## Steps

Nine build steps, each one merge request, after the milestone "Closed beta". Path shorthands:
`EE/` is `apps/issue-radar-ee/`, `B/` is `EE/src/kirocrew_ee/issue_radar/backend/`, `U/` is
`EE/ui/issue-radar-ee/`. Their order is itself a route; the live run of section 8 comes after
all of them:

```mermaid
flowchart LR
  s1["1 the reader"] & s5["5 the merger and the lock"] --> s2["2 judging a route"]
  s2 --> s3["3 keeping the labels"]
  s3 --> s4["4 crews and the lock"]
  s3 --> s6["6 the page and Needs you"]
  s3 --> s8["8 hand-over writes the route"]
  s3 --> s9["9 the mirror"]
  s6 --> s7["7 the chat for a route"]
  s4 & s7 & s8 & s9 --> run["live run on the stand"]
```

1. **The reader.** One module with no forge call and no dependency on the rest of the app.
   Input: the text of a comment. Output: `{steps: [number], edges: [[earlier, later]],
   settings: {number: {key: value}}, labels: {number: text}}`, or `{line, reason}`. It accepts
   and refuses exactly what section 2 says can be told from the text. **Needs** nothing. Done
   when the reader's tests of section 8 pass.

   after: nothing
2. **Judging a route.** On each walk Issue Radar lists the open issues with `route: parent`,
   reads their comments, judges the newest route by a person in `humans` by section 2,
   including the forge checks and "Where routes work", and posts its answer as `automation`
   with the hidden first line. The dependency store learns the source `route`, which wins for a
   pair of issues, and the accepted route's arrows are written to it. No label is written. The
   judging is off by default behind a gateway setting, so that no route is answered "accepted"
   on a real repository before the labels are kept; build step 3 removes the setting.
   **Needs** 1 and 5. Done when the tests of section 8 for judging pass.

   after: 1, 5
3. **Keeping the labels.** On each walk, after the routes are judged, Issue Radar reads the
   states of the steps of every route in force from the forge, puts `route: waiting` on at once
   and takes it off after the wait of section 3, labels a dropped step before it posts the
   accepted answer, posts "every step is done" once, and writes all of it as `automation`. The
   three labels join the go-live list and the upgrade of a live factory. **Needs** 2. Done when
   the tests of section 8 for the lock and for a changed route pass, and the rows of section 10
   that are about labels and locks.

   after: 2
4. **Crews and the lock.** The three route labels join the labels that keep an issue from being
   offered. A record that opens work on an issue with a `route:` label is 409 `not_free`. Taking
   `route: waiting` off wakes the crews in scope with `step-freed`. The brief gets its four
   lines and the instruction for 409 `not_free`. **Needs** 3. Done when the tests of section 8
   for crews pass.

   after: 3
5. **The merger and the lock.** The factory's merger does not merge a merge request that closes
   an issue carrying `route: waiting` or `route: dropped`, and says so once per head commit. The
   merger file carries a line that says it knows the lock, which build step 2 looks for. It
   reaches an existing factory through the upgrade of its merger file (ref 4). **Needs**
   nothing: it reads two label names. Done when the tests of section 8 for the merger pass.

   after: nothing
6. **The page and "Needs you".** The store keeps `route` edges; the Graph view and the issue
   page draw them and each step's state; "Needs you" gets the rows of section 7 and of section
   10, with the bell. Screenshots, light and dark. **Needs** 3. Done when UI tests show the
   states of the example and each row.

   after: 3
7. **The chat for a route.** A button on every issue's page and on every "Needs you" row opens
   a chat about that issue on the factory gateway, started with the issue, its route and the
   steps' states. The skill for routes, shipped with the factory's skills: section 5 and the
   order of section 9. `carrier`, the installer's one command that a person installs with `uv`
   and that puts the factory's skills into their own Kiro Crew (`carrier skill`,
   `docs/designs/carrier-by-uv.md`), carries it as a third skill beside the two of
   `carrier-by-uv.md` (decision 6679734, section 10), because a chat on any gateway must be able
   to load it (section 5, "Any other Kiro Crew chat"), and `carrier skill` is how a person's own
   Kiro Crew gets the factory's skills. **Needs** 6. Done when a test shows the button opens a chat that holds
   the issue and its route, and a run on the stand files the example and changes it as in
   section 9 with no lock lost.

   after: 6
8. **Hand-over writes the route.** `ee-design propose` takes an `after` list for every part,
   empty when the part waits for nothing, and refuses a proposal without it. "Hand over to the
   factory" puts `route: parent` on the parent, files each part with `route: waiting` when its
   `after` is not empty, and posts the route as the person. A hand-over that is repeated after
   an interruption finds the parts it filed by their title and their "Part of" line, as today,
   and posts one route. **Needs** 3. Done when tests show: the route is accepted; `after`
   decides the arrows; a proposal without `after` is refused; a repeated hand-over leaves one
   route and no step unlocked.

   after: 3
9. **The mirror on the forge.** By section 3. **To find out first:** whether the `automation`
   account's present rights cover the two calls on each forge. **Needs** 3. Done when the
   mirror's tests of section 8 pass.

   after: 3

## Backward compatibility

- An issue with no `route:` label, in a repository with no route in force, is not touched by
  any of this.
- A factory that is already live has to take two things with its next upgrade before routes
  work in it: the three labels, and the new version of its merger file (ref 4). Until then a
  route in it is refused, with that reason.
- The forge's "blocked by" links that people set by hand, the dependency cache and the
  `dependency-unblocked` wake behave as today for issues outside a route.
- A design handed over before build step 8 has no route; its steps stay unordered. The person
  can add a route by hand.
- `ee-design propose` without `after` stops working with build step 8. The design prompt is
  changed in the same merge request.

## Security considerations

- **Who can change the order.** Only an account in `humans`, read from `factory.yml` on the
  default branch, in a comment that was never edited. A crew, the triager and the merger cannot.
- **A route cannot make anything merge.** It only holds work back. Every merge request is still
  judged by the tier's rules.
- **What a crew can do against it** is in "Known gaps": remove a label, close a step, work
  round the claim record. Each is against its rules, and none lets it merge alone what the
  tier's rules would not.
- **The route's text is data.** Node labels are shown, never run and never put into a crew's
  prompt.
- **The reader does bounded work**: the limits of section 2, and patterns with no nested
  repetition, as the merger's patterns are.
- **Issue Radar's answer** is trusted only when its author is the `automation` account. An
  answer posted by anyone else is ignored, so nobody can mark a route accepted.
- **The chat** can be misled into writing a route as the person ("Known gaps").

## Alternatives considered

- **A planner crew that picks one of three ways to prepare a task** (the first draft). Dropped:
  the person could not say in advance which way they want either.
- **Ready routes picked by a label on the issue** (the talk's `workflow::enterprise`). See D4.
- **Routes in `factory.yml`.** It decides what merges without a person, so it is guarded and
  slow to change. A route does not decide that.
- **Stages inside one issue, moved by labels.** The order is spread over the scopes of several
  crews and is visible nowhere.
- **A chat on the person's own gateway, woken by a script there.** Dropped by the owner on
  2026-11-25.
- **A new scheduled job for routes.** Not needed: Issue Radar's walk already runs every minute.
  Scheduled steps exist for the merger and the triager only (ref 12).
- **Teaching the lock to every way of merging.** See D15.
- **Taking AI-DLC's engine.** Its order of stages is declarative and maps to routes, but the
  engine assumes one live chat and keeps its state in files in the repository.

## Open questions

None. The two that version 1 left were closed by a live test on 2026-11-25 (ref 24):

1. **Does a reaction on a comment change its `updated_at`?** Not on GitHub. On GitLab it does,
   so "never edited" is read there from the note's `lastEditedBy` (section 2).
2. **Does GitHub create a label on its first use?** Yes, as GitLab does. The labels are still
   created at go-live, with their colours and descriptions, and a route in a repository without
   them is refused.

## Code references

All read at `eefac3f1` unless a reference says otherwise. Path shorthands as in "Steps".

1. `B/gitlab_queries.py:58`, `:223`: edges from GitLab's `blocks` and `is_blocked_by` links.
   `B/github_queries.py:120`, `:283`, `:344-350`: GitHub's `dependencies/blocked_by`, and edges
   with source `inferred` from cross-references.
2. `B/store_deps.py:47`, `:54-56`: the dependency cache, 600 seconds, sources `native` and
   `inferred`. `B/crew_runtime.py:264`, `:335`, `:414-418`: the walk's read of it; open issues
   only.
3. `B/crew_runtime.py:119`, `:184`: the signal `dependency-unblocked`, for a work item a crew
   holds.
4. `merger/bundle.py:18-19`, `tools/upgrade.py:22`: the factory's merger is one generated file,
   installed into each repository and replaced by an upgrade.
5. `U/views/GraphView.tsx`, `U/components/DepsSection.tsx`, `B/http_routes/deps.py`: the graph
   is served and drawn, per repository and per issue.
6. `B/crew_scope.py:257`, `B/crew_routes.py:1255-1295`: the scope check answers 409
   `out_of_scope`. It reads nothing about waiting.
7. `EE/docs/modules/needs-human.md:25-28`, `B/crew_runtime.py:592-594`, `:756`: an answer counts
   when the needs-human label is removed by an account that is not one of the app's own; that
   wakes the crew.
8. `B/needs_you_notify.py:57`: the bell covers the groups Approve and Fix only.
9. `B/ee_design.py` (2,261 lines), `:1576`, `:1864`: the hand-over creates the part issues and
   the note "Handed over to the factory.", with no order. `:1541-1542`: a proposal keeps a
   part's number, title and summary.
10. `B/ee_design_progress.py:4`: the state of a design's parts is "read from local files, with
    no forge call".
11. `templates/triage-prompt.md:236`: a comment whose `updated_at` differs from its
    `created_at` is not trusted.
12. `B/ee_shim.py:67`, `B/ee_steps.py:89`: scheduled steps exist for two roles, `merger` and
    `triager`.
13. `EE/docs/modules/permissions.json`, role `automation`: "comments on and labels issues",
    Issues read and write on GitHub. `B/ee_shim.py:1965-1975`: an agent running as `automation`
    is refused only the labels that start with `tier::` or `crew:`.
14. `factory/fcore.py:41`, `:1154`; `merger/merger.py:443`, `:456`, `:559`: `HOLD_LABELS =
    {"crew: needs human", "hold"}`, checked on the merge request's labels; the comment "not
    merged at <sha>: label 'hold' holds it for a person", once per head and reason.
15. `B/watch.py:78`, `:83-88`, `:187`, `:271`, `:354`: `POLL_INTERVAL_SEC = 60`; the environment
    variable `KIROCREW_ISSUE_RADAR_POLL_SECS`, 15 to 300; `_watch_loop`, `_poll_once`,
    `crew_runtime.sweep_repo`.
16. `B/crew_runtime.py:538-565`: each walk reads one page of 100 open issues, newest change
    first. `:1260-1265`, `:1390-1394`: comments are read only when `crew_answer_mentions` is on,
    and a comment that does not mention the account is dropped.
17. `B/crew_runtime.py:1164`, `:1213-1230`: `detect_new_work`; an issue with `crew: in progress`
    or the needs-human label is skipped and not marked as seen. `:1276-1308`: a crew with a
    scope is not shown again an issue in its `seen` marks. `:1311-1330`: a crew with no scope
    is shown issues numbered above its mark. `:1468-1500`: marks are kept only when the wake
    started a turn.
18. `B/crew_routes.py:1016`, `:1209-1218`, `:1255-1295`: `PUT /crew/work`. The scope check runs
    when the record has a phase other than `skipped` and the crew has a scope; it reads the
    issue from the forge at that moment; a failed read lets the record through; a record with
    a number and no phase skips the check.
19. `factory/fcore.py:626-632`, `:666-669`: `fixes_issues`; `mr_tier` asks whether each closed
    issue is open, and a merge request that closes no open issue gets the top tier. `:735-736`,
    `factory/forges.py:376-382`, `:689-694`: `Forge.issue(n)` returns `open` and `labels` in one
    read. `factory/forges.py:355-359`, `:672-673`: `closing_issues`.
20. `B/ee_merger.py:1-12`, `:1380`: the built-in merger and the old sweep; it imports nothing
    from `fcore`, has no holding labels, and closes only the parts named in a hand-over note.
    `B/ee_steps.py:1443`: the old sweep runs for GitLab bindings with no merger step.
    `B/ee_use_factory.py:1-12`: the button that replaces the built-in merger with the factory's.
    `merger/merger.py:216-223`, `:541-544`: `close_fixed` closes the issues after a merge into a
    branch that is not the default one.
21. `B/store_deps.py:54-56`, `:112-123`: any other source is stored as `inferred`; `native`
    replaces another source for the same pair. `U/apiTypes.ts:1016`, `U/lib/deps.ts`
    (`reduceInferred`), `U/views/GraphView.tsx:708-709`: the type is `'native' | 'inferred'`; an
    inferred edge that a longer path implies is dropped; an inferred edge is drawn dashed.
22. Label writes in `B/`: as the person (`http_routes/issue_writes.py:20-53`,
    `ee_design.py:1935`, `ee_needs_you_actions.py:150`), as a crew (`ee_remove.py:125-128`), as
    the triager or a crew for a tracker (`ee_tracker.py:142`, `:214`); none as `automation`.
    `http_routes/issue_writes.py:128-129`, `:182-193`: applying an unknown label is refused,
    "Issue Radar never creates labels"; the one exception is the owner's own
    `POST /labels/create` (`http_routes/recommendations.py:381-435`).
    `skills/kirocrew-factory/go-live.md:158-175`: the factory's labels are created at go-live.
23. The forges' documentation. GitHub, "REST API endpoints for issue dependencies": `GET`,
    `POST` (body `issue_id`) and `DELETE …/issues/{n}/dependencies/blocked_by`, needing Issues
    write; the control is "Relationships" on an existing issue; "Creating diagrams": a `mermaid`
    block is drawn, and `info` shows the version. GitLab, "Issue links API": `POST
    /projects/:id/issues/:iid/links` with `link_type`, and `DELETE`; the Guest role is enough;
    "Blocked items" is Premium and Ultimate; "GitLab supports Mermaid version 12", also in
    comments; `add_labels` "creates a new project label" when it does not exist. Neither forge
    stops the closing of a blocked issue. On both, a closing keyword closes the issue only for
    a merge into the default branch.
24. Live, this repository, 2026-11-25: issues #212 and #206 are closed, `closed_by` is the
    merger's account, and `GET …/issues/:iid/closed_by` lists !265 and !245, merged into
    `beta/v0.2`. Live, a GitHub test repository, 2026-11-23: the "blocked by" list call answers
    200 with an empty list. Live test of 2026-11-25, with a test comment that was then deleted.
    GitHub: after a reaction the comment's `updated_at` still equals `created_at`; after an edit
    it differs; adding a label that does not exist answers 200 and creates it. GitLab: after a
    reaction the note's `updated_at` differs from `created_at` and GraphQL `lastEditedBy` is
    empty; after an edit `lastEditedBy` names the editor; the REST note has no field for an
    edit.
25. `B/crew_brief.md:149-186`: a crew picks its issue from the list, by scope, dropping
    "anything already carrying a `crew:` label" (`:168`). `:324-360`: it posts the claim comment,
    then records `phase: claimed`, then adds `crew: in progress`; on 409 `draining` it deletes
    the claim comment and records `yielded` (`:341-345`). `:827`: after a "don't do it" decision
    the crew is told to close the issue. No rule for a label that somebody else puts on an
    issue the crew is working.
26. `EE/docs/modules/identities.md:1108-1109`, `:1136-1142`: since #379 "only a crew's chat is
    restricted; any other chat of the gateway is left alone and acts as the person", with the
    binding's `operator` credential; a subagent of such a chat is refused.
27. `B/crew_runtime_prompt.py:400-410`: with a crew's `auto_merge` on, the crew arms the forge's
    auto-merge on its own merge request.
28. `B/ee_needs_you.py:7-21`, `:1610`: the rows of "Needs you" are built from the gateway's
    cached reads, not from the forge at that moment.
