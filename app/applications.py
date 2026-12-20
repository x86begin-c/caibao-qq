"""QQ request inbox, inbound approval rules and verified outbound hand-offs.

Preparing a list never dispatches add requests. Inbound decisions always use the original
encrypted flag, the per-ticket lock and the same role checks as individual decisions.
"""

import asyncio
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field
from sqlalchemy import and_, func, or_, select

from . import friend_cooldown, onebot
from .auth import admin, current, staff
from .core import Problem, account, contact, error_text, hub, log, matches, one, require, terms
from .db import (
    DB,
    Account,
    Contact,
    FriendTask,
    FriendTaskItem,
    IcalinguaBinding,
    MemberRequirement,
    Ticket,
    now,
    today,
)
from .outreach import check_group
from .people import ReviewUnconfirmed, resolve
from .schemas import (
    QQ,
    ApplicationBatch,
    ContactPolicy,
    Decision,
    Form,
    FriendRule,
    Policy,
    ReviewBatch,
    Small,
)

router = APIRouter(prefix="/api")
INBOUND = ("friend_request", "group_request")
OUTBOUND = ("add_friend", "join_group")
BLOCKED = ("blocked", "unsubscribed")


def friend_rule(policy):
    values = {k: v for k, v in policy.items() if k in FriendRule.model_fields}
    # Before 1.6 a nonempty keyword list implicitly enabled this rule.
    if "friend_mode" not in values and not terms(values.get("friend_keywords")):
        values["friend_mode"] = "off"
    return FriendRule(**values)


def auto_count(db, aid):
    return db.scalar(
        select(func.count(Ticket.id))
        .filter_by(account=aid, kind="friend_request", actor="系统", status="approved")
        .where(Ticket.handled >= today(), Ticket.result.startswith("自动审批"))
    )


def evaluate(rule, text, used):
    if rule.friend_mode == "off":
        return False, "已选择人工审核"
    if matches(rule.friend_exclude, text):
        return False, "命中排除词，转人工审核"
    if rule.friend_daily and used >= rule.friend_daily:
        return False, "今日自动审批已达上限"
    if rule.friend_mode == "all":
        return True, "接收全部好友申请"
    if rule.friend_mode == "exact":
        if text.strip().casefold() in terms(rule.friend_keywords):
            return True, "完整验证语匹配"
    elif matches(rule.friend_keywords, text):
        return True, "关键词匹配"
    return False, "未命中验证语，转人工审核"


async def auto_friend(aid, ticket):
    async with hub.lock("auto-friend", aid):
        with DB() as db:
            rule = friend_rule(one(db, Account, aid).policy)
            used = auto_count(db, aid) if rule.friend_daily else 0
        matched, reason = evaluate(rule, ticket.body, used)
        if matched:
            await resolve(ticket.id, True, "自动审批 · " + reason, "系统")


@router.get("/accounts/{aid}/friend-rule")
def get_rule(aid: int, u=Depends(admin)):
    with DB() as db:
        return dict(rule=friend_rule(one(db, Account, aid).policy), used=auto_count(db, aid))


@router.put("/accounts/{aid}/friend-rule")
async def save_rule(aid: int, data: FriendRule, u=Depends(admin)):
    if data.friend_mode in ("exact", "keywords"):
        require(terms(data.friend_keywords), "请填写至少一条有效的验证语")
    with DB.begin() as db:
        a = one(db, Account, aid)
        a.policy = Policy(**{**a.policy, **data.model_dump()}).model_dump()
    log("review", "更新好友自动审批规则", aid, actor=u.name)
    hub.push("accounts", aid)
    return data


class Trial(FriendRule):
    text: str = Field(max_length=1000)


@router.post("/accounts/{aid}/friend-rule/preview")
def preview_rule(aid: int, data: Trial, u=Depends(admin)):
    account(aid)
    with DB() as db:
        matched, reason = evaluate(data, data.text, auto_count(db, aid))
    return {"matched": matched, "reason": reason}


def group_opt_in(db, account_id, group, customer, text):
    """Exact opt-in from a visible group message only. Creates no contact grant."""
    if not (
        group and group.listed and group.consent == "allowed" and group.policy.get("automation")
    ):
        return False
    if (
        customer.listed
        or customer.consent in BLOCKED
        or text.strip().casefold() not in terms(group.policy.get("friend_trigger"))
    ):
        return False
    if db.scalar(
        select(Ticket.id)
        .filter_by(account=account_id, kind="add_friend", qq=customer.qq, status="pending")
        .limit(1)
    ):
        return False
    db.add(
        Ticket(
            account=account_id,
            kind="add_friend",
            qq=customer.qq,
            group=group.qq,
            subtype="prepared",
            actor="系统",
            result="群成员主动发送了好友口令",
        )
    )
    return True


def manual_groups():
    # Failed sends remain immutable. Prepared records carry only the outstanding
    # question or reason, never the answer, client auth or raw provider data.
    return and_(
        Ticket.kind == "join_group",
        Ticket.status == "pending",
        or_(Ticket.subtype == "failed", and_(Ticket.subtype == "prepared", Ticket.result != "")),
    )


@router.get("/requests/summary")
def summary(aid: int | None = None, u=Depends(current)):
    if aid is not None:
        account(aid)
    counts = {
        "friend_request": 0,
        "group_request": 0,
        "add_friend": 0,
        "join_group": 0,
        "unknown": 0,
        "submitted": 0,
        "prepared": 0,
        "question": 0,
        "confirmed": 0,
    }
    with DB() as db:
        stmt = (
            select(Ticket.kind, Ticket.status, Ticket.subtype, func.count(Ticket.id))
            .where(
                Ticket.kind.in_(INBOUND + OUTBOUND),
                or_(
                    Ticket.status.in_(("pending", "unknown")),
                    and_(Ticket.status == "approved", Ticket.handled >= today()),
                ),
            )
            .group_by(Ticket.kind, Ticket.status, Ticket.subtype)
        )
        if aid is not None:
            stmt = stmt.where(Ticket.account == aid)
        manual = select(func.count(Ticket.id)).where(manual_groups())
        if aid is not None:
            manual = manual.where(Ticket.account == aid)
        counts["manual_groups"] = db.scalar(manual)
        for kind, status, subtype, n in db.execute(stmt):
            if status == "approved":
                if kind in OUTBOUND:
                    counts["confirmed"] += n
            elif status == "unknown":
                counts["unknown"] += n
            else:
                counts[kind] += n
                if kind in OUTBOUND and subtype in ("submitted", "prepared", "question"):
                    counts[subtype] += n
        reserved = (
            select(func.count())
            .select_from(FriendTaskItem)
            .join(Ticket, Ticket.id == FriendTaskItem.ticket)
            .where(
                FriendTaskItem.reserved(), Ticket.status == "pending", Ticket.subtype == "prepared"
            )
        )
        if aid is not None:
            reserved = reserved.where(Ticket.account == aid)
        counts["queued"] = db.scalar(reserved)
        counts["prepared"] -= counts["queued"]
        if aid is not None:
            end = friend_cooldown.until(db, aid)
            blocked = friend_cooldown.manual_task(db, aid)
            if blocked or end:
                counts["friend_wait"] = {
                    "until": end,
                    "manual": blocked,
                    "active": db.scalar(
                        select(func.min(FriendTask.id)).filter_by(account=aid, state="active")
                    ),
                    "server_ms": friend_cooldown.milliseconds(),
                }
    return counts


@router.get("/accounts/{aid}/requests")
def inbox(
    aid: int,
    section: Literal["review", "friends", "groups"] = "review",
    kind: Literal["", "friend_request", "group_request"] = "",
    status: Literal[
        "",
        "pending",
        "approved",
        "rejected",
        "prepared",
        "submitted",
        "unknown",
        "uncertain",
        "failed",
        "manual",
        "question",
        "queued",
    ] = "pending",
    q: str = Query("", max_length=100),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    u=Depends(current),
):
    account(aid)
    types = {"review": INBOUND, "friends": ("add_friend",), "groups": ("join_group",)}
    stmt = select(Ticket).filter_by(account=aid).where(Ticket.kind.in_(types[section]))
    if kind and section == "review":
        stmt = stmt.where(Ticket.kind == kind)
    reserved = select(FriendTaskItem.ticket).where(FriendTaskItem.reserved())
    if status in ("question", "queued"):
        require(section == "friends", "此筛选仅适用于好友申请", 422)
        stmt = stmt.where(Ticket.status == "pending")
        if status == "question":
            stmt = stmt.where(Ticket.subtype == "question")
        else:
            stmt = stmt.where(Ticket.subtype == "prepared", Ticket.id.in_(reserved))
    elif status == "manual":
        require(section == "groups", "手工处理列表仅适用于入群申请", 422)
        stmt = stmt.where(manual_groups())
    elif status in ("prepared", "submitted", "uncertain", "failed"):
        stmt = stmt.where(Ticket.status == "pending", Ticket.subtype == status)
        if status == "prepared" and section == "friends":
            stmt = stmt.where(Ticket.id.not_in(reserved))
    elif status:
        stmt = stmt.where(Ticket.status == status)
    if q := q.strip():
        ids = (
            select(Contact.qq)
            .filter_by(account=aid)
            .where(
                or_(
                    Contact.name.contains(q, autoescape=True),
                    Contact.alias.contains(q, autoescape=True),
                )
            )
        )
        stmt = stmt.where(
            or_(
                Ticket.qq.contains(q, autoescape=True),
                Ticket.group.contains(q, autoescape=True),
                Ticket.body.contains(q, autoescape=True),
                Ticket.qq.in_(ids.where(Contact.kind == "user")),
                Ticket.group.in_(ids.where(Contact.kind == "group")),
            )
        )
    with DB() as db:
        total = db.scalar(select(func.count()).select_from(stmt.subquery()))
        rows = list(
            db.scalars(stmt.order_by(Ticket.id.desc()).offset((page - 1) * size).limit(size))
        )
        ids = {v for t in rows for v in (t.qq, t.group) if v}
        queued = set(db.scalars(reserved.where(FriendTaskItem.ticket.in_([t.id for t in rows]))))
        contacts = {
            (c.kind, c.qq): c
            for c in db.scalars(select(Contact).filter_by(account=aid).where(Contact.qq.in_(ids)))
        }
        items = []
        for t in rows:
            person = contacts.get(("user", t.qq))
            group = contacts.get(("group", t.group))
            eligible = t.kind == "friend_request" or (
                t.kind == "group_request" and t.subtype == "add"
            )
            items.append(
                {
                    **t.fields("flag"),
                    "queued": t.id in queued and t.subtype == "prepared" and t.status == "pending",
                    "name": (person.alias or person.name) if person else "",
                    "group_name": (group.alias or group.name) if group else "",
                    "blocked": any(c and c.consent in BLOCKED for c in (person, group)),
                    "reviewable": bool(eligible and t.status == "pending" and t.flag),
                    "listed": bool(person and person.listed),
                    "consent": person.consent if person else "unknown",
                    "can_chat": bool(
                        person
                        and person.listed
                        and person.consent == "allowed"
                        and "manual" in person.policy.get("scopes", ["manual"])
                    ),
                }
            )
    return {"total": total, "items": items}


@router.post("/accounts/{aid}/requests/review")
async def batch_review(aid: int, data: ReviewBatch, u=Depends(staff)):
    account(aid)
    results = []
    interrupted = False
    for tid in dict.fromkeys(data.ids):
        if interrupted:
            results.append(dict(id=tid, state="skipped", reason="上一条审批结果待核实，未提交"))
            continue
        with DB() as db:
            t = db.get(Ticket, tid)
            if not t or t.account != aid or t.kind not in INBOUND:
                results.append(dict(id=tid, state="skipped", reason="不在本账号的审批范围内"))
                continue
            if t.status != "pending" or not t.flag:
                results.append(dict(id=tid, state="skipped", reason="申请已变更，请刷新"))
                continue
            if t.kind == "group_request" and t.subtype != "add":
                results.append(dict(id=tid, state="skipped", reason="邀请本人入群须单独确认"))
                continue
        try:
            updated = await resolve(tid, data.approve, data.note, u.name)
        except ReviewUnconfirmed as exc:
            interrupted = True
            results.append(dict(id=tid, state="unknown", reason=error_text(exc)))
        except (Problem, HTTPException, TimeoutError) as exc:
            results.append(dict(id=tid, state="failed", reason=error_text(exc)))
        else:
            results.append(dict(id=tid, state=updated["status"], reason=""))
    return {"items": results}


@router.post("/accounts/{aid}/requests/{tid}/reconcile")
async def reconcile(aid: int, tid: int, data: Decision, u=Depends(staff)):
    """Record an outcome after a lost reply, without dispatching a second action."""
    require(data.note, "请填写在 QQ 中核实的结果")
    async with hub.lock("ticket", tid):
        with DB.begin() as db:
            t = one(db, Ticket, tid)
            require(
                t.account == aid and t.kind in INBOUND and t.status == "unknown",
                "记录已更新或不属于当前账号",
                409,
            )
            t.status = "approved" if data.approve else "rejected"
            t.result = "人工核实 · " + data.note
            t.actor, t.handled, t.flag = u.name, now(), None
    log("review", f"审批 #{tid} 已经人工核实", aid, actor=u.name)
    hub.push("tickets", aid)
    return t.fields("flag")


def batch_rows(db, a, data, members, actor, *, skipped=None):
    friends = data.kind == "add_friend"
    if friends and not data.by_number:
        check_group(db, a.id, data.group)
    direct = db.get(IcalinguaBinding, a.id) is not None
    field = Ticket.qq if friends else Ticket.group
    queued = set(
        db.scalars(
            select(field)
            .filter_by(account=a.id, kind=data.kind, status="pending")
            .where(field.in_(data.numbers))
        )
    )
    existing = {
        c.qq: c
        for c in db.scalars(
            select(Contact)
            .filter_by(account=a.id, kind="user" if friends else "group")
            .where(Contact.qq.in_(data.numbers))
        )
    }
    rows, seen, created = [], set(), []
    for number in data.numbers:
        c = existing.get(number)
        name = (
            members.get(number, "")
            if data.by_number
            else ((c.alias or c.name if c else "") or members.get(number, ""))
        )
        text = data.verification.replace("{群号}", data.group or number)
        if friends:
            text = text.replace("{QQ号}", number).replace("{昵称}", name or number)
        row = {"number": number, "name": name, "verification": text, "reason": ""}
        rows.append(row)
        if not onebot.QQ.fullmatch(number):
            row["reason"] = "号码格式不正确"
        elif data.by_number and not 10000 <= int(number) <= 0xFFFFFFFF:
            row["reason"] = "请填写有效的个人 QQ 号"
        elif direct and not 10000 <= int(number) <= 0xFFFFFFFF:
            row["reason"] = "号码超出 Icalingua++ 支持范围"
        elif number in seen:
            row["reason"] = "本批重复"
        elif friends and number == a.qq:
            row["reason"] = "当前账号"
        elif c and c.consent in BLOCKED:
            row["reason"] = "已拒绝联系或退订"
        elif c and c.listed:
            row["reason"] = "已是好友" if friends else "已加入群聊"
        elif number in queued:
            row["reason"] = "已有待处理的申请"
        elif skipped and number in skipped:
            row["reason"] = skipped[number]
        elif friends and number not in members:
            row["reason"] = "未核实 QQ 资料" if data.by_number else "当前群成员名单内未找到"
        elif len(text) > 100:
            row["reason"] = "替换后的验证消息超过 100 字"
        elif (direct or not friends) and len(text.encode()) > 255:
            row["reason"] = "验证消息超过 255 个 UTF-8 字节，请缩短"
        elif not data.preview:
            if friends and not c:
                source = "QQ 号搜索" if data.by_number else "群成员 · " + data.group
                # Existing contacts were loaded in one query. Avoid a lookup and
                # flush for every person in a multi-page selection.
                db.add(
                    Contact(
                        account=a.id,
                        kind="user",
                        qq=number,
                        source=source,
                        name=(name or number)[:100],
                    )
                )
            ticket = Ticket(
                account=a.id,
                kind=data.kind,
                subtype="prepared",
                qq=number if friends else "",
                group=data.group if friends else number,
                body=text,
                actor=actor,
            )
            db.add(ticket)
            created.append((row, ticket))
        seen.add(number)
    if created:
        db.flush()
    for row, ticket in created:
        row["id"] = ticket.id
        if data.exclude_managers or data.min_qq_level:
            db.add(
                MemberRequirement(
                    ticket=ticket.id,
                    exclude_managers=data.exclude_managers,
                    min_qq_level=data.min_qq_level,
                )
            )
    return rows


async def lookup_numbers(a, data):
    # Filter locally before making any profile request. No transaction is kept
    # open during QQ I/O. The write transaction rechecks eligibility below.
    with DB() as db:
        preview = data.model_copy(update={"preview": True, "verification": ""})
        rows = batch_rows(db, a, preview, dict.fromkeys(data.numbers, ""), "")
    pending = [row["number"] for row in rows if not row["reason"]]
    names, skipped = {}, {}
    if not pending:
        return names, skipped
    peer = onebot.links.get(a.id)
    async with hub.lock("friend-lookup", a.id):
        friends = await onebot.friend_numbers(a.id)
        # Bound a slow batch below the reverse proxy's request timeout.
        deadline = asyncio.get_running_loop().time() + 35
        for qq in pending:
            if qq in friends:
                skipped[qq] = "已是好友，请同步名单"
                continue
            if asyncio.get_running_loop().time() >= deadline:
                skipped[qq] = "本次查询超时，请单独重试"
                continue
            try:
                async with asyncio.timeout_at(deadline):
                    names[qq] = await onebot.stranger_name(a.id, qq)
            except (Problem, TimeoutError):
                skipped[qq] = "未查到匹配资料，请核对号码或在 QQ 中搜索"
        require(onebot.links.get(a.id) is peer, "连接已变更，请重新查询。", 409)
    return names, skipped


@router.post("/accounts/{aid}/requests/prepare")
async def prepare(aid: int, data: ApplicationBatch, u=Depends(staff)):
    """Check fresh profiles or group membership, then commit in one short transaction."""
    a = account(aid)
    members, skipped = {}, {}
    if data.by_number:
        members, skipped = await lookup_numbers(a, data)
    elif data.kind == "add_friend":
        with DB() as db:
            check_group(db, aid, data.group)
        peer = onebot.links.get(aid)
        remote = await onebot.call(aid, "get_group_member_list", group_id=int(data.group))
        require(onebot.links.get(aid) is peer, "连接已变更，请刷新群成员", 409)
        levels = onebot.levels_for(peer, data.group)
        require(isinstance(remote, list), "无法核验群成员名单", 502)
        needed = set(data.numbers)
        for m in remote:
            if not isinstance(m, dict) or str(m.get("group_id", data.group)) != data.group:
                continue
            number = str(m.get("user_id", ""))
            if number in needed:
                if data.min_qq_level and not onebot.qq_level(m):
                    m = {**m, "qq_level": levels.get(number)}
                if reason := onebot.member_exclusion(m, data):
                    skipped[number] = reason
                    continue
                members[number] = str(m.get("card") or m.get("nickname") or "")[:100]
    async with hub.lock("prepare-applications", aid):
        with DB.begin() as db:
            rows = batch_rows(db, a, data, members, u.name, skipped=skipped)
    count = sum(not r["reason"] for r in rows)
    if not data.preview and count:
        label = (
            "按号添加好友"
            if data.by_number
            else "添加群好友"
            if data.kind == "add_friend"
            else "申请入群"
        )
        log(
            "review",
            f"{label} · 登记 {count} 条待提交，跳过 {len(rows) - count} 条",
            aid,
            actor=u.name,
        )
        hub.push("tickets", aid)
        if data.kind == "add_friend":
            hub.push("contacts", aid)
    return {"preview": data.preview, "count": count, "items": rows}


class GroupRule(Form):
    field: Literal["approval", "friend_trigger"]
    enabled: bool
    keywords: Small = ""


@router.put("/accounts/{aid}/groups/{gid}/request-rule")
async def group_rule(aid: int, gid: QQ, data: GroupRule, u=Depends(admin)):
    """Change one field without copying the entire group policy from a stale editor."""
    if data.enabled:
        require(terms(data.keywords), "请填写有效的关键词或口令")
        with DB() as db:
            check_group(db, aid, gid)
            g = contact(db, aid, "group", gid)
            require(g.consent == "allowed", "请先在群组管理登记群授权")
            if data.field == "friend_trigger":
                require(g.policy.get("automation"), "请先在群组管理开启群内自动化")
        if data.field == "approval":
            await onebot.member_info(aid, gid, account(aid).qq, True)
    with DB.begin() as db:
        g = contact(db, aid, "group", gid)
        require(g, "找不到群资料", 404)
        if data.enabled:
            require(g.listed and g.consent == "allowed", "群授权已变更")
            if data.field == "friend_trigger":
                require(g.policy.get("automation"), "群内自动化已关闭")
        policy = ContactPolicy(**g.policy)
        if data.field == "approval":
            policy.auto_approve = data.enabled
            if data.enabled:
                policy.keywords = data.keywords
            label = "入群自动审批"
        else:
            policy.friend_trigger = data.keywords if data.enabled else ""
            label = "群好友口令"
        g.policy = policy.model_dump()
    log("review", f"群 {gid} · {label}已{'启用' if data.enabled else '关闭'}", aid, actor=u.name)
    hub.push("contacts", aid)
    return {"ok": True}
