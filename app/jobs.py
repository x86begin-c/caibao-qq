"""Database-backed calendar and a constrained, resumable DAG interpreter."""

import asyncio
import json
import re
from datetime import datetime
from typing import Literal

from apscheduler.triggers.cron import CronTrigger
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from .auth import admin, current, staff
from .core import (
    JobStopped,
    Problem,
    account,
    contact,
    digest,
    error_text,
    hub,
    log,
    matches,
    one,
    require,
)
from .db import DB, ROOT, TZ, Job, Run, Ticket, now
from .delivery import authorized, send
from .integrations import answer, sensitive, website
from .people import add_ticket, listing
from .schemas import Graph, JobIn, Policy, Schedule, Target

router = APIRouter(prefix="/api")
STEP_NAMES = {
    "start": "触发器",
    "condition": "条件分支",
    "reply": "回复消息",
    "image": "发送图片",
    "tag": "添加标签",
    "ai": "AI 回复",
    "product": "查询商品",
    "api": "调用网站接口",
    "follow": "创建跟进",
    "notify": "通知管理员",
    "review": "人工审批",
}


def next_time(schedule, initial=False, base=None):
    s = Schedule(**schedule)
    ts = base if base is not None else now()
    if s.mode == "now":
        return ts if initial else None
    if s.mode == "once":
        if not initial:
            return None
        require(s.at and ts < s.at < 4102444800, "指定时间应在未来，且早于 2100 年")
        return s.at
    try:
        if s.mode == "cron":
            rule = CronTrigger.from_crontab(s.cron, timezone=TZ)
        else:
            h, m = map(int, s.time.split(":"))
            fields = {"hour": h, "minute": m}
            if s.mode == "weekly":
                fields["day_of_week"] = s.weekday
            if s.mode == "monthly":
                fields["day"] = s.day
            rule = CronTrigger(**fields, timezone=TZ)
        value = rule.get_next_fire_time(None, datetime.fromtimestamp(ts + 1, TZ))
        require(value, "该周期没有可执行时间")
        return int(value.timestamp())
    except (ValueError, OverflowError, TypeError) as ex:
        raise Problem("请检查 Cron 表达式，使用五段式，周一为 0") from ex


def prepare(data):
    account(data.account)
    body = data.model_dump()
    body["next_at"] = next_time(body["schedule"], True) if data.trigger == "schedule" else None
    targets = (
        data.payload.targets
        if data.kind == "send"
        else ([data.payload.target] if data.payload.target else [])
    )
    if data.kind == "flow" and data.trigger not in ("webhook", "schedule") and targets:
        raise Problem("QQ 事件只能回复触发会话，请移除固定接收对象")
    if (
        data.kind == "flow"
        and data.trigger == "schedule"
        and not targets
        and any(n.type in ("reply", "image", "ai", "tag", "follow") for n in data.payload.nodes)
    ):
        raise Problem("定时工作流的客户动作需要指定目标")
    with DB() as db:
        for t in targets:
            authorized(db, data.account, t, True, scope="job" if data.kind == "send" else None)
            if data.kind == "flow":
                for scope in {
                    ("ai" if n.type == "ai" else "flow")
                    for n in data.payload.nodes
                    if n.type in ("reply", "image", "ai")
                }:
                    authorized(db, data.account, t, True, scope=scope)
    return body


def summary(j):
    data = j.fields("payload")
    data["count"] = len(j.payload.get("targets", j.payload.get("nodes", [])))
    return data


@router.post("/schedule/preview")
def preview(data: Schedule, u=Depends(staff)):
    schedule = data.model_dump()
    occurrences = [next_time(schedule, True)]
    if data.mode not in {"once", "now"}:
        for _ in range(4):
            occurrences.append(next_time(schedule, base=occurrences[-1]))
    return {"next_at": occurrences[0], "occurrences": occurrences}


@router.get("/schedule/week")
def calendar_week(
    aid: int,
    kind: Literal["send", "flow"] = "send",
    week: int = Query(0, ge=0, le=4),
    u=Depends(current),
):
    """Project upcoming calendar days. Reading a schedule never claims an execution."""
    account(aid)
    ts = now()
    midnight = int(
        datetime.fromtimestamp(ts, TZ)
        .replace(hour=0, minute=0, second=0, microsecond=0)
        .timestamp()
    )
    start = midnight + week * 7 * 86400
    until = start + 7 * 86400
    with DB() as db:
        plans = db.execute(
            select(Job.id, Job.schedule, Job.next_at).where(
                Job.account == aid,
                Job.kind == kind,
                Job.state == "active",
                Job.trigger == "schedule",
                Job.next_at < until,
            )
        ).all()
    days = []
    for day in range(start, until, 86400):
        earliest = max(day, ts)
        limit = day + 86400
        items = []
        for jid, schedule, due in plans:
            if due >= limit:
                continue
            # Jump straight to the date boundary, even for a job that runs every minute.
            # A one-off with an expired timestamp is not a future execution.
            first = due if due >= earliest else next_time(schedule, base=earliest - 1)
            if first is None or first >= limit:
                continue
            again = next_time(schedule, base=first) if schedule["mode"] == "cron" else None
            items.append({"id": jid, "at": first, "repeat": bool(again and again < limit)})
        items.sort(key=lambda item: (item["at"], item["id"]))
        days.append({"date": datetime.fromtimestamp(day, TZ).date().isoformat(), "items": items})
    return {"days": days, "ts": ts}


@router.get("/jobs")
async def jobs(aid: int | None = None, kind: str = "", u=Depends(current)):
    stmt = select(Job)
    if aid is not None:
        stmt = stmt.filter_by(account=aid)
    if kind:
        stmt = stmt.filter_by(kind=kind)
    with DB() as db:
        totals = dict(
            (jid, (success, failed))
            for jid, success, failed in db.execute(
                select(Run.job_id, func.sum(Run.success), func.sum(Run.failed))
                .where(Run.job_id.in_(stmt.with_only_columns(Job.id)))
                .group_by(Run.job_id)
            )
        )
        rows = []
        for j in db.scalars(stmt.order_by(Job.id.desc())):
            good, bad = totals.get(j.id, (0, 0))
            rows.append({**summary(j), "success": good, "failed": bad})
        return rows


@router.get("/jobs/{jid}")
async def get_job(jid: int, u=Depends(current)):
    with DB() as db:
        return one(db, Job, jid).fields()


@router.post("/jobs")
async def create_job(data: JobIn, u=Depends(staff)):
    if data.kind == "flow":
        require(u.role == "admin", "只有管理员可发布工作流", 403)
    values = prepare(data)
    with DB.begin() as db:
        job = Job(**values)
        db.add(job)
    hub.push("jobs", job.account)
    return summary(job)


@router.put("/jobs/{jid}")
async def revise(jid: int, data: JobIn, u=Depends(staff)):
    if data.kind == "flow":
        require(u.role == "admin", "只有管理员可更新工作流", 403)
    values = prepare(data)
    with DB.begin() as db:
        j = one(db, Job, jid)
        require(
            j.state in ("paused", "active") and j.account == data.account and j.kind == data.kind,
            "只能编辑同账号的有效任务",
        )
        require(
            not db.scalar(
                select(Run.id).where(
                    Run.job_id == jid, Run.state.in_(["running", "waiting", "paused"])
                )
            ),
            "请等待当前执行或审核结束",
        )
        for k, v in values.items():
            setattr(j, k, v)
        j.detail = ""
        j.errors = 0
    hub.push("jobs", j.account)
    return summary(j)


@router.post("/jobs/{jid}/{action}")
async def control(jid: int, action: str, u=Depends(staff)):
    continuations = []
    with DB.begin() as db:
        j = one(db, Job, jid)
        require(j.kind != "flow" or u.role == "admin", "仅管理员可控制工作流", 403)
        require(j.state in ("active", "paused"), "已结束的任务不能再次启动")
        if action == "pause" and j.state == "active":
            j.state = "paused"
        elif action == "resume" and j.state == "paused":
            unfinished = list(
                db.scalars(
                    select(Run).where(
                        Run.job_id == jid, Run.state.in_(["paused", "running", "waiting"])
                    )
                )
            )
            for r in unfinished:
                if r.state == "paused":
                    r.state = "running"
                    continuations.append((r.id, r.cursor))
                    r.cursor = {}
            if j.trigger == "schedule" and (not j.next_at or j.next_at <= now()) and not unfinished:
                if j.schedule["mode"] in ("once", "now"):
                    require(j.next_at is not None, "此轮已尝试发送，请核实记录后重新创建")
                    j.next_at = now()
                else:
                    j.next_at = next_time(j.schedule, True)
            j.errors = 0
            j.detail = ""
            j.state = "active"
        elif action == "cancel":
            j.state = "cancelled"
            j.next_at = None
            waiting = select(Run.id).where(Run.job_id == jid, Run.state.in_(["waiting", "paused"]))
            db.execute(
                update(Ticket)
                .where(Ticket.run_id.in_(waiting), Ticket.status == "pending")
                .values(status="rejected", result="任务取消", handled=now())
            )
            db.execute(
                update(Run)
                .where(Run.id.in_(waiting))
                .values(state="cancelled", finished=now(), cursor={})
            )
        else:
            raise Problem("不支持的状态变更")
    for rid, saved in continuations:
        hub.spawn(execute(rid, saved["ctx"], saved["next"]))
    hub.push("jobs", j.account)
    hub.push("tickets", j.account)
    return summary(j)


@router.get("/runs")
async def runs(
    jid: int | None = None,
    aid: int | None = None,
    kind: Literal["send", "flow"] | None = None,
    state: Literal["success", "failed", "waiting", "paused", "running", "cancelled", "rejected"]
    | None = None,
    since: int | None = Query(None, ge=0, le=253402300799),
    until: int | None = Query(None, ge=0, le=253402300799),
    page: int = Query(1, ge=1),
    size: int = Query(30, ge=1, le=100),
    u=Depends(current),
):
    if since is not None and until is not None:
        require(since < until, "开始时间必须早于结束时间")
    stmt = select(Run).join(Job, Job.id == Run.job_id)
    if jid is not None:
        stmt = stmt.where(Run.job_id == jid)
    if aid is not None:
        stmt = stmt.where(Job.account == aid)
    if kind:
        stmt = stmt.where(Job.kind == kind)
    if state:
        stmt = stmt.where(Run.state == state)
    if since is not None:
        stmt = stmt.where(Run.created >= since)
    if until is not None:
        stmt = stmt.where(Run.created < until)
    with DB() as db:
        result = listing(db, stmt, page, size, ("cursor",))
        if result["items"]:
            # Fetch only public labels for the page, never job payloads or workflow cursors.
            ids = {r["job_id"] for r in result["items"]}
            labels = {
                j.id: dict(account=j.account, name=j.name, kind=j.kind)
                for j in db.execute(
                    select(Job.id, Job.account, Job.name, Job.kind).where(Job.id.in_(ids))
                )
            }
            for r in result["items"]:
                r.update(labels.get(r["job_id"], {}))
        return result


def claim(jid, key, scheduled=None):
    try:
        with DB.begin() as db:
            j = one(db, Job, jid)
            if j.state != "active":
                return
            if scheduled is not None:
                if j.next_at != scheduled:
                    return
                if db.scalar(
                    select(Run.id).where(Run.job_id == jid, Run.state == "running").limit(1)
                ):
                    return
                j.next_at = next_time(j.schedule)
            r = Run(job_id=jid, key=digest(f"{jid}/{key}"))
            db.add(r)
        hub.push("jobs", j.account)
        return r.id
    except IntegrityError:
        return None


async def tick():
    with DB() as db:
        due = list(
            db.execute(
                select(Job.id, Job.next_at)
                .where(
                    Job.state == "active",
                    Job.trigger == "schedule",
                    Job.next_at <= now(),
                )
                .order_by(Job.next_at)
                .limit(100)
            )
        )
    for jid, ts in due:
        rid = claim(jid, "time/" + str(ts), ts)
        if rid:
            hub.spawn(execute(rid, {"event": "schedule", "id": str(ts)}))


def dispatch(aid, trigger, ctx):
    with DB() as db:
        jobs = list(db.scalars(select(Job).filter_by(account=aid, kind="flow", state="active")))
    count = 0
    for j in jobs:
        if j.trigger == "keyword":
            if trigger not in ("private", "group") or not matches(
                j.payload["keyword"], ctx.get("text", "")
            ):
                continue
        elif j.trigger != trigger:
            continue
        rid = claim(j.id, trigger + "/" + ctx["id"])
        if rid:
            count += 1
            hub.spawn(execute(rid, ctx.copy()))
    return count


def step(rid, text, ok=None):
    with DB.begin() as db:
        r = one(db, Run, rid)
        r.trace = [*r.trace, {"at": now(), "text": text[:500], "ok": ok}]
        if ok is True:
            r.success += 1
        if ok is False:
            r.failed += 1


def finish(rid, state, reason=""):
    with DB.begin() as db:
        r = one(db, Run, rid)
        j = one(db, Job, r.job_id)
        r.finished = now()
        r.state = state
        r.cursor = {}
        j.detail = reason[:500]
        if state == "failed":
            j.errors += 1
        elif state == "success":
            j.errors = 0
        if j.state == "active" or (
            j.state == "paused" and j.trigger == "schedule" and j.next_at is None
        ):
            if j.trigger == "schedule" and j.next_at is None:
                j.state = "done" if state == "success" else state
            elif j.errors >= Policy(**account(j.account).policy).pause_after:
                j.state = "paused"
                j.detail = "连续失败，自动暂停 · " + j.detail
    if state == "failed":
        log("job", f"{j.name} · " + j.detail, j.account, "error")
    hub.push("jobs", j.account)


def checkpoint(j, rid, ctx, next_node):
    """Return True only if continuation is still allowed, persisting a cursor on pause."""
    with DB.begin() as db:
        state = one(db, Job, j.id).state
        if state == "active":
            return True
        r = one(db, Run, rid)
        if state == "paused":
            r.state = "paused"
            r.cursor = {"ctx": ctx, "next": next_node}
        else:
            r.state = "cancelled"
            r.cursor = {}
            r.finished = now()
    step(rid, "已暂停，等待恢复" if state == "paused" else "已取消")
    hub.push("jobs", j.account)
    return False


async def batch(j, rid, ctx, cursor=None):
    targets = j.payload["targets"]
    for i in range(cursor or 0, len(targets)):
        if not checkpoint(j, rid, ctx, i):
            return
        t = Target(**targets[i])
        try:
            await send(
                j.account, t, j.payload["body"], j.payload["image"], "job", rid, f"{rid}/{i}"
            )
            step(rid, f"{t.qq} {t.member} · 已收到回执", True)
        except JobStopped:
            checkpoint(j, rid, ctx, i)
            return
        except Exception as ex:
            ctx["failure"] = error_text(ex)
            step(rid, f"{t.qq} {t.member} · " + ctx["failure"], False)
        hub.push("jobs", j.account)
        if i + 1 < len(targets):
            per_minute = Policy(**account(j.account).policy).per_minute
            for _ in range((60 + per_minute - 1) // per_minute):
                await asyncio.sleep(1)
                if not checkpoint(j, rid, ctx, i + 1):
                    return
    failure = ctx.get("failure", "")
    finish(rid, "failed" if failure else "success", failure)


def render(value, ctx):
    return re.sub(
        r"\{\{(text|qq|group|event|result)\}\}",
        lambda m: str(ctx.get(m[1]) or ""),
        value,
    )[:4000]


def target_for(graph, ctx):
    if graph.target:
        group, person = ctx.get("group"), ctx.get("qq")
        if (group and (graph.target.kind != "group" or graph.target.qq != group)) or (
            not group and person and (graph.target.kind != "user" or graph.target.qq != person)
        ):
            raise Problem("事件会话与固定接收对象不一致，已阻止跨会话转发")
        return graph.target
    group = ctx.get("group")
    qq = group or ctx.get("qq")
    if not qq:
        raise Problem("事件未提供接收对象")
    return Target(kind="group" if group else "user", qq=qq)


def check_context(aid, ctx):
    with DB() as db:
        if ctx.get("qq"):
            c = contact(db, aid, "user", ctx["qq"])
            if c and c.consent in ("blocked", "unsubscribed"):
                raise Problem("客户拒绝联系或已退订")
        if ctx.get("group"):
            g = contact(db, aid, "group", ctx["group"])
            if not g or g.consent != "allowed" or not g.policy.get("automation") or not g.listed:
                raise Problem("群未授权、未启用自动化或已退出")


async def flow(j, rid, ctx, cursor=None):
    graph = Graph(**j.payload)
    nodes = {n.id: n for n in graph.nodes}
    edges = {(e.source, e.port): e.target for e in graph.edges}
    k = next(n.id for n in graph.nodes if n.type == "start") if cursor is None else cursor
    aid = j.account
    if j.trigger == "schedule" and graph.target:
        t = graph.target
        ctx.update(
            qq=t.qq if t.kind == "user" else t.member,
            group=t.qq if t.kind == "group" else "",
        )
    while k:
        if not checkpoint(j, rid, ctx, k):
            return
        check_context(aid, ctx)
        n = nodes[k]
        val = render(n.value, ctx)
        kind = n.type
        next_id = edges.get((k, "next"), "")
        note = f"{STEP_NAMES[kind]} · {k}"
        if kind == "condition":
            s = str(ctx.get(n.field, ""))
            passed = {
                "contains": val in s,
                "equals": s == val,
                "starts": s.startswith(val),
            }[n.op]
            next_id = edges[(k, "yes" if passed else "no")]
            note += " · " + ("是" if passed else "否")
        elif kind in ("reply", "image", "ai"):
            t = target_for(graph, ctx)
            if kind == "ai":
                with DB() as db:
                    authorized(db, aid, t, True, ctx.get("qq", ""), "ai")
                query = val or ctx.get("text", "")
                if sensitive(aid, query):
                    add_ticket(
                        aid,
                        "human",
                        qq=ctx.get("qq", ""),
                        group=ctx.get("group", ""),
                        body=query,
                    )
                    raise Problem("敏感咨询已转人工")
                val = ctx.pop("_pending_ai", None) or await answer(
                    aid,
                    query,
                    ctx.get("qq", ""),
                    ctx.get("group", ""),
                    additional=ctx.get("result", ""),
                )
                ctx["result"] = val
                ctx["_pending_ai"] = val
                if not checkpoint(j, rid, ctx, k):
                    return
            try:
                await send(
                    aid,
                    t,
                    val,
                    n.image if kind == "image" else "",
                    "ai" if kind == "ai" else "flow",
                    rid,
                    f"{rid}/{k}",
                    ctx.get("qq", ""),
                )
                ctx.pop("_pending_ai", None)
            except JobStopped:
                checkpoint(j, rid, ctx, k)
                return
        elif kind == "tag":
            require(ctx.get("qq"), "未提供客户 QQ")
            with DB.begin() as db:
                c = contact(db, aid, "user", ctx["qq"], True, source="工作流")
                require(
                    val and len(val) <= 100 and len(c.tags) < 32,
                    "标签为空、过长或已达到上限",
                )
                c.tags = list(dict.fromkeys([*c.tags, val]))
            hub.push("contacts", aid)
        elif kind in ("product", "api"):
            if j.trigger not in ("schedule", "webhook"):
                with DB() as db:
                    authorized(db, aid, target_for(graph, ctx), True, ctx.get("qq", ""), "flow")
            ctx["result"] = await website(
                aid,
                "product" if kind == "product" else n.api,
                val or ctx.get("text", ""),
            )
        elif kind in ("notify", "follow"):
            if kind == "follow":
                require(ctx.get("qq"), "跟进任务需要客户 QQ")
            add_ticket(
                aid,
                kind,
                qq=ctx.get("qq", ""),
                group=ctx.get("group", ""),
                body=val,
                due=now() + n.delay * 3600 if kind == "follow" else None,
                run_id=rid,
            )
        elif kind == "review":
            with DB.begin() as db:
                r = one(db, Run, rid)
                r.cursor = {"ctx": ctx, "next": next_id}
                r.state = "waiting"
                db.add(
                    Ticket(
                        account=aid,
                        kind="review",
                        qq=ctx.get("qq", ""),
                        group=ctx.get("group", ""),
                        body=val or j.name,
                        run_id=rid,
                    )
                )
            step(rid, note + " · 等待人工审核")
            hub.push("tickets", aid)
            hub.push("jobs", aid)
            return
        step(rid, note, True)
        k = next_id
    finish(rid, "success")


async def execute(rid, ctx, cursor=None):
    with DB() as db:
        r = one(db, Run, rid)
        j = one(db, Job, r.job_id)
    try:
        if j.kind == "send":
            await batch(j, rid, ctx, cursor)
        else:
            await flow(j, rid, ctx, cursor)
    except Exception as ex:
        reason = error_text(ex)
        step(rid, reason, False)
        finish(rid, "failed", reason)


async def resume_flow(rid, approved):
    with DB.begin() as db:
        r = one(db, Run, rid)
        j = one(db, Job, r.job_id)
        require(r.state == "waiting" and j.state == "active", "此工作流已经停止或暂停")
        saved = r.cursor
        r.state = "running"
    step(rid, "审核通过" if approved else "审核拒绝", approved)
    if approved:
        hub.spawn(execute(rid, saved["ctx"], saved["next"]))
    else:
        finish(rid, "rejected", "人工拒绝")


@router.get("/flows/presets/{preset}")
def preset_flow(
    preset: Literal["review-reminder", "renewal-followup", "order-review"],
    aid: int,
    u=Depends(admin),
):
    """Read a bundled workflow into an unsaved editor. No jobs or tasks are created."""
    account(aid)
    try:
        doc = json.loads((ROOT / "examples" / f"{preset}.json").read_text("utf-8"))
        if doc.pop("version") != 1:
            raise ValueError()
        return JobIn(account=aid, kind="flow", **doc).model_dump()
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise Problem("内置模板缺失或格式异常，请检查安装包", 503) from exc


@router.post("/flows/validate")
async def validate_import(data: JobIn, u=Depends(staff)):
    require(u.role == "admin", "只有管理员可导入工作流", 403)
    require(data.kind == "flow", "需要工作流文件")
    account(data.account)
    return data.model_dump()
