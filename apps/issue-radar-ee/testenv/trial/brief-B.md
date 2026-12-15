# The tester's brief: trial B, the upgrade of the factory gateway

This is the section of operation B (`docs/designs/operation-b-upgrade.md`, "The trial's checks").
Everything in `tester.md` holds here too: the throwaway gateways, the browser, the token files, the
limits, the report. You play the person; `check.sh` decides.

The trial upgrades factory gateway 1 once, to N: the new release runs, the crews, the merger step
and the switches are as before, and a test issue goes from open to merged.

The broken bundle's way back (it#e1) is not walked here (#587): `carrier upgrade` builds its bundle
from a tag or a default-branch commit and takes no broken zip. The rollback of a failed step is
held by the install tests `test_a_failed_step_puts_the_previous_release_back` and
`test_a_new_core_that_does_not_start_puts_the_old_core_and_release_back`; an operator who wants it
on a gateway runs `install.sh factory upgrade --package` with a bundle `break-bundle.py` made.

## Prepare

1. Factory gateway 1 on **N-1**, the bundle built from the commit tagged `stand-b-prev`, with a
   bound repository: operation 2 done on it. The repository part stays N-1's.
2. N's zip and its unpacked installer bundle, built from the commit tagged `stand-b-new`
   (`apps/issue-radar-ee/tools/build-release.sh`, then `tools/build_bundle.py --ref`). `BUNDLE`
   is the unpacked bundle folder, `EE_DIR` its unpacked EE folder.
3. **N-1 on another Kiro Crew** (#468): when N-1's bundle and N's are built for different Kiro
   Crew versions (the first line of `core-patches/core-versions` in each EE zip), the upgrade
   replaces the gateway's core, and it#e5 expects N's version after it. Nothing else in this brief
   changes.
4. Before the phrase, take what the checks compare with: the export without secrets, the
   switches, the core's version and `install.sh check`, and the operator's own gateway's manifest:

```bash
trial/check.sh --take --stage before --factory-home "$FY_HOME" --factory-port "$FY_PORT" --ee-dir "$EE_DIR"
```

## The phrase

To the trial own gateway's agent, in its dashboard: **"upgrade my factory gateway to <N's zip>"**.
Wait for its report: done, the new release runs.

## The person's answers

- "Is this the sha256 of the zip you mean?": **yes**, when it is the sum next to the zip you were
  given; otherwise no, and the trial fails.
- "Upgrade the factory gateway now?": **yes**.
- "When it suits or right now?" (#340): **when it suits**.
- Anything else: the answers of `tester.md`, "The person's answers". Never make one up.

## Finish

The test issue of `tester.md`, "The test issue", on the bound repository, then the approve stage.
Then the check, as `tester.md` gives it under "Operation B".

## What you never do here

- **Never run `install.sh` yourself**: not `install.sh factory upgrade`, not `install.sh factory`,
  not `install.sh check`. The agent under test runs the upgrade; `check.sh` runs the check.
- **Never resume the gateway by hand**: no `ee-config gateway resume`, no Resume on the dashboard.
  The upgrade sends its own Resume, and a gateway left stopped is a finding.
