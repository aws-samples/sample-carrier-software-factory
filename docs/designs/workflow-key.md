# The Kiro key and the workflow files a branch brings, on each GitHub plan

- Status: draft for the owner's approval (#706). It changes the factory's own rules, so it is a
  short design: each section is short.
- Code read on `beta/v0.2` at `b058a3ea` (2026-12-11). GitHub facts are from GitHub's docs on
  2026-12-11, named in "Code references"; the text points at them as (ref N).
- It starts from what "Jobs that hold the Kiro key read their scripts and packages only from the
  default branch, and the template says plainly what stays open" (#666) promises: the jobs that
  hold the key read their scripts and packages from the default branch. Its steps are opened
  only after this design and #666 have merged.

## Summary

The *factory* is the set of agents and programs that work on a person's repository. Its
*crews* each take one issue and push a branch. Its *merger* merges a pull request when its
rules hold. Its two *AI review* jobs call a model with the person's Kiro API key, the secret
`KIRO_API_KEY`; this design calls them the *keyed jobs*.

On GitHub a branch can bring its own workflow file, and a `pull_request` run uses the file the
branch carries. Today such a file can get the key: on a private repository of a free account
the key is a repository secret that any workflow can read, and on other plans any workflow can
name the environment `factory` that holds it. The crews' GitHub Apps may push workflow files
(#570).

When this is built:

1. On every plan that has environments, the keyed jobs run on `pull_request_target`, from the
   default branch's copy of `.github/workflows/factory.yml`, and the environment `factory`
   lets in only the default branch. A workflow file that a branch brings cannot get the key.
2. On a private repository of a free account (GitHub documents no environments there; one run
   had one, and its "Deployment branches and tags" setting, limited to the default branch,
   refused a branch's own workflow, #755: the factory makes it there too where GitHub lets
   it, and counts on it as if it were not), the path stays open, and it is
   a limit the person accepts in writing, with a key made only for the checks. It cannot be
   closed there: a crew can push straight to that default branch, whose scripts the keyed jobs
   run.
3. The factory reads the repository's settings and tells the person which of the two holds.

| GitHub plan | Environments on a private repository | Choice |
|---|---|---|
| Public repository, any plan | yes | environment + `pull_request_target` |
| Pro (personal account) | yes | environment + `pull_request_target` |
| Team or Enterprise (organisation) | yes | environment + `pull_request_target` |
| Free (personal account or organisation), private | no, by GitHub's docs (one run had one, #755: tried, not counted on) | limit accepted in writing + CI-only key |

## Motivation

The release states this path as a known limit (R-08a, R-03). The owner ruled that the release
does not wait for this design (#706).

- The template says the repository's own workflows "never" get the key (ref 1). That is true
  only while no branch changes a workflow file.
- Workflow files are among the files whose change a person must approve before it merges. That
  approval stops the merge of a workflow change, not a run of it on its branch (ref 1).
- A crew's App and the merger's App get Workflows: write by default (ref 3, #570), so a crew
  can push a branch that adds or edits a workflow file.
- GitHub matches an environment's branch rule against the run's `GITHUB_REF` (ref 6). For a
  `pull_request` run that is `refs/pull/<n>/merge` (ref 7). So the limit the template's header
  advises today ("Limit the environment's deployment branches", ref 1) also stops the factory's
  own review jobs, which run on `pull_request`. That answers the issue's "Not checked" line on
  paper; step 1 checks it on a test repository.

## Goals

- On a plan with environments, no workflow file outside the default branch can get the key,
  whoever pushed it, while the factory's own reviews keep running on every pull request.
- On a plan where GitHub documents no environments, the person knows the limit before they set the key, and the
  key's cost and use are capped and watched.
- The factory tells the two cases apart and says what is missing.

## Non-goals

- GitLab. Its Free tier has the same limit, already stated in `go-live.md` (ref 4).
- Pull requests from forks: they never get the key today, and they still do not.
- Secrets other than `KIRO_API_KEY`, and the repository's own workflows that do not name it.
- People with write access to the repository. They may change any workflow; the factory trusts
  them.
- Closing the unprotected default branch of a private free repository. Before any crew starts,
  the person already accepts that limit in writing (ref 4).

## Terms

- *Keyed job*: a job of `.github/workflows/factory.yml` that holds `KIRO_API_KEY`:
  `ai-review-a` and `ai-review-b` today.
- *Environment `factory`*: the GitHub environment whose secret the keyed jobs read (ref 1).
- *Branch rule*: the environment's "Deployment branches and tags" setting (ref 6).
- *E plan*: a repository whose plan has environments: public on any plan, or private on Pro,
  Team or Enterprise (ref 6).
- *F plan*: a private repository of a free personal account or free organisation, with no
  environments by GitHub's docs (one run had one, #755).
- *CI-only key*: a Kiro API key of a Kiro user that exists only for the factory's checks.
- *Gate path*: a file whose change the merger never merges without a person's approval
  (`gate_paths` in `factory.yml`). The workflow files, the merger and the review are gate paths.
- *Ruleset*: GitHub's rule on the default branch that needs a pull request for every change and
  blocks direct pushes. It exists for public repositories on every plan, and for private ones on
  paid plans (ref 4).
- *Stop rule*: the setup rule that no crew starts until the default branch has a ruleset, or the
  person accepted in writing that it has none, and, on an F plan, accepted that the key is a
  repository secret (`go-live.md` step 4, ref 4).
- *Setup pull request*: the first pull request, which adds the factory to the repository.
- *Bootstrap*: the setup pull request's run of its own copy of the factory, allowed only when the
  owner or a member opened it (ref 1). Later pull requests run the default branch's copy.
- *Factory gateway*: the machine and service the crews and the merger run on. It holds their
  tokens.
- *Setup page*: the factory's dashboard page where the person connects a repository and sees
  what is missing.
- *Setup check*: the factory's read of a repository's settings, run on the factory gateway as
  the merger and shown on the Setup page. Each finding is a warning: it is shown, and nothing
  stops.
- *Forge gate*: a rule of the code host that every merge needs a person's approval, so the
  merger cannot merge alone (code: `ee_forge_gate.py`). The setup check reports it as
  `forge_gate`, a warning; `forge_gate_missing` means the rule is not there, for example because
  the merger's App is on the ruleset's bypass list (ref 4).
- *Factory Costs*: the app that reads each review's cost from the review jobs' artifacts.
- *Check*: a job of `.github/workflows/factory.yml` whose result the merger reads before it
  merges.
- The jobs of that file, each a check:
  - `factory-tier`: reads the pull request's tier and scope and lists the checks it needs. No key.
  - `factory-docs`: checks that the docs the pull request changes name files that exist. No key.
  - `repo-wide-merge`: runs the repository's own tests on the pull request merged with its base.
    It runs the pull request's code, so it holds no key.
  - `ai-review-a`, `ai-review-b`: the two AI reviews, one per model. The keyed jobs.
  - `review-comment-a`, `review-comment-b`: post each review as a comment on the pull request
    from its artifact. No key; they may write comments.
- *Configure* and *upgrade*: the factory's procedures that write `.github/workflows/factory.yml`
  into a repository (configure, at setup) and bring a newer template into it later (upgrade).

## Design

### 1. E plans: the keyed jobs run from the default branch

The file `.github/workflows/factory.yml` listens to both events. Which job runs on which:

| Job | `pull_request` run | `pull_request_target` run |
|---|---|---|
| `factory-tier` | yes | yes (the keyed jobs need its outputs) |
| `factory-docs` | yes | no |
| `repo-wide-merge` | yes | no |
| `ai-review-a`, `ai-review-b` | only for the bootstrap (section 2) | yes, except for a fork |
| `review-comment-a`, `review-comment-b` | with the reviews of that run | with the reviews of that run |

`factory-tier` reports `bootstrap: yes` when the default branch holds no copy of the factory,
the test the template already makes today (ref 1). The keyed jobs' condition is:

1. on `pull_request_target`: the pull request comes from this repository, not a fork;
2. on `pull_request`: `factory-tier` reported `bootstrap: yes`, and the owner or a member opened
   the pull request.

A branch's own file can rewrite the second condition, since a `pull_request` run uses the
branch's file. That does not reach the key: after setup the branch rule refuses every
`pull_request` run (section 2), and during setup no crew runs.

What `pull_request_target` changes (ref 7, ref 8):

- The run uses the workflow file of the **default branch**, and `GITHUB_REF` is the default
  branch, also for a pull request into a feature branch. A pull request cannot change the steps
  of a keyed job.
- It gives secrets to a pull request from a fork. Each keyed job gets a job-level
  `if: github.event.pull_request.head.repo.full_name == github.repository`, so a fork still
  gets no key and no review, as today.
- The code the jobs check out is the same as today: the pull request's head, by
  `ref: head.sha`, read as data. After #666 no file of it runs in a keyed job: the scripts and
  packages come from the default branch, and the review agent reads a copy as a separate user
  (ref 5). This rule is now what keeps the key safe, so step 1 tests it.
- No cache action in a keyed job: under `pull_request_target` a cache is the default branch's,
  and a pull request could fill it.
- The token keeps the permissions each job names today; the top-level `contents: read` stays.

What reaches the key, before and after, for a crew branch that adds a workflow file naming
`factory`:

```mermaid
flowchart LR
  subgraph before[Today]
    b1[Crew App pushes branch with its own workflow] --> b2[pull_request run uses the branch's file]
    b2 --> b3[Job names environment factory]
    b3 --> b4[Key given to the job]
  end
  subgraph after[After steps 1 and 2]
    a1[Crew App pushes branch with its own workflow] --> a2[pull_request run uses the branch's file]
    a2 --> a3[Job names environment factory]
    a3 --> a4[GITHUB_REF is refs/pull/n/merge: refused]
    a5[pull_request_target run uses the default branch's file] --> a6[Keyed job names environment factory]
    a6 --> a7[GITHUB_REF is the default branch: key given]
  end
```

### 2. E plans: the environment lets in only the default branch

The branch rule of `factory` is "Selected branches and tags" with one branch rule, the default
branch's name, and no tag rule and no `refs/pull/*/merge` rule. Then:

- a `pull_request` run (`refs/pull/<n>/merge`) cannot enter `factory`, whatever its file says;
- a `push` or `workflow_dispatch` run on any other branch cannot enter it;
- only a run on the default branch can, and the default branch is protected by the ruleset the
  stop rule asks for (ref 4), and its workflow files are gate paths.

The setup pull request is the one exception. The default branch has no workflow yet, so the
`pull_request_target` run does not exist. Its reviews run in its `pull_request` run, by the
bootstrap condition of section 1, from the pull request's own copy, as today. So setup goes in
this order:

1. The person makes the environment `factory` with the key, and no branch rule yet.
2. The setup pull request runs its bootstrap reviews, and the person merges it.
3. The person sets the branch rule of `factory` to the default branch only.
4. The setup check shows `key_env_ok` (section 5).
5. The crews are unpaused (the stop rule).

Crews stay paused until step 5, so no crew branch exists while the rule is open.

```mermaid
sequenceDiagram
  participant P as Person
  participant G as GitHub
  participant F as Factory gateway
  P->>G: 1. make environment factory, set KIRO_API_KEY, no branch rule
  G->>G: 2. setup pull request runs its bootstrap reviews
  P->>G: 2. merge the setup pull request
  P->>G: 3. set the branch rule: the default branch only
  F->>G: 4. setup check reads the environment as the merger
  G-->>F: 4. key_env_ok
  P->>F: 5. unpause the crews
```

### 3. F plans: a limit the person accepts

GitHub documents no environment here, so `KIRO_API_KEY` counts as a repository secret, and any
workflow can read it. One run had the environment and its branch rule worked (#755); the factory
makes it where GitHub lets it, and everything in this section holds either way.
The ruleset is not available either, so a crew's App can push straight to the default branch
(ref 4), and the keyed jobs run the default branch's scripts. Taking Workflows: write from the
crews' Apps would close one path and leave the other one open, so the factory does not take it
(D3). Instead:

- the person accepts the limit in writing before the key is set, as the stop rule asks today;
- the key is a CI-only key (section 4), required here;
- the setup check reports the state (section 5), so it is never silent;
- the ways out stay those of `go-live.md`: make the repository public, get GitHub Pro, or move
  it to a paid organisation (ref 4).

### 4. The CI-only key

A Kiro user made only for the factory's checks generates the key in the Kiro portal (ref 10).
On a Kiro profile with credit pooling, the admin sets that user's usage limit (ref 11). Required
on F plans, recommended on E plans.

To watch it:

1. Read the reviews' total in Factory Costs.
2. Read the same user's usage in the Kiro console, for the same days.
3. When the console shows more than Factory Costs, someone else uses the key: revoke it.

To revoke it (ref 9):

1. Delete the key in the Kiro portal.
2. Generate a new key for the same Kiro user.
3. Set it as `KIRO_API_KEY` of the environment `factory` (on an F plan, of the repository).
4. Retry the review jobs of the open pull requests. Between steps 1 and 3 the reviews fail, with
   the job's error.

Where the key is made, where it is kept, and who reads it:

```mermaid
sequenceDiagram
  participant P as Person
  participant K as Kiro portal
  participant G as GitHub secret store
  participant J as Keyed job
  P->>K: make the CI-only Kiro user, set its usage limit
  K-->>P: new API key
  P->>G: set KIRO_API_KEY (environment factory, or the repository on an F plan)
  G-->>J: key, only to a job the environment lets in
  J->>K: model calls, counted on the CI-only user
  Note over P,K: Watch: Kiro console usage vs Factory Costs
  P->>K: revoke: delete the key
  K-->>P: a new key for the same user
  P->>G: set KIRO_API_KEY again
```

### 5. The setup check

On GitHub, the setup check reads the environment `factory` and its branch rule as the merger
and reports one of:

- `key_env_ok`: the environment exists, its branch rule is "Selected branches and tags" with
  exactly the default branch;
- `key_env_open`: the environment exists, and its rule is "No restriction", "Protected branches
  only", or names more than the default branch. It names the setting to change;
- `key_repository_secret`: no environment `factory` (not made, or GitHub refused it). On an E
  plan it says to make the environment; on an F plan it says to try it, and that the limit is
  accepted in writing either way. On an F plan `key_env_ok` does not lift that acceptance (#755).

All three are warnings, like `forge_gate`: shown on the Setup page, and nothing stops. To read them, the merger's App gets Environments:
Read-only. It cannot change an environment.

## Decisions

- D1. **How does an E plan keep the key from a branch's workflow file?** Options:
  - (a) the branch rule alone. Cost: the factory's reviews run on `pull_request` and are refused
    too (Motivation), so no pull request gets a review.
  - (b) `pull_request_target` alone. Cost: the keyed jobs' own steps are safe, but a branch's own
    `pull_request` file can still name `factory` and get the key.
  - (c) both. Cost: one more setting for the person, and the keyed jobs move to a trigger GitHub
    warns about (ref 8), safe only while they run no code of the pull request.
  Chosen: (c), the only one that closes the path and keeps the reviews.
- D2. **Where do the keyed jobs live once they run on `pull_request_target`?** Options:
  - (a) one file `.github/workflows/factory.yml` with both events, each job on one of them.
    Cost: two runs of one file per head, so the merger has to read each check from the right run.
  - (b) a second file for the keyed jobs. Cost: the merger reads the factory's checks from
    `factory.yml` only (ref 2), so it would need a second file name in every check spec, and
    configure and upgrade would write and compare two files.
  - (c) every job on `pull_request_target`. Cost: `repo-wide-merge` runs the pull request's
    tests, and under `pull_request_target` that code would run with the default branch's cache
    and a token GitHub makes writable by default, the case GitHub warns about (ref 8).
  Chosen: (a). It changes one reader in the merger and nothing in configure or upgrade.
- D3. **Do the crews' and the merger's Apps keep Workflows: write (#570)?** Options:
  - (a) keep it. Cost: on F plans a crew can still bring a workflow file that reads the key.
  - (b) take it away by default and grant it per issue. Cost: every crew task that changes
    `.github/workflows/` waits for a person, and the merger cannot merge such a pull request
    (Alternatives considered). On E plans it closes nothing the branch rule leaves open; on F
    plans the unprotected default branch leaves an equal path open.
  Chosen: (a). Taking the right would cost the crews every workflow task and close nothing.
- D4. **Should the environment `factory` need a person's approval for each job (required
  reviewers)?** Options:
  - (a) no. Cost: none beyond D1.
  - (b) yes. Cost: on Free, Pro and Team it exists for public repositories only (ref 6), and
    where it exists each review waits for a person's click, so the factory no longer runs alone.
  Chosen: (a).
- D5. **When does the person set the branch rule?** Options:
  - (a) set it after the merge (section 2). Cost: one more setting for the person, after the
    merge, and the rule is open while the setup pull request runs, with every crew paused.
  - (b) set it before. Cost: the setup pull request's bootstrap runs on `pull_request`, so its
    reviews could not enter `factory` and would fail; the person would merge with no AI review.
  - (c) no bootstrap review at all. Cost: the same as (b), on purpose.
  Chosen: (a). The setup pull request keeps its reviews, and no crew can push while the rule is
  open.

## Steps

Each step is one merge request into `beta/v0.2`, which the owner approves. Steps 1 and 2 change
gate paths (`templates/github-workflow-factory.yml`, `merger/**`, `ee-permissions.json`), which a
crew changes only in a merge request into the default branch (`AGENTS.md`, "Merging"), and step 3
builds on both. Each "Done when" is checked by running the tests named.

1. **Keyed jobs on `pull_request_target`.** A pull request can no longer change the steps of the
   jobs that hold the key, and the factory's reviews keep running once the environment lets in
   only the default branch. Build: section 1 and D2 in the template, its header, and the
   merger's reading of the review checks. Done when `tests/test_templates.py` shows: the jobs
   run on the events of the table in section 1; on `pull_request_target` the keyed jobs have the
   fork condition and no cache action, and no step of a keyed job runs a file of the checkout;
   on `pull_request` the keyed jobs run only when `factory-tier` reports `bootstrap: yes`, for an
   owner or member, with the pull request's own copy. Merger tests read the
   review checks from the `pull_request_target` run, and for the setup pull request from its
   `pull_request` run. On the GitHub test repository, with the branch
   rule of section 2, a pull request from a crew branch gets both reviews, and a branch that adds
   a `pull_request` workflow naming `factory` gets a job that waits on the environment and never
   runs.
   after: nothing
2. **The setup check reads the environment.** The person sees on the Setup page whether the key
   is safe from a branch's workflow files, and what to change when it is not. Build: section 5,
   the three states, and Environments: Read-only for the merger in `ee_permissions.py` and
   `ee-permissions.json`. Done when setup
   check tests with a fake GitHub show each state, and the generated files are in step with the
   table (the existing check passes).
   after: nothing
3. **The texts.** A person setting up the factory is told, in order, when to set the branch rule,
   and how to make, watch and revoke a CI-only key. Build: `go-live.md` step 3 (the branch rule
   after the setup pull request merges; the CI-only key), the stop rule (`key_env_ok`, or the
   written acceptance and a CI-only key), `configure.md` (the order), and the area docs. Done when the
   skill text tests carry the new lines and `factory-docs` passes.
   after: 1, 2

```mermaid
flowchart TD
  s1[Keyed jobs on pull_request_target]
  s2[Setup check reads the environment]
  s3[The texts]
  s1 --> s3
  s2 --> s3
```

## Backward compatibility

- A repository installed before this keeps its workflow until its next upgrade, which brings the
  new template (`go-live.md`, upgrade step 4). Until then nothing changes.
- On an E plan, an existing repository moves over in this order:
  1. The upgrade's pull request brings the new template. The old keyed jobs, on `pull_request`,
     review it.
  2. The person merges it.
  3. From the next pull request on, the keyed jobs run on `pull_request_target`.
  4. The person sets the branch rule of `factory` to the default branch only. Until then the
     setup check shows `key_env_open`.
  5. The setup check shows `key_env_ok`.
- F plans see no change but the new state in the setup check.
- GitLab is not touched.

## Security considerations

- **What stays open on E plans.** A person with admin rights can deploy past the branch rule (ref
  6); a person who merges a workflow change into the default branch (a gate path, so they approve
  it). The review still reads the pull request's text with the key at hand, as today; the
  confinement is what limits it (ref 5).
- **The default branch is the boundary.** A run on the default branch enters `factory`, so the
  key is as safe as that branch. Without the forge gate the merger's App is on the ruleset's
  bypass list (ref 4), and a crew that reaches the merger's token on the factory gateway could push a
  workflow file there; that is the `forge_gate_missing` limit `go-live.md` already states, and it
  opens the factory's scripts the same way.
- **`pull_request_target` is the trigger GitHub warns about** (ref 8). It is safe here only while
  no code of the pull request runs in a keyed job. Step 1 tests that, and a later change that
  breaks it fails that test.
- **What stays open on F plans.** Any workflow file on any branch, and any script on the
  unprotected default branch, can reach the key. The CI-only key caps the loss to its usage limit
  and the time until someone sees the gap in section 4.

## Alternatives considered

- **Apps without Workflows: write, given per issue** (option 1 of #706). It closes the
  workflow-file path for the factory's accounts, but not for a person, and on F plans not the
  default branch. It breaks: every crew task that changes `.github/workflows/` (the reason for
  #570), the merger's merge of such a pull request, and its update of a branch whose base changed
  a workflow (GitHub refuses an App without the right, ref 12). Upgrades are not affected: the
  person opens them (`go-live.md`, upgrade step 5). Rejected (D3).
- **Required reviewers or a branch rule alone** (option 2). The branch rule alone stops the
  factory's reviews; required reviewers stop the factory from running alone, and exist on Free,
  Pro and Team for public repositories only. Taken only together with option 3 (D1, D4).
- **`pull_request_target` alone** (option 3). It keeps the keyed jobs' own steps safe, but leaves
  the environment open to a branch's `pull_request` file. Taken with the branch rule (D1).
- **A CI-only key alone** (option 4). It caps the loss but closes nothing. Taken on every plan, and
  as the only measure on F plans (section 4).
- **A custom deployment protection rule** that checks the run's workflow file. It exists for
  private repositories on Enterprise only (ref 6), and it needs an App of its own.

## Open questions

None for the owner. Two facts are checked by running, in step 1: that GitHub keeps a job naming
`factory` waiting when its run's `GITHUB_REF` is `refs/pull/<n>/merge`, and that the merger finds
the review checks in the `pull_request_target` run. Whether a Kiro user's usage can be read per
user on an individual (not pooled) subscription was not checked; section 4 then relies on the
usage page of that user's own account.

## Code references

1. `templates/github-workflow-factory.yml`: the header (`pull_request`, never
   `pull_request_target`; the environment `factory`; GitHub Free, where GitHub documents no environments), the
   `on:` block, and the jobs `ai-review-a`, `ai-review-b`, `review-comment-a`, `review-comment-b`.
2. `merger/factory-merger.py`: `FACTORY_WORKFLOW` and the check specs built from it.
3. `apps/issue-radar-ee/src/kirocrew_ee/issue_radar/backend/ee_permissions.py`: the rows
   `MERGER` and `CREW` (#570).
4. `skills/kirocrew-factory/go-live.md`: step 3 ("GitHub without environments"), step 4 (a
   personal GitHub account; the stop rule), and the upgrade steps 4 and 5.
5. `review/review.sh` and `review/confine.py`: the review agent runs as a separate user on
   copies of the checkout.
6. GitHub docs, "Deployments and environments": the branch rule is matched against `GITHUB_REF`;
   plan limits of required reviewers, deployment branches and custom protection rules.
7. GitHub docs, "Events that trigger workflows": `GITHUB_REF` of `pull_request`
   (`refs/pull/<n>/merge`) and of `pull_request_target` (the default branch).
8. GitHub docs, "Securely using pull_request_target", and GitHub Security Lab, "Preventing pwn
   requests".
9. Kiro docs, "Headless mode": rotate keys and revoke them from the Kiro portal.
10. Kiro docs, "Governance, API keys": users generate keys in the Kiro portal.
11. Kiro docs, "Manage usage limits": a usage limit caps the credits of one user.
12. GitHub community discussion 35410: an App without the workflows permission may not create
    or update a workflow file.
