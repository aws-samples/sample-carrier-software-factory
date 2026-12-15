"""A small client for the routes of Issue Radar EE on one gateway, for the trial's checks.

The gateway signs a browser in with a one-use dashboard link (``/?token=<t>``, minted with
``kirocrew token --port <port>`` in that gateway's environment). This client does the same with
the token in ``--gateway-token-file``, keeps the session cookie in memory, and sends the
``Origin`` the gateway wants on every call, as ``EE/testenv/e2e/env.sh`` ``api()`` does. Every
answer is saved under ``<run>/api/``, which it#k1 scans. Standard library only.
"""
from __future__ import annotations

import fnmatch
import http.cookiejar
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "/api/apps/issue-radar-ee"


class GatewayError(Exception):
    pass


class Gateway:
    def __init__(self, url: str, token: str, run: Path | None = None, name: str = "gateway"):
        # *name* goes into the saved answers' file names, so two gateways' answers to one route
        # do not overwrite each other under <run>/api/ (operation C reads two).
        self.url, self.token, self.run, self.name = url.rstrip("/"), token, run, name
        self._jar = http.cookiejar.CookieJar()
        self._open = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self._jar))
        self._signed = False
        self._n = 0

    def _sign_in(self) -> None:
        if self._signed:
            return
        if not self.token:
            raise GatewayError("no dashboard token for the factory gateway (--gateway-token-file)")
        q = urllib.parse.urlencode({"token": self.token})
        try:
            with self._open.open(f"{self.url}/?{q}", timeout=30) as r:
                r.read()
        except urllib.error.HTTPError as e:
            raise GatewayError(f"the dashboard link answered HTTP {e.code}") from None
        if not any(True for _ in self._jar):
            raise GatewayError("the dashboard link set no session: the token was used or is too old")
        self._signed = True

    def call(self, method: str, path: str, body: dict | None = None) -> tuple[int, object]:
        """(HTTP status, parsed answer or None) of ``<method> /api/apps/issue-radar-ee<path>``."""
        self._sign_in()
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(f"{self.url}{BASE}{path}", data=data, method=method,
                                     headers={"Origin": self.url, "Accept": "application/json",
                                              "Content-Type": "application/json"})
        try:
            with self._open.open(req, timeout=180) as r:
                status, raw = r.status, r.read()
        except urllib.error.HTTPError as e:
            status, raw = e.code, e.read()
        self._save(method, path, status, raw)
        try:
            return status, json.loads(raw) if raw else None
        except ValueError:
            return status, None

    def get(self, path: str) -> tuple[int, object]:
        return self.call("GET", path)

    def _save(self, method: str, path: str, status: int, raw: bytes) -> None:
        if self.run is None:
            return
        d = Path(self.run) / "api"
        d.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._n += 1
        name = f"{self._n:04d}-{self.name}-{method}-{re.sub(r'[^A-Za-z0-9]+', '_', path)[:80]}-{status}.json"
        (d / name).write_bytes(raw)


# What the operator's working gateway makes and removes by itself while a trial runs, so it#k2
# (``common.k2``) leaves these names out of the folders it compares by name. Each entry is
# (folder under the real HOME, name pattern, why). Anything else that comes or goes is still a
# mismatch (#442).
HOUSEKEEPING = (
    ("workplace/kirocrew-workspace", "subagent_*",
     "a sub-agent's one-run work folder: the core makes it for the run and its session_work_dir "
     "reclaim removes it once only its own residue is left"),
    ("workplace/kirocrew-workspace", "cron_*",
     "a stateless cron run's work folder, made and reclaimed the same way"),
    ("workplace/kirocrew-workspace", "memory-consolidation_*",
     "a memory consolidation call's work folder, made and reclaimed the same way"),
)


def housekeeping(home: Path, folder: Path, name: str) -> bool:
    """True when *name* in *folder* is one the working gateway makes and removes by itself."""
    for rel, pattern, _why in HOUSEKEEPING:
        if Path(folder) == Path(home) / rel and fnmatch.fnmatchcase(name, pattern):
            return True
    return False
