"""carrier upgrade, step 6 of docs/designs/carrier-by-uv.md (section 6; section 15, row 7), as step
6 of its amendment (#408, #414) changes it: no carried bundle and no ``--sha256``.

The code host, the stand-in for the fetch and ``assemble`` and the stand-in install.sh are
test_install.py's. The home
to upgrade is made the way install.sh factory leaves one: its mark, its line in the factories
file, its launcher and the TAG of the release it runs.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from carrier import upgrade as U
from test_install import C12, EE, RELEASE, doc_for, machine, make_host  # noqa: F401 - the fixture


def _home(m, tag: str, *, kind: str = "factory") -> Path:
    home = m["home"] / "kirocrew-factory"
    pkg = home / "apps" / "issue-radar-ee" / "data" / "package"
    pkg.mkdir(parents=True)
    (home / (".ir-ee-factory" if kind == "factory" else ".ir-ee-sandbox")).touch()
    (pkg / "TAG").write_text(f"{tag}\n")
    (home / "bin").mkdir()
    (home / "bin" / "kirocrew").write_text('#!/bin/sh\n[ "$1" = status ] && exit 0\nexit 2\n')
    (home / "bin" / "kirocrew").chmod(0o755)
    reg = m["home"] / ".issue-radar-ee" / "factories"
    reg.parent.mkdir(parents=True, exist_ok=True)
    reg.write_text(f"{home}\t{m['port']}\n")
    if kind != "factory":
        (home / "sandbox.port").write_text(f"{m['port']}\n")
    return home


def _args(m) -> list[str]:
    return (m["home"] / "install-args").read_text().splitlines()


@pytest.mark.parametrize("mode", ["--when-it-suits", "--now"])
def test_each_mode_reaches_install_sh_factory_upgrade(machine, capfd, mode) -> None:
    bare, commit = make_host(machine["root"])
    home = _home(machine, "v0.2.6")
    rc = U.run(["kirocrew-factory", mode], doc=doc_for(bare, commit), build_fn=machine["build"], tty=False)
    out = capfd.readouterr()
    assert rc == 0, out.err
    pkg = machine["home"] / ".carrier" / "bundles" / RELEASE / f"kirocrew-factory-{C12}"
    assert _args(machine) == ["factory", "upgrade", "--home", str(home), "--package", str(pkg), mode]
    assert (pkg / "ee" / EE / "install.sh").is_file()
    assert "upgrading kirocrew-factory" in out.out and "from v0.2.6" in out.out
    assert out.out.splitlines()[-1] == \
        f"carrier: kirocrew-factory on port {machine['port']} runs {RELEASE}; setup check: no problem."


def test_the_end_names_each_repository_whose_copy_is_behind_with_the_phrase(machine, capfd, monkeypatch) -> None:
    """#579: after a terminal upgrade, each repository of the gateway whose copy of the factory is
    older than the release is named, with its copy's release and the phrase of the repository part.
    The gateway's setup check names only those (`factory_copy_behind`); one at the release is not."""
    monkeypatch.setenv("FAKE_SETUP", "behind")
    bare, commit = make_host(machine["root"])
    _home(machine, "v0.2.6")
    rc = U.run(["kirocrew-factory", "--now"], doc=doc_for(bare, commit), build_fn=machine["build"], tty=False)
    out = capfd.readouterr()
    assert rc == 0, out.err
    assert out.out.splitlines()[-3:] == [
        'repository team/calc: its copy of the factory is v0.2.6, the gateway runs v0.2.7; say '
        '"finish the upgrade on team/calc" in the factory gateway\'s chat',
        'repository team/old: its copy of the factory is a release before tags were written, the gateway '
        'runs v0.2.7; say "finish the upgrade on team/old" in the factory gateway\'s chat',
        f"carrier: kirocrew-factory on port {machine['port']} runs {RELEASE}; setup check: no problem.",
    ]
    assert "team/docs" not in out.out
    assert "setup check warning: factory_copy_behind" not in out.out  # said once, by its own line (review of !622)


def test_upgrade_passes_nothing_of_the_callers_kiro_crew_to_install_sh(machine, capfd, monkeypatch) -> None:
    """#490: `carrier upgrade` from a terminal of the person's own Kiro Crew: install.sh gets no
    KIROCREW_* of it (there KIROCREW_PROFILE=amazon took the factory's profile)."""
    for k, v in {"KIROCREW_PROFILE": "amazon", "KIROCREW_HOME": "/elsewhere", "KIROCREW_PORT": "5476",
                 "KIROCREW_CORE": "/elsewhere-core"}.items():
        monkeypatch.setenv(k, v)
    bare, commit = make_host(machine["root"])
    _home(machine, "v0.2.6")
    rc = U.run(["kirocrew-factory", "--now"], doc=doc_for(bare, commit), build_fn=machine["build"], tty=False)
    assert rc == 0, capfd.readouterr().err
    assert (machine["home"] / "install-env").read_text() == ""


@pytest.mark.parametrize("value", ["25", "0", "x"])
def test_wait_quiet_and_its_value_reach_install_sh_factory_upgrade_unchanged(machine, capfd, value) -> None:
    """#404: carrier passes --wait-quiet through; what install.sh accepts of it is install.sh's."""
    bare, commit = make_host(machine["root"])
    home = _home(machine, "v0.2.6")
    rc = U.run(["kirocrew-factory", "--when-it-suits", "--wait-quiet", value], doc=doc_for(bare, commit),
               build_fn=machine["build"], tty=False)
    out = capfd.readouterr()
    assert rc == 0, out.err
    pkg = machine["home"] / ".carrier" / "bundles" / RELEASE / f"kirocrew-factory-{C12}"
    assert _args(machine) == ["factory", "upgrade", "--home", str(home), "--package", str(pkg), "--when-it-suits",
                              "--wait-quiet", value]


def test_wait_quiet_without_a_value_or_twice_is_a_usage_error(machine, capfd) -> None:
    for args in (["--now", "--wait-quiet"], ["--now", "--wait-quiet", "5", "--wait-quiet", "6"]):
        assert U.run(args, tty=False) == 2
        assert "--wait-quiet <minutes>" in capfd.readouterr().err
    assert not (machine["home"] / "install-args").exists()


@pytest.mark.parametrize("runs, why", [(RELEASE, f"it already runs {RELEASE}"), ("v0.3.0", "it runs v0.3.0, newer than")])
def test_a_home_on_this_release_or_a_newer_one_is_refused_before_any_fetch(machine, capfd, runs, why) -> None:
    bare, commit = make_host(machine["root"])
    _home(machine, runs)
    rc = U.run(["--now"], doc=doc_for(bare, commit), build_fn=machine["build"], tty=False)
    err = capfd.readouterr().err
    assert rc == 1 and f"carrier upgrade: kirocrew-factory: {why}" in err and "nothing was changed" in err
    assert not (machine["home"] / "install-args").exists()
    assert not (machine["home"] / ".carrier").exists() and machine["build"].calls == []


def test_a_home_with_no_channel_on_this_release_is_told_the_install_line_at_a_newer_tag(machine, capfd) -> None:
    """#692: a home whose package folder has no CHANNEL learns of no newer release; the refusal
    says so and gives the install line, built from where this carrier came from, at a newer tag."""
    bare, commit = make_host(machine["root"])
    _home(machine, RELEASE)
    rc = U.run(["--now"], doc=doc_for(bare, commit), build_fn=machine["build"], tty=False)
    err = capfd.readouterr().err
    assert rc == 1 and f"it already runs {RELEASE}" in err and "nothing was changed" in err
    assert "This install has no update channel, so it is not told when a newer release is out." in err
    assert "install line at the newer release's tag (vX.Y.Z), then run `carrier upgrade kirocrew-factory`" in err
    assert f'  uv tool install --python 3.12 --force "git+file://{bare}@vX.Y.Z#subdirectory=carrier"' in err.splitlines()
    assert machine["build"].calls == []


def test_a_home_with_a_channel_on_this_release_gets_no_install_line(machine, capfd) -> None:
    """#692: with a channel the gateway's notice tells of a newer release, so the refusal stays one line."""
    bare, commit = make_host(machine["root"])
    home = _home(machine, RELEASE)
    (home / "apps" / "issue-radar-ee" / "data" / "package" / "CHANNEL").write_text("https://forge.example.invalid/x\n")
    rc = U.run(["--now"], doc=doc_for(bare, commit), build_fn=machine["build"], tty=False)
    err = capfd.readouterr().err
    assert rc == 1 and f"it already runs {RELEASE}" in err
    assert "no update channel" not in err and "uv tool install" not in err


def test_with_no_flag_it_waits_for_the_running_turns(machine, capfd) -> None:
    """#575: `carrier upgrade NAME` waits for the running turns by default (install.sh's
    --when-it-suits), with no terminal as with one; nothing asks for a mode."""
    bare, commit = make_host(machine["root"])
    home = _home(machine, "v0.2.6")
    assert U.run([], doc=doc_for(bare, commit), build_fn=machine["build"], tty=False) == 0, capfd.readouterr().err
    pkg = machine["home"] / ".carrier" / "bundles" / RELEASE / f"kirocrew-factory-{C12}"
    assert _args(machine) == ["factory", "upgrade", "--home", str(home), "--package", str(pkg), "--when-it-suits"]


def test_force_cuts_the_running_turns(machine, capfd) -> None:
    """#575: --force is install.sh's --now."""
    bare, commit = make_host(machine["root"])
    home = _home(machine, "v0.2.6")
    assert U.run(["--force"], doc=doc_for(bare, commit), build_fn=machine["build"], tty=False) == 0, capfd.readouterr().err
    pkg = machine["home"] / ".carrier" / "bundles" / RELEASE / f"kirocrew-factory-{C12}"
    assert _args(machine) == ["factory", "upgrade", "--home", str(home), "--package", str(pkg), "--now"]


def test_force_names_the_turns_it_cuts_before_install_sh_runs(machine, capfd, monkeypatch) -> None:
    """#575 rule 1, review of !719: with the gateway running, the `finishing:` and `running:` lines
    of `ee-config gateway --running` are printed before install.sh cuts them."""
    from carrier import homes as H
    bare, commit = make_host(machine["root"])
    _home(machine, "v0.2.6")
    monkeypatch.setattr(H, "running", lambda home: True)
    seen = []
    def fake(home, *args):
        seen.append(args)
        return "merges: 1 repositories\nfinishing: 1\nrunning: Cigar (#571)\n" if args == ("gateway", "--running") else None
    monkeypatch.setattr(H, "_ee_config", fake)
    assert U.run(["--force"], doc=doc_for(bare, commit), build_fn=machine["build"], tty=False) == 0
    out = capfd.readouterr().out
    assert "carrier upgrade --force cuts what runs now on kirocrew-factory:\n  finishing: 1\n  running: Cigar (#571)\n" in out
    assert seen[0] == ("gateway", "--running") and _args(machine)[-1] == "--now"


@pytest.mark.parametrize("old, new, passed", [("--when-it-suits", "carrier upgrade", "--when-it-suits"),
                                              ("--now", "carrier upgrade --force", "--now")])
def test_an_old_mode_word_names_the_new_one_and_does_the_same(machine, capfd, old, new, passed) -> None:
    """#575, rule 5: the old words work for one release, each with one line naming the new form."""
    bare, commit = make_host(machine["root"])
    home = _home(machine, "v0.2.6")
    assert U.run([old], doc=doc_for(bare, commit), build_fn=machine["build"], tty=False) == 0
    err = capfd.readouterr().err
    assert f"carrier: 'carrier upgrade {old}' is now '{new}'; the old words work in this release only" in err
    pkg = machine["home"] / ".carrier" / "bundles" / RELEASE / f"kirocrew-factory-{C12}"
    assert _args(machine) == ["factory", "upgrade", "--home", str(home), "--package", str(pkg), passed]


def test_a_failed_check_changes_nothing(machine, capfd) -> None:
    bare, commit = make_host(machine["root"])
    _home(machine, "v0.2.6")
    rc = U.run(["--now"], doc=doc_for(bare, "f" * 40), build_fn=machine["build"], tty=False)
    assert rc == 1 and "carrier upgrade: tag_moved: " in capfd.readouterr().err
    assert not (machine["home"] / "install-args").exists() and not (machine["home"] / ".carrier").exists()
    assert machine["build"].calls == []


@pytest.mark.parametrize("args", [["--force", "--sha256", "0" * 64], ["--force", "--bogus"]])
def test_sha256_and_a_wrong_option_are_usage(machine, capfd, args) -> None:
    """``--sha256`` went with the carried bundle (the amendment, section 11)."""
    _home(machine, "v0.2.6")
    assert U.run(args, doc={}, build_fn=machine["build"], tty=False) == 2
    assert capfd.readouterr().err.startswith("usage: carrier upgrade")
    assert machine["build"].calls == []


def test_a_bundle_folder_that_cannot_be_made_changes_nothing(machine, capfd) -> None:
    from carrier import install as I
    from test_install import Builds

    bare, commit = make_host(machine["root"])
    _home(machine, "v0.2.6")
    build = Builds(machine["root"] / "zips", fail=I.Failed("build_bundle.py failed (exit 1): no ee.lock"))
    rc = U.run(["--now"], doc=doc_for(bare, commit), build_fn=build, tty=False)
    err = capfd.readouterr().err
    assert rc == 1 and "carrier upgrade: build_bundle.py failed (exit 1): no ee.lock; nothing was installed" in err
    assert not (machine["home"] / "install-args").exists()


def test_a_home_not_yet_converted_is_refused_with_the_line_of_the_release_s_install_sh(machine, capfd) -> None:
    """Section 13: carrier holds no converting command; the install.sh of this release names it."""
    bare, commit = make_host(machine["root"])
    home = _home(machine, "v0.2.6", kind="sandbox")
    rc = U.run([str(home), "--force"], doc=doc_for(bare, commit), build_fn=machine["build"], tty=False)
    err = capfd.readouterr().err
    assert rc == 1 and err.startswith(f"carrier: {home} is a home of the old sandbox kind. ")
    # The stand-in install.sh records its arguments: it was asked, as `factory upgrade --home`.
    assert _args(machine)[:4] == ["factory", "upgrade", "--home", str(home)]


def test_a_failed_install_sh_upgrade_is_its_exit(machine, capfd, monkeypatch) -> None:
    bare, commit = make_host(machine["root"])
    _home(machine, "v0.2.6")
    monkeypatch.setenv("FAKE_INSTALL_RC", "3")
    rc = U.run(["--when-it-suits"], doc=doc_for(bare, commit), build_fn=machine["build"], tty=False)
    assert rc == 3 and "install.sh factory upgrade ended with exit 3" in capfd.readouterr().err


def test_no_such_home_is_refused(machine, capfd) -> None:
    rc = U.run(["nope", "--now"], doc={}, build_fn=machine["build"], tty=False)
    assert rc == 1 and "no factory home named nope" in capfd.readouterr().err


# ---------------------------------------------------------------- #433: --commit, a stand build


@pytest.mark.parametrize("runs", ["v0.2.6", "v0.3.0", "stand-0123456789ab"])
def test_upgrade_with_commit_reaches_install_sh_with_the_stand_bundle_folder(machine, capfd, monkeypatch, runs) -> None:
    """A home on any other commit, or on a release (older or newer), is upgraded to the commit."""
    bare, commit = make_host(machine["root"])
    monkeypatch.setenv("FAKE_TAG", f"stand-{commit[:12]}")  # what the stand-in install.sh leaves
    home = _home(machine, runs)
    rc = U.run(["--now", "--commit", commit], doc=doc_for(bare, commit, commit), build_fn=machine["build"], tty=False)
    out = capfd.readouterr()
    assert rc == 0, out.err
    assert machine["build"].calls == [(f"file://{bare}", commit, f"stand-{commit[:12]}")]
    pkg = machine["home"] / ".carrier" / "bundles" / f"stand-{commit[:12]}" / f"kirocrew-factory-{C12}"
    assert _args(machine) == ["factory", "upgrade", "--home", str(home), "--package", str(pkg), "--now"]
    assert out.out.splitlines()[-1].endswith(f"runs stand-{commit[:12]}; setup check: no problem.")


def test_upgrade_with_commit_refuses_a_home_on_that_commit(machine, capfd) -> None:
    bare, commit = make_host(machine["root"])
    _home(machine, f"stand-{commit[:12]}")
    rc = U.run(["--now", "--commit", commit], doc=doc_for(bare, commit, commit), build_fn=machine["build"], tty=False)
    err = capfd.readouterr().err
    assert rc == 1 and f"it already runs stand-{commit[:12]}, the commit this carrier was installed at" in err
    assert "nothing was changed" in err and machine["build"].calls == []
    assert not (machine["home"] / "install-args").exists()


def test_upgrade_with_a_commit_off_the_default_branch_is_refused(machine, capfd) -> None:
    bare, commit = make_host(machine["root"], off_branch=True)
    _home(machine, "v0.2.6")
    rc = U.run(["--now", "--commit", commit], doc=doc_for(bare, commit, commit), build_fn=machine["build"], tty=False)
    assert rc == 1 and "carrier upgrade: not_on_default_branch: " in capfd.readouterr().err
    assert machine["build"].calls == [] and not (machine["home"] / "install-args").exists()


def test_upgrade_at_a_full_sha_without_commit_is_not_a_release(machine, capfd) -> None:
    bare, commit = make_host(machine["root"])
    _home(machine, "v0.2.6")
    rc = U.run(["--now"], doc=doc_for(bare, commit, commit), build_fn=machine["build"], tty=False)
    err = capfd.readouterr().err
    assert rc == 1 and "carrier upgrade: not_a_release: " in err and "--commit <full sha>" in err
    assert machine["build"].calls == []
