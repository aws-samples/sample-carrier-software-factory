Page: docs/guide/05b-a-large-task/README.md
Do-hash: 914c309c77a3f3c18c7586ae2163ab7ff3da49f9a0edcef0db086f71736fe219
Bundle: none (a reading page; no bundle ran)
Trial: reading-walk-05b-20261128
Result: reached "What you have now"

The reading walk of `docs/designs/guide.md`, section 6, at `6daf0e68` of `crew/e2eeg/issue-506`
(!534), on 2026-11-28. The walker was a fresh agent with only four files: `walker.md`, this page,
and the two pages its "Before you start" links to (`01-what-it-is`, `04-existing-repository`).
It had the eleven questions without their answers, and no design, code, skill text or merge
request text. No machine and no stand: the page has no box and no command. The operator
compared each answer with the page and with `docs/designs/workflow-routes.md` (sections 2, 3, 4,
9 and 10).

Every answer was found on the page and none was wrong, so the walk reached the end. Two answers
are marked "partly": the walker said what the page says, and the page says less than the design.
Those are page gaps for the page's crew, listed below; they are not stumbles of the walk.

## The questions

| Step | What you did | What you saw | How long | Verdict |
|---|---|---|---|---|
| 1. What must the first line of a route comment be, and what else must the comment hold? | Answered from "The route comment" | First line exactly `<!-- factory-route -->`, then words for people, then exactly one `mermaid` block; each box starts with `#` and an issue number; `-->` and `&` | under 1 min | ok (right: matches the page and design section 2) |
| 2. Which steps carry `route: waiting`, and what does that label stop while it is on? | Answered from "Which steps wait" and "The end of the task" | A step with an earlier open step, and the parent as its own last box; no crew is given it, a claim is refused, the merger does not merge its merge request | under 1 min | ok (right: matches design section 3, "The lock" in its three places and at the merge) |
| 3. How do you make a step that only you can do, and where do you see it when it is your turn? | Answered from "The task and its steps" and "Your own steps" | An ordinary issue with `crew: needs human` from the start that says what to do; in "Needs you" on the factory gateway's Overview | under 1 min | ok (right: matches design section 4; the walker was unsure whether the row shows before the step is free, design section 4 says only when free) |
| 4. How do you close one of your own steps from the factory gateway's dashboard? | Answered from "Your own steps" | "Open a chat" on the step's row in "Needs you", say what you did and ask it to close; the chat closes the issue under your login and writes a note | under 1 min | ok (right: matches design section 5, "Closes the person's own step") |
| 5. While a step's merge request is open, you want three new steps before it. In which order do you act, and what happens to that merge request? | Answered from "Changing the route while it runs" | File the three steps, put `route: waiting` on the step, post the new route; the merge request is held ("not merged: step #8 waits by its route"), is a "Needs you" row, and merges on the merger's next pass once the lock is off | under 1 min | ok (right: matches design section 9, the order of actions and "Work in flight") |
| 6. What happens to a step that a new route leaves out, and what can you do with it then? | Answered from "A step that leaves the route" | An open step no route in force names gets `route: dropped`; not taken, not merged; close it, put it back into a route, or take the label off | under 1 min | ok (right: matches design section 9, "A step that falls out of the route") |
| 7. A route you posted is refused. What changes on the task, and how do you fix it? | Answered from "A route that is refused" | Nothing changes, the route before stays in force, the answer says why; fix it with a new comment, deleting does not help | under 1 min | ok (partly: right by the page, but design sections 2 and 10 say that while the newest route is refused no lock is taken off in the task, so the task stands still; the page's "changes nothing" hides that, and the "Needs you" row for a refusal) |
| 8. Can a crew post a route that the factory follows? | Answered from "The task and its steps" | No; only you or someone in `humans`; anybody else's comment of the same form is ignored | under 1 min | ok (right: matches design section 2, "Who is believed"; the walker inferred that it gets no answer, which the design says) |
| 9. When two steps wait for the same one earlier step, what happens when it is closed? | Answered from "Which steps wait" | Both lose `route: waiting` in the same pass and both go at once | under 1 min | ok (right: matches design section 3, the example's step 11) |
| 10. When is the parent issue itself free, and how does the task end? | Answered from "The end of the task" | When it is the last box of its own route, after the steps before it are closed; you close the parent yourself | under 1 min | ok (partly: right by the page, but design section 3 says Issue Radar posts "every step of the route is done" on the parent with a "Needs you" row, that a freed parent node may be taken by a crew, and that the merge of the feature branch may close it; the page says none of these) |
| 11. Where do "blocked by" links show the order, and do they keep it? | Answered from "The end of the task" | On GitHub and GitLab's paid plans Issue Radar keeps them equal to the arrows; they show the order, the labels keep it; GitLab CE and the free plan have none | under 1 min | ok (right: matches design section 3, "The mirror on the forge"; the walker inferred that a hand-removed link comes back, which the design says) |
| What you have now | Checked the five lines against the answers | The route comment, which steps wait, own steps, a change, a dropped step and a refused route were all said from the page | under 1 min | ok |

Count: 9 right, 2 partly (questions 7 and 10), 0 wrong.

No picture was taken: a reading walk takes none, and the page's pictures come from the routes
trial `20261128-e2eeg1`.

## Page problems for the page's crew

None of these made an answer wrong. A change of wording alone does not change the Do-hash.

1. "Before you start" links to "Install, an existing repository", which is a stub ("This page is
   not written yet"). The walker had nothing to read there.
2. "A refused route changes nothing" (A route that is refused). By the design, while the newest
   route is refused no lock is taken off in that task until a newer route is accepted, and the
   refusal is also a "Needs you" row. A person who reads "changes nothing" does not learn that the
   task stands still until they fix it. The list of reasons also leaves out "the route names only
   the parent" and the forge-side reasons that can change (missing labels, the merger,
   "post it again when this is fixed").
3. "The end of the task" does not say that Issue Radar posts "every step of the route is done" on
   the parent and gives a "Needs you" row, that a freed parent node is work a crew may take, or
   that the parent may be closed by the merge of the feature branch into the default branch.
4. "The lock" (Changing the route while it runs) is used without saying it means the labels
   `route: waiting` and `route: dropped`.
5. Who puts `route: parent` on the parent, and when, is not said. The design says the chat or the
   hand-over sets it, and a route on an issue without it is not seen at all.
6. "When #9, #10 and #11 were merged, #8 lost its lock": the rule a few lines up is "closed". The
   design defines done as closed (the merger closes a step merged into a feature branch).
7. "Your step is in 'Needs you'" does not say it gets its row when it is free, not before (design
   section 4). The picture shows #4 and #7 together, which a reader may take to mean "always".
8. `crew: needs human` on a step for you (close it when done) and on a crew's question in
   `01-what-it-is` (answer it and take the label off) are two uses; the page does not join them.
9. The dropped-step picture shows #14 with `crew: needs human` next to `route: dropped`; the page
   does not say why.
10. "in place of `route: waiting`" (A step that leaves the route) leaves open what happens to a
    left-out step that was free or in work.
11. "A line the reader does not know": the page gives no list of the accepted lines, and uses
    `flowchart LR`, `classDef` and `:::human` in its example without saying they are accepted.

## Words the page uses without explaining them

The lock; a pass (Issue Radar's pass, the merger's next pass); a route in force; the reader (of a
route); an arrow that goes out of the parent; who sets `route: parent`; Masha (a person in
`humans`); "a crew's tiers take"; the "Open" button on a "Needs you" row; `classDef` and a colour
class; mermaid and flowchart; release checklist; Issue Radar (page 01 says "the app Issue Radar
EE").

## The walker's answers, verbatim

1. **Route comment** (from "The route comment"). The first line must be exactly `<!-- factory-route -->`. Under it you may put any words for people, then exactly one `mermaid` block. Every box in the diagram starts with `#` and an issue number, and the rest of the box is for people. `A --> B` means B comes after A, and `&` joins several boxes. You write the block's fence with three backticks; the page shows tildes only so the example fits inside its own block. The `:::human` colour class is for people only, and nothing reads it.
   - **Unsure:** The page does not list which lines the reader accepts. "A line the reader does not know" gets the route refused, but the example also uses `flowchart LR`, `classDef` and a box with no arrow into it (`cr[...]`). I had to infer that those are allowed. I also inferred that a box with no arrows at all is allowed, and that the parent may be a box.

2. **`route: waiting`** (from "Which steps wait" and "The end of the task"). A step carries the label while it has an earlier step in the route that is still open. The parent carries it too when it is the last box of its own route. You can also put it on by hand, as Masha did on #8. While the label is on, no crew is given the step, a crew that tries to take it is refused, and the merger does not merge its merge request. Issue Radar takes the label off once every earlier step is closed.
   - **Unsure:** The page also calls this "the lock" without saying that the lock and the label are the same thing. It does not say whether Issue Radar also removes a label you put on by hand. The #8 example implies it does.

3. **Your own steps** (from "The task and its steps" and "Your own steps"). You file an ordinary issue in the same repository. It carries `crew: needs human` from the start and says what to do. You do the work and close it. You see it in "Needs you" on the factory gateway's Overview.
   - **Unsure:** The page does not say whether the triager still gives such an issue a tier. It also does not say whether a step for you appears in "Needs you" while it still waits, or only once it is free. The picture shows #4 and #7 there together, and #4 waited for #3 at some point.
   - Page 01 uses `crew: needs human` for a crew's question, which you answer and then remove the label. Here you close the issue instead, and the page does not reconcile the two uses.

4. **Closing your step from the dashboard** (from "Your own steps"). In "Needs you", choose "Open a chat" on the step's row. Tell the chat what you did and ask it to close the step. The chat acts on the code host under your login, closes the issue and writes a short note on it. You can ask it questions first; Masha asked what the format decides before closing #4.
   - **Unsure:** The page does not say whether the chat ever refuses to close, for example when the step still waits.

5. **Three new steps before a step with an open merge request** (from "Changing the route while it runs"). Act in this order:
   1. File the three new steps.
   2. Put `route: waiting` on the step that must now wait (#8 in the example).
   3. Post a new route comment that adds `#9 & #10 & #11 --> #8`.

   The order matters because the old route says #8 is free until the new route is read. The merge request is held: the merger does not merge it while the lock is on, even if it was approved. The merger notes "not merged: step #8 waits by its route", and the held merge request also shows up as a row in "Needs you". Once the new steps are done, the lock comes off and the merger merges it on its next pass. No work is thrown away.
   - **Unsure:** The example says "when #9, #10 and #11 were merged", while the rule says the earlier steps must be *closed*. I read those as the same thing. The page does not say what you do about the held row in "Needs you", if anything.

6. **A step the new route leaves out** (from "A step that leaves the route"). If the step is open, the old route had it, and no other route names it, it gets `route: dropped` in place of `route: waiting`. While that label is on, no crew takes the step and its merge request is not merged. You can then close the issue, put the step back into a route, or take the label off by hand, which makes it an ordinary issue. Issue Radar's answer says "left out #N".
   - **Unsure:** "In place of `route: waiting`" leaves open what happens to a step that was already free, or already in work, when it is left out. The picture of #14 also shows `crew: needs human`, and the page does not explain why.

7. **A refused route** (from "A route that is refused"). Nothing changes on the task. The route before it stays in force, and Issue Radar's answer says why it refused. The reasons come from the text (an unknown line, no diagram or more than one, a box without `#` and a number, two boxes for one issue, arrows that come back to an earlier step) or from the code host (an issue that does not exist, a box that names a merge request, an arrow that goes out of the parent, a cycle with another route in force). You fix it by posting a new, corrected comment. Deleting the bad comment does not help.
   - **Unsure:** The page does not say what "in force" means when there was no earlier route, and I assumed nothing applies. It does not explain "an arrow goes out of the parent", though the end of the page suggests the parent may only be a last box. I also assumed the new comment must hold the whole route, not just the fix.

8. **A crew's route** (from "The task and its steps"). No. Only you, or someone in `humans`, can write a route the factory follows. A comment of the same form by anybody else, a crew included, is ignored.
   - **Unsure:** The page does not say whether an ignored route gets any answer from Issue Radar. "Without one, the route has not been read yet" suggests it gets none.

9. **Two steps waiting for one** (from "Which steps wait"). When that earlier step is closed, both lose `route: waiting` in the same pass and both go at once. In the example, Masha closed #4, #5 and #6 were freed together, and "the crew opened a merge request for each".
   - **Unsure:** The page does not say whether one crew or two crews took them, or whether running them in parallel needs more than one crew.

10. **The parent** (from "The end of the task"). The parent may be the last box of its own route, with no arrow out of it. It then waits like a step and is freed when the steps before it are closed. In the run, #2 lost `route: waiting` about two minutes after #8 closed. The task ends when you close the parent yourself, as Masha closed #2. `route: parent` stays on it.
    - **Unsure:** The page does not say when the parent is free if it is not in its own route, or whether anything happens if you never close it.

11. **"Blocked by" links** (from "The end of the task"). They exist on GitHub and on GitLab's paid plans. Issue Radar keeps them equal to the route's arrows, so each step shows which steps block it. They show the order but do not keep it; the labels keep it. GitLab Community Edition and GitLab's free plan have no such links, so there the labels and Issue Radar's answers are the whole record.
    - **Unsure:** The page does not say what happens if someone edits the links by hand. "Keeps them equal" suggests Issue Radar overwrites them.

**Unsure points**
- The page's "Before you start" links to "Install, an existing repository" (docs/guide/04-existing-repository/README.md), which is a stub: "This page is not written yet."
- The page never says who puts `route: parent` on the parent, or when.
- "The lock" is used as if it were the same as `route: waiting`, but the page never says so.
- The page does not say how often Issue Radar reads routes. It gives "within about a minute" and "about two minutes" as examples, not as a promise.
- "Merged" and "closed" are used for the same condition (questions 5 and 10).
- `crew: needs human` means two things across the pages: a step for you here, and a crew's question in docs/guide/01-what-it-is/README.md.
- The page does not say whether a step for you shows in "Needs you" while it still waits.
- The page names no full list of the lines the route reader accepts.

**Unexplained words**
- the lock
- a pass (Issue Radar's pass, the merger's next pass)
- in force (a route in force)
- the reader (as in "a line the reader does not know")
- an arrow that "goes out of the parent"
- `route: parent` (who sets it)
- Masha (taken as a person in `humans`, never said)
- "a crew's tiers take"
- the "Open" button on a "Needs you" row
- `classDef` / colour class
- mermaid / flowchart
- release checklist
- the picture source lines' "trial" and "bundle"
- Issue Radar (page 01 gives only "the app Issue Radar EE")