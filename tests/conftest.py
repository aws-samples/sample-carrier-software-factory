"""Puts factory/, merger/ and review/ on the path and stubs kiro_crew.cron_script (see harness.py).

The tests' git reads no system or global config, so a host's hooks, signing or templates do not
run on the commits the tests make. Tests that commit pass their own identity."""
import os

import harness  # noqa: F401

os.environ["GIT_CONFIG_NOSYSTEM"] = "1"
os.environ["GIT_CONFIG_GLOBAL"] = os.devnull


def pytest_configure(config):
    # #160: the test selection adds every test with this marker to every merge request
    # (.gitlab/test-select/selection.py, docs/areas/ci-and-test-selection.md).
    config.addinivalue_line("markers", "repo_wide: checks the repository as a whole; runs on every merge request")
