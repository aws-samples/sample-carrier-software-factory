# The guide: pages a person can follow alone, from install through every operation

- Status: proposed on 2026-11-22. Not accepted yet. Its steps are filed as issues (#267, #324
  and the issues of the other pages); a *step* of this design is one merge request that builds a
  part of the guide. On `beta/v0.2` are the front page `docs/guide/README.md`, `TEMPLATE.md` and
  pages 1, 2 and 7; the other eight pages are stubs.
- Short design (T3). A *tier* is the size class the factory gives a piece of work, T1 to T5; T3
  is a change in behaviour, which starts from a design. Part of #249.
- What it is about. *Kiro Crew* is the product a factory runs on: a program on the person's
  machine in which agents work. An *agent* is a program that acts through a chat: it runs
  commands and reads and writes files. A *factory* is what this project ships: agents that take
  the issues of a repository, open merge requests for them and merge the ones that passed. The
  *guide* is the set of pages this design plans: text for the person who runs a factory, not
  for an agent. A *page* is one file of the guide, about one thing the person wants to do; a
  step of a page is one numbered thing the person does there.
- This design plans the guide. It writes no page. Each page is built in one step by a crew (an
  agent of the factory that takes an issue and opens a merge request) from this text. Step 1
  also builds what the pages share, and step 12 adds to page 8.
- Builds on `docs/designs/factory-lifecycle.md` (the operations, which are the things a person
  asks of a factory: install, move, upgrade and so on), `docs/designs/lifecycle-stand.md`
  (the machines the operations are tried on) and `docs/designs/release-and-update.md`.
- The model for a page is the AI Software Factory Workshop, a hands-on course of Kiro Crew
  whose pages a person follows alone (ref 14).
- Code read on `origin/beta/v0.2` at `b65dc565`. The file and line facts are in "Code
  references"; the text points at them as (ref 3).
- Each of the project's words is explained in one line where it first appears. "Terms" has them
  all in one place.

## Summary

The person has the installer bundle, which is the one zip a factory is installed from, and wants
to run a factory without reading the instructions written for the agent.

What the person does:

1. The person unpacks the installer bundle and opens `README.md`. Its first lines link to the
   guide, the folder `docs/guide/`.
2. The person opens the page for what they want: install, a day of work, move, add, upgrade,
   stop, remove, or a problem.
3. The person follows the page's numbered steps. Each step gives the exact sentence to say to
   the agent, or the exact command or click, then what they should see and how long it takes.
4. Where a step is the person's own part (a sign-in, a secret typed on a page, an approval, a
   command in their own terminal), the page marks it and says the agent never does it.
5. When a step goes wrong, the person reads "If it went wrong" under that step.
6. The person reaches the page's last section, "What you have now".

What the person ends up with:

- Eleven pages in plain Markdown that the code host (GitLab or GitHub) renders, and that read
  the same in the unpacked bundle with no network, except the diagrams, which only the code
  host draws.
- Every picture on a page was taken from a real run of a factory on test machines, and the
  page names that run.
- Every page was followed once, before it merged, by a fresh agent that had only the page.
- A renamed command or a changed sentence fails a test in this repository, not the person.

```mermaid
sequenceDiagram
  actor P as The person
  participant G as Guide page
  participant A as Agent
  participant F as Factory
  P->>G: open the page for the operation
  G->>P: step N, the sentence to say
  P->>A: say the sentence
  A->>F: do the agent's part
  A->>P: hand over the person's own part
  P->>F: sign in, type a secret, approve
  P->>G: compare with You should see
  G->>P: What you have now
```

## Motivation

### What is there today

- `README.md` gives two sentences to say to an agent and one line for trouble (ref 1).
- The skill texts, which are the instruction files the agent reads for each operation
  (`skills/kirocrew-factory/*.md`), say what the agent does. They are written to the agent:
  "you run", "never ask" (ref 2).
- Nothing is written to the person.

### What goes wrong for the person

- **The person does not know their own part.** A factory runs in a *gateway*: one running copy
  of Kiro Crew on a machine, with pages in the browser, its *dashboard*. In the last two days'
  runs on the stand, which is the set of test machines the operations are tried on, a person
  had to do these things by hand, and no text addressed to the person lists them (ref 11):
  1. sign in to Kiro, the service whose models the agents run on, on each new machine;
  2. type two secrets on pages of the dashboard: the secret of the merger, which is the part of
     the factory that merges, and their own token for the code host;
  3. open a tunnel, which is an SSH connection that brings a server's dashboard to the laptop's
     browser, and print the sign-in link in their own terminal;
  4. set the code host's rule for who may push to the main branch, and store the keys the code
     host's automatic checks need;
  5. approve the merge requests the factory will not merge alone.
- **A new project stops in the middle.** The start of a new project stopped at step 8 of twelve
  after 29 minutes, when the agent needed programs the machine did not have. Before that, at
  steps 3 and 6, the agent could not read the code host or connect the repository to the
  gateway by itself, and asked the person to. By the decision on #251 those commands were the
  person's (ref 12); step 5 of `agent-operates-gateway.md` (#295) gives them to the chat, after
  the person's yes. The person learns each of these only when the agent asks.
- **The person cannot tell a normal wait from a failure.** A test issue goes from open to merged
  in 5 to 9 minutes in those runs, a move waits 15 to 30 minutes on its test issue, and a second
  install leaves the gateway silent for about 50 seconds (ref 11). No text says so.
- **The person reads the agent's text instead.** It is long (the go-live file alone has 1103
  lines, ref 2), it names files and checks, and it says nothing about what the screen shows.

## Goals

- A person who never saw the code can install the factory, work with it for a day and run every
  operation the factory has by following pages, alone.
- Every page has the same form, so a crew can write the next page from the form and the
  operation's skill text.
- Pictures come from real runs and are named, so a picture can be taken again when a screen
  changes.
- A page merges only after a fresh agent followed it to its end without help.
- The sentences and commands on a page cannot drift from the skill texts and `install.sh`,
  the installer's script, without a test failing.

## Non-goals

- **A hosted site, a search, a version switch.** The guide is files in the repository.
- **Translations.** English only.
- **A guide for the agent.** The skill texts stay the agent's instructions. The guide never
  copies them and never replaces them.
- **Onboarding a busy repository** through a mirror, which is a copy of the repository the
  factory is tried on first (`skills/kirocrew-factory/onboard.md`). The
  page for an existing repository covers a new or quiet one, and says in one line that the
  agent chooses the mirror path for a busy one.
- **A factory from an older installer** that still runs in the person's everyday Kiro Crew
  (`go-live.md`, "If a factory is already installed"). No page.
- **A factory in the person's AWS account.** The pages cover this machine and a server reached
  over SSH.
- **Writing the factory's rules by hand**: the file `factory.yml` at the root of the
  repository, field by field. `factory/schema.md` is that
  reference; the guide links to it.
- **The notice that a new version is out**, until its steps of `release-and-update.md` are
  built. The upgrade page first describes the sentence only (step 12 adds the notice).
- **Changing what the factory does.** A page describes the factory as it is. Where a run showed
  a gap, the page says what the person does about it and names the issue.

## Terms

| Term | What it is |
|---|---|
| **Factory** | What this project ships: agents that take the issues of one repository, open merge requests for them and merge the ones that passed |
| **The person** | Whoever runs a factory and reads the guide |
| **The owner** | The person who owns this project and accepts its designs |
| **Kiro Crew** | The product a factory runs on: a program on the person's machine in which agents work |
| **Kiro sign-in** | The login to Kiro, the service whose models the agents run on. Each machine needs one |
| **Agent** | A program in Kiro Crew that acts through a chat: it runs commands and reads and writes files |
| **Sandbox** | The closed environment Kiro Crew runs an agent's commands in. It keeps an agent away from sign-ins and secrets |
| **Gateway** | One running copy of Kiro Crew on a machine, with a folder of its own (its *home*) and a port |
| **Dashboard** | A gateway's pages in the browser |
| **Own gateway** | The person's everyday gateway. The person talks to its agent. No factory runs in it |
| **Factory gateway** | A gateway only for the factory. The crews, the triager and the merger run in it |
| **First factory gateway, added gateway** | With two factory gateways on one repository: the first triages and merges; the added one runs crews only |
| **Crew** | An agent of the factory that takes an issue, writes the change and opens a merge request under an account of its own |
| **Triager** | The part of the factory that reads a new issue and gives it a tier |
| **Merger** | The part of the factory that merges a merge request once its checks and approvals are there. It acts under an account of its own, with a secret only the person types |
| **Tier** | The size class of an issue, T1 to T5, set as a label. It decides which checks a merge request needs and whether a person must approve it |
| **Rules** | The file `factory.yml` at the root of the repository: the tiers, their checks and whose approval counts |
| **`crew: needs human`** | The label a crew puts on work that waits for a person |
| **Code host** | Where the repository, its issues and its merge requests live: GitLab or GitHub |
| **Merge request** | A proposed change on the code host. GitHub calls it a pull request |
| **Installer bundle** | The one zip a factory is installed and upgraded from. `tools/build_bundle.py` builds it |
| **`install.sh`** | The installer's script in the bundle. `install.sh factory` makes a factory gateway; `install.sh check` tests one |
| **`ee-config`** | A factory gateway's command-line tool for its settings |
| **`ee-gateway`** | The factory gateway's door: a command only a chat of that gateway can use (`agent-operates-gateway.md`). `repo` reads the code host and `plan` shows what would change; `propose` and `run` make a change after the person's yes in the chat |
| **Skill** | A set of instruction files for the agent. The bundle has two: `kirocrew-factory` and `repo-readiness`, which checks whether an agent can work in a repository and brings it there |
| **Skill text** | One instruction file of the `kirocrew-factory` skill, one per operation, in `skills/kirocrew-factory/` |
| **Operation** | One thing a person asks of a factory. The trials name them `A` (make a factory gateway), `1` (start a new project), `2` (an existing repository), `B` (upgrade), `C` (add a gateway), `move` and `D` (remove) |
| **Skeleton** | The first merge request of a new project: an empty product that installs, builds and tests |
| **Mirror** | A copy of a busy repository on which the factory is tried before it touches the real one |
| **Issue Radar EE** | The Kiro Crew app the factory runs in. Its pages in the dashboard are Issue Radar, Setup and Overview |
| **Setup page** | The page Settings, row "Setup". It shows each account and key and whether it works |
| **Issue Radar** | The page that lists the repository's issues and what each crew does with them |
| **Factory Costs** | The page of the dashboard that shows what each issue cost |
| **Digest** | A daily message that says what the factory did and what waits for the person |
| **Stop, Hard stop, Resume** | Three controls of a factory gateway. Stop: nothing new starts. Hard stop: Stop, and what is running is ended at once. Resume: everything is as before Stop |
| **Tunnel** | An SSH connection that brings a server's dashboard to the browser on the laptop |
| **The stand** | The test machines and the test code hosts the operations are tried on (`docs/designs/lifecycle-stand.md`) |
| **Operator** | The person or agent that starts trials and walks on the stand, outside a sandbox |
| **Trial** | One live run of one operation on the stand |
| **Tester** | The agent that plays the person in a trial |
| **Brief** | The text the operator gives a tester or a walker: what to do and what to report. The tester's is `tester.md`, the walker's is `walker.md` |
| **Report** (of a trial) | The file a trial leaves for people: what was done, the verdict, and a section "Pictures" |
| **The trial's scripts** | `trial-repo.sh` makes and deletes the trial's repository, `trial-server.sh` its server, `trial-person.sh` does what only the person does (an approval, a key of the code host's checks), `trial-clean.sh` removes everything a trial made |
| **Bare machine** | A machine of the stand with nothing of Kiro Crew or the factory on it |
| **Clean stand** | The stand as a page's "Before you start" asks for it, and nothing more |
| **`it#k4`** | The check of a trial that fails the run when a picture of its operation is missing |
| **Run folder** | The folder one trial writes: its log, its verdict and its pictures |
| **Trial id** | The name of one trial, which is also the name of its run folder |
| **Region** | A named part of a dashboard page, kept as a selector in `browser_pages.py` |
| **Picture** | A screenshot of one page, or of one region of it, at one moment of a trial, saved under a fixed name by `trial-browser.py`, the trial's browser tool (ref 6) |
| **The trial's list** | `checks/pictures.py`: for each operation, each picture's name, what it shows and its moment (ref 5) |
| **Fixtures harness** | `ui/shots`: a tool that draws a page of the dashboard from test data, with no gateway behind it |
| **The workshop** | The AI Software Factory Workshop, a hands-on course of Kiro Crew; the model for a page |
| **Directive** | A line of the workshop's pages, such as `::::expand`, that only the workshop's own site turns into a block |
| **Front page** | `docs/guide/README.md`: the list of the pages |
| **Start chat** | The chat of a factory gateway that the button **New product on the factory** opens. Its agent starts a new project |
| **Guide page** (page) | One folder of the guide: a `README.md` and the pictures it shows |
| **Reading page** | A page that asks the person to do nothing on a factory: pages 1 and 2 |
| **Stub** | A page folder that holds only a title and the line "This page is not written yet" |
| **Step** (of a page) | One numbered heading of a page: one thing the person does and what they see |
| **Step** (of this design) | One merge request that builds a part of the guide. The section "Steps" lists them |
| **The person's own part** | What only the person does and an agent never does: a sign-in, a secret typed on a page, an approval, a command in their own terminal |
| **Phrase** | A sentence a page tells the person to say to an agent |
| **Slot** | A place in a phrase or a command the person fills in, written in angle brackets: `<zip>` |
| **`held-by` line** | A comment line above a phrase or a command on a page. It names the file that must have the same phrase or command |
| **Source line** | A comment line under a picture on a page. It names the operation, the picture's name, the code host, the trial id and the bundle's commit |
| **Walk** | The check of one page before it merges: a fresh agent, the *walker*, has only the page and a clean stand, follows the page as the person, and must reach "What you have now" |
| **Walker** | The agent that plays the person in a walk |
| **Reading walk** | The walk of a reading page: the walker answers questions from the page alone |
| **Walk report** | The file a walk leaves: five first lines, the last of which says how far it got, then one row per step |
| **Verdict** (of a row) | The last cell of a step's row in a walk report: `ok`, `recovered`, `stumbled`, `helped`, or `-` for a step not walked (section 6) |
| **Stumble** (`stumbled`) | A step at which one of the six things of section 6 happened, such as an unannounced question or a wait longer than twice the time the page names. The walker writes it in the step's row, says which of the six and what it saw, and goes on after the operator's answer. It fails the walk unless the row is written in the owner's form (item 7 of section 6) |
| **Helped** (`helped`) | A step at which the operator did for the walker something the page gives the person to do. It fails the walk unless the row is written in the owner's form (item 7 of section 6) |
| **Do-hash** | A sha256 over a page's step headings, phrases and commands. A walk report carries the Do-hash of the text it walked |
| **The check tool** | `tools/guide_check.py`: it checks one page's form (`page`), copies pictures (`take`), lists pictures to compare (`pictures`) and checks a walk report (`walk`) |
| **Text test** | A test that reads files of this repository and fails when two of them disagree. It starts no gateway |
| **The frame** | Everything the pages share: the folder, the template, the stubs, the check tool, the text test, the walker's brief |

## Design

One example runs through this section. The person has a laptop with Kiro Crew, the installer
bundle unpacked into `~/kirocrew-factory-bundle`, and an empty repository `acme/shop` on GitLab.
They want a new product built by a factory, so they follow page 3, "Install, a new project".
The names `acme/shop` and `~/kirocrew-factory-bundle` are example values.

### 1. Where the guide lives and how it reaches the person

The guide is the folder `docs/guide/` of this repository.

- `docs/guide/README.md` is the front page: one line per page, in the order of section 2.
- Each page is a folder, `docs/guide/NN-name/`, with a `README.md` and its pictures beside it.
  Both code hosts show a folder's `README.md` when the folder is opened, so a link to the
  folder opens the page.
- `README.md` at the root of the repository starts with a link to `docs/guide/README.md`.

How it reaches the person:

1. A crew merges a page into the default branch.
2. `tools/build_bundle.py` builds the installer bundle from every file of the commit except
   three folders, none of which is `docs/` (ref 3). So the guide is in the bundle. The builder
   changes in one thing only: it leaves out the run pictures and the walk reports (section 5).
3. The person unpacks the bundle and opens `README.md`, or opens the repository on the code
   host. Both show the same link.
4. In the unpacked bundle the pages are files: an editor's Markdown preview shows the text and
   the pictures with no network. The code host also draws the diagrams.

```mermaid
flowchart LR
  R["Repository, docs/guide/"] -->|build_bundle.py| B["Installer bundle, a zip"]
  B -->|the person unpacks it| L[Folder on the laptop]
  R -->|rendered by| H["Code host, in the browser"]
  L --> M["README.md, first lines"]
  H --> M
  M -->|link| F["docs/guide/README.md, the front page"]
  F -->|link| P["One page, NN-name/README.md with its pictures"]
```

Because the bundle ships to the person, the guide is held by the rule that nothing shipped
names internal tools or hosts (ref 4).

### 2. The pages

Eleven pages, the ones #249 lists, in the order a person meets them. For each: its promise in
one sentence, where the person works, what must be true before, the skill texts and operations
it covers, its steps in order, and its pictures by name.

A picture is named `<operation> <name>`, with the operation's letter from "Terms". A name
marked *new* is not in the trial's list today (ref 5); the page's step adds it there.

The steps below are the outline a crew starts from. A crew may split a step or join two, but
keeps the order and never moves a step of the person's own part to the agent. *(own)* marks a
step of the person's own part.

**01-what-it-is. What the factory is.**
- Promise: after this page the person can say who does what in a factory and what each tier
  means for them.
- Work in: nothing; it is a reading page. Before you start: nothing.
- Covers: no operation. The words of `skills/kirocrew-factory/SKILL.md` and the tiers of
  `factory/schema.md`.
- Sections: who is who (the person, the own gateway, the factory gateway, the crews, the
  triager, the merger, the code host), in one diagram; the way of one issue from open to
  merged, as a numbered list; T1 to T5, each with "merges alone" or "waits for you".
- Pictures: none.

**02-before-you-start. Before you start.**
- Promise: the person knows what they need and how long each part takes, before they spend an
  hour.
- Work in: nothing; it is a reading page with check boxes. Before you start: nothing.
- Covers: `setup.md` sections 1, 2, 5 and 6 (the machine, Kiro Crew and its version, the Kiro
  sign-in, the machines that run the code host's checks), `go-live.md` step 1 (the accounts the
  factory acts under and the rights each needs).
- Sections: the machine; Kiro Crew; the code host and the person's rights on it; the accounts
  the factory will use; the time each install takes.
- Pictures: none.

**03-new-project. Install, a new project.**
- Promise: from an empty repository to the first issue of the product merged by the factory.
- Work in: the own gateway's chat, the factory gateway's dashboard, the code host and the
  person's own terminal. Before you start: page 2 is checked, and the repository exists with
  one first commit.
- Covers: operations `A` and `1`; `setup.md` sections 1 to 4, `start.md`, the steps of
  `go-live.md` a start runs.
- Steps:
  1. Ask the own gateway's agent for a factory gateway. The agent installs it and opens its
     dashboard in the person's browser.
  2. Look at the new gateway's Setup page.
  3. Open the start chat with the button **New product on the factory**.
  4. Answer the agent's questions in one message: the product, who uses it, the stack and
     whose approval counts (ref 7), and the repository's address, which #251 adds to the
     questions (ref 12).
  5. *(own)* Create the factory's accounts on the page the agent opens, and type each key into
     its field. The accounts come before the read (#295).
  6. The chat reads the code host itself, with `ee-gateway repo`; the person runs no command
     (#295, `agent-operates-gateway.md` step 5).
  7. *(own)* Read the plan the chat shows (`ee-gateway plan`) and answer yes in the chat; the
     chat then connects the repository with `ee-gateway run` (#295).
  8. *(own)* Set the code host's rule for the main branch and make the labels, from the
     agent's checklist. No account of the factory may change that rule.
  9. *(own)* Install the programs the chosen stack needs, from the agent's list. The agent
     downloads no programs by itself (ref 12).
  10. *(own)* Approve the skeleton merge request and merge it.
  11. *(own)* Store the three keys the code host's checks need, then approve the merge request
      with the factory's rules and merge it.
  12. *(own)* Type the merger's secret; the agent then switches the triager and the merger on.
  13. Design the first version of the product with the agent, and hand it over.
  14. Watch the first issue of that design go from open to merged.
- Pictures: `A factory-setup`, `1 start-button`, `1 start-chat`, `1 start-accounts` *new*,
  `1 start-skeleton-mr` *new*, `1 start-rules-mr` *new*, `1 setup-green` *new for 1*,
  `1 radar-merged` *new for 1*, `1 mr-reviews` *new for 1*.

What sits where before and after page 3:

```mermaid
flowchart LR
  subgraph B3["Before"]
    L1["Laptop: own gateway"]
    H1["Code host: the repository with one commit, the person's account"]
  end
  subgraph A3["After"]
    L2["Laptop: own gateway, and the factory gateway with crews, triager and merger"]
    H2["Code host: the repository with the factory's rules, and one account each for the crews, the triager and the merger"]
  end
  L1 -->|"the agent installs the factory gateway from the bundle"| L2
  H1 -->|"the person creates the accounts and approves two merge requests"| H2
```

**04-existing-repository. Install, an existing repository.**
- Promise: a repository that has code gets its factory, and one small issue goes from open to
  merged.
- Work in: the own gateway's chat in the repository's folder, the code host, the factory
  gateway's dashboard. Before you start: page 2 is checked.
- Covers: operations `A` and `2`; the `repo-readiness` skill (assess, then prepare), `setup.md`,
  `configure.md`, `go-live.md`. The first phrase is the one of `README.md` (ref 1). The page says
  in one line that for a busy repository the agent proposes the mirror path, which the guide
  does not cover.
- Steps:
  1. Say the phrase of `README.md`. The agent checks the repository and shows what is missing.
  2. Accept the plan, and approve the merge requests that prepare the repository.
  3. Look at the new factory gateway's Setup page.
  4. *(own)* Create the factory's accounts and type each key into its field.
  5. Answer the agent's questions about the rules.
  6. *(own)* Set the code host's rule for the main branch and store the keys of its checks.
  7. *(own)* Approve the merge request with the factory's rules and merge it.
  8. *(own)* Type the merger's secret.
  9. File one small issue and watch it go from open to merged.
- Pictures: `A factory-setup`, `2 setup-green`, `2 radar-in-work`, `2 radar-merged`,
  `2 mr-reviews`, `2 rules-mr` *new*.

What sits where before and after page 4:

```mermaid
flowchart LR
  subgraph B4["Before"]
    L1["Laptop: own gateway, and a checkout of the repository"]
    H1["Code host: the repository with its code, issues and history, the person's account"]
  end
  subgraph A4["After"]
    L2["Laptop: own gateway, and the factory gateway with crews, triager and merger"]
    H2["Code host: the same repository, prepared for agents, with the factory's rules, and one account each for the crews, the triager and the merger"]
  end
  L1 -->|"the agent installs the factory gateway from the bundle"| L2
  H1 -->|"merge requests that prepare the repository, then one with the factory's rules, each approved by the person"| H2
  H1 -->|"the person creates the accounts"| H2
```

**05-a-day. A day with the factory.**
- Promise: the person knows how to hand the factory work, what merges by itself, what waits for
  them and where that shows, and what it cost.
- Work in: the code host and the factory gateway's dashboard. Before you start: page 3 or
  page 4 reached its end.
- Covers: no operation. `go-live.md` steps 7, 7b, 8 and 11 as the person sees them: the
  triager's comment, a design written in a chat, Factory Costs, the digest.
- Steps:
  1. File an issue.
  2. Read the triager's comment and the tier it set.
  3. Watch a small issue merge with nobody involved.
  4. *(own)* Approve a merge request that waits for a person.
  5. Answer a crew that labelled an issue `crew: needs human`.
  6. Read what the day cost on Factory Costs.
- Pictures: `2 radar-in-work`, `2 mr-reviews`, `2 needs-you` *new*, `2 costs` *new*.

The states of one issue that page 5 walks through:

```mermaid
stateDiagram-v2
  [*] --> Open: the person files the issue
  Open --> Sorted: the triager sets its tier
  Sorted --> InWork: a crew takes it
  InWork --> NeedsYou: the crew asks, with the label crew needs human
  NeedsYou --> InWork: the person answers and removes the label
  InWork --> Checked: the crew's merge request passed its checks
  Checked --> Merged: a small tier, the merger merges alone
  Checked --> WaitsForYou: a higher tier, the merger waits
  WaitsForYou --> Merged: the person approves, the merger merges
  Merged --> [*]
```

**06-move. Move the factory gateway to a server.**
- Promise: the factory runs on a machine that is always on, and nothing of it is left on the
  laptop.
- Work in: the own gateway's chat, the person's own terminal, the new gateway's dashboard.
  Before you start: a running factory, no work half done, SSH to the server.
- Covers: operation `move`; `gateways.md`, the sections "Move, step by step", "The quiet check"
  (which finds work half done) and "Going back".
- Replaced in part by `docs/designs/move-carries-state.md` (#317): the move has no quiet check
  and no "Going back", carries the secrets, and leaves the old gateway switched off. The page
  follows that design when it is written (#324).
- Steps:
  1. *(own)* Have the merger's secret and the person's own token at hand.
  2. Say the phrase, with the server, the bundle and its sha256.
  3. Wait while the agent checks, installs on the server and copies the settings. When work is
     half done, the agent lists it and stops.
  4. *(own)* Open a tunnel and print the sign-in link in the person's own terminal.
  5. *(own)* Type the merger's secret and the person's own token on the new gateway's pages.
  6. *(own)* Sign in to Kiro on the server and restart the gateway.
  7. Say "done", and watch a test issue go from open to merged on the server.
  8. Answer the agent's one question: delete the old gateway, or keep it for the way back.
- Pictures: `move new-setup-before`, `move new-setup-after`, `move mr-reviews`.

What sits where before and after a move:

```mermaid
flowchart LR
  subgraph B6["Before"]
    L1["Laptop: own gateway, and the factory gateway, which triages and merges"]
    S1["Server: nothing of the factory"]
  end
  subgraph A6["After"]
    L2["Laptop: own gateway only"]
    S2["Server: the factory gateway, which triages and merges"]
  end
  L1 -->|"settings and the accounts of the crews and the triager, copied by the agent"| S2
  L1 -.->|"the merger's secret and the person's token: not copied, typed again by the person"| S2
```

**07-add. Add a factory gateway.**
- Promise: a second machine runs crews on the same repository, and still only one gateway
  merges.
- Work in: the own gateway's chat, and on a server the person's own terminal. Before you
  start: a running factory, SSH to the server.
- Covers: operation `C`; `gateways.md`, "Add, step by step".
- Steps:
  1. Say the phrase, with the server.
  2. *(own)* On a server, sign in to Kiro.
  3. Look at the added gateway's Setup page: it says it does not triage or merge.
  4. File an issue and see which gateway's crew takes it.
- Pictures: `C added-setup`, `C mr-reviews`.

What sits where before and after an add:

```mermaid
flowchart LR
  subgraph B7["Before"]
    L1["Laptop: own gateway, and the first factory gateway with crews, triager and merger"]
    S1["Server: nothing of the factory"]
  end
  subgraph A7["After"]
    L2["Laptop: unchanged. The first factory gateway still triages and merges"]
    S2["Server: the added gateway with crews only, and no account of the triager or the merger"]
  end
  L1 -->|"settings and the crews' accounts, without the triager's and the merger's, copied by the agent"| S2
```

**08-upgrade. Upgrade.**
- Promise: the factory runs the new release, and the repository's copy of the factory's files
  follows in one merge request.
- Work in: the own gateway's chat, the factory gateway's chat and the code host. Before you
  start: the new bundle downloaded, with its sha256.
- Covers: operation `B`; `upgrade.md`, both parts (ref 8).
- Steps:
  1. *(own)* Check the downloaded zip against its sha256.
  2. In the own gateway's chat, say "upgrade my factory gateway to `<zip>`", and answer yes.
  3. Wait while the gateway stops, installs and resumes; read the release on its page.
  4. On the first gateway (the added gateways are upgraded before it), in the factory
     gateway's chat, say "finish the upgrade on `<repository>`".
  5. *(own)* Approve the merge request the agent opened.
- Pictures: `B release`, `B mr-reviews`.

What changes in an upgrade:

```mermaid
flowchart LR
  subgraph B8["Before"]
    G1["Factory gateway: the old release"]
    R1["Repository: the factory's files of the old release"]
  end
  subgraph A8["After"]
    G2["Factory gateway: the new release"]
    R2["Repository: the factory's files of the new release"]
  end
  Z["The new installer bundle, on the laptop"] -->|"installed by the own gateway's agent"| G2
  G2 -->|"one merge request, opened by the factory gateway's agent, approved by the person"| R2
  G1 -.-> G2
  R1 -.-> R2
```

**09-stop-and-resume. Stop and resume.**
- Promise: the person can stop everything the factory does on a gateway at once, and start it
  again as it was.
- Work in: the factory gateway's dashboard, or the person's own terminal. Before you start: a
  running factory.
- Covers: no skill text. Stop, Hard stop and Resume on the Overview page, and
  `ee-config gateway stop`, as `ee-docs/config.md` of the bundle describes them (ref 9).
- Steps:
  1. Choose **Stop**, and read the line that says the factory is stopped.
  2. Choose **Hard stop** when something that is running must end now.
  3. Choose **Resume**, and see the crews take their work again.
  4. *(own)* The same three from the person's own terminal.
- The states of a factory gateway that page 9 walks through:

  ```mermaid
  stateDiagram-v2
    [*] --> Running
    Running --> Stopped: Stop, nothing new starts and what runs may finish
    Running --> Stopped: Hard stop, what runs is ended at once
    Stopped --> Running: Resume, everything is as before Stop
  ```
- Pictures: `B stopped-line` *new*, `B after-resume` *new*. The page's own walk takes them. They
  are listed under operation `B` because an upgrade also stops and resumes the gateway, so
  every later trial of `B` takes them again.

**10-remove. Remove.**
- Promise: an added gateway, the factory of one repository, or everything is gone, and the
  person has a list of what is left and why.
- Work in: the own gateway's chat or the factory gateway's chat, as the page says for each
  case, and the code host. Before you start: the person decided which of the three cases.
- Covers: operation `D`; `remove.md`, the cases D1 (an added gateway), D2 (one repository) and
  D3 (everything).
- Steps:
  1. Say the phrase of the case.
  2. Read the agent's plan, and answer yes in writing. Nothing changes before that.
  3. *(own)* Do the code host's part from the agent's list: the accounts and their keys.
  4. Read the list of what is left on the machine and why.
- Pictures: `D last-page`, `D remove-plan` *new*.

What is gone after each case of a removal:

```mermaid
flowchart TD
  F["A factory: the first factory gateway, an added gateway, the factory's files and accounts of each repository"]
  F -->|"D1"| D1["Gone: the added gateway. The first gateway and every repository work as before"]
  F -->|"D2"| D2["Gone: the factory's files and accounts of one repository. The gateways serve the others"]
  F -->|"D3"| D3["Gone: every factory gateway, and the factory's files and accounts of every repository. The own gateway stays"]
```

**11-when-it-goes-wrong. When something goes wrong.**
- Promise: the person can find out which part of the factory is not working and what to do
  next.
- Work in: the chat of the gateway the page names for each check, and the person's own
  terminal. Before you start: nothing.
- Covers: `diagnose.md`, `install.sh check`, the Setup page's lines. The phrase is the one of
  `README.md` (ref 1).
- Steps: one step per symptom ("nothing is merged", "a crew takes nothing", "a check of the
  code host is red on every merge request", "the dashboard does not open"). Each has the check
  to run and what each answer means. The page links to the "If it went wrong" of the other
  pages and repeats none.
- Pictures: `2 setup-problem` *new*: the Setup page with one line not green.

The order a person takes:

```mermaid
flowchart TD
  P1[01 What the factory is] --> P2[02 Before you start]
  P2 --> P3[03 Install, a new project]
  P2 --> P4[04 Install, an existing repository]
  P3 --> P5[05 A day with the factory]
  P4 --> P5
  P5 --> P6[06 Move]
  P5 --> P7[07 Add]
  P5 --> P8[08 Upgrade]
  P5 --> P9[09 Stop and resume]
  P5 --> P10[10 Remove]
  P11[11 When something goes wrong] -.->|linked from every page| P5
```

Who acts in page 3, the example:

```mermaid
sequenceDiagram
  actor P as The person
  participant A as Own gateway's agent
  participant S as Start chat's agent, factory gateway
  participant H as Code host
  P->>A: step 1, ask for a factory gateway
  A->>S: install the factory gateway
  P->>S: steps 3 and 4, the button and the answers
  P->>H: step 5, the accounts
  S->>H: step 6, ee-gateway repo
  S->>P: step 7, the plan
  P->>S: step 7, yes in the chat
  S->>S: step 7, ee-gateway run
  P->>H: step 8, the rule for the main branch and the labels
  P->>P: step 9, install the programs of the stack
  S->>H: the skeleton, as a merge request
  P->>H: step 10, approve and merge the skeleton
  S->>H: the factory's rules, as a merge request
  P->>H: step 11, the keys of the checks, approve and merge the rules
  P->>S: steps 12 and 13, the merger's secret, the first design
  S->>H: step 14, the first issue merged
```

### 3. The form of a page

Every page is this skeleton. The words in bold are fixed: the check tool looks for them.

````markdown
# <Title: what the person does, as on the front page>

**Work in:** <the chats, pages and terminals this page uses> · **Before you start:** <what must
be true, each with a link to the page that makes it so>

<Two or three sentences: what the person gets from this page and why they want it.>

You're done when <one thing the person can see>.

```mermaid
<before and after: what sits on which machine or account before this page and after it>
```

## Step 1: <a verb and a thing>

<One or two sentences: what the thing is.>

**Do.** In <the chat or page>, say:

<!-- held-by: skills/kirocrew-factory/<file>.md -->
```text
<the phrase, with <slots>>
```

- `<slot>`: <where the person finds this value>

**You should see:** within <how long>, <the exact line, or the picture below>.

![<what the picture shows, in words>](<name>.png)
<!-- picture: <operation> <name>, <gitlab or github>, trial <trial id>, bundle <commit> -->

**Compare:** <one thing on the screen with one thing on this page>.

<details>
<summary>If it went wrong</summary>

- <What the person sees>. <What to do>.

</details>

## Step 2: <...>

> **Your own part.** <What the thing is, and why the agent never does this step.>

**Do.** In your own terminal:

<!-- held-by: apps/issue-radar-ee/install.sh -->
```bash
<the command, with <slots>>
```

**You should see:**

```console
<the exact lines>
```

**Compare:** <...>.

<details>
<summary>If it went wrong</summary>

- <...>

</details>

## What you have now

- <Each thing the person has, as they can see it.>

```mermaid
<the picture of the result>
```
````

The rules of the form:

1. **The first line.** "Work in" and "Before you start" are on one line, before any other text.
2. **Steps are `## Step N: ...`**, numbered from 1 on every page. A step with parts has
   `### Na. ...` headings under it, never a third-level heading without a step above it.
3. **Each step has, in this order:** what the thing is, **Do**, **You should see**,
   **Compare**, and "If it went wrong". A step where nothing can be compared says so in one
   line; the label stays.
4. **Do** is one thing: one phrase, one command block or one list of clicks. A button, a link
   or a menu is "choose"; a check box is "select"; each is named by its words on the screen, in
   bold.
5. **A phrase** is a fenced block marked `text`. Its first sentence is the phrase the skill
   text knows. More sentences may follow with the values the agent needs. Every slot has a line
   under the block that says where the person finds the value.
6. **A command the person runs** is a fenced block marked `bash`. Lines the person should see
   are a block marked `console`.
7. **You should see** names a time, and the time names its source: "5 to 9 minutes in our
   November 2026 runs".
8. **The person's own part** is a step that opens with the line `> **Your own part.**`. That
   line says what the thing is and why the agent never does it. Its **Do** never tells the
   person to paste a secret into a chat.
9. **What you have now** closes the page. No link to a next page follows it; the front page
   holds the order.
10. **Words.** A word of the factory is explained where a page first uses it, and links to
    page 1. A page uses GitLab's words; where GitHub differs, the step has a block "On GitHub".
11. **A reading page.** Pages 1 and 2 ask the person to do nothing on a factory. They keep the
    first line, the opening text, the diagram and "What you have now", and have sections in
    place of steps. Page 2's sections are a list of check boxes, each with where to look and
    what the person should see. The check tool knows these two pages by a line
    `<!-- reading page -->` under the title and asks them for no **Do**.
12. **A stub.** Until a page is written, its folder holds a stub: the title, the line "This page
    is not written yet" and the line `<!-- stub -->`. The check tool asks a stub for nothing
    more, so a link to it resolves. While a page that "Before you start" links to is a stub,
    the first line says itself what must be true.
13. **Commands the agent gives.** In some steps the agent writes the commands for the person
    at that moment: a checklist, a list of programs, commands with the repository's values.
    **Do** then says "run the commands the agent gave, in your own terminal", and a `bash`
    block shows their form with slots, held by the skill text that tells the agent to give
    them. "You should see" says what the commands print when they worked.

What stands in for the workshop's directives, which only its own site renders (ref 14):

- **An expandable block** is `<details>` with a `<summary>` line and an empty line after it.
  Both code hosts render it, and a plain Markdown preview shows its text open. Optional reading
  ("Why this matters", "What the agent does here", "On GitHub") and "If it went wrong" are such
  blocks.
- **An alert** is a quote block whose first words are bold: `> **Warning.**`, `> **Note.**` or
  `> **Your own part.**`.
- **A prompt with a copy button** is a fenced block; both code hosts put a copy button on it.
- **A link to a step** is a relative link to the page's folder with the heading's anchor. A
  step heading has only letters, digits, spaces and the colon after its number, so the anchor
  is the same on both code hosts.

### 4. One step, written out

A step of page 3 in the example, as the page will carry it (the times and the trial id are
placeholders until the first run):

````markdown
## Step 3: Open the start chat

The start chat is an ordinary chat of the factory gateway whose first message tells the agent
to start a new project. A button opens it, so you type nothing yet.

**Do.** In the factory gateway's dashboard, open **Issue Radar EE** and choose **New product on
the factory**, next to **Setup**.

**You should see:** within a minute in the trial `<trial id>`, a chat titled "New product on
the factory" whose first
answer is one message with every question: what the product is, who uses it, the stack, whose
approval counts, and the repository's address.

![The start chat: the agent's first message with its numbered questions](start-chat.png)
<!-- picture: 1 start-chat, gitlab, trial <trial id>, bundle <commit> -->

**Compare:** the number of questions in the message with the list above. Answer all of them in
one message; the agent asks again only for what you left out.

<details>
<summary>If it went wrong</summary>

- There is no such button. This gateway was not made by `install.sh factory`: go back to
  Step 1.
- The chat opens and the agent answers something else. Close the chat and choose the button
  again; if it repeats, see "When something goes wrong".

</details>
````

What the example shows: the step says what the chat is before it says what to choose; the click
is named by its words (ref 10); the picture is `1 start-chat`, which the trial already takes
(ref 5); the questions are the four `start.md` puts into its opening message (ref 7) and the address
that #251 adds (ref 12).

### 5. The pictures

A picture is never drawn or edited by hand. It is taken on the stand, because that is the only
place a real screenshot can be taken today: a Linux machine of the stand, outside a sandbox. On
the laptop, inside a sandbox, the sign-in is refused and the browser does not start (ref 13).

How a picture gets onto a page:

1. The trial's list names the picture under its operation: its name, what it shows and its
   moment (ref 5). For a picture of one part of a page, the entry also names the region; the
   regions are selectors in `browser_pages.py`, next to the trial's other selectors.
2. The crew writes the page with the image line and a source line that says `trial pending`.
   The picture's file is not there yet. The page reads without it, because the text in the
   square brackets says what the picture shows.
3. In the page's walk (section 6) the walker calls `trial-browser.py shot` with the page's
   address and the picture's name, at the step that shows the picture, once what the step says
   under "You should see" is true.
4. The tool saves the picture in the run folder, in `shots-gitlab/` or `shots-github/`, as a
   PNG of 1440 by 900 in the light theme, or of the named region. It refuses a page that shows
   a one-time sign-in link or a key (ref 6).
5. `it#k4` fails the walk when a picture the page's source lines name is missing.
6. After the walk the operator runs `python3 tools/guide_check.py take` with the page folder
   and the walk's run folder. It copies the pictures the page's source lines ask for into the page
   folder, changes no byte of them, and writes the trial id and the bundle's commit into the
   source lines.
7. The operator pushes the pictures, with the walk report, to the branch of the page's merge
   request.

```mermaid
sequenceDiagram
  participant C as Crew
  participant H as Code host, the page's branch
  participant W as Walker, on the stand
  participant B as trial-browser.py
  participant U as Run folder, on the stand
  actor O as Operator
  C->>H: the page, source lines say trial pending
  W->>B: shot, with the address and the name
  B->>U: the picture, a PNG under its name
  O->>U: guide_check.py take
  U->>H: the pictures and the filled source lines, pushed by the operator
```

Rules for a picture:

- **Named.** A page uses only names of the trial's list. A page that needs a new picture adds
  its entry to the list and its moment to the tester's brief, in the same merge request as the
  page.
- **Sized.** 1440 by 900, or one named region. A picture is a PNG of at most 400 KB, and all
  pictures of the guide together are at most 12 MB.
- **From GitLab** by default. A picture from GitHub is used only inside a block "On GitHub".
- **Described.** The text in the square brackets says what the picture shows.
- **In the bundle once.** The pictures in the page folders ship. The run pictures that a trial's
  report keeps under `docs/runs/<trial id>-shots-gitlab/` or `-shots-github/`, as the tester's
  brief says (ref 6), and the walk reports, do not: step 1 adds them to what the
  bundle leaves out (ref 3).

How a picture stays true when a screen changes:

1. Every later trial of the operation takes the operation's pictures again.
2. After `it#k4` the tester runs `python3 tools/guide_check.py pictures` with the run folder.
   It prints, for each picture of the run that a page uses, the path of the page's copy and the
   path of the new one.
3. The tester looks at each pair and writes `same` or `differs`, with what changed, into the
   report's section "Pictures".
4. For each `differs` the operator runs `guide_check.py take` on that run folder and opens a
   merge request with the new picture.
5. When the words on the screen changed, the operator also files an issue for the page; the
   crew that takes it corrects the step's text.

```mermaid
stateDiagram-v2
  [*] --> Pending: the page is written, the source line says trial pending
  Pending --> True: a walk took the picture, take copied it
  True --> True: a later trial took it again, the tester wrote same
  True --> Stale: the tester wrote differs
  Stale --> True: the operator's merge request with the new picture merged
```

### 6. The walk

A page merges only after a walk. The walker is a fresh agent on the stand that plays the
person. It has:

- the text of the page and of the pages its "Before you start" links to;
- the trial's tools for the person's hands (ref 6): `trial-browser.py` to say a phrase, read
  the answer, choose, type a key into a field and take a picture, and `trial-person.sh` to
  approve and to store the keys of the code host's checks;
- its brief, `apps/issue-radar-ee/testenv/trial/walker.md`, which the frame adds. The brief
  says how to use those tools, when to take a picture, what counts as stopped, and the form of
  the report. It says nothing about the factory.

It has no skill text, no design and no code.

A walk is run as a trial: it has a trial id and a run folder, the trial's common checks run on
it, and `it#k4` asks it for the pictures the page's source lines name.

What the operator makes before a walk, the clean stand:

1. For pages 3 and 4: a machine of the stand with Kiro Crew and nothing of the factory, and a
   new repository from `trial-repo.sh new`, empty for page 3 and with code for page 4.
2. For pages 5, 8, 9, 10 and 11: the same, then a trial of operation `2` run to its end and
   not cleaned, so a factory runs with one issue merged.
3. For pages 6 and 7: as for page 5, and a server from `trial-server.sh new`.
4. For page 8 also: a second installer bundle, built from a newer commit.
5. For pages 1 and 2: a bare machine of the stand, for page 2's check boxes.
6. For page 11: as for page 5. Before each step of the page, the operator breaks the one thing
   that step's symptom comes from (stops the gateway, takes one key away, pauses the crews),
   and the walker must find it with the page.

The order of one walk:

1. The crew opens the merge request with the page. Its text test is red on two cases only: the
   pictures are missing, and the walk is missing (section 7, checks 7 and 9).
2. The crew labels the issue `crew: needs human` and says in a comment that the page waits for
   its walk.
3. The operator makes the clean stand for the page and starts the walker with the page and the
   brief.
4. The walker reads the page from its first line.
5. For each step the walker does exactly what **Do** says, waits as long as **You should see**
   says, compares, and takes the step's picture if it has one.
6. When what it sees differs, the walker follows that step's "If it went wrong", once.
7. The walker writes one row per step into the walk report: what it did, what it saw, how long
   it took, and its verdict, one of these:
   - `ok`: what it saw was what the page says;
   - `recovered`: it differed, and the step's "If it went wrong" brought it back;
   - `stumbled: <page | product | stand>: <which of the six, and what>`: one of the six things
     below happened; the walker goes on after the operator's answer;
   - `helped: <what the operator did>`: the operator did for it what the page gives the person
     to do;
   - `-`: a step not walked.
   `ok` and `recovered` do not fail the walk. A `stumbled` or `helped` row fails it unless the
   row is written in the owner's form below. Only the owner accepts a `stumbled` or `helped` row, written `stumbled (accepted by the owner, <YYYY-MM-DD>): ...` or `helped (accepted by the owner, <YYYY-MM-DD>): ...`, these words at the start of the verdict; a crew never writes that form on its own word. The words are what a reader sees; the record of the acceptance is a person's approval of the merge request: one that adds or changes such a row, compared with its target branch, merges only with a person's approval at its head, on any tier (#808; the merger's rule, [merger.md](../areas/merger.md)). `guide_check.py walk` checks the form, and the merger checks who stands behind it. A row `stopped`, an older verdict from before 2026-11-23, when a walker still stopped at a stumble, is no longer written and always fails, accepted or not.
8. At "What you have now" the walker checks each line of that list against the stand.
9. The walker lists every host name and account name visible in each picture, at the end of
   the report, for the reviewer.
10. The operator runs `guide_check.py take` on the walk's run folder.
11. The operator runs `trial-clean.sh`, which removes everything the walk made on the stand and
    on the code host.
12. The operator pushes the pictures and the walk report, as
    `docs/runs/guide-walks/<page folder>.md`, to the page's branch.
13. The text test runs again on the code host. With a walk that passes `guide_check.py walk`
    it is green; with any other it stays red, and the crew corrects the page from the report.

```mermaid
sequenceDiagram
  participant C as Crew, in its sandbox
  participant H as Code host, the page's branch
  actor O as Operator
  participant W as Walker, a fresh agent
  participant S as Clean stand
  C->>H: the page, text test red on pictures and walk
  C->>H: label crew needs human
  O->>S: make what Before you start asks for
  O->>W: the page, the brief, the stand's tools
  loop each step of the page
    W->>S: say the phrase, run the command, choose
    S->>W: what the screen shows
    W->>W: compare, take the picture, write the row
  end
  W->>O: the walk report
  O->>O: guide_check.py take
  O->>S: trial-clean.sh
  O->>H: the pictures and the walk report
  H->>C: text test green, or red with the report
```

A step is `stumbled`, and the walk fails unless the owner accepts that row (item 7 above), when
any of these happened:

1. The walker did something the page does not say: a command, a click or a sentence of its
   own. Commands an agent gave in a step whose **Do** says to run them (section 3, rule 13) are
   not that.
2. The walker read anything but the page and the pages it links to, in order to go on.
3. An agent asked a question the page did not announce together with its answer.
4. What the walker saw differed from "You should see" or "Compare", and the step's "If it went
   wrong" did not bring it back.
5. A wait was longer than twice the time the page names.
6. A line of "What you have now" was not true on the stand.

A step marked `recovered` does not fail the walk; it shows that "If it went wrong" works.

The walk report starts with five lines the check tool reads. The Do-hash is a sha256 over
the page's step headings, phrases and commands, in their order:

```text
Page: docs/guide/03-new-project/README.md
Do-hash: <sha256>
Bundle: <commit of the installer bundle the stand ran>
Trial: <trial id>
Result: reached "What you have now"[ with <k> stumbles] | reached step <N> with <k> stumbles[, then <why it ended>]
```

`python3 tools/guide_check.py walk`, given a report, passes when the result is
`reached "What you have now"`, alone or with ` with <k> stumbles` and at most one bracket that
only names their steps, when no row is `stopped` and every `stumbled` or `helped` row is one
the owner accepted (item 7 above), and when the Do-hash is the hash of the page as it is in the
merge request. So a page whose headings,
phrases or commands changed after its walk needs a new walk, and a page whose wording changed
does not.

The walk of a reading page (section 3, rule 11), the reading walk:

1. The page's merge request lists at least five questions, each about something the person
   must know after the page, such as "which tiers merge without you?", with the answers.
2. The operator gives the walker the page and the questions, without the answers.
3. The walker answers each question from the page alone.
4. For page 2 the walker also checks each box on a bare machine of the stand.
5. The operator compares the answers and writes the report.

A reading walk stopped when an answer is wrong, when the walker could not find an answer on
the page, or when a box of page 2 could not be checked as the page says. The Do-hash of a
reading page is taken over its headings and its check boxes.

The life of a page:

```mermaid
stateDiagram-v2
  [*] --> Drafted: a crew writes the page from the form and the skill text
  Drafted --> Held: the text test passes but for the pictures and the walk
  Held --> Walked: a walk reached What you have now, the text test is green
  Held --> Drafted: the walk stopped, the crew corrects the page
  Walked --> Merged: a person approves where the tier asks
  Merged --> Held: a phrase, a command or a step heading changed
  Merged --> Merged: a picture was taken again
```

A crew cannot run a walk from its own sandbox today (ref 13); that is why steps 3 to 12 run on
the stand, started by the operator. Decision G6 gives the options.

### 7. The text test

The test is `tests/test_guide_texts.py`. It reads the pages, the skill texts,
`apps/issue-radar-ee/install.sh` and `apps/issue-radar-ee/bin/ee-config`, and starts nothing.
It uses `tools/guide_check.py`, so a crew gets the same answers from
`python3 tools/guide_check.py page <page folder>` before it pushes.

What it checks on every page, in order:

1. **The form.** The first line has "Work in" and "Before you start". A stub is asked for
   nothing more, and a reading page for its sections and "What you have now" (section 3, rules
   11 and 12). On every other page the steps are numbered from 1 without a gap. Each step has **Do**, **You should see**, **Compare** and a block "If
   it went wrong", in that order. The last section is "What you have now". No workshop
   directive (a line that starts with `:::`) is left.
2. **Every fenced block is marked** `text`, `bash`, `console`, `mermaid`, `yaml` or `markdown`.
3. **Every phrase is held.** Above each `text` block stands `<!-- held-by: <file> -->`. The
   file is a skill text or `README.md`. The first sentence of the block must stand in that
   file, where a slot matches any words, and spaces and capitals do not count. Example: the
   page's "upgrade my factory gateway to `<zip>`" is held by `upgrade.md`, which has the same
   sentence (ref 8). When the skill text changes the sentence, this fails.
4. **Every slot is explained.** Each slot of a `text` or `bash` block has a line under the
   block.
5. **Every command is held.** Above each `bash` block stands a `held-by` line. For
   `install.sh` and `ee-config`, each line of the block must use command words and options
   that the named file's own usage text lists (ref 9). For a skill text, the line must stand in
   that file, slots matching any words. Any other program must be on the test's short list of
   programs a person runs themselves (`ssh`, `unzip`, `kiro-cli`, `shasum`, `sha256sum`,
   `loginctl`); a program not on it fails.
6. **No secret goes into a chat.** A `text` block has no slot named like a token, a key, a
   secret or a password.
7. **Every picture is true to the list.** Each image has a source line; its operation and name
   are in the trial's list; the file is a PNG within the size limits; the text in the square
   brackets is not empty. A source line that still says `trial pending`, or a picture whose
   file is missing, fails. A stub has no pictures.
8. **Every link resolves**: to a file of the repository, or to a step heading of a page.
9. **Every page has its walk**: `guide_check.py walk` passes for the page's report, and a page
   with no report fails. A stub is skipped; a reading page has a reading walk. This check and check 7 are the two that stay red on a new page until
   the operator pushed the walk's report and pictures (section 6). That red is what keeps a
   page nobody followed from merging.

`tools/selected_tests_map.py`, which decides the tests a merge request must run, names this
test for a change under `docs/guide/`, `skills/kirocrew-factory/`, `README.md`, `install.sh`,
`ee-config` and the trial's list of pictures. So the merge request that renames a command is
the one that turns red.

`tests/test_bundle.py` gains one case: a bundle built from a commit with a page has that page,
its pictures and the front page, and the root `README.md` links to the front page.

## Decisions

**G1. Where does the guide live, and how does the person get it?**
- (a) In this repository under `docs/guide/`, one folder per page, shipped in the installer
  bundle, linked from the first lines of `README.md`. Cost for the person: no search, and
  diagrams are drawn only on the code host.
- (b) A hosted site, such as the workshop's. Cost: the person needs an account or a network
  for it, it can show another release than the one installed, and a page there cannot fail a
  test in the merge request that renames a command.
- (c) The code host's wiki. Cost: it is not in the bundle, and a change to it has no merge
  request, no review and no test.
- (d) Next to the skill texts, in `skills/kirocrew-factory/`. Cost: the agent's folder gets text
  that is not for the agent, and every change to a page would carry the highest tier, which
  that folder has.

Choice: (a). The guide then always matches the bundle it came in.

**G2. Which pages?**
- (a) The eleven pages of #249. Cost: pages 3 and 4 both begin with making the factory gateway,
  so those steps are written twice.
- (b) Twelve pages, with "Make the factory gateway" as a page of its own before both installs.
  Cost: the person passes one more page before anything works, and the first page the owner
  judges would end with an empty gateway instead of a merged issue.
- (c) One page per skill text. Cost: the person thinks in what they want, not in the agent's
  files; "a day with the factory" and "stop and resume" have no skill text at all.

Choice: (a). The doubled steps cannot drift in what they tell the person to say or run, because
both are held by the same skill text (Design, section 7).

**G3. What is a page on disk?**
- (a) A folder `NN-name/` with `README.md` and its pictures. Cost: eleven files with the same
  name.
- (b) One file `NN-name.md` and one shared folder of pictures. Cost: a picture's owner is not
  visible, and removing a page leaves its pictures behind.

Choice: (a). A link to the folder opens the page on both code hosts.

**G4. What stands in for the workshop's expandable block and alert?**
- (a) `<details>` with `<summary>`, and a quote block that starts with a bold word. Cost: no
  coloured box; a warning looks like a quote.
- (b) The alert syntax of the code hosts (`> [!WARNING]`). Cost: an older GitLab and a plain
  Markdown preview of the unpacked bundle show the bracket text as it is written.
- (c) Raw HTML with styles. Cost: both code hosts strip styles.

Choice: (a). It reads correctly in all three places a person opens a page.

**G5. Where do the pictures come from?**
- (a) A run on the stand, by name, copied unchanged; a part of a page is cut by the tool that
  takes the picture. Cost: a page has no pictures until the stand ran it, and nothing on a
  picture can be circled or numbered.
- (b) The fixtures harness `ui/shots`, which draws a page from test data with no gateway. Cost:
  the person sees a screen no factory ever produced (#250).
- (c) Screenshots taken and marked up by hand. Cost: nobody can take the same picture again
  when the screen changes, so the page goes stale.

Choice: (a). It is the only one that shows a screen a factory really produced and that can be
taken again by running something. The pictures are light, as the trial takes them (ref 6); a dark set would need a
second setting of `shot` and doubles the size.

**G6. Who walks a page, and when?**
- (a) A fresh agent on the stand, started by the stand's operator, before the page merges.
  Cost: each page waits for the stand, and a person or their agent has to start the walk.
- (b) The crew that wrote the page, in its own sandbox. Cost: not possible today; the sign-in
  is refused and the browser does not start there (ref 13). A crew would also walk with the
  skill text in its head.
- (c) Merge the page first and walk it later. Cost: a page nobody could follow reaches the
  person, which #249 forbids.

Choice: (a). It is the only option that works today and keeps an unfollowed page from the
person.

**G7. How is a phrase or a command kept the same as the skill text and `install.sh`?**
- (a) A `held-by` line on the page and a text test. Cost: one comment line above every phrase
  and command.
- (b) Build the pages from the skill texts, so a phrase is written once. Cost: Markdown has no
  include, so the code host and the unpacked bundle would show a template unless a build step
  runs, and the built pages would have to be committed and tested anyway.
- (c) The review only. Cost: a rename three files away is exactly what a review misses.

Choice: (a). It fails in the merge request that makes the change, and the pages stay plain
files. A phrase that no skill text has yet is added to the skill text in the page's
merge request, which then carries that folder's tier and waits for a person.

**G8. What makes a walk out of date?**
- (a) A change to a step heading, a phrase or a command (the Do-hash). Cost: a reworded "You
  should see" is not walked again.
- (b) Any change to the page. Cost: a corrected typo costs a new walk, which is an hour or more
  of the stand.
- (c) Nothing; a walk is done once. Cost: a page can be rewritten after its walk.

Choice: (a). It spends the stand only when what the person does changed.

**G9. What does the guide leave out?**
- (a) Everything in "Non-goals": a busy repository through a mirror, a factory from an older
  installer, a factory in an AWS account, rules by hand, translations. Cost: a person with one of
  these gets one line and no page.
- (b) A page for each of them. Cost: none of them has a trial that could take its pictures or
  a clean stand for its walk, so those pages could not be checked.

Choice: (a). A page that cannot be walked does not merge (G6), so these pages could not exist
yet. Page 4 says in one line what the agent does for a busy repository.

## Steps

Twelve steps. Each is one merge request into `beta/v0.2`. Tests are named by
`bash tools/selected-tests.sh`. Every page is written from Design, sections 2 and 3, and the
skill texts section 2 names for it. "The page's checks" below means:
`python3 tools/guide_check.py page <page folder>` prints nothing and exits 0,
`python3 -m pytest tests/test_guide_texts.py` passes, and
`python3 tools/guide_check.py walk docs/runs/guide-walks/<page folder>.md` passes.

1. **The frame, and page 3 "Install, a new project".**
   - Builds: `docs/guide/README.md`; `docs/guide/TEMPLATE.md` (the skeleton of section 3);
     the link in the first lines of `README.md`; `tools/guide_check.py` (`page`, `take`,
     `pictures`, `walk`); `tests/test_guide_texts.py`; the case in `tests/test_bundle.py`; the
     entry in `tools/selected_tests_map.py`; `apps/issue-radar-ee/testenv/trial/walker.md`;
     the region field of the trial's list, read by `shot` in `trial-browser.py`, with the regions
     in `browser_pages.py`; the *new* pictures of operation `1` in `checks/pictures.py` and
     `tester.md`; a stub for each of the other ten pages; `docs/runs/*-shots-*/` and
     `docs/runs/guide-walks/` left out of the bundle by `tools/build_bundle.py`;
     `docs/guide/03-new-project/`.
   - **Needs** #251 merged, and a stand that runs trials of operations `A` and `1`.
   - Done when: the page's checks pass for `03-new-project`; `tests/test_guide_texts.py` also
     shows, on small pages made for the test, a failure that names the step for a step
     without **Compare**, a phrase its skill text does not have, a command with an option
     `install.sh` does not list, a picture name the trial's list does not have, and a walk
     report with another Do-hash; the test of `shot` for a picture with a region passes with a stub browser; the
     bundle case passes; and the owner approved this merge request, which is the acceptance of
     the form. Steps 2 to 11 start after it merges.

   after: nothing
2. **Page 4, "Install, an existing repository"** (`04-existing-repository`). **Needs** 1 and a
   stand that runs a trial of operation `2`. Done when the page's checks pass.

   after: 1
3. **Page 1, "What the factory is"** (`01-what-it-is`). **Needs** 1. Done when the page's
   checks pass; its walk is the reading walk of Design, section 6.

   after: 1
4. **Page 2, "Before you start"** (`02-before-you-start`). **Needs** 1. Done when the page's
   checks pass; its walk is the reading walk, on a bare stand machine.

   after: 1
5. **Page 5, "A day with the factory"** (`05-a-day`). **Needs** 2. Done when the page's checks
   pass.

   after: 2
6. **Page 6, "Move"** (`06-move`). **Needs** 1 and a stand that runs the trial `move`. Done
   when the page's checks pass.

   after: 1
7. **Page 7, "Add"** (`07-add`). **Needs** 1 and a stand that runs the trial `C`. Done when the
   page's checks pass.

   after: 1
8. **Page 8, "Upgrade"** (`08-upgrade`), the two phrases only. **Needs** 1 and a stand that
   runs the trial `B`. Done when the page's checks pass.

   after: 1
9. **Page 9, "Stop and resume"** (`09-stop-and-resume`). **Needs** 1 and a stand that runs the
   trial `2`. Done when the page's checks pass.

   after: 1
10. **Page 10, "Remove"** (`10-remove`). **Needs** 1 and a stand that runs the trial `D`. Done
    when the page's checks pass.

    after: 1
11. **Page 11, "When something goes wrong"** (`11-when-it-goes-wrong`). **Needs** 2 to 10,
    because it links to their "If it went wrong". Done when the page's checks pass; its walk
    breaks one thing on the stand per symptom the page lists and follows the page to the
    answer.

    after: 2, 3, 4, 5, 6, 7, 8, 9, 10
12. **The notice on page 8.** The page gains the steps for the notice that a new version is
    out. **Needs** 8, and the step of `docs/designs/release-and-update.md` that builds the
    notice. Done when the page's checks pass with a new walk.

    after: 8

After the steps, not a step: before a release, the operator walks every page again on the
bundle of that release.

The order of the steps above, as their `after:` lines give it:

```mermaid
flowchart LR
  s1
  s1 --> s2
  s1 --> s3
  s1 --> s4
  s2 --> s5
  s1 --> s6
  s1 --> s7
  s1 --> s8
  s1 --> s9
  s1 --> s10
  s2 & s3 & s4 & s5 & s6 & s7 & s8 & s9 & s10 --> s11
  s8 --> s12
```

## Backward compatibility

- What the guide adds: files under `docs/guide/` and `docs/runs/guide-walks/`,
  `tools/guide_check.py`, `tests/test_guide_texts.py` and the walker's brief.
- What it changes: one case more in `tests/test_bundle.py`, one entry in
  `tools/selected_tests_map.py`, what `tools/build_bundle.py` leaves out, a region field and
  new names in the trial's list, their
  moments in `tester.md`, their regions in `browser_pages.py`.
- **A trial gains pictures it must take.** A trial of operation `1`, `2`, `B` or `D` fails
  `it#k4` until its tester takes the new pictures. The step that adds a name adds its moment to
  the tester's brief in the same merge request.
- `README.md` keeps its text; the link is added above it.
- The installer bundle grows by the guide's pictures, at most 12 MB, and leaves out the run
  pictures and the walk reports under `docs/runs/` (Design, section 5). The run reports that
  ship today still ship.
- The skill texts do not change, except where a page needs a phrase no skill text has
  (decision G7).
- `shot` for a picture with no region saves what it saves today.

## Security considerations

- **A page never asks for a secret in a chat.** The form marks the person's own part, and the
  text test fails a phrase with a slot for a token, a key, a secret or a password.
- **A picture shows no secret.** `shot` refuses a page that shows a one-time sign-in link or a
  key (ref 6), and a picture is never edited after it is taken.
- **A picture can show a name of the stand** (a host, an account, a repository). The text
  rule against internal names (ref 4) cannot read a picture. So the walker lists every host and account name visible in each picture, and
  the walk report carries that list for the reviewer (Design, section 6, step 9).
- **The walker holds the stand's test secrets** only through the trial's tools, as the tester
  does, and never the person's real ones. A walk runs only on the stand.
- **Commands for the person's terminal are held** to `install.sh` and `ee-config` as they are
  in the same commit, so a page cannot tell a person to run a command that no longer exists or
  a program outside the short list.
- **The guide gives an agent no new right.** It is text; no agent is told to read it.

## Alternatives considered

Each is a rejected option of a decision above, with its reason there.

- A hosted site, the code host's wiki, or pages next to the skill texts (G1).
- A twelfth page for the factory gateway, or one page per skill text (G2).
- Flat files with a shared folder of pictures (G3).
- The code hosts' alert syntax, or styled HTML (G4).
- Pictures from the fixtures harness, or made by hand (G5).
- A walk by the crew that wrote the page, or after the merge (G6).
- Pages built from the skill texts, or held by review alone (G7).
- A new walk for every change, or one walk for ever (G8).
- A page for each case the guide leaves out (G9).

## Open questions

1. **Who is the operator that runs a walk** when a crew's page waits with `crew: needs human`:
   the owner, or the agent that runs the trials for the owner today? The design needs only
   that someone outside a sandbox does (G6).
2. **Does the tester's eye catch a changed screen?** Section 5 lets an agent compare two
   pictures and write `same` or `differs`. No run has tried it. If it misses changes, the
   answer is a comparison in the tool.
3. **Is 12 MB of pictures acceptable in the bundle?** Today's bundle carries no pictures of a guide. If not, the
   pictures stay on the code host only and the unpacked bundle shows their descriptions.
4. **How long does the walk of page 3 take?** The only run of a start stopped after 29 minutes
   at step 8 (ref 11). Step 1's walk gives the first full number.

## Code references

Read on `origin/beta/v0.2` at `b65dc565`, unless a line says otherwise.

1. `README.md:13` is the sentence "Set up the Kiro Crew factory here from the installer in
   ..."; `README.md:23` is "ask your agent what's wrong with the factory".
2. `skills/kirocrew-factory/start.md:13-47`, "What the person does", is written to the agent
   ("Never ask them to run a command you can run"). `skills/kirocrew-factory/go-live.md` has
   1103 lines.
3. `tools/build_bundle.py:64`: `NOT_SHIPPED = (".factory/", ".kcfactory/",
   "apps/issue-radar-ee/")`; `tools/build_bundle.py:71-82`, `tree_files`, takes every other
   file of the commit.
4. `tests/test_no_internal_refs.py:1-30`: the files of the bundle name no internal tools or
   hosts.
5. `apps/issue-radar-ee/testenv/trial/checks/pictures.py:17-36`: `MR` and `PICTURES`, the
   pictures of each operation; its head says `it#k4` fails a run with a picture missing.
6. `apps/issue-radar-ee/testenv/trial/trial-browser.py:26`, `:744` and `:790`: `shot <address>
   <name>`, 1440 by 900, light, refused on a one-time link or a key.
   `apps/issue-radar-ee/testenv/trial/README.md` lists `say`, `read`, `open-next`, `type-key`
   and `trial-person.sh`. `apps/issue-radar-ee/testenv/trial/tester.md:530-546` is the brief's
   section "The pictures".
7. `skills/kirocrew-factory/start.md:49-63` is the opening message with its four questions;
   `:65-127` are the twelve steps of a start; steps 3 and 6 are at `:75` and `:90`.
8. `skills/kirocrew-factory/upgrade.md:3-10`: the two phrases of an upgrade.
   `skills/kirocrew-factory/gateways.md:3-5`: "add a factory gateway on build1", "move my
   factory gateway to build1". `skills/kirocrew-factory/remove.md:3-4`: the three phrases of a
   removal.
9. `apps/issue-radar-ee/install.sh:77`: `usage` prints lines 2 to 60 of the file, its usage
   text. `apps/issue-radar-ee/bin/ee-config` is the settings tool.
   `apps/issue-radar-ee/docs/modules/config.md:670`: Stop is `ee-config gateway stop` or
   "Stop" on the Overview; the bundle carries that file as `ee-docs/config.md`.
10. `apps/issue-radar-ee/docs/modules/ui.md:45`: the button "New product on the factory" stands
    beside "Setup" and opens a chat with that title.
11. The stand runs of 2026-11-21, reports kept by the owner, titled "Final Install check with the
    bundle built for the owner's move" (the summary table and "What needed a person") and
    "Rehearsal of the gateway operations on stand machines". The times and the list of the
    person's actions in "Motivation" are from them.
12. #251, the owner's comment of 2026-11-22: in `start.md` steps 3 and 6, the person runs the
    reading of the code host and `ee-config plan` and `apply`. Replaced by #295
    (`agent-operates-gateway.md` step 5): the chat runs them through `ee-gateway` after the
    person's yes.
13. The probe for #254 of 2026-11-21, report kept by the owner: in a sandbox on the laptop the
    sign-in answers 403 `member_owner_token_refused` and the browser crashes; on a Linux stand
    machine outside a sandbox the Setup page was opened and saved.
14. The AI Software Factory Workshop, the repository `KiroCrewWorkshop`:
    `content/30-factory/31-t1/01-rules-and-merger/index.en.md` and
    `02-crew-and-decisions/index.en.md`. Their `::::expand`, `:::alert` and `:::code` lines are
    the directives only that site renders.
