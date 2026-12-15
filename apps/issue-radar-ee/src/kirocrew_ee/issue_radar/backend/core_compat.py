"""Core functions the app calls that the oldest supported Kiro Crew core lacks.

The app runs on the development core (the KiroCrew#17015 branch, close to upstream
``main``) and on the stock release named in ``CORE`` (``v0.14.0``, #587). That release
(with the other tags of its commit, ``core-patches/core-versions``) is the oldest
supported core (#468): the crews' code imports ``kiro_crew.apps.worker_auto_approve``,
which no ``v0.12`` core has, so ``install.sh --any-core`` no longer gets this build
running on one. The ``v0.12.0`` fallbacks below are kept until a change of their own
removes them. ``v0.14.0`` has everything here but app agent routes. Each
helper here uses the core's own function when the core has it, and otherwise does
the same work with what the older core does have. Callers import from here, never
from the core module directly.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger("kirocrew.app.issue-radar-ee.core_compat")


def cards_off_for_good() -> bool:
    """True while this gateway runs under the grant declared in its config
    (``agent.dangerously_skip_permissions``, which ``install.sh factory`` sets, #304): no
    chat of it shows an approval card. The core ends that grant on any chat-mode change
    but ``yolo`` (``slot_approval.apply_approval_mode``), a slot's ``trust`` included, so a
    caller that would set one chat to Trust leaves it alone then (#335). False when the core
    cannot tell. Never raises."""
    try:
        from kiro_crew.safety_override import safety_override

        return bool(safety_override().is_declared)
    except Exception:
        return False


def revoke_slot_trust(state: Any, slot: Any) -> None:
    """Clear *slot*'s trust, its session siblings' trust and the cached approval policy.

    Same contract as ``kiro_crew.dashboard.chat_utils_slots.revoke_slot_trust``
    (upstream main; missing in v0.12.0): the spawn gate and child tool approval read
    the session's ``approval_policy``, not the slot flag, so clearing only the flag
    would leave the crew's sub-agents auto-approving. Never raises.
    """
    try:
        from kiro_crew.dashboard.chat_utils_slots import revoke_slot_trust as core_revoke
    except ImportError:
        core_revoke = None
    if core_revoke is not None:
        core_revoke(state, slot)
        return
    _revoke_slot_trust_fallback(state, slot)


def _revoke_slot_trust_fallback(state: Any, slot: Any) -> None:
    # The flag first: whatever fails below, this slot no longer counts as trusted.
    slot._trust = False
    try:
        from kiro_crew.dashboard.chat_utils_slots import effective_session_key

        key = effective_session_key(slot)
        for sibling in list((getattr(state, "_slots", None) or {}).values()):
            if sibling is not slot and effective_session_key(sibling) == key:
                sibling._trust = False
        sessions = getattr(state, "sessions", None)
        if sessions is not None:
            # "" even under yolo: both readers check yolo live.
            sessions.set_approval_policy(key, "")
    except Exception:
        # Loud on purpose: a policy left at "auto" means sub-agents keep
        # auto-approving after the crew was stopped.
        logger.error(
            "could not clear the shared trust or cached approval policy for %s;"
            " sub-agents of this session may still auto-approve until it restarts",
            getattr(slot, "key", "?"),
            exc_info=True,
        )


def has_agent_routes() -> bool:
    """Whether the core lets an app declare agent routes (KiroCrew#17015).

    With them a crew reaches the app through the core's ``app_request`` tool. A
    stock release without them (``v0.12.0``, also every desktop package, whose core
    is signed and cannot be patched) gets the ``ee-crew`` command instead
    (``ee_crew_inbox``).
    """
    import dataclasses

    try:
        from kiro_crew.apps.manifest import AppManifest
    except ImportError:
        return False
    return "agentRoutes" in {f.name for f in dataclasses.fields(AppManifest)}


def crew_turn_no_permit_meta() -> dict[str, object] | None:
    """Row ``meta`` that lets the dashboard localize the "no permit" card.

    ``None`` on a core without the notice (v0.12.0): the card is then shown with
    its English text, which is what that core's dashboard can render anyway.
    """
    try:
        from kiro_crew.dashboard.gateway_notice import (
            GATEWAY_NOTICE_CREW_TURN_NO_PERMIT,
            gateway_notice_meta,
        )
    except ImportError:
        return None
    return gateway_notice_meta(GATEWAY_NOTICE_CREW_TURN_NO_PERMIT)


def _core_stop_slot_turn() -> Any:
    try:
        from kiro_crew.dashboard.chat_api.turn_stop import stop_slot_turn as core_stop
    except ImportError:
        return None
    return core_stop


def has_stop_slot_turn() -> bool:
    """Whether the core can end a slot's running turn (Hard stop, #166)."""
    return _core_stop_slot_turn() is not None


async def stop_slot_turn(state: Any, slot: Any, *, source: str, escalate: bool = True) -> dict[str, Any] | None:
    """The chat's Stop button for *slot*: a cooperative cancel first; a call while the
    slot's ``_stop_state`` is ``"soft_pending"`` kills at once. ``None`` on a core
    without ``kiro_crew.dashboard.chat_api.turn_stop.stop_slot_turn``."""
    core_stop = _core_stop_slot_turn()
    if core_stop is None:
        return None
    return await core_stop(state, slot, source=source, escalate=escalate)


async def cancel_subagents(state: Any, slot: Any) -> None:
    """Cancel the sub-agents *slot*'s session started (``state.subagents``). Never raises."""
    manager = getattr(state, "subagents", None)
    cancel = getattr(manager, "cancel_for_parent", None)
    if cancel is None:
        return
    try:
        from kiro_crew.dashboard.chat_utils_slots import effective_session_key

        await cancel(effective_session_key(slot))
    except Exception:
        logger.warning("could not cancel the sub-agents of %s", getattr(slot, "key", "?"), exc_info=True)
