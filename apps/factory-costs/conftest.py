"""Puts the app root on sys.path so `backend` imports from any working directory."""

import pytest


@pytest.fixture(autouse=True)
def _mr_store_in_tmp(tmp_path, monkeypatch):
    """#322: the GitLab adapter keeps what it read in the app's data folder; tests keep it in theirs."""
    from backend import mrstore
    monkeypatch.setattr(mrstore, "DIR", tmp_path / "mr-store")


@pytest.fixture(autouse=True)
def _no_radar_roles(monkeypatch):
    """#306: the GitLab adapter reads the radar's roles.json of this machine; tests name their own."""
    from backend import via
    monkeypatch.setattr(via, "roles_file", lambda: None)


@pytest.fixture(autouse=True)
def _reader_fresh():
    """#569: the background read keeps its results in the module; each test starts with none."""
    from backend import reader
    reader._results.clear()
    reader._progress.clear()
    reader._days = reader.FETCH_DAYS
    yield
    reader.stop(timeout=5)
