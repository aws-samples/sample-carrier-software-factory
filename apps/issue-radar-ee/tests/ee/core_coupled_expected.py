"""The tests of ``tests/core-coupled`` that are expected to fail for this app, and why.

Those files come from upstream unchanged (``tools/upstream-snapshot.sh`` writes them
again at every sync), so the marks are kept here and put on by ``conftest.py``. They
are strict: a marked test that passes fails the run, so a mark that is no longer true
is removed and not carried along. A test that is not listed and fails is a finding.

Two groups:

* ``ANY_CORE``: true on every core, because this is a separate app named
  ``issue-radar-ee`` and the test compares it with upstream's built-in radar.
* ``CORE_WITHOUT_FORK_TARGET``: only on a core whose own radar tools cannot target a
  fork (stock v0.12.1: no ``KIROCREW_ISSUE_RADAR_APP``, no core patch). There the
  tools reach the built-in radar, and this app's crews use ``ee-crew`` instead
  (``docs/modules/core-boundary.md``).

The six tests of ``issue_radar_record_investigation`` are in the second group
since INV-012. Until then they were left failing on purpose: the Investigate
button's prompt named that tool, and on such a core it never reaches this app. The
prompt now names the app's own ``ee-crew investigation`` command
(``ee_investigate``), which works on every core; ``test_ee_investigate.py`` proves
that path. The core's tool is as it was, so its tests still cannot pass there.
"""

from __future__ import annotations

_RENAME = ("the fork's rename changed the app id passed in and not the expected value; "
           "the core function under test is right and the app never calls it")
_TYPES = ("the test counts only homes named kiro_crew*, and this fork's owners import from "
          "kirocrew_ee; the facade lists every such name (type checking only)")
_FACADES = "test_issue_radar_facades.py::test_every_name_served_from_outside_the_family_is_visible_to_type_checkers"
_ROUTES = "test_issue_radar_http_routes_surface.py::"
_CREW = "test_issue_radar_crew_mcp_tools.py::"
_NOT_ADVERTISED = ("this core advertises its radar tools for the built-in app only; "
                   "this app's crews use ee-crew")
_INVESTIGATION = "test_issue_radar_investigation_tool.py::"
_NOT_THE_APPS_WAY = ("this core's issue_radar_record_investigation tool writes to the built-in radar and is "
                     "advertised for it only; the Investigate chat of this app stores its findings through "
                     "`ee-crew investigation` instead (INV-012, test_ee_investigate.py)")
_BUILT_IN_PATH = ("this core's crew tools call the built-in radar's routes; "
                  "this app's crews use ee-crew, which sends no HTTP request")

#: nodeid without its folder -> reason. Expected on every core.
ANY_CORE: dict[str, str] = {
    "test_install_receipt.py::TestReceiptToken::test_exact_hmac_is_deterministic_and_app_scoped": _RENAME,
    "test_install_receipt.py::TestReceiptTransport::test_url_has_only_the_documented_route_and_query": _RENAME,
    f"{_FACADES}[github_client]": _TYPES,
    f"{_FACADES}[crew_runtime]": _TYPES,
    f"{_FACADES}[azure_client]": _TYPES,
    f"{_FACADES}[crew_store]": _TYPES,
    f"{_ROUTES}test_register_routes_builds_the_same_table_in_the_same_order":
        "the app registers its own routes after upstream's 61, and wraps POST /pull/review",
    f"{_ROUTES}test_the_package_and_the_manifest_reach_the_facade_registrar":
        "the core's built-in radar and this app are two packages, each with its own registrar",
    f"{_ROUTES}test_the_package_import_loads_every_owner_but_defers_crew_routes":
        "the app registers its own routes after upstream's 61",
}

#: Expected only on a core whose radar tools cannot target this app.
CORE_WITHOUT_FORK_TARGET: dict[str, str] = {
    f"{_CREW}TestGatewayPathsAreReachableWithTheInternalSecret::test_both_crew_routes_are_mixed_internal_paths":
        _BUILT_IN_PATH,
    f"{_CREW}TestGatewayPathsAreReachableWithTheInternalSecret::test_the_paths_the_tools_call_are_the_paths_allowlisted":
        _BUILT_IN_PATH,
    f"{_CREW}TestMiddlewareDecision::test_both_tool_calls_are_granted":
        "this core refuses the internal secret on this app's crew routes (403); nothing in the app "
        "calls them that way here: ee-crew sends no HTTP request",
    f"{_CREW}TestMiddlewareDecision::test_the_crew_sibling_routes_are_not_reachable_with_the_secret":
        "refused here too, by the core before the app and so under the code 'forbidden'",
    # #455: v0.13's rewritten tests read the tools from the app's own declaration and run
    # ``agent_tools`` in-process, so the registration, read and identity tests pass on the
    # CORE release; their marks were removed (a strict mark that passes fails the run).
    **{f"{_CREW}TestToolRegistration::{name}": _NOT_ADVERTISED for name in (
        "test_the_skip_scope_vocabulary_is_advertised_and_mirrors_the_store",
    )},
    **{f"{_INVESTIGATION}{name}": _NOT_THE_APPS_WAY for name in (
        "TestGatewayPathIsReachableWithTheInternalSecret::test_record_path_is_a_mixed_internal_path",
        "TestMiddlewareDecision::test_the_tools_call_is_granted",
        "TestToolBody::test_targets_the_record_route",
    )},
    "test_mcp_core_more_coverage.py::TestIssueRadarRecordInvestigation::"
    "test_identity_fields_are_sent_explicitly_with_defaults": _NOT_THE_APPS_WAY,
}


def core_targets_this_app() -> bool:
    """Whether the core's own radar tools reach this app (the development core with
    ``KIROCREW_ISSUE_RADAR_APP=issue-radar-ee``) and not the built-in radar."""
    from kiro_crew import mcp_core

    return getattr(mcp_core, "_CREW_READ_PATH", "") == "/api/apps/issue-radar-ee/crew"


def reason_for(nodeid: str) -> str | None:
    """The reason test *nodeid* is expected to fail on this core, or ``None``."""
    key = nodeid.split("@")[0].rsplit("/", 1)[-1]  # no folder, no xdist group
    if key in ANY_CORE:
        return ANY_CORE[key]
    if key in CORE_WITHOUT_FORK_TARGET and not core_targets_this_app():
        return CORE_WITHOUT_FORK_TARGET[key]
    return None
