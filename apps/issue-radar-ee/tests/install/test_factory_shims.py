"""#775: the shims' rule for a crew's session in the factory workspace, on its own.

It was a test of `test_factory.py`; there a change of `ee_shim.py` ran that file's 192 tests,
which install onto a stand-in gateway and never load the shims. This file names `ee_shim.py`
(by its path from the app), so a change of it runs this test (`.gitlab/test-select/plan.py`,
`install_select`, "names it").
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path


def test_a_crews_session_in_the_factory_workspace_is_still_that_crews_for_the_shims() -> None:
    """The reviews of 39d9d49: `<home>/workspace` would have lost the crew's identity."""
    ee = Path(__file__).resolve().parents[2]
    probe = ("import sys; sys.path.insert(0, sys.argv[1]);"
             "from kirocrew_ee.issue_radar.backend import ee_shim as s;"
             "print(s.pick_role(sys.argv[2], {}, {}))")
    session = "/x/kirocrew-factory/kirocrew-workspace/dashboard_crew-c_abcdef1/repo"
    r = subprocess.run([sys.executable, "-c", probe, str(ee / "src"), session], capture_output=True, text=True)
    if r.returncode == 0:
        assert "c_abcdef1" in r.stdout, r.stdout
        other = session.replace("/kirocrew-workspace/", "/workspace/")
        assert "c_abcdef1" not in subprocess.run([sys.executable, "-c", probe, str(ee / "src"), other],
                                                 capture_output=True, text=True).stdout
    else:  # ee_shim needs the core's packages (aiohttp): read its rule instead
        rule = (ee / "src" / "kirocrew_ee" / "issue_radar" / "backend" / "ee_shim.py").read_text()
        assert 'parts[i - 1] == "kirocrew-workspace" and part.startswith("dashboard_crew-")' in rule
    script = (ee / "install.sh").read_text()
    assert re.search(r'^fy_workspace\(\) \{ echo "\$SB/kirocrew-workspace"; \}$', script, re.M)
