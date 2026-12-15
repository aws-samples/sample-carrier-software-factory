"""Shared fixtures of the Factory Costs tests."""

from __future__ import annotations

import time

import pytest

#: How long after midnight (UTC) the tests' clock must be (#658).
CLEAR_OF_MIDNIGHT = 3 * 3600


@pytest.fixture(autouse=True)
def _clear_of_midnight(monkeypatch):
    """#658: a one-day window is today since local midnight (#647), and the tests put their
    records an hour before now and up to about 35 minutes after that. In the first hours of a
    UTC day those records fall into yesterday, and every count of the window reads 0. So in
    those hours the clock the code reads (`time.time`) is moved forward, the same amount for the
    whole test, to `CLEAR_OF_MIDNIGHT` after midnight of the same day. Defined here, it runs
    before each module's own `_clock`, which then reads the moved clock."""
    real = time.time
    since_midnight = real() % 86400
    if since_midnight < CLEAR_OF_MIDNIGHT:
        shift = CLEAR_OF_MIDNIGHT - since_midnight
        monkeypatch.setattr(time, "time", lambda: real() + shift)
