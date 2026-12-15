"""A pytest plugin for the `test-map` job (#98): names the running test in COV_TEST_ID.

pytest-cov's `--cov-context=test` labels the lines a test runs in the pytest process. A script
the test starts in a separate process has its own coverage (COVERAGE_PROCESS_START), which knows
no test; its config takes the label from COV_TEST_ID (`context = ${COV_TEST_ID}`), so those
lines reach the map under the test that started the script. Load with `-p covctx`.
"""
import os

import pytest


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item):
    os.environ["COV_TEST_ID"] = item.nodeid


@pytest.hookimpl(trylast=True)
def pytest_runtest_teardown(item, nextitem):
    os.environ.pop("COV_TEST_ID", None)
