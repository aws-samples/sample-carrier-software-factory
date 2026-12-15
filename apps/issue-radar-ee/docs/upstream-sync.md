# Syncing with upstream Issue Radar

`issue-radar-ee` started as a copy of Kiro Crew's built-in Issue Radar. Its code
lives in this repo and is edited here like any other code. Upstream keeps fixing
and extending Issue Radar, and we take those changes in from time to time.

`UPSTREAM` holds the Kiro Crew commit this repo was last synced with.

## Stage 1: the script

```bash
git -C <Kiro Crew clone> fetch origin main
git switch -c sync/<short sha>
bash sync-upstream.sh <Kiro Crew clone> origin/main
```

For each file the app shares with upstream it merges three versions: upstream at
`UPSTREAM`, upstream at the new commit (both renamed into `issue-radar-ee`), and
our file. A file upstream did not change is not touched. EE-only files are left
alone. The result goes to `SYNC-REPORT.md`:

- no conflicts: the script writes the new commit to `UPSTREAM`;
- conflicts: the files keep `<<<<<<< ours` / `>>>>>>> upstream` markers,
  `UPSTREAM` is unchanged and the script exits 1.

It never commits.

## Stage 2: the agent

Instructions for the agent that finishes a sync. Read `SYNC-REPORT.md` first.

**Resolve each conflict.** For every file marked CONFLICT:

1. Find what upstream changed:
   `git -C <Kiro Crew clone> log --oneline <UPSTREAM>..<new> -- <upstream path>`.
   Upstream paths: `src/kirocrew_ee/issue_radar/X` is
   `src/kiro_crew/apps/builtins/issue_radar/X`; `ui/issue-radar-ee/X` is
   `website/src/apps/issue-radar/X`; `tests/up/X` and `tests/core-coupled/X` are
   `test/X`; `tests/up/ee_X` is `test/X`; `tests/inpkg/X` is
   `src/kiro_crew/apps/builtins/issue_radar/tests/X`.
2. Find why our side differs: `git log -p -- <our path>` in this repo, and the
   EE requirement it serves (`docs/modules/`).
3. Keep both intents. Our behaviour stays (roles, Redmine, multi-repo, scope,
   merger, `app_request` ledger tools, acting-as, wake). Upstream's fixes and new
   features come in. When they truly contradict, keep ours and write the reason
   in the report.
4. Write names the way this repo does: `kirocrew_ee.issue_radar`,
   `issue-radar-ee`, `/api/apps/issue-radar-ee`.

Also handle the report's other lines: "deleted upstream but changed here" (keep
ours only if our change still makes sense without the rest of upstream's
change), "added upstream, and we already have a different file" (merge by hand).

**Check that nothing else is left.** `git grep -n '^<<<<<<< \|^>>>>>>> '` is empty.

**Run the tests** on a Kiro Crew checkout at the new commit with
`core-patches/` applied (until #17015 is merged), see `docs/dev-and-test.md`:
`bash run-tests.sh <checkout>`, and the UI tests (`docs/modules/ui.md`).
A failure in a test upstream changed is fixed in our code, not by editing the
test, unless the test pins upstream behaviour we changed on purpose; then adapt
the test and say so in the report.

**Finish.** Write the new commit to `UPSTREAM`. Add to `SYNC-REPORT.md`: what came
in from upstream (one line per notable commit), every conflict and how it was
resolved, every test changed and why, test counts. Commit as
`sync: upstream <short sha>` and open an MR with the report as its description.
Delete `SYNC-REPORT.md` in the same MR once it is reviewed, or keep it only in
the MR description.

Do not change anything unrelated to the sync in the same MR.
