"""Real local Node process and FastAPI, replacing only the QQ client with a fixture."""

import asyncio
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
import test_napcat as nap
from conftest import ACCESS, QQ, create, eventually, ok
from sqlalchemy import select
from starlette.websockets import WebSocketDisconnect
from test_napcat import webui as webui
from test_onebot import GROUP, HEADERS, TARGET

from app import icalingua as ic
from app import onebot
from app.auth import COOKIE
from app.core import reveal
from app.db import DB, Account, Contact, IcalinguaBinding, Log, RequestAttempt, Ticket

START = "/api/icalingua/start"
STATUS = "/api/icalingua/status"
CANCEL = "/api/icalingua/cancel"
pytestmark = pytest.mark.skipif(
    not shutil.which("node"), reason="Node.js is required for local bridge tests"
)


@pytest.fixture
def transport(monkeypatch):
    state = {"mode": "ok", "calls": [], "launches": []}

    async def launch(qq, path, *, direct=False):
        state["launches"].append((qq, path, direct))
        path.mkdir(parents=True, exist_ok=True)
        proc = await asyncio.create_subprocess_exec(
            shutil.which("node"),
            str(Path(__file__).with_name("local_worker.cjs")),
            qq,
            state.get("next", state["mode"]) if direct else state["mode"],
            cwd=path,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
        )
        if qq == "--diagnose":
            state["probe"] = proc
        return proc

    original = ic.Worker.send_json

    async def capture(self, packet):
        state["calls"].append((packet["action"], packet["params"]))
        await original(self, packet)

    monkeypatch.setattr(ic, "runtime", lambda: shutil.which("node"))
    monkeypatch.setattr(ic, "launch", launch)
    monkeypatch.setattr(ic.Worker, "send_json", capture)
    return state


def login(c, mode="connected", qq=QQ, **params):
    token = ok(c.post(START, json={"qq": qq, **params}))["scan"]

    def response():
        d = ok(c.get(STATUS, params={"scan": token}))
        return d if d["phase"] == mode else None

    data = eventually(response)
    if mode != "connected":
        return data
    aid = data["account"]
    eventually(lambda: ok(c.get(f"/api/accounts/{aid}/contacts?kind=group"))["total"])
    return aid


def prepare(c, aid, kind="join_group", numbers=None, body="来自 {群号}"):
    result = ok(
        c.post(
            f"/api/accounts/{aid}/requests/prepare",
            json={
                "kind": kind,
                "group": GROUP if kind == "add_friend" else "",
                "numbers": numbers or ["22334455", "33445566"],
                "verification": body,
                "preview": False,
            },
        )
    )
    return [r["id"] for r in result["items"] if "id" in r]


def submit(c, aid, ids, **kwargs):
    return c.post(
        f"/api/accounts/{aid}/requests/submit", json={"confirmed": True, "ids": ids, **kwargs}
    )


def test_private_cancelled_qr_and_wrong_account(admin, transport):
    c = admin
    transport["mode"] = "wait"
    for bad in ["1234", "4294967296", "bad"]:
        assert c.post(START, json={"qq": bad}).status_code == 422
    token = ok(c.post(START, json={"qq": QQ}))["scan"]
    resp = eventually(
        lambda: r if (r := c.get(STATUS, params={"scan": token})).json()["phase"] == "qr" else None
    )
    assert resp.headers["cache-control"] == "no-store"
    assert resp.json()["image"].startswith("data:image/png;base64,")
    old = c.cookies.get(COOKIE)
    c.cookies.clear()  # Open a second admin session without rotating the first cookie.
    ok(c.post("/api/login", json={"name": "admin", "password": "a-secure-test-password"}))
    assert c.get(STATUS, params={"scan": token}).status_code == 410
    assert c.post(CANCEL, json={"scan": token}).status_code == 410
    c.cookies.clear()
    c.cookies.set(COOKIE, old)
    ok(c.post(CANCEL, json={"scan": token}))
    assert QQ not in ic.workers
    assert c.get(STATUS, params={"scan": token}).status_code == 410
    for mode in ["wrong", "verify"]:
        transport["mode"] = mode
        data = login(c, "failed")
        assert "image" not in data and "private" not in data["error"]
        eventually(lambda: QQ not in ic.workers)
    assert ok(c.get("/api/accounts")) == []
    with DB() as db:
        assert not any("base64" in row.body or token in row.body for row in db.scalars(select(Log)))


def test_isolated_binding_controls_and_migration(admin, transport):
    c = admin
    aid = create(c)
    assert c.post(START, json={"qq": QQ}).status_code == 409
    assert login(c, replace=True) == aid
    row = ok(c.get("/api/accounts"))[0]
    assert row["personal_verified"] and row["online"] and row["protocol"] == "icalingua"
    assert "token" not in row and "profile" not in row
    with DB() as db:
        secret = reveal(db.get(Account, aid).token)
        assert secret != ACCESS
        profile = db.get(IcalinguaBinding, aid).profile
    assert {"add_friend", "add_group"} <= {
        i["action"] for i in ok(c.get(f"/api/accounts/{aid}/capabilities"))
    }
    assert c.put(f"/api/accounts/{aid}", json={"qq": QQ, "token": ACCESS}).status_code == 400
    assert c.post(START, json={"qq": QQ}).status_code == 409
    url = f"/api/accounts/{aid}/connection/"
    ok(c.post(url + "stop"))
    assert not ic.workers and not onebot.links
    transport["mode"] = "wait"
    ok(c.post(url + "start"))
    eventually(lambda: not ic.workers)
    with (
        pytest.raises(WebSocketDisconnect),
        c.websocket_connect(
            f"/onebot/{aid}", headers={**HEADERS, "Authorization": "Bearer " + secret}
        ),
    ):
        pass
    transport["mode"] = "resume"
    ok(c.post(url + "reconnect"))
    eventually(lambda: ok(c.get("/api/accounts"))[0]["online"])
    with DB() as db:
        assert db.get(IcalinguaBinding, aid).profile == profile
    ok(c.post(url + "stop"))
    assert not ok(c.get("/api/accounts"))[0]["enabled"]


def test_real_pipe_batch_and_idempotence(admin, transport):
    c = admin
    aid = login(c)
    ids = prepare(c, aid, "add_friend", [TARGET, "34567891"], "你好 {昵称}")
    assert len(ids) == 2
    assert not any(n.startswith("add_") for n, p in transport["calls"])
    assert submit(c, aid, ids, confirmed=False).status_code == 422
    assert submit(c, aid, ids, confirmed="yes").status_code == 422
    result = ok(submit(c, aid, ids + ids))["items"]
    assert [i["state"] for i in result] == ["submitted", "submitted"]
    assert [p for n, p in transport["calls"] if n == "add_friend"] == [
        {
            "user_id": int(TARGET) + i,
            "group_id": int(GROUP),
            "comment": "你好 测试群友 " + str(i + 1),
        }
        for i in range(2)
    ]
    assert submit(c, aid, ids).status_code == 409
    assert c.post(f"/api/tickets/{ids[0]}/submitted").status_code == 409
    more = prepare(c, aid)
    assert len(more) == 2
    assert all(r["state"] == "submitted" for r in ok(submit(c, aid, more))["items"])
    assert [p for n, p in transport["calls"] if n == "add_group"] == [
        {"group_id": no, "comment": "来自 " + str(no)} for no in [22334455, 33445566]
    ]
    with DB() as db:
        assert len(list(db.scalars(select(RequestAttempt)))) == 4
        assert all(t.status == "pending" for t in db.scalars(select(Ticket)))
        person = db.scalar(select(Contact).filter_by(qq=TARGET))
        assert not person.listed and person.consent == "unknown"
    assert not prepare(c, aid)
    assert "add_friend" not in onebot.ACTIONS and "add_group" not in onebot.ACTIONS


@pytest.mark.parametrize(
    "mode,expected", [("reject", "failed"), ("timeout", "uncertain"), ("disconnect", "uncertain")]
)
def test_batch_stops_on_error_without_retries(admin, transport, mode, expected):
    transport["mode"] = mode
    aid = login(admin)
    ids = prepare(admin, aid)
    result = ok(submit(admin, aid, ids))
    assert [i["state"] for i in result["items"]] == [expected, "skipped"]
    assert "secret" not in str(result)
    assert submit(admin, aid, ids).status_code == 409
    assert [n for n, p in transport["calls"]].count("add_group") == 1
    with DB() as db:
        assert db.get(Ticket, ids[0]).subtype == expected
        assert db.get(Ticket, ids[1]).subtype == "prepared"
        assert db.get(RequestAttempt, ids[0]).outcome == expected


def test_concurrent_clicks_and_limit(admin, transport):
    transport["mode"] = "delay"
    aid = login(admin)
    ids = prepare(admin, aid)
    with DB.begin() as db:
        db.get(Account, aid).policy = {"per_minute": 1}
    with ThreadPoolExecutor(max_workers=2) as pool:
        calls = [pool.submit(submit, admin, aid, [ids[0]]) for _ in range(2)]
        assert sorted(j.result().status_code for j in calls) == [200, 409]
    result = ok(submit(admin, aid, [ids[1]]))["items"][0]
    assert result["state"] == "skipped" and "限额" in result["reason"]
    assert [n for n, p in transport["calls"]].count("add_group") == 1


def test_contact_rechecks_and_protocol_scope(admin, transport):
    c = admin
    aid = login(c)
    nap = create(c, qq="99223344", token="unrelated-token-123456")
    ids = prepare(c, aid, "add_friend", [TARGET, "34567891"])
    other = prepare(c, nap)
    assert submit(c, nap, other).status_code == 409
    assert submit(c, aid, [*ids, *other]).status_code == 403
    with DB.begin() as db:
        db.scalar(select(Contact).filter_by(qq=TARGET)).consent = "unsubscribed"
    assert submit(c, aid, ids).status_code == 403
    too_long = prepare(c, aid, body="甲" * 90)
    assert submit(c, aid, too_long).status_code == 422
    assert not any(n.startswith("add_") for n, p in transport["calls"])


def test_confirm_from_notice_and_updated_list_only(admin, transport):
    transport["mode"] = "notice"
    aid = login(admin)
    ids = prepare(admin, aid, "add_friend", [TARGET])
    ok(submit(admin, aid, ids))

    def approved():
        with DB() as db:
            return db.get(Ticket, ids[0]).status == "approved"

    eventually(approved)
    with DB() as db:
        person = db.scalar(select(Contact).filter_by(qq=TARGET))
        assert person.listed and person.consent == "unknown"
    groups = prepare(admin, aid)
    ok(submit(admin, aid, groups))
    assert ok(admin.post(f"/api/accounts/{aid}/sync/group"))["confirmed"] == 2
    with DB() as db:
        assert all(db.get(Ticket, i).status == "approved" for i in groups)


def test_return_to_original_napcat_and_never_overwrite_unknown_rows(admin, transport, webui):
    c = admin
    scan = nap.begin(c)
    nap.online(c, webui, scan)
    aid = ok(nap.bind(c, scan))["account"]
    original = webui.config["network"]["websocketClients"][1]
    original["custom"] = "keep-this"
    previous = original["token"]
    assert login(c, replace=True) == aid
    with DB() as db:
        profile = ic.profile_path(db.get(IcalinguaBinding, aid).profile)
        assert profile.is_dir()
        assert reveal(db.get(Account, aid).token) != previous
    ok(c.post(f"/api/accounts/{aid}/connection/stop"))
    scan = nap.begin(c, account=aid)
    nap.online(c, webui, scan)
    assert ok(nap.poll(c, scan))["migration"]
    assert nap.bind(c, scan).status_code == 409
    path = nap.PATH + "bind"
    data = {"qq": QQ, "scan": scan, "migrate": True}
    original["token"] = "edited-by-someone-else"
    assert c.post(path, json=data).status_code == 409
    assert len(webui.changes) == 1 and profile.is_dir()
    original["token"] = previous
    webui.ignore_change = True
    assert not c.post(path, json=data).is_success
    assert ok(c.get("/api/accounts"))[0]["protocol"] == "icalingua" and profile.is_dir()
    webui.ignore_change = False
    assert ok(c.post(path, json=data))["account"] == aid
    updated = webui.config["network"]["websocketClients"]
    assert len(updated) == 2 and updated[1]["token"] != previous
    assert updated[0]["name"] == "other" and updated[1]["custom"] == "keep-this"
    assert ok(c.get("/api/accounts"))[0]["protocol"] == "napcat"
    assert not profile.exists()


def test_ica_preflight_measures_rendered_utf8_and_numbers(admin, transport):
    aid = login(admin)
    url = f"/api/accounts/{aid}/requests/prepare"
    data = {
        "kind": "join_group",
        "numbers": ["4294967296", "2147483648"],
        "verification": "核" * 83 + "{群号}",
        "preview": True,
    }
    rows = ok(admin.post(url, json=data))["items"]
    assert "范围" in rows[0]["reason"]
    assert "255" in rows[1]["reason"]
    assert not [r for r in rows if "id" in r]
    assert not any(n.startswith("add_") for n, _ in transport["calls"])


def test_revoking_login_session_expires_qr_without_binding(admin, transport):
    transport["mode"] = "wait"
    scan = ok(admin.post(START, json={"qq": QQ}))["scan"]
    eventually(lambda: ok(admin.get(STATUS, params={"scan": scan}))["phase"] == "qr")
    worker = ic.scans[scan]
    ok(admin.post("/api/logout", json={}))
    admin.portal.call(ic.expire)
    assert not ic.scans and not ic.workers and not worker.directory.exists()
    with DB() as db:
        assert not db.scalar(select(Account))


def test_recover_does_not_repeat_unacknowledged_applications(admin, transport):
    from app.main import recover

    aid = login(admin)
    tid = prepare(admin, aid)[0]
    ok(admin.post(f"/api/accounts/{aid}/connection/stop"))
    with DB.begin() as db:
        db.get(Ticket, tid).subtype = "sending"
        db.add(
            RequestAttempt(
                ticket=tid, kind="join_group", target="22334455", account=aid, actor="admin"
            )
        )
    recover()
    with DB() as db:
        assert db.get(Ticket, tid).subtype == "uncertain"
        assert db.get(RequestAttempt, tid).outcome == "uncertain"
    assert submit(admin, aid, [tid]).status_code == 409
    assert not any(n.startswith("add_") for n, _ in transport["calls"])


def test_two_accounts_crossed_targets_and_independent_limits(admin, transport):
    first = login(admin)
    second = login(admin, qq="23456789")
    assert len(ic.workers) == 2
    assert ic.workers[QQ].directory != ic.workers["23456789"].directory
    left, right = prepare(admin, first), prepare(admin, second)
    friend = prepare(admin, first, kind="add_friend", numbers=[TARGET])
    assert submit(admin, first, [left[0], right[0]]).status_code == 403
    assert submit(admin, first, [left[0], friend[0]]).status_code == 422
    assert submit(admin, first, left * 51).status_code == 422
    assert not any(n.startswith("add_") for n, _ in transport["calls"])
    with DB.begin() as db:
        account = db.get(Account, first)
        account.policy = dict(account.policy, per_day=1)
    assert [i["state"] for i in ok(submit(admin, first, left))["items"]] == ["submitted", "skipped"]
    assert [i["state"] for i in ok(submit(admin, second, right))["items"]] == [
        "submitted",
        "submitted",
    ]
    ok(admin.post(f"/api/accounts/{first}/connection/stop"))
    online = {a["id"]: a["online"] for a in ok(admin.get("/api/accounts"))}
    assert online == {first: False, second: True}
    assert set(ic.workers) == {"23456789"}


@pytest.mark.parametrize("first", ["transport", "silent"])
def test_qr_fetch_retries_only_once_before_display(admin, transport, monkeypatch, first):
    monkeypatch.setattr(ic, "FIRST_RESPONSE", 1.0)
    transport.update(mode=first, next="wait")
    token = ok(admin.post(START, json={"qq": QQ}))["scan"]

    def finished():
        result = ok(admin.get(STATUS, params={"scan": token}))
        return result if result["phase"] == "qr" else None

    data = eventually(finished)
    assert data["image"].startswith("data:image/png;base64,") and data["route"] == "default"
    path = transport["launches"][0][1]
    assert transport["launches"] == [(QQ, path, False), (QQ, path, True)]
    assert ok(admin.post(CANCEL, json={"scan": token}))["ok"]
    assert QQ not in ic.workers and not path.exists()
    assert ok(admin.get("/api/accounts")) == []


def test_qr_failure_is_bounded_and_can_restart_immediately(admin, transport):
    transport.update(mode="transport")
    data = login(admin, "failed")
    assert data["reason"] == "network_timeout" and data["route"] == "default"
    assert len(transport["launches"]) == 2
    transport.update(mode="ok")
    assert login(admin, fresh=True)
    assert len(transport["launches"]) == 3


@pytest.mark.parametrize(
    ("mode", "reason"),
    [
        ("already-default", "network_timeout"),
        ("denied", "no_image"),
        ("blocked", "protocol"),
        ("invalid", "image_invalid"),
        ("malicious", "runtime"),
        ("storage", "storage"),
        ("verify", "verify"),
        ("after-qr", "network"),
    ],
)
def test_qr_refusal_storage_and_post_qr_failures_are_not_retried(admin, transport, mode, reason):
    transport.update(mode=mode)
    data = login(admin, "failed")
    assert data["reason"] == reason and "image" not in data
    assert len(transport["launches"]) == 1 and "private" not in str(data)
    eventually(lambda: QQ not in ic.workers)
    assert not transport["launches"][0][1].exists()
    with DB() as db:
        assert all("private" not in item.body for item in db.scalars(select(Log)))


def test_diagnose_is_account_free_private_and_cleans_up(admin, transport):
    transport.update(mode="diagnose")
    assert (
        admin.post("/api/icalingua/diagnose", json={"host": "test.invalid", "qq": QQ}).status_code
        == 422
    )
    assert not transport["launches"]
    r = admin.post("/api/icalingua/diagnose", json={})
    assert r.headers["cache-control"] == "no-store"
    assert ok(r) == {"sdk": "ok", "storage": "ok", "network": "dns"}
    assert not ic.workers
    assert transport["probe"].returncode == 0
    flag, path, direct = transport["launches"][0]
    assert flag == "--diagnose" and not path.exists() and not direct
    transport.update(mode="malicious")
    assert ok(admin.post("/api/icalingua/diagnose", json={})) == {
        "sdk": "runtime",
        "storage": "unchecked",
        "network": "unchecked",
    }
    assert not transport["launches"][1][1].exists()
    admin.cookies.clear()
    assert admin.post("/api/icalingua/diagnose", json={}).status_code == 401
