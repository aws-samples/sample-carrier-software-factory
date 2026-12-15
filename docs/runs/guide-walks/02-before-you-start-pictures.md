# Pictures of "Before you start"

Real screenshots of running factory gateways, copied unchanged (no cropping, nothing drawn, not
re-encoded), in `docs/guide/02-before-you-start/`. All six are placed on the page
(`docs/guide/02-before-you-start/README.md`), each next to the sentence it shows. This record of
where they come from is kept here, with the walk reports, because it names the stand: the bundle
leaves `docs/runs/guide-walks/` out (`tools/build_bundle.py`, `NOT_SHIPPED_RUNS`).

All were taken with headless Chromium of Playwright, light theme, on stand machine B (Amazon
Linux 2023, user `ec2-user`), with Kiro Crew 0.12.1 and Issue Radar EE 0.1.0, against the
stand's GitLab (Community Edition). No picture shows a clock of its own, except the stop line of
`overview-factory-stopped.png`. The reports of both runs are outside the repository, with the
owner.

## The two runs

**Run W, the walk of guide page 3** (2026-11-22, report: folder `ir-ee-guide-walk-03`, file
`report.md`; trial `20261122-1`).

- Commit of the gateway: `af95307423826875f3cbde4de07f55d4fb20e42d`, the head of
  `crew/factoryai/issue-267` (merge request !319). The bundle was built from a local pin commit
  `2783a3fcd00d` that changes only `ee.lock`.
- Factory gateway: a fresh one, installed in the run with `install.sh factory`, port 5516.
- Repository: the empty project `ee-probe/trial-20261122-1`, made for the trial.
- To take them again: install a factory gateway and open its Setup page before any repository
  is bound (`setup-fresh-gateway.png`); connect a repository in the dialog "Connect a
  repository", choose **Create the accounts for me** and add one crew (`accounts-made.png`);
  finish go-live and open Setup again (`setup-steps-green.png`).

**Run S, the screenshot run for the daily video** (2026-11-22, index: folder
`ir-ee-shots-1122`, file `index.md`, in Russian).

- Commit of the gateway: `37677dc6f8dc1c217995b2d70b80821c67b34ddd`, the head of `beta/v0.2` at
  2026-11-21 23:29 UTC (local pin commit `e2d5fa0b9d4c`, only `ee.lock`).
- Factory gateway: home `/home/ec2-user/kirocrew-factory`, port 5490, window 1440x900.
- Repository: `ee-probe/calc-inst-1121`, with the factory turned on and one issue merged.
- To take them again: on a working factory gateway, choose **Verify the repository** in step 7
  of Setup (`setup-check-every-role.png`); choose **Stop** on the Overview
  (`overview-factory-stopped.png`), then **Resume** (`overview-factory-running.png`).

## The pictures

### `setup-fresh-gateway.png`

- Shows: the Setup page ("Set up Issue Radar EE") of a factory gateway right after the install:
  step "1. Check this gateway" with "No repository is bound yet", "The triager is off on this
  gateway", "The merger is off on this gateway", and the block "This gateway" with Stop, Hard
  stop and the empty boxes "Triager runs here" and "Merger runs here".
- Source: run W, `01-factory-setup.png` (`pictures/factory-setup.png`); taken between 03:10 and
  03:17 UTC on 2026-11-22 (the run's table); 100 839 bytes.
- Names visible: none (versions only: Kiro Crew 0.12.1, app 0.1.0, git 2.50.1).

### `accounts-made.png`

- Shows: the repository's block "Finish setting up this repository, 3 of 7 done" on the page
  where the accounts are made: "Your account: Your access token is saved", "Accounts for
  automation, triager and merger: Created today at 03:40 and stored on this machine", "Crews:
  builder", and the lines still open: Access check, Who approves merges, Merging after approval,
  The factory in this repository. No key or token value is on it.
- Source: run W, `05-start-accounts.png` (`pictures/start-accounts.png`); about 03:50 UTC on
  2026-11-22 (the run's notes); 65 097 bytes; 1008x726, the block alone, as the run's tool
  saved it.
- Names visible: accounts `ee-automation`, `ee-triager`, `ee-merger`; the crew `builder`.

### `setup-steps-green.png`

- Shows: the Setup page after go-live: step 1 with the one yellow line this stand always has
  ("This code host has no approval rules (GitLab Free / Community Edition)"), "Triager runs
  here" and "Merger runs here" ticked, and steps "2. Install the shims" and "3. Add the code
  host" with green marks.
- Source: run W, `06-setup-green.png` (`pictures/setup-green.png`); between 05:26 and 05:37 UTC
  on 2026-11-22 (after the run's take-preview, before the file reached the run's folder);
  100 034 bytes.
- Names visible: the path `/home/ec2-user/.issue-radar-ee/gw/23a93f1821f7/bin` (the user
  `ec2-user`).

### `setup-check-every-role.png`

- Shows: the lower part of the Setup page, step "7. Verify", after **Verify the repository**:
  the green line "Every role checks out" and the table of roles (operator, automation, triager,
  merger) with the account each acts as, its access and its token's expiry date; above it the
  crews Alpha and Triage with "set" and an expiry date. No token value is on it.
- Source: run S, `08b-setup-verify-green.png`; 2026-11-22 00:34 UTC (the file's time);
  116 975 bytes.
- Names visible: accounts `ee-operator`, `ee-seed-automation`
  (`group_46_bot_4b10449cf4a0c03434870bef39c08ef1`), `ee-seed-triager`
  (`group_46_bot_3cee4303d6adc17502dbdc26878f0bcf`), `ee-seed-merger`
  (`group_46_bot_16f4b35eeaa155a8caa483aa78f06461`); token names `ci-crew-alpha`, `ci-triager`;
  crews `Alpha`, `Triage`. The bot names are user names of the stand's GitLab, not keys.

### `overview-factory-stopped.png`

- Shows: the Overview with the factory stopped: the yellow line "The factory is stopped on
  this gateway by ec2-user via dashboard at Nov 22, 2026, 12:26 AM." and the button Resume.
- Source: run S, `04a-stopped-overview.png`; 2026-11-22 00:27 UTC (the file's time; the line on
  the picture says 12:26 AM, UTC); 96 542 bytes.
- Names visible: repository `ee-probe/calc-inst-1121`; the user `ec2-user`.
- Note: the load badge at the top reads "Critical" (two gateways ran on an 8 GB machine).

### `overview-factory-running.png`

- Shows: the same Overview after Resume: no stop line, the buttons Stop and Hard stop back in
  the top right corner.
- Source: run S, `04c-resumed-overview.png`; 2026-11-22 00:28 UTC (the file's time);
  92 102 bytes.
- Names visible: repository `ee-probe/calc-inst-1121`.
- Note: the load badge reads "Critical", as above.

## Not here

- The dialog "Connect a repository" and the button **Create the accounts for me** themselves:
  no run saved a picture of them. `accounts-made.png` is the page right after them.
- The code host's side (the accounts on GitLab's members page, the CI/CD variables): the
  stand's accounts have no web sign-in.
- Anything of GitHub: both runs were on GitLab.
