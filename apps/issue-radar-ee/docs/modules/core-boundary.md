# Core boundary

Where `issue-radar-ee` depends on the Kiro Crew core and what that costs.

## Parts of Issue Radar that live in the core

Upstream state as of `main` `2e648a709` (2026-10-22):
- crew MCP tools `issue_radar_crew_read`, `issue_radar_crew_record`, `issue_radar_record_investigation` live in the core MCP server `kirocrew-core` (`mcp_core_parts/radar_crew.py`) and call `/api/apps/issue-radar/...`;
- the list of app routes an agent may call with the internal secret is a fixed list in the core (`dashboard/server_internal_paths.py`);
- Crew Log record types and projections for the radar are declared in the core; an app cannot add its own type;
- the backend imports about 50 internal core modules (`chat_runner`, `session_control`, `crew_log`, `autonudge`, `security` and others). `chat_runner.py` had 220 commits in the 30 days before 2026-10-22;
- the frontend imports dashboard internals, not only `@kirocrew/app-sdk` (see `ui.md`);
- `github_runner.py` and `source_providers` are shared with the core.
- #150: the brief check and the watchdog read the core's transcript rows
  (`slot.messages`): each row's `role`, `ts` and `meta.kind`/`meta.notice`, the
  `compaction` and `session_reload` notice kinds, and the ❌/⚠/⏸ first character of
  a failed or waiting compaction notice (`crew_runtime_prompt._context_floor`). If
  the core renames a kind, a compaction is missed, and only the off-the-books flag
  (3 unrecorded turns) still resends the brief; if it rewords a failure notice,
  each one costs a brief resend.
- #51: the crew list and crew page read the core's approval hold off the crew's
  loop (`AutoNudgeService.get_by_slot(...).approval_stalled`, with `active`), and
  the crew page's Resume (`POST /crew/approval/release`) ends it with
  `AutoNudgeService.release_approval_hold(slot_key, why=...)`, after giving the
  crew its auto-approve grant back. If the core renames the field, a parked crew
  shows as idle again; if it drops the call, Resume answers `released: false`.

## Core patches

None is left (#644): `core-patches/` holds only `core-versions`. The ones it held:

**0001 — crew tools can target a forked app** — removed with the move to v0.13.1 (#455). v0.13 took Issue Radar's agent tools out of the core MCP server `kirocrew-core` and into the app's own `agentTools` (upstream #33156), so the code the patch changed is gone and the patch no longer applies. The core reads `agentTools` only from a built-in app's manifest, so `issue-radar-ee` declares none (its `app.json` drops upstream's block, and `backend/agent_tools.py` stays in the tree unregistered); its crews read and write the ledger with `app_request` where the core has it, else with `ee-crew` ("`ee-crew`" below).

**"Human answered" Crew Log entry** (was 0002) — dropped on 2026-11-07. Upstream merged our PR #21541, which keeps human answers in the app's own `crew_answer_store`.

**0002 — a user app that shadows a built-in name runs its own code** (3 files, +70/−4, on `main` `bab2387339`). Found in the 2026-11-07 local check of installing as `issue-radar`: registration of the built-in stood down, but `shipped_builtin_app_root` still returned the wheel package, so the user app's manifest hooks were imported from the built-in's code. The patch drops the shipped root when the active record is not builtin-owned (`src/kiro_crew/apps/execution.py`, test in `test/test_builtin_adoption_release.py`). Needed only for the install-as-`issue-radar` mode; not run live. v0.14.0 does not have the fix (no `_shadowed_by_user_install` in `execution.py`). Removed with #644: nothing applied it, and a published sample that patches its core is hard to defend in a security review. That mode therefore runs the built-in's hooks on a core without the upstream fix.

**Credential redaction (v0.13).** v0.13 turns the core's credential redaction off by default for views only the owner sees; channel posts and requests that are not the owner's are always redacted. The factory does not change this setting (#455). EE's own `_redact` (crew inbox, investigations) masks a token in the real format whatever the core's setting.

## Patching the core at app install time (checked in code, rejected)

- The crew tools run in the separate `kirocrew-core` MCP process, so app code in the gateway process cannot patch them in memory. Only rewriting installed Kiro Crew files on disk would work; auto-update erases that, and it is the code substitution that self-protection and admission policy guard against.
- The internal-secret path list is built once when `token_auth_middleware` is created at gateway start; app hooks likely run later (order not fully checked).
- The core has an "edition" extension point (entry point `kirocrew.plugins`, `docs/system-specs/modules/platform-context.md`): `contribute_routes` and `mixed_internal_api_paths` can add routes and internal-secret paths. It cannot add tools to `kirocrew-core`, it is a companion package that goes through admission policy rather than an app, and only one such companion can run on a machine.

## Version pinning

Checked on stable `v0.9.0` (2026-10-15, 1086 commits behind the first fork's base):
- the fork does not import there: it calls `kiro_crew._facade_mirror`, `session_control.arm_model_switch_reset`, `github_runner.apply_session_bus_address`, which 0.9.0 does not have;
- the core patches do not apply: `dashboard/server_internal_paths.py` does not exist in 0.9.0;
- porting EE changes onto 0.9.0's Issue Radar: half the files applied. Between 0.9.0 and `main` of 2026-10-22 Issue Radar changed in 52 files (+17 945/−12 967); `crew_store_records`, `crew_store_ledger`, `crew_runtime_session`, `crew_runtime_supervision` did not exist yet, and 6 more files conflicted.

So one fork does not run across stable versions; it is taken from one core version and lives on it. Breakage at the core seam on an update shows up in the tests immediately (backend run ~40 s on 6 cores).

Upstream PRs we carry: #22123 (signal wake, see `wake.md`) is carried in our code and not merged upstream; #21541 is merged.

## v0.1 design

Built. Issue #33. Plan: `docs/design/v0.1.md`, decision 9. T12: the patch for
`v0.12.0` (removed with #644) and `install.sh core-patch apply|status|revert`.
T13: `CORE` and `backend/core_compat.py`. T20: `ee-crew` (`ee_crew_inbox.py`).

### What the patch is

Not 0001 or 0002. The v0.1 patch is KiroCrew#17015 (app agent routes: `agentRoutes`
in `app.json`, the `app_request` tool, the `X-Session-Key` check in `token_auth`),
commit `b72712ae57`, backported onto the target release. With it the app needs no
other core change: crews reach `issue-radar-ee` through `app_request`
(`docs/dev-and-test.md`). 0002 was removed with #644; 0001 with v0.13.1 (#455).

The PR changes 17 files, among them `src/kiro_crew/apps/manifest.py`,
`route_registry.py`, `hooks_integration.py`, `discovery.py`,
`dashboard/token_auth.py`, `dashboard/server.py`,
`dashboard/server_runtime/middleware_chain.py`, `mcp_core.py`,
`mcp_core_parts/gateway.py`, `mcp_tools/apps.py`, `constants.py`, `validation.py`,
`validation_parts/app_schemas.py` and `data/mcp_tool_titles.json`. The docs files of
the PR are not part of the shipped patch.

### Target core

The supported Kiro Crew release: `v0.14.0`, tag commit `648afb5417` of 2026-11-30
(`CORE`, #587). Before it EE ran on `v0.13.1` (2026-11-22, `e9178c0de9`, #455),
`v0.12.1` (2026-11-10, `8591f3dedf`) and `v0.12.0` (2026-11-05, `f315771db6`). None of
them contains #17015 (`agentRoutes` is unknown to the manifest), and the PR is still open.

There was a core patch for `v0.12.0` only (below); #644 removed it. It did not apply to
`v0.12.1`, `v0.13.1` or `v0.14.0`, and none was made for them: since T20 nothing needs the
patch, and the desktop app cannot take one. So the release for `v0.14.0` ships no patch;
`install.sh core-patch status` reads `other-core` there and crews use `ee-crew` ("Without
the core patch" below).

Stock install on a clean machine, from the Kiro Crew README:

```bash
curl -fsSL https://download.crew.kiro.dev/cli.sh | sh
```

The script installs the signed release wheel (`kirocrew-0.12.0-py3-none-any.whl` is
one of the release's assets) into `pipx` if it is there, otherwise into a managed
venv `~/.kiro/crew-venv` (override `KIROCREW_VENV`) and links
`~/.local/bin/kirocrew` to it. On a managed venv, `kirocrew update` builds a new
`crew-venv-<version>` and switches the `crew-venv-current` link to it, so an update
always leaves the patch behind.

The release's
desktop packages (`.dmg`, `.deb`, `.rpm`, AppImage, Windows installer) carry their
own backend inside the package; they are supported without the patch (T20,
"Without the core patch" below).

### Layout

The layout `install.sh core-patch` and `tools/stock-core.sh` read, if a patch is ever added
again (none is now, #644):

```
core-patches/kc<version>/
  0001-app-agent-routes.patch   paths relative to site-packages: kiro_crew/...
  manifest.json
```

```json
{"core_version": "0.12.0",
 "source": "kirodotdev/KiroCrew v0.12.0 (f315771db6) + #17015 (b72712ae57) backported",
 "files": {"kiro_crew/apps/route_registry.py": {"before": "<sha256>", "after": "<sha256>"}}}
```

`before` and `after` are the hashes of every touched file before and after the
patch. `before` is taken from the release wheel, so a different build of the same
version is caught.

### `install.sh core-patch`

- Finds the core: resolves `~/.local/bin/kirocrew` (or `kirocrew` on `PATH`) to its
  venv, takes that venv's Python, and reads `kiro_crew.__version__` and the package
  directory from it.
- `apply`: picks `core-patches/kc<version>/` and refuses if there is none. Checks
  every `before` hash and refuses before touching anything if one differs. Copies
  the files to `~/.issue-radar-ee/core-backup/<version>@<cksum of the core path>/` with their hashes
  (one per core path, so removing one core never removes another core's backup; a
  `<version>/` backup of an earlier release is still read for a core without its own). Runs
  `patch -p0 --forward --batch --dry-run`, then the real `patch`, from the
  directory that contains `kiro_crew/`. Checks every `after` hash. Removes the
  touched modules' `__pycache__` entries. Prints "restart the gateway".
- `status`: `applied` (all `after` hashes match), `absent` (all `before` match),
  `mixed` (anything else; lists the files), `other-core` (no patch for this
  version), `not-needed` (the core already knows `agentRoutes`).
- `revert`: restores every file from the backup once the backup itself has the
  stock hashes (whatever the current files are: patched, half patched, cut
  short), otherwise refuses and changes nothing; then checks the `before` hashes.

After `kirocrew update` the patch is gone. At its next start the gateway has no
app agent routes, so crews switch to the `ee-crew` command and keep their ledger
("Without the core patch" below). `GET /setup/check` then reads `core_patch:
other-core` (or `absent`), `crew_channel: ee-crew` and `mode: cli`; until that
restart it reads `restart-pending`.

### Release core (T13)

"Version pinning" above says one fork runs on one core version. Checked on
`v0.12.0`, that no longer holds for this fork: one branch runs on both the
development core and `v0.12.0` plus its patch (and, since N1, on `v0.12.1` with no patch).

Our code follows upstream `main` (`UPSTREAM` = `52d6e05`, 2026-11-07). `v0.12.0`
(`f315771db6`) sits on a release branch cut from `main` at `03dc8a162e`
(2026-11-04); its 9 own commits touch no Issue Radar file, so its built-in Issue
Radar is the 11-04 one. Syncing our shared files to the tag with `sync-upstream.sh`
was tried and dropped: it reverts 65 files (-3101 lines), among them GitLab crews
(#19820), the needs-human resume (#21541, `crew_answer_store.py`) and the
sub-agent trust revocation fix (#30864). Our app code ships in the bundle, so it
does not need the release's Issue Radar, only the core modules it imports.

What our code needs that `v0.12.0` lacks, and how each is handled:

| Needed | From | On `v0.12.0` |
|---|---|---|
| app agent routes (`agentRoutes`, `app_request`) | #17015 | the T12 patch, removed with #644 |
| `dashboard.chat_utils_slots.revoke_slot_trust` | #30864 | `core_compat.revoke_slot_trust`: the same steps (slot flag, slots on the same session, the session's cached `approval_policy`) with `effective_session_key` and `set_approval_policy`, which `v0.12.0` has; an error is logged if the policy cannot be cleared. On `main`, `set_approval_policy` also stamps a revocation time that closes a race with a sub-agent starting at that moment; `v0.12.0`'s core lacks that on all its own revoke paths too |
| `dashboard.gateway_notice.GATEWAY_NOTICE_CREW_TURN_NO_PERMIT` | #26497 | `core_compat.crew_turn_no_permit_meta`: the "no permit" card is still written, without the notice meta, so it shows in English |
| `dashboard.chat_api.turn_stop.stop_slot_turn` (the chat's Stop button) | | `core_compat.stop_slot_turn` and `has_stop_slot_turn` (Hard stop, #166): on a core without it Hard stop is a plain Stop, answers `hard_done: false`, and `GET /gateway` says `hard_stop: false`, so the page hides the button. The crews' sub-agents are cancelled through `state.subagents.cancel_for_parent` (`core_compat.cancel_subagents`) |
| core crew MCP tools pointed at `issue-radar-ee` | patch 0001 | not needed: EE crews use `app_request`. The 4 tests that drive those core tools are skipped when the core maps them to `issue-radar` |

`v0.12.1` (N1), `v0.13.1` and `v0.14.0` have `revoke_slot_trust` and the notice itself, so
`core_compat` calls the core's own there; its fallbacks serve `v0.12.0` only. The oldest
supported core is `v0.14.0`, the `CORE` release (with the other tags of its commit,
`core-patches/core-versions`), #468: the crews' code imports `kiro_crew.apps.worker_auto_approve`,
which no `v0.12` core has, so `install.sh --any-core` no longer gets this build running on
`v0.12.0` or `v0.12.1`. The fallbacks stay until a change of their own removes them.
Of the table above, `v0.14.0` lacks just the app agent routes, and crews use `ee-crew`. This
build is tested on `v0.14.0` only (#587); whether it still runs on `v0.13.1` was not checked.

`CORE` names the supported release; `tools/stock-core.sh` builds a test core for it
(`docs/dev-and-test.md`). A static check of every `from kiro_crew... import` in
`src/`, `app/`, `bin/`, `tools/` and `tests/` against a `v0.12.0` venv found only the
two functions above.

When #17015 ships in a public release, that release needs no patch.

## Without the core patch (T20)

Most users run the Kiro Crew desktop app. Its core is a relocatable Python with
`kiro_crew` in `<app>/Contents/Resources/backend-dist/kirocrew-backend` (macOS;
`resources/backend-dist/kirocrew-backend` in the Linux packages), inside an app
that is signed, notarized and replaced by its own updates. It cannot be patched,
and must not be. So the app runs on a core without app agent routes too.

### What the patch changes, and who can do it instead

The patch was #17015 and nothing else (15 files, removed with #644). It added
`agentRoutes` to the manifest, the `app_request` tool in `kirocrew-core`, and the
agent-route arm of `token_auth` and `RouteRegistry.dispatch`. The app uses it for
exactly one thing: a crew session calling `GET /crew`, `PUT /crew/work` and
`PUT /investigation` with the session it is for.

| Patch part | Can the app do it? |
|---|---|
| `agentRoutes` in the manifest, its validation and signing | not needed: the app keeps the field; v0.12.0 keeps unknown fields in `extra` |
| `app_request` in `kirocrew-core` | no: the MCP server is the core's, in another process. Replaced by the `ee-crew` command (below) |
| `token_auth`: internal secret plus `X-Session-Key` admitted on declared routes | no: the middleware is built at gateway start. Not needed: `ee-crew` never goes through HTTP |
| `RouteRegistry.dispatch`: refuse undeclared routes, set `kirocrew_agent_session` | done by the app: the inbox serves only the three routes, and sets the same request keys |
| an installed app's own MCP server (`mcpServers`, in v0.12.0) | checked and not used: on a default install the core hands the caller's session only to its own servers (`kirocrew.caller` comes from the MCP gateway, off by default; the signed session token rides only the control-plane servers), so the server could not tell which crew calls |

Nothing else the app needs is missing in v0.12.0 (`core_compat`, "Release core").

### `ee-crew`

- One more name of the shim launcher (`~/.issue-radar-ee/bin/ee-crew`, first on
  every crew's `PATH`): `ee-crew read`, `ee-crew record` and
  `ee-crew investigation`, the JSON body on stdin or as one argument.
- WHICH crew: the working directory, by the shims' own rule (`identities.md`,
  "Shims": the crew's session folder `.../dashboard_crew-<id>` or
  `<crew workspace>/<crew id>/...`). Elsewhere it is refused before anything is
  written. No argument or variable names a crew.
- The request goes to `<EE home>/crew-inbox/<crew id>/<32 hex>.req` (folders 0700,
  files 0600, written to a temporary name and renamed). The gateway's loop
  (`ee_crew_inbox`, every 0.25 s) reads each request once (no link followed, this
  user's regular file, at most 256 KB, younger than 130 s), finds the crew by
  the folder name in the connected repositories, and runs the route handler the app
  registered, with `X-Session-Key` = the crew's slot key, `internal_auth`, and
  `kirocrew_agent_session`, as the automation role. Every check of the agent path
  (the crew's identity, the gateway's switches, scope triage, the store) is the handler's own.
- The body and the answer are scrubbed as `app_request` scrubs them (hidden
  characters, credential material) and the answer is capped at 60 000 characters.
- `ee-crew` waits up to 120 s for `<id>.resp` (read without following a link, at
  most about 480 KB). If the gateway never took the request it says so (safe to retry);
  if it took it and did not answer, the outcome is unknown and the crew reads the
  ledger again. As with `app_request`, an answer over 60 000 characters comes back
  cut (`truncated`), and `ee-crew read` sends no query string.
- The crew brief's ledger-tools section names `ee-crew` instead of `app_request`
  on such a core (`crew_brief_ee_crew.md`); the gateway decides once at start. The
  brief's presence check keys on that section's heading, so a crew session that
  carries the other variant (the core changed since) gets the current brief again.
- The gateway takes a request by renaming it to `.taken` before reading it, so a
  request is either the gateway's or still its client's: a client that gives up
  takes its request back (safe to retry) or finds it taken (outcome unknown).
  Up to 8 requests run at once; one that runs over 100 s is answered "outcome
  unknown"; files older than 130 s are removed.
- `GET /setup/check` reports `core.crew_channel` (`app_request` or `ee-crew`) and
  `crew_channel_missing` when `ee-crew` cannot work (shims not installed, inbox
  not running). `agent_routes_missing` is no longer reported.
- Outside a crew's folder the command has one use, for the Investigate chat
  ("The Investigate chat", below).

Trust, compared with the patch. With `app_request` the core names the calling
session; an agent cannot choose it, and a sub-agent is refused (it would act as
its parent). With `ee-crew` the folder is the crew's identity, the same evidence
the shims use for a crew's forge token, and that is weaker in three ways:

- any agent session of the gateway, not only the crew, can act as crew `<id>` by
  running `ee-crew` in a folder named `.../kirocrew-workspace/dashboard_crew-<id>`:
  the shims' rule matches that name anywhere in the path, so the agent can make one
  (`mkdir -p /tmp/kirocrew-workspace/dashboard_crew-<id>`). The same folder already
  hands that agent crew `<id>`'s forge token through the git and glab shims, which
  is the larger power; pinning the rule to the core's real session folder is a
  follow-up for all shims;
- a crew's sub-agent working in the crew's folder writes the crew's ledger;
- a process of the same OS user can write a request file into any crew's inbox.

What stays the same: only the three routes are reachable, the call runs as the
automation role (never the operator), and the handler's own checks apply (the
gateway's switches, scope triage, a body that names another crew is refused). With the patch,
too, the session key is the caller's own claim on TCP loopback (#17015's dispatch
docstring); only the core's MCP process holding the internal secret keeps other
processes out. A merge still needs a person's approval either way: the ledger
cannot merge.

### The Investigate chat: `ee-crew investigation` outside a crew (INV-012)

"Investigate" on an issue opens an ordinary chat, not a crew. Upstream's prompt
told it to record its verdict with the core's `issue_radar_record_investigation`
tool. On a stock release that tool is the built-in radar's: it is offered only
while the built-in app is enabled (off by default) and writes to the built-in's
route, so the findings never reached this app. The chat now runs the app's own
command, on every core:

```
ee-crew investigation <<'EE_FINDINGS'
{"owner":…,"repo":…,"provider":…,"host":…,"kind":"issue","number":12,"ticket":"<32 hex>",
 "status":"resolved","verdict":…,"root_cause":…,"suggested_labels":[…],"next_action":…,"summary":…}
EE_FINDINGS
```

- Outside a crew's folder `ee-crew` takes only `investigation` (in an agent
  session or a terminal; a step's folder and a call marked as automation are refused). The request goes to
  `<EE home>/crew-inbox/chat/`, served by the same loop with the same limits. The
  loop runs on every core for this folder; crews' folders are served only on a
  core without app agent routes, as before.
- What authorises the write is a **ticket**. The page makes 16 random bytes when
  the person presses Investigate, puts them into the chat's prompt, and sends
  them with its own `PUT /investigation` that links the session. The gateway
  keeps the ticket (its SHA-256, in `<EE home>/investigation-tickets.json`, 0600,
  the newest 500) only from a request that passed the owner check; a request of
  an agent, a crew or the inbox sets none. A resume sends no ticket and keeps the
  one in force; "Start over" sends a new one, which ends the earlier chat's.
- A request is taken only for the item whose ticket it carries (provider, host,
  owner, repository, kind, number). So a chat stores findings for the issue it
  was opened for and no other, and nothing can be stored for an item the person
  never investigated from the page. The repository must be connected (the
  route's own check).
- What is written: the findings (`verdict` up to 500 characters, `root_cause` and
  `summary` up to 20 000, `next_action` up to 5 000, at most 20 `suggested_labels`
  of at most 100 characters) and the status (`resolved` or `investigating`, never
  `archived`), through the route's own handler and store. Any other field is
  refused, so the session link (`slot_key`, `folder_id`) cannot be changed. The
  body is scrubbed like every inbox request. The answer has the stored findings
  and not the session link.
- Labels are suggestions in the record. Nothing is applied to a code host: this
  path makes no call to one, reads no credential, and reaches no gate, switch or
  setting.
- When it does not work, nothing is promised. The command prints `OK` only for
  the app's own answer to a stored record; every refusal of the ticket path ends
  with "The findings were NOT stored."; the prompt tells the chat to say "The
  findings were not stored" unless it saw `OK` (a missing command included: the
  shims are not installed), and to say that it is not known when the command
  reports an unknown outcome (the gateway took the request and did not answer
  in time).
- The command goes to the chat folder whenever the body has a `ticket`, also in
  a crew's folder (a chat opened on a crew's worktree); a crew's own record has
  none. Owner and repository are compared exactly as the page sent them.
- Known limits: two Investigate clicks on one issue at the same moment can leave
  the record linked to one chat and the ticket with the other (that chat is told
  "not stored"); when the page's request that links the session fails, the
  ticket is not set and the chat cannot store (it says so). On a core with app
  agent routes a failed start of the inbox is only in the gateway log.

The ticket binds a chat to its issue. It is not a secret from other processes of
the same OS user: it is in the chat's transcript, and such a process can write
the inbox and the ticket file, as it can every local record of the app. A crew
can already write any item's investigation record through its own
`ee-crew investigation` (the handler's internal-caller leg); the chat's path is
narrower than that.

Not tried on a running gateway.

### install.sh

`install.sh` finds the core through `KIROCREW_CORE`, `~/.local/bin/kirocrew` (the
desktop app links its launcher there at first start), `PATH`, then
`/Applications`, `~/Applications` and `/opt/KiroCrew`. A desktop core reads
`not-patchable`: `core-patch apply` refuses, `revert` has nothing to do, and
`all` skips the patch. `all` also skips it on a venv core this user cannot write
or without the `patch` program; on a writable stock venv it still applies it, as
before. `app` and `all` refuse a core of another version than the zip's (the first
line of `core-patches/core-versions`; in a zip without that file, its one
`core-patches/kc<version>`): the app imports the core's own modules. `--any-core`
installs it anyway, with a warning; on a core older than `v0.13.1` the app then fails to
import (above, #468).

Checked on the official `KiroCrew-0.12.0-arm64-mac.zip` (Developer ID, notarized)
in an empty HOME: `install.sh all`, the setup check green, and one stand issue
from report to merge (T20 report). The Electron window itself was not run; its
gateway was started the way the app starts it (`gateway-supervisor.js`). Not
checked: the Linux desktop packages and Windows (`install.sh` is bash).
