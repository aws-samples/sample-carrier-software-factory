# A move of the factory gateway carries its state

- Status: proposed on 2026-11-22 and decided by the owner the same day (O3 changed to (d) on
  2026-11-23). Its steps were filed as #310 to #318. Step 3 (#312) is not built; the other eight
  are merged into `beta/v0.2`.
- Sandbox kind removed by #382 (2026-11-24): `install.sh sandbox` is gone. A sandbox home (the
  folder `install.sh sandbox` made, marked `.ir-ee-sandbox`) is converted once into a factory home
  (the folder `install.sh factory` makes, marked `.ir-ee-factory`) with
  `install.sh factory convert --home <home>`. What this text says about the sandbox kind of install
  no longer holds.
- Short design (T3: the tier of a change in behaviour, which starts from a design). For #231.
- What it is about. A *factory* is what this project ships: crews of agents that take the issues of a repository and
  open merge requests for them. A *gateway* is one running copy of the Kiro Crew product on a machine; its *home* is the
  folder that holds everything it knows. The *factory gateway* is the gateway that runs the factory. A *move* takes the
  factory gateway from one machine to another (operation C, `docs/designs/operation-c-add-and-move.md`). The *state* is
  what the factory built up while it ran: which issue each crew holds, what the agents learned, which tools the person
  connected.
- Words the first sections need. The *code host* is GitLab or GitHub, where the repository lives. A *turn* is one run of
  a crew's agent. A crew's *ledger* is its record of the issues it holds. A *crew id* is the random name the factory
  files one crew's records under. The *vault* is a gateway's encrypted store of secrets. A *snapshot* is one file of a
  home's state, made by Kiro Crew's own command `kirocrew snapshot` and unpacked by `kirocrew restore`. The *triager*
  is the factory's part that reads a new issue and sets its tier label; the *merger* is the part that merges a merge
  request once its checks and approvals are there. Each has a switch on the gateway that turns it on or off.
  `carrier` is the person's command for the factory gateways of a machine; since #519
  `carrier move --plan` prints a move's commands, filled in for the factory, and changes nothing.
  Since #525 the person runs it too, and its output says what the agent's plan said before.
- The product owner is the person who decides about this project. Their rules are fixed here and are not reopened: a
  move must carry the state, at least the ledgers and the agents' memory (2026-11-22, on #231); the agent does a whole
  operation after the person's yes in the chat, a deletion takes a yes of its own, and no secret passes through a chat
  (`docs/designs/agent-operates-gateway.md`). A move is the one exception since #519 (the owner, 2026-11-29: the
  program prints the list): since #525 the agent runs only `carrier`, the list of the machine's homes, and the
  person runs `carrier move --plan` and its lines, because the agent's shell has neither the person's ssh keys nor the gateways' dashboard tokens (the signed value that makes a
  caller count as a gateway's owner, which Kiro Crew refuses to an agent's shell). The owner took every decision "for the owner" of this design on 2026-11-22
  ("Decisions").
- It changes section 5 of `docs/designs/operation-c-add-and-move.md` ("Move"): the quiet check (today's move starts only
  when no crew is working an issue and no crew's merge request is open) goes, and the lists "What travels" and "What
  does not travel" become the table in section 1 here. The other half of operation C, adding a second factory gateway,
  is not changed.
- Code read on `origin/beta/v0.2` at `45c9fd5c`; Kiro Crew's core, the program a gateway is made of, at its tag
  `v0.12.1`, the one version this installer installs. Nothing here was run. The facts are in "Code references", cited as
  (ref 3). What reading could not answer is marked "not known" and is a question of step 1.

## Summary

The person says to the agent of their everyday gateway: "move my factory gateway to build1".

What happens (since #519 the person runs every step in their own terminal, from the commands the
plan prints, and since #525 the plan too; section 5):

1. The agent reads the machine's homes with `carrier`, asks how the move starts when the sentence does not say (when
   it suits, or right now), and gives the person one command, `carrier move --plan`. The person runs it: it prints
   what moves, what stays, which sign-ins the person will do, how the move starts, and the commands. Running the first
   command is the person's yes.
2. The person pauses the factory on the old gateway. Nothing new starts. "Move when it suits": the turns that run go on
   to their own end, and the move starts when the last one has ended. "Move right now": the turns that run are ended at
   once, and what they had not written is lost. The pause says how many turns ran. The person did not have to merge or
   close anything first.
3. The person writes the settings and packs the state and the gateway's secrets on the old gateway, each into one file.
4. The person installs an empty factory gateway on the other machine, stopped, with the old gateway's release. A
   machine that lacks what a gateway needs ends the move here, and the old gateway is resumed as it was.
5. The person copies both files to the new machine and unpacks them there.
6. The person does the sign-ins that cannot travel: Kiro's own, and the code host's company sign-in where there is one.
   They type no secret.
7. The person checks the new gateway and reads the report: each part of the state, whether it arrived, and what to do
   about one that did not.
8. Only then the person switches the old gateway off for good: stopped, its triager and merger off, every crew paused,
   and none of it undone by a restart. The settings were written before, so the moved crews are not paused.
9. The person resumes the factory on the new gateway. Each crew reads its own record there and goes on with its open
   merge requests.
10. The agent names what exists only on the old gateway and gives the one command that deletes it. The move deletes
    nothing, and nothing in the product switches the old gateway on again.

What the person ends up with:

- The factory runs on the new machine with the same crews, the same open work, the memory it had, the tools the person
  connected and the secrets it had.
- A list of what did not travel, each line with what to do. Nothing is lost without a line.
- The old gateway, switched off and whole, until they delete it themselves. There is no "going back" in the product: a
  person who wants the old gateway back switches it on by hand.

## Motivation

**What is there today.** The move of `v0.2.0` carries the settings, the crews' definitions, the tokens kept in files and
the list of accounts the factory has used (ref 22). It leaves on the old machine the crews' ledgers (which issue a crew
holds, what it tried, where its merge request stands), the agents' memory, the tools the person connected to the
gateway, and the chats.

**What goes wrong for the person.**

1. Because the ledgers stay behind, the move demands a factory with no work in it: no issue a crew is working, no open
   merge request of a crew. The person must first merge or close everything that waits for them. On 2026-11-21 the
   owner's factory had 7 such issues and 6 such merge requests (ref 26). A factory that works is never empty.
2. The factory on the new machine has forgotten what it learned. The owner's factory had 42 MB of memory after eight
   days (ref 26). Nothing tells the person that it is gone.
3. The old gateway is deleted at the end of the move, and the memory with it. The owner, an hour before moving their own
   gateway: "what is a move, if neither the ledger nor the memory moves". They stopped the move and wait for this
   design.

**Why it is so.** Two facts in the code, both found by reading:

- A ledger is filed under its crew id, and the move makes the crews again with new ids (refs 15, 16, 17). A ledger
  carried as it is would belong to no crew.
- Kiro Crew's snapshot is made for carrying state between machines (ref 2), and the move does not use it. It carries the
  memory, and not the ledgers, the connected tools or the chats (ref 1).

## Goals

1. A move carries the crews' records, the agents' memory and the connected tools.
2. A move pauses the factory itself and resumes it on the new machine. It demands nothing of the person beforehand, and
   it warns a crew before it ends that crew's turn.
3. The gateway's secrets travel, so the person types none again.
4. A crew goes on with its open merge request on the new machine, work it had not pushed included.
5. Every part of the home has one stated fate: it travels, it is made again, or it stays, with the reason.
6. The person sees what was not carried, by name, with what to do, and the move deletes nothing: the old gateway stays,
   stopped, until the person removes it.
7. What happens when a move fails is stated for every point before the new gateway is resumed, and no secret passes
   through a chat.

## Non-goals

- Changing Kiro Crew's core. The design uses the core's tools as they are at `v0.12.1`.
- Giving an added gateway (a second factory gateway on the same repository) a copy of the memory (decision O8).
- Deleting the old gateway (decision O6).
- Carrying the chats (decision O5), the logs, the crews' checkouts as folders, or caches.
- Carrying a sign-in. Kiro's own sign-in and the code host's company sign-in stay the person's.
- Moving between two versions of the core (both sides run the one version this installer installs), or a move that never
  pauses the factory.

## Terms

| Word | What it is |
|---|---|
| **Gateway** | One running copy of Kiro Crew on a machine, with a home, a port and a dashboard (its web pages) |
| **Home** | The folder a gateway keeps everything in. Example: `~/ir-ee-factory` |
| **Own gateway** | The person's everyday gateway. The person talks to its agent. It does not run the factory |
| **Factory gateway** | A gateway only for the factory. It runs the radar and every crew |
| **Old, new** | The factory gateway before the move, and the one on the other machine |
| **Core** | The Kiro Crew program a gateway is made of. A factory gateway has its own copy in `<home>-core`, kept at one version |
| **Radar** | Issue Radar EE, the app inside the factory gateway that runs the crews. "EE" in file names is this app |
| **Factory Costs** | The factory gateway's second app: a page of what each task cost. Since #319 it reads the repositories the radar serves and keeps only the price of a credit and the budget; since #548 the radar names the bot accounts too |
| **Bot accounts** | The code host accounts that are not people (the crews', the merger's, the triager's); Factory Costs does not count their comments as a person's. Since #548 the radar names them for each repository; nothing is typed |
| **App data** | The radar's own folder in the home: `<home>/apps/issue-radar-ee/data` |
| **Binding** | One repository connected to a factory gateway: where its code and issues live, which crews work it, and which account each role uses there |
| **Role** | Who an action on the code host is done as: a crew, the triager, the merger, or the person |
| **Code host** | GitLab or GitHub, where the repository, its issues and merge requests live |
| **Crew** | An agent of the factory that takes an issue, writes the change and opens a merge request, under its own account on the code host |
| **Crew id** | The radar's name for one crew, such as `c_1a2b3c4d`: random, made when the crew is made (ref 15) |
| **Slot** | The core's place for one chat. A crew runs in the slot `crew-<crew id>` |
| **Crew turn** | One run of a crew's agent |
| **Claim** | A crew's mark on an issue that says "I am working this": a comment that holds the crew id, and the label `crew: in progress` (ref 19) |
| **Crew log** | The core's record of what happened in a slot, one folder (a *unit*) per session the slot ran, under `<home>/crew-log/` (ref 11) |
| **Ledger** | A crew's record of the issues it holds: the phase of each, its branch, its merge request, what was tried. It is not a file: it is read out of the crew log of the crew's slot (ref 16) |
| **Work item** | One issue in a ledger. *Open* while the crew still works it or waits on it |
| **Worktree** | The checkout a crew works one issue in, a folder under the crew's workspace |
| **Memory** | What the agents learned and recall, their *learned rules* (corrections kept for later turns) included: the database `memory.db` with its index, notes under `workspace/memory`, knowledge files, and named stores under `memory_stores/` (ref 1) |
| **MCP server** | A tool the person connected to a gateway. Its definition (a command or an address, and settings) is in `<home>/mcp.json` (ref 13) |
| **Vault** | The core's encrypted store of secrets in a home, with its key in a file beside it (ref 8) |
| **Snapshot, restore** | The core's own commands `kirocrew snapshot` and `kirocrew restore`: one `.tar.gz` of chosen *components* (named parts, such as `memory` or `config`) of a home, and its unpacking into another home (ref 2) |
| **Dashboard token** | The signed value that makes a caller count as a gateway's owner; the gateway's setup routes and `ee-config` need it. Kiro Crew refuses it to an agent's shell (the token rule of `agent-operates-gateway.md`) |
| **`carrier`** | The person's command for the factory gateways of a machine, installed by uv from this repository (`docs/designs/carrier-by-uv.md`). `carrier move <old> <user@host> --plan` prints a move's lines with the factory's own values and reads files only (#519) |
| **Bundle** | The exported settings of a factory gateway, one file with the values of the tokens kept in files. Today's move carries it (ref 18) |
| **State pack** | New in this design: one file that holds a gateway's state for a move. The pack, for short |
| **State report** | New: the list of every part of the state with what happened to it on the new gateway |
| **Stop, Resume** | Stop: no new crew turn or step starts on this gateway; a running turn finishes. Resume starts them again and wakes every crew (ref 21) |
| **Hard stop** | Stop, and every running crew turn is ended at once. What the crew wrote in its folders stays |
| **`finishing`** | How many crew turns and steps still run while the gateway is stopped |
| **Steer** | The core's way to put a message into a turn that is running, between two of the agent's actions (ref 27) |
| **Move when it suits** | New: the mode of a move that waits. Stop, then the move starts when the last running turn has ended. Nothing is cut |
| **Move right now** | New: the mode of a move that does not wait. Stop and Hard stop at once, then the move starts. The turns that run are cut |
| **Pause** | New: the move's own Stop, then, by the mode, the wait until `finishing` is 0 or a Hard stop at once |
| **Triager, merger** | The parts of the factory that sort new issues and merge what passed. A *step* is such a job the gateway runs on a schedule |
| **Switches** | Two settings of one gateway: whether it runs the triager, and whether it runs the merger |
| **Tier** | The size class the triager gives a new issue, as a label. An issue without one is not taken by a crew |
| **Quiet check** | The step of today's move that refuses to start while an issue has the label `crew: in progress` or a merge request of a crew is open (ref 22). This design removes it |
| **Setup check, Verify** | The gateway's own checks: the setup check lists what is wrong or missing on a gateway, by codes; Verify tries one binding's accounts against the code host |
| **Mark** | An empty file in a home that says how it was made: `.ir-ee-factory` by `install.sh factory` (a *factory mark*), `.ir-ee-sandbox` by `install.sh sandbox` (a *sandbox mark*) |
| **Sandbox home** | The home of a gateway made by the trial install, `install.sh sandbox`. A factory may still run in one |
| **`install.sh`, `ee-config`** | The installer's script that makes, stops, upgrades and removes a gateway, and the radar's command for its settings |
| **Outside agent** | The agent of the own gateway, when it operates a factory gateway from outside |
| **The yes** | The person's own message in the chat, right after the plan, that plainly agrees |
| **Skill** | The instruction text an agent follows for an operation, in `skills/kirocrew-factory/` |
| **Brief** | The instruction text every crew follows (`crew_brief.md`) |
| **Stand** | The test machines and the test code host where operations are run live |

## Design

One example runs through this section.

- The person has a macOS laptop. On it run the own gateway and the factory gateway: home `~/ir-ee-factory`, serving one
  repository.
- The person has a Linux server, reached as `ssh build1`. The new home there is `~/kirocrew-factory-main`.
- The factory has two crews. **Bode**, crew id `c_1a2b3c4d`, holds issue #12: its merge request !40 is open and waits
  for a review. **Jrr**, crew id `c_5e6f7a8b`, is in the middle of a turn on issue #15 and has two commits it has not
  pushed.
- The factory has eight days of memory, and the person connected one MCP server, `docs-search`, whose key is in the
  vault.

### 1. What a factory gateway's home holds

Every kind of state, where it lives, who owns its format, what today's move and the core's snapshot do with it, and its
fate in this design. "Travels" means it is on the new gateway after the move. "Made again" means the new gateway builds
it itself. "Stays" means it is on the old machine only, and the state report says so.

| # | What | Where in the home | Format owner | Today's move | The core's snapshot | Fate here |
|---|---|---|---|---|---|---|
| 1 | Settings of the factory: bindings, crews' definitions, roles | app data: `roles.json`, crew records | radar | carried, in the bundle (ref 18) | not in any component (ref 1) | travels, in the bundle, as today |
| 2 | Tokens kept in files | outside the home, `~/.issue-radar-ee/.../secrets.yaml` (ref 23) | radar | carried, in the bundle | no | travels, in the bundle, as today |
| 3 | Accounts the factory has used | app data: `own-logins.json` | radar | carried | no | travels, as today |
| 4 | Crew ids | app data: `config-state.json`, `crews/<id>.json` (ref 17) | radar | new ids are made (ref 17) | no | **travels**, in the pack |
| 5 | Ledgers | `crew-log/sessions/<unit>/log*.jsonl`, the units of the slots `crew-<id>` (refs 11, 16) | core (the log), radar (the entries) | left behind | not in any component (ref 1) | **travels**, in the pack |
| 6 | Order of a crew's units, issues closed on the code host | app data: `crews/<id>.unit-order`, `crew-forge-closed.json` | radar | left behind | no | **travels**, in the pack |
| 7 | Work a crew has not pushed | the crew's worktrees | git | left behind | no | **travels** as a git bundle and a patch per open work item (section 4) |
| 8 | Worktrees as folders | under the crews' workspace; 19 GB in the owner's factory (ref 26) | git | left behind | no | made again by the crew, from its branch |
| 9 | Memory: `memory.db`, its index, notes, knowledge, named stores | `memory.db`, `memory_index.db`, `workspace/memory`, `workspace/knowledge`, `memory_stores/` | core | left behind | the component `memory` (ref 1) | **travels**, by snapshot and restore |
| 10 | Learned rules kept outside the database | `lessons.jsonl`, when the home has one (ref 14) | core | left behind | not in the component's file list; the probe found none in the database (P5) | **travels**, as a file in the pack |
| 11 | MCP servers the person connected | `mcp.json` (ref 13) | core | left behind | not in any component | **travels**, in the pack, with the secrets (its settings can hold a key typed in plain; #314); each one is checked on the new machine (section 6) |
| 12 | Approved extras of MCP servers (their env values and headers) | `template-mcp-additions/` (ref 13) | core | left behind | no | **travels** with the secrets, in the pack (decision O4) |
| 13 | The person's own MCP servers | outside the home, `~/.kiro/settings/mcp.json` (ref 13) | Kiro | not carried | no | stays: it is the person's, not the factory's; the report names it |
| 14 | Vault secrets: the merger's secret, the person's token, keys of MCP servers | `.vault/` (ref 8) | core | not carried: the person types them | not in any component | **travels**, in the pack, when the person's plan said so (decision O4, section 3) |
| 15 | Keys the gateway makes for itself: sign-in keys, callback secret, audit key | `token_signing.key`, `.local_secret`, `trust/` | core | made again | left out on purpose (ref 4) | made again |
| 16 | Chats | `sessions/*.jsonl`, and the agent sessions in `kiro/` | core | left behind | "No component carries chat history" (ref 2) | stays (decision O5) |
| 17 | The switches, and whether the factory is stopped | app data: `gateway-switches.json` | radar | not carried | no | not carried: the move sets them on each side |
| 18 | Factory Costs' settings (the price of a credit and the budget; since #319 no read token or connection, since #548 no bot accounts) | `apps/factory-costs/data/` | radar | set up again by hand | no | as today (#253) |
| 19 | Caches of issues, merge requests, labels; wake checks | app data, per repository | radar | left behind | no | made again from the code host |
| 20 | Logs, scratch files, core caches | `gateway.log`, `logs/`, `scratch/`, `cache/` | core | left behind | no | stays; not needed |
| 21 | Scheduled jobs, skills, records of members | `crons.json`, `skills/`, `member-records/` | core | left behind | `crons` and `skills` are components; member records are not | stays, and the report names each one that is not empty. **Not known** whether a factory home has any of its own (P10) |
| 22 | Core settings | `config.json`, `config.local.json` | core | made again by the install | the component `config`; a restore would bring the old machine's paths (ref 6) | made again |
| 23 | Names tied to the home's path: the login service, the line in `~/.issue-radar-ee/factories`, the core's folder | outside the home | radar | made again by the install | no | made again |

Two things the table shows:

- The ledgers and the crew ids are one thing. A ledger is the crew log of the slot `crew-<id>`, and the claim on the
  code host holds the same id (refs 16, 19). Carry both and the crew finds its ledger where it always looks. The core
  finds a copied unit by the unit's first line, which names the slot, and keeps no other list of units (ref 11); P3
  checks it live.
- A ledger holds the worktree's path as the old machine spells it (ref 12). Section 4 says what the crew does about it.

### 2. Where the core's snapshot fits, and where it does not

The core says what its snapshot is for: "to move your setup to a new laptop" (ref 2). This design uses it for what it
holds, and says plainly what it cannot do.

**It fits the memory.** `kirocrew snapshot <folder> --components memory --purpose backup` writes one owner-only
`.tar.gz` with the database, its index, the notes, the knowledge files and the named stores (refs 1, 3, 4), and a
running gateway still gives a whole copy (ref 7). `kirocrew restore <file> --mode replace --components memory` puts it
into another home and keeps what was there in `<home>/pre-restore-<time>/`. The move uses `replace` only (ref 6).

**It does not fit the rest.**

1. **The ledgers and the MCP servers.** `crew-log/` and `mcp.json` are in no component (ref 1). The pack carries them as
   files.
2. **The settings.** The component `config` holds the core's `config.json` with the old machine's paths, and a `replace`
   would install them (ref 6). The radar's settings are not in it. The bundle stays the way the settings travel.
3. **Secrets.** The vault is in no component, so the pack carries its two files itself (section 3). The snapshot is not
   encrypted either: it holds the memory in clear text (refs 2, 8). "Security considerations" says how a pack with
   secrets is handled.
4. **A different member id.** A named store's folder is called `member-<id>-<random>`, and a store is used only through
   its entry in `config.json` (refs 9, 10). A member made again on the new gateway gets another folder name, so a named
   store arrives as a folder that nothing points at. This design leaves it so: named stores travel in the snapshot and
   are **not bound** on the new gateway, and the unpack writes nothing into the core's `config.json`. The report names
   each one as `not carried`. The reason: in the owner's factory the main database holds 42 MB and all named stores
   together 260 KB (ref 26), so the factory's memory is in the main database, which travels whole. P2 checks that on the
   stand; if crews do write to named stores, step 1 adds the binding to step 6 as an action of its own.
5. **Another operating system.** Nothing in the restore refuses a snapshot from macOS on Linux: its record of the source
   holds no system and no version, and the restore reads the host's name only to print it (refs 4, 5). The databases are
   SQLite files. **Not known** whether recall works after it (P1).
6. **A sandbox home.** The snapshot reads whatever home `KIROCREW_HOME` names (ref 3). **Not known** whether a sandbox
   home has a core of its own to run it with (P6).
7. **A running gateway.** A restore refuses while the gateway listens on its port (ref 5), so the move stops the new
   gateway's process around it and never passes `--force`.

### 3. The state pack

One file carries the state: the *state pack*. Two new commands of `install.sh` make and unpack it. They are files-only:
they need no running gateway and no dashboard token, so they also work on an old home that is stopped, and on a sandbox
home.

`install.sh factory state pack --home <old> -o <file>` does, in order:

1. It checks the home: a factory mark or a sandbox mark, and a core of the pinned version. Else it refuses, and nothing
   is written.
2. It refuses a home whose factory is not stopped and quiet: a crew that still writes would make the pack stale. It
   reads two files and asks no gateway. The radar's switch file must say stopped. `<home>/move.state.json` must hold
   `quiet_at` (section 5, step 3) for that same Stop. A home whose gateway process is down passes without `quiet_at`:
   nothing runs there.
3. It writes the crew ids: for each binding, each crew's name and id (table row 4).
4. It copies the crew log units of the slots `crew-<id>` of those ids, the two small files of row 6, and a ledger's
   files of the older format when the home still has them.
5. It reads each crew's open work items with the radar's own code, and for each one it looks at the worktree the item
   names (section 4): commits that are not on the code host go into a git bundle, changes that are not committed go into
   a patch.
6. It runs the core's snapshot for the memory: `KIROCREW_HOME=<old> <old>-core/bin/kirocrew snapshot <work folder>
   --components memory --purpose backup`.
7. It copies `lessons.jsonl` when it exists. `mcp.json` goes in with `--with-secrets` (item 8): a server's settings
   can hold a key typed in plain (#314).
8. With `--with-secrets`, and only then, it copies the vault: the two files `<home>/.vault/secrets.enc` (the secrets,
   each one encrypted) and `<home>/.vault/.vault_key` (the key that opens them), and the folder
   `template-mcp-additions/`. The key is random bytes in that file and is bound to nothing of the old machine: no
   keychain, no machine name, no path (ref 8). So the two files are all that the new gateway needs to open the vault.
   The manifest gets the names of the secrets, read with the core's own list call, never a value. Without the flag the
   pack holds none of this, and the manifest says `secrets: not included`.
9. It writes a list of contents (`MANIFEST.json`): the pack's format version, the time, the parts with their sizes and a
   sha256 of each, the crew ids, the open work items by issue number, and what it found and did not pack (rows 12, 13,
   21 when not empty).
10. It makes one `.tar` of all this in `<home>/tmp/`, a folder only the person's user can open. The file is made new
    (never written over an existing one) with mode 0600. The command prints the manifest: names, counts and sizes, no
    content and no value.

`install.sh factory state unpack --home <new> --from <file>` does, in order:

1. It checks the home (a factory mark), that the gateway's process is down, and that the file is private. It checks
   every part against its sha256. It refuses a pack whose entries are links or point outside the pack.
2. It refuses when the home already has a crew log unit for one of the pack's slots: a ledger is never laid over a
   ledger.
3. It checks that each crew id in the pack is a crew of this gateway (the bundle was applied with those ids, section 5
   step 8). An id that is not there is reported, and its units are not copied.
4. It copies the units, the two small files, the git bundles and patches (into each crew's workspace, folder
   `moved-in/`), `lessons.jsonl`, and `mcp.json`.
5. When the pack holds a vault, it puts the two files into `<new>/.vault/` (the folder 0700, the files 0600). A new home
   that already has a vault: in a move the unpack sets that one aside as `<new>/.vault.before-move-<time>` and the
   report says so.
6. It runs the core's restore for the memory: `KIROCREW_HOME=<new> KIROCREW_PORT=<new's port>
   <new>-core/bin/kirocrew restore <snapshot> --mode replace --components memory`. The port is the one checked down in
   item 1: the restore asks whether a gateway listens on `KIROCREW_PORT` (5476 when unset), so without it another
   gateway of the machine refuses the restore.
7. It lists the named stores the restore brought. It binds none of them (section 2, item 4): each gets a report line
   `not carried`, with its name and "it is in the home as a folder; no agent of this gateway uses it".
8. It checks each MCP server of the carried `mcp.json` (section 6).
9. It writes the state report to `<new>/state-report.json` and prints it; `install.sh factory state report --home <new>`
   prints it again.
10. It ends in one of two states and says which: every part in place, or the home as it was before the unpack, with the
    part that failed named. For the second it removes the units it copied, puts back a vault it set aside, and puts the
    memory back from this home's own snapshot, taken before the restore. Each restore of the core also leaves its own
    `pre-restore-<time>/` folder in the home; those stay. When a step of the way back fails too (the memory cannot be
    restored), it does not say "as it was": it names each step that failed, and keeps this home's snapshot as
    `<new>/memory-before-move-<time>.tar.gz`.
11. It deletes the pack, however it ended, and reads the folder back to check that it is gone. A file that is not a
    state pack (no `MANIFEST.json` of format 1 in a tar), such as the settings bundle `config` took one command
    earlier, is refused and left where it is; so is the pack when the command line itself is refused (a usage error or
    a `--home` that cannot be a home). The old home still has
    everything, so a pack is made again in a minute.

### 4. Work that was not pushed

A pause ends every crew turn, and a crew may be left with commits it has not pushed or files it has not committed: in
the example, Jrr on #15. The worktree does not travel (table row 8): it is large and bound to the old machine's paths.
The work in it does.

**Where a crew works now.** The pack knows it from one place: the crew's ledger. Each open work item holds the path of
its worktree and the name of its branch (ref 12), and the brief tells a crew to keep them there (ref 19). The pack reads
the ledger with the radar's own code and looks nowhere else for work.

At the pack, for each open work item:

1. The item names a worktree and the folder is there: the pack looks into it.
   1. Commits the code host does not have go into a git bundle (one portable file of commits), `issue-<n>.bundle`. "Does
      not have" is read from the worktree's own last look at the code host, so the pack needs no network and no token.
   2. Changes that are not committed, new files included, go into a patch, `issue-<n>.patch`.
   3. The manifest notes it: `#15: 2 commits, 1 changed file`, or `#12: nothing to carry`.
   4. A file above 100 MB is not packed (the owner, 2026-11-24, on #314). Its size is read with `stat` before any
      content, a sparse file by its logical size. The pack goes on, and the manifest and the state report get one
      line for it: `not carried`, with the crew, the issue, the path, the size and what to do (it stays in the old
      home's worktree: move it by hand, or commit and push it before the move).
2. The item names no worktree: there is nothing to look into. The manifest notes `#18: the ledger names no worktree`,
   and the report says the crew starts #18 again from its branch on the code host, or from the start when it has no
   branch there.
3. The item names a worktree and the folder is gone: the same, with the path: `#18: the folder <path> is gone`.
4. The folder is on another branch than the ledger says: the pack carries what it finds under the folder's branch, and
   the manifest notes both names.
5. A folder under a crew's workspace that has changes and that no open work item names: it is not carried. The manifest
   and the report name it, as `not carried`, with its path, so the person can look before they delete the old gateway.

On the new gateway, the unpack puts the files into the crew's workspace, folder `moved-in/`. The crew does the rest, by
a new rule in the brief:

1. On its first turn the crew reads its ledger, as always (ref 19).
2. For an open work item whose worktree is not on this machine, it makes the worktree again at the usual place, from its
   branch on the code host.
3. When `moved-in/issue-<n>.bundle` exists, it takes its branch from that file first.
4. When `moved-in/issue-<n>.patch` exists, it applies it.
5. It writes the new worktree path into the ledger and deletes the two files.

A rule and not a command, because only a crew turn can write to a ledger (ref 25), and making a worktree is what a crew
already does for every issue.

### 5. The move, from the sentence to the end

**Since #519 the person runs the steps, in a new order** (the owner's decision of 2026-11-29: the
program prints the list). The outside agent runs no step of the move. Since #525 it stands nowhere
between the program and the person either: it reads the machine's homes with `carrier`, then gives
the person the one line `carrier move <old> <user@host> --plan`, which reads files only and prints
the plan and its numbered lines; the person runs them in their own terminal and pastes an output
when they want it read (`skills/kirocrew-factory/gateways.md`, "Move, step by step";
`docs/areas/carrier.md`). Its shell has no ssh, and Kiro Crew refuses an agent a factory gateway's
dashboard token, so it could not run them. The order the plan prints,
each with the step below that says what it does (those keep the numbers of the first build, which
other sections cite):

1. The plan and the yes (step 1). The plan names the secrets that travel; the pause counts the
   running turns, because that number is read only inside the running gateway. Since #525 the
   person runs the plan, and running its line 1 is the yes.
2. Pause the old gateway (step 3; the plan's line 1).
3. The bundle (step 4; line 2).
4. The state pack (step 5; line 3).
5. An empty gateway on the server, its factory stopped (step 2; lines 4 to 7).
6. Copy both files (step 7; line 8).
7. The new gateway takes the settings, then the state (step 8, items 1 to 4; lines 9 to 12).
8. The sign-ins (step 9; lines 13 and 14).
9. Check by effect and the report (step 10; lines 15 and 16).
10. Switch the old gateway off (step 6; line 17).
11. Delete both files (step 8, item 5; line 18).
12. Start the factory on the new gateway (step 11; lines 19 and 20).
13. The proof (step 12).
14. Where the old gateway stands (step 13).

Two things change with the order. A server that lacks git, a forge CLI or the agent is found
after the pause, so the move ends by resuming the old gateway (it was paused, nothing else was
changed). And the bundle is exported before the switch-off, so the moved crews are not the ones
the switch-off paused. What each step does, what travels and the checks by effect are as below;
where a step below says "the agent" runs a command, the person runs that line of the plan.

The person says to the outside agent: "move my factory gateway to build1".

**What must be true first.** Nothing about the work: the factory may be in the middle of anything. The old home has a
factory mark or a sandbox mark, and its build has Stop (`ee-config gateway stop`); an older build is first brought to
one that has it, as today.

In the order of #519, the plan's lines 1 to 12 empty the laptop and fill the server (the numbers are
the order's, above):

```mermaid
sequenceDiagram
  actor P as The person
  participant A as Outside agent
  participant O as Old gateway, laptop
  participant N as New gateway, build1
  P->>A: move my factory gateway to build1
  A->>P: 1. the one line carrier move --plan
  P->>P: 1. runs it: the plan and its lines
  P->>O: 2. carrier pause (the yes): Stop, then wait for the running turns (when it suits) or Hard stop (right now)
  P->>O: 3. carrier config export --with-secrets --include-human-credentials
  P->>O: 4. carrier state pack --with-secrets
  P->>N: 5. uv tool install of carrier at the old gateway's release or commit, carrier install, then Stop
  O->>N: 6. scp -p the bundle and the pack
  P->>N: 7. carrier apply --as moved --state, stop, state unpack, start
```

Lines 13 to 20 hand the factory over:

```mermaid
sequenceDiagram
  actor P as The person
  participant A as Outside agent
  participant O as Old gateway, laptop
  participant N as New gateway, build1
  participant F as Code host
  P->>N: 8. the sign-ins: Kiro, the dashboard, the code host's company sign-in
  P->>N: 9. carrier check, carrier state report
  P->>A: 9. the report's lines
  A->>P: 9. carried, needs you, not carried, stays: go on?
  P->>O: 10. carrier off: triager and merger off, every crew paused, process down
  P->>O: 11. delete both files, here and there
  P->>N: 12. switches on, Resume
  N->>F: 13. Bode goes on with !40, Jrr pushes #15
  A->>P: 14. the old gateway is switched off; what exists only there; the command that deletes it
```

**What each step does**, numbered as first built:

1. **The plan, and the yes.** The plan names both homes, what travels and what stays (the fates
   of section 1 in a few lines), and the sign-ins the person will do at step 9. Since #519 it is the output of
   `carrier move --plan`, which reads files only: it names how many secrets travel, and the running turns are counted
   by the pause (step 3, the plan's line 1), which prints how many still run. Since #525 the person runs the plan
   themselves, its lines before line 1 say all of this, and running line 1 is the yes: the agent writes no plan
   message and asks for no other yes. Two of the plan's lines are fixed, because the yes covers them:
   - The mode the person chose (the owner's decision of 2026-11-23, O3), as `carrier move --plan` prints it since
     #525. "When it suits": "When it suits: the factory pauses. The turns that run go on to their end, and the move
     starts after them; line 1, the pause, prints how many. Nothing is cut. While it waits you can run line 1 again
     with --now." "Right now": "Right now: the factory stops at once. The turns that run are cut, and what they had
     not written is lost; line 1, the pause, prints how many. You are not asked again." Without a mode in the
     sentence, the agent asks which before it gives the line.
   - "The gateway's secrets travel in the pack: <the count> secrets, the merger's and your own token among them."
2. **The agent installs an empty gateway on the server and stops the factory on it.** `bash install.sh factory --home
   ~/kirocrew-factory-main`, as today, with the check that the server has git, the code host's program and kiro-cli.
   Then `ee-config gateway stop --home ~/kirocrew-factory-main`. The reason for the Stop: step 8 makes the crews, and a
   crew must not wake before its ledger is there. Since #519 this step comes after the pack (5 in the order above), so
   a server that lacks a program ends the move with the old gateway resumed: it was paused, and nothing else was
   changed.
3. **The agent pauses the old gateway.** `bash install.sh factory pause --home ~/ir-ee-factory`, with the mode as its
   one setting: no flag for "when it suits", `--now` for "right now". In order:
   1. It sends Stop (`ee-config gateway stop`) and writes its own mark into `<home>/move.state.json`: `stopped: "move"`
      with the `stopped_by` and `stopped_at` the gateway answered, and `mode`.
   2. When it suits: it reads `finishing` every 10 seconds until it is 0. There is no time limit: the turns end on
      their own. The agent says how many still run, every few minutes, and the person may say "now" at any time: the
      agent then runs `bash install.sh factory pause --home ~/ir-ee-factory --now`, which goes on at item 3. In the
      example Jrr ends its turn after four minutes, with its ledger written.
   3. Right now (from the start, or after "now"): `ee-config gateway hard-stop` at once. The person is not asked again:
      their yes, or their "now", covers it. The mark gets `ended`: each crew that was cut, with the issue it was on.
   4. At the first read of `finishing` as 0 it writes `quiet_at`, the time of that read, into the mark. The pack of step
      5 reads `quiet_at` and nothing else to know that the factory is quiet. A resume removes `stopped`, `mode`, `ended`
      and `quiet_at`.
   5. `finishing` still not 0 two minutes after the Hard stop (a job inside the app that cannot be ended): the pause
      resumes the factory, says what still runs, and the move stops with nothing changed.
4. **The old gateway writes the bundle.** `ee-config export --with-secrets --include-human-credentials -o <bundle>`.
   New: the second flag. With it the bundle keeps the name under which the person's token is kept, so the new gateway
   finds it in the vault that travels (ref 28). The agent also notes Factory Costs' settings, as today.
5. **The old gateway's state is packed, with its secrets.** `bash install.sh factory state pack --home ~/ir-ee-factory
   --with-secrets -o <pack>` (section 3). The flag is there because the plan of step 1 said so, and only then.
6. **The agent switches the old gateway off for good and stops its process** (decided 2026-11-22: stop everything
   on the old gateway: triager, merger, every crew paused, so that if it is started by accident it does not work at the
   same time). Three things are written into the old home, each kept across a restart:
   1. the Stop of step 3 stays: the move's `resume` runs on the new gateway only;
   2. `ee-config gateway triager off merger off`;
   3. every crew of every binding is paused in the gateway's own config.

   Each is read back from the old home's files, not from a running process. Then `bash install.sh factory stop`, or the
   sandbox's stop for a sandbox home, as today; the stop also takes it off the login start. So an old gateway that is
   started by mistake starts no crew turn, labels nothing and merges nothing. Only a move that fails before step 11
   undoes the three ("A move that fails", below); from step 11 on nothing in the product undoes them:
   a person who wants the old gateway back does it by hand (the owner, 2026-11-22: no going back). This is how the move
   leaves it (step 13).
7. **The agent copies both files.** `scp -p`, as today for the bundle. It never opens them.
8. **The new gateway takes the settings, then the state.**
   1. `bash install.sh factory config --home ~/kirocrew-factory-main --from <bundle> --as moved --state <pack>`. New:
      with `--state` the crews are made with the ids the pack names, not with new ones. An id that another crew of that
      gateway already holds is refused, and nothing is applied.
   2. `bash install.sh factory stop --home ~/kirocrew-factory-main`: a restore needs the process down (ref 5).
   3. `bash install.sh factory state unpack --home ~/kirocrew-factory-main --from <pack>`.
   4. `bash install.sh factory --home ~/kirocrew-factory-main` starts it again. It is still stopped as a factory: the
      Stop of step 2 holds over a restart.
   5. The agent deletes both files on the laptop and checks that they are gone on both sides.
9. **The person does the sign-ins that cannot travel.** Each is a session of the person, not a secret in the gateway's
   vault, so no file can carry it:
   1. their tunnel to the server's port and the sign-in to the new gateway's dashboard (`bash install.sh factory signin
      --home ~/kirocrew-factory-main --print`, in their own terminal), as today;
   2. Kiro's own sign-in on the server, `kiro-cli login`, as today;
   3. the code host's company sign-in, where the code host stands behind one (`docs/designs/sso-proxy.md`).

   The person types no secret. The merger's secret, their own token and the keys of MCP servers came with the vault. The
   one exception is a line `needs you` of the report: a secret that was kept outside the vault on the old machine (its
   keychain, a variable of its shell). The person types that one on a page of the new gateway, never into a chat.
10. **The agent checks by effect and shows the state report** (section 6). The setup check and each binding's Verify, as
    today: with the vault carried, the setup check names no missing secret. Then the report. For each line that says
    `needs you` or `not carried`, the person says: do it now, go on without it, or stop the move ("A move that fails",
    below: before step 11 the old gateway is switched on again).
11. **The agent starts the factory on the new gateway.** `ee-config gateway triager on merger on`, then `ee-config
    gateway resume`. Resume wakes every crew at once (ref 21).
12. **The proof.** Within 10 minutes each crew that has an open work item has had a turn and has written to its ledger
    on the new gateway. In the example: Bode answers the review on !40, Jrr makes its worktree again, takes its two
    commits from `moved-in/` and pushes. A factory with no open work item proves the chain with a test issue, as today.
13. **The agent says where the old gateway stands. The move deletes nothing.** The old gateway is left switched off:
    its process is down and off the login start, its switches are off, every crew is paused, and the Stop is written in
    its home (step 6). The
    agent's last message says so, repeats the report's lines `stays` and `not carried`, because those exist only in the
    old home, and gives the one command that deletes it, for whenever the person wants: `bash install.sh uninstall
    --home ~/ir-ee-factory --purge`, in their own terminal. Or the person asks the agent later: that is the ordinary
    removal of a gateway, with its own yes that names the home, and with the plan and the confirm of
    `agent-operates-gateway.md` once those are built.

**Why there is no notice.** An earlier version of this design sent a notice into each running turn and gave it ten
minutes before a Hard stop. The probe of step 1 showed that it cannot work as meant: a message sent into a running turn
is queued and read only after the turn has ended (62.9 s later in the run, P12), and a Hard stop keeps only what the
cut turn had written before it (P15). So the owner replaced it on 2026-11-23 with the two modes: wait
for every turn to end, or cut them at once and say so. The steps "notice" and "grace" are not built.

**What happens to work in flight.**

- **A crew turn that is running**, when the move suits: it goes on to its own end (step 3). Its ledger entries are in
  the crew log before the pack is made. Nothing of it is lost.
- **A crew turn that is running**, right now: it is cut by Hard stop. What it wrote in its worktree travels (section 4);
  what it had written to its ledger before the stop is in the crew log, and what it had not written yet is lost (P15).
  The report names the crew and the issue.
  On the new gateway the crew starts a new turn from its ledger.
- **A claim** is not touched. It is on the code host and holds the crew's id, and the same id is the crew's on the new
  gateway. No other crew takes the issue: the claim is alive, and its crew is back within the length of the move.
- **An open merge request of a crew** stays open. On Resume its crew reads the ledger, finds the work item that waits on
  it, and goes on (ref 19).
- **A new issue filed during the move** waits without a tier until step 11. **An added gateway** keeps running, its
  crews are not paused, and what they open waits for the merger.

Two gateways never merge at once: the old one is stopped as a factory before the new one exists as more than an empty
install, and it keeps that Stop, with its switches off and every crew paused, for as long as its home exists.

**A move that fails.** There is no "going back" (decided 2026-11-22: going back is switched off, it serves no purpose). A
move that fails before the new gateway is resumed (12 in the order of #519, step 11) leaves the old gateway working as
before. In that order, the person runs what the table says, in their own terminal:

| The move failed at (the order of #519) | What was changed | What the person runs |
|---|---|---|
| 1, the plan | nothing | nothing |
| 2 to 9: the pause, the bundle, the pack, the empty gateway, the copy, the settings and the state, the sign-ins, the check | the old factory is paused, some turns may have been ended; a bundle and a pack exist; on the server an empty gateway, or one with the settings and the state, stopped | `carrier resume <old>`, which resumes only the move's own Stop; on the server `carrier stop <new>`, and the command that deletes it when they want; delete both files and read back that they are gone. A crew whose turn was ended starts a new one from its ledger |
| 10, 11: the switch-off, the deletion | the old gateway is switched off and down; the new gateway has the settings and the state, and is stopped | `carrier stop <new>`; start the old gateway and undo the three writes of step 6 (unpause the crews, switch triager and merger on, resume); delete both files. The new gateway stays stopped, and they get the command that deletes it |

From the new gateway's Resume on (12 in that order, step 11) that stops being true: the new gateway works, and the old
one stays switched off. Nothing in the product
switches it on again. A person who wants it back does it by hand, after they stopped the new one; work that exists only
on the new machine comes back only by a move in the other direction.

A move that was cut off (a closed laptop, a lost connection) is read from `<old>/move.state.json`: whether the Stop is
the move's own, and whether it was quiet. The agent goes on, or ends the move by the table above. As in the upgrade, the move never
resumes a gateway that a person stopped (ref 20).

**When the old gateway is a sandbox home.** The order stays. The pack and the pause run from the new installer bundle
and accept the sandbox mark; the bundle is written by the old gateway's own `ee-config`, and the process is stopped with
the sandbox's command, as today.

### 6. What the person sees

The state report, at step 10. Each line is one part, one word for what happened, and what to do:

```
State of ~/kirocrew-factory-main, moved from laptop:~/ir-ee-factory

carried      crew ids              2 of 2: Bode c_1a2b3c4d, Jrr c_5e6f7a8b
carried      ledgers               2 crews, 3 open work items: #12, #15, #18
carried      work not pushed       #15: 2 commits, 1 changed file
carried      memory                the main database, 412 note files
not carried  named store member-kiro-9f2c   it is in the home as a folder; no agent of this
                                   gateway uses it. The main database holds the factory's memory.
carried      secrets               5 names: merger-token, operator-token, docs-search-key, ...
ended        Jrr on #15            its turn was cut ("move right now"); its worktree is carried
needs you    MCP server wiki       its key was in the laptop's keychain, not in the vault.
                                   Type it under Settings → Secrets.
not carried  MCP server local-db   its command /opt/tools/local-db is not on this machine.
                                   Install it here, or remove the server on the MCP page.
stays        chats                 14 chats are in the old home only
stays        your own MCP servers  ~/.kiro/settings/mcp.json on the laptop is yours,
                                   not the factory's. Copy what the factory needs yourself.
made again   worktrees, caches, logs, the gateway's own keys
```

The words: `carried` is on the new gateway and was checked (a count, or a sha256). `ended` names a crew whose turn the
move cut, which only a move "right now" does. `needs you` is there and works only after something the person
does. `not carried` could not be brought or cannot work here; the line says why. `stays` is on the old machine only, by
design. `made again` is built by the new gateway itself.

How an MCP server gets its word. The unpack reads each server of the carried `mcp.json`:

1. Its command is found on this machine, or it is an address: go on. Else `not carried`.
2. Its command, arguments or settings name no folder of the old home or of the old machine's user: go on. Else `not
   carried`.
3. It names a secret of the vault (`secret://<name>`) that is not in this gateway's vault after the unpack: `needs you`,
   with the name.
4. Else `carried`. The line adds "try it once on the MCP page": whether a server signs in to something in the old
   machine's keychain cannot be read from its definition.

Nothing is lost silently: the plan before the yes names what stays, the report names what did not arrive, and the move's
last message repeats what exists only in the old home.

### Known gaps, accepted

- A crew's first turn after the move starts a new agent session: the agent's own session history stays behind (table row
  16). The crew resumes from its ledger, which is what the ledger is for (ref 19).
- #252 (crews without a turn for 23 minutes after a Resume on a moved gateway, seen once, not seen again; ref 24) would
  fail step 12. The proof names the crews that had no turn.

## Decisions

### The design's decisions

**D1. Where do the crew ids travel: in the bundle or in the pack?**
- (a) In the pack. The bundle's format does not change, so a bundle written by an older build still works.
- (b) In the bundle. Cost: an old gateway of an older build cannot write them.

Choice: (a).

**D2. Does `state pack` carry secrets when it is not told to?**
- (a) No. Secrets are in a pack only with `--with-secrets`, and an agent adds the flag only when the plan the person
  said yes to named the secrets.
- (b) Yes, always. Cost: any other use of a pack, a trial or a test, would put the merger's secret and the person's
  token into a file nobody asked for.

Choice: (a).

### Decisions for the owner

All were decided by the owner on 2026-11-22. There is no O7: the owner dropped its subject ("Alternatives considered").

**O1. What ties a carried ledger to a crew on the new gateway?**
- (a) The crews keep their ids. Costs the person nothing. The claims on the code host stay true as they are.
- (b) New ids, and the move rewrites the ledgers and every claim comment on the code host. Cost: the move edits history
  on the code host, and a half-done rewrite leaves claims nobody owns.

Decided: (a).

**O2. What happens to work a crew had not pushed when the factory was paused?**
- (a) It travels as a git bundle and a patch, and the crew picks it up (section 4). Costs the person nothing.
- (b) The move refuses until every crew has pushed. Cost: the person waits, or tells crews to push, which is the quiet
  check under another name.
- (c) It stays behind and the report names it. Cost: the crew does that work again.

Decided: (a), with the owner's condition "if we know where the crew works now". Section 4 answers it: the pack reads
that from the ledger's worktree path and branch, and it reports each work item whose ledger names no worktree or whose
folder is gone.

**O3. What happens to a crew turn that is running when the move pauses the factory?**
- (a) The move waits for it, 30 minutes, then resumes the factory and stops, as the upgrade does. Cost: the person asks
  again later and may meet the same long turn.
- (b) The move waits, then asks the person for a Hard stop with a yes of its own. Cost: one more question in the middle
  of the move, for a person who may have walked away.
- (c) Every running turn gets a notice with a grace time, then a Hard stop. Cost: a turn that does not finish in the
  grace time loses what it had in mind.
- (d) Two modes, which the person names when they ask for the move. "Move when it suits": pause, and the move starts
  when every turn has ended; nothing is cut. "Move right now": Hard stop at once; the turns that run are cut, and the
  plan says so. Cost: "when it suits" can wait as long as the longest turn; "right now" loses what the cut turns had
  not written.

Decided: (c) on 2026-11-22; replaced by (d) on 2026-11-23: two modes, "move when it suits" (a pause, then the
move once everyone has finished) and "move now", which is a forced stop and then the move.
The probe had shown that (c) does not work: a notice is read only after the turn has ended (P12), and a Hard
stop keeps only what the cut turn had written before it (P15). Section 5, step 3, and "Why there is no notice".

**O4. Do the vault's secrets travel?**
- (a) No. The person types the merger's secret, their own token and each MCP server's key on the new gateway. Cost: the
  person must find each secret again, and may not remember where it came from.
- (b) Yes, the vault and its key go into the pack. The key is a plain file and is bound to nothing of the old machine
  (ref 8). Cost: the merger's secret and the person's token lie in a file in transit, where an approval made with that
  token counts as the person's.

Decided: (b). The cost was told to the owner. "Security considerations" is written for a pack that holds secrets. No
secret passes through a chat, and a sign-in still does not travel.

**O5. Do the chats travel?**
- (a) No. They stay in the old home, and the report says how many. Cost: a design chat or an investigation the person
  had with the factory gateway is not on the new one.
- (b) Yes, as copied files. Cost: not known whether a copied chat opens on another machine (P11); the agent sessions
  behind them are 469 MB in the owner's factory (ref 26).

Decided: (a). The state report keeps its line that says how many chats stayed.

**O6. What happens to the old gateway at the end of a move?**
- (a) The move deletes it at its end, after a yes that names it. Cost: after the yes, the chats and anything `not
  carried` are gone, and so is the way back.
- (b) The move keeps it for a number of days and asks later. Cost: the person must answer a question they have
  forgotten.
- (c) The move never deletes it. It leaves it stopped, off the login start, with its switches off, says what exists only
  there, and gives the command that deletes it. Cost: a stopped gateway with the merger's secret and the person's token
  stays on the old machine until the person removes it.

Decided: (c), with two cuts of the owner of 2026-11-22. The old gateway is switched off for good: its Stop stays, its
triager and merger are off and every crew of every binding is paused, each kept across a restart (section 5, step 6). And
there is no "going back": nothing in the product switches the old gateway on again; a person does it by hand. Withdrawn,
not built: a "moved" mark in `move.state.json`, a warning on the old gateway's Setup page, a refusal of `resume` on the
old home.

**O8. Does an added gateway get a copy of the memory?**
- (a) No. It starts with none and learns its own. Cost: two gateways of one factory know different things.
- (b) Yes, a copy at the add. Cost: two copies that drift apart, and no rule for which one is right.

Decided: (a), for now. A later issue (#309) asks whether an added gateway's copy of the memory is worth having.

## Steps

Nine steps. Each is one merge request into `beta/v0.2`. Path shorthands: `EE/` is `apps/issue-radar-ee/`, `B/` is
`EE/src/kirocrew_ee/issue_radar/backend/`, `T/` is `EE/tests/`, `S/` is `skills/kirocrew-factory/`.

1. **The probe on the stand.** A script `EE/testenv/trial/probe-state-move.sh` and its run: it answers P1 to P16 of
   "Open questions" on real homes, from a macOS home to a Linux home where the question is about two systems. **Needs**
   nothing. **Done when** the run prints one line per question, `P<n>: <answer>`, none of them `unknown`, and the same
   merge request puts the answers into this design in place of each "not known", and changes a later step where an
   answer goes against it.

   after: nothing
2. **Crews made with given ids.** `B/ee_config.py`, `B/crew_store_records.py`, `EE/bin/ee-config` (`apply --crew-ids
   <file>`), `EE/install.sh` (`config --state <pack>`). **Needs** nothing. **Done when** tests in
   `T/ee/test_ee_config.py` show: an apply with ids makes each crew with its id and the slot `crew-<id>`; an id another
   crew holds is refused with `crew_id_taken` and nothing is applied; an id of another shape is refused; a second apply
   changes nothing; an apply without ids is as today.

   after: nothing
3. **The notice. Not built** (decision O3 (d), 2026-11-23): a notice is read only after the turn has ended (P12). The
   step's issue (#312) is closed. The number stays, so the later steps keep theirs.

   after: 2
4. **Pause and resume.** `install.sh factory pause [--now]` and `resume`, with `move.state.json`. **Needs** nothing.
   **Done when** `T/install/test_factory.py`, with its fake `ee-config`, shows: pause sends Stop and writes `stopped`
   and `mode`; without `--now` it never sends Hard stop and waits for `finishing` to read 0, however long that takes;
   with `--now`, from the start or while a pause waits, it sends Hard stop at once; `ended` names the crews that still
   ran at the Hard stop; `quiet_at` is written at the first read of 0 and not before; `finishing` not 0 two minutes
   after the Hard stop ends with a resume and `quiet`; resume ends the move's own Stop, removes the four keys, and never
   ends a person's Stop; both accept a sandbox mark. And the switch-off of section 5, step 6, `install.sh factory off
   --home <old>`: the Stop stays, both switches are off and every crew of every binding is paused in the gateway's
   config; each is read back from the home's files, and a restart of the gateway, with its fake processes, changes none
   of the three.

   after: nothing
5. **`state pack`.** As sections 3 and 4. **Needs** 1. **Done when** `T/install/test_state_pack.py` shows: each refusal
   writes nothing; the pack is made new with mode 0600 in a folder of mode 0700; the manifest has every part with its
   sha256; the fake `kirocrew` was called with `snapshot`, `--components memory`, `--purpose backup` and the home; only
   units whose first line names a slot `crew-<id>` of a known id are in it; a worktree with two unpushed commits and a
   changed file gives a git bundle and a patch; a work item with no worktree, one whose folder is gone, and a changed
   folder that no item names each give their line in the manifest; without `--with-secrets` nothing from `.vault/` or
   `template-mcp-additions/` is in it and the manifest says `secrets: not included`; with it the two vault files are in
   it and the manifest has the names; no output of the command holds a planted secret's value; nothing from `sessions/`
   is in it either way.

   after: 1
6. **`state unpack` and the report.** As sections 3 and 6. **Needs** 2 and 5. **Done when**
   `T/install/test_state_unpack.py` shows: each refusal changes nothing and deletes the pack; a part that fails half way
   leaves the home as it was, names the part, and deletes the pack; a test with the real radar code on two homes reads a
   crew's open work item through the second home's crew after pack, apply and unpack; `kirocrew restore` was called with
   `--mode replace --components memory` and never with `--force`; the vault's two files arrive with mode 0600; an
   existing vault is set aside and named in the report; a named store in the snapshot is in the home after the restore,
   `config.json` is byte-identical to before the unpack, and the report has its line `not carried`; planted MCP servers
   get the four words; the report has `ended` from the mark; neither the report nor any output holds a
   planted secret's value.

   after: 2, 5
7. **The brief's rule for a missing worktree.** `B/crew_brief.md` (section 4). **Needs** nothing. **Done when** the
   brief's text test finds the rule with its five actions in order.

   after: nothing
8. **The skill.** `S/gateways.md`: "Move, step by step" in the new order, no quiet check for a move, the plan's two
   fixed lines, `--include-human-credentials` and `--with-secrets` for a move only, the sign-ins as the person's part,
   the line that switches the old gateway off (`install.sh factory off`) before Resume on the new one, and the last
   step: the old gateway is left switched off, and the agent names what exists only there and gives the command that
   deletes it; the two modes, with the agent asking which when the sentence names none, and "now" while a pause
   waits; no "Going back" for a move (its section and its tests go); section 5 of
   `docs/designs/operation-c-add-and-move.md` points here. **Needs** 4, 5 and 6. **Done when**
   `tests/test_setup_texts.py` asserts the commands and their order, `--state`, that Move names no quiet check, asks the
   person for no secret, asks no question about deleting the old gateway and runs no `uninstall` on it, the two fixed
   lines of the plan, both modes and `--now`, `install.sh factory off` before the new gateway's Resume, no "Going back"
   for a move, the report before the last message, and that both files are deleted and read back as deleted.

   after: 4, 5, 6
9. **The trial's checks.** `EE/testenv/trial/checks/move.py` and the tester's text: a planted running turn
   ends on its own in a move when it suits and is cut in a move right now, and the report says `ended` only then; crew ids and open work items are equal on both sides; a planted memory entry
   is recalled; a planted unpushed commit is pushed after Resume; a planted secret is read by name on the new gateway; a
   planted MCP server that cannot work is named in the report; after the move the old gateway is started again on
   purpose, and while the new gateway does its work no crew of the old one takes a turn, its triager labels nothing and
   its merger merges nothing. **Needs** 6, 7 and 8. **Done when**
   `T/install/test_trial_check.py` passes for a good move and fails, naming the check, for each state check broken.

   after: 6, 7, 8

After the steps, not a step: the trial `move` on the stand on each code host, then the owner's own move.

The order of the steps above, as their `after:` lines give it:

```mermaid
flowchart LR
  s1
  s2
  s2 --> s3
  s4
  s1 --> s5
  s2 & s5 --> s6
  s7
  s4 & s5 & s6 --> s8
  s6 & s7 & s8 --> s9
```

## Backward compatibility

- The bundle's format does not change. `install.sh factory config --as moved` without `--state` works as today and makes
  new crew ids; the skill no longer uses it for a move.
- A move now exports with `--include-human-credentials`, which the skill forbade. Add still never uses it, and a
  second-gateway bundle still refuses it. An added gateway is not paused by a move.
- The upgrade has the same two modes since #340 (`docs/designs/operation-b-upgrade.md`, step 4): when it suits waits
  with no limit (or `--wait-quiet`), right now sends this Hard stop. Both use the one wait of the pause
  (`fy_wait_quiet`) and its Hard stop (`fy_hard_stop`).
- The quiet check leaves the skill's Move; a person may still wait for an empty factory.
- An old gateway of an older build: the pack and the pause run from the new installer bundle and read the old home as
  files. It needs a build with Stop and Hard stop; one without is upgraded first, as today.
- The move no longer deletes the old gateway and asks no question about it. `install.sh uninstall` itself is unchanged;
  the person runs it when they want.
- The move has no "Going back" any more: the skill's section for it goes. The old gateway is switched off (section 5,
  step 6); a person who wants it back switches it on by hand.
- The pack has a format version; an unpack refuses one it does not know.
- A ledger of the older format (files under `crews/<id>/`) is carried into the log by the radar on the crew's first
  write (ref 16); the pack copies those files too.

## Security considerations

A pack of a move holds secrets (decision O4). Everything below is written for that.

1. **What the pack holds.** With `--with-secrets`: the vault's two files, which together open every secret of the old
   gateway (the merger's secret and the person's token among them), the approved extras of MCP servers, and `mcp.json`,
   whose settings can hold a key typed in plain (#314). Always: the memory in clear text (the core's snapshot is not
   encrypted, ref 2), the ledgers and source code not yet pushed. The bundle beside it holds the tokens kept in files.
2. **No secrets unless asked.** `state pack` without `--with-secrets` includes none (decision D2). The agent adds the
   flag only when the plan the person said yes to has the line that names the secrets.
3. **Where it is written, and who can read it.** In `<old home>/tmp/`, a folder of mode 0700; the file is made new with
   mode 0600, as the core writes its snapshot (ref 4). The person's user can read it, and so can the crews on that
   machine, which run as that user. That is why the factory is stopped and quiet before the pack exists, and why the
   pack lives for minutes.
4. **How it travels.** Only by `scp -p`, over SSH, from the person's machine to the person's machine: the two machines
   the plan names. Never through a chat, a code host, a shared folder or a tool's output.
5. **The agent never opens it, and no command prints a value.** `pack`, `unpack` and `report` print names, counts and
   sizes. A secret is named by its name only. The tests plant a secret and search every output for its value.
6. **When it is deleted.** By the unpack, however it ends, and on the old machine by the agent right after the copy.
   Each deletion is read back: the folder is listed and must not hold the file. The bundle follows the same rule.
7. **When a step fails half way.** The pack is deleted first, on every machine that has it, and read back as deleted;
   only then does the move go on or end ("A move that fails", section 5). An unpack that fails leaves the new home as it was (section 3). A move that
   was cut off is found by its mark, and the first thing the agent does is look for a pack or a bundle left on either
   machine and delete it.
8. **Two gateways that hold the secrets.** The move does not delete the old gateway (decision O6), so its vault, with
   the merger's secret and the person's token, stays on the old machine until the person removes it. It is switched off
   for good: stopped as a factory, its switches off, every crew paused, each kept across a restart, and its process down
   and off the login start; nothing in the product switches it on again. So a start by mistake does not make two
   gateways work the same repositories. The last message of the move says that the secrets are still there and gives
   the command that removes the gateway.
9. **A vault set aside** (`.vault.before-move-<time>`) holds the new gateway's earlier secrets. The report names it, and
   the person says when it goes.
10. **A forged ledger.** The crew log is the record a crew reads as fact, and the core hides it from agents (ref 11).
    The unpack is the one new writer. It writes only units whose first line names a slot of a crew id of the pack, only
    into a home with no unit for that slot, and only after the sha256 check. It refuses links and paths that leave the
    pack.
11. **No message goes into a crew's turn.** The move sends no notice (decision O3 (d)), so no text from the move,
    an agent or the code host is put into a running turn. A crew that is told to "commit, push and end the turn" by
    anything treats it as any other text.
12. **Carried MCP servers run commands** on the new machine. They are the same person's definitions; the report lists
    each, and one whose command is not on the machine is not installed.
13. **No safety rule is switched off.** `kirocrew restore` never gets `--force`. The core hides `.vault/` and
    `crew-log/` from an agent's own reads (refs 8, 11). If a rule stops the pack command from reading them in a factory
    home (P4, P13), the answer is a route that changes no rule, or the rule is named to its owner.

## Alternatives considered

- **Copy the whole home.** Simple to say. It carries 19 GB of worktrees bound to the old paths, the vault with the
  person's token, and a home whose path and user differ on the other system (ref 23).
- **A snapshot of every component.** It has no ledgers, and its `config` installs the old machine's paths (section 2).
- **The core's other memory commands.** `memory export` and `import` move rows as JSON, capped at 10,000 recalled
  entries and refused for a member's private store; `memory backup` and `restore` take one store, by the same store name
  and member id only (ref 10).
- **Bringing state over later from an old home that was kept.** Dropped by the owner: not needed, and the old home stays
  whole for whatever the person wants from it.
- **Keep the quiet check and carry the memory only.** Less to build. It leaves the owner's first complaint as it is.

## Open questions

What reading could not answer, and what step 1's probe answered (`EE/testenv/trial/probe-state-move.sh`, the tester's
run of 2026-11-22, its output in `EE/testenv/trial/probe-state-move.out`). That run had one Linux factory home and no
macOS home in use, so the five questions that cross from one system to the other have no answer yet. The probe's
two-halves mode (pack on macOS, answer on Linux) asks them; a later run answers them.

- **P1.** Does a snapshot of `memory` made on macOS restore on Linux, and does recall find an old entry there? Does
  either system need `--allow-unpinned-staging`? **Not answered yet** (a crossing).
- **P2.** Where do a factory's crews keep memory: the main database or a named store? Does a factory home's
  `config.json` bind any store to a member? **Both.** The crews' rows are in `memory.db` (by hand: `semantic_memory`
  18, `episodic_memories` 8, `memory_events` 28); `memory_stores/` holds the core's own member and its backups, and
  `config.json` binds one store to that member. The pack carries both (section 3).
- **P3.** Does a crew made with a carried id read its carried ledger, and does its first ledger write succeed? **Not
  answered yet** (a crossing).
- **P4.** Can a command run by the own gateway's agent read a factory home's `crew-log/`, or does a rule refuse it?
  **Yes, it can**: run from a worker session of the own gateway, exit 0.
- **P5.** Are learned rules in `memory.db`, in `lessons.jsonl`, or in both? **In this home, in neither**: `memory.db`
  has no table for them and there is no `lessons.jsonl` line. The pack still copies `lessons.jsonl` when a home has one.
- **P6.** Does a sandbox home have a core of its own at `<home>-core`, of which version, and does `kirocrew snapshot`
  run against it? **No core of its own**: a sandbox runs on the core of the factory home it was made from, and
  `kirocrew snapshot` runs against the sandbox home with that core.
- **P7.** Does a freshly installed factory home already hold memory of its own, which a `replace` sets aside (ref 6)?
  **Not answered yet** (a crossing).
- **P8.** What does a crew do today when a work item's worktree is not there? **It makes it again**: the crew's agent
  saw the folder was gone, ran `git worktree prune`, `git fetch` and `git worktree add` from the pushed branch, made
  the change, pushed and wrote its ledger, without asking. It said so only in its chat, not on the code host. Step 7's
  rule keeps that and adds the line on the code host.
- **P9.** After Resume on a moved gateway, how long until each crew has a turn (#252)? **5 s** for the one crew of the
  run (Hard stop, then Resume with a person's request waiting).
- **P10.** After normal use, does a factory home hold anything of its own in `crons.json`, `skills/`, `member-records/`,
  `mcp.json`, `template-mcp-additions/`? **Yes**: `skills/` (250 files) and `member-records/` (2 files).
- **P11.** Does a chat file copied to another home open there? **Not answered yet** (a crossing).
- **P12.** Does the core's steer reach a crew's running turn, and how long until the crew reads it during a long action?
  What does `requeued` leave behind on a gateway that is stopped? **It does not reach the running turn**: read 62.9 s
  later, only after the long action and its turn had ended, as the start of the next turn; on a stopped gateway a
  requeued message leaves nothing waiting. This is why the move sends no notice (decision O3 (d)).
- **P13.** Can the pack command, run by the own gateway's agent, read `.vault/` of a factory home, or does the core's
  rule for secret paths refuse it? **Yes, it can**: exit 0 on a home with an empty vault.
- **P14.** Does a freshly installed factory home have a vault before anything was typed? Does a vault copied from macOS
  open on Linux, and does each credential kept by name read its secret there? **Not answered yet** (a crossing).
- **P15.** After a Hard stop, are the ended turn's last ledger entries in the crew log? **Yes, what was written before
  the stop**: the turn's 13 entries in the crew log, one of them a ledger entry, all came before the stop, and none
  after it. What the turn had not written yet is not there. A move "right now" says so (section 5).
- **P16.** Do factory setups keep any credential outside the vault and outside files (the kinds `keychain`, `env`)?
  Those do not travel and become `needs you`. **None in this home**: by hand, its `roles.json` holds 5 credentials,
  all of kind `file`.

## Code references

Read on `origin/beta/v0.2` at `45c9fd5c`. `EE/`, `B/`, `S/` as in "Steps". `C/` is `src/kiro_crew/` of Kiro Crew's core
at its tag `v0.12.1`.

1. `C/snapshot_components.py:147-260`: the ten components. `:172-173`: `memory` is `memory.db`, `memory_index.db`,
   `workspace/memory`, `workspace/knowledge`, `memory_stores`. No component names `crew-log`, `work-ledger`, `apps`,
   `mcp.json`, `sessions` or `.vault`.
2. `C/docs/snapshot-and-restore.md:3-7`: "on this machine or a different one ... to move your setup to a new laptop".
   `:64-66`: "No component carries chat history". `:116`: archives hold memory in clear text.
3. `C/cli_parser_admin.py:34-97`, `:102-138`: the flags of `snapshot` and `restore`. `C/snapshot_components.py:496-503`:
   the home is the one `KIROCREW_HOME` names.
4. `C/snapshot_build.py:472-496`: the manifest: host, user, source home, components; no system, no core version, no
   member id. `:529-537`: the file is owner-only. `C/docs/snapshot-and-restore.md:121-124`: the audit key is left out
   and made again.
5. `C/snapshot.py:1082-1085`: restore refuses a listening gateway unless `--force`; `:1066-1606`: no refusal by version,
   system or host. `C/snapshot_archive.py:1416-1420`: the host's name is only printed.
6. `C/docs/snapshot-and-restore.md:237-241`: replace keeps the prior state in `pre-restore-<time>`.
   `C/snapshot_merge_driver.py:276-278`: replace of `config` installs the source host's paths.
7. `C/snapshot_components.py:133-135`: databases are copied through the SQLite backup call.
8. `C/secrets/vault.py:4-5`: the vault is `.vault/secrets.enc` and `.vault/.vault_key`. `:416`: the key is 32 random
   bytes in that file. `:79`, `:453-455`: an entry is bound to the constant `kiro_crew` and its own name, to nothing of
   the machine. `:372`: `list_names`. `:8-14`: the folder is hidden from an agent's reads. No component holds it (ref
   1).
9. `C/memory_stores.py:1007-1025`: a member id is made from the name. `:1627`: a store's folder is
   `member-<id>-<random>`. `:1642-1646`: the entries in `config.json` that bind it.
10. `C/member_memory_backup.py:506-513`: a member's backup is refused for another store or member.
    `C/cli_commands_memory.py:104-107`, `:870-877`: the export's caps; import refused for a private store.
11. `C/crew_log/store_paths.py:41-80`: `<home>/crew-log/{crews,sessions,members}/<unit>/log.jsonl`, hidden from
    sandboxed processes. `C/crew_log/store_units.py:62-100`: a unit is accepted when its first line's id fits its folder
    name. `:238`: a slot's units are found by that line.
12. `C/crew_log/entry_types_ledgers.py:353-401`: a ledger entry holds `crew_id`, `worktree` ("local only"), `branch`,
    `base_sha`, `pr_number`, `claim_comment_id`.
13. `C/agent_materialization/mcp_sources.py:3-6`, `:363`: `<home>/mcp.json`, and the person's
    `~/.kiro/settings/mcp.json`. `C/security/paths_lists.py:420`: `template-mcp-additions/` holds approved env values
    and headers.
14. `C/learn.py:6`, `:99`: `<home>/lessons.jsonl`.
15. `B/crew_store_records.py:775-811`: the crew id is `c_` and 8 random hex digits, unused in the whole home; the slot
    key is `crew-<id>`.
16. `B/crew_store_log.py:26-43`, `:206-208`: the ledger is read out of the crew log of the crew's slot; the older files
    are carried forward on the first write.
17. `B/ee_config.py:891-908`: `config-state.json`, crew name to id. `:959-965`: a crew is found by that id, else by
    name. `:1525-1542`: an apply makes a crew with a new id. `EE/docs/modules/config.md:590-591`: "crew ids are minted
    per gateway".
18. `B/ee_config.py:1857-1883`: a bundle's crew has no id; the workspace root is written as `~/...`.
19. `B/crew_brief.md:374-379`: the claim comment holds the crew id. `:84-88`, `:103-108`: the ledger must be enough to
    resume cold; a crew reads it first. `:395-416`: a claim is taken over after 48 hours, and never while its merge
    request is open.
20. `EE/install.sh:2681-2745`: `install.sh factory config`. `:3102-3182`, `:3219`: the upgrade's Stop, its wait every 10
    seconds, the limit of 1800 seconds, and its own mark.
21. `B/ee_gateway.py:391-399`, `:475-507`: `finishing`, Stop, Hard stop, Resume. `:425-441`: Hard stop calls the core's
    `stop_slot_turn` in the same process. `B/crew_runtime.py:1691-1706`: Resume wakes every live crew.
22. `S/gateways.md:73-86`: the quiet check. `:161-165`: what travels today and what does not.
23. `B/ee_creds.py:110-131`: the radar's folder outside the home is named from the home's path.
24. `docs/designs/gateway-stop.md:355-356`: #252.
25. `B/crew_store_ledger.py:370-403`: a ledger write needs the crew's live session.
26. The owner's factory gateway, read on 2026-11-21 without changing it: `memory.db` 42 MB, `crew-log/` 86 MB, worktrees
    19 GB, agent sessions 469 MB; 7 issues in progress, 6 open crew merge requests.
27. `C/dashboard/chat_delivery.py:410-430`: `steer_into_running_turn` puts a message into a slot's running turn;
    `:524-542`: an app may be named as the sender. `:53-55`: it answers `steered`, `requeued` or `unavailable`. No file
    under `B/` calls it.
28. `B/ee_config.py:1795-1808`: with `include_human` the person's credential keeps its kind and name in a bundle; a
    `file` kind travels with its value, any other kind as a reference.
