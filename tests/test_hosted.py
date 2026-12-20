"""Server-owned QQ nodes. No actual QQ account, downloads or platform traffic."""

import os
import stat

import httpx
import pytest
from conftest import ACCESS, QQ, eventually, ok
from sqlalchemy import select
from starlette.websockets import WebSocketDisconnect
from test_napcat import PATH, QR, bind, online, poll
from test_onebot import connected

from app import hosted, napcat_client
from app.core import digest, reveal
from app.db import DB, Account, Log, NapCatAccess, NapCatBinding

pytest_plugins = ["test_napcat"]


@pytest.fixture()
def slots(tmp_path, monkeypatch):
    monkeypatch.setattr(hosted, "ROOT", tmp_path)
    monkeypatch.setenv("CAIBAO_QQ_COUNT", "3")
    for n in (1, 2, 3):
        (tmp_path / f"qq{n}").mkdir()
    hosted.initialize()
    return tmp_path


def test_persistent_private_keys_per_container(slots, monkeypatch):
    values = {hosted.access(i) for i in (1, 2, 3)}
    assert len(values) == 3
    hosted.initialize()
    assert {hosted.access(i) for i in (1, 2, 3)} == values
    if os.name == "posix":
        assert stat.S_IMODE((slots / "qq1/webui-key").stat().st_mode) == 0o600
    monkeypatch.setenv("NAPCAT_WEBUI_URLS", "https://unrelated.invalid")
    monkeypatch.setenv("NAPCAT_REVERSE_URL", "wss://unrelated.invalid")
    assert napcat_client.sources() == [f"http://qq{i}:6099" for i in (1, 2, 3)]
    assert napcat_client.reverse_base() == "ws://console:3000"
    (slots / "qq2/webui-key").write_bytes(b"corrupt")
    with pytest.raises(RuntimeError, match="配对文件损坏"):
        hosted.initialize()
    assert (slots / "qq2/webui-key").read_bytes() == b"corrupt"
    monkeypatch.setenv("CAIBAO_QQ_COUNT", "4")
    with pytest.raises(RuntimeError):
        hosted.endpoints()


def test_missing_mount_does_not_enable_manual_fallback(tmp_path, monkeypatch):
    monkeypatch.setenv("CAIBAO_QQ_COUNT", "1")
    monkeypatch.setattr(hosted, "ROOT", tmp_path)
    with pytest.raises(RuntimeError, match="未挂载"):
        hosted.initialize()
    assert not list(tmp_path.iterdir())


def start_session(admin, fake):
    fake.secret = hosted.access(1)
    instances = ok(admin.get(PATH + "instances"))
    assert len(instances) == 3
    assert all(i["server"] and i["managed"] and not i["saved"] for i in instances)
    assert fake.secret not in str(instances)
    body = {"source": instances[0]["id"]}
    assert admin.post(PATH + "start", json={**body, "access": "untrusted"}).status_code == 400
    return ok(admin.post(PATH + "start", json=body))["scan"]


def test_managed_qq_wakes_only_selected_slot_on_valid_click(slots, admin, webui, monkeypatch):
    monkeypatch.setenv("CAIBAO_QQ_ON_DEMAND", "1")
    marker = slots / "qq1/start-requested"
    webui.secret = hosted.access(1)
    source = ok(admin.get(PATH + "instances"))[0]["id"]
    assert not marker.exists()
    assert admin.post(PATH + "start", json={"source": source, "access": "wrong"}).status_code == 400
    assert not marker.exists()
    scan = ok(admin.post(PATH + "start", json={"source": source}))["scan"]
    assert marker.read_bytes() == b""
    assert not (slots / "qq2/start-requested").exists()
    assert ok(poll(admin, scan))["phase"] == "qr"
    hosted.request_start(hosted.endpoints()[0])
    assert webui.secret == hosted.access(1)
    marker.write_bytes(b"unexpected")
    with pytest.raises(RuntimeError, match="启动标记"):
        hosted.request_start(hosted.endpoints()[0])
    assert marker.read_bytes() == b"unexpected"


def test_disabled_wakeup_never_writes_to_external_or_legacy_slots(slots, monkeypatch):
    monkeypatch.delenv("CAIBAO_QQ_ON_DEMAND", raising=False)
    hosted.request_start(hosted.endpoints()[0])
    monkeypatch.setenv("CAIBAO_QQ_ON_DEMAND", "1")
    hosted.request_start("https://unrelated.invalid")
    assert not list(slots.rglob("start-requested"))


def test_hands_free_after_phone_confirmation_only(slots, admin, webui):
    scan = start_session(admin, webui)
    assert ok(poll(admin, scan)) == {"phase": "qr", "qr": QR}
    webui.state = {"isLogin": False, "loginPhase": "qrcode_scanned"}
    assert ok(poll(admin, scan)) == {"phase": "scanned"}
    assert not ok(admin.get("/api/accounts"))
    online(admin, webui, scan)
    assert ok(poll(admin, scan))["auto_connect"] is True
    data = ok(bind(admin, scan))
    assert data["phase"] == "connecting"
    entry = webui.changes[0]["network"]["websocketClients"][-1]
    assert entry["url"] == f"ws://console:3000/onebot/{data['account']}"
    auto = {"scan": scan, "enabled": True}
    assert admin.post(PATH + "retention", json=auto).status_code == 409
    assert webui.automatic == ""
    with connected(admin, data["account"], token=entry["token"]):
        assert ok(poll(admin, scan))["phase"] == "connected"
        assert ok(admin.post(PATH + "retention", json=auto))["enabled"]
        assert webui.automatic == QQ
        assert ok(admin.post(PATH + "retention", json=auto))["enabled"]
        assert webui.calls.count("QQLogin/SetQuickLoginQQ") == 1
        assert not ok(admin.post(PATH + "retention", json={**auto, "enabled": False}))["enabled"]
        assert webui.automatic == ""
        webui.automatic = "8888888"
        assert admin.post(PATH + "retention", json=auto).status_code == 400
        assert webui.automatic == "8888888"
        ok(admin.post(PATH + "cancel", json={"scan": scan}))
        assert ok(admin.get("/api/accounts"))[0]["personal_verified"]
    with DB() as db:
        assert db.scalar(select(NapCatAccess)) is None
        logs = " ".join(db.scalars(select(Log.body)))
        assert webui.secret not in logs and QR not in logs
        assert db.scalar(select(Account.qq)) == QQ
    rows = ok(admin.get(PATH + "instances"))
    assert rows[0]["bound_qq"] == QQ and rows[1]["bound_qq"] == ""
    webui.info["uin"] = "8888888"
    second = start_session(admin, webui)
    assert poll(admin, second).status_code == 409


def test_existing_or_expired_login_needs_confirmation(slots, admin, webui):
    scan = start_session(admin, webui)
    online(admin, webui, scan)
    assert not ok(poll(admin, scan))["auto_connect"]
    scan = start_session(admin, webui)
    webui.state = {"isLogin": False, "qrcodeurl": QR}
    assert ok(poll(admin, scan))["phase"] == "qr"
    webui.state["loginError"] = "expired"
    assert ok(poll(admin, scan))["phase"] == "expired"
    online(admin, webui, scan)
    assert not ok(poll(admin, scan))["auto_connect"]
    assert not webui.changes


def test_booting_only_on_transport_failure(slots, admin, webui, monkeypatch):
    source = {"source": digest(hosted.endpoints()[0])}
    webui.secret = "changed"
    assert admin.post(PATH + "start", json=source).status_code == 400

    def down(req):
        raise httpx.ConnectError("test preparing", request=req)

    monkeypatch.setattr(
        napcat_client,
        "connection",
        lambda: httpx.AsyncClient(transport=httpx.MockTransport(down), trust_env=False),
    )
    assert ok(admin.post(PATH + "start", json=source)) == {"phase": "booting"}
    assert admin.post(PATH + "forget", json=source).status_code == 400
    assert not ok(admin.get("/api/accounts"))


@pytest.mark.parametrize("previous", ["manual", "scan"])
def test_existing_connection_must_explicitly_move_and_disables_previous_token(
    slots, admin, acct, webui, previous
):
    with DB.begin() as db:
        a = db.get(Account, acct)
        a.label = "保留的客户账号"
        if previous == "scan":
            db.add(
                NapCatBinding(
                    account=acct,
                    endpoint=digest("http://old:6099"),
                    qq_version="9.9.17",
                    configured=True,
                )
            )
    scan = start_session(admin, webui)
    assert ok(poll(admin, scan))["phase"] == "qr"
    online(admin, webui, scan)
    result = ok(poll(admin, scan))
    assert result["migration"] and not result["auto_connect"]
    assert bind(admin, scan).status_code == 409
    move = {"scan": scan, "qq": QQ, "migrate": True}
    with connected(admin, acct):
        assert admin.post(PATH + "bind", json=move).status_code == 409
        assert not webui.changes
        with DB() as db:
            assert reveal(db.get(Account, acct).token) == ACCESS
    eventually(lambda: not ok(admin.get("/api/accounts"))[0]["online"])
    assert ok(admin.post(PATH + "bind", json=move))["account"] == acct
    token = webui.changes[0]["network"]["websocketClients"][-1]["token"]
    assert ACCESS != token
    with pytest.raises(WebSocketDisconnect), connected(admin, acct):
        pytest.fail("old device is still trusted")
    with connected(admin, acct, token=token):
        assert ok(poll(admin, scan))["phase"] == "connected"
        accounts = ok(admin.get("/api/accounts"))
        assert len(accounts) == 1
        assert accounts[0]["label"] == "保留的客户账号"
        assert accounts[0]["personal_verified"]
    assert len(webui.changes) == 1


def test_another_server_slot_cannot_take_account(slots, admin, acct, webui):
    with DB.begin() as db:
        db.add(
            NapCatBinding(
                account=acct,
                endpoint=digest(hosted.ADDRESSES[1]),
                qq_version="9.9.18",
                configured=True,
            )
        )
    scan = start_session(admin, webui)
    assert ok(poll(admin, scan))["phase"] == "qr"
    webui.state = {"isLogin": True}
    assert poll(admin, scan).status_code == 409
    assert (
        admin.post(PATH + "bind", json={"scan": scan, "qq": QQ, "migrate": True}).status_code == 409
    )
    assert not webui.changes
    with DB() as db:
        assert reveal(db.get(Account, acct).token) == ACCESS


def test_quick_login_preference_after_reopen(slots, admin, webui):
    scan = start_session(admin, webui)
    online(admin, webui, scan)
    assert not ok(poll(admin, scan))["resume"]
    webui.automatic = QQ
    assert ok(poll(admin, scan))["resume"]
    assert not webui.changes
