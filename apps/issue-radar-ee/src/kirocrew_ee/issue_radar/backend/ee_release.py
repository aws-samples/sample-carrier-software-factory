"""EE (#260, step 2 of ``docs/designs/release-and-update.md``): the release channel's reading side.

A factory gateway reads the index ``latest/latest.json`` of its release channel and says
whether a newer version is out (``docs/modules/release.md``). ``GET /release`` answers with
one object; ``ee-config release`` prints it as one JSON line. Reading changes nothing on the
gateway.

* **The address.** The repository setting ``release_channel`` (the crew store's settings of a
  binding, ``ee-config apply``), when one binding has it; else the file ``CHANNEL`` of the
  package folder that ``install.sh factory`` fills (``ee_factory_start.tools_dir``). A
  package with no ``CHANNEL`` (a stand build) and no setting: no channel, nothing is read.
* **The login.** The ``automation`` credential of the repository, through the broker with
  ``for_host``, and only when the channel's host is that repository's host. For a channel on
  any other host the request carries no login. The token is never printed, logged or put in an
  answer; a redirect is never followed with it (the next request goes without the login).
* **The version.** ``TAG`` of the package folder against the index's ``version``, by the three
  numbers. A rehearsal version (``-test.N``) counts as newer only when the address comes from
  the setting ``release_channel`` (#271), never from ``CHANNEL``; an installed tag that is
  not ``vX.Y.Z`` (``beta-0.1``, ``stand-*``) is compared with nothing.
* **The core.** The index's ``kirocrew`` against the version of the ``kirocrew`` package this
  gateway runs.
"""

from __future__ import annotations

import http.client
import json
import logging
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

#: The repository setting that overrides the package folder's ``CHANNEL``.
SETTING = "release_channel"
CHANNEL_FILE = "CHANNEL"
TAG_FILE = "TAG"
INDEX = "latest/latest.json"
MAX_ADDRESS = 1024
MAX_INDEX_BYTES = 64 * 1024
MAX_LINE_BYTES = 4096
TIMEOUT_SECS = 15
#: Hosts a channel may be read from over plain http (a stand, a test); every other host: https.
LOOPBACK_HOSTS = ("127.0.0.1", "::1", "localhost")

VERSION_RE = re.compile(r"^v(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})(-test\.[1-9][0-9]{0,5})?$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
BUNDLE_RE = re.compile(r"^kirocrew-factory-[0-9a-f]{12}\.zip$")
CORE_RE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z.+-]{0,63}$")


# ------------------------------------------------------------------ the address


def check_address(value: object) -> str:
    """*value* as a channel address (no trailing ``/``), or ``ValueError`` with the reason.

    ``https://``, or ``http://`` to this machine only; no login, query or fragment in it."""
    if not isinstance(value, str) or not value or value != value.strip() or len(value) > MAX_ADDRESS:
        raise ValueError(f"a channel is an address like https://<host>/api/v4/projects/<id>/packages/generic/"
                         f"kirocrew-factory, at most {MAX_ADDRESS} characters")
    if any(ord(c) < 0x21 or ord(c) == 0x7F for c in value):
        raise ValueError("a channel address has no spaces or control characters")
    try:
        parts = urllib.parse.urlsplit(value)
        parts.port  # noqa: B018 - raises on a bad port
    except ValueError:
        raise ValueError("a channel address must be a URL") from None
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("https", "http") or not host:
        raise ValueError("a channel address starts with https://")
    if parts.scheme == "http" and host not in LOOPBACK_HOSTS:
        raise ValueError("a channel address starts with https:// (http:// only to this machine)")
    if parts.username is not None or parts.password is not None or parts.query or parts.fragment or "#" in value:
        raise ValueError("a channel address has no login, query or fragment")
    return value.rstrip("/")


def _host(address: str) -> str:
    """The host of *address* as a forge host is written: lower case, with a port
    only when it is not the scheme's own."""
    parts = urllib.parse.urlsplit(address)
    host = (parts.hostname or "").lower().rstrip(".")
    if ":" in host:
        host = f"[{host}]"
    port = parts.port
    if port is None or (parts.scheme, port) in (("https", 443), ("http", 80)):
        return host
    return f"{host}:{port}"


def _norm_host(host: object) -> str:
    return str(host or "").strip().lower().rstrip(".")


def _one_line(path: Path) -> str | None:
    """The first line of *path*, stripped, or ``None`` when it is missing, empty or unreadable."""
    try:
        with open(path, "rb") as fh:
            raw = fh.read(MAX_LINE_BYTES)
    except OSError:
        return None
    text = raw.decode("utf-8", "replace").splitlines()
    return text[0].strip() if text and text[0].strip() else None


def _package() -> Path:
    from . import ee_factory_start

    return ee_factory_start.tools_dir()


def installed_version() -> str | None:
    """``TAG`` of this gateway's package folder, or ``None``."""
    return _one_line(_package() / TAG_FILE)


def _bindings(roles: dict[str, Any]) -> list[tuple[str, str, Any]]:
    """``(binding id, forge host, repo key or None)`` of every binding, by id."""
    from . import ee_setup_routes as setup

    from . import provider

    out = []
    forges = roles.get("forges") or {}
    for bid, binding in sorted((roles.get("bindings") or {}).items()):
        forge = forges.get(binding.get("forge")) if isinstance(binding, dict) else None
        if not isinstance(forge, dict):
            continue
        # The host as the rest of the app reads it (#333): a GitHub forge is on github.com
        # whether or not its record names the host; a binding is never dropped for that.
        host = _norm_host(provider.normalize_host(forge.get("host"), provider.normalize_provider(forge.get("kind"))))
        try:
            key = setup._repo_key({**forge, "host": host}, str(binding.get("project") or "")) if host else None
        except setup.SetupError:
            key = None
        out.append((bid, host, key))
    return out


def _repo_hosts(bindings: list[tuple[str, str, Any]], binding: str | None) -> list[str]:
    """The hosts of this gateway's repositories, for the line that says why the channel cannot
    be read: the bindings' (only *binding*'s when one was chosen), else the connected
    repositories' (a repository connected without a binding)."""
    from . import store

    hosts = {h for bid, h, _key in bindings if h and (binding is None or bid == binding)}
    if not hosts:
        try:
            hosts = {_norm_host(e.get("host")) for e in store.list_connected_repos() if e.get("host")}
        except Exception:  # noqa: BLE001 - the line still says what it knows
            hosts = set()
    return sorted(hosts)


def _setting_of(key: Any) -> Any:
    """The stored ``release_channel`` of repository *key*, or ``None``; no store is created."""
    from . import crew_store_records as rec
    from . import store

    root = store.provider_root(root=None, provider=key.provider, host=key.host)
    if not rec._crews_path(key.owner, key.repo, root).is_dir():
        return None
    return rec.read_settings(key.owner, key.repo, root).get(SETTING)


def where(roles: dict[str, Any] | None = None) -> dict[str, Any]:
    """Which address is read, from where, and for which binding.

    ``{"channel": address or None, "from": "release_channel" | "CHANNEL" | None,
    "binding": id or None, "problem": text or None}``. The setting of the first binding
    (by id) that has one wins over the package folder's file."""
    from . import ee_creds

    roles = ee_creds.load_roles() if roles is None else roles
    bindings = _bindings(roles)
    for bid, _host_, key in bindings:
        if key is None:
            continue
        value = _setting_of(key)
        if value is None:
            continue
        try:
            return {"channel": check_address(value), "from": SETTING, "binding": bid, "problem": None}
        except ValueError as exc:
            return {"channel": None, "from": SETTING, "binding": bid, "problem": f"release_channel of {bid}: {exc}"}
    raw = _one_line(_package() / CHANNEL_FILE)
    if raw is None:
        return {"channel": None, "from": None, "binding": None, "problem": None}
    try:
        address = check_address(raw)
    except ValueError as exc:
        return {"channel": None, "from": CHANNEL_FILE, "binding": None, "problem": f"{CHANNEL_FILE}: {exc}"}
    host = _host(address)
    same = [bid for bid, h, _key in bindings if h == host]
    return {"channel": address, "from": CHANNEL_FILE, "binding": same[0] if same else None, "problem": None}


# ------------------------------------------------------------------ the version


def parse_version(text: object) -> tuple[tuple[int, int, int], bool] | None:
    """``((major, minor, patch), is_rehearsal)`` of ``vX.Y.Z[-test.N]``, or ``None``."""
    m = VERSION_RE.match(text) if isinstance(text, str) else None
    if m is None:
        return None
    return (int(m[1]), int(m[2]), int(m[3])), m[4] is not None


def is_newer(newest: str, installed: str | None, *, rehearsal_ok: bool = False) -> bool:
    """Whether *newest* counts as newer than *installed*: by the three numbers, and never
    against an installed tag that is not a version. A rehearsal counts only with
    *rehearsal_ok*: when the address comes from the setting ``release_channel`` (#271)."""
    new = parse_version(newest)
    have = parse_version(installed)
    if new is None or have is None or (new[1] and not rehearsal_ok):
        return False
    return new[0] > have[0]


def _core_version() -> str:
    from . import ee_setup_routes as setup

    return setup._core_version()


def read_index(body: bytes) -> dict[str, Any]:
    """The checked index, or ``ValueError`` naming what is wrong (never the body)."""
    if len(body) > MAX_INDEX_BYTES:
        raise ValueError(f"the index is larger than {MAX_INDEX_BYTES // 1024} KiB")
    try:
        doc = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise ValueError("the index is not JSON") from None
    if not isinstance(doc, dict):
        raise ValueError("the index is not a JSON object")
    checks = (("version", VERSION_RE), ("sha256", SHA256_RE), ("kirocrew", CORE_RE),
              ("commit", COMMIT_RE), ("bundle", BUNDLE_RE))
    for name, rule in checks:
        value = doc.get(name)
        if not isinstance(value, str) or not rule.match(value):
            raise ValueError(f"the index has no valid {name}")
    return {name: doc[name] for name, _rule in checks}


# ------------------------------------------------------------------ the read


class _Redirect(Exception):
    def __init__(self, code: int, location: str) -> None:
        super().__init__(f"redirect {code}")
        self.code = code
        self.location = location


class _StopRedirect(urllib.request.HTTPRedirectHandler):
    """Never follows: the caller decides, and sends the next request without the login."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001 - urllib's signature
        raise _Redirect(code, newurl)


#: No redirect handling of urllib's own (it would copy the login to the new address), and no
#: outbound proxy for this machine's addresses (a stand, a sign-in proxy), as ``ee_creds`` does.
_OPENER = urllib.request.build_opener(_StopRedirect)
_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _StopRedirect)


def _get(url: str, token: str | None, cap: int = MAX_INDEX_BYTES) -> tuple[int, bytes]:
    """A seam for tests: ``(status, at most cap + 1 bytes)``; an HTTP error status is an answer;
    a redirect raises :class:`_Redirect`."""
    headers = {"Accept": "application/json" if url.endswith(".json") else "text/markdown, text/plain"}
    if token is not None:
        headers["PRIVATE-TOKEN"] = token
    req = urllib.request.Request(url, headers=headers, method="GET")
    local = (urllib.parse.urlsplit(url).hostname or "").lower() in LOOPBACK_HOSTS
    try:
        with (_LOCAL_OPENER if local else _OPENER).open(req, timeout=TIMEOUT_SECS) as resp:
            return resp.status, resp.read(cap + 1)
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, exc.read(cap + 1)
        finally:
            exc.close()


def _login(roles: dict[str, Any], host: str, binding: str | None) -> str | None:
    """The token of the repository's read account on *host*, or ``None`` when there is none.
    Raises ``ee_creds.CredentialError``."""
    from . import ee_creds, identity

    ref = identity.resolve(roles, host, identity.AUTOMATION, binding)
    if ref is None:
        return None
    return ee_creds.token(ref, for_host=host).value


def _fetch(address: str, host: str, token: str | None, via: str | None, path: str = INDEX,
           cap: int = MAX_INDEX_BYTES) -> tuple[int, bytes]:
    """The answer for *path* under the channel (the index by default). The login goes only to
    the address itself; one redirect to an https address (or to the sign-in proxy) is followed
    without it."""
    url = f"{address}/{path}"
    if via and url.startswith(f"https://{host}/"):
        url = via + url[len(f"https://{host}"):]
    try:
        return _get(url, token, cap)
    except _Redirect as first:
        nxt = urllib.parse.urljoin(url, first.location)
        parts = urllib.parse.urlsplit(nxt)
        local = (parts.hostname or "").lower() in LOOPBACK_HOSTS
        if parts.scheme != "https" and not (parts.scheme == "http" and local):
            raise ValueError(f"the channel answered with a redirect to {parts.scheme}://{parts.hostname}, "
                             "which is not followed") from None
        try:
            return _get(nxt, None, cap)
        except _Redirect:
            raise ValueError("the channel answered with more than one redirect") from None


#: What works where the channel cannot be read (#333): the bundle by hand, as before the button.
#: #692: what a gateway with no channel says, in the person's words. The first release on GitHub has
#: none (its `factory.yml` carries no channel address), and a gateway keeps the channel it was
#: installed with, so the way to upgrade is the install line at a newer tag (guide page 08).
NO_CHANNEL = ("This install has no update channel, so it is not told when a newer release is out. "
              "To upgrade, install carrier again with its install line at the newer release's tag (vX.Y.Z), "
              "then run carrier upgrade with this factory's name (guide page 08, Upgrade)")

UPGRADE_BY_BUNDLE = ("Get the bundle of the new release from the person who gave you this one, "
                     "and upgrade from it (upgrade.md)")


def _channel_login(roles: dict[str, Any], found: dict[str, Any], host: str) -> tuple[str | None, str | None, str | None]:
    """``(token, via, why no login was sent)`` for the channel on *host*: the repository's read
    account only when the channel is on that repository's host. Raises ``ee_creds.CredentialError``."""
    from . import ee_via

    bindings = _bindings(roles)
    binding = found["binding"]
    binding_host = next((h for bid, h, _key in bindings if bid == binding), None)
    if binding_host is not None and binding_host == host:
        token = _login(roles, host, binding)
        via = ee_via.of_host(host, roles)
        return token, via, None if token is not None else f"this gateway has no read account for {host}"
    repo_hosts = _repo_hosts(bindings, binding)
    if not repo_hosts:
        return None, None, (f"the release channel is on {host} and no repository is connected to this gateway, "
                            f"so it cannot read it. {UPGRADE_BY_BUNDLE}")
    # The beta's limit, said (the owner's ruling on #333): only a gateway whose repository is on
    # the channel's own host reads it.
    return None, None, (f"the release channel is on {host}; this gateway's repository is on "
                        f"{', '.join(repo_hosts)}, so it cannot read it. {UPGRADE_BY_BUNDLE}")


# ------------------------------------------------------------------ the bundle (step 4)

#: The largest bundle a gateway downloads (a release bundle is about 10 MB).
MAX_BUNDLE_BYTES = 512 * 1024 * 1024
_CHUNK = 1024 * 1024


def _stream(url: str, token: str | None, dest: Path) -> tuple[int, str]:
    """A seam for tests: GET *url* into *dest*; ``(status, sha256 of what was written)``. An
    HTTP error status writes nothing; a redirect raises :class:`_Redirect`; more than
    :data:`MAX_BUNDLE_BYTES` raises ``ValueError``."""
    import hashlib

    headers = {"Accept": "application/zip, application/octet-stream"}
    if token is not None:
        headers["PRIVATE-TOKEN"] = token
    req = urllib.request.Request(url, headers=headers, method="GET")
    local = (urllib.parse.urlsplit(url).hostname or "").lower() in LOOPBACK_HOSTS
    try:
        resp = (_LOCAL_OPENER if local else _OPENER).open(req, timeout=TIMEOUT_SECS)
    except urllib.error.HTTPError as exc:
        exc.close()
        return exc.code, ""
    digest, size = hashlib.sha256(), 0
    with resp, open(dest, "wb") as out:
        while True:
            chunk = resp.read(_CHUNK)
            if not chunk:
                break
            size += len(chunk)
            if size > MAX_BUNDLE_BYTES:
                raise ValueError(f"the bundle is larger than {MAX_BUNDLE_BYTES // (1024 * 1024)} MB")
            digest.update(chunk)
            out.write(chunk)
    return resp.status, digest.hexdigest()


def download(version: str, bundle: str, sha256: str, dest: Path, roles: dict[str, Any] | None = None) -> str | None:
    """Download the bundle *bundle* of *version* from this gateway's channel into *dest*, with the
    same address, login and redirect rules as :func:`check`. ``None`` when it is there and its
    sha256 is *sha256*; else the reason, and no file is left at *dest*."""
    from . import ee_creds

    if not VERSION_RE.match(version or "") or not BUNDLE_RE.match(bundle or "") or not SHA256_RE.match(sha256 or ""):
        return "the release names no valid version, bundle or sha256"
    roles = ee_creds.load_roles() if roles is None else roles
    found = where(roles)
    if found["problem"] or found["channel"] is None:
        return found["problem"] or "no channel"
    address = found["channel"]
    host = _host(address)
    try:
        token, via, _why = _channel_login(roles, found, host)
    except ee_creds.CredentialError as exc:
        return f"the read account for {host} cannot be used ({exc.code})"
    url = f"{address}/{version}/{bundle}"
    if via and url.startswith(f"https://{host}/"):
        url = via + url[len(f"https://{host}"):]
    why = _download_to(url, token, dest, host, sha256)
    if why is not None:
        dest.unlink(missing_ok=True)  # a bundle that is not the published one is never kept
    return why


def _download_to(url: str, token: str | None, dest: Path, host: str, sha256: str) -> str | None:
    try:
        try:
            status, got = _stream(url, token, dest)
        except _Redirect as first:
            nxt = urllib.parse.urljoin(url, first.location)
            parts = urllib.parse.urlsplit(nxt)
            local = (parts.hostname or "").lower() in LOOPBACK_HOSTS
            if parts.scheme != "https" and not (parts.scheme == "http" and local):
                return f"the channel answered with a redirect to {parts.scheme}://{parts.hostname}, which is not followed"
            try:
                status, got = _stream(nxt, None, dest)
            except _Redirect:
                return "the channel answered with more than one redirect"
    except ValueError as exc:
        return str(exc)
    except (urllib.error.URLError, http.client.HTTPException, OSError, TimeoutError) as exc:
        return f"could not reach {host} ({type(exc).__name__})"
    if not 200 <= status < 300:
        return f"the bundle answered HTTP {status}"
    if got != sha256:
        return "the downloaded bundle does not match the published sha256"
    return None


def _answer(**kw: Any) -> dict[str, Any]:
    out: dict[str, Any] = {"installed": None, "newest": None, "newer": False, "rehearsal": False, "sha256": None,
                           "kirocrew": None, "core": None, "core_fits": False, "channel": None, "from": None,
                           "login": False, "error": None}
    out.update(kw)
    return out


#: The note of a version, next to its bundle (design section 4), and the section the notice shows.
NOTE_FILE = "UPGRADE-NOTE.md"
NOTE_SECTION = "## What changed"


def changed_of(body: bytes) -> tuple[list[str], bool]:
    """``(lines, cut)``: the lines of the note's whole "What changed" section, and whether the
    note went on past :data:`MAX_INDEX_BYTES` inside that section (#651), or ``ValueError``
    naming what is wrong. Only the bytes up to that size are read. The lines are Markdown: the
    dashboard renders them as an issue's description, with no image and no raw HTML."""
    over = len(body) > MAX_INDEX_BYTES
    body = body[:MAX_INDEX_BYTES]
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError as exc:
        # A cut can split the last character; anything else is not UTF-8.
        if not over or exc.start < len(body) - 3:
            raise ValueError("the note is not UTF-8") from None
        text = body[:exc.start].decode("utf-8")
    lines, inside, ended = [], False, False
    for line in text.splitlines():
        if line.strip() == NOTE_SECTION:
            inside = True
            continue
        if inside and line.startswith("## "):
            ended = True
            break
        if inside:
            lines.append(line.rstrip())
    cut = over and inside and not ended
    if cut and lines and not text.endswith(("\n", "\r")):
        lines.pop()  # the line the cut went through
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    if not lines:
        raise ValueError(f"the note has no \"{NOTE_SECTION[3:]}\" section")
    return ["".join(c for c in line if c == "\t" or ord(c) >= 0x20) for line in lines], cut


def check(roles: dict[str, Any] | None = None, *, notice: bool = False) -> dict[str, Any]:
    """Read the channel once and say what it holds (``GET /release``). Never raises for
    an unreadable channel: ``error`` says why.

    *notice* (the dashboard's look, step 3): the answer also has ``bundle_url``, the bundle's
    address on the channel, and, for a version that counts as newer, ``changed`` (the lines of
    its note's "What changed") or ``note_error``; the note is read with the same login."""
    from . import ee_creds, ee_via

    installed = installed_version()
    core = _core_version()
    roles = ee_creds.load_roles() if roles is None else roles
    found = where(roles)
    base = {"installed": installed, "core": core, "channel": found["channel"], "from": found["from"]}
    if found["problem"]:
        return _answer(**base, error=found["problem"])
    address = found["channel"]
    if address is None:
        # #692: the package folder has no CHANNEL and no repository has the setting
        # release_channel; said in the person's words, with the way to upgrade.
        return _answer(**base, error=NO_CHANNEL)
    host = _host(address)
    try:
        token, via, why_no_login = _channel_login(roles, found, host)
    except ee_creds.CredentialError as exc:
        return _answer(**base, error=f"the read account for {host} cannot be used ({exc.code})")
    login = token is not None
    base["login"] = login
    try:
        status, body = _fetch(address, host, token, via)
    except ValueError as exc:
        return _answer(**base, error=str(exc))
    except (urllib.error.URLError, http.client.HTTPException, OSError, TimeoutError) as exc:
        return _answer(**base, error=f"could not reach {host} ({type(exc).__name__})")
    if via and (ee_via.is_page(body) or status in (401, 403) and not ee_via.is_forge_refusal(body)):
        return _answer(**base, error=ee_via.expired(host))
    if via:
        ee_via.note_answer(host)
    if not 200 <= status < 300:
        reason = {401: "a sign-in is needed", 403: "the account may not read it",
                  404: "no index at this address"}.get(status, "")
        text = f"the channel answered HTTP {status}" + (f": {reason}" if reason else "")
        if status in (401, 403, 404) and why_no_login:
            # The reason and the way that works come first; the answer stays, after it (#333).
            text = f"{why_no_login} (the channel answered HTTP {status})"
        return _answer(**base, error=text)
    if ee_via.is_page(body):
        return _answer(**base, error=ee_via.page_message(host) if login else
                       f"the channel answered with a web page, not the index ({why_no_login})")
    try:
        index = read_index(body)
    except ValueError as exc:
        return _answer(**base, error=str(exc))
    newest = index["version"]
    # A rehearsal counts as newer only on the address the setting names (the stand, the trial):
    # an installed factory reads CHANNEL, which a rehearsal's bundle points at the real channel.
    out = _answer(**base, newest=newest, newer=is_newer(newest, installed, rehearsal_ok=found["from"] == SETTING),
                  rehearsal=bool(parse_version(newest) and parse_version(newest)[1]), sha256=index["sha256"],
                  kirocrew=index["kirocrew"], core_fits=index["kirocrew"] == core)
    if notice:
        out.update(bundle_url=f"{address}/{newest}/{index['bundle']}", changed=None, changed_cut=False,
                   note_error=None, release_url=None, repository=None)
        if out["newer"]:
            out.update(_note(address, host, token, via, newest))
            out.update(_project(address, host, token, via, newest))
    return out


#: A GitLab project path: groups and the project's name (#651).
_PROJECT_PATH_RE = re.compile(r"^[A-Za-z0-9_.][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_.][A-Za-z0-9_.-]*)+$")


def _project(address: str, host: str, token: str | None, via: str | None, version: str) -> dict[str, Any]:
    """#651: ``{"release_url": ..., "repository": {...}}`` of the project whose package the channel
    is, read from the code host with the same login, so the notice links ``#123`` to that
    project's issue and a cut note to the release of *version*. An address that is not a GitLab
    package, an answer that is not the project, or one whose ``web_url`` is not an https address
    on the channel's host gives ``{}``: the notice then has no such links."""
    m = _PACKAGE_RE.match(address)
    if m is None:
        return {}
    root, project = m["api"].rsplit("/", 1)
    try:
        status, body = _fetch(root, host, token, via, project)
    except (ValueError, urllib.error.URLError, http.client.HTTPException, OSError, TimeoutError):
        return {}
    if not 200 <= status < 300 or len(body) > MAX_INDEX_BYTES:
        return {}
    try:
        doc = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return {}
    web, path = (doc.get("web_url"), doc.get("path_with_namespace")) if isinstance(doc, dict) else (None, None)
    if not isinstance(web, str) or not isinstance(path, str) or not _PROJECT_PATH_RE.match(path):
        return {}
    parts = urllib.parse.urlsplit(web)
    if (parts.scheme != "https" or _norm_host(parts.hostname) != _norm_host(host) or parts.port is not None
            or parts.username or parts.password or parts.query or parts.fragment
            or parts.path.rstrip("/") != f"/{path}"):
        return {}
    owner, name = path.rsplit("/", 1)
    base = f"https://{_norm_host(host)}/{path}"
    return {"release_url": f"{base}/-/releases/{urllib.parse.quote(version, safe='')}",
            "repository": {"provider": "gitlab", "host": _norm_host(host), "owner": owner, "repo": name}}


def _note(address: str, host: str, token: str | None, via: str | None, version: str) -> dict[str, Any]:
    """``{"changed": [...], "changed_cut": bool}`` from the note of *version*, or
    ``{"note_error": why}``."""
    from . import ee_via

    try:
        status, body = _fetch(address, host, token, via, f"{version}/{NOTE_FILE}")
    except ValueError as exc:
        return {"note_error": str(exc)}
    except (urllib.error.URLError, http.client.HTTPException, OSError, TimeoutError) as exc:
        return {"note_error": f"could not reach {host} ({type(exc).__name__})"}
    if not 200 <= status < 300:
        return {"note_error": f"the note answered HTTP {status}"}
    if ee_via.is_page(body):
        return {"note_error": "the note answered with a web page"}
    try:
        lines, cut = changed_of(body)
        return {"changed": lines, "changed_cut": cut}
    except ValueError as exc:
        return {"note_error": str(exc)}


# ------------------------------------------------------------------ the release on the code host (#643)

#: The channel is the generic package of a GitLab project (``tools/release.py``): the project's
#: API is the part of the address before ``/packages/generic/<name>``.
_PACKAGE_RE = re.compile(r"^(?P<api>https?://[^/?#]+(?:/[^/?#]+)*?/api/v4/projects/[^/?#]+)/packages/generic/[^/?#]+$")
#: The release page's line that names the bundle and its sha256 (``tools/release.py``, step 6).
RELEASE_LINE = "Bundle `{bundle}`, sha256 `{sha256}`."
#: The release page holds the whole note; it is read up to this size.
MAX_RELEASE_BYTES = 1024 * 1024
_TOP_COMMIT_RE = re.compile(r"^kirocrew-factory-[0-9a-f]{12}/COMMIT$")


def bundle_commit(path: Path) -> str:
    """The commit the bundle at *path* was built from: its one ``kirocrew-factory-<12>/COMMIT``,
    which must agree with the folder's name. ``ValueError`` names what is wrong."""
    import zipfile
    import zlib

    try:
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if _TOP_COMMIT_RE.match(n)]
            if len(names) != 1:
                raise ValueError(f"the bundle holds {len(names)} COMMIT files at its top, not one")
            info = z.getinfo(names[0])
            if info.file_size > 128:
                raise ValueError("the bundle's COMMIT is not one commit")
            text = z.read(info).decode("utf-8", "replace").strip()
    except zipfile.BadZipFile:
        raise ValueError("the bundle is not a zip file") from None
    except (RuntimeError, NotImplementedError, EOFError, zlib.error, zipfile.LargeZipFile) as exc:
        # Review of !675: an encrypted member (RuntimeError), a compression this Python cannot
        # read (NotImplementedError) or a cut or broken stream is a refusal like any other.
        raise ValueError(f"the bundle's COMMIT cannot be read ({type(exc).__name__})") from None
    if not COMMIT_RE.match(text):
        raise ValueError("the bundle's COMMIT is not one commit")
    if names[0] != f"kirocrew-factory-{text[:12]}/COMMIT":
        raise ValueError(f"the bundle's folder is not named after its COMMIT {text[:12]}")
    return text


def check_release(version: str, bundle: str, sha256: str, path: Path,
                  roles: dict[str, Any] | None = None) -> str | None:
    """#643: before anything of a downloaded bundle runs, its release on the code host, which the
    channel does not hold: the tag *version* names the commit the bundle was built from, and the
    release page of that tag names *bundle* with *sha256*. ``None`` when both agree; else the
    reason, naming the values that differ. The same address, login and redirect rules as
    :func:`check`; the token is never in the answer."""
    from . import ee_creds, ee_via

    roles = ee_creds.load_roles() if roles is None else roles
    found = where(roles)
    if found["problem"] or found["channel"] is None:
        return found["problem"] or "no channel"
    address = found["channel"]
    host = _host(address)
    m = _PACKAGE_RE.match(address)
    if m is None:
        return (f"the release channel {address} is not the package of a project on {host}, so the release's tag "
                f"cannot be read there; the update is refused. {UPGRADE_BY_BUNDLE}")
    try:
        built = bundle_commit(path)
    except (OSError, ValueError) as exc:
        return f"{exc}; the update is refused"
    if bundle != f"kirocrew-factory-{built[:12]}.zip":
        return f"the bundle {bundle} was built from {built[:12]}; the update is refused"
    try:
        token, via, _why = _channel_login(roles, found, host)
    except ee_creds.CredentialError as exc:
        return f"the read account for {host} cannot be used ({exc.code}); the update is refused"
    page = f"releases/{urllib.parse.quote(version, safe='')}"
    try:
        status, body = _fetch(m["api"], host, token, via, page, cap=MAX_RELEASE_BYTES)
    except ValueError as exc:
        return f"the release {version} on {host}: {exc}; the update is refused"
    except (urllib.error.URLError, http.client.HTTPException, OSError, TimeoutError) as exc:
        return f"could not read the release {version} on {host} ({type(exc).__name__}); the update is refused"
    if status == 404:
        return f"{host} has no release {version}: the channel offers a release the code host does not; the update is refused"
    if not 200 <= status < 300:
        return f"the release {version} on {host} answered HTTP {status}; the update is refused"
    if len(body) > MAX_RELEASE_BYTES or ee_via.is_page(body):
        return f"the release {version} on {host} answered with no release; the update is refused"
    try:
        doc = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        doc = None
    commit = doc.get("commit") if isinstance(doc, dict) else None
    tagged = commit.get("id") if isinstance(commit, dict) else None
    if not isinstance(doc, dict) or doc.get("tag_name") != version or not isinstance(tagged, str) \
            or not COMMIT_RE.match(tagged):
        return f"the release {version} on {host} names no tag and commit; the update is refused"
    if tagged != built:
        return (f"the bundle was built from {built[:12]}, but the tag {version} on {host} names {tagged[:12]}; "
                "the update is refused")
    description = doc.get("description")
    if not isinstance(description, str) or RELEASE_LINE.format(bundle=bundle, sha256=sha256) not in description:
        return (f"the release page of {version} on {host} does not name {bundle} with sha256 {sha256[:12]}, "
                "which the channel offers; the update is refused")
    return None


ROUTES = (("GET", "/release", "release", check, (), False),)
