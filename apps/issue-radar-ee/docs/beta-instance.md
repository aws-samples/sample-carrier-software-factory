# Beta instance on EC2

One EC2 host in your AWS account running a stock Kiro Crew gateway with the
Issue Radar EE app, bound to one GitLab project. It picks up the issues filed
there: the triage crew labels them, a crew opens a merge request, a person
approves it in GitLab, and the merger merges it. The host has no inbound network
access: you reach its dashboard through an SSM port forward, and the gateway
listens on the host's 127.0.0.1 only. One command from this repository creates
it; another removes it.

## Before you start

1. **The forge.** A GitLab group with the project, one account per role and their
   tokens: `testenv/stand-factory/README.md` ("Who does what") describes the
   accounts and the project setup (`factory.yml` with `humans`, the `tier::1`
   label, protected `main`, the `check` CI job); `testenv/stand-seed.sh` creates
   all of it. A GitLab admin creates the people and the group once; the group
   Owner runs the rest (README, "Without an admin" when you have none). Its output
   folder has the two files this page needs: `secrets.yaml` and one
   `<binding>.yaml` per project (for Ka-Boo!: `beta-kaboo.yaml`, project
   `ee-probe/ka-boo`).
2. **The people who sign in to GitLab.** The person who approves needs an account
   with Developer access whose username is in `humans` of the project's
   `factory.yml` (and `approvers` in `.issue-radar-ee/merge.yml`); whoever files
   issues needs at least Reporter access on the project.
   <details><summary>How to sign in as them</summary>

   - **The seed's accounts** (`ee-operator` approves, `ee-reporter` files issues):
     the seed gives them a random password it does not keep. A GitLab admin sets
     one under Admin → Users → `ee-operator` → Edit → Password (the person changes
     it at the first sign-in), or with the admin API:
     `curl -X PUT -H @<admin header file> "$GITLAB_URL/api/v4/users/<id>" -d "password=<new>"`.
   - **Your own account instead:** the group Owner adds you to the group as
     Developer (Manage → Members), then puts your username in place of
     `ee-operator` in `humans` (`factory.yml`) and `approvers` (`merge.yml`) on
     `main`. Both are gate files, so that change is a merge request the current
     approver approves, or one the group Owner merges.
   </details>
3. **The release zip** `issue-radar-ee-<version>+kc<core>.zip`. deploy.sh takes
   only a zip whose sha256 and name are listed in
   `deploy/beta-instance/releases.sha256`; that line also names the commit it was
   built from. Build it from that commit with that commit's own `tools/build-release.sh`
   (the same commit gives the same zip, byte for byte):
   `bash tools/build-release.sh <KiroCrew clone> --ref <commit>`; the zip lands in
   `./release/`. From #410 on the script takes the UI the commit carries, and the
   clone is not read: `bash tools/build-release.sh --ref <commit>`.
   <details><summary>What the build needs</summary>

   - For a commit before #410: a clone of [kirodotdev/KiroCrew](https://github.com/kirodotdev/KiroCrew) with
     its tags (`git fetch --tags`): the build uses the release whose commit is in
     this repository's `CORE` file (the commit tagged v0.14.0).
   - `git`, `uv`, `zip`, `shasum` or `sha256sum`; network access to PyPI. Before #410
     also `node` and `npm` (node 22.12 or newer) and network access to npm.
   - Before #410: about 860 MB of disk for an `npm ci` in a throwaway worktree of the Kiro
     Crew release (`--website <website/ with node_modules>` reuses one). A few
     minutes.
   - Output in `./release/` (`--out <dir>` to change): the zip, a wheel and
     `SHA256SUMS`. `tools/build-release.sh` says more in its header.
   </details>
4. **A Kiro API key** for the crews' agent engine (kiro-cli): sign in at
   [app.kiro.dev](https://app.kiro.dev), open your account page, expand **API
   Keys** and create a key (it starts with `ksk_`). API keys need a Kiro plan that
   includes them (Pro or above); with company SSO (IAM Identity Center) an admin
   first turns API keys on in the Kiro settings of the AWS console
   ([Kiro headless mode](https://kiro.dev/docs/cli/headless/)). The box signs
   kiro-cli in with it; no browser sign-in is needed.
5. **Your machine:** AWS CLI v2, the
   [Session Manager plugin](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-working-with-install-plugin.html),
   `git`, `bash`; credentials for the account in `AWS_PROFILE` and `AWS_REGION`;
   a default VPC in the region (or `--subnet`). A clone of this repository at the
   tip of its default branch `beta/v0.2`
   (`git fetch origin && git checkout origin/beta/v0.2`), then
   `cd apps/issue-radar-ee`: this page's commands (`deploy/`, `tools/`) run from
   that folder, which is what "this repository" means here. Its
   `bootstrap.sh` and `template.yaml` go to the box, and its `releases.sha256`
   must list the zip you pass (`deploy.sh` refuses uncommitted changes under
   `deploy/beta-instance/`).

<details><summary>IAM permissions deploy.sh and delete.sh need (least privilege)</summary>

An admin role in a sandbox account works. Otherwise:

- CloudFormation: `CreateStack`, `UpdateStack`, `CreateChangeSet`,
  `ExecuteChangeSet`, `DescribeChangeSet`, `DescribeStacks`,
  `DescribeStackEvents`, `DescribeStackResource`, `GetTemplateSummary`,
  `DeleteStack`;
- IAM (for the stack): `CreateRole`, `DeleteRole`, `AttachRolePolicy`,
  `DetachRolePolicy`, `PutRolePolicy`, `DeleteRolePolicy`, `TagRole`, `GetRole`,
  `CreatePolicy`, `DeletePolicy`, `GetPolicy`, `CreatePolicyVersion`,
  `DeletePolicyVersion`, `ListPolicyVersions` (the stack's own policy),
  `CreateInstanceProfile`, `DeleteInstanceProfile`, `AddRoleToInstanceProfile`,
  `RemoveRoleFromInstanceProfile`, `PassRole` (the stack's role);
- EC2: `RunInstances`, `TerminateInstances`, `CreateSecurityGroup`,
  `DeleteSecurityGroup`, `AuthorizeSecurityGroupEgress`,
  `RevokeSecurityGroupEgress`, `CreateTags`, `Describe*`;
- S3 (the stack's bucket): `CreateBucket`, `DeleteBucket`, `PutBucketPolicy`,
  `DeleteBucketPolicy`, `PutEncryptionConfiguration`,
  `PutLifecycleConfiguration`, `PutBucketPublicAccessBlock`,
  `PutBucketOwnershipControls`, `PutBucketTagging`, `PutObject`, `GetObject`,
  `DeleteObject`, `ListBucket`;
- SSM: `GetParameter` (the public AMI parameter), `SendCommand`,
  `GetCommandInvocation`, `DescribeInstanceInformation`, `StartSession`,
  `TerminateSession`.

Session Manager preferences in the account (Run As, KMS encryption, session
logging) apply to the sessions below. With "Run As" set, the session runs as that
OS user; it needs `sudo` to reach `kirocrew`.
</details>

## Secrets and config

The box gets **machine keys only**. People (the operator who approves, the
reporter who files issues) keep their tokens on their own machines: an
approver's token next to the crews would let an agent approve its own merge
request. In the seed's output folder:

```bash
cd ~/issue-radar-ee-stand/<GitLab host>
umask 077   # the new files are 0600 from the start
grep -vE '^(owner|operator|reporter|[a-z0-9_]+_(owner|operator|reporter)):' secrets.yaml > box-secrets.yaml
printf 'Kiro API key: '; stty -echo; IFS= read -r K; stty echo; echo   # zsh and bash; not echoed
printf 'kiro_api_key: "%s"\n' "$K" >> box-secrets.yaml; unset K
sed -E 's/\{kind: file, path: secrets.yaml, key: (redmine_)?operator\}/{kind: not-carried}/' beta-kaboo.yaml > box-beta-kaboo.yaml
grep -E 'stand-(operator|merger):' box-beta-kaboo.yaml
```

The last line must show `{kind: not-carried}` for `stand-operator` and
`{kind: crew-vault, name: IR_EE_MERGER_TOKEN}` for `stand-merger`. A folder
seeded before the merger moved to the vault has a `beta-kaboo.yaml` whose merger
line is `{kind: file, path: secrets.yaml, key: merger}`; the bootstrap refuses
that. Seed again (`testenv/stand-seed.sh` renders the current
`testenv/stand-factory/ee-config.example.yaml`), or use a newer rendering of the
same project if the folder has one (for example `beta-kaboo.t18c.yaml`), or put
`{kind: crew-vault, name: IR_EE_MERGER_TOKEN}` on that line of
`box-beta-kaboo.yaml` by hand.

The `grep` keeps every machine key, other trackers' too (`redmine_automation`
and the like, when the seed also made a Redmine project). They go to the box
unused; the bootstrap's bot check covers only the forge's own keys.

Keep the `merger` key in `box-secrets.yaml` and the merger step in the config.
The box runs the merger as any install does: the config's merger step, a
`command` step the gateway starts every `every_secs`. The bootstrap puts the
`merger` key into the gateway's secrets vault as `IR_EE_MERGER_TOKEN` (the store
behind **Settings → Secrets**, which the crews' sandbox hides), not into
`~kirocrew/ee/secrets.yaml`, and the config reads it as
`{kind: crew-vault, name: IR_EE_MERGER_TOKEN}` (a current seed's
`beta-kaboo.yaml` already does; the commands below check it). The bootstrap refuses a config whose merger credential is
anything else. With the merger's token a crew could merge its own merge request
without your approval; the vault stops a crew from reading it, not from changing
the gateway's code (Known limits). The bootstrap also refuses every machine key
whose GitLab account is not a bot (`/user` answers `bot: false`).

The `sed` makes the config's `operator` credential `{kind: not-carried}`: the
person's token is not on this gateway. The dashboard's reads there run as the
automation bot, and its actions that need a person (approve, answer) are refused
with a note to act on GitLab itself. You approve and answer in GitLab with your
own account. The bootstrap refuses any other operator credential.
`deploy.sh` and the bootstrap refuse a `secrets.yaml` with a person's key and a
config that reads one. `deploy/beta-instance/secrets.example.yaml` lists the keys.

## Deploy

```bash
export AWS_PROFILE=<profile> AWS_REGION=<region>
bash deploy/beta-instance/deploy.sh --stack ir-ee-beta --owner <your login> \
  --bundle <path>/issue-radar-ee-0.1.3+kc0.14.0.zip \
  --secrets <path>/box-secrets.yaml --config <path>/box-beta-kaboo.yaml
```

About 10 minutes on a new stack. The last lines show the checks and the two
commands to open the dashboard (next section). It fails, and says why, unless:
the gateway listens on loopback only, only root reaches the instance metadata,
`ee-config apply` succeeded, a second `ee-config plan` is all `noop`, and
`GET /api/apps/issue-radar-ee/setup/check` answers `ok: true`.

Run it again to update; only the options you give change anything. Leave out
`--secrets` or `--config` to keep the files already on the box. The gateway's
data stays. To install a newer zip on an existing box:

```bash
bash deploy/beta-instance/deploy.sh --stack ir-ee-beta --owner <the stack's owner tag> \
  --bundle <path>/issue-radar-ee-0.1.3+kc0.14.0.zip
```

`--owner` is required on every run; give the stack's current `owner` tag
(`aws cloudformation describe-stacks --stack-name ir-ee-beta --query 'Stacks[0].Tags'`).
A second gateway ("A second gateway on the box") is stopped during the update and
starts again on its old release: run `sudo ir-ee-add-gateway b 5477` after it.

<details><summary>Options and updates</summary>

- `--name <Name tag>` (default `ir-ee-beta`), `--instance-type t3.medium|t3.large|...`
  (default `t3.large`; on an existing stack the instance is stopped and started,
  the disk stays), `--port <gateway port>` (1024-65535, default 5476).
- `--subnet <id>` and `--new-ami` **replace the instance on an existing stack**,
  and its disk with the gateway data and `secrets.yaml` goes with it. The AMI is
  kept on updates for that reason; patch with `dnf upgrade` in an SSM session.
- A newer zip updates the app (its data is kept). The Kiro Crew version comes from
  the zip's name (`+kc<version>`). A newer zip needs its sha256 in
  `releases.sha256` first.
- `ROLLBACK_COMPLETE` (a failed first create): delete the stack with `delete.sh`
  and deploy again. `UPDATE_ROLLBACK_FAILED`: do not delete; run
  `aws cloudformation continue-update-rollback --stack-name <stack>`, then deploy.
- If the bootstrap fails on a re-run, it starts the gateway again before it exits.
- **Updating from a T19 build (with the lease) to T22 or later.** Nothing reads the
  lease any more. Two leftovers stay until you delete them by hand; neither does
  any harm:
  - the branch `issue-radar-ee/lease` in each bound repository: delete it on the
    code host (GitLab: Repository, Branches; GitHub: the branch list), or
    `git push origin --delete issue-radar-ee/lease` from a checkout with push rights
    (a project archived or scheduled for deletion refuses it; leave it there);
  - `gateway.json` in each gateway's app data folder (the first gateway:
    `~kirocrew/.kiro/crew/apps/issue-radar-ee/data/gateway.json`; B:
    `~kirocrew/gw-<name>/apps/issue-radar-ee/data/gateway.json`). Delete it in an SSM session as `kirocrew`. Do not
    delete `gateway-switches.json`, which holds this gateway's Stop and Drain.
- A merge rule must name its people since T22: `merge.approvers` in the rule file,
  or `humans: [<login>, ...]` on the binding. Otherwise the built-in merger merges
  nothing and `/setup/check` reports `merger_no_humans`. When both name people, only
  the logins in both count: the binding's list is a ceiling the rule file can narrow.
  Leave the `humans` line out of the config to use the rule file's list alone (this
  setup); do not write `humans: []`, which means nobody counts. The factory merger on the
  box is not affected: it has its own `humans` list in `factory.yml`.
</details>

<details><summary>What gets created</summary>

`deploy/beta-instance/template.yaml`, one CloudFormation stack:

| Resource | Details |
|---|---|
| EC2 instance | Amazon Linux 2023 (latest at create, kept on updates), IMDSv2 required, 30 GiB gp3 encrypted root volume. A public IPv4 address for outbound traffic only (the default VPC has no NAT). No user data. |
| IAM role + instance profile | one customer managed policy with only what the SSM agent needs for Run Command and port forwarding: `ssm:UpdateInstanceInformation` (on the account's instances), and the `ec2messages` and `ssmmessages` actions. No Parameter Store, no S3, no Secrets Manager. |
| Security group | no inbound rules; outbound TCP 443 (downloads, the forge API, SSM) and TCP 22 (git to a forge over SSH) only. A forge on another port needs its own egress rule in `template.yaml`. DNS, the time service and IMDS are not filtered by a security group. |
| S3 bucket (drop box) | private, SSE-S3, TLS only, objects expire after one day; holds a file only for the seconds between upload and the box fetching it |

Tags: `Name`, `owner`, `purpose=issue-radar-ee-beta`, and
`ir-ee:managed-by=deploy/beta-instance` on the stack. `deploy.sh` and `delete.sh`
refuse a stack without that tag, and any name that does not start with
`ir-ee-beta`.

On the box (`deploy/beta-instance/bootstrap.sh`, run as root over SSM; every step
inside `~kirocrew` runs as the user `kirocrew`):

- `sshd` off; user `kirocrew` (locked password, no sudo) owns the gateway;
- an nftables rule (`ir-ee-imds-block.service`, loaded before the gateway) lets
  only root reach the instance metadata service, so crews never get the instance
  role's credentials;
- stock Kiro Crew from the README one-liner (`cli.sh --version <core>`) and
  kiro-cli from its installer, both downloaded first and checked against the
  sha256 in `bootstrap.sh`; glab and gh from their release rpms, also pinned;
- the release zip unpacked under `~kirocrew/issue-radar-ee/<release>` and its
  `install.sh all --no-wait` (the core patch if the zip has one, and the zip for
  Kiro Crew 0.14.0 has none; app installed, trusted, enabled);
  `auto_update` off (the zip is built for this Kiro Crew version); the config's GitLab host
  in `dashboard.gitlab_hosts`;
- `~kirocrew/ee/secrets.yaml` (the other machine keys) and `ee-config.yaml` (0600,
  folder 0700); the Kiro API key goes to `~kirocrew/.kiro/crew/.env` as
  `KIRO_API_KEY` instead, where the gateway reads it and hands it to kiro-cli;
  the merger's token goes into the gateway's vault (`~kirocrew/.kiro/crew/.vault`)
  as `IR_EE_MERGER_TOKEN`;
- a box set up by an older bootstrap ran the merger as the OS user `irmerger`
  from a systemd timer: that user, its units and files are removed;
- systemd unit `kirocrew-ee.service`: `kirocrew gateway --no-open --no-tunnel
  --port 5476` as `kirocrew`, restarted on failure, started at boot;
- `ee-config apply ~kirocrew/ee/ee-config.yaml`: forge, credentials, binding,
  crews, merger step (run by the gateway, as on a person's own machine).

Logs: `/var/log/ir-ee-bootstrap.log` and `/var/log/ir-ee-*-install.log` (root only).
</details>

<details><summary>How secrets reach the box</summary>

`secrets.yaml` never goes into a CloudFormation parameter, user data, an SSM
command or its output, or a log:

1. `deploy.sh` uploads it to the stack's drop bucket under a random prefix and
   makes a presigned GET URL valid 5 minutes.
2. One SSM command makes the box fetch it into a root-only 0700 directory and
   print the sha256 sums; `deploy.sh` compares them with the local files. On an
   update the gateway still runs then, so `curl` reads the URL as its config on
   standard input (a here-document, `fetch_lines`), never as an argument that
   `/proc/*/cmdline` would show (#642,
   `apps/issue-radar-ee/tests/install/test_beta_deploy.py`).
3. `deploy.sh` deletes the object at once (and on any exit). The SSM command
   history keeps only the URL, which points at a deleted object and expires.
4. The bootstrap writes it as the user `kirocrew` (created 0600) and removes the
   fetched copy. It never prints it.

Not an instance role with S3 read (more rights for the box), not an interactive
session's stdin (session logging would record it), not Secrets Manager (not every
user has it).
</details>

## Open the dashboard

In one terminal (keep it open); local port 15476, because your own Kiro Crew may
use 5476:

```bash
aws ssm start-session --target <instance id> \
  --document-name AWS-StartPortForwardingSession \
  --parameters '{"portNumber":["5476"],"localPortNumber":["15476"]}'
```

In a second one, get a sign-in link:

```bash
aws ssm start-session --target <instance id> \
  --document-name AWS-StartInteractiveCommand \
  --parameters '{"command":["sudo -u kirocrew -i kirocrew token --ttl 1h"]}'
```

It prints `http://localhost:5476?token=...`; open it with `5476` replaced by
`15476`. The token is a sign-in credential: do not paste it into issues or chat.
Run the command in a terminal: `AWS-StartInteractiveCommand` needs one (from a
script, wrap it in `script -q /dev/null aws ssm ...`). The link signs the browser
in with a cookie; the API takes that cookie, not the token as a Bearer header. To
call the API with curl, open the link once with `-c <cookie file>` and pass
`-b <cookie file>` after that, for example
`curl -b <cookie file> http://127.0.0.1:15476/api/apps/issue-radar-ee/setup/check`.
`deploy.sh` prints both commands with the instance id filled in; the id is also in
`aws cloudformation describe-stacks --stack-name <stack> --query 'Stacks[0].Outputs'`.

In the dashboard: the setup page (Settings, row "Setup") shows the checks, **Acting as**
which account each role uses.

<details><summary>A shell and the logs on the box</summary>

```bash
aws ssm start-session --target <instance id>
sudo less /var/log/ir-ee-bootstrap.log           # the last bootstrap
sudo journalctl -u kirocrew-ee -n 200 --no-pager  # the gateway, its steps included
sudo -u kirocrew -i                               # as the gateway user
```

`kirocrew token` has to run on the box as `kirocrew`: the gateway admits a token
request only from a process in its own host namespaces (this is why the unit
uses no `PrivateTmp`/`ProtectSystem`). Add `--port <port>` if you deployed with
`--port`. With Session Manager logging on, an interactive session's output (the
token) is logged.
</details>

## Use it

File an issue in the bound project (Ka-Boo!: `ee-probe/ka-boo` on your GitLab)
with your own account. Then:

| Step | Who acts | Account on GitLab (stand seed) |
|---|---|---|
| file the issue | you | your account (`ee-reporter` in the e2e) |
| label it `tier::1` | triage crew (`triager` role) | bot of `ee-seed-triager` (Reporter) |
| push a branch, open the merge request | crew Alpha (`crew_alpha`) | bot of `ee-seed-crew_alpha` (Developer) |
| approve the merge request | you, in GitLab | `ee-operator` (Developer; listed in `humans` of the project's `factory.yml`) |
| merge | the merger step, run by the gateway | bot of `ee-seed-merger` (Maintainer) |
| the app's own reads and comments, and what the dashboard reads for you (its actions that need a person are refused) | `automation` | bot of `ee-seed-automation` (Developer) |

Which issues get a merge request is up to the tiers in the project's
`factory.yml`. Ka-Boo! has one, T1 (Fix): the code contradicts a documented line
(README, docs, a test or a docstring), and the triage comment quotes that line.
So a first issue that goes all the way names the file and line of the
documentation, quotes it, and says what the code does instead, for example
"`docs/modules/realtime.md:62` says every `/player` disconnect is logged with the
handshake path; `realtime/player.py:94` logs it without one". The triage crew
answers every other issue (a question, a docs request, new behaviour, a docstring
that is the odd one out against the docs) with a comment and the
`crew: needs human` label, and nothing more happens until a person acts. On a
kept stack (2026-11-09) the triage comment came 3 to 15 minutes after the
issue was filed, the merge request about 5 minutes after the `tier::1` label,
and the merge a few seconds after the approval once the `check` job had passed.

The setup page's Steps section shows the merger step's last runs and its log.
The merger merges only a merge request that one of `humans` approved and whose
`check` job passed. Approve and answer in GitLab: the box's dashboard refuses a
person's actions.

## A second gateway on the box

A second gateway ("B") on the same instance takes the first one's config from an
`ee-config export --with-secrets`, with its own data home (`~kirocrew/gw-<name>`),
its own port and 127.0.0.1 only. Both keep running, and both run their crews: the
crews share the issues through their claims, so each issue is worked by one crew.
On B each repository arrives with merging and triage switched off, so only the first
gateway triages and merges (#568, `docs/modules/config.md`, "Two gateways on one binding").

```bash
aws ssm start-session --target <instance id> --document-name AWS-StartInteractiveCommand \
  --parameters '{"command":["sudo ir-ee-add-gateway b 5477"]}'
```

It ends with what each gateway runs: the first `merges: <n> repositories`; B
`merges: 0 repositories`. To see it again, run `ee-config gateway` on that gateway
(B with `--port 5477 --home /home/kirocrew/gw-b`); a repository's switches are in
its Merging and triage block on that gateway's Setup page:

```bash
aws ssm start-session --target <instance id> --document-name AWS-StartInteractiveCommand \
  --parameters '{"command":["sudo -u kirocrew -i bash issue-radar-ee/current/app/issue-radar-ee/bin/ee-config gateway --port 5477 --home /home/kirocrew/gw-b"]}'
```

Forgetting a switch is harmless: a triage crew leaves an issue that already has a
tier or a triage comment, and the merger never merges a merge request twice.

<details><summary>Moving the merging to B</summary>

B starts without the merger's token: its vault is not hidden from the first
gateway's crews (Known limits). Its `/setup/check` and verify warn
`merger_secret_missing`; its merging is off anyway. To let B merge a repository instead
of the first gateway: give B the token, then turn "Merges here" on in that repository's
Merging and triage block on B and off on the first gateway. To move it back: the other
way round, then delete B's copy.

```bash
aws ssm start-session --target <instance id> --document-name AWS-StartInteractiveCommand \
  --parameters '{"command":["sudo ir-ee-add-gateway b 5477 merger"]}'
# then the two switches on the Setup pages; back: the switches the other way round, then
aws ssm start-session --target <instance id> --document-name AWS-StartInteractiveCommand \
  --parameters '{"command":["sudo ir-ee-add-gateway b 5477 merger-off"]}'
```

The triager moves the same way ("Triages here"); it needs no token copy: the triager's
token came with the bundle.
</details>

B's dashboard: forward its port to a free
local port (15477, as 15476 is taken while the first forward is open),

```bash
aws ssm start-session --target <instance id> \
  --document-name AWS-StartPortForwardingSession \
  --parameters '{"portNumber":["5477"],"localPortNumber":["15477"]}'
```

get its sign-in link with
`sudo -u kirocrew -i env KIROCREW_HOME=/home/kirocrew/gw-b kirocrew token --port 5477 --ttl 1h`
(in a session as above), and open it with 5477 replaced by 15477.

<details><summary>Details</summary>

- `ir-ee-add-gateway` (`deploy/beta-instance/add-gateway.sh`, installed by the
  bootstrap) copies only the Kiro API key from the first gateway, installs the
  app into B's home, then starts
  `kirocrew-ee-<name>.service` (same metadata block), applies the bundle (operator not carried;
  the merger step comes with it but does not run while the repository's merging is off on B; the
  merger's token does not: "Moving the merging to B") and checks that a second
  plan is all noop. The bundle file exists only during that run (0600, in B's home).
- Run it again after `deploy.sh` updated the box: B gets the new app and the
  first gateway's config again; a repository's switches on B stay as a person set them.
- After it starts a gateway it waits until that gateway answers `/api/health`
  and `kirocrew token` gives a sign-in link, at most 300 seconds
  (`sudo env READY_SECS=600 ir-ee-add-gateway b 5477` for a slower box); past the
  limit it stops and says which of the two it waited for. If a gateway is
  started again by systemd during the config steps, it stops and names the unit.
  Either way, run the same command again: every step checks what is there.
- Remove B: `sudo systemctl disable --now kirocrew-ee-b`, then
  `sudo rm -rf /home/kirocrew/gw-b /etc/systemd/system/kirocrew-ee-b.service`.
</details>

## Cost

us-east-1 on-demand prices (AWS Price List API, 2026-11-08):

| Item | Running | Stopped |
|---|---|---|
| `t3.large` | $0.0832/h | $0 |
| 30 GiB gp3 ($0.08 per GiB-month) | $0.0033/h | $0.0033/h |
| public IPv4 address | $0.005/h | $0 (released on stop) |
| S3 drop bucket, SSM | under $0.001/h | $0 |
| **Total** | **about $0.092/h (about $66 per 30 days)** | **about $0.0033/h** |

`t3.medium`: about $0.050/h, room for one or two crews at once (`t3.large`: a
few). T3 runs in unlimited mode: a CPU above baseline (30% for t3.large) for long
costs $0.05 per vCPU-hour extra. Kiro usage of the crews is billed to the Kiro
account of the API key.

## Stop, start, delete

```bash
aws ec2 stop-instances --instance-ids <instance id>    # keeps the disk; storage cost only
aws ec2 start-instances --instance-ids <instance id>   # the gateway starts at boot
bash deploy/beta-instance/delete.sh --stack ir-ee-beta # everything, disk and secrets included
```

Start a stopped instance before you run `deploy.sh` against it (otherwise it
waits 10 minutes for SSM and gives up). `delete.sh` shows the account, region,
instance and bucket and asks you to type the stack name (`--yes` skips that); it
empties only the stack's own drop bucket, deletes the stack and waits until it is
gone.

## Known limits

<details><summary>Check on your own box</summary>

Measured on the throwaway stacks and again on a kept one (2026-11-09); check
them on a box you keep. Each check runs **as a crew sees the box**: in a running
crew's user and mount namespaces, as `kirocrew`. In an SSM shell, as root:

```bash
P=$(pgrep -f '^/home/kirocrew/.local/bin/kiro-cli acp' | head -1)   # a crew's agent
crew() { nsenter -t "$P" -U -m -S "$(id -u kirocrew)" -G "$(id -g kirocrew)" -- "$@"; }
```

`nsenter` does not carry the crew's seccomp filter, so this view is a little
wider than the crew's own. A root shell, or `sudo -u kirocrew` outside these
namespaces, is the gateway's view, not a crew's: there the vault and the merger
step's environment are readable by design.

- The vault is hidden and empty for a crew:
  `crew ls -la /home/kirocrew/.kiro/crew/.vault` lists nothing, and
  `crew /home/kirocrew/.kiro/crew-venv/bin/python3.12 -c "from kiro_crew.secrets.vault import SecretVault; print(SecretVault('/home/kirocrew/.kiro/crew').get('IR_EE_MERGER_TOKEN') is None)"`
  prints `True` (the same line without `crew` prints `False`).
- The merger step's environment is closed to a crew. The step's process
  (`<the gateway's core Python> -I factory/factory-merger.py ...`, a child of the gateway, a few
  seconds every `every_secs`) has `FACTORY_MERGER_TOKEN` in its environment; root
  and the gateway user outside the sandbox see it there. For a crew,
  `crew cat /proc/$(pgrep -o -f 'kirocrew gateway')/environ` is refused, and
  `crew sh -c 'P=FACTORY_MERGER; for i in $(seq 600); do grep -l "${P}_TOKEN=" /proc/[0-9]*/environ; sleep 0.2; done 2>/dev/null'`
  prints nothing over two minutes (the pattern is split so the scan does not
  find its own command line, which `sudo` copies into `SUDO_COMMAND`). If that
  scan finds the step's process, a crew can read the merger's token while it
  runs: add that to the limits below.
- No file holds the merger's token: with the value in a root-only file `<f>`
  (from the `SecretVault` line above, with `.reveal()`, run outside `crew`),
  `grep -rlF -f <f> /home/kirocrew /tmp /etc /var/lib` lists nothing, as root
  and under `crew` (copy `<f>` somewhere the crew can read for that run, delete
  it after).
</details>

- **A crew can read and write the gateway's files.** Stock Kiro Crew (checked
  on v0.12.0) runs every crew as the gateway's OS user, with no per-crew user. The EE shims
  inside a crew's sandbox read the crew, triager and automation tokens from
  `~kirocrew/ee/secrets.yaml`, so a crew that sets out to read that file gets
  them; none of these accounts can merge into `main` (Developer and Reporter).
  The sandbox also leaves most of `~kirocrew` writable (measured from inside it:
  the app's code and data, the core venv's site-packages, `~/.local/bin`), so a
  crew that attacks the box can change what the gateway runs.
- **A crew that works outside its worktree acts as `automation`** (until #379, which
  tells a crew's chat by its id: it is now its crew in any folder). The EE shims
  pick the account by the folder a command runs in. Measured on a kept stack
  (2026-11-09): the triage crew cloned the project into `$KIROCREW_SCRATCH` and
  posted from there, and its comment and `tier::1` label came from the
  `automation` bot (Developer), not from the triager (Reporter); the shim logged
  `as automation (agent outside a crew worktree)`. The merge still needs a
  person's approval and the merger, but the setup page's "Acting as" does not
  always hold for crews: check who wrote a triage comment in the issue's history.
- **The vault stops reads of the merger's token, not code or data rewrites.**
  From inside a crew's sandbox the vault (`~/.kiro/crew/.vault`) is hidden and
  `/proc/<pid>/environ` of other processes is refused, so a crew cannot read the
  token. The merger step, the gateway that reads the vault and the app's data
  (which credential each role reads) are files a crew can change, so a crew that
  rewrites them can still merge with the merger's rights. A crew that changed the
  core venv before a `deploy.sh` with `--secrets` would also see the token while
  the bootstrap writes it into the vault.
- **A second gateway's vault is not hidden from the first gateway's crews.** The
  sandbox hides the default data home's vault and the running gateway's own,
  not the vault under `~kirocrew/gw-<name>` (from the core's sandbox code; not
  measured). So the merger's token goes into B's vault only while B works the
  binding (`ir-ee-add-gateway b 5477 merger`, then `merger-off`); during that
  time gateway A's crews can read it.
- **The backstop is an approval rule on the code host, and GitLab CE has none.**
  A rule the code host enforces refuses that merge whatever the gateway runs, as
  long as the merger's own token can neither satisfy it, skip it nor change it
  (GitHub: a ruleset that needs a code owner's review, a CODEOWNERS whose `*`
  line and every line after it name people only, no bypass, the merger without
  admin; GitLab Premium/Ultimate: an approval rule
  only people can satisfy, the merger a Developer allowed to merge but not to
  push). The setup
  page (step 7) and `GET /setup/check` say per repository whether it is there
  (`forge_gate_*`). The test stand runs GitLab Community Edition, which has no
  approval rules: there, the merger's own check is the only gate, and the box
  can merge without a person's approval if a crew rewrites the gateway. What
  stays off the box either way: every person's token (so a crew cannot approve),
  and the instance role (IMDS is root-only). A request to Kiro Crew to close the
  write gap: `docs/upstream-requests.md`.
- **A crew can read the Kiro API key.** The gateway hands `KIRO_API_KEY` to
  kiro-cli in its environment, and the agent's own commands inherit it (seen in
  the environment of the sandboxed kiro-cli and its child processes). A crew could
  use or leak the key: it reaches the Kiro account (usage, billing), not GitLab.
  Use a key of an account meant for this box, and rotate it if an issue looks like
  an attempt to extract it.
- Whoever may run SSM commands on the instance in this account can read
  everything on it.
- **Any agent session of the box's user can act as another crew.** The zip for
  Kiro Crew 0.14.0 has no core patch, so from the first start crews use the
  `ee-crew` command and `/setup/check` reads `mode: cli`. `ee-crew` knows a crew
  by the folder it is called from, not by a session the core names, so an agent
  session of user `kirocrew` that runs it from another crew's folder can act as
  that crew (`docs/modules/core-boundary.md`, "Without the core patch").
- A `kirocrew update` on the box replaces the core with another version than the
  zip is built for. `deploy.sh` with the same zip installs the zip's Kiro Crew
  version again.
- boto3 is not in the zip: the optional `aws-secretsmanager` credential source
  needs it in the core venv (`INSTALL.md`).
