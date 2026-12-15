"""Run a read-only command on this machine or on another one, for the trial's checks.

``Host(None)`` runs it here. ``Host(<alias>)`` runs it through ``ssh <alias>``, the host alias the
trial writes into the trial own gateway's ``~/.ssh/config`` (``docs/designs/
operation-c-add-and-move.md``, "Where it runs"; ``trial-server.sh new``), read with ``ssh -F
<that config>`` when ``ssh_config`` names it (``check.sh --ssh-config``): the tester's own
``~/.ssh/config`` does not have the alias. The command is quoted for the remote shell, so
a path with a space stays one argument. Every output is saved under ``<run>/host/``, which it#k1
scans (``*.txt``). Standard library only.
"""
from __future__ import annotations

import re
import shlex
import subprocess
from pathlib import Path


class Host:
    def __init__(self, alias: str | None = None, run: Path | None = None, ssh_config: str | None = None):
        if alias is not None and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", alias):
            raise ValueError(f"--remote must be an ssh host alias, not {alias!r}")
        self.alias, self.run, self.ssh_config = alias, run, ssh_config or None
        self._n = 0

    @property
    def name(self) -> str:
        return self.alias or "this machine"

    def argv(self, argv: list[str], env: dict[str, str] | None = None) -> list[str]:
        """The command as it runs: as is here; ``ssh <alias> -- <quoted line>`` there."""
        cmd = (["env", *[f"{k}={v}" for k, v in env.items()]] if env else []) + list(argv)
        if self.alias is None:
            return cmd
        cfg = ["-F", self.ssh_config] if self.ssh_config else []
        return ["ssh", *cfg, "-o", "BatchMode=yes", self.alias, "--", shlex.join(cmd)]

    def sh(self, argv: list[str], env: dict[str, str] | None = None, timeout: int = 120) -> tuple[int, str]:
        """(exit code, stdout; stdout and stderr when it failed). A command that cannot start is
        exit 127. The saved output always has both."""
        line = self.argv(argv, env)
        try:
            r = subprocess.run(line, capture_output=True, text=True, timeout=timeout)
            # A command that worked answers with its stdout alone: ssh writes its own warnings
            # (a new host key, a banner) to stderr. A failure keeps both, to say why.
            rc, out = r.returncode, (r.stdout if r.returncode == 0 else r.stdout + r.stderr)
            self._save(argv, rc, r.stdout + r.stderr)
            return rc, out
        except FileNotFoundError as e:
            rc, out = 127, str(e)
        except subprocess.TimeoutExpired:
            rc, out = 124, f"timed out after {timeout} s"
        self._save(argv, rc, out)
        return rc, out

    def exists(self, path: str) -> bool:
        return self.sh(["test", "-e", path])[0] == 0

    def read(self, path: str) -> str | None:
        rc, out = self.sh(["cat", path])
        return out if rc == 0 else None

    def _save(self, argv: list[str], rc: int, out: str) -> None:
        if self.run is None:
            return
        d = Path(self.run) / "host"
        d.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._n += 1
        who = re.sub(r"[^A-Za-z0-9]+", "_", self.alias or "local")
        what = re.sub(r"[^A-Za-z0-9]+", "_", Path(argv[0]).name)[:30]
        (d / f"{who}-{self._n:04d}-{what}-{rc}.txt").write_text(f"$ {shlex.join(argv)}\n{out}", encoding="utf-8")
