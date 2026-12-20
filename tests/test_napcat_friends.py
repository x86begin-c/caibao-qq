"""A real ASGI login, paired OneBot connection and isolated client responses."""

import asyncio
from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import QQ, ok
from test_onebot import GROUP, connected, rpc

from app import napcat
from app import napcat_friends as friends
from app.core import Problem, contact, digest
from app.db import DB, NapCatBinding, RequestAttempt, Ticket

ENDPOINT = digest("http://qq1:6099")
FIRST, SECOND = "4123456780", "4123456781"


class Link:
    def __init__(self):
        self.calls = []
        self.rule = "ready"
        self.questions = set()
        self.result = "submitted"

    async def rpc(self, data):
        self.calls.append(data)
        if data["action"] == "inspect":
            if data["target"] in self.questions:
                return {"state": "question", "raw": "private"}
            return {"state": self.rule, "rule": 1, "extra": "private"}
        if data["action"] == "receipt":
            assert data["since"] > 0 and "confirmed" not in data and "comment" not in data
            return {"state": self.receipt, "raw": "private"}
        assert data["confirmed"] and data["id"] == self.calls[-2]["id"]
        if self.result == "lost":
            raise Problem("private")
        return {"state": self.result, "code": 17, "raw": "private"}


@pytest.fixture
def slot(acct, monkeypatch):
    link = Link()
    monkeypatch.setattr(friends, "RECEIPT_DELAYS", ())
    monkeypatch.setitem(friends.channels, ENDPOINT, link)
    with DB.begin() as db:
        db.add(NapCatBinding(account=acct, endpoint=ENDPOINT, configured=True, qq_version="1"))
    return link


def prepare(aid, group=""):
    with DB.begin() as db:
        if group:
            contact(db, aid, "group", group, True).listed = True
        rows = [
            Ticket(
                kind="add_friend", account=aid, qq=q, group=group, subtype="prepared", body="你好"
            )
            for q in [FIRST, SECOND]
        ]
        db.add_all(rows)
        db.flush()
        return [row.id for row in rows]


@pytest.mark.parametrize("mode", ["restore", "different", "off", "list", "qr", "scan", "online"])
def test_automatic_recovery_is_limited_to_stalled_paired_account(acct, slot, monkeypatch, mode):
    base = "http://qq1:6099"
    calls = []

    class Client:
        credential = ""

        def __init__(self, url):
            assert url == base

        async def authorize(self, access, code):
            return True

        async def request(self, route):
            if route == "QQLogin/GetQuickLoginQQ":
                return {"different": FIRST, "off": ""}.get(mode, QQ)
            assert route == "QQLogin/GetQuickLoginList"
            return [QQ] if mode == "list" else []

        async def state(self):
            return {"isLogin": mode == "online", "loginPhase": "waiting_qrcode"}

        async def scan(self):
            return {"phase": "qr" if mode == "qr" else "preparing"}

    async def no_wait(_):
        pass

    async def rpc(data):
        calls.append(data)

    monkeypatch.setattr(napcat, "WebUI", Client)
    monkeypatch.setattr(napcat, "resolve", lambda _: (base, "a" * 64))
    monkeypatch.setattr(napcat.hosted, "endpoints", lambda: (base,))
    monkeypatch.setattr(napcat.asyncio, "sleep", no_wait)
    monkeypatch.setattr(slot, "rpc", rpc)
    if mode == "scan":
        monkeypatch.setitem(napcat.scans, "active", napcat.Scan("owner", Client(base), 0, QQ))
        monkeypatch.setattr(Client, "base", base, raising=False)
    asyncio.run(napcat.restore_slot(ENDPOINT, slot))
    assert len(calls) == int(mode == "restore")
    if calls:
        assert calls[0]["action"] == "restore" and calls[0]["qq"] == QQ
        assert set(calls[0]) == {"action", "qq", "id"}


def path(aid):
    return f"/api/accounts/{aid}/requests/"


def submit(c, aid, ids, confirmed=True):
    return c.post(path(aid) + "submit", json={"ids": ids, "confirmed": confirmed})


def answer(ws, target, *, group="", login=QQ):
    if group:
        params = rpc(ws, "get_group_member_info", {"user_id": int(target), "group_id": int(group)})
        assert params["group_id"] == int(group) and params["user_id"] == int(target)
    rpc(ws, "get_friend_list", [])
    if not group:
        params = rpc(ws, "get_stranger_info", {"user_id": int(target), "nickname": "测试联系人"})
        assert params["user_id"] == int(target)
    if login:
        rpc(ws, "get_login_info", {"user_id": int(login)})


@pytest.mark.parametrize("group", ["", GROUP])
def test_verified_single_and_batch(admin, acct, slot, group):
    ids = prepare(acct, group)
    with connected(admin, acct) as ws, ThreadPoolExecutor() as pool:
        assert ok(admin.get("/api/accounts"))[0]["friend_applications"] == "napcat"
        assert submit(admin, acct, ids, False).status_code == 422
        future = pool.submit(admin.post, path(acct) + f"{ids[0]}/friend-check")
        answer(ws, FIRST, group=group)
        assert ok(future.result(4)) == {"id": ids[0], "rule": 1}
        assert [r["action"] for r in slot.calls] == ["inspect"]
        with DB() as db:
            assert db.get(RequestAttempt, ids[0]) is None
        future = pool.submit(submit, admin, acct, ids + ids)
        for qq in (FIRST, SECOND):
            answer(ws, qq, group=group)
        items = ok(future.result(4))["items"]
        assert [row["state"] for row in items] == ["submitted"] * 2
        assert "private" not in str(items)
        assert submit(admin, acct, ids).status_code == 409
    assert [r["target"] for r in slot.calls if r["action"] == "apply"] == [FIRST, SECOND]
    assert all(r["qq"] == QQ for r in slot.calls)
    with DB() as db:
        assert all(db.get(Ticket, tid).status == "pending" for tid in ids)


@pytest.mark.parametrize(
    "where, expected",
    [
        ("closed", "skipped"),
        ("account", "skipped"),
        ("lost", "uncertain"),
        ("rejected", "failed"),
        ("unknown", "uncertain"),
        ("verification", "uncertain"),
        ("verify_info", "uncertain"),
        ("flagged", "uncertain"),
        ("earlier", "uncertain"),
        ("outside", "uncertain"),
        ("unmatched", "uncertain"),
        ("overlap", "uncertain"),
        ("missing", "uncertain"),
        ("ack_only", "uncertain"),
        ("unavailable", "uncertain"),
        ("declined", "failed"),
    ],
)
def test_no_replay_or_follow_on_after_failure(admin, acct, slot, where, expected):
    ids = prepare(acct)
    if where == "closed":
        slot.rule = where
    else:
        slot.result = where
    with connected(admin, acct) as ws, ThreadPoolExecutor() as pool:
        future = pool.submit(submit, admin, acct, ids)
        answer(
            ws, FIRST, login="" if slot.rule != "ready" else SECOND if where == "account" else QQ
        )
        items = ok(future.result(4))["items"]
        assert [r["state"] for r in items] == [expected, "skipped"]
        assert "private" not in str(items)
        if expected != "skipped":
            assert submit(admin, acct, ids).status_code == 409
    assert {r["target"] for r in slot.calls} == {FIRST}
    assert len([r for r in slot.calls if r["action"] == "apply"]) == int(expected != "skipped")
    with DB() as db:
        assert db.get(RequestAttempt, ids[1]) is None
        assert db.get(Ticket, ids[1]).subtype == "prepared"


@pytest.mark.parametrize("group", ["", GROUP])
def test_target_question_is_not_a_batch_failure(admin, acct, slot, group):
    ids = prepare(acct, group)
    slot.questions.add(FIRST)
    with connected(admin, acct) as ws, ThreadPoolExecutor() as pool:
        future = pool.submit(submit, admin, acct, ids)
        answer(ws, FIRST, group=group)
        answer(ws, SECOND, group=group)
        items = ok(future.result(4))["items"]
        assert [row["state"] for row in items] == ["skipped", "submitted"]
        assert items[0]["code"] == "friend_question" and "private" not in str(items)
        assert [r["target"] for r in slot.calls if r["action"] == "apply"] == [SECOND]
        with DB() as db:
            assert db.get(RequestAttempt, ids[0]) is None
            assert db.get(Ticket, ids[0]).subtype == "question"
        assert ok(admin.get(path(acct) + "?section=friends&status=question"))["total"] == 1
        assert ok(admin.get(path(acct) + "?section=friends&status=prepared"))["total"] == 0
        assert ok(admin.get("/api/requests/summary?aid=" + str(acct)))["question"] == 1
        slot.questions.clear()
        future = pool.submit(admin.post, path(acct) + f"{ids[0]}/friend-check")
        answer(ws, FIRST, group=group)
        assert ok(future.result(4))["rule"] == 1
        with DB() as db:
            assert db.get(Ticket, ids[0]).subtype == "prepared"
            assert db.get(RequestAttempt, ids[0]) is None


def test_question_does_not_mask_a_different_login(admin, acct, slot):
    ids = prepare(acct)
    slot.questions.add(FIRST)
    with connected(admin, acct) as ws, ThreadPoolExecutor() as pool:
        future = pool.submit(submit, admin, acct, ids)
        answer(ws, FIRST, login=SECOND)
        items = ok(future.result(4))["items"]
        assert items[0]["reason"] == friends.CHANGED and "已停止" in items[1]["reason"]
        assert len(slot.calls) == 1
        with DB() as db:
            assert db.get(Ticket, ids[0]).subtype == "prepared"


def test_other_binding_and_already_friends(admin, acct, slot):
    ids = prepare(acct)
    with connected(admin, acct) as ws, ThreadPoolExecutor() as pool:
        future = pool.submit(submit, admin, acct, ids)
        rpc(ws, "get_friend_list", [{"user_id": int(FIRST)}])
        assert "已是好友" in ok(future.result(4))["items"][0]["reason"]
        with DB.begin() as db:
            db.get(NapCatBinding, acct).endpoint = "other"
        assert ok(admin.get("/api/accounts"))[0]["friend_applications"] == "manual"
        assert submit(admin, acct, ids).status_code == 409
    assert not slot.calls


def test_receipt_correlates_original_attempt_without_resubmitting(admin, acct, slot):
    tid = prepare(acct)[0]
    url = path(acct) + f"{tid}/friend-receipt"
    with connected(admin, acct) as ws, ThreadPoolExecutor() as pool:
        assert admin.post(url).status_code == 409
        future = pool.submit(submit, admin, acct, [tid])
        answer(ws, FIRST)
        assert ok(future.result(4))["items"][0]["state"] == "submitted"
        with DB.begin() as db:
            db.get(Ticket, tid).result = "QQ 客户端已受理，等待好友名单核验。"
            since = db.get(RequestAttempt, tid).created
        for receipt, expected in [
            ("missing", "uncertain"),
            ("unavailable", "uncertain"),
            ("outgoing", "submitted"),
            ("missing", "submitted"),
            ("declined", "failed"),
        ]:
            slot.receipt = receipt
            future = pool.submit(admin.post, url)
            rpc(ws, "get_login_info", {"user_id": int(QQ)})
            result = ok(future.result(4))
            assert result["state"] == receipt and "private" not in str(result)
            assert slot.calls[-1]["target"] == FIRST and slot.calls[-1]["since"] == since
            with DB() as db:
                t = db.get(Ticket, tid)
                assert (t.status, t.subtype) == ("pending", expected)
                assert db.get(RequestAttempt, tid).outcome == "submitted"
            assert submit(admin, acct, [tid]).status_code == 409
        assert admin.post(url).status_code == 409
    assert [r["action"] for r in slot.calls].count("apply") == 1


@pytest.mark.parametrize("proof, expected", [("outgoing", "submitted"), ("missing", "uncertain")])
def test_delayed_qq_record_never_repeats_the_write(admin, acct, slot, monkeypatch, proof, expected):
    monkeypatch.setattr(friends, "RECEIPT_DELAYS", (0, 0))
    slot.result, slot.receipt = "ack_only", proof
    tid = prepare(acct)[0]
    with connected(admin, acct) as ws, ThreadPoolExecutor() as pool:
        future = pool.submit(submit, admin, acct, [tid])
        answer(ws, FIRST)
        for _ in range(1 if proof == "outgoing" else 2):
            rpc(ws, "get_login_info", {"user_id": int(QQ)})
        item = ok(future.result(4))["items"][0]
        assert item["state"] == expected
        if proof == "missing":
            assert item["reason"] == friends.RECEIPTS["missing"]
        assert submit(admin, acct, [tid]).status_code == 409
        assert [r["action"] for r in slot.calls].count("apply") == 1
        assert all(p["target"] == FIRST for p in slot.calls)


def test_channel_rejects_wrong_correlation_id():
    class Writer:
        closed = False

        def write(self, data):
            assert b"inspect" in data

        async def drain(self):
            link.pending.set_result({"id": "different"})

        def is_closing(self):
            return self.closed

        def close(self):
            self.closed = True

    link = friends.Channel(Writer())
    with pytest.raises(Problem):
        asyncio.run(link.rpc({"action": "inspect", "id": "expected"}))
    assert link.writer.closed


def test_receipt_previous_attempt_same_target_only_and_keeps_evidence(admin, acct, slot):
    old, other = prepare(acct)
    new = prepare(acct)[0]
    with DB.begin() as db:
        from app.db import now

        earlier = now() - 1200
        for tid, target, at in ((old, FIRST, earlier), (other, SECOND, earlier + 300)):
            db.get(Ticket, tid).status = "rejected"
            db.add(
                RequestAttempt(
                    ticket=tid,
                    account=acct,
                    kind="add_friend",
                    target=target,
                    actor="操作员",
                    created=at,
                    outcome="uncertain",
                )
            )
    url = path(acct) + f"{new}/friend-receipt"
    slot.result = "ack_only"
    with connected(admin, acct) as ws, ThreadPoolExecutor() as pool:
        future = pool.submit(submit, admin, acct, [new])
        answer(ws, FIRST)
        assert ok(future.result(4))["items"][0]["state"] == "uncertain"
        applied = slot.calls[-1]
        assert applied["action"] == "apply" and applied["previous"] == earlier
        for state, stored in [
            ("earlier", "earlier"),
            ("missing", "missing"),
            ("unavailable", "missing"),
            ("flagged", "flagged"),
            ("missing", "flagged"),
        ]:
            slot.receipt = state
            future = pool.submit(admin.post, url)
            rpc(ws, "get_login_info", {"user_id": int(QQ)})
            assert ok(future.result(4))["state"] == state
            read = slot.calls[-1]
            assert read["action"] == "receipt"
            assert (read["previous"], read["since"]) == (earlier, applied["since"])
            with DB() as db:
                row = db.get(Ticket, new)
                assert row.result == friends.RECEIPTS[stored] and row.subtype == "uncertain"
                assert db.get(RequestAttempt, new).outcome == "uncertain"
                assert db.get(Ticket, old).status == "rejected"
        assert sum(packet["action"] == "apply" for packet in slot.calls) == 1
