"""Real HTTP/database paths and a local OneBot peer. No contacts outside this test."""

import asyncio
from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import QQ, create, eventually, ok, register
from test_onebot import GROUP, TARGET, connected, grant, message, pull, rpc

from app import onebot, people
from app.core import seal
from app.db import DB, Contact, Ticket, now
from app.main import recover


def path(aid):
    return f"/api/accounts/{aid}/requests"


def request(aid, kind="friend_request", subtype="", qq=TARGET, **kwargs):
    with DB.begin() as db:
        row = Ticket(
            account=aid,
            qq=qq,
            group=GROUP if kind == "group_request" else "",
            kind=kind,
            subtype=subtype,
            flag=seal(f"{kind}-{qq}"),
            **kwargs,
        )
        db.add(row)
    return row.id


def test_batch_group_applications_are_verified_by_qq(admin, acct):
    url = path(acct)
    c = admin
    data = {
        "kind": "join_group",
        "numbers": [GROUP, GROUP, "bad", "11223344", "44445555", "55667788"],
        "verification": "申请加入 {群号}",
    }
    with DB.begin() as db:
        db.add_all(
            [
                Contact(account=acct, kind="group", qq="44445555", listed=True),
                Contact(account=acct, kind="group", qq="55667788", consent="blocked"),
            ]
        )
    preview = ok(c.post(url + "/prepare", json=data))
    assert preview["count"] == 2 and preview["preview"]
    assert [x["reason"] for x in preview["items"]] == [
        "",
        "本批重复",
        "号码格式不正确",
        "",
        "已加入群聊",
        "已拒绝联系或退订",
    ]
    assert ok(c.get("/api/tickets"))["total"] == 0
    data["preview"] = False
    result = ok(c.post(url + "/prepare", json=data))
    assert result["count"] == 2
    assert ok(c.post(url + "/prepare", json=data))["count"] == 0
    tid = result["items"][0]["id"]
    assert ok(c.get(url + "?section=groups&q=加入"))["total"] == 2
    assert ok(c.post(f"/api/tickets/{tid}/submitted"))["subtype"] == "submitted"
    assert c.post(f"/api/tickets/{tid}/submitted").status_code == 409
    assert c.post(f"/api/tickets/{tid}", json={"approve": True, "note": "ok"}).status_code == 409
    assert ok(c.get("/api/requests/summary"))["submitted"] == 1
    with connected(c, acct) as ws, ThreadPoolExecutor(1) as pool:
        ev = {
            "post_type": "notice",
            "notice_type": "group_increase",
            "group_id": 11223344,
            "time": now(),
            "self_id": int(QQ),
        }
        ws.send_json({**ev, "user_id": int(TARGET)})
        ws.send_json({**ev, "user_id": int(QQ)})
        eventually(lambda: ok(c.get(url + "?section=groups&status=approved"))["total"] == 1)
        assert ok(c.get(url + "?section=groups"))["items"][0]["group"] == GROUP
        future = pool.submit(c.post, f"/api/accounts/{acct}/sync/group")
        rpc(ws, "get_group_list", [{"group_id": int(GROUP)}, {"group_id": 11223344}])
        assert ok(future.result(5))["confirmed"] == 1
    assert ok(c.get("/api/requests/summary"))["confirmed"] == 2
    assert ok(c.get(url + "?section=groups"))["total"] == 0


def test_selected_members_fresh_list_and_optout(admin, acct):
    c = admin
    url = path(acct) + "/prepare"
    blocked = "55556666"
    register(c, acct, blocked, consent="unsubscribed")
    numbers = [QQ, TARGET, blocked, "56789012", "44446666", "56789012", "22223333"]
    payload = {
        "kind": "add_friend",
        "numbers": numbers,
        "group": GROUP,
        "verification": "你好{昵称}，来自{群号}",
    }
    assert c.post(url, json=payload).status_code == 403
    with connected(c, acct) as ws, ThreadPoolExecutor(1) as pool:
        pull(c, acct, ws, pool, True)
        pull(c, acct, ws, pool)
        members = [{"user_id": int(s), "group_id": int(GROUP), "card": "小溪"} for s in numbers[:4]]
        members.append({"user_id": 44446666, "group_id": 99999999})

        def submit(preview, records):
            f = pool.submit(c.post, url, json={**payload, "preview": preview})
            assert rpc(ws, "get_group_member_list", records) == {"group_id": int(GROUP)}
            return ok(f.result(5))

        assert submit(True, members)["count"] == 1
        assert submit(False, members[:-2])["count"] == 0
        result = submit(False, members)
        assert result["count"] == 1
        assert [row["reason"] for row in result["items"]][:4] == [
            "当前账号",
            "已是好友",
            "已拒绝联系或退订",
            "",
        ]
        assert result["items"][3]["verification"] == "你好小溪，来自" + GROUP
        assert submit(False, members)["count"] == 0
        record = ok(c.get(path(acct) + "?section=friends"))["items"][0]
        assert (
            record["name"] == "小溪" and not record["can_chat"] and record["consent"] == "unknown"
        )
        assert "flag" not in record
        message(ws, 899, "退订", GROUP, "56789012")
        eventually(lambda: ok(c.get(path(acct) + "?section=friends&status=rejected"))["total"] == 1)


def test_batch_approval_strict_scope_and_roles(admin, acct):
    c = admin
    other = create(c, qq="87778888", token="another-approved-test")
    first = request(acct)
    second = request(acct, "group_request", "add")
    invite = request(acct, "group_request", "invite")
    cross = request(other)
    foreign = request(acct, "human")
    with connected(c, acct) as ws, ThreadPoolExecutor(1) as pool:
        url = path(acct) + "/review"
        f = pool.submit(
            c.post,
            url,
            json={"ids": [first, first, invite, cross, second, foreign], "approve": True},
        )
        assert rpc(ws, "set_friend_add_request") == {
            "flag": "friend_request-" + TARGET,
            "approve": True,
        }
        assert rpc(
            ws,
            "get_group_member_info",
            {"user_id": int(QQ), "group_id": int(GROUP), "role": "member"},
        )["no_cache"]
        rows = ok(f.result(5))["items"]
        assert [x["state"] for x in rows] == ["approved", "skipped", "skipped", "failed", "skipped"]
        assert "管理员" in rows[3]["reason"]
        f = pool.submit(
            c.post, url, json={"ids": [first, second], "approve": False, "note": "未满足条件"}
        )
        rpc(
            ws,
            "get_group_member_info",
            {"user_id": int(QQ), "group_id": int(GROUP), "role": "owner"},
        )
        assert rpc(ws, "set_group_add_request") == {
            "flag": "group_request-" + TARGET,
            "sub_type": "add",
            "approve": False,
        }
        assert [x["state"] for x in ok(f.result(5))["items"]] == ["skipped", "rejected"]
    data = ok(c.get(path(acct)))
    assert data["total"] == 1 and not data["items"][0]["reviewable"]
    assert "flag" not in data["items"][0]
    assert ok(c.get("/api/requests/summary?aid=" + str(other)))["friend_request"] == 1
    assert ok(c.get(path(other)))["items"][0]["status"] == "pending"


@pytest.mark.parametrize("failure", [TimeoutError(), onebot.ReplyLost("连接中断")])
def test_lost_response_cannot_be_replayed(admin, acct, monkeypatch, failure):
    calls = []

    async def lost(*args, **kwargs):
        calls.append(args)
        raise failure

    monkeypatch.setattr(onebot, "call", lost)
    tid = request(acct)
    url = path(acct)
    another = request(acct, qq="56432900")
    data = {"ids": [tid], "approve": True}
    res = ok(admin.post(url + "/review", json={"ids": [tid, another], "approve": True}))
    assert [r["state"] for r in res["items"]] == ["unknown", "skipped"]
    assert ok(admin.get(url))["items"][0]["id"] == another
    assert ok(admin.post(url + "/review", json=data))["items"][0]["state"] == "skipped"
    reconcile = url + f"/{tid}/reconcile"
    assert admin.post(reconcile, json={"approve": True}).status_code == 400
    checked = ok(admin.post(reconcile, json={"approve": True, "note": "QQ 显示已同意"}))
    assert checked["status"] == "approved" and "flag" not in checked
    assert admin.post(reconcile, json={"approve": False, "note": "再次确认"}).status_code == 409
    assert len(calls) == 1


def test_interrupted_approvals_require_manual_confirmation(admin, acct):
    request(acct, status="processing")
    request(acct, "human", status="processing")
    recover()
    assert ok(admin.get(path(acct) + "?status=unknown"))["total"] == 1
    assert ok(admin.get("/api/tickets?kind=human&status=pending"))["total"] == 1


def test_friend_rules_and_limits(admin, acct):
    c = admin
    rule = f"/api/accounts/{acct}/friend-rule"
    data = {
        "friend_mode": "exact",
        "friend_keywords": "HELLO，阿语",
        "friend_exclude": "转发",
        "friend_daily": 1,
    }
    for text, expected in [
        ("hello", True),
        ("hello world", False),
        ("转发", False),
        ("阿语", True),
    ]:
        assert ok(c.post(rule + "/preview", json={**data, "text": text}))["matched"] is expected
    assert c.put(rule, json={**data, "friend_keywords": "，，"}).status_code == 400
    assert ok(c.get(rule))["used"] == 0
    ok(c.put(rule, json=data))

    def event(ws, num, word):
        ws.send_json(
            dict(
                post_type="request",
                request_type="friend",
                user_id=56789000 + num,
                comment=word,
                flag="flag" + str(num),
                self_id=int(QQ),
            )
        )

    with connected(c, acct) as ws:
        event(ws, 1, "hello")
        assert rpc(ws, "set_friend_add_request")["flag"] == "flag1"
        event(ws, 2, "阿语")
        eventually(lambda: ok(c.get(path(acct)))["total"] == 1)
        assert ok(c.get(rule))["used"] == 1
        assert not ok(c.post(rule + "/preview", json={**data, "text": "hello"}))["matched"]
        ok(c.put(rule, json={"friend_mode": "all", "friend_exclude": "广告"}))
        event(ws, 3, "广告")
        event(ws, 4, "")
        assert rpc(ws, "set_friend_add_request")["flag"] == "flag4"
        ok(c.put(rule, json={"friend_mode": "off", "friend_keywords": "hello"}))
        event(ws, 5, "hello")
        eventually(lambda: ok(c.get(path(acct)))["total"] == 3)
        assert ok(c.get(rule))["used"] == 2


def test_group_rule_member_opt_in_and_no_unsolicited_send(admin, acct):
    c = admin
    rule = f"/api/accounts/{acct}/groups/{GROUP}/request-rule"
    data = {"field": "friend_trigger", "keywords": "加我好友，搭子", "enabled": True}
    with connected(c, acct) as ws, ThreadPoolExecutor(1) as pool:
        pull(c, acct, ws, pool, True)
        assert c.put(rule, json=data).status_code == 400
        grant(c, acct, "group", {"automation": True, "welcome": "保留"})
        ok(c.put(rule, json=data))
        message(ws, 799, "请不要加我好友", GROUP)
        message(ws, 800, "搭子", GROUP)
        message(ws, 801, "加我好友", GROUP)
        eventually(lambda: ok(c.get("/api/messages"))["total"] == 3)
        rows = ok(c.get(path(acct) + "?section=friends"))["items"]
        assert len(rows) == 1 and rows[0]["qq"] == TARGET and not rows[0]["can_chat"]
        f = pool.submit(c.put, rule, json={**data, "field": "approval"})
        rpc(
            ws,
            "get_group_member_info",
            {"user_id": int(QQ), "group_id": int(GROUP), "role": "admin"},
        )
        ok(f.result(5))
        group = ok(c.get(f"/api/accounts/{acct}/contacts?kind=group"))["items"][0]
        assert group["policy"]["auto_approve"] and group["policy"]["welcome"] == "保留"
        assert group["policy"]["friend_trigger"] == data["keywords"]
        message(ws, 802, "退订", GROUP)
        message(ws, 803, "加我好友", GROUP)
        eventually(lambda: ok(c.get("/api/messages"))["total"] == 5)
        assert not ok(c.get(path(acct) + "?section=friends"))["total"]
    ok(c.put(rule, json={**data, "enabled": False}))


def test_bad_input_and_viewer(admin, acct):
    url = path(acct)
    for data in [
        {"kind": "add_friend", "numbers": [TARGET]},
        {"kind": "join_group", "numbers": [GROUP] * 101},
        {"kind": "join_group", "group": GROUP, "numbers": [TARGET]},
    ]:
        assert admin.post(url + "/prepare", json=data).status_code == 422
    login = dict(name="reviewuser", password="another-Password1")
    ok(admin.post("/api/users", json={**login, "role": "viewer"}))
    ok(admin.post("/api/login", json=login))
    assert admin.post(url + "/review", json={"ids": [1], "approve": True}).status_code == 403
    assert (
        admin.post(url + "/prepare", json={"kind": "join_group", "numbers": [GROUP]}).status_code
        == 403
    )
    assert admin.get(f"/api/accounts/{acct}/friend-rule").status_code == 403
    assert (
        admin.post(f"/api/accounts/{acct}/friend-rule/preview", json={"text": "x"}).status_code
        == 403
    )


def test_cancelled_auto_review_does_not_stay_in_progress(admin, acct, monkeypatch):
    async def cancelled(*args, **kwargs):
        raise asyncio.CancelledError

    monkeypatch.setattr(onebot, "call", cancelled)
    tid = request(acct)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(people.resolve(tid, True, "自动审批", "系统"))
    pending = ok(admin.get(path(acct) + "?status=unknown"))
    assert pending["total"] == 1 and "核实" in pending["items"][0]["result"]


def test_only_matching_account_and_contact_type_affect_search(admin, acct):
    with DB.begin() as db:
        db.add(Contact(account=acct, kind="group", qq=TARGET, alias="同号群聊"))
        db.add(Contact(account=acct, kind="user", qq=TARGET, name="同号个人"))
    tid = request(acct)
    url = path(acct)
    assert ok(admin.get(url, params={"q": "同号群聊"}))["total"] == 0
    assert ok(admin.get(url, params={"q": "同号个人"}))["items"][0]["id"] == tid


def test_exact_number_without_group_uses_only_verified_profile(admin, acct):
    url = path(acct) + "/prepare"
    blocked, unknown, found = "55556666", "56789012", "4123456789"
    register(admin, acct, blocked, consent="unsubscribed")
    payload = {
        "kind": "add_friend",
        "by_number": True,
        "numbers": [QQ, blocked, TARGET, found, found, unknown, "00", "4294967296"],
        "verification": "你好{昵称} {QQ号}",
    }
    for bad in (
        {"by_number": False},
        {"by_number": 1},
        {"kind": "join_group"},
        {"group": GROUP},
        {"verification": "{群号}"},
    ):
        assert admin.post(url, json={**payload, **bad}).status_code == 422
    with connected(admin, acct) as ws, ThreadPoolExecutor(1) as pool:
        for preview in (True, False):
            task = pool.submit(admin.post, url, json={**payload, "preview": preview})
            rpc(ws, "get_friend_list", [{"user_id": int(TARGET)}])
            assert rpc(
                ws,
                "get_stranger_info",
                {
                    "user_id": int(found),
                    "nickname": "小溪",
                    "other": "private data",
                },
            ) == {"user_id": int(found), "no_cache": True}
            assert rpc(
                ws,
                "get_stranger_info",
                {
                    "user_id": int(found),
                    "nickname": "错误账号",
                },
            )["user_id"] == int(unknown)
            result = ok(task.result(5))
            rows = result["items"]
            assert result["count"] == 1 and "private data" not in str(result)
            assert [r["reason"] for r in rows[:5]] == [
                "当前账号",
                "已拒绝联系或退订",
                "已是好友，请同步名单",
                "",
                "本批重复",
            ]
            assert all(r["reason"] and "id" not in r for r in rows[5:])
            assert rows[3]["verification"] == "你好小溪 " + found
            if preview:
                assert "id" not in rows[3]
                with DB() as db:
                    assert not db.query(Ticket).filter_by(account=acct, qq=found).count()
        tid = rows[3]["id"]
        duplicate = ok(admin.post(url, json={**payload, "numbers": [found]}))
        assert duplicate["count"] == 0 and "已有待处理" in duplicate["items"][0]["reason"]
        with DB() as db:
            t = db.get(Ticket, tid)
            assert t.group == "" and t.qq == found and t.subtype == "prepared"
            assert db.query(Contact).filter_by(account=acct, qq=found).one().source == "QQ 号搜索"
        assert (
            admin.post(path(acct) + "/submit", json={"ids": [tid], "confirmed": True}).status_code
            == 409
        )
        marked = ok(admin.post(f"/api/tickets/{tid}/submitted"))
        assert marked["subtype"] == "submitted" and marked["status"] == "pending"
