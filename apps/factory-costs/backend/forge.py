"""Pick the forge adapter named in settings. Both return the shape described in common.py."""

from __future__ import annotations

from typing import Any

from . import github, gitlab
from .common import DEADLINE_S, unread, window  # noqa: F401 - routes use forge.window

KINDS = ("gitlab", "github")
LABELS = {"gitlab": "GitLab", "github": "GitHub"}


def collect(kind: str, base: str, token: str, project: str, days: int = 30,
            deadline_s: float = DEADLINE_S, bots: frozenset[str] = frozenset(),
            progress: Any = None, cancel: Any = None) -> dict[str, Any]:
    """*progress* is called with the counts of what was read as it goes; *cancel* (an event)
    ends the read at its next request (reader.py, #569)."""
    if kind == "github":
        return github.collect_github(base, token, project, days=days, deadline_s=deadline_s, bots=bots,
                                     progress=progress, cancel=cancel)
    if kind == "gitlab":
        return gitlab.collect_gitlab(base, token, project, days=days, deadline_s=deadline_s, bots=bots,
                                     progress=progress, cancel=cancel)
    return unread(f"unknown forge {kind[:20]!r}", "other")
