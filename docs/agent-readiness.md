# Agent readiness: Carrier factory installer with Issue Radar EE

Remediated on branches `agent-readiness/checks-2026-11-13` (Finish) and
`agent-readiness/docs-2026-11-18` (Start), from assessments of `3799a175` (2026-11-13) and
`3fa83c5` (2026-11-18) on `beta/v0.2`. Assessed by an installer agent on macOS, arm64, with the repository's own skill
(`skills/repo-readiness`). Caches used from this machine: uv's package cache. Tools brought in: none.

`beta/v0.2` is the installer's `beta/ee-v0.1` with Issue Radar EE imported with its history as
`apps/issue-radar-ee/`. The forge's default branch is `beta/v0.2` (`factory.yml`, `default_branch`).

## Summary

Start (docs):    map by structure -> verified. Every installer area has a contract doc in
`docs/areas/`, `docs/architecture.md` names the areas and how they connect, and the question test
went from 2 to 14 of 15 right (S8).
Finish (checks): Not ready -> Not ready. The installer's tests pass and are in CI; EE's tests run
in CI too: `ee-install` (no Kiro Crew core needed), `ee-backend` and `ee-ui` (a Kiro Crew checkout),
all in `.gitlab/checks.yml` and none allowed to fail.

Blocking an agent today:
- No linter.

Since the first assessment: EE's backend and UI tests run in CI (jobs `ee-backend`, `ee-ui` in
`.gitlab/checks.yml`, included from `.gitlab-ci.yml`), the forge's default branch is `beta/v0.2`
(the project's settings), and the installed copy of the factory lives in `.kcfactory/`, not in the
package's source `factory/` (#75), so installing the factory here no longer vendors copies into the
same folder. The Finish side was not re-assessed in this change.

## Start

Level: verified (S1-S8 pass; S5 partial, see below).

| Area | Paths | Doc |
|---|---|---|
| Readiness skill | `skills/repo-readiness/` | [docs/areas/readiness-skill.md](areas/readiness-skill.md) |
| Factory skill | `skills/kirocrew-factory/` | [docs/areas/factory-skill.md](areas/factory-skill.md) |
| Factory rules | `factory/` | [docs/areas/factory-rules.md](areas/factory-rules.md) |
| Merger | `merger/` | [docs/areas/merger.md](areas/merger.md) |
| AI review | `review/` | [docs/areas/ai-review.md](areas/ai-review.md) |
| Templates | `templates/` | [docs/areas/templates.md](areas/templates.md) |
| Factory replay (T5) | `tools/factory_replay.py`, `tools/replay-agent.sh`, `.factory/replay/` | [docs/areas/replay.md](areas/replay.md) |
| CI and test selection | `.gitlab-ci.yml`, `.factory/ci.gitlab.yml`, `.gitlab/`, `tools/test_budget.py` | [docs/areas/ci-and-test-selection.md](areas/ci-and-test-selection.md) |
| Bundle, upgrade and pins | `tools/build_bundle.py`, `tools/upgrade.py`, `tools/ee_pin.py`, `tools/ee_permissions.py`, `ee.lock`, `ee-permissions.json` | [docs/areas/bundle-and-pins.md](areas/bundle-and-pins.md) |
| Factory Costs | `apps/factory-costs/` | [docs/areas/factory-costs.md](areas/factory-costs.md) |
| Issue Radar EE | `apps/issue-radar-ee/` | `apps/issue-radar-ee/docs/modules/` (17 feature docs) |

- S1 Entry point: pass (`AGENTS.md`, the area table links every doc).
- S2 Areas: pass (`AGENTS.md` table and `factory.yml` `areas` agree: `factory/docs_gate.py`, AREA-MAP).
- S3 Area contracts: pass for the 10 installer areas (the template in `skills/repo-readiness/docs.md`); EE keeps its module docs.
- S4 Architecture overview: pass (`docs/architecture.md`).
- S5 Decisions: partial. Owner decisions are written in the area docs that they govern, each
  naming its issue or merge request (#6, #23, #70, #83, #87, #99); the forge links are left
  out because `tests/test_no_internal_refs.py` refuses the forge host in shipped files.
  `DESIGN.md` entries are design notes, linked as `(inferred: not confirmed)`.
- S6 Terms: pass (`docs/architecture.md`, Terms, and each area doc's Terms).
- S7 Docs current: pass for the new docs (`skills/repo-readiness/scripts/docs-check.py`: all links
  and paths resolve, no unmarked claims; `factory/docs_gate.py`: 0 new findings). Stale lines
  found in older docs are listed in the merge request, not fixed here.
- S8 Question test: 14 of 15 right on the new docs, 2 of 15 before (15 merge requests held out,
  answered and graded by two fresh agents; the miss: the EE design-chat prompt has no file
  pointer in EE's docs).

## Finish

Level: Not ready.

| Item | Status | Evidence |
|---|---|---|
| F1 Clean install | pass | `pip install -r requirements-dev.txt` into a venv (`uv run --with-requirements`), seconds |
| F2 Build | pass | the bundle and the EE zip build with their tools (`README.md`, "Develop"; EE's `packaging.md`) |
| F3 Tests run | partial | installer: 1322 passed, 2 skipped. EE `apps/issue-radar-ee/tests/install`: 28 passed, 52 failed on this host only because it refuses `ps` ("cannot list processes"); EE backend: 6616 passed, 7 skipped with the Kiro Crew test core; EE UI: not run (needs a Kiro Crew `website/`) |
| F4 Tests are stable | pass | the same counts on every run |
| F5 Fast check | pass | `python3 -m pytest -q tests apps/factory-costs/tests`, 1 min 35 s; no linter (finding) |
| F6 Clean worktree | pass | `git status` clean after the tests in two fresh worktrees |
| F7 Worktrees do not interfere | pass | two worktrees ran the fast check at the same time: 1322 passed each, 94 s each |
| F8 Local matches CI | partial | CI job `test` runs the fast check on merge requests and the default branch (`python:3.12`, shared runner, about 1 min). Job `ee-install` runs `apps/issue-radar-ee/tests/install`, and `ee-backend` and `ee-ui` run EE's backend and UI tests in a Kiro Crew checkout; all are required checks in `.gitlab/checks.yml` |
| F9-F12 | n/a for the installer; EE: partial by reading | EE's app runs inside a Kiro Crew gateway (`apps/issue-radar-ee/testenv/gw.sh`), its e2e against a test stand; not run here |

## Support

- C1 Secrets: the installer's tests need none (recorded forge answers). EE's test kit and beta
  instance need the stand's secrets and cloud credentials, outside the repository.
- C2 Agent rules: `AGENTS.md` (this change). The skills under `skills/` and EE's crew briefs are
  the products' own content, not rules for an agent working here.
- C3 Dangerous paths: `factory/`, `merger/`, `review/` (the gate's code, which every factory
  repository runs), `templates/ci.gitlab.yml`, `templates/github-workflow-factory.yml`, `ee.lock`,
  `ee-permissions.json`, `tools/build_bundle.py`, `tools/release.py` (run with a Maintainer's job token,
  #257), `tools/upgrade.py`, `tools/test_budget.py` (run with an issue-writing token, #153), `.gitlab-ci.yml`; in EE:
  `bin/ee-shim`, the token broker and merger modules, the crew briefs, `core-patches/`,
  `install.sh`, the release pins, `deploy/beta-instance/`.
- C4 Source of truth: not written for the installer; EE's module docs say they hold facts.
- C5 Designs and approval: `DESIGN.md` and `apps/issue-radar-ee/docs/design/`; who approves is not written.

## T1 automerge outlook

Unknown: the installer project has no closed issues; EE's are feature items, none a documented
bug fixed by one change.

## Plan (what is left)

- Where the factory's vendored copy lives in this repository: the owner's decision before Configure.
- Single-source the factory's rules: the docs merge request lists the rules stated in more than
  one place; each should live in one file, the others linking it.
- A linter, if the owner wants one.
