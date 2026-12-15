"""`carrier`, the console script.

The verbs of today (#282) run the bash ``carrier`` this package carries, unchanged, so step 1
moves no logic. New here: ``carrier [list] --json`` (section 12 of the design), one kind of
home (section 13): a home not yet converted is listed and every other verb refuses it, and
``carrier install`` (sections 4, 5 and 14, :mod:`carrier.install`), ``carrier upgrade`` (section 6,
:mod:`carrier.upgrade`) and ``carrier add`` (section 7, :mod:`carrier.add`), which check the release
tag uv installed and make the bundle folder from the repository (the amendment, #408).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from importlib import resources

from carrier import add as A
from carrier import carried as C
from carrier import homes as H
from carrier import install as I
from carrier import move as M
from carrier import skill as S
from carrier import upgrade as U
from carrier import version as V

VERBS_WITH_NAME = ("open", "restart", "stop", "start", "check", "pause", "resume", "kiro-key")  # kiro-key: #675
RELEASE_VERBS = ("install", "add", "upgrade")
NAME_FIRST_VERBS = ("config", "remove", "disconnect")  # section 9: [NAME] then a VERB or the options
MOVE_VERBS = ("pause", "resume", "off", "state", "apply")  # #419: the move's steps, `carrier move <step>` (#575)
OLD_MOVE_VERBS = ("off", "state", "apply")  # #575: the old top-level words, one release more
ONE_LINE = C.ONE_LINE  # USAGE's line; printed as C.one_line of this carrier's direct_url.json
# #575: grouped by what a person wants, each in a person's words; the move's steps are not here
# (`carrier move` prints them in its plan).
USAGE = """usage:
 See them
  carrier list [--json]       the factory gateways of this machine: release and whether a newer
                              one exists, whether it runs, its repositories; --json as data
  carrier open [NAME]         sign in to that factory's dashboard
  carrier check [NAME] [--details]
                              check that all is well: this machine, the gateway's setup and what
                              it does now, in one answer; --details adds the developer detail
 Pause the work and let it go on (the gateway stays up)
  carrier pause [NAME]        no crew takes new work and no step starts; what runs finishes
  carrier pause [NAME] --drain
                              the same, after the crews finish the issues they hold
  carrier pause [NAME] --force
                              the same, and the running turns are cut; it names them first
  carrier resume [NAME]       the factory works again, whoever paused it
 Stop and start the gateway
  carrier stop [NAME] [--force]
                              pause the factory, wait for what runs, then end the gateway;
                              --force ends it at once and names what it cut
  carrier start [NAME]        start the gateway again; the factory works again
  carrier restart [NAME] [--force]
                              stop as above, then start again
  carrier kiro-key [NAME]     in your own terminal: copy the KIRO_API_KEY line of your own
                              gateway's ~/.kiro/crew/.env into that home's .env (0600), then
                              restart it; the key is never printed
 Install, upgrade, add, move
  carrier install [--home DIR] [--port N] [--gitlab-host HOST]... [--commit SHA]
                              check the release and make a factory gateway on this machine;
                              --commit: a stand build of one commit of the default branch
  carrier upgrade [NAME] [--force] [--wait-quiet MINUTES] [--commit SHA | --head]
                              put the release this carrier is on that gateway; it waits for the
                              running turns, --force cuts them and names them first; --head:
                              the newest green commit of the default branch, not a release
  carrier add [USER@HOST] [--from NAME] [--home DIR] [--commit SHA]
                              a second gateway with crews of its own, here or on a server over
                              ssh (run it in your own terminal: it uses your ssh keys); its
                              repositories arrive with merging and triage off
  carrier move [NAME] USER@HOST [--force] [--home DIR]
                              the lines that move this gateway to a server, for your own
                              terminal; it changes nothing itself
 Repositories and the config file
  carrier disconnect NAME REPOSITORY [--gateway-only]
                              take one repository off that gateway, while it is paused;
                              --gateway-only: forget it here, with no call to the code host
  carrier config [NAME] plan|apply|export ...
                              what a config file would change, apply it, or write out the config
 Delete a gateway
  carrier remove [NAME] [--purge] --plan | --confirm DIGEST
                              --plan shows what goes; --confirm deletes it, only in your own
                              terminal, which asks for your yes
 About carrier
  carrier skill [NAME]        where that skill's folder is; with no NAME, the skills
  carrier --version           the release this carrier is, and the commit it was built from
  carrier install|add|upgrade need a carrier the one line installed at a release tag:
    """ + ONE_LINE + "\n"



def _bash_carrier(args: list[str]) -> int:
    """Run the carried bash `carrier` with these arguments; its output is the person's."""
    script = resources.files("carrier").joinpath("carrier.sh")
    with resources.as_file(script) as path:
        return subprocess.run(["bash", str(path), *args]).returncode


def gateway_json(home: H.Home) -> dict[str, object]:
    if home.kind == H.NOT_CONVERTED:
        return {"name": home.name, "home": home.path, "kind": home.kind}
    run = H.running(home)
    merges = H.merges(home) if run else None
    return {
        "name": home.name,
        "home": home.path,
        "port": home.port,
        "release": H.release_of(home),
        "running": run,
        "kind": home.kind,
        "merges": merges,
        "repositories": H.repositories(home) if run else None,
    }


def list_json() -> int:
    print(json.dumps({"schema": 1, "gateways": [gateway_json(h) for h in H.homes()]}, indent=1))
    return 0


def _not_converted_lines() -> list[str]:
    out = []
    for h in H.homes():
        if h.kind == H.NOT_CONVERTED:
            out.append(f"{h.name}: not converted, a home of the old sandbox kind")
            out.append(f"  home: {h.path}")
    return out


def list_plain() -> int:
    rest = _not_converted_lines()
    factories = [h for h in H.homes() if h.kind == H.FACTORY]
    if rest and not factories:
        print("\n".join(rest))
        return 0
    rc = _bash_carrier(["list"])
    if rest:
        sys.stdout.flush()
        print("\n".join(rest))
    return rc


def refusal(home: H.Home) -> str:
    return f"carrier: {home.path} is a home of the old sandbox kind. {H.conversion_line(home)}"


def sync_skills() -> Path | None:
    """Put the carried skills in ~/.carrier/skills/ when that copy is not this carrier's
    (section 10, item 3), then make sure the own gateway reads them (#502). A failure is said
    once and stops no other verb."""
    src = S.carried_root()
    if src is None:
        return None
    try:
        changed = S.put_in_place(src, S.home_root())
    except OSError as e:
        print(f"carrier: could not put the skills in {S.home_root()}: {e}", file=sys.stderr)
        return None
    if changed or not S.own_path_noted(S.home_root()):
        own_gateway_skill_path(S.home_root())
    return S.home_root()


def _own_kirocrew() -> str | None:
    """The `kirocrew` of the person's own Kiro Crew: ~/.local/bin/kirocrew (where its one-line
    installer puts it), else the one on PATH; None without an own Kiro Crew (no ~/.kiro/crew)."""
    if not (Path.home() / ".kiro" / "crew").is_dir():
        return None
    local = Path.home() / ".local" / "bin" / "kirocrew"
    if os.access(local, os.X_OK):
        return str(local)
    return shutil.which("kirocrew")


def own_gateway_skill_path(root: Path) -> None:
    """#502, the owner's decision A (note 6840927): the own gateway's chats find the carried
    skills because `carrier` adds `root` to its `skills.extra_paths` with `kirocrew config set`,
    keeping the paths already listed; nothing when the path is there already or there is no own
    Kiro Crew. It runs with no KIROCREW_* of the caller (#490), so it is the own gateway's data
    home (~/.kiro/crew) it writes, also from a factory gateway's terminal. The note
    (`S.note_own_path`) keeps it from asking the core again on every command."""
    kc = _own_kirocrew()
    if kc is None:
        return
    env = H.caller_env()
    try:
        got = subprocess.run([kc, "config", "get", "skills.extra_paths"], capture_output=True, text=True,
                             timeout=60, env=env)
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"carrier: could not read the skill paths of your own Kiro Crew ({e.__class__.__name__})",
              file=sys.stderr)
        return
    try:
        paths = json.loads(got.stdout.strip() or "[]") if got.returncode == 0 else None
    except ValueError:
        paths = None
    if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
        why = (got.stderr.strip().splitlines() or [f"exit {got.returncode}"])[-1]
        print(f"carrier: could not read the skill paths of your own Kiro Crew ({why}); add {root} under "
              "Settings -> Skills -> Extra skill paths", file=sys.stderr)
        return
    if any(os.path.realpath(os.path.expanduser(p)) == os.path.realpath(root) for p in paths):
        S.note_own_path(root)
        return
    try:
        put = subprocess.run([kc, "config", "set", "skills.extra_paths", json.dumps([*paths, str(root)])],
                             capture_output=True, text=True, timeout=60, env=env)
    except (OSError, subprocess.TimeoutExpired) as e:
        put = subprocess.CompletedProcess([], 1, "", e.__class__.__name__)
    if put.returncode != 0:
        why = (put.stderr.strip().splitlines() or [f"exit {put.returncode}"])[-1]
        print(f"carrier: could not add {root} to the skill paths of your own Kiro Crew ({why}); add it under "
              "Settings -> Skills -> Extra skill paths", file=sys.stderr)
        return
    S.note_own_path(root)
    print(f"carrier: added {root} to the skill paths of your own Kiro Crew (skills.extra_paths), "
          "so its chats find the factory skills", file=sys.stderr)


def own_path_line(root: Path) -> str:
    """#684: whether the chats of the person's own Kiro Crew find the skills in *root*, and when
    not, why, so a skipped skill path is never silent."""
    if not (Path.home() / ".kiro" / "crew").is_dir():
        return (f"carrier skill: skipped the skill path: no Kiro Crew of your own on this machine "
                f"(no {Path.home() / '.kiro' / 'crew'}); a chat that runs here finds the skills in {root}")
    if _own_kirocrew() is None:
        return (f"carrier skill: skipped the skill path: no `kirocrew` command of your own Kiro Crew "
                f"(not in ~/.local/bin, not on PATH); add {root} under Settings -> Skills -> Extra skill paths")
    if S.own_path_noted(root):
        return f"carrier skill: your own Kiro Crew lists these skills (its skills.extra_paths holds {root})"
    return (f"carrier skill: could not add {root} to the skill paths of your own Kiro Crew (the line above "
            "says why); add it under Settings -> Skills -> Extra skill paths")


def skill_cmd(args: list[str]) -> int:
    root = sync_skills()
    if root is None:
        print("carrier skill: this carrier carries no skills", file=sys.stderr)
        return 1
    have = S.names(S.carried_root())   # what this carrier carries, never what the folder holds
    if not args:
        for name in have:   # #684: one line per skill, for a person
            print(f"{name}: {S.summary(root / name)} ({root / name})")
        print(own_path_line(root))
        return 0
    if len(args) == 1 and args[0] in have:
        print(root / args[0])
        return 0
    print(f"carrier skill: no skill named {' '.join(args)}; the skills: {', '.join(have)}", file=sys.stderr)
    return 1


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] in ("--version", "-V"):  # #598: no skill sync, no gateway touched
        print(V.line())
        return 0
    if args and args[0] == "skill":
        return skill_cmd(args[1:])
    sync_skills()
    if args == []:
        # #575: with no arguments, the gateways and then the commands.
        rc = list_plain()
        sys.stdout.flush()
        print()
        print(USAGE.replace(ONE_LINE, C.one_line(C.direct_url())), end="")
        return rc
    if args == ["list"]:
        return list_plain()
    if args in (["--json"], ["list", "--json"]):
        return list_json()
    if args and args[0] in ("-h", "--help", "help"):
        print(USAGE.replace(ONE_LINE, C.one_line(C.direct_url())), end="")
        return 0
    if args and args[0] == "install":
        return I.run(args[1:])
    if args and args[0] == "upgrade":
        return U.run(args[1:])
    if args and args[0] == "add":
        return A.run(args[1:])
    if args[:1] == ["move"] and args[1:2] and args[1] in MOVE_VERBS:
        # #575: a step of the move, run by the person from the plan's lines.
        target = _named_first(args[1:])
        if target is not None and target.kind == H.NOT_CONVERTED:
            print(refusal(target), file=sys.stderr)
            return 1
        return _bash_carrier(["move-step", *args[1:]])
    if args and args[0] == "move":
        return M.run(args[1:])
    # #574: `stop` and `restart` take --force; #575: `pause` --drain, --force (and the old --now).
    named = ([a for a in args[1:] if not a.startswith("-")] if args and args[0] in ("stop", "restart", "pause")
             else args[1:])
    if args and args[0] == "check":   # #688: `check` takes --details; the home is the other word
        named = [a for a in args[1:] if a != "--details"]
    if args and args[0] in VERBS_WITH_NAME and len(named) <= 1:
        target = H.find(named[0]) if named else _only_home()
        if target is not None and target.kind == H.NOT_CONVERTED:
            print(refusal(target), file=sys.stderr)
            return 1
    if args and (args[0] in NAME_FIRST_VERBS or args[0] in OLD_MOVE_VERBS):
        target = _named_first(args)
        if target is not None and target.kind == H.NOT_CONVERTED:
            print(refusal(target), file=sys.stderr)
            return 1
    return _bash_carrier(args)


def _named_first(args: list[str]) -> H.Home | None:
    """`config` and `remove` (section 9), and the move's verbs (#419): NAME is the word after the
    verb (after `state`'s pack|unpack|report) when it names a home (for `config`, only when a VERB
    follows it; for the others, when it is no option), else the only home."""
    rest = args[2:] if args[0] == "state" else args[1:]
    if rest and not rest[0].startswith("-") and (args[0] != "config" or len(rest) >= 2):
        named = H.find(rest[0])
        if named is not None:
            return named
    return _only_home()


def _only_home() -> H.Home | None:
    """With no NAME the bash carrier takes the only factory; a lone home not yet converted
    is the one the person means."""
    all_homes = H.homes()
    return all_homes[0] if len(all_homes) == 1 else None


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
