"""EE (#611): the count of passes in which the radar could not read a repository's code host."""
from __future__ import annotations

import urllib.error

import pytest

from kirocrew_ee.issue_radar.backend import crew_runtime, ee_reach, provider

KEY = provider.key_from_parts("northwind", "storefront", "gitlab", "gitlab.example.test")
OTHER = provider.key_from_parts("northwind", "mobile", "gitlab", "gitlab.example.test")


@pytest.fixture(autouse=True)
def _clean():
    ee_reach._reset()
    yield
    ee_reach._reset()


def _pass(key, *reads):
    for r in reads:
        if r is True:
            ee_reach.note(key, True)
        else:
            ee_reach.note(key, False, r)
    ee_reach.end_pass(key)


def test_five_failed_passes_in_a_row_stop_and_a_good_read_clears():
    for n in range(1, 5):
        _pass(KEY, TimeoutError())
        assert ee_reach.stopped(KEY) is None, n
    _pass(KEY, TimeoutError())
    assert ee_reach.stopped(KEY) == "the read timed out"
    assert ee_reach.stopped(OTHER) is None  # per repository
    _pass(KEY, TimeoutError(), True)  # a pass with one good read is a good pass
    assert ee_reach.stopped(KEY) is None


def test_a_pass_with_no_read_changes_nothing_and_a_good_pass_starts_the_count_again():
    for _ in range(4):
        _pass(KEY, OSError())
    _pass(KEY)  # no read this pass (no crew was due)
    _pass(KEY, OSError())
    assert ee_reach.stopped(KEY) == "the network failed (OSError)"
    _pass(KEY, True)
    for _ in range(4):
        _pass(KEY, OSError())
    assert ee_reach.stopped(KEY) is None


class _Http(Exception):
    def __init__(self, status):
        super().__init__(f"secret https://host/x?token=abc {status}")
        self.status = status


@pytest.mark.parametrize("exc, why", [
    (TimeoutError(), "the read timed out"),
    (ConnectionResetError(), "the network failed (ConnectionResetError)"),
    (urllib.error.URLError("no route"), "the network failed (URLError)"),
    (_Http(502), "it answered HTTP 502"),
    (_Http(404), "it answered HTTP 404"),
    (ValueError("bad json from https://host/?private_token=x"), "the read failed (ValueError)"),
    (None, "the read failed"),
])
def test_the_reason_names_the_kind_of_failure_never_its_text(exc, why):
    assert ee_reach.reason_of(exc) == why
    assert "token" not in ee_reach.reason_of(exc)


def test_the_sweeps_open_issues_read_is_counted(monkeypatch):
    class Client:
        fail = True

        def list_open_issues_first_page(self, owner, repo, **_kw):
            if self.fail:
                raise TimeoutError()
            return [{"number": 1, "labels": [], "updated_at": "2026-12-02T00:00:00Z"}]

    client = Client()
    monkeypatch.setattr(provider, "client_for", lambda _key: client)
    monkeypatch.setattr(provider, "call_kwargs", lambda _key: {})
    for _ in range(5):
        assert crew_runtime._read_updated_open_issues(KEY) is None
        ee_reach.end_pass(KEY)
    assert ee_reach.stopped(KEY) == "the read timed out"
    client.fail = False
    assert crew_runtime._read_updated_open_issues(KEY) == [
        {"number": 1, "labels": [], "updated_at": "2026-12-02T00:00:00Z"}]
    ee_reach.end_pass(KEY)
    assert ee_reach.stopped(KEY) is None
