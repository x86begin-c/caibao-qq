"""Only a verified accepted request permits private conversation. Bulk uses separate scopes."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import QQ, TEST_PASSWORD, create, eventually, ok
from test_onebot import GROUP, TARGET, connected, grant, message, pull, rpc

from app.db import DB, Contact, now


def prepare(c, aid, ws, pool):
    url = f"/api/accounts/{aid}/groups/{GROUP}/friends"
    future = pool.submit(
        c.post, url, json={"qq": TARGET, "verification": "共同群里交流的事项，希望可以私聊。"}
    )
    params = rpc(
        ws,
        "get_group_member_info",
        {"group_id": int(GROUP), "user_id": int(TARGET), "card": "成员甲"},
    )
    assert params["user_id"] == int(TARGET)
    t = ok(future.result(5))
    assert t["kind"] == "add_friend" and t["status"] == "pending" and t["subtype"] == "prepared"
    assert c.post(url, json={"qq": TARGET}).status_code == 409
    return f"/api/tickets/{t['id']}"


@pytest.mark.parametrize("verification", ["notice", "sync"])
def test_group_friend_approval_gate(admin, acct, verification):
    c = admin
    path = f"/api/accounts/{acct}"
    url = path + f"/groups/{GROUP}/friends"
    with connected(c, acct) as ws, ThreadPoolExecutor(1) as pool:
        assert c.post(url, json={"qq": TARGET}).status_code == 403
        pull(c, acct, ws, pool, True)
        assert c.post(url, json={"qq": QQ}).status_code == 400
        t = prepare(c, acct, ws, pool)
        assert ok(c.get(path + "/contacts"))["items"][0]["consent"] == "unknown"
        assert ok(c.post(t + "/submitted"))["subtype"] == "submitted"
        assert c.post(t + "/submitted").status_code == 409
        assert c.post(t, json={"approve": True}).status_code == 409
        assert c.post(t + "/manual-consent").status_code == 409
        body = {"body": "人工会话", "target": {"kind": "user", "qq": TARGET}}
        assert c.post(path + "/send", json=body).status_code == 400
        if verification == "sync":
            pull(c, acct, ws, pool)
        else:
            ws.send_json(
                {
                    "post_type": "notice",
                    "notice_type": "friend_add",
                    "time": now(),
                    "self_id": int(QQ),
                    "user_id": int(TARGET),
                }
            )
        row = eventually(
            lambda: ok(c.get("/api/tickets?kind=add_friend&status=approved"))["items"]
        )[0]
        assert row["listed"] and not row["can_chat"]
        assert c.post(url, json={"qq": TARGET}).status_code == 409
        assert c.post(path + "/send", json=body).status_code == 400
        ok(c.post(t + "/manual-consent"))
        assert ok(c.get("/api/tickets?kind=add_friend"))["items"][0]["can_chat"]
        assert not ok(c.get(path + "/audience"))["total"]
        future = pool.submit(c.post, path + "/send", json=body)
        assert rpc(ws, "send_private_msg", {"message_id": 726})["user_id"] == int(TARGET)
        assert ok(future.result(5))["message_id"] == "726"


def test_optout_ends_group_friend_tracking(admin, acct):
    c = admin
    path = f"/api/accounts/{acct}"
    with connected(c, acct) as ws, ThreadPoolExecutor(1) as pool:
        pull(c, acct, ws, pool, True)
        t = prepare(c, acct, ws, pool)
        message(ws, 800, "退订", GROUP)
        eventually(lambda: ok(c.get("/api/tickets?kind=add_friend&status=rejected"))["total"] == 1)
        assert c.post(t + "/submitted").status_code == 409
        assert c.post(path + f"/groups/{GROUP}/friends", json={"qq": TARGET}).status_code == 403
        pull(c, acct, ws, pool)
        assert ok(c.get("/api/tickets?kind=add_friend"))["items"][0]["status"] == "rejected"
        assert c.post(t + "/manual-consent").status_code == 409


def test_scoped_audience_and_mixed_bulk(admin):
    c = admin
    aid = create(c, policy={"per_minute": 60})
    path = f"/api/accounts/{aid}"
    with connected(c, aid) as ws, ThreadPoolExecutor(1) as pool:
        pull(c, aid, ws, pool, True)
        grant(c, aid, "group", {"scopes": ["job"], "automation": False})
        assert ok(c.get(path + "/audience?kind=group"))["excluded"] == 1
        grant(c, aid, "group", {"scopes": ["job"], "automation": True})
        users = ["45670001", "45670002", "45670003", "45670004", "45670005"]
        f = pool.submit(c.post, path + "/sync/user")
        rpc(ws, "get_friend_list", [{"user_id": int(u), "nickname": "顾客" + u} for u in users])
        ok(f.result(5))
        for person in ok(c.get(path + "/contacts"))["items"]:
            i = users.index(person["qq"])
            ok(
                c.put(
                    path + "/contacts/" + str(person["id"]),
                    json={
                        "qq": users[i],
                        "category": "客户组",
                        "tags": ["会员"],
                        "stage": "interested",
                        "consent": ["allowed", "unknown", "blocked", "unsubscribed", "allowed"][i],
                        "policy": {"scopes": ["manual"] if i == 4 else ["job"]},
                        "proof": "测试用明确许可",
                    },
                )
            )
        d = ok(
            c.get(
                path + "/audience",
                params={"category": "客户组", "tag": "会员", "stage": "interested"},
            )
        )
        assert d["total"] == 1 and d["excluded"] == 4
        assert d["items"][0]["qq"] == users[0] and d["categories"] == ["客户组"]
        assert ok(c.get(path + "/audience", params={"tag": "会"}))["total"] == 0
        groups = ok(c.get(path + "/audience?kind=group"))
        assert groups["total"] == 1
        targets = [{"kind": r["kind"], "qq": r["qq"]} for r in d["items"] + groups["items"]]
        job = {
            "name": "群发",
            "account": aid,
            "kind": "send",
            "payload": {"targets": targets, "body": "通知"},
        }
        bad = {
            **job,
            "payload": {"targets": [*targets, {"kind": "user", "qq": users[3]}], "body": "通知"},
        }
        assert c.post("/api/jobs", json=bad).status_code == 400
        jid = ok(c.post("/api/jobs", json=job))["id"]
        assert rpc(ws, "send_private_msg", {"message_id": 44})["user_id"] == int(users[0])
        assert rpc(ws, "send_group_msg", {"message_id": 45})["group_id"] == int(GROUP)
        eventually(lambda: ok(c.get(f"/api/jobs/{jid}"))["state"] == "done")
        execution = ok(c.get(f"/api/runs?jid={jid}"))["items"][0]
        assert execution["success"] == 2 and not execution["failed"]
        assert ok(c.get("/api/stats"))["trend"][-1]["sent"] == 2


def test_selected_friend_grants_are_explicit_limited_and_atomic(admin, acct):
    other = create(admin, qq="99882233", token="second-test-permission")
    base = f"/api/accounts/{acct}"
    path = base + "/friends/broadcast-"
    with DB.begin() as db:
        people = []
        for i, state in enumerate(
            ["unknown", "allowed", "blocked", "unsubscribed", "allowed", "unknown", "unknown"]
        ):
            row = Contact(
                account=other if i == 6 else acct,
                kind="user",
                qq=QQ if i == 4 else str(99880000 + i),
                listed=i != 5,
                consent=state,
                proof="之前的许可" if i == 1 else "",
                policy={"scopes": ["job"] if i == 4 else ["manual", "ai"], "welcome": "保留"},
            )
            db.add(row)
            people.append(row)
    refs = [dict(id=r.id, qq=r.qq) for r in people]
    view = ok(admin.post(path + "preview", json={"friends": refs[:6]}))
    assert [c["state"] for c in view] == [
        "unknown",
        "scope",
        "blocked",
        "unsubscribed",
        "self",
        "removed",
    ]
    assert ok(admin.get(base + "/audience"))["total"] == 0
    grant = dict(friends=refs[:2], proof="活动报名表中勾选接收通知", confirmed=True)
    for change in [
        dict(proof="  "),
        dict(confirmed=False),
        dict(confirmed=1),
        dict(friends=[refs[0]] * 2),
    ]:
        assert admin.post(path + "grant", json=grant | change).status_code in (400, 422)
    for ref in [*refs[2:], dict(refs[1], qq="77889911")]:
        assert (
            admin.post(path + "grant", json=dict(grant, friends=[refs[0], ref])).status_code == 409
        )
    assert ok(admin.get(base + "/audience"))["total"] == 0
    assert ok(admin.post(path + "grant", json=grant)) == {"changed": 2}
    with DB() as db:
        first, second = [db.get(Contact, c.id) for c in people[:2]]
        assert first.policy == {"scopes": ["job"], "welcome": "保留"}
        assert second.policy["scopes"] == ["manual", "ai", "job"]
        assert "之前的许可" in second.proof and grant["proof"] in second.proof
    assert admin.post(path + "grant", json=grant).status_code == 409
    assert ok(admin.get("/api/messages"))["total"] == 0
    job = dict(
        account=acct,
        kind="send",
        name="选择好友",
        payload=dict(body="测试通知", targets=[dict(kind="user", qq=QQ)]),
    )
    assert admin.post("/api/jobs", json=job).status_code == 400
    with connected(admin, acct) as ws:
        job["payload"]["targets"] = [{"kind": "user", "qq": c.qq} for c in people[:2]]
        jid = ok(admin.post("/api/jobs", json=job))["id"]
        for i, c in enumerate(people[:2]):
            assert rpc(ws, "send_private_msg", {"message_id": 501 + i})["user_id"] == int(c.qq)
        eventually(lambda: ok(admin.get(f"/api/jobs/{jid}"))["state"] == "done")
        assert ok(admin.get("/api/messages"))["total"] == 2
    for role in ["operator", "viewer"]:
        user = dict(name="visitor" + role, password=TEST_PASSWORD)
        if role == "operator":
            for r in ["operator", "viewer"]:
                ok(admin.post("/api/users", json=dict(user, name="visitor" + r, role=r)))
        ok(admin.post("/api/logout"))
        ok(admin.post("/api/login", json=user))
        assert admin.post(path + "grant", json=grant).status_code == 403
        if role == "viewer":
            assert admin.post(path + "preview", json=dict(friends=refs[:2])).status_code == 403
