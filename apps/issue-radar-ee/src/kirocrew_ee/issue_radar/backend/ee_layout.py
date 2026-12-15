"""Which folder of a repository holds its installed factory (#72, step 7 of
``docs/designs/factory-lifecycle.md``): the legacy ``factory/`` or ``.kcfactory/``.

EE reads both layouts before any repository moves (operation 3, "Security"):

* ``.kcfactory/`` counts only where it is gated: the default branch's ``factory.yml``
  ``gate_paths`` holds the literal entry ``.kcfactory/**`` (or ``**``), read with a YAML
  parser and no factory code, so the candidate code never decides whether it is trusted.
* ``.kcfactory/`` is an installed factory only when it holds ``fcore.py``, as the CI probes
  ask (``templates/ci.gitlab.yml``): a ``.kcfactory/`` with only the onboarding journal in it
  is no factory, gated or not.
* One folder, never a mix, in this order: a gated ``.kcfactory/``, else ``factory/``,
  else none. A ``factory/`` next to a gated ``.kcfactory/`` is not read.
* A ``.kcfactory/`` that is not gated, with no ``factory/`` to fall back on, is
  ``factory_unreadable``: there, and not to be trusted.

The merger step may run either path while a repository moves (item 2 of "The move"
keeps ``factory/factory-merger.py``), so a step is the factory's merger when it runs
either file (:data:`MERGER_FILES`).

The factory's own repository (#576) runs the merger from its source, ``merger/factory-merger.py``
(:data:`SOURCE_MERGER_FILE`), and has no installed copy of it. That path counts as the factory's
merger only in a repository whose ``factory.yml`` has a ``T5`` tier with the literal entry
``merger/**`` among its ``paths`` (:func:`is_source`): there every change to that file is a gate
path a person approves. No other path is added.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

LEGACY_DIR = "factory"
KC_DIR = ".kcfactory"
#: ``ee-config gateway``'s ``layouts``: the layouts this build reads.
LAYOUTS = ("legacy", "kcfactory")
DIRS = {"legacy": LEGACY_DIR, "kcfactory": KC_DIR}
MERGER_NAME = "factory-merger.py"
TRIAGE_PROMPT_NAME = "triage-prompt.md"
DESIGN_PROMPT_NAME = "design-prompt.md"
#: Both paths of the factory's merger, legacy first.
MERGER_FILES = (f"{LEGACY_DIR}/{MERGER_NAME}", f"{KC_DIR}/{MERGER_NAME}")
#: The merger's source in the factory's own repository (#576), counted only where :func:`is_source`.
SOURCE_MERGER_FILE = f"merger/{MERGER_NAME}"
#: The ``paths`` entry of the ``T5`` tier that makes a repository the factory's own (#576).
_SOURCE_PATH = "merger/**"
#: The ``gate_paths`` entries that gate ``.kcfactory/``.
_GATING = (f"{KC_DIR}/**", "**")


def kc_gated(factory_yml: str | None) -> bool:
    """Whether ``factory.yml``'s text gates ``.kcfactory/``: a YAML mapping whose
    ``gate_paths`` list holds ``.kcfactory/**`` or ``**`` as a literal entry."""
    if not isinstance(factory_yml, str):
        return False
    try:
        import yaml

        doc = yaml.safe_load(factory_yml)
    except Exception:  # noqa: BLE001 - not YAML: nothing is gated
        return False
    paths = doc.get("gate_paths") if isinstance(doc, dict) else None
    return isinstance(paths, list) and any(p in _GATING for p in paths)


#: The file that makes a folder an installed copy; the CI probes ask for the same one.
ENTRY_NAME = "fcore.py"


def _plain_dir(root: Path, name: str) -> bool:
    p = root / name
    return p.is_dir() and not p.is_symlink()


def _kc_installed(root: Path) -> bool:
    """``.kcfactory/`` as an installed copy: a plain folder that holds ``fcore.py``. The
    journal of onboarding lives in ``.kcfactory/`` too and is not one."""
    entry = root / KC_DIR / ENTRY_NAME
    return _plain_dir(root, KC_DIR) and entry.is_file() and not entry.is_symlink()


def choose(worktree: Path, factory_yml: str | None) -> dict[str, Any]:
    """The layout of a checkout of the default branch: ``{layout, dir, why}``.
    ``layout`` is ``kcfactory``, ``legacy`` or ``None``; ``why`` is ``""``, or
    ``factory_unreadable`` for an ungated ``.kcfactory/`` with no ``factory/``."""
    root = Path(worktree)
    kc, legacy = _kc_installed(root), _plain_dir(root, LEGACY_DIR)
    if kc and kc_gated(factory_yml):
        return {"layout": "kcfactory", "dir": KC_DIR, "why": ""}
    if legacy:
        return {"layout": "legacy", "dir": LEGACY_DIR, "why": ""}
    if kc:
        return {"layout": None, "dir": None, "why": "factory_unreadable"}
    return {"layout": None, "dir": None, "why": ""}


def path(layout: str | None, name: str) -> str:
    """A file of the installed copy in *layout* (legacy when not known)."""
    return f"{DIRS.get(layout or 'legacy', LEGACY_DIR)}/{name}"


def is_source(factory_yml: str | None) -> bool:
    """Whether ``factory.yml``'s text is the factory's own repository's (#576): a YAML mapping
    whose ``tiers.T5.paths`` list holds ``merger/**`` as a literal entry."""
    if not isinstance(factory_yml, str):
        return False
    try:
        import yaml

        doc = yaml.safe_load(factory_yml)
    except Exception:  # noqa: BLE001 - not YAML: not the factory's own repository
        return False
    tiers = doc.get("tiers") if isinstance(doc, dict) else None
    t5 = tiers.get("T5") if isinstance(tiers, dict) else None
    paths = t5.get("paths") if isinstance(t5, dict) else None
    return isinstance(paths, list) and _SOURCE_PATH in paths


def merger_files(source: bool = False) -> tuple[str, ...]:
    """The paths a step may run the factory's merger from: :data:`MERGER_FILES`, and
    :data:`SOURCE_MERGER_FILE` too in the factory's own repository (*source*)."""
    return (*MERGER_FILES, SOURCE_MERGER_FILE) if source else MERGER_FILES


def is_merger_run(argv: Any, source: bool = False) -> bool:
    """Whether a step's command runs the factory's merger, at either path (or, with
    *source*, at the merger's source path of the factory's own repository)."""
    files = merger_files(source)
    return isinstance(argv, list) and any(str(a) in files for a in argv)


def merger_arg(argv: list[Any], source: bool = False) -> str | None:
    """The merger file *argv* runs, or ``None``."""
    files = merger_files(source)
    return next((str(a) for a in argv if str(a) in files), None)
