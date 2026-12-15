# Review calibration

What the AI review must know about this system that the code does not say. The review reads
this file from the target branch on every run. It is a gate path: a rule lands only through a
merge request a person approves.

Each entry has its reason and the case it came from (a merge request, an override, an
incident). A rule whose code is gone is flagged by the factory's diagnose and removed.

## Trust boundaries

Where untrusted input enters and what is trusted behind it. A security finding must cross one
of these, or show a new one. Taken from `AGENTS.md`, the products' docs and the architecture
overview, `docs/architecture.md` (`overview` in `factory.yml`).

- A merge request's diff, title, body and comments in a factory repository: untrusted. The
  gate's code (`factory/`, `merger/`, `review/`) reads `factory.yml` and its own scripts from
  the default branch, never from the merge request (`templates/ci.gitlab.yml`,
  `merger/README.md`).
- The AI review agent: runs on untrusted content with the review key in reach only through the
  confinement in `review/confine.py` and `review/review.sh` (`tests/test_confine.py`).
- Issue Radar EE's role shim `apps/issue-radar-ee/bin/ee-shim` and its token broker: a crew
  session gets only its own role's credential
  (`apps/issue-radar-ee/docs/modules/identities.md`).
- Issue Radar EE's HTTP routes inside a Kiro Crew gateway: reached by the dashboard's signed-in
  person and, for the routes listed in `apps/issue-radar-ee/app/issue-radar-ee/app.json`
  (`agentRoutes`), by agent sessions (`apps/issue-radar-ee/docs/dev-and-test.md`).

## Do not report

Patterns the review has flagged that are correct here.

- none yet.

Rules that say what to report, each from a real case and scoped by path, are in
`.factory/review-rules.yaml` (#156).
