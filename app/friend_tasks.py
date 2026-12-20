"""Account-scoped, confirmed friend applications. No retry after a write."""

import asyncio
import json
import random
from time import monotonic
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field, StrictBool, model_validator
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from . import friend_cooldown as cooldown
from . import napcat_friends, onebot, submission
from .auth import staff
from .core import Problem, digest, error_text, hub, log, one, require
from .db import (
    DB,
    Account,
    Contact,
    FriendTask,
    FriendTaskItem,
    IcalinguaBinding,
    MemberRequirement,
    NapCatBinding,
    RequestAttempt,
    Ticket,
    User,
)
from .friend_cooldown import release
from .schemas import Form

router = APIRouter(prefix="/api/accounts/{aid}/friend-tasks")
OPEN = ("active", "paused")
CHANGED = "名单、账号或操作权限已变更，请重新核对。"
HALTED = "同账号的添加任务遇到异常，请先核实结果。"
LEGACY_UNSENT = "本批已停止，未提交"
LEGACY_LEVEL = "协议端拒绝 get_stranger_info，返回码 1200，请检查版本和权限"
LEVEL_PAUSE = (
    "连续 3 位成员的资料查询返回 1200。已暂停，请检查 QQ 资料查询后继续。此情况不计入 170。"
)
Item = FriendTaskItem


class Plan(Form):
    ids: list[Annotated[int, Field(strict=True, gt=0, le=2147483647)]] = Field(
        min_length=1, max_length=10000
    )
    minimum: int = Field(strict=True, ge=0, le=86400)
    maximum: int = Field(strict=True, ge=0, le=86400)
    confirmed: StrictBool
    on_170: Literal["wait", "cancel"] = "wait"

    @model_validator(mode="after")
    def validate_timing(self):
        if self.minimum > self.maximum or (self.minimum == 0 and self.maximum):
            raise ValueError("立即提交请使用两个零，其他间隔需满足 1 秒 ≤ 最短 ≤ 最长 ≤ 86400 秒")
        if len(set(self.ids)) != len(self.ids):
            raise ValueError("名单中有重复申请，请刷新")
        return self


def milliseconds():
    return cooldown.milliseconds()


def signature(t):
    return digest(json.dumps([t.id, t.account, t.kind, t.qq, t.group, t.body]))


def connected(db, aid):
    a = one(db, Account, aid)
    link = None
    if not db.get(IcalinguaBinding, aid):
        link = napcat_friends.channel(db.get(NapCatBinding, aid))
        require(link, napcat_friends.OFFLINE, 409)
    return submission.connection(a, link)


def authorize(db, task, peer):
    owner = db.get(User, task.author)
    require(
        owner
        and owner.active
        and owner.role in ("admin", "operator")
        and owner.name == task.actor
        and peer.qq == task.qq
        and peer.protocol == task.protocol,
        CHANGED,
        409,
    )


def recover(db):
    """Reconcile claims without dispatch. Keep only unexpired automatic waits active."""
    for task in db.scalars(select(FriendTask).where(FriendTask.state.in_(OPEN))):
        if task.state == "paused":
            continue
        end = cooldown.until(db, task.account)
        if end and task.next_at >= end:
            # A confirmed cooldown has a durable deadline. Keep the remaining
            # reservations, never replay a row that already has a write claim.
            continue
        task.state, task.detail = "paused", "服务重启，已暂停。请核对记录后继续。"
    for item in db.scalars(select(Item).filter_by(state="running")):
        task = db.get(FriendTask, item.task)
        t = db.get(Ticket, item.ticket)
        attempt = db.get(RequestAttempt, item.ticket)
        if attempt and attempt.cooldown_until and attempt.outcome == "failed":
            item.state = "confirmed" if t.status == "approved" else "failed"
            item.reason = t.result
            cooldown.after_rejection(db, task, attempt.cooldown_until)
            continue
        if t.status == "approved":
            item.state, item.reason = "confirmed", t.result
        elif attempt:
            item.state = (
                attempt.outcome if attempt.outcome in ("failed", "submitted") else "uncertain"
            )
            item.reason = t.result or submission.UNCERTAIN
            if item.state in ("uncertain", "failed") and task.state == "paused":
                task.state, task.detail = "stopped", item.reason
                release(db, task.id, "上条未能确认成功，未提交")
        elif t.subtype == "question":
            item.state, item.reason = "question", t.result
        elif task.state in OPEN:
            item.state, item.reason = "waiting", ""
        else:
            item.state, item.reason = "skipped", "已停止，未提交"
        if task.state == "paused" and not pending(db, task.id):
            task.state, task.detail = "done", "名单已处理完毕"


def pending(db, task_id):
    return db.scalar(
        select(Item).filter_by(task=task_id, state="waiting").order_by(Item.id).limit(1)
    )


def next_item(aid):
    with DB.begin() as db:
        # The oldest confirmed task owns the slot, including during an interval.
        task = db.scalar(
            select(FriendTask)
            .filter_by(account=aid, state="active")
            .order_by(FriendTask.id)
            .limit(1)
        )
        if not task or task.next_at > milliseconds():
            return
        if end := cooldown.until(db, aid):
            task.next_at = end
            return
        if cooldown.manual_task(db, aid):
            task.state, task.detail = "paused", cooldown.BLOCKED
            return
        if task.hits_170:
            try:
                authorize(db, task, connected(db, aid))
            except HTTPException as exc:
                task.state, task.detail = "paused", error_text(exc) + " 请核对后手动继续。"
                return
        # The per-account lock is held. A running row at this point means
        # saving the previous result was interrupted. Never pass it silently.
        if db.scalar(select(Item.id).filter_by(task=task.id, state="running").limit(1)):
            task.state, task.detail = "paused", "上一条结果尚未保存，请重启财宝服务并核对记录。"
            return
        item = pending(db, task.id)
        if not item:
            task.state, task.detail = "done", "名单已处理完毕"
            return
        item.state = "running"
        return task, item


class Interrupted(Exception):
    pass


async def process_one(task, item):
    def guard(db, t, peer, link):
        current = one(db, FriendTask, task.id)
        if current.state != "active":
            raise Interrupted
        authorize(db, current, peer)
        require(signature(t) == item.signature and t.kind == "add_friend", CHANGED, 409)

    try:
        result = await submission.submit_one(
            task.account, item.ticket, task.actor, task_id=task.id, guard=guard
        )
    except Interrupted:
        # No claim was made. A pause keeps this item, a cancellation releases it.
        with DB.begin() as db:
            row = one(db, Item, item.id)
            if one(db, FriendTask, task.id).state == "paused":
                row.state = "waiting"
            else:
                row.state, row.reason = "skipped", "已取消，未提交"
        return False
    except Exception as exc:
        with DB() as db:
            attempted = db.get(RequestAttempt, item.ticket) is not None
        result = dict(
            state="uncertain" if attempted else "skipped",
            reason=submission.UNCERTAIN if attempted else error_text(exc),
        )
    with DB.begin() as db:
        row = one(db, Item, item.id)
        current = one(db, FriendTask, task.id)
        row.state = "question" if result.get("code") == "friend_question" else result["state"]
        row.reason = result["reason"]
        if result.get("code") == "waiting_170":
            if current.state == "cancelled":
                row.state, row.reason = "skipped", "已取消，未提交"
            else:
                current.next_at = max(current.next_at, result["cooldown_until"])
            return False
        if result.get("code") == "qq_170":
            cooldown.after_rejection(db, current, result["cooldown_until"])
            return False
        if not submission.can_continue(result):
            if current.state != "cancelled":
                current.state, current.detail = "stopped", row.reason
                release(db, task.id, LEGACY_UNSENT)
            db.execute(
                update(FriendTask)
                .where(
                    FriendTask.account == task.account,
                    FriendTask.id != task.id,
                    FriendTask.state == "active",
                )
                .values(state="paused", detail=HALTED)
            )
            return False
        if current.state == "cancelled":
            return False
        if not pending(db, task.id):
            current.state, current.detail, current.next_at = "done", "名单已处理完毕", 0
            return False
        if result.get("code") == "level_unavailable":
            # A single missing profile should not stop the group. If the lookup
            # itself is down, preserve the rest instead of discarding the queue.
            previous = db.scalars(
                select(Item.reason)
                .where(Item.task == task.id, Item.id < item.id)
                .order_by(Item.id.desc())
                .limit(2)
            ).all()
            if previous == [submission.LEVEL_UNAVAILABLE] * 2:
                current.state, current.detail = "paused", LEVEL_PAUSE
                return False
        delay = random.randint(current.minimum, current.maximum)
        current.next_at = milliseconds() + 1000 * delay
        return current.state == "active" and delay == 0


async def process(aid):
    lock = hub.lock("friend-task", aid)
    if lock.locked():
        return
    async with lock:
        while pair := next_item(aid):
            task, item = pair
            try:
                again = await process_one(task, item)
            except asyncio.CancelledError:
                raise
            except Exception:
                # A failure persisting a result must never let the queue advance.
                with DB.begin() as db:
                    db.execute(
                        update(FriendTask)
                        .filter_by(account=aid, state="active")
                        .values(state="paused", detail="记录保存异常，请先核对上一条结果。")
                    )
                raise
            finally:
                hub.push("tickets", aid)
            if not again:
                return
            await asyncio.sleep(0)


async def tick():
    with DB() as db:
        first = (
            select(func.min(FriendTask.id)).filter_by(state="active").group_by(FriendTask.account)
        )
        accounts = list(
            db.scalars(
                select(FriendTask.account).where(
                    FriendTask.id.in_(first), FriendTask.next_at <= milliseconds()
                )
            )
        )
    for aid in accounts:
        if not hub.lock("friend-task", aid).locked():
            hub.spawn(process(aid))


@router.post("")
async def create(aid: int, data: Plan, u=Depends(staff)):
    require(data.confirmed, "请确认所选联系人同意接收本次好友申请。", 422)
    async with hub.lock("submit", aid):
        try:
            with DB.begin() as db:
                peer = connected(db, aid)
                require(not cooldown.manual_task(db, aid), cooldown.BLOCKED, 409)
                rows = {
                    t.id: t
                    for t in db.scalars(
                        select(Ticket)
                        .filter_by(account=aid, kind="add_friend", status="pending")
                        .where(
                            Ticket.id.in_(data.ids), Ticket.subtype.in_(("prepared", "question"))
                        )
                    )
                }
                require(len(rows) == len(data.ids), "名单已变更或已提交，请刷新。", 409)
                require(
                    not db.scalar(
                        select(RequestAttempt.ticket)
                        .where(RequestAttempt.ticket.in_(data.ids))
                        .limit(1)
                    ),
                    CHANGED,
                    409,
                )
                targets = {t.qq for t in rows.values()}
                require(len(targets) == len(rows) and peer.qq not in targets, CHANGED, 409)
                require(
                    not db.scalar(
                        select(Contact.id)
                        .filter_by(account=aid, kind="user")
                        .where(
                            Contact.qq.in_(targets),
                            Contact.consent.in_(("blocked", "unsubscribed")),
                        )
                        .limit(1)
                    ),
                    "名单中有拒绝联系或退订的号码，请刷新。",
                    409,
                )
                task = FriendTask(
                    account=aid,
                    author=u.id,
                    actor=u.name,
                    qq=peer.qq,
                    protocol=peer.protocol,
                    minimum=data.minimum,
                    maximum=data.maximum,
                    on_170=data.on_170,
                    next_at=cooldown.until(db, aid),
                )
                db.add(task)
                db.flush()
                for tid in data.ids:
                    db.add(Item(task=task.id, ticket=tid, signature=signature(rows[tid])))
        except IntegrityError:
            raise HTTPException(409, "名单中有已在添加任务里的号码，请刷新。") from None
    log("review", f"创建好友添加任务 #{task.id} · {len(data.ids)} 条", aid, actor=u.name)
    hub.push("tickets", aid)
    hub.spawn(process(aid))
    return {"id": task.id}


def summaries(db, tasks):
    if not tasks:
        return []
    head = db.scalar(
        select(func.min(FriendTask.id)).filter_by(account=tasks[0].account, state="active")
    )
    end = cooldown.until(db, tasks[0].account)
    server_ms = milliseconds()
    results = {
        t.id: {
            **t.fields("author"),
            "server_ms": server_ms,
            "cooldown_until": end if t.state in OPEN or t.hits_170 else 0,
            "manual_retry": t.state == "paused" and t.hits_170 >= cooldown.LIMIT,
            "counts": {},
            "total": 0,
            "waiting_turn": t.state == "active" and head != t.id,
        }
        for t in tasks
    }
    for task_id, state, n in db.execute(
        select(Item.task, Item.state, func.count())
        .where(Item.task.in_(results.keys()))
        .group_by(Item.task, Item.state)
    ):
        results[task_id]["counts"][state] = n
        results[task_id]["total"] += n
    return list(results.values())


@router.get("")
def tasks(aid: int, page: int = Query(1, ge=1), u=Depends(staff)):
    with DB() as db:
        one(db, Account, aid)
        query = select(FriendTask).filter_by(account=aid)
        total = db.scalar(select(func.count()).select_from(query.subquery()))
        rows = list(
            db.scalars(query.order_by(FriendTask.id.desc()).offset((page - 1) * 20).limit(20))
        )
        return {"items": summaries(db, rows), "total": total}


def get_task(db, aid, task_id):
    task = one(db, FriendTask, task_id)
    require(task.account == aid, "任务不属于当前账号", 403)
    return task


@router.get("/{task_id}")
def detail(aid: int, task_id: int, page: int = Query(1, ge=1), u=Depends(staff)):
    with DB() as db:
        task = get_task(db, aid, task_id)
        data = summaries(db, [task])[0]
        if level_paused(task):
            data["check_level"] = True
        elif end := legacy_deadline(db, task):
            data["restore_until"] = end
            data["restore_count"] = db.scalar(
                select(func.count(Item.id)).filter_by(
                    task=task_id, state="skipped", reason=LEGACY_UNSENT
                )
            )
        elif first := legacy_level_start(db, task):
            if task.detail == onebot.PROFILE_GUARD:
                data["check_level"] = True
            else:
                data["restore_level"] = True
            data["restore_count"] = db.scalar(
                select(func.count(Item.id)).where(Item.task == task_id, Item.id >= first)
            )
        rows = db.execute(
            select(Item, Ticket, Contact)
            .join(Ticket, Item.ticket == Ticket.id)
            .outerjoin(
                Contact,
                (Contact.account == aid) & (Contact.kind == "user") & (Contact.qq == Ticket.qq),
            )
            .where(Item.task == task.id, Ticket.account == aid)
            .order_by(Item.id)
            .offset((page - 1) * 50)
            .limit(50)
        )
        data["items"] = [
            dict(
                id=i.ticket,
                qq=t.qq,
                group=t.group,
                name=(c.alias or c.name) if c else "",
                state=i.state,
                reason=i.reason,
            )
            for i, t, c in rows
        ]
        return data


class RestorePlan(Form):
    confirmed: StrictBool
    remaining: int = Field(strict=True, ge=1, le=10000)


def legacy_deadline(db, task):
    """Old releases kept no structured code. Recognize only their exact, linked failure."""
    reason = napcat_friends.notice({"state": "rejected", "code": 170})
    if (
        task.state != "stopped"
        or task.protocol != "napcat"
        or task.hits_170
        or task.detail != reason
    ):
        return 0
    result = db.execute(
        select(Item, Ticket, RequestAttempt)
        .join(Ticket, Ticket.id == Item.ticket)
        .join(RequestAttempt, RequestAttempt.ticket == Ticket.id)
        .where(Item.task == task.id, Item.state == "failed")
    ).all()
    if len(result) != 1:
        return 0
    item, t, attempt = result[0]
    if (
        item.reason == t.result == reason
        and t.status == "pending"
        and t.subtype == attempt.outcome == "failed"
        and t.account == attempt.account == task.account
        and t.kind == attempt.kind == "add_friend"
        and t.qq == attempt.target
        and attempt.actor == task.actor
        and not attempt.cooldown_until
        and item.signature == signature(t)
        and task.created <= attempt.created <= milliseconds() // 1000
    ):
        return attempt.created * 1000 + cooldown.WAIT_MS
    return 0


def legacy_level_start(db, task):
    """An old profile read failed before the write claim. Include this unsent member."""
    if (
        task.state != "stopped"
        or task.protocol != "napcat"
        or task.detail not in (LEGACY_LEVEL, onebot.PROFILE_GUARD)
        or task.hits_170 >= cooldown.LIMIT
    ):
        return None
    matches = db.execute(
        select(Item, Ticket)
        .join(Ticket, Ticket.id == Item.ticket)
        .join(MemberRequirement, MemberRequirement.ticket == Item.ticket)
        .outerjoin(RequestAttempt, RequestAttempt.ticket == Item.ticket)
        .where(
            Item.task == task.id,
            Item.reason == task.detail,
            Item.state == "skipped",
            Ticket.account == task.account,
            Ticket.kind == "add_friend",
            Ticket.group != "",
            Ticket.subtype == "prepared",
            Ticket.status == "pending",
            MemberRequirement.min_qq_level > 0,
            RequestAttempt.ticket.is_(None),
        )
        .limit(2)
    ).all()
    if len(matches) != 1:
        return None
    item, ticket = matches[0]
    return item.id if item.signature == signature(ticket) else None


def checked_tail(db, task, first, count, *, level):
    """Validate the entire unsent suffix without modifying or reserving anything."""
    rows = db.execute(
        select(Item, Ticket, Contact, MemberRequirement)
        .join(Ticket, Ticket.id == Item.ticket)
        .outerjoin(
            Contact,
            (Contact.account == task.account)
            & (Contact.kind == "user")
            & (Contact.qq == Ticket.qq),
        )
        .outerjoin(MemberRequirement, MemberRequirement.ticket == Ticket.id)
        .where(Item.task == task.id, Item.id >= first)
        .order_by(Item.id)
    ).all()
    require(len(rows) == count, CHANGED, 409)
    targets = {t.qq for _, t, _, _ in rows}
    require(len(targets) == count and task.qq not in targets, CHANGED, 409)
    require(
        not db.scalar(
            select(RequestAttempt.ticket)
            .where(
                RequestAttempt.ticket.in_([row.ticket for row, *_ in rows])
                | (
                    (RequestAttempt.account == task.account)
                    & (RequestAttempt.kind == "add_friend")
                    & RequestAttempt.target.in_(targets)
                )
            )
            .limit(1)
        ),
        CHANGED,
        409,
    )
    for row, t, c, criteria in rows:
        expected = task.detail if level and row.id == first else LEGACY_UNSENT
        require(
            row.state == "skipped"
            and row.reason == expected
            and t.kind == "add_friend"
            and t.account == task.account
            and t.status == "pending"
            and t.subtype == "prepared"
            and row.signature == signature(t)
            and (not c or (not c.listed and c.consent not in ("blocked", "unsubscribed"))),
            CHANGED,
            409,
        )
        if level:
            # The old signature did not cover the saved level/role filters.
            # A mixed list with missing or different criteria needs a new review.
            original = rows[0][3]
            require(
                t.group == rows[0][1].group
                and criteria
                and original
                and criteria.min_qq_level == original.min_qq_level
                and criteria.exclude_managers == original.exclude_managers,
                CHANGED,
                409,
            )
    return rows


def reserve_tail(db, task, first, count, *, level):
    for row, *_ in checked_tail(db, task, first, count, level=level):
        row.state, row.reason = "waiting", ""


def restore_owner(db, aid, task_id, u):
    task = get_task(db, aid, task_id)
    require(u.role == "admin" or task.author == u.id, "仅任务创建者或管理员可操作", 403)
    require(
        not db.scalar(
            select(FriendTask.id)
            .filter_by(account=aid)
            .where((FriendTask.id > task.id) | FriendTask.state.in_(OPEN))
            .limit(1)
        ),
        "此账号另有任务，请核对最新名单。",
        409,
    )
    peer = connected(db, aid)
    authorize(db, task, peer)
    return task, peer


class LevelCheck(Form):
    remaining: int = Field(strict=True, ge=1, le=10000)


def level_paused(task):
    return (
        task.state == "paused"
        and task.protocol == "napcat"
        and task.hits_170 < cooldown.LIMIT
        and task.detail == LEVEL_PAUSE
    )


def review_target(db, aid, task_id, count, u):
    task = get_task(db, aid, task_id)
    paused = level_paused(task)
    if paused:
        require(u.role == "admin" or task.author == u.id, "仅任务创建者或管理员可操作", 403)
        require(not cooldown.manual_task(db, aid), cooldown.BLOCKED, 409)
        row = pending(db, task_id)
        require(
            row
            and db.scalar(select(func.count(Item.id)).filter_by(task=task_id, state="waiting"))
            == count,
            CHANGED,
            409,
        )
        _, t, peer, _ = submission.eligible(db, aid, row.ticket, task_id=task_id)
        authorize(db, task, peer)
        criteria = db.get(MemberRequirement, row.ticket)
        require(
            t.kind == "add_friend"
            and t.group
            and t.subtype == "prepared"
            and criteria
            and criteria.min_qq_level
            and row.signature == signature(t),
            CHANGED,
            409,
        )
    else:
        task, peer = restore_owner(db, aid, task_id, u)
        first = legacy_level_start(db, task)
        require(first and task.detail == onebot.PROFILE_GUARD, CHANGED, 409)
        row, t, _, criteria = checked_tail(db, task, first, count, level=True)[0]
        submission.eligible(db, aid, t.id)
    require(not cooldown.until(db, aid) and task.next_at <= milliseconds(), cooldown.WAITING, 409)
    return peer, (task.id, row.id, u.id, row.signature), t, criteria, paused


@router.post("/{task_id}/check-level")
async def check_level(aid: int, task_id: int, plan: LevelCheck, u=Depends(staff)):
    """Read only the member at the interruption. Never inspect add rules or send."""
    async with hub.lock("submit", aid):
        with DB() as db:
            peer, key, t, criteria, paused = review_target(db, aid, task_id, plan.remaining, u)
        if not paused:
            peer.level_review = None
        held = "任务仍暂停。" if paused else "任务保持停止。"
        try:
            await onebot.verify_profile_connection(peer)
            member = await onebot.member_info(aid, t.group, t.qq)
            require(onebot.links.get(aid) is peer, CHANGED, 409)
            if criteria.exclude_managers and member.get("role") != "member":
                result = "该成员的群身份不符合条件，恢复后会重新核验。"
            else:
                try:
                    info = await onebot.read_member_level(peer, member, fresh=True)
                except onebot.ProfileCallbackTimeout:
                    await onebot.verify_profile_connection(peer)
                    result = (
                        "QQ 等级查询回调超时（1200），原 QQ 在线。恢复后仍查不到等级会跳过此人。"
                    )
                else:
                    require(onebot.qq_level(info), "没有查到 QQ 等级，未发送申请。" + held, 409)
                    if reason := onebot.member_exclusion(info, criteria):
                        result = f"{reason}，恢复后会重新核验。"
                    else:
                        result = "已查到 QQ 等级，符合筛选条件。恢复后仍会逐人核对等级和群身份。"
        except (Problem, TimeoutError) as exc:
            raise HTTPException(409, error_text(exc) + " 未发送申请。" + held) from None
        with DB() as db:
            current, after, _, latest, still_paused = review_target(
                db, aid, task_id, plan.remaining, u
            )
            require(
                peer is current
                and after == key
                and paused == still_paused
                and latest.min_qq_level == criteria.min_qq_level
                and latest.exclude_managers == criteria.exclude_managers,
                CHANGED,
                409,
            )
        if paused:
            # A read on a paused queue is informational only. It never creates
            # a restoration grant, reclaims a skipped ticket or advances the cursor.
            return {"detail": result + " 未发送申请，任务仍暂停。", "valid_seconds": 0}
        peer.level_review = (*key, monotonic() + 180)
        return {"detail": result, "valid_seconds": 180}


@router.post("/{task_id}/restore-{cause}")
async def restore_task(
    aid: int, task_id: int, cause: Literal["170", "level"], plan: RestorePlan, u=Depends(staff)
):
    """Explicit one-time opt-in for an unchanged tail released by the previous version."""
    require(plan.confirmed, "请核对原账号和未提交名单后再确认", 422)
    async with hub.lock("submit", aid):
        try:
            with DB.begin() as db:
                task, peer = restore_owner(db, aid, task_id, u)
                if cause == "level":
                    first = legacy_level_start(db, task)
                    require(first, "此任务没有可恢复的旧版等级查询记录。", 409)
                    if task.detail == onebot.PROFILE_GUARD:
                        review = peer.level_review
                        require(
                            review
                            and review[:-1]
                            == (task.id, first, u.id, one(db, Item, first).signature)
                            and monotonic() < review[-1],
                            "请先点击「只检查资料」核对原 QQ，检查结果 3 分钟内有效。",
                            409,
                        )
                        peer.level_review = None
                    reserve_tail(db, task, first, plan.remaining, level=True)
                    end = max(task.next_at, cooldown.until(db, aid))
                    label = "恢复等级核验"
                else:
                    end = legacy_deadline(db, task)
                    require(end, "此任务没有可恢复的旧版 170 记录。请先核对进度。", 409)
                    stopped = db.scalar(select(Item).filter_by(task=task_id, state="failed"))
                    failed = one(db, RequestAttempt, stopped.ticket)
                    require(
                        not db.scalar(
                            select(RequestAttempt.ticket)
                            .filter_by(account=aid, kind="add_friend")
                            .where(RequestAttempt.created > failed.created)
                            .limit(1)
                        ),
                        CHANGED,
                        409,
                    )
                    reserve_tail(db, task, stopped.id + 1, plan.remaining, level=False)
                    cooldown.record(db, failed, failed.created * 1000)
                    task.hits_170 = 1
                    label = "按原 170 时间恢复"
                task.state, task.detail, task.next_at = "active", "", end
        except IntegrityError:
            raise HTTPException(409, CHANGED) from None
    log("review", f"{label}添加任务 #{task_id} · 未提交 {plan.remaining} 条", aid, actor=u.name)
    hub.push("tickets", aid)
    hub.spawn(process(aid))
    return {"state": "active", "next_at": end, "remaining": plan.remaining}


@router.post("/{task_id}/{action}")
async def change(
    aid: int, task_id: int, action: Literal["pause", "resume", "cancel", "retry"], u=Depends(staff)
):
    with DB.begin() as db:
        task = get_task(db, aid, task_id)
        require(task.state in OPEN, "任务已结束", 409)
        require(u.role == "admin" or task.author == u.id, "仅任务创建者或管理员可操作", 403)
        if action == "cancel":
            task.state, task.detail = "cancelled", "已取消，未提交的记录保留在申请中心。"
            release(db, task.id, "已取消，未提交")
        elif action == "pause":
            require(task.state == "active", "任务已暂停", 409)
            task.state, task.detail = "paused", "已暂停，正在提交的申请会等待回执。"
        else:
            require(task.state == "paused", "任务没有暂停", 409)
            require(cooldown.manual_task(db, aid) in (None, task.id), cooldown.BLOCKED, 409)
            if task.hits_170 >= cooldown.LIMIT:
                require(action == "retry", cooldown.MANUAL, 409)
                task.hits_170 = 0
            else:
                require(action == "resume", "此任务无需手动重试", 409)
            authorize(db, task, connected(db, aid))
            task.next_at = max(task.next_at, cooldown.until(db, aid))
            task.state, task.detail = "active", ""
    label = {"pause": "暂停", "resume": "继续", "retry": "手动重试剩余名单", "cancel": "取消"}[
        action
    ]
    log("review", f"{label}好友添加任务 #{task_id}", aid, actor=u.name)
    hub.push("tickets", aid)
    if action in ("resume", "retry"):
        hub.spawn(process(aid))
    return {"state": task.state}
