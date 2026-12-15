"""#490: a command on a factory home runs with the home's own profile, never with the one of the
shell it is started from. A terminal of the person's own Kiro Crew exports that gateway's
KIROCREW_PROFILE (on the owner's Mac `amazon`), with which the factory's stock core refuses to
boot. The stand-in core does the same with the profile named in $HOME/stub-refused-profile."""

from __future__ import annotations

from pathlib import Path

from test_factory import Factory, _newer_bundle, _upgrade, factory  # noqa: F401 - the fixture
from test_factory_convert import _service_env

REFUSED = "amazon"
BOOT = "RuntimeError: profile='enterprise' but no 'kirocrew.plugins' entry point is installed"


def _install(fy: Factory, *args: str, env: dict[str, str] | None = None) -> None:
    r = fy.factory("--home", str(fy.fy), "--port", str(fy.fy_port), *args, env=env)
    assert r.returncode == 0, r.stdout + r.stderr


def _profile_file(fy: Factory) -> str:
    return (fy.fy / "kirocrew.profile").read_text().strip()


def _refuse(fy: Factory, profile: str = REFUSED) -> None:
    (fy.home / "stub-refused-profile").write_text(profile + "\n")


def _check(fy: Factory, env: dict[str, str] | None = None):
    return fy.sh_env({"KIROCREW_CORE": str(fy.venv), **(env or {})}, "check", "--home", str(fy.fy))


def test_a_new_home_is_standalone_whatever_the_shell_and_profile_names_another(factory: Factory) -> None:
    """Expected 1: a new install takes its profile from --profile, not from the terminal; without
    the option it is standalone."""
    _install(factory, env={"KIROCREW_PROFILE": REFUSED})
    assert _profile_file(factory) == "standalone"
    assert _service_env(factory)["KIROCREW_PROFILE"] == "standalone"
    assert factory.uninstall("--home", str(factory.fy), "--purge", "--yes").returncode == 0
    _install(factory, "--profile", "my-profile", env={"KIROCREW_PROFILE": REFUSED})
    assert _profile_file(factory) == "my-profile"
    assert _service_env(factory)["KIROCREW_PROFILE"] == "my-profile"
    # Review of d827170d: an existing home keeps its profile; a --profile naming another is refused.
    other = factory.factory("--home", str(factory.fy), "--profile", "standalone")
    assert other.returncode == 1, other.stdout + other.stderr
    assert "keeps its profile 'my-profile'; nothing was changed" in other.stderr, other.stderr
    assert _profile_file(factory) == "my-profile"
    _install(factory, "--profile", "my-profile")   # the same one is no change
    bad = factory.factory("--home", str(factory.fy), "--profile", "a b")
    assert bad.returncode == 1 and "refusing --profile a b" in bad.stderr, bad.stdout + bad.stderr


def test_upgrade_and_check_from_a_kiro_crew_terminal_keep_the_homes_profile(factory: Factory) -> None:
    """The fault of 2026-11-28: an upgrade from a terminal that exports a profile the core refuses
    works, and leaves kirocrew.profile and the service file as they were; so does a check, which
    reads the running gateway as it is."""
    _install(factory)
    _refuse(factory)
    shell = {"KIROCREW_PROFILE": REFUSED}
    r = _check(factory, shell)
    assert r.returncode in (0, 3), r.stdout + r.stderr
    assert "app: installed" in r.stdout and "trusted: yes" in r.stdout, r.stdout + r.stderr
    assert "gateway: not running" not in r.stdout and "setup check:" in r.stdout, r.stdout
    _newer_bundle(factory, 2)
    up = _upgrade(factory, "--home", str(factory.fy), env=shell)
    assert up.returncode == 0, up.stdout + up.stderr
    assert "upgraded: the factory gateway" in up.stdout
    assert _profile_file(factory) == "standalone"
    assert _service_env(factory)["KIROCREW_PROFILE"] == "standalone"
    assert "'KIROCREW_PROFILE=standalone'" in (factory.fy / "bin" / "kirocrew").read_text()


def test_a_profile_file_the_core_refuses_gives_way_to_the_service_files(factory: Factory) -> None:
    """Expected 2: the left-over of the fault, kirocrew.profile naming a profile the home's core
    cannot start with: a check says so and checks with the service file's value; an upgrade says
    so, upgrades with it and writes it back."""
    _install(factory)
    (factory.fy / "kirocrew.profile").write_text(REFUSED + "\n")
    _refuse(factory)
    r = _check(factory)
    assert r.returncode in (0, 3), r.stdout + r.stderr
    line = f"profile: {factory.fy.resolve()}/kirocrew.profile names '{REFUSED}', with which this home's core does not start"
    assert line in r.stderr and BOOT in r.stderr, r.stderr
    assert "names 'standalone': 'standalone' is used" in r.stderr, r.stderr
    assert "app: installed" in r.stdout, r.stdout
    assert _profile_file(factory) == REFUSED   # a check writes nothing
    _newer_bundle(factory, 2)
    up = _upgrade(factory, "--home", str(factory.fy))
    assert up.returncode == 0, up.stdout + up.stderr
    assert line in up.stderr, up.stderr
    assert _profile_file(factory) == "standalone"
    assert _service_env(factory)["KIROCREW_PROFILE"] == "standalone"


def test_a_core_that_does_not_start_is_named_with_its_own_error(factory: Factory) -> None:
    """Expected 3: when the core fails to start, the check prints the core's own first error line,
    not "not installed", "not trusted" or "not running"; the upgrade's refusal at step check
    carries the reason the setup check's reader gave."""
    _install(factory)
    _refuse(factory, "standalone")   # the home's own profile: every command of its core fails
    r = _check(factory)
    assert r.returncode == 1, r.stdout + r.stderr
    assert f"core: does not start with KIROCREW_PROFILE=standalone: {BOOT}" in r.stdout, r.stdout
    for wrong in ("app: not installed", "trusted: no", "gateway: not running"):
        assert wrong not in r.stdout, r.stdout
    _newer_bundle(factory, 2)
    up = _upgrade(factory, "--home", str(factory.fy))
    assert up.returncode == 1, up.stdout + up.stderr
    assert "upgrade failed at step check: GET /setup/check of the factory gateway did not answer " \
           f"(no dashboard token from 'kirocrew token': {BOOT}" in up.stderr, up.stderr


def test_restart_and_uninstall_take_the_homes_profile_not_the_shells(factory: Factory) -> None:
    """Expected 1, for the other commands on a home: they run its core with its own profile."""
    _install(factory)
    _refuse(factory)
    shell = {"KIROCREW_PROFILE": REFUSED}
    r = factory.factory("restart", "--home", str(factory.fy), env=shell)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _service_env(factory)["KIROCREW_PROFILE"] == "standalone"
    r = factory.uninstall("--home", str(factory.fy), "--yes", env=shell)
    assert r.returncode == 0, r.stdout + r.stderr
    assert not Path(factory.fy, "apps", "issue-radar-ee", "app.json").exists()
