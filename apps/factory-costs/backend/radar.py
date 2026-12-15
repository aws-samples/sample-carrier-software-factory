"""The repositories Factory Costs reads: those the radar serves on this gateway (#319).

Factory Costs has no connection of its own (no address, project or token in its settings).
Issue Radar EE runs in the same gateway process and puts its ``kirocrew_ee`` package on the
import path; its ``ee_costs_read`` lists the repositories it serves, each with its code host,
project, sign-in proxy and crews, and gives the token of its read account through its own
credential broker. A token lives only in memory, for one collection. So whatever the radar
can read, Factory Costs can read; a repository the radar cannot read carries the radar's
reason.

No radar on this gateway (or one too old for this module): no repository, and the reason
says so.
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass, field
from typing import Any, Callable

MODULE = "kirocrew_ee.issue_radar.backend.ee_costs_read"
NO_RADAR = "Issue Radar EE does not run on this gateway, so there is no repository to read"
OLD_RADAR = "this gateway's Issue Radar EE is too old to share its repositories (upgrade it)"


@dataclass(frozen=True)
class Repo:
    binding: str
    kind: str
    base: str
    project: str
    crews: tuple[str, ...] = ()
    #: #547: the chat sessions of the repository's design chats (the radar's design records).
    sessions: tuple[str, ...] = ()
    #: #548: the logins of the repository's accounts that are not people, as the radar's verify read them.
    bots: tuple[str, ...] = ()
    reason: str = ""
    #: #517: where the reason is put right (the radar's row for the repository's app account), or "".
    fix: str = ""
    token: Callable[[], str] = field(default=lambda: "", repr=False, compare=False)


def _module() -> Any:
    """The radar's module, or ``None`` with no radar. A seam for tests."""
    try:
        importlib.import_module("kirocrew_ee.issue_radar.backend")
    except ImportError:
        return None
    try:
        return importlib.import_module(MODULE)
    except ImportError:
        # The radar runs but has no such module: an older release.
        raise LookupError(OLD_RADAR) from None


def _fix(value: object) -> str:
    """The radar's address for putting a reason right, kept only as a path of the radar's
    own page (the page makes it a link: never another site)."""
    text = str(value or "")
    return text if text.startswith("/apps/issue-radar-ee?") and text.isprintable() and len(text) <= 300 else ""


def repositories() -> tuple[list[Repo], str]:
    """(the repositories, a reason when there are none to read)."""
    try:
        mod = _module()
    except LookupError as exc:
        return [], str(exc)
    if mod is None:
        return [], NO_RADAR
    broken = mod.problem()
    if broken:
        return [], f"the radar cannot read its own setup: {broken}"
    out = []
    for e in mod.repositories():
        binding = str(e.get("binding") or "")

        def token(binding: str = binding) -> str:
            return mod.read_token(binding)

        out.append(Repo(binding=binding, kind=str(e.get("kind") or ""), base=str(e.get("base") or ""),
                        project=str(e.get("project") or ""), crews=tuple(e.get("crews") or ()),
                        sessions=tuple(str(s) for s in e.get("sessions") or () if isinstance(s, str)),
                        bots=tuple(str(b).casefold() for b in (e.get("bots") or ()) if isinstance(b, str) and b),
                        reason=str(e.get("reason") or ""), fix=_fix(e.get("fix")), token=token))
    if not out:
        return [], "the radar serves no repository on this gateway yet"
    return out, ""
