"""The Kiro sign-in of a factory gateway in a life-cycle trial (``docs/designs/lifecycle-stand.md``,
step 7; "The person's answers", "Kiro sign-in").

    trial-kiro-key.sh --home <factory home>

Writes ``KIRO_API_KEY=<key>`` of ``<TRIAL_STAND>/kiro-api-key`` into ``<home>/.env`` (0600; its
other lines stay), then restarts the gateway through its login service, as ``install.sh factory
restart`` does: ``launchctl kickstart -k gui/<uid>/issue-radar-ee.factory.<cksum>`` on macOS,
``systemctl --user restart issue-radar-ee-factory-<cksum>.service`` on Linux, ``<cksum>`` of the
home's resolved path. Only a home with the mark of ``install.sh factory`` (``.ir-ee-factory``).
Prints nothing on stdout and never the key; what went wrong goes to stderr. Standard library only.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from trial_repo import Refused, private_file  # noqa: E402

MARK = ".ir-ee-factory"
LINE = re.compile(r"^\s*(export\s+)?KIRO_API_KEY=")


def service(home: str) -> list[str]:
    """The restart command of the factory gateway of *home* (install.sh fy_label, fy_unit)."""
    r = subprocess.run(["cksum"], input=home, capture_output=True, text=True, check=True)
    total = r.stdout.split()[0]
    system = os.uname().sysname
    if system == "Darwin":
        return ["launchctl", "kickstart", "-k", f"gui/{os.getuid()}/issue-radar-ee.factory.{total}"]
    if system == "Linux":
        return ["systemctl", "--user", "restart", f"issue-radar-ee-factory-{total}.service"]
    raise Refused(f"a factory gateway runs on macOS or Linux, not {system}")


def write_env(env: Path, key: str) -> None:
    lines = env.read_text(encoding="utf-8").splitlines() if env.is_file() else []
    text = "".join(f"{x}\n" for x in lines if not LINE.match(x)) + f"KIRO_API_KEY={key}\n"
    fd, tmp = tempfile.mkstemp(dir=env.parent, prefix=".env.")
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, env)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="trial-kiro-key.sh", description=__doc__.splitlines()[0])
    p.add_argument("--home", required=True, help="the factory gateway's home (its KIROCREW_HOME)")
    a = p.parse_args(argv)
    try:
        home = os.path.realpath(a.home)
        if not os.path.isfile(os.path.join(home, MARK)):
            raise Refused(f"{a.home} is not a factory home made by install.sh factory (no {MARK})")
        stand = Path(os.environ.get("TRIAL_STAND") or Path.home() / "issue-radar-ee-stand")
        key = private_file(stand / "kiro-api-key").strip()
        if not key or "\n" in key:
            raise Refused(f"{stand / 'kiro-api-key'} must hold one key on one line")
        cmd = service(home)
        write_env(Path(home) / ".env", key)
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                           text=True, timeout=120, check=False)
        if r.returncode:
            raise Refused(f"the key is in {home}/.env, but `{' '.join(cmd)}` failed (exit {r.returncode}): "
                          f"{r.stderr.strip()[-300:]}")
        print(f"trial-kiro-key.sh: the Kiro key is in {home}/.env; restarted {cmd[-1]}", file=sys.stderr)
        return 0
    except (Refused, OSError, subprocess.SubprocessError) as e:
        print(f"trial-kiro-key.sh: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
