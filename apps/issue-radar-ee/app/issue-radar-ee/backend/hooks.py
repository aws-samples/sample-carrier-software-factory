"""Lifecycle bridge: run the fork's aiohttp on_startup / on_cleanup hooks."""

from __future__ import annotations

from pathlib import Path

from . import _vendor, routes  # noqa: F401 - _vendor: vendor/ on sys.path first


async def on_startup(ctx) -> None:
    app = ctx.http_app
    if app is None:
        ctx.logger.warning("issue-radar-ee: no http_app on the context; watcher not started")
        return
    from kirocrew_ee.issue_radar.backend import ee_design

    # Before anything below can fail: the gateway's own application, whose state says
    # which chats are open ("one chat per design"). The routes are already served when
    # this hook runs, and stay served when it fails; without this they would answer on
    # "cannot say". It is not taken back at shutdown, for the same reason.
    ee_design.attach(app)
    from kirocrew_ee.issue_radar.backend import ee_creds, identity
    from kirocrew_ee.issue_radar.backend.store import APP_NAME, app_data_dir

    # Then: this gateway's own EE home (shims, secrets, caches, step checkouts),
    # so a second gateway of the same OS user never shares them (T19).
    home = ee_creds.pin_home(app_data_dir(APP_NAME))
    ctx.logger.info("issue-radar-ee: EE home %s", home)
    identity.migrate_identities()  # identities.json -> roles.json, once (#6)
    from kirocrew_ee.issue_radar.backend import ee_repo_state

    ee_repo_state.migrate_empty_humans()  # humans: [] from an earlier apply -> no key, once
    from kirocrew_ee.issue_radar.backend import ee_gateway

    ee_gateway.migrate_role_switches()  # #568: gateway-wide triager/merger switches -> per repository, once
    from kirocrew_ee.issue_radar.backend import ee_shim

    # glab/gh/git shims first on PATH before any crew session starts (#6, #40)
    ee_shim.startup(Path(__file__).resolve().parents[1], ctx.logger)
    for hook in getattr(routes, "_STARTUP", []):
        await hook(app)
    from kirocrew_ee.issue_radar.backend import ee_steps

    await ee_steps.start(app)  # steps (#26); also runs the old merger sweep
    from kirocrew_ee.issue_radar.backend import core_compat, ee_crew_inbox

    # On every core: an Investigate chat stores its findings through
    # `ee-crew investigation` (INV-012). Crews' folders are served only where
    # there is no app_request (a stock release, a desktop package; T20).
    try:
        await ee_crew_inbox.start(app, getattr(routes, "_AGENT_HANDLERS", {}),
                                  crews=not core_compat.has_agent_routes())
    except Exception:  # noqa: BLE001 - without agent routes GET /setup/check reports crew_channel_missing;
        # with them nothing reports it: an Investigate chat is then told "not stored" (see the log line)
        ctx.logger.exception("issue-radar-ee: the ee-crew inbox did not start")
    from kirocrew_ee.issue_radar.backend import ee_design_cmd

    try:
        await ee_design_cmd.start()  # the design chat's ee-design command (#49)
    except Exception:  # noqa: BLE001 - a design chat then cannot publish; nothing else depends on it
        ctx.logger.exception("issue-radar-ee: the ee-design inbox did not start")
    from kirocrew_ee.issue_radar.backend import ee_owner_cmd

    try:
        await ee_owner_cmd.start()  # ee-owner: an agent asks, the owner approves (#139)
    except Exception:  # noqa: BLE001 - agents then cannot ask the owner; nothing else depends on it
        ctx.logger.exception("issue-radar-ee: the ee-owner inbox did not start")
    from kirocrew_ee.issue_radar.backend import ee_door

    try:
        await ee_door.start()  # ee-gateway: a factory chat reads its gateway (#285)
    except Exception:  # noqa: BLE001 - the door then answers nothing; the Setup page still works
        ctx.logger.exception("issue-radar-ee: the ee-gateway inbox did not start")
    ctx.logger.info("issue-radar-ee: %d startup hook(s) ran", len(getattr(routes, "_STARTUP", [])))


async def on_shutdown(ctx) -> None:
    app = ctx.http_app
    if app is None:
        return
    from kirocrew_ee.issue_radar.backend import ee_crew_inbox, ee_steps

    await ee_crew_inbox.stop()
    from kirocrew_ee.issue_radar.backend import ee_design_cmd

    await ee_design_cmd.stop()
    from kirocrew_ee.issue_radar.backend import ee_owner_cmd

    await ee_owner_cmd.stop()
    from kirocrew_ee.issue_radar.backend import ee_door

    await ee_door.stop()
    await ee_steps.stop(app)
    for hook in getattr(routes, "_CLEANUP", []):
        try:
            await hook(app)
        except Exception:  # noqa: BLE001
            ctx.logger.debug("issue-radar-ee cleanup hook failed", exc_info=True)
