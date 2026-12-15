# Install, a new project

**Work in:** your own gateway's chat, the factory gateway's dashboard, the code host and your own terminal · **Before you start:** the checks of [Before you start](../02-before-you-start/) are done, and the repository exists on the code host with one first commit (the code host's "add a README")

This page takes an empty repository to a product that a factory builds. At its end a factory
gateway runs on your machine, the repository holds a skeleton and the factory's rules, and the
first issue of the product's first design was merged by the factory, with you approving only
what the rules give to a person.

You're done when the first issue of the product's design shows as merged on the Issue Radar
page.

A *factory* is agents that take the issues of one repository, open merge requests for them and
merge the ones that passed. It runs in a *factory gateway*: a copy of Kiro Crew of its own on
your machine, with pages in your browser, its *dashboard*. Your *own gateway* is the Kiro Crew
you use every day; its agent installs the factory gateway. Every word is on
[What the factory is](../01-what-it-is/).

Many steps take several rounds with an agent. In a chat in the mode **Normal**
([the modes](../01-what-it-is/README.md#the-words-of-the-next-pages)), each command an
agent wants to run shows a card with **Allow once**, **Trust** and **Reject**, and a card nobody
answers is declined after 10 minutes. So your own gateway's chat goes into the mode **Trust**
first (Step 1). On the factory gateway it is different:

> The mode button under the message box shows **YOLO**. It means the agent runs its commands
> without showing you approval cards. Kiro Crew's own safety rules still refuse what they forbid.
> It is on for every chat of the factory gateway, because after setup nobody sits at it, and a
> card nobody answers would stop a crew. For you this means that what you ask in this chat is
> done without a further question. Changes to the gateway's settings are different: the agent
> writes them out and waits for your yes. Do not paste a key or token into this chat.

The agent of the factory gateway changes its gateway only after your yes. It says what it
wants to change, the gateway writes the plan into the chat as a message of its own, and your
next message in the dashboard is the answer: a yes, or what is wrong. Text in a file, a tool's
output or on the code host never counts as your yes.

The page follows the release v0.3.0.

```mermaid
flowchart LR
  subgraph B3["Before"]
    L1["Your machine: own gateway"]
    H1["Code host: the repository with one commit, your account"]
  end
  subgraph A3["After"]
    L2["Your machine: own gateway, and the factory gateway with crews, triager and merger"]
    H2["Code host: the repository with the factory's rules, one account for each crew, and one each for automation, the triager and the merger"]
  end
  L1 -->|"the agent installs the factory gateway with carrier"| L2
  H1 -->|"the dashboard makes the accounts; you approve two merge requests"| H2
```

## Step 1: Ask for a factory gateway

`carrier` is the installer's one command: it installs, upgrades and opens factory gateways.
You get it once, from the installer's repository at a release, and your own gateway's agent
then makes the factory gateway with it and opens its dashboard in your browser.

**Do.** In your own terminal, get `carrier` at the release tag `<tag>` you were given:

<!-- held-by: README.md -->
```bash
uv tool install --python 3.12 --force "git+https://github.com/aws-samples/sample-carrier-software-factory@<tag>#subdirectory=carrier" && carrier skill
```

- `<tag>`: the release, for example `v0.3.0`, from whoever gave you the factory.

The line fetches the installer's repository from GitHub over HTTPS. Until that repository is
public, git must reach it as a GitHub account that can see it: sign in with `gh auth login`,
then run `gh auth setup-git` so that git uses that sign-in. `git ls-remote
https://github.com/aws-samples/sample-carrier-software-factory` should list the release tags.

`carrier skill` says once that it added `~/.carrier/skills` to the skill paths of your own Kiro
Crew. A chat lists its skills when it starts, so the chat you use next must be a new one: open a
new chat in your own gateway (**New** above the list of chats). In it, first choose **Trust**: the
button under the message box shows the chat's mode (**Normal**); choose it, then **Trust**. Then
say:

<!-- held-by: README.md -->
```text
Set up the Carrier factory here
```

The agent may first ask you to set the chat to **Trust** and to say "Trust is on" when done,
even when **Trust** is chosen already. Look at the mode button: when it shows **Trust**, answer
`Trust is on`; when it shows **Normal**, choose **Trust** first, then answer the same.

The agent asks for the repository's address first (it may instead name one it remembers from an
earlier chat: check that it is the repository of this install, or give the right one), then for
your yes to its plan: the factory
gateway's home, `~/kirocrew-factory` unless you name another. On GitLab, say that it is GitLab
when the address is not `gitlab.com`, for example "It is a GitLab host": the agent then puts its
host into the install, so the dashboard never asks you to allow that address. Answer **yes**, or
name the home you want.

**You should see:** within 20 minutes of your yes, the factory gateway's dashboard open in your
browser at `http://127.0.0.1:<port>/`, and the agent names the gateway's home and port. The
gateway takes the first free port from 5490. The agent may ask more; answer what you know, and
say "you decide" for the rest.

The agent's last message may tell you to say a sentence in a chat of the factory gateway, for
example "configure the factory for <address>". You need no such chat:
[Step 2](#step-2-open-the-start-chat)'s button opens the start chat.

**Compare:** the port in your browser's address bar with the one `carrier` prints for the
home (`carrier` alone, in your terminal, lists the factory gateways of the machine).

<details>
<summary>If it went wrong</summary>

- `uv tool install` fails on the fetch. git could not read the installer's repository on
  github.com: while it is private, your GitHub account must see it and git must sign in as you
  (`gh auth login`, then `gh auth setup-git`); `git ls-remote
  https://github.com/aws-samples/sample-carrier-software-factory` must list the tags. Without
  that access, the release's zip is the way by hand: unpack it and say "Set up the Carrier factory here from the installer in
  `<folder>`", with the unpacked folder.
- The agent says it cannot find a "Carrier factory" in its skills. The chat was opened before
  `carrier skill` ran: open a new chat, choose **Trust**, and say the sentence again.
- The chat answers `❌ Sign in to Kiro to send a prompt.`. Your own gateway has no Kiro sign-in
  on this machine; on a server without a browser it signs in with your Kiro API key (the box "A
  Kiro API key for the checks" of [Before you start](../02-before-you-start/)). Put the line
  `KIRO_API_KEY=<your key>` into `~/.kiro/crew/.env` (only you read it: `chmod 600`), run
  `kirocrew restart`, then open a new chat: a restart sets the chat back to **Normal**. The key
  reaches the gateway through `kiro-cli`, so `kiro-cli` must be installed (the box "Kiro is
  signed in on this machine").
- The agent says the factory gateway is running but "not ready yet", and names its problems.
  When one of them is "Kiro is not signed in for the gateway", go on to
  [Step 2](#step-2-open-the-start-chat): its "If it went wrong" says how the factory gateway
  signs in to Kiro.
- `carrier install` refuses and names a tag that moved or a revision that is not a release.
  Ask whoever gave you the factory for the release again; install nothing else.
- On a server the agent cannot open your browser. It gives you `carrier open <name>` to run in
  your own SSH terminal: that prints the sign-in link, then last the tunnel command for your
  laptop. Run the tunnel command on your laptop first, then open the link in your laptop's browser.
- On macOS the install ends with "the login service could not be registered from this shell".
  The home is installed and kept. Run the `carrier install --home <home>` the agent gives in
  your own terminal, then tell the agent "done".
- On a Linux server without user services (Amazon Linux 2) the install ends with "the factory
  gateway could not be started from this shell". The home is installed and kept. Run the
  `carrier install --home <home>` the agent gives in your own terminal, then tell the agent
  "done".
- After your "done" on macOS or on a Linux server without user services (the two bullets
  above), the agent did not see what the install printed. So it gives you, in one message, more
  commands for your own terminal: `carrier check <name>`, then `carrier kiro-key <name>` when
  the check prints `agent_not_ready`, then `carrier open <name>`. Run them in that order.
  `carrier kiro-key` copies the Kiro API key of your own gateway (`~/.kiro/crew/.env`) into the
  factory gateway and restarts it, and prints no key. When you ran `carrier kiro-key`, run
  `carrier check <name>` once more right after it, before `carrier open`: the agent waits for check lines that no longer name
  `agent_not_ready`, so the lines you paste into the chat are those, from after `carrier kiro-key`.
  When it asks which sign-in you use, answer that your own gateway signs in with a Kiro API
  key, that you ran `carrier kiro-key`, and paste those lines. Never paste the link `carrier
  open` prints.
  - `<name>`: the factory gateway's name, the folder name of its home that `carrier` alone
    lists, for example `kirocrew-factory`.
- The agent says "Gateway cannot find git" although `git --version` works in your terminal. The
  factory gateway was started from the agent's sandbox by an earlier release. In your own
  terminal run `carrier restart <name> --force`. Without `--force` it refuses, because your
  terminal cannot ask that gateway what runs. On a new factory no crew runs yet, so nothing is
  lost. Then tell the agent "done".
- Nothing happens for 10 minutes. The chat was still in **Normal**, and a card with **Allow
  once** waited and was declined: choose **Trust** for the chat, then say the sentence again.
- You want a given port. The agent never names one: run `carrier install --home <home> --port
  <port>` in your own terminal instead, then tell the agent the port.

</details>

## Step 2: Open the start chat

The start chat is an ordinary chat of the factory gateway whose first message tells the agent
to start a new project. A button opens it, so you type nothing yet.

**Do.** In the factory gateway's dashboard, choose **Issue Radar EE**. With no repository
connected it opens on **Start the factory**: choose **New product on the factory**. The other
button, **Set the factory up on an existing repository**, is for [Install, an existing
repository](../04-existing-repository/).

![Start the factory, with the button New product on the factory](start-button.png)
<!-- picture: 1 start-button, gitlab, trial 20261128-fornax7, bundle c51c0d8091de -->

**You should see:** within 2 minutes, a chat titled **New product on the factory**, its mode
button on **Trust** or **YOLO**, and one message of the agent with no card. The message asks for the
repository's address, what the product is, who uses it, the stack, whose approval counts, and
what the factory merges by itself.

![The start chat: the agent's first message with its numbered questions](start-chat.png)
<!-- picture: 1 start-chat, gitlab, trial 20261128-fornax7, bundle c51c0d8091de -->

**Compare:** the chat's title in the dashboard's list of chats with **New product on the
factory**.

<details>
<summary>If it went wrong</summary>

- Issue Radar EE opens on a repository's page, not on **Start the factory**. A repository is
  connected already: the two buttons are at the top right of its page.
- The browser shows no page. The gateway is still starting: wait a minute and reload.
- The chat opens and the agent answers something else. Close the chat and choose the button
  again.
- The chat answers `❌ Sign in to Kiro to send a prompt.`. The factory gateway has no Kiro
  sign-in on this machine. When your own gateway signs in with a Kiro API key, run `carrier
  kiro-key` in your own terminal: it copies the `KIRO_API_KEY` line of your own gateway's
  `~/.kiro/crew/.env` into the `.env` of the factory gateway's home (mode 0600), restarts the
  factory gateway and prints no key. Then reload the dashboard and choose the button again. As
  for your own gateway, `kiro-cli` must be installed.

</details>

## Step 3: Answer the questions

The agent writes nothing before it has these answers. Give them all in one message; it asks
again only for what you left out.

**Do.** In the start chat, answer in one message:

<!-- held-by: skills/kirocrew-factory/start.md -->
```text
The repository's address on the forge (it has only the forge's initial commit). <address>
What the product is and what it must do first, in a few sentences. <product>
Who uses it. <users>
The stack, or "you choose". <stack>
Who counts as a person here: the forge logins whose approval counts. <logins>
```

- `<address>`: the repository's web address, as your browser shows it on the code host.
- `<product>`: in your own words, two or three sentences.
- `<users>`: who will use the product.
- `<stack>`: the language and framework, or "you choose".
- `<logins>`: the code host logins of the people whose approval counts, yours first.

Add one more line to the same message, your answer to the agent's sixth question, what the
factory merges by itself once the checks and both reviews pass: nothing, fixes (T1), or fixes
and small additions (T1 and T2). The agent says what each one lets reach the main branch
without your reading it, and chooses none for you. Our run answered nothing.

**You should see:** within a minute, that the agent asks you to connect the repository and make the
accounts (Step 5). It shows no plan yet: the stack it chose comes later, with its list of what this
machine needs (Step 8). The agent may ask more first, for example which code
host it is or whether you are the repository's owner. Answer what you know, and say "you
decide" for the rest.

**Compare:** the address the agent repeats with the one in your browser.

<details>
<summary>If it went wrong</summary>

- The repository already has code, history or issues on the code host. A start is for an
  empty repository: use [Install, an existing repository](../04-existing-repository/)
  instead.

</details>

## Step 4: Sign in to the code host on this machine

> **Your own part.** From the binding on, the start chat acts on the code host as you, with
> your own sign-in on the factory gateway's machine: it opens the merge requests and makes the
> labels under your name. The sign-in is yours to make, in your own terminal.

**Do.** In your own terminal on the factory gateway's machine, sign in to the code host, if
you have not yet:

<!-- held-by: skills/kirocrew-factory/start.md -->
```bash
glab auth login
```

On GitHub it is `gh auth login`.

**You should see:** within a few minutes, `glab auth status` names your login on the code
host's address.

**Compare:** the login `glab auth status` names with the one you gave first in Step 3.

<details>
<summary>If it went wrong</summary>

- The agent says "sign in to GitLab on this machine (`glab auth login`), then ask me again". It
  found no sign-in: do this step, then ask it again.

</details>

## Step 5: Create the factory accounts

> **Your own part.** The factory acts on the code host under accounts of its own: one for each
> crew, and one each for automation, the triager and the merger. The dashboard makes them with
> your own token, which you type into its page and never into a chat.

**Do.** In the factory gateway's dashboard, on **Issue Radar EE**:

1. Choose **Connect a repository**, type the repository's address and your own token (on GitHub
   with Contents: Read and write, because a new project's rules have design tiers), and connect
   it.
2. After **Connect** the dashboard shows its Overview. Choose the Overview's link **Open the
   repository's app account row**: it opens the repository's setup block, headed **Finish setting
   up this repository**, where the next presses are. There, choose **Create the accounts for me**. It makes the automation,
   triager and merger accounts; you type no key.
3. Choose **Add a crew**, give the crew a name, and choose **Create Crew**. The crew gets its
   own account, and the block's line **Crews** names the crew. When that line says the crew
   "has no account of its own", choose **Create its account** on that line.
4. On the block's line **Access check**, choose **Check access**: it checks each account on the
   repository. The agent asks for this press too.

Then tell the agent "done". It reads the repository itself with the automation account and
lists the members who may write to it. Removing a member is the owner's, on the code host:
remove those that should not write here, and tell it which stay.

**You should see:** within a minute of each, the repository's block **Finish setting up this
repository** counts one more part done ("3 of 7 done" after the three, the crew with its account,
and "4 of 7 done" after **Check access**). Within a minute of your
"done", the agent's list of the repository's members.

![The repository's setup block with the factory's accounts and the crew](start-accounts.png)
<!-- picture: 1 start-accounts, gitlab, trial 20261128-fornax7, bundle c51c0d8091de -->

**Compare:** the accounts on the repository's page with the project's **Settings** > **Access
tokens** on the code host: the same names.

<details>
<summary>If it went wrong</summary>

- A line stays red with 401. Your token was mistyped or has expired: make a new one and type it
  again.
- The agent says the repository is not found. The automation account cannot see it yet: check
  the address, and that item 2 ended with the accounts on the page.

</details>

<details>
<summary>On GitHub</summary>

The factory's accounts are GitHub Apps: one each for automation, the triager and the merger,
and one for the crew, four in all. Item 2 is **Create the 3 Apps on GitHub**: it opens one tab
for each App, the automation App first. In each tab choose **Continue on github.com**, then
**Create GitHub App** on GitHub, then on GitHub's install page **Only select repositories**,
this repository, and **Install**. Come back to the Issue Radar EE page: it counts the Apps
("<n> of 3 created"). In item 3 the crew's App comes with **Create its App on GitHub** on the
accounts line. You paste no key: each App's key goes back to the gateway by itself.

When GitHub's form says "Name is already taken": App names are unique on all of GitHub, and the
factory builds each from the start of your login and of the repository's name (a long name is cut
and ends in four characters of its own), so an App made earlier with the same name, for example
for another repository of the same name, can hold it. Change the name in GitHub's field, for example add a digit at its end, then choose **Create
GitHub App**: the gateway uses the name you gave. The next Apps may need the same change.

**Compare:** the Apps on the repository's page with your account's **Settings** >
**Applications** > **Installed GitHub Apps** on github.com: the same four, each installed on
this repository only.

</details>

## Step 6: Say yes to the binding

The binding tells the factory gateway which accounts and crews serve the repository and whose
approval counts. Every crew starts paused, and the triager and the merger stay off.

**Do.** The agent writes the binding and asks the gateway for its plan. The gateway writes the
plan into the start chat as a message of its own. Read it: it changes only this repository's
binding, to the paused crews and the logins of Step 3. Then answer **yes** in the chat, or say
what is wrong.

Only when the agent quotes the gateway's refusal `not_a_chat` does it give you the file's path
and two commands for your own terminal instead. Run the plan, paste what it prints, and run
`apply` after the agent has read it:

<!-- held-by: skills/kirocrew-factory/start.md -->
```bash
carrier config <home> plan <file>
carrier config <home> apply <file>
```

- `<home>`: the factory gateway's home, from Step 1.
- `<file>`: the binding's file, whose path the agent gave.

**You should see:** within a minute of your yes, the agent says the binding is applied and
names each account's login, with no problem.

**Compare:** the crew the plan names with the one on the repository's page, which now says
the crew is paused.

<details>
<summary>If it went wrong</summary>

- The agent says `proposal_expired` or `yes_not_next`. The plan waited more than 30 minutes, or
  another message came between the plan and your yes: it asks again, and you answer the new
  plan.
- The plan changes another repository's binding. Answer "no, only this repository": the agent
  fixes the file and asks again.
- `apply` exits with 3. It applied everything and only the check failed: paste its output to
  the agent, and run `apply` again after its fix.

</details>

## Step 7: Protect the main branch

> **Your own part.** No account of the factory may change who can push to the main branch, so
> the rule that keeps everyone, the factory included, from pushing straight to it is yours to
> set.

On a repository with history (Configure, not a start) this rule comes in go-live instead: the
agent names it beside the gateway's one plan, and after your yes it sets the rule as you, reads
it back, and only then runs the plan (since release 0.3: yes, rule, run).

**Do.** On the code host, follow the checklist the agent gave: protect the main branch with
push **No one** and merge **Maintainers**, and switch **Auto DevOps** off. Its checklist may add
lines of **Settings** > **Merge requests**: merged results pipelines and merge trains off, and
"Pipelines must succeed" left off; those lines may come in Step 10 instead. Then tell the agent
"done". The agent makes the factory's labels itself.

**You should see:** within a few minutes, the code host's **Settings** > **Repository** >
**Protected branches** shows the main branch with push **No one** and merge **Maintainers**, and
the agent goes on.

**Compare:** **Settings** > **CI/CD** > **Auto DevOps** on the code host: off.

<details>
<summary>If it went wrong</summary>

- A pipeline started on its own after the next push. **Auto DevOps** is still on: switch it off.

</details>

<details>
<summary>On GitHub</summary>

GitHub has no Auto DevOps and no Maintainers. The checklist names a ruleset instead: in the
repository's **Settings** > **Rules** > **Rulesets**, one ruleset on the main branch that
requires a pull request and blocks force pushes, with only the merger's App and the people
whose approval counts in its bypass list. Do not require status checks: the merger is the
check. With one person in that list, the bypass is how your own pull requests merge, because
GitHub does not let you approve a pull request you opened.

A private repository on GitHub Free has no rulesets and no branch protection: GitHub answers
"Upgrade to GitHub Pro or make this repository public". Then nothing on GitHub stops a direct
push to the main branch, a crew's App included. The agent names the ways out: make the
repository public, get GitHub Pro, move it to an organization on a paid plan, or accept the
limit in writing. Answer it in the start chat.

**Compare:** **Settings** > **Rules** > **Rulesets** on github.com: the ruleset on the main
branch, with "Require a pull request before merging" and "Block force pushes".

</details>

## Step 8: Install what the stack needs

> **Your own part.** The skeleton is built and tested on this machine. The agent never
> downloads or installs programs by itself, so it lists what the stack needs and gives you the
> commands for the missing ones.

**Do.** In your own terminal, run the commands the agent gave for the missing programs, then
tell the agent "done". Some need `sudo`, and the agent may give a second round once the first
is in:

<!-- held-by: skills/kirocrew-factory/start.md -->
```bash
<the commands the agent gave>
```

- `<the commands the agent gave>`: the agent's list, for this machine's system.

**You should see:** within a few minutes, each program of the agent's list prints its version
with `--version` in a new terminal of yours, and the agent goes on to the skeleton.

**Compare:** each version printed with the lowest version the agent's list names, for the
programs it names one for.

<details>
<summary>If it went wrong</summary>

- A program is still missing after "done". Open a new terminal, so it finds the new program,
  and tell the agent "done" again.
- A command fails because the system's packages do not have the program (on Amazon Linux 2023,
  `sudo dnf install -y chromium` prints "No match for argument: chromium"). Paste it to the
  agent: it gives another command, for example a browser from its maker's site, and names that
  as a risk. Run it if you accept that risk.
- The agent's browser command fails with `GLIBC_2.27 not found` or `GLIBC_2.28 not found`. This
  machine's system library is too old for the browser the test tool downloads; Amazon Linux 2 is
  such a system. The agent may propose to run the browser test in a container instead. The
  factory's instructions do not describe that way, so before you answer, ask the agent what it
  would download, how large it is, and what it would leave on this machine. If you say no, the
  browser test does not run on this machine: start the new product on Amazon Linux 2023 or macOS.

</details>

## Step 9: Approve the skeleton

> **Your own part.** The skeleton merge request is the product's first code. Your approval is
> what counts, and the merger is still off, so you merge it too.

**Do.** First, on the code host, open the skeleton merge request, read the agent's comment
with its decisions, and answer **yes** in a reply to that comment. The comment may end with
questions of the agent: answer them in the same reply, or say "you decide". Then tell the agent
"answered" in the start chat: it does not see your reply on the code host until you write in the
chat. The agent then adds its
decisions file and its readiness report to the merge request. The agent may ask you to tell it
when the pipeline is green. Then read the merge request, choose **Approve**, then **Merge**,
and tell the agent "merged". On GitHub, where you may not approve your own pull request, the
box "On GitHub" below says what to do instead.

![The skeleton merge request on the code host, approved, its pipeline passed](start-skeleton-mr.png)
<!-- picture: 1 start-skeleton-mr, gitlab, trial 20261128-fornax7, bundle c51c0d8091de -->

**You should see:** within 10 minutes of your last "done" of Steps 7 and 8, the merge request is
open; within 15 minutes of its pipeline, it is merged (9 minutes from your last "done" to merged
in our run).

**Compare:** the merge request's files on the code host: the product's code with one unit test
and one browser test, its CI file, `AGENTS.md`, and the decisions file.

<details>
<summary>If it went wrong</summary>

- The pipeline is red. Tell the agent in the start chat; it fixes the merge request.
- The agent says it cannot push or open the merge request as you. Your sign-in of Step 4 is
  missing or has expired: do Step 4 again, then tell the agent "done".

</details>

<details>
<summary>On GitHub</summary>

On GitHub the skeleton comes as a pull request. A comment in its conversation has no reply button: answer
**yes** in a new comment in the conversation, the box at the end of the page. When the pull
request is your own (its author is your login), GitHub does not let you approve it: once its
checks are green, merge it with its merge button, then tell the agent "merged".

</details>

## Step 10: Approve the factory rules

> **Your own part.** The code host's checks of the factory need keys only you may store, and the
> rules merge request decides what the factory may do, so you approve it.

**Do.** On the code host, make and store what the agent lists: two project access tokens, and
three masked CI/CD variables with the scopes it names. Tell the agent "done", with the date the
tokens expire. Then the agent asks what it needs for the factory's rules. For example: what the
factory takes, which gate paths to add, which review models it suggests, whether you approve
designs too, and, on GitLab Free or Community Edition, a risk: a merge request that changes the
CI file can read the CI/CD variables before a person approves it. Answer what you know, and say
"you decide" for the rest; answer the risk with "I accept the risk, in writing" if you accept
it. On GitLab it then opens the rules merge request. On GitHub it first gives you a link to the
branch and asks whether to open the pull request: answer yes. When its pipeline is green, open the merge request,
choose **Approve**, then **Merge**, and tell the agent "merged".

![The factory rules merge request on the code host, merged](start-rules-mr.png)
<!-- picture: 1 start-rules-mr, gitlab, trial 20261128-fornax7, bundle c51c0d8091de -->

**You should see:** within 30 minutes of your "done" (24 in our run), the merge request merged
with both AI reviews passed, and the labels on the code host's **Manage** > **Labels**: one for
each tier, and `crew: in progress`, `crew: needs human`, `hold`, `factory: main red` and
`factory::for_triage`.

**Compare:** the merge request's `factory.yml` on the code host: each tier's `automerge` is your
answer to what merges alone (with nothing, every tier `false`), and `humans` are the logins you
gave in Step 3.

<details>
<summary>If it went wrong</summary>

- The first pipeline is red with a review's finding. Tell the agent in the start chat that the
  pipeline ended red: it fixes the findings and pushes again. Wait for the next pipeline. When
  the finding is the risk you accepted in writing, the agent fixes nothing: it gives you a line
  that starts `/factory override ai-review <commit>`. Post that line as a comment of the merge
  request, as written, then choose **Approve** and **Merge**: the job stays red, and the line
  records that you decided.
- The reviews fail to run. A key is missing: check the variables on the code host's **CI/CD**
  settings, then run the pipeline again.

</details>

<details>
<summary>On GitHub</summary>

There are no project access tokens on GitHub: the factory's checks read and comment with the
workflow's own token. What you store is one secret, `KIRO_API_KEY`, in the repository's
**Settings** > **Environments** > `factory` > **Environment secrets**. The environment lets in
only the default branch ("Deployment branches and tags": "Selected branches and tags", one rule
with the default branch's name). That rule is set after the rules pull request merges, because it
would refuse that pull request's own reviews. No reviewer is required for the environment: a
reviewer would have to approve every review run. A private repository on GitHub Free has no environments by GitHub's docs: there it is a repository secret where GitHub refuses the environment (**Settings** > **Secrets and
variables** > **Actions**), and every workflow run of a branch of this repository can read it.
The agent tells you before you set it; if you accept that, use a Kiro API key made only for
this repository's checks. On **Settings** > **Actions** > **General**, turn off "Allow GitHub
Actions to create and approve pull requests". The rules pull request is opened as you, after
your yes in the start chat.

With one person in the list of whose approval counts, you cannot approve your own pull
request: merge it through the ruleset's bypass. A private repository on GitHub Free has no ruleset and so no bypass: there, merge it with the pull request's own merge button.

</details>

## Step 11: Turn the factory on

The triager and the merger act on the repository under their own accounts, and the crews
start working. The agent turns them on with one plan of the gateway in the chat that you answer:
the people who approve, the merger, the triager, the crews and "Merging after approval"
together.

**Do.** Answer the gateway's plan in the start chat with one yes. The agent runs the review
smoke test on a draft merge request by itself. In a start you set the default branch's rule in
Step 7; on a repository with history the agent names it beside the plan and, after your yes and
before the run, sets it as you and reads it back (yes, rule, run). The plan's first line names every change, "Merging after approval" included, so there is
nothing to turn on by hand on the repository's page. When the agent gives you a test issue's
title and text, file that issue yourself on the code host: the start chat files no issue under
your name. The same plan unpauses the crews, before Step 12: until the first design's hand-over
the only open issue is "First version of <product>", which needs a design, so no crew takes it.
A second plan comes only for a failure, or when the whole plan is longer than the gateway shows
in a chat: then the agent says so and splits it in two, for example with the crew's part (unpaused, its scope
and model) last. Answer each with yes.

In our run (a release before 0.3) this was three plans and a button: the go-live plan, the plan that
unpaused the crews, and **Merging after approval: Turn on** on the repository's page.

**You should see:** within 30 minutes (27 in our run, most of it the test kit's slow reads of
the chat between the plans), the repository's block saying "7 of 7 done", with "Merging after
approval: On" and every line green.

![The repository's block Set up and working, 7 of 7 done](setup-green.png)
<!-- picture: 1 setup-green, gitlab, trial 20261128-fornax7, bundle fdb0cf1fa665 -->

**Compare:** the merger step under **Background jobs** on the Setup page: its last run shows
the outcome `ok` and the merger's account as its login.

<details>
<summary>If it went wrong</summary>

- **Run now** on the merger step says `merging_off`. Merging is off for the repository: choose
  **Merging after approval: Turn on** on its page.
- "Who approves merges" stays yellow and "The factory in this repository" says "Not read yet".
  No step of the repository has run since the rules merged: wait 10 minutes and reload.
- The agent gives you a `carrier config <home> ...` block with no refusal quoted before it.
  Ask it to go through the gateway first; run a block only after it quoted `not_a_chat`.
- On GitHub the agent says the access check names `operator_cannot_publish_designs` and asks you to give
  your own token Contents: Read and write. The factory's rules have a tier with a design, which
  publishes a design on its feature branch as you ([Before you start](../02-before-you-start/),
  "The accounts the factory will use"). On github.com open your avatar > **Settings** >
  **Developer settings** > **Personal access tokens** > **Fine-grained tokens**, then this
  token, **Repository permissions**, set Contents to Read and write, and save; the token itself
  does not change. Then, in the factory gateway's dashboard, press **Check again** on the
  repository's line **Access check** (the button of **Check access** once a check has run) and
  tell the agent "done".

</details>

## Step 12: Design the first version

The first version of your product is an issue. A design is written for it in a chat with you,
and crews build it only after you hand it over.

**Do.** The issue is "First version of <product>". Before it gives you the issue, the agent
asks what the first version adds to the skeleton. The agent gives you its title and text, or
it is the test issue of Step 11; file it on the code host if it is not there. The issue needs
the label `tier::4`: if it has another tier, take that one off and add `tier::4`. On the Issue
Radar page, open that issue and choose **Design in chat**. In your first answer, say what the
first version adds to the skeleton, in a few sentences: the skeleton already does what a bare
issue asks, and the agent may otherwise recommend closing it as done. Answer the agent's
questions (each comes with its recommendation), and when the design reads right, choose **Hand
over to the factory**. Then tell the start chat "handed over".

**You should see:** within a few minutes of **Design in chat**, the design chat; within an hour
of talking (8 minutes in our run, with the recommendations taken), the issue shows the design
handed over, and its step issues appear.

**Compare:** the step issues with the steps the design names.

<details>
<summary>If it went wrong</summary>

- There is no **Design in chat**. The issue has a lower tier than a design needs: give it
  `tier::4`.
- The agent recommends closing the issue as already done. Say what the first version adds to
  the skeleton: it then writes the design's steps.

</details>

## Step 13: Watch the first issue merge

A crew takes a step issue and opens a merge request into the design's branch. The merger merges
a step's merge request into that branch once its checks and both reviews pass, with no approval
of yours when the step's tier lets it (`tier::2` in our run). With the answer nothing (our run),
every merge request into the main branch waits for your approval, whatever its tier
(`automerge: false` for every tier in `factory.yml`); with fixes, or fixes and small additions,
a T1 (and a T2) merge request into the main branch merges alone. The last one, from the design's
branch into the main branch, always waits for you.

**Do.** On the Issue Radar page, open the design's issue and wait. When a step's merge request
waits for you, approve it: **Approve** on its card under **Needs you** on the Overview, or on
the code host. A change users see needs a picture on its merge request, and no agent may
upload one: the check `factory-tier` turns red, the crew's issue gets `crew: needs human`, and
the start chat makes the picture and asks you to attach it. Attach it in a comment of the merge
request (drag the file into the comment box, wait for its `![...](/uploads/...)` line, then
**Comment**) and tell the start chat "attached".

**You should see:** within 15 minutes of the hand-over for a small step (6 in our run), the
design's issue page saying "STEPS, 1 of <n> merged", and that step's issue closed. A crew may
take another step than the first.

![Issue Radar with the first issue merged](radar-merged.png)
<!-- picture: 1 radar-merged, github, trial p03s-20261214, bundle 71cd3632a7aaeb8c3b2f42598e0f11c09193fe4a -->

![The first step's merge request: an AI review's PASS and the merger's note that it merged](mr-reviews.png)
<!-- picture: 1 mr-reviews, github, trial p03s-20261214, bundle 71cd3632a7aaeb8c3b2f42598e0f11c09193fe4a -->

**Compare:** the merge request's author with the crew account of Step 5, and its notes: both
AI reviews and the merger's.

<details>
<summary>If it went wrong</summary>

- The check `factory-tier` stays red after you attached the picture: "no screenshot is
  attached". Your comment holds no `![...](/uploads/...)` line: the file did not upload. Attach
  it again, wait for that line, then tell the start chat "attached".
- The issue waits with the label `crew: needs human`. The crew asked you something: answer in
  the issue and remove the label.

</details>

<details>
<summary>On GitHub</summary>

A crew opens a pull request, and its checks are GitHub Actions jobs. To approve on github.com,
open the pull request's **Files changed**, choose **Review changes**, then **Approve** and
**Submit review**. Attach a picture in a comment of the pull request: drag the file into the
comment box, wait for its `![...](https://github.com/user-attachments/assets/...)` line, then
**Comment**. On a private repository of GitHub Free nothing on GitHub holds a pull request
back: the merger's own check is then the gate, as you accepted in Step 7.

</details>

## What you have now

- A factory gateway on your machine, with the repository's triager and merger on.
- The repository with the skeleton and the factory's rules, both approved by you.
- The first design handed over, and its first issue merged by the factory.

```mermaid
flowchart LR
  P([You]) -->|issues and approvals| H[(Code host)]
  F["Factory gateway: crews, triager, merger"] -->|merge requests, merges| H
  P -->|dashboard| F
```
