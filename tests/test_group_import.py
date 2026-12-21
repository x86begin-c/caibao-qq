"""Import creates review records only, never network requests or fake membership."""

from conftest import create, ok
from sqlalchemy import func, select

from app.db import DB, Account, Contact, Ticket, User, WeChatSpace, WeChatTask

BASE = "/api/group-import/"
CATEGORIES = "/api/account-categories"


def qq(c, n):
    return create(c, qq=str(99990000 + n), token=f"fixture-account-{n:03d}")


def group(aid, n, **fields):
    defaults = {
        "listed": True,
        "name": f"班级 {n}",
        "members": 90,
        "tags": ["测试"],
        "category": "科目",
    }
    return Contact(account=aid, qq=str(610000 + n), kind="group", **{**defaults, **fields})


def preview(c, plan):
    return ok(c.post(BASE + "preview", json=plan))


def register(c, plan, snapshot, keys, **extra):
    return c.post(
        BASE + "register",
        json={**plan, "snapshot": snapshot, "confirmed": True, "keys": keys, **extra},
    )


def test_category_batch_atomicity_no_connection_changes(admin, acct):
    other = qq(admin, 2)
    with DB() as db:
        before = db.get(Account, acct).fields("category")
    data = dict(channel="qq", category="教学服务", ids=[acct, other])
    assert ok(admin.put(CATEGORIES, json=data)) == {"updated": 2}
    assert (
        admin.put(
            CATEGORIES, json={**data, "ids": [acct, 999999], "category": "不应写入"}
        ).status_code
        == 404
    )
    assert admin.put(CATEGORIES, json={**data, "category": "x" * 49}).status_code == 422
    assert [a["category"] for a in ok(admin.get("/api/accounts"))] == ["教学服务", "教学服务"]
    with DB() as db:
        assert db.get(Account, acct).fields("category") == before
    ok(admin.put(CATEGORIES, json={**data, "category": "", "ids": [other]}))
    assert [a["category"] for a in ok(admin.get("/api/accounts"))] == ["教学服务", ""]


def test_multi_target_exclusions_stale_replay_and_application_center(admin, acct):
    first, second, exclude = [qq(admin, n) for n in (1, 2, 3)]
    plan = dict(
        channel="qq",
        source=acct,
        targets=[first, second],
        exclude=[exclude],
        verification="申请加入 {群号}",
    )
    with DB.begin() as db:
        db.add_all(group(acct, n) for n in range(1, 7))
        db.add_all(
            [
                group(acct, 7, listed=False),
                group(first, 1),
                group(second, 2),
                group(exclude, 3),
                group(second, 5, listed=False, consent="blocked"),
                Ticket(account=second, kind="join_group", group="610001", subtype="submitted"),
                Ticket(account=exclude, kind="join_group", group="610004", subtype="prepared"),
                Ticket(account=first, kind="join_group", group="610005", status="rejected"),
            ]
        )
    result = preview(admin, plan)
    rows = result["items"]
    assert len(rows) == 6
    assert [r["available"] for r in rows] == [[], [first], [], [], [first], [first, second]]
    assert rows[0]["reasons"] == {str(first): "joined", str(second): "applied"}
    assert rows[2]["excluded"] == rows[3]["excluded"] == [exclude]
    assert rows[4]["reasons"] == {str(second): "blocked"}
    assert preview(admin, {**plan, "history": True})["items"][4]["available"] == []
    keys = [r["key"] for r in rows if r["available"]]
    stamp = result["snapshot"]
    assert register(admin, plan, stamp, keys, confirmed=False).status_code == 400
    assert register(admin, plan, stamp, [rows[0]["key"]]).status_code == 409
    assert register(admin, plan, stamp, keys + [keys[0]]).status_code == 400
    assert register(admin, {**plan, "targets": [second]}, stamp, keys).status_code == 409
    with DB.begin() as db:
        db.add(group(second, 6))
    assert register(admin, plan, stamp, keys).status_code == 409
    with DB() as db:
        assert db.scalar(select(func.count()).select_from(Ticket)) == 3
    stamp = preview(admin, plan)["snapshot"]
    done = ok(register(admin, plan, stamp, keys))
    assert done == {"count": 3, "targets": [{"id": first, "count": 3}]}
    assert register(admin, plan, stamp, keys).status_code == 409
    with DB() as db:
        tasks = list(db.scalars(select(Ticket).filter_by(account=first, status="pending")))
        assert {t.group for t in tasks} == {"610002", "610005", "610006"}
        assert all(t.subtype == "prepared" and t.body == "申请加入 " + t.group for t in tasks)
        assert not db.scalar(select(Contact).filter_by(account=first, qq="610002"))
    assert not any(r["available"] for r in preview(admin, plan)["items"])


def test_import_all_over_page_and_batch_boundary(admin, acct):
    a, b = qq(admin, 1), qq(admin, 2)
    with DB.begin() as db:
        db.add_all(group(acct, n) for n in range(137))
    plan = dict(channel="qq", source=acct, targets=[a, b])
    data = preview(admin, plan)
    result = ok(register(admin, plan, data["snapshot"], [r["key"] for r in data["items"]]))
    assert result["count"] == 274
    assert result["targets"] == [{"id": a, "count": 137}, {"id": b, "count": 137}]
    with DB() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(Ticket)
                .filter_by(kind="join_group", status="pending")
            )
            == 274
        )
    assert all(not r["available"] for r in preview(admin, plan)["items"])


def test_bad_selection_and_permissions(admin, acct):
    other = qq(admin, 1)
    args = {"source": acct, "targets": [other], "channel": "qq"}
    for changes in [{"targets": [acct]}, {"targets": [other, other]}, {"exclude": [other]}]:
        assert admin.post(BASE + "preview", json={**args, **changes}).status_code == 400
    assert admin.post(BASE + "preview", json={**args, "targets": [999999]}).status_code == 404
    with DB.begin() as db:
        db.scalar(select(User).filter_by(name="admin")).role = "viewer"
    assert admin.post(BASE + "preview", json=args).status_code == 403
    assert (
        admin.put(CATEGORIES, json=dict(ids=[acct], category="替换", channel="qq")).status_code
        == 403
    )


def test_wechat_manual_only_and_no_account_leak(admin):
    a, b = [ok(admin.post("/api/wechat", json={"name": name}))["id"] for name in ("甲店", "乙店")]
    ok(admin.put(CATEGORIES, json={"ids": [a, b], "category": "客服", "channel": "wechat"}))
    assert all(s["category"] == "客服" for s in ok(admin.get("/api/wechat")))
    for sid, names in [(a, ["交流群", "兴趣组"]), (b, ["交流群"])]:
        ok(admin.post(f"/api/wechat/{sid}/contacts", json={"kind": "group", "names": names}))
    with DB.begin() as db:
        other = User(name="other", role="admin", digest="test")
        db.add(other)
        db.flush()
        private = WeChatSpace(owner=other.id, name="另一个账号", salt="0" * 48)
        db.add(private)
        db.flush()
        secret_id = private.id
    args = dict(channel="wechat", source=a, targets=[b])
    assert admin.post(BASE + "preview", json={**args, "exclude": [secret_id]}).status_code == 404
    data = preview(admin, args)
    assert data["items"][0]["reasons"] == {str(b): "listed"}
    assert ok(register(admin, args, data["snapshot"], [data["items"][1]["key"]]))["count"] == 1
    with DB() as db:
        task = db.scalar(select(WeChatTask))
        assert task.space == b and task.action == "join" and task.state == "draft"
        assert not db.scalar(select(Ticket))
    path = f"/api/wechat/{b}/tasks/{task.id}"
    assert "手工" in admin.post(path + "/resume", json={"confirmed": True}).json()["detail"]
    ok(admin.post(path + "/verify/0", json={"outcome": "confirmed"}))
    assert len(ok(admin.get(f"/api/wechat/{b}/contacts"))) == 1
    assert not any(r["available"] for r in preview(admin, args)["items"])
