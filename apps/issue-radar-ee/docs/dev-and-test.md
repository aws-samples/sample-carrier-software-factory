# Development and test environments

`issue-radar-ee` relies on app agent routes
([kirodotdev/KiroCrew#17015](https://github.com/kirodotdev/KiroCrew/pull/17015)):
an app lists in `app.json` which of its routes agents may call, and agents call
them through the core `app_request` tool. With that in place a running gateway
needs no other change to the Kiro Crew core. The backend tests run against a
core checkout too (see `run-tests.sh`); `core-patches/` holds no patch for it
(#644). Patch 0001 (the core's crew tools pointed at `issue-radar-ee`) was
removed with the move to v0.13.1 (#455), and patch 0002 with #644
(`docs/modules/core-boundary.md`). The PR is not merged yet;
[Until #17015 is merged](#until-17015-is-merged) says how to run on its branch
meanwhile.

How the app reaches its crew:

- `app/issue-radar-ee/app.json` declares
  `"agentRoutes": ["GET /crew", "PUT /crew/work", "PUT /investigation"]`.
- The crew brief (`src/kirocrew_ee/issue_radar/backend/crew_brief.md`) tells the crew to read its ledger with
  `app_request` `GET /crew` and to record with `PUT /crew/work`. The app checks
  that the calling session is the crew's own session.

Verified on 2026-11-07 on a gateway built from the #17015 branch: a crew took a
real issue on the stand GitLab, claimed it, wrote a test and the fix, opened an
MR and kept its ledger, with 4 `app_request` calls and no core crew tool.

## Until #17015 is merged

No Kiro Crew release has app agent routes yet. Only the development core
(step 2 of "Development environment") runs Kiro Crew built from the PR branch.
The supported release core named in `CORE`
(`0.14.0`, #587) and every test gateway run stock Kiro Crew without app agent routes,
and their crews use the `ee-crew` command. Everything else on this page stays the
same.

Build it once into its own venv, outside `~/.kiro/crew`:

```bash
git clone https://github.com/kirodotdev/KiroCrew.git kc-17015 && cd kc-17015
git fetch origin pull/17015/head:pr-17015 && git switch pr-17015
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e . -e ../issue-radar-ee
```

Use this `.venv` as `VENV` for `testenv/gw.sh`. The API calls in the test
environment need no dashboard build. To open the dashboard in a browser, build
and stage the frontend once: `cd website && npm ci && npm run build && cd .. &&
.venv/bin/python -m kiro_crew.frontend stage .`.

Keep it current:

- The PR branch moves while it is reviewed. Refresh with
  `git fetch origin pull/17015/head && git reset --hard FETCH_HEAD` in that
  checkout; the editable install picks the change up on the next gateway start.
- Our code is synced with upstream `main` through `sync-upstream.sh`
  (`docs/upstream-sync.md`), independently of the PR branch: the app runs on
  the core in the PR venv.
- The 59 commits `main` gained since the branch's base do not matter for this
  app: nothing in #17015 touches Issue Radar.

When #17015 merges, switch the development core to a release that contains it.

If the PR changes shape in review (field name, tool name, the session key the
handler reads), the two places to follow are `agentRoutes` in
`app/issue-radar-ee/app.json` and the "Your ledger tools" section of the crew
brief (`src/kirocrew_ee/issue_radar/backend/crew_brief.md`).

## Development environment

The code is in this repo: backend `src/kirocrew_ee/issue_radar`, frontend
`ui/issue-radar-ee`, tests `tests/`. Edit it here like any other code.

1. Install the app into the Kiro Crew venv from the section above (or any venv
   with a Kiro Crew that has app agent routes):

   ```bash
   uv pip install --python <kc-17015>/.venv/bin/python -e .
   ```

2. Run the backend tests against a separate Kiro Crew checkout of the #17015
   branch with the core's `dev` dependency group installed (pytest, PyJWT,
   boto3). Keep it apart from the gateway's venv, which has no pytest:

   ```bash
   git -C <KiroCrew clone> worktree add --detach <kc-verify> <#17015 head>
   cd <kc-verify>
   uv venv --python 3.12 .venv
   uv pip install --python .venv/bin/python -e . --group dev -e <issue-radar-ee>
   cd <issue-radar-ee> && bash run-tests.sh <kc-verify>
   ```

   Frontend: `bash ui/port-tests.sh` inside the `website/` of a Kiro Crew
   checkout with `npm ci` done. It typechecks the fork and its own tests
   (`ui/tsconfig.ee.json`) and runs the frontend tests; `run-tests.sh` does
   neither. Details: `docs/modules/ui.md`, "Tests".

3. Run the same suite against the supported stock release named in `CORE`
   (`v0.14.0`). `tools/stock-core.sh` makes the test core: a detached worktree of
   the tag and a uv venv with the core's `dev` group and this repo installed
   editable. `v0.14.0` has no core patch, so the test core is the plain release,
   which is what every install of it runs (crews use `ee-crew`, T20):

   ```bash
   bash tools/stock-core.sh <KiroCrew clone> <kc-stock>   # once; needs the tag fetched
   bash run-tests.sh <kc-stock>
   ```

   Until #455 the release `v0.12.0` was kept passing too, with its core patch and
   without it. That patch was removed with #644, and EE no longer runs on `v0.12`.

   The test core's venv has the app installed editable from the checkout you ran
   the script from. To test another branch or worktree on the same core, reinstall
   it first: `uv pip install --python <kc-stock>/.venv/bin/python -e <checkout>`.

   CI runs the `CORE` release in the job `ee-backend-cores` (`.gitlab-ci.yml`)
   after every merge into the default branch, with the core-coupled tests below
   (until #455 also `v0.12.0` with its patch and without it). The test core is cached per core, and
   only a default-branch pipeline writes the cache. On a merge request the check
   `ee-backend` runs the `CORE` release only, with the tests the change reaches
   (#98, #99), and the check `ee-backend-core` (`.gitlab/checks.yml`, #189) runs
   the same script as `ee-backend-cores` on the `CORE` release, the core-coupled
   tests included, when the change touches what they read (`src/`, `test*/`,
   `CORE`, `core-patches/`, `run-tests.sh`, `tools/stock-core.sh`).

   The dev core and the `CORE` release must pass before a merge. On a stock core 4 more tests are skipped,
   with the reason printed (`-rs`): they drive the core's own crew MCP tools, which
   that core points at the built-in `issue-radar`. Code that needs a core function
   the release lacks goes through `backend/core_compat.py`
   (`docs/modules/core-boundary.md`, "Release core").

   The tests need `git` and `jq` on `PATH` (macOS has both in `/usr/bin`; on Linux
   install the `jq` package). The GitHub merger tests run the merger's `--jq`
   projections through `jq` and fail, not skip, without it.

4. Try a change live in the test environment below.

Upstream fixes to Issue Radar come in through `sync-upstream.sh`; see
[`docs/upstream-sync.md`](upstream-sync.md). Keep upstream's file layout and
names where you can: the closer a shared file stays to upstream, the fewer
conflicts the next sync has.

### No test reaches a code host

`tests/ee/conftest.py` is staged next to every backend test (`tests/ee`,
`tests/up`, `tests/inpkg`; not `tests/install`, which runs no app code), and its
guards are on for each of them without opting in:

- the network, inside the test process, from the moment the file is imported: a
  connection, a datagram or a name lookup that is not loopback is refused, no
  proxy is used and a tunnel through one is refused;
- the resolvers of `gh`, `glab` and `az` raise, a stub of each that only fails
  (exit 97) is first on `PATH`, and starting a program of those names from the
  test process is refused unless it is a stub or a stand-in in a test's own
  temporary folder;
- git is held to local repositories (`GIT_ALLOW_PROTOCOL=file`, also for the git
  the app starts with an environment of its own);
- the app's own HTTP helpers (`ee_creds.open_no_redirect`, `_http_post`) raise
  until a test installs its fake.

A refusal raises `RealForgeCall` and is recorded: a test in which one happened
fails at its end even when the code under test caught the error. A test fakes
the answers it needs. One that needs the real function behind a guard asks for
it by fixture (`real_http_seams`, `real_forge_cli_resolvers`); the resolver
tests in files that come from upstream are named in `_RESOLVER_TESTS`; a test
that provokes a refusal on purpose asks for `refusals`.
`tests/ee/test_no_real_code_host.py` fails when a guard is off, and names no
real host itself. A test that fails with `RealForgeCall` needs a fake, never a
looser guard. Not covered: what a child process does on its own.

### No test leaves a gateway running

A run of `tests/install` leaves no stub gateway alive, whether it passes, fails or
is cut off by SIGTERM or SIGHUP (#489, `tests/install/gateways.py`). Each stub
gateway holds a lock on a file named by its pid for as long as it runs. The
`factory` fixture's teardown, the end of the session and the signal handler stop
every gateway whose lock is still held, by that pid and its process group, and
then the signal ends the run as before. A pid whose lock is free is never
signalled, and nothing is stopped by its name, so no process of another run or
a real gateway is touched. Not covered: a SIGKILL to the run, which no process
can catch. `tests/install/test_no_gateway_left.py` checks the three ways.

### The core-coupled tests, also on the release core

`tests/core-coupled` (372 tests of the core itself: its radar tools, the install
receipt, the facade and route scans) is not run by `run-tests.sh` (CI's
`ee-backend-cores` runs it after `run-tests.sh` on all three release cores after merge, and
`ee-backend-core` on the `CORE` release on a merge request that touches what it reads) and has no
guard of its own: run from its own folder it is unguarded. Run it staged in
`test/eefork/` with all the other backend tests. The in-package tests have to be
there too, because the facade scan reads them. From the checkout, with `CORE`
the test core of step 2 (development) or step 3 (the release, `v0.14.0`):

```bash
CORE=<kc-dev or kc-stock>; STAGE=$CORE/test/eefork
rm -rf "$STAGE"; mkdir -p "$STAGE"; touch "$STAGE/__init__.py"
cp tests/up/*.py tests/ee/*.py tests/core-coupled/*.py "$STAGE/"
for f in tests/inpkg/test_*.py; do cp "$f" "$STAGE/test_inpkg_${f##*/test_}"; done
(cd "$CORE" && HOME=<an empty folder> KIROCREW_ISSUE_RADAR_APP=issue-radar-ee \
  .venv/bin/python -m pytest -q --no-cov -p no:cacheprovider -n 4 -rfX \
  test/eefork/test_install_receipt.py test/eefork/test_issue_radar_crew_mcp_tools.py \
  test/eefork/test_issue_radar_facades.py test/eefork/test_issue_radar_http_routes_surface.py \
  test/eefork/test_issue_radar_investigation_tool.py test/eefork/test_mcp_core_more_coverage.py)
```

Some of these tests cannot pass for a separate app named `issue-radar-ee`. They
are listed with the reason in `tests/ee/core_coupled_expected.py`, and
`tests/ee/conftest.py` marks them as expected failures, strictly: one that passes
fails the run. Nine are expected on every core, 24 more on a core whose own
radar tools cannot target a fork (the release). The files themselves come from
upstream and are not edited.

What to expect (measured 2026-11-11):

| Core | Result |
|---|---|
| development | 363 passed, 9 expected failures |
| stock `v0.12.1` | 339 passed, 33 expected failures |

Any failure is new and needs a look. Six of the 24 are the tests of the core's
`issue_radar_record_investigation` tool, which on the release belongs to the
built-in radar. The Investigate button used to rely on that tool; it now stores
its findings through the app's own `ee-crew investigation`
(`docs/modules/core-boundary.md`, "The Investigate chat"), proved by
`tests/ee/test_ee_investigate.py` on both cores. The guards are on for these
tests as for the rest; they fake their transports and none needs a real function
behind a guard.

## Test environment

A second, isolated Kiro Crew gateway on this machine, next to your own, with the
app installed and a crew working a real repository on the workshop stand's GitLab.
The helpers are in `testenv/`.

### Before you start

- **Run it from your terminal**, or from a Kiro Crew chat whose agent runs
  without a sandbox. Two can apply: Kiro Crew's own (`agent.sandbox`, `auto` by
  default) and kiro-cli's (`{"sandbox": true}` in a kiro-cli settings file
  under `~/.kiro/settings/`); `false` in that file alone does not turn
  the first one off. Inside either, the test gateway cannot start its own sandbox
  (`foreign_sandbox`), refuses to mint a token, and `ps` is blocked. Check with
  `/bin/ps -p $$` (on macOS also
  `uv run python -c "import ctypes,os;l=ctypes.CDLL('/usr/lib/libSystem.dylib');print('sandboxed' if l.sandbox_check(os.getpid(),None,0) else 'not sandboxed')"`).
- **Keep the test home outside `~/.kiro/crew`**, for example
  `~/.kirocrew-ee-test`. Under `~/.kiro/crew` kiro-cli does not start
  (`getcwd: Operation not permitted`, `spawn EPERM`).
- **Use the real `glab`.** A `glab` wrapper that signs in through your company's single
  sign-on and pins `GITLAB_HOST` (for example `~/.local/bin/glab`) sends the crew to that
  sign-in page. Link the real `glab` binary the wrapper starts instead:
  `ln -sf <path to the real glab> $GW_HOME/bin/glab`.

### 1. The gateway

```bash
export GW_HOME=~/.kirocrew-ee-test VENV=<kc-17015>/.venv APPROVAL=yolo
bash testenv/gw.sh setup
bash testenv/gw.sh cli app install app/issue-radar-ee
bash testenv/gw.sh cli config set agent.apps_trusted '["issue-radar-ee"]'
bash testenv/gw.sh cli app enable issue-radar-ee
bash testenv/gw.sh cli config set dashboard.gitlab_hosts '["<stand gitlab host>"]'
bash testenv/gw.sh start
bash testenv/gw.sh token
```

`--approval yolo` (from `APPROVAL`) is accepted only for a non-default
`KIROCREW_HOME`, which is this test home. Without it the crew's shell commands
wait for an approval nobody gives and are declined after 180 s.

`VENV` must be the venv you installed into: `gw.sh` puts it first on `PATH`,
otherwise another `kirocrew` earlier on `PATH` starts instead.

### 2. A repository on the stand

`testenv/stand-seed.sh` (T9) seeds the stand's GitLab from this machine with
root's token: the people `ee-owner` (group Owner; its token stays with the seed),
`ee-operator` (Developer) and `ee-reporter` with personal tokens, one group access token per machine role (automation, crew
Alpha, triager, merger) in group `ee-probe`, and `ee-probe/calc` and
`ee-probe/ka-boo` with the factory and a protected `main`.
The tokens land in `~/issue-radar-ee-stand/<host>/secrets.yaml` (0600), next to
one ee-config per project. Details: `testenv/stand-factory/README.md`.

Bind the test gateway with the rendered config, after adding the stand host to
its `dashboard.gitlab_hosts` and the `merger` key's value to its **Settings →
Secrets** as `IR_EE_MERGER_TOKEN` (the config reads the merger from the vault):

```bash
bin/ee-config plan  ~/issue-radar-ee-stand/<host>/stand-calc.yaml
bin/ee-config apply ~/issue-radar-ee-stand/<host>/stand-calc.yaml
```

That writes the credentials, forge, binding, roles, crews (Alpha and the triage
crew), shims and the merger step; `GET /acting-as` (section 4) then shows one login
per role. The older single-login setup (one `glab` login in `identities.json` for
every role) no longer works on the stand: the merger is a bot token of its own,
and the app refuses a crew and the merger on one login (`role_login_shared`).

### 3. A crew

With `R='"owner":"ee-probe","repo":"calc","provider":"gitlab","host":"<host>"'`:

```bash
bash testenv/api.sh POST /connect '{"url":"https://<host>/ee-probe/calc"}'
bash testenv/api.sh POST /crews "{$R,\"name\":\"Probe\"}"          # note the crew id
bash testenv/api.sh POST /crew/pause "{$R,\"id\":\"<id>\",\"paused\":false}"
bash testenv/api.sh POST /crew/wake "{$R,\"id\":\"<id>\"}"
```

A GitLab repo needs `provider` and `host` in every call; without them the app
answers `repo_not_connected`.

The crew's shell has the operator's environment, so tell it how to reach the
stand in the crew's operator instruction (`extra_prompt`, set with
`PUT /crew`): export `GLAB_CONFIG_DIR`, `GIT_CONFIG_GLOBAL`, `GITLAB_HOST` and
`PATH=$GW_HOME/bin:$PATH` before every `glab` and `git` command.

### 4. Check the result

- The crew's ledger: `bash testenv/api.sh GET "/crew?owner=ee-probe&repo=calc&provider=gitlab&host=<host>&id=<id>"`
  shows the claim and implement events and the item's phase.
- The transcript: `$GW_HOME/sessions/dashboard_crew-<id>.jsonl` shows the
  `app_request` calls.
- The forge: the claim comment on the issue and the MR by `ee-probe-crew`.
- Who each role acts as: `bash testenv/api.sh GET "/acting-as?owner=<group>&repo=<project>&provider=gitlab&host=<host>"`.

Stop with `bash testenv/gw.sh stop`. Pause the crew first
(`/crew/pause` with `"paused":true`) so a restart does not wake it.

## Test gateway for a UI fix

How a crew reproduces a UI bug and shows its fix: its own test gateway on this machine,
built from its worktree, bound to a stand project, driven by `playwright-cli`, with
screenshots, console and network as evidence. One crew, one gateway, one port. It uses
the e2e kit (`testenv/e2e/`, README there) and runs in about ten minutes.

Do not touch any other gateway on the machine, and not `ee-probe/ka-boo` (the beta
instance's project).

### Before you start

The machine's settings are in one file, `${IR_EE_TESTENV:-~/.config/issue-radar-ee/testenv.env}`,
made once by a person from [`testenv/e2e/host.env.example`](../testenv/e2e/host.env.example).
Without it, stop and say so.

```bash
. "${IR_EE_TESTENV:-$HOME/.config/issue-radar-ee/testenv.env}"
/bin/ps -p $$ >/dev/null 2>&1 && echo "ps: ok" || echo "ps: blocked"
(cd "$KIROCREW_SCRATCH" && playwright-cli -s=probe open https://example.com >/dev/null 2>&1 \
  && playwright-cli -s=probe screenshot 2>&1 | grep -q '###' && echo "browser: ok"; playwright-cli -s=probe close >/dev/null 2>&1)
df -h "$HOME" | tail -1                       # at least 3 GB free; one test home takes about 1.5 GB
```

- `ps: blocked`, or `browser` not ok (`Target crashed`): the agent runs in a sandbox
  (Kiro Crew's own, `agent.sandbox`, on `auto` by default, or kiro-cli's,
  `"sandbox": true` in a kiro-cli settings file). `install.sh` refuses
  when it cannot list processes (`refusing: cannot list processes (pgrep); nothing
  was changed`) and Chromium does not start. Only the person turns it off; stop and say so.
- At most `E2E_MAX_GATEWAYS` test gateways at a time. Count them first:
  `for p in $(seq $E2E_PORT_FIRST $E2E_PORT_LAST); do curl -s -m 2 -o /dev/null http://127.0.0.1:$p/api/health && echo $p; done`.
- zsh does not split a command kept in a variable: use a function,
  `p() { playwright-cli -s=<task> "$@"; }`, not `P="playwright-cli -s=<task>"; $P ...`.

### 1. A port and a project

Take the first free port from `E2E_PORT_FIRST` up. Its offset picks the stand project:

| Port | Project | Config |
|---|---|---|
| first | `ee-probe/calc` | `$STAND/stand-calc.yaml` |
| first + 1 | `ee-probe/calc2` | `$STAND/stand-calc2.yaml` |
| first + 2 | `ee-probe/calc3` | `$STAND/stand-calc3.yaml` |
| the rest | none | for screens that need no repository |

### 2. The zip of your commit (about 2 minutes)

Commit first: the build takes `git archive` of the commit, and the UI as the commit carries it
(#410). A change to a UI source commits its rebuild with it:
`bash tools/build-ui.sh "$IR_EE_KC_CLONE" --website "$IR_EE_WEBSITE"`, then commit. For a "before"
shot, build the base commit into a second folder the same way.

```bash
SLOT_DIR=$KIROCREW_SCRATCH/ui-e2e        # everything of this task; gone when the session ends
mkdir -p "$SLOT_DIR/zip"
bash tools/build-release.sh --ref "$(git rev-parse HEAD)" --out "$SLOT_DIR/zip" > "$SLOT_DIR/build.log" 2>&1
(cd "$SLOT_DIR/zip" && shasum -a 256 -c SHA256SUMS)
```

Build from the commit's sha, not `HEAD`, and check the build took it:
`grep 'built from' "$SLOT_DIR/build.log"`. A commit made while the build runs is not in
the zip.

For before/after, install the "before" zip, shoot, then `install-gw.sh stop` and run
step 3 again in the same `E2E_ROOT` with the "after" zip: it upgrades in place, about 2
minutes, and keeps the binding and the test issues (step 4 is not needed again).

### 3. The gateway (about 6 minutes, quiet for long stretches)

```bash
export GITLAB_URL STAND KIRO_API_KEY_FILE GLAB_BIN
export E2E_PORT=<your port> E2E_ROOT=$E2E_HOME_PREFIX-<task>-<port>
export ZIP=$(ls "$SLOT_DIR"/zip/issue-radar-ee-*.zip)
mkdir -p "$E2E_ROOT" && chmod 700 "$E2E_ROOT"
(bash testenv/e2e/install-gw.sh install > "$SLOT_DIR/install.log" 2>&1; echo "EXIT rc=$?" >> "$SLOT_DIR/install.log") &
```

Run it in the background and look every minute or two. The script itself prints little;
each step writes its own log in `$E2E_ROOT/run/`:

| Log | Step | Normal |
|---|---|---|
| `install-kirocrew.log` | Kiro Crew, then the KAS engine | 2 minutes, then up to 2 more with no new line |
| `install-ee.log` | the zip's `install.sh all` | under a minute |
| `kiro-whoami.txt` | kiro-cli signed in by the key file | `Authenticated with API key` |
| `gateway.out`, `check-install.txt` | the gateway, `install.sh check` | `no_binding` is the one problem left |

Done at `EXIT rc=0` in `install.log`. Never run it with `bash -x`: the trace writes the
dashboard sign-in token into the log.

### 4. The binding and the test data (ports with a project only)

```bash
bash testenv/e2e/install-gw.sh config "$STAND/stand-calc<N>.yaml"
```

Good: `apply ... error=0`, `second plan ... create=0 update=0`. This also starts the
crews Alpha and Triage on the project; they spend Kiro credits until step 6.

Issues for the screen under test, through the kit's helpers (no token by hand):

```bash
. testenv/e2e/env.sh; P=$(enc ee-probe/calc<N>)
I=$(gl reporter POST "projects/$P/issues" --data-urlencode "title=[e2e <task>] ..." \
      --data-urlencode "description=Test data for <task>, safe to close." | jq -r .iid)
gl automation PUT "projects/$P/issues/$I" --data-urlencode "add_labels=factory,tier::4"
```

`reporter` files as `ee-reporter`; `automation` may create labels (`tier::3`, `tier::4`
are design tiers). Note every issue you make. `gl` reads the tokens from the test home,
so it works only after the `config` above (before it: `awk: can't open file
.../stand/secrets.yaml`).

A screen that shows GitLab files (an image in an issue, a download link) needs files on
the stand. A crew does not upload a file of its machine: the agent policy blocks it, and
another way to send the same bytes is still the same upload. The stand seed uploads a
test picture and a log file to each calc project once and writes their paths to
`$STAND/attachments.json` ([stand-factory README](../testenv/stand-factory/README.md)).
Put those paths into the issue as GitLab writes them:

```bash
PIC=$(jq -r --arg p ee-probe/calc<N> '.[$p].picture' "$STAND/attachments.json")
LOG=$(jq -r --arg p ee-probe/calc<N> '.[$p].file' "$STAND/attachments.json")
I=$(gl reporter POST "projects/$P/issues" --data-urlencode "title=[e2e <task>] attachments" \
      --data-urlencode "description=Picture: ![e2e-picture]($PIC) File: [e2e-sync.log]($LOG)" | jq -r .iid)
```

No `attachments.json`, or no entry for your project: the seed has not run since it
learned attachments. Stop and say so; the person runs the seed once (it keeps
everything else as it is).

### 5. Click, screenshot, console, network

The sign-in link goes from a 0600 file to the browser and never into a chat, a log or
an MR:

```bash
. testenv/e2e/env.sh && mint_token
(umask 077; printf 'http://127.0.0.1:%s/?token=%s' "$E2E_PORT" "$(cat "$RUN/gw-token")" > "$SLOT_DIR/signin.url")
mkdir -p "$SLOT_DIR/shots"
p()     { playwright-cli -s=<task> "$@"; }
ref()   { p snapshot 2>&1 | grep -E "$1" | grep -oE 'ref=[a-z0-9]+' | head -1 | cut -d= -f2; }
clean() { sed -E 's/token=[A-Za-z0-9._~-]+/token=<x>/g; s/eyJ[A-Za-z0-9._-]{20,}/<jwt>/g'; }

p open --idle-timeout 0 "$(cat "$SLOT_DIR/signin.url")" >/dev/null 2>&1
p resize 1600 1000 >/dev/null 2>&1
p goto "http://127.0.0.1:$E2E_PORT/apps/issue-radar-ee" >/dev/null 2>&1; sleep 6
# A fresh home shows the core's onboarding and its update offer over the page first.
for pat in 'switch "Send anonymous usage heartbeat" \[checked\]' 'button "Continue"' 'Skip all setup' 'Remind me tomorrow'; do
  r=$(ref "$pat"); [ -n "$r" ] && p click "$r" >/dev/null 2>&1; sleep 1; done

p click "$(ref 'button "#<iid>')" >/dev/null 2>&1; sleep 5        # to the screen under test
p screenshot --filename="$SLOT_DIR/shots/01-before-click.png"
p console  2>&1 | clean > "$SLOT_DIR/shots/console-before.txt"
p requests 2>&1 | clean > "$SLOT_DIR/shots/requests-before.txt"
p click "$(ref 'button "<the button under test>"')" >/dev/null 2>&1
sleep 3;  p screenshot --filename="$SLOT_DIR/shots/02-after-3s.png"
sleep 12; p screenshot --filename="$SLOT_DIR/shots/03-after-15s.png"
p console  2>&1 | clean > "$SLOT_DIR/shots/console-after.txt"
p requests 2>&1 | clean > "$SLOT_DIR/shots/requests-after.txt"
p close; rm -f "$SLOT_DIR/signin.url"
```

- Console and network are part of the evidence, every time. `requests` numbers each
  call with its status; `request <n>` shows one in full (through `clean`). A quick view:
  `grep -E "\[(POST|PUT|DELETE)\]|=> \[[45]" requests-after.txt`. Pictures, scripts and
  styles are "static" and left out: `p requests --static` lists them too.
- What a screenshot cannot tell (the address of a link, its style, what a download
  answers) a script in the page can. Put it in a file and run `p eval "$(cat probe.js)"`;
  a long script inline in the command can be refused before it runs. The style is part
  of the check: on #37 a file link worked but looked like plain text.
- Known noise on a test gateway: three console errors for `GET /api/instances` 403.
- A click that times out (`TimeoutError: Timeout 5000ms`): something covers the page.
  Take a screenshot and look before you retry.
- Look at every shot before it leaves the machine: no token, key or password in it.
- "Connect a repository" asks for a token in a password field: bind with step 4 instead.
- A red `dial tcp ...:443: i/o timeout` on a page is the network to the stand. Check
  `curl -s -m 15 -o /dev/null -w '%{http_code}' $GITLAB_URL/api/v4/version` (401 means
  reachable) and run the step again before you call it a bug.

Look at each shot yourself before you say the fix works: open the PNG with your file
reading tool, the way you read a source file, and check the screen shows what the MR
says. A shot of the onboarding, a sign-in page or an empty list is a failed step, not
evidence.

Crop each shot to the screen under test first; the full page shows the stand's host
name in the top left (`sips -c <h> <w> --cropOffset <y> <x> shot.png` on macOS). Then
attach the shots to your MR from your worktree (#323; the shim sends them as your crew):

```bash
ee-crew picture <MR number> --state before --caption "the Issues page before the fix, fixture data" 01-before.png \
  --state after --caption "the same page after it: the count and the list agree" 02-after.png
```

It uploads each picture (PNG, JPEG, GIF or WebP, at most 10 MB, at most 4) to your own
project and adds them to the MR's description under "Screenshots", one line each,
`- **<state>**, <caption>: <picture>`, with a "before" above its "after" (#500). Each
picture needs its own `--state` (`before`, `after`, or `only` for a new screen) and
`--caption`: what the screen is and what to look at, and that the data is a fixture when it
is. A file name the section already holds is refused: give each shot its own name. The AI
review reads every picture and checks it against what the MR says; the
merger needs an image there ([AGENTS.md](../../../AGENTS.md), "The merge request"). Say
in an MR note what each shot shows; the `.txt` files go in that note when they show the
bug. Use no other upload call: the gateway refuses a file sent with `-F file=@...` (the
core's data-egress rule). The command works only on an open MR your crew opened. When you
cannot take a shot or `ee-crew picture` is refused, say so in one comment on the issue,
quote the command and its answer word for word, and set `crew: needs human` at once;
never hand a person a picture you can attach.

### 6. Clean up, always

```bash
set -a; . "${IR_EE_TESTENV:-$HOME/.config/issue-radar-ee/testenv.env}"; set +a   # clean reads E2E_HOME_PREFIX
export E2E_PORT=<your port> E2E_ROOT=$E2E_HOME_PREFIX-<task>-<port>
bash testenv/e2e/install-gw.sh clean   # stops the gateway, deletes $E2E_ROOT; copy $E2E_ROOT/run first if you need its logs
```

Not `rm -rf`: the agent policy blocks it. `clean` deletes only a test home: a folder
under `$E2E_HOME_PREFIX-` that `install-gw.sh` marked, after its gateway is down.

An idle test gateway still runs its crews: stop it as soon as the shots are taken. Close
the issues you made on the stand, or list them in your report.

### If it fails

| Sign | Cause | What to do |
|---|---|---|
| `/bin/ps: Operation not permitted`, `Target crashed` | the agent sandbox | stop, tell the person |
| `install.log` empty, rc 1 | a step failed; its output is in `$E2E_ROOT/run/` | read the last log of the table in step 3 |
| no new line in `install-kirocrew.log` for minutes | the KAS engine download | wait; give up after 10 minutes |
| `gateway did not come up` | port taken or a start error | `$E2E_ROOT/run/gateway.out`; take the next port |
| `agent_not_ready` | the key file is missing or wrong | stop; ask the person, never look for another key |
| `The browser '<task>' is not open` | the playwright session ended | `mint_token`, then `p open` again |
| `gl` answers 401 | a stand token expired | ask the person |
| `Blocked: ... data-exfiltration pattern` | a command that would upload a file of the machine, or text that only looks like one | test data: do not upload, use the seed's attachments. Your shots: attach them with `ee-crew picture` (step 5), never with `-F file=@...`, which this rule refuses. If no file was involved, reword and report the over-block |
| `blocked by rule local-destructive-rm-rf-root` | `rm -rf` of an absolute path | `install-gw.sh clean` |
| `clean: ... not a test home` | `E2E_ROOT` is not under `$E2E_HOME_PREFIX-`, or holds other files | check `E2E_ROOT`; never widen it; a person deletes the folder |
| no `$STAND/attachments.json` | the seed ran before it made attachments | stop; the person runs the seed once |
| `glab refused: automation_read_only` | a call that runs as automation (`IR_EE_ROLE=automation`); since #379 not a crew's own chat, which is its crew in any folder | run it from your crew's chat or worktree; a file elsewhere is passed by its path |
| `glab refused: ... the gateway's list of chats does not name it` | a subagent of the crew, outside the crew worktree, on a connected repository (#379) | run it from the crew's own chat, or inside the worktree |
| `clean: E2E_HOME_PREFIX is not set` | the settings file was sourced without `export` | `set -a; . <testenv.env>; set +a`, then `clean` again |
| the screen needs a project with no open issues | `calc` always has some | count with `gl reporter GET "projects/$(enc ee-probe/calc2)/issues_statistics"`; bind that project too (`install-gw.sh config "$STAND/stand-calc2.yaml"`) and pick it in the repository menu at the top left of the rail; it is not under "Connect repo" |
| the "after" page still shows the old behaviour | the zip was built from an older commit | `grep 'built from' build.log`; build again with the sha |
