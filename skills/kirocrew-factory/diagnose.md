# Diagnose

The user says the factory is not working, or asks for a check. Change nothing
while diagnosing: read, run checks from fresh worktrees, read logs. Go in this
order and stop at the first broken layer. Report what is broken, the evidence
(a link, a log line, a command and its output) and the fix. If the fix changes
the repository, it is a merge request the user accepts; if it changes the
instance or the forge, say exactly what and ask first.

Start by asking nothing. Ask the user only when a layer needs something you
cannot read (an admin page, the dashboard of an instance you cannot reach).

**Which factory, and is it up.** `carrier` lists the factory gateways of this machine: name,
port, release, whether it runs, its home, and for one that runs its triager, merger and
repositories, read from the gateway (#282). `carrier check <name>` is its setup check. Both
only read. A restart, stop or start changes the instance, so it is a fix: name it
(`carrier restart <name>` and the like, `setup.md`) and ask first, as above. Use these, never a
path into a bundle or your scratch folder. To get the person in, hand them `carrier open <name>` for their own
terminal: the one-time link is never shown to you.

## 1. Readiness

Run repo-readiness Assess, Finish side (F1-F8), from a fresh worktree of the
default branch. A red default branch or a check that no longer runs fails
every merge request built on it, so nothing reaches the merger green. Its findings go into your
report to the user; Assess writes no report file here.

Also compare the report's commit with the default branch: a report older than
large changes (new areas, new CI) means configure's rules may no longer fit.

## 2. Rules

- `factory.yml` on the default branch parses and matches `factory/schema.md`.
- Every check named in a tier is a job in the repository's CI.
- `factory-docs` is green on the default branch, and the area table in
  `factory.yml` matches the one in `AGENTS.md`.
- The factory files in the repository match the package: diff the installed
  copy, `.kcfactory/` (an older install: `factory/`), against the package's
  `factory/`, `review/` and docs gate, and compare its
  `factory-merger.py` byte for byte (the sha256 line of `setup.md`, step 3) with the
  package's `merger/factory-merger.py` after `python3 merger/bundle.py --check`
  passes there. `python3 tools/upgrade.py <checkout> --dry-run` in the package
  says what an upgrade would replace, merge or add, which files differ from
  the package (the repository's own changes to the gate's code) and which
  files in the installed copy are not from the package, and changes nothing.
  On a copy still in `factory/` the dry run also makes the move's checks
  first: give no port (the tool asks this gateway on `$KIROCREW_PORT`, which
  this chat of the factory gateway has; #274) and one
  `--confirm-gateway <name>` per other factory gateway the person checked, or
  `--confirm-gateway none` (`go-live.md`, "The move from `factory/`"); it
  stops naming a check it could not make.
  Behind: propose an upgrade
  merge request made with `tools/upgrade.py` (`go-live.md`, "Upgrading the
  package"), never by copying the package's files over: the repository's own
  changes in the installed copy would be lost. It touches gate paths, so a
  person approves it. A cron install also copies the new file over its cron
  copy (`go-live.md` step 5b) and has the grant approved again; an EE step
  runs the repository's file, so the merge is the whole upgrade.
- `humans` lists people who are still members of the project.

## 3. CI

Open the last few merge request pipelines.

- `factory-tier` and both `ai-review-*` jobs ran. A review missing from a
  pipeline: the `include` line or the workflow file is gone, or the job's
  rules exclude merge request pipelines.
- Every factory job of the pull request that adds the factory fails with "runs only when the
  repository's owner or a member of its organization opened it" (GitHub): somebody else
  opened it, a GitHub App included, or GitHub reports a member with private membership as
  `CONTRIBUTOR`. The job names the value. See `configure.md` step 5.
- A pull request never merges and the merger's run says "could not read it ... changes N
  files and GitHub lists at most 3000": GitHub lists no more than 3,000 files, so the gate
  paths cannot be checked and the merger leaves it; the backlog page lists it under "Look at
  it". A person merges it, or it is split.
- Each review round shows as a new comment per model on the merge request, the
  earlier rounds folded under their heading (`review-comment-<model>`). A review
  job retried after its comment job ran: on both code hosts the merger runs that
  comment job again. No comment: on GitLab
  `FACTORY_COMMENT_TOKEN` is not set with environment scope `factory-comment`
  (go-live step 3) or has expired; on GitHub the pull request comes from a fork;
  on both, the default branch has no `review/publish.py` in its installed copy yet. The job's
  log says which. The check itself is what the merger reads, not the comment.
- Each review ended with a verdict. No verdict: read the job log end.
  - install failed: the runner cannot reach `prod.download.cli.kiro.dev`, or the log says
    `kiro-cli: kirocli-x86_64-linux.zip of <version> has sha256 <sum>, and the pin ... is <sum>`:
    the archive is not the pinned one, so nothing of it ran; move the pin only from Kiro's
    `stable/index.json` (`review/kiro-cli.sh` says how), never to the sum the log printed;
  - 401 or "no credits": the Kiro API key is wrong, expired or out of credits;
  - "cannot run the review agent as a separate user": the runner is not root
    and has no passwordless sudo;
  - "the review agent's confinement does not hold" a few seconds into the job,
    with "confine check: no secret-looking CI variable in the environment to
    check against" above it: the check got no credential to look for. On
    GitHub, with a line from sudo before it ("'-E' is ignored"), the
    installed copy's `review/` is from before the review passed its
    variables explicitly, and the runner image's sudo no longer keeps the
    environment: upgrade the factory files, or name an older image in
    `runs-on` until then. Otherwise the job has no `KIRO_API_KEY`
    (go-live, the `factory` environment);
  - "the review agent's confinement does not hold" with "CI_RUNNER_SHORT_TOKEN
    readable in /etc/hostname" above it, on some runners only: the repository's
    installed copy's `review/` is from before it treated the runner's short token as
    public (the docker executor names the container after it, so a lowercase
    one is in the hostname). Upgrade the factory files; until then a retry
    passes when it lands on another runner;
  - timeout: the diff is very large, or the model is overloaded; one retry,
    then report.
- A review that exits 4 ("review infra failure", anchors line `infra`) blocked
  only because a lens failed to run (`lens_errors`), or a lens answered without
  reading the diff (its reads failed; the log names it: "a lens answered without
  reading the diff"), and nothing was found; or the model service throttled the
  request ("the model service throttled the request"), after the job already ran
  the agent again up to twice, 60 s and 180 s later; or the review ran out of
  time ("the review ran out of time", kiro-cli exit 124) and found nothing. It says
  nothing about the change and the crew cannot clear it. While another review
  model's job passed on the same head, the merger merges anyway and its note
  says "<job> infra failure, another review passed"; a review that blocks still
  blocks, and when no review passed nothing merges. GitLab retries the job
  once on its own (`retry: exit_codes: [4]`); on GitHub, or after a second exit
  4, retry the job (GitLab: Retry on the job; GitHub: Re-run failed jobs). The
  merger's refusal says "review infra failure ... retry the job"; after the
  job's second infra failure on the same head it says "review infra failure ...
  failed twice, see the job's log", and once every review that did not pass
  says so, the merge request is a Fix row on the dashboard's Overview (#100).
  Twice in a row on new runs: report the model or the runner, or a person
  overrides with `infra-failure <job URL>`.
- A UI merge request's review read its screenshots: the job's `.review/<model>/inputs.txt`
  says `screenshots: N saved`. `NOT saved (HTTP 404)` on GitLab: the instance is older than
  17.4 (no uploads API) or `FACTORY_READ_TOKEN` lacks `read_api`; on GitHub: the job's token
  cannot read the attachment. The review then treats a missing screenshot as advisory only.
  `link(s) not on the forge`: the images are hosted elsewhere; the review does not fetch them.
- The review log says the agent ran as the separate review user. If not, the
  review is not confined: treat it as a security problem, say so plainly, and
  stop the factory (pause the crew) until it is fixed.
- The CI variables are scoped to the `factory` environment only. A variable
  visible to every job is a leak path: report it first. One exception: a private GitHub repository of a free account has no environments by GitHub's docs, so `KIRO_API_KEY` may be a repository secret there (where GitHub let the environment `factory` be made, #755, it is the environment's, and the acceptance below still holds). If the go-live report quotes the person's written
  acceptance (`go-live.md` step 3, "GitHub without environments"), report it as that
  accepted limit, and check that the key is one made only for this repository's checks, not a
  personal or shared one (Kiro offers no credit limit on a key, #674); without that acceptance it
  is the leak above.

## 4. Issue Radar EE and the merger

EE first; an install without EE skips to the merger cron bullets.

- **The installed EE is the pinned one.** From the installer, with the EE zip
  it shipped with (`ee/<zip>` in the bundle):
  `python3 tools/ee_pin.py installed ee/<zip>` (a sandbox gateway: add
  `--app-dir <sandbox home>/apps/issue-radar-ee`). It checks the zip against
  `ee.lock` (name, sha256, source commit), then the installed app's files
  against the zip's manifest. `not the pinned release` with `changed`, `extra`
  or `missing` files: someone upgraded or edited the app, or the installer is
  newer than the install. The fix is the pinned zip's `install.sh` (setup step
  3), which the person runs while the gateway is stopped; say so and ask first.
  Also `kirocrew --version` must be `kirocrew` in `ee.lock`: after a Kiro Crew
  update EE's `install.sh check` may report problems (EE `INSTALL.md`, "When
  Kiro Crew updates itself").
- The setup check of the factory gateway: `ee-gateway check` in this chat (the gateway's door,
  #285): no problem, or which problems. When the door answers `not_a_chat`, the person runs
  `carrier check <home>` in their own terminal and gives you its lines: this chat cannot read the
  setup check that way, because `install.sh check` needs the dashboard token this chat may not
  mint (`go-live.md`, "Blocks you hand the person"). `carrier check` checks the home it names;
  with no name and one factory home on this machine it checks that one, and its first line says
  which gateway it checked.
  `merger_secret_crew_readable`, `token_expiring` and `token_expired`
  are this layer's; `forge_gate_*` is a known state (go-live step 4), not a
  fault.
  Whether a repository is merged and triaged on this gateway is not in the setup check
  (#568): read its Merging and triage block (its settings page), or `GET /repos/state`
  (`factory.stopped_by`: `merging_off`, `merger_no_account`, `triage_off`,
  `triager_no_account`); Run now and Wake now answer with the same codes.
- The merger step: read its last runs yourself through the door, `ee-gateway runs <binding>
  merger` (#539): the step is on the binding with a recent last run, and its runs are `ok`.
  The door's summary is fixed words (`merged none`, `merged !58`, `refused: head_mismatch`,
  `failed: pyyaml_missing`), never the merger's own lines. When the door refuses, quoted, or
  its line says the reason or more notes are on the Setup page, the person opens the Setup
  page with `/apps/issue-radar-ee?runs=<binding>.merger#/setup` (`carrier open <home>` in
  their own terminal when the dashboard is not open for them) and reads the run there: its
  summary lines are the merger's own reasons, read as in the bullets below. `refused` names
  why (`head_mismatch`, `credential_unreadable`, ...); `failed: pyyaml_missing` (`pyyaml
  missing` on the page) is go-live step 5, item 2.

Without EE:

- The cron exists, is enabled, ran in the last five minutes, and its last
  result is not an error.
- Its secret grant is approved. Pending: the person approves it on the
  Schedule page. `code_changed`: the bundle file changed after approval, or
  the request came from a session that is gone; rebuild and re-request from a
  persistent session (go-live step 5b).

Both:
- `HTTP 301` (or 302, 307, 308) `redirected to <address>: repository moved or
  URL changed`: the merger never follows a redirect, because it would carry
  the token there. The project was renamed or moved, or the forge URL changed.
  Check the address it names is the same forge, then fix `url`/`project` in
  the cron message (with Issue Radar EE, `--url`/`--project` of the step).
- The merger's token is not expired and is still Maintainer (GitLab) or the
  App is still installed (GitHub).
- Its comments on open merge requests say why each one waits. Read them
  before anything else: "waiting for approval of gate paths", "base is red",
  "review blocked" are working as intended.
- An open issue labelled `factory: main red` means the merger holds every merge
  into the default branch: its body names the failing jobs. That is working as
  intended; the fix is to make the default branch green (a person merges that
  fix by hand). It closes itself on the next green result. Red on the default
  branch with no such issue: the merger cannot read the default branch's
  pipeline or check-runs (its report says so under errors), or the label
  search is failing.
- The forge has no "pipelines must succeed" or required-status-check rule that
  fights the merger (go-live step 4).

## 5. Triager

EE first: the triager is a crew of the binding with `role: triager` (`go-live.md` step 7).

- The Triage crew exists on the binding and is not paused, and its last turn is recent on the
  Issue Radar EE page.
- The repository's "Triages here" is on (its Merging and triage block), and `GET /repos/state`
  `factory.stopped_by` names neither `triage_off` nor `triager_no_account` (the setup check
  does not say it, #568).

Without EE:

- The cron ran in the last few runs without error.

Both:

- New issues get exactly one tier label and one triage comment. Issues with no
  tier and no comment for longer than three triager runs: the triager is
  stuck; read its last run.
- A triage comment with no tier label beside it: the label call failed, and the
  next run adds the label the comment names without a second comment. It
  stays untiered only when someone took the tier off after the comment, or a
  person in `humans` posted a triage comment of their own: the triager then
  leaves it to a person, and the run's reply says which. A comment that was
  edited, or names no tier of `factory.yml`, is not trusted: the issue is
  triaged again.
- A tier label with no comment carrying `<!-- factory-triage -->` beside it:
  the triager skipped its comment step (its prompt comments first, then
  labels); read that run, and ask a person whether the label stands.

## 6. Crew

- The crew is active and its last turn is recent.
- Its ledger has no item stuck in one phase for more than a day.
- Issues labelled `crew: needs human` wait for a person: list them with their
  question, they are not broken.
- The crew's forge identity can still push branches and open merge requests.
- The default branch still blocks direct pushes: the binding's verify shows no
  `branch_unprotected` or `automation_can_push`. If it does and the go-live
  report holds no written acceptance from the person, the crew can push past
  every merge request: report it first, and pause the crews until a person
  protects the branch or accepts it (go-live step 4, "Stop rule").

## 7. Calibration

- Rules in the calibration file (`review.calibration` in `factory.yml`, by default
  `review-calibration.md` in the installed copy's folder: `.kcfactory/`, or `factory/` in the
  legacy layout) whose cited code no longer exists
  are stale: list them.
- Overrides in the last weeks with no matching calibration rule: list them as
  candidates for a calibration merge request.
- The same lens blocking the same place two rounds running is a loop: list
  the merge requests.

## 8. Factory Costs

Only when the app is installed (go-live step 8).

- `kirocrew app list` shows `factory-costs` enabled, and `factory-costs` is in
  both `agent.apps_trusted` and `agent.apps_trusted_local`.
- The page's coverage chip says the code host is connected. Factory Costs reads the
  repositories the radar serves, with the radar's read account (#319): "No repository to
  read" names why (no Issue Radar EE on this gateway, or no repository bound yet); "not read"
  or "partial" names the radar's own reason, and "HTTP 401/403" is the radar's read account
  expired or lacking a read permission. Fix it on the radar's Setup page, then layer 4.
- The last reviewed merge request has CI rows with credits. None, while the
  review jobs ran: the jobs' artifacts lack `kiro-usage/` (the CI template's
  `artifacts` paths were changed), the artifacts expired, or the archive is
  over the app's 5 MB cap.
- Most spend "(no issue)": the crew's merge requests do not say `Closes #N`
  and their branches do not carry `issue-N`.

## 9. Digest

Only when it is on (go-live step 11). The job ran at its last scheduled time
and its result is a report, not an error; `digest-state.json` holds that run's
time. A digest that keeps covering 7 days: a forge call fails every run, so
the state file is never saved; its last line says what it could not read. A
digest that lists a merge request as waiting while the merger merged it: the
digest read a stale note; compare with the merger's latest comment.

## Report

One line per layer: OK, or broken with the evidence and the fix. Put the first
broken layer at the top. End with what the user must do and what you can do
once they say yes.

Backlog progress (`onboard.md` "Backlog"): `python3 .kcfactory/backlog.py ... list --all` prints every open item with its `status` (`untriaged`, `answered`, `declined`, `unlabelled`, `stale`, `checking`, `new-head` still need a run; `settled`, `tiered`, `waiting-you`, `waiting-author` do not), and the "Factory: waiting for you" issue counts them; a count of `untriaged` that does not fall between runs means the backlog crons fail or are paused, and an item stuck as `unlabelled` means its label does not exist or the token cannot set it.
