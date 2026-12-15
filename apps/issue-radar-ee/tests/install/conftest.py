"""tests/install: no stub gateway outlives the run (#489, gateways.py)."""

from gateways import pytest_configure as _gateways_configure, pytest_unconfigure  # noqa: F401 - the run's hooks


def pytest_configure(config):
    # #495: repo-wide-merge (.factory/ci.gitlab.yml) runs the tests marked repo_wide here on the
    # merge result too; test_repo_wide_marks.py says which tests carry the mark.
    config.addinivalue_line("markers", "repo_wide: reads the repository's own files; runs on the merge result")
    _gateways_configure(config)
