"""A GitLab that refuses git over HTTPS: git over SSH under the person's own key
(``docs/modules/config.md``, "A GitLab that takes git over SSH only").

A forge may carry ``git_ssh``: ``user@host[:port]``, where that GitLab takes
git over SSH. The SSH host may be another name than the forge's. Every git the
app or a shim starts for that forge is then sent there by a rewrite; the
remotes keep ``https://<host>/...``, as they do with ``via``. No role's token
ever goes to such a git: SSH signs in with the person's own key, so every fetch
and push arrives as the person. The API and ``glab`` stay on each role's token.
"""

from __future__ import annotations

import re
from typing import Any

from . import ee_creds

#: The ssh the app's own git starts. BatchMode: a key that is missing, expired or
#: needs a passphrase fails at once; nothing ever waits for a person to type.
SSH_COMMAND = "ssh -o BatchMode=yes -o ConnectTimeout=10"
#: The code of a key the code host no longer accepts: the person's sign-in has
#: expired, as with ``ee_via`` (a key or its certificate renewed by signing in
#: lasts hours). One needs-you row says so (``ee_needs_you._stopped``).
SIGN_IN_CODE = "sign_in_required"
_REFUSED: set[str] = set()
_VALUE = re.compile(r"([A-Za-z0-9_][A-Za-z0-9_.-]*)@([A-Za-z0-9][A-Za-z0-9.-]*)(?::([0-9]{1,5}))?\Z")
_EXAMPLE = "git_ssh must be like git@ssh.gitlab.example.com (with :port when it is not 22)"


def check(value: object) -> str:
    """*value* as ``user@host[:port]`` (host in lower case), or ``ValueError`` with the reason."""
    m = _VALUE.match(value) if isinstance(value, str) else None
    if m is None or ".." in m.group(2) or (m.group(3) and not 0 < int(m.group(3)) < 65536):
        raise ValueError(_EXAMPLE)
    return f"{m.group(1)}@{m.group(2).lower()}" + (f":{int(m.group(3))}" if m.group(3) else "")


def of_forge(forge: dict[str, Any]) -> str | None:
    """The checked ``git_ssh`` of *forge*, or ``None`` when it has none. Raises
    ``ee_creds.CredentialError`` for a stored value that is not one: the git
    must not run, and it never falls back to HTTPS with a token."""
    if forge.get("git_ssh") is None:
        return None
    try:
        return check(forge["git_ssh"])
    except ValueError as exc:
        raise ee_creds.CredentialError("git_ssh_invalid", f"forge host {forge.get('host')}: {exc}") from None


def of_host(host: str, roles: dict[str, Any] | None = None) -> str | None:
    """:func:`of_forge` for the forge on *host*."""
    roles = ee_creds.load_roles() if roles is None else roles
    want = str(host or "").strip().lower().rstrip(".")
    for forge in (roles.get("forges") or {}).values():
        if str(forge.get("host") or "").strip().lower().rstrip(".") == want:
            return of_forge(forge)
    return None


def base(value: str) -> str:
    """``ssh://user@host[:port]``: what git's ``insteadOf`` puts in place of ``https://<forge host>``."""
    return f"ssh://{value}"


def ssh_host(value: str) -> str:
    return value.split("@", 1)[1].split(":", 1)[0]


def why(stderr: str) -> str:
    """The cause of a failed git over SSH in plain words, from what ssh said."""
    text = stderr.lower()
    if "host key verification failed" in text:
        return "this machine has not accepted the code host's SSH host key yet"
    if "could not resolve hostname" in text or "connection refused" in text or "timed out" in text:
        return "the SSH host could not be reached"
    return "git over SSH failed"


#: ssh's own words for "no key was accepted": `user@host: Permission denied (publickey,...)`.
#: A file of this machine that cannot be read says `Permission denied` too, with no list after it.
_NO_KEY = re.compile(r"Permission denied \([a-z,-]+\)", re.IGNORECASE)


def refused(stderr: str) -> bool:
    """Whether ssh said the code host accepted no key (missing, expired, or its certificate has)."""
    return _NO_KEY.search(stderr) is not None


def sign_in_message(host: str) -> str:
    return (f"The SSH key for {host} was not accepted. Your sign-in has expired (the key or its certificate is "
            "renewed when you sign in). Sign in again the way you do for your own work; git and everything "
            "else for this code host continue after it.")


def note_refused(host: str) -> str:
    """Note that *host* accepted no key of the person's; returns the sentence to say."""
    _REFUSED.add(str(host).strip().lower().rstrip("."))
    return sign_in_message(host)


def note_answer(host: str) -> None:
    """A git over SSH for *host* worked: the sign-in works."""
    _REFUSED.discard(str(host).strip().lower().rstrip("."))


def sign_in_expired(host: str) -> bool:
    return str(host).strip().lower().rstrip(".") in _REFUSED


def hint(value: str, stderr: str) -> str:
    """One sentence for the person: the cause and what to try."""
    return (f"Git for this code host runs over SSH under your own key ({value}): {why(stderr)}. Check that "
            f"`git ls-remote {base(value)}/<project>.git` works in your terminal, and that the gateway was "
            "started where your SSH agent or key is available.")
