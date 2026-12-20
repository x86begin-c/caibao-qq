"""Group friend requests are user-mediated. Only actual QQ evidence closes a request."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from . import onebot
from .auth import admin, staff
from .core import account, contact, hub, log, one, require
from .db import DB, Contact, Ticket, now
from .people import contacts_query
from .schemas import QQ, GroupFriendIn, Kind

router = APIRouter(prefix="/api")


def check_group(db, aid, group):
    g = contact(db, aid, "group", group)
    require(
        g and g.listed and g.consent not in ("blocked", "unsubscribed"),
        "此群不可用或已拒绝联系",
        403,
    )


def check_member(db, aid, group, qq):
    check_group(db, aid, group)
    return check_friend(db, aid, qq)


def check_friend(db, aid, qq):
    c = contact(db, aid, "user", qq)
    require(not c or c.consent not in ("blocked", "unsubscribed"), "对方拒绝联系或已退订", 403)
    require(not c or not c.listed, "已经是好友，请直接查看好友记录", 409)
    return c


@router.post("/accounts/{aid}/groups/{gid}/friends")
async def group_friend(aid: int, gid: QQ, data: GroupFriendIn, u=Depends(staff)):
    """Prepare a single, auditable hand-off to QQ. Never forge a friend flag."""
    qq = data.qq
    require(account(aid).qq != qq, "不能添加当前账号自己")

    def check(db):
        c = check_member(db, aid, gid, qq)
        pending = db.scalar(
            select(Ticket.id).filter_by(account=aid, kind="add_friend", qq=qq, status="pending")
        )
        require(not pending, "已在添加记录中，请先检查原申请", 409)
        return c

    with DB() as db:
        check(db)
    info = await onebot.member_info(aid, gid, qq)
    with DB.begin() as db:
        c = check(db)
        if not c:
            c = contact(db, aid, "user", qq, True, source="群成员 · " + gid)
            c.name = str(info.get("card") or info.get("nickname") or qq)[:100]
        t = Ticket(
            account=aid,
            kind="add_friend",
            qq=qq,
            group=gid,
            subtype="prepared",
            body=data.verification,
            actor=u.name,
        )
        db.add(t)
    log("review", f"登记从群 {gid} 添加好友 {qq} · 待在 QQ 中操作", aid, actor=u.name)
    hub.push("contacts", aid)
    hub.push("tickets", aid)
    return t.fields("flag")


@router.post("/tickets/{tid}/submitted")
async def submitted(tid: int, u=Depends(staff)):
    with DB.begin() as db:
        t = one(db, Ticket, tid)
        require(
            t.kind in ("add_friend", "join_group")
            and t.status == "pending"
            and t.subtype == "prepared",
            "该条记录已更新，请刷新",
            409,
        )
        if t.kind == "add_friend":
            if t.group:
                check_group(db, t.account, t.group)
            check_friend(db, t.account, t.qq)
        else:
            g = contact(db, t.account, "group", t.group)
            require(
                not g or (not g.listed and g.consent not in ("blocked", "unsubscribed")),
                "已经加入此群或群在拒绝联系名单中",
                409,
            )
        t.subtype = "submitted"
        t.result = "已在 QQ 提交，等待对方通过"
        t.actor = u.name
    log("review", f"申请 #{tid} 已登记手工提交", t.account, actor=u.name)
    hub.push("tickets", t.account)
    return t.fields("flag")


@router.post("/tickets/{tid}/manual-consent")
async def record_manual_consent(tid: int, u=Depends(admin)):
    """An administrator must attest consent for a conversation separately from friendship."""
    with DB.begin() as db:
        t = one(db, Ticket, tid)
        require(t.kind == "add_friend" and t.status == "approved", "好友关系尚未通过 QQ 核验", 409)
        c = contact(db, t.account, "user", t.qq)
        require(
            c and c.listed and c.consent == "unknown",
            "无法登记，请在好友详情中核对当前联系状态",
            409,
        )
        c.consent = "allowed"
        c.consent_at = now()
        c.policy = {"scopes": ["manual"]}
        c.proof = f"群好友记录 #{tid} · {u.name} 确认对方已同意人工私聊"
    log("consent", f"{c.qq} 登记人工私聊许可 · 群好友记录 #{tid}", t.account, actor=u.name)
    hub.push("contacts", t.account)
    return {"ok": True}


@router.get("/accounts/{aid}/audience")
def audience(
    aid: int,
    kind: Kind = "user",
    q: str = "",
    category: str = "",
    tag: str = "",
    stage: str = "",
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    u=Depends(staff),
):
    """Provide a preview only. Saving and sending both recheck grants using current records."""
    account(aid)
    stmt = contacts_query(aid, kind, True, q, "", "", "")
    stmt = stmt.with_only_columns(
        Contact.qq,
        Contact.name,
        Contact.alias,
        Contact.category,
        Contact.tags,
        Contact.stage,
        Contact.consent,
        Contact.policy,
    ).order_by(Contact.id.desc())
    items = []
    total = excluded = 0
    categories = set()
    tags = set()
    with DB() as db:
        for c in db.execute(stmt.execution_options(yield_per=500)):
            permitted = (
                c.consent == "allowed"
                and "job" in c.policy.get("scopes", [])
                and (kind == "user" or c.policy.get("automation"))
            )
            if permitted:
                if c.category:
                    categories.add(c.category)
                tags.update(c.tags)
            if (
                (category and category != c.category)
                or (tag and tag not in c.tags)
                or (stage and c.stage != stage)
            ):
                continue
            if not permitted:
                excluded += 1
                continue
            total += 1
            if (page - 1) * size < total <= page * size:
                items.append(
                    dict(
                        qq=c.qq,
                        kind=kind,
                        name=c.alias or c.name or c.qq,
                        category=c.category,
                        tags=c.tags,
                        stage=c.stage,
                    )
                )
    return dict(
        items=items,
        total=total,
        excluded=excluded,
        categories=sorted(categories),
        tags=sorted(tags),
    )
