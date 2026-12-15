"""The two one-click actions of the needs-you list that write to an issue as the person.

``POST /needs-you/answer {owner, repo[, provider, host], number, body, release[, comment_id]}``
    -> ``{comment_id, url, released}``. Posts *body* as a comment and, with
    ``release: true``, then removes the repository's needs-human label, which is
    what hands the issue back to the crew (``docs/modules/needs-human.md``).
    Before a ``release: true`` answer is posted the forge is asked whether the
    person's own comment with this text is on the issue already (since the label
    was last put on); if so nothing is posted and only the label is removed
    (``already_posted: true``), and if the forge does not say, nothing is posted.
    With ``comment_id`` (the one a ``comment_posted_label_kept`` answer carried)
    only that comment counts and the request never posts.

``POST /needs-you/tier {owner, repo[, provider, host], number, tier}``
    -> ``{labels}``. Adds the tier label and then removes the needs-human label.

Both are registered through ``ee_setup_routes._handler``: owner only, never an
internal-secret caller or an agent session, JSON only, not in ``agentRoutes``.
Every forge call here runs as ``operator`` (the person), set in this module and
not only by the route wrapper, so a tier is never written by an app account.

Nothing is left half-done. An answer whose label removal failed says so
(``comment_posted_label_kept``) and the same request again, with or without that
``comment_id``, only removes the label. A tier is added before the label is removed; a failed removal
says so (``tier_set_label_kept``) and the same request again finishes it. Both
retries are decided by what the forge says, so a gateway restart changes nothing.
"""

from __future__ import annotations

import contextlib
import hashlib
import logging
import threading
import time
from typing import Any

from . import crew_routes, crew_store, ee_creds, ee_merger, ee_needs_you, identity, provider, routes, store
from .ee_setup_routes import SetupError
from .errors import ProviderCliError, ProviderPermissionError
from .http_routes.pr_actions import _PR_BODY_MAX_CHARS

logger = logging.getLogger(__name__)

#: How long a first half whose second half failed is remembered.
RETRY_SECS = 900

# (host, owner, repo, number) -> what this module did before the label removal
# failed: {"sha", "comment_id", "url", "at"} for an answer, {"tier", "at"} for a
# tier. In memory only, and only a second line: a retry is decided on the forge
# (_my_comments, _my_tier). _posted is used only while the forge's comment list
# does not show the comment yet, and for a removal that landed; _tiered saves the
# forge read and covers a GitLab that serves no label events.
_posted: dict[tuple[str, str, str, int], dict[str, Any]] = {}
_tiered: dict[tuple[str, str, str, int], dict[str, Any]] = {}
# One action per issue at a time, so "Send answer" pressed twice posts once.
_locks: dict[tuple[str, str, str, int], threading.Lock] = {}


def _slot(key: provider.RepoKey, number: int) -> tuple[str, str, str, int]:
    return (key.host, key.owner.casefold(), key.repo.casefold(), number)


def _kept(store_: dict, slot: tuple) -> dict[str, Any] | None:
    entry = store_.get(slot)
    if entry and time.time() - entry["at"] >= RETRY_SECS:
        store_.pop(slot, None)
        return None
    return entry


def _target(body: dict[str, Any]) -> tuple[provider.RepoKey, int]:
    """The repository and issue number of *body*, checked as ``/labels/apply`` does."""
    key = routes._key_from_body(body)
    if not key.owner or not key.repo:
        raise SetupError(400, "bad_request", "owner and repo are required")
    number = body.get("number")
    # bool is a subclass of int: JSON `true` would otherwise read as issue 1.
    if isinstance(number, bool) or not isinstance(number, int) or not 0 < number <= routes.MAX_ITEM_NUMBER:
        raise SetupError(400, "bad_request", "number must be a positive integer")
    if not routes._connected(key):
        raise SetupError(404, "repo_not_connected", f"{key.slug} is not connected")
    if identity.operator_not_carried(key.host or None):
        raise SetupError(409, "credential_not_carried",
                         "your own access token is not on this gateway" + ee_creds.NOT_CARRIED_HINT)
    with identity.acting_as(identity.OPERATOR):
        _refuse_an_app_account(key)
        can_write = routes._repo_can_write(key)
    if can_write is not True:
        raise SetupError(403, "repo_read_only", f"your account cannot edit issues of {key.slug}")
    return key, number


def _refuse_an_app_account(key: provider.RepoKey) -> None:
    """With no credential of the person's on this forge, "as the person" is this
    computer's own command-line sign-in. Where that is one of the app's accounts,
    the answer would not wake the crew and the tier would not be a person's: refuse.
    The app's logins are the ones the merger and the access check recorded; with
    none recorded, or a sign-in that cannot be read, the action goes on as before."""
    if identity.credential_for(key.host, identity.OPERATOR):
        return
    own = (ee_merger.past_logins() or {}).get(key.host) or []
    if not own:
        return
    try:
        login = provider.client_for(key).get_current_login(**provider.call_kwargs(key))
    except ProviderCliError:
        return
    if str(login or "").casefold() in own:
        raise SetupError(409, "operator_is_app_account",
                         f"this computer is signed in to {key.host} as {login}, one of the app's own accounts; "
                         "connect your own account first")


def _forge_error(exc: ProviderCliError, what: str) -> SetupError:
    status = 403 if isinstance(exc, ProviderPermissionError) else 502
    return SetupError(status, "forge_error", f"{what}: {str(exc)[:300]}")


def _names(labels: Any) -> dict[str, str]:
    """casefolded name -> name, for a list of label objects or names."""
    out: dict[str, str] = {}
    for label in labels or []:
        name = label.get("name") if isinstance(label, dict) else label
        if isinstance(name, str) and name:
            out[name.casefold()] = name
    return out


def _read_issue(key: provider.RepoKey, number: int) -> dict[str, Any]:
    try:
        return provider.client_for(key).get_issue_detail(key.owner, key.repo, number, **provider.call_kwargs(key))
    except ProviderCliError as exc:
        raise _forge_error(exc, f"could not read #{number}") from None


def _change_labels(key: provider.RepoKey, number: int, add: list[str], remove: list[str]) -> list[dict]:
    """One label change through the code of ``/labels/apply`` (issue lock, cache patch)."""
    labels = routes._apply_label_change(key, number, add, remove)
    if labels is None:  # GitHub: the label was already gone and the re-read failed
        labels = routes._reread_labels_and_patch(key, number)
    return labels


def _needs_human_label(key: provider.RepoKey) -> tuple[str, dict[str, Any]]:
    settings = crew_store.read_settings(key.owner, key.repo, routes._scope(key))
    return str(settings.get("needs_human_label") or "").strip(), settings


def _remove_label(key: provider.RepoKey, number: int, on_issue: str) -> list[dict] | None:
    """Remove the needs-human label by the spelling the issue carries. The issue's
    labels after it, or ``None`` when the removal failed or left the label on; the
    caller reports the half that is done. Never raises: the first half is on the forge."""
    try:
        labels = _change_labels(key, number, [], [on_issue])
    except Exception as exc:  # noqa: BLE001 - a credential or lock failure is the same half-done state
        text = str(exc)[:300] if isinstance(exc, ProviderCliError) else type(exc).__name__
        logger.warning("issue-radar-ee: label not removed from %s#%s: %s", key.slug, number, text)
        return None
    return None if on_issue.casefold() in _names(labels) else labels


def _my_login(key: provider.RepoKey) -> str:
    """The login the forge calls here run under, casefolded; ``""`` when it cannot be read."""
    try:
        login = provider.client_for(key).get_current_login(**provider.call_kwargs(key))
    except ProviderCliError:
        return ""
    return str(login or "").strip().casefold()


def _timeline(key: provider.RepoKey, number: int) -> list[dict] | None:
    """The issue's comments and label events from the forge, or ``None`` when the read failed."""
    try:
        rows = provider.client_for(key).list_issue_timeline(key.owner, key.repo, number, **provider.call_kwargs(key))
    except ProviderCliError as exc:
        logger.warning("issue-radar-ee: timeline of %s#%s not read: %s", key.slug, number, type(exc).__name__)
        return None
    return [r for r in rows or [] if isinstance(r, dict)]


def _plain(text: str, gitlab: bool) -> str:
    lines = text.replace("\r\n", "\n").split("\n")
    if gitlab:
        # GitLab takes quick-action lines ("/assign me") out of a note before it
        # keeps it, so there they are not compared: an answer with one would
        # otherwise never be found again.
        lines = [line for line in lines if not line.startswith("/")]
    return "\n".join(lines).strip()


def _label_of(row: dict) -> str:
    label = row.get("label")
    name = label.get("name") if isinstance(label, dict) else None
    return name.casefold() if isinstance(name, str) else ""


def _my_comments(key: provider.RepoKey, number: int, text: str, label: str, waiting: bool,
                 comment_id: int | None = None) -> tuple[list[Any], set[str]] | None:
    """``(ids, seen)``: the ids of the comments on this issue that are this answer
    already, oldest first, and the ids of all its comments. A comment is this
    answer when the person's own login wrote it, it has *text*, and it is not older
    than the last time the needs-human label was put on (an answer to an earlier
    question is not this one). With *comment_id*, only that comment.

    ``None`` when the forge did not say. That is also so when a comment with these
    words is found without *comment_id* on an issue that waits (*waiting*) and the
    forge shows no event that put the label on: GitLab hides a failed read of the
    label events, and then an earlier question cannot be told from this one."""
    me, rows = _my_login(key), _timeline(key, number)
    if not me or rows is None:
        return None
    wanted = _plain(text, key.provider == "gitlab")
    found: list[Any] = []
    seen: set[str] = set()
    asked = False
    for row in rows:  # oldest first
        if row.get("kind") == "labeled" and label and _label_of(row) == label.casefold():
            found, asked = [], True
        elif row.get("kind") == "comment":
            seen.add(str(row.get("id")))
            if (wanted and str(row.get("actor") or "").casefold() == me
                    and (comment_id is None or str(row.get("id")) == str(comment_id))
                    and isinstance(row.get("body"), str) and _plain(row["body"], key.provider == "gitlab") == wanted):
                found.append(row.get("id"))
    if found and comment_id is None and waiting and not asked:
        return None
    return found, seen


def _not_checked(number: int) -> SetupError:
    return SetupError(502, "comment_not_checked",
                      f"the code host did not say whether your answer is on #{number}; "
                      "nothing was posted and the label was not touched")


def _my_tier(key: provider.RepoKey, number: int, tier: str, label: str) -> str | None:
    """What the forge's label events say of the label *tier* on this issue:

    ``"kept"``    the person's own login put it on last, and the needs-human label
                  was not put on again after that: this action, half-done;
    ``"landed"``  the same, and the person then took the needs-human label off: done;
    ``"other"``   anything else (a crew's tier, or the issue was asked about again);
    ``None``      the forge did not say (also: no event at all for a label the issue
                  carries, as on a GitLab that serves none).
    """
    me, rows = _my_login(key), _timeline(key, number)
    if not me or rows is None:
        return None
    state = None
    for row in rows:  # oldest first
        kind, name, mine = row.get("kind"), _label_of(row), str(row.get("actor") or "").casefold() == me
        if kind == "labeled" and name == tier.casefold():
            state = "kept" if mine else "other"
        elif label and name == label.casefold() and state in ("kept", "landed"):
            if kind == "labeled":
                state = "other"
            elif kind == "unlabeled":
                state = "landed" if mine else "other"
    return state


# --------------------------------------------------------------- answer


def answer(body: dict[str, Any]) -> dict[str, Any]:
    key, number = _target(body)
    text = body.get("body")
    text = text.strip() if isinstance(text, str) else ""
    if not text:
        raise SetupError(400, "body_required", "write your answer first")
    if len(text) > _PR_BODY_MAX_CHARS:
        raise SetupError(400, "bad_request", f"the answer is longer than {_PR_BODY_MAX_CHARS} characters")
    release = body.get("release")
    if not isinstance(release, bool):
        raise SetupError(400, "bad_request", "release must be true or false")
    comment_id = body.get("comment_id")
    if comment_id is not None and (
            isinstance(comment_id, bool) or not isinstance(comment_id, int) or not 0 < comment_id < 2**63):
        raise SetupError(400, "bad_request", "comment_id must be a positive integer")
    if comment_id is not None and not release:
        raise SetupError(400, "bad_request", "comment_id finishes an answer: release must be true")
    label, _settings = _needs_human_label(key)
    slot = _slot(key, number)
    sha = hashlib.sha256(text.encode()).hexdigest()
    with _locks.setdefault(slot, threading.Lock()), identity.acting_as(identity.OPERATOR):
        issue = _read_issue(key, number)
        on_issue = _names(issue.get("labels")).get(label.casefold()) if label else None
        if comment_id is not None:
            return _finish_answer(key, number, comment_id, text, issue, on_issue, label)
        kept = _kept(_posted, slot)
        if kept and kept["sha"] != sha:
            kept = None  # another text is another answer
        if not on_issue:
            _posted.pop(slot, None)
            if kept and release:  # the removal that was reported as failed did land
                return {"comment_id": kept["comment_id"], "url": kept["url"], "released": True}
            raise SetupError(409, "not_waiting", f"#{number} no longer waits for an answer")
        already = False
        if release:
            # The forge says whether this answer is on the issue: it is never posted
            # twice, whatever this process remembers (nothing after a restart).
            there = _my_comments(key, number, text, label, True)
            if there is None:
                raise _not_checked(number)
            ids, seen = there
            if ids:
                already, comment = True, {"comment_id": ids[-1], "url": issue.get("url") or None}
            elif kept and str(kept["comment_id"]) not in seen:
                # Posted by this process a moment ago and not in the forge's list
                # yet. Once the list has it, the list alone decides (a new question).
                already, comment = True, kept
        if not already:
            try:
                posted = provider.client_for(key).add_issue_comment(
                    key.owner, key.repo, number, text, **provider.call_kwargs(key))
            except ProviderCliError as exc:
                raise _forge_error(exc, "the answer may not have been posted") from None
            crew_routes._drop_issue_detail_cache(key.owner, key.repo, number, routes._scope(key))
            # GitLab gives a note no address of its own: link the issue then.
            comment = {"comment_id": posted.get("id"), "url": posted.get("url") or issue.get("url") or None}
        if release:
            _posted[slot] = {**comment, "sha": sha, "at": time.time()}
            if _remove_label(key, number, on_issue) is None:
                routes._audit("needs_you_answer", f"{key.slug}#{number}", "failure", error="label kept")
                raise SetupError(
                    502, "comment_posted_label_kept",
                    f"your answer is posted, but the label \"{on_issue}\" could not be removed; "
                    "send it again to remove the label: it is not posted a second time",
                    extra={"comment_id": comment["comment_id"], "url": comment["url"],
                           **({"already_posted": True} if already else {})},
                )
            _posted.pop(slot, None)
    routes._audit("needs_you_answer", f"{key.slug}#{number}", "ok")
    return {"comment_id": comment["comment_id"], "url": comment["url"], "released": release,
            **({"already_posted": True} if already else {})}


def _finish_answer(key: provider.RepoKey, number: int, comment_id: int, text: str,
                   issue: dict[str, Any], on_issue: str | None, label: str) -> dict[str, Any]:
    """The second half of an answer whose comment is posted: remove the label.
    Posts nothing, whatever the forge says of *comment_id*. Runs under the issue's
    lock, as the person."""
    mine = _my_comments(key, number, text, label, bool(on_issue), comment_id)
    if mine is None:
        raise _not_checked(number)
    if not mine[0]:
        raise SetupError(409, "comment_not_matched",
                         f"#{number} has no comment {comment_id} of yours with this text; "
                         "nothing was posted and the label was not touched")
    _posted.pop(_slot(key, number), None)
    url = issue.get("url") or None
    if on_issue and _remove_label(key, number, on_issue) is None:
        routes._audit("needs_you_answer", f"{key.slug}#{number}", "failure", error="label kept")
        raise SetupError(
            502, "comment_posted_label_kept",
            f"your answer is posted, but the label \"{on_issue}\" could not be removed; "
            "send it again to remove the label: it is not posted a second time",
            extra={"comment_id": comment_id, "url": url, "already_posted": True},
        )
    routes._audit("needs_you_answer", f"{key.slug}#{number}", "ok")
    return {"comment_id": comment_id, "url": url, "released": True, "already_posted": True}


# ----------------------------------------------------------------- tier


def _repo_labels(key: provider.RepoKey) -> list[dict]:
    """The repository's labels, from the cache first, as ``/labels/apply`` reads them."""
    scope = routes._scope(key)
    cached = store.read_labels_cache(key.owner, key.repo, scope)
    if cached is not None:
        return cached
    client, pkw = provider.client_for(key), provider.call_kwargs(key)
    return store.refresh_labels_cache(
        key.owner, key.repo, lambda: client.list_repo_labels(key.owner, key.repo, **pkw), root=scope)


def set_tier(body: dict[str, Any]) -> dict[str, Any]:
    key, number = _target(body)
    tier = body.get("tier")
    tier = tier.strip() if isinstance(tier, str) else ""
    label, _settings = _needs_human_label(key)
    in_force = ee_needs_you.tiers_for(key)  # factory.yml, else the tiers setting, else the defaults
    tiers = _names([*in_force["auto"], *in_force["design"]])
    slot = _slot(key, number)
    with _locks.setdefault(slot, threading.Lock()), identity.acting_as(identity.OPERATOR):
        try:
            on_repo = _names(_repo_labels(key))
        except ProviderCliError as exc:
            raise _forge_error(exc, "could not read the repository's labels") from None
        # Only a tier label the repository already has: nothing here creates a label.
        if not tier or tier.casefold() not in tiers or tier.casefold() not in on_repo:
            raise SetupError(400, "not_a_tier", f"{tier or 'that'} is not a tier label of {key.slug}")
        tier = on_repo[tier.casefold()]
        issue = _read_issue(key, number)
        have = _names(issue.get("labels"))
        on_issue = have.get(label.casefold()) if label else None
        current = [name for folded, name in have.items() if folded in tiers]
        # Only a tier the person put on, whose label then stayed, is finished here.
        # The same tier from anyone else (a triage crew) is not the person's. This
        # process remembers its own; after a restart the forge's label events say.
        kept = _kept(_tiered, slot)
        resume = False
        if current == [tier]:
            mine = "kept" if kept and kept["tier"] == tier else _my_tier(key, number, tier, label)
            if not on_issue:
                if mine in ("kept", "landed"):  # the removal that was reported as failed did land
                    _tiered.pop(slot, None)
                    return {"labels": issue.get("labels") or []}
            elif mine is None:
                raise SetupError(502, "tier_not_checked",
                                 f"#{number} has the tier {tier}, and the code host did not say who set it; "
                                 "nothing was changed. It still waits for an answer: send one to hand it back")
            else:
                resume = mine == "kept"
        if current and not resume:
            hint = "; it still waits for an answer: send one to hand it back" if on_issue else ""
            raise SetupError(409, "already_tiered", f"#{number} already has the tier {', '.join(current)}{hint}")
        if not resume:
            try:
                labels = _change_labels(key, number, [tier], [])
            except ProviderCliError as exc:
                raise _forge_error(exc, "the tier may not have been set") from None
        if on_issue:  # always so on a resume
            _tiered[slot] = {"tier": tier, "at": time.time()}
            labels = _remove_label(key, number, on_issue)
            if labels is None:
                routes._audit("needs_you_tier", f"{key.slug}#{number}", "failure", error="label kept")
                raise SetupError(502, "tier_set_label_kept",
                                 f"the tier {tier} is set, but the label \"{on_issue}\" could not be removed; "
                                 "send the same request again to remove it",
                                 extra={"tier": tier, "label": on_issue})
            _tiered.pop(slot, None)
    # The issue is labelled now, so a cached label suggestion for it is spent.
    with contextlib.suppress(Exception):
        store.drop_tagging_suggestions(key.owner, key.repo, [number], root=routes._scope(key))
    routes._audit("needs_you_tier", f"{key.slug}#{number}:{tier}", "ok")
    return {"labels": labels}


ROUTES = (
    ("POST", "/needs-you/answer", "needs_you_answer", answer, (), True),
    ("POST", "/needs-you/tier", "needs_you_tier", set_tier, (), True),
)
