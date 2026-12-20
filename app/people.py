import asyncio
import csv
import io

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import ValidationError
from sqlalchemy import func, or_, select, update

from . import onebot
from .auth import admin, current, staff
from .conversations import annotate_read, unread_filter
from .core import Problem, account, contact, error_text, hub, log, one, require, reveal, terms
from .db import DB, Contact, Log, Message, Ticket, close_contact_requests, now
from .delivery import send
from .schemas import (
    QQ,
    ContactIn,
    ContactOrganization,
    ContactPolicy,
    Decision,
    Kind,
    LevelLookup,
    SendIn,
    TicketIn,
)

router = APIRouter(prefix="/api")


def listing(db, stmt, page, size, hidden=()):
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    model = stmt.column_descriptions[0]["entity"]
    return {
        "total": total,
        "items": [
            v.fields(*hidden)
            for v in db.scalars(
                stmt.order_by(model.id.desc()).offset((page - 1) * size).limit(size)
            )
        ],
    }


def contacts_query(aid, kind, listed, q, consent, category, stage):
    stmt = select(Contact).filter_by(account=aid, kind=kind)
    if listed:
        stmt = stmt.where(Contact.listed.is_(True))
    if q:
        stmt = stmt.where(
            or_(
                *[
                    f.contains(q, autoescape=True)
                    for f in (
                        Contact.qq,
                        Contact.name,
                        Contact.alias,
                        Contact.category,
                        Contact.source,
                        Contact.notes,
                        Contact.tags.cast(Contact.name.type),
                    )
                ]
            )
        )
    for field, value in [
        (Contact.consent, consent),
        (Contact.category, category),
        (Contact.stage, stage),
    ]:
        if value:
            stmt = stmt.where(field == value)
    return stmt


@router.get("/accounts/{aid}/contact-summary")
def directory_summary(aid: int, kind: Kind = "user", listed: bool = True, u=Depends(current)):
    account(aid)
    with DB() as db:
        stmt = (
            select(Contact.consent, Contact.stage, func.count())
            .where(
                Contact.kind == kind,
                Contact.account == aid,
            )
            .group_by(Contact.consent, Contact.stage)
        )
        if listed or kind == "group":
            stmt = stmt.where(Contact.listed.is_(True))
        total = 0
        stages = {}
        consent = {}
        for state, stage, count in db.execute(stmt):
            total += count
            stages[stage] = stages.get(stage, 0) + count
            consent[state] = consent.get(state, 0) + count
        return {"total": total, "consent": consent, "stages": stages}


@router.post("/accounts/{aid}/contacts/organize")
async def organize(aid: int, data: ContactOrganization, u=Depends(staff)):
    """Modify only categorization, atomically. Organizing contacts never grants consent."""
    with DB.begin() as db:
        if db.get_bind().dialect.name == "sqlite":
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        stmt = (
            select(Contact)
            .where(Contact.account == aid, Contact.kind == data.kind, Contact.id.in_(data.ids))
            .order_by(Contact.id)
            .with_for_update()
        )
        if data.listed or data.kind == "group":
            stmt = stmt.where(Contact.listed.is_(True))
        rows = list(db.scalars(stmt))
        require(len(rows) == len(data.ids), "名单已变化，请刷新后重新选择。未更改任何记录。", 409)
        changed = 0
        removed = set(data.remove)
        for row in rows:
            tags = list(dict.fromkeys(t for t in [*row.tags, *data.add] if t not in removed))
            require(len(tags) <= 32, f"{row.qq} 将超过 32 个标签，未更改任何记录。")
            category = row.category if data.category is None else data.category
            if category != row.category or tags != row.tags:
                row.category = category
                row.tags = tags
                changed += 1
        subject = "群组" if data.kind == "group" else "联系人"
        db.add(
            Log(
                area="audit",
                account=aid,
                actor=u.name,
                body=f"批量整理{subject}，选中 {len(rows)} 条，更新 {changed} 条分组或标签",
            )
        )
    hub.push("contacts", aid)
    hub.push("logs", aid)
    return {"selected": len(rows), "changed": changed}


@router.get("/accounts/{aid}/contacts")
async def contacts(
    aid: int,
    kind: Kind = "user",
    listed: bool = False,
    q: str = "",
    consent: str = "",
    category: str = "",
    stage: str = "",
    page: int = Query(1, ge=1),
    size: int = Query(30, ge=1, le=500),
    u=Depends(current),
):
    with DB() as db:
        return listing(
            db,
            contacts_query(aid, kind, listed, q, consent, category, stage),
            page,
            size,
        )


@router.post("/accounts/{aid}/contacts")
async def create_contact(aid: int, data: ContactIn, u=Depends(staff)):
    account(aid)
    require(data.kind == "user", "群组只能通过同步添加")
    return save_contact(aid, None, data, u)


@router.put("/accounts/{aid}/contacts/{cid}")
async def edit_contact(aid: int, cid: int, data: ContactIn, u=Depends(staff)):
    return save_contact(aid, cid, data, u)


def save_contact(aid, cid, data, u):
    change = ""
    with DB.begin() as db:
        c = contact(db, aid, data.kind, data.qq)
        if cid is None:
            require(not c, "客户已存在，请编辑已有记录", 409)
            c = contact(db, aid, data.kind, data.qq, True)
        else:
            require(c and c.id == cid, "账号、联系人类型与编号不匹配")
        old_policy = ContactPolicy(**c.policy)
        scopes_changed = set(old_policy.scopes) != set(data.policy.scopes)
        require(data.consent != "allowed" or data.policy.scopes, "至少选择一个已授权的用途")
        if scopes_changed:
            require(u.role == "admin", "只有管理员可更改授权范围", 403)
        if c.consent != data.consent or c.proof != data.proof or scopes_changed:
            if data.consent == "allowed" or c.consent in ("blocked", "unsubscribed"):
                require(u.role == "admin", "只有管理员能登记授权或更改拒绝联系记录", 403)
                require(
                    data.proof
                    and (c.consent not in ("unsubscribed", "blocked") or data.proof != c.proof),
                    "请提供新的授权依据或变更原因",
                )
            change = f"{c.qq} 联系状态 {c.consent} → {data.consent}" + (
                " · " + ", ".join(data.policy.scopes) if data.consent == "allowed" else ""
            )
            c.consent_at = now()
        if c.kind == "group" and old_policy != data.policy:
            require(
                u.role == "admin",
                "仅管理员可修改群规则",
                403,
            )
            require(
                not data.policy.auto_approve or terms(data.policy.keywords),
                "自动审批需要关键词",
            )
            require(
                not data.policy.friend_trigger
                or (data.policy.automation and terms(data.policy.friend_trigger)),
                "启用群好友口令需要开启群自动化并填写有效口令",
            )
        c.policy = data.policy.model_dump() if c.kind == "group" else {"scopes": data.policy.scopes}
        if c.stage != data.stage:
            c.won_at = now() if data.stage == "won" else None
        for k, v in data.model_dump(exclude={"kind", "qq", "policy"}).items():
            setattr(c, k, v)
        if c.kind == "user" and c.consent in ("blocked", "unsubscribed"):
            if close_contact_requests(db, aid, c.qq):
                hub.push("tickets", aid)
        if c.kind == "group" and c.consent in ("blocked", "unsubscribed"):
            changed = db.execute(
                update(Ticket)
                .where(
                    Ticket.account == aid,
                    Ticket.status == "pending",
                    Ticket.group == c.qq,
                    Ticket.kind.in_(("join_group", "add_friend")),
                )
                .values(status="rejected", actor="系统", result="来源群已拒绝联系", handled=now())
            )
            if changed.rowcount:
                hub.push("tickets", aid)
    if change:
        log("consent", change, aid, actor=u.name)
    hub.push("contacts", aid)
    return c.fields()


@router.get("/accounts/{aid}/groups/{gid}/members")
async def members(aid: int, gid: QQ, u=Depends(staff)):
    with DB() as db:
        g = contact(db, aid, "group", gid)
        require(
            g and g.listed and g.consent not in ("blocked", "unsubscribed"), "当前无法访问此群", 403
        )
    peer = onebot.links.get(aid)
    data = await onebot.call(aid, "get_group_member_list", group_id=int(gid))
    require(peer is onebot.links.get(aid), "连接已变更，请刷新群成员", 409)
    require(isinstance(data, list), "无法获取群成员", 502)
    log("audit", f"查看群 {gid} 成员", aid, actor=u.name)
    states = {account(aid).qq: "self"}
    with DB() as db:
        for qq, listed, consent in db.execute(
            select(Contact.qq, Contact.listed, Contact.consent).filter_by(account=aid, kind="user")
        ):
            if consent in ("blocked", "unsubscribed"):
                states.setdefault(qq, "blocked")
            elif listed:
                states.setdefault(qq, "friend")
        for qq, subtype in db.execute(
            select(Ticket.qq, Ticket.subtype).filter_by(
                account=aid, kind="add_friend", status="pending"
            )
        ):
            states.setdefault(qq, subtype)
    rows = []
    for m in data:
        if not isinstance(m, dict) or str(m.get("group_id", gid)) != gid:
            continue
        qq = str(m.get("user_id", ""))
        if onebot.QQ.fullmatch(qq):
            item = {k: m.get(k) for k in ("user_id", "nickname", "card", "role", "join_time")}
            item["qq_level"] = onebot.qq_level(m)
            # Preserve long QQ identifiers across JavaScript's safe integer boundary.
            rows.append({**item, "user_id": qq, "relation": states.get(qq, "available")})
    onebot.remember_roster(peer, gid, rows)
    return rows


@router.post("/accounts/{aid}/groups/{gid}/member-levels")
async def member_levels(aid: int, gid: QQ, data: LevelLookup, u=Depends(staff)):
    """Read only selected, visible members. Never return or persist profile details."""
    numbers = data.numbers
    require(len(set(numbers)) == len(numbers), "请勿重复查询同一成员", 422)
    async with hub.lock("member-levels", aid):
        peer = onebot.links.get(aid)
        levels = onebot.levels_for(peer, gid)
        require(all(q in levels for q in numbers), "当前成员列表不可用，请刷新后再试", 409)
        with DB() as db:
            g = contact(db, aid, "group", gid)
            require(
                g and g.listed and g.consent not in ("blocked", "unsubscribed"),
                "当前无法访问此群",
                403,
            )
            blocked = set(
                db.scalars(
                    select(Contact.qq)
                    .filter_by(account=aid, kind="user")
                    .where(
                        Contact.qq.in_(numbers),
                        or_(
                            Contact.listed.is_(True),
                            Contact.consent.in_(("blocked", "unsubscribed")),
                        ),
                    )
                )
            )
        results = []
        for qq in numbers:
            require(
                onebot.links.get(aid) is peer and onebot.levels_for(peer, gid) is levels,
                "QQ 或群成员名单已变更，请刷新",
                409,
            )
            if qq in blocked:
                continue
            if levels[qq] is None:
                member = await onebot.member_info(aid, gid, qq)
                info = await onebot.complete_member_level(peer, member)
                require(onebot.links.get(aid) is peer, "QQ 连接已变更，请刷新", 409)
                levels[qq] = onebot.qq_level(info) if info is not None else None
            results.append({"user_id": qq, "qq_level": levels[qq]})
        return results


@router.get("/messages")
async def messages(
    aid: int | None = None,
    kind: str = "",
    target: str = "",
    qq: str = "",
    q: str = "",
    source: str = "",
    status: str = "",
    run_id: int | None = None,
    unread: bool = False,
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    u=Depends(current),
):
    stmt = select(Message)
    for field, value in [
        (Message.account, aid),
        (Message.kind, kind),
        (Message.target, target),
        (Message.source, source),
        (Message.status, status),
        (Message.run_id, run_id),
    ]:
        if value is not None and value != "":
            stmt = stmt.where(field == value)
    if qq:
        stmt = stmt.where(
            or_(
                (Message.kind == "user") & (Message.target == qq),
                Message.sender == qq,
                Message.member == qq,
                Message.thread_qq == qq,
            )
        )
    if q:
        stmt = stmt.where(
            or_(
                Message.body.contains(q, autoescape=True),
                Message.target == q,
                Message.sender == q,
                Message.name.contains(q, autoescape=True),
            )
        )
    with DB() as db:
        if unread:
            require(aid is not None, "查看未读消息需选择一个 QQ 账号")
            stmt = stmt.where(unread_filter(db, u.id, aid))
        result = listing(db, stmt, page, size)
        if aid is not None:
            annotate_read(db, u.id, aid, result["items"])
        return result


@router.post("/accounts/{aid}/send")
async def send_now(aid: int, data: SendIn, u=Depends(staff)):
    return await send(aid, data.target, data.body, data.image)


def csv_safe(text):
    value = str(text or "")
    if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\n", "\r")):
        return "'" + value
    return value


HEADERS = ["QQ", "姓名", "来源", "分组", "标签", "阶段", "备注", "联系状态", "授权依据"]


@router.get("/accounts/{aid}/customers.csv")
async def export_csv(aid: int, u=Depends(admin)):
    account(aid)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(HEADERS)
    with DB() as db:
        for c in db.scalars(select(Contact).filter_by(account=aid, kind="user")):
            writer.writerow(
                [
                    csv_safe(x)
                    for x in [
                        c.qq,
                        c.alias or c.name,
                        c.source,
                        c.category,
                        "|".join(c.tags),
                        c.stage,
                        c.notes,
                        c.consent,
                        c.proof,
                    ]
                ]
            )
    log("audit", "导出客户 CSV", aid, actor=u.name)
    return Response(
        buf.getvalue().encode("utf-8-sig"),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="customers-{aid}.csv"'},
    )


@router.post("/accounts/{aid}/customers.csv")
async def import_csv(aid: int, request: Request, u=Depends(admin)):
    account(aid)
    raw = await request.body()
    require(len(raw) <= 2_000_000, "CSV 超过 2 MB")
    count = skipped = 0
    try:
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
        require(reader.fieldnames and "QQ" in reader.fieldnames, "缺少 QQ 表头")
        with DB.begin() as db:
            for i, r in enumerate(reader, 2):
                require(i <= 5001, "单次导入不超过 5000 行")
                data = ContactIn(
                    qq=r["QQ"],
                    alias=r.get("姓名", ""),
                    source=r.get("来源") or "CSV",
                    category=r.get("分组", ""),
                    tags=[s for s in (r.get("标签") or "").split("|") if s],
                    stage=r.get("阶段") or "lead",
                    notes=r.get("备注", ""),
                )
                if contact(db, aid, "user", data.qq):
                    skipped += 1
                    continue
                values = data.model_dump(exclude={"consent", "policy", "proof"})
                if r.get("联系状态") in ("blocked", "unsubscribed"):
                    values.update(
                        consent=r["联系状态"],
                        proof="CSV 拒绝联系记录",
                        consent_at=now(),
                    )
                if data.stage == "won":
                    values["won_at"] = now()
                db.add(Contact(account=aid, **values))
                count += 1
    except (csv.Error, UnicodeError, ValidationError, TypeError, KeyError) as ex:
        raise Problem(f"CSV 第 {count + skipped + 2} 行格式或编码错误，本次未导入") from ex
    hub.push("contacts", aid)
    return {"count": count, "skipped": skipped}


@router.get("/tickets")
async def tickets(
    aid: int | None = None,
    kind: str = "",
    qq: str = "",
    status: str = "",
    page: int = Query(1, ge=1),
    size: int = Query(40, ge=1, le=200),
    u=Depends(current),
):
    stmt = select(Ticket)
    if aid is not None:
        stmt = stmt.where(Ticket.account == aid)
    if kind:
        stmt = stmt.where(Ticket.kind.in_(kind.split(",")))
    if qq:
        stmt = stmt.where(Ticket.qq == qq)
    if status:
        stmt = stmt.where(Ticket.status == status)
    with DB() as db:
        data = listing(db, stmt, page, size, ("flag",))
        for t in data["items"]:
            if t["kind"] == "add_friend" and t["status"] == "approved":
                c = contact(db, t["account"], "user", t["qq"])
                t["listed"] = bool(c and c.listed)
                t["consent"] = c.consent if c else "unknown"
                t["can_chat"] = bool(
                    c
                    and c.listed
                    and c.consent == "allowed"
                    and "manual" in c.policy.get("scopes", ["manual"])
                )
        return data


def add_ticket(aid, kind, **fields):
    with DB.begin() as db:
        ticket = Ticket(account=aid, kind=kind, **fields)
        db.add(ticket)
    hub.push("tickets", aid)
    return ticket


@router.post("/accounts/{aid}/tickets")
async def new_ticket(aid: int, data: TicketIn, u=Depends(staff)):
    account(aid)
    if data.kind == "invite":
        with DB() as db:
            c = contact(db, aid, "user", data.qq)
            g = contact(db, aid, "group", data.group)
            require(
                c
                and c.consent == "allowed"
                and "manual" in c.policy.get("scopes", ["manual"])
                and g
                and g.listed
                and g.consent == "allowed"
                and "manual" in g.policy.get("scopes", ["manual"]),
                "请确认客户与已加入群均已授权",
            )
    return add_ticket(aid, **data.model_dump()).fields("flag")


class ReviewUnconfirmed(Problem):
    """Don't resubmit requests which might have been processed remotely."""


async def process_request(t, approve):
    if t.kind not in ("friend_request", "group_request"):
        return
    require(t.flag, "缺少 QQ 申请凭据，请在 QQ 中核实")
    params = {"flag": reveal(t.flag), "approve": approve}
    if t.kind == "friend_request":
        action = "set_friend_add_request"
    else:
        require(t.subtype in ("add", "invite"), "无法识别入群申请类型")
        if t.subtype == "add":
            await onebot.member_info(t.account, t.group, account(t.account).qq, True)
        action = "set_group_add_request"
        params["sub_type"] = t.subtype
    if approve:
        with DB() as db:
            for kind, qq in [("user", t.qq), ("group", t.group)]:
                if qq:
                    record = contact(db, t.account, kind, qq)
                    require(
                        not record or record.consent not in ("blocked", "unsubscribed"),
                        "该群或申请人已拒绝联系",
                    )
    try:
        await onebot.call(t.account, action, **params)
    except (TimeoutError, onebot.ReplyLost) as ex:
        raise ReviewUnconfirmed("未收到审批回执，请先在 QQ 核实结果") from ex


async def resolve(tid, approve, note, actor):
    from .jobs import resume_flow

    async with hub.lock("ticket", tid):
        with DB.begin() as db:
            t = one(db, Ticket, tid)
            require(t.status == "pending", "工单已处理或正在处理中", 409)
            require(
                not approve or t.kind != "add_friend", "请等待新增好友通知或同步好友名单核验", 409
            )
            require(
                not approve or t.kind != "join_group", "请等待本人入群通知或同步群列表核验", 409
            )
            if approve and t.qq and t.kind in ("friend_request", "group_request", "invite"):
                c = contact(db, t.account, "user", t.qq)
                require(
                    not c or c.consent not in ("blocked", "unsubscribed"),
                    "客户已拒绝联系",
                )
            if approve and t.kind == "invite":
                g = contact(db, t.account, "group", t.group)
                require(
                    c
                    and c.consent == "allowed"
                    and g
                    and g.listed
                    and g.consent == "allowed"
                    and all("manual" in x.policy.get("scopes", ["manual"]) for x in (c, g)),
                    "客户或群授权已变更，不能确认邀请",
                )
            if approve and t.kind in ("invite", "favorite"):
                require(note, "请先在 QQ 客户端操作并登记处理结果")
            t.status = "processing"
        try:
            await process_request(t, approve)
            if t.kind == "review":
                await resume_flow(t.run_id, approve)
        except (asyncio.CancelledError, Exception) as ex:
            # A disconnected OneBot peer may cancel an automatic decision mid-flight.
            cancelled = isinstance(ex, asyncio.CancelledError)
            uncertain = isinstance(ex, ReviewUnconfirmed) or (
                cancelled and t.kind in ("friend_request", "group_request")
            )
            reason = "审批中断，请先在 QQ 核实结果" if cancelled and uncertain else error_text(ex)
            with DB.begin() as db:
                row = one(db, Ticket, tid)
                row.status = "unknown" if uncertain else "pending"
                row.result = reason
            log(
                "review",
                f"工单 #{tid} · " + reason,
                t.account,
                "warning",
                actor,
            )
            hub.push("tickets", t.account)
            raise
        with DB.begin() as db:
            t = one(db, Ticket, tid)
            t.status = "approved" if approve else "rejected"
            t.handled = now()
            t.result = note
            t.flag = None
            t.actor = actor
        log(
            "review",
            f"工单 #{tid} " + ("通过 / 完成" if approve else "已拒绝"),
            t.account,
            actor=actor,
        )
        hub.push("tickets", t.account)
        return t.fields("flag")


@router.post("/tickets/{tid}")
async def decide(tid: int, data: Decision, u=Depends(staff)):
    return await resolve(tid, data.approve, data.note, u.name)
