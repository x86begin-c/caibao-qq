"""One deliberate operator confirmation per selection. No background replays."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field, StrictBool
from sqlalchemy import func, select

from . import icalingua, onebot
from .auth import staff
from .core import Problem, contact, error_text, hub, log, one, require
from .db import DB, Account, IcalinguaBinding, RequestAttempt, Ticket, now, today
from .outreach import check_member
from .schemas import Form, Policy

router = APIRouter(prefix="/api")
UNCERTAIN = "未收到确定回执，请先同步名单并在 QQ 核实。财宝不会自动重发。"


class Submit(Form):
    ids: list[Annotated[int, Field(strict=True, gt=0, le=2147483647)]] = Field(
        min_length=1, max_length=100
    )
    confirmed: StrictBool


def eligible(db, aid, tid):
    a = one(db, Account, aid)
    require(
        db.get(IcalinguaBinding, aid),
        "此接口仅支持 Icalingua++ 账号。NapCat 入群请在申请中心核对群要求，添加好友需在 QQ 提交。",
        409,
    )
    t = db.get(Ticket, tid)
    require(
        t and t.account == aid and t.kind in ("add_friend", "join_group"),
        "不属于本账号的主动申请",
        403,
    )
    require(
        t.status == "pending" and t.subtype == "prepared" and not db.get(RequestAttempt, tid),
        "此记录已变更或已提交，请先刷新。",
        409,
    )
    for value in (t.group, t.qq) if t.kind == "add_friend" else (t.group,):
        require(
            onebot.QQ.fullmatch(value) and 10000 <= int(value) <= 0xFFFFFFFF,
            "目标号码超出 Icalingua++ 支持范围。",
            422,
        )
    require(len(t.body.encode()) <= 255, "验证消息超过 255 个 UTF-8 字节，请缩短后重新登记。", 422)
    if t.kind == "add_friend":
        require(t.qq != a.qq, "不能添加本人")
        check_member(db, aid, t.group, t.qq)
    else:
        g = contact(db, aid, "group", t.group)
        require(
            not g or (not g.listed and g.consent not in ("blocked", "unsubscribed")),
            "已在群内或此群拒绝联系",
            409,
        )
    peer = onebot.links.get(aid)
    require(
        a.online
        and a.enabled
        and isinstance(peer, icalingua.LocalPeer)
        and peer.ready
        and peer.aid == aid
        and peer.qq == a.qq,
        "Icalingua++ 未在线，请重新登录。",
        409,
    )
    return a, t, peer


def capacity(db, a, policy):
    attempts = select(func.count(RequestAttempt.ticket)).filter_by(account=a.id)
    cutoff = now()
    require(
        db.scalar(attempts.where(RequestAttempt.created >= today())) < policy.per_day,
        "已达到账号每日申请限额。",
        429,
    )
    first = db.scalar(
        select(RequestAttempt.created)
        .filter_by(account=a.id)
        .where(RequestAttempt.created > cutoff - 60)
        .order_by(RequestAttempt.created.desc())
        .offset(policy.per_minute - 1)
        .limit(1)
    )
    return max(0, first + 60 - cutoff) if first is not None else 0


def claim(db, a, t, actor, *, queue=False):
    target = t.qq if t.kind == "add_friend" else t.group
    policy = Policy(**a.policy)
    delay = capacity(db, a, policy)
    if delay and queue:
        return delay
    require(
        not delay,
        "已达到账号每分钟申请限额。未提交项保留在待提交列表。",
        429,
    )
    duplicate = db.scalar(
        select(RequestAttempt.ticket)
        .filter_by(account=a.id, kind=t.kind, target=target)
        .where(RequestAttempt.created > now() - policy.dedup_seconds)
    )
    require(duplicate is None, "近期已有相同申请，请先核实上一条结果。", 409)
    db.add(RequestAttempt(ticket=t.id, account=a.id, kind=t.kind, target=target, actor=actor))
    t.actor, t.subtype, t.result = actor, "sending", "已确认申请范围，正在等待 QQ 回执"
    return 0


def finish(aid, tid, state, reason, actor):
    with DB.begin() as db:
        attempt = one(db, RequestAttempt, tid)
        attempt.outcome = state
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
    return {"id": tid, "state": state, "reason": reason}


async def submit_one(aid, tid, actor):
    async with hub.lock("submit", aid), hub.lock("ticket", tid):
        with DB() as db:
            _, t, peer = eligible(db, aid, tid)
        if t.kind == "add_friend":
            await onebot.member_info(aid, t.group, t.qq)
        with DB.begin() as db:
            a, t, current = eligible(db, aid, tid)
            require(current is peer, "连接已变更，请重新检查申请。", 409)
            claim(db, a, t, actor)
        params = {"group_id": int(t.group), "comment": t.body}
        if t.kind == "add_friend":
            params["user_id"] = int(t.qq)
        try:
            # This route handles the local SDK. NapCat has a separate, checked group flow.
            await peer.rpc("add_friend" if t.kind == "add_friend" else "add_group", **params)
        except asyncio.CancelledError:
            finish(aid, tid, "uncertain", UNCERTAIN, actor)
            raise
        except onebot.ReplyLost:
            return finish(aid, tid, "uncertain", UNCERTAIN, actor)
        except Problem as exc:
            return finish(aid, tid, "failed", error_text(exc), actor)
        except Exception:
            return finish(aid, tid, "uncertain", UNCERTAIN, actor)
        return finish(aid, tid, "submitted", "协议端已受理，等待好友或群名单核验。", actor)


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
        stop = outcome["state"] not in ("submitted", "confirmed")
    return {"items": results}
