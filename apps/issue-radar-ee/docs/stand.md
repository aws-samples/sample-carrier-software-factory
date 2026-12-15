# The test stand: how to bring it up

The stand is one EC2 machine that holds every outside system Issue Radar EE is
tested against. This page says what is on it, the order to set it up in, and how to
check it. Each part's details are in `testenv/stand-factory/README.md`.

## What is on it

| System | Version | Listens on (on the machine) | Set up by | State and secrets on the machine |
|---|---|---|---|---|
| GitLab (code, issues, CI) | the workshop stand's | `127.0.0.1:8929`, public through the stand's own address | the workshop's `dev/test-stand/deploy.sh`, then `testenv/stand-seed.sh` | on the machine that ran the seed: `~/issue-radar-ee-stand/<host>/` |
| Redmine (issues in a separate tracker) | 5.1 | `127.0.0.1:3000` | `testenv/stand-redmine.sh` | `/root/ee-redmine` |
| Bitbucket Data Center (code, pull requests) | 9.4.26 | `127.0.0.1:7990`, public after step 6 | `testenv/stand-bitbucket.sh` | `/root/ee-bitbucket` |
| TeamCity (CI outside the code host) | 2026.2.1, server and one agent | `127.0.0.1:8111`, public after step 6 | `testenv/stand-teamcity.sh` | `/root/ee-teamcity` |

Redmine, Bitbucket and TeamCity run in docker and publish their port on
`127.0.0.1` only; their databases and the TeamCity agent publish nothing. Redmine
is reachable only on the machine. Bitbucket and TeamCity are too, until you give
them public addresses ("Public addresses" below). Bitbucket, its PostgreSQL, TeamCity and its agent
share the docker network `ee-forge`, where TeamCity reaches Bitbucket as
`http://ee-bitbucket:7990`.

Bitbucket and TeamCity are here because customers run this pair: issues elsewhere,
code in Bitbucket Data Center, builds in TeamCity. Issue Radar EE does not work
with them yet; the stand is where that work gets tested.

## What you need

- The machine: the workshop test stand (`dev/test-stand/README.md` in the
  KiroCrewWorkshop repository). It has docker, 32 GB of memory and a 300 GB disk;
  Bitbucket and TeamCity together take about 6 GB.
- AWS credentials for the stand's account that may run SSM commands on the
  instance. The scripts below send their work to the machine with the workshop's
  `dev/test-stand/ssm-run.sh`, which uses whatever the AWS CLI resolves.
- On your machine: bash, AWS CLI v2, a checkout of KiroCrewWorkshop.

Every script takes the same three settings:

```bash
export AWS_PROFILE=<profile of the stand's account>
export AWS_REGION=us-east-1                # the stand's region; set it even if your shell has another one
export WORKSHOP=<KiroCrewWorkshop checkout>
# IID=<instance id>                        # only when the instance is not the one of the stand's stack
```

## Order

Run from `apps/issue-radar-ee/` in this repository (`cd apps/issue-radar-ee`
first): `testenv/` lives there, not at the repository root. Every script is safe to run again: it changes only
what differs, and a second run reports `0 change(s)`.

1. **The machine and GitLab.** `bash deploy.sh` in the workshop's `dev/test-stand`
   (about 40 minutes), then `testenv/stand-seed.sh` (`testenv/stand-factory/README.md`, "Run").
2. **Redmine** (only for the separate-tracker tests): `bash testenv/stand-redmine.sh`.
3. **Bitbucket**: `bash testenv/stand-bitbucket.sh` (about 5 minutes the first time).
4. **TeamCity**: `ACCEPT_TEAMCITY_LICENSE=yes bash testenv/stand-teamcity.sh`
   (about 10 minutes the first time). Read "Licences" below before you set that variable.
5. **Check**: `bash testenv/stand-forge-e2e.sh` (2 minutes).
6. **Public addresses** (optional): `PUBLISH_FORGE=yes bash testenv/stand-forge-cloudfront.sh`
   (about 10 minutes the first time). Read "Public addresses" below first.
7. **The passwords and tokens, on your machine**: `bash testenv/stand-forge-secrets.sh`.

Steps 3 to 5 need only docker on the machine; they do not use GitLab or Redmine.
Step 6 also needs the machine's nginx and its security group as the workshop stand
sets them up (port 80 open to CloudFront only).

## What steps 3 and 4 make

Bitbucket (`testenv/stand-factory/bitbucket/`):

- project `EE`, repository `calc` with the two files of `testenv/stand-factory/calc` on `main`;
- accounts, each with an HTTP access token valid for 365 days:

  | Account | Who | Repository permission |
  |---|---|---|
  | `ee-admin` | the system administrator the setup creates | all |
  | `ee-operator` | the person who approves | write |
  | `ee-automation`, `ee-crew-alpha`, `ee-triager` | machines | write |
  | `ee-merger` | the merger | write, and the only account that may change `main` |
  | `ee-teamcity` | TeamCity | read |

- branch rules on `main`: changes only through a pull request (no exception, the
  merger included), no rewriting history, no deletion, read-only for everyone but
  `ee-merger`;
- merge checks: one approval, and a successful build with the key `EeCalc_Test`.

TeamCity (`testenv/stand-factory/teamcity/`):

- the administrator `ee-admin`; no guest login, no registration from the login page;
- the agent `ee-agent-1`, authorized;
- project `EeCalc` with the build `EeCalc_Test`: it runs `pytest` on `main` and on
  every pull request into `main` (the Pull Requests build feature), and reports
  the result to Bitbucket (the Commit Status Publisher build feature). TeamCity
  finds a new pull request by polling, within about a minute.

## Passwords and tokens

The seeds generate every password and token and keep them on the machine, in files
only root reads (0600):

| What | Where on the machine |
|---|---|
| `ee-admin`'s password in Bitbucket | `/root/ee-bitbucket/admin.pw` |
| `ee-admin`'s password in TeamCity | `/root/ee-teamcity/admin.pw` |
| a Bitbucket account's password | `/root/ee-bitbucket/passwords/<account>` |
| a Bitbucket account's HTTP access token | `/root/ee-bitbucket/tokens/<account>` |

No setup, seed or check script prints one. To get them onto your machine, run
`testenv/stand-forge-secrets.sh`: it writes
`~/issue-radar-ee-stand/forge/forge-secrets.yaml` (folder 0700, file 0600; `OUT`
changes the folder, and a folder inside the repository is refused), one
`name: "value"` line per secret, and prints only the names
(`bitbucket_admin_password`, `teamcity_admin_password`,
`bitbucket_<account>_password`, `bitbucket_<account>_token`). The secrets cross SSM
encrypted to a key pair made for that run, so they are in no SSM output in plain
text.

With a token: REST calls take `Authorization: Bearer <token>`; Git over HTTP takes
the account name and the token as the password.

## What step 5 checks

`testenv/stand-forge-e2e.sh` opens one new pull request per run and goes through
what the factory will do, with the role accounts:

1. `ee-crew-alpha` pushes a branch and opens a pull request into `main`.
2. `ee-merger` tries to merge at once. Bitbucket must refuse and name both missing
   things, the approval and the build.
3. TeamCity builds the pull request by itself and reports `EeCalc_Test`.
4. `ee-merger` tries again: refused, the approval is still missing.
5. `ee-operator` approves.
6. `ee-crew-alpha` tries to merge: refused. `ee-merger` merges: accepted.

Exit 0 means every step passed. Last run on the stand, 2026-11-11, after the
public addresses were added: pull request #4, 0 failures.

## Public addresses

`testenv/stand-forge-cloudfront.sh` gives Bitbucket and TeamCity an
`https://<id>.cloudfront.net` address each, the way the stand's GitLab has one: a
CloudFront distribution in front of the machine's nginx, which routes by host name
to the loopback port. The distributions are the CloudFormation stack
`ee-stand-forge` (`FORGE_STACK`), from `testenv/stand-factory/forge-cloudfront.yaml`. A stand
deployed under another stack name keeps it: set `FORGE_STACK` to that name.

**Who can reach what after it.** Anyone on the internet reaches the two sign-in
pages. What stands between them and the stand is each product's own login, so the
script runs only with `PUBLISH_FORGE=yes`: setting it is your decision. Three
things it relies on:

- No way in without an account. The script checks this on the machine before it
  publishes and through the public addresses after: the REST APIs and Git answer
  401 to an anonymous caller; the setup, sign-up and "create administrator" pages
  lead to the login page; TeamCity's guest login is off. It stops if any of these
  fails, before creating anything.
- Strong passwords. The seeds generate every password (24 random characters).
  Do not create accounts with weak ones on a published stand.
- Current versions. Internet-facing TeamCity and Bitbucket servers have had
  authentication bypasses in the past. Keep a published stand on a patched
  version, or take the public addresses away when it is not in use.

The hop from CloudFront to the machine is plain HTTP, as for the stand's GitLab
(the machine has no name a certificate could match), so sign-ins and tokens cross
it unencrypted. Accepted for a test stand; not for production.

The script also tells both products their public address: Bitbucket restarts once
with it (clone addresses, redirects), and TeamCity's build links in Bitbucket then
point to the TeamCity address. Inside the machine nothing changes: TeamCity still
reaches Bitbucket as `http://ee-bitbucket:7990`, and the scripts above still use
the loopback ports.

To take the public addresses away: delete the stack, then remove
`/etc/nginx/conf.d/ee-bitbucket.conf` and `ee-teamcity.conf` on the machine and
reload nginx. No script does this.

## Open them in a browser

With public addresses: open the two addresses the script printed (also the
outputs of the stack). Without them, forward the port to your machine, then open `http://localhost:7990` (Bitbucket) or
`http://localhost:8111` (TeamCity):

```bash
aws ssm start-session --target <instance id> --document-name AWS-StartPortForwardingSession \
  --parameters '{"portNumber":["7990"],"localPortNumber":["7990"]}'
```

Sign in as `ee-admin`; its password is in `/root/ee-bitbucket/admin.pw` or
`/root/ee-teamcity/admin.pw` on the machine. Without public addresses, the build
links Bitbucket shows point to `http://localhost:8111`, so they open while the
TeamCity port is forwarded.

## Licences

**Bitbucket Data Center.** The stand has no bought or trial licence. It uses Atlassian's public
[timebomb licence for testing](https://developer.atlassian.com/platform/marketplace/timebomb-licenses-for-testing-server-apps/):
10 users, valid for 3 hours after it is applied. Atlassian publishes these for
testing server apps; whether your use fits that purpose is your call. The systemd
timer `ee-bitbucket-license.timer` on the machine fetches the licence from that
page and applies it every 2 hours (`/usr/local/sbin/ee-bitbucket-license`); a run
that fails is tried again every 5 minutes. Check
it with `systemctl list-timers ee-bitbucket-license.timer` and
`journalctl -u ee-bitbucket-license.service`. If the page changes so that the
script finds no Bitbucket Data Center licence, the service fails and Bitbucket
stops accepting pushes when the licence runs out.

**TeamCity.** The Professional licence is free (up to 3 agents and 100 build
configurations) and needs no key. The first start stops at JetBrains' TeamCity
licence agreement. `ACCEPT_TEAMCITY_LICENSE=yes` accepts it for you, without the
"send usage statistics" consent; it is your acceptance of a legal agreement.
Without the variable the script stops there with an error, and you can read the
agreement on TeamCity's own page through a port-forward before you run it again.

## Settings

The defaults reproduce the stand above. To change them, set the variable before
the script; the same value must be set for every script that uses it.

| Variable | Default | Meaning |
|---|---|---|
| `BITBUCKET_PROJECT`, `BITBUCKET_REPO` | `EE`, `calc` | the seeded project key and repository |
| `TEAMCITY_PROJECT` | `EeCalc` | the TeamCity project id; the build and the required build key are `<id>_Test` |
| `BITBUCKET_PORT`, `TEAMCITY_PORT` | `7990`, `8111` | the loopback ports |
| `BITBUCKET_STATE`, `TEAMCITY_STATE` | `/root/ee-bitbucket`, `/root/ee-teamcity` | where passwords, tokens and the scripts live on the machine |
| `BITBUCKET_IMAGE`, `BITBUCKET_DB_IMAGE`, `TEAMCITY_IMAGE`, `TEAMCITY_AGENT_IMAGE` | pinned by digest | other versions; an existing container is never recreated |
| `BITBUCKET_BASE_URL` | `http://127.0.0.1:7990` | the address Bitbucket calls its own (first setup only) |
| `BITBUCKET_JVM_MAX`, `TEAMCITY_HEAP` | `2g`, `2g` | memory |
| `BUILD_WAIT_SECS` | `600` | how long the check waits for the build |
| `FORGE_STACK` | `ee-stand-forge` | the CloudFormation stack of the two distributions |
| `ORIGIN` | the stand's export `KiroIde-InstancePublicDns` | the machine's public DNS name |

## The life-cycle trial's repositories

The life-cycle trial (`docs/designs/lifecycle-stand.md` of the installer repository) runs each
operation on a repository made for that run and deleted after it, with
`testenv/trial/trial-repo.sh new|delete --forge gitlab|github --mode empty|kaboo --id <trial id> --run <run folder>`.

- **GitLab: the group `trial_group` of `stand.yaml`** (`ee-trial` when it names none;
  `trial-repo.sh` prints which, refuses a group the stand does not have, by name, and warns in
  one line on `ee-probe`). On a
  stand seeded by `testenv/stand-seed.sh` it is `ee-trial`: the seed makes it with the admin token
  (`ee-owner` cannot create groups): private, `ee-owner` its Owner, and no group access token.
  The seed's role tokens are tokens of `ee-probe` and reach every project there, so a trial
  project in `ee-probe` would have the factory's accounts before any install, so `trial-repo.sh`
  warns on `trial_group: ee-probe` that it should be `ee-trial`, and goes on; `ee-probe` still refuses projects that are not the seed's. A group access token on `ee-trial` fails the seed.
  `trial-repo.sh` makes `<trial_group>/trial-<id>` with the seed owner token, makes `ee-operator`
  (the trial's person) Maintainer of it, and fails when no runner is online for it.
- **GitHub: `<test account>/trial-<id>`**, private, made with the token of `github.yaml`.
- **`kaboo`** pushes the tag `kaboo_tag` of `stand.yaml` (else the kit's own, `ws-t0.2`; the command
  prints which) from a Ka-Boo checkout as `main` and adds `docs/trial.md`, the two lines the test issue is about;
  **`empty`** is the forge's one README commit and nothing else (operation 1's start reads only
  that). Every repository carries the trial's marker in its description. The checkout is
  `--kaboo-src` (or `KABOO_SRC`), else `kaboo_src` of `stand.yaml`, else `kaboo_project` of
  `stand.yaml` (`ee-probe/ka-boo` when it names none) cloned from the stand's GitLab with the
  person's token into `<run>/kaboo-src`: its tag `kaboo_tag` when it has one, else the commit
  before the seed's first commit, tagged so there. The command prints which source it took.
- **`delete`** removes the repository for good (on GitLab a project only marked for deletion gets
  a second `DELETE` with `permanently_remove`). It is the one script here that deletes a
  repository, and only `<namespace>/trial-<id>`.

The files, next to the seed's (`~/issue-radar-ee-stand/`, folder 0700, secret files 0600):

| File | What | Secret |
|---|---|---|
| `<host>.seed-owner-token` | the token of `ee-owner`, written by the seed; `trial-repo.sh` makes and deletes the trial projects of `trial_group` (`ee-trial` when `stand.yaml` names none) with it | yes |
| `github.yaml` | `login`, `password` (at least 12 characters), `token` (repository create, delete, administration; Apps) of the GitHub test account; the owner provides it | yes |
| `stand.yaml` | `kaboo_tag`, `trial_group` (the GitLab group of the trial's repositories, `ee-trial`), `kaboo_project`, `kaboo_src`, `daily_limit`, `E2E_HOME_PREFIX`, `github_plan` (`pro` or `free`) and the day's count of trials (`trial_day`, `trial_count`, kept by the tester: `testenv/trial/tester.md`, "The daily limit"); an example is `testenv/trial/stand.yaml.example` | no |
| `kiro-api-key` | `KIRO_API_KEY` of the throwaway gateways; `trial-kiro-key.sh` puts it into a factory gateway's `.env`, `trial-person.sh ci-key KIRO_API_KEY` into the trial repository's CI | yes |

The person's actions go through `testenv/trial/trial-person.sh` with the person's own token
(`operator` of `<host>/secrets.yaml` on GitLab, `token` of `github.yaml` on GitHub), never the
tester's own login: the test issue, approvals, the person's merge, the CI keys and override
lines. `testenv/trial/trial-clean.sh <run>` removes what a run listed in `made.jsonl`, the
repositories with `trial-repo.sh delete`; `testenv/trial/README.md` has each command.

## The trial's OS user

On a Linux stand machine the life-cycle trial runs as an OS user of its own (#303, the owner's
decision of 2026-11-23). In operation `A` the agent under test runs `install.sh factory` as a
person would, and on Linux that needs a real `HOME` and a login session: `systemctl --user` reads
the units of that `HOME` only and talks to the session's bus. A user of its own makes that
safe, because no other gateway of the machine is in that `HOME`.

Once per stand machine, as root:

```bash
useradd -m ee-trial            # its HOME holds no gateway
loginctl enable-linger ee-trial
```

The tester then works as that user (`sudo -iu ee-trial`, with `XDG_RUNTIME_DIR=/run/user/$(id -u)`).
`install-gw.sh install --own` refuses to start for a user who runs other gateways (a line of
`~/.issue-radar-ee/factories` outside the run, or an `issue-radar-ee*` or `kirocrew*` unit
under `~/.config/systemd/user`) and says to use this user.

## Known limits

- **An account that writes code can report a build result.** Bitbucket let
  `ee-crew-alpha` post a successful build result on its own commit (HTTP 204; the
  check tries it on a key nobody requires and prints the answer as `finding`). So
  the "required build" merge check alone does not prove that TeamCity ran: a
  merger for Bitbucket has to check who reported the result, as the built-in
  merger does for GitLab pipelines (`docs/modules/merger.md`).
- **Without public addresses, nothing outside reaches them.** Jira Cloud or a
  webhook cannot call a Bitbucket or TeamCity that is on the loopback ports only.
- **TeamCity keeps its data in the built-in HSQLDB.** Fine for a stand; JetBrains
  does not recommend it for production.
- **Bitbucket's code search is off** (`SEARCH_ENABLED=false`) to save memory.
- **No scheduled run of the licence timer has been seen to succeed yet.** Its
  first scheduled run (2026-11-11 11:51 UTC) failed because Bitbucket was stopped
  at that minute; the licence was renewed by running `stand-bitbucket.sh` again.
  The retry every 5 minutes was added after that.
- **The scripts were run piece by piece while they were written.** On the finished
  scripts, the second run of each (`0 change(s)`, for the public addresses "No
  changes to deploy" and `ok` lines only) and the check were run; a first run on
  an empty machine was not repeated.
- **To start over**, remove the containers and volumes by hand
  (`docker rm -f ee-bitbucket ee-bitbucket-db ee-teamcity ee-teamcity-agent`,
  `docker volume rm ee-bitbucket-home ee-bitbucket-db ee-teamcity-data
  ee-teamcity-logs ee-teamcity-agent-conf`) and the state folders. No script
  deletes anything.
