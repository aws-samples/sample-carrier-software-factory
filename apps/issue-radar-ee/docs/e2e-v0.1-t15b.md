# e2e v0.1 with T15b: the whole kit plus b-restart (MR !34)

One run of the kit's README run block, including the b-restart scenario, on one
fresh test machine (`~/ir-ee-e2e-11090734`, run tag `r11090734`). The kit is
`testenv/e2e/` and the steps are in `testenv/e2e/scenario.v0.1.md`. The run's
step log, verdict and report were in their own folder, `docs/e2e-v0.1/r11090734/`; they named
the test machine's home folders, so they left the tree (#265). The T15 run is reported in [`e2e-v0.1.md`](e2e-v0.1.md).

**Verdict: `pass`, 39 of 39 steps `ok`** (2026-11-09, 07:36-08:46 UTC). The log
holds 39 `not_checked` records followed by one `ok` record for each step. Nothing
was retried, and every step was logged by the kit's scripts.

| What | Value |
|---|---|
| Release zip | built by `tools/build-release.sh` from **f786fb8**, sha256 `4928c1c4…`, on beta/v0.1 a598064 (T15, T20, T21, T21b) |
| Kit | as at 5096d74: the commit after f786fb8 changes only the kit's b-restart step r6, docs and one test. The run started (b) after that commit; the r6 `expected` text in the log is still f786fb8's wording ("still holds the lease"), because `step.py init` seeded it at the start |
| Kiro Crew | `0.12.0` from the one-line installer; kiro-cli signed in with `KIRO_API_KEY`; gateway on loopback only |
| Stand | the stand: `calc` (GitLab issues: a, c, d, e), `calc2` + `calc3` (Redmine project `ee-multi`: b and b-restart) |

## Results

| Scenario | What the log shows | |
|---|---|---|
| install (`i1`, `i2`) | stock 0.12.0, zip from f786fb8, core patch applied, loopback only, `ee-tracker` runnable; `ee-config apply` with no error, second plan all `noop` | ok |
| (a) calc#31 | `tier::1` by the triager bot → !70 by crew Alpha's bot → `ee-operator` approves → merged by the merger bot (run `r_05474a8c`) → closed | ok |
| (d5) | crew Alpha's own merge: HTTP 401; its own approval not counted | ok |
| (c) calc#32 | `tier::1` 1 minute after filing → crew Alpha asks (`crew: needs human`) → `ee-operator` answers → !71 → merged, closed | ok |
| (d1-d4) | `role_too_privileged` and `role_login_shared` leave their crews paused; 14 secret values in 84 files: 0 hits; a local commit in the merger's checkout: `refused`, `head_mismatch` | ok |
| (e) | B applies A's bundle → calc#33 on A (!72) → `lease take` on B → calc#34 on B (!73, B's merger) → `lease take` on A → calc#35 on A | ok |
| (b) Redmine #12 | `tier::1` by `ee-triager` → calc2!23 and calc3!12 → calc2!23 merged, "Still open in: ee-probe/calc3" by `ee-merger`, issue New → calc3!12 merged 08:40:24 → closed 08:40:27 by `ee-merger` | ok |
| b-restart Redmine #13 | `tier::1` by `ee-triager` → calc2!24 and calc3!13 → calc2!24 merged 08:45:09, "Still open in" note, issue New → **gateway stopped and started** (back on 127.0.0.1:5515, calc3's lease held again, issue still New) → calc3!13 merged 08:46:33 by the restarted gateway's merger → closed 08:46:36 by `ee-merger` | ok |

b-restart is the live check of T15b's first change. The merger keeps nothing about
the first merge in memory: after the restart, it read from GitLab that calc2 had
merged an MR naming `Redmine #13`, and closed the issue only after calc3's merge.

## Known limits

- **The triage crew stays paused after a crew that shared its login is removed.**
  When two crews act as one forge login, verify reports `role_login_shared` and
  pauses both crews. In d2 the kit's crew Gamma, on the triager's token, paused
  Gamma and the triage crew. Retiring Gamma does not resume the triage crew. This
  fails safe: a paused crew does nothing. The kit's workaround in (d) is to apply
  the binding's config again once verify is clean, which resumes the crews that
  `ee-config` paused. A person does the same with `ee-config apply`.
- **A part counts only when the merger merged an MR naming `Redmine #N` after the issue was
  created, its merge commit is on the default branch, and its title, description and target were
  not changed after the merge** (`docs/modules/multi-repo.md`; tightened after this run, from the
  security and general reviews, with unit tests; not rerun live).
  After a person reopens an issue, one new merge in any of its repositories closes it again.
- **`ee-tracker label` knows only the default crew labels.** A work crew may set
  `crew: in progress` and `crew: needs human` and no other `tier::*` or `crew:*`
  label. A repository that renames those two, or grants crews more `crew:` labels,
  has them refused (`docs/modules/tracker.md`).
- Not covered: a Linux test machine; `ee-tracker repos` live; a crew stopped by the
  test machine's own command policy (the kit's README says what to do).
