"""What the GitLab adapter remembers on disk between refreshes and restarts (#322).

One file per project in the app's data folder (``data/mr-store/<key>.json``, mode 0600):

    {"schema": 3, "base": ..., "project": ...,
     "mrs":   {iid: MR in REST names, as gitlab.merge_requests returns it (notes trimmed,
               each with ``_human``: whether its whole body was a person's step, #608)},
     "usage": {job id: kiro-usage records of a finished job, or null when its archive expired},
     "complete_from": the window start of the refresh that last read every MR of its window,
     "newest": the newest updatedAt of the MRs read then and since}

A refresh asks the code host only for what was updated since ``newest`` once a whole window
was read. Factory Costs reads every repository the radar serves (#319): one file each, kept side
by side; :func:`prune` removes the files of repositories the radar no longer serves.
Nothing here is a secret: the same text the page shows, read with a read-only token.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any

from .common import _CLOSES, human_step

DIR = Path(__file__).resolve().parent.parent / "data" / "mr-store"
# #607: 2 reads every page of an MR's notes and pipelines. #608: 3 counts a person's steps by the
# new rule (approvals and `/factory override` only) and keeps that answer per note, read from the
# whole body before it is cut; a store of 1 or 2 is read again, its usage records kept.
SCHEMA = 3
MAX_NOTE_BODY = 60       # the note's text kept; whether it is a person's step is kept apart (HUMAN)
HUMAN = "_human"         # #608: common.human_step of the whole note, set by trim
MAX_DESCRIPTION = 4000   # "Closes #N" is read from the description
_LOCK = threading.Lock()


def _key(base: str, project: str) -> str:
    return hashlib.sha256(f"{base}\n{project}".encode()).hexdigest()[:16]


def trim(mr: dict[str, Any]) -> dict[str, Any]:
    """An MR as it is kept: the note bodies and the description cut to what is read. The
    description's closing references ("Closes #N", common.mr_issues) are kept wherever they stood."""
    text = str(mr.get("description") or "")
    cut = text[:MAX_DESCRIPTION]
    # #607: every closing reference, not the first one only (common.mr_issues).
    refs = list(_CLOSES.finditer(text))
    limit = len(cut)
    if any(m.end() > limit for m in refs):
        # Every reference that does not end inside the kept head goes whole into the tail. The
        # tail shortens the head, so this is worked out until no reference is cut (review of !634).
        while True:
            late = [m for m in refs if m.end() > limit][:20]
            tail = "\n" + "\n".join(m.group(0) for m in late)
            new = max(0, min(MAX_DESCRIPTION - len(tail), late[0].start()))
            if new == limit:
                break
            limit = new
        cut = text[:limit] + tail
    return {**mr, "description": cut,
            "notes": [{**n, "body": str(n.get("body") or "")[:MAX_NOTE_BODY], HUMAN: is_human(n)}
                      for n in mr.get("notes") or []]}


def is_human(note: dict[str, Any]) -> bool:
    """#608: whether a note is a person's step (common.human_step). A kept note carries the answer
    read from its whole body (an override after a long preamble is past MAX_NOTE_BODY); a note
    read now is judged by its body."""
    if HUMAN in note:
        return note[HUMAN] is True
    return human_step(str(note.get("body") or ""), bool(note.get("system")))


def prune(keep: list[tuple[str, str]]) -> None:
    """Remove the files of every project not in *keep* ((base, project) pairs): a repository's
    records go when the radar no longer serves it (#319)."""
    names = {f"{_key(b, p)}.json" for b, p in keep}
    with _LOCK:
        try:
            for f in DIR.glob("*.json"):
                if f.name not in names:
                    f.unlink(missing_ok=True)
        except OSError:
            pass


class Store:
    def __init__(self, base: str, project: str) -> None:
        self.base, self.project = base, project
        self.path = DIR / f"{_key(base, project)}.json"
        self.mrs: dict[str, dict[str, Any]] = {}
        self.usage: dict[str, list[dict[str, Any]] | None] = {}
        self.complete_from: str | None = None
        self.newest: str | None = None

    @classmethod
    def load(cls, base: str, project: str) -> "Store":
        st = cls(base, project)
        with _LOCK:
            try:
                doc = json.loads(st.path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return st
        if not isinstance(doc, dict) or doc.get("base") != base or doc.get("project") != project:
            return st
        if doc.get("schema") in (1, 2):
            # #607: a store of 1 read at most 20 pipelines and 100 notes of an MR; #608: a store of
            # 2 kept notes cut before a person's step was judged, and GitHub's human times by the
            # old rule. Its MRs are read again; its usage records are kept, since an expired
            # archive cannot give them again (review of !634, round 4). The next save writes 3.
            st.usage = {str(k): v for k, v in (doc.get("usage") or {}).items() if v is None or isinstance(v, list)}
            return st
        if doc.get("schema") != SCHEMA:
            return st
        st.mrs = {str(k): v for k, v in (doc.get("mrs") or {}).items() if isinstance(v, dict)}
        st.usage = {str(k): v for k, v in (doc.get("usage") or {}).items() if v is None or isinstance(v, list)}
        st.complete_from = doc.get("complete_from") if isinstance(doc.get("complete_from"), str) else None
        st.newest = doc.get("newest") if isinstance(doc.get("newest"), str) else None
        return st

    def save(self) -> None:
        doc = {"schema": SCHEMA, "base": self.base, "project": self.project, "mrs": self.mrs,
               "usage": self.usage, "complete_from": self.complete_from, "newest": self.newest}
        with _LOCK:
            try:
                DIR.mkdir(parents=True, exist_ok=True)
                fd, tmp = tempfile.mkstemp(dir=DIR, prefix=".mr-store-", suffix=".tmp")
                try:
                    with os.fdopen(fd, "w", encoding="utf-8") as fh:
                        json.dump(doc, fh, separators=(",", ":"))
                    os.chmod(tmp, 0o600)
                    os.replace(tmp, self.path)
                except BaseException:
                    Path(tmp).unlink(missing_ok=True)
                    raise
            except OSError:
                pass  # a store that cannot be written costs time at the next start, never data
