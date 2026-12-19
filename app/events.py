"""Normalize OneBot events before routing them to business rules."""

import re

from sqlalchemy import select

from .applications import auto_friend, group_opt_in
from .core import (
    Problem,
    account,
    contact,
    digest,
    error_text,
    hub,
    log,
    matches,
    seal,
    unique_event,
)
from .db import DB, Message, Ticket, close_contact_requests, confirm_friends, confirm_groups, now
from .delivery import authorized, send
from .integrations import answer, sensitive
from .jobs import dispatch
from .onebot import QQ
from .people import add_ticket, resolve
from .schemas import Target


def message_text(data, self_id):
    raw = data.get("message", data.get("raw_message", ""))
    if isinstance(raw, list):
        parts = []
        mention = image = False
        for s in raw:
            d = s.get("data") or {}
            if s.get("type") == "text":
                parts.append(str(d.get("text", "")))
            if s.get("type") == "at" and str(d.get("qq")) == self_id:
                mention = True
            if s.get("type") == "image":
                image = True
        return "".join(parts).strip()[:4000], mention, image
    text = str(raw)
    return (
        re.sub(r"\[CQ:[^\]]+\]", "", text).strip()[:4000],
        bool(re.search(r"\[CQ:at,qq=" + self_id + r"(?:,|\])", text)),
        "[CQ:image," in text,
    )


async def process(aid, data):
    a = account(aid)
    qq = str(data.get("user_id", ""))
    group = str(data.get("group_id") or "")
    if not a.enabled or not QQ.fullmatch(qq) or (group and not QQ.fullmatch(group)):
        return
    post = data.get("post_type")
    if qq == a.qq and post != "notice":
        return
    if post == "message":
        if data.get("message_type") not in ("group", "private") or data.get("message_id") is None:
            return
        if data["message_type"] == "private":
            group = ""
        elif not group:
            return
        key = digest(f"msg:{aid}:{group}:{qq}:{data['message_id']}")
        if not unique_event(key):
            return
        await inbound(a, qq, group, data, key)
    elif post == "request":
        kind = data.get("request_type")
        flag = data.get("flag")
        if kind not in ("friend", "group") or not isinstance(flag, str) or not flag:
            return
        sub = data.get("sub_type", "")
        if kind == "group" and (sub not in ("add", "invite") or not group):
            return
        key = digest(f"request:{aid}:{kind}:{flag}")
        if not unique_event(key):
            return
        text = str(data.get("comment", ""))[:1000]
        ticket = add_ticket(
            aid,
            kind + "_request",
            qq=qq,
            group=group,
            body=text,
            flag=seal(flag),
            subtype=sub,
        )
        with DB() as db:
            c = contact(db, aid, "user", qq)
            if c and c.consent in ("blocked", "unsubscribed"):
                return
            g = contact(db, aid, "group", group) if group else None
        if kind == "friend":
            dispatch(
                aid,
                "friend_request",
                {
                    "id": key,
                    "event": "friend_request",
                    "qq": qq,
                    "group": "",
                    "text": text,
                },
            )
            await auto_friend(aid, ticket)
            return
        auto = (
            sub == "add"
            and g
            and g.listed
            and g.consent == "allowed"
            and g.policy.get("auto_approve")
            and matches(g.policy.get("keywords"), text)
        )
        if auto:
            await resolve(ticket.id, True, "自动审批 · 关键词匹配", "系统")
    elif post == "notice":
        kind = data.get("notice_type")
        if kind not in ("friend_add", "group_increase", "group_decrease"):
            return
        key = digest(f"notice:{aid}:{kind}:{qq}:{group}:{data.get('time')}")
        if not unique_event(key):
            return
        if kind == "friend_add":
            with DB.begin() as db:
                c = contact(db, aid, "user", qq, True)
                c.listed = True
                c.joined = now()
                confirmed = confirm_friends(db, aid, qq)
            if confirmed:
                hub.push("tickets", aid)
                log("review", f"新增好友通知已核验群好友 {qq}", aid)
            hub.push("contacts", aid)
            if (
                a.policy.get("welcome")
                and c.consent == "allowed"
                and "welcome" in c.policy.get("scopes", [])
            ):
                await send(
                    aid,
                    Target(kind="user", qq=qq),
                    a.policy["welcome"],
                    source="welcome",
                    key=key,
                )
        elif group:
            confirmed = 0
            with DB.begin() as db:
                g = contact(db, aid, "group", group, qq == a.qq)
                if g and qq == a.qq:
                    g.listed = kind == "group_increase"
                    if g.listed:
                        confirmed = confirm_groups(db, aid, group)
                if g and g.listed and g.members:
                    g.members = max(0, g.members + (1 if kind == "group_increase" else -1))
                c = contact(db, aid, "user", qq)
            if confirmed:
                hub.push("tickets", aid)
                log("review", f"本人入群通知已核验群 {group}", aid)
            hub.push("contacts", aid)
            if (
                not g
                or not g.listed
                or g.consent != "allowed"
                or not g.policy.get("automation")
                or kind != "group_increase"
                or qq == a.qq
                or (c and c.consent in ("blocked", "unsubscribed"))
            ):
                return
            dispatch(
                aid,
                "join",
                {"id": key, "event": "join", "qq": qq, "group": group, "text": ""},
            )
            if g.policy.get("welcome") and "welcome" in g.policy.get("scopes", []):
                await send(
                    aid,
                    Target(kind="group", qq=group),
                    g.policy["welcome"],
                    source="welcome",
                    key=key,
                    origin=qq,
                )


async def inbound(a, qq, group, data, key):
    aid = a.id
    text, mention, image = message_text(data, a.qq)
    sender = data.get("sender") or {}
    name = str(sender.get("card") or sender.get("nickname") or qq)[:100]
    t = Target(kind="group" if group else "user", qq=group or qq)
    optout = text.strip(" 。!！.").casefold() in {
        "退订",
        "停止联系",
        "拒绝联系",
        "取消订阅",
        "stop",
        "unsubscribe",
        "不要再发",
    }
    optin = not group and text == "同意联系"
    with DB.begin() as db:
        c = contact(db, aid, "user", qq, True, source="群聊" if group else "私聊")
        if not group or not c.name:
            c.name = name
        first = (
            not group
            and c.joined
            and not db.scalar(
                select(Message.id)
                .filter_by(account=aid, kind="user", target=qq, direction="in")
                .where(Message.created >= c.joined)
                .limit(1)
            )
        )
        db.add(
            Message(
                account=aid,
                kind=t.kind,
                target=t.qq,
                sender=qq,
                name=name,
                direction="in",
                body=text,
                image=image,
                source="qq",
                status="received",
                remote_id=str(data["message_id"])[:80],
                key=key,
            )
        )
        if (optout or optin) and c.consent != "blocked":
            c.consent = "unsubscribed" if optout else "allowed"
            c.policy = {**c.policy, "scopes": [] if optout else ["manual"]}
            c.proof = "QQ 消息 #" + str(data["message_id"])[:80] + " · " + text
            c.consent_at = now()
            if optout and close_contact_requests(db, aid, qq):
                hub.push("tickets", aid)
        g = contact(db, aid, "group", group) if group else None
        prepared = bool(group and not optout and group_opt_in(db, aid, g, c, text))
        human = db.scalar(
            select(Ticket.id)
            .filter_by(account=aid, kind="human", qq=qq, group=group, status="pending")
            .limit(1)
        )
    hub.push("messages", aid)
    if prepared:
        hub.push("tickets", aid)
        hub.push("contacts", aid)
        log("review", "群成员发送好友口令，已登记待添加", aid)
    if optout or optin:
        log("consent", f"{qq} 联系状态 {c.consent}", aid)
        hub.push("contacts", aid)
        return
    if (
        c.consent in ("unsubscribed", "blocked")
        or human
        or (group and (not g or g.consent != "allowed" or not g.policy.get("automation")))
    ):
        return
    if sensitive(aid, text):
        add_ticket(aid, "human", qq=qq, group=group, body="敏感问题 · " + text)
        return
    trigger = "group" if group else "private"
    ctx = {"id": key, "event": trigger, "qq": qq, "group": group, "text": text}
    if dispatch(aid, trigger, ctx):
        return
    try:
        with DB() as db:
            authorized(db, aid, t, True, qq)
    except Problem:
        return
    scopes = (g if group else c).policy.get("scopes", [])
    if first and a.policy.get("first_reply") and "welcome" in scopes:
        await send(
            aid,
            t,
            a.policy["first_reply"],
            source="welcome",
            key="first/" + key,
            origin=qq,
        )
        return
    strategy = a.ai.get("strategy", "private")
    if (
        a.ai.get("enabled")
        and "ai" in scopes
        and text
        and (
            strategy == "all"
            or (strategy == "mention" and (not group or mention))
            or (strategy == "private" and not group)
        )
    ):
        hub.spawn(auto_answer(aid, qq, group, t, ctx))


async def auto_answer(aid, qq, group, t, ctx):
    async with hub.lock("ai", aid, group, qq):
        try:
            if not account(aid).ai.get("enabled"):
                return
            with DB() as db:
                authorized(db, aid, t, True, qq, "ai")
                if db.scalar(
                    select(Ticket.id)
                    .filter_by(account=aid, kind="human", qq=qq, group=group, status="pending")
                    .limit(1)
                ):
                    return
            reply = await answer(aid, ctx["text"], qq, group)
            with DB() as db:
                if db.scalar(
                    select(Ticket.id)
                    .filter_by(account=aid, kind="human", qq=qq, group=group, status="pending")
                    .limit(1)
                ) or not account(aid).ai.get("enabled"):
                    return
            await send(aid, t, reply, source="ai", key="ai/" + ctx["id"], origin=qq)
        except Exception as ex:
            log("ai", error_text(ex), aid, "warning")
            add_ticket(
                aid,
                "human",
                qq=qq,
                group=group,
                body="AI 回复未完成 · " + error_text(ex),
            )
