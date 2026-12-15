# Issue Radar EE with a GitLab behind single sign-on, through a local sign-in proxy

Short design (T3: the factory's tier for a behaviour change, which a person decides in a
design). Part of #15. Feature branch: `feature/sso-proxy`. The amendment for a GitLab that takes git over SSH only is part of #28 (feature branch
`feature/git-ssh`). Both are built; this text was rewritten in the shape of a design (#247) with no
decision changed. The numbers in brackets, [1] and so on, are the facts under "Code references".

## Summary

The person's company puts its GitLab behind single sign-on: every request gets the company's
sign-in page until the caller has signed in, so a token alone does not get through. The person
already runs a local sign-in proxy for their own work. With this design Issue Radar EE (EE, the
app that runs the factory's agents) uses that proxy too:

1. The person adds one line to the GitLab's entry in EE's settings: `via:
   http://127.0.0.1:<port>`, the address of their local sign-in proxy.
2. From then on every call EE makes to that GitLab, and every call EE lets one of its agents
   make, goes to the proxy instead of `https://<host>`, still with the token of whoever the call
   is for.
3. When the person's sign-in expires, EE says so in one sentence and shows one line in its list of
   what waits for the person; the person signs in again and the next run works.

The person ends up with the factory working against their company's GitLab, each agent still on
an account of its own, and nothing read from their own `glab` or git settings. A GitLab without the
line works exactly as before.

An amendment covers a GitLab that refuses git over HTTPS: the line `git_ssh: user@host[:port]`
sends that GitLab's git over SSH under the person's own key, while the API calls keep each
account's token.

## Motivation

What is there today, before this design:

- **The Issue Radar that ships inside Kiro Crew works against such a GitLab with nothing set up.**
  It reaches GitLab only through `glab`, as the person, and `glab` reads the person's own config
  file, where the person's "reach this host through my local proxy" lines live [K1-K4].
- **EE cannot.** EE gives each of its agents an account of its own, so that no agent ever acts as
  the person. It gives `glab` a config folder of its own with no login in it, and that account's
  token in the environment [1]; its agents push over https with their own token from EE's own
  helper; and EE makes direct API calls of its own (14 places, "Two scopes" below). All of them go
  to `https://<host>`, which answers with the sign-in page.
- **What the person sees:** every call fails, and the message is `glab returned unexpected
  output` [2], which says nothing about the sign-in.
- **The obvious fix is the wrong one.** Pointing EE at the person's own `glab` config or git would
  make every agent act as the person.

## Goals

- A GitLab entry in EE can name a local sign-in proxy; every call EE makes, or lets an agent make,
  for that GitLab goes through it, with the token of the account the call is for.
- A GitLab without the setting behaves exactly as today, byte for byte in what is sent where.
- An account's token goes to its GitLab's host or to that GitLab's own proxy address, and to
  nothing else.
- An expired sign-in is said in one sentence, once, where the person looks, and nothing is retried
  in a loop.
- The amendment: a GitLab that refuses git over HTTPS works with git over SSH under the person's
  key.

## Non-goals

- GitHub, and GitHub Enterprise behind single sign-on.
- Reading the proxy's address from the person's `glab` config (decision 5).
- Telling the real proxy from another program listening on its port: EE cannot (Security
  considerations).
- Separate addresses for the API and git through the proxy (decision 2).

## Terms

| Term | Meaning |
|---|---|
| **GitLab behind single sign-on** | A GitLab whose web address answers every request with the company's sign-in page until the caller has signed in. A token alone does not get through |
| **Local sign-in proxy** | A program the person runs on their own machine. It listens on the loopback address (`127.0.0.1`), adds the person's sign-in to each request and passes it on to the GitLab. With it, a token works again |
| **Loopback** | The address a machine uses to talk to itself: `127.0.0.1`, `::1`, `localhost`. Nothing outside the machine can reach it; every program and user on the machine can |
| **Forge** | A code host EE talks to, here one GitLab: an entry in EE's role store with its kind and host |
| **Crew** | An agent session EE starts to work one issue: it clones, pushes and opens a merge request |
| **Role** | Who an action is done for: the person, `automation`, each crew, `triager`, `merger`. In EE each role has its own account and token |
| **Binding** | A repository connected to EE on one forge, with the roles that act on it |
| **Step** (of EE) | A stored command EE runs on a schedule for a binding, the merger's run for example; the **step runner** starts it. "Step 1" to "step 7" under Steps are the build steps of this design, a different thing |
| **Gate path** | A path of the repository (`gate_paths` in `factory.yml`) whose changes the merger merges only after a person's approval |
| **Forge gate** | EE's check of the code host's own protection of the default branch (`forge_gate`), for example that nobody may push to it directly |
| **Host binding** | EE's rule that a role's token is sent only to the forge host it was stored for, and to nothing else |
| **The setting** | The optional block of a forge, called `via`, that names the local sign-in proxy |
| **Stock** | The Issue Radar that ships inside Kiro Crew 0.12.1, read in an installed copy (`kiro_crew/apps/builtins/issue_radar/backend/`); `K/` is that folder |
| **Shim** | EE's wrapper around `glab` and `git` that a crew's commands go through; it picks the role's token and refuses what the role may not do |
| **Guard** | The shim's check, in the amendment, that lets a crew's SSH git reach only the projects of its own bindings |
| **Session map** | The core's list of the gateway's chats (`session_map.json`), by chat id: a slot `crew-<id>` is that crew's chat, any other slot is a person's chat, and an id it does not list (a subagent's) is neither (EE `identities.md`, "A chat that is not a crew's acts as the person") |
| **Needs-you list** | EE's list of what waits for the person; a "stopped" row there means a repository's work cannot go on until the person acts |
| **`api_base` and `git_base`** | The one helper that turns a forge into an address: without `via`, `https://<host>/api/v4` and `https://<host>`; with it, the proxy's address [3] |
| **`sign_in_required`** | The one code EE reports when the proxy answers with the sign-in page instead of GitLab's answer [3] |
| **`git_ssh`** | The amendment's optional line of a forge, `user@host[:port]`: the SSH address that forge's git goes to |

Paths: `B/` is `apps/issue-radar-ee/src/kirocrew_ee/issue_radar/backend/`.

## Design

### 1. Where a call goes, before and after

Without the setting, every call goes to `https://<host>` and gets the sign-in page. With it, the
same calls, with the same role tokens, go to the proxy on the person's machine, which adds the
person's sign-in and passes them on.

```mermaid
flowchart LR
  subgraph Before["Before: no via"]
    E1["EE and its crews (role tokens)"] -- "https://host" --> SSO1["single sign-on"] -- "sign-in page" --> E1
  end
  subgraph After["After: via set on the forge"]
    E2["EE and its crews (role tokens)"] -- "http://127.0.0.1:port" --> P["local sign-in proxy (the person's sign-in)"] --> G["GitLab"]
  end
```

### 2. What stock does, and what EE can reuse

- **Stock reaches GitLab through `glab` only, as the person; it makes no direct API calls.** Every
  GitLab call is `glab api <path>` in a child process [K1]; the only `urllib` use is to parse
  addresses [K2]. The child gets a small environment with `GLAB_CONFIG_DIR` and the proxy and
  certificate variables [K3]; `GITLAB_HOST` is pinned and `GITLAB_TOKEN` is removed for any host
  but gitlab.com [K4]. So `glab` reads the person's own config file and stored login.
- **Crews and git in stock:** a crew is an agent session of the person; the crew brief tells it
  plain `git worktree add` and `git push` [K5]. Git uses the person's own remote and identity.
- **EE can reuse the mechanism:** `glab` can be sent through another API address
  (`GITLAB_API_HOST`, `API_PROTOCOL`); EE sets those two itself, and no `glab` change is needed.
- **EE cannot reuse the person's config or git:** both hold the person's login, and a crew pushing
  over the person's ssh key pushes as the person.

### 3. The setting

One optional block per forge, in the role store and in the config file:

    forges:
      gl:
        kind: gitlab
        host: gitlab.example.com
        via: http://127.0.0.1:9000      # the local sign-in proxy; absent = today's behaviour

- Off unless written. GitLab only.
- **Loopback only:** the address must be `127.0.0.1`, `::1` or `localhost`, with a port; `http` or
  `https`. Anything else is refused when it is written (the setup route [4], the role store's own
  check, `ee-config apply` [5]) and **again each time it is used** [3].
- `api_base(forge)` and `git_base(forge)` are the only place that turns a forge into an address [3].

### 4. A call through the proxy, in order

For each call EE makes for a forge, or lets a crew make:

1. EE reads the forge from the store, never from the caller's environment.
2. It checks `via` again: an address that is not loopback refuses the call; it never falls back to
   `https://<host>` with the token.
3. It builds the address with `api_base` or `git_base`.
4. It sends the call with that role's own token, follows no redirect and uses no outbound web proxy.
5. It reads the answer: a web page where data was expected, or a redirect to another host, is
   `sign_in_required` (section 7).

```mermaid
sequenceDiagram
  participant C as A crew or EE
  participant S as EE (store, shim, helper)
  participant P as Local sign-in proxy
  participant G as GitLab
  C->>S: glab, git or an API call for the forge
  S->>S: via from the store, loopback checked again
  S->>P: the call, with the role's token, no redirects
  P->>G: the call, with the person's sign-in added
  G-->>P: GitLab's answer
  P-->>S: the answer
  S-->>C: the answer, or sign_in_required
```

### 5. Every path that must honour it

| # | Path | Today | With the setting | Where |
|---|---|---|---|---|
| 1 | EE's own `glab` calls (lists, verify, the default branch's head, logins) | `GITLAB_HOST`, the role's token, EE's own config folder | plus `GITLAB_API_HOST` and `API_PROTOCOL` from `via` | [1] |
| 2 | The step checkout | clones `https://<host>/<project>.git`; the token helper is bound to `https://<host>` only; no redirects; no global git config | clones from `git_base`; the helper is bound to that full address, port included. Git is allowed `https` only today (`GIT_ALLOW_PROTOCOL`): `http` is added for a checkout of a forge whose `via` is `http`, and for no other | [6] |
| 3 | A step's API address in its environment | `IR_EE_API_URL=https://<host>/api/v4` | `api_base` | [7] |
| 4 | The merger step's `--url` | `https://<host>` | `git_base` (the merger already accepts http to loopback [8]). The stored step never changes: it keeps `--url https://<host>`. The forge record is the only place that holds the proxy address. When the step runner starts a step of a forge that has `via`, it replaces an argument that is exactly `https://<host>` with `git_base`, the same way and in the same place it builds the step's API address (path 3). Setting or removing `via` therefore takes effect at the step's next run, with nothing to rewrite | [9], [10] |
| 5 | A crew's `glab` | the shim removes `GITLAB_API_HOST` and its kin from an agent's environment | still removed; then set by the shim **from the store**, never from the agent | [11] |
| 6 | A crew's git | EE's credential helper answers only for a forge host in the store; `norm_host` drops the port | a crew's `https://<host>/` remote is rewritten to `git_base`; the helper answers for that full address; the shim adds `http.followRedirects=false` for that forge, which it does not set today | [12] |
| 7 | The design chat's clone and push | `remote_url` | the same helper and the same `http` rule as path 2 | [13] |
| 8 | EE's direct API calls | `https://<host>/api/v4/...` with `urllib`, no redirects | `api_base` | section 6, [14] |

**The merger step's run with `via`** (path 4), in order:

1. The stored step keeps `--url https://<host>`; it is never rewritten when `via` is set or removed.
2. The step runner starts the step and reads the forge record, the only place that holds `via` [9].
3. It replaces an argument that is exactly `https://<host>` with `git_base`; an argument that only
   contains the host stays as it is [10].
4. It adds `--direct` after the merger's file, so the merger uses no outbound web proxy for the
   proxy's address [10], [23].
5. The merger runs against the proxy with its own token; at the next run without `via` it gets
   `https://<host>` again.

**Links stay right.** The merger takes the links in its comments from the forge's own answers
(`web_url` [15]), not from `--url`, so they keep naming the real GitLab.

### 6. Two scopes

EE makes direct GitLab API calls in 14 places:

| Where | What it is for | On the path "issue → crew → merge request → merger"? |
|---|---|---|
| the person's login read when merging is turned on [16] | the merger must not be the person | **Yes**: without it merging cannot be turned on from the page |
| the API address a step finds in its environment [7] | a step that reads it | **Yes** for a step that reads it; the factory's merger takes `--url` instead |
| when a token expires [17] | the set-up check | No. Left out, the set-up check shows no expiry date, so nobody is warned before a token runs out |
| which account a stored token is, where it may act, at what level (three calls [17]) | the set-up check | No. Left out, EE cannot say "this account is too powerful" or "a member of the wrong place" |
| "create the accounts for me" [18] | the Accounts link | No. Left out, the person makes the accounts by hand |
| the Accounts page: look at, renew and remove an account (six calls and one write [19]) | the Accounts page | No. Left out, renewing and removing from the page do not work |

| Scope | What it covers | Product code and docs | Tests |
|---|---|---|---|
| **Minimal** | the setting; paths 1 to 6; the two "yes" calls; the sign-in sentence | about 240 lines | about 220 |
| **Full** | minimal, plus path 7 (design chat) and the twelve other calls | about 300 lines | about 300 |

The full scope is chosen (decision 1). The sizes are estimates; the fake proxy (section 9) adds
about 80 lines of test code. Most of the work, and all of the security risk, is in paths 2, 5 and
6, which both scopes need.

### 7. When the person's sign-in expires

The proxy then answers every call with the sign-in page (a web page, often with a success status)
or a redirect to the sign-in service. Before this design EE said `glab returned unexpected output`
[2].

1. EE gets an answer that is a web page where data was expected, or a redirect to another host,
   for a forge that has the setting.
2. It reports `sign_in_required` with one sentence. A forge without the setting keeps today's
   message: nothing there says a proxy is involved.

   > The sign-in page came back instead of GitLab's answer. Your sign-in for <host> through the
   > local proxy has expired. Sign in again the way you do for your own work, then press "Check
   > again".

3. The person sees it in the set-up block's access check and on the merging line ("the merger's
   last run failed", in the run's words); in the needs-you list as one "stopped" row for the
   repository, not one per crew; and from a crew's `glab` or `git`, where the shim prints the same
   sentence so the crew reports "needs a person" once.
4. The person signs in again. Nothing is retried in a loop that could lock an account: steps run on
   their usual schedule and succeed on the next run; no token is rotated or dropped.

```mermaid
stateDiagram-v2
  [*] --> SignedIn
  SignedIn --> Expired: the proxy answers with the sign-in page
  Expired --> Expired: each call reports sign_in_required, no retry loop
  Expired --> SignedIn: the person signs in again; the next run works
```

### 8. Built differently, and why

Found while building; `apps/issue-radar-ee/docs/modules/config.md` ("A GitLab behind single
sign-on" [20]) states what the code does.

- **The remote keeps the forge's own address** (paths 2, 6 and 7). A step checkout, a design
  clone and a crew worktree keep `https://<host>/…` as their remote, and each git the app starts
  is sent to the proxy by a rewrite [12]. The shims and the push checks read the remote to tell
  which repository a call is for; a remote naming the loopback address would have read as "no
  forge", and an agent's call there would have run under the person's own login.
- **A repository named by the proxy's address is the forge's repository** for the shims, so an
  agent that types `http://127.0.0.1:<port>/group/name` meets the same rules as for the real
  address.
- **One proxy address serves one forge host** [5]. Two hosts behind one address could not be told
  apart, and one host's token would reach the other.
- **Saving a forge from the setup page keeps `via`**: the page has no field for it and sends the
  forge without it; `"via": null` removes it.
- **A sign-in page sent with 401 or 403** is `sign_in_required` too, not "the token is no longer
  accepted" (the Accounts page would otherwise drop an account it could not revoke) [21].
- **No outbound web proxy for the proxy's address.** The request is plain http with the token in a
  header, and `http_proxy` or the system's proxy would get all of it. Switched off in the app's
  HTTP calls and in git for a forge's `via` address only [12], [22], and in the factory merger by a
  new option, `--direct` (`factory/forges.py`, `merger/merger.py`, gate paths [23]), which the step
  runner adds for a forge that has `via` [10]. Without the option, and for a forge without `via`,
  the proxy settings apply as before.
- **A 401 or 403 is GitLab's only with GitLab's own JSON** when it comes through the proxy [21];
  "Remove account" asks once more without a token before it drops a stored secret.
- **A role's token goes only to the address as `via` writes it.** Another loopback spelling of the
  proxy's port (the other address family, or `localhost` when `via` names an address) is judged as
  the forge's repository and given no token.
- **The fake proxy answers as the forge itself**, from a table in the test, instead of passing the
  request on to a second server.
- **How a crew gets the sign-in sentence** (section 7): the shim asks the proxy once, without a
  token, before it starts `glab` or a `git` that talks to that forge, since it hands the process
  over to the tool and cannot read the tool's output [24].

### 9. Testing

**What the factory checks by itself.** When this design was written EE's backend and UI tests did
not run in CI, so each step's merge request named the test files it ran and their counts, and a
person approved it (`apps/issue-radar-ee/` was a gate path). Since #99 `ee-backend`, `ee-ui` and
`ee-install` are required checks and the path is not gated.

**The fake proxy.** A small test helper, added in step 2 and used by steps 3 to 6. It is a server
on `127.0.0.1` with a port the operating system picks, alive only during a test. It has three
states:

| State | What it answers | What a test proves with it |
|---|---|---|
| signed in | passes the request to a fake forge in the same test and records the address, the headers and the token it received | the call went through the proxy, with the role's token and no other |
| sign-in expired | a web page with a success status, or a redirect to another host | EE reports `sign_in_required`, follows no redirect and retries nothing |
| not running (the port is free, or another listener holds it) | nothing, or a stranger's answer | EE fails with a plain error; a forge without the setting still sends nothing to the port |

Nothing in these tests reaches the network: the forge behind the fake proxy is a second local
server in the same test (as built, the fake proxy answers as the forge itself, section 8).

**For a forge without the setting**, each path keeps one test that the request and the token go
to `https://<host>` and to no other address (Security considerations).

**The hand check on a real proxy.** Only a person with a GitLab behind single sign-on can do it; no
test stand has one. It is done after steps 3, 4, 5 and 6, and once more at the end:

| After step | Do | Expect |
|---|---|---|
| 3 | set `via` on the forge; press "Check again" in the set-up block | every role's line is green; the lists load |
| 3 | sign out of the proxy; press "Check again" | the sentence from section 7, not `glab returned unexpected output` |
| 4 | let a step run (the merger's next run) | the checkout succeeds; the merging line shows a finished run |
| 5 | give a crew one small issue | the crew clones, pushes and opens a merge request as the crew's account |
| 6 | open the Accounts page; start a design chat on an issue | the accounts and their expiry dates show; the chat clones and pushes |
| end | remove `via` from the forge | every call fails as it did before the change, with today's message |

The result of each hand check goes into that step's merge request as a comment by the person.

### 10. The amendment: a GitLab that takes git over SSH only (#28)

Found at the first live run of `via`: the GitLab answered every git operation over HTTPS with 403,
with and without a token, and takes git only over SSH with the person's own key. `via` covers the
API and `glab`; nothing above covers git there.

**What changes, for whom.** A person whose GitLab refuses git over HTTPS adds one line to the
forge: `git_ssh: user@host[:port]` (the SSH host may be another name than the forge's). Git of that
forge then runs over SSH under the person's own key. The API and `glab` stay as they are, on each
role's token, through `via` when set.

**What stays.** A forge without the setting: nothing changes. GitHub: not covered. The remotes keep
`https://<host>/…`, as with `via`; one module (`B/ee_git_ssh.py` [25]) holds the setting, and each
git gets a rewrite to `ssh://<git_ssh>/`.

```mermaid
flowchart LR
  subgraph Before["git without git_ssh"]
    A1["a crew, a step or the design chat"] -- "https://host, the role's token" --> H1["GitLab over HTTPS: 403"]
  end
  subgraph After["git with git_ssh: user@host:port"]
    A2["a crew, a step or the design chat"] --> R["the rewrite https://host/ to ssh://git_ssh/ (the guard for a crew)"]
    R -- "ssh, BatchMode, no token" --> K["the person's ssh agent and key"] --> H2["the SSH host of the GitLab"]
    A2 -- "API calls: the role's token, through via when set" --> API["GitLab API"]
  end
```

**Every path that must honour it.**

| Path | Without the setting | With it |
|---|---|---|
| The app's own git: the step checkout (the merger's fetch), the design chat's clone and push (`B/ee_steps.py`, `_git` [6]) | HTTPS, the role's token through a helper | the rewrite; only `ssh` allowed; `ssh -o BatchMode=yes`; the person's agent passed on; no token |
| A crew's and a step's git (`B/ee_shim.py`, `run_git`) | SSH switched off, SSH remotes rewritten to HTTPS, the role's token from the helper | the rewrite; SSH only through the guard, which lets it reach the projects of its own bindings on that forge |
| An agent's git | a connected repository over HTTPS as the chat's role: a crew's chat as its crew with its token, any other chat of the gateway as from the person's own terminal, with nothing of the shim's (#379, #435); SSH to it refused for a chat the session map does not name | the rewrite; the guard lets it read a connected repository and refuses a write; a push is refused before it starts, as today |
| The credential helper | the role's token for the forge host | nothing for that host |
| `via` for git, and the shim's sign-in read before git | used | not used: git does not go through the proxy |

**When the key is no longer accepted.** Where the key or its certificate is renewed by the
person's sign-in and lasts some hours, this is the daily case, the same as section 7, in order:

1. Git and the API both stop until the person signs in again.
2. It is said as `sign_in_required` in one sentence, never as git's own error, and shown as the same
   one needs-you row.
3. A crew, a step and an agent get the sentence before their git starts: the shim signs in to the
   SSH address once (`ssh -T`, no repository asked, BatchMode, five seconds to connect and ten at
   most).

**Testing.** No real ssh: a stand-in `ssh` on the test machine records its arguments and serves a
local repository, so real git fetches and pushes through it. By hand, on the instance that needs
it: the access check passes; a step runs; a crew pushes its branch; a push to the default branch is
refused by the code host.

## Decisions

**Taken.**

| # | Decision | Answer | What was ruled out |
|---|---|---|---|
| 1 | Scope | **Full**: all eight paths and all 14 direct calls | Minimal: about a quarter less work; the Accounts page and the token checks would not work through the proxy |
| 2 | Shape of the setting | **One address** (`via`) | Three fields (API host, protocol, git address): needed only if a proxy serves the API and git on different ports; more ways to write a setting that half works |
| 6 | Testing | **A fake proxy in the tests, and a hand check on a real proxy** (section 9) | Hand check only: nothing automatic shows that a token stays put when the proxy is not running |

**Proposed.** A person's approval of this design accepts these; a comment on its merge request
changes one.

| # | Decision | Proposed | Other option, and what it costs |
|---|---|---|---|
| 5 | Reading the proxy address from the person's `glab` config | **No**: EE reads nothing of the person's settings | Yes: saves typing one line; EE starts reading the person's files |

**The amendment (#28).**

| # | Question | Options | Choice, and why |
|---|---|---|---|
| A1 | What does the setting carry? | a switch "git over SSH"; the SSH address | **The SSH address** (`git_ssh: user@host[:port]`): the SSH host differs from the web host on the instance that needs it, so a switch could not name it |
| A2 | What does ssh do when the key is missing? | ask, and wait; `BatchMode` | **`BatchMode`**, so a missing key fails and nothing waits |
| A3 | A stored value that is not `user@host[:port]`? | fall back to HTTPS; refuse | **Refuse**, with no fallback to HTTPS |

## Steps

Each is one small merge request. A step is done when its tests pass and the paths before it are unchanged.

1. **The setting, unused.** Accept, check (loopback only), store, export and apply `via`; the helper
   `api_base` / `git_base`. *Tests:* a non-loopback address is refused by the route, by the store and by
   apply; export then apply changes nothing; without `via` the helper returns today's addresses.
2. **"The sign-in page came back".** Recognise a web page or an off-host redirect in the `glab` reader
   and the `urllib` helpers; the code `sign_in_required` and its sentence on the access check and the
   needs-you row, only for a forge that has the setting. Adds the fake proxy (section 9). *Tests:* a page with a
   success status, a redirect, and real data that happens to start with `<`.
3. **EE's own `glab` calls** honour the setting (path 1), and the call at `ee_repo_state.py:205`.
   *Tests:* the two variables are in the child's environment only for that forge; the token is the role's.
   **Security review before this step merges.**
4. **Steps:** the checkout, the step's API address and the merger's `--url` (paths 2 to 4). *Tests:* the
   clone address; the token helper answers for the full address and for no other port or host; no
   redirect is followed; `http` is allowed to git only for a forge whose `via` is `http`; the stored
   merger step is byte for byte the same with and without `via`; its run gets `git_base` after `via` is
   set and `https://<host>` after it is removed; an argument that only contains the host is left alone.
5. **Crews:** the shim (paths 5 and 6). *Tests:* an agent's own `GITLAB_API_HOST` is ignored; the store's
   is used; a crew's push to `https://<host>/` reaches `git_base` with the crew's token; a crew's git
   follows no redirect; a crew of a forge without the setting is unchanged.
6. **The rest of the direct API calls and the design chat** (paths 7 and 8).
   *Tests:* each call site builds its address through the helper.
7. **Docs:** `docs/modules/config.md`, `docs/modules/identities.md`, `INSTALL.md`: the setting, one line
   on who can reach the proxy's port, what happens when the sign-in expires.

**The amendment (#28).** One merge request: the setting, the app's git, the shims, the gate
condition, the access check, the docs.

## Backward compatibility

- A forge without `via` (and without `git_ssh`) behaves exactly as before: every address is built
  by the one helper, which then returns today's address, and a test per path pins that the request
  and the token go to `https://<host>` and nowhere else.
- The stored merger step does not change when `via` is set or removed (path 4): the runner
  substitutes the address at each run, so nothing is rewritten in the store.
- Saving a forge from the setup page keeps its `via`; only `"via": null` removes it (section 8).
- When this design was written every step changed `apps/issue-radar-ee/`, a gate path then, so a
  person approved each step's merge request. Since #99 it is not, and a step merges on its tier's
  rules with EE's tests in CI.

## Security considerations

The change sends a role's token to an address that is not the forge host. That is exactly what the
host binding exists to prevent (`hold` [26]; the step runner's own rule that a rewritten address
gets nothing [6]). It needed a security review before step 3.

**What an attacker gains, and who can be one.**

| Risk | Who | What limits it |
|---|---|---|
| **Listening on the port.** Loopback ports are not owned by anyone. If the proxy is not running, any program or user on the machine can listen on that port and receives every role's token, the merger's included | any local process; on a shared machine, any other user | loopback only; opt-in per forge; EE cannot tell the real proxy from another listener. **This cannot be closed in EE** |
| **Reading the traffic.** Plain http on loopback | an administrator, or a user allowed to capture traffic | acceptable where nobody else logs in to the machine. The docs say in one line who can reach the port |
| **The proxy itself** sees every role token | whoever wrote the proxy | it is the person's own tool and already sees the person's own token |
| **An agent choosing the address** | a crew | the shim keeps removing the variables an agent sets and takes the address only from the store [11]. A crew cannot write the store through any route; the known limit stays that crews run as the same operating-system user as the gateway ("attribution, not isolation" [27]) |
| **A redirect carrying the token** to the sign-in service when the sign-in has expired | the sign-in service | "no redirects" holds on every path that uses the setting: steps and the design chat have `http.followRedirects=false`, the `urllib` helpers follow none, and a crew's git gets it with path 6 |
| **Two proxies on one machine told apart only by port** | a second listener | the helper matches the full address with its port, never the bare host (`norm_host` drops the port [12]) |

**What must not get weaker for a forge without the setting.**

- Every address is built by the one helper; without `via` it returns today's address. A test per
  path pins that the request and the token go to `https://<host>` and nowhere else.
- The setting is refused unless loopback, at write and at use. A store edited by hand to a
  non-loopback address makes every call for that forge refuse; it never falls back to sending the
  token there.
- The token stays bound to the forge by name (`hold`): a token stored for forge A is never sent to
  forge B's proxy.
- No new route, no new credential, nothing read from the person's `glab` or git settings.

**Not solved by this design:** a role token used through the proxy travels with the person's
sign-in attached, so the GitLab's own sign-in log shows the person's session behind every role's
call. The forge's attribution (who commented, who merged) is still the role's.

**The amendment's cost (#28).** Every fetch and push arrives as the person. The code host cannot
hold a crew's git to the crew's rights, and removing a role's account does not stop its git. What
holds: merge requests, approvals and merges go through the API under each role's own account; a
merge request is still authored by the crew's account; approvals are people only and reset on a
push; the merger never pushes. New forge-side condition, checked by `forge_gate` [28]: nobody may
push to the default branch directly.

## Alternatives considered

- **Use the person's own `glab` config and git, as stock does.** Ruled out: every crew would act as
  the person, undoing one account per role (section 2).
- **Three fields instead of one address** (API host, protocol, git address). Ruled out by decision 2.
- **The minimal scope.** Ruled out by decision 1: the Accounts page and the token checks would not
  work through the proxy.
- **A hand check only, no fake proxy.** Ruled out by decision 6: nothing automatic would show that
  a token stays put when the proxy is not running.
- **Read the proxy address from the person's `glab` config.** Not proposed (decision 5): EE would
  start reading the person's files to save one typed line.
- **For the amendment: a switch, a fallback to HTTPS, an interactive ssh.** Ruled out by decisions
  A1 to A3.

## Open questions

These were open when the design was written. The rewrite keeps them as they were; it did not
check whether the build settled them.

1. **Whether `glab` sends its own git operations through the API address or the web one**, to
   settle in step 3.
2. **Whether the access check fails or only shows less when the token-expiry call cannot be
   made**, to settle in step 6.
3. **Not yet tried against a real proxy** when it was written: the design came from reading the
   code of Kiro Crew 0.12.1 and of `beta/v0.2`, and step 3 was the first that could be tried end to
   end. The first live run found a GitLab that refuses git over HTTPS, which led to the amendment
   (section 10).

No contradiction was found while rewriting.

## Code references

Read on `beta/v0.2` at `732531d2`, except K1 to K5, which are in an installed copy of Kiro Crew
0.12.1 and not in this repository (read at `e0793dda`, when this design was first written).

- K1. `K/gitlab_transport.py:295-326`: every GitLab call is `argv = ["glab", "api", target]`.
- K2. `K/gitlab_transport.py:16`, `K/gitlab_client.py:54`: the only `urllib` use parses addresses.
- K3. `K/gitlab_transport.py:52-67`, `K/gitlab_client.py:243-256`: the child's environment.
- K4. `K/gitlab_transport.py:227-243`: `GITLAB_HOST` pinned, `GITLAB_TOKEN` removed but for gitlab.com.
- K5. `K/crew_brief.md:408`, `:574`: plain `git worktree add` and `git push` in the crew brief.

1. `B/ee_glab_env.py:93`: `glab`'s environment, the role's `GITLAB_TOKEN`, EE's own `GLAB_CONFIG_DIR`, and `ee_via.glab_env(host)`.
2. `B/gitlab_transport.py:362`: `glab returned unexpected output`.
3. `B/ee_via.py:28-29` (`LOOPBACK_HOSTS`, `SIGN_IN_CODE`), `:36` (`check`), `:124` (`git_base`), `:129` (`api_base`), `:134` (`glab_env`), `:143` (`is_page`), `:174` (`expired`).
4. `B/ee_setup_routes.py:1051`: `forge_from_body`.
5. `B/ee_config.py:427-430`: one proxy address serves one forge host, checked in `ee-config`.
6. `B/ee_steps.py:542` (`GIT_ALLOW_PROTOCOL`), `:558` (`http.followRedirects=false`), `:570` (`git_base` for the checkout), `:588` (git over SSH only, the amendment), `:592` (`http` only for a forge whose `via` is `http`).
7. `B/ee_steps.py:1115`: `IR_EE_API_URL` from `api_base`.
8. `merger/merger.py:607`: the merger's URL is https, or plain http only to the loopback.
9. `B/ee_use_factory.py:81`: `merger_step`, the stored step with `--url https://<host>`.
10. `B/ee_steps.py:1149-1157`: the runner swaps `https://<host>` for `git_base` and adds `--direct`.
11. `B/ee_shim.py:80`, `:88`: the variables the shim removes from an agent's environment, `GITLAB_API_HOST` among them.
12. `B/ee_shim.py:542` (`norm_host`), `:963-1020` (`_via`, `_vias`, `_via_git`: `followRedirects=false`, no proxy, the `insteadOf` rewrite of `https://<host>/`).
13. `B/ee_design.py:243`, `:1420`: the design chat's remote, `ee_steps.remote_url`; `B/ee_steps.py:636` (`remote_url`).
14. `B/ee_creds.py:944-968`: no outbound web proxy for a forge's `via` address; `open_via`.
15. `factory/forges.py:203-204`: the merger keeps each merge request's `web_url` from the forge's answer.
16. `B/ee_repo_state.py:205`: the person's login, through `api_base`.
17. `B/ee_setup_routes.py:874`, `:944`, `:964`, `:997`: the set-up check's calls (where a token may act, the member level, the place, the token's expiry), through `api_base`.
18. `B/ee_account_create.py:218`: "create the accounts for me", through `api_base`.
19. `B/ee_account_manage.py:151`, `:190`, `:197`, `:296`, `:592`, and `B/ee_forge_write.py:111-124`: the Accounts page and its writes, through the proxy.
20. `apps/issue-radar-ee/docs/modules/config.md:170`: "A GitLab behind single sign-on".
21. `B/ee_setup_routes.py:682-706`, `B/ee_via.py:61` (`is_forge_refusal`): a sign-in page, and a 401 or 403 without GitLab's own JSON, is `sign_in_required`.
22. `B/ee_forge_write.py:111-114`: a write goes to `via` or to `https://<host>`, nothing else.
23. `factory/forges.py:53-56` (`DIRECT_OPENER`), `merger/merger.py:631`, `:644` (`--direct`).
24. `B/ee_shim.py:1087-1095`: `_sign_in_check`, the shim asks the proxy once before `glab` or `git`.
25. `B/ee_git_ssh.py:21` (`SSH_COMMAND`, `BatchMode`), `:31` (`check`), `:66` (`ssh_host`).
26. `B/ee_creds.py:478`: `hold`, the token held to its host.
27. `apps/issue-radar-ee/docs/modules/identities.md:64`: "attribution, not isolation".
28. `B/ee_forge_gate.py:74`: with `git_ssh`, nobody may push to the default branch directly.
