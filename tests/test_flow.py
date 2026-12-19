import hashlib
import hmac
import json
from datetime import datetime

import pytest
from conftest import create, eventually, graph, ok, register
from pydantic import ValidationError

from app.core import Problem
from app.db import DB, TZ, Job, Message, Run, now
from app.jobs import next_time, render
from app.main import recover
from app.schemas import Graph


@pytest.mark.parametrize(
    ("cfg", "next_val"),
    [
        ({"mode": "daily", "time": "08:30"}, "2026-12-19 08:30"),
        ({"mode": "weekly", "time": "09:00", "weekday": 0}, "2026-12-21 09:00"),
        ({"mode": "monthly", "day": 31, "time": "18:39"}, "2026-12-31 18:39"),
        ({"mode": "cron", "cron": "0 9 * * mon-fri"}, "2026-12-21 09:00"),
    ],
)
def test_next_occurrence(cfg, next_val):
    ts = int(datetime(2026, 12, 18, 17, 0, tzinfo=TZ).timestamp())
    assert (
        datetime.fromtimestamp(next_time(cfg, True, ts), TZ).strftime("%Y-%m-%d %H:%M") == next_val
    )
    assert next_time({"mode": "now"}, True, ts) == ts
    assert next_time({"mode": "once", "at": ts + 8}, True, ts) == ts + 8
    assert next_time({"mode": "once", "at": ts + 8}, False, ts) is None


def test_skip_nonexistent_and_cron_error():
    ts = int(datetime(2026, 1, 31, 12, 0, tzinfo=TZ).timestamp())
    assert (
        datetime.fromtimestamp(next_time({"mode": "monthly", "day": 31}, True, ts), TZ).month == 3
    )
    with pytest.raises(Problem):
        next_time({"mode": "cron", "cron": "99 * * * *"}, True, ts)
    assert (
        render("Hi {{qq}} {{bad}} {{text}}", {"qq": "123", "text": "{{qq}}"})
        == "Hi 123 {{bad}} {{qq}}"
    )


def test_validate_nodes():
    g = graph(1, [{"type": "reply", "value": "hello"}])["payload"]
    assert Graph(**g)
    with pytest.raises(ValidationError):
        Graph(**{**g, "edges": [*g["edges"], {"source": "1", "target": "0"}]})
    with pytest.raises(ValidationError):
        Graph(**{**g, "nodes": [*g["nodes"], {"id": "2", "type": "ai"}]})
    with pytest.raises(ValidationError):
        Graph(**{**g, "nodes": [g["nodes"][0], {"id": "1", "type": "condition", "value": "ask"}]})


def test_scheduler_lifecycle_and_recovery(admin, acct):
    c = admin
    job = graph(acct, [{"type": "notify", "value": "按时检查"}], "schedule")
    job["schedule"] = {"mode": "once", "at": now() + 3600}
    jid = ok(c.post("/api/jobs", json=job))["id"]
    assert ok(c.post(f"/api/jobs/{jid}/pause"))["state"] == "paused"
    assert ok(c.post(f"/api/jobs/{jid}/resume"))["state"] == "active"
    assert ok(c.post(f"/api/jobs/{jid}/cancel"))["state"] == "cancelled"
    assert c.post(f"/api/jobs/{jid}/resume").status_code == 400
    job["schedule"] = {"mode": "now"}
    task = ok(c.post("/api/jobs", json=job))
    rid = task["id"]
    eventually(lambda: ok(c.get(f"/api/runs?jid={rid}"))["total"])
    result = eventually(
        lambda: next(
            (x for x in ok(c.get("/api/jobs")) if x["id"] == rid and x["state"] == "done"), None
        )
    )
    assert result["next_at"] is None
    assert ok(c.get("/api/tickets?kind=notify"))["total"] == 1
    assert ok(c.get("/api/stats"))["success"] == 1
    with DB.begin() as db:
        db.add(
            Message(
                account=acct,
                kind="user",
                target="54321",
                status="sending",
                source="job",
                direction="out",
            )
        )
        db.add(Run(job_id=rid, key="interrupted", state="running"))
        db.get(Job, rid).state = "active"
    assert recover() == 1
    assert ok(c.get("/api/messages"))["items"][0]["status"] == "unknown"
    assert ok(c.get(f"/api/jobs/{rid}"))["state"] == "paused"


SECRET = "a-strict-webhook-secret-key"


def request_hook(c, acct, data, key=SECRET, offset=0):
    ts = str(now() + offset)
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    sign = hmac.new(key.encode(), ts.encode() + b"." + raw, hashlib.sha256).hexdigest()
    return c.post(
        f"/api/hooks/{acct}",
        headers={"X-Timestamp": ts, "X-Signature": sign, "Content-Type": "application/json"},
        content=raw,
    )


def test_webhook_conditional_review_resume(admin, acct):
    c = admin
    path = f"/api/accounts/{acct}"
    register(c, acct)
    ok(c.put(path + "/site", json={"secret": SECRET}))
    job = graph(
        acct,
        [
            {"type": "condition", "field": "event", "op": "equals", "value": "order.completed"},
            {"type": "tag", "value": "已付款"},
            {"type": "review", "value": "确认订单 {{text}}"},
            {"type": "follow", "value": "回访 {{qq}}", "delay": 2},
            {"type": "notify", "value": "其他 {{event}}"},
        ],
        "webhook",
    )
    job["payload"]["edges"] = [
        {"source": "0", "target": "1"},
        {"source": "1", "port": "yes", "target": "2"},
        {"source": "1", "port": "no", "target": "5"},
        {"source": "2", "target": "3"},
        {"source": "3", "target": "4"},
    ]
    assert ok(c.post("/api/flows/validate", json=job))["kind"] == "flow"
    jid = ok(c.post("/api/jobs", json=job))["id"]
    data = {
        "id": "test-order-event",
        "event": "order.completed",
        "text": "订单已完成",
        "qq": "34567890",
    }
    assert request_hook(c, acct, data, "wrong").status_code == 403
    assert request_hook(c, acct, data, offset=-360).status_code == 403
    assert ok(request_hook(c, acct, data))["triggered"] == 1
    assert ok(request_hook(c, acct, data)) == {"duplicate": True}
    t = eventually(lambda: ok(c.get("/api/tickets?kind=review"))["items"])[0]
    assert t["body"] == "确认订单 订单已完成"
    assert ok(c.get(path + "/contacts"))["items"][0]["tags"] == ["已付款"]
    assert not ok(c.get("/api/tickets?kind=follow"))["total"]
    assert ok(c.get("/api/runs"))["items"][0]["state"] == "waiting"
    assert c.put(f"/api/jobs/{jid}", json=job).status_code == 400
    assert (
        ok(c.post("/api/tickets/" + str(t["id"]), json={"approve": True}))["status"] == "approved"
    )
    assert c.post("/api/tickets/" + str(t["id"]), json={"approve": True}).status_code == 409
    follow = eventually(lambda: ok(c.get("/api/tickets?kind=follow"))["items"])[0]
    assert follow["body"] == "回访 34567890"
    assert 7190 <= follow["due"] - now() <= 7200
    assert ok(c.get("/api/runs"))["items"][0]["state"] == "success"
    other = {**data, "id": "ticket", "event": "ticket.updated"}
    assert ok(request_hook(c, acct, other))["triggered"] == 1
    assert (
        eventually(lambda: ok(c.get("/api/tickets?kind=notify"))["items"])[0]["body"]
        == "其他 ticket.updated"
    )
    ok(request_hook(c, acct, {**data, "id": "delete"}))
    eventually(lambda: ok(c.get("/api/tickets?kind=review&status=pending"))["total"])
    ok(c.post(f"/api/jobs/{jid}/cancel"))
    assert not ok(c.get("/api/tickets?kind=review&status=pending"))["total"]
    assert ok(c.get("/api/runs"))["items"][0]["state"] == "cancelled"


def test_failures_pause_flow(admin):
    c = admin
    aid = create(c, policy={"pause_after": 2})
    ok(c.put(f"/api/accounts/{aid}/site", json={"secret": SECRET}))
    job = graph(aid, [{"type": "product", "value": "商品价格"}], "webhook")
    jid = ok(c.post("/api/jobs", json=job))["id"]
    for i in range(2):
        assert ok(request_hook(c, aid, {"id": str(i), "event": "consultation"}))["triggered"] == 1
        eventually(lambda i=i: ok(c.get("/api/jobs"))[0]["errors"] == i + 1)
    j = ok(c.get(f"/api/jobs/{jid}"))
    assert j["state"] == "paused" and "未配置" in j["detail"]
    assert ok(request_hook(c, aid, {"id": "3", "event": "custom"}))["triggered"] == 0
    assert ok(c.get("/api/stats"))["failed"] == 2


@pytest.mark.parametrize("filename", ["review-reminder.json", "order-review.json"])
def test_bundled_flows(admin, acct, filename):
    from pathlib import Path

    from scripts.sign_webhook import signed_body

    doc = json.loads(
        (Path(__file__).resolve().parents[1] / "examples" / filename).read_text(encoding="utf-8")
    )
    assert doc.pop("version") == 1
    job = ok(admin.post("/api/flows/validate", json={"account": acct, "kind": "flow", **doc}))
    jid = ok(admin.post("/api/jobs", json=job))["id"]
    if job["trigger"] == "webhook":
        ok(admin.put(f"/api/accounts/{acct}/site", json={"secret": SECRET}))
        body, headers = signed_body(
            {"id": "self-test-event", "event": "order.completed", "text": "联调"}, SECRET
        )
        result = ok(admin.post(f"/api/hooks/{acct}", content=body, headers=headers))
        assert result["triggered"] == 1
        assert ok(admin.post(f"/api/hooks/{acct}", content=body, headers=headers))["duplicate"]
    pending = eventually(lambda: ok(admin.get("/api/tickets?kind=review"))["items"])[0]
    ok(admin.post("/api/tickets/" + str(pending["id"]), json={"approve": True}))
    eventually(lambda: ok(admin.get("/api/tickets?kind=notify"))["total"] == 1)
    assert ok(admin.get(f"/api/runs?jid={jid}"))["items"][0]["state"] == "success"
    assert ok(admin.get("/api/messages"))["total"] == 0


def test_open_bundled_presets_does_not_publish(admin, acct):
    prefix = "/api/flows/presets/"
    for preset, nodes in [("review-reminder", 3), ("order-review", 5), ("renewal-followup", 4)]:
        doc = ok(admin.get(prefix + preset, params={"aid": acct}))
        assert doc["account"] == acct and doc["kind"] == "flow"
        assert len(doc["payload"]["nodes"]) == nodes
        assert doc == ok(admin.post("/api/flows/validate", json=doc))
    assert ok(admin.get("/api/jobs")) == []
    assert admin.get(prefix + "unknown", params={"aid": acct}).status_code == 422
    ok(admin.post("/api/logout"))
    assert admin.get(prefix + "order-review", params={"aid": acct}).status_code == 401
