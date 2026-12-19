"""The only code path allowed to send a QQ message."""

import json
import re

from sqlalchemy import func, select

from . import onebot
from .core import JobStopped, Problem, contact, digest, error_text, hub, log, one
from .db import DB, Account, Job, Message, Run, Ticket, now, today
from .schemas import Policy, Target, TextImage


def authorized(db, aid, target: Target, automated=False, origin="", scope=None):
    c = contact(db, aid, target.kind, target.qq)
    if not c or c.consent != "allowed":
        raise Problem(f"{target.qq} 未授权、已拒绝联系或已退订")
    if scope and scope not in c.policy.get("scopes", ["manual"]):
        raise Problem(f"{target.qq} 未授权本次发送用途，请核对联系授权范围")
    if not c.listed:
        raise Problem(f"{target.qq} 不在当前好友或已加入群列表，请同步名单")
    if target.kind == "group" and automated and not c.policy.get("automation"):
        raise Problem("该群未开放自动化运营权限")
    if target.member:
        member = contact(db, aid, "user", target.member)
        if (
            not member
            or member.consent != "allowed"
            or (scope and scope not in member.policy.get("scopes", ["manual"]))
        ):
            raise Problem("群成员未单独授权或已退订")
    if origin:
        user = contact(db, aid, "user", origin)
        if user and user.consent in ("blocked", "unsubscribed"):
            raise Problem("触发人拒绝联系，已终止")
    if scope in {"ai", "flow", "welcome"}:
        person = target.qq if target.kind == "user" else (target.member or origin)
        group = target.qq if target.kind == "group" else ""
        if person and db.scalar(
            select(Ticket.id)
            .filter_by(account=aid, kind="human", qq=person, group=group, status="pending")
            .limit(1)
        ):
            raise Problem("该会话已转人工，自动回复已中止")
    return c


def segments(target, body, image):
    items = []
    if target.member:
        items.append({"type": "at", "data": {"qq": target.member}})
    if body:
        items.append({"type": "text", "data": {"text": body}})
    if image:
        items.append({"type": "image", "data": {"file": "base64://" + image.split(",", 1)[1]}})
    return items


# A pending or uncertain receipt still consumes quota. Share this definition
# with the operator's account monitor to prevent misleading "remaining" counts.
QUOTA_STATUSES = ("sending", "sent", "unknown")


def limits(db, aid, p, fp):
    scope = [
        Message.account == aid,
        Message.direction == "out",
        Message.status.in_(QUOTA_STATUSES),
    ]
    if db.scalar(
        select(Message.id)
        .where(
            *scope,
            Message.fingerprint == fp,
            Message.created >= now() - p.dedup_seconds,
        )
        .limit(1)
    ):
        raise Problem("重复内容已拦截，请核实近期记录")
    count = select(func.count(Message.id)).where(*scope)
    if db.scalar(count.where(Message.created >= today())) >= p.per_day:
        raise Problem("已达到账号每日限额")
    if db.scalar(count.where(Message.created > now() - 60)) >= p.per_minute:
        raise Problem("已达到账号每分钟限额")


async def send(
    aid,
    target: Target,
    body="",
    image="",
    source="manual",
    run_id=None,
    key=None,
    origin="",
):
    try:
        content = TextImage(body=body, image=image)
    except ValueError as e:
        raise Problem("消息为空、超长或图片格式错误") from e
    body = content.body
    fp = digest(
        json.dumps(
            [
                aid,
                target.kind,
                target.qq,
                target.member,
                re.sub(r"\s+", " ", body),
                image,
            ],
            ensure_ascii=False,
        )
    )
    async with hub.lock("send", aid):
        if target.member:
            with DB() as db:
                authorized(db, aid, target, source != "manual", origin, source)
            await onebot.member_info(aid, target.qq, target.member)
        with DB.begin() as db:
            a = one(db, Account, aid)
            if run_id:
                r = one(db, Run, run_id)
                if r.state != "running" or one(db, Job, r.job_id).state != "active":
                    raise JobStopped("任务已暂停或取消")
            c = authorized(db, aid, target, source != "manual", origin, source)
            if source == "ai" and not a.ai.get("enabled"):
                raise Problem("AI 自动回复已关闭")
            if not a.enabled or not a.online:
                raise Problem("QQ 未在线，无法发送")
            if key and db.scalar(select(Message.id).filter_by(key=key)):
                raise Problem("本次执行已尝试发送，禁止重发")
            limits(db, aid, Policy(**a.policy), fp)
            msg = Message(
                account=aid,
                kind=target.kind,
                target=target.qq,
                member=target.member,
                thread_qq=origin if target.kind == "group" else "",
                name=c.alias or c.name,
                direction="out",
                body=body,
                image=bool(image),
                sender=a.qq,
                source=source,
                status="sending",
                key=key,
                fingerprint=fp,
                run_id=run_id,
            )
            db.add(msg)
            db.flush()
            mid = msg.id
        status = "unknown"
        detail = "发送中断，需人工核对"
        remote = None
        try:
            group = target.kind == "group"
            params = {
                ("group_id" if group else "user_id"): int(target.qq),
                "message": segments(target, body, image),
            }
            result = await onebot.call(
                aid, "send_group_msg" if group else "send_private_msg", **params
            )
            if not isinstance(result, dict) or not re.fullmatch(
                r"-?\d{1,20}", str(result.get("message_id"))
            ):
                raise Problem("缺少消息 ID，发送结果待核实")
            remote = str(result["message_id"])[:80]
            status = "sent"
            detail = ""
        except Exception as ex:
            detail = error_text(ex)
            if detail.startswith(("协议端拒绝", "QQ 未在线")):
                status = "failed"
            log("delivery", f"{target.qq} · {detail}", aid, "error")
            raise Problem(detail) from ex
        finally:
            with DB.begin() as db:
                m = one(db, Message, mid)
                m.detail = detail
                m.status = status
                m.remote_id = remote
            hub.push("messages", aid)
        return {"id": mid, "message_id": remote}
