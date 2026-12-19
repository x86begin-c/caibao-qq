"""Conversation inbox. No read operations here change the state on QQ."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import and_, case, exists, func, or_, select

from .auth import current
from .core import Problem, account, contact, hub, one, require
from .db import DB, Contact, ConversationRead, Message, MessageRead
from .delivery import authorized
from .schemas import QQ, Kind, MessageMark, Target

router = APIRouter(prefix="/api/accounts/{aid}")


def read_position(db, user_id, aid):
    position = db.get(MessageRead, (user_id, aid))
    return position.last_id if position else 0


def unread_filter(db, user_id, aid, last=None):
    if last is None:
        last = read_position(db, user_id, aid)
    seen = exists().where(
        ConversationRead.user_id == user_id,
        ConversationRead.account == aid,
        ConversationRead.kind == Message.kind,
        ConversationRead.target == Message.target,
        ConversationRead.last_id >= Message.id,
    )
    return and_(Message.direction == "in", Message.id > last, ~seen)


def annotate_read(db, user_id, aid, items):
    if not items:
        return
    floor = read_position(db, user_id, aid)
    local = {
        (m.kind, m.target): m.last_id
        for m in db.scalars(
            select(ConversationRead)
            .filter_by(user_id=user_id, account=aid)
            .where(ConversationRead.target.in_({r["target"] for r in items}))
        )
    }
    for row in items:
        position = max(floor, local.get((row["kind"], row["target"]), 0))
        row["unread"] = row["direction"] == "in" and row["id"] > position


@router.get("/unread")
def unread_summary(aid: int, u=Depends(current)):
    account(aid)
    with DB() as db:
        last = read_position(db, u.id, aid)
        count, through = db.execute(
            select(func.count(Message.id), func.max(Message.id)).where(
                Message.account == aid, unread_filter(db, u.id, aid, last)
            )
        ).one()
    return {"count": count, "through": through or last, "last": last}


def advance(aid, user_id, through, kind=None, target=None):
    """Accept only an inbound message from this account and this exact conversation."""
    keys = {"user_id": user_id, "account": aid}
    model = MessageRead
    with DB.begin() as db:
        message = one(db, Message, through)
        require(message.account == aid and message.direction == "in", "请核对接收消息的账号和方向")
        if kind is not None:
            require(message.kind == kind and message.target == target, "已读位置与会话不符")
            model = ConversationRead
            keys.update(kind=kind, target=target)
        if db.get_bind().dialect.name == "postgresql":
            from sqlalchemy.dialects.postgresql import insert
        else:
            from sqlalchemy.dialects.sqlite import insert
        stmt = insert(model).values(**keys, last_id=through)
        changed = db.execute(
            stmt.on_conflict_do_update(
                index_elements=list(keys),
                set_={"last_id": through},
                where=model.last_id < through,
            )
        ).rowcount
    if changed:
        hub.push("reads", aid)


@router.post("/read")
async def mark_read(aid: int, data: MessageMark, u=Depends(current)):
    advance(aid, u.id, data.through)
    return unread_summary(aid, u)


@router.post("/conversations/{kind}/{target}/read")
async def mark_conversation(
    aid: int, kind: Kind, target: QQ, data: MessageMark, u=Depends(current)
):
    advance(aid, u.id, data.through, kind, target)
    return unread_summary(aid, u)


def title(kind, target, person, latest):
    if person and (person.alias or person.name):
        return person.alias or person.name
    if kind == "user" and latest and latest.name:
        return latest.name
    return ("群 " if kind == "group" else "QQ ") + target


def directory_join():
    return and_(
        Contact.account == Message.account,
        Contact.kind == Message.kind,
        Contact.qq == Message.target,
    )


@router.get("/conversations")
def conversations(
    aid: int,
    kind: Kind | None = None,
    unread: bool = False,
    q: str = Query("", max_length=100),
    before: int | None = Query(None, ge=1, le=2**63 - 1),
    size: int = Query(30, ge=1, le=100),
    u=Depends(current),
):
    account(aid)
    with DB() as db:
        # Aggregate before paging. Querying before the cutoff in WHERE would make
        # the same active conversation reappear on every page of older results.
        latest = func.max(Message.id)
        count = func.count(case((unread_filter(db, u.id, aid), 1)))
        stmt = (
            select(latest.label("last"), count.label("unread"))
            .where(Message.account == aid)
            .group_by(Message.kind, Message.target)
        )
        if kind:
            stmt = stmt.where(Message.kind == kind)
        if before is not None:
            stmt = stmt.having(latest < before)
        if unread:
            stmt = stmt.having(count > 0)
        if term := q.strip():
            # Filter whole conversations, not individual messages. A match on an
            # old nickname must not change the preview or erase newer unread items.
            match = or_(
                Message.target.contains(term, autoescape=True),
                Contact.alias.contains(term, autoescape=True),
                Contact.name.contains(term, autoescape=True),
                and_(Message.kind == "user", Message.name.contains(term, autoescape=True)),
            )
            stmt = stmt.outerjoin(Contact, directory_join()).having(
                func.count(case((match, 1))) > 0
            )
        page = stmt.order_by(latest.desc()).limit(size + 1).subquery()
        rows = db.execute(
            select(Message, Contact, page.c.unread)
            .join(page, page.c.last == Message.id)
            .outerjoin(Contact, directory_join())
            .order_by(Message.id.desc())
        ).all()
        items = [
            dict(
                kind=m.kind,
                target=m.target,
                name=title(m.kind, m.target, person, m),
                unread=number,
                last=m.id,
                created=m.created,
                direction=m.direction,
                author=m.name if m.direction == "in" else "",
                preview=m.body[:140] if m.body else "",
                image=m.image,
                status=m.status,
            )
            for m, person, number in rows[:size]
        ]
        return {"items": items, "more": len(rows) > size}


@router.get("/conversations/{kind}/{target}")
def history(
    aid: int,
    kind: Kind,
    target: QQ,
    before: int | None = Query(None, ge=1, le=2**63 - 1),
    size: int = Query(40, ge=1, le=100),
    u=Depends(current),
):
    current_account = account(aid)
    with DB() as db:
        peer = contact(db, aid, kind, target)
        channel = [Message.account == aid, Message.kind == kind, Message.target == target]
        stmt = select(Message).where(*channel)
        if before is not None:
            stmt = stmt.where(Message.id < before)
        page = list(db.scalars(stmt.order_by(Message.id.desc()).limit(size + 1)))
        require(page or peer or before, "找不到该会话", 404)
        items = [m.fields("key", "fingerprint") for m in reversed(page[:size])]
        position = db.get(ConversationRead, (u.id, aid, kind, target))
        floor = max(read_position(db, u.id, aid), position.last_id if position else 0)
        for item in items:
            item["unread"] = item["direction"] == "in" and item["id"] > floor
        # A delayed confirmation must never acknowledge messages arriving after this fetch.
        count, through = db.execute(
            select(func.count(), func.max(Message.id)).where(
                *channel,
                Message.direction == "in",
                Message.id > floor,
                Message.id <= page[0].id if page else False,
            )
        ).one()
        blocked = ""
        if u.role == "viewer":
            blocked = "当前为只读成员"
        elif not current_account.enabled or not current_account.online:
            blocked = "当前 QQ 账号离线"
        else:
            try:
                authorized(db, aid, Target(kind=kind, qq=target), scope="manual")
            except Problem as exc:
                blocked = {
                    "blocked": "该联系人已拒绝联系",
                    "unsubscribed": "该联系人已退订",
                    "unknown": "尚未获得联系授权",
                }.get(peer.consent if peer else "unknown", str(exc))
        return dict(
            items=items,
            more=len(page) > size,
            kind=kind,
            target=target,
            name=title(kind, target, peer, page[0] if page else None),
            consent=peer.consent if peer else "unknown",
            listed=bool(peer and peer.listed),
            blocked=blocked,
            unread=count,
            read_through=floor,
            through=through or 0,
        )
