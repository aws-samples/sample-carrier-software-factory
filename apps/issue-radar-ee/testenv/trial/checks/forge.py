"""A small read-only forge client for the trial's checks.

It takes a base address, so the tests point it at a loopback fake forge (``--api-base``),
and it saves every answer it reads under ``<run>/api/``, which it#k1 scans. GitLab:
``<base>/api/v4/...``; GitHub: ``<base>/...`` (``https://api.github.com`` on the real
one). Standard library only.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

DEFAULT_BASE = {"github": "https://api.github.com"}


def _only(body: object, keep: tuple[str, ...]) -> object:
    if isinstance(body, dict):
        return {k: body[k] for k in keep if k in body}
    if isinstance(body, list):
        return [_only(b, keep) for b in body]
    return None


class Forge:
    def __init__(self, kind: str, base: str, token: str = "", run: Path | None = None):
        if kind not in ("gitlab", "github"):
            raise ValueError(f"forge must be gitlab or github, not {kind!r}")
        self.kind, self.base, self.token, self.run = kind, base.rstrip("/"), token, run
        self._n = 0

    def _url(self, path: str) -> str:
        prefix = "/api/v4" if self.kind == "gitlab" else ""
        return f"{self.base}{prefix}{path}"

    def get(self, path: str, keep: tuple[str, ...] | None = None) -> tuple[int, object]:
        """(HTTP status, parsed body or None). A 404 is an answer, not an error.

        ``keep`` names the only keys of the answer (an object, or each object of a list) that
        are returned and saved: an answer that carries a value no check may read (the values
        of CI variables) never reaches ``<run>/api/`` or the caller."""
        req = urllib.request.Request(self._url(path), headers={"Accept": "application/json"})
        if self.token:
            req.add_header("PRIVATE-TOKEN" if self.kind == "gitlab" else "Authorization",
                           self.token if self.kind == "gitlab" else f"Bearer {self.token}")
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                status, raw = r.status, r.read()
        except urllib.error.HTTPError as e:
            status, raw = e.code, e.read()
        try:
            body = json.loads(raw) if raw else None
        except ValueError:
            body = None
        if keep is not None:
            body = _only(body, keep)
            raw = json.dumps(body).encode()
        self._save(path, status, raw)
        return status, body

    def _save(self, path: str, status: int, raw: bytes) -> None:
        if self.run is None:
            return
        d = Path(self.run) / "api"
        d.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._n += 1
        name = f"{self._n:04d}-{self.kind}-{re.sub(r'[^A-Za-z0-9]+', '_', path)[:80]}-{status}.json"
        (d / name).write_bytes(raw)

    def signed_in(self) -> bool:
        """Whether the token reads the forge as someone: a private repository answers 404 to
        anyone else, so a 404 proves nothing without it."""
        return bool(self.token) and self.get("/user")[0] == 200

    def login(self) -> str:
        """The login the token reads the forge as; empty when it reads it as no one."""
        status, body = self.get("/user")
        if status != 200 or not isinstance(body, dict):
            return ""
        return str(body.get("username" if self.kind == "gitlab" else "login") or "")

    def repository(self, ident: str) -> int:
        """The status of a repository by its path (``group/name`` or ``owner/name``)."""
        if self.kind == "gitlab":
            return self.get(f"/projects/{urllib.parse.quote(ident, safe='')}")[0]
        return self.get(f"/repos/{ident}")[0]

    def app(self, slug: str) -> int:
        """The status of a GitHub App by its slug."""
        if self.kind != "github":
            raise ValueError("an App is a GitHub thing")
        return self.get(f"/apps/{urllib.parse.quote(slug, safe='')}")[0]
