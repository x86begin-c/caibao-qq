import asyncio
import hmac
import re
from datetime import date, datetime, time
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import and_, case, distinct, func, or_, select

from . import icalingua, napcat_friends, onebot
from .auth import admin, current, staff
from .core import hub, log, one, public_account, require, reveal, seal
from .db import (
    DB,
    TZ,
    Account,
    Contact,
    IcalinguaBinding,
    Job,
    Knowledge,
    Log,
    Message,
    NapCatBinding,
    Run,
    Template,
    Ticket,
    backup,
    backup_files,
    engine,
    now,
    today,
)
from .delivery import OUTGOING_STATUSES
from .people import listing
from .schemas import AccountIn, KnowledgeIn, TemplateIn

router = APIRouter(prefix="/api")


@router.get("/accounts")
async def accounts(u=Depends(current)):
    with DB() as db:
        return [
            {
                **public_account(a, u.role == "admin"),
                "connected": a.id in onebot.links,
                "paired": binding is not None or local is not None,
                "protocol": "icalingua" if local else "napcat",
                "friend_applications": "icalingua"
                if local
                else "napcat"
                if napcat_friends.channel(binding)
                else "manual",
                "group_chats": bool(
                    binding and binding.configured and napcat_friends.group_pipe(binding.endpoint)
                ),
                "group_applications": "icalingua"
                if local
                else "napcat"
                if binding and binding.configured
                else "manual",
                "qq_version": binding.qq_version if binding else "",
                "personal_verified": bool(
                    (local or (binding and binding.configured))
                    and a.online
                    and a.id in onebot.links
                    and onebot.links[a.id].ready
                ),
            }
            for a, binding, local in db.execute(
                select(Account, NapCatBinding, IcalinguaBinding)
                .outerjoin(NapCatBinding)
                .outerjoin(IcalinguaBinding)
                .order_by(Account.id)
            )
        ]


@router.get("/accounts/{aid}/capabilities")
async def observations(aid: int, u=Depends(current)):
    with DB() as db:
        one(db, Account, aid)
        local = db.get(IcalinguaBinding, aid)
    peer = onebot.links.get(aid)
    return [
        {"action": action, **(peer.replies.get(action, {}) if peer else {})}
        for action in sorted(icalingua.ACTIONS if local else onebot.ACTIONS)
    ]


def store_account(data, aid=None):
    require(
        not data.token or re.fullmatch(r"[!-~]{16,256}", data.token),
        "令牌需要 16 到 256 个无空格 ASCII 字符",
    )
    with DB.begin() as db:
        if data.token:
            for ident, t in db.execute(select(Account.id, Account.token)):
                require(
                    ident == aid or not hmac.compare_digest(reveal(t), data.token),
                    "每个账号应使用不同令牌",
                )
        if aid:
            a = one(db, Account, aid)
            require(a.qq == data.qq, "不能修改绑定的 QQ 号")
            if db.get(NapCatBinding, aid) or db.get(IcalinguaBinding, aid):
                require(not data.token, "扫码账号由系统管理通信令牌，请通过重新扫码修复连接")
                require(data.login_url == a.login_url, "扫码账号无需设置外部登录页")
        else:
            require(data.token, "请填写协议端令牌")
            require(
                not db.scalar(select(Account.id).filter_by(qq=data.qq)),
                "已绑定此账号",
                409,
            )
            a = Account(qq=data.qq)
            db.add(a)
        if data.token:
            a.token = seal(data.token)
        a.login_url = data.login_url
        a.policy = data.policy.model_dump()
        a.label = data.label[:80]
    hub.push("accounts", a.id)
    return public_account(a, True)


@router.post("/accounts")
async def add_account(data: AccountIn, u=Depends(admin)):
    return store_account(data)


@router.put("/accounts/{aid}")
async def update_account(aid: int, data: AccountIn, u=Depends(admin)):
    result = store_account(data, aid)
    if data.token and aid in onebot.links:
        await onebot.links[aid].close()
    return result


@router.post("/accounts/{aid}/connection/{action}")
async def connection(aid: int, action: Literal["start", "stop", "reconnect"], u=Depends(admin)):
    with DB.begin() as db:
        a = one(db, Account, aid)
        a.enabled = action != "stop"
        if action != "start":
            a.online = False
    local = await icalingua.control(aid, action)
    if not local and action != "start" and aid in onebot.links:
        await onebot.links[aid].close()
    log(
        "connection",
        {
            "stop": "已停止接入",
            "reconnect": "已请求协议端重新握手",
            "start": "已开启接入，等待连接",
        }[action],
        aid,
        actor=u.name,
    )
    hub.push("accounts", aid)
    return {"ok": True}


@router.post("/accounts/{aid}/sync/{kind}")
async def sync(aid: int, kind: Literal["user", "group"], u=Depends(staff)):
    return await onebot.sync(aid, kind)


@router.get("/templates")
async def templates(u=Depends(current)):
    with DB() as db:
        return [
            dict(
                id=i,
                name=name,
                kind=kind,
                body=body,
                created=created,
                has_image=has_image,
            )
            for i, name, kind, body, created, has_image in db.execute(
                select(
                    Template.id,
                    Template.name,
                    Template.kind,
                    Template.body,
                    Template.created,
                    Template.image != "",
                ).order_by(Template.id.desc())
            )
        ]


@router.get("/templates/{tid}")
async def read_template(tid: int, u=Depends(current)):
    with DB() as db:
        return one(db, Template, tid).fields()


@router.get("/knowledge")
async def knowledge(
    aid: int | None = None,
    reply_only: bool = False,
    q: str = "",
    page: int = Query(1, ge=1),
    size: int = Query(40, ge=1, le=200),
    u=Depends(current),
):
    stmt = select(Knowledge)
    if reply_only:
        stmt = stmt.where(Knowledge.active.is_(True))
        if aid is None:
            stmt = stmt.where(Knowledge.account.is_(None))
    if aid is not None:
        stmt = stmt.where(or_(Knowledge.account == aid, Knowledge.account.is_(None)))
    if q:
        stmt = stmt.where(
            or_(
                Knowledge.title.contains(q, autoescape=True),
                Knowledge.category.contains(q, autoescape=True),
                Knowledge.content.contains(q, autoescape=True),
            )
        )
    with DB() as db:
        return listing(db, stmt, page, size)


def persist(model, data, pk=None):
    with DB.begin() as db:
        if model is Knowledge and data.account is not None:
            one(db, Account, data.account)
        obj = one(db, model, pk) if pk else model()
        for k, v in data.model_dump().items():
            setattr(obj, k, v)
        db.add(obj)
    hub.push(model.__tablename__)
    return {"id": obj.id}


@router.post("/templates")
async def new_template(data: TemplateIn, u=Depends(staff)):
    return persist(Template, data)


@router.put("/templates/{tid}")
async def update_template(tid: int, data: TemplateIn, u=Depends(staff)):
    return persist(Template, data, tid)


@router.post("/knowledge")
async def new_knowledge(data: KnowledgeIn, u=Depends(staff)):
    return persist(Knowledge, data)


@router.put("/knowledge/{kid}")
async def update_knowledge(kid: int, data: KnowledgeIn, u=Depends(staff)):
    return persist(Knowledge, data, kid)


@router.delete("/templates/{pk}")
async def delete_template(pk: int, u=Depends(staff)):
    with DB.begin() as db:
        db.delete(one(db, Template, pk))
    hub.push("templates")
    return {"ok": True}


@router.delete("/knowledge/{pk}")
async def delete_knowledge(pk: int, u=Depends(staff)):
    with DB.begin() as db:
        db.delete(one(db, Knowledge, pk))
    hub.push("knowledge")
    return {"ok": True}


@router.get("/logs")
async def logs(
    aid: int | None = None,
    area: str = "",
    level: str = "",
    q: str = "",
    page: int = Query(1, ge=1),
    size: int = Query(40, ge=1, le=200),
    u=Depends(current),
):
    stmt = select(Log)
    if aid is not None:
        stmt = stmt.where(Log.account == aid)
    if area:
        stmt = stmt.where(Log.area == area)
    if level:
        stmt = stmt.where(Log.level == level)
    if q:
        stmt = stmt.where(
            or_(
                Log.body.contains(q, autoescape=True),
                Log.actor.contains(q, autoescape=True),
            )
        )
    with DB() as db:
        return listing(db, stmt, page, size)


@router.get("/backups")
async def backups(u=Depends(admin)):
    return [
        {"name": p.name, "size": p.stat().st_size, "created": int(p.stat().st_mtime)}
        for p in backup_files()
    ]


async def take_backup():
    async with hub.lock("backup"):
        try:
            name = await asyncio.to_thread(backup)
        except Exception:
            log("system", "备份失败，请检查存储空间及数据库类型", level="error")
            raise
        log("system", "数据库备份完成 · " + name)
        return {"name": name}


@router.post("/backups")
async def make_backup(u=Depends(admin)):
    require(engine.dialect.name == "sqlite", "非 SQLite 数据库请使用数据库原生备份")
    return await take_backup()


def count_if(*conditions):
    return func.count(case((and_(*conditions), 1)))


def day_num(field, start):
    return (field - start).self_group().op("/")(86400)


@router.get("/account-usage")
def account_usage(u=Depends(current)):
    """Live monitor, scoped per QQ. Do not expose tokens, recipients or message bodies."""
    timestamp = now()
    midnight = today()
    with DB() as db:
        result = {
            aid: dict(minute=0, day=0, unknown=0, friends=0, groups=0, active=0)
            for aid in db.scalars(select(Account.id))
        }
        for aid, minute, day, unknown in db.execute(
            select(
                Message.account,
                count_if(Message.created > timestamp - 60),
                count_if(Message.created >= midnight),
                count_if(Message.created >= midnight, Message.status == "unknown"),
            )
            .where(
                Message.direction == "out",
                Message.status.in_(OUTGOING_STATUSES),
                Message.created >= min(timestamp - 60, midnight),
            )
            .group_by(Message.account)
        ):
            if aid in result:
                result[aid].update(minute=minute, day=day, unknown=unknown)
        for aid, friends, groups in db.execute(
            select(
                Contact.account, count_if(Contact.kind == "user"), count_if(Contact.kind == "group")
            )
            .where(Contact.listed.is_(True))
            .group_by(Contact.account)
        ):
            if aid in result:
                result[aid].update(friends=friends, groups=groups)
        for aid, count in db.execute(
            select(Job.account, func.count()).where(Job.state == "active").group_by(Job.account)
        ):
            if aid in result:
                result[aid]["active"] = count
        return {"accounts": result, "ts": timestamp}


@router.get("/stats")
def stats(
    aid: int | None = Query(None, ge=1),
    days: int = Query(7, ge=1, le=90),
    end: date | None = None,
    compare: bool = False,
    u=Depends(current),
):
    """Daily events are historical. Directory size and connection state are live snapshots."""
    midnight = today()
    end_day = midnight
    if end is not None:
        require(
            date(1971, 1, 1) <= end <= datetime.fromtimestamp(midnight, TZ).date(),
            "结束日期超出范围",
        )
        end_day = int(datetime.combine(end, time.min, TZ).timestamp())
    # One bounded scan covers both windows. A half-open interval includes every
    # second in the final Shanghai calendar day, including 23:59:59.
    stop = end_day + 86400
    periods = days * (2 if compare else 1)
    start = stop - 86400 * periods
    trend = []
    for i in range(periods):
        day = datetime.fromtimestamp(start + i * 86400, TZ)
        trend.append(
            {
                "day": day.date().isoformat(),
                "date": day.strftime("%m-%d"),
                "sent": 0,
                "in": 0,
                "consult": 0,
                "ai": 0,
                "won": 0,
                "new": 0,
                "joined": 0,
                "success": 0,
                "failed": 0,
            }
        )

    def scoped(model):
        return [] if aid is None else [model.account == aid]

    with DB() as db:
        accts = select(func.count(Account.id), count_if(Account.online.is_(True)))
        if aid is not None:
            accts = accts.where(Account.id == aid)
        total, online = db.execute(accts).one()
        user = Contact.kind == "user"
        listed = Contact.listed.is_(True)
        friends, groups, new, leads, won, allowed, members = db.execute(
            select(
                count_if(user, listed),
                count_if(Contact.kind == "group", listed),
                count_if(user, Contact.joined >= midnight, Contact.joined < midnight + 86400),
                count_if(user),
                count_if(user, Contact.stage == "won"),
                count_if(user, Contact.consent == "allowed"),
                func.coalesce(
                    func.sum(
                        case((and_(Contact.kind == "group", listed), Contact.members), else_=0)
                    ),
                    0,
                ),
            ).where(*scoped(Contact))
        ).one()
        for field, key in [
            (Contact.won_at, "won"),
            (Contact.created, "new"),
            (Contact.joined, "joined"),
        ]:
            day = day_num(field, start)
            for d, n in db.execute(
                select(day, func.count())
                .where(*scoped(Contact), user, field >= start, field < stop)
                .group_by(day)
            ):
                trend[int(d)][key] = n
        day = day_num(Message.created, start)
        inbound = Message.direction == "in"
        sent = Message.status == "sent"
        for d, ins, outs, consult, ai in db.execute(
            select(
                day,
                count_if(inbound),
                count_if(sent),
                func.count(distinct(case((inbound, Message.sender)))),
                count_if(sent, Message.source == "ai"),
            )
            .where(
                *scoped(Message),
                Message.created >= start,
                Message.created < stop,
            )
            .group_by(day)
        ):
            trend[int(d)].update({"in": ins, "sent": outs, "consult": consult, "ai": ai})
        day = day_num(Run.created, start)
        for d, succeeded, failed in db.execute(
            select(day, count_if(Run.state == "success"), count_if(Run.state == "failed"))
            .join(Job, Job.id == Run.job_id)
            .where(*scoped(Job), Run.created >= start, Run.created < stop)
            .group_by(day)
        ):
            trend[int(d)].update(success=succeeded, failed=failed)
        current_period = trend[-days:]
        active = db.scalar(select(func.count(Job.id)).where(*scoped(Job), Job.state == "active"))
        pending = db.scalar(
            select(func.count(Ticket.id)).where(*scoped(Ticket), Ticket.status == "pending")
        )
        due = db.scalar(
            select(func.count(Ticket.id)).where(
                *scoped(Ticket), Ticket.status == "pending", Ticket.due <= now()
            )
        )
        return dict(
            total=total,
            online=online,
            friends=friends,
            groups=groups,
            group_members=members,
            new_friends=new,
            leads=leads,
            won=won,
            allowed=allowed,
            trend=current_period,
            previous=trend[:-days],
            since=stop - days * 86400,
            until=stop,
            success=sum(item["success"] for item in current_period),
            failed=sum(item["failed"] for item in current_period),
            active=active,
            pending=pending,
            due=due,
            database=engine.dialect.name,
            scheduler=bool(hub.scheduler and hub.scheduler.running),
            started=hub.started,
            ts=now(),
        )
