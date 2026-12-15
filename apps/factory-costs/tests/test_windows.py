"""#647: every number on the page follows the chosen window: Today, Yesterday, 7 days, 30 days.

"Today" is the window of one day, from local midnight to now (no longer the last 24 hours).
"Yesterday" is the window of two days cut to its first day (``day``), as the page asks for it.
"""

from __future__ import annotations

import types
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from backend import metrics
from test_github import routes  # noqa: F401 - the fixture

TZ = "Europe/Berlin"
ZONE = ZoneInfo(TZ)
#: 00:30 local time, 3 December 2026.
NOW = datetime(2026, 12, 3, 0, 30, tzinfo=ZONE).timestamp()
TODAY = "2026-12-03"
YESTERDAY = "2026-12-02"


def _att(i: int, end: float, credits: float, model: str = "m") -> dict:
    return {"id": f"a{i}", "ts": end - 30, "end": end, "source": "session", "slot": "chat-1", "agent": "",
            "model": model, "credits": credits, "metered": True, "agent_ms": 30_000, "outcome": "end_turn",
            "issue": None, "mr": None, "stage": "", "attribution": "none", "human": False}


def _local(day: str, hour: int, minute: int = 0) -> float:
    return datetime.fromisoformat(day).replace(hour=hour, minute=minute, tzinfo=ZONE).timestamp()


ATTEMPTS = [
    _att(1, _local(TODAY, 0, 10), 2.0),                       # 20 minutes ago: today
    _att(2, _local(YESTERDAY, 23, 50), 3.0, model="other"),   # 40 minutes ago: yesterday
    _att(3, _local(YESTERDAY, 9), 5.0),                       # yesterday morning
    _att(4, _local("2026-11-30", 12), 7.0),                   # three days ago
]


def _build(days: int, day: str | None = None) -> dict:
    return metrics.build({"attempts": [dict(a) for a in ATTEMPTS], "radar": []}, None, usd_per_credit=1.0,
                         window_days=days, tz=TZ, now=NOW, day=day)


def _breakdown_total(m: dict) -> float:
    return round(sum(r["credits"] for r in m["breakdown"]["model"]), 4)


def test_today_is_from_local_midnight_and_yesterday_is_the_whole_day_before():
    today = _build(1)
    assert today["kpis"]["credits"] == 2.0 == today["kpis"]["today_credits"]
    yesterday = _build(2, YESTERDAY)
    assert yesterday["kpis"]["credits"] == 8.0 and yesterday["day"] == YESTERDAY
    # Today's chart runs hour by hour from midnight to now; yesterday's over its 24 hours.
    assert today["burn"]["step_s"] == 3600 and today["burn"]["points"][0]["t"] == _local(TODAY, 0)
    assert len(today["burn"]["points"]) == 1
    hours = [p["t"] for p in yesterday["burn"]["points"]]
    # Its 24 hours, and no bucket of the next day (review of !677).
    assert yesterday["burn"]["step_s"] == 3600 and hours[0] == _local(YESTERDAY, 0) and len(hours) == 24
    assert sum(p["credits"] for p in yesterday["burn"]["points"]) == 8.0


def test_the_large_number_is_the_sum_of_where_the_credits_go_in_every_window():
    for m in (_build(1), _build(2, YESTERDAY), _build(7), _build(30)):
        assert m["kpis"]["credits"] == _breakdown_total(m)


def test_switching_the_window_changes_the_large_number():
    totals = [m["kpis"]["credits"] for m in (_build(1), _build(2, YESTERDAY), _build(7))]
    assert totals == [2.0, 8.0, 17.0]


def test_today_and_yesterday_are_the_last_two_days_of_the_week():
    week = _build(7)
    by_day = {datetime.fromtimestamp(p["t"], ZONE).date().isoformat(): p["credits"] for p in week["burn"]["points"]}
    assert by_day[TODAY] == _build(1)["kpis"]["credits"]
    assert by_day[YESTERDAY] == _build(2, YESTERDAY)["kpis"]["credits"]
    assert week["kpis"]["today_credits"] == 2.0


def test_the_summary_takes_yesterday_as_a_day_of_the_two_day_window(routes, monkeypatch):  # noqa: F811
    monkeypatch.setattr(routes.time, "time", lambda: NOW)

    def asked(**query):
        return routes._day_param(types.SimpleNamespace(query=query), routes._days(types.SimpleNamespace(query=query)), TZ)

    assert asked(days="2", day=YESTERDAY) == YESTERDAY
    assert asked(days="2", day=TODAY) == TODAY
    # The window of one day is today only: yesterday is no day of it.
    assert asked(days="1", day=YESTERDAY) is None
    assert metrics.window_start(1, NOW, TZ) == _local(TODAY, 0)
    assert metrics.window_start(2, NOW, TZ) == _local(YESTERDAY, 0)
    assert metrics.bounds(2, NOW, TZ, YESTERDAY) == (_local(YESTERDAY, 0), _local(YESTERDAY, 0) + timedelta(days=1).total_seconds())


def test_the_last_hour_reaches_back_before_midnight():
    # Review of !677: at 00:30 the last hour holds the run at 23:50, though Today does not.
    today = _build(1)
    assert today["kpis"]["last_hour_credits"] == 5.0 and today["kpis"]["credits"] == 2.0
    assert _build(2, YESTERDAY)["kpis"]["last_hour_credits"] == 0.0


def test_the_hours_start_at_local_midnight_in_a_half_hour_zone():
    # Review of !677: Asia/Kolkata is UTC+5:30; its first bucket is its own midnight.
    zone = ZoneInfo("Asia/Kolkata")
    now = datetime(2026, 12, 3, 3, 10, tzinfo=zone).timestamp()
    m = metrics.build({"attempts": [_att(1, now - 60, 1.0)], "radar": []}, None, window_days=1, tz="Asia/Kolkata", now=now)
    hours = [datetime.fromtimestamp(p["t"], zone).strftime("%H:%M") for p in m["burn"]["points"]]
    assert hours == ["00:00", "01:00", "02:00", "03:00"]
