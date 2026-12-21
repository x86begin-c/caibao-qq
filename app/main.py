import asyncio
import os
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from anyio import CancelScope
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import delete, select, update

from . import (
    applications,
    auth,
    conversations,
    friend_tasks,
    group_batches,
    group_chats,
    group_import,
    hosted,
    icalingua,
    integrations,
    jobs,
    management,
    napcat,
    napcat_friends,
    onebot,
    outreach,
    people,
    submission,
    wechat,
    wechat_link,
    wechat_tasks,
)
from .core import Problem, hub, identity, log, reveal, unique_event
from .db import (
    DB,
    ROOT,
    TZ,
    Account,
    Event,
    Job,
    Message,
    RequestAttempt,
    Run,
    Session,
    Ticket,
    engine,
    initialize_schema,
    now,
)


def recover():
    """Never replay unacknowledged sends after a crash."""
    with DB.begin() as db:
        db.execute(update(Account).values(online=False))
        for a in db.scalars(select(Account)):
            reveal(a.token)
        db.execute(
            update(Message)
            .filter_by(status="sending")
            .values(status="unknown", detail="服务中断，请核实是否已发送")
        )
        db.execute(
            update(Ticket)
            .where(
                Ticket.status == "processing", Ticket.kind.in_(("friend_request", "group_request"))
            )
            .values(status="unknown", result="服务中断，请先在 QQ 核实审批结果")
        )
        db.execute(
            update(Ticket)
            .filter_by(status="processing")
            .values(status="pending", result="服务中断，操作前请先人工核实")
        )
        db.execute(update(RequestAttempt).filter_by(outcome="sending").values(outcome="uncertain"))
        db.execute(
            update(Ticket)
            .where(
                Ticket.status == "pending",
                Ticket.subtype == "sending",
                Ticket.kind.in_(applications.OUTBOUND),
            )
            .values(subtype="uncertain", result="服务中断，结果待核实，请同步名单后在 QQ 核对")
        )
        friend_tasks.recover(db)
        wechat_tasks.recover(db)
        interrupted = list(db.scalars(select(Run.job_id).filter_by(state="running")))
        if interrupted:
            db.execute(
                update(Job)
                .where(Job.id.in_(interrupted), Job.state == "active")
                .values(state="paused", detail="上次运行意外中断，请人工检查")
            )
            db.execute(
                update(Run)
                .filter_by(state="running")
                .values(state="failed", finished=now(), cursor={})
            )
    return len(interrupted)


async def reminders():
    with DB() as db:
        due = list(
            db.execute(
                select(Ticket.id, Ticket.account).where(
                    Ticket.kind == "follow", Ticket.status == "pending", Ticket.due <= now()
                )
            )
        )
    for tid, aid in due:
        if unique_event(f"due:{tid}"):
            hub.push(
                "alert",
                aid,
                area="follow",
                level="info",
                message=f"客户跟进 #{tid} 已到期，请在待办中心处理",
            )
            hub.push("tickets", aid)


async def maintenance():
    with DB.begin() as db:
        db.execute(delete(Session).where(Session.expires <= now()))
        db.execute(delete(Event).where(Event.created < now() - 90 * 86400))
    if engine.dialect.name == "sqlite":
        await management.take_backup()


@asynccontextmanager
async def lifespan(app):
    hosted.initialize()
    initialize_schema()
    auth.initialize()
    count = recover()
    await napcat_friends.start()
    hub.started = now()
    scheduler = AsyncIOScheduler(timezone=TZ)
    scheduler.add_job(
        jobs.tick,
        "interval",
        seconds=1,
        max_instances=1,
        coalesce=True,
        misfire_grace_time=60,
    )
    scheduler.add_job(reminders, "interval", seconds=30, max_instances=1, coalesce=True)
    scheduler.add_job(friend_tasks.tick, "interval", seconds=1, max_instances=1, coalesce=True)
    scheduler.add_job(wechat_tasks.tick, "interval", seconds=2, max_instances=1, coalesce=True)
    scheduler.add_job(maintenance, "cron", hour=3, minute=10, misfire_grace_time=3600)
    hub.scheduler = scheduler
    scheduler.add_job(icalingua.expire, "interval", seconds=5, max_instances=1)
    scheduler.start()
    icalingua.resume()
    log("system", "服务启动" + (f"，已中止 {count} 项异常执行" if count else ""))
    try:
        yield
    finally:
        scheduler.shutdown(wait=False)
        await wechat_link.shutdown()
        await icalingua.shutdown()
        await napcat_friends.shutdown()
        await napcat.shutdown()
        await hub.stop()
        group_batches.batches.clear()
        group_chats.previews.clear()
        log("system", "服务停止")
        engine.dispose()


app = FastAPI(
    title="财宝 QQ 运营中心",
    version="1.8.19",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


@app.exception_handler(RequestValidationError)
async def invalid(req, ex):
    e = ex.errors()[0]
    loc = ".".join(str(k) for k in e.get("loc", []) if k != "body")
    message = e.get("msg", "")
    if message.startswith("Value error, "):
        message = message[13:]
    else:
        message = {
            "missing": "缺少必填项",
            "string_pattern_mismatch": "格式不正确",
            "string_too_short": "内容过短",
            "string_too_long": "内容过长",
            "extra_forbidden": "存在未定义字段",
            "literal_error": "选项无效",
        }.get(e.get("type"), "输入无效，请检查格式和范围")
    return JSONResponse({"detail": (loc + " · " if loc else "") + message}, 422)


@app.exception_handler(Problem)
async def failed(req, ex):
    return JSONResponse({"detail": str(ex)}, 400)


@app.exception_handler(TimeoutError)
async def timeout(req, ex):
    return JSONResponse({"detail": "等待回执超时，请人工核实后再操作"}, 504)


def same_site(req):
    origin = req.headers.get("origin")
    if not origin:
        return True
    try:
        u = urlsplit(origin)
        return u.scheme in ("https", "http") and (
            u.netloc == req.headers.get("host") or origin == os.getenv("PUBLIC_ORIGIN")
        )
    except ValueError:
        return False


@app.middleware("http")
async def guard(req: Request, call_next):
    path = req.url.path
    writing = req.method not in ("GET", "HEAD", "OPTIONS")
    hook = path.startswith("/api/hooks/")
    if writing:
        if not hook and (
            req.headers.get("x-caibao", req.headers.get("x-yq")) != "1" or not same_site(req)
        ):
            return JSONResponse({"detail": "请求来源校验失败"}, 403)
        length = req.headers.get(
            "content-length", "" if "transfer-encoding" in req.headers else "0"
        )
        if not length.isdigit() or int(length) > (65536 if hook else 12_000_000):
            return JSONResponse({"detail": "请提供有效请求长度，操作内容上限为 12 MB"}, 413)
    response = await call_next(req)
    if (
        writing
        and not hook
        and path.startswith("/api/")
        and (getattr(req.state, "actor", None) or path == "/api/login")
    ):
        log(
            "audit",
            f"{req.method} {path[:200]} · HTTP {response.status_code}",
            actor=getattr(req.state, "actor", "未登录"),
        )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(),microphone=(),geolocation=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: https://q1.qlogo.cn https://p.qlogo.cn https://thirdqq.qlogo.cn; connect-src 'self' ws: wss:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'"
    )
    if path.startswith("/api") or path == "/":
        response.headers["Cache-Control"] = "no-store"
    return response


for m in (
    auth,
    conversations,
    people,
    outreach,
    applications,
    friend_tasks,
    group_batches,
    group_chats,
    group_import,
    integrations,
    jobs,
    management,
    napcat,
    icalingua,
    submission,
    wechat,
    wechat_link,
    wechat_tasks,
):
    app.include_router(m.router)

app.websocket("/onebot/{aid}")(onebot.connect)


@app.websocket("/api/live")
async def live(ws: WebSocket):
    token = auth.session_token(ws)
    if not same_site(ws) or not identity(token):
        await ws.close(code=1008)
        return
    await ws.accept()
    q = asyncio.Queue(100)
    hub.queues.add(q)
    receive = asyncio.create_task(ws.receive())
    notice = asyncio.create_task(q.get())
    try:
        while True:
            done, _ = await asyncio.wait(
                (receive, notice), timeout=15, return_when=asyncio.FIRST_COMPLETED
            )
            if receive in done:
                if receive.result()["type"] != "websocket.disconnect":
                    await ws.close(code=1008)
                break
            evt = {"topic": "ping", "ts": now()}
            if notice in done:
                evt = notice.result()
                notice = asyncio.create_task(q.get())
            if not identity(token):
                await ws.close(code=1008)
                break
            await ws.send_json(evt)
    except (RuntimeError, WebSocketDisconnect, OSError):
        pass
    finally:
        hub.queues.discard(q)
        for task in (receive, notice):
            task.cancel()
        with CancelScope(shield=True):
            await asyncio.gather(receive, notice, return_exceptions=True)


@app.get("/health")
async def health():
    with DB() as db:
        db.execute(select(1))
    return {"ok": bool(hub.scheduler and hub.scheduler.running)}


dist = ROOT / "web" / "dist"
app.mount("/assets", StaticFiles(directory=dist / "assets", check_dir=False), name="assets")
app.mount("/icons", StaticFiles(directory=dist / "icons", check_dir=False), name="icons")


@app.get("/manifest.webmanifest")
async def manifest():
    return FileResponse(dist / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/sw.js")
async def worker():
    return FileResponse(
        dist / "sw.js", media_type="text/javascript", headers={"Cache-Control": "no-cache"}
    )


@app.get("/mark.svg")
async def favicon():
    return FileResponse(dist / "mark.svg")


@app.get("/")
async def index():
    if not (dist / "index.html").is_file():
        raise HTTPException(503, "请先在 web 目录执行 npm ci 和 npm run build")
    return FileResponse(dist / "index.html")
