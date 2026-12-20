"""Isolated NapCat WebUI contract and actual ASGI Universal WS handshake. No Tencent traffic."""

import hashlib
import json
import ssl
from contextlib import contextmanager

import httpx
import pytest
from conftest import ACCESS, QQ, eventually, ok
from sqlalchemy import select
from starlette.websockets import WebSocketDisconnect
from test_onebot import HEADERS, connected, rpc

from app import napcat, napcat_client
from app.auth import COOKIE
from app.core import digest, reveal
from app.db import DB, Account, Log, NapCatAccess, NapCatBinding, Session, User, now

TOKEN = "test-only-WebUI-access"
CREDENTIAL = "isolated-session"
QR = "https://txz.qq.com/p?k=TEST-ONLY-NOT-A-LOGIN&f=1"
BASE = "http://127.0.0.1:6099"
SOURCE = digest(BASE)
LINK = "[WebUi] WebUi User Panel Url: " + BASE + "/webui?token=" + TOKEN
PATH = "/api/napcat/"


async def test_only_webui_verification_settings_are_shared():
    first = napcat_client._webui_tls()
    assert first.check_hostname and first.verify_mode == ssl.CERT_REQUIRED
    async with napcat_client.connection() as a, napcat_client.connection(2) as b:
        assert a is not b and not b.follow_redirects and not b.trust_env
        a.cookies.set("isolated", "one")
        assert "isolated" not in b.cookies
        assert b.timeout.read == 2
    assert napcat_client._webui_tls() is first


class LocalWebUI:
    def __init__(self):
        self.secret = TOKEN
        self.automatic = ""
        self.calls = []
        self.changes = []
        self.state = {"isLogin": False, "loginPhase": "waiting_qrcode", "qrcodeurl": QR}
        self.info = {"online": True, "uin": QQ, "nick": "个人号"}
        self.qq_version = "9.9.19-32425"
        self.otp = False
        self.fail = ""
        self.ignore_change = False
        self.version = {"version": "4.9.0"}
        self.before_config = None
        self.config = {
            "custom": {"keep": True},
            "network": {
                "httpServers": [{"name": "private-service", "token": "keep-secret"}],
                "websocketClients": [{"name": "other", "url": "ws://127.0.0.1:5001/ws"}],
            },
        }

    def handle(self, req):
        assert req.url.host in ("127.0.0.1", "qq1", "qq2", "qq3") and req.url.port in (
            6099,
            6100,
            16609,
        )
        assert not req.url.query and req.url.path.startswith("/api/")
        route = req.url.path[5:]
        self.calls.append(route)
        assert req.method == ("GET" if route.startswith("base/") else "POST")

        def wrap(data, code=0, message="success"):
            return httpx.Response(200, json={"code": code, "message": message, "data": data})

        body = json.loads(req.content or b"{}")
        if route == "auth/login":
            assert "authorization" not in req.headers
            expected = hashlib.sha256((self.secret + ".napcat").encode()).hexdigest()
            if body.get("hash") != expected:
                return wrap(None, -1, "token is invalid")
            if self.otp and not body.get("totpCode"):
                return wrap({"require2FA": True})
            if self.otp and body["totpCode"] != "012345":
                return wrap(None, -1, "Invalid or expired code")
            return wrap({"Credential": CREDENTIAL})
        assert req.headers["authorization"] == "Bearer " + CREDENTIAL
        if route == self.fail:
            return wrap(None, -1, "untrusted " + TOKEN + CREDENTIAL)
        if route == "QQLogin/SetQuickLoginQQ":
            self.automatic = body["uin"]
            return wrap(None)
        if route == "OB11Config/SetConfig":
            assert isinstance(body["config"], str)
            updated = json.loads(body["config"])
            self.changes.append(updated)
            if not self.ignore_change:
                self.config = updated
            return wrap(None)
        if route == "OB11Config/GetConfig" and self.before_config:
            self.before_config()
        values = {
            "auth/logout": None,
            "base/GetNapCatVersion": self.version,
            "base/QQVersion": self.qq_version,
            "QQLogin/CheckLoginStatus": self.state,
            "QQLogin/GetQQLoginQrcode": {"qrcode": QR},
            "QQLogin/GetQQLoginInfo": self.info,
            "QQLogin/GetQuickLoginQQ": self.automatic,
            "QQLogin/RefreshQRcode": {"qrcodeurl": QR + "&refresh=1"},
            "OB11Config/GetConfig": self.config,
        }
        return wrap(values[route])


@pytest.fixture
def webui(monkeypatch):
    for name in ("NAPCAT_WEBUI_URLS", "NAPCAT_WEBUI_TOKEN", "NAPCAT_REVERSE_URL", "PORT"):
        monkeypatch.delenv(name, raising=False)
    fake = LocalWebUI()
    monkeypatch.setattr(
        napcat_client,
        "connection",
        lambda: httpx.AsyncClient(transport=httpx.MockTransport(fake.handle), trust_env=False),
    )
    return fake


def begin(c, **kwargs):
    result = ok(c.post(PATH + "start", json={"source": SOURCE, "access": LINK, **kwargs}))
    assert result["version"] == "4.9.0" and result["ttl"] == 300
    assert CREDENTIAL not in str(result) and TOKEN not in str(result)
    return result["scan"]


def poll(c, scan):
    response = c.get(PATH + "status", params={"scan": scan})
    assert response.headers["cache-control"] == "no-store"
    return response


def online(c, fake, scan):
    fake.state = {"isLogin": True, "loginPhase": "ready"}
    result = ok(poll(c, scan))
    assert result["phase"] == "confirm" and result["qq"] == QQ
    assert result["nickname"] == "个人号" and "qr" not in result


def bind(c, scan):
    return c.post(PATH + "bind", json={"scan": scan, "qq": QQ})


def test_qr_lifecycle_admin_can_pair_without_entering_qq_or_onebot_token(admin, webui):
    assert ok(admin.get(PATH + "instances")) == [
        {
            "address": "127.0.0.1:6099",
            "id": SOURCE,
            "managed": False,
            "saved": False,
            "preferred": False,
        }
    ]
    scan = begin(admin, remember=True)
    assert ok(poll(admin, scan)) == {"phase": "qr", "qr": QR}
    webui.state.pop("qrcodeurl")
    assert ok(poll(admin, scan))["qr"] == QR
    assert webui.calls[-1] == "QQLogin/GetQQLoginQrcode"
    webui.state["loginError"] = "expired"
    assert ok(poll(admin, scan)) == {"phase": "expired"}
    response = ok(admin.post(PATH + "refresh", json={"scan": scan}))
    assert response["qr"] == QR + "&refresh=1"
    webui.state = {"isLogin": False, "loginPhase": "qrcode_scanned", "qrcodeurl": QR}
    assert ok(poll(admin, scan)) == {"phase": "scanned"}
    assert bind(admin, scan).status_code == 409
    assert not ok(admin.get("/api/accounts"))
    online(admin, webui, scan)
    assert not webui.changes
    first = ok(bind(admin, scan))
    assert first["phase"] == "connecting"
    aid = first["account"]
    assert ok(bind(admin, scan)) == first
    assert len(webui.changes) == 1
    network = webui.config["network"]
    assert (
        webui.config["custom"]["keep"] is True
        and network["httpServers"][0]["token"] == "keep-secret"
    )
    assert network["websocketClients"][0]["name"] == "other"
    entry = network["websocketClients"][1]
    assert entry["url"] == f"ws://127.0.0.1:3000/onebot/{aid}"
    assert (
        entry["enable"]
        and entry["messagePostFormat"] == "array"
        and entry["reconnectInterval"] == 5000
    )
    assert len(entry["token"]) >= 32
    with DB() as db:
        a = db.get(Account, aid)
        assert reveal(a.token) == entry["token"] and a.token != entry["token"]
        assert not a.online and "per_minute" not in a.policy and "per_day" not in a.policy
        stored = db.get(NapCatAccess, SOURCE).secret
        assert TOKEN not in stored and reveal(stored) == digest(TOKEN + ".napcat")
        assert db.get(NapCatBinding, aid).configured
    with connected(admin, aid, token=entry["token"]):
        response = ok(poll(admin, scan))
        assert response["phase"] == "connected"
        accounts = ok(admin.get("/api/accounts"))
        assert accounts[0]["personal_verified"] and accounts[0]["paired"]
        assert entry["token"] not in str(accounts)
        assert (
            admin.put(f"/api/accounts/{aid}", json={"qq": QQ, "token": ACCESS}).status_code == 400
        )
        ok(admin.post(PATH + "cancel", json={"scan": scan}))
        assert poll(admin, scan).status_code == 410
        assert ok(admin.get("/api/accounts"))[0]["online"]
    eventually(lambda: not ok(admin.get("/api/accounts"))[0]["online"])
    assert not ok(admin.get("/api/accounts"))[0]["personal_verified"]
    assert ok(admin.get(PATH + "instances", params={"account": aid}))[0]["preferred"]
    scan = begin(admin, account=aid, access="")
    online(admin, webui, scan)
    assert ok(bind(admin, scan))["account"] == aid and len(webui.changes) == 1
    ok(admin.post(PATH + "forget", json={"source": SOURCE}))
    assert poll(admin, scan).status_code == 410
    assert not ok(admin.get(PATH + "instances"))[0]["saved"]
    with DB() as db:
        assert not db.get(NapCatAccess, SOURCE)
        history = "\n".join(db.scalars(select(Log.body)))
        for secret in (TOKEN, CREDENTIAL, entry["token"], QR, digest(TOKEN + ".napcat")):
            assert secret not in history


def test_wrong_identity_and_official_bot_fields_are_not_a_personal_qq(admin, webui):
    scan = begin(admin)
    webui.state = {"isLogin": True}
    for info in (
        {"app_id": QQ, "openid": "abc", "online": True},
        {"uin": QQ, "openid": "abc", "online": True},
        {"uin": "openid-42", "online": True},
        {"uin": QQ, "online": False},
    ):
        webui.info = info
        assert poll(admin, scan).status_code == 400
    webui.info = {"uin": QQ, "online": True, "nick": "个人号"}
    webui.qq_version = "unknown"
    assert poll(admin, scan).status_code == 400
    webui.qq_version = "9.9.23"
    online(admin, webui, scan)
    webui.info["uin"] = "8888888"
    assert bind(admin, scan).status_code == 409
    assert poll(admin, scan).status_code == 409
    assert not webui.changes and not ok(admin.get("/api/accounts"))


def test_selected_account_rejects_a_different_logged_in_qq(admin, acct, webui):
    scan = begin(admin, account=acct)
    webui.state = {"isLogin": True}
    webui.info["uin"] = "8888888"
    assert poll(admin, scan).status_code == 409
    assert bind(admin, scan).status_code == 409
    assert not webui.changes


def test_two_factor_and_trusted_service_selection(admin, webui, monkeypatch):
    monkeypatch.setenv("NAPCAT_WEBUI_URLS", BASE + ",http://127.0.0.1:6100")
    monkeypatch.setenv("NAPCAT_WEBUI_TOKEN", TOKEN)
    items = ok(admin.get(PATH + "instances"))
    assert len(items) == 2 and items[0]["managed"] and not items[1]["managed"]
    assert TOKEN not in str(items)
    webui.otp = True
    assert ok(admin.post(PATH + "start", json={"source": SOURCE})) == {"phase": "otp"}
    assert admin.post(PATH + "start", json={"source": SOURCE, "code": "999999"}).status_code == 400
    assert not napcat.scans
    scan = begin(admin, access="", code="012345")
    assert ok(poll(admin, scan))["phase"] == "qr"
    assert admin.post(PATH + "start", json={"source": items[1]["id"]}).status_code == 400
    for access in (
        LINK,
        "http://attacker.invalid:6100/webui?token=test",
        "http://127.0.0.1:6100/other?token=test",
    ):
        body = {"source": items[1]["id"], "access": access}
        assert admin.post(PATH + "start", json=body).status_code == 400
    assert (
        admin.post(PATH + "start", json={"source": digest("http://attacker.invalid")}).status_code
        == 400
    )
    assert webui.calls.count("auth/login") == 3


def test_refuse_qr_redirects_and_redact_server_errors(admin, webui):
    scan = begin(admin)
    for url in (
        "http://txz.qq.com/p?k=abc",
        "https://txz.qq.com.fake/p?k=abc",
        "https://txz.qq.com@evil.com/p?k=abc",
        "https://qun.qq.com/p?k=abc",
        "https://txz.qq.com/p?a=abc",
        "javascript:alert(1)",
        ["bad"],
    ):
        webui.state["qrcodeurl"] = url
        res = poll(admin, scan)
        assert res.status_code == 400 and str(url) not in res.text
    webui.fail = "QQLogin/CheckLoginStatus"
    result = poll(admin, scan)
    assert result.status_code == 400 and TOKEN not in result.text and CREDENTIAL not in result.text


def test_does_not_clobber_conflicting_or_concurrently_changed_config(admin, webui):
    scan = begin(admin)
    online(admin, webui, scan)
    webui.config["network"]["websocketClients"].append({"name": "caibao-1", "token": "foreign"})
    assert bind(admin, scan).status_code == 409
    assert not ok(admin.get("/api/accounts"))
    webui.config["network"]["websocketClients"].pop()

    def concurrent_edit():
        webui.config["revision"] = webui.config.get("revision", 0) + 1

    webui.before_config = concurrent_edit
    assert bind(admin, scan).status_code == 409
    assert not webui.changes
    webui.before_config = None
    webui.config = {"network": {}}
    assert bind(admin, scan).status_code == 400
    assert not webui.changes


def test_missing_config_readback_keeps_account_locked_and_retry_is_idempotent(admin, webui):
    scan = begin(admin)
    online(admin, webui, scan)
    webui.ignore_change = True
    assert bind(admin, scan).status_code == 400
    entry = webui.changes[0]["network"]["websocketClients"][-1]
    with (
        pytest.raises(WebSocketDisconnect),
        admin.websocket_connect(
            "/onebot/1", headers={**HEADERS, "Authorization": "Bearer " + entry["token"]}
        ),
    ):
        pass
    assert not ok(admin.get("/api/accounts"))[0]["online"]
    webui.config = webui.changes[0]
    assert ok(bind(admin, scan))["phase"] == "connecting"
    assert len(webui.changes) == 1 and len(ok(admin.get("/api/accounts"))) == 1


@contextmanager
def fake_session(c, role):
    token = "separate-browser-test"
    original = c.cookies.get(COOKIE)
    with DB.begin() as db:
        user = User(name="access-control", digest="unused", role=role)
        db.add(user)
        db.flush()
        db.add(Session(token=digest(token), user_id=user.id, expires=now() + 20))
    c.cookies.clear()
    c.cookies.set(COOKIE, token)
    try:
        yield
    finally:
        c.cookies.clear()
        c.cookies.set(COOKIE, original)


@pytest.mark.parametrize("role", ["viewer", "operator", "admin"])
def test_qr_sessions_never_cross_users_or_devices(admin, webui, role):
    scan = begin(admin)
    with fake_session(admin, role):
        if role == "admin":
            assert poll(admin, scan).status_code == 410
            assert (
                admin.post(PATH + "start", json={"source": SOURCE, "access": TOKEN}).status_code
                == 409
            )
            assert admin.post(PATH + "cancel", json={"scan": scan}).status_code == 410
        else:
            assert admin.get(PATH + "instances").status_code == 403
            assert poll(admin, scan).status_code == 403
            assert bind(admin, scan).status_code == 403
    assert ok(poll(admin, scan))["qr"] == QR
    napcat.scans[scan].expires = now() - 1
    assert poll(admin, scan).status_code == 410


@pytest.mark.parametrize(
    "version",
    [
        {"app_name": "QQBot", "protocol_version": "v11", "app_version": "4.0"},
        {"app_name": "NapCat.Onebot", "protocol_version": "v12", "app_version": "4.0"},
        {"app_name": "NapCat.Onebot", "protocol_version": "v11"},
        None,
    ],
)
def test_heartbeat_cannot_bypass_napcat_only_handshake(admin, acct, version):
    with admin.websocket_connect(f"/onebot/{acct}", headers=HEADERS) as ws:
        rpc(ws, "get_login_info", {"user_id": QQ})
        rpc(ws, "get_status", {"online": True})
        ws.send_json(
            {
                "self_id": QQ,
                "post_type": "meta_event",
                "meta_event_type": "heartbeat",
                "status": {"online": True},
            }
        )
        rpc(ws, "get_version_info", version, 0 if version else 1404)
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()
    row = ok(admin.get("/api/accounts"))[0]
    assert not row["online"] and not row["personal_verified"]


def test_rapid_reopen_observes_revocation_guard(admin, webui, monkeypatch):
    observed = []
    monkeypatch.setattr(napcat, "last_logout", {})

    async def boundary(base):
        assert base == BASE
        observed.append(base in napcat.last_logout)

    monkeypatch.setattr(napcat, "wait_for_new_credential", boundary)
    first = begin(admin)
    second = begin(admin)
    assert second != first and observed == [False, True]
    ok(admin.post(PATH + "cancel", json={"scan": second}))
    assert begin(admin) != second
    assert observed[-1]
