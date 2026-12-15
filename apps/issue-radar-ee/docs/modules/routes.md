# Routes: the order of a large task's steps

A person sets the order of a task's steps as a Mermaid flowchart in a comment on the task
(the design: `docs/designs/workflow-routes.md`). What is built so far: the reader (#344), the
judging of a route (#345), the merger's lock (#440), the keeping of the labels (#439), the
mirror on the forge (#349), the crews (#346) and, in build step 6 (#347), what a person sees: the
route's arrows and the state of each step in the Graph view and on an issue's page (`GET /deps`), and
the rows of "Needs you" with the bell, besides the answer under a route, the labels and the forge's own
"blocked by" links. The page types the source as `native | inferred | route`, and its transitive
reduction drops only `inferred` edges (`lib/deps.ts`, `reduceInferred`), so a route arrow that a longer
path implies is still drawn.

## The reader

`backend/route_reader.py`, `read_route(text)`: no forge call and no import of the rest of the
app. It answers `{steps, edges, settings, labels}` or a refusal `{line, reason}`, and accepts and
refuses exactly what section 2 of the design says can be told from the text.

## Judging, on every walk

`watch._poll_once` calls `route_judge.run_once` for each connected repository before its crews
are swept. As `automation`, on the binding of the repository:

1. It asks the forge for the open issues that carry `route: parent` (`backend/route_forge.py`)
   and reads the comments of each, every walk.
2. A comment is a route when its first line is `<!-- factory-route -->` and its author is in
   `humans` of `factory.yml`, as the last step run read it on the default branch
   (`ee_needs_you.decides`). Anybody else's is ignored. With nobody named, nothing is read.
3. The answer is the record: a comment by the account the walk runs as, whose first line is
   `<!-- factory-route-reply route=<id> result=accepted|refused -->`. The same line by anybody
   else is ignored. The newest route by a person is judged when it has no answer, and once more,
   `refused`, when it was accepted and has been edited since. Its answer is posted once.
4. It is refused, with its reason, when it was edited; when the reader refuses it (with the line);
   when it names only the parent, or an arrow goes out of the parent (#482: the parent may be the
   last node of its own route); when a step is not an issue of the repository or is a merge
   request; when one of `route: parent`, `route: waiting`, `route: dropped` is not a label of the
   repository (the walk makes them first, see item 6; the refusal names each one still missing and
   the command that makes it, with the repository: `glab label create ... -R <owner>/<repo>` on GitLab,
   `gh label create ... --repo <owner>/<repo>` on GitHub; where routes do not work, that reason comes
   first, as no label is made there); when the repository is not one where routes work; and when its arrows would close
   a cycle with the routes in force ("#380 and #470 would wait for each other: #380 → #470 → #380
   (the route of #470)"). A step of another route in force and another route's parent may be
   named: an issue may be in several routes. A refusal for something on the forge that can change
   ends with "Post it again when this is fixed." An accepted answer says, per step that waits,
   what it waits for and which other routes hold it ("#412 is also held by the route of #343.").
5. **No cycle in the union** (#482, `route_judge._no_cycles`), on every walk: the arrows of all
   routes in force are taken together, in the order the routes came into force. First the routes
   the last walk had in force (`store.read_routes_in_force`), by the time of their accepted
   answer; then the ones coming in now, by the creation time of their comment: a new route, and
   one that comes back without a new comment (its parent reopened, the newer route on the same
   parent deleted or edited, `route: parent` put back, the repository qualifying again). A route
   that would close a cycle gets a `refused` answer naming the cycle and the routes its arrows
   come from, and the route before it on that parent is taken in its turn; a route already running
   is never the one refused. New routes are judged in the order their comments were made, so of
   two posted in one walk that close a cycle together, every gateway refuses the later one.
6. Where routes work (`route_judge.where_routes_work`, read on every walk): the binding's merger
   step is the factory's merger (`ee_layout.is_merger_run`: it runs `factory/factory-merger.py` or
   `.kcfactory/factory-merger.py`; #576: in the factory's own repository, whose `factory.yml` has a
   `T5` tier with `merger/**` among its `paths`, also the merger's source `merger/factory-merger.py`,
   as the last step run found it, `ee_needs_you.is_source`); the merger file on the default branch (that
   source file in the factory's own repository, `ee_needs_you.merger_file`) carries
   `KNOWS_ROUTE_LOCK = 2` (#482: `= True` was a merger that held by the old scoped label names, and counts as not keeping the lock), as the last step run found it (`ee_needs_you.knows_route_lock`);
   no crew of the repository has `auto_merge` on. When this stops holding while a route is in
   force, the parent is "held" and the reason is logged. Where routes work, each walk first makes
   the route labels the repository lacks, as `automation`, with the names, colours and
   descriptions of `skills/kirocrew-factory/go-live.md` (#576, `route_forge.make_missing`,
   `route_forge.ROUTE_LABEL_SPECS`): a repository set up before routes has none of them. A write
   the forge refuses is logged and tried again on the next walk.
7. The route in force is the newest route with an `accepted` answer that was not edited since.
   Its arrows are kept in `route-deps.json` beside the dependency cache
   (`store.write_route_edges`) and laid over the graph on every read with the source `route`,
   which wins over `native` and `inferred` for a pair (`store_deps.DEP_SOURCE_ROUTE`). The crew
   sweep reads the same graph (`crew_runtime`, through `read_deps_cache`), so a route arrow also
   counts as a blocker there and its step's `dependency-unblocked` wake comes from it.

An edit is told from a reaction differently on each forge (design, ref 24): on GitHub a comment is
edited when its `updated_at` differs from its `created_at`; on GitLab the notes are read through
GraphQL and a note is edited when `lastEditedBy` is set. Azure DevOps and a repository whose
issues are in another tracker have no routes.

A parent whose comments cannot be read this walk (the forge failed, or it has more than the walk
reads) keeps the route in force the last walk saw (`store.read_routes_in_force`, kept in
`route-deps.json`) and is held: its steps still count against the other routes, its arrows stay,
and the other parents are judged as usual. A failed read of a step judges nothing on that parent,
and an answer that cannot be posted is judged again on the next walk: an error never refuses a
route. A step is "not an issue of this repository" only on the forge's 404 answer: `HTTP 404` from
`gh`, the status and "Not Found" together from `glab`. A GitLab parent with more than 1,000 notes is
a failed read: routes are never judged from a part of the comments. A repository with nobody in
`humans` has no route in force, and its arrows are cleared from the store.

## Keeping the labels

After the judging, `route_judge.run_once` calls `route_locks.keep` (`backend/route_locks.py`), as
`automation`. It reads the state and the labels of every step of every route in force from the
forge on every walk, never from the dependency cache, and makes the labels equal to the route:

The routes in force are taken together (#482): a step's earlier steps are the issues of every
arrow into it, from any route in force, and a step in several routes is read and written once.

- **On at once.** A step with an earlier step that is open gets `route: waiting`, also while the
  task is held.
- **Off after the wait.** A step loses `route: waiting` when this gateway has seen it carry the
  label, with all its earlier steps of every route closed, under the same routes in force (the
  count is kept under the set of routes that hold it, so a step in two routes stays locked until
  both free it), for at least 60 seconds
  and on at least two walks (`WAIT_SECS`, `WAIT_WALKS`). The count starts on the first walk that
  sees the label on a free step. It starts again when the route in force changes, when a walk does
  not see the step so, after a walk of the repository that keeps no labels (nobody in `humans`,
  no login, a failed read of the parents, an error), and after a restart: it is kept in this
  gateway's memory only (design, D6). No lock comes off while any task whose route holds the step is held (the newest route by a person is refused, edited
  or not judged yet, the comment an answer names is gone, the comments cannot be read, or routes
  do not work in the repository). A step whose earlier step cannot be read is not free.
- **Dropped.** Before an accepted answer is posted, each open step that the route before it had
  and the new one leaves out, and that no other route in force names, gets `route: dropped`, and loses `route: waiting`
  (`route_locks.drop`). It is done once for a route: a person who takes the label off is not
  overruled. A closed step that is left out gets nothing. A step of the route in force that
  carries `route: dropped` (it was put back) loses it.
- **Done.** A step is done when its issue is closed. When every step of a route in force is done,
  one comment on the parent: `<!-- factory-route-done route=<id> -->`, then "Every step of the
  route is done." It is looked for first among the comments of the account the walk runs as, so
  a restart and a second gateway post nothing more. It waits while the comments cannot be read.
  A parent that is the last node of its own route (#482) is closed as its last step, and so
  leaves the forge's list of parents: the walk reads it once more, while the last walk had its
  route in force and it is not told yet (`route_judge._closed_own`), so it gets the comment too.

A label write the forge refuses is tried again on the next walk. Its answer is kept in
`route-problems.json` beside `route-deps.json` (`store.write_route_problems`), and "Needs you"
shows it at once as a Fix row on the issue: "cannot write the route's labels: <the forge's
answer>", `fix.kind` `route_labels` (`ee_needs_you._route_label_rows`). When a `route: dropped`
write is refused, the accepted answer is not posted, so the route is judged again and the write
tried again. Two gateways write the same labels: each reads the forge, and each waits its own
count before a lock comes off.

## The mirror on the forge

After the labels, `route_judge.run_once` calls `route_mirror.mirror` (`backend/route_mirror.py`,
#349), as `automation`, unless the mirror is off for the repository. It makes the forge's own
"blocked by" links equal to every route in force, one way (design, D18):

- For every arrow `A --> B`, B is blocked by A; a missing link is added.
- A "blocked by" link between two issues of the route that no route in force has is removed
  (#482: a link another route wants stays, so two routes that share issues do not undo each other),
  and so are the links between a step that left the route (one the route in force on the walk
  before had, `store.read_routes_in_force`, and this one leaves out) and the route's issues. Such a
  step stays in `route-mirror-pending.json` (app data folder, by binding and parent) until a walk
  has read its links and removed every one, so a failed read or removal is tried again.
- A link that touches an issue outside the route, or of another repository, is never added or
  removed. The links are never read back: no lock or label depends on them, and a link removed
  by hand comes back on the next walk.

The calls are in `route_forge`: on GitHub the issue dependencies
(`…/issues/{n}/dependencies/blocked_by`, by the blocker's issue id; the `automation` App's Issues:
Read and write covers them), on GitLab the issue links of type `is_blocked_by` (`…/issues/:iid/links`;
`automation` is a Developer; paid plans only). A link of another project (its `references.relative`
is not `#<iid>`) or another repository is not returned.

When the forge refuses a write (an answer that names the status: gh's `HTTP 4xx` but 429 and but a
403 whose answer names a rate limit, GitHub's primary, secondary or abuse limit, #556; GitLab's
`400 Bad Request`, `403 Forbidden`, `404 Not Found` or `422 Unprocessable`, a licence answer; a
bare number never counts, since the request path holds issue numbers), the mirror turns itself off for that repository: `route-mirror-off.json` in the app's
data folder keeps the binding with the first answer and its time, and the Setup page shows one
warning, `route_mirror_off` (`ee_setup_routes.setup_check`). No link of that repository is written
again; the order is kept all the same. A read that fails, a throttle or a network error leaves the
step for the next walk.

## The crews

A step that waits is kept from a crew in three places (design, section 3, "The lock keeps a
crew from taking the step"):

- **Not offered.** The crew sweep (`crew_runtime.detect_new_work`) treats `route: waiting`,
  `route: dropped` and `route: parent` like `crew: in progress`: no `scope-label` or
  `new-issue` wake for such an issue. One exception (#482): a parent that is a node of its own
  route in force (`route_locks.own_steps`, from `store.read_routes_in_force`) is work of its
  own, so its `route: parent` does not hold it once it does not wait (`route_locks.holding`); the
  claim check below reads it the same way, and the brief names it.
- **Not picked.** The brief (`backend/crew_brief.md`) tells a crew to drop an issue with a
  `route:` label, never to remove one, never to close a step (after a "don't do it" decision it
  says so and sets the needs-human label), and to finish a step it already works when a lock
  arrives: its merge request waits at the merger.
- **Refused at the claim.** `PUT /crew/work` answers 409 `not_free`
  (`crew_routes._ee_route_refusal`) to a record that opens work on an issue with one of the three
  labels: `phase: claimed`, or any numbered record from a crew that holds no open work item on
  it, except a terminal phase (the yield the brief asks for after the refusal goes through). A
  record of a crew that holds the issue is never refused, so a crew at work is not stopped
  (section 9). It is checked for every crew, with a scope or without, except where routes are not
  judged (nobody is named in `humans`: `route_locks.routes_on` from the last walk, and before
  the first walk after a restart `route_judge.routes_judged` from this gateway's records) and the
  issue is no step the last walk kept. The issue is read from the forge; when the read fails the record is
  refused if the issue is a step or the parent of a route in force
  (`store.read_routes_in_force`) or this gateway last saw a `route:` label on it
  (`route_locks.last_seen_labelled`, fed by the sweep's page of issues and by this check).

**Freed.** Each step `route_locks.keep` takes `route: waiting` off goes to the crew sweep of
the same walk (`route_locks.note_freed`, `take_freed`). The sweep wakes every live crew whose
scope allows the step, a crew with no scope too, with `#N step-freed`, in place of a
`scope-label` or `new-issue` reason for it, also when the crew saw the issue before. The step
waits per crew in `crew-wake-checks.json` (`freed`) until a wake of that crew started a turn,
and leaves it when it is claimed, locked again or skipped meanwhile. A step that is not on the
sweep's page (one page of open issues, newest change first) waits for a later page, up to 200
steps. A crew that yielded the step (its claim was refused while it waited) is woken for it too. A draining crew is not
woken for it. The repo setting `crew_wake_on_new_work` turns off the `scope-label` and
`new-issue` wakes only: while a freed step waits the sweep reads its page of issues and wakes
for it with the setting off too (#481). Both hand-overs are kept in this gateway's memory; after a restart a freed step
reaches a crew through its scope-label wake or its own sweep, and the claim check reads the
forge.

## What the page and "Needs you" read (#347)

After the labels are kept, `route_judge.run_once` writes the walk's state (`route_state.build`,
`store.write_route_state`, `route-state.json` beside `route-deps.json`; atomic, written only when it
changed, tolerant: a file that cannot be read is the empty state). The screens read this file, the cached
lists and the crews' ledgers, and no forge (`backend/route_view.py`). The state holds, per parent found
by `route: parent`: the route in force or none and why the task is held; the newest route's refusal
(route id, line and reason as the answer gives them, read back from the answer's text); `finished`
(every step read as closed on this walk); each step's `{open, labels}` as the forge says it after the
walk's own label writes (a step the forge did not answer for keeps what the last walk read: unread is
never done or free); the walks in a row an answer could not be posted (`unposted`); and when the route
last moved (`moved_at`: a new route in force, or a step whose state or labels changed). For the
repository it holds `unnamed` (for each open issue with `route: waiting` that no route in force names,
the walks in a row, from `route_forge.labelled`; a failed list leaves the counts as they were) and
`not_kept`, the condition of "where routes work" that does not hold. The counts are of walks and live in
the file: a restart does not start them again, and two gateways each count their own. While a route is in
force it also holds `closes` (#522): for each open merge request of the cached list, the issues the forge
itself links as closed by it (`route_forge.closing`: GitLab's `closes_issues`; GitHub links none), with the
merge request's `updated_at` it was read at, so a merge request is asked for again only once it changed
(`route_state.closes`). This is what the factory's merger holds a merge request by on GitLab (it links a
`Closes #8` anywhere in the description of a merge request into the default branch); a read that fails
leaves that merge request out.

**The state of a step** (`route_view.step_states`), the first that applies: `done` (closed), `dropped`
(`route: dropped`), `waits` (`route: waiting`, or an earlier step open, or not read yet), `needs_you` (the
needs-human label), `pr_open` (an open merge request of the cached list closes it (`route_view.closing`), or a crew's item for it
is past opening one), `taken` (a crew of this gateway has it in progress), `free`. Only `taken` depends on
the gateway; the others are the forge's, the same on every gateway that serves the repository.

**A person's step and a crew's question.** Both are a step of a route in force with the needs-human label,
and the forge decides which. It is a *question* when a crew's claim marker is on the issue; every other step
with the label is a *person's step* (it carries the label from its birth, and a crew never claims an issue
that carries it). A claim marker (`<!-- kirocrew-crew v=1 `) counts only when its comment is by one of the factory's own
accounts on that host as this gateway recorded them (`route_state.trusted_logins`: the logins the merger
runs and the access checks read for the merger, triager, automation and every crew, `own-logins.json`),
never one named in `humans`, and never an unknown account: anybody may comment, and text the operator
answers must not come from just anybody. This is the strongest rule that works on a gateway with no crew
records of its own: it needs the accounts, not the crews. A crew of another gateway whose account this
gateway does not know is a person's step here until it is known (the accounts a factory shares, such as the
automation and the merger, are known on every gateway). A marker by anybody else is ignored, and its
comment is never read for `said`. The walk reads the comments (`forge.comments`) of each step that
carries the label and is not yet known as asked, and keeps in the state, per step, `asked: true` and `said`
(the first line, at most 300 characters, HTML comments stripped, of the newest comment by the marker's
author that is not a claim comment). `asked` stays while the label stays and goes with it; a comment read
that fails leaves the step as it was (`route_state.asks`). A question's reason is this gateway's own words
when it has them (the ledger's `why`, a crew's comment, a pass), else `said`, else "a crew asked a
question on a step of the route of #N"; `crew` is set only when this gateway knows the crew. A question is
shown whatever the lock says. A person's step is shown when its state is `needs_you`: at once when it
waits for nothing, otherwise on the walk that takes its lock off.

**One row, and its action.** `route_view.rows` returns its rows and the set of issues it replaces. An Answer
row of kind `answer` is removed only for those: an issue with a `question` or `person_step` row, a person's
step held on purpose (a record in the state, needs-human label, locked, no trusted marker: no row until its
lock goes) and an issue with a `dropped` row. A step the state does not know yet keeps its Answer row. An
Answer row of another kind (`set_tier`, a design, a part's row) stays with its action, and the route group
makes no row for that issue. Two exceptions for `set_tier` (#508): a person's step held on purpose has no row
at all until its lock goes, and a dropped step has its `dropped` row in its place. A decision a crew asks of
a person goes to Fix as before, unless its Answer row was replaced. After a `route: dropped` write the walk
patches the issue's labels in the cached list (`store.apply_label_change_to_caches`), so the `dropped` row
does not wait for the list to be read. When the walk read an open step that the cached list does not hold
(filed after the list was last read), it reads the open list again at the end of the walk
(`ee_reconcile.read_open_issues`, #508), so that step's row and title do not wait for the next pass.

**The address of a row.** `route_view.route_key` is `<kind>:<parent or 0>:<step or 0>` (for example
`person_step:300:302`, `not_kept:0:0`). The bell's kept key is `route:<that>:<merge request or 0>`, the note's
dashboard address carries `route=<that, URL-encoded>` next to `needs=`, and the page puts the same string in
`data-route-key` on the row.

**The `route` group of `GET /needs-you`** (after Fix, before Answer; `counts.route`, in `total`). A row is
`{kind: "route", ref, title, reason, at, action, route: {kind, parent, step[, line]}}`; `action` is
`open` on the issue (or the pull), `repair` for `not_kept`. The kinds, in this order:

| `route.kind` | when |
|---|---|
| `person_step` | a person's step is free |
| `question` | a crew's claim marker is on a step with the needs-human label. The row has `crew` when known and the Answer row's action (`{type: "answer", label_key: "answer", target: {view: "issue", number}}`), so the page answers with `POST /needs-you/answer` |
| `dropped` | an open issue carries `route: dropped` and no route in force names it. `parent` is the parent whose route left it out when the state knows it (`dropped` of the parent's record), else null |
| `held_pr` | an open merge request closes an open step that carries `route: waiting` or `route: dropped`; `ref` is the pull. What it closes is read as the merger reads it (`route_view.closing`, #522): the state's `closes` at the row's `updated_at` when the forge links any, else the closing lines of the description. The merger's report keeps its refusal line only for the run that posted it (`note_once`, #440), so the row rests on the two facts the merger reads, and takes the merger's own line as the reason when the newest run has it |
| `refused` | the newest route by a person was refused: reason and `line` |
| `finished` | every step is closed (the parent stays open until the person closes it) |
| `unnamed` | `route: waiting`, no route names the step, ten walks |
| `gone` | the comment the newest answer names was deleted |
| `unposted` | the answer could not be posted for ten walks |
| `not_kept` | routes are not kept at the merge (the condition), while a route is in force |
| `stalled` | nothing moved for a day and a step is free (open, no lock, no needs-human label, no merge request, no `crew: in progress`); `route.steps` names them |

The Fix row `route_labels` (a label write the forge refused) is as before.

**The bell** (`needs_you_notify`) rings for the `route` group too, once per row: a row is kept under
`route:<kind>:<parent>:<step>:<merge request>` (a part that does not apply is `0`) with the signature
`[Route, kind, parent, step, reason]`. It rings when the row is new or the reason changed, not again
while it stays, and again if it went away and came back. A row with no issue (`not_kept`) rings as
"Routes needs you: ..." with the Overview as its address.

**`GET /deps`** gets top level `routes` (`[{parent, steps, edges, held}]`, one per route in force; the key
is left out when none is in force, so the body of a graph without routes is what it always was) and, on
the node of each step, `route_state` and `route_parent`. Every step has a node, also one no other edge
touches, and every route arrow is an edge with source `route`. An open issue with `route: dropped` that no
route names gets `route_state: "dropped"`, and `route_parent` when the state knows the parent whose route left it
out (kept as `dropped` in `route-state.json` while that parent is open); an issue labelled by hand has none.

## The chat and the skill (#441)

A person works on a route from a chat, not by hand. The skill is `skills/kirocrew-routes/` at the
repository root (`SKILL.md`, and `change.md` for a route that is running). Every folder under the root
`skills/` is listed in every chat of the factory gateway, so the skill ships with no install change, and
any Kiro Crew chat where the person's login to the forge works can load it. It is not under
`skills/kirocrew-factory/`: that path makes a merge request tier 5.

A chat on the factory gateway that is not a crew's acts on the forge as the person (`identities.md`), with
`glab` or `gh`. It needs no app credential and no ticket. Nothing wakes it: the person opens it from a row
of "Needs you" or from an issue's page.

What the skill tells a chat to do:

- **Look first.** Read the parent's labels, comments, the newest route and Issue Radar's answer under it,
  and the steps with their states. A filing that stopped halfway is finished, not repeated: the steps it
  filed are found by title and by the line "Part of #N".
- **Agree, show, wait.** Show the final list (each step with its text) and the diagram, and file only
  after the person's "go".
- **File in this order:** `route: parent` on the parent; the steps, each with `route: waiting` when it has
  an earlier step and with the needs-human label when it is the person's; then the route comment.
- **Change in this order:** the new issues; `route: waiting` on every step that now waits; the new route
  comment. Post the route before closing a step of the person's own.
- **Wait for the answer** under the route (one or two walks) and tell the person. A refusal is shown with
  its line and reason and fixed with a new comment.
- **Act for the person only where the person said so:** answer a crew or close the person's own step, and
  write on the issue what was done. Taking the needs-human label off is what wakes the crew.
- **Never** approve or merge a merge request, edit a route comment, or take off a `route:` label that
  Issue Radar put on unless the person asks for exactly that.

What code holds, and what only the skill asks (design, section 10):

| Held by code | Only asked, by the skill |
|---|---|
| Whose route counts: a person in `humans`, a comment never edited | The chat files a task only after the person's "go" |
| What a route may say: the accepted syntax and the forge checks | The chat puts the locks on before it posts a route |
| Where a route works: the factory's merger, no crew with auto-merge | The chat acts for the person only where the person said so |
| A locked step is not offered, a claim on it is refused, its merge request is not merged | The chat never approves or merges |
| The labels are made equal to the route on every walk | The chat never edits a route, and posts a changed one as a new comment |

A chat that does its part badly costs a refused route, or a step with no lock until the next walk.

## How it is checked

`tests/ee/test_route_reader.py`, `tests/ee/test_route_judge.py` (a fake forge),
`tests/ee/test_route_locks.py` (the labels, with the same fake forge),
`tests/ee/test_route_forge.py` (recorded GitHub and GitLab answers),
`tests/ee/test_route_mirror.py` (the mirror, on recorded GitHub and GitLab answers),
`tests/ee/test_route_crews.py` (the crews: not offered, refused at the claim, woken when freed,
and the brief's lines).
`tests/ee/test_route_view.py` (#347: the state of each walk, every state of a step and each row on the
design's example with real walks on a fake forge, the routes in `/deps`, the bell).
`tests/ee/test_route_skill.py` (#441: the skill's front matter and place, the filing order, the change
order, "go" before filing, never merge, never edit a route, and its two route examples read by the real
reader). It finds `skills/` from the installed `kirocrew_ee` package, so it runs where the whole repository
is checked out (the CI job installs the package editable from it) and is skipped only in an EE checkout of
its own, which has no `skills/` folder.
