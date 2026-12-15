# Carrier Factory

**The guide for the person who runs a factory: [docs/guide/README.md](docs/guide/README.md).**
Install, a day of work, move, add, upgrade, stop, remove, and what to do when something goes wrong.

Kiro Crew is the program on your machine that runs AI agents and shows them in its dashboard; one
running Kiro Crew is a *gateway*, and the one you use every day is your own gateway. The Carrier
factory is a set of agents that take the issues of one repository, open pull requests for them
with tests and an AI review, and merge the ones that passed and that its rules let it merge alone. Installing it adds a second Kiro Crew
on the same machine, the *factory gateway*, where the factory shows up as the app Issue Radar EE.
This page calls it the factory from here on. It says *pull request*, as GitHub does; on GitLab the
same thing is a merge request. It works with GitLab or GitHub.

The installer brings three agent skills. One checks whether an agent can work in your repository
on its own and brings the repository there. One turns the repository into the factory. The
third, for routes, sets the order in which the steps of a large task start.

This is sample code, not for production use without your own security review.

## Use it

**An existing repository needs adaptation first.** Before the factory's rules go in, the agent
checks whether an agent can work in the repository on its own and fixes what you accept. CI must be
on and green on the default branch. The agent writes documents for agents, and you read and merge
two pull requests of that check before the setup pull request. As one dated example, in the GitHub
cold run of December 2026 the check took about 2.5 hours and 35 Kiro credits before the first line
of `factory.yml`, and the whole run used about 208 GitHub Actions minutes (30 runs, Linux only),
about 60 of them on one failing end-to-end test.

**The Kiro key on GitHub.** The AI review needs your Kiro API key as a secret of the repository.
Any branch pushed to the repository can bring a workflow file that reads that secret before anyone
reviews it; on a private repository of a free account, GitHub documents nothing that stops this.
Read "Known limits" below before you install, and use a key made only for this repository's
checks.

In this order:

1. Kiro Crew runs on your machine: your own gateway's dashboard opens.
2. The boxes of [Before you start](docs/guide/02-before-you-start/) are checked.
3. In your own terminal, get `carrier`, the installer's one command, at a release tag `vX.Y.Z`
   (it fetches the installer over HTTPS from its GitHub repository), and put its skills in place.
   `git ls-remote --tags https://github.com/aws-samples/sample-carrier-software-factory` lists the
   release tags; take the newest `vX.Y.Z`:

       uv tool install --python 3.12 --force "git+https://github.com/aws-samples/sample-carrier-software-factory@vX.Y.Z#subdirectory=carrier" && carrier skill

   `carrier skill` puts the installer's three skills (`kirocrew-factory`, `kirocrew-routes` and
   `repo-readiness`) in `~/.carrier/skills` and adds that folder to your own Kiro Crew's skill
   paths. You should see each skill's name with its folder and one line of what it does, and the
   first time also `carrier: added ~/.carrier/skills to the skill paths of your own Kiro Crew
   (skills.extra_paths), so its chats find the factory skills`.
4. `git clone` your repository on this machine, if it is not there yet.
5. Open a new chat in your own gateway: a chat lists its skills when it starts.
6. Choose the clone as the chat's folder, with the folder chip of the new chat.
7. Set the chat to **Trust**: the mode button under the message box shows **Normal**; choose it,
   then **Trust**.
8. Tell your agent:

   > Set up the Carrier factory here

What the agent then does, in this order: it installs the factory gateway with `carrier install`;
then it checks the repository, which may open two pull requests and needs CI on; then it asks
you a few questions, creates the accounts the factory acts under (GitHub Apps on GitHub) and
opens the setup pull request with the factory's rules for you to review (`skills/kirocrew-factory/setup.md`, "Getting
carrier"). From the factory gateway's start on, the work goes on in a chat of the factory
gateway, not of your own gateway: in its Issue Radar EE you press **Set the factory up on an
existing repository**, because that chat's agent can read and change the factory's settings.

To check the repository only, without the factory:

> Check whether this repository is ready for agents

Without git access to the installer's repository, the release zip is the way by hand: unpack it
and name its folder in both requests ("from the installer in `<the folder>`";
`apps/issue-radar-ee/INSTALL.md`).

When something stops working, [When something goes wrong](docs/guide/11-when-it-goes-wrong/) lists
the failures a newcomer meets first, with what to do; for anything else, ask your agent what's
wrong with the factory.

## The skills

`skills/repo-readiness` works with any agent and needs nothing else installed.
It has three modes. It judges a repository by the practices in `skills/repo-readiness/kb/`:

- **assess**: change nothing but the report and its results file; measure two things, each
  with its own level.
  *Start*: do the docs tell an agent where the code it changes lives, what
  depends on it and what must stay true (checked by a fresh agent answering
  questions from real recent changes, from the docs alone). *Finish*: can an
  agent prove its change from a fresh git worktree (install, build, tests, the
  app in isolation, next to another worktree). Ask only what running cannot
  answer; report both levels and a plan, with one row per practice in a numbered results
  file, `agent-readiness-results/0.md` the first time;
- **remediate**: carry out the accepted plan as two pull requests, the
  checks first and then the docs, and end with a clean reassess whose results file says what
  moved;
- **reassess**: the same assessment later, of the commit that is checked out: it writes the
  next numbered results file, never changes an earlier one, and reports what moved since.

The report it leaves in the repository, `docs/agent-readiness.md` (or
`contributing/agent-readiness.md` when the repository keeps its contributor
docs there), is what the factory reads.

`skills/kirocrew-factory` has eight modes (`skills/kirocrew-factory/SKILL.md`,
"Pick the mode"), each with its own file:

- **set up**: install or upgrade Kiro Crew and Issue Radar EE (the release pinned in `ee.lock`),
  here or on a server or in your AWS account if you ask, and connect the repository
  (`skills/kirocrew-factory/setup.md`);
- **start**: a new project from an empty repository, in a chat of the factory gateway: the skeleton
  with its checks and docs, then the factory's rules for a project with no history, as two merge
  requests the person approves, then the first design (`skills/kirocrew-factory/start.md`);
- **onboard**: a busy repository with no `factory.yml`: readiness and configure on a mirror first,
  then one pull request to the live repository (`skills/kirocrew-factory/onboard.md`);
- **configure**: read the readiness report, derive the factory's rules from the repository for the
  levels it reached, and open the pull request (`skills/kirocrew-factory/configure.md`);
- **add or move a factory gateway**: another factory gateway on this machine or a server, or the
  factory gateway moved to another machine (`skills/kirocrew-factory/gateways.md`);
- **upgrade**: the factory on a new release, the gateways first, then the repository
  (`skills/kirocrew-factory/upgrade.md`);
- **diagnose**: check the readiness report again, check that every part of the factory is alive, and
  say what to fix (`skills/kirocrew-factory/diagnose.md`);
- **remove**: an added factory gateway, the factory from one repository, or everything, after the
  person's written yes (`skills/kirocrew-factory/remove.md`).

The code the factory skill installs lives next to it: `factory/`, `merger/`,
`review/`, `apps/factory-costs/`, `templates/`.

## Known limits

- GitLab Free and CE have no protected environments, so a merge request that
  edits `.gitlab-ci.yml` can read the factory's CI credentials (`KIRO_API_KEY`,
  `FACTORY_READ_TOKEN`) before a person approves it. The mitigation is a Kiro
  API key made only for this repository's checks, whose use the person watches
  and which they revoke in Kiro (Kiro offers no credit limit on a key), and a
  short-lived `read_api` token; the person accepts the risk at configure time
  (`go-live.md` step 3).
- On GitHub the AI review needs your Kiro API key as a secret of this repository or of its
  environment `factory`. Any branch pushed to this repository can bring a workflow file that reads
  that secret before anyone reviews it. The factory's crews push branches, and their GitHub Apps may
  change workflow files. On a private repository of a free account, GitHub documents nothing that stops this. In one run on such an account (GitHub Free, December 2026), an environment `factory` limited to the default branch did refuse a branch's own workflow; GitHub documents no such protection on that plan, so the factory makes it where GitHub lets it and still counts on nothing more. On a public repository, GitHub Pro or an organisation, keep the key in the environment
  `factory` and limit that environment to the default branch, a rule set after the setup pull
  request merges. Require no reviewer for it: a reviewer would have to approve every review run.
  Pull requests from forks never get the key. Use a key made only for this repository's checks,
  watch its use in Kiro, and revoke it if you see use you did not expect. If `KIRO_API_KEY` is also
  a secret of the repository itself, left from GitHub Free or set by hand, delete that copy once the
  key is in the environment `factory`: a branch's own workflow file can still read it.
- GitHub, a private repository of a free personal account: by GitHub's docs no environments, and no branch protection or rulesets (creating one answers 403 "Upgrade to GitHub Pro or make this repository public"). `KIRO_API_KEY` is then a repository secret, as above (#755: in one run on GitHub Free the environment `factory` and its default-branch rule were there and worked; the factory makes them where GitHub lets it, and plans as if they were not), and
  the crew's App can push to the default branch directly. The person accepts both in writing,
  or the repository becomes public, gets GitHub Pro or moves to an organization (`go-live.md`
  steps 3 and 4).
- Factory Costs reads every repository Issue Radar EE serves on the gateway.

## Develop

The scripts need Python 3.10 or later, PyYAML and git; nothing else. The tests also need pytest
and aiohttp (both in `requirements-dev.txt`) and bash. Install into a virtual environment: a
managed system Python (Homebrew, Debian 12 and later) refuses a plain `pip install`.

    python3 -m venv .venv && . .venv/bin/activate
    python3 -m pip install -r requirements-dev.txt
    python3 -m pytest -q tests apps/factory-costs/tests

CI (`.gitlab-ci.yml`) runs the last two commands in the `python:3.12` image, without a virtual
environment. CI runs in the home repository on GitLab; the GitHub copy has none yet
(`CONTRIBUTING.md`, "Where the work happens").

The tests run every forge call against recorded GitLab and GitHub answers, so they need no
network, token or Kiro Crew.

The installer ships as one zip with the pinned Issue Radar EE release inside:

    python3 tools/build_bundle.py --ee-zip <path>/issue-radar-ee-<version>.zip \
        --ee-repo <issue-radar-ee checkout> [--ref <commit>] [--out dist]

It takes the files of the commit (not the working copy), refuses a commit without a tag (a
release, or `stand-*` for a stand build; the tag goes into `TAG`, which `tools/upgrade.py`
needs), refuses an EE zip that does not match that commit's `ee.lock`, adds EE's module docs from `--ee-repo` at `ee.lock`'s commit
as `ee-docs/`, and writes `kirocrew-factory-<commit12>.zip` and its line in `SHA256SUMS` next
to it. It prints the zip's sha256: put it in the pull request's description or send it to the
person yourself, apart from the zip, because setup checks the zip against a value that did not
travel with it. The run reports in `docs/runs/` show what the skills did on real
repositories.

## License

Apache-2.0. See `LICENSE`. `apps/issue-radar-ee` is derived from Kiro Crew's Issue Radar,
which is published under Apache-2.0 too.
`NOTICE` says what is derived from it, and `THIRD-PARTY-LICENSES.md` lists what the repository
includes, installs or runs from others. How to contribute: `CONTRIBUTING.md`; the code of
conduct: `CODE_OF_CONDUCT.md`. Report a vulnerability as `CONTRIBUTING.md` says, never in a
public issue.
