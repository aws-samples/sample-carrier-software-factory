# merger

The factory's merger: a deterministic Kiro Crew script cron that merges green merge requests
(pull requests) by the rules in `factory.yml` on the repository's default branch. Green means
the checks of `factory/schema.md` (`checks`), with its one exception: a review job that ended
as an infra failure does not hold the merge while another review model passed on the same head.

- `merger.py`: the cron's loop (`merge_pass`) and entry point (`run`). The rules it applies
  are `factory/fcore.py` (`check_mr`, tiers, config); the forge reads and writes are
  `factory/forges.py` (GitLab REST v4; GitHub REST plus one GraphQL query for review threads).
- `bundle.py`: builds `factory-merger.py`, the three files as one. Register THAT file:
  the vault grant of the merger's token is pinned to the registered file's content, and a
  cron that imported siblings could run changed code under an old approval. Rebuild after
  any change to the sources; `tests/test_templates.py` fails when the build is stale.

Register (configure does this):

1. Copy `factory-merger.py` to `<Kiro Crew home>/crons/factory-merger-<project>.py`.
2. `cron_add` with `script='<that path>:run'`, every 60 s, `persistent_session=false`,
   `minimal_context=true`, `hide_in_chat=true`, and the message
   `{"forge": "gitlab|github", "url": "<web url>", "project": "<path or owner/name>",
   "token_env": "FACTORY_MERGER_TOKEN"}`.
3. `cron_secret_request` mapping `FACTORY_MERGER_TOKEN` to the vault secret with the
   merger's token; a person approves it on the Schedule page. Until then every tick skips
   quietly.

The token: the Merger row of the table in `skills/kirocrew-factory/go-live.md`, step 1 (the
one place the rights are stated). GitLab, a project or group access token of a bot user that
may merge into the default branch (the only non-person allowed by branch protection). GitHub,
a token that the default branch ruleset lets bypass (see the limits in the top-level notes:
an installation token of a GitHub App expires after an hour).
With `scope.mode: own` and adoption on GitHub, also Actions: Read and write: an adopted pull request
that is not behind gets a new run by re-running its head's workflow runs (on GitLab the same
`api` token starts a new merge request pipeline). The same right lets it re-run a review job
that a person overrode after it ran (`factory/schema.md`, humans); without it the merger says
so once on the pull request and merges on the override as before. With a `repo-wide-merge` job in
`.github/workflows/factory.yml` (#542), the same right re-runs that job when the base moved since
it ran; without it the merger says once that it could not re-run the job, and the pull request
waits until a person re-runs it, never merging on the old base.

A tick reports (Report) only when it merged, rebased, refused something new or could not
read the forge; otherwise it skips silently.

## In the repository (Issue Radar EE)

Configure commits the same `factory-merger.py` to the repository as
`.kcfactory/factory-merger.py` (an older install: `factory/factory-merger.py`), next to `fcore.py` and `forges.py` (a gate path, so it changes
only through a merge request a person approves). With Issue Radar EE the merger runs from
there, as a step of kind `command` from a checkout of the default branch under the `merger`
role, instead of the cron above:

    <home>-core/bin/python -I .kcfactory/factory-merger.py --once --forge gitlab|github --url <web url> \
        --project <path or owner/name> --token-env FACTORY_MERGER_TOKEN

The step runs the Python of the factory gateway's own Kiro Crew core, `<home>-core/bin/python`
as an absolute path, which has PyYAML: never a `python3` the step's fixed `PATH` finds, and
nothing installed for it (`skills/kirocrew-factory/go-live.md` step 5, item 2; #463).

- `--once` runs one tick; the step's schedule repeats it.
- The token is read only from the variable `--token-env` names (default
  `FACTORY_MERGER_TOKEN`); there is no argument for it.
- `--url` must be `https://`; plain `http://` is accepted only for 127.0.0.1 or localhost.
- `--direct` sends every request straight to `--url`, through no outbound web proxy
  (`http_proxy`, the system's proxy settings). It is for a `--url` that is a program on the
  same machine: such a proxy would otherwise get the request, with the token in its header.
  Without `--direct` the proxy settings apply to every address, a loopback one included.
  The merger never follows a redirect (it would carry the token to the new address): a 3xx
  answer is a forge error.
- On GitLab, `IR_EE_HOST` (which an EE step sets) names the forge's own host. Behind EE's
  `via` the step's `--url` is the sign-in proxy's loopback address. A screenshot link counts
  only on that host, and the upload is still read through `--url` (#483). Without the
  variable the host is the one in `--url`.
- The last line on stdout is JSON, also on an error:
  `{"summary": "...", "actions": ["merged !12@...", ...]}`.
- Exit 0: the tick ran (merged, refused, or nothing to do). 1: the forge could not be read
  or answered something that is not its API (an SSO page, an empty object), or `factory.yml`
  is invalid. 2: a usage error, the token variable is empty, or PyYAML is missing.
- `-I` keeps the checkout's directory, the user site and `PYTHON*` variables off the import
  path. The merger needs PyYAML to read `factory.yml`, so it must be in the interpreter's own
  site-packages, which the core's Python has; a `pip install --user` is not seen. Without it
  the step ends with `pyyaml missing` (exit 2): on an EE step that is a broken core, not a
  Python to install.

Installs without EE keep the cron; the file and its `run(ctx)` entry are unchanged.

### The report

Once a tick got as far as looking at merge requests, the last line carries a third key,
`report`, for programs that show what the merger did. `summary` and `actions` are for people
and stay as they are; nothing should parse them.

    {"summary": "...", "actions": ["..."],
     "report": {"version": 1, "default_branch": "main",
                "waiting": [{"number": 20, "head": "<full sha>", "target": "main",
                             "reason": "approval", "url": "https://...", "title": "..."}],
                "merged": [{"number": 18, "head": "<full sha>", "target": "feature/glossary",
                            "merge_commit": "<full sha>", "closes": [25],
                            "by": "<login>", "at": "2026-11-12T03:49:17Z"}],
                "blocked": [{"number": 21, "head": "<full sha>", "target": "main", "kind": "infra",
                             "text": "check not green: ...", "url": "https://...", "title": "..."}]}}

- `waiting`: every open merge request this tick judged that lacks only a person's approval,
  each tick anew (the comment on the merge request is posted once; the entry is there as long
  as it waits). Four rules end so, each only after every other rule held: a gate path (for a
  step into a feature branch with `designs.step_checks`, only `factory.yml`, the designs
  folder and the gate paths the feature branch's own `factory.yml` adds count, #96), a
  guide-walk row accepted by the owner that the merge request adds or changes (#808), a feature branch going into the default branch, a tier with
  `automerge: false`. `reason` is
  `approval`; a reader skips a reason it does not know. Not listed: a merge request that
  waits for anything else (a check, a draft, a hold label, a route lock on an issue it closes,
  an open thread, a red default branch), one with conflicts, and one whose mergeability the forge is still working out.
- `merged`: every merge this tick made, with the branch it went into as the merger read it and
  the issues it closes (`closes`, from the forge or from the `Fixes #N` lines). `merge_commit`
  and `by` come from one read of the forge after the merge and are `null` when that read
  fails or does not yet say "merged"; `at` is the forge's time of the merge, else the tick's
  own clock. UTC with `Z`.
- `blocked` (#100): every open merge request this tick refused for a reason no crew can clear,
  each tick anew. `kind` says what a person fixes: `infra`, a review job ended as an infra
  failure twice on this head for every review job that did not pass, and none passed; `forge`,
  the forge refused the merge with 401, 403, 405, 406 or 422 (`PERSON_STATUSES`; a 409, 429 or
  5xx is retried on the next tick). `text` is the refusal the merger posted on the merge request. A reader skips a kind
  it does not know; a reader of an older merger finds no `blocked` and reads it as empty.
- `waiting` and `merged` are always there and may be empty. No `report` key at all: `factory.yml` is
  missing or invalid, the forge could not be read, or the call was wrong. A reader that finds
  no `report`, or a `version` it does not know, says that the merger does not report; it
  never shows a count it did not read.
- Real lines of both forges: `tests/fixtures/merger-report-v1.json`
  (`tests/test_merger_report.py` keeps it equal to what the merger prints).
