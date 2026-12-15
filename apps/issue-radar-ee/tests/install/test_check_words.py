"""#688: `install.sh check` (what `carrier check` runs) speaks to a person: a sentence per line,
no "agent routes", "core patch" state word alone or "other-core" without what it means; the
developer detail comes with `--details`. The functions run alone, with what they call stubbed."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

INSTALL = Path(__file__).resolve().parents[2] / "install.sh"
STATES = ("applied", "absent", "mixed", "other-core", "not-needed", "not-patchable")


def _function(name: str) -> str:
    text = INSTALL.read_text(encoding="utf-8")
    m = re.search(rf"^{name}\(\) \{{\n.*?^\}}\n", text, re.S | re.M)
    assert m, f"{name} is not in install.sh"
    return m.group(0)


def _bash(*lines: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["bash", "-c", "\n".join(lines)], capture_output=True, text=True, timeout=30)


@pytest.mark.parametrize("state", STATES)
def test_each_core_patch_state_is_said_as_a_sentence(state: str) -> None:
    r = _bash(_function("core_patch_says"), f"core_patch_says {state}")
    line = r.stdout.strip()
    assert r.returncode == 0 and line.endswith(".") and len(line.split()) >= 6, line
    assert not re.search(r"agent routes|other-core|not-needed|not-patchable", line), line


@pytest.mark.parametrize("state", ["other-core", "not-needed"])
def test_report_state_says_what_the_state_means(state: str) -> None:
    r = _bash(_function("report_state"), f"STATE={state} CORE_VERSION=0.14.0 SITE=/site MIXED=''", "report_state")
    assert r.returncode == 0, r.stderr
    said = r.stdout.splitlines()[-1]   # the line under `status:` that says what it means
    assert said.startswith("  this ") and "agent routes" not in said and "crews" in said, said


def _setup_check(tmp_path: Path, details: bool, ok: bool = True) -> str:
    body = {"ok": ok, "core": {"version": "0.14.0", "agent_routes": False, "core_patch": "absent",
                               "crew_channel": "ee-crew", "mode": "cli-ee-crew",
                               "mode_note": "no app agent routes; crews use the ee-crew command"},
            "problems": [] if ok else [{"code": "no_binding", "message": "no repository is bound"}]}
    (tmp_path / "body.json").write_text(json.dumps(body))
    r = _bash(
        "setup_fetch() { cp '%s' \"$1\"; }" % (tmp_path / "body.json"),
        f"PY=python3 CHECK_DETAILS={'1' if details else '0'}",
        _function("setup_check"),
        "setup_check",
    )
    assert r.returncode == (0 if ok else 3), r.stderr
    return r.stdout


def test_the_setup_check_line_is_a_sentence_and_the_detail_waits_for_the_flag(tmp_path: Path) -> None:
    plain = _setup_check(tmp_path, details=False)
    assert plain.splitlines()[0] == "setup check: all green: everything the gateway checks is in order."
    assert "agent routes" not in plain and "core patch" not in plain and "mode:" not in plain
    detailed = _setup_check(tmp_path, details=True)
    assert "  details: core 0.14.0, agent routes False, core patch absent, crews use ee-crew" in detailed
    assert "  mode: cli-ee-crew: no app agent routes; crews use the ee-crew command" in detailed


def test_problems_keep_their_codes(tmp_path: Path) -> None:
    out = _setup_check(tmp_path, details=False, ok=False)
    assert out.splitlines()[0] == "setup check: problems: the gateway names each below, with its code."
    assert "  no_binding: no repository is bound" in out
