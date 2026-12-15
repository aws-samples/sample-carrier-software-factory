"""Remove what one life-cycle trial made (``docs/designs/lifecycle-stand.md``, step 7; "One trial",
step 8; "Every ``install.sh`` the trial runs").

    trial-clean.sh <run>

Reads ``<run>/made.jsonl`` from its last line to its first and removes each thing with its own tool:

  repository   ``trial-repo.sh delete --forge <forge> --id <trial id>``
  app          ``trial-browser.py --run <run> gh-app-delete <slug>``
  home         a factory home (``.ir-ee-factory``): ``install.sh uninstall --home <home> --purge
               --yes`` of the gateway it lives in (or of the installer bundle in
               ``<E2E_ROOT>/bundle/`` that ``install-gw.sh install --factory`` made it from, else
               the release the home keeps in ``<home>/carrier/ee/``, for a home ``carrier`` made), run as ``gw()`` runs it (``env -i`` with
               ``HOME=<E2E_ROOT>/home`` and ``KIROCREW_HOME=<home>``), then its login service's
               ``bootout`` (macOS) or ``disable --now`` (Linux) if it is still there; any other
               home: ``install-gw.sh clean`` with ``E2E_ROOT=<home>`` and the ``port`` line that
               follows it as ``E2E_PORT``
  label        a factory gateway's login service (``issue-radar-ee.factory.<n>`` or
               ``issue-radar-ee-factory-<n>.service``): ``launchctl bootout`` or ``systemctl --user
               disable --now``, only while it is loaded; any other label is refused
  port         nothing to remove (``check.sh --after`` sees that it is free)
  remote-home  ``trial-server.sh delete-home`` (the run's folder on the trial's server, with the
               factory gateways in it)
  server       ``trial-server.sh delete`` (the ssh alias and the key pair of the trial's server)
  machine      ``<instance>@<trial id>@<profile>@<region>``: ``trial-server.sh machine remove --run
               <run> --instance <id> --region <region> [--profile <profile>]`` (#497: an instance
               launched for the run, asked for where it was launched; only one that carries this
               trial's ``ir-ee-stand-run`` tag)
  sign-in      ``<host>@<HOME>``: ``glab auth logout --hostname <host>`` (GitLab) or ``gh auth
               logout --hostname <host>`` (GitHub) with that HOME, which must be this user's real
               one or a throwaway ``<E2E_ROOT>/home``; the sign-ins of other hosts stay as they are.
               Runs on one machine share it (#450): while another run folder next to this one
               holds the same sign-in line, not cleaned, it is left for that run; the last run out
               signs out, also one that found it there (``by`` :data:`FOUND_BY`) when an earlier
               run left it for this one. A sign-in no trial made is never signed out. #454: on
               GitLab ``install-gw.sh`` first keeps a copy of glab's settings
               (``trial_clean.py keep-glab <host>@<HOME>``, beside ``config.yml``), because
               ``glab auth logout`` leaves the host's ``user:`` line behind. The last run out puts
               that copy back byte for byte when the file differs from it only in that host's
               entry (or deletes the file the sign-in made); when anything else changed since,
               it takes only that host's entry out and leaves the rest as it is now.

Then it deletes ``<run>/also/`` (the leak scan's needles) and ``<run>/browser/`` (the browser's
storage); the rest of ``<run>`` stays for the report.

``install.sh`` and ``install-gw.sh clean`` run only for a gateway under ``$E2E_HOME_PREFIX-``
whose ``HOME`` is not the real one: an uninstall with the real ``HOME`` would reach
``~/.issue-radar-ee``, the operator's real factory gateway. Such a line is refused and kept. The
one exception is a factory home ``install-gw.sh install --factory`` made on Linux in this user's
login session (#276): ``<E2E_ROOT>/factory.user-home`` names the real HOME it ran with, and its
``install.sh uninstall --home <that home>`` runs with it, as it was installed: the uninstall
names that home only (its unit, its line of ``~/.issue-radar-ee/factories``, its shims folder).

Each line removed is written to ``<run>/cleaned.jsonl``, so a second run calls no tool: safe to
run again, and a run cut short goes on where it stopped. Each line there names the place in
``made.jsonl`` of the line it removed; a later line of the same thing (a repository made again
under the same trial id, #447) is removed again, whatever the clock says. A home already gone is not called for.
A line that fails is reported, the others still run; the exit code is then 1.

The tools: ``TRIAL_REPO_CMD``, ``TRIAL_BROWSER_CMD``, ``INSTALL_GW_CMD``, ``TRIAL_SERVER_CMD``, ``GLAB_BIN`` and ``GH_BIN`` (a command line each)
replace the defaults below (tests). Standard library only.
"""
from __future__ import annotations

import glob
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import made  # noqa: E402

E2E_MARK = ".ir-ee-e2e-home"        # install-gw.sh MARK
FY_MARK = ".ir-ee-factory"          # install.sh FY_MARK
LAUNCHD = re.compile(r"issue-radar-ee\.factory\.\d+\Z")
SYSTEMD = re.compile(r"issue-radar-ee-factory-\d+\.service\Z")
SLUG = re.compile(r"[a-z0-9][a-z0-9-]*\Z")
TRIAL_NAME = re.compile(r"trial-([A-Za-z0-9][A-Za-z0-9._-]{0,60})\Z")
# gw()'s PATH without the open shim (testenv/e2e/env.sh E2E_PATH).
GW_PATH = "{h}/.local/bin:{h}/bin:{h}/py/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
DONE = made.CLEANED
GONE_AFTER = ("also", "browser")


class Refused(Exception):
    pass


def tool(var: str, default: list[str]) -> list[str]:
    v = os.environ.get(var, "")
    return shlex.split(v) if v else default


def run(name: str, argv: list[str], env: dict[str, str] | None = None) -> None:
    r = subprocess.run(argv, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                       timeout=1800, check=False)
    for line in r.stdout.strip().splitlines()[-5:]:
        print(f"  {line}")
    if r.returncode:
        raise Refused(f"{name} exited {r.returncode}: {r.stderr.strip()[-300:]}")


key = made.key


def done_keys(run_dir: Path) -> dict[str, dict]:
    """What cleaned.jsonl covers (``made.cleaned``): a later line of made.jsonl for the same thing is
    one made again under the same id, and is removed again (#447)."""
    return made.cleaned(run_dir)


def mark_done(run_dir: Path, rec: dict, how: str, line: int) -> None:
    """One line of cleaned.jsonl; ``line`` is the index in made.jsonl of the last line it covers."""
    out = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "kind": rec.get("kind"),
           "forge": rec.get("forge", ""), "id": rec.get("id"), "how": how, "line": line}
    with (run_dir / DONE).open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(out, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- the throwaway HOME

def throwaway_root(root: str) -> str:
    """*root* as an E2E_ROOT the trial may remove: under ``$E2E_HOME_PREFIX-``, a plain path, and
    its ``home/`` not the real HOME (nor holding it)."""
    pre = os.environ.get("E2E_HOME_PREFIX", "")
    if not pre:
        raise Refused("E2E_HOME_PREFIX is not set (testenv.env): no gateway is removed without it")
    if ".." in root.split("/") or "//" in root or root.endswith("/") or not root.startswith(f"{pre}-") \
            or len(root) <= len(pre) + 1:
        raise Refused(f"{root} is not under {pre}-")
    real = os.path.realpath(Path.home())
    h = os.path.realpath(os.path.join(root, "home"))
    if h == real or real.startswith(h + "/") or os.path.realpath(root) == real:
        raise Refused(f"the HOME of {root} is the real one ({real}): refusing to run install.sh with it")
    return root


def e2e_root_of(home: str) -> str:
    """The trial gateway a factory home was made in: the nearest folder above it with
    install-gw.sh's mark."""
    p = Path(home)
    for d in p.parents:
        if (d / E2E_MARK).is_file():
            return str(d)
    raise Refused(f"{home} is in no trial gateway's E2E_ROOT (no {E2E_MARK} above it): "
                  "its install.sh and HOME are unknown")


def local_install_sh(root: str) -> str | None:
    """The ``install.sh`` a factory home of this trial gateway was made with: the EE folder of the
    installer bundle in ``<E2E_ROOT>/bundle/`` (``install-gw.sh install --factory``, #217, or
    ``--own``, whose agent installs the factory from that bundle, #303), else the EE zip
    ``install-gw.sh`` unpacked into ``<E2E_ROOT>/home/ee/<name>/`` (``install.sh`` sits at the
    zip's top, beside ``app/``)."""
    found = sorted(glob.glob(os.path.join(root, "bundle", "kirocrew-factory-*", "ee",
                                          "issue-radar-ee-*", "install.sh")))
    found = found or sorted(glob.glob(os.path.join(root, "home", "ee", "issue-radar-ee-*", "install.sh")))
    return found[-1] if found else None


def kept_install_sh(home: str) -> str | None:
    """The ``install.sh`` of the release a factory home keeps in ``<home>/carrier/ee/``, as
    ``install.sh factory`` leaves it: a home ``carrier install`` or ``carrier add`` made has no
    bundle in the trial's E2E_ROOT (operation V, ``brief-V.md``)."""
    p = os.path.join(home, "carrier", "ee", "install.sh")
    return p if os.path.isfile(p) and not os.path.islink(p) else None


def factory_user_home(root: str) -> str:
    """The HOME ``install-gw.sh install --factory`` ran ``install.sh factory`` with: the line of
    ``<root>/factory.user-home``, else the throwaway one. A HOME it names must be this user's real
    one or the throwaway one; anything else is refused."""
    h = os.path.join(root, "home")
    f = Path(root) / "factory.user-home"
    if not f.is_file():
        return h
    named = f.read_text(encoding="utf-8").strip()
    if os.path.realpath(named) in (os.path.realpath(h), os.path.realpath(Path.home())):
        return named
    raise Refused(f"{f} names {named!r}, neither this user's HOME nor {h}: the factory home stays")


def gw_env(root: str, home: str, user_home: str | None = None) -> dict[str, str]:
    h = os.path.join(root, "home")
    uh = user_home or h
    user = os.environ.get("USER", "")
    env = {"HOME": uh, "USER": user, "LOGNAME": user, "LANG": "en_US.UTF-8", "PATH": GW_PATH.format(h=h),
           "TMPDIR": f"{h}/tmp/", "KIROCREW_HOME": home}
    if uh != h:   # the login session install.sh factory ran in (install-gw.sh fy_session)
        rt = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
        env.update(XDG_RUNTIME_DIR=rt, DBUS_SESSION_BUS_ADDRESS=os.environ.get("DBUS_SESSION_BUS_ADDRESS")
                   or f"unix:path={rt}/bus")
    return env


def service_of(home: str) -> str:
    r = subprocess.run(["cksum"], input=os.path.realpath(home), capture_output=True, text=True, check=True)
    n = r.stdout.split()[0]
    return f"issue-radar-ee.factory.{n}" if os.uname().sysname == "Darwin" else f"issue-radar-ee-factory-{n}.service"


def stop_service(label: str) -> str:
    """bootout or disable a factory gateway's login service while it is there; what was done."""
    if LAUNCHD.match(label):
        target = f"gui/{os.getuid()}/{label}"
        # #327: a `disable` override outlives the bootout and would refuse the label's next
        # bootstrap ("5: Input/output error"): the label is enabled again either way.
        loaded = not subprocess.run(["launchctl", "print", target], capture_output=True, check=False).returncode
        if loaded:
            run("launchctl bootout", ["launchctl", "bootout", target])
        subprocess.run(["launchctl", "enable", target], capture_output=True, check=False)
        return "bootout" if loaded else "not loaded"
    if SYSTEMD.match(label):
        on = [subprocess.run(["systemctl", "--user", q, "--quiet", label], capture_output=True,
                             check=False).returncode == 0 for q in ("is-enabled", "is-active")]
        if not any(on):
            return "not loaded"
        run("systemctl --user disable", ["systemctl", "--user", "disable", "--now", label])
        return "disable --now"
    raise Refused(f"{label!r} is not a factory gateway's login service: not touched")


# ---------------------------------------------------------------- one line each

def clean_repository(rec: dict) -> str:
    forge, ident = rec.get("forge", ""), str(rec.get("id", ""))
    m = TRIAL_NAME.match(ident.rsplit("/", 1)[-1])
    if forge not in ("gitlab", "github") or "/" not in ident or not m:
        raise Refused(f"{ident!r} on {forge or 'no forge'} is not a trial repository")
    run("trial-repo.sh delete", tool("TRIAL_REPO_CMD", ["bash", str(HERE / "trial-repo.sh")]) + ["delete", "--forge", forge, "--id", m[1]])
    return "trial-repo.sh delete"


def clean_app(rec: dict, run_dir: Path) -> str:
    slug = str(rec.get("id", ""))
    if rec.get("forge") != "github" or not SLUG.match(slug):
        raise Refused(f"{slug!r} is not a GitHub App's slug")
    default = ["uv", "run", "--no-project", "--with", "playwright", "python3", str(HERE / "trial-browser.py")]
    run("trial-browser.py gh-app-delete", tool("TRIAL_BROWSER_CMD", default) + ["--run", str(run_dir), "gh-app-delete", slug])
    return "trial-browser.py gh-app-delete"


def clean_home(rec: dict, port: str) -> str:
    home = str(rec.get("id", ""))
    if not home.startswith("/"):
        raise Refused(f"{home!r} is not an absolute path")
    if not os.path.lexists(home):
        return "gone already"
    if os.path.isfile(os.path.join(home, FY_MARK)):
        root = throwaway_root(e2e_root_of(home))
        bundled = local_install_sh(root)
        found = bundled or kept_install_sh(home)
        if found is None:
            raise Refused(f"no install.sh of Issue Radar EE in {root}/home/ee, {root}/bundle or {home}/carrier/ee: "
                          f"the factory home {home} stays")
        env = gw_env(root, home, factory_user_home(root))
        run("install.sh uninstall", ["env", "-i", *(f"{k}={v}" for k, v in env.items()),
             "bash", found, "uninstall", "--home", home, "--purge", "--yes"])
        where = ("its kept release's" if bundled is None else
                 "its bundle's" if f"{os.sep}bundle{os.sep}" in found[len(root):] else "its gateway's")
        how = f"{where} install.sh uninstall --purge"
        stopped = stop_service(service_of(home))
        return how if stopped == "not loaded" else f"{how}, {stopped}"
    throwaway_root(home)
    if not port:
        raise Refused(f"{home} has no port line after it in made.jsonl: install-gw.sh clean needs E2E_PORT")
    env = {**os.environ, "E2E_ROOT": home, "E2E_PORT": port}
    run("install-gw.sh clean", tool("INSTALL_GW_CMD", ["bash", str(HERE.parent / "e2e" / "install-gw.sh")]) + ["clean"], env=env)
    return "install-gw.sh clean"


SERVER = re.compile(r"([a-z][a-z0-9-]{0,62})@(/.+)\Z")
REMOTE_HOME = re.compile(r"([a-z][a-z0-9-]{0,62}):(/[A-Za-z0-9._/-]+)\Z")


def server_of(lines: list[dict], alias: str) -> str:
    """The E2E_ROOT the ``server`` line of *alias* names: where its ssh config is."""
    for rec in lines:
        m = SERVER.match(str(rec.get("id", ""))) if rec.get("kind") == "server" else None
        if m and m[1] == alias:
            return m[2]
    raise Refused(f"no server line of {alias} in made.jsonl: its ssh config is unknown")


def clean_server(rec: dict) -> str:
    m = SERVER.match(str(rec.get("id", "")))
    if not m:
        raise Refused(f"{rec.get('id')!r} is not <alias>@<E2E_ROOT>")
    run("trial-server.sh delete", tool("TRIAL_SERVER_CMD", ["bash", str(HERE / "trial-server.sh")])
        + ["delete", "--root", m[2], "--alias", m[1]])
    return "trial-server.sh delete"


MACHINE = re.compile(r"((?:i|mi)-[0-9a-f]{8,17})@([A-Za-z0-9][A-Za-z0-9._-]{0,63})@([A-Za-z0-9._-]{0,64})@([A-Za-z0-9._-]{1,64})\Z")


def clean_machine(rec: dict, run_dir: Path) -> str:
    m = MACHINE.match(str(rec.get("id", "")))
    if not m:
        raise Refused(f"{rec.get('id')!r} is not <instance>@<trial id>@<profile>@<region>")
    if m[2] != run_dir.name:
        raise Refused(f"{rec.get('id')} names trial {m[2]}, not this run's {run_dir.name}")
    run("trial-server.sh machine remove", tool("TRIAL_SERVER_CMD", ["bash", str(HERE / "trial-server.sh")])
        + ["machine", "remove", "--run", str(run_dir), "--instance", m[1], "--region", m[4]]
        + (["--profile", m[3]] if m[3] else []))
    return "trial-server.sh machine remove"


def clean_remote_home(rec: dict, lines: list[dict]) -> str:
    m = REMOTE_HOME.match(str(rec.get("id", "")))
    if not m:
        raise Refused(f"{rec.get('id')!r} is not <alias>:<remote dir>")
    run("trial-server.sh delete-home", tool("TRIAL_SERVER_CMD", ["bash", str(HERE / "trial-server.sh")])
        + ["delete-home", "--root", server_of(lines, m[1]), "--alias", m[1], "--home", m[2]])
    return "trial-server.sh delete-home"


HOST = re.compile(r"[A-Za-z0-9][A-Za-z0-9.-]{0,252}(:\d{1,5})?\Z")
#: ``by`` of a sign-in line install-gw.sh writes for a sign-in it found there (#450, item 6).
FOUND_BY = "install-gw.sh (already signed in)"
LEFT_FOR = "left signed in for "


def _cleaned_how(run: Path, rec: dict) -> str | None:
    """How *run* cleaned *rec*'s line (its ``how`` in cleaned.jsonl), or None when it did not."""
    p = run / DONE
    if not p.is_file():
        return None
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.strip():
            done = json.loads(line)
            if key(done) == key(rec):
                return str(done.get("how") or "")
    return None


def sign_in_runs(run_dir: Path, rec: dict) -> tuple[list[str], bool]:
    """#450 item 6: (the other run folders next to *run_dir* that hold *rec*'s sign-in line and
    have not cleaned it; whether one of them, cleaning it, left it for *run_dir*)."""
    waiting, left_here = [], False
    for other in sorted(run_dir.parent.iterdir()) if run_dir.parent.is_dir() else []:
        if other.resolve() == run_dir.resolve() or not (other / "made.jsonl").is_file():
            continue
        if not any(key(r) == key(rec) for r in made.read(other)):
            continue
        how = _cleaned_how(other, rec)
        if how is None:
            waiting.append(other.name)
        elif how.startswith(LEFT_FOR) and run_dir.name in how[len(LEFT_FOR):].split(", "):
            left_here = True
    return waiting, left_here


def clean_sign_in(rec: dict, run_dir: Path | None = None) -> str:
    """#442 item 6: sign the person out of the one host install-gw.sh signed them in on, in the
    HOME it did; every other host's sign-in in that HOME stays as it was."""
    forge, ident = rec.get("forge", ""), str(rec.get("id", ""))
    host, _, home = ident.partition("@")
    if not HOST.match(host) or not home.startswith("/"):
        raise Refused(f"{ident!r} is not <host>@<HOME>")
    real = os.path.realpath(Path.home())
    if os.path.realpath(home) != real:
        if os.path.basename(home) != "home":
            raise Refused(f"{home} is neither this user's HOME nor a throwaway <E2E_ROOT>/home: not touched")
        throwaway_root(os.path.dirname(home))
        if not os.path.isdir(home):
            return "its HOME is gone"
    if run_dir is not None:
        waiting, left_here = sign_in_runs(run_dir, rec)
        # Review of !467: only a sign-in a trial made is handed on and signed out at the end; one
        # every run found there (the person's own) is never handed on, so nobody signs it out.
        made_by_a_trial = rec.get("by") != FOUND_BY or left_here
        if not made_by_a_trial:
            return "found signed in, not made by a trial: left as it is"
        if waiting:
            return LEFT_FOR + ", ".join(waiting)
    if forge == "gitlab":
        cmd = tool("GLAB_BIN", ["glab"])
    elif forge == "github":
        cmd = tool("GH_BIN", ["gh"])
    else:
        raise Refused(f"a sign-in on forge {forge!r}")
    # A logout of a host that has no sign-in succeeds too (glab 1.132), so a second run is safe.
    run(f"{os.path.basename(cmd[0])} auth logout", [*cmd, "auth", "logout", "--hostname", host],
        {**os.environ, "HOME": home})
    back = put_back_glab(home, host) if forge == "gitlab" else ""
    return f"{os.path.basename(cmd[0])} auth logout --hostname {host}{back}"


def glab_config(home: str) -> Path:
    """glab's settings file in *home* (the place glab 1.132 uses without GLAB_CONFIG_DIR)."""
    return Path(home) / ".config" / "glab-cli" / "config.yml"


def glab_copy(home: str, host: str) -> Path:
    """#454: the copy of glab's settings taken before the kit signed in on *host*; ``<copy>.absent``
    when there was no settings file."""
    cfg = glab_config(home)
    return cfg.with_name(f"{cfg.name}.before-trial-{host}")


def keep_glab(ident: str) -> str:
    """``keep-glab <host>@<HOME>``: a copy of glab's settings before the sign-in, once: a copy an
    earlier, cut-off run took is kept, since it is the one from before any trial."""
    host, _, home = ident.partition("@")
    if not HOST.match(host) or not home.startswith("/"):
        raise Refused(f"{ident!r} is not <host>@<HOME>")
    cfg, copy = glab_config(home), glab_copy(home, host)
    absent = copy.with_name(copy.name + ".absent")
    if copy.exists() or absent.exists():
        return f"a copy from before the trial is there already: {copy.name}"
    cfg.parent.mkdir(parents=True, exist_ok=True)
    if not cfg.exists():
        absent.touch(mode=0o600)
        return f"no settings file: {absent.name}"
    fd = os.open(copy, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(cfg.read_bytes())
    return f"kept {copy.name}"


def without_host(text: str, host: str) -> str:
    """glab's settings with the *host* entry under ``hosts:`` taken out: its key line and every
    line under it that is indented deeper. Everything else stays as it is, byte for byte."""
    lines = text.splitlines(keepends=True)
    out, in_hosts, hosts_indent, skip_indent = [], False, -1, -1
    for ln in lines:
        body = ln.rstrip("\r\n")
        indent = len(body) - len(body.lstrip(" "))
        if skip_indent >= 0:
            if body.strip() and indent <= skip_indent:
                skip_indent = -1
            else:
                continue
        if body.strip() and not body.lstrip().startswith("#"):
            if indent <= hosts_indent:
                in_hosts = False
            if body.strip() == "hosts:":
                in_hosts, hosts_indent = True, indent
            elif in_hosts and indent > hosts_indent and body.strip() in (f"{host}:", f'"{host}":', f"'{host}':"):
                skip_indent = indent
                continue
        out.append(ln)
    return "".join(out)


def settings_of(text: str) -> list[tuple[tuple[str, ...], str]]:
    """What glab's settings say, as (key path, value) pairs in order: comments, blank lines,
    indentation width and quoting left out, so a file glab wrote again reads the same."""
    out, stack = [], []   # (indent, key)
    for ln in text.splitlines():
        body = ln.split(" #", 1)[0].rstrip() if not ln.lstrip().startswith("#") else ""
        if not body.strip():
            continue
        indent = len(body) - len(body.lstrip(" "))
        while stack and stack[-1][0] >= indent:
            stack.pop()
        key, sep, value = body.strip().partition(":")
        if not sep:
            out.append((tuple(k for _, k in stack), body.strip()))
            continue
        key = key.strip().strip("\"'")
        value = value.strip().strip("\"'")
        out.append((tuple(k for _, k in stack) + (key,), value))
        stack.append((indent, key))
    # A key with no value and nothing under it (``hosts:`` once its last host is gone) says nothing.
    return [(k, v) for i, (k, v) in enumerate(out)
            if v or any(o[:len(k)] == k and len(o) > len(k) for o, _ in out[i + 1:])]


def same_but_host(a: str, b: str, host: str) -> bool:
    """*a* and *b* say the same, once the *host* entry is taken out of both."""
    return settings_of(without_host(a, host)) == settings_of(without_host(b, host))


def host_block(text: str, host: str) -> tuple[int, int] | None:
    """The lines ``[start, end)`` of the *host* entry under ``hosts:`` in *text* (its key line and
    every line under it that is indented deeper), as :func:`without_host` finds it: the key is
    matched as written, a host with a port included; None when there is none."""
    lines = text.splitlines(keepends=True)
    in_hosts, hosts_indent = False, -1
    for i, ln in enumerate(lines):
        body = ln.rstrip("\r\n")
        indent = len(body) - len(body.lstrip(" "))
        if not body.strip() or body.lstrip().startswith("#"):
            continue
        if indent <= hosts_indent:
            in_hosts = False
        if body.strip() == "hosts:":
            in_hosts, hosts_indent = True, indent
        elif in_hosts and indent > hosts_indent and body.strip() in (f"{host}:", f'"{host}":', f"'{host}':"):
            end = i + 1
            while end < len(lines):
                b = lines[end].rstrip("\r\n")
                if b.strip() and len(b) - len(b.lstrip(" ")) <= indent:
                    break
                end += 1
            return i, end
    return None


USER_LINE = re.compile(r"^\s+user:\s*\S.*$")


def without_user_residue(now: str, before: str, host: str) -> str | None:
    """*now* without the one ``user:`` line glab's logout leaves in the *host* entry (review of
    !485), when that is the only difference from *before*: the entry's other lines and the rest
    of the file are the same text, and *before*'s entry has no ``user:`` line. Else None."""
    a, b = host_block(now, host), host_block(before, host)
    if a is None or b is None:
        return None
    nl, bl = now.splitlines(keepends=True), before.splitlines(keepends=True)
    if nl[:a[0]] != bl[:b[0]] or nl[a[1]:] != bl[b[1]:]:
        return None
    entry_now, entry_before = nl[a[0]:a[1]], bl[b[0]:b[1]]
    if any(USER_LINE.match(x.rstrip("\r\n")) for x in entry_before):
        return None
    users = [k for k, x in enumerate(entry_now) if USER_LINE.match(x.rstrip("\r\n"))]
    if len(users) != 1 or entry_now[:users[0]] + entry_now[users[0] + 1:] != entry_before:
        return None
    return "".join(nl[:a[0]] + entry_before + nl[a[1]:])


def put_back_glab(home: str, host: str) -> str:
    """After the sign-out (review of !472): only what the trial added goes. The copy from before
    the sign-in is written back when the file now says nothing more than it did but the *host*
    entry (glab may have written it again: comments and indentation do not count), so it is
    byte for byte as it was; otherwise only the *host* entry is taken out of the
    file as it is now, so the person's own changes since, other hosts and another run's sign-in
    stay. A host the person had signed in to before is left alone."""
    cfg, copy = glab_config(home), glab_copy(home, host)
    absent = copy.with_name(copy.name + ".absent")
    if not copy.exists() and not absent.exists():
        return ""
    before = copy.read_text(encoding="utf-8") if copy.exists() else ""
    now = cfg.read_text(encoding="utf-8") if cfg.exists() else ""
    if copy.exists() and without_host(before, host) != before:
        fixed = without_user_residue(now, before, host) if now != before else None
        if fixed is not None:
            # #458, run 4: an entry of the host was there before (no sign-in: install-gw.sh signed
            # in), and glab's logout left the sign-in's `user:` line in it. That one line is the
            # only difference, so only it goes: every other line stays as it is now.
            write_back(cfg, fixed.encode("utf-8"))
            note = ", glab's settings put back as they were (the host's entry was there before the trial)"
        else:
            note = ", glab's settings left as they are (the host was there before the trial)"
    elif same_but_host(now, before, host):
        if copy.exists():
            write_back(cfg, copy.read_bytes())
            note = ", glab's settings put back as they were"
        else:
            cfg.unlink(missing_ok=True)
            note = ", glab's settings file it made deleted"
    else:
        write_back(cfg, without_host(now, host).encode("utf-8"))
        note = f", only {host} taken out of glab's settings (they changed since the sign-in)"
    copy.unlink(missing_ok=True)
    absent.unlink(missing_ok=True)
    return note


def write_back(cfg: Path, data: bytes) -> None:
    write = cfg.with_name(f".{cfg.name}.put-back")
    fd = os.open(write, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)
    os.replace(write, cfg)


def port_after(lines: list[dict], i: int) -> str:
    for rec in lines[i + 1:]:
        if rec.get("kind") == "home":
            break
        if rec.get("kind") == "port":
            return str(rec.get("id", ""))
    return ""


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[1] == "keep-glab":
        try:
            print(keep_glab(argv[2]))
        except Refused as e:
            print(f"trial_clean.py keep-glab: {e}", file=sys.stderr)
            return 2
        return 0
    if len(argv) != 2 or argv[1].startswith("-"):
        print(__doc__, file=sys.stderr)
        return 2
    run_dir = Path(argv[1])
    if not run_dir.is_dir():
        print(f"trial-clean.sh: no run folder {run_dir}", file=sys.stderr)
        return 2
    lines, done, failed = made.read(run_dir), done_keys(run_dir), 0
    for i in range(len(lines) - 1, -1, -1):
        rec = lines[i]
        k = key(rec)
        if not made.is_open(i, rec, done):
            continue
        kind, ident = rec.get("kind"), rec.get("id")
        try:
            if kind == "repository":
                how = clean_repository(rec)
            elif kind == "app":
                how = clean_app(rec, run_dir)
            elif kind == "home":
                how = clean_home(rec, port_after(lines, i))
            elif kind == "label":
                how = stop_service(str(ident))
            elif kind == "server":
                # Its remote root first: without the alias the server is out of reach.
                m = SERVER.match(str(ident))
                left = [r for j, r in enumerate(lines) if r.get("kind") == "remote-home" and m
                        and str(r.get("id", "")).startswith(f"{m[1]}:") and made.is_open(j, r, done)]
                if left:
                    raise Refused(f"{left[0]['id']} is not removed yet: the alias stays to reach it")
                how = clean_server(rec)
            elif kind == "remote-home":
                how = clean_remote_home(rec, lines)
            elif kind == "sign-in":
                how = clean_sign_in(rec, run_dir)
            elif kind == "machine":
                how = clean_machine(rec, run_dir)
            elif kind == "port":
                how = "nothing to remove"
            else:
                raise Refused(f"unknown kind {kind!r}")
        except (Refused, OSError, subprocess.SubprocessError) as e:
            failed += 1
            print(f"trial-clean.sh: {kind} {ident}: {e}", file=sys.stderr)
            continue
        # The last line of this thing in made.jsonl is the one cleaned: every earlier one is too.
        mark_done(run_dir, rec, how, i)
        done.setdefault(k, {"line": -1, "ts": ""})["line"] = max(done.get(k, {}).get("line", -1), i)
        print(f"{kind} {ident}: {how}")
    for name in GONE_AFTER:
        p = run_dir / name
        if p.is_symlink() or p.is_file():
            p.unlink()
        elif p.is_dir():
            shutil.rmtree(p)
        else:
            continue
        print(f"deleted {name}/")
    if failed:
        print(f"trial-clean.sh: {failed} line(s) of made.jsonl not removed; run it again after the fix",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
