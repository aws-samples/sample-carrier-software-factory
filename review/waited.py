"""#612: whether this review job waits for the first review of the head.

    python3 waited.py <this job> <first job> <head sha>

The review models run in the order of ``review.models``: the second model's job starts after
the first one's ends (CI ``needs``). When the first one BLOCKED this head, the second runs no
model: it prints ``wait`` and review.sh writes ``[FACTORY-WAITED] <head> <first job>``. The
merger reads that as "blocked by the first review" (``fcore.check_mr``), and once the first
one no longer blocks (an override released it, or its retry passed) it retries this job, once:
an attempt after the first one always prints ``run``.

Prints ``run`` or ``wait``. Anything it cannot read prints ``run``: the review then runs, as
before #612, which costs credits and never lets a head merge without a verdict.

- GitLab: the jobs of this pipeline (``CI_PIPELINE_ID``, with retried ones) through the read
  token, as tier.py reads the forge. The first job blocked when its newest attempt failed and
  is not allowed to fail (a BLOCK exits 1; a skip exits 0, an infra failure exits 4, allowed),
  and gave no verdict when GitLab skipped or cancelled it (the job runs with ``when: always``,
  so it also starts after a failed factory-tier). An earlier attempt of this job in the
  pipeline means this one is the retry.
- GitHub: ``FACTORY_FIRST_VERDICT``, the first job's ``verdict`` output, which review.sh sets to
  ``block`` on a BLOCK verdict only. GitHub reports every exit but 0 as ``failure``, so the job's
  result cannot tell a block from an infra failure (4), after which the second review must run
  (the merger merges on one infra failure beside one pass, #23). ``GITHUB_RUN_ATTEMPT`` above 1
  means a re-run.
"""

from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for p in (os.path.join(HERE, ".."), os.path.join(HERE, "..", "factory")):  # vendored, package
    if os.path.isfile(os.path.join(p, "fcore.py")):
        sys.path.insert(0, os.path.abspath(p))
        break


def gitlab(me: str, first: str, env=os.environ, transport=None) -> str:
    import tier  # noqa: PLC0415 - next to fcore.py

    forge, _number = tier.forge_from_env(env, transport)
    jobs = forge.http.pages(f"{forge.p}/pipelines/{env['CI_PIPELINE_ID']}/jobs?include_retried=true")
    own = str(env.get("CI_JOB_ID") or "")
    if any(j.get("name") == me and str(j.get("id")) != own for j in jobs):
        return "run"   # an earlier attempt of this job: this one is the retry
    firsts = [j for j in jobs if j.get("name") == first]
    if not firsts:
        return "run"
    newest = max(firsts, key=lambda j: int(j.get("id") or 0))
    status = newest.get("status")
    # A first job GitLab skipped or cancelled (a job it needs failed, factory-tier for one) gave
    # no verdict either: no model runs here, and the merger holds the head on what failed.
    blocked = (status == "failed" and not newest.get("allow_failure")) or status in ("skipped", "canceled")
    return "wait" if blocked else "run"


def github(env=os.environ) -> str:
    try:
        attempt = int(env.get("GITHUB_RUN_ATTEMPT") or "1")
    except ValueError:
        attempt = 1
    if attempt > 1:
        return "run"
    return "wait" if env.get("FACTORY_FIRST_VERDICT") == "block" else "run"


def decide(me: str, first: str, env=os.environ, transport=None) -> str:
    if not first or first == me:
        return "run"
    try:
        if env.get("GITLAB_CI"):
            return gitlab(me, first, env, transport)
        if env.get("GITHUB_ACTIONS"):
            return github(env)
    except Exception as e:  # noqa: BLE001 - unreadable: the review runs
        print(f"waited.py: could not read the first review ({type(e).__name__}): the review runs", file=sys.stderr)
    return "run"


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    print(decide(sys.argv[1], sys.argv[2]))
