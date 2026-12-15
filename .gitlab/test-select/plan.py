"""Which checks a merge request's pipeline runs (#134), decided before any of them starts.

    python3 .gitlab/test-select/plan.py checks --out plan          # factory-plan
    python3 .gitlab/test-select/plan.py replay --out plan-replay   # factory-replay-plan

GitLab has no status a running job can end in that says "skipped", so a check that is not needed
must not be created: one that starts and exits 0 shows green, and one allowed to fail shows
yellow, for work it never did. `checks` reads the jobs of `.gitlab/checks.yml` and writes into --out:

- `child.yml`: the child pipeline the `checks` job starts, with only the jobs that are needed;
- `plan.json`: every check, `run` true or false, and why (the merger reads it, #134); for a job
  whose selection read a test map, `map`: which map of which branch, and its age (#720);
- `selected-<job>.txt`: the node ids a job's selection picked (`PLAN_SELECTED` names it,
  relative to the project folder).

`replay` writes `replay.yml`, the same for the `replay` job and `.gitlab/replay.yml`, and
`replay-plan.json`. It runs after factory-tier: when the tier does not need `factory-replay`
(FACTORY_CHECKS) or the merge request is out of the factory's scope (FACTORY_IN_SCOPE=0), the
child has only `no-check-needed`.

A check is needed unless the merge request changes nothing in its zone (EE_ZONE / EE_NOT_ZONE in
its variables) or its selection (SELECT_JOB, `.gitlab/test-select/selection.py`) picks no test.
When the changed paths cannot be read, or the merge request changes the CI itself, every check
runs with every test. A job with OS_MARKERS (ee-install, #416) runs its [Darwin] test variants
only when the change can reach code that branches on the OS (`os_reach`); otherwise the child
sets IR_EE_TEST_SYSTEMS=Linux for it, and plan.json's `systems` and `why` say so. A job with
INSTALL_TESTS (ee-install, #709) selects its test files by the changed files (`install_select`):
plan.json's `files` says why for each; with a part of the set it runs as one job, with the
whole set in its `parallel` parts. Of the replay, the merger part and the comparison always run; the triage
part only when the triage prompt or a tier's label or triage text differs from the default
branch's, and the review part only when review/prompt does (what tools/factory_replay.py would
otherwise find unchanged at run time); every part when the merge request changes the CI. A push to the default branch does not plan: it runs
`.gitlab/checks.yml` itself.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
# A change to what plans or defines the checks runs them all; so does one to the packages every
# check installs (factory/requirements-ci.txt, #622).
CI_FILES = re.compile(r"^(\.gitlab-ci\.yml|\.gitlab/checks\.yml|\.gitlab/replay\.yml|\.gitlab/test-select/.*|\.gitlab/ee-ui/trusted\.py|factory/requirements-ci\.txt)$")
# What the jobs of a child pipeline read of the merge request. A child pipeline gets none of the
# CI_MERGE_REQUEST_* variables, and its CI_PIPELINE_SOURCE is `parent_pipeline`; the jobs' scripts
# read these as on a merge request pipeline. A YAML variable overrides a predefined one.
FORWARD = ("CI_MERGE_REQUEST_IID", "CI_MERGE_REQUEST_DIFF_BASE_SHA", "CI_MERGE_REQUEST_LABELS",
           "CI_MERGE_REQUEST_TARGET_BRANCH_NAME", "CI_MERGE_REQUEST_SOURCE_BRANCH_NAME",
           "CI_MERGE_REQUEST_DESCRIPTION", "CI_MERGE_REQUEST_DESCRIPTION_IS_TRUNCATED")
EMPTY_JOB = "no-check-needed"
TRIAGE_PROMPT = ".factory/triage-prompt.md"
REVIEW_PROMPTS = "review/prompt"


def changed_paths(env) -> list[str] | None:
    """The merge request's changed paths; None when they cannot be read."""
    base = env.get("CI_MERGE_REQUEST_DIFF_BASE_SHA", "")
    if not base:
        return None
    subprocess.run(["git", "fetch", "-q", "--depth=1", "origin", base], capture_output=True, check=False)
    r = subprocess.run(["git", "diff", "--name-only", base, "HEAD"], capture_output=True, text=True)
    paths = r.stdout.split("\n") if r.returncode == 0 else []
    paths = [p for p in paths if p]
    return paths or None


def jobs_of(checks: dict) -> dict[str, dict]:
    return {k: v for k, v in checks.items() if not k.startswith(".") and isinstance(v, dict)}


def templates_of(checks: dict) -> dict[str, dict]:
    return {k: v for k, v in checks.items() if k.startswith(".")}


def triage_texts(prompt: str, rules: str) -> tuple[str, dict]:
    """What the triage replay depends on, as tools/factory_replay.py's triage_texts reads it:
    the prompt, and each tier's key, label and `triage`."""
    tiers = (yaml.safe_load(rules) or {}).get("tiers") or {}
    return prompt, {k: [(t or {}).get("label"), (t or {}).get("triage")] for k, t in tiers.items()}


def show(ref: str, path: str) -> str | None:
    r = subprocess.run(["git", "show", f"{ref}:{path}"], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def default_ref(env) -> str | None:
    """The default branch's tip, fetched by its full name (a tag of its name must not stand in)."""
    branch = env.get("CI_DEFAULT_BRANCH", "")
    ref = f"refs/remotes/origin/{branch}"
    r = subprocess.run(["git", "fetch", "-q", "--depth=1", "origin", f"+refs/heads/{branch}:{ref}"],
                       capture_output=True, check=False)
    return ref if branch and r.returncode == 0 else None


def replay_plan(jobs: dict[str, dict], base: str | None, read=show, same_tree=None,
                paths: list[str] | None = None, env=None) -> dict[str, dict]:
    """{job: {run, why}} for .gitlab/replay.yml: the triage and review parts only with something
    to replay; the others always. *base* is the default branch's ref; None: everything runs.
    Nothing runs when the tier does not need factory-replay or the merge request is out of the
    factory's scope (factory-tier's FACTORY_CHECKS and FACTORY_IN_SCOPE in *env*)."""
    env = env if env is not None else {}
    checks = env.get("FACTORY_CHECKS", "").split(",")
    if env.get("FACTORY_IN_SCOPE") == "0" or "factory-replay" not in checks:
        why = ("out of the factory's scope" if env.get("FACTORY_IN_SCOPE") == "0"
               else f"factory-replay is not a check of {env.get('FACTORY_TIER') or 'this tier'}")
        return {name: {"run": False, "why": why, "selected": "none"} for name in jobs}
    ci = [p for p in paths or [] if CI_FILES.match(p)]
    if ci:
        return {name: {"run": True, "why": f"changes {ci[0]}: every part", "selected": "all"} for name in jobs}
    def tree_same(path):
        r = subprocess.run(["git", "diff", "--quiet", base, "HEAD", "--", path], capture_output=True)
        return r.returncode == 0
    same_tree = same_tree or tree_same
    plan = {}
    for name in jobs:
        if base is None:
            plan[name] = {"run": True, "why": "the default branch cannot be read: every part", "selected": "all"}
        elif name == "factory-replay-triage":
            new = (read("HEAD", TRIAGE_PROMPT), read("HEAD", "factory.yml"))
            old = (read(base, TRIAGE_PROMPT), read(base, "factory.yml"))
            changed = None in new + old or triage_texts(*new) != triage_texts(*old)
            plan[name] = ({"run": True, "why": "the triage prompt or a tier's text changes", "selected": "all"}
                          if changed else
                          {"run": False, "why": "no triage text changes", "selected": "none"})
        elif name == "factory-replay-review":
            plan[name] = ({"run": False, "why": "no review prompt changes", "selected": "none"}
                          if same_tree(REVIEW_PROMPTS) else
                          {"run": True, "why": "a review prompt changes", "selected": "all"})
        else:
            plan[name] = {"run": True, "why": "always, for a merge request that can be T5", "selected": "all"}
    return plan


def in_zone(spec: dict, paths: list[str]) -> str | None:
    """The first changed path in the job's zone; None: none is. A job without a zone has every path."""
    var = spec.get("variables") or {}
    zone, not_zone = var.get("EE_ZONE"), var.get("EE_NOT_ZONE")
    if not zone and not not_zone:
        return paths[0]
    for p in paths:
        if (zone and re.search(zone, p)) or (not_zone and not re.search(not_zone, p)):
            return p
    return None


# #416: files that hold no code, so no branch on the OS: their changes never need [Darwin].
NOT_CODE = re.compile(r"(\.(md|txt|json|toml|lock|svg|png)|(^|/)(CORE|UPSTREAM))$")
NEAR = 20            # the lines around a changed line outside a function
LONGEST = 400        # a longer "function" is read as its NEAR lines instead
SH_FUNC = re.compile(r"^[A-Za-z_][\w:.-]*\s*\(\)\s*\{")
PY_TOP = re.compile(r"^(async\s+def|def|class)\s")
OS_ALL = "Darwin,Linux"


def changed_lines(base: str, path: str) -> tuple[list[int], list[int]] | None:
    """(the base's removed line numbers, the head's added ones) of *path*; None: no diff."""
    r = subprocess.run(["git", "diff", "-U0", "--no-color", base, "HEAD", "--", path],
                       capture_output=True, text=True)
    if r.returncode != 0:
        return None
    old: list[int] = []
    new: list[int] = []
    for m in re.finditer(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", r.stdout, re.M):
        a, b, c, d = int(m[1]), int(m[2] or 1), int(m[3]), int(m[4] or 1)
        old += range(a, a + b)
        new += range(c, c + d)
    return old, new


def around(lines: list[str], n: int, path: str) -> str:
    """The text line *n* (1-based) is read in: the shell function or the top-level Python def or
    class it is in, else the NEAR lines around it."""
    i = max(0, min(n - 1, len(lines) - 1))
    window = "\n".join(lines[max(0, i - NEAR):i + NEAR + 1])
    py = path.endswith(".py")
    if py and lines[i][:1] not in ("", " ", "\t", "#", "@", ")", "]", "}") and not PY_TOP.match(lines[i]):
        return window   # the line is top-level code itself, even right after a def
    start = None
    for j in range(i, -1, -1):
        line = lines[j]
        if (PY_TOP if py else SH_FUNC).match(line):
            start = j
            break
        if j < i and (line.startswith("}") if not py else
                      line[:1] not in ("", " ", "\t", "#", "@", ")", "]", "}")):
            return window   # top-level code: no function around the line
    if start is None:
        return window
    end = start + 1
    while end < len(lines) and not (lines[end].startswith("}") if not py else
                                    lines[end][:1] not in ("", " ", "\t", "#", ")", "]", "}")):
        end += 1
    if end - start > LONGEST:
        return window
    return "\n".join(lines[start:end + 1])


def os_reach(spec: dict, paths: list[str], base: str | None, read=None, diff=None) -> tuple[bool, str]:
    """(whether the [Darwin] variants run, why) for a job with OS_MARKERS (#416): yes for a
    changed path of OS_ALWAYS, for a diff that cannot be read, or for a changed line of code (on
    either side) whose function or neighbourhood (`around`) names a marker."""
    var = spec.get("variables") or {}
    markers, always = re.compile(var["OS_MARKERS"]), var.get("OS_ALWAYS")
    zone = var.get("EE_ZONE")
    read, diff = read or show, diff or changed_lines
    if not base:
        return True, "the merge request's base cannot be read"
    for p in paths:
        if zone and not re.search(zone, p):
            continue
        if always and re.search(always, p):
            return True, f"changes {p}"
        if NOT_CODE.search(p):
            continue
        lines = diff(base, p)
        if lines is None:
            return True, f"the diff of {p} cannot be read"
        for ref, numbers in ((base, lines[0]), ("HEAD", lines[1])):
            text = read(ref, p) if numbers else None
            if text is None:
                continue
            split = text.split("\n")
            for n in numbers:
                m = markers.search(around(split, n, p))
                if m:
                    return True, f"{p}:{n} ({'base' if ref == base else 'head'}) is near `{m[0]}`"
    return False, "no changed line of code is near an OS branch"


# #709: ee-install. Its tests start the installer as a process, so a line map does not see what
# they run: a change of code in the zone (INSTALL_CODE) runs every test. A changed test file runs
# itself; another file of the tests (conftest.py, a helper) runs every test. Any other changed file
# (a document, an example, a file of testenv/) runs the test files whose source names it or a
# folder it is in, as a path relative to the app (`docs/modules`, `"testenv" / "trial"` too).
_JOIN = re.compile(r"[\"']\s*/\s*[\"']")


def _names(src: str, rel: str) -> bool:
    """Whether test source *src* names *rel* (a path relative to the app) or a folder it is in."""
    src = _JOIN.sub("/", src)
    base = rel.rsplit("/", 1)[-1]
    if re.search(r"[\"']" + re.escape(base) + r"[\"']", src):
        return True
    parts = rel.split("/")
    token = lambda s: re.search(r"(?<![\w.-])" + re.escape(s) + r"(?![\w.-])", src)  # noqa: E731
    if token(rel):
        return True
    # A folder at the app's top alone (`docs`, `testenv`) names half the app: not read as naming it.
    return any(token("/".join(parts[:n])) for n in range(len(parts) - 1, 1, -1))


# #775: the radar's code and the built UI (INSTALL_READ) are read by a few tests, not started as a
# process: a changed file there runs the test files whose source names that very file (its path
# from the app, joins of quoted parts too) and those that name the folder itself, which read the
# whole tree. A file that names another file of the folder, or a folder above it, is not run for it.
def _names_file(src: str, rel: str) -> bool:
    """Whether test source *src* names the file *rel* (a path relative to the app) itself."""
    return bool(re.search(r"(?<![\w.-])" + re.escape(rel) + r"(?![\w.-])", _JOIN.sub("/", src)))


def _names_tree(src: str, tree: str) -> bool:
    """Whether test source *src* names the folder *tree* itself, not only a path inside it."""
    return bool(re.search(r"(?<![\w./-])" + re.escape(tree) + r"(?![\w./-])", _JOIN.sub("/", src)))


def read_tree(spec: dict, rel: str) -> str | None:
    """The folder of INSTALL_READ that *rel* (a path relative to the app) is in, else None."""
    trees = ((spec.get("variables") or {}).get("INSTALL_READ") or "").split()
    return next((t for t in trees if rel.startswith(t.rstrip("/") + "/")), None)


def install_select(spec: dict, paths: list[str], root: str = ".") -> tuple[str | list[str], dict[str, str]]:
    """("all" | "none" | the test files, relative to the app, {changed path: why}) for a job with
    INSTALL_TESTS. Only the paths in the job's zone are read; the label `tests::full` is read by
    the caller."""
    var = spec.get("variables") or {}
    tests = var["INSTALL_TESTS"].rstrip("/")
    app = tests.rsplit("/tests/", 1)[0]
    code, zone = var.get("INSTALL_CODE"), var.get("EE_ZONE")
    files = sorted(f for f in os.listdir(os.path.join(root, tests)) if f.startswith("test_") and f.endswith(".py"))
    helpers = sorted(f for f in os.listdir(os.path.join(root, tests)) if f.endswith(".py") and f not in files)

    def src(name):
        try:
            with open(os.path.join(root, tests, name), encoding="utf-8") as fh:
                return fh.read()
        except OSError:
            return ""
    texts = {f: src(f) for f in files + helpers}
    why: dict[str, str] = {}
    picked: set[str] = set()
    every = False
    for path in paths:
        if zone and not re.search(zone, path):
            continue
        tree = read_tree(spec, path[len(app) + 1:]) if path.startswith(app + "/") else None
        if tree:
            rel = path[len(app) + 1:]
            if any(_names_file(texts[h], rel) or _names_tree(texts[h], tree) for h in helpers):
                why[path] = "read by a helper of the tests: every test"
                every = True
                continue
            own = [f for f in files if _names_file(texts[f], rel)]
            whole = [f for f in files if f not in own and _names_tree(texts[f], tree)]
            said = [*([f"names it: {', '.join(own)}"] if own else []),
                    *([f"reads {tree}: {', '.join(whole)}"] if whole else [])]
            why[path] = (f"read, not run, by its tests; {'; '.join(said)}" if said
                         else f"read, not run, by its tests; no test file names it or {tree}")
            picked.update(own + whole)
        elif code and re.search(code, path):
            why[path] = "code the tests run as a process: every test"
            every = True
        elif path.startswith(tests + "/"):
            name = path[len(tests) + 1:]
            if name in files:
                why[path] = "a test file: runs itself"
                picked.add(name)
            else:
                why[path] = "a file of the tests that is not a test file: every test"
                every = True
        else:
            rel = path[len(app) + 1:] if path.startswith(app + "/") else path
            if any(_names(texts[h], rel) for h in helpers):
                why[path] = "named by a helper of the tests: every test"
                every = True
                continue
            hit = [f for f in files if _names(texts[f], rel)]
            why[path] = (f"named by {', '.join(hit)}" if hit else "no test file names it or a folder it is in")
            picked.update(hit)
    if every:
        return "all", why
    if not picked:
        return "none", why
    return [f"{tests[len(app) + 1:]}/{f}" for f in sorted(picked)], why


def run_selection(job: str, out: str) -> tuple[str, str, str]:
    """("all" | "none" | the ids file, its log's last line, its MAP line or "") from selection.py."""
    r = subprocess.run([sys.executable, os.path.join(HERE, "selection.py"), "--job", job, "--out", out],
                       capture_output=True, text=True)
    sys.stdout.write(r.stdout)
    lines = r.stdout.strip().split("\n")
    last = (lines or [""])[-1]
    # #720: the map the selection read, and its age: plan.json names it.
    used = next((ln[len("MAP "):] for ln in lines if ln.startswith("MAP ")), "")
    if last == "SELECT none":
        return "none", last, used
    if last.startswith("SELECT ") and last != "SELECT all" and os.path.isfile(out):
        return out, last, used
    return "all", last or f"selection.py exited {r.returncode}", used


def decide(jobs: dict[str, dict], paths: list[str] | None, select=None,
           out_dir: str = "plan", base: str | None = None, reach=None, labels: str = "") -> dict[str, dict]:
    """{job: {run, why, selected}} for every job of `.gitlab/checks.yml`; with `systems` too for
    a job with OS_MARKERS (#416). *base*: the merge request's diff base, for `os_reach`."""
    plan = _decide(jobs, paths, select or run_selection, out_dir, labels)
    reach = reach or (lambda spec, ps: os_reach(spec, ps, base))
    ci = [p for p in paths or [] if CI_FILES.match(p)]
    for name, spec in jobs.items():
        p = plan[name]
        if not (spec.get("variables") or {}).get("OS_MARKERS"):
            continue
        if not p["run"] or paths is None or ci:
            p["systems"] = OS_ALL if p["run"] else ""
            continue
        darwin, why = reach(spec, paths)
        p["systems"] = OS_ALL if darwin else "Linux"
        p["why"] += f"; [Darwin] variants: {'run' if darwin else 'not needed'}, {why}"
    return plan


def _install_plan(name: str, spec: dict, paths: list[str], hit: str, out_dir: str, labels: str) -> dict:
    """plan.json's entry for a job with INSTALL_TESTS (#709)."""
    if "tests::full" in labels.split(","):
        return {"run": True, "why": "the label tests::full: every test", "selected": "all"}
    try:
        selected, files = install_select(spec, paths)
    except OSError as e:
        return {"run": True, "why": f"the tests cannot be read ({e.strerror}): every test", "selected": "all"}
    if selected == "none":
        return {"run": False, "why": f"no test of {name} names what the merge request changes",
                "selected": "none", "files": files}
    if selected == "all":
        return {"run": True, "why": f"changes {hit}: every test", "selected": "all", "files": files}
    out = os.path.join(out_dir, f"selected-{name}.txt")
    os.makedirs(out_dir, exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        fh.write("\n".join(selected) + "\n")
    return {"run": True, "why": f"changes {hit}: {len(selected)} test files ({', '.join(selected)})",
            "selected": out, "files": files}


def _decide(jobs: dict[str, dict], paths: list[str] | None, select, out_dir: str, labels: str = "") -> dict[str, dict]:
    plan = {}
    ci = [p for p in paths or [] if CI_FILES.match(p)]
    for name, spec in jobs.items():
        if paths is None:
            plan[name] = {"run": True, "why": "the changed paths cannot be read: every test", "selected": "all"}
            continue
        if ci:
            plan[name] = {"run": True, "why": f"changes {ci[0]}: every test", "selected": "all"}
            continue
        hit = in_zone(spec, paths)
        if hit is None:
            plan[name] = {"run": False, "why": f"changes nothing in {name}'s area", "selected": "none"}
            continue
        if (spec.get("variables") or {}).get("INSTALL_TESTS"):
            plan[name] = _install_plan(name, spec, paths, hit, out_dir, labels)
            continue
        sel_job = (spec.get("variables") or {}).get("SELECT_JOB")
        if not sel_job:
            plan[name] = {"run": True, "why": f"changes {hit}", "selected": "all"}
            continue
        got = select(sel_job, os.path.join(out_dir, f"selected-{name}.txt"))
        selected, line = got[0], got[1]
        if selected == "none":
            plan[name] = {"run": False, "why": f"no test of {name} reads what the merge request changes",
                          "selected": "none"}
        else:
            what = "every test" if selected == "all" else line.removeprefix("SELECT ") + " selected tests"
            plan[name] = {"run": True, "why": f"changes {hit}: {what}", "selected": selected}
        if len(got) > 2 and got[2]:
            plan[name]["map"] = got[2]   # #720: which map, of which branch, how old
    return plan


def child(jobs: dict[str, dict], plan: dict[str, dict], env, templates: dict | None = None) -> dict:
    """The child pipeline: the needed jobs, run as on a merge request pipeline."""
    out: dict = {"variables": {k: {"value": env.get(k, ""), "expand": False} for k in FORWARD}}
    out["variables"]["CI_PIPELINE_SOURCE"] = {"value": "merge_request_event", "expand": False}
    # The parent's `default:` does not reach a child: without it a new push would not cancel
    # the running checks (workflow: auto_cancel: on_new_commit: interruptible).
    out["default"] = {"interruptible": True}
    out["variables"]["PLAN_RUNS"] = {"value": ",".join(n for n in jobs if plan[n]["run"]), "expand": False}
    # The hidden jobs the needed ones extend; an anchor's text block is no job and stays out.
    out.update({k: v for k, v in (templates or {}).items() if isinstance(v, dict)})
    for name, spec in jobs.items():
        p = plan[name]
        if not p["run"]:
            continue
        j = dict(spec)
        # The child is created only for the merge request; a job without rules would not be.
        j["rules"] = [{"when": "on_success"}]
        j["variables"] = {**(spec.get("variables") or {}), "PLAN_SELECTED": p["selected"]}
        if p["selected"] != "all" and "parallel" in j:
            del j["parallel"]   # #709: a part of the set runs as one job; the whole set in its parts
        if p.get("systems") == "Linux":
            j["variables"]["IR_EE_TEST_SYSTEMS"] = "Linux"   # #416: the tests' `factory` fixture
        if p["selected"] != "all":
            # The ids file is factory-plan's artifact in the parent pipeline.
            j["needs"] = [{"pipeline": env.get("CI_PIPELINE_ID", ""), "job": "factory-plan", "artifacts": True}]
        out[name] = j
    if not any(plan[n]["run"] for n in jobs):
        # A child pipeline needs a job. This one only says that no check is needed, and why.
        lines = [f"{n}: not needed, {p['why']}" for n, p in plan.items()]
        out[EMPTY_JOB] = {"image": "public.ecr.aws/docker/library/python:3.12-slim",
                          "variables": {"GIT_STRATEGY": "none"}, "rules": [{"when": "on_success"}],
                          "script": ["echo " + json.dumps(line) for line in lines]}
    return out


def main(argv: list[str] | None = None, env=os.environ) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("part", choices=["checks", "replay"])
    ap.add_argument("--file", help="the jobs (default: .gitlab/checks.yml or .gitlab/replay.yml)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    with open(a.file or f".gitlab/{a.part}.yml", encoding="utf-8") as fh:
        src = yaml.safe_load(fh)
    jobs, paths = jobs_of(src), changed_paths(env)
    if a.part == "checks":
        plan = decide(jobs, paths, out_dir=a.out, base=env.get("CI_MERGE_REQUEST_DIFF_BASE_SHA") or None,
                      labels=env.get("CI_MERGE_REQUEST_LABELS", ""))
        child_file, plan_file = "child.yml", "plan.json"
    else:
        plan = replay_plan(jobs, default_ref(env), paths=paths, env=env)
        child_file, plan_file = "replay.yml", "replay-plan.json"
    for n, p in plan.items():
        print(f"plan: {n}: {'runs' if p['run'] else 'not needed'}, {p['why']}")
    with open(os.path.join(a.out, child_file), "w", encoding="utf-8") as fh:
        json.dump(child(jobs, plan, env, templates_of(src)), fh, indent=1)   # JSON is YAML
    with open(os.path.join(a.out, plan_file), "w", encoding="utf-8") as fh:
        json.dump({"head": env.get("CI_COMMIT_SHA", ""), "checks": plan}, fh, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
