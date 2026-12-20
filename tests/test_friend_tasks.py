"""Paired test clients only. Nothing is sent over the public network."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import eventually, ok
from test_napcat_friends import FIRST, SECOND, answer, prepare, submit
from test_napcat_friends import slot as slot
from test_onebot import GROUP, connected, rpc

from app import friend_tasks, onebot
from app.core import contact
from app.db import DB, FriendTask, FriendTaskItem, RequestAttempt, Ticket, User
from app.main import recover


def url(aid):
    return f"/api/accounts/{aid}/friend-tasks"


def start(c, aid, ids, low=0, high=0, **kwargs):
    return c.post(url(aid), json=dict(ids=ids, minimum=low, maximum=high, confirmed=True) | kwargs)


def read(c, aid, task):
    return ok(c.get(url(aid) + f"/{task}"))


def wait(c, aid, task, state):
    def result():
        data = read(c, aid, task)
        return data if data["state"] == state else None

    return eventually(result)


def control(c, aid, task, action):
    return c.post(url(aid) + f"/{task}/{action}")


def test_single_question_does_not_stop_24(admin, acct, slot):
    numbers = [str(34100000 + i) for i in range(24)]
    with DB.begin() as db:
        rows = [
            Ticket(account=acct, kind="add_friend", subtype="prepared", qq=n, body="测试")
            for n in numbers
        ]
        db.add_all(rows)
        db.flush()
        ids = [t.id for t in rows]
    slot.questions.add(numbers[1])
    with connected(admin, acct) as ws:
        task = ok(start(admin, acct, ids))["id"]
        for n in numbers:
            answer(ws, n)
        d = wait(admin, acct, task, "done")
        assert d["counts"] == {"submitted": 23, "question": 1}
        assert d["items"][1]["state"] == "question"
        assert [r["target"] for r in slot.calls if r["action"] == "apply"] == numbers[:1] + numbers[
            2:
        ]
        assert "private" not in str(d) and "signature" not in str(d)
        assert start(admin, acct, ids).status_code == 409
        with DB() as db:
            assert not db.get(RequestAttempt, ids[1])
        assert ok(admin.post(f"/api/tickets/{ids[1]}/submitted"))["subtype"] == "submitted"
        assert ok(admin.get(url(acct)))["items"][0]["counts"] == d["counts"]


@pytest.mark.parametrize("low,high,value", [(60, 60, 60), (1, 60, 1), (1, 60, 60)])
def test_intervals_and_pause(admin, acct, slot, monkeypatch, low, high, value):
    ids = prepare(acct)
    clock = [1000000]
    monkeypatch.setattr(friend_tasks, "milliseconds", lambda: clock[0])
    choices = []

    def randint(a, b):
        choices.append((a, b))
        return value

    monkeypatch.setattr(friend_tasks, "random", type("R", (), {"randint": staticmethod(randint)}))
    with connected(admin, acct) as ws:
        tid = ok(start(admin, acct, ids, low, high))["id"]
        answer(ws, FIRST)
        eventually(lambda: read(admin, acct, tid)["next_at"] == clock[0] + 1000 * value)
        assert choices == [(low, high)]
        assert read(admin, acct, tid)["counts"] == {"waiting": 1, "submitted": 1}
        assert start(admin, acct, ids[1:]).status_code == 409
        assert submit(admin, acct, ids[1:]).status_code == 409
        assert admin.post(f"/api/tickets/{ids[1]}/submitted").status_code == 409
        assert (
            ok(admin.get(f"/api/accounts/{acct}/requests?section=friends&status=queued"))["total"]
            == 1
        )
        assert ok(admin.get(f"/api/requests/summary?aid={acct}"))["prepared"] == 0
        clock[0] += value * 1000 - 1
        assert friend_tasks.next_item(acct) is None
        assert ok(control(admin, acct, tid, "pause"))["state"] == "paused"
        clock[0] += 1
        assert friend_tasks.next_item(acct) is None
        assert ok(control(admin, acct, tid, "resume"))["state"] == "active"
        answer(ws, SECOND)
        assert wait(admin, acct, tid, "done")["counts"] == {"submitted": 2}
        assert control(admin, acct, tid, "resume").status_code == 409
        assert len(choices) == 1


def test_cancel_during_inspection_releases_drafts(admin, acct, slot):
    ids = prepare(acct)
    with connected(admin, acct) as ws:
        tid = ok(start(admin, acct, ids, 60, 60))["id"]
        rpc(ws, "get_friend_list", [])
        assert ok(control(admin, acct, tid, "cancel"))["state"] == "cancelled"
        rpc(ws, "get_stranger_info", {"user_id": int(FIRST), "nickname": "本地"})
        from conftest import QQ

        rpc(ws, "get_login_info", {"user_id": int(QQ)})
        eventually(lambda: read(admin, acct, tid)["counts"] == {"skipped": 2})
        assert not any(r["action"] == "apply" for r in slot.calls)
        assert ok(admin.get(f"/api/requests/summary?aid={acct}"))["prepared"] == 2
        assert control(admin, acct, tid, "resume").status_code == 409


@pytest.mark.parametrize("outcome", ["verification", "lost", "rejected", "flagged", "verify_info"])
def test_account_warning_or_uncertain_result_stops_following_work(admin, acct, slot, outcome):
    ids = prepare(acct)
    slot.result = outcome
    with connected(admin, acct) as ws:
        tid = ok(start(admin, acct, ids))["id"]
        answer(ws, FIRST)
        assert wait(admin, acct, tid, "stopped")["items"][1]["state"] == "skipped"
        assert not any(r["target"] == SECOND for r in slot.calls)
        with DB() as db:
            assert not db.get(RequestAttempt, ids[1])


def test_recover_unfinished_task_is_paused(admin, acct, slot):
    ids = prepare(acct)
    with connected(admin, acct) as ws:
        task = ok(start(admin, acct, ids, 60, 60))["id"]
        answer(ws, FIRST)
        eventually(lambda: read(admin, acct, task)["next_at"])
    recover()
    data = read(admin, acct, task)
    assert data["state"] == "paused"
    assert data["counts"] == {"submitted": 1, "waiting": 1}
    assert not friend_tasks.next_item(acct)
    assert ok(control(admin, acct, task, "cancel"))["state"] == "cancelled"
    assert ok(admin.get(f"/api/requests/summary?aid={acct}"))["prepared"] == 1


def test_actor_revocation_and_invalid_inputs(admin, acct, slot):
    ids = prepare(acct)
    with connected(admin, acct) as ws:
        for low, high in [(0, 1), (61, 60), (-1, 4), (1, 86401), (True, 1)]:
            assert start(admin, acct, ids, low, high).status_code == 422
        assert start(admin, acct, ids, confirmed=False).status_code == 422
        assert start(admin, acct, ids + ids).status_code == 422
        assert start(admin, acct, [ids[0], 111111]).status_code == 409
        assert not slot.calls
        tid = ok(start(admin, acct, ids, 60, 60))["id"]
        answer(ws, FIRST)
        eventually(lambda: read(admin, acct, tid)["next_at"])
        ok(control(admin, acct, tid, "pause"))
        with DB.begin() as db:
            db.get(User, 1).role = "viewer"
        assert control(admin, acct, tid, "resume").status_code == 403
        assert admin.get(url(acct)).status_code == 403


def test_group_member_filters_and_selection_across_pages(admin, acct, slot):
    with DB.begin() as db:
        contact(db, acct, "group", GROUP, True).listed = True

    def member(i, level=12, role="member"):
        return dict(
            group_id=int(GROUP),
            user_id=35200000 + i,
            role=role,
            level="99",
            qq_level=level,
            nickname="本地",
        )

    roster = [
        member(0, 10, "admin"),
        member(1, 11, "owner"),
        member(2, 9),
        member(3, None),
        member(4, "10"),
    ] + [member(i) for i in range(5, 115)]
    prepare_url = f"/api/accounts/{acct}/requests/prepare"
    data = dict(
        kind="add_friend",
        group=GROUP,
        numbers=[str(m["user_id"]) for m in roster],
        min_qq_level=10,
        exclude_managers=True,
        preview=False,
    )
    assert onebot.qq_level({"level": "55"}) is None
    for invalid in ["-1", True, 0, 1.5, "NaN"]:
        assert onebot.qq_level({"qq_level": invalid}) is None
    with connected(admin, acct) as ws, ThreadPoolExecutor() as pool:
        f = pool.submit(admin.get, f"/api/accounts/{acct}/groups/{GROUP}/members")
        rpc(ws, "get_group_member_list", roster)
        records = ok(f.result(4))
        assert [r["qq_level"] for r in records[:5]] == [10, 11, 9, None, 10]
        f = pool.submit(admin.post, prepare_url, json=data)
        rpc(ws, "get_group_member_list", roster)
        prepared = ok(f.result(4))
        assert prepared["count"] == 111
        ids = [t["id"] for t in prepared["items"] if "id" in t]
        task = ok(start(admin, acct, ids[:2]))["id"]
        rpc(ws, "get_group_member_info", member(4, 11, "admin"))
        rpc(ws, "get_group_member_info", member(5, 8))
        assert wait(admin, acct, task, "done")["counts"] == {"skipped": 2}
        assert not slot.calls
        assert ok(admin.get(f"/api/requests/summary?aid={acct}"))["prepared"] == 111
        large = ok(start(admin, acct, ids, 60, 60))["id"]
        req = ws.receive_json()
        assert req["action"] == "get_group_member_info"
        ok(control(admin, acct, large, "cancel"))
        ws.send_json(dict(echo=req["echo"], status="ok", retcode=0, data=member(4, 8)))
        eventually(lambda: read(admin, acct, large)["counts"] == {"skipped": 111})
        assert read(admin, acct, large)["total"] == 111
        assert not slot.calls


def test_multiple_lists_share_one_account_slot(admin, acct, slot, monkeypatch):
    ids = prepare(acct)
    now = [1000000]
    monkeypatch.setattr(friend_tasks, "milliseconds", lambda: now[0])
    with DB.begin() as db:
        third = Ticket(
            kind="add_friend", account=acct, qq="35040000", subtype="prepared", body="你好"
        )
        db.add(third)
    with connected(admin, acct) as ws:
        first = ok(start(admin, acct, ids, 60, 60))["id"]
        answer(ws, FIRST)
        eventually(lambda: read(admin, acct, first)["next_at"])
        later = ok(start(admin, acct, [third.id]))["id"]
        assert read(admin, acct, later)["waiting_turn"]
        assert friend_tasks.next_item(acct) is None
        assert len(slot.calls) == 2
        # A failed application stops its own queue and pauses other active lists.
        slot.result = "verification"
        now[0] += 60000
        answer(ws, SECOND)
        assert wait(admin, acct, first, "stopped")["counts"]["submitted"] == 1
        assert wait(admin, acct, later, "paused")["counts"] == {"waiting": 1}
        assert not any(r["target"] == third.qq for r in slot.calls)


def test_recover_inflight_is_not_replayed_or_counted_as_sent(admin, acct, slot):
    ids = prepare(acct)
    with DB.begin() as db:
        task = FriendTask(
            account=acct,
            author=1,
            actor="admin",
            qq="12345678",
            protocol="napcat",
            minimum=1,
            maximum=60,
        )
        db.add(task)
        db.flush()
        for n, tid in enumerate(ids):
            t = db.get(Ticket, tid)
            db.add(
                FriendTaskItem(
                    task=task.id,
                    ticket=tid,
                    signature=friend_tasks.signature(t),
                    state="waiting" if n else "running",
                )
            )
        db.get(Ticket, ids[0]).subtype = "sending"
        db.add(
            RequestAttempt(
                ticket=ids[0], account=acct, kind="add_friend", target=FIRST, actor="admin"
            )
        )
    recover()
    result = read(admin, acct, task.id)
    assert result["state"] == "stopped"
    assert result["counts"] == {"uncertain": 1, "skipped": 1}
    assert control(admin, acct, task.id, "resume").status_code == 409
    assert ok(admin.get(f"/api/requests/summary?aid={acct}"))["prepared"] == 1
    assert not slot.calls


def test_changed_greeting_aborts_confirmed_queue(admin, acct, slot):
    ids = prepare(acct)
    with connected(admin, acct) as ws:
        tid = ok(start(admin, acct, ids, 60, 60))["id"]
        answer(ws, FIRST)
        eventually(lambda: read(admin, acct, tid)["next_at"])
        ok(control(admin, acct, tid, "pause"))
        with DB.begin() as db:
            db.get(Ticket, ids[1]).body = "另一个内容"
            db.get(FriendTask, tid).next_at = 0
        ok(control(admin, acct, tid, "resume"))
        assert wait(admin, acct, tid, "stopped")["detail"] == friend_tasks.CHANGED
        assert not any(r["target"] == SECOND for r in slot.calls)


def test_lookup_missing_member_level_and_recheck_at_dispatch(admin, acct, slot, monkeypatch):
    with DB.begin() as db:
        contact(db, acct, "group", GROUP, True).listed = True
    base = f"/api/accounts/{acct}/groups/{GROUP}"
    lookup = base + "/member-levels"
    member = dict(
        group_id=int(GROUP),
        user_id=int(FIRST),
        role="member",
        level="90",
        qq_level=0,
        nickname="群友",
    )
    other = {**member, "user_id": int(SECOND)}
    profile = dict(user_id=int(FIRST), qqLevel=10, nickname="private", city="private")
    numbers = [FIRST, SECOND]
    data = dict(
        kind="add_friend",
        group=GROUP,
        numbers=numbers,
        min_qq_level=10,
        exclude_managers=True,
        preview=False,
    )
    with connected(admin, acct) as ws, ThreadPoolExecutor() as pool:
        assert admin.post(lookup, json={"numbers": numbers}).status_code == 409
        f = pool.submit(admin.get, base + "/members")
        rpc(ws, "get_group_member_list", [member, other])
        assert not any(m["qq_level"] for m in ok(f.result(4)))
        assert admin.post(lookup, json={"numbers": [FIRST, FIRST]}).status_code == 422
        assert admin.post(lookup, json={"numbers": ["99911223"]}).status_code == 409
        assert admin.post(lookup, json={"numbers": numbers * 5}).status_code == 422
        f = pool.submit(admin.post, lookup, json={"numbers": numbers})
        rpc(ws, "get_group_member_info", member)
        assert rpc(ws, "get_stranger_info", profile)["user_id"] == int(FIRST)
        rpc(ws, "get_group_member_info", {**other, "qq_level": 9})
        result = ok(f.result(4))
        assert result == [dict(user_id=FIRST, qq_level=10), dict(user_id=SECOND, qq_level=9)]
        assert ok(admin.post(lookup, json={"numbers": numbers})) == result
        f = pool.submit(admin.post, f"/api/accounts/{acct}/requests/prepare", json=data)
        rpc(ws, "get_group_member_list", [member, other])
        saved = ok(f.result(4))
        assert saved["count"] == 1 and "低于" in saved["items"][1]["reason"]
        assert not slot.calls
        tid = ok(start(admin, acct, [saved["items"][0]["id"]]))["id"]
        rpc(ws, "get_group_member_info", member)
        check = rpc(ws, "get_stranger_info", {**profile, "qqLevel": 8})
        assert check["no_cache"] is True
        assert wait(admin, acct, tid, "done")["counts"] == {"skipped": 1}
        assert not slot.calls
        future = onebot.perf_counter() + 1801
        monkeypatch.setattr(onebot, "perf_counter", lambda: future)
        assert admin.post(lookup, json={"numbers": [SECOND]}).status_code == 409


def test_level_lookup_checks_identity_and_rejects_other_users(admin, acct, slot):
    with DB.begin() as db:
        contact(db, acct, "group", GROUP, True).listed = True
        contact(db, acct, "user", SECOND, True).consent = "blocked"
    base = f"/api/accounts/{acct}/groups/{GROUP}"
    lookup = base + "/member-levels"
    member = dict(group_id=int(GROUP), user_id=int(FIRST), role="member", level="88")
    with connected(admin, acct) as ws, ThreadPoolExecutor() as pool:
        f = pool.submit(admin.get, base + "/members")
        rpc(ws, "get_group_member_list", [member, {**member, "user_id": int(SECOND)}])
        assert not any(m["qq_level"] for m in ok(f.result(4)))
        assert admin.post(lookup, json={"numbers": [SECOND]}).status_code == 409
        f = pool.submit(admin.post, lookup, json={"numbers": [FIRST]})
        rpc(ws, "get_group_member_info", member)
        rpc(ws, "get_stranger_info", dict(user_id=int(SECOND), qqLevel=70))
        response = f.result(4)
        assert response.status_code >= 400 and "身份不匹配" in response.text
        assert not onebot.levels_for(onebot.links[acct], GROUP)[FIRST]
        assert not slot.calls
