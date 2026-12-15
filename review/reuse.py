#!/usr/bin/env python3
"""Same patch, same verdict (#613): whether a review job may reuse an earlier PASS of its model.

Usage: reuse.py --repo <checkout> --ref <target ref> --head <sha> --base <sha> --job <job>
                --prompt-hash <hash>
Prints one line: `reuse <earlier sha>`, or `run <why>`. Exit 0 either way; any error is `run`.
       reuse.py hash <prompt folder> <checkout> <target ref>
Prints the hash of the prompt folder and the target's review policy (inputs_hash()), for
review.sh's `[FACTORY-PROMPT]` line.
       reuse.py usage <kiro-usage folder> <model> <head> [reused|capped]
Writes the job's usage record when no model ran: 0 credits (usage_record()).

A review job (review.sh) runs no model and passes when an earlier run of the SAME job on this
merge request passed a head whose own diff (from where it left the target) is the same text as
this head's (own_diff(), file by file: every byte, whitespace, context lines and hunk headers
included, but the blob ids), no file of the own diff changed on the target in between, and that
run, into the same target branch, read the same prompt folder and the same target-side
factory.yml, calibration and review rules (its `[FACTORY-PROMPT]` line, inputs_hash()). A merge
of the target branch that changed other files into a passed branch, or a second pipeline on the
same commit, then costs no credits: the reuse is only for a diff that is the same text.

It never reuses when:
- the target is not the default branch: a feature branch's review also follows the default
  branch's policy, which the hash does not cover;
- a person's `/factory override ai-review <this head> ...` stands: the person ruled on this
  head, and the run is that review again (25-convergence.md, rule 8);
- the target branch has no factory.yml (the merge request that adds the factory);
- the merge request's own diff is empty;
- the forge, the earlier head or its log cannot be read.

The earlier runs are read from the forge's jobs, never from a comment: anyone can write one.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for p in (os.path.join(HERE, ".."), os.path.join(HERE, "..", "factory")):  # vendored, package
    if os.path.isfile(os.path.join(p, "fcore.py")):
        sys.path.insert(0, os.path.abspath(p))
        break

from fcore import ConfigError, ForgeError, parse_config, parse_overrides  # noqa: E402

sys.path.insert(0, HERE)


def _git(repo: str, *args: str, stdin: bytes | None = None) -> bytes | None:
    r = subprocess.run(["git", "-C", repo, *args], input=stdin, capture_output=True)
    return r.stdout if r.returncode == 0 else None


def _names_z(repo: str, *args: str) -> list[bytes] | None:
    out = _git(repo, "diff", "--no-renames", "--name-only", "-z", *args)
    return None if out is None else [p for p in out.split(b"\0") if p]


def own_diff(repo: str, base: str, tip: str) -> dict[bytes, str] | None:
    """{path: sha256 of the file's part of `base...tip`}, as review.sh diffs it (plain text),
    byte for byte: whitespace counts (`git patch-id --stable` drops it, and indentation is code:
    review of 74168071), and so do the context lines and the hunk headers with their line
    numbers, so the same hunk at another place is another change (review of 990c91bb). Only the
    `index <blob>..<blob>` line is left out. The paths are the bytes of `--name-only -z`, passed
    back to git undecoded. None: git failed."""
    names = _names_z(repo, f"{base}...{tip}")
    if names is None:
        return None
    out: dict[bytes, str] = {}
    for path in names:
        diff = _git(repo, "diff", "--text", "--no-ext-diff", "--no-textconv", "--no-renames", f"{base}...{tip}",
                    "--", b":(literal)" + path)
        if diff is None:
            return None
        h = hashlib.sha256()
        for line in diff.split(b"\n"):
            if line.startswith(b"index "):
                continue
            h.update(line + b"\n")
        out[path] = h.hexdigest() if diff.strip() else "empty:" + os.urandom(16).hex()
    return out


def same_own_diff(repo: str, base: str, head: str, where: str, sha: str) -> bool:
    """Whether `sha`'s own diff (from `where`, where it left the target) is this head's (from
    `base`), file by file, hunk headers and all (own_diff()). A file the target changed between
    the two merge bases that is also in the own diff gives no reuse: its hunks move, and without
    their places the same edit moved between two blocks of the same context would look the same
    (review of 30ad5f8b). A target change to other files keeps it."""
    if where != base:
        moved = _names_z(repo, where, base)
        own = _names_z(repo, f"{base}...{head}")
        if moved is None or own is None or set(moved) & set(own):
            return False
    ours, theirs = own_diff(repo, base, head), own_diff(repo, where, sha)
    return bool(ours) and ours == theirs


def prompt_hash(folder: str) -> str:
    """One sha256 of every file under the prompt folder: its path and its bytes, in path order."""
    h = hashlib.sha256()
    for root, dirs, files in os.walk(folder):
        dirs.sort()
        for name in sorted(files):
            path = os.path.join(root, name)
            h.update(os.path.relpath(path, folder).encode() + b"\0")
            with open(path, "rb") as fh:
                h.update(fh.read())
            h.update(b"\0")
    return h.hexdigest()


def inputs_hash(folder: str, repo: str, ref: str) -> str:
    """#613: the prompt folder's hash and the target's review policy in one: `factory.yml`, the
    calibration file and the review rules file it names, as `ref` has them ("-" for one that
    is not there). A change to any of them runs the review again (review of 06885992: a reuse
    keyed on the prompt alone passed a head under rules the target had since made stricter)."""
    # The target's name too: a PASS given into another branch is not one into this one (review
    # of 990c91bb: a retarget to the default branch and an empty commit reused it).
    h = hashlib.sha256(prompt_hash(folder).encode() + b"\0" + ref.encode() + b"\0")
    text = _git(repo, "show", f"{ref}:factory.yml")
    paths = ["factory.yml"]
    if text is not None:
        try:
            cfg = parse_config(text.decode("utf-8", "replace"))
            paths += [p for p in (cfg.calibration, cfg.review_rules) if p]
        except (ConfigError, ValueError, TypeError):
            pass
    for p in paths:
        blob = _git(repo, "show", f"{ref}:{p}")
        h.update(p.encode() + b"\0" + (blob if blob is not None else b"-") + b"\0")
    return h.hexdigest()


def decide(forge, mr, cfg, repo: str, ref: str, head: str, base: str, job: str, prompt: str) -> tuple[str, str]:
    """("reuse", earlier sha) or ("run", why)."""
    if forge is None or mr is None or cfg is None:
        return "run", "the forge or factory.yml could not be read"
    # A merge request into a feature branch is judged with the default branch's policy made
    # stricter by the target's (prepare.forge_context), and the hash covers the target's only
    # (review of 7f54b33d): it always runs the review.
    if mr.target != cfg.default_branch:
        return "run", f"the target {mr.target} is not the default branch"
    if any(not o.crew for o in parse_overrides(forge.comments(mr), head, cfg, mr.author)):
        return "run", "a person's override stands at this head"
    if not (_git(repo, "diff", "--name-only", f"{base}...{head}") or b"").strip():
        return "run", "the merge request's own diff is empty"
    for sha, run in forge.review_runs(mr, job):
        if run.status != "success" or forge.review_prompt(mr, run, sha) != prompt:
            continue
        if _git(repo, "cat-file", "-e", f"{sha}^{{commit}}") is None:
            _git(repo, "fetch", "-q", "--depth=50", "origin", sha)
        where = _git(repo, "merge-base", ref, sha)
        if where is None:
            continue
        if same_own_diff(repo, base, head, where.decode().strip(), sha):
            return "reuse", sha
    return "run", "no earlier pass of this job with the same diff and prompt"


def usage_record(env, model: str, head: str, now_ms: int, reason: str = "reused") -> tuple[str, dict]:
    """(file name, record) of a review job that ran no model, for the Factory Costs app: the
    schema kiro-run.sh writes, with 0 credits, metered (the cost is known: no model ran) and
    stop_reason `reason`: `reused` (exit 0), or `capped` (#614, the round cap; exit 1)."""
    if env.get("GITHUB_ACTIONS"):
        job_id = f"{env.get('GITHUB_RUN_ID') or 0}-{env.get('GITHUB_RUN_ATTEMPT') or 1}-{env.get('GITHUB_JOB') or 'job'}"
        forge, name, pipeline = "github", env.get("GITHUB_JOB", ""), env.get("GITHUB_RUN_ID", "")
        mr_iid = ""
        try:
            import json  # noqa: PLC0415

            with open(env["GITHUB_EVENT_PATH"], encoding="utf-8") as fh:
                mr_iid = str((json.load(fh).get("pull_request") or {}).get("number") or "")
        except (KeyError, OSError, ValueError, AttributeError):
            pass
    else:
        job_id = env.get("CI_JOB_ID") or "local"
        forge, name, pipeline = "gitlab", env.get("CI_JOB_NAME", ""), env.get("CI_PIPELINE_ID", "")
        mr_iid = env.get("CI_MERGE_REQUEST_IID", "")
    return f"{job_id}-review.json", {
        "schema": "kirocrew.ci-usage/v1", "step": "review", "forge": forge, "job_id": job_id,
        "job_name": name, "pipeline_id": pipeline, "mr_iid": mr_iid, "commit": head,
        "session_id": "", "model": model, "credits": 0, "metered": True, "agent_ms": 0, "wall_ms": 0,
        "started_at_ms": now_ms, "finished_at_ms": now_ms, "exit_code": 0 if reason == "reused" else 1, "stop_reason": reason,
    }


def write_usage(folder: str, env, model: str, head: str, reason: str = "reused") -> str:
    import json  # noqa: PLC0415
    import time  # noqa: PLC0415

    name, rec = usage_record(env, model, head, int(time.time() * 1000), reason)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=1)
    return path


def main(argv: list[str], env=os.environ) -> int:
    if len(argv) > 1 and argv[1] == "hash":
        # reuse.py hash <prompt folder> <checkout> <target ref>
        print(inputs_hash(argv[2], argv[3], argv[4]))
        return 0
    if len(argv) > 1 and argv[1] == "usage":
        # reuse.py usage <kiro-usage folder> <model> <head> [reused|capped]
        reason = argv[5] if len(argv) > 5 and argv[5] in ("reused", "capped") else "reused"
        print(f"reuse: review {argv[3]} 0 credits, no model ran ({reason}) -> "
              f"{write_usage(argv[2], env, argv[3], argv[4], reason)}")
        return 0
    ap = argparse.ArgumentParser(prog="reuse.py")
    for name in ("--repo", "--ref", "--head", "--base", "--job", "--prompt-hash"):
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
        what, detail = decide(forge, mr, cfg, a.repo, a.ref, a.head, a.base, a.job, a.prompt_hash)
    except (ForgeError, ConfigError, NotImplementedError, KeyError, ValueError, TypeError, OSError) as e:
        what, detail = "run", f"the earlier runs could not be read ({type(e).__name__})"
    print(f"{what} {detail}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
