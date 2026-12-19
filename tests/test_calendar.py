from datetime import datetime

from conftest import create, ok
from sqlalchemy import select

from app import jobs
from app.db import DB, TZ, Job, Run


def local(day, hour=0, minute=0):
    return int(datetime.fromisoformat(day).replace(hour=hour, minute=minute, tzinfo=TZ).timestamp())


def test_preview_uses_the_live_scheduler_and_skips_missing_months(admin, monkeypatch):
    now = local("2032-01-30", 15)
    monkeypatch.setattr(jobs, "now", lambda: now)
    url = "/api/schedule/preview"
    daily = ok(admin.post(url, json={"mode": "monthly", "day": 31, "time": "09:00"}))
    assert daily["occurrences"] == [local(f"2032-{i:02d}-31", 9) for i in [1, 3, 5, 7, 8]]
    assert daily["next_at"] == daily["occurrences"][0]
    assert ok(admin.post(url, json={"mode": "once", "at": now + 15}))["occurrences"] == [now + 15]
    cron = ok(admin.post(url, json={"mode": "cron", "cron": "*/5 * * * *"}))
    assert cron["occurrences"] == [now + i * 300 for i in range(1, 6)]
    assert admin.post(url, json={"mode": "cron", "cron": "bad"}).status_code == 400


def test_calendar_time_boundaries_partition_and_no_side_effects(admin, acct, monkeypatch):
    other = create(admin, qq="66774332", token="calendar-isolated-qq")
    now = local("2032-02-25", 23, 58)
    monkeypatch.setattr(jobs, "now", lambda: now)
    midnight = local("2032-02-26")
    next_week = local("2032-03-03")
    with DB.begin() as db:

        def insert(due, schedule=None, **kwargs):
            obj = Job(
                account=kwargs.pop("account", acct),
                kind=kwargs.pop("kind", "send"),
                name="日历测试",
                trigger=kwargs.pop("trigger", "schedule"),
                schedule=schedule or {"mode": "once", "at": due},
                payload={"body": "sensitive"},
                next_at=due,
                **kwargs,
            )
            db.add(obj)
            db.flush()
            return obj.id

        daily = insert(midnight, {"mode": "daily", "time": "00:00"})
        every = insert(now + 60, {"mode": "cron", "cron": "* * * * *"})
        once = insert(midnight + 1)
        delayed = insert(local("2032-02-29", 9), {"mode": "daily", "time": "09:00"})
        before = insert(next_week - 1)
        first = insert(next_week)
        flow = insert(midnight, kind="flow")
        insert(midnight, account=other)
        insert(midnight, trigger="join", kind="flow")
        insert(midnight, state="paused")
        insert(midnight, state="cancelled")
        insert(None)
    url = f"/api/schedule/week?aid={acct}"
    d = ok(admin.get(url))
    assert "sensitive" not in str(d)
    days = d["days"]
    assert len(days) == 7 and days[0]["date"] == "2032-02-25" and days[4]["date"] == "2032-02-29"
    assert days[0]["items"] == [{"id": every, "at": now + 60, "repeat": False}]
    assert days[1]["items"] == [
        {"id": daily, "at": midnight, "repeat": False},
        {"id": every, "at": midnight, "repeat": True},
        {"id": once, "at": midnight + 1, "repeat": False},
    ]
    assert len(days[3]["items"]) == 2 and days[4]["items"][-1]["id"] == delayed
    assert days[6]["items"][-1]["id"] == before
    following = ok(admin.get(url + "&week=1"))["days"]
    assert following[0]["date"] == "2032-03-03"
    assert [i["id"] for i in following[0]["items"]] == [daily, every, first, delayed]
    assert [i["id"] for i in ok(admin.get(url + "&kind=flow"))["days"][1]["items"]] == [flow]
    assert admin.get(url + "&week=5").status_code == 422
    assert admin.get(url + "&kind=bad").status_code == 422
    with DB() as db:
        assert db.get(Job, daily).next_at == midnight
        assert db.scalar(select(Run.id)) is None
    ok(admin.post("/api/logout"))
    assert admin.get(url).status_code == 401
