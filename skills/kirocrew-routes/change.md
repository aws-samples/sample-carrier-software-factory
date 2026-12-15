# Change a route that is running

New facts change the plan. A crew may already work a step. The forge has no transactions, so you
act in this order, always, as the person, and only after the person's "go" on the new list:

1. **File the new issues.** Each one as in `SKILL.md`: body starts with `Part of #<parent>`,
   `route: waiting` when it has an earlier step, the needs-human label when it is the person's.
2. **Put `route: waiting` on every step that will now wait.** A step that now has to wait for the
   new issues gets the lock now.
3. **Post the NEW route comment** on the parent. A new comment, with the whole new diagram. Never
   edit an old route comment: an edited route is refused. Done steps stay in the diagram.
4. Issue Radar judges it and, from the next walk, the labels follow it. Wait for its answer under
   the new route and tell the person what it said ("added: #307, #308, #309. #306 now waits for
   them."). On a refusal, show the line and the reason and fix it with another new comment.

Why this order: between the lock and the comment the route in force is still the old one. Issue
Radar takes a lock off only after it has seen the label on a free step for at least 60 seconds and
two walks, so a route posted within a minute of the lock is never undone. Post the route at once
after the lock.

**Post the route before you close a step of the person's own.** If the new bugs came out of the
person's step ("try it by hand") and you close that step first, the next step may lose its lock
and a crew may start it. Post the route, then close the step.

**Testing again is a new issue,** not an arrow back.

## Example: three bugs before the end-to-end test

The person says "put these before the end-to-end test". You file #307, #308 and #309 (each with
`Part of #300`, and no `route: waiting`: they have no earlier step). You put `route: waiting` on
#306. Then you post:

````markdown
<!-- factory-route -->
Three bugs now come before the end-to-end test.

```mermaid
flowchart LR
  f["#301 export format"] --> ok["#302 Masha reads the format"]:::human
  ok --> w["#303 writer"] & b["#304 download button"]
  cr["#305 Masha: bucket and credentials"]:::human
  w & b & cr --> t["#306 end-to-end test"]
  b1["#307 bug"] & b2["#308 bug"] & b3["#309 bug"] --> t
  classDef human fill:#ffe9a8,stroke:#b58900
```
````

```
glab issue update 306 --label "route: waiting"
gh issue edit 306 --add-label "route: waiting"
```

## Work already in flight

| The step that now has to wait is... | What happens |
|---|---|
| not taken | it gets the lock and is not given out |
| taken, no merge request yet | the crew is not stopped; it finishes and opens its merge request |
| has an open merge request | the merger does not merge it while the lock is on the issue |
| already merged and closed | nothing; the answer says "#N was closed before the route asked it to wait" |

In the second and third case the person gets a row in "Needs you". A changed route can pause
work that is under way. It never throws work away. Do not stop a crew yourself, and do not close
or merge anything to "help".

## A step that falls out of the route

When the new route leaves out an open step the old one had, Issue Radar puts `route: dropped` on it
and takes `route: waiting` off. While the label is on, the step is not given to a crew and its
merge request is not merged. Tell the person which step it is. The person chooses one of these:

- close the issue;
- put it back into a route (Issue Radar then takes the label off);
- take the label off by hand, which makes it an ordinary issue.

Do none of them yourself unless the person asks for exactly that. Never remove a `route:` label
that Issue Radar put on without that ask.

A closed step that is left out gets nothing. A step that is opened again is not done any more:
the steps after it get their locks back.

A step that must never start by itself (a release, a migration) needs a step of the person's
before it: "I give the go". Offer it when you plan such a step.
