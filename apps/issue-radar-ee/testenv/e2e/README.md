# e2e kit for v0.1 on the GitLab stand (T15, #34)

Five scenarios, run live against a seeded GitLab and Redmine, on a test machine
installed the way `INSTALL.md` tells a user. Steps and expected accounts:
[`scenario.v0.1.md`](scenario.v0.1.md). The last run's report:
[`docs/e2e-v0.1.md`](../../docs/e2e-v0.1.md); its step log named the test machine's home
folders, so it left the tree (#265).

| Scenario | Script | Where |
|---|---|---|
| (a) GitLab issue: reporter → triager bot → crew bot MR → person approves → merger bot merges → closed | `scenario-gitlab.sh a <tag>` | `ee-probe/calc`, factory merger as a `command` step |
| (c) needs-human: crew asks, person answers, crew finishes | `scenario-gitlab.sh c <tag>` | `ee-probe/calc` |
| (d) Maintainer crew refused, shared login refused, no secret in logs or answers, step head check, crew cannot merge its own MR | `scenario-security.sh` (+ `e2e#d5` inside (a)) | `ee-probe/calc` |
| (e) two test gateways from one export, both running: B merges and triages no repository (#568), crews on both, each issue handled once, merged once | `scenario-two-gateways.sh <tag> <tag2> <tag3>` | `ee-probe/calc` |
| (b) one Redmine issue across two repositories, triaged by the triage crew, closed after the last merge | `scenario-redmine.sh <tag>` | `ee-probe/calc2` + `ee-probe/calc3`, Redmine project `ee-multi`, built-in merger |

(b) has bindings of its own, so `ee-probe/calc` stays on GitLab issues for the
whole run: no binding changes its tracker while its crews run (report, finding 7).

People are user accounts (`ee-reporter` files issues, `ee-operator` approves and
answers, both with their own tokens). Machine roles are bots of group access
tokens (`testenv/stand-factory/README.md`). Every account in the log is read back
from the GitLab or Redmine API.

## What you need

**No sandbox.** Run the kit from a terminal, or from a chat whose commands run without
a sandbox: inside an agent sandbox `install.sh` stops with `refusing: cannot list
processes (pgrep); nothing was changed` ([`docs/dev-and-test.md`](../../docs/dev-and-test.md), "Test
environment", "Before you start").

**The stand.** A GitLab and Redmine seeded by this repository, and its output
folder `~/issue-radar-ee-stand/<host>/` (`secrets.yaml`, and the seed's owner
token file `~/issue-radar-ee-stand/<host>.seed-owner-token` next to it):

1. `testenv/stand-seed.sh` (`testenv/stand-factory/README.md`, "Run"). It makes
   the group `ee-probe` with `calc`, `calc2` and `calc3` as the group Owner:
   protected `main`, the factory files, label `tier::1`, no direct members. On a
   stand seeded before calc3: `... bash testenv/stand-seed.sh --only calc3` (the
   admin part only checks the people and the group).
2. `testenv/stand-redmine.sh` (same README, "Redmine"): Redmine on the stand's
   127.0.0.1:3000 with the project `ee-multi`, whose `Repos` values include calc2
   and calc3, and one API key per role in `secrets.yaml`. It needs:
   - `AWS_PROFILE`: a profile of the AWS account the stand runs in;
   - `IID`: the stand's EC2 instance id (`aws ec2 describe-instances --filters
     Name=tag:Name,Values=<stand name>` or the stand's CloudFormation outputs);
   - `WORKSHOP`: a checkout of the KiroCrewWorkshop repository (its
     `dev/test-stand/ssm-run.sh` runs the setup on the instance as root);
   - `FORGE_URL`: the stand GitLab's web address.

**The release zip**, built from the commit you test:

```bash
bash tools/build-release.sh --ref HEAD --out <dir>   # git, uv, zip; the UI as the commit carries it (tools/build-ui.sh)
# -> <dir>/issue-radar-ee-0.1.0+kc0.12.1.zip and <dir>/SHA256SUMS
```

**A Kiro API key** in a 0600 file, `$E2E_ROOT/kiro-api-key`. kiro-cli signs in
headlessly with `KIRO_API_KEY` (`INSTALL.md` step 4); the kit passes it to the test
machine's gateway, so its crews' kiro-cli is signed in. Create one in your Kiro
account (an API key for headless and CI use) or take your team's.

**On the machine:** macOS or Linux, `curl`, `unzip`, `git`, `jq`, `uv` (on `PATH`:
`install-gw.sh` runs `uv` itself), `shasum` (`install-gw.sh` checks the zip with
`shasum -a 256`), `lsof` (it reads which address the gateway listens on), Node.js ≥
22.12, the AWS CLI with the Session Manager plugin, and GitLab's own `glab` (the
first `glab` on `PATH`, or `GLAB_BIN=<path>`; not a wrapper that pins another host).
On Amazon Linux 2023 `shasum` comes with the package `perl-Digest-SHA`
(`dnf install -y perl-Digest-SHA lsof`).

## Run

One run per fresh `E2E_ROOT`, outside `~/.kiro/crew` and `/tmp` (`home/` is the test
machine's HOME, nothing of your own HOME is read; `run/steps.jsonl` is that run's
step log, and the last record per step wins, so a rerun into the same folder mixes
two runs).

```bash
export GITLAB_URL=https://<stand gitlab> E2E_ROOT=~/ir-ee-e2e-$(date -u +%m%d%H%M)
export ZIP=<dir>/issue-radar-ee-0.1.0+kc0.12.1.zip
export AWS_PROFILE=<stand profile> IID=<stand instance id> WORKSHOP=<KiroCrewWorkshop checkout>
export STAND=~/issue-radar-ee-stand/<host>             # the seed's output folder (this is the default)
mkdir -p "$E2E_ROOT" && chmod 700 "$E2E_ROOT"
(umask 077; cat <your key file> > "$E2E_ROOT/kiro-api-key")
TAG=r$(date -u +%m%d%H%M)                               # fresh fixtures per run

bash testenv/e2e/install-gw.sh install --step e2e#i1                       # test machine A
bash testenv/e2e/install-gw.sh config --step e2e#i2 "$STAND/stand-calc.yaml"
bash testenv/e2e/install-gw.sh live                     # go-live: merging and triage on per repository
for p in calc calc2 calc3; do bash testenv/e2e/fixture.sh ee-probe/$p "$TAG"; done
for p in calc2 calc3; do bash testenv/e2e/fixture.sh ee-probe/$p "${TAG}r"; done   # for b-restart
for t in e f g; do bash testenv/e2e/fixture.sh ee-probe/calc "${TAG}$t"; done
bash testenv/e2e/scenario-gitlab.sh a "$TAG"            # (a) and e2e#d5
bash testenv/e2e/scenario-gitlab.sh c "$TAG"            # (c)
bash testenv/e2e/scenario-security.sh                   # (d)
bash testenv/e2e/scenario-two-gateways.sh "${TAG}e" "${TAG}f" "${TAG}g"  # (e): gateway B in $E2E_ROOT-b, stopped at the end
bash testenv/e2e/redmine-forward.sh &                   # Redmine on 127.0.0.1:13000
bash testenv/e2e/scenario-redmine.sh "$TAG"             # (b); adds the new crews' labels to Redmine itself
RESTART=1 bash testenv/e2e/scenario-redmine.sh "${TAG}r"  # b-restart: (b) again, the gateway restarted between the merges
uv run --no-project python testenv/e2e/step.py verdict "$E2E_ROOT/run"   # pass: every step ok
uv run --no-project python testenv/e2e/step.py report  "$E2E_ROOT/run" "$E2E_ROOT/run/report.md"
```

A scenario that stops (a crew too slow, a step `blocked`) can be run again into the
same `E2E_ROOT` with a new tag; its steps are logged again and the last record wins.
(e) resumes with `RESUME=1 FROM=<2|3>` (and `ISSUES="<iid> <iid> <iid>"` for step 2). A crew can also stop on the test
machine's own command policy: a command it asks approval for, nobody answers within
180 s, and the gateway log says "went unanswered ... declining" ("The user rejected
this tool call" in the crew's chat). The kit does not answer approvals. Open the
crew's chat on the test machine's dashboard and send it a message (or answer the
next prompt), then run the scenario again with a new tag. Every script exits non-zero on a refusal it
cannot handle and prints why. Nothing the scripts print, and nothing in the step
log, is a secret: logins, ids and times only.

What the scripts do that a user would not:

- `install-gw.sh install` ends with `merges: 0 repositories` (#568: a repository
  starts with merging and triage off, so no merger runs before a binding is meant to
  go live); `install-gw.sh live` turns each bound repository's merging and triage on
  with `ee-config repo <binding> merging on` and `triage on`. `e2e#i1` is `ok` only
  with `merges: 0 repositories`.
- `install-gw.sh` sets `KIROCREW_PROFILE=standalone` (`E2E_PROFILE`), so an Amazon
  machine runs the open-source edition a user gets, and names the test machine's
  own `python3` with PyYAML by its absolute path in the merger step (a command step
  runs with `PATH=/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin`, whose Homebrew
  or Apple `python3` has no PyYAML).
- `install-gw.sh install` puts an `open` and `xdg-open` shim first on the test
  machine's `PATH`: a page its agent opens is written to `$TRIAL_RUN/opened`
  (`$E2E_ROOT/run/opened` without `TRIAL_RUN`) and opened nowhere.
- For the life-cycle trial (`docs/designs/lifecycle-stand.md`, step 5) it also runs
  without `GITLAB_URL` (then `STAND` is required, and neither `dashboard.gitlab_hosts`
  nor `glab` is), takes `--bundle <zip>` (into `$E2E_ROOT/bundle/`, its sha256 into
  `$TRIAL_RUN/bundle.sha256`), signs the test home's `glab` or `gh` in as the trial's
  person with `PERSON_FORGE=gitlab|github PERSON_LOGIN=<login>` and the token on
  stdin (into the home's config file, never a keychain; it refuses to start when
  that home names another account), and with `TRIAL_RUN` writes the gateway's home
  and port to `$TRIAL_RUN/made.jsonl` before it makes them.
- `fixture.sh` is the team lead preparing the project: the group Owner commits
  `fixtures/run_<tag>.py` with three documented-but-broken functions through a
  merge request it merges itself.
- `scenario-security.sh` makes one project access token with Maintainer (the
  mistake d1 catches) as the group Owner and revokes it at the end, and retires
  the crews Beta and Gamma it adds.
- `RESTART=1 scenario-redmine.sh` (b-restart, steps r1-r8) stops and starts the test
  machine's gateway between the two merges, the way a person restarts Kiro Crew.
- `scenario-redmine.sh` runs `testenv/stand-redmine.sh` once, with the new crews'
  ids, because Redmine accepts only listed values in its `Labels` field.

## Clean up

```bash
bash testenv/e2e/install-gw.sh stop
kill %1                                      # the Redmine port-forward
rm -rf "$E2E_ROOT" "$E2E_ROOT-b"              # the test machines (keep run/ if you need the log)
```

A crew does not run `rm -rf` (the agent policy blocks it): its test home is under
`$E2E_HOME_PREFIX-`, and `install-gw.sh clean` stops that gateway and deletes it.

The issues, merge requests and Redmine issues stay on the stand as evidence;
`fixtures/` in calc, calc2 and calc3 grows by one file pair per tag.
