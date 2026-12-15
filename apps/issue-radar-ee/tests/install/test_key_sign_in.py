"""#785: a factory gateway with no browser signs in with the KIRO_API_KEY line of its home's .env.

The walk of page 06 (!719) moved a gateway to a server, opened its page once (so Kiro Crew's own
engine ran there: `<home>/kas/engine-ran`), then put the key into `<home>/.env` and ran
`carrier restart`. Kiro Crew 0.14.0 keeps every KAS chat of such a home on its engine
(`acp/kas_route.py`, `build_default_selects_bundle`), and the engine takes the key only with
`agent.kas_api_key_sign_in` on, so every crew turn was refused. A start and a restart of a home
whose .env holds the key now turn it on before the gateway starts; a home with no key is left as
it is.
"""
from __future__ import annotations

import json

from test_factory import Factory, _core_stub, _health, _newer_bundle, _upgrade, factory  # noqa: F401 - the fixture


def _installed(fy: Factory) -> None:
    r = fy.factory("--home", str(fy.fy), "--port", str(fy.fy_port))
    assert r.returncode == 0, r.stdout + r.stderr


def _config(fy: Factory) -> dict[str, str]:
    return json.loads((fy.fy / "state.json").read_text()).get("config", {})


def _as_after_the_walk(fy: Factory, key_line: str = "KIRO_API_KEY=ksk_test_0000") -> None:
    """The home of the walk: its engine ran once with no sign-in, then the key went into .env."""
    (fy.fy / "kas").mkdir(exist_ok=True)
    (fy.fy / "kas" / "engine-ran").write_text("1\n")
    env = fy.fy / ".env"
    env.write_text(key_line + "\n")
    env.chmod(0o600)


def test_a_restart_with_the_key_in_env_has_the_engine_sign_in_with_it(factory: Factory) -> None:
    _installed(factory)
    assert "agent.kas_api_key_sign_in" not in _config(factory)  # no key: nothing set
    _as_after_the_walk(factory)
    r = factory.factory("restart", "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert _config(factory)["agent.kas_api_key_sign_in"] == "true"
    assert f"Kiro sign-in: the KIRO_API_KEY of {factory.fy}/.env (agent.kas_api_key_sign_in)" in r.stdout, r.stdout
    assert "ksk_test" not in r.stdout + r.stderr  # the key itself is never printed
    assert _health(factory.fy_port)
    # Set once: the next restart says nothing more.
    r = factory.factory("restart", "--home", str(factory.fy))
    assert r.returncode == 0 and "Kiro sign-in:" not in r.stdout, r.stdout + r.stderr


def test_a_start_after_a_stop_with_the_key_in_env_turns_it_on_too(factory: Factory) -> None:
    _installed(factory)
    assert factory.factory("stop", "--home", str(factory.fy)).returncode == 0
    _as_after_the_walk(factory, "export KIRO_API_KEY=ksk_test_0000")
    r = factory.factory("start", "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert _config(factory)["agent.kas_api_key_sign_in"] == "true"


def test_an_upgrade_of_a_home_with_the_key_in_env_turns_it_on(factory: Factory) -> None:
    """#812: `install.sh factory upgrade` sets the setting as the install does; before, a home in
    the #785 state kept it off after the upgrade, and the new release's setup check named
    agent_not_ready."""
    _installed(factory)
    _as_after_the_walk(factory)
    assert "agent.kas_api_key_sign_in" not in _config(factory)
    _newer_bundle(factory, 2)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert _config(factory)["agent.kas_api_key_sign_in"] == "true"
    assert f"Kiro sign-in: the KIRO_API_KEY of {factory.fy}/.env (agent.kas_api_key_sign_in)" in r.stdout, r.stdout
    assert "ksk_test" not in r.stdout + r.stderr


def test_an_upgrade_whose_sign_in_write_is_refused_warns_and_goes_on(factory: Factory) -> None:
    """Review of !823, round 1: the core refusing the write must not end the upgrade under
    `set -e` after the old gateway stopped; it warns, as the install does, and the upgrade
    finishes with the gateway running."""
    _installed(factory)
    _as_after_the_walk(factory)
    stub = _core_stub(factory)
    text = stub.read_text()
    marker = 'elif args[:2] == ["config", "set"]:'
    assert marker in text
    stub.write_text(text.replace(marker, 'elif args[:3] == ["config", "set", "agent.kas_api_key_sign_in"]:\n'
                                 f'    sys.exit(1)\n{marker}', 1))
    _newer_bundle(factory, 2)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "warning: agent.kas_api_key_sign_in did not change" in r.stderr, r.stderr
    assert "upgraded: the factory gateway" in r.stdout
    assert _health(factory.fy_port)


def test_an_upgrade_of_a_home_with_no_key_leaves_it_off(factory: Factory) -> None:
    _installed(factory)
    _newer_bundle(factory, 2)
    r = _upgrade(factory, "--home", str(factory.fy))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "agent.kas_api_key_sign_in" not in _config(factory)


def test_a_home_with_no_key_or_an_empty_one_is_left_as_it_is(factory: Factory) -> None:
    _installed(factory)
    for line in ("# KIRO_API_KEY=ksk_test_0000", "KIRO_API_KEY=", "OTHER=1"):
        _as_after_the_walk(factory, line)
        r = factory.factory("restart", "--home", str(factory.fy))
        assert r.returncode == 0, r.stdout + r.stderr
        assert "agent.kas_api_key_sign_in" not in _config(factory), line
