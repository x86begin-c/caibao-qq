"""Local simulations only. Tests never open or contact a real WeChat client."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

import pytest
from conftest import eventually, ok
from fastapi import WebSocketDisconnect
from sqlalchemy import select

from app import wechat_link as link
from app import wechat_tasks as tasks
from app.db import DB, User, WeChatSpace, WeChatTask, now

READY = {"state": "ready", "sdk": "1.9.8", "client": "4.2.1.11"}
BASE = "/api/wechat"
WS = BASE + "/link"
WXID = "b" * 64


@pytest.fixture()
def root(admin, monkeypatch):
    # Drive the same production worker manually to avoid racing a timer.
    monkeypatch.setattr(tasks, "tick", idle)
    sid = ok(admin.post(BASE, json={"name": "门店"}))["id"]
    return BASE + "/" + str(sid)


async def idle():
    return None


def grant(c, root):
    data = ok(c.post(root + "/pair", json={}))
    assert data["expires_in"] == 300 and len(data["code"]) == 43
    return data["code"]


@contextmanager
def desktop(c, root, code=None, status=READY):
    invitation = code or grant(c, root)
    with c.websocket_connect(WS, headers={"cookie": ""}) as ws:
        ws.send_json({"v": 1, "code": invitation})
        greeting = ws.receive_json()
        assert greeting["accepted"] and len(greeting["salt"]) == 48
        ws.send_json(status)
        eventually(lambda: ok(c.get(root))["desktop"]["connected"])
        yield ws


def request(c, ws, root, operation, reply, action=None):
    with ThreadPoolExecutor(1) as pool:
        wait = pool.submit(c.post, root + "/" + operation, json={})
        packet = ws.receive_json()
        ref = packet["ref"]
        op = action or operation.rsplit("/", 1)[-1]
        assert packet["op"] == op
        if op not in {"identify", "probe"}:
            authorize(ws, ref)
        ws.send_json({"ref": ref, "data": reply})
        return wait.result(5)


def authorize(ws, ref, accepted=True):
    ws.send_json({"ref": ref, "prepared": True})
    assert ws.receive_json() == {"ref": ref, "go": accepted}


def bind(c, ws, root):
    assert ok(request(c, ws, root, "identify", WXID))["verified"]
    info = ok(c.get(root))
    assert info["bound"] and WXID not in str(info) and "salt" not in info


def add(c, root, names=("甲", "乙"), kind="user"):
    ok(c.post(root + "/contacts", json={"names": list(names), "kind": kind}))
    return ok(c.get(root + "/contacts"))


def update(c, root, row, **fields):
    data = {
        k: v
        for k, v in row.items()
        if k not in {"id", "space", "name", "kind", "created", "checked", "ambiguous"}
    }
    return c.put(root + "/contacts/" + str(row["id"]), json={**data, **fields})


def plan(c, root, contacts, **fields):
    return c.post(
        root + "/tasks",
        json={
            "contacts": [r["id"] for r in contacts],
            "body": "你好，{昵称}",
            "interval": 1,
            "key": "fixture-key-123456789",
            "confirmed": True,
            **fields,
        },
    )


def dispatch(c, ws, root):
    sid = int(root.split("/")[-1])
    worker = c.portal.start_task_soon(tasks.process, sid)
    msg = ws.receive_json()
    return worker, msg


def test_pair_expiry_replacement_disconnect_and_no_reuse(admin, root, monkeypatch):
    stale = grant(admin, root)
    fresh = grant(admin, root)
    assert admin.delete(root).status_code == 409
    for code in (stale,):
        with admin.websocket_connect(WS, headers={"cookie": ""}) as ws:
            ws.send_json({"v": 1, "code": code})
            with pytest.raises(WebSocketDisconnect):
                ws.receive_json()
    with desktop(admin, root, fresh) as ws:
        assert admin.post(root + "/pair", json={}).status_code == 409
        assert admin.post(root + "/read/friends", json={}).status_code == 409
        bind(admin, ws, root)
        assert ok(admin.post(root + "/disconnect", json={}))["connected"] is False
    assert link.consume({"v": 1, "code": fresh}) is None
    expired = grant(admin, root)
    original = link.monotonic()
    monkeypatch.setattr(link, "monotonic", lambda: original + 301)
    assert link.consume({"code": expired, "v": 1}) is None
    assert not ok(admin.get(root))["desktop"]["pending"]
    assert ok(admin.delete(root)) == {"removed": True}


def test_isolation_and_roles(admin, root):
    with DB.begin() as db:
        other = User(name="other", role="admin", digest="test")
        db.add(other)
        db.flush()
        private = WeChatSpace(owner=other.id, name="另一台", salt="a" * 48)
        db.add(private)
        db.flush()
        private_root = BASE + "/" + str(private.id)
    assert len(ok(admin.get(BASE))) == 1
    assert (
        admin.get(private_root).status_code
        == admin.post(private_root + "/pair", json={}).status_code
        == 404
    )
    assert (
        admin.post(private_root + "/contacts", json={"names": ["甲"], "kind": "user"}).status_code
        == 404
    )
    with DB.begin() as db:
        db.scalar(select(User).filter_by(name="admin")).role = "operator"
    assert admin.get(root).status_code == 403


def test_identity_mismatch_and_diagnostic(admin, root):
    with desktop(admin, root) as ws:
        bind(admin, ws, root)
        state = ok(request(admin, ws, root, "probe", {**READY, "state": "hidden"}))
        assert not state["verified"] and state["state"] == "hidden"
        assert request(admin, ws, root, "identify", "a" * 64).status_code == 409
        assert admin.post(root + "/read/groups", json={}).status_code == 409
        bind(admin, ws, root)
    eventually(lambda: not link.links)
    with desktop(admin, root) as ws:
        assert not ok(admin.get(root))["desktop"]["verified"]
        assert request(admin, ws, root, "identify", "c" * 64).status_code == 409
        assert not ok(admin.get(root))["desktop"]["verified"]


def test_directory_and_reads_are_explicit_non_destructive(admin, root):
    a, b = add(admin, root)
    assert admin.delete(root).status_code == 409
    assert update(admin, root, a, consent="allowed", proof=" ").status_code == 400
    a = ok(
        update(
            admin,
            root,
            a,
            alias="甲同学",
            notes="下次联系",
            consent="allowed",
            proof="同意",
            tags=["课程"],
        )
    )
    assert (
        admin.post(root + "/organize", json={"ids": [b["id"]], "consent": "allowed"}).status_code
        == 422
    )
    ok(admin.post(root + "/organize", json={"ids": [b["id"]], "starred": True, "category": "重点"}))
    with desktop(admin, root) as ws:
        bind(admin, ws, root)
        synced = ok(request(admin, ws, root, "read/friends", ["甲", "甲", "丙"]))
        assert synced == {"count": 2, "duplicates": 1, "added": 1}
        assert request(admin, ws, root, "read/friends", [{"name": "甲"}]).status_code == 422
        ok(request(admin, ws, root, "read/groups", ["小组"]))
        ok(request(admin, ws, root, "read/groups", []))
        rows = ok(admin.get(root + "/contacts"))
        assert rows[0]["category"] == "重点"
        by_name = {r["name"]: r for r in rows}
        assert set(by_name) == {"甲", "乙", "丙", "小组"} and by_name["丙"]["consent"] == "unknown"
        assert by_name["甲"]["alias"] == "甲同学" and by_name["甲"]["ambiguous"]
        assert admin.post(root + "/contacts/" + str(a["id"]) + "/open", json={}).status_code == 409
        group = "contacts/" + str(by_name["小组"]["id"])
        assert ok(request(admin, ws, root, group + "/members", ["甲", "乙"]))["items"] == [
            "甲",
            "乙",
        ]
        assert admin.post(root + "/" + group + "/star", json={}).status_code == 400
        for path, items in [
            ("read/inbox", [{"name": "甲", "time": "今天", "preview": "谢谢"}]),
            ("read/requests", [{"text": "请求甲"}]),
            (group + "/history", [{"sender": "甲", "type": "文本", "text": "谢谢"}]),
        ]:
            assert ok(request(admin, ws, root, path, items)) == {"items": items}
        assert (
            request(admin, ws, root, "read/requests", [{"text": "甲", "extra": "x"}]).status_code
            == 409
        )
        assert "核对" in ok(request(admin, ws, root, group + "/pin", "review"))["detail"]
        assert plan(admin, root, [a]).status_code == 409


def test_draft_manual_review_without_desktop_and_idempotency(admin, root):
    contacts = add(admin, root)
    assert plan(admin, root, contacts, confirmed=False).status_code == 409
    assert plan(admin, root, contacts).status_code == 409
    assert plan(admin, root, contacts, body="{QQ}", draft=True).status_code == 400
    item = ok(plan(admin, root, contacts, confirmed=False, draft=True))
    assert item["state"] == "draft" and item["counts"] == {"waiting": 2}
    assert plan(admin, root, contacts, draft=True).status_code == 409
    url = root + "/tasks/" + str(item["id"])
    assert "request_key" not in ok(admin.get(url))
    assert admin.post(url + "/resume", json={"confirmed": True}).status_code == 409
    assert admin.post(url + "/verify/-1", json={"outcome": "confirmed"}).status_code == 409
    assert ok(admin.post(url + "/verify/0", json={"outcome": "confirmed"}))["state"] == "draft"
    assert admin.post(url + "/verify/0", json={"outcome": "failed"}).status_code == 409
    assert ok(admin.post(url + "/verify/1", json={"outcome": "failed"}))["state"] == "done"
    assert ok(admin.get(root + "/tasks"))["items"][0]["counts"] == {"confirmed": 1, "failed": 1}


def test_worker_skips_blocked_and_does_not_claim_delivery(admin, root):
    a, b = add(admin, root)
    b = ok(update(admin, root, b, consent="allowed", proof="登记"))
    with desktop(admin, root) as ws:
        bind(admin, ws, root)
        job = ok(plan(admin, root, [a, b]))
        url = root + "/tasks/" + str(job["id"])
        assert plan(admin, root, [b], key="second-fixture-key").status_code == 409
        worker, msg = dispatch(admin, ws, root)
        assert msg["op"] == "send" and msg["params"] == {
            "kind": "user",
            "name": "乙",
            "body": "你好，乙",
        }
        assert admin.post(root + "/probe", json={}).status_code == 409
        authorize(ws, msg["ref"])
        ws.send_json({"ref": msg["ref"], "data": "review"})
        worker.result(5)
        done = ok(admin.get(url))
        assert done["state"] == "done"
        assert [r["state"] for r in done["rows"]] == ["skipped", "review"]
        assert plan(admin, root, [b], key="second-fixture-key").status_code == 409
        ok(admin.post(url + "/verify/1", json={"outcome": "confirmed"}))
        assert plan(admin, root, [b], key="second-fixture-key").status_code == 409
        assert admin.post(url + "/resume", json={"confirmed": True}).status_code == 409


@pytest.mark.parametrize("reason", ["cancel", "pause", "withdraw", "denied"])
def test_confirmation_rechecks_before_dispatch(admin, root, reason):
    a, b = add(admin, root)
    a = ok(update(admin, root, a, consent="allowed", proof="登记"))
    with desktop(admin, root) as ws:
        bind(admin, ws, root)
        job = ok(plan(admin, root, [a, b]))
        url = root + "/tasks/" + str(job["id"])
        worker, msg = dispatch(admin, ws, root)
        if reason == "withdraw":
            ok(update(admin, root, a, consent="unsubscribed"))
        elif reason != "denied":
            ok(admin.post(url + "/" + reason, json={"confirmed": True}))
        if reason != "denied":
            authorize(ws, msg["ref"], False)
        ws.send_json({"ref": msg["ref"], "error": "denied" if reason == "denied" else "changed"})
        worker.result(5)
        done = ok(admin.get(url))
        assert done["state"] == ("cancelled" if reason == "cancel" else "paused")
        assert all(
            r["state"] == ("cancelled" if reason == "cancel" else "waiting") for r in done["rows"]
        )
        if reason == "withdraw":
            assert admin.post(url + "/resume", json={"confirmed": True}).status_code == 409


def test_disconnect_after_approval_no_replay_and_restart(admin, root):
    with desktop(admin, root) as ws:
        bind(admin, ws, root)
        assert plan(admin, root, [], action="apply", addresses=["重名"]).status_code in (400, 422)
        job = ok(
            plan(admin, root, [], action="apply", addresses=["StudyA1", "StudyB2"], body="申请加入")
        )
        url = root + "/tasks/" + str(job["id"])
        worker, msg = dispatch(admin, ws, root)
        assert msg["op"] == "apply" and msg["params"]["name"] == "StudyA1"
        authorize(ws, msg["ref"])
        ok(admin.post(root + "/disconnect", json={}))
        worker.result(5)
    done = ok(admin.get(url))
    assert done["state"] == "paused"
    assert [r["state"] for r in done["rows"]] == ["uncertain", "waiting"]
    with desktop(admin, root) as ws:
        bind(admin, ws, root)
        assert admin.post(url + "/resume", json={"confirmed": True}).status_code == 409
        assert (
            plan(
                admin, root, [], action="apply", addresses=["studya1"], key="another-fixture-key"
            ).status_code
            == 409
        )
        ok(admin.post(url + "/verify/0", json={"outcome": "confirmed"}))
        ok(admin.post(url + "/resume", json={"confirmed": True}))
        claimed = tasks.claim(int(root.rsplit("/", 1)[-1]))
        assert claimed[3]["name"] == "StudyB2"
        with DB.begin() as db:
            tasks.recover(db)
        done = ok(admin.get(url))
        assert done["state"] == "paused"
        assert [r["state"] for r in done["rows"]] == ["confirmed", "uncertain"]


def test_future_draft_paused_on_link_loss_and_cancelled(admin, root):
    a = add(admin, root, ["甲"])[0]
    ok(update(admin, root, a, consent="allowed", proof="登记"))
    sid = int(root.rsplit("/", 1)[-1])
    with desktop(admin, root) as ws:
        bind(admin, ws, root)
        job = ok(plan(admin, root, [a], run_at=now() + 3600, draft=True))
        url = root + "/tasks/" + str(job["id"])
        assert ok(admin.post(url + "/resume", json={"confirmed": True}))["state"] == "active"
        assert tasks.claim(sid) is None
        ok(admin.post(root + "/disconnect", json={}))
        assert ok(admin.get(url))["state"] == "paused"
        assert ok(admin.post(url + "/cancel", json={"confirmed": True}))["counts"] == {
            "cancelled": 1
        }


def test_logout_while_waiting_does_not_execute(admin, root):
    with desktop(admin, root) as ws:
        bind(admin, ws, root)
        job = ok(plan(admin, root, [], action="apply", addresses=["StudyA1"]))
        worker, msg = dispatch(admin, ws, root)
        ok(admin.post("/api/logout", json={}))
        ws.send_json({"ref": msg["ref"], "prepared": True})
        worker.result(5)
        with DB() as db:
            row = db.get(WeChatTask, job["id"])
            assert row.state == "paused" and row.rows[0]["state"] == "waiting"


def test_one_missing_profile_leaves_manual_row_and_continues(admin, root):
    with desktop(admin, root) as ws:
        bind(admin, ws, root)
        job = ok(
            plan(admin, root, [], action="apply", addresses=["SampleAA", "SampleBB"], interval=1)
        )
        url = root + "/tasks/" + str(job["id"])
        worker, first = dispatch(admin, ws, root)
        ws.send_json({"ref": first["ref"], "error": "notfound"})
        worker.result(5)
        current = ok(admin.get(url))
        assert current["state"] == "active" and current["rows"][0]["state"] == "manual"
        with DB.begin() as db:
            db.get(WeChatTask, job["id"]).next_at = 0
        worker, second = dispatch(admin, ws, root)
        assert second["params"]["name"] == "SampleBB"
        authorize(ws, second["ref"])
        ws.send_json({"ref": second["ref"], "data": "review"})
        worker.result(5)
        assert ok(admin.post(url + "/verify/0", json={"outcome": "failed"}))["counts"] == {
            "failed": 1,
            "review": 1,
        }
