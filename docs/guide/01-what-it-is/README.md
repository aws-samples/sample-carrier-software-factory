# What the factory is

<!-- reading page -->

**Work in:** nothing; this page is for reading · **Before you start:** nothing

A factory is agents that take the issues of one repository and write the change for each.
The factory's merger merges a change once its checks passed and, where its tier asks for it,
a person approved it. This page says who does what in a factory and which
changes merge by themselves and which wait for you, so that the install pages and the days after
them make sense.

You're done when you can say, for each tier from T1 to T5, whether a change of that tier
merges alone or waits for you.

```mermaid
flowchart LR
  subgraph B1["Before"]
    P1["You: a repository on a code host"]
  end
  subgraph A1["After this page"]
    P2["You: the words of the factory, and what each tier means for you"]
  end
  P1 -->|"reading"| P2
```

## Who is who

- **You**, the *person*: you file issues, answer questions and approve what the rules give to
  a person. Whose approval counts is a list of code host logins in the factory's rules,
  `humans`.
- **Your own gateway**: the Kiro Crew you use every day. Its agent installs the factory and acts
  as you; nothing of it changes.
- **The factory gateway**: a copy of Kiro Crew of its own on your machine, with its own home,
  port and pages in your browser, its *dashboard*. It runs the app Issue Radar EE, and in it the
  crews, the triager and the merger.
- **A crew**: an agent that takes one issue, writes the change in a branch of its own and opens
  a merge request for it. It never merges.
- **The triager**: an agent that reads each new issue and gives it a *tier*, a label from
  `tier::1` to `tier::5` that says how much a person must decide.
- **The merger**: the part of the factory gateway that merges a merge request once its checks
  passed and, where its tier asks for it, once a person in `humans` approved it.
- **The code host**: GitLab or GitHub, where the repository, its issues and merge requests live.
  GitHub calls a merge request a *pull request*; this guide says "merge request" for both,
  except in the parts marked **On GitHub**.
  Each of the crews, the triager and the merger has an account of its own there.
- **The factory's rules**: the file `factory.yml` at the root of the repository, which you
  approve. It says what each tier means here, who counts as a person, and which paths always
  wait for a person.

![The factory gateway's Overview with one issue in work: one taken, one merge request opened, Pause and Force pause](overview-issue-in-work.png)
<!-- picture: 2 radar-in-work, gitlab, trial shots-20261122, bundle 37677dc6 -->

This is the factory gateway's dashboard: one issue is in work, and Pause and Force pause halt the crews.

![The Crews page: crew Alpha waiting on CI, the tiers it takes, and the crew Triage below it](crew-with-tiers.png)
<!-- picture: 2 crew-page, gitlab, trial shots-20261122, bundle 37677dc6 -->

A crew, Alpha, takes `tier::1` and `tier::2` and acts as its own code host account; Triage is the triager.

```mermaid
flowchart LR
  P([You]) -->|issues, answers, approvals| H[(Code host)]
  O["Your own gateway"] -->|installs| F
  subgraph F["Factory gateway"]
    T["Triager"]
    C["Crews"]
    M["Merger"]
  end
  T -->|tier label| H
  C -->|merge requests| H
  M -->|merges| H
```

## The way of one issue

1. You, or anyone who may, file an issue on the code host.
2. The triager reads it, gives it a tier and writes a comment that says why.
3. For a tier with a design (T3 and up), a design is written first, in a chat with you, and the
   work waits until you hand it over.
4. A crew takes the issue, says so in a comment on it, and writes the change and its tests in a
   branch of its own.
5. The crew opens a merge request. The code host's checks run on it, with two AI reviews.
6. If the crew needs an answer, it labels the issue `crew: needs human` and asks there; you
   answer and remove the label.
7. When the checks passed and the tier asks for it, a person in `humans` approves the merge
   request.
8. The merger merges it, and the issue closes.

![Issue 8 open, with the labels crew: in progress and tier::1](issue-taken-by-crew.png)
<!-- picture: 2 issue-claimed, gitlab, trial shots-20261122, bundle 37677dc6 -->

Steps 2 and 4: the triager gave the issue `tier::1`, and a crew took it (`crew: in progress`).

![Merge request 9: its checks passed, both AI reviews among them](merge-request-ai-reviews.png)
<!-- picture: 2 mr-summary, gitlab, trial shots-20261122, bundle 37677dc6 -->

Step 5: the crew's merge request, with its checks and both AI reviews passed.

![The same merge request's timeline: an AI review's PASS and the merger's note that it merged](merge-request-merger-note.png)
<!-- picture: 2 mr-reviews, gitlab, trial shots-20261122, bundle 37677dc6 -->

Steps 7 and 8: the merger's note says it merged the change, and why the tier let it.

![The Overview after the merge: merge request 9 merged, issue 8 closed, no open issue](overview-issue-merged.png)
<!-- picture: 2 radar-merged, gitlab, trial shots-20261122, bundle 37677dc6 -->

Step 8 on the dashboard: the merge request merged and closed its issue.

## The tiers

The tier says how much a person must decide, not how big the change is. The repository's
`factory.yml` writes each tier's meaning in its own words. Every factory has T1 and T2. T3 and
T4 come once the readiness report's Start level reaches `contracts` ([the words](#the-words-of-the-next-pages)); before that, the triager
gives an issue that needs a design no tier and asks you on the issue. T5 is only in a repository
that holds its own factory rules, such as the installer's:

- **T1, a fix**: the code does not do what its documentation says, and the change brings it
  back. **Merges alone** when you answered so at setup ("what merges alone": nothing, T1, or T1
  and T2; nothing is chosen for you); otherwise it **waits for you**, and the advice is to turn
  T1 on once the factory has shown it calls T1 right.
- **T2, an addition**: a small new option, value or field in an existing area, or a fix with
  nothing left to decide. **Merges alone** when you answered "T1 and T2" at setup; otherwise it
  **waits for you**: one approval.
- **T3, a change**: what existing behaviour becomes is open, and needs a short design. **Waits
  for you**: you approve the design, and the last merge request, from the design's branch into
  the main branch.
- **T4, a concept**: something the product did not have, such as a new area. **Waits for you**:
  a full design, written only when you ask, and your approval.
- **T5, the factory's own rules**: a change to `factory.yml`, the merger, the reviews or the
  triage. **Waits for you**, always. Where `factory.yml` turns it on, an extra check first
  replays the factory's past work with the new rules.

![The Setup page, block This gateway: Triager runs here and Merger runs here ticked](setup-page.png)
<!-- picture: 2 setup-gateway, gitlab, trial shots-20261122, bundle 37677dc6 -->

Each repository's Merging and triage block, on the Setup page of the factory gateway, is where
you turn its triager and its merger on ("Triages here" and "Merges here"). The picture shows the
release before 0.4, when these were switches of the whole gateway.

A path the rules list as a *gate path* waits for a person in every tier, automatic merging or
not. "Waits for you" means it waits for an approval by a person in `humans`; when `humans`
holds several logins, any one of them may give it.

### The words of the next pages

**Readiness levels.** Before the factory takes issues, the readiness check (the skill
`repo-readiness`) gives the repository two levels.

- **Start**: can an agent learn what it is about to change? Its steps are `none`, `map` (S1-S2:
  an entry point and areas), `contracts` (plus S3-S5: a contract per area, an architecture
  overview and recorded decisions) and `verified` (plus S6-S8: terms, docs that match the code,
  and the question test). The **question test** (S8): a fresh agent that has only the docs answers
  15 questions taken from recent changes.
- **Finish**: can an agent prove its change from its own copy of the code? Its steps are
  `not ready`, `change and verify` (F1-F8: clean install, build, tests run, tests are stable, one
  fast check, a clean worktree, worktrees that do not interfere, local checks that match CI) and
  `see it run` (F9-F11, plus F12 when the project has a user interface).

The Finish level `change and verify` lets T1 and T2 start; the Start level `contracts` lets T3
and T4 start.

**The five tiers**, as the installer's own `factory.yml` names them (your repository's file may
have only the first four):

- **T1 Fix**: the code contradicts a line of its documentation, and the change brings it back.
- **T2 Addition**: a small new option, value or field, or a fix with nothing left to decide.
- **T3 Behaviour change**: what existing behaviour becomes is open, so a person decides it in a
  design.
- **T4 New concept**: something the product did not have, such as a new area.
- **T5 Factory**: a change to the factory's own rules.

**Install modes**, the three ways the install agent works on your repository:

- **Configure**: a repository with history but not busy. The agent sets the factory up and then
  configures it in one chat (pages 02 and 03).
- **Start**: a new repository that has only the code host's first commit. The agent writes the
  skeleton and the factory's rules, then hands the first version to a design.
- **Onboard**: a busy repository (open issues and merge requests of people, daily merges) with
  no `factory.yml`. The agent runs the readiness check and the configuration on a mirror first,
  and brings the result as one merge request.

**Approval modes**, on the button under a chat's message box:

- **Normal**: each command of the agent waits for a card (**Allow once**, **Trust**, **Reject**);
  a card nobody answers is declined after 10 minutes.
- **Trust**: the agent runs its commands without asking each time; you choose it for the chat
  you install from.
- **YOLO**: no approval cards at all, for good. Every chat of the factory gateway runs so, since
  no person sits at it after the setup. Kiro Crew's own safety rules still refuse what they
  forbid.

## What you have now

- The words of the factory: you, your own gateway, the factory gateway, the crews, the triager,
  the merger, the code host and the factory's rules.
- The way one issue goes from open to merged.
- For each tier, whether it merges alone or waits for you.

```mermaid
flowchart LR
  I["Issue"] --> T["Triager: tier"] --> C["Crew: merge request"] --> K["Checks and reviews"] --> A{"Tier asks for a person?"}
  A -->|yes| Y["You approve"] --> M["Merger merges"]
  A -->|no| M
```
