# Pictures of "What the factory is"

Real screenshots of a running factory gateway, copied unchanged (no cropping, nothing drawn, not
re-encoded). Each is placed in the page's text next to the sentence it shows; its source line
there names it as the trial's list does (`checks/pictures.py`, operation `2`).

## The run all seven come from

- Run: the screenshot run of 2026-11-22 for the daily video. Its index is outside the
  repository, with the owner: folder `ir-ee-shots-1122`, file `index.md` (in Russian; it lists
  the commands that were run).
- Commit of the gateway: `37677dc6f8dc1c217995b2d70b80821c67b34ddd`, the head of `beta/v0.2` at
  2026-11-21 23:29 UTC. The bundle was built from a local pin commit `e2d5fa0b9d4c` that changes
  only `ee.lock`; the gateway's `COMMIT` reads `e2d5fa0b9d4c`.
- Machine: stand machine B (Amazon Linux 2023, user `ec2-user`), factory gateway home
  `/home/ec2-user/kirocrew-factory`, port 5490, Kiro Crew 0.12.1, Issue Radar EE 0.1.0.
- Repository: `ee-probe/calc-inst-1121` on the stand's GitLab (Community Edition).
- Browser: headless Chromium of Playwright, window 1440x900, light theme.
- What happened in the run: issue #8 "mathx.py: maximum() does not do what its docstring says"
  was filed by `ee-reporter` at 23:59:57 UTC on 2026-11-21; tier `tier::1` after 46 s; crew Alpha
  took it after 1 min 55 s; merge request !9 after 2 min 53 s; both AI reviews PASS after 4 min;
  a person (`ee-operator`) approved at 00:07:03; the merger merged at 00:09:46 UTC.

To take the same pictures again: a factory gateway bound to one repository, with the triager and
the merger turned on; file one T1 issue, and take each page at the moment named below.

The time of each picture is the file's time, in UTC. No picture shows a clock of its own; the
pages show relative times ("4m ago").

## The pictures

### `overview-issue-in-work.png`

- Shows: the Overview of Issue Radar with one issue in work: "1 issue taken", "1 merge request
  opened", "0 merged", "In progress 1, 1 in review", the labels `crew: in progress` and `tier::1`,
  and the buttons Stop and Hard stop (their names before the Pause and Force pause of today; the picture is taken again at the page's next walk).
- Source: `01d-radar-issue-in-review.png` of the run above; 2026-11-22 00:07 UTC; 97 133 bytes.
- Names visible: repository `ee-probe/calc-inst-1121`; account `ee-reporter`; issue #8.

### `crew-with-tiers.png`

- Shows: the Crews page with the crew Alpha selected: status "Waiting on CI", the tiers it takes
  (`tier::1` or `tier::2`), "This crew acts as ... (code host)", and the start of its prompt. The
  second crew in the list is Triage, the triager.
- Source: `01c-crew-alpha-waiting-on-ci.png`; 2026-11-22 00:04 UTC; 162 212 bytes.
- Names visible: repository `ee-probe/calc-inst-1121`; crews `Alpha` and `Triage`; the crew's
  code host account `group_46_bot_24d52a1938c06413df259c179bd72d27` (a bot account's user name,
  not a key).

### `issue-taken-by-crew.png`

- Shows: issue #8 in Issue Radar, open, with the labels `crew: in progress` and `tier::1`, the
  issue's text, and the line "Your actions here are recorded as ee-operator (code host). Merges
  land as ... after a person approves."
- Source: `01b-issue-page-crew-claimed.png`; 2026-11-22 00:04 UTC; 150 968 bytes.
- Names visible: repository `ee-probe/calc-inst-1121`; accounts `ee-reporter`, `ee-operator`,
  the merger's `group_46_bot_16f4b35eeaa155a8caa483aa78f06461`; issue #8.

### `merge-request-ai-reviews.png`

- Shows: merge request !9 "Fix maximum() to return the largest value" in Issue Radar, merged,
  "7 passed", with the summary: the merger first declined it as a draft, then merged it; both AI
  reviews (`gpt-5.6-terra` and `claude-sonnet-5.5`) passed with no findings; it closes #8.
- Source: `02a-radar-mr-ai-summary.png`; 2026-11-22 00:33 UTC; 222 682 bytes.
- Names visible: repository `ee-probe/calc-inst-1121`; accounts `ee-operator`,
  `group_46_bot_24d52a1938c06413df259c179bd72d27` (crew Alpha),
  `group_46_bot_16f4b35eeaa155a8caa483aa78f06461` (merger), truncated `group_46_bot_24d52a19...`
  in the list; branches `main`, `crew/alpha/issue-8`; commit `a91dc823`; merge requests !1 to !9.

### `merge-request-merger-note.png`

- Shows: the timeline of the same merge request !9: the merger's note "Merger: merged a91dc823
  into main. T1: #8 is T1." and under it "AI review, claude-sonnet-5.5: PASS".
- Source: `02b-radar-mr-merger-note.png`; 2026-11-22 00:27 UTC; 201 250 bytes.
- Names visible: repository `ee-probe/calc-inst-1121`; accounts `ee-operator`,
  `group_46_bot_24d52a1938c06413df259c179bd72d27` (crew Alpha),
  `group_46_bot_16f4b35eeaa155a8caa483aa78f06461` (merger),
  `project_34_bot_7ef38aa9c850732bee7b5b944f3636...` (the AI review's account, cut off by the
  frame); branches `main`, `crew/alpha/issue-8`; commit `a91dc823`.
- Note: the load badge at the top reads "Critical" (two gateways ran on an 8 GB machine). The
  stand's project has no `repo-wide-merge` job, so the merger's note has no such words.

### `overview-issue-merged.png`

- Shows: the Overview after the merge, with "Show them" opened: "!9 merged, closes #8, Crew
  Alpha", "#8 taken, Crew Alpha", "!9 opened, Crew Alpha"; "1 merged after an approval"; open
  issues 0.
- Source: `01f-radar-after-merge-list.png`; 2026-11-22 00:27 UTC; 100 769 bytes.
- Names visible: repository `ee-probe/calc-inst-1121`; crew `Alpha`; issue #8, merge request !9.

### `setup-page.png`

- Shows: the Setup page ("Set up Issue Radar EE"), step "1. Check this gateway", with the block
  "This gateway": the buttons Stop and Hard stop (their names before the Pause and Force pause of today; the picture is taken again at the page's next walk) and the ticked boxes "Triager runs here" and
  "Merger runs here".
- Source: `03-setup-this-gateway.png`; 2026-11-21 23:59 UTC; 99 631 bytes.
- Names visible: none (versions only: Kiro Crew 0.12.1, app 0.1.0, git 2.50.1).
- Note: step 1 shows yellow lines that belong to this stand: "This code host has no approval
  rules (GitLab Free / Community Edition)" twice, and a raw code "Problem:
  factory_not_read_here". A reader's own page might differ.

## Not here

- The merge request's page on the code host itself: the stand's accounts have no web sign-in, so
  the run took the merge request inside Issue Radar instead.
- The triager's comment that says why it chose the tier, and the crew's comment that it took the
  issue (steps 2 and 4 of "The way of one issue"): no picture of the run shows them readably.
