# Installing Issue Radar EE

Issue Radar EE is a Kiro Crew app. This file is inside the release zip
`issue-radar-ee-<version>.zip`; every command below runs from the folder the zip
unpacks to. `<version>` names the stock Kiro Crew release it is built for:
`0.1.3+kc0.14.0` runs on Kiro Crew `0.14.0` (the desktop app and the one-line
install), and on any other release tag of the same commit; `install.sh` says so
when it sees one. `kirocrew --version` prints your version.

On another Kiro Crew, an install stops before it changes anything, and the
message names both versions (#170); the upgrade of a factory gateway replaces
its core instead (#468):

- `install.sh all` and `install.sh app`: `refusing: this bundle is built for Kiro
  Crew 0.14.0 and this Kiro Crew is 0.13.1; install the Issue Radar EE release
  built for 0.13.1, or run again with --any-core to try this one; nothing was
  changed`.
- `install.sh factory` on an existing factory gateway: `refusing: the factory's
  core is kirocrew 0.13.1 and this zip is built for 0.14.0; an install keeps the
  core: the upgrade moves the gateway to 0.14.0 (...), or use the zip built for
  0.13.1; nothing was changed`.
- `install.sh factory upgrade`: `core: this bundle is built for Kiro Crew 0.14.0
  and the factory runs 0.13.1: the upgrade replaces the core ...`, and the upgrade
  goes on ([Upgrade the factory gateway](#upgrade-the-factory-gateway)). Only a
  bundle that names no Kiro Crew is refused there (`upgrade failed at step check:
  this bundle is for another Kiro Crew`), and the gateway keeps running.

This release has no
core patch: crews use the `ee-crew` command on every install ("What the core
patch would add" below).

Where the zip comes from: until the project has a release page, the person who
built it (`tools/build-release.sh`) hands you the zip together with its
`SHA256SUMS` file. Get the two from them, not from a chat paste or a mirror.

## What you need

- macOS or Linux (tested: macOS 15 on Apple silicon, Amazon Linux 2023).
- Kiro Crew of that version, either way:
  - the **desktop app** from the Kiro Crew download page (`.dmg` on macOS),
    installed and signed in. Most people have this one: start with
    [the desktop app](#install-on-the-kiro-crew-desktop-app);
  - or the **one-line installer** (`cli.sh`), for a server or a terminal-only
    machine: [the one-line installer](#install-with-the-one-line-installer).
- `git` 2.31 or newer, `curl` and `unzip`; `patch` too for the optional core
  patch of the one-line install. macOS has them all. On Amazon Linux 2023:
  `sudo dnf install -y patch git unzip`.
- Node.js 22.12 or newer, which the one-line install's agent setup (step 4) asks
  for: `brew install node` on macOS, `sudo dnf install -y nodejs22` on Amazon
  Linux 2023.
- `glab` for GitLab, `gh` for GitHub, for the code hosts your crews work on:
  - macOS: `brew install glab gh`.
  - Amazon Linux 2023, gh: `sudo dnf install -y 'dnf-command(config-manager)'`,
    `sudo dnf config-manager --add-repo https://cli.github.com/packages/rpm/gh-cli.repo`,
    `sudo dnf install -y gh`. glab: install the `linux_amd64.rpm` of the latest
    release from <https://gitlab.com/gitlab-org/cli/-/releases> with
    `sudo dnf install -y <rpm file>`.

  The app wraps the programs it finds when the gateway starts. One you install
  later in a folder only root can change (a package in `/usr/bin`) is found at
  its first call; one elsewhere (a Homebrew of your own) at the gateway's next
  start (`kirocrew restart`), as is a recorded one that is gone (#498). The setup check names a
  missing one, like `git_missing`: `glab_missing` for a GitLab forge, or on a
  gateway with no forge yet when `dashboard.gitlab_hosts` names a GitLab;
  `gh_missing` for a GitHub forge (#233).
  `install.sh factory` ends with "This machine still needs: ..." for git, that
  program and kiro-cli, and `install.sh factory config` refuses, keeping the
  bundle, while git or the program of the bundle's code host is missing.
- If your GitLab shows a company sign-in page before it answers, and you reach it
  through a local sign-in proxy on your own machine: add `via: http://127.0.0.1:<port>`
  to that forge in the config (`docs/modules/config.md`, "A GitLab behind single
  sign-on"). Any program on the machine can listen on that port while your proxy
  is not running, and would get the role tokens. When your sign-in expires, the
  app says so; sign in again.
  A config moved to another machine keeps `via`: start the proxy there on the
  same port before you apply it, or take the line out.
- If your GitLab refuses git over HTTPS and takes it only over SSH with your own
  key: add `git_ssh: git@<its SSH host>` to that forge in the config
  (`docs/modules/config.md`, "A GitLab that takes git over SSH only"). The code
  host then sees every fetch and push of the app and the crews as you; set the
  default branch so that nobody may push to it directly.
- An account that can run Kiro: crews are Kiro agent sessions, so Kiro Crew's
  agent engine must be installed and signed in (step 4).

## The factory gateway (the permanent path)

The factory runs in a gateway of its own, next to the Kiro Crew you use every
day (design #24, operation A). One command makes it and keeps it running:

The EE zip comes inside the installer bundle (`kirocrew-factory-<commit>.zip`,
as `ee/<zip>`); unpack it there, so that `install.sh` finds the bundle two
folders up:

```bash
cd kirocrew-factory-<commit>/ee
unzip issue-radar-ee-0.1.3+kc0.14.0.zip && cd issue-radar-ee-0.1.3+kc0.14.0
bash install.sh factory                 # home ~/kirocrew-factory, the first free port from 5490
carrier open kirocrew-factory           # opens its sign-in page in your browser
```

**`carrier`** (#282). `install.sh factory` puts the command `carrier` in `~/.local/bin` and keeps
the EE folder of the release it installed in `<home>/carrier/ee` (replaced at each install and
upgrade), so the bundle may be deleted afterwards. `carrier` lists the factories of this machine
(name, port, release, whether it runs, home; for one that runs its triager, merger and
repositories); `carrier open|restart|stop|start|check [<name>]` act on one, named by its home's
folder name (its home when two share that name), or left out when there is one. When it has no browser it can open (over SSH, or
Linux with no `DISPLAY`) `carrier open` prints the one-time link for this machine first, then the tunnel command for a browser on
another machine. With no terminal (an agent runs it) it prints no link with a token, anywhere: the address of Issue Radar EE,
which a browser already signed in to this gateway opens, and that `carrier open <name>` in your own terminal prints the
one-time link (#683).
`uninstall --purge` of the last factory removes `~/.local/bin/carrier`; another program of that
name is left alone.

Unpacked elsewhere, name the bundle's folder: `--package DIR`.

A new home with no `--port` takes the first free port from 5490 up (never your own
gateway's or another factory gateway's) and prints it; a home made before keeps its
own. `--port N` names another. Every later command (`factory restart`, `stop`,
`signin`, `upgrade`, `install.sh check --home <home>`, `ee-config ... --home
<home>`) reads the port from the home, so none of them needs `--port` (#274).
`install.sh check` without `--home` (and without `KIROCREW_HOME`) checks your own
gateway; its first line names the gateway it checks, and the next one names the
factory homes listed in `~/.issue-radar-ee/factories` with the command that checks
each (#329).

What it makes, and nothing else:

- **Its own home and port**: data, kiro-cli home, temp folder and port of its
  own (`--home DIR`, `--port N`); the shims and secrets of that gateway go to
  `~/.issue-radar-ee/gw/<12 hex>/`.
- **Its own core**, `<home>-core`: a Python venv with the Kiro Crew version
  this zip is built for, made with Kiro Crew's own installer, the same one as
  step 1 below (`https://download.crew.kiro.dev/cli.sh --version <that version>`,
  which checks the signed release feed and the wheel's SHA-256), with
  `auto_update` off, no offer of Kiro Crew's own update (the gateway's environment
  sets `KIROCREW_CDN_BASE=https://127.0.0.1:9`, where nothing listens: every update
  check fails, so the dashboard shows no "Update available", no dot and no pill, and a
  copied update command would move the core to a version this zip is not built for;
  the factory's upgrade moves it, #652; `install.sh check` names a service file
  without it) and no approval cards (`agent.dangerously_skip_permissions`:
  nobody sits at a factory gateway to answer one; the core's safety rules and the
  crews' sandbox still hold, #304), and a copy of the tools' skills folder,
  `<home>/factory-skills`, in `skills.extra_paths`, so every chat of the gateway lists the
  factory skill (roots already set stay, #299). The copy lies outside `<home>/apps`: the core
  counts a skill there as an app's own and leaves it out of a chat's short skill list (#460). A Python it provisions goes to `<home>-core-python`. Never
  `pip install kirocrew`: that name on the public index is not Kiro Crew's. The
  installer runs with a HOME of its own inside the factory home and with `pipx`
  hidden from its PATH (the other tools of that folder stay), so your own gateway's core, your `kirocrew` command and its
  self-update are not touched. `IR_EE_KC_INSTALLER` names a local copy of
  `cli.sh` for a machine that cannot reach that host. After the install the core
  is asked its version; another one than the zip's is refused. The bundle check
  still runs a `python3` of the machine (`IR_EE_PYTHON` names another one).
- **Nothing merged or triaged until you say so**: each repository connected there starts
  with merging and triage off, turned on in its Merging and triage block (#568).
- **Its own `kirocrew`**, `<home>/bin/kirocrew` (#384): a small script that runs
  `<home>-core` with this home, port and profile, whatever your shell sets. The closing lines
  name it ("Program:"): give that path to a tool that asks where `kirocrew` is, such as Kiro
  Crew's SSH tunnel connection to a factory gateway on a server. It is written with the login
  service's file (install, upgrade), so it runs with what the service runs; a restart
  keeps both. It goes with the home. `ee-config --home` and `carrier` use it.
- **The installer's tools** of the same bundle (design #24, decision 6): every
  file its `SHA256SUMS` lists except the EE zip (skills, templates, the
  package, `ee-docs/`) goes to `<home>/apps/issue-radar-ee/data/package/`,
  replaced as a whole on every run, so a chat in the factory gateway has the
  tools of its radar's release. A bundle that does not match its `SHA256SUMS`
  is refused before anything is made. The sums catch corruption only: whoever
  swaps the bundle can swap them too (check the bundle's own sha256 against
  the release page first; `carrier` checks the release tag instead,
  `skills/kirocrew-factory/setup.md`, "The check").
- **Factory Costs** (`apps/factory-costs/` of the bundle: `app.json`,
  `README.md`, `assets`, `backend`, `ui/dist`, `ui/icons`), installed from
  `<home>/app-src/factory-costs/`, added to `agent.apps_trusted` and
  `agent.apps_trusted_local`, and enabled. It reads the repositories the radar serves, with
  nothing to configure for a code host (#319) and none for its bot accounts: the radar names them per
  repository (#548). Go-live step 8 only verifies it.
- **A login service**: on macOS a LaunchAgent
  `~/Library/LaunchAgents/issue-radar-ee.factory.<number>.plist`, loaded with
  `launchctl bootstrap` and restarted with `launchctl kickstart`; on Linux a
  systemd user unit `issue-radar-ee-factory-<number>.service`, run with
  `systemctl --user`. It starts the gateway again at every login and after a
  crash; the gateway is never a process of your terminal. On a Linux server
  where you are not logged in, run `loginctl enable-linger` once so that user
  services keep running.
- **No user services** (#358): a Linux whose systemd has none (no `systemctl`,
  a systemd older than 226 such as Amazon Linux 2's 219, or no user bus in
  `/run/user/<uid>` although lingering is on) gets no service. The gateway runs
  as a process group of its own, its pid in `<home>/factory.pid`, and is
  not started again after a reboot or a crash. The
  install and `factory start` say so in one line before they do anything, with
  the command that starts it: `bash install.sh factory start --home <home>`.
- **An old glibc** (#375): Kiro Crew's built-in engine needs glibc 2.28. On a
  Linux with an older one (Amazon Linux 2: 2.26) the factory's core is installed
  without it (Kiro Crew's installer with `--no-kas`), and the install says so in
  one line before it makes anything: there the factory's agents run on
  `kiro-cli` only, which must be signed in on that machine. A home an earlier
  release left half made there (its core folder marked, no gateway) is finished
  by running the same command again.

Several factory gateways can run on one machine: each needs its own `--home`
and `--port`. `install.sh` keeps a list of the factory homes it made, with
their ports (`~/.issue-radar-ee/factories`), and refuses a port another factory
gateway uses, your own gateway's port, and a sandbox's home.

- `bash install.sh factory signin` mints a sign-in link with the factory's own
  core and opens `http://127.0.0.1:<port>/apps/issue-radar-ee?token=...` in your browser; the link
  is never printed. Your browser gets a small page that leads to the link, never
  the link itself, so the link is not in the list of processes that other users
  of the machine can read. The page is in the factory's `tmp` folder, which only
  you can open, and it is deleted 30 seconds later (#637). On a server without a browser, open your own
  tunnel and run `bash install.sh factory signin --print` in your own SSH
  terminal (it prints only to a terminal).
- `bash install.sh factory restart` restarts it through the service; on a
  gateway that `factory stop` stopped, it starts it and says in one line that it
  had been stopped (#337).
  `bash install.sh factory stop` stops it until the next `install.sh factory`,
  `factory start` or `factory restart`, and says "stopped" only once the service is off and the
  port is closed. `factory signin` on a stopped gateway says it is stopped and
  names `factory start`. `bash install.sh factory start` starts the installed gateway
  as it is, and changes nothing when it already runs.
  `carrier restart|stop|start <name>` run these from the home's copy (#282).
  `factory stop` and `factory restart` (#574) first tell the factory to stop (no crew takes new
  work, no step starts), name the crew turns and steps that still run and wait for them with no
  time limit; Ctrl-C leaves the gateway running and the factory stopped, with the line that lets
  it work again. `--force` ends the gateway at once, as before, and names what it cut. A shell
  that cannot ask the gateway (no dashboard token: an agent's shell, a sandbox) is refused with
  nothing changed. `factory start`, `factory restart` and `install.sh factory` end the Stop that
  `factory stop` asked for, never a person's. `carrier` refuses `stop` and `restart` without
  `--force` on a home kept from a release before this, which stops at once.
- On a Linux with user services these commands need the user's systemd. A shell with no user
  session (an agent's shell, `su`, cron) finds it in `/run/user/<uid>` when it
  is there; otherwise the command stops with one sentence and does nothing:
  run it in an SSH or desktop login of that user, or turn lingering on
  (`loginctl enable-linger <user>`).
- The shims go first for the crews' login shells too: a `ZDOTDIR` in the home runs your own
  zsh files, then puts them first for `zsh -l`; `BASH_ENV` (`zdotdir/bash_env`) does the same
  for `bash -lc` after your `~/.bash_profile` (#390). You add nothing to your login profile.
  Where a login shell still finds the real programs first (another shell), Setup and
  `install.sh check` report `shims_not_first_in_login_shell` and print the one line to add.
- After it starts a gateway (`install.sh factory`, `factory restart`,
  `all`), the installer reads the setup check until Kiro's agent
  engine is up: while the check names `agent_not_ready`, it reads again every
  5 seconds, for at most 2 minutes. When the engine is still not up then, it
  says `agent_not_ready after 120 s` (the engine did not start, or Kiro is not
  signed in for this gateway) and goes on; the setup check it prints shows the
  code. When your own gateway signs in with a Kiro API key, run `carrier
  kiro-key` in your own terminal: it copies the `KIRO_API_KEY` line of
  `~/.kiro/crew/.env` into the factory home's `.env` (mode 0600) and restarts the
  factory gateway (#675); otherwise sign in with `kiro-cli login`. After
  `install.sh factory` the closing lines name the one to run. `IR_EE_AGENT_WAIT` (seconds, 120) and
  `IR_EE_CHECK_POLL` (seconds, 5) change the wait (#270).
- Add `--home DIR` to each when you used another folder.
- A move to another machine pauses this gateway first:
  `bash install.sh factory pause --home DIR` waits until no crew turn runs (no
  time limit), `--now` ends the running turns at once (what they had not
  written is lost); `bash install.sh factory resume --home DIR` undoes only
  that pause. After the move, `bash install.sh factory off --home DIR` keeps
  the old gateway stopped, with merging and triage off for every repository
  and every crew paused, so a start by mistake does no work. `<home>/move.state.json` says
  where the pause stands.
- A newer bundle: `bash install.sh factory upgrade`, with a way back if a step
  fails ([Upgrade the factory gateway](#upgrade-the-factory-gateway)). A bundle
  built for another Kiro Crew replaces the gateway's core, and a failed step puts
  the old one back (#468).
- Removing it: [Uninstall](#uninstall).

## A home installed as a sandbox (converted once)

The trial install, `bash install.sh sandbox` (a second gateway on your own Kiro Crew), is gone
(#382): a factory gateway is installed one way only, `install.sh factory`, each with a core of
its own. `install.sh sandbox` now refuses and names the command below; only the start at login
of a home not converted yet still runs.

A home made by the sandbox install (its mark `.ir-ee-sandbox`) is converted once into a factory
home, from the folder of this zip:

```bash
bash install.sh factory convert --home ~/ir-ee-sandbox
```

It first prints what it will do, then stops the sandbox gateway and installs the factory
gateway in the same home: its data, its port (`sandbox.port`) and the `KIROCREW_PROFILE` it ran
with are kept (`--profile NAME`, else the sandbox's LaunchAgent's on macOS, else
`sandbox.profile`, never the one your shell sets; on an older Linux home with none of them, pass
`--profile NAME`, without which it becomes `standalone`), and the factory's login service starts it at login; the sandbox's LaunchAgent goes
once the install is done. Its core is the one beside the home, `<home>-core`, when that is this
zip's Kiro Crew version, or a new one. It refuses, changing nothing, when the core beside it is
another Kiro Crew version, another factory home has its port, another conversion of the home
runs, `pgrep` is missing, or a file it reads or writes in the home is a link. When the factory
install cannot finish, it puts the sandbox home's files back as they were, its apps included,
and leaves it stopped:
it starts nothing and leaves its LaunchAgent as it was. Its last lines name the step that
failed and the one command that starts it again as it was. Afterwards `bash install.sh factory upgrade --home <home>` upgrades it as any factory
home.

On a home not converted yet, these commands still take it: `factory convert`, `factory pause`
and `factory resume` (before a move, `skills/kirocrew-factory/gateways.md`), `factory state pack`
and `factory state report`, `check --home <home>` (with the core beside it and its
`sandbox.port`) and `sandbox run` (its start at login). Every other `install.sh factory ...`
refuses and names the conversion.

## Install on the Kiro Crew desktop app

The desktop app carries its core inside the signed app. Issue Radar EE does not
change it: crews reach the app with the `ee-crew` command the app installs
(`docs/modules/core-boundary.md`, "Without the core patch").

To try it without touching your Kiro Crew, start with
[the factory gateway](#the-factory-gateway-the-permanent-path), which has a core of its own.

1. Open Kiro Crew once and sign in (it checks Kiro's agent engine, kiro-cli, on
   first start and links to its setup). Then quit it: **Kiro Crew → Quit**.
   Closing the window may leave it running; `install.sh` refuses while its
   gateway runs and says so.
2. Check the zip, unpack it and run the installer:

   ```bash
   shasum -a 256 -c SHA256SUMS --ignore-missing
   unzip issue-radar-ee-0.1.3+kc0.14.0.zip
   cd issue-radar-ee-0.1.3+kc0.14.0
   bash install.sh all --no-wait
   ```

   It finds the app's core (through `~/.local/bin/kirocrew`, which the app puts
   there, or in `/Applications` and `~/Applications`), prints
   `status: not-patchable` and leaves the core alone, then installs, trusts and
   enables the app. If your app is somewhere else, name its core, the folder for
   this Mac's architecture (`-arm64` on Apple silicon, `-x64` on Intel):
   `KIROCREW_CORE=~/Apps/KiroCrew.app/Contents/Resources/backend-dist/kirocrew-backend-arm64 bash install.sh all --no-wait`.
   A build without an architecture suffix has `.../backend-dist/kirocrew-backend`.
3. Open Kiro Crew again, then put the shim folder first in your login profile
   (step 3 of the one-line install says why) and quit and open the app once more:

   ```bash
   echo 'export PATH="${IR_EE_HOME:-$HOME/.issue-radar-ee}/bin:$PATH"' >> ~/.zprofile
   ```
4. `bash install.sh check` prints the setup check; it exits 0 when all is green.
   On a new install it reports `no_binding` until you bind a repository: in the
   app's window open the setup page (Settings, row "Setup"), which walks you through the code
   host, one account per role and the binding (details: step 6 of the one-line
   install).

The desktop app updates itself. The update replaces the app with its core;
Issue Radar EE, its data and `~/.issue-radar-ee` stay. A zip is built for one core version: after an
update to a new version, run `bash install.sh check`, and install the Issue Radar
EE release built for that version if it reports problems. `install.sh` refuses a
zip built for another version (`--any-core` tries it anyway); another tag of the
same release commit is not another version.

Run the app from `/Applications` (or `~/Applications`), not from the download
folder: macOS starts an app that was not moved from a random temporary path, and
the shims would point at that path.

### What the core patch would add

Nothing in Issue Radar EE needs the core patch on the desktop app. It would add
one thing: the core itself naming the session that calls the app (app agent
routes, Kiro Crew PR [#17015](https://github.com/kirodotdev/KiroCrew/pull/17015)).
Without it `ee-crew` knows a crew by its folder, so an agent session of your user
can act as another crew (core-boundary.md, "Without the core patch"). A second,
patched gateway next to the desktop app is not a supported setup in v0.1. Once a
Kiro Crew release includes #17015, the desktop app gets it with its update.

`GET /setup/check` names the setup in `core.mode`, and `install.sh check` prints
it: `desktop`, `cli` (one-line install, no patch), `cli-patched` (one-line
install with the patch), `agent-routes` (a release that ships #17015), or
`restart-pending` after a `core-patch apply` or `revert` the gateway has not
been restarted for, or `cli-mixed` / `unknown` when the core patch is half
applied or unreadable; the check reports those three as problems.

## Install with the one-line installer

1. Install Kiro Crew, pinned to the version in the zip's name, and turn its
   self-update off (an update replaces the core with another version, and drops a core
   patch; see "When Kiro Crew updates itself"):

   ```bash
   curl -fsSL https://download.crew.kiro.dev/cli.sh | sh -s -- --version 0.14.0
   export PATH="$HOME/.local/bin:$PATH"
   kirocrew config set auto_update false
   ```

   If a gateway is already running, stop it: `kirocrew stop`.

2. Check the zip against its `SHA256SUMS`, then unpack it and run the installer:

   ```bash
   shasum -a 256 -c SHA256SUMS --ignore-missing   # Linux: sha256sum -c SHA256SUMS --ignore-missing
   unzip issue-radar-ee-0.1.3+kc0.14.0.zip
   cd issue-radar-ee-0.1.3+kc0.14.0
   bash install.sh all
   ```

   It does, in this order:
   - `core-patch apply`, optional: patches the installed Kiro Crew with app
     agent routes (Kiro Crew PR #17015, not in a release yet), after checking
     every file's hash, so crews use the core's `app_request` tool. A backup goes
     to `~/.issue-radar-ee/core-backup/<version>@<number>/`, one per core. Skipped, with a line saying so, when
     your user cannot write the core's files or the zip has no patch for this
     core; crews then use the `ee-crew` command, as on the desktop app. The zip
     for Kiro Crew 0.14.0 has no patch, so there this step always prints
     `status: other-core` and is skipped.
   - `app`: `kirocrew app install`, adds `issue-radar-ee` to
     `agent.apps_trusted` (other trusted apps stay), `kirocrew app enable`, in
     this order, because the core refuses to install an app whose name is
     already trusted. The gateway loads the app when it starts.
   - waits for you to start the gateway, then prints `GET /setup/check`.

3. Start the gateway as you normally do:
   - on your own machine, `kirocrew gateway` in a second terminal;
   - on a server, `kirocrew service install`, which runs it as a service and
     starts it (on Linux it asks for `sudo` to write the systemd unit).

   `install.sh all` then prints the check. Run `bash install.sh check` any time
   for the same report; it exits 0 when all is green, 3 when it reports problems
   and 1 when it could not check (the gateway is not running), so a script can
   gate on it.

   On a server with a single shell, `install.sh all` would wait while you need
   the shell for `kirocrew service install`: run `bash install.sh all --no-wait`
   in step 2 instead, start the service, then `bash install.sh check`.

   Third-party apps run with the gateway's full rights; the gateway logs a
   warning saying so. That is what `agent.apps_trusted` allows.

   On macOS the check usually reports `shims_not_first_in_login_shell`: a login
   shell runs `path_helper` (`/etc/zprofile`), which puts `/usr/bin` before the
   shim folder, so a crew that starts `zsh -l` would get the real `git`. Put the
   shim folder first at the end of your login profile, then restart the gateway:

   ```bash
   echo 'export PATH="${IR_EE_HOME:-$HOME/.issue-radar-ee}/bin:$PATH"' >> ~/.zprofile   # bash: ~/.bash_profile
   kirocrew restart
   ```

   `IR_EE_HOME` is set by each gateway for its crews, so with two gateways of one
   user each crew's login shell finds its own gateway's shims.

   Your own terminals then run `git`, `gh` and `glab` through the shims as well.
   Outside a crew or step folder the shims run the real program under your own
   login, unchanged.

4. Install Kiro's agent engine and sign in, so crews can run. Until then the
   check reports `agent_not_ready`.

   ```bash
   curl -fsSL https://cli.kiro.dev/install | bash   # installs kiro-cli (https://kiro.dev/cli/)
   kiro-cli login                                   # a browser sign-in
   kiro-cli login --use-device-flow --license pro   # instead: on a server, with your company's SSO (Identity Center)
   kiro-cli login --use-device-flow --license free  # instead: on a server, with an AWS Builder ID
   kirocrew setup --agent-only                      # Kiro Crew's own agent definitions
   kirocrew restart
   ```

   `kiro-cli whoami` shows who you are signed in as. On a server without a
   browser, an API key works instead of a login: put `KIRO_API_KEY=<key>` into
   `~/.kiro/crew/.env` (mode 0600) and restart; the gateway hands it to kiro-cli.
   Kiro Crew can also run its own bundled engine instead of kiro-cli:
   `kirocrew config set agent.kas_bundle true`, restart, then sign in from the
   dashboard: Settings → Agent Harness → Kiro Agent → Kiro sign-in (checked on
   v0.12.0).

5. Open the dashboard. `kirocrew token` prints a sign-in link for
   `http://localhost:5476` (or your `KIROCREW_PORT`). The gateway listens on
   loopback only, so on a server forward the port to your machine first and open
   the link there:

   ```bash
   ssh -N -L 5476:127.0.0.1:5476 <user>@<server>          # with SSH
   aws ssm start-session --target <instance id> \
     --document-name AWS-StartPortForwardingSession \
     --parameters '{"portNumber":["5476"],"localPortNumber":["5476"]}'   # EC2 with SSM, no SSH
   ```

   Run `kirocrew token` on the server (as the user the gateway runs as) and open
   the printed link on your machine. Never widen the gateway's listen address
   instead.

6. In the dashboard open the setup page (Settings, row "Setup"). The page lists what is
   missing and walks you through it: one account per role on your GitHub or
   GitLab (operator, automation, merger, triager, one per crew), where each token
   is kept, and which repository each binding covers.

   A self-hosted GitLab (anything but gitlab.com) must be allowed first, by its
   exact host name (`host:port` if it has a port). Then restart the gateway:

   ```bash
   kirocrew config set dashboard.gitlab_hosts '["gitlab.example.com"]'
   kirocrew restart
   ```

   The list replaces the old one, so name every self-hosted GitLab you use.

   The app's setup API can add a host without a terminal or a restart
   (`POST /forges/allow-host`, `docs/modules/config.md`), unless the GitLab is on
   a private network address (for example `10.x.x.x`): that one needs the
   command above.

   Instead of the page you can write the config as a file and apply it. Start
   from the two files in `examples/`; each field is explained there:

   ```bash
   cp examples/issue-radar-ee.yaml my-ee.yaml
   cp examples/secrets.example.yaml secrets.yaml && chmod 600 secrets.yaml   # fill in the tokens
   bash app/issue-radar-ee/bin/ee-config plan  my-ee.yaml
   bash app/issue-radar-ee/bin/ee-config apply my-ee.yaml
   ```

   `ee-config` talks to the gateway on `$KIROCREW_PORT` or 5476 (`--port` to
   change it) and says so in its first line (`gateway on port ...`); check
   it when a sandbox gateway runs next to yours. `apply` checks every account against the forge unless you pass
   `--no-verify`. A second `apply` reports only `noop`.

   **The merger's secret.** Crews run as the gateway's OS user and can read the
   files that user can read, so a merger token in `secrets.yaml`, an `env`
   variable or a token typed on the setup page lets a crew merge its own merge
   request without a person's approval. Keep it in Kiro Crew's secrets vault,
   which the crews' sandbox hides on macOS and Linux: put the token (a GitHub
   App: its private key) under **Settings → Secrets**, for example as
   `IR_EE_MERGER_TOKEN`, point the merger at it, delete the old copy and rotate
   the token:

   ```yaml
   credentials:
     stand-merger: {kind: crew-vault, name: IR_EE_MERGER_TOKEN}
   ```

   A merger token typed into the setup page (step 4) goes into the vault by
   itself (as `IR_EE_<reference>`). `GET /setup/check` warns with
   `merger_secret_crew_readable` while the merger's secret is anywhere else. The
   other roles' tokens stay readable by crews on purpose: the shims in a crew's
   sandbox read them, and none of those accounts may merge.

   **Known limits.** On stock Kiro Crew (checked on v0.12.0) a crew runs as the gateway's OS
   user and can read and write the gateway's files (the sandbox leaves the app's
   folders and the core venv writable). The vault stops a crew from reading the
   merger's token; it does not stop a crew that rewrites the gateway's code or
   the app's data, which then merges with the merger's rights. The backstop is an
   approval rule on the code host that the merger's token can neither satisfy,
   skip nor change: a GitHub ruleset that needs a code owner's review (only people
   in CODEOWNERS, no bypass, the merger without admin), or a GitLab
   Premium/Ultimate approval rule only people can satisfy (the merger a Developer
   allowed to merge, not a Maintainer, which could edit the rule; step 4 says
   which role per edition). The setup page (step 7, "Approval rule on the code
   host") says whether it is there and how to add it; `GET /setup/check` warns `forge_gate_missing`
   when it is not. GitLab Community Edition and Free have no approval rules
   (`forge_gate_unavailable`): there the merger's own check is the only gate. The
   request to Kiro Crew that would close this: `docs/upstream-requests.md`.

   <details><summary>Why `env` is not enough</summary>

   Kiro Crew loads every line of `~/.kiro/crew/.env` into the gateway's
   environment, and the agent processes and their shells inherit that
   environment (a few channel tokens excepted). A variable that names the merger
   would reach every crew's `env`.
   </details>

`GET /setup/check` says `ok: true` ("all green") only when the install is
complete, the agent engine is signed in and at least one repository is bound.
Each binding's accounts are checked by its own verify (the Verify button, or
`ee-config apply`). With both clean, new issues on the bound repositories go
through Issue Radar EE.

## What goes where

| Path | What |
|---|---|
| `~/.kiro/crew/apps/issue-radar-ee/` | the installed app (copied from `app/issue-radar-ee/`) |
| `~/.kiro/crew/apps/issue-radar-ee/data/` | its data: `roles.json` (which credential each role uses, no secret values), crews, settings |
| `~/.issue-radar-ee/` (0700) | shims (`bin/`), token caches, `secrets/`, the core-patch backup |
| `~/.issue-radar-ee/gw/<hex>/` (0700) | the same, for a gateway with another `KIROCREW_HOME` (one folder per gateway, so two gateways of one user never share shims or secrets; `GET /shims` names it) |
| the Kiro Crew venv | only the patched core files, with the optional core patch; nothing else is installed into it. A desktop app is not changed at all |
| `~/.issue-radar-ee/crew-inbox/` (0700) | the `ee-crew` requests and answers while they are in flight (no core patch) |

The shims: at every start the app writes `~/.issue-radar-ee/bin/{glab,gh,git}`,
which act as the role of the crew or step that runs them, and `ee-crew`, the
crews' ledger command on a core without app agent routes, and puts that folder
first on the gateway's `PATH`. `GET /setup/check` reports them, and which way
crews reach the app (`core.crew_channel`: `app_request` or `ee-crew`).

## Optional: AWS Secrets Manager as a credential source

A credential with `kind: aws-secretsmanager` needs `boto3`, which is not in the
zip (about 100 MB). Install it into the Kiro Crew venv:

```bash
"$(dirname "$(readlink ~/.local/bin/kirocrew)")/python" -m pip install 'boto3>=1.34,<2'
```

`kirocrew update` replaces that venv, so repeat this after an update. Every other
source (`file`, `env`, `crew-vault`, `keychain`, `glab-config`, `github-app`) works from the
zip alone; `github-app` uses the PyJWT copy in the app's `vendor/`.

## Upgrade Issue Radar EE

Stop the gateway, unpack the new zip and run `bash install.sh all` (or
`bash install.sh app`, which leaves the core patch step out). An installed app
with other files is uninstalled and installed again; its `data/` and
`~/.issue-radar-ee` stay.

### Upgrade the factory gateway

The Overview's new-version line and its Update button work only for a gateway
whose repository is on the installer's own GitLab and whose read account may
see the installer's project. Elsewhere the Overview says in one line why the
release channel cannot be read: get the bundle of the new release from the
person who gave you this one, and upgrade from it as below.

From the unpacked folder of the newer installer bundle (its `ee/` folder holds
the unpacked EE zip, as for the first install):

```bash
bash install.sh factory upgrade --home <factory home> --when-it-suits   # or --now
                                                        # --package DIR: the bundle, else two folders up
                                                        # --wait-quiet 30: at most minutes (or 90s) to wait for quiet
```

Say how the factory stops (#340). `--when-it-suits`: the running crew turns go
on to their own end and the upgrade starts after the last one, with no time
limit unless `--wait-quiet` gives one; Ctrl-C while it waits calls the upgrade
off (the factory is resumed, nothing is installed, `result` `called_off`), and
a Force pause meanwhile (`carrier pause <factory home> --force`)
ends the turns at once. `--now`: Hard stop at once, the running turns are cut
and what they had not written is lost; the crews it cut are named. In a
terminal without either option the command asks; with no terminal it refuses
and names both, except when the Update button of an earlier release runs it
from `<home>/updates/`: then it waits when it suits, at most 30 minutes, as
that release did. `--now` with `--wait-quiet`, or both modes at once, is a usage
error. A Resume or another Stop while it waits ends the wait (`quiet`, nothing
changed), and so does a gateway that does not answer `GET /gateway` for 10
minutes (`IR_EE_UP_DOWN`, seconds). The Update button on the Overview asks the
same in its dialog and waits when it suits for at most two hours.

In order: it checks the bundle against its `SHA256SUMS`, the app against its
`MANIFEST.sha256` and the bundle's Kiro Crew against the factory's core, and
notes the installed tools' commit and the problems `/setup/check` names. Then
it stops the factory on this gateway (Stop, as Pause in the dashboard or `carrier pause`: no new
crew turn or step starts) and waits until `GET /gateway` says nothing is
finishing (in the mode you chose). It stops the service, copies the app with its `data/` (the tools are in it),
Factory Costs and the service file into `<home>/upgrade-backup`, installs the
app, the tools and Factory Costs, starts the service and checks that
`/setup/check` names no problem it did not name before, and resumes the
factory (Resume). While the only new problem is `agent_not_ready`, the agent
engine is still starting: the check is read again every 5 seconds for at most
2 minutes, as after every start above; any other new problem fails the
upgrade at once, and `agent_not_ready` still there after the wait fails it
with that code and the time waited. The installer writes no repository's merging or
triage switch: each stays as it was (#568).

When the bundle is built for another Kiro Crew than the factory's core (#468),
the install step begins with the core: `<home>-core` (and `<home>-core-python`,
when Kiro Crew's installer made one) is renamed to `<home>-core.previous`, the
bundle's Kiro Crew is installed into `<home>-core` with Kiro Crew's own
installer, as `install.sh factory` makes a core, and the app is installed with
it. The old core is deleted only after the new gateway passed its check. A
failed step (`core` when the new Kiro Crew could not be installed) renames it
back before the previous release is put back, and a run that was cut off with
the old core aside puts it back first.

Before the check after the start, the upgrade prints what it waits for: how
many times it reads `/setup/check` and how far apart (#486). When a step fails
and the previous release is put back, the last line names the step, the commit
that runs again, and the Kiro Crew it runs on when the upgrade had replaced the
core (`runs again on Kiro Crew 0.12.1`). For a failed `start` or `verify` it
also names why: the last error line of the gateway's log (or that it names
none, and that `/setup/check` never answered when it did not), and where the
log of that failed start is now. That is `<home>/gateway.log.prev` when the
previous release started again, because its start moves the log aside, and
`<home>/gateway.log` when it did not start.

With the old core back, what the new core wrote in the home that the old one
does not know goes too (#485): Kiro Crew 0.13.1 and later keep an endorsed copy of each
settings file in `<home>/config-provenance/endorsed` and refuses every save
while `config.json` differs from it, and 0.12.1 writes `config.json` without
that copy. The upgrade notes which of these files the home did not have before
(`upgrade-backup/core-files-absent`) and deletes those on the way back. A home
that went back before this release still has the copy; the next upgrade to a
new core deletes it before that core's first save when the running core does
not keep one (it has no `kirocrew config pending`), and says so.

A factory that drains (#393) is drained again right after the upgrade's own
Resume, because the upgrade's Stop replaced the drain; when the new release
refuses that Drain, the upgrade still ends `ok` and prints the command to drain
it again (`carrier pause <home> --drain`). A run cut off between its
Stop and its Resume does not remember the drain.

The upgrade resumes only its own Stop. It keeps what the gateway answered for
that Stop (`stopped_by`, `stopped_at`) in `factory.state.json`; a Stop it did
not record there is a person's. A factory you stopped before the upgrade stays
stopped: on success, on a failed step and when the wait runs out. Past
`--wait-quiet`, or two minutes after the Hard stop of `--now`, it resumes its
own Stop, says how many still run, and nothing was changed; it sends Hard stop
only with `--now`. A release whose radar has no Stop
(`PUT /gateway` answers 400 or 404) is refused, nothing changed. While the
upgrade runs, the dashboard shows the Stop as "via ee-config". If you press Pause
yourself while the upgrade's Stop is on, or run `carrier pause` in the
second before it, the two cannot be told apart, and the upgrade resumes at its
end. Pause in the dashboard just before the upgrade's is told apart and kept.

The gateway must answer before the upgrade: without its problems before, the
check after cannot tell a new problem from an old one. A gateway that does not
answer is refused, nothing changed; start it with `bash install.sh factory
restart` first. A copy that cannot be made (a full disk, an unreadable file)
installs nothing and starts the gateway again.

A failed check changes nothing. A failed install, tools, start or verify step
puts the copy back (app with data and tools, Factory Costs, service file),
starts the previous release again and exits 1. If the previous release does not
start either, the copy is kept and the next run puts it back first. A run that
was cut off (a killed command, a reboot) leaves its copy marked and the gateway
stopped: the next run puts that copy back and starts it first, then upgrades;
it never starts the half-installed app. A run cut off after its Stop leaves the
factory stopped with its mark in `factory.state.json`: the next run knows that
Stop as an upgrade's own, goes on and resumes it at the end.

`<home>/factory.state.json` (0600, no secret) says how the last upgrade ended:
`result` is `ok` or the step that failed (`check`, `quiet`, `called_off`, `stop`, `core` (#468), `install`,
`tools`, `start`, `verify`; `resume` when the new release runs but did not take
the Resume; `in_progress` while a run is between its Stop and its end),
`commit` and `previous_commit` are the tools' commits after and before,
`gateway` is `running` or `stopped`, `stopped` is `upgrade` (the upgrade's own
Stop is on, with its `stopped_by` and `stopped_at`), `pending` (written just
before the upgrade sends its Stop, with `stop_sent_at`), `person` (a person had
stopped the factory before) or `null`. Exit 0 only for `ok`.

## When Kiro Crew updates itself

`kirocrew update`, or an automatic update when `auto_update` is on, builds a new
venv for the new core. The app stays installed and trusted, and it still loads:
it lives in the data home, not in the venv. The core patch does not carry over
(it was made for the old core); at the next start crews switch to the `ee-crew`
command by themselves, so they keep their ledger.

- `install.sh core-patch status` says `other-core`: a zip carries a patch for
  its own Kiro Crew version at most, and the zip for 0.14.0 carries none.
- The app's code is built for one core version. Run `bash install.sh check`; if
  it reports problems, install the Issue Radar EE release built for the new Kiro
  Crew version, or go back to the supported one:

  ```bash
  kirocrew stop
  curl -fsSL https://download.crew.kiro.dev/cli.sh | sh -s -- --version 0.14.0
  ```

To keep the version fixed, leave `auto_update` off (step 1) and do not run
`kirocrew update`.

## Uninstall

To remove the factory, an added factory gateway or the factory from one
repository, ask your agent to "remove the factory" (the skill's `remove.md`,
operation D): it shows a plan first, stops the work in flight, releases the
crews' claims, removes the repository part in one merge request a person
merges, undoes the code host's settings it may undo, and gives you the list of
what only you can delete. It runs the commands below for each factory gateway.

`install.sh uninstall` removes a factory gateway, never the gateway of the
shell you run it in: `--home` is required, and your own data home
(`~/.kiro/crew`) is refused.

```bash
bash install.sh uninstall --home ~/kirocrew-factory            # its service, app and shims (data and secrets kept)
bash install.sh uninstall --home ~/kirocrew-factory --purge    # also its home and the core install.sh factory made
```

The plain `uninstall` also ends the processes its crews started (they go with the service). It
names each: `stop: <command>, pid <n> (a process its crews started)` in its plan, and
`stopped pid <n>` in its output. On Linux the service stop may end one first: the output then
says `stopped pid <n> (...), a process its crews started (it ended with the service)`. It finds
them the way `--purge` does, below; it deletes none of the crews' folders.

`--purge` asks first (`--yes` skips the question). It deletes that home,
its `<home>-core` and what Kiro Crew's installer left beside it (`<home>-core-current`,
`<home>-core.update.lock`, `<home>-core-python`), its folder in `~/.issue-radar-ee/gw/` (shims, secrets, caches) and its line in
`~/.issue-radar-ee/factories`. Outside the home it also deletes the work folders of that
gateway's own crews (each named by its crew id: under the config's `workspace_root`, or, for a
crew record that names none, under the shims' crew folder, `~/ee-ws` unless set), the
sessions an earlier release kept in `~/workplace/kirocrew-workspace/dashboard_crew-<crew id>`,
and Kiro Crew's pointer `~/.kiro/crew/run/gateway-<port>.home` with its `.lock` when it names
that home (the lock also when the stopped gateway took the pointer away). Before those folders
go it **stops the processes its crews started** that still run: each process of your user, not
the gateway's own, whose working folder is one of those crew folders. Each gets TERM, then KILL
after 5 seconds. It ends
with "left on this machine": what stays, each with its reason (Kiro Crew's own files shared with
your gateway, kiro-cli and its sign-in, your credential files the config names). The rest of
`~/.issue-radar-ee` (`bin/`, `secrets/`, `crew-inbox/`) goes only when no other gateway folder is
left in `gw/` and your own gateway has no Issue Radar EE. A home installed as a sandbox is
converted first (`bash install.sh factory convert --home <home>`), then removed this way.

`--plan` deletes nothing: it prints what the same command would delete (`delete:`), the
processes it would stop (`stop: <command>, pid <n>`) and what stays (`stays:`), and a last line
`digest: <digest>`. It names each thing once and only what exists at that moment: after a plain
`uninstall`, a `--purge` plan has no line for the service already gone. `--confirm <digest>` (in place of `--yes`) works the plan out
again and deletes only when its digest is still that one; otherwise it prints the plan of now
and deletes nothing. A folder or process that was not in the confirmed plan is not touched: it is
listed under "left on this machine". `--confirm` runs only in a terminal (#526): it prints the
plan it checked and asks you to type `yes, delete <the home's folder name>` there; any other
answer deletes nothing, and with no terminal on its input (an agent's shell, a pipe, a script)
it refuses before anything and prints the command for your own terminal. So the factory skill's
agent never deletes a gateway: it shows you the plan and gives you the `carrier remove ...
--confirm <digest>` line to run yourself.

Every `install.sh` command that changes a gateway (`all`, `app`, `factory`,
`uninstall`) appends one line to `~/.issue-radar-ee/operations.log`: the time, the command, the
home, how it ended, the plan's digest and, for a confirmed removal, "confirmed on the terminal
by <user>" with the words typed there. The log is outside every home, so it stays after a `--purge`.

An install into your own gateway (`bash install.sh` without `factory`) has no
uninstall command. Remove it by hand:

```bash
kirocrew stop
bash install.sh core-patch revert              # only if `core-patch status` says applied or mixed
kirocrew app disable issue-radar-ee
kirocrew app uninstall issue-radar-ee          # add --purge-data to delete the app's data too
kirocrew config get agent.apps_trusted         # a JSON list; set it again without issue-radar-ee:
kirocrew config set agent.apps_trusted '["other-app"]'
rm -rf ~/.issue-radar-ee/bin                   # the shims; drop that folder from PATH in your login profile
```

The rest of `~/.issue-radar-ee` (secrets, caches) stays until you delete it,
and only when no factory or sandbox gateway still uses it.

## Revert only the core patch

```bash
kirocrew stop
bash install.sh core-patch status    # applied, absent, mixed, other-core, not-needed or not-patchable (desktop app)
bash install.sh core-patch revert    # restores every file from the backup, byte for byte
```

## Move the config to another gateway

On the old gateway:

```bash
bash app/issue-radar-ee/bin/ee-config export --with-secrets -o ee-bundle.yaml
```

The file holds the config and the values of the `file` credentials (mode
0600). Credentials of the other kinds (`keychain`, `env`, `crew-vault`,
`aws-secretsmanager`) carry only their reference: set them up again on the new
machine (the merger's `crew-vault` secret under Settings → Secrets there). Copy the file
over an encrypted channel, install Issue Radar EE on the new machine as above,
then on the new machine:

```bash
bash app/issue-radar-ee/bin/ee-config apply ee-bundle.yaml
```

and delete the file on both sides.

Both gateways can keep running. Their crews share the issues through their claims,
so each issue is worked by one crew. Who merges and who triages a repository is
said in its Merging and triage block on each gateway's Setup page (#568). A bundle
(`--with-secrets`) carries each repository's "Merges here" and "Triages here" as the old
gateway has them, so a move keeps what it did; to bring a repository over switched off,
use `--second-gateway`, or set `merger_off: true` and `triager_off: true` on its binding in
the file before the apply. Two gateways that
both do is harmless (the triager leaves issues that already have a tier, the merger
never merges twice). When you stop the old gateway for good, turn "Merges here" and
"Triages here" on for each repository on the new one.

**Into a factory gateway** (`install.sh factory`, operation C of the factory), one
command keeps that order and refuses to skip a step:

```bash
bash install.sh factory --home <home> --port <port> --gitlab-host <your GitLab host>
bash install.sh factory config --home <home> --from ee-bundle.yaml --as added   # or --as moved
```

`--gitlab-host` (repeatable) sets the core's `dashboard.gitlab_hosts` before the
gateway first starts; a new gateway needs it to reach a self-hosted GitLab.
`factory config` checks, in this order, and refuses with nothing applied when one fails:

1. `<home>` is a factory home `install.sh factory` made, and its gateway answers.
2. `ee-config gateway` there says `merges: 0 repositories`: it merges no repository yet.
3. Only the file's owner can read the bundle. `--as added` takes only a
   second-gateway bundle (`ee-config export --with-secrets --second-gateway`, its
   first line `# Second gateway: merger and triager not carried`); `--as moved`
   takes only a plain one.
4. The gateway's setup check shows git, and the program of each code host the
   bundle names (`glab` for GitLab, `gh` for GitHub); for a bundle with no forge,
   no `glab_missing` or `gh_missing` (#233). A setup check that cannot be read is
   refused like 1 to 3.
5. With `--as moved`, each secret the bundle's `crew-vault` credentials name (the
   operator's and the merger's tokens) is in place before the apply (#514). When the
   state pack given with `--state` carries a vault (made with `--with-secrets`), each
   one must be in that vault, and its value there is set in this gateway's: the
   `state unpack` after the apply lays the pack's vault in place of this gateway's,
   so a secret typed only here would be gone. With no pack, or a pack made without
   `--with-secrets`, each one must be in this gateway's vault already. The refusal
   names the missing secrets and the two ways to bring them: that pack, or
   Settings > Secrets on this gateway. A pack or vault that cannot be read is refused
   like 1 to 3.

Then it runs `ee-config apply`, then `ee-config plan --check`, which must be all
`noop`, and prints `ee-config gateway` and the setup check. It deletes the bundle
when it ends, also after a refusal or a failure, with two exceptions: a file that is
not a config bundle at all is refused and left as it is, and a refusal of 4 or 5 keeps
the bundle for the next try (it names its path, and what to install or bring). An apply whose check afterwards failed (exit 3)
still gets the plan check, and the command then fails and says so.

In a move, `--state <pack>` (with `--as moved` only) makes the crews with the ids the state
pack names (`crew_ids` of its `MANIFEST.json`), so each crew keeps its ledger and its claims
on the code host. An id another crew of the gateway holds is refused, and nothing is applied.
The pack is only read, never changed or deleted. When it carries a vault, the secrets the
bundle needs are set from it before the apply (5); `state unpack` after the apply then lays
the whole of that vault in place of this gateway's.

## Check the zip

`app/issue-radar-ee/MANIFEST.sha256` lists every file of the app, and
`install.sh` checks the installed app against it. `COMMIT` names the source
commit. The zip's own sha256 is in `SHA256SUMS`, handed over with the zip
(step 2); a changed zip could carry a matching `MANIFEST.sha256`, so check the zip
itself. Two builds of the same commit give the same zip, byte for byte.
