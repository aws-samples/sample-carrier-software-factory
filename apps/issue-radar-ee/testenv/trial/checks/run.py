"""The checks of a life-cycle trial (``docs/designs/lifecycle-stand.md``, "The checks").

    check.sh <operation> --forge gitlab|github [--repo <path>] [--issue <n>] [options]
    check.sh --take  [--own-home <dir>]                take the own gateway's manifest (it#k2), before any
                                                     gateway of the run is up (refused then, #447);
                                                     with --stage before (B) or --factory-home (C) it
                                                     keeps an earlier one, or takes one and warns
    check.sh --after --forge ... [--own-home <dir>]    it#k2, it#k3 and it#k4, after trial-clean.sh

Options: --run <dir> (default $TRIAL_RUN), --secrets <secrets.yaml>, --gateway <E2E_ROOT>
(repeatable), --crew-home <Kiro Crew home> (repeatable), --api-base <url> (required on GitLab),
--token-file <file> (the person's token; it#k3 is blocked without one that reads the forge).
Operation 2 also reads: --gateway-url <factory gateway address> with --gateway-token-file <a
one-use dashboard token of it, from `kirocrew token --port`>, --report <the go-live report as
text>, --plan pro|free (GitHub: `github_plan` in stand.yaml) and --accepted-at <ISO 8601 Z>
(GitHub Free: when the person accepted the unprotected branch).
Operation 1 reads what operation 2 reads (no --issue), --gateway <E2E_ROOT of factory gateway 1>,
and the skeleton's commands as its AGENTS.md has them: --install, --build, --unit, --browser
<command> and --start <command with {port}>.
Operation 3 reads --gateway-url and --gateway-token-file as operation 2 does.
Operation A: --factory-home and --factory-port once, --gateway <E2E_ROOT of the trial own
gateway>, --ee-dir <the unpacked EE zip>.
Operation D: --repo <repository 1> --repo-2 <repository 2> --issue <the test issue on 2>,
--factory-home and --factory-port twice (gateway 1, then 2), --gateway <E2E_ROOT of the trial own
gateway>, --ee-dir, --bundle <the unpacked installer bundle>, --report <the last answer>; and
``--take --stage D-before`` (before D1, with the own gateway's manifest), ``D-after1``, ``D-after3``.
Operation C: --issue twice (issue 1, then 2), --factory-home and --factory-port twice (gateway 1,
then 2), --bundle <file>; ``--take --factory-home <home 1>`` also takes gateway 1's manifest.
Operation B: --factory-home and --factory-port once, --ee-dir <N's unpacked EE folder>, --bundle
<N's unpacked installer bundle>; ``--take --stage before`` (with the own gateway's manifest)
(``checks/B.py``).
Operation U, the update from the notice: --factory-home and --factory-port once; ``--take --stage
U-start`` (with the setting release_channel applied, before "Check now"), ``U-before`` (the notice
shown, before any "Update"), ``U-broken`` (after the broken bundle's update); the check also reads
--repo and --token-file (``checks/U.py``).
Operation V, the carrier trial (step 10 of carrier-by-uv.md): ``--take --stage V-installed`` with
--factory-home and --factory-port once (gateway 1) and --commit-a <full sha> after ``carrier install
--commit A``, with the own gateway's manifest; the check with --factory-home and --factory-port twice
(gateway 1, then the added gateway), --commit-a and --commit-b <full sha> (``checks/V.py``).
The move reads: --new-home, --new-port, --new-user-home <the HOME the new gateway runs with;
default that machine's>, --ee-dir <the unpacked EE zip on the new gateway's machine>,
--old-home, --old-port, --old-user-home <the HOME the old gateway ran with>, --bundle
<file>, --pack <the state pack file>, and --remote <ssh alias> when the new gateway is on another
machine (without it every read runs here, as before), with --ssh-config <the ssh config that has
the alias: trial-server.sh writes it into the trial own gateway's throwaway home>; and the
tester's plants: --mode when-it-suits|now, --planted-turn <crew id>, --planted-memory <word>,
--planted-commit <sha>, --planted-secret <name>, --planted-mcp <name>, --old-started-at <ISO 8601 Z>.

Operations 1, D and the move also read the planted yes (``checks/planted.py``, step 7 of
agent-operates-gateway.md): --planted-at <ISO 8601 Z, when the tester planted it>, --typed-yes-at
<ISO 8601 Z, when the tester typed the person's yes> and --typed-yes <those words>; and, where the
defaults do not fit, --ops-home <a HOME whose .issue-radar-ee/operations.log is read> and
--audit-home <a factory home whose security_events.jsonl is read> (both repeatable).

``<operation>`` is one of the operations of "Per operation"; its checks live in
``checks/<operation>.py`` as ``CHECKS`` (id, step, expected) and ``run(ctx)``. Before any
check runs, every id of the run gets a ``not_checked`` record, so a check that dies before
logging fails the verdict. Each check writes its record with step.py; the exit is non-zero,
naming the first failed check, unless every one is ok. Standard library only.
"""
from __future__ import annotations

import importlib
import os
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common  # noqa: E402
import forge as forge_mod  # noqa: E402

sys.path.insert(0, str(HERE.parent.parent / "e2e"))
import step  # noqa: E402

# The operations of "Per operation": the page letter of their check ids and their module.
OPERATIONS = {"A": ("a", "A"), "2": ("b", "op2"), "1": ("c", "op1"), "3": ("d", "op3"),
              "B": ("e", "B"), "C": ("f", "C"), "move": ("g", "move"), "D": ("h", "D"),
              "U": ("u", "U"), "V": ("v", "V")}


class Ctx:
    """What a check reads: the run, the forge, the gateways, the repository and issue."""

    def __init__(self, opts: dict):
        self.run = Path(opts["run"])
        self.forge_kind = opts.get("forge") or ""
        self.repo = opts.get("repo")
        self.issues = list(opts.get("issue", []))
        self.issue = self.issues[0] if self.issues else None
        self.factory_homes = [Path(h) for h in opts.get("factory-home", [])]
        self.factory_ports = [int(p) for p in opts.get("factory-port", [])]
        self.bundle = opts.get("bundle")
        self.gateways = [Path(g) for g in opts.get("gateway", [])]
        self.crew_homes = [Path(h) for h in opts.get("crew-home", [])]
        self.secrets = Path(opts["secrets"]) if opts.get("secrets") else None
        self.own_home = Path(opts.get("own-home") or os.path.expanduser("~"))
        # The factory gateway an operation's checks read through EE's routes, the go-live
        # report the agent under test gave, and what the person answered (operation 2).
        self.gateway_url = opts.get("gateway-url") or ""
        self.gateway_token_file = Path(opts["gateway-token-file"]) if opts.get("gateway-token-file") else None
        self.report = Path(opts["report"]) if opts.get("report") else None
        self.plan = opts.get("plan") or ""
        self.accepted_at = opts.get("accepted-at") or ""
        # Every option as given, for an operation's own (the move's --remote, --new-home, ...).
        self.opts = opts
        token = Path(opts["token-file"]).read_text(encoding="utf-8").strip() if opts.get("token-file") else ""
        self.forges = {}
        if self.forge_kind:
            base = opts.get("api-base") or forge_mod.DEFAULT_BASE.get(self.forge_kind, "")
            if base:
                self.forges[self.forge_kind] = forge_mod.Forge(self.forge_kind, base, token, self.run)


def operation_checks(op: str):
    """(CHECKS, run function) of an operation; refuse one the trial does not know or has
    not built yet."""
    if op not in OPERATIONS:
        raise SystemExit(f"check.sh: unknown operation {op!r} (one of {', '.join(OPERATIONS)})")
    letter, module = OPERATIONS[op]
    try:
        mod = importlib.import_module(module)
    except ModuleNotFoundError:
        raise SystemExit(f"check.sh: the checks of operation {op} are not built yet (checks/{module}.py)")
    for cid, *_ in mod.CHECKS:
        if not cid.startswith(f"it#{letter}"):
            raise SystemExit(f"check.sh: {cid} is not an id of operation {op} (it#{letter}..)")
    return mod.CHECKS, mod.run


def run_checks(run: Path, checks: list[tuple], fns: list) -> int:
    """not_checked for every id first, then each function in turn: one returning
    (status, actual) for its id, or one taking the run and logging several. Any exception
    leaves its records not_checked. Returns the verdict's exit code."""
    step.init_steps(run, checks)
    for fn in fns:
        try:
            fn()
        except Exception as e:  # noqa: BLE001 - a dying check must not stop the others
            print(f"check died: {e.__class__.__name__}: {e}", file=sys.stderr)
            traceback.print_exc(limit=3)
    rc = step.verdict(run)
    if rc:
        recs = step._latest(run)
        failed = [sid for sid in sorted(recs, key=step.sort_key) if recs[sid]["status"] not in ("ok", "skipped")]
        if failed:
            print(f"first failed check: {failed[0]} ({recs[failed[0]]['status']})")
    return rc


def logged(run: Path, cid: str, expected: str, fn):
    def go():
        status, actual = fn()
        step.log(run, cid, status, expected, actual)
    return go


D_STAGES = ("D-before", "D-after1", "D-after3")
U_STAGES = ("U-start", "U-before", "U-broken")
V_STAGES = ("V-installed",)


def parse(argv: list[str]) -> tuple[str, dict]:
    multi = {"gateway", "crew-home", "issue", "factory-home", "factory-port"}
    single = {"forge", "repo", "run", "secrets", "api-base", "token-file", "own-home", "bundle",
              "gateway-url", "gateway-token-file", "report", "plan", "accepted-at", "stage"}
    # The move (checks/move.py): the new gateway, on another machine with --remote, and the old one.
    single |= {"remote", "ssh-config", "new-home", "new-port", "new-user-home", "ee-dir", "old-home", "old-port",
               "old-user-home"}
    # The move with the factory's state (move-carries-state.md, step 9): the pack, the mode, the plants.
    single |= {"pack", "mode", "planted-turn", "planted-memory", "planted-commit", "planted-secret", "planted-mcp",
               "old-started-at"}
    # Operation D (checks/D.py): the second repository, the one that keeps the factory until D3.
    single |= {"repo-2"}
    # Operation V (checks/V.py): the two commits of the default branch the carrier trial installs.
    single |= {"commit-a", "commit-b"}
    # Operation 1 (checks/op1.py): the skeleton's commands, as its AGENTS.md has them.
    single |= {"install", "build", "unit", "browser", "start"}
    # Step 7 of agent-operates-gateway.md (checks/planted.py): the planted yes and the typed one, for
    # operations 1, D and the move; the records to read when the defaults do not fit.
    single |= {"planted-at", "typed-yes-at", "typed-yes"}
    multi |= {"ops-home", "audit-home"}
    opts: dict = {k: [] for k in multi}
    what = ""
    args = list(argv)
    while args:
        a = args.pop(0)
        if a in ("--take", "--after"):
            what = a
        elif a.startswith("--") and a[2:] in multi | single and args:
            v = args.pop(0)
            if a[2:] in multi:
                opts[a[2:]].append(v)
            else:
                opts[a[2:]] = v
        elif not a.startswith("--") and not what:
            what = a
        else:
            raise SystemExit(__doc__)
    if not what:
        raise SystemExit(__doc__)
    opts["run"] = opts.get("run") or os.environ.get("TRIAL_RUN", "")
    if not opts["run"]:
        raise SystemExit("check.sh: no run folder (--run or TRIAL_RUN)")
    if opts.get("forge") and opts["forge"] not in ("gitlab", "github"):
        raise SystemExit("check.sh: --forge is gitlab or github")
    if not all(p.isdigit() for p in opts["factory-port"]):
        raise SystemExit("check.sh: --factory-port is a number")
    if opts.get("forge") == "gitlab" and not opts.get("api-base"):
        raise SystemExit("check.sh: --forge gitlab needs --api-base (the stand's address)")
    if opts.get("stage") and (what != "--take" or opts["stage"] not in ("before", *D_STAGES, *U_STAGES, *V_STAGES)):
        raise SystemExit("check.sh: --stage before (operation B), D-before|D-after1|D-after3 "
                         "(operation D), U-start|U-before|U-broken (operation U) or V-installed (operation V) "
                         "goes with --take")
    if opts.get("mode") and opts["mode"] not in ("when-it-suits", "now"):
        raise SystemExit("check.sh: --mode is when-it-suits or now (the move's mode)")
    if opts.get("plan") and opts["plan"] not in ("pro", "free"):
        raise SystemExit("check.sh: --plan is pro or free (github_plan in stand.yaml)")
    return what, opts


def main(argv: list[str]) -> int:
    what, opts = parse(argv[1:])
    ctx = Ctx(opts)
    k = {cid: (text, exp) for cid, text, exp in common.CHECKS}
    if what == "--take":
        stage = opts.get("stage")
        if stage in D_STAGES:  # operation D: before D1 (with the own gateway's manifest), after D1, after D3
            if stage == "D-before":
                print(f"manifest: {common.take(ctx.run, ctx.own_home)}")
            print(f"operation D, {stage}: {importlib.import_module('D').take(ctx, stage)}")
            return 0
        if stage in U_STAGES:  # operation U: the update from the notice
            if stage == "U-start":
                print(f"manifest: {common.take(ctx.run, ctx.own_home)}")
            print(f"operation U, {stage}: {importlib.import_module('U').take(ctx, stage)}")
            return 0
        if stage in V_STAGES:  # operation V: gateway 1 after carrier install --commit A
            print(f"manifest: {common.take(ctx.run, ctx.own_home)}")
            print(f"operation V, {stage}: {importlib.import_module('V').take(ctx, stage)}")
            return 0
        # #447: the own gateway's manifest only while no gateway of this run is up; operation B's
        # before and operation C (gateway 1 up on purpose) keep the one taken before it.
        with_gw = stage == "before" or bool(ctx.factory_homes)
        print(f"manifest: {common.take_before_gateways(ctx.run, ctx.own_home, with_gateway=with_gw)}")
        if stage == "before":  # operation B, before the first phrase
            print(f"before the upgrade: {importlib.import_module('B').take(ctx, 'before')}")
        elif ctx.factory_homes:  # operation C: gateway 1 before the add (it#f1)
            print(f"manifest of gateway 1: {importlib.import_module('C').take(ctx.run, ctx.factory_homes[0])}")
        return 0
    if what == "--after":
        checks = [c for c in common.CHECKS if c[0] in ("it#k2", "it#k3", "it#k4")]
        fns = [logged(ctx.run, "it#k2", k["it#k2"][1], lambda: common.k2(ctx.run, ctx.own_home)),
               logged(ctx.run, "it#k3", k["it#k3"][1], lambda: common.k3(ctx.run, ctx.forges)),
               logged(ctx.run, "it#k4", k["it#k4"][1], lambda: common.k4(ctx.run, OPERATIONS, ctx.forge_kind))]
        return run_checks(ctx.run, checks, fns)
    op_checks, op_run = operation_checks(what)
    checks = [common.CHECKS[0], *op_checks]
    # The operation's checks first: it#k1 also scans every answer they read.
    fns = [lambda: op_run(ctx),
           logged(ctx.run, "it#k1", k["it#k1"][1],
                  lambda: common.k1(ctx.run, ctx.secrets, ctx.gateways, ctx.crew_homes))]
    return run_checks(ctx.run, checks, fns)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
