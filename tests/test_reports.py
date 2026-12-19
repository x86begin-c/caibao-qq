"""Verify report periods and the matching run lists against persisted events."""

from datetime import datetime

import pytest
from conftest import create, ok

from app.db import DB, TZ, Contact, Job, Message, Run


def at(date):
    return int(datetime.fromisoformat(date).replace(tzinfo=TZ).timestamp())


def test_previous_window_snapshot_and_run_drilldown(admin, acct):
    other = create(admin, qq="96543210", token="report-test-other-qq")
    start = at("2024-02-29")
    stop = at("2024-03-02")
    with DB.begin() as db:
        db.add_all(
            [
                Contact(
                    account=acct,
                    kind="user",
                    qq="45678",
                    created=start - 1,
                    listed=True,
                    joined=start,
                    won_at=stop - 1,
                    stage="won",
                ),
                Contact(account=acct, kind="group", qq="45678", members=424, listed=True),
                Contact(account=acct, kind="group", qq="45679", members=999, listed=False),
                Contact(account=other, kind="group", qq="45678", members=456, listed=True),
            ]
        )
        for index, (owner, ts, outgoing) in enumerate(
            [
                (acct, start - 172801, True),
                (acct, start - 172800, True),
                (acct, start - 1, True),
                (acct, start, False),
                (acct, start + 60, False),
                (acct, start + 86400, False),
                (acct, stop - 1, True),
                (acct, stop, True),
                (other, start, True),
            ]
        ):
            db.add(
                Message(
                    account=owner,
                    kind="user",
                    target="45678",
                    sender="45678",
                    direction="out" if outgoing else "in",
                    status="sent" if outgoing else "received",
                    source="ai" if outgoing else "qq",
                    created=ts,
                    key=f"event-{index}",
                )
            )
        for i, (owner, ts, kind, state) in enumerate(
            [
                (acct, start - 1, "send", "failed"),
                (acct, start, "flow", "failed"),
                (acct, stop - 1, "send", "success"),
                (acct, stop - 2, "send", "failed"),
                (acct, stop, "send", "failed"),
                (other, start, "send", "failed"),
            ]
        ):
            job = Job(
                account=owner,
                name=f"定时计划{i}",
                kind=kind,
                trigger="schedule",
                state="done",
                payload={"secret": "sensitive"},
            )
            db.add(job)
            db.flush()
            db.add(
                Run(
                    job_id=job.id,
                    key=f"check-{i}",
                    created=ts,
                    state=state,
                    cursor={"secret": "sensitive"},
                )
            )

    params = {"aid": acct, "end": "2024-03-01", "days": 2, "compare": True}
    report = ok(admin.get("/api/stats", params=params))
    assert report["since"] == start and report["until"] == stop
    assert report["group_members"] == 424
    assert report["friends"] == report["groups"] == 1
    assert report["failed"] == 2 and report["success"] == 1
    assert [d["day"] for d in report["previous"]] == ["2024-02-27", "2024-02-28"]
    assert [d["day"] for d in report["trend"]] == ["2024-02-29", "2024-03-01"]
    assert [d["sent"] for d in report["previous"]] == [1, 1]
    assert [d["joined"] for d in report["trend"]] == [1, 0]
    assert [d["in"] for d in report["trend"]] == [2, 1]
    assert [d["consult"] for d in report["trend"]] == [1, 1]
    assert [d["won"] for d in report["trend"]] == [0, 1]
    assert [d["sent"] for d in report["trend"]] == [0, 1]
    assert [d["ai"] for d in report["trend"]] == [0, 1]
    assert [d["failed"] for d in report["previous"]] == [0, 1]
    query = {
        "aid": acct,
        "state": "failed",
        "since": report["since"],
        "until": report["until"],
        "size": 1,
    }
    failures = ok(admin.get("/api/runs", params=query))
    assert failures["total"] == report["failed"]
    assert len(failures["items"]) == 1
    assert failures["items"][0]["account"] == acct
    assert failures["items"][0]["kind"] == "send"
    assert "sensitive" not in str(failures) and "cursor" not in failures["items"][0]
    assert ok(admin.get("/api/runs", params=query | {"page": 2}))["items"][0]["name"] == "定时计划1"
    assert ok(admin.get("/api/runs", params=query | {"kind": "flow"}))["total"] == 1
    assert ok(admin.get("/api/runs", params=query | {"aid": other}))["total"] == 1

    all_accounts = ok(admin.get("/api/stats?end=2024-03-01&days=2"))
    assert all_accounts["previous"] == [] and all_accounts["failed"] == 3
    assert all_accounts["group_members"] == 880
    assert [d["sent"] for d in all_accounts["trend"]] == [1, 1]


def test_stats_rollover_and_empty_days(admin):
    data = ok(admin.get("/api/stats?days=1&end=2024-01-01&compare=true"))
    assert data["previous"][0]["day"] == "2023-12-31"
    assert len(data["trend"]) == 1 and data["trend"][0]["date"] == "01-01"
    assert not any(data[k] for k in ["total", "failed", "success", "group_members"])
    assert len(ok(admin.get("/api/stats?days=90&compare=true"))["previous"]) == 90


@pytest.mark.parametrize(
    "path",
    [
        "/stats?end=2040-02-31",
        "/stats?end=9999-12-31",
        "/stats?end=0001-01-01",
        "/stats?days=91",
        "/stats?days=0",
        "/stats?aid=-1",
        "/runs?state=invalid",
        "/runs?kind=sql",
        "/runs?since=10&until=10",
        "/runs?since=-1",
    ],
)
def test_report_filter_validation(admin, path):
    assert admin.get("/api" + path).status_code in (400, 422)
