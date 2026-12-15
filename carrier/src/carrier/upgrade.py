"""``carrier upgrade [NAME] [--force]`` (section 6 of ``docs/designs/carrier-by-uv.md``,
step 6).

In this order, and nothing runs after a failed step:

1. the home: NAME, or the only one; a home not yet converted is refused with the line of the
   carried ``install.sh factory upgrade``, which names the converting command (section 13);
2. the check of section 4 (:func:`carrier.carried.check`): the release tag uv installed, or with
   ``--commit <full sha>`` (section 8, #433) the one commit of the default branch uv installed it
   at, whose ``TAG`` is ``stand-<commit12>``;
3. that release against the one the home runs: refused when the home already runs it, or a newer
   one (for a commit: when the home runs that commit; no order is worked out between commits);
4. the fetch, the bundle folder and its checks of section 5 (:func:`carrier.install.ready`);
5. ``bash install.sh factory upgrade --home <home> --package <folder>`` with the mode of #340:
   ``--when-it-suits`` by default (the running turns end first), ``--now`` with ``--force``
   (#575: one flag for every command that interrupts work; before it cuts, it names what runs).
   The old ``--when-it-suits`` and ``--now`` still work for one release, each with a line that
   names the new form. ``--wait-quiet <minutes>`` goes through to it unchanged (#404): what
   ``install.sh`` accepts or refuses of it is ``install.sh``'s;
6. the end check of section 14, whose result is the last line.

With ``--head`` (#609, :mod:`carrier.head`) the commit is the newest green one of the default
branch: ``carrier`` first puts itself at that commit with uv, then the new ``carrier`` runs
``upgrade NAME --commit <sha>`` with the same mode.

The repository part of an upgrade stays the factory chat's (``upgrade.md``).
"""

from __future__ import annotations

import os
import re
import subprocess
import sys

from carrier import carried as C
from carrier import homes as H
from carrier import install as I

USAGE = ("usage: carrier upgrade [NAME] [--force] [--wait-quiet <minutes>] "
         "[--commit <full sha, a stand build> | --head]")
#: #797: set by `carrier upgrade --head` for the upgrade it hands to the carrier it installed.
SAID_BY_HEAD = "CARRIER_UPGRADE_BY_HEAD"
MODES = ("--when-it-suits", "--now")   # install.sh's words; --force is --now (#575)
OLD = {"--when-it-suits": "carrier upgrade", "--now": "carrier upgrade --force"}
_VERSION = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")


def parse(args: list[str]) -> dict:
    opts: dict = {"name": None, "mode": None, "wait_quiet": None, "commit": None, "head": False}
    i = 0
    while i < len(args):
        a = args[i]
        if a in MODES or a == "--force":
            mode = "--now" if a == "--force" else a
            if opts["mode"] not in (None, mode):
                raise ValueError(USAGE)
            # #797: `carrier upgrade --head` passes the mode word every carrier takes; the carrier
            # it installed then says nothing of words the person never typed.
            if a in OLD and not os.environ.get(SAID_BY_HEAD):
                print(f"carrier: 'carrier upgrade {a}' is now '{OLD[a]}'; the old words work in this "
                      "release only", file=sys.stderr)
            opts["mode"] = mode
            i += 1
        elif a == "--head" and not opts["head"] and opts["commit"] is None:
            opts["head"] = True
            i += 1
        elif a == "--commit" and i + 1 < len(args) and opts["commit"] is None and not opts["head"]:
            opts["commit"] = args[i + 1]
            i += 2
        elif a == "--wait-quiet" and i + 1 < len(args) and opts["wait_quiet"] is None:
            opts["wait_quiet"] = args[i + 1]
            i += 2
        elif not a.startswith("-") and opts["name"] is None:
            opts["name"] = a
            i += 1
        else:
            raise ValueError(USAGE)
    return opts


def version(tag: str) -> tuple[int, int, int] | None:
    m = _VERSION.match(tag or "")
    return tuple(int(x) for x in m.groups()) if m else None  # type: ignore[return-value]


def already(runs: str, release: str) -> str | None:
    """Why the home needs no upgrade to *release*, this carrier's, or None."""
    if runs == release:
        if not version(release):
            return f"it already runs {release}, the commit this carrier was installed at"
        return f"it already runs {release}, the release of this carrier"
    have, want = version(runs), version(release)
    if have and want and have > want:
        return f"it runs {runs}, newer than {release}, the release of this carrier"
    return None


def no_channel_lines(home_name: str, line: str) -> str:
    """#692: what ``carrier upgrade`` adds when the home has no update channel: no newer release
    is announced to it, so the way to upgrade is *line*, the install line, at the newer tag."""
    return (f"This install has no update channel, so it is not told when a newer release is out. To upgrade, "
            f"install carrier again with its install line at the newer release's tag (vX.Y.Z), then run "
            f"`carrier upgrade {home_name}`:\n  {line}")


def _target(name: str | None) -> H.Home | None:
    if name is not None:
        return H.find(name)
    all_homes = H.homes()
    return all_homes[0] if len(all_homes) == 1 else None


def upgrade_command(ee, pkg, home: str, mode: str | None, wait_quiet: str | None = None) -> list[str]:
    cmd = ["bash", str(ee / "install.sh"), "factory", "upgrade", "--home", home, "--package", str(pkg)]
    if mode:
        cmd.append(mode)
    if wait_quiet is not None:
        cmd += ["--wait-quiet", wait_quiet]
    return cmd


def head(opts: dict, home: H.Home, *, doc: dict | None = None, runner=subprocess.run) -> int:
    """``carrier upgrade [NAME] --head`` (#609, :mod:`carrier.head`). *runner* runs git, glab or gh,
    uv and the new carrier (tests pass a fake)."""
    from carrier import head as HD

    try:
        doc = C.direct_url() if doc is None else doc
        src = C.source(doc)
        if src.is_file or not src.commit:
            raise C.Refused("not_a_release", "this carrier was not installed by uv from the repository, so "
                            "it cannot put itself at another commit")
    except C.Refused as e:
        print(f"carrier upgrade --head: {e.code}: {e.text}; nothing was changed", file=sys.stderr)
        print(f"  {C.one_line(doc)}", file=sys.stderr)
        return 1
    why = HD.ssh_ok(src.url, runner)
    if why:
        print(f"carrier upgrade --head: the code host cannot be reached over ssh from here ({why}); uv "
              "installs carrier over ssh, so --head cannot run on this machine; nothing was changed", file=sys.stderr)
        return 1
    try:
        branch = HD.default_branch(src.url, runner)
        green = HD.newest_green(src.url, branch, runner)
    except (HD.Unreadable, C.Refused) as e:
        text = e.text if isinstance(e, C.Refused) else str(e)
        print(f"carrier upgrade --head: the pipelines cannot be read: {text}; choose one commit by hand with "
              f"`carrier upgrade {home.name} --commit <full sha>`; nothing was changed", file=sys.stderr)
        return 1
    runs = H.release_of(home)
    if HD.runs_commit(runs) == green.sha[:12]:
        print(f"carrier upgrade --head: {home.name} already runs {runs}, the newest green commit of {branch}; "
              "nothing was changed")
        return 0
    note = HD.head_state_line(green, branch)
    if note:
        print(f"carrier upgrade --head: {note}")
    base = HD.runs_commit(runs) or runs
    ahead = HD.ahead_of(src.url, base, green.sha, runner) if base else None
    print(f"carrier upgrade --head: {home.name} goes to {green.sha} of {branch}")
    print(f"  {green.date}  {green.subject}")
    print(f"  {ahead if ahead is not None else 'an unknown number of'} commit{'s' if ahead != 1 else ''} after "
          f"{runs}, what {home.name} runs now", flush=True)
    steps = [(HD.install_line(src.url, green.sha), f"uv could not install carrier at {green.sha[:12]}"),
             (["carrier", "skill"], "the new carrier's `carrier skill` failed")]
    for cmd, fail in steps:
        r = runner(cmd, env=H.caller_env())
        if r.returncode != 0:
            print(f"carrier upgrade --head: {fail} (exit {r.returncode}); {home.name} was not changed", file=sys.stderr)
            return r.returncode or 1
    cmd = ["carrier", "upgrade", home.name, "--commit", green.sha]
    # The carrier of that commit may be one from before #575, which has no --force and refuses an
    # upgrade with no mode: it gets install.sh's mode word, which every carrier takes (a newer one
    # says once that it is the old word).
    cmd.append(opts["mode"] or "--when-it-suits")
    if opts["wait_quiet"] is not None:
        cmd += ["--wait-quiet", opts["wait_quiet"]]
    r = runner(cmd, env={**H.caller_env(), SAID_BY_HEAD: "1"})
    if r.returncode != 0:
        return r.returncode
    print(f"carrier upgrade --head: {home.name} runs stand-{green.sha[:12]} now: a build of one commit of "
          f"{branch}, not a release. To go back onto releases: install carrier with the one line at a "
          f"release tag, then `carrier upgrade {home.name}`.")
    return 0


def run(args: list[str], *, doc: dict | None = None, build_fn=None, tty: bool | None = None,
        runner=subprocess.run) -> int:
    """``carrier upgrade``. *doc*, *build_fn*, *tty* and *runner* default to this package's own, to
    whether stdin is a terminal and to subprocess.run (tests pass theirs)."""
    try:
        opts = parse(args)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    home = _target(opts["name"])
    if home is None:
        which = f"no factory home named {opts['name']}" if opts["name"] else "more than one factory home, or none"
        print(f"carrier upgrade: {which} (see `carrier list`); nothing was changed", file=sys.stderr)
        return 1
    if opts["mode"] is None:
        opts["mode"] = "--when-it-suits"   # #575: an upgrade waits for the running turns by default
    if opts["head"]:
        if home.kind != H.FACTORY:
            print(f"carrier upgrade --head: {home.path} is a home of the old sandbox kind; convert it first "
                  "with a release (`carrier upgrade`); nothing was changed", file=sys.stderr)
            return 1
        return head(opts, home, doc=doc, runner=runner)
    got = I.resolve("upgrade", doc=doc, commit=opts["commit"])
    if isinstance(got, int):
        return got
    src, resolved = got
    if home.kind == H.FACTORY:
        why = already(H.release_of(home), resolved.tag)
        if why:
            print(f"carrier upgrade: {home.name}: {why}; nothing was changed", file=sys.stderr)
            if not H.has_channel(home):
                print(no_channel_lines(home.name, C.one_line(C.direct_url() if doc is None else doc)), file=sys.stderr)
            return 1
    prep = I.ready("upgrade", src, resolved, build_fn=build_fn)
    if isinstance(prep, int):
        return prep
    pkg, ee = prep.pkg, prep.ee
    if home.kind == H.NOT_CONVERTED:
        # Section 13: the carried install.sh names the converting command; carrier does not.
        print(f"carrier: {home.path} is a home of the old sandbox kind. {H.conversion_line(home, ee)}",
              file=sys.stderr)
        return 1
    release = prep.release
    print(f"carrier upgrade: the bundle folder {pkg.name} is {release}, checked; upgrading "
          f"{home.name} ({home.path}) from {H.release_of(home)}", flush=True)
    if opts["mode"] == "--now":
        cut = H.what_runs(home) if H.running(home) else []
        if cut:
            print(f"carrier upgrade --force cuts what runs now on {home.name}:")
            for line in cut:
                print(f"  {line}")
            sys.stdout.flush()   # before install.sh writes to the same pipe and cuts them
    r = subprocess.run(upgrade_command(ee, pkg, home.path, opts["mode"], opts["wait_quiet"]), cwd=ee, env=H.caller_env())
    if r.returncode != 0:
        print(f"carrier upgrade: install.sh factory upgrade ended with exit {r.returncode}; read its "
              "lines above", file=sys.stderr)
        return r.returncode
    passed, lines = I.end_check(home.path, release)
    print("\n".join(lines))
    return 0 if passed else 1
