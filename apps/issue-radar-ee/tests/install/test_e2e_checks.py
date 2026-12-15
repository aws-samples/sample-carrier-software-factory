"""The e2e kit's step verdicts that need no stand (#182).

Run: python3 -m pytest tests/install/test_e2e_checks.py

`testenv/e2e/checks.sh`: `e2e#a5` is ok only when the merger's account merged the merge
request AND a merger step run of the gateway under test names it. On 2026-11-20 another
gateway's merger merged !82 as the same account, and the step log said ok with
`run_id: null`. Also the README lines the testers missed. Needs only bash.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

EE = Path(__file__).resolve().parents[2]
E2E = EE / "testenv" / "e2e"


def a5(by: str, merger: str, run_id: str) -> tuple[str, str]:
    script = f'. "{E2E / "checks.sh"}"; a5_status "$1" "$2" "$3"; a5_note "$1" "$2" "$3"'
    out = subprocess.run(["bash", "-c", script, "a5", by, merger, run_id], capture_output=True, text=True,
                         timeout=30, check=True).stdout.splitlines()
    return out[0], (out[1] if len(out) > 1 else "")


def test_merged_by_the_merger_with_no_run_of_this_gateway_is_not_ok():
    assert a5("ee-merger-bot", "ee-merger-bot", "") == (
        "mismatch", "merged, but not by this gateway's merger step")
    assert a5("ee-merger-bot", "ee-merger-bot", "null")[0] == "mismatch"


def test_merged_by_the_merger_with_a_run_of_this_gateway_is_ok():
    assert a5("ee-merger-bot", "ee-merger-bot", "r_17") == ("ok", "")


@pytest.mark.parametrize("run_id", ["", "r_17"])
def test_merged_by_someone_else_is_not_ok(run_id):
    assert a5("ee-operator", "ee-merger-bot", run_id) == ("mismatch", "merged by ee-operator, not by the merger")


def run_for(mr: str, summaries: list[str]) -> dict:
    runs = json.dumps({"runs": [{"run_id": f"r_{i}", "summary": s} for i, s in enumerate(summaries)]})
    script = f'. "{E2E / "checks.sh"}"; jq -c --arg n "$1" "$A5_RUN_FILTER"'
    out = subprocess.run(["bash", "-c", script, "a5", mr], input=runs, capture_output=True, text=True,
                         timeout=30, check=True).stdout
    return json.loads(out)


@pytest.mark.skipif(shutil.which("jq") is None, reason="jq is not installed")
def test_the_run_lookup_matches_the_merge_request_number_exactly():
    # A run for !82 must not stand in for !8 (review of #182).
    assert run_for("8", ["merged !82 into main", "merged ee-probe/calc!81"])["run_id"] is None
    assert run_for("8", ["merged !82 into main", "merged !8 into main"])["run_id"] == "r_1"
    assert run_for("8", ["merged ee-probe/calc!8"])["run_id"] == "r_0"
    assert run_for("82", ["merged !8 into main", "merged !82"])["run_id"] == "r_1"


@pytest.mark.repo_wide   # #495: reads the real testenv/
def test_the_scenario_uses_the_check_for_a5():
    text = (E2E / "scenario-gitlab.sh").read_text(encoding="utf-8")
    assert '. "$(dirname "$0")/checks.sh"' in text
    assert 'step "e2e#a5" ok' not in text
    assert 'step "e2e#a5" "$A5"' in text
    assert '"$A5_RUN_FILTER"' in text and 'contains("merged "' not in text


@pytest.mark.repo_wide   # #495: reads the real testenv/
def test_the_readme_names_the_tools_and_the_sandbox():
    readme = (E2E / "README.md").read_text(encoding="utf-8")
    for word in ("shasum", "lsof", "perl-Digest-SHA", "sandbox"):
        assert word in readme, word


@pytest.mark.repo_wide   # #495: reads the real testenv/
def test_install_merges_no_repository_and_live_turns_each_one_on():
    """#568: no gateway-wide switch; `live` turns each repository's merging and triage on."""
    text = (E2E / "install-gw.sh").read_text(encoding="utf-8")
    assert "gateway triager" not in text and "merger on" not in text
    assert '[ "$SW" = "merges: 0 repositories" ]' in text
    assert 'repo "$b" merging on' in text and 'repo "$b" triage on' in text
    readme = (E2E / "README.md").read_text(encoding="utf-8")
    assert "install-gw.sh live" in readme
