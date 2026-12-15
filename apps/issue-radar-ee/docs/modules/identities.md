# Identities

Which forge account each action is recorded as.

## Upstream

The gateway has one forge account: the one `gh`/`glab` is logged in as in the gateway process. Under it go crew writes (claim, comments, branches, MRs, labels), agents acting in chat on a person's request, every action a person clicks in the Issue Radar dashboard (comment, review, merge, auto-merge, close/reopen, CI; all through `routes._pr_action_preamble`), and triage.

Consequences we hit:
- gateway under a person's account → every agent action is recorded as that person; gateway under a bot → the person's approve and merge are recorded as the bot;
- PR #21541 had to guess whether a human or the crew removed `needs-human` (crew journal check plus a 900 s window);
- a bot with Maintainer could merge its own MR. On the workshop stand this is closed with a separate `kirocrew-merger` account and the bot demoted to Developer. Upstream tracking: [#22527](https://github.com/kirodotdev/KiroCrew/issues/22527), team answer "not on the current plan".

## EE

Roles: `operator` (human, dashboard), `automation` (app background: watcher, sync), one role per crew, `merger`. On the stand GitLab (since T9, 2026-11-08): the people `ee-owner` (Owner of group `ee-probe`; its token is the seed's, never on a gateway), `ee-operator` (Developer) and `ee-reporter` with personal tokens, and one group access token (its own bot account) per machine role: automation, crew Alpha, triager, merger (`testenv/stand-factory/README.md`). Before that (2026-10-22/23): user accounts `ee-automation`, `ee-crew-alpha`, `ee-crew-beta`, `ee-crew-triage`, `ee-merger`, each with its own token in its own `glab` config dir.

Role selection:
- dashboard request (cookie) → `operator`;
- app background → `automation`;
- any `glab` or `git push` from a crew shell → that crew's account. The `glab` shim and a git credential helper (`bin/ee-shim`, see "Shims" below; `bin/ee-role` before T4) pick the role from the working directory: `~/ee-ws/<crew>` (crew worktree) or `kirocrew-workspace/dashboard_crew-<crew>` (the crew's session dir);
- merge → only `merger`, run by the merger loop (`merger.md`).

Code: `backend/identity.py` keeps the role in a `contextvar`; the app's own GitLab and Redmine calls take each role's token from the broker (`backend/ee_creds.py`, config `<app data>/roles.json`, see "v0.1 design"). An old `<app data>/identities.json` is converted into `roles.json` at startup; nothing else reads it. Without either file the fork behaves like upstream: one account.

"Human answered" detection treats every app login as "ours", not just one; upstream would count a crew removing a label under another app account as a human answer.

The dashboard shows who an action will be recorded as before it is taken (`GET /acting-as`, see `ui.md`).

Redmine (`tracker.md`): two accounts, `operator` and `ee-automation`; crews write to Redmine as `ee-automation`.

## Verified (stand, 2026-10-22/23)

- `GET /me` from the dashboard answers `ee-operator`.
- Role from directory checked for all three crews.
- First MR `ee/service!1` opened as `ee-automation`: the crew called `glab` from its session dir, which the shim did not know yet. After the fix: `ee/service!2` by `ee-crew-alpha`, `ee/webapp!1` by `ee-crew-beta`, triage labels by `ee-crew-triage`, approvals by `ee-operator`, merges by `ee-merger`.
- A crew's attempt to enable auto-merge got 401.

## Verified (stand, 2026-11-08, T2 under the broker)

Local test gateway, `roles.json` with `file` credentials only, stand users
`ee-t2-operator`, `ee-t2-automation`, `ee-t2-crew-a`, `ee-t2-crew-b`,
`ee-t2-triager`, `ee-t2-merger`, project `ee-t2/calc`:
- `GET /acting-as` named all six logins, each different.
- `ee-t2/calc!1`, opened with `ee-t2-crew-a`'s token by the seed script and
  approved from the dashboard (recorded as `ee-t2-operator`), was merged by the
  merger loop with `merged_by` = `ee-t2-merger`.
- `ee-t2/calc!2`, opened through `bin/ee-role` from the crew's worktree directory
  (author `ee-t2-crew-a`, `identities.json` with one `--insecure-storage` glab
  directory per role): an approval by `ee-t2-crew-b` through the shim merged
  nothing over two sweeps; after the dashboard approval (`ee-t2-operator`) it was
  merged with `merged_by` = `ee-t2-merger`.
- glab keeps a keyring token in ONE macOS keychain item per host
  (`glab:<host>:token`), whatever `GLAB_CONFIG_DIR` is: six `glab auth login`
  runs into six directories left all six acting as the last account, and a later
  `--insecure-storage` login deleted the item. Per-role glab directories must use
  `--insecure-storage`; the broker refuses every keyring `glab-config` credential
  (see "Credential sources"), and the merger and the needs-human check stop when
  two `identities.json` directories of a host use the keyring.
- No token value appeared in any file of the gateway home or in any process's argv.

## Limits

This is attribution, not isolation. Crews run as the same OS user as the gateway, and all role tokens are on the same disk. A crew that deliberately reads another role's config (`~/.ee-glab/merger/config.yml`) gets that role's rights. The same holds for:
- a keychain item glab wrote (`use_keyring: true`): its access list trusts `/usr/bin/security`, so any process of the gateway user, a crew shell included, can read it silently with `security find-generic-password -s glab:<host>:token -w`. The broker never reads it for a role;
- the `GITLAB_TOKEN` of a running glab child: the same OS user can read a process's environment (`ps eww`), so a crew could lift the merger's token while a merge call runs. The core gives no way to set per-session environment, so the role is chosen by directory, not by the session.
- the shims choose the role by directory and by Kiro Crew's agent-session variables (`KIROCREW_SCRATCH`, `KIRO_SESSION_ID`): an agent that unsets them and works outside a crew or step directory runs under the owner's login. That is a deliberate step, as above.
- agent or person is decided by `KIROCREW_SCRATCH`/`KIRO_SESSION_ID` alone: removing them (`env -u`), or a child started with an emptied environment (`env -i`, some build tools, `sudo -i`), puts an agent's call under the owner's login. T15 checks that the core sets both for crew sessions and their subagents.
- a gateway started from an agent's shell inherits those variables, so the core's own `git` and the app's spawns there count as an agent's. `testenv/gw.sh` starts gateways with `env -i`; a gateway under launchd or systemd has neither.
- agents' `glab`/`gh` calls on a managed host that do not name an unbound repository the shim can read (every `glab api`/`gh api` call, `gh repo clone o/r` outside a clone, a bare MR number outside a clone) run as the chat's role, also when they are about an unrelated repository: a crew's chat as its crew (never the owner's login), another chat the session map names under the person's own sign-in on the machine, which is the owner's login (#435). This is attribution, not isolation: the person's sign-in files are the gateway user's, and a crew that sets out to use them is not stopped here.
- the SSH guard maps a host by name and `ssh -G` (`~/.ssh/config` aliases); an IP address or another DNS name of the forge host is not recognised, so SSH to it runs with the owner's key. `GIT_SSH_COMMAND`/`GIT_SSH` set by the caller are kept as the owner's SSH command; `git -c core.sshCommand=...` or `-c credential.helper=...` overrides the guard (deliberate, as above).
- fail-closed crews: once `roles.json` exists, every `~/ee-ws/<id>` and `dashboard_crew-<id>` directory is a crew. A crew no binding lists is refused, and the core's own `git` in those directories (worktrees, fetches) loses the owner's credential helpers and SSH there as well.
- the app's own code is writable by crews: on a release install it runs from `<data home>/apps/issue-radar-ee/` (`backend/`, `vendor/` with `kirocrew_ee` and PyJWT, `bin/`), and stock v0.12.0 neither write-protects that folder for agents nor seals it in the sandbox (it protects `app-sources/`, not `apps/<name>/`). A crew that edits it changes what the gateway runs at its next start and what every shim call runs, the merger's included. The same held for a pip-installed `kirocrew_ee` in the core's venv. Closing it needs the core to seal `apps/<third-party app>/` except `data/` for agents (an upstream request; T14, draft in `docs/upstream-requests.md`).
- a forge with `via` (`config.md`, "A GitLab behind single sign-on") sends every role's token to a loopback port. The host binding still holds by forge (a token held to one forge is never sent to another forge's proxy), but whatever listens on that port gets the tokens: the person's proxy, or any other program of the machine while the proxy is not running.
- a forge with `git_ssh` (`config.md`, "A GitLab that takes git over SSH only") runs every git of the app and of every crew under the person's own SSH key: the code host sees those fetches and pushes as the person and cannot hold a crew's git to the crew's own rights. The git shim then gives no token to git for that host, sends a crew's or a step's git over SSH only to the projects of its own bindings (`git-credential-ee ssh-guard`), and lets an agent read a connected repository over SSH and never write to it. The code host must let nobody push to the default branch directly; `forge_gate` says so when it does not.
- the merger's token in the vault cannot be read from a crew's sandbox, but the merger step, the gateway that reads the vault and the app data that says which credential each role reads are files a crew can rewrite (above). The backstop is an approval rule the code host enforces (`forge_gate` in `GET /setup/check` and binding verify, `backend/ee_forge_gate.py`); GitLab CE and Free have none, so on the test stand (CE) a crew that rewrites the gateway can get an unapproved merge.

## v0.1 design

Issue #6. Plan: `docs/design/v0.1.md`. Built so far: the broker and role store
(T1); the app's own GitLab and Redmine calls under the broker (T2, see "The app's
own calls"); the crew and step shims (T4, "Shims"); GitHub under the broker (T3,
`backend/ee_gh.py`, and the GitHub App work: `ee_github_install.py`,
`ee_github_pass.py`); the setup routes (T5, `backend/ee_setup_routes.py`).

### Roles

`operator`, `automation`, `crew:<id>`, `triager`, `merger`. The `assistant` role is
dropped. A call from a person's own terminal runs under the gateway owner's own
login: the forge's `fallback` defaults to `none` (decision 13 in the plan). A call
from a Kiro Crew agent that is not a crew's chat (an ordinary chat the gateway's session
map names) runs under the person's own sign-in on the machine, on every repository ("A chat
that is not a crew's acts as the person (#379, #435)" below; a crew's chat is its crew in any
folder); from #379 to #435 it ran as the binding's `operator`, and before #379 as
`automation`. An `automation` call (rule 3) is tied to the
binding `IR_EE_BINDING` names, with or without a repository. Since #379 no call reaches the
untied rule that follows: a chat uses the person's own sign-in. It was: a chat's call that
named no repository on a host with a forge was tied to no binding: it took
the forge's `automation`, else the `automation` account of the one binding on that
host that holds one, when credential verify read it as a project access token of
that binding's project (#298: the page saves project-token accounts on the
binding; a group, personal or unverified token is never taken), else it is refused. The refusal says to make the accounts on the page first when
no binding holds one, and to name the repository (`-R <path>`) when two or more do
(`identity.resolve`, `identity.automation_holders`, `ee_shim.credential_ref`). Only
`automation` has this rule; it never becomes the owner's login. See "Shims", rule 4. This
deviates from decision 13 for agents in ordinary chats (conductor decision on the
T4 reviews, 2026-11-08): the merger and the needs-human check count the owner as
a person, so an agent's `glab mr approve` under the owner's login would pass as a
human approval.

### Credential sources

A credential is a named reference. The config and `roles.json` hold the reference,
never the value.

The main path is a plain-text file the user fills in by hand: one `secrets.yaml`
(mode 0600) next to the config, with several secrets under their names
(`docs/examples/secrets.example.yaml`). A `file` credential with `key` points at
one name in it. The other kinds are optional; nothing depends on AWS. A config
bundle applied from another gateway (`ee-config export --with-secrets`, `config.md`)
puts its values into the gateway's own `~/.issue-radar-ee/secrets/secrets.yaml`
(0600), one key per reference. A person's token the bundle left out arrives as kind
`not-carried`: it gives no token, so that role is refused (`credential_not_carried`)
instead of running under the owner's login.

| `kind` | Fields | Read by | Cached |
|---|---|---|---|
| `file` | `path`, optional `key` | without `key`: the whole file is the secret, one trailing newline stripped; with `key`: the file is a YAML mapping and the secret is the string under `key` (`yaml.safe_load`). Either way refused unless mode is `0600` and owner is the gateway user (`credential_mode`); `path` in `roles.json` is absolute | no |
| `keychain` | `service`, `account` | `security find-generic-password -s <service> -a <account> -w` (macOS only; the app reads such an item but never writes one) | no |
| `env` | `name` | `os.environ[name]` of the reading process | no |
| `crew-vault` | `name` | Kiro Crew's own secrets vault (`SecretVault(config_dir()).get(name)`, dashboard Settings → Secrets), in the gateway process. The agent sandbox hides the vault, so a shim cannot read it: only for roles no crew acts as | no |
| `aws-secretsmanager` | `secret_id`, `region`, optional `profile`, optional `json_key` | `boto3` `secretsmanager.get_secret_value`, the standard AWS credential chain or `profile`; `json_key` picks one key of a JSON secret | 300 s on disk |
| `github-app` | `app_id`, `installation_id`, `private_key` (another reference to the PEM) | JWT (RS256, `iat` = now − 60, `exp` = now + 540) made with PyJWT, then `POST https://api.github.com/app/installations/{id}/access_tokens` | until `expires_at` − 300 s, on disk |
| `glab-config` | `dir`, optional `host` | `token:` of the host in `<dir>/config.yml` (for migration only). A host with `use_keyring: true` is refused, and so is a `keychain` credential naming glab's item `glab:<host>:token` (T2, see below) | no |

The merger's secret is a `crew-vault` credential. Crews run as the gateway's
OS user, so they can read every `file` secret, and every variable of the gateway's
environment reaches their shells. With the merger's token a crew could merge its own
merge request without a person's approval. The merger runs in the gateway (built-in)
or as a step started by the gateway, never inside a crew's sandbox, so it can read
the vault. `GET /setup/check` warns `merger_secret_crew_readable` for any other
kind (for a GitHub App: its private key's kind; with a `crew-vault` key its
installation token is cached in memory only). The crew, triager and automation
tokens stay readable by crews: the shims in a crew's sandbox read them.

The operator's token is a person's, so the same holds for it: with it a crew
could approve its own merge request as that person. `POST /repos/connect` stores
it as a `crew-vault` credential (`IR_EE_<REF>`); the operator acts only inside
the gateway, so no shim needs it. `GET /setup/check` warns
`operator_secret_crew_readable` for an operator credential of any other kind
except `not-carried` (`config.md`, "Where the operator's token lives"). What a
crew can read: every `file` secret and the gateway's environment. What it cannot:
the vault, by Kiro Crew's own rule for the agent sandbox; this repository has no
test that measures it.

**Which approvals count (T22).** The built-in merger counts only people named for
the binding: the merge rule's `approvers`, else the binding's `humans` in the
ee-config file (`humans: [ee-operator]`). Telling people from machine accounts by
name is not enough with two gateways: each knows only its own crews' logins
(`own-logins.json`), so a crew account created later on the other gateway would look
like a person. With nobody named nothing is merged (`merger_no_humans` in
`GET /setup/check` and verify). List the people who approve on the code host there,
the same logins as `humans` in the factory's `factory.yml`.

The vault stops reads, not writes: measured on Linux (stock v0.12.0), the sandbox
leaves the app's code and data, the core venv's `site-packages` and `~/.local/bin`
writable, so a crew that attacks the machine can change what the gateway runs
and reach whatever it holds, the merger's rights included. The backstop is a rule
the code host enforces: a required approval from a person that the merger cannot
bypass (`ee_forge_gate.py`; `GET /setup/check` and binding verify report it per
binding as `forge_gate`, with `forge_gate_missing`, `forge_gate_unavailable` or
`forge_gate_unverified` warnings). GitLab CE and Free have no approval rules, so
there that backstop does not exist (the test stand is CE). On GitHub the same read, as the merger,
also reads the environment `factory` that holds the Kiro key and its branch rule (#713,
`docs/designs/workflow-key.md` of the installer, section 5; `ee_forge_gate.github_key_env`, the gate's
`key_env`), and adds one warning: `key_env_ok` (exactly the default branch), `key_env_open`
("No restriction", "Protected branches only", or more rules; the detail names the setting),
`key_repository_secret` (no such environment: the key is a repository secret), or
`key_env_unverified` (the read failed). All are warnings: nothing stops. For it the merger's App
has Environments: Read-only; an App without it gets the access check's
`app_missing_permissions` warning, and the factory merger's rights line leaves it out, since the
merger's runs do not use it. The request to Kiro
Crew that would close the gap: `docs/upstream-requests.md`. Also measured on Linux:
`/proc/<pid>/environ` of processes outside the sandbox is refused (a child user
namespace). Every command step of the gateway runs with the gateway's data home
(`KIROCREW_HOME`), so its code, the default branch's, can read the vault too. Not measured on macOS: whether `ps eww` from the sandbox shows a
running merger step's `GITLAB_TOKEN`.

Keychain and a gateway without a screen (checked for T2, 2026-11-08). Under a role
with a credential glab never touches the keychain: its config directory holds no
host, and the token comes from `GITLAB_TOKEN`. A role with no credential (rule 5)
runs the owner's glab with the owner's own config, keychain included, as upstream.

glab's own keychain token is never read for a role. glab keeps a keyring token in
ONE item per host, `glab:<host>:token`, whatever `GLAB_CONFIG_DIR` is (seen on the
stand: six per-role logins left all six acting as the last one). That item holds
whoever logged in last on the machine, the owner from their own terminal included
(`~/.config/glab-cli` or `~/Library/Application Support/glab-cli`), and nothing the
app can read proves whose token it is. So the broker refuses a `glab-config`
credential whose host has `use_keyring: true`, and a `keychain` credential whose
service is `glab:<host>:token`, with `credential_unreadable`; `security` is not run
for them. A migrated setup whose glab directories use the keyring (the local probe
home does) has its crews and steps refused until each directory is signed in again
with `glab auth login --insecure-storage`, or the reference points at a `file`
secret. Checking the owner's default glab directories instead was rejected: any
other glab directory on the machine (another gateway's, a test home's) writes the
same item.

The `keychain` kind still runs `security` for other items. Reading an item that
`/usr/bin/security` wrote shows no dialog while the keychain is unlocked (a test
item was read in 0.03 s). Not run, from Apple's documented behaviour: with a
locked keychain and no GUI session (SSH, a daemon, a Mac that was never logged in
to) `security` fails at once with "User interaction is not allowed"; with a
locked keychain in a GUI session it can open an unlock dialog and wait. Either
way the 20 s timeout ends the call with `credential_unreadable` and the call is
refused. That wait is paid on every call: the merger reads each own login every
60 s, so N keychain-backed roles can stall a sweep by N × 20 s. On a gateway
without a screen use `file` credentials, which is what the setup page writes
anyway.

Every external call has a 20 s timeout; the `security` call uses a list argv. `env`
exists for CI and containers; in a crew's shell it reads the crew's own environment,
so it is useful only for values the gateway exports to everyone.

Dependencies. Stock Kiro Crew `v0.12.0` (tag `f315771db6`) has `cryptography>=42,<48`
and `PyYAML>=6,<7` in its `install_requires` (`setup.cfg`), so both are in every
stock core. It lists `PyJWT[crypto]==2.15.0` and `boto3==1.43.108` only in its `dev`
dependency group (`pyproject.toml`) and in optional extras (`teams`, `bedrock`,
voice) in `setup.cfg`, and the one-line installer installs the plain wheel, so a
stock install lacks PyJWT and boto3 (`packaging.md`, "Release artifacts"). The
broker imports each one only in the source kind that needs it and answers
`credential_unreadable` naming the missing package:
- `file`, `keychain`, `env`, `glab-config`: nothing extra;
- `file` with `key`: PyYAML, which our wheel already needs for the config (`config.md`);
- `github-app`: `PyJWT[crypto]`, which the release bundle vendors (`PyJWT==2.15.0`
  in `vendor/`, T14); `aws-secretsmanager`: `boto3`, which the bundle does not
  carry: it is added to the core's venv by hand (`INSTALL.md`).

### Token issue

`ee_creds.token(ref, *, min_valid_secs=300) -> Token(value, kind, expires_at|None, login_hint)`.

- `file`, `keychain`, `env`, `glab-config`: the value as it is, read on every call.
- `aws-secretsmanager`: the cache entry if younger than 300 s, else a new read.
- `github-app`: the cached installation token if `expires_at − now ≥ min_valid_secs`,
  else a new one. No timer and no background refresh: the check runs at the moment
  of use, so after a machine sleeps past the token's hour the next call mints a new
  one instead of handing out the old one.
- What a GitHub App may do (#45). The App's own token cannot read it back: GitHub
  answers it on `GET /repos/{owner}/{repo}` with `permissions` all false. The mint
  answer says it, so the cache entry keeps it next to the token:
  `{"value", "expires_at", "permissions": {"issues": "write", …}|null,
  "repository_selection": "all"|"selected"|null, "spec"}`, and `Token` carries
  `permissions` and `repository_selection` (`None` for every other kind and when
  GitHub's answer had none or an empty object). This is the one place the app reads them: call
  `ee_creds.token(ref)`. An entry without the `permissions` key (written by an
  older version) is minted again. `min_valid_secs=ee_creds.REISSUE_SECS` mints a
  new token whatever the cache holds; binding verify and the forge-side gate use
  it, so they judge GitHub's answer of that moment and not a file. Other readers
  (the repository-connection checks) get the cached answer, at most an hour old. `repository_selection: all`
  means every repository of the account the App is installed on, `selected` a
  chosen list; the answer does not name the repositories, so whether one
  repository is included is still the 404 of `GET /repos/{owner}/{repo}`
  (`app_repo_missing`).
- Cache: `~/.issue-radar-ee/cache/<ref>.json` (0600, directory 0700), written
  through a temp file and `os.replace`. Minting holds `fcntl.flock` on
  `<ref>.lock`, so concurrent shims and the gateway mint once.
- Steps ask for `min_valid_secs = timeout_secs + 300` (at most 2100 s, below the
  App token's 3600 s).

### Role store: `<app data>/roles.json`

Written only by the setup API and reconcile. Replaces `identities.json`.

```json
{
  "version": 1,
  "secret_dirs": ["/Users/me/ee-config"],
  "credentials": {
    "stand-operator":   {"kind": "file", "path": "/Users/me/.issue-radar-ee/secrets/stand-operator"},
    "stand-automation": {"kind": "file", "path": "/Users/me/.issue-radar-ee/secrets/stand-automation"},
    "gh-crew-key":      {"kind": "file", "path": "/Users/me/.issue-radar-ee/secrets/gh-crew.pem"},
    "gh-crew":          {"kind": "github-app", "app_id": 123, "installation_id": 456, "private_key": "gh-crew-key"}
  },
  "forges": {
    "stand": {"kind": "gitlab", "host": "gitlab.stand.example",
              "roles": {"operator": "stand-operator", "automation": "stand-automation"},
              "fallback": "none"}
  },
  "bindings": {
    "stand-calc": {"forge": "stand", "project": "ee-probe/calc",
                   "roles": {"triager": "stand-triager", "merger": "stand-merger"},
                   "crews": {"c_16218cc3": "stand-crew-alpha"},
                   "authors": {"c_16218cc3": {"name": "EE Crew Alpha", "email": "ee-crew-alpha@example.invalid"}}}
  }
}
```

Resolution of `(host, role, binding_id)`:
1. `crew:<id>` → the binding whose `crews` holds `<id>`; nothing else. A crew never
   falls back to another role.
2. Other roles → `bindings[binding_id].roles[role]` if both are known, else
   `forges[<forge with host>].roles[role]`.
3. A step role (`merger`, `triager`) not found → nothing: it never falls back to
   `automation` or `operator` (#568: a repository's merger and triager act only under an
   account of their own; a row with none does nothing and its page offers "Create"). One read
   is the exception: `ee_steps.read_default_branch_file` reads a prompt file of the default
   branch with automation's token when the step role has none, since a read does not act.
4. A crew or a step role still without a credential → refused with
   `credential_not_found`. The caller fails the call; it never runs it under the
   owner's login (usually a Maintainer).
5. Any other role still without one (`operator`, `automation`, a call from neither a
   crew nor a step) → no token: the call runs under the owner's own login.

Only a truly empty store (no `roles.json`, or one with no credentials, no forges and
no bindings: EE not set up) gives every role no token, as upstream: one login for
everything. Otherwise a crew or step without a credential on the host is refused:
credentials but no forge yet, or a host with no forge (for example GitHub when only
GitLab is configured).

A `roles.json` that exists but cannot be used fails closed: every role, `operator`
and `automation` included, is refused with `credential_not_found` (T2; T1 let
those two run under the owner, but `automation` also carries the crews' app-tool
writes, so a typo would have moved them onto the owner's Maintainer login). The
error is logged once per distinct problem. Unusable means not readable, not JSON, a `version` other than 1, an unknown
top-level key (a misspelt `froges`), a section or a binding's `roles`/`crews`/
`authors` of the wrong type, or a binding naming a forge that is not in `forges`.
The reason is logged as an error and returned by `ee_creds.roles_problem()`, which
`GET /setup/check` reports (T5); it also reports credentials with no forge.

A `glab-config` credential must name its `host` (`save_roles` refuses one without),
and is used only on that host: `identity.resolve` refuses it elsewhere, and
`ee_creds.token(ref, for_host=host)` does the same for a caller that does not go
through `credential_for`.

**Every stored token stays on one host.** `ee_creds.token(ref, for_host=host)`
(every forge and Redmine call passes `for_host`) lets a token go to the one host it
is held to and answers `credential_not_for_forge` for any other. Why: a forge's
host can be changed through the setup routes and, since `POST /forges/allow-host`,
a new host can be allowed there too; without this, someone holding only the
owner's dashboard session could have secrets sent to a host of their choice.

The record is `credential-hosts.json` next to `roles.json` (0600, written under a
lock file): `hosts` is `{sha256 of the token: host}`, with no token and no
reference name; `typed_only` lists the hosts that were allowed from the setup page.
It is keyed by the token's value, so renaming the reference, pointing a second
reference at the same secret or unassigning it first changes nothing.

How a token gets its host:

1. **It is typed for a forge.** `POST /credentials/{ref}/secret` takes `forge` (a
   forge id) beside `value` and holds the token to that forge's host, whatever it
   was held to before. Without `forge` it is held to the one host that already
   uses the reference, else to none. Typing is the only way a hold moves: whoever
   can type the value already has it.
2. **Otherwise its first use decides**, on gitlab.com, github.com and a host that
   was allowed in a terminal. That is what happens to an install from before this
   record, to a secret kept outside the app (kinds `crew-vault`, `keychain`, `env`,
   `aws-secretsmanager`), and to a config applied with `ee-config`.
3. **A host that was allowed from the setup page never gets a first use.** A value
   with no hold is refused there. So a reference that someone points at a secret
   which is no token of that host (any entry of Kiro Crew's vault, a keychain
   item, an environment variable, an AWS secret, a stored and unused token) sends
   nothing to it. Only tokens typed for that host go there.
4. A GitHub App's token goes to github.com only. A GitHub App's private key and a
   Redmine key are never a forge account: naming one in a forge or a binding is
   refused on every host.

What this means in practice:

- The setup routes answer early with the same code: `PUT /forges/{id}` refuses a
  host change on a forge whose roles, fallback or bindings name credentials, and a
  forge that names a credential used on another host or one whose token may not go
  to that host; `PUT /bindings/{id}` likewise. These only check: a hold is made by
  typing or by a real use, never by a refused change or a dry run. `ee-config
  apply` refuses a moved forge the same way (`config.md`).
- **A token entered for the wrong address.** The wrong host rejects it
  (`credential_rejected`), and on an address allowed in a terminal the token is
  then held there. The refusal on the right address names the address it is held
  to and says to enter it again for this address; entering it again with `forge`
  moves the hold. A rejection does not release a hold, on purpose: a host the
  caller controls could reject a token to free it.
- **The merger on a self-hosted GitLab that was allowed from the page.** Enter the
  merger's token on the setup page for that address: the page stores it in Kiro
  Crew's vault (`vault`) and it is held to the address because it was typed for
  it. A merger token that was put into Settings -> Secrets by hand and only named
  by a `crew-vault` reference is refused there; for that, or for any other secret
  kept outside the app, allow the address in a terminal instead
  (`kirocrew config set dashboard.gitlab_hosts ...`, then restart), which keeps
  the behaviour of rule 2 for that address.
- **`ee-config` and a host that was allowed from the page.** A config's secrets
  are not typed on the page, so they have no hold and are refused there. Allow
  the address in a terminal before applying a config for it.
- **To use another address:** add a new forge for it and add its accounts with
  their own tokens. Tokens of one GitLab do not work on another.
- **A GitLab that was renamed** (same server, new name) is set up as a new
  address: `PUT /forges` and `ee-config apply` refuse to change the host of a
  forge that has accounts, whatever the record says. Steps that work: add a forge
  with a new id for the new name; add its accounts under new reference names,
  entering each token again for the new forge (that moves its hold); connect the
  repositories again under the new forge; remove the old bindings, then the old
  forge and references. In an `ee-config` file: a new forge id and new credential
  names.
- The record is per gateway (next to that gateway's `roles.json`), is not exported
  and does not travel in a bundle; a second gateway fills its own. Entries of
  replaced tokens stay in it; they are hashes and are never pruned.
- To lift the "typed only" mark from a host, or to release every hold: edit or
  delete `credential-hosts.json` by hand. There is no route for either, on
  purpose.
- A damaged record refuses every token (`credential_unreadable`) until it is
  deleted. A crew's shim reads the record and may be unable to write it (a failed
  write is ignored); the gateway's own next use records the host.
- Limit: on an address allowed in a terminal the first use decides, so a token
  that was stored without `forge` and never used is not held yet.

#### What is known about an account: `accounts.json`

Next to `roles.json` (0600, written by the gateway only, `ee_account_record.py`).
It never holds a token or a key. Per credential reference:

- `created_by` (`app` or `person`), `created_at`, and `token_id`: the code host's
  own ID of an access token the app created. A secret entered through `POST
  /credentials/{ref}/secret` is recorded as made by the person.
- `check`: the last `POST /credentials/{ref}/verify`, successful or not: `at`,
  `ok`, `code` (the error code of a failed check), `host`, and what was read:
  `login`, `name`, `kind`, `scope`, `scoped_to`, `expires_at`, `scopes` (GitLab:
  from `GET /personal_access_tokens/self`; GitHub: the `X-OAuth-Scopes` header of
  a classic token) and `access` (the role of a group or project access token's
  bot where it belongs; for a GitHub App `scoped_to` is the account that owns it). A failed check keeps what the last good one read, so the
  account that stopped working can still be named. A verify against a forge the
  token does not belong to (`credential_not_for_forge`) records nothing.

An entry is dropped with its credential. Whenever its secret or source changes
(also by a `PUT /credentials/{ref}` that changes nothing), who made it and its last
check are dropped; the note of what the account is used as stays. A check that was still
running when that happened is not kept. It is not inside the credential record
because that record is hashed for the token caches and `PUT /credentials` keeps
known fields only. The file is per gateway: it is not exported and does not travel
in a bundle.

- What the code host says is kept as short text only (at most 256 characters, a
  list of at most 64). A text that contains the token itself is dropped from the record,
  from the kept token scope and from verify's answer (`login`, `name`, `expires_at`).
  A crew's name is kept under the same length limit.
- A file that cannot be read is moved to `accounts.json.damaged` on the next
  write and a new one is started; until then it reads as "nothing known".
- Limit: an entry is tied to the reference, not to the secret. A secret changed
  outside the app (a file replaced by hand, another value in the environment or
  the vault) keeps its entry until the account is checked again.
- Verified live on a self-managed GitLab 19.5 Community Edition (2026-11-11):
  `GET /personal_access_tokens/self` with a group or project access token
  answers its `scopes` and `expires_at`, and the bot's membership answers the
  access level the token was created with.

No environment variable moves `roles.json`; a shim passes the path from
`shims.json` explicitly. (`IR_EE_IDENTITIES` still points the legacy
`identities.json` reader at another file; only gateway processes read it. The shim
removes it from its own environment before it imports `identity`.)

Conditions for the tasks that write `roles.json` from a config or over HTTP
(T5 setup API and `/credentials` routes, T6 reconcile), from the T1 security review:
1. `secret_dirs` gets only the directory of the config file reconcile actually
   read, never a value from an HTTP body. Outside home only the data home is
   fenced (`/tmp`, `/etc` pass `secret_dir_problem`), so this rule is what keeps
   them out.
2. The `/credentials` routes accept only `operator` by cookie with CSRF
   protection and never appear in `agentRoutes`.
3. `PUT /credentials` refuses `glab-config` (migration only).
4. Every forge call takes its reference through `identity.credential_for`, or
   passes `for_host=` to `ee_creds.token`.
5. Before the shim imports `identity`, remove the `IR_EE_IDENTITIES` override
   (done in `bin/ee-shim`, T4).
6. `GET /setup/check` shows `ee_creds.roles_problem()`.

The real boundary for the other source kinds is who writes `roles.json`: `env`
reads any variable of the reading process, `keychain` any item `security` returns,
`aws-secretsmanager` any secret the AWS credentials can read, `glab-config` any
directory. Today only the owner and reconcile write it. The `/credentials` routes
(T5) must therefore be `operator`-only (cookie, CSRF-protected, never in
`agentRoutes`), and `PUT /credentials` refuses `glab-config`, which exists for the
migration only.

A `file` credential may point only at a file directly in
`~/.issue-radar-ee/secrets/` or in a directory listed in `roles.json`
`secret_dirs`. Reconcile adds the directory of the config file it actually read,
never a directory taken from a request body. A `secret_dirs` entry is refused,
after `realpath`, when it is the home directory or above it, when any component
below home starts with a dot (`~/.ssh`, `~/.aws`, `~/.config/gh`, `~/.kiro`), or when
it is inside `~/Library`, `~/.issue-radar-ee` or the Kiro Crew data home. `save_roles` refuses
such an entry, and on read it is dropped with a warning. Paths are compared after `realpath`, so a symlink counts
where it points, and dotfiles are refused. This is checked when the reference is
written and again when it is read. The file is opened with `O_NONBLOCK` and
`O_NOFOLLOW`, must be a regular file by `fstat` of the open descriptor, and may be at
most 64 KiB.

Migration: at startup, if `roles.json` is missing and `identities.json` exists, the
app writes `roles.json` with one `glab-config` credential per distinct directory
(per directory and host when one directory serves several hosts) and one forge per
host, and logs that it did. Every role is kept; crew roles go into a binding
`<forge>-migrated` with an empty `project`, because the old file does not say
which repository a crew works. `identities.json` is left in place.

Redmine `keys` in `trackers.json` may name a credential reference, which is read
through the broker; a value that is not a known reference is read as a key file
path, as before.

### Role context in the app

`identity.py` keeps one `contextvar` holding `(role, binding_id)`.
`acting_as(role, binding=None)` sets both. The route adapter
(`app/issue-radar-ee/backend/routes.py`, `_adapt`) sets only the role: `operator`
for a cookie request and `automation` for an internal caller, never a binding.
Loops that work one repository at a time (watcher, merger, steps) and the acting-as
preview resolve the binding with `identity.binding_for` and set it per repository. `asyncio.to_thread` copies the context;
any `run_in_executor` call in our code must wrap with `contextvars.copy_context().run`.

### The app's own calls

- **GitLab** (built, T2): `gitlab_client._glab_env(host)` calls
  `ee_glab_env.apply_role`, which takes the reference from
  `identity.credential_for(host)` and the token from
  `ee_creds.token(ref, for_host=host, roles_file=roles_path())`, then sets
  `GITLAB_TOKEN` and `GITLAB_HOST` in the child's environment (never in argv) and
  `GLAB_CONFIG_DIR=~/.issue-radar-ee/glab`, so the owner's own glab config is never
  read under a role. Every glab the app, the shim or a step starts gets `GLAB_SEND_TELEMETRY=false` (#26):
  glab then sends no `usage_data/track_event` call with the token after each request. Known limit: the owner's per-host glab settings
  (`api_protocol: http`, `api_host`, `ca_cert`, `skip_tls_verify`) are not seen under
  a role either, so a self-managed host on plain http or a private CA works only
  with `https` and `SSL_CERT_FILE` (which is passed through). That `config.yml` is mode 0600 (glab refuses any other) and is
  rewritten when it gains a `hosts:` section or a token or loses
  `check_update: false`; keys glab adds itself (`last_seen_version`) are kept, or
  glab prints its release notes on every call. Upstream withholds `GITLAB_TOKEN`
  from non-gitlab.com hosts because the ambient variable has no host binding; ours
  is set per call for the pinned host, so that reason does not apply.
  A role with no credential (`None`) gets upstream's environment, the owner's
  login. A refused role (`CredentialError`: a crew or step role without a
  credential, a broken `roles.json`, an unreadable secret) makes `_glab_run` raise
  `ProviderPermissionError` before anything is spawned, with an SEL `denied` event;
  it is never retried under the owner's login.
- **Ours vs a person** (T2): `identity.automated_roles(host, binding)` lists
  automation, merger, triager and every crew on the host that resolve to a
  credential of their own; the merger and the `needs-human` check read those
  logins. Roles that run under the owner's login are left out; GitLab and GitHub
  forges both count. The merger merges nothing in a round where one of those
  logins cannot be read, because an approval by that account would look like a
  person's. The needs-human check likewise treats nothing as a hand-back while one
  of those logins is unknown. A crew's own `glab` and `git` go through the shims
  (T4), which read the same `roles.json`, so a crew acts only under an account in
  that list or is refused. "Ours" is per host: `identity.own_accounts` covers the forge
  and every binding on the host, so binding B's merger and triager count while
  binding A is swept. Loops and the acting-as preview resolve roles for the repository's
  binding (`identity.binding_for(host, "owner/repo")`), so a binding's own merger
  and triager are used. The dashboard routes still set only the role, not the
  binding; forge-level `operator` and `automation` are enough for them today.
  The built-in merger step (T8) reads the same list on GitHub too, through
  `gh api user` (or `<slug>[bot]` for a GitHub App) under each role, and counts
  only approvals of the merge request's current head commit (`merger.md`,
  "Built-in merger").
- **GitHub**: `backend/ee_gh.py`:

  ```python
  def run_gh(argv, *, timeout, input_text=None, audit_caller, pin_host="") -> CompletedProcess
  ```

  Same checks and order as upstream `github_runner.run_gh`: absolute `argv[0]`,
  SEL `invoked` event before the spawn (fail closed), outcome events, bytes decoded
  as strict UTF-8. The env is `github_runner.gh_env(pin_host)` (public) with
  `GH_TOKEN` set from the broker, `GITHUB_TOKEN` removed and
  `GH_CONFIG_DIR=~/.issue-radar-ee/gh`. With no credential for the role, the env is
  exactly `gh_env(pin_host)`, as upstream. `github_transport.run` calls
  `ee_gh.run_gh` instead of `github_runner.run_gh`; nothing else changes and no file
  of the core changes. SEL events go through `kiro_crew.sel.sel().log_api_access`,
  as `gitlab_client._audit` already does.
- **Redmine** (built, T2): a `keys` value in `trackers.json` that looks like a
  reference (`^[a-z0-9][a-z0-9-]{0,62}$`, so no `/` and no `.`) is read through the
  broker with `for_host` = the Redmine host and an explicit `roles_file`; one the
  broker cannot read refuses the call, it is not sent without a key. Any other
  value is a key file path, read as before.

### Shims

Built in T4 (`backend/ee_shim.py`, `bin/ee-shim`). One script `bin/ee-shim`,
installed into `~/.issue-radar-ee/bin` as `ee-shim` plus nine links to it
(`ee_shim.LINKS`): `glab`, `gh`, `git`, `git-credential-ee`, `ee-crew` (T20: a
crew's ledger calls on a core without app agent routes; the crew is picked from the
working directory by the same rule as below; `core-boundary.md`, "Without the core
patch"), `ee-tracker` (a Redmine-tracked crew's issue calls, T15), `ee-design` (the
design chat asks the gateway for a write, #49), `ee-owner` (an agent asks the owner
to do something as herself, #139) and `ee-gateway` (a factory chat reads the
gateway through its door, #285). The app installs it at every start (only what
changed is rewritten); `POST /shims/install` (T5) calls the same
`ee_shim.install()`. Its first line is the gateway's own interpreter
(`sys.executable` at install) and its `SRC` line the directory holding
`kirocrew_ee` (the app bundle's `vendor/`, or `src/` of an install from a
checkout), so it uses the same broker. The interpreter runs with `-I`, so a
crew's `PYTHONPATH` cannot affect it. A tool with no real program found still gets
its link. A call through that link looks the tool up again (#498,
`ee_shim.look_again`), for an agent as for a person: the same candidates as at the start
(`real_program`), on the well-known folders and the gateway's `PATH` that start recorded
in `shims.json` (`path`), never on the caller's own `PATH`. It takes only a program that
passes the core's strict rule (`validate_provider_executable(require_protected=True)`:
root-owned, unwritable by the gateway user through every parent): the lookup runs while
crews work, and a crew can write wherever the gateway user can, so a program in such a
folder (a user-owned Homebrew, `~/.local/bin`) is taken only at the next start, which a
person makes. What it finds is written to `shims.json`, so the lookup happens once, and
a tool the file already records is never looked up by a call (#383). When it finds
nothing either, an agent's call refuses with "gh is not installed in /usr/local/bin,
/usr/bin or on the gateway's PATH; install it there and ask again" (the folders the
lookup tried, and each file it found that did not pass the check, with why, and then
that such a file is taken at the next start; exit 1),
so it never falls through to an unshimmed program further down `PATH` under the
owner's login (T19, from the T10b security review). A caller that is not an agent (a
person's terminal, the gateway's own `git`) then gets the program from its own `PATH`
at call time, skipping the shim folder, and only a program that passes the same
provenance check as at install; that one is not recorded. A recorded program that is
gone or no longer passes the call's check is refused with its path and what is wrong
with it.
When the shims cannot be installed at start (or `POST /shims/install` fails), the
gateway works no bound repository (setup check `shims_start_failed`: no crew wake,
no triage, no step, `ee_gateway`) until an install succeeds; repositories without a
binding are worked as before.

Rule for background work: a task, thread or executor job inherits its caller's role.
A dashboard GET on a gateway whose operator token was not carried runs as
`automation` (T19), so work spawned from a GET must only read. Today two such spawns
exist, both reads (the deps refresh, the open-list probe); the test
`test_every_background_spawn_is_a_reviewed_one` lists every spawn site and fails on a
new one until someone has checked it.

Only the default Kiro Crew home keeps `~/.issue-radar-ee`; every other
`KIROCREW_HOME`, also a test gateway in a session's scratch below `~/.kiro/crew`,
gets `~/.issue-radar-ee/gw/<hex>`.

The launcher, the links and `shims.json` all live in the gateway's own EE home
(`<EE home>/bin`), and `shims.json` carries an owner marker: the realpath of the
gateway's app data folder (where its `roles.json` is). `install()` refuses to write
into a folder whose marker names another gateway (`shims_other_gateway`; it can
only happen when an operator's `IR_EE_HOME` points two gateways at one EE home),
and that gateway does not put the folder on its `PATH`. A `shims.json` without a
marker (written before T19) is taken over. The release bundle must carry `bin/ee-shim` in the app
directory (T14); without it the app logs "shims not installed" and crews run the
real programs. It always imports `ee_shim`, `identity`, `ee_creds`, `ee_git_ssh`
and `ee_permissions`; the rest (`ee_via`, `ee_shim_upload`, `ee_glab_env`,
`ee_glab_probe`, `ee_design_cmd`, `ee_crew_inbox`, `ee_owner_cmd`, `ee_door`,
`ee_tracker`) load only for the call that needs them. The app packages are stubbed so their `__init__` (the HTTP routes) does
not run, about 0.2 s per call. It removes `IR_EE_IDENTITIES` from its environment
before the import. `bin/ee-role` is gone.

The shim reads `roles.json` only from the path in `shims.json`
(`ee_creds.load_roles(path)`, `ee_creds.token(ref, roles_file=path, for_host=host)`);
no environment variable moves it.

`~/.issue-radar-ee/bin/shims.json`:

```json
{"version": 1,
 "real": {"glab": "/opt/homebrew/bin/glab", "gh": "/opt/homebrew/bin/gh", "git": "/usr/bin/git"},
 "roles_file": "/Users/me/.kiro/crew/apps/issue-radar-ee/data/roles.json",
 "crew_ws": "/Users/me/ee-ws",
 "steps_root": "/Users/me/.issue-radar-ee/steps",
 "ee_home": "/Users/me/.issue-radar-ee",
 "session_map": "/Users/me/.kiro/crew/session_map.json",
 "owner": "/Users/me/.kiro/crew/apps/issue-radar-ee/data"}
```

`ee_home` is for information only: the shim takes its EE home from its own
folder's parent. `session_map` is the core's session map of this gateway (#379),
which tells a crew's chat from any other ("A chat that is not a crew's acts as the
person (#379)"). `owner`
is the owner marker described above.

`real` is resolved at install with `github_runner.provider_executable_candidates`
and `validate_provider_executable`, skipping the shim directory (`git` also tries
`/opt/homebrew/bin`, `/usr/local/bin`, `/usr/bin` first, which the core lists for
`gh`/`glab` only). The stored path is the one found (`/opt/homebrew/bin/git`), not
the Cellar path it points to: `brew upgrade` deletes the old keg. At every call the
shim resolves it again and checks the target (a regular executable file of root or
the gateway user, writable by nobody else), then execs the resolved file, because
some `glab` builds exit 1 without output when started through a link. It passes the
stored path as `argv[0]` (#25): a multicall launcher behind a link named `glab`
picks its tool from that name, and the file run is still the checked target. The app's
own gh pin (`KIROCREW_ISSUE_RADAR_GH`) is the resolved path, as the app's own
resolution was before EE; its glab pin (`KIROCREW_ISSUE_RADAR_GLAB`) is the stored
path, which the app validates, runs as the resolved file and names in `argv[0]`
the same way (`gitlab_client._glab_run`). This replaces
`IR_EE_REAL_GLAB=/usr/bin/glab`. `crew_ws` defaults to `~/ee-ws`
(`install(crew_ws=...)` for reconcile's `workspace_root`).

**A recorded program is kept (#383).** A later start keeps each `real` path an
earlier start recorded while that file is still there and passes
`validate_provider_executable` (`ee_shim.pick_real`); only then is it looked up
again, and the gateway logs one line naming the old and the new path. The `PATH`
of the start can change (an upgrade run from a person's shell wrote theirs into
the start file, whose first `glab` was a wrapper that unsets `GITLAB_TOKEN`); the
program the crews run does not. `install.sh` keeps the start file's `PATH` as well
(`sb_start_path`; `--new-path` takes the shell's). Each time the shims are installed (`ee_shim.startup`:
at app start, on `POST /shims/install`, and on an `ee-config apply` that changes the shims)
the app also runs the pinned glab once per GitLab host under a role with a credential
(`ee_glab_probe.check_at_start`, on its own thread). A mismatch is read a second time
before it is reported, so one failed read does not mark the glab: when `glab api user` does not
name the account GitLab names for that token directly, `GET /setup/check` carries
the problem `glab_token_dropped`, with the glab's path and no token. That glab is then
marked in `shims.json` (`recheck`, `ee_shim.recheck_real`), so the next start looks it
up again on the gateway's `PATH` instead of keeping it: the remedy is a `PATH` with the
real glab first (`install.sh ... upgrade --new-path` from such a shell) and a restart.
An upgrade's verify, and its wait for the agent engine (`setup_settled`), do not judge
`glab_token_dropped` (`fy_new_problems`): the check
runs on its own thread and names this machine's `PATH`, not the release, so rolling the
upgrade back would undo the repair. The upgrade prints a line when it is there.

**The EE home is per gateway (T19).** `~/.issue-radar-ee` in this module is the
EE home of a gateway on the default Kiro Crew home (`~/.kiro/crew`). A gateway with
another `KIROCREW_HOME` gets `~/.issue-radar-ee/gw/<12 hex of its app data path>`
(`ee_creds.home_for`); the app sets it as `IR_EE_HOME` at start (`pin_home`, first
thing in `on_startup`), unless the operator set an absolute `IR_EE_HOME`. Shims,
`shims.json` (its `roles_file`), typed secrets, the token cache, the token-free
glab/gh dirs and step checkouts all live there, so two gateways of one OS user (two
`KIROCREW_HOME`s on one machine) never act with each other's roles. The shim takes
the home from its own folder (`<home>/bin`), not from `IR_EE_HOME` in its caller's
environment. The app exports `IR_EE_HOME` (and `IR_EE_HOME_FOR`, the app data path it
was pinned for) to its crews and steps; a gateway started from a shell of another
gateway sees the other's `IR_EE_HOME_FOR` and makes its own. A gateway that existed
before T19 with another `KIROCREW_HOME` gets a new, empty EE home: shims and step
checkouts are made again at start. Secrets it typed on the setup page before T19 went
into the shared `~/.issue-radar-ee/secrets`, which only the default gateway reads now
(security review Low 2): enter them again on its setup page, or copy each file into
`<its EE home>/secrets/` (0600) and save the credential there again; the setup check
names each unreadable one. A moved `KIROCREW_HOME` gets a new EE home the same way.

Role of a shim call, first match wins:
1. cwd under `crew_ws/<crew id>/`, or directly below a `kirocrew-workspace`
   directory as `dashboard_crew-<crew id>` (the crew's session dir) → `crew:<id>`.
   Under `crew_ws` only a crew's directory counts: a name some binding maps as a
   crew, or one with the shape of an id the app mints (`c_` and 8 hex digits; an
   unmapped one is refused). Any other name there goes on to the next rules, so a
   shared `workspace_root` such as `~/prj` keeps the owner's own git, glab and gh
   working (T6 security recheck, condition A). A `roles.json` that exists but cannot
   be used counts every name as a crew, so it is refused.
   A crew's chat is also its crew **in any folder** (#379): the shim looks the chat's
   id up in the core's session map (`ee_shim.chat_crew`; "A chat that is not a crew's
   acts as the person (#379, #435)" below), so a crew that clones into `$KIROCREW_SCRATCH`
   is still the crew, never the person and never automation.
2. cwd under `steps_root/<binding>/<step>/` → that step's role (`merger` or
   `triager`; the step name is the role in v0.1) and binding, only when both levels
   are real directories (no symlink) and `<step>/.ee-step` is a 0600 regular file
   of the gateway user holding `{"binding": "<binding>", "step": "<step>"}`. T7
   writes it with `ee_shim.write_step_marker(binding, step)` when it creates the
   checkout. Any other directory there, or another step name, is refused.
3. `IR_EE_ROLE=automation` and `IR_EE_BINDING` set → those (used by the app's own
   spawns). Only `automation`: `operator` comes only from a dashboard cookie, and
   crews and steps only from a directory.
4. A Kiro Crew agent session: `KIROCREW_SCRATCH` or `KIRO_SESSION_ID` is set. Kiro
   Crew sets both on every agent runtime (`acp/launch.py`, kiro-cli) and they reach
   the shell and every tool it starts; neither is set in a person's own terminal
   or on the gateway's own tool spawns (`sandboxed_spawn_argv` sets
   `KIROCREW_SPAWNED`/`KIROCREW_SANDBOX_TOOL`, which the shim does not read).
   Since #379 such a call is a chat that is not a crew's (rule 1 took the crews'),
   and on a forge host it acts as the person, under the person's own sign-in on the
   machine, as from their own terminal ("A chat that is not a crew's acts as the person (#379, #435)" below). What follows about
   `automation` holds for a chat id the session map does not name and for rule 3, which
   keeps the binding `IR_EE_BINDING` names; how the repository is identified holds for
   the person as well.
   On a host with no forge in `roles.json`, and with EE not set up, such a call
   runs under the owner's login. On a forge host it ran as `automation` (the
   binding's when the repository is bound, else the forge's; refused without a
   credential), and under the owner's login **only** when the shim positively
   identified the repository and it is not bound (conductor decision on the T4
   re-check 2). Positively identified means `-R`/`--repo`, a URL argument, or the
   cwd's remotes (all of them, fetch and push URLs) for glab/gh, and the URL git
   itself asks credentials for; anything else (no repository, an `api` call with
   a project id, an encoded path or `graphql`, a group-level glab call with
   `-g`/`--group`, a `repo` subcommand with an argument the shim cannot read, an
   unparsed spelling, a repository on another host than the call's) counts as
   unknown, which is `automation`. A positional argument that reads as
   `group/project` and is a binding's project (`gh repo edit o/r`, `glab repo
   delete g/p`) makes the call bound wherever it is run; one that is not (a
   branch `feature/x`, a file path) changes nothing. Organisation-level gh calls
   (`--org`/`--owner`, `-o` in `gh secret`/`gh variable`, `gh repo list`) are not
   identified either. Before deciding, the shim removes from an agent's
   environment every variable through which gh or glab would pick a repository,
   remote, host or CI login on their own (`ee_shim.AGENT_STRIP_VARS`: `GH_REPO`,
   `REMOTE_ALIAS`, `GLAB_REMOTE_ALIAS`, `GL_HOST`, `GITLAB_URI`,
   `GITLAB_API_HOST`, `GLAB_ENABLE_CI_AUTOLOGIN`, `CI_SERVER_FQDN`,
   `CI_SERVER_PROTOCOL`, `CI_JOB_TOKEN`; from `gh help environment` of gh 2.93 and
   the strings of glab 1.125), so the program works on what the shim judged.
   `GITLAB_HOST` stays: the shim reads it.
   One normalizer (`ee_shim.parse_repo`, `norm_host`, `norm_path`) reads every
   spelling: host in lower case without port; path URL-decoded, `//` collapsed,
   no leading or trailing `/`, no `.git`, case-folded; scp syntax with or without
   a user. A path matches a binding when it is the project or below it
   (`g/p/-/merge_requests/1`, `o/r/pull/1`). With a broken `roles.json` an agent
   is refused, except a person's chat, which is the person's own terminal (#435).
   For `git` the decision is made per request, from the URL git actually uses
   (push URL, the branch's remote, submodules): the git shim makes our helper
   the only one (`credential.helper=` then ours), sets `useHttpPath=true` on the
   forge hosts, and `core.sshCommand` to our guard. The helper answers a bound or
   unknown repository on a forge host with automation (or refuses); for anything
   else it runs `git credential fill|approve|reject` with the caller's original
   configuration and the shims off `PATH`, so the owner's own helpers answer as
   before. The SSH guard refuses SSH to a forge host (after `ssh -G`, so
   `~/.ssh/config` aliases count) unless the repository in the remote command is
   identified and not bound; an agent uses HTTPS for bound repositories, and SSH
   is not rewritten for it. Other SSH runs the owner's own SSH command
   (`GIT_SSH_COMMAND`, `core.sshCommand` or `ssh`). Crews and steps keep the strict
   variant (`protocol.ssh.allow=never`, HTTPS rewrites). The one exception is a
   forge with `git_ssh` (`config.md`, "A GitLab that takes git over SSH only"): its
   remotes are rewritten to its SSH address for an agent, a crew and a step, the
   guard lets an agent read a bound repository there (never write to it) and lets a
   crew or a step reach the projects of its own bindings, and ssh is started for the
   stored user, host and port only.
5. Otherwise the forge's `fallback`. The default `none` runs the real program
   unchanged, under the owner's own login; a credential reference there would put
   such calls under that account instead.

No environment variable picks a step, the merger or the operator. A crew is picked by its
folder, and since #379 also by the chat's id (`KIRO_SESSION_ID`) when the core's session map
names it as that crew's chat ("A chat that is not a crew's acts as the person (#379, #435)"). For `git`
the directory is the cwd moved by leading `-C <dir>` options, so `git -C
~/ee-ws/<crew>/repo push` from elsewhere is still the crew. git runs its credential
helper in its own working directory (the repository top level after `-C`), so the
helper picks the same role from its own cwd; nothing is passed to it.

Checked on the test gateway (2026-11-08): the crew's shell has `KIROCREW_SCRATCH`,
`KIRO_SESSION_ID` and `KIROCREW_SPAWNED`, and no `KIROCREW_SESSION_KEY`; an
ordinary chat has the same three. No variable names the crew, so a crew outside
its worktree was `automation`, not itself; since #379 the shim looks `KIRO_SESSION_ID` up in
the core's session map, and a crew's chat is that crew in any folder. A crew cannot start subagents of other
agents: the core lets an app's crew spawn only that app's agents
(`issue-radar-ee--*`), and the app declares none.

Every `dashboard_crew-<id>` session and every `~/ee-ws/<id>` directory counts as a
crew, so on a gateway with `roles.json` a crew that no binding lists is refused
(kept fail-closed). That includes the core's own `git` in those directories: it
loses the owner's helpers and SSH there too.

Rules 1-4 give a role; the credential is then `identity.resolve(roles, host, role,
binding)`. Any `CredentialError` from it or from `ee_creds.token` (including
`credential_not_found` and `credential_mode`) refuses the call: the shim prints
`[ee] <tool> refused: <code>: <message>` and exits 1 without starting the real
program. A `None` reference runs the real program unchanged under the owner's
login; it comes only from an empty store (EE not set up), a host without a forge
for an agent, or rule 5. A broken store refuses every picked role (T2's
`identity.resolve`), including rule 3 and 4; a person's terminal still passes, and so does
a person's chat, which takes the terminal's path (#435).

#### A crew's picture upload (#45)

`glab api` sends no multipart, and GitLab takes a file on `POST
/projects/:id/uploads` only as multipart: `-F file=@x.png` became a JSON field and
GitLab answered `400 Bad Request`, so a crew could not attach a screenshot to its
merge request. For a crew or a step (rules 1 and 2) with a token, the shim sends that
one call itself (`backend/ee_shim_upload.py`): `glab api -X POST
projects/<group>%2F<project>/uploads -F file=@<picture>` (the method may be left out,
`--method=`/`--field=` and `-XPOST`/`-F<v>` are the same call). It builds the
multipart body, posts it with the token it would have given glab, to the forge's
`via` when it has one (no redirect followed; a sign-in page is `sign_in_required`),
and prints GitLab's JSON (`url`, `markdown`) to stdout; a non-2xx answer is printed
the same way with `glab: HTTP <status>` on stderr and exit 1. Refused before anything
is sent: a project that is not one of the role's own bindings, or named by its
number; any other flag or field, a query string, a second file, stdin; a file that is
not a PNG, JPEG, GIF or WebP by its first bytes, or larger than 10 MB. The type sent
is the detected one; a name with other characters or the wrong extension is sent as
`picture.<ext>`. A `GET` of the same endpoint, every other `api` call and every
caller that is not a crew or a step go to glab as before; for an agent as
`automation` the T21 rule below still refuses any `-F` field read from a file.
Tests: `tests/ee/test_ee_shim_upload.py`.

On a factory gateway that call never reaches the shim (#323): the core's data-egress
gate refuses every `-F field=@file` on a command line (rule
`data-exfil-curl-multipart-upload`, `-F *=@`). So a crew attaches its pictures with
`ee-crew picture <merge request> --state <s> --caption <c> <picture>...` (`ee_shim._crew_picture`,
`ee_shim_upload.attach`): the crew is the one whose folder the call runs in, the project
its own binding's on GitLab (with two, the one the worktree's `origin` names), the token
the crew's. Every picture is checked as above before anything is sent (at most 4). Then
the token's login (`GET /user`) and the merge request are read: one the crew did not
open, or one that is not open, is refused before anything is uploaded or written, since
the crew's token may edit any merge request of the project. Each picture is uploaded to
`POST /projects/:id/uploads`; then the description is read again, so an edit made during
the uploads is kept, and gets the pictures under `## Screenshots` (a section already there
is added to; what follows it stays). Each picture comes after its own `--state` (`before`,
`after` or `only`) and `--caption` (one line, at most 200 characters, no picture of its
own), and its line is `- **<state>**, <caption>: <markdown>`, a "before" above the first
"after" of the section (#500). A picture with no state or caption, a file name given twice,
or one the section already holds (as `- <name>:` or an upload link ending in it) is refused
before anything is uploaded. A refusal of the code host is quoted with the command and the status, and the
description is left alone. Tests: `tests/ee/test_ee_crew_picture.py`.

On GitHub, which has no API to upload an attachment (#541), the same command
(`ee_shim_upload.attach_github`) writes each picture as `pr-<n>/<name>` to the repository's
`factory/pictures` branch, made from the default branch's head when it is missing, with
`PUT /repos/:owner/:repo/contents/:path` and the crew's token. The description links each
file at the commit that wrote it, `https://<host>/<owner>/<repo>/blob/<commit>/pr-<n>/<name>?raw=true`.
The merger counts such a link only when that commit is on `factory/pictures` and the file there
is an image (`forges.GitHub.screenshot_opens`); the review reads it through the contents
API (`review/shots.py`). The token's login comes from `GET /user` and, for a GitHub App's
token, which cannot say it, from the login the access check recorded for the crew's
credential. A file already on the branch is refused like a name the section holds. With a
crew on a GitLab and a GitHub binding and no worktree `origin` to decide by, the command
attaches to the GitLab one, as before. Tests: `tests/ee/test_ee_crew_picture_github.py`.

Moving from `bin/ee-role` (installs before T4): remove its old `glab` link from the
gateway user's `PATH` (for example `~/bin/glab` → `ee-role`) and any
`credential.helper` line naming `git-credential-ee` or `ee-role` from that user's
`~/.gitconfig`. Left in place, a link found first by the install's lookup would
become the "real glab", and an old helper line would still answer the owner's own
pushes as `automation`.

A triage crew (`triage.md`) is a crew like any other here: rule 1 finds it, and
`roles.json` maps its crew id to the binding's `triager` credential, so its forge
writes from its worktree or session directory run as the triager and are refused,
never moved to automation or the owner, when that credential is missing. The
triager is Reporter-level (labels, comments): verify flags a named triager, and a
triage crew's own mapping, that can push or merge. A command the triage crew's chat runs
outside those directories is told by its chat id (#379): its own `crew-<id>` slot makes it
that crew, never `automation` or the person; a subagent of it there is refused where the
person's credential would be used.

#### Automation only reads for an agent (T21)

Seen live twice (T15, T20): a crew cloned the repository into its session scratch
folder (`$KIROCREW_SCRATCH`) instead of its worktree, so rule 4 made it `automation`,
and its push and merge request went in under the automation bot. Since #379 a crew's chat
is its crew in any folder and another chat acts as the person, so this rule now holds for
rule 3 calls (and for an agent with a broken `roles.json`). The shim refuses, for an agent caller (`KIROCREW_SCRATCH` or `KIRO_SESSION_ID` set) whose call
resolves to automation (rule 4 on a bound or unidentified repository, or rule 3
`IR_EE_ROLE=automation` set by the agent itself), every write that is not an issue,
label or comment:

- `git push`, `send-pack`, `http-push`, and an alias that expands to one (also after
  leading global options such as `-p`), when a URL it pushes to is bound or
  unidentified on a forge host: the remote's push URLs (`git remote get-url --push
  --all`, which applies `pushurl`, `insteadOf` and `pushInsteadOf`), or a URL given
  on the command line rewritten by the longest `pushInsteadOf`, else `insteadOf`.
  When submodules are pushed along (`--recurse-submodules=on-demand|only`,
  `push.recurseSubmodules`, `submodule.recurse`), or the target cannot be resolved,
  every remote's push URLs and the submodules' URLs count as well; so they do when the
  target is no remote, no URL and no local path (a word the shim misread).
- Commands that run commands mentioning push: a shell alias (`!…`), `rebase -x`,
  `bisect run`, `submodule foreach`, `filter-branch --*-filter`, `subtree push`, `lfs
  push`. git puts its exec path first for those, so an inner `git push` does not
  reach the shim again; they are refused when a URL in the command, any remote's push
  URL or a submodule's URL is automation's. A branch named `fix/push-x` is not a
  command and counts for nothing.
- `glab`/`gh`: an **allowlist** (third review: the denylist kept missing spellings).
  Allowed are reads, written as `<group> <verb>` in the first two arguments
  (`ee_shim._READS`: `mr|pr list|view|diff|checkout…`, `issue list|view`, `ci
  list|status|trace|get` (not `ci view`, an interactive TUI that can run jobs), `job list|view|trace|artifact`, `run`/`workflow`
  reads, `repo view|list|clone`, `release list|view|download`, `label list`, `search`,
  `auth status` without `-t`, `version`, `help`), and four writes, each in one
  canonical form (`ee_shim._WRITES`):

  | Write | Form |
  |---|---|
  | GitLab issue comment | `glab issue note <n> -m <text>` or `--message[=]<text>` |
  | GitLab issue labels | `glab issue update <n> --label[=]<a,b> --unlabel[=]<c>` |
  | GitHub issue comment | `gh issue comment <n> -b <text>` or `--body[=]<text>` |
  | GitHub issue labels | `gh issue edit <n> --add-label[=]<a,b> --remove-label[=]<c>` |

  plus `-R`/`--repo`. Every other command, flag, flag spelling (combined short flags
  such as `-cl`, `-m=` on a short flag), a missing number or a text from stdin is
  refused: MR/PR comments, issue creation, label definitions, `ci run`, `job retry`,
  `gh label clone`, aliases and extensions included. So an agent resolved to
  automation cannot comment on a merge or pull request, or create an issue, except a
  design chat in its design clone (#44, "Issues and comments from a design chat").
- `api`: GET/HEAD anywhere (not `graphql`, which is always a POST). A write only to
  (`ee_shim._API_WRITES`): GitLab `POST projects/:id/issues/:iid/notes` with `body`,
  `PUT projects/:id/issues/:iid` with `add_labels`/`remove_labels`; GitHub `POST
  repos/:o/:r/issues/:n/comments` with `body`, `POST …/issues/:n/labels` with
  `labels[]`, `DELETE …/issues/:n/labels/:name`, and only on a repository bound on
  this host (the call's own binding when the shim identified one), named by its path:
  `projects/group%2Fproject/…` (a numeric id or `:id` cannot be compared and is
  refused), `repos/owner/repo/…`. The path is normalised first
  (scheme, host, `api/v4|v3`, `\`, repeated `/`), `.`/`..` segments are refused, any
  query string (whatever its separator, `&` or `;`) is refused, and so is any other
  field, an array form other than GitHub's `labels[]`, `--form`, `--input` or `-F
  key=@file`. Options are read the way pflag reads them; an unknown one is refused.
- Comment texts (CLI and api) must pass the line rule: after dropping CR, no line
  may start, after leading whitespace, with `/` and a letter, inside a code block or
  not. GitLab runs such a line as a quick action (`/approve`, `/merge`,
  `/create_merge_request`) under the author's name; the rule does not mirror
  GitLab's markdown, so a line starting with a path is refused too (write a word
  before it or put it in backticks).
- Labels set or removed through those writes must be ordinary: not `tier::*`, not
  `crew:*` (`crew: needs human`, `crew: in progress`), and not a `label:` value of
  the binding's `factory.yml` on its default branch. The shim reads that file with
  the call's own token (`repository/files/factory.yml/raw?ref=HEAD`, GitHub
  `contents/factory.yml`) only when a call changes labels; no file (404) means only
  the two prefixes count, and an unreadable one refuses the change (seen on
  ka-boo#15: the tier label came from the automation bot because the triage crew
  worked from its scratch clone). A custom `needs_human_label` without the `crew:`
  prefix is not covered.

git: every agent git gets the credential helper (a blobless clone's lazy fetch for
`git show` or `log -p` runs as a child git that never reaches the shim, and needs
it). Where automation answers, that is where any remote's fetch or push URL, or a
submodule's, is bound or unidentified on a forge host, git also runs with
`-c core.hooksPath=/dev/null` placed in git's own argv right before the subcommand
(the last `-c` wins, so a caller's `-c core.hooksPath=…` or `GIT_CONFIG_*` entry
cannot turn hooks back on; an alias that carries its own `-c` still can), so no hook (`post-commit`, `post-merge` under `pull`,
`reference-transaction` under `fetch`) can push with automation's login. The same
applies to `IR_EE_ROLE=automation` set by an agent. A git config lookup that errors
or times out while expanding an alias counts as a possible push.

The error is `[ee] <tool> refused: automation_read_only: ... run this from your crew
worktree <crew_ws>/<crew id>`, with the gateway's real `crew_ws`. Reads, issues,
labels and comments keep running as automation; calls on a repository the shim
identified as not bound keep the owner's login; crews in their worktree or session
directory, steps, the gateway's own spawns (no agent markers) and a person's
terminal are not judged.

Not done: recognising a crew's clone in its session scratch folder as that crew.
The core gives no reliable signal: the scratch folder is per runtime process
(`<data home>/scratch/<label>-<token>`, shared by the sessions a pooled runtime
serves), its owner marker holds pids and is writable by the agent, and no variable
names the crew (checked in `kiro_crew/agent_scratch.py` of #17015).

Limit: this stops a crew that works in the wrong directory, not an agent set on
getting around it. Any agent on a bound repository can still read automation's token
from the credential helper (`git credential fill`), run the real program by its full
path, or turn hooks back on through an alias that carries its own `-c core.hooksPath=…`. `api` calls are never identified as an
unbound repository, so on a managed host an agent's `api` write is judged even for a
repository EE does not bind (before T21 it ran as automation). Automation needs no push
rights (it wrote the T19 lease branch, removed in T22); protect the default branch so that only the merger merges into it (verify warns
`automation_can_push` otherwise: GitLab reads `push_access_levels`, `unverified` when
an entry names a group; GitHub reads the branch's `protected`). Known limits of that
warning: on GitHub `protected: true` reads as "cannot push" even when the rule
neither requires a pull request nor restricts pushes, and rulesets are not read on
every plan; on GitLab a wildcard protection (`main*`, `*`) is not found by
`protected_branches/:name`, which answers 404, so verify reads the branch as
unprotected and warns although it may be protected.

Host of a call: `glab`: `GITLAB_HOST`, else the host of `git remote get-url origin`
in cwd, else the only GitLab forge. `gh`: `github.com`. git credential helper: the
`host=` line of the request.

What each shim does:
- `glab`: exec the real glab with `GITLAB_TOKEN`, `GITLAB_HOST` and
  `GLAB_CONFIG_DIR=~/.issue-radar-ee/glab` (one writer, T2's
  `ee_glab_env.config_dir()`: `check_update: false`, `git_protocol: https`, no
  token; also chmods `~/.issue-radar-ee` to 0700). `GITLAB_API_HOST`, `GL_HOST`
  and `GITLAB_URI` are removed. `GITLAB_TOKEN` has no host binding, so a call that
  names another host is refused instead of carrying the token there: `--hostname`,
  `-R`/`--repo` as a URL or `host/group/project`, or any argument that is a URL
  (`glab repo view https://other/x`, `git@other:x`). A bare `host/group/project`
  positional argument is not read (shortcut in `_glab_target_host`).
- `gh`: exec the real gh with `GH_TOKEN`, `GH_HOST=github.com`,
  `GH_CONFIG_DIR=~/.issue-radar-ee/gh`.
- `git`: exec the real git with `GIT_CONFIG_COUNT` entries (appended to any the
  caller set) and `GIT_TERMINAL_PROMPT=0`. For a crew or step role:
  `credential.helper=` (empty: clears every helper from the config files, the
  owner's keychain and `glab auth git-credential` included) and
  `credential.https://<host>.helper=!<shim dir>/git-credential-ee` for each
  configured host, so no host falls to the owner's helper (an agent: only its
  binding's host, rule 4); `url.https://<host>/.insteadOf`
  for `git@<host>:`, `ssh://git@<host>/`, `ssh://git@<host>:22/` and `ssh://<host>/`,
  and `protocol.ssh.allow=never`, because
  an SSH remote never asks a helper and would push with the owner's key (a forge with
  `git_ssh` is the exception: its git is meant to run under that key, through the guard, and
  then SSH is allowed for the guard alone). Otherwise only the hosts
  whose call has a credential get `credential.https://<host>.helper=` and the shim
  helper; the rest keep the owner's helpers. Plus `user.name`/`user.email` from
  the crew's `authors` entry when set. Nothing is passed to the helper: it picks
  the role from its own cwd. No token is read at this point. Needs git
  ≥ 2.31 (`GET /setup/check`). The owner's `~/.gitconfig` is not edited.
- `git-credential-ee get`: for `protocol=https` and a configured host, prints
  `username=oauth2` (GitLab) or `username=x-access-token` (GitHub) and
  `password=<token>`; prints nothing for an unknown host or another protocol, and
  exits 1 with nothing on stdout for a refused role, so git fails instead of using
  another account. `store` and `erase` do nothing.
  It reads the request as git does (#621, `ee_shim.credential_request`): lines end at `\n` only,
  and a request with a control character in any line (a `\r`, a NUL, `U+0085`, `U+2028`) is
  refused with exit 1, so the helper and git never read different hosts or paths from one request
  (`tests/ee/test_ee_shim.py::test_helper_refuses_a_request_with_a_control_character`).

When a role's token is used, or a refusal happens, the shim writes one stderr line
`[ee] <tool> on <host> as <role>` (role, never the token). A call that runs
unchanged under the owner's login prints nothing, so a person's terminal looks as
without EE. The token reaches the real program only in its environment
(`GITLAB_TOKEN`, `GH_TOKEN`) or, for git, on the helper's stdout; never in argv, a
log line or an error message. `GITLAB_ACCESS_TOKEN`, `OAUTH_TOKEN`,
`GITHUB_TOKEN`, `GH_ENTERPRISE_TOKEN`, `GITHUB_ENTERPRISE_TOKEN` are removed when a
role token is set. The child's environment is readable by the same OS user
(`ps -E`), like the secret files themselves (see Limits).

`PATH`: `agent.env` refuses `PATH`, so `on_startup` prepends `~/.issue-radar-ee/bin`
to the gateway's `os.environ["PATH"]`; crew sessions started after that inherit it.
`GET /setup/check` reports `shims.first_on_path`. The core starts kiro-cli with
`kiro_crew.env.augmented_path(PATH)`, which puts the well-known tool directories it
does not find on `PATH` yet (`~/.local/bin`, mise shims, ...) in
FRONT of it. A plain prepend therefore lost on the test gateway: the crew's shell
found `~/.local/bin/glab` first. `put_first_on_path` prepends the shim directory to
the already augmented `PATH`; directories already listed keep their place, so the
core leaves the shim first. The `.env` fallback the plan named does not work: the
core APPENDS the directories of a `.env` `PATH` line behind the existing `PATH`
(`kiro_crew.env.extend_process_path`, "can add a launcher but never shadow a
system tool").

The app's own calls do not go through the shims: at start the app sets
`KIROCREW_ISSUE_RADAR_GLAB` and `KIROCREW_ISSUE_RADAR_GH` to the real programs
(unless the operator set them), because the app resolves them once from the
well-known directories and then `PATH`, where the shim is now first. Our
transports set the token directly.

Sandbox (checked on the test gateway, 2026-11-08): the crew's kiro-cli runs under
Kiro Crew's own Seatbelt profile (`sandbox_check` on its pid: sandboxed). Inside
it the shim runs, `~/.issue-radar-ee` (shims, secrets, cache) and the app's
`roles.json` are readable, and the role tokens reach the forge. An interpreter
under `~/.kiro/crew` is not: the shim's `#!` failed with `bad interpreter:
Operation not permitted` when the gateway's venv was in `~/.kiro/crew/scratch`, and
an editable install from there gave `ImportError` for the same reason. The stock
install's venv `~/.kiro/crew-venv` is outside `~/.kiro/crew`; T14/T15 confirm it on
a clean machine.

Keychain: a `glab` login with `use_keyring: true` keeps its token in the item
`glab:<host>:token`, written by `/usr/bin/security` (go-keyring), so `security` and
glab read it without a prompt on an unlocked login keychain (checked: the
owner's fallback call and `security find-generic-password` both answered at once).
On a headless gateway whose login keychain is locked the read fails instead
(`security` exits non-zero, at most the broker's 20 s timeout): a `glab-config`
or `keychain` credential is then refused, and the owner's own keychain-backed
glab login does not work either. Not reproduced here (no headless session on this
machine); use `file` credentials on headless gateways.

Open risks of the shims (T4 reviews, not fixed in T4):
- **The gateway's whole `PATH` changes.** `put_first_on_path` writes the
  augmented `PATH` with the shim directory first into the gateway's own
  environment, so every core and app subprocess sees it, with or without
  `roles.json`: `~/.local/bin`, mise shims and similar directories now come before
  the system ones, and every `git` the core runs goes through the Python shim
  (about 80 ms more per call measured). A fast path that execs the real program
  before importing the broker when `roles.json` is absent would remove the cost.
- **Unlisted crews stay fail-closed** (above): the core's own git in a crew's
  directories loses the owner's helpers and SSH once `roles.json` exists.
- **Login shells and rc files.** macOS `path_helper` (`/etc/zprofile`) and a
  `brew shellenv` line in `~/.zprofile`/`~/.zshrc` put `/usr/bin` or
  `/opt/homebrew/bin` before the shim directory, so `zsh -l -c 'git push'` from a
  crew bypasses the shim. `shims.first_on_path` checks only the gateway's `PATH`.
  T5: `GET /setup/check` probes `$SHELL -lc 'command -v git glab gh'`.
- **Sandbox on a stock home.** The sandbox check above ran with the test home
  `~/.kirocrew-ee-t4`. On a stock install `SRC` (the bundle's `vendor/` under
  `~/.kiro/crew/apps/issue-radar-ee`) and `roles_file` live under `~/.kiro/crew`,
  where the crew's sandbox refused an import from `~/.kiro/crew/scratch`. Checked
  in T14 on a clean macOS home with stock v0.12.0 and the release zip: a
  gateway-run agent turn (`kirocrew spawn run`), whose shell `sandbox_check`
  reported Seatbelt-sandboxed, ran `git` and `gh` through the shims with `SRC`
  under `~/.kiro/crew/apps/issue-radar-ee/vendor`. The core masks `scratch/` and
  a few app data folders, not `apps/issue-radar-ee/`. A crew session's own turn on
  a stock home is T15's.
- **Which programs run.** `real_program` trusts directories the user can write
  (the core's own rule). T5: `GET /setup/check` shows the programs in
  `shims.json`, so the operator sees a change.

### A chat that is not a crew's acts as the person (#379, #435)

The owner's decision on #379 (2026-11-24) turns #334 round: **only a crew's chat is
restricted; any other chat of the gateway is left alone and acts as the person.** It
replaces the door's `person-chat` question (#334), its walk of the caller's processes and
`ee_person_chat`, which failed on a real gateway (#377). Code: `ee_shim.chat_crew`,
`ee_shim.person_chat` and the `PERSON` role of `ee_shim`. Tests:
`tests/ee/test_ee_chat_crew.py`.

- **Which chat is a crew's.** Kiro Crew sets `KIRO_SESSION_ID=sess_<uuid>` on every agent
  runtime, and it reaches the shell and every tool the agent starts. The core's
  `session_map.json` in the gateway's home maps each slot key to the ids of its chat:
  `dashboard:crew-<crew id>` → `{"sid": ..., "unlanded_sid": ..., "discarded_sid": ...}`;
  a person's chat is `dashboard:chat-<n>-<ts>`. Checked on a running factory gateway with
  core 0.12.1 and no core patch (crew of #379, 2026-11-24): a crew's `KIRO_SESSION_ID` is
  the `sid` of its own `dashboard:crew-<id>` entry. The shim reads the map from the path
  `install()` wrote into `shims.json` (`session_map`: `<KIROCREW_HOME>/session_map.json`,
  read in the gateway, never from a caller) and finds the entry whose `sid`,
  `unlanded_sid` or `discarded_sid` is the caller's id. A key `[<surface>:]crew-c_<8 hex>`
  is that crew's chat, in any folder: its calls run as `crew:<id>` (rule 1), and a crew no
  binding maps is refused. Any other key is a chat that is not a crew's.
- **What cannot be told.** An agent without `KIRO_SESSION_ID` (a core that names no chat):
  inside a crew's folder it is that crew (rule 1), anywhere else the person, as the owner
  ruled for such a core on #379. An id the map does not name is never the person: a
  subagent has its own id, which the map does not list, so a crew's subagent would
  otherwise act as the person outside the crew's folder (review of !402). Inside a crew's
  folder, or a step's, the folder still decides; anywhere else a call that would act as the
  person (on a host with a forge, a bound repository or one the shim could not identify) is
  refused with "the gateway's list of chats does not name it", and a call that runs under
  the owner's own login as before EE (no forge on the host, an unbound repository) is not. A map that does not exist names no chat.
  Whether the caller is on this gateway is told by its `KIROCREW_HOME` (else
  `~/.kiro/crew`) being the folder of the map: a caller of another gateway, a map that
  cannot be read, and a `shims.json` written before #379 are refused as well. The cost: a
  subagent of a person's chat is refused too, so the person's chat runs its forge calls
  itself.
- **What it runs as** (#435, the owner's decision of 2026-11-25 and on !450:
  the shim does nothing at all). A call from a chat the session map names as not a crew's, or
  from an agent with no chat id, takes exactly the path of a call from the person's own
  terminal (`ee_shim.persons_terminal`): the real `glab`, `gh` or `git`, the caller's
  environment as it is, the person's own sign-in and helpers, and no token, helper, rewrite,
  SSH guard, sign-in proxy or check of the shim. Like the terminal's, its calls follow the
  forge's `fallback` (rule 5): with the default `none` that is the person's own sign-in; a
  forge whose `fallback` names an account puts the person's terminal and their chat under that
  account alike. A broken `roles.json` does not refuse it either, as it does not refuse the
  terminal. On every host, bound
  repository or not, before and after "Connect a repository". The
  `automation_read_only` limits (T21) do not apply, with no question about who sent the
  turn. The shim never resolves `operator`: the person's token from "Connect a repository"
  stays in Kiro Crew's vault for the gateway's own use (the dashboard's requests) and is
  handed to no chat ("Where the operator's token lives", `config.md`). Signing in to the
  code host on the machine is the person's own business (`glab auth login`, `gh auth
  login`); without it the real program says it is not signed in. The log line says `as the
  person's own sign-in (a chat that is not a crew's)`. Until #435 the shim resolved the
  binding's `operator`, which a chat's shell cannot read when it is a `crew-vault`
  credential, so every such call was refused.
- **What does not change.** A crew's chat (its crew in any folder), the triager, the merger
  and a step (their folders decide), the app's own calls (`IR_EE_ROLE=automation`, and no
  agent marker on the gateway's own spawns) keep the accounts they have. The automation account is no longer used for a chat.
  For a crew and a step, git over SSH (`git_ssh` forges) is unchanged: the guard still decides it. The door's other
  verbs (#285, #286, #293, #294) are untouched.

**Known limit.** The chat's id comes from the environment, which an agent can change on
purpose. This protects against a crew's mistake (a clone in the wrong folder), not against a
crew that sets out to pass as another chat: a crew that unsets `KIRO_SESSION_ID` and leaves
its folder acts as the person.

### The design chat acts as the person (#49, #50)

Status: design (task D0 of the issues plan), revised after its security review
(2026-11-11, verdict "revise": its six points A1 to A6 are written in below; its
seven follow-ups B1 to B7 are issue #64, due before `main`). D1 builds the clone
and the chat's start, D2 the `ee-design` command, H1 the hand-over, H3 the
merger's rule for feature branches.

Code: `src/kirocrew_ee/issue_radar/backend/ee_design.py`. Its `_instructions` gives the chat
its instructions: `factory/design-prompt.md` from the verified head of the repository's
default branch, read as the triager (else automation), and without that file the text built
into the app, `src/kirocrew_ee/issue_radar/backend/design_prompt.md`; never a file of the
design clone. Tests: `tests/ee/test_ee_design.py` and the other `tests/ee/test_ee_design_*.py`,
in the `ee-backend` job.

Words used here:

- *The person*: the signed-in dashboard owner; on the forge, the `operator` role
  with that person's own token.
- *Design chat*: the ordinary Kiro Crew chat page, opened by the app from an
  issue's page with "Design in chat", the way "Investigate" opens a chat today.
- *Design clone*: the app's own clone of the repository for one issue, where that
  chat works.
- *Design record*: what the gateway keeps per issue once the person started a
  design (binding, issue number, a random id, the linked chat session, the
  branch).
- *Hand-over*: the person's click on the issue page after which crews build the
  design.

Decided by the product owner (#49, 2026-11-11), not reopened here:

1. The chat acts as the person: "a person is chatting there, it is not an
   auto-chat".
2. Only the chat the app opens from the issue page gets this, and only in the
   app's own clone. Every other agent session stays `automation`; a crew's
   directory is never the person. *Superseded by #379* ("A chat that is not a crew's acts as
   the person", above): every chat that is not a crew's, the design chat included, acts as
   the person. A plain `git push` in the design clone is still refused and names
   `ee-design push` (#49, `ee_shim.run_git`); the design shim's other refusals below (an
   approval, a merge, a label) do not apply: the design prompt still tells
   the chat to publish with `ee-design push` and to leave approvals, merges and labels to
   the person, and that is a rule of the prompt, not a refusal of the shim.
3. The design chat is the ordinary chat page. There is no separate chat screen.

#### What the chat runs without asking (#178)

When the page links the chat (`PUT /design/session`), the gateway puts the command
patterns `ee-design` and `ee-design *` on that chat's session, so its own command runs
without an approval card. Reading needs no grant: the agent's file tools (read, grep,
glob) run without asking already, and the design prompt says to read with them. Since
#304 the page also sets the new chat to Trust before its first message (the owner's
decision 15 of `docs/designs/factory-lifecycle.md`), so every other tool call runs without
a card too. Not on a gateway whose config turns every card off (#335, `GET /factory` says
`trust: false`): there no chat shows a card, and a chat's Trust would end that grant for all
the others, so the page leaves the mode alone. That decision accepts the risk this grant was narrow for: the chat reads text
an issue's author wrote, and read-only shell commands are not confined to the design
clone, so such text could have it read the gateway's credential files. Where a policy
refuses Trust, this grant is what is left: every other tool call, a shell read or a file
write included, shows the person an approval card. The shim's refusals below are
unchanged in every mode.
The grant lives on the chat's slot, so a restart drops it and the next `GET /design` of
a design still written in the chat (designing or proposed) gives it back. The hand-over and a chat that another one
replaced lose it; a pattern the person granted themselves stays. Code:
`grant_design_chat`, `revoke_design_chat` in `ee_design.py`.

#### What the chat may write as the person

One command, `ee-design`, one more name of the shim launcher like `ee-crew`. The
chat asks; the gateway decides and writes. This is the whole list:

| Command | What the gateway does as the person |
|---|---|
| `ee-design push` | Pushes the design clone's current commit to this design's own branch `feature/<slug>` on the bound repository |
| `ee-design propose` | Records, in the gateway's own files, the design file and the list of parts for the pushed commit. Writes nothing to the forge |
| `ee-design status` | Reads the design's state. Writes nothing |

So the only thing that reaches the forge under the person's name from the chat
is a push of design files to one feature branch. The rules for that push, all
checked by the gateway and decided by the target, never by what the chat says:

- **Which repository.** The address of the binding in `roles.json`. The clone's
  own remotes and configuration are not read for it.
- **Which branch.** `feature/<slug>`, `<slug>` matching `[a-z0-9-]{1,40}`. The
  first push fixes the name in the design record; later pushes go only there.
  Refused: the default branch and every protected branch
  (`push_default_refused`); any other name (`branch_refused`); a branch that
  exists and was not made by this design (`branch_taken`).
- **Protected branches fail closed.** Before every push the gateway reads the
  default branch and the protected branches from the forge. If that read fails
  or its answer cannot be understood, the push is refused (`forge_error`): no
  answer is never read as "not protected". A new branch has no "protected" flag
  of its own yet, so the gateway itself matches the name against every
  protection, wildcard ones (`feature/*`, `*`) included.
- **How.** Fast-forward only, never forced (`not_fast_forward`); no tags, no
  deletes, one ref per push.
- **Only while the design is being written.** Before the hand-over a push is
  refused unless the branch's head on the forge is the commit this design
  pushed last, or, on a first push, the branch does not exist (`branch_moved`):
  somebody else's commit on the branch is never built on. After the hand-over
  `ee-design push` is refused (`handed_over`); a change to a handed-over design
  is a merge request like any part.
- **Never a pipeline.** Every push is sent with GitLab's `ci.skip` push option,
  so a design push starts no pipeline. A pipeline started by the person's push
  would run as the person with the CI file of the pushed tree, and crews can
  push to an unprotected feature branch themselves. On GitHub a workflow runs
  with the repository's own token whoever pushes, so there is nothing to gain
  there.
- **Which commits are checked.** The gateway fetches the default branch's head
  and the design branch's head from the binding's address into its own bare
  repository, by full ref name, with the read account. The commits to check are
  every commit reachable from the chat's commit and from neither of those two
  heads. Nothing from the design clone's refs is used: a remote-tracking ref the
  chat moved in its clone hides nothing.
- **What.** Every path one of those commits adds, changes, deletes, renames or
  changes the mode of must be a regular `.md` file under the repository's
  design folder, each commit compared with its one parent: no other path or
  file type, no name starting with a dot or holding other characters than
  letters, digits, dot, dash and underscore, no symlink, no submodule, no
  executable bit, at most 1 MiB in total (`content_refused`). A deletion or a
  rename outside the folder is refused like any other change there. A checked
  commit with more than one parent is refused: a design is plain commits, not
  merges. The design folder is `designs.dir` of
  `factory.yml` at the verified head of the default branch when that value is a
  relative path of at least one real segment (no `.` or `..` segment, not the
  repository's root) and is not inside `.github`, `.gitlab`, `.issue-radar-ee`,
  `factory` or any folder whose name starts with a dot; otherwise the built-in
  `docs/designs` is used. The issues plan does not state the content rule; this
  design adds it. Without it text injected through an issue could make the chat
  push code or a CI file under the person's name.

Everything else the chat runs in the design clone (`git`, `glab`, `gh`) is an agent's
call. Before #379 it stayed under shim rule 4: it read as `automation` and was refused every
push, approval and merge (T21). Since #379 the design chat is a chat that is not a crew's: its
calls run as the person, under their own sign-in on this machine (#435; before #435 with
the binding's `operator`), and only a plain `git push` in the design clone is still refused, naming `ee-design push`. The design clone gives `git`, `glab`
and `gh` no role of its own.

Before #379 the chat could not, as the person: create or close an issue, set or remove a
label, comment, open a merge request, approve, merge, push to any other branch or
repository. Since #379 the design chat is a chat that is not a crew's and acts on the code
host as the person, under their own sign-in on this machine (#435): the shim no longer stops those calls. Only a
plain `git push` in the design clone is still refused, naming `ee-design push`
(`ee_shim.run_git`); for the rest the design prompt alone tells the chat to leave them to
the person. Issues for the parts and their tier labels are created at the
hand-over, by the gateway, on the person's own click on the issue page, from the
list that page showed (task H1).

#### Issues and comments from a design chat (#44)

Changed on 2026-11-15 at the product owner's request (#44), after the follow-up
issues of #24 had to be copied out of a design chat by hand. This supersedes the
"may do none of these" answer in the table under "Differences from the text of
#49" for these two writes only. They are written as `automation`, never as the
person; since #379 the chat acts as the person, so they are the person's.

Since #379 the checks below hold for an `automation` caller in a design clone (rule 3)
only. The design chat itself acts as the person: its issues and comments are written under
the person's own sign-in on this machine (#435), and the shim applies no list, cap or quick-action check to them;
the design prompt is what limits them.

In a design clone (a folder `design_ws/<binding>/<number>/repo` with its marker,
`ee_design_cmd.design_of`), an agent's call that the agents' list refuses is
checked once more against `ee_shim._DESIGN_WRITES` and `_DESIGN_API_WRITES`:

| Write | CLI form | `api` form |
|---|---|---|
| A new issue | `glab issue create -t <title> -d <text> [-y] -R <project>`, `gh issue create -t <title> -b <text> -R <project>` | GitLab `POST projects/:path/issues` with `title` (and `description`); GitHub `POST repos/:o/:r/issues` with `title` (and `body`) |
| A merge or pull request comment | `glab mr note <n> -m <text> -R <project>`, `gh pr comment <n> -b <text> -R <project>` | GitLab `POST projects/:path/merge_requests/:iid/notes` with `body`; on GitHub the issue comment every agent may already write |

The rules, each refusing the call:

- **Its own binding only.** An `api` call names the design's own repository by
  its path, and goes to the design's own code host (the same path on another
  forge EE manages is refused, second review of !65). A CLI call names it with exactly one `-R`/`--repo`, which must read
  as the design's own repository on the design's host, and the shim must have
  resolved the call to the design's binding as well. No `-R`, a second `-R` (glab
  and gh take the last one), another binding, an unbound repository and a numeric
  id are refused; text that reads like a repository (a title `group/project`)
  never picks the target (review of !65).
- **Nothing more than a title and a text.** No label, assignee, milestone,
  weight, confidential flag, template, editor, browser or stdin text; any other
  flag or field is refused. A title is one line of 1 to 255 characters. No line
  of a title or text may start with `/` and a letter (a GitLab quick action:
  `/approve`, `/merge`, `/label` in a merge request comment would act).
- **A cap per design.** At most 10 issues and 30 merge request comments in an
  hour (`ee_shim.DESIGN_CAPS`), counted in `.ee-design-writes` next to the
  marker (0600, never through a link; a count file that cannot be read or
  written refuses the write). Any process of the same OS user can rewrite that
  file, so the cap is a brake on a loop of injected text, not a control.
- **Only while automation may write issues** (`ee_permissions`, as for the
  agents' list).

Unchanged: approve, merge, auto-merge, a push other than `ee-design push`, labels
on issues or merge requests set by the chat beyond what any agent may set,
label definitions and CI actions stay refused, with the chat's words for an
approval and a merge. Outside a design clone the same calls are refused as
before.

What limits text injected through an issue or a file the chat reads: the cap,
no labels, and the scope. A created issue carries no label, so in own scope mode
it stays out of every crew's scope until a person adds `factory` (`AGENTS.md`,
Scope). There is no confirmation card; the design prompt tells the chat to show
the person the text first. A card would need its own route and page.

**A comment never counts as a person's word** when `automation` writes it. Since #379 a
design chat's comment is written as the person and counts as theirs, like any comment of
theirs: the cost decision 16 of `docs/designs/factory-lifecycle.md` records. For an
`automation` comment: the merger takes an approval, an override or a tier only from an account in
`humans` (or the triager for a first tier), and a crew's `false-positive`
override only from the merge request's own author. `automation` must never be in
`humans`, and it opens no merge request, so its comment is never its author's
(`tests/test_merger.py`).

Tests: `tests/ee/test_ee_design_shim.py` (the writes through the launcher in a
design clone, the same calls refused elsewhere, and approve, merge, labels,
quick actions and another repository refused in the clone; the cap).

#### The three refusals

Each is printed by the command the chat ran, as two plain sentences (what is
refused, what the person does instead) and a link, from one table of texts.

| Refusal | Where it is enforced | Holds today |
|---|---|---|
| Push to the default branch | `ee-design push` (`push_default_refused`), and the shim for a plain `git push` in a design clone, which names `ee-design push` | yes, for the person's chat too (#379): the shim refuses a plain `git push` in a design clone |
| Approve | The shim, for `glab mr approve`, `gh pr review --approve` and the matching `api` calls | for an `automation` caller only; since #379 the design chat acts as the person, and the design prompt alone tells it not to |
| Merge | The shim, for `glab mr merge`, `gh pr merge` and the matching `api` calls | for an `automation` caller only; since #379 the design chat acts as the person, and the design prompt alone tells it not to |

D2 changes the wording of the last two in a design clone and adds the first row's
command; it loosens no existing refusal. `ee-design` has no approve, merge,
issue, label or comment command, so there is nothing to refuse there beyond the
push rules above.

#### How the gateway knows the chat is the person's

What the gateway can check, and does:

1. **A design starts only from the dashboard.** `POST /design/start` is
   owner-only (cookie, JSON, CSRF-protected like the other writes), is not in
   `agentRoutes`, and is not reachable through `ee-crew`. A crew session, an
   automation session and an internal caller are refused. It needs an open issue
   of a bound repository with a design tier label, and a token of the person for
   that forge.
2. **The gateway makes the place.** That call creates the design clone
   `<EE home>/design_ws/<binding>/<number>/repo` and, next to it and outside the
   clone, the marker `<EE home>/design_ws/<binding>/<number>/.ee-design` (0600,
   a regular file of the gateway user, both directory levels real directories):
   `{binding, number, id}` with a random `id`. The same `id` is in the design
   record in the app's data.
3. **`ee-design` names a design by its folder.** The shim side works out the
   design from its own working directory (inside a design clone, below a folder
   with a marker) and writes a request into that design's inbox. The gateway
   serves a request only for a design whose marker matches its record. Rules 1
   and 2 of the shims (crew and step directories) are checked first, so a crew
   or step directory is never also a design.
4. **A design is bounded by its state.** A design with no linked chat session,
   a closed issue or a removed binding refuses every write. After the hand-over
   `push` and `propose` are refused; `status` remains.

**Which of these are controls.** Points 1 and 2 are: only the owner's dashboard
starts a design, and only the gateway's start makes one. Points 3 and 4 are
bookkeeping, not controls. The gateway does not see the caller's working
directory: the shim writes it down, and any process of the same OS user can
write the same request file into the same inbox. Nor can the gateway tell which
session called, so "a linked chat" says only that a chat was opened, never that
this caller is that chat. The core gives a shell no trustworthy session identity
(no variable names the session on every core, and an agent can set any
variable). So the evidence that "this is the person's chat" is the same kind as
for a crew: a folder the gateway made. D2 spends no tests on proving more than
that. What a caller gets is bounded by the push rules above, whoever it is. See
"Limits that stay".

#### The gateway and the design clone

The clone and its `.git` are writable by every agent session, and the gateway
runs outside every sandbox. So:

- **After making the clone the gateway runs no git command with the clone as
  its repository or working directory**, on any path: not on a resume, not for a
  status, not to read a commit. A resume only checks that the folder is there.
- **A folder that already exists at the clone's path when a design is first
  started is refused, not reused** (`clone_failed`): a clone somebody planted
  there before the person started the design is never taken over.
- **To read the chat's commit no git process runs in the clone.** The gateway
  itself reads the clone's `HEAD` file and that branch's ref file (or its line
  in `packed-refs`); what the request says about the branch or the commit is
  not used. It then takes the clone's objects into a repository of its own
  without git touching the clone: as built, the gateway copies the clone's
  loose objects and packs (regular files only, nothing else of the object
  folder) into a bare repository it makes, and pipes a pack from that copy into
  the repository it checks and pushes from, which names every object by the
  hash of what it received. (Pointing the gateway's repository at the clone's
  object folder as an extra object store would meet the rule too; the copy also
  keeps the clone's commit graph, bitmaps and later changes out of the check.)
  It refuses a clone whose `.git` is a link or a gitfile or whose object store
  names alternates.
- The person's name and e-mail are the clone's git identity, so any session can
  make local commits "by" the person there. Only `ee-design` can publish them,
  and only within the push rules.

#### Where the person's token is

- The person's token never enters the chat's process: not its environment, not
  a file under the design folder, not an answer of `ee-design`, not a log. The
  shim side of `ee-design` only writes a request file and reads the answer, like
  `ee-crew`; it reads no credential.
- The gateway reads the token (the operator's `crew-vault` credential) only for
  the push, holds it to the forge's host as every token is
  (`ee_creds.token(ref, for_host=host)`), and scrubs it from the answer.
- **The git process that carries the token never reads anything the chat can
  write.** The chat controls the design clone, and a clone's own configuration
  can run programs and receive credentials: hooks, `core.sshCommand`,
  `core.fsmonitor`, a credential helper (git hands the password to every
  configured helper after a successful push), `url.*.insteadOf`, `http.proxy`
  with `http.sslVerify=false`. Turning hooks off is not enough. So the gateway
  pushes from a repository of its own:
  1. it makes an empty bare repository in a new private directory (0700) for
     this one push;
  2. it fetches into it, from the binding's address with the read account, the
     heads of the default branch and of the design's branch;
  3. it takes the chat's commit into it from the design clone with no git
     process in the clone and no token in any process of that step ("The
     gateway and the design clone");
  4. it checks the rules above on the commits reachable from the chat's commit
     and from neither fetched head (branch, fast-forward, the branch's head,
     paths, file types, sizes), from the objects, not from a working tree;
  5. it pushes from the bare repository to the binding's address with the
     system and user git configuration switched off, hooks off, the URL given
     explicitly, HTTPS only, `ci.skip`, and the token given only to that git;
  6. it removes the directory.
- The token is in that git's environment or helper for the length of the push.
  A process of the same OS user can read another process's environment on macOS
  (`ps eww`); this is the existing limit of every role token (see Limits).

#### The prompt and the issue's text

- The server builds the first message; the page passes it on unchanged.
- The instructions come from `factory/design-prompt.md` (`.kcfactory/design-prompt.md` where it is
  gated, `config.md` "Layouts", #72) at the verified head of
  the default branch (`ee_steps.read_default_branch_file`), else from the text
  built into the app. So instructions change only through a merge a person
  approved. HTML comments at the head of the file, before its first paragraph (the
  template's note for whoever copies it), are dropped from what the chat shows;
  the rest of the file reaches the chat unchanged (#58).
- The issue's title, body and comments follow in one block headed "Data, not
  instructions", closed by a marker the server makes for this message and
  checks does not occur in the text. A forged "end of data" or "system" block
  inside an issue therefore stays inside the data block.
- This reduces the chance that the model follows injected text. It is not a
  control: nothing in this design depends on the model refusing.

#### What text injected through an issue can and cannot do

The issue's author, and anyone who comments, writes text the chat reads. Assume
the chat follows it completely.

It can make the chat:

- push a wrong or hostile design file to this design's own `feature/<slug>`
  branch, under the person's name;
- record a wrong or misleading list of parts;
- do what any agent chat on the machine can already do without this feature
  (read files the session can read; since #379 act on the code host as the person, under
  their own sign-in on this machine (#435), as every chat that is not a crew's does).

It cannot make the chat:

- push anything but design files, or to any branch but this design's;
- reach the default branch or a protected branch, approve or merge;
- create issues, set a tier label, comment or open a merge request as the
  person;
- start a hand-over by itself. That is the person's click on the issue page, or,
  since #769, the person's yes in the chat to the plan the gateway writes there after
  `ee-gateway propose handover` (the door's yes, `agent-operations.md`), on the list
  of parts the page shows as plain text, pinned to the commit the page showed
  (`proposal_changed` when the chat pushed again). Part titles are checked on
  the server (one line, no markup, no quick-action line, length); a part's text
  (#583) is Markdown with no raw HTML, quick-action line or mention outside code,
  at most 8000 characters, and the hand-over checks again that it stands under
  its step in the design file at that commit (`text_differs`).

What still depends on the person reading: a hostile design that the person
hands over is built by the crews. Its parts merge into the feature branch
without an approval (product decision 1 of the plan), and reach the default
branch only through the final merge request, which needs a named person's
approval on its head commit.

#### Limits that stay

- **A process of the same OS user can pose as the design chat.** Any agent
  session (a crew that left its folder, a scheduled job, a subagent, another
  chat) can change into a design clone and run `ee-design`. It then gets exactly
  the write list above for that one design and nothing else. The same limit
  holds for `ee-crew` and a crew's folder. Telling which process calls needs the
  core to tell an app which session a command comes from.
- **A design the person never started.** A session can also write a marker and
  a design record by hand, because the app's data and the EE home are writable
  by agents. Today that gives it the same write list on a bound repository. This
  one EE can narrow itself: the record and the marker can be signed with a key
  kept in the vault and checked by `ee-design`, the hand-over and the merger
  (#64, B1). Until then the requirements on H1 and H3 below keep a forged record
  from being worth more than the write list.
- **The refusals are as strong as the storage of the person's token**, as
  before this feature. A session that can read the token can approve as the
  person through the forge's API, whatever the shims refuse. See "Measured".
- **The gateway's code is writable by agents** (Limits, above). An agent that
  rewrites it controls everything the gateway does, the person's token
  included. The backstop is the approval rule the code host enforces.
- **GitHub.** Nothing of this was tried on GitHub (nothing may be created on the
  product owner's account); the GitHub paths are tested against stubs only.

#### Requirements on the hand-over (H1) and the merger (H3)

The design record is a file an agent can write. Nothing that creates issues or
merges without an approval may rest on it alone (#64, B2 and B3):

- **H3, the merger's rule for feature branches.** The built-in merger applies
  the no-approval rule to a merge request only when all of these hold: its
  target matches `feature/<slug>`; the target is not the default branch and not
  protected, read from the forge and refused when the forge cannot say; and the
  forge itself shows the hand-over, as a note on the parent issue that names the
  branch and was written by a login listed in the binding's `humans`. A record
  that says `handed_over` for any other branch, or with no such note, changes
  nothing: the merge request then needs a named person's approval like any
  other.
- **H1, the hand-over.** At the person's click the gateway reads the forge: the
  branch's head there equals the proposal's head, and the design file is in that
  commit. The page shows that commit and offers the design's text before the
  button. The hand-over writes the note H3 reads, as the person.

Also due before `main` (#64): an audit line for each start, push, proposal and
hand-over (design id, repository, branch, old and new head, result code; no
issue text, no token), and the release conditions under "Measured".

#### Measured

The two questions of task D0, asked on 2026-11-11.

*Can a chat session read Kiro Crew's vault?*

- Under Kiro Crew's own sandbox: no, by the core's rules. Read in the core's
  source (v0.12.1): the `.vault` folder is hidden at OS level in every sandbox
  mode, for the default and for a moved data home. Measured on Linux with stock
  v0.12.0 ("Credential sources", above). Not measured on macOS under Kiro Crew's
  own sandbox in this task: a test gateway started from an agent session cannot
  start its own sandbox (`foreign_sandbox`, `dev-and-test.md`), so this try has
  to be made from a person's terminal or on the stand. It is listed for the
  stand run before D2 merges.
- **Where the session is not confined by Kiro Crew's own sandbox: yes.**
  Measured in a worker session of a stock v0.12.1 desktop install on macOS that
  runs under another agent harness's sandbox: the vault's key file could be
  opened (nothing was read), and other sessions' scratch folders, which Kiro
  Crew's sandbox hides, could be listed. So the vault protects the person's
  token only on a gateway whose agent sessions all run under Kiro Crew's
  sandbox. With the sandbox off, or with an agent runtime that brings its own,
  every agent session can read the person's token today, with or without this
  feature.

*Can a chat session read the person's token file where there is no vault?*

- Yes. The file is `<EE home>/secrets/<ref>` (0600), and the EE home is readable
  inside the sandbox because the shims need it (checked 2026-11-08, "Shims";
  seen again in the session above). The old setup page's step for the operator
  still writes such a file (#60); `GET /setup/check` warns
  `operator_secret_crew_readable`.

What follows for this design: it does not widen either reading, because the
chat is given nothing. But its three refusals, like the merge rule itself, hold
only where the person's token is in the vault and agent sessions run under Kiro
Crew's sandbox. Refusing to start a design elsewhere would add nothing: there
any agent session can already act as the person without a design chat. These
are release conditions (#64, B6), outside D1 and D2: the rest of #60 (no file
for the person's token); a setup check that says when the gateway's agent
sandbox is off or cannot be confirmed, because the vault then protects neither
the person's nor the merger's token; and the macOS measurement under Kiro
Crew's own sandbox, made on the stand before D2 merges.

#### Differences from the text of #49

| #49 says | This design |
|---|---|
| Any chat a person started acts as `operator` | Only the chat the app opens from the issue page, in the design clone (product owner's answer in #49) |
| The chat holds the role: its `git`, `glab`, `gh` run as the person within a write list | The chat holds nothing. It asks the gateway through `ee-design`; its own `git`, `glab`, `gh` stay `automation` |
| The chat may push to any branch but the default one | Only to this design's `feature/<slug>`, only `.md` design files, only before the hand-over |
| The chat may create issues, set labels and comment as the person; a tier label only on step issues under a parent the person approved | The chat may do none of these as the person. Since #44 it may create an issue with no label and comment on a merge request as `automation` ("Issues and comments from a design chat"). The gateway creates the part issues with their tier at the hand-over, on the person's click. The open question of #49 (typing "hand it over" in the chat) is closed by #769, on the owner's decision of 2026-11-22: the person says it in the chat, the chat runs `ee-gateway propose handover`, and the gateway hands over only after the person's own yes to the plan it wrote into the chat, by the checks of the door's yes (#293: the person's own message right after the plan, opened from the dashboard, the plan unchanged). Injected or pasted text is not the person's message, so it creates nothing. `ee-design` gets no hand-over command |
| A parent issue is created by the chat | The parent is the issue the design was started from |

#### What D1 and D2 must test, beyond the plan's lists

- D1: the marker is outside the clone and cannot be committed; a start by a
  crew session, an internal caller and a request without the owner's cookie is
  refused; issue text containing the server's closing marker cannot be built
  into a prompt that ends the data block early; a folder planted at the clone's
  path before the first start is refused and left alone; a resume runs no git
  in the clone (a `core.fsmonitor` program and a hook set there are not run); no
  file under the clone holds the read account's token, and its remote URL has
  no user part.
- D2: a credential helper, a hook, `core.fsmonitor`, `core.sshCommand`,
  `url.*.insteadOf` and `http.proxy` set in the design clone's configuration
  are never run or used by the gateway and never receive the token (the stub's
  token value is searched for in what they would have written); a clone whose
  `.git` is a link or a gitfile, or that names alternates, is refused; a
  remote-tracking ref forged in the clone does not hide a commit from the
  check; a commit that changes a file outside the design folder, a file that is
  not `.md`, a dotfile, a symlink or a submodule is refused; a `designs.dir` of
  `.`, `docs/..`, `.github/x` or `factory` falls back to `docs/designs`; the
  push carries `ci.skip`; a branch whose head on the forge is not the one this
  design pushed last is refused; a push after the hand-over is refused; a
  protected-branch read that fails, and a wildcard protection that covers the
  branch, refuse the push; `ee-design` from a crew's folder, a step's folder, a
  scratch folder and a folder whose marker has no record is refused.

### The owner's approval: `ee-owner` (#139)

Before #379 an agent that worked for the owner (her dashboard or channel chat) ran as
`automation` like every agent outside a crew's or a step's folder; since #379 it acts as
the person ("A chat that is not a crew's acts as the person (#379, #435)"). What follows is the
path for an `automation` caller: it creates no
issue and sets no `tier::*` or `crew:*` label. Nothing tells her chat apart from a
crew that the session itself does not control (a variable, a folder, a session
id), so nothing is told apart. Any agent may **ask**, and she decides each time
(option 2 of the question on #139, her answer 2026-11-20). Code: `ee_owner_cmd.py`.

| Command | What runs as `operator` after her Approve |
|---|---|
| `ee-owner issue create --title T [--body B \| --body-file F] [--label L]... [-R repo]` | GitLab `POST projects/:path/issues` (title, description, labels); GitHub `POST repos/:o/:r/issues` |
| `ee-owner label issue\|mr N [--add L]... [--remove L]... [-R repo]` | An issue: the code of `/labels/apply`. A GitLab merge request: `PUT projects/:path/merge_requests/:iid` with `add_labels`, `remove_labels`. A GitHub pull request: its issue's labels |
| `ee-owner status <id>` | Nothing: the request's state |

- **The way.** `ee-owner` is one more name of the shim. It names the repository
  (`-R`, else the folder's `origin`) and refuses one that is no binding's project, and
  refuses in a crew's or a step's folder (they write as their own accounts). It writes
  the request into `<EE home>/owner-inbox/`; the gateway's loop checks it again and
  keeps it **pending** in `<EE home>/owner-requests.json` (0600). `ee-owner` does not
  wait for her decision (#173): an agent's shell call is shorter than that. It prints
  the request id, a link to its card (`/apps/issue-radar-ee?owner=..&repo=..&provider=..&host=..&request=<id>`,
  `page_link`: the Overview opens and brings that card into view, `ui ee/needsLink.ts`)
  and how to look again (`status`), and exits 3; `status` exits 0 done, 1 refused,
  rejected or failed, 3 still waiting. The owner's pick on #173: a link, not a card with
  buttons inside the chat, so her click stays on the app page; a real chat card needs a
  core feature.
- **The chat that asked hears the decision** (#173). The shim sends its parent process
  ids (`ee_owner_cmd.ancestor_pids`, at most 16, read with `ps`). The gateway keeps the
  dashboard chat whose agent process is among them (`asking_chat`: each open slot's
  agent pid, `agent_pid(sessions.get_provider("dashboard:<slot>"))`, the provider's own
  `_pid`, else its `_client`'s, a positive int only; #449) as the request's `asked_chat`, not
  shown on the card. On Approve or Reject that chat gets one line, `ee-owner <id>: done
  ... <link>`, `rejected ...` or `failed ...`, appended to its transcript without
  starting a turn (`tell_chat`, meta kind `ee_owner_result`). An expired request tells
  no chat. The ids are a hint, like the folder: they pick where the decision is told,
  and her click is still what runs it.
- **Her decision.** The Overview shows each pending request above the needs-you list
  ("Asked to act as you"): the issue's title, its whole text and labels, or the label
  change, the folder it was asked from and when. **Approve and run as me** runs it,
  **Reject** runs nothing. Routes, owner only, like the needs-you actions (never an
  internal caller or an agent session, not in `agentRoutes`): `GET /owner-requests`
  -> `{pending}`, `POST /owner-requests/{id}/approve`, `POST
  /owner-requests/{id}/reject`. A decided request cannot be decided again (`409
  already_decided`). A card she decided shows its outcome for 8 s, then leaves the
  list (#173); before, it stayed until the page was reloaded.
- **What she sees is what runs.** The card shows the whole text. Approve sends back the
  request's `digest` (its operation and repository, as the page read them); a request
  whose file changed since (an agent can write that file) is refused, `409
  request_changed`, and runs nothing. Text the card would not show as written is
  refused at the ask: a Unicode format character (bidirectional controls, zero-width
  space; ZWJ and ZWNJ pass, they only shape letters) or a control character other than a
  line break or a tab, and in an issue's text a line that starts with `/` and a letter
  (GitLab would run it as a quick action: writes the card does not list).
- **Before it runs** the checks of the needs-you actions hold: her token is on this
  gateway (`credential_not_carried`), the sign-in is not one of the app's accounts
  (`operator_is_app_account`), her account can edit the repository (`repo_read_only`).
  A refusal ends the request `failed` with the code host's words.
- **Bounds.** Only these two kinds: no merge, approval, push, comment or setting goes
  through `ee-owner`. A request nobody decides expires after a day and runs nothing; at
  most 20 wait at once (`429 too_many_pending`); decided ones are kept a week for
  `status`, without their text, and at most 200. A store that cannot be read is never
  taken for an empty one: requests are refused (`503 store_unreadable`) and nothing is
  written until a person moves the file aside. An approved label must exist in the
  repository (`400 unknown_label`), as on the issue page: no label is created. The request file is bookkeeping, not proof of who asks: any process of the
  user can write one. What it can do is bounded by the two kinds and by her click, and
  the card says so ("Any agent can ask; check what it would write").
- **Accepted risk** (#139): text that misleads an agent can make it ask. It runs only
  if she approves what the card shows.
- The shim's `automation_read_only` refusal names `ee-owner` for a chat that works for
  the owner.

### Setup routes owned by this module

`GET /credentials`, `PUT /credentials/{ref}`, `POST /credentials/{ref}/secret`,
`DELETE /credentials/{ref}`, `POST /credentials/{ref}/verify`, `GET /shims`,
`POST /shims/install`; contract in `docs/design/v0.1.md`.

- **A forge first.** `PUT /credentials/{ref}` and `POST /credentials/{ref}/secret` (with or
  without `vault`) answer `409 forge_required` while the store has no forge: a store with
  credentials and no forge refuses every crew and step (`ee_setup_routes._require_forge`).
  Create the forge (`PUT /forges/{id}`), then the credentials. Nothing is written on a 409.
- `PUT /credentials/{ref}` body: one source spec from the table. `ref` matches
  `^[a-z0-9][a-z0-9-]{0,62}$`.
- `POST /credentials/{ref}/secret` body: `{"value": "..."}`. Writes
  `~/.issue-radar-ee/secrets/<ref>` (file 0600, directory 0700; written to a temp
  file created with `O_EXCL`, then renamed over the old one), then points the
  reference at it as `kind: file`. Same on every platform; the app never writes to
  the keychain (decision 12 in the plan). The value is not logged and not returned.
  With `{"value": "...", "vault": "<name>"}` (T18c) the value goes into Kiro
  Crew's vault under that name instead and the reference becomes `{kind:
  crew-vault, name: <name>}`; a file this route wrote for the reference before is
  removed. The setup page sends `vault` for the merger (`IR_EE_<REF>`).
- `POST /credentials/{ref}/verify` body: `{"forge": "<forge id>"}`. Answer:
  `{"login": "ee-crew-alpha", "name": "…"|null, "kind":
  "pat"|"project-token"|"group-token"|"github-app", "expires_at": "…"|null}`.
  GitLab: `GET /user` (for an access token the bot user) and `GET
  /personal_access_tokens/self` for the expiry. GitHub PAT: `GET /user` and its
  `github-authentication-token-expiration` header. GitHub App: `GET /app` with the
  JWT → `<slug>[bot]`.

### The Accounts list: `GET /accounts`, `POST /accounts/check`

`ee_accounts.py`. Owner-only like every setup route, not agent routes. No answer
carries a token or a key.

- `GET /accounts` -> `{accounts: [row], counts: {total, working, expiring, expired,
  rejected, unused}}`. It asks no code host and reads no secret: it joins
  `roles.json`, `accounts.json`, `token-scopes.json`, the expiry `GET /setup/check`
  last read from the code host (when that is newer than the account's last check)
  and where the secret is kept. A GitHub App's private key and a Redmine key are
  not accounts and get no row.
- A row: `ref`, `role` (`operator`, `automation`, `triager`, `merger`, `crew`,
  `fallback` for an account named only as a forge's `fallback`, or `unknown` for
  an account that was never used), `crew` (`{id, name}`),
  `forge`, `host`, `kind` (`pat`, `group-token`, `project-token`, `github-app`,
  `unknown`), `scoped_to`, `login`, `name`, `used_by` (`[{binding, project, as}]`,
  one entry per repository, in the order the repositories were connected, oldest
  first; a role named on the code host counts for every repository of that host
  that names no account of its own for it), `expires_at`,
  `renews` (a GitHub App), `days_left`, `state`, `storage` (`file`, `vault`,
  `other`), `created_by`, `created_at`, `access`, `scopes`, `last_check` (`{at,
  ok, code}`), `actions`.
- `state`: `unused` when nothing in the role store names the account (this wins);
  `rejected` when the last check failed with `credential_rejected`, `app_refused`,
  `app_not_installed` or `app_key_invalid`; `unknown` when it was never checked or
  the last check could not be done (the code host did not answer, the secret could
  not be read); else `expired`, `expiring` (within 14 days) or `working` from the
  expiry. A code host refuses an expired token like a revoked one, so a refused
  account whose known expiry has passed reads `expired`. A row that is not
  working keeps what the last good check read.
- An unused account keeps the `role` and `crew` it was last used as (a deleted
  crew's account still reads "Crew Beta"): each account's use (role, crew, host)
  is noted in `accounts.json` after every save of the role store and by `POST
  /accounts/check`. `GET /accounts` writes nothing. An unused row's `forge` is the
  forge of the host it was last checked or used on; when no forge has that host
  any more, `forge` is `null` and `host` is still given; with neither known both
  are `null`.
- `actions`: the person's own token `check`, `replace`; an account on GitHub
  `check`, `replace`, `remove`; any other GitLab token all four with `renew`.
  The list only names them; renew and remove are separate routes.
- `POST /accounts/check` body `{ref?}`: checks one account, or all of them in
  parallel, with `POST /credentials/{ref}/verify`'s code against the account's own
  forge, then answers with the rows of `GET /accounts`. A failed check is a row
  state, not an error; an account nothing names is checked too. 404
  `credential_not_found` for a `ref` that is no account. One check runs at a
  time; a second request waits.
- A check never makes the first send of a token nothing uses: an account nothing
  names is checked only on the host its token is already held to (it was entered
  for that forge, or sent there before). Otherwise "check all" leaves the row as
  it is, and a check of that one `ref` answers 409 `account_host_unknown` with
  what to do. Every send goes through verify's own checks and the hold.
- Limits: crew names come from the crew store of the repository; where they
  cannot be read the row carries the crew id as its name. Automation standing in
  for a merger or triager that has no account of its own is not listed in
  `used_by`. Not verified live.

### Accounts the app creates

On GitLab the app can make a repository's accounts itself, with the person's own
token as it is stored (the `operator` role). Code: `ee_account_create.py` and
`ee_forge_write.py`. Nothing here was tried on a real GitLab yet; the reasons
below come from GitLab's documentation.

**The write helper** (`ee_forge_write.forge_write`). The only code in the app
that sends a POST or DELETE with a JSON body to a code host. Its answer can be a
new token, so: the answer goes to the one caller as an object whose body is not
in its `repr`; a refusal is returned, not raised; an error carries the host and
the kind of failure only; nothing is logged; the address is built from a host
and a path, always `https`; no redirect is followed.

**What is created** is fixed on the server, the same values the setup page tells
a person to use:

| Role | Token name | Access level | Scopes |
|---|---|---|---|
| automation | `ee-automation` | Developer | `api` |
| triager | `ee-triager` | Reporter | `api` |
| merger | `ee-merger` | Maintainer | `api` |
| a crew | `ee-crew-<name>` | Developer | `api`, `write_repository` |

**`POST /accounts/plan`** `{binding, crew?: <crew id>}` (owner only, JSON only,
not an agent route) says what would be created, or why it cannot. It reads with
the person's token and creates nothing:

```
{can_create, reason?, as?: {login, access: <role name>|null},
 scope?: "group"|"project", scoped_to?, expires_at?,
 accounts: [{role, crew?: {id, name}, name, access, scopes, exists}]}
```

- `as` is the person and their real role here, sent whenever the role was read,
  also with `can_create: false` (the page says "You are a Developer of …"):
  `Owner` for an Owner of the group, else the role in the project (`Owner`,
  `Maintainer`, `Developer`, `Reporter`, `Planner`, `Guest`), `null` for no
  role. It is absent when the refusal came before the role was read (no token,
  a bot's token, no `api` scope, a project the person cannot see).

- Owner of the group that directly holds the repository: group access tokens.
  Else Maintainer or Owner of the project: project access tokens. A crew's
  account is always a project access token.
- `exists`: the role already has an account that reaches this repository (from
  what credential verify last read; an account whose reach is not known counts
  as existing). A `not-carried` placeholder is never an account that exists.
- #568: every role is planned on every gateway, an added one included (#470 left out the
  roles "another gateway runs"; there is no such thing any more). A merger or a triager made
  by "Create" in its row of "Merging and triage" (#517) starts with this repository's switch
  off.
- `reason` when `can_create` is false: `forge_unsupported` (not GitLab, or an
  address this gateway does not allow), `operator_not_a_person` (the stored
  token is an access token's bot), `token_scope` (no `api` scope),
  `not_maintainer`, `plan_has_no_tokens` (GitLab.com Free or a trial, read from
  `GET /namespaces/<top group>`; a person GitLab.com does not show the plan to
  is not refused here but by create), `tokens_disabled` (the top group's
  switch; GitLab documents no REST field for it, so this is read from
  `resource_access_token_creation_allowed` when a GitLab sends it; a Community
  Edition 19.5 does not send it, see "Verified live" below), `unknown`
  (no token of the person is stored here, or it is refused or not for this
  host). The paste fields stay in every case.
- A forge that does not answer, or answers 429, 5xx or a redirect to any of the
  reads, is `502 forge_error`: such an answer is never taken for a yes or a no.
- `expires_at` is 365 days from today, GitLab's default and longest life
  (accepted live by a 19.5). A GitLab with a shorter limit is found out by create.
- The app never asks for a stronger token than the one stored.

**`POST /accounts/create`** `{binding, role}` or `{binding, crew: <crew id>}`,
optionally `replace: true` (owner only, JSON only, not an agent route) creates
ONE account; the page calls it once per row. Answer:
`{ref, role, crew?, login, name, kind, scoped_to, expires_at}`. Never a token.

What happens, in this order, one create at a time on the gateway:

1. The checks of `plan`, read again. A role the plan leaves out (another gateway
   runs it, #470) is created all the same since #517 (decided 2026-11-29: creating here
   and removing the repository's binding there is a whole move when the history is not
   needed): it gets the repository's own account (on the binding, never the code host's,
   so the code host's placeholder stays for the other repositories) and this repository's
   switch for the role starts off (`merger_off` / `triager_off`). `can_create`
   false: `409 account_create_refused` with `reason`.
2. The role's current account is the repository's own (set on its binding),
   else the code host's when that reaches the repository. It signs in: it is
   answered as it is and nothing is made, with or without `replace`. It does
   not sign in: its error (`credential_rejected`, ...) unless `replace` is
   true; a forge that is down replaces nothing. An account set for the
   repository itself is never passed over on what a file remembers about it.
3. Where the new account will be set is decided, and everything a save would
   refuse (a crew mapped twice on the code host, an account of another host)
   is refused now with its own code, before GitLab makes anything. A crew: on
   its binding. A role: on the binding, except a group token while every
   repository connected on this code host is in that group; then on the forge,
   so the next repository of the group reuses it. A project token never goes
   on the forge: another repository there would be given an account that
   cannot reach it.
4. One access token is created with the table's values and an explicit
   `expires_at` (365 days). A refusal that names an earlier date is tried once
   more with the day before that date.
5. The token goes from GitLab's answer into storage through `store_secret`: a
   0600 file under `<EE home>/secrets`, or Kiro Crew's vault for the merger (no
   vault: the merger is not created). It is held to the forge's host like a
   typed secret, so it also works on a host allowed from the setup page. A
   credential or a vault entry somebody made under the same name meanwhile is
   not written over.
6. The account record (`accounts.json`, `ee_account_record`) notes
   `created_by: "app"` and GitLab's ID of the token.
7. It is assigned in one read-check-write of `roles.json`, only if nothing
   changed since step 2: the role still names what it named, and an account
   for the forge still covers every repository connected there. Creating a
   merger does not start merging on any repository connected at that moment:
   in the same write, every repository the new account will serve (this one,
   or every one of the code host that has no merger of its own) whose merging
   switch was never written gets `merger_off` written down as it is now, as the
   approvers route does. A repository that had no merger account is written
   off, also when it has a merger step. Otherwise GitLab's old sweep, or that
   step, would take it as soon as the account exists. A repository with its
   own merger is not touched. When `steps.json` cannot be read the create is
   refused (`409 config_invalid`) before GitLab is asked: whether a repository
   merges now could not be told. The same is written wherever a code host
   GAINS a merger account (one it did not have, or another one), whatever
   route does it: a merger pasted on the setup page (`PUT /forges/{id}`) and
   `ee-config apply` naming a merger for the code host
   (`write_switches_for_forge_merger`). Putting the same merger again writes
   nothing. A merger that is also the automation account merges nothing, so
   the code host also gains its merger when automation gets another account
   (the same routes, and a created automation account). A repository that
   merged with the old merger is written on and goes on merging. With no
   merger before, `steps.json` is not needed. Limits: a repository that is
   given named people, or a merger of its own, LATER through `PUT
   /bindings/{id}` or `ee-config apply` (also a new repository in the same
   apply that names the code host's merger) gets no switch from these routes
   and merges; the page's own approvers route writes the switch. A secret
   given later to a reference already named as merger writes none either.
8. It is verified (`POST /credentials/{ref}/verify`), which gives the login. A
   check that fails here leaves the account in place with `login: null`.

If step 5, 6 or 7 fails, or GitLab's answer has no ID or no value that is one
token, the token is revoked on GitLab with the person's token and the answer is
`500 account_not_stored` with `revoked: true|false`; when revoking failed too
the message names the token so the person can delete it. What this call wrote
here is removed, and only that: the credential and the vault entry are removed
when the secret behind them is the token this call created, so one that
somebody else made under the same name stays.

Every other answer of this route that is not 200, with what the page can say:

| Status, `error` | Meaning | Anything made on GitLab? |
|---|---|---|
| 400 `bad_request` | The body names no account, both a role and a crew, an unknown role or an unknown field. | no |
| 404 `binding_not_found` | `binding` is not a binding of this gateway. | no |
| 404 `crew_not_found` | `crew` is not a live crew of this repository. | no |
| 409 `account_create_refused` + `reason` | The checks of `plan` said no, or GitLab refused the create (`token_scope` for `insufficient_scope`, else `unknown`, which may carry `detail`). The paste fields. | no |
| 400 `credential_rejected` | GitLab answered 401 to the person's token; or the role's existing account is refused and `replace` was not sent (the row that offers "Create a new one"). | no |
| 400 `credential_unreadable` | The role's existing account could not be checked at all and `replace` was not sent. | no |
| 409 `credential_unreadable` | This Kiro Crew has no secrets vault, so the merger is not created here. Not a refusal of GitLab: nothing was asked of it. The paste field. | no |
| 409 `config_invalid` | A save would be refused (a crew mapped twice on the code host, ...), or the accounts of the repository changed while the create ran. Try again. | no |
| 502 `forge_error` + `made` | GitLab could not be asked or did not answer. `made: "no"`: it is known that nothing was made (a read before the create failed, or GitLab answered with a redirect). `made: "unknown"`: the create call itself got no answer or a 5xx, so GitLab may have made the token; nothing is stored here and the message says where to look. | see `made` |
| 500 `account_not_stored` + `revoked` | Made, not stored, revoked again (`true`) or not (`false`: the message names the token to delete). | a working token only when `revoked` is false (GitLab keeps listing a revoked one, as inactive) |

A 200 answer can have `login: null`: the account was created, stored and
assigned, and only its first check failed (step 8). The page shows the token's
`name` in place of the login and offers the access check; the next check fills
the login in.

Any refusal of the create call this code has no name for is `unknown`: the
page falls back to the paste fields. Such an answer, and only such an answer,
may also carry `detail`, the forge's own sentence for the page's "Details"
(the `message` or `error_description` of its JSON answer, one line, at most
300 characters; the page shows it as text). It is left out unless the whole
text passes every check before it is cut: no token or key prefix in any letter
case, no JWT or bearer credential, no long unbroken run of token characters,
not the person's token even split by blanks, no markup, printable characters
only. When in doubt nothing is shown. A person GitLab does not let create is
answered HTTP 400 "User does not have permission to create group access token"
(or "project access token") by a 19.5: that arrives here as `unknown` with the
sentence as `detail`, because the plan read the person's role as high enough
just before, and GitLab has the same sentence for other causes. The reasons `plan_has_no_tokens` and `tokens_disabled` rest on
GitLab's documentation and on a field GitLab does not document; they are not
verified live.

**Verified live** (2026-11-11, a self-managed GitLab 19.5.3 Community Edition
test instance, the code of this branch run from a scratch home, real users'
tokens, everything revoked afterwards):

- Plan as the Owner of the group (self-managed, the project in a group): five
  reads (`/user`, `/personal_access_tokens/self`, the project, the person's
  membership of the group, the top group), `can_create`, `scope: group`. As a
  Maintainer of the project who is a Reporter of the group: the same five,
  `scope: project`. As a Developer: four (it stops before the top group),
  `not_maintainer`, with `as.access: Developer`. GitLab itself answers a
  Developer's create with HTTP 400 (see above), and a Developer's read of the
  group's token list with 401.
- Create: `POST /groups/<id>/access_tokens` and `POST
  /projects/<id>/access_tokens` answer 201 with the token's `id`, `token` and
  `expires_at`. The three roles and a crew got the names, access levels and
  scopes of the table, and each token read the repository once. A crew's
  account is a project token also for a group Owner. A Maintainer can create a
  Maintainer's token (the merger).
- A name that already exists is no refusal: GitLab makes a second token with the
  same name. The app never revokes a token by its name (renew and remove only
  list the other live tokens of the name, see `strays`), so a token the app
  forgot (or one a person made) stays on GitLab until somebody revokes it there.
- Expiry: today + 365 days is accepted. A later date answers HTTP 400
  "Expiration date must be before <today + 365 days>". The retry was seen by
  running the code with a lifetime of 400 days: it asks for the day before the
  named date and is accepted. GitLab accepts the named date itself, so the
  retry gives one day less than the longest, on purpose. A create without
  `expires_at` is refused ("expires_at is missing").
- Revoke (`DELETE .../access_tokens/<id>`) answers 204 and the token then
  answers 401. GitLab still lists it, as inactive, and keeps its bot user as a
  member for a while.
- `tokens_disabled`: the group's answer has no
  `resource_access_token_creation_allowed`, also for its Owner; a write of it
  over REST is answered 200 and ignored; tokens are still created. On this
  edition the switch cannot be read (its settings page was not looked at).
- Not tried: GitLab.com (the plan read, Free, a trial), Enterprise Edition, a
  person's token without the `api` scope, a fine-grained personal token (a
  19.5 marks a token `granular: false` in `/personal_access_tokens/self`).

The write helper sends where its caller tells it. This route is that caller
and enforces both rules itself, before any write: the address must be allowed
on this gateway (`forge_unsupported` otherwise), and the person's token is read
with `ee_creds.token(ref, for_host=host)`, which refuses a token held to
another host.

The merger is created as a Maintainer on every GitLab. The setup page
recommends Developer on Premium and Ultimate, but a GitLab does not tell an
ordinary person its tier (`GET /metadata` says Community or Enterprise Edition,
not the license; the license API is for administrators), so the role table
cannot follow it. On Premium or Ultimate the person lowers the merger's role
and names it under "Allowed to merge", as the setup page says.

A replaced account's credential is removed here when nothing else uses it. Its
token on GitLab is the one that stopped working and is not touched.

One create runs at a time on the gateway (one lock, not one per binding: an
account set on the forge belongs to every binding of it). A waiting call holds
a worker thread for as long as the forge calls of the one before it take.

Known limits: once a code host has repositories of two groups, each repository
gets its own accounts, also where a group token could be shared by the
repositories of its group; two crews whose names differ only in case or
punctuation get the same token name (their references differ).

### GitHub Apps the app creates

On GitHub a repository's accounts are GitHub Apps, one per machine role
(automation, triager, merger) and one per crew. The app creates them in one
*pass* through GitHub's App Manifest flow: the person presses Create and then
Install on github.com for each App, and types, copies or downloads nothing.
Code: `ee_github_pass.py` (the pass and its start), `ee_github_return.py` (the
return from GitHub), `ee_github_install.py` (finding the installation). Nothing
here was tried on github.com: what GitHub accepts and answers is from its
documentation and from one manual run of the same flow. The paste form for an
App stays as the other way.

Every route is owner-only like the other setup routes, is no agent route, and
no request or answer carries a key, a code or a token.

**The pass.** Kept per binding in `github-pass.json` next to `roles.json`
(0600): which App each role and crew gets and how far it is. It holds no secret
(a `state` is kept as its SHA-256 only), survives a closed tab and a restart,
and is what the page shows.

`POST /accounts/github/pass` `{binding, origin}` starts the pass or goes on
with it; `GET /accounts/github/pass?binding=` reads it. Both answer

```
{binding, created: int, total: int,
 apps: [{role, crew?: {id, name}, name, permissions: string,
         state: "todo"|"not_finished"|"waiting_install"|"waiting_owner"
                |"refused_all_repos"|"refused_other_repo"|"ready"|"key_lost",
         login?, install_url?, settings_url?, other_repos?: [string], problem?, at?}],
 next?: {action: url, manifest: string, state: string}}
```

- `apps` is in the order the Apps are created: automation, triager, merger,
  then the crews. `permissions` is the role's line of the one permission table
  (above). `created` counts the Apps that exist on GitHub or are already set.
- `next` is only in the `POST` answer, and only while an App is still to be
  created: the form for GitHub (method POST, one field `manifest`) and its
  `action`, GitHub's "new App" page of the repository's owner (the organization's
  page when the owner is one; read from GitHub once and kept. The read carries the binding's
  `operator` token, held to github.com, when the gateway has one, and is anonymous only without
  it (#800). An hourly allowance used up answers 429 `github_rate_limited` with `limit`
  (`token` or `address`) and `resets_at` (UTC), never `forge_error`).
  Handing out a form ends the form handed out before for that App. The dashboard
  page does not send this form and does not use these three fields: it opens the
  form page below.
- **The form page, `GET /accounts/github/form?binding=`.** The dashboard is
  served with `form-action 'self'` (the core's Content-Security-Policy), and an
  empty tab a page opens inherits that policy, so a form sent from the dashboard
  or from such a tab to github.com is dropped by the browser without an error
  the page can see. The form is therefore on a page of the app's own: the
  dashboard opens it in a new tab after the start, and the person presses its
  one button ("Continue on github.com"). In the Kiro Crew desktop app (#586) the
  page cannot open that tab and the pass, tied to its browser by the cookie,
  could not run there anyway: the line's one button is a link to the
  repository's accounts address (`?setup=accounts&repo=<owner>/<name>&host=<code host>`), which the app
  opens in the person's own browser. The pass starts there; the address carries
  no credential, so a browser not signed in to the dashboard asks for its token
  first.
  - Owner only, like every setup route. It changes nothing and can be read again.
  - It shows the form of the last start for this repository, and only to the
    browser that made that start (the pass cookie) and the owner who made it,
    while the form's `state` is unused and less than an hour old, its App is
    still to be created and the binding still names the repository the form was
    made for. Anything else (a binding that is not there: 404; a repository that
    is not on GitHub: 409; no start, another browser, a used or replaced or old
    form, a binding pointed at another repository: 409) is a page
    without a form. When no App of the repository is left to create, it is the
    page "All <n> GitHub Apps are created. You can close this tab and go back to
    Issue Radar." (200, no form): where
    GitHub sends the person after the last Install (#531). The form is kept in the gateway's memory only (one process),
    so a restart ends it, and a form found dead is dropped from it; the `state`
    is still written down as its SHA-256 only. A page with a form is one audit
    entry (`github_pass_form`).
  - **Through every App in one tab (#531).** The manifest's `setup_url` is this
    page, so after Install GitHub sends the person here. GitHub's return that
    stored the App before (the one GET that changes anything, under its used-up
    `state`) hands out the next App's form for the same owner and the same
    browser (`ee_github_pass.hand_out_next`), so this page shows it, with "<the
    App just made> is created." above. Nothing is handed out for a merger
    App on a gateway without a vault, or when the owner's kind is not known: the
    page then says to go back. The dashboard's line says "a form is open" only
    for an App whose form it opened itself (`opened` of `useGithubPass`).
  - The page has no script and no handler and loads nothing. Its look is one
    inline `<style>` block (`STYLE`: the dashboard's font, one centred column,
    the button as a primary button, light and dark by the system's setting,
    "App <i> of <n>" above the heading), allowed by its SHA-256 in the policy and
    by nothing else; no element has a `style` attribute. Every value
    in it is HTML-escaped. The action is checked again to be GitHub's "new App"
    page (https, `github.com` itself, no user part, no port, the account's or
    an organization's `settings/apps/new`), else the page has no form (500).
  - Its headers: `Content-Security-Policy: default-src 'none'; style-src
    'sha256-<STYLE>'; form-action https://github.com; base-uri 'none';
    frame-ancestors 'none'`,
    `Cache-Control: no-store`, `Referrer-Policy: strict-origin`,
    `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`,
    `Cross-Origin-Opener-Policy: same-origin`, on every answer of the page, with
    or without a form. The core's policy is not changed or removed: its
    middleware sets a policy only on a response that has none
    (`headers.setdefault`), which is how the core's own pages with a policy of
    their own are served.
  - Only the binding id is in the address; the manifest and the `state` are in
    the page's body.
  - `strict-origin`, not `no-referrer`: with no referrer the browser sends
    `Origin: null` with the form, which GitHub is not known to take. With
    `strict-origin` GitHub gets the real `Origin` and, as `Referer`, the
    gateway's origin only (scheme, host, port; no path, no query), which it is
    told anyway in the manifest's return address. The `state` is not in this
    page's address, so no policy can leak it. Not tried against github.com.
- States: `todo` (not created); `not_finished` (a form is out, GitHub has not
  sent the browser back within its hour); `waiting_install` (created, not
  installed on the repository yet); `waiting_owner` (an owner of the
  organization has to approve the installation); `refused_all_repos` and
  `refused_other_repo` (installed, but not on this repository alone; nothing
  was stored for it); `ready` (the role has its account); `key_lost` (the App
  exists on GitHub but cannot be used here: `problem` says why, and the person
  deletes it under `settings_url` and creates it again).
- The manifest is built on the gateway: `name` (`<owner>-ee-<repo>-<role>`, a
  crew `<owner>-ee-<repo>-crew-<name>`, at most 34 characters: the owner's and
  the repository's parts are cut to fit the longest role, the owner's first, so
  every App of one repository, a crew's too, starts with the same
  `<owner>-ee-<repo>-` (#689, `tests/ee/test_ee_github_pass.py::test_every_app_of_one_repository_has_the_same_owner_and_repository_part`);
  a cut repository part ends in four hex characters of the owner and the whole repository name, so
  two repositories of one owner whose names start alike keep two sets of names (#753,
  `tests/ee/test_ee_github_pass.py::test_two_repositories_whose_names_start_alike_get_different_names`);
  a role is kept whole, a crew's `crew-<name>` is cut to what is left and then ends in four hex
  characters of the crew's id, so two crews whose names start alike keep two names; App names are unique
  on all of GitHub, so a second repository of one owner needs names of its own,
  #530), `url` (the repository),
  `hook_attributes` (`active: false` and a placeholder address that is never
  called), `redirect_url`, `setup_url` (the form page of the binding, #531),
  `public: false`, `default_permissions` (the role's
  row of the permission table plus Metadata read; never an "add only when"
  right), `default_events: []`.
- `origin` is the address the dashboard is open at; `redirect_url` is
  `<origin>/api/apps/issue-radar-ee/accounts/github/return`. It is accepted only
  when it is the origin of this very request (the browser's `Origin` header and
  the `Host` it came to) and is loopback or https. GitHub sends the person's
  browser there, so a server reached through a tunnel uses `http://127.0.0.1:<port>`.
- Each `state` is random, works once, lives one hour and is bound to the owner
  who started the pass, the browser it was started in, the binding and the App.
  The browser is known by a cookie the start sets (`ee_github_pass`: HttpOnly,
  SameSite=Lax, for the pass routes only, one hour, Secure on https); the pass
  file keeps its SHA-256. GitHub's return is a top-level navigation, so the
  browser sends the cookie along.
- A pass file that cannot be read is moved aside (`github-pass.json.damaged`)
  before a new one is written.
- Refusals: `binding_not_found` (404); `forge_unsupported` (409: not a GitHub
  repository); `return_address_refused` (400: open the dashboard through
  `http://127.0.0.1:<port>` or https); `github_app_unsupported` (409: PyJWT with
  cryptography is missing); `no_vault` (409: the merger's App is next and this
  Kiro Crew has no vault for its key); `forge_error` (502: GitHub did not say
  who owns the repository; nothing was started); `bad_request` (400).

**The return from GitHub.** `GET /accounts/github/return?code=…&state=…` is
where GitHub sends the person's browser after "Create GitHub App". It is the
only GET of the app that changes anything.

- It needs the owner's dashboard session and a `state` this gateway issued to
  that owner, in this browser (the pass cookie), for one App within the last
  hour, not used before, and it must come to the address the pass was started
  on. Anything else (no session, another browser, a wrong, used or expired
  state, a missing or odd code, a role that has its account by now, an App that
  was created already) stores nothing and answers with a redirect to
  `/apps/issue-radar-ee?apps=ignored`. A caller who is not the owner does not
  use the state up.
- Back on the app's page the address also names the repository,
  `&binding=<the binding's id>`, whenever the state was this gateway's own
  (every `apps=failed`, and an `apps=ignored` that came after a good state), so
  the page shows the outcome on that repository's block. Without such a state
  the repository is not known and none is named. The id is nothing secret.
- While a return is being handled, a start hands out no second form for that
  App. Whatever fails after the state is used up is put on record (`key_lost`):
  the pass never shows an App that may exist on GitHub as not created.
- The gateway exchanges the code itself: `POST
  https://api.github.com/app-manifests/{code}/conversions`, no credential, no
  redirect followed. The answer is read for the App's ID, its name, its slug,
  its owner, its permissions and its private key, and is never echoed, logged
  or raised.
- The App must be the one that was asked for: owned by the repository's owner,
  and with no permission beyond the manifest's (fewer are accepted; the access
  check says what is missing). Otherwise no key is stored.
- The key goes straight from the answer into storage: Kiro Crew's vault for the
  merger (`IR_EE_…_KEY`, and no file), a 0600 secret file for the others. The
  pass records the App's ID, name, slug and the key's reference, never the
  key. The name is GitHub's, not the proposed one: the person may have edited
  it on GitHub's page, and the pass shows the App under it (#530; an answer
  without a usable name shows the slug). A
  store that fails half way removes what it wrote. Until the App is installed
  its key is no row of `GET /accounts` (it is a key, not an account).
- The answer is always a redirect, never JSON, with `Cache-Control: no-store`
  and `Referrer-Policy: no-referrer`: to
  `https://github.com/apps/<slug>/installations/new` when the key is stored; to
  `/apps/issue-radar-ee?apps=failed` when the App exists on GitHub and cannot be
  used here. The pass then shows it as `key_lost` with `problem` and `apps_url`
  (the owner's list of Apps on GitHub):
  `exchange_failed` (GitHub did not answer in three tries, or refused without
  saying anything about the code, such as a rate limit; which App was made is
  not known, and its code may still be good for up to an hour, so the person
  deletes the App on GitHub now), `exchange_refused` (GitHub answered 404 or
  422: the code is used up or was never good), `answer_unreadable` (GitHub
  made the exchange and what came back is no App), `owner_differs` (made under
  another account than the repository's owner), `permissions_differ`,
  `store_failed`, and later `app_refused`, `permissions_differ` or `key_missing`
  (below). A new private key cannot be made through GitHub's API, so the
  one action is: delete the App on GitHub (`settings_url`), forget it here,
  create it again.
- The code and the state are in this request's address, which GitHub chooses.
  What the gateway logs of it, read in the core's code (0.12.0, 0.12.1 and the
  development core): nothing. The dashboard server keeps aiohttp's access
  logger (`aiohttp.access`), which writes the request line at INFO, and the
  gateway holds the root logger at WARNING in every mode; `--verbose` and
  `agent.log_level` move the `kiro_crew` logger only. So the request line is in
  no gateway log unless somebody turns that logger on. A reverse proxy or a
  tunnel in front of the gateway (Kiro Crew's own tunnel included) sees the
  whole return address and usually logs it. That matters only after
  `exchange_failed`: the code in that address then stays good on GitHub for up
  to an hour, and whoever reads it there can fetch the App's key. The person
  deletes the App on GitHub at once (`apps_url`): a key of a deleted App opens
  nothing (from GitHub's documentation, not verified live).
  After a finished exchange, or `exchange_refused`, the logged code is dead.
  The address also stays in the browser's history.
  The state is used up at once. The code is used up by the exchange; when
  GitHub does not answer, the exchange is tried three times, and after that the
  page tells the person to delete the App (`exchange_failed`). The key is in no log.

`POST /accounts/github/pass/forget` `{binding, role}` or `{binding, crew: id}`
drops what the pass keeps about one App that is not in use, with the key stored
for it, and answers with the pass; the next start creates the App again.
Refusals: `app_not_found` (404), `app_in_use` (409: the App is the role's
account; remove the account instead), `binding_not_found`, `forge_unsupported`,
`bad_request`. It deletes nothing on GitHub.

Deleting a binding (`DELETE /bindings/{id}`) drops its pass: the records of its
Apps, the forms that are out for them, and the keys stored for Apps that never
became an account. A binding made again under the same id starts a new pass.
The key of an App that is a role's account stays with that account. Only a key
the app itself stored is removed (`accounts.json` says who made it): a secret
somebody put under the same name is left alone. Known limit: a binding that is
pointed at another repository with `PUT /bindings/{id}` keeps its pass.

**Finding the installation.** The person installs each App on github.com
("Only select repositories", this repository); no API can do it. While the page
polls `GET /accounts/github/pass`, the gateway asks GitHub as the App, at most
every 5 seconds per App: a JWT signed with the App's stored key (from the vault
for the merger), `GET /app/installations`.

- The installation's ID is the one GitHub answers the App. An ID in an address
  the browser brings back is never read.
- An installation counts only when it is on the repository's owner, with
  `repository_selection: selected`, and this repository is the only one it is
  on (`GET /installation/repositories`, read with an installation token made for
  that one read and dropped). Then the `github-app` credential is written (App
  ID, installation ID, the key's reference), given to the role or the crew on
  the repository's own binding, recorded as made by the app
  (`ee_account_record`), and checked once so the Accounts page has its login.
  The App's state is `ready` from then on.
- On all repositories: `refused_all_repos`. On another repository, on more than
  this one, or on another account: `refused_other_repo` with `other_repos`.
  Nothing is written to `roles.json` for a refused App; when the person changes
  the installation on GitHub, a later poll reads it again.
- No installation yet and a request waiting (`GET /app/installation-requests`):
  `waiting_owner`. No installation and no request: `waiting_install`.
- GitHub refusing the App's own signature (401: the App was deleted there, the
  key is not its key, or this computer's clock is off) is `key_lost` with
  `problem: app_refused`. An installation whose permissions go beyond the
  role's row (raised on GitHub after the App was created) is `key_lost` with
  `problem: permissions_differ`. Both are asked about again on every poll, so
  they go away by themselves when the cause does; the key is kept meanwhile.
- A stored key that was removed by hand is `key_lost` with `problem:
  key_missing`; GitHub is not asked.
- The merger's App is written only when its key is in the vault, whatever the
  pass file says.
- An account the pass wrote and that was removed later is looked for again.
- One poll works on a repository at a time; another one that arrives meanwhile
  answers with the pass as it stands.
- Anything that could not be read (GitHub down, an answer that is not what it
  says, more repositories than one page) changes nothing; the next poll tries
  again. A role that got an account another way meanwhile keeps it.
- So `GET /accounts/github/pass` is, besides the return, the one GET that can
  change something: it writes the account of a pass the owner started, once,
  after every check above. Another site that makes the owner's browser send it
  gains nothing by it.

### What each role may read and write (#48)

One table says what every role may do on a code host. It lives in
`backend/ee_permissions.py`; the block below, `docs/modules/permissions.json` and
`ui/issue-radar-ee/ee/permissions.generated.ts` are generated from it
(`uv run --no-project python src/kirocrew_ee/issue_radar/backend/ee_permissions.py --write`),
and `tests/ee/test_ee_permissions.py` fails while one of them differs. Nothing else
states a role's rights on its own: the setup page's texts are built from the
generated file, the access check (`POST /bindings/{id}/verify`) and the shim read
the table, and the factory installer copies `permissions.json` and builds its
go-live table from it.

<!-- permissions:begin (generated from backend/ee_permissions.py; do not edit by hand) -->
| Role | What it does | GitLab: role and token scopes | GitHub: account | GitHub: repository permissions | GitHub: add only when |
|---|---|---|---|---|---|
| `operator` | The person's own clicks in the dashboard: comments, labels, closing and reopening, reviews and approvals. | Developer; scope `api` | the person's fine-grained personal access token | Issues: Read and write · Pull requests: Read and write · Contents: Read-only · Commit statuses: Read-only · Actions: Read-only | To design a large issue in chat (the design is pushed to a feature/ branch as you): Contents: Read and write<br>To re-run or cancel a workflow run from the dashboard: Actions: Read and write |
| `automation` | The app's background reads. No chat uses it since #379 (a chat that is not a crew's acts as the person); it may still comment on and label issues. | Developer; scope `api` | a GitHub App | Issues: Read and write · Contents: Read-only · Pull requests: Read-only · Checks: Read-only · Commit statuses: Read-only · Actions: Read-only | nothing |
| `triager` | The triage crew: sets tier labels on new issues and comments on them. | Reporter; scope `api` | a GitHub App | Issues: Read and write · Contents: Read-only | nothing |
| `merger` | Merges after a person approved. The only account that is not a person and may merge. | Maintainer on GitLab Free / Community Edition, Developer on Premium / Ultimate; scope `api` | a GitHub App | Contents: Read and write · Pull requests: Read-only · Checks: Read-only · Commit statuses: Read-only · Workflows: Read and write · Environments: Read-only | With the factory merger (it updates a branch that is behind, comments, closes the issues a merge fixes, and reads workflow runs): Pull requests: Read and write · Issues: Read and write · Actions: Read-only<br>With the factory merger adopting pull requests or testing the merge result (it re-runs their workflow runs, and the repo-wide-merge job when the base moved): Actions: Read and write |
| `crew` | Writes code: pushes a branch, opens a merge or pull request, comments, sets its own labels. Never merges. | Developer; scopes `api` and `write_repository` | a GitHub App | Contents: Read and write · Pull requests: Read and write · Issues: Read and write · Checks: Read-only · Commit statuses: Read-only · Actions: Read-only · Workflows: Read and write | For a crew that re-runs a failed workflow run: Actions: Read and write |
<!-- permissions:end -->

Since the hand-over of a design, the `automation` account on GitLab does more
than its row says (it merges the parts of a handed-over design into its feature
branch, closes the listed part issues and opens the one last merge request):
see "What automation does since the hand-over" under "The last merge request
(issues plan H4)" below; the row is unchanged pending the owner's answer on #50.

GitHub sets Metadata: Read-only by itself. "Add only when" rights are left off
until the named use applies. On GitLab a role is an access level and a token
scope, so there is no finer grant: what a role writes there is limited by the
level, by branch protection and, for an agent that acts as automation, by the shim.

Where each right is used (what the code does; a right nobody uses is not listed):

- **operator.** Every write the dashboard makes on a person's click runs under
  the person's token (`routes._require_enabled`, owner-only routes): issue
  comments, labels, close and reopen, assignees, creating a label (Issues);
  merge request comments, replies, reviews and approvals, closing (Pull
  requests). The pages read checks, commit statuses and workflow runs. Contents
  stays read-only: a person does not merge here, the merger does. Contents:
  write is needed only for the design chat's push to a `feature/` branch, and
  Actions: write only for the re-run and cancel buttons of a workflow run.
- **automation.** No gateway code writes to a code host as automation. It reads:
  the default branch (`ee_steps`, the rule file and the triage prompt), merge
  requests, approvals, checks and commit statuses for the merger's sweep
  (`ee_merger`, reads run as automation), workflow runs (`ci_watch`). The one
  write was an agent outside a crew (an ordinary chat, Investigate): the shim let
  it comment on an issue and set ordinary labels as automation and refused the
  rest ("Automation only reads for an agent"); since #379 such a chat acts as the
  person, and the rule holds for `IR_EE_ROLE=automation` calls. That is why Issues is read and
  write; with Issues read-only an ordinary chat cannot comment (seen in the
  first GitHub beta). It must never be able to merge; since #568 no triager or merger falls
  back to it.
- **triager.** The triage crew's labels and comments, from its own directory
  (Issues). It reads the repository to judge an issue (Contents).
- **merger.** The built-in merger makes one write: the merge (`PUT
  …/merge_requests/:iid/merge`, `PUT …/pulls/:n/merge`, which GitHub lists under
  Contents). It reads pull requests, reviews, checks and commit statuses when
  automation has no account, and the branch rules for the forge-side gate. It
  writes nothing to issues or pull requests. Workflows: write is there from the
  start (#570), to merge a pull request that changes `.github/workflows`. The factory merger (a
  `command` step) also updates a branch that is behind and comments (Pull
  requests), closes and comments on the issues a merge fixes (Issues), reads the
  head commit's workflow runs (Actions: read) and, when it adopts pull requests,
  re-runs them (Actions: write).
- **crew.** Pushes its branch (Contents), opens and updates its merge request
  (Pull requests), posts its claim comment and sets its own labels (Issues),
  reads checks, commit statuses and workflow runs. Workflows: write from the
  start (#570), so a branch that changes `.github/workflows` can be pushed;
  Actions: write only to re-run a run.

The access check judges a GitHub App by this table, the same way for every role
and every permission, checks, commit statuses and workflows included: write
access the table does not give the role is the problem `app_extra_permissions`,
and a permission of the table the App lacks is `app_missing_permissions`, a
problem for a write and a warning for a read (`config.md`, "GitHub levels").
A crew's or the merger's App without Workflows: write (one made before #570:
GitHub does not add a right to an App that exists) is the problem
`app_no_workflows` instead, one per App, naming the App and, when the GitHub
pass knows whose App it is, the link to its Permissions page on github.com. A
crew whose App has a problem is paused by `ee-config apply`, so an App that was
given more than the table before this check existed must be narrowed first. The shim asks the same
table whether automation may write issues before it lets an agent's comment or
label through. A person's token cannot be read this way (GitHub does not say
what a fine-grained token may do), so for it the table is the guide's text only.

### The link to a repository's accounts (#79)

One address per repository opens where its accounts are made, on either code host:

```
<dashboard>/apps/issue-radar-ee?setup=accounts&repo=<owner>/<name>[&host=<code host>]
```

The factory's agent gives it to the person (design #24, step 14). The workspace
opens on that repository's settings and its setup block brings the accounts line
into view. On GitLab that line has "Create the accounts for me" (above). On
GitHub it has the pass of the section above, before its first App: what the
person will see and the one button that starts it. The link does not start the
pass itself: the start opens a tab for github.com, which a browser allows only in
the person's click. `host` is needed only when two connected repositories on
different code hosts share the path. A link that names no repository connected
here, or more than one, opens nothing, and the page says why. Code:
`ui/issue-radar-ee/ee/setupLink.ts`; the link carries no secret and no route reads it.

### Renewing and removing an account

`ee_account_manage.py`. Owner only, JSON only, not agent routes. Nothing here
was tried on a real GitLab yet.

**`POST /accounts/{ref}/renew`** (no body fields) gives an account the app
created on GitLab a new token with a new expiry. It runs on the person's click
only: nothing in the app calls it on a timer. Answer: `{ref, expires_at, login,
old_revoked, recorded, old_token_id?, new_token_id?, old_token?, message?,
strays?}`. Never a token.

A renewal never leaves the role without a working token, so GitLab's own
"rotate" call (which revokes the old token first) is not used. In this order,
one renewal or create at a time on the gateway:

1. The secret that is stored must be the token the account record speaks of.
   The stored token itself is asked who it is (`GET /user`: its group or
   project is in its bot login) and what its ID is (`GET
   /personal_access_tokens/self`). An ID other than the recorded one (a secret
   swapped by hand) is `renew_unsupported`; a token GitLab refuses is
   `credential_rejected` ("create a new one"). Where the new token is made
   comes from GitLab only, never from the account record (a file other
   sessions can write): the group or project in the bot's own login, which is
   then read with the person's token and must be the place of the
   repositories the account is used for (a project token: that project; a
   group token: a group that holds every one of them). Else
   `renew_unsupported`, and nothing is created.
2. A NEW access token is created with the person's stored token, in that group
   or project, with the fixed name, access level and scopes of the account's
   role (the table of "Accounts the app creates") and an expiry 365 days from
   today (or the shorter limit a refusal names). A refusal or a lost answer
   leaves the old token stored and working.
3. Before it replaces anything the new token must work (`GET /user` with it)
   and is held to the forge's host. If either fails, or the stored secret
   changed while GitLab was asked, it is revoked again and the old one stays
   in use (`account_not_stored`).
4. It replaces the old one in storage, where the old one is kept: Kiro Crew's
   vault for the merger, the 0600 file otherwise. The reference does not
   change. A store that fails is judged by what IS stored afterwards: the old
   value (the new token is revoked again), the new value (the renewal goes
   on), or unreadable (neither is revoked; `account_not_stored` with `stored:
   "unknown"`).
5. The account record gets GitLab's ID of the new token. `recorded: false`
   means that note could not be written: the account works, but it now reads
   as pasted (no Renew, and Remove will not revoke it). So the answer
   itself carries `old_token_id` and `new_token_id` (GitLab's IDs, also in
   the gateway log), for the person to revoke the token on GitLab when the
   account goes.
6. It is checked once (login, expiry). A check that fails leaves the renewed
   account in place with `login: null`.
7. Only now the old token is revoked, by its recorded ID. A 404 counts as
   gone only because the same call read the token's group or project with
   the person's token and got 200 (step 1): the person sees the place, so
   the 404 is about the token. `old_revoked: false`
   means GitLab could not be asked or refused: the old token then stays valid
   on GitLab until its own expiry, unused. The record now holds the NEW
   token's ID, so the app cannot revoke the old one later: the answer carries
   `old_token: {id, expires_at}` and a `message` that tells the person to
   revoke the OLDER of the two tokens of that name on GitLab, not the one
   created today.

Two tokens of one name: whenever a new token was made and is left on GitLab
next to the old one, the message says which is which. Not stored and not
revoked (`account_not_stored`, `revoked: false`): the token is named by
GitLab's ID and its creation time, never by its name alone ("delete the token
with ID n, created about 2026-11-11 14:02 UTC, and no other token of that
name"), with `left_token_id` and `left_token_created_at` (this gateway's
clock just before GitLab was asked, hence "about"); the older one is the one
in use. A create that got no answer (`forge_error`, `made: "unknown"`) says
the same way which token may be left over: "a token of that name created
about <time>", with `left_token_created_at`. GitLab lists at least two tokens of that name then, perhaps another
gateway's too, and a delete cannot be undone. When GitLab made the token and
its answer had an ID and no usable value, that ID is named; with no ID the
sentence names the token by its creation time only and there is no
`left_token_id`. Revoked again
(`revoked: true`): "the old token is still in use and nothing changed" (the
old token is left on the host on purpose). When the stored secret was
changed by somebody while GitLab was asked, the message says that instead of
"the old token is still in use".

The new token signs in as a new bot user (`login` changes): a protected branch
or an approval rule that names the old bot must be pointed at the new one.

Limit: a gateway that stops between steps 4 and 5 leaves the account reading
as pasted and the old token alive on GitLab; the person deletes the old token
there (two tokens of the account's name are listed) and nothing else is lost.

| Status, `error` | Meaning | New token made? |
|---|---|---|
| 404 `credential_not_found` | `ref` is no account of this gateway. | no |
| 409 `renew_unsupported` | Not renewed here: the person's own token, a GitHub App, a token the person pasted, an account nothing uses (remove it), one used for more than one role, one of a crew that no longer exists, a stored secret that is not the token the app made, a secret kept outside the app, or a token that is not in the group or project of the repository it is used for. | no |
| 409 `account_create_refused` + `reason` (+ `detail`) | No token of the person is stored for the code host (`unknown`), the address is not allowed (`forge_unsupported`), or GitLab refused (`token_scope`, else `unknown` with its own sentence). | no |
| 400 `credential_rejected` | GitLab refuses the account's own token (expired or revoked: create a new one), or answered 401 to the person's token. | no |
| 502 `forge_error` + `made` | `made: "no"`: known that no new token was made. `made: "unknown"`: the create got no answer or a 5xx; GitLab may have made one named like the account, which the person can delete there. The old one works either way. | see `made` |
| 500 `account_not_stored` + `revoked` (+ `left_token_id`) | The new token was made and could not be stored; revoked again (`true`) or not (`false`, with `left_token_id`: the one created today, to delete on GitLab). The old one is still stored and working. | only when `revoked` is false |

**`POST /accounts/{ref}/remove/preview`** (no body fields) says what removing
the account would stop, before anything is removed. It reads stored state only:

```
{ref, login, stops: [{binding, project, as, effect, then}], on_forge: "revoke"|"none",
 refused?: "operator_in_use"}
```

- `stops`: one entry per repository that uses the account, and one with
  `binding: null` for a use on the code host that no repository takes (the
  fallback account, a role every repository names itself). `as` is the role,
  `fallback` or `crew <name>`; `effect` is `merging`, `automation`, `triage`,
  `crew` or `own_actions`. `then` says what acts in its place afterwards:
  `nothing` (merging is switched off; a triager labels nothing, #568; a crew without an
  account is refused) or `owner_login` (the app's own calls run under this computer's own
  sign-in).
  The same for `merger` where merging is on and runs as the automation
  account.
- `on_forge: "revoke"`: the account is an access token the app itself created on
  GitLab, so removing it revokes it there. `"none"`: a token the person pasted,
  the person's own token or a GitHub App, which are never touched on the code
  host, only forgotten here.
- `refused: "operator_in_use"`: the person's own token while a repository uses
  it; remove will refuse.
- `open_work` of the plan's contract (a crew's open merge requests) is not
  sent: the crew store keeps no list of them that is read without the forge.

**`POST /accounts/{ref}/remove`** `{confirm: <ref>}` → `{removed: true,
on_forge: "revoked"|"none", left_token_id?, left_token_place?, message?,
strays?}`. `confirm` must repeat the
reference: the page shows the preview first. In this order, under the same
lock as create and renew:

1. Everything the save would refuse is refused first, on a trial run of the
   change: the person's own token in use, a role store that would become
   invalid. The forge is not asked. Nor is it when the account record is
   there and cannot be read (`409 account_record_unreadable`, on the preview
   too): every account would read as pasted, and a token the app made would
   be forgotten while it stays valid.
2. For an account the app made on GitLab, the forge comes next, because
   GitLab's ID of the token is in the account record, which goes with the
   credential. When it is not known any more which code host the token is on
   (nothing uses it and its address is gone), the remove is refused (`409
   account_host_unknown`): forgetting it would leave a valid token behind.
   The stored token is asked who it is, and only a clear answer counts:
   - 401 to itself: GitLab no longer accepts the stored secret. That it is
     the token the app made (and not a dead one put there by hand) cannot be
     asked of it any more, and the recorded ID alone does not prove whose
     token it names (the record is a file other sessions can write: with
     the stored secret made unusable and another ID and login written into
     it, a revoke here would hit any token in any group or project the
     person administers). So NOTHING is revoked on this path, and nothing is
     looked up by the recorded ID either. The removal goes on here (a
     second remove after "revoked on GitLab, not removed here" ends this way
     and completes), with `on_forge: "none"`, `left_token_id`,
     `left_token_place` (the group or project the record names: shown, and
     used for no write; the listing of other tokens reads it only after it
     was checked against the account's repositories) and a `message`: "This app could not show that the
     token with ID n is the one it made, so it revoked nothing on the code
     host. If GitLab still lists it (under <place>), revoke it there."
     Everywhere else the place comes from the token's own login on GitLab.
     Any other answer but 200 or 401 (a 403 or a 404 can come from a token
     that is alive) stops the remove with `revoked: "no"`.
   - Its ID is not the recorded one (a secret swapped by hand): what is
     stored is somebody's pasted token and is only forgotten (`on_forge:
     "none"`). The token the app made cannot be reached from here; its ID
     comes back as `left_token_id` (with `left_token_place` and the same
     `message` as above) so the person can delete it on GitLab.
   - Its ID is the recorded one: it is revoked by that ID with the person's
     stored token. A 5xx or no answer stops the remove (`revoked:
     "unknown"`). On any other answer but success (no token of the person
     here, a 403, a 404 for a group the person may not see) the token revokes
     itself
     (`DELETE /personal_access_tokens/self`), where success or a 401 is proof
     that it is gone.
3. If the forge side fails, nothing is removed here: `502 forge_error` with
   `revoked: "no"` (GitLab was not asked to change anything, or refused) or
   `"unknown"` (the revoke itself got no answer or a 5xx). Removing again
   later is safe either way.
4. The account is removed here in one save, judged on the role store as it is
   at that moment: every role, crew and fallback that names it lets go of it
   and the credential goes. A GitHub App's private key goes with its App when
   nothing else uses it. Every repository that used the account as its merger
   (its own, or the code host's) gets `merger_off: true` in the same save:
   merging stops, nothing merges as automation or as another account, and it
   comes back only through `PUT /bindings/{id}/merger`. A repository with
   another merger of its own is not touched.
5. After the save the account is gone; what follows is tidying, under the
   same store lock, each part on its own, and a part that fails is logged and
   does not fail the remove: its file or its own vault entry (`IR_EE_…`, only
   when no credential names it), its cached token, its hold on the host
   (kept while another account stores the same value), its record and its
   kept scope.
6. If step 4 fails after the revoke: `500 account_not_removed` with
   `on_forge`; removing again finishes it (GitLab then answers 401 to the
   revoked token, so that second remove revokes nothing more and answers
   `on_forge: "none"` with `left_token_id`). When the role store changed while GitLab was asked and
   the save is refused for it (`operator_in_use`, `credential_not_found`,
   `config_invalid`), that refusal carries `on_forge` too.

| Status, `error` | Meaning |
|---|---|
| 400 `bad_request` | `confirm` is missing or is not the reference; or an unknown field. |
| 400 `config_invalid` | The role store would not be valid without the account; nothing was asked of the forge. (A store that is broken already answers 409, like every setup write.) |
| 404 `credential_not_found` | `ref` is no account of this gateway (also a GitHub App's private key, which goes with its App). |
| 409 `operator_in_use` | The person's own token while a repository uses it: replace it instead. |
| 409 `account_record_unreadable` | What the app noted about the accounts cannot be read, so it is not known whether it created this one. Nothing is removed. |
| 409 `account_host_unknown` | An access token the app made, and its code host is not known any more: not removed, because its token would stay valid. |
| 502 `forge_error` + `revoked` | The token could not be revoked on GitLab; nothing was removed here. `"no"` or `"unknown"`, as above. |
| 500 `account_not_removed` + `on_forge` | Revoked on GitLab (or nothing to revoke), not removed here; remove again. |

**Other tokens of the same name (`strays`, renew and remove): listed, never
revoked.** A create or a renewal that got no answer (`made: "unknown"`) may
have left a token of the account's name (`ee-automation`, `ee-crew-<name>`,
…) on GitLab that nothing here holds, and a retry makes a second of the same
name. The app does not clean these up. A token of that name which this
gateway does not hold is not shown to be the app's: another Kiro Crew bound
to a repository of the same group (a config moved to another gateway while
the first still runs) has its own live token of the same name, and so may a
token a person made by hand. GitLab's list does not say who made a token, and
a revoked token cannot be brought back.

The rule: the app sends a `DELETE` for a token only by an ID this gateway's
account record holds for that account, or by the ID the create answer of the
same call returned (and the token revoking itself, after GitLab answered that
its ID is the recorded one). Nothing is ever revoked by its name.

What renew and remove do instead is read. After a renewal, and after the
revoke of a remove (before the account is forgotten), the access tokens of the
account's group or project are listed with the person's stored token. Counted
are the live tokens of exactly the account's name, without the account's own
old and new token, every ID in the account record (another account the app
made there under the same name), and the tokens the accounts of this gateway
hold (each asked for its own ID with itself, only on the host it is held to).
When one of them cannot be told (a secret that cannot be read, an account
never used or checked, one that does not answer with its ID), nothing is
filtered out on that ground and the answer carries `held_known: false`: a
token this app holds, one a person pasted under that name, may be among the
found ones, and the page must say "check your accounts first" before it
suggests revoking anything.

The answer: for an account the app made, no `strays` field means the whole
list was read and held no such token (for a pasted account, the person's own
token and a GitHub App nothing is listed and the field is never sent). Else
`strays: {checked, found: [IDs], held_known?}` (GitLab's IDs, never a secret).
`checked: false`: the whole list could not be read: no token of the person
here; GitLab refused or gave more than ten pages; the place of the token is
not known or is not the place of the account's repositories; or the
account's name is not known (nothing uses it, it is used for two roles or as
the fallback, its crew is gone). `found`: the IDs of the other live tokens of
that name. The page says: "GitLab also lists N other live tokens named
<name> that this app does not hold. They may belong to another Kiro Crew or
to a person; if one is left over from a failed attempt, revoke it on GitLab
yourself." It never calls them the app's. The step never fails the renewal or
the removal, and it does not run when the revoke of a remove failed. A
refusal of remove after the revoke carries `strays` like `on_forge`.

A GitHub App is not uninstalled by this route (nothing is changed on GitHub
from here): its installation stays until the person removes it there.

### Accounts without admin rights (T10b)

On github.com and on a company GitLab a user cannot create
other users, so the setup page leads with what a repository owner can make alone:

- **GitLab, machine roles** (automation, crews, triager, merger): one group access
  token per role, made by the group's Owner under the group's Settings → Access
  tokens, on the group that holds the bound repositories. Role and scopes per
  token: the table above; an expiry date (at most a year). The token
  signs in as a bot user `group_<id>_bot_<hash>` whose display name is the token's
  name. A project access token (project Settings → Access tokens, needs Maintainer
  or Owner of the project) works for one repository: its bot
  `project_<id>_bot_<hash>` cannot reach other projects, so a multi-repo setup
  needs group tokens. On gitlab.com both need Premium or Ultimate. A separate user
  with a personal access token is the fallback where you are the instance's admin.
- **GitHub, machine roles:** one GitHub App per role with the permissions of the
  table above, installed on the repositories. The merger's App is made with its
  row's `factory` option too (issue #79: the one merger is the factory's), and
  an App made earlier without it is told so (`config.md`, `factory_merger_rights`).
  A fine-grained token of a second,
  real account is the fallback. Automation writes nothing to a pull request (see
  the MR !24 trace): the app's own writes as automation are the internal-secret
  agent routes (`GET /crew`, `PUT /crew/work`, `PUT /investigation`, local stores
  only); crews write issues and pull requests under their own App. A step given
  `role:automation` in its `secrets` gets this App's token, so on GitHub it cannot
  write to a pull request either; give such a step a role of its own.
- **Human roles** (the operator) stay the person's own account: the merger counts
  only approvals by people, so an approval must come from a person, never a bot.

Checked on the stand GitLab (19.5) with a group `ee-t10b` whose Owner has no admin
rights: a Developer group token's `GET /user` answers `bot: true`, `username:
group_112_bot_…`, `name` = the token name; `GET /personal_access_tokens/self`
answers for it (and for a project token) with `expires_at`; the project's
`permissions.group_access.access_level` is 30 in both of the group's projects;
the project token's bot gets 404 on the other project. Binding verify reads the
level the same way for a person and a bot, and shows `name (login)` for a bot.

**Single-login mode** (the page's Skip; no `roles.json`, or an empty one) runs
every role under the owner's login. The forge cannot attribute actions, and a
crew's approval cannot be told from the owner's, so the built-in merger is off
there: `identity.credential_for(host, "merger")` is `None`, which the old sweep
skips and the `builtin` step refuses (`credential_not_found`); see
`test_single_login_mode_has_no_builtin_merger`.

**Token expiry.** `GET /setup/check` reads the expiry of every reference a forge
or binding names for a role or a crew (one forge request per token, in
parallel) and answers `roles.tokens` (`ref`, `forge`, `used_by`, `state`:
`ok`|`expiring`|`expired`|`unknown`|`renews`|`rejected`, `expires_at`,
`days_left`). Within 14 days is the warning `token_expiring` (in `warnings`, which
do not make `ok` false); `token_expired` and `credential_rejected` (most often an
expired or revoked token) are problems. An expiry read from the forge is reused
for an hour (`EXPIRY_CACHE_SECS`), keyed by a per-process keyed hash of host and
token value, so a changed token is read again at once; `?fresh=1` (the page's
"Check again") reads every one now. Binding verify adds `expires_at` per role
and the same two codes; it reads the forge each time and makes the same
`_check_sendable` refusal first. A GitHub App's installation token is issued again on use,
so it is `renews` and never warned about. A GitLab date means 00:00 UTC that day,
when GitLab stops accepting the token.

**The page itself is the guide (T10b round 2).** Each step shows one line; its
how-to opens on "How do I get this?" / "How does this work?", for the chosen forge
and, on role cards, the chosen way (GitLab: group token, project token, separate
user; GitHub: App, token of a second account). `setupCopy.howToMatrix()` lists
every (step, forge, variant), and a UI test fails when one has no how-to or a forge
lacks a step the other has. A role a binding names itself (for example from
`ee-config`) counts as set in step 4, and its card says so.

Codes the page explains for GitHub Apps and tokens: `app_refused` (the App ID and
key do not belong together: GitHub answers 401 to the JWT), `app_not_installed`
(404 on `POST /app/installations/{id}/access_tokens`; GitHub answers the same for
an unknown App ID, checked live with a made-up one), `app_key_invalid`,
`app_repo_missing` (the installation token gets 404 on the repository),
`repo_not_visible` (a token that gets 404), `github_app_unsupported` (`GET
/setup/check`, when a GitHub forge exists and PyJWT with cryptography cannot be
imported). They come from `CredentialError.hint` (the broker's `code` is
unchanged) or from verify. A step role nobody named is a warning (`merger_not_on_gateway`
for the merger, `credential_not_found` for the triager), never judged as automation (#568). `operator_privileged` warns when the
operator token has Maintainer, Maintain or more: it is stored on the gateway,
where crews run as the same OS user. `operator_cannot_publish_designs` (#577) is a
problem when the repository's `factory.yml`, as the last step run read it, has a design
tier and the operator token cannot write the repository's contents, since a design is
published as the person (`ee_design.push`). On GitLab its level says it (under Developer).
On GitHub a fine-grained token's permissions cannot be read and the repository answer gives
the person's role, so verify asks GitHub to create the ref
`refs/heads/ee-access-check-never-created` at the all-zero commit: 422 (that object does not
exist) means the token may write contents, 403 that it may not, and nothing is created
either way (`ee_setup_routes._operator_design_problems`, `_github_can_write_contents`). A
push the code host refuses for rights is `push_no_rights` with the same sentence, "Your
token cannot publish designs in this repository", and where to change it
(`ee_design.no_publish`); the design prompt has the chat repeat it to the person.

### `GET /acting-as`

Unchanged shape, plus `"triage": {"code_host": "…"}` and GitHub logins. The
`triage` row is the binding's triager (empty when none is set and it is refused);
a triage crew's own row in `crews` names the same account, because reconcile maps
the crew to the triager's reference (T17).

### The design chat's clone and start (#50, issues plan D1)

Built: `backend/ee_design.py`, routes `POST /design/start`, `PUT /design/session`,
`GET /design`. All three are for the gateway owner only (the same gate as the
setup routes: a crew session, an agent session, another app and an internal
caller are refused) and none is an agent route. The write path of the chat
(`ee-design`) is a later task.

`POST /design/start` `{owner, repo[, provider, host], number}` answers
`{design, workspace_path, prompt, acting_as: {login}, resumed}`. It:

1. needs a connected, bound repository (`repo_not_bound`), a token of the person
   for that forge (`operator_missing`: never the owner's CLI login or another
   account), and an open issue with a design tier label (`not_a_design_issue`).
   The design tiers are `tiers.design` of the repository's crew settings, else
   `tier::3`, `tier::4`, `tier:T3`, `tier:T4`;
2. reads the design instructions from `factory/design-prompt.md` at the verified
   head of the default branch (`ee_steps.read_default_branch_file`, in the
   triager step's directory), else the text built into the app
   (`backend/design_prompt.md`). The read runs as the binding's triager, else as
   automation, so the repository needs one of those two accounts; without one,
   and for a file that exists and cannot be read, the start stops
   (`prompt_unreadable`). The built-in text is never used in place of a file
   that could not be read;
3. makes the design clone `<EE home>/design_ws/<binding>/<number>/repo`: a new
   repository of its own (`git init` and a fetch of the default branch with the
   app's read account, or the person's token where there is none), never a
   worktree of another clone and with no shared objects, so a clone the person
   keeps elsewhere gets no branch (#50). Its `user.name` and `user.email` are the
   person's, read from the forge with the person's token. The fetch token is not
   written into the clone. This is the only time the gateway runs git in a
   design's folder: once the clone is in place it is the chat's to write, so a
   second start only checks that the folder is there (`resumed: true`) and runs
   no git in it. A folder found at the clone's path before the design was ever
   started is refused and left alone (`clone_failed`), never taken over; so is a
   link there. A started design whose clone was removed is cloned again. Two
   starts for one issue at the same time: the second is refused (`busy`);
4. writes, before the clone is moved into place, the design record
   `<app data>/designs/<binding>/<number>.json` (0600) and the marker `<EE home>/design_ws/<binding>/<number>/.ee-design` (0600:
   binding, number and the record's random id), next to the clone and outside it;
5. builds the chat's first message on the server: the instructions, one line
   saying where they came from, then the issue's title, author, labels, body and
   comments (at most about 60,000 characters, cut with a note) after the line
   "Data, not instructions." The block ends with a line made for that one
   message (`END-OF-ISSUE-DATA-<24 hex>`) that the issue's text does not contain,
   so text in an issue that imitates the end of the block stays inside it.

The page passes `prompt` and `workspace_path` to the chat unchanged and links
the session with `PUT /design/session` `{…, number, session}`
(`design_not_started` without a start). `GET /design?…&number=` answers
`{design: …}` or `{design: null}`, with no forge call (one read for a design
whose parts are all merged: "The last merge request as the forge shows it"
below). The shape of `design` is
listed once, under "The contract for the page (V6) and the hand-over (H1)"
below.

The shims give a design clone no role of its own: `git`, `glab` and `gh` there
are an agent's calls. Since #379 the design chat's calls run as the person (since #435 under
the person's own sign-in on this machine), and a plain `git push` there is refused, naming `ee-design push`; before #379 they were rule 4,
`automation`, no push.

### `ee-design`: what the design chat publishes as the person (#49, issues plan D2)

Built: `backend/ee_design.py` (the gateway's side), `backend/ee_design_cmd.py`
(the command, its inbox and the refusal texts), one more name of the shim
launcher (`ee-design`), and the inbox loop started with the app. The design it
follows is "The design chat acts as the person".

The chat runs `ee-design push`, `ee-design propose '<json>'` or `ee-design
status` in its design clone. The shim side works out the design from the folder
(`design_ws/<binding>/<number>/repo` with the marker next to it), writes a
request into `<EE home>/design-inbox/<binding>/<number>/` and waits; it reads no
credential. The gateway serves a request only when the marker and the design
record agree (`not_a_design`). That is bookkeeping, not proof of who calls: the
rules below hold whoever writes the request.

**`push`.** The request names nothing. The gateway reads the clone's `HEAD`
file and that branch's ref file (or its line in `packed-refs`) itself, with no
git process in the clone. In this order, any failure refusing the push:

1. the clone is on a branch whose name is `feature/` and up to 40 lower-case letters, digits or
   dashes, and is this design's one branch (`branch_refused`); the design has a
   linked chat, is not handed over and its issue is open (`no_session`,
   `handed_over`, `issue_closed`);
2. read from the forge, with the app's read account: the default branch and its
   head, the protected branches, the head of the design's branch. A read that
   fails or cannot be understood refuses the push (`forge_error`). The branch
   is refused when it is the default branch or any protection covers it, with
   `*` matching anything (`push_default_refused`). It must not exist on a first
   push (`branch_taken`) and must be at the commit this design pushed last
   afterwards (`branch_moved`);
3. a new bare repository of the gateway's own, in a folder with a random name
   under `<EE home>/design-push/`, removed afterwards. The default branch and
   the design's branch are fetched into it from the binding's address by full
   ref name;
4. the chat's commit is carried into it without running git in the clone: the
   gateway copies the clone's loose objects and packs (regular files only;
   nothing else of the object folder, so no commit graph, multi-pack index or
   bitmap of the clone is read) into a second bare repository it makes itself,
   and pipes a pack from that copy into the first. A `.git` that is a link or a gitfile, a link in the object store,
   `commondir` and alternates are refused (`clone_refused`). The clone's
   configuration, hooks and refs are never read;
5. every commit reachable from the chat's commit and from neither fetched head
   is checked against its one parent: a commit with more than one parent is
   refused, at most 50 commits, and every path a commit adds, changes, deletes,
   renames or changes the mode of must be a regular `.md` file (mode 100644, no
   dotfile) under the design folder, 1 MiB in total (`content_refused`). The design folder is `designs.dir` of `factory.yml` at
   the fetched head of the default branch when it is a plain subfolder (no `.`
   or `..` segment, no segment starting with a dot, not `factory`), else
   `docs/designs`;
6. the push itself, with the person's token, from the gateway's repository to
   the binding's address: one ref, `ci.skip` on GitLab, and the expected head of
   the branch as part of the push (a lease on that one ref), so a branch that
   moved in between is refused by the forge (`branch_moved`).

The person's token is read for step 6 only and reaches that one git in its
environment. It is in no file, no other process, no log line and no answer.
Each attempt logs one line: the design's id, the repository, the branch, the old
and new head and the result code.

**`propose`** (JSON: `design_path`, `parts`, each part a `title`, a
`text` (or `summary`, its name before #583) and `after`) records the design file and 1 to 24 parts for the published commit
and writes nothing to the forge. `after` (#348) is the list of the numbers of the parts
(counted from 1) the part comes after, `[]` when it waits for nothing; a part without it, a
number that is no part, a part after itself and lists that come back to a part are refused
(`bad_after`): there is no default order. The file must be in that commit on the forge
and the branch must still be at it. The order is the design file's own (#580): with two or
more parts, its `## Steps` gives each step a line `after: 2, 3` or `after: nothing` and one
`mermaid` flowchart draws them (a box `sN` per step, an arrow `sA --> sB` per "after"), and
the proposal must say the same. The gateway reads the file at the commit
(`ee_design._file_text`, at most 1 MiB, the limit `push` holds design files to) and refuses `order_missing` (a step without its line,
or no flowchart) and `order_differs` (another number of steps, another `after` at a named
step, or arrows that are not the lines), as 409 (`ee_design_route.file_order`,
`order_problem`; `review/design_shape.py` reads the same lines for the review). The issue's
page draws the order next to "Hand over" (`ee/DesignOrder.tsx`), and the hand-over posts it as
the route with the step issues' numbers. A title is one line of at most 120
characters of plain text: no markup, link, mention or line that a forge would
read as a command (`bad_part`). Plain text is letters, digits, spaces and
`. , : ; ( ) ' " - ? / _ = +`, starting with a letter or a digit, so a step can
name `KIROCREW_CLONE_TOKEN`, `tools/build_bundle.py` or `MAX_PARTS = 24` as the
code does (#65). A step's text (#583) is the issue's text as the chat wrote it by
the rule of `factory/schema.md` ("How an issue and a merge request are written"):
Markdown with line breaks, headings, lists, links and code, at most 8000
characters (`MAX_PART_TEXT`). The gateway has no field for the rule's parts and
does not read the text for them, so a change of the rule's headings needs no
change of the gateway. A line that starts with `/` and a word (also after
leading whitespace or a `-`, `*`, `+` or `>`) is refused on every line, fenced or
not (`bad_part`): the code host runs it as a quick action even inside a code
block, and what it counts as a code block is not what the gateway does, so a
fence does not make the line safe. Outside a fenced code block it also refuses,
naming the step: raw HTML (`<` before a letter, `!`, `/` or `?`), an `@` mention
and a character reference (`&#64;`, `&#x40;`, `&lt;`); an inline span is checked
as text. A control character (Unicode `Cc` but a line break or a tab) or a
text-direction one is refused anywhere. A code block opens with a fence at the
start of its line and closes with one at most three spaces in, as CommonMark
reads a fence at the top level; a code block left open, and a fence one to three
spaces in (ambiguous, since the gateway opens a fence only at the margin), are
refused. The
text must also be the body of its step in the design file's `## Steps`: the
lines under the step's number while they belong to that list item, without its
`after:` line, the same words with white space aside and nothing more or less
(`text_differs`, 409, `ee_design_route.text_problem`; also when the file numbers
another count of steps), so the person reads before the hand-over what the issue
will say. The hand-over checks it again against the file at the commit; only a
hand-over the code host shows was under way before #583 (a step issue it
confirms), whose texts are all one plain line by the rule of then, is finished as
it began. A later push drops
the proposal. **`status`** answers the state, the branch, the head and the
parts. `GET /design` answers the same shape.

**The three refusals** come from one table (`ee_design_cmd.REFUSALS`):

| Tried in a design clone | Answer |
|---|---|
| `ee-design push` to the default or a protected branch | "I cannot push to (branch) as you. This chat publishes only the design, on its own feature branch, with `ee-design push`; open a merge request from that branch, and it is merged after an approval." |
| a plain `git push` | "I cannot push with `git push` as you. This chat publishes only the design, on its own feature branch: commit the design file and run `ee-design push`." |
| an approval (`glab mr approve`, `gh pr review --approve`, the `api` calls) | "I cannot approve a merge request as you. An approval has to come from a person. Open !N and approve it there." |
| a merge (`glab mr merge`, `gh pr merge`, the `api` calls) | "I cannot merge. After you approve, the merger merges it on its own, usually within a minute." |

The last three change only the wording of a call the shim refuses anyway for an
agent (`automation_read_only`); outside a design clone the wording is the old
one. `ee-design` has no approve, merge, issue, label or comment command.

Limits: any process of the same OS user can write a request for a design, and
gets exactly this list. On GitHub the protections read are the rules that apply
to the branch name and the protected branches that exist; a classic protection
pattern that matches no existing branch is not seen. Nothing here was tried on a
live GitLab or GitHub.

Added after the review of the code:

- **A merge request open from the branch stops the push** (`merge_request_open`,
  GitLab). `ci.skip` stops a branch pipeline, not a merge request's, so with one
  open the person's push would start its pipeline as the person. On GitHub a
  workflow runs with the repository's own token whoever pushes; nothing is read
  there.
- **File names.** Every segment of a published path is letters, digits, dot,
  dash and underscore only, so a file name cannot carry markup or a mention to a
  page or an issue. `design_path` of a proposal must lie in the design folder
  the last push used.
- **Part titles** are an allowlist: letters, digits, spaces and
  `. , : ; ( ) ' " - ? / _ = +`, starting with a letter or a digit. A step's
  text (#583) is Markdown with no raw HTML, quick-action line or mention outside
  code.
- **A push the forge took and the gateway did not write down** (it stopped in
  between) is taken up by the next push: the commit being sent is recorded
  before it is sent, after it passed every check.
- **The gateway's own repository during a push.** It lies in the EE home, which
  every process of the same OS user can write. Before every git call there the
  gateway checks that its `config` is byte for byte what `git init` wrote and
  that nothing else was added (grafts, a shallow file, alternates, a commit
  graph), and every call pins `http.proxy`, `http.sslVerify` and
  `http.extraHeader`. That narrows a planted setting to the moment between the
  check and the call; it does not close it. Closing it needs a folder agents
  cannot write, which stock Kiro Crew gives a third-party app only inside the
  vault's folder (#64).

**The contract for the page (V6) and the hand-over (H1).** `POST /design/start`,
`PUT /design/session`, `GET /design` and `ee-design status` all answer the same
`design`:

```
design = {number, title, state: "designing"|"proposed", branch, session, by, started_at,
          head, design_path, design_url, parts: [{n, title, summary}]}
```

- `head` is the last published commit; `design_path`, `design_url` and `parts`
  are set while the state is `proposed` and empty otherwise. `design_url` is the
  forge's address of the design file at `head`, for "Read the design".
- **The page must link the chat before the chat can publish.** Right after it
  opens the chat it calls `PUT /design/session`; until then `ee-design push`
  and `propose` answer `no_session`.
- **A design has one chat.** `PUT /design/session` with another session answers
  `session_not_open` (409) when the gateway has no open chat with that key
  (a key that names no chat is never linked), and
  `session_live` (409) while the linked chat is open in the gateway (the
  question the chat page asks), and after a start while the gateway says its
  list of chats is being rebuilt or its open tabs restored
  (`slot_list_rebuilding`, `restoring_open_slots`); in that time no key is
  called "not open" either. The page should remove the chat it
  made and open the linked one. A chat that was closed or is gone is replaced,
  and the record keeps its key (`replaced`, the last 20, not sent to the page).
  Linking the same session again changes nothing. The sentence names the open
  chat by its title. The chat whose link was refused is kept too (`refused`,
  the last 20): the page made it in the design's clone, and when the page does
  not remove it, it stays open there.
- **Where "open" is asked.** Of the gateway's own state (`has_slot`), which the
  app gets in its start-up hook (`app/issue-radar-ee/backend/hooks.py` calls
  `ee_design.attach` with the gateway's application). Route registration does
  not give it: the app registers its routes on a throwaway application
  (`backend/routes.py`), which knows no chat. Until v0.1's SESSION-LIVE fix
  the design module kept that throwaway, so on every install the answer was
  "cannot say" and neither refusal ever fired. "Cannot say" is left for a core
  whose state has no `has_slot`, for a `has_slot` that raises, and for the
  moment between the routes being served and the hook running (the hook's
  first statement). The application is kept through a shutdown, because the
  core serves the routes a little longer than it runs the hooks.
  `session_not_open` is not answered for the key that is already linked.
- **A replaced chat publishes nothing.** The gateway does not know which chat
  runs `ee-design` (the clone is one folder), but whoever runs it is a chat
  that is open. So `push` and `propose` answer `session_replaced` (409) when
  the design's own chat is closed, or when another chat of the design (one it
  replaced, or one whose link was refused) is known to be open; the design's
  own chat is refused too until the person closes the other one. The sentence
  names the chat to close and says the list can be cleared from the page.
  This is bookkeeping against two chats writing one design, not a check of
  who calls. On a core that cannot say whether a chat is open, a chat is
  replaced as before and nothing is refused on this ground.
- **`POST /design/session/clear`** `{owner, repo[, provider, host], number}` ->
  `{design}`: the owner clears the two lists of one design. They are in the
  design record, a file a session can write, and no other route removes an
  entry the person cannot close. It removes entries only: the linked chat
  stays, nothing is linked, nothing is published. Owner only and JSON only
  like the other design routes; not an agent route; `ee-design` has no such
  command. `design.other_chats` is the number of entries, so the page shows
  the button only when there is something to clear.
- **A resumed start** (`resumed: true`) returns the prompt again. With a
  `session` already linked the page reopens that session and does not send the
  prompt a second time.
- **"Open the design chat" on a design that exists** reads `GET /design` and
  opens the linked `session`. It does not call the start: the start is refused
  (`not_a_design_issue`) once the issue is closed or has lost its design tier
  label, also for a design that exists.
- A push drops the proposal, so while the state is `proposed`, `head` is the
  proposal's commit; the hand-over compares it with the commit the page showed.
  That holds for a push the gateway takes up after it was cut short as well.
  A record that still carries a proposal for another commit is refused with
  `proposal_changed` and the sentence "ask the chat to propose again".
  The record also keeps the design folder the last push used, the commit being
  sent and the marker's id; none of them is sent to the page.
- **No message goes to the chat after a hand-over.** The page sends none: it
  would start a turn as the person and repeat step titles that came from the
  chat. If one is wanted later, the gateway sends it, in its own words.
- A protection on the code host that covers the design's own branch answers
  `push_default_refused` with its own sentence: "I cannot push to (branch) as
  you: that branch is protected on the code host. Choose a feature branch name
  that no protection covers …".

### The hand-over (#49, issues plan H1)

Built: `POST /design/handover` in `backend/ee_design.py`. Owner only, through the
same gate as the other design routes; not an agent route; `ee-design` has no
such command. Since #769 the design chat can hand over through the door instead:
`ee-gateway propose handover` writes the page's facts as the gateway's plan into
the chat, and `ee-gateway run` after the person's own yes calls this function as
the person (`ee_design.handover_from_chat`), with every check below
(`agent-operations.md`, "The door: `ee-gateway`").

`POST /design/handover` with `owner, repo[, provider, host], number, head,
digest` answers `design` (the shape below). `head` and `digest` are the ones of
the `design` the page showed. In this order, any failure refusing:

1. the design exists (record and marker agree, `design_not_started`) and is
   `proposed` or `handing_over` (`not_proposed`); a design already handed over
   answers its state unchanged, so a second click does nothing;
2. `head` equals the proposal's commit and `digest` equals the record's
   (`proposal_changed`). The digest covers the branch, the commit, the design
   file and every part's number, title, summary and `after` (#348), so a record edited after
   the page was loaded creates nothing, also when the commit is the same;
3. the record is a file an agent can write, so it is not believed. Only the
   texts are taken from it, and the branch name, the design path (against the
   design folder of `factory.yml` on the default branch) and every part's title,
   summary and `after` are checked again by the rules of `ee-design` (`not_proposed`,
   `bad_part`, `bad_after`). What the record says was already created (an issue number, a
   note) is asked of the forge. A proposal recorded before #348, where no part has
   `after`, is handed over as before, with no route and no route label: the person
   adds a route by hand;
4. the person's own token is on the gateway (`operator_missing`) and the
   person's login is among the binding's `humans` (`not_a_named_person`): the
   merger counts a hand-over only from a person named for the repository;
5. read from the forge, as the person: the branch is not the default branch and
   no protection covers it (`branch_refused`; a read that fails is
   `forge_error`); its head is `head` (`proposal_changed`: somebody moved it;
   not required when an interrupted hand-over continues, so a crew's push
   cannot wedge it); the design file is in that commit (`design_file_missing`);
   the issue is open;
6. the part tier (`no_part_tier` when there is none, saying whether no tier is
   below the design tiers or its label is missing). With a `factory.yml` at
   the verified head of the default branch: its highest tier that needs no
   design, `automerge: true` or not (#165: a part merges into the feature
   branch, and the merger merges the feature into the default branch only with
   a person's approval, `tests/test_merger.py::test_a_step_into_a_feature_branch_needs_only_the_step_checks_and_no_approval`
   and `::test_feature_into_default_needs_a_person`); the local settings are not asked.
   Without one: the repository's `tiers.part` setting. Either way it must be
   one label (no comma) that the repository has, read from the forge at the
   click, and not a design tier. Then the scope label (#167): with
   `scope.mode: own` in that `factory.yml`, its `scope.label` (`factory` where
   it names none), because the factory works only issues that carry it; it
   must be one label the repository has, or the hand-over answers
   `no_scope_label` and creates nothing. With `mode: full`, no `scope`, or no
   `factory.yml`, the parts get the tier label only. The "Design ready" card
   names the label beside the tier, from what the last step run kept of
   `factory.yml` (`scope_label` of `GET /needs-you`). With an order (#348), the
   three route labels `route: parent`, `route: waiting` and `route: dropped`
   must be labels of the repository (`route_labels_missing`, nothing is created:
   they come with the factory's go-live and its upgrade);
7. with an order, `route: parent` on the parent issue, as the person, so Issue
   Radar reads the route (#345);
8. as the person, one part at a time, in the order of the route (a part after
   every part it comes after, the lower number first; #583): an issue with the
   part's title, its text, a link to the design, `Comes after: #a, #b` with the
   issues of the parts it comes after, and the two lines `Feature branch:
   feature/<slug>` and `Part of #<number>`, labelled with the part tier and
   the scope label where there is one, and `route: waiting` when its `after` is
   not empty. The
   record is written after every issue. A failure leaves `handing_over` and
   answers `handover_incomplete`, naming the parts that are missing; the same
   call again creates only those. On that second call a part counts as created
   when the forge shows an issue by the person with that title and the two
   marker lines (the number in the record, or one found among the person's open
   issues with the part tier, so one created before #167 with the tier alone
   is found too), so a part is not created twice. A part found that way, or
   one the record names, gets `route: waiting` again when its `after` is not
   empty (an add that changes nothing when the label is there), so no step that
   has to wait is left without its lock;
9. with an order, the route on the parent issue, as the person
   (`backend/ee_design_route.py`, `route_text`): the first line
   `<!-- factory-route -->`, a `mermaid` flowchart with one node
   `#<issue> <title>` per part (a `"` in a title becomes `'`) and one arrow from
   each part in `after` to the part, then the line ``Feature branch:
   `feature/<slug>` ``. A call that continues an interrupted hand-over posts it
   only when the parent has no comment by the person with that first line and
   that last line (`posted_route`), so the parent gets one route for the
   design. A failure answers `handover_incomplete`;
10. the hand-over note on the parent issue, as the person. Its first line is
   "Handed over to the factory." and it carries one line ``Feature branch:
   `feature/<slug>` ``, the design's address and commit, and the part issues.
   This note, on the forge, by a named person, is what the merger's rule for
   feature branches reads (H3); the record alone changes nothing there;
11. the needs-human label is removed from the parent issue if it is there (only
   a label whose name starts with `crew:`), and the state becomes `handed_over`.

Nothing is pushed, approved or merged by the hand-over.

```
design = {number, title, state: "designing"|"proposed"|"handing_over"|"handed_over",
          branch, session, by, started_at, head, design_path, design_url, digest,
          parts: [{n, title, summary, after, tier, issue, issue_url, state: "proposed"|"waiting"}],
          merged, total, handed_over_at, handover_note_url}
```

For the page: "Hand over to the factory" sends `head` and `digest` from the
`design` it shows. On `handover_incomplete` the button reads "Continue" and
sends the same request (the digest does not change while a hand-over is
incomplete). `issue_url` and `handover_note_url` are built by the gateway from
the binding. `by` is who started the design until the hand-over, then who handed it
over. Part states beyond `waiting`, and `merged`, come with H2.

Limits: a design record that says `handed_over` is answered as such without
asking the forge (the page then shows a hand-over that did not happen; nothing
is created or merged for it, because the merger asks the forge). A repository
whose issues live in a separate tracker is refused (`tracker_unsupported`). Not
tried on a live GitLab or GitHub.

### The parts of a design (issues plan H2)

Built: `backend/ee_design_progress.py`. After the hand-over `GET /design` (and
the answer of `POST /design/handover`) says where each part stands, and
`GET /needs-you` carries the design's rows. Both read local files only: the
design record, what the merger kept about the parts it merged, the open-issue
and open-merge-request caches, the closed-merge-request cache and the crews' work items. It is a view: nothing
is created, merged or closed from it (the hand-over and the merger ask the forge
themselves), and odd contents of those files never fail the page. One forge read
can follow: `GET /needs-you` starts a background read of the closed list when a step is
not merged and has no merge request open (`needs-you.md`, "What it reads, and what it costs", #124).

```
design = {…, state: "designing"|"proposed"|"handing_over"|"handed_over"|"built"|"final_open"|"merged",
          parts: [{n, title, summary, tier, issue, issue_url, crew?: {id, name}, pull?: number,
                   state: "proposed"|"waiting"|"building"|"pull_open"|"needs_you"|"merged"|"closed"}],
          merged, total, final: {target, new_url?, pull?, url?, state?: "open"|"merged"|"closed", known?}}
```

| Part state | When |
|---|---|
| `proposed` | not handed over yet (no issue) |
| `waiting` | its issue is open and no crew has taken it |
| `building` | a crew has a work item for it and no merge request is open |
| `pull_open` | an open merge request into the design's branch names it (`Fixes #N`), or is the one in the crew's work item; `pull` is its number |
| `needs_you` | its issue carries the needs-human label |
| `merged` | the merger kept that merge request N, merged into the design's branch, closed it (`<app data>/designs/<binding>/<number>.merged.json`, written by the merger after each part), or the closed-list cache has N merged into the design's branch and naming the part (a closing word, `Closes`, `Fixes`, `Resolves` or another of their forms, then `#<part>`, in its title or body; a merger whose report named no part, #124); `pull` is N. That cache is one page of the most recently updated merge requests: an older step can drop off it and read `closed` again |
| `closed` | its issue is not in the open list and no such merge is kept |

The design is `built` when every part is `merged`, and `final_open` while a
merge request from its branch into the default branch is open (`final.pull`,
`final.url`). `final.new_url` is the forge's "new merge request" page for the
branch into the default branch (set once a merger run has recorded the default
branch's name). The state `merged` comes with the last merge request (H4).
`final.target` is the default branch as a merger run recorded it, `null` when
none has yet; it is never guessed, and without it there is no `new_url`.

**The last merge request as the forge shows it (ISS-H5).** On GitHub the app
does not open the last pull request, and on GitLab a person may open it by
hand; neither is in the record. So for a design that is `built` (every part
merged, no open last merge request in the cache, none the merger kept as
merged) `GET /design` asks the forge once for the merge requests from the
design's branch into `final.target`, whoever opened them, with the app's read
account (the person's where there is none). A merge request made before the
hand-over (`handed_over_at`) is left out: a branch name can be used again, and
last year's merge request of that name is not this design's. Of the rest:

| The forge's answer | `final` | `state` |
|---|---|---|
| none | `known: true` | `built` |
| exactly one, from this repository's branch, open | `known: true, pull, url, state: "open"` | `final_open` |
| …, merged | `…, state: "merged"` | `merged` |
| …, closed without a merge | `…, state: "closed"` | `built` |
| more than one; one from another project (a fork); another source or target in the answer; a state worded otherwise; a merge request without a time, or a record without the hand-over's time; a full page of five; a failed read | `known: false` | `built` |

It is for display only. `GET /design` writes nothing for it (no file, no field
of the record), it opens, approves and merges nothing, and nothing a gate
reads comes from it: the merger, the hand-over, `POST /design/final` and the
needs-you list never call it, so the list's row and `designs` map keep the
state from local files. What is not certain is "not known", never "merged".
An address this read found is shown only when it is on the binding's own
host. `final.state` is also set when `GET /design` takes the state from the
open-list cache (`open`) or from what the merger kept (`merged`); `known` is
present only when the forge was asked.

Limits, all of the display only:

- The branch is the record's (a `feature/<slug>` name, not compared with the
  hand-over note here). The record is a file a session can write, and one
  that names another design's branch shows that design's merge request. It
  could already show `merged` by writing the merger's file; no gate reads
  either.
- A person who closes a first merge request and opens a second leaves two;
  the page then says "not known" and stays on `built`, also after the merge.
- "Merged" means a merge request from this branch into the default branch,
  made after the hand-over, is merged. It does not check what that merge
  request contained.
- The page has to ask again to see it: an answer is not pushed.

Cost: one forge call (GitLab `merge_requests?state=all&source_branch=…&
target_branch=…&per_page=5`, GitHub `pulls?state=all&base=…&head=owner:branch&
per_page=5`), kept in the gateway's memory per design branch: 60 seconds for
none, open or closed, an hour once merged, 30 seconds after a read that was
not certain (counted from the end of the read). A design in any other state
adds no call. The other design reads are not cached; this one is, because a
page that shows a built design may ask often. A slow forge makes that one
`GET /design` slow (the client's own timeout); two requests at the same moment
may both ask.

An issue cache written before the hand-over says nothing about the parts (their
issues did not exist yet), so until the list is read again the parts show
`waiting`, never `closed`.

In `GET /needs-you`:

- a design that is `proposed` is a row of the Design group with `kind:
  "handover"`, the reason "Design ready: n steps" and the action `handover`;
  while a hand-over is incomplete the reason is "Hand-over not finished: k of n
  steps created" and the action's `label_key` is `continue`;
- a design that was handed over is never a Design row, whatever labels its issue
  carries by then;
- a design that is `built` and has no last merge request open is a row of the
  Approve group with `kind: "final_merge"`, the reason "All n steps are built"
  and the action `open_final`. It counts under `counts.issues`;
- a part whose issue waits for the person is an Answer row with `ref: {type:
  "part", number}` and `closes: <the designed issue>`;
- the answer carries `designs: {"<issue>": {state, merged, total}}` and
  `parts: {"<part issue>": <designed issue>}` for the chips of the issue list
  ("handed over · 1 of 4"), so the list needs no request per row. (The plan put
  these on the rows of `GET /issues`; the list already asks `/needs-you` once
  for its other chips.)

Limits: a part merged without `Fixes #N` in its merge request is not known as
merged (it shows `closed` once its issue is closed by hand, and the design is
then not `built`). While a list cache was never filled, a part shows `waiting`,
not `closed`. A merge request from a fork with the same branch name would show
as the design's last one (the cached rows do not say which project a branch is
in).

### The last merge request (issues plan H4)

Built: `POST /design/final` in `backend/ee_design.py`. Owner only, the same gate
as the other design routes; not an agent route; `ee-design` has no such command.

When every part of a design is merged, the needs-you list shows "All n steps
are built" with the action `open_final`. That click calls `POST /design/final`
with `owner, repo[, provider, host], number`, which opens the merge request
from the design's branch into the default branch **as the automation account**
(on GitHub: as the crew that built the design's steps, below)
and answers `{design, opened}` (`opened: false` when one was open already; the
design then carries it in `final`).

Why automation and not the person: the person has to approve this merge
request, and on GitHub an author cannot approve their own pull request (on
GitLab it depends on a project setting). Opening it merges nothing: it is
merged by the merger like any merge request, after a named person's approval on
its head commit.

What is fixed on the server, in this order:

1. the design exists (record and marker agree) and its record says handed over,
   with a branch named `feature/<slug>` (`not_handed_over`);
2. the person's own token is on the gateway (`operator_missing`) and the
   repository has an automation account (`automation_missing`);
3. read from the forge, as automation: the branch exists and is not the default
   branch (`branch_refused`); the designed issue carries the hand-over note for
   exactly this branch by a login in `humans` that is none of the app's own
   accounts, not edited since (`not_handed_over`), and the branch still
   contains the commit that note names, compared by full ids
   (`branch_refused`; see "The branch of a handed-over design" in
   `merger.md`). The same questions the merger asks;
4. an open merge request from that branch into the default branch that the
   automation account itself opened, from this repository, is returned as it
   is. One opened from this repository's branch by anybody else is refused
   (`request_open`): it is not the design's. One from another project's branch
   of the same name (a fork) is not looked at;
5. otherwise one is opened: source = the design's branch, target = the forge's
   default branch. Its title is the issue's title reduced to letters, digits,
   spaces and `. , -` (anybody can edit an issue's title, and a forge reads a
   merge request's title for closing words and mentions). Its text is `Closes
   #<issue>`, the step issues by number as the person's hand-over note on the
   forge lists them (at most 24; not the record's list), the person's login, and
   the design's address when the record holds a commit hash and a plain path.
   No line of it starts with `/`, so nothing in it is a quick action.

The merge request's number is kept in the record (`final_pull`). When the
merger merges it, the merger notes that next to the record, and the design's
state becomes `merged`.

**On GitHub the crew that built the design's steps opens it.** The automation
App reads pull requests and does not write them (the permission table, #48),
and whether it should is still an open question with the owner (#50); no right
is added here. Seen live: the person had to open the last pull request by
hand, GitHub then barred them from approving it, and with one person in
`humans` the design could never reach the default branch. A crew's row in the
table already has Pull requests: Read and write, and opening pushes nothing.

- **Which crew** (`_step_crew`): GitHub is asked, as automation, for the pull
  requests merged into the design's branch since the hand-over
  (`handed_over_at`: a branch name can be used again; the newest 100). Their
  authors must be one account, and that account must be the login of a crew of
  this binding, read with that crew's own credential (the login only: for an
  App, `GET /app`). A crew id is taken only when its credential is the one this
  binding names for it: two bindings on one host may hold the same crew id. No
  merged step, two authors, a person or automation as the author, no crew, or
  a crew whose account cannot be read: `409 no_step_crew`, with the authors
  (and the unread crew) named. Nothing falls back to automation or to the
  person's token.
- **The crew's credential** is the one the role store names for it
  (`bindings.<id>.crews.<crew id>`; for an App, its key in the vault). It is
  used for one call, `POST repos/{owner}/{repo}/pulls`, inside
  `identity.acting_as(crew:<id>, binding)`: the installation token is issued
  for that `gh` child process and is in its environment only. It is not kept,
  not logged, and no session gets it. Steps 1 to 4 below run as automation, as
  on GitLab; the login read is the one other call made as the crew.
- **The role shim is not part of this**: it stands between an agent's shell and
  `gh`, and gives a crew's token to that crew's chat in any folder (#379); any other chat
  acts as the person, and an `automation` caller (rule 3) as automation. The route is the gateway's own code,
  owner only, and no agent can call it (`ee-design` has no such command).
- **What the factory's merger then does** (the installer at `729c0873`,
  `merger/factory-merger.py`): a pull request from a feature branch into the
  default branch without a person's approval is `NeedsApproval` (lines 999 to
  1001), and such a one is put in the report as `waiting` with `reason:
  approval` (lines 2042 and 2043), which is what the Approve row is made from.
  An approver is the latest review of an account of type `User` in `humans`,
  `APPROVED` on the head commit (lines 1524 to 1531): the crew's App is the
  author, so the one named person can approve. The text's first line, `Closes
  #<issue>`, is a closing line as `fcore.fixes_issues` reads it (lines 538 to
  542).

**A crew with auto-merge on does not become the author** (security review of
!173, B1). A crew whose auto-merge a person switched on is told every turn to
arm the code host's auto-merge on its own pull request. As the author of the
last pull request it would arm it there, and where the default branch asks for
no review GitHub would merge the whole design with no person, and no merger
asked. So the route answers `409 crew_auto_merge_on` when the chosen crew's
`auto_merge` is on, or its record cannot be read as off, before anything is
looked for or opened; the sentence says what is on and the two ways on (switch
it off and press again; or open it by hand and have another named person
approve). The nudge's "Auto-merge: ON" line and the crew brief say that
auto-merge is never armed on a pull request from a design's feature branch
into the default branch, whoever opened it, and the last pull request's own
text says so too. These are instructions and a refusal at opening, not a
limit on the crew's account: a crew's App can still arm auto-merge on GitHub,
as it could before this change. A review rule on the default branch is the
code host's own limit.

**What the crew gains by being the author, in the factory.** The factory's
merger lets the author of a pull request, when it is the crew, answer a failed
review with a `false-positive` comment (`is_crew_author`). That is true of
every step the crew opened and is now true of the last pull request too. It
changes nothing about the approval: a person in `humans` still has to approve
the head. Whether the merger should ignore that comment on a feature branch
into the default branch is a question for the factory, not for this app.

The record keeps who opened it (`final_opened_by`), and `GET /design` gives it
as `final.opened_by` for that pull request only; the page says "<login> opened
it for you".

**What automation does since the hand-over, pending the owner's answer on
#50.** The table's sentence for the automation account ("the app's background
reads, and a chat outside a crew: it reads, and comments on and labels
issues"; since #379 it says no chat uses the account) is older than this. On GitLab the automation account now also merges
the parts of a handed-over design into its feature branch (H3), closes the
part issues the person's note lists, and opens this one merge request, on the
person's click, from the gateway. All of it is within Developer with the
`api` scope, which the account already has; no new right. On GitHub nothing
is new for it. The table itself is not changed here.

This route opens exactly one merge request, with a source, a target, a title
and a text fixed on the server, and only on the owner's click. That is a
statement about the route, not about the account: whoever holds automation's
credential can do on the forge whatever that account's level allows there
(on GitLab as a Developer: open, edit and close merge requests, comment,
label, and merge where the branch's protection lets a Developer). The shim
keeps an agent that calls the forge tools as automation to reads, comments
and labels on issues; it stops a mistake, not an agent that reads the token.

Limits: the route does not require every part to be merged (the view of that is
read from local files); a merge request opened early waits for the approval like
any other. A last merge request the person opened by hand is not known as the
design's: after it is merged the design shows `built` again, and the row to open
it comes back until the designed issue is closed. Not tried on a live GitLab or
GitHub.

## A row's own account: Create and Rotate (#517)

The "Merging and triage" block of a repository has three rows, Merger, Triager and
**App account (automation)** (`GET /bindings/{id}/roles`, `ee_role_rows.py`). Each row of a
GitLab repository has:

- **Create** (`POST /bindings/{id}/roles/{role}/create`), where this gateway has no account
  of its own for the role (none, or an earlier added gateway's `not-carried` mark): ONE new
  account made as `POST /accounts/create` makes it, with the person's stored token and the
  role's rights of `ee-permissions.json`, on a first gateway or an added one. A merger or a
  triager made this way starts with this repository's switch off, and is set on this
  repository's binding only, never on the code host, even for a group token: there it would
  serve every other repository of the code host, whose switch nobody turned off. The
  app account (automation) is placed as create places it. The refusals are those of
  create (`account_create_refused` with its `reason`, `forge_error`, ...).
- **Rotate** (`POST /bindings/{id}/roles/{role}/rotate`), where the row holds a token of its
  own: the token rotates itself (`POST /api/v4/personal_access_tokens/self/rotate`, which needs
  the `api` scope every role's account has; GitLab revokes the old token at once), and the new
  one is stored under the same reference. Only a secret the app keeps in its own place for that
  reference (its own file, or its own `IR_EE_...` vault entry) and that only this role uses is
  rotated, and only such a row offers "Rotate" (`can_rotate`): GitLab revokes the old token at
  once, so a copy of it anywhere else here (`env`, a keychain, a shared secrets file, another
  role naming the same reference) would stop working unreplaced. Anything else is refused with
  `credential_not_stored_here` before anything is asked of GitLab. The new token
  lives 365 days, or GitLab's shorter limit. A token that GitLab rotated and that could not be
  stored is `500 account_not_stored`: the old one no longer works, so the answer says to create
  a new account. A 5xx answer of GitLab (or of a proxy in front of it) is `502 forge_error`
  with `made: unknown`, never a refusal: it may come after the rotation was done. A copy of the
  old token on another gateway stops working too; the page says so before it asks, and says
  "Rotated" under the row once it worked.
- **Save** of a pasted token (`PUT .../token`) also refuses, with `409 token_rights` and the
  reason, a GitLab token whose scopes or whose role where it belongs (an access token's bot)
  are below the role's in `ee-permissions.json` (the lower of its levels: a merger may be a
  Developer, as on Premium and Ultimate, since the edition is not known here). A person's token is not refused here: its role
  differs per project.

Each of these, the eye and "Copy" (`POST .../token/read`) are the owner's routes only, refused
to an agent's and to a crew's session, and each call writes one audit line
(`binding_role_create`, `binding_role_rotate`, `binding_role_token`, `binding_role_token_read`)
without the value.

**A repository without an app account here.** While a repository of this gateway has no
automation account of its own on this gateway (on its binding or its code host, not a
placeholder), `GET /setup/check` has one problem for it: `automation_missing` with `binding`,
`project`, `link` (`/apps/issue-radar-ee?setup=app-account&repo=<owner>/<name>`, which opens the
repository's settings at that row) and the message "This gateway has no app account for
`<repository>`: Factory Costs and the app's background reads do not work. Create one or paste
one". The Overview shows the same sentence with the link (`ee/AppAccountNotice.tsx`),
`ee-config apply` ends with it as a warning line, `install.sh factory config` prints it in its
setup check, and Factory Costs says it for that repository with the same link (`fix` of
`ee_costs_read.repositories`). A code host with no repository and no automation account keeps
the earlier problem, named by the code host.
