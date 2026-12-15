# Issue Radar EE

A fork of the Kiro Crew built-in Issue Radar, shipped as a separately installed third-party app `issue-radar-ee`. It adds per-role forge accounts, a separate issue tracker (Redmine), multi-repo issues, a triage crew, signal-only wake, a deterministic merger and the matching UI.

What it does and how it was verified: [`docs/modules/README.md`](docs/modules/README.md). What is not built yet: this project's GitLab issues.

## Layout

- `src/kirocrew_ee/issue_radar` — backend.
- `ui/issue-radar-ee` — frontend; `ui/vite.ee.config.ts`, `ui/port-tests.sh`, `ui/tests-ee`.
- `app/issue-radar-ee` — app manifest and wrapper.
- `bin/` — the role shim `ee-shim` (installed as `glab`, `gh`, `git`, `git-credential-ee`, `ee-crew` (the crews' ledger command), `ee-tracker` (the Redmine CLI for crews), `ee-design` (the design chat's command), `ee-owner` (an agent asks the owner to act as herself) and `ee-gateway` (a factory chat reads its gateway through the door); `LINKS` in `src/kirocrew_ee/issue_radar/backend/ee_shim.py`), and `ee-config`, which plans, applies and exports a gateway's EE config.
- `UPSTREAM`, `sync-upstream.sh`, `tools/` — the Kiro Crew commit we last synced with, and the sync ([`docs/upstream-sync.md`](docs/upstream-sync.md)).
- `core-patches/` — `core-versions`, the Kiro Crew releases the app is built for. It holds no core patch (#644): the supported release runs without app agent routes, and crews use `ee-crew`. `install.sh core-patch` and `tools/stock-core.sh` still apply a `kc<version>/` folder if one is ever added, and say so when there is none.
- `tests/` — backend tests (upstream, in-package, EE, core-coupled).
- `docs/` — module specs.

## Regenerate, install, test

Development and test environments (the development core runs the app agent routes branch, #17015; the supported release and test gateways run stock Kiro Crew, with crews on `ee-crew`): [`docs/dev-and-test.md`](docs/dev-and-test.md).

Taking upstream changes in: [`docs/upstream-sync.md`](docs/upstream-sync.md). Install: [`docs/modules/packaging.md`](docs/modules/packaging.md). Backend tests: `bash run-tests.sh <core>`, where `<core>` is the patched development core or a stock core made by `tools/stock-core.sh`.
