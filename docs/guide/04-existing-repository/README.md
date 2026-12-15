# Install, an existing repository

**Work in:** your own gateway's chat, the factory gateway's dashboard and its chat, the code host and your own terminal · **Before you start:** the checks of [Before you start](../02-before-you-start/) are done, and the repository has code on the code host

This page gives a repository that already has code its factory. At its end a factory gateway
runs on your machine, the repository holds the factory's rules, and one small issue with the
label `factory` went from open to merged, with you approving only what the rules give to a
person.

You're done when that issue shows as merged on the Issue Radar EE page.

The words of this page, from *factory gateway* to *tier*, are on
[What the factory is](../01-what-it-is/). The page is written for a repository on GitHub. On
GitLab the factory's accounts are project access tokens instead of GitHub Apps, and
[Install, a new project](../03-new-project/) shows the GitLab screens.

One measured run, on GitHub in December 2026: the readiness check alone took about 2.5 hours
and 35 Kiro credits before the first line of the setup pull request, and the whole way to the
first merged issue most of a working day. A repository whose docs and checks are already in
order spends much less on the check.

```mermaid
flowchart LR
  subgraph B4["Before"]
    L1["Your machine: own gateway"]
    H1["Code host: the repository with its code, your account"]
  end
  subgraph A4["After"]
    L2["Your machine: own gateway, and the factory gateway with a crew, triager and merger"]
    H2["Code host: the repository with the factory's rules, a GitHub App for the crew, and one each for automation, the triager and the merger"]
  end
  L1 -->|"the agent installs the factory gateway with carrier"| L2
  H1 -->|"the dashboard makes the Apps; you merge the setup pull request"| H2
```

## Step 1: Ask for a factory gateway

`carrier` is the installer's one command: it installs, upgrades and opens factory gateways.
Your own gateway's agent makes the factory gateway with it and opens its dashboard in your
browser.

**Do.** In your own terminal, get `carrier` at the release tag `<tag>` you were given:

<!-- held-by: README.md -->
```bash
uv tool install --python 3.12 --force "git+https://github.com/aws-samples/sample-carrier-software-factory@<tag>#subdirectory=carrier" && carrier skill
```

- `<tag>`: the release, for example `v0.3.0`, from whoever gave you the factory.

Then open a new chat in your own gateway (**New** above the list of chats), choose **Trust** on
the mode button under the message box, and say:

<!-- held-by: README.md -->
```text
Set up the Carrier factory here
```

If you copied `cli.sh` to this machine or unpacked the release's zip, as
[Before you start](../02-before-you-start/) describes, add the path of `cli.sh` or of the zip's
folder in your next message.

The agent may first ask you to set the chat to **Trust** and to say "Trust is on" when done,
even when **Trust** is chosen already. Look at the mode button: when it shows **Trust**, answer
`Trust is on`; when it shows **Normal**, choose **Trust** first, then answer the same.

The agent asks for the repository's address, and it may ask for the release tag: answer with
the tag you put into the `uv tool install` line. Then it asks for your yes to its plan: the factory
gateway's home, `~/kirocrew-factory` unless you name another. It says the order of what comes:
first the factory gateway, then the repository check, then the Apps and the setup pull request.
With the plan it may give you this step's `uv tool install` line again and ask for "done": you
ran it already, so answer "done" with your yes. Answer **yes**, or name the home you want.

**You should see:** within 20 minutes of your yes, the factory gateway's dashboard open in your
browser at `http://127.0.0.1:<port>/apps/issue-radar-ee`, and the agent names the gateway's home
and port. Keep what the install prints: on a machine without user services (the services the
system starts for your login, such as systemd's user manager) it says that the factory gateway
does not start again after a reboot, and names the command that starts it.

**Compare:** the port in your browser's address bar with the one `carrier` prints for the home
(`carrier` alone, in your terminal, lists the factory gateways of the machine). On a server,
where you open the dashboard through a tunnel, compare the port after `127.0.0.1:` in the tunnel
command instead.

<details>
<summary>If it went wrong</summary>

- `uv tool install` fails on the fetch, the agent cannot find a "Carrier factory" in its
  skills, or on a Linux machine without user services the install ends with "the factory
  gateway could not be started from this shell": [Install, a new project](../03-new-project/), Step 1, "If it went wrong", has
  each case and its fix.
- After your "done" on a machine without user services, the agent did not see what the install
  printed. In your own terminal, run `carrier check <name>`, then `carrier kiro-key <name>` when
  the check prints `agent_not_ready`, then `carrier open <name>` (the next bullet says what it
  prints). The agent gives you these commands in one message, or only `carrier open <name>`:
  then run `carrier check <name>` yourself before it, and `carrier kiro-key <name>` when the
  check prints `agent_not_ready`. `carrier kiro-key` copies the Kiro API key of your own gateway
  (`~/.kiro/crew/.env`) into the factory gateway and restarts it, and prints no key. When you ran
  `carrier kiro-key`, run `carrier check <name>` once more right after it, before `carrier open`: the agent waits for check
  lines that no longer name `agent_not_ready`, so the lines you paste into the chat are
  those, from after `carrier kiro-key`. When it asks which sign-in you use, answer that your
  own gateway signs in with a Kiro API key, that you ran `carrier kiro-key`, and paste those
  lines. Never paste the link `carrier open` prints.
- On a server the agent cannot open your browser. It gives you `carrier open <name>` to run in
  your own SSH terminal: that prints the sign-in link, then last the tunnel command for your
  laptop. Run the tunnel command on your laptop first, then open the link there.
  - `<name>`: the factory gateway's name, the folder name of its home that `carrier` alone
    lists, for example `kirocrew-factory`.
- Nothing happens for 10 minutes. The chat was still in **Normal**: a card waited for your
  answer, and after 10 minutes with no answer it was declined. Choose **Trust**, then say the
  sentence again.

</details>

## Step 2: Create the factory accounts

> **Your own part.** The factory acts on the code host under accounts of its own: a GitHub App
> each for automation, the triager and the merger, and one for each crew. Only a person signed
> in to GitHub can press GitHub's buttons, so the agent sends you to the page and you press them.

**Do.** The agent names only Step 3's button and says that chat makes the Apps after its
questions: its chat runs on your own gateway, which cannot read the factory gateway's accounts.
You may make them here now, and the configure chat then finds them done; or leave them until it
asks. In the factory gateway's dashboard (`carrier open <name>` in your own terminal opens it), choose the icon **Issue Radar EE** in the left rail, then **Connect a repository**.
There:

1. Type the repository's address and, while the gateway has no account on this code host yet,
   your own token, and connect it. Your own token is the operator token of
   [Before you start](../02-before-you-start/), "The accounts the factory will use", which you
   make on github.com under your avatar > **Settings** > **Developer settings** > **Personal
   access tokens** > **Fine-grained tokens**. Give it Contents: Read-only for now. The
   factory's rules get a tier with a design (T3, T4) only when the repository check of Step 4
   gives the level Start `contracts` or higher, and the agent tells you so; such a tier needs
   Contents: Read and write, because a design is published on its feature branch as you. When
   the token lacks it, **Verify the repository** on the Setup page says "Your token cannot
   publish designs in this repository": open **Fine-grained tokens** again, then this token,
   **Repository permissions**, set Contents to Read and write, save, and verify again. The token
   itself does not change.
2. After **Connect** the dashboard shows its Overview: open the repository's page ("Finish setting
   up this repository") with the Overview's link **Open the repository's app account row**. There,
   choose **Create the 3 Apps on GitHub**. It opens a tab with the
   first App's form. In the tab choose **Continue on github.com**, then **Create GitHub App**,
   then on GitHub's install page **Only select repositories**, **Select repositories**, this
   repository, and **Install**. Back on the repository's page, choose **Continue on GitHub** for
   the next App, and do the same in its tab; then once more for the third App.
3. Choose **Add a crew**, give the crew a name, and choose **Create Crew**. Before the factory
   goes live the crew starts with **Works** off: **Works** is the crew's switch for taking
   issues, and going live turns it on. Then, on the line **Crews**, choose **Create its App on
   GitHub**, and do the same presses for its App.
4. On the repository's page, on the line **Access check**, choose **Check access**: it checks
   each account on the repository, and the configure chat of Step 3 reads its result.

Tell no one "done" here: the configure chat of Step 3 reads the result of **Check access**.

**You should see:** within a minute of each App, the line "<n> of 3 created" counts one more for
the three Apps of the roles (after the third it reads "Created and installed today at <time>"),
and after the crew's App the line **Crews** shows it. Then go on to
[Step 3](#step-3-open-the-configure-chat). The configure chat checks every account with **Check access** before it opens the setup pull
request, and names what is not done.

**Compare:** the Apps on the repository's page with your account's **Settings** >
**Applications** > **Installed GitHub Apps** on github.com: the same four (the three Apps and
the crew's), each installed on this repository only.

<details>
<summary>If it went wrong</summary>

- A line says the App is installed on all repositories. Choose **Change on GitHub** on that line: it
  opens GitHub's install page, where you choose **Only select repositories** and this one.
- The page says a tab with the form for the next App was opened, and that App was not made.
  Choose **Open the form again**: that App's form opens anew. Close the earlier tab.
- GitHub's form says "Name is already taken". App names are unique on all of GitHub, and the
  factory builds each from the start of your login and of the repository's name (a long name is
  cut and ends in four characters of its own), so an App made earlier with the same name, for
  example for another repository of the same name, can hold it. Change the name in GitHub's field, for example add a digit at its
  end, then choose **Create GitHub App**: the gateway uses the name you gave. The next Apps of
  this repository may need the same change.

</details>

## Step 3: Open the configure chat

From here on the work goes on in a chat of the factory gateway, because its agent can read and
change the factory's settings. A button writes that chat's first message for you, and you send
it, so you type nothing yet.

**Do.** In the factory gateway's dashboard, on **Issue Radar EE**, choose **Set the factory up on
an existing repository**: with the repository connected in Step 2, it is at the top right of the
repository's page; without Step 2, under the two choices of Issue Radar EE's first view. The page shows the message it will send in your name ("This message
goes to the factory's agent in your name. Read it, then send it or cancel."), with **Send** and
**Cancel**: read it and choose **Send**. The agent asks which repository: answer with its address.

> The mode button under the message box shows **YOLO** ([the modes](../01-what-it-is/README.md#the-words-of-the-next-pages)).
> It means the agent runs its commands without showing you approval cards. Kiro Crew's own
> safety rules still refuse what they forbid. It is on for every chat of the factory gateway,
> because after setup nobody sits at it, and a card nobody answers would stop a crew. For you
> this means that what you ask in this chat is done without a further question. Changes to the
> gateway's settings are different: the agent writes them out and waits for your yes. Do not
> paste a key or token into this chat.

**You should see:** within 2 minutes of **Send**, a chat titled **Set the factory up on an existing
repository**, and after your answer the agent says that a helper runs the repository check now,
and that its questions come when the check is done. The agent may instead run the check itself
and answer only with its result, within about 15 minutes of your answer.

**Compare:** the chat's title in the dashboard's list of chats with the button you chose.

<details>
<summary>If it went wrong</summary>

- The chat answers `❌ Sign in to Kiro to send a prompt.`. The factory gateway has no Kiro
  sign-in: [Install, a new project](../03-new-project/), Step 2, "If it went wrong", says how it
  gets one.

</details>

## Step 4: Merge the readiness pull requests

The repository check (the readiness check) measures whether an agent can learn what it is about
to change and prove its change from its own copy. When a level is missing, the agent proposes a
plan and, after your yes, opens up to two pull requests: one with the checks, one with the docs
and the readiness report.

**Do.** Read the agent's plan, and answer **yes** or what to leave out. Right after your yes the
agent may say what the work may cost (its time, Kiro credits and CI minutes), and it asks a few
questions for the docs part in one message, each with its advice: for example whether its list
of the repository's areas is right, and who approves larger designs (name a person by their GitHub
login: yourself, when you are the only one). Answer them all in one message; you may accept its advice. When CI is
off for the repository (the box "CI is on and green on the default branch" of
[Before you start](../02-before-you-start/) was not done), the agent names the one workflow it
proposes to switch on and what that costs. Answer **yes, switch on `<the workflow file it
named>`**, and it switches that workflow on; or answer **no**, and CI stays off, its report says
that the level Finish waits on CI, and its pull requests have no checks to wait for. Then read
each pull request it opens, beginning with the lines it marks `(inferred)`. The docs cite your
answers as your own words on the code host, so the agent posts them on the docs pull request as
one comment under your sign-in, quoted as you gave them, ending with the line
`Posted by Carrier Factory for @<your login>, from their words in the chat.`. Read that comment
on the pull request, and correct it there when it is not what you answered. While it works on the docs, the agent may
ask one more question, for example whether to pin the CI jobs to the Node version the docs name
or to change the docs: answer it in one message, or ask for its advice and take it. Before you
merge, look at the docs pull request's base on GitHub: it must be the main branch ("If it went
wrong" says what to do when it is not). Then merge on GitHub, the checks one first, once its
checks are green, and tell the agent "merged". The docs pull request
goes into the main branch and holds the checks commits until the checks one merges; then the
agent brings the main branch into it (or moves it onto the main branch), and its checks run
again. When they are green, merge it and tell the agent "merged" again: it waits for that before
its setup questions (Step 5).

**You should see:** within the time the agent named for the check, at most 3 hours (about 2.5
hours in the one measured run), its report with the two levels, for example "Start: map ->
contracts; Finish: change and verify", and the links of its pull requests. When CI is on, each
pull request's checks end green before you merge it, within the time a run of the repository's
CI on the main branch takes (the **Actions** tab shows it). A level may stay below what the plan
aimed at, for example Finish "Not ready" when the committed report itself makes the agent's own
run of the fast check fail, while the pull request's checks are green: the agent then names it in
the docs pull request as a finding for you to fix later, and you merge as above.

**Compare:** the levels the agent names with the summary of the readiness report in the docs pull
request: `docs/agent-readiness.md`, or `contributing/agent-readiness.md` when the repository's
`docs/` folder is published, as its user manual.

<details>
<summary>If it went wrong</summary>

- A check of a pull request stays red. Do not merge it: the agent reads the whole diff and the
  red job, says which cause it found, and pushes the fix to the same pull request.
- The red check is about the readiness report's own files (`agent-readiness.md` or
  `agent-readiness-results/`). For a style check the agent fixes their form itself and pushes;
  it asks you only when the check bans a name or a host in them. If it asks what to do about a
  style check anyway (fix them, or leave them out of the check), answer that it fixes them and
  checks again. It may also say that the docs test missed its bar (for example 12 of 15 where 13
  are needed) and offer to close the gaps in the same round.
- The agent asks you to merge a pull request that GitHub still shows as **Draft** ("Mark this pull
  request as ready when you want reviews.", the merge refused). The agent opens its pull requests
  as drafts and marks each ready once its last commit is in and green, before it asks you to
  merge it; for the docs one that is after its closing check. Ask
  the agent to mark the pull request ready, or press **Ready for review** yourself, before you
  merge it.
- The docs pull request shows no checks, and on GitHub its base is the checks pull request's
  branch, not the main branch. Ask the agent to move it onto the main branch before you merge the
  checks one: merged while the docs one still sits on its branch, the checks one can close it.

</details>

## Step 5: Answer the setup questions

The agent writes the factory's rules only once it has these answers, all in one message from
you.

**Do.** Answer its question list in one message: who counts as a person (the GitHub logins whose
approval counts, yours first), what the factory merges alone (nothing, fixes T1, or fixes and
small additions T1 and T2), what the factory takes (by default only issues you label `factory`),
which files only a person changes (the gate paths: the agent proposes them; answer **yes** or add paths), for
tiers with a design (T3 and T4) who approves designs, and the two review models: two from
different families, both in your Kiro plan. The agent may name its two and ask for your yes, or
ask you to name two or let it pick; when you do not know your plan's models, say "you pick",
or first ask the agent to list them (it reads them with `kiro-cli chat --list-models`) and then
answer the whole list. On a private repository of GitHub
Free it also asks whether you accept that a workflow file of a branch can read the factory's key.

The list differs from run to run: the agent may add questions of its own, for example whether a
review lens such as the public API lens stays on, whether a job such as `smoke` must pass before
a merge, or which merge method the repository uses (merge commits, squash or rebase; answer what
**Settings** > **General** > **Pull Requests** allows). For a question this page does not name,
answer what you know, or take the advice it gives with the question; "you decide" is an answer
too. Answer every question in the same one message.
After your answers the agent may ask you to press **Check access** on the repository's
line **Access check** (Step 2, item 4, if you made the accounts there; else it first sends you through Step 2) and to write "done": press it and write "done", or answer
that it passed. On a private repository of GitHub Free the agent may also say with its questions that nothing
merges alone, because GitHub Free has no rulesets, and name its ways out, which
[Step 7](#step-7-say-yes-to-go-live)'s "If it went wrong" lists too: answer the one you choose in
the same message.

The same message asks for the Kiro API key for the checks, which you store yourself, never in
the chat: on github.com a secret `KIRO_API_KEY` of the repository (**Settings** > **Secrets and
variables** > **Actions**) or, where your GitHub plan has environments, a secret of the environment
`factory`, which you make there first (**Settings** > **Environments**), as you chose in the box "On GitHub: you decided about the risk to the key" of
[Before you start](../02-before-you-start/). When the agent's question names one of the two places,
store the key there; when it names none, store it where you chose in that box. Store it, and say in your answer that it is stored.

**You should see:** within 15 minutes, the agent's plan for the setup pull request (14 minutes in
the first GitHub run, where a helper built the setup branch first), or within a minute the one
question you left out.

**Compare:** the logins the agent repeats with your login on github.com; when its plan repeats
none, compare `humans` in the setup pull request's `factory.yml` (Step 6) instead.

<details>
<summary>If it went wrong</summary>

- The agent asks a question again. It found no answer to it in your message: answer that one.

</details>

## Step 6: Merge the setup pull request

> **Your own part.** The setup pull request holds the factory's rules: `factory.yml`, the
> factory's files in `.kcfactory/` (its own scripts and texts, copied from the factory's
> release), its workflow, the pull request template and the part of `AGENTS.md` that the crews
> read. It changes the gate paths, so a person merges it.

**Do.** Answer **yes** when the agent asks to open it. Read it on GitHub: its description starts
with your answer to "What merges alone" and holds the full tier texts. When its checks are green,
another person in `humans` approves it and you merge it; when you are the only one, merge it
without an approval (see "If it went wrong"), and tell the agent "merged": it writes the go-live
plan of Step 7 after that. When an AI review blocks, the agent fixes the pull request and pushes;
when it says nothing for 15 minutes while a check is red, ask it "Check the reviews now".

**You should see:** within 30 minutes of your yes, the pull request's link in the chat, and its
checks green on GitHub before you merge, within 60 minutes of your yes (49 minutes to the merge in
the first GitHub run of this page, where the first review blocked and the agent fixed it). Each
review round that blocks adds its own wait: with three blocking rounds it took 2 hours in another
run.

**Compare:** the tiers its description names with your answer to "What merges alone". After the
merge, `factory.yml` is at the root of the main branch on GitHub.

<details>
<summary>If it went wrong</summary>

- An AI review blocks on code of the package: the factory's own release, whose files the setup
  pull request copies into `.kcfactory/`. The agent fixes it in the package with a test and
  pushes, for at most three review rounds; a real security, crash or data-loss finding it fixes
  even after that. It proposes an override (a line from a person in `humans` that releases a
  review's finding) for the GitHub Free key risk you accepted in writing, and, after the third
  round, for each finding still open: the agent gives you each line; post it as a comment on the
  pull request. When the agent, before its third round, asks how to go on rather than fixing,
  answer that it fixes the finding in the package and pushes.
- With one person in `humans` GitHub does not let you approve your own pull request. Merge it
  with the pull request's merge button: the main branch's rule comes in Step 7. If the
  repository already has a rule of its own that needs an approval, merge it past that rule as
  the repository's admin (GitHub's bypass: a person the rule lets through merges without its
  approval).

</details>

## Step 7: Say yes to go live

Going live turns the factory on for this repository: whose approval counts, the merger, the
triager and the crew, in one plan. Before it runs, the agent sets the main branch's rule with your
sign-in and reads it back (with the main branch left unprotected: the environment `factory`'s
rule).

**Do.** Read the plan the gateway writes into the chat as a message of its own, and the line
above it that names the rule it sets: the main branch's, or, when you accepted that the main
branch stays unprotected, the branch rule of the environment `factory`. Answer **yes**, or say
what is wrong. Where the key is a secret of the environment `factory`, the agent then reads the
repository's own secrets with your sign-in before the crews start. When `KIRO_API_KEY` is also a
repository secret (**Settings** > **Secrets and variables** > **Actions**, "Repository
secrets"), any branch's workflow file can read that copy, whatever the environment lets in: the
agent asks you to delete it there and keep the environment's, and asks whether that key was ever
used outside the factory's checks. When it was, or you do not know, revoke that key where you
made it (https://app.kiro.dev, your account page, **API Keys**: the box "A Kiro API key for the checks" of
[Before you start](../02-before-you-start/)), make a new one, and set it in the environment
`factory` only (**Settings** > **Environments** > `factory`). When the agent cannot read the list,
it asks you to look under "Repository secrets" and say whether `KIRO_API_KEY` stands there. The
crews stay paused until the agent has read a list with no repository copy, or you said there is
none. When the whole plan is longer than the gateway shows in a chat, the agent says so
and splits it in two, the crew's part (unpaused, its scope and model) last, and it may shorten the
crew's extra prompt to fit: answer each with yes.

**You should see:** within 30 minutes of your yes (27 in the run of
[Install, a new project](../03-new-project/)), the agent says the rule is set, the plan ran, and
the repository's block reads **Set up and working**: its title once every line is done and a
crew can take issues.

![The Setup page after go-live: every line of the repository's block green](setup-green.png)
<!-- picture: 2 setup-green, github, trial p04r-20261214, bundle 71cd3632a7aaeb8c3b2f42598e0f11c09193fe4a -->

**Compare:** **Settings** > **Rules** > **Rulesets** on github.com: a ruleset on the main branch
with "Require a pull request before merging" and "Block force pushes". With the main branch left
unprotected: **Settings** > **Environments** > `factory` instead, whose deployment branches name
only the main branch.

<details>
<summary>If it went wrong</summary>

- The agent says `proposal_expired` or `yes_not_next`. The plan waited more than 30 minutes, or
  another message came between the plan and your yes: answer the new plan it asks.
- GitHub answers "Upgrade to GitHub Pro or make this repository public". A private repository of
  GitHub Free has no rulesets. The agent names four ways out; choose one and answer it:
  - make the repository public, get GitHub Pro on your account, or move the repository to an
    organization (a paid plan for a private one): do it, then tell the agent "done", and it sets
    the rule;
  - or accept in writing that the main branch stays unprotected: say "I accept that the main
    branch stays unprotected". Nothing on GitHub then stops a direct push: the merger's check and
    the crews' instructions are the only gates, and you merge your own pull requests with the
    merge button.

</details>

## Step 8: Watch the first issue merge

The agent opens one small test issue with the label `factory`. The triager gives it a tier, a
crew opens a pull request, the checks and both reviews run, and the merger merges it or waits
for your approval.

**Do.** Wait for the agent's report of each stage; when the chat stays silent, follow the issue
and its pull request on GitHub. Before it files the issue, the agent may say
that its helper found no small bug to test with, and offer choices, such as searching further
(with what that costs) or a case the triager would give no tier: answer with the choice it
advises. A crew may ask on the issue a question its text leaves open, for example whether to fix
the code or the docs line, with its recommendation; the issue then carries `crew: needs human`.
The agent may pass it on with choices: answer with one of them, and the agent posts your answer
on the issue under your sign-in, with the line
`Posted by Carrier Factory for @<your login>, from their words in the chat.`, and takes `crew: needs human` off. When the chat has said nothing of it
for 10 minutes, answer the crew's question yourself as a comment on the issue, where the crew asked it: the
crew reads your answer there. When the pull request waits for you, read it on GitHub and approve it.

**You should see:** within about an hour, the issue closed by its merged pull request on the
Issue Radar EE page, and the agent's report with each stage and its time when it writes one: choose **Issues**, then
the filter **Closed** (the
list opens on **Open**, which then reads "No open issues"), and the issue reads "Closed".

![Issue Radar with the test issue merged](radar-merged.png)
<!-- picture: 2 radar-merged, github, trial p04r-20261214, bundle 71cd3632a7aaeb8c3b2f42598e0f11c09193fe4a -->

**Compare:** on that list choose the issue: its page in Issue Radar EE reads "Closed", while its
blocks **DATES** and **DEPENDENCIES** may still show what was read before the merge. GitHub's page
is the one to compare: there the issue's pull request shows **Merged**, by the merger's App
(`<...>-merger[bot]`), and the issue **Closed**. An address of a closed
issue (`#/issues/<n>`) shows "No issue #<n> is in this list of the repository" while the list
shows **Open**: choose **Closed** first.

<details>
<summary>If it went wrong</summary>

- The issue gets no tier. The triager is off: open the repository's **Merging and triage**
  block on the repository's page, and tick **Triages here** when it is not ticked.
- The issue gets no tier but `crew: needs human`, and the triager comments that the code already
  does what the issue or the docs say. The agent's test issue asked for nothing that is missing:
  the agent says so and offers to close it and find a real small bug for a new one. Answer with
  that option; the hour of this step starts again with the new issue.
- The pull request waits after your approval. The merger runs every few minutes: wait for its
  next note on the pull request.

</details>

## What you have now

- A factory gateway on your machine, with a crew, a triager and a merger for this repository.
- The repository's rules in `factory.yml`, merged by you.
- One issue that went from open to merged through the factory.

```mermaid
flowchart LR
  I["Issue with the label factory"] --> T["Triager: tier"] --> C["Crew: pull request"] --> K["Checks and reviews"] --> A{"Tier asks for a person?"}
  A -->|yes| Y["You approve"] --> M["Merger merges"]
  A -->|no| M
```
