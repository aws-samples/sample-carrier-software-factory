# Config

A declarative description of what one gateway's Issue Radar EE should look like,
and the reconcile that makes it so.

## Upstream

None. Upstream Issue Radar is set up by hand in the dashboard: connect a
repository, create a crew. Kiro Crew itself is configured through
`config.json`, `kirocrew config set` and `PATCH /api/config/kirocrew`.

## EE today

Nothing declarative. Setup is manual (#40): `identities.json`, a glab config per
role, the shim on `PATH`, the git credential helper, `trackers.json`,
`agent.apps_trusted`, then API calls (`docs/dev-and-test.md`).

## v0.1 design

Issues #43, #40. Plan: `docs/design/v0.1.md`, tasks T5 and T6. Built: the setup
routes (T5, `backend/ee_setup_routes.py`) and the config with plan, apply, export
and the secrets bundle (T6, `backend/ee_config.py`, `bin/ee-config`, example
`docs/examples/issue-radar-ee.yaml`). Shims, steps and triage crews are in the
schema and written (T4, T7 and T17 are built).

### Decisions

- No Terraform provider. A YAML file that the app reconciles, read with
  `yaml.safe_load`. Every stock Kiro Crew core installs PyYAML (its
  `install_requires` has `PyYAML>=6,<7`), so our wheel declares `PyYAML>=6,<7` and
  the app bundle does not carry it (`packaging.md`, "Release artifacts").
- Reconcile runs inside the app and uses the same service functions as the setup
  routes. `bin/ee-config` only sends the file's absolute path; the gateway reads
  the file itself. That is how reconcile knows "the directory of the config file
  it actually read" (identities.md, condition 1) and why a bundle's secret values
  never cross HTTP. The file must belong to the gateway user and be writable by
  no one else; a bundle must be mode 0600.
- The file holds references to secrets, never values. A value-shaped string where a
  reference is expected (`glpat-`, `ghp_`, `github_pat_`, `ghs_`, `-----BEGIN`) is a
  validation error.
- Reconcile creates and updates. It never deletes in v0.1; what exists and is not in
  the file is reported as `unmanaged`.
- A second apply of the same file changes nothing.

### Schema, version 1

```yaml
version: 1

credentials:                         # ref -> source; kinds in identities.md
  # secrets.yaml: a 0600 file next to this one, filled in by hand
  # (docs/examples/secrets.example.yaml); a relative path is taken from this file's
  # directory, which reconcile adds to roles.json secret_dirs (identities.md)
  stand-operator:   {kind: file, path: secrets.yaml, key: operator}
  stand-automation: {kind: file, path: secrets.yaml, key: automation}
  stand-crew-alpha: {kind: file, path: secrets.yaml, key: crew_alpha}
  stand-triager:    {kind: file, path: secrets.yaml, key: triager}
  stand-merger:     {kind: crew-vault, name: IR_EE_MERGER_TOKEN}   # Settings -> Secrets; crews cannot read it
  rm-automation:    {kind: file, path: secrets.yaml, key: redmine_automation}
  gh-merger-key:    {kind: crew-vault, name: IR_EE_GH_MERGER_KEY}
  gh-merger:        {kind: github-app, app_id: 123456, installation_id: 7890123, private_key: gh-merger-key}
  # optional, for those who have it:
  # stand-merger:   {kind: aws-secretsmanager, secret_id: ee/stand/merger, region: eu-west-1}

forges:
  stand:
    kind: gitlab                     # gitlab | github
    host: gitlab.stand.example       # github: only github.com in v0.1
    roles: {operator: stand-operator, automation: stand-automation}
    # fallback: none                 # default: calls from neither a crew nor a step run under the owner's own login
    # via: http://127.0.0.1:9849     # gitlab only: the local sign-in proxy ("A GitLab behind single sign-on" below)
  gh:
    kind: github
    host: github.com
    roles: {operator: gh-operator, automation: gh-automation}

workspace_root: ~/ee-ws              # crew worktrees: <workspace_root>/<crew id>
release_look_secs: 180               # #602: how often this gateway looks for a release (optional)

bindings:
  - id: stand-calc                   # ^[a-z0-9][a-z0-9-]{0,62}$
    forge: stand
    project: ee-probe/calc           # GitLab path or GitHub owner/name
    tracker: {kind: forge}           # forge | redmine; anything else -> tracker_unsupported
    # tracker: {kind: redmine, url: "http://127.0.0.1:3000", project: shop, primary: true,
    #           roles: {operator: rm-operator, automation: rm-automation}}
    roles:                           # override or add to the forge's roles for this binding
      triager: stand-triager
      merger: stand-merger
    humans: [ee-operator]            # people whose approval the built-in merger counts (merger.md, T22);
                                     # no key: left as it is (a binding that never had one gets none:
                                     # the rule file's own approvers count); humans: [] means nobody
                                     # counts and nothing merges; exported and carried by the bundle
    merger_off: true                 # merging switched off for this binding (merger.md, "Merging on and
                                     # off per repository"); false: turned on after the binding is written,
                                     # through PUT /bindings/{id}/merger and its checks; no key: left as it
                                     # is; an export names it when off, a bundle both ways (#568)
    triager_off: true                # triage switched off for this binding (#496, #568); false and no key
                                     # as merger_off, through PUT /bindings/{id}/triager.
                                     # A new binding starts with both off on any gateway (#568)
    settings:                        # existing EE repo settings
      crew_writable_labels: ["tier::1"]   # labels crews may set, per repository (a crew has no such key)
      crew_idle_secs: 86400
      crew_wake_on_new_work: true    # the watcher wakes a crew for new work in its scope (default true, #455)
      # release_channel: https://<host>/api/v4/projects/<id>/packages/generic/kirocrew-factory-rehearsal
      #                  # the release channel this gateway reads instead of its package's CHANNEL
      #                  # (release.md, #260); https, or http to this machine; exported only when set
    crews:
      - name: Triage
        role: triager                # forge account = roles.triager (triage.md)
        prompt_file: factory/triage-prompt.md   # read from the default branch at every wake
        scope: "!tier::*"
        paused: false
      - name: Alpha                  # unique within the binding; the reconcile key
        credential: stand-crew-alpha
        author: {name: EE Crew Alpha, email: ee-crew-alpha@example.invalid}
        scope: "tier::1"
        model: auto
        extra_prompt: ""
        paused: false
        # auto_merge: true           # "Arm auto-merge when green". Without the key a new crew has it off
      - name: Beta                   # #582: a new crew whose own account apply makes, as "Add a crew" does
        account: new                 # GitLab: an access token made with the person's token; GitHub: the
        scope: "tier::1"             # crew is made, its App in one pass on the repository's Crews line
        paused: false
      - {name: Gamma, retired: true} # #582: retire Gamma: its claims released, its own account removed
    steps:
      merger:                        # the repository's own merger (merger.md)
        kind: command
        run: [<core python>, factory/factory-merger.py, --once, --forge, gitlab,   # the gateway core's Python, absolute (#463)
              --url, "https://gitlab.stand.example", --project, ee-probe/calc,
              --token-env, FACTORY_MERGER_TOKEN]
        every_secs: 60
        secrets: {FACTORY_MERGER_TOKEN: "role:merger"}
      # or, for a repository without a merger of its own:
      # merger: {kind: builtin, rules_file: .issue-radar-ee/merge.yml, every_secs: 60}
```

Where the built-in merger's rule lives is decided in direction only: in a file on
the repository's default branch, which the binding points at with `rules_file`
(plan, decision 16 and open question 1). The binding holds no rule values in v0.1.

Validation (all of it before anything is written; any error → `config_invalid`
with a list of `{path, message}`):
- every reference named in `forges`, `bindings`, `secrets` exists in `credentials`;
- `forge.kind: github` has `host: github.com` (GitHub Enterprise is not in v0.1);
- binding ids and `(binding, crew name)` are unique; a crew has exactly one of
  `credential`, `account: new` (#582) and `role: triager`; `account` takes only `new`;
  a crew to retire has only `name` and `retired: true`; `prompt_file` only with `role: triager`, and a
  `role: triager` crew needs one: a path relative to the repository root (no `..`,
  `.`, leading `/` or `:`) and no `extra_prompt`; it needs `roles.triager` on its
  binding or forge, whose reference becomes the crew's credential;
- `steps.merger.kind: builtin` has `rules_file`;
- a crew's `auto_merge` is `true` or `false`, and a `role: triager` crew has none. It
  is the crew's "Arm auto-merge when green" switch: on, the crew arms the code host's
  auto-merge on its own pull request, and the code host merges it as soon as its
  rules allow, at once where the default branch asks for no approval. Without the key
  a new crew is created with it **off** and an existing crew keeps what it has; an
  export writes `auto_merge: true` for a crew that has it on and no key otherwise, so
  an import elsewhere keeps an explicit on (and cannot switch one off there);
- no credential is used by both a crew and `merger`, and `operator` is not used by
  any other role (same reference); different references that turn out to be the
  same login are caught by verify, not here;
  a gateway without people's keys (the EC2 beta, `docs/beta-instance.md`) gives
  `operator` a `not-carried` credential;
- `steps.*.env` names contain no `TOKEN`, `SECRET`, `KEY`, `PASSWORD`; those go into
  `secrets`;
- `every_secs ≥ 30`, `timeout_secs ≤ 1800`;
- `release_look_secs` (#602) is one of 0, 120, 180, 300, 600, 1800, 3600, 21600 (seconds; 0 is
  only at start and on Check now): the gateway's own value of the Settings page's line
  (`release.md`, "The notice"). The export carries it only once a person set it; a file
  without it leaves the target's value as it is;
- `steps.*.secrets` name `role:automation` or the step's own role (`role:merger`
  for the merger step, `role:triager` for the triager step), never `role:operator`
  or another step's role: a step is a command from the config, and an approval
  with the person's token would count as human;
- a `file` credential's file is read (mode 0600, owner, the `key` present) before
  anything is written; the value is dropped, a problem names the path and key;
- `env` names of the owner's own CLI login (`GH_TOKEN`, `GITHUB_TOKEN`,
  `GITLAB_TOKEN`, ...) and `gh:`/`glab:` keychain items are refused, here and on
  `PUT /credentials`; a crew credential read from `env` or `keychain` gets a
  warning in the plan;
- the config file's own checks: a `file` credential lives directly in the config's
  folder or in `~/.issue-radar-ee/secrets/`; that folder passes the `secret_dirs`
  rules (not hidden, not home or above, not the data home); a crew's `scope` has
  the shape below; unknown keys anywhere are errors.

### A GitLab behind single sign-on

Some GitLab installs answer every request with the company's sign-in page until the caller
has signed in; a token alone does not get through. A person then runs a local sign-in proxy:
a program on their own machine that listens on a loopback address, adds their sign-in to each
request and passes it on. A GitLab forge can name that proxy:

```yaml
forges:
  stand:
    kind: gitlab
    host: gitlab.stand.example
    via: http://127.0.0.1:9849       # the local sign-in proxy; absent: every call goes to https://<host>
```

- `via` is `http` or `https`, on `127.0.0.1`, `[::1]` or `localhost`, with a port, and nothing
  else (no login, path or query). `localhost` is a name: each program (the app, `glab`, git)
  resolves it on its own, to `::1`, to `127.0.0.1` or to one after the other. GitLab forges
  only. It is checked when it is written
  (`PUT /forges/{id}` and `ee-config apply`, both through `forge_from_body`) and again at
  every use: a store edited by hand to another address refuses every call for that forge
  with `via_not_loopback`. It never falls back to sending a token there.
- With `via`, the app's own `glab` calls, the step checkout, a step's `IR_EE_API_URL`, the
  forge's own web address in a step's command (the factory merger's `--url`), a crew's `glab`
  and `git`, the design chat's clone and push, and the app's direct API calls go to that
  address, each with the same role token as before. A chat that is not a crew's is left
  alone: it reaches the forge as the person set up their own `glab` and git (#435, `identities.md`). One module builds every address
  (`backend/ee_via.py`). The stored merger step is not changed: its address is replaced when
  the step starts, so setting or removing `via` takes effect at the next run.
- git may use `http` only for a forge whose `via` is `http`, and no redirect is followed on
  any of these paths.
- A request to a forge's `via` address never goes through an outbound web proxy (`http_proxy`, the
  system's proxy settings): the app's own HTTP calls and every git the app or the shims start
  switch it off for that address, and the step runner starts the factory's merger
  (`factory/factory-merger.py` or `.kcfactory/factory-merger.py`, #72; `merger/factory-merger.py` in the
  factory's own repository, #576) with `--direct`. Such a proxy would otherwise get the
  plain-http request with the role's token. The repository's merger file must know `--direct`
  (the installer's version that has it, or a later one); an older file stops with "unrecognized
  arguments". Nothing changes for a forge without `via`: the merger gets no `--direct`.
- A 401 or 403 that comes through the proxy counts as GitLab's only when its body is
  GitLab's own JSON; anything else is `sign_in_required`. "Remove account" asks once more
  without a token before it takes a 401 as "GitLab no longer accepts this secret", and keeps
  the secret otherwise.
- The app cannot check where the program on that port sends requests on: if it forwards to
  another GitLab than the forge names, that GitLab gets the tokens.
- **When the sign-in has expired**, the proxy answers with the sign-in page or a redirect.
  A page that comes with an HTTP 5xx (GitLab or the proxy failing) is not an expired sign-in
  (#26): the pre-check lets the tool run, and the app keeps glab's own error, so nobody is
  told to sign in again when that would not help.
  For a forge that has `via` the app says so in plain words (code `sign_in_required`:
  "The sign-in page came back instead of GitLab's answer. … Sign in again …") instead of
  `glab returned unexpected output`, follows nothing and retries nothing. Sign in again; the
  next run succeeds. A forge without `via` that answers with a web page says that instead
  (#16): "<host> answered with a web page (a sign-in page) instead of GitLab's answer: from
  this machine GitLab is not reachable with a token alone. …", with no code and no row in the
  needs-you list. Output that is neither data nor a page keeps `glab returned unexpected output`.
  - A page that comes with a 5xx after one of the app's writes (creating, renewing or
    revoking an access token) is the proxy's own error, not the sign-in: GitLab may have
    done the write before the page came back, so the answer says it is not known
    (`made: "unknown"`, `revoked: "unknown"`), as for any 5xx.
  - A crew's or a step's `glab`, and its `git fetch`, `pull`, `push`, `clone` and `ls-remote`
    on that forge's repository:
    the shim first reads `/api/v4/version` through the proxy, without a token. When the
    sign-in page comes back it prints the same sentence and does not start the tool. A
    proxy that is not running changes nothing: the tool reports its own error.
  - The needs-you list shows ONE stopped row for the repository ("Your account": your
    sign-in for the host has expired), in place of a row per account and the merger's.
    The app notes an expired sign-in when one of its own calls meets it and forgets it at
    the next answer that comes through the proxy.
- **Who can reach the port.** A loopback port belongs to nobody. While the proxy is not
  running, any program on the machine can listen on that port and receives the role tokens
  sent to it, the merger's included. The app cannot tell the proxy from another listener.
- `via` is exported and applied like the rest of a forge: `ee-config apply` writes what the
  file says, so a file without `via` takes it off. It names a port on one machine, so take it
  out of a config that moves to a machine without that proxy. The setup page has no field for
  it: `PUT /forges/{id}` without a `via` key keeps the stored one (for the same host), and
  `"via": null` removes it.
- One proxy address serves one forge host: a second forge host with the same `via` is refused
  when written, and both refuse with `via_shared` if the store says so anyway.
- A repository's remote keeps the forge's own address (`https://<host>/…`) in step
  checkouts, design clones and crew worktrees. git is sent to the proxy by a rewrite the app
  adds to each git it starts, and the shims read a repository named by the proxy's address
  (`http://127.0.0.1:9849/group/name`) as the forge's repository, so the rules for a bound
  repository hold for it too. A role's token goes only to the address as `via` writes it. Another
  loopback spelling of that port (`localhost:9849` when `via` says `127.0.0.1:9849`, the
  other address family) is judged the same way and is given no token; a `glab` call that
  names such a spelling is refused, since glab sends a full address as written.
- Known limit: a proxy whose own answer to an expired sign-in is a 401 or 403 with JSON that
  has `message` or `error` cannot be told from GitLab's; the app then reads it as GitLab's.
- Not covered: GitHub.

### A GitLab that takes git over SSH only

Some GitLab installations refuse every git operation over HTTPS, with or without a token, and
take git only over SSH with a person's own key. A role's token cannot fetch or push there. A
GitLab forge may then carry one more setting (`backend/ee_git_ssh.py`):

```yaml
forges:
  work:
    kind: gitlab
    host: gitlab.example.com
    git_ssh: git@ssh.gitlab.example.com   # user@host, with :port when it is not 22
```

- **What goes where.** Every git the app or a shim starts for that forge (the step checkout, so
  the merger's fetch; the design chat's clone and push; a crew's and a step's git; an agent's
  read) goes to `ssh://<git_ssh>/<project>.git`, by a rewrite added to that git. The remotes keep
  `https://<host>/…`, as with `via`. The API and `glab` are unchanged: each role's own token,
  through `via` when the forge has it. `via` is not used for git of such a forge.
- **Whose git it is.** SSH signs in with your own key, so the code host sees **every fetch and
  every push of the app and of every crew as you**. No role's token ever goes to git on that
  forge, and removing a role's account does not stop its git. What still runs under each role's
  own account: merge requests, comments, labels, approvals and the merge itself. A merge request
  is still opened by the crew's account, so it is not yours to have authored, and the commit's
  author is still the crew's name.
- **Where ssh goes.** For a crew, a step and an agent's read of a connected repository, ssh is
  started for the stored user, host and port, whatever the caller named, and only for one git
  service on one repository.
- **What the code host can no longer tell apart.** A rule on the code host that says who may
  push cannot tell a crew from you. The shims let a crew or a step reach only the projects of
  its own bindings over SSH, and let an agent read a connected repository and never write to
  it; that holds for git that goes through the shims, like every rule of theirs
  (`identities.md`, Limits). So for such a forge the access check asks for more: **nobody may
  push to the default branch directly** (Protected branches, Allowed to push and merge: No
  one). Until then `forge_gate` is `missing` and says so, also on a gateway that has no merger
  (it is then read as you). Merges are not affected: the merger
  merges through the API.
- **The access check** reads the repository once over SSH (`git ls-remote`). When that fails,
  it says why in a sentence: `sign_in_required` when no key was accepted, else `git_ssh_failed`
  (the host key is not known on this machine, or the SSH host cannot be reached).
- **Your key.** The app's git runs `ssh -o BatchMode=yes` with a short connection timeout: a
  key that is missing, expired or asks for a passphrase fails at once and nothing waits for
  you. ssh reads your own home folder (`~/.ssh`), so a key file there, with its certificate
  when the code host uses one, is enough; an SSH agent (`SSH_AUTH_SOCK`) is passed on when the
  gateway has one.
- **When your sign-in expires.** Where the key or its certificate is renewed by your sign-in
  and lasts some hours, an expired one is the daily case, the same as the expired sign-in of
  `via`: **git and the API of that code host both stop until you sign in again, and continue
  after it**; nothing is lost. The app says `sign_in_required` in one sentence, never git's own
  error: the access check, a step's run, and the needs-you list, which shows the one "Your
  account" row of an expired sign-in in place of a row per account. A crew, a step and an
  agent get the same sentence before their git starts: the shim signs in to the SSH address
  once (`ssh -T`, no repository asked, five seconds to connect and ten at most) and does not start git when no key
  is accepted. The row goes when a git of the app over SSH works again.
- A value that is not `user@host[:port]` is refused when written. A store edited by hand to
  another value refuses that forge's git (`git_ssh_invalid`); it never falls back to HTTPS with
  a token.
- Saving a forge from the setup page keeps `git_ssh` (the page has no field for it);
  `"git_ssh": null` removes it. Nothing changes for a forge without it.
- Not covered: GitHub.

### What reconcile creates

In this order; each item is one change record. `own_logins` and `gateway` come
first: the add-only logins must be in place before any binding, or binding B's
merger could count a retired crew's approval as a person's. A config file with a
`gateway` key is `config_invalid` (#568: the triager and the merger are switched per
repository, `merger_off` and `triager_off` on a binding).

| Kind | Store | Create | Update | Key |
|---|---|---|---|---|
| `own_logins` | the merger's `own-logins.json` | a host the file has no entry for | add the config's logins it lacks (never removes one) | host |
| `release_look` | `<app data>/ee-release-look.json` (#602, `ee_release_notice.set_look_every`) | the file's `release_look_secs` where none is set | replace the value | `gateway` |
| `shims` | `~/.issue-radar-ee/bin`, `shims.json` (through `POST /shims/install`'s service) | install | rewrite when the real `glab`/`gh`/`git`, the role store, the crew workspace (`workspace_root`) or the launcher changed | one |
| `secret_dir` | `roles.json` `secret_dirs` | the config's folder, only when a `file` credential is in it | never | path |
| `credential` | `roles.json` `credentials` | add | replace spec (a bundle: also the value) | ref |
| `forge` | `roles.json` `forges` | add | replace roles, fallback | id |
| `binding` | app store (`POST /connect` service) + `roles.json` `bindings`, through `put_binding` | connect the repository | roles, crew map, authors, reconnect | id |
| `tracker` | `trackers.json` | add | merge `url`, `project`, `primary` and the named `roles` into the entry (other keys, such as a key file path, stay); an explicit `{kind: forge}` removes the binding's Redmine entry; no `tracker:` key leaves it alone | binding id |
| `settings` | the repository's crew settings (`crew_store.write_settings`) | | the keys the file names | binding id |
| `crew` | crew store (`POST /crews`, `PUT /crew`, `POST /crew/pause` services) + `roles.json` crew map | create, then pause state; `account: new`: then its own account (`POST /accounts/create`'s service, GitLab) | name, scope, model, extra prompt, workspace, paused, auto_merge (only when the file names it); `retired: true`: retire (#582) | (binding, name) |
| `step` | `<app data>/steps.json` (through `ee_steps.put_step`) | add | replace | (binding, step) |

**Crews made and retired by the file (#582).** A new crew with `account: new` is
created and mapped as any crew, then gets its own account as the page's "Add a crew"
makes it: on GitLab an access token made with the person's `operator` token
(`ee_account_create.accounts_create`); on GitHub the crew is made without one and its
plan row names the repository's Crews line (`#/settings/repo?repo=github:<host>:<path>`),
where one Apps pass makes the Apps of every new crew. The plan row of a new crew says
what it takes, its model, whether it starts working and "one more agent that wakes on
its own". An existing crew keeps the account it has; the file never moves it to another. When
GitLab refuses the account, the crew stays, paused and without one, and the next apply of
the same file plans `update crew` with `fields: [account]` and makes it.
`retired: true` first reads the crew's work log with the strict reader: a log that cannot be
read is `ledger_unreadable` and changes nothing (the plan row says so). Then it pauses the crew, releases its claims as the crew (`ee_remove._release_claims`),
removes its account (`POST /accounts/{ref}/remove`'s service) when nothing else uses it,
then retires its record (it survives, as on the page) and takes it off the binding's crew
map. A claim not released (`claims_not_released`) or an account not removed stops apply
there with the crew paused and live, so the same file applied again retries. An account
the triager, the merger, a forge role or another crew uses is kept, and the row says so.
A file that keeps the retired crew's own account under `credentials` makes it again on the
next apply (`create credential`), so a retire entry goes with taking that line out.
On a repository whose issues are in Redmine a retire entry is `tracker_not_supported` and changes nothing, as
the repository's removal is: its claims there are not released yet.
A crew already retired, or not here, is a `noop`; a retire entry takes no issue, so the
`scope_outside_factory` check skips it.

`secret_dir`, `credential` and `forge` changes are written in ONE save of
`roles.json`, so a store never has credentials without a forge. A secret typed on
the setup page stays on disk when the file gives its reference another source
(`PUT /credentials` would remove it; reconcile never deletes). A crew is created
paused and mapped to its credential with a second `put_binding`. Reconcile sets a
crew running (a new crew without `paused: true`, or a paused one the file says
`paused: false` for) only after binding verify passed for it; with `--no-verify`
it stays paused and the record says so. A crew of the file that verify flags (a
Maintainer token, a login shared with the merger) is paused. After a pause or a
withdrawn auto-approval reconcile revokes the crew's execution. After a change of
anything the nudge text shows (the crew's name, scope, `max_open`, `auto_merge`,
extra prompt, model, triage model or model hold, or the binding's
`crew_writable_labels` or `needs_human_label`) it
refreshes the armed loop, as the crew routes do (#146).

Settings are written through the crew store. `crew_idle_secs` (the crews' fallback
idle interval, `wake.md`) must be a whole number of seconds from 15 to 86400; any
other value is a config error, not a silently clamped number. A repository with no value
of its own has the store's default, 86400 (#611, `wake.md`, the stall check), whether the
dashboard's Connect or a config file brought it; a stored value is kept. A crew's loop takes
the interval at the watcher's next pass, also a loop that was just started (it is
armed with the default first). A `crew_idle_secs` left in a repository's settings
file by an older build takes effect again with this build (`wake.md`, upgrade note).
`release_channel` must be an address `ee_release.check_address` takes (release.md); it
has no default, so `export` writes it only for a repository that has it.
`crew_wake_on_new_work` (#455) is upstream's switch for the watcher's new-work wakes
(`scope-label`, `new-issue`, `wake.md`), a JSON bool. EE ships it **on**, where upstream
ships it off: EE's crews take few idle turns (`crew_idle_secs` is often a day), and the
wake is what brings a new issue in a crew's scope to it; off, that issue waits for the
next idle tick.

**Scope.** A crew's `scope` is a label name or a flat list of conditions, with the
entry `"||"` for OR between its neighbours; rows with no `"||"` between them are
joined by AND, and AND binds tighter (#147, `crew_scope.py`, `triage.md`). The list
is read as blocks joined by OR, and inside a block every row must hold:

| Entry | Holds when the issue |
|---|---|
| `bug` | has the label |
| `!blocked` | does not have it |
| `tier::*`, `!tier::*` | has (does not have) a label that starts with `tier::` |
| `"||"` | (not a condition) OR between the rows before and after it |
| `[tier:T1, tier:T2]` (a list inside the list, the form before #147) | satisfies any one of them; each may be a name, `!name` or `name*` |
| `"("` ... `")"` | (not a condition) bracket a group, read by the same rules; groups nest to any depth (#381) |

```yaml
scope: [tier:T1, "!blocked", "||", tier:T2, "!blocked"]   # T1 or T2, and not blocked
scope: [[tier:T1, tier:T2], "!blocked"]                   # the same, in the form before #147
scope: [urgent, "(", tier:T1, "||", "(", tier:T2, "!blocked", ")", ")"]   # urgent and (T1 or (T2 and not blocked))
```

**A scope inside `factory.yml`'s (#535).** When the repository's `factory.yml` has
`scope.mode: own`, as the last step run read it at the head of the default branch, the
factory works only issues labelled `scope.label`. Saving a crew whose scope can take an
issue without that label (`POST /crews`, `PUT /crew` with `labels`) is refused with 409
`scope_outside_factory`, which names the label (`label`) and the block that does not require
it; every OR block has to name the label itself (a prefix condition does not count). A crew
that already has such a scope keeps it: `GET /crews` and `GET /crew` give it a `scope_problem`,
the Crews page shows that sentence in its row, and the binding's Verify has the problem
`crew_scope_outside_factory` (role `crew:<id>`). In full mode, or before a step run has read
`factory.yml`, nothing is checked. `ee-config plan` and `apply` check a crew the file creates, or
whose scope it changes, the same way before anything is written: an `error` row
`scope_outside_factory` (`ee_config._scopes_outside_factory`; `crew_routes.scope_outside_factory`,
`crew_scope.outside_label`).

**The gateway puts a triager inside it; any other crew has "Fix scope" (#573).** Each time a step
run keeps a repository's facts (`ee_needs_you.remember_repo_facts`) and finds `scope.mode: own`,
every crew of the repository with the triager's role (`ee_triage`, whatever its name) whose scope
can take an issue without the label gets the scope a new triager gets: the label with "no tier
label", or the label with `factory::for_triage` (`ee_scope_fix.narrow_triagers`,
`ee_scope_fix.triager_scope`). That writes one audit line (`issue_radar_ee.crew.scope_narrowed`)
and a note in `<app data>/scope-notes.json`; `GET /crews` and `GET /crew` give it as the crew's
`scope_note` ("Scope narrowed on `<date>`: … Was: `<old>`. Now: `<new>`."), shown in its row until
`POST /crew/scope-note/dismiss` drops it. A scope already inside, full mode and a crew with another
role are left alone. Any other crew with a `scope_problem` has "Fix scope" in its row:
`POST /crew/scope-fix` answers `{was, now, label}`, `now` being the scope with the label added to
each alternative (`crew_scope.with_label`), and with `apply: true` and that `now` it stores it as an
ordinary edit (409 `scope_changed` when the scope moved since, 409 `scope_inside` when there is
nothing to fix). A triager whose scope is one the product gave it ("no tier label", by name or as
`!tier::*`, with or without `factory::for_triage`) gets the new triager's scope; any other triager
scope gets the label added to each alternative, so a restriction a person added stays
(`ee_scope_fix.narrowed_triager_scope`). Nothing is narrowed when no tier label was read. Both
writes recompose a live crew's cached prompt, as an edit does. The plan of the factory's merger (#708, `merger.md`) does the
same for every existing wide triager in its plan (note `triager_scope_narrowed`,
`summary.triager_scopes`, the first also as `summary.triager_scope`). A config file that still
declares a triager's old, wider scope is refused by `ee-config apply` with `scope_outside_factory`
after the gateway narrowed it: write the narrowed scope into the file. Widening a scope when a repository goes
back to full mode is not done (`tests/ee/test_ee_scope_fix.py`).

#381: a scope is a tree (`crew_scope.tree`, `tree` in `ee/scope.ts`). A node is a
condition or a group that joins its children by AND or by OR. A list with no bracket
is the tree of its blocks: `[a, b, "||", c]` is `(a and b) or c`, and an any-of entry
is an OR group. A group with no condition in it is dropped like an empty block, so an
empty group never widens a crew; a `"("` with no `")"` closes at the end and a `")"`
with no `"("` is skipped. No label may be named `(` or `)`. Groups nest at most 32
deep (`crew_scope.MAX_DEPTH`): apply refuses a deeper scope, the editor offers no
deeper group, and a deeper stored scope takes no issue and is named in the warning.

So `scope: [tier:T1, tier:T2]` asks for both labels on one issue, which matches
nothing; write `[tier:T1, "||", tier:T2]` for either. An empty scope is every open
issue; a `"||"` at an end or twice in a row leaves no empty block (it never widens
a crew to every issue). Export writes the new form: it spreads an any-of entry out
into blocks with the same answer for every issue (`crew_scope.to_rows`; `[[a, b], c]`
becomes `[a, c, "||", b, c]`, and a block that a smaller one covers is dropped). A
scope that would need more than 64 blocks keeps the old form, which every reader
still reads.

The store keeps both forms, on purpose (#154). A release before #147 reads a `"||"`
row as a label the issue must carry, so after a roll back to such a release a crew
whose stored scope has one takes no issue at all, and nothing says why. So apply
stores `crew_scope.to_stored`: the form before #147 whenever it says the same (the
crew editor stores the tree as entered since #381, below). A scope with no OR is stored as its
rows; one with an OR is written as entries that all must hold, each "any of"
(`[a, b, "||", c]` is stored as `["a || c", "b || c"]`). Only a scope that would need
more than 64 such entries keeps the new form. Plan and apply compare scopes by
meaning (`crew_scope.same`), so a store in either form plans no change for the same
scope: a crew stored in the new form before #154 keeps it until its scope changes.

The crew editor stores the tree as entered (#381, `entries` in `crew_scope.py` and
`ee/scope.ts`): in the form before #147 when that form says it as entered, an AND of
conditions and OR groups of conditions (`a and (b or c)` is `["a", "b || c"]`), so
such a scope still reads the same after a roll back. Any other tree is stored with
`"||"` and brackets: `(a and b) or c` as `[a, b, "||", c]`, which a release before
#147 does not read, and a tree with a bracket, which a release before #381 reads
wrongly: it takes each `(` and `)` as a label the issue must carry and splits the
list at every `"||"`, so a piece that holds a bracket matches nothing, while a piece
between top-level `"||"` with no bracket still matches as before. So that no piece
inside brackets is free of one, every child of a bracketed OR but its first and last
is stored in brackets of its own (`a and (b or (c and d) or e)` is
`[a, "(", b, "||", "(", c, d, ")", "||", e, ")"]`; a lone condition there, as in
`"(", c, ")"`, reads back as that condition). So such a release never takes an issue
the tree would not take; it may take fewer. Apply keeps `to_stored` above: a config file holds
no tree as a person drew it, and its form before #147 is the safe one for a roll back.

Plan and apply warn (`scope_never_matches`, in `warnings`) when the names alone show
that no issue can be in scope: in every block between the ORs, a label required and
excluded, two labels of one family both required (same text up to the last `:`), or
an any-of entry whose alternatives are all ruled out by the plain entries (two
any-of entries are not checked against each other). It is a warning, not an error:
only GitLab's `key::value` labels are exclusive for certain, so for a `key:value`
family the text says "if". A label name cannot contain ` || ` and cannot be `||`
itself. Nesting a list deeper, or an empty inner list, is a config error.

A triage crew (`role: triager`, T17, `triage.md`) is a crew like the others,
mapped in `roles.json` to the binding's triager reference. Its record's
`extra_prompt` is a fixed do-nothing text, and its `prompt_file` goes into
`<app data>/triage-crews.json` (written before the new crew can run). A changed
`prompt_file` is an `update` with field `prompt_file`; a crew that stops being a
triage crew loses the entry and the do-nothing text. Export writes it back as
`role: triager` with its `prompt_file`, no credential and no `extra_prompt`. A crew
of the file whose triager verify flags stays paused.

`workspace_root` is the shims' crew workspace (`shims.json` `crew_ws`): a
crew's commands are recognised as the crew only under it, and only in a crew's own
directory (`identities.md`, "Shims"), so other folders there are left to the owner. It is refused when it
is the home folder, hidden, `~/Library`, `~/.issue-radar-ee` or the data home. A
file without it keeps the workspace the shims have; the app's start keeps it too.

No `paused` key means the default: the crew runs. A crew ee-config paused
itself (reason `paused by ee-config`: created, flagged by verify, or applied with
`--no-verify`) is set running by the next verified apply; a crew a person paused
stays paused.

The crew's id (`c_…`) is created by the app; reconcile remembers the name → id map
in `<app data>/config-state.json` and also matches an existing crew by name on the
same binding, so a crew made by hand with the same name is adopted, not duplicated,
and a crew renamed by hand is renamed back.

**A move's crew ids** (#311, design `move-carries-state`, step 2). `POST /config/apply` and
`/config/plan` take `crew_ids_path`, the absolute path of a crew ids file in the shape of
`config-state.json`: `{"version": 1, "crews": {"<binding id>": {"<crew name>": "c_<8 hex>"}}}`
(`ee-config apply <file> --crew-ids <ids file>`). A crew the apply makes gets the id the file
names, so its slot is `crew-<id>` and its carried ledger and its claims on the code host stay
its own; a crew the file does not name gets a new id. Checked before anything is written, and
nothing is applied when one fails: an id of another shape, or one named twice, is
`crew_id_invalid` (400); a binding or crew the config does not have is `bad_request` (400); an
id any crew of this data home holds, or a crew of that name here with another id, is
`crew_id_taken` (409). A second apply with the same file is all `noop`, since those crews
already have those ids.

Reported `unmanaged` and left alone: credentials, forges and bindings in
`roles.json`, live crews of a file binding's repository, connected repositories
without a binding (`repo`) and `trackers.json` entries, when the file does not name
them. A crew the file does not name keeps its credential mapping. The row's detail says
so: `exists, not in this file: left as it is` (a repository: `connected, no binding`).
When there is at least one such row, the table `ee-config` prints has one line after
the rows: `<n> not in this file: apply does not change or remove them.` (#395). The op
`unmanaged` and the count `unmanaged=<n>` stay as they are.

Verify: with `verify: true` (default) on apply, reconcile runs
`POST /bindings/{id}/verify` for each binding after writing it and reports problems
as `error` records; its warnings go into `warnings`. A crew created in this apply
that verify flags stays paused. Plan makes no forge call.

### Result shape

`POST /config/plan` and `POST /config/apply` take `{"path": "/abs/file.yaml"}` (the
gateway reads the file) or `{"config": {...}}` (the document as JSON: no folder, so
no relative `path:`, no bundle and no `secret_dirs` entry). Apply also takes
`"verify": false`. With `Accept: text/plain` the answer is the table `ee-config`
prints, its last line the counts. Otherwise:

```json
{"applied": true,
 "changes": [
   {"op": "create", "kind": "crew", "id": "stand-calc/Alpha"},
   {"op": "update", "kind": "settings", "id": "stand-calc", "fields": ["crew_writable_labels"]},
   {"op": "noop", "kind": "forge", "id": "stand"},
   {"op": "unmanaged", "kind": "crew", "id": "stand-calc/Old", "detail": "exists, not in this file: left as it is"},
   {"op": "unsupported", "kind": "shims", "id": "shims", "detail": "this build has no shims; nothing written"},
   {"op": "error", "kind": "binding", "id": "stand-calc", "error": "role_too_privileged",
    "role": "crew:c_16218cc3", "detail": "ee-crew-alpha has access level 40 (Maintainer or more) on ee-probe/calc"}],
 "counts": {"create": 1, "update": 1, "noop": 9, "unmanaged": 1, "unsupported": 1, "error": 1},
 "unverified": 1}
```

`unverified` counts the `error` rows of the binding verification that runs after the writes
(#17). When `applied` is true and `unverified` equals `counts.error`, everything was applied and
only that check failed.

`op`: `create`, `update`, `noop`, `unmanaged`, `unsupported`, `error`. Apply stops
at the first `error` of a write (that record keeps the `planned` op) and lists the
changes it did not reach with `"attempted": false`; a rerun continues, since
everything before it is now `noop`. A config that fails validation writes nothing
and answers `config_invalid` with `problems: [{path, message}]`. No answer, error
or log line carries a secret value.

`GET /config/export` (`?format=yaml` for YAML) returns the current state as a
version 1 document with absolute secret paths and the crew names, no values, so
`plan` of an export is all `noop`. `workspace_root` under the home folder is
written as `~/...`, so the file fits another machine. `glab-config` credentials
(migration only), bindings without a project and crews the schema cannot express
(a long name, a label pattern) are left out; they show as `unmanaged`.

An unreadable `steps.json` stops only the steps (T7 review 3). Plan and apply report
one `error` (`config_invalid`, naming the file to fix or remove by hand) on each step
of the file, or on `step steps.json` when the file names none, and reconcile the
rest. The plain export leaves the steps out and says so: the YAML export starts
with a `# Not carried:` line, and both formats send the `X-Issue-Radar-Not-Carried`
header. `export-bundle` refuses (`409 config_invalid`, no file written): a bundle
moves the config to another gateway, which would then run no merger. Apply never
overwrites the broken file.

### Moving a config to another gateway: the bundle

`POST /config/export-bundle {"path": "/abs/new-file.yaml"}` (`ee-config export
--with-secrets -o <file>`) writes ONE new file, mode 0600 (`O_EXCL`: an existing
file is never overwritten), in the home folder or a folder that passes the
`secret_dirs` rules. It
starts with a warning header naming what it carries, then the config with every
`file` credential as `{kind: bundled}` and a `secrets:` section with their values.
Other kinds (`env`, `keychain`, `aws-secretsmanager`, `github-app` specs) are kept as
specs and read from their own source on the target; the header lists them. The
answer names references only.

**People's tokens stay home (T19).** A credential that only `operator` names (on a
forge, a binding or a Redmine tracker) is a person's token. The bundle leaves it out
by default: it is written as `{kind: not-carried}`, gets no value, and the header
line `# People's credentials: not carried: ...` names it. The reason: crews on the
target run as the same OS user and could read the token, and an approval made with
it counts as human. `--include-human-credentials` (`"include_human_credentials":
true`) carries it anyway, and the header and the command print a warning. The
answer lists `human_left_out` or `human_included`. A reference the operator shares
with another role (a Redmine tracker key; the config and setup routes refuse the
other cases) stops the bundle with `config_invalid` unless the flag is given.

On the target, `{kind: not-carried}` becomes the same spec in `roles.json`. It gives
no token, so the operator role is refused there (`credential_not_carried`), never
run under the owner's login: dashboard actions that call the forge fail with
`credential_not_carried` and a hint to act on the code host, and the "recorded as"
line says the person's actions are off. The dashboard's reads (`GET`) for that
forge's host (any forge when a request names no host) run as `automation`, so the page
still shows the repository; "assigned to me" and the repository permission badges
then show the automation account's view until the person's token is set. Only the
forge-level operator is looked at, as for every dashboard request; an operator set on
one binding is not.
The merger counts approvals made on the forge as before (`merger.md`). Binding verify
reports `credential_not_carried` for the operator as a warning, not an error (its
login is not read there, so `operator_login_shared` is checked only where the token
is), and the connect read of `ee-config apply` runs as `automation`. `GET /setup/check` lists the
warning `credential_not_carried` for every role credential of kind `not-carried` that a binding
uses, the operator's included, until a value is entered (#235): step 8 of a move reads it there.
The person can enter their
own token on the setup page; a later apply of the bundle keeps it (`noop`, "kept: not
carried in the file"). Only `operator` may name a `not-carried` credential
(`config_invalid` otherwise). `PUT /credentials` refuses the kind.

**A bundle for an added gateway (operation C, #194, #568).** `ee-config export --with-secrets
--second-gateway -o <file>` (`"second_gateway": true`) writes a bundle for another gateway of
the factory. No forge, no binding and no Redmine tracker in it names a `merger` or a `triager`,
every binding has `merger_off: true` and `triager_off: true`, and it drops every credential
nothing names after that (the merger's token or vault reference, a GitHub App and its private
key, the triager's token) with its value; the answer's `not_carried` lists them. No crew
travels (#387): every binding's `crews` is empty, each crew's token is dropped the same way
(listed as "a crew's: the added gateway makes its own crews"), and the added gateway's crews
are made there with "Add a crew". The file starts with the line `# Second gateway: merger and
triager not carried`. A bundle of an earlier release names a `not-carried` mark as the merger
and the triager; this release reads it as the start-up migration does: the references go, that
role is off on each binding, and the mark is dropped once nothing names it
(`ee_config._drop_legacy_marks`). The operator's token stays out as in every bundle; `second_gateway` with
`include_human_credentials` is 400 `bad_request`. Without the flag a bundle is as before.

On the gateway it is applied on, each repository then has three rows in its "Merging and
triage" block (`ee_role_rows`): the app's account, and a merger and a triager with no account,
which show "Create" and the field to paste a token. Nothing marks that gateway as "added": it
merges and triages a repository exactly when that repository's row has an account of its own
there and its switch is on (`ee_gateway.role_here`, "Two gateways on one binding" below).
There is no gateway-wide switch and no "This is an added gateway" line (#568).

**Past own logins travel (T19).** Export (plain and bundle) carries the merger's
`own-logins.json` as `own_logins: {host: [login]}`, and apply adds those logins to the
target's file before anything else is written (never removes one; `own_logins`
record, `own_logins_unreadable` when the target's file is broken, which stops the
apply). A crew retired before the move then still never counts as a person on the
new gateway. To forget a login, remove it on every gateway: an older bundle applied
again brings it back.

`ee-config apply <bundle>` on another gateway takes it whole: the values go into
that gateway's own `~/.issue-radar-ee/secrets/secrets.yaml` (0600, directory 0700,
existing keys kept), each credential becomes `{kind: file, path: <that file>, key:
<ref>}`, and the bundle's folder is not registered in `secret_dirs`. A bundle is
refused unless only its owner can read it (0600 or 0400), and only by path (`{"config": ...}` with `secrets`
is `config_invalid`). Plan of the same bundle afterwards is all `noop` (values are
compared in the gateway, never shown). Binding ids are carried as they are; crew
ids are minted per gateway and matched by name, except in a move: `install.sh factory config
--as moved --state <pack>` passes the state pack's crew ids (`crew_ids` of its `MANIFEST.json`,
the same binding → crew name → id map) as `--crew-ids`, so the crews keep their ids (above). Both gateways may stay up (next
section); each repository's Merging and triage block on each gateway says which one merges
and triages it.

A Redmine tracker carries `url`, `project`, `primary`, `open_status`,
`closed_status` and the roles that name a reference. A role whose key is a key
file path cannot travel: export leaves it out, and the bundle header and the
answer's `not_carried` name it (`tracker <binding> <role>`).

The target gateway needs the forge host in its `dashboard.gitlab_hosts` first, as
for any GitLab forge. Each gateway has its own EE home (`identities.md`, "Shims"):
a second gateway of the same OS user with another `KIROCREW_HOME` writes the values
into `~/.issue-radar-ee/gw/<hex>/secrets/secrets.yaml`, its shims name its own
`roles.json`, and its steps check out into its own folder.

### Two gateways on one binding (T22)

Plan: `docs/design/v0.1.md`, task T22 and decision 18 (the T19 lease is removed).
Built in `backend/ee_gateway.py`.

Both gateways that applied the same bundle stay up, and both run their crews.
The crews share the issues through the claim protocol of the crew brief: a claim
comment with its marker and the label `crew: in progress`; when two crews claim at
once, the lowest comment id wins and the other yields; a dead claim is taken over.
Crew ids are minted per gateway, so the two crews of one name claim under different
ids. A new issue can wake a crew on both gateways in the same minute; the claim
decides which one works it.

**Who merges and who triages (#568).** The triager and the merger are not shared through
claims. A gateway merges a repository when that repository's merger row has an account of its
own there (a credential on the binding or its forge that is not `not-carried`) and "Merges here"
is on (`merger_off` not set); it triages it when the triager row has one and "Triages here" is on
(`triager_off` not set). Nothing else decides it (`ee_gateway.role_here`): there is no
gateway-wide switch, and `merger` and `triager` never fall back to `automation`
(`identities.md`, rule 3). A repository connected on any gateway starts with both off; go-live
turns them on in its Merging and triage block (`PUT /bindings/{id}/merger` and `/triager`).

| Set with | Shown by |
|---|---|
| the repository's Merging and triage block, `PUT /bindings/{id}/merger {enabled}`, `PUT /bindings/{id}/triager {enabled}`, `ee-config repo <binding> merging\|triage on\|off` (the same routes) | `GET /bindings/{id}/roles` (`on`, `switch`, `why_off`) |
| `merger_off` / `triager_off` on a binding in a config file: `true` off, `false` on through the same routes and checks (a refusal leaves it off: a `switch` line `unsupported` with its code, and a warning; the rest of the file is applied; a bundle writes `false` only where the role runs and, for the merger, merges now) | `GET /repos/state`, `GET /setup/check` |
| | `GET /gateway` → `merges`: how many repositories this gateway merges (`null` when the role store cannot be read); `ee-config gateway` prints `merges: <n> repositories`. `merger_accounts`: how many it holds a merger account of its own for, "Merges here" on or off (`null` likewise); after `merges: 0 repositories` `ee-config gateway` prints `merger accounts: <n>` when it holds one, and such a gateway is still the first gateway (review of !611) |

`PUT /gateway {"triager": ..}` or `{"merger": ..}` is 400 `bad_request` ("the triager and the
merger are switched per repository, in its Merging and triage block on the Setup page"), and
`ee-config gateway triager|merger on|off` exits 2 with the same words.

**The migration (#568).** A gateway of an earlier version kept `"triager"` and `"merger"` in
`gateway-switches.json` and could carry the "added gateway" mark (`merger` and `triager` naming a
`not-carried` credential). At its first start on this version, once (`ee_gateway.migrate_role_switches`,
from the app's start hook), it keeps what it did:

- a role switched off for the gateway: every repository's switch for it is off;
- a row that named the mark: the reference goes and its switch is off; a Redmine tracker key
  (`trackers.json`) that named it goes the same way, and its repository's switch is off; the
  mark's credential goes once nothing names it, a tracker key included. `trackers.json` is
  written just before `roles.json` and put back when that save fails, so both change or neither;
- a merger or triager with no account of its own that ran on automation's account: its switch
  is off, and it is named in the record as needing an account of its own;
- then the two keys leave the switch file.

The record is `<app data>/role-switches-migrated.json` (`{"version": 1, "at", "triager_off": [binding],
"merger_off": [binding], "mark_removed": [{"binding", "role", "tracker"?}], "needs_account": [{"binding", "role"}]}`);
its presence means done. Just before `roles.json` is saved the same report goes to
`role-switches-migrating.json`; a start cut off between that save and the record merges it into
the next start's report, so what the first start changed is still named, then the file goes. `GET /gateway` answers it as `migrated`, and `ee-config gateway` prints
`needs an account of its own: <role> of <binding>` for each `needs_account` entry. A role store
that cannot be read is left for the next start. Until the migration ran, a switch file that still
has the two keys is read as valid and the keys are ignored.

**Which gateway answered.** With two gateways on one machine (your own and a
sandbox), a command reaches the one its `--port` and `--home` name, or the ones
left in the shell as `KIROCREW_PORT` and `KIROCREW_HOME`. So every answer says
where the gateway's state (its switch file) is kept:

- `ee-config` prints `ee-config: gateway on port <n>` first (stderr);
- `ee-config gateway` prints `file: <switch file>` and, while no file exists,
  `file not written yet` (`file`, `written` in `GET /gateway`);
- `ee-config gateway` prints `layouts: [legacy, kcfactory]` (`layouts` in `GET /gateway`, #72): the
  folders of the installed factory this build reads. The upgrade's move to `.kcfactory/` checks it
  first;
The switch file belongs to this gateway: export never writes it and a bundle never
carries it. A file that cannot be read counts as stopped and `GET /setup/check` reports
`gateway_switches_invalid`; fix or delete it.

- A repository not triaged here: its triage crew (`triage-crews.json`) gets no wake, no
  loop and no Wake now (409 `triage_off`, or `triager_no_account` when its row has no
  account); the watcher's pass revokes it, and a turn that starts anyway reads its crew as
  paused (`GET /crew` for the crew itself answers `paused_reason`; the record is not changed).
  Its `triager` step does not run. Other crews are not touched.
- A repository not merged here: its `merger` step does not run on the schedule, Run now answers
  409 `merging_off` (or `merger_no_account`), and the old merger sweep skips it.
- While the shims could not be installed (`shims_start_failed`), no bound
  repository is worked here: no step, no crew wake (Wake now: 409
  `shims_start_failed`). Repositories without a binding are worked as before.

**Stop, Hard stop and Resume** (#166, `docs/designs/gateway-stop.md`). One control
per gateway that stops everything the factory does here and starts it again. Chats
a person opened (a design chat, Investigate) are never stopped, and a second gateway
on the same binding is not stopped either.

| Action | Set with | What happens |
|---|---|---|
| Stop | `ee-config gateway stop` (`carrier pause`), "Pause" on the Overview or in "This gateway", `PUT /gateway {"stopped": true}` | nothing new starts here; a crew turn that is running ends on its own |
| Hard stop | `ee-config gateway hard-stop` (`carrier pause --force`), "Force pause" (asks once), `PUT /gateway {"stopped": true, "hard": true}` | Stop, and (on a core with `stop_slot_turn`) every running crew turn is ended now: the core's stop function (`stop_slot_turn`) once, and again after 20 s for a turn that is still running; the crews' sub-agents are cancelled; a running `command` step's process group gets SIGTERM, then SIGKILL, and its run is logged `stopped`; a `builtin` step (the merger) runs to its end |
| Resume | `ee-config gateway resume` (`carrier resume`), "Resume", `PUT /gateway {"stopped": false}` | the Stop keys are removed and the watcher runs a pass at once, in which a live crew the sweep did not wake gets a turn only when it holds an item in a working phase (`#N: you hold it in <phase>; the factory was resumed`, #653); an idle crew gets none, and the wake repeats each pass until its turn starts |

`ee-config gateway --running` (#575) asks a running gateway what runs now, with
`GET /gateway?running=1`, and after the usual lines prints one more,
`running: <crew> (#<issue>), ..., the <step> step`: each crew whose turn runs, with the
issue it works when it has one, and each step that runs; nothing when nothing runs or the
answer has no `running`. Names are cut to 80 printable characters. `carrier pause --force`
and `carrier upgrade --force` read it before they cut, to name what they cut.

The state is in the same switch file: while stopped it has `"stopped": true`,
`"stopped_by"` (`<login> via dashboard` or `<OS user> via ee-config`, at most 255
characters; #337: on a local gateway the dashboard's `<login>` is the person's code host
login, the one every `operator` account of the gateway read at its last check, and
"the person signed in to the dashboard" when none or several are known, never the
machine's user; the Overview shows it as "<login> on the dashboard" or "a terminal on
this machine (user <OS user>)"; the Stop a drain makes, `the drain asked by <who> via <where>`,
shows as "the drain asked by" and then the same reading of `<who> via <where>`, #790) and `"stopped_at"` (`%Y-%m-%dT%H:%M:%SZ`); while running none of the
three keys is there, so an older EE still reads a running gateway's file. All three
or none: any other mix makes the file invalid. A second Stop keeps the first
`stopped_by` and `stopped_at`. The state survives a restart and an update. A
repository's switch never resumes, and a config file cannot carry `stopped`
(`config_invalid`). A file that cannot be read counts as stopped: Resume then
answers 409 `gateway_switches_invalid` and writes nothing, Stop rewrites it.

While stopped: every crew of this gateway reads `the factory is stopped on this
gateway` (`ee_gateway.REASON_STOPPED`, checked before the triager and the shims):
Stop stands down every crew whose turn is not running before it answers, the
watcher's pass wakes none and revokes again, a turn that starts anyway reads its crew
as paused, and the one place a crew turn starts (`_capped_run_chat`) starts none, so
a prompt queued before Stop is dropped. Wake now answers 409 `gateway_stopped`; no
step runs, nor the old merger sweep, and Run now answers 409 `gateway_stopped`
once the request and the step are checked (a malformed body is 400, an unknown step 404)
and before the shims, `merging_off` and the switches (`ee_steps._post_run`). A step decides
to start and registers what it starts as one action with Stop's write
(`ee_gateway.starting`, the lock `ee_gateway.transition`, #226): a `command` step's process
is in `ee_steps._procs` before Stop writes, so Stop counts it as finishing and Hard stop ends
it, or the step sees the stop and is logged `stopped` without starting. A `builtin` step
decides the same way and then runs to its end; the old sweep is started and registered
(`ee_steps._legacy`) that way too. The crews' records, claims, work items, worktrees and the
`triager` and `merger` switches are not touched, and the watcher keeps reading the
forge. `GET /repos/state` reads as before (`ee_gateway.step_runs` is unchanged);
`GET /setup/check` warns `gateway_stopped`.

`GET /gateway` adds `stopped`, `stopped_by`, `stopped_at`, `finishing` (running crew
turns, running steps and the old sweep while it runs) and `hard_stop` (whether the
core has `stop_slot_turn`; without it Hard stop is a plain Stop and answers
`hard_done: false`, ending no turn and no step; `ee-config gateway hard-stop` then
exits 1). The answer to Hard stop adds `ended`: the crews whose turn ran when it was
ended, each `{"crew_id", "name", "number"}` (`number` the open work item the crew progressed last,
or null), sorted by `crew_id`, empty when `hard_done` is false (#313). While stopped, and with
`?running=1` at any time, `GET /gateway` adds `running` (#574, for `carrier stop` and its
`--force`): `{"crews": [...], "steps": [{"binding", "step"}]}`, the crews whose turn runs named as
`ended` names them (`ee_gateway.running_now`; read off the event loop) and the steps that run,
the old sweep as the step `merger sweep`. One action runs at a time, whole: a Resume waits for a Hard stop in
progress. `ee-config gateway` prints a third line, `stopped by <who> at
<time>` or `running`, also from the switch file with `--home` and no token. Each
action writes one audit line (`gateway_stop`, `gateway_hard_stop`,
`gateway_resume`) with `who`. Known gaps: a process a crew turn left running in the
background can still reach the forge through the shims after Hard stop, and a
prompt dropped while stopped is not kept (Resume's wake replaces it).

**Drain** (#393, `docs/designs/gateway-drain.md`). A fourth control: `ee-config gateway drain`,
"Drain" on the Overview or in "This gateway" (asks once), `PUT /gateway {"draining": true}`
(op `gateway_drain`). This gateway takes no new issue; its crews finish the issues they hold (open work items,
`awaiting-reply` and `awaiting-merge` included, through replies, CI, reviews, approvals and the
merge) and each is paused once it holds none (#484, below); the triager, its triage crew included,
and the merger keep working. At the
end of each watcher pass (`ee_gateway.drain_pass`) a draining gateway whose crews hold no issue
and run no turn goes to Stop, `stopped_by` `the drain asked by <who>`; a repository whose crews or ledgers cannot
be read holds the drain. There is no time limit. The file holds `"draining": true`,
`"draining_by"` and `"draining_at"` with the Stop keys' rules, never together with the Stop keys
(such a file is invalid and counts as stopped; an older EE reads a draining file as stopped).
Resume ends a drain; Stop and Hard stop replace it; Drain on a stopped gateway answers 409
`gateway_stopped`; a switch keeps it. `GET /gateway` adds `draining`, `draining_by`,
`draining_at` and `held` (the issues held, counted only while draining, else null);
`ee-config gateway` prints `draining since <time> by <who>, <n> issue(s) held` in place of
`running`. While draining, `PUT /crew/work` that would take a new issue (a write with no phase or a
non-terminal phase on a number the crew holds no open work item for) answers 409 `draining`; the nudge says
`Draining: …`, and no `scope-label` or `new-issue` wake goes to the crew. Each crew but a triage crew
that holds no issue and runs no turn is paused with the reason `drained: the gateway drains` (#484),
one after another as their issues end; Resume runs those crews again, and a crew paused by a person
or by its own drain stays paused. One crew drains the
same way: "Drain" on its page, `POST /crew/drain {"owner", "repo", "id", "draining": bool}` (not
agent-reachable), which sets `draining_since` on its record; once it holds no issue the pass
pauses it with the reason `drained`. Pause and resume end a crew's drain. An upgrade
(`install.sh factory upgrade`) of a draining gateway sends its own Stop, which replaces the
drain, and after its own Resume sends Drain again (`via ee-config`), so the drain goes on; a
move's pause (`factory pause`) ends the drain, which the move does not carry.

**Forgetting a switch on the second gateway is harmless.**

- Triager: a triage crew's scope (`!tier::*`) keeps tier-labelled issues out of its
  wakes and work writes, and its prompt starts with a fixed rule
  (`ee_triage.TWO_GATEWAYS`): right before it labels or comments, it reads the issue
  again and leaves it alone when it already has a tier label or a triage comment
  (the marker its instructions name, such as `<!-- factory-triage -->`), whoever
  wrote it. An issue that still carries `factory::for_triage` (a person asked for a
  new triage) is left alone only for a triage comment newer than that label. Two triage crews that read one new issue in the same second can still
  both comment once; that is accepted noise. On GitHub, which has no scoped labels,
  they can also set two different tier labels (`tier::1` and `tier::2`) in that
  second; a person removes one. Crews still open one MR for the issue: the claim
  protocol leaves one live claim.
- Merger: the built-in merger lists open merge requests, reads each one again before
  it decides (merged or closed since: `already merged` / `already closed`, left
  alone) and merges at the head SHA it checked, so the forge refuses a second merge.
  A Redmine issue across several repositories closes when the last part is merged,
  whichever gateway merged the others: each merge reads the merged parts from the
  forge (T15b), counting a part merged by the binding's merger account. Both
  gateways use that account when the merger credential came with the bundle. A
  gateway whose merger acts as another account makes its parts not count there, so
  the issue stays open with a "Still open in" note until a person closes it.
  A repository's own `command` merger (the factory merger) lists open merge requests
  the same way, and the forge refuses to merge one twice.

**Limits.** Open work items stay with the gateway whose crew claimed them: a crew's
ledger is local. If that gateway goes away, its claims go stale; a crew of the other
gateway that looks at such an issue after the claim TTL may take it over (crew
brief, "Taking over a dead claim"), but no wake sends it there: an issue with
`crew: in progress` wakes nobody. The new-issue bell rings on both gateways. A gateway upgraded from T19
keeps an unused `<app data>/gateway.json` and the `issue-radar-ee/lease` branch in
each repository; delete them by hand if you like.

**Moving the triager or merger** to the other gateway (#496, #517). Two ways, for each
repository:

1. **Copy and paste the token.** Copy the token in the repository's "Merging and triage"
   block on one gateway (the row's "Copy"), paste it in the same block on the other ("Save"
   checks it on the code host and stores it), switch it on there and off here (in either
   order; for a moment both or neither run, which is harmless or a short pause).
2. **"Create" there, and remove the repository here.** On a GitLab repository, "Create" in
   the row on the other gateway makes a new account for that gateway (with your token), with
   the repository's switch off. Remove the repository on this gateway, or switch the role off
   in its row, then switch it on there ("Only one gateway may merge (triage) ..." is asked
   once). This is a whole move when the crews' history is not needed. The account is written
   on the repository's binding in `roles.json`; a config file applied again on that gateway
   later must name it (`ee-config export` writes it), or the apply puts back what the file says.

Do it for each repository: a token shared by several repositories is pasted
once and serves all of them, the switches are per repository.

"Rotate" in a row makes a new token for the same account and revokes the old one: a copy of
the old token on another gateway stops working there, so paste the new one there. On a gateway set up from a
second-gateway bundle the merger and triager rows have no account and show "Create" until one is
made or pasted, and their switches are off until a person turns them on there (#568). The
release update and the upgrade call a gateway that merges at least one repository, or holds a
merger account of its own for one while its "Merges here" is off, the first
gateway (`ee_release_update.is_first_gateway`, `release.md`), so once a repository's merger has
moved, turn it off in that repository's row on the old gateway.

### `bin/ee-config`

```
ee-config plan   <file> [--check] [--crew-ids <ids file>]
ee-config apply  <file> [--no-verify] [--crew-ids <ids file>]   # --crew-ids: a move (#311)
ee-config export > current.yaml
ee-config export --with-secrets -o <new file> [--include-human-credentials | --second-gateway]
ee-config gateway                                   # merges: <n> repositories, the state, the file (#568)
ee-config gateway stop|hard-stop|resume             # stop the factory here, or start it again (#166)
ee-config gateway drain                             # take no new issue, finish them, then stop (#393)
ee-config repo <binding> merging|triage on|off       # one repository's "Merges here" or "Triages here" (#568)
ee-config remove <binding> [--gateway-only]         # remove a repository from this gateway (#202)
ee-config release                                   # read the release channel once: one JSON line (release.md, #260)
  every command: [--port <port>, else the port of the factory or sandbox home given with --home
  (~/.issue-radar-ee/factories, <home>/sandbox.port; #274), else $KIROCREW_PORT, else 5476]
  [--home <KIROCREW_HOME>]
```

`ee-config repo <binding> merging on` exits 1 with what to do when the route answers
`needs_yes: factory_merger` (#708: the factory is in the repository and its merger is not the step,
so nothing is switched until a person's yes to its plan, `merger.md`), and when the switch is still
off afterwards; `triage on` prints `made the crew Triage: <binding>` when the route made it.

Bash, `curl` and `awk`. Gets a dashboard token with `kirocrew token --port <port>`
(the token goes into a 0600 curl config file, never into argv). The `kirocrew` it runs
is the gateway's own (#243): the home's launcher `<home>/bin/kirocrew` of `--home` (or
`KIROCREW_HOME`, #384) when that file is there; else `<home>-core/bin/kirocrew`, as on a
server with only a factory gateway; else `$KIROCREW_CORE/bin/kirocrew`; else `kirocrew` on
PATH. A `kirocrew` on PATH is not used when the home has its own. With none of the four it
exits 1 with "no Kiro Crew to mint the dashboard token: looked for ...", naming the four places; `gateway --home` with
no switch to change still reads the switch file (#62). It then signs in into a
cookie jar under `mktemp -d` (0700), sends the file's absolute path, prints the
changes as a table and exits 0 when there is no `error`, 1 otherwise, 2 when `plan`
shows a `create` or `update` and `--check` was given (for diagnose), and 3 when `apply`
applied everything and every `error` is from the verification after the writes (#17): the
line above the counts then says "applied, but verification failed for N row(s)", and the
counts line ends `applied=true unverified=N`. `unverified` is on every counts line. `--with-secrets`
never writes to stdout. On an Amazon host whose `kirocrew token` asks for the
enterprise companion, run it with `KIROCREW_PROFILE=standalone`, as for the gateway.

### Removing a repository from the gateway

`ee-config remove <binding> [--gateway-only]` sends `POST /bindings/{id}/remove
{"confirm": "<id>", "gateway_only": false}` (`backend/ee_remove.py`, #202; design:
`docs/designs/operation-d-remove.md`, "The order"). Owner only. `confirm` must repeat the
id (`bad_request`). The route answers 409 `gateway_not_stopped` unless the factory is
stopped on this gateway, and 409 `gateway_finishing` (with `finishing`, the count of
`GET /gateway`) while a crew turn, a step or the old merger sweep that Stop let run is
still finishing: wait for it, or use `ee-config gateway hard-stop`. So no crew turn, step
or sweep runs while the parts go. It answers 409 `steps_unreadable`, before any change, when
the steps file cannot be read (its steps would be left behind), and 409
`tracker_not_supported` for a repository whose issues are in Redmine: its crews' claims there
are not released yet. It answers 404 `binding_not_found` for an unknown id, so a second run
changes nothing. In this order:

1. For each live crew of the binding, each open item of its ledger with a claim comment
   is released as that crew's account: the claim label comes off the issue and the claim
   comment is rewritten with `phase=handed-back` and "released: the factory was removed
   from this gateway". Another crew, on another gateway, can then take the issue through
   the normal claim. An item that lost its comment id gets it from the crew's own live
   marker on the issue, in a comment the crew's own account wrote; with none found the label still comes off and the item is listed
   (`claim_comment_not_found`). An item the forge refuses to release is listed in
   `not_released`; the rest goes on.
2. Those crews are retired.
3. The binding's steps, the binding with its stored access check, and the repository's
   connection are deleted.
4. Every account that only this binding uses (no other binding, and no use of the forge's
   own, such as its `fallback`) is removed through the
   code of `POST /accounts/{ref}/remove` (`identities.md`): a GitLab token the app made
   is revoked on the forge, a pasted token and a GitHub App are only forgotten here. With
   `--gateway-only` no account is revoked: each is only forgotten here, with no forge
   call (the claims are still released). The person's own token (an `operator` of a
   forge or of any binding, this one included, or one not carried in a bundle) is never
   removed.

The answer: `{id, removed, gateway_only, released: {crew: [issue]}, not_released: [{crew,
number, error}], retired: [crew], steps: [step], disconnected, accounts: [{ref, login, kind,
on_forge}], not_revoked: [{ref, login, kind, why?}], kept_on_code_host: [{ref, login, kind,
why}]}`. An entry also carries what
`POST /accounts/{ref}/remove` said about a token it left (`left_token_id`,
`left_token_place`, `message`) and other live tokens of the name (`strays`). `kind` is `app_made`, `pasted`,
`github_app` or `own_token`. `not_revoked` lists every account the app did not revoke on
the forge, and one it revoked when `strays` found other live tokens of its name: the start of the person's list of what to delete there.
With `--gateway-only` the repository stays with its other gateways (#595): `not_revoked` is
empty, and every account this gateway forgot, the person's own token too, is in
`kept_on_code_host`, with `why: gateway_only` (or the `why` of one that could not be
forgotten). The code host keeps them, and none is the person's to delete while the repository
stays. Without `--gateway-only`, `kept_on_code_host` is empty. `ee-config remove`
prints the answer and, when `not_revoked` is not empty, says so on stderr; when
`kept_on_code_host` is not empty, it says on stderr that the code host keeps those accounts
and none is to delete while the repository stays. It exits 0 on
200, 1 on another status, and 2 for an id other than lower-case letters, digits and `-`.
Tested on fixtures and the fake GitLab (`tests/ee/test_ee_remove.py`,
`tests/install/test_ee_config_cli.py`), not on a real forge.

### Verified (T6, 2026-11-08)

Local test gateway on the #17015 core with the app installed, trusted and enabled,
stand GitLab, users `ee-t6-operator` (40), `ee-t6-automation` (30), `ee-t6-crew-a`
(30), `ee-t6-triager` (20), `ee-t6-merger` (40), project `ee-t6/calc`, secrets in a
hand-filled `secrets.yaml` next to the config:
- `ee-config plan --check` listed 9 creates and 1 update and exited 2; `apply`
  created the secret folder, 5 credentials, the forge, the binding and crew Alpha
  (paused, workspace `~/ee-ws-t6/<id>`), set `crew_writable_labels`, and reported
  shims (before T4 was merged), the triage crew, the merger step and
  `crew_idle_secs` as `unsupported`;
  binding verify had no problems and `GET /acting-as` named all five logins;
- a second `apply` and `plan` of `ee-config export` were all `noop`;
- a crew and a credential made by hand were reported `unmanaged` and left as
  they were;
- `export --with-secrets -o` wrote a 0600 bundle; applied on a second, empty test
  gateway it created everything, a second apply and a plan of the bundle were
  all `noop`, and `GET /acting-as` there named the same five logins;
- a config in a folder under `~/.kiro` was refused before anything was written;
- no token value appeared in any file of either gateway home.

Re-checked after T4 was merged (`beta/v0.1` `8f9cb0e`), on a fresh gateway with its
own home folder: the first apply rewrote the shims with `crew_ws` = the config's
`workspace_root` (the app's start had installed them with the default), a second
apply, an apply after a gateway restart and a plan of the export were all `noop`,
a `secrets.yaml` without the `merger` key stopped the plan before any write, and
`GET /acting-as` named all five logins.

### Setup routes owned by this module

`GET /setup/check`, `GET /forges`, `PUT /forges/{id}`, `POST /forges/allow-host`
(`backend/ee_allow_host.py`, "Allowing a GitLab address" below), `GET /bindings`,
`PUT /bindings/{id}`, `DELETE /bindings/{id}`, `POST /bindings/{id}/verify`,
`POST /bindings/{id}/remove` (#202, `backend/ee_remove.py`, with its own handler because it
reads the running turns; "Removing a repository from the gateway" above),
`POST /config/plan`, `POST /config/apply`, `GET /config/export`,
`POST /config/export-bundle` (T6, `backend/ee_config.py`), `GET /gateway`,
`PUT /gateway` (T22, `backend/ee_gateway.py`), `GET /release` (#260, `backend/ee_release.py`,
release.md), `GET /release/notice`, `POST /release/check`, `POST /release/later` (#271), `GET` and `PUT /release/look` (#602,
`backend/ee_release_notice.py`, with its own handler because a look rings the bell; release.md,
"The notice"), `POST /release/update` (#272, `backend/ee_release_update.py`, its own handler: it
starts the updater; release.md, "The update"), `POST /repos/connect`,
`POST /repos/connect/preview` (`backend/ee_connect.py`, "Connecting a repository"
below).

Built in T5 (`backend/ee_setup_routes.py`), with the credential routes of
`identities.md`. Besides the design's codes they answer `owner_only`,
`json_required` (POST/PUT without `Content-Type: application/json`),
`forge_required` (a credential before any forge), `forge_not_found`,
`binding_not_found`, `binding_in_use` (DELETE of a binding that maps crews),
`credential_in_use`, `credential_kind_refused` (`glab-config`),
`credential_rejected` (the forge answered 401/403), `credential_not_for_forge`
(verify of a private key, a Redmine key or another host's token), `forge_error`,
`shims_unavailable`, `shim_install_failed`. Verify entries add `merger_cannot_merge`,
`role_cannot_label`, `app_extra_permissions`, `app_missing_permissions` (a warning for a missing read), `app_no_workflows` (a crew's or the merger's GitHub App without Workflows: write, #570; `link`: its Permissions page when known), `unverified`, and the warnings `branch_unprotected`,
`operator_login_shared`, `owner_login`.

#### Allowing a GitLab address

`POST /forges/allow-host` `{"host": "gitlab.example.com"}` adds one self-hosted
GitLab host to the core's `dashboard.gitlab_hosts`, so the owner needs no terminal
for it. Answer: `{"host", "added": true|false, "restart_required": false}`;
`added` is false when the host was already allowed (or is gitlab.com).

- How it writes: through the core's own locked config writer
  (`kiro_crew.config.loader.update_config_locked`, the one `kirocrew config set`
  uses; present in v0.12.0, so a desktop app needs no patch). The writer drops
  the core's config cache and the app reads the list on every request
  (`gitlab_client.allowed_hosts`), so a connect to the host works at once.
  `restart_required` is always false; the field is there so the page does not
  change if a later core needs a restart.
- It appends. Hosts already listed and every other setting stay as they are.
- It never calls the host; it only resolves its name.
- Owner only, JSON only, and recorded in the security log like the other setup
  writes, plus one record that names the host: for a host that was added, for a
  refusal after the grammar check, and for `host_not_applied`.
- Allowing a host moves no secret to it (`identities.md`, "Every stored token
  stays on one host"; code `credential_not_for_forge`). A host added by this route
  is marked: it only gets tokens that a person entered for it
  (`POST /credentials/{ref}/secret` with `forge`), never the first use of any
  other secret. A forge with accounts does not change its host.
  `ee-config apply` of a config that changes the `host` of a forge that has
  accounts is refused with that code: the check sits in the one save that writes
  credentials and forges, and apply stops there, so nothing of the role store is
  written and no later step (bindings, crews) is tried. Add a forge for the new
  host with its own credentials. A config for an address that was allowed from
  the page is refused when its tokens are first used; allow that address in a
  terminal first.

Refusals:

| Code | Status | When |
|---|---|---|
| `host_invalid` | 400 | not exactly a lowercase `host` or `host:port` (port 1-65535, no leading zero, not 443: leave the default port out): a scheme, a path, `user@`, uppercase, a trailing dot, an IPv6 literal, a Unicode name (type its `xn--` form), a short, numeric or hexadecimal spelling of an IPv4 address (`127.1`, `0x7f000001`), `www.gitlab.com` (it is gitlab.com), over 255 characters. Nothing is repaired |
| `host_not_public` | 400 | the host is, or one of the addresses its name resolves to is, loopback, private, link-local, carrier-NAT, multicast or reserved (IPv4 inside IPv6 included) |
| `host_unresolved` | 400 | the name does not resolve within 5 s from this computer, so it cannot be checked |
| `host_in_use` | 409 | the host is in another host list of the dashboard (`github_hosts`, `jira_hosts`, `bitbucket_server_hosts`, `gerrit_hosts`): one host is one product, and the core would drop it from all of them but the Jira list |
| `too_many_hosts` | 409 | the list already has 32 hosts |
| `host_not_applied` | 409 | written to `config.json`, but the effective list lacks it: `config.local.json` sets `dashboard.gitlab_hosts` and outranks it. The entry stays in `config.json` and takes effect if that override is removed |
| `config_unwritable` | 409 / 500 | `dashboard.gitlab_hosts` is not a list (409), or `config.json` is corrupt or cannot be written (500); nothing was changed |

A GitLab on a private network address cannot be allowed here, on purpose: a pasted
repository address must not be able to point the gateway at an internal service.
Its owner allows it in a terminal, as before
(`kirocrew config set dashboard.gitlab_hosts '[...]'`, naming every host, then
`kirocrew restart`). A host that is already in the list is answered
`added: false` whatever it resolves to.

Limit: the address check runs once, when the host is added. A public name that is
later pointed at a private address is not noticed. What protects a later call to
such a name: every call is HTTPS with certificate checks (the app passes `glab` no
option to skip them), so an internal service cannot answer for the name, and the
only token sent is the one held to that same name. If plain HTTP or skipped
certificate checks are ever allowed for a listed host, check the address on every
call first.

`PUT /bindings/{id}` with `humans` refuses a name that is one of the app's own
accounts (`approver_is_app_account`, 400; `merger.md`, "Merging on and off per
repository"), so `ee-config apply` of such a config fails on that binding with
the same sentence. It keeps the binding's `humans` when the body has no `humans`
key (the setup page saves a crew token that way), and never changes `merger_off`:
both are read from the store under the write lock, so such a save cannot erase
the people who approve.

### Per-repository routes (`backend/ee_repo_state.py`)

Owner only and JSON only like the routes above. What they write is in
`roles.json` (and `steps.json`), so `ee-config export` carries it and
`ee-config apply` of that export writes it again.

- `GET /bindings` lists `humans` for every binding (`[]` when nobody is named).
- `PUT /bindings/{id}/approvers` `{humans: [login]}` -> `{id, humans}`. Logins are
  trimmed, a leading `@` is dropped, and one login in two spellings is kept once.
  `bad_request` for anything that is not a list of at most 100 forge logins of
  people (a bot name is refused); `approver_is_app_account` (400) when a login is
  one of the app's own accounts on that host: every login in `own-logins.json` and
  every account of the role store that answers now (automation, triager, merger,
  each crew). Logins are ASCII only, so a look-alike letter is refused. While one of those accounts neither answers nor has a recorded
  login, or `own-logins.json` is unreadable, a non-empty list is refused with
  `app_accounts_unreadable` (409): the name could be that account's. The
  person's own login is a person. An empty list is allowed and means "the binding
  names nobody": nothing is merged until somebody is named. The answer is
  `{id, humans, merging_switched_off}`: removing the last person named switches
  merging off (`merging_switched_off: true`); naming or swapping people never
  changes the switch.
- `PUT /bindings/{id}/merger` `{enabled: bool}` -> `{id, enabled}`; see
  `merger.md`, "Merging on and off per repository". Refusals of `enabled: true`
  (409): `merger_no_approvers`, `merger_no_credential`, `merger_is_automation`,
  `merger_is_owner`, `merger_unverified`, `merger_login_shared`.
- **Merging and triage** (#496, `backend/ee_role_rows.py`): who merges and who triages one
  repository on this gateway. Owner only like every setup route, none an agent route (`_gate`
  refuses an agent's and a crew's session).
  - `GET /bindings/{id}/roles` -> `{id, project, rows}`, one row for `merger`, one for
    `triager` and (#517) one for `automation`, the app's own account (its `switch` is `null`;
    `can_create` and `can_rotate` say whether "Create" and "Rotate" show): `ref` (the role's own account on the binding or its forge;
    `null` when it has none: #568, a merger or a triager never falls back to automation's, and
    `automation` is always false), `holding` (`token`, `github-app`, or `none`, also for an
    earlier added gateway's `not-carried` mark), `held` (the row has an account of its own here),
    `account` (`name`, `login`, `expires_at`, `days_left`, `state` as `GET /accounts` keeps
    them), `app` (`id`, `name`) for a GitHub App, `shared_with` (the projects of the other
    bindings that use the same account: a group token, or one account named on the forge),
    `readable` (a token held here), `switch` (this repository's own switch: not `merger_off`, not
    `triager_off`; the page's checkbox shows and writes it), `on` (held and
    switched on, `ee_gateway.role_here`) and `why_off`. No token, no key; no
    code host is called.
  - `PUT /bindings/{id}/roles/{role}/token` `{value}`: the token is checked on the code host
    first, under a reference of its own (`new-<role>-<binding>`, removed after the check);
    one that does not sign in is refused with verify's code and nothing is stored. A row
    whose account is a `file` or `crew-vault` secret gets the value in place (every
    repository that shares it gets it). A row with none gets an account of its own,
    `<role>-<binding>`, named on the binding; the merger's goes into Kiro Crew's vault
    (`IR_EE_<REF>`), the triager's into a file, as the Setup page stores them. Then the row is
    held, and the gateway merges (triages) the repository once its switch is on: `GET /gateway`
    counts it in `merges`. A GitHub App
    answers 409 `app_has_no_token` (its key is replaced on the Accounts page's fields). A
    merger token is refused when it signs in as a person who approves here (409
    `merger_is_approver`) or as an account automation, the person, the triager or a crew uses
    (409 `merger_login_shared`, the check `PUT /bindings/{id}/merger` makes), also while merging
    is on; nothing is stored then.
  - #517: `POST /bindings/{id}/roles/{role}/create` `{}` and
    `POST /bindings/{id}/roles/{role}/rotate` `{}` -> the rows, as `GET`. Create makes the
    role's account on the binding (a merger or a triager starts switched off), Rotate makes a
    new token for the account the row holds; both and their refusals are in `identities.md`,
    "Merging and triage". `PUT .../token` also refuses a GitLab token with too few rights
    for the role: 409 `token_rights`, nothing stored.
  - `POST /bindings/{id}/roles/{role}/token/read` `{}` -> `{id, role, ref, value}`: the
    token, for the eye and "Copy" of the block. Each call writes one audit line
    `issue_radar_ee.setup.binding_role_token_read` with `role=`, `binding=` and `project=`
    (and `ref=` on success), never the value (`ee_setup_routes.SELF_AUDITED`: the handler
    adds no second line). Refused: 404 `credential_not_found`, 409 `app_has_no_token`.
  - `PUT /bindings/{id}/triager` `{enabled: bool}` -> `{id, enabled}`: `triager_off` on the
    binding in `roles.json` (written both ways, kept by `PUT /bindings/{id}` as `merger_off`
    is). While it is true, `ee_gateway.triager_switched_off` stops that binding's `triager`
    step (`step_runs`) and holds its triage crews with "triage is off for this repository on
    this gateway" (`REASON_TRIAGE_REPO_OFF`); other repositories are triaged as before. On is
    409 `triager_no_account` while the triager row has no account of its own here (#568). A
    triage crew held by this switch answers Wake now with 409 `triage_off`, one whose row has no
    account with 409 `triager_no_account`. `PUT /bindings/{id}/roles/{role}/token` answers `replaces_shared` in the row
    (a save replaces an account other repositories share, in place) for the page's one question.
    `ee-config export` writes `triager_off: true` when it is off, as `merger_off`; a bundle also
    writes `false` when it is on, so a move keeps it (#568); a new binding starts with both off.
- `GET /bindings/{id}/verify` -> the last answer of `POST /bindings/{id}/verify`:
  `{binding, at, ok, problems, warnings, roles, factory_logins, stale}`; `at: null` when it never
  ran. `factory_logins` (`{crew, triager, merger}`, also in the POST's answer) are the
  logins `factory.yml` names, read off `roles`: each crew's once (not a triage crew on the
  triager's account), the triager's and the merger's only with an account of their own.
  The Configure skill copies them and no other login (#530). Verify stores it in `<app data>/verify/<binding>.json` (0600, directory 0700; logins,
  access levels and problem texts, no secret). `stale` is true when the forge,
  the project, a role or crew reference, a credential's source or a `file`
  secret's modification time changed since. Limit: a secret replaced under the
  same name in a vault or keychain is not seen.
- `GET /repos/state` -> `{repos: [{host, owner, repo, binding, connected_at,
  factory, copy, status, left, items}]}` for every connected repository, a binding or not.
  `copy` (#579, `ee_copy_release`) is `{copy, gateway, phrase, sentence, message}` when the
  repository's copy of the factory (its `PACKAGE`'s `tag` line) is older than the release this
  gateway runs, else `null`: the page shows both releases and **Finish the upgrade on
  <repository>**, which opens this gateway's chat with `message`, the phrase of `upgrade.md`.
  A record with no `tag` line counts as behind, with `copy.copy` `null`. The route takes the
  answer the setup check last read and starts no read of its own.
  `connected_at` is when the binding was first written (`created_at` on the
  binding in `roles.json`, kept by every later save); `null` without a binding
  and for a binding written before this field existed. It reads local
  files only (no forge call, no secret read), so the left rail can poll it.
  `items` are always these seven, in this order, each `{key, state, detail, code?}`:

  | `key` | `done` when | otherwise |
  |---|---|---|
  | `account` | the forge has a working operator credential | `todo` `no_forge`; `warn` `owner_login` (no operator credential: the computer's own sign-in; "Design in chat" does not work, #32) / `credential_not_carried` (a moved config left the person's token behind); `bad` `token_expired` / `credential_rejected` |
  | `role_accounts` | automation, triager and merger are each named on the binding or its forge (#568: on every gateway; a `not-carried` mark of an earlier added gateway counts as no account, so the `todo` line names the role and the page offers its row and "Create") | `todo` `no_binding` / `role_account_missing`; `bad` `token_expired` / `credential_rejected` / `credential_not_carried` |
  | `crews` | every crew of the repository is mapped to a credential | `todo` `no_crew` / `crew_no_account` (with `can_start`: how many crews have their own account and start; the setup block says issues are not picked up only when it is 0, #56); `bad` for a crew's token |
  | `access_check` | the stored check passed and is not stale | `wait` `accounts_missing`; `todo` `not_run` / `stale`; `bad` `access_check_failed`; `warn` `branch_unprotected` |
  | `approvers` | the binding names `humans` (`detail` is the list in force: `rule_file_narrows` when the repository's merge rule file narrows it, `rule_file_approvers` when only the file names people) | `todo` `no_approvers`; `warn` `rule_file_excludes_all` (the file names none of the people named here, so nobody counts) |
  | `merging` | merging is on (#568: the repository's own switch; the line never speaks of another gateway) | `wait` `no_approvers`; `todo` `merging_off`; `bad` `merger_no_credential` / `merger_is_automation` / `merger_is_owner` (what the role store itself shows); `warn` with the error of a built-in step's last refused run (`rules_missing`, ...) |

  | `factory` | the last step run found `factory.yml` (a regular file of at most 256 KB, UTF-8, YAML with a mapping at the top) and the merger file of the chosen layout (a regular file; see Layouts below) at the head of the default branch, and that file is the repository's merger step | `todo` `factory_merger_not_used` (the factory is there and the merger step is the built-in one, another command, or none: `POST /bindings/{id}/factory-merger` puts the factory's in its place); `todo` `factory_not_installed` with `missing` (the files that are not on the default branch); `todo` `factory_unreadable` with `unreadable` (there, but not usable); `wait` `factory_unread` (a step runs here and has not looked yet); `wait` `factory_not_read_here` (no step of the repository runs on this gateway, so it has not read the factory) |

  The factory is the repository's counterpart of this app: the factory installer
  puts its files there, the app never does. `factory` on the repository is the
  same reading as an object: `{state: installed | missing | unreadable | unknown,
  read_here, config, merger_file, missing, unreadable, merger_step, steps}`.
  `config` and `merger_file` are `ok`, `unreadable`, `absent` or `null`;
  `merger_step` is `factory` (a `command` step whose `run` names
  `factory/factory-merger.py` or `.kcfactory/factory-merger.py`; #576: also `merger/factory-merger.py`
  in the factory's own repository, whose `factory.yml` has a `T5` tier with `merger/**` among its
  `paths`, where `merger_file` is that file's state), `builtin`, `other` or `null`; `steps` names the
  steps the repository has in this gateway's config, whether they run here or
  not; `stopped_by` says why none of them runs here (`shims_down`, `merging_off` and
  `triage_off` for the repository's own switches, #496, and `merger_no_account` and
  `triager_no_account` for a row with no account of its own here, #568), empty when one
  does or there is none.

  **Layouts** (#72, `ee_layout.py`; `docs/designs/factory-lifecycle.md`, operation 3, "Security").
  The installed copy is in `factory/` (legacy) or `.kcfactory/`. The step run's checkout of the
  default branch decides, one folder and never a mix: `.kcfactory/` when it is a plain folder that
  holds `fcore.py` (the onboarding journal alone is no factory; the CI probes ask the same) and
  `factory.yml`'s `gate_paths` holds the literal entry `.kcfactory/**` (or `**`), read with a YAML
  parser; else `factory/`; a `.kcfactory/` that is not gated, with no `factory/`, reads as
  `unreadable` (`factory_unreadable`). The merger file, the triage prompt and the design prompt are
  read in that folder, and the plan of the factory's merger (#708) plans the step and the triager's
  `prompt_file` there. A step that runs the other folder's merger (item 3 of the move) is still the
  factory's merger, and the button plans it again on the chosen folder; a run from before #72 means
  legacy. `.kcfactory/` is in the built-in merger's gate paths next to `factory/`.

  It comes from the repository facts every step run keeps from its verified
  checkout (`repo-facts/<binding>.json`, with the default branch and the tiers),
  so no forge is called for it. `read_here` says whether a step of the
  repository runs on this gateway now (`ee_gateway.step_runs`: a step is
  configured, its row has an account of its own here and its switch is on, the
  shims are up). Then every run that gets to its checkout reads the
  files again (60 s apart by default), and the line words its reading as that:
  "when a step last read it". Limit: a run that fails before its checkout (a
  refused token, a moved head) leaves the older reading, and the facts carry no
  time, so the line can lag until a run succeeds. Without such a step
  nothing reads the repository's files here, an older reading says nothing
  about today, and `state` is `unknown`.

  A repository without the factory, or whose factory this gateway has not read
  (a step has not looked yet, or no step of it runs here), is never `working`:
  its `factory` line is left, like any other line. That holds for the second
  gateway of a binding and for a repository the old sweep merges for too: this
  gateway cannot say they are set up, so it says "not read here", with why (no
  step of the repository runs on this gateway) and what to do, from
  `stopped_by`: give the triager or the merger an account of its own in its row
  (`triager_no_account`, `merger_no_account`), turn merging or triage on for it ("Merging
  and triage", #496; `merging_off`, `triage_off`), or install the shims; and, if
  another gateway runs its steps, look there. A repository with no step in this
  gateway's config is told that. Nothing is refused for it: accounts, crews,
  the access check and the switches work as before.

  Where the factory's own merger file is the repository's merger step and its
  newest run that ended well carried no report (`ee_merger_report.latest` says
  `none`), the line is `warn` `factory_merger_no_report`: "The merger in this
  repository does not report; update the factory." A warning line is left, as
  for the access check. Another merger, a run that failed and a repository with
  no merger run say nothing here.

  The factory's merger needs more of GitHub than the built-in one: the merger's
  row of the one permission table (`ee_permissions`) with its `factory` option
  (Pull requests and Issues read and write, Actions read). The App the app
  creates for the merger carries them (`ee_github_pass.permissions`). The access
  check asks them of the merger's App where the factory's merger is the step
  (`app_missing_permissions`, read from the `permissions` of the installation
  token, no other credential), and where the stored check read an App without
  them the line is `warn` `factory_merger_rights` (`ee_repo_state.merger_rights`):
  it names the rights and where a person grants them on GitHub (the App's
  settings, Permissions and events; then accept on the installation). The app
  cannot change an App's permissions. The plan of the factory's merger
  says the same as `summary.merger_rights` (`{login, missing}`), before the change.

  A merger named by nobody (the entry falls back to the automation account) is
  told nothing: automation must not get a merger's rights. The rights are said
  before "does not report".

  A merger whose newest run failed or was killed is not "On.": the `merging` line is `warn`
  with the run's own summary ("On, but the merger's last run failed: ..."), for
  any kind of merger step, and the code is the run's `error` or
  `merger_run_failed`. The next run that ends well clears it.

  `POST /bindings/{id}/factory-merger` (owner only, `ee_use_factory.py`) is the
  plan the page shows before the factory's merger takes over: when "Merges here" is
  turned on where the factory is, and on the factory line's "Switch to the factory's
  merger" (#708, `merger.md`, "Merges here and Triages here alone decide"). With `{}` it answers the plan and writes
  nothing; with `{"apply": true, "expected": <digest of that plan>}` it makes
  the change, and answers `409 plan_changed` when the plan is no longer the one
  whose digest was sent. It has no writer of its own: it builds a config that
  names this one binding as `GET /config/export` writes it, with three things
  changed, and gives it to the code behind `ee-config plan` and `apply`
  (`ee_config.plan_or_apply`), access check included. The config names no
  credential, no forge and no other binding, so reconcile leaves them alone.

  | Changed | Value | From |
  |---|---|---|
  | `steps.merger` | the `command` step of the installer's guide: `<core python> -I factory/factory-merger.py` (`.kcfactory/factory-merger.py` in that layout, #72) `--once --forge <kind> --url https://<host> --project <project> --token-env FACTORY_MERGER_TOKEN`, every 60 s, `secrets: {FACTORY_MERGER_TOKEN: role:merger}`. `<core python>` is the absolute path of the Python this gateway runs on, its Kiro Crew core's (`sys.executable`; on a factory gateway `<home>-core/bin/python`), which has PyYAML; never a `python3` of the step's `PATH` (#463). The plan shows it in `summary.merger.run`; a gateway that cannot tell its own interpreter answers `409 core_python_unknown` | the guide; kind, host and project from the binding |
  | a crew `Triage`, `role: triager`, `prompt_file: factory/triage-prompt.md` (`.kcfactory/triage-prompt.md` in that layout), `scope` `!<label>` for each tier label, then `"||"`, then `factory::for_triage` (no tier yet, or a person asked for a new triage; #147) | only when the binding has no triager crew, `factory.yml` names tier labels and the prompt file was on the default branch at the last step run | the guide; the labels from `factory.yml` |
  | `settings.crew_writable_labels` | the tier labels and `factory::for_triage` added to the ones there | `factory.yml` |

  What the change moves (security review of !168, B1). The built-in merger
  counts the people named on the page. The factory's merger is handed no list:
  it reads `factory.yml` on the default branch, so from the change on that
  file's `humans` are the people whose approval counts, and a tier it marks
  `automerge: true` is merged with no approval. And a program from the
  repository runs on this computer with the merger's token. The plan says so
  in words and shows the names: `summary.decides` is `{humans, automerge,
  triager, feature_branches, page_humans, own_accounts}`, the first four from
  `factory.yml` at the verified checkout of the last step run
  (`ee_needs_you.decides`, kept with the tiers). The file is read as the
  factory's merger reads it (one name for a list, any truthy `automerge`, a
  tier's key where it has no label), and a file the merger refuses, or one
  with more than 100 names or 50 tiers, is not shown in part: the plan is
  refused. `triager` are the accounts that may set an issue's first tier, and
  `feature_branches` the branches into which the merger merges with no
  approval at any tier; the page says both.
  `page_humans` the people the page named until now, `own_accounts` the
  `humans` that are logins this app signs in as (`own-logins.json`): the page
  warns in red, "a crew could approve its own work", and does not block. Where
  an account of the repository has no login on record there (no access check
  since it was added), `summary.notes` has `own_accounts_unchecked` and the
  page says a miss is possible. All
  of it is in the digest, so a `factory.yml` that changed between the plan and
  the change is `409 plan_changed`. Where no step run has kept them yet the
  route answers `409 factory_people_unread`. After the change the `approvers`
  line is `factory_decides`: it says `factory.yml` decides, shows its people
  and self-merging tiers (`factory_humans`, `factory_automerge`), and the page
  offers no editor there; `warn` when the file names nobody, `warn` when it
  is not known here. The people named on the page no longer gate the `merging`
  line or turning merging on then. `PUT /bindings/{id}/approvers` still saves
  a list for such a binding (an `ee-config` file may carry one); it decides
  nothing while the factory's merger is the step.

  The tier labels are the ones the app already keeps from `factory.yml` (the
  repository facts of every step run). `factory.yml` also names accounts
  (`triager`, `crew`, `humans`); the route shows `humans` and `triager` (above)
  and does not compare `triager` and `crew` with the binding's accounts: the answer's
  `summary.notes` says `accounts_not_compared`, and the page shows it. The
  answer is `ee-config`'s own (`applied`, `changes`, `counts`) with only the
  lines that change something, the same as text (`text`), `summary` and
  `digest`. Refusals: `409 factory_not_installed` (the factory is not there as
  this gateway last read it), `409 factory_merger_in_use`, `404
  binding_not_found`.

  Three lines carry more fields:
  - `role_accounts` and `crews`, when the line is `done` and EVERY account of it
    was created by the app (`POST /accounts/create`), have `created_at` (when
    the newest of them was made) and `expires_at` (the earliest expiry the last
    check of each read on this host; `null` when no check read one: not checked
    yet, or a token that does not expire). Both come from the account record
    (`accounts.json`); a line with one pasted account has neither. The page
    words them ("Created today at 14:02 … They expire on …").
  - `account` and `role_accounts` have `shared_with`: `"owner/repo"` of the first
    repository connected BEFORE this one, on the same host, that uses the same
    account (the same operator credential for `account`; the same automation,
    triager and merger credentials for `role_accounts`), else `null`. The first
    repository of a host always has `null`. For a repository without a binding it
    names the repository whose accounts the forge would give it. `detail` of a
    `done` line names the logins that are known ("You act as maria.keller.",
    "Automation acts as ee-automation, triager as ee-triager, merger as
    ee-merger."), from the stored access check and `own-logins.json`.
  - `merging` has `last_merge` whenever merging is on: `{ref, at}` of the newest
    merge in the merger's run log (`!12` on GitLab, `#5` on GitHub; `at` is when
    that run ended), or `null` when the last 50 runs name none. The old sweep
    writes a run-log line (`kind: sweep`) for each sweep that merged something,
    so this works for it as for a step. Merges made before that line existed, or
    by a `command` step that prints no `actions`, are not known.

  A repository without a binding has `role_accounts` `todo` and the four lines
  after it `wait`. `left` counts the lines that are not `done`; `status` is
  `problem` with any `bad` line, else `unfinished` with any line left, else
  `working`. `detail` is a short English sentence for the line.

  Whether a token expired or was refused comes from what is already known: the
  expiry `GET /setup/check` last read (kept in memory until the gateway restarts
  or the credential is changed through the app), else the stored access check
  while it is not stale. So a token that expires
  shows as `bad` without a forge call, and one the forge revoked shows after the
  next setup check or access check. Of the access check's warnings only
  `branch_unprotected` keeps the line open; the others (`forge_gate_unavailable`
  on GitLab CE, `operator_privileged`, ...) are shown by the check itself.

`GET /setup/check`:

```json
{"core": {"version": "0.12.1", "install": "managed-venv", "agent_routes": true,
          "core_patch": "applied", "crew_channel": "app_request"},
 "app": {"trusted": true, "version": "0.1.0+kc0.12.1"},
 "tools": {"glab": "/opt/homebrew/bin/glab", "gh": "/opt/homebrew/bin/gh",
           "git": "/usr/bin/git", "git_version": "2.39.5"},
 "shims": {"installed": true, "first_on_path": true},
 "ok": true}
```

The answer always also has `gateway`, `roles`, `factory`, `problems`,
`warnings` and `as_expected`; the example leaves them out.

`core.agent_ready` is the core's latched answer to "can an agent session start"
(`KiroPrerequisiteService.session_ready`; `null` on a gateway without that service, then not
checked), and `false` gives the problem `agent_not_ready`. #785: a "yes" is also asked the core's
own sign-in question of its dashboard (`ee_setup_routes._kas_lacks_sign_in`: KAS as the main
harness and `kas_bundle.bundle_route_lacks_sign_in()`), and is `false` when a new KAS chat
would be refused for lack of a Kiro sign-in. `GET /setup/check` and the chat's `ee-gateway
check` read this one answer (`ee_setup_routes.core_agent_ready`).

`as_expected` (#518, #568) holds what is the normal state of a gateway that merges and triages
no repository (an added gateway, or a new one), so it is no warning: there the warnings
`merger_not_on_gateway` and `factory_not_read_here` are one entry `{"code":
"serves_no_repository", "detail": "This gateway merges and triages no repository: each
repository's Merging and triage block on that repository's settings page says who does. So it did not read the factory files (factory.yml and the merger) of those repositories; it reads them once it merges or triages one: turn on Merges here or Triages here there.", "codes": [...], "lines": [...]}` (the second sentence
only with `factory_not_read_here`; `codes` and `lines` are the warnings it stands for). On a
gateway that merges or triages at least one repository they stay warnings. `ok` is about problems only, so
`as_expected` never changes it; `install.sh check` (and `carrier check`) prints it as one line
`as expected: <detail> (<codes>)`, the end check of `carrier install` and `carrier add` as
`as expected: <detail>`, and the Setup page shows it as a plain line under "This gateway", with no warning sign.

A problem or warning about one repository or one code host has `where` and `where_kind`
(#538): the repository's `owner/name` (`repository`) when it names a binding, or a credential
that only that repository's bindings use; the code host's name (`host`) for a credential of the
host's own roles, one shared by repositories of that host, or a code host's own problem
(`automation_missing` of a code host with no repository yet). A warning about the gateway as a whole (`gateway_stopped`) has none. `factory_not_read_here` also has `fix` when a switch keeps
the repository's steps off ("Nothing to do if another gateway runs this repository's steps. To read
it here, run ..."); with no step configured it has none
and the page's own fix stands. The Setup page starts each problem and warning with a line
"Repository <owner/name>" or "Code host <host>", and lists the warnings with no `where` under
"About this gateway as a whole";
`install.sh check` prints the `detail` as before, which starts with the repository for the
factory's lines.

`factory` lists, per binding, the reading of `GET
/repos/state`'s `factory` with `binding`. What its set-up line says is repeated
as a warning with the repository's name: `factory_not_installed` (with where
the factory comes from: the Carrier factory installer, "Use it" in its
README.md), `factory_unreadable`, `factory_merger_no_report` and
`factory_not_read_here`. They are warnings, never problems: `ok` stays about
this install. A repository a step has not read yet (a moment after every
connect) gets none.

`factory_copy_behind` (#579, `ee_copy_release`): the repository's copy of the factory is older
than the release this gateway runs. It carries `copy` (the copy's release, `null` for a record
with no `tag` line), `release` (the gateway's), `phrase` ("finish the upgrade on <repository>")
and a `fix` that says where to say it. The copy's release is what the last step run kept from
its checkout, while a step of the repository runs on this gateway (`read_here`). Until a step of
this release has looked (right after an upgrade), or where no step runs here, the check reads the
copy's `PACKAGE` at the head of the default branch once (`.kcfactory/` first where no step run
has told the layout, then `factory/`), waiting for no running step, and keeps the answer for 10
minutes from when the read ended (a read that did not answer for one minute). One check waits
for these reads for at most 30 seconds, all repositories together (`COPY_READ_SECS`): a read
that takes longer goes on alone, says nothing to this check, and keeps its answer for the next. It stands beside any other line of the repository's factory. `carrier upgrade`
prints each such warning once, as a line that names the repository, both releases and the
phrase. A warning, never a problem.

`install` is `managed-venv` (`~/.kiro/crew-venv`), `pipx`, `desktop` (the core
inside a desktop app, `backend-dist/kirocrew-backend`) or `other`.
`agent_routes` is true when `kiro_crew.apps.manifest` knows `agentRoutes` (the
#17015 code), whether from our patch or from a release that includes it.
`core_patch` is what `install.sh core-patch status` would print (`not-patchable`
on a desktop core). `crew_channel` is how crews reach their ledger: `app_request`
with agent routes, `ee-crew` without (T20, `core-boundary.md`, "Without the core
patch"). `mode` (with a one-line `mode_note`) names the setup: `desktop`,
`cli-patched` (a one-line install with the #17015 patch), `cli`,
`agent-routes`, `source` (a source checkout, never compared), `restart-pending`
(the patch on disk and the running code disagree: `core_restart_pending`), or
`cli-mixed` / `unknown` for a half-applied or unreadable core patch
(`core_patch_mixed` / `core_patch_unknown`). The notes of
`desktop` and `cli` say that crews are known by their folder. Without agent routes `crew_channel_missing` is reported while `ee-crew`
cannot work (shims not installed, the gateway's inbox not running); no core patch
is asked for.
`roles.tokens` (each role token's expiry) and `warnings` (`token_expiring`): `identities.md`,
"Accounts without admin rights (T10b)"; binding verify adds `token_expired` and `token_expiring`.

`roles.forge_gates` (T18c), one entry per binding, and binding verify's
`forge_gate`: whether the code host itself needs a person's approval before the
default branch takes a merge, read as the merger by `backend/ee_forge_gate.py`.
It holds only if the merger's own token can neither satisfy the rule, skip it
nor change it: a crew that rewrites the gateway acts with that token. Without a
merger on the gateway it is not read (`unverified`). `/setup/check` reuses an answer for an hour
(five minutes when unverified) unless `?fresh=1`; verify always reads it.

```json
{"binding": "beta-kaboo", "forge": "stand", "kind": "gitlab", "project": "ee-probe/ka-boo",
 "state": "unavailable", "via": "", "reasons": ["GitLab Community Edition has no approval rules"],
 "read_as": "merger"}
```

| `state` | GitLab | GitHub | Warning |
|---|---|---|---|
| `enforced` | `GET metadata` says `enterprise`; a `regular` approval rule on the default branch (`GET projects/:id/approval_rules`) needs ≥ 1 approval and its `eligible_approvers` are people (no `bot: true`, no `user_type` other than `human`, no `group_<n>_bot_` or `service_account_` name, not the merger or another machine role's login); `GET projects/:id/approvals`: `reset_approvals_on_push`, not `merge_requests_author_approval`, `disable_overriding_approvers_per_merge_request`; the merger below Maintainer (it could change the rules) and not allowed to push to the branch (`GET projects/:id/protected_branches/:b`) | a `pull_request` rule on the branch (`GET repos/:o/:r/rules/branches/:b`) with ≥ 1 approving review, `dismiss_stale_reviews_on_push` and `require_code_owner_review` (a plain review counts from any account with write access, crews included), whose ruleset says `current_user_can_bypass: never` for the merger (no admin needed), and a CODEOWNERS file on the branch, read in order with the last match winning, whose last catch-all line (`*`, `**`, `/**`) and every line after it name owners, none of them a `[bot]`, the merger or another machine role's login; or branch protection with the same, nobody in its bypass allowances, and admins enforced; never when the merger has admin. `caveats`: a merger whose admin rights were not readable (an all-false `permissions` answer, an App whose token answer had no permissions) and the ruleset's bypass list (admins only) | none |
| `missing` | any of those not so (`reasons` says which); for a forge with `git_ssh`, also anyone allowed to push to the default branch directly | same | `forge_gate_missing` |
| `unavailable` | `enterprise: false` (CE), or the approval routes answer 404 | — | `forge_gate_unavailable` |
| `unverified` | another error, e.g. `approval_rules` 403 (no rights, or a license without approval rules such as gitlab.com Free); no merger here | no enforcing ruleset and branch protection unreadable (needs admin); no merger here | `forge_gate_unverified` |

shortcut: GitHub does not say which accounts are machine users, so a machine
user or a team in CODEOWNERS passes; the owners are named in `via` for the person
to check.

All three are warnings: `ok` stays as it was. The page shows the state and a
closed "How do I add the approval rule?" per code host in step 7.

`POST /bindings/{id}/verify`, per role used by the binding:

| Role | GitLab | GitHub |
|---|---|---|
| any | login from `GET /user`; error `role_login_shared` when two of crew, triager, merger share a login; warning when operator shares one with any other role | same; App login `<slug>[bot]` |
| crew, triager, automation | project access level < 40 (`GET projects/:id/members/all/:user_id`), else `role_too_privileged` | `GET repos/:o/:r` `permissions.admin` and `maintain` false, else `role_too_privileged`; an App: no `administration: write` |
| merger | access level ≥ 30 and allowed to merge into the default branch (`GET projects/:id/protected_branches/:name`); `unverified` if unreadable | `permissions.push` true, an App: `contents: write` (asked by name), else `merger_cannot_merge`; ruleset bypass `unverified` without admin |
| automation | warning `automation_can_push` when it can push to the default branch (not protected, or its level or user is in `push_access_levels`); it needs no push rights (T21, T22) | warning `automation_can_push` when the default branch is not protected (`GET repos/:o/:r/branches/:name` `protected`), `unverified` when the level was not readable; known limits (protection without push rules, rulesets, GitLab wildcard protections): `identities.md`, T21 |
| triager | can label (level ≥ 20); a named triager (not the automation fallback) below 30, else `role_too_privileged`: Developer can push and merge (T17) | `triage` permission or App `issues: write`, else `role_cannot_label`; a named triager without `push` (an App: without `contents: write`), else `role_too_privileged` |

GitHub levels (#45). A person's token: the highest true field of `permissions` in
`GET repos/:o/:r` (admin 50, maintain 40, push 30, triage 20, pull 10). GitHub
answers a GitHub App's installation token there with every field false, so a
`permissions` with no true field is `unverified` for any token, never level 0.

A GitHub App is read from the `permissions` GitHub returned when it issued the
token (`identities.md`, "What a GitHub App may do"). Verify and the forge-side
gate each issue a new token for that, so they judge GitHub's answer of that
moment. An App's permissions do not include each other, so:

- what a role needs is asked by name: the triager `issues: write`
  (`can_label`), the merger `contents: write` (`can_merge`);
- the level is only for "too privileged": `administration: write` or
  `organization_administration: write` is 50 (both can change branch rules),
  `contents: write` 30 (pushes and merges), `issues: write` 20, anything else 10.
  If the repository answer gives a level too, the higher one counts;
- the one permission table (`identities.md`, "What each role may read and
  write", #48) is the rule for every role and every permission: write access the
  table does not give the role (its "add only when" rights count as given) is the
  problem `app_extra_permissions`, unless `role_too_privileged` already names
  that permission; a permission of the table the App lacks is
  `app_missing_permissions`, a problem when it is a write (an automation App with
  Issues: Read-only cannot let a chat comment) and a warning when it is a read, unless `role_cannot_label` or `merger_cannot_merge`
  already names it. A crew's or the merger's App without Workflows: write is the problem
  `app_no_workflows` instead (#570): one per App, naming it, with `link` to its Permissions
  page on GitHub when the GitHub pass knows whose App it is. A triage crew is judged on the triager's row. A triager or
  merger nobody named is not judged here: it acts as automation, which is.

The role's entry carries `app_permissions`, and a problem's `detail` names the
permission to add or remove on the App's settings page. An App whose token
answer has no `permissions` stays `unverified` (a warning for the triager, a
triage crew and the merger).

For `steps.merger.kind: builtin`, verify also reads `rules_file` at the default
branch's head and reports `rules_missing` when it is absent or invalid.

### Connecting a repository

The upstream `POST /connect` only adds the repository to the connected list. It
writes no binding, so nothing is merged there. What a crew does there depends on
the gateway: once any forge or credential is set up, `identity.resolve` refuses a
crew that no binding maps; on a gateway where EE was never set up, every role
runs under the owner's own login, as upstream does. The two routes below connect
a repository with its binding in one call. Both are setup routes: owner only,
JSON only, never an agent route.

**`POST /repos/connect`** `{"url": "...", "operator_token": "...", "via": "..."}` (the
token and `via` are optional) answers `{"binding": "<id>", "repo": {"provider", "host", "owner",
"repo"}}`. In order:

1. The address names the code host and the repository. Only an `https` address
   of the repository page is taken; `.git`, a trailing slash, an upper-case host,
   `:443`, subgroups, a `/-/...` suffix, a query string and a fragment are
   accepted and normalized. An address with a user name or a token, the ssh
   form, and a port on github.com or gitlab.com are refused (`bad_request`) with
   a fixed message, never echoed. A self-managed host with a port is its own
   address: `forge_unsupported` until the allowlist names `host:port`. A host
   name with letters outside ASCII is refused (`bad_request`): a look-alike
   letter reads like the real name. Write an international name in its `xn--`
   form; the answers carry the host exactly as it will be called.
2. The forge of that host is used; without one a forge is created (its id is
   the host with dashes, for example `gitlab-example-com`). With `via` (#389), the
   local sign-in proxy of a GitLab behind single sign-on ("A GitLab behind single
   sign-on"): it is checked as `PUT /forges/{id}` checks it (`config_invalid`
   otherwise, and for a GitHub address), then read once without a token
   (`ee_via.reach`, `<via>/api/v4/version`): GitLab's own answer is needed, else
   `sign_in_required` (the sign-in page or a redirect came back through it),
   `via_unreachable` (nothing answers) or `via_not_gitlab`. It is then stored on
   the forge, a new one or the existing one, before the token is verified, so the
   token goes through it and never to the host itself. A failed connect puts the
   forge's `via` back as it was.
3. With `operator_token`, the token is stored under a new reference
   (`<forge>-operator`) in Kiro Crew's vault (`{kind: crew-vault, name:
   IR_EE_<REF>}`), held to the forge's host, verified against the code host, and
   made the forge's `operator`. The token it replaces is removed once nothing
   names it, its vault entry included. It must be a person's own token (see the
   error table). See "Where the operator's token lives" below.
4. The repository is read as the operator and added to the connected list, and
   a binding is written (its id is the project path with dashes). The binding
   names no role of its own, so the forge's accounts apply to it; crews are
   added per repository afterwards.

A repository that is connected without a binding gets its binding. One that has
a binding and is connected answers `already_connected`. A binding whose
repository was disconnected is connected again and left as it is.

If any step fails, what this call wrote is removed again: the forge it created,
the credential with its vault entry (or file), the token's hold on the host
("A token stays on one host"), and the connected-list entry. A token that
replaces a working one never overwrites it, so a refused token leaves the old
one in place. The undo runs in the gateway's memory: a gateway stopped in the
middle of a connect leaves what was written so far, visible in `GET
/credentials` and removable there.

A connect with no token on a gateway that has no forge yet creates a forge
without accounts and reads the repository under the owner's own CLI login. From
then on the role store is not empty, so crews and step roles on every other
repository are refused until those repositories are bound too.

**Where the operator's token lives.** The operator is a person, and the built-in
merger and the code host's approval rule both take that person's approval as a
person's. Crews run as the gateway's OS user and can read every `file` secret
(`identities.md`, "Credential sources"), so a person's token in a file would let
a crew approve its own merge request as that person. This route therefore stores
it in Kiro Crew's vault, like the merger's token; the operator role acts only
inside the gateway, never through a shim (a crew's or a person's chat: #435), so nothing
else needs to read it. Only a Kiro Crew without a vault gets the 0600 file under `secrets/`, and
`GET /setup/check` then warns `operator_secret_crew_readable`. The same warning
is raised for an operator token stored as a file or an environment variable by
any other route (the setup page's step for the operator still writes a file).
That a crew's sandbox does not show the vault is taken from Kiro Crew's own
documentation and `identities.md`; it is not measured by a test here. The vault
stops a crew from reading the token, not one that rewrites the gateway's code.

Errors, also answered by `PUT /bindings/{id}` for its own connect read:

| Code | Status | When |
|---|---|---|
| `credential_rejected` | 400 | the code host refused the token (401, 403), or the CLI has no sign-in for the host |
| `sign_in_page` | 502 | (connect only, #389) the connect failed as `forge_error`, the GitLab has no `via`, and the host, read once without a token, answers with a sign-in page or a redirect: it is behind single sign-on. The connect window then asks for the local sign-in proxy and sends it as `via` |
| `sign_in_required`, `via_unreachable`, `via_not_gitlab` | 502 | (connect with `via`) see step 2 |
| `repo_not_found` | 404 | GitLab answered 404 and the account would see the repository if it existed: it is in the account's own namespace, or the account is a member of the group, Guest or more. Never on GitHub, where that cannot be told |
| `repo_not_visible` | 404 | any other 404. Both code hosts answer 404 for a repository that does not exist and for one the account may not see, so this is the answer whenever the first case is not certain |
| `forge_unsupported` | 400 | the host is not GitHub, gitlab.com or a host in `dashboard.gitlab_hosts`; Azure DevOps |
| `already_connected` | 409 | connected and bound (`POST /repos/connect` only) |
| `forge_error` | 502 | network, timeout, 5xx, rate limit (GitHub's 403 included), the CLI is not installed |
| `glab_token_dropped` | 502 | GitLab only (#25): glab said it is not signed in, or answered 404, and then `glab api user` under the same role named no account (or another) while the GitLab API, asked directly with the role's token, named one. The `glab` EE runs loses `GITLAB_TOKEN`, as a wrapper script that unsets it does; the message names that glab's path. The two reads are made after such a failure, and once at every gateway start for each GitLab host where a role has a credential (#383, `check_at_start`); a start that finds it puts the same code in `GET /setup/check`'s problems and marks the glab to be looked up again at the next start (`backend/ee_glab_probe.py`) |
| `config_invalid` | 409 | a forge of another kind already uses the host (the preview answers it too) |
| `config_invalid` | 400 | `operator_token` is a group or project access token, or the token of an account a machine role of the code host is known to use: the operator is a person. Best effort: only the forge's own roles whose login was read are compared; the access check reports any login two roles share |
| `credential_not_carried` | 409 | `operator_token` was sent, but the forge's operator is `not-carried`: the person's token was left off this gateway on purpose (a config brought from another gateway). Connect without a token, or set the operator on the setup page or with `ee-config`, knowingly |
| `credential_not_for_forge` | 400 | the token is already held to another host ("A token stays on one host"). The message names that host; enter the token for the address it belongs to |

A GitLab address that differs only in letter case from a repository that is
already connected or bound names that repository.

A role whose token the app cannot read answers the broker's own code
(`credential_unreadable`, `credential_not_found`, ...).

**`POST /repos/connect/preview`** `{"url": "..."}` changes no forge, credential
or binding (it may record what a token is limited to, see below) and answers
what a connect would use:

```json
{"host": "gitlab.example.com", "project": "northwind/mobile-api", "forge": "gitlab-example-com",
 "host_allowed": true, "operator": {"login": "maria.keller", "reaches": true}, "already_connected": false,
 "roles": [{"role": "automation", "login": "group_7_bot_ab12", "reaches": true,
            "scope": "group", "scoped_to": "northwind"}]}
```

`roles` lists the forge's roles other than the operator. A host that is not
allowed answers with `host_allowed: false` and no roles, and nothing is called.
`operator` is `null` when the forge names no operator and when its login could
not be read; it is `{"login": null, "not_carried": true}` when the person's token
was left off this gateway on purpose, and then a connect takes no token.
The operator's `reaches` (#679) is read now: the typed repository is read with the
person's stored token, by the read the connect itself makes (`verify_repo_access`
under the request's role, `connect_read`). `true` when it reads; `false` when the
code host answers 404 or refuses the token (`repo_not_visible`, `repo_not_found`,
`credential_rejected` as `_connect_failure` names them, without its extra read that
tells the first two apart); `null` when it cannot be told (unreachable, a sign-in
to renew, a token the broker cannot give, no CLI). This costs one read of the code
host per preview of an address whose forge has an operator; a host that is not
allowed is not read. A connect with a new `operator_token` replaces the forge's
operator token for every repository on that host, not for this repository only.
The roles' `reaches` is true only when it is known:

| `scope` | Credential | `reaches` |
|---|---|---|
| `user` | a person's token (GitLab personal token, GitHub classic token) | true: the token is not limited to a group or project. Whether the person is a member is what the access check reads |
| `group` | GitLab group access token; `scoped_to` is the group's path | the project is inside that group or one of its subgroups |
| `project` | GitLab project access token; `scoped_to` is the project's path | the project is that project |
| `app` | GitHub App | read now: `GET /repos/{owner}/{repo}/installation` with the App's JWT answers the installation the credential names. 404 means the App is not installed on that repository, public or private. The repository itself is not read with the App's installation token for this: such a token reads every public repository, installed there or not. Not verified live on GitHub |
| `unknown` | anything that could not be read: the group or project of an access token, a GitHub fine-grained token (it cannot list its repositories), an unreadable credential, an App whose installation read failed | false, meaning "not checked"; the page shows a warning and the connect stays allowed |

The token kind, the login and the group or project are read when a credential is
verified (`POST /credentials/{ref}/verify`: `GET groups/<id>` or `GET
projects/<id>` with the token itself, the id taken from the bot's name) and kept
in `token-scopes.json` next to `roles.json` (0600, no secret). The preview reads
a credential that has no entry yet the same way; one whose read fails (expired,
revoked) has no entry and is read again on every preview, so a dialog should
preview when the address is complete, not on every keystroke. An entry is
dropped when the reference gets a new secret or source.

Limits: a group or project that was renamed, and a secret file replaced outside
the app, keep their old entry until the credential is verified again. A project
that is shared with a group from outside it reads as not reached by that group's
token; the access check gives the real answer. One connect runs at a time, so a
code host that does not answer holds the next connect for its timeouts. GitHub
was tested on hand-written API answers only.

### Relation to the factory installer

After v0.1, the `kirocrew-factory` skill of `kirocrew-factory-installer` is meant to
write this file for a repository and run `ee-config plan`/`apply`, instead of
setting up the built-in Issue Radar by hand (`docs/design/v0.1.md`, "Distribution through the
factory installer").
