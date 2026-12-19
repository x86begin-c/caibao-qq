import sqlite3

import pytest
from conftest import ACCESS, TEST_PASSWORD, create, ok, register
from sqlalchemy import select
from starlette.websockets import WebSocketDisconnect

from app.core import reveal
from app.db import DATA, DB, Account, Session, User


def test_bootstrap_cookie_permissions_and_rotation(client):
    c = client
    assert ok(c.get("/health")) == {"ok": True}
    assert ok(c.get("/api/session"))["setup"]
    assert c.get("/api/stats").status_code == 401
    login = {"name": "admin", "password": TEST_PASSWORD, "code": "bad"}
    assert c.post("/api/login", json=login).status_code == 403
    login["code"] = (DATA / "setup-code").read_text()
    assert (
        c.post(
            "/api/login", json=login, headers={"Origin": "https://untrusted.invalid"}
        ).status_code
        == 403
    )
    first = c.post("/api/login", json=login)
    assert ok(first)["role"] == "admin"
    assert "HttpOnly" in first.headers["set-cookie"]
    assert not (DATA / "setup-code").exists()
    with DB() as db:
        assert db.scalar(select(User)).digest.startswith("$argon2id$")
        assert db.scalar(select(Session)).token != c.cookies["caibao_session"]
    assert c.post("/api/logout", headers={"X-Caibao": "0"}).status_code == 403
    ok(c.put("/api/password", json={"current": TEST_PASSWORD, "password": "new-long-password"}))
    assert c.get("/api/users").status_code == 401
    assert c.post("/api/login", json=login).status_code == 401
    login.update(password="new-long-password")
    assert ok(c.post("/api/login", json=login))["name"] == "admin"
    ok(c.post("/api/logout"))
    assert not ok(c.get("/api/session"))["user"]
    with pytest.raises(WebSocketDisconnect), c.websocket_connect("/api/live"):
        pass


def test_login_throttling(client):
    for _ in range(8):
        assert client.post("/api/login", json={"name": "a", "password": "b"}).status_code == 403
    assert client.post("/api/login", json={"name": "a", "password": "b"}).status_code == 429


def test_encrypted_secrets_do_not_leak(admin, acct):
    c = admin
    path = f"/api/accounts/{acct}"
    key = "never-write-this-secret"
    ai = {
        "base_url": "https://api.openai.com/v1",
        "api_key": key,
        "model": "test-model",
        "enabled": True,
    }
    ok(c.put(path + "/ai", json=ai))
    ok(c.put(path + "/site", json={"api_key": key, "secret": "hello-signed-hook-key-12345"}))
    with DB() as db:
        a = db.get(Account, acct)
        assert reveal(a.token) == ACCESS and a.token != ACCESS
        assert key not in str(a.ai) and reveal(a.ai["api_key"]) == key
        assert reveal(a.site["api_key"]) == key
    for url in ("/api/accounts", "/api/logs", "/api/session"):
        text = c.get(url).text
        assert key not in text and ACCESS not in text and TEST_PASSWORD not in text
    assert (
        c.put(
            path + "/ai", json={**ai, "api_key": "", "base_url": "https://another.invalid"}
        ).status_code
        == 400
    )
    ok(c.delete(path + "/secrets/ai"))
    assert not ok(c.get("/api/accounts"))[0]["ai"]["enabled"]
    assert c.post("/api/accounts", json={"qq": "888888", "token": ACCESS}).status_code == 400
    assert c.put(path, json={"qq": "9999999"}).status_code == 400
    assert c.post(path + "/connection/stop").status_code == 200
    assert not ok(c.get("/api/accounts"))[0]["enabled"]
    ok(c.post(path + "/connection/start"))
    assert ok(c.get("/api/accounts"))[0]["enabled"]


@pytest.mark.parametrize("role", ["viewer", "operator"])
def test_rbac(admin, acct, role):
    c = admin
    who = {"name": "tester", "password": TEST_PASSWORD}
    ok(c.post("/api/users", json={**who, "role": role}))
    assert c.put("/api/users/1", json={"role": "viewer", "active": False}).status_code >= 400
    ok(c.post("/api/logout"))
    assert ok(c.post("/api/login", json=who))["role"] == role
    assert "site" not in ok(c.get("/api/accounts"))[0]
    assert (
        c.post("/api/accounts", json={"qq": "7890123", "token": "testtoken01234567"}).status_code
        == 403
    )
    assert c.get("/api/users").status_code == 403
    assert c.post("/api/backups").status_code == 403
    assert c.get(f"/api/accounts/{acct}/customers.csv").status_code == 403
    assert (
        c.post(
            f"/api/accounts/{acct}/contacts",
            json={"qq": "7890123", "consent": "allowed", "proof": "test"},
        ).status_code
        == 403
    )
    r = c.post("/api/templates", json={"name": "new", "body": "hello"})
    assert r.status_code == (403 if role == "viewer" else 200)
    assert c.put(f"/api/accounts/{acct}/ai", json={}).status_code == 403


def test_crm_csv_unicode_search_backup(admin, acct):
    c = admin
    other = create(c, qq="90000111", token="another-safe-token")
    person = register(c, acct, tags=["售后答疑", "活动"], notes="=sum(1,2)")
    url = f"/api/accounts/{acct}/contacts"
    assert ok(c.get(url, params={"q": "售后"}))["total"] == 1
    assert ok(c.get(f"/api/accounts/{other}/contacts"))["total"] == 0
    assert (
        c.put(
            f"/api/accounts/{other}/contacts/{person['id']}", json={"qq": person["qq"]}
        ).status_code
        == 400
    )
    assert (
        c.put(
            url + f"/{person['id']}", json={"qq": person["qq"], "consent": "unsubscribed"}
        ).status_code
        == 200
    )
    register(c, acct, qq="90000112", notes="=SUM(2)", stage="won")
    csvurl = f"/api/accounts/{acct}/customers.csv"
    assert "'=SUM(2)" in c.get(csvurl).text
    raw = "QQ,姓名,阶段,联系状态\n34567890,重导入,won,allowed\n80001111,新客户,interested,allowed\n"
    assert ok(c.post(csvurl, content=raw.encode())) == {"count": 1, "skipped": 1}
    assert ok(c.get(url, params={"consent": "unsubscribed"}))["items"][0]["qq"] == person["qq"]
    assert ok(c.get(url, params={"q": "新客户"}))["items"][0]["consent"] == "unknown"
    assert c.post(csvurl, content=b"QQ\n60000000\ninvalid").status_code == 400
    assert ok(c.get(url))["total"] == 3
    s = ok(c.get("/api/stats", params={"aid": acct}))
    assert s["won"] == 1 and s["leads"] == 3 and s["friends"] == 0 and s["trend"][-1]["won"] == 1
    name = ok(c.post("/api/backups"))["name"]
    dest = DATA / "backups" / name
    assert dest.exists()
    with sqlite3.connect(dest) as db:
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert db.execute("SELECT count(*) FROM contacts").fetchone() == (3,)
    assert ok(c.get("/api/backups"))[0]["name"] == name


def test_template_and_knowledge(admin, acct):
    c = admin
    assert (
        c.post("/api/templates", json={"kind": "链接", "name": "a", "body": "hello"}).status_code
        == 422
    )
    assert (
        c.post(
            "/api/templates", json={"kind": "图片", "name": "a", "image": "file:///secret"}
        ).status_code
        == 422
    )
    obj = {"kind": "活动", "name": "活动", "body": "周末活动"}
    tid = ok(c.post("/api/templates", json=obj))["id"]
    assert ok(c.get("/api/templates"))[0]["name"] == obj["name"]
    ok(c.put(f"/api/templates/{tid}", json={**obj, "name": "更新"}))
    assert ok(c.get(f"/api/templates/{tid}"))["name"] == "更新"
    ok(c.delete(f"/api/templates/{tid}"))
    assert not ok(c.get("/api/templates"))
    aid2 = create(c, qq="78901234", token="account-other-123456")
    for aid in (acct, aid2, None):
        ok(
            c.post(
                "/api/knowledge",
                json={"account": aid, "title": "商品教程", "content": "使用方法" + str(aid)},
            )
        )
    r = ok(c.post(f"/api/accounts/{acct}/knowledge/search", json={"q": "如何使用商品"}))
    assert len(r["items"]) == 2
    assert f"使用方法{aid2}" not in str(r)
    k = ok(c.get("/api/knowledge", params={"aid": acct}))["items"][0]
    ok(c.delete(f"/api/knowledge/{k['id']}"))
    assert ok(c.get("/api/knowledge", params={"aid": acct}))["total"] == 1


def test_stats_shanghai_calendar_boundaries(admin, acct):
    from app.db import DB, Message, today

    midnight = today()
    with DB.begin() as db:
        for i, delta in enumerate((-172801, -86401, -86400, -1, 0, 60, 86400)):
            db.add(
                Message(
                    account=acct,
                    kind="user",
                    target="456789",
                    source="ai" if i == 4 else "manual",
                    status="sent",
                    direction="out",
                    created=midnight + delta,
                )
            )
    data = ok(admin.get("/api/stats?days=3"))
    assert [row["sent"] for row in data["trend"]] == [1, 2, 2]
    assert [row["ai"] for row in data["trend"]] == [0, 0, 1]
