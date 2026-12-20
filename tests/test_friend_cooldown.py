"""Real scheduler and simulated QQ. No application leaves the test client."""

from types import SimpleNamespace

import pytest
from conftest import QQ, eventually, ok
from sqlalchemy import create_engine, text
from test_friend_tasks import control, read, start, url, wait
from test_napcat_friends import answer, submit
from test_napcat_friends import slot as slot
from test_onebot import connected

from app import db as schema
from app import friend_cooldown as cooldown
from app import friend_tasks, napcat_friends
from app.db import DB, FriendTask, FriendTaskItem, RequestAttempt, Ticket, now
from app.main import recover


@pytest.fixture()
def clock(monkeypatch):
    timer = SimpleNamespace(value=now() * 1000 + 100)
    monkeypatch.setattr(cooldown, "milliseconds", lambda: timer.value)
    return timer


def drafts(acct, count=5):
    with DB.begin() as db:
        rows = [
            Ticket(
                account=acct,
                kind="add_friend",
                qq=str(71000000 + i),
                subtype="prepared",
                body="测试",
            )
            for i in range(count)
        ]
        db.add_all(rows)
        db.flush()
        return [r.id for r in rows], [r.qq for r in rows]


def replies(slot, *responses):
    original = slot.rpc
    queue = iter(responses)

    async def rpc(data):
        result = await original(data)
        if data["action"] == "apply":
            return next(queue, result)
        return result

    slot.rpc = rpc


def sent(slot):
    return [r["target"] for r in slot.calls if r["action"] == "apply"]


def rejected(code=170):
    return {"state": "rejected", "code": code}


def hit(c, aid, task, n):
    def result():
        t = read(c, aid, task)
        return t if t["hits_170"] == n and not t["counts"].get("running") else None

    return eventually(result)


def test_third_170_requires_manual_retry_even_after_expiry(admin, acct, slot, clock):
    ids, numbers = drafts(acct)
    replies(slot, rejected(), {"state": "submitted"}, rejected(), rejected())
    with connected(admin, acct) as ws:
        tid = ok(start(admin, acct, ids))["id"]
        for n, idx in enumerate((0, 2, 3), 1):
            if idx == 2:
                answer(ws, numbers[1])
            answer(ws, numbers[idx])
            task = hit(admin, acct, tid, n)
            end = clock.value + 7200000
            assert task["next_at"] == task["cooldown_until"] == end
            assert task["state"] == ("active" if n < 3 else "paused")
            assert task["manual_retry"] is (n == 3)
            assert task["counts"]["failed"] == n
            assert task["items"][idx]["state"] == "failed"
            assert task["counts"]["waiting"] == 4 - idx
            assert sent(slot) == numbers[: idx + 1]
            summary = ok(admin.get("/api/requests/summary?aid=" + str(acct)))
            assert summary["friend_wait"]["until"] == end
            assert summary["friend_wait"]["manual"] == (tid if n == 3 else None)
            assert control(admin, acct, tid, "resume").status_code == 409
            clock.value = end - 1
            assert friend_tasks.next_item(acct) is None
            clock.value = end
        # Even a restart and a normal resume cannot rearm a third rejection.
        clock.value += 7200000
        assert friend_tasks.next_item(acct) is None
        assert control(admin, acct, tid, "resume").status_code == 409
    recover()
    assert read(admin, acct, tid)["manual_retry"]
    with connected(admin, acct) as ws:
        assert ok(control(admin, acct, tid, "retry"))["state"] == "active"
        answer(ws, numbers[4])
        task = wait(admin, acct, tid, "done")
        assert task["hits_170"] == 0
        assert task["counts"] == {"submitted": 2, "failed": 3}
        assert sent(slot) == numbers
        assert control(admin, acct, tid, "retry").status_code == 409


def test_cooldown_survives_restart_and_preserves_interval(admin, acct, slot, clock):
    ids, numbers = drafts(acct, 3)
    replies(slot, rejected())
    with connected(admin, acct) as ws:
        tid = ok(start(admin, acct, ids, 1, 180))["id"]
        answer(ws, numbers[0])
        end = hit(admin, acct, tid, 1)["next_at"]
    recover()
    assert read(admin, acct, tid)["state"] == "active"
    with connected(admin, acct) as ws:
        assert ok(control(admin, acct, tid, "pause"))["state"] == "paused"
        clock.value = end - 1
        assert ok(control(admin, acct, tid, "resume"))["state"] == "active"
        assert friend_tasks.next_item(acct) is None
        clock.value = end
        answer(ws, numbers[1])
        eventually(lambda: read(admin, acct, tid)["counts"].get("submitted") == 1)
        next_at = read(admin, acct, tid)["next_at"]
        assert 1000 <= next_at - clock.value <= 180000
        clock.value = next_at
        answer(ws, numbers[2])
        assert wait(admin, acct, tid, "done")["counts"] == {"failed": 1, "submitted": 2}
        assert sent(slot) == numbers


def test_cancel_option_releases_remaining_and_respects_account_wait(admin, acct, slot, clock):
    ids, numbers = drafts(acct, 4)
    replies(slot, rejected())
    with connected(admin, acct) as ws:
        assert start(admin, acct, ids, on_170="invalid").status_code == 422
        tid = ok(start(admin, acct, ids[:2], on_170="cancel"))["id"]
        answer(ws, numbers[0])
        task = wait(admin, acct, tid, "cancelled")
        assert task["counts"] == {"failed": 1, "skipped": 1}
        assert "自动取消" in task["detail"]
        assert control(admin, acct, tid, "retry").status_code == 409
        assert ok(admin.get(url(acct)))["items"][0]["on_170"] == "cancel"
        result = ok(submit(admin, acct, [ids[1]]))
        assert result["items"][0]["state"] == "skipped"
        assert "170" in result["items"][0]["reason"]
        other = ok(start(admin, acct, ids[2:]))["id"]
        assert read(admin, acct, other)["next_at"] == clock.value + 7200000
        assert not friend_tasks.next_item(acct)
        assert sent(slot) == numbers[:1]
        with DB() as db:
            assert db.get(RequestAttempt, ids[0]).outcome == "failed"
            assert not db.get(RequestAttempt, ids[1]) and not db.get(RequestAttempt, ids[2])
        ok(control(admin, acct, other, "cancel"))


@pytest.mark.parametrize(
    "frame",
    [
        rejected(17),
        rejected("170"),
        rejected(170.0),
        {"state": "verification", "code": 170},
        {"state": "flagged", "code": 170},
        {"state": "changed", "code": 170},
    ],
)
def test_only_typed_170_after_write_can_wait(admin, acct, slot, frame):
    ids, numbers = drafts(acct, 2)
    replies(slot, frame)
    with connected(admin, acct) as ws:
        task = ok(start(admin, acct, ids))["id"]
        answer(ws, numbers[0])
        t = wait(admin, acct, task, "stopped")
        assert t["hits_170"] == t["cooldown_until"] == 0
        assert "restore_count" not in t
        assert sent(slot) == numbers[:1]


def test_last_row_never_replays(admin, acct, slot, clock):
    ids, numbers = drafts(acct, 1)
    replies(slot, rejected())
    with connected(admin, acct) as ws:
        task = ok(start(admin, acct, ids))["id"]
        answer(ws, numbers[0])
        t = wait(admin, acct, task, "done")
        assert t["counts"] == {"failed": 1}
        assert t["next_at"] == 0
        clock.value += 7200000
        assert not friend_tasks.next_item(acct)
        assert sent(slot) == numbers
        assert start(admin, acct, ids).status_code == 409


def old_release(acct, ids, clock, *, interrupted=False):
    with DB.begin() as db:
        start_s = clock.value // 1000
        task = FriendTask(
            account=acct,
            author=1,
            actor="admin",
            qq=QQ,
            protocol="napcat",
            minimum=1,
            maximum=180,
            created=start_s - 200,
            state="active" if interrupted else "stopped",
            detail="" if interrupted else napcat_friends.notice(rejected()),
        )
        db.add(task)
        db.flush()
        for i, tid in enumerate(ids):
            t = db.get(Ticket, tid)
            row = FriendTaskItem(task=task.id, ticket=tid, signature=friend_tasks.signature(t))
            if i == 0:
                row.state = "running" if interrupted else "failed"
                row.reason = task.detail
                t.subtype, t.result = "failed", napcat_friends.notice(rejected())
                a = RequestAttempt(
                    ticket=tid,
                    account=acct,
                    kind=t.kind,
                    target=t.qq,
                    actor="admin",
                    created=start_s - 120,
                    outcome="failed",
                )
                db.add(a)
                if interrupted:
                    cooldown.record(db, a, a.created * 1000)
            elif interrupted:
                row.state = "waiting"
            else:
                row.state, row.reason = "skipped", "本批已停止，未提交"
            db.add(row)
        db.flush()
        return task.id


def restore(admin, acct, task, count=2, confirmed=True):
    return admin.post(
        url(acct) + f"/{task}/restore-170", json={"confirmed": confirmed, "remaining": count}
    )


def test_legacy_rearm_requires_original_evidence_and_explicit_confirmation(
    admin, acct, slot, clock
):
    ids, numbers = drafts(acct, 3)
    tid = old_release(acct, ids, clock)
    recover()
    before = read(admin, acct, tid)
    assert before["state"] == "stopped" and before["restore_count"] == 2
    end = (clock.value // 1000 - 120) * 1000 + 7200000
    assert before["restore_until"] == end
    with connected(admin, acct) as ws:
        assert restore(admin, acct, tid, confirmed=False).status_code == 422
        assert restore(admin, acct, tid, count=3).status_code == 409
        response = ok(restore(admin, acct, tid))
        assert response == {"state": "active", "next_at": end, "remaining": 2}
        assert restore(admin, acct, tid).status_code == 409
        data = read(admin, acct, tid)
        assert data["hits_170"] == 1 and data["next_at"] == end
        assert data["counts"] == {"failed": 1, "waiting": 2}
        assert sent(slot) == []
        assert not friend_tasks.next_item(acct)
        clock.value = end
        answer(ws, numbers[1])
        eventually(lambda: read(admin, acct, tid)["counts"].get("submitted"))
        assert sent(slot) == numbers[1:2]
        ok(control(admin, acct, tid, "cancel"))


@pytest.mark.parametrize(
    "case", ["signature", "new_attempt", "target", "foreign", "stale", "non170", "consent"]
)
def test_legacy_no_revival_on_change(admin, acct, slot, clock, case):
    ids, numbers = drafts(acct, 3)
    tid = old_release(acct, ids, clock)
    with DB.begin() as db:
        if case == "signature":
            db.get(Ticket, ids[-1]).body = "已修改"
        if case == "new_attempt":
            db.add(
                RequestAttempt(
                    ticket=ids[-1],
                    account=acct,
                    kind="add_friend",
                    target=numbers[-1],
                    actor="admin",
                    outcome="submitted",
                )
            )
        if case == "target":
            db.get(RequestAttempt, ids[0]).target = numbers[1]
        if case == "foreign":
            db.get(FriendTask, tid).actor = "其他创建人"
        if case == "stale":
            db.get(Ticket, ids[1]).status = "approved"
        if case == "non170":
            db.get(Ticket, ids[0]).result = "含有 170 的其他记录"
        if case == "consent":
            from app.db import Contact

            db.add(Contact(account=acct, kind="user", qq=numbers[1], consent="blocked"))
    with connected(admin, acct):
        assert restore(admin, acct, tid).status_code == 409
        assert read(admin, acct, tid)["counts"] == {"failed": 1, "skipped": 2}
        with DB() as db:
            assert db.get(RequestAttempt, ids[0]).cooldown_until == 0
        assert not slot.calls


def test_recover_between_170_receipt_and_task_commit(admin, acct, clock):
    ids, _ = drafts(acct, 3)
    tid = old_release(acct, ids, clock, interrupted=True)
    recover()
    recover()
    t = read(admin, acct, tid)
    assert t["state"] == "active" and t["hits_170"] == 1
    assert t["counts"] == {"failed": 1, "waiting": 2}
    assert not friend_tasks.next_item(acct)
    assert ok(control(admin, acct, tid, "cancel"))["state"] == "cancelled"
    assert ok(admin.get("/api/requests/summary?aid=" + str(acct)))["prepared"] == 2


def test_upgrade_keeps_old_rows_and_rollback_inserts_work(monkeypatch):
    # The old writer omits every new column, including after rollback.
    engine = create_engine("sqlite://")
    monkeypatch.setattr(schema, "engine", engine)
    try:
        with engine.begin() as conn:
            conn.execute(text("create table friend_tasks (id integer primary key, state text)"))
            conn.execute(
                text("create table request_attempts (ticket integer primary key, outcome text)")
            )
            conn.execute(text("insert into friend_tasks values (1, 'stopped')"))
            conn.execute(text("insert into request_attempts values (1, 'failed')"))
        schema.initialize_schema()
        with engine.begin() as conn:
            conn.execute(text("insert into friend_tasks (id, state) values (2, 'paused')"))
            conn.execute(
                text("insert into request_attempts (ticket, outcome) values (2, 'submitted')")
            )
            conn.execute(text("update friend_tasks set hits_170=3 where id=2"))
            conn.execute(
                text("update request_attempts set cooldown_until=1900000000000 where ticket=2")
            )
        schema.initialize_schema()
        with engine.begin() as conn:
            assert conn.execute(
                text("select state, on_170, hits_170 from friend_tasks order by id")
            ).all() == [("stopped", "wait", 0), ("paused", "wait", 3)]
            assert conn.execute(
                text("select outcome,cooldown_until from request_attempts order by ticket")
            ).all() == [("failed", 0), ("submitted", 1900000000000)]
    finally:
        engine.dispose()


def test_third_hit_stops_sibling_and_early_manual_retry_honors_deadline(admin, acct, slot, clock):
    ids, numbers = drafts(acct, 6)
    replies(slot, rejected(), rejected(), rejected())
    with connected(admin, acct) as ws:
        tid = ok(start(admin, acct, ids[:4]))["id"]
        answer(ws, numbers[0])
        end = hit(admin, acct, tid, 1)["next_at"]
        sibling = ok(start(admin, acct, [ids[4]]))["id"]
        assert read(admin, acct, sibling)["waiting_turn"]
        for n in (2, 3):
            clock.value = end
            answer(ws, numbers[n - 1])
            end = hit(admin, acct, tid, n)["next_at"]
        assert read(admin, acct, sibling)["state"] == "paused"
        assert start(admin, acct, [ids[5]]).status_code == 409
        assert control(admin, acct, sibling, "resume").status_code == 409
        assert control(admin, acct, sibling, "retry").status_code == 409
        assert control(admin, acct, tid, "resume").status_code == 409
        assert ok(control(admin, acct, tid, "retry"))["state"] == "active"
        assert read(admin, acct, tid)["next_at"] == end
        assert control(admin, acct, tid, "retry").status_code == 409
        clock.value = end - 1
        assert not friend_tasks.next_item(acct)
        assert sent(slot) == numbers[:3]
        clock.value = end
        answer(ws, numbers[3])
        assert wait(admin, acct, tid, "done")["hits_170"] == 0
        assert read(admin, acct, sibling)["state"] == "paused"
        assert not friend_tasks.next_item(acct)
        assert sent(slot) == numbers[:4]


def test_expired_wait_offline_preserves_every_unsent_record(admin, acct, slot, clock):
    ids, numbers = drafts(acct, 3)
    replies(slot, rejected())
    with connected(admin, acct) as ws:
        tid = ok(start(admin, acct, ids))["id"]
        answer(ws, numbers[0])
        end = hit(admin, acct, tid, 1)["next_at"]
    clock.value = end
    assert not friend_tasks.next_item(acct)
    paused = wait(admin, acct, tid, "paused")
    assert paused["counts"] == {"failed": 1, "waiting": 2}
    assert not paused["manual_retry"]
    assert "手动继续" in paused["detail"]
    assert sent(slot) == numbers[:1]


def test_last_row_third_hit_never_advances_to_another_list(admin, acct, slot, clock):
    ids, numbers = drafts(acct, 4)
    replies(slot, rejected(), rejected(), rejected())
    with connected(admin, acct) as ws:
        tid = ok(start(admin, acct, ids[:3]))["id"]
        answer(ws, numbers[0])
        end = hit(admin, acct, tid, 1)["next_at"]
        sibling = ok(start(admin, acct, ids[3:]))["id"]
        clock.value = end
        answer(ws, numbers[1])
        clock.value = hit(admin, acct, tid, 2)["next_at"]
        answer(ws, numbers[2])
        done = wait(admin, acct, tid, "done")
        assert done["hits_170"] == 3
        assert done["counts"] == {"failed": 3}
        clock.value = done["cooldown_until"] + 1
        assert not friend_tasks.next_item(acct)
        assert read(admin, acct, sibling)["state"] == "paused"
        assert sent(slot) == numbers[:3]
