"""``carrier add [<user@host>]`` (section 7 of ``docs/designs/carrier-by-uv.md``, step 7).

An added gateway is a second factory gateway of the same factory, with crews of its own (#387);
its repositories arrive with no merger and no triager account and both switched off (#568). It is independent of the first: its own home, port, process and
crews. ``carrier add`` runs on the machine of the first gateway.

**On this machine** (``carrier add``):

1. #515: when this machine has a home an earlier ``carrier add`` made for this first gateway
   (its ``.carrier-added-to``) that holds no settings, an add that stopped at the copy: a refusal
   that names it and the two lines that fill it, and nothing is made;
2. the bundle for an added gateway, written on the first gateway by ``ee-config export
   --with-secrets --second-gateway`` (the forge, the binding, the automation credential,
   no merger and no triager, every repository with both switched off, no crew; #387, #568) into a
   0700 folder, and deleted however
   it ends. It is written first (#515): when the first gateway's settings cannot be read here (from
   an agent's session Kiro Crew refuses its dashboard token), nothing is made, and the line for
   the person's own terminal is printed;
3. the line that names the new home ``kirocrew-factory-<n>`` and its port, the first from 5600 up
   that no home of this machine uses and nothing listens on; then the check of section 4 and the
   bundle folder of section 5 (the fetch, ``assemble``, its sums and its pin), and ``install.sh
   factory`` into that home on that port, with one ``--gitlab-host`` for each GitLab host the first
   gateway's forges name (#404: the new gateway refuses a GitLab host it does not know);
4. the bundle applied to the new home with ``install.sh factory config --as added``;
5. the end check of section 14 on the new gateway.

**On another machine** (``carrier add <user@host>``), the same with the copy over ssh:

1. ``ssh -o BatchMode=yes <user@host> true`` must work; else nothing changes and two lines say
   what to do; then the bundle as in step 2 above, written here first (#515);
2. the one line there, at the tag of this carrier's own release, then ``carrier add --make-home``
   there (step 1 above, on that machine); when the one line fails, nothing of the first gateway
   has left this machine, and two lines say what to do;
3. the bundle, copied over ssh into a 0700 folder there and applied there with
   ``carrier add --apply`` (``install.sh factory config --as added``), then deleted on both sides
   however it ends;
4. the end check of section 14, run there over ssh (by ``carrier add --apply``).

With ``--commit <full sha>`` (section 8, #433) both forms install that commit of the default
branch, as ``carrier install --commit`` does: the same check, a bundle folder whose ``TAG`` is
``stand-<commit12>``, and over ssh the one line at ``@<full sha>`` and the same ``--commit`` on
``--make-home`` and ``--apply`` there.

The ssh form is for the person's own terminal, where their ssh agent and keys are: an agent's
sandbox holds no key of the person's. ``--make-home`` and ``--apply`` are the two halves the ssh
form runs on the other machine; a person does not need them.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from carrier import carried as C
from carrier import homes as H
from carrier import install as I

USAGE = ("usage: carrier add [<user@host>] [--from NAME] [--home DIR] [--commit <full sha>]\n"
         "  --from NAME  the first gateway, when this machine has more than one factory home\n"
         "  --home DIR   the new gateway's home (default: kirocrew-factory-<n>, the first free n)\n"
         "  --commit SHA a stand build of one commit of the default branch, as carrier install --commit")
FIRST_PORT = 5600
BUNDLE_FILE = "added-gateway.bundle"
#: ssh and scp; tests point them at stand-ins.
SSH = "ssh"
SCP = "scp"
HOST_RE = re.compile(r"^[A-Za-z0-9_.-]+@[A-Za-z0-9_.:-]+$|^[A-Za-z0-9_.:-]+$")


def parse(args: list[str]) -> dict:
    opts: dict = {"target": None, "from": None, "home": None, "make_home": False, "apply": None,
                  "bundle": None, "gitlab_hosts": [], "commit": None}
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("--from", "--home") and i + 1 < len(args):
            opts[a[2:]] = args[i + 1]
            i += 2
        elif a == "--gitlab-host" and i + 1 < len(args):
            # Given only by the ssh form to --make-home on the other machine.
            opts["gitlab_hosts"].append(args[i + 1])
            i += 2
        elif a == "--commit" and i + 1 < len(args) and opts["commit"] is None:
            opts["commit"] = args[i + 1]
            i += 2
        elif a == "--make-home":
            opts["make_home"] = True
            i += 1
        elif a == "--apply" and i + 3 < len(args) and args[i + 2] == "--bundle":
            opts["apply"], opts["bundle"] = args[i + 1], args[i + 3]
            i += 4
        elif not a.startswith("-") and opts["target"] is None and HOST_RE.match(a):
            opts["target"] = a
            i += 1
        else:
            raise ValueError(USAGE)
    if (opts["make_home"] or opts["apply"]) and (opts["target"] or opts["from"]):
        raise ValueError(USAGE)
    if opts["gitlab_hosts"] and not opts["make_home"]:
        raise ValueError(USAGE)
    return opts


def gitlab_hosts(first: H.Home) -> list[str]:
    """The GitLab hosts of the first gateway's forges (``roles.json``), sorted, each once: the
    ``--gitlab-host`` values of the new gateway's ``install.sh factory``. No ``roles.json`` is no
    forge yet; one that cannot be read raises ``RuntimeError``, before any home is made."""
    path = Path(first.path) / "apps" / "issue-radar-ee" / "data" / "roles.json"
    if not path.exists():
        return []
    try:
        doc = json.loads(path.read_text(encoding="utf-8")) or {}
        forges = doc.get("forges") or {}
        if not isinstance(forges, dict):
            raise ValueError("forges is not a mapping")
    except (OSError, ValueError, AttributeError) as e:
        raise RuntimeError(f"the first gateway's {path} cannot be read ({e})") from None
    hosts = {str(f.get("host")) for f in forges.values()
             if isinstance(f, dict) and f.get("kind") == "gitlab" and f.get("host")}
    return sorted(hosts)


def _listens(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def free_port(start: int = FIRST_PORT) -> int:
    """The first port from *start* up that no home of this machine uses and nothing listens on."""
    used = {h.port for h in H.homes() if h.port is not None}
    port = start
    while port in used or _listens(port):
        port += 1
        if port > 65535:
            raise RuntimeError(f"no free port from {start} up")
    return port


def new_home() -> str:
    """``~/kirocrew-factory-<n>``, the first n from 2 up that is neither a folder nor a home."""
    known = {os.path.realpath(h.path) for h in H.homes()}
    n = 2
    while True:
        path = Path.home() / f"kirocrew-factory-{n}"
        if not path.exists() and os.path.realpath(path) not in known:
            return str(path)
        n += 1


def first_gateway(name: str | None) -> H.Home | str:
    """The first gateway: *name*, or this machine's only factory home. A str is the refusal."""
    factories = [h for h in H.homes() if h.kind == H.FACTORY]
    if name is not None:
        home = H.find(name)
        if home is None or home.kind != H.FACTORY:
            return f"no factory home named {name} on this machine (see `carrier list`)"
        return home
    if len(factories) == 1:
        return factories[0]
    if not factories:
        return "this machine has no factory gateway to add one to; make the first with `carrier install`"
    return ("this machine has several factory homes; name the first gateway with --from NAME ("
            + ", ".join(h.name for h in factories) + ")")


@contextmanager
def _terms_raise() -> Iterator[None]:
    """SIGTERM and SIGHUP end the command through Python's own exit, so every ``finally``
    that deletes the bundle runs (Ctrl-C does already)."""
    def stop(signum, _frame):  # noqa: ANN001
        raise SystemExit(128 + signum)

    old = {s: signal.signal(s, stop) for s in (signal.SIGTERM, signal.SIGHUP)}
    try:
        yield
    finally:
        for s, h in old.items():
            signal.signal(s, h)


@contextmanager
def private_folder() -> Iterator[Path]:
    """A new 0700 folder, deleted with all it holds however the block ends."""
    folder = Path(tempfile.mkdtemp(prefix="carrier-add-"))
    try:
        os.chmod(folder, 0o700)
        yield folder
    finally:
        shutil.rmtree(folder, ignore_errors=True)
        if folder.exists():
            print(f"carrier add: could not delete {folder}: delete it yourself, it holds keys", file=sys.stderr)


def export_bundle(first: H.Home, out: Path) -> str | None:
    """``ee-config export --with-secrets --second-gateway -o <out>`` on the first gateway:
    None, or the line that says why it did not."""
    exe = os.environ.get("IR_EE_CONFIG") or f"{first.path}/apps/issue-radar-ee/bin/ee-config"
    try:
        r = subprocess.run(["bash", exe, "export", "--with-secrets", "--second-gateway", "-o", str(out),
                            "--home", first.path], capture_output=True, text=True, timeout=300,
                           env=H._gateway_env(first))
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"ee-config export on {first.name} could not run ({e.__class__.__name__})"
    if r.returncode != 0 or not out.is_file():
        lines = [ln.strip() for ln in (r.stderr + "\n" + r.stdout).splitlines() if ln.strip()]
        return f"ee-config export on {first.name}: " + (lines[-1] if lines else f"exit {r.returncode}")
    return None


def apply_command(prep: I.Prepared, home: str, bundle: Path) -> list[str]:
    return ["bash", str(prep.ee / "install.sh"), "factory", "config", "--home", home,
            "--from", str(bundle), "--as", "added"]


def apply_and_check(prep: I.Prepared, home: str, bundle: Path) -> int:
    """``install.sh factory config --as added`` (which deletes the bundle itself), the bundle
    deleted here too, then the end check of section 14."""
    try:
        r = subprocess.run(apply_command(prep, home, bundle), cwd=prep.ee, env=H.caller_env())
    finally:
        bundle.unlink(missing_ok=True)
    if r.returncode != 0:
        print(f"carrier add: install.sh factory config --as added ended with exit {r.returncode}; "
              "read its lines above. The new gateway stays as it is.", file=sys.stderr)
        return r.returncode
    passed, lines = I.end_check(home, prep.release)
    print("\n".join(lines))
    return 0 if passed else 1


def plan_home(home_opt: str | None) -> tuple[str, int] | None:
    """The new home and its port, or None after the line that says why there is none."""
    home = I.absolute_home(home_opt) if home_opt else new_home()
    if H.find(home) is not None:
        print(f"carrier add: {home} is already a factory home; the added gateway needs a new one",
              file=sys.stderr)
        return None
    try:
        return home, free_port()
    except RuntimeError as e:
        print(f"carrier add: {e}; nothing was installed", file=sys.stderr)
        return None


def make_home(prep: I.Prepared, home_opt: str | None, hosts: list[str] | None = None,
              planned: tuple[str, int] | None = None) -> tuple[int, str]:
    """Step 1 of either form: ``install.sh factory`` into a new home on a free port (*planned*:
    the home and port :func:`plan_home` chose and the command already named)."""
    planned = planned or plan_home(home_opt)
    if planned is None:
        return 1, I.absolute_home(home_opt) if home_opt else ""
    home, port = planned
    opts = {"port": str(port), "gitlab_hosts": list(hosts or [])}
    return I.install_into("add", prep, opts, home), home


#: #515: in a home ``carrier add`` made here, the first gateway it was added to (its real path).
ADDED_MARK = ".carrier-added-to"


def _has_settings(home: H.Home) -> bool:
    """Whether *home*'s ``roles.json`` names a binding; one that cannot be read counts as
    settings, so a home is never called empty on a guess."""
    path = Path(home.path) / "apps" / "issue-radar-ee" / "data" / "roles.json"
    if not path.exists():
        return False
    try:
        doc = json.loads(path.read_text(encoding="utf-8")) or {}
        return bool(doc.get("bindings"))
    except (OSError, ValueError, AttributeError):
        return True


def empty_added(first: H.Home) -> H.Home | None:
    """#515: a home this machine's ``carrier add`` made for *first* that holds no settings
    (an add that stopped at the copy), or None."""
    want = os.path.realpath(first.path)
    for h in H.homes():
        mark = Path(h.path) / ADDED_MARK
        if h.kind != H.FACTORY or not mark.is_file():
            continue
        try:
            to = mark.read_text(encoding="utf-8").strip()
        except OSError:
            continue
        if to == want and not _has_settings(h):
            return h
    return None


def copy_lines(first: H.Home, home: str) -> list[str]:
    """The two lines that copy *first*'s settings into the added *home*, for a person's terminal."""
    return [f"  carrier config {shlex.quote(first.name)} export --with-secrets --second-gateway -o <file>",
            f"  carrier move apply {shlex.quote(os.path.basename(home.rstrip('/')))} --from <file> --as added"]


def own_terminal_line(opts: dict) -> str:
    """#515: ``carrier add`` as the person runs it in their own terminal, with this run's options."""
    words = ["carrier", "add"] + ([shlex.quote(opts["target"])] if opts.get("target") else [])
    for key in ("from", "home", "commit"):
        if opts.get(key):
            words += [f"--{key}", shlex.quote(str(opts[key]))]
    return "  " + " ".join(words)


def run_local(opts: dict, *, doc: dict | None, build_fn=None) -> int:
    first = first_gateway(opts["from"])
    if isinstance(first, str):
        print(f"carrier add: {first}; nothing was changed", file=sys.stderr)
        return 1
    if not H.running(first):
        print(f"carrier add: the first gateway {first.name} does not answer; start it with "
              f"`carrier start {first.name}`; nothing was changed", file=sys.stderr)
        return 1
    try:
        hosts = gitlab_hosts(first)
    except RuntimeError as e:
        print(f"carrier add: {e}; nothing was changed", file=sys.stderr)
        return 1
    empty = empty_added(first)
    if empty is not None:
        # #515: an add that stopped at the copy; fill that home instead of making another.
        print(f"carrier add: {empty.name} is an added gateway of {first.name} that holds no settings "
              "(an add that stopped at the copy); nothing was made. Fill it in your own terminal:",
              file=sys.stderr)
        print("\n".join(copy_lines(first, empty.path)), file=sys.stderr)
        return 1
    with private_folder() as folder:
        out = folder / BUNDLE_FILE
        # #515: the first gateway's settings are read before anything is made. From an agent's
        # session they cannot be (Kiro Crew refuses the dashboard token to an agent): no home,
        # no port, and the line for the person's own terminal.
        why = export_bundle(first, out)
        if why:
            print(f"carrier add: the settings of {first.name} could not be read here: {why}. "
                  "Nothing was made. Run it in your own terminal, not in a chat:", file=sys.stderr)
            print(own_terminal_line(opts), file=sys.stderr)
            return 1
        planned = plan_home(opts["home"])
        if planned is None:
            return 1
        print(f"carrier add: makes {planned[0]} on port {planned[1]}")
        prep = I.prepare("add", doc=doc, commit=opts["commit"], build_fn=build_fn)
        if isinstance(prep, int):
            return prep
        rc, home = make_home(prep, opts["home"], hosts, planned)
        if rc != 0:
            return rc
        with contextlib.suppress(OSError):
            (Path(home) / ADDED_MARK).write_text(os.path.realpath(first.path) + "\n", encoding="utf-8")
        return apply_and_check(prep, home, out)


def _run(args: list[str], timeout: int) -> subprocess.CompletedProcess:
    """*args* run with its output captured. A program that cannot start or that runs past
    *timeout* is a failed result (exit 255) whose last line says so, never a traceback: each
    step's own refusal and every cleanup still run (review of b346361a)."""
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        why = f"{os.path.basename(args[0])} did not end within {timeout} s"
    except OSError as e:
        why = f"{os.path.basename(args[0])} could not be started ({e.strerror or e.__class__.__name__})"
    return subprocess.CompletedProcess(args, 255, "", why)


def _ssh(target: str, command: str, *, check_only: bool = False) -> subprocess.CompletedProcess:
    return _run([SSH, "-o", "BatchMode=yes", target, command], 60 if check_only else 3600)


def _last(r: subprocess.CompletedProcess) -> str:
    lines = [ln.strip() for ln in ((r.stderr or "") + "\n" + (r.stdout or "")).splitlines() if ln.strip()]
    return lines[-1] if lines else f"exit {r.returncode}"


def code_host(url: str) -> str:
    """The code host of a git address: ``ssh://git@host/...`` or ``git@host:...``."""
    m = re.match(r"^[a-z+]+://(?:[^@/]+@)?([^/:]+)", url) or re.match(r"^(?:[^@/]+@)?([^/:]+):", url)
    return m.group(1) if m else url


def one_line(src: C.Source, commit: str | None = None) -> str:
    """The one line for the other machine: at this carrier's release tag, or at the full sha
    ``--commit`` names (#433)."""
    rev = commit.lower() if commit else src.revision
    return (f"uv tool install --python 3.12 --force "
            f"{shlex.quote(f'git+{src.url}@{rev}#subdirectory=carrier')}")


def _echo(r: subprocess.CompletedProcess) -> None:
    if r.stdout:
        print(r.stdout, end="" if r.stdout.endswith("\n") else "\n")
    if r.stderr:
        print(r.stderr, end="" if r.stderr.endswith("\n") else "\n", file=sys.stderr)


def run_remote(opts: dict, *, doc: dict | None) -> int:
    target = opts["target"]
    first = first_gateway(opts["from"])
    if isinstance(first, str):
        print(f"carrier add: {first}; nothing was changed", file=sys.stderr)
        return 1
    if not H.running(first):
        print(f"carrier add: the first gateway {first.name} does not answer; start it with "
              f"`carrier start {first.name}`; nothing was changed", file=sys.stderr)
        return 1
    try:
        hosts = gitlab_hosts(first)
    except RuntimeError as e:
        print(f"carrier add: {e}; nothing was changed", file=sys.stderr)
        return 1
    try:
        src = C.source(C.direct_url() if doc is None else doc)
        C.check(src, opts["commit"])
    except C.Refused as e:
        print(f"carrier add: {e.code}: {e.text}; nothing was changed", file=sys.stderr)
        return 1
    r = _ssh(target, "true", check_only=True)
    if r.returncode != 0:
        print(f"carrier add: ssh to {target} did not work: {_last(r).rstrip('.')}.")
        print(f"Run `ssh {target} true` in this terminal until it works, then run carrier add again.")
        return 1
    there = None
    try:
        with private_folder() as folder:
            out = folder / BUNDLE_FILE
            # #515: the first gateway's settings are read before anything is made, here or there.
            why = export_bundle(first, out)
            if why:
                print(f"carrier add: the settings of {first.name} could not be read here: {why}. "
                      "Nothing was made. Run it in your own terminal, not in a chat:", file=sys.stderr)
                print(own_terminal_line(opts), file=sys.stderr)
                return 1
            r = _ssh(target, one_line(src, opts["commit"]))
            commit = f" --commit {shlex.quote(opts['commit'].lower())}" if opts["commit"] else ""
            if r.returncode != 0:
                host = code_host(src.url)
                print(f"carrier add: on {target}, uv could not fetch carrier from the code host: {_last(r).rstrip('.')}.")
                print(f"On {target}, check `ssh -T git@{host}` (a certificate may have to be renewed), "
                      "then run carrier add again.")
                return 1
            make = "carrier add --make-home" + commit + (f" --home {shlex.quote(opts['home'])}" if opts["home"] else "") \
                + "".join(f" --gitlab-host {shlex.quote(h)}" for h in hosts)
            r = _ssh(target, make)
            _echo(r)
            home = next((ln[len("home: "):] for ln in reversed((r.stdout or "").splitlines()) if ln.startswith("home: ")), None)
            if r.returncode != 0 or not home:
                print(f"carrier add: the new gateway on {target} was not made; nothing of the first gateway "
                      "left this machine", file=sys.stderr)
                return r.returncode or 1
            r = _ssh(target, "umask 077 && mktemp -d \"${TMPDIR:-/tmp}/carrier-add-XXXXXXXX\"", check_only=True)
            there = (r.stdout or "").strip().splitlines()[-1] if r.returncode == 0 and r.stdout.strip() else None
            if not there:
                print(f"carrier add: could not make a private folder on {target}: {_last(r)}", file=sys.stderr)
                return 1
            remote_file = f"{there}/{BUNDLE_FILE}"
            c = _run([SCP, "-p", "-q", "-o", "BatchMode=yes", str(out), f"{target}:{remote_file}"], 600)
            if c.returncode != 0:
                print(f"carrier add: copying the bundle to {target} failed: {_last(c)}", file=sys.stderr)
                return 1
            r = _ssh(target, f"carrier add --apply {shlex.quote(home)} --bundle {shlex.quote(remote_file)}{commit}")
            _echo(r)
            return r.returncode
    finally:
        if there:
            g = _ssh(target, f"rm -rf {shlex.quote(there)}", check_only=True)
            if g.returncode != 0:
                print(f"carrier add: could not delete {there} on {target}: delete it yourself, it holds keys",
                      file=sys.stderr)


def run(args: list[str], *, doc: dict | None = None, build_fn=None) -> int:
    """``carrier add``. *doc* and *build_fn* default to this package's own (tests pass theirs)."""
    try:
        opts = parse(args)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    with _terms_raise():
        if opts["make_home"]:
            prep = I.prepare("add", doc=doc, commit=opts["commit"], build_fn=build_fn)
            if isinstance(prep, int):
                return prep
            rc, home = make_home(prep, opts["home"], opts["gitlab_hosts"])
            if rc == 0:
                print(f"home: {home}")
            return rc
        if opts["apply"]:
            file = Path(opts["bundle"])
            try:
                prep = I.prepare("add", doc=doc, commit=opts["commit"], build_fn=build_fn)
                if isinstance(prep, int):
                    return prep
                return apply_and_check(prep, I.absolute_home(opts["apply"]), file)
            finally:
                file.unlink(missing_ok=True)
        if opts["target"]:
            return run_remote(opts, doc=doc)
        return run_local(opts, doc=doc, build_fn=build_fn)
