"""Crew names, read from Issue Radar EE's crew records on this gateway (#308).

A crew's turns carry its id in the slot (``crew-c_62822c5e``); a person knows the crew by
the name it was given (``Alpha``). Issue Radar EE keeps one record per crew,
``<app data>/[<provider>/<host>/]repos/<owner>/<repo>/crews/<crew id>.json``, with its
``name``. This module only reads them, at each refresh; outside a gateway, or when the
radar has no crews, it returns nothing and the page shows the id as before.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

RADAR_APP = "issue-radar-ee"
_CREW_FILE = re.compile(r"^(c_[0-9a-f]{8})\.json$")
_MAX_BYTES = 256 * 1024
_MAX_NAME = 80
#: The two layouts: GitHub's (data/repos/...) and a provider's subtree (data/<p>/<provider>/<host>/repos/...).
_PATTERNS = ("repos/*/*/crews/c_*.json", "repos/*/*/*/crews/c_*.json",
             "*/*/*/repos/*/*/crews/c_*.json", "*/*/*/repos/*/*/*/crews/c_*.json")


def radar_data() -> Path | None:
    """Issue Radar EE's data folder on this gateway, or ``None`` outside a gateway."""
    try:
        from kiro_crew.apps.manager_records import app_dir
    except ImportError:
        return None
    return app_dir(RADAR_APP) / "data"


def crew_names() -> dict[str, str]:
    """``{crew id: name}`` of every crew record the radar keeps; unreadable records are skipped."""
    root = radar_data()
    if root is None or not root.is_dir():
        return {}
    out: dict[str, str] = {}
    for pattern in _PATTERNS:
        for path in sorted(root.glob(pattern)):
            m = _CREW_FILE.match(path.name)
            if not m or m.group(1) in out:
                continue
            try:
                with path.open("rb") as fh:
                    raw = fh.read(_MAX_BYTES + 1)
                doc = json.loads(raw) if len(raw) <= _MAX_BYTES else None
            except (OSError, ValueError, RecursionError):
                continue
            name = doc.get("name") if isinstance(doc, dict) else None
            if isinstance(name, str) and name.strip() and name.isprintable():
                out[m.group(1)] = name.strip()[:_MAX_NAME]
    return out
