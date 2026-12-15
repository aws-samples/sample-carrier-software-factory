# Carrier

`carrier` is the command a person runs in their own terminal for the factory gateways of their
machine: it lists them, installs, upgrades and adds one, and runs the verbs of the bash carrier on
a home. It is the package `carrier-cli` in `carrier/`, installed by uv from the repository at a
release tag (`uv tool install --python 3.12 --force "git+<address>@vX.Y.Z#subdirectory=carrier"`). Its design
is [carrier-by-uv.md](../designs/carrier-by-uv.md); this page is the map for changing it.

The one line (#668): the README, the guide pages, the setup skill and a source checkout's
`carrier --help` and refusals print it at the published repository (`carried.ONE_LINE`, address
`carried.PUBLISHED`). A carrier uv installed prints it at the address uv recorded in its
`direct_url.json`, without a credential (`carried.one_line`). Every line carrier runs or prints
for another machine names `--python 3.12` too: `add` and `move` over ssh, and `upgrade --head`
(`head.install_line`), so a target with an old Python still installs it.

## Main files

- `carrier/uv.lock` (#625): the lock of the dev group (pytest); `uv lock` after a change to
  `carrier/pyproject.toml` (`tests/test_bundle.py::test_the_uv_lock_says_what_pyproject_says`).
- `carrier/pyproject.toml`: the package `carrier-cli`, Python 3.12, no dependencies (the
  standard library only), the console script `carrier = "carrier.cli:main"`, and `carrier.sh`
  as package data.
- `carrier/setup.py`: copies `skills/kirocrew-factory/`, `skills/kirocrew-routes/` and
  `skills/repo-readiness/` into the wheel as `carrier/skills/<name>/` at build time; a build
  with no `../skills` fails
  (`carrier/setup.py`, `build_py_with_skills`).
- `carrier/src/carrier/cli.py`: the console script. The verbs of today go to the carried bash
  `carrier` (`_bash_carrier`); `list --json`, `install`, `upgrade`, `add`, `move`, `skill` and
  `--version` are Python (`main`).
- `carrier/src/carrier/carrier.sh`: the bash carrier, a byte copy of `apps/issue-radar-ee/carrier`.
  Its `kiro-key [NAME]` (#675), so the release zip's carrier has it too, runs only with a terminal
  on stdin (none: it refuses before it reads anything): the last `KIRO_API_KEY` line with a value
  of the own gateway's `~/.kiro/crew/.env` goes, as written, into the factory home's `.env` (other
  lines kept, an older key line replaced, a 0600 `mktemp` file renamed over it), then its own
  `restart`. It prints no key; with no such line it changes nothing and names the factory
  dashboard's Kiro sign-in. The agent's sandbox hides that `.env`, so the install cannot copy the
  key itself (`carrier/tests/test_kirokey.py`, on both carriers).
- `carrier/src/carrier/homes.py`: the factory homes of this machine, read from
  `~/.issue-radar-ee/factories` the way the bash carrier reads them, and the homes not yet
  converted (`homes`, `find`, `running`, `merges`, `repositories`).
- `carrier/src/carrier/carried.py`: the check before anything is installed (`check`: a release tag
  uv installed, or one commit of the default branch with `--commit`) and the fetch of that commit
  into `~/.carrier/src/<commit>` (`fetch`).
- `carrier/src/carrier/assemble.py`: the bundle folder from the fetched source folder
  (`assemble`), through `apps/issue-radar-ee/tools/build-release.sh` and `tools/build_bundle.py`.
- `carrier/src/carrier/install.py`, `carrier/src/carrier/upgrade.py`, `carrier/src/carrier/add.py`:
  `carrier install`, `carrier upgrade` and `carrier add`, each a `run` function.
- `carrier/src/carrier/move.py`: `carrier move [NAME] <user@host>` (#519, #525, #575), the move's
  plan and lines printed for the person's own terminal; it reads files only.
- `carrier/src/carrier/skill.py`: `carrier skill`, and the carried skills put in
  `~/.carrier/skills/` (`put_in_place`).
- `carrier/src/carrier/version.py`: the carrier's version for `carrier --version` (#598):
  `build_version` (what `setup.py` bakes, from the repository's tag at build time, a
  `0.0.0+g<commit12>` for a checkout with no release tag reachable, the bundle's `TAG`/`COMMIT`
  one folder up when there is no git, else `0.0.0+unknown`) and `line` (what the command prints,
  read back from the installed metadata and the commit in `direct_url.json`).
- `carrier/tests/`: the package's own tests, one file per module.

What each part does, in detail:

- `carrier/`: the package `carrier-cli` that uv installs (step 1 of
  [carrier-by-uv.md](../designs/carrier-by-uv.md), #396). `pyproject.toml` (Python 3.12, the
  standard library only) and `src/carrier/`: the console script `carrier` runs the verbs of today
  (`list`, `open`, `restart`, `stop`, `start`, `check`, `pause`, `resume`, `disconnect`, `config` and the move's `move <step>`) through `carrier.sh`, a byte copy of
  `apps/issue-radar-ee/carrier`, so both change together. Where `carrier` is that bash script, no
  argument prints the list, an empty line and its usage, and `carrier move <step>` runs the move's
  steps; the move's plan (`carrier move OLD USER@HOST`) is the Python carrier's (#797). `carrier check [NAME] [--details]`
  (#688) runs the kept `install.sh check`, then, while the gateway runs, the setup check (`ee-config setup-check`, its one JSON line) and the gateway read (`ee-config gateway`), and exits 1 when one of them says no (#797). The first part is a sentence per line by default (`core patch: <state>;
  <what it means>`, `setup check: all green: ...` or `problems: ...` with each code); `--details`
  adds the developer detail (the `details:` and `mode:` lines, the app's row of `kirocrew app
  list`). A home kept at a release from before #688 has no `--details`: carrier says so on
  stderr and runs the plain check (`carrier/tests/test_carrier.py`,
  `apps/issue-radar-ee/tests/install/test_check_words.py`). Python adds `carrier [list] --json`
  (section 12: `schema`, then per gateway `name`, `home`, `port`, `release`, `running`, `kind`,
  `merges` (how many repositories it merges, #568), `repositories`; `null` where the gateway does not run or the read failed;
  no token) and one kind of home (section 13): a home with `.ir-ee-sandbox` and no
  `.ir-ee-factory`, in `~/.issue-radar-ee/factories` or at `~/ir-ee-sandbox`, is listed as
  `not-converted`, and every other verb on it refuses with the last line of
  `install.sh factory upgrade --home <home>` of the EE folder `CARRIER_EE` names (#382 names the
  converting command there); with no such folder the line says where the command is. `running`
  is `<home>/bin/kirocrew status` exiting 0 (#384), or `/api/health` on the port for a home
  without its launcher. #758: a gateway on a home's port is that home's only when the
  `gateway_id` its `/api/health` gives a caller on this machine is the one in `<home>/gateway_id`
  (`gateway_of` in the bash, `homes.answers_as` in Python); an answer with no id (a core from
  before gateway ids) counts as the home's. So `carrier list` says `not running, port <port>
  answers a gateway of another home, not this home's` for a home whose port another home's
  gateway holds, `carrier open` with no terminal refuses it, and `carrier stop` and `restart`,
  with or without `--force`, refuse it and change nothing (`carrier/tests/test_carrier.py`, two
  homes). `install`, `add` and `upgrade` ask nothing about a carried bundle (there
  is none since the amendment's step 6, #414): their check refuses a carrier uv did not install
  at a release tag (`not_a_release`) and prints the one line at `@vX.Y.Z`. All three print one
  line as each stage starts (#684): `checking the release of <address>` (the address without any
  user info, as the one line), `fetching <tag> (<commit>) and building its bundle folder`, `checking
  the bundle folder's sums and its EE pin`, `the bundle folder ... is <release>, checked`, and for
  `install` `checking the factory gateway in <home>`
  (`carrier/tests/test_install.py::test_install_prints_one_line_per_stage_in_order`,
  `carrier/tests/test_install.py::test_the_release_check_line_never_shows_a_credential`). `carrier skill <name>` prints the path of `~/.carrier/skills/<name>`
  and `carrier skill` lists each skill on one line for a person: its name, the first sentence of
  its description (not the "Use when" sentences meant for an agent) and its path, never a skill's
  text (section 10, #400, #684). Its last line says whether the own Kiro Crew's chats find the
  skills, or that the skill path was skipped and why (no `~/.kiro/crew`, no `kirocrew` command). Every command first puts the carried skills there when the stamp
  `~/.carrier/skills/.carried` (the sha256 of their files) is not this carrier's: each folder is
  copied to `.<name>.new`, the old one renamed to `.<name>.old`, the new one renamed in, the old
  one deleted; nothing in them is kept. The wheel carries `skills/kirocrew-factory/`,
  `skills/kirocrew-routes/` and `skills/repo-readiness/` in the package's folder `skills` (`carrier/setup.py` copies them in at build time,
  so the repository keeps one copy); run from a checkout, `carrier` reads `skills/` itself.
  #502 (the owner's decision A, 2026-11-28): when the skills changed, or no earlier run noted it,
  `carrier` also makes the person's own Kiro Crew read them. With an own Kiro Crew
  (`~/.kiro/crew` exists; its `kirocrew` is `~/.local/bin/kirocrew`, else the one on `PATH`) it
  reads `kirocrew config get skills.extra_paths` and, when `~/.carrier/skills` is not listed, sets
  the list with it added after the paths already there (`kirocrew config set`). It prints
  `carrier: added <path> to the skill paths of your own Kiro Crew (skills.extra_paths), ...` on
  stderr and notes the path in `~/.carrier/.own-skill-path`, so later commands ask the core
  nothing. Both calls run with no `KIROCREW_*` of the caller (#490), so they reach the own gateway
  also from a factory gateway's terminal. A path already listed changes nothing; no own Kiro
  Crew, nothing is run; a call that fails says so on stderr, names the setting to add by hand
  (Settings -> Skills -> Extra skill paths), and stops no command
  (`carrier/src/carrier/cli.py`, `own_gateway_skill_path`).
  `install.sh factory` leaves a `~/.local/bin/carrier` that is uv's (a
  link to `…/carrier-cli/bin/carrier`) in place and its closing lines name `carrier`. Step 4
  (#399, section 9): `carrier config [NAME] VERB ...` runs the `ee-config` of the release the home
  keeps, with `--home <home>` added (a `--home` of the caller's is refused). #448: `kept_ee_config`
  looks in `<home>/carrier/ee/app/issue-radar-ee/bin/ee-config` first (the folder of a release zip,
  which `install.sh factory` and `carrier install` both keep), then `<home>/carrier/ee/bin/ee-config`
  (install.sh run from a checkout). A kept release with neither is refused as an incomplete copy;
  the refusal that asks for `carrier install --home` is only for a home that keeps no release. The
  list's gateway reads (`ee_config_of`) use the same `ee-config`, and the installed app's
  `<home>/apps/issue-radar-ee/bin/ee-config` for a home that keeps no release. Then
  `carrier remove [NAME] [--purge] --plan | --confirm DIGEST` runs that release's
  `install.sh uninstall --home <home>` with those options; `--yes` and `--said` are refused (#526).
  `--confirm` runs only on a terminal: with none on its input (an agent's shell, a pipe) it
  refuses and prints the line for the person's own terminal. There the kept `install.sh` shows the
  plan of now and reads `yes, delete <NAME>` from the terminal; for a release from before #526
  carrier asks itself and passes the words as that release's `--said`. Both are verbs of the bash `carrier`; a home not yet converted is refused as
  for the other verbs. Tests: `carrier/tests/`, one case per row of section 9.
  #575, one word for one action (the owner's table on #575): `carrier pause [NAME]` is the
  factory's pause with the gateway up (`ee-config gateway stop`), `--drain` its drain, `--force`
  its Hard stop, which first prints the `finishing:` and `running:` lines of `ee-config gateway`
  (what it cuts); `carrier resume [NAME]` ends a pause whoever set it: `install.sh factory resume`
  when `<home>/move.state.json` names the move's own Stop (`"stopped": "move"` or `"pending"`),
  then `ee-config gateway resume`.
  `carrier check [NAME]` is `install.sh check`, then, while the gateway runs, `ee-config
  setup-check` and `ee-config gateway`, in one answer (exit 1 when one says no).
  `carrier disconnect [NAME] REPOSITORY [--gateway-only]` is `ee-config remove`. `carrier list`
  has a line `newer release: <tag>` (`ee-config release`). `carrier config` is the config file's
  `plan`, `apply` and `export`; `gateway` alone (the read with no dashboard token) and `repo`
  stay there too. Every command that interrupts work takes `--force` to cut what runs: `pause`,
  `stop`, `restart`, `upgrade` (install.sh's `--now`), `move`. The old words work for one
  release: each prints one line, `carrier: '<old>' is now '<new>'; the old words work in this
  release only`, and does the same (`config ... gateway stop|drain|hard-stop|resume`,
  `setup-check`, `remove`, `release`; `pause --now`; `off`, `state`, `apply`; `upgrade
  --when-it-suits|--now`; `move ... --plan|--now`). `carrier` with no arguments prints the list,
  then the commands grouped by what a person wants, with no script names and none of the move's
  steps. The move's steps (#419) are `carrier move pause|resume|off [NAME] ...`, `carrier move
  state pack|unpack|report [NAME] ...` and `carrier move apply [NAME] ...`: they run that
  release's `install.sh factory pause|resume|off|state ... --home <home>` (`apply`: `install.sh
  factory config`; `move pause --force` is its `--now`), every other option and the exit code
  unchanged; a `--home` of the caller's is refused, and a home that keeps no copy of its release
  is refused before anything runs. Such a home was installed before
  carrier, or its install stopped before it kept the release (the gateway's start is refused
  before `fy_carrier`, #715, #327); the refusal says both and names `carrier install --home
  <home>` (#728)
- `carrier install [--home DIR] [--port N] [--gitlab-host HOST]... [--commit <full sha>]` (step 3,
  #398, as step 6 of the amendment, #414, changes it; `docs/designs/carrier-by-uv.md` sections 4
  and 5): `install.prepare` runs, and nothing runs after a failed step, `carried.check` on uv's
  `direct_url.json` (a release: uv installed `vX.Y.Z` and `git ls-remote --tags` shows that tag on
  the resolved commit, else `tag_moved`; one commit with `--commit`: that commit is the one uv
  resolved and it is on the default branch (`git ls-remote --symref HEAD`, a blob-less fetch of
  that branch into its own temporary bare repository, `git merge-base --is-ancestor`), else
  `not_on_default_branch`; anything else, a wheel file included, is `not_a_release`, printed with
  the one line). Then `carried.fetch` of that commit into `~/.carrier/src/<commit>` (`git fetch
  --depth 1`, a new folder renamed into place; a folder already at that commit with no changed,
  added or deleted file is used again) and `assemble.assemble` of it: the commit tagged with the
  check's `TAG` (`vX.Y.Z` or `stand-<commit12>`, in that folder only),
  `apps/issue-radar-ee/tools/build-release.sh --ref <commit>`, `tools/build_bundle.py --own-ee
  --tag <TAG>` with that EE zip, and `install.unpack` into `~/.carrier/bundles/<TAG>/`; the zips
  are made in a folder of their own, removed however the build ends, so a failed step leaves no
  folder, and a folder already there for that commit is used again (and checked again). Then
  `SHA256SUMS` and the bundle's own `tools/ee_pin.py zip`, the EE zip unpacked in `ee/`, its
  `install.sh factory --home <home> --package <bundle> [--port] [--gitlab-host]...`, and section
  14's end check (the launcher and `/api/health` on the home's port, the home's `TAG`,
  `ee-config setup-check`), whose result is the last line. A new gateway's own state passes it
  with exit 0 (#558): when its only problems are `agent_not_ready` and `no_binding`, the last
  line says "The gateway is installed and empty: it has no repository and no Kiro sign-in yet."
  any other problem ends with 1.
  Add and upgrade keep the plain check. `--sha256` and the refusals
  `sha256_mismatch`, `sha256_needed`, `no_build_for_commit` and `no_release` went with the
  carried bundle (section 11). Tests: `carrier/tests/test_install.py` with a stand-in for the
  fetch and `assemble`, which have their own tests: `test_source.py`, against a local `file://`
  repository, and `test_assemble.py`, on a copy of the repository's tree at HEAD with a stand-in
  `uv`
- Every `install.sh` and `ee-config` that carrier runs, from Python or from the bash `carrier`, gets the caller's
  environment without any `KIROCREW_*` (#490): a terminal of the person's own Kiro Crew exports its home, port,
  core and profile, and none of them may reach a factory home; what carrier passes is named by its own options
  (`carrier check`: `KIROCREW_HOME` of that home). `carrier install` also passes `IR_EE_CARRIER=install` (#728):
  when `install.sh factory` stops at the gateway's start (macOS, a Linux without user services in an agent's
  sandbox), its sentence then names `carrier install --home <home>` for the person's own terminal, not the
  bundle's `bash install.sh`. Tests: `carrier/tests/test_install.py`, `test_upgrade.py`
- `carrier upgrade [NAME] [--force] [--wait-quiet MINUTES] [--commit <full sha>]` (step 6, #401,
  `upgrade.py`): the home is NAME or the only one; it waits for the running turns by default
  (install.sh's `--when-it-suits`), and `--force` cuts them (install.sh's `--now`) after it printed
  what runs (`homes.what_runs`: the `finishing:` and `running:` lines of `ee-config gateway`; an
  `ee-config` from before #575 has no `--running`, so then the plain `ee-config gateway` is read,
  which names no turn: the names appear once the home runs this release). The
  old `--when-it-suits` and `--now` work for one release, each with its line (#575). Then the check of `carrier install`, and a refusal
  ("nothing was changed", before any fetch) when the home's `TAG` is this carrier's release or a
  newer `vX.Y.Z`. Then the fetch, the bundle folder and its checks (`install.ready`); a home not
  yet converted is refused there with the line of that release's `install.sh factory upgrade`
  (section 13). Then that `install.sh factory upgrade --home <home> --package <bundle> [mode]
  [--wait-quiet <minutes>]` (#340; carrier always passes a mode, #575; `--wait-quiet` goes
  through unchanged, #404) and section 14's end check. With `--commit` (#433, section 8) the
  check is `carrier install --commit`'s, the `TAG` is `stand-<commit12>`, and only a home that
  already runs that commit is refused. The end check prints, before its last line, one line per
  repository whose copy of the factory is older than the release (the setup check's
  `factory_copy_behind`, #579): the repository, the copy's release, the gateway's and the phrase
  "finish the upgrade on <repository>" (`install.behind_lines`)
- `carrier upgrade [NAME] --head [--force] [--wait-quiet MINUTES]` (#609, `head.py`): the
  newest commit of the default branch whose pipeline is green, with no release. It asks the
  person's own `glab` (GitLab) or `gh` (GitHub), signed in in that terminal, for the branch's
  newest 50 commits and their pipeline state; `carrier` keeps no token (the owner's choice A on
  #609). A head whose pipeline runs or failed is not taken: a line names the commit taken and how
  many commits behind the head it is. No green commit, or a CLI that is missing, not signed in or
  does not answer: nothing changes, and the line names `carrier upgrade NAME --commit <full sha>`.
  It prints the commit, its date and subject line and how many commits after what the home runs it
  is; then `uv tool install --python 3.12 --force "git+<address>@<sha>#subdirectory=carrier"`, `carrier skill`
  and the new carrier's `carrier upgrade NAME --commit <sha>` with the same mode; the last line says
  the home runs `stand-<commit12>`, a build of one commit, not a release. A home that already runs
  that commit is left as it is (exit 0); a carrier uv did not install, or a machine that cannot
  reach the code host over ssh (uv installs carrier over ssh), is refused. Back onto releases: the
  one line at a release tag, then `carrier upgrade NAME`; `already` refuses no release after a
  `stand-<commit12>` (`carrier/tests/test_head.py::test_a_home_on_a_commit_build_can_go_back_to_a_release`).
  The upgrade skill (`skills/kirocrew-factory/upgrade.md`) does not offer it by itself: it is for a
  person who asks for the head
  (`carrier/tests/test_head.py::test_the_green_head_goes_on_the_gateway_through_a_new_carrier`,
  `carrier/tests/test_head.py::test_a_running_head_is_passed_over_for_the_newest_green_commit`)
- `carrier add [<user@host>] [--from NAME] [--home DIR] [--commit <full sha>]` (step 7, #402, section 7; `add.py`): an added gateway, with crews of its own; its repositories arrive with no merger and no
  triager account and both switched off (#387, #568). The first gateway is this machine's only factory home, or `--from NAME`; it must answer.
  Here (#515: nothing is made before the first gateway's settings are read): when a home an
  earlier `carrier add` made for this first gateway (its `.carrier-added-to` names it) holds no
  binding in `roles.json`, it refuses, names that home and prints the two lines that fill it
  (`carrier config <first> export --with-secrets --second-gateway -o <file>`, `carrier move apply
  <home> --from <file> --as added`); then `ee-config export --with-secrets --second-gateway` of the
  first gateway into a new 0700 folder, and when that fails (from an agent's session Kiro Crew
  refuses the first gateway's dashboard token) no home and no port, and the line `carrier add`
  with the same options for the person's own terminal; then the line `carrier add: makes <home>
  on port <port>`, the check and the bundle folder of `carrier install` (`install.prepare`),
  `install.sh factory` into that home, `~/kirocrew-factory-<n>` (the first free n from 2), on that
  port, the first from 5600 up that no home uses and nothing listens on, with one `--gitlab-host`
  for each GitLab host of the first gateway's forges (`roles.json`; over ssh passed to
  `--make-home` there, #404), the mark `.carrier-added-to` in it, `install.sh factory config --as
  added` of that bundle folder's release on the new home, the folder deleted however it ends (also
  on SIGTERM and SIGHUP), and section 14's end check. Over ssh, for the person's own terminal:
  `ssh -o BatchMode=yes <user@host> true`, the export here (as above, nothing made there when it
  fails), the one line there at this carrier's own tag (`uv tool install --python 3.12 --force
  "git+<address>@vX.Y.Z#subdirectory=carrier"`), `carrier add --make-home` there (the
  install above, which prints `home: <path>`), a 0700 `mktemp -d` there, `scp -p`,
  `carrier add --apply <home> --bundle <file>` there (the apply and the end check), and both
  folders deleted however it ends. When ssh cannot start, or the one line fails there, it prints
  section 7's two lines and nothing of the first gateway leaves this machine. With `--commit`
  (#433) the check is `carrier install --commit`'s, and over ssh the one line there is at
  `@<full sha>` and `--make-home` and `--apply` get the same `--commit`. Tests:
  `carrier/tests/test_add.py` (section 15, row 8), with stand-in `ssh`, `scp`, `uv` and a second
  HOME as the other machine

- `carrier move [NAME] <user@host> [--force] [--home DIR]` (#519, #575: `--plan` and `--now` are the old words; the owner's decision of
  2026-11-29: the program prints the move's lines, the agent writes none; since #525 the person
  runs this command too, the agent gives only that line; `move.py`): one numbered
  block of 19 lines for the person's own terminal, with this factory's values filled in, in a fixed
  order: the pause, the bundle (`carrier config <old> export --with-secrets
  --include-human-credentials`), the state pack, the empty gateway on the server (linger: line 4
  reads `loginctl show-user "$USER" -p Linger` first, prints "linger is on already" and ends
  with 0 when it is on, and runs `loginctl enable-linger` only when it is off, #558; the one line and `carrier install` at the release or commit the old home runs,
  `--commit <full sha>` for a stand build read from its package `COMMIT`, one `--gitlab-host` per
  GitLab host of `roles.json`, `--port`: the first from 5600 up that no factory home of this
  machine uses, said in a line before the block, which the person may change), the factory stopped
  there, the copy, the apply with the pack, stop, unpack, start, the sign-ins, the check and the
  report, and only then `carrier move off <old>`, the deletion of both folders, and the new gateway's
  Resume, `carrier resume <new>`. The lines on the server use the words of the carrier line 5 installs
  there, the one of the release the old home runs: for a release whose kept bash carrier has no #575
  line, `carrier config <new> gateway stop|resume`, `carrier apply` and `carrier state unpack|report`
  (`move.server_has_new_words`) (#568: `carrier move off` switched every repository off on the old gateway; the new one
  merges and triages what the old one did, as the bundle carries each row). The bundle and the pack go in `~/carrier-move-<name>/` (0700, made
  by the line that writes the bundle), outside every Kiro Crew data home and no hidden folder, which
  the export refuses (`ee_creds.secret_dir_problem`); the lines on the server
  are `ssh <user@host> '<command>'`. Its first lines name how many secrets travel (the entry names
  of `<old>/.vault/secrets.enc`, never a value) and say that the pause line counts the running
  turns: that number lives only inside the running gateway, behind its dashboard token. Since #525
  they also say what the agent's plan message said: both homes, what travels and what stays, the
  mode's sentence, the sign-ins of lines 13 and 14, and that running line 1 is the person's yes. It
  runs no program at all (no ee-config, no ssh, no launcher) and changes nothing. With no flag it
  prints the plan (#575; `--plan`, the old word, prints the same with its one line); it refuses a home of the old sandbox kind (running line 1 is the
  yes, and the home is converted first, with its own yes from the agent) and names the command to
  run again after that; it refuses a home not found, a release it cannot
  read from `TAG`/`COMMIT`, and a carrier with no code host address (not installed by the one
  line). Tests: `carrier/tests/test_move.py`, the printed lines also run in order against
  stand-ins for `carrier`, `ssh` and `scp` on two homes, with the switch-off moved before the
  export as the control.

## Talks to

- Uses: the bash carrier of Issue Radar EE, `apps/issue-radar-ee/carrier`, which it carries byte
  for byte (`carrier/tests/test_carrier.py::test_the_carried_script_is_the_repository_carrier`).
- Uses: the release a home keeps in `<home>/carrier/ee`: its `install.sh factory` and its
  `ee-config` (`carrier/tests/test_kept_release.py::test_carrier_config_runs_the_kept_release_s_ee_config`).
- Uses: the [Bundle, upgrade and pins](bundle-and-pins.md) tools, through `assemble.py`:
  `tools/build_bundle.py` makes the bundle zip and the bundle's own `tools/ee_pin.py zip` checks
  its EE zip (`carrier/src/carrier/install.py`, `check_pin`).
- Uses: `apps/issue-radar-ee/tools/build-release.sh`, which makes the EE zip of the commit
  (`carrier/src/carrier/assemble.py`, `assemble`).
- Uses: `git` against the code host (`ls-remote`, `fetch --depth 1`) and uv's
  `direct_url.json` (`carrier/src/carrier/carried.py`, `check`, `fetch`).
- Uses: `ssh` and `scp` for `carrier add <user@host>` (`carrier/src/carrier/add.py`, `run_remote`).
- Uses: the skills of the repository, `skills/kirocrew-factory/`, `skills/kirocrew-routes/` and
  `skills/repo-readiness/`, at build time
  (`carrier/tests/test_skill.py::test_the_wheel_carries_the_repository_skills`).
- Used by: the Factory skill, whose setup gets `carrier` with the one line
  (`skills/kirocrew-factory/setup.md`, "Getting carrier").
- Used by: the trial `V` of Issue Radar EE (`apps/issue-radar-ee/testenv/trial/brief-V.md`,
  `apps/issue-radar-ee/testenv/trial/checks/V.py`).
- Used by: the `test` job, which runs `carrier/tests` through
  `tests/test_bundle.py::test_the_carrier_package_tests_pass`.

## Must stay true

- `carrier/src/carrier/carrier.sh` and `apps/issue-radar-ee/carrier` are the same bytes
  (`carrier/tests/test_carrier.py::test_the_carried_script_is_the_repository_carrier`).
- The version of `carrier-cli` is the factory's release, taken from the repository's tag at
  build time, never written by hand (#598, #571): at a release tag `vX.Y.Z` it is `X.Y.Z`;
  a few commits after a tag it is `X.Y.Z+<distance>.g<commit12>` (the tag, the distance and the
  commit); a git checkout with no release tag reachable is `0.0.0+g<commit12>`; with no git it
  comes from the bundle's `TAG`/`COMMIT` one folder up (`X.Y.Z+g<commit12>`, or `0.0.0+g<commit12>`
  for a non-release tag); with none of these it is `0.0.0+unknown` -- never an old fixed number.
  `carrier --version` prints it with the commit (`carrier/tests/test_version.py`).
- A carrier uv did not install at a release tag installs nothing and names the one line
  (`carrier/tests/test_install.py::test_not_a_release_is_refused_names_the_one_line_and_nothing_runs`,
  `carrier/tests/test_install.py::test_a_wheel_file_is_not_a_release`); a tag the code host shows on
  another commit is refused (`carrier/tests/test_install.py::test_a_tag_that_moved_is_refused`).
- A bundle folder that fails its `SHA256SUMS` or the pin installs nothing
  (`carrier/tests/test_install.py::test_a_bundle_that_does_not_match_its_sha256sums_installs_nothing`,
  `carrier/tests/test_install.py::test_an_ee_zip_that_is_not_the_pinned_one_installs_nothing`).
- A failed build leaves no bundle folder
  (`carrier/tests/test_assemble.py::test_a_failed_build_release_leaves_no_folder`,
  `carrier/tests/test_assemble.py::test_a_failed_build_bundle_leaves_no_folder`).
- A home not yet converted is listed, and every other verb refuses it
  (`carrier/tests/test_carrier.py::test_a_home_not_yet_converted_is_listed`,
  `carrier/tests/test_carrier.py::test_every_other_verb_refuses_a_home_not_yet_converted`).
- `carrier remove` never takes `--yes`
  (`carrier/tests/test_carrier.py::test_remove_never_skips_the_yes_and_config_takes_no_home`).
- An upgrade to the release the home runs, or an older one, is refused before any fetch
  (`carrier/tests/test_upgrade.py::test_a_home_on_this_release_or_a_newer_one_is_refused_before_any_fetch`).
- The bundle of `carrier add` lives in a 0700 folder and is deleted however the add ends, also on
  an interrupt or SIGTERM (`carrier/tests/test_add.py::test_the_bundle_folder_is_made_0700`,
  `carrier/tests/test_add.py::test_an_interrupted_add_deletes_the_bundle`,
  `carrier/tests/test_add.py::test_a_terminated_add_deletes_the_bundle`); when ssh cannot start,
  nothing of the first gateway leaves the machine
  (`carrier/tests/test_add.py::test_ssh_that_cannot_start_prints_the_two_lines_and_changes_nothing`).
- `carrier skill` prints one line per skill (name, first sentence, path), never a skill's text,
  says when it skipped the skill path and why, and a folder edited by hand is replaced on the
  next run
  (`carrier/tests/test_skill.py::test_carrier_skill_lists_each_skill_with_its_description_and_path_and_no_text`,
  `carrier/tests/test_skill.py::test_carrier_skill_says_it_skipped_the_skill_path_without_an_own_kiro_crew`,
  `carrier/tests/test_skill.py::test_carrier_skill_says_it_skipped_the_skill_path_without_a_kirocrew_command`,
  `carrier/tests/test_skill.py::test_a_folder_edited_by_hand_is_replaced_on_the_next_run`).
- The own gateway gets `~/.carrier/skills` on its skill paths once, the paths already there kept,
  and nothing changes without an own Kiro Crew or with the path there already
  (`carrier/tests/test_skill.py::test_the_own_gateway_gets_the_skills_folder_on_its_skill_paths_once`,
  `carrier/tests/test_skill.py::test_a_skill_path_already_there_or_no_own_kiro_crew_changes_nothing`).

## Easy to break

- The move's line numbers: `skills/kirocrew-factory/gateways.md` names the block's lines by number
  (line 1 the pause, line 17 the switch-off, ...); a line added to or taken from
  `move.py`'s block changes them
  (`tests/test_setup_texts.py::test_the_skills_line_numbers_are_the_plans`).

- A change to the bash carrier in one copy only: `apps/issue-radar-ee/carrier` and
  `carrier/src/carrier/carrier.sh` change together, or the byte test fails.
- A new verb: `cli.py` decides which verbs go to the bash carrier and which take a NAME first
  (`carrier/src/carrier/cli.py`, `main`, `_named_first`).
- The tests of `carrier/tests` are not under `tests/`: they run in CI only through
  `tests/test_bundle.py::test_the_carrier_package_tests_pass`, so a change here needs that test, or
  the command below, run by hand (inferred from the `test` job running `tests` and
  `apps/factory-costs/tests`).
- `carrier/setup.py` reads `../skills`: a wheel built from the package folder alone, without the
  repository around it, fails (`carrier/setup.py`, module docstring).

## How to check a change

- `uv run --directory carrier python -m pytest`: the package's tests (214 passed on 2026-11-29, a few minutes, the
  wheel's skills included when `uv` is on the PATH; `carrier/tests/test_install.py` needs `git`);
  `tests/test_bundle.py::test_the_carrier_package_tests_pass` runs them in the `test` job (`.gitlab/checks.yml`, `test`), which runs `tests` and
  `apps/factory-costs/tests`, not `carrier/tests`. By hand:
  `uv tool install "git+file://<this clone>@<commit>#subdirectory=carrier"` (uv takes a commit or
  a tag here, not `HEAD`), then `carrier` lists the homes of `~/.issue-radar-ee/factories`
