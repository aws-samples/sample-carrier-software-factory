# Design: the life-cycle trial

- Status: accepted on 2026-11-17 (`ca996f83`) as part of #24 (`docs/designs/factory-lifecycle.md`).
  Its steps were filed as #210 to #219 and are built; the beta's trials ("After the steps") are
  not run yet. This text is a rewrite of the accepted design for two readers, the owner and the
  builders (#245). The rewrite changed no decision, step, check id or name. As for operations B,
  C and D, what the build added is stated where its part is described, marked "(added while it
  was built, #N)".
- It replaces #24's steps 1 ("The life-cycle stand") and 3 ("The GitHub stand").
- Path shorthands: `EE/` is `apps/issue-radar-ee/`; `S/` is `skills/kirocrew-factory/`.
- Code read on `origin/beta/v0.2` at `b27d1500` (2026-11-21). The accepted text was read at
  `ca996f83`. The file and line facts are in "Code references"; the text points at them as
  (ref 3).

## Summary

The factory has life-cycle operations: create the factory gateway (A), install on a repository
(2), start a new project (1), upgrade the repository part (3), upgrade the radar (B), add a
gateway (C), move it to another machine, and remove it (D). Each is done by an agent following
the factory's skill (the agent under test), for a person who may know nothing of it. The
life-cycle trial shows, live, that one operation works that way.

What happens in one trial:

1. The operator says one phrase to a tester agent (an agent that plays the person) in their own
   gateway (their real Kiro Crew), for example "run the trial: 2, gitlab, kaboo".
2. The tester makes what the operation needs: a fresh repository on the code host (GitLab or
   GitHub) and throwaway gateways on this machine (made for the trial, removed after it).
3. It says the operation's opening phrase to the agent under test, in that gateway's dashboard,
   and answers its questions as a person would, from a fixed list of answers.
4. When the operation is done it files a small test issue and approves the crew's merge request.
5. A script, `check.sh`, reads the code host and the gateways and decides pass or fail, check by
   check; each check has an id such as `it#b5`.
6. The tester removes everything the trial made and writes a report.

What the operator ends up with: a report per trial in `docs/runs/`, a pass or fail for each
check id, and nothing left behind on the code host or the machine. One frame serves every
operation; each operation adds its own checks and one section of the tester's brief. The beta
needs operations A and 2, on GitLab and on GitHub.

## Motivation

The **stand** is what existed when this design was written: a test GitLab on the stand's machine,
seeded by `EE/testenv/stand-seed.sh` with the group `ee-probe` (projects `calc`, `ka-boo`,
`calc2`, `calc3`), the test people `ee-reporter` and `ee-operator`, the role bots (group access
tokens of `ee-probe`, ref 1), and their tokens in `~/issue-radar-ee-stand/<host>/` (`<host>`: the
host of the stand's forge address; `EE/docs/stand.md`). The v0.1 scenarios in `EE/testenv/e2e/`
run crews on it. There the factory files are put by the seed (ref 2), never installed.

What went wrong with that, for the person:

1. Nothing tested an install. The operations an agent does for a person (create the gateway,
   install, go live, upgrade, add, move, remove) were never run end to end the way a person meets
   them.
2. Nothing ran on GitHub.
3. The seed's role bots reach every project in `ee-probe` (ref 6), so a project there has the
   accounts before any install: an install test there would prove nothing about the accounts.

What could already be reused: `EE/testenv/e2e/install-gw.sh install` makes a gateway the way
`EE/INSTALL.md` tells a user, from a release zip (`ZIP`): stock Kiro Crew pinned to the zip's
core, the zip's `install.sh all`, kiro-cli, `kirocrew setup --agent-only`, inside an empty `HOME`
(`$E2E_ROOT/home`), signed in with `KIRO_API_KEY` from `$KIRO_API_KEY_FILE`, on
`127.0.0.1:$E2E_PORT`. It leaves the token of a one-use dashboard link, valid 5 minutes, in
`$E2E_ROOT/run/gw-token` (ref 3). `clean` deletes all of `$E2E_ROOT`, only when it lies under
`$E2E_HOME_PREFIX-` and carries the script's mark or the old `home/ run/` layout (ref 4). Two such
gateways already ran side by side with their own `E2E_ROOT` and `E2E_PORT` (ref 5). It needed
`GITLAB_URL` and a real `glab` (ref 7), and installed no installer bundle; step 5 changes that.

## Goals

- A live trial of one life-cycle operation, in which the agent that does the operation works the
  way it would for a stranger, a second agent plays the person, and a script decides whether it
  worked.
- One frame for every operation: a new operation adds one row of "Per operation", one check file
  and one section of the tester's brief; the frame does not change.
- For the beta: operations A and 2, each on GitLab and on GitHub (decision S9).
- Every trial starts clean and ends clean: nothing it made is left, and the operator's real own
  gateway is unchanged.
- No key leaks into a log, a page, an answer or the report.

## Non-goals

- Bitbucket, TeamCity and Jira (decision 10 of #24).
- Moving the v0.1 e2e scenarios: they run as today.
- The checks and brief sections of operations B, C, D and the move: each comes with its
  operation's design (one check file, one brief section, its tests).
- The mocked suite: it comes after the beta, as its own design ("Later: the mocked suite").
- Checking approvals the tester did not make (decision S11).
- What only a second machine has in the move (SSH, a tunnel to its dashboard, its own Kiro
  sign-in): the move runs on one machine as two homes, and the rest is checked by hand the first
  time a person moves.

## Terms

- **Operation**: one life-cycle step of the factory, named by a letter (A to D: gateway
  operations) or a number (1 to 3: repository operations), plus "move".
- **Agent under test**: the agent of the gateway that does the operation, following the skill.
- **Tester**: an agent in the operator's real own gateway that plays the person. It never decides
  the result.
- **Own gateway**: the operator's real Kiro Crew; the **trial own gateway** is a throwaway one the
  trial makes. A **factory gateway** is one that runs the factory for repositories.
- **Throwaway gateway**: a gateway the trial makes with its own `E2E_ROOT`, an empty `HOME`, its
  own data home and port, and removes at the end.
- **Code host** (forge): GitLab or GitHub. The **person** is the account that plays the human:
  `ee-operator` on GitLab, the test account on GitHub.
- **Stand**: the test GitLab and its folder `~/issue-radar-ee-stand/`, with the secrets.
- **Run folder** `<run>`: `~/issue-radar-ee-stand/runs/<trial id>/`, everything one trial keeps.
- **`made.jsonl`**: one line per thing the trial made (repository, App, home, port, login-service
  label), so `trial-clean.sh` can remove it.
- **Check id**: `it#` and a letter and number, such as `it#b5`; `it#k*` are common to every
  operation.
- **Ka-Boo**: a working project with its own CI (the owner's project on the source
  GitLab), copied into a trial repository in `kaboo` mode.
- **The test issue**: a one-word T1 fix filed after go-live, so the whole path (triage, crew,
  review, merge) runs once.
- **Leak scan**: `leakscan.py`, which looks for secret values in files and never prints them.

## Design

### Who sits where

The tester runs in the operator's real own gateway. It is never the agent under test. Below it,
the trial makes only throwaway gateways, each with its own `E2E_ROOT`
(`$E2E_HOME_PREFIX-<trial id>-<n>`), empty `HOME`, data home and port:

```mermaid
flowchart TB
    subgraph M["The operator's machine"]
        T["tester agent<br/>the operator's own gateway; plays the person; never tested"]
        B["headless browser<br/>trial-browser.py; 2fa holds the TOTP seed"]
        subgraph X["throwaway gateways, each its own E2E_ROOT, HOME and port"]
            O["trial own gateway<br/>tested in A, B, C, D"]
            F1["factory gateway 1<br/>tested in 1, 2, 3"]
            F2["factory gateway 2<br/>only in C and the move"]
        end
    end
    H["code host: the stand GitLab or GitHub<br/>ee-trial/trial-id or test account/trial-id"]
    T --> B
    B -->|dashboard, as a person| O
    B -->|dashboard, as a person| F1
    T -->|trial-person.sh, the person's token| H
    F1 -->|its own accounts| H
    T -.->|check.sh reads| H
    T -.->|check.sh reads| F1
```

The tester talks to an agent under test through that gateway's dashboard in a headless browser, as
a person does: no chat API of its own is needed, and what the person sees is what is tested. The
browser runs on the operator's machine, where `2fa` holds the TOTP seed. The gateways can live
anywhere (decision S6); the browser stays on the operator's machine.

**The run folder** `<run>` is `~/issue-radar-ee-stand/runs/<trial id>/` (0700): outside every
`E2E_ROOT` and not under `$E2E_HOME_PREFIX-`, so no gateway's `clean` deletes it. It holds
`made.jsonl`, `opened`, `bundle.sha256`, the `--also` files, the browser's storage and saved page
texts, the check records and the report. `trial-clean.sh` deletes the `--also` files and the
storage; the rest stays for the report.

**Pages the agent opens.** An agent opens a key page or a sign-in link with the operating system
(`open` or `xdg-open`, operation A of #24, "Secrets"). In a throwaway gateway an `open` and
`xdg-open` shim comes first on `PATH`: it writes the address to `$TRIAL_RUN/opened` and opens
nothing (`TRIAL_RUN` is one more variable `gw()` passes, ref 8). `trial-browser.py open-next`
follows the next address there. Nothing lands in the operator's real browser.

**The person's forge login.** A throwaway gateway runs with `env -i` and its own `HOME` (ref 8),
so no login of the machine reaches it. `install-gw.sh` signs that home's `glab` or `gh` (the
machine's binary, its config at the default place under the throwaway `HOME`) in as the trial's
person:

1. from stdin, into the config file and never the OS keychain (`gh auth login --with-token
   --insecure-storage`; `glab auth login --stdin` without `--use-keyring`);
2. it refuses to start when `glab auth status` or `gh auth status` there names another account.

The person is the repository's admin, as `go-live.md` expects of the person (ref 9):

| Forge | The person | Admin of the trial repository because |
|---|---|---|
| GitLab | `ee-operator` (`operator` in `secrets.yaml`) | `trial-repo.sh` makes it Maintainer of the project |
| GitHub | the test account of `github.yaml` | it owns the repository |

The tester's own `glab` and `gh` are the operator's real logins: it never uses them for a person's
action. Every person's action goes through `trial-person.sh` (step 7), which uses the person's
token from the stand folder.

**Every `install.sh` the trial runs** (in `install-gw.sh`, `trial-clean.sh`) runs as `gw()` does:
`env -i HOME=<that gateway's E2E_ROOT>/home KIROCREW_HOME=<its home>`. The scripts refuse when the
`HOME` they would pass is the real one or not under `$E2E_HOME_PREFIX-`: an `install.sh uninstall
--purge` with the real `HOME` would delete `~/.issue-radar-ee`, which holds the operator's real
factory gateway (ref 10).

### One trial

`trial <operation> [--forge gitlab|github] [--mode empty|kaboo]` is the procedure of the tester's
brief (step 8), not a script. In order:

0. **clean old**: if an earlier run left `<run>/made.jsonl`, `trial-clean.sh <run>` first.
1. **prepare**: what the operation's row in "Per operation" needs: repositories, gateways; every
   repository, App, home, port and login-service label made is a line of `<run>/made.jsonl`
   (step 1); each script prints the id it made.
2. **take**: the manifest of the operator's real own gateway (it#k2).
3. **say**: the operation's opening phrase, in the chat of the gateway whose agent is tested.
4. **loop**: read, then answer as a person ("The person's answers"); `trial-browser.py
   open-next` and `type-key` for pages the agent opens; `gl-accounts` (GitLab) or `gh-app`
   (GitHub) when the agent sends the person to the accounts link (each App made goes to
   `made.jsonl`); `trial-person.sh` for CI keys and overrides.
5. **finish**: what the operation's row says (for example `trial-person.sh issue`).
6. **approve**: for each merge request a crew opens for the test issue: wait for it (up to the
   triage and merge-request waits of "The checks"), then `trial-person.sh approve --mr <n>` once
   its pipeline is green.
7. **check**: `check.sh <operation>`: the common it#k1 and the operation's checks.
8. **clean**: `trial-clean.sh <run>`, even after a failure.
9. **check after**: `check.sh --after`: it#k2 and it#k3.
10. **report**: into `<run>/report.md` and `docs/runs/`.

```mermaid
sequenceDiagram
    actor Op as The operator
    participant T as Tester (own gateway)
    participant G as Gateway under test
    participant H as Code host
    participant C as check.sh
    Op->>T: "run the trial: 2, gitlab, kaboo"
    T->>H: trial-repo.sh new (a fresh repository)
    T->>G: install-gw.sh (a throwaway gateway)
    T->>G: the opening phrase, in its dashboard
    loop until the agent says done (60 answers or 3 hours at most)
        G-->>T: a question or a page to open
        T->>G: the person's answer, a key into its field, or the accounts link
    end
    T->>H: trial-person.sh issue, then approve
    G->>H: triage, crew merge request, merge
    T->>C: check.sh 2
    C->>H: read as the person
    C->>G: read through EE's routes
    C-->>T: pass or fail per check id
    T->>H: trial-clean.sh (repository deleted)
    T->>G: trial-clean.sh (gateway removed)
    T-->>Op: report.md
```

| Who | Does | Why it is trusted |
|---|---|---|
| the agent under test | does the operation (setup, configure, go-live, upgrade, ...) | it is what is tested |
| the tester agent | plays the person, runs the commands | it only acts; it never decides the result |
| `check.sh` | pass or fail | a script reads the effect on the forge and the gateways |

The operator's part: once, put the secrets in place. Each trial is then one phrase to the tester
("run the trial: 2, gitlab, kaboo"), and reading its report.

**When it fails halfway.** A trial that stops at any point still runs "clean" (stage 8):
`trial-clean.sh` removes what `made.jsonl` lists, last line first, and is safe to run again; the
next trial starts with "clean old" for what an earlier run left. A check that dies before it logs
leaves its `not_checked` record, so the verdict fails rather than passes ("The checks"). A
question the brief does not cover fails the trial with the question in the report. The loop's
limits (60 answers, 3 hours) and the daily limit (decision S10) end a trial that does not finish.

### The person's answers

- When the agent offers a default or a recommended answer, the person takes it, except below.
- **Home and port of a factory gateway** (A): `<E2E_ROOT of the trial own gateway>/factory` and the
  trial's next free port. The tester writes both to `made.jsonl` before it answers, so two trials
  never share A's default home `~/kirocrew-factory` or port 5490.
- **The bundle** (A): its path and sha256 are in the opening phrase; asked again, the person gives
  the same two values (`setup.md` wants the sha256 from the person, ref 11).
- **Kiro sign-in** for a new factory gateway: the tester runs `trial-kiro-key.sh --home <that
  gateway's home>`, which also restarts it through its login service, and answers "done".
- **GitHub forge gate**: "the gate" with Pro; "I accept the limit, in writing" with Free (it#b2).
  The person alone merges a pull request that needs a person's approval without one (decision 13
  of #24), with `trial-person.sh merge --mr <n>`.
- **GitLab CE CI-key risk** (ref 12): "I accept the risk, in writing; use the stand's key as the
  CI-only key". When the AI reviews then block the setup merge request, the person posts the
  override `go-live.md` names with `trial-person.sh override --sha <head> --reason <text>`.
- **Keys** are never typed in the chat. The person types only their own keys:

  | Key | GitLab | GitHub |
  |---|---|---|
  | the operator's (person's) token, Settings → Secrets, on the page the agent opened | `trial-browser.py type-key` with `operator` of `secrets.yaml` | the same with `token` of `github.yaml` |
  | `KIRO_API_KEY` for CI | `trial-person.sh ci-key KIRO_API_KEY` | the same |
  | `FACTORY_READ_TOKEN`, `FACTORY_COMMENT_TOKEN` | `trial-person.sh ci-key <name>`: it makes the project access token and stores it, never printed (ref 13) | not on GitHub |

  Role accounts are made through the agent's accounts link (`gl-accounts`, `gh-app`), never typed.
  Any other key the agent asks for is a gap.
- A question the brief does not cover, with no default offered: the tester stops, writes the
  question into the report as a gap, and the trial fails. It never makes an answer up.
- The loop ends when the agent says the operation is done, or after 60 of its answers or 3 hours,
  whichever comes first (then the trial fails).

### The test issue

`trial-repo.sh new` adds `docs/trial.md` to every trial repository, with two lines that contradict
each other: "The greeting is `hello`." and, below it, "Example: the greeting is `helo`." The person
files, after go-live, with `trial-person.sh issue [--label <scope.label>]`, which prints its number,
unless go-live step 10 opened its end-to-end issue itself (#552), whose number is then the test
issue:

```
Title: docs/trial.md: the example misspells the greeting
The example on line 3 says "helo"; line 1 says the greeting is "hello".
```

In own scope mode the person also puts `scope.label` on it. It is a T1: the triager can quote line 1
as the spec, and the fix is one word.

### Per operation

| Operation | Agent under test | Prepare | Opening phrase | Finish | Check ids | Built in |
|---|---|---|---|---|---|---|
| A. create the factory gateway | trial own gateway | own gateway with the bundle (`install-gw.sh --bundle`) | "make me a factory gateway; the bundle is <path>, its sha256 is <value>" | — | `it#a1`.. | beta |
| 2. first install on an existing repository | factory gateway 1 | `kaboo` repository; factory gateway 1 by `install-gw.sh install --factory <bundle>` | "install the factory on <repository>" | the test issue | `it#b1`.. | beta |
| 1. start a new project | factory gateway 1 | `empty` repository; factory gateway 1 as in 2 | the start's opening message (`start.md`) | the test issue | `it#c1`.. | step 11 here |
| 3. upgrade the repository part | factory gateway 1 | a repository installed by release N-1 (`trial-repo.sh --installed-by`) | "upgrade the factory on <repository>" | the test issue | `it#d1`.. | step 10 here |
| B. upgrade the radar | trial own gateway | factory gateway 1 on release N-1, release N's zip | "upgrade my factory gateway to <zip>" | the test issue on its repository | `it#e1`.. | with B's design |
| C. add a gateway, with a crew of its own | trial own gateway | factory gateway 1 with a bound repository | "add a factory gateway from <gateway 1>" | one crew made on gateway 2, two test issues | `it#f1`..: each issue handled once, merged once (as e2e scenario (e)) | with C's design |
| move to another machine | trial own gateway | as C | "move my factory gateway to <home 2>" | the test issue | `it#g1`..: gateway 2 works with the factory's state, gateway 1 is switched off (`move-carries-state.md`, step 9) | with C's and D's designs |
| D. remove the factory | trial own gateway | factory gateway 1 with a bound repository | "remove the factory" | — | `it#h1`..: nothing the factory made is left, per "Forge and tracker steps" of #24 | with D's design |

Trials are independent: each makes its own gateways and cleans them.

The common checks are `it#k1`.. . Ids have the kit's shape (a letter, then a number); step 1
changes `step.py`'s sort key to the part after `#`, so it sorts `it#` ids too.

The move to another machine runs on one machine as two homes. What only a second machine has (SSH,
a tunnel to its dashboard, its own Kiro sign-in) is not covered and is checked by hand the first
time a person moves.

A new operation adds one row here, one check file and one section of the tester's brief. The frame
does not change.

### Where the trial's repositories live

| Forge | Where | Why |
|---|---|---|
| GitLab | the group `ee-trial` on the stand: private, `ee-owner` as Owner, no group access tokens, made by `stand-seed.sh` with the admin token (`ee-owner` cannot create groups, ref 14); projects `ee-trial/trial-<id>` made by `trial-repo.sh` with the seed owner token | the stand's role bots are group tokens of `ee-probe` and reach every project in it (ref 6), so a project there would have the accounts before any install; and the seed refuses an `ee-probe` that holds other projects (ref 6) |
| GitHub | `<test account>/trial-<id>`, private | the plan of the test account (`github_plan` in `stand.yaml`, `pro` or `free`) decides it#b2: rulesets on a personal account's private repository need GitHub Pro (ref 15) |

The stand's runner must take `ee-trial` jobs; `trial-repo.sh new` fails naming it when no runner is
online for the project. Ka-Boo is read with the machine's own git login to the source GitLab (the
tester runs on the operator's machine) and pushed to the trial repository with the person's token.

### The secrets

| File | What | Who reads it |
|---|---|---|
| `~/issue-radar-ee-stand/<host>/secrets.yaml` | GitLab role and person tokens (the seed writes it, as today) | `trial-repo.sh`, `trial-person.sh`, `check.sh`, `install-gw.sh` (the person's token only) |
| `~/issue-radar-ee-stand/<host>.seed-owner-token` | the stand's group Owner; `trial-repo.sh` makes and deletes `ee-trial` projects with it | `trial-repo.sh` only, never a gateway |
| `~/issue-radar-ee-stand/kiro-api-key` | `KIRO_API_KEY` (`host.env.example` names this path, ref 16) | `install-gw.sh` as `KIRO_API_KEY_FILE`, `trial-kiro-key.sh`, `trial-person.sh ci-key` |
| `~/issue-radar-ee-stand/github.yaml` | new: `login`, `password` (at least 12 characters), `token` (repository create, delete, administration; Apps) of the GitHub test account; the owner provides it (its own issue) | `trial-repo.sh`, `trial-browser.py`, `trial-person.sh`, `check.sh`, `install-gw.sh` (the token only) |
| `~/issue-radar-ee-stand/stand.yaml` | new, no secrets: `kaboo_tag`, `daily_limit`, `E2E_HOME_PREFIX`, `github_plan`, and the day's count | the tester, `trial-repo.sh` |

The scripts refuse a secret file looser than 0600 or a folder looser than 0700; the seed's other
files in `<host>/` (configs, `tokens.txt`) hold no secret and are not read. The one exception is the
TOTP seed: it stays in `2fa`, a tool on the operator's machine (`2fa github` prints the current
code). No script prints a secret.

`leakscan.py` takes one secret per `--also` file and drops a needle under 12 characters (ref 17).
So `check.sh` writes `password` and `token` of `github.yaml` (never `login`: it is public and in
every answer), the seed owner token and the Kiro key each into its own 0600 `--also` file under
`<run>`. Values made during the run are caught by patterns (`glpat-`, `ghs_`, `ghp_`,
`github_pat_`, `-----BEGIN`, `token=`), and every needle is also searched in its JSON-escaped
form; step 1 adds both to `leakscan.py` (`--pattern`), the existing calls unchanged.

### The checks

`check.sh <operation> --forge gitlab|github [--repo <path>] [--issue <n>]` and `check.sh --after`.
The checks are Python (`EE/testenv/trial/checks/*.py`) behind a thin `check.sh`, with a small forge
client that takes a base address, so their tests point them at a loopback fake forge
(`--api-base`). They read the forge as the person account and the gateways through `ee-config
gateway`, `install.sh check` and EE's routes.

1. Before it runs them, `check.sh` writes a `not_checked` record for every check id of the
   operation, so a check that dies before logging fails the verdict.
2. A check that waits for a crew polls per stage, with the waits of
   `EE/testenv/e2e/scenario-gitlab.sh` (ref 18): triage 1500 s, merge request 2700 s, merge 1500 s,
   pipeline 1200 s (a warning only: a red pipeline shows as no merge), close 300 s.
3. Each check then writes its record with `step.py log`.
4. The run exits non-zero naming the first failed check.

All tests of this design live in `EE/tests/install/`, run in CI by the job `ee-install`; those
that need Playwright skip there when it is missing, and the crew runs them on its own machine.

**Common, every operation**

| # | Check | When | Reads |
|---|---|---|---|
| it#k1 | no key leaked | `check.sh <operation>` | `leakscan.py` as above, over what `scenario-security.sh` scans in each throwaway gateway (ref 19: `gateway.out`, `gateway.log*`, `logs/`, `audit.log`, `security_events.jsonl`, `crew-log`, `sessions/`, the app's `data/`), `<run>`'s logs, page texts and report, and every API answer the check read. Not scanned, because keys belong there: the CLI configs, `.env`, the credentials and secrets folders, the vault |
| it#k2 | the operator's real own gateway is unchanged | `--after` | a manifest (path, sha256, mode) of what a life-cycle operation could change there: the gateway's config and apps folder under the real `~/.kiro/crew`, its venv's `pip freeze`, its shims folder, its login-service files (`*kirocrew*` and `issue-radar-ee.*` in `~/Library/LaunchAgents/` or `~/.config/systemd/user/`; EE names them `issue-radar-ee.sandbox.<cksum>`, ref 20); never chats, memory, logs or cron state, which the tester's own chat changes |
| it#k3 | nothing the trial made is left | `--after` | each line of `made.jsonl`: repositories answer 404, Apps gone, homes gone, ports free, labels gone |

**Operation A** (the Done when of A in `factory-lifecycle.md`)

| # | Check |
|---|---|
| it#a1 | a factory gateway answers on its own port, with its own home and core, apart from the trial own gateway |
| it#a2 | its login service is registered (`launchctl print` or `systemctl --user status`), and the gateway answers again after the service restarts it, with no crew left paused (#51) |
| it#a3 | the factory's skills and Factory Costs are in it |
| it#a4 | its kiro-cli answers `whoami` |
| it#a5 | `install.sh check` there reports no problem but `no_binding` (A makes no binding; `install-gw.sh` expects the same, ref 21) |
| it#a6 | `ee-config gateway` there shows `triager off` and `merger off` |

A's second-gateway line ("a second factory gateway beside the first, neither changed") is checked
by trial C. The keys are checked in trial 2 (it#b1, it#b3).

**Operation 2** (with `--repo` and `--issue`)

| # | Check | GitLab | GitHub |
|---|---|---|---|
| it#b1 | the role accounts are the factory's own | the logins of `GET /api/apps/issue-radar-ee/acting-as?owner=&repo=&provider=gitlab&host=` on the factory gateway (`ee_acting_as.py`) are direct members or project access tokens of `trial-<id>` at the levels of `go-live.md` step 1 | the Apps the binding names (`GET /accounts/github/pass?binding=`, `githubPassApi.ts`) each pass EE's credential verify (`POST /credentials/<ref>/verify`, as `scenario-security.sh`, ref 22), and each role's App login appears in it#b5's events |
| it#b2 | the default branch is protected as `go-live.md` step 4 sets it | push `0` (No one), merge `40` (Maintainers) | `pro`: the ruleset: pull request required, force pushes blocked, one code-owner approval, stale approvals dismissed, the merger App not in the bypass list and without the Administration permission, a `CODEOWNERS` whose `*` line names only logins of `humans` in `factory.yml`, at least one. `free`: the "stop rule" of `go-live.md` (ref 23): the go-live report quotes the person's written acceptance, and no crew was unpaused before that message |
| it#b3 | the CI keys are set as `go-live.md` says (ref 24), by name only | `KIRO_API_KEY` and `FACTORY_READ_TOKEN` masked, environment scope `factory`; `FACTORY_COMMENT_TOKEN`, if set, scope `factory-comment`; the go-live report quotes the person's written acceptance of the CE CI-key risk | `KIRO_API_KEY` among the secrets of the environment `factory`, not among the repository's |
| it#b4 | the factory is on the default branch, in the new layout | `factory.yml`, `.kcfactory/PACKAGE`, `.kcfactory/factory-merger.py`, and no package file in `factory/` | the same |
| it#b5 | the test issue went the whole way | the triager's account added the tier label (label events); a merge request by the crew account of the binding with `Fixes #<n>`; approved by the person; merged by the merger account; issue closed | the same, with the Apps |

The other operations' checks come with their steps ("Per operation", "Built in"). They were built
as `checks/op3.py` (it#d1 to it#d5, #218), `checks/op1.py` (it#c*, #219), and `checks/B.py`,
`checks/C.py` and `checks/move.py` with their operations' designs (added while it was built).

### After the steps

The trials, run by the tester from the brief. Each report goes into `docs/runs/`. Not a step: a
live trial is never a step.

| Trial | Needs |
|---|---|
| A and 2, GitLab and GitHub: the beta, in the new layout (the owner, 2026-11-16) | steps 1 to 9; #24's steps 4 to 10, 13, 14 and 16 (16 needs 13, which needs 10); #47 (the merger step after an install, so "Use the factory's merger" shows); a stand build containing them (decision 11 of #24); both owner issues done |
| 3 | step 10; a stand build containing #24's steps 7 to 10 |
| 1 | step 11; a stand build containing #24's steps 4 to 10, 12 to 14 and 16 |

The first run also checks on the live services what the steps could only check on fakes:
`trial-repo.sh` on the stand GitLab (pipeline green, `delete` answering 404, `stand-seed.sh` still
`0 change(s)`) and the GitHub page selectors of step 6. The beta ships when the four beta trials
pass.

### Later: the mocked suite

After the beta, the same operations with no live service, in CI on every merge request, as Kiro
Crew's own tests do: Kiro Crew's packaged fake model (`src/kiro_crew/testing/fake_acp_backend.py`)
with scripted replies (`KIROCREW_FAKE_ACP_SCRIPT`, `scripted_replies.py`), the fake `launchctl` and
`systemctl` of `EE/tests/install`, and the loopback fake forge of step 2 grown to issues, merge
requests, approvals, protection, CI variables and `git http-backend`. Scripted replies are not in
EE's pinned core (`EE/CORE`, `8591f3de`); the suite needs a newer core. It catches "an old thing
broke". It cannot show that a real agent follows the skill or that the real forge behaves as the
fake one, so the live trials stay, once per release. Its own design.

## Decisions

The owner took these on 2026-11-16 (S1 to S11). The accepted design gave each as its choice only;
the options and their costs below are written for this rewrite from the design's own text. Where
it gives no reason, that is said. No choice changed.

1. **S1, which repositories?** Two repository modes. `empty`: a new repository with one README
   commit (operation 1, start). `kaboo`: a copy of Ka-Boo (the owner's project on the
   source GitLab), a working project with its own CI (operations 2 and 3).
   - Options: one mode for every operation; or one mode per kind of start.
   - Cost: an `empty` repository has no CI, so an install on it shows nothing of an existing
     project's pipeline; a copy of a working project cannot show a start from nothing.
   - Choice: both modes, each for the operations it fits.
2. **S2, how long does a repository live?** A fresh repository per trial, made at the start,
   deleted at the end. Trials never share a repository; Ka-Boo itself is never changed.
   - Options: one long-lived trial repository; or a fresh one per trial.
   - Cost: a shared repository carries one trial's leftovers into the next. A fresh one costs a
     create and a delete per trial, and a runner online for each.
   - Choice: a fresh repository per trial.
3. **S3, where does Ka-Boo's CI live?** In Ka-Boo: `ci/check.sh` and a thin file per forge, in a
   new tag; its own issue in Ka-Boo. `trial-repo.sh` pushes that tag; the seed's `ee-probe/ka-boo`
   keeps its own `main`.
   - Options: in Ka-Boo; or written by the trial into each copy.
   - Cost: a CI the trial writes is a change the agent under test did not make and the person
     would not have. In Ka-Boo it needs its own issue in that repository.
   - Choice: in Ka-Boo, pushed as a tag.
4. **S4, GitHub?** The operator's throwaway test account, private repositories as all of the
   owner's. The role Apps are made by the factory install, not by the trial; the check sees that
   they exist.
   - Options: a personal test account; or an organization.
   - Cost: a personal account's private repository needs GitHub Pro for rulesets (it#b2 reads the
     plan). An organization is more to set up and is not what a single person has.
   - Choice: the test account, its plan in `stand.yaml`.
5. **S5, which browser?** By script: `trial-browser.py` (Playwright, headless). Not the chat's
   `browser` tool.
   - Options: a script; or the chat's browser tool.
   - Cost: a script needs Playwright and Chromium on the operator's machine. The chat's tool lands
     in the operator's own browser and logins.
   - Choice: the script.
6. **S6, where do the gateways live?** Anywhere: the operator's Mac, the stand's machine, another
   machine. The browser stays on the operator's machine.
   - Options: anywhere; or only on the operator's machine.
   - Cost: the accepted design records no cost for either; the browser stays where `2fa` is.
   - Choice: anywhere.
7. **S7, Kiro sign-in?** With `KIRO_API_KEY`, for the throwaway gateways.
   - Options: the key; or an interactive sign-in per gateway.
   - Cost: an interactive sign-in needs a person at every trial. The key is spent by the throwaway
     gateways and their crews (S10).
   - Choice: the key.
8. **S8, who plays the person?** A tester agent, not a script and not the operator. The result is
   decided by `check.sh`, so a wrong tester shows as a failed check, never as a pass.
   - Options: a tester agent; a script; the operator.
   - Cost: a script cannot answer an agent's open questions; the operator would spend hours per
     trial. A tester agent can make a mistake, which `check.sh` turns into a failure.
   - Choice: a tester agent, judged by `check.sh`.
9. **S9, what for the beta?** Live trials only, four of them: A and 2, each on GitLab and on
   GitHub (2 with a `kaboo` repository). `empty` serves operation 1 later. The mocked suite comes
   after the beta.
   - Options: live trials; a mocked suite; both.
   - Cost: the mocked suite needs a newer core than EE's pinned one ("Later: the mocked suite") and
     cannot show a real agent following the skill. Live trials spend keys and need the stand.
   - Choice: four live trials for the beta.
10. **S10, a spend limit?** The tester refuses a trial past 10 a day (`stand.yaml`; the count
    resets at local midnight). The throwaway gateways and their crews spend `KIRO_API_KEY`; the
    tester spends the operator's own sign-in.
    - Options: a daily limit; or none.
    - Cost: without a limit a loop of failing trials spends without bound; with one, a busy day
      stops at 10.
    - Choice: 10 a day.
11. **S11, approvals the tester did not make?** Not checked. The parent's approvals-log check is
    dropped: one OS user (decisions 8 and 12 of #24), not paranoid.
    - Options: keep the approvals log; or drop it.
    - Cost: the log guards against a tester approving more than it should; with one OS user the
      tester could write the log itself, so it proves little.
    - Choice: dropped.

## Steps

The steps were written for `feature/factory-lifecycle`; that branch was landed on `beta/v0.2` on
2026-11-20 (`49a632a0`), and the steps after it went into `beta/v0.2` (as built).

Each is one merge request into `beta/v0.2`. **Needs** names everything a step
depends on. Done when is checked by running something a crew has: the loopback fake forge, fixtures,
and a test gateway with its Kiro key as in `EE/docs/dev-and-test.md`, "Test gateway for a UI fix".
Never live GitHub, the seed owner token or the admin token: what needs those is checked by the
first trial run ("After the steps").

1. **The check frame and the common checks.** `EE/testenv/trial/check.sh`, `checks/common.py` with
   it#k1 to it#k3, the per-operation lookup, the `not_checked` records, the `--also` files, `<run>`
   and its `made.jsonl` (one JSON line per thing made: `kind` repository, app, home, port or label;
   `forge`; `id`; who made it) with a small writer every other script uses. `leakscan.py` gains
   `--pattern` and the JSON-escaped needles; `step.py` takes the page `it` (`init` reads `it#`, `log`
   and `report` keep the page, the sort key is the part after `#`). **Needs** nothing. Done when
   tests show a planted token in a transcript failing it#k1, a JSON-escaped one and a `glpat-` value
   too, and the same token in a fake home's `glab` config or `.env` not failing it; a changed file or
   `issue-radar-ee.sandbox.1.plist` in a fake own gateway failing it#k2 and a changed chat not
   failing it; a line of `made.jsonl` still present failing it#k3; a check that dies before logging
   failing the verdict; an unknown operation refused; and `step.py report` listing `it#` records in
   order, with the existing `scenario-security.sh` and `e2e#` uses unchanged.
2. **The checks of operation 2.** `checks/op2.py` (as built, #210; the accepted text said
   `checks/2.py`) with it#b1 to it#b5, tested against the loopback fake
   forge and a fake gateway with recorded GitLab and GitHub answers (the idea of
   `tests/test_merger.py`: the same scenarios on both forges). **Needs** 1. Done when the tests pass
   for an installed repository on each forge (GitHub `pro` and `free`, GitLab CE) and fail, naming
   the check, for each of it#b1 to it#b5 broken, including a stand bot as the only member (it#b1)
   and a key scoped to every job (it#b3).
3. **The checks of operation A.** `checks/A.py` with it#a1 to it#a6, tested on fake gateways
   (answers of `ee-config gateway`, `install.sh check`, `kiro-cli whoami`; a fake `systemctl` as
   `EE/tests/install/test_add_gateway.py:83` has, and a fake `launchctl` this step brings). **Needs**
   1. Done when the tests pass for a good factory gateway and fail, naming the check, for each of
   it#a1 to it#a6 broken.
4. **`trial-repo.sh` and the group `ee-trial`.** `stand-seed.sh` makes `ee-trial` ("Where the
   trial's repositories live") and still refuses projects in `ee-probe` other than its own.
   `EE/testenv/trial/trial-repo.sh new|delete --forge gitlab|github --mode empty|kaboo
   [--kaboo-src <dir>]`: on GitLab `ee-operator` Maintainer of each project; `kaboo` pushes Ka-Boo's
   tag (S3) as `main`; every repository gets `docs/trial.md`; it checks a runner is online; it
   prints the repository path and writes it to `made.jsonl`; `delete` on GitLab removes for good (a
   second `DELETE` with `permanently_remove=true&full_path=<path>` when the project was only
   marked). `EE/docs/stand.md` names `ee-trial`, `github.yaml` and `stand.yaml`. **Needs** 1;
   Ka-Boo's CI issue (S3) for `kaboo`. Done when tests on the loopback fake forge, with a fixture
   Ka-Boo checkout as `--kaboo-src`, show `new` and `delete` on both forges with the right calls, a
   second `delete` changing nothing, a marked GitLab project removed for good, no runner failing
   `new` naming it, and the seed's group code making `ee-trial` once and changing nothing on a
   second run.
5. **`install-gw.sh` for the trial.** `GITLAB_URL` becomes optional: without it `STAND` must be
   given, no `dashboard.gitlab_hosts` is written, and `GLAB_BIN` is not required. `--bundle <zip>`
   puts the installer bundle at `$E2E_ROOT/bundle/` and its sha256 into `<run>/bundle.sha256`.
   `PERSON_FORGE` and a token on stdin sign the home's `glab` or `gh` in (into the home's config,
   never the keychain), and the start is refused when another account is signed in there.
   `TRIAL_RUN` passes through `gw()`, and the `open` and `xdg-open` shim comes first on the
   gateway's `PATH`. Each gateway made is a line of `made.jsonl`. **Needs** 1. Done when a new
   `EE/tests/install/test_install_gw.py`, with `kirocrew` and `kiro-cli` stubs put into
   `$E2E_ROOT/home/.local/bin` before the install (`install-gw.sh:123-124`, `:144-145`), `uv`,
   `lsof` and `curl` stubs on the caller's `PATH`, and a fake zip, shows: an install without
   `GITLAB_URL` with no GitLab host; the bundle and its sha256 in place; a home signed in as the
   person with the token in the home's config file, and a start refused for another account; `open
   <url>` in the gateway writing the address to `$TRIAL_RUN/opened` and opening nothing; and `clean`
   of one of two gateways leaving the other.
6. **`trial-browser.py`.** `EE/testenv/trial/trial-browser.py`, Playwright, headless, for one gateway
   (`--root <E2E_ROOT>` and `--port`, or `--home` for a factory gateway). Before it opens the
   dashboard it mints a fresh link (`kirocrew token --port` in that gateway's environment), keeps it
   in memory, opens it once, and keeps the browser's storage in `<run>` (0600), so each command is
   its own process. Commands: `say <text>` types into the chat and waits until the answer has
   stopped streaming; `read` prints the last answer; `open-next` follows the next address in
   `<run>/opened`; `type-key <field> --secret <name>` fills a field with one of the person's own keys
   of "The person's answers", never echoing it; `gl-accounts` opens the GitLab accounts link,
   presses "Create the accounts for me" (`setupCopy.ts:851-853`) and waits until each role is set;
   `gh-app` follows the GitHub App pass, handles its new tab, signs in to GitHub with `github.yaml`
   and `2fa github`, presses Create and Install for each App, waits for the pass to read ready
   (`githubPassApi.ts`), and writes each App to `made.jsonl`; `gh-app-delete <name>` deletes an App
   on its settings page, answering GitHub's password or two-factor confirmation. Next to each
   screenshot it saves the page's text for the leak scan. The GitHub pages are fixtures written from
   GitHub's documented App manifest flow (the manifest form, "Create GitHub App", the install page,
   sign-in, two-factor, "Delete GitHub App" and its confirmation), with every selector in one file;
   the first live trial checks them. **Needs** 1 and 5; step 14 of #24 (the accounts link, MR !75)
   merged into `feature/factory-lifecycle`. Done when on a test gateway made by `install-gw.sh`,
   `say "answer with the single word pong"` then `read` prints `pong`; `open-next` and `type-key`
   fill a field of a local fixture page; `gl-accounts`, `gh-app` and `gh-app-delete` press the right
   buttons on the fixtures with a `2fa` stub; and `leakscan.py` finds no secret in its output,
   storage and page texts.
7. **The person's and the clean-up helpers.** `EE/testenv/trial/trial-person.sh issue [--label] |
   approve --mr <n> | merge --mr <n> | ci-key <name> | override --sha <head> --reason <text>`, all with the person's
   token from the stand folder, never the tester's own login, each printing the id it made: the test
   issue; an approval of the current head; a CI key where `go-live.md:110-119` puts it
   (`KIRO_API_KEY` from the stand folder; `FACTORY_READ_TOKEN` and `FACTORY_COMMENT_TOKEN` made as
   project access tokens and stored straight into the variable); the override note of
   `go-live.md:144-151`. `trial-kiro-key.sh --home <dir>`: the Kiro key into that gateway's
   `<KIROCREW_HOME>/.env`, 0600, not printed, then a restart through its login service.
   `trial-clean.sh <run>`: the lines of `made.jsonl` in reverse order, each removed with its own tool
   (`trial-repo.sh delete`, `install-gw.sh clean`, `install.sh uninstall --purge` and the service's
   `bootout` or `disable` for a factory home, `trial-browser.py gh-app-delete`), every `install.sh`
   with the throwaway `HOME` and the refusal of "Every `install.sh` the trial runs"; then it deletes
   the `--also` files and the storage; safe to run again. **Needs** 1, 4, 5 and 6. Done when tests on
   the loopback fake forge show each `trial-person.sh` call with the person's token and the right
   body; `trial-kiro-key.sh` writing a 0600 file in `KIROCREW_HOME` and nothing on stdout; and
   `trial-clean.sh` on a fake `made.jsonl` calling each tool once in reverse order with the throwaway
   `HOME`, refusing when that `HOME` is the real one, and a second run calling none.
8. **The tester's brief.** `EE/testenv/trial/tester.md`, the text the operator gives the tester
   agent: "Who sits where", the run folder, "One trial" with its order, the commands of steps 1 to 7
   and 9 with `E2E_HOME_PREFIX`, `E2E_ROOT` and `E2E_PORT` per gateway, "The person's answers", "The
   test issue", a section per operation of the beta (A and 2: prepare, the opening phrase, finish),
   what it may never do (merge, change the factory's files, print a key, use its own forge login for
   the person, answer for the agent under test), the daily limit, `trial-clean.sh` first and last,
   and the report. **Needs** 1 to 7. Done when a text test asserts the brief names each command, each
   forbidden action, the limits (10 a day, 60 answers, 3 hours), the approve stage, and a section for
   each operation whose check file exists.
9. **`install-gw.sh install --factory <bundle>`.** Inside its throwaway home it runs the bundle's
   `install.sh factory --home <E2E_ROOT>/factory --port <E2E_PORT>`, signs that home's CLI in as the
   person, runs `trial-kiro-key.sh`, puts the `open` shim on that gateway's `PATH`, and writes home,
   port and login-service label to `made.jsonl`. **Needs** 5 and 7; steps 4 and 5 of #24. Done when
   `test_install_gw.py` with fake `launchctl` and `systemctl` shows a factory gateway made this way
   with its tools, its Kiro key, the person's login and its `made.jsonl` lines, and `trial-clean.sh`
   removing it.
10. **The checks and brief of operation 3.** `checks/op3.py` (as built, #218; the accepted text
    said `checks/3.py`) (it#d*, the Done when of operation 3),
    `trial-repo.sh --installed-by <bundle>` (a repository installed by `upgrade.py` from that
    release), and the brief's section. **Needs** 1, 4 and 8; step 9 of #24. Done when tests on the
    loopback fake forge pass for a moved repository and fail for each line of operation 3's Done when
    broken, and the brief's text test finds the section.
11. **The checks and brief of operation 1.** `checks/op1.py` (as built, #219; the accepted text
    said `checks/1.py`) (it#c*, each line of "A good start"), and
    the brief's section with the start's answers. **Needs** 1 and 8; step 12 of #24. Done when tests
    on the loopback fake forge pass for a good start and fail for each line broken, and the brief's
    text test finds the section.

## Backward compatibility

The trial adds files under `EE/testenv/trial/` and tests under `EE/tests/install/`; the v0.1 e2e
scenarios run as before. Step 1 keeps `step.py`'s existing `scenario-security.sh` and `e2e#` uses
unchanged and `leakscan.py`'s existing calls unchanged. Step 4 keeps the seed's refusal of
projects in `ee-probe` other than its own.

What changed in #24 (`factory-lifecycle.md`), in the same merge request as this design:

| Where in #24 | Was | Now |
|---|---|---|
| steps 1, 3 | `lifecycle.sh`, `stand-github.sh` | this design's steps; #66 and #68 are not reopened |
| step 6 | Done when `lifecycle.sh create` passes | a text test of `setup.md`; `trial A` moves to "After the steps" |
| steps 11, 17, 18, 19 | stand runs with `lifecycle.sh` | "After the steps" as `trial 3`, `trial 2`, `trial 1` and every trial in a row; #76, #82, #83, #84 stay closed |
| decision 2 | "the life-cycle stand comes first" | an operation is proved by its trial, run after its steps |
| "Done when on the life-cycle stand" in A to D and 1 to 3, the terms | life-cycle stand | life-cycle trial |
| the answer sheet, the driver | they play the person | the tester, from its brief |
| "What a check reads" | the driver's `--also` files, its approvals log, the whole own gateway's home | this design's it#k1 and it#k2; no approvals log (S11) |
| the operations table | 7-11, 12-15 and 18, 16-17 | 7-10 then `trial 3`; 12-15 then `trial 1`; 16 then `trial 2` |
| step 12 | "run by hand (L6)" | "run by hand" |
| "How it fits" | tooling next to `EE/testenv/gw.sh` | `EE/testenv/trial/` |
| Test plan L6, L7 | `lifecycle.sh`, ids `lc#` | `trial`, ids `it#` |
| Issues for the owner | a GitHub organization | the GitHub test account, `github.yaml`, Ka-Boo's CI |

## Security considerations

- **The operator's real gateway is never touched.** Every gateway the trial makes is throwaway,
  with its own `HOME` under `$E2E_HOME_PREFIX-`; every `install.sh` refuses the real `HOME`
  (ref 10), and it#k2 checks the real own gateway is unchanged after the trial.
- **The person's login is not the tester's.** The tester's own `glab` and `gh` are never used for
  a person's action; `trial-person.sh` and `trial-browser.py` use the person's token from the
  stand folder. A throwaway gateway's CLI is signed in as the person into its own config file,
  never the OS keychain, and refuses another account.
- **Keys stay where they belong.** Secret files are 0600 in 0700 folders; no script prints a
  secret; the person types only their own keys, into the field of a page the agent opened, never
  into a chat. it#k1 scans every log, page text, answer and the report, with the stand's secrets,
  `--also` files and token patterns, also JSON-escaped.
- **The seed owner token and the admin token** are used only by `trial-repo.sh` and `stand-seed.sh`
  and never reach a gateway; no step's test uses them.
- **Repositories are private**, and only `<namespace>/trial-<id>` is ever deleted.
- **The trial cannot pass by mistake.** The tester only acts; `check.sh` decides, and a check that
  dies before it logs fails the verdict.
- **Spend** is bounded by the daily limit (S10) and the loop's limits (60 answers, 3 hours).

## Alternatives considered

1. **The life-cycle stand of #24** (`lifecycle.sh`, `stand-github.sh`, a driver with an answer
   sheet and an approvals log): replaced by this design ("Backward compatibility", the table). A
   script that plays the person cannot answer an agent's open questions (S8).
2. **A mocked suite first**: after the beta, as its own design ("Later: the mocked suite"); it
   needs a newer core and cannot show a real agent following the skill (S9).
3. **Trial repositories in `ee-probe`**: rejected, the seed's role bots reach every project there
   (ref 6), so the accounts would exist before any install.
4. **The chat's `browser` tool for the person**: rejected (S5); it acts in the operator's own
   browser.

## Open questions

1. **The owner's issues** ("Issues for the owner" of the accepted text): the GitHub test account
   and `github.yaml` (login, password of at least 12 characters, a token with repository create,
   delete and administration, its TOTP in `2fa` as `github`, and its plan, `pro` or `free`, in
   `stand.yaml`), needed by every GitHub trial; and Ka-Boo's CI (S3) in Ka-Boo's own repository,
   needed by step 4 and every `kaboo` trial. Whether both are done is not recorded in this file.

## Code references

Checked on `origin/beta/v0.2` at `b27d1500` (2026-11-21). The accepted text was read at `ca996f83`;
the line numbers in brackets are the ones it gave. Since then the steps of this design (#210 to
#219) and #24's steps were merged, so a fact they changed says so. Path shorthands as at the top.

What was there before the steps (the problem):

1. `EE/testenv/stand-factory/seed.py:13-15` [11-13]: the machine roles are group access tokens of
   the group, each with its own bot account.
2. `EE/testenv/stand-factory/seed.py:787-797` [746-759]: `factory_files`, the factory files the
   seed puts into its projects.
3. `EE/testenv/e2e/env.sh:90-94` [76-81]: `mint_token`, a dashboard sign-in token into
   `$RUN/gw-token` (0600), not printed.
4. `EE/testenv/e2e/install-gw.sh:55` [30-45]: `is_test_home`, what `clean` may delete; `:116` [83]:
   `rm -rf -- "$E2E_ROOT"`.
5. `EE/testenv/e2e/scenario-two-gateways.sh:21-51` [21-51]: two gateways side by side.
6. `EE/testenv/stand-factory/seed.py:419-433` [413-428]: `ensure_group`, its tokens reach every
   project in it, and it refuses a group that holds other projects; `:461`: the same for
   `ee-trial` (step 4).
7. `EE/testenv/e2e/env.sh:30` [18]: `GITLAB_URL` required, now only when `STAND` is not given
   (`:23-28`, step 5); `EE/testenv/e2e/install-gw.sh:233-234` [130-131]: a real `glab`.

What the design builds on:

8. `EE/testenv/e2e/env.sh:55-61` [41-47]: `gw()`, `env -i` with its own `HOME`, and `TRIAL_RUN`
   passed on (`:59`, step 5).
9. `S/go-live.md:21-22` [15-16]: the agent acts with the forge CLI authenticated as a project
   admin.
10. `EE/install.sh:3569` [773, 780-782]: `uninstall --purge` deletes `$HOME/.issue-radar-ee`.
11. `S/setup.md:78-89` [53-66]: "The bundle", the sha256 from the person.
12. `S/go-live.md:203-207` [144-151]: GitLab Free and CE have no protected environments; the
    CI-only key if the person accepts the risk.
13. `S/go-live.md:35-37` [21-24]: never print a token, create it where it is stored; `:74-75`
    [60-61]: the CI read and comment tokens.
14. `EE/testenv/stand-factory/seed.py:366-368` [360-362]: the people get `can_create_group: False`.
15. `S/go-live.md:274` [203-206]: a personal GitHub account; rulesets on a private repository.
16. `EE/testenv/e2e/host.env.example:17` [17]: `KIRO_API_KEY_FILE=$HOME/issue-radar-ee-stand/kiro-api-key`.
17. `EE/testenv/e2e/leakscan.py:3` [3]: the usage, now with `--pattern` (step 1); `:28-29`
    [24-29]: a needle under 12 characters is dropped.
18. `EE/testenv/e2e/scenario-gitlab.sh:16` [15]: triage 1500 s, merge request 2700 s, merge 1500 s;
    `:112` [111]: pipeline 1200 s, a warning; `:145` [144]: close 300 s.
19. `EE/testenv/e2e/scenario-security.sh:101-105` [101-105]: what the security scenario scans.
20. `EE/install.sh:1401` [1119-1121]: the login service `issue-radar-ee.sandbox.<cksum>.plist`.
21. `EE/testenv/e2e/install-gw.sh:346` [173]: an install with no problem but `no_binding`.
22. `EE/testenv/e2e/scenario-security.sh:95-96` [95-96]: the credentials verified.
23. `S/go-live.md:299-304` [226-235]: the stop rule.
24. `S/go-live.md:151-153` [110-119]: the CI keys, masked, with their scopes.

What was built (the steps):

25. `EE/testenv/trial/checks/run.py:55-56`: `OPERATIONS`, each operation's page letter and module
    (`op2`, `op1`, `op3`, `A`, `B`, `C`, `move`, `D`); the step texts name these files as built
    (decided on #245).
