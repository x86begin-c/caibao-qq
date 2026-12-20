"""Account-scoped, confirmed friend applications. No retry after a write."""

import asyncio
import json
import random
import time
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field, StrictBool, model_validator
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from . import napcat_friends, submission
from .auth import staff
from .core import digest, error_text, hub, log, one, require
from .db import (
    DB,
    Account,
    Contact,
    FriendTask,
    FriendTaskItem,
    IcalinguaBinding,
    NapCatBinding,
    RequestAttempt,
    Ticket,
    User,
)
from .schemas import Form

router = APIRouter(prefix="/api/accounts/{aid}/friend-tasks")
OPEN = ("active", "paused")
CHANGED = "名单、账号或操作权限已变更，请重新核对。"
HALTED = "同账号的添加任务遇到异常，请先核实结果。"
Item = FriendTaskItem


class Plan(Form):
    ids: list[Annotated[int, Field(strict=True, gt=0, le=2147483647)]] = Field(
        min_length=1, max_length=10000
    )
    minimum: int = Field(strict=True, ge=0, le=86400)
    maximum: int = Field(strict=True, ge=0, le=86400)
    confirmed: StrictBool

    @model_validator(mode="after")
    def validate_timing(self):
        if self.minimum > self.maximum or (self.minimum == 0 and self.maximum):
            raise ValueError("立即提交请使用两个零，其他间隔需满足 1 秒 ≤ 最短 ≤ 最长 ≤ 86400 秒")
        if len(set(self.ids)) != len(self.ids):
            raise ValueError("名单中有重复申请，请刷新")
        return self


def milliseconds():
    return time.time_ns() // 1_000_000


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


def release(db, task_id, reason):
    db.execute(
        update(Item).filter_by(task=task_id, state="waiting").values(state="skipped", reason=reason)
    )


def recover(db):
    """A restart requires a human resume. Reconcile claims without dispatching them."""
    for task in db.scalars(select(FriendTask).where(FriendTask.state.in_(OPEN))):
        task.state = "paused"
        task.detail = "服务重启，已暂停。请核对记录后继续。"
    for item in db.scalars(select(Item).filter_by(state="running")):
        task = db.get(FriendTask, item.task)
        t = db.get(Ticket, item.ticket)
        attempt = db.get(RequestAttempt, item.ticket)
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
        elif task.state == "paused":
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
        if not submission.can_continue(result):
            if current.state != "cancelled":
                current.state, current.detail = "stopped", row.reason
                release(db, task.id, "本批已停止，未提交")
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
    results = {
        t.id: {
            **t.fields("author"),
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


@router.post("/{task_id}/{action}")
async def change(
    aid: int, task_id: int, action: Literal["pause", "resume", "cancel"], u=Depends(staff)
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
            authorize(db, task, connected(db, aid))
            task.state, task.detail = "active", ""
    label = {"pause": "暂停", "resume": "继续", "cancel": "取消"}[action]
    log("review", f"{label}好友添加任务 #{task_id}", aid, actor=u.name)
    hub.push("tickets", aid)
    if action == "resume":
        hub.spawn(process(aid))
    return {"state": task.state}
