"""A single live, locally approved WeChat desktop per private workspace.

The Windows helper initiates the socket. Pairing authorizes a fixed protocol for
this admin session only. No saved desktop credentials or generic RPC endpoint.
"""

from __future__ import annotations

import asyncio
import json
import re
import secrets
from dataclasses import dataclass
from time import monotonic

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from .auth import admin, session_token
from .core import digest, hub, log, require
from .db import DB, Session, User, WeChatSpace, now

router = APIRouter(prefix="/api/wechat")
STATES = {
    "windows": "请在 Windows 电脑上运行微信助手",
    "sdk": "请检查微信助手的 pywechat 组件",
    "missing": "未检测到 Windows 微信 4.x",
    "closed": "请先启动 Windows 微信",
    "window": "请在电脑上打开微信主窗口",
    "multiple": "检测到多个微信窗口，请只保留当前账号的主窗口",
    "login": "请在电脑微信完成登录，财宝不接收微信密码或二维码",
    "hidden": "请从任务栏或系统托盘打开微信主窗口，保持桌面解锁",
    "inaccessible": "微信未提供可识别的界面控件，暂时只能手动处理",
    "version": "当前窗口与 pywechat 组件不匹配，请核对客户端版本",
    "ready": "微信界面可用",
}
ERRORS = {
    **STATES,
    "denied": "已在电脑端取消",
    "different": "微信账号已变化，请核对原账号后重新连接",
    "identity": "未能核对当前微信号，请在电脑微信检查个人资料",
    "draft": "微信输入框已有草稿，请先在电脑上处理",
    "target": "会话名称或类型不匹配，请检查同名、备注及群聊",
    "notfound": "未找到可申请的对象，可能已是好友或对方关闭了搜索，请手工核对",
    "panel": "请先在微信中处理已有的好友申请窗口",
    "unsupported": "当前微信没有提供此操作所需的界面",
    "interrupted": "微信操作中断，请在电脑上核对",
    "changed": "操作条件已变化，未继续执行",
    "busy": "电脑端正在处理上一项操作",
    "timeout": "未等到电脑端回执，连接已断开，请在微信中核实",
    "offline": "微信助手未连接，请重新配对",
    "invalid": "电脑端返回内容不符合要求，请更新微信助手",
}
READ = {"friends", "groups", "members", "common", "history", "inbox", "requests", "open", "picker"}
WRITE = {"send", "apply", "pin", "unpin", "mute", "unmute", "star", "unstar"}
OPS = READ | WRITE | {"probe", "identify"}


class DesktopError(Exception):
    def __init__(self, code="invalid", attempted=False):
        self.code = code if code in ERRORS and code != "ready" else "invalid"
        self.attempted = attempted
        super().__init__(ERRORS[self.code])


def space(db, sid, user):
    row = db.get(WeChatSpace, sid)
    require(row and row.owner == user.id, "微信工作区不存在", 404)
    return row


@dataclass(frozen=True)
class Grant:
    space: int
    owner: int
    session: str
    deadline: float

    def valid(self):
        with DB() as db:
            return bool(
                db.scalar(
                    select(Session.user_id)
                    .join(User)
                    .where(
                        Session.token == self.session,
                        Session.user_id == self.owner,
                        Session.expires > now(),
                        User.active.is_(True),
                        User.role == "admin",
                    )
                )
            )


pending: dict[int, tuple[str, Grant]] = {}
links: dict[int, Desktop] = {}


def expire():
    for sid, (_, grant) in list(pending.items()):
        if monotonic() >= grant.deadline:
            pending.pop(sid, None)


def request_pair(sid, user, request):
    expire()
    require(sid not in links, "已有电脑连接，请先断开", 409)
    code = secrets.token_urlsafe(32)
    pending[sid] = (
        digest(code),
        Grant(sid, user.id, digest(session_token(request)), monotonic() + 300),
    )
    return {"code": code, "expires_in": 300}


def consume(hello):
    expire()
    if not isinstance(hello, dict) or set(hello) != {"v", "code"} or hello["v"] != 1:
        return None
    code = hello["code"]
    if not isinstance(code, str) or not re.fullmatch("[A-Za-z0-9_-]{43}", code):
        return None
    key = digest(code)
    for sid, (expected, grant) in list(pending.items()):
        if secrets.compare_digest(expected, key):
            pending.pop(sid, None)
            if sid not in links and grant.valid():
                return grant
    return None


def checked_status(data):
    if not isinstance(data, dict) or set(data) != {"state", "sdk", "client"}:
        raise DesktopError()
    if not isinstance(data["state"], str) or data["state"] not in STATES:
        raise DesktopError()
    if not all(
        isinstance(data[k], str)
        and re.fullmatch(r"(?:\d{1,3}(?:\.\d{1,3}){2,3})?", data[k], re.ASCII)
        for k in ("sdk", "client")
    ):
        raise DesktopError()
    if data["state"] == "ready" and (data["sdk"] != "1.9.8" or not data["client"].startswith("4.")):
        raise DesktopError("version")
    return data


class Desktop:
    def __init__(self, ws, grant):
        self.ws = ws
        self.grant = grant
        self.status = {}
        self.verified = False
        self.busy = False
        self.incoming = asyncio.Queue(2)
        self.closed = False

    def active(self):
        return not self.closed and links.get(self.grant.space) is self and self.grant.valid()

    def summary(self):
        return {
            **self.status,
            "hint": STATES[self.status["state"]],
            "busy": self.busy,
            "verified": self.verified,
            "connected": True,
        }

    async def close(self):
        if self.closed:
            return
        self.closed = True
        sid = self.grant.space
        if links.get(sid) is self:
            links.pop(sid, None)
            from .wechat_tasks import suspend

            suspend(sid, "电脑端已断开，请核对任务后手动继续")
            hub.push("wechat")
        if not self.incoming.full():
            self.incoming.put_nowait(None)
        try:
            await self.ws.close(code=1000)
        except (RuntimeError, WebSocketDisconnect, OSError):
            pass

    async def receive(self, ref):
        packet = await self.incoming.get()
        if packet is None or not self.active():
            raise DesktopError("offline")
        if not isinstance(packet, dict) or packet.get("ref") != ref:
            raise DesktopError()
        return packet

    async def run(self, op, params=None, *, guard=None):
        if not self.active():
            raise DesktopError("offline")
        if self.busy:
            raise DesktopError("busy")
        if op not in OPS or (op not in {"probe", "identify"} and not self.verified):
            raise DesktopError("identity")
        self.busy = True
        ref = secrets.token_urlsafe(16)
        attempted = False
        try:
            async with asyncio.timeout(25 if op == "probe" else 240):
                await self.ws.send_json({"op": op, "params": params or {}, "ref": ref})
                reply = await self.receive(ref)
                if reply == {"ref": ref, "prepared": True} and op not in {"probe", "identify"}:
                    # Desktop approval can take a while. Recheck cancellation, recipient
                    # authorization and login *after* that approval, immediately before sending.
                    go = guard is None or guard()
                    attempted = go and op in WRITE
                    await self.ws.send_json({"ref": ref, "go": go})
                    reply = await self.receive(ref)
                    if not go:
                        raise DesktopError("changed")
                elif op not in {"probe", "identify"} and "error" not in reply:
                    raise DesktopError()
                if set(reply) == {"ref", "error"} and isinstance(reply["error"], str):
                    raise DesktopError(reply["error"])
                if set(reply) != {"ref", "data"}:
                    raise DesktopError()
                if op == "probe":
                    self.status = checked_status(reply["data"])
                    if self.status["state"] != "ready":
                        self.verified = False
                return reply["data"]
        except DesktopError as exc:
            if exc.code in {"identity", "different", "invalid", "offline"} or exc.code in STATES:
                self.verified = False
                if exc.code in STATES:
                    self.status["state"] = exc.code
            if exc.code in {"invalid", "offline", "different"}:
                await self.close()
            exc.attempted = attempted
            raise
        except asyncio.CancelledError:
            await self.close()
            raise
        except Exception as exc:
            await self.close()
            raise DesktopError(
                "timeout" if isinstance(exc, TimeoutError) else "offline", attempted
            ) from None
        finally:
            self.busy = False


async def receive_json(ws, limit):
    raw = await ws.receive_text()
    if len(raw.encode()) > limit:
        raise ValueError()
    return json.loads(raw)


@router.websocket("/link")
async def link(ws: WebSocket):
    # Only the native helper initiates this connection. No cookies, browser
    # Origin, URL credentials, user-selected action names or filesystem paths.
    if ws.headers.get("origin") or ws.headers.get("cookie") or ws.url.query:
        await ws.close(code=1008)
        return
    await ws.accept()
    peer = None
    try:
        async with asyncio.timeout(8):
            grant = consume(await receive_json(ws, 256))
            if not grant:
                await ws.close(code=1008)
                return
            peer = Desktop(ws, grant)
            with DB() as db:
                item = db.get(WeChatSpace, grant.space)
                if not item or item.owner != grant.owner:
                    return
                welcome = {"accepted": True, "salt": item.salt, "identity": item.identity}
            # Reserve before the first await. Availability starts after the probe.
            links[grant.space] = peer
            await ws.send_json(welcome)
        async with asyncio.timeout(35):
            peer.status = checked_status(await receive_json(ws, 512))
        hub.push("wechat")
        log("connection", "微信助手已连接，等待核对账号", actor="管理员", notify=False)
        while peer.active():
            try:
                async with asyncio.timeout(30):
                    packet = await receive_json(ws, 2_000_000)
            except TimeoutError:
                continue
            if not peer.busy or peer.incoming.full():
                break
            peer.incoming.put_nowait(packet)
    except (
        ValueError,
        TypeError,
        TimeoutError,
        RuntimeError,
        OSError,
        DesktopError,
        WebSocketDisconnect,
    ):
        pass
    finally:
        if peer:
            await peer.close()
        else:
            try:
                await ws.close(code=1008)
            except (RuntimeError, WebSocketDisconnect, OSError):
                pass


def connected(sid):
    peer = links.get(sid)
    require(peer and peer.status and peer.active(), "请先连接 Windows 微信助手", 409)
    return peer


def overview(sid):
    expire()
    peer = links.get(sid)
    if peer and peer.status and peer.active():
        return peer.summary()
    return {"connected": False, "pending": sid in pending, "verified": False, "busy": False}


async def shutdown():
    pending.clear()
    for peer in list(links.values()):
        await peer.close()


@router.post("/{sid}/pair")
async def pair(sid: int, request: Request, u=Depends(admin)):
    with DB() as db:
        space(db, sid, u)
    return request_pair(sid, u, request)


@router.post("/{sid}/disconnect")
async def disconnect(sid: int, u=Depends(admin)):
    with DB() as db:
        space(db, sid, u)
    pending.pop(sid, None)
    if peer := links.get(sid):
        await peer.close()
    return overview(sid)


async def perform(peer, op, params=None):
    try:
        return await peer.run(op, params)
    except DesktopError as exc:
        raise HTTPException(409, str(exc)) from None


@router.post("/{sid}/probe")
async def probe(sid: int, u=Depends(admin)):
    with DB() as db:
        space(db, sid, u)
    peer = connected(sid)
    await perform(peer, "probe")
    return peer.summary()


@router.post("/{sid}/identify")
async def identify(sid: int, u=Depends(admin)):
    with DB() as db:
        space(db, sid, u)
    peer = connected(sid)
    peer.verified = False
    identifier = await perform(peer, "identify")
    require(
        isinstance(identifier, str) and re.fullmatch("[0-9a-f]{64}", identifier),
        ERRORS["identity"],
        409,
    )
    with DB.begin() as db:
        row = space(db, sid, u)
        require(not row.identity or row.identity == identifier, ERRORS["different"], 409)
        row.identity = identifier
    peer.verified = True
    peer.status["state"] = "ready"
    return peer.summary()
