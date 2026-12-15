#!/usr/bin/env python3
"""Check, before Remediate changes anything, that the forge sign-in can push the plan.

Usage: push-rights.py --forge github|gitlab [--host <host>] [--push-url <url>] <path> [<path> ...]
       push-rights.py --forge github|gitlab [--host <host>] [--push-url <url>] -   (paths on stdin)

The paths are the files the accepted plan items will change, relative to the repository root.
`--push-url` is the address the branch will be pushed to; without it, the push address of
`origin` in the current directory (`git remote get-url --push origin`). A push over SSH
(`git@host:...`, `ssh://...`) is authenticated by the SSH key, not by the CLI's token, so the
token's scopes do not decide it: the script says so and exits 0 (review of !700).

- GitHub (`gh`): a change under `.github/workflows/` needs the `workflow` scope; without it
  GitHub refuses the push, after the work is done. Read from `gh auth status --hostname <host>`,
  its "Token scopes:" line. No path under `.github/workflows/`: nothing to check.
- GitLab (`glab`): every push needs `write_repository` (or `api`). Read from the token itself
  (`glab api --hostname <host> personal_access_tokens/self`, its `scopes`).

Exit 0: the right is there, or nothing needs it. Exit 2: the right is missing; the one command
that adds it is printed, and Remediate stops before its first change. Exit 3: the rights could
not be read (not signed in, a token kind that lists no scopes); what was read is printed, and
Remediate says so and goes on, since the push itself will tell. Standard library only.
"""
from __future__ import annotations

import json
import subprocess
import sys

WORKFLOWS = ".github/workflows/"
GITLAB_PUSH = ("write_repository", "api")


def _run(cmd: list[str]) -> tuple[int, str]:
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 127, str(exc)
    # `gh auth status` writes to stderr on older releases and to stdout on newer ones.
    return done.returncode, (done.stdout or "") + (done.stderr or "")


def over_ssh(url: str) -> bool:
    """Whether a push address is SSH: `ssh://...`, `git+ssh://...` or scp-like `user@host:path`."""
    url = url.strip()
    if url.startswith(("ssh://", "git+ssh://", "ssh+git://")):
        return True
    return "://" not in url and "@" in url.split(":", 1)[0] and ":" in url


def push_url(given: str) -> str:
    if given:
        return given
    code, out = _run(["git", "remote", "get-url", "--push", "origin"])
    return out.strip().splitlines()[0] if code == 0 and out.strip() else ""


def needs_workflow(paths: list[str]) -> list[str]:
    """The paths under `.github/workflows/`, with a leading `./` allowed."""
    return [p for p in paths if (p[2:] if p.startswith("./") else p).startswith(WORKFLOWS)]


def github_scopes(text: str) -> list[str] | None:
    """The scopes of the "Token scopes:" line of `gh auth status`, or None when it has none."""
    for line in text.splitlines():
        if "Token scopes:" in line:
            rest = line.split("Token scopes:", 1)[1]
            return [s.strip().strip("'\"") for s in rest.split(",") if s.strip().strip("'\"")]
    return None


def check_github(host: str, paths: list[str]) -> int:
    workflows = needs_workflow(paths)
    if not workflows:
        print(f"push-rights: no change under {WORKFLOWS}; the workflow scope is not needed")
        return 0
    code, out = _run(["gh", "auth", "status", "--hostname", host])
    scopes = github_scopes(out)
    if scopes is None:
        print(f"push-rights: could not read the scopes of the gh sign-in for {host} "
              f"(gh auth status exit {code}). The plan changes {', '.join(workflows)}, "
              "which needs the workflow scope; the push will tell.")
        return 3
    if "workflow" in scopes:
        print(f"push-rights: the gh sign-in for {host} has the workflow scope")
        return 0
    print(f"push-rights: the gh sign-in for {host} lacks the workflow scope "
          f"(it has: {', '.join(scopes) or 'none'}). The plan changes {', '.join(workflows)}, "
          "and GitHub refuses that push without it. Run this first, then start again:")
    print(f"gh auth refresh -h {host} -s workflow")
    return 2


def check_gitlab(host: str) -> int:
    code, out = _run(["glab", "api", "--hostname", host, "personal_access_tokens/self"])
    try:
        scopes = json.loads(out).get("scopes") if code == 0 else None
    except (ValueError, AttributeError):
        scopes = None
    if not isinstance(scopes, list):
        print(f"push-rights: could not read the scopes of the glab sign-in for {host} "
              f"(glab api exit {code}); the push will tell.")
        return 3
    if any(s in scopes for s in GITLAB_PUSH):
        print(f"push-rights: the glab sign-in for {host} can push ({', '.join(scopes)})")
        return 0
    print(f"push-rights: the glab sign-in for {host} cannot push (its token has: "
          f"{', '.join(scopes) or 'none'}; a push needs write_repository). Sign in with a token "
          "that has write_repository, then start again:")
    print(f"glab auth login --hostname {host}")
    return 2


def main(argv: list[str]) -> int:
    args = argv[1:]
    forge, host, url, paths = "", "", "", []
    while args:
        a = args.pop(0)
        if a == "--forge" and args:
            forge = args.pop(0)
        elif a == "--host" and args:
            host = args.pop(0)
        elif a == "--push-url" and args:
            url = args.pop(0)
        elif a == "-":
            paths += [ln.strip() for ln in sys.stdin if ln.strip()]
        else:
            paths.append(a)
    if forge in ("github", "gitlab"):
        url = push_url(url)
        if url and over_ssh(url):
            print(f"push-rights: the branch is pushed over SSH ({url}); the SSH key decides that "
                  "push, not the CLI's token, so its scopes are not checked")
            return 0
    if forge == "github":
        return check_github(host or "github.com", paths)
    if forge == "gitlab":
        return check_gitlab(host or "gitlab.com")
    print("usage: push-rights.py --forge github|gitlab [--host <host>] <path> ... | -", file=sys.stderr)
    return 64


if __name__ == "__main__":
    sys.exit(main(sys.argv))
