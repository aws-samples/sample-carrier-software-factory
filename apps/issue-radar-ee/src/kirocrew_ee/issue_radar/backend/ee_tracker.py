"""``ee-tracker``: a crew's shell interface to its repository's Redmine issues.

A crew whose binding keeps its issues in Redmine (``tracker: {kind: redmine}``)
cannot read them with ``glab``/``gh``: the code host has none of them. The shims
install ``ee-tracker`` next to ``glab`` (``ee_shim.TRACKER``), and every turn of
such a crew is told about it (:func:`crew_note`, added to the nudge by
``crew_runtime_prompt.build_snapshot``). Found missing by the T15 e2e: the release
shipped no way for a crew to work a Redmine issue (the prototype ``bin/ee-tracker``
was a hand-made script outside the bundle).

    ee-tracker list    <owner/repo>                 open issues of that repository (JSON)
    ee-tracker show    <owner/repo> <n>             one issue with its discussion (JSON)
    ee-tracker comment <owner/repo> <n> <text>      add a comment
    ee-tracker label   <owner/repo> <n> add|remove <label>
    ee-tracker repos   <owner/repo> <n> <repo>...   the triage crew only: set Repos

Who may call it, decided by the shim from the working directory like every other
shim call: a crew (``crew:<id>``), and only for a repository of a binding that maps
that crew. A work crew's Redmine calls use ``automation``'s key (crews have no
tracker role of their own, ``docs/modules/tracker.md``). The triage crew (a crew
reconcile recorded as the triage crew of that very binding, ``triage-crews.json``)
acts as ``triager`` with the binding's own triager tracker key (refused without
one), and may also set ``Repos`` of an open, not yet tiered issue to repositories
bound to the same Redmine project. No crew can close or reopen an issue: the
merger closes it once every repository in ``Repos`` has merged.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from . import identity

COMMANDS = ("list", "show", "comment", "label", "repos")

#: The decision labels a work crew may still write: the brief's claim label and the
#: default ``needs_human_label`` (``crew_runtime_prompt.writable_labels``), casefolded.
#: shortcut: the defaults only, because the shim process does not read a repo's
#: settings; a repo that renames these to other ``crew:``/``tier::`` labels, or grants
#: more through ``crew_writable_labels``, gets them refused here. Factory.yml tier
#: labels without a ``tier::`` prefix are not read either. Upgrade when a Redmine
#: binding needs either.
CREW_WRITABLE = ("crew: in progress", "crew: needs human")
MAX_COMMENT = 16_000


class TrackerRefused(Exception):
    pass


def _slug(text: str, allowed: set[str]) -> tuple[str, str]:
    if text not in allowed:
        raise TrackerRefused(f"{text!r} is not a repository of this crew's binding (one of: {', '.join(sorted(allowed))})")
    owner, _, repo = text.rpartition("/")
    return owner, repo


def _number(text: str) -> int:
    if not re.fullmatch(r"[0-9]{1,9}", text):
        raise TrackerRefused(f"{text!r} is not an issue number")
    return int(text)


def _same_project_repos(binding: dict[str, Any], trackers: dict[str, dict[str, Any]]) -> set[str]:
    """``owner/repo`` of every binding that takes its issues from *binding*'s Redmine project.

    shortcut: compared without the code host, so a binding on another forge with the
    same ``owner/repo`` and Redmine project counts too; upgrade if one gateway binds
    two forges to one Redmine project (``Repos`` holds bare ``owner/repo`` anyway)."""
    return {k.split("/", 1)[1] for k, b in trackers.items()
            if "/" in k and b.get("kind") == "redmine" and b.get("url") == binding.get("url")
            and b.get("project") == binding.get("project")}


def run(argv: list[str], *, allowed: dict[str, str], trackers: dict[str, dict[str, Any]],
        triage: bool = False) -> str:
    """Run one ``ee-tracker`` command and return what it prints. *allowed* maps each
    ``owner/repo`` the caller may use to its tracker key (``host/owner/repo``);
    *trackers* is ``trackers.json``; *triage*: the caller is the triage crew. The
    caller is already acting as its role."""
    from . import redmine_tracker as rt

    if len(argv) < 2 or argv[0] not in COMMANDS or (argv[0] == "repos" and not triage):
        raise TrackerRefused("usage: ee-tracker list|show|comment|label <owner/repo> ..."
                             + (" | repos <owner/repo> <n> <repo>..." if triage else ""))
    cmd, slug_text, rest = argv[0], argv[1], argv[2:]
    owner, repo = _slug(slug_text, set(allowed))
    binding = trackers.get(allowed[slug_text])
    if not binding or binding.get("kind") != "redmine":
        raise TrackerRefused(f"{slug_text} keeps its issues on the code host: use glab or gh")
    if cmd == "list":
        rows = rt.list_open_issues(binding, owner, repo)
        keep = ("number", "title", "labels", "repos", "author", "updated_at")
        return json.dumps([{k: r.get(k) for k in keep} for r in rows], indent=1)
    if not rest:
        raise TrackerRefused(f"usage: ee-tracker {cmd} <owner/repo> <n> ...")
    n = _number(rest[0])
    issue = rt.get_issue_detail(binding, owner, repo, n)
    if cmd == "repos":
        # Triage decides the scope, so the issue need not name this repository yet,
        # but it must be in this binding's Redmine project.
        if not rt.in_binding_project(binding, issue):
            raise TrackerRefused(f"Redmine #{n} is not an issue of the project {binding.get('project')}")
        # Scope is a triage decision: once the issue is tiered (or closed) a change
        # would move work under crews and the merger that already act on it.
        labels = [x.get("name") if isinstance(x, dict) else x for x in issue.get("labels") or []]
        if issue.get("state") == "closed" or any(str(x).startswith("tier::") for x in labels):
            raise TrackerRefused(f"Redmine #{n} is already triaged or closed: its Repos stay as they are")
        want, ok = rest[1:], _same_project_repos(binding, trackers)
        if not want or any(r not in ok for r in want):
            raise TrackerRefused(f"Repos must name repositories bound to this Redmine project: {', '.join(sorted(ok))}")
        rt.set_issue_repos(binding, n, list(dict.fromkeys(want)))
        return "ok"
    if not rt.issue_in_repo(binding, issue, slug_text):
        # Redmine numbers are global: an issue of another project or repository is
        # not this crew's, even when its key (automation's, an admin) can read it.
        raise TrackerRefused(f"Redmine #{n} is not an issue of {slug_text}")
    if cmd == "show":
        issue["timeline"] = rt.list_issue_timeline(binding, owner, repo, n)
        return json.dumps(issue, indent=1, default=str)
    if cmd == "comment":
        body = " ".join(rest[1:]).strip()
        if not body or len(body) > MAX_COMMENT:
            raise TrackerRefused(f"a comment needs text of at most {MAX_COMMENT} characters")
        rt.add_issue_comment(binding, owner, repo, n, body)
        return "ok"
    if len(rest) < 3 or rest[1] not in ("add", "remove"):
        raise TrackerRefused("usage: ee-tracker label <owner/repo> <n> add|remove <label>")
    label = " ".join(rest[2:]).strip()
    if not triage:
        # T21 parity (T15 security recheck, Low 1): a work crew writes Redmine under
        # automation's key, so a decision label (tier::*, crew:*) is the triage crew's
        # alone, apart from the two a crew writes itself: its claim and needs-human.
        from .ee_shim import meaning_label

        if meaning_label([label], set()) and label.casefold() not in CREW_WRITABLE:
            raise TrackerRefused(f"label '{label}' is a decision only the triage crew makes; "
                                 f"a crew may set only {' and '.join(CREW_WRITABLE)} of those")
    out = (rt.add_issue_labels(binding, owner, repo, n, [label]) if rest[1] == "add"
           else rt.remove_issue_label(binding, owner, repo, n, label))
    return json.dumps([x.get("name") for x in out])


def triage_project(registry: dict[str, Any], roles: dict[str, Any], crew_id: str) -> str:
    """``owner/repo`` of the binding *crew_id* is the triage crew of, by the record
    reconcile writes (``ee_triage``, ``triage-crews.json``) and only while that
    binding still maps the crew; '' otherwise. A credential is no proof: a work crew
    may be mapped to the triager's reference by mistake (e2e step d2)."""
    entry = registry.get(crew_id) if isinstance(registry, dict) else None
    if not isinstance(entry, dict):
        return ""
    b = (roles.get("bindings") or {}).get(entry.get("binding")) or {}
    return str(b.get("project") or "") if crew_id in (b.get("crews") or {}) else ""


def _read_registry(data: Path) -> dict[str, Any]:
    """``triage-crews.json`` of the app's data folder; {} when there is none. An
    unreadable one refuses (fail closed): the caller cannot be told from a triager."""
    try:
        raw = json.loads((data / "triage-crews.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        raise TrackerRefused("triage-crews.json cannot be read") from None
    crews = raw.get("crews") if isinstance(raw, dict) else None
    if not isinstance(crews, dict):
        raise TrackerRefused("triage-crews.json has no crews mapping")
    return crews


def allowed_repos(roles: dict[str, Any], crew_id: str) -> dict[str, str]:
    """``owner/repo`` -> tracker key of every binding that maps *crew_id*."""
    out: dict[str, str] = {}
    for b in (roles.get("bindings") or {}).values():
        if crew_id not in (b.get("crews") or {}):
            continue
        forge = (roles.get("forges") or {}).get(b.get("forge")) or {}
        project, host = str(b.get("project") or ""), str(forge.get("host") or "")
        if project and host:
            out[project] = f"{host}/{project}"
    return out


def shim_main(cfg: dict[str, Any], roles: dict[str, Any], picked: tuple[str, str | None] | None,
              argv: list[str]) -> int:
    """``ee-tracker`` as a shim name (``ee_shim.main``). Prints the answer; a
    refusal goes to stderr with exit 1."""
    import sys

    from . import redmine_tracker as rt

    try:
        if picked is None or not picked[0].startswith("crew:"):
            raise TrackerRefused("ee-tracker is for crews: run it in the crew's own workspace")
        crew_id = picked[0][len("crew:"):]
        allowed = allowed_repos(roles, crew_id)
        if not allowed:
            raise TrackerRefused(f"no binding maps crew {crew_id}")
        # The app's own files, never a path from the caller's environment.
        data = Path(cfg["roles_file"]).parent
        rt.ROLES_FILE = Path(cfg["roles_file"])
        rt.TRACKERS_FILE = data / "trackers.json"
        trackers = rt.load_bindings()
        slug = argv[1] if len(argv) > 1 else ""
        triage = bool(slug) and triage_project(_read_registry(data), roles, crew_id) == slug
        if triage:
            tb = trackers.get(allowed.get(slug, "")) or {}
            if not (tb.get("keys") or {}).get(identity.TRIAGER):
                # Without its own key the triager would fall back to automation's (an admin).
                raise TrackerRefused(f"{slug}'s tracker has no triager key (tracker.roles.triager): triage refused")
        with identity.acting_as(identity.TRIAGER if triage else picked[0]):
            print(run(argv, allowed=allowed, trackers=trackers, triage=triage))
        return 0
    except TrackerRefused as exc:
        print(f"[ee] ee-tracker refused: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001 - a Redmine error is an answer for the crew, not a traceback
        print(f"[ee] ee-tracker failed: {str(exc)[:300]}", file=sys.stderr)
        return 1


def with_note(extra: str, host: str, owner: str, repo: str, crew_id: str = "") -> str:
    """*extra* (the crew's operator prompt) with the EE notes of its turn after it:
    where its checkouts go (``ee_shim.workspace_note``) and, on a Redmine binding,
    how it reaches its issues (:func:`crew_note`)."""
    from . import ee_shim

    triage = False
    if crew_id:
        try:
            from . import ee_creds, ee_triage

            triage = triage_project(ee_triage.load(), ee_creds.load_roles(), crew_id) == f"{owner}/{repo}"
        except Exception:  # noqa: BLE001 - no triage hint; the shim still decides
            triage = False
    notes = [n for n in (ee_shim.workspace_note(crew_id) if crew_id else "",
                         crew_note(host, owner, repo, triage=triage)) if n]
    return "\n\n".join([extra, *notes]).strip() if notes else extra


def crew_note(host: str, owner: str, repo: str, *, triage: bool = False) -> str:
    """The lines a Redmine-tracked crew's nudge gets every turn; '' otherwise."""
    from . import redmine_tracker as rt

    try:
        b = rt.binding_for(host, owner, repo) if host else None
    except Exception:  # noqa: BLE001 - a broken trackers.json: no note, the crew reads the forge
        b = None
    if not b:
        return ""
    s = f"{owner}/{repo}"
    if triage:
        return (
            f"Issues of {s} live in Redmine (project `{b.get('project')}`), not on the code host: "
            f"`glab`/`gh` issue commands find none of them, and `#<n>` is a Redmine issue number. "
            f"Read and triage them only with `ee-tracker` in your shell: `ee-tracker list {s}`, "
            f"`ee-tracker show {s} <n>`, `ee-tracker comment {s} <n> <text>`, "
            f"`ee-tracker label {s} <n> add|remove <label>`, and, when an issue needs changes in more "
            f"than one repository, `ee-tracker repos {s} <n> <owner/repo>...`. You act as the triager."
        )
    return (
        f"Issues of {s} live in Redmine (project `{b.get('project')}`), not on the code host: "
        f"`glab`/`gh` issue commands find none of them, and `#<n>` is a Redmine issue number. "
        f"Read and write them only with `ee-tracker` in your shell: `ee-tracker list {s}`, "
        f"`ee-tracker show {s} <n>`, `ee-tracker comment {s} <n> <text>`, "
        f"`ee-tracker label {s} <n> add|remove <label>`. "
        f"An issue whose Repos lists several repositories has one part per repository, and "
        f"each repository's crew works its own: another crew's claim on the same Redmine issue "
        f"is for its repository, so it is no reason to yield; claim and do the {s} part. "
        "Put `Redmine #<n>` in the merge request's description. Never close the issue: "
        "the merger closes it once every repository in its Repos field has merged its part."
    )
