Page: docs/guide/11-when-it-goes-wrong/README.md
Do-hash: 898dec2206427258bbb5fb4d4ea791c4525524ae73d775dae46eb896d456ce54
Bundle: none (a reading page; no factory gateway; `carrier` built from this commit in a throwaway HOME)
Trial: 20261212-walk693-r3
Result: reached "What you have now"

The reading walk of this page at `eb13c210` of `crew/butterfly/issue-693`, on 2026-12-12. The
reader was a fresh agent that had read nothing but this page and the walker's brief; it got the
operator's 26 questions and answered each from the page alone, in one sitting of under two
minutes (times per question were not measured). The boxes that need no factory gateway were run
on a stand machine of the operator's (Amazon Linux 2, `python3` 3.7.16, git 2.47.3), each command
in an empty throwaway HOME. Two earlier walks of this page's earlier texts stumbled; the commits of
#693 after them changed the page, and their answers are not this report's.

## The questions

| Step | What you did | What you saw | How long | Verdict |
|---|---|---|---|---|
| 1. Old Python: what you see, and when | Answered from the page | `uv tool install` stops while it builds `carrier`; a build requirement such as `setuptools>=77` needs Python 3.9 or newer; page 03 Step 1 | not measured | ok |
| 2. Old Python: what to do | Answered | The line with `--python 3.12` as the page gives it, `<tag>` from page 03 Step 1; below 3.9 the `python3` box of page 02 | not measured | ok |
| 3. Old Python: how you know it worked | Answered | `Installed 1 executable: carrier`, then `carrier skill` ends without an error and, the first time, says it added `~/.carrier/skills` | not measured | ok |
| 4. Kiro sign-in: what you see | Answered | The install's last line names `agent_not_ready` among other problems, or the Setup page shows the agent-engine problem | not measured | ok |
| 5. Kiro sign-in: is it an error | Answered | Not an error: the empty gateway's normal state, with the install's empty sentence | not measured | ok |
| 6. Kiro sign-in: what to do, and `<name>` | Answered | `carrier kiro-key <name>` in your own terminal with the key in your own `.env`; without it, sign in on the dashboard (`carrier open <name>`) and `carrier restart <name>`; `carrier` alone lists the names | not measured | ok |
| 7. Kiro sign-in: how you know it worked | Answered | `carrier check <name>` no longer names `agent_not_ready` | not measured | ok |
| 8. No git: what you see | Answered | `git_missing` or `No git program was found on this machine.`, while `git --version` prints 2.31 or newer | not measured | ok |
| 9. No git: what to do first, and then | Answered | `carrier restart <name>`, `carrier check <name>`; still `git_missing`: install git as the page 02 box says, restart and check again; then ask your agent; an older git is `git_too_old` | not measured | ok |
| 10. No git: how you know it worked | Answered | `carrier check <name>` no longer names `git_missing` | not measured | ok |
| 11. `workflow`: what you see | Answered | On an existing repository the readiness agent quotes the `push-rights:` line and `gh auth refresh -h github.com -s workflow` before any change; in Step 10 of a new project GitHub refuses the push late | not measured | ok |
| 12. `workflow`: which files | Answered | Any file under `.github/workflows/`, here `.github/workflows/factory.yml` | not measured | ok |
| 13. `workflow`: what to do | Answered | `gh auth refresh -h github.com -s workflow` in your own terminal, `gh auth status`, then tell the agent to start again | not measured | ok |
| 14. `workflow`: how you know it worked | Answered | `gh auth status` lists `workflow` among the token scopes | not measured | ok |
| 15. Readiness PR: what you see | Answered | On GitHub the docs pull request is **Closed**, not merged, right after the checks one merged; the docs branch is still there | not measured | ok |
| 16. Readiness PR: why | Answered | It was opened onto the checks branch, and the merge deleted that branch | not measured | ok |
| 17. Readiness PR: what to do | Answered | Ask the agent to open the docs branch again into the default branch, the default branch brought in first | not measured | ok |
| 18. Readiness PR: how you know it worked | Answered | A new open pull request with the default branch as base and its checks running; not with a readiness of this release | not measured | ok |
| 19. After a reboot: what you see | Answered | The dashboard does not open, no crew works; the install printed the no-user-services line | not measured | ok |
| 20. After a reboot: what to do | Answered | `carrier start <name>` in your own terminal after each stop or reboot | not measured | ok |
| 21. After a reboot: how you know it worked | Answered | `carrier` alone lists `<name>: runs, port <port>, ...`, the dashboard opens again | not measured | ok |
| 22. A failure that is none of the six | Answered | Ask your agent; the start chat of page 03 can read the gateway's own check | not measured | ok |
| 23. Where each one happens | Answered | Page 03 Step 1 (four), page 03 Step 10 and page 04 (`workflow`), page 04 (readiness) | not measured | ok |
| 24. What cannot be followed, or contradicts | Answered | None; three near-misses noted and not counted: quotes cut with `...`, the `workflow` heading on an existing repository, the git fallback after the restart | not measured | ok |
| 25. Words never explained | Answered | `<tag>` and "the start chat" are on page 03; "your own gateway" from context; none needed on this page to act | not measured | ok |
| 26. "What you have now" | Compared each line with the page | All true: six sections with what you see, why and what to do; each names where it happens; four name a box of page 02 | not measured | ok |

## The boxes

Run on the stand machine (Amazon Linux 2) in an empty throwaway HOME, at this commit.

| Step | What you did | What you saw | How long | Verdict |
|---|---|---|---|---|
| Old Python: what you see | `uv tool install --force` of this commit's `carrier/`, no `--python` | exit 1: "Failed to build `carrier-cli` ... No solution found when resolving: `setuptools>=77` ... the current Python version (3.7.16) does not satisfy Python>=3.9" | under 1 min | ok |
| Old Python: the line with `--python 3.12` | the same with `--python 3.12` (from this commit's `carrier/`, not from the GitHub tag) | uv fetched CPython 3.12.11 and printed `Installed 1 executable: carrier` | under 1 min | ok |
| Old Python: `carrier skill` | `carrier skill` | exit 0, the three skills listed; in a HOME with no Kiro Crew of its own it says it skipped the skill path, so the "added" sentence of a first run was not seen | under 1 min | - |
| Old Python: `python3 --version` | `python3 --version` | `Python 3.7.16`; the page 02 box was not followed in this walk | under 1 min | - |
| Kiro sign-in | - | not run: `carrier install`, `kiro-key`, `open`, `restart` and `check` need a factory gateway and a Kiro key; none in this walk | - | - |
| No git | `git --version` | `git version 2.47.3`, in `/usr/bin`; `carrier restart` and `carrier check` not run (no factory gateway) | under 1 min | - |
| `workflow`: the check | `skills/repo-readiness/scripts/push-rights.py --forge github --host github.com --push-url https://github.com/x/y.git .github/workflows/factory.yml`, with a stand-in `gh` whose token scopes are `gist`, `read:org`, `repo` | exit 2: `push-rights: the gh sign-in for github.com lacks the workflow scope (it has: gist, read:org, repo). ...` and `gh auth refresh -h github.com -s workflow`; with no `gh` sign-in at all, exit 3, "the push will tell" | under 1 min | ok |
| `workflow`: the refresh and GitHub's refusal | - | not run: no real sign-in without `workflow` and no push to GitHub in this walk | - | - |
| Readiness PR | - | not run: no closed readiness pull request on GitHub in this walk | - | - |
| After a stop or a reboot | - | not run: no factory gateway was started, stopped or rebooted | - | - |
| What you have now | compared the lines with the page | true of the page; the boxes behind them were checked only where run | under 1 min | - |

No picture was taken: a reading page with no pictures.
