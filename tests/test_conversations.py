from conftest import TEST_PASSWORD, create, ok
from sqlalchemy import inspect, text

from app.core import digest
from app.db import DB, Account, Contact, Message, engine, initialize_schema


def record(account, target="88001", kind="user", name="读者", outgoing=False, body="咨询"):
    with DB.begin() as db:
        m = Message(
            account=account,
            target=target,
            kind=kind,
            name=name,
            body=body,
            sender="12345678" if outgoing else "45819",
            status="sent" if outgoing else "received",
            direction="out" if outgoing else "in",
            key="private-" + digest(f"{account}-{body}-{name}-{target}-{kind}-{outgoing}"),
            fingerprint="hidden",
            source="manual" if outgoing else "qq",
        )
        db.add(m)
    return m.id


def test_inbox_search_cursor_and_projection(admin, acct):
    other = create(admin, qq="77776543", token="private-other-test-qq")
    base = f"/api/accounts/{acct}/conversations"
    assert ok(admin.get(base)) == {"items": [], "more": False}
    first = record(acct, name="读者%_甲")
    second = record(acct, "99012")
    group = record(acct, kind="group")
    last = record(acct, name="新名称", body="最新" * 220, outgoing=True)
    record(other)
    with DB.begin() as db:
        db.add(Contact(account=acct, kind="group", qq="88001", alias="读书会", name="共享图书馆"))
    page = ok(admin.get(base + "?size=2"))
    assert [i["last"] for i in page["items"]] == [last, group]
    assert page["more"] and page["items"][1]["name"] == "读书会"
    assert len(page["items"][0]["preview"]) == 140
    assert [i["unread"] for i in page["items"]] == [1, 1]
    more = ok(admin.get(base + f"?before={group}&size=2"))
    assert not more["more"]
    assert [i["last"] for i in more["items"]] == [second]
    for keyword, expected in (("读者%_", last), ("读书", group), ("图书馆", group)):
        result = ok(admin.get(base, params={"q": keyword}))
        assert len(result["items"]) == 1 and result["items"][0]["last"] == expected
    assert [i["last"] for i in ok(admin.get(base + "?kind=group"))["items"]] == [group]
    path = base + "/user/88001"
    chat = ok(admin.get(path))
    assert [m["id"] for m in chat["items"]] == [first, last]
    assert [m["unread"] for m in chat["items"]] == [True, False]
    assert chat["through"] == first and chat["unread"] == 1
    assert "private-" not in str(chat) and "fingerprint" not in str(chat)
    assert "离线" in chat["blocked"]
    chunk = ok(admin.get(path + "?size=1"))
    assert chunk["more"]
    assert [m["id"] for m in ok(admin.get(path + f"?before={last}"))["items"]] == [first]
    assert admin.get(base + "/group/55555").status_code == 404
    assert admin.get(base + "/user/abcd").status_code == 422
    assert admin.get(base + "?size=201").status_code == 422


def test_conversation_cursors_and_account_cursor_interoperate(admin, acct):
    other = create(admin, qq="77776543", token="private-other-test-qq")
    base = f"/api/accounts/{acct}"
    path = base + "/conversations/user/88001"
    first = record(acct)
    same_qq_group = record(acct, kind="group")
    sent = record(acct, outgoing=True)
    second = record(acct, body="第二条")
    unrelated = record(other)
    pending = ok(admin.get(path))
    fresh = record(acct, body="标记期间到达")
    for invalid in [same_qq_group, sent, unrelated]:
        assert admin.post(path + "/read", json={"through": invalid}).status_code == 400
    for mid in [pending["through"], first, second]:
        snapshot = ok(admin.post(path + "/read", json={"through": mid}))
        assert snapshot == {"count": 2, "last": 0, "through": fresh}
    updated = ok(admin.get(path))
    assert updated["read_through"] == second and updated["through"] == fresh
    assert [r["unread"] for r in updated["items"]] == [False, False, False, True]
    before = ok(admin.get(f"/api/messages?unread=true&aid={acct}"))
    assert {r["id"] for r in before["items"]} == {fresh, same_qq_group}
    assert ok(admin.post(path + "/read", json={"through": fresh}))["count"] == 1
    groups = ok(admin.get(base + "/conversations?unread=true"))["items"]
    assert len(groups) == 1 and groups[0]["kind"] == "group"
    global_read = ok(admin.post(base + "/read", json={"through": same_qq_group}))
    assert global_read["count"] == 0
    assert ok(admin.get(base + "/conversations?unread=true"))["items"] == []
    assert ok(admin.get(f"/api/accounts/{other}/unread"))["count"] == 1
    assert not any(r["unread"] for r in ok(admin.get(f"/api/messages?aid={acct}"))["items"])

    viewer = {"name": "threadreader", "password": TEST_PASSWORD}
    ok(admin.post("/api/users", json={**viewer, "role": "viewer"}))
    ok(admin.post("/api/logout"))
    assert admin.get(base + "/conversations").status_code == 401
    ok(admin.post("/api/login", json=viewer))
    view = ok(admin.get(path))
    assert view["unread"] == 3 and "只读" in view["blocked"]
    assert ok(admin.post(path + "/read", json={"through": fresh}))["count"] == 1


def test_inbox_upgrade_and_send_eligibility(admin, acct):
    record(acct)
    with engine.begin() as db:
        db.execute(text("DROP TABLE conversation_reads"))
        db.execute(text("DROP INDEX ix_conversation_id"))
        db.execute(text("DROP INDEX ix_contacts_joined"))
    initialize_schema()
    initialize_schema()
    assert "ix_conversation_id" in {i["name"] for i in inspect(engine).get_indexes("messages")}
    assert "ix_contacts_joined" in {i["name"] for i in inspect(engine).get_indexes("contacts")}
    with DB.begin() as db:
        db.get(Account, acct).online = True
        c = Contact(
            account=acct,
            kind="user",
            qq="88001",
            name="青禾",
            listed=True,
            consent="allowed",
            policy={"scopes": ["manual"]},
            notes="private",
        )
        db.add(c)
    path = f"/api/accounts/{acct}/conversations/user/88001"
    chat = ok(admin.get(path))
    assert chat["blocked"] == "" and "private" not in str(chat)
    with DB.begin() as db:
        db.get(Contact, c.id).consent = "unsubscribed"
    assert "退订" in ok(admin.get(path))["blocked"]


def test_conversation_preferences_pin_before_paging_and_keep_unread(admin, acct):
    other = create(admin, qq="77776543", token="private-other-test-qq")
    base = f"/api/accounts/{acct}"
    endpoint = base + "/conversations"
    first = record(acct)
    group = record(acct, kind="group")
    second = record(acct, "78001")
    latest = record(acct, "89001")
    record(other)
    prefs = dict(pinned=True, starred=True, muted=True)
    path = endpoint + "/user/88001"
    assert ok(admin.put(path + "/preferences", json=prefs)) == prefs
    assert admin.put(endpoint + "/user/50111/preferences", json=prefs).status_code == 404
    assert ok(admin.get(path))["flags"] == prefs
    assert ok(admin.get(base + "/unread")) == dict(count=4, through=latest, last=0, attention=3)
    assert ok(admin.get(f"/api/accounts/{other}/unread"))["count"] == 1
    assert "attention" not in ok(admin.get(f"/api/accounts/{other}/unread"))
    assert [r["last"] for r in ok(admin.get(endpoint + "?size=2"))["items"]] == [first, latest]
    assert [r["last"] for r in ok(admin.get(endpoint + f"?size=3&before={first}"))["items"]] == [
        latest,
        second,
        group,
    ]
    assert [r["last"] for r in ok(admin.get(endpoint + "?starred=true"))["items"]] == [first]
    assert not ok(admin.get(endpoint + "/group/88001"))["flags"]["muted"]
    viewer = {"name": "another-reader", "password": TEST_PASSWORD}
    ok(admin.post("/api/users", json={**viewer, "role": "viewer"}))
    ok(admin.post("/api/logout"))
    ok(admin.post("/api/login", json=viewer))
    assert not any(ok(admin.get(path))["flags"].values())
    assert "attention" not in ok(admin.get(base + "/unread"))
    assert not ok(admin.get(endpoint + "?starred=true"))["items"]


def test_shared_reply_knowledge_filters_accounts_and_disabled(admin, acct):
    other = create(admin, qq="77776543", token="private-other-test-qq")
    for ident, title, active in [
        (acct, "甲专用", True),
        (other, "乙专用", True),
        (None, "通用", True),
        (None, "停用", False),
    ]:
        ok(
            admin.post(
                "/api/knowledge",
                json=dict(account=ident, title=title, content=title, active=active),
            )
        )
    path = "/api/knowledge?reply_only=true"
    assert [r["title"] for r in ok(admin.get(path))["items"]] == ["通用"]
    assert {r["title"] for r in ok(admin.get(path + f"&aid={acct}"))["items"]} == {"甲专用", "通用"}
    assert ok(admin.get("/api/knowledge"))["total"] == 4


def test_group_history_only_counts_received_from_this_peer(admin, acct):
    other = create(admin, qq="77776543", token="private-other-test-qq")
    record(acct, "81001", kind="group")
    record(acct, "81001", kind="group", body="又一条消息")
    record(acct, "81002", kind="group", outgoing=True)
    record(acct, "81003", kind="user")
    record(other, "81004", kind="group")
    with DB.begin() as db:
        db.add(Contact(account=acct, kind="group", qq="81001", alias="班会", listed=True))
    path = f"/api/accounts/{acct}/conversations/user/"
    groups = ok(admin.get(path + "45819/groups"))
    assert len(groups) == 1 and groups[0]["number"] == "81001"
    assert groups[0]["name"] == "班会" and groups[0]["listed"] and groups[0]["last"]
    assert ok(admin.get(path + "12345678/groups")) == []
