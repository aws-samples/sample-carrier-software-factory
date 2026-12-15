# Upgrade

**Work in:** your own terminal, your own gateway's chat, the factory gateway's chat, and the code host · **Before you start:** a factory runs, from [Install, a new project](../03-new-project/) or [Install, an existing repository](../04-existing-repository/); the tag of the new release, such as `v0.2.6`, from whoever gave you the factory; on the machine of the factory gateway, `uv`, `git`, `zip` and git's access to the installer's repository on github.com (Step 1)

> **Pictures from GitLab.** The pictures on this page were taken on GitLab. On GitHub, a merge request is
> a pull request, and the same buttons are on the pull request's page. GitHub pictures come with
> a later release.

This page brings the factory to a new release in two parts. First the factory gateway gets the
new release: `carrier` checks it, stops the factory, installs it and resumes it. Then the
factory gateway's agent brings the repository's copy of the factory's files to the same
release, in one merge request that a person approves and merges.

You're done when the factory gateway runs the new release and the merge request of the upgrade
is merged.

A *factory gateway* is a copy of Kiro Crew where the factory runs. Your *own gateway* is the
Kiro Crew you use every day; its agent plans the first part with you. `carrier` is the command
that installs and upgrades factory gateways. The *crews* take the issues and the *merger*
merges what passed. An *added gateway* is a second factory gateway of the same repository
([Add a factory gateway](../07-add/)). Every word is on [What the factory is](../01-what-it-is/).

> **Note.** The factory gateway's Overview can also say "Version `<version>` is out." with an
> **Update** button. That line and its button work only for a gateway whose repository is on
> the installer's own GitLab and whose read account may see the installer's project. Elsewhere
> the Overview says in one line why it could not read the release channel. A gateway installed
> from a release with no update channel, such as the first release on GitHub, is never told of a
> newer release: its Overview says "This install has no update channel", and `carrier upgrade`
> on the release it already runs says the same and prints the install line. To upgrade it, run
> the install line of Step 1 at the newer release's tag, then go on from Step 2. This page works on
> every gateway. Without access to the installer's repository on github.com you cannot get the
> new `carrier`: upgrade from the release's zip by hand, as [the EE install guide](../../../apps/issue-radar-ee/INSTALL.md)
> says in "Upgrade the factory gateway".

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
  Z["carrier of the new release, in your own terminal"] -->|"carrier upgrade, after your yes"| G2
  G2 -->|"one merge request, opened by the factory gateway's agent, approved and merged by a person"| R2
  G1 -.-> G2
  R1 -.-> R2
```

## Step 1: Get the new carrier

> **Your own part.** `carrier` comes straight from the installer's repository on GitHub, at the
> tag of the release. Until that repository is public, git fetches it over HTTPS as your own
> GitHub account, which no agent has, so you run this line yourself, on the machine of the
> factory gateway.

**Do.** In your own terminal, run:

<!-- held-by: skills/kirocrew-factory/setup.md -->
```bash
uv tool install --python 3.12 --force "git+https://github.com/aws-samples/sample-carrier-software-factory@vX.Y.Z#subdirectory=carrier"
```

- `vX.Y.Z`: the tag of the new release, such as `v0.2.6`.

While the repository is private, git must sign in as a GitHub account that can see it: `gh auth
login`, then `gh auth setup-git`. `git ls-remote
https://github.com/aws-samples/sample-carrier-software-factory` should list the release tags.

**You should see:** within a minute, uv says "Installed 1 executable: carrier". The version
uv names for `carrier-cli` is the program's own and can differ from the tag; the line names the
tag's commit after the `@`.

**Compare:** in the same terminal, `carrier` with nothing after it lists the factory gateways of
this machine. The gateway you upgrade is among them.

<details>
<summary>If it went wrong</summary>

- `uv` is not found. Install it as [uv's own page](https://docs.astral.sh/uv/getting-started/installation/)
  says, open a new terminal, and run the line again.
- uv says git could not read the repository on github.com, or the tag was not found. Check the
  tag with whoever gave you the factory, and check git's sign-in as above. Without access to the
  repository, upgrade from the release's zip, as the note at the top of this page says.

</details>

## Step 2: Ask for the upgrade

The agent of your own gateway finds the factory gateway and plans the upgrade with you. On the
first gateway (the one that triages and merges) it first asks whether every added gateway is
upgraded already: the added gateways go first, the first gateway last.

**Do.** In your own gateway's chat, say:

<!-- held-by: skills/kirocrew-factory/upgrade.md -->
```text
upgrade my factory gateway to <release>. When it suits: let the running crew turns end first.
```

- `<release>`: the tag of Step 1, such as `v0.2.6`.

To cut the running turns at once instead, say "right now" in place of the second sentence: what
those turns had not written is lost.

**You should see:** within a few minutes, the agent asks you to open `UPGRADE-NOTE.md` of the
installer's repository at the new tag on the code host and to paste its part "What changed" into
the chat; it cannot read the code host as you. Then it shows you that part, the release you
upgrade from and the mode, and waits for your yes: answer "yes" or
choose the choice that says yes. When there are several factory gateways on this machine, it
first asks which one. The agent may ask more; answer what you know, and say "you decide" for the
rest.

**Compare:** the release the agent names with the tag of Step 1.

<details>
<summary>If it went wrong</summary>

- The plan says the Kiro Crew of the factory gateway changes, such as "0.12.1 → 0.13.1 (core
  replaced)". That is expected when the release is built for a newer Kiro Crew: the upgrade
  installs it and keeps the old one until the new gateway passed its check. The machine needs
  the network for it.
- On the first gateway you have an added gateway that runs the old release. Answer "not yet",
  upgrade the added gateway first with this page, then come back to the first one.
- The agent asks whether it should wait until it suits or go right now. Answer one of the two:
  it never picks for you.

</details>

## Step 3: Run the upgrade

> **Your own part.** The agent of your own gateway cannot upgrade the factory gateway by itself:
> the upgrade signs in to the factory gateway with its dashboard token, and Kiro Crew stops an
> agent from making one. So after your yes the agent gives you the command, and you run it in
> your own terminal.

**Do.** In your own terminal, run the command the agent gave you. It has this form:

<!-- held-by: skills/kirocrew-factory/upgrade.md -->
```bash
carrier upgrade <home> --wait-quiet 25
```

- `<home>`: the factory gateway's name or home, as the agent named it, such as
  `kirocrew-factory`.

`--wait-quiet 25` stops the wait for the crews after 25 minutes. With "right now" in Step 2 the
command is `carrier upgrade <home> --force` instead: it names the turns it cuts first.

When the command has ended, paste its last line into your own gateway's chat.

**You should see:** within 30 minutes, the first line says the release is checked and names the
release it upgrades from. When the release is built for a newer Kiro Crew, the next line says
so and that the upgrade replaces the core. While the crews finish their turns, it says how many still run, and the
factory gateway's Overview shows the line that the factory is paused. Then it installs, checks
and resumes the factory; the paused line is gone, and **Pause** and **Force pause** are back, and
**Drain** too on a gateway that can drain. Before its last line, the command names each repository
whose copy of the factory is older, with the phrase of Step 5. After you paste the last line, the
agent tells you how the upgrade ended and the same phrase.

![The factory gateway's Overview after the upgrade, naming the release it runs](release.png)
<!-- picture: B release, gitlab, trial 20261213-walks719, bundle bfa21f86081c -->

**Compare:** the command's last line is `carrier: <name> on port <port> runs <release>; setup
check: no problem.`, with the tag of Step 1 as `<release>`.

<details>
<summary>If it went wrong</summary>

- You want to call it off while it waits for the crews. Press Ctrl-C: nothing is installed and
  the factory works again.
- It says crews still worked when the 25 minutes ended, and nothing was changed: the factory
  works again. Run it again later, or with `--force`.
- It names a step that failed, and the previous release runs again. The factory works as
  before: tell whoever gave you the release which step and what the command printed.
- It says the new release runs but did not take the Resume. Choose **Resume** on the factory
  gateway's Overview ([Pause and resume](../09-stop-and-resume/)).
- It says the factory stays stopped: you had paused it before the upgrade. The upgrade never
  resumes a factory you paused. Choose **Resume** when you want it to work again.
- It says Drain was not taken again on a gateway that drained. Choose **Drain** on the Overview.
- It says the home is of the old sandbox kind. Nothing was changed: run the converting command it
  names, then run the upgrade again.
- Anything else: see [When something goes wrong](../11-when-it-goes-wrong/).

</details>

## Step 4: Sign in on the gateway machine

> **Your own part.** From this release a chat of the factory gateway acts on the code host as
> you, with your own sign-in on its machine. The crews, the triager and the merger keep their
> own accounts. A sign-in is yours to make; no agent types it.

**Do.** In your own terminal, as the user that runs the factory gateway, sign in to the code
host. On GitLab, `glab auth login`; on GitHub, `gh auth login`. Then run:

<!-- held-by: skills/kirocrew-factory/upgrade.md -->
```bash
carrier check <home>
```

- `<home>`: the home of Step 3.

**You should see:** within a minute, the sign-in says you are logged in. `carrier check` starts
with `== this machine`; the first line under it names the gateway it checks, then its checks.

**Compare:** the first line under `== this machine` names the factory gateway of Step 3, and
`carrier check` lists no problem.

<details>
<summary>If it went wrong</summary>

- `carrier check` reports `shims_not_first_in_login_shell`. Add the one line it prints to your
  shell's start file, open a new terminal, and run it again.
- It says the home keeps no copy of its release. The upgrade of Step 3 has not ended yet: wait
  for its last line.

</details>

## Step 5: Finish the upgrade in the repository

The repository holds its own copy of the factory's files. The factory gateway's agent brings
that copy to the new release in one merge request, and keeps every change the repository made
to it. Do this step once per repository, after every gateway of the factory is upgraded. Every
gateway names the phrase after its upgrade; saying it a second time changes nothing.

**Do.** In the factory gateway's chat, say:

<!-- held-by: skills/kirocrew-factory/upgrade.md -->
```text
finish the upgrade on <repository>.
```

- `<repository>`: the repository the agent named at the end of Step 3, such as
  `my-group/my-project`. With several repositories, say the phrase once for each.

**You should see:** within 15 minutes, a draft merge request of the upgrade on the code host.
Its description lists what this repository changed in the factory's files. When the release's note asks for a change by hand (for example a paragraph in
`AGENTS.md`), the agent makes it in the same merge request. When its pipeline is green, the
agent marks it ready and asks you to approve it. The agent may ask more; answer what you know,
and say "you decide" for the rest.

**Compare:** the merge request's pipeline on the code host is green, or its only failed job is
the AI reviews your override comments cover; the merge request is no longer marked **Draft**.

<details>
<summary>If it went wrong</summary>

- The agent says the upgrade stopped on files that both the repository and the new release
  changed in the same lines. Nothing was changed. The agent names the files: bring the new
  release's change into them with the agent, one file at a time.
- An AI review blocks a file of the factory's own package. The agent says so and fixes it in the
  merge request, at most three times. A security, crash or data-loss finding, or one about code
  the merge request can change that runs in the factory's job with the Kiro key, it fixes however
  long it takes, and never offers an override for it. If a review still blocks on anything else,
  the agent gives you one comment
  `/factory override ai-review ...` for each review that blocks, to post on the merge request
  yourself: post them and say "posted". Those reviews' jobs then stay failed on the code host,
  under your override.
- The merge request's pipeline is red for another reason and it stays a draft. The default branch
  is not touched: see [When something goes wrong](../11-when-it-goes-wrong/).
- The agent stops and asks you to sign in to the code host. Do Step 4, then say the phrase again.
- The agent stops before its commit and says the repository's copy of the factory's files is
  newer than the release, such as a `.kcfactory/PACKAGE` that names a `stand-` build, and that
  the upgrade would take changes out. Nothing was pushed. Keep the default branch as it is: the
  factory gateway works with it. Do this step again with a release newer than that copy.

</details>

## Step 6: Approve and merge

> **Your own part.** The merge request changes the factory's own files, the rules that judge
> every other merge request. So a person approves it and merges it, and no agent does.

**Do.** On the code host, open the merge request of Step 5, choose **Approve**, then **Merge**.
When the project forbids approving your own merge request, another person of the factory
approves it. On GitHub with only you among the factory's people, GitHub lets no author approve:
merge it through the ruleset's bypass, once its pipeline is green and the merger's only refusal
left is a person's approval. A private repository on GitHub Free has no ruleset and so no bypass: there, merge it with the pull request's own merge button.

Then, in the factory gateway's chat of Step 5, say "merged". The agent does not see the merge on
its own.

**You should see:** within a few minutes of your "merged", the agent reports the release that now
runs, the merge request, and that the default branch's pipeline is green.

**Compare:** on the code host, the file `.kcfactory/PACKAGE` on the default branch: its line
`tag` names the release of Step 1.

<details>
<summary>If it went wrong</summary>

- The code host offers no **Approve** to you. You opened the merge request through your own
  sign-in: ask another person of the factory to approve it. On GitHub with only you among the
  factory's people, merge it through the ruleset's bypass, as the Do above says, or with the
  merge button on a private repository on GitHub Free, which has no ruleset.
- The agent says the default branch's pipeline is red after the merge, and opens a merge request
  that reverts it. The factory gateway stays on the new release: approve and merge the revert as
  you did the upgrade, and tell whoever gave you the release what the agent said.

</details>

## Step 7: Watch an issue merge

A first issue after the upgrade shows that the crews, the reviews and the merger work on the
new release as they did before.

**Do.** On the code host, open a small issue in the repository, then watch it on the Issue
Radar page of the factory gateway.

**You should see:** within 20 minutes for a small issue, the triager gives it its tier, a crew
takes it and opens a merge request, and both reviews pass. When the tier waits for a person
(`tier::2`), approve the merge request on the code host; then the merger merges it, and the
issue is closed on the code host and leaves the Issue Radar page's list of open issues.

![The test issue's merge request with the merger's notes: it waits for a person, then it merged](mr-reviews.png)
<!-- picture: B mr-reviews, gitlab, trial 20261128-fornax7, bundle c51c0d8091de -->

**Compare:** the account of the merger's note on the code host with the one that merged before
the upgrade: it is the same.

<details>
<summary>If it went wrong</summary>

- No crew takes the issue: see [When something goes wrong](../11-when-it-goes-wrong/).

</details>

## What you have now

- The factory gateway runs the new release, with the same crews and settings as before.
- A chat of the factory gateway acts on the code host with your own sign-in.
- The repository's copy of the factory's files is of the new release, merged in one merge
  request a person approved.

```mermaid
flowchart LR
  G["Factory gateway: the new release"] -->|"merge requests and merges"| H[(Code host)]
  H --> R["Repository: .kcfactory/PACKAGE names the new release"]
```
