Page: docs/guide/05-a-day/README.md
Do-hash: 3f69cbc2015db41e60fafef8839d75dc737053e1916cbfad42de0bc321157f07
Bundle: 40f9a33445d9 (carrier from that commit of the default branch, not a release)
Trial: 20261128-fornax7
Result: reached "What you have now"

The walk of #478's stage 2, on 2026-11-28 from 19:20 to 19:50 UTC, on the factory that stage 1's
second walk installed. That factory is on the first stand machine as the trial user `ee-trial`
(home `~/kirocrew-factory`, port 5490). Its repository is `ee-probe/trial-20261128-fornax7b`, on
the stand's GitLab (Community Edition): automerge off in every tier, the triager and the merger on,
crew Alpha running. The tester played the person: the person's acts on the code host with
`trial-person.sh` (`ee-operator`, the only login in `humans`), the dashboard with the kit's
`trial-browser.py` through a tunnel.

The page walked is the draft of !357 (`crew/superman/issue-283`), with two sentences changed after
the walk to what the walk saw. Neither is in a **Do** line, so the Do-hash is the one walked:
step 2's example now reads `**Triage: tier::2 (Addition).**` and `Decision: none`, as the
triager wrote them. Step 4's row under **Approve** is now described by what it shows, in place
of the title "Waits for your approval", which the row did not carry.

| Step | What you did | What you saw | How long | Verdict |
|---|---|---|---|---|
| 1 | Filed #5 "README: say how to stop the page after npm start", no label: today, what should happen, how to tell | The issue with no label at once; on Issue Radar EE's issue list right after | under 1 min | ok |
| 2 | Read the triager's comment | `tier::2` and one comment by the triager's bot account: "**Triage: tier::2 (Addition).** ... Decision: none" | 1 min | ok |
| 3 | Watched; opened the crew's merge request | `crew: in progress` and Alpha's MR !7 into `main`; pipeline green; "AI review, `gpt-5.6-terra`: PASS" and "AI review, `claude-sonnet-5.5`: PASS"; the merger's note "not merged at `66a405aa`: T2 (Addition) is not merged alone: a person approves the merge request" | 2 min to the MR, 23 min to the merger's note | ok |
| 4 | On the code host: read !7, approved | Before: under **Needs you**, **Approve 2**, the row of !7 (closes #5, Crew Alpha, tier 2, checks passed, both reviews approve, **Approve**), and **In progress 1**, "1 waits for approval". After: the merger's note "merged `66a405aa` into `main`. T2: #5 is T2 ...", #5 closed | 1 min after the approval | ok |
| 5 | No row under **Answer**: no crew asked | Skipped, as the page says | 0 | ok |
| 6 | Factory Costs, **Refresh** | **Spent today** `$3.32`; **Cost per issue** with "#5 README: say how to stop the page after npm start · T2 · merged · $0.21 · 10.5 credits · !7" | under 1 min | ok |

At "What you have now": #5 filed, sorted, worked by a crew and merged; the places where the
factory waits for the person (the merger's note, **Needs you**); the day's cost per issue on
Factory Costs. The daily digest was not asked for.

Pictures on the page:
- `costs.png` (Factory Costs) is from the walk.
- `radar-in-work.png` was taken again on 2026-11-30 at 05:19 UTC, and `needs-you.png` at 05:22
  UTC, as the owner asked on !535. The walk's pictures carried two notices across their tops. One was
  "The repository ee-probe/trial-20261128-fornax7b is not connected here; this is the same page
  in the active repository": the gateway the pictures were opened on did not have that
  repository connected at that moment. The walk's notes do not say which gateway the kit opened,
  so they cannot tell whether the kit or the product picked it. The other was the release-channel notice that named the
  installer's code host. The new pictures were taken on the gateway that serves the repository,
  which since page 6's move runs on the stand's second machine (stand build `30b191e04932`). They
  show test issue #19, "README: say which browsers the page was tried in", filed for them: its
  page in the list with `crew: in progress` and `tier::2`, and then its merge request !20 under
  **Needs you**, **Approve**, with "checks passed", both reviews and the button **Approve**
  (approved after the picture; it merged).
- Neither picture has the "not connected here" notice. That `needs-you.png` still had one line at
  the top: "Could not read the release channel ...", the stand's own channel on that repository's
  binding.
- `needs-you.png` and `mr-reviews.png` were taken again on 2026-11-30 at 11:57 UTC, on v0.3.0, as
  the owner asked on !535. They come from the factory gateway of page 8's walk on the stand's
  first machine, which page 8's walk had just upgraded to v0.3.0, with crew Alpha and repository
  `ee-probe/trial-20261128-fornax7e`. Its release channel answers: the stand's code host is not
  the installer's, so its binding reads a copy of the real v0.3.0 channel index served on the
  stand machine, and the Overview says "No newer version is out. This gateway runs v0.3.0." Test
  issue #2, "Spaces around the number show nothing", was filed for them. `needs-you.png` shows its
  merge request !5 under **Needs you**, **Approve**, with "closes #2", Crew Alpha, `tier 2`,
  "checks passed", both reviews' approve and the button **Approve**. `mr-reviews.png` shows !5's
  two AI review comments in their new form (#505, #520), both PASS, and the merger's note that
  `T2` waits for a person's approval.

They show the repository paths `ee-probe/trial-20261128-fornax7b` and
`ee-probe/trial-20261128-fornax7e`, the crew name Alpha, and the bot accounts' names.
