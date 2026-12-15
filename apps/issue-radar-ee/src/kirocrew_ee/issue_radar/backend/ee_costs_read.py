"""The repositories this gateway's radar serves, for Factory Costs (#319).

Factory Costs has no connection of its own: it reads the code host of each repository the
radar serves, the way the radar reads it. Both apps run in the gateway's own process, so
Factory Costs imports this module (``kirocrew_ee`` is on the import path once the radar's
backend is loaded) and calls it; nothing is copied into Factory Costs' data.

:func:`repositories` lists the bindings of ``roles.json``: the binding id, the code host's
kind and address, the project, the sign-in proxy (``via``) and whether the radar has a read
account for it, else the radar's reason. :func:`read_token` gives the token of that read
account (``automation``, as the radar's own reads use it: ``identity.resolve``) through the
radar's credential broker (``ee_creds.token``, held to the host); the caller keeps it in
memory for one collection and never writes it. The text of a reason never holds a secret.

#547: each entry also names ``sessions``, the chat sessions of the binding's design chats
(the design record's chat and the ones it replaced, ``ee_design``). Factory Costs counts the
runs of those chats for that repository; the chat writes nothing for it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from . import ee_creds, identity

#: Forge kinds Factory Costs can read.
KINDS = ("gitlab", "github")


def _forge_of(roles: dict[str, Any], binding: dict[str, Any]) -> dict[str, Any]:
    forge = (roles.get("forges") or {}).get(binding.get("forge"))
    return forge if isinstance(forge, dict) else {}


def _kind(forge: dict[str, Any]) -> str:
    kind = str(forge.get("kind") or "").lower()
    if kind:
        return kind
    return "github" if str(forge.get("host") or "").lower() == "github.com" else "gitlab"


def design_sessions(binding: str) -> list[str]:
    """#547: the chat sessions of *binding*'s design chats, sorted: each design record's chat
    and the chats it replaced. A record this module cannot read adds nothing."""
    from . import ee_design

    root = ee_design.record_path(binding, 0).parent
    out: set[str] = set()
    try:
        files = sorted(root.glob("*.json"))
    except OSError:
        return []
    for f in files:
        if not f.stem.isdigit():
            continue
        rec = ee_design.read_record(binding, int(f.stem))
        if rec is None:
            continue
        for s in [rec.get("session"), *ee_design._replaced(rec)]:
            if isinstance(s, str) and ee_design.SESSION_RE.match(s):
                out.add(s)
    return sorted(out)


def _bots(roles: dict[str, Any], host: str, bid: str, binding: dict[str, Any]) -> list[str]:
    """#548: the logins of the binding's accounts that are not people (automation, triager,
    merger, every crew), as the binding's verify and the merger last read them
    (``own-logins.json``, ``refs``; case-folded), plus every login the merger has read for
    the host's non-person accounts before (``hosts``: a crew retired since, whose comments are
    still in the window). A role whose login was never read is left out. The operator is a
    person's own account and never one of them."""
    from . import ee_merger

    known = ee_merger._ref_logins(host)
    roles_of = (identity.AUTOMATION, identity.TRIAGER, identity.MERGER,
                *(identity.crew_role(c) for c in sorted(binding.get("crews") or {})))
    out: set[str] = set()
    for role in roles_of:
        try:
            ref = identity.resolve(roles, host, role, bid)
        except ee_creds.CredentialError:
            continue
        if ref and known.get(ref):
            out.add(known[ref].lstrip("@"))
    out |= {x.lstrip("@") for x in (ee_merger.past_logins() or {}).get(host, [])}
    return sorted(out)


def repositories(roles_file: Path | None = None) -> list[dict[str, Any]]:
    """One entry per binding: ``binding``, ``kind``, ``host``, ``base``, ``project``, ``via``,
    ``crews`` (the crew ids of the binding), ``sessions`` (its design chats, #547), ``bots`` (the
    logins of its machine accounts, #548), ``reason`` (empty when the radar can read it) and,
    for a repository without an app account here (#517), ``fix``: the address of its row.
    Sorted by binding id. A store that cannot be read gives ``[]``; :func:`problem` says why."""
    roles = ee_creds.load_roles(roles_file)
    out = []
    for bid in sorted((roles.get("bindings") or {})):
        b = roles["bindings"][bid]
        if not isinstance(b, dict):
            continue
        forge = _forge_of(roles, b)
        host = str(forge.get("host") or "").strip().lower()
        kind = _kind(forge)
        entry = {"binding": bid, "kind": kind, "host": host, "base": f"https://{host}" if host else "",
                 "project": str(b.get("project") or ""), "via": str(forge.get("via") or ""),
                 "crews": sorted(str(c) for c in (b.get("crews") or {})),
                 "sessions": design_sessions(bid),
                 "bots": _bots(roles, host, bid, b) if host else [], "reason": ""}
        if not host:
            entry["reason"] = f"the radar's binding {bid} names no code host"
        elif kind not in KINDS:
            entry["reason"] = f"Factory Costs cannot read a {kind} code host"
        else:
            try:
                ref = identity.resolve(roles, host, identity.AUTOMATION, bid)
            except ee_creds.CredentialError as exc:
                ref, entry["reason"] = None, f"the radar has no read account here: {exc.message}"
            if ref is None and not entry["reason"]:
                # #517: the sentence and the link of the repository's app-account row.
                from . import ee_role_rows

                entry["reason"] = ee_role_rows.app_account_missing(entry["project"] or bid, kind)
                entry["fix"] = ee_role_rows.app_account_link(roles, b)
        out.append(entry)
    return out


def problem(roles_file: Path | None = None) -> str:
    """Why the radar's store cannot be read, or ``""``."""
    roles = ee_creds.load_roles(roles_file)
    return str(roles.get("broken") or "")


def read_token(binding: str, roles_file: Path | None = None) -> str:
    """The read account's token for *binding*, held to its host. Raises
    :class:`ee_creds.CredentialError` with the radar's reason when there is none."""
    roles = ee_creds.load_roles(roles_file)
    b = (roles.get("bindings") or {}).get(binding)
    if not isinstance(b, dict):
        raise ee_creds.CredentialError("credential_not_found", f"the radar serves no repository {binding!r}")
    host = str(_forge_of(roles, b).get("host") or "").strip().lower()
    ref = identity.resolve(roles, host, identity.AUTOMATION, binding) if host else None
    if ref is None:
        raise ee_creds.CredentialError("credential_not_found",
                                       "the radar has no read account for this repository")
    return ee_creds.token(ref, roles_file=roles_file, for_host=host).value
