# e2e v0.1 on the GitLab stand (T15, #34)

The kit is `testenv/e2e/` (how to repeat it: its `README.md`; steps and expected
accounts: `testenv/e2e/scenario.v0.1.md`). This page reports **one run of the kit,
on one fresh test machine, from the README's run block**, with the release zip built
from **924f299**, this MR's last product commit (the commits after it change only
this page and its log). Its step log, verdict and generated report were committed next
to this page in `docs/e2e-v0.1/` (`steps.jsonl`, `verdict.json`, `report.md`); they named the
test machine's home folders, so they left the tree (#265).
Every step was logged by the kit's scripts; none was written by hand. Each of the 31
steps has one record (`ok`) after the 31 `not_checked` records the log starts with:
nothing in the run was retried.

**Verdict: `pass`, 31 of 31 steps `ok`** (2026-11-09, 05:43-06:51 UTC). Every
account was read back from the GitLab or Redmine API.

## The run

| What | Value |
|---|---|
| Test machine | macOS (Apple silicon), an empty HOME `~/ir-ee-e2e-11090541/home`; nothing of the real HOME read; gateway on `127.0.0.1` and `[::1]` port 5515 only |
| Kiro Crew | `0.12.0` from the one-line installer (`cli.sh --version 0.12.0`), managed venv |
| Issue Radar EE | the release zip built by `tools/build-release.sh` from 924f299 (on beta/v0.1 bf26f68, with T20, T21 and T21b), sha256 `1ba42f4b…`, `install.sh all` |
| Agent engine | kiro-cli from its installer, signed in with `KIRO_API_KEY` |
| Second gateway (e) | `~/ir-ee-e2e-11090541-b`, port 5516, installed the same way from the same zip, configured only from A's `ee-config export --with-secrets` bundle |
| Stand | the stand: group `ee-probe` with `calc` (GitLab issues: a, c, d, e) and `calc2` + `calc3` (Redmine project `ee-multi`: b) |

Accounts: people `ee-reporter` (files issues) and `ee-operator` (approves, answers),
each with their own token. Machine roles are bots of group access tokens:
automation `group_46_bot_4b10…`, crew Alpha `…24d5…`, triager `…3cee…`, merger
`…16f4…` (Maintainer, the only non-person that may merge into `main`); in Redmine
`ee-triager`, `ee-merger` and `ee-automation`.

## Results

| Scenario | What the log shows | |
|---|---|---|
| install (`i1`, `i2`) | stock Kiro Crew 0.12.0, zip from 924f299, core patch applied, kiro-cli "Authenticated with API key", listening on loopback only, `install.sh check` with only `no_binding` left, `ee-tracker` runnable; `ee-config apply` of `stand-calc.yaml` with no error, second plan all `noop`, `/setup/check` ok | ok |
| (a) calc#26 | filed 05:44 by `ee-reporter` → `tier::1` 05:56 by the triager bot with a spec note → !62 at 05:58 by crew Alpha's bot, branch pushed by it → `ee-operator` approves 05:59 → merged 06:00 by the merger bot through the factory merger `command` step (run `r_a7550eda`) → issue closed by the merger bot | ok |
| (d5) a crew merges its own MR | crew Alpha's token: `PUT …/merge` HTTP 401; its own approval (HTTP 201) not counted: the merger run after it merged nothing, the MR stayed open | ok |
| (c) calc#27 | filed 06:00 → `tier::1` 06:02 by the triager bot → crew Alpha asks (`crew: needs human`, "the documents disagree with each other") 06:03 → `ee-operator` answers and removes the label → !63 at 06:06 by crew Alpha's bot, after the answer → approved, merged by the merger bot, closed 06:07 | ok |
| (d1-d4) security | a crew on a Maintainer token: `role_too_privileged`, left paused; one login for two roles: `role_login_shared`, left paused; 14 secret values in 95 API answers and log files: 0 hits (crew transcripts: 0); a local commit in the merger step's checkout: `refused`, `head_mismatch`, nothing merged | ok |
| (e) two gateways | **T19 lease run, superseded by T22: see "Scenario (e) again after T22" below.** B applies A's bundle: A active, B standby → calc#28 while A holds it: one MR (!64), only A's crew woken → `lease take` on B: B active, A standby → calc#29: one MR (!65), only B's crew woken, merged by B's merger step → `lease take` on A → calc#30: one MR (!66), only A's crew woken | ok |
| (b) Redmine #11 across calc2 + calc3 | filed 06:36 by `ee-reporter` with Repos calc2, calc3 → `tier::1` 06:46 by calc2's **triage crew** through `ee-tracker`, recorded as `ee-triager` → calc3!9 and calc2!20 by the crews of each repository (crew Alpha's bot) → calc2!20 merged 06:49:35 by the merger bot; the merger's note "Merged ee-probe/calc2!20. Still open in: ee-probe/calc3." by `ee-merger`; issue still New → calc3!9 merged 06:50:56 → issue closed 06:50:57 by `ee-merger` | ok |

### Runs that stopped before this one

Two earlier runs on 2026-11-09 stopped on product bugs (findings 9 and 10). Each was
stopped, its test machines deleted and its open issues and MRs closed on the stand
with a note; the product was fixed and the whole kit was run again into a new folder.
Their logs are not part of this page.

- `r11090249`, zip from cfdf78f: blocked at e2 (finding 9).
- `r11090403`, zip from 4b597a7: stopped at b4 (finding 10).

The run before those (`r11090005`, zip from a8e011e, before the rebase onto T20/T21)
passed only after (c) and (b) were retried into its folder; that is why this page now
reports a fresh run instead.

## Findings, and what this MR changes

1. **A Redmine-tracked crew could not reach its issues (fixed).** The release had no
   way to read or write a Redmine issue from a crew (the prototype `bin/ee-tracker`
   was outside the zip). `ee-tracker` (`list`, `show`, `comment`, `label`) is now a
   shim name (`backend/ee_tracker.py`): only a crew may call it, from its own
   workspace, for the repositories of the bindings that map it, with the files from
   `shims.json`. Every issue it touches must be in the binding's Redmine project and
   repository. The triage crew (the one reconcile recorded for that binding) acts as
   `triager` with the binding's own triager key and alone may set `Repos`, before
   triage; work crews use automation's key. Every turn of such a crew gets a note
   naming the tool. The release build fails without it; the kit's install checks it
   runs (i1).
2. **A crew working in `$KIROCREW_SCRATCH` acted as automation (fixed by a prompt).**
   The brief never says where `<worktree-root>` is, and Kiro Crew tells every agent
   to clone into `$KIROCREW_SCRATCH`, where the shim sees "an agent outside a crew
   worktree" and acts as automation, which since T21 refuses a push and a merge
   request. Every turn of a bound crew now names its worktree root
   (`<crew_ws>/<crew id>`) and says this rule wins over the general clone advice. It
   is a prompt, not a lock; a crew that ignores it is refused, and never acts as a
   person or the merger. In the reported run every push was by crew Alpha's bot.
3. **The merger wrote to Redmine as automation (fixed).** The "Still open in" note
   and the close now run as the merger (`ee-merger`), and only for a `Redmine #n` of
   the binding's project that names the merged repository.
4. **Open (follow-up MR !34): a retired crew mapped to a revoked token stops every
   merge on its binding.** The merger reads every mapped account's login and merges
   nothing while one cannot be read. The kit cleans up in the safe order (retire,
   unmap, delete the credential, then revoke).
5. **Fixed in T15b (MR !34): the multi-repo close state was in memory**
   (`ee_merger._landed`): a restart or a merge on the other gateway between two merges of one
   Redmine issue loses the first one.
6. **Verify pauses both crews of a shared login.** In d2, crew Gamma on the
   triager's token paused Gamma *and* the triage crew it shares the login with, and
   the triage crew stayed paused after Gamma was gone. Applying the binding's config
   again with a clean verify resumes it; the kit's (d) does that. Conservative, so
   left as it is.
7. **A binding must not change its tracker while its crews run** (documented, not
   fixed). In an earlier run (b) moved `stand-calc` to Redmine and back: crews kept
   GitLab wake marks by issue number and missed a Redmine issue with a number already
   handled. The kit therefore gives (b) bindings of its own (calc2, calc3).
8. **Kit and stand fixes found on the way:** a command step runs with
   `PATH=/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin`, whose macOS `python3` has
   no PyYAML (the kit names its own `python3` by path); Redmine accepts only listed
   values, so (b) adds the new crews' labels itself (`stand-redmine.sh`); an SSM
   port-forward ends after ~20 idle minutes (`redmine-forward.sh` restarts it); the
   seed now replaces GitLab's late default protection of a new project's `main`
   (seen on calc3) instead of failing.
9. **The triage crew was never woken for a new issue (fixed).** New-issue wakes
   compared a crew's scope as literal label names, so the triage crew's `!tier::*`
   matched nothing and it triaged only on its own idle timer. In run `r11090249` one
   of its commands then waited on an approval nobody gave (the test machine's command
   policy), the timer paused, and calc#20 was never triaged. Wakes and mention
   routing now use the same rule that holds a crew's work to its scope
   (`crew_runtime._in_scope`, which calls `crew_routes.scope_allows`): `!x` must not
   carry, `x*` is a prefix, plain labels must all be present. In this run calc#27 was
   tiered 1.5 minutes after it was filed.
10. **On a two-repository Redmine issue, one crew yielded to the other's claim
   (fixed by a prompt).** In run `r11090403` calc3's crew saw calc2's crew's claim on
   Redmine #10 and left the issue alone, so calc3 never got its part. The Redmine
   crew note now says that the claim is per repository and that each repository's
   crew does its own part. In this run both crews opened their MRs within two seconds
   of each other.

## Not covered

- The design's sleep longer than one hour (`packaging.md`, steps 9-11) and the
  per-turn credit report.
- A Linux test machine.
- `ee-tracker repos` live (unit-tested; the reporter set `Repos` in the run).
- A crew stopped by the test machine's own command policy (an approval nobody
  answers) has no scripted answer in the kit; the kit's README says what to do.

## Scenario (e) again after T22 (2026-11-09)

The row for (e) above is the T19 lease run. T22 removed the lease, and scenario (e)
is now `testenv/e2e/scenario-two-gateways.sh`. It was run once, live, on the zip
built from `0128bbe` (task/t22), on two fresh test machines from one export,
against `ee-probe/calc`. Its step log named the test machine's home folders, so it left the tree (#265).

- `e2e#e1` ok: B ran `ee-config gateway triager off merger off`, then applied A's
  bundle; a second `plan --check` on B was all noop; A triager and merger on, B both
  off; Triage and Alpha live on both.
- `e2e#e2` ok: issues #36, #37 and #38 were filed at once. Each got `tier::1` once,
  from the triager's bot, through A's triage crew; B's triage crew had 0 wakes. B's
  Alpha worked #36 (!79), A's Alpha worked #37 (!78). Both Alphas claimed #38 within
  4 s; B's claim came second and yielded, and A's Alpha opened !80. One MR per issue.
- `e2e#e3` ok: the operator approved each MR; A's merger step merged each once, as
  the merger's bot. B ran no merger step, and Run now on B answered 409 `merger_off`.

The first evaluation of `e2e#e2` failed on the kit, not the product. It counted an
MR that only mentioned another issue ("sibling issues (#36, #38)"), and it counted
a crew that was woken and then yielded as having worked the issue. `mr_for` now
counts only an MR that closes the issue or is named for it by branch, and the step
counts claims that did not yield. The evaluation was then run again on the same
issues (`RESUME=1 FROM=2`).

