"""The Investigate chat stores its findings in this app, on every core (INV-012).

"Investigate" on an issue opens an ordinary chat. The chat holds no dashboard
credential, so it cannot call ``PUT /investigation`` itself. Upstream's prompt
told it to use the core's ``issue_radar_record_investigation`` tool; on a stock
release that tool belongs to the built-in radar and never reaches this app. So
the chat runs the app's own command, as crews do:

    ee-crew investigation   (the JSON on stdin)

``ee-crew`` outside a crew's folder writes the request into the ``chat`` folder
of the crew inbox (``ee_crew_inbox``), and the gateway answers it here.

What a request may do, whoever sends it:

* It is tied to ONE item by a ticket (owner and repository exactly as the page
  sent them). The page makes a random ticket when the
  person presses Investigate, puts it into the chat's prompt, and sends it with
  the owner's own ``PUT /investigation`` that links the session
  (:func:`noting_ticket`; only a request that passed the owner check is noted).
  A request is accepted only for the item whose newest ticket it carries. A chat
  therefore cannot write findings for another issue, and "Start over" (a new
  ticket) ends what the earlier chat may write.
* It writes the findings and the status of that item's investigation record in
  a connected repository, through the route's own handler and store. Nothing
  else: not the session link, no other record. Texts are bounded.
  ``suggested_labels`` are stored as suggestions; nothing is applied anywhere.
* It reaches no code host, no credential, no gate and no setting.

Known limit: the ticket is noted after the page's own write, so two Investigate
clicks on one issue at the same moment can leave the record linked to one chat
and the ticket with the other; the chat without it is told "not stored".

What the ticket is not: a secret from other processes of the same OS user. It is
in the chat's transcript, and the inbox and the ticket file are in the app's
data folder, which such a process can write. That is the boundary every local
record of the app has (``docs/modules/core-boundary.md``). The ticket binds a
chat to its issue; it does not authenticate a process.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import re
import threading
import time
from functools import wraps
from pathlib import Path
from typing import Any

from . import ee_creds

logger = logging.getLogger("kirocrew.app.issue-radar-ee.investigate")

ROUTE = ("PUT", "/investigation")
TICKET_RE = re.compile(r"^[0-9a-f]{32}$")
#: Tickets kept; the oldest go first.
KEPT = 500
#: The fields of the findings, with the most characters each may have.
TEXTS = {"verdict": 500, "root_cause": 20_000, "next_action": 5_000, "summary": 20_000}
MAX_LABELS, MAX_LABEL = 20, 100
#: What a chat may set the status to (never ``archived``: that is the person's).
STATUSES = ("resolved", "investigating")
IDENTITY = ("owner", "repo", "provider", "host", "number", "kind")
FIELDS = frozenset((*IDENTITY, "ticket", "status", "suggested_labels", *TEXTS))
NOT_STORED = "The findings were NOT stored."
_LOCK = threading.Lock()


def _path() -> Path:
    return ee_creds.ee_home() / "investigation-tickets.json"


def _read() -> dict[str, dict[str, str]]:
    try:
        doc = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    rows = doc.get("tickets") if isinstance(doc, dict) else None
    return {k: v for k, v in rows.items() if isinstance(v, dict) and isinstance(v.get("sha256"), str)} \
        if isinstance(rows, dict) else {}


def _digest(ticket: str) -> str:
    return hashlib.sha256(ticket.encode("ascii")).hexdigest()


def item_id(body: Any) -> str | None:
    """The item a body names, as the route reads it (provider, host, owner,
    repository, kind, number), or ``None`` when it names none."""
    from . import routes
    from .http_routes.investigation import _item_kind

    if not isinstance(body, dict):
        return None
    key, number, kind = routes._key_from_body(body), body.get("number"), _item_kind(body.get("kind"))
    if not key.owner or not key.repo or kind is None:
        return None
    if isinstance(number, bool) or not isinstance(number, int) or not 0 < number <= routes.MAX_ITEM_NUMBER:
        return None
    # Exactly as sent: the record is stored under these very names, so a ticket
    # for acme/widget is no ticket for ACME/Widget (a folder the page never reads).
    return "|".join((key.provider, key.host, key.owner, key.repo, kind, str(number)))


def remember(item: str, ticket: str) -> None:
    """*ticket* is now the one ticket of *item*; only its hash is kept."""
    with _LOCK:
        rows = _read()
        rows.pop(item, None)
        rows[item] = {"sha256": _digest(ticket), "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        rows = dict(list(rows.items())[-KEPT:])
        ee_creds._write_private(_path(), json.dumps({"version": 1, "tickets": rows}, indent=2) + "\n")


def holds(item: str, ticket: Any) -> bool:
    row = _read().get(item)
    return bool(row and isinstance(ticket, str) and TICKET_RE.match(ticket)
                and hmac.compare_digest(row["sha256"], _digest(ticket)))


def noting_ticket(handler):
    """Wrap ``PUT /investigation``: when the OWNER's own request (the page) carries
    a ``ticket`` and went through, keep it for that item. A request of an agent,
    a crew or the inbox never sets one. The handler's answer is returned unchanged."""

    @wraps(handler)
    async def wrapped(request: Any) -> Any:
        response = await handler(request)
        try:
            if (response.status == 200 and request.get("internal_auth") is not True
                    and not request.get("kirocrew_agent_session")):
                body = await request.json()  # the handler read it already; aiohttp keeps the bytes
                ticket = body.get("ticket") if isinstance(body, dict) else None
                item = item_id(body)
                if item and isinstance(ticket, str) and TICKET_RE.match(ticket):
                    await asyncio.to_thread(remember, item, ticket)
        except Exception:  # noqa: BLE001 - the record stands; this chat then cannot store its findings
            logger.warning("issue-radar-ee: could not note an investigation's ticket", exc_info=True)
        return response

    return wrapped


def _refuse(status: int, code: str, message: str) -> tuple[int, dict[str, str]]:
    return status, {"error": f"{message} {NOT_STORED}", "code": code}


def _findings(body: dict[str, Any]) -> dict[str, Any] | str:
    """The findings of *body*, or what is wrong with them."""
    out: dict[str, Any] = {}
    for name, most in TEXTS.items():
        if name not in body:
            continue
        value = body[name]
        if not isinstance(value, str):
            return f"'{name}' must be text."
        if len(value) > most:
            return f"'{name}' has {len(value)} characters; at most {most} are stored. Shorten it and send it again."
        out[name] = value
    if "suggested_labels" in body:
        labels = body["suggested_labels"]
        if (not isinstance(labels, list) or len(labels) > MAX_LABELS
                or not all(isinstance(x, str) and len(x) <= MAX_LABEL for x in labels)):
            return f"'suggested_labels' must be a list of at most {MAX_LABELS} names of at most {MAX_LABEL} characters."
        out["suggested_labels"] = labels
    if not any(v.strip() if isinstance(v, str) else any(x.strip() for x in v) for v in out.values()):
        return "There are no findings in the request (verdict, root_cause, suggested_labels, next_action, summary)."
    return out


async def record(app: Any, handler: Any, body: Any) -> tuple[int, Any]:
    """Store the findings an Investigate chat sent: ``(status, answer)``. *handler*
    is the app's own ``PUT /investigation`` handler; *body* is already scrubbed."""
    from . import ee_crew_inbox

    if not isinstance(body, dict):
        return _refuse(400, "bad_request", "The request must be a JSON object.")
    unknown = sorted(set(body) - FIELDS)
    if unknown:
        return _refuse(400, "bad_request", f"Unknown field(s): {', '.join(map(str, unknown))[:200]}.")
    item = item_id(body)
    if item is None:
        return _refuse(400, "bad_request", "owner, repo, number (and provider, host, kind) do not name an item.")
    if not await asyncio.to_thread(holds, item, body.get("ticket")):
        return _refuse(403, "ticket_refused",
                       "The ticket is not the one of an investigation the person started for this item from the "
                       "page (a newer investigation of the item replaces it).")
    status = body.get("status", "resolved")
    if status not in STATUSES:
        return _refuse(400, "bad_request", f"'status' must be one of: {', '.join(STATUSES)}.")
    findings = _findings(body)
    if isinstance(findings, str):
        return _refuse(400, "bad_request", findings)
    patch = {**{k: body[k] for k in IDENTITY if k in body}, "status": status, "findings": findings}
    code, answer = await ee_crew_inbox._dispatch(app, handler, *ROUTE, "", patch)
    if code != 200 or not isinstance(answer, dict):
        text = answer.get("error") if isinstance(answer, dict) else None
        return _refuse(code if code >= 400 else 500, "not_stored", str(text or "The app did not store the record.")[:500])
    saved = answer.get("investigation") if isinstance(answer.get("investigation"), dict) else {}
    return 200, {"stored": True, "number": answer.get("number"), "kind": answer.get("kind"),
                 "status": saved.get("status"), "findings": saved.get("findings")}
