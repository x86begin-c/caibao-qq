"""Group-level read failures are not friend application attempts."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import QQ, eventually, ok
from sqlalchemy import select
from test_friend_cooldown import clock as clock
from test_friend_cooldown import drafts, old_release, sent
from test_friend_tasks import control, read, start, url, wait
from test_napcat_friends import slot as slot
from test_onebot import GROUP, connected, rpc

from app import friend_tasks, onebot
from app.core import contact
from app.db import DB, FriendTask, FriendTaskItem, MemberRequirement, RequestAttempt, Ticket


def group_drafts(acct, n=4):
    ids, numbers = drafts(acct, n)
    with DB.begin() as db:
        contact(db, acct, "group", GROUP, True).listed = True
        for tid in ids:
            t = db.get(Ticket, tid)
            t.group = GROUP
            db.add(MemberRequirement(ticket=tid, exclude_managers=True, min_qq_level=20))
    return ids, numbers


def member(ws, number, role="member", level=0):
    info = dict(group_id=int(GROUP), user_id=int(number), role=role, level="98", qq_level=level)
    params = rpc(ws, "get_group_member_info", info)
    assert params["group_id"] == int(GROUP) and params["user_id"] == int(number)
    assert params["no_cache"] is True


def profile_failure(ws, number, *, fresh=True):
    member(ws, number)
    params = rpc(ws, "get_stranger_info", code=1200)
    assert params == dict(user_id=int(number), no_cache=fresh)
    rpc(ws, "get_login_info", {"user_id": int(QQ)})
    rpc(ws, "get_status", {"online": True, "good": True})


def accept(ws):
    rpc(ws, "get_friend_list", [])
    rpc(ws, "get_login_info", {"user_id": int(QQ)})


def test_unavailable_profile_skips_only_that_person_without_using_group_rank(admin, acct, slot):
    ids, numbers = group_drafts(acct, 5)
    with connected(admin, acct) as ws:
        task = ok(start(admin, acct, ids))["id"]
        profile_failure(ws, numbers[0])
        member(ws, numbers[1], "admin", 80)
        member(ws, numbers[2], level=19)
        member(ws, numbers[3])
        rpc(ws, "get_stranger_info", {"user_id": int(numbers[3]), "qqLevel": 20})
        accept(ws)
        member(ws, numbers[4], level=25)
        accept(ws)
        data = wait(admin, acct, task, "done")
        assert data["counts"] == {"skipped": 3, "submitted": 2}
        assert "1200" in data["items"][0]["reason"]
        assert "管理员" in data["items"][1]["reason"]
        assert "低于 20" in data["items"][2]["reason"]
        assert not data["hits_170"] and not data["cooldown_until"]
        assert sent(slot) == numbers[3:]
    with DB() as db:
        assert all(not db.get(RequestAttempt, tid) for tid in ids[:3])


def test_repeated_unavailable_profiles_pause_without_losing_queue(admin, acct, slot):
    ids, numbers = group_drafts(acct)
    with connected(admin, acct) as ws:
        tid = ok(start(admin, acct, ids))["id"]
        for q in numbers[:3]:
            profile_failure(ws, q)
        data = wait(admin, acct, tid, "paused")
        assert data["counts"] == {"waiting": 1, "skipped": 3}
        assert "1200" in data["detail"] and not data["manual_retry"]
        assert not data["hits_170"] and not sent(slot)
        assert not friend_tasks.next_item(acct)
        ok(control(admin, acct, tid, "resume"))
        member(ws, numbers[-1], level=20)
        accept(ws)
        assert wait(admin, acct, tid, "done")["counts"] == {"submitted": 1, "skipped": 3}
        assert sent(slot) == numbers[3:]


@pytest.mark.parametrize(
    "case",
    [
        "wrong_qq",
        "offline",
        "different_code",
        "direct",
        "member",
        "risk",
        "untyped",
        "wrong_status",
        "unexpected_data",
    ],
)
def test_1200_is_not_a_general_permission_to_continue(admin, acct, slot, case):
    ids, numbers = (drafts if case == "direct" else group_drafts)(acct, 2)
    with connected(admin, acct) as ws:
        tid = ok(start(admin, acct, ids))["id"]
        if case == "member":
            rpc(ws, "get_group_member_info", code=1200)
        elif case == "direct":
            rpc(ws, "get_friend_list", [])
            rpc(ws, "get_stranger_info", code=1200)
        else:
            member(ws, numbers[0])
            if case == "risk":
                req = ws.receive_json()
                assert req["action"] == "get_stranger_info"
                ws.send_json(
                    {
                        "echo": req["echo"],
                        "status": "failed",
                        "retcode": 1200,
                        "wording": "账号需要安全验证 private",
                    }
                )
            elif case == "wrong_status":
                req = ws.receive_json()
                assert req["action"] == "get_stranger_info"
                ws.send_json({"echo": req["echo"], "status": "ok", "retcode": 1200})
            elif case == "unexpected_data":
                rpc(ws, "get_stranger_info", {"message": "private"}, code=1200)
            elif case == "different_code":
                rpc(ws, "get_stranger_info", code=1201)
            elif case == "untyped":
                rpc(ws, "get_stranger_info", code="1200")
            else:
                rpc(ws, "get_stranger_info", code=1200)
                rpc(
                    ws,
                    "get_login_info",
                    {"user_id": int(numbers[-1] if case == "wrong_qq" else QQ)},
                )
                if case == "offline":
                    rpc(ws, "get_status", {"online": False})
        t = wait(admin, acct, tid, "stopped")
        assert t["counts"] == {"skipped": 2} and not slot.calls
        assert "private" not in t["detail"] and not t.get("restore_level")
        assert not t["hits_170"] and not t["cooldown_until"]


def test_level_preview_keeps_other_verified_members(admin, acct, slot):
    _, numbers = group_drafts(acct, 2)
    base = f"/api/accounts/{acct}/groups/{GROUP}"
    # Only available members may be queried. These are synthetic roster-only rows.
    numbers = [str(int(q) + 500) for q in numbers]
    roster = [dict(group_id=int(GROUP), user_id=int(q), role="member", level="90") for q in numbers]
    with connected(admin, acct) as ws, ThreadPoolExecutor() as pool:
        f = pool.submit(admin.get, base + "/members")
        rpc(ws, "get_group_member_list", roster)
        assert len(ok(f.result(4))) == 2
        f = pool.submit(admin.post, base + "/member-levels", json={"numbers": numbers})
        profile_failure(ws, numbers[0], fresh=False)
        member(ws, numbers[1], level=30)
        assert ok(f.result(4)) == [
            dict(user_id=numbers[0], qq_level=None),
            dict(user_id=numbers[1], qq_level=30),
        ]
        assert not slot.calls


def old_level_stop(acct, clock):
    ids, numbers = group_drafts(acct)
    tid = old_release(acct, ids, clock)
    with DB.begin() as db:
        task = db.get(FriendTask, tid)
        task.hits_170 = 1
        task.detail = friend_tasks.LEGACY_LEVEL
        attempt = db.get(RequestAttempt, ids[0])
        attempt.cooldown_until = task.next_at = attempt.created * 1000 + 7200000
        clock.value = task.next_at + 1
        first = db.scalar(select(FriendTaskItem).filter_by(task=tid, ticket=ids[1]))
        first.reason = task.detail
    return tid, ids, numbers


def recheck(admin, acct, tid, *, count=3, confirmed=True):
    return admin.post(
        url(acct) + f"/{tid}/restore-level", json={"confirmed": confirmed, "remaining": count}
    )


def test_level_restore_after_cooldown_preserves_history_and_never_replays(admin, acct, slot, clock):
    tid, ids, numbers = old_level_stop(acct, clock)
    with connected(admin, acct) as ws:
        t = read(admin, acct, tid)
        assert t["restore_level"] and t["restore_count"] == 3
        assert recheck(admin, acct, tid, confirmed=False).status_code == 422
        assert recheck(admin, acct, tid, count=2).status_code == 409
        assert ok(recheck(admin, acct, tid))["remaining"] == 3
        profile_failure(ws, numbers[1])
        eventually(lambda: read(admin, acct, tid)["counts"].get("skipped") == 1)
        t = read(admin, acct, tid)
        assert t["counts"] == {"failed": 1, "skipped": 1, "waiting": 2}
        assert t["state"] == "active" and t["hits_170"] == 1
        assert 1000 <= t["next_at"] - clock.value <= 180000
        assert recheck(admin, acct, tid).status_code == 409
        clock.value = t["next_at"]
        member(ws, numbers[2], level=20)
        accept(ws)
        eventually(lambda: read(admin, acct, tid)["counts"].get("submitted") == 1)
        assert sent(slot) == numbers[2:3]
        ok(control(admin, acct, tid, "cancel"))
    with DB() as db:
        assert db.get(RequestAttempt, ids[0]).outcome == "failed"
        assert not db.get(RequestAttempt, ids[1]) and not db.get(RequestAttempt, ids[-1])


@pytest.mark.parametrize(
    "case", ["first_attempt", "filter", "message", "no_role", "conflict", "three", "not_level"]
)
def test_old_level_restore_fails_closed_on_drift(admin, acct, slot, clock, case):
    tid, ids, numbers = old_level_stop(acct, clock)
    with DB.begin() as db:
        if case in ("first_attempt", "conflict"):
            index = 1 if case == "first_attempt" else 3
            db.add(
                RequestAttempt(
                    ticket=ids[index],
                    account=acct,
                    kind="add_friend",
                    target=numbers[index],
                    actor="admin",
                    outcome="submitted",
                )
            )
        if case == "filter":
            db.get(MemberRequirement, ids[-1]).min_qq_level = 10
        if case == "message":
            db.get(Ticket, ids[-1]).body = "另一条验证语"
        if case == "no_role":
            db.get(MemberRequirement, ids[-1]).exclude_managers = False
        if case == "three":
            db.get(FriendTask, tid).hits_170 = 3
        if case == "not_level":
            db.get(FriendTask, tid).detail = "其他 1200 错误"
    with connected(admin, acct):
        assert recheck(admin, acct, tid).status_code == 409
        assert read(admin, acct, tid)["counts"] == {"failed": 1, "skipped": 3}
        assert not slot.calls


CALLBACK = (
    "Timeout: NTEvent serviceAndMethod:NodeIKernelProfileService/fetchUserDetailInfo "
    "ListenerName:NodeIKernelProfileListener/onUserDetailInfoChanged EventRet:\n"
)
NO_RESULT = CALLBACK + '{\n    "result": 0,\n    "errMsg": ""\n}\n'


EMPTY_SERVER_RESULT = CALLBACK + (
    '{\n    "result": 0,\n    "errMsg": "",\n    "source": 1,\n    "detail": {}\n}\n'
)


def timeout_reply(ws, text=NO_RESULT):
    req = ws.receive_json()
    assert req["action"] == "get_stranger_info" and req["params"]["no_cache"] is True
    ws.send_json(
        dict(echo=req["echo"], status="failed", retcode=1200, data=None, message=text, wording=text)
    )


def online(ws):
    rpc(ws, "get_login_info", {"user_id": int(QQ)})
    rpc(ws, "get_status", {"online": True, "good": True})


@pytest.mark.parametrize(
    "payload", ["{}", "0", "undefined", "null", '{"result":0}', '{"result":0,"errMsg":""}']
)
def test_specific_profile_callback_only(payload):
    text = CALLBACK + payload + "\n"
    reply = dict(status="failed", retcode=1200, data=None, message=text, wording=text)
    failure = onebot.Peer.failure
    assert isinstance(failure(None, "get_stranger_info", reply), onebot.ProfileCallbackTimeout)
    for action in ("get_status", "get_group_member_info", "send_private_msg"):
        assert not isinstance(failure(None, action, reply), onebot.ProfileUnavailable)


@pytest.mark.parametrize(
    "changes",
    [
        {"wording": "private"},
        {"msg": "账号验证 private"},
        {"error": "risk private"},
        {"data": {"message": "private"}},
        {"status": "ok"},
        {"retcode": "1200"},
        {"retcode": 1201},
        {"message": None},
        {"text": "Timeout"},
        {"text": CALLBACK.replace("ProfileService", "OtherService") + "{}"},
        {"text": CALLBACK + '{"result":1}'},
        {"text": CALLBACK + '{"result":false}'},
        {"text": CALLBACK + '{"result":0,"errMsg":"账号限制 private"}'},
        {"text": CALLBACK + '{"result":0,"other":1}'},
        {"text": CALLBACK + '{"result":0,"result":5}'},
        {"text": NO_RESULT + "private"},
    ],
)
def test_timeout_with_other_signals_is_not_an_optional_read(changes):
    data = dict(status="failed", retcode=1200, data=None, message=NO_RESULT, wording=NO_RESULT)
    if "text" in changes:
        data.update(message=changes["text"], wording=changes["text"])
    else:
        data.update(changes)
    err = onebot.Peer.failure(None, "get_stranger_info", data)
    assert not isinstance(err, onebot.ProfileUnavailable)
    assert "private" not in str(err) and "NTEvent" not in str(err)


def guarded_stop(acct, clock):
    tid, ids, numbers = old_level_stop(acct, clock)
    with DB.begin() as db:
        task = db.get(FriendTask, tid)
        task.detail = onebot.PROFILE_GUARD
        db.scalar(select(FriendTaskItem).filter_by(task=tid, ticket=ids[1])).reason = task.detail
    return tid, ids, numbers


def check_only(admin, acct, tid, count=3):
    return admin.post(url(acct) + f"/{tid}/check-level", json={"remaining": count})


@pytest.mark.parametrize("reply", [NO_RESULT, EMPTY_SERVER_RESULT])
def test_read_only_check_then_explicit_recovery_and_fresh_level(admin, acct, slot, clock, reply):
    tid, ids, numbers = guarded_stop(acct, clock)
    with connected(admin, acct) as ws, ThreadPoolExecutor() as pool:
        before = read(admin, acct, tid)
        assert before["check_level"] and not before.get("restore_level")
        assert recheck(admin, acct, tid).status_code == 409
        assert check_only(admin, acct, tid, 2).status_code == 409
        pending = pool.submit(check_only, admin, acct, tid)
        online(ws)
        member(ws, numbers[1])
        timeout_reply(ws, reply)
        online(ws)
        check = ok(pending.result(4))
        assert "回调超时" in check["detail"] and "NTEvent" not in check["detail"]
        assert check["valid_seconds"] == 180
        assert not slot.calls and read(admin, acct, tid) == before
        with DB() as db:
            assert not any(db.get(RequestAttempt, i) for i in ids[1:])
        ok(recheck(admin, acct, tid))
        member(ws, numbers[1])
        timeout_reply(ws, reply)
        online(ws)
        eventually(lambda: read(admin, acct, tid)["counts"].get("skipped") == 1)
        data = read(admin, acct, tid)
        assert data["state"] == "active" and data["hits_170"] == 1
        assert data["counts"] == {"failed": 1, "skipped": 1, "waiting": 2}
        assert not slot.calls
        clock.value = data["next_at"]
        member(ws, numbers[2], level=20)
        accept(ws)
        eventually(lambda: read(admin, acct, tid)["counts"].get("submitted") == 1)
        assert sent(slot) == [numbers[2]]
        ok(control(admin, acct, tid, "cancel"))


@pytest.mark.parametrize(
    "case", ["expires", "reconnect", "actor", "message", "three", "invalidated"]
)
def test_check_cannot_be_reused_outside_its_scope(admin, acct, slot, clock, monkeypatch, case):
    tid, ids, numbers = guarded_stop(acct, clock)
    with connected(admin, acct) as ws, ThreadPoolExecutor() as pool:
        pending = pool.submit(check_only, admin, acct, tid)
        online(ws)
        member(ws, numbers[1], level=22)
        assert "已查到" in ok(pending.result(4))["detail"]
        peer = onebot.links[acct]
        key = peer.level_review
        if case == "actor":
            peer.level_review = (*key[:2], key[2] + 1, *key[3:])
        if case == "expires":
            monkeypatch.setattr(friend_tasks, "monotonic", lambda: key[-1])
        if case == "message":
            with DB.begin() as db:
                db.get(Ticket, ids[-1]).body = "变更的验证语"
        if case == "three":
            with DB.begin() as db:
                db.get(FriendTask, tid).hits_170 = 3
        if case == "invalidated":
            pending = pool.submit(check_only, admin, acct, tid)
            online(ws)
            member(ws, numbers[1])
            timeout_reply(ws, "需要账号验证 private")
            r = pending.result(4)
            assert r.status_code == 409 and "private" not in r.text
        if case != "reconnect":
            assert recheck(admin, acct, tid).status_code == 409
    if case == "reconnect":
        with connected(admin, acct):
            assert recheck(admin, acct, tid).status_code == 409
    assert not slot.calls
    with DB() as db:
        assert db.get(FriendTask, tid).state == "stopped"
        assert not any(db.get(RequestAttempt, i) for i in ids[1:])


@pytest.mark.parametrize(
    "case",
    ["risk", "generic_timeout", "unrecognized", "offline", "wrong", "changed", "missing", "denied"],
)
def test_read_only_failure_keeps_task_stopped(admin, acct, slot, clock, case):
    tid, ids, numbers = guarded_stop(acct, clock)
    with connected(admin, acct) as ws, ThreadPoolExecutor() as pool:
        pending = pool.submit(check_only, admin, acct, tid)
        if case == "wrong":
            rpc(ws, "get_login_info", {"user_id": int(numbers[1])})
        else:
            online(ws)
            member(ws, numbers[1])
            if case == "offline":
                timeout_reply(ws)
                rpc(ws, "get_login_info", {"user_id": int(QQ)})
                rpc(ws, "get_status", {"online": False})
            elif case == "missing":
                rpc(ws, "get_stranger_info", {"user_id": int(numbers[1])})
            elif case == "changed":
                rpc(ws, "get_stranger_info", {"user_id": int(numbers[2]), "qqLevel": 30})
            else:
                timeout_reply(
                    ws,
                    {
                        "risk": "账号限制 private",
                        "generic_timeout": "Timeout",
                        "denied": CALLBACK + '{"result":1}',
                        "unrecognized": "private",
                    }[case],
                )
        r = pending.result(4)
        assert r.status_code == 409 and "private" not in r.text
        assert recheck(admin, acct, tid).status_code == 409
        assert not slot.calls
        assert read(admin, acct, tid)["state"] == "stopped"


@pytest.mark.parametrize(
    "payload",
    [
        '{"result":0,"errMsg":"","source":1,"detail":{"level":20}}',
        '{"result":0,"errMsg":"blocked","source":1,"detail":{}}',
        '{"result":170,"errMsg":"","source":1,"detail":{}}',
        '{"result":0,"errMsg":"","source":true,"detail":{}}',
        '{"result":0,"errMsg":"","source":0,"detail":{}}',
        '{"result":0,"errMsg":"","source":1,"detail":{},"detail":{}}',
        '{"result":0,"errMsg":"","source":1,"detail":{},"extra":0}',
    ],
)
def test_only_empty_server_callback_has_timeout_semantics(payload):
    text = CALLBACK + payload + "\n"
    failure = onebot.Peer.failure(
        None,
        "get_stranger_info",
        dict(message=text, wording=text, status="failed", retcode=1200, data=None),
    )
    assert not isinstance(failure, onebot.ProfileUnavailable)
    assert "NTEvent" not in str(failure)


def test_profile_callback_timeouts_pause_before_fourth_member(admin, acct, slot):
    ids, numbers = group_drafts(acct)
    with connected(admin, acct) as ws:
        tid = ok(start(admin, acct, ids))["id"]
        for q in numbers[:3]:
            member(ws, q)
            timeout_reply(ws, EMPTY_SERVER_RESULT)
            online(ws)
        task = wait(admin, acct, tid, "paused")
        assert not task["hits_170"] and not task["manual_retry"]
        assert task["counts"] == {"skipped": 3, "waiting": 1}
        assert not slot.calls
        with DB() as db:
            assert not any(db.get(RequestAttempt, i) for i in ids)


@pytest.mark.parametrize(
    "case", ["eligible", "unknown", "low", "manager", "timeout", "wrong", "changed", "offline"]
)
def test_paused_check_only_reads_next_member_and_never_resumes(admin, acct, slot, case):
    ids, numbers = group_drafts(acct, 5)
    with connected(admin, acct) as ws, ThreadPoolExecutor() as pool:
        tid = ok(start(admin, acct, ids))["id"]
        for q in numbers[:3]:
            profile_failure(ws, q)
        before = wait(admin, acct, tid, "paused")
        assert before["check_level"] and "restore_count" not in before
        assert before["counts"] == {"skipped": 3, "waiting": 2}
        assert check_only(admin, acct, tid, 1).status_code == 409
        assert recheck(admin, acct, tid, count=2).status_code == 409
        pending = pool.submit(check_only, admin, acct, tid, 2)
        online(ws)
        if case == "manager":
            member(ws, numbers[3], "admin", 50)
        elif case == "low":
            member(ws, numbers[3], level=19)
        else:
            member(ws, numbers[3])
            if case in ("timeout", "offline"):
                timeout_reply(ws, EMPTY_SERVER_RESULT)
                if case == "offline":
                    rpc(ws, "get_login_info", {"user_id": int(QQ)})
                    rpc(ws, "get_status", {"online": False})
                else:
                    online(ws)
            else:
                if case == "changed":
                    with DB.begin() as db:
                        db.get(MemberRequirement, ids[3]).min_qq_level = 10
                rpc(
                    ws,
                    "get_stranger_info",
                    {
                        "user_id": int(numbers[4] if case == "wrong" else numbers[3]),
                        "qqLevel": 0 if case == "unknown" else 20,
                    },
                )
        answer = pending.result(4)
        if case in ("changed", "wrong", "offline", "unknown"):
            assert answer.status_code == 409
        else:
            result = ok(answer)
            assert result["valid_seconds"] == 0 and "任务仍暂停" in result["detail"]
            message = {
                "eligible": "符合筛选条件",
                "manager": "群身份不符合",
                "low": "低于 20",
                "timeout": "回调超时",
            }[case]
            assert message in result["detail"]
        assert not slot.calls and not onebot.links[acct].level_review
        current = read(admin, acct, tid)
        for k in ("state", "counts", "next_at", "hits_170", "items", "cooldown_until", "detail"):
            assert current[k] == before[k]
        assert not friend_tasks.next_item(acct)
        with DB() as db:
            assert not any(db.get(RequestAttempt, i) for i in ids)
        ok(control(admin, acct, tid, "cancel"))


@pytest.mark.parametrize("case", ["manual", "third_170", "changed", "missing_filter", "conflict"])
def test_paused_check_only_allowed_for_the_bound_lookup_failure(admin, acct, slot, case):
    ids, numbers = group_drafts(acct)
    with connected(admin, acct) as ws:
        tid = ok(start(admin, acct, ids))["id"]
        for q in numbers[:3]:
            profile_failure(ws, q)
        wait(admin, acct, tid, "paused")
        with DB.begin() as db:
            task = db.get(FriendTask, tid)
            if case == "manual":
                task.detail = "已暂停"
            if case == "third_170":
                task.hits_170 = 3
            if case == "changed":
                db.get(Ticket, ids[-1]).body = "变更后"
            if case == "missing_filter":
                db.delete(db.get(MemberRequirement, ids[-1]))
            if case == "conflict":
                db.add(
                    RequestAttempt(
                        ticket=ids[-1],
                        account=acct,
                        kind="add_friend",
                        target=numbers[-1],
                        actor="admin",
                        outcome="uncertain",
                    )
                )
        assert check_only(admin, acct, tid, 1).status_code == 409
        result = read(admin, acct, tid)
        if case in ("manual", "third_170"):
            assert not result.get("check_level")
        if case == "third_170":
            assert result["manual_retry"] and control(admin, acct, tid, "resume").status_code == 409
        assert result["state"] == "paused" and not slot.calls
