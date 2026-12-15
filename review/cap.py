#!/usr/bin/env python3
"""The round cap (#614): whether a review job runs a model on this head at all.

Usage: cap.py --repo <checkout> --ref <target ref> --head <sha>
Prints `run <why>`, or `cap <rounds> <last blocked sha>` and then the open findings of that
round, one line each behind `| `. Exit 0 either way; any error is `run`.

A blocked round is an earlier head of this merge request on which a review job ran a model and
blocked it: the job failed, and its anchors line names findings (`infra` and `unknown`, a lens
that did not run or a review that failed closed, are no round). A job that waited (#612) or
reached the cap prints no anchors line, so it is no round either. The rounds are read from the
forge's jobs, never from a comment: every pipeline of the merge request on GitLab, and on
GitHub every commit of the pull request plus the heads a force push removed (the workflow runs of
its head branch). A history the forge does not answer is `run`: the cap only saves a model run,
and the review then reads the head as without a cap.

With `review.max_blocked_rounds` (default 3) such rounds, the review job runs no model until a
person arms one more round: a comment of a person in `humans` with a `/factory review` line or a
`/factory override ai-review <sha>` line, posted after the round that reached the cap
(fcore.armings). Each arming comment allows one more round. 0 turns the cap off.

The open findings are the Blocking section of the first review model's comment for the last
blocked head: UNTRUSTED text anyone could imitate, printed only to tell the crew and the person
what was left. It decides nothing.
"""

from __future__ import annotations

import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for p in (os.path.join(HERE, ".."), os.path.join(HERE, "..", "factory")):  # vendored, package
    if os.path.isfile(os.path.join(p, "fcore.py")):
        sys.path.insert(0, os.path.abspath(p))
        break

from fcore import ConfigError, ForgeError, armings, parse_config, review_job, ts  # noqa: E402

sys.path.insert(0, HERE)

MAX_LINES = 40


def blocked_rounds(forge, mr, cfg, head: str) -> list[tuple[str, str]]:
    """[(sha, finished)] of the earlier heads a review job blocked, oldest first (by when the
    blocking run finished)."""
    seen: dict[str, str] = {}
    for model in cfg.review_models:
        # Every head, not the newest 20: a cap that forgot the oldest rounds would run again.
        for sha, run in forge.review_runs(mr, review_job(model), finished=True, limit=None):
            if sha == head or run.status == "success":
                continue
            anchors = forge.review_anchors(mr._replace(head=sha), run)
            if not anchors or anchors & {"infra", "unknown"}:
                continue
            when = run.finished or run.started or ""
            if sha not in seen or (when and when < seen[sha]):
                seen[sha] = when
    return sorted(seen.items(), key=lambda kv: kv[1])


def decide(forge, mr, cfg, head: str) -> tuple[str, str]:
    """("run", why) or ("cap", "<rounds> <last blocked sha>")."""
    cap = cfg.max_blocked_rounds
    if cap <= 0:
        return "run", "no round cap (review.max_blocked_rounds is 0)"
    rounds = blocked_rounds(forge, mr, cfg, head)
    if len(rounds) < cap:
        return "run", f"{len(rounds)} blocked round(s), the cap is {cap}"
    reached = ts(rounds[cap - 1][1])
    armed = [c for c in armings(forge.comments(mr), cfg)
             if reached is not None and ts(c.created_at) is not None and ts(c.created_at) > reached]
    if len(rounds) < cap + len(armed):
        return "run", f"{len(rounds)} blocked round(s): a person armed {len(armed)} more"
    return "cap", f"{len(rounds)} {rounds[-1][0]}"


def open_findings(comments, cfg, sha: str) -> list[str]:
    """The Blocking section of the first review model's newest comment for `sha`, as lines."""
    if not cfg.review_models:
        return []
    mark = f"<!-- factory-review {review_job(cfg.review_models[0])} -->"
    found: list[str] = []
    for c in comments or []:
        body = c.body or ""
        if body.split("\n", 1)[0].strip() != mark or f"`{sha}`" not in body or "**Blocking" not in body:
            continue
        section = "**Blocking" + body.split("**Blocking", 1)[1]
        section = re.split(r"\n\*\*Advisory|\n\*\*Found late|\nChecked:|\n<details>", section, maxsplit=1)[0]
        found = [ln.rstrip() for ln in section.splitlines() if ln.strip()]
    return found[:MAX_LINES]


def main(argv: list[str], env=os.environ) -> int:
    ap = argparse.ArgumentParser(prog="cap.py")
    for name in ("--repo", "--ref", "--head"):
        ap.add_argument(name, required=True)
    a = ap.parse_args(argv[1:])
    try:
        import prepare  # noqa: PLC0415 - next to this script

        text = prepare.show(a.repo, a.ref, "factory.yml")
        if text is None:
            print("run the target has no factory.yml")
            return 0
        forge, number = prepare.forge_from_env(env)
        mr, cfg = prepare.forge_context(forge, number, parse_config(text), []) if forge else (None, None)
        if forge is None or mr is None or cfg is None:
            print("run the forge or factory.yml could not be read")
            return 0
        what, detail = decide(forge, mr, cfg, a.head)
        lines = open_findings(forge.comments(mr), cfg, detail.split()[1]) if what == "cap" else []
    except (ForgeError, ConfigError, NotImplementedError, KeyError, ValueError, TypeError, OSError) as e:
        what, detail, lines = "run", f"the earlier rounds could not be read ({type(e).__name__})", []
    print(f"{what} {detail}")
    # Each line behind a `| `: no line of a comment can start a marker line the merger reads
    # (`[FACTORY-ANCHORS] ...`), whatever the comment says.
    for ln in lines:
        print(f"| {ln}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
