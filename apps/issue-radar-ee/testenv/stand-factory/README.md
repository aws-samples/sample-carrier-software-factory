# Stand seed for the e2e (design v0.1, T9)

`testenv/stand-seed.sh` sets up a GitLab for the Issue Radar EE e2e (T15) and the
beta gateway (T18b) the way a team sets up a real one: people are user accounts,
machines are group access tokens. Run it again at any time: it changes only what
differs, so a second run reports `0 change(s)`.

## Run

From `apps/issue-radar-ee/` in this repository (`cd apps/issue-radar-ee` first;
`testenv/` lives there, not at the repository root), on a machine that reaches the GitLab over https (plain
http only to 127.0.0.1 or localhost), with a short-lived admin token (a day is
enough):

```bash
umask 077; printf '%s' '<admin PAT>' > ~/gitlab-admin.tok    # 0600 or 0400; or set GITLAB_TOKEN
GITLAB_URL=https://<gitlab> GITLAB_TOKEN_FILE=~/gitlab-admin.tok \
  bash testenv/stand-seed.sh --kaboo-src <Ka-Boo! git repository>
rm ~/gitlab-admin.tok
```

It writes, outside the repository:

| File | What | Goes to a gateway on another machine (the EC2 beta)? |
|---|---|---|
| `~/issue-radar-ee-stand/<host>/secrets.yaml` (folder 0700, file 0600) | one `key: "token"` line per role, other lines kept | only the machine keys, see "Which file goes where" |
| `~/issue-radar-ee-stand/<host>/stand-calc.yaml`, `beta-kaboo.yaml` | one ee-config per project, no secrets | yes, with the operator's credential `not-carried` |
| `~/issue-radar-ee-stand/<host>/tokens.txt` | every seed token's level or owner and expiry, no secrets | no need |
| `~/issue-radar-ee-stand/<host>/attachments.json` | per calc project, the `/uploads/<secret>/<file>` paths of the seed's test picture (`picture`, a PNG) and log file (`file`), no token | no need |
| `~/issue-radar-ee-stand/<host>.seed-owner-token` (0600), next to the folder, not in it | the group Owner's token: the seed, and `testenv/trial/trial-repo.sh`, which makes and deletes the trial's `ee-trial/trial-<id>` projects with it | **never** |

`secrets.yaml` must sit in a folder a gateway may read secrets from: not hidden,
not home itself or above, not `/tmp`, mode 0700, file 0600. The app reads a config's
`file` credentials only from that config's own folder.

Exit 0 means the GitLab is in the wanted state; 1 means an error, or a member who
may merge into `main` but should not.

<details><summary>All options</summary>

| Option | Default | Meaning |
|---|---|---|
| `--url` / `GITLAB_URL` | required | the GitLab address for the API and git |
| `--forge-url` / `FORGE_URL` | `--url` | the web address people and the merger use (`factory.yml`, configs); set it when you seed through another address, e.g. `http://127.0.0.1:8929` on the stand |
| `--out` | `~/issue-radar-ee-stand/<host>` | the folder above; refused inside the repository, home or above, `/tmp`, a hidden path, an existing folder that is not 0700 |
| `--owner-token-file` | `~/issue-radar-ee-stand/<host>.seed-owner-token` | the group Owner's token; refused inside `--out` or the repository |
| `--kaboo-src` / `KABOO_SRC` | none | the Ka-Boo! repository (path or URL, e.g. a clone of `gitlab.example.com/team/ka-boo`); needed only while `ee-probe/ka-boo` has no `main` |
| `--kaboo-ref` | `ws-t0.2` | the Ka-Boo! ref pushed as `main` |
| `--only calc\|kaboo\|calc2\|calc3` | all four | seed one project |
| `--token-days` | longest allowed | lifetime of new tokens; by default it tries 400, 365, 364 days (the stand: 365) |
| `--min-days` | 30 | a token with fewer days left is replaced |
| `--revoke-old` | off | revoke the older tokens a new one replaced (otherwise `WARN` only) |
| `--prune` | off | lower other direct members at Maintainer or above to Developer (otherwise they fail the run) |

The script runs `seed.py` with `uv run --no-project python`, or `python3` where
there is no `uv`; standard library only.
</details>

## Who does what

| `secrets.yaml` key | Who | Kind | Group access | Role |
|---|---|---|---|---|
| (owner token file) | `ee-owner` | personal token | Owner | the team lead; runs the seed; never on a gateway |
| `operator` | `ee-operator` | personal token | Developer | the person who approves in the dashboard (Developer is enough); cannot merge into `main` |
| `reporter` | `ee-reporter` | personal token | Reporter | a person who files issues in the e2e |
| `automation` | bot of `ee-seed-automation` | group access token | Developer | the app's background work; fetches the default branch for steps |
| `crew_alpha` | bot of `ee-seed-crew_alpha` | group access token | Developer | crew Alpha; pushes branches, opens merge requests |
| `triager` | bot of `ee-seed-triager` | group access token | Reporter | the triage crew; labels issues |
| `merger` | bot of `ee-seed-merger` | group access token | Maintainer | the factory merger; the only non-person allowed to merge into `main` |

The **admin** only creates the three people (with their tokens; on a real GitLab
each person makes their own), the groups `ee-probe` and `ee-trial` (the life-cycle trial's throwaway projects, with no group access token), and makes `ee-owner` the Owner of both.
**`ee-owner`** does the rest: it creates and rotates the group access tokens and
sets up the projects. **`ee-operator`**'s username is the one in `humans` and
`approvers`, so its approval is the one that lets a merge through.

<details><summary>Details: bots, scopes, safety checks, the Owner token</summary>

- GitLab names the bots `group_<group id>_bot_<hash>`. The seed puts the bots of
  every active crew and triager token into `factory.yml` (`crew`, `triager`), so a
  gateway still on an older token keeps being recognised.
- Every token has scope `api` only: every role calls the REST API and `api` covers
  Git over HTTP, so the access level is what limits a role. On GitLab Free a
  Maintainer may change branch protection, so keep the `merger` token as tightly
  as an admin token.
- The seed adopts a person's account only by its mark (`note`), never a same-named
  account someone else made, and refuses an existing group that holds any other
  project or a subgroup: the role tokens reach everything in the group, the
  merger's as Maintainer.
- The Owner's token is never written to `secrets.yaml`; the seed refuses a
  `secrets.yaml` with an `owner` key. With it a crew could unprotect `main`, mint a
  Maintainer token and merge. The default file belongs to the same OS user as a
  test gateway on that machine (known limit #1): if that gateway runs crews, keep
  the file elsewhere (`--owner-token-file`) or delete it between seed runs.
- **For real users:** give a gateway an operator token of an account without Owner
  or Maintainer rights where you can; crews run as the same OS user as the gateway
  and could read it (known limit #1, `docs/modules/identities.md`).
</details>

<details><summary>Migration from the first version of this seed (the stand: done)</summary>

Once, as admin: moves `ee-beta/ka-boo` into `ee-probe`, takes the first seed's
machine accounts (`ee-automation`, `ee-crew-alpha`, `ee-triager`, `ee-merger`) out
of the projects and blocks them (not deleted). Blocking stops their tokens at
once: give every gateway the new machine keys right after that run. The first seed
did not mark its people, so on such a GitLab the admin marks them once first:
`curl -H @<admin header file> -X PUT "$GITLAB_URL/api/v4/users/<id>" -d "note=Issue Radar EE test account (testenv/stand-seed.sh)"`
for `ee-operator` and `ee-reporter`.
</details>

### Which file goes where

| What | On the machine that runs the seed | On a gateway on another machine (the EC2 beta) |
|---|---|---|
| owner token file | yes, only there | **never** |
| people's keys `operator`, `reporter`, `redmine_operator`, `redmine_reporter` (and any `owner`) | yes | **never**: an approver's token next to the crews lets an agent approve its own merge request (`docs/beta-instance.md`, known limits) |
| machine keys `automation`, `crew_alpha`, `triager`, other `redmine_*` | yes | yes, as that gateway's own 0600 `secrets.yaml` |
| machine key `merger` | yes, and its value in Kiro Crew's **Settings → Secrets** as `IR_EE_MERGER_TOKEN` | yes; the EC2 bootstrap moves it from `secrets.yaml` into the gateway's vault |
| `<binding>.yaml` | yes | yes, with the operator's credential `not-carried` |

For the remote gateway:

```bash
umask 077
grep -vE '^(owner|operator|reporter|[a-z0-9_]+_(owner|operator|reporter)):' secrets.yaml > box-secrets.yaml
sed -E 's/\{kind: file, path: secrets.yaml, key: (redmine_)?operator\}/{kind: not-carried}/' <binding>.yaml > box-<binding>.yaml
```

The `sed` makes the operator's credential `{kind: not-carried}` (T19): that
gateway's dashboard reads as automation, refuses a person's actions, and the
person approves in GitLab with their own account (`docs/beta-instance.md`,
"Secrets and config"). The test gateway on the seeding machine (the e2e) keeps the operator key,
because the e2e approves through the app.

### Rotation

A token is kept while it is the seed's token of that role (name `ee-seed-<key>`,
level, scope), active, with at least `--min-days` left. Otherwise a new one, with
the longest lifetime allowed, is saved at once and the old one is **not revoked**:
a gateway with the machine-only copy (`box-secrets.yaml`) may still use it. The run
reports it as `WARN ... still active`; once every gateway has the new keys, run
again with `--revoke-old`. Run the seed from one machine: a run without its
`secrets.yaml` makes a whole new set of tokens and bots.

### Without an admin (for example on a company GitLab)

The approver must be an account without Owner or Maintainer rights, and its
username goes into `humans` and `approvers`. On such a GitLab each person has one
account, so the operator who approves is a **second person** (a teammate with
Developer), not you as the group's Owner. If there is no second person, use
project access tokens in a project where you are Maintainer, and still take the
operator token and username from a separate Developer account; your own Owner or
Maintainer token never goes on a gateway.

1. Create a **new** group that holds only the bound projects (never your team's
   existing group: the merger's token is Maintainer on everything in it). No group
   possible: project access tokens.
2. Create the four access tokens and put them into `secrets.yaml`.
3. Set up each project: Auto DevOps off, label `tier::1`, protect `main`.
4. Put the factory files on `main` through a merge request.
5. Render the config and run `ee-config apply`.

<details><summary>How, step by step</summary>

1. Group: Groups → New group, private. Create or move the projects into it.
2. Group (or project) Settings → Access tokens: `ee-seed-automation` (Developer),
   `ee-seed-crew_alpha` (Developer), `ee-seed-triager` (Reporter), `ee-seed-merger`
   (Maintainer); scope `api`; the longest expiry allowed. Each value goes under its
   key in `secrets.yaml` (folder 0700, file 0600, one `key: "token"` line, e.g.
   `~/issue-radar-ee-stand/<host>/secrets.yaml`). `operator` is the second person's
   personal `api` token (Developer). **Project tokens, two projects:** each project
   has its own set, so use per-project keys (`calc_merger`, `kaboo_merger`, ...) and
   change the `credentials` lines of each config to match, or keep one folder with
   its own `secrets.yaml` per project. The bots are then `project_<id>_bot_*`, in the
   project's member list.
3. Settings → General → Visibility: CI/CD Auto DevOps off; Manage → Labels: `tier::1`;
   Settings → Repository → Protected branches: `main`, push "No one", merge
   "Maintainers".
4. Render the templates by replacing `{{url}}` (the web address), `{{host}}`,
   `{{project}}` (`group/repo`), `{{project_enc}}` (the same with `/` as `%2F`),
   `{{crew_bots}}` and `{{triager_bots}}` (the bots' usernames from the member list):
   `factory.yml.in` → `factory.yml` at the repository root;
   `factory/triage-prompt.md.in` → `factory/triage-prompt.md`; copy
   `factory/factory-merger.py` as it is and `merge.yml` as `.issue-radar-ee/merge.yml`.
   Replace `ee-operator` (`humans` in `factory.yml`, `approvers` in `merge.yml`) with
   the operator's username.
5. Render `ee-config.example.yaml` (`{{binding}}`: any id of `a-z`, `0-9`, `-`)
   next to `secrets.yaml`. Add the host to the gateway's `dashboard.gitlab_hosts`,
   replace `python3` in the merger step's `run` with the absolute path of the Python the
   gateway's core runs on (on a factory gateway `<home>-core/bin/python`, which has
   PyYAML; the step runs it with `-I`, #463), put the `merger` key's value into the dashboard's
   **Settings → Secrets** as `IR_EE_MERGER_TOKEN` (the config reads the merger
   from the vault, which crews cannot read: `INSTALL.md`, "The merger's secret"),
   then `bin/ee-config plan` and `apply` on it (from the release zip:
   `bash app/issue-radar-ee/bin/ee-config`, `INSTALL.md`).
</details>

## Projects

| Project | Content | Binding id |
|---|---|---|
| `ee-probe/calc` | `calc.py`, `test_calc.py` and one issue when created; `.gitlab-ci.yml` from `calc/` (a `check` job running pytest) | `stand-calc` |
| `ee-probe/ka-boo` | Ka-Boo! `--kaboo-ref` pushed as `main` once; its own CI (`check`, `e2e`; `deploy` off without `KABOO_DEPLOY=1`) | `beta-kaboo` |
| `ee-probe/calc2`, `ee-probe/calc3` | the same as `calc`, without the seed issue: the two repositories of the Redmine multi-repo e2e (T15) | `stand-calc2`, `stand-calc3` |

Each calc project also gets two attachments, uploaded by the Owner and made by the
seed itself (no file of the machine): `e2e-picture.png` (480×180) and `e2e-sync.log`.
A UI check of a page that shows GitLab files (an image in an issue, a download link)
puts these paths into the issue it makes (`docs/dev-and-test.md`, "Test gateway for a
UI fix"): a crew may not upload a file of its machine. A run keeps a path that still
answers and uploads it again when it does not.

On both: no direct members (people and bots come from the group), Auto DevOps off,
label `tier::1`, `main` protected (push no one, merge Maintainers, no force push),
and on `main`:

- `factory.yml`: one tier `T1` (`automerge: false`, check `check`),
  `humans: [ee-operator]`, `crew` and `triager` the bots, no AI review;
- `factory/factory-merger.py`: the installer's one-file merger, a byte-for-byte
  copy of `merger/factory-merger.py` from kirocrew-factory-installer branch
  `beta/ee-v0.1`, commit `6338b73` (with the installer's fixes for EE issues 52,
  54 and 59), refused if its sha256 differs from the one in `seed.py`. To update it,
  copy the file from a newer installer commit and change `MERGER_SOURCE` and
  `MERGER_SHA256` in `seed.py`;
- `factory/triage-prompt.md`: filled from `factory/triage-prompt.md.in`, which was
  written from the installer's `templates/triage-prompt.md` at commit `d3b8cea`
  and adapted for the stand. It is not a copy and does not follow the installer's
  later changes to that prompt;
- `.issue-radar-ee/merge.yml`: the built-in merger's rule (Redmine variant).

Files that differ go into one commit on a branch `ee-seed/<hash>` that `ee-owner`
merges through a merge request; `main`'s protection is never lifted. If the project
requires a passing pipeline or approvals (`ci_must_pass`, `not_approved`), merge
that merge request by hand and run again.

## Check the merger by hand

```bash
SECRETS=~/issue-radar-ee-stand/<host>/secrets.yaml FORGE_URL=https://<gitlab> \
  PY="uv run --no-project --with pyyaml python" bash testenv/stand-factory/check-merger.sh
```

It clones `main` with the merger's token and runs the merger once per project.
With nothing approved: `{"summary": "merger: merged none", "actions": []}` for each
project and `PASS`; anything else is `FAIL`, exit 1.

## Redmine (multi-repo scenario)

```bash
AWS_PROFILE=<stand profile> IID=<instance id> WORKSHOP=<KiroCrewWorkshop checkout> \
FORGE_URL=https://<gitlab> bash testenv/stand-redmine.sh [--admin-out <0600 file>]
```

Run it after the GitLab seed, from the same machine. It starts Redmine 5.1 on the
stand in docker on **127.0.0.1:3000 only** (no security group, nginx or CloudFront
change), with one user and API key per role and a private project `ee-multi` whose
issues span `ee-probe/calc` and `ee-probe/ka-boo`. The keys land as `redmine_<role>`
in the same `secrets.yaml`, the admin password only in `--admin-out`, and
`multi-redmine.yaml` binds both projects to `ee-multi` with the built-in merger (it
closes an issue once every repository in `Repos` has merged). That file and
`stand-calc.yaml` / `beta-kaboo.yaml` share binding ids: use one or the other on a
gateway. A gateway on the stand uses `http://127.0.0.1:3000`; elsewhere forward the
port over SSM (`AWS-StartPortForwardingSession`, 3000 → 13000) and use
`http://127.0.0.1:13000` (the default; `REDMINE_URL` changes it).

<details><summary>Redmine internals and limits</summary>

- `redmine/setup.sh` (with `redmine/seed.rb` inside) runs as root through the
  workshop's `dev/test-stand/ssm-run.sh`. Container `ee-redmine` from
  `public.ecr.aws/docker/library/redmine:5.1`, pinned by digest; restart
  `unless-stopped`; SQLite and files on the volumes `ee-redmine-db` and
  `ee-redmine-files`; its own docker network. The script refuses a container with
  other published ports, host networking, another image or missing volumes, and
  never recreates one.
- State in `/root/ee-redmine` (0700): the admin password and the Rails secret key
  base, made once, passed by environment, never as literals.
- `seed.rb` (`rails runner`, as the `redmine` user): default data, REST on, sign-in
  required, self-registration off, users `ee-operator`, `ee-automation` (Redmine
  admin), `ee-crew-alpha`, `ee-triager`, `ee-merger` (Developer), `ee-reporter`
  (Reporter); list fields `Labels` (`tier::1..4`, `crew: needs human`,
  `crew: in progress`, `factory`, plus `EXTRA_LABELS`) and `Repos`.
- The secrets come back RSA-OAEP encrypted to a key pair made for the run, so no
  SSM output holds them in plain text.
- Redmine checks a list field's values: crew labels (`crew:<crew id>`) exist only
  once the crews do; run again with `EXTRA_LABELS="crew:<id>,..."`.
- `ee-automation` must be a Redmine admin (the app reads `/custom_fields.json` and
  `/users/<id>.json`), and crews have no tracker role of their own and use that key:
  **a crew acts in Redmine with admin rights** (`docs/modules/tracker.md`). Fine for
  a loopback-only test Redmine, not for a real one.
- On the very first start the admin is `admin`/`admin` for about a minute, on the
  host's loopback only; the seed then revokes the admin's keys and fails on any
  admin other than `admin` and `ee-automation`.
</details>

## Not here

The CI review roles of the workshop factory (`factory-read`, `KIRO_API_KEY`): the
EE test projects have no AI review.

## Bitbucket and TeamCity

A second code host with CI outside it, for the customers who run that pair:
Bitbucket Data Center 9.4.26 and TeamCity 2026.2.1, in docker on the stand, on
`127.0.0.1` only. Issue Radar EE does not work with them yet; this is where that
work gets tested. How to bring them up, what they hold, the licences and the known
limits: [`docs/stand.md`](../../docs/stand.md).

```bash
bash testenv/stand-bitbucket.sh                                  # Bitbucket, its seed, the branch-rule check
ACCEPT_TEAMCITY_LICENSE=yes bash testenv/stand-teamcity.sh       # TeamCity, its agent, the build
bash testenv/stand-forge-e2e.sh                                  # pull request -> build -> approval -> merge
PUBLISH_FORGE=yes bash testenv/stand-forge-cloudfront.sh         # optional: public addresses (read docs/stand.md first)
bash testenv/stand-forge-secrets.sh                              # the passwords and tokens, into a 0600 file on your machine
```

| File | Runs | What it does |
|---|---|---|
| `remote.sh` | on your machine | sends files and one command to the stand over SSM (sourced by the three scripts above) |
| `bitbucket/setup.sh` | on the stand, as root | the containers, the unattended first setup, the licence timer |
| `bitbucket/license.py` | on the stand, by the timer | fetches Atlassian's timebomb licence and applies it |
| `bitbucket/seed.py` | on the stand | project, repository, accounts and tokens, branch rules, merge checks |
| `bitbucket/check-rules.sh` | on the stand | a direct push to `main` is refused for every account |
| `teamcity/setup.sh` | on the stand, as root | the server and agent containers, the licence agreement step |
| `teamcity/seed.py` | on the stand | the administrator, the agent's authorization, the project and its build |
| `e2e-forge.py` | on the stand | the check `stand-forge-e2e.sh` runs |
| `forge-cloudfront.yaml` | CloudFormation | the two CloudFront distributions |
| `forge-secrets.sh` | on the stand, as root | prints the passwords and tokens encrypted to the caller's one-time key |
| `forge-publish.sh` | on the stand, as root | the anonymous-access check; nginx, Bitbucket and TeamCity behind their public host names |
