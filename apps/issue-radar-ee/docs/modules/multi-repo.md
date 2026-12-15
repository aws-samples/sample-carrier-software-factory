# Multi-repo

One issue whose work spans several repositories.

## Upstream

A crew is bound to one repository. Multi-repo exists upstream only for chat sessions (context and search), and none of it is merged: [#21690](https://github.com/kirodotdev/KiroCrew/pull/21690) (project folder with several repos) closed 2026-10-17, author keeps it locally; [#11678](https://github.com/kirodotdev/KiroCrew/pull/11678) (thin Project) and [#3987](https://github.com/kirodotdev/KiroCrew/pull/3987) (find repos below the project folder) open. As of 2026-11-06 there is no mechanism to run one task across several repos.

## EE

Works only with a separate tracker (`tracker.md`).
- A Redmine issue has a field `Repos`. The issue appears in the list of each listed repository, and each repository's crew works its own part. Empty `Repos` → the binding's main repository.
- After each merge the merger (`merger.md`) looks for `Redmine #N` in the MR. While not all repos in `Repos` are merged, it comments "Merged X. Still open in: Y." When all are merged, it comments "All parts merged (…). Closing." and closes the issue.

## Verified (stand, 2026-10-22)

Redmine #1 "Show service version in the web footer": the operator answered "do both parts" and set `Repos=[ee/service, ee/webapp]`, `tier::2`.
- 20:20–20:24 — Alpha wrote `GET /version` with a test and opened `ee/service!2` as `ee-crew-alpha`; Beta wrote `footer-version.js` with tests and opened `ee/webapp!1` as `ee-crew-beta`. Both MRs reference `Redmine #1`.
- 20:26 — operator approved `ee/service!2`, merger merged it, Redmine #1 got "Still open in: ee/webapp", stayed open.
- 20:27 — operator approved `ee/webapp!1`, merger merged it, Redmine #1 closed.

No human step besides the answer and two approvals.

## Limits

- Parts are split per repository by the crews of each repo. There is no system-level investigation, plan or joint verification of the parts.
- Which repos are merged is read from the forge after each merge (T15b): a repository of `Repos` counts as merged when it has an MR that names `Redmine #N` (title or description) and that the forge's record backs. A crew bot (Developer) can merge into its own unprotected branch and can edit a merged MR, so all four must hold (T15b security and general reviews): the MR was merged by that binding's merger login; it was merged after the issue was created; its merge (or squash) commit is on the default branch, whatever its target branch says now; and no "changed title", "changed the description" or "changed target branch" system note is dated after the merge (crews cannot delete system notes). Any failed read counts as not merged. A part a person merges by hand does not count. A gateway restart, or a second gateway's merger merging one part (T22: its merger should be off), between two merges still closes the issue (the gateway that merges the last part closes it). A repository no binding of this gateway covers counts as not merged: the issue stays open and the next merge looks again.
- The merger's merges since the issue's creation count, so after a person reopens the issue, one new merge in any of its repositories closes it again (open; upgrade: count only merges after the issue's last reopen).
- A crew can edit its MR's title or description after a person approves it and before the merger merges it: GitLab does not reset approvals on a text edit, so adding `Redmine #N` to an approved MR for another issue makes this repository's part of #N count when the merger merges it. Same as before T15b (open; upgrade: the merger refuses to merge when a "changed title" or "changed the description" note is newer than the last approval).
- v0.1 (T15): the reporter or the triage crew (`ee-tracker repos`, as the triager) sets `Repos`, the triage crew the tier; crews read and comment through `ee-tracker` (`tracker.md`); the merger writes its notes and the close with the binding's `merger` tracker key, and only for an issue of the binding's project that names the merged repository.
