# carrier by uv: one line gets `carrier`, and `carrier` installs, adds and upgrades factory gateways

- Status: accepted with !400 on 2026-11-24; its steps are built. Amended on 2026-11-25 (#408):
  `carrier` installs straight from the repository, and the files EE's UI build makes (the *built
  UI*) are committed and checked by CI. The amendment's steps are filed as #409 to #415, #417
  and #404. Amended on 2026-12-12 (#723): `carrier` is fetched from the installer's repository on
  GitHub over HTTPS, with the person's `gh` sign-in while it is private (#668).
- Short design (T3: the tier of a change in behaviour, which starts from a design). For #376.
- What it is about. A *factory gateway* is a Kiro Crew gateway of its own that runs the factory:
  the crews, the triager and the merger. A *crew* is an agent that takes an issue and carries it
  to a merge request; the *triager* labels new issues with their tier; the *merger* merges a merge
  request whose checks and reviews passed. Its *home* is its folder (`~/kirocrew-factory` by
  default). A home has a *launcher*, `<home>/bin/kirocrew`, which starts that gateway's Kiro Crew
  with the home's own core, port and profile (#384). The *bundle* is the one zip a release is: the installer's files, the built Issue
  Radar EE zip (EE: the app that runs the factory) and `SHA256SUMS`. `install.sh` is EE's script
  that makes, upgrades and removes a factory gateway. `carrier` is the command that lists the
  factory gateways of a machine and starts, stops and checks them (#282), and now installs, adds
  and upgrades them.
  *uv* is the Python tool that installs a Python program, with a Python of its own, from a package
  file or straight from a git repository. The *code host* is the GitLab this repository lives on.
  The *published repository* is the installer's repository on GitHub,
  `https://github.com/aws-samples/sample-carrier-software-factory` (#668), which the one line and
  `carrier` fetch from.
  A *stand* is a set of test machines (Terms); `ee-config` is EE's setup command (Terms); the
  *release button* and the *channel* are where a release is made and published (Terms).
  A *skill* is a folder of instructions an agent reads before a kind of work (Terms). An *added
  gateway* is a second factory gateway of the same factory, with crews of its own (Terms). A
  *binding* is a gateway's link to one repository; the *automation credential* is the token of
  the account the gateway's steps act as there; `not-carried` marks a credential that this
  gateway does not hold (Terms). *Hard stop* ends a gateway's running crew turns at once; an
  upgrade runs *when it suits* or *now* (#340, Terms). *Stabilisation* is the phase after this
  release is code complete (Terms).
  A *sandbox home* is a home of the second install kind, `install.sh sandbox`, which #382
  removes; a home not yet converted is one of them (Terms).
  The amendment adds five terms (Terms): the *release tag* `vX.Y.Z` on a released commit, which
  the one line names; the *UI sources*, the files EE's UI is built from; the *built UI*, what
  that build makes, committed beside them; the *source folder* `~/.carrier/src/<commit12>/`, the
  one commit `carrier` fetches; and the *bundle folder* `~/.carrier/bundles/<TAG>/`, the bundle
  `carrier` puts together from the source folder on the machine, in place of a downloaded zip.
- The product owner decided on 2026-11-24, in the comments of #376: `carrier skill <name>` prints
  a folder's path (6679734); all of it is in this release, and what is installed reaches the
  machine over ssh (6680739); one commit can be installed for a stand, behind one explicit flag
  (6680797). On !400 (6689383): `carrier add` works on this machine too; an added gateway has its
  own crews; one kind of factory home (#382); `carrier` reaches a gateway through its launcher
  (#384); the list as data (`--json`).
- The product owner decided on 2026-11-25 (#408): `carrier` installs straight from the
  repository, the way Kiro Crew apps are released; the built UI of EE is committed and a CI job
  checks it against a rebuild; nothing is built with node on the person's machine. The owner
  answered the amendment's three questions: O3 (a), O4 (a), O5 (a). Where this differs from a
  decision of 2026-11-24 (one package file that carries everything, 6677664; a sha256 that did not
  travel with it, 6680739), the decision of 2026-11-25 wins. These are fixed here and not reopened.
- Builds on #282 (the shell `carrier`), #340 (the upgrade's two modes), `release-and-update.md`
  (the release button and its channel), `move-carries-state.md` (the move with state) and
  `agent-operates-gateway.md` (the person's yes, and `--plan` / `--confirm` for a deletion).
- Code read on `origin/beta/v0.2` at `afcd87f9` for the design, and at `06d61285` (with Kiro Crew
  at `v0.12.1`) for the amendment. The facts are in "Code references"; the text points at them as
  (ref 3).

## Summary

What a person types to get a factory gateway:

- A release: `uv tool install --python 3.12 --force "git+https://github.com/aws-samples/sample-carrier-software-factory@vX.Y.Z#subdirectory=carrier"`,
  then `carrier install`.
- One commit, for a stand: the same line with `@<full sha>`, then
  `carrier install --commit <full sha>`.

What happens on the machine:

1. uv fetches the published repository at that tag or commit from GitHub over HTTPS and installs
   `carrier`, with a Python it brought itself.
2. `carrier` asks the repository it was fetched from whether the release tag still points at that
   commit (for one commit: whether it is on the default branch).
3. `carrier` fetches that one commit with git into `~/.carrier/src/<commit12>/`. The built UI
   is in it, because it is committed.
4. `carrier` puts the bundle folder `~/.carrier/bundles/<TAG>/` together from that folder with
   the repository's own two scripts. No node, no npm, no Kiro Crew checkout.
5. `install.sh factory` runs from the bundle folder, then the end check (section 14).

```mermaid
sequenceDiagram
  participant P as Person
  participant U as uv
  participant H as GitHub (HTTPS)
  participant C as carrier
  P->>U: the one line, at vX.Y.Z or a full sha
  U->>H: fetch that tag or commit
  U->>U: install carrier
  P->>C: carrier install
  C->>H: does vX.Y.Z still point at this commit?
  C->>H: git fetch of the commit (ui/dist is in it)
  C->>C: put the bundle folder together, no node
  C->>C: install.sh factory, then the end check
  C-->>P: the gateway runs; TAG and COMMIT name the commit
```

Who builds the UI: the merge request that changes the UI's sources carries the rebuilt
`ui/dist`, as a Kiro Crew app does. A CI job builds it again and compares file by file.

Nothing is downloaded or unpacked by hand. The same `carrier` then does the rest:

| Command | What it does |
|---|---|
| `carrier install [--home <home>]` | a new factory gateway, as `install.sh factory` does it today |
| `carrier add` | an added gateway of this factory on this machine, in a new home on a free port, with crews of its own |
| `carrier add <user@host>` | the same on another machine, over ssh |
| `carrier [list] [--json]` | the factory gateways of this machine; `--json` gives them as data (section 12) |
| `carrier upgrade [name] --when-it-suits\|--now` | that gateway to the release this `carrier` was installed at, in a mode of #340 |
| `carrier config [name] <verb> …` | `ee-config` of that gateway, with no path into a bundle |
| `carrier skill [name]` | the path of a skill's folder, or the list of skills |
| `open`, `restart`, `stop`, `start`, `check` | as today (#282), through the home's launcher |

A newer release is one line again, at its tag: `uv tool install --python 3.12 --force "git+https://github.com/aws-samples/sample-carrier-software-factory@vX.Y.Z#subdirectory=carrier"`,
then `carrier upgrade`. An agent is told the same commands by the skills, after the person's yes
as `agent-operates-gateway.md` has it.

## Motivation

What a person does today to get a factory gateway by hand (ref 1):

1. Signs in to the code host in a browser and downloads `kirocrew-factory-<commit>.zip` from the
   release page.
2. Checks its sha256 against the line on the page.
3. Unpacks it, then unpacks `ee/issue-radar-ee-<version>.zip` inside it.
4. Goes into that folder and runs `bash install.sh factory`.

An upgrade is the same walk with a newer zip. The skills gave the agent commands with long paths
into that unpacked folder: `bash <ee>/app/issue-radar-ee/bin/ee-config … --home <home>` appeared
14 times in `skills/kirocrew-factory/` (ref 2).

On 2026-11-24 uv installed this repository's EE package on the owner's Mac straight from the code
host over ssh in 7 seconds, with a Python it brought (the command is in #376). Git over ssh is the
one way to this code host that works with no browser sign-in, for a person whose code host takes
git over ssh and needs a browser sign-in for the web:
git over https is refused, and the release page and the package channel answer only after the
sign-in (ref 4). A Python brought by uv also ends the "which Python does this machine have"
faults (#356).

Why the repository itself, and not a file inside it:

- A Kiro Crew app is released from git: its built UI is a committed file (`ui/dist/index.mjs`;
  the publishing checklist says "UI bundle built and committed"), and the store copies the
  repository's tree at a pinned commit. A build at install is optional (ref 9).
- This repository already does that for one app: `apps/factory-costs/ui/dist/` is committed,
  "so installing the app needs no node" (`.gitignore`).
- Issue Radar EE (the app that runs the factory) did not: its `ui/dist` existed only inside a zip
  that CI builds. Committing it lets the repository at a tag carry everything an install needs.

## Goals

1. The one line names a release tag `vX.Y.Z` or a full commit sha, nothing else, and puts
   `carrier` on the PATH, fetched from the published repository on GitHub over HTTPS.
2. `carrier install`, `carrier add` and `carrier upgrade` each end in the state the `install.sh`
   path ends in today.
3. The person's machine needs git and uv, and git that can read the published repository (the
   person's `gh` sign-in while it is private); no node and no ssh key.
4. The release button writes no commit and no tag beyond the release tag, and needs no token of
   its own.
5. Every command a skill gives today with a path into an unpacked bundle has a `carrier` command
   without one.
6. `carrier skill <name>` gives an agent the folder of a skill.
7. A stand can install one commit of the default branch, behind one explicit flag.
8. `carrier add` makes an added gateway on this machine or on another one, the same way.
9. `carrier` knows one kind of factory home and reaches each gateway through its launcher.
10. `carrier list --json` gives the factory gateways of a machine as data.
11. Each of `install`, `add` and `upgrade` ends with a check that says whether the gateway can work.

## Non-goals

- A package index, private or public. It comes later (6677742) and goes with #171.
- Changing `install.sh` or `tools/build_bundle.py`. `carrier` drives them; `install.sh` stays the
  thing that installs.
- Changing the release button's bundle on the release page, the index `latest.json` or the
  update notice: they stay (section 11).
- Removing the zip and the by-hand path. A machine without uv, or whose git cannot read the
  published repository, keeps it.
- Windows. `install.sh` does not run there today.
- The added gateway's own changes (no crews in its bundle, the page that knows it): #387 and #388.
- Removing the sandbox kind of home: #382. `carrier` only refuses such a home and names the
  command that converts it (section 13).
- The rest of managing a factory from outside the machine. A later design builds it on the list
  as data (section 12).
- The full "can a crew work here" check: it belongs to stabilisation. Section 14 names where it
  plugs in.

## Terms

- **The package**: the Python package `carrier-cli` in the folder `carrier/` of this repository.
  Its console script is `carrier`. `-cli` because the bare name `carrier` is not ours on the
  public index; the command stays `carrier` (Names in `AGENTS.md`).
- **The release tag**: `vX.Y.Z`, as today, on the released commit (ref 5). The one line names it.
- **UI sources**: `apps/issue-radar-ee/ui/issue-radar-ee/`, `apps/issue-radar-ee/ui/vite.ee.config.ts`
  and `apps/issue-radar-ee/CORE`. `CORE` names the Kiro Crew commit whose `website/` folder the
  UI is built inside (ref 10), so a new `CORE` is a new UI.
- **Built UI**: `apps/issue-radar-ee/app/issue-radar-ee/ui/dist/`, committed. Beside it
  `apps/issue-radar-ee/core-patches/core-versions`: the version tags of the `CORE` commit, which
  only a Kiro Crew checkout can tell (ref 10) and `install.sh` needs.
- **Source folder**: `~/.carrier/src/<commit12>/`, the one commit fetched by `carrier`.
- **Bundle folder**: `~/.carrier/bundles/<TAG>/`, the bundle of that commit, put together on the
  machine (section 5) with the layout a bundle has (refs 8 and 11).
- **Binding**: the gateway's link to one repository on the code host: where its code and issues
  live, its crews, and which account each role uses there (EE `config.md`).
- **The automation credential**: the token of the account a gateway's steps (the triager, the
  merger, the radar) act as on the code host. A binding names where it is kept, never its value.
- **`not-carried`**: a credential kind that says "this role has a credential, and it is not on
  this gateway"; reading it gives no token. An added gateway's merger and triager are
  `not-carried` (#387).
- **Stop, Hard stop, Resume**: a gateway's pause (`gateway-stop.md`). Stop lets running crew turns
  end and starts none after them; Hard stop also ends the running turns at once; Resume starts
  everything again.
- **The two modes of an upgrade** (#340): *when it suits* is Stop, wait until the running turns
  end, then upgrade; *now* is Hard stop, then upgrade.
- **Stabilisation**: the phase after this release is code complete (the owner's decision of
  2026-11-24, 6689383). The stand checks of section 15, the trial's run and the full "can a crew
  work here" check run in it.
- **An added gateway**: a second factory gateway of the same factory, on this machine or on
  another one. It has crews of its own and no triager and no merger (#387). It is independent of
  the first: its own home, port, process and crews.
- **The launcher**: `<home>/bin/kirocrew` (#384). It knows the home's core, port and profile;
  `carrier` runs each verb on a gateway through it and does not work out that pair itself.
- **The move**: taking a factory from its old gateway to a new one, on another machine, with
  its settings and its state (`move-carries-state.md`). It pauses the old gateway, carries a
  settings bundle and a state pack, applies them on the new one and switches the old one off.
- **A settings bundle**: the file `ee-config export` writes of one gateway's setup (its config and
  credentials), which `install.sh factory config --from` applies to another. It is not the
  release's bundle (the zip of a release) nor a bundle folder.
- **A state pack**: the file `install.sh factory state pack` writes of a paused gateway's state
  (the crews with their ids, their ledgers and unpushed work, the agents' memory, the secrets when
  asked), which `state unpack` puts into the new home.
- **A home not yet converted**: a home of the sandbox kind that #382 removes. `carrier` lists it
  and refuses every other command on it (section 13).
- **`direct_url.json`**: the file uv writes beside an installed package (the standard of PEP 610):
  where the package came from, the revision that was asked for and the commit it resolved to.
- **`~/.carrier/`**: carrier's own folder. `src/<commit12>/` holds a fetched commit,
  `bundles/<TAG>/` a bundle folder, `skills/<name>/` the skills (6679734).
- **The release button**: the manual job `release` of the default branch's pipeline, which
  `tools/release.py` runs. A person who may merge presses it; it gives the commit a version and
  publishes the release (section 11 says what it keeps).
- **The channel**: where the release button puts each release, the generic package
  `kirocrew-factory` of this project on the code host, with an index `latest/latest.json`. It
  answers only after the browser sign-in.
- **`ee-config`**: EE's command for the setup of one factory gateway (export, plan, apply, the
  switches, Stop and Resume), run with `--home <home>`. It mints the gateway's dashboard token
  inside its own script.
- **A skill**: a folder of instructions an agent reads before it does a kind of work, with a
  `SKILL.md` and the files it points to. This project ships two, `kirocrew-factory` and
  `repo-readiness`, in `skills/`.
- **A stand**: the test machines where the conductor chat's tester runs the factory end to end
  before a release, with a test code host.
- **A stand build**: a bundle folder of one commit of the default branch that is not a release.
  Its `TAG` file says `stand-<commit12>`.

## Design

### 1. The package

1. A folder `carrier/` at the repository's root holds `pyproject.toml` and
   `src/carrier/`. The package needs the standard library only, and Python 3.12 or newer.
2. `carrier` is its console script. The verbs that existed before keep their behaviour: the
   package carries the bash `carrier` of `apps/issue-radar-ee/carrier` and runs it for them. The
   new verbs are Python. Each verb that acts on a gateway runs it through the home's launcher
   `<home>/bin/kirocrew` (#384); `carrier` does not work out the core, port or profile of a home
   itself.
3. Installed from any revision, the package works for the verbs of today, `carrier config` and
   `carrier skill`. `install`, `add` and `upgrade` start with the check of section 4, which takes
   a release tag or `--commit` only and names the one line otherwise.

### 2. The built UI in the repository, and `build-release.sh` without node

1. A new script `apps/issue-radar-ee/tools/build-ui.sh <Kiro Crew clone>` holds the UI part of
   today's `build-release.sh` (ref 10). It writes the built UI and `core-versions` into the
   working copy. It is "the one command that rebuilds".
2. A merge request that changes a UI source runs it and commits the result (decision O3).
3. A CI job `ee-ui-dist` runs on a merge request that changes a UI source, the built UI,
   `core-versions` or `build-ui.sh`, and on every pipeline of the default branch. It runs
   `build-ui.sh` into an empty folder and a compare script against the commit, file by file, by
   sha256. It fails with the list of files that differ, are missing or are extra, and the command.
   The script, the built UI and the compare script are a crew's step (#409); the job, its planning
   and the merger's requirement are a step of their own (#417), written on the owner's side,
   because a crew does not change the pipeline's definition.
4. What the job needs: node 22.12 or newer (the image `node:24`, as `ee-ui` uses), a Kiro Crew
   checkout at `CORE` (`ee-ui` already keeps one for merge requests in the package registry,
   ref 15), and `npm ci` in its `website/`. The repository's own note says `npm ci` takes 38 s
   there and a CI cache of npm's downloads saves 4 s of it (ref 15), so the job gets no npm
   cache. Its total time is not measured.
5. When `CORE` changes, the same merge request carries the rebuilt UI and `core-versions`; the
   job fails otherwise.
6. The cost. File names carry content hashes, so a UI change replaces files. In the 7 days before
   2026-11-25, 42 merges changed a UI source. Two merge requests that both change the UI conflict
   in `ui/dist`: the second rebuilds after the first is merged (decision O3).
7. `build-release.sh` takes the built UI and `core-versions` from the commit in place of building
   them, and no longer needs a Kiro Crew clone: it still accepts the clone's path and ignores it.
   It needs `git`, `uv` and `zip`. Everything else it does stays: the Python part (section 5),
   `MANIFEST.sha256`, `COMMIT`, the zip. The release button calls it as today (#410). The job
   `ee-bundle` stops passing the Kiro Crew clone in #417.

### 3. Getting carrier

The one line, in the person's own terminal, built from the project's published repository (#668):

    uv tool install --python 3.12 --force "git+https://github.com/aws-samples/sample-carrier-software-factory@vX.Y.Z#subdirectory=carrier"

1. uv fetches the repository at the release tag from GitHub over HTTPS, builds the wheel from the
   folder `carrier/` and installs it with its own Python 3.12. While the repository is private, git
   must reach it as a GitHub account that can read it: the person signs in with `gh auth login`,
   then runs `gh auth setup-git` so that git uses that sign-in. `git ls-remote
   https://github.com/aws-samples/sample-carrier-software-factory` lists the release tags when that
   works. No ssh key is needed.
2. `carrier` is on the PATH (`~/.local/bin`, where uv puts tools). An older `~/.local/bin/carrier`
   that `install.sh factory` copied there (ref 3) is replaced: uv refuses to overwrite a file it
   did not make, so `install.sh` leaves it to the package when one is installed, and the one line
   carries `--force` in the guide for that machine.
3. `uvx --from "<the same address>" carrier install` does the same without keeping `carrier`.

The second way, for a person who prefers a file or whose git cannot read the published repository,
is the by-hand path with the zip from the release page, as before (Motivation).

### 4. The check before anything is installed

`carrier install`, `add` and `upgrade` check what uv installed first, and change nothing when a
check fails (`carried.py`):

1. `carrier` reads its own `direct_url.json`: the git address, the revision asked for and the
   commit it resolved to.
2. **A release**: the revision must be `vX.Y.Z` (no `-test`), and `git ls-remote` must show that
   tag on the commit uv resolved. Else: `tag_moved`.
3. **One commit**: `--commit <full sha>` (section 8).
4. Anything else (a branch, a short sha, a rehearsal tag, a local path or a wheel file) is
   refused: `not_a_release`.

What replaces the sha256 of a zip:

- git names every commit, folder and file by a hash of its content, so a fetched commit with
  that id holds exactly those files, the built UI among them;
- for a release, the release tag `vX.Y.Z` still points at that commit (item 2);
- the built UI equals a build of its sources: the job `ee-ui-dist` (section 2), on every merge
  request that can change either and on the default branch.

After the bundle folder is put together, `shasum -a 256 -c SHA256SUMS` and `tools/ee_pin.py zip`
run as an upgrade runs them today (ref 6). `SHA256SUMS` catches corruption only. `tools/ee_pin.py
zip` checks that the EE zip's name, sha256 and commit are the ones `ee.lock` pins; on a mismatch it
refuses with that line, and nothing is installed.

The install path, sections 3 to 5 together:

```mermaid
sequenceDiagram
  participant P as Person
  participant U as uv
  participant H as GitHub (HTTPS)
  participant C as carrier
  P->>U: the one line, at vX.Y.Z
  U->>H: fetch the repository at vX.Y.Z
  U->>U: build and install carrier, with its own Python
  P->>C: carrier install
  C->>C: read direct_url.json: address, tag, commit
  C->>H: git ls-remote: vX.Y.Z still on this commit?
  alt a check fails
    C-->>P: not_a_release or tag_moved; nothing changed
  else the check passes
    C->>H: git fetch --depth 1 of the commit
    C->>C: build-release.sh, build_bundle.py: the bundle folder
    C->>C: SHA256SUMS, ee_pin.py zip, then install.sh factory
    C-->>P: the end check (section 14)
  end
```

### 5. `carrier install`

1. The check of section 4.
2. **The fetch.** `git fetch --depth 1 <address> <commit>` into the source folder; a source
   folder already at that commit with unchanged files is used again, and a changed one is made
   again. `carrier` makes its own fetch and does not use uv's checkout: uv does keep the whole
   tree in its cache, but `direct_url.json` gives `carrier` only the address, the revision and
   the commit, not that path.
3. **The bundle folder.** In the source folder `carrier` runs `build-release.sh`, then
   `tools/build_bundle.py --own-ee --tag <TAG>`, and unpacks the result with `unpack` into a new
   folder, then puts it in place whole as `~/.carrier/bundles/<TAG>/` (one kept per release). A
   failed step leaves no bundle folder. `TAG` is `vX.Y.Z`, or `stand-<commit12>` for one commit.
4. **Then as today**: `check_sums`, `check_pin`, and `bash install.sh factory --home <home>
   --package <the bundle folder>` run from the unpacked EE folder under `ee/`, with the options
   `install.sh factory` takes (`--home`, `--port`, `--gitlab-host`).
5. It ends where `install.sh factory` ends: the gateway runs, its sign-in is the person's
   (`carrier open`). `install.sh` copies the bundle folder's `TAG` and `COMMIT` into
   `<home>/apps/issue-radar-ee/data/package/` (`fy_package_sync`, ref 12); `carrier` and the
   gateway read them there (`homes.py`, `release_of`). No change. Then the end check of
   section 14.
6. The home it makes is of the one kind (#382), with its launcher (#384).

What the bundle holds beyond the tree, and where each part comes from:

| Part | From the release page (by hand) | In the bundle folder `carrier` makes |
|---|---|---|
| the tree | `git archive` of the commit | the same, of the fetched commit |
| `COMMIT` | the commit's sha | the same; equal to the commit uv resolved |
| `TAG` | the tag on the commit | `vX.Y.Z` after the check, or `stand-<commit12>` |
| `CHANNEL` | the pipeline's variables | the committed line `release_channel` of `factory.yml`, for a release and for one commit (decision O5) |
| `ee/<zip>`: `ui/dist` | the committed files | the committed files |
| `ee/<zip>`: `core-versions` | the committed file | the committed file |
| `ee/<zip>`: `vendor/kirocrew_ee` | `uv build` of `src/`, then `uv pip install --target` | the same, on the machine |
| `ee/<zip>`: `vendor/` PyJWT 2.15.0 | PyPI, by the hash in `tools/release-requirements.txt` | the same, on the machine |
| `ee/<zip>`: `MANIFEST.sha256`, `COMMIT` | written by `build-release.sh` | the same |
| `ee-docs/` | `apps/issue-radar-ee/docs/modules/*.md` of the commit | the same |
| `ee.lock` | rewritten for the commit's own EE (`--own-ee`) | the same |
| `SHA256SUMS` | written by `build_bundle.py` | the same; it catches corruption only |

So the machine runs one packaging step in Python: uv makes the wheel of `kirocrew_ee` and
fetches PyJWT and setuptools from PyPI by pinned hashes. uv does the same kind of step for
`carrier` itself in the one line (`carrier/pyproject.toml` builds with setuptools). Decision O4.

### 6. `carrier upgrade [name] --when-it-suits|--now`

1. The person gets the newer `carrier` with the one line at the newer tag (`--force`).
2. `carrier upgrade` refuses when the home already runs that release, or a newer one.
3. The check of section 4, the fetch and the bundle folder of section 5.
4. `bash install.sh factory upgrade --home <home> --package <folder>` with the mode of #340:
   when it suits (pause, the running turns end, then the upgrade) or now (Hard stop, then the
   upgrade). Without a mode in a terminal it asks; without a terminal it refuses and names both.
5. The repository part stays the factory chat's (`upgrade.md`), as today.
6. A home not yet converted is refused (section 13). The upgrade ends with the end check of
   section 14.

### 7. `carrier add [<user@host>]`

Run on the machine of the first gateway. An added gateway has crews of its own, with no triager
and no merger (#387). The two gateways are independent either way: the binding and the
automation credential are written by the first and applied to the second also when both are on
one machine.

**On this machine, `carrier add`:**

1. #515: when this machine has a home an earlier `carrier add` made for this first gateway (its
   mark `.carrier-added-to` names it) that holds no binding, an add that stopped at the copy, it
   refuses, names that home, prints the two lines that fill it (`carrier config <first> export
   --with-secrets --second-gateway -o <file>`, `carrier apply <home> --from <file> --as added`),
   and makes nothing.
2. It writes the bundle for an added gateway on the first gateway (`ee-config export` for an
   added gateway: the forge, the binding, the automation credential, `not-carried` for merger and
   triager, no crew; #387) into a 0700 folder, and deletes it however it ends. This comes before
   anything is made (#515): from an agent's session Kiro Crew refuses the first gateway's
   dashboard token, and then `carrier add` makes no home, takes no port, and prints `carrier add`
   with the same options for the person's own terminal.
3. It names the new home and its port in its first line, then `carrier install --home <a new
   home>` with a free port: the first port from 5600 up that no home of this machine uses and
   nothing listens on. The home's name is `kirocrew-factory-<n>`, and it gets the mark
   `.carrier-added-to`.
4. It applies the bundle to the new home with `install.sh factory config --as added`.
5. The end check of section 14 on the new gateway.
6. The person makes the crews on the new gateway with "Add a crew".

**On another machine, `carrier add <user@host>`:** the same, with the copy over ssh.

1. `carrier` checks that `ssh -o BatchMode=yes <user@host> true` works.
2. It writes the bundle for an added gateway on the first gateway as in step 2 above, here,
   before anything is made there (#515); when that fails, nothing runs there.
3. It runs the one line there, at the revision this `carrier` was installed at (`one_line`,
   ref 13), then `carrier install --home <home>` there.
4. It copies the bundle over ssh into a 0700 folder, applies it there with `install.sh factory
   config --as added`, and deletes it on both sides however it ends.
5. The end check of section 14, run there over ssh.
6. The person makes the crews on the new gateway with "Add a crew".

Where the bundle with the automation credential is, at each step of the ssh form:

```mermaid
sequenceDiagram
  participant F as First machine (carrier, first gateway)
  participant N as New machine
  participant H as GitHub (HTTPS)
  F->>N: ssh: the check, BatchMode
  F->>F: ee-config export for an added gateway, into a 0700 folder (#515: before anything is made there)
  N->>H: the one line, over HTTPS, at carrier's own release
  F->>N: ssh: carrier install --home
  F->>N: copy the bundle over ssh, into a 0700 folder
  N->>N: install.sh factory config --as added
  N->>N: the bundle deleted
  F->>F: the bundle deleted
  Note over F,N: on a failure at any step both copies are deleted
```

**Who runs the ssh form.** The ssh of step 1 runs where `carrier` runs. The person runs
`carrier add <user@host>` in their own terminal, where their ssh agent and keys are. An agent does
not run the ssh form: an agent's commands run in its own sandbox, which holds no key of the
person's. A skill gives the person the command to run and waits for its output. When the ssh of
step 1 cannot start (no key, the host refuses, `BatchMode` needs a password), `carrier` changes
nothing and prints:

    carrier add: ssh to <user@host> did not work: <ssh's own last line>.
    Run `ssh <user@host> true` in this terminal until it works, then run carrier add again.

The local form needs no ssh, so an agent may run it after the person's yes.

**The second machine's own access to the published repository.** Step 3 runs the one line on the
new machine, and git there fetches over HTTPS with that machine's own sign-in: while the repository
is private, the person runs `gh auth login` and `gh auth setup-git` on the new machine. The first
machine's sign-in does not travel. When the one line fails there, `carrier` stops before step 4,
nothing of the first gateway has left the first machine, and it prints:

    carrier add: on <user@host>, uv could not fetch carrier from the code host: <uv's last line>.
    On <user@host>, check `ssh -T git@<code host>` (a certificate may have to be renewed), then run carrier add again.

The second line's `ssh -T` hint was written for an ssh address, before #668; for the HTTPS address
the check on that machine is `git ls-remote <the address>`.

### 8. One commit: `--commit <full sha>`

1. A stand runs the one line at `@<full sha>`, then `carrier install --commit <the full
   40-character sha>`. Any commit of the default branch can be installed this way: its built UI is
   in it, and `ee-ui-dist` keeps it equal to its sources. Nothing is built or kept for it in CI.
2. `carrier` checks, in place of section 4's item 2: the flag's sha is the commit uv resolved, and
   that commit is on the default branch (`_on_default_branch`: `git merge-base --is-ancestor`
   after a blob-less fetch of the default branch). Else: `not_on_default_branch`.
3. The bundle folder's `TAG` is `stand-<commit12>`. `carrier` sets that tag in the source folder
   only, as `ee-bundle` does with `stand-ci-*` (ref 7), so the gateway, `carrier` and the
   upgrade's note all say it is not a release.
4. Without the flag `carrier` installs releases only: a `carrier` installed at a full sha is
   `not_a_release` for `install`, `upgrade` and `add`, with the line that names `--commit`.
5. `carrier upgrade [NAME] --commit <full sha> --when-it-suits|--now` and `carrier add
   [<user@host>] --commit <full sha>` take the flag too (#433), with the same check and the same
   `TAG`. Over ssh, `carrier add` runs the one line there at `@<full sha>` and gives the same
   `--commit` to the commands it runs there. `carrier upgrade --commit` refuses a home that already
   runs that commit; a home on any other commit or on a release is upgraded: no order is worked
   out between two commits, the person names the commit.

### 9. The tools as `carrier` commands

| What a skill names today | The `carrier` command |
|---|---|
| `bash <ee>/app/issue-radar-ee/bin/ee-config <verb> … --home <home>` | `carrier config [name] <verb> …` |
| `bash install.sh check --home <home>` | `carrier check [name]` (exists) |
| `ee-config setup-check --home <home>` (`agent-operates-gateway.md`, step 6) | `carrier config [name] setup-check` |
| `bash install.sh factory signin --home <home>` | `carrier open [name]` (exists) |
| `bash install.sh uninstall --home <home> --plan` / `--confirm <digest>` | `carrier remove [name] --plan` / `--confirm <digest>` (the person's terminal only, #526) |
| `bash install.sh factory restart` / `stop` / `start` | `carrier restart` / `stop` / `start` (exist) |
| `bash install.sh factory pause --home <home> [--now]` | `carrier pause [name] [--now]` (#419) |
| `bash install.sh factory resume --home <home>` | `carrier resume [name]` (#419) |
| `bash install.sh factory off --home <home>` | `carrier off [name]` (#419) |
| `bash install.sh factory state pack --home <home> [--with-secrets] -o <pack>` | `carrier state pack [name] [--with-secrets] -o <pack>` (#419) |
| `bash install.sh factory state unpack --home <home> --from <pack>` | `carrier state unpack [name] --from <pack>` (#419) |
| `bash install.sh factory state report --home <home>` | `carrier state report [name]` (#419) |
| `bash install.sh factory config --home <home> --from <bundle> --as moved\|added [--state <pack>]` | `carrier apply [name] --from <bundle> --as moved\|added [--state <pack>]` (#419) |

`carrier config` runs the `ee-config` the home keeps of its own release (`<home>/carrier/ee`,
ref 3), so the command and the gateway are always the same release. `carrier remove` passes
`--plan` and `--confirm` through, runs `--confirm` only on a terminal, and never takes `--yes` or
`--said` (#526), as a skill command must not
(`agent-operates-gateway.md`, section 9).

The move's commands have their `carrier` form too (#419, the owner's decision of 2026-11-25):
`pause`, `resume`, `off`, `state pack|unpack|report` and `apply` run `install.sh factory` of the
release the home keeps (`<home>/carrier/ee/install.sh`), with `--home` filled in from the name,
as `carrier config` does for `ee-config`. Every other option and the exit code go through
unchanged: what `install.sh` accepts, refuses or prints is its own, and nothing about the move
changes. None of them takes `--home`, and a home that keeps no copy of its release is refused
with the line `carrier` has for it, before anything runs.

### 10. `carrier skill [name]`

As decided (6679734):

1. `carrier skill <name>` prints one line, the path of `~/.carrier/skills/<name>/`.
   `carrier skill` lists the skills with their descriptions and paths. No command prints a
   skill's text.
2. The folders are the package's `skills/kirocrew-factory/` and `skills/repo-readiness/`, laid out
   in the Agent Skills form they already have.
3. On the first run of a newer `carrier`, each folder is replaced whole: a new folder, then a
   rename into the old one's place. Nothing in them is kept.

### 11. What the amendment of 2026-11-25 removes, changes and keeps

The design as merged with !400 is built (Steps). The amendment changes that code so:

Goes: the tags `carrier-vX.Y.Z` and `carrier-stand-*`; the line `bundle-sha256` in the release
tag's message; the wheel on the release page; the token `CARRIER_RELEASE_TOKEN` (decision O1); the
job `carrier-stand` (decision O2, never built) and #406; the refusals `sha256_mismatch`,
`sha256_needed`, `no_build_for_commit`, `no_release`; the option `--sha256`. Alternatives, row 1,
says what they were.

| Merged with | File and function | What happens |
|---|---|---|
| !422 | `tools/release.py`: `CarrierHost`, `carry`, `build_wheel`, `wheel_version`, `carrier_tag`, `tag_message`, `CARRIER_TOKEN`, steps 6a and 6b of `_publish`, `tag_message=` of `Forge.create`; `bundle/*` in `carrier/pyproject.toml` | removed |
| !420, !424 | `carried.py`: `carried_bundle`, `sha256_file`, `_parent`, `_tag_line`, `check_stand`, `Checked` | removed |
| !420, !424 | `carried.py`: `check`, `RELEASE_TAG` | rewritten as section 4; `Refused`, `Source`, `direct_url`, `source`, `_remote_tags`, `_on_default_branch` stay |
| !420 | `install.py`: `prepare`, `parse`, `USAGE` | `prepare` calls the fetch and the new `assemble.py` (section 5); `--sha256` goes; `bundle_tag`, `unpack`, `check_sums`, `check_pin`, `ee_folder`, `install_command`, `end_check`, `install_into`, `run` stay |
| !423 | `upgrade.py`: `run`, `parse` | the same replacement; `--sha256` goes |
| !425 | `add.py`: `run_local`, `run_remote` | the same replacement; `one_line` stays |
| !416 | `cli.py`: `ONE_LINE`, the "carries no release" branch of `main` | `@vX.Y.Z`; the three verbs no longer ask whether a bundle is carried |

Untouched: `homes.py`, `carrier.sh`, `list --json` (!416); `carrier skill`, `skill.py` (!418);
`carrier config`, `carrier remove` (!419); `install.sh`; `tools/build_bundle.py`.

The release button keeps its other steps (ref 5): the version, the note, the EE zip that
`ee-bundle` built, the bundle and `SHA256SUMS` to the channel, the release tag and the release
page through the releases API, the index `latest.json`, the proof that reads them back. It writes
no commit, no other tag and no tag message, and needs no token of its own. The update notice keeps
reading the channel; its address comes from one committed line, `release_channel` in `factory.yml`
(decision O5).

The numbers behind the decisions:

| What | Number | Where measured |
|---|---|---|
| `ui/dist` at `500ad943` | 346 files, 24.65 MB, 5.5 MB compressed | the EE zip built on the owner's Mac, 2026-11-25 |
| CI's build against the Mac's, `500ad943` | all 526 files of the EE zip equal by sha256, `ui/dist` among them; only the zip container differs | CI's `ee-bundle` zip and the Mac's, 2026-11-25 |
| UI build, cold | 124 s, after a 189 s shallow clone of Kiro Crew | the Mac, 2026-11-25 |
| UI build with `node_modules` kept | 8 to 11 s | the Mac, 2026-11-25 |
| The commit, `git fetch --depth 1` by sha over ssh | 9 s and 4 s; 11 MB (before `ui/dist` is in it) | the Mac, 2026-11-25 |
| `ui/dist` files that differ, `3ca621af` to `500ad943` (8 UI merges) | 1 file, 1.10 MB, 0.27 MB compressed | the two zips built on the Mac, 2026-11-25 |
| The same, `e7b58f16` to `500ad943` (14 UI merges) | 5 files, 8.53 MB, 2.14 MB compressed | the same |
| Merges that changed a UI source | 42 in 7 days, 54 in 30 days | `git log --first-parent` at `06d61285` |
| `npm ci` in CI | 38 s; 34 s with an npm cache | the note in `.gitlab/checks.yml` (ref 15; !114, !115), not measured on 2026-11-25 |

Growth of the repository: at most 5.5 MB compressed for one UI change; in the two comparisons
above one large file (0.27 MB compressed) or five. Each merge in between also left its own
copies, which were not counted.

### 12. The list as data: `carrier list --json`

`carrier` and `carrier list` print the factory gateways of this machine, as today. With `--json`
they print one JSON object:

```json
{"schema": 1, "gateways": [
  {"name": "kirocrew-factory", "home": "/home/p/kirocrew-factory", "port": 5600,
   "release": "v0.2.6", "running": true, "kind": "factory",
   "triager": true, "merger": true,
   "repositories": ["group/project"]}
]}
```

1. `name`, `home`, `port`, `release` (the home's `TAG`), `running` (its launcher answers),
   `triager` and `merger` (whether this gateway runs them; an added gateway has neither), and
   `repositories` (its bindings, `<group>/<project>`).
2. `kind` is `factory`, or `not-converted` for a home of section 13. A not-converted home carries
   only `name`, `home` and `kind`.
3. No token, no credential and no setting beyond these fields. `schema` grows only by new fields.
4. A later design builds the rest of managing a factory from outside on this list.

### 13. One kind of factory home

The sandbox kind of install is removed (#382, the owner's decision of 2026-11-24). `carrier` knows
one kind of home: the one `install.sh factory` makes after #382, with its launcher (#384).

1. A home not yet converted is listed, with `kind: not-converted`.
2. Every other command on it refuses, changes nothing, and names the command that converts it:

       carrier: <home> is a home of the old sandbox kind. <the refusal line of install.sh factory upgrade>

3. `carrier` does not hold the converting command's name. It runs `install.sh factory upgrade
   --home <home>` of its release's bundle folder (section 5), which on such a home refuses, changes nothing and names
   the converting command (#382, item 2), and prints that refusal's line after its own first line.
   So the name lives in one place, `install.sh`.
4. `carrier` never converts a home itself: the conversion is #382's.

### 14. The end check

`carrier install`, `carrier add` and `carrier upgrade` each end with one check of the gateway they
made or changed, and print its result as their last line:

1. Through the home's launcher, the gateway answers on its port, and its `TAG` is the release
   this `carrier` was installed at (`stand-<commit12>` for one commit).
2. `ee-config setup-check` of that home (`GET /setup/check`, #285) exits 0: it found no problem.
   Its warnings are printed, and do not fail the check. `install.sh` already reads it after every
   start through `setup_settled`, so `carrier` reads the result that already waited for the agent.

It prints `carrier: <name> on port <port> runs <release>; setup check: no problem.` or the first
check that failed, with that check's own line (for the setup check, its problem codes). A failed end check changes nothing back: the
gateway stays as it is and the person reads the line.

The full "can a crew work here" check (a crew takes a test issue to a draft merge request) belongs
to stabilisation. It plugs in here as a third item of this list, and `carrier check [name]` runs
the same list on demand.

### 15. How it is checked

| What | The test | The stand check |
|---|---|---|
| The package | `carrier/tests/`: the verbs of today give the same output as the bash `carrier`, and each runs through a test home's launcher; a not-converted home is listed and every other verb refuses it with the converting command | `uv tool install` at a commit on a clean machine; `carrier` lists the stand's factories |
| The built UI | the compare script gives the three lists and the command (#409); `ee-ui-dist` is green, and `tests/test_ci_checks.py` plans it for a change of each UI source and of the built UI, and not for a change elsewhere (#417) | none |
| `build-release.sh` | run with no `node`, `npm` or `npx` on the PATH; the zip's `ui/dist` and `core-versions` equal the committed ones | none |
| The release button | `tests/test_release.py`: the release tag has no message and no other tag is made | a rehearsal makes `vX.Y.Z-test.N` and nothing else |
| The check and the fetch | against a local repository (`git+file://`): `not_a_release`, `tag_moved`, `not_on_default_branch`, a fetch whose `HEAD` is the commit, a changed source folder made again | the one line at a release tag, then `carrier install` |
| The bundle folder | from a small local repository with a stand-in `uv`: today's layout with the right `TAG` and `COMMIT`; a failed step leaves no folder | none |
| `install`, `upgrade`, `add` | the command line each runs; nothing runs after a failed check; the end check's line for a pass and for each failure; both modes of `upgrade`; both forms of `add`, the bundle for an added gateway deleted on every exit, the two lines of section 7 | a clean machine with uv and git that reads the published repository (`gh` sign-in while it is private): two commands, a running gateway; an upgrade in each mode; an added gateway on the same machine and on a second one |
| Tool commands | each row of section 9 runs the command it names | `carrier config export` on the stand |
| `carrier skill` | the path, the list, the whole replacement | an agent's sandbox reads `~/.carrier/skills/` (open question 14) |
| The list as data | `carrier list --json`: the fields of section 12 for a first gateway, an added one and a not-converted home; no token in the output | `carrier list --json` on the stand |
| One commit | `--commit` refused off the default branch | two commands give a gateway whose `TAG` is `stand-*` |
| The skills | the text tests: no skill command names a path into an unpacked bundle, and no text names `carrier-v` | the guide's walk |
| The channel's line | a line that differs from the pipeline's address refuses the release | none |

## Decisions

### The design's decisions

**D1. How does what is installed reach the machine over ssh?**

- (a) The repository itself, at the release tag or the commit: uv fetches it for `carrier`, and
  `carrier` fetches the one commit and puts the bundle folder together. The built UI is
  committed, so nothing needs node there. Cost: the built UI in the history, at most 5.5 MB
  compressed per UI change (section 11), and a rebuild in each merge request that changes the UI.
- (b) A zip carried in the package (Alternatives, row 1). Cost: a commit, tags and a token for
  files git can carry itself.
- (c) Git LFS. Cost: an LFS endpoint is https, which this code host refuses for git.

The choice is (a), on the owner's word of 2026-11-25 (#408).

**D2. What proves that what is installed is the release?**

- (a) git's own content ids, the release tag that still points at the commit (section 4), and the
  job `ee-ui-dist` that keeps the built UI equal to its sources (section 2).
- (b) A sha256 of a zip, written somewhere else. Cost: a zip to carry, and an object to write at
  each release.
- (c) The channel's `latest.json`. Cost: it answers only after the browser sign-in.

The choice is (a). It makes `ee-ui-dist` a check the merger requires (Security considerations).

**D3. Where does `carrier` live in the repository?**

- (a) A new folder `carrier/` with its own package. Cost: a second Python package beside EE's.
- (b) Inside `apps/issue-radar-ee/`. Cost: `carrier` would ship with EE's package and its release,
  and uv would build EE's package to get it.

The choice is (a): `carrier` is the installer's, not the app's (Names in `AGENTS.md`).

### Decisions for the product owner

**O1. Does the release need a token that writes the repository?**

- (a) No. The release button writes the release tag and the release page through the releases
  API as before, and nothing else into the repository. `CARRIER_RELEASE_TOKEN` goes.
- (b) Yes, a project access token in a masked, protected variable. Cost: one more token to renew
  each year, and one that can write the repository from a pipeline.

Decided: (a), with the amendment of 2026-11-25 (#408).

**O2. How does a stand get the build of one commit?**

- (a) The one line at `@<full sha>` and `carrier install --commit` (section 8); nothing is built
  or kept for it in CI. The job `carrier-stand` is not built, and #406 closes.
- (b) A manual job that builds and tags a commit for a stand. Cost: a job, tags to delete after
  30 days, and a token for both.

Decided: (a), with the amendment of 2026-11-25 (#408).

**O3. Every merge request that changes the UI carries a rebuilt `ui/dist`. Is its cost
accepted?** With 42 UI merges in 7 days, two open merge requests often both change the UI. The
second one conflicts in `ui/dist` once the first is merged and has to rebuild. A crew rebuilds
with `build-ui.sh`, which needs node and a Kiro Crew checkout where the crew works.

- (a) Yes: each UI merge request rebuilds, and rebuilds again when another one got in first.
- (b) The UI is rebuilt by one merge request before a release only. Cost: `carrier install
  --commit` of any other commit gets a UI older than its sources, so a stand cannot check a
  commit's UI.

Decided: (a), by the owner on 2026-11-25 (#408).

**O4. Is the Python packaging step on the machine inside "no build on the person's machine"?**
It is uv making one pure-Python wheel and fetching PyJWT and setuptools from PyPI by pinned
hashes; its time was not measured apart from the UI build.

- (a) Yes. Nothing more is committed.
- (b) No: `vendor/` is committed too (a second copy of `src/kirocrew_ee`, 3.7 MB of source,
  and PyJWT), with a CI check like the UI's. Then `carrier` only copies files.

Decided: (a), by the owner on 2026-11-25 (#408). uv already builds `carrier` itself that way in
the one line.

**O5. Where does a gateway installed by `carrier` get the address of the release channel?** The
update notice reads it from the file `CHANNEL` of the bundle. Before the amendment only the
release button knew it, from the pipeline's variables (`channel_address`, ref 14).

- (a) The address becomes one committed line; `carrier` gives it to `build_bundle.py --channel`
  for a release; the release button refuses when the line is not the pipeline's address.
- (b) No `CHANNEL` in a bundle `carrier` makes. Cost: such a gateway shows no notice of a newer
  release unless a repository's setting `release_channel` names the channel (ref 16).

Decided: (a), by the owner on 2026-11-25 (#408). The line is the key `release_channel` of
`factory.yml` (the owner, #415, 6718394): the address names the code host, and `factory.yml` is
the one file the tree may name it in (#265), so #265 and its tests stay as they are. `carrier`
reads the key of the commit it builds, for a release and for one commit (`--commit`), so a stand
gateway shows the notice too; a commit without the key gets no `CHANNEL`. The release button
refuses before the bundle when the key is missing or is not `channel_address(env, PACKAGE)`, and
says both addresses.

## Steps

The steps of the design as merged with !400 are built: the package (!416), `carrier skill`
(!418), `carrier config` and `carrier remove` (!419), the check and `carrier install` (!420,
!424), the release button (!422), `carrier upgrade` (!423), `carrier add` (!425). The trial (#405)
stays a step of its own: it uses `@<full sha>` and `--commit`. #406 closes (decision O2).

The amendment's steps follow. Each is one merge request with its tests, filed as the issue named,
and each names #408. No stand run gates a step (6689383): a step is done when its tests pass, and
the stand checks of section 15 are run in stabilisation.

### Step 1. The built UI in the repository (#409)

1. `build-ui.sh`, the built UI, `core-versions`, the `.gitignore` exception, the compare script
   and its tests (section 2, items 1, 2, 5 and 6, and the compare script of item 3).

   after: nothing

Done when: a test of the compare script gets the three lists (differ, missing, extra) and the
command for two folders.

### Step 1, the pipeline's half: the CI job `ee-ui-dist` (#417)

Needs: step 1. Written on the owner's side: a crew does not change the pipeline's definition.

- The job `ee-ui-dist` (section 2, items 3 and 4), its planning where the other checks are
   planned, and the merger's requirement for a merge request that touches its paths. `ee-bundle`
   without the Kiro Crew clone (section 2, item 7).

Done when: the job is green on its own merge request; `python3 -m pytest tests/test_ci_checks.py`
passes with a case that the job is planned for a change of each UI source and of the built UI,
and not planned for a change elsewhere.

### Step 2. `build-release.sh` without node (#410)

Needs: step 1.

1. Section 2, item 7: `build-release.sh` and the release button's call. The script still accepts
   the clone's path and ignores it.

   after: 1

Done when: a test runs the script with no `node`, `npm` or `npx` on the PATH and the zip's
`ui/dist` and `core-versions` equal the committed ones.

### Step 3. The release button writes only the release (#411)

1. `tools/release.py`, `carrier/pyproject.toml`, `docs/areas/bundle-and-pins.md`: section 11,
   the row of !422.

   after: 2

Done when: `python3 -m pytest tests/test_release.py` passes with the carrier cases removed and a
case that the release tag has no message and no `carrier-*` tag is made.

### Step 4. The check and the fetch (#412)

1. Section 4 and section 5, item 2, in `carried.py`.

   after: 3

Done when: the package's tests pass against a local repository (`git+file://`) with
`not_a_release`, `tag_moved`, `not_on_default_branch`, a fetch whose `HEAD` is the commit, and a
changed source folder made again.

### Step 5. The bundle folder (#413)

Needs: steps 2 and 4.

1. `carrier/src/carrier/assemble.py`: section 5, item 3.

   after: 2, 4

Done when: the package's tests build a bundle folder from a small local repository with a
stand-in `uv`, it has today's layout with the right `TAG` and `COMMIT`, and a failed step leaves
no folder.

### Step 6. `install`, `upgrade` and `add` use them (#414)

Needs: step 5.

1. `install.py`, `upgrade.py`, `add.py`, `cli.py`: section 11, the rows of !420, !423, !425 and
   !416.

   after: 5

Done when: the package's tests pass with no carried bundle anywhere and no `--sha256`.

### Step 7. The skills' one line (#404, !427)

1. The line at `@vX.Y.Z` in the skills, for the install and the upgrade.

   after: 6

Done when: `python3 -m pytest tests/test_setup_texts.py tests/test_guide_texts.py` passes with a
case that no text names `carrier-v`.

### Step 8. The channel's line (#415)

1. `factory.yml`'s key `release_channel`, decision O5 (a); `carrier/src/carrier/assemble.py`
   passes it to `build_bundle.py --channel`; `tools/release.py` refuses a key that is not the
   pipeline's address.

   after: 7

Done when: `tests/test_release.py` has a case that a line differing from the pipeline's address
refuses the release, and the package's tests have a case that a release's bundle folder holds
`CHANNEL` with that line.

The order of the steps above, as their `after:` lines give it. The numbers are the headings';
the pipeline's half belongs to step 1.

```mermaid
flowchart LR
  s1
  s1 --> s2
  s2 --> s3
  s3 --> s4
  s2 & s4 --> s5
  s5 --> s6
  s6 --> s7
  s7 --> s8
```

## Backward compatibility

- The zip and `bash install.sh factory` keep working, unchanged. The by-hand path with the zip
  from the release page stays.
- A machine whose `~/.local/bin/carrier` came from `install.sh factory` keeps it until the person
  runs the one line with `--force`; both run the same verbs.
- A gateway installed from the zip by hand is upgraded by `carrier upgrade` as before: it reads
  the home, not how it was installed.
- No `carrier-*` tag was on the code host on the morning of 2026-11-25 (`git ls-remote --tags`),
  so nothing the merged steps made on the code host has to be taken back. Not read again since.

## Security considerations

- **What the person trusts with the one line**: their git reaches the published repository on
  GitHub over HTTPS, with their own `gh` sign-in while it is private, and the release tag `vX.Y.Z`
  points at the released commit. Someone who can create or move that tag can make a release; that
  is already true today. Whether `v*` is a protected tag on the published repository is not read
  (open question 10).
- **A built file in git can differ from its sources.** The job `ee-ui-dist` is what catches it, so
  it must be a check the merger requires, and the built UI a path it watches.
- **What `carrier` refuses**: a revision that is not a release tag (unless `--commit` names a full
  sha on the default branch), and a moved tag. A refusal changes nothing.
- **One secret fewer.** No token can write the repository from a pipeline. `carrier` holds no
  token: uv and git use the person's own sign-in for GitHub (`gh auth setup-git`), and `ee-config` mints the dashboard token inside its
  own script as today. `carrier add` copies a bundle for an added gateway, which holds no crew
  token and is deleted on both sides; in the local form it never leaves the machine. The ssh form
  runs only in the person's own terminal, with their own keys (section 7).
- **The machine fetches from PyPI by pinned hashes** (PyJWT, setuptools), as CI does today.
- **The skills' folder** is replaced whole and holds nothing a person or an agent wrote, so an
  edit there cannot outlive an upgrade.

## Alternatives considered

| Way | Why not |
|---|---|
| The release's zip in a commit behind its own tag: a *carrier commit*, a child of the released commit whose only change is the zip as package data, tagged `carrier-vX.Y.Z` (`carrier-stand-<commit12>` for a stand, from a manual job `carrier-stand`), checked against a `bundle-sha256` line in the release tag's message, written by the release button with a token `CARRIER_RELEASE_TOKEN`, with the wheel on the release page and `--sha256` for it. This was D1 (a), D2 (a), O1 (a) and O2 (a) as merged with !400 and built by its steps (Steps) | a commit, tags and a token for files git can carry itself; replaced on 2026-11-25 (#408, section 11) |
| The UI built on the person's machine (the amendment's first version) | the owner's decision: no build and no node there |
| A CI job commits the built UI after each merge | it needs a token that writes the repository |
| The bundle from the release page, downloaded by `carrier` | the page needs the browser sign-in |
| The channel through the person's local sign-in proxy (`via`, `sso-proxy.md`) | the proxy is one more thing to run before the first install, and the gateway that knows `via` does not exist yet |
| A private package index | later (6677742) |
| `carrier` as a bash script fetched by `curl … \| bash` | no Python of its own, no check of what was fetched, and the address needs the sign-in |

## Open questions

Not verified for the amendment:

1. No code of the amendment exists; no gateway was installed this way.
2. File-by-file equality of CI's and the Mac's build on a second commit, and with another
   node version. It was compared on `500ad943` only.
3. `uv tool install …@v0.2.6` and `@<full sha>` over ssh were not run on 2026-11-25.
4. Linux: `build-release.sh` on the person's machine there, and whether `zip` is installed.
5. The Python packaging step alone: its time, and that it gives the same files with no UI build
   before it.
6. `build_bundle.py --own-ee` at the head. On the morning of 2026-11-25 it refused at `500ad943`
   ("ee-permissions.json is not …"); `a94312fc` (#407) changes that file, not run since.
7. `git fetch --depth 1` of a commit that holds `ui/dist`: its time and size.
8. How much the repository grows per UI merge: only the two comparisons of section 11.
9. Whether a crew's workplace has node and a Kiro Crew checkout to run `build-ui.sh`.
10. Whether the tag `vX.Y.Z` is protected on the published repository: not read.
11. The time of the job `ee-ui-dist` in CI.
12. Whether a later tag on the `CORE` commit in Kiro Crew would turn `core-versions` stale.
13. Why `ee-bundle` fails at its pinned build ("cp: cannot stat .../src/carrier").

From the design:

14. Can an agent's sandbox read `~/.carrier/skills/`, and does a script a skill names run with the
    Python uv brought? The stand check of `carrier skill` (section 15) answers it.

## Code references

Refs 1 to 8 were read on `origin/beta/v0.2` at `afcd87f9`; refs 9 to 16 at `06d61285`, and Kiro
Crew at `v0.12.1`.

1. `skills/kirocrew-factory/setup.md:104-135`: the download, the sha256, the two unpacks,
   `bash install.sh factory`.
2. `skills/kirocrew-factory/*.md`: 14 commands `bash <ee>/app/issue-radar-ee/bin/ee-config`.
3. `apps/issue-radar-ee/install.sh:3833-3866` (`fy_carrier`): the copy of `carrier` to
   `~/.local/bin` and the home's copy of its release in `<home>/carrier/ee`.
   `apps/issue-radar-ee/carrier:1-17`: the verbs of today; `:76`, `ee_config_of`.
4. `docs/designs/release-and-update.md`, section 4, "Who may read": the code host answers no
   request without a sign-in. #386: "This GitLab instance does not allow git operations via
   HTTPS".
5. `tools/release.py:1-40`: the steps of the release button; the release and its tag through the
   releases API; `Releases.create`.
6. `skills/kirocrew-factory/upgrade.md` and `release-and-update.md`, section 7, item 5:
   `shasum -a 256 -c SHA256SUMS` and `tools/ee_pin.py zip`.
7. `.gitlab-ci.yml`, the job `ee-bundle`: the bundle of each commit of the default branch, with a
   local `stand-ci-<sha>` tag, kept 30 days.
8. `tools/build_bundle.py:29-33`: a bundle needs a tag, a release or `stand-*`, written to `TAG`;
   `:48`: two builds of one commit with one EE zip give the same bytes.
9. Kiro Crew `docs/app-kit/publishing-guide.md:344-348` (build inputs left out; "Serve your UI
   from a committed `ui/dist/` bundle"), `:573-577` (the clone into `app-sources`, the optional
   build, a missing `npm` is a logged skip), `:659` (the checklist).
10. `apps/issue-radar-ee/tools/build-release.sh:74` (needs `git uv npm npx zip`), `:116-125` (the
    wheel and `vendor/`), `:141-175` (the UI), `:195-198` (`core-versions`), `:207-209`.
11. `tools/build_bundle.py:26-28` (the layout), `build` (`COMMIT`, `TAG`, `CHANNEL`, `ee/`,
    `SHA256SUMS`), `NOT_SHIPPED` (`apps/issue-radar-ee/` is not in the tree part).
12. `apps/issue-radar-ee/install.sh:2973-2984` (`fy_package_find`), `:2992` (`fy_package_sync`),
    `:796` (the EE folder needs `vendor/kirocrew_ee`), `:752` (`core-versions`).
13. `carrier/src/carrier/carried.py` (`source`, `check`, `check_stand`), `install.py`
    (`prepare`, `unpack`), `upgrade.py` (`run`), `add.py:267` (`one_line`), `cli.py:28`, `:156`.
14. `tools/release.py:28-36` (the tag message, steps 6a and 6b), `:562` (`channel_address`).
15. `.gitlab-ci.yml:85-125` (`ee-bundle`, `allow_failure: true`); `.gitlab/checks.yml:116-161`
    (`ee-ui`, and the note on `npm ci` at `:129-130`); `.gitignore` (`!apps/factory-costs/ui/dist/`).
16. `apps/issue-radar-ee/src/kirocrew_ee/issue_radar/backend/ee_release.py:9-18` (the channel:
    the setting `release_channel`, else the file `CHANNEL`).
