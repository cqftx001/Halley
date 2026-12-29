from datetime import datetime

from bagu.models import Settings
from bagu.scheduler import advance, daily, day

cfg = Settings()
today = "2026-03-08"


def test_date():
    assert day(datetime.fromisoformat("2026-03-08T03:59:00-07:00")) == "2026-03-07"
    assert day(datetime.fromisoformat("2026-11-01T04:00:00-08:00")) == "2026-11-01"


def test_progress():
    q = {
        "stage": 0,
        "level": 0,
        "lapses": 0,
        "reps": 0,
        "last_fail": None,
        "scheduled": None,
    }
    q.update(advance(q, today, True, "self", cfg)[0])
    assert q["stage"] == 1 and q["due"] == "2026-03-09"
    q.update(advance(q, today, True, "self", cfg)[0])
    assert q["stage"] == 1
    q["stage"] = 3
    assert not advance(q, today, True, "mcq", cfg)[0]
    q.update(advance(q, today, False, "text", cfg)[0])
    assert q["stage"] == 1 and q["lapses"] == 1
    assert not advance(q, today, True, "text", cfg, True)[0]


def test_daily():
    q = {
        "id": "A-1.1",
        "tier": "core",
        "paused": False,
        "project": False,
        "due": None,
        "reps": 0,
        "freq": 1,
    }
    assert len(daily([q] * 5, today, cfg)[1]) == 2
    old = dict(q, due=today, reps=1)
    assert daily([old] * 22, today, cfg) == ([old] * 20, [])
    assert daily([old, dict(q, paused=True)], today, cfg) == ([old], [])
