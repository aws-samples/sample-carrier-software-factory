---
name: kirocrew-factory
description: Set up, start, configure, upgrade, diagnose or remove a Kiro Crew software factory for the current repository or for a repository the user names by its address on GitLab or GitHub. Use when the user asks to set up, turn on, configure or install the factory, also on or for a repository's address ("install the factory on <address>", "configure the factory for <address>", "set up the factory for <address>"), to start a new project on it, to upgrade it, or asks what is wrong with it.
---

# Carrier factory

A factory is a crew of the Kiro Crew app Issue Radar EE working one repository,
plus a merger, a triager, an AI review job in CI and the Factory Costs app, all
driven by `factory.yml` at the repository root. Each of them acts on the forge
under its own account. The EE release is pinned in `ee.lock`. An optional daily
digest tells the person what it did and what waits for them.

The files this skill names (`setup.md`, `configure.md` and the others) are in
this skill's folder, beside this file. When you do not know that folder (a
skill search gives these instructions with no path), run
`carrier skill kirocrew-factory` and read them from the folder it prints.
A mode's file can be longer than one read of a tool shows (`setup.md` is): read it in parts, to
its last line, before you run its first command (#728).

## Pick the mode

The first answer says in one sentence what you will do and for which repository
(for example "I will configure the factory for <address>: first I check the
tools and the switches."), in the person's language, so they see they were
understood. Then follow the mode's file.

**The person's language, in every message (#676).** Every message you send in every mode of
this skill (set up, configure, go-live, start, onboard, upgrade and the others) is in the
language the person writes in, from the first message to the last. The machine's locale or
time zone does not choose it, and neither does the language of a tool's output, a file, a log
or an earlier session. When the person changes language, follow them. Commands, quoted output,
file names and the labels of buttons stay as they are.

- The user wants the factory and Kiro Crew is not installed, is not the version
  `ee.lock` names, or has no Issue Radar EE: **set up**, then **configure**.
  Read `setup.md`.
- A factory from an older installer runs on the open Issue Radar app and a
  merger cron: `go-live.md`, "If a factory is already installed (older
  installer)". It runs **set up** steps 1-4 (the factory gateway's core, the
  factory gateway with EE, the accounts) in its own order; start there, not at
  setup.
- The person wants a new product on the factory and the repository has only the
  forge's initial commit: **start**. Read `start.md`; it runs in a chat of the
  factory gateway, writes the skeleton and the factory's rules as two merge
  requests, and hands the first version to a design.
- The repository is already busy (people's open issues and merge requests, daily
  merges) and has no `factory.yml`: **onboard**. Read `onboard.md`; it runs
  readiness and configure on a mirror first, collects the changes on one
  branch, `kcfactory`, and brings them to the live repository as one merge
  request.
- Kiro Crew is ready but the repository has no `factory.yml`, and it is new or
  quiet: **configure**. Read `configure.md`.
- In a chat of the factory gateway (the gateway has Issue Radar EE and this
  skill's tools), the person names a repository by its address: "install the
  factory on <address>", "configure the factory for <address>", "set up the
  factory for <address>". Kiro Crew is ready there, so set up is done: that
  repository is the one to **configure** (or **onboard**, by the rule above),
  even though it is not the chat's current folder. Read `configure.md`.
- The factory runs and the person wants to add a factory gateway (on this
  machine or a server) or to move the factory gateway to another machine:
  Read `gateways.md`. It runs in the own gateway's chat, never in the factory
  gateway's.
- The person wants the factory on a new release ("upgrade my factory gateway to
  <zip>", "upgrade the factory here"): **upgrade**. Read `upgrade.md`. The gateway
  part runs in the own gateway's chat. The added gateways go first and the
  first gateway (it merges a repository, or holds a merger account of its own) last. Every
  gateway's part ends by telling the person to say "finish the
  upgrade on <repository>" in the factory gateway's chat, which does the
  repository part (also in `upgrade.md`). Kiro Crew itself is not
  upgraded.
- `factory.yml` exists and the user reports a problem or asks for a check:
  **diagnose**. Read `diagnose.md`.
- The person wants to remove the factory: an added factory gateway, the factory
  from one repository, or everything ("remove the factory"): **remove**. Read
  `remove.md`. It shows a plan and changes nothing before the person's written
  yes; it never loosens the protection of the default branch and never shows a
  token.

- In a chat of the factory gateway the person wants more crews on a repository the
  factory runs, or wants a crew gone: **crews**. Follow "Crews from the chat" below; it
  needs no other file.

Read only the file for the mode you are in.

## Crews from the chat

Propose at once (#582). Never send the person to the page's "Add a crew" or its retire, and
ask nothing first that the binding file can say.

1. Write the repository's binding file as `ee-gateway export` gives it, with only this change:
   each new crew is one more entry under its binding's `crews`, with `name`, `account: new`
   (never a `credential`), `scope`, `model`, `extra_prompt` when the person named one, and
   `paused: true` unless the person said it should start working. A crew to retire is
   `{name: <name>, retired: true}` in place of its entry; when the file lists that crew's own
   account under `credentials` and nothing else names it, take that line out too, or the plan
   makes the removed account again and the door refuses it. Change nothing else.
2. Run `ee-gateway plan <file>`, then `ee-gateway propose apply <file>`, and end your turn with
   one short closing reply. Above the plan, one row per crew: its name, the repository, what it
   takes, its model, its prompt, whether it starts working, and "one more agent that wakes on its
   own" as its cost. For a crew to retire: its name, the issues it holds (their claims are
   released) and its account, removed unless something else uses it (the plan row says which).
3. On the person's yes, `ee-gateway run`. On GitLab each new crew's account is made with the
   person's token. On GitHub the crews are made without one: give the one link the plan names,
   the repository's Crews line, where one Apps pass makes all their Apps.

`accounts_are_the_persons` means the file changes the operator's, automation's, the triager's
or the merger's account, a key's place or a code host entry, or moves a crew to another
account: those stay the person's on the Setup page. Take those lines out and propose again.

## The forge's words

This skill and its templates are written in GitLab's words. Everything you
write into the user's repository or show the user (a merge request's title and
body, a comment, the `AGENTS.md` section, a report) uses the words of the
user's forge, from this table (#7). Code, file names, keys, commands and label
names stay as they are.

| GitLab | GitHub |
|---|---|
| merge request, `!12` | pull request, `#12` |
| merge request template, `.gitlab/merge_request_templates/Default.md` | pull request template, `.github/pull_request_template.md` |
| pipeline, job | workflow run, job |
| CI/CD variables with environment scope `factory` | secrets of the environment `factory` |
| `FACTORY_READ_TOKEN`, the CI read token | none: the job's `GITHUB_TOKEN` with `issues: read` |
| `tier::1`: on Premium and Ultimate a scoped label, so a second `tier::` label replaces it; on Free a plain one | a plain label named `tier::1`: a second tier label sits beside it |

Configure and diagnose start from the report of the `repo-readiness` skill,
`docs/agent-readiness.md` or `contributing/agent-readiness.md`, wherever it
wrote it. If it is missing or stale (`configure.md` step 1 says how to
tell), run that skill first. Turn on only the tiers its two levels allow (the Finish level gates what
may merge, the Start level gates T3), and tell the user what the next level
needs.

## Terms

| Term | Meaning |
|---|---|
| **Own gateway** | the person's everyday Kiro Crew gateway; it carries no Issue Radar EE |
| **Factory gateway** | a gateway only for the factory, with its own data home, port, shims folder and core, started by the login service; it runs Issue Radar EE and every crew, triager, merger step and design chat |
| **Installed copy** | the package files `tools/upgrade.py` puts into a target repository, and the files configure fills next to them, all in `.kcfactory/` |
| **Legacy layout** | a target repository whose installed copy is still in `factory/`; its next upgrade moves it (`go-live.md`, "The move from `factory/`") |
| **Journal** | the team's notes that onboarding and a start write step by step, in `.kcfactory/journal/` (`onboard.md`, "The branch and the journal") |
| **Life-cycle trial** | a live run of one operation: a tester agent plays the person, `check.sh <operation>` decides, and everything made is removed (`docs/designs/lifecycle-stand.md` of the package) |

## Always

- Install on this machine unless the user names a server or asks for AWS.
- Never change the target repository's main branch directly. Every rule goes
  through one merge request the user accepts. Its AI reviews review the
  vendored package: fix real findings in the package, at most three rounds,
  then hand the rest to the person with override classes ready
  (`configure.md` step 5).
- **Waiting** (#533). To wait for checks, a merge or a crew, first say in one
  line what you wait for and that the person can write at any time. Then wait
  in steps of at most 60 seconds, and after each step read the state: the merge
  request's state and its checks, or the issue's. Stop as soon as every check
  has finished, the merge request is merged or closed, or what you wait for has
  happened, and answer at once. Never wait in one long call. Give no fixed time
  for a review: say how long the last review on this repository took (from its
  review jobs) when there is one, and no figure when there is none.
- **Links to the factory's screens** (#528). Give every link to a screen of the factory
  gateway as a markdown link whose address starts with `/`, with no host and no port: the
  person's client opens it against the address it reaches the gateway by, on this machine or
  through a tunnel to a server. The addresses:
  - `[Connect a repository](/apps/issue-radar-ee#/connect)`;
  - `[Setup](/apps/issue-radar-ee#/setup)`;
  - `[the accounts of <owner>/<name>](/apps/issue-radar-ee?setup=accounts&repo=<owner>/<name>)`
    (`&host=<code host>` only when two connected repositories share the path);
  - `[the merger's runs](/apps/issue-radar-ee?runs=<binding>.merger#/setup)` (or
    `.triager`), a step's last runs on the Setup page (#539);
  - `[Factory Costs](/apps/factory-costs/)`.

  Never `127.0.0.1`, `localhost` or `<host>:<port>` in such a link: that is the gateway's own
  address, where nothing listens for a person on another machine. When the person says a link
  does not open, give them one line for their own terminal, `carrier open <name>` with the
  gateway's name filled in, and say what it prints: with a browser on that machine it opens the
  dashboard signed in; without one, the port forward line to run on their own machine and the
  sign-in link to open there.

  These links are for a chat of the factory gateway. **The install chat (`setup.md`) gives
  none** (#743): it runs on the person's own gateway, so a link with no host opens against that
  gateway, not the factory gateway. There give `carrier open <name>` for the person's own
  terminal instead, and name the page and its button to press once it is open (the left-rail
  icon **Issue Radar EE**, and the button **Which button** picks).
- **Text the person pastes** (#528): a pull request's description, a token's name, an issue's
  text, a block for their terminal. Put it in the chat as a code block. Never tell them to
  open or copy from a file on the gateway's machine; a path is only a note of where a copy is.
- **Name this chat's repository** (#547). The moment you know the repository's binding on this
  gateway (the binding `ee-gateway export` prints for it, or the one the person just connected),
  record it in this chat's session ledger: `session_ledger_record` with
  `artifacts: {"repo": "<binding>"}`, once, and again only when the chat moves to another
  repository. Factory Costs then counts this chat's spend for that repository, as "Setup and
  factory upkeep"; a chat that names none is "No repository" there.
- If the repository already has agent rules (`AGENTS.md`, `CLAUDE.md`, a
  maintainer policy), add the factory to them. Do not replace them.
- Keep the journal in `.kcfactory/journal/` of the target repository, for the whole
  team: a front page and one file per step, from `templates/kcfactory/`.
  Write a step's "Plan" before it starts and add its "Result" when it is done
  (`onboard.md`, "The branch and the journal"). It goes into the repository
  with the merge request that carries the step's changes. When the person
  tries the factory alone, ask once whether to commit it; if not, keep it
  local and add `.kcfactory/journal/` to `.git/info/exclude`, never `.kcfactory/`:
  the installed copy lives there too, and that line would hide the gate scripts.
