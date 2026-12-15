Page: docs/guide/02-before-you-start/README.md
Do-hash: 6f626f3844a94c933cf7ae40f75212ebb93a05aa05f75fab398e1be9eaf45178
Bundle: none (a reading page; carrier not installed on this machine)
Trial: 20261212-walk670-r4
Result: reached "What you have now"

The sixth walk of this page and the first by a fresh reader since it is written per forge (#670).
The reader was a fresh agent that had read nothing but this page and the walker's brief; it got
the operator's 27 questions and answered each from the page alone. The boxes were checked on a
stand machine of the operator's (Amazon Linux 2, an empty throwaway HOME for every command) on
2026-12-12, and the code host boxes were read on GitHub, on the stand's test repository
with the stand's GitHub account. Earlier reader runs on the
texts before this one found the page's stumbles that the last two commits of #670 fixed; their
answers are not this report's.

## The questions

| Step | What you did | What you saw | How long | Verdict |
|---|---|---|---|---|
| 1. Every program and reach of "The machine" | Answered from the page | git, curl, unzip; glab or gh signed in (on GitHub with `workflow`); uv; python3 3.9+; Node.js 22.12+; HTTPS to `download.crew.kiro.dev`; on a server a tunnel | 2 min | ok |
| 2. How do you check that Kiro is signed in? | Answered | `kiro-cli whoami`, then an answer in the Trust chat; with the bundle route on or the API-key route, only the chat's answer is the proof | 2 min | ok |
| 3. Role on the repository | Answered | Maintainer or Owner on GitLab; owner or admin on GitHub | under 1 min | ok |
| 4. Where the Kiro API key goes | Answered | Masked CI/CD variable on GitLab, repository or `factory` environment secret on GitHub, stored in Step 10; never in a chat | 1 min | ok |
| 5. The merging account | Answered | The merger: scope `api`, Maintainer (Developer on Premium or Ultimate); a GitHub App on GitHub | under 1 min | ok |
| 6. What a runner needs | Answered | GitLab: a runner of the project that reaches Kiro, runs as root or sudo, pulls from `public.ecr.aws`; GitHub: `ubuntu-24.04` and all actions allowed | 1 min | ok |
| 7. The dashboard on a server | Answered | `ssh -L 5490:127.0.0.1:5490 <server>`, another tunnel for another port, `http://127.0.0.1:<port>` | 1 min | ok |
| 8. What the machine must be, have and reach | Answered | As in 1, on macOS or Linux; Amazon Linux 2 with `kiro-cli` signed in or a key | 1 min | ok |
| 9. How `carrier` reaches you | Answered | From GitHub over HTTPS at the tag; `gh auth login`, `gh auth setup-git`; `git ls-remote` lists the tags; the zip with its sha256 by hand | 1 min | ok |
| 10. The accounts and your tokens | Answered | Dashboard makes the accounts (GitHub Apps on GitHub) in Step 5; GitLab: operator token, two check tokens, the key; GitHub: operator token and the key | 2 min | ok |
| 11. The time and the cost | Answered | New project about 3 h (a sum of page 03's times); existing GitHub repository about 5 to 6 h (a sum, not measured); GitLab as long; a Kiro plan with keys, credits and CI minutes | 1 min | ok |
| 12. CI before the install | Answered | Green on the default branch; GitLab Build > Pipelines, GitHub Actions; not for a README-only new product | 1 min | ok |
| 13. The risk to the key on GitHub | Answered | Any pushed branch can read the secret; choices: public repository, GitHub Pro, an organisation with environment `factory` and a reviewer, or a written acceptance | 1 min | ok |
| 14. Node.js | Answered | 22.12+; `node --version`; `brew install node`; `sudo dnf install -y nodejs22` | under 1 min | ok |
| 15. The `uv` box | Answered | In "The machine"; fetches `carrier`; the installer needs no sudo; new terminal; Python 3.12 | 1 min | ok |
| 16. `gh` and `workflow` | Answered | `gh auth login -s workflow` or `gh auth refresh -h github.com -s workflow`; `gh auth status` lists `workflow` | under 1 min | ok |
| 17. Python 3.7 | Answered | `uv python install --default 3.12`, the experimental note, a new terminal, then `Python 3.12` | 1 min | ok |
| 18. Trust and the factory gateway's chats | Answered | Trust from the mode button; the factory gateway's chats run with no approval cards; security rules, checks and merge approval still hold | 1 min | ok |
| 19. "The bundle route is off" | Answered | Need not turn it on; `kiro-cli whoami` is the proof; say anything in the Trust chat | under 1 min | ok |
| 20. Uncheckable boxes, contradictions | Answered | None found | 2 min | ok |
| 21. GitLab: programs signed in | Answered | glab, and gh for the installer's fetch from GitHub; kiro-cli | 1 min | ok |
| 22. GitHub: where the Apps are made | Answered | Step 5, the repository's block, the line "Accounts for", **Create the N Apps on GitHub**, three pages per App, the desktop button | 1 min | ok |
| 23. GitHub: the operator token's rights | Answered | Repository access; Issues and Pull requests read and write; Contents, Commit statuses, Actions read-only; the two additions | 1 min | ok |
| 24. Who acts as you | Answered | Your dashboard clicks and the non-crew chats of the factory gateway; the roles once they have accounts never; single-login mode until then | 1 min | ok |
| 25. Kiro on a server without a browser | Answered | The device flow, or a Kiro API key instead (a second one on GitHub) | 1 min | ok |
| 26. The own gateway's port | Answered | 5476, or `KIROCREW_PORT` | under 1 min | ok |
| 27. References not explained | Answered | No issue number; a few names only named (`ee-docs/` modules, Kiro credits, `KIROCREW_PORT`) | 1 min | ok |

## The boxes

Run on the stand machine (Amazon Linux 2) in a throwaway HOME, each command as the page writes it.

| Step | What you did | What you saw | How long | Verdict |
|---|---|---|---|---|
| The machine: macOS or Linux | `cat /etc/os-release` | `Amazon Linux`, `VERSION="2"`: the page's Amazon Linux 2 case, `kiro-cli` signed in or a key | under 1 min | ok |
| The machine: `git` 2.31+, `curl`, `unzip` | the three version commands | git 2.47.3, curl 8.3.0, UnZip 6.00 | under 1 min | ok |
| The machine: the code host's program | `gh --version`, `gh auth status`, read twice | First read (2026-12-12 05:27 UTC): gh 2.63.2, signed in as the stand's GitHub account, token scopes `admin:public_key`, `gist`, `read:org`, `repo`, no `workflow`. Between the two reads the account owner ran the page's `gh auth refresh -h github.com -s workflow` himself, in his own terminal, on 2026-12-12. Second read (08:22 UTC): gh 2.63.2, the stand's GitHub account, token scopes `admin:public_key`, `gist`, `read:org`, `repo`, `workflow` | 1 min | ok |
| The machine: `uv` | `uv --version`, the page's installer, a new terminal, `uv --version` | not found; after the installer still not found in the same terminal; in a new terminal (and after `source ~/.local/bin/env`) `uv 0.13.14` | 1 min | ok |
| The machine: a `python3`, 3.9+ | `python3 --version`, then `uv python install --default 3.12`, a new terminal, `python3 --version` | `Python 3.7.16`; uv: "The `--default` option is experimental", "Installed Python 3.12.16 ... (python, python3, python3.12)"; then `Python 3.12.16` | 1 min | ok |
| The machine: Node.js 22.12+ | `node --version` | `v24.14.0` | under 1 min | ok |
| The machine: HTTPS to Kiro Crew's downloads | `curl -fsSI https://download.crew.kiro.dev/cli.sh` | `HTTP/2 200` | under 1 min | ok |
| The machine: on a server, a tunnel | - | not run: no laptop and server pair in this walk | - | - |
| Kiro Crew: your own gateway runs | - | not run: no gateway of the walk was started; a Kiro Crew listens on `127.0.0.1:5476` on this machine | - | - |
| Kiro Crew: the chat you install from is in Trust | - | not run: no gateway of the walk | - | - |
| Kiro Crew: Kiro is signed in | `kiro-cli whoami` in the throwaway HOME | `Not logged in`, as for an empty home; no sign-in and no key were used, so the box was not checked | under 1 min | - |
| Kiro Crew: git reaches the installer's repository | `git ls-remote https://github.com/aws-samples/sample-carrier-software-factory` | in the empty HOME: "could not read Username for 'https://github.com'"; with the `gh` sign-in of the stand's GitHub account and `gh auth setup-git`'s credential helper: `refs/tags/v0.0.1` | 1 min | ok |
| The code host: the repository exists | `gh api repos/<the stand's test repository>` | private, default branch `main` | under 1 min | ok |
| The code host: Maintainer or Owner | the same, `permissions` | `admin: true` | under 1 min | ok |
| The code host: project access tokens | - | does not apply on GitHub, as the page says | - | ok |
| The code host: the checks have a runner | `gh api repos/.../actions/permissions` | `enabled: true`, `allowed_actions: all` | under 1 min | ok |
| The code host: CI on and green | `gh run list --branch main`, `gh workflow list --all` | no run; all five workflows `disabled_manually` (the stand disabled them on its test copy) | 1 min | helped (accepted by the owner, 2026-12-12): the stand's test repository has its CI turned off, so no green run was seen |
| The code host: a Kiro API key | - | not run: no Kiro key is read or made in this walk | - | - |
| The code host: on GitHub, the risk to the key decided | `gh api user`, `gh api repos/.../environments` | a private repository of a user account, no environment `factory`; the decision is the person's and was not made | under 1 min | - |
| The code host: merge settings off | - | does not apply on GitHub, as the page says | - | ok |
| The time: you can stay at the machine | - | the person's own answer; not asked | - | - |
| What you have now | compared the lines with the boxes | true where the boxes were checked; not checked where they were not run | 1 min | - |

No picture was taken: a reading page, and its pictures are unchanged
(`docs/runs/guide-walks/02-before-you-start-pictures.md`).
