"""``carrier move [NAME] <user@host>`` (#519, #525, #575): the move, for a person's terminal.

A move takes this machine's factory gateway to a server (``skills/kirocrew-factory/gateways.md``,
"Move"). Its steps need the person's ssh keys and the gateway's dashboard token, which an agent's
shell does not have, so the agent writes none of them (the owner's decision of 2026-11-29: the
program prints the list). Since #525 the person runs this command too, and the agent stands
nowhere between it and them: the lines before line 1 say what the agent's plan message used to
(both homes, what travels and what stays, the mode, the secrets count, the sign-ins), and
running line 1 is the person's yes. A home of the old sandbox kind is refused: it is converted
first, with its own plan and yes.

The plan only reads files of this machine (``--plan``, the old word, still prints it for one
release, #575). It changes nothing, never reads the running gateway
(no dashboard token) and runs no ssh. From the old home it reads:

- the release or commit the factory runs (``apps/issue-radar-ee/data/package/TAG`` and
  ``COMMIT``): the server gets the one line and ``carrier install`` at the same one, a stand
  build with ``--commit <full sha>``;
- each GitLab host of its forges (``roles.json``, :func:`carrier.add.gitlab_hosts`): one
  ``--gitlab-host`` each, because the new gateway refuses a GitLab host it does not know;
- how many secrets its vault holds (the names in ``.vault/secrets.enc``, never a value).

The running crew turns are counted only inside the running gateway, so the plan does not name
them: it says that the pause line prints how many still run.

The order is fixed: pause, export the bundle, pack the state, make the empty gateway on the
server, copy, apply with the pack, unpack, the sign-ins, check, and only then switch the old
gateway off (every repository's merging and triage off there, #568); the new gateway's Resume
comes last, and it merges and triages what the old one did, as the bundle carries each row. The bundle is exported
before the switch-off, so its crews are not the ones ``carrier move off`` paused (#519, point 5). The
bundle and the pack go in ``~/carrier-move-<name>/``, a 0700 folder outside every Kiro Crew data
home: the export refuses a bundle in the data home, in a hidden folder under home (``~/.carrier``
too) and in ``~/.issue-radar-ee`` (``ee_creds.secret_dir_problem``), and the pack wants a folder
only this user can open. The install line passes ``--port <p>``,
the first port from 5600 up that no factory home of this machine uses; the later lines name the
home, never the port.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
from pathlib import Path

from carrier import add as A
from carrier import carried as C
from carrier import homes as H

USAGE = ("usage: carrier move [NAME] <user@host> [--force] [--home DIR]\n"
         "  prints the move's lines for your own terminal; it changes nothing\n"
         "  NAME        the factory gateway to move, when this machine has more than one\n"
         "  --force     the pause cuts the turns that run (default: it waits for them)\n"
         "  --home DIR  the new gateway's home on the server (default: ~/kirocrew-factory)")
DEFAULT_HOME = "~/kirocrew-factory"
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
RELEASE_RE = re.compile(r"^v\d+\.\d+\.\d+$")
# #558: line 4 reads linger first. `loginctl enable-linger` exits 1 with "Access denied" on a
# server whose policy refuses it even when linger is on already, so a state that is right is
# not run again; only an off one is, and its refusal still ends the line with an error.
LINGER = ('if loginctl show-user "$USER" -p Linger | grep -qx Linger=yes; '
          'then echo "linger is on already"; else loginctl enable-linger; fi')


def parse(args: list[str]) -> dict:
    opts: dict = {"name": None, "target": None, "plan": False, "now": False, "home": None}
    words: list[str] = []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--plan":
            opts["plan"] = True   # #575: the old word; the plan is what `carrier move` prints
        elif a == "--force":
            opts["now"] = True
        elif a == "--now":
            opts["now"] = True
            opts["old_now"] = True
        elif a == "--home" and i + 1 < len(args) and opts["home"] is None:
            opts["home"] = args[i + 1]
            i += 1
        elif a.startswith("-"):
            raise ValueError(USAGE)
        else:
            words.append(a)
        i += 1
    if len(words) == 2:
        opts["name"], opts["target"] = words
    elif len(words) == 1:
        opts["target"] = words[0]
    else:
        raise ValueError(USAGE)
    # <user@host>, or a host or ssh alias alone, as `carrier add` takes it (A.HOST_RE).
    if not A.HOST_RE.match(opts["target"]):
        raise ValueError(f"carrier move: {opts['target']!r} is not <user@host> or an ssh host\n{USAGE}")
    if opts["home"] is not None and not re.match(r"^~?/?[A-Za-z0-9_./-]+$", opts["home"]):
        raise ValueError(f"carrier move: --home {opts['home']!r} is not a plain path\n{USAGE}")
    return opts


def sys_words(opts: dict) -> list[str]:
    """The command's own words again, for a line that says to run it again."""
    words = [w for w in (opts["name"], opts["target"]) if w]
    if opts["now"]:
        words.append("--force")
    if opts["home"]:
        words += ["--home", opts["home"]]
    return words


def old_home(name: str | None) -> H.Home | str:
    """The gateway to move: *name*, or this machine's only home. A str is the refusal.

    A home of the old sandbox kind is found too; :func:`run` then refuses it, because running
    line 1 is the person's yes (#525) and the home is converted first, with its own yes
    (gateways.md, "When the old gateway is a sandbox home")."""
    if name is not None:
        home = H.find(name)
        if home is None:
            return f"no factory home named {name} on this machine (see `carrier list`)"
        return home
    all_homes = H.homes()
    if len(all_homes) == 1:
        return all_homes[0]
    if not all_homes:
        return "this machine has no factory gateway to move"
    return ("this machine has several factory homes; name the one to move ("
            + ", ".join(h.name for h in all_homes) + ")")


def runs(home: H.Home) -> tuple[str | None, str | None]:
    """The release tag (``vX.Y.Z``) or the full commit of a stand build the home runs, as
    ``(tag, None)`` or ``(None, sha)``; ``(None, None)`` when neither can be read."""
    pkg = Path(home.path) / "apps" / "issue-radar-ee" / "data" / "package"

    def first(name: str) -> str:
        try:
            lines = (pkg / name).read_text(encoding="utf-8").splitlines()
        except OSError:
            return ""
        return lines[0].strip() if lines else ""

    tag = first("TAG")
    if RELEASE_RE.match(tag):
        return tag, None
    sha = first("COMMIT").lower()
    if SHA_RE.match(sha) and (not tag or tag == f"stand-{sha[:12]}"):
        return None, sha
    return None, None


def secret_count(home: H.Home) -> int | None:
    """How many secrets the home's vault holds: the names of ``.vault/secrets.enc``'s entries,
    never a value; 0 with no vault; None when the file cannot be read."""
    store = Path(home.path) / ".vault" / "secrets.enc"
    if not store.exists():
        return 0
    try:
        doc = json.loads(store.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    entries = doc.get("entries") if isinstance(doc, dict) else None
    return len(entries) if isinstance(entries, dict) else None


def suggested_port(start: int = A.FIRST_PORT) -> int:
    """The first port from *start* up that no factory home of this machine uses; nothing is
    probed (the server's own ports are not known here)."""
    used = {h.port for h in H.homes() if h.port is not None}
    port = start
    while port in used:
        port += 1
    return port


def _ref(home: H.Home) -> str:
    """How a ``carrier`` verb names *home*: its folder name when that is unambiguous here."""
    return home.name if H.find(home.name) == home else home.path


#: The line the bash carrier of #575 carries (``carrier.sh``): a release whose kept carrier has it
#: knows `carrier pause`, `carrier resume` and `carrier move <step>`.
NEW_WORDS = "# One word for one action (#575)."


def server_has_new_words(old: H.Home) -> bool:
    """#575, review of !719: the server gets the carrier of the release the old home runs (line
    5), so the lines run there use that carrier's words. The old home keeps that release's bash
    carrier (``<home>/carrier/ee/carrier``); without the #575 line, or with none, the old words,
    which every carrier knows."""
    try:
        return NEW_WORDS in (Path(old.path) / "carrier" / "ee" / "carrier").read_text(encoding="utf-8")
    except OSError:
        return False


def lines(old: H.Home, opts: dict, src: C.Source, tag: str | None, sha: str | None,
          hosts: list[str], secrets: int | None, port: int) -> list[str]:
    """The plan: its lines before the block, then the numbered block."""
    q = shlex.quote
    t = opts["target"]
    o = q(_ref(old))
    new_home = opts["home"] or DEFAULT_HOME
    new = q(os.path.basename(new_home.rstrip("/")))
    folder = f"carrier-move-{old.name}"
    here = Path.home() / folder
    there = f"~/{q(folder)}"
    bundle, pack = here / "move.bundle", here / "move.pack"
    rbundle, rpack = f"{there}/move.bundle", f"{there}/move.pack"
    rev = tag or sha
    one = f"uv tool install --python 3.12 --force {q(f'git+{src.url}@{rev}#subdirectory=carrier')}"
    install = (f"carrier install{f' --commit {sha}' if sha else ''} --home {new_home} --port {port}"
               + "".join(f" --gitlab-host {q(h)}" for h in hosts))

    def on(cmd: str, tty: bool = False) -> str:
        return f"ssh {'-t ' if tty else ''}{q(t)} {q(cmd)}"

    runs_line = f"release {tag}" if tag else f"the stand build of commit {sha}"
    if secrets is None:
        said = ("The count of the gateway's secrets could not be read here: line 3 packs them "
                "and its report names them.")
    else:
        said = (f"The gateway's secrets travel in the pack: {secrets} secrets, the merger's and "
                "your own token among them.")
    if opts["now"]:
        mode = ("Right now: the factory stops at once. The turns that run are cut, and what they "
                "had not written is lost; line 1, the pause, prints how many. You are not asked again.")
    else:
        mode = ("When it suits: the factory pauses. The turns that run go on to their end, and the "
                "move starts after them; line 1, the pause, prints how many. Nothing is cut. While it "
                "waits you can run line 1 again with --force.")
    # #525: what the agent's plan message used to say is printed here, before line 1, so the
    # person reads the whole move from the program and running line 1 is their yes.
    head = [
        f"carrier move: the plan to move {old.name} ({old.path}) to {t}:{new_home}. "
        "Nothing was changed.",
        "What travels: the settings and every credential, your own token among them; the crews "
        "with their ids, their ledgers and the work they had not pushed; the agents' memory; the "
        "vault's secrets and the gateway's MCP servers.",
        "What stays here: the chats, your own MCP servers in ~/.kiro/settings/mcp.json, a secret "
        "kept outside the vault, and Factory Costs' settings (you set them again on the new "
        "gateway after line 16). The old gateway is switched off at line 17; nothing deletes it.",
        said,
        mode,
        f"The factory runs {runs_line}; the new gateway gets the same.",
        f"Line 6 gives the new gateway port {port}, the first from {A.FIRST_PORT} up that no factory "
        f"home of this machine uses; change it there when {t} uses that port already.",
        "Lines 13 and 14 are your sign-ins on the server: the Kiro sign-in, then a restart.",
        "Running line 1 is your yes to this plan. Run each line in your own terminal, in this "
        "order, and read its output before the next; paste an output to your agent when a line "
        "fails or you want it read, and the outputs of lines 16 and 19.",
        "",
    ]
    # The lines on the server (``on``) run the carrier of the old home's release; the others, this one.
    nw = server_has_new_words(old)
    block = [
        f"carrier move pause {o}{' --force' if opts['now'] else ''}",
        f"mkdir -m 700 -p {q(str(here))} && carrier config {o} export --with-secrets "
        f"--include-human-credentials -o {q(str(bundle))}",
        f"carrier move state pack {o} --with-secrets -o {q(str(pack))}",
        on(LINGER),
        on(one),
        on(install),
        on(f"carrier pause {new}" if nw else f"carrier config {new} gateway stop"),
        on(f"mkdir -m 700 -p {there}") + f" && scp -p {q(str(bundle))} {q(str(pack))} {q(f'{t}:{folder}/')}",
        on(f"carrier {'move ' if nw else ''}apply {new} --from {rbundle} --as moved --state {rpack}"),
        on(f"carrier stop {new}"),
        on(f"carrier {'move ' if nw else ''}state unpack {new} --from {rpack}"),
        on(f"carrier start {new}"),
        on("kiro-cli login", tty=True),
        on(f"carrier restart {new}"),
        on(f"carrier check {new}"),
        on(f"carrier {'move ' if nw else ''}state report {new}"),
        f"carrier move off {o}",
        f"rm -rf {q(str(here))} && " + on(f"rm -rf {there}"),
        on(f"carrier resume {new}" if nw else f"carrier config {new} gateway resume"),
    ]
    return head + [f"{n:>2}. {line}" for n, line in enumerate(block, 1)]


def run(args: list[str], *, doc: dict | None = None) -> int:
    """``carrier move``. *doc*: this carrier's ``direct_url.json`` (tests pass theirs)."""
    try:
        opts = parse(args)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    if opts["plan"]:
        print(f"carrier: 'carrier move ... --plan' is now 'carrier move {shlex.join(sys_words(opts))}'; "
              "the old words work in this release only", file=sys.stderr)
    if opts.get("old_now"):
        print("carrier: 'carrier move ... --now' is now 'carrier move ... --force'; "
              "the old words work in this release only", file=sys.stderr)
    old = old_home(opts["name"])
    if isinstance(old, str):
        print(f"carrier move: {old}; nothing was changed", file=sys.stderr)
        return 1
    if old.kind == H.NOT_CONVERTED:
        # #525: running line 1 is the person's yes, and carrier refuses a sandbox home, so its
        # conversion comes first, with its own plan and yes from the agent; then this again.
        print(f"carrier move: {old.name} is a home of the old sandbox kind; it is converted once "
              "into a factory home first (ask your agent: the factory skill's gateways.md, \"When the "
              f"old gateway is a sandbox home\"), then run `carrier move {shlex.join(sys_words(opts))}` "
              "again; nothing was changed", file=sys.stderr)
        return 1
    tag, sha = runs(old)
    if not tag and not sha:
        print(f"carrier move: the release {old.name} runs cannot be read from its "
              "apps/issue-radar-ee/data/package (TAG, COMMIT); nothing was changed", file=sys.stderr)
        return 1
    try:
        src = C.source(C.direct_url() if doc is None else doc)
    except C.Refused as e:
        print(f"carrier move: {e.code}: {e.text}", file=sys.stderr)
        return 1
    if src.is_file:
        print("carrier move: not_a_release: this carrier was installed from a wheel file, so the "
              f"code host's address is not known here; get it with the one line:\n  {C.one_line(None)}",
              file=sys.stderr)
        return 1
    try:
        hosts = A.gitlab_hosts(old)
    except RuntimeError as e:
        print(f"carrier move: {e}; nothing was changed", file=sys.stderr)
        return 1
    print("\n".join(lines(old, opts, src, tag, sha, hosts, secret_count(old), suggested_port())))
    return 0
