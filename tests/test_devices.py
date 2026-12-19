"""Separate devices share data, not login cookies. Revocation affects only the selected session."""

from pathlib import Path

import pytest
from conftest import TEST_PASSWORD, ok
from sqlalchemy import inspect, text

from app.core import digest
from app.db import DB, Session, engine, initialize_schema, now

LOGIN = {"name": "admin", "password": TEST_PASSWORD}


def test_sessions_revocation_and_isolation(admin):
    c = admin
    pc = c.cookies["caibao_session"]
    (first,) = ok(c.get("/api/sessions"))
    assert first["current"]
    assert c.delete(f"/api/sessions/{first['id']}").status_code == 409
    c.cookies.clear()
    ok(
        c.post(
            "/api/login", json=LOGIN, headers={"User-Agent": "iPhone Safari/605.1.15 secret-view"}
        )
    )
    iphone = c.cookies["caibao_session"]
    sessions = ok(c.get("/api/sessions"))
    assert len(sessions) == 2
    phone = sessions[0]
    assert phone["device"] == "iPhone · Safari"
    assert phone["current"] and not sessions[1]["current"]
    assert phone["expires"] - phone["created"] in (43199, 43200)
    for secret in (iphone, digest(iphone), pc, digest(pc), "secret-view"):
        assert secret not in str(sessions)
    ok(c.post("/api/users", json={**LOGIN, "name": "operator", "role": "operator"}))
    c.cookies.clear()
    ok(c.post("/api/login", json={**LOGIN, "name": "operator"}))
    assert len(ok(c.get("/api/sessions"))) == 1
    assert c.delete(f"/api/sessions/{phone['id']}").status_code == 404
    c.cookies.clear()
    c.cookies.set("caibao_session", pc)
    ok(c.delete(f"/api/sessions/{phone['id']}"))
    assert len(ok(c.get("/api/sessions"))) == 1
    assert ok(c.get("/api/session"))["user"]["name"] == "admin"
    c.cookies.set("caibao_session", iphone)
    assert c.get("/api/stats").status_code == 401
    assert c.get("/api/sessions").status_code == 401


def test_relogin_secure_cookie_and_expiration(admin, monkeypatch):
    c = admin
    monkeypatch.setenv("SECURE_COOKIE", "1")
    ua = "Mozilla/5.0 (Windows NT 10.0) Chrome/123 Safari/537.36 Edg/123"
    response = c.post("/api/login", json=LOGIN, headers={"User-Agent": ua})
    assert (
        "Secure" in response.headers["set-cookie"]
        and "SameSite=lax" in response.headers["set-cookie"]
    )
    # On plain HTTP the test client won't send the newly issued secure cookie.
    assert c.get("/api/sessions").status_code == 401
    with DB.begin() as db:
        sess = db.query(Session).one()
        assert sess.device == "Windows · Edge"
        sess.expires = now() - 1
    c.cookies.clear()
    c.cookies.set("caibao_session", response.cookies["caibao_session"])
    assert c.get("/api/sessions").status_code == 401


def test_existing_device_schema_migrates_in_place(admin):
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE sessions DROP COLUMN device"))
    initialize_schema()
    initialize_schema()
    assert "device" in {it["name"] for it in inspect(engine).get_columns("sessions")}
    (row,) = ok(admin.get("/api/sessions"))
    assert row["current"] and row["device"] == "早期登录设备"


@pytest.mark.skipif(
    not Path("web/dist/index.html").exists(), reason="Run npm run build for the browser checks"
)
def test_mobile_assets_and_private_responses(client):
    c = client
    index = c.get("/")
    assert index.headers["cache-control"] == "no-store"
    assert "apple-touch-icon" in index.text and "viewport-fit=cover" in index.text
    manifest = c.get("/manifest.webmanifest")
    assert "manifest+json" in manifest.headers["content-type"]
    assert manifest.json()["display"] == "standalone"
    for icon in manifest.json()["icons"]:
        r = c.get(icon["src"])
        assert r.status_code == 200 and r.content[:8] == b"\x89PNG\r\n\x1a\n"
    worker = c.get("/sw.js")
    assert "javascript" in worker.headers["content-type"]
    assert worker.headers["cache-control"] == "no-cache"
    assert "no-store" in c.get("/api/session").headers["cache-control"]
    assert c.get("/data/master.key").status_code == 404
    assert c.get("/data/setup-code").status_code == 404
