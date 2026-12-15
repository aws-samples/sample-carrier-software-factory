# A release with one button, and a factory that says a new version is out

- Status: proposed on 2026-11-22. Its steps were filed as #257, #260, #271, #272, #273 and #262,
  and all six are merged into `beta/v0.2`. What the release button writes was changed later by
  `docs/designs/carrier-by-uv.md`.
- Short design (T3: the tier of a change in behaviour, which starts from a design). Part of #248.
- What it is about. A *factory* is what this project ships: crews of agents that take the issues
  of a repository and open merge requests for them. A *gateway* is the server process of the
  Kiro Crew product that runs one factory on the person's machine. A *release* is one published
  version of the factory's installer.
- The owner's four decisions of 2026-11-21 are fixed and are not reopened here:
  1. The channel, which is the place a release is downloaded from, is on this GitLab for now.
  2. A gateway never updates by itself.
  3. Kiro Crew's core, which is the Kiro Crew program a factory is installed on top of, is not
     touched.
  4. `main` becomes what `beta/v0.2` is. `beta/v0.2` is the branch all work goes into today.
- On 2026-11-22 the owner took decision O1: `main` becomes the default branch and the project
  works trunk-based (section 10).
- On 2026-11-22 the owner took decision O2, way (b): only maintainers may create a `v*` tag or
  upload a `kirocrew-factory*` package. Both protections are on since that day (ref 14).
- Builds on `docs/designs/operation-b-upgrade.md` and on decision O8 of
  `docs/designs/operation-c-add-and-move.md`. Operation B is the upgrade of one gateway from a
  downloaded file, with the way back. Decision O8 says all gateways of one factory run the same
  version.
- The model is the release flow of another project, `github.com/umaxfun/factorycrew` (ref 22).
- Code read on `origin/beta/v0.2` at `37677dc6`; the project's settings read through GitLab's API
  on 2026-11-22. The facts are in "Code references"; the text points at them as (ref 3).
- Each of the project's words is explained in one line where it first appears. "Terms" has them
  all in one place.

## Summary

Two things: how the owner of the package makes a release, and how a person who runs a factory
learns about it and updates. The package is the installer of a factory, which this project
ships.

### Release

The owner of the package opens the newest pipeline of the default branch and presses one of
three buttons under `release`: patch, minor or major.

What happens:

1. GitLab lets the button run only when the tests of that commit are green.
2. The job works out the next version, of the form `vX.Y.Z`, from the newest release tag and the
   button pressed.
3. The job checks that the release note was rewritten since the previous release. The release
   note is the file `UPGRADE-NOTE.md`, which tells a person what changed.
4. The job builds the installer bundle of that commit with the version inside. The installer
   bundle (bundle) is the one zip a factory is installed and upgraded from.
5. The job uploads the bundle, its sha256 and the note to the channel. The channel is the one
   address every release is downloaded from.
6. The job creates the tag `vX.Y.Z` and the release page.
7. The job writes the channel's index. The index is a small file at a fixed address of the
   channel, which names the newest version.

What the owner ends up with:

- A tag, a release page and a bundle that anyone with the channel's address can download and check.
- No commit was made and nothing was pushed to a branch.
- If any step fails, no installed factory sees anything: they read only the index of step 7.
- The same three buttons under `release-rehearsal` do the same on the rehearsal channel. The
  rehearsal channel is a second channel with the same layout, which no installed factory reads.

```mermaid
sequenceDiagram
  actor O as Owner of the package
  participant P as Pipeline of the default branch
  participant C as Channel
  participant G as Gateways of installed factories
  O->>P: press release minor
  P->>P: next version, note check, build the bundle
  P->>C: bundle, sha256, note
  P->>C: tag vX.Y.Z and release page
  P->>C: index names vX.Y.Z
  G->>C: read the index every 3 minutes
```

### Update

The person who runs a factory does nothing until the factory tells them.

What happens:

1. The factory gateway reads the channel's index when it starts and every 3 minutes (#602). The
   factory gateway is the gateway that runs the person's factory.
2. When the index names a newer version, the gateway shows a notice on the factory dashboard and
   rings the bell once. The factory dashboard is the web page of the factory, served by the
   gateway. The bell is the dashboard's mark for a new notification.
3. Nothing changes until the person chooses "Update" in the notice.
4. The gateway downloads the bundle and compares its sha256 with the one in the index.
5. The gateway starts the updater. The updater is a small program of its own, which keeps
   running when the gateway stops.
6. The updater runs operation B, the upgrade of one gateway that exists today: stop, install,
   check, resume. When a step fails, operation B puts the previous version back.
7. For each repository the factory works on, the gateway offers one button that opens a chat,
   and that chat opens one merge request with the repository's part. The repository's part is
   the factory's files that live in the repository itself, on its code host (GitLab or GitHub).
8. The person merges that merge request.

What the person ends up with:

- The gateway runs the new version; the repository's part arrives through a merge request they
  approved.
- If the upgrade failed, the previous version runs again and the notice says at which step.
- Kiro Crew's core is the same as before.

```mermaid
sequenceDiagram
  actor P as The person
  participant G as Factory gateway
  participant C as Channel
  participant U as Updater
  participant F as Code host of the repository
  G->>C: read the index
  G->>P: notice and bell, version vX.Y.Z is out
  P->>G: Update
  G->>C: download the bundle, check sha256
  G->>U: start, then get out of the way
  U->>G: operation B, stop, install, check, resume
  P->>G: Finish the upgrade on the repository
  G->>F: merge request with the repository's part
  P->>F: merge
```

## Motivation

What a release takes today, for the owner of the package:

1. Someone moves the pin by hand, in a merge request of its own (#242, #255). The pin is the
   file `ee.lock`, which names the build of Issue Radar EE that a bundle must carry. Issue Radar
   EE (EE) is the app inside the gateway that shows the factory dashboard and runs the crews.
2. Someone puts a tag on a commit on their own machine.
3. Someone builds the bundle on a laptop and carries the file to the person.
4. Someone sends the bundle's sha256 to the person apart from the file, in a message, by hand
   (ref 4).

What goes wrong:

- A person who runs a factory never learns that a newer one exists.
- The names do not agree: the only tag is `beta-0.1`, the note says `beta-0.2`, the default
  branch is `beta/v0.2`, and bundles are named by a commit (refs 3, 6).
- A pipeline job that was meant to move the pin (#234) was never switched on: nothing in the
  pipeline calls it and the token it needs does not exist (refs 9, 14). On 2026-11-21 the pin
  was a day behind again.
- `main` holds an old state, so a person who opens the project sees the wrong thing first.
- #171 ("release the closed beta") has no way to be done except by hand.

## Goals

- One button makes a release; no laptop is involved.
- One version name, the same in the tag, the bundle, the release page and the dashboard.
- A failed release leaves nothing an installed factory can see.
- A person who runs a factory is told, and decides.
- The first release can be made with what the project has today, with no new secret.
- The channel's address is one value, so it can move to another code host.

## Non-goals

- Updating with no question. The owner decided it is a later step.
- Upgrading Kiro Crew's core. A release is built for one core; a gateway on another is told so.
- Changing how operation B upgrades a gateway. This design starts it; it does not rewrite it.
- A changelog written by a tool. The note is written by people and crews in merge requests.
- Signing bundles with a key. See "Security considerations".
- Moving the channel to GitHub. Only the place where the address lives is designed here.

## Terms

- *Factory*: crews of agents that take the issues of a repository and open merge requests for
  them. *Crew*: one group of agents that takes one issue. *The package*: the installer of a
  factory, which this project ships. *The owner*: the owner of the package.
- *Kiro Crew*: the agent product a factory runs on. *Kiro Crew's core* (the core): the Kiro Crew
  program itself, which a factory is installed on top of and which a factory never changes.
- *Gateway*: the server process of Kiro Crew on a machine. *Factory gateway*: the gateway that
  runs one factory. *Own gateway*: the person's everyday Kiro Crew on the same machine.
- *First gateway* and *added gateway*: a factory can run on several gateways; only the first
  sorts issues and merges (operation C). *Operation C*: adding a gateway to a factory, or moving
  one to another machine (`docs/designs/operation-c-add-and-move.md`); a gateway it adds has the
  triager and the merger off, so the merger switch tells the first gateway. *Triager*: the factory's role that sorts new issues into
  tiers; *merger*: the role that merges what passed. Each is switched on or off per gateway.
- *Factory dashboard*: the web page of the factory, served by the factory gateway. *The bell*:
  the dashboard's mark for a new notification.
- *Code host*: the GitLab or GitHub a repository lives on.
- *Release*: one published version of the package. *Version*: its name, `vX.Y.Z`. *Rehearsal
  version*: `vX.Y.Z-test.N`.
- *Installer bundle* (bundle): the zip a factory is installed and upgraded from. It holds the
  installer's files at one commit, the Issue Radar EE zip, and the files `COMMIT`, `TAG` and
  `SHA256SUMS` (ref 3).
- *Package folder*: the folder in the gateway's home that holds the unpacked files of the
  installed bundle (ref 19).
- *Issue Radar EE* (EE): the app inside the factory gateway that shows the dashboard and runs
  the crews. It is built as a zip of its own with its own version, `0.1.0+kc0.12.1` today (refs 7, 8).
- *The pin*: the file `ee.lock`, which names the EE zip a bundle must carry, by name, sha256 and
  commit (ref 7).
- *Gateway part* and *repository part* of an upgrade: what is installed in the gateway's home,
  and the factory's files that live in the repository (`.kcfactory/**`), which arrive there by a
  merge request.
- *The note*: `UPGRADE-NOTE.md` at the top of the bundle, with the sections "What changed" and
  "After the upgrade" (ref 6).
- *Channel*: the place a published bundle, its sha256 and its note are downloaded from. Its
  *address* is one URL. Its *index* is the small file `latest.json` at that address.
- *Rehearsal channel*: a second channel with the same layout, which no installed factory reads.
- *The button*: the manual pipeline job `release`.
- *The four checks*: the pipeline jobs that must succeed on a commit before the button can start
  (ref 12):
  - `test`: the package's own tests.
  - `ee-install`: the tests of EE's installer.
  - `ee-backend`: the tests of EE's backend, run on the Kiro Crew release EE is built for.
  - `ee-ui`: the tests of EE's web pages.
- `ee-bundle`: the pipeline job that builds the EE zip and the bundle of a commit on the
  default branch and keeps them as its artifacts (ref 10).
- *The merger*: the factory's agent that merges a merge request once its checks pass.
- *Gate path*: a file that only a person may merge a change to (`factory.yml`, `gate_paths`, ref 15).
- *Operation B*: the upgrade of one factory gateway by `install.sh factory upgrade`, which puts
  the previous release back when a step fails (ref 16).
- *Updater*: a small program the gateway starts after the person's yes. It lives outside the
  gateway, because operation B stops the gateway.
- *Job token*: the short-lived token GitLab gives every pipeline job (`CI_JOB_TOKEN`). It has
  the rights of the person who started the job.
- *The stand*: the test machines on which a factory is installed and upgraded for checking; a
  *stand build* is a bundle built for them, with a `stand-*` tag. *The trial*: the scripted run
  on the stand that checks each operation (`check.sh`, one row of checks for each operation).
- *T3*: the tier of a change in behaviour. A change of this tier starts from a design like this
  one.

## Design

The running example: on the morning of 2026-11-22 the owner makes the first release, `v0.2.0`.
Some days later they make `v0.3.0`, and a person whose factory gateway runs `v0.2.0` is told.

### 1. The picture

```mermaid
flowchart LR
  subgraph repo["Installer project on the code host"]
    branch["Default branch, commit abc"]
    tag["Tag v0.2.0 and release page"]
  end
  subgraph chan["Channel, generic package kirocrew-factory"]
    files["v0.2.0: bundle zip, SHA256SUMS, UPGRADE-NOTE.md"]
    index["latest: latest.json"]
  end
  subgraph reh["Rehearsal channel, package kirocrew-factory-rehearsal"]
    rfiles["v0.2.0-test.1: same three files"]
    rindex["latest: latest.json"]
  end
  subgraph machine["The person's machine"]
    gw["Factory gateway"]
    upd["Updater"]
  end
  branch -->|release button| files
  branch -->|release button| tag
  files --> index
  branch -->|rehearsal button| rfiles
  rfiles --> rindex
  index -->|read every 3 minutes| gw
  files -->|download after the yes| upd
  upd -->|install.sh factory upgrade| gw
```

### 2. The version

The version of the factory is the release tag on a commit of the default branch, in the form
`vX.Y.Z`. It is written nowhere in the repository's files. The reason: writing it into a file
needs a commit on the protected default branch, and a commit made by a pipeline would go around
the merger and its gate paths (decision D1).

How the other names relate to it:

1. `TAG` in the bundle is the version, for example `v0.2.0`. The bundle build already writes the
   tag there (ref 3), and `tools/upgrade.py` already copies it into `.kcfactory/PACKAGE` of the
   repository (ref 5).
2. `COMMIT` in the bundle stays the commit the tag points at. The bundle's file name stays
   `kirocrew-factory-<commit12>.zip` (ref 3); on the channel it sits in a folder named by the version.
3. The EE zip keeps its own version (`0.1.0+kc0.12.1`), which names the Kiro Crew core it is
   built for (ref 8). A factory version says which EE it carries through `ee.lock` inside the
   bundle. The two numbers are not made equal.
4. The name `beta-0.2` is retired. What the note calls `beta-0.2` is released as `v0.2.0`.
5. `beta-0.1` stays the name of the release before it; its tag exists.

How the next version is found:

1. The job lists the tags of the form `vX.Y.Z` with nothing after the number.
2. With none, the next version is `v0.2.0`, whichever button was pressed.
3. Otherwise it takes the highest and raises the part the button names: patch `v0.2.0` to
   `v0.2.1`, minor to `v0.3.0`, major to `v1.0.0`.
4. A rehearsal takes the same number and adds `-test.N`, where N is one more than the number of
   rehearsal tags of that number: `v0.2.0-test.1`.
5. A commit that already carries a release tag is not released again under a new number: the job
   publishes that same version once more (section 3, "Pressing again").

Both forms fit the tag grammar the bundle and the upgrade already share (ref 5).

### 3. The button

The button is the job `release` in the pipeline of every commit of the default branch. It is
drawn as one entry that opens into three: `release: [patch]`, `release: [minor]`,
`release: [major]`. Next to it sits `release-rehearsal` with the same three. The person presses
one; nothing is typed.

What GitLab itself guarantees, before the job's script runs:

1. Only an account that may merge into the default branch can press it: the project's
   maintainers (ref 14).
2. It cannot start before the jobs `test`, `ee-install`, `ee-backend` and `ee-ui` of that
   commit succeeded, because the job names them in `needs` (ref 12).
3. Two presses never run at once: the jobs share one `resource_group`.
4. A newer commit does not cancel a release that is running: the job is not interruptible, while
   the rest of the pipeline is (ref 11).

What the job does, in order, and what a failure at each step leaves behind:

1. **The version.** It fetches the tags and works out the version (section 2).
   Fails: nothing was written anywhere.
2. **The note.** It checks `UPGRADE-NOTE.md` of this commit (section 5).
   Fails: nothing was written. The message says to rewrite the note in a merge request.
3. **The EE zip.** It takes the EE zip from the artifacts of the job `ee-bundle` of the same
   pipeline and checks it against the pin (`tools/ee_pin.py zip`, ref 10). Since step 6 (#262)
   it takes the EE zip `ee-bundle` built from this commit (`dist/ee-head/`) and checks that the
   zip names this commit (decision D9).
   Fails: nothing was written.
4. **The bundle.** It puts the tag on the commit inside the job's own copy only, and runs
   `tools/build_bundle.py --tag <version>` (refs 1, 10). Fails: nothing was written; the tag dies
   with the job. This is where a pin that is behind the EE source is refused; the message says
   to move the pin first (section 11 says until when this is needed). Since step 6 it runs with
   `--own-ee`, which writes the bundle's `ee.lock` from that zip, so a pin that is behind no
   longer stops it.
5. **The files.** It uploads the bundle, a `SHA256SUMS` with the bundle's line, and the note to
   the channel, in the folder of the version, with the job token (ref 13).
   Fails: some files may sit in a folder that no index names. No gateway reads them. The next
   press writes them again.
6. **The tag and the release page.** It asks GitLab to create the release `vX.Y.Z` on this
   commit, which creates the tag. The page shows the note, the sha256 and links to the files.
   Fails: as after step 5. No tag exists, so the next press computes the same version.
7. **The index.** It uploads `latest.json` with the new version (section 4). Only now can a
   gateway see the release.
   Fails: the tag and the page exist, and gateways still see the previous version. Pressing the
   same button again on the same commit finishes the job (see below).
8. **The proof.** It downloads the index and the bundle back from the channel and compares the
   sha256. Fails: the job is red and says which of the two does not match.

```mermaid
sequenceDiagram
  actor O as The owner
  participant J as Job release
  participant C as Channel
  participant H as Code host of the installer project
  O->>J: press patch, minor or major
  J->>H: step 1, fetch the tags
  J->>J: steps 1 to 4, version, note, EE zip, bundle
  J->>C: step 5, bundle, SHA256SUMS, note
  J->>H: step 6, release vX.Y.Z, which creates the tag
  J->>C: step 7, latest.json
  C-->>J: step 8, index and bundle read back
  J->>O: green, or red with the step that failed
```

**Pressing again.** A second press of the same button on a commit that already carries a
release tag makes no new version. It finishes or repeats the release of that version. For each
of the eight steps:

1. **The version: replaced.** The job takes the version from the release tag on the commit. It
   computes no new number, whichever of the three buttons was pressed.
2. **The note: runs.** The check is the same and gives the same answer as on the first press:
   the commit and its note did not change, and the commit's own tag does not count as the
   previous release.
3. **The EE zip: runs.** The same check against the pin.
4. **The bundle: runs.** The job builds the bundle again with the tag the commit carries. Two
   builds of one commit with one EE zip and one tag give the same bytes (ref 3), so the sha256
   on the release page stays true.
5. **The files: runs.** The job uploads the three files again into the folder of that version.
   They replace files with the same bytes, or fill in what a failed first press left out.
6. **The tag and the release page: skipped.** Both exist. The job changes neither.
7. **The index: runs.** The job writes `latest.json` with that version.
8. **The proof: runs.** The job downloads the index and the bundle back and compares the sha256,
   as on the first press.

**A rehearsal** runs the same eight steps with a rehearsal version and the rehearsal channel.
It creates a real tag `vX.Y.Z-test.N` and a release page titled "Rehearsal". Its purpose is to
prove, before the real press, that the job token may create a tag and upload packages.

**What the button does not do.** It makes no commit, pushes to no branch and opens no merge
request. Read on 2026-11-22: the default branch takes pushes from maintainers only, a job token
may not push to this repository at all, and the project has no token variable that could
(ref 14). A token that could push to the default branch would also be a way around the merger.

### 4. The channel

The channel is a generic package of the installer project, named `kirocrew-factory`. Its layout:

1. `<address>/<version>/kirocrew-factory-<commit12>.zip`: the bundle.
2. `<address>/<version>/SHA256SUMS`: one line, the bundle's sha256 and file name.
3. `<address>/<version>/UPGRADE-NOTE.md`: the note, with the version in its first line.
4. `<address>/latest/latest.json`: the index.

The address today is `<this GitLab's API>/projects/<the project's id>/packages/generic/kirocrew-factory`.
The rehearsal channel is the same address with `-rehearsal` at the end.

The index is one JSON object:

- `version`: `v0.2.0`.
- `commit`: the full commit.
- `bundle`: the bundle's file name.
- `sha256`: the bundle's sha256.
- `kirocrew`: the core the release is built for, from `ee.lock` (ref 7).
- `previous`: the release the note upgrades from.
- `published`: the time, in UTC.

**The address is one value, written in one place.** It is not a file of the repository: the
files a bundle ships may not name this code host (`tests/test_no_internal_refs.py`), and the
pipeline knows the address anyway.

1. The button builds the address from the pipeline's own variables (`CI_API_V4_URL`,
   `CI_PROJECT_ID`) and the package's name. No address is written in the code.
2. The bundle build adds a file `CHANNEL` to the bundle, with that address as its only line,
   the way it adds `TAG` and `COMMIT` (ref 3). A rehearsal's bundle gets the real channel's
   address too, so a rehearsal never teaches a gateway to read rehearsals.
3. An installed gateway finds `CHANNEL` in its package folder (ref 19) and reads the index
   from there. A bundle with no `CHANNEL` (a stand build) shows no notice.
4. A gateway setting, `release_channel`, overrides the file. It is for the stand and the trial,
   which point a gateway at the rehearsal channel.

**Moving the channel later**, to GitHub for example, then takes one release and no change on
any gateway:

1. The pipeline on the new code host makes a release. The `CHANNEL` of its bundle names the new
   address.
2. The files of that one release and an index that names it are also put at the old address.
3. A gateway that still reads the old address finds that release in the old index and shows
   its notice.
4. After the person's yes, the gateway installs that release. Its package folder now holds the
   new `CHANNEL`.
5. From then on the gateway reads the index at the new address.
6. Later releases go to the new address only.

```mermaid
sequenceDiagram
  participant R as Pipeline on the new code host
  participant N as New channel
  participant O as Old channel
  participant G as Factory gateway
  actor P as The person
  R->>N: the release, its CHANNEL names the new address
  R->>O: the same release and an index that names it
  G->>O: read the index, as before
  G->>P: notice
  P->>G: Update
  O-->>G: the bundle with the new CHANNEL
  G->>N: read the index, from now on
```

**Who may read.** This GitLab answers no request without a sign-in (ref 14), and the project is
visible to every signed-in account. So a gateway reads the channel with the login it already has
for its repository, and only when the channel is on the same host as that repository. A gateway
whose repository is on another host cannot read this channel; its dashboard says so in one line
and nothing else changes. The move to a public address removes this limit.

### 5. The note

The note stays the file `UPGRADE-NOTE.md`, written by people and crews in merge requests. The
button cannot write into the commit, so the file cannot carry the number. The rules change:

1. The first line is `# Upgrade note: next`. The word `next` stands for the version the button
   will give. The bundle build accepts `next`, or the tag itself, for a release tag (today it
   accepts only the tag, ref 2).
2. The line `Previous release: <name>` must name the newest release before this commit: the
   highest `vX.Y.Z` tag, or `beta-0.1` when there is none.
3. The file must differ from the note at that previous release.
4. The two sections must have text, as today (ref 2).

Rules 2 and 3 keep what the old rule was for: every release writes its own note. In the running
example:

1. The owner releases `v0.2.0`. Its note says `Previous release: beta-0.1`.
2. The owner presses the button on a later commit whose note is unchanged. The job refuses:
   rule 2 now asks for `Previous release: v0.2.0`, and rule 3 finds the note of `v0.2.0`.
3. A merge request rewrites the note for the next release, with `Previous release: v0.2.0`.
4. The owner presses again on the commit of that merge request. The check passes.

The copy on the channel and the release page get the real version in the first line. Inside the
bundle the note says `next`, and `TAG` next to it says which release it is.

### 6. The gateway looks, and tells the person

The factory gateway knows its own version from `TAG` in its package folder.

1. At its start, and every 3 minutes after, it downloads the index (#602). One "Check now" link
   on the dashboard does the same at once. A person sets how often on the general Settings page,
   in its Refresh section, down to "only at start and on Check now". The value is the gateway's,
   kept in the app's data, and `ee-config export` carries it. While the index cannot be read, the
   next look waits at least 30 minutes; "Check now" still looks at once.
2. It compares the index's `version` with its own by the three numbers. A rehearsal version
   counts as newer only when the channel's address comes from the setting `release_channel`
   (the stand and the trial), never when it comes from the bundle's `CHANNEL`, and its notice
   says it is a rehearsal version (#271). An installed factory reads `CHANNEL`, so it is never
   offered a rehearsal.
3. Not newer: no notice, only one grey line with the installed version and "Check now" (#271).
   With no channel at all (a stand build with no `CHANNEL` and no setting), nothing is shown.
4. Newer, and `kirocrew` is the core this gateway runs: it shows the notice "Version v0.3.0 is
   out", with the note's "What changed", the sha256, and the buttons "Update" and "Later".
5. Newer, but built for another core: it shows "Version v0.3.0 is out. It needs Kiro Crew A;
   this gateway runs B. Nothing will change here." There is no "Update" button.
6. It rings the bell once for each version, not at every look (ref 18).
7. The index cannot be read: one grey line, "Could not read the release channel", with the
   address and the reason. No bell.

Looking changes nothing on the gateway except the notice. "Later" hides the notice until the
next version or the next start.

What moves between the gateway, the channel and the person:

```mermaid
sequenceDiagram
  participant C as Channel
  participant G as Factory gateway
  actor P as The person
  G->>C: ask for the index, at start and every 3 minutes
  C-->>G: latest.json, version, sha256, core
  G->>G: compare the version with its own TAG
  G->>P: notice, and the bell once for each version
  P->>G: Later, or Update
```

The states of one gateway, from the look to the end of an update (sections 7 and 9):

```mermaid
stateDiagram-v2
  [*] --> UpToDate
  UpToDate --> Offered: index names a newer version, same core
  UpToDate --> OtherCore: newer version, another core
  Offered --> UpToDate: Later
  Offered --> Updating: the person chooses Update
  Updating --> Updated: operation B ended ok
  Updating --> PutBack: a step failed, previous release runs
  Updating --> Offered: nothing was changed, check or quiet
  PutBack --> Updating: Try again
  Updated --> UpToDate: repository merge request merged
```

### 7. After the yes

"Update" is the only thing that starts an update. What follows:

1. The gateway writes a request file in its home: the version, the index it read, the time.
2. The gateway shows "Updating to v0.3.0", and, after items 3 and 4, starts the updater as a
   process of its own, outside what stopping the gateway ends: its process group, and under
   systemd its unit (a transient unit of its own).
3. The gateway downloads the bundle into a new folder in its home, with the channel's login
   (section 4, "Who may read"); the updater never holds a token (#272).
4. The gateway compares the bundle's sha256 with the index. Different: it deletes the file,
   writes the result `download` and stops; the updater is not started. Nothing was changed.
5. The updater unpacks the bundle and runs the checks operation B asks for before anything else:
   `shasum -a 256 -c SHA256SUMS` and `tools/ee_pin.py zip` (ref 17).
6. The updater runs `install.sh factory upgrade --home <home>` from the unpacked EE zip, with
   the mode the person chose in the button's dialog (#340: "when it suits" first, then "right
   now"; `--when-it-suits --wait-quiet 120` or `--now`, and the route refuses a yes without
   one; when it suits gives up after two hours, inside the updater's own limit). This is
   operation B: it stops the factory, waits until crews are quiet in that mode, installs,
   checks, resumes, and puts the previous release back when a step fails (ref 16).
7. The gateway that runs afterwards reads `factory.state.json` and the request file and shows
   how it ended (section 9).
8. With the result `ok`, the first gateway offers the repository part for each repository it
   serves: a button "Finish the upgrade on <repository>" that opens a chat in the factory gateway
   with the phrase "finish the upgrade on <repository>" (ref 17), as "New product on the factory"
   opens its chat (decision A on #272: nothing runs on a repository without the person's click).
   That chat runs `tools/upgrade.py` and opens one draft merge request.
9. The person merges the merge request. `.kcfactory/**` is a gate path, so nobody else can.

The transfer path (steps 1 to 6) and the result path (steps 7 to 9):

```mermaid
sequenceDiagram
  actor P as The person
  participant G as Factory gateway
  participant U as Updater
  participant C as Channel
  participant F as Code host of the repository
  P->>G: Update
  G->>C: request file, then ask for the bundle of the version
  C-->>G: the bundle
  Note over G: sha256 differs, result download, stop here
  G->>U: start the updater with the bundle's file
  U->>G: operation B, stop, install, check, resume
  G->>P: how it ended, from factory.state.json and the request file
  P->>G: Finish the upgrade on the repository
  G->>F: draft merge request with the repository part
  P->>F: merge
```

The reason for the updater: operation B stops the gateway, so the gateway cannot run it from
inside itself. The reason the person's yes is a button and not a phrase to an agent: a factory
on a server must be updatable from the dashboard, with nobody signed in to the machine.

Kiro Crew's core changes only with a bundle built for another one: `install.sh factory upgrade`
then replaces it with a way back (#468, `operation-b-upgrade.md`, step 7a), where it used to be
refused (ref 16). Section 6 does not offer such a bundle.

### 8. A factory with several gateways

Decision O8 says all gateways of one factory run the same bundle (ref 20). An update cannot
happen on all of them at the same moment, so the order is fixed and the time in between is kept
short:

1. Each gateway shows its own notice and waits for its own yes.
2. The added gateways go first. An added gateway does the gateway part only; it opens no merge
   request.
3. The first gateway's notice carries one extra line: "If this factory has added gateways,
   update them first", and "Update" asks for a second confirmation that this was done.
4. The first gateway goes last and opens the repository's merge request.

```mermaid
sequenceDiagram
  actor P as The person
  participant A as Added gateway, each one
  participant G1 as First gateway
  participant F as Code host of the repository
  A->>P: notice, version v0.3.0 is out
  G1->>P: notice, with the line update added gateways first
  P->>A: Update
  A->>A: gateway part only, no merge request
  P->>G1: Update, and confirm the added gateways are done
  G1->>G1: gateway part
  G1->>F: draft merge request with the repository part
  P->>F: merge
```

The reason for this order: the EE of every release works with the repository part of the release
before it (ref 17). So all gateways can be on the new version while the repository is still on
the old one. The other order would put a new repository part under an old gateway, which nothing
promises.

Gateways cannot see each other's version today, so step 3 rests on the person's answer, as the
move of an installed copy already does (`--confirm-gateway`, ref 5).

A gateway knows it is the first one by its merger switch: only the first gateway merges, and an
added gateway is made with the merger and the triager off (operation C). A gateway with the merger
on shows the extra line and asks for the confirmation; one with the merger off does the gateway
part only and offers no repository part (#272). A switch file that cannot be read counts as the
first gateway: the confirmation is asked rather than skipped.

### 9. When the upgrade put the previous release back

The notice turns into a result, read from `factory.state.json` (ref 16) and the request file:

1. `ok`: "This gateway runs v0.3.0", and on the first gateway one button "Finish the upgrade
   on <repository>" for each repository it serves (section 7, item 8, D10).
2. `resume`: the new release is installed and runs, but operation B's last step did not take
   the Resume: "This gateway runs v0.3.0, but the factory did not take its Resume", and the
   person presses Resume. Nothing was put back.
3. `check`, `quiet` or `called_off`: "Nothing was changed", with the reason (crews still
   working, the gateway did not answer, the upgrade called off while it waited). "Update" is
   offered again.
4. `download`: "The downloaded bundle does not match the published sha256. Nothing was changed."
5. `stop`, `core` (#468), `install`, `tools`, `start` or `verify`: "The update to v0.3.0 failed at step
   <step>. The previous version v0.2.0 runs again." Below it, the last lines the command
   printed, and the button "Try again".
6. The previous release did not start either: "The factory gateway is stopped. The copy of
   v0.2.0 is kept; the next run puts it back first." This one also rings the bell.

The gateway never tries again by itself.

```mermaid
flowchart LR
  run["The updater ran"]
  run -->|ok| ok["Runs v0.3.0, Finish the upgrade on each repository"]
  run -->|resume| resume["Runs v0.3.0, press Resume"]
  run -->|check, quiet or called_off| same["Nothing was changed, Update offered again"]
  run -->|download| bad["Bundle does not match, nothing was changed"]
  run -->|stop, install, tools, start, verify| back["Previous version v0.2.0 runs again, Try again"]
  run -->|previous release did not start| stopped["Gateway stopped, copy of v0.2.0 kept, bell"]
```

### 10. `main` becomes the default branch, once

The owner decided on 2026-11-22 (decision O1):

1. `main` becomes the default branch.
2. The project works trunk-based: every merge request goes into the default branch. A
   long-lived branch beside it is a rare exception.
3. `beta/v0.2` ends once `main` holds it.

The move is the owner's own action; no pipeline and no crew does it. It is not needed for the
first release. `main` holds one commit that `beta/v0.2` lacks, a merge with no content of its
own (#248), so nothing is lost.

1. The owner chooses "Stop" on the factory dashboard, so the factory takes no new work, and
   waits until crews are quiet.
2. A person merges one merge request into the default branch, which is still `beta/v0.2`, that
   sets `default_branch: main` in `factory.yml` (ref 15).
3. In Settings, Repository, Protected branches, the owner allows force push on `main` for
   maintainers.
4. The owner runs `git push --force-with-lease origin origin/beta/v0.2:refs/heads/main`.
5. The owner switches force push off again and gives `main` the rules `beta/v0.2` has.
6. In Settings, Repository, the owner makes `main` the default branch.
7. The owner points the open merge requests at `main`, and the weekly schedule too (ref 14).
8. The owner checks that `main` holds the last commit of `beta/v0.2`, removes the protection of
   `beta/v0.2` and deletes it.
9. The owner chooses "Resume" on the factory dashboard.

```mermaid
flowchart LR
  subgraph before["Before"]
    b1["beta/v0.2, default branch, all merge requests, the button"]
    m1["main, an old state"]
  end
  subgraph after["After"]
    m2["main, default branch, all merge requests, the button"]
    b2["beta/v0.2, deleted"]
  end
  b1 -->|pushed over main, once| m2
  m1 -->|replaced| m2
  b1 -->|ends| b2
```

After it, `main` is the default branch and the only long-lived one. The button lives in the
default branch's pipeline, so it follows.

### 11. What this replaces

- **#171** (release the closed beta) is done by step 1, the first press and section 10. It is
  closed by them and needs no work of its own.
- **The job of #234** (move the pin from a pipeline) was never switched on (ref 9). Step 6 makes
  it unnecessary: a release builds the EE of its own commit and writes the bundle's `ee.lock`
  itself. Until step 6, the button needs a current pin and says so when it is behind.
- **The one-off pin moves** (#242, #255) end with step 6. #255 is the last one; the first
  release needs it merged.
- **Local stand tags** and bundles built on a laptop to hand to a person are replaced by the
  rehearsal button. The tag `stand-ci-*` that `ee-bundle` puts on every commit inside its own
  job stays (ref 10); it is never pushed.
- **#169** (the note) is done; section 5 changes its first line and its check.
- **#170** (refuse another core) is done; section 6 uses the same fact before the yes.

### 12. How it is checked

- The button's script has tests that run it against a channel in a local folder: the next
  version from a set of tags, a rehearsal, a refused note, a failed upload that leaves no index,
  a second press on a released commit.
- A rehearsal press on the real project is the check that the job token has the rights.
- The reading side and the updater are tested against a small web server on the same machine.
- The trial runs the whole path on the stand: a gateway on the previous release, the rehearsal
  channel, the yes, the test issue; and once with a bundle broken on purpose (ref 21).

## Decisions

### The design's decisions

**D1. Where does the one version live?**
- (a) In a file of the repository, raised by the button, as the model does (ref 22). The button
  must then push a commit to the protected default branch. No token in the project can, and one
  that could would let a pipeline change gate paths with no person.
- (b) In a file, raised by a merge request before the press. The person merges a merge request
  for every release, and the button's choice says nothing new.
- (c) In the release tag only; the button computes it.

Choice: (c). It costs the person nothing and needs no new secret. The cost: the repository's
files do not say which version they are; the tag, the bundle's `TAG` and the dashboard do.

**D2. What is the first version, and what happens to `beta-0.2`?**
- (a) `v0.1.0`. It breaks the line `beta-0.1`, `beta-0.2` people already know.
- (b) `v0.2.0`, and `beta-0.2` is never used as a tag.
- (c) Keep `beta-0.N` names. They have no patch, minor and major to choose from.

Choice: (b).

**D3. How does the person pick patch, minor or major?**
- (a) A variable typed into the manual job's form. A typing mistake is possible; it is two
  screens deep.
- (b) "Run pipeline" with a drop-down. It starts a whole new pipeline, about 45 minutes with
  the EE build (ref 10), before anything is released.
- (c) One job drawn as three buttons (`parallel: matrix`), in the pipeline that already ran.

Choice: (c). One press, nothing typed, and the commit released is the commit that was tested.

**D4. What does a gateway read to learn the newest version?**
- (a) GitLab's list of releases. A move to GitHub then changes code, not one address, and a
  rehearsal's release page sits in the same list.
- (b) A list of package versions from GitLab's API. The same cost as (a).
- (c) One small file at a fixed address, `latest.json`.

Choice: (c). GitHub has the same kind of fixed address for a file of the latest release.

**D5. Where does the channel's address live?**
- (a) A constant in the gateway's code and another in the pipeline. Two places to change.
- (b) A setting on every gateway only. Every person must be told the new address.
- (c) A file `CHANNEL` in the repository, carried by the bundle. The shipped files would then
  name this code host, which the bundle's own guard refuses.
- (d) A file `CHANNEL` that the bundle build adds, from the address the pipeline already
  knows, with a setting that overrides it.

Choice: (d). A release itself carries the address to every gateway, and no file of the
repository names a host.

**D6. How does the note name its release, when the button cannot write the file?**
- (a) A merge request writes the number into the note before the press. The button's choice
  must then agree with it, so the choice is made twice.
- (b) The build writes the number into the bundle's copy of the note. The bundle then holds a
  file that differs from the commit, which the build promises not to do (ref 3).
- (c) The note says `next`; `TAG` says the number; the check asks that the note is new.

Choice: (c).

**D7. Where is the person's yes said?**
- (a) To the agent of the own gateway, as a phrase, like operation B today. Nothing new runs
  inside the gateway. But a factory on a server has nobody signed in to say it.
- (b) A button in the notice; the gateway starts an updater outside itself.

Choice: (b). Operation B by phrase and zip keeps working as it is.

**D8. In which order do several gateways update?**
- (a) The first gateway first. A new repository part can then land under an old added gateway.
- (b) The added gateways first, the first gateway and the merge request last.

Choice: (b) (section 8).

**D9. How does a release get the EE of its own commit?**
- (a) A merge request moves the pin before every release, by hand or by the job of #234. By
  hand it is a person's work each time; the job needs a token only the owner can create
  (`FACTORY_PIN_TOKEN`, a project access token that may push a branch and open a merge request).
- (b) The button commits the pin. Refused for the reason of D1 (a).
- (c) For a release, the job builds the EE zip of the release commit, and the bundle build writes
  the bundle's `ee.lock` from that zip. The tests of that commit ran on that EE.

Choice: (c), as step 6. Until then (a) by hand, which the first release already has in #255.

**D10. Who starts the repository part after a gateway part that ended `ok`?** (#272)
- (a) The dashboard offers one button "Finish the upgrade on <repository>" for each repository,
  which opens the chat of the repository part with its phrase, as "New product on the factory"
  opens its chat.
- (b) The backend starts it by itself, as a turn of the gateway's own agent. That is a session of
  a new kind, neither the person's chat nor a crew, and would need a design of its own.

Choice: (a) (section 7, item 8). Nothing runs on a repository without the person's click, and the
person merges that merge request anyway (a gate path). Decided by the owner on #272.

### Decisions for the owner

**O1. Which branch is the default one after `main` becomes `beta/v0.2`?**
- (a) `beta/v0.2` stays the default and `main` is moved by hand after every release. A hand
  step for ever, or a token that may push to a protected branch.
- (b) `beta/v0.2` stays the default and `main` is deleted. It goes against the owner's decision 4.
- (c) `main` becomes the default and `beta/v0.2` ends (section 10). One quiet half hour, once.

Decided by the owner on 2026-11-22: (c). `main` becomes the default branch and the project
works trunk-based: every merge request goes into the default branch, with no long-lived branch
beside it except in rare cases. `beta/v0.2` ends once `main` holds it.

**O2. Who may write to the channel?** Before the decision, every account with the Developer
role on the installer project could upload a package, and so could a job of any pipeline, a
merge request's included. The crews of this project work with such accounts.
- (a) Leave it. A crew's pipeline could then replace the index, and a person's yes would install
  what it names.
- (b) The owner protects the tag pattern `v*` for maintainers and adds a package protection
  rule for `kirocrew-factory*` (push: maintainers), if this GitLab offers the rule for generic
  packages. Two settings, no secret.
- (c) As (b), and the gateway also compares the sha256 with the release page of the tag.

Decided by the owner on 2026-11-22: (b). This GitLab offers the rule for generic packages, and
both protections are on since that day (ref 14):

1. The tag pattern `v*` is protected: only maintainers may create such a tag.
2. A package protection rule covers generic packages named `kirocrew-factory*`: only
   maintainers may upload one.

## Steps

Each step is one merge request into the default branch. The first release of the morning of
2026-11-22 needed step 1 only, plus a current pin (#255). All six are merged; #602 changed how
often step 3's look runs and wrote the steps in this form.

1. **A release is one press of a button.** The press works out the next version, checks the
   note, builds the bundle and puts it, its sha256 and its note on the channel, with a tag, a
   release page and an index that names it. A rehearsal press does the same on a channel of its
   own.

   The parts are `tools/release.py` (sections 2, 3 and 5; standard library only; the job token
   and the address come from the pipeline's variables, never from an argument or a file),
   `tools/build_bundle.py` (`--tag <tag>`, which must point at the commit; `--channel <address>`,
   which adds the file `CHANNEL`; a note whose first line is `next` for a release tag), the jobs
   `release` and `release-rehearsal` in `.gitlab-ci.yml`, `UPGRADE-NOTE.md` with the first line
   `next`, and `docs/areas/bundle-and-pins.md`. **Needs** nothing. Done when
   `python3 -m pytest tests/test_release.py tests/test_bundle.py` passes with the cases of
   section 12 against a channel in a local folder, and on the default branch
   `release-rehearsal: [minor]` ends green and
   `python3 tools/release.py verify --channel <rehearsal address>` prints the rehearsal version
   and exits 0 after comparing the downloaded bundle's sha256 with the index.
   after: nothing
2. **A gateway can read its channel.** It reads the index with the repository's own login on
   the same host only, and says the installed version, the newest one, its sha256, whether the
   core fits, the address, or why it could not read it.

   The parts are the EE backend module of the reading side, which takes the address from
   `CHANNEL` of the package folder or from the setting `release_channel`, and
   `ee-config release --port <n>`, which prints that answer as one JSON line. **Needs** step 1,
   and decision O2 taken with both of its protections on. Done when the backend tests pass
   against a local web server (newer, same, rehearsal ignored, other core, unreadable), and
   `ee-config release` on a stand gateway pointed at the rehearsal channel prints the
   rehearsal's version.
   after: 1
3. **The gateway tells the person that a release is out.** It looks at its start, every 3
   minutes after (#602; every 6 hours before it), and on "Check now"; a person sets how often on
   the Settings page. It shows the notice, the other-core text or the grey line, and rings the
   bell once for each version (section 6).

   The parts are the EE look and notice (`ee_release_notice.py`), the notice on the factory
   dashboard and the Settings line (#602). Until step 4 the notice names operation B's phrase and
   the bundle's address instead of the "Update" button. **Needs** step 2. Done when the backend
   and UI tests pass, with one screenshot of the notice in the merge request, and a stand gateway
   on the previous release shows the notice for a rehearsal version it is pointed at.
   after: 2
4. **The person's yes updates the gateway.** After "Update" the gateway downloads the bundle,
   checks it, installs it, and shows how it ended, with "Try again"; the first gateway then starts
   the repository part, and an added gateway goes in its order.

   The parts are the "Update" button, the request file and the updater (section 7), the results
   on the dashboard (section 9), the order of section 8, and `skills/kirocrew-factory/upgrade.md`
   (the notice as a second way in, `TAG` as the release's name). **Needs** step 3, and operation
   B merged (#207, #208). Done when the tests pass against a local channel with a good bundle
   (result `ok`, the new `TAG` installed), a bundle whose sha256 differs (`download`, nothing
   changed) and a bundle made by `break-bundle.py` (`verify`, the previous release runs, the
   notice says so).
   after: 3
5. **The trial checks an update from end to end.** A trial person sees the notice, nothing
   changes before the yes, after it the new release runs on the same core, the repository's merge
   request is there as a draft, and after a broken bundle the previous release runs and the
   notice names the step.

   The parts are `testenv/trial/checks/U.py` (ids `it#u1` to `it#u6`) and
   `testenv/trial/brief-U.md` for the tester. **Needs** step 4 and the life-cycle stand. Done
   when `check.sh` with the new row passes on the stand, against the rehearsal channel.
   after: 4
6. **A release carries the EE of its own commit.** A release builds the EE of the commit it
   releases and pins the bundle to it, so it does not wait for a pin merge request.

   The parts are the release job, `tools/build_bundle.py`, which writes the bundle's `ee.lock`
   from that EE zip (decision D9), and `tools/ee_pin.py`, whose `prepare` and `merge-request`
   are removed (ref 9). **Needs** step 1. Done when `tests/test_bundle.py` passes with a commit
   whose `ee.lock` is behind and that builds as a release, and a rehearsal press on such a commit
   ends green.
   after: 1

```mermaid
flowchart LR
  s1["1 One press releases"] --> s2["2 A gateway reads its channel"]
  s2 --> s3["3 The gateway tells the person"]
  s3 --> s4["4 The yes updates the gateway"]
  s4 --> s5["5 The trial checks an update"]
  s1 --> s6["6 A release carries its own EE"]
```

## Backward compatibility

- A bundle with a `stand-*` tag builds as before, and its note may keep naming a release.
- `install.sh factory upgrade` and the phrase of operation B are unchanged, except that since
  #340 the command takes a mode (`--when-it-suits` or `--now`). Run with neither and no terminal
  from `<home>/updates/` (the Update button of a release before it), it waits when it suits
  for at most 30 minutes, as that release did; a bundle from the channel is an ordinary bundle.
- A gateway installed before step 3 shows no notice. It is upgraded once by operation B, by hand.
- `tools/upgrade.py` reads `TAG` as before; `v0.2.0` fits its grammar (ref 5).
- The tag `beta-0.1` and its release page stay.
- A released bundle holds one new file, `CHANNEL`. While the channel is on this GitLab, that
  file names this host; the guard that keeps internal names out of a bundle checks the
  repository's files, which stay clean.
- After section 10, a clone that follows `beta/v0.2` must switch to `main`.

## Security considerations

- **The button's rights.** The job uses only the job token, which has the rights of the person
  who pressed. No new secret is stored. Only people who may merge into the default branch can
  press.
- **No push.** The job cannot change a branch, so it cannot go around the merger or a gate path.
- **Who can forge a release.** See decision O2. Since 2026-11-22 only maintainers can upload the
  index and the files; before that day any Developer account of the installer project could
  replace them. The sha256 check of section 7 protects against a damaged download, not against
  a forged index.
- **The tag.** `v*` is a protected tag since 2026-11-22 (ref 14), so only maintainers can create
  one. A pushed tag alone publishes nothing; only the index does.
- **The yes.** The gateway downloads and runs nothing before it. The notice shows the version
  and the sha256 the person agrees to.
- **The updater** runs as the gateway's user, with no more rights than `install.sh` has today.
  It takes the version and the address from the request file the gateway wrote, never from the
  page.
- **The gateway's login** is sent to the channel only when the channel's host is the
  repository's host. It is never sent to another host, and never printed.
- **The core.** Nothing here installs or changes Kiro Crew.
- **Signing.** Bundles are not signed. A key would need a place only the owner controls; that
  is a question for the move to a public channel.

## Alternatives considered

- A channel branch holding the built files, as the model has (ref 22). It needs a push from the
  pipeline, which this project does not allow (ref 14).
- A release made by pushing a tag from a laptop. It is today's hand step under another name.
- The gateway updating by itself at night. The owner decided against it for now.
- One version number for the factory and EE. EE's version names the core it is built for
  (ref 8); making them equal would rebuild EE for every release of the installer's own files.

## Open questions

1. **Can every gateway's login read the channel?** The project is visible to signed-in accounts;
   it was not checked that the bot account of a project access token of another project may
   read it. Step 2's stand check answers it. If not, the person's own token is used.
2. **Does a process started by the gateway outlive the gateway's stop?** On macOS under the
   login service and on Linux under systemd, a stopped service can take its children with it.
   Step 4 must prove it on both; if it does not hold, the updater is started through the login
   service as a job of its own.
3. **Gateways of one factory cannot see each other's version.** Section 8 rests on the person's
   answer. A record on the code host would remove that; not designed here.

## Code references

Read on `origin/beta/v0.2` at `37677dc6`, and through GitLab's API on 2026-11-22.

1. `tools/build_bundle.py:154-163`: the bundle's tag is one that points at the commit; a release
   tag wins over `stand-*`, then the first by name.
2. `tools/build_bundle.py:170-204`: the note's check; line 200 refuses a release whose note
   names another release than the tag.
3. `tools/build_bundle.py:238-247`: `COMMIT` and `TAG` are added; the zip is named
   `kirocrew-factory-<commit12>`. Lines 36-37: the same commit, EE zip and tags give the same bytes.
4. `tools/build_bundle.py:261,284`: the bundle's sha256 goes into `dist/SHA256SUMS` and is
   printed with "Publish this sha256 on a second channel".
5. `tools/upgrade.py:167`: the tag grammar, shared by the bundle (`tools/build_bundle.py:53`).
   `tools/upgrade.py:284`: the tag is written into `.kcfactory/PACKAGE`. Lines 60-61 of its
   header: `--confirm-gateway`.
6. `UPGRADE-NOTE.md:1,3,8,19`: `# Upgrade note: beta-0.2`, `Previous release: beta-0.1`, the two
   sections.
7. `ee.lock:9-12`: `zip`, `sha256`, `commit`, `kirocrew=0.12.1`.
8. `apps/issue-radar-ee/tools/build-release.sh:92,99,208`: EE's version comes from its
   `pyproject.toml`, must end in `+kc<core>`, and the zip names its commit in `COMMIT`.
9. `tools/ee_pin.py` at `b65dc565`, lines 178-179, 293 and 335: `prepare` and `merge-request`,
   the branch `ee-pin`, the variable `FACTORY_PIN_TOKEN`. No file under `.gitlab-ci.yml`,
   `.gitlab/` or `.factory/` called them; step 6 (#262) removed them.
10. `.gitlab-ci.yml:85-125`: `ee-bundle`, on the default branch only (125), allowed to fail (90),
    45 minutes (89); the EE zip of the commit itself, for the release (103, step 6); the EE zip at
    the pin is checked (110); a local tag `stand-ci-*` (113); the bundle (114); `dist/` kept as
    artifacts (120).
11. `.gitlab-ci.yml:12,14`: a new commit cancels interruptible jobs; every job is interruptible
    by default.
12. `.gitlab/checks.yml:11,47,72,116`: the jobs `test`, `ee-install`, `ee-backend`, `ee-ui`.
13. `.gitlab/ee-ui/trusted.py:133,136`: a job already writes generic packages of this project
    with the header `JOB-TOKEN`.
14. The project's settings (API, 2026-11-22): visibility `internal`; GitLab 18.11.13; packages
    and releases enabled; `ci_push_repository_for_job_token_allowed` false. Protected branches:
    `beta/v0.2` (push and merge: maintainers), `main` (push: no one, no force push),
    `release-prep`. Protected tags: `beta-*` and, since decision O2, `v*` (create: maintainers).
    Package protection rules, since decision O2: generic packages `kirocrew-factory*` (push:
    maintainers). Variables, by name: `FACTORY_READ_TOKEN`,
    `FACTORY_COMMENT_TOKEN`, `KIRO_API_KEY`; none is `FACTORY_PIN_TOKEN`. One release:
    `beta-0.1`. One schedule, on `beta/v0.2`. A request with no sign-in is redirected to the
    sign-in page.
15. `factory.yml:11`: `default_branch: beta/v0.2`. `factory.yml:144-161`: the gate paths, with
    `.gitlab-ci.yml` (152), `ee.lock` (157), `tools/build_bundle.py` (160).
16. `apps/issue-radar-ee/install.sh:42-46`: `factory upgrade`. Line 2790: the installed commit is
    read from `data/package/COMMIT`. Line 2841: `factory.state.json`. Line 2020: a zip for
    another core is refused.
17. `skills/kirocrew-factory/upgrade.md:17` (the core is not upgraded), `:28-29` (a release's
    EE works with the repository part of the release before), `:35` (the zip's checks), `:47`
    (the results), `:64` (the second phrase), `:69-84` (the repository part, one merge request).
18. `apps/issue-radar-ee/src/kirocrew_ee/issue_radar/backend/needs_you_notify.py:40-46,125`: how
    the app rings the bell today.
19. `apps/issue-radar-ee/src/kirocrew_ee/issue_radar/backend/ee_factory_start.py:21`: the package
    folder, `data/package`.
20. `docs/designs/operation-c-add-and-move.md:1018`: decision O8.
21. `docs/designs/operation-b-upgrade.md:384`: the trial's checks of operation B;
    `apps/issue-radar-ee/testenv/trial/checks/B.py` and `break-bundle.py`.
22. `github.com/umaxfun/factorycrew`, `.github/workflows/release.yml` and `scripts/release.sh`:
    one button with patch, minor, major; the version raised in a file and pushed with the tag; a
    tag with a suffix goes to a staging channel; a refused push stops before anything is published.
