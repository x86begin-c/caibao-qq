"""One deliberate operator confirmation per selection. No background replays."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field, StrictBool
from sqlalchemy import select

from . import friend_cooldown, icalingua, napcat_friends, onebot
from .auth import staff
from .core import Problem, contact, error_text, hub, log, one, require
from .db import (
    DB,
    Account,
    FriendTaskItem,
    IcalinguaBinding,
    MemberRequirement,
    NapCatBinding,
    RequestAttempt,
    Ticket,
    now,
)
from .outreach import check_friend, check_group
from .schemas import Form, Policy

router = APIRouter(prefix="/api")
UNCERTAIN = "未收到确定回执，请先同步名单并在 QQ 核实。财宝不会自动重发。"
LEVEL_UNAVAILABLE = "资料查询返回 1200，未核实 QQ 等级，已跳过此人，未发送申请。"


class Submit(Form):
    ids: list[Annotated[int, Field(strict=True, gt=0, le=2147483647)]] = Field(
        min_length=1, max_length=100
    )
    confirmed: StrictBool


def connection(a, link):
    peer = onebot.links.get(a.id)
    require(
        a.online
        and a.enabled
        and peer
        and (peer.protocol == "napcat" if link else isinstance(peer, icalingua.LocalPeer))
        and peer.ready
        and peer.aid == a.id
        and peer.qq == a.qq,
        "QQ 未在线，请重新登录。",
        409,
    )
    return peer


def eligible(db, aid, tid, *, task_id=None):
    a = one(db, Account, aid)
    t = db.get(Ticket, tid)
    require(
        t and t.account == aid and t.kind in ("add_friend", "join_group"),
        "不属于本账号的主动申请",
        403,
    )
    link = None
    if not db.get(IcalinguaBinding, aid):
        require(t.kind == "add_friend", "NapCat 入群请在申请中心核对群要求。", 409)
        link = napcat_friends.channel(db.get(NapCatBinding, aid))
        require(link, napcat_friends.OFFLINE, 409)
    require(
        t.status == "pending"
        and (t.subtype == "prepared" or (t.kind == "add_friend" and t.subtype == "question"))
        and not db.get(RequestAttempt, tid),
        "此记录已变更或已提交，请先刷新。",
        409,
    )
    if t.kind == "add_friend":
        reservation = db.scalar(
            select(FriendTaskItem.task).where(
                FriendTaskItem.ticket == tid, FriendTaskItem.reserved()
            )
        )
        require(reservation == task_id, "这条申请已加入添加任务或任务已变更，请刷新。", 409)
    numbers = [t.group] if t.kind == "join_group" or t.group else []
    if t.kind == "add_friend":
        numbers.append(t.qq)
    for value in numbers:
        require(
            onebot.QQ.fullmatch(value) and 10000 <= int(value) <= 0xFFFFFFFF,
            "目标号码超出客户端支持范围。",
            422,
        )
    require(len(t.body.encode()) <= 255, "验证消息超过 255 个 UTF-8 字节，请缩短后重新登记。", 422)
    if t.kind == "add_friend":
        require(t.qq != a.qq, "不能添加本人")
        if t.group:
            check_group(db, aid, t.group)
        check_friend(db, aid, t.qq)
    else:
        g = contact(db, aid, "group", t.group)
        require(
            not g or (not g.listed and g.consent not in ("blocked", "unsubscribed")),
            "已在群内或此群拒绝联系",
            409,
        )
    return a, t, connection(a, link), link


def last_attempt(db, aid, kind, target, *, before=None):
    query = select(RequestAttempt.created).filter_by(account=aid, kind=kind, target=target)
    if before is not None:
        query = query.where(RequestAttempt.created < before)
    return db.scalar(query.order_by(RequestAttempt.created.desc()).limit(1)) or 0


def claim(db, a, t, actor):
    target = t.qq if t.kind == "add_friend" else t.group
    since, previous = now(), last_attempt(db, a.id, t.kind, target)
    interval = Policy(**a.policy).dedup_seconds
    require(previous <= since - interval, "近期已有相同申请，请先核实上一条结果。", 409)
    db.add(
        RequestAttempt(
            ticket=t.id, account=a.id, kind=t.kind, target=target, actor=actor, created=since
        )
    )
    t.actor, t.subtype, t.result = actor, "sending", "已确认申请范围，正在等待 QQ 回执"
    return since, previous


def finish(aid, tid, state, reason, actor, *, rejected_170=False):
    end = 0
    with DB.begin() as db:
        attempt = one(db, RequestAttempt, tid)
        attempt.outcome = state
        if rejected_170:
            end = friend_cooldown.record(db, attempt, friend_cooldown.milliseconds())
        row = one(db, Ticket, tid)
        # A relationship notice, a list refresh or an opt-out may beat the reply.
        if row.status == "pending" and row.subtype == "sending":
            row.subtype, row.result = state, reason
        elif row.status == "approved":
            state, reason = "confirmed", row.result
        elif row.status == "rejected":
            reason += " 跟进已经停止。"
    log(
        "review",
        f"主动申请 #{tid} · " + reason,
        aid,
        "info" if state in ("submitted", "confirmed") else "warning",
        actor,
    )
    hub.push("tickets", aid)
    result = {"id": tid, "state": state, "reason": reason}
    if end:
        result.update(code="qq_170", cooldown_until=end)
    return result


def pending_question(tid):
    return {
        "id": tid,
        "state": "skipped",
        "code": "friend_question",
        "reason": napcat_friends.NOTICES["question"],
    }


def can_continue(outcome):
    return outcome["state"] in ("submitted", "confirmed") or (
        outcome["state"] == "skipped"
        and outcome.get("code") in ("friend_question", "member_filter", "level_unavailable")
    )


async def submit_one(aid, tid, actor, *, preview=False, task_id=None, guard=None):
    async with hub.lock("submit", aid), hub.lock("ticket", tid):
        with DB() as db:
            _, t, peer, link = eligible(db, aid, tid, task_id=task_id)
            require(not preview or link, napcat_friends.OFFLINE, 409)
            if guard:
                guard(db, t, peer, link)
            if t.subtype == "question" and not preview:
                return pending_question(tid)
            if t.kind == "add_friend" and not preview:
                require(not friend_cooldown.manual_task(db, aid), friend_cooldown.BLOCKED, 409)
                end = friend_cooldown.until(db, aid)
                if end and task_id:
                    # A different operation got the account lock first.
                    return dict(
                        id=tid, state="waiting", code="waiting_170", cooldown_until=end, reason=""
                    )
                require(not end, friend_cooldown.WAITING, 409)
            criteria = (
                db.get(MemberRequirement, tid) if t.kind == "add_friend" and t.group else None
            )
        if t.kind == "add_friend":
            if t.group:
                member = await onebot.member_info(aid, t.group, t.qq)
                if (
                    criteria
                    and criteria.min_qq_level
                    and (not criteria.exclude_managers or member.get("role") == "member")
                ):
                    member = await onebot.complete_member_level(peer, member, fresh=True)
                    if member is None:
                        return dict(
                            id=tid,
                            state="skipped",
                            code="level_unavailable",
                            reason=LEVEL_UNAVAILABLE,
                        )
                if criteria and (reason := onebot.member_exclusion(member, criteria)):
                    return dict(id=tid, state="skipped", code="member_filter", reason=reason)
            if link or not t.group:
                require(t.qq not in await onebot.friend_numbers(aid), "已是好友，请同步名单。", 409)
            if not t.group:
                await onebot.stranger_name(aid, t.qq)
        check = await napcat_friends.inspect(link, peer, t) if link else None
        original = (t.kind, t.group, t.qq, t.body)
        with DB.begin() as db:
            a, t, current, channel = eligible(db, aid, tid, task_id=task_id)
            require(
                current is peer and channel is link and original == (t.kind, t.group, t.qq, t.body),
                napcat_friends.CHANGED,
                409,
            )
            if guard:
                guard(db, t, current, channel)
            if check == "question":
                t.subtype, t.result = "question", napcat_friends.NOTICES["question"]
            elif preview:
                if t.subtype == "question":
                    t.subtype, t.result = "prepared", ""
            else:
                since, previous = claim(db, a, t, actor)
        if check == "question" or preview:
            hub.push("tickets", aid)
            return pending_question(tid) if check == "question" else {"id": tid, "rule": check.rule}
        params = {"comment": t.body}
        if t.group:
            params["group_id"] = int(t.group)
        else:
            params["by_number"] = True
        if t.kind == "add_friend":
            params["user_id"] = int(t.qq)
        try:
            if check:
                await check.send(peer, since, previous)
            else:
                await peer.rpc("add_friend" if t.kind == "add_friend" else "add_group", **params)
        except asyncio.CancelledError:
            finish(aid, tid, "uncertain", UNCERTAIN, actor)
            raise
        except onebot.ReplyLost:
            return finish(aid, tid, "uncertain", UNCERTAIN, actor)
        except napcat_friends.Rejected170 as exc:
            return finish(aid, tid, "failed", error_text(exc), actor, rejected_170=True)
        except napcat_friends.Unverified as exc:
            return finish(aid, tid, "uncertain", error_text(exc), actor)
        except Problem as exc:
            return finish(aid, tid, "failed", error_text(exc), actor)
        except Exception:
            return finish(aid, tid, "uncertain", UNCERTAIN, actor)
        reason = (
            napcat_friends.RECEIPTS["outgoing"] if check else "协议端已受理，等待好友或群名单核验。"
        )
        return finish(aid, tid, "submitted", reason, actor)


@router.post("/accounts/{aid}/requests/{tid}/friend-check")
async def check_requirements(aid: int, tid: int, u=Depends(staff)):
    """Read the target's requirements only. Submission rechecks them under the same account lock."""
    return await submit_one(aid, tid, u.name, preview=True)


def receipt_source(db, aid, tid):
    a = one(db, Account, aid)
    t, attempt = db.get(Ticket, tid), db.get(RequestAttempt, tid)
    require(
        t
        and t.account == aid
        and t.kind == "add_friend"
        and t.status == "pending"
        and t.subtype in ("submitted", "uncertain")
        and attempt
        and attempt.account == aid
        and attempt.target == t.qq
        and attempt.kind == t.kind,
        "没有可核对的财宝外发记录，请同步好友名单。",
        409,
    )
    link = napcat_friends.channel(db.get(NapCatBinding, aid))
    require(link and not db.get(IcalinguaBinding, aid), napcat_friends.OFFLINE, 409)
    previous = last_attempt(db, aid, t.kind, t.qq, before=attempt.created)
    return link, connection(a, link), t.qq, attempt.created, previous


@router.post("/accounts/{aid}/requests/{tid}/friend-receipt")
async def friend_receipt(aid: int, tid: int, u=Depends(staff)):
    """Correlate one historical attempt, never retry it or infer a friendship."""
    async with hub.lock("submit", aid), hub.lock("ticket", tid):
        with DB() as db:
            source = receipt_source(db, aid, tid)
        state = await napcat_friends.receipt(*source)
        reason = napcat_friends.RECEIPTS[state]
        with DB.begin() as db:
            require(receipt_source(db, aid, tid) == source, napcat_friends.CHANGED, 409)
            t = one(db, Ticket, tid)
            if state in ("outgoing", "declined"):
                t.subtype = "submitted" if state == "outgoing" else "failed"
                t.result = reason
            elif state in ("verification", "verify_info", "flagged") or (
                state in ("missing", "earlier", "outside", "unmatched", "overlap")
                and (
                    t.result == "QQ 客户端已受理，等待好友名单核验。"
                    or t.subtype == "uncertain"
                    and t.result
                    not in {
                        napcat_friends.RECEIPTS[key]
                        for key in ("verification", "verify_info", "flagged")
                    }
                )
            ):
                # Keep the original attempt immutable and the most recent useful evidence visible.
                t.subtype, t.result = "uncertain", reason
        hub.push("tickets", aid)
        return {"id": tid, "state": state, "reason": reason}


@router.post("/accounts/{aid}/requests/submit")
async def submit(aid: int, data: Submit, u=Depends(staff)):
    require(data.confirmed, "请确认申请对象及联系许可。", 422)
    ids = list(dict.fromkeys(data.ids))
    with DB() as db:
        # Refuse a forged mixed-account batch before doing any work on QQ.
        kinds = {eligible(db, aid, tid)[1].kind for tid in ids}
        require(len(kinds) == 1, "请分别提交好友和入群申请。", 422)
    results = []
    stop = False
    for tid in ids:
        if stop:
            results.append(dict(id=tid, state="skipped", reason="批次已停止，未提交。"))
            continue
        try:
            outcome = await submit_one(aid, tid, u.name)
        except (Problem, HTTPException, TimeoutError) as exc:
            outcome = dict(id=tid, state="skipped", reason=error_text(exc))
        results.append(outcome)
        stop = not can_continue(outcome)
    return {"items": results}
