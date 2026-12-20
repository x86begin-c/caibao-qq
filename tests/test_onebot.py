"""Drive the ASGI WebSocket as an external OneBot v11 Universal peer."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

import pytest
from conftest import ACCESS, QQ, create, eventually, graph, ok, register
from starlette.websockets import WebSocketDisconnect

from app.db import now

TARGET = "34567890"
GROUP = "66778899"
HEADERS = {"X-Self-ID": QQ, "X-Client-Role": "Universal", "Authorization": "Bearer " + ACCESS}
IMAGE = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="


def rpc(ws, action, data=None, code=0):
    req = ws.receive_json()
    assert req["action"] == action
    ws.send_json(
        {
            "echo": req["echo"],
            "status": "ok" if code == 0 else "failed",
            "retcode": code,
            "data": data,
        }
    )
    return req["params"]


@contextmanager
def connected(c, aid, qq=QQ, token=ACCESS):
    with c.websocket_connect(
        f"/onebot/{aid}", headers={**HEADERS, "X-Self-ID": qq, "Authorization": "Bearer " + token}
    ) as ws:
        rpc(ws, "get_login_info", {"user_id": int(qq), "nickname": "测试账号"})
        rpc(ws, "get_status", {"online": True, "good": True})
        rpc(
            ws,
            "get_version_info",
            {"app_name": "NapCat.Onebot", "app_version": "1.0", "protocol_version": "v11"},
        )
        eventually(lambda: any(a["id"] == aid and a["online"] for a in ok(c.get("/api/accounts"))))
        yield ws


def message(ws, i, text, group="", qq=TARGET):
    ws.send_json(
        {
            "self_id": int(QQ),
            "post_type": "message",
            "time": now(),
            "message_type": "group" if group else "private",
            "user_id": int(qq),
            "group_id": int(group) if group else None,
            "message_id": i,
            "message": [{"type": "text", "data": {"text": text}}],
            "sender": {"nickname": "客户甲"},
        }
    )


def grant(c, aid, kind="user", policy=None):
    path = f"/api/accounts/{aid}/contacts"
    data = ok(c.get(path, params={"kind": kind}))["items"][0]
    return ok(
        c.put(
            path + "/" + str(data["id"]),
            json={
                "kind": kind,
                "qq": data["qq"],
                "consent": "allowed",
                "proof": "明确书面授权",
                "policy": {"scopes": ["manual", "job", "flow", "welcome", "ai"], **(policy or {})},
            },
        )
    )


def pull(c, aid, ws, pool, group=False):
    future = pool.submit(c.post, f"/api/accounts/{aid}/sync/" + ("group" if group else "user"))
    if group:
        rpc(
            ws,
            "get_group_list",
            [{"group_id": int(GROUP), "group_name": "授权社群", "member_count": 12}],
        )
    else:
        rpc(
            ws,
            "get_friend_list",
            [{"user_id": int(TARGET), "nickname": "客户甲", "remark": "备注"}],
        )
    assert ok(future.result(5))["count"] == 1


def test_two_accounts_scope_and_live(admin, acct):
    c = admin
    q2 = "87654321"
    key2 = "other-token-1234567890"
    aid2 = create(c, qq=q2, token=key2)
    for invalid in (
        {"X-Self-ID": q2},
        {"Authorization": "Bearer wrong"},
        {"X-Client-Role": "Event"},
    ):
        with (
            pytest.raises(WebSocketDisconnect),
            c.websocket_connect(f"/onebot/{acct}", headers={**HEADERS, **invalid}),
        ):
            pass
    with (
        c.websocket_connect("/api/live") as live,
        connected(c, acct) as ws1,
        connected(c, aid2, q2, key2) as ws2,
    ):
        assert live.receive_json()["topic"] in {"logs", "accounts", "capabilities"}
        assert ok(c.get("/api/stats"))["online"] == 2
        ws1.send_json(
            {
                "self_id": int(QQ),
                "post_type": "meta_event",
                "meta_event_type": "heartbeat",
                "status": {"online": False, "good": False},
            }
        )
        eventually(lambda: ok(c.get("/api/stats"))["online"] == 1)
        assert ok(c.get(f"/api/stats?aid={aid2}"))["online"] == 1
        assert c.post(f"/api/accounts/{acct}/sync/group").status_code == 400
        message(ws1, 99, "本账号消息")
        eventually(lambda: ok(c.get(f"/api/messages?aid={acct}"))["total"] == 1)
        assert not ok(c.get(f"/api/messages?aid={aid2}"))["total"]
        ws2.send_json(
            {
                "self_id": int(QQ),
                "post_type": "message",
                "message_id": 1,
                "user_id": 1234,
                "message_type": "private",
            }
        )
        eventually(lambda: not ok(c.get(f"/api/stats?aid={aid2}"))["online"])
    assert not ok(c.get("/api/stats"))["online"]


def test_authorized_delivery_duplicates_legacy_limits_and_optout(admin):
    c = admin
    aid = create(c, policy={"per_minute": 1, "per_day": 1})
    path = f"/api/accounts/{aid}"
    data = {
        "target": {"kind": "user", "qq": TARGET},
        "body": "图文与链接 https://aizc.club [CQ:at,qq=all]",
        "image": IMAGE,
    }
    with connected(c, aid) as ws, ThreadPoolExecutor(2) as pool:
        pull(c, aid, ws, pool)
        assert c.post(path + "/send", json=data).status_code == 400
        grant(c, aid)
        f1 = pool.submit(c.post, path + "/send", json=data)
        f2 = pool.submit(c.post, path + "/send", json=data)
        params = rpc(ws, "send_private_msg", {"message_id": -222})
        assert params["user_id"] == int(TARGET)
        assert params["message"][0] == {"type": "text", "data": {"text": data["body"]}}
        assert params["message"][1]["data"]["file"].startswith("base64://")
        assert sorted([f1.result(5).status_code, f2.result(5).status_code]) == [200, 400]
        another = pool.submit(c.post, path + "/send", json={**data, "body": "另一次"})
        rpc(ws, "send_private_msg", {"message_id": -223})
        assert another.result(5).status_code == 200
        message(ws, 11, "退订")
        message(ws, 11, "退订")
        eventually(lambda: ok(c.get(path + "/contacts"))["items"][0]["consent"] == "unsubscribed")
        assert "退订" in c.post(path + "/send", json=data).text
        assert ok(c.get("/api/messages"))["total"] == 3
        s = ok(c.get("/api/stats"))
        assert (
            s["friends"] == 1
            and s["new_friends"] == 0
            and s["trend"][-1]["sent"] == 2
            and s["trend"][-1]["consult"] == 1
        )
        message(ws, 12, "同意联系")
        eventually(lambda: ok(c.get(path + "/contacts"))["items"][0]["consent"] == "allowed")


def test_group_approval_and_member_authorization(admin, acct):
    c = admin
    aid = acct
    path = f"/api/accounts/{aid}"
    with connected(c, aid) as ws, ThreadPoolExecutor(1) as pool:
        pull(c, aid, ws, pool, True)
        grant(
            c,
            aid,
            "group",
            {"automation": True, "auto_approve": True, "keywords": "欢迎", "welcome": "欢迎新成员"},
        )
        f = pool.submit(c.get, path + "/groups/" + GROUP + "/members")
        rpc(
            ws,
            "get_group_member_list",
            [
                {
                    "group_id": int(GROUP),
                    "user_id": int(TARGET),
                    "role": "member",
                    "private": "not returned",
                }
            ],
        )
        assert "private" not in ok(f.result(5))[0]
        event = {
            "post_type": "request",
            "self_id": int(QQ),
            "request_type": "group",
            "sub_type": "add",
            "flag": "secret-flag",
            "comment": "欢迎",
            "user_id": int(TARGET),
            "group_id": int(GROUP),
        }
        ws.send_json(event)
        p = rpc(
            ws,
            "get_group_member_info",
            {"user_id": int(QQ), "group_id": int(GROUP), "role": "member"},
        )
        assert p["no_cache"] is True
        r = eventually(
            lambda: next((x for x in ok(c.get("/api/tickets"))["items"] if x["result"]), None)
        )
        assert r["status"] == "pending" and "flag" not in r and "管理员" in r["result"]
        f = pool.submit(c.post, f"/api/tickets/{r['id']}", json={"approve": True})
        rpc(
            ws,
            "get_group_member_info",
            {"user_id": int(QQ), "group_id": int(GROUP), "role": "owner"},
        )
        assert rpc(ws, "set_group_add_request") == {
            "flag": "secret-flag",
            "sub_type": "add",
            "approve": True,
        }
        assert ok(f.result(5))["status"] == "approved"
        ws.send_json({**event, "flag": "other", "sub_type": "invite"})
        eventually(lambda: ok(c.get("/api/tickets?status=pending"))["total"] == 1)
        ws.send_json(
            {
                "self_id": int(QQ),
                "post_type": "notice",
                "notice_type": "group_increase",
                "group_id": int(GROUP),
                "user_id": int(TARGET),
                "time": now(),
            }
        )
        assert (
            rpc(ws, "send_group_msg", {"message_id": 12})["message"][0]["data"]["text"]
            == "欢迎新成员"
        )
        target = {"kind": "group", "qq": GROUP, "member": TARGET}
        data = {"target": target, "body": "群内回复"}
        assert c.post(path + "/send", json=data).status_code == 400
        register(c, aid)
        f = pool.submit(c.post, path + "/send", json=data)
        rpc(
            ws,
            "get_group_member_info",
            {"user_id": int(TARGET), "group_id": int(GROUP), "role": "member"},
        )
        params = rpc(ws, "send_group_msg", {"message_id": 123})
        assert params["message"][0] == {"type": "at", "data": {"qq": TARGET}}
        assert ok(f.result(5))["message_id"] == "123"
        assert ok(c.get(path + "/contacts?kind=group"))["items"][0]["members"] == 13


def test_automatic_friend_approval_and_welcome(admin):
    c = admin
    aid = create(
        c,
        policy={
            "friend_keywords": "授权,购买",
            "welcome": "欢迎",
            "first_reply": "有什么可以帮忙？",
        },
    )
    register(c, aid)
    with connected(c, aid) as ws:
        event = {
            "post_type": "request",
            "self_id": int(QQ),
            "request_type": "friend",
            "flag": "friend-flag",
            "comment": "来自购买页",
            "user_id": int(TARGET),
        }
        ws.send_json(event)
        assert rpc(ws, "set_friend_add_request") == {"flag": "friend-flag", "approve": True}
        ws.send_json(event)
        ws.send_json({**event, "comment": "其他", "flag": "manual"})
        ws.send_json(
            {
                "self_id": int(QQ),
                "post_type": "notice",
                "notice_type": "friend_add",
                "user_id": int(TARGET),
                "time": now(),
            }
        )
        assert (
            rpc(ws, "send_private_msg", {"message_id": 1})["message"][0]["data"]["text"] == "欢迎"
        )
        message(ws, 42, "你好")
        assert (
            rpc(ws, "send_private_msg", {"message_id": 2})["message"][0]["data"]["text"]
            == "有什么可以帮忙？"
        )
        assert ok(c.get("/api/tickets"))["total"] == 2
        assert ok(c.get("/api/tickets?status=pending"))["total"] == 1
        message(ws, 43, "投诉")
        eventually(lambda: ok(c.get("/api/tickets?kind=human"))["total"] == 1)
        assert ok(c.get("/api/stats"))["new_friends"] == 1


def test_real_scheduler_and_bad_receipt(admin, acct):
    c = admin
    path = f"/api/accounts/{acct}"
    with connected(c, acct) as ws, ThreadPoolExecutor(1) as pool:
        pull(c, acct, ws, pool)
        job = {
            "name": "定时发送",
            "kind": "send",
            "account": acct,
            "schedule": {"mode": "now"},
            "payload": {"body": "预约提醒", "targets": [{"kind": "user", "qq": TARGET}]},
        }
        assert c.post("/api/jobs", json=job).status_code == 400
        grant(c, acct)
        jid = ok(c.post("/api/jobs", json=job))["id"]
        assert (
            rpc(ws, "send_private_msg", {"message_id": 111})["message"][0]["data"]["text"]
            == "预约提醒"
        )
        eventually(lambda: ok(c.get(f"/api/jobs/{jid}"))["state"] == "done")
        assert ok(c.get("/api/messages"))["items"][0]["run_id"] is not None
        for code, status in [(1404, "failed"), (0, "unknown")]:
            data = {"target": job["payload"]["targets"][0], "body": "回执测试 " + str(code)}
            f = pool.submit(c.post, path + "/send", json=data)
            rpc(ws, "send_private_msg", {}, code)
            assert f.result(5).status_code == 400
            assert ok(c.get("/api/messages"))["items"][0]["status"] == status
        assert "重复" in c.post(path + "/send", json=data).text
        msg = graph(acct, [{"type": "reply", "value": "收到 {{text}}"}], "keyword", keyword="帮助")
        ok(c.post("/api/jobs", json=msg))
        message(ws, 222, "帮助")
        assert (
            rpc(ws, "send_private_msg", {"message_id": 1})["message"][0]["data"]["text"]
            == "收到 帮助"
        )
        eventually(lambda: ok(c.get("/api/stats"))["success"] == 2)


@pytest.mark.parametrize("action", ["resume", "cancel"])
def test_pause_midflight_keeps_exact_progress(admin, action):
    c = admin
    aid = create(c, policy={"per_minute": 30})
    path = f"/api/accounts/{aid}"
    second = "33445566"
    with connected(c, aid) as ws, ThreadPoolExecutor(1) as pool:
        f = pool.submit(c.post, path + "/sync/user")
        rpc(
            ws, "get_friend_list", [{"user_id": int(qq), "nickname": qq} for qq in (TARGET, second)]
        )
        ok(f.result(5))
        people = ok(c.get(path + "/contacts"))["items"]
        for person in people:
            ok(
                c.put(
                    path + "/contacts/" + str(person["id"]),
                    json={
                        "qq": person["qq"],
                        "consent": "allowed",
                        "proof": "客户同意",
                        "policy": {"scopes": ["job"]},
                    },
                )
            )
        job = {
            "name": "暂停恢复",
            "kind": "send",
            "account": aid,
            "schedule": {"mode": "now"},
            "payload": {
                "body": "测试暂停恢复",
                "targets": [{"kind": "user", "qq": v} for v in (TARGET, second)],
            },
        }
        jid = ok(c.post("/api/jobs", json=job))["id"]
        jpath = f"/api/jobs/{jid}"
        assert rpc(ws, "send_private_msg", {"message_id": 1})["user_id"] == int(TARGET)
        ok(c.post(jpath + "/pause"))
        eventually(lambda: ok(c.get("/api/runs"))["items"][0]["state"] == "paused")
        assert ok(c.get("/api/messages"))["total"] == 1
        assert c.put(jpath, json=job).status_code == 400
        ok(c.post(jpath + "/" + action))
        if action == "resume":
            assert rpc(ws, "send_private_msg", {"message_id": 2})["user_id"] == int(second)
            eventually(lambda: ok(c.get(jpath))["state"] == "done")
            assert ok(c.get("/api/runs"))["items"][0]["success"] == 2
            assert ok(c.get("/api/messages"))["total"] == 2
        else:
            assert ok(c.get("/api/runs"))["items"][0]["state"] == "cancelled"
            assert ok(c.get("/api/messages"))["total"] == 1


def test_purposes_must_be_authorized_separately(admin, acct):
    c = admin
    path = f"/api/accounts/{acct}"
    target = {"kind": "user", "qq": TARGET}
    with connected(c, acct) as ws, ThreadPoolExecutor(1) as pool:
        pull(c, acct, ws, pool)
        message(ws, 112, "同意联系")
        person = eventually(
            lambda: next(
                (x for x in ok(c.get(path + "/contacts"))["items"] if x["consent"] == "allowed"),
                None,
            )
        )
        assert person["policy"]["scopes"] == ["manual"]
        job = {
            "kind": "send",
            "account": acct,
            "name": "定时通知",
            "payload": {"targets": [target], "body": "通知"},
        }
        denial = c.post("/api/jobs", json=job)
        assert denial.status_code == 400 and "用途" in denial.text
        grant(c, acct, policy={"scopes": ["job"]})
        assert c.post(path + "/send", json={"target": target, "body": "私聊"}).status_code == 400
        notice = ok(
            c.post("/api/jobs", json={**job, "schedule": {"mode": "once", "at": now() + 3600}})
        )
        assert notice["state"] == "active"
        message(ws, 113, "退订")
        eventually(lambda: ok(c.get(path + "/contacts"))["items"][0]["consent"] == "unsubscribed")
        message(ws, 114, "同意联系")
        eventually(lambda: ok(c.get(path + "/contacts"))["items"][0]["consent"] == "allowed")
        assert ok(c.get(path + "/contacts"))["items"][0]["policy"]["scopes"] == ["manual"]


def test_clean_disconnect_reconnect_and_protocol_status(admin, acct):
    c = admin
    for _ in range(5):
        with connected(c, acct):
            data = ok(c.get(f"/api/accounts/{acct}/capabilities"))
            checks = {item["action"]: item for item in data}
            assert checks["get_login_info"]["ok"] is True
            assert checks["get_version_info"]["code"] == 0
            assert "ok" not in checks["send_private_msg"]
        eventually(lambda: not ok(c.get("/api/accounts"))[0]["connected"])
        assert not ok(c.get("/api/accounts"))[0]["online"]
