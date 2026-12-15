"""The release of a repository's copy of the factory, next to the gateway's (#579).

A repository keeps the factory's files as a copy: ``.kcfactory/`` (``factory/`` in the legacy
layout, :mod:`ee_layout`). Its ``PACKAGE`` names the release the copy came from on its ``tag``
line (``tools/upgrade.py``, ``parse_record``). The gateway runs its own release, the ``TAG`` of
its package folder (:func:`ee_release.installed_version`). After a gateway upgrade the copy stays
where it was until a person says "finish the upgrade on <repository>" (``upgrade.md``), and what
the new release needs of the copy (the order of a design's steps, a route's lock and labels)
fails there without saying why. This module says it: :func:`behind`.

Where the copy's tag comes from, in this order:

1. the step runner's verified checkout of the default branch: every step run keeps the record's
   tag (:func:`record_of_checkout`, called by ``ee_needs_you.remember_repo_facts``), so a sweep
   reads no forge. It counts only while a step of the repository runs on this gateway
   (``read_here``): otherwise it may be from long ago, and the read below answers instead;
2. until a step run of this release has kept it (right after an upgrade, when the facts were
   written by the release before), one read of that file at the head of the default branch
   (``ee_steps.read_default_branch_file``, the read the design prompt uses, with no wait while a
   step runs), kept for :data:`CACHE_SECS`. A read that did not answer is kept for
   :data:`RETRY_SECS`, so a refusing forge is not asked on every poll. The setup check and a
   design start read; ``GET /repos/state``, which reads local files only, takes the kept answer.

A copy is behind when its tag and the gateway's differ and the copy's is not a newer release
(two ``vX.Y.Z`` tags are compared; any other pair that differs counts as behind). A copy with no
``tag`` line (a stand build's, or one from before tags were written) is behind too. A repository
with no copy of the factory, or one whose copy cannot be read, is never said to be behind: its
setup block says so already (``ee_repo_state``).

The phrase of the repository part is the one of ``upgrade.md``; after #568 every gateway that
serves the repository names it (the owner's decision on #568 and on #579).
"""

from __future__ import annotations

import concurrent.futures
import logging
import re
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

#: The copy's record (``tools/upgrade.py`` ``RECORD``), in the copy's folder.
RECORD_NAME = "PACKAGE"
#: A record larger than this is not read (``tools/upgrade.py`` ``MAX_RECORD``).
MAX_RECORD_BYTES = 1 << 20
#: How long a read of the record at the head of the default branch is kept.
CACHE_SECS = 600
#: How long a read that did not answer (a step ran, a refused fetch) is kept before the next try.
RETRY_SECS = 60
#: The phrase of the repository part (``upgrade.md``, the second phrase).
PHRASE = "finish the upgrade on {repository}"

_TAG_LINE = re.compile(r"^tag ([A-Za-z0-9][A-Za-z0-9._/+-]{0,99})\r?$", re.MULTILINE)
_VERSION = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")

_lock = threading.RLock()  # a read that ended at once keeps its answer under it
#: ``{binding: (monotonic time, tag or None, read)}``: *read* is False when the read failed.
_cache: dict[str, tuple[float, str | None, bool]] = {}
#: The read of each repository that runs now, and the two threads they run on.
_pending: dict[str, concurrent.futures.Future] = {}
_pool = concurrent.futures.ThreadPoolExecutor(max_workers=2, thread_name_prefix="ee-copy-release")


def tag_in(text: str) -> str | None:
    """The first ``tag`` line's value of a record's text, or ``None`` when it has none."""
    m = _TAG_LINE.search(text)
    return m.group(1) if m else None


def record_of_checkout(worktree: Path, folder: str) -> dict[str, Any]:
    """``{record, tag}`` of the copy in a verified checkout, for the repository's facts:
    *record* ``ok`` when ``<folder>/PACKAGE`` is a regular file of at most
    :data:`MAX_RECORD_BYTES` (then *tag* is its ``tag`` line's value, or ``None``), else
    ``absent`` (no record, or not one to read) and *tag* ``None``."""
    path = Path(worktree) / folder / RECORD_NAME
    try:
        if path.is_symlink() or path.parent.is_symlink() or not path.is_file() \
                or path.stat().st_size > MAX_RECORD_BYTES:
            return {"record": "absent", "tag": None}
        return {"record": "ok", "tag": tag_in(path.read_text(encoding="utf-8"))}
    except (OSError, UnicodeDecodeError):
        return {"record": "absent", "tag": None}


def gateway_release() -> str | None:
    """The release this gateway runs: its package's ``TAG``, or ``None``."""
    from . import ee_release

    return ee_release.installed_version()


def is_behind(copy: str | None, gateway: str | None) -> bool:
    """Whether a copy at *copy* (``None``: no tag line) is behind a gateway at *gateway*."""
    if not gateway or copy == gateway:
        return False
    a, b = _VERSION.match(copy or ""), _VERSION.match(gateway)
    if a and b:
        return tuple(map(int, a.groups())) < tuple(map(int, b.groups()))
    return True


def _read_live(binding: str) -> tuple[str | None, bool]:
    """``(tag, read)`` of the record at the head of the default branch; *read* is False when it
    could not be read (then nothing is said about the copy). Where no step run here has told the
    copy's layout, ``.kcfactory/PACKAGE`` is read first and ``factory/PACKAGE`` when it is absent."""
    from . import ee_creds, ee_layout, ee_needs_you, ee_steps, identity

    known = ee_needs_you.layout(binding)
    paths = [ee_layout.path(known, RECORD_NAME)] if known else \
        [ee_layout.path("kcfactory", RECORD_NAME), ee_layout.path("legacy", RECORD_NAME)]
    try:
        for i, path in enumerate(paths):
            try:
                text, _sha = ee_steps.read_default_branch_file(binding, identity.TRIAGER, path,
                                                                max_bytes=MAX_RECORD_BYTES, busy_wait=0)
                break
            except ee_steps.StepError as exc:
                if exc.code != "file_missing" or i == len(paths) - 1:
                    raise
    except ee_steps.StepError:
        # Not read (busy, a checkout that failed), or no record on the default branch: a copy
        # from before the tool wrote one. Nothing is said about either.
        return None, False
    except (ee_creds.CredentialError, subprocess.TimeoutExpired, OSError):
        return None, False
    except Exception:  # noqa: BLE001 - a read for a sentence never fails its caller
        logger.warning("issue-radar-ee: could not read the factory's copy record of %s", binding, exc_info=True)
        return None, False
    return tag_in(text), True


def read_here(binding: str) -> bool:
    """Whether a step of *binding* runs on this gateway now (``ee_repo_state.factory_state``'s
    ``read_here``), so the fact its runs keep is current."""
    from . import ee_repo_state

    try:
        return bool(ee_repo_state.factory_state(ee_repo_state._steps(), binding).get("read_here"))
    except Exception:  # noqa: BLE001 - not known: the kept fact is not trusted
        return False


def copy_tag(binding: str, *, live: bool = True, kept: bool | None = None,
             wait: float | None = None) -> tuple[str | None, bool]:
    """``(tag, known)`` of *binding*'s copy. *known* is False when neither a step run of this
    release kept it nor a read at the head of the default branch answered. Without *live* no read
    is started: a poll that reads local state only takes the last read's answer. Without *kept*
    (no step of the repository runs on this gateway, so a kept fact may be from long ago) a kept
    fact is not used: only a read at the head of the default branch answers. *kept* ``None``
    asks :func:`read_here`. *wait*: the most seconds to wait for a read; one that takes longer goes
    on alone and keeps its answer for the next caller, and this one is told it is not known."""
    from . import ee_needs_you

    fact = ee_needs_you.copy_facts(binding)
    if kept is None:
        kept = fact is not None and read_here(binding)
    if fact is not None and kept:  # a step run of this release looked and keeps looking
        return fact["tag"], fact["record"] == "ok"
    return _read_or_kept_read(binding, live, wait)


def _keep(binding: str, future: concurrent.futures.Future) -> None:
    """Keep a read's answer, stamped when it ended (a read that took long is not old at once)."""
    try:
        tag, read = future.result()
    except Exception:  # noqa: BLE001 - _read_live raises nothing; a crash is a read that did not answer
        tag, read = None, False
    with _lock:
        _cache[binding] = (time.monotonic(), tag, read)
        _pending.pop(binding, None)


def _read_or_kept_read(binding: str, live: bool, wait: float | None) -> tuple[str | None, bool]:
    now = time.monotonic()
    with _lock:
        hit = _cache.get(binding)
    if hit and now - hit[0] < (CACHE_SECS if hit[2] else RETRY_SECS):
        return hit[1], hit[2]
    if not live:  # a read of local state only: what the last read found, else not known
        return (hit[1], hit[2]) if hit and now - hit[0] < CACHE_SECS else (None, False)
    with _lock:  # one read per repository at a time; a second caller waits for the same one
        future = _pending.get(binding)
        if future is None:
            future = _pending[binding] = _pool.submit(_read_live, binding)
            future.add_done_callback(lambda f: _keep(binding, f))
    try:
        return future.result(timeout=wait)
    except concurrent.futures.TimeoutError:
        return None, False


def behind(binding: str, project: str, *, live: bool = True, kept: bool | None = None,
           wait: float | None = None) -> dict[str, Any] | None:
    """``{copy, gateway, phrase, sentence}`` when *binding*'s copy is behind this gateway's
    release, else ``None`` (at the release, newer, not known, or no copy of the factory).
    *copy* is ``None`` for a record with no ``tag`` line."""
    from . import ee_needs_you

    files = ee_needs_you.factory_files(binding)
    if files is not None and files.get("merger") != "ok":
        return None  # no copy of the factory there, or not one to trust: its setup block says so
    gateway = gateway_release()
    if not gateway:  # a gateway that does not know its own release says nothing about a copy's
        return None
    tag, known = copy_tag(binding, live=live, kept=kept, wait=wait)
    if not known or not is_behind(tag, gateway):
        return None
    shown = tag or "a release before tags were written"
    phrase = PHRASE.format(repository=project)
    return {"copy": tag, "gateway": gateway, "phrase": phrase,
            "sentence": (f"The factory's copy in {project} is {shown}; this gateway runs {gateway}. "
                         f"Say \"{phrase}\" in this gateway's chat."),
            "first": (f"This repository's copy of the factory is {shown}; this gateway runs {gateway}, "
                      f"and the order of a design's steps and routes need the copy at {gateway}: "
                      f"finish the upgrade first (\"{phrase}\").")}


def _reset() -> None:
    with _lock:
        _cache.clear()
        _pending.clear()
