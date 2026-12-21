"""Durable single-desktop queues. A submitted UI action is never proof of delivery."""

from __future__ import annotations

import re
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import Field, StrictBool, StrictInt
from sqlalchemy import select

from .auth import admin
from .core import digest, hub, require
from .db import DB, WeChatContact, now
from .db import WeChatTask as Task
from .schemas import Form
from .wechat import verified
from .wechat_link import DesktopError, links, space

router = APIRouter(prefix="/api/wechat/{sid}/tasks")
ADDRESS = re.compile(r"(?:[a-zA-Z][a-zA-Z0-9_-]{5,19}|1[3-9][0-9]{9})")
BLOCKED = "联系人未授权、已退订或存在重名，已跳过"
UNCERTAIN = "缺少可靠回执，请先核对电脑微信。不会自动重发。"
MAX_TS = 32_503_680_000


class Plan(Form):
    action: Literal["send", "apply"] = "send"
    contacts: list[StrictInt] = Field(default_factory=list, max_length=200)
    addresses: list[str] = Field(default_factory=list, max_length=200)
    body: str = Field(max_length=1900)
    run_at: StrictInt = Field(default=0, ge=0, le=MAX_TS)
    interval: StrictInt = Field(default=30, ge=1, le=86400)
    key: str = Field(pattern="^[a-zA-Z0-9_-]{16,64}$")
    confirmed: StrictBool = False
    draft: StrictBool = False


class Confirm(Form):
    confirmed: StrictBool


class Resolve(Form):
    outcome: Literal["confirmed", "failed"]


def get_job(db, sid, tid, u):
    space(db, sid, u)
    t = db.get(Task, tid)
    require(t and t.space == sid, "任务不存在", 404)
    return t


def allowed(c, sid, row):
    return (
        c
        and c.space == sid
        and not c.ambiguous
        and c.consent == "allowed"
        and c.proof
        and (c.name, c.kind) == (row["name"], row["kind"])
    )


def eligible(db, job, row):
    if job.action == "apply":
        return bool(ADDRESS.fullmatch(row["name"])) and not db.scalar(
            select(WeChatContact.id).filter_by(space=job.space, kind="user", name=row["name"])
        )
    return bool(allowed(db.get(WeChatContact, row["id"]), job.space, row))


def rendered(body, row):
    return body.replace("{昵称}", row["name"])


def summary(t):
    counts = {}
    for row in t.rows:
        key = row["state"]
        counts[key] = counts.get(key, 0) + 1
    return {
        **t.fields("rows", "request_key", "body"),
        "total": len(t.rows),
        "preview": t.body[:80],
        "counts": counts,
    }


def replace_row(t, index, state, detail):
    rows = list(t.rows)
    rows[index] = {**rows[index], "state": state, "detail": detail, "at": now()}
    t.rows = rows


def suspend(sid, reason):
    with DB.begin() as db:
        for job in db.scalars(select(Task).filter_by(space=sid, state="active")):
            job.state = "paused"
            job.detail = reason


def recover(db):
    # Claims are persisted before any request leaves the server. Never infer
    # success from a closed socket, and never retry the row on restart.
    for job in db.scalars(select(Task).where(Task.state.in_(["active", "paused", "cancelled"]))):
        for i, item in enumerate(job.rows):
            if item["state"] == "working":
                replace_row(job, i, "uncertain", UNCERTAIN)
        if job.state == "active":
            job.state = "paused"
            job.detail = "服务已重启，请核对微信后手动继续"


def reject_duplicates(db, job):
    # Check reservations, including other scheduled jobs. Confirmation tokens
    # prevent replay of the same POST even after completion.
    def key(row):
        return row["name"].lower() if job.action == "apply" else (row["kind"], row["name"])

    names = {key(r) for r in job.rows if r["state"] == "waiting"}
    for other in db.scalars(
        select(Task)
        .filter_by(space=job.space, action=job.action)
        .where(
            Task.id != job.id if job.id else True,
            Task.body == job.body if job.action == "send" else True,
        )
        .execution_options(yield_per=30)
    ):
        for row in other.rows:
            if key(row) not in names:
                continue
            reserved = row["state"] == "waiting" and other.state in {"active", "paused"}
            attempted = row["state"] in {"working", "uncertain", "review", "manual"}
            recent = row["state"] == "confirmed" and row.get("at", 0) > now() - 300
            require(
                not (reserved or attempted or recent),
                "存在相同的未完成任务或近期操作，请先核对记录",
                409,
            )


def activate(db, job):
    require(job.action in {"send", "apply"}, "微信加群清单请在微信手工处理", 409)
    verified(job.space)
    waiting = [r for r in job.rows if r["state"] == "waiting"]
    require(waiting and not any(r["state"] == "working" for r in job.rows), "没有可继续的项目", 409)
    require(not any(r["state"] == "uncertain" for r in job.rows), "请先核实未收到回执的项目", 409)
    require(
        any(eligible(db, job, r) for r in waiting), "没有符合条件的联系人，请检查授权或重名", 409
    )
    reject_duplicates(db, job)
    job.state = "active"
    job.detail = ""


@router.post("")
async def create(sid: int, data: Plan, u=Depends(admin)):
    require(data.draft or data.confirmed, "请先确认范围及联系授权", 409)
    require(
        not re.search(r"\{(?:QQ号?|群号|群名|账号|发送者|内容|时间|qq|target)\}", data.body),
        "微信模板仅支持 {昵称}，请检查其他变量",
    )
    require(
        not re.search(r"[\x00-\x08\x0b-\x1f\x7f\u202a-\u202e\u2066-\u2069]", data.body),
        "正文包含不支持的控制字符",
    )
    key = digest(f"{sid}/{data.key}")
    with DB.begin() as db:
        space(db, sid, u)
        require(
            not db.scalar(select(Task.id).filter_by(request_key=key)),
            "本次请求已登记，请查看任务",
            409,
        )
        if data.action == "send":
            ids = data.contacts
            require(
                ids and len(set(ids)) == len(ids) and data.body and not data.addresses,
                "请选择不同的联系人并填写正文",
            )
            contacts = {
                c.id: c
                for c in db.scalars(
                    select(WeChatContact).filter_by(space=sid).where(WeChatContact.id.in_(ids))
                )
            }
            require(len(contacts) == len(ids), "名单已变化", 409)
            rows = [{"id": i, "name": contacts[i].name, "kind": contacts[i].kind} for i in ids]
        else:
            names = data.addresses
            require(
                names
                and not data.contacts
                and len(set(x.lower() for x in names)) == len(names)
                and all(ADDRESS.fullmatch(x) for x in names),
                "请逐行填写不同的微信号或大陆手机号",
            )
            rows = [{"name": name, "kind": "user"} for name in names]
        for row in rows:
            require(
                len(rendered(data.body, row)) <= (100 if data.action == "apply" else 1900),
                "替换昵称后的正文过长",
            )
            row.update(state="waiting", detail="", at=0)
        t = Task(
            space=sid,
            state="draft",
            action=data.action,
            rows=rows,
            body=data.body,
            next_at=max(data.run_at, now()),
            interval=data.interval,
            request_key=key,
        )
        if not data.draft:
            activate(db, t)
        db.add(t)
        db.flush()
    hub.push("wechat")
    return summary(t)


@router.get("")
async def listing(sid: int, page: int = Query(1, ge=1, le=100000), u=Depends(admin)):
    with DB() as db:
        space(db, sid, u)
        rows = list(
            db.scalars(
                select(Task)
                .filter_by(space=sid)
                .order_by(Task.id.desc())
                .limit(21)
                .offset((page - 1) * 20)
            )
        )
        return {"items": [summary(t) for t in rows[:20]], "more": len(rows) > 20}


@router.get("/{tid}")
async def detail(sid: int, tid: int, u=Depends(admin)):
    with DB() as db:
        return get_job(db, sid, tid, u).fields("request_key")


@router.post("/{tid}/{action}")
async def control(
    sid: int,
    tid: int,
    action: Literal["pause", "resume", "cancel"],
    data: Confirm,
    u=Depends(admin),
):
    require(data.confirmed, "请确认操作")
    with DB.begin() as db:
        job = get_job(db, sid, tid, u)
        if action == "resume":
            require(job.state in {"draft", "paused"}, "该任务无须继续", 409)
            activate(db, job)
        elif action == "pause":
            require(job.state == "active", "任务没有运行", 409)
            job.state, job.detail = "paused", "已暂停，已开始的操作请在微信核对"
        else:
            require(job.state in {"active", "draft", "paused"}, "任务已结束", 409)
            job.state, job.detail = "cancelled", "未执行的项目已取消"
            job.rows = [
                {**r, "state": "cancelled"} if r["state"] == "waiting" else r for r in job.rows
            ]
    hub.push("wechat")
    return summary(job)


@router.post("/{tid}/verify/{index}")
async def verify(sid: int, tid: int, index: int, data: Resolve, u=Depends(admin)):
    with DB.begin() as db:
        job = get_job(db, sid, tid, u)
        require(
            0 <= index < len(job.rows)
            and (
                job.rows[index]["state"] in {"review", "uncertain", "manual"}
                or (job.state in {"draft", "paused"} and job.rows[index]["state"] == "waiting")
            ),
            "该项目不需要核实",
            409,
        )
        replace_row(job, index, data.outcome, "已由操作者在微信中核实")
        if job.state in {"draft", "paused"} and not any(
            r["state"] in {"working", "waiting", "uncertain"} for r in job.rows
        ):
            job.state, job.detail = "done", "已处理完毕"
    hub.push("wechat")
    return summary(job)


def claim(sid):
    with DB.begin() as db:
        due = db.scalar(
            select(Task)
            .filter_by(space=sid, state="active")
            .where(Task.next_at <= now())
            .order_by(Task.next_at, Task.id)
            .limit(1)
        )
        if not due:
            return
        for i, row in enumerate(due.rows):
            if row["state"] != "waiting":
                continue
            if not eligible(db, due, row):
                reason = BLOCKED if due.action == "send" else "名单中已有同名好友，请手动核对"
                replace_row(due, i, "skipped", reason)
                continue
            replace_row(due, i, "working", "请在 Windows 微信助手确认")
            return (
                due.id,
                i,
                due.action,
                {"name": row["name"], "kind": row["kind"], "body": rendered(due.body, row)},
            )
        due.state, due.detail = "done", "没有剩余项目"


def authorized(tid, index):
    with DB() as db:
        t = db.get(Task, tid)
        return bool(
            t
            and t.state == "active"
            and t.rows[index]["state"] == "working"
            and eligible(db, t, t.rows[index])
        )


def finish(tid, index, state, reason):
    with DB.begin() as db:
        t = db.get(Task, tid)
        if not t or t.rows[index]["state"] != "working":
            return
        if t.state == "cancelled" and state == "waiting":
            state, reason = "cancelled", "已取消，未执行"
        replace_row(t, index, state, reason)
        if t.state == "cancelled":
            return
        if state in {"uncertain", "waiting"}:
            t.state, t.detail = "paused", reason
        elif not any(r["state"] == "waiting" for r in t.rows):
            t.state, t.detail = "done", "请在微信查看实际结果，待核实不代表送达"
        elif t.state == "active":
            t.next_at = now() + t.interval


async def process(sid):
    lock = hub.lock("wechat", sid)
    if lock.locked():
        return
    async with lock:
        peer = links.get(sid)
        if peer is None or not peer.active() or not peer.verified:
            suspend(sid, "微信助手未就绪，请核对账号后手动继续")
            return
        if peer.busy:
            return
        item = claim(sid)
        if not item:
            return
        tid, index, op, params = item
        hub.push("wechat")
        state, reason = "uncertain", UNCERTAIN
        try:
            result = await peer.run(op, params, guard=lambda: authorized(tid, index))
            if result == "review":
                state, reason = "review", "已在电脑操作，等待人工核实"
        except DesktopError as exc:
            if not exc.attempted:
                state, reason = (
                    ("manual" if exc.code in {"notfound", "target"} else "waiting"),
                    str(exc),
                )
        finally:
            finish(tid, index, state, reason)
            hub.push("wechat")


async def tick():
    with DB() as db:
        due = list(
            db.scalars(
                select(Task.space).filter_by(state="active").where(Task.next_at <= now()).distinct()
            )
        )
    for sid in due:
        if not hub.lock("wechat", sid).locked():
            hub.spawn(process(sid))
