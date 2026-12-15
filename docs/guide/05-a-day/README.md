# A day with the factory

**Work in:** the code host's web pages and the factory gateway's dashboard (Issue Radar EE and Factory Costs) · **Before you start:** the factory runs on a repository: [Install, a new project](../03-new-project/) or [Install, an existing repository](../04-existing-repository/) reached its end

> **Pictures from GitLab.** The pictures on this page were taken on GitLab. On GitHub, a merge request is
> a pull request, and the same buttons are on the pull request's page. GitHub pictures come with
> a later release.

This page follows one ordinary day: you hand the factory an issue, see where it goes, and see what
waits for you. You learn what merges by itself, where the factory asks you something, and what the
day cost. The words come from [What the factory is](../01-what-it-is/); its section "The tiers" says
which tier merges alone.

You're done when an issue you filed is merged, and Factory Costs shows what it cost.

```mermaid
stateDiagram-v2
  [*] --> Open: you file the issue
  Open --> Sorted: the triager sets its tier
  Sorted --> InWork: a crew takes it
  InWork --> NeedsYou: the crew asks, with the label crew needs human
  NeedsYou --> InWork: you answer and remove the label
  InWork --> Checked: the crew's merge request passed its checks
  Checked --> Merged: a tier that merges alone, the merger merges
  Checked --> WaitsForYou: a tier that waits, the merger waits
  WaitsForYou --> Merged: you approve, the merger merges
  Merged --> [*]
```

## Step 1: File an issue

An issue is how you hand the factory work. The factory takes issues of this one repository only,
and nothing else starts its work.

**Do.** On the code host, open the repository's issues and make a new one. For a first day, ask
for a small change you can check yourself in a minute, such as a wrong sentence in the docs. Write
in the title what should change, and in the description what happens today, what should happen
instead, and how you can tell. Give it no label: the triager sets the tier.

**You should see:** at once, the issue on the code host with no label yet. Within ten minutes, its
number on Issue Radar EE's Overview in the factory gateway's dashboard, under **Recently updated**.
The Overview reads the list again by itself; reload the page to see the issue at once (in our
November 2026 walk an Overview left open showed it only after a reload).

**Compare:** the issue's number on the code host with the number under **Recently updated**.

<details>
<summary>If it went wrong</summary>

- The issue is not on the Overview after you reloaded it. Open **Settings** on the left side of
  Issue Radar EE, then **Setup** (the gateway's own Settings have no Setup): step 1 names the
  repository the factory serves. An issue of another repository is not the factory's.
- You gave the issue a `tier::` label yourself. The triager then leaves it alone and the tier is
  yours. To have the triager read it again, add the label `factory::for_triage`.

</details>

## Step 2: Read the triage comment

The triager reads each new issue, gives it one tier label and writes one comment that says why. The
tier decides how much you approve ([The tiers](../01-what-it-is/#the-tiers)).

**Do.** On the code host, open the issue again and read the triager's comment.

**You should see:** within two minutes, one label `tier::<n>` on the issue, and one new comment by
the triager's account (a bot login of the code host). The comment names the same tier, says why,
and says whether a person must decide something; for example: **Triage: tier::2 (Addition).** ...
Decision: none. A T2 with open choices also lists them, for the crew to ask.

**Compare:** the tier label on the issue with the tier the triager's comment names.

<details>
<summary>If it went wrong</summary>

- No label and no comment after ten minutes. On the Setup page, the block of this gateway must have
  "Triager runs here" ticked. If it is ticked, the issue may already carry a label the triager
  does not touch (step 1).
- No tier label, and a comment with a question. The triager could not decide. Issue Radar EE lists
  it under **Needs you**, group **Answer**, as "Triage could not decide a tier", with the buttons
  **Set the tier** and **Ask the reporter**: set it there. Or answer the question on the issue,
  then remove the label `crew: needs human`: while it is on, the issue waits for you.
- A tier with a design (T3 and up). The issue is under **Needs you**, group **Design**, and its page
  shows **Design in chat**: you write the design in that chat and hand it over there.
- You think the tier is wrong. Change the label yourself, or add `factory::for_triage` and say why
  in a comment, so that the triager reads it again.

</details>

## Step 3: Watch a small issue merge

A crew takes the issue, writes the change and its tests on a branch, and opens a merge request. The
code host's checks run on it, with the two AI reviews. When they pass and the tier merges alone,
the merger merges it, and nobody is asked.

**Do.** Watch the tile **In progress** on Issue Radar EE's Overview. On the code host, open the
merge request the crew opened for the issue: its comment on the issue links it, and the merge request
names the issue.

**You should see:** within five minutes, the label `crew: in progress` on the issue, the crew's
comment with its merge request, and **In progress 1** on the Overview. Within ten minutes, both AI
reviews on the merge request. Within fifteen minutes, the merger's note: that it merged, or why it
waits.

![Issue Radar EE's list of issues: the test issue with the labels crew: in progress and tier::2](radar-in-work.png)
<!-- picture: 2 radar-in-work, gitlab, trial 20261128-fornax7, bundle 30b191e04932 -->

![The merge request's timeline: an AI review's PASS and the merger's note](mr-reviews.png)
<!-- picture: 2 mr-reviews, gitlab, trial 20261128-fornax7, bundle c51c0d8091de -->

**Compare:** the tier the merger names in its note with the tier label of step 2.

<details>
<summary>If it went wrong</summary>

- The merger's note says the tier "is not merged alone: a person approves the merge request". T1
  waits until you turn its automatic merging on, and T2 waits unless the owner turned it on in
  `factory.yml`. A change to a gate path waits in every tier. Go on with step 4.
- An AI review has a blocking finding. The crew reads it and pushes a fix. You need to do nothing
  unless the crew asks (step 5).
- No crew takes the issue in an hour. The Crews page shows which tiers each crew takes, and
  whether it is paused.
- The Overview has a line that the factory is stopped, or that it drains, on this gateway. A
  gateway that drains or is stopped takes no new issue. Choose **Resume** on that line.

</details>

## Step 4: Approve a merge request that waits for you

> **Your own part.** An approval is a person's word that the change may go in. The factory counts
> only the approval of a login in `humans`, so no agent gives it for you.

**Do.** If the merger merged the merge request of step 3 without you, skip this step: your tier
merges alone. Otherwise, on the code host, open the merge request of step 3, read the change, and
approve it.

**You should see:** within ten minutes after you approved, the merger's note that it merged, and
the issue closed. Before you approve: the merger's note that the tier "is not merged alone: a
person approves the merge request"; the line "1 waits for approval" on the Overview's tile
**In progress**; and in the block **Needs you**, group **Approve**, a row for the merge request
with its number, "closes #<issue>", the crew, its title, its tier, "checks passed", each AI
review's verdict and the button **Approve**.

![Issue Radar EE's Needs you block: the merge request under Approve, with its checks, both reviews and the button Approve](needs-you.png)
<!-- picture: 2 needs-you, gitlab, trial 20261128-fornax7, bundle c51c0d8091de -->

**Compare:** the login that approved, on the merge request, with a login in `humans` of
`factory.yml`.

<details>
<summary>If it went wrong</summary>

- You approved, and nothing merges. A new commit after your approval needs a new one: the merger
  counts an approval at the merge request's last commit only. Approve again.
- The merge request still waits after your approval at its last commit. Your login may not be in
  `humans`: only those logins count, and the owner adds yours in `factory.yml`.
- You chose **Approve** on the row in **Needs you**, and the row says "Still not merged". That
  button approves as the account the factory gateway signs in to the code host with (its operator
  account). It counts only when that login is in `humans`. Read the merger's note on the merge
  request for why it waits; to approve as yourself, approve on the code host.

</details>

## Step 5: Answer a crew that asks you

A crew that needs a decision it cannot make labels the issue `crew: needs human` and asks on the
issue. It does not wait for you: it goes on with other work, and the issue waits.

**Do.** If no crew asked you anything, there is no row under **Answer**: skip this step, and come
back to it on the day a crew asks. Otherwise, on Issue Radar EE's Overview, find the block
**Needs you**, group **Answer**. Open the issue from its row, answer the crew's comment on the issue, then remove the label `crew: needs human`.

**You should see:** within a minute of the crew's question, a row under **Answer** that says
"Crew &lt;name&gt; asks:" and the question, with a button **Answer**. Within five minutes after
you removed the label, the row gone and the crew working on the issue again.

**Compare:** the crew's question with the decision in your answer: one answer for each question.

<details>
<summary>If it went wrong</summary>

- You answered, and the crew does not come back. Removing the label is what hands the issue back;
  a comment alone wakes nobody. Remove `crew: needs human`.
- The row says the crew needs you to fix something and there is nothing to answer. A crew cannot do
  it alone: the row says what to repair, often an account or a key on the Setup page.

</details>

## Step 6: Read what the day cost

Factory Costs shows the Kiro credits the factory spent: for each issue, each stage and each model,
the crews' turns and the AI reviews in the checks. Part of the spend belongs to no issue, such as
the crews' patrols while they wait.

**Do.** In the factory gateway's dashboard, open Factory Costs and press **Refresh**.

**You should see:** within a minute, **Spent today** with the day's dollars and credits, and
**Cost per issue** with a row for the issue of step 1. Factory Costs has no connection of its
own: it reads each repository Issue Radar EE serves, the way the radar reads it.

![Factory Costs: Spent today, and Cost per issue with the day's issue](costs.png)
<!-- picture: 2 costs, gitlab, trial 20261128-fornax7, bundle 40f9a33445d9 -->

**Compare:** the issue's number in **Cost per issue** with the issue of step 1.

<details>
<summary>If it went wrong</summary>

- A line says the code host "could not be read", and numbers show "needs the code host". The
  line says why and what to do: sign in again, check that this computer reaches the code host,
  or check the repository and its read account on Issue Radar EE's Setup page. Then choose
  **Refresh**.
- A line says "No repository to read". Issue Radar EE serves no repository on this gateway yet:
  connect one there first.
- A run counts as unknown. Runs that ended before a cost was reported count as unknown, not as
  zero.

</details>

## What you have now

- An issue you filed, sorted by the triager, worked by a crew and merged.
- The places where the factory waits for you: the merger's note on a merge request, and the block
  **Needs you** on Issue Radar EE's Overview, with its groups **Stopped**, **Approve**, **Fix**,
  **Answer** and **Design**.
- What the day cost, per issue, on Factory Costs.
- If you want it, a daily digest: ask the agent in the factory gateway's chat. Once a day it says
  what merged, what waits for a person, which issues carry `crew: needs human`, and what is stuck.

```mermaid
flowchart LR
  I[Your issue] --> T[Triager: tier]
  T --> C[Crew: merge request]
  C --> M{Tier}
  M -->|merges alone| D[Merged]
  M -->|waits| A[Your approval] --> D
  C -. question .-> Y[You answer] -.-> C
  D --> F[Factory Costs]
```
