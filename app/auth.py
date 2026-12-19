import asyncio
import hmac
import os
import secrets
from collections import defaultdict, deque

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import delete, select

from .core import digest, hub, identity, log, one, require, stored
from .db import DATA, DB, Session, User, now
from .schemas import Login, PassChange, UserCreate, UserEdit

router = APIRouter(prefix="/api")
hasher = PasswordHasher()
failures = defaultdict(deque)
COOKIE = "caibao_session"
PREVIOUS_COOKIE = "yq_session"
LIFETIME = 12 * 3600
setup_file = DATA / "setup-code"


def session_token(connection) -> str:
    # Active sessions from an older release expire normally. Only issue the new cookie.
    return connection.cookies.get(COOKIE, connection.cookies.get(PREVIOUS_COOKIE, ""))


def revoke_browser(db, req, res):
    for cookie in (COOKIE, PREVIOUS_COOKIE):
        if token := req.cookies.get(cookie):
            db.execute(delete(Session).where(Session.token == digest(token)))
    if PREVIOUS_COOKIE in req.cookies:
        res.delete_cookie(PREVIOUS_COOKIE, httponly=True)


def device_label(agent: str) -> str:
    """Coarse, untrusted display label. Never keep a raw user agent or use it for authentication."""
    platforms = (
        ("iPhone", "iPhone"),
        ("iPad", "iPad"),
        ("Windows", "Windows"),
        ("Android", "Android"),
        ("Macintosh", "macOS"),
        ("Linux", "Linux"),
    )
    browsers = (
        ("Edg/", "Edge"),
        ("EdgiOS/", "Edge"),
        ("EdgA/", "Edge"),
        ("FxiOS/", "Firefox"),
        ("Firefox/", "Firefox"),
        ("Chrome/", "Chrome"),
        ("CriOS/", "Chrome"),
        ("Safari/", "Safari"),
    )
    platform = next((name for key, name in platforms if key in agent), "其他设备")
    browser = next((name for key, name in browsers if key in agent), "网页客户端")
    return f"{platform} · {browser}"


def initialize():
    with DB() as db:
        if db.scalar(select(User.id).limit(1)) is None:
            stored("setup-code", lambda: secrets.token_urlsafe(18))
            print(
                f"首次启动，请读取 {setup_file} 中的一次性初始化码创建管理员。",
                flush=True,
            )
        else:
            setup_file.unlink(missing_ok=True)


def check_password(value):
    require(
        len(value.strip()) >= 10 and len(set(value)) >= 5,
        "密码需要至少 10 位，至少包含 5 种不同字符",
    )


def verify(user, password):
    try:
        return bool(user and user.active and hasher.verify(user.digest, password))
    except VerificationError:
        return False


async def current(request: Request):
    u = identity(session_token(request))
    require(u, "请登录或重新登录", 401)
    request.state.actor = u.name
    return u


async def staff(u: User = Depends(current)):
    require(u.role != "viewer", "只读用户不能执行此操作", 403)
    return u


async def admin(u: User = Depends(current)):
    require(u.role == "admin", "仅管理员可执行此操作", 403)
    return u


@router.get("/session")
async def session(request: Request):
    u = identity(session_token(request))
    with DB() as db:
        setup = db.scalar(select(User.id).limit(1)) is None
    return {"setup": setup, "user": u.fields("digest") if u else None}


@router.post("/login")
async def login(data: Login, req: Request, res: Response):
    ip = req.client.host if req.client else "local"
    attempts = failures[ip]
    while attempts and attempts[0] < now() - 300:
        attempts.popleft()
    require(len(attempts) < 8, "登录失败过多，请稍后再试", 429)
    attempts.append(now())
    async with hub.lock("login"):
        with DB() as db:
            fresh = db.scalar(select(User.id).limit(1)) is None
            u = db.scalar(select(User).filter_by(name=data.name))
        if fresh:
            require(
                setup_file.is_file()
                and hmac.compare_digest(
                    setup_file.read_text().strip().encode(), data.code.strip().encode()
                ),
                "初始化码不正确",
                403,
            )
            check_password(data.password)
            hashed = await asyncio.to_thread(hasher.hash, data.password)
            with DB.begin() as db:
                u = User(name=data.name, digest=hashed, role="admin")
                db.add(u)
            setup_file.unlink(missing_ok=True)
        elif not await asyncio.to_thread(verify, u, data.password):
            log("auth", "登录验证失败", level="warning", actor=data.name[:64])
            require(False, "用户名或密码不正确", 401)
        token = secrets.token_urlsafe(32)
        with DB.begin() as db:
            # An admin or the owner may have revoked access during the Argon2 computation.
            active = db.get(User, u.id)
            require(
                active and active.active and active.digest == u.digest and active.role == u.role,
                "账号信息已更改，请重新登录",
                401,
            )
            db.execute(delete(Session).where(Session.expires <= now()))
            revoke_browser(db, req, res)
            db.add(
                Session(
                    token=digest(token),
                    user_id=u.id,
                    device=device_label(req.headers.get("user-agent", "")),
                    expires=now() + LIFETIME,
                )
            )
        hub.push("sessions")
        attempts.clear()
        res.set_cookie(
            COOKIE,
            token,
            httponly=True,
            max_age=LIFETIME,
            samesite="lax",
            secure=req.url.scheme == "https" or os.getenv("SECURE_COOKIE") == "1",
        )
        req.state.actor = u.name
        return u.fields("digest")


@router.post("/logout")
async def logout(req: Request, res: Response, u=Depends(current)):
    with DB.begin() as db:
        revoke_browser(db, req, res)
    res.delete_cookie(COOKIE)
    hub.push("sessions")
    return {"ok": True}


@router.get("/sessions")
async def own_sessions(req: Request, u=Depends(current)):
    mine = digest(session_token(req))
    with DB() as db:
        rows = db.scalars(
            select(Session)
            .where(Session.user_id == u.id, Session.expires > now())
            .order_by(Session.id.desc())
        )
        return [
            {
                "id": row.id,
                "current": row.token == mine,
                "device": row.device or "早期登录设备",
                "created": row.created,
                "expires": row.expires,
            }
            for row in rows
        ]


@router.delete("/sessions/{sid}")
async def sign_out_other_device(sid: int, req: Request, u=Depends(current)):
    with DB.begin() as db:
        row = db.get(Session, sid)
        require(row and row.user_id == u.id and row.expires > now(), "登录已失效", 404)
        require(row.token != digest(session_token(req)), "当前设备请通过个人菜单退出", 409)
        db.delete(row)
    hub.push("sessions")
    return {"ok": True}


@router.put("/password")
async def password(data: PassChange, u=Depends(current)):
    require(await asyncio.to_thread(verify, u, data.current), "原密码不匹配", 403)
    check_password(data.password)
    hashed = await asyncio.to_thread(hasher.hash, data.password)
    with DB.begin() as db:
        active = one(db, User, u.id)
        require(active.active and active.digest == u.digest, "登录信息已更改，请重新登录", 401)
        active.digest = hashed
        db.execute(delete(Session).where(Session.user_id == u.id))
    hub.push("sessions")
    return {"ok": True}


@router.get("/users")
async def users(u=Depends(admin)):
    with DB() as db:
        return [v.fields("digest") for v in db.scalars(select(User).order_by(User.id))]


@router.post("/users")
async def add_user(data: UserCreate, u=Depends(admin)):
    check_password(data.password)
    hashed = await asyncio.to_thread(hasher.hash, data.password)
    with DB.begin() as db:
        require(
            not db.scalar(select(User.id).filter_by(name=data.name)),
            "用户名已存在",
            409,
        )
        v = User(name=data.name, digest=hashed, role=data.role)
        db.add(v)
    return v.fields("digest")


@router.put("/users/{uid}")
async def edit_user(uid: int, data: UserEdit, u=Depends(admin)):
    require(uid != u.id, "不能更改自己的角色或停用自己")
    with DB.begin() as db:
        v = one(db, User, uid)
        v.role = data.role
        v.active = data.active
        db.execute(delete(Session).where(Session.user_id == uid))
    hub.push("sessions")
    return v.fields("digest")
