from conftest import TEST_PASSWORD, create, ok
from sqlalchemy import inspect, text

from app.db import DB, Message, engine, initialize_schema


def seed(aid, direction="in", body="hello"):
    with DB.begin() as db:
        msg = Message(
            account=aid,
            kind="user",
            direction=direction,
            target="88889999",
            source="qq" if direction == "in" else "manual",
            body=body,
            status="received" if direction == "in" else "sent",
        )
        db.add(msg)
    return msg.id


def test_read_frontier_is_monotone_and_scoped(admin, acct):
    c = admin
    other = create(c, qq="44445555", token="other-test-secret-123")
    path = f"/api/accounts/{acct}"
    assert ok(c.get(path + "/unread")) == {"count": 0, "last": 0, "through": 0}
    first = seed(acct)
    second = seed(acct, body="new")
    unrelated = seed(other)
    sent = seed(acct, "out")
    snapshot = ok(c.get(path + "/unread"))
    assert snapshot == {"count": 2, "last": 0, "through": second}
    for mid in (unrelated, sent, False, 0, 100000000):
        assert c.post(path + "/read", json={"through": mid}).status_code in (400, 404, 422)
    assert c.get("/api/messages?unread=1").status_code == 400
    messages = f"/api/messages?unread=1&aid={acct}"
    assert ok(c.get(messages + "&q=new"))["total"] == 1
    assert ok(c.get(messages))["total"] == 2
    fresh = seed(acct)
    for mid in (second, first, second):
        assert ok(c.post(path + "/read", json={"through": mid})) == {
            "count": 1,
            "last": second,
            "through": fresh,
        }
    assert [r["id"] for r in ok(c.get(messages))["items"]] == [fresh]
    assert ok(c.get(f"/api/accounts/{other}/unread"))["count"] == 1
    assert ok(c.get("/api/messages"))["total"] == 5


def test_read_frontier_is_private_and_persists_across_sessions(admin, acct):
    c = admin
    path = f"/api/accounts/{acct}"
    mid = seed(acct)
    user = {"name": "reader", "password": TEST_PASSWORD}
    ok(c.post("/api/users", json={**user, "role": "viewer"}))
    ok(c.post(path + "/read", json={"through": mid}))
    ok(c.post("/api/logout"))
    assert c.get(path + "/unread").status_code == 401
    ok(c.post("/api/login", json=user))
    assert ok(c.get(path + "/unread"))["count"] == 1
    next_id = seed(acct)
    assert ok(c.post(path + "/read", json={"through": next_id}))["count"] == 0
    ok(c.post("/api/logout"))
    ok(c.post("/api/login", json={"name": "admin", "password": TEST_PASSWORD}))
    assert ok(c.get(path + "/unread")) == {"count": 1, "last": mid, "through": next_id}


def test_upgrade_keeps_existing_messages_and_builds_cursor_table(admin, acct):
    mid = seed(acct)
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE message_reads"))
        conn.execute(text("DROP INDEX ix_messages_unread"))
    initialize_schema()
    initialize_schema()
    assert "ix_messages_unread" in {i["name"] for i in inspect(engine).get_indexes("messages")}
    path = f"/api/accounts/{acct}"
    assert ok(admin.get(path + "/unread")) == {"count": 1, "last": 0, "through": mid}
    assert ok(admin.post(path + "/read", json={"through": mid}))["count"] == 0
    assert ok(admin.get("/api/messages"))["total"] == 1
