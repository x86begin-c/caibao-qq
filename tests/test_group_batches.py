"""Paired NapCat group applications with a real API session and OneBot link."""

import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest
from conftest import QQ, TEST_PASSWORD, create, eventually, ok
from sqlalchemy import select
from test_napcat import CREDENTIAL, SOURCE
from test_onebot import connected, rpc

from app import group_batches as batches
from app import napcat, napcat_client, napcat_friends
from app.db import DB, Account, Contact, GroupCreation, Log, NapCatBinding, RequestAttempt, Ticket

pytest_plugins = ["test_napcat"]


@pytest.fixture
def plugin(acct, webui, monkeypatch):
    backend = SimpleNamespace(checks=[], sent=[], result="submitted", fail="", wait=False)
    monkeypatch.setenv("NAPCAT_WEBUI_TOKEN", webui.secret)
    monkeypatch.setattr(napcat, "last_logout", {})
    with DB.begin() as db:
        db.add(NapCatBinding(account=acct, endpoint=SOURCE, configured=True, qq_version="9.9.31"))

    async def handle(req):
        prefix = "/api/" + batches.PLUGIN
        if not req.url.path.startswith(prefix):
            return webui.handle(req)
        assert req.method == "POST" and req.headers["authorization"] == "Bearer " + CREDENTIAL
        assert req.url.host == "127.0.0.1" and not req.url.query
        packet = json.loads(req.content)
        group = packet["group"]
        assert packet["qq"] == QQ
        result = dict(version=1, qq=QQ, group=group, name="群" + group)
        if req.url.path == prefix + "inspect":
            backend.checks.append(packet)
            assert set(packet) == {"qq", "group"}
            if backend.fail == "service":
                return httpx.Response(503, text="untrusted-server-HTML")
            if backend.fail == "missing":
                return httpx.Response(404)
            if backend.fail == "identity":
                result["qq"] = "87654321"
            question = group.endswith("56")
            result.update(
                state="full" if group.endswith("57") else "ready",
                option=5 if question else 2,
                question="入群原因" if question else "",
            )
        else:
            assert req.url.path == prefix + "apply" and packet["confirmed"] is True
            assert len(packet["operation"]) == 32
            backend.sent.append(packet)
            while backend.wait:
                await asyncio.sleep(0.01)
            if backend.fail == "timeout":
                raise httpx.ReadTimeout("NEVER ECHO " + packet["verification"])
            if backend.fail == "different":
                result["group"] = "22330000"
            result.update(state=backend.result, code=3, errMsg="untrusted-private-text")
        return httpx.Response(200, json={"code": 0, "data": result})

    monkeypatch.setattr(
        napcat_client,
        "connection",
        lambda *args: httpx.AsyncClient(transport=httpx.MockTransport(handle), trust_env=False),
    )
    return backend


def path(aid):
    return f"/api/accounts/{aid}/requests/group-batch"


def prepare(client, aid, count=1):
    result = ok(
        client.post(
            f"/api/accounts/{aid}/requests/prepare",
            json={
                "kind": "join_group",
                "numbers": [str(22334455 + i) for i in range(count)],
                "verification": "申请群 {群号}",
                "preview": False,
            },
        )
    )
    assert result["count"] == count
    return [entry["id"] for entry in result["items"]]


def view(c, aid):
    return ok(c.get(path(aid)))


def wait(c, aid, phase):
    eventually(lambda: view(c, aid)["phase"] == phase)
    return view(c, aid)


def check(c, aid, ids, phase="ready"):
    batch = ok(c.post(path(aid) + "/check", json={"ids": ids}))
    assert batch["phase"] == "checking"
    result = wait(c, aid, phase)
    assert result["batch"] == batch["batch"]
    return result


def payload(batch, *items):
    return {"batch": batch["batch"], "confirmed": True, "items": list(items)}


def test_saved_group_list_answers_skip_and_membership_notice(admin, acct, plugin):
    ids = prepare(admin, acct, 3)
    assert ok(admin.get("/api/accounts"))[0]["group_applications"] == "napcat"
    with connected(admin, acct) as ws:
        batch = check(admin, acct, ids + [ids[0]])
        assert [r["state"] for r in batch["items"]] == ["ready", "ready", "skipped"]
        assert len(plugin.checks) == 3 and not plugin.sent
        regular, question, full = [{"id": i} for i in ids]
        endpoint = path(acct) + "/send"
        for bad in [
            payload(batch, question),
            payload(batch, full),
            payload(batch, regular, regular),
            payload(batch, dict(regular, answer="多余")),
            payload(batch, dict(question, answer="字" * 86)),
            dict(payload(batch, regular), confirmed=False),
        ]:
            assert admin.post(endpoint, json=bad).status_code == 422
        assert not plugin.sent
        body = payload(batch, regular, dict(question, answer="回答不应记录"))
        assert ok(admin.post(endpoint, json=body))["phase"] == "sending"
        assert admin.post(endpoint, json=body).status_code == 409
        assert admin.post(path(acct) + "/check", json={"ids": ids}).status_code == 409
        result = wait(admin, acct, "done")
        assert [r["state"] for r in result["items"]] == ["submitted", "submitted", "skipped"]
        assert "回答不应记录" not in str(result)
        assert [p["verification"] for p in plugin.sent] == ["申请群 22334455", "回答不应记录"]
        assert len({p["operation"] for p in plugin.sent}) == 2
        with DB() as db:
            assert not any("回答不应记录" in body for body in db.scalars(select(Log.body)))
            assert db.get(Ticket, ids[0]).status == "pending"
            assert db.get(Ticket, ids[2]).subtype == "prepared" and not db.get(
                RequestAttempt, ids[2]
            )
        ws.send_json(
            {
                "self_id": int(QQ),
                "post_type": "notice",
                "notice_type": "group_increase",
                "group_id": 22334455,
                "user_id": int(QQ),
                "operator_id": 99887766,
                "sub_type": "approve",
            }
        )
        eventually(lambda: view(admin, acct)["items"][0]["state"] == "confirmed")
        assert view(admin, acct)["items"][1]["state"] == "submitted"


@pytest.mark.parametrize(
    ("result", "fail", "expected"),
    [
        ("submitted", "timeout", "uncertain"),
        ("submitted", "different", "uncertain"),
        ("unknown", "", "uncertain"),
        ("rejected", "", "failed"),
        ("changed", "", "failed"),
    ],
)
def test_bad_receipt_never_retries_or_moves_to_the_next_group(
    admin, acct, plugin, result, fail, expected
):
    ids = prepare(admin, acct, 2)
    plugin.result, plugin.fail = result, fail
    with connected(admin, acct):
        batch = check(admin, acct, ids)
        body = payload(batch, {"id": ids[0]}, {"id": ids[1], "answer": "private-answer"})
        ok(admin.post(path(acct) + "/send", json=body))
        final = wait(admin, acct, "stopped")
        assert [r["state"] for r in final["items"]] == [expected, "skipped"]
        assert all(
            secret not in str(final)
            for secret in ["untrusted-private-text", "private-answer", "NEVER ECHO"]
        )
        assert admin.post(path(acct) + "/send", json=body).status_code == 409
        assert len(plugin.sent) == 1
        with DB() as db:
            assert db.get(RequestAttempt, ids[0]).outcome == expected
            assert db.get(Ticket, ids[1]).subtype == "prepared"


@pytest.mark.parametrize("fail", ["missing", "identity", "service"])
def test_mismatched_or_missing_plugin_is_not_a_submission(admin, acct, plugin, fail):
    ids = prepare(admin, acct)
    plugin.fail = fail
    with connected(admin, acct):
        b = check(admin, acct, ids, "stopped")
        assert b["error"] and not plugin.sent
        if fail == "service":
            assert b["error"] == batches.MISSING
        with DB() as db:
            assert not db.get(RequestAttempt, ids[0])


def test_only_paired_same_account_same_session_and_same_connection(admin, acct, plugin):
    other = create(admin, qq="87654321", token="a-different-local-token")
    ids = prepare(admin, acct)
    foreign = prepare(admin, other)
    assert admin.post(path(acct) + "/check", json={"ids": ids}).status_code == 409
    assert admin.post(path(other) + "/check", json={"ids": foreign}).status_code == 409
    with connected(admin, acct):
        assert admin.post(path(acct) + "/check", json={"ids": foreign}).status_code == 403
        b = check(admin, acct, ids)
        body = payload(b, {"id": ids[0]})
    with connected(admin, acct):
        assert admin.post(path(acct) + "/send", json=body).status_code == 409
        b = check(admin, acct, ids)
        with DB.begin() as db:
            db.get(Ticket, ids[0]).body = "new verification"
        assert admin.post(path(acct) + "/send", json=payload(b, {"id": ids[0]})).status_code == 409
        ok(admin.post("/api/login", json={"name": "admin", "password": TEST_PASSWORD}))
        assert view(admin, acct) is None
        assert admin.post(path(acct) + "/stop", json={"batch": b["batch"]}).status_code == 409
        assert not plugin.sent


def test_queue_waits_and_stop_does_not_abort_an_existing_call(admin, acct, plugin):
    ids = prepare(admin, acct, 2)
    plugin.wait = True
    with connected(admin, acct):
        b = check(admin, acct, ids)
        body = payload(b, {"id": ids[0]}, {"id": ids[1], "answer": "answer"})
        ok(admin.post(path(acct) + "/send", json=body))
        try:
            eventually(lambda: plugin.sent)
            assert ok(admin.post(path(acct) + "/stop", json={"batch": b["batch"]}))["stopped"]
        finally:
            plugin.wait = False
        final = wait(admin, acct, "stopped")
        assert [r["state"] for r in final["items"]] == ["submitted", "skipped"]
        assert len(plugin.sent) == 1


def test_obsolete_limits_do_not_queue_or_stop_a_confirmed_batch(admin, acct, plugin):
    ids = prepare(admin, acct, 2)
    with DB.begin() as db:
        db.get(Account, acct).policy = {"per_minute": 1, "per_day": 1}
    with connected(admin, acct):
        b = check(admin, acct, ids)
        body = payload(b, {"id": ids[0]}, {"id": ids[1], "answer": "answer"})
        ok(admin.post(path(acct) + "/send", json=body))
        rows = wait(admin, acct, "done")["items"]
        assert [r["state"] for r in rows] == ["submitted", "submitted"]
        assert len(plugin.sent) == 2


def test_saved_questions_failed_attempts_and_safe_manual_recheck(admin, acct, plugin):
    ids = prepare(admin, acct, 3)
    manual = f"/api/accounts/{acct}/requests?section=groups&status=manual"
    with connected(admin, acct):
        batch = check(admin, acct, ids)
        rows = ok(admin.get(manual))["items"]
        assert {r["id"] for r in rows} == set(ids[1:])
        assert any("入群原因" in r["result"] for r in rows)
        assert any("人数已满" in r["result"] for r in rows)
        plugin.result = "rejected"
        ok(admin.post(path(acct) + "/send", json=payload(batch, {"id": ids[0]})))
        wait(admin, acct, "stopped")
        assert ok(admin.get("/api/requests/summary"))["manual_groups"] == 3
        url = path(acct) + "/recheck"
        data = dict(id=ids[0], group="22334455", verification="更新说明")
        assert admin.post(url, json=dict(data, group="22334456")).status_code == 409
        new = ok(admin.post(url, json=data))
        assert new["subtype"] == "prepared" and new["body"] == data["verification"]
        assert new["id"] != ids[0] and admin.post(url, json=data).status_code == 409
        assert len(plugin.sent) == 1
        with DB() as db:
            assert db.get(RequestAttempt, ids[0]).outcome == "failed"
            assert db.get(Ticket, ids[0]).status == "rejected"
            assert not db.get(RequestAttempt, new["id"])
        plugin.result = "submitted"
        b = check(admin, acct, [ids[1]])
        ok(
            admin.post(
                path(acct) + "/send", json=payload(b, {"id": ids[1], "answer": "仅传递一次"})
            )
        )
        wait(admin, acct, "done")
        assert admin.post(url, json=dict(data, id=ids[1], group="22334456")).status_code == 409
        assert {r["id"] for r in ok(admin.get(manual))["items"]} == {ids[2], new["id"]}
        assert "仅传递一次" not in str(ok(admin.get(manual)))


def test_managed_group_channel_never_falls_back_to_plugin(admin, acct, plugin, monkeypatch, webui):
    ids = prepare(admin, acct)
    monkeypatch.setattr(napcat_friends, "managed", lambda endpoint: endpoint == SOURCE)
    plugin.fail = "service"
    calls = []

    class Local(napcat_friends.GroupChannel):
        async def rpc(self, packet):
            calls.append(packet["action"])
            if packet["action"] == "apply":
                return dict(
                    stage="verify", qq=QQ, group="22334455", operation=packet["packet"]["operation"]
                )
            if packet["action"] == "verify":
                assert packet["approved"]
            return dict(
                stage="result",
                data=dict(
                    version=1,
                    qq=QQ,
                    group="22334455",
                    name="本地",
                    option=2,
                    question="",
                    state="ready" if packet["action"] == "inspect" else "submitted",
                ),
            )

    def begin(ws, correct=True):
        ok(admin.post(path(acct) + "/check", json={"ids": ids}))
        rpc(ws, "get_login_info", {"user_id": int(QQ) if correct else 22338899})
        return wait(admin, acct, "ready" if correct else "stopped")

    with connected(admin, acct) as ws:
        assert check(admin, acct, ids, "stopped")["error"] == napcat_friends.GROUP_OFFLINE
        monkeypatch.setitem(napcat_friends.group_channels, SOURCE, Local(None))
        assert begin(ws, False)["error"] == napcat_friends.CHANGED
        assert not calls
        b = begin(ws)
        monkeypatch.setitem(napcat_friends.group_channels, SOURCE, Local(None))
        assert admin.post(path(acct) + "/send", json=payload(b, {"id": ids[0]})).status_code == 409
        b = begin(ws)
        ok(admin.post(path(acct) + "/send", json=payload(b, {"id": ids[0]})))
        for _ in range(2):
            rpc(ws, "get_login_info", {"user_id": int(QQ)})
        assert "auth/login" not in webui.calls
        assert wait(admin, acct, "done")["items"][0]["state"] == "submitted"
        assert calls == ["inspect", "inspect", "apply", "verify"]
        assert not plugin.checks and not plugin.sent


@pytest.mark.parametrize("result", ["created", "lost", "unsubscribed", "changed", "rejected"])
def test_create_chat_exact_preview_and_no_automatic_retry(admin, acct, plugin, monkeypatch, result):
    members = ["22334455", "33445566"]
    url = f"/api/accounts/{acct}/group-chats"
    with DB.begin() as db:
        rows = [Contact(account=acct, kind="user", qq=q, listed=True) for q in [*members, QQ]]
        db.add_all(rows)
    refs = [dict(id=c.id, qq=c.qq) for c in rows]
    data = dict(name="讨论组", friends=refs[:2])
    sent = []

    async def numbers(aid):
        assert aid == acct
        return set(members)

    class Local(napcat_friends.GroupChannel):
        async def rpc(self, packet):
            action = packet["action"]
            if action == "verify":
                assert packet["approved"] and packet["members"] == members
                sent.append(packet)
                if result == "lost":
                    raise TimeoutError
                return dict(
                    stage="result",
                    data=dict(
                        version=1,
                        qq=QQ,
                        state=result,
                        group="12345555" if result == "created" else "",
                    ),
                )
            payload = packet["packet"]
            assert payload["name"] == data["name"] and payload["members"] == members
            if action == "check_chat":
                return dict(stage="result", data=dict(version=1, qq=QQ, state="ready"))
            assert action == "create_chat" and payload["confirmed"]
            return dict(
                stage="verify",
                qq=QQ,
                operation=payload["operation"],
                name=payload["name"],
                members=members[::-1] if result == "changed" else members,
            )

    async def identity(peer):
        assert peer.aid == acct and peer.qq == QQ

    monkeypatch.setattr(napcat_friends, "verify_login", identity)
    monkeypatch.setattr(batches.onebot, "friend_numbers", numbers)
    monkeypatch.setitem(napcat_friends.group_channels, SOURCE, Local(None))
    with connected(admin, acct):
        for invalid in [refs[:1], refs, refs[:1] * 2]:
            assert admin.post(url + "/check", json=dict(data, friends=invalid)).status_code in (
                409,
                422,
            )
        checked = ok(admin.post(url + "/check", json=data))
        assert [c["qq"] for c in checked["members"]] == members
        confirm = dict(preview=checked["preview"], confirmed=True)
        assert admin.post(url + "/create", json=dict(confirm, confirmed=False)).status_code == 422
        assert admin.post(url + "/create", json=confirm | data).status_code == 422
        assert not sent and not ok(admin.get(url))
        if result == "unsubscribed":
            with DB.begin() as db:
                db.get(Contact, rows[0].id).consent = "unsubscribed"
            assert admin.post(url + "/create", json=confirm).status_code == 409
            assert not sent and not ok(admin.get(url))
            return
        answer = ok(admin.post(url + "/create", json=confirm))
        expected = {"lost": "uncertain", "changed": "uncertain", "rejected": "failed"}.get(
            result, result
        )
        assert answer["state"] == expected
        assert bool(answer["group"]) == (result == "created")
        assert admin.post(url + "/create", json=confirm).status_code == 409
        if expected != "failed":
            assert (
                admin.post(url + "/check", json=dict(data, friends=refs[1::-1])).status_code == 409
            )
        assert len(sent) == (0 if result == "changed" else 1)
        records = ok(admin.get(url))
        assert (
            len(records) == 1 and records[0]["state"] == expected and "operation" not in records[0]
        )
        with DB() as db:
            assert db.scalar(select(GroupCreation)).count == 2
            assert all(db.get(Contact, c.id).consent == "unknown" for c in rows)
        assert not plugin.sent and not plugin.checks and not ok(admin.get("/api/messages"))["total"]
