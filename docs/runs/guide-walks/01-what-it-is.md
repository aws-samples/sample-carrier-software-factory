Page: docs/guide/01-what-it-is/README.md
Do-hash: 74431986c18625d587bbff065b532aac4c6f31df6d6809c8b8cdca78ff001f8a
Bundle: none (a reading page; no bundle ran)
Trial: reading-walk-01-20261122
Result: reached "What you have now"

The reading walk of `docs/designs/guide.md`, section 6, at `825d408e` of `crew/bode/issue-279`,
on 2026-11-22. The walker was a fresh agent with the page, `walker.md` and the questions without
their answers; the page links to no other page. No machine and no stand: the page has no box and
no command. The operator compared each answer with the answers in !334, with the page, with
`factory/schema.md` ("humans", "triager", "tiers") and with the "Terms" of
`skills/kirocrew-factory/SKILL.md`.

## The questions

Questions 1 to 7 are the seven of !334. Questions 8 to 10 are the page's own promise ("who does
what in a factory and which changes merge by themselves and which wait for you").

| Step | What you did | What you saw | How long | Verdict |
|---|---|---|---|---|
| 1. Which tiers can merge without you? | Answered from "The tiers" | T1 and T2, each only once automatic merging is turned on for it; it starts off. T3 to T5 never. A gate path waits in every tier | under 1 min | ok |
| 2. What does the triager do? | Answered from "Who is who" and step 2 | Reads each new issue, gives it a tier label `tier::1` to `tier::5`, writes a comment that says why | under 1 min | ok |
| 3. Who opens the merge request, and who merges it? | Answered from "Who is who" | A crew opens it and never merges; the merger merges once the checks passed and, where the tier asks, a person in `humans` approved | under 1 min | ok |
| 4. What is the factory gateway, and what of your own gateway changes? | Answered from "Who is who" | A separate copy of Kiro Crew on the machine with its own home, port and dashboard, running Issue Radar EE with the crews, the triager and the merger; nothing of the own gateway changes | under 1 min | ok |
| 5. What does T5 cover, and does every factory have it? | Answered from "The tiers" | Changes to `factory.yml`, the merger, the reviews or the triage; only a repository that holds its own factory rules has it; it always waits; the replay check where `factory.yml` turns it on | under 1 min | ok |
| 6. What does `crew: needs human` mean, and what do you do? | Answered from step 6 | The crew asks a question on the issue; the person answers there and removes the label | under 1 min | ok |
| 7. Which tier needs a full design, and when is it written? | Answered from "The tiers" | T4; only when the person asks | under 1 min | ok |
| 8. Who each part is and what it does | Answered from "Who is who" | The person, the own gateway, the factory gateway, the crews, the triager, the merger and the code host, each as the page and the skill's "Terms" have it | 1 min | ok |
| 9. The way of one issue from open to merged | Answered from "The way of one issue" | The eight steps in the page's order, from the issue to the merge and the closed issue | 1 min | ok |
| 10. T1 to T5: merges alone or waits | Answered from "The tiers" | T1 waits until automatic merging is on, then merges alone; T2 waits for one approval, automatic merging may be turned on; T3, T4 and T5 always wait | 1 min | ok |
| What you have now | Checked the three lines against the answers | The words, the way of one issue and each tier's "merges alone or waits" were all said from the page | under 1 min | ok |

No picture was taken: the page has none.

## What the walker could answer only by reading between the lines

None of these made an answer wrong. They are for the next change of the page's wording; a change
of wording alone does not change the Do-hash.

1. "You may turn on automatic merging for T2 too." The page does not say that T2 then merges
   alone, or that it starts off; the walker read both from "too".
2. "or a fix with nothing left to decide" (T2) next to "T1, a fix": a fix that brings the code
   back to its documentation fits both. `factory/schema.md` tells them apart by "a fix with no
   doc line".
3. "For a tier with a design (T3 and up), a design is written first" next to T4's "written only
   when you ask" and T5, which names no design. Who writes the design is not said.
4. "the work waits until you hand it over" (step 3) next to "you approve the design" (T3): one
   act or two.
5. "the last merge request, from the design's branch into the main branch" (T3): the way of one
   issue has one merge request, from the crew's own branch.
6. "a repository that holds its own factory rules": every repository has `factory.yml` at its
   root, by "The factory's rules".
7. "Waits for you" in the tiers next to "a person in `humans`" in the steps: with several
   logins in `humans`, another person's approval merges it.
8. "A factory is agents that ... merge the ones that passed their checks": every tier starts
   by waiting for a person, and the merger is "the part of the factory gateway", not an agent.

## Words the page uses without explaining them

Kiro Crew; gateway; Issue Radar EE and "the app"; home and port (of a gateway); agent; "acts as
you"; the code host's checks; the two AI reviews; a design, a short design, a full design; "hand
it over"; the design's branch; automatic merging and where it is turned on; "calls T1 right";
"replays the factory's past work"; "the installer's" and "the install pages"; that T1 is the
label `tier::1`; "anyone who may"; "Work in:" in the first line.

The walker's answers in full are with the operator, outside the repository.
