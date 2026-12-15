# Before you start

<!-- reading page -->

**Work in:** a terminal of the machine the factory will run on, your own gateway's dashboard, the code host's web pages and Kiro's web page; this page is read, and each box is checked there · **Before you start:** Kiro Crew runs on your machine

This page lists what an install needs before it begins: the machine, Kiro Crew, your rights on the
code host, and the accounts the factory will act under, with the time to set aside. An install that
stops halfway for a missing program or right costs more than this list does. There are two installs:
[a new project](../03-new-project/), and [an existing repository](../04-existing-repository/).

You're done when every box below is checked, or says that it does not apply to you. The section
"The accounts the factory will use" has no boxes, and "The time to set aside" has one: read them, so
that nothing of the install surprises you.

This guide assumes Kiro Crew already runs on your machine, as the desktop app or from its one-line
installer. Without it, install it first: `curl -fsSL https://download.crew.kiro.dev/cli.sh | sh`
on macOS or Linux.

**Which machine.** The boxes of "The machine" and "Kiro Crew" are checked in a terminal or the
dashboard of the machine the factory gateway will run on: your laptop, or a server. With a server,
your own gateway runs on the server too, because its agent installs the factory there: install
Kiro Crew on the server with the one-line command above. The tunnel box is run from your laptop.
The boxes done in a browser (the code host's pages, Kiro's web page) work from any machine with
one.

The words this page uses, in short ([What the factory is](../01-what-it-is/) shows the factory at
work):

- *Kiro* is the AI service the agents think with; you sign in to it with your Kiro account.
  `kiro-cli` is Kiro's command-line program, and each agent runs it. *Kiro Crew* is the program on
  your machine that runs agents and shows them in its *dashboard*, its pages in your browser or its
  desktop app. One running Kiro Crew is a *gateway*.
- The *code host* is GitLab or GitHub, where the repository lives.
- The *installer* is the repository a factory is installed from, at a *release* (a tag such as
  `v0.2.6`); `carrier` is its one command. A release *pins* the Kiro Crew version the factory
  gateway gets: it names that one version exactly. *The agent* on this page is
  your own gateway's agent, in the chat you install from (*the install chat*), unless a sentence
  names another. An *approval card* is the box in a chat where you allow or reject one command of
  the agent.
- A *factory* is agents that take the issues of one repository, open merge requests for them and
  merge the ones that passed.
- It runs in a *factory gateway*: a gateway of its own on your machine, with its own dashboard. Your
  *own gateway* is the Kiro Crew you use every day; its agent installs the factory gateway.
- *Issue Radar EE* is the factory's part of the factory gateway's dashboard (the *app*). Its pages
  include the *Overview* (the factory's first page) and the *Setup page*, whose seven numbered steps
  check the gateway, the code host and every account. *Automation* is Issue Radar EE's own account
  on the code host, for its reads and comments.
- A *crew* is an agent that works on issues and opens merge requests, in a folder of its own on the
  machine. One piece of a crew's work is a *crew turn*. The *triager* is a crew too, which acts under the triager's account below: it reads each
  new issue and gives it a *tier*, a label such as `tier::1` that says how much a person has to
  approve. The *merger* is the part of the factory gateway that merges a merge request when its
  checks passed and, where the rules say so, a person approved it.
- The code host's *checks* (its *pipeline*, or CI) run on every merge request. The *AI review* is
  the two AI reviews among them: two AI models from different makers each read the merge request.
  A *blocking finding* of either stops the merge.
- *The factory's rules* are the file `factory.yml` at the root of the repository and the files of
  the checks, which the install adds in one merge request that a person in `humans` approves, or
  merges alone when they are the only one. *The skeleton* is the first
  code of a new product, in a merge request of its own.
- The *setup check* is the factory gateway's Setup page: it shows each account and key and whether
  it works.
- *You, the operator*, are the person who installs and runs the factory.
- A *token* is a key the code host gives out instead of a password. A *project access token* (or a
  *group access token*) belongs to one project (or group) and acts as an account of its own; a
  *personal access token* acts as you. Its *scopes* say what it may do (`api`: read and write;
  `read_api`: only read; `write_repository`: push branches). A *masked CI/CD variable* is a value the
  code host's checks can read but never show in their logs.
- GitLab's roles, from fewer rights to more: *Reporter*, *Developer*, *Maintainer*, *Owner*. GitLab
  comes as *Community Edition* or Free, without *approval rules* (rules that make a merge wait for a
  person's approval), and as *Premium* or *Ultimate*, with them. A *GitHub App* is GitHub's kind of
  account for a program.
- A *new project* is the install of [Install, a new project](../03-new-project/): a factory for a
  new product, in an empty repository. Its *first phrase* is the sentence you say in its step 1.

What the setup check looks like, so you know it when you meet it. Right after the install, before
any repository is connected, most lines are not green yet:

![The Setup page of a fresh factory gateway: no repository bound, the triager and the merger off](setup-fresh-gateway.png)
<!-- picture: A factory-setup, gitlab, trial 20261122-1, bundle 2783a3fcd00d -->

*You are looking at the Setup page of a factory gateway minutes after its install: step 1 says no
repository is bound yet, so nothing is triaged or merged. "glab found · gh missing": this
machine has the program for GitLab, which is all the factory gateway of a GitLab factory needs;
the install itself still fetches `carrier` from GitHub (the box "git reaches the installer's
repository"). "Single-login mode is
degraded" is the page's first notice; step 3 of [Install, a new project](../03-new-project/) says
what to do with it. "No admin rights needed" means no administrator of the whole code host; you
still need the rights of the section "The code host and your rights on it".*

At the end of an install it is ready: the repository's triager and merger run ("Triages here"
and "Merges here" on in its Merging and triage block), and steps 2 and 3 have green marks. The
pictures show an earlier release, when these were switches of the whole gateway. On GitLab Community Edition step 1 keeps one yellow mark:

![The Setup page after the install: Triager runs here and Merger runs here ticked, steps 2 and 3 green](setup-steps-green.png)
<!-- picture: 1 setup-green, gitlab, trial 20261122-1, bundle 2783a3fcd00d -->

*You are looking at the same page when the install is done. The yellow line of step 1 stays on
GitLab Community Edition: that code host has no approval rules.*

Its last step checks every account the factory acts under:

![The Setup page's step 7 after Verify the repository: Every role checks out, with each role's account and token expiry](setup-check-every-role.png)
<!-- picture: 2 setup-verified, gitlab, trial shots-1122, bundle e2d5fa0b9d4c -->

*You are looking at step 7 of the Setup page after **Verify the repository**: one line per role,
with the account it acts as and when its token runs out. No key is shown. Above it are this test
run's two crews: Alpha, and Triage, the crew that does the triager's work. The text under each
crew is the same for every crew, and its "Suggested account" is only a suggestion: this test run
named its crews' accounts `ci-crew-alpha` and `ci-triager`. In that run the crew Triage had a crew
account of its own (`ci-triager`) next to the triager's account (`ee-seed-triager`). The pictures
on this page come from two test runs, so other pictures name other accounts (`ee-triager`).*

A factory is either running or paused. You pause it with **Pause** on the Overview page (or in the
Setup page's block "This gateway"), and let it work again with **Resume**. Paused, nothing new
starts, and a crew turn already running finishes its work. **Force pause** ends the running crew
turns at once; what they wrote in their folders stays. **Drain** is the slow way to pause: the
factory takes no new issue, its crews finish the issues they already took, and then it pauses by
itself. While it
drains, a line on the Overview says how many issues are left, and **Resume** ends the drain.

![The Overview with the factory stopped: a yellow line says who stopped it and when, and the button Resume](overview-factory-stopped.png)
<!-- picture: 2 overview-stopped, gitlab, trial shots-1122, bundle e2d5fa0b9d4c -->

*You are looking at the Overview of a stopped factory: the yellow line says who stopped it and when.*

![The Overview with the factory running: no pause line, the buttons Pause and Force pause at the top right](overview-factory-running.png)
<!-- picture: 2 overview-running, gitlab, trial shots-1122, bundle e2d5fa0b9d4c -->

*You are looking at the same Overview after **Resume**: the line is gone, and **Pause** is back.*

```mermaid
flowchart LR
  subgraph B2["Before"]
    M1["Your machine: something missing, you do not know what"]
    H1["Code host: your account, rights not checked"]
  end
  subgraph A2["After"]
    M2["Your machine: the programs, Kiro signed in, uv, git reaching the installer on GitHub"]
    H2["Code host: your rights checked, a runner, a Kiro API key ready"]
  end
  M1 -->|"the boxes on this page"| M2
  H1 -->|"the boxes on this page"| H2
```

## The machine

The factory gateway runs on the machine where you install it, next to your own gateway, and keeps
running there. A laptop works; for a factory that should run while the laptop sleeps, use a server.
The commands below were tried on macOS 15 and on Amazon Linux 2023. On another Linux, install the
same programs with its own package manager.

- [ ] **macOS or Linux.** Run `sw_vers` on macOS or `cat /etc/os-release` on Linux. You should see
  macOS (tested: macOS 15 on Apple silicon) or a Linux (tested: Amazon Linux 2023). On Amazon
  Linux 2 the factory runs on `kiro-cli` only: Kiro Crew's built-in engine needs a newer system
  library there (glibc 2.28), so `kiro-cli` must be signed in on that machine, or be handed a Kiro
  API key (the box "Kiro is signed in on this machine"). The same library is too old there for
  the browser that a new product's browser test downloads ([Install, a new
  project](../03-new-project/), Step 8): this guide starts a new product on Amazon Linux 2023
  or macOS.
- [ ] **`git` 2.31 or newer, `curl` and `unzip`.** Run `git --version`, `curl --version` and
  `unzip -v`. Each prints a version; the one of `git` is 2.31 or higher. macOS has all three.
  Amazon Linux 2023 has `curl`; for the other two: `sudo dnf install -y git unzip`. Then run
  `git config --global user.email`: it prints the e-mail your commits carry. When it prints
  nothing, set yours with `git config --global user.name "<your name>"` and `git config --global
  user.email <your e-mail>`; without them, a commit the agent makes as you on this machine
  may carry the machine's own address.
- [ ] **The code host's program.** Run `glab --version` for GitLab or `gh --version` for GitHub. You
  should see a version line. On macOS, with Homebrew (macOS's package manager, from https://brew.sh):
  `brew install glab` or `brew install gh`. On Amazon Linux 2023: for `gh`, `sudo dnf install -y
  'dnf-command(config-manager)'`, then `sudo dnf config-manager --add-repo
  https://cli.github.com/packages/rpm/gh-cli.repo`, then `sudo dnf install -y gh`; for `glab`, open
  https://gitlab.com/gitlab-org/cli/-/releases, take the latest release's file whose name ends in
  `_linux_amd64.rpm` (`_linux_arm64.rpm` when `uname -m` prints `aarch64`), download it to the
  server with `curl -fsSLO <the file's link>` and run `sudo dnf install -y ./<that file>`. On
  another Linux, follow https://cli.github.com or https://gitlab.com/gitlab-org/cli. Then sign the
  program in to your own account. On GitLab: `glab auth login`; it asks for the host (type your
  GitLab's address when it is not gitlab.com) and how to sign in; on a server without a browser,
  choose to paste a token, a personal access token of yours with scope `api`. On GitHub:
  `gh auth login -s workflow`, or for a sign-in you already have, `gh auth refresh -h github.com -s
  workflow`. The `workflow` right lets the agent push the factory's workflow files; without it the
  push fails late, after the agent's work is done. `glab auth status` or `gh auth status` should
  show your account, and on GitHub `workflow` among its token scopes; the install uses this login
  of yours.
- [ ] **`uv`.** Run `uv --version`. You should see a version line. The install gets `carrier`,
  the installer's one command, with it ([Install, a new project](../03-new-project/), "Step 1: Ask for a factory gateway").
  Without it: `curl -LsSf https://astral.sh/uv/install.sh | sh` (no `sudo` needed; it puts `uv`
  into `~/.local/bin`). Open a new terminal (or run `export PATH="$HOME/.local/bin:$PATH"`), then
  run `uv --version` again. `carrier` runs on Python 3.12: the one line names it (`--python 3.12`).
- [ ] **A `python3`, 3.9 or newer.** Run `python3 --version`. You should see `Python 3.9` or higher.
  The install uses it to check what it installs. Amazon Linux 2023 has one. On macOS without it, the
  command offers to install Apple's command line tools: say yes, then run it again. On a Linux
  without one, or with an older one (Amazon Linux 2 has Python 3.7), run `uv python install
  --default 3.12` (the box "`uv`" above; uv may say `--default` is experimental). It puts a
  `python3` into `~/.local/bin`. Open a new terminal (or run `export PATH="$HOME/.local/bin:$PATH"`),
  then run `python3 --version` again: you should see `Python 3.12`.
- [ ] **Node.js 22.12 or newer.** Run `node --version`. You should see `v22.12` or higher. The
  install of the factory gateway sets up its agent with it. Without it: `brew install node` on
  macOS, `sudo dnf install -y nodejs22` on Amazon Linux 2023.
- [ ] **HTTPS to Kiro Crew's downloads.** The factory gateway's own copy of Kiro Crew is downloaded
  from `download.crew.kiro.dev`. Run `curl -fsSI https://download.crew.kiro.dev/cli.sh`. You should
  see a first line with `200`. If this machine cannot reach it, fetch Kiro Crew's installer on a
  machine that can (`curl -fsSLo cli.sh https://download.crew.kiro.dev/cli.sh`) and copy `cli.sh` to
  this machine: with it this box is checked too. The agent does not ask for it by itself, so tell it
  the path of `cli.sh` in the install chat. That the agents reach Kiro itself is checked by the box
  "Kiro is signed in on this machine".
- [ ] **On a server: a tunnel to its dashboard.** On your own laptop this box does not apply. The
  factory gateway's dashboard listens on `127.0.0.1` only, on the first free port from 5490, which
  the install prints. On a server you reach it through port forwarding, never through an open port.
  From your laptop, run `ssh -L 5490:127.0.0.1:5490 <server>`, where `<server>` is what you give
  `ssh` to log in to that server (its name or address, with `user@` if you need one). You should see
  a shell on the server: that is all this box asks before the install. During the install, once it
  has printed its port, open a new tunnel with that port in place of 5490 if it differs, keep its
  terminal open, and open `http://127.0.0.1:<port>` in your laptop's browser. If 5490 is taken on
  your laptop, put another free port in front: `ssh -L 5491:127.0.0.1:<port> <server>`, and open
  `http://127.0.0.1:5491`. Reach your own gateway's dashboard on the server the same way, with its
  port in place of 5490: 5476, or the port you set in `KIROCREW_PORT`.

## Kiro Crew

Your own gateway is the one whose agent installs the factory. The factory gateway brings its own
Kiro Crew, at the version the release pins, so your own gateway keeps its version: nothing
asks you to change it.

- [ ] **Your own gateway runs.** Open its dashboard as you do every day (the desktop app, or its
  address in your browser; with a server, the Kiro Crew on the server, through a tunnel as in the
  box "On a server"). You should see its chat.
- [ ] **The chat you install from is in Trust.** Open a new chat in your own gateway, before you say
  anything to its agent. The approval-mode button ([the modes](../01-what-it-is/README.md#the-words-of-the-next-pages))
  under the message box shows the chat's mode,
  `Normal`; click it and choose **Trust**. You should see `Trust` on the button. In `Normal`, each
  command of the agent waits until you answer an approval card, and an install runs many. Do the
  whole install in this one chat. The agent asks for Trust only when the chat is not in Trust
  yet, and it never changes the mode itself. The factory gateway's chats are different: they run
  with no approval cards, for good, because no person sits at the factory gateway after the setup
  and a card would stop a crew until someone answers it. For you this means the crews act without
  asking you first; what Kiro Crew's security rules deny is still denied, and the code host's
  checks and your approval of a merge stay as they are.
- [ ] **Kiro is signed in on this machine.** Run `kiro-cli whoami`. You should see your account,
  not `Not logged in`. Without `kiro-cli`: `curl -fsSL https://cli.kiro.dev/install | bash`. Then
  sign in: `kiro-cli login` opens a browser. On a server without a browser, sign in with a code
  instead (the *device flow*): `kiro-cli login --use-device-flow --license pro` if your company gave
  you Kiro and you sign in through your company's page, or `kiro-cli login --use-device-flow
  --license free` if you signed up yourself with an AWS Builder ID (a free account of AWS's own). It
  prints a code and an address, which you open on any machine with a browser. The crews are Kiro
  sessions; without a sign-in the factory gateway's Setup page shows the problem `agent_not_ready`. A free
  plan signs in too, but it has no API key for the checks (the box "A Kiro API key for the checks").
  On Linux, Kiro Crew may run its own built-in engine instead of `kiro-cli` (its installer says
  so: "the bundle route is on"); then `kiro-cli whoami` is no proof. When its installer says "The
  bundle route is off. Turn it on [...]", you need not turn it on for the factory: with it off,
  Kiro Crew runs `kiro-cli`, and `kiro-cli whoami` is the proof. Check the gateway itself: in the
  chat of the box above, once it shows `Trust`, say anything. You should see an answer, not `❌
  Sign in to Kiro to send a prompt.`. On a server without a browser, the device flow above is the
  sign-in, and a Kiro API key works instead of that login (made as the box "A Kiro API key for the
  checks" says; on GitHub make a second one for this, because the box "On GitHub: you decided
  about the risk to the key" asks for a key made only for the checks): install `kiro-cli` as above (the gateway hands the
  key to it; without `kiro-cli` the chat still asks to sign in), put the line
  `KIRO_API_KEY=<your key>` into `~/.kiro/crew/.env`, `chmod 600 ~/.kiro/crew/.env`, and run
  `kirocrew restart`. On that route `kiro-cli whoami` is no proof: the check is the chat's
  answer, as above. The factory
  gateway needs the same line in the `.env` of its home ([Install, a new
  project](../03-new-project/), "Step 2: Open the start chat").
- [ ] **git reaches the installer's repository.** `carrier` is fetched from the installer's
  repository on GitHub over HTTPS, at the release tag whoever gave you the factory (in the closed
  beta, the project's owner) names. Until that repository is public, git must reach it as a GitHub
  account that can see it: sign in with `gh auth login`, then run `gh auth setup-git` so that git
  uses that sign-in. This holds on a GitLab machine too: get `gh` as the box "The code host's
  program" says for GitHub, and sign it in to a GitHub account that can see the repository. Run
  `git ls-remote
  https://github.com/aws-samples/sample-carrier-software-factory`. You should see the release tags,
  not `Repository not found` or a question for your user name. Without that, the release's zip is
  the way by hand: the owner gives you the zip and its sha256 (64 characters, sent another way than
  the zip); check it: `sha256sum <zip>` on Linux, `shasum -a 256 <zip>` on macOS (`sha256sum` there
  too where installed).
  Unpack it, and name its folder in [Install, a new project](../03-new-project/), step 1's "If
  it went wrong".

The AI review uses two models from different makers that your Kiro plan has. You do not choose them
here: the agent picks two your plan has, and says so before it writes the factory's rules. To see
which models your plan has, run `kiro-cli chat --list-models`.

## The code host and your rights on it

The factory works on one repository on GitLab or GitHub. Some steps of the install only a person
with high rights may do: setting the rule of the main branch, storing the keys of the code host's
checks, and approving the merge request with the factory's rules, or merging it alone when you are
the only person in `humans`.

- [ ] **The repository exists.** Open its page on the code host. You should see its files: for a new
  product, only a README. For a new product without a repository yet, make it now, with one first
  commit: on GitLab **New project** > **Create blank project** with **Initialize repository with a
  README** ticked; on GitHub **New repository** with **Add a README file** ticked.
- [ ] **You are a Maintainer or Owner of it.** On GitLab, the project's **Manage** > **Members**
  shows your role. You should see Maintainer or Owner. On GitHub you are its owner or an admin:
  **Settings** is shown on the repository.
- [ ] **You may create project access tokens.** On GitHub this box does not apply: the factory uses
  GitHub Apps there, and the dashboard makes them with you; your owner or admin role on the
  repository is what that needs. On GitLab, open **Settings** > **Access
  tokens**. You should see the button **Add new token**. Without it, ask whoever runs your GitLab to
  allow project access tokens for this project.
- [ ] **The checks have a runner.** The code host's checks run the AI review on a *runner*, a machine
  that runs the checks. On GitLab, open **Settings** > **CI/CD** > **Runners**. You should see at
  least one runner available to the project. With none, ask whoever runs your GitLab for one. The
  runner must also reach Kiro over HTTPS, run as root or with `sudo` without a password, and pull
  images from `public.ecr.aws`. None of these three shows on that page: the agent checks them with
  one short job before it relies on the runner, and says which one fails. On GitHub the checks use
  GitHub's own `ubuntu-24.04` runners: open **Settings** > **Actions** > **General**; under
  **Actions permissions** you should see **Allow all actions and reusable workflows** chosen. If
  another option is chosen, choose that one and click **Save**, or ask the repository's admin.
- [ ] **CI is on and green on the default branch.** The factory's checks run in the repository's
  CI, and its setup waits for a green pipeline. On GitHub, Actions are on (the box above). Open the
  latest run of the default branch: on GitLab **Build** > **Pipelines**, on GitHub the **Actions**
  tab. You should see it passed. If it failed, make it pass before the install; for a new product
  with only a README there is no run yet, and the box does not apply. On an existing repository
  whose CI is off, the readiness check asks you whether to switch it on (Step 4 of
  [Install, an existing repository](../04-existing-repository/)).
- [ ] **A Kiro API key for the checks.** The AI review on the code host signs in to Kiro with an API
  key. Sign in at https://app.kiro.dev, open your account page, expand **API Keys** and create a key.
  You should see a key that starts with `ksk_`. Keep it where only you read it. API keys need a Kiro
  plan that has them (Pro or above): with a free plan (an AWS Builder ID) there is no key, so change
  to such a plan first. If you sign in through your company and see no **API Keys**, the person who
  manages Kiro for your company turns them on first. You store the key later, in "Step 10: Approve the
  factory rules" of [Install, a new project](../03-new-project/), or in "Step 5: Answer the setup
  questions" of [Install, an existing repository](../04-existing-repository/), when the agent asks for it: on GitLab as a masked CI/CD variable `KIRO_API_KEY`, on GitHub as a secret
  `KIRO_API_KEY` of the repository or of its environment `factory`. Never paste it into a chat.
- [ ] **On GitHub: you decided about the risk to the key.** On GitLab this box does not apply here
  (the agent asks about GitLab's own risk in the install). On GitHub the AI review needs your Kiro
  API key as a secret of this repository or of its environment `factory`. Any branch pushed to this
  repository can bring a workflow file that reads that secret before anyone reviews it. The
  factory's crews push branches, and their GitHub Apps may change workflow files. On a private repository of a free account, GitHub documents nothing that stops this. In one run on such an account (GitHub Free, December 2026), an environment `factory` limited to the default branch did refuse a branch's own workflow; GitHub documents no such protection on that plan, so the factory makes it where GitHub lets it and still counts on nothing more. On a public repository, GitHub
  Pro or an organisation, keep the key in the environment `factory` and limit that environment to
  the default branch. The setting is the environment's "Deployment branches and tags". Until the
  setup pull request merges, it stays at "No restriction". After that merge, it becomes "Selected
  branches and tags", with one rule that has the default branch's name. The limit waits for that
  merge because it would refuse the setup pull request's own reviews. Require no reviewer for it: a
  reviewer would have to approve every review run. Pull requests from forks never get the key. Use a
  key made only for this repository's checks, watch its use in Kiro, and revoke it if you see use
  you did not expect. If `KIRO_API_KEY` is also a secret of the repository itself, left from GitHub
  Free or set by hand, delete that copy once the key is in the environment `factory`: a branch's own
  workflow file can still read it. You should have chosen one: a public repository, GitHub Pro, an
  organisation with the environment `factory` that lets in only the default branch, or a written
  acceptance of the risk, which you give the agent when it asks.
- [ ] **Merged-results pipelines and merge trains are off.** On GitHub this box does not apply. These
  are two GitLab settings that run the checks on a merge of the branch instead of the branch's own
  commit; the factory's checks need the branch's own commit. Open **Settings** > **Merge requests**.
  You should see **Enable merged results pipelines** and **Enable merge trains** both unchecked, or
  not there at all. If one is checked, uncheck it and click **Save changes**.

## The accounts the factory will use

Once each has its own account, the factory's crews, its triager and its merger act on the code
host under those accounts, never under yours, so you can see who did what and take their rights
away. Your own account acts
in two places. Your clicks in the dashboard use your operator token. The factory gateway's chats
that are not a crew's, the start chat of the install among them, use your own sign-in of `glab` or
`gh` on this machine: they push the setup branch and open its merge request as you. Until each role
has its own account, everything runs under your own sign-in: the Setup page calls this
single-login mode. Most of the accounts you do not make by hand: during the install the factory
gateway's dashboard makes them on GitLab ([Install, a new project](../03-new-project/), "Step 5:
Create the factory accounts"):
**Create the accounts for me** makes the automation, triager and merger accounts, and **Add a crew**
makes one account for each crew. You type no key for them.

Four things are yours to give the install, each at its step of [Install, a new
project](../03-new-project/) (on an existing repository: at its step of
[Install, an existing repository](../04-existing-repository/)). You make them then, not now, except the Kiro API key: that one you
make before, in its box above, and only store at its step. On GitLab:

- one: your own operator token, a personal access token, which you type in the dashboard's dialog
  **Connect a repository** in "Step 5: Create the factory accounts";
- two: the tokens of the code host's checks, two project access tokens, made in "Step 10: Approve
  the factory rules";
- one: the Kiro API key, which you store in "Step 10: Approve the factory rules" with those two
  tokens, as three masked CI/CD variables.

On GitHub there are two, because the checks need no tokens there (they use the workflow's own
token):

- one: your own operator token, a fine-grained token of yours that lists this repository under
  **Repository access**, with Issues and Pull requests: Read and write, and Contents, Commit
  statuses and Actions: Read-only (Contents: Read and write when the factory's rules have a tier
  with a design, which the agent tells you; a new project's rules always have one, so for
  [Install, a new project](../03-new-project/) give it Read and write from the start; Actions: Read and write to re-run or cancel a workflow
  run from the dashboard), which you type in the dashboard's dialog **Connect a repository** in
  "Step 5: Create the factory accounts" (on an existing repository: Step 2 of
  [Install, an existing repository](../04-existing-repository/));
- one: the Kiro API key, which you store in "Step 10: Approve the factory rules" (on an existing
  repository: "Step 5: Answer the setup questions" of
  [Install, an existing repository](../04-existing-repository/)) as a repository secret `KIRO_API_KEY`, or as a secret of the environment `factory` where your plan has
  environments (the box "On GitHub: you decided about the risk to the key").

On the dashboard it looks like this once the accounts are made:

![The repository's block on the Setup page, 3 of 7 done: your token saved, the automation, triager and merger accounts created, one crew](accounts-made.png)
<!-- picture: 1 start-accounts, gitlab, trial 20261122-1, bundle 2783a3fcd00d -->

*You are looking at the repository's block on the Setup page after **Create the accounts for me**
and one crew: the accounts' names, when they were made, and the parts still open. "3 of 7 done"
counts this block's own seven parts, not the page's seven steps. No key is on it.*

This list is what you will then see on the code host. The full table of rights is in the factory
skill that `carrier` brings (`carrier skill kirocrew-factory` prints its folder), in
`skills/kirocrew-factory/go-live.md`, step 1. The module docs the skills name (`ee-docs/`) are in
the release's bundle that `carrier install` unpacks, not in a git clone of the installer:

- **One account per crew**: role Developer, scopes `api` and `write_repository`. It opens and
  updates merge requests.
- **The triager**: role Reporter, scope `api`. It gives new issues their tier.
- **Automation**: role Developer, scope `api`. The app's own reads and comments.
- **The merger**: scope `api`, role Maintainer (on GitLab Premium or Ultimate, Developer is enough:
  the agent sets an approval rule only people can satisfy). It merges what passed, and only after a
  person approved what the rules give to a person. You do not need to know your GitLab's
  edition now: step 7 of the Setup page reads it (in the picture of step 7 near the top of this
  page, "Approval rule on the code host" says "not available on this code host" on Community
  Edition), and on Premium or Ultimate the agent asks you which of the two roles you want.
- **You, the operator**: a personal access token of your own account, scope `api`, for your clicks
  in the dashboard. Its role is your role on the project; Developer is the least it needs, so your
  Maintainer role is more than enough.
- **For the checks**: a CI read token (Reporter, `read_api`) and a CI comment token (Reporter,
  `api`), stored as CI/CD variables.
- **Expiry dates.** The accounts the dashboard makes last one year (the test runs of the pictures
  were in November 2026, and their dates are in November 2027). The tokens you make yourself last
  until the date you pick when you make them; the agent's own instructions for the install
  (`go-live.md`) use 30 to 90 days. The factory warns 14 days before one runs out. In the picture of
  step 7 the operator is `ee-operator`, a token made for that test run, so its date is the others'.

<details>
<summary>On GitHub</summary>

The crews, the triager, automation and the merger are GitHub Apps installed on this repository
only, each with the permissions the agent lists. You make them at the same step as the GitLab
accounts, "Step 5: Create the factory accounts" of [Install, a new project](../03-new-project/)
(on an existing repository: Step 2 of [Install, an existing repository](../04-existing-repository/)),
in the repository's block on the factory gateway's Setup page. Where a GitLab repository's
block has **Create the accounts for me**, a GitHub repository's has its line that starts
"Accounts for", which names the roles, with the button **Create the N Apps on GitHub**, where N is how many Apps are still to make (**Create the
App on GitHub** for one). A crew added later gets its button on the line **Crews**: **Create their
N Apps on GitHub**, or **Create its App on GitHub**. For each App you then see three pages: a page
of Issue Radar where you press **Continue on github.com**; a page "Create GitHub App for <owner>"
where you press **Create GitHub App**; and a page "Install" where you choose **Only select
repositories**, pick this repository and press **Install**. In the desktop app the button is
**Open this step in your browser** instead, because the Apps are made in your own browser, signed
in to GitHub. Each crew's
App and the merger's App have **Workflows: Read and write** among them, so a crew can push a change
to `.github/workflows/` and the merger can merge it; you add nothing by hand. The checks
need no read or comment token: they use the workflow's own token.

</details>

## The time to set aside

The waits are mostly the code host's checks and the AI reviews; you answer the agent's questions
in between. The figures come from two kinds of runs on our test machines, and they measure
different things.

- **A new project** ([Install, a new project](../03-new-project/)): up to about 3 hours. That is the
  sum of the "within" times of that page, from the first phrase to the first issue merged by the
  factory, and those times come from our November 2026 runs of that page.
- **An existing repository on GitHub**: [its page](../04-existing-repository/). Our one measured run is the
  GitHub cold run of December 2026 below: there the readiness check alone took about 2.5 hours,
  before the first line of the factory's rules. The setup after it is the part a new project has
  too. So 3 hours is not enough: set aside about 2.5 hours more than for a new project, about 5 to
  6 hours, best a whole working day. That total is our sum of the two figures, not a measured run.
- **An existing repository on GitLab**: we have no measured run. Set aside as long as on GitHub.

What it costs: a Kiro plan with API keys (Pro or above) for the key of the checks, and the Kiro
credits and CI minutes the agents and checks use. As one dated example, in the GitHub cold run of
December 2026 readiness took about 2.5 hours and 35 Kiro credits before the first line of
`factory.yml`, and the whole run used about 208 GitHub Actions minutes (30 runs, Linux only),
about 60 of them on one failing end-to-end test.

- [ ] **You can stay at the machine for that time.** The agent asks you to choose between options
  and to type each secret yourself on a page, and it waits for your answer.

## What you have now

- The machine: macOS or Linux, with `git`, `curl`, `unzip`, the code host's program signed in to
  your account (on GitHub with `workflow`), `uv`, `python3` and Node.js 22.12; it reaches Kiro
  Crew's downloads, or you have `cli.sh`; with a server, a tunnel from your laptop.
- Kiro Crew: your own gateway running, a chat of it in Trust, Kiro signed in (its chat answers),
  and git reaching the installer's repository on GitHub (or the release's zip checked against its
  sha256).
- The code host: the repository, your Maintainer or Owner role (on GitHub: owner or admin),
  project access tokens allowed, a runner for the checks (on GitHub: actions allowed), CI green on
  the default branch, a Kiro API key ready to store, on GitHub your decision about the risk to the
  key, and merged-results pipelines and merge trains off. On GitHub the token box and the merge
  settings do not apply.
- A picture of the accounts the factory will act under, and the time to set aside.

```mermaid
flowchart LR
  M["Machine: programs, uv, Node.js, downloads reached, tunnel on a server"] --> I["Ready for an install"]
  K["Kiro Crew: own gateway, a chat in Trust, Kiro signed in, git reaches the installer"] --> I
  H["Code host: repository, your role, tokens allowed, runner, CI green, Kiro API key, key risk decided, merge settings off"] --> I
```
