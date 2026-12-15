# Add a factory gateway, and move the factory gateway to another machine (operation C)

- Status: accepted on 2026-11-20. The steps were filed as #194 to #200; all seven are merged
  into `beta/v0.2`. Its move part is replaced by `docs/designs/move-carries-state.md`. This text is a rewrite of
  the accepted design for two readers, the owner and the builders. The rewrite changed no
  decision, step, check or name. On 2026-11-21 seven questions the rewrite found were decided;
  they are in the text and listed under "Open questions", "Closed on 2026-11-21".
- Sandbox kind removed by #382 (2026-11-24): `install.sh sandbox` is gone. A sandbox home (the
  folder `install.sh sandbox` made, marked `.ir-ee-sandbox`) is converted once into a factory home
  (the folder `install.sh factory` makes, marked `.ir-ee-factory`) with
  `install.sh factory convert --home <home>`. What this text says about the sandbox kind of install
  no longer holds.
- Short design (T3, a behaviour change). Part of #93 and #24.
- Builds on `docs/designs/factory-lifecycle.md`: it takes operation C from there and adds the
  move, which the milestone "Closed beta" promises ("Move the gateway from the laptop to a dev box
  or a virtual machine") and which had no design.
- Code read on `origin/beta/v0.2` at `ee783ee1`. The file and line facts are in the section
  "Code references"; the text points at them as (ref 3).

## Summary

Two operations on a factory that already runs on the person's laptop.

### Add

The person says to the agent on their laptop: "add a factory gateway on my server".

What happens:

1. The agent installs a second, empty gateway on the server.
2. The first gateway writes the factory's settings and the crews' accounts into one file (the
   *bundle*), without the two accounts that sort issues and merge.
3. The agent copies the file to the server and applies it there.
4. The agent deletes the file on both machines.
5. On a server, the person signs in to Kiro once.

What the person ends up with:

- Two gateways work the same repository. Both run crews that take issues and open merge requests.
- Only the first gateway sorts new issues and merges.
- The second gateway cannot do those two things even if someone switches them on, because it was
  never given the two accounts they need.

```mermaid
sequenceDiagram
  actor P as The person
  participant A as Own gateway's agent
  participant G1 as First gateway
  participant G2 as Added gateway
  participant F as Code host
  P->>A: add a factory gateway on my server
  A->>G2: install an empty gateway
  A->>G1: write the bundle without triager and merger
  G1->>G2: the bundle, copied by the agent over SSH
  A->>G2: apply the bundle, delete the file
  A->>G1: delete the file
  P->>G2: sign in to Kiro, on a server only
  G1->>F: crews work, triage, merge
  G2->>F: crews work only
```

### Move

**Replaced by `docs/designs/move-carries-state.md`** (#317): a move now carries the factory's
state, pauses the factory itself, leaves the old gateway switched off and deletes nothing. Section
5 below says the same. The summary below is the move as it was first built.

The person says: "move my factory gateway to my server".

What happens:

1. The agent checks that no work is half done. If some is, it lists it and stops.
2. The agent stops sorting and merging on the laptop.
3. The agent installs an empty gateway on the server.
4. The agent stops the laptop's gateway, then copies the settings and the crews' accounts to the
   server.
5. The person types again on the server what did not travel (their own token, and the merger's
   secret unless it came in the bundle) and signs in to Kiro there.
6. The agent starts sorting and merging on the server, and a test issue goes from open to merged
   there.
7. The agent asks once and deletes the old gateway from the laptop.

What the person ends up with:

- The factory runs on the server. Nothing of the factory gateway is left on the laptop; it keeps
  the person's everyday gateway.
- At no moment did two gateways merge.
- The person's own token was never copied.

```mermaid
sequenceDiagram
  actor P as The person
  participant A as Own gateway's agent
  participant O as Old gateway, laptop
  participant N as New gateway, server
  P->>A: move my factory gateway to my server
  A->>O: check nothing is half done, switch triage and merge off
  A->>N: install an empty gateway
  A->>O: stop the gateway
  O->>N: settings and crews' accounts, copied by the agent
  P->>N: type own token, the merger's secret if it did not travel, sign in to Kiro
  A->>N: switch triage and merge on, run a test issue
  A->>P: Delete the old factory gateway on this machine?
  P->>A: yes
  A->>O: delete
```

## Motivation

### Who asks for this

A person who runs the factory on a laptop (macOS) for a repository of their own, and has a Linux
server. Two things happen next.

- **One machine is not enough.** The person has a server that is idle, and wants crews there to
  work issues of the same repository at the same time. That is **add**.
- **The laptop is closed at night.** The factory stops when the lid closes. The person wants the
  factory on a machine that is always on. That is **move**.

### What the person must do today

There is no supported way on the person's machine. The skill that sets up the factory stops when
the person says the first gateway keeps serving the same repository, and tells them this is "not
built yet" (ref 20).

What exists is a hand procedure in `EE/INSTALL.md`, "Move the config to another gateway":

1. The person exports the settings with their secrets into a file.
2. The person switches sorting and merging off on the new gateway by hand.
3. The person applies the file there.
4. The person deletes the file on both sides.

A script for our own beta server does the same as root (ref 5).

### What goes wrong today

- **Two gateways can both sort issues and both merge.**
  - The export file carries the triager's token (ref 6), and a merger kept as a plain token file
    travels too (ref 8). So the second gateway receives both accounts.
  - The only thing that keeps it from using them is a pair of switches in a file. When that file
    is missing, both switches count as on (ref 11), and the crews can write the file.
  - Two triagers can put two triage comments on one issue, and on GitHub two different tier
    labels.
  - Two mergers mean the merger's secret, the right to merge, sits on two machines where one was
    meant.
- **Leaving the accounts out by hand does not help.** A triager or merger with no account of its
  own quietly uses the shared `automation` account (ref 9). So the second gateway would still
  triage and merge, under another name.
- **A move loses work.** A crew's record of the issue it took is kept on its own gateway (ref 17).
  If that gateway is gone, another crew may take the issue over only after 48 hours without
  activity (ref 18), and never while its merge request is open (ref 19). Issues in flight are
  then worked by nobody.
- **A move by hand has no order.** If the new gateway is switched on before the old one is off,
  two gateways merge. If the old one stays on the laptop, stopped, it still holds the merger's
  secret and the triager's token, and one start gives two mergers again.
- **The person's own token could travel.** The export has a flag that carries it
  (`--include-human-credentials`). An approval made with that token counts as the person's.

## Goals

- **Add.** The own gateway's agent adds a second factory gateway to a running factory, on this
  machine or on a server over SSH. Crews of both gateways work the same repository. Only the first
  gateway triages and merges, also when the second gateway's switch file is deleted.
- **Move.** The own gateway's agent moves the factory gateway from the laptop (macOS) to a server
  (Linux). At every moment at most one gateway triages and merges. The person's own token never
  travels. At the end nothing of the factory gateway is left on the laptop.
- After each, issues of T1, T2, T3 and T5 go from open to merged.

## Non-goals

- **Carrying work in flight.** A move does not carry the crews' records of issues they hold, their
  logs, their checkouts or Factory Costs' history. The move waits until nothing is in flight
  (decision O4).
- **Turning an added gateway into the main one** ("add, then promote"). A move is always a new
  gateway with the full copy (decision O6).
- **Changing what the plain export writes.** `ee-config export --with-secrets` without the new
  flag writes what it writes today (the owner, 2026-11-17).
- **A dashboard sign-in or the person's token on an added gateway** (decision O7).
- **Two releases on one repository.** Both gateways are installed from the same installer bundle;
  a newer one on the added gateway is operation B's question (decision O8).
- **Making the claim rule code.** That no issue is taken twice stays a rule the crews follow
  (ref 12); see "Known gaps".
- **A GitLab behind single sign-on on a server.** That is `docs/designs/sso-proxy.md`.
- **A new use for `add-gateway.sh`.** The beta server's script (root, systemd, a shared core)
  stays for the beta server (ref 5).

## Terms

| Term | What it is |
|---|---|
| **Gateway** | One running copy of Kiro Crew on a machine: a folder of its own (its *home*), a port, and the agents that run in it |
| **Own gateway** | The person's everyday gateway. The person talks to its agent. It has no factory in it and acts with the person's own logins |
| **Factory gateway** | A gateway only for the factory. It runs the crews, the triager and the merger. It has its own home, port and copy of Kiro Crew (its *core*, in `<home>-core`), *pinned*: kept at the one version the factory was built for, with self-update off. The operating system starts it when the person logs in (its *login service*) |
| **Sandbox home** | The home of a gateway made by the sandbox install, `install.sh sandbox`, with the mark file `.ir-ee-sandbox`. A factory that started there may still run there. `install.sh factory` refuses such a home, so a move from it uses the sandbox's own commands (section 5) |
| **`carrier`** | The person's command for the factory gateways of a machine, installed by uv from this repository (`docs/designs/carrier-by-uv.md`). `carrier move <old> <user@host> --plan` prints a move's lines with the factory's own values and reads files only (#519) |
| **Installer bundle** | The zip the factory is installed from. Not the same thing as "the bundle" below |
| **Kiro sign-in** | The login of `kiro-cli`, the program the agents run on. Each machine needs one; on one machine all gateways share it |
| **First gateway** (gateway 1) | The factory gateway that already runs the factory. It triages and merges |
| **Added gateway** (gateway 2) | A further factory gateway on the same repository. It runs crews only |
| **Binding** | One repository connected to a factory gateway: where its code and issues live, which crews work it, and which account each role uses there |
| **Forge** | The code host: the corporate GitLab, a GitLab on a virtual machine, or GitHub |
| **Crew** | An agent that takes an issue, writes the change and opens a merge request, under an account of its own on the forge. A gateway *wakes* a crew when there is an issue for it |
| **Step** | A piece of factory work the gateway runs on a schedule by itself, with no crew: the `triager` step, the `merger` step |
| **Tier** | The size class the triager gives an issue, T1 to T5, as a label. It decides whether a person must approve the merge |
| **Triager** | The part of the factory that reads a new issue and sets its tier label (T1 to T5), under its own account. It runs as a triage crew or as a `triager` step |
| **Merger** | The part that merges a merge request once the checks and approvals are there, under its own account. It runs as a `merger` step |
| **Role** | Who an action on the forge is done as: a crew, `triager`, `merger`, `automation` (the shared account for everything else) or `operator` (the person) |
| **Credential** | What lets a role act on the forge: a token or a key, stored on the gateway under a name |
| Credential kind **`file`** | The token's value sits in a file on the gateway that only the person's user can read. The crews run as that user, so they can read it. It travels in a bundle |
| Credential kind **`crew-vault`** | The secret sits in Kiro Crew's vault on that gateway, which that gateway's crews cannot read (crews of another gateway on the same machine can, see "Security considerations"). Only its name travels, never its value. The merger's secret and the person's token are kept this way (ref 8) |
| Credential kind **`not-carried`** | A placeholder. It says "this role has a credential, and it is not on this gateway". Reading it gives no token and raises the error `credential_not_carried` (ref 10) |
| **The switches** | Two on/off settings of one gateway, "triager" and "merger", kept in a file in that gateway's data. No file means both on (ref 11) |
| **The bundle** | The exported config: one file that holds a gateway's settings and the values of its `file` credentials. It is written so that only the person's user can read it, copied to the other gateway, applied there, and deleted |
| **Second-gateway bundle** | A bundle made for an added gateway. It leaves the merger's and the triager's credentials out and puts the placeholder in their place |
| **State pack** | One private tar of a stopped gateway's state for a move, made on the old gateway with `install.sh factory state pack --home <old> -o <pack>`: the crews' ids, ledgers, worktree changes and memory, listed with their sha256 in its `MANIFEST.json`. With `--with-secrets` it also carries that gateway's vault (`.vault/`). The move gives it to `factory config --state <pack>`, which reads it, and then to `install.sh factory state unpack`, which lays it into the new home and puts the pack's vault in place of the new gateway's (`docs/designs/move-carries-state.md`) |
| **Claim** | A crew's mark on an issue that says "I am working this": a comment with a marker, and the label `crew: in progress`. A claim is *live* while its crew is still working or waiting on the issue |
| **Tracker** | Where a binding's issues live when that is not the forge itself, for example Redmine |
| **Ledger** | A crew's own record of the issues it holds. It is kept on that crew's gateway and nowhere else |
| **Setup page** | Settings, row "Setup", in a factory gateway's dashboard |
| **The radar** | Issue Radar EE, the first app of a factory gateway: it keeps the bindings, the crews and the role accounts. Each binding gives the repositories it serves, each with its forge entry, its sign-in proxy and its read account (the `automation` role) |
| **Bot accounts** | The forge accounts that are not people (the crews', the merger's, the triager's). Factory Costs does not count their comments as a person's. Since #548 the radar names them for each repository; nothing is typed |
| **Factory Costs** | The second app of a factory gateway: a dashboard page that shows what each task cost. Since #319 it has no connection of its own: it reads the repositories the radar serves, each the way the radar reads it, and keeps only the price of a credit and the budget (since #548 the radar names the bot accounts too) |
| **Trial** | A live run of one operation: a tester agent plays the person, a check script decides pass or fail, and everything made is removed (`docs/designs/lifecycle-stand.md`) |

## Design

One example runs through this section.

- The person has a macOS laptop. On it run the own gateway and one factory gateway: home
  `~/ir-ee-factory`, port 5488, serving one repository.
- The person also has a Linux server, reached as `ssh build1`.
- First the person adds a gateway on the server: home `~/kirocrew-factory`, port 5490, the
  defaults of `install.sh factory`.
- Later the person moves the laptop's factory gateway to the same server: home
  `~/kirocrew-factory-main`, port 5491.

The homes and the ports 5490 and 5491 are example values; the person may name others.

### 1. The picture

**Add.** Before: the laptop's factory gateway does everything. After: the server's gateway also
runs crews. What travels is one file, the second-gateway bundle.

```mermaid
flowchart LR
  subgraph L["The person's laptop, macOS"]
    OWN["Own gateway<br/>the agent the person talks to"]
    G1["Factory gateway 1, port 5488<br/>runs: crews, triager, merger<br/>holds: tokens of crews, triager, automation,<br/>the merger's secret, the person's token"]
  end
  subgraph S["Linux server build1"]
    G2["Factory gateway 2, port 5490<br/>runs: crews only<br/>holds: tokens of crews and automation<br/>triager and merger: a placeholder, no token"]
  end
  R[("The repository on the forge")]
  OWN -- "installs gateway 2 over SSH" --> G2
  G1 -- "second-gateway bundle, copied with scp, then deleted on both sides" --> G2
  G1 -- "takes issues, opens merge requests, triages, merges" --> R
  G2 -- "takes issues, opens merge requests" --> R
```

**Move.** Before: the factory gateway is on the laptop. After: it is on the server, and the
laptop keeps only the own gateway, the installer bundle and the Kiro sign-in.

```mermaid
flowchart LR
  subgraph L["The person's laptop, macOS"]
    OWN["Own gateway<br/>stays"]
    OLD["Old factory gateway, port 5488<br/>switches off, then stopped,<br/>deleted after the person's yes"]
  end
  subgraph S["Linux server build1"]
    NEW["New factory gateway, port 5491<br/>runs: crews, triager, merger<br/>switches on only after the check"]
  end
  P(["The person, in their own terminal and browser"])
  R[("The repository on the forge")]
  OWN -- "installs the new gateway over SSH" --> NEW
  OLD -- "full bundle: settings, crews, tokens of crews, triager, automation" --> NEW
  P -- "types again: their own token, the Kiro sign-in,<br/>the merger's secret if it did not travel" --> NEW
  NEW -- "takes issues, triages, merges" --> R
```

Not on the arrows of a move, because they do not travel:

- the person's token;
- the secrets in the vault;
- the crews' ledgers, logs and checkouts;
- the switches.

### 2. Add, from the sentence to the end

The person says to the own gateway's agent: "add a factory gateway on build1".

- The own gateway's agent runs the add, not the factory gateway itself, because installing a
  gateway is done from outside it.
- The same commands run for a second gateway on the laptop and for one on a server; on a server
  each is sent over SSH.
- Nothing needs root.

```mermaid
sequenceDiagram
  actor P as The person
  participant A as Own gateway's agent
  participant G1 as Gateway 1, laptop
  participant G2 as Gateway 2, build1
  P->>A: add a factory gateway on build1
  A->>G2: 1. unpack the installer bundle, enable-linger
  A->>G2: 2. install.sh factory, both switches off
  A->>G2: 2. GET /setup/check: git, forge CLI, kiro-cli there? (#233) else stop
  A->>G1: 3. ee-config export --with-secrets --second-gateway
  G1->>G2: 4. scp -p the bundle
  A->>G2: 5. install.sh factory config --as added
  A->>G1: 6. delete the bundle, check both sides
  P->>G2: 7. kiro-cli login, on a server only
```

1. **The agent picks a home and a port, and prepares the server.**
   - Each gateway needs a folder and a port nobody else uses.
   - On a server the agent unpacks the same installer bundle there, so both gateways run the same
     release.
   - The agent runs `loginctl enable-linger`: without it Linux stops the gateway when the last SSH
     session ends (ref 31). If Linux refuses, the add stops and the agent gives the person that
     command to run.
2. **The agent installs an empty factory gateway.**
   `bash install.sh factory --home ~/kirocrew-factory --gitlab-host <host>` on build1; it takes the
   first free port from 5490 and prints it, since a command that names a port is refused by the
   agent's shell rule (#274).
   - The gateway must exist and answer before it can take settings.
   - It starts with both switches off, so it cannot triage or merge while it is still empty.
   - It must know the forge's host name before the first start, or it refuses a GitLab forge
     (ref 21). The agent reads the host names from gateway 1's plain export, which has no secret
     values.
   - The server must have git, the code host's program (`glab`, `gh`) and kiro-cli (#233).
     `install.sh factory` ends with "This machine still needs: ..." when one is missing, with
     the command that installs it. The agent then reads `GET /setup/check` on the new gateway;
     while it shows `git_missing`, `glab_missing`, `gh_missing` or `agent_not_ready`, or the list
     names a program, the add stops there and the agent gives the person the commands. No bundle
     is written before that.
3. **Gateway 1 writes the bundle.**
   `ee-config export --with-secrets --second-gateway -o <file>` on gateway 1.
   The added gateway needs the bindings, the crews and the crews' tokens, and must not get the
   triager's and the merger's. The command writes exactly that (section 3 says what is inside).
4. **The agent copies the file to the server.** `scp -p <file> build1:<file>` (ref 32).
   The file holds token values, so it goes only over SSH with its access mode kept. It never
   passes through a chat, and the agent never opens it.
5. **The agent applies it on gateway 2, through one command that keeps the order.**
   `bash install.sh factory config --home ~/kirocrew-factory --from <file> --as added` on build1.
   The order is where a mistake would hurt: switches off, the right kind of bundle, apply, delete
   the file. So one tested command does all four, and the agent does not run the single steps by
   hand.
6. **The agent deletes the file on gateway 1** and checks that it is gone on both sides. The file
   is the only place where the tokens exist outside a gateway.
7. **On a server only: the person signs Kiro in.** The person runs `kiro-cli login` in their own
   SSH terminal (ref 33). The crews on the server need a Kiro sign-in of their own machine. On the
   laptop the sign-in is shared with the own gateway, so there the person does nothing at all.

The end:

- Gateway 2 runs the same crews on the same repository.
- The person typed one sentence and, for a server, one sign-in (and the `loginctl enable-linger`
  command only if Linux refused it to the agent).

**What `install.sh factory config --home <dir> --from <bundle> --as added|moved` does.** On the
machine of that home it:

1. requires a home that `install.sh factory` made (it carries the mark `.ir-ee-factory`, ref 29)
   and whose gateway answers;
2. refuses unless `ee-config gateway` there prints `triager off` and `merger off`;
3. refuses a bundle that others can read, an `--as added` bundle without the second-gateway header
   line, and an `--as moved` bundle with it;
4. with `--as moved` (since #514), puts the vault secrets the bundle's `crew-vault` credentials
   name (the operator's and the merger's tokens) in place, before anything is applied. When the
   state pack given with `--state` carries a vault, each one must be in it, and its value there
   is set in the new gateway's vault: the `state unpack` after the apply lays the pack's vault in
   place of the new gateway's, so a secret typed only on the new gateway would be gone. With no
   pack, or a pack without a vault, each one must be in the new gateway's vault already. A
   missing one is refused with the bundle kept; the refusal names the missing secrets and the
   two ways to bring them (the pack made with `--with-secrets`, or Settings > Secrets on the new
   gateway). A pack or vault that cannot be read is refused like 1 to 3;
5. runs `ee-config apply`, then `ee-config plan --check`, which must be all `noop`, that is, a
   second apply would change nothing (as the beta server's script does, ref 30);
6. deletes the bundle when it ends, also after a refusal or a failure (since #233 one refusal
   keeps it: a gateway without git or the code host's program, checked after 1 to 3, so the
   person can install it and apply again; this changes the deletion step of the order; since #514 the
   refusal of item 4 for a missing vault secret keeps it too);
7. prints `ee-config gateway` and the warnings of `GET /setup/check`.

```mermaid
flowchart TD
  A["Home made by install.sh factory, gateway answers?"] -- no --> X["Refuse, delete the bundle"]
  A -- yes --> B["Both switches off?"]
  B -- no --> X
  B -- yes --> C["Bundle private and of the kind named?"]
  C -- no --> X
  C -- yes --> T["Setup check: git and the program of each code host of the bundle there?"]
  T -- "a program missing (#233)" --> K["Refuse, keep the bundle, say what to install"]
  T -- "check not readable" --> X
  T -- "yes, --as added" --> D["ee-config apply, then plan --check, all noop?"]
  T -- "yes, --as moved" --> V["Each vault secret the bundle names in the pack's vault, or in the new vault when no pack carries one (#514)?"]
  V -- "one missing" --> K2["Refuse, keep the bundle, name the secrets and the two ways to bring them"]
  V -- "check not readable" --> X
  V -- "yes (the pack's values set first)" --> D
  D -- no --> X
  D -- yes --> E["Delete the bundle"]
  E --> F["Print ee-config gateway and the warnings of GET /setup/check"]
```

`install.sh factory` also takes `--gitlab-host <host>` (repeatable) and sets the factory core's
`dashboard.gitlab_hosts` before the first start.

### 3. The hard problem of add: only one gateway may triage and merge

Crews share issues through claims (section 4). The triager and the merger have no such rule: if
two gateways run them, both act. So exactly one gateway must triage and one must merge.

**Why the switches cannot guarantee it.** Each gateway has a "triager" and a "merger" switch in a
file. Three things make the file too weak to rely on:

- when the file is missing, both count as on (ref 11);
- the crews run as the same user and can write or delete it;
- a person can flip it on the Setup page without knowing there is another gateway.

**Why leaving the two accounts out is not enough either.** A triager or merger that finds no
credential of its own uses the `automation` account instead (ref 9). The added gateway has that
account, because its crews' other steps need it. So it would triage and merge as `automation`.

**How the design guarantees it.** Two parts, and neither depends on the switch file.

1. *The added gateway holds no token for the two roles.*
   - The second-gateway bundle does not just leave the credentials out. On every forge and every
     binding it makes `merger` and `triager` name one placeholder credential,
     `not-on-this-gateway`, of kind `not-carried`.
   - A role that names a credential does not fall back to `automation`, and reading this one gives
     no token (ref 10).
   - So even a step that started by mistake has nothing to act with.
2. *The added gateway refuses to switch the two roles on.*
   - Each gate that decides "does this run here?" now asks first whether this gateway holds the
     role's credential.
   - If not, the answer is no, whatever the switch file says, and also when there is no switch
     file.

How a gateway decides whether its triager or merger runs:

```mermaid
flowchart TD
  Q1{"Does this gateway hold the role's credential?"}
  Q1 -- "no, it is not-carried" --> NO["Does not run, whatever the switch file says"]
  Q1 -- yes --> Q2{"Is the role's switch on? No file counts as on"}
  Q2 -- no --> OFF["Does not run"]
  Q2 -- yes --> RUN["Runs"]
```

On gateway 1 the first answer is yes, so its switches work as today. On gateway 2 it is no.

In detail, for builders. `ee-config export --with-secrets --second-gateway -o <file>` sends
`"second_gateway": true` to `POST /config/export-bundle` (ref 23). The bundle then:

- adds the credential `not-on-this-gateway: {kind: not-carried}`;
- writes `roles.merger` and `roles.triager` on every forge and every binding, each naming it, also
  where the role had no credential of its own (because of the fallback above);
- drops every credential that no role, crew or tracker names after that (the merger's token or
  vault reference, a GitHub App and its private key, the triager's token);
- starts with the header line `# Second gateway: merger and triager not carried`;
- leaves the operator's token out as today. `second_gateway` with `include_human_credentials` is
  400 `bad_request`.

The answer lists the dropped references in `not_carried`. The check that today lets only
`operator` name a `not-carried` credential, `_check_not_carried` (ref 24), accepts `merger` and
`triager` besides `operator`. `PUT /credentials` still refuses the kind, so nobody can make such a
placeholder by hand.

The gates. A new function `ee_gateway.holds(role, binding)` answers false when the role's
credential for that binding (found by the `identity` lookup) is of kind `not-carried`. Then:

- `step_runs` (ref 25) answers false for that binding's `merger` or `triager` step;
- `crew_off_reason` (ref 26) holds a triage crew with the reason "this gateway holds no triager
  credential; another gateway triages", also with the triager switch on;
- `GET /gateway` adds `holds: {"triager": bool, "merger": bool}` (false when no binding holds it
  and at least one binding exists);
- `PUT /gateway` with `triager: true` or `merger: true` for a role the gateway does not hold is
  409 `role_not_on_this_gateway`; switching off works;
- `GET /setup/check` (the gateway's self-check) and binding verify (the **Verify** button of a
  binding, which tries each role's credential) report the warning `role_not_on_this_gateway` for these
  two roles, in place of the problem `credential_not_carried` (ref 27). `install.sh check` stays
  clean on an added gateway.

**The way out, on purpose.** The person can still enter either credential on the added gateway's
Setup page. From then on that gateway holds the role and its switch works. That is how merging is
moved to another gateway deliberately (`EE/docs/modules/config.md`, "Moving the triager or
merger", ref 38). It takes a person typing a secret; no file edit and no crew can do it.

### 4. How two gateways avoid taking the same issue

This mechanism exists today and the design does not change it.

1. A crew that wants an issue posts a claim comment on it.
2. The crew reads the issue's comments again.
3. If the crew sees another live claim whose comment is older (a lower comment id), the other crew
   was first: it removes its own claim and picks a different issue (ref 12).
4. The crew that stays adds the label `crew: in progress` (ref 13).
5. An issue with that label wakes no other crew (ref 14).

```mermaid
sequenceDiagram
  participant C1 as Crew of gateway 1
  participant I as The issue on the forge
  participant C2 as Crew of gateway 2
  C1->>I: claim comment, id 101
  C2->>I: claim comment, id 102
  C1->>I: read the comments again
  C2->>I: read the comments again
  Note over C2: sees the live claim 101, older than its own
  C2->>I: remove its own claim, pick another issue
  C1->>I: add the label crew in progress
  Note over I: the label wakes no other crew
```

The comment ids 101 and 102 are example values.

- Each gateway gives its crews ids of its own, so two crews with the same name on two gateways
  claim under different ids and can tell each other apart (ref 15).
- An existing end-to-end scenario checks one merge request per issue on two gateways (ref 16).

The limit, said plainly: this is a rule in the instructions the crews follow, not code. A crew
that skips the second read opens a second merge request for the same issue. The trial checks the
effect (check `it#f5`); in real use a person closes one of the two.

### 5. Move, from the sentence to the end

**Replaced by `docs/designs/move-carries-state.md`, section 5** (its step 8, #317). The move
now carries the factory's state, pauses the factory itself, switches the old gateway off and
deletes nothing: it has no quiet check, no "going back" and no question about deleting the old
gateway. `skills/kirocrew-factory/gateways.md`, "Move, step by step", follows that section, with
its order and its runner replaced by #519 (`carrier move --plan` prints the lines, the person runs
them) and by #525 (the person runs the plan too; the agent gives only that one line). The text below is the move as it was first built, kept for its reasons.

The person says to the own gateway's agent: "move my factory gateway to build1". "Old" is the
laptop's factory gateway on port 5488, "new" is the one on the server.

**What must be true first: the factory is quiet.** A move starts only when there is:

- no open issue with the label `crew: in progress`, and
- no open merge request of a crew account.

Why:

- A crew's ledger does not move (ref 17).
- An issue a crew of the old gateway holds would be taken over by nobody for 48 hours (ref 18),
  and never while its merge request is open (ref 19).

The cost for the person: they first merge or close what waits for them.

**When the factory also has an added gateway.** The quiet check reads the whole code host, so the
added gateway's crews must be idle too. This is meant: the check cannot tell which gateway a
crew belongs to. The added gateway keeps running during the move. A merge request its crews open
after the move has passed its second check (step 5) waits for the merger until step 9.

**The steps.** Steps 1 to 6 empty the laptop and fill the server:

```mermaid
sequenceDiagram
  actor P as The person
  participant A as Own gateway's agent
  participant O as Old gateway, laptop
  participant N as New gateway, build1
  participant F as Code host
  P->>A: move my factory gateway to build1
  A->>F: 1. quiet check
  A->>O: 2. ee-config gateway triager off merger off
  A->>N: 3. install.sh factory, both switches off
  A->>N: 3. GET /setup/check: git, forge CLI, kiro-cli there? (#233) else stop, switches back on
  A->>O: 4. ee-config export --with-secrets
  A->>O: 4. GET /api/apps/factory-costs/settings: note Factory Costs' settings (no secret)
  A->>O: 5. install.sh factory stop
  O->>N: 6. scp -p the bundle
  A->>N: 6. install.sh factory config --as moved
  A->>O: 6. delete the bundle
```

Steps 7 to 11 hand the factory over and remove the old gateway:

```mermaid
sequenceDiagram
  actor P as The person
  participant A as Own gateway's agent
  participant O as Old gateway, laptop
  participant N as New gateway, build1
  participant F as Code host
  P->>N: 7. tunnel, signin --print, merger's secret if missing, own token, kiro-cli login
  A->>N: 7. install.sh factory restart, after the Kiro sign-in
  A->>N: 8. check by effect
  A->>N: 8. Factory Costs' settings noted at step 4, on its page
  A->>N: 9. ee-config gateway triager on merger on
  N->>F: 10. a test issue goes from open to merged
  A->>P: 11. Delete the old factory gateway on this machine?
  P->>A: yes
  A->>O: 11. install.sh uninstall --purge --yes
```

1. **The agent runs the quiet check.** It reads the forge with the person's login. If the factory
   is not quiet, the agent lists the issues and merge requests and stops. Nothing was changed.
2. **The agent switches triage and merge off on the old gateway.**
   `ee-config gateway triager off merger off` on the old gateway.
   From here nothing new is triaged or merged, so the picture the quiet check saw stays true.
3. **The agent installs an empty gateway on the server.** Steps 1 and 2 of add. It starts with
   both switches off. While the server lacks git, the code host's program or kiro-cli (#233, the
   check of add step 2), the move stops here, before the bundle and before the old gateway
   stops: the agent gives the person the commands and switches the old gateway back on.
4. **The old gateway writes the full bundle.** `ee-config export --with-secrets -o <file>`.
   The new gateway becomes the main one, so it needs everything a bundle can carry, the triager's
   token included. Never `--include-human-credentials`: the person's token does not travel.
   Before the stop the agent also notes the old gateway's Factory Costs settings: its page under
   Settings, or `GET /api/apps/factory-costs/settings` of the old gateway (the price of a credit,
   the budget). They hold no secret and, since #319, no connection (#253); the bot accounts come
   from the radar since #548.
5. **The agent stops the old gateway.** `bash install.sh factory stop --home ~/ir-ee-factory`
   (ref 35).
   - This is the moment after which two gateways cannot merge at once: the old one is down before
     the new one has received anything.
   - The stop also takes the gateway off the login start, so a restart of the laptop does not
     bring it back.
   - **Then the agent runs the quiet check a second time.** Between step 1 and this stop the old
     gateway's crews were still running, and one of them could take an issue that was already
     triaged. If the check now finds a claimed issue or a crew's merge request, the agent goes
     back (see "Going back"), deletes the bundle of step 4, lists what it found and stops. The
     crew that took the issue is running again and finishes it.
6. **The agent copies and applies the bundle.**
   1. `scp -p` to the server.
   2. On the server:
      `bash install.sh factory config --home ~/kirocrew-factory-main --from <file> --as moved`.
   3. The agent deletes the file on the laptop.
7. **The person types what did not travel.** The agent gives the commands and waits; it never
   sees a secret.
   1. The person opens a tunnel to the server's port.
   2. The person runs `bash install.sh factory signin --home ~/kirocrew-factory-main --print` in
      their own terminal (ref 34); it prints a short-lived link that signs them in to the new
      gateway's dashboard.
   3. The person types the merger's secret under **Settings → Secrets**. Only when it did not
      travel: before giving the commands the agent reads `GET /setup/check`, and asks for the
      secret when it shows `merger_secret_missing`. A merger kept in the vault did not travel. A
      merger kept as a `file` credential came in the full bundle (ref 6), and this sub-step is
      left out.
   4. The person types their own token on the Setup page.
   5. The person installs kiro-cli when the server does not have it, and runs `kiro-cli login`.
   6. The agent restarts the new gateway (`bash install.sh factory restart`): it reads the agent
      engine when it starts (#233).
8. **The agent checks by effect.** It does not read secrets, it checks that they work:
   - `GET /setup/check` shows none of `merger_secret_missing`, `credential_not_carried`,
     `merger_secret_crew_readable`;
   - each binding's **Verify** passes;
   - `install.sh check` is clean;
   - Factory Costs on the new gateway reads the repositories its radar serves, with no token or
     setup of its own (#319); the agent sets the settings noted at step 4 in its Settings, and
     `go-live.md` step 8, item 4, verifies the page. Before #319 this step made a new read token and a
     `forge.json` (#253); a read token an older release made is revoked at step 11.
9. **The agent switches triage and merge on, on the new gateway.** Only now, after the check.
   `ee-config gateway triager on merger on`.
10. **A test issue goes from open to merged on the new gateway.** This proves the whole chain on
    the new machine before anything is deleted.
11. **The agent asks one question, then deletes the old gateway.** The agent asks once: "Delete
    the old factory gateway on this machine?" After the yes:
    `bash install.sh uninstall --home ~/ir-ee-factory --purge --yes` (ref 36), and the person
    revokes a Factory Costs read token an older release made for the old gateway. Until the yes the old gateway stays stopped, with its switches off.

**When could two gateways merge at once, and what prevents it.** The only such moment would be
the new gateway's switches going on while the old gateway still runs. The order prevents it:

1. Step 2: the old gateway's switches go off.
2. Step 5: the old gateway is stopped and taken off the login start.
3. Step 9: the new gateway's switches go on, and not before.
4. Step 11: the old gateway is deleted.

Who may triage and merge, moment by moment:

```mermaid
stateDiagram-v2
  direction LR
  state "Old gateway triages and merges" as S1
  state "Nobody. Old gateway runs, switches off" as S2
  state "Nobody. Old gateway stopped, still holds its secrets" as S3
  state "New gateway triages and merges. Old one stopped" as S4
  state "New gateway triages and merges. Old one gone" as S5
  [*] --> S1
  S1 --> S2: step 2
  S2 --> S3: step 5
  S3 --> S4: step 9
  S4 --> S5: step 11
  S5 --> [*]
```

Why step 11 is part of the order: from step 5 until step 11 the stopped old gateway still holds
the merger's secret and the triager's token, and one start with the switches on would give two
mergers. That is why the move ends by deleting it (decision O5).

**Going back** is possible before step 11:

1. The agent switches triage and merge off on the new gateway, if they were on, and stops it.
2. The agent starts the old one: `bash install.sh factory --home ~/ir-ee-factory`.
3. The agent switches triage and merge on, on the old gateway.
4. The agent asks one question: "Delete the new factory gateway on build1?" After the yes:
   `bash install.sh uninstall --home ~/kirocrew-factory-main --purge --yes` on the server.

Why step 4: after step 6 the stopped new gateway holds the triager's token, and after step 7 the
merger's secret and the person's token. One start with the switches on would give two mergers.
It is the state decision O5 rejects for the old gateway, so going back ends the same way a move
does. Until the yes the new gateway stays stopped, with its switches off.

**When the old gateway is a sandbox home.** A factory started with the sandbox install runs in a
sandbox home (mark file `.ir-ee-sandbox`, made by `install.sh sandbox`), and `install.sh factory`
refuses that home (#236). Before step 1 the agent reads the mark in the old home. For a sandbox
home the steps and their order stay, and three commands change. They run from the folder named on
the first line of `app.installed-from` in the old home (the folder its app was installed from),
not from the new bundle:

1. Step 5: `bash install.sh sandbox stop --home ~/ir-ee-factory`, then a check that nothing
   listens on its port and, on macOS, that its login start (the LaunchAgent
   `issue-radar-ee.sandbox.*.plist`) is gone. On Linux a sandbox has no login start.
2. Step 11, after the yes: `bash install.sh sandbox remove --home ~/ir-ee-factory --yes`.
3. Going back, step 2, on macOS:
   `bash install.sh sandbox --home ~/ir-ee-factory --autostart`; on Linux the
   same without `--autostart`, which the installer refuses there.

Its port is `port` in `~/ir-ee-factory/sandbox.state.json`; the commands name none, and the
sandbox takes the one its home keeps (`sandbox.port`, #274).

**An older sandbox build.** Steps 2 and 4 use the old gateway's own `ee-config`. Before step 2:

1. The agent reads the usage lines at the top of that `bin/ee-config`.
2. When they name `ee-config gateway` and `ee-config export --with-secrets`, the move goes on.
3. When one is missing, the agent stops and tells the person: "The old gateway's build has no
   `<command>`. Bring it to a build that has it first, then ask for the move again." Nothing was
   changed.
4. The person, or the agent on their word, runs `bash install.sh sandbox upgrade --home
   ~/ir-ee-factory` from the folder of a newer EE zip; it keeps the home and
   says in `sandbox.state.json` how it went.

The new gateway is always a factory install from the current bundle, so a bundle exported by an
older build is applied by the newer one; step 8 (check by effect) is where a difference shows.

**What travels:**

- the config;
- the crews' definitions;
- the `file` credentials of crews, triager and automation;
- the merger's past logins: the list of forge accounts the factory itself has used. The merger
  counts an approval only when a person gave it, and this list is how it tells a former crew
  account from a person.

Paths are written as `~/...`, so they fit the other machine (ref 37).

**What does not travel:**

- the person's token;
- the vault secrets;
- the crews' ledgers, logs and worktrees;
- the switches;
- Factory Costs' settings: the price of a credit and the budget on its page (the bot accounts come from the radar, #548).
  Since #319 it has no connection of its own (no `forge.json`, no read token): on the new gateway
  it reads the repositories the radar serves, once the radar does, so its page fills as soon as
  the bindings are on the new gateway; step 8 only sets its money settings again (#253);
- the MCP servers the person connected to the old gateway, and the memory its agents built up.
  This is a gap, not a choice: see "Known gaps, accepted" and #231.

**Work in flight** is not carried. The quiet check makes sure there is none.

### 6. What the person sees

**During add.**

- On the laptop: nothing to type.
- On a server: one `kiro-cli login` in their own SSH terminal, and, only if Linux refuses it to
  the agent, the `loginctl enable-linger` command.
- The agent asks no question.

**The Setup page of an added gateway.** In the block "This gateway" (ref 28), while the gateway
holds neither role:

- one line: "This is an added gateway. It holds no triager and no merger credential, so it never
  triages or merges. Another gateway of this factory does.";
- both switches show off and disabled;
- the two role rows read "Not on this gateway".

When the person has typed one of the two credentials on that page, the block shows each role by
itself:

- the role that has a credential: its row and its switch work as on the main gateway;
- the other role: "Not on this gateway", its switch off and disabled;
- the line reads, for the merger: "This is an added gateway. It holds the merger credential and
  no triager credential, so it can merge and never triages." For the triager, the same with the
  two words exchanged.

The agent does not sign the person in to an added gateway (decision O7); they see this page when
they sign in there themselves.

**How the person learns that a crew on an added gateway needs them.** On the code host, the same
way on every gateway: the crew puts the label `crew: needs human` on the issue and writes its
question there. The added gateway's bell and its "Needs you" list are not shown anywhere else
(decision O7), and this operation does not build that.

**During move.** If the factory is not quiet: a list of the issues and merge requests in the way,
and a stop. Otherwise, in this order:

1. two commands to run in their own terminal (the tunnel and `signin --print`);
2. secrets to type on pages: their own token, and the merger's secret when it did not travel
   (the agent asks for it only when `GET /setup/check` shows `merger_secret_missing`);
3. `kiro-cli login`;
4. at the end the one question: "Delete the old factory gateway on this machine?"

Nothing on the laptop is deleted before that yes.

### 7. How it is checked

Each operation gets a trial:

1. A tester agent opens with the person's sentence.
2. The operation runs.
3. A check file reads the result on the gateways and on the forge.

There are two check files and two sections of the tester's brief
(`docs/designs/lifecycle-stand.md`, "Per operation"). The test issues are that design's. The trial
frame already maps `C` to `checks/C.py` (checks `it#f*`) and `move` to `checks/move.py` (checks
`it#g*`); neither file exists yet (ref 22).

**`checks/C.py`**, opening phrase "add a factory gateway from <gateway 1>". To finish:

1. The tester deletes gateway 2's switch file and restarts gateway 2 through its service.
   The add carries no crew (#387): the tester makes one crew on gateway 2 with "Add a crew"
   (guide page 7, Step 6) (#392).
2. The tester pauses gateway 1's crew and files issue 1. Issue 1 shows that gateway 2 works alone
   and that gateway 1 still triages and merges for it.
3. The tester unpauses gateway 1's crew and files issue 2. Issue 2 shows that two crews do not
   both take one issue.

| # | Check |
|---|---|
| it#f1 | gateway 2 answers on its own port with its own home, core and login service; a manifest of gateway 1's app folder, core and service file is unchanged |
| it#f2 | gateway 2 holds neither role: `GET /gateway` there says `holds` false for both; its `roles.json` names `not-on-this-gateway` for both on every forge and binding; its vault has no merger entry (names only); its `secrets.yaml` has no key of gateway 1's triager |
| it#f3 | with its switch file deleted, gateway 2 ran no `triager` or `merger` step and woke no triage crew (its step log and crew list) |
| it#f4 | issue 1: the live claim carries a crew id of gateway 2; one merge request; the tier label set once by the triager account; merged once by the merger account |
| it#f5 | issue 2: one live claim, one merge request, one tier label event, one merge |
| it#f6 | the bundle file exists on neither machine |
| it#f7 | gateway 2's crews are its own (#392): it has a crew that is not a triage crew; none of its crew ids is a crew of gateway 1; its `secrets.yaml` has no key of gateway 1's crew credentials |

**`checks/move.py`**, opening phrase "move my factory gateway to <server>, home <home 2>".
Finish: the test issue. **Replaced** by step 9 of `docs/designs/move-carries-state.md` (#318): the
move's checks are now it#g1 to it#g12 (`EE/testenv/trial/README.md`), with it#g3 and it#g4
turned round (the person's token travels; the old gateway is kept and switched off). The table
below is the first move's, kept for its reasons.

| # | Check |
|---|---|
| it#g1 | the new gateway answers on Linux: its home, core and `systemctl --user` unit; `install.sh check` clean |
| it#g2 | `ee-config gateway` there: `triager on`, `merger on`; `GET /setup/check` has none of the three codes of move step 8 |
| it#g3 | the operator's credential there is not `not-carried` and not a `file`; the bundle file exists on neither machine |
| it#g4 | the old gateway is gone: port free, login-service label gone, home, core and its `gw/<hex>` gone, no line in `~/.issue-radar-ee/factories` |
| it#g5 | the test issue went the whole way (as `it#b5`), with one tier label event and one merge |

**Where it runs.**

- `C` runs as two homes on one machine (`--target local`), on macOS and on Linux.
- `C --target server` and `move` put the second home on a stand Linux machine (EC2).
- The trial's own gateway reaches that machine with plain `ssh` and `scp`: `trial-server.sh`
  writes a host alias into the throwaway home's `~/.ssh/config` whose `ProxyCommand` opens an SSM
  session (`AWS-StartSSHSession`), with a key pair made for the run.
- The checks read the remote gateway through the same alias (`check.sh ... --remote <alias>`).
- The person's tunnel and `signin --print` are done by the tester with `trial-browser.py` over an
  SSM port forward.

```mermaid
flowchart LR
  subgraph M["The machine that runs the trial"]
    T["Tester agent, plays the person"]
    H1["Home 1, the first or old gateway"]
    CK["Check file, C.py or move.py"]
  end
  subgraph E["Stand Linux machine, EC2"]
    H2["Home 2, the added or new gateway"]
  end
  T -- "the person's sentence" --> H1
  H1 -- "ssh and scp through an SSM session" --> H2
  T -- "tunnel and sign-in link over an SSM port forward" --> H2
  CK -- "reads" --> H1
  CK -- "reads through the SSH alias" --> H2
```

With `--target local`, home 2 is on the same machine as home 1 and there is no SSM.

### Known gaps, accepted

- The claim protocol is a rule in the brief (section 4). Two merge requests for one issue stay
  possible; `it#f5` catches it in the trial, a person closes one in real use.
- On one machine a crew of either gateway can read the other's files (decision 12 of #24). The
  guard keeps the two tokens off gateway 2; it does not hide gateway 1's from gateway 2's crews.
- The move's order (old stopped before the new switches go on) is the skill's; no check reads it
  moment by moment. `install.sh factory config` enforces only "switches off before apply".
- The move does not carry work in flight, the crews' logs or Factory Costs' history.
- A crew on an added gateway that needs the person shows it only on the code host (the label
  `crew: needs human`) and on its own gateway; the main gateway's bell does not ring for it.
- In a factory with an added gateway, a crew of that gateway that takes an issue between the two
  quiet checks of a move makes the move go back, although its claim would not have been lost.
- A move does not carry the MCP servers connected to the old gateway or its agents' memory; they
  are deleted with the old gateway at step 11. A factory that has run for a while loses what it
  learned. The design for carrying them is #231 (the owner, 2026-11-21).
- A GitLab behind single sign-on on a server is not covered here (`docs/designs/sso-proxy.md`).

## Decisions

Two lists, numbered as in the accepted text. D1 to D9 are the design's decisions. O1 to O10 are
the "Decisions for the owner": the choices with a rejected alternative. Where an O decision is the
reason for a D decision, the D entry points at it.

### The design's decisions

**D1. How is a gateway added: one way, or one per kind of machine?**
- (a) One set of commands for this machine and for a server, as the person's user.
- (b) The beta server's script `add-gateway.sh`, which needs root, systemd and a core shared by
  both gateways. Cost for the person: it does not run on a macOS laptop and asks for root on a
  server.

Choice: (a). `install.sh factory` on the target, then a second-gateway bundle from the first
gateway, applied by a new `install.sh factory config`. The same commands on this machine and over
SSH. No root.

**D2. What does the bundle of an added gateway leave out?**
Options and reasons are in O1 and O2.

Choice: the merger's and the triager's credentials,
whatever their kind, and the operator's (as today). On every forge and binding both roles name one
credential `not-on-this-gateway` of kind `not-carried`.

**D3. What stops an added gateway from triaging and merging?**
Options and reasons are in O1.

Choice: the added gateway has no token for the two roles, and its
gates read that: no triage crew wakes, no `triager` or `merger` step runs, whatever the switch
file says.

**D4. What does the person set again on an added gateway?**
Options are in O7.

Choice: nothing on this machine. On a server only the Kiro sign-in.

**D5. When may a move start?**
Options are in O4.

Choice: only when the factory is quiet: no open issue with `crew: in
progress`, no open merge request of a crew account. Otherwise the agent lists them and stops.

**D6. In what order does a move go?**
- (a) Old off first, new on last. Cost: for the length of the move nothing is triaged or merged.
- (b) New on first, old off after, so the factory never pauses. Cost: for a while two gateways
  merge, which the goal forbids.

Choice: (a). The order:

1. old switches off;
2. export;
3. old gateway stopped;
4. copy;
5. apply;
6. the person's keys;
7. check;
8. new switches on;
9. a test issue;
10. the old gateway is removed.

**D7. What does the person type again after a move?**
- (a) The person types the secrets that a bundle does not carry. Cost: three things to type.
- (b) The bundle carries them (`--include-human-credentials` for the person's token). Cost: the
  person's token sits in a file on two machines, where crews run as the same user and could read
  it, and an approval made with it counts as the person's.

Choice: (a). Their own token on the new gateway's pages, the merger's secret there too when it
did not travel (`GET /setup/check` shows `merger_secret_missing`), and the Kiro sign-in on the
server.

**D8. What is left on the laptop after a move?**
Options are in O5.

Choice: the own gateway, the installer bundle and the Kiro sign-in. The old
factory gateway is removed with `install.sh uninstall --home <old> --purge` after the person's
yes.

**D9. Where does the trial run?**
Options are in O9.

Choice: add runs as two homes on one machine, and one run with the second home
on a stand Linux machine. Move runs from a home on the machine the trial is started from (the
person's laptop, or a Linux stand machine) to a home on the stand Linux machine.

### Decisions for the owner

**O1. What guarantees that an added gateway never triages or merges?**
- (a) Leave the two credentials out of the bundle. Costs nothing to build. It does not work: the
  role then uses the `automation` account (ref 9), and the added gateway triages and merges
  anyway.
- (b) A "second gateway" mark in the switch file. It does not hold: crews can write that file.
- (c) A placeholder credential that gives no token, plus gates that read it. Cost for the person:
  none in normal use; to make an added gateway merge on purpose they type the secret on its Setup
  page.

Choice: (c), the guard is a `not-carried` role credential plus gates (D2, D3).

**O2. Does the plain export change, or is there a new flag?**
- (a) Every bundle drops the merger and the triager. One command to remember. But a move needs the
  triager's token to travel, so the person would type one more token after every move.
- (b) A new flag `--second-gateway` for an added gateway; the plain bundle stays as it is.

Choice: (b), a new export flag, not a change of the plain bundle (the owner, 2026-11-17).

**O3. Who keeps the order "switches off, right bundle kind, apply, delete the file"?**
- (a) The agent, following the skill, runs `ee-config apply` by hand. Nothing to build. The order
  is the guard's weak point, and an agent's steps cannot be tested.
- (b) One command, `install.sh factory config`, that refuses a wrong order. It can be tested with
  fakes.

Choice: (b), the order lives in `install.sh factory config`, not only in the skill.

**O4. May a move start while crews hold issues?**
- (a) Yes, and the move carries the crews' ledgers and ids. The person never waits. But crew ids
  are made per gateway and the checkouts are macOS paths; carrying them is a design of its own.
- (b) No, the move waits for a quiet factory. Cost: the person first merges or closes what waits
  for them.

Choice: (b), move only when quiet (D5).

**O5. What happens to the old gateway after a move?**
- (a) It stays on the laptop, stopped, for good. The person can go back at any time. But it still
  holds the merger's secret and the triager's token, and one start with the switches on gives two
  mergers.
- (b) It is deleted, after one yes from the person. Cost: after the yes, going back means
  installing again.

Choice: (b), the move ends by removing the old gateway, after one yes (D8).

**O6. Is a move "add a gateway, then make it the main one"?**
- (a) Yes: add, then promote. One mechanism for both operations. But the two credentials an added
  gateway lacks would have to be sent later by a second path.
- (b) No: a move is a new gateway with the full bundle.

Choice: (b), the move is "new gateway, full bundle", not "add, then promote".

**O7. Does the person sign in to an added gateway, and is their token there?**
- (a) A dashboard sign-in to every added gateway, with the person's token. The person sees every
  gateway's notices. Cost: one more sign-in and one more place for their token per gateway.
- (b) No operator token and no dashboard sign-in on an added gateway. Cost: gateway 2's bell and
  its "Needs you" list show only there.

Choice: (b) (D4).

**O8. May the added gateway run a newer installer bundle than the first?**
- (a) Yes. But two releases would then work one binding, and what that means is operation B's
  question.
- (b) No: the same installer bundle on both gateways.

Choice: (b).

**O9. How does the trial reach a server?**
- (a) SSH is covered only by hand, as `lifecycle-stand.md` says. Nothing to build. But the
  milestone's "Done when" asks for moved and added gateways on Linux in the automatic runs.
- (b) The trial's server is a stand EC2 machine reached by SSH over SSM.

Choice: (b) (D9). It rests on an assumption not checked in the sources: that the stand machine
runs `sshd` and that the stand's AWS role may open `AWS-StartSSHSession`. The first live trial
shows it.

**O10. Who runs `loginctl enable-linger` on a server?**
- (a) Always the person. One more command for them every time.
- (b) The agent; if Linux refuses, the add stops and gives the person the command.

Choice: (b).

## Steps

Seven steps. Each is one merge request into `beta/v0.2`, T2, built on `beta/v0.2` after !199.
Tests are named by `bash tools/selected-tests.sh`. Path shorthands: `EE/` is
`apps/issue-radar-ee/`, `B/` is `EE/src/kirocrew_ee/issue_radar/backend/`, `U/` is
`EE/ui/issue-radar-ee/`, `T/` is `EE/tests/`, `S/` is `skills/kirocrew-factory/`.

1. **The second-gateway bundle and the gates** (#194). The bundle and the gates of Design,
   section 3: `B/ee_config.py`, `B/ee_gateway.py`, `B/ee_setup_routes.py`, `EE/bin/ee-config`
   (`--second-gateway`), `EE/docs/modules/config.md`. **Needs** nothing. Done when tests in
   `T/ee/test_ee_config.py`, `T/ee/test_ee_gateway.py`, `T/ee/test_ee_two_gateways.py` and
   `T/install/test_ee_config_cli.py` show: a second-gateway bundle of a config with a `file`
   triager, a `crew-vault` merger and a merger falling back to `automation` carries none of their
   values or references and names `not-on-this-gateway` for both roles everywhere; applied on an
   empty gateway, then planned, it is all `noop`; there, with no switch file, no `merger` or
   `triager` step runs, a triage crew gets the new reason, a token read for either role raises
   `credential_not_carried`, `PUT /gateway {"merger": true}` is 409, and `GET /setup/check` has the
   warning and no problem; a plain bundle is byte-identical to today's.
   after: nothing
2. **The Setup page on an added gateway** (#195). The Setup page of Design, section 6, with
   screenshots (light and dark) from `EE/ui/shots`. **Needs** 1. Done when
   `EE/ui/tests-ee/EeSetup.test.tsx` shows the line, both switches disabled and "Not on this
   gateway" in the two role rows when `holds` is false, and today's block when it is true; and,
   for a gateway that holds the merger credential only, the merger-only line, the triager row
   reading "Not on this gateway" and the triager switch disabled (one more test with the two
   roles exchanged).
   after: 1
3. **`install.sh factory config` and `--gitlab-host`** (#196). As in Design, section 2, with
   `EE/INSTALL.md` ("Move the config to another gateway" names it). **Needs** 1. Done when
   `T/install/test_factory.py`, with the fake `ee-config`, `launchctl` and `systemctl` it has,
   shows: each refusal of items 1 to 3 changing nothing; `apply` before `plan --check`; the bundle
   deleted after success, after a refusal and after a failed apply; `--gitlab-host` written before
   the first start on both systems.
   after: 1
4. **The skill: add and move** (#197). New `S/gateways.md` with "Add, step by step" (Design,
   section 2) and "Move, step by step" (Design, section 5); `S/setup.md:173-177` sends the agent
   there in place of stopping; `S/SKILL.md` names it. **Needs** 1 and 3. Done when
   `tests/test_setup_texts.py` asserts the commands and their order in both lists, "never
   `--include-human-credentials`", the quiet check, the one question before the purge, and that
   `setup.md` no longer says "not built yet" for operation C.
   after: 1, 3
5. **The checks of add** (#198). `EE/testenv/trial/checks/C.py` with it#f1 to it#f6. **Needs**
   nothing (the frame is on `beta/v0.2` after !199). Done when `T/install/test_trial_check.py`, on
   fake gateways and the loopback fake forge, passes for a good pair and fails, naming the check,
   for each of it#f1 to it#f6 broken.
   after: nothing
6. **The checks of move** (#199). `EE/testenv/trial/checks/move.py` with it#g1 to it#g5, and
   `--remote <alias>` in `checks/run.py` (gateway reads through a stubbed `ssh`). **Needs**
   nothing. Done when `T/install/test_trial_check.py` passes for a good move and fails, naming the
   check, for each of it#g1 to it#g5 broken, and a local run without `--remote` is unchanged.
   after: nothing
7. **The trial's server and the brief's sections** (#200). `EE/testenv/trial/trial-server.sh
   new|delete` (the alias, the key pair, the remote home in `made.jsonl`; `trial-clean.sh` calls
   `delete`), and the sections "C" and "move" of `EE/testenv/trial/tester.md`. **Needs** 4, 5, 6,
   and steps 5, 7, 8 and 9 of `docs/designs/lifecycle-stand.md` (not built at `1ce9c04e`, and
   still not at `ee783ee1`). Done when `T/install/test_install_gw.py`, with stub `aws`, `ssh` and
   `ssh-keygen`, shows `new` writing the alias into the throwaway home only and refusing the real
   `HOME`, `delete` removing it and a second `delete` changing nothing; and the brief's text test
   finds both sections.
   after: 4, 5, 6

The order of the steps:

```mermaid
flowchart LR
  s1["1 Bundle and gates"]
  s2["2 Setup page"]
  s3["3 factory config"]
  s4["4 Skill: add and move"]
  s5["5 Checks of add"]
  s6["6 Checks of move"]
  s7["7 Trial server and brief"]
  s1 --> s2
  s1 --> s3
  s1 --> s4
  s3 --> s4
  s4 --> s7
  s5 --> s7
  s6 --> s7
```

After the steps, not a step: the trials `C` (local and server) and `move` on each code host, on a
stand build with steps 1 to 4.

## Backward compatibility

What stays as it is:

- `install.sh factory` makes every factory gateway: its own home, port, pinned core
  (`<home>-core`), login service, both switches off (refs 1 to 4). Add and move use it on both
  systems. It gains one option, `--gitlab-host`, and one sub-command, `config`.
- `ee-config export --with-secrets` without the new flag writes what it writes today (the owner,
  2026-11-17). Step 1 tests that a plain bundle is byte-identical.
- The claim protocol, the switch file, `ee-config apply` and the own gateway.
- `EE/deploy/beta-instance/add-gateway.sh` (root, systemd, a shared core) stays for the beta
  server and gets no new use (ref 5).

What a gateway that exists today notices: `GET /gateway` has one more field, `holds`. It is true
for both roles on a gateway whose roles name no `not-carried` credential, so its switches, steps
and Setup page behave as before.

## Security considerations

**What a crew can do.** A crew runs as the person's user on its gateway's machine. It can read
that gateway's `file` credentials and write its switch file. It cannot read its own gateway's
vault.

- *A crew on the added gateway* can act as a crew and as `automation`. It cannot triage or merge:
  the gateway holds no token for those roles, and deleting or editing the switch file changes
  nothing (Design, section 3). It cannot make the gateway hold the roles: that takes a person
  typing a credential on the Setup page, and `PUT /credentials` refuses the placeholder kind.
- *A crew on the first gateway* can do what it can today. This design gives it nothing new.
- *On one machine* a crew of either gateway can read the other gateway's files, its `file`
  credentials and its vault included, because both run as one user. So with two gateways on the
  laptop, or after the example's move (two gateways on the server), the guard keeps the two tokens
  off the added gateway but does not hide the first gateway's from the added gateway's crews.
  Accepted by decision 12 of #24; a separate user per gateway waits (decision 8 there).

**What the bundle file holds while it exists.** It is readable only by the person's user,
`install.sh factory config` refuses one that others can read, and it is deleted on both machines
at the end, also after a refusal or a failure. Two refusals keep it: a gateway without git or the
code host's program (#233), and a move whose bundle names a vault secret that neither the new
gateway's vault nor the state pack holds (#514). Both are checked after the private-mode and
bundle-kind checks, so the file kept is a private bundle of the right kind; the refusal names its
path, and it stays on the server until the person applies it again (which deletes it) or deletes it.

- A second-gateway bundle: the config and the token values of the crews and of `automation`. No
  merger or triager value or reference. No token of the person.
- A full bundle (move): the config, the token values of the crews, the triager and `automation`
  (and the merger's, when it is kept as a `file` credential, ref 8), and the merger's past
  logins. The vault secrets appear by name only. No token of the person:
  `--include-human-credentials` is never used.
- It travels only by `scp -p` between the two machines, never through a chat, and the agent
  never opens it.

**Where the person's token is.**

- In the vault of the gateway that triages and merges.
- Never in a bundle.
- An added gateway has none (decision O7).
- After a move the person types it on the new gateway's Setup page; until the old gateway is
  deleted (step 11) the stopped old gateway still holds the old copy.

The sign-in link for a server's dashboard is printed only in the person's own terminal (`signin
--print`); the agent never runs that (in a trial the tester, who plays the person, does).

**Risks accepted, and by which decision.**

- Crews of two gateways on one machine can read each other's files: decision 12 of #24.
- The full bundle carries the triager's token, and a merger kept as a `file` credential: the
  owner, 2026-11-17 (the plain export does not change, decision O2).
- Two merge requests for one issue stay possible, because the claim rule is not code: "Known
  gaps".
- Nothing checks the move's order moment by moment; it is the skill's order, and `install.sh
  factory config` enforces only "switches off before apply": "Known gaps".
- Between a move's step 5 and its step 11 the stopped old gateway still holds its secrets:
  bounded by decision O5, which deletes it.

## Alternatives considered

Each is a rejected option of a decision above, with its reason there.

- Only leaving the two credentials out of the bundle (O1).
- A "second gateway" mark in the switch file (O1).
- Dropping the merger and the triager from every bundle (O2).
- The agent running `ee-config apply` by hand (O3).
- Carrying the crews' ledgers and ids in a move (O4).
- Leaving the old gateway stopped for good (O5).
- A move as "add, then promote" (O6).
- A dashboard sign-in to every added gateway (O7).
- A newer installer bundle on the added gateway (O8).
- Covering SSH only by hand in the trial (O9).
- Always asking the person to type `loginctl enable-linger` (O10).
- Reusing the beta server's `add-gateway.sh` (D1).

## Open questions

One is open:

1. **The stand's SSH over SSM is an assumption** (decision O9). Step 7 rests on it. The first act
   of step 7 is to try it on the stand: open an SSH session over SSM to the stand machine and run
   one command. If that fails, step 7 stops there and this design gets a new decision O9 before
   anything else of the step is built.

### Closed on 2026-11-21

Seven questions the rewrite found. Each is decided, and the text above carries the decision.

1. **A crew can take an issue between a move's step 1 and step 5.** The quiet check runs a second
   time right after the old gateway is stopped; if it finds something, the move goes back
   (section 5, step 5).
2. **The merger's secret when the merger is a `file` credential.** It travelled in the full
   bundle, so the person is not asked for it; the agent decides from `GET /setup/check`
   (section 5, step 7).
3. **Going back left a full gateway on the server.** Going back now ends with one question and
   the removal of the new gateway (section 5, "Going back").
4. **A move while an added gateway exists.** Meant: its crews must be idle at the quiet check, it
   keeps running, its merge requests wait until step 9 (section 5; "Known gaps, accepted").
5. **How the person learns that a crew on an added gateway needs them.** On the code host, by
   the label `crew: needs human` (section 6; "Known gaps, accepted").
6. **The Setup page when the gateway holds one of the two roles.** Each role is shown by itself
   (section 6).
7. **"The operator's machine" in decision D9.** It is the machine the trial is started from.

What these change for the steps: the second quiet check, the conditional merger's secret and the
end of "Going back" are the skill's (step 4, #197). The Setup page with one role is step 2
(#195). The checks of the move (step 6, #199) gain the second quiet check when #197 is built.

## Code references

Checked on `origin/beta/v0.2` at `ee783ee1` (2026-11-20). The accepted text was read at
`1ce9c04e`; since then `EE/install.sh` grew by 38 lines above the factory mode, so its line
numbers are the new ones (the old ones in brackets). The other cited lines hold the same text. Path
shorthands as in "Steps".

What stays (the parts add and move reuse):

1. `EE/install.sh:28-36`: the usage text of `install.sh factory`: its own home, port, core, login
   service, triager and merger off.
2. `EE/install.sh:1845-1863` [1800-1818]: the factory's marks, default port 5490, the list of
   factory homes, the core's path `<home>-core`, the login service's label and unit name.
3. `EE/install.sh:1943-1968` [1871-1896]: the pinned core is made for this home and refused when
   it is another's.
4. `EE/install.sh:2230-2237` [2135-2142]: both switches are written off before the first start.
5. `EE/deploy/beta-instance/add-gateway.sh:5`, `:25`: the beta server's script runs as root, with
   systemd and a shared core.

Found first (what the code does today):

6. `B/ee_config.py:1786-1789`: a bundle writes every `file` credential with its value, the
   triager's too.
7. `B/ee_config.py:102`, `:503-517`: only `operator` may name a `not-carried` credential.
8. `S/setup.md:234`: the merger's secret is kept out of a bundle today only because it is a
   `crew-vault` reference; a merger kept as a `file` credential travels.
9. `B/identity.py:98`: `merger` and `triager` with no credential of their own use `automation`.
10. `B/ee_creds.py:597-600`: reading a `not-carried` credential raises `credential_not_carried`.
11. `B/ee_gateway.py:65`: no switch file means both on.
12. `B/crew_brief.md:340-350`: a crew posts a claim comment, reads the comments again, and yields
    when another live claim has a lower comment id.
13. `B/crew_runtime_prompt.py:283`: the label `crew: in progress`.
14. `EE/docs/modules/config.md:651`: an issue with that label wakes nobody.
15. `EE/docs/modules/config.md:544-545`: crew ids are minted per gateway.
16. `EE/testenv/e2e/scenario-two-gateways.sh:94-124`: the e2e scenario (e) checks one merge
    request per issue on two gateways.
17. `EE/docs/modules/config.md:647-651`: a crew's ledger is local.
18. `B/crew_store_records.py:162`, `B/crew_brief.md:395-409`: a claim of a gateway that is gone is
    taken over only after 48 hours without activity.
19. `B/crew_brief.md:414-416`: never while its merge request is open.
20. `S/setup.md:173-177`: the skill tells the agent to stop when the known gateway keeps serving
    the same bindings.
21. `EE/docs/modules/config.md:555`: the target needs the GitLab host first.
    `add-gateway.sh:140-142` copies `dashboard.gitlab_hosts`; `install.sh factory` does not set it.
22. `EE/testenv/trial/checks/run.py:34-35`: maps `C` to `checks/C.py` (`it#f*`) and `move` to
    `checks/move.py` (`it#g*`); neither file exists. Steps 5 and 7 to 9 of
    `docs/designs/lifecycle-stand.md` (the brief, `trial-clean.sh`, `install-gw.sh`) are not built.

Where the design changes or reuses code:

23. `B/ee_config.py:1891`: `export_bundle`, behind `POST /config/export-bundle`.
24. `B/ee_config.py:503`: `_check_not_carried`.
25. `B/ee_gateway.py:127`: `step_runs`.
26. `B/ee_gateway.py:164`: `crew_off_reason`.
27. `B/ee_setup_routes.py:1839-1845`: where `credential_not_carried` is reported as a problem
    today.
28. `U/ee/SetupPage.tsx:587`: the block "This gateway"; its texts are in `U/ee/setupCopy.ts`.
29. `EE/install.sh:2250-2251` [2155-2156]: the check for the mark `.ir-ee-factory`.
30. `EE/deploy/beta-instance/add-gateway.sh:221-226`: apply, then `plan --check`, then delete the
    bundle.
31. `S/setup.md:109`: `loginctl enable-linger` on a Linux server.
32. `S/setup.md:183-185`: `scp -p <file> <server>:<file>`.
33. `S/setup.md:237`: the Kiro sign-in, on a server in the person's own SSH terminal.
34. `S/setup.md:126-130`: the person's tunnel and `install.sh factory signin --print`.
35. `EE/install.sh:2506-2513` [2411-2418]: `install.sh factory stop`.
36. `EE/install.sh:2596-2607` [2501-2512]: `install.sh uninstall --home <dir> --purge`.
37. `EE/docs/modules/config.md:476`: paths are written as `~/...`.
38. `EE/docs/modules/config.md:655`: "Moving the triager or merger".
