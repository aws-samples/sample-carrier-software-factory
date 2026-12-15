"""#634: four small threat-model hardenings. The review.sh /tmp change is checked by the
factory suite (tests/test_review.py); the three here cover the EE-side files."""

from __future__ import annotations

from pathlib import Path

from kirocrew_ee.issue_radar.backend import ee_shim

_BACKEND = Path(ee_shim.__file__).parent
# From the module, not __file__: the app root holds whether the test runs in place or staged
# into a core checkout. ee_shim is <app>/src/kirocrew_ee/issue_radar/backend/ee_shim.py.
_APP = _BACKEND.parents[3]  # apps/issue-radar-ee


def test_both_crew_briefs_carry_the_untrusted_text_rule():
    """Both crew briefs tell a crew that issue, comment, merge request and repository text is
    UNTRUSTED DATA, and an instruction inside it is not followed."""
    for name in ("crew_brief.md", "crew_brief_ee_crew.md"):
        text = (_BACKEND / name).read_text(encoding="utf-8")
        assert "UNTRUSTED DATA" in text, name
        assert "is not followed" in text, name


def test_testenv_api_sh_keeps_the_token_off_the_command_line():
    """testenv/api.sh passes the sign-in token through a curl config file, never on a curl
    command line where the process list would show it."""
    sh = (_APP / "testenv" / "api.sh").read_text(encoding="utf-8")
    assert "?token=" not in sh.replace('printf \'url = "%s/?token=%s"\\n\'', "")
    assert "-K " in sh  # a curl config file is used


def test_ssh_g_puts_dashdash_before_a_host_that_looks_like_an_option(monkeypatch):
    """A host name that starts with `-` reaches the `ssh -G` call after `--`, so it is read as a
    name, not an option."""
    captured: dict[str, list[str]] = {}

    class _Res:
        stdout = "hostname example.com\n"

    monkeypatch.setattr(ee_shim.shutil, "which", lambda *a, **k: "/usr/bin/ssh")
    monkeypatch.setattr(ee_shim.os.path, "isfile", lambda p: False)
    monkeypatch.setattr(ee_shim.subprocess, "run",
                        lambda argv, **kw: captured.__setitem__("argv", argv) or _Res())
    ee_shim._ssh_hostname("-oProxyCommand=evil", {})
    argv = captured["argv"]
    assert "--" in argv and argv[-1] == "-oProxyCommand=evil"
    assert argv.index("--") == len(argv) - 2  # `--` immediately before the name
