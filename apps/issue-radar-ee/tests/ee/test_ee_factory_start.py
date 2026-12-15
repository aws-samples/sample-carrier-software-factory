"""EE (#80, step 15): ``POST /factory/start``, the first message of the chat that
"New product on the factory" opens. Through the setup routes' own app (``gw``)."""
from __future__ import annotations

from kirocrew_ee.issue_radar.backend import ee_factory_start

from .test_ee_config import run
from .test_ee_setup_routes import gw  # noqa: F401 - gw is a fixture


def _tools(tmp_path, monkeypatch, *, with_skill=True):
    tools = tmp_path / "apps" / "issue-radar-ee" / "data" / "package"
    if with_skill:
        skill = tools / "skills" / "kirocrew-factory" / "start.md"
        skill.parent.mkdir(parents=True)
        skill.write_text("# Start a new project\n")
    monkeypatch.setattr(ee_factory_start, "tools_dir", lambda: tools)
    return tools


def test_the_first_message_names_the_tools_and_the_start_mode(gw, tmp_path, monkeypatch):
    tools = _tools(tmp_path, monkeypatch)

    async def flow(call):
        return await call("POST", "/factory/start", {})

    out = run(flow)
    assert out["tools"] == str(tools)
    assert out["skill"] == str(tools / "skills" / "kirocrew-factory" / "start.md")
    assert f"`{tools}`" in out["prompt"]
    assert f"Read `{out['skill']}` and follow it from step 1" in out["prompt"]
    assert "opening message" in out["prompt"]


def test_a_gateway_without_the_tools_is_refused_with_what_to_do(gw, tmp_path, monkeypatch):
    _tools(tmp_path, monkeypatch, with_skill=False)

    async def flow(call):
        return await call("POST", "/factory/start", {}, status=409)

    out = run(flow)
    assert out["error"] == "factory_tools_missing"
    assert "install.sh factory" in out["message"]


def test_the_tools_are_the_ones_install_sh_factory_puts_next_to_the_radar(monkeypatch, tmp_path):
    """decision 6: ``<home>/apps/issue-radar-ee/data/package/`` (``install.sh``, ``fy_package_sync``)."""
    from kirocrew_ee.issue_radar.backend import store

    monkeypatch.setattr(store, "app_data_dir", lambda name: tmp_path / "apps" / name / "data")
    assert ee_factory_start.tools_dir() == tmp_path / "apps" / store.APP_NAME / "data" / "package"


def test_the_factory_start_route_is_not_an_agent_route():
    """A crew reaches the app only through ``agentRoutes`` and ``ee-crew``; neither
    names the start route (the setup routes' gate also refuses every agent session)."""
    import json
    from pathlib import Path

    import pytest

    import kirocrew_ee
    from kirocrew_ee.issue_radar.backend import ee_crew_inbox

    paths = {path for _method, path, *_rest in ee_factory_start.ROUTES}
    assert not paths & {path for _method, path in ee_crew_inbox.ROUTES}
    candidate = Path(kirocrew_ee.__file__).resolve().parents[2] / "app" / "issue-radar-ee" / "app.json"
    if not candidate.is_file():
        pytest.skip(f"no app.json at {candidate}")
    agent = set(json.loads(candidate.read_text())["agentRoutes"])
    for method, path, *_rest in ee_factory_start.ROUTES:
        assert f"{method} {path}" not in agent


def test_the_configure_message_names_the_tools_and_asks_for_the_address_first(gw, tmp_path, monkeypatch):
    """#299: "Set the factory up on an existing repository" opens a chat whose first message
    names the tools and the skill's configure mode, and has the agent ask for the address."""
    tools = _tools(tmp_path, monkeypatch, with_skill=False)
    skill = tools / "skills" / "kirocrew-factory" / "configure.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("# Configure\n")

    async def flow(call):
        return await call("POST", "/factory/configure", {})

    out = run(flow)
    assert out["tools"] == str(tools) and out["skill"] == str(skill)
    assert out["prompt"].startswith("Set the factory up on an existing repository.")
    assert f"`{tools}`" in out["prompt"] and f"Read `{skill}` and follow it." in out["prompt"]
    assert "First ask me for the repository's address on the code host, and wait for my answer" in out["prompt"]


def test_configure_on_a_gateway_without_the_tools_is_refused_with_what_to_do(gw, tmp_path, monkeypatch):
    _tools(tmp_path, monkeypatch)  # start.md only: configure.md is what this chat needs

    async def flow(call):
        return await call("POST", "/factory/configure", {}, status=409)

    out = run(flow)
    assert out["error"] == "factory_tools_missing"
    assert "configure.md is missing" in out["message"] and "install.sh factory" in out["message"]


def _both_modes(tools):
    (tools / "skills" / "kirocrew-factory" / "configure.md").write_text("# Configure\n")


def test_factory_says_no_trust_while_the_config_turns_every_card_off(gw, tmp_path, monkeypatch):
    """#335: on a gateway under the declared no-cards grant (#304) the page leaves a new
    chat's mode alone, because the core ends that grant on a chat's Trust."""
    from kirocrew_ee.issue_radar.backend import core_compat

    _both_modes(_tools(tmp_path, monkeypatch))
    monkeypatch.setattr(core_compat, "cards_off_for_good", lambda: True)

    async def flow(call):
        return await call("GET", "/factory")

    assert run(flow) == {"factory": True, "cards_off": True, "trust": False}


def test_factory_asks_for_trust_where_cards_are_on(gw, tmp_path, monkeypatch):
    from kirocrew_ee.issue_radar.backend import core_compat

    _both_modes(_tools(tmp_path, monkeypatch))
    monkeypatch.setattr(core_compat, "cards_off_for_good", lambda: False)

    async def flow(call):
        return await call("GET", "/factory")

    assert run(flow) == {"factory": True, "cards_off": False, "trust": True}


def test_a_gateway_without_both_modes_is_no_factory(gw, tmp_path, monkeypatch):
    """The page offers the two buttons first only where both start modes are."""
    from kirocrew_ee.issue_radar.backend import core_compat

    _tools(tmp_path, monkeypatch)  # start.md only
    monkeypatch.setattr(core_compat, "cards_off_for_good", lambda: False)

    async def flow(call):
        return await call("GET", "/factory")

    assert run(flow)["factory"] is False


def test_cards_off_for_good_reads_the_declared_grant(monkeypatch):
    """The core's own answer: ``safety_override().is_declared``; False when it cannot tell.
    The core's module itself stays in place (its teardown reads it): only its function is
    replaced."""
    import types

    import kiro_crew.safety_override as core_override

    from kirocrew_ee.issue_radar.backend import core_compat

    grant = types.SimpleNamespace(is_declared=True)
    monkeypatch.setattr(core_override, "safety_override", lambda: grant)
    assert core_compat.cards_off_for_good() is True
    grant.is_declared = False
    assert core_compat.cards_off_for_good() is False

    def broken():
        raise RuntimeError("no override here")

    monkeypatch.setattr(core_override, "safety_override", broken)
    assert core_compat.cards_off_for_good() is False


def _configure_tools(tmp_path, monkeypatch):
    tools = _tools(tmp_path, monkeypatch, with_skill=False)
    skill = tools / "skills" / "kirocrew-factory" / "configure.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("# Configure\n")
    return tools


def _configure(monkeypatch, repos):
    from kirocrew_ee.issue_radar.backend import store

    monkeypatch.setattr(store, "list_connected_repos", lambda: repos)

    async def flow(call):
        return await call("POST", "/factory/configure", {})

    return run(flow)["prompt"]


def test_the_configure_message_names_the_repository_already_connected(gw, tmp_path, monkeypatch):
    """#686: with a repository connected on this gateway, the message names its address and the
    agent asks whether it is the one, instead of asking for an address the page already knows."""
    _configure_tools(tmp_path, monkeypatch)
    one = [{"provider": "gitlab", "host": "gitlab.example.com", "owner": "team", "repo": "shop"}]
    prompt = _configure(monkeypatch, one)
    assert ("This gateway already has `https://gitlab.example.com/team/shop` connected. First ask me "
            "whether to set the factory up on it or on another repository") in prompt
    assert "First ask me for the repository's address" not in prompt
    two = one + [{"provider": "github", "host": "github.com", "owner": "maria", "repo": "site"},
                 {"provider": "azure", "host": "dev.azure.com", "owner": "org", "repo": "x"}]
    prompt = _configure(monkeypatch, two)
    assert ("these repositories connected: `https://gitlab.example.com/team/shop`, "
            "`https://github.com/maria/site`. First ask me which of them") in prompt
    assert "dev.azure.com" not in prompt  # the factory runs on GitHub and GitLab only


def test_the_configure_message_asks_for_the_address_when_nothing_is_connected(gw, tmp_path, monkeypatch):
    _configure_tools(tmp_path, monkeypatch)
    prompt = _configure(monkeypatch, [])
    assert "First ask me for the repository's address on the code host, and wait for my answer" in prompt
    # An address that could break out of its backticks is not named.
    prompt = _configure(monkeypatch, [{"provider": "github", "host": "github.com", "owner": "a`b", "repo": "c"}])
    assert "First ask me for the repository's address" in prompt and "a`b" not in prompt


def test_the_configure_message_says_no_idle_promise_while_questions_follow(gw, tmp_path, monkeypatch):
    """#686: "You need to do nothing until then" stayed while the agent's questions followed."""
    _configure_tools(tmp_path, monkeypatch)
    for repos in ([], [{"provider": "github", "host": "github.com", "owner": "maria", "repo": "site"}]):
        assert ("While a question of yours is still to come, never tell me that I have nothing to do."
                in _configure(monkeypatch, repos))
