"""What needs the person on one repository: the list on the Overview.

``GET /needs-you?owner&repo[&provider&host]`` (owner only, not for agent or crew
sessions) answers the rows grouped Stopped, Approve, Fix, Route, Answer and Design, each
with one action, and the counts of the rail.

Since #347 a ``route`` group stands after Fix and before Answer: the person's steps that are free, the
questions on steps, dropped steps, held merge requests and the stuck routes (``route_view.rows``; the
steps of a route in force are left out of Answer).

It is polled, so it reads local files and generates no AI text. There is one
kind of forge read, and a poll does not repeat it: what an Approve row shows
beside its title. The diff counts on GitLab, whose list of merge requests has
none, and on both forges the review checks of the head commit and the
screenshots. They are read once per merge request and head commit, by the
app's read account, and kept (``_Counts``).
Everything else, all of it local files:

* the open issues and open merge requests the dashboard already cached (the
  list caches, and a merge request's or an issue's detail cache where the page
  was opened once);
* the crew store: the crews, their work items and the passes they recorded;
* the merger's run log (the last run and what it said about each merge request);
* ``ee_repo_state.repos_state()`` (the account lines; it reads ``roles.json``,
  ``steps.json``, the stored access check and the expiry cache);
* three small files this module keeps (below).

``GET /needs-you/numbers`` (:func:`numbers`) answers "On its own today" and the
"In progress" tile from the crews' ledgers and the merger's run log, under the
same gate and with the same rule: local files only.

The cost of ``GET /needs-you`` is one read of each of those per call: two list
caches, one crew log fold per crew, and one small file per row for the summary,
the diff counts and the question. :func:`numbers` says what it costs itself.

The three files it keeps, so that a poll needs no forge:

* ``<app data>/repo-facts/<binding>.json``: the default branch's name and the
  tiers of ``factory.yml``, written by every step run from the checkout the
  runner already verified (:func:`remember_repo_facts`).
* ``<repository data>/ee-approved.json``: the merge requests the person
  approved through this dashboard, with the head commit (:func:`noting_approval`).
  It is for display only. The merger never reads it: it asks the forge who
  approved, every time.
* ``<repository data>/ee-diff-counts.json``: what is kept about the merge
  requests that are Approve rows now, per head commit: files, additions and
  deletions, and their review checks (name, result, address) and the addresses
  of their screenshots. No token, and no text of a comment.

Nothing else is written; a read never creates a crew directory.

``reason`` and every other text that comes from a forge is returned as plain
text, at most 160 characters. A client must show it as text, never as markup.
"""

from __future__ import annotations

import asyncio
import contextvars
import json
import logging
import os
import re
import threading
import time
from datetime import date, datetime, timezone
from functools import wraps
from pathlib import Path
from typing import Any

from aiohttp import web

from . import crew_store, ee_creds, ee_layout, ee_merger, ee_merger_report, ee_numbers_week, ee_repo_state, ee_steps, identity, provider, route_view, store
from . import ee_setup_routes as setup
from .ee_setup_routes import SetupError

logger = logging.getLogger(__name__)

#: The list is "as of" a time, with a refresh, once the issue cache is older.
STALE_SECS = 600
REASON_MAX = 160
SUMMARY_MAX = 400
FACTORY_FILE = "factory.yml"
#: The factory's merger, as the factory installer commits it to the repository.
FACTORY_MERGER_FILE = "factory/factory-merger.py"
#: The triage crew's prompt, as the factory installer commits it to the repository.
TRIAGE_PROMPT_FILE = "factory/triage-prompt.md"
FACTORY_MAX_BYTES = 256 * 1024
APPROVED_KEPT = 200

#: The tier labels of the test stand (``tier::1``) and of the factory (``tier:T1``).
DEFAULT_TIERS = {"auto": ["tier::1", "tier::2", "tier:T1", "tier:T2"],
                 "design": ["tier::3", "tier::4", "tier:T3", "tier:T4"]}

#: Codes of ``repos_state()`` lines that mean an account or its token does not work.
TOKEN_CODES = ("token_expired", "credential_rejected", "credential_not_carried")
ACCOUNT_CODES = (*TOKEN_CODES, "merger_no_credential", "merger_is_automation", "merger_is_owner")
#: Why the merger's last run merged nothing, when only the person can change it.
MERGER_STOPPED = ("rules_missing", "no_approvers", "own_logins_unreadable")

CONSEQUENCE = {
    "merger": "Approved merge requests are not merged until it is repaired",
    "triager": "New issues get no tier until it is repaired",
    "automation": "The crews cannot read or write the repository until it is repaired",
    "you": "Your approvals and answers are not sent until it is repaired",
}
WHO_TITLE = {"merger": "Merger", "triager": "Triager", "automation": "Automation", "you": "Your account"}

#: The phases of a work item a crew is working on now. Both ``with_crews`` of
#: ``GET /needs-you`` and the "In progress" tile of ``GET /needs-you/numbers``
#: count exactly these; an item that waits for the person (``awaiting-reply``) or
#: was only picked (``selected``) is in neither.
CODING = ("claimed", "investigating", "implementing")
IN_REVIEW = ("awaiting-ci", "addressing-review")
IN_PROGRESS = (*CODING, *IN_REVIEW, "awaiting-merge")

_TIER_NAME = re.compile(r"^tier:+\s*t?(\d+)$", re.IGNORECASE)
_NOTE = re.compile(r"^[!#](\d+): (.+)$")
_WAITS_APPROVAL = re.compile(r"^(?:no human approval|\d+ of \d+ human approvals) on the head commit$")
_ROLE_LINE = re.compile(r"^The (automation|triager|merger)'s ")
_CREW_LINE = re.compile(r"^Crew (.+?)'s access token ")
_ISO_DAY = re.compile(r"\b(\d{4})-(\d\d)-(\d\d)\b")
_CLOSES = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+#(\d+)\b", re.IGNORECASE)
_CONTROL = re.compile(r"[\x00-\x1f\x7f  ]+")
#: A crew's report that only a person can move the issue on (#48 item 3): a Fix row, not a question.
_DECISION = re.compile(r"(?i)\bdecision for a person:\s*(.+)")


#: Lines of a crew's comment that frame it rather than say anything (#128): the header
#: ("👻 **Andromeda** · Kiro Crew Issue Radar", also "… is on this · …" and "Claim taken
#: over by …"), the status line ("<phase> · <link> · updated 18:02 UTC"). The folded
#: progress list (``<details>…</details>``) and the machine marker (``<!-- … -->``) are
#: taken out before the lines are read.
_FRAME_LINE = re.compile(r"(?i)(·\s*Kiro Crew Issue Radar\s*$|·\s*updated\s+\d{1,2}:\d{2}\s*UTC\s*$)")
_FOLDED = re.compile(r"(?is)<details\b.*?</details>")
_MARKER = re.compile(r"(?s)<!--.*?-->")
_BULLET = re.compile(r"^[-*]\s+(?:`\d{1,2}:\d{2}`\s*)?")


def _first_said(value: Any) -> str:
    """What a comment says first, past its frame (:data:`_FRAME_LINE`, the folded list,
    the marker): every crew comment opens with the same header, which says nothing. A
    claim comment that is only its frame gives its newest progress line; a comment with
    nothing else keeps its first line."""
    text = _MARKER.sub("", str(value or ""))
    folded = _FOLDED.findall(text)
    lines = [x.strip() for x in _FOLDED.sub("", text).splitlines() if x.strip()]
    said = next((x for x in lines if not _FRAME_LINE.search(x)), None)
    if said is not None:
        return said
    bullets = [_BULLET.sub("", x.strip()) for f in folded for x in f.splitlines() if _BULLET.match(x.strip())]
    if bullets:
        return bullets[-1]
    return lines[0] if lines else ""


def _text(value: Any) -> str:
    """The first line of *value* as plain text, at most :data:`REASON_MAX` characters. A
    longer line ends with "…", cut at a space where there is one in its second half."""
    line = _CONTROL.sub(" ", next((x.strip() for x in str(value or "").splitlines() if x.strip()), "")).strip()
    if len(line) <= REASON_MAX:
        return line
    cut = line[:REASON_MAX - 1]
    space = cut.rfind(" ")
    if space >= REASON_MAX // 2:
        cut = cut[:space]
    return cut.rstrip(" ,;:.-(") + "…"


def _summary(value: Any) -> str:
    """The cached AI summary as plain text: model text built from what a merge
    request says, so it gets the same treatment, with room for its two lines."""
    return " ".join(_CONTROL.sub(" ", str(value or "")).split())[:SUMMARY_MAX].strip()


def _own_url(key: provider.RepoKey, url: Any) -> str:
    """*url* when it is an https address on the repository's own host, else ``""``:
    the page makes a link of it."""
    return url if isinstance(url, str) and url.startswith(f"https://{key.host}/") else ""


def _day(match: re.Match) -> str:
    try:
        d = date(int(match[1]), int(match[2]), int(match[3]))
    except ValueError:
        return match[0]
    return f"{d:%b} {d.day}"


def _iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


# ------------------------------------------------- what a step run leaves here


def _facts_path(binding: str) -> Path:
    return ee_steps._data_dir() / "repo-facts" / f"{binding}.json"


def factory_tiers(text: str) -> dict[str, Any] | None:
    """``{auto, design, part}`` from the text of ``factory.yml``, or ``None`` when
    it names no tier. Read as the factory reads it (its ``fcore.Config``):

    * a tier's label is its ``label``, and its key where it has none (the file
      the factory installer writes names no label: tiers ``T1``..``T4``, labels
      ``T1``..``T4``);
    * every tier from the first one with ``needs_start`` up starts from a
      design, whether it carries ``needs_start`` itself or not;
    * ``part`` is the highest tier below those (#165): a design's step merges into the
      design's feature branch, and the feature's last merge request into the default
      branch is never merged without a person (``fcore``, "only a person ships a whole
      feature"), so a tier that merges alone (``automerge``) may build a step.

    Seen live on GitHub: only tiers with a ``label`` were read, the installer's
    file gave none, the defaults (``tier::3``, ``tier:T3``) stood in, and an
    issue labelled ``T3`` had no "Design in chat"."""
    try:
        import yaml

        doc = yaml.safe_load(text)
    except Exception:  # noqa: BLE001 - an unreadable file names no tiers
        return None
    tiers = doc.get("tiers") if isinstance(doc, dict) else None
    if not isinstance(tiers, dict):
        return None
    # ``t = t or {}`` in the factory. A file it refuses names no tiers here either: a tier that is
    # not a mapping, a label that is not one plain value, two tiers with one label.
    specs = [(str(key), spec or {}) for key, spec in tiers.items()]
    if not all(isinstance(spec, dict) and not isinstance(spec.get("label"), (list, dict)) for _key, spec in specs):
        return None
    if len({str(spec.get("label") or key) for key, spec in specs}) != len(specs):
        return None
    first = next((i for i, (_key, spec) in enumerate(specs) if spec.get("needs_start")), len(specs))
    auto: list[str] = []
    design: list[str] = []
    part = None
    for i, (key, spec) in enumerate(specs):
        label = str(spec.get("label") or key).strip()
        if not label or len(label) > crew_store.MAX_SETTING_TEXT:
            continue
        if i >= first:
            design.append(label)
        else:
            auto.append(label)
            part = label
    return {"auto": auto[:50], "design": design[:50], "part": part} if auto or design else None


def factory_scope(text: str) -> str | None:
    """The label the factory works by, from the text of ``factory.yml``: its
    ``scope.label`` (``factory`` where it names none) when ``scope.mode`` is
    ``own``; ``None`` with ``mode: full``, no ``scope``, or a file the factory
    refuses there (its ``fcore.Config``: a ``scope`` that is not a mapping, a mode
    other than ``own`` or ``full``). #167: a design's steps get this label too, or
    no crew and no triager looks at them."""
    try:
        import yaml

        doc = yaml.safe_load(text)
    except Exception:  # noqa: BLE001 - an unreadable file names no scope
        return None
    scope = (doc.get("scope") or {}) if isinstance(doc, dict) else None
    if not isinstance(scope, dict) or (scope.get("mode") or "full") != "own" or isinstance(scope.get("label"), (list, dict)):
        return None
    label = str(scope.get("label") or "factory").strip()
    return label if label and len(label) <= crew_store.MAX_SETTING_TEXT else None


def factory_gates(text: str) -> bool:
    """Whether the text of ``factory.yml`` names ``gate_paths``: a list with at least
    one path (one plain path counts too, as the factory's ``_list`` reads it). #572:
    then the merger leaves a merge request that touches one for a person's approval,
    on every tier, so a crew may change a gate file the issue it works on asks for.
    ``False`` for an unreadable file, no ``gate_paths`` or an empty one."""
    try:
        import yaml

        doc = yaml.safe_load(text)
    except Exception:  # noqa: BLE001 - an unreadable file gates nothing here
        return False
    paths = doc.get("gate_paths") if isinstance(doc, dict) else None
    if isinstance(paths, str):
        paths = [paths]
    return isinstance(paths, list) and any(isinstance(p, str) and p.strip() for p in paths)


def gates(binding: str | None) -> bool:
    """:func:`factory_gates` of the last step run's verified checkout of the default
    branch; ``False`` when no run has kept it (not a factory repository, or not read
    yet): a crew is then told today's rule, no CI file at all."""
    return (_facts(binding) or {}).get("gates") is True


def factory_decides(text: str) -> dict[str, Any] | None:
    """``{humans, automerge, triager, feature_branches}`` from the text of
    ``factory.yml``, read as the factory's merger reads it (its ``Config``): the
    accounts whose approval it counts; the labels of the tiers it merges with no
    approval; the accounts that, besides ``humans``, may set an issue's first
    tier; and the pattern of the feature branches, into which it merges with no
    approval at any tier. Read as widely as the merger does: a single name for a
    list, any truthy ``automerge``, a tier's key where it has no label. ``None``
    for a shape the merger refuses, and for a file with more names or tiers than
    are shown (never a shortened list: the merger would count the rest too).
    What the file decides once its merger is the repository's merger step
    (``ee_use_factory``): shown to the person before, and on the set-up block after."""
    try:
        import yaml

        doc = yaml.safe_load(text)
    except Exception:  # noqa: BLE001 - an unreadable file
        return None
    if not isinstance(doc, dict):
        return None
    cap = crew_store.MAX_SETTING_TEXT

    def names(value: Any, most: int) -> list[str] | None:
        items = [] if value is None else [value] if isinstance(value, str) else value
        if not isinstance(items, list) or len(items) > most:
            return None
        out = [str(x).strip() for x in items]
        return out if all(x and len(x) <= cap for x in out) else None

    tiers = doc.get("tiers") or {}
    designs = doc.get("designs") or {}
    if not isinstance(tiers, dict) or len(tiers) > 50 or not isinstance(designs, dict) \
            or not all(t is None or isinstance(t, dict) for t in tiers.values()):
        return None
    humans, triager = names(doc.get("humans"), 100), names(doc.get("triager"), 100)
    automerge = names([str((t or {}).get("label") or key) for key, t in tiers.items()
                       if (t or {}).get("automerge", False)], 50)
    branches = str(designs.get("branches") or "feature/*")
    if humans is None or triager is None or automerge is None or len(branches) > cap:
        return None
    return {"humans": humans, "automerge": automerge, "triager": triager, "feature_branches": branches}


def decides(binding: str | None) -> dict[str, Any] | None:
    """:func:`factory_decides` of the last step run's verified checkout of the
    default branch; ``None`` when no run has kept it (none yet, a run from before
    this was kept, or a ``factory.yml`` that could not be read that way)."""
    found = (_facts(binding) or {}).get("decides")
    ok = isinstance(found, dict) and isinstance(found.get("feature_branches"), str) and all(
        isinstance(found.get(k), list) and all(isinstance(x, str) for x in found[k])
        for k in ("humans", "automerge", "triager"))
    return {k: found[k] for k in ("humans", "automerge", "triager", "feature_branches")} if ok else None


def remember_repo_facts(binding: str, default_branch: str, worktree: Path) -> bool:
    """Called by the step runner with the checkout it verified at the head of the
    default branch: keep the branch's name and the tiers of ``factory.yml`` for
    :func:`needs_you`. Never raises; a run is not failed for it. ``False`` when the facts
    could not be kept (#708: then the reading kept before is not today's)."""
    try:
        tiers = None
        who = None
        text = None
        scope = None
        gated = False
        path = Path(worktree) / FACTORY_FILE
        config = "unreadable" if os.path.lexists(path) else "absent"
        # A regular file only: a committed symlink could point out of the checkout.
        if path.is_file() and not path.is_symlink() and path.stat().st_size <= FACTORY_MAX_BYTES:
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                text = None
            if text is not None:
                tiers = factory_tiers(text)
                who = factory_decides(text)
                scope = factory_scope(text)
                gated = factory_gates(text)
                config = "ok" if _is_mapping(text) else "unreadable"
        # Which folder holds the installed copy (#72): a gated .kcfactory/, else factory/.
        chosen = ee_layout.choose(Path(worktree), text)
        layout = chosen["layout"]
        # #576: the factory's own repository runs its merger from the source and has no installed copy of it.
        source = config == "ok" and ee_layout.is_source(text)
        merger = Path(worktree) / (ee_layout.SOURCE_MERGER_FILE if source
                                   else ee_layout.path(layout, ee_layout.MERGER_NAME))
        plain = merger.is_file() and not merger.is_symlink() and not merger.parent.is_symlink()
        prompt = Path(worktree) / ee_layout.path(layout, ee_layout.TRIAGE_PROMPT_NAME)
        if chosen["why"]:  # an ungated .kcfactory/ and no factory/: there, and not trusted
            merger_state = "unreadable"
        else:
            merger_state = "ok" if plain else "unreadable" if os.path.lexists(merger) else "absent"
        knows_lock = merger_state == "ok" and _knows_route_lock(merger)
        # #579: the release of the copy (its PACKAGE's tag); the factory's own repository has none.
        from . import ee_copy_release

        copy = {"record": "absent", "tag": None} if source or chosen["why"] or layout is None \
            else ee_copy_release.record_of_checkout(Path(worktree), chosen["dir"])
        _keep_facts(binding, {"version": 1, "default_branch": str(default_branch), "tiers": tiers,
                              # Who approves and what merges with no approval, by factory.yml.
                              "decides": who,
                              # The label the factory works by (#167), None without `scope.mode: own`.
                              "scope": scope,
                              # #572: factory.yml names gate_paths, held for a person.
                              "gates": gated,
                              # The repository's counterpart of this app (ee_repo_state.factory_state).
                              "factory": {"config": config, "merger": merger_state,
                                          "layout": layout, "layout_why": chosen["why"],
                                          # The factory's own repository (#576, ee_layout.is_source).
                                          "source": source,
                                          # The merger keeps the route lock (#440, #345).
                                          "knows_route_lock": knows_lock,
                                          # #579: the copy's record and its release tag.
                                          "copy": copy,
                                          "triage_prompt": not chosen["why"] and prompt.is_file()
                                          and not prompt.is_symlink() and not prompt.parent.is_symlink()}})
    except Exception:  # noqa: BLE001
        logger.warning("issue-radar-ee: could not keep the repository facts of %s", binding, exc_info=True)
        return False
    if scope:
        # #573: own mode read: the triager's scope is put inside it by the gateway.
        from . import ee_scope_fix

        ee_scope_fix.narrow_triagers(binding)
    return True


#: The line the factory's merger file carries when it keeps the route lock (#440). ``= 2``
#: (#482): it holds by ``route: waiting`` and ``route: dropped``; ``= True`` was a merger that held
#: by the old scoped names, which no route of this build writes.
_ROUTE_LOCK_LINE = re.compile(r"^KNOWS_ROUTE_LOCK = 2[ \t]*$", re.MULTILINE)
#: A merger file larger than this is not read for the line.
MERGER_MAX_BYTES = 4 * 1024 * 1024


def _knows_route_lock(merger: Path) -> bool:
    try:
        if merger.stat().st_size > MERGER_MAX_BYTES:
            return False
        return bool(_ROUTE_LOCK_LINE.search(merger.read_text(encoding="utf-8")))
    except (OSError, UnicodeDecodeError):
        return False


def knows_route_lock(binding: str | None) -> bool | None:
    """Whether the factory's merger file at the last step run's checkout of the
    default branch carries ``KNOWS_ROUTE_LOCK = 2`` (#345, #482: a route is accepted only
    where the merger keeps the lock); ``None`` when no run has looked yet."""
    found = ((_facts(binding) or {}).get("factory") or {}) if binding else {}
    value = found.get("knows_route_lock") if isinstance(found, dict) else None
    return value if isinstance(value, bool) else None


def copy_facts(binding: str | None) -> dict[str, Any] | None:
    """``{record, tag}`` of the copy's ``PACKAGE`` at the last step run's checkout of the default
    branch (#579, :func:`ee_copy_release.record_of_checkout`); ``None`` when no run of a release
    that keeps it has looked yet."""
    found = ((_facts(binding) or {}).get("factory") or {}) if binding else {}
    copy = found.get("copy") if isinstance(found, dict) else None
    if not isinstance(copy, dict) or copy.get("record") not in ("ok", "absent"):
        return None
    tag = copy.get("tag")
    return {"record": copy["record"], "tag": tag if isinstance(tag, str) and tag else None}


def _is_mapping(text: str) -> bool:
    """Whether *text* is YAML with a mapping at the top: ``factory.yml`` that can be read."""
    try:
        import yaml

        return isinstance(yaml.safe_load(text), dict)
    except Exception:  # noqa: BLE001 - not YAML
        return False


#: What a step run found of one of the factory's files at the head of the default branch.
FILE_STATES = ("ok", "unreadable", "absent")


def scope_label(binding: str | None) -> str | None:
    """:func:`factory_scope` of the last step run's verified checkout of the default
    branch; ``None`` when no run has kept one. Only shown: the hand-over reads
    ``factory.yml`` from the forge itself."""
    found = (_facts(binding) or {}).get("scope")
    return (_text(found) or None) if isinstance(found, str) else None


def factory_files(binding: str | None) -> dict[str, str] | None:
    """``{config, merger}``, each one of :data:`FILE_STATES`: ``factory.yml`` and
    the factory's merger file at the last step run's verified checkout of the
    default branch. ``unreadable``: there, but not a regular file (and for
    ``factory.yml``: larger than the limit, not UTF-8, or not YAML with a mapping
    at the top). ``None`` when no run has looked yet."""
    found = (_facts(binding) or {}).get("factory")
    if isinstance(found, dict) and all(found.get(k) in FILE_STATES for k in ("config", "merger")):
        return {"config": found["config"], "merger": found["merger"]}
    return None


def layout(binding: str | None) -> str | None:
    """``legacy`` or ``kcfactory``: the folder of the installed copy at the last step
    run's checkout of the default branch (:mod:`ee_layout`); ``None`` when no run has
    looked, none is installed, or a run from before #72 was kept (then legacy is meant)."""
    found = ((_facts(binding) or {}).get("factory") or {}) if binding else {}
    value = found.get("layout") if isinstance(found, dict) else None
    return value if value in ee_layout.LAYOUTS else None


def factory_path(binding: str | None, name: str) -> str:
    """A file of *binding*'s installed copy, in its layout (legacy when not known)."""
    return ee_layout.path(layout(binding), name)


def source_of(worktree: Path) -> bool:
    """Whether the checkout *worktree* is the factory's own repository (#576,
    :func:`ee_layout.is_source`), read from its ``factory.yml`` the way
    :func:`remember_repo_facts` reads it: a regular file of at most :data:`FACTORY_MAX_BYTES`.
    The step runner asks it of the checkout it runs in, so no kept fact decides ``--direct``."""
    try:
        path = Path(worktree) / FACTORY_FILE
        if not path.is_file() or path.is_symlink() or path.stat().st_size > FACTORY_MAX_BYTES:
            return False
        return ee_layout.is_source(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return False


def is_source(binding: str | None) -> bool:
    """Whether the last step run's checkout of the default branch was the factory's own
    repository (#576, :func:`ee_layout.is_source`); ``False`` when no run has looked."""
    found = ((_facts(binding) or {}).get("factory") or {}) if binding else {}
    return isinstance(found, dict) and found.get("source") is True


def merger_file(binding: str | None) -> str:
    """The factory's merger file of *binding*: the merger's source in the factory's own
    repository (#576), else :func:`factory_path` of the merger."""
    return ee_layout.SOURCE_MERGER_FILE if is_source(binding) else factory_path(binding, ee_layout.MERGER_NAME)


def triage_prompt(binding: str | None) -> bool | None:
    """Whether :data:`TRIAGE_PROMPT_FILE` was a regular file on the default branch at
    the last step run's checkout; ``None`` when no run has looked (or one from
    before this was kept)."""
    found = ((_facts(binding) or {}).get("factory") or {}) if binding else {}
    there = found.get("triage_prompt") if isinstance(found, dict) else None
    return there if isinstance(there, bool) else None


def remember_default_branch(binding: str, default_branch: str) -> None:
    """Called by the old sweep, which reads the project and has no checkout: keep
    the default branch's name (what a step run found in ``factory.yml`` stays).
    Without it :func:`needs_you` cannot tell which merge requests the sweep would
    merge, and shows none on a guess. Never raises."""
    try:
        kept = _facts(binding) or {}
        _keep_facts(binding, {"version": 1, "default_branch": str(default_branch), "tiers": kept.get("tiers"),
                              **{k: kept[k] for k in ("factory", "scope", "gates") if k in kept}})
    except Exception:  # noqa: BLE001
        logger.warning("issue-radar-ee: could not keep the default branch of %s", binding, exc_info=True)


def _keep_facts(binding: str, facts: dict[str, Any]) -> None:
    if _facts(binding) != facts:  # a sweep a minute writes nothing while nothing changed
        ee_creds._write_private(_facts_path(binding), json.dumps(facts, indent=2, sort_keys=True) + "\n")


def _facts(binding: str | None) -> dict[str, Any] | None:
    if not binding:
        return None
    try:
        doc = json.loads(_facts_path(binding).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) and doc.get("version") == 1 else None


def repo_tiers(settings: dict[str, Any], binding: str | None, labels: list[str] | None = None) -> dict[str, Any]:
    """The repository's tiers, ``{auto: [label], design: [label], part: label|None}``:
    from ``factory.yml`` where a step run found one, else the ``tiers`` setting of
    ``/crews/settings``, else :data:`DEFAULT_TIERS`. Without a ``part`` named, it
    is the highest ``auto`` label among *labels* (the repository's own)."""
    found = (_facts(binding) or {}).get("tiers")
    if isinstance(found, dict):
        return _tier_texts({"auto": list(found.get("auto") or []), "design": list(found.get("design") or []),
                            "part": found.get("part")})
    chosen = settings.get("tiers") if isinstance(settings.get("tiers"), dict) else {}
    out: dict[str, Any] = {k: list(chosen.get(k) or DEFAULT_TIERS[k]) for k in ("auto", "design")}
    have = {x.casefold() for x in labels or []}
    out["part"] = chosen.get("part") or next((x for x in reversed(out["auto"]) if x.casefold() in have), None)
    return _tier_texts(out)


def _tier_texts(tiers: dict[str, Any]) -> dict[str, Any]:
    """Label names come from a forge, ``factory.yml`` or the setting: one line, no
    control characters, cut, like every other text of the answer."""
    return {"auto": [t for t in map(_text, tiers["auto"]) if t], "design": [t for t in map(_text, tiers["design"]) if t],
            "part": _text(tiers.get("part")) or None}


def _settings(owner: str, repo: str, root: Path | None) -> dict[str, Any]:
    """The repository's crew settings; the defaults where it has no crew directory
    (reading the settings would make one, and a polled read makes nothing)."""
    exists = crew_store._crews_path(owner, repo, root).is_dir()
    return crew_store.read_settings(owner, repo, root) if exists else dict(crew_store.DEFAULT_SETTINGS)


def tiers_for(key: provider.RepoKey) -> dict[str, Any]:
    """:func:`repo_tiers` of a connected repository, from local files only: the
    tiers in force, which is the list a person chooses a tier from."""
    root = store.provider_root(root=None, provider=key.provider, host=key.host)
    settings = _settings(key.owner, key.repo, root)
    labels = store.read_labels_cache(key.owner, key.repo, root, max_age_sec=None) or []
    return repo_tiers(settings, identity.binding_for(key.host, key.slug),
                      [str(x.get("name")) for x in labels if isinstance(x, dict) and x.get("name")])


# ------------------------------------------------- the person's own approvals


def _approved_path(owner: str, repo: str, root: Path | None) -> Path:
    return store.repo_data_dir(owner, repo, root) / "ee-approved.json"


def _approved(owner: str, repo: str, root: Path | None) -> dict[str, dict[str, str]]:
    """``{number: {head, at}}`` of the approvals made through this dashboard."""
    try:
        doc = json.loads(_approved_path(owner, repo, root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    rows = doc.get("approved") if isinstance(doc, dict) else None
    return {k: v for k, v in rows.items() if isinstance(v, dict) and isinstance(v.get("head"), str)
            and isinstance(v.get("at"), str)} if isinstance(rows, dict) else {}


def remember_approval(owner: str, repo: str, number: int, head_sha: str, root: Path | None = None) -> None:
    rows = _approved(owner, repo, root)
    rows.pop(str(int(number)), None)
    rows[str(int(number))] = {"head": head_sha, "at": _iso(time.time())}  # the newest last; the oldest go first
    rows = dict(list(rows.items())[-APPROVED_KEPT:])
    ee_creds._write_private(_approved_path(owner, repo, root),
                            json.dumps({"version": 1, "approved": rows}, indent=2) + "\n")


def noting_approval(handler):
    """Wrap ``POST /pull/review``: after the person's approval went through, keep
    its merge request and head commit (:func:`remember_approval`). An approval by
    an agent or crew session is not the person's and is not kept. The handler's
    answer is returned unchanged whatever happens here."""

    @wraps(handler)
    async def wrapped(request: web.Request) -> web.StreamResponse:
        response = await handler(request)
        try:
            if (response.status == 200 and request.get("internal_auth") is not True
                    and not request.get("kirocrew_agent_session")):
                body = await request.json()  # the handler read it already; aiohttp keeps the bytes
                number, head = body.get("number"), body.get("head_sha")
                if (str(body.get("event") or "").lower() == "approve" and isinstance(number, int)
                        and not isinstance(number, bool) and isinstance(head, str) and ee_merger._SHA.match(head)):
                    key = provider.key_from_parts(str(body.get("owner") or "").strip(), str(body.get("repo") or "").strip(),
                                                  body.get("provider"), body.get("host"))
                    root = store.provider_root(root=None, provider=key.provider, host=key.host)
                    await asyncio.to_thread(remember_approval, key.owner, key.repo, number, head, root)
        except Exception:  # noqa: BLE001 - the approval stands; only the list is a little behind
            logger.warning("issue-radar-ee: could not note an approval", exc_info=True)
        return response

    return wrapped


# ------------------------------------------------------------- local reads


def _crews(owner: str, repo: str, root: Path | None) -> list[dict[str, Any]]:
    """The crews that are not retired; a repository that never had one has no
    crew directory, and this read does not make one."""
    try:
        if not crew_store._crews_path(owner, repo, root).is_dir():
            return []
        return crew_store.list_crews(owner, repo, root)
    except Exception:  # noqa: BLE001 - an unreadable crew store reads as no crew
        return []


def _work(owner: str, repo: str, root: Path | None, crews: list[dict[str, Any]]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """``(crew, work item)`` for every open work item of the repository."""
    out = []
    for crew in crews:
        try:
            items = crew_store.list_work_items(owner, repo, str(crew.get("id")), root, open_only=True)
        except Exception:  # noqa: BLE001 - one unreadable ledger hides its own items only
            continue
        out += [(crew, item) for item in items if isinstance(item, dict)]
    return out


def _skips(owner: str, repo: str, root: Path | None, crews: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    if not crews:
        return {}
    try:
        return crew_store.read_skips(owner, repo, root)
    except Exception:  # noqa: BLE001
        return {}


def _crew_ref(crew: dict[str, Any] | None) -> dict[str, str] | None:
    return {"id": str(crew.get("id")), "name": str(crew.get("name") or crew.get("id"))} if crew else None


def _merger_notes(binding: str, steps: dict[str, Any] | None) -> tuple[dict[str, Any] | None, dict[int, str] | None, str]:
    """``(last run, notes, when)``. *notes* is what the built-in merger said about
    each open merge request it did not merge (``{58: "no human approval on the
    head commit"}``) in the newest of its last five runs that got that far, and
    *when* that run ended. ``None`` when there is nothing to read: a ``command``
    merger, the old sweep, or five runs in a row that merged nothing at all.

    shortcut: the run log keeps the notes inside ``summary``, cut at 1000
    characters (about twenty merge requests). One past the cut shows no Approve
    row until the ones before it are merged; give the notes a field of their own
    in the run record when repositories have more open at once."""
    try:
        runs = ee_steps.read_runs(binding, "merger", limit=5)
    except OSError:
        runs = []
    last = runs[0] if runs else None
    step = ((steps or {}).get(binding) or {}).get("merger") or {}
    # One run that failed for a moment (the branch moved) does not throw the notes away.
    read = next((r for r in runs if r.get("kind") == "builtin" and r.get("outcome") == "ok"), None)
    if step.get("kind") != "builtin" or read is None:
        return last, None, ""
    notes: dict[int, str] = {}
    for part in str(read.get("summary") or "").split("; "):
        m = _NOTE.match(part)
        if m:
            notes[int(m[1])] = m[2]
    return last, notes, str(read.get("ended_at") or "")


# ------------------------------------------------------------------ rows


def _action(kind: str, label_key: str | None = None, **target: Any) -> dict[str, Any]:
    return {"type": kind, "label_key": label_key or kind, **({"target": target} if target else {})}


def _stopped_row(kind: str, who: Any, reason: str, consequence: str, code: str, action: dict[str, Any]) -> dict[str, Any]:
    crew = who.get("crew") if isinstance(who, dict) else None
    return {"kind": kind, "ref": None, "title": f"Crew {crew['name']}" if crew else WHO_TITLE[who],
            "reason": reason, **({"crew": crew} if crew else {}), "action": action,
            "stopped": {"who": who, "consequence": consequence, "code": code}}


def _repo_state(key: provider.RepoKey) -> dict[str, Any] | None:
    """This repository's row of ``GET /repos/state`` (its setup lines), or ``None``."""
    return next((r for r in ee_repo_state.repos_state()["repos"]
                 if r.get("host") == key.host and f"{r.get('owner')}/{r.get('repo')}".casefold() == key.slug.casefold()),
                None)


def _stopped(key: provider.RepoKey, crews: list[dict[str, Any]], binding: str | None, merging: bool,
             last_run: dict[str, Any] | None, branch: str | None,
             state: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The Stopped rows. Their sentences are the approved ones of mockup view 13,
    word for word; the client shows them as they are sent."""
    rows = []
    from . import ee_via

    # A GitLab behind single sign-on whose sign-in has expired (ee_via): every account
    # of the repository fails the same way, so ONE row says what to do, in place of a
    # row per account and the merger's.
    from . import ee_git_ssh

    # The same for a GitLab that takes git over SSH (ee_git_ssh) once it accepts no key of the
    # person's: the key or its certificate lasts as long as the sign-in.
    by_key = key.provider == "gitlab" and ee_git_ssh.sign_in_expired(key.host)
    signed_out = by_key or (key.provider == "gitlab" and ee_via.sign_in_expired(key.host))
    if signed_out:
        rows.append(_stopped_row(
            "account_broken", "you", f"Your sign-in for {key.host} has expired: its SSH key is no longer accepted"
            if by_key else f"Your sign-in for {key.host} through the local proxy has expired",
            "Nothing reaches GitLab until you sign in again, the way you do for your own work",
            ee_via.SIGN_IN_CODE, _action("repair", "open_settings", view="repo_settings")))
    # #611: the sweep could not read the code host five passes in a row, for any other reason
    # (network, timeout, 5xx). One row for the repository; it goes with the first good read.
    from . import ee_reach

    unread = None if signed_out else ee_reach.stopped(key)
    if unread:
        rows.append(_stopped_row(
            "account_broken", "automation", f"The radar cannot read {key.host}: {unread}",
            "Crews are not woken until it answers", ee_reach.CODE,
            _action("repair", "open_settings", view="repo_settings")))
    for line in (state or {}).get("items") or []:
        code = line.get("code")
        if signed_out or line.get("state") != "bad" or code not in ACCOUNT_CODES:
            continue
        detail = str(line.get("detail") or "")
        who: Any = {"account": "you", "merging": "merger"}.get(line.get("key"))
        if line.get("key") == "role_accounts":
            m = _ROLE_LINE.match(detail)
            who = m[1] if m else "automation"
        elif line.get("key") == "crews":
            m = _CREW_LINE.match(detail)
            crew = next((c for c in crews if m and str(c.get("name") or c.get("id")) == m[1]), None)
            who = {"crew": _crew_ref(crew)} if crew else "automation"
        if who is None:
            continue
        consequence = "It takes no issues until it runs again" if isinstance(who, dict) else CONSEQUENCE[who]
        if code in TOKEN_CODES and not isinstance(who, dict):
            consequence = consequence.replace("until it is repaired", "until it is replaced")  # the token
        rows.append(_stopped_row("account_broken", who, _ISO_DAY.sub(_day, detail).rstrip(".")[:REASON_MAX], consequence,
                                 str(code), _action("repair", "replace_token" if code in TOKEN_CODES else "open_settings",
                                                    view="repo_settings")))
    for crew in crews:
        why = str(crew.get("paused_reason") or "")
        # Only a pause the app made itself: a person's own pause is not something to repair.
        if why.startswith(_triage_prefix()):
            code, _, said = why[len(_triage_prefix()):].partition(": ")
            if code == "file_missing" and " is not on the default branch" in said:
                said = said.split(" is not on the default branch")[0] + " is missing"
            why = f"It could not read its instructions from the {branch or 'default'} branch: {said or code}"
        elif why != _stood_down():
            continue
        ref = _crew_ref(crew)
        rows.append(_stopped_row("crew_paused", {"crew": ref}, f"Crew {ref['name']} is paused", _text(why),
                                 "crew_paused", _action("repair", "open_crew", view="crew", crew=ref["id"])))
    # #711: "Merges here" or "Triages here" on and nothing merging or triaging it. Only a person
    # can fix it, so it is a row; the words are ee_should's, the same as the Activity log's.
    from . import ee_should

    for code, text in ee_should.needs_you_rows(binding, crews):
        who = "merger" if code.startswith("merging_") else "triager"
        consequence = ("Nothing merges in this repository until a merger runs for it" if who == "merger"
                       else "No issue is triaged until a triage crew runs for it")
        rows.append(_stopped_row("role_idle", who, text.rstrip("."), consequence, code,
                                 _action("repair", "open_settings", view="repo_settings")))
    error = str((last_run or {}).get("error") or "")
    if (not signed_out and binding and merging and last_run and last_run.get("outcome") in ("refused", "failed")
            and (error in MERGER_STOPPED or "credential" in error or "token" in error)
            and not any(r["stopped"]["who"] == "merger" for r in rows)):
        rows.append(_stopped_row("merger_failed", "merger", _text(last_run.get("summary")) or error,
                                 CONSEQUENCE["merger"], error, _action("repair", "open_settings", view="repo_settings")))
    if key.provider == "github":
        for row in rows:  # the code host's own word
            row["stopped"]["consequence"] = row["stopped"]["consequence"].replace("merge requests", "pull requests")
    return rows


def _triage_prefix() -> str:
    from . import ee_triage

    return ee_triage.PAUSE_PREFIX


def _stood_down() -> str:
    from . import crew_runtime_supervision

    return crew_runtime_supervision.STOOD_DOWN_PAUSE_REASON


def _checks(pull: dict[str, Any], cached: dict[str, Any]) -> dict[str, Any]:
    """``{passed, total, state}``: the merge request's own checks where its page
    was opened at this head (the detail cache), else the list row's tally."""
    listed = [c for c in cached.get("checks") or [] if isinstance(c, dict)]
    if listed:
        passed = sum(c.get("bucket") == "success" for c in listed)
        return {"passed": passed, "total": len(listed), "state": pull.get("checks_state")}
    counts = pull.get("checks_counts") if isinstance(pull.get("checks_counts"), dict) else {}
    values = [v for v in counts.values() if isinstance(v, int) and not isinstance(v, bool)]
    return {"passed": counts.get("success") or 0, "total": sum(values), "state": pull.get("checks_state")}


# ------------------------------------------------- the diff counts of a row
#
# The product owner decides on an Approve card by the size of the change, so the
# counts must be there. GitHub's list of pull requests carries them. GitLab's
# list and its merge request detail do not (only an approximate ``changes_count``),
# so they are read from the merge request's diffs: ONCE per merge request and
# head commit, by the app's read account, and kept. A poll finds them in the cache.

COUNTS_RETRY_SECS = 300
COUNTS_RETRY_MAX_SECS = 3600
#: New reads one call may make; the next poll reads the rest ("not_read_yet").
COUNTS_PER_CALL = 5
_COUNT_KEYS = ("changed_files", "additions", "deletions")


def _counts_path(owner: str, repo: str, root: Path | None) -> Path:
    return store.repo_data_dir(owner, repo, root) / "ee-diff-counts.json"


def _read_counts(key: provider.RepoKey, binding: str, number: int) -> dict[str, Any]:
    """``{changed_files, additions, deletions}`` of one merge request, asked of the
    forge as the app's read account (automation, else the merger; never the
    person's token). ``additions`` and ``deletions`` are ``None`` with
    ``error: "diff_too_large"`` when GitLab left a file's diff out."""
    reader = ee_merger._reader(key.host, binding)
    if key.provider != "gitlab":
        found = ee_merger._gh(f"repos/{key.owner}/{key.repo}/pulls/{int(number)}",
                              "{changed_files, additions, deletions}", role=reader, binding=binding)
        row = found[0] if len(found) == 1 and isinstance(found[0], dict) else {}
        return {k: row[k] for k in _COUNT_KEYS}
    from . import gitlab_client

    pid = gitlab_client.project_path(key.owner, key.repo)
    files = ee_merger._api(f"projects/{pid}/merge_requests/{int(number)}/diffs?per_page=100", key.host,
                           role=reader, binding=binding, paginate=True)
    files = [f for f in files if isinstance(f, dict)] if isinstance(files, list) else []
    out: dict[str, Any] = {"changed_files": len(files), "additions": 0, "deletions": 0}
    for f in files:
        text = f.get("diff")
        if f.get("too_large") or f.get("collapsed") or not isinstance(text, str):
            return {"changed_files": len(files), "additions": None, "deletions": None, "error": "diff_too_large"}
        # GitLab's ``diff`` starts at the first hunk: it has no "+++"/"---" file
        # headers, so every line that starts with + or - is a changed line, also one
        # whose own text starts with "++" or "--" (an SQL comment, a "---" rule).
        for line in text.splitlines():
            if line.startswith("+"):
                out["additions"] += 1
            elif line.startswith("-"):
                out["deletions"] += 1
    return out


#: A read being made now, by ``(file, what, merge request, head)``: two pages that
#: poll at the same moment make one read, not two.
_COUNTS_LOCK = threading.Lock()
_COUNTS_READING: set[tuple[str, ...]] = set()


def _count(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 10**9


def _evidence_ok(v: dict[str, Any]) -> bool:
    return (isinstance(v.get("reviews"), list) and all(isinstance(r, dict) for r in v["reviews"])
            and isinstance(v.get("shots"), list) and all(isinstance(s, str) for s in v["shots"])
            and _count(v.get("shot_count")))


#: What a kept entry holds when its read worked, per section of the file.
_KEPT_OK = {"counts": lambda v: all(_count(v.get(k)) for k in _COUNT_KEYS), "evidence": _evidence_ok}


def _kept_rows(path: Path, section: str) -> dict[str, dict[str, Any]]:
    """The kept entries of one section of *path*. An entry that is not what this
    module writes is treated as absent and read again; it never fails the route.
    What it writes: a head, a time, and either what the read gave or an error
    code (with the count of tries)."""
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return {}
    rows = doc.get(section) if isinstance(doc, dict) else None

    def ours(v: Any) -> bool:
        if not isinstance(v, dict) or not isinstance(v.get("head"), str):
            return False
        at = v.get("at")  # a time this computer could have written: a finite number, not a flag
        if isinstance(at, bool) or not isinstance(at, (int, float)) or not 0 <= at < 1e11:
            return False
        if v.get("error"):
            return isinstance(v["error"], str) and _count(v.get("tries", 1)) and v.get("tries", 1) >= 1
        return _KEPT_OK[section](v)

    return {k: v for k, v in rows.items() if ours(v)} if isinstance(rows, dict) else {}


def _counts_rows(path: Path) -> dict[str, dict[str, Any]]:
    return _kept_rows(path, "counts")


def _retry_after(tries: Any) -> float:
    """Seconds to wait after the *tries*-th failed read of one head: 5 minutes,
    then twice as long each time, an hour at most."""
    return min(COUNTS_RETRY_SECS * 2 ** max(0, min(int(tries), 16) - 1), COUNTS_RETRY_MAX_SECS)


class _Counts:
    """What is kept about one repository's Approve rows, one entry per merge
    request in each section of the file: ``counts`` (the size of the change) and
    ``evidence`` (review checks and screenshots). A new head replaces an entry; a
    merge request that is no row any more is dropped at the next write, so the
    file stays as small as the list."""

    def __init__(self, key: provider.RepoKey, root: Path | None, binding: str | None):
        self.key, self.binding = key, binding
        self.path = _counts_path(key.owner, key.repo, root)
        self.reads, self.used = 0, set()

    def _kept(self, section: str, number: int, head: str, read, stamp: str = "") -> dict[str, Any] | None:
        """The entry of *number* at *head* in *section*: kept, or read now with
        *read*; ``None`` when it is another call's turn ("not_read_yet"). A failed
        read is kept too and tried again with a growing pause (:func:`_retry_after`),
        so a forge that is down, or a read that will never work, does not become a
        forge call on every poll. *stamp* says what the cached row looked like when
        the entry was read: a good entry read for another stamp is read again."""
        self.used.add(str(number))
        claim = (str(self.path), section, str(number), head)
        with _COUNTS_LOCK:
            kept = _kept_rows(self.path, section).get(str(number)) or {}  # as it is now: another page may have read it
            # A failed read waits its pause; a time in the future (a clock set back) waits nothing.
            if kept.get("error") and kept["error"] != "diff_too_large":
                fresh = kept.get("head") == head and 0 <= time.time() - kept["at"] < _retry_after(kept.get("tries", 1))
            else:
                fresh = kept.get("head") == head and kept.get("stamp", "") == stamp
            if fresh:
                return kept
            if not self.binding or self.reads >= COUNTS_PER_CALL or claim in _COUNTS_READING:
                return None
            _COUNTS_READING.add(claim)
        self.reads += 1
        tries = kept.get("tries", 1) + 1 if kept.get("head") == head and kept.get("error") else 1
        try:
            try:
                kept = read()
            except ee_creds.CredentialError as exc:
                kept = {"error": exc.code}
            except _NotKnown as exc:
                kept = {"error": exc.code}
            except Exception as exc:  # noqa: BLE001 - the forge's own message is not passed on, nor logged
                logger.warning("issue-radar-ee: could not read the %s of %s !%s (%s)", section, self.key.slug,
                               number, type(exc).__name__)
                kept = {"error": "forge_error"}
            kept = {**kept, "head": head, "at": time.time(), **({"stamp": stamp} if stamp else {}),
                    **({"tries": tries} if kept.get("error") else {})}
        finally:
            with _COUNTS_LOCK:
                _COUNTS_READING.discard(claim)
                self._write(section, {**_kept_rows(self.path, section), str(number): kept})
        return kept

    def of(self, number: int, head: str) -> dict[str, Any]:
        """``{changed_files, additions, deletions[, counts_error]}`` for *number* at *head*."""
        kept = self._kept("counts", number, head, lambda: _read_counts(self.key, self.binding, number))
        if kept is None:
            return {**dict.fromkeys(_COUNT_KEYS), "counts_error": "not_read_yet"}
        out = {k: kept.get(k) if _count(kept.get(k)) else None for k in _COUNT_KEYS}
        return {**out, **({"counts_error": _text(kept["error"])} if kept.get("error") else {})}

    def evidence(self, number: int, head: str, stamp: str) -> dict[str, Any]:
        """``{reviews, screenshots, screenshot_urls}`` for *number* at *head*, or the
        three as ``None`` with ``evidence_error`` when they are not known. Checks
        and comments change while the head stays, so the entry is read again when
        the cached row changed (*stamp*: its update time and its check tally)."""
        kept = self._kept("evidence", number, head, lambda: _read_evidence(self.key, self.binding, number, head),
                          stamp) if ee_merger._SHA.match(head) else {"error": "no_head"}
        if kept is None or kept.get("error"):
            return {"reviews": None, "screenshots": None, "screenshot_urls": None,
                    "evidence_error": _text((kept or {}).get("error")) or "not_read_yet"}
        return {"reviews": [r for r in map(_review, kept["reviews"][:REVIEWS_MAX]) if r],
                "screenshots": kept["shot_count"],
                "screenshot_urls": [u for u in kept["shots"][:SHOTS_MAX] if _link(u)]}

    def _write(self, section: str, rows: dict[str, dict[str, Any]]) -> None:
        doc = {"version": 1, **{s: _kept_rows(self.path, s) for s in _KEPT_OK}, section: rows}
        try:
            ee_creds._write_private(self.path, json.dumps(doc, indent=2) + "\n")
        except OSError:
            logger.warning("issue-radar-ee: could not keep the %s of %s", section, self.key.slug, exc_info=True)

    def save(self) -> None:
        """Drop the entries of merge requests that are no Approve rows any more."""
        with _COUNTS_LOCK:
            for section in _KEPT_OK:
                rows = _kept_rows(self.path, section)
                kept = {k: v for k, v in rows.items() if k in self.used}
                if len(kept) != len(rows):
                    self._write(section, kept)


# ------------------------------------------- review checks and screenshots
#
# What the person decides by, beside the size: which reviews the change passed,
# and its screenshots. Nothing in the app records "a review". What exists is on
# the forge, and it is what the merger itself goes by: the CHECKS of the head
# commit (the factory's AI review is the job ``ai-review-<model>``), and the
# images in the merge request's description and comments (the factory's
# screenshot rule). They are read with the counts: once per merge request and
# head, by the app's read account, kept, with the same bounds.

REVIEWS_MAX = 10
SHOTS_MAX = 20
#: Comments read for images: the newest hundred, and this much text in all.
IMAGE_TEXT_MAX = 400_000
#: A check is a review when its name says so: "review" as a word of the name
#: ("ai-review-sonnet", "security-review", "legal/review"; not "deploy-preview").
_REVIEW_NAME = re.compile(r"(?<![a-z])review(?![a-z])", re.IGNORECASE)
#: Not reviews though named so: the factory's ``review-comment-<model>`` job only
#: posts the review as a comment, and GitLab's review apps call their jobs
#: ``review``, ``review:deploy``, ``review_app``, ``stop_review``.
_NOT_A_REVIEW = re.compile(r"^(?:review-comment\b|review$|review[:_]|review-app\b|stop[-_:]?review)", re.IGNORECASE)
#: A markdown image or an ``<img src=``, as the factory's screenshot rule finds them.
_IMAGE = re.compile(r"!\[[^\]\n]{0,500}\]\([ \t]{0,100}<?([^)\s>]{1,2000})|<img(?=\s)[^>\n]{0,500}?\ssrc[ \t]{0,10}=[ \t]{0,10}[\"']?([^\"'\s>]{1,2000})",
                    re.IGNORECASE)
_LINK = re.compile(r"https://[A-Za-z0-9.-]{1,253}(?::\d{1,5})?(?:/[A-Za-z0-9._~!$&()*+,;=:@%/?#\[\]-]*)?")
_UPLOAD = re.compile(r"/uploads/[0-9a-f]{8,64}/[A-Za-z0-9._%-]{1,255}")
_WORSE = {"failed": 0, "pending": 1, "neutral": 2, "success": 3}


class _NotKnown(Exception):
    """This read cannot say: the answer is ``null`` with ``code``, never a guess."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _link(url: Any) -> str:
    """*url* when it is a plain ``https`` address (a host, no sign-in part, no
    ``..``, only characters an address is made of), else ``""``: the page makes a
    link of it."""
    ok = isinstance(url, str) and len(url) <= 2000 and _LINK.fullmatch(url) and "/../" not in url + "/"
    return url if ok else ""


def _review(row: dict[str, Any]) -> dict[str, Any] | None:
    """One kept review check as the answer shows it, every text cleaned again."""
    by = _text(row.get("by"))
    state = row.get("state")
    if not by or state not in _WORSE:
        return None
    verdict = {"success": "approve", "failed": "reject"}.get(state)
    return {"name": "security" if "security" in by.casefold() else "general", "by": by, "verdict": verdict,
            **({} if verdict else {"code": "running" if state == "pending" else "not_run"}),
            "note": _text(row.get("note")), "url": _link(row.get("url"))}


def _review_checks(checks: dict[str, tuple[str, Any, Any]]) -> list[dict[str, Any]]:
    """``[{by, state, url, note}]`` of ``{name: (state, url, note)}``, for the names
    that say they are a review: the ones that did not pass first, then by name, so
    the cut at :data:`REVIEWS_MAX` never hides a review that failed."""
    found = [(name, *row) for name, row in checks.items()
             if _REVIEW_NAME.search(name) and not _NOT_A_REVIEW.search(name)]
    found.sort(key=lambda r: (_WORSE[r[1]], r[0]))
    return [{"by": _text(name), "state": state, "url": _link(url), "note": _text(note)}
            for name, state, url, note in found[:REVIEWS_MAX]]


def _latest(rows: list[tuple[int, str, str, Any, Any]]) -> dict[str, tuple[str, Any, Any]]:
    """``{name: (state, url, note)}``: of ``(id, name, state, url, note)`` the newest per name."""
    out: dict[str, tuple[int, str, Any, Any]] = {}
    for rid, name, state, url, note in rows:
        if name not in out or rid > out[name][0]:
            out[name] = (rid, state, url, note)
    return {name: row[1:] for name, row in out.items()}


def _images(key: provider.RepoKey, texts: list[Any]) -> tuple[int, list[str]]:
    """``(how many, their https addresses)`` of the images in *texts*, the newest
    text first and :data:`IMAGE_TEXT_MAX` characters in all. An upload GitLab
    stores with the project (``/uploads/<hash>/<file>``) gets the project's address."""
    found: list[str] = []
    left = IMAGE_TEXT_MAX
    for text in texts:
        text = str(text or "")[:left]
        left -= len(text)
        for m in _IMAGE.finditer(text):
            url = m[1] or m[2]
            if key.provider == "gitlab" and _UPLOAD.fullmatch(url):
                url = f"https://{key.host}/{key.owner}/{key.repo}{url}"
            found.append(_link(url))
        if left <= 0:
            break
    return len(found), [u for u in dict.fromkeys(found) if u][:SHOTS_MAX]


def _own_logins(host: str) -> set[str]:
    """The logins recorded for the app's own accounts on *host* (no forge call): a
    status one of them posted is not a review, as it is no check for the merger.
    When the record is unreadable, or an account of the app has no login recorded
    yet, a crew's status could not be told from a review: then this read says
    nothing (:class:`_NotKnown`), as the merger merges nothing."""
    past = ee_merger.past_logins()
    if past is None:
        raise _NotKnown("own_logins_unreadable")
    known = ee_merger._ref_logins(host)
    for role, scope in identity.own_accounts(host):
        ref = identity.credential_for(host, role, scope)  # a CredentialError is this read's error code
        if ref and ref not in known:
            raise _NotKnown("own_logins_unreadable")
    return {x.casefold() for x in (*(past.get(host) or []), *known.values())}


def _num(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _read_evidence(key: provider.RepoKey, binding: str, number: int, head: str) -> dict[str, Any]:
    """``{reviews: [{by, state, url, note}], shot_count, shots: [url]}`` of one
    merge request at *head*, asked of the forge as the app's read account: the
    merge request, the jobs of its head pipeline (GitHub: the commit's check
    runs), the commit's statuses, and its newest hundred comments."""
    reader, own = ee_merger._reader(key.host, binding), _own_logins(key.host)
    if key.provider != "gitlab":
        base = f"repos/{key.owner}/{key.repo}"
        found = ee_merger._gh(f"{base}/pulls/{int(number)}", "{sha: .head.sha, body}", role=reader, binding=binding)
        pr = found[0] if len(found) == 1 and isinstance(found[0], dict) else {}
        if pr.get("sha") != head:
            raise _NotKnown("head_moved")
        runs = ee_merger._gh(f"{base}/commits/{head}/check-runs?per_page=100",
                             ".check_runs[] | {id, name, status, conclusion, app: .app.slug, url: .html_url}",
                             role=reader, binding=binding, paginate=True)
        statuses = ee_merger._gh(f"{base}/commits/{head}/statuses?per_page=100",
                                 ".[] | {id, context, state, creator: .creator.login, url: .target_url, description}",
                                 role=reader, binding=binding, paginate=True)
        comments = ee_merger._gh(f"{base}/issues/{int(number)}/comments?per_page=100&sort=created&direction=desc",
                                 ".[] | {body}", role=reader, binding=binding)
        checks = _latest([
            (_num(c.get("id")), str(c["name"]),
             "pending" if c.get("status") != "completed" else "success" if c.get("conclusion") == "success"
             else "neutral" if c.get("conclusion") in ("neutral", "skipped", "cancelled") else "failed", c.get("url"), "")
            for c in runs if isinstance(c, dict) and c.get("name") and f"{c.get('app') or ''}[bot]".casefold() not in own])
        posted = _latest([
            (_num(s.get("id")), str(s["context"]),
             "success" if s.get("state") == "success" else "pending" if s.get("state") == "pending" else "failed",
             s.get("url"), s.get("description"))
            for s in statuses if isinstance(s, dict) and s.get("context")
            and str(s.get("creator") or "").casefold() not in own])
        for name, row in posted.items():  # a name reported both ways: the worse one, as the merger reads it
            if name not in checks or _WORSE[row[0]] < _WORSE[checks[name][0]]:
                checks[name] = row
        texts = [pr.get("body"), *(c.get("body") for c in comments if isinstance(c, dict))]
    else:
        from . import gitlab_client

        def state(row: dict[str, Any]) -> str:
            st = str(row.get("status") or "")
            return ("success" if st == "success" else "failed" if st == "failed"
                    else "neutral" if st in ("skipped", "manual", "canceled") else "pending")

        pid = gitlab_client.project_path(key.owner, key.repo)
        base = f"projects/{pid}/merge_requests/{int(number)}"
        mr = ee_merger._api(base, key.host, role=reader, binding=binding)
        mr = mr if isinstance(mr, dict) else {}
        if mr.get("sha") != head:
            raise _NotKnown("head_moved")
        hp = mr.get("head_pipeline") if isinstance(mr.get("head_pipeline"), dict) else {}
        if hp and not (isinstance(hp.get("id"), int) and hp.get("sha") == head):
            raise _NotKnown("no_pipeline_yet")  # the pipeline shown is another commit's
        jobs = ee_merger._api(f"projects/{pid}/pipelines/{hp['id']}/jobs?per_page=100", key.host, role=reader,
                              binding=binding, paginate=True) if hp else []
        statuses = ee_merger._api(f"projects/{pid}/repository/commits/{head}/statuses?per_page=100", key.host,
                                  role=reader, binding=binding, paginate=True)
        notes = ee_merger._api(f"{base}/notes?per_page=100&sort=desc&order_by=created_at", key.host, role=reader,
                               binding=binding)
        checks = _latest([(_num(j.get("id")), str(j["name"]), state(j), j.get("web_url"), "")
                          for j in (jobs if isinstance(jobs, list) else []) if isinstance(j, dict) and j.get("name")])
        # A status with a head-pipeline job's name does not override the job (the merger's rule).
        for name, row in _latest([
                (_num(s.get("id")), str(s["name"]), state(s), s.get("target_url"), s.get("description"))
                for s in (statuses if isinstance(statuses, list) else [])
                if isinstance(s, dict) and s.get("name")
                and str(((s.get("author") if isinstance(s.get("author"), dict) else {}).get("username")) or "").casefold()
                not in own]).items():
            checks.setdefault(name, row)
        texts = [mr.get("description"), *(n.get("body") for n in (notes if isinstance(notes, list) else [])
                                          if isinstance(n, dict) and not n.get("system"))]
    count, shots = _images(key, texts)
    return {"reviews": _review_checks(checks), "shot_count": count, "shots": shots}


# ------------------------------------- the list a report has run ahead of
#
# An Approve row is a merge request of the cached list (never the report's own
# words). Nothing but the page reads that list, so a change the merger names
# right after it was opened had no row until a person pressed "Refresh merge
# requests" (seen live: six minutes under a tile that said "1 waits for
# approval"). When the newest report and the cached list disagree, the list is
# read again here, as that button does, in the background.

#: The least time between two such reads of one repository's list, and the most.
#: While the same disagreement stays, the wait doubles: 1, 2, 4, 8, 15 minutes.
#: One read is the open list and its checks and sizes: two calls on GitLab, three or more on
#: GitHub (:func:`_in_background`).
LIST_READ_SECS = 60
LIST_READ_MAX_SECS = 900
_LIST_READS: dict[str, dict[str, Any]] = {}
_LIST_LOCK = threading.Lock()


def _unlisted(report: dict[str, Any], pulls: list[dict[str, Any]]) -> tuple[frozenset, int]:
    """``(what the cached open list has not caught up with, how many of those
    wait for an approval)``: a waiting change the list lacks or has at another
    head, and a change the same run merged that the list still shows as open."""
    heads = {p.get("number"): str(p.get("head_sha") or "") for p in pulls if p.get("state", "open") == "open"}
    waits = {(e["number"], e["head"]) for e in report["waiting"]
             if e["reason"] == "approval" and heads.get(e["number"]) != e["head"]}
    gone = {(e["number"], "merged") for e in report["merged"] if e["number"] in heads}
    return frozenset(waits | gone), len(waits)


def _in_background(fn, *args: Any) -> None:
    """Run *fn* on a thread of its own, as whoever asked (the role in force is kept).

    The callers are :func:`_read_list_again`: at most one such thread per
    repository at a time (its ``running`` mark, under ``_LIST_LOCK``), started at
    most once in :data:`LIST_READ_SECS`; and :func:`_read_closed_again`, at most
    once in :data:`CLOSED_READ_SECS` per repository (the closed list: one call on
    GitLab, three or more on GitHub). It only reads the code host (the open
    list and its checks, or the closed list), through the forge CLI. Every call there has its own
    time limit (20 s; 120 s for the paged list), so the thread ends; how many
    calls one read makes grows with the open merge requests (GitHub: the list,
    two queries, and where a query fails or the list is longer than 100, two
    more per hundred). A daemon thread: it never holds the gateway open, and one
    cut off by a stop leaves the cache as it was or whole (the store writes a
    file beside it and renames it)."""
    threading.Thread(target=contextvars.copy_context().run, args=(fn, *args), daemon=True,
                     name="ee-needs-you-list").start()


def _slot(key: provider.RepoKey) -> str:
    return f"{key.provider}/{key.host}/{key.slug}".casefold()


#: The least time between two reads of one repository's closed list for its designs (#124).
CLOSED_READ_SECS = 900
_CLOSED_READS: dict[str, float] = {}
#: The rows of the last closed list that could not be kept for want of checks (GitHub without
#: the right to read them): the designs need only base, merged_at, title and body.
_CLOSED_HELD: dict[str, list[dict[str, Any]]] = {}


def closed_snapshot(key: provider.RepoKey, root: Path | None) -> dict[str, Any] | None:
    """The closed-list cache, else the rows of the last read held in memory (``age_sec``
    ``None``, so the 15-minute read is not held back by them)."""
    snap = store.read_pulls_snapshot(key.owner, key.repo, root, state="closed")
    if snap is None:
        with _LIST_LOCK:
            held = _CLOSED_HELD.get(_slot(key))
        if held is not None:
            snap = {"rows": held, "probe": None, "age_sec": None}
    return snap


def _read_closed_again(key: provider.RepoKey, root: Path | None, snap: dict[str, Any] | None) -> bool:
    """Start one read of the closed merge requests into the closed-list cache, when
    that cache is missing or older than :data:`CLOSED_READ_SECS` and no read was
    started in that time. The designs' steps are counted from it where the
    merger's report named none (#124). ``True`` when a read was started."""
    age = (snap or {}).get("age_sec")
    if isinstance(age, (int, float)) and not isinstance(age, bool) and age < CLOSED_READ_SECS:
        return False
    slot, now = _slot(key), time.time()
    with _LIST_LOCK:
        if now - _CLOSED_READS.get(slot, 0.0) < CLOSED_READ_SECS:
            return False
        _CLOSED_READS[slot] = now
    _in_background(_read_closed, key, root)
    return True


def _read_closed(key: provider.RepoKey, root: Path | None) -> None:
    """What the closed Merge Requests list does: the list, enriched, kept only when
    complete (as ``GET /pulls?state=closed`` keeps it). Never raises."""
    try:
        client, pkw = provider.client_for(key), provider.call_kwargs(key)
        pulls = client.enrich_pulls(key.owner, key.repo, client.list_closed_pulls(key.owner, key.repo, **pkw),
                                    "closed", **pkw)
        if client.enrichment_complete(pulls):
            store.write_pulls_cache(key.owner, key.repo, pulls, root=root, state="closed")
        else:
            # As the list route does: an older complete file would hide these newer rows for good.
            store.drop_pulls_cache(key.owner, key.repo, "closed", root=root)
            with _LIST_LOCK:
                _CLOSED_HELD[_slot(key)] = [p for p in pulls if isinstance(p, dict)]
    except Exception as exc:  # noqa: BLE001 - the next call tries again later; the step reads "closed" meanwhile
        logger.warning("issue-radar-ee: the closed merge requests of %s were not read: %s", key.slug, type(exc).__name__)


def _read_list_again(key: provider.RepoKey, root: Path | None, want: frozenset) -> bool:
    """Start one read of the repository's open merge requests into the list
    cache, unless one runs or the last one was too short a time ago
    (:data:`LIST_READ_SECS`, doubling while *want* stays the same). ``True``
    when a read was started."""
    slot = _slot(key)
    now = time.time()
    with _LIST_LOCK:
        last = _LIST_READS.get(slot)
        tries = last["tries"] if last and last["want"] == want else 0
        wait = min(LIST_READ_SECS * 2 ** max(tries - 1, 0), LIST_READ_MAX_SECS)
        if last and (last["running"] or now - last["at"] < wait):
            return False
        _LIST_READS[slot] = {"at": now, "want": want, "tries": tries + 1, "running": True,
                             "rows": (last or {}).get("rows") or []}
    _in_background(_read_list, key, root, slot)
    return True


def _read_list(key: provider.RepoKey, root: Path | None, slot: str) -> None:
    """What ``GET /pulls?refresh=1`` does: the open list, its checks and sizes,
    into the cache. A list whose rows are not complete is not kept (the cache
    has no age limit); the older one stays. Never raises.

    Seen live on GitHub: the checks could not be read with the person's access,
    so no list was ever complete, none was kept, and a change the merger named
    as waiting never got its row. Of such a list the rows the merger's report
    asked for (``want``: the same number at the same head) are held in memory
    for :func:`_held`: the code host's own number, head, title and address,
    without checks. Nothing else of it is used, and nothing is written."""
    held: list[dict[str, Any]] | None = None  # None: this read says nothing, what was held stays
    try:
        client, pkw = provider.client_for(key), provider.call_kwargs(key)
        pulls = client.list_open_pulls(key.owner, key.repo, **pkw)
        pulls = client.enrich_pulls(key.owner, key.repo, pulls, "open", **pkw)
        if client.enrichment_complete(pulls):
            store.write_pulls_cache(key.owner, key.repo, pulls, root=root, state="open")
            held = []  # the cache has them now
        else:
            with _LIST_LOCK:
                want = (_LIST_READS.get(slot) or {}).get("want") or frozenset()
            held = [p for p in pulls if isinstance(p, dict)
                    and (p.get("number"), str(p.get("head_sha") or "")) in want]
            logger.warning("issue-radar-ee: the merge request list of %s was read without its checks and is not "
                           "kept; %d row(s) the merger says wait for an approval are shown from it", key.slug, len(held))
    except Exception as exc:  # noqa: BLE001 - the next read is tried later; the page says the list is being read
        logger.warning("issue-radar-ee: the merge request list of %s was not read again: %s", key.slug, type(exc).__name__)
    finally:
        with _LIST_LOCK:
            if slot in _LIST_READS:
                _LIST_READS[slot]["running"] = False
                if held is not None:
                    _LIST_READS[slot]["rows"] = held


def _held(key: provider.RepoKey, waiting: dict[int, dict[str, Any]], pulls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """*pulls* (the cached open list) with the rows :func:`_read_list` holds put
    in: only an open change the merger's newest report names as waiting for an
    approval or as blocked (#100), at the head the report names, that the cached list lacks or has
    at another head. The merger said it is ready in every respect but the
    approval, at that head and into that branch; the row itself is the code host's."""
    with _LIST_LOCK:
        rows = list((_LIST_READS.get(_slot(key)) or {}).get("rows") or [])
    cached = {p.get("number"): str(p.get("head_sha") or "") for p in pulls}
    add = {p["number"]: p for p in rows
           if p.get("number") in waiting and p.get("state", "open") == "open"
           and str(p.get("head_sha") or "") == waiting[p["number"]]["head"] != cached.get(p["number"])
           and p.get("base") == waiting[p["number"]]["target"]}  # the change the merger looked at, into that branch
    return [*(p for p in pulls if p.get("number") not in add), *add.values()] if add else pulls


#: The marks GitLab and GitHub put before a draft's title; a change marked ready drops them.
_DRAFT_TITLE = re.compile(r"^\s*(?:\[draft\]|\(draft\)|draft:|wip:)\s*", re.IGNORECASE)


def _ready_since(pulls: list[dict[str, Any]], waiting: dict[int, dict[str, Any]], snap: dict[str, Any] | None,
                 reported_at: str) -> frozenset:
    """``{(number, head)}``: the cached list's drafts that the merger's report, from a run that
    ended after the list was read, names as waiting for an approval at the same head (#339)."""
    age, done = (snap or {}).get("age_sec"), _when(reported_at)
    if not isinstance(age, (int, float)) or isinstance(age, bool) or done is None:
        return frozenset()
    if done.timestamp() <= time.time() - age:
        return frozenset()  # the list is the newer read: what it says of a draft stands
    return frozenset((p["number"], waiting[p["number"]]["head"]) for p in pulls
                     if p.get("draft") and p.get("number") in waiting and p.get("state", "open") == "open"
                     and str(p.get("head_sha") or "") == waiting[p["number"]]["head"])


def _approve_rows(key: provider.RepoKey, root: Path | None, pulls: list[dict[str, Any]], issues: dict[int, dict[str, Any]],
                  work: list[tuple[dict[str, Any], dict[str, Any]]], tier_labels: set[str], notes: dict[int, str] | None,
                  noted_at: str, default_branch: str | None, merger_stopped: bool, lang: str,
                  binding: str | None, waiting: dict[int, dict[str, Any]] | None = None, *,
                  ready: set[int] | frozenset = frozenset(), why: dict[int, str] | None = None) -> list[dict[str, Any]]:
    """The rows of the merge requests that wait for the person's approval. Which
    ones is read from ONE source, so a change has one row: *waiting* (the merger's
    report: ``{number: entry}``) when the merger reports; else *notes* (an older
    record of the built-in merger); else the cached list rows.

    A row is always a merge request of the cached list: its title and address are
    the forge's, never the report's, so a report cannot show one change and have
    the person approve another. One the list does not have yet comes with the
    list's next read. A draft has no row, except one in *ready* (:func:`_ready_since`):
    the merger read it as ready after the list did, and its title's draft mark is left out.
    *why* is what the merger said about each change it did not merge: the row's ``reason``."""
    from .http_routes import ai as ai_routes

    mine = _approved(key.owner, key.repo, root)
    counts = _Counts(key, root, binding)
    by_pull = {item.get("pr_number"): (crew, item) for crew, item in work if isinstance(item.get("pr_number"), int)}
    rows = []
    for pull in pulls:
        number, head = pull.get("number"), str(pull.get("head_sha") or "")
        if (not isinstance(number, int) or pull.get("state", "open") != "open"
                or (pull.get("draft") and number not in ready)):
            continue
        said = mine.get(str(number)) or {}
        approved = bool(head) and said.get("head") == head
        # The merger asks about approvals before it asks about checks, so its note
        # alone does not say the checks passed: the cached row has to say that.
        waits = pull.get("checks_state") not in ("failure", "running")
        if waiting is not None:
            # The merger says it: ready in every respect but an approval, at this head. The
            # cached checks are not asked (the merger read them later than the list did).
            waits = number in waiting and waiting[number]["head"] == head
            if approved and waits and noted_at > said.get("at", "") and not merger_stopped:
                approved = False  # as with the notes below
        elif notes is not None:
            # The merger looked at it: it is a row only when an approval is all it waits for.
            waits = waits and bool(_WAITS_APPROVAL.match(notes.get(number, "")))
            # An approval the merger has seen since and still does not count (the
            # person is not named for this repository, or took it back) hides nothing.
            if approved and waits and noted_at > said.get("at", "") and not merger_stopped:
                approved = False
        else:
            # No notes to read. The cached merge request: into the default branch, checks passed.
            # Unknown default branch: no row on a guess (the list says it is stale instead).
            # A repository on GitHub without any check has nothing to pass: the list row
            # then has no checks state and a tally of zeros (seen on GitHub, where the row
            # carries the head commit's check rollup), and it waits for the person like one
            # with notes does. No tally at all is "not read yet": no row.
            # GitHub only: GitLab's list of merge requests is not documented to carry the
            # head pipeline, so the same shape there may mean "the list does not say" for a
            # merge request whose pipeline runs or failed.
            tally = pull.get("checks_counts")
            none_to_pass = (key.provider == "github" and pull.get("checks_state") is None
                            and isinstance(tally, dict) and bool(tally) and not any(tally.values()))
            waits = (waits and (pull.get("checks_state") == "success" or none_to_pass)
                     and bool(default_branch) and pull.get("base") == default_branch)
        if not ((merger_stopped and approved) or (waits and not approved)):
            continue
        crew, item = by_pull.get(number, (None, None))
        m = _CLOSES.search(str(pull.get("body") or ""))
        closes = item.get("number") if item else int(m[1]) if m else None
        title = _text(pull.get("title"))
        if pull.get("draft"):
            title = _DRAFT_TITLE.sub("", title, count=1) or title
        row: dict[str, Any] = {"kind": "approve", "ref": {"type": "pull", "number": number},
                               "title": title, "reason": _text((why or {}).get(number) or ""),
                               "at": pull.get("updated_at"),
                               **({"crew": _crew_ref(crew)} if crew else {}),
                               **({"closes": closes} if isinstance(closes, int) else {})}
        if approved:
            # What the cached row says of its checks: the approval may have been given while they
            # ran, or they failed on a re-run. ``None`` when the list has no tally for it.
            row.update(kind="approved_blocked", checks_state=pull.get("checks_state"),
                       action=_action("open", view="pull", number=number))
            rows.append(row)
            continue
        # What the page cached is used only when it describes this head: after a push
        # the summary, the checks and the diff counts of the older commit are left out.
        cached = store.read_pr_detail_cache(key.owner, key.repo, number, root) or {}
        detail = cached.get("detail") if isinstance(cached.get("detail"), dict) else {}
        ai: dict[str, Any] = {}
        if detail.get("head_sha") != head:
            cached, detail = {}, {}
        else:
            timeline = [e for e in cached.get("timeline") or [] if isinstance(e, dict)]
            checks = [c for c in cached.get("checks") or [] if isinstance(c, dict)]
            try:  # the summary's own key: a new comment or a flipped check makes it a miss
                mark = ai_routes._pr_ai_fingerprint(detail, timeline, checks, ui_language=lang)
                ai = store.read_pr_ai_cache(key.owner, key.repo, number, root, fingerprint=mark, ui_language=lang) or {}
            except Exception:  # noqa: BLE001 - a cache this build cannot key shows no summary
                ai = {}
        labels = [*((issues.get(closes) or {}).get("labels") or []), *(pull.get("labels") or [])]
        tier = next((x for x in labels if isinstance(x, str) and _text(x).casefold() in tier_labels), None)
        # The size of the change: the list row or the cached page where they have all
        # three numbers (GitHub), else the kept counts, read once for this head.
        here = {k: pull.get(k) if pull.get(k) is not None else detail.get(k) for k in _COUNT_KEYS}
        row["approve"] = {
            **({"summary": _summary(ai["summary"])} if ai.get("summary") else {}),
            **({"tier": _text(tier)} if tier else {}),
            **(here if None not in here.values() else counts.of(number, head)),
            **counts.evidence(number, head, _text(f"{pull.get('updated_at')} {pull.get('checks_state')} "
                                                  f"{json.dumps(pull.get('checks_counts'), sort_keys=True)}")),
            "checks": _checks(pull, cached), "head_sha": head, "url": _own_url(key, pull.get("url"))}
        if waiting is not None and row["approve"]["checks"]["state"] is None:
            # No checks in the cached row (GitLab's list has none): the merger named the change as
            # ready but for an approval, so its checks passed. The tally stays unknown.
            row["approve"]["checks"]["state"] = "success"
        row["action"] = _action("approve")
        rows.append(row)
    counts.save()
    # The ones the person can act on first; the blocked ones only say "see above".
    return sorted(rows, key=lambda r: r["kind"] != "approve")


def _fix_rows(key: provider.RepoKey, pulls: list[dict[str, Any]], blocked: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The rows of the merge requests no crew can clear (#100): the merger's ``report.blocked``.

    As with Approve, a row is a merge request of the cached list at the head the merger
    judged: title and address are the forge's, never the report's. One the list does not
    have, or has at another head, gets no row yet: :func:`needs_you` reads the list again for
    it (in the background, as for ``waiting``), and the row comes with that read."""
    by_number = {p.get("number"): p for p in pulls if isinstance(p.get("number"), int)
                 and p.get("state", "open") == "open"}
    rows = []
    for entry in blocked:
        pull = by_number.get(entry["number"])
        head = str((pull or {}).get("head_sha") or "")
        if pull is None or head != entry["head"]:
            continue
        rows.append({"kind": "fix", "ref": {"type": "pull", "number": entry["number"]},
                     "title": _text(pull.get("title")), "reason": _text(entry["text"]),
                     "fix": {"kind": entry["kind"], "head_sha": head, "url": _own_url(key, pull.get("url"))},
                     "at": pull.get("updated_at"), "action": _action("fix", view="pull", number=entry["number"])})
    return rows


def _decision_rows(answer: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """``(answer rows, fix rows)``: a crew's ``Decision for a person: <what>`` is nothing to
    answer, it is a thing to fix (#48 item 3). The row says the ``<what>``."""
    keep, fix = [], []
    for row in answer:
        m = _DECISION.search(str(row.get("reason") or ""))
        if not m or row.get("kind") not in ("answer", "set_tier"):
            keep.append(row)
            continue
        number = row["ref"]["number"]
        fix.append({**row, "kind": "fix", "reason": _text(m[1]), "fix": {"kind": "decision"},
                    "action": _action("fix", view="issue", number=number)})
    return keep, fix


def _question(key: provider.RepoKey, root: Path | None, number: int, logins: dict[str, dict[str, Any] | None],
              skip: dict[str, Any] | None, crews: list[dict[str, Any]]) -> tuple[str, dict[str, Any] | None]:
    """``(reason, crew)`` of an issue that waits for the person, with no forge
    call: what the last comment one of the app's accounts left says first, past its frame
    (:func:`_first_said`; where
    the issue's page was opened once), else the reason of the pass a crew recorded."""
    cached = store.read_issue_detail_cache(key.owner, key.repo, number, root) or {}
    for event in reversed([e for e in cached.get("timeline") or [] if isinstance(e, dict)]):
        actor = str(event.get("actor") or "").casefold()
        said = _text(_first_said(event.get("body"))) if event.get("kind") == "comment" and actor in logins else ""
        # A `Decision for a person:` line anywhere in it is what the row says (#48 item 3).
        decided = _DECISION.search(_MARKER.sub("", str(event.get("body") or ""))) if said else None
        if decided:
            return _text(decided[0]), logins[actor]
        if said:
            return said, logins[actor]
    if skip:
        crew = next((c for c in crews if c.get("id") == skip.get("crew_id")), None)
        return _text(skip.get("reason")), crew
    return "", None


def _issue_rows(key: provider.RepoKey, root: Path | None, issues: list[dict[str, Any]], tiers: dict[str, Any],
                needs_label: str, work: list[tuple[dict[str, Any], dict[str, Any]]], crews: list[dict[str, Any]],
                logins: dict[str, dict[str, Any] | None], designs: dict[int, dict[str, Any]] | None = None,
                ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """``(answer rows, design rows, final rows)``. *designs*: the designs of the
    repository as the page shows them (``ee_design_progress.progress``), by the
    designed issue's number."""
    designs = designs or {}
    # part issue -> the designed issue, for the designs that were handed over
    from . import ee_design_progress

    part_of = {p["issue"]: n for n, d in designs.items() for p in d.get("parts") or []
               if isinstance(p.get("issue"), int) and d.get("state") in ee_design_progress.HANDED_OVER}
    finals: list[dict[str, Any]] = []
    design = {x.casefold() for x in tiers["design"]}
    auto = {x.casefold() for x in tiers["auto"]}
    by_issue = {item.get("number"): (crew, item) for crew, item in work}
    skips = _skips(key.owner, key.repo, root, crews)
    # #585: a question a person answered (the label taken off) is not listed from the item again.
    from . import crew_question_label

    try:
        marks = crew_question_label.read(key.owner, key.repo, root)
    except Exception:  # noqa: BLE001 - an unreadable file lists every waiting item
        marks = {}
    answer: list[dict[str, Any]] = []
    design_rows: list[dict[str, Any]] = []
    for issue in issues:
        number = issue.get("number")
        if not isinstance(number, int) or issue.get("state", "open") != "open":
            continue
        labels = [_text(x) for x in issue.get("labels") or [] if isinstance(x, str)]  # as the tiers are spelled
        folded = {x.casefold() for x in labels}
        # #585: a crew's question waits for the person whether or not the label is on yet.
        asking = (by_issue.get(number) or (None, None))[1]
        answered_at = str((marks.get(str(number)) or {}).get("answered_at") or "")
        asked_at = crew_store.normalize_forge_time((asking or {}).get("last_progress_at")) if asking else ""
        waits = (bool(needs_label) and needs_label in folded) or bool(
            asking and asking.get("phase") == "awaiting-reply" and not (answered_at and asked_at <= answered_at))
        tier = next((x for x in labels if x.casefold() in design), None) or next(
            (x for x in labels if x.casefold() in auto), None)
        is_design = bool(tier) and tier.casefold() in design
        view = designs.get(number)
        if view and view.get("state") in ee_design_progress.HANDED_OVER:
            # Handed over: the crews have it, whatever labels the issue carries now. It needs the
            # person again only when every part is built and the last merge request is not open yet.
            if view["state"] == "built":
                total = view.get("total") or 0
                finals.append({"kind": "final_merge", "ref": {"type": "issue", "number": number},
                               "title": _text(issue.get("title")), "at": issue.get("updated_at"),
                               "reason": f"All {total} steps are built" if total != 1 else "The one step is built",
                               "action": _action("open_final", view="issue", number=number)})
            continue
        if view and view.get("state") in ("proposed", "handing_over"):
            total = view.get("total") or 0
            made = sum(1 for p in view.get("parts") or [] if isinstance(p.get("issue"), int))
            steps = f"{total} step" + ("" if total == 1 else "s")
            design_rows.append({
                "kind": "handover", "ref": {"type": "issue", "number": number}, "title": _text(issue.get("title")),
                "reason": f"Design ready: {steps}" if view["state"] == "proposed"
                else f"Hand-over not finished: {made} of {steps} created",
                "at": issue.get("updated_at"), **({"tier": _text(tier)} if tier else {}),
                "action": _action("handover", "handover" if view["state"] == "proposed" else "continue",
                                  view="issue", number=number)})
            continue
        if not is_design and not waits:
            continue
        crew, item = by_issue.get(number, (None, None))
        if item and item.get("phase") == "awaiting-reply" and _text(item.get("why")):
            reason = _text(item.get("why"))
        else:
            reason, asked = _question(key, root, number, logins, skips.get(str(number)), crews)
            crew = crew or asked
        kind = "design" if is_design else "answer" if tier else "set_tier"
        if is_design:
            # The whole line of mockup view 1: "Tier 3: too large to build without a design".
            name = _TIER_NAME.sub(r"Tier \1", tier)
            said = reason or "too large to build without a design"
            reason = said if said.casefold().startswith(name.casefold() + ":") else _text(f"{name}: {said}")
        parent = part_of.get(number) if not is_design else None
        row = {"kind": kind, "ref": {"type": "part" if parent else "issue", "number": number},
               "title": _text(issue.get("title")), **({"closes": parent} if parent else {}),
               "reason": reason, "at": issue.get("updated_at"), **({"tier": _text(tier)} if tier else {}),
               **({"crew": _crew_ref(crew)} if crew and not is_design else {}),
               "action": _action(kind, view="issue", number=number)}
        if not is_design and not (needs_label and needs_label in folded):
            # #585: listed from the item, the label not on yet: the Answer action needs the label to
            # take off (`not_waiting`), so the row opens the issue until the gateway's label lands.
            row["action"] = _action("open", view="issue", number=number)
        (design_rows if is_design else answer).append(row)
    answer.extend(_unlisted_questions(key, root, issues, work, marks))
    return answer, design_rows, finals


def _unlisted_questions(key: provider.RepoKey, root: Path | None, issues: list[dict[str, Any]],
                        work: list[tuple[dict[str, Any], dict[str, Any]]], marks: dict[str, Any]) -> list[dict[str, Any]]:
    """#752: a crew's question (``awaiting-reply``, not answered) on an issue the cached open
    list does not hold. The rows above come from that list only, so in walk 3 a crew waited on
    the person while the tile said "0 Need you" and the list held no issue. The crew's own
    item says that it waits; the row opens the issue, with the title the issue's page cached
    or its number. An issue the list holds is not listed here, open or closed: its row (or
    none, when it is closed) comes from the list."""
    listed = {i.get("number") for i in issues if isinstance(i.get("number"), int)}
    # An issue the cached closed list or the issue's own cached page says is closed asks nothing.
    closed = {i.get("number") for i in _rows(store.read_issues_snapshot(key.owner, key.repo, root, state="closed"))
              if isinstance(i, dict) and isinstance(i.get("number"), int)}
    rows: list[dict[str, Any]] = []
    for crew, item in work:
        number = item.get("number")
        if (not isinstance(number, int) or number in listed or number in closed
                or item.get("phase") != "awaiting-reply"):
            continue
        answered_at = str((marks.get(str(number)) or {}).get("answered_at") or "")
        asked_at = crew_store.normalize_forge_time(item.get("last_progress_at"))
        if answered_at and asked_at <= answered_at:
            continue
        detail = (store.read_issue_detail_cache(key.owner, key.repo, number, root) or {}).get("detail") or {}
        if not isinstance(detail, dict):
            detail = {}
        if str(detail.get("state") or "").lower() == "closed":
            continue
        # One row per issue, as for a listed issue: two crews asking on one issue make one row.
        listed.add(number)
        title = _text(detail.get("title"))
        rows.append({"kind": "answer", "ref": {"type": "issue", "number": number}, "title": title or f"#{number}",
                     "reason": _text(item.get("why")), "at": item.get("last_progress_at"),
                     **({"crew": _crew_ref(crew)} if crew else {}),
                     "action": _action("open", view="issue", number=number)})
    return rows


def _app_logins(roles: dict[str, Any], binding: str | None, host: str, crews: list[dict[str, Any]]) -> dict[str, dict[str, Any] | None]:
    """``{login: crew or None}`` (case-folded) of the accounts that ask the person
    on this repository: its crews and its triager, by the login recorded for each."""
    spec = roles["bindings"].get(binding) if binding else None
    if not spec:
        return {}
    known = ee_merger._ref_logins(host)
    out: dict[str, dict[str, Any] | None] = {}
    triager = known.get(ee_repo_state._ref(roles, spec, identity.TRIAGER) or "")
    if triager:
        out[triager.casefold()] = None
    for crew in crews:
        login = known.get((spec.get("crews") or {}).get(crew.get("id")) or "")
        if login:
            out[login.casefold()] = crew
    return out


def needs_you(key: provider.RepoKey, lang: str = "") -> dict[str, Any]:
    """The answer of ``GET /needs-you`` for one connected repository (module docstring).

    Each crew's ledger is folded once for the whole answer (#137).
    """
    with crew_store.one_fold_per_crew():
        return _needs_you_once(key, lang)


def _route_label_rows(owner: str, repo: str, root: Any, issues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """#439: a step whose route label the last walk could not write (``route_locks``):
    a Fix row at once, with the forge's answer. The walk tries the write again."""
    titles = {i.get("number"): i.get("title") for i in issues}
    at = None
    path = store.route_problems_path(owner, repo, root)
    try:
        at = _iso(path.stat().st_mtime)
    except OSError:
        pass
    return [{"kind": "fix", "ref": {"type": "issue", "number": n}, "title": _text(titles.get(n) or f"#{n}"),
             "reason": _text(f"cannot write the route's labels: {said}"), "fix": {"kind": "route_labels"},
             "at": at, "action": _action("fix", view="issue", number=n)}
            for n, said in sorted(store.read_route_problems(owner, repo, root).items())]


def _needs_you_once(key: provider.RepoKey, lang: str = "") -> dict[str, Any]:
    owner, repo = key.owner, key.repo
    root = store.provider_root(root=None, provider=key.provider, host=key.host)
    roles, steps = setup._load(), ee_repo_state._steps()
    binding = identity.binding_for(key.host, key.slug)
    merging = bool(binding) and ee_repo_state.merging_on(roles, steps, binding)
    crews = _crews(owner, repo, root)
    work = _work(owner, repo, root, crews)
    settings = _settings(owner, repo, root)
    tiers = tiers_for(key)
    last_run, notes, noted_at = _merger_notes(binding, steps) if binding else (None, None, "")
    # What the merger itself reports (any merger); the notes above are read only without it.
    reports, report, reported_at = ee_merger_report.latest(binding)
    waiting = None if report is None else {e["number"]: e for e in report["waiting"] if e["reason"] == "approval"}

    issues_snap = store.read_issues_snapshot(owner, repo, root)
    pulls_snap = store.read_pulls_snapshot(owner, repo, root)
    issues = [i for i in (issues_snap or {}).get("rows") or [] if isinstance(i, dict)]
    pulls = [p for p in (pulls_snap or {}).get("rows") or [] if isinstance(p, dict)]

    default_branch = (_facts(binding) or {}).get("default_branch") or (report or {}).get("default_branch") or None
    # The merger's newest report against the cached list: where the list is behind, it is read again.
    behind = _unlisted(report, pulls)[0] if merging and report is not None else frozenset()
    # ... and where the code host's list could not be kept (its checks were not readable), the
    # waiting rows of the last read stand in. What is still missing after that is read again;
    # the read is asked for everything the cached list lacks, so that those rows stay held.
    # The changes the list must have at the merger's head: the waiting ones, and (#100) the blocked
    # ones, whose Fix row comes from the same held rows when the list's checks could not be read.
    hold = {**{e["number"]: e for e in (report or {}).get("blocked") or []}, **(waiting or {})}
    # #339: a change the cached list read as a draft, at the head the merger named as waiting in a
    # run that ended after that read: it was marked ready in between, and the merger's is the newer
    # read. It gets its row now, and the list is read again for its own.
    ready = _ready_since(pulls, waiting, pulls_snap, reported_at) if merging and waiting else frozenset()
    if ready:
        behind = behind | ready
    if merging and hold:
        pulls = _held(key, hold, pulls)
    still, waiting_unlisted = _unlisted(report, pulls) if merging and report is not None else (frozenset(), 0)
    still = still | ready
    # #100: a change the merger reports as blocked that the cached list lacks, or has at another
    # head, has no Fix row and no bell note until the list is read again, as for `waiting`.
    heads = {p.get("number"): str(p.get("head_sha") or "") for p in pulls}
    lack = (frozenset((e["number"], e["head"]) for e in report.get("blocked") or [] if heads.get(e["number"]) != e["head"])
            if merging and report is not None else frozenset())
    if still or lack:
        _read_list_again(key, root, behind | lack)
    state = _repo_state(key)
    stopped = _stopped(key, crews, binding, merging, last_run, default_branch, state)
    whos = [r["stopped"]["who"] for r in stopped]
    approve = _approve_rows(
        key, root, pulls, {i["number"]: i for i in issues if isinstance(i.get("number"), int)}, work,
        {x.casefold() for x in (*tiers["auto"], *tiers["design"])}, notes, reported_at if report else noted_at,
        default_branch, "merger" in whos, lang, binding, waiting,
        ready={n for n, _h in ready}, why=ee_merger_report.refusals(binding) if report else {}) if merging else []
    needs_label = str(settings.get("needs_human_label") or "").strip().casefold()
    # The designs of the repository, as the issue page shows them. From local files only.
    from . import ee_design_progress

    closed_snap = closed_snapshot(key, root)
    designs = {n: ee_design_progress.view(rec, issues_snap, pulls_snap, work, needs_label, default_branch, closed_snap)
               for n, rec in ee_design_progress.designs(binding).items()}
    # A handed-over design with a step that is not merged and has no merge request open: the closed
    # list may say it was merged (an older merger neither named the step nor closed its issue).
    if any(d.get("state") in ("handed_over", "final_open")
           and any(p.get("state") in ("closed", "waiting", "needs_you") for p in d.get("parts") or [])
           for d in designs.values()):
        _read_closed_again(key, root, closed_snap)
    logins = _app_logins(roles, binding, key.host, crews)
    answer, design, finals = _issue_rows(key, root, issues, tiers, needs_label, work, crews, logins, designs)
    # #347: a step of a route in force that carries the label is a question or a person's step of the
    # route group, which keeps the Answer row's action. Only an Answer row of kind ``answer`` is replaced
    # (before the decisions are split off, so one issue has one row); a row of another kind (a tier, a
    # design, a part) stays where it is, and for that issue the route group makes no row.
    keeps = {r["ref"]["number"] for r in design} | {r["ref"]["number"] for r in finals} | {
        r["ref"]["number"] for r in answer if r["kind"] != "answer" or r["ref"]["type"] != "issue"}
    # #508: a "set the tier" row gives way to the route only for a step held by its lock and a dropped step.
    tier_rows = {r["ref"]["number"] for r in answer if r["kind"] == "set_tier" and r["ref"]["type"] == "issue"}
    route, replaced = route_view.rows(key, root, issues, pulls, work, crews, logins, _skips(owner, repo, root, crews),
                                      needs_label, ee_merger_report.refusals(binding) if report else {},
                                      keeps=keeps, tiers=tier_rows - {r["ref"]["number"] for r in design}
                                      - {r["ref"]["number"] for r in finals})
    # Only an issue the route group really takes over leaves Answer: a step the state does not know yet
    # (the walk is behind) keeps its row.
    answer = [r for r in answer if not (r["kind"] in ("answer", "set_tier") and r["ref"]["type"] == "issue"
                                        and r["ref"]["number"] in replaced)]
    answer, decisions = _decision_rows(answer)
    fix = [*(_fix_rows(key, pulls, report.get("blocked") or []) if merging and report else []), *decisions,
           *_route_label_rows(owner, repo, root, issues)]
    # "All steps are built": the person opens the last merge request. With the ones to approve.
    approve = [*approve, *finals]
    # #618: the page shows three rows of a group, so the row that has waited longest comes first.
    # `route` keeps the order the person set, `stopped` the order of what broke.
    approve, fix, answer, design = (_oldest_first(rows) for rows in (approve, fix, answer, design))
    groups = [{"key": name, "count": len(rows), "rows": rows}
              for name, rows in (("stopped", stopped), ("approve", approve), ("fix", fix), ("route", route),
                                 ("answer", answer), ("design", design))
              if rows]
    headline = ("merging_stopped" if "merger" in whos else "triage_stopped" if "triager" in whos
                else "crews_stopped" if any(isinstance(w, dict) or w == "automation" for w in whos) else None)
    # A built design is an issue's row, though it sits with the merge requests to approve.
    # A change that waits without a row yet still needs the person: the tile must not say "0".
    counts = {"issues": len(answer) + len(design) + len(finals),
              "pulls": len(approve) - len(finals) + waiting_unlisted, "stopped": len(stopped), "fix": len(fix),
              "route": len(route)}
    age = (issues_snap or {}).get("age_sec")
    # Why the list may be behind, for the page to word. The last one: merging is on, the
    # merger leaves no notes here, and nothing has recorded the default branch yet, so
    # which merge requests wait for an approval is not known and none is shown.
    stale = ("no_cache" if issues_snap is None else "cache_old" if age > STALE_SECS
             else "default_branch_unknown" if merging and notes is None and waiting is None and not default_branch
             else "")
    return {"counts": {"total": sum(counts.values()), **counts}, **({"headline": headline} if headline else {}),
            "groups": groups,
            # Whether the merger says what it does (``ee_merger_report.latest``): "ok", or why the
            # rows to approve and the merged counts are not read from it.
            **({"merger_report": reports} if merging else {}),
            # Changes the merger says wait for an approval that the cached list does not have yet:
            # no row can be shown for them, and the list is being read again.
            **({"waiting_unlisted": waiting_unlisted} if waiting_unlisted else {}),
            # The tiers in force (factory.yml, else the setting): what "Set the tier" offers.
            "tiers": tiers,
            # The label the factory works by (`scope.mode: own`), which a design's steps also get.
            "scope_label": scope_label(binding),
            # The designs, for the chips of the issue list: the designed issue -> its state and
            # count, and each part issue -> the issue it is a step of.
            "designs": {str(n): {"state": d["state"], "merged": d.get("merged", 0), "total": d.get("total", 0)}
                        for n, d in sorted(designs.items())},
            "parts": {str(p["issue"]): n for n, d in sorted(designs.items()) for p in d.get("parts") or []
                      if isinstance(p.get("issue"), int)},
            # The issues a crew is working on now (the "With the crews" filter and its count).
            # Whether this repository is being worked at all: with no crew that runs, no
            # accounts, setup lines left or merging off, "everything is with the crews" is not true.
            "working": {"crews": sum(c.get("enabled") is not False and not c.get("paused_reason") for c in crews),
                        "binding": bool(binding), "setup_left": state.get("left") if state else None,
                        "setup_done": bool(state) and state.get("left") == 0, "merging": merging},
            "with_crews": sorted({item["number"] for _crew, item in work
                                  if isinstance(item.get("number"), int) and item.get("phase") in IN_PROGRESS}),
            "as_of": _iso(time.time() - age) if isinstance(age, (int, float)) else None,
            "stale": bool(stale), **({"stale_reason": stale} if stale else {})}


# ------------------------------------------------------------ the numbers

#: A work item is in one of these once its merge request is open.
AFTER_OPENING = (*IN_REVIEW, "awaiting-merge")
#: A work item is taken from its round's first entry into any of these: every phase
#: past ``selected`` that is not an end. A crew that claims, builds and opens the merge
#: request in one turn may write its first line straight into ``awaiting-ci`` (#54);
#: the claim is still today's. A pass (``selected``, then ``skipped``) is none of them.
TAKEN = (*IN_PROGRESS, "awaiting-reply")
#: What the merger says about a merge request before it has asked about its approvals
#: (``ee_merger.gitlab_ready`` and ``github_ready``, in their order).
_NOT_JUDGED = ("unreadable", "not readable", "already ", "merge state unreadable", "targets ", "draft",
               "no head commit", "waiting for GitLab to record the head commit")


def _oldest_first(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The rows by ``at``, the oldest first (#618); a row whose ``at`` is not a time goes last.
    The sort is stable: rows of one time keep the order of the list they came from."""
    def key(row: dict[str, Any]) -> tuple[bool, float]:
        at = _when(row.get("at"))
        return (at is None, at.timestamp() if at else 0.0)
    return sorted(rows, key=key)


def _when(stamp: Any) -> datetime | None:
    """An ISO time with a zone, in the gateway's local zone; ``None`` for anything
    else, also for a time no calendar of this computer can hold."""
    try:
        at = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
        return at.astimezone() if at.tzinfo else None
    except (ValueError, OverflowError, OSError):
        return None


def _local_day(stamp: Any) -> date | None:
    at = _when(stamp)
    return at.date() if at else None


def _rows(snapshot: dict[str, Any] | None) -> list[dict[str, Any]]:
    return [r for r in (snapshot or {}).get("rows") or [] if isinstance(r, dict) and isinstance(r.get("number"), int)]


def _first(lines: Any, phases: tuple[str, ...]) -> Any:
    """When the item's newest round first entered one of *phases*. A round ends
    at a terminal phase: an issue that came back and was taken again reuses its
    item, and last week's round is not today's."""
    found, ended = None, False
    for line in lines if isinstance(lines, list) else []:
        phase = line.get("phase") if isinstance(line, dict) else None
        if phase in crew_store.TERMINAL_PHASES:
            ended = True
        elif phase in phases and (found is None or ended):
            found, ended = line.get("at"), False
    return found


def numbers(key: provider.RepoKey, lang: str = "") -> dict[str, Any]:
    """The answer of ``GET /needs-you/numbers``: what happened without the person
    today (the gateway's local day) and where the open work stands. Local files
    only, like :func:`needs_you`.

    Cost per call: one ledger fold per crew (also a crew retired today, for
    today's work; one retired earlier is skipped), the open list caches, the
    merger's run log read once in full (it is rotated at 1000 runs or 8 MB), and
    the closed list caches only when a title of today's items is not in the open ones.

    ``taken`` is one issue once, at the first time today a crew claimed it. A pass
    (an issue a crew looked at and skipped) is not taken. ``opened`` counts a work
    item with a merge request whose current round first entered a phase after
    "implementing" today: the ledger keeps when a phase was entered, not when the
    merge request's number was written.

    shortcut: the run log keeps the last 500 to 1000 runs. With a merger step that
    runs every minute that is 8 to 16 hours, so a merge early in a long day can
    drop out of ``merged``; count from the forge's merged list when that matters."""
    del lang
    owner, repo = key.owner, key.repo
    root = store.provider_root(root=None, provider=key.provider, host=key.host)
    binding = identity.binding_for(key.host, key.slug)
    today = datetime.now().astimezone().date()
    pulls_snap = store.read_pulls_snapshot(owner, repo, root)
    pulls = _rows(pulls_snap)
    heads = {p["number"]: str(p.get("head_sha") or "") for p in pulls}
    mine = _approved(owner, repo, root)
    steps = ee_repo_state._steps() if binding else None
    _last, notes, noted_at = _merger_notes(binding, steps) if binding else (None, None, "")
    # The week's numbers (#101) are read by the built-in merger's tick only: with another
    # merger nothing ever writes them, so the route says nothing rather than "not read yet".
    builtin = (((steps or {}).get(binding) or {}).get("merger") or {}).get("kind") == "builtin"
    reports, report, reported_at = ee_merger_report.latest(binding)
    # #339: a draft of the cached list that the Approve group skips (the list is the newer read, or
    # the merger named another head) is not "waits for approval" on the tile either.
    skipped_drafts: set[int] = set()
    if report is not None:  # the merger's report, in the notes' words: one reader below
        waits = {e["number"]: e for e in report["waiting"] if e["reason"] == "approval"}
        notes, noted_at = dict.fromkeys(waits, "no human approval on the head commit"), reported_at
        ready = {n for n, _h in _ready_since(pulls, waits, pulls_snap, reported_at)}
        skipped_drafts = {p["number"] for p in pulls if p.get("draft") and p["number"] not in ready}

    def approved(pull: Any) -> bool:
        """Whether a named person's approval is on the merge request's head, as far
        as local files say: the merger got past its approvals, or the person
        approved through the dashboard and the merger has not said no since."""
        note = (notes or {}).get(pull) if isinstance(pull, int) else None
        missing = note is not None and bool(_WAITS_APPROVAL.match(note))
        if note is not None and not missing and not note.startswith(_NOT_JUDGED):
            return True
        said = mine.get(str(pull)) or {}
        return bool(heads.get(pull)) and said.get("head") == heads.get(pull) and not (
            missing and noted_at > said.get("at", ""))

    taken: dict[int, dict[str, Any]] = {}
    built: dict[int, tuple[dict[str, str] | None, int]] = {}
    opened: dict[int, dict[str, Any]] = {}
    progress = dict.fromkeys(("coding", "in_review", "waiting_approval", "approved_not_merged"), 0)
    try:
        exists = crew_store._crews_path(owner, repo, root).is_dir()  # a read never makes the directory
        crews = crew_store.list_crews(owner, repo, root, include_retired=True) if exists else []
    except Exception:  # noqa: BLE001 - an unreadable crew store reads as no crew
        crews = []
    for crew in crews:
        retired = bool(crew.get("retired_at"))
        if retired and (_local_day(crew.get("retired_at")) or today) < today:
            continue  # nothing of today in it
        try:
            ledger = crew_store.read_ledger(owner, repo, str(crew.get("id")), root)
        except Exception:  # noqa: BLE001 - one unreadable ledger hides its own items only
            continue
        lines = ledger.get("phase_lines") if isinstance(ledger.get("phase_lines"), dict) else {}
        for item in ledger.get("items") or []:
            number = item.get("number") if isinstance(item, dict) else None
            if not isinstance(number, int) or isinstance(number, bool):
                continue
            pull, phase, mine_lines = item.get("pr_number"), item.get("phase"), lines.get(str(number))
            row = {"number": number, "crew": _crew_ref(crew)}
            if isinstance(pull, int) and not isinstance(pull, bool):
                built[pull] = (_crew_ref(crew), number)  # whose merge request it is, and for which issue
            at = _first(mine_lines, TAKEN)  # a pass (selected, then skipped) was never taken
            earlier = taken.get(number)
            if _local_day(at) == today and (earlier is None or _when(at) < _when(earlier["at"])):
                taken[number] = {"type": "taken", **row, "at": at}
            at = _first(mine_lines, AFTER_OPENING)
            if isinstance(pull, int) and not isinstance(pull, bool) and _local_day(at) == today:
                opened.setdefault(pull, {"type": "opened", **row, "number": pull, "at": at})
            if retired:
                continue  # a retired crew holds nothing; what it left open is not in progress
            if phase in CODING:
                progress["coding"] += 1
            elif phase in IN_REVIEW:
                progress["in_review"] += 1
            elif phase == "awaiting-merge":
                # #339: with a report, "waits for approval" is what the Approve group shows: the
                # merger's `waiting`. One it does not name (a draft, red checks) is still in review.
                progress["approved_not_merged" if approved(pull) else "waiting_approval"
                         if report is None or (pull in (notes or {}) and pull not in skipped_drafts)
                         else "in_review"] += 1

    try:
        runs = ee_steps.read_runs(binding, "merger", limit=None) if binding else []
    except OSError:
        runs = []
    # What the mergers' reports name, then what older records say in words (the same merge once).
    merges: dict[int, Any] = {e["number"]: e["at"] for e in ee_merger_report.merged(binding, runs)}
    for run in reversed(runs):  # oldest first: a merge request named twice merged once, the first time
        for action in run.get("actions") if isinstance(run.get("actions"), list) else []:
            m = ee_repo_state._MERGED.match(action) if isinstance(action, str) else None
            if m:
                merges.setdefault(int(m[1][1:]), run.get("ended_at"))
    # A merged item names the crew that built the merge request and the issue it was for, from
    # the work item that carries its number (none for a merge request no crew recorded).
    merged = [{"type": "merged", "number": n, "at": at,
               **({"crew": built[n][0], "closes": built[n][1]} if n in built else {})}
              for n, at in merges.items() if _local_day(at) == today]

    # Titles: the open list caches; the closed ones only for what is not there (a
    # merged merge request, an issue closed today).
    issue_titles = {r["number"]: r.get("title") for r in _rows(store.read_issues_snapshot(owner, repo, root))}
    pull_titles = {p["number"]: p.get("title") for p in pulls}
    if any(i["number"] not in issue_titles for i in taken.values()) or any(
            i.get("closes") not in issue_titles for i in merged if "closes" in i):
        issue_titles = {**{r["number"]: r.get("title") for r in _rows(store.read_issues_snapshot(owner, repo, root, "closed"))},
                        **issue_titles}
    if any(i["number"] not in pull_titles for i in (*opened.values(), *merged)):
        pull_titles = {**{r["number"]: r.get("title") for r in _rows(store.read_pulls_snapshot(owner, repo, root, "closed"))},
                       **pull_titles}
    for i in merged:  # a merged merge request is in no open list: its page's cache, where it was opened once
        if i["number"] not in pull_titles:
            detail = (store.read_pr_detail_cache(owner, repo, i["number"], root) or {}).get("detail")
            if isinstance(detail, dict) and detail.get("title"):
                pull_titles[i["number"]] = detail["title"]
    items = [*taken.values(), *opened.values(), *merged]
    for i in items:
        i["title"] = _text((issue_titles if i["type"] == "taken" else pull_titles).get(i["number"]))
        if not i["title"] and i["type"] == "merged":  # no local cache has the merge request: its issue's title
            i["title"] = _text(issue_titles.get(i.get("closes")))
    items.sort(key=lambda i: _when(i["at"]), reverse=True)
    count = {t: sum(i["type"] == t for i in items) for t in ("taken", "opened", "merged")}
    return {"on_its_own": {"since": today.isoformat(), **count, "items": items},
            "in_progress": {"total": sum(progress.values()), **progress},
            # The week's medians (#101), from the file the merger's tick keeps.
            **({"week": ee_numbers_week.week(binding)} if builtin else {}),
            # As in ``GET /needs-you``. Not "ok" with ``merged: 0``: the zero was not read from a merger.
            **({"merger_report": reports} if binding else {})}


# ---------------------------------------------------------------- routes


def _handler(op: str, fn):
    async def handle(request: web.Request) -> web.Response:
        denied = await setup._gate(request, op)
        if denied is not None:
            return denied
        from . import routes
        from .http_routes import ai

        key = routes._key_from_request(request)
        if not key.owner or not key.repo:
            return setup._err(400, "bad_request", "owner and repo are required")
        try:
            if not await asyncio.to_thread(routes._connected, key):
                return setup._err(404, "repo_not_connected", "this repository is not connected")
            lang = await asyncio.to_thread(ai._resolve_ui_language, request.query.get("lang") or "")
            return web.json_response(await asyncio.to_thread(fn, key, lang))
        except SetupError as exc:
            return setup._err(exc.status, exc.code, exc.message)

    handle.__name__ = f"ee_{op}"
    return handle


#: ``(method, path, operation, function)``; every one owner only through ``setup._gate``.
ROUTES = (
    ("GET", "/needs-you", "needs_you", needs_you),
    ("GET", "/needs-you/numbers", "needs_you_numbers", numbers),
)


def register_routes(app: web.Application) -> None:
    from . import routes

    for method, path, op, fn in ROUTES:
        app.router.add_route(method, f"{setup.BASE}{path}", routes._require_enabled(_handler(op, fn)))
