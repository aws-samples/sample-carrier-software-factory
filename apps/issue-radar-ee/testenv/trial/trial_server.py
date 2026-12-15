"""The trial's server: a stand Linux machine the trial own gateway reaches by SSH over SSM
(``docs/designs/operation-c-add-and-move.md``, "How it is checked", "Where it runs"; decision O9).

    trial-server.sh new         --root <E2E_ROOT> --instance <id> [--user <login>] [--alias <name>]
                                [--remote-root <dir>] [--profile <aws profile>] [--region <region>]
    trial-server.sh delete      --root <E2E_ROOT> --alias <name>
    trial-server.sh delete-home --root <E2E_ROOT> --alias <name> --home <remote dir>
    trial-server.sh machine new    --run <run> [--count 1..4] [--template <name>] [--user <login>]
    trial-server.sh machine remove --run <run> [--instance <id>]...
    trial-server.sh machine list

``machine`` (#497) gives a run machines of its own, so it starts on a bare machine and leaves none:

  - ``new`` launches ``--count`` instances (default 1) from the launch template ``ir-ee-stand-run``
    (the conductor's: image, size, no inbound rule, the trial's user and key), tagged
    ``ir-ee-stand=yes`` and ``ir-ee-stand-run=<trial id>`` (the run folder's name), writes a
    ``machine`` line (``<instance>@<trial id>@<profile>@<region>``) per instance into ``made.jsonl``
    at once, waits
    until each runs, SSM reaches it and a shell opens there as ``--user`` (``TRIAL_MACHINE_WAIT_SECS``,
    default 1200), and prints each id with its ``new --instance`` line. It refuses when the trial
    has live machines already;
  - ``remove`` terminates the live instances tagged with this trial's id (or only the
    ``--instance`` ones, which must carry that tag: it refuses any other, a fixed stand machine
    too) and reads back that none is left. ``trial-clean.sh`` calls it for each ``machine`` line;
  - ``list`` names every live per-run machine (any ``ir-ee-stand-run`` tag) with its trial id,
    state and age, so a run cut off leaves machines that can be found.

Every ``machine`` command needs ``--region`` (or ``AWS_REGION``): never the CLI's default, so
``remove`` asks the region (and profile) its line recorded, and an instance AWS no longer knows
there counts as gone only there.

The AWS calls: ``ec2 run-instances`` (from that template, with those tags), ``ec2 describe-instances``,
``ec2 wait instance-running`` / ``instance-terminated`` (``DescribeInstances``), ``ec2
terminate-instances`` and ``ssm describe-instance-information``, besides the ``ssm`` calls below.
The fixed machines (``new --instance``) work as before.

``new`` makes, for the trial own gateway whose ``E2E_ROOT`` is ``--root``:

  - a key pair made for the run: ``<E2E_ROOT>/home/.ssh/<alias>`` (and ``.pub``), its public key
    authorized for ``--user`` (default ``ec2-user``) on the instance through ``aws ssm
    send-command`` (``AWS-RunShellScript``), on a line that ends with ``trial-server <alias>``;
  - the host alias in ``<E2E_ROOT>/home/.ssh/config``, between ``# trial-server <alias> begin`` and
    ``end``, whose ``ProxyCommand`` opens an SSM session (``AWS-StartSSHSession``). Only the
    throwaway home's ``~/.ssh`` is written: never the caller's;
  - the remote root ``--remote-root`` (default ``/home/<user>/ir-ee-trial-<alias>``), made by ``ssh
    <alias>``: the folder the gateways of this run live in on the server. Home 2 of C and move is
    ``<remote root>/factory``.

and prints the alias and the remote root. ``made.jsonl`` gets a ``server`` line (``<alias>@<E2E_ROOT>``)
before anything is made and a ``remote-home`` line (``<alias>:<remote root>``) once the first ssh
made the remote root, so ``trial-clean.sh`` removes them in reverse order:

  - ``delete-home`` copies the trial own gateway's ``install.sh`` (its EE zip, ``<E2E_ROOT>/home/ee/
    issue-radar-ee-*/``) into the remote root, runs ``install.sh uninstall --home <h> --purge --yes``
    there for each factory home in it (the ``.ir-ee-factory`` mark), then deletes the remote root.
    A remote root that is gone changes nothing; without the alias it refuses, because nothing
    could look at the server;
  - ``delete`` takes the key's line off the instance's ``authorized_keys``, deletes the alias block
    and the key pair. A second ``delete`` changes nothing.

It refuses, as ``trial-clean.sh`` does, a ``--root`` outside ``$E2E_HOME_PREFIX-`` or whose home is
the real ``HOME``. ``aws``, ``ssh``, ``scp`` and ``ssh-keygen`` come from ``PATH``. Nothing prints a
key. Standard library only.
"""
from __future__ import annotations

import argparse
import calendar
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import made  # noqa: E402
from trial_clean import Refused, local_install_sh, throwaway_root  # noqa: E402

ALIAS = re.compile(r"[a-z][a-z0-9-]{0,62}\Z")
INSTANCE = re.compile(r"(i|mi)-[0-9a-f]{8,17}\Z")
USER = re.compile(r"[a-z_][a-z0-9_-]{0,31}\Z")
PLAIN = re.compile(r"[A-Za-z0-9._-]{1,64}\Z")       # an AWS profile or region
REMOTE = re.compile(r"/[A-Za-z0-9._/-]+\Z")
RUN_FOLDER = "ir-ee-trial-"     # the last part of every remote root: never a login's home or a folder of its own


def remote_root_ok(rroot: str) -> bool:
    """An absolute folder at least two levels deep, no '..', whose last part is a run folder
    (``ir-ee-trial-<name>``): delete-home deletes it whole."""
    parts = rroot.rstrip("/").split("/")
    return (bool(REMOTE.match(rroot)) and ".." not in parts and len(parts) >= 3
            and parts[-1].startswith(RUN_FOLDER) and len(parts[-1]) > len(RUN_FOLDER))
WAIT_SECS = 120


def begin(alias: str) -> str:
    return f"# trial-server {alias} begin"


def end(alias: str) -> str:
    return f"# trial-server {alias} end"


def ssh_dir(root: str) -> Path:
    return Path(root) / "home" / ".ssh"


def config_text(cfg: Path) -> str:
    return cfg.read_text(encoding="utf-8") if cfg.is_file() else ""


def has_alias(cfg: Path, alias: str) -> bool:
    return begin(alias) in config_text(cfg).splitlines()


def drop_block(text: str, alias: str) -> str:
    out, skip = [], False
    for line in text.splitlines():
        if line == begin(alias):
            skip = True
            continue
        if skip and line == end(alias):
            skip = False
            continue
        if not skip:
            out.append(line)
    return "".join(f"{x}\n" for x in out)


def write_private(p: Path, text: str) -> None:
    fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=f".{p.name}.")
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, p)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def run(argv: list[str], what: str, stdin: str | None = None, timeout: int = 300) -> str:
    r = subprocess.run(argv, input=stdin, capture_output=True, text=True, timeout=timeout, check=False,
                       stdin=None if stdin is not None else subprocess.DEVNULL)
    if r.returncode:
        raise Refused(f"{what} failed (exit {r.returncode}): {r.stderr.strip()[-300:]}")
    return r.stdout


def aws_args(profile: str, region: str) -> list[str]:
    return [*(["--profile", profile] if profile else []), *(["--region", region] if region else [])]


def ssm_shell(instance: str, commands: list[str], profile: str, region: str, what: str) -> None:
    """Run *commands* as root on the instance (AWS-RunShellScript) and wait for success."""
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
        json.dump({"commands": commands}, fh)
        params = fh.name
    try:
        cid = run(["aws", "ssm", "send-command", "--instance-ids", instance, "--document-name", "AWS-RunShellScript",
                   "--parameters", f"file://{params}", "--query", "Command.CommandId", "--output", "text",
                   *aws_args(profile, region)], what).strip()
    finally:
        os.unlink(params)
    if not re.fullmatch(r"[0-9a-f-]{8,64}", cid):
        raise Refused(f"{what}: aws ssm send-command gave no command id")
    deadline = time.monotonic() + WAIT_SECS
    while True:
        # Right after send-command the invocation may not exist yet (InvocationDoesNotExist):
        # an error answer counts as not ready until the deadline.
        r = subprocess.run(["aws", "ssm", "get-command-invocation", "--command-id", cid, "--instance-id", instance,
                            "--query", "Status", "--output", "text", *aws_args(profile, region)],
                           capture_output=True, text=True, timeout=120, check=False, stdin=subprocess.DEVNULL)
        out = r.stdout.strip() if r.returncode == 0 else f"no answer yet ({r.stderr.strip()[-120:]})"
        if out == "Success":
            return
        if out in ("Failed", "Cancelled", "TimedOut", "Undeliverable", "Terminated", "InvalidPlatform", "AccessDenied"):
            raise Refused(f"{what}: the command on {instance} ended {out}")
        if time.monotonic() > deadline:
            raise Refused(f"{what}: the command on {instance} did not end within {WAIT_SECS} s ({out})")
        time.sleep(2)


def ssh(cfg: Path, alias: str, script: str, what: str, timeout: int = 1800) -> str:
    return run(["ssh", "-F", str(cfg), "-o", "BatchMode=yes", alias, "bash -s"], what, stdin=script, timeout=timeout)


def server_record(root: str, alias: str) -> str:
    return f"{alias}@{root}"


# ---------------------------------------------------------------- the commands

def new(a) -> int:
    root = throwaway_root(a.root)
    if not a.instance or not INSTANCE.match(a.instance):
        raise Refused("--instance (or IID): the stand machine's instance id, i-...")
    if not USER.match(a.user):
        raise Refused(f"--user {a.user!r} is not a login name")
    for name, v in (("--profile", a.profile), ("--region", a.region)):
        if v and not PLAIN.match(v):
            raise Refused(f"{name} {v!r}: letters, digits, '.', '_' or '-'")
    alias = a.alias
    rroot = a.remote_root or f"/home/{a.user}/ir-ee-trial-{alias}"
    if not remote_root_ok(rroot):
        raise Refused(f"--remote-root {rroot!r}: an absolute folder at least two levels deep, no '..', "
                      f"named {RUN_FOLDER}<name> (it is deleted whole)")
    run_dir = Path(a.run)
    d = ssh_dir(root)
    cfg, key = d / "config", d / alias
    if has_alias(cfg, alias):
        raise Refused(f"{alias} is in {cfg} already: trial-server.sh delete --root {root} --alias {alias} first")
    made.add(run_dir, "server", server_record(root, alias), by="trial-server.sh")
    d.mkdir(parents=True, exist_ok=True)
    os.chmod(d, 0o700)
    for p in (key, Path(f"{key}.pub")):
        p.unlink(missing_ok=True)
    run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", f"trial-server {alias}", "-f", str(key)], "ssh-keygen")
    pub = Path(f"{key}.pub").read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"ssh-ed25519 [A-Za-z0-9+/=]+ trial-server " + re.escape(alias), pub):
        raise Refused(f"{key}.pub is not the key ssh-keygen was asked for")
    # The alias first: a delete after a failed authorization still knows the instance and the key.
    proxy = ["aws", "ssm", "start-session", "--target", "%h", "--document-name", "AWS-StartSSHSession",
             "--parameters", "portNumber=%p", *aws_args(a.profile, a.region)]
    block = [begin(alias), f"Host {alias}", f"  HostName {a.instance}", f"  User {a.user}",
             f"  IdentityFile {key}", "  IdentitiesOnly yes", f"  UserKnownHostsFile {d / 'known_hosts'}",
             "  StrictHostKeyChecking accept-new", f"  ProxyCommand {' '.join(proxy)}", end(alias)]
    text = config_text(cfg)
    write_private(cfg, (text if not text or text.endswith("\n") else text + "\n") + "\n".join(block) + "\n")
    home = f"/home/{a.user}" if a.user != "root" else "/root"
    q = shlex.quote
    ssm_shell(a.instance, [
        f"install -d -m 700 -o {q(a.user)} -g {q(a.user)} {q(home + '/.ssh')}",
        f"touch {q(home + '/.ssh/authorized_keys')}",
        f"grep -qxF {q(pub)} {q(home + '/.ssh/authorized_keys')} || echo {q(pub)} >> {q(home + '/.ssh/authorized_keys')}",
        f"chown {q(a.user)}:{q(a.user)} {q(home + '/.ssh/authorized_keys')}",
        f"chmod 600 {q(home + '/.ssh/authorized_keys')}",
    ], a.profile, a.region, "authorizing the run's key")
    # The first ssh over the alias makes the remote root. Its line follows only when it worked: a
    # server that answers no ssh (decision O9's assumption fails) gets no folder, and its server
    # line alone lets trial-clean.sh take the key off through SSM. The one case this leaves is an
    # ssh cut after the remote mkdir: an empty folder, 0700, named ir-ee-trial-<alias>, with no
    # gateway in it. Writing the line first instead would leave every run on a server without
    # ssh unable to finish its clean-up, which is the likelier case on a first live trial.
    ssh(cfg, alias, f"set -eu\nmkdir -p {q(rroot)}\nchmod 700 {q(rroot)}\n", "making the remote root")
    made.add(run_dir, "remote-home", f"{alias}:{rroot}", by="trial-server.sh")
    print(f"alias: {alias} (ssh -F {cfg} {alias})")
    print(f"remote root: {rroot}")
    return 0


DELETE_HOME_SH = r"""set -eu
r=$1
[ -d "$r" ] || { echo "gone already"; exit 0; }
for m in "$r"/*/.ir-ee-factory; do
  [ -f "$m" ] || continue
  h=${m%/.ir-ee-factory}
  bash "$r/.trial-install.sh" uninstall --home "$h" --purge --yes
done
rm -rf -- "$r"
echo "removed $r"
"""


def delete_home(a) -> int:
    root = throwaway_root(a.root)
    rroot = a.home
    if not remote_root_ok(rroot):
        raise Refused(f"--home {rroot!r}: an absolute folder at least two levels deep, no '..', "
                      f"named {RUN_FOLDER}<name>")
    cfg = ssh_dir(root) / "config"
    if not has_alias(cfg, a.alias):
        # Without the alias nothing can look at the server: never report its folder as gone.
        raise Refused(f"{a.alias} is not in {cfg}: the remote root {rroot} cannot be reached or checked")
    q = shlex.quote
    there = ssh(cfg, a.alias, f"[ -d {q(rroot)} ] && echo yes || echo no\n", "looking at the remote root").strip()
    if there != "yes":
        print(f"{a.alias}:{rroot}: gone already")
        return 0
    inst = local_install_sh(root)
    if inst is None:
        raise Refused(f"no install.sh of Issue Radar EE in {root}/home/ee: the remote root {rroot} stays")
    run(["scp", "-F", str(cfg), "-q", "-o", "BatchMode=yes", inst, f"{a.alias}:{rroot}/.trial-install.sh"],
        "copying install.sh")
    out = ssh(cfg, a.alias, f"set -- {q(rroot)}\n" + DELETE_HOME_SH, "removing the remote root")
    print("\n".join(line for line in out.splitlines()[-5:]))
    return 0


def delete(a) -> int:
    root = throwaway_root(a.root)
    d = ssh_dir(root)
    cfg, key = d / "config", d / a.alias
    text = config_text(cfg)
    instance = profile = region = user = ""
    lines = text.splitlines()
    if begin(a.alias) in lines:
        block = lines[lines.index(begin(a.alias)):]
        for line in block:
            if line == end(a.alias):
                break
            parts = line.split()
            if parts[:1] == ["HostName"] and len(parts) > 1:
                instance = parts[1]
            elif parts[:1] == ["User"] and len(parts) > 1:
                user = parts[1]
            elif parts[:1] == ["ProxyCommand"]:
                for flag in ("--profile", "--region"):
                    if flag in parts and parts.index(flag) + 1 < len(parts):
                        v = parts[parts.index(flag) + 1]
                        profile, region = (v, region) if flag == "--profile" else (profile, v)
    pub_file = Path(f"{key}.pub")
    pub = pub_file.read_text(encoding="utf-8").strip() if pub_file.is_file() else ""
    did = []
    if pub and INSTANCE.match(instance) and USER.match(user):
        home = f"/home/{user}" if user != "root" else "/root"
        q = shlex.quote
        auth = q(home + "/.ssh/authorized_keys")
        ssm_shell(instance, [f"[ ! -f {auth} ] || {{ grep -vxF {q(pub)} {auth} > {auth}.trial || true; "
                             f"cat {auth}.trial > {auth}; rm -f {auth}.trial; }}"],
                  profile, region, "taking the run's key off the instance")
        did.append(f"the key is off {instance}")
    if begin(a.alias) in lines:
        write_private(cfg, drop_block(text, a.alias))
        did.append(f"the alias is out of {cfg}")
    for p in (key, pub_file):
        if p.exists():
            p.unlink()
            did.append(f"deleted {p.name}")
    print(f"{a.alias}: " + ("; ".join(did) if did else "gone already"))
    return 0


# ---------------------------------------------------------------- a machine per run (#497)

TEMPLATE = "ir-ee-stand-run"    # the launch template the conductor makes (image, size, user, key, tags)
STAND_TAG = "ir-ee-stand"       # what the role's ssm rights match (=yes)
RUN_TAG = "ir-ee-stand-run"     # =<trial id>: what remove matches, and the only instances it ends
LIVE = "pending,running,stopping,stopped"
TRIAL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")
#: A machine line of made.jsonl: <instance>@<trial id>@<profile>@<region>, so its removal asks the
#: account and the region the instance was launched in (the profile may be empty: the default one).
MACHINE = re.compile(r"((?:i|mi)-[0-9a-f]{8,17})@([A-Za-z0-9][A-Za-z0-9._-]{0,63})@([A-Za-z0-9._-]{0,64})@([A-Za-z0-9._-]{1,64})\Z")


def machine_wait_secs() -> int:
    """How long new waits for a shell on a fresh machine (TRIAL_MACHINE_WAIT_SECS, default 20 min)."""
    try:
        return max(1, int(os.environ.get("TRIAL_MACHINE_WAIT_SECS", "1200")))
    except ValueError:
        return 1200


def trial_id(run: str) -> str:
    tid = Path(run).name if run else ""
    if not TRIAL_ID.match(tid):
        raise Refused(f"--run {run!r}: its folder name is the trial id (letters, digits, '.', '_', '-')")
    return tid


def machines(profile: str, region: str, *, tid: str | None = None, ids: list[str] | None = None) -> list[dict]:
    """The live per-run machines: those of trial *tid*, or the instances *ids* (whatever their tags),
    or every one with a run tag. Each ``{id, state, launched, trial}``; ``trial`` is "" when untagged."""
    filters = ["Name=instance-state-name,Values=" + LIVE]
    if tid is not None:
        filters.append(f"Name=tag:{RUN_TAG},Values={tid}")
    elif ids is None:
        filters.append(f"Name=tag-key,Values={RUN_TAG}")
    out = run(["aws", "ec2", "describe-instances", *(["--instance-ids", *ids] if ids else []), "--filters", *filters,
               "--query", "Reservations[].Instances[].{id:InstanceId,state:State.Name,launched:LaunchTime,tags:Tags}",
               "--output", "json", *aws_args(profile, region)], "aws ec2 describe-instances")
    got = []
    for inst in json.loads(out or "[]") or []:
        tags = {t.get("Key"): t.get("Value") for t in inst.get("tags") or []}
        got.append({"id": inst.get("id", ""), "state": inst.get("state", ""), "launched": inst.get("launched", ""),
                    "trial": tags.get(RUN_TAG, "")})
    return got


def _age(launched: str) -> str:
    try:
        # AWS gives the launch time in UTC: read it as UTC, whatever the local zone or its summer time.
        t = calendar.timegm(time.strptime(launched[:19], "%Y-%m-%dT%H:%M:%S"))
    except ValueError:
        return "?"
    mins = max(0, int((time.time() - t) // 60))
    return f"{mins // 60} h {mins % 60} min" if mins >= 60 else f"{mins} min"


def _ready(instance: str, user: str, profile: str, region: str, deadline: float) -> None:
    """Wait until SSM reaches *instance* and a shell opens there as *user*."""
    while True:
        r = subprocess.run(["aws", "ssm", "describe-instance-information", "--filters", f"Key=InstanceIds,Values={instance}",
                            "--query", "InstanceInformationList[0].PingStatus", "--output", "text",
                            *aws_args(profile, region)], capture_output=True, text=True, timeout=120, check=False,
                           stdin=subprocess.DEVNULL)
        if r.returncode == 0 and r.stdout.strip() == "Online":
            break
        if time.monotonic() > deadline:
            raise Refused(f"{instance}: SSM does not reach it after {machine_wait_secs()} s "
                          f"({r.stdout.strip() or r.stderr.strip()[-120:] or 'no answer'})")
        time.sleep(5)
    ssm_shell(instance, [f"runuser -u {shlex.quote(user)} -- true"], profile, region, f"a shell as {user} on {instance}")


def machine_new(a) -> int:
    tid = trial_id(a.run)
    if not 1 <= a.count <= 4:
        raise Refused("--count: 1 to 4 machines")
    if not PLAIN.match(a.template):
        raise Refused(f"--template {a.template!r}: letters, digits, '.', '_' or '-'")
    have = machines(a.profile, a.region, tid=tid)
    if have:
        raise Refused(f"trial {tid} has its machines already: {', '.join(m['id'] for m in have)} "
                      f"(trial-server.sh machine remove --run {a.run} first)")
    tags = f"{{Key={STAND_TAG},Value=yes}},{{Key={RUN_TAG},Value={tid}}}"
    out = run(["aws", "ec2", "run-instances", "--launch-template", f"LaunchTemplateName={a.template}",
               "--count", str(a.count), "--tag-specifications", f"ResourceType=instance,Tags=[{tags}]",
               "--query", "Instances[].InstanceId", "--output", "text", *aws_args(a.profile, a.region)],
              "aws ec2 run-instances")
    ids = out.split()
    if not ids or not all(INSTANCE.match(i) for i in ids):
        raise Refused(f"aws ec2 run-instances gave no instance ids ({out.strip()[:120]!r})")
    # Each one into made.jsonl at once: trial-clean.sh removes it even if the wait below fails.
    for i in ids:
        made.add(Path(a.run), "machine", f"{i}@{tid}@{a.profile}@{a.region}", by="trial-server.sh")
    run(["aws", "ec2", "wait", "instance-running", "--instance-ids", *ids, *aws_args(a.profile, a.region)],
        "aws ec2 wait instance-running", timeout=machine_wait_secs())
    deadline = time.monotonic() + machine_wait_secs()
    for i in ids:
        _ready(i, a.user, a.profile, a.region, deadline)
    for i in ids:
        print(f"machine: {i} (trial {tid}, a shell as {a.user} opens)")
        print(f"  ssh: trial-server.sh new --root <E2E_ROOT> --instance {i} --user {a.user}"
              + "".join(f" {f} {v}" for f, v in (("--profile", a.profile), ("--region", a.region)) if v))
    return 0


def machine_remove(a) -> int:
    tid = trial_id(a.run)
    for i in a.instance:
        if not INSTANCE.match(i):
            raise Refused(f"--instance {i!r} is not an instance id")
    if a.instance:
        named = []
        for i in a.instance:
            # One at a time: an instance terminated long enough ago is not known at all any more
            # (InvalidInstanceID.NotFound), which makes it gone, not a reason to skip the others.
            try:
                named += machines(a.profile, a.region, ids=[i])
            except Refused as e:
                if "InvalidInstanceID.NotFound" not in str(e):
                    raise
        foreign = [m for m in named if m["trial"] != tid]
        if foreign:
            # Never one without this trial's run tag: a fixed stand machine, another run's, anything else.
            raise Refused("not this trial's machine (tag " + RUN_TAG + f"={tid}): "
                          + ", ".join(f"{m['id']} ({RUN_TAG}={m['trial'] or 'none'})" for m in foreign))
        ends = [m["id"] for m in named]
    else:
        ends = [m["id"] for m in machines(a.profile, a.region, tid=tid)]
    if not ends:
        print(f"trial {tid}: no machine left")
        return 0
    run(["aws", "ec2", "terminate-instances", "--instance-ids", *ends, "--query", "TerminatingInstances[].InstanceId",
         "--output", "text", *aws_args(a.profile, a.region)], "aws ec2 terminate-instances")
    run(["aws", "ec2", "wait", "instance-terminated", "--instance-ids", *ends, *aws_args(a.profile, a.region)],
        "aws ec2 wait instance-terminated", timeout=machine_wait_secs())
    still = [m["id"] for m in machines(a.profile, a.region, ids=ends)]
    if still:
        raise Refused(f"still there after terminate: {', '.join(still)}")
    print(f"trial {tid}: terminated {', '.join(ends)}")
    return 0


def machine_list(a) -> int:
    rows = machines(a.profile, a.region)
    if not rows:
        print("no per-run machine")
    for m in sorted(rows, key=lambda m: m["launched"]):
        print(f"{m['id']}  trial {m['trial']}  {m['state']}  up {_age(m['launched'])}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="trial-server.sh", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="what", required=True)
    m = sub.add_parser("machine")
    m.add_argument("action", choices=("new", "remove", "list"))
    m.add_argument("--run", default=os.environ.get("TRIAL_RUN", ""), help="the run folder; its name is the trial id")
    m.add_argument("--count", type=int, default=1)
    m.add_argument("--template", default=TEMPLATE)
    m.add_argument("--user", default="ec2-user")
    m.add_argument("--instance", action="append", default=[], help="remove: only this one (repeatable)")
    m.add_argument("--profile", default=os.environ.get("AWS_PROFILE", ""))
    m.add_argument("--region", default=os.environ.get("AWS_REGION", ""))
    for name in ("new", "delete", "delete-home"):
        s = sub.add_parser(name)
        s.add_argument("--root", required=True, help="E2E_ROOT of the trial own gateway")
        s.add_argument("--alias", default="" if name == "new" else None, required=name != "new")
        if name == "new":
            s.add_argument("--instance", default=os.environ.get("IID", ""))
            s.add_argument("--user", default="ec2-user")
            s.add_argument("--remote-root", default="")
            s.add_argument("--profile", default=os.environ.get("AWS_PROFILE", ""))
            s.add_argument("--region", default=os.environ.get("AWS_REGION", ""))
            s.add_argument("--run", default=os.environ.get("TRIAL_RUN", ""))
        if name == "delete-home":
            s.add_argument("--home", required=True, help="the remote root")
    a = p.parse_args(argv)
    if a.what == "machine":
        try:
            for name, v in (("--profile", a.profile), ("--region", a.region)):
                if v and not PLAIN.match(v):
                    raise Refused(f"{name} {v!r}: letters, digits, '.', '_' or '-'")
            if a.action != "list" and not a.run:
                raise Refused(f"machine {a.action} needs --run or TRIAL_RUN")
            # Named, never the aws CLI's default: remove must ask where new launched, or an instance
            # running in one region would be reported gone because another region does not know it.
            if not a.region:
                raise Refused(f"machine {a.action} needs --region or AWS_REGION")
            if a.action == "new" and not USER.match(a.user):
                raise Refused(f"--user {a.user!r} is not a login name")
            return {"new": machine_new, "remove": machine_remove, "list": machine_list}[a.action](a)
        except (Refused, OSError, subprocess.SubprocessError, ValueError) as e:
            print(f"trial-server.sh machine {a.action}: {e}", file=sys.stderr)
            return 1
    if a.what == "new":
        if not a.run:
            p.error("new needs --run or TRIAL_RUN (made.jsonl)")
        a.alias = a.alias or f"trial-{Path(a.run).name.lower()}"
    if not ALIAS.match(a.alias or ""):
        p.error("--alias: lowercase letters, digits and '-', starting with a letter")
    try:
        return {"new": new, "delete": delete, "delete-home": delete_home}[a.what](a)
    except (Refused, OSError, subprocess.SubprocessError) as e:
        print(f"trial-server.sh {a.what}: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
