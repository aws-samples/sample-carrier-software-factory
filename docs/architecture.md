# Architecture

This repository holds two products. The **factory installer** (the root) is a set of agent
skills plus the code the factory runs in a user's repository. **Issue Radar EE**
(`apps/issue-radar-ee/`) is the Kiro Crew app the factory's crews run in; it has its own docs
([apps/issue-radar-ee/docs/modules/README.md](../apps/issue-radar-ee/docs/modules/README.md)).
Every area below has its own doc in `docs/areas/`; this page names them and how they connect.

## Areas

| Area | Job | Doc |
|---|---|---|
| Readiness skill | measures and fixes whether an agent can work in a repository | [readiness-skill.md](areas/readiness-skill.md) |
| Factory skill | installs, configures, diagnoses and onboards a factory | [factory-skill.md](areas/factory-skill.md) |
| Factory rules | reads `factory.yml` and decides tier, checks, scope, merge, without a model | [factory-rules.md](areas/factory-rules.md) |
| Merger | the deterministic cron that merges, rebases, refuses and reports | [merger.md](areas/merger.md) |
| AI review | one confined kiro-cli review per model, verdict and anchors for the merger | [ai-review.md](areas/ai-review.md) |
| Templates | CI jobs, the `AGENTS.md` section and prompts the factory skill fills | [templates.md](areas/templates.md) |
| Factory replay (T5) | runs a change to the factory's own rules on this repository's history | [replay.md](areas/replay.md) |
| CI and test selection | this repository's pipeline, skips, test selection, the weekly budget | [ci-and-test-selection.md](areas/ci-and-test-selection.md) |
| Bundle, upgrade and pins | the installer zip, the pinned EE release, vendoring into a user repo | [bundle-and-pins.md](areas/bundle-and-pins.md) |
| Factory Costs app | cost per factory task from instance records and CI usage files | [factory-costs.md](areas/factory-costs.md) |
| Issue Radar EE | crews, roles, triage, the merger step and the dashboard | [modules/README.md](../apps/issue-radar-ee/docs/modules/README.md) |
| Carrier | the person's `carrier` command: lists, installs, upgrades and adds factory gateways | [carrier.md](areas/carrier.md) |

## How they connect

```mermaid
flowchart LR
  RS[Readiness skill] -->|report| FS[Factory skill]
  FS -->|fills| T[Templates]
  FS -->|vendors with upgrade.py| B[Bundle and pins]
  B -->|ships| FS
  T -->|CI jobs run| R[AI review]
  T -->|CI job factory-tier, factory-docs| FR[Factory rules]
  R -->|imports| FR
  M[Merger] -->|imports, bundled| FR
  R -->|anchors line in job log| M
  CI[CI and test selection] -->|required checks| M
  RP[Factory replay] -->|runs| M
  RP -->|runs| R
  R -->|kiro-usage files| FC[Factory Costs]
  EE[Issue Radar EE] -->|runs as a command step| M
```

- The merger and the review both import `factory/fcore.py`; the merger ships as one generated
  file, `merger/factory-merger.py`, built by `merger/bundle.py` ([merger.md](areas/merger.md)).
- CI jobs run the factory's scripts from the **default branch**, never from the merge request
  (`tests/test_templates.py::test_scripts_come_from_the_default_branch_on_both_forges`).
- The review talks to the merger only through its job's exit code and the last
  `[FACTORY-ANCHORS] <sha> <anchors>` line of its log; a skipped job prints
  `[FACTORY-SKIPPED] <sha>` and the merger refuses it as a pass (`factory/fcore.py`, `check_mr`).

## Where data lives

- **The rules**: `factory.yml` on the default branch; feature branches can only tighten them
  ([factory/schema.md](../factory/schema.md)).
- **State on the forge**: labels, comments (overrides, triage), merge request approvals; the
  factory keeps no database of its own (`merger/merger.py`, `factory/forges.py`).
- **Recorded history for T5**: `.factory/replay/` ([replay.md](areas/replay.md)).
- **The test map**: a generic package `test-map` in the forge's package registry
  ([ci-and-test-selection.md](areas/ci-and-test-selection.md)).
- **Usage records**: `kiro-usage/<job>-<step>.json` in CI artifacts (`review/kiro-run.sh`).

## Build and ship

- The installer bundle: `tools/build_bundle.py`, with the EE release pinned in `ee.lock`
  ([bundle-and-pins.md](areas/bundle-and-pins.md)); the EE zip: EE's own build
  ([apps/issue-radar-ee/docs/modules/packaging.md](../apps/issue-radar-ee/docs/modules/packaging.md)).
- Into a user repository: the factory skill runs `tools/upgrade.py`, which installs `factory/`,
  `review/` and the merger build as the installed copy in `.kcfactory/` (moving an older copy out
  of `factory/`) ([factory-skill.md](areas/factory-skill.md)).
- This repository runs its own factory from its own sources (`factory/`, `review/`, `merger/`)
  on the default branch, its rules in `factory.yml` (`AGENTS.md`, "Factory rules"); `.factory/`
  holds only its filled-in CI file, triage prompt, review calibration, review rules, docs baseline
  and replay records (`.factory/ci.gitlab.yml`, header comment).

## Terms

- **Tier** (T1–T5): how much a person must decide before a merge request merges
  ([factory/schema.md](../factory/schema.md)).
- **Gate path**: a path whose change needs a person's approval (`factory.yml`, `gate_paths`).
- **Anchor**: the class of a blocking review finding (`security`, `broken-contract`, ...); the
  crew may release its own false positive for every anchor except those in `CREW_NEVER`
  (`factory/fcore.py`).
- **Step**: a merge request into a feature branch; with `designs.step_checks` it needs only
  those checks ([factory/schema.md](../factory/schema.md)).
- **Override**: a person's `/factory override ai-review <sha> <class>: <reason>` comment that
  releases a review block ([merger/README.md](../merger/README.md)).
