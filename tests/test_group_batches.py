"""Paired NapCat group applications with a real API session and OneBot link."""

import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest
from conftest import QQ, TEST_PASSWORD, create, eventually, ok
from sqlalchemy import select
from test_napcat import CREDENTIAL, SOURCE
from test_onebot import connected

from app import group_batches as batches
from app import napcat, napcat_client, submission
from app.db import DB, Account, Log, NapCatBinding, RequestAttempt, Ticket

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


@pytest.mark.parametrize("fail", ["missing", "identity"])
def test_mismatched_or_missing_plugin_is_not_a_submission(admin, acct, plugin, fail):
    ids = prepare(admin, acct)
    plugin.fail = fail
    with connected(admin, acct):
        b = check(admin, acct, ids, "stopped")
        assert b["error"] and not plugin.sent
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


@pytest.mark.parametrize("stop", [True, False])
def test_minute_limit_queues_without_new_confirmation(admin, acct, plugin, monkeypatch, stop):
    ids = prepare(admin, acct, 2)
    with DB.begin() as db:
        db.get(Account, acct).policy = {"per_minute": 1}
    original = submission.capacity

    def capacity(db, a, policy):
        delay = original(db, a, policy)
        if delay and not stop:
            # Test doubles advance only the local cooldown; use the real lock and claim.
            monkeypatch.setattr(submission, "capacity", lambda *args: 0)
            return 1
        return delay

    monkeypatch.setattr(submission, "capacity", capacity)
    with connected(admin, acct):
        b = check(admin, acct, ids)
        body = payload(b, {"id": ids[0]}, {"id": ids[1], "answer": "answer"})
        ok(admin.post(path(acct) + "/send", json=body))
        eventually(lambda: view(admin, acct)["items"][1].get("resume"))
        assert len(plugin.sent) == 1
        if stop:
            ok(admin.post(path(acct) + "/stop", json={"batch": b["batch"]}))
            assert wait(admin, acct, "stopped")["items"][1]["state"] == "skipped"
            assert len(plugin.sent) == 1
        else:
            assert wait(admin, acct, "done")["items"][1]["state"] == "submitted"
            assert len(plugin.sent) == 2
