# Upgrade note: next

#N numbers are issues of the project's tracker in its home repository.

Previous release: v0.5.0

The note for the agent that upgrades a factory to this release (`skills/kirocrew-factory/upgrade.md`).
Every release carries one; the bundle build refuses a release without it (`tools/build_bundle.py`).

## What changed

### Kiro Crew stays 0.14.0

- This release runs on Kiro Crew 0.14.0, as v0.5.0 did (`ee.lock`, `kirocrew=0.14.0`;
  `apps/issue-radar-ee/CORE` is the same upstream commit, `648afb5417`). The upgrade keeps the
  factory's core.
- A factory gateway no longer offers Kiro Crew's own "Update available": `install.sh factory`
  points the core's update feed at an address where nothing listens, next to
  `KIRO_NO_AUTO_UPDATE=1` (#652). The person's own gateway is not changed.
- The core patch for Kiro Crew 0.12.0 is gone; `install.sh core-patch` and `tools/stock-core.sh`
  no longer apply it (#644).

### The installer on GitHub

- The one install line names the published repository on GitHub over HTTPS:
  `uv tool install --python 3.12 --force "git+https://github.com/aws-samples/sample-carrier-software-factory@vX.Y.Z#subdirectory=carrier"`.
  The README, guide pages 03 and 08, `setup.md` and `carrier --help` carry it, and `carrier`'s
  refusals build it at run time from the address uv recorded (#668). `setup.md` and
  `docs/designs/carrier-by-uv.md` say the person fetches `carrier` with their own `gh` sign-in
  (`gh auth login`, then `gh auth setup-git`), not an ssh key (#719, #723).
- A factory installed from a copy with no `release_channel` line (the GitHub copy) is not told of
  new releases. Its answer says to install `carrier` again at the newer tag and run
  `carrier upgrade` (#692). The repository's own channel test is skipped there, with its reason
  (#716).
- `CONTRIBUTING.md` and the README say the work happens in the home repository and that pull
  requests on the GitHub copy are not merged (#700). The README says what the factory is, the
  order of the install, and what can reach the Kiro key on GitHub, before the install line (#669).
- The public tree names no internal tool, host, test machine address or operator machine: the EE
  docs (#696), the walk reports and the walker briefs (#698), three guide pictures (#702), the design
  documents (dated English statements, #699) and the guide pages, which name no tracker number
  (#701). `tests/test_no_internal_refs.py` reads the whole tree for those words (#697). The built
  UI of Issue Radar EE is marked `linguist-generated` (#703).

### carrier and install

- `carrier kiro-key <name>` copies the `KIRO_API_KEY` line of the own gateway's `.env` to the
  factory gateway; with a browser sign-in it changes nothing and says so (#675).
- `carrier install` prints each stage as it starts (`checking the release of <address>`,
  `fetching <tag> (<commit>) ...`, `checking the bundle folder's sums and its EE pin`), and
  `carrier skill` speaks to the person (#684).
- `carrier open` gives the address for this machine first and the `ssh -N -L` line last, also to
  an agent, and lands on Issue Radar EE (#683); `carrier open --help` says the same order (#733).
- On a `plain` home, an install from a shell that maps no root (an agent's sandbox on a host with
  no user services) makes and registers the home and stops before the gateway's start, naming
  `carrier install --home <home>` for the person's own terminal (#715, #728).
- `factory stop` and `factory restart` work on bash 4.2 (Amazon Linux 2) (#725).
- One word for one action (#575, #797): `carrier pause <name>` stops the work and keeps the
  gateway up, `--drain` after the crews finish their issues, `--force` cuts the running turns
  after it names them (`finishing:`, `running:`); `carrier resume <name>` lets the factory work
  again, also after a move's pause; `carrier check <name>` gives `install.sh check`, the setup
  check and the gateway's state in one answer, exit 1 when one says no; `carrier disconnect
  <name> <repository> [--gateway-only]` takes a repository off; `carrier list` adds a line
  `newer release: <tag>`; `carrier config <name> plan|apply|export` works with the config file.
  `pause`, `stop`, `restart`, `upgrade` and `move` wait by default and take `--force`, so
  `carrier upgrade <name>` needs no mode word: it waits for the running turns, and `--force`
  cuts them. carrier hands `install.sh factory upgrade` its own words for these,
  `--when-it-suits` and `--now`. Each
  old word (`config <name> gateway stop|drain|hard-stop|resume`, `config ... setup-check`,
  `config ... remove`, `config ... release`, `pause --now`, `off`, `state`, `apply`, `upgrade
  --when-it-suits|--now`, `move ... --plan|--now`) prints `carrier: '<old>' is now '<new>'; the
  old words work in this release only` and does the same. `carrier` with no argument prints the
  list and then the commands by group; the move's steps are `carrier move pause|resume|off|state|apply`.
  `carrier config <name> gateway` alone stays, with no such line.
- `carrier list`, `carrier open` with no terminal, `stop` and `restart` check that the gateway on
  a home's port is that home's, by the `gateway_id` its `/api/health` gives. When it is not,
  carrier says that the port answers a gateway of another home, and changes nothing (#758).
- When the factory home's `.env` holds a `KIRO_API_KEY` line, the install, `factory start`,
  `factory restart` and `factory upgrade` set `agent.kas_api_key_sign_in`, so a gateway whose Kiro
  Crew engine has already run signs in with the key too; when that write is refused, the upgrade
  warns and goes on. The setup check lists `agent_not_ready` while a chat would lack a sign-in,
  and its line names `carrier kiro-key <name>` (#785, #812).
- `tools/upgrade.py` refuses a release copy whose `SHA256SUMS` differ from another copy of the
  same release on this machine (carrier's bundle folder, a home's `data/package`), with the
  `ee/` lines, which the home's copy leaves out, not compared; the refusal names the files
  (#747, #799). A copy changed where no other copy of it is on the machine is not caught.
- `deploy.sh` hands the presigned URLs to curl on standard input, not its command line (#642).
- An Update compares the downloaded bundle with the release on the code host before the updater
  starts (#643).

### The install agent, readiness and go-live (skills)

- Every message is in the person's language, and the first plan follows the real order (#676).
  Buttons are named by the screen's own labels (#677), and the install's lines are passed on word
  for word, with no manual Works step (#685).
- The hand-over names the start button by the repository's commits (one read-only call), never on
  a guess (#729); for a new product it hands over without the accounts pass, which the start chat
  does (#730). The agent reads `setup.md` to the end (#728).
- The agent reads the bots' logins through `ee-gateway verify`, so the person copies none (#690).
- Readiness names its cost first, takes the repository's own answers first and asks one decision
  per question (#680). It says Finish waits on CI, never proposes a test area its own check fails,
  and counts what moved (#681). Remediate checks that the sign-in can push workflow files before it
  starts (#678), and gives no merge advice over a red check before it read its whole diff (#682).
- `configure.md`: "What merges alone" has a GitHub Free form for a private repository (#672), and
  the setup pull request carries the tier texts (#691).
- `go-live.md`: the first issue's path in time order, with no credit limit on the Kiro key (#674),
  and on GitHub the branch rule of the environment `factory` set after the setup pull request
  merges, with a CI-only Kiro key (#714). After the setup check reads `key_env_ok`, go-live also
  reads the repository's own secrets (`gh secret list`): a repository secret `KIRO_API_KEY` left
  beside the environment is a copy any branch's workflow file can read, so the person deletes it,
  and the crews stay paused until a list or the person says none is left. The README and page 02
  say the same (#732).
- `go-live.md` and `factory/mirror.py --help` carry three security notes: mirror privacy, token
  lifetime, what steps run (#646).
- Where a person's words are evidence or a decision (the readiness decisions comment, the answer
  to a crew's question), the agent posts them on the code host under the person's sign-in, as
  the person gave them in the chat, ending with "Posted by Carrier Factory for @<login>, from
  their words in the chat." It never posts a decision the person did not give, and a comment
  the agent posted without that line is no evidence. An answer to a crew that the person writes
  on the issue themselves needs no such line (#744).
- On an existing repository too, the accounts are made in the factory gateway's chat, by
  configure step 4a, not in the install chat. The install chat gives no link to a factory screen:
  it gives `carrier open <name>` and names the page and the button. When it cannot read the
  factory gateway's sign-in (HTTP 403), the person runs `carrier check <name>` and pastes its
  lines (#743).
- Remediate marks each of its requests ready once its last planned commit is pushed and green,
  and always before it asks for a merge; the docs request goes into the default branch on both
  code hosts; a format or lint failure in its own report files is fixed in a new commit that
  changes no finding (#745).
- Go-live step 10, the end-to-end issue: the agent files it only when the code still does
  something other than the line it quotes, reports each stage with its time as it happens, and
  passes a crew's question to the person and posts the person's answer; it never answers a crew
  itself (#749).
- The start chat lists the members with write access by login and waits for the person's
  confirmation before the binding, names each role's login after it, writes and pushes nothing
  while a question it asked is open, and pulls no container image itself. A command it hands the
  person holds literal paths and values only. Right after the setup merge, in a start and in
  Configure, the review smoke test runs without asking, after one line on its cost (about 24
  Kiro credits) (#802).
- In a start, the person files the issue "First version of <product>": the agent asks what the
  first version adds to the skeleton, gives its title, text and labels (`tier::4`, `factory`),
  waits for its number and runs no issue-creating command for it. When the check of what the
  machine needs passes, the agent writes the skeleton in the same turn and asks for no go (#807).
- The browser of a browser test is checked to start, headless on an empty page in the gateway
  user's login shell: in the start chat once the browser is downloaded, and in go-live before a
  crew with screenshots on (`evidence.screenshot_when`) is unpaused; when it does not start, the
  agent gives the commands for this machine's system, and on Amazon Linux 2, where no command
  makes it start, says so. A crew that cannot take a screenshot its change needs quotes the
  command and its error on the merge request, sets the needs-human label on the issue and waits
  with its merge request kept (#355).
- When the AI reviews of the setup or the upgrade merge request block on the factory's own
  package, the agent tells the person of each blocking round unasked, fixes a real finding in
  the merge request's own `.kcfactory/` with a test, never edits the release copy it ran
  `tools/upgrade.py` from, and after three rounds hands over the open findings with the override
  line it proposes (#747, #789).
- The upgrade's plan names the release it upgrades from as `carrier list` prints it, and no
  count of running turns (#788). A removal's last answer names every part of its report and says
  "none" for an empty one (#792).

### Issue Radar EE

- An Activity tab, from one append-only log the gateway keeps (#710).
- "Merges here" and "Triages here" alone decide what merges and triages on a repository (#708),
  and the page says what the gateway is set to do and cannot do (#711).
- Setup follows the repository selected in the rail and the code host; `carrier check` speaks to a
  person (#688). The setup check reads the GitHub environment that holds the Kiro key (#713).
- The Connect dialog picks the code host from the address, names the GitHub token's rights and
  checks the reach (#679). Start the factory says when to take the link, and the configure button
  shows its message before it sends (#686). The Apps count says what it counts (#687), and every
  GitHub App of one repository has the same owner and repository part in its name (#689).
- "Chat about this MR" opens a chat to check a merge request by hand (#660); the crew's chat is
  one click from the issue or merge request it works on (#662); a page shows "Closes #N" and
  "Closed by !N" from the code host's own links (#661); a click on an attachment opens it on the
  code host (#659).
- A reopened issue goes back to its crew, or is new work (#649). After Resume only crews that hold
  a working-phase item get a turn (#653), and a paused crew is woken for what changed (#654). A
  crew that got its answer says so on the issue, and its status comment follows the phase (#657).
- The release notice shows on every page and renders What changed as Markdown, whole (#651), and
  one button finishes the upgrade on every repository (#655).
- The built UI ships no heic-to, and `NOTICE` carries Kiro Crew's notice (#664).
- Issue Radar EE and Factory Costs have their own icons: in colour in the sidebar while the app
  is open and grey while another page is, and on the Library page in a light and a dark form
  (#736).
- A GitHub App name whose repository part is cut ends in four characters of its own, so two
  repositories of one owner whose names start alike no longer get the same names. A name that
  fits whole is not changed, and an App made before keeps its name (#753). **Create the N Apps on
  GitHub** (**Create the App on GitHub** for one) reads the repository's owner with the token
  stored at **Connect a repository**, and
  when GitHub's hourly limit is used up the screen says so and when it resets (#800).
- A person can hand a design over from its chat: they say that the design goes to the factory,
  the gateway writes its plan into the chat, and their yes in the next message hands it over.
  The button on the issue's page stays (#769). "Design ready" shows each step's text as Markdown,
  as its issue will (#768).
- On GitHub a merged issue names the pull request that closed it also when that pull request
  went into another branch than the default one, and a closed issue's address opens it in the
  closed list (#751). Need you counts a crew's question also when the cached open list lacks its
  issue (#752). A list read with no `poll=1` whose copy is older than 600 seconds is read again
  from the code host first (#803).
- A crew log whose lock could not be taken is never read as an empty log: the reconcile pass
  leaves that crew's items as they are and names the crew (#772).
- The Overview says that a drain paused the factory and who asked for it (#790). Its buttons
  read **Pause**, **Drain**, **Force pause** and **Resume**, each naming its `carrier` word;
  Disconnect says to choose Pause first, and Wake
  now says "Factory paused" (#575, #797).

### AI review and merger

- The AI review runs only a `kiro-cli` 3.10.2 whose release archive matched the sha256 pinned in
  `review/kiro-cli.sh` (#667).
- It reads every attached picture up to `evidence.max_pictures` (default 40) and never blocks on a
  picture it did not read (#656).
- Later rounds check what changed and the earlier findings; a first round may run several passes
  (`FIRST_ROUND_PASSES`, 1) (#721).
- On GitHub the keyed review jobs run on `pull_request_target` from the default branch's copy of
  the workflow, and the merger reads their checks from that run (#712). This needs the workflow
  file of this release on the default branch (below).
- The merger: four hardenings from the security review (#641); an edited comment is not read at
  all, and on GitLab the project's own CI file must be gated (#650); a merge request holds fewer CI
  machines (#720); a GitHub matrix job counts as one check (#709). A merge request that adds or
  changes a guide-walk row the owner accepted (`stumbled (accepted by the owner, <date>)` or
  `helped (...)` in a report under `docs/runs/guide-walks/`) merges only with a person's approval
  at its head, on any tier (#808).

### CI templates

- `python3 -I -m pip` everywhere, and `replay-agent.sh` downloads to `mktemp` (#640).
- GitHub: one virtual environment per job, and the keyed jobs install the default branch's
  packages (#666). GitLab: the factory jobs with the Kiro key install the default branch's
  packages (#707).
- `github-workflow-factory.yml`: only its comment on where the key lives changes, for a private
  repository of GitHub Free (#755). `design-prompt.md` lets the design chat hand a design over
  after the gateway's plan and the person's yes (#769).

### Factory Costs

- An owner check on `PUT /settings` and `POST /refresh` (#645).
- A work-naming record decides the turn's stage (#648), and every number follows the chosen
  window: Today, Yesterday, 7 days, 30 days (#647, #658).

### The guide

- Page 02 has boxes for CI, the workflow right, the GitHub key decision and per-forge accounts
  (#670). Pages 01 and 03 speak GitHub on GitHub (#671), page 01 defines the readiness levels,
  tiers, install modes and approval modes (#673), pages 05 to 10 say their pictures are from
  GitLab (#701), and page 11 starts with what the first GitHub run hit (#693).
- Page 04, installing on an existing repository, is new: from the install line to a first issue
  merged by the factory on a GitHub repository, written from a real run, with its walk report
  (`docs/runs/guide-walks/04-existing-repository.md`) and two GitHub pictures (#694). The walk
  and what it did not cover are under "What this release does not do".
- `tools/guide_check.py walk` passes a row marked `stumbled (accepted by the owner, <date>)` as it
  does a helped row, and the guide design defines the verdicts stumbled and helped (#735, #760).
  `docs/areas/ai-review.md` names `carrier/src/carrier/move.py` without a line number, since the docs
  check refuses a line number into a file the merge request changes (#731).
- Page 02: Amazon Linux 2's glibc is too old for a new product's browser test, so a new product
  starts on Amazon Linux 2023 or macOS; check `git config --global user.email` and set the name
  and e-mail when it prints nothing; `export PATH="$HOME/.local/bin:$PATH"` where uv's installer
  wrote no env file; a new project's GitHub token gets Contents: Read and write from the start
  (#738).
- Page 03 gives the commands after a refused install's "done", the token's Contents right, the
  **Check access** count, "Name is already taken", `GLIBC_2.27/2.28 not found`, the yes and the
  merge button on GitHub, and a second plan when a plan is too long for a chat (#738). It also
  says what the start chat really does in six places (#801), and in Step 12 that the agent asks
  what the first version adds before it gives the issue (#807).
- Page 04: a taken App name in page 03's words (#784), **Check access** after your answers
  (#798), the comment the agent posts for you (#744), the accounts in the configure chat (#743)
  and the requests marked ready before a merge is asked (#745). These are prose changes made after
  the page's walk on v0.0.6; its Do-hash is the same, and the walk on v0.0.8 below read them.
- Pages 06, 08, 09 and 10 use `carrier`'s new words (#575, #797). Their walk reports are new
  walks of a test build of #575's branch (commit `bfa21f86081c`) on GitLab, not of a release,
  each with the stumbles the owner accepted; page 08's report is now its v0.0.8 walk (below).
  After those walks: page 06
  names `carrier list` and the login menu (#786) and a test issue with no tier after a move
  (#785); page 08 asks for the upgrade command's last line (#787), names the release it upgrades
  from (#788) and says what to do when a review blocks the package (#789); pages 07 and 08 say a
  merged issue leaves the list of open issues (#787); page 09 shows the lines as the commands
  print them (#791); page 10's comparisons for an added gateway can be made (#793).
- Pages 02 and 03 say what GitHub documents for a private repository of a free account and what
  one run saw (#755).

### What reaches the factory, and how

With the gateway's upgrade alone: Issue Radar EE, Factory Costs, `install.sh`, the factory
gateway's skills and `tools/upgrade.py` (#747, #799).

`carrier` itself (`kiro-key`, the install's stage lines, `open`, the new words of #575, the port
check of #758) and the skills it puts in the person's own Kiro Crew come with the install line
of step 2 of "After the upgrade". The Update button and the zip replace `~/.local/bin/carrier`
only when it is the one `install.sh` wrote. A `carrier` from uv's install line, which every
factory installed from GitHub has, stays at its old release (`install.sh`, `fy_carrier`): after
an upgrade by the button or from the zip, the person runs that install line at this release's
tag before using the new words.

With the repository part ("finish the upgrade on <repository>"), in the one merge request a
person approves: `.kcfactory/review/**` (#656, #667, #721), `.kcfactory/factory-merger.py`,
`fcore.py` and `forges.py` (#641, #650, #656, #709, #712, #720, #721, #808), and
`.kcfactory/schema.md` (`evidence.max_pictures`). Until it is merged, none of those changes runs
on that repository.

Not at all, only by hand with the person's yes: the templates `ci.gitlab.yml` (#640, #707),
`github-workflow-factory.yml` (#640, #666, #712, #755), `agents-factory-section.md` (#672, #721)
and `design-prompt.md` (#769). Until the GitHub workflow file is carried over, the reviews run on
`pull_request` as before. Until `.kcfactory/design-prompt.md` is carried over, the design chat of
that repository keeps its old words, which send the person to the button on the issue's page.

### What this release does not do

- Page 04 was walked several times on private GitHub repositories, from test tags of the GitHub
  copy. An earlier walk, on v0.0.6, had two rows the owner accepted: the agent opened both pull
  requests as
  drafts and GitHub refused the merge, and a test tool failed on a `/` in an issue title. The
  page changed after that walk (#743, #744, #745, #784, #798). The latest walk, on the test tag
  v0.0.8, whose page 04 is the page of this release, reached the page's end ("What you have
  now") with one row stumbled: in Step 4 the agent asked two questions the page does not
  announce, whether the notes in `plans/` are the person's decisions and whether it may install
  Xvfb (a virtual screen for browser tests) on the machine. The owner accepted that row on
  2026-12-15, and the walk's report is `docs/runs/guide-walks/04-existing-repository.md` (#759).
  In that walk
  the agent marked its pull requests ready before it asked for a merge, so the bullet of Step 4's
  "If it went wrong" on a **Draft** pull request was not needed, and no App name was already
  taken.
- Page 03 (a new project) was walked on GitHub from the test tag v0.0.8, whose page 03 is the page
  of this release but for one Step 12 sentence #807 added after the walk, and reached the page's
  end ("What you have now") with seven rows stumbled: Steps 1, 5, 8, 10, 11, 12 and 13. Three of
  them concern the page: the agent asked questions the page does not announce (the installer's
  release tag in Step 1, a go before the skeleton in Step 8, what the first version should also do
  in Step 11), and in Step 11 it offered to file the first issue under the person's sign-in and
  then, in Step 12, filed it itself, which the page says the start chat does not do. The others
  concern the walk's own test tools and test machine, or commands the person walking the page ran
  at the same time. After the walk, #807 (above) made the agent ask what the first version adds,
  with that Step 12 sentence announcing the question, made it ask for no go before the skeleton,
  and gave the first issue to the person to file, and #355 (above) added the browser start check;
  those changes were not walked and have text tests only. The owner
  accepted those rows on 2026-12-15, and the walk's report is
  `docs/runs/guide-walks/03-new-project.md` (#739).
- Page 08 (the upgrade) was walked on a private repository of GitHub Free, from the test tag
  v0.0.1 to the test tag v0.0.8, whose page 08 is the page of this release, and reached the page's
  end ("What you have now"). The upgrade worked: the factory gateway runs v0.0.8, the upgrade pull
  request merged, and the first issue after it, a tier 2 issue, was merged by the same merger
  account as before once the person approved its pull request. Seven rows are stumbled, Steps 2 to
  7 and "What you have now". The owner accepted them on 2026-12-15, and the walk's report is
  `docs/runs/guide-walks/08-upgrade.md` (#741). #812 (above), the key's sign-in on
  `factory upgrade`, came after the walk and has
  install tests only. Some stumbles came from the test setup, not the upgrade: the installer's
  repository was still private, and the walk upgraded from a test tag older than this release's
  workflow and rights (hence questions on pausing the crew and two rights to give by hand). What a
  person who upgrades may meet:
  - The own gateway's agent asked for the yes in the same message that asked for "What changed"
    of this note, before it had shown it.
  - After `carrier upgrade`, the agent gave the phrase "finish the upgrade on <repository>"
    without the repository's name; the command's own output names it.
  - On GitHub, marking the upgrade pull request ready starts the AI reviews again; one blocked,
    and the agent learned of it only when the person told it, then fixed both findings. They are
    in this release's review code: with more than eight findings a blocking one can drop out of
    what later rounds read, and a GitHub matrix job that passed on a re-run still counts as
    failed. The agent fixes them in the repository's own `.kcfactory/` copy, so a later upgrade
    may stop on those lines (Step 5, the first bullet of "If it went wrong").
  - The merger may post that it takes the upgrade pull request on. It merges it only after a
    person's approval; with one person on GitHub Free it refuses, and the person merges.
  - "What you have now" says a person approved the upgrade pull request, but on a private
    repository of GitHub Free with one person, the person merges it without an approval, as
    Step 6 says.
- Pages 01 and 02, and page 03 but for two pictures, still show pictures from GitLab runs, and
  the walk report of page 02 is from an older run; the rest comes in a later release (#740).
- Some commits the install agent makes in a person's repository after the first one may carry the
  machine's fallback author address, `<user>@<host>`, which names the machine, when git has no
  global name and e-mail. Set `git config --global user.name` and `user.email` first (#748).
- On a private repository of a free GitHub account, GitHub's docs give no environment secrets and
  no deployment branches. In one run on such an account the environment `factory` was there, held
  the key, and its default-branch rule refused a branch's own workflow. The factory makes the
  environment where GitHub lets it, but still treats the key as one that any branch's workflow
  can read: the person accepts that risk in writing, also when the setup check reads
  `key_env_ok` (#755). Either way, tell the
  person to use a Kiro key made only for this repository's checks (README, "Known limits"), and
  when the key is both in the environment and a repository secret, to delete the repository copy
  (#732).
- The second test run of this release on GitHub (#704) found more points in `carrier`, the
  install agent, Issue Radar EE on GitHub, the guide and the test kit, filed as #738 to #759.
  #738, #743, #744, #745, #747, #749, #751, #752, #753, #755 and #758 are fixed in this release
  (above). #739 to #742, #746, #748, #750, #754, #756, #757 and #759 are open and not in it.
- #726, the live check of the `pull_request_target` template on a real GitHub repository:
  not complete, and #726 stays open; this release carries the template anyway, by the owner's
  decision of 2026-12-13. Seen on two private GitHub repositories of a free account, with the
  environment `factory` limited to the default branch: on both, a crew's pull request reviewed in
  the `pull_request_target` run and merged by the merger; on one of them (the other was not tried), a branch's own
  `pull_request` workflow naming `factory` refused at the environment with no key. Not run: the first upgrade from a workflow before #712. The results,
  each with its run, are on #726.
- #724: on GitLab the review jobs never run a merge request's own copy of their keyed steps; the
  GitHub reading of two runs has no GitLab counterpart yet.
- macOS and Windows were not walked in this release.

Taken over from the note of v0.5.0, still true:

- The way back after a failed step was not walked on a gateway: the install tests hold it.
- The own gateway's agent cannot upgrade, check or copy settings to a factory gateway by itself.
  Those commands sign in to the factory gateway with a dashboard token, and a safety rule of
  Kiro Crew stops an agent from making one. Expect the agent to hand the person the command for
  their own terminal.
- In Normal mode the own gateway's chat asks for an approval card per command, and a card not
  answered in 10 minutes is declined. Choose Trust for that chat first.
- `carrier add` takes no port: it picks the first free one from 5600.

## After the upgrade

Before the upgrade:

1. Upgrade every added gateway (one made by `carrier add`) first and the first gateway last
   (`upgrade.md`, step 1).

The upgrade itself, one of three ways, as for v0.5.0:

2. With `carrier`: the person runs the install line at this release's tag in their own
   terminal, ending with `&& carrier skill`, then `carrier upgrade <name>`, which waits for the
   running turns, or `carrier upgrade <name> --force`, which cuts them (`<name>`: the factory
   gateway's name as `carrier list` prints it). The old `--when-it-suits` and `--now` of
   `carrier upgrade` still work in this release, with a line naming the new word (#575).
   A factory installed from the GitHub copy has no update channel: this is its way.
3. Or the Update button on the factory gateway's dashboard (a factory with an update channel).
4. Or by hand from the release's zip, in the unpacked EE folder:
   `bash install.sh factory upgrade --home <home> --package <bundle folder> --when-it-suits`
   (`<home>`: the factory home's folder; `--when-it-suits` and `--now` are `install.sh`'s own
   words and stay; only `carrier`'s old words go).

After way 3 or 4, when `~/.local/bin/carrier` came from uv's install line, that `carrier` and the
skills it puts in the person's own Kiro Crew are still those of the old release: before step 5,
the person runs the install line of step 2 at this release's tag, ending with `&& carrier skill`,
with no `carrier upgrade` after it. A `carrier` that `install.sh` wrote is replaced by the
upgrade itself. To tell the two apart: `ls -l ~/.local/bin/carrier` shows uv's as a link into
uv's tool folder (`.../carrier-cli/bin/carrier`); when `command -v carrier` names another path,
that `carrier` is the one that runs, so look at it instead. An upgrade from the zip also prints
"carrier: <path> is carrier-cli, installed by uv; left as it is (this release kept in
<folder>)" for uv's, and "carrier: <path> (this release kept in <folder>)" for one it replaced.

When it fails, it ends with the step, the reason and "the previous release (<commit>) runs
again". Tell the person those lines; the home works as before and the next upgrade starts from
there.

After the upgrade:

5. Run `carrier check <name>`. When it reports `shims_not_first_in_login_shell`, add the one
   line it prints to the shell's start file.
6. Open a new chat in the own Kiro Crew, so it lists the skills `carrier skill` put in place.
7. The repository part: with two or more repositories, the button **Finish the upgrade on all
   repositories** (#655), else "finish the upgrade on <repository>" in the chat of a factory
   gateway that serves it. `tools/upgrade.py` brings the review, the merger and the schema in one
   merge request, which a person approves.
8. The run of `tools/upgrade.py` names the templates that changed in the package since the
   install: `ci.gitlab.yml`, `github-workflow-factory.yml`,
   `agents-factory-section.md` and `design-prompt.md`. Show the person what changed in each and
   carry it over only with their yes. On GitHub, say that the workflow file moves the keyed reviews to
   `pull_request_target` (#712), and that after it merges the environment `factory` gets one
   branch rule, the default branch (`go-live.md` step 3, #714); the setup check then reads
   `key_env_ok`. On a private repository of GitHub Free, and only there, the person's written
   acceptance of the key risk is needed whichever the check reads: `key_env_ok` where GitHub let
   the environment be made, `key_repository_secret` where it refused it (#713, #755).
9. Tell the person, where it applies:
   - a factory gateway no longer shows Kiro Crew's "Update available" (#652);
   - the AI review downloads a pinned `kiro-cli` and stops on a checksum mismatch (#667);
   - Factory Costs' switch is Today, Yesterday, 7 days and 30 days; the rolling 24 hours is gone
     (#647);
   - on GitHub, once the key is in the environment `factory`, a repository secret
     `KIRO_API_KEY` left beside it is still readable by any branch's workflow file: read
     `gh secret list --repo <owner>/<repo>` and have the person delete that copy (`go-live.md`,
     #732);
   - the `carrier` of this release has one word per action: `pause`, `pause --drain`,
     `pause --force`, `resume`, `check`, `disconnect`; a `carrier` from uv's install line has
     them only once the install line of step 2 ran at this release's tag. The old words still
     work in this release and each prints its new word, and the next release refuses them
     (#575);
   - the agent now posts the person's answers and decisions on the code host under their
     sign-in, with the line "Posted by Carrier Factory for @<login>, from their words in the
     chat." (#744).
10. Nothing to do for: the core (it stays 0.14.0).

From beta-0.1 there is no factory gateway to upgrade: follow `skills/kirocrew-factory/go-live.md`,
"If a factory is already installed (older installer)".

## Differs by code host

- On GitLab only, not yet on GitHub: #541 (`apps/issue-radar-ee/src/kirocrew_ee/issue_radar/backend/ee_uploads.py`).
- On GitHub only, not yet on GitLab: #724 (`factory/forges.py`).
