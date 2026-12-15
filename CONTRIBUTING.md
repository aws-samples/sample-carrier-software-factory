# Contributing

Thank you for helping. This repository is a software factory that builds itself: an issue
becomes a merge request, the merge request is checked, and a green one is merged by the
factory's merger or by a maintainer.

## Where the work happens

This project is developed in its home repository on GitLab, where its factory runs. A copy is
published to GitHub with each release. Pull requests on the GitHub copy are not merged. An issue
there is read by a maintainer, who carries it to the home repository; an answer may take a while.

## Reporting a security issue

If you find a vulnerability, **do not open a public issue**. Report it through
https://aws.amazon.com/security/vulnerability-reporting/ or by email to aws-security@amazon.com.

## Sending a change

These steps are those of the home repository on GitLab ("Where the work happens").

1. **Open an issue first.** Say what happens, what you expected, and how to see it. For a new
   capability, say why it is needed. The factory's triager gives an issue in scope (label
   `factory`) a tier, from a fix to a new concept (`factory.yml`, `triager` and `tiers`;
   `.factory/triage-prompt.md`); a maintainer may raise or lower it, or ask for a new triage
   with the label `factory::for_triage` (`AGENTS.md`, "Tiers"). A tier that needs a design gets
   one in `docs/designs/` before any code.
2. **Open one merge request for the issue**, ready from the start, from a branch of your own,
   and push to it until its checks are green. Its description has the line `Fixes #<issue>`
   and says what changed and how you checked it. Add or change a test that fails without your
   change.
3. **Update the docs in the same change.** Every area has one doc (`AGENTS.md`, "Areas");
   a change to an area's behaviour changes that doc. This is a rule for you and the review:
   the `factory-docs` check only checks that the docs' links, paths, line citations and area
   map still match the repository (`factory/docs_gate.py`).

Some paths are gate paths (`factory.yml`, `gate_paths`): the rules, the merger, the AI review,
CI and the designs. A change there is always approved by a maintainer, never merged by the
factory alone.

## The checks

A merge request needs the checks of its tier (`factory.yml`, `tiers`, each tier's `checks`).
On a merge request the job `factory-plan` creates only those its change reaches, and a check it
leaves out counts as passed (`.gitlab/checks.yml`, header comment; `factory/schema.md`,
"checks"). On a merge request in the factory's scope `factory-docs` and the AI reviews run
when its tier names them; `repo-wide-merge` is a job of `.factory/ci.gitlab.yml`. The checks:

| Check | What it runs |
|---|---|
| `test` | the installer's tests: `python3 -m pytest -q tests apps/factory-costs/tests` |
| `ee-backend`, `ee-backend-core` | Issue Radar EE's backend tests inside a Kiro Crew core |
| `ee-ui` | Issue Radar EE's dashboard tests |
| `ee-ui-dist` | that the committed built UI of Issue Radar EE is a build of its sources |
| `ee-install` | Issue Radar EE's installer tests (`apps/issue-radar-ee/tests/install`) |
| `factory-docs` | that the docs' links, paths, line citations and area map still match the repository |
| `ai-review` | two AI reviews of the diff; a blocking finding stops the merge |
| `repo-wide-merge` | the tests that read the whole repository, on the merge with the target branch |

How to run each one on your machine is in `AGENTS.md`, "Commands", and in `README.md`,
"Develop". The tests need no network and no token.

## Licence

By sending a change you agree that it is licensed under the Apache License, Version 2.0, the
licence of this repository (`LICENSE`).

## Code of conduct

This project follows the Amazon Open Source Code of Conduct (`CODE_OF_CONDUCT.md`).
