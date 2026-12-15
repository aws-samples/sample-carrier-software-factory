# Go live

Configure step 6: what the factory needs outside the repository, after the
owner merged the setup merge request. Do the steps in this order: each one needs the
ones above it, and the crew goes last so that nothing is merged or reviewed by
half a factory. What the steps turn on through the door is one plan with one yes ("Five
exchanges", below, #552): its run applies the file in the order the gateway applies a config
and turns the repository's merging on last. The CI read token (step 1), the labels (step 2) and the CI
variables (step 3) are already done: configure step 5 needs them before the
setup merge request opens. Check they are there and go on.

"EE `<name>.md`" means `ee-docs/<name>.md` in the installer bundle, and EE
`INSTALL.md` the one in the EE folder `carrier install` unpacked
(`~/.carrier/bundles/<TAG>/kirocrew-factory-<commit12>/ee/<zip without .zip>/`, `setup.md`, top).

**Where it runs.** Go-live runs in a chat of the factory gateway, the same chat as configure, not
in the own gateway: the tokens, the steps, the crons and the switches it sets are that gateway's.
One exception: "If a factory is already installed (older installer)" below starts in the own
gateway, because there is no factory gateway yet. Its agent makes one (setup step 3) and goes on
in a chat of it once it runs.

Three kinds of actor:

- **You** (the agent) act with the forge CLI (`glab` or `gh`) authenticated as
  a project admin, and with the Kiro Crew instance's own tools.
- **The owner**, a Maintainer or Owner of the repository (GitHub: its owner or
  an admin), does what only that access may do when you lack it: create project
  access tokens (step 1), set the CI variables (step 3; `KIRO_API_KEY` is
  theirs), branch protection (step 4), merge the setup merge request (on
  GitHub with one person in `humans`, that person merges it through the
  ruleset's bypass, step 4), the merger's secret grant, GitHub App installs.
- **The person in `humans`** approves merge requests and writes override
  lines. They need not be a Maintainer, and may be the owner.

**No issue under the person's name** (#465), with one exception (#552). The chat acts on the
code host as the person (#379, #435), so an issue you file is signed by them. During go-live you
file no issue in the repository but one: the end-to-end issue of step 10, which you open
yourself under the person's sign-in after you said in the chat what it is for (the owner's
decision of 2026-11-29 on #552, `DESIGN.md`, "setup in five exchanges"). The design chat's test
issue (step 7b) is the person's to file: give them its title and text and wait for its number.
After the report you may file one only when you said what it is for and the person said yes to
it in the chat.

**Five exchanges** (#552). Configure, and Start after its skeleton, ask the person five times
(`configure.md`, "The five exchanges"); go-live holds the last two:

4. **One yes to one plan.** Everything go-live turns on goes into one file and one
   proposal: `humans` (step 5), the merger step (step 5, item 4), the Triage crew (step 7),
   the first crew with its scope and `paused: false` (step 9), proposed with the repository's own
   switches after it: `ee-gateway propose apply <home>/go-live.yaml merging <binding> triage
   <binding>`. Merging and triage are set per repository, never for the whole gateway (#568).
   The plan's first line names each change, the merging and the triage; the run applies the file,
   then turns "Merging after approval" and "Triages here" on. Before you
   propose, do what needs no yes: the reads of steps 1 to 3 and the Python of step 5 item 2.
   **The default branch's rule** (step 4) is the person's own, so the one yes covers it too, in
   this order: **yes, rule, run**. Your closing reply above the gateway's plan names the rule in
   one line of its own, in the words of their answer to "What merges alone" (for example
   "Before the run I set the rule of `main`: push no one, merge by a merge request, an approval
   required"). After the person's yes and before `ee-gateway run`, set that rule yourself as the
   person, read it back from the code host, and check step 4's stop rule; only then run, because
   the run unpauses the crew. When the person may not set it (no owner or admin), that is one
   more exchange, said so: the owner sets it, and you run after you read it back. After the run:
   the setup check and verify (step 9), the merger's run once (step 5, item 6), each read by you
   and told in one line.
5. **One end-to-end run** (step 10): you open the test issue, watch it to the merge or to the
   approval it waits for, and report each step with its time. It tests the triager, the crew,
   the reviews and the merger at once, so steps 6 and 7 file no test issue of their own. The
   design chat test (step 7b) is offered after it and is not one of the five.

An exchange is added only for what the person asks, or for a failure (a refusal of the door,
a check that fails, a step only the owner may do when the person is not the owner), and you
say so in the chat: "This is one more exchange, because <reason>."

For each step of the owner's give them the exact page and what to click or
type, then wait.

**The door first** (#462). Every read and change of the factory gateway in this chat goes first
through the gateway's door, `ee-gateway`, as a start binds a repository (`start.md` step 6, and
"The yes at the door" there). The person runs no command for it:

- **Read:** `ee-gateway status` (Stop and Drain, and how many repositories this gateway merges), `ee-gateway export > <home>/go-live-<step>.yaml`
  (the config without secret values), `ee-gateway plan <home>/go-live-<step>.yaml`,
  `ee-gateway check` (the setup check), and `ee-gateway runs <binding> <step>` (a step's last
  five runs, #539).
- **Change:** patch the exported file, read its plan, then `ee-gateway propose apply
  <home>/go-live-<step>.yaml`; a repository's switch is `ee-gateway propose switches merging
  <binding>` or `ee-gateway propose switches triage <binding>`. End your turn with one short closing reply: the
  gateway writes its plan into this chat, the person answers it there, and on their yes you
  run `ee-gateway run`. The rules for the plan below hold for the door's plan too. The plan of
  a `propose apply` opens with one line that says in plain words what will change; when your
  reply sums that change up (a table of your own above the plan), use the same words (#537).

Only when the door refuses (`not_a_chat`: it cannot find this chat among the processes that
called it) does the person get a block for their own terminal: quote the door's answer, its code
and message, in the same reply, before the block. Never a block first and the door after. Any
other code is the door answering, not refusing: it gives the person no terminal block. Fix what
it names and propose again, as `start.md` step 6 and "The yes at the door" there say
(`accounts_are_the_persons`: the file makes or changes an account, a key's place or a code host
entry, changes a binding's `roles` or which account a crew uses, or gives a new crew an account
something else already uses; the person makes that on the Setup page and you take its lines out
of the file. A new crew with `account: new` is not refused: the gateway makes its own account,
`SKILL.md`, "Crews from the chat"; `plan_too_long`: apply a smaller file; `plan_changed`,
`proposal_expired`: plan again and propose that).
`carrier open <home>` is named only when the dashboard is not open for the person (on a server,
before they reach it through their tunnel): this chat runs in that dashboard, so it is open.

**Blocks you hand the person.** `ee-config` needs the factory gateway's dashboard token, which
this chat may not mint, so after the door's refusal the person runs it in their own terminal.
Three rules for every such block (#321):

- **Whole commands, the home in each:** `carrier config <home> <command>`. `carrier config` runs
  the `ee-config` the home keeps of its own release, on that home, so the command and the gateway
  are the same release (`docs/designs/carrier-by-uv.md`, section 9). Never a bare `ee-config`
  with no home: it asks port 5476, the person's own gateway, and fails "no dashboard token",
  because the own gateway's `kirocrew` mints the token (`bin/ee-config` header, #274).
- **Each block stands alone:** full paths, no shell variable from an earlier block, no `cd` a
  later block relies on. The person may run them in two terminals, hours apart.
- **A fresh export before every apply:** the person changes settings on the page between two
  blocks (for example "Merging after approval"), so every block that changes the setup begins
  with its own `ee-config export` and patches that file; a file exported earlier in the chat is
  never applied again (through the door the same: a fresh `ee-gateway export` before each
  `propose apply`). Read the plan before you hand over the `apply`: stop when it changes a
  line the step is not about. A plan that turns merging off (`merger_off: true` on the binding)
  or triage off (`triager_off: true`) gets a sentence of its own, never only a line in the plan.

The form, as two blocks, so a setting changed on the page in between is kept:

```bash
carrier config <home> export > <home>/go-live-<step>.yaml
<the step's patch of <home>/go-live-<step>.yaml, as one command>
carrier config <home> plan <home>/go-live-<step>.yaml
```

```bash
carrier config <home> export > <home>/go-live-<step>.yaml
<the same patch command>
carrier config <home> apply <home>/go-live-<step>.yaml
```

Never print a token. Create it and pass it straight into the forge variable or
the Kiro Crew vault in one command; print only names and HTTP codes. A token
is created where it is stored: by you in that one command, or by the owner
when they store it.

When your own forge identity is a project or group access token, GitLab
refuses to let it create tokens (`400 User does not have permission to create
project access token`): the owner creates every token. Send them all in one
message: each token's name, role, scopes and expiry, the page (Settings >
Access tokens), and where it goes (a CI variable with environment scope
`factory`, or the Kiro Crew vault). The role accounts are not in that message: on
GitLab the factory gateway's page makes them with "Connect a repository", "Create the
accounts for me" and "Add a crew" (`setup.md` step 4, "On GitLab the page makes the role
accounts"). The owner makes a role token by hand only where the page says it cannot.

## 1. Forge identities

The five EE roles. This table is built from EE's own permission table (`ee-permissions.json`,
a copy of EE's `docs/modules/permissions.json`); it is the one place this installer states
what a role may do, and every other step points here. GitLab: the role and the token scopes.
GitHub: the repository permissions of the App (or fine-grained token); Metadata: Read-only is
set by GitHub itself; leave everything else at No access. "Add only when" rights stay off
until their use applies.

<!-- ee-permissions:begin (built from ee-permissions.json by tools/ee_permissions.py; do not edit by hand) -->
| | GitLab | GitHub |
|---|---|---|
| Crew (EE role per crew) | a group or project access token: Developer, scopes `api`, `write_repository` | a GitHub App installed on this repository only: Contents: Read and write · Pull requests: Read and write · Issues: Read and write · Checks: Read-only · Commit statuses: Read-only · Actions: Read-only · Workflows: Read and write. For a crew that re-runs a failed workflow run: add Actions: Read and write. |
| Triager (EE `triager`) | a project or group access token; never the crew's: Reporter, scope `api` | a GitHub App of its own: Issues: Read and write · Contents: Read-only. |
| Automation (EE `automation`) | a project or group access token: Developer, scope `api` | a GitHub App: Issues: Read and write · Contents: Read-only · Pull requests: Read-only · Checks: Read-only · Commit statuses: Read-only · Actions: Read-only. |
| Merger (EE `merger`) | a project access token: Maintainer (Developer on Premium or Ultimate with the forge gate: step 4), scope `api` | a second GitHub App: Contents: Read and write · Pull requests: Read and write · Checks: Read-only · Commit statuses: Read-only · Workflows: Read and write · Environments: Read-only · Issues: Read and write · Actions: Read-only. With the factory merger adopting pull requests or testing the merge result (it re-runs their workflow runs, and the repo-wide-merge job when the base moved): add Actions: Read and write. On the ruleset's bypass list only without the forge gate (step 4). |
| Operator (EE `operator`) | the person's own token: Developer, scope `api` | the person's own fine-grained token: Issues: Read and write · Pull requests: Read and write · Contents: Read-only · Commit statuses: Read-only · Actions: Read-only. To design a large issue in chat (the design is pushed to a feature/ branch as you): add Contents: Read and write. To re-run or cancel a workflow run from the dashboard: add Actions: Read and write. |
<!-- ee-permissions:end -->

**The operator's row when the factory has design tiers (#577).** When the `factory.yml` this
setup writes has a tier with a design (a tier with `needs_start`, T3 and T4 in the installer's
file), give the person the Operator row on GitHub with Contents: Read and write in its main
list, not as an option, and say why in one sentence: "Contents: Read and write, because a design
is published on its feature branch as you." On GitLab nothing changes: Developer pushes a
feature branch. Without such a tier the row stays as above (Contents: Read-only). The access
check names a token that cannot do it (`operator_cannot_publish_designs`).

Automation's Issues permission is Read and write on purpose: it was set for a chat that is not
a crew, which commented on issues as automation in a turn nobody sent (EE #48). Since #379 such
a chat acts as the person in every turn and no chat uses automation; the table above is
unchanged until a decision of its own narrows it.

The app itself asks the gateway for one grant besides its forge roles:
`permissions.workerAutoApprove` in its manifest (since Kiro Crew 0.13.1, #455). It lets the
app approve its own crews' tool calls with nobody watching, only for its own crew sessions,
each grant short-lived and ended when the app is disabled. The install is the person's consent
to it, so the installer installs the app afresh rather than updating it in place, and nothing
is set here.

The factory's own tokens, outside EE:

| | GitLab | GitHub |
|---|---|---|
| CI read | a project access token, role Reporter, scope `read_api` | not needed: `GITHUB_TOKEN` with `issues: read` |
| CI comment (the review as a note) | a project access token of its own, role Reporter, scope `api` | not needed: `GITHUB_TOKEN` with `pull-requests: write` in the two comment jobs |

The EE rows are the same accounts as setup step 4, where they are given to EE.
The instance's own `glab`/`gh` login is the owner's and acts as none of them.

Expiry: a GitLab token you create by hand lives the 30-90 days you set, but the
tokens the App creates (the EE accounts, `ee_account_create.py` `LIFETIME_DAYS`)
live 365 days -- so for those name 365, not 30-90. Write the date into the report
so diagnose can warn before it lapses, and rotate a token before then from the
dashboard (the Issue Radar EE setup page, the account's row). EE's
`GET /setup/check` warns `token_expiring` 14 days before.

**An App that already exists** (the dashboard created it, or an earlier run): check it against
its row before you use it, with the App's JWT in `GH_TOKEN` (the first two calls read only): `gh api /app --jq .permissions` and
`gh api /app/installations --jq '.[] | {id, repository_selection, permissions}'`
(`repository_selection` must be `selected`). That output does not name the repositories: read
the installation's Repository access page, or list them with a metadata-only token of that
installation that is never printed:
`GH_TOKEN="$(gh api -X POST /app/installations/<id>/access_tokens -f 'permissions[metadata]=read' --jq .token)" gh api /installation/repositories --jq '.repositories[].full_name'`
(minted with the JWT; it expires within the hour; an error or an empty list means the check
did not run: read the Repository access page). This repository must be the only one: EE's
tokens for the App reach every repository listed. More than the row:
the person narrows it on the App's settings page (Permissions & events, and the installation's
Repository access), and GitHub asks the installation to accept the change (#12).

**GitHub App tokens.** An installation token lives one hour. EE mints them
itself, so no person mints tokens (apart from the one-off, metadata-only check above): a `github-app` credential (App ID,
installation ID, and a reference to the App's private key) signs a JWT and asks
GitHub for a new installation token whenever the cached one has less life left
than the call needs (EE `identities.md`, "Credential sources" and "Token
issue"; code `ee_creds.py`, `_github_app_token`). Checked in EE's code at the
commit in `ee.lock`:

- crews and the triager: their shims mint and cache the token on disk; the
  private key must be a credential crews can read (`file`);
- the merger step: gets a token valid for its whole run (`timeout_secs` +
  300 s, at most 2100 s) as `FACTORY_MERGER_TOKEN`, minted in the gateway from a
  private key kept in the vault (`crew-vault`); that token is cached in memory
  only, never on disk;
- limits: github.com only (EE v0.1 has no GitHub Enterprise); the signing needs
  PyJWT, which the EE zip carries, and `cryptography`, which every stock Kiro
  Crew core has; without them `GET /setup/check` reports
  `github_app_unsupported`.

Without EE (the old merger cron, step 5b) the limit in `DESIGN.md` stays: the
cron takes a ready token, so the person mints one, or uses a fine-grained token
the ruleset lets bypass.

## 2. Labels

One per tier (the tier key, or its `label`), plus `crew: in progress`,
`crew: needs human`, `hold`, `factory: main red` (the merger's issue while
the default branch is red) and `factory::for_triage` (a person's request
for a new triage, `templates/triage-prompt.md` step 8), the three route labels `route: parent`,
`route: waiting` and `route: dropped` (the order of a large task's steps; a route in a
repository without them is refused, `apps/issue-radar-ee/docs/modules/routes.md`), and with
`scope: {mode: own}` its `scope.label`. Create the missing ones; leave existing labels alone. With EE, in a chat of
the factory gateway the person talks in, you make them yourself: the chat acts as the person
(#379, `configure.md`, "Who the chat acts as"); GitLab: `glab label create --name "<label>"
--color "<colour>" -R <path>`. On GitHub, with these colours (GitLab: the same names and
colours):

    gh label create "<tier label>" --color 1D76DB    # once per tier in factory.yml
    gh label create "crew: in progress" --color 5319E7
    gh label create "crew: needs human" --color E99695
    gh label create "hold" --color 000000
    gh label create "factory: main red" --color B60205
    gh label create "factory::for_triage" --color C5DEF5
    gh label create "route: parent" --color 0052CC --description "The task of a route"
    gh label create "route: waiting" --color FBCA04 --description "An earlier step of the route is open"
    gh label create "route: dropped" --color D4C5F9 --description "A new route left this step out"
    gh label create "<scope.label>" --color 0E8A16     # only with scope: {mode: own}

A tier's label is its `label` in `factory.yml`, or its key. `gh label create` refuses a label
that exists: that one is left as it is. The merger takes `crew: in progress` and `crew: needs human` off the
issues a merge request closes when it merges it (the merge answered a question
still open); the forge closes the issue but leaves the labels.

## 3. CI variables

The factory's jobs run in merge request pipelines on the merge request's own
head commit. GitLab's merged-results pipelines and merge trains run on a merge
commit instead, and are not supported: the reviews, their comments and the
override lines would name a commit the merger does not know. Leave both off
(Settings > Merge requests).

- `KIRO_API_KEY`, masked.
- GitLab: `FACTORY_READ_TOKEN`, masked, the CI read token from step 1.

Both with environment scope `factory` (GitLab) or as secrets of the
environment `factory` (GitHub). Never scope them to every job: the repository's
own jobs run the merge request's code. On GitLab Premium, also make `factory` a
protected environment that only maintainers deploy to.

On GitHub the factory's own jobs read their scripts and packages from the default
branch (#666), so a pull request cannot change what runs next to the key. Two
exceptions, both only for a pull request the repository's owner or a member of its
organization opened: the pull request that adds the factory uses its own copy; and
while the default branch's factory has no `requirements-ci.txt` yet (before #622),
the pull request that upgrades it brings its own package list, never its own
scripts. A branch
can still bring its own workflow file, and GitHub runs it on that branch: a job in
it that names `environment: factory` reads the key, unless the environment requires
a reviewer or limits its deployment branches. A reviewer does not fit the review
jobs, which run on every pull request: a reviewer would have to approve each review
run. A branch limit does (#712): the review jobs run on `pull_request_target`,
from the default branch's copy of the workflow, whose runs are the default branch's,
so the environment `factory` can let in only the default branch and the reviews
still run, while a branch's own `pull_request` file is refused. Tell the person this
before you set the secret, with the same words as the workflow's header; the crews'
and the merger's Apps may push workflow files (Workflows: write).

**GitHub: the branch rule of `factory`, in this order** (#714,
`docs/designs/workflow-key.md`, section 2). The pull request that adds the factory
has no `pull_request_target` run, because the default branch has no workflow yet: its
reviews run on `pull_request`, which the branch rule refuses. So:

1. Make the environment `factory` with the secret `KIRO_API_KEY`, and no branch rule
   yet ("Deployment branches and tags": "No restriction"). This is before the setup
   pull request opens (`configure.md` step 5).
2. The setup pull request runs its reviews, and the person merges it.
3. Set the branch rule of `factory`: "Deployment branches and tags": "Selected branches
   and tags", one branch rule with the default branch's name, no tag rule and no
   `refs/pull/*/merge` rule.
4. The setup check shows `key_env_ok` (Settings, row "Setup"; the binding's Verify).
   That check reads the environment only, never the repository's own secrets.
   What follows in this item is for a repository that has the environment `factory`. A private repository of GitHub Free shows `key_repository_secret` instead and keeps its repository secret, its only copy ("GitHub without environments", below); where GitHub let the environment be made there, it shows `key_env_ok`, and the person's written acceptance is still needed (#755).
   So read the repository's secrets too, with the person's sign-in:
   `gh secret list --repo <owner>/<repo>`.
   When it lists `KIRO_API_KEY`, a copy of the key is still a secret of the repository
   itself (left from a private repository of GitHub Free, or set by hand), and a
   branch's own workflow file reads that copy whatever the environment lets in. Tell the
   person to delete that repository secret (Settings > Secrets and variables > Actions,
   "Repository secrets", `KIRO_API_KEY`) and keep the environment's. Ask whether that
   key was ever used outside the factory's checks; when it was, or they do not know, they
   also revoke it ("The CI-only Kiro key", "Revoke it") and set the new key in the
   environment `factory` only. Read the list again: no `KIRO_API_KEY` there.
   A read that fails (an error, no sign-in, no right to the repository's secrets) is not
   an empty list. Then ask the person to open Settings > Secrets and variables > Actions
   and say whether `KIRO_API_KEY` stands under "Repository secrets"; when it does, the
   same deletion follows. Until a list that was read, or the person's answer, says there
   is none, the crews stay paused.
5. Only then step 9 unpauses the crews (step 4, "Stop rule"). No crew branch exists
   while the rule is open.

The pull request that upgrades a workflow from before #712 is the same case: its
reviews run on `pull_request`, so the rule waits until it has merged. Its crews already
run, so they are paused first, their running turns end, and they stay paused until
`key_env_ok` ("Upgrading the package", item 7).

**The CI-only Kiro key** (`docs/designs/workflow-key.md`, section 4). Required on a
private repository of a free account ("GitHub without environments", below), and on
GitLab Free or CE (below); recommended everywhere else. Tell the person:

- **Make it:** a Kiro user made only for the factory's checks generates the key in the
  Kiro portal. On a Kiro profile with credit pooling, the admin sets that user's usage
  limit. Never a personal or shared key.
- **Watch it:** read the reviews' total in Factory Costs (step 8), then the same user's
  usage in the Kiro console for the same days. When the console shows more than Factory
  Costs, someone else uses the key: revoke it.
- **Revoke it:** delete the key in the Kiro portal; generate a new key for the same Kiro
  user; set it as `KIRO_API_KEY` (of the environment `factory`; on a free private GitHub
  repository where GitHub refused the environment, of the repository; on GitLab, the CI
  variable); retry the review jobs of
  the open merge requests. Between the delete and the new secret the reviews fail, with
  the job's error.

The flow above has not run on a real GitHub repository yet: the live check of #712 is
#726. Say so when the person asks how sure it is.

On GitLab the jobs that hold the key read their packages from the default branch
too (#707), as their scripts. The same two exceptions hold, and only for a merge
request from a branch of the project itself, never from a fork.

- GitLab: `FACTORY_COMMENT_TOKEN`, masked, the CI comment token from step 1,
  with environment scope `factory-comment`, never `factory` and never `*`.

The two `review-comment-<model>` jobs post each review round as a new note on the
merge request and fold the earlier rounds. They are the only factory jobs that
may write, so they get neither of the two variables above and run nothing of
the merge request. Without `FACTORY_COMMENT_TOKEN` they post nothing and stay
green; the reviews work as before. On the merge request that installs the factory they
post nothing either: they run `review/publish.py` from the default branch, which has none
yet, and print "factory: <default branch> has no <folder>/review/publish.py yet: no comment". Whoever approves
that merge request reads the two verdicts in the logs of the `ai-review-*` jobs. The token's account must not be in
`humans`, and it is not the crew's. On GitLab Premium make `factory-comment` a
protected environment as well. On Free a merge request that edits
`.gitlab-ci.yml` can read this token too and write notes as its account, a
forged review note included: the note informs, the jobs decide, and a person
who approves looks at the jobs. On GitHub there is nothing to set, and one
setting to turn off: Settings > Actions > General > "Allow GitHub Actions to
create and approve pull requests". Read it, do not assume it: on the GitHub test
repository of a personal account (2026-11-12) it was on. The comment jobs'
`pull-requests: write` is the narrowest permission GitHub has for a comment, and
with that setting on the same token could approve a pull request. The merger
never counts such an approval; a "required approvals" rule of the repository
would. On the same page, "Workflow permissions": "Read repository contents and
packages permissions" (the workflow asks for more per job where it needs it).

**GitHub without environments.** GitHub's docs give GitHub Free environment secrets and deployment branches only on public repositories (https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments, read 2026-12-13). In one run on a private repository of a free personal account (#755: the plan read on the account's billing page, the run of check 2 of the release check of #726) GitHub still let the environment `factory` be made, held the key in it, and its default-branch rule refused a branch's own workflow. So: try to make the environment `factory` as on GitHub Pro, and set its rule after the setup pull request merges; where GitHub refuses it, `KIRO_API_KEY` is a repository secret. Either way plan as if there were none, since GitHub documents none on that plan: on a private repository of a free account `KIRO_API_KEY` counts as a repository secret, and every workflow run can read it, including one a pull
request from a branch of this repository brings in its own workflow file. The
crew pushes such branches. It is the same risk as GitLab Free above: tell the
person before you set the secret; if they accept it, in writing (quoted in the
report), use the CI-only Kiro key above, never a personal or shared one: a key made only for
this repository's checks; the person watches its use in Kiro and revokes it there when it
leaks or the factory stops (#674: Kiro offers no credit limit on a key itself, so do not promise
one; its usage limit is the admin's limit on that Kiro user, on a profile with credit pooling).
The setup check shows `key_repository_secret` where GitHub refused the environment, and `key_env_ok` where it was made and limited to the default branch; the written acceptance is needed either way (#755). Pull requests from forks never get the secret. The other
ways out are those of step 4's personal account: a public repository, GitHub Pro,
or an organization on a paid plan.

The review jobs' artifact holds `.review/`: the review's prompt, the diff, the
texts of the issues the merge request closes and the model's transcript, for 400
days, for everyone who can read the repository's Actions or the project's
pipelines. On GitHub that is new with the comment jobs. The same artifact
carries `kiro-usage/`, the only copy of a review's cost on the code host, which
the Factory Costs app reads long after the run (#605); on GitLab a job has one
archive, so `.review/` is kept as long. On GitHub the repository's own artifact
retention limit caps the 400 days when it is lower. A person who wants a shorter
period changes `expire_in` (GitLab) or `retention-days` (GitHub) of the review
jobs in their CI file, and Factory Costs then loses the review costs older than
that. Credentials are taken out before the job ends; if a review job is
cancelled between the model's run and that step, the transcript is uploaded as
it was.

On GitLab Free (and CE) there are no protected environments: a merge request that edits
`.gitlab-ci.yml` can declare `factory` in its own pipeline and read both variables before a
person approves it. Both AI reviews report this as a blocking security finding on every merge
request that touches CI, the setup merge request first. Tell the person before you set the
variables; if they accept the risk, the mitigation is the CI-only Kiro key above: a key made
only for this repository's checks, whose use the person watches in Kiro and which they revoke
there when it leaks (never a personal or shared key; Kiro offers no credit limit on a key itself,
#674, only the admin's usage limit on its Kiro user, on a profile with credit pooling), and a
short-lived `read_api` token, with
the project's CI configuration file (its CI/CD configuration path, `.gitlab-ci.yml` when that is
empty, #650) and `.kcfactory/**` as gate paths a person approves. The person then releases
that finding with `/factory override ai-review <full 40-character head sha> owner-decision [model=<model>]: <reason>`
(the form of `templates/agents-factory-section.md`: `<sha> <class> [model=<model>]: <reason>`).
The line is a comment of its own on the merge request (on GitHub, in the pull request's
Conversation tab, not a review comment on a line), written by a person in `humans` under
their own account; the merger reads only those (#12). This override releases that one
finding. Code a merge request controls that runs inside the factory's own job with the key
is a bug in the package: it is fixed, never overridden (`configure.md` step 5, #691).

## 4. Branch protection

- GitLab: on the default branch, push `No one`, merge `Maintainers`. The
  merger's token is Maintainer; people who may merge are Maintainers; the crew
  bot is Developer and cannot merge. An existing protection cannot be edited
  in place through the plain API: delete it and create it again (the branch
  is unprotected for the second between the two calls):

      glab api -X DELETE "projects/<id>/protected_branches/<branch>"
      glab api -X POST "projects/<id>/protected_branches" \
        -f name=<branch> -F push_access_level=0 -F merge_access_level=40

  "Reset approvals on push" (Premium) is optional: the merger counts only
  approvals given after the head commit was pushed, so on Free an approval of
  an older head does not count for a gate path. Tell the people: to approve a
  new head after approving an older one, they choose Revoke approval, then
  Approve again (the API answers 401 to a second approve: unapprove first).
- GitHub: a ruleset on the default branch: require a pull request, block force
  pushes, bypass only for the merger App and the people in `humans`. With one
  person in `humans` that bypass is how their own pull requests merge: GitHub does
  not let the author approve a pull request, so the setup pull request and the last
  pull request of every design, whose author is that person, get no approval. They merge
  them through the bypass: the setup pull request after `configure.md` step 5's
  by-hand check (the merger does not run yet), a design's last pull request once the
  merger's only refusal left is that approval (its note asks only for a person's approval: `needs a person's
  approval`, as it carries the design file, or `only a person ships a whole feature`); the merger's other rules are then the only gate on it. A second person in
  `humans` removes the limit (#2). A private repository on GitHub Free has no ruleset and so
  no bypass (`configure.md`, the GitHub Free form of "What merges alone"): that person merges
  them with the pull request's own merge button, which nothing on GitHub holds back.
- Both: do **not** turn on "pipelines must succeed" or required status checks.
  The merger is the check gate, and the forge's rule refuses a merge a person
  allowed with an override.

If you are not an admin, give the owner these settings as a checklist and wait.

**EE's forge gate.** On stock Kiro Crew a crew runs as the gateway's OS user
and could rewrite the gateway, then merge with the merger's token. EE's
backstop is a rule the forge enforces that the merger can neither satisfy, skip
nor change; `GET /setup/check` reads it as the merger and reports it per
binding as `forge_gate` (EE `INSTALL.md`, "Known limits"; `config.md`, the
`roles.forge_gates` table; code `ee_forge_gate.py`). All its states are
warnings: `ok` stays as it is and nothing stops.

- It means every merge waits for a person's approval on the forge, T1 too. A
  merger that bypasses the ruleset (the GitHub setting above) or is Maintainer
  (the GitLab one) is reported `forge_gate_missing`. The person's answer to
  "What merges alone" (`configure.md` step 4) decides it, in this setup: do not
  ask again and do not recommend one, and write the answer into the report
  (`DESIGN.md`, 2026-11-29):
  - **the gate**, with the answer nothing: GitHub, a ruleset needing one approving review from code owners
    with stale approvals dismissed, the merger App not in its bypass list and
    without the Administration permission, and a `CODEOWNERS` whose `*` line
    names only people in `humans`; GitLab Premium or Ultimate, the approval rule
    and merger role EE's setup page describes in its step 7 ("Approval rule on
    the code host"). T1 automerge cannot work then; turning T1 on later takes
    the gate off again ("Turning T1 automerge on");
  - **a merge request required, no approval required**, with the answer fixes
    (T1) or fixes and small additions (T1 and T2): keep the settings above; the
    merger's own check is then the only gate against a crew that rewrites the
    gateway, as the question told the person. `forge_gate_missing` is then the
    state they chose: write that into the report, and do not follow its
    remedy (EE's setup page step 7).
- GitLab CE and Free have no such rule: `forge_gate_unavailable` (CE, or the
  approval routes answer 404) or `forge_gate_unverified` (gitlab.com Free, where
  they answer 403). Nothing to do; say in the report that the merger's check is
  the only gate there.
- **A personal GitHub account** (no organization). Branch protection and
  rulesets are available for public repositories on every plan; a private
  repository needs GitHub Pro on the account. Seen on the GitHub test repository
  (private, free, 2026-11-12): creating a ruleset answers HTTP 403 "Upgrade to
  GitHub Pro or make this repository public". Without them EE's gate finds no rule. What `github_gate` does,
  read in the code at the commit in `ee.lock`: it reads
  `rules/branches/<branch>` as the merger, finds no `pull_request` rule, then
  reads `branches/<branch>/protection`. A 404 saying "not protected" gives
  `forge_gate_missing` (`<branch> has no ruleset or branch protection that needs
  an approving review`); any other error there, such as a 403 for a plan without
  the feature, gives `forge_gate_unverified` with `HTTP 403 (reading it needs
  admin)`, whose "needs admin" is then not the real cause. Which of the two
  GitHub answers when it READS a private repository without Pro was not checked. A
  403 on the first read gives `forge_gate_unverified` with `rules of <branch>:
  HTTP 403`. Either way it is a warning and the factory runs.
  What it leaves open is wider than the merger: with no protection at all, the
  crew's App (`contents: write`) can push straight to the default branch, past
  every merge request and the merger. Tell the person, and offer, in this order:
  make the repository public; get GitHub Pro on the account; move the
  repository to an organization (a paid plan for a private one); or accept the
  limit in writing, as on GitLab Free, and know that the merger's check and the
  crew's instructions are then the only gates. A public repository on a
  personal account gets the plain ruleset above (pull request required, force
  pushes blocked) on every plan; it closes the direct push even without the
  forge gate.
- **Stop rule.** Step 9 does not unpause any crew until one of these holds,
  and the report says which:
  - the default branch has a ruleset or branch protection that requires a pull
    request and blocks direct pushes (GitLab: push `No one`), and the binding's
    verify shows no `branch_unprotected` and no `automation_can_push`;
  - or the person accepted, in writing (their message, quoted in the report),
    that the default branch stays unprotected (a private repository without Pro).
  - and, on GitHub, the setup check shows `key_env_ok` (step 3, "the branch rule of
    `factory`") and no repository secret `KIRO_API_KEY` is left: `gh secret list` was
    read and does not list it, or, when that read failed, the person looked in Settings
    and said it is not there (item 4 there; a failed read is never "none"). On a
    private repository of a free GitHub account the person's written acceptance of the
    key risk is needed with `key_env_ok` too (#755: GitHub documents no environment
    there); or, on such a repository, where it shows
    `key_repository_secret`, the person accepted in writing that `KIRO_API_KEY` is a
    repository secret and the key is a CI-only Kiro key (step 3, "GitHub without
    environments", "The CI-only Kiro key"). `key_env_open` or `key_env_unverified`:
    stop, name the setting the check names, and read it again.

  Neither: stop, tell the person what is missing, and wait.

**What a GitHub pull request costs.** Each run of the workflow runs both
reviews, each on its own model, and both bill Kiro credits (one model's review of
one merge request here: about 12 credits and 3 to 4 minutes, `kiro-usage/` of a
review job). The workflow runs on `opened`, `synchronize` (a push), `reopened`,
`ready_for_review` and `edited`: an edit of the title or the text runs both
reviews again, at the same cost, and cancels a run still going. Tell the people
who edit pull requests. On a private repository the jobs also use the account's
Actions minutes (GitHub Free: a monthly allowance, then billed or stopped;
GitHub's billing docs say how many). With `scope.mode: own` a pull request outside
the factory's stream runs no review.

## 5. The merger

With EE the factory merger runs as an EE step of kind `command`: EE checks out
the default branch at the commit the forge reports and runs the repository's
own `.kcfactory/factory-merger.py` there every 60 s, under the `merger` role (EE
`merger.md`, "Steps" and "The factory merger as a step"; this package's
`merger/README.md`, "In the repository"). EE's built-in merger (`kind:
builtin`) is for repositories without a merger of their own; a factory
repository has one, so use `command`. No cron, no copied file and no grant on
the Schedule page.

**What runs on the gateway machine, and when it is safe** (#646, T-052). A `command` step,
the merger step included, runs code from the connected repository's default branch on the
factory gateway's own machine, under that step's role token (the merger step under the
`merger` role). It is an extension point for the repository's owner, so it is safe only while
two things hold: the default branch is **protected**, so nothing reaches it without the review
that step 4 sets up; and the factory's files are in the default branch's `gate_paths`
(`factory.yml`), so a change to the code a step runs needs a person's approval before it merges.
Keep both: a step then runs only code a person has approved onto a protected branch.

1. **The file.** `.kcfactory/factory-merger.py` on the default branch is the one
   configure committed. Compare it with the package as diagnose step 2 says;
   behind, the upgrade is a merge request a person approves first.
2. **Python.** The step runs with the Python of the factory gateway's own Kiro Crew core,
   `<home>-core/bin/python` (setup step 2): the core depends on PyYAML, and the gateway
   runs on it. That is the one interpreter: never the `python3` the step's fixed `PATH`
   finds (on Linux often 3.9 without PyYAML, on a Mac the Command Line Tools' one), and
   never a Python you install or build for the step (#463). An EE release built after
   #463 plans the same interpreter on the setup page's "Use the factory's merger" and
   its plan shows the path (`summary.merger.run`); a plan there whose `run` starts with
   `python3` is an older release's: write the step as item 4 says instead. Check it on
   the instance, as the gateway's user, with the home's absolute path in place of `<home>`:

       py=<home>-core/bin/python
       case $py in /*) ;; *) echo "stop: not absolute: $py"; py=;; esac
       if test -n "$py" && test -x "$py"; then
         env -i PATH=/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin "$py" -I -c 'import sys, yaml; print(sys.executable, sys.version)'
       else
         echo "stop: no executable Python of the factory's core at: ${py:-(none)}"
       fi

   It prints that path and 3.10 or later. A `stop`, or `No module named 'yaml'`, is
   a broken core: diagnose, never another Python. Without PyYAML the step ends
   `pyyaml missing`.
3. **The merger's secret, in the vault.** GitLab: the merger token (step 1),
   stored as `factory-merger-<project>` by the one command in step 5b, item 3,
   or typed on EE's setup page for the merger, which puts it into the vault by
   itself (as `IR_EE_<reference>`) and writes the credential. GitHub: the merger App's private key (PEM) in the vault, for example
   as `factory-merger-<project>-key`. The credentials then are:

   ```yaml
   credentials:
     factory-merger:     {kind: crew-vault, name: factory-merger-<project>}            # GitLab
     # GitHub:
     # factory-merger-key: {kind: crew-vault, name: factory-merger-<project>-key}
     # factory-merger:     {kind: github-app, app_id: <id>, installation_id: <id>, private_key: factory-merger-key}
   ```
4. **The step**, on the binding from setup step 4, with `roles.merger:
   factory-merger` and `humans` as in `factory.yml`. On a gateway that has no merger step yet,
   through the door, as part of the one plan ("Five exchanges", 4: `ee-gateway export`, the
   patch, `ee-gateway plan`, then `ee-gateway propose apply` with `merging <binding> triage
   <binding>` after the file, the person's yes, `ee-gateway run`); only after its refusal with
   the two blocks of "Blocks you hand the person", which the person runs. The setup page's "Use the factory's
   merger" appears only where another merger step already runs (EE `ui.md`,
   "What is left, per repository"); it then plans this step, the triager crew and
   the labels, and changes them on "Change it" (#12):

   ```yaml
   steps:
     merger:
       kind: command
       run: [<home>-core/bin/python, -I, .kcfactory/factory-merger.py, --once, --forge, <gitlab|github>,
             --url, "<web url>", --project, <path or owner/name>,
             --token-env, FACTORY_MERGER_TOKEN]
       every_secs: 60
       secrets: {FACTORY_MERGER_TOKEN: "role:merger"}
   ```

   `<home>-core/bin/python` is written as the absolute path item 2 printed, never
   `python3`. A plan of a file lists a step's changed fields, not their values, so when you
   show the person the plan, quote the patched file's `run` line beside it: it names that path.
5. **On.** One switch, the repository's own: "Merging after approval" (`merger_off` on the
   binding, "Merges here" in its Merging and triage block), which is Off on a repository since
   it was bound (#461, #568). There is no gateway-wide merger switch. In go-live it is in the one
   plan ("Five exchanges", 4): `merging <binding>` after the file, beside `triage <binding>`
   (the binding's id as `ee-gateway export` names it). On its own, later, it is one plan too: `ee-gateway propose
   switches merging <binding>`, the person's yes, then `ee-gateway run`. The plan has a line of
   its own for the repository, and the run turns it on with the checks of the repository's page
   (people named, a merger account of its own) before it moves the switch, so a refusal changes
   nothing. Only after the door's refusal, the person presses "Turn on" at "Merging after
   approval" on the repository's page. Either way the person then checks that
   "Merging after approval" reads On on the repository's page: with `merger_off: true` on the
   binding the merger merges nothing. Only
   one gateway merges a repository: on a second gateway of the same binding it stays off
   (EE `config.md`, "Two gateways on one binding"). With an old merger cron on
   this gateway, not here: the upgrade's switch-over item turns it on after
   the cron is removed.
6. **Run it once**, after item 5 (with merging off for the repository, Run now answers 409
   `merging_off`): Run now on the setup page (`POST /steps/run`). The run log
   must show outcome `ok`, `login` the merger's account, and a summary; with no
   open merge requests it merges nothing. **Read it yourself** through the door
   (#539): `ee-gateway runs <binding> merger` prints the step's last five runs,
   newest first (when, outcome, the login it ran as, its summary and exit code;
   never a token, the environment, the command line or the code host's own
   words: its summary is fixed words such as `merged none`, `merged !58` or
   `failed: pyyaml_missing; the reason is on the Setup page`). Note the time
   before you press Run now, and read again, at most every 60 seconds, until the
   newest run started after that time and has ended: Run now answers before its
   run is written, so the newest run before that is an older one. Tell the
   person that run in one line, "the merger ran at <time> as <login>:
   <summary>", and ask nothing of them for it. Send them to the Setup page with
   the address that opens the step's runs directly,
   `/apps/issue-radar-ee?runs=<binding>.merger#/setup` on the gateway's own
   address (step 9, "Background jobs", with that line's **Last runs** open),
   when the door refuses, quoted, or when its line says the reason or more
   notes are on the Setup page: the door never passes on the merger's own
   words. `refused` names why (`head_mismatch`, `credential_unreadable`, ...);
   `failed: pyyaml_missing` is item 2.

`GET /setup/check` must not warn `merger_secret_crew_readable` or
`merger_no_humans`.

## 5b. Without Issue Radar EE: the merger cron

Only for an install without EE, and for the rollback in "If a factory is
already installed (older installer)".

1. Build the bundle: `python3 merger/bundle.py` in the package, then
   `python3 merger/bundle.py --check` must pass. Note its sha256.
2. Copy `merger/factory-merger.py` (the same file configure committed as
   `.kcfactory/factory-merger.py`) to
   `~/.kiro/crew/crons/factory-merger-<project>.py` on the instance. Do not
   edit the copy. On an instance you cannot reach, hand the person the file
   and its sha256, and have them run the sha256 line of `setup.md` (step 3) on their copy before the
   grant in item 5.
3. Put the merger's token (step 1) into the Kiro Crew vault as
   `factory-merger-<project>`.
4. From a **persistent** agent session on the instance (a dashboard chat, or an
   agent cron with a persistent session), call `cron_add` with
   `script='~/.kiro/crew/crons/factory-merger-<project>.py:run'`, every 60 s,
   `persistent_session=false`, `minimal_context=true`, `hide_in_chat=true`,
   message `{"forge": "gitlab|github", "url": "<web url>", "project": "<path>",
   "token_env": "FACTORY_MERGER_TOKEN"}`. Then `cron_secret_request` mapping
   `FACTORY_MERGER_TOKEN` to `factory-merger-<project>`. A request made from a
   one-shot run is pinned to a session that is gone, and its approval fails
   with `code_changed`.
5. **The person** approves the grant on the dashboard's Schedule page (the job,
   then Secrets). Tell them the sha256 from item 1 so they can compare it with
   the one the page shows before approving.
6. `cron_trigger` the job once. Its result must not be an error; with no open
   merge requests it skips quietly.

**When you are not in a dashboard session on the instance** (you drive it over
SSH or SSM, or from another machine), your own `cron_add` registers the job on
your gateway, not the instance's, and the vault has no CLI. Do items 3 and 4 on
the instance, as the gateway's user:

- Item 3, token created and stored in one command through the instance's
  dashboard API. `kirocrew token` prints the dashboard URL with the port and an
  owner `token=`; nothing is printed but the HTTP code:

      U=$(kirocrew token | grep -o 'http[^ ]*token=[^& ]*' | head -1)
      B=${U%%\?*}; B=${B%/}; T=${U##*token=}
      glab api --hostname <host> -X POST "projects/<id>/access_tokens" \
          -f name=factory-merger -F access_level=40 -f 'scopes[]=api' -f expires_at=<date> \
        | jq '{name: "factory-merger-<project>", value: .token}' \
        | curl -sS -o /dev/null -w '%{http_code}\n' -X POST -H 'Content-Type: application/json' \
            --data-binary @- "$B/api/secrets?token=$T"

  `200` means stored. GitHub: the token the person minted (step 1), stored by
  them in Settings > Secrets.
- Item 4, from a persistent admin agent cron on the instance whose tools are
  approved without a person:

      kirocrew cron add factory-merger-setup-<project> "Load kirocrew-cron::cron_add and kirocrew-cron::cron_secret_request with tool search. Call cron_add with <the arguments of item 4>. Then call cron_secret_request for that job mapping FACTORY_MERGER_TOKEN to factory-merger-<project>. Reply with the job id." --every 86400 --approval-mode auto
      kirocrew cron trigger <its id>

  Its session is persistent (the default), so the secret request stays valid.
  Read the merger's job id from its result, then go on with item 5. Pause the
  setup cron after the person approved (`kirocrew cron pause <id>`); do not
  remove it before.

## 6. Review smoke test

Open a merge request that changes one line in a doc, outside the gate paths,
with no `Fixes`, as a draft with the `hold` label: it is untiered, so it runs
as the highest tier, and the merger must leave it alone. In own mode also put
`scope.label` on it, or every factory job skips and the test proves nothing. Its pipeline must run
`factory-tier`, `factory-docs` and both reviews to a verdict. On a remote
instance where step 5 waits for the person, run this test right after the setup
merge, keep the merge request open with `hold`, and check "the merger leaves it
alone" on the merger's first tick. Read each review job's log for the line saying the agent
ran as the separate review user; if it is missing, the review is not confined:
stop and run diagnose step 3. Close the merge request after.

In a start and in Configure you run this test without asking, right after the setup merge: it
is part of go-live, not a question of its own, and not one of the five exchanges (#802). Say
before it, in one line, what it costs: about 24 Kiro credits, two reviews of about 12 each
("What a GitHub pull request costs").

## 7. The triager

Fill `templates/triage-prompt.md` for this project (forge CLI, project path,
how to read `factory.yml` from the default branch).

With EE the triager is a crew of the binding with `role: triager`, acting as
the triager's account (EE `triage.md`, "The triager is a triage crew"). EE
reads its prompt only from the default branch, so the filled prompt goes into
the repository as `.kcfactory/triage-prompt.md` (it holds no secret; `.kcfactory/**`
is a gate path, so a person approves it). If the setup merge request did not
carry it, open one small merge request with it. Then add the crew to the
binding:

```yaml
settings:
  crew_writable_labels: [<every tier label>, "factory::for_triage"]   # on the binding; a crew has no such key
crews:
  - name: Triage
    role: triager
    scope: [factory, "!tier::*", "||", factory, "factory::for_triage"]   # own mode: a factory issue with no tier label yet, or a new triage asked for
    prompt_file: .kcfactory/triage-prompt.md
```

With `scope.mode: own` (the default, #535) each OR block names the scope label
(`factory`), as above: the triager works only the factory's issues, and EE refuses
a crew scope that can take one without it. In full mode:
`scope: ["!tier::*", "||", "factory::for_triage"]`.

The same scope on both forges. `!tier::*` holds when the issue has no label that
starts with `tier::`; on GitHub, which has no scoped labels, `tier::1` is an
ordinary label name and the prefix match reads it the same way. `"||"` is an OR
between its neighbours (EE `config.md`, "Scope", #147). A scope written in the
form before #147, `[["!tier::*", "factory::for_triage"]]`, means the same; apply
rewrites it in the new form.

A triage crew made before `factory::for_triage` existed (by this guide or by
the dashboard's "Use the factory's merger") still has the old scope and cannot
take the label off: it never sees a tiered issue a person asked to triage
again. Give it the scope and the label above through the door ("The door first":
`ee-gateway export`, the patch, `ee-gateway plan`, then `ee-gateway propose apply`, the binding's
other keys as the export writes them); only after its refusal with the two blocks of "Blocks
you hand the person", which the person runs. Then create the label
on the forge (step 2). Until then a person's `factory::for_triage` on a tiered
issue does nothing.

When the binding has a `triager` step (the triager as a step, not the Triage crew), read its
runs the same way after Run now: `ee-gateway runs <binding> triager`, read until a run that
started after Run now has ended, and that run in one line to the person ("the triager ran at
<time> as <login>: <summary>"); the Setup page, with
`/apps/issue-radar-ee?runs=<binding>.triager#/setup`, when the door refuses, quoted, or its line
says the reason or more notes are there. A Triage crew's turns are on its crew page.

Turn triage on for the repository: in go-live, `triage <binding>` after the file in the one
plan ("Five exchanges", 4), with the Triage crew above in the same file; on its own, later,
`ee-gateway propose switches triage <binding>`, the person's yes, `ee-gateway run`; only after
the door's refusal, the person turns on "Triages here" in the repository's Merging and triage
block (with an old triager cron, only in the upgrade's switch-over item). It wants a triager
account of its own on this gateway (409 `triager_no_account` otherwise). The end-to-end issue of step 10 is its test: it must get one tier
label and one comment. Wake now (with triage off for the repository it answers 409 `triage_off`) is for an
issue the triager has not taken up. Wake now is the person's button on the Triage
crew's page, in the dashboard this chat runs in; only when that dashboard is not open for them
(on a server, before they reach it through their tunnel) name `carrier open <home>` for their
own terminal. The door has no verb for Wake now. This chat may not mint the dashboard token
("Blocks you hand the person"), so you never
make the two calls below yourself. When the person wants Wake now without the page, they run
this block in their own terminal, as the gateway's user. The first call lists the crews and their
`id`, the second wakes the Triage crew:

    U=$(kirocrew token | grep -o 'http[^ ]*token=[^& ]*' | head -1)
    B=${U%%\?*}; B=${B%/}; T=${U##*token=}
    curl -sS "$B/api/apps/issue-radar-ee/crews?owner=<owner>&repo=<repo>&provider=<gitlab|github>&host=<host>&token=$T" \
      | jq '.crews[] | {id, name}'
    curl -sS -X POST -H 'Content-Type: application/json' "$B/api/apps/issue-radar-ee/crew/wake?token=$T" \
      -d '{"owner":"<owner>","repo":"<repo>","provider":"<gitlab|github>","host":"<host>","id":"<the Triage crew'"'"'s id>"}'

Both need `provider` and `host`: without them the repository is taken for one on public
GitHub, and a GitLab one answers 404 `repo_not_connected`. Wake now answers `{"started": true}`
(`false`: the crew is in a turn already), or 409 `triage_off` while the repository's triage is off
(`triager_no_account` while its triager row has no account of its own here).

Without EE: save the filled prompt on the instance, outside the repository,
e.g. `~/factory-<project>/triage-prompt.md`, and register an agent cron every
2-5 minutes whose message is "Read <that file> and follow it.", with a
non-persistent session, hidden in chat and its tools approved without a person
(`kirocrew cron add <name> "<message>" --every 180 --approval-mode auto
--no-persistent-session --hide-in-chat`). Trigger it once on a test issue.

Either way, for a T1 the comment has the `Spec:` line with the documented line it quotes;
a T1 without it is a triager prompt that was not filled from the current
template. The label must come from the account in `factory.yml` `triager`: a
first tier from any other account outside `humans` does not count, and the
merger reads the issue as the highest tier (its `tier-ignored` comment says
so). After that, tiers only go up: the crew may raise one, only a person lowers
one.
No test issue of its own here (#552): step 10's issue tests the triager with the rest. On an
onboarding mirror the first replayed T1 (`onboard.md` step 3), labelled by a person, is that
issue, with a known right answer.

An issue the triager cannot decide gets no tier: one comment whose first line
is the reason, and the label `crew: needs human` (the prompt's step 4). With EE
the person finds it in the Overview's list as "Triage could not decide a tier",
with "Set the tier" and "Ask the reporter". The triage crew may always write
that label; it needs no entry in `crew_writable_labels`.

## 7b. Designs in chat (with EE)

A T3 or T4 issue needs a design before any code. With EE the person writes it
in a chat that acts as them, and hands it over with one button. Without EE
skip this step: a crew drafts the design when a person asks for it in the
issue (`AGENTS.md`, "Designs").

Put `templates/design-prompt.md` into the repository as
`.kcfactory/design-prompt.md`. It needs no filling. EE reads it only from the
default branch, and `.kcfactory/**` is a gate path, so a person approves it; put
it into the setup merge request, or open one small merge request with it.
Without the file EE starts the chat with its own built-in text, which does not
know `designs.dir`.

How it goes, so you can tell the person:

1. On an issue with a design tier (a tier with `needs_start` in `factory.yml`)
   the issue's page shows "Design in chat" in place of Investigate. It opens an
   ordinary chat in a clone of its own, started with the design prompt and the
   issue.
2. The chat first lists the decisions with options and writes nothing. After
   the person answered, it writes ONE design file in the designs folder
   (`designs.dir`), commits it on `feature/<name>` and publishes it with
   `ee-design push`, as the person. Then it records the steps with
   `ee-design propose`.
3. The chat acts on the code host as the person, with their own access, in every turn (#379,
   `configure.md`, "Who the chat acts as"). By the design prompt it still publishes the design
   only with `ee-design push`, creates an issue only when the person agreed on it in the chat,
   and opens no merge request: the steps come from "Hand over to the factory".
   It runs `ee-design` and its file tools (read, grep, glob) without asking.
   The dashboard opens the design chat in Trust (#304, the owner's decision 15
   of `docs/designs/factory-lifecycle.md`), so a shell command or writing the
   design file runs without a card too. On a factory gateway that runs without
   approval cards (`install.sh factory` sets it) the chat keeps the mode it has,
   because no chat there shows a card and a chat's Trust would end that for the
   others (#335). Only where a policy refuses Trust on a gateway with cards does
   the chat keep its cards: then tell the person to answer each one in the chat
   (#178).
4. The person reads the design on the issue's page and presses "Hand over to
   the factory". That creates one issue per step, each with
   `Feature branch: feature/<name>`, `Part of #<n>` and a tier label.
5. The crews build the steps into `feature/<name>`. The merger merges those
   merge requests on green checks, without a person (a step that changes a
   gate path still waits for one; with `designs.step_checks` in `factory.yml`,
   only a step that changes `factory.yml`, a design or a gate path the feature branch's own `factory.yml` adds does, and a step needs
   only those checks, #96). The person approves one merge request: the
   last one, from `feature/<name>` into the default branch. On GitHub with one
   person in `humans`, who opened it with the page's button, it gets no approval:
   they merge it through the ruleset's bypass (step 4) once the merger's only refusal left
   is a person's approval (`needs a person's approval`, as it carries the design, or
   `only a person ships a whole feature`); a private repository on GitHub Free has no ruleset
   and so no bypass: there, with the pull request's own merge button.

The person's own token must be able to push a branch for this: step 1's
table, the Operator row, says what to add (with design tiers it is in the row itself, #577),
and the binding's Verify names a token that cannot (`operator_cannot_publish_designs`).

Check it after `.kcfactory/design-prompt.md` is on the default branch, on a test
issue with a T3 label that the person in `humans` filed when you asked them (never you): press "Design in chat"
and read the chat's first answer. It must list decisions with options, must
say it read `factory.yml` or `AGENTS.md` (EE's built-in text does not ask for
that, so this shows the repository's file is the one in use), and must not
have written code or a file. Then go as far as the publish (#577): ask the person to answer the
chat's questions in a sentence each, so it writes the design and runs `ee-design push`. Read how
it ended yourself, never from the person's account of it: `ee-design status <issue>` from the
design's folder, which names the branch and the published commit, or the refusal. A refusal
`push_no_rights` says "Your token cannot publish designs in this repository" and where to change
it: have the person change the token there (on GitHub the token is not pasted again) and press
Verify, then ask the chat to publish again. Close the chat and the issue after, and delete the
test design's `feature/` branch on the code host.

On a factory installed before this step existed: fill
`triage-prompt.md` of the installed copy again from the new `templates/triage-prompt.md` (it
gained the rule for an issue with no tier) and add `design-prompt.md` next to it,
in one merge request a person approves. The upgrade tool touches neither: both
live outside the package's copy.

## 8. Factory Costs

The Factory Costs app (`apps/factory-costs/` in the package) shows on the
instance's dashboard what each task cost: the crew's and triager's credits from
the instance's own records, and the AI reviews' credits from the
`kiro-usage/` files in the review jobs' artifacts. Read its `README.md` before
the first install.

**Nothing to set up for the code host** (#319). Factory Costs reads the repositories Issue Radar
EE serves on this gateway, each the way the radar reads it: its code host entry, its sign-in
proxy and its read account. It has no token, address or project of its own, so no step here
makes a token or writes a file for it: once the radar reads the repository, Factory Costs does.
With several repositories on the gateway the page covers all of them and can be cut to one. The
connection in a `forge.json` an older release left in the app's `data/` folder is not read, nor
its token file; the page's Settings say so once. Its price and budget still are: press Save in
Settings before that file is deleted. The accounts that are not people need nothing here either:
the radar names each repository's crews, triager, merger and app account (#548).

**On a factory gateway** that `install.sh factory` made, the app is already
installed, trusted on both lists and enabled, from the same installer bundle
(EE's `INSTALL.md`, "The factory gateway"): do item 4 only. Items 1 to 3
are for a gateway the app is not in yet.

1. **Package** the app from the package checkout, with what the instance needs
   and no node (the UI ships built):
   `tar -czf factory-costs.tar.gz -C apps/factory-costs app.json README.md assets backend ui/dist`.
   Note its sha256.
2. **Install** it on the instance as the gateway's user: unpack into
   `~/.kiro/crew/app-src/factory-costs/`, then
   `kirocrew app install ~/.kiro/crew/app-src/factory-costs`. If
   `kirocrew app list` already shows `factory-costs`, uninstall it first
   (`kirocrew app uninstall factory-costs` keeps its data) or the old version
   stays.
3. **Grant and enable.** The app's backend runs inside the gateway with the
   gateway's rights, so the grant is the owner's: **the person** adds
   `factory-costs` to both `agent.apps_trusted` and `agent.apps_trusted_local`
   (the dashboard asks for it on enable; on a box they own,
   `kirocrew config set` on both lists) and enables it in Apps, or allows you
   to run `kirocrew app enable factory-costs`. Tell them the sha256 from item 1.
4. **Verify** on the dashboard page Factory Costs, window 7 days (it holds the smoke test also
   after midnight, #647): the coverage
   chip says the code host is connected (not "partial"), and the smoke-test merge
   request from step 6 is in the issue table as "(no issue)" with CI rows for
   both reviews, each with credits above zero. Its attempts API shows them:
   `GET /api/apps/factory-costs/attempts?issue=&days=7` has rows with
   `"source": "ci"` and ids `ci:<job id>:review`. No CI rows: run diagnose
   step 8. A repository the radar cannot read shows the radar's own reason: fix it on the
   radar's Setup page, not in Factory Costs.

## 9. The crew

**First, the stop rule of step 4.** Run the binding's verify. If the default
branch is not protected against direct pushes (`branch_unprotected` or
`automation_can_push` in verify, or no `pull_request` rule in
`rules/branches/<branch>` on GitHub) and the report holds no written acceptance
from the person, stop here: the crew's account could push to the default
branch past every merge request.

**Then, when screenshots are on, a browser that starts** (#355). With
`evidence.screenshot_when` in `factory.yml`, the crew takes its screenshots on the factory
gateway's machine, so check before the crew is on that the browser of the repository's browser
test starts there: the start check of `start.md` step 7b, in the gateway user's login shell.
When it does not start, give the person the commands of "A browser on this machine"
(`start.md`) for this machine's system, wait for their "done" and check again; that is one
more exchange. Leave `paused: true` until it starts. When no command can make it start
(Amazon Linux 2), say so: the person either moves the factory gateway to another machine or
takes `evidence.screenshot_when` out of `factory.yml` in a merge request they approve.

The crew is on the binding since setup step 4, paused, with its own account
(`credential`) and `author`. Set, on the setup page or in the config file:

- `scope`: with `scope.mode: own` in `factory.yml` (the default, #535), the first crew takes
  `factory` with `tier::1`, or `factory` with `tier::2`:
  `scope: [factory, tier::1, "||", factory, tier::2]` (the scope label, `scope.label`, in
  each block). T3 and T4 are added by the person. EE refuses to save a crew scope that can
  take an issue `factory.yml` leaves out (`scope_outside_factory`, naming the missing label),
  and Verify names a crew that already has one (`crew_scope_outside_factory`). In full mode,
  the tier labels it works. A flat list means every entry must hold,
  so `scope: [tier::1, tier::2]` matches no issue (plan and apply warn
  `scope_never_matches`). For "any of these tiers" put `"||"` between them:
  `scope: [tier::1, "||", tier::2]` (EE `config.md`, "Scope", #147; the form
  before it, `[[tier::1, tier::2]]`, means the same). A single label
  (`scope: tier::1`) is one tier. The names are the same on GitHub;
- `model`: the one the team uses for code;
- `extra_prompt`: `templates/additional-prompt.md` plus one line telling the
  crew to read the factory section of `AGENTS.md` and `factory.yml` before it
  starts;
- `paused: false`.

In go-live it is part of the one plan ("Five exchanges", 4). On its own, later: Apply it through the door
("The door first": `ee-gateway export`, the patch, `ee-gateway plan`, then `ee-gateway propose
apply`), or the person saves it on the page; only after the door's refusal with the two blocks of
"Blocks you hand the person", which the person runs. The crew cannot
merge: its account has no right to, and only the merger step merges. Then the setup check of the
factory gateway must have no problem (`ee-gateway check` in this chat; when the door answers
`not_a_chat`, the person runs `carrier check <home>` in their own terminal and gives you its
lines), and verify on the binding none.

Without EE: **the person**, in the dashboard's Issue Radar, connects the
repository by its web URL and creates a crew on it with the same model and
prompt and auto-merge off.

## 10. Check it end to end

The fifth exchange (#552). Say in the chat what you will file and why ("I open one test issue
now, under your sign-in, to run the factory once end to end"), then open one small T1 issue
yourself, as the person, with the label `scope.label` (`factory`) when `factory.yml` has
`scope.mode: own` (the default, #535): without it the triager and the crews leave the issue
alone. It is a report that the code contradicts a line in the docs or a test, so the triager can
quote it.

**Check the contradiction before you file it (#749).** Read both sides on the default branch as it
is now, at its newest commit: the line of the docs or the test, and the code it speaks of. File
the issue only when the code still does something other than that line says, and quote both, with
their paths and lines, in the issue. When the code already does what the line says, it is no test
issue (a crew would find nothing to change and hand it back): find another one, and tell the
person in one line why the first one was dropped.

**Report each stage as it happens (#749).** Watch it as "Waiting" in `SKILL.md` says, in steps of
at most 60 seconds, from the filing to the merger's comment, and do not end the turn while you
watch: a message that says you will watch it and report each step with the time it happened is
kept by watching. Each time a stage is reached, send one message that names it and the time it
happened, before you go on waiting. The stages, in this order (#674): the label `factory` is on the issue; the triager gives
it its tier; a crew claims it and opens a merge request with a test; the pipeline runs its checks
and both AI reviews; then the merger either merges it, comments why (one comment with the marker
`factory-merger merged`) and the issue closes without `crew: in progress`, or comments that it
waits for a person's approval. Each step reads the issue (its labels and comments) and, once there
is one, its merge request (its state, its pipeline and the merger's comments).

**Pass a crew's question on (#749).** When the issue gets `crew: needs human`, or a crew's comment
on it or its merge request asks the person to choose, stop the watch at that stage and say it in
the chat: the crew's question in your words, each choice it names with what it would change, and
the crew's recommendation (yours too, only where it differs). Then wait for the person's answer, post it as "A crew's question on the
issue" below says (`kirocrew-routes`, "Answer a crew", the same rule), and go on watching from
that stage. Never answer a crew yourself.

In our run the machine part, from the label to the merger's
comment, took about 15 minutes; that is an example, not a promise, and it does not count the
person's approval. With T1 `automerge: false` (the person answered nothing to "What merges
alone", `configure.md` step 4) the merger's comment is the one that waits: tell the person where
to click. On the code host they open the merge request, read the change and approve it (GitHub:
**Files changed**, **Review changes**, **Approve**, **Submit review**; GitLab: **Approve** on the merge request).
Their login must be in `humans` of `factory.yml`; the button **Approve** in **Needs you** of
Issue Radar EE approves as the factory gateway's own account and counts only when that login is
there too. After the approval at the merge request's last commit the merger merges it on its
next run and the issue closes. Tell the person what that costs and how it ends: one approval per
T1 merge request until T1 automerge is turned on, which the advice ties to a passing tier-test
rerun or to 20 T1 merge requests in a row approved without changing the tier or the code, which
the digest counts (step 11); T3 and T4 keep `automerge: false` whatever the answer. If any
link stalls, run diagnose.

**A crew's question on the issue** (#744). When the crew asks on the issue (the issue carries
`crew: needs human`), say the question to the person in your words, with the crew's
recommendation, and ask what to answer. When the person gives the answer in the chat, post it
on the issue as a comment under the person's sign-in, in their words as given, ending with the
line "Posted by Carrier Factory for @<login>, from their words in the chat." (`<login>`: the
person's login on the code host), then take `crew: needs human` off: that wakes the crew. Never
post an answer the person did not give, and never word one for them. When the chat has said
nothing of it for 10 minutes, the person may answer on the issue themselves; their own comment
needs no line.

## 11. The digest (optional)

A once-a-day agent cron that tells the person what the factory did and what
waits for them: merged since the last digest, merge requests waiting for a
person (gate paths, design approval, AI review overrides), issues labelled
`crew: needs human` with the crew's question, and what is stuck. While T1 has
`automerge: false` it also counts the T1 merge requests a person approved in a
row without changing the tier or the code ("T1 approved without changes: N of
20"); at 20 the person may turn T1 automerge on. Offer it;
turn it on only if the person wants it.

1. **Ask the person** two things: when (default every day at 09:00 in their
   time zone; any cron expression) and where (the dashboard's notification
   bell, the default; or a channel they connected to the instance, such as
   Slack, Discord or Telegram).
2. **Fill** `templates/digest-prompt.md` for this project and save it on the
   instance outside the repository, next to the triager's prompt:
   `~/factory-<project>/digest-prompt.md`.
   - `{{forge}}`, `{{project}}`, `{{web_url}}`, `{{cli}}`, `{{read_rules}}`:
     as in the triager's prompt (step 7). `{{project_id}}`: the GitLab project
     id or its URL-encoded path; keep only the command block of this forge.
   - `{{state_file}}`: `~/factory-<project>/digest-state.json`.
   - `{{period}}`: the schedule's period in words (`24 hours`).
   - `{{timezone}}`: the person's IANA time zone.
   - `{{deliver}}`: empty for the bell. For a channel: `Then load the
     kirocrew-core::send_message tool with tool search and call it with
     session="<channel>" and the report as the message.`
3. **Register** the cron and pause it before its first scheduled run:
   `kirocrew cron add factory-digest-<project> "Read ~/factory-<project>/digest-prompt.md and follow it."
   --cron "0 9 * * *" --timezone <IANA zone> --approval-mode auto
   --no-persistent-session --hide-in-chat`, then `kirocrew cron pause <id>`.
   The session is not persistent: the state file is the digest's memory, so
   each run starts from a small context.
4. **Calibrate** with the person before it goes live: `kirocrew cron trigger
   <id>`, show them the report, and ask whether each section shows what they
   need. Change the prompt file, not the cron, until they agree; delete the
   state file before each trial so every trial covers the same window.
5. `kirocrew cron resume <id>`.

## Upgrading the package

A repository holds its own copy of the package in `.kcfactory/` (an older
install: in `factory/`, which the first upgrade moves, "The move" below), and may have
changed it (a fix the package does not have yet, a local lens for the review).
Copying a new package over that copy would undo those changes without a word.
Upgrade with the tool instead, from the new package. **The new package** is the
bundle folder `carrier` unpacked for that release (`~/.carrier/bundles/<TAG>/kirocrew-factory-<commit12>/`,
setup step 3, "Make it"; `carrier` checked it before it unpacked it), or the package the gateway
keeps of its release (`$KIROCREW_HOME/apps/issue-radar-ee/data/package`, `upgrade.md`); run the
tool from that folder. `tools/upgrade.py` and
`merger/bundle.py` need only Python 3 and git, no PyYAML (#14).

1. In a clean checkout of the repository, on a new branch
   `factory/upgrade-<date>` from the default branch:
   `python3 tools/upgrade.py <checkout>` (after
   `python3 merger/bundle.py --check` passes in the package). `--dry-run`
   first shows what it would do. A run that goes through says what it found
   (`upgrade: ...`): an installed copy in `.kcfactory/` (the upgrade below), a
   legacy copy in `factory/` (the move), or none (a first install, as configure
   step 5). A run that stops says why instead (step 2, step 3, a refusal).
2. Read what it prints. It compares each file with `.kcfactory/PACKAGE`, the
   record of the package the copy was installed from:
   - a file the repository did not change is replaced by the new one;
   - a file the repository changed and the package did not stays as it is;
   - a file both changed is merged: the repository's change is kept on top of
     the new file (a three-way merge with the old package's file as the base);
   - when a change here and a change in the package touch the same lines, it
     **stops, names the files and changes nothing**. Bring the package's change
     into each named file by hand, commit, and run it again;
   - a package file that was deleted here is put back and named; a file the
     package no longer has is left in place and named. It deletes nothing.
3. **No `PACKAGE`** (every install made before this tool): it stops
   with the files that differ from the new package. A copy whose few files all
   equal the new package's has nothing that differs: the tool then installs
   every package file it lacks (on the stand, 28 files) and writes the record;
   read that list before you commit. Get the package the copy
   was installed from (the installer zip of that time, or a checkout at that
   commit) and run `python3 tools/upgrade.py <checkout> --base <that folder>`.
   The right base makes most files "Replaced", not "Merged". With
   a `PACKAGE`, `--base` is needed only for a file that was changed
   here AND in the new package when the repository's history does not hold
   the old package's file: the tool then says "no old package file to merge
   with" and names the package commit to get. That happens for a file an
   earlier upgrade merged (the history holds the merged file, not the
   package's) or one changed in the commit that installed it. A file the new
   package did not change never needs a base. So keep the installer zip of
   the version in use while the repository carries changes of its own. Without
   the old package there is no base to merge with: bring the package's
   changes into the listed files by hand and commit; files that equal the
   package's need no base, so the next run goes through and writes the record.
4. It names the templates that changed in the package, and those new in it
   since the install (a first run without a `PACKAGE` cannot tell: compare
   all of them). The files configure filled from them are not touched:
   `.kcfactory/ci.gitlab.yml`, `.github/workflows/factory.yml`, the
   `AGENTS.md` section, `.kcfactory/review-calibration.md`,
   `.kcfactory/triage-prompt.md`, `.kcfactory/design-prompt.md` and the merge
   request template (`.gitlab/merge_request_templates/Default.md` or
   `.github/pull_request_template.md`, from `templates/merge-request.md`).
   Compare each with its new template and bring the change over by hand,
   keeping what configure filled in. A template the install's record does not
   name is listed as new: when no file was filled from it yet, install it as
   configure step 5 says; an older install filled the two prompts without
   recording them, so compare those as above.
5. Read `git status` and `git diff` (files the upgrade added show only in `git status`), stage everything under `.kcfactory/` with `.kcfactory/PACKAGE`
   (`git add .kcfactory/`, plus the files step 4 changed by hand, such as `AGENTS.md`
   or `.github/workflows/factory.yml`: `tools/upgrade.py` leaves its changes unstaged) and
   commit under the identity that opens the merge request, never the
   machine's own git identity, which may be somebody else's name and e-mail:
   `git -c user.name="<name>" -c user.email="<email>" commit -m "Upgrade the factory to <package commit>"`,
   then check `git log -1 --format='%an <%ae>'` before you push. Open the merge
   request as setup did (configure step 5: on GitHub you open it as the person,
   after their yes). Its approval is a person in `humans` other than its
   author where the forge forbids approving one's own (GitHub always; GitLab
   when the project prevents approval by the author); a repository with one
   person in `humans` is #2. It changes gate paths, so a person approves it.
   The merge request's own diff shows only what the package changed, so its
   body must show what this repository changed in the gate's code: copy the
   tool's list "Differs from the package after this upgrade" and, for each
   file in it, the output of the `git diff --no-index` command printed beside
   it (the package's file against the repository's), plus the list of files
   in `.kcfactory/` that are not from the package and the files that were put
   back. A run that says "nothing to do" still prints these lists when the
   repository's copy differs. The person approves those differences again
   with each upgrade. A cron
   install then also takes the new merger file (step 5b); an EE step runs the
   repository's file, so the merge is the whole upgrade. Issue Radar shows no
   package version: the upgrade took when the merge request is merged,
   `.kcfactory/PACKAGE` on the default branch names the new package commit, and
   the merger step's next run ends `ok`: read it with `ee-gateway runs <binding> merger`
   (step 5, item 6), a run that started after the merge.
6. `.kcfactory/review/` is the AI review the CI include runs
   (`.kcfactory/ci.gitlab.yml`, `.github/workflows/factory.yml`). In a repository
   whose CI does not include the factory's template it does nothing: no job
   reads it.
7. On GitHub, an upgrade from a workflow before #712 (the default branch's
   `.github/workflows/factory.yml` has no `pull_request_target` trigger): its
   reviews run on `pull_request`, which a branch rule of `factory` refuses. Unlike
   setup, crews already run, and while the environment has no rule a crew branch
   that adds its own workflow naming `factory` gets the key. So, in this order:
   1. **Pause this repository's crews** (`paused: true`, applied through the door as
      in step 9) before you open the upgrade's merge request, and read them back
      paused.
   2. **Wait for the turns that still run.** A pause stops new turns, not a turn
      already running, which can still push a branch. Read `ee-gateway status` every
      60 seconds until `finishing` is 0 (it counts every running crew turn and step of
      this gateway). When the person does not want to wait, the Hard stop ends them
      (`ee-gateway propose hard-stop`, their yes `yes, hard stop`, `ee-gateway run`); read `finishing`
      0, then resume the gateway the same way (`ee-gateway propose resume`) with the crews still
      paused.
   3. Keep the environment `factory` without a branch rule, or take an existing one
      off, only now: the crews are paused and `finishing` is 0.
   4. When the upgrade has merged, set the rule and read `key_env_ok` (step 3, "the
      branch rule of `factory`", items 3 and 4).
   5. Only then unpause the crews (step 9, `paused: false`). `key_env_open` or
      `key_env_unverified`: they stay paused (step 4, "Stop rule").

The tool refuses to run when `.kcfactory/` has uncommitted changes, or when
`.kcfactory/`, a folder in it or one of its files is a symbolic link or a
submodule. It writes only inside `.kcfactory/`, and in the move also
`factory.yml`, `.gitlab-ci.yml` and `factory/factory-merger.py`.

### The move from `factory/`

A repository installed before the `.kcfactory/` layout has its copy in
`factory/`: `factory/PACKAGE`, `factory/fcore.py` next to
`factory/factory-merger.py`, or `local: factory/ci.gitlab.yml` in
`.gitlab-ci.yml`. The same command moves it, in one merge request, then one
confirmation, then one small merge request. A `factory/` with none of these
signs is the repository's own folder and is left alone.

Before it writes anything it checks that it may run now, and stops naming
the check it could not make:

- the radar of this factory gateway reads both layouts: `ee-config gateway`
  prints `layouts: [legacy, kcfactory]`. The tool asks this gateway on
  `$KIROCREW_PORT`, which this chat of the factory gateway has, so give no port
  (#274; `--gateway-port` is for a person's own terminal); pass `--ee-config <the
  radar's bin/ee-config>` when `ee-config` is not on `PATH`. A radar without that line is too old:
  upgrade it first (operation B).
- every other factory gateway serving this repository (an added gateway,
  operation C) reads both layouts too. The tool cannot reach it: ask the
  person to run `carrier config <its home> gateway` there, and pass one
  `--confirm-gateway <name>` per gateway they checked, or
  `--confirm-gateway none` when there is no other.
- the default branch is green and no `factory: main red` issue is open, read
  with `glab api` or `gh api` for the host and project of `origin`, under the
  login this machine's CLI has.
- `factory.yml` is there and the tool can add `.kcfactory/**` to its
  `gate_paths`. When the list is in a form it does not edit (a `[...]` list
  over several lines, or no `factory/**` entry to put it next to), add the
  entry by hand in its own commit and run again.

Then, on the branch `factory/upgrade-<date>`:

1. It moves every tracked file of `factory/` into `.kcfactory/` with `git mv`
   (journal files at the top of `.kcfactory/` into `.kcfactory/journal/`) and
   upgrades onto the new package, each file's merge base from the old
   `factory/PACKAGE`. It rewrites `factory.yml` (`gate_paths` gains
   `.kcfactory/**` and keeps `factory/**`; `review.calibration` and
   `review.rules`) and the `local:` include in `.gitlab-ci.yml`. On GitHub
   compare `.github/workflows/factory.yml` with the new template (step 4).
   It names what it cannot change: the EE merger step and the triager's
   prompt file, the backlog crons, the repository's linter ignores (move
   each `factory/` entry configure added to `.kcfactory/`, step 4 of the
   list above).
2. It keeps `factory/factory-merger.py`, byte for byte the new package's
   merger, so the EE step that still runs that path keeps merging after the
   merge request lands. Stage what the tool changed: the moves are staged already, the rest
   is not (`git add .kcfactory/ factory.yml factory/factory-merger.py`, plus `.gitlab-ci.yml`
   or `.github/workflows/factory.yml` when it or you changed it). Then commit, open and get it
   approved as in step 5 above.
3. After it merges: rewrite each backlog cron of this gateway whose message
   runs `{{checkout}}/factory/backlog.py` to `.kcfactory/backlog.py`
   (`kirocrew cron update`), and ask the person to press **Use the factory's
   merger** on the binding's Setup page. EE then plans the merger step with
   `.kcfactory/factory-merger.py` and the triager's `prompt_file` with
   `.kcfactory/triage-prompt.md`; the person checks the plan and confirms it.
   Check that the step's next run ends `ok`: `ee-gateway runs <binding> merger`, a run that
   started after the person confirmed the plan (step 5, item 6).
4. Once the step runs the new path, open the last merge request: it deletes
   `factory/factory-merger.py` and removes `factory/**` from `gate_paths`.
   A person approves it.

A run that fails while writing prints the commands that bring the checkout
back (for the move, which ran in a clean checkout: the whole checkout).

## If a factory is already installed (older installer)

The factory runs on the open Issue Radar app, with a `factory-merger-<project>`
cron and a triager cron. Move it to EE in a factory gateway of its own (setup
step 3), one repository at a time. Nothing is deleted until EE has merged once. Do the items in order: each
one is a stop until it passes.

1. **The person's list, in one message, before anything else.** Each line gives
   the name, the page and the permissions. Ask for everything at once and wait
   for all of it.

   GitHub (a personal account: Settings → Developer settings → GitHub Apps →
   New GitHub App; after creating each App, Install it on this repository only,
   then send its App ID and installation ID, the number in the installation's
   URL, and generate a private key):
   - **triager App**, e.g. `<project>-triager`: the Triager row of step 1's
     table, nothing else (no Contents write). It is new: the old
     triager acted as the crew, and EE refuses a triager that shares the crew's
     login. Its private key goes on EE's setup page (a `file` credential).
   - **automation App**, e.g. `<project>-automation`: the Automation row of
     step 1's table: read-only except Issues, which is read and write (set for a
     chat outside a crew; since #379 such a chat acts as the person). Its key goes on
     the setup page.
   - **crew App**: the old crew's App (the one the instance's `gh` used), kept.
     First the person checks it against the Crew row of step 1's table,
     on the App's settings page (Permissions & events, and the installation's
     Repository access): that row and Metadata read, nothing else, installed on
     this repository only. You can
     read the same thing yourself, read-only, with the App's JWT:
     `gh api /app --jq .permissions` and
     `gh api /app/installations --jq '.[] | {id, repository_selection, permissions}'`
     (`repository_selection` must be `selected`; that does not name the
     repositories: list them as in step 1, "An App that already exists", with
     this repository the only one). More than that row (its "add only when" rights only when their use
     applies; Administration or all repositories never): stop, and have the
     person narrow the App to the table or
     create a new one as below; EE would hand the wider grant to crews. Then
     the person sends its App ID and installation ID and generates a new
     private key for it. EE's setup page stores that key as a `file` (a file
     crews can read) and the crew's `github-app` credential points at it;
     `factory.yml` `crew` stays. If they would rather have a new App, e.g. `<project>-crew`:
     the Crew row of step 1's table, installed
     on this repository only; item 5 then changes `crew` to `<app slug>[bot]`.
   - **merger App**, only if the old merger used a token (often the owner's own
     fine-grained token): `<project>-merger` with the Merger row of step 1's
     table, no Administration. Its private key goes into Kiro
     Crew's vault (Settings → Secrets) as `factory-merger-<project>-key`, never
     into a file or the chat. An existing merger App: only the key into the
     vault.
   - **their own operator token**: a fine-grained token on this repository for
     their dashboard actions (EE's setup page, operator step). It must not be
     the merger's.
   - **the answer to "What merges alone"** (`configure.md` step 4), asked as
     there with its three answers and their price, none preselected, also when
     the old `factory.yml` has every tier off: that was no answer of theirs.
     It sets each tier's `automerge` (item 5) and the gate: EE's forge gate
     with the answer nothing, otherwise no gate (step 4). For the
     gate: in Settings → Rules → Rulesets, the default branch's ruleset requires
     a pull request with one approval from Code Owners and dismisses stale
     approvals, and the merger App is removed from its bypass list; a
     `CODEOWNERS` whose `*` line names only people in `humans` goes into item 4's
     merge request. On a private repository without Pro, the step 4 stop rule
     applies: Pro, public, an organization, or a written acceptance.
   - **nothing to install on their side**: you make the factory gateway
     yourself in item 2 (setup step 3). Their own gateway, the desktop app
     included, gets no EE install, no shim line and no restart.

   GitLab (Settings → Access tokens of the project or group): a triager token,
   an automation token and a crew token with the role and scopes of step 1's
   table, their own operator token, and the same
   gate decision for Premium or Ultimate; nothing to install on their side. The crew
   token is new: the old crew's token is the instance's own `glab` login, which
   EE uses only outside crews and steps (setup step 4, "No shared accounts"),
   and its value would have to be read out of that login's config. Item 5 then
   names the new crew's bot in `factory.yml` `crew`. The merger keeps its token.
2. **Setup steps 1, 2 and 3.** The factory gateway's core at the version in
   `ee.lock`, then the factory gateway with EE in it (setup step 3). As soon
   as the factory gateway runs, check `carrier config <home> gateway` prints `merges: 0
   repositories` (setup step 3, "Merging and triage, per repository"). Nothing else before
   that.
3. **Setup step 4**, with the accounts from item 1: the binding, every crew
   paused. On GitLab the merger keeps its identity: point EE's merger credential
   at the vault secret the cron used (`{kind: crew-vault, name:
   factory-merger-<project>}`), and the person types that secret again on the
   factory gateway's **Settings → Secrets** (setup step 4, "Secrets"). Keep it
   on the own gateway too until the old merger is gone. On GitHub: the merger App
   as a `github-app` credential with its key in the vault (step 5, item 3).
4. **Checks that would stop merging later**, while the old merger still runs:
   - step 5, item 2 (the step's Python with PyYAML): the step on the factory
     gateway runs `<home>-core/bin/python`, that home's own core, checked with
     item 2's block. Not the `python3` the step's `PATH` finds (on a stock Mac the
     Command Line Tools' 3.9 without PyYAML, and Homebrew's has none either), not
     the own gateway's or the desktop app's Python, and nothing you install for
     it (#463). A `stop` there is a stop before item 6;
   - step 4: branch protection and the forge gate as the person decided in
     item 1; write the choice into the report. The stop rule of step 4 holds
     for item 7.
5. **The repository**, through one merge request a person approves:
   the installed copy in `.kcfactory/` (an old copy in `factory/` moves first:
   "Upgrading the package", "The move from `factory/`"), its
   `factory-merger.py` as the package has it (diagnose step 2),
   `.kcfactory/triage-prompt.md` (step 7), `factory.yml` `triager` changed to the
   new triager's login (on GitHub `<app slug>[bot]`; otherwise the merger
   ignores every tier it sets and reads each issue as the highest tier),
   `factory.yml` `crew` changed to the crew's EE login if it is a new account
   (otherwise the merger does not take its merge requests as the crew's), each
   tier's `automerge` as the answer to "What merges alone" of item 1 sets it
   (`configure.md` step 4, its table: T1, or T1 and T2, `true`; every tier
   `false` with the answer nothing), and `CODEOWNERS` if the person answered
   nothing (the gate). Files that already match the
   package stay out of it. Wait for the merge: the old merger cron still runs
   and merges it after the person's approval (it touches gate paths), so no one
   merges it by hand.
6. **Turn the old parts off** for this repository:
   - in Issue Radar, pause this repository's crews;
   - the merger cron: find its id with `cron_list` (or `kirocrew cron list`)
     and `cron_remove` it. On GitLab its vault secret stays (item 3);
   - the triager cron: `kirocrew cron pause <id>`.

   Issues filed from here on wait until item 7.
7. **Switch over**, in this order, only now that the old merger cron is
   removed and the old triager paused: the merger step on the binding (step 5,
   items 3 and 4); the triage crew (step 7); the crew unpaused (step 9, after
   its stop rule); then, in a chat of the factory gateway, `ee-gateway propose switches merging
   <binding> triage <binding>`, the person's yes, `ee-gateway run` (only after the door's refusal,
   the person turns on "Merges here" and "Triages here" in the repository's Merging and triage
   block); then Run now (step 5, item 6) and Wake now (step 7). Before the switch they answer 409
   `merging_off` or `triage_off`.
8. **Check once.** `ee-gateway check` in a chat of each factory gateway (only after the door's
   refusal, the person's `carrier check <home>`) has no problem (warnings named in the
   report), and one test issue goes the whole way, as in step 10: triaged by the
   new triager, a merge request by the crew's account, approved by a person,
   merged by the merger step (its run log says `merged`, and the forge names the
   merger's account as the one that merged).
9. **Only then** disable the open Issue Radar app, if no other repository on
   this gateway still uses it (`kirocrew app disable issue-radar`, or Apps on
   the dashboard), and remove the paused triager cron. The old go-live also
   left a paused agent cron `factory-merger-setup-<project>` (step 5b, "When
   you are not in a dashboard session"); its tools run without a person, so
   remove it too (`kirocrew cron remove <id>`). GitHub, a kept crew App: the
   person deletes its old private key on the App's settings page (Private
   keys), keeping only the one EE uses, so the key the instance's `gh` held
   stops working.

**Rollback**, at any point: first the repository's merging and triage off (in a chat of the
factory gateway, `ee-gateway export` into a file, `merger_off: true` and `triager_off: true` on
the binding, `ee-gateway propose apply <file>`, then the person's yes and `ee-gateway run`; only
after the door's refusal, the person turns off "Merges here" and "Triages here" in the
repository's Merging and triage block) and pause the EE crews. Then:
- enable the open Issue Radar app again if it was disabled, and resume this
  repository's old crews;
- the triager: `kirocrew cron resume <id>` while it is only paused; after item
  9 removed it, add it again as in step 7, "Without EE";
- the merger cron, added again as in step 5b, and the person approves its grant
  again. GitLab: its vault secret is still there (check its expiry). GitHub: the
  cron took a ready token, and a token a person minted from an App expired an
  hour after minting. The person mints a new one (or uses a fine-grained token
  the ruleset lets bypass, `DESIGN.md`) and stores it as
  `factory-merger-<project>` in Settings → Secrets before the grant. A
  fine-grained token needs the ruleset to let it bypass: once the factory is
  restored (back on EE, or the cron on App tokens again), take that bypass out
  of the ruleset and revoke the token;
- `factory.yml`: if item 5 changed `triager` or `crew`, revert those lines
  through one merge request a person approves, after the merger cron is back
  (it merges it). Otherwise the old triager's tiers are ignored and the merger
  does not take the old crew's merge requests as the crew's.

## Report

What is on, by name: the repository's "Merging after approval" (the run's `merging`, or the
repository's page) and its "Triages here" (the run's `triage`), each on or off. The EE release (`ee.lock`) and the merger step's first run (a first run that says
`merging_off` means "Merging after approval" is still Off: step 5; or,
without EE, the merger's job id and bundle sha256), the Factory Costs tarball
sha256, the digest's job id and schedule (or that the person declined it),
token expiry dates, what the person still has to do, and what the next readiness level would turn on.

Say per tier whether it merges alone, in plain words for the maintainer:
automerge is set per tier, from the person's answer to "What merges alone"
(`configure.md` step 4), independently of the tier test; T3 and T4 always have
`automerge: false`, so each of their merge requests waits for one approval from
a person, and T2 too unless the answer was fixes and small additions. When T1
is off too, say so with the answer, the advice (the tier test's result by
cause), what it costs (one approval per T1 merge request, on a green pipeline
the merger says it would merge), and the two ways it comes on: a passing
tier-test rerun, or 20 T1 merge requests in a row approved without changing
the tier or the code, which the digest counts.

Backlog: `onboard.md` "Backlog" works through the issues and contributor merge requests that were open before the factory, once full mode is on.
